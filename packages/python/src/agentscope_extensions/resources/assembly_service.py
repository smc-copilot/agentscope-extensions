"""Session resource assembly orchestration."""

from __future__ import annotations

import secrets
import threading
import time
from pathlib import Path
from typing import Any

from agentscope_extensions.adapters.agentscope.client import (
    AgentScopeClient,
    AgentScopeError,
)
from agentscope_extensions.auth.native_user_map import (
    forwarded_native_user_id,
    resolve_native_user_id,
)
from agentscope_extensions.auth.principal import Principal
from agentscope_extensions.authz.models import SessionBinding
from agentscope_extensions.authz.store import AuthzStore
from agentscope_extensions.config import Settings
from agentscope_extensions.experts.models import Expert
from agentscope_extensions.resources.delegation import (
    DelegationProvider,
    NoopDelegationProvider,
)
from agentscope_extensions.resources.knowledge import KnowledgeProvider
from agentscope_extensions.resources.models import (
    AssemblyState,
    ItemAssemblyState,
    ResourceErrorCode,
    ResourceKind,
    SessionAssemblyView,
)
from agentscope_extensions.resources.store import ResourceStore
from agentscope_extensions.sessions.binding import SessionBindingService


class AssemblyService:
    def __init__(
        self,
        store: ResourceStore,
        sessions: SessionBindingService,
        agentscope: AgentScopeClient,
        authz_store: AuthzStore,
        *,
        extension_base_url: str = "http://127.0.0.1:8080",
        settings: Settings | None = None,
        delegation: DelegationProvider | None = None,
        knowledge: KnowledgeProvider | None = None,
        prepare_wait_seconds: float = 30.0,
    ) -> None:
        self._store = store
        self._sessions = sessions
        self._agentscope = agentscope
        self._authz_store = authz_store
        self._settings = settings
        self._extension_base_url = extension_base_url.rstrip("/")
        self._delegation = delegation or NoopDelegationProvider()
        self._knowledge = knowledge
        self._wait_seconds = prepare_wait_seconds
        self._prepare_lock = threading.Lock()
        self._session_cond = threading.Condition(self._prepare_lock)

    def resolve_plan(self, expert_id: str) -> dict[str, Any] | None:
        return self._store.get_active_plan(expert_id)

    def get_assembly(self, assembly_id: str) -> SessionAssemblyView | None:
        row = self._store.get_assembly(assembly_id)
        if row is None:
            return None
        assemblies = self._store.list_assemblies(row["expert_id"], limit=1)
        for view in assemblies:
            if view.assembly_id == assembly_id:
                return view
        return self._store._assembly_row_to_view(row)

    def list_assemblies(self, expert_id: str) -> list[SessionAssemblyView]:
        return self._store.list_assemblies(expert_id)

    def ensure_assembly(
        self,
        principal: Principal,
        expert: Expert,
        binding: SessionBinding,
        *,
        trace_id: str = "",
    ) -> SessionAssemblyView:
        plan = self.resolve_plan(expert.expert_id)
        if plan is None:
            return SessionAssemblyView(
                assembly_id="",
                session_id=binding.session_id,
                workspace_id=binding.workspace_id or "",
                expert_id=expert.expert_id,
                agent_id=expert.agent_id,
                employee_id=principal.subject,
                revision=0,
                plan_digest="",
                state=AssemblyState.READY,
                attempt=0,
                created_at="",
                updated_at="",
            )

        existing = self._store.get_assembly_by_session(binding.session_id)
        if existing:
            state = AssemblyState(existing["state"])
            if state in (
                AssemblyState.READY,
                AssemblyState.DEGRADED,
                AssemblyState.FAILED,
            ):
                return self._store._assembly_row_to_view(existing)
            if state == AssemblyState.PREPARING:
                return self._wait_for_assembly(binding.session_id)

        return self._start_or_join_prepare(
            principal, expert, binding, plan, trace_id=trace_id
        )

    def release_assembly(self, session_id: str) -> None:
        row = self._store.get_assembly_by_session(session_id)
        if row is None:
            return
        self._store.update_assembly_state(row["assembly_id"], AssemblyState.RELEASED)
        self._store.log_event(
            actor_type="runtime",
            subject_ref=row["employee_id"],
            action="assembly.release",
            decision="RELEASED",
            payload={"session_id": session_id, "assembly_id": row["assembly_id"]},
        )

    def _wait_for_assembly(self, session_id: str) -> SessionAssemblyView:
        deadline = time.monotonic() + self._wait_seconds
        with self._session_cond:
            while time.monotonic() < deadline:
                row = self._store.get_assembly_by_session(session_id)
                if row is None:
                    break
                state = AssemblyState(row["state"])
                if state != AssemblyState.PREPARING:
                    return self._store._assembly_row_to_view(row)
                self._session_cond.wait(timeout=0.2)
        row = self._store.get_assembly_by_session(session_id)
        if row:
            return self._store._assembly_row_to_view(row)
        raise RuntimeError("assembly wait timed out")

    def _start_or_join_prepare(
        self,
        principal: Principal,
        expert: Expert,
        binding: SessionBinding,
        plan: dict[str, Any],
        *,
        trace_id: str,
    ) -> SessionAssemblyView:
        should_prepare = False
        assembly_id: str
        with self._prepare_lock:
            existing = self._store.get_assembly_by_session(binding.session_id)
            if existing:
                state = AssemblyState(existing["state"])
                if state == AssemblyState.PREPARING:
                    should_prepare = False
                    assembly_id = existing["assembly_id"]
                else:
                    return self._store._assembly_row_to_view(existing)
            else:
                token = secrets.token_urlsafe(32)
                try:
                    created = self._store.create_assembly_preparing(
                        session_id=binding.session_id,
                        workspace_id=binding.workspace_id or "",
                        expert_id=expert.expert_id,
                        agent_id=expert.agent_id,
                        employee_id=principal.subject,
                        plan_id=plan["plan_id"],
                        revision=int(plan["revision"]),
                        plan_digest=plan.get("plan_digest") or "",
                        assembly_token=token,
                    )
                    assembly_id = created["assembly_id"]
                    should_prepare = True
                except Exception:
                    existing = self._store.get_assembly_by_session(binding.session_id)
                    if existing is None:
                        raise
                    if AssemblyState(existing["state"]) == AssemblyState.PREPARING:
                        should_prepare = False
                        assembly_id = existing["assembly_id"]
                    else:
                        return self._store._assembly_row_to_view(existing)

        if not should_prepare:
            return self._wait_for_assembly(binding.session_id)
        try:
            view = self._prepare_items(
                principal,
                expert,
                binding,
                plan,
                assembly_id,
            )
        finally:
            with self._session_cond:
                self._session_cond.notify_all()
        self._store.log_event(
            actor_type="runtime",
            subject_ref=principal.subject,
            action="assembly.ensure",
            decision=view.state.value,
            trace_id=trace_id,
            payload={"assembly_id": assembly_id, "expert_id": expert.expert_id},
        )
        return view

    def _prepare_items(
        self,
        principal: Principal,
        expert: Expert,
        binding: SessionBinding,
        plan: dict[str, Any],
        assembly_id: str,
    ) -> SessionAssemblyView:
        items = self._store.list_items(plan["plan_id"])
        native_user = resolve_native_user_id(
            principal.subject,
            self._authz_store,
            settings=self._settings,
            forwarded_native_user_id=forwarded_native_user_id(principal),
        )
        native_session = self._sessions.ensure_native_session(
            binding,
            native_user,
            self._agentscope,
        )

        required_failed = False
        any_optional_failed = False
        grants: list[tuple[str, str, str]] = []

        for item in items:
            iid = item.item_id or item.resource_ref
            started = time.time()
            state = ItemAssemblyState.READY
            reason = ""
            resolved = item.resource_ref
            observed = item.digest

            try:
                if item.kind == ResourceKind.SKILL:
                    self._push_skill(
                        native_user,
                        expert.agent_id,
                        native_session,
                        item,
                    )
                    grants.append(
                        (item.resource_ref, "knowledge:read", principal.subject)
                    )
                elif item.kind == ResourceKind.READONLY_ASSET:
                    blob = (
                        self._store.get_asset_by_digest(item.digest)
                        if item.digest
                        else None
                    )
                    if item.digest and blob is None:
                        state = ItemAssemblyState.FAILED
                        reason = ResourceErrorCode.RESOURCE_UNRESOLVED.value
                    elif blob:
                        resolved = blob["path"]
                elif item.kind == ResourceKind.MCP:
                    needs_delegation = bool(item.config.get("employee_delegation"))
                    if (
                        needs_delegation
                        and self._delegation.obtain_delegation(
                            principal,
                            resource_ref=item.resource_ref,
                            service_kind="mcp",
                        )
                        is None
                    ):
                        state = ItemAssemblyState.UNAVAILABLE
                        reason = ResourceErrorCode.DELEGATION_UNAVAILABLE.value
                    else:
                        proxy_url = (
                            f"{self._extension_base_url}/internal/mcp/{assembly_id}"
                            f"/tools/{item.config.get('tool_name', item.resource_ref)}"
                        )
                        self._agentscope.add_workspace_mcp(
                            native_user,
                            expert.agent_id,
                            native_session,
                            {
                                "name": item.config.get("name", item.resource_ref),
                                "url": proxy_url,
                            },
                        )
                        tool_ref = str(
                            item.config.get("tool_ref", item.resource_ref),
                        )
                        grants.append((tool_ref, "tool:invoke", principal.subject))
                elif item.kind == ResourceKind.KNOWLEDGE:
                    if self._knowledge is None:
                        state = ItemAssemblyState.UNAVAILABLE
                        reason = ResourceErrorCode.RESOURCE_UNRESOLVED.value
                    else:
                        ok, code = self._knowledge.prepare_scope(
                            principal,
                            collection_ref=item.resource_ref,
                            config=item.config,
                        )
                        if not ok:
                            state = (
                                ItemAssemblyState.FAILED
                                if item.required
                                else ItemAssemblyState.DEGRADED
                            )
                            reason = (
                                code or ResourceErrorCode.KNOWLEDGE_NOT_ALLOWED.value
                            )
                        else:
                            grants.append(
                                (
                                    item.resource_ref,
                                    "knowledge:read",
                                    principal.subject,
                                ),
                            )
            except AgentScopeError as exc:
                state = ItemAssemblyState.FAILED
                reason = exc.error_code or "AGENTSCOPE_ERROR"

            finished = time.time()
            self._store.upsert_item_result(
                assembly_id,
                item_id=iid,
                resolved_ref=resolved,
                observed_digest=observed,
                state=state.value,
                reason_code=reason,
                started_at=str(started),
                finished_at=str(finished),
            )
            if state in (ItemAssemblyState.FAILED, ItemAssemblyState.UNAVAILABLE):
                if item.required:
                    required_failed = True
                else:
                    any_optional_failed = True

        self._store.replace_grants(assembly_id, grants)

        if required_failed:
            final = AssemblyState.FAILED
        elif any_optional_failed:
            final = AssemblyState.DEGRADED
        else:
            final = AssemblyState.READY
        self._store.update_assembly_state(assembly_id, final)
        row = self._store.get_assembly(assembly_id)
        assert row is not None
        return self._store._assembly_row_to_view(row)

    def _push_skill(
        self,
        native_user: str,
        agent_id: str,
        native_session: str,
        item: Any,
    ) -> None:
        blob = self._store.get_asset_by_digest(item.digest) if item.digest else None
        if blob is None:
            raise AgentScopeError(
                "skill asset missing",
                status_code=400,
            )
        skill_path = Path(blob["path"])
        if not skill_path.is_dir():
            raise AgentScopeError(
                "skill asset path is not a directory",
                status_code=400,
            )
        skill_root = str(item.resource_ref).strip().strip("/")
        if not skill_root:
            raise AgentScopeError(
                "skill resource_ref is required as upload root",
                status_code=400,
            )
        files: list[tuple[str, bytes]] = []
        for path in skill_path.rglob("*"):
            if not path.is_file():
                continue
            rel = path.relative_to(skill_path).as_posix()
            files.append((f"{skill_root}/{rel}", path.read_bytes()))
        files.sort(key=lambda item: item[0])
        skill_md = f"{skill_root}/SKILL.md"
        if not any(p == skill_md for p, _ in files):
            raise AgentScopeError(
                f"skill package missing required {skill_md}",
                status_code=400,
            )
        manifest = {
            "entries": [
                {"path": path, "size": len(content)} for path, content in files
            ],
        }
        existing = self._agentscope.list_workspace_skills(
            native_user,
            agent_id,
            native_session,
        )
        for skill in existing:
            name = (
                str(skill.get("name", skill)) if isinstance(skill, dict) else str(skill)
            )
            if name != item.resource_ref:
                continue
            remote_digest = None
            if isinstance(skill, dict):
                remote_digest = skill.get("digest") or skill.get("content_digest")
            if item.digest and remote_digest and str(remote_digest) == str(item.digest):
                return
            raise AgentScopeError(
                f"skill {item.resource_ref!r} already exists and digest "
                "cannot be confirmed; refusing silent overwrite",
                status_code=409,
            )
        self._agentscope.upload_workspace_skill(
            native_user,
            agent_id,
            native_session,
            files=files,
            manifest=manifest,
        )

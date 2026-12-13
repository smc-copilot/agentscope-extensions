"""Resource plan draft, validation, and activation."""

from __future__ import annotations

from agentscope_extensions.experts.store import ExpertStore
from agentscope_extensions.resources.credentials import (
    CredentialResolver,
    EnvCredentialResolver,
)
from agentscope_extensions.resources.models import (
    DraftPlanBody,
    PlanRevisionView,
    ResourceErrorCode,
    ResourceItemBody,
    ResourceKind,
    ResourcePlanView,
    ValidatePlanResult,
    ValidationIssue,
    compute_plan_digest,
    new_item_id,
)
from agentscope_extensions.resources.store import (
    PlanConflictError,
    PlanNotFoundError,
    ResourceStore,
)


class PlanServiceError(Exception):
    def __init__(
        self,
        message: str,
        *,
        status_code: int = 400,
        error_code: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code


class PlanService:
    def __init__(
        self,
        store: ResourceStore,
        experts: ExpertStore,
        *,
        credentials: CredentialResolver | None = None,
    ) -> None:
        self._store = store
        self._experts = experts
        self._credentials = credentials or EnvCredentialResolver()

    def get_resources(self, expert_id: str) -> ResourcePlanView:
        if self._experts.get_expert(expert_id) is None:
            raise PlanServiceError("expert not found", status_code=404)
        return self._store.get_resources_view(expert_id)

    def save_draft(
        self,
        expert_id: str,
        body: DraftPlanBody,
        *,
        actor_id: str,
    ) -> ResourcePlanView:
        if self._experts.get_expert(expert_id) is None:
            raise PlanServiceError("expert not found", status_code=404)
        try:
            return self._store.upsert_draft(
                expert_id,
                base_revision=body.base_revision,
                draft_revision=body.draft_revision,
                items=body.items,
                runtime_profile=body.runtime_profile,
                owner_id=actor_id,
            )
        except PlanConflictError as exc:
            raise PlanServiceError(
                str(exc),
                status_code=409,
                error_code=ResourceErrorCode.PLAN_CONFLICT.value,
            ) from exc

    def validate(
        self,
        expert_id: str,
        *,
        draft: bool = True,
    ) -> ValidatePlanResult:
        view = self.get_resources(expert_id)
        plan_row = (
            self._store.get_draft_plan(expert_id)
            if draft
            else self._store.get_active_plan(expert_id)
        )
        if plan_row is None:
            return ValidatePlanResult(
                valid=True,
                issues=[],
                plan_digest=None,
            )
        items = view.draft_items if draft else view.active_items
        if not items:
            items = view.items
        issues = self._validate_items(items)
        issues.extend(self._catalog_issues(expert_id, items))
        digest = compute_plan_digest(items)
        valid = not any(i.severity == "error" for i in issues)
        plan_id = plan_row["plan_id"] if plan_row else None
        revision = int(plan_row["revision"]) if plan_row else None
        if plan_id and digest:
            self._store.save_validation(plan_id, digest, valid=valid)
        return ValidatePlanResult(
            valid=valid,
            issues=issues,
            plan_digest=digest,
            plan_id=plan_id,
            revision=revision,
        )

    def activate(
        self,
        expert_id: str,
        *,
        expected_digest: str,
        actor_id: str,
    ) -> ResourcePlanView:
        draft = self._store.get_draft_plan(expert_id)
        if draft is None:
            raise PlanServiceError(
                "no draft plan to activate",
                status_code=404,
                error_code=ResourceErrorCode.PLAN_NOT_FOUND.value,
            )
        snapshot = self._store.get_validation(draft["plan_id"])
        if snapshot is None or not snapshot["valid"]:
            raise PlanServiceError(
                "draft has no current validation snapshot",
                status_code=409,
                error_code=ResourceErrorCode.PLAN_CONFLICT.value,
            )
        if snapshot["plan_digest"] != expected_digest:
            raise PlanServiceError(
                "digest mismatch",
                status_code=409,
                error_code=ResourceErrorCode.PLAN_CONFLICT.value,
            )
        try:
            view = self._store.activate_draft(
                expert_id,
                expected_digest=expected_digest,
                actor_id=actor_id,
            )
        except PlanNotFoundError as exc:
            raise PlanServiceError(
                str(exc),
                status_code=404,
                error_code=ResourceErrorCode.PLAN_NOT_FOUND.value,
            ) from exc
        except PlanConflictError as exc:
            raise PlanServiceError(
                str(exc),
                status_code=409,
                error_code=ResourceErrorCode.PLAN_CONFLICT.value,
            ) from exc
        self._store.log_event(
            actor_type="admin",
            subject_ref=actor_id,
            action="plan.activate",
            decision="ALLOW",
            payload={"expert_id": expert_id, "digest": expected_digest},
        )
        return view

    def list_revisions(self, expert_id: str) -> list[PlanRevisionView]:
        if self._experts.get_expert(expert_id) is None:
            raise PlanServiceError("expert not found", status_code=404)
        return self._store.list_revisions(expert_id)

    def draft_from_revision(
        self,
        expert_id: str,
        revision: int,
        *,
        actor_id: str,
    ) -> ResourcePlanView:
        if self._experts.get_expert(expert_id) is None:
            raise PlanServiceError("expert not found", status_code=404)
        source = self._store.get_plan_by_revision(expert_id, revision)
        if source is None:
            raise PlanServiceError(
                "revision not found",
                status_code=404,
                error_code=ResourceErrorCode.PLAN_NOT_FOUND.value,
            )
        current = self._store.get_resources_view(expert_id)
        source_items = self._store.list_items(source["plan_id"])
        id_map = {item.item_id: new_item_id() for item in source_items if item.item_id}
        copied = [
            item.model_copy(
                update={
                    "item_id": id_map.get(item.item_id) if item.item_id else None,
                    "depends_on": [id_map.get(dep, dep) for dep in item.depends_on],
                },
            )
            for item in source_items
        ]
        return self.save_draft(
            expert_id,
            DraftPlanBody(
                base_revision=current.active_revision or 0,
                draft_revision=current.draft_revision,
                items=copied,
                runtime_profile=self._store.get_runtime_profile(
                    source.get("runtime_profile_id"),
                ),
            ),
            actor_id=actor_id,
        )

    def catalog(self, expert_id: str) -> dict:
        if self._experts.get_expert(expert_id) is None:
            raise PlanServiceError("expert not found", status_code=404)
        import os
        from pathlib import Path

        skills: list[dict[str, str]] = []
        seen: set[str] = set()
        roots = (
            Path("deliverables/phase-03/samples/skills"),
            Path(__file__).resolve().parents[5]
            / "deliverables/phase-03/samples/skills",
        )
        for root in roots:
            if not root.is_dir():
                continue
            for child in sorted(root.iterdir()):
                if not (child / "SKILL.md").is_file() or child.name in seen:
                    continue
                seen.add(child.name)
                skills.append(
                    {
                        "resource_ref": child.name,
                        "version": "sample",
                        "source": "local-sample",
                        "available": "true",
                    }
                )
        remote = _load_remote_catalog()
        remote_error = ""
        remote_body: dict = {}
        if isinstance(remote, dict) and remote.get("_error"):
            remote_error = str(remote["_error"])
        elif isinstance(remote, dict):
            remote_body = remote
        for entry in _catalog_entries(remote_body.get("skills")):
            if entry["resource_ref"] in seen:
                continue
            seen.add(entry["resource_ref"])
            skills.append(entry)
        assets = _catalog_entries(remote_body.get("readonly_assets"))
        mcp_items = _catalog_entries(remote_body.get("mcp"))
        knowledge_items = _catalog_entries(remote_body.get("knowledge"))
        runtime_items = _catalog_entries(remote_body.get("runtime"))
        weknora = bool(os.environ.get("ASEXT_WEKNORA_BASE_URL"))
        if remote_error:
            mcp_reason = f"resource catalog URL failed: {remote_error}"
            knowledge_reason = mcp_reason
            runtime_reason = mcp_reason
        else:
            mcp_reason = "" if mcp_items else "MCP catalog is not configured"
            if knowledge_items and weknora:
                knowledge_reason = ""
            elif not weknora:
                knowledge_reason = "WeKnora is not configured"
            else:
                knowledge_reason = "WeKnora collection catalog is not configured"
            runtime_reason = (
                "" if runtime_items else "runtime image catalog is not configured"
            )
        return {
            "expert_id": expert_id,
            "skills": skills,
            "readonly_assets": assets,
            "mcp": {
                "available": bool(mcp_items) and not remote_error,
                "reason": mcp_reason,
                "items": [] if remote_error else mcp_items,
            },
            "knowledge": {
                "available": bool(knowledge_items) and weknora and not remote_error,
                "reason": knowledge_reason,
                "items": [] if remote_error or not weknora else knowledge_items,
            },
            "runtime": {
                "available": bool(runtime_items) and not remote_error,
                "reason": runtime_reason,
                "items": [] if remote_error else runtime_items,
            },
        }

    def _validate_items(self, items: list[ResourceItemBody]) -> list[ValidationIssue]:
        issues: list[ValidationIssue] = []
        by_id: dict[str, ResourceItemBody] = {}
        seen: set[tuple[str, str]] = set()
        for item in items:
            iid = item.item_id or item.resource_ref
            by_id[iid] = item
            key = (item.kind.value, item.resource_ref)
            if key in seen:
                issues.append(
                    ValidationIssue(
                        item_id=item.item_id,
                        code=ResourceErrorCode.VALIDATION_FAILED,
                        message=f"duplicate {item.kind.value} ref {item.resource_ref}",
                    )
                )
            seen.add(key)
            if item.digest:
                blob = self._store.get_asset_by_digest(item.digest)
                if blob is None and item.kind.value in ("SKILL", "READONLY_ASSET"):
                    issues.append(
                        ValidationIssue(
                            item_id=item.item_id,
                            code=ResourceErrorCode.RESOURCE_UNRESOLVED,
                            message=f"unknown asset digest {item.digest}",
                        ),
                    )
            cred_ref = str(item.config.get("credential_ref", ""))
            if cred_ref and self._credentials.resolve(cred_ref) is None:
                issues.append(
                    ValidationIssue(
                        item_id=item.item_id,
                        code=ResourceErrorCode.RESOURCE_UNRESOLVED,
                        message="credential ref not resolvable in this environment",
                        severity="warning",
                    ),
                )

        cycle = self._detect_cycle(items, by_id)
        if cycle:
            issues.append(
                ValidationIssue(
                    code=ResourceErrorCode.CYCLE_DETECTED,
                    message=f"dependency cycle: {' -> '.join(cycle)}",
                ),
            )

        known = set(by_id)
        for item in items:
            iid = item.item_id or item.resource_ref
            if item.required and not item.resource_ref:
                issues.append(
                    ValidationIssue(
                        item_id=item.item_id,
                        code=ResourceErrorCode.VALIDATION_FAILED,
                        message="required item missing resource_ref",
                    ),
                )
            for dep in item.depends_on:
                if dep not in known:
                    issues.append(
                        ValidationIssue(
                            item_id=iid,
                            code=ResourceErrorCode.VALIDATION_FAILED,
                            message=f"missing dependency {dep}",
                        ),
                    )
        return issues

    def _catalog_issues(
        self,
        expert_id: str,
        items: list[ResourceItemBody],
    ) -> list[ValidationIssue]:
        catalog = self.catalog(expert_id)
        allowed = {
            ResourceKind.SKILL: {
                entry["resource_ref"] for entry in catalog.get("skills", [])
            },
            ResourceKind.READONLY_ASSET: {
                entry["resource_ref"] for entry in catalog.get("readonly_assets", [])
            },
            ResourceKind.MCP: {
                entry["resource_ref"]
                for entry in catalog.get("mcp", {}).get("items", [])
            },
            ResourceKind.KNOWLEDGE: {
                entry["resource_ref"]
                for entry in catalog.get("knowledge", {}).get("items", [])
            },
            ResourceKind.RUNTIME: {
                entry["resource_ref"]
                for entry in catalog.get("runtime", {}).get("items", [])
            },
        }
        issues: list[ValidationIssue] = []
        for item in items:
            refs = allowed.get(item.kind, set())
            if item.resource_ref in refs:
                continue
            asset_backed = item.kind in (
                ResourceKind.SKILL,
                ResourceKind.READONLY_ASSET,
            )
            if (
                asset_backed
                and item.digest
                and self._store.get_asset_by_digest(
                    item.digest,
                )
            ):
                continue
            issues.append(
                ValidationIssue(
                    item_id=item.item_id or item.resource_ref,
                    code=ResourceErrorCode.RESOURCE_UNRESOLVED,
                    message=(
                        f"{item.kind.value} ref {item.resource_ref} "
                        "is not in the resource catalog"
                    ),
                ),
            )
        return issues

    def _detect_cycle(
        self,
        items: list[ResourceItemBody],
        by_id: dict[str, ResourceItemBody],
    ) -> list[str] | None:
        graph: dict[str, list[str]] = {}
        nodes: dict[str, str] = {}
        for item in items:
            key = item.item_id or item.resource_ref
            nodes[key] = key
            deps = []
            for dep in item.depends_on:
                if dep in by_id or dep in nodes:
                    deps.append(dep)
            graph[key] = deps

        visited: set[str] = set()
        stack: set[str] = set()
        path: list[str] = []

        def dfs(node: str) -> list[str] | None:
            if node in stack:
                idx = path.index(node)
                return path[idx:] + [node]
            if node in visited:
                return None
            visited.add(node)
            stack.add(node)
            path.append(node)
            for nxt in graph.get(node, []):
                found = dfs(nxt)
                if found:
                    return found
            path.pop()
            stack.remove(node)
            return None

        for node in graph:
            found = dfs(node)
            if found:
                return found
        return None


def _load_remote_catalog() -> dict | None:
    import json
    import os
    import urllib.error
    import urllib.request

    url = os.environ.get("ASEXT_RESOURCE_CATALOG_URL", "").strip()
    if not url:
        return None
    try:
        with urllib.request.urlopen(url, timeout=3) as response:
            payload = json.loads(response.read().decode())
    except (OSError, urllib.error.URLError, json.JSONDecodeError, TimeoutError) as exc:
        return {"_error": str(exc)}
    if not isinstance(payload, dict):
        return {"_error": "catalog payload is not an object"}
    return payload


def _catalog_entries(section: object) -> list[dict[str, str]]:
    if not isinstance(section, list):
        return []
    entries: list[dict[str, str]] = []
    for item in section:
        if isinstance(item, str) and item.strip():
            entries.append(
                {
                    "resource_ref": item.strip(),
                    "version": "",
                    "source": "catalog-url",
                    "available": "true",
                },
            )
            continue
        if not isinstance(item, dict):
            continue
        ref = str(item.get("resource_ref", "")).strip()
        if not ref:
            continue
        entries.append(
            {
                "resource_ref": ref,
                "version": str(item.get("version", "")),
                "source": str(item.get("source", "catalog-url")),
                "available": "true",
            },
        )
    return entries

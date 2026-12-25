"""Expert governance: native discovery, scope, binding and overview assembly.

Two independent sources are aligned here — the native agents the *current
viewer* can see, and the governance relations they are allowed to read. A
missing native record is not a deletion, a refusal is not an empty list, and a
truncated list never becomes a total.
"""

from __future__ import annotations

import logging
import sqlite3
from typing import Any

from pydantic import BaseModel

from agentscope_extensions.adapters.agentscope.client import (
    AgentScopeClient,
    NativeListResult,
)
from agentscope_extensions.auth.native_identity import (
    NativeIdentityState,
    resolve_admin_native_user,
)
from agentscope_extensions.auth.principal import Principal, Role
from agentscope_extensions.config import Settings
from agentscope_extensions.experts.errors import ExpertServiceError
from agentscope_extensions.experts.models import (
    BindingHealth,
    CreateExpertRequest,
    Expert,
    ExpertStatus,
    ExpertSummary,
    GlobalCapabilities,
    GovernanceItem,
    GovernanceOverview,
    NativeSummary,
    RelationState,
    RowCapabilities,
    SourceState,
    SourceStatus,
    new_id,
    utc_now,
)
from agentscope_extensions.experts.store import ExpertStore

logger = logging.getLogger(__name__)

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100

_SOURCE_REASON = {
    SourceState.UNMAPPED: "NATIVE_IDENTITY_UNMAPPED",
    SourceState.FORBIDDEN: "NATIVE_FORBIDDEN",
    SourceState.UNAVAILABLE: "NATIVE_UNAVAILABLE",
    SourceState.INVALID: "NATIVE_INVALID",
    SourceState.PARTIAL: "NATIVE_PARTIAL",
}


class GovernanceFilters(BaseModel):
    q: str | None = None
    category_id: str | None = None
    folder_id: str | None = None
    tag_id: str | None = None
    owner_id: str | None = None
    status: ExpertStatus | None = None
    relation: RelationState | None = None
    include_archived: bool = False
    has_workbench_draft: bool | None = None
    page: int = 1
    page_size: int = DEFAULT_PAGE_SIZE


def _summary(expert: Expert) -> ExpertSummary:
    return ExpertSummary(
        expert_id=expert.expert_id,
        name=expert.name,
        description=expert.description,
        owner_id=expert.owner_id,
        status=expert.status,
        category_id=expert.category_id,
        folder_id=expert.folder_id,
        tag_ids=list(expert.tag_ids),
        updated_at=expert.updated_at,
    )


def _is_archived(expert: Expert) -> bool:
    return expert.deleted_at is not None or expert.status is ExpertStatus.ARCHIVED


class GovernanceService:
    def __init__(
        self,
        store: ExpertStore,
        agentscope: AgentScopeClient,
        settings: Settings,
    ) -> None:
        self._store = store
        self._agentscope = agentscope
        self._settings = settings
        self._members = None

    def bind_members(self, members: object) -> None:
        self._members = members

    # --- scope ---
    def scope_owner(self, principal: Principal) -> str | None:
        """``None`` means platform-wide; otherwise restrict to this owner."""
        if Role.PLATFORM_ADMIN in principal.roles:
            return None
        return principal.subject

    def in_scope(self, principal: Principal, expert: Expert) -> bool:
        if self._settings.member_gate != "on":
            owner = self.scope_owner(principal)
            return owner is None or expert.owner_id == owner
        if Role.PLATFORM_ADMIN in principal.roles:
            return True
        if expert.owner_id == principal.subject:
            return True
        has = getattr(self._members, "has_delegation", None)
        return bool(has and has(principal.subject, expert.expert_id))

    # --- native identity + health ---
    def native_user(self, principal: Principal) -> tuple[str | None, SourceState]:
        native_user, state = resolve_admin_native_user(
            principal,
            None,
            self._settings,
        )
        if state is NativeIdentityState.UNMAPPED or not native_user:
            return None, SourceState.UNMAPPED
        return native_user, SourceState.OK

    def native_list(self, principal: Principal) -> tuple[SourceStatus, dict[str, Any]]:
        native_user, state = self.native_user(principal)
        if native_user is None:
            return SourceStatus(state=state, complete=False), {}
        result = self._agentscope.list_agents_result(native_user)
        status = SourceStatus(
            state=SourceState(result.state),
            complete=result.complete,
            visible_count=result.visible_count,
        )
        return status, {agent["id"]: agent for agent in result.agents}

    def binding_health(
        self,
        principal: Principal,
        agent_id: str,
    ) -> tuple[BindingHealth, str | None]:
        """Health is the *viewer's* visibility, never the owner's."""
        status, agents = self.native_list(principal)
        if not status.complete:
            return BindingHealth.UNKNOWN, _SOURCE_REASON.get(status.state)
        if agent_id in agents:
            return BindingHealth.HEALTHY, None
        return BindingHealth.UNHEALTHY, "NATIVE_NOT_VISIBLE"

    # --- overview ---
    def overview(
        self,
        principal: Principal,
        filters: GovernanceFilters,
    ) -> GovernanceOverview:
        native_status, native_agents = self.native_list(principal)
        native_user, _ = self.native_user(principal)

        scope_owner = self.scope_owner(principal)
        try:
            if (
                self._settings.member_gate == "on"
                and Role.PLATFORM_ADMIN not in principal.roles
            ):
                experts = [
                    expert
                    for expert in self._store.list_experts(include_archived=True)
                    if self.in_scope(principal, expert)
                ]
            else:
                experts = self._store.list_experts(
                    owner_id=scope_owner,
                    include_archived=True,
                )
            conflicts = self._store.conflicted_agent_ids()
            bound_agent_ids = self._store.active_binding_agent_ids()
            draft_ids = self._store.workbench_draft_expert_ids()
            governance_status = SourceStatus(
                state=SourceState.OK,
                complete=True,
                visible_count=len(experts),
            )
        except Exception:  # noqa: BLE001
            logger.exception("governance query failed")
            experts, conflicts, bound_agent_ids, draft_ids = [], set(), set(), set()
            governance_status = SourceStatus(
                state=SourceState.UNAVAILABLE,
                complete=False,
            )

        active_by_agent: dict[str, Expert] = {}
        archived_by_agent: dict[str, list[Expert]] = {}
        for expert in experts:
            if _is_archived(expert):
                archived_by_agent.setdefault(expert.agent_id, []).append(expert)
            else:
                active_by_agent[expert.agent_id] = expert

        rows = [
            self._native_row(
                principal,
                record,
                native_status=native_status,
                native_user=native_user,
                active_by_agent=active_by_agent,
                archived_by_agent=archived_by_agent,
                conflicts=conflicts,
                bound_agent_ids=bound_agent_ids,
            )
            for record in native_agents.values()
        ]
        for agent_id in dict.fromkeys(e.agent_id for e in experts):
            if agent_id in native_agents:
                continue
            expert = active_by_agent.get(agent_id) or archived_by_agent[agent_id][0]
            rows.append(
                self._governance_row(
                    principal,
                    expert,
                    native_status=native_status,
                    conflicts=conflicts,
                )
            )

        rows.sort(key=_sort_key)
        matched = [row for row in rows if _matches(row, filters, draft_ids)]
        page_size = max(1, min(filters.page_size, MAX_PAGE_SIZE))
        page = max(1, filters.page)
        start = (page - 1) * page_size
        complete = native_status.complete and governance_status.complete
        return GovernanceOverview(
            native=native_status,
            governance=governance_status,
            items=matched[start : start + page_size],
            page=page,
            page_size=page_size,
            total=len(matched) if complete else None,
            capabilities=GlobalCapabilities(
                can_create_expert=principal.can_manage_experts(),
                can_bind_existing=principal.can_manage_experts(),
                can_manage_taxonomy=principal.can_manage_experts(),
            ),
        )

    def _native_row(
        self,
        principal: Principal,
        record: dict[str, Any],
        *,
        native_status: SourceStatus,
        native_user: str | None,
        active_by_agent: dict[str, Expert],
        archived_by_agent: dict[str, list[Expert]],
        conflicts: set[str],
        bound_agent_ids: set[str],
    ) -> GovernanceItem:
        agent_id = record["id"]
        native = NativeSummary(
            agent_id=agent_id,
            name=record.get("name"),
            source=record.get("source"),
            user_id=record.get("user_id"),
            editable=record.get("editable"),
        )
        manages = principal.can_manage_experts()
        can_edit_native = bool(record.get("editable")) and manages

        if agent_id in conflicts:
            return GovernanceItem(
                agent_id=agent_id,
                relation=RelationState.CONFLICT,
                binding_health=BindingHealth.UNKNOWN,
                reason_code="BINDING_CONFLICT",
                native=native,
            )

        health, reason = (
            (BindingHealth.HEALTHY, None)
            if native_status.complete
            else (BindingHealth.UNKNOWN, _SOURCE_REASON.get(native_status.state))
        )
        expert = active_by_agent.get(agent_id)
        if expert is not None:
            return GovernanceItem(
                agent_id=agent_id,
                relation=RelationState.MANAGED,
                binding_health=health,
                reason_code=reason,
                native=native,
                expert=_summary(expert),
                capabilities=RowCapabilities(
                    can_edit_native=can_edit_native,
                    can_edit_metadata=manages,
                    can_debug=manages,
                    can_archive=manages,
                    can_view_authorizations=manages,
                    can_view_subscriptions=manages,
                    can_view_resources=manages,
                ),
            )
        if agent_id in bound_agent_ids:
            # Someone outside this caller's scope holds the relation; say so
            # without naming the owner or the expert.
            return GovernanceItem(
                agent_id=agent_id,
                relation=RelationState.RESTRICTED,
                reason_code="OUT_OF_SCOPE_BINDING",
                native=native,
                capabilities=RowCapabilities(can_edit_native=can_edit_native),
            )
        archived = archived_by_agent.get(agent_id)
        if archived:
            return GovernanceItem(
                agent_id=agent_id,
                relation=RelationState.ARCHIVED,
                binding_health=health,
                reason_code=reason,
                native=native,
                expert=_summary(archived[0]),
                capabilities=RowCapabilities(can_edit_native=can_edit_native),
            )
        if native_user is None or record.get("user_id") != native_user:
            # editable alone never grants the right to take an agent under
            # governance; shared read-only evidence means refuse.
            return GovernanceItem(
                agent_id=agent_id,
                relation=RelationState.RESTRICTED,
                reason_code="SHARED_READ_ONLY",
                native=native,
                capabilities=RowCapabilities(can_edit_native=can_edit_native),
            )
        return GovernanceItem(
            agent_id=agent_id,
            relation=RelationState.UNMANAGED,
            binding_health=health,
            reason_code=reason,
            native=native,
            capabilities=RowCapabilities(
                can_bind=manages,
                can_edit_native=can_edit_native,
            ),
        )

    def _governance_row(
        self,
        principal: Principal,
        expert: Expert,
        *,
        native_status: SourceStatus,
        conflicts: set[str],
    ) -> GovernanceItem:
        if expert.agent_id in conflicts:
            return GovernanceItem(
                agent_id=expert.agent_id,
                relation=RelationState.CONFLICT,
                binding_health=BindingHealth.UNKNOWN,
                reason_code="BINDING_CONFLICT",
            )
        manages = principal.can_manage_experts()
        archived = _is_archived(expert)
        if archived:
            relation = RelationState.ARCHIVED
        elif native_status.complete:
            relation = RelationState.NOT_VISIBLE
        else:
            relation = RelationState.UNVERIFIED
        if native_status.complete:
            health = BindingHealth.UNHEALTHY
            reason = "NATIVE_NOT_VISIBLE"
        else:
            health = BindingHealth.UNKNOWN
            reason = _SOURCE_REASON.get(native_status.state)
        return GovernanceItem(
            agent_id=expert.agent_id,
            relation=relation,
            binding_health=health,
            reason_code=reason,
            expert=_summary(expert),
            capabilities=RowCapabilities(
                can_edit_metadata=manages and not archived,
                can_archive=manages and not archived,
                can_view_authorizations=manages and not archived,
                can_view_subscriptions=manages and not archived,
                can_view_resources=manages and not archived,
            ),
        )

    # --- binding ---
    def bind_existing(
        self,
        principal: Principal,
        body: CreateExpertRequest,
    ) -> tuple[Expert, bool]:
        """Bind one visible native agent. Returns ``(expert, created)``."""
        agent_id = (body.agent_id or "").strip()
        if not agent_id:
            raise ExpertServiceError("agent_id required when binding existing")

        native_user, _ = self.native_user(principal)
        if native_user is None:
            self._audit(principal, "bind_existing", "denied", agent_id=agent_id)
            raise ExpertServiceError(
                "native identity is not mapped for this administrator",
                status_code=409,
                error_code="NATIVE_IDENTITY_UNMAPPED",
                extra={"agent_id": agent_id},
            )

        if agent_id in self._store.conflicted_agent_ids():
            self._audit(principal, "bind_existing", "conflict", agent_id=agent_id)
            raise ExpertServiceError(
                "agent has unresolved duplicate bindings",
                status_code=409,
                error_code="BINDING_CONFLICT",
                extra={"agent_id": agent_id},
            )

        record = self._require_visible(native_user, agent_id)
        if record.get("user_id") != native_user:
            self._audit(principal, "bind_existing", "denied", agent_id=agent_id)
            raise ExpertServiceError(
                "shared read-only agents cannot be taken under governance",
                status_code=403,
                error_code="SHARED_AGENT_NOT_BINDABLE",
                extra={"agent_id": agent_id},
            )

        existing = self._store.active_binding_for_agent(agent_id)
        if existing is not None:
            return self._replay_or_conflict(principal, existing, body, agent_id)
        if self._store.archived_bindings_for_agent(agent_id):
            self._audit(principal, "bind_existing", "conflict", agent_id=agent_id)
            raise ExpertServiceError(
                "agent has archived governance history",
                status_code=409,
                error_code="ARCHIVED_HISTORY",
                extra={"agent_id": agent_id},
            )

        now = utc_now()
        expert = Expert(
            expert_id=new_id("exp"),
            agent_id=agent_id,
            name=body.name,
            description=body.description,
            owner_id=principal.subject,
            status=body.status,
            category_id=body.category_id,
            folder_id=body.folder_id,
            tag_ids=list(body.tag_ids),
            created_at=now,
            updated_at=now,
            native_owner_id=record.get("user_id"),
        )
        try:
            self._store.create_expert(expert)
        except sqlite3.IntegrityError:
            # The database arbitrated a concurrent bind — re-read the winner.
            winner = self._store.active_binding_for_agent(agent_id)
            if winner is None:
                raise ExpertServiceError(
                    "agent already bound",
                    status_code=409,
                    error_code="BINDING_CONFLICT",
                    extra={"agent_id": agent_id},
                ) from None
            return self._replay_or_conflict(principal, winner, body, agent_id)
        except Exception as exc:
            self._audit(principal, "bind_existing", "error", agent_id=agent_id)
            raise ExpertServiceError(
                f"failed to persist expert: {exc}",
                status_code=500,
                error_code="PERSIST_FAILED",
                extra={"agent_id": agent_id, "recovery": "bind_existing"},
            ) from exc
        self._audit(
            principal,
            "bind_existing",
            "created",
            agent_id=agent_id,
            expert_id=expert.expert_id,
        )
        return expert, True

    def _require_visible(self, native_user: str, agent_id: str) -> dict[str, Any]:
        result = self._agentscope.list_agents_result(native_user)
        if result.state == "forbidden":
            raise ExpertServiceError(
                "AgentScope refused the agent list for this user",
                status_code=502,
                error_code="AGENTSCOPE_AUTH_FAILED",
            )
        if result.state == "unavailable":
            raise ExpertServiceError(
                "AgentScope unavailable while re-checking visibility",
                status_code=502,
                error_code="AGENTSCOPE_UNAVAILABLE",
            )
        if result.state == "invalid":
            raise ExpertServiceError(
                "AgentScope returned an unusable agent list",
                status_code=502,
                error_code="AGENTSCOPE_INVALID_RESPONSE",
            )
        record = _find(result, agent_id)
        if record is not None:
            return record
        if not result.complete:
            raise ExpertServiceError(
                "native list is incomplete; visibility could not be verified",
                status_code=409,
                error_code="NATIVE_UNVERIFIED",
                extra={"agent_id": agent_id},
            )
        raise ExpertServiceError(
            "agent_id not visible to caller",
            status_code=400,
            error_code="AGENT_NOT_VISIBLE",
            extra={"agent_id": agent_id},
        )

    def _replay_or_conflict(
        self,
        principal: Principal,
        existing: Expert,
        body: CreateExpertRequest,
        agent_id: str,
    ) -> tuple[Expert, bool]:
        if not self.in_scope(principal, existing):
            self._audit(principal, "bind_existing", "conflict", agent_id=agent_id)
            raise ExpertServiceError(
                "agent is already governed outside your scope",
                status_code=409,
                error_code="BINDING_CONFLICT",
                extra={"agent_id": agent_id},
            )
        if _same_intent(existing, body):
            self._audit(
                principal,
                "bind_existing",
                "replayed",
                agent_id=agent_id,
                expert_id=existing.expert_id,
            )
            return existing, False
        self._audit(
            principal,
            "bind_existing",
            "conflict",
            agent_id=agent_id,
            expert_id=existing.expert_id,
        )
        raise ExpertServiceError(
            "agent is already bound with a different governance intent",
            status_code=409,
            error_code="BINDING_CONFLICT",
            extra={"agent_id": agent_id, "expert_id": existing.expert_id},
        )

    def _audit(
        self,
        principal: Principal,
        action: str,
        result: str,
        *,
        agent_id: str | None = None,
        expert_id: str | None = None,
        detail: dict[str, Any] | None = None,
    ) -> None:
        try:
            self._store.record_audit(
                actor_id=principal.subject,
                action=action,
                result=result,
                agent_id=agent_id,
                expert_id=expert_id,
                detail=detail,
            )
        except Exception:  # noqa: BLE001
            logger.exception("failed to record expert audit entry")


def _find(result: NativeListResult, agent_id: str) -> dict[str, Any] | None:
    return next((a for a in result.agents if a["id"] == agent_id), None)


def _same_intent(expert: Expert, body: CreateExpertRequest) -> bool:
    return (
        expert.name == body.name
        and expert.description == body.description
        and expert.status == body.status
        and expert.category_id == body.category_id
        and expert.folder_id == body.folder_id
        and sorted(expert.tag_ids) == sorted(body.tag_ids)
    )


def _sort_key(item: GovernanceItem) -> tuple[str, str, str]:
    name = ""
    if item.expert is not None:
        name = item.expert.name
    elif item.native is not None and item.native.name:
        name = item.native.name
    return (
        name.lower(),
        item.agent_id or "",
        item.expert.expert_id if item.expert else "",
    )


def _matches(
    item: GovernanceItem,
    filters: GovernanceFilters,
    draft_ids: set[str] | None = None,
) -> bool:
    if not filters.include_archived and item.relation is RelationState.ARCHIVED:
        return False
    if filters.relation is not None and item.relation is not filters.relation:
        return False
    if filters.q:
        needle = filters.q.lower()
        names = [
            item.native.name if item.native else None,
            item.expert.name if item.expert else None,
        ]
        if not any(name and needle in name.lower() for name in names):
            return False
    expert = item.expert
    for field in ("category_id", "folder_id", "owner_id"):
        wanted = getattr(filters, field)
        if wanted and (expert is None or getattr(expert, field) != wanted):
            return False
    if filters.status and (expert is None or expert.status != filters.status):
        return False
    if filters.has_workbench_draft is not None:
        has_draft = bool(
            expert is not None and draft_ids and expert.expert_id in draft_ids
        )
        if has_draft is not filters.has_workbench_draft:
            return False
    return not (
        filters.tag_id and (expert is None or filters.tag_id not in expert.tag_ids)
    )

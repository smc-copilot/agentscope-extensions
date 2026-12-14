"""Expert application service."""

from __future__ import annotations

import logging
import sqlite3
from typing import TYPE_CHECKING
from urllib.parse import quote

from agentscope_extensions.adapters.agentscope.client import (
    AgentScopeClient,
    AgentScopeError,
)
from agentscope_extensions.auth.principal import Principal, Role
from agentscope_extensions.config import Settings

if TYPE_CHECKING:
    from agentscope_extensions.authz.service import AuthzService
from agentscope_extensions.experts.errors import ExpertServiceError
from agentscope_extensions.experts.governance import GovernanceService
from agentscope_extensions.experts.models import (
    BindingHealth,
    Category,
    CreateExpertRequest,
    Expert,
    ExpertStatus,
    ExpertView,
    Folder,
    Tag,
    TaxonomyCreateRequest,
    UpdateExpertRequest,
    new_id,
    utc_now,
)
from agentscope_extensions.experts.store import ExpertStore

logger = logging.getLogger(__name__)


class ExpertService:
    def __init__(
        self,
        store: ExpertStore,
        agentscope: AgentScopeClient,
        settings: Settings,
        authz_service: AuthzService | None = None,
        governance: GovernanceService | None = None,
    ) -> None:
        self._store = store
        self._agentscope = agentscope
        self._settings = settings
        self._authz_service = authz_service
        self._governance = governance or GovernanceService(
            store,
            agentscope,
            settings,
        )

    def debug_url(self, agent_id: str) -> str:
        encoded = quote(agent_id, safe="")
        path = self._settings.native_ui_agent_path_template.format(agent_id=encoded)
        return self._settings.native_ui_base_url.rstrip("/") + path

    def _to_view(
        self,
        expert: Expert,
        *,
        check_health: bool,
        principal: Principal,
    ) -> ExpertView:
        health: BindingHealth | None = None
        reason: str | None = None
        if check_health:
            health, reason = self._governance.binding_health(
                principal,
                expert.agent_id,
            )
        return ExpertView(
            **expert.model_dump(),
            binding_health=health,
            reason_code=reason,
            debug_url=self.debug_url(expert.agent_id),
        )

    def _validate_taxonomy_refs(
        self,
        *,
        category_id: str | None = None,
        folder_id: str | None = None,
        tag_ids: list[str] | None = None,
    ) -> None:
        if category_id is not None and self._store.get_category(category_id) is None:
            raise ExpertServiceError(
                f"unknown category_id: {category_id}",
                status_code=400,
                error_code="INVALID_CATEGORY",
            )
        if folder_id is not None and self._store.get_folder(folder_id) is None:
            raise ExpertServiceError(
                f"unknown folder_id: {folder_id}",
                status_code=400,
                error_code="INVALID_FOLDER",
            )
        if tag_ids:
            existing = self._store.tag_ids_exist(tag_ids)
            missing = [t for t in tag_ids if t not in existing]
            if missing:
                raise ExpertServiceError(
                    f"unknown tag_ids: {', '.join(missing)}",
                    status_code=400,
                    error_code="INVALID_TAGS",
                )

    def _map_agentscope(self, exc: AgentScopeError) -> ExpertServiceError:
        status = exc.status_code or 502
        return ExpertServiceError(
            str(exc),
            status_code=status,
            error_code=exc.error_code,
        )

    def list_experts(
        self,
        principal: Principal,
        *,
        q: str | None = None,
        category_id: str | None = None,
        folder_id: str | None = None,
        tag_id: str | None = None,
        status: ExpertStatus | None = None,
        include_archived: bool = False,
    ) -> list[ExpertView]:
        if self._governance._settings.member_gate == "on" and (
            Role.PLATFORM_ADMIN not in principal.roles
        ):
            experts = self._store.list_experts(
                q=q,
                category_id=category_id,
                folder_id=folder_id,
                tag_id=tag_id,
                status=status,
                include_archived=include_archived,
            )
            experts = [
                expert
                for expert in experts
                if self._governance.in_scope(principal, expert)
            ]
        else:
            experts = self._store.list_experts(
                q=q,
                category_id=category_id,
                folder_id=folder_id,
                tag_id=tag_id,
                status=status,
                owner_id=self._governance.scope_owner(principal),
                include_archived=include_archived,
            )
        return [
            self._to_view(e, check_health=False, principal=principal) for e in experts
        ]

    def get_expert(
        self,
        principal: Principal,
        expert_id: str,
        *,
        include_archived: bool = False,
    ) -> ExpertView:
        expert = self._store.get_expert(
            expert_id,
            include_archived=include_archived,
        )
        if expert is None or not self._governance.in_scope(principal, expert):
            raise ExpertServiceError("expert not found", status_code=404)
        return self._to_view(expert, check_health=True, principal=principal)

    def create_expert(
        self,
        principal: Principal,
        body: CreateExpertRequest,
    ) -> tuple[ExpertView, bool]:
        """Create or bind. Returns ``(view, created)``; a replay is not created."""
        self._validate_taxonomy_refs(
            category_id=body.category_id,
            folder_id=body.folder_id,
            tag_ids=body.tag_ids,
        )
        if body.mode == "bind_existing":
            expert, created = self._governance.bind_existing(principal, body)
            return (
                self._to_view(expert, check_health=True, principal=principal),
                created,
            )

        # Compatibility path: create the native Agent as the verified native
        # user, then govern it under the caller's stable subject.
        native_user, _state = self._governance.native_user(principal)
        if native_user is None:
            raise ExpertServiceError(
                "native identity is not mapped for this administrator",
                status_code=409,
                error_code="NATIVE_IDENTITY_UNMAPPED",
            )
        try:
            agent_id = self._agentscope.create_agent(
                native_user,
                name=body.name,
                system_prompt=body.system_prompt,
            )
        except AgentScopeError as exc:
            raise self._map_agentscope(exc) from exc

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
            native_owner_id=native_user,
        )
        try:
            self._store.create_expert(expert)
        except Exception as exc:
            # The native Agent stays. Deleting it here would destroy an object
            # the operator may already be using; recovery is bind_existing.
            raise ExpertServiceError(
                f"failed to persist expert: {exc}",
                status_code=500,
                error_code="PERSIST_FAILED",
                extra={
                    "agent_id": agent_id,
                    "recovery": "bind_existing",
                    "orphan_record_id": self._record_orphan(principal, agent_id, exc),
                },
            ) from exc
        return self._to_view(expert, check_health=True, principal=principal), True

    def _record_orphan(
        self,
        principal: Principal,
        agent_id: str,
        exc: Exception,
    ) -> str | None:
        try:
            return self._store.record_orphan_agent(
                agent_id=agent_id,
                owner_id=principal.subject,
                error=str(exc),
            )
        except Exception:  # noqa: BLE001
            logger.exception("failed to record orphan agent %s", agent_id)
            return None

    def update_expert(
        self,
        principal: Principal,
        expert_id: str,
        body: UpdateExpertRequest,
    ) -> ExpertView:
        expert = self._store.get_expert(expert_id, include_archived=True)
        if expert is None or not self._governance.in_scope(principal, expert):
            raise ExpertServiceError("expert not found", status_code=404)
        data = body.model_dump(exclude_unset=True)
        archived = (
            expert.deleted_at is not None or expert.status is ExpertStatus.ARCHIVED
        )
        if archived:
            requested = data.get("status")
            if requested is not None and requested != ExpertStatus.ARCHIVED:
                raise ExpertServiceError(
                    "archived experts cannot be reactivated through PATCH",
                    status_code=409,
                    error_code="ARCHIVED_NOT_REACTIVATABLE",
                    extra={"expert_id": expert_id},
                )
            raise ExpertServiceError("expert not found", status_code=404)
        self._validate_taxonomy_refs(
            category_id=data.get("category_id"),
            folder_id=data.get("folder_id"),
            tag_ids=data.get("tag_ids"),
        )
        for key, value in data.items():
            setattr(expert, key, value)
        try:
            self._store.update_expert(expert)
        except Exception as exc:
            raise ExpertServiceError(
                f"failed to update expert: {exc}",
                status_code=500,
                error_code="UPDATE_FAILED",
            ) from exc
        return self._to_view(expert, check_health=True, principal=principal)

    def archive_expert(self, principal: Principal, expert_id: str) -> ExpertView:
        current = self._store.get_expert(expert_id, include_archived=True)
        if current is None or not self._governance.in_scope(principal, current):
            raise ExpertServiceError("expert not found", status_code=404)
        expert = self._store.soft_delete_expert(expert_id)
        if expert is None:
            raise ExpertServiceError("expert not found", status_code=404)
        if self._authz_service is not None:
            self._authz_service.on_expert_archived(
                expert_id,
                actor_id=principal.subject,
            )
        self._store.record_audit(
            actor_id=principal.subject,
            action="archive_expert",
            result="archived",
            expert_id=expert.expert_id,
            agent_id=expert.agent_id,
        )
        return self._to_view(expert, check_health=False, principal=principal)

    def delete_expert(self, principal: Principal, expert_id: str) -> ExpertView:
        """Soft-delete (archive) per product blueprint. Never deletes native Agent."""
        return self.archive_expert(principal, expert_id)

    # taxonomy
    def create_category(self, body: TaxonomyCreateRequest) -> Category:
        now = utc_now()
        try:
            return self._store.create_category(
                Category(
                    id=new_id("cat"),
                    name=body.name,
                    created_at=now,
                    updated_at=now,
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise ExpertServiceError(
                f"category name conflict: {body.name}",
                status_code=409,
                error_code="CATEGORY_NAME_CONFLICT",
            ) from exc

    def list_categories(self) -> list[Category]:
        return self._store.list_categories()

    def delete_category(self, category_id: str) -> None:
        if self._store.get_category(category_id) is None:
            raise ExpertServiceError("category not found", status_code=404)
        refs = self._store.count_experts_referencing_category(category_id)
        if refs > 0:
            raise ExpertServiceError(
                f"category is referenced by {refs} expert(s)",
                status_code=409,
                error_code="TAXONOMY_IN_USE",
                extra={"reference_count": refs},
            )
        if not self._store.delete_category(category_id):
            raise ExpertServiceError("category not found", status_code=404)

    def create_folder(self, body: TaxonomyCreateRequest) -> Folder:
        if body.category_id is not None:
            self._validate_taxonomy_refs(category_id=body.category_id)
        now = utc_now()
        try:
            return self._store.create_folder(
                Folder(
                    id=new_id("fld"),
                    name=body.name,
                    category_id=body.category_id,
                    created_at=now,
                    updated_at=now,
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise ExpertServiceError(
                f"folder name conflict under category: {body.name}",
                status_code=409,
                error_code="FOLDER_NAME_CONFLICT",
            ) from exc

    def list_folders(self) -> list[Folder]:
        return self._store.list_folders()

    def delete_folder(self, folder_id: str) -> None:
        if self._store.get_folder(folder_id) is None:
            raise ExpertServiceError("folder not found", status_code=404)
        refs = self._store.count_experts_referencing_folder(folder_id)
        if refs > 0:
            raise ExpertServiceError(
                f"folder is referenced by {refs} expert(s)",
                status_code=409,
                error_code="TAXONOMY_IN_USE",
                extra={"reference_count": refs},
            )
        if not self._store.delete_folder(folder_id):
            raise ExpertServiceError("folder not found", status_code=404)

    def create_tag(self, body: TaxonomyCreateRequest) -> Tag:
        now = utc_now()
        try:
            return self._store.create_tag(
                Tag(
                    id=new_id("tag"),
                    name=body.name,
                    created_at=now,
                    updated_at=now,
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise ExpertServiceError(
                f"tag name conflict: {body.name}",
                status_code=409,
                error_code="TAG_NAME_CONFLICT",
            ) from exc

    def list_tags(self) -> list[Tag]:
        return self._store.list_tags()

    def delete_tag(self, tag_id: str) -> None:
        if self._store.get_tag(tag_id) is None:
            raise ExpertServiceError("tag not found", status_code=404)
        refs = self._store.count_experts_referencing_tag(tag_id)
        if refs > 0:
            raise ExpertServiceError(
                f"tag is referenced by {refs} expert(s)",
                status_code=409,
                error_code="TAXONOMY_IN_USE",
                extra={"reference_count": refs},
            )
        if not self._store.delete_tag(tag_id):
            raise ExpertServiceError("tag not found", status_code=404)

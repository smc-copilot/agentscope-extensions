"""Expert application service."""

from __future__ import annotations

import logging
import sqlite3
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from agentscope_extensions.adapters.agentscope.client import (
    AgentScopeClient,
    AgentScopeError,
)
from agentscope_extensions.auth.principal import Principal
from agentscope_extensions.config import Settings

if TYPE_CHECKING:
    from agentscope_extensions.authz.service import AuthzService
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


class ExpertServiceError(Exception):
    def __init__(
        self,
        message: str,
        *,
        status_code: int = 400,
        error_code: str | None = None,
        extra: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.extra = extra or {}

    def to_detail(self) -> dict[str, Any] | str:
        if self.error_code is None and not self.extra:
            return str(self)
        payload: dict[str, Any] = {"message": str(self)}
        if self.error_code:
            payload["error_code"] = self.error_code
        payload.update(self.extra)
        return payload


class ExpertService:
    def __init__(
        self,
        store: ExpertStore,
        agentscope: AgentScopeClient,
        settings: Settings,
        authz_service: AuthzService | None = None,
    ) -> None:
        self._store = store
        self._agentscope = agentscope
        self._settings = settings
        self._authz_service = authz_service

    def debug_url(self, agent_id: str) -> str:
        encoded = quote(agent_id, safe="")
        path = self._settings.native_ui_agent_path_template.format(agent_id=encoded)
        return self._settings.native_ui_base_url.rstrip("/") + path

    def _to_view(self, expert: Expert, *, check_health: bool) -> ExpertView:
        health: BindingHealth | None = None
        if check_health:
            try:
                visible = self._agentscope.agent_visible(
                    expert.owner_id,
                    expert.agent_id,
                )
                health = BindingHealth.HEALTHY if visible else BindingHealth.UNHEALTHY
            except AgentScopeError as exc:
                logger.warning("binding health check failed: %s", exc)
                health = BindingHealth.UNKNOWN
        return ExpertView(
            **expert.model_dump(),
            binding_health=health,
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
        del principal
        experts = self._store.list_experts(
            q=q,
            category_id=category_id,
            folder_id=folder_id,
            tag_id=tag_id,
            status=status,
            include_archived=include_archived,
        )
        return [self._to_view(e, check_health=False) for e in experts]

    def get_expert(
        self,
        principal: Principal,
        expert_id: str,
        *,
        include_archived: bool = False,
    ) -> ExpertView:
        del principal
        expert = self._store.get_expert(
            expert_id,
            include_archived=include_archived,
        )
        if expert is None:
            raise ExpertServiceError("expert not found", status_code=404)
        return self._to_view(expert, check_health=True)

    def create_expert(
        self,
        principal: Principal,
        body: CreateExpertRequest,
    ) -> ExpertView:
        self._validate_taxonomy_refs(
            category_id=body.category_id,
            folder_id=body.folder_id,
            tag_ids=body.tag_ids,
        )
        created_agent_id: str | None = None
        if body.mode == "bind_existing":
            if not body.agent_id:
                raise ExpertServiceError("agent_id required when binding existing")
            try:
                visible = self._agentscope.agent_visible(
                    principal.subject,
                    body.agent_id,
                )
            except AgentScopeError as exc:
                raise self._map_agentscope(exc) from exc
            if not visible:
                raise ExpertServiceError(
                    "agent_id not visible to caller",
                    status_code=400,
                    error_code="AGENT_NOT_VISIBLE",
                )
            agent_id = body.agent_id
        else:
            try:
                agent_id = self._agentscope.create_agent(
                    principal.subject,
                    name=body.name,
                    system_prompt=body.system_prompt,
                )
            except AgentScopeError as exc:
                raise self._map_agentscope(exc) from exc
            created_agent_id = agent_id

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
        )
        try:
            self._store.create_expert(expert)
        except Exception as exc:
            orphan_record_id: str | None = None
            if created_agent_id is not None:
                try:
                    self._agentscope.delete_agent(
                        principal.subject,
                        created_agent_id,
                    )
                    logger.info(
                        "rolled back orphan agent %s after expert save failure",
                        created_agent_id,
                    )
                except AgentScopeError as cleanup_exc:
                    logger.error(
                        "failed to cleanup orphan agent %s: %s",
                        created_agent_id,
                        cleanup_exc,
                    )
                    try:
                        orphan_record_id = self._store.record_orphan_agent(
                            agent_id=created_agent_id,
                            owner_id=principal.subject,
                            error=str(cleanup_exc),
                        )
                    except Exception as record_exc:  # noqa: BLE001
                        logger.error(
                            "failed to record orphan agent %s: %s",
                            created_agent_id,
                            record_exc,
                        )
            extra: dict[str, Any] = {}
            if created_agent_id is not None:
                extra["agent_id"] = created_agent_id
            if orphan_record_id is not None:
                extra["orphan_record_id"] = orphan_record_id
            raise ExpertServiceError(
                f"failed to persist expert: {exc}",
                status_code=500,
                error_code="PERSIST_FAILED",
                extra=extra,
            ) from exc
        return self._to_view(expert, check_health=True)

    def update_expert(
        self,
        principal: Principal,
        expert_id: str,
        body: UpdateExpertRequest,
    ) -> ExpertView:
        del principal
        expert = self._store.get_expert(expert_id, include_archived=True)
        if expert is None or expert.deleted_at is not None:
            raise ExpertServiceError("expert not found", status_code=404)
        data = body.model_dump(exclude_unset=True)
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
        return self._to_view(expert, check_health=True)

    def archive_expert(self, principal: Principal, expert_id: str) -> ExpertView:
        expert = self._store.soft_delete_expert(expert_id)
        if expert is None:
            raise ExpertServiceError("expert not found", status_code=404)
        if self._authz_service is not None:
            self._authz_service.on_expert_archived(
                expert_id,
                actor_id=principal.subject,
            )
        return self._to_view(expert, check_health=False)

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

"""Expert application service."""

from __future__ import annotations

import logging

from agentscope_extensions.adapters.agentscope.client import (
    AgentScopeClient,
    AgentScopeError,
)
from agentscope_extensions.auth.principal import Principal
from agentscope_extensions.config import Settings
from agentscope_extensions.experts.models import (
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
    def __init__(self, message: str, *, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


class ExpertService:
    def __init__(
        self,
        store: ExpertStore,
        agentscope: AgentScopeClient,
        settings: Settings,
    ) -> None:
        self._store = store
        self._agentscope = agentscope
        self._settings = settings

    def debug_url(self, agent_id: str) -> str:
        path = self._settings.native_ui_agent_path_template.format(agent_id=agent_id)
        return self._settings.native_ui_base_url.rstrip("/") + path

    def _to_view(self, expert: Expert, *, check_health: bool) -> ExpertView:
        healthy: bool | None = None
        if check_health:
            try:
                healthy = self._agentscope.agent_visible(
                    expert.owner_id,
                    expert.agent_id,
                )
            except AgentScopeError as exc:
                logger.warning("binding health check failed: %s", exc)
                healthy = False
        return ExpertView(
            **expert.model_dump(),
            binding_healthy=healthy,
            debug_url=self.debug_url(expert.agent_id),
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

    def get_expert(self, principal: Principal, expert_id: str) -> ExpertView:
        del principal
        expert = self._store.get_expert(expert_id)
        if expert is None:
            raise ExpertServiceError("expert not found", status_code=404)
        return self._to_view(expert, check_health=True)

    def create_expert(
        self,
        principal: Principal,
        body: CreateExpertRequest,
    ) -> ExpertView:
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
                raise ExpertServiceError(
                    f"AgentScope unavailable: {exc}",
                    status_code=502,
                ) from exc
            if not visible:
                raise ExpertServiceError(
                    "agent_id not visible to caller",
                    status_code=400,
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
                raise ExpertServiceError(
                    str(exc),
                    status_code=exc.status_code or 502,
                ) from exc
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
            raise ExpertServiceError(
                f"failed to persist expert: {exc}",
                status_code=500,
            ) from exc
        return self._to_view(expert, check_health=True)

    def update_expert(
        self,
        principal: Principal,
        expert_id: str,
        body: UpdateExpertRequest,
    ) -> ExpertView:
        del principal
        expert = self._store.get_expert(expert_id)
        if expert is None:
            raise ExpertServiceError("expert not found", status_code=404)
        data = body.model_dump(exclude_unset=True)
        for key, value in data.items():
            setattr(expert, key, value)
        try:
            self._store.update_expert(expert)
        except Exception as exc:
            raise ExpertServiceError(
                f"failed to update expert: {exc}",
                status_code=500,
            ) from exc
        return self._to_view(expert, check_health=True)

    def archive_expert(self, principal: Principal, expert_id: str) -> ExpertView:
        del principal
        expert = self._store.soft_delete_expert(expert_id)
        if expert is None:
            raise ExpertServiceError("expert not found", status_code=404)
        return self._to_view(expert, check_health=False)

    def delete_expert(self, principal: Principal, expert_id: str) -> ExpertView:
        """Soft-delete (archive) per product blueprint."""
        return self.archive_expert(principal, expert_id)

    # taxonomy
    def create_category(self, body: TaxonomyCreateRequest) -> Category:
        now = utc_now()
        return self._store.create_category(
            Category(id=new_id("cat"), name=body.name, created_at=now, updated_at=now),
        )

    def list_categories(self) -> list[Category]:
        return self._store.list_categories()

    def delete_category(self, category_id: str) -> None:
        if not self._store.delete_category(category_id):
            raise ExpertServiceError("category not found", status_code=404)

    def create_folder(self, body: TaxonomyCreateRequest) -> Folder:
        now = utc_now()
        return self._store.create_folder(
            Folder(
                id=new_id("fld"),
                name=body.name,
                category_id=body.category_id,
                created_at=now,
                updated_at=now,
            ),
        )

    def list_folders(self) -> list[Folder]:
        return self._store.list_folders()

    def delete_folder(self, folder_id: str) -> None:
        if not self._store.delete_folder(folder_id):
            raise ExpertServiceError("folder not found", status_code=404)

    def create_tag(self, body: TaxonomyCreateRequest) -> Tag:
        now = utc_now()
        return self._store.create_tag(
            Tag(id=new_id("tag"), name=body.name, created_at=now, updated_at=now),
        )

    def list_tags(self) -> list[Tag]:
        return self._store.list_tags()

    def delete_tag(self, tag_id: str) -> None:
        if not self._store.delete_tag(tag_id):
            raise ExpertServiceError("tag not found", status_code=404)

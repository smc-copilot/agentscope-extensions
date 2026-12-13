"""Expert governance overview.

Separate prefix from ``/api/v1/experts`` so the first-screen summary never
collides with the ``{expert_id}`` detail route.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from agentscope_extensions.auth.deps import require_governance_manager
from agentscope_extensions.auth.principal import Principal
from agentscope_extensions.experts.governance import (
    DEFAULT_PAGE_SIZE,
    GovernanceFilters,
    GovernanceService,
)
from agentscope_extensions.experts.models import (
    ExpertStatus,
    GovernanceOverview,
    RelationState,
)

router = APIRouter(prefix="/api/v1/expert-governance", tags=["expert-governance"])


def get_service(request: Request) -> GovernanceService:
    service = getattr(request.app.state, "governance_service", None)
    if service is None:
        raise RuntimeError("governance_service is not configured")
    return service


@router.get("/overview", response_model=GovernanceOverview)
def overview(
    principal: Annotated[Principal, Depends(require_governance_manager)],
    service: Annotated[GovernanceService, Depends(get_service)],
    q: Annotated[str | None, Query()] = None,
    category_id: Annotated[str | None, Query()] = None,
    folder_id: Annotated[str | None, Query()] = None,
    tag_id: Annotated[str | None, Query()] = None,
    owner_id: Annotated[str | None, Query()] = None,
    status: Annotated[ExpertStatus | None, Query()] = None,
    relation: Annotated[RelationState | None, Query()] = None,
    include_archived: Annotated[bool, Query()] = False,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1)] = DEFAULT_PAGE_SIZE,
) -> GovernanceOverview:
    return service.overview(
        principal,
        GovernanceFilters(
            q=q,
            category_id=category_id,
            folder_id=folder_id,
            tag_id=tag_id,
            owner_id=owner_id,
            status=status,
            relation=relation,
            include_archived=include_archived,
            page=page,
            page_size=page_size,
        ),
    )

"""Category / folder / tag routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request

from agentscope_extensions.auth.deps import require_governance_manager
from agentscope_extensions.auth.principal import Principal
from agentscope_extensions.experts.models import (
    Category,
    Folder,
    Tag,
    TaxonomyCreateRequest,
)
from agentscope_extensions.experts.service import ExpertService, ExpertServiceError

router = APIRouter(prefix="/api/v1/taxonomies", tags=["taxonomies"])


def get_service(request: Request) -> ExpertService:
    service = getattr(request.app.state, "expert_service", None)
    if service is None:
        raise RuntimeError("expert_service is not configured")
    return service


def _map_error(exc: ExpertServiceError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=exc.to_detail())


@router.get("/categories", response_model=list[Category])
def list_categories(
    principal: Annotated[Principal, Depends(require_governance_manager)],
    service: Annotated[ExpertService, Depends(get_service)],
) -> list[Category]:
    del principal
    return service.list_categories()


@router.post("/categories", response_model=Category, status_code=201)
def create_category(
    body: TaxonomyCreateRequest,
    principal: Annotated[Principal, Depends(require_governance_manager)],
    service: Annotated[ExpertService, Depends(get_service)],
) -> Category:
    del principal
    try:
        return service.create_category(body)
    except ExpertServiceError as exc:
        raise _map_error(exc) from exc


@router.delete("/categories/{category_id}", status_code=204)
def delete_category(
    category_id: str,
    principal: Annotated[Principal, Depends(require_governance_manager)],
    service: Annotated[ExpertService, Depends(get_service)],
) -> None:
    del principal
    try:
        service.delete_category(category_id)
    except ExpertServiceError as exc:
        raise _map_error(exc) from exc


@router.get("/folders", response_model=list[Folder])
def list_folders(
    principal: Annotated[Principal, Depends(require_governance_manager)],
    service: Annotated[ExpertService, Depends(get_service)],
) -> list[Folder]:
    del principal
    return service.list_folders()


@router.post("/folders", response_model=Folder, status_code=201)
def create_folder(
    body: TaxonomyCreateRequest,
    principal: Annotated[Principal, Depends(require_governance_manager)],
    service: Annotated[ExpertService, Depends(get_service)],
) -> Folder:
    del principal
    try:
        return service.create_folder(body)
    except ExpertServiceError as exc:
        raise _map_error(exc) from exc


@router.delete("/folders/{folder_id}", status_code=204)
def delete_folder(
    folder_id: str,
    principal: Annotated[Principal, Depends(require_governance_manager)],
    service: Annotated[ExpertService, Depends(get_service)],
) -> None:
    del principal
    try:
        service.delete_folder(folder_id)
    except ExpertServiceError as exc:
        raise _map_error(exc) from exc


@router.get("/tags", response_model=list[Tag])
def list_tags(
    principal: Annotated[Principal, Depends(require_governance_manager)],
    service: Annotated[ExpertService, Depends(get_service)],
) -> list[Tag]:
    del principal
    return service.list_tags()


@router.post("/tags", response_model=Tag, status_code=201)
def create_tag(
    body: TaxonomyCreateRequest,
    principal: Annotated[Principal, Depends(require_governance_manager)],
    service: Annotated[ExpertService, Depends(get_service)],
) -> Tag:
    del principal
    try:
        return service.create_tag(body)
    except ExpertServiceError as exc:
        raise _map_error(exc) from exc


@router.delete("/tags/{tag_id}", status_code=204)
def delete_tag(
    tag_id: str,
    principal: Annotated[Principal, Depends(require_governance_manager)],
    service: Annotated[ExpertService, Depends(get_service)],
) -> None:
    del principal
    try:
        service.delete_tag(tag_id)
    except ExpertServiceError as exc:
        raise _map_error(exc) from exc

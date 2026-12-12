"""Auth introspection routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from agentscope_extensions.auth.deps import get_principal
from agentscope_extensions.auth.principal import Principal

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.get("/me")
def me(principal: Annotated[Principal, Depends(get_principal)]) -> dict:
    return {
        "subject": principal.subject,
        "roles": [r.value for r in principal.roles],
        "display_name": principal.display_name,
        "can_manage_experts": principal.can_manage_experts(),
    }

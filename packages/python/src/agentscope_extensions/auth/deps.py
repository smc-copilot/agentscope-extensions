"""FastAPI dependencies for authenticated principals."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status

from agentscope_extensions.auth.principal import Principal
from agentscope_extensions.auth.verifiers import JwtVerifier


def get_verifier(request: Request) -> JwtVerifier:
    verifier = getattr(request.app.state, "jwt_verifier", None)
    if verifier is None:
        raise RuntimeError("jwt_verifier is not configured on the app")
    return verifier


async def get_principal(
    request: Request,
    verifier: Annotated[JwtVerifier, Depends(get_verifier)],
    authorization: Annotated[str | None, Header()] = None,
    x_user_id: Annotated[str | None, Header(alias="X-User-ID")] = None,
) -> Principal:
    """Resolve the caller from Bearer JWT only.

    A client-supplied ``X-User-ID`` must never override the verified subject.
    If present and different from ``sub``, the request is rejected.
    """
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bearer token required",
        )
    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bearer token required",
        )
    try:
        principal = verifier.verify(token)
    except Exception as exc:  # noqa: BLE001 — map all JWT failures to 401
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
        ) from exc

    if x_user_id is not None and x_user_id != "" and x_user_id != principal.subject:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="X-User-ID must not override verified identity",
        )
    request.state.principal = principal
    return principal


async def require_manager(
    principal: Annotated[Principal, Depends(get_principal)],
) -> Principal:
    if not principal.can_manage_experts():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="platform_admin or expert_developer role required",
        )
    return principal

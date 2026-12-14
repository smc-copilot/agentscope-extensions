"""Auth introspection and test-only mock token helper.

Casdoor login / JWT authenticity are AgentScope native responsibilities.
This router only exposes principal introspection and a mock token mint for
local Console / unit tests.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from agentscope_extensions.auth.deps import get_principal, get_settings, require_manager
from agentscope_extensions.auth.principal import ActorContext, Principal, Role
from agentscope_extensions.auth.verifiers import MockJwtVerifier
from agentscope_extensions.config import Settings

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


class MockTokenRequest(BaseModel):
    subject: str = "dev-user"
    roles: list[Role] = Field(default_factory=lambda: [Role.EXPERT_DEVELOPER])
    name: str | None = "Developer"
    actor_context: str | None = None


@router.get("/me")
def me(
    principal: Annotated[Principal, Depends(get_principal)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict:
    gate = settings.member_gate
    return {
        "subject": principal.subject,
        "roles": [r.value for r in principal.roles],
        "display_name": principal.display_name,
        "dept_id": principal.dept_id,
        "actor_context": principal.actor_context.value,
        "can_manage_experts": principal.can_manage_experts(),
        "can_approve": principal.can_approve_subscriptions(),
        "auth_source": principal.raw_claims.get("source", "mock_bearer"),
        "member_status": principal.raw_claims.get("member_status", "not_enabled"),
        "platform_roles": principal.raw_claims.get("platform_roles", []),
        "mapping_status": principal.raw_claims.get("mapping_status", "not_enabled"),
        "member_version": principal.raw_claims.get("member_version"),
        "member_gate": gate,
        "role_source": "member_table" if gate == "on" else "forwarded_header",
    }


@router.get("/identity-contract")
def identity_contract(
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict:
    """Document how Extension expects trusted identity from AgentScope."""
    return {
        "auth_mode": settings.auth_mode,
        "casdoor_owner": "agentscope_native_identity_integration",
        "extension_role": "consume_trusted_principal_and_authorize_expert_ops",
        "identity_chains": {
            "admin": "Expert Console management entry → Admin Actor",
            "runtime": "External Agent → AgentScope → Runtime Employee",
        },
        "forwarded_headers": [
            "X-AS-Identity-Proof",
            "X-AS-User-Subject",
            "X-AS-User-Roles",
            "X-AS-User-Name",
            "X-AS-User-Dept",
            "X-AS-Actor-Context",
        ],
        "rejected": [
            "client-supplied X-User-ID as authentication",
            "external employee Header as Console admin login",
            "undifferentiated user_id mixing admin and runtime",
        ],
        "mock_note": "ASEXT_AUTH_MODE=mock is for tests/local only",
    }


@router.post("/mock-token")
def issue_mock_token(
    body: MockTokenRequest,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, str]:
    """Dev/test only — not a Casdoor substitute."""
    if settings.auth_mode != "mock":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="mock-token only when ASEXT_AUTH_MODE=mock",
        )
    verifier = request.app.state.jwt_verifier
    if not isinstance(verifier, MockJwtVerifier):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="mock verifier not configured",
        )
    ctx: ActorContext | None = None
    if body.actor_context:
        try:
            ctx = ActorContext(body.actor_context)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="actor_context must be admin or runtime",
            ) from exc
    token = verifier.issue(
        subject=body.subject,
        roles=body.roles,
        name=body.name,
        actor_context=ctx,
    )
    return {"access_token": token, "token_type": "Bearer"}


@router.get("/gate-check")
def gate_check(
    principal: Annotated[Principal, Depends(require_manager)],
) -> dict[str, bool]:
    return {"allowed": principal.can_manage_experts()}

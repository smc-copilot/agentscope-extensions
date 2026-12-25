"""FastAPI application factory for Phase 1 Expert API."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from agentscope_extensions.adapters.agentscope.client import AgentScopeClient
from agentscope_extensions.api.routes_accounts import router as accounts_router
from agentscope_extensions.api.routes_auth import router as auth_router
from agentscope_extensions.api.routes_authz import router as authz_router
from agentscope_extensions.api.routes_experts import router as experts_router
from agentscope_extensions.api.routes_governance import router as governance_router
from agentscope_extensions.api.routes_invocation import router as invocation_router
from agentscope_extensions.api.routes_members import router as members_router
from agentscope_extensions.api.routes_resources import router as resources_router
from agentscope_extensions.api.routes_sessions import router as sessions_router
from agentscope_extensions.api.routes_taxonomies import router as taxonomies_router
from agentscope_extensions.api.workbench import router as workbench_router
from agentscope_extensions.api.workbench_drafts import router as draft_router
from agentscope_extensions.auth.verifiers import MockJwtVerifier, build_verifier
from agentscope_extensions.authz.decision import AuthzDecisionService
from agentscope_extensions.authz.epoch import AuthEpochService
from agentscope_extensions.authz.members import MemberService
from agentscope_extensions.authz.service import AuthzService
from agentscope_extensions.authz.store import AuthzStore
from agentscope_extensions.config import Settings, get_settings
from agentscope_extensions.experts.db import ConnectionGuard, connect, migrate
from agentscope_extensions.experts.governance import GovernanceService
from agentscope_extensions.experts.service import ExpertService
from agentscope_extensions.experts.store import ExpertStore
from agentscope_extensions.resources.assembly_service import AssemblyService
from agentscope_extensions.resources.delegation import (
    ConfiguredDelegationProvider,
    NoopDelegationProvider,
)
from agentscope_extensions.resources.hooks import make_assembly_hook
from agentscope_extensions.resources.knowledge import ConfiguredKnowledgeProvider
from agentscope_extensions.resources.mcp_proxy import router as mcp_proxy_router
from agentscope_extensions.resources.plan_service import PlanService
from agentscope_extensions.resources.store import ResourceStore
from agentscope_extensions.runtime.invocation import InvocationService
from agentscope_extensions.runtime.memory import HindsightClient
from agentscope_extensions.runtime.store import InvocationStore
from agentscope_extensions.sessions.binding import SessionBindingService
from agentscope_extensions.storage.postgres import open_postgres


def _build_agentscope_client(settings: Settings) -> AgentScopeClient:
    return AgentScopeClient(
        settings.agentscope_base_url,
        timeout=settings.agentscope_timeout_seconds,
        identity_mode=settings.agentscope_identity_mode,
        basic_user=settings.agentscope_basic_user,
        basic_password=settings.agentscope_basic_password,
        tls_verify=settings.agentscope_tls_verify,
        origin=settings.agentscope_origin,
    )


def create_app(
    settings: Settings | None = None,
    *,
    jwt_verifier: MockJwtVerifier | None = None,
    agentscope_client: AgentScopeClient | None = None,
    sqlite_path: Path | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    # Re-run production guards when Settings was constructed with overrides.
    if settings.env == "production":
        Settings.model_validate(settings.model_dump())

    db_path = sqlite_path or settings.sqlite_path
    if settings.storage_backend == "postgresql":
        conn = open_postgres(settings.database_url)
    else:
        conn = connect(db_path)
        migrate(conn)
    guard = ConnectionGuard(conn)
    store = ExpertStore(guard)
    authz_store = AuthzStore(guard)
    redis_client = None
    if settings.redis_url:
        try:
            import redis

            redis_client = redis.from_url(settings.redis_url)
        except Exception:
            redis_client = None
    epoch_service = AuthEpochService(
        authz_store,
        redis_client,
        require_redis=settings.require_redis_epoch,
    )
    authz_service = AuthzService(
        authz_store,
        AuthzDecisionService(authz_store, expert_store=store, epoch=epoch_service),
        epoch=epoch_service,
    )
    member_service = MemberService(authz_store, settings=settings)
    if settings.member_gate == "on" and settings.bootstrap_admin_subject:
        member_service.bootstrap_admin(
            settings.bootstrap_admin_subject.strip(),
            password=settings.bootstrap_admin_password,
        )
    session_binding_service = SessionBindingService(
        authz_store,
        authz_service,
        epoch_service,
        settings=settings,
    )
    as_client = agentscope_client or _build_agentscope_client(settings)
    verifier = jwt_verifier or build_verifier(settings)
    owns_client = agentscope_client is None

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        yield
        if owns_client:
            as_client.close()
        conn.close()

    invocation_store = InvocationStore(guard)
    resource_store = ResourceStore(guard)
    plan_service = PlanService(resource_store, store)
    weknora = (settings.weknora_base_url or "").strip()
    delegation_url = (settings.delegation_base_url or "").strip()
    assembly_service = AssemblyService(
        resource_store,
        session_binding_service,
        as_client,
        authz_store,
        extension_base_url=settings.extension_base_url,
        settings=settings,
        knowledge=ConfiguredKnowledgeProvider(weknora) if weknora else None,
        delegation=(
            ConfiguredDelegationProvider(delegation_url)
            if delegation_url
            else NoopDelegationProvider()
        ),
    )
    assembly_hook = make_assembly_hook(assembly_service)
    invocation_service = InvocationService(
        invocation_store,
        authz_service,
        session_binding_service,
        store,
        as_client,
        authz_store,
        assembly_hook=assembly_hook,
        settings=settings,
        members=member_service,
    )

    app = FastAPI(
        title="AgentScope Extensions Expert API",
        version="0.7.0",
        description=(
            "Phase 1 expert management API. "
            "Create retries are not idempotent; check the list and orphan_agents "
            "before retrying a failed create."
        ),
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.state.settings = settings
    app.state.db = conn
    app.state.db_guard = guard
    app.state.jwt_verifier = verifier
    app.state.agentscope_client = as_client
    app.state.expert_store = store
    governance_service = GovernanceService(store, as_client, settings)
    governance_service.bind_members(member_service)
    app.state.governance_service = governance_service
    app.state.expert_service = ExpertService(
        store,
        as_client,
        settings,
        authz_service=authz_service,
        governance=governance_service,
    )
    app.state.authz_store = authz_store
    app.state.authz_service = authz_service
    app.state.member_service = member_service
    app.state.auth_epoch_service = epoch_service
    app.state.session_binding_service = session_binding_service
    app.state.invocation_store = invocation_store
    app.state.invocation_service = invocation_service
    app.state.resource_store = resource_store
    app.state.plan_service = plan_service
    app.state.assembly_service = assembly_service
    app.state.hindsight = HindsightClient(settings.hindsight_base_url)

    app.include_router(auth_router)
    app.include_router(authz_router)
    app.include_router(accounts_router)
    app.include_router(members_router)
    app.include_router(sessions_router)
    app.include_router(experts_router)
    app.include_router(governance_router)
    app.include_router(workbench_router)
    app.include_router(draft_router)
    app.include_router(taxonomies_router)
    app.include_router(invocation_router)
    app.include_router(resources_router)
    app.include_router(mcp_proxy_router)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


def main() -> None:
    import uvicorn

    uvicorn.run(
        "agentscope_extensions.api.app:create_app",
        factory=True,
        host="0.0.0.0",
        port=8080,
        reload=False,
    )

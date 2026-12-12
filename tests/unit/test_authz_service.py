"""AuthzService workflow tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from agentscope_extensions.auth.principal import Principal, Role
from agentscope_extensions.authz.decision import AuthzDecisionService
from agentscope_extensions.authz.models import DecisionResult, Permission
from agentscope_extensions.authz.service import AuthzError, AuthzService
from agentscope_extensions.authz.store import AuthzStore
from agentscope_extensions.experts.db import ConnectionGuard, connect, migrate

pytestmark = pytest.mark.unit

EXPERT_ID = "exp_svc001"


@pytest.fixture
def authz_service(tmp_path: Path) -> AuthzService:
    conn = connect(tmp_path / "svc.db")
    migrate(conn)
    store = AuthzStore(ConnectionGuard(conn))
    return AuthzService(store, AuthzDecisionService(store))


def test_self_approval_rejected(authz_service: AuthzService) -> None:
    employee = Principal(subject="emp-self", roles=[Role.EMPLOYEE])
    req = authz_service.request_subscription(employee, EXPERT_ID, reason="need it")
    with pytest.raises(AuthzError, match="self-approval"):
        authz_service.approve(employee, req.request_id)


def test_approval_grants_discover_invoke(authz_service: AuthzService) -> None:
    employee = Principal(subject="emp-a", roles=[Role.EMPLOYEE])
    admin = Principal(subject="adm-1", roles=[Role.PLATFORM_ADMIN])
    req = authz_service.request_subscription(employee, EXPERT_ID)
    authz_service.approve(admin, req.request_id, comment="ok")
    result = authz_service.decision.decide(employee, EXPERT_ID, Permission.INVOKE)
    assert result.result == DecisionResult.ALLOW
    discover = authz_service.decision.decide(
        employee,
        EXPERT_ID,
        Permission.DISCOVER,
    )
    assert discover.result == DecisionResult.ALLOW
    manage = authz_service.decision.decide(employee, EXPERT_ID, Permission.MANAGE)
    assert manage.result == DecisionResult.DENY

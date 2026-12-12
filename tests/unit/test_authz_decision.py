"""Authorization decision matrix unit tests."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from agentscope_extensions.auth.principal import Principal, Role
from agentscope_extensions.authz.decision import AuthzDecisionService
from agentscope_extensions.authz.models import (
    DecisionResult,
    Grant,
    GrantStatus,
    Permission,
    SubjectType,
)
from agentscope_extensions.authz.store import AuthzStore
from agentscope_extensions.experts.db import ConnectionGuard, connect, migrate

pytestmark = pytest.mark.unit

EXPERT_ID = "exp_test001"


@pytest.fixture
def authz_store(tmp_path: Path) -> AuthzStore:
    conn = connect(tmp_path / "authz.db")
    migrate(conn)
    return AuthzStore(ConnectionGuard(conn))


@pytest.fixture
def decision(authz_store: AuthzStore) -> AuthzDecisionService:
    return AuthzDecisionService(authz_store)


def _employee(subject: str = "emp-1") -> Principal:
    return Principal(subject=subject, roles=[Role.EMPLOYEE], dept_id="dept-a")


def test_default_deny(decision: AuthzDecisionService) -> None:
    result = decision.decide(_employee(), EXPERT_ID, Permission.INVOKE)
    assert result.result == DecisionResult.DENY
    assert "default_deny" in result.reasons


def test_employee_grant_allows_invoke(
    authz_store: AuthzStore,
    decision: AuthzDecisionService,
) -> None:
    grant = Grant.new(
        subject_type=SubjectType.EMPLOYEE,
        subject_id="emp-1",
        expert_id=EXPERT_ID,
        permission=Permission.INVOKE,
    )
    authz_store.create_grant(grant)
    result = decision.decide(_employee(), EXPERT_ID, Permission.INVOKE)
    assert result.result == DecisionResult.ALLOW
    assert grant.grant_id in result.sources


def test_explicit_deny_beats_allow(
    authz_store: AuthzStore,
    decision: AuthzDecisionService,
) -> None:
    allow = Grant.new(
        subject_type=SubjectType.EMPLOYEE,
        subject_id="emp-1",
        expert_id=EXPERT_ID,
        permission=Permission.INVOKE,
    )
    deny = Grant.new(
        subject_type=SubjectType.EMPLOYEE,
        subject_id="emp-1",
        expert_id=EXPERT_ID,
        permission=Permission.INVOKE,
        status=GrantStatus.DENIED,
    )
    authz_store.create_grant(allow)
    authz_store.create_grant(deny)
    result = decision.decide(_employee(), EXPERT_ID, Permission.INVOKE)
    assert result.result == DecisionResult.DENY
    assert deny.grant_id in result.sources


def test_revoke_barrier_blocks_allow(
    authz_store: AuthzStore,
    decision: AuthzDecisionService,
) -> None:
    grant = Grant.new(
        subject_type=SubjectType.EMPLOYEE,
        subject_id="emp-1",
        expert_id=EXPERT_ID,
        permission=Permission.INVOKE,
    )
    authz_store.create_grant(grant)
    authz_store.set_revoke_barrier(
        SubjectType.EMPLOYEE,
        "emp-1",
        EXPERT_ID,
        Permission.INVOKE,
        reason="revoked",
    )
    result = decision.decide(_employee(), EXPERT_ID, Permission.INVOKE)
    assert result.result == DecisionResult.REVOKED


def test_expired_grant(
    authz_store: AuthzStore,
    decision: AuthzDecisionService,
) -> None:
    expired_at = datetime.now(UTC) - timedelta(hours=1)
    grant = Grant.new(
        subject_type=SubjectType.EMPLOYEE,
        subject_id="emp-1",
        expert_id=EXPERT_ID,
        permission=Permission.INVOKE,
        valid_until=expired_at,
    )
    authz_store.create_grant(grant)
    result = decision.decide(_employee(), EXPERT_ID, Permission.INVOKE)
    assert result.result == DecisionResult.EXPIRED


def test_subscription_permissions_only_discover_invoke(tmp_path: Path) -> None:
    from agentscope_extensions.authz.service import AuthzService

    conn = connect(tmp_path / "sub.db")
    migrate(conn)
    service = AuthzService(AuthzStore(ConnectionGuard(conn)))
    service.assert_subscription_permissions(
        [Permission.DISCOVER, Permission.INVOKE],
    )
    with pytest.raises(Exception, match="subscription cannot grant"):
        service.assert_subscription_permissions([Permission.MANAGE])

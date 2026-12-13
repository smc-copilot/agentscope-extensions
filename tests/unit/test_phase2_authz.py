"""PRD-02 V1.2 authorization: windows, deny, revoke, subscriptions."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agentscope_extensions.auth.principal import Principal, Role
from agentscope_extensions.authz.decision import AuthzDecisionService
from agentscope_extensions.authz.models import (
    DecisionResult,
    Grant,
    GrantStatus,
    Permission,
    SubjectType,
)
from agentscope_extensions.authz.service import AuthzError, AuthzService
from agentscope_extensions.authz.store import AuthzStore
from agentscope_extensions.experts.db import ConnectionGuard, connect, migrate
from agentscope_extensions.experts.models import Expert, ExpertStatus, utc_now
from agentscope_extensions.experts.store import ExpertStore

pytestmark = pytest.mark.unit

EXPERT_ID = "exp_phase2"


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def authz_store(tmp_path: Path) -> AuthzStore:
    conn = connect(tmp_path / "phase2.db")
    migrate(conn)
    return AuthzStore(ConnectionGuard(conn))


@pytest.fixture
def decision(authz_store: AuthzStore) -> AuthzDecisionService:
    return AuthzDecisionService(authz_store)


def _employee(subject: str = "emp-1") -> Principal:
    return Principal(subject=subject, roles=[Role.EMPLOYEE], dept_id="dept-a")


def _grant(
    *,
    subject_type: SubjectType = SubjectType.EMPLOYEE,
    subject_id: str = "emp-1",
    permission: Permission = Permission.INVOKE,
    status: GrantStatus = GrantStatus.ACTIVE,
    valid_from: datetime | None = None,
    valid_until: datetime | None = None,
) -> Grant:
    return Grant.new(
        subject_type=subject_type,
        subject_id=subject_id,
        expert_id=EXPERT_ID,
        permission=permission,
        status=status,
        valid_from=valid_from,
        valid_until=valid_until,
    )


def test_future_window_does_not_allow(
    authz_store: AuthzStore,
    decision: AuthzDecisionService,
) -> None:
    now = datetime.now(UTC)
    grant = _grant(
        valid_from=now + timedelta(hours=1),
        valid_until=now + timedelta(hours=2),
    )
    authz_store.create_grant(grant)
    result = decision.decide(_employee(), EXPERT_ID, Permission.INVOKE)
    assert result.result == DecisionResult.DENY


def test_expired_allow_does_not_allow(
    authz_store: AuthzStore,
    decision: AuthzDecisionService,
) -> None:
    now = datetime.now(UTC)
    grant = _grant(
        valid_from=now - timedelta(hours=2),
        valid_until=now - timedelta(seconds=1),
    )
    authz_store.create_grant(grant)
    result = decision.decide(_employee(), EXPERT_ID, Permission.INVOKE)
    assert result.result == DecisionResult.EXPIRED


def test_valid_deny_beats_other_allows(
    authz_store: AuthzStore,
    decision: AuthzDecisionService,
) -> None:
    now = datetime.now(UTC)
    allow = _grant(
        subject_type=SubjectType.DEPARTMENT,
        subject_id="dept-a",
        valid_from=now - timedelta(minutes=5),
        valid_until=now + timedelta(hours=1),
    )
    deny = _grant(
        status=GrantStatus.DENIED,
        valid_from=now - timedelta(minutes=5),
        valid_until=now + timedelta(hours=1),
    )
    authz_store.create_grant(allow)
    authz_store.create_grant(deny)
    result = decision.decide(_employee(), EXPERT_ID, Permission.INVOKE)
    assert result.result == DecisionResult.DENY
    assert deny.grant_id in result.sources


def test_expired_deny_does_not_block_allow(
    authz_store: AuthzStore,
    decision: AuthzDecisionService,
) -> None:
    now = datetime.now(UTC)
    allow = _grant(subject_type=SubjectType.DEPARTMENT, subject_id="dept-a")
    deny = _grant(status=GrantStatus.DENIED, valid_until=now - timedelta(minutes=1))
    authz_store.create_grant(allow)
    authz_store.create_grant(deny)
    result = decision.decide(_employee(), EXPERT_ID, Permission.INVOKE)
    assert result.result == DecisionResult.ALLOW
    assert allow.grant_id in result.sources


def test_revoking_employee_grant_leaves_department_allow(
    authz_store: AuthzStore,
    decision: AuthzDecisionService,
) -> None:
    employee = _grant()
    department = _grant(subject_type=SubjectType.DEPARTMENT, subject_id="dept-a")
    authz_store.create_grant(employee)
    authz_store.create_grant(department)
    authz_store.revoke_grant(employee.grant_id, reason="removed")
    authz_store.set_revoke_barrier(
        SubjectType.EMPLOYEE,
        "emp-1",
        EXPERT_ID,
        Permission.INVOKE,
        reason="removed",
    )
    result = decision.decide(_employee(), EXPERT_ID, Permission.INVOKE)
    assert result.result == DecisionResult.ALLOW
    assert department.grant_id in result.sources
    assert employee.grant_id not in result.sources


def test_draft_invoke_denied_discover_follows_grant(tmp_path: Path) -> None:
    conn = connect(tmp_path / "draft.db")
    migrate(conn)
    guard = ConnectionGuard(conn)
    experts = ExpertStore(guard)
    authz_store = AuthzStore(guard)
    now = utc_now()
    experts.create_expert(
        Expert(
            expert_id=EXPERT_ID,
            agent_id="agent_draft",
            name="Draft",
            owner_id="admin",
            status=ExpertStatus.DRAFT,
            created_at=now,
            updated_at=now,
        )
    )
    decision = AuthzDecisionService(authz_store, expert_store=experts)
    grant = _grant(permission=Permission.DISCOVER)
    invoke = _grant(permission=Permission.INVOKE)
    authz_store.create_grant(grant)
    authz_store.create_grant(invoke)
    discover = decision.decide(_employee(), EXPERT_ID, Permission.DISCOVER)
    denied = decision.decide(_employee(), EXPERT_ID, Permission.INVOKE)
    assert discover.result == DecisionResult.ALLOW
    assert denied.result == DecisionResult.DENY
    assert "EXPERT_NOT_ACTIVE" in denied.reasons


def test_grant_window_and_manage_rejected(
    client: TestClient,
    admin_token: str,
) -> None:
    created = client.post(
        "/api/v1/experts",
        headers=_auth(admin_token),
        json={"name": "Window", "description": "", "status": "active"},
    )
    assert created.status_code == 201, created.text
    expert_id = created.json()["expert_id"]
    start = "2026-01-01T00:00:00+00:00"
    same = client.post(
        f"/api/v1/experts/{expert_id}/grants",
        headers=_auth(admin_token),
        json={
            "subject_type": "employee",
            "subject_id": "user-employee",
            "permission": "expert:discover",
            "valid_from": start,
            "valid_until": start,
        },
    )
    assert same.status_code == 400
    manage = client.post(
        f"/api/v1/experts/{expert_id}/grants",
        headers=_auth(admin_token),
        json={
            "subject_type": "employee",
            "subject_id": "user-employee",
            "permission": "expert:manage",
        },
    )
    assert manage.status_code == 400
    ok = client.post(
        f"/api/v1/experts/{expert_id}/grants",
        headers=_auth(admin_token),
        json={
            "subject_type": "employee",
            "subject_id": "user-employee",
            "permission": "expert:discover",
            "valid_from": "2026-01-01T00:00:00+08:00",
            "valid_until": "2026-06-01T00:00:00+08:00",
            "effect": "allow",
        },
    )
    assert ok.status_code == 201, ok.text
    body = ok.json()
    assert body["valid_from"].startswith("2025-12-31T16:00:00")
    assert body["status"] == "active"


def test_subscription_cancel_of_approved_is_conflict(
    client: TestClient,
    admin_token: str,
    employee_token: str,
    approver_token: str,
) -> None:
    created = client.post(
        "/api/v1/experts",
        headers=_auth(admin_token),
        json={"name": "Sub", "description": "", "status": "active"},
    )
    expert_id = created.json()["expert_id"]
    sub = client.post(
        "/api/v1/subscription-requests",
        headers=_auth(employee_token),
        json={"expert_id": expert_id},
    )
    request_id = sub.json()["request_id"]
    approved = client.post(
        f"/api/v1/subscription-requests/{request_id}/approve",
        headers=_auth(approver_token),
        json={"comment": "ok"},
    )
    assert approved.status_code == 200, approved.text
    cancel = client.post(
        f"/api/v1/subscription-requests/{request_id}/cancel",
        headers=_auth(employee_token),
    )
    assert cancel.status_code == 409
    assert cancel.json()["detail"]["error_code"] == "SUBSCRIPTION_NOT_PENDING"


def test_approve_only_requested_subset(
    client: TestClient,
    admin_token: str,
    employee_token: str,
    approver_token: str,
) -> None:
    created = client.post(
        "/api/v1/experts",
        headers=_auth(admin_token),
        json={"name": "Subset", "description": "", "status": "active"},
    )
    expert_id = created.json()["expert_id"]
    sub = client.post(
        "/api/v1/subscription-requests",
        headers=_auth(employee_token),
        json={
            "expert_id": expert_id,
            "requested_permissions": ["expert:discover"],
        },
    )
    assert sub.status_code == 201, sub.text
    request_id = sub.json()["request_id"]
    too_wide = client.post(
        f"/api/v1/subscription-requests/{request_id}/approve",
        headers=_auth(approver_token),
        json={"permissions": ["expert:discover", "expert:invoke"]},
    )
    assert too_wide.status_code == 400
    ok = client.post(
        f"/api/v1/subscription-requests/{request_id}/approve",
        headers=_auth(approver_token),
        json={
            "permissions": ["expert:discover"],
            "valid_until": "2027-01-01T00:00:00+00:00",
        },
    )
    assert ok.status_code == 200, ok.text
    grants = client.get(
        f"/api/v1/experts/{expert_id}/grants",
        headers=_auth(admin_token),
    )
    assert grants.status_code == 200
    perms = {item["permission"] for item in grants.json()}
    assert perms == {"expert:discover"}
    assert grants.json()[0]["valid_until"].startswith("2027-01-01T00:00:00")


def test_self_approve_still_forbidden(
    authz_store: AuthzStore,
) -> None:
    service = AuthzService(authz_store)
    owner = Principal(subject="emp-1", roles=[Role.DEPARTMENT_ADMIN])
    service.request_subscription(owner, EXPERT_ID)
    sub = authz_store.list_subscriptions(employee_id="emp-1")[0]
    with pytest.raises(AuthzError, match="self-approval"):
        service.approve(owner, sub.request_id)

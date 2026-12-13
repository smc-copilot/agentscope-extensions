"""Session assembly concurrency and invocation hook."""

from __future__ import annotations

import hashlib
import threading
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from agentscope_extensions.auth.principal import ActorContext, Principal, Role
from agentscope_extensions.authz.models import SessionBinding, SessionBindingStatus
from agentscope_extensions.config import Settings
from agentscope_extensions.experts.db import ConnectionGuard, connect, migrate
from agentscope_extensions.experts.models import Expert, ExpertStatus, new_id, utc_now
from agentscope_extensions.experts.store import ExpertStore
from agentscope_extensions.resources.assembly_service import AssemblyService
from agentscope_extensions.resources.hooks import make_assembly_hook
from agentscope_extensions.resources.models import (
    AssemblyState,
    DraftPlanBody,
    ResourceItemBody,
    ResourceKind,
    compute_plan_digest,
)
from agentscope_extensions.resources.plan_service import PlanService
from agentscope_extensions.resources.store import ResourceStore
from agentscope_extensions.runtime.invocation import InvocationError

pytestmark = pytest.mark.unit


def _principal() -> Principal:
    return Principal(
        subject="user-employee",
        roles=[Role.EMPLOYEE],
        actor_context=ActorContext.RUNTIME,
    )


def _binding(session_id: str, expert_id: str, agent_id: str) -> SessionBinding:
    return SessionBinding(
        session_id=session_id,
        expert_id=expert_id,
        agent_id=agent_id,
        employee_id="user-employee",
        workspace_id="ws_1",
        status=SessionBindingStatus.ACTIVE,
        created_at=utc_now(),
        updated_at=utc_now(),
    )


@pytest.fixture
def assembly_env(tmp_path: Path) -> dict[str, Any]:
    conn = connect(tmp_path / "asm.db")
    migrate(conn)
    guard = ConnectionGuard(conn)
    experts = ExpertStore(guard)
    resources = ResourceStore(guard)
    expert = Expert(
        expert_id=new_id("exp"),
        agent_id="agent_1",
        name="Asm Expert",
        description="",
        owner_id="admin",
        status=ExpertStatus.ACTIVE,
        category_id=None,
        folder_id=None,
        created_at=utc_now(),
        updated_at=utc_now(),
    )
    experts.create_expert(expert)
    digest = hashlib.sha256(b"skill").hexdigest()
    skill_dir = tmp_path / "skill"
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text("x", encoding="utf-8")
    resources.insert_asset_blob(path=str(skill_dir), digest=digest)
    items = [
        ResourceItemBody(
            kind=ResourceKind.SKILL,
            resource_ref="skill-a",
            digest=digest,
        ),
    ]
    plans = PlanService(resources, experts)
    plans.save_draft(
        expert.expert_id,
        DraftPlanBody(base_revision=0, items=items),
        actor_id="admin",
    )
    plans.activate(
        expert.expert_id,
        expected_digest=compute_plan_digest(items),
        actor_id="admin",
    )

    as_client = MagicMock()
    as_client.list_workspace_skills.return_value = []
    as_client.upload_workspace_skill.return_value = None
    as_client.add_workspace_mcp.return_value = None

    sessions = MagicMock()
    sessions.ensure_native_session.return_value = "native_sess"

    assembly = AssemblyService(
        resources,
        sessions,
        as_client,
        MagicMock(),
        extension_base_url="http://test",
        settings=Settings(auth_mode="mock", native_identity_mode="identity_dev_only"),
    )
    return {
        "expert": expert,
        "assembly": assembly,
        "as_client": as_client,
        "binding": _binding("sess_1", expert.expert_id, expert.agent_id),
    }


def test_concurrent_ensure_shares_assembly(assembly_env: dict[str, Any]) -> None:
    assembly: AssemblyService = assembly_env["assembly"]
    expert: Expert = assembly_env["expert"]
    binding = assembly_env["binding"]
    principal = _principal()
    results: list[str] = []
    barrier = threading.Barrier(2)

    def worker() -> None:
        barrier.wait()
        view = assembly.ensure_assembly(principal, expert, binding)
        results.append(view.assembly_id)

    t1 = threading.Thread(target=worker)
    t2 = threading.Thread(target=worker)
    t1.start()
    t2.start()
    t1.join(timeout=5)
    t2.join(timeout=5)
    assert len(results) == 2
    assert results[0] == results[1]
    assert results[0]


def test_push_skill_called_once(assembly_env: dict[str, Any]) -> None:
    assembly: AssemblyService = assembly_env["assembly"]
    expert: Expert = assembly_env["expert"]
    as_client = assembly_env["as_client"]
    principal = _principal()
    binding = assembly_env["binding"]
    assembly.ensure_assembly(principal, expert, binding)
    assert as_client.upload_workspace_skill.call_count == 1


def test_failed_assembly_blocks_hook(assembly_env: dict[str, Any]) -> None:
    assembly: AssemblyService = assembly_env["assembly"]
    expert: Expert = assembly_env["expert"]
    as_client = assembly_env["as_client"]
    as_client.upload_workspace_skill.side_effect = RuntimeError("boom")
    from agentscope_extensions.adapters.agentscope.client import AgentScopeError

    as_client.upload_workspace_skill.side_effect = AgentScopeError("fail")
    hook = make_assembly_hook(assembly)
    binding = assembly_env["binding"]
    with pytest.raises(InvocationError) as exc:
        hook(_principal(), expert, binding)
    assert exc.value.error_code == "ASSEMBLY_FAILED"

    view = assembly.ensure_assembly(_principal(), expert, binding)
    assert view.state == AssemblyState.FAILED

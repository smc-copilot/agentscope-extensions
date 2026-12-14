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
    plans.validate(expert.expert_id)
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
        "experts": experts,
        "resources": resources,
        "plans": plans,
        "assembly": assembly,
        "as_client": as_client,
        "sessions": sessions,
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


def test_observed_digest_is_not_copied_from_the_plan(
    assembly_env: dict[str, Any],
) -> None:
    assembly: AssemblyService = assembly_env["assembly"]
    resources = assembly_env["resources"]
    view = assembly.ensure_assembly(
        _principal(),
        assembly_env["expert"],
        assembly_env["binding"],
    )
    assert view.items
    observed = view.items[0].observed_digest
    assert observed
    assert observed != view.plan_digest
    grants = resources.list_grants(view.assembly_id)
    assert all(grant["permission"] != "knowledge:read" for grant in grants)


def test_old_session_keeps_locked_revision(assembly_env: dict[str, Any]) -> None:
    assembly: AssemblyService = assembly_env["assembly"]
    plans: PlanService = assembly_env["plans"]
    resources = assembly_env["resources"]
    expert: Expert = assembly_env["expert"]
    first = assembly.ensure_assembly(_principal(), expert, assembly_env["binding"])
    digest = hashlib.sha256(b"skill").hexdigest()
    later = [
        ResourceItemBody(
            kind=ResourceKind.SKILL,
            resource_ref="skill-b",
            digest=digest,
        ),
    ]
    plans.save_draft(
        expert.expert_id,
        DraftPlanBody(base_revision=first.revision, items=later),
        actor_id="admin",
    )
    plans.validate(expert.expert_id)
    plans.activate(
        expert.expert_id,
        expected_digest=compute_plan_digest(later),
        actor_id="admin",
    )
    again = assembly.ensure_assembly(_principal(), expert, assembly_env["binding"])
    assert again.revision == first.revision
    assert again.assembly_id == first.assembly_id
    fresh = assembly.ensure_assembly(
        _principal(),
        expert,
        _binding("sess_2", expert.expert_id, expert.agent_id),
    )
    assert fresh.revision != first.revision
    assert (
        resources.get_assembly(fresh.assembly_id)["plan_id"]
        != resources.get_assembly(first.assembly_id)["plan_id"]
    )


def test_no_plan_differs_from_plan_without_active_revision(
    assembly_env: dict[str, Any],
) -> None:
    assembly: AssemblyService = assembly_env["assembly"]
    experts = assembly_env["experts"]
    plans: PlanService = assembly_env["plans"]
    bare = Expert(
        expert_id=new_id("exp"),
        agent_id="agent_bare",
        name="Bare",
        description="",
        owner_id="admin",
        status=ExpertStatus.ACTIVE,
        category_id=None,
        folder_id=None,
        created_at=utc_now(),
        updated_at=utc_now(),
    )
    experts.create_expert(bare)
    empty = assembly.ensure_assembly(
        _principal(),
        bare,
        _binding("sess_bare", bare.expert_id, bare.agent_id),
    )
    assert empty.state == AssemblyState.READY
    assert empty.assembly_id == ""

    pending = Expert(
        expert_id=new_id("exp"),
        agent_id="agent_pending",
        name="Pending",
        description="",
        owner_id="admin",
        status=ExpertStatus.ACTIVE,
        category_id=None,
        folder_id=None,
        created_at=utc_now(),
        updated_at=utc_now(),
    )
    experts.create_expert(pending)
    plans.save_draft(
        pending.expert_id,
        DraftPlanBody(
            base_revision=0,
            items=[
                ResourceItemBody(kind=ResourceKind.SKILL, resource_ref="skill-a"),
            ],
        ),
        actor_id="admin",
    )
    failed = assembly.ensure_assembly(
        _principal(),
        pending,
        _binding("sess_pending", pending.expert_id, pending.agent_id),
    )
    assert failed.state == AssemblyState.FAILED
    assert failed.assembly_id == ""


def test_retry_prepares_again_without_chat(assembly_env: dict[str, Any]) -> None:
    assembly: AssemblyService = assembly_env["assembly"]
    client = assembly_env["as_client"]
    view = assembly.ensure_assembly(
        _principal(),
        assembly_env["expert"],
        assembly_env["binding"],
    )
    client.reset_mock()
    retried = assembly.retry_assembly(view.assembly_id, _principal())
    assert retried.attempt == 2
    assert client.upload_workspace_skill.call_count == 1
    assert client.chat.call_count == 0
    assert client.send_message.call_count == 0


def test_optional_runtime_degrades_and_required_knowledge_fails(
    assembly_env: dict[str, Any],
) -> None:
    assembly: AssemblyService = assembly_env["assembly"]
    plans: PlanService = assembly_env["plans"]
    resources = assembly_env["resources"]
    experts = assembly_env["experts"]
    digest = hashlib.sha256(b"skill").hexdigest()

    def publish(expert: Expert, items: list[ResourceItemBody]) -> None:
        saved = plans.save_draft(
            expert.expert_id,
            DraftPlanBody(base_revision=0, items=items),
            actor_id="admin",
        )
        plan_digest = compute_plan_digest(items)
        resources.save_validation(saved.draft_plan_id or "", plan_digest, valid=True)
        plans.activate(
            expert.expert_id,
            expected_digest=plan_digest,
            actor_id="admin",
        )

    runtime_expert = Expert(
        expert_id=new_id("exp"),
        agent_id="agent_runtime",
        name="Runtime",
        description="",
        owner_id="admin",
        status=ExpertStatus.ACTIVE,
        category_id=None,
        folder_id=None,
        created_at=utc_now(),
        updated_at=utc_now(),
    )
    experts.create_expert(runtime_expert)
    publish(
        runtime_expert,
        [
            ResourceItemBody(
                kind=ResourceKind.RUNTIME,
                resource_ref="image-a",
                required=False,
                config={"image_digest": digest},
            ),
        ],
    )
    degraded = assembly.ensure_assembly(
        _principal(),
        runtime_expert,
        _binding("sess_runtime", runtime_expert.expert_id, runtime_expert.agent_id),
    )
    assert degraded.state == AssemblyState.DEGRADED
    assert degraded.items[0].reason_code == "RUNTIME_PRECREATE_UNSUPPORTED"

    knowledge_expert = Expert(
        expert_id=new_id("exp"),
        agent_id="agent_knowledge",
        name="Knowledge",
        description="",
        owner_id="admin",
        status=ExpertStatus.ACTIVE,
        category_id=None,
        folder_id=None,
        created_at=utc_now(),
        updated_at=utc_now(),
    )
    experts.create_expert(knowledge_expert)
    publish(
        knowledge_expert,
        [
            ResourceItemBody(
                kind=ResourceKind.KNOWLEDGE,
                resource_ref="collection-a",
                required=True,
            ),
        ],
    )
    blocked = assembly.ensure_assembly(
        _principal(),
        knowledge_expert,
        _binding(
            "sess_knowledge",
            knowledge_expert.expert_id,
            knowledge_expert.agent_id,
        ),
    )
    assert blocked.state == AssemblyState.FAILED
    assert blocked.items[0].reason_code == "KNOWLEDGE_UNAVAILABLE"

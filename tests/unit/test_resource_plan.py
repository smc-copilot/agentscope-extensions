"""Resource plan draft, validation, and activation."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from agentscope_extensions.experts.db import ConnectionGuard, connect, migrate
from agentscope_extensions.experts.models import Expert, ExpertStatus, new_id
from agentscope_extensions.experts.store import ExpertStore
from agentscope_extensions.resources.models import (
    DraftPlanBody,
    ResourceItemBody,
    ResourceKind,
    compute_plan_digest,
)
from agentscope_extensions.resources.plan_service import PlanService
from agentscope_extensions.resources.store import ResourceStore

pytestmark = pytest.mark.unit


def _services(tmp_path: Path) -> tuple[PlanService, ResourceStore, str]:
    conn = connect(tmp_path / "plan.db")
    migrate(conn)
    guard = ConnectionGuard(conn)
    experts = ExpertStore(guard)
    resources = ResourceStore(guard)
    from agentscope_extensions.experts.models import utc_now

    expert = Expert(
        expert_id=new_id("exp"),
        agent_id="agent_1",
        name="Plan Expert",
        description="",
        owner_id="user-admin",
        status=ExpertStatus.ACTIVE,
        category_id=None,
        folder_id=None,
        created_at=utc_now(),
        updated_at=utc_now(),
    )
    experts.create_expert(expert)
    expert_id = expert.expert_id
    return PlanService(resources, experts), resources, expert_id


def test_draft_conflict_on_stale_base_revision(tmp_path: Path) -> None:
    plans, store, expert_id = _services(tmp_path)
    digest = "a" * 64
    store.insert_asset_blob(path=str(tmp_path), digest=digest)
    items = [
        ResourceItemBody(
            kind=ResourceKind.SKILL,
            resource_ref="skill-a",
            digest=digest,
        ),
    ]
    plans.save_draft(
        expert_id,
        DraftPlanBody(base_revision=0, items=items),
        actor_id="user-admin",
    )
    plans.validate(expert_id)
    plans.activate(
        expert_id,
        expected_digest=compute_plan_digest(items),
        actor_id="admin",
    )
    from agentscope_extensions.resources.plan_service import PlanServiceError

    with pytest.raises(PlanServiceError) as exc:
        plans.save_draft(
            expert_id,
            DraftPlanBody(base_revision=0, items=items),
            actor_id="user-admin",
        )
    assert exc.value.status_code == 409


def test_second_save_requires_current_draft_revision(tmp_path: Path) -> None:
    plans, store, expert_id = _services(tmp_path)
    digest = "b" * 64
    store.insert_asset_blob(path=str(tmp_path), digest=digest)
    items = [
        ResourceItemBody(
            kind=ResourceKind.SKILL,
            resource_ref="skill-a",
            digest=digest,
        ),
    ]
    saved = plans.save_draft(
        expert_id,
        DraftPlanBody(base_revision=0, items=items),
        actor_id="admin",
    )
    from agentscope_extensions.resources.plan_service import PlanServiceError

    with pytest.raises(PlanServiceError) as exc:
        plans.save_draft(
            expert_id,
            DraftPlanBody(base_revision=0, items=items),
            actor_id="other",
        )
    assert exc.value.status_code == 409
    updated = plans.save_draft(
        expert_id,
        DraftPlanBody(
            base_revision=0,
            draft_revision=saved.draft_revision,
            items=items,
        ),
        actor_id="other",
    )
    assert updated.draft_revision == saved.draft_revision


def test_activate_requires_validation_snapshot(tmp_path: Path) -> None:
    plans, store, expert_id = _services(tmp_path)
    digest = "c" * 64
    store.insert_asset_blob(path=str(tmp_path), digest=digest)
    items = [
        ResourceItemBody(
            kind=ResourceKind.SKILL,
            resource_ref="skill-a",
            digest=digest,
        ),
    ]
    plans.save_draft(
        expert_id,
        DraftPlanBody(base_revision=0, items=items),
        actor_id="admin",
    )
    from agentscope_extensions.resources.plan_service import PlanServiceError

    with pytest.raises(PlanServiceError) as exc:
        plans.activate(
            expert_id,
            expected_digest=compute_plan_digest(items),
            actor_id="admin",
        )
    assert exc.value.status_code == 409


def test_validate_detects_dependency_cycle(tmp_path: Path) -> None:
    plans, store, expert_id = _services(tmp_path)
    a = ResourceItemBody(
        item_id="a",
        kind=ResourceKind.MCP,
        resource_ref="mcp-a",
        depends_on=["b"],
    )
    b = ResourceItemBody(
        item_id="b",
        kind=ResourceKind.MCP,
        resource_ref="mcp-b",
        depends_on=["a"],
    )
    plans.save_draft(
        expert_id,
        DraftPlanBody(base_revision=0, items=[a, b]),
        actor_id="admin",
    )
    result = plans.validate(expert_id)
    assert not result.valid
    assert any(i.code == "CYCLE_DETECTED" for i in result.issues)


def test_activate_switches_active_revision(tmp_path: Path) -> None:
    plans, store, expert_id = _services(tmp_path)
    digest = hashlib.sha256(b"skill").hexdigest()
    skill_dir = tmp_path / "skill_pkg"
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text("skill", encoding="utf-8")
    store.insert_asset_blob(path=str(skill_dir), digest=digest)
    items = [
        ResourceItemBody(
            kind=ResourceKind.SKILL,
            resource_ref="skill-a",
            digest=digest,
        ),
    ]
    plans.save_draft(
        expert_id,
        DraftPlanBody(base_revision=0, items=items),
        actor_id="admin",
    )
    plan_digest = compute_plan_digest(items)
    plans.validate(expert_id)
    activated = plans.activate(
        expert_id,
        expected_digest=plan_digest,
        actor_id="admin",
    )
    assert activated.active_revision is not None
    assert activated.draft_plan_id is None or activated.active_plan_id


def test_resave_invalidates_validation_snapshot(tmp_path: Path) -> None:
    plans, store, expert_id = _services(tmp_path)
    digest = "d" * 64
    store.insert_asset_blob(path=str(tmp_path), digest=digest)
    items = [
        ResourceItemBody(
            kind=ResourceKind.SKILL,
            resource_ref="skill-a",
            digest=digest,
        ),
    ]
    saved = plans.save_draft(
        expert_id,
        DraftPlanBody(base_revision=0, items=items),
        actor_id="admin",
    )
    plans.validate(expert_id)
    plans.save_draft(
        expert_id,
        DraftPlanBody(
            base_revision=0,
            draft_revision=saved.draft_revision,
            items=items,
        ),
        actor_id="admin",
    )
    from agentscope_extensions.resources.plan_service import PlanServiceError

    with pytest.raises(PlanServiceError) as exc:
        plans.activate(
            expert_id,
            expected_digest=compute_plan_digest(items),
            actor_id="admin",
        )
    assert exc.value.status_code == 409


def test_duplicate_ref_and_missing_dependency(tmp_path: Path) -> None:
    plans, _store, expert_id = _services(tmp_path)
    duplicated = ResourceItemBody(kind=ResourceKind.SKILL, resource_ref="skill-a")
    plans.save_draft(
        expert_id,
        DraftPlanBody(base_revision=0, items=[duplicated, duplicated]),
        actor_id="admin",
    )
    result = plans.validate(expert_id)
    assert not result.valid
    assert any("duplicate" in issue.message for issue in result.issues)

    missing = ResourceItemBody(
        item_id="needs-base",
        kind=ResourceKind.SKILL,
        resource_ref="skill-b",
        depends_on=["missing-item"],
    )
    saved = plans.get_resources(expert_id)
    plans.save_draft(
        expert_id,
        DraftPlanBody(
            base_revision=0,
            draft_revision=saved.draft_revision,
            items=[missing],
        ),
        actor_id="admin",
    )
    result = plans.validate(expert_id)
    assert any(
        "missing dependency missing-item" in issue.message for issue in result.issues
    )
    assert result.issues[0].item_id == "needs-base" or any(
        issue.item_id == "needs-base" for issue in result.issues
    )


def test_catalog_does_not_invent_unconfigured_names(tmp_path: Path) -> None:
    plans, _store, expert_id = _services(tmp_path)
    catalog = plans.catalog(expert_id)
    assert catalog["mcp"]["available"] is False
    assert catalog["mcp"]["items"] == []
    assert catalog["mcp"]["reason"]
    assert catalog["knowledge"]["available"] is False
    assert catalog["knowledge"]["items"] == []
    assert catalog["runtime"]["available"] is False
    assert catalog["runtime"]["items"] == []
    invented = "weknora-collection-sample"
    listed = [
        entry["resource_ref"]
        for entry in catalog["skills"] + catalog["readonly_assets"]
    ]
    assert invented not in listed


def test_history_revision_becomes_a_new_draft(tmp_path: Path) -> None:
    plans, store, expert_id = _services(tmp_path)
    digest = "e" * 64
    store.insert_asset_blob(path=str(tmp_path), digest=digest)
    first = [
        ResourceItemBody(
            kind=ResourceKind.SKILL,
            resource_ref="skill-a",
            digest=digest,
        ),
    ]
    plans.save_draft(
        expert_id,
        DraftPlanBody(base_revision=0, items=first),
        actor_id="admin",
    )
    plans.validate(expert_id)
    activated = plans.activate(
        expert_id,
        expected_digest=compute_plan_digest(first),
        actor_id="admin",
    )
    copied = plans.draft_from_revision(
        expert_id,
        int(activated.active_revision or 0),
        actor_id="admin",
    )
    assert copied.active_revision == activated.active_revision
    assert copied.draft_items[0].resource_ref == "skill-a"
    assert copied.validation is None

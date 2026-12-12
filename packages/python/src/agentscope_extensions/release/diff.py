"""Version differences over locked dependency references."""

from __future__ import annotations

from agentscope_extensions.bundle.models import ExpertBundle
from agentscope_extensions.release.models import VersionDiff


def diff_bundles(left: ExpertBundle, right: ExpertBundle) -> VersionDiff:
    left_map = _index(left)
    right_map = _index(right)
    added: dict[str, list[str]] = {}
    removed: dict[str, list[str]] = {}
    changed: dict[str, list[str]] = {}
    kinds = sorted(set(left_map) | set(right_map))
    for kind in kinds:
        left_ids = left_map.get(kind, {})
        right_ids = right_map.get(kind, {})
        for resource_id in sorted(set(right_ids) - set(left_ids)):
            added.setdefault(kind, []).append(f"{resource_id}@{right_ids[resource_id]}")
        for resource_id in sorted(set(left_ids) - set(right_ids)):
            removed.setdefault(kind, []).append(
                f"{resource_id}@{left_ids[resource_id]}"
            )
        for resource_id in sorted(set(left_ids) & set(right_ids)):
            if left_ids[resource_id] != right_ids[resource_id]:
                changed.setdefault(kind, []).append(
                    f"{resource_id}:{left_ids[resource_id]}->{right_ids[resource_id]}"
                )
    return VersionDiff(
        expert_id=right.expert_id,
        from_version=left.expert_version,
        to_version=right.expert_version,
        added=added,
        removed=removed,
        changed=changed,
    )


def _index(bundle: ExpertBundle) -> dict[str, dict[str, str]]:
    grouped: dict[str, dict[str, str]] = {}
    for kind, resource_id, version, _required in bundle.dependency_refs():
        grouped.setdefault(kind, {})[resource_id] = version
    return grouped

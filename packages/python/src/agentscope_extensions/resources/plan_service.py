"""Resource plan draft, validation, and activation."""

from __future__ import annotations

from agentscope_extensions.experts.store import ExpertStore
from agentscope_extensions.resources.credentials import (
    CredentialResolver,
    EnvCredentialResolver,
)
from agentscope_extensions.resources.models import (
    DraftPlanBody,
    ResourceErrorCode,
    ResourceItemBody,
    ResourcePlanView,
    ValidatePlanResult,
    ValidationIssue,
    compute_plan_digest,
)
from agentscope_extensions.resources.store import (
    PlanConflictError,
    PlanNotFoundError,
    ResourceStore,
)


class PlanServiceError(Exception):
    def __init__(
        self,
        message: str,
        *,
        status_code: int = 400,
        error_code: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code


class PlanService:
    def __init__(
        self,
        store: ResourceStore,
        experts: ExpertStore,
        *,
        credentials: CredentialResolver | None = None,
    ) -> None:
        self._store = store
        self._experts = experts
        self._credentials = credentials or EnvCredentialResolver()

    def get_resources(self, expert_id: str) -> ResourcePlanView:
        if self._experts.get_expert(expert_id) is None:
            raise PlanServiceError("expert not found", status_code=404)
        return self._store.get_resources_view(expert_id)

    def save_draft(
        self,
        expert_id: str,
        body: DraftPlanBody,
        *,
        actor_id: str,
    ) -> ResourcePlanView:
        if self._experts.get_expert(expert_id) is None:
            raise PlanServiceError("expert not found", status_code=404)
        try:
            return self._store.upsert_draft(
                expert_id,
                base_revision=body.base_revision,
                items=body.items,
                runtime_profile=body.runtime_profile,
                owner_id=actor_id,
            )
        except PlanConflictError as exc:
            raise PlanServiceError(
                str(exc),
                status_code=409,
                error_code=ResourceErrorCode.PLAN_CONFLICT.value,
            ) from exc

    def validate(
        self,
        expert_id: str,
        *,
        draft: bool = True,
    ) -> ValidatePlanResult:
        view = self.get_resources(expert_id)
        plan_row = (
            self._store.get_draft_plan(expert_id)
            if draft
            else self._store.get_active_plan(expert_id)
        )
        if plan_row is None:
            return ValidatePlanResult(
                valid=True,
                issues=[],
                plan_digest=None,
            )
        items = view.items
        issues = self._validate_items(items)
        digest = compute_plan_digest(items)
        return ValidatePlanResult(
            valid=not any(i.severity == "error" for i in issues),
            issues=issues,
            plan_digest=digest,
        )

    def activate(
        self,
        expert_id: str,
        *,
        expected_digest: str,
        actor_id: str,
    ) -> ResourcePlanView:
        result = self.validate(expert_id, draft=True)
        if not result.valid:
            raise PlanServiceError(
                "validation failed",
                status_code=400,
                error_code=ResourceErrorCode.VALIDATION_FAILED.value,
            )
        if result.plan_digest != expected_digest:
            raise PlanServiceError(
                "digest mismatch",
                status_code=409,
                error_code=ResourceErrorCode.PLAN_CONFLICT.value,
            )
        try:
            view = self._store.activate_draft(
                expert_id,
                expected_digest=expected_digest,
                actor_id=actor_id,
            )
        except PlanNotFoundError as exc:
            raise PlanServiceError(
                str(exc),
                status_code=404,
                error_code=ResourceErrorCode.PLAN_NOT_FOUND.value,
            ) from exc
        except PlanConflictError as exc:
            raise PlanServiceError(
                str(exc),
                status_code=409,
                error_code=ResourceErrorCode.PLAN_CONFLICT.value,
            ) from exc
        self._store.log_event(
            actor_type="admin",
            subject_ref=actor_id,
            action="plan.activate",
            decision="ALLOW",
            payload={"expert_id": expert_id, "digest": expected_digest},
        )
        return view

    def _validate_items(self, items: list[ResourceItemBody]) -> list[ValidationIssue]:
        issues: list[ValidationIssue] = []
        by_id: dict[str, ResourceItemBody] = {}
        for item in items:
            iid = item.item_id or item.resource_ref
            by_id[iid] = item
            if item.digest:
                blob = self._store.get_asset_by_digest(item.digest)
                if blob is None and item.kind.value in ("SKILL", "READONLY_ASSET"):
                    issues.append(
                        ValidationIssue(
                            item_id=item.item_id,
                            code=ResourceErrorCode.RESOURCE_UNRESOLVED,
                            message=f"unknown asset digest {item.digest}",
                        ),
                    )
            cred_ref = str(item.config.get("credential_ref", ""))
            if cred_ref and self._credentials.resolve(cred_ref) is None:
                issues.append(
                    ValidationIssue(
                        item_id=item.item_id,
                        code=ResourceErrorCode.RESOURCE_UNRESOLVED,
                        message="credential ref not resolvable in this environment",
                        severity="warning",
                    ),
                )

        cycle = self._detect_cycle(items, by_id)
        if cycle:
            issues.append(
                ValidationIssue(
                    code=ResourceErrorCode.CYCLE_DETECTED,
                    message=f"dependency cycle: {' -> '.join(cycle)}",
                ),
            )

        missing_required: list[str] = []
        for item in items:
            if not item.required:
                continue
            if not item.resource_ref:
                missing_required.append(item.item_id or "?")
        if missing_required:
            issues.append(
                ValidationIssue(
                    code=ResourceErrorCode.VALIDATION_FAILED,
                    message="required items missing resource_ref",
                ),
            )
        return issues

    def _detect_cycle(
        self,
        items: list[ResourceItemBody],
        by_id: dict[str, ResourceItemBody],
    ) -> list[str] | None:
        graph: dict[str, list[str]] = {}
        nodes: dict[str, str] = {}
        for item in items:
            key = item.item_id or item.resource_ref
            nodes[key] = key
            deps = []
            for dep in item.depends_on:
                if dep in by_id or dep in nodes:
                    deps.append(dep)
            graph[key] = deps

        visited: set[str] = set()
        stack: set[str] = set()
        path: list[str] = []

        def dfs(node: str) -> list[str] | None:
            if node in stack:
                idx = path.index(node)
                return path[idx:] + [node]
            if node in visited:
                return None
            visited.add(node)
            stack.add(node)
            path.append(node)
            for nxt in graph.get(node, []):
                found = dfs(nxt)
                if found:
                    return found
            path.pop()
            stack.remove(node)
            return None

        for node in graph:
            found = dfs(node)
            if found:
                return found
        return None

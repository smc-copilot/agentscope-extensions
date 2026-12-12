"""External evaluation adapters stay unconfigured until a runner is injected."""

from __future__ import annotations

import pytest

from agentscope_extensions.evaluation.adapters import (
    LocalEvaluationAdapter,
    deepeval_adapter,
    promptfoo_adapter,
)
from agentscope_extensions.evaluation.models import EvaluationRequest
from agentscope_extensions.exceptions import (
    EvaluationGateError,
    IntegrationNotConfiguredError,
)

pytestmark = pytest.mark.unit


def test_deepeval_and_promptfoo_are_not_claimed_without_runners() -> None:
    request = EvaluationRequest(
        expert_id="legal-advisor",
        expert_version="1.0.0",
        bundle_sha256="0" * 64,
        dataset_version="legal-eval-2026.11",
        tool="deepeval",
    )
    with pytest.raises(IntegrationNotConfiguredError, match="deepeval"):
        deepeval_adapter().run(request)
    with pytest.raises(IntegrationNotConfiguredError, match="promptfoo"):
        promptfoo_adapter().run(request)


def _request() -> EvaluationRequest:
    return EvaluationRequest(
        expert_id="legal-advisor",
        expert_version="1.0.0",
        bundle_sha256="0" * 64,
        dataset_version="legal-eval-2026.11",
        tool="local",
    )


def test_local_adapter_requires_explicit_boolean_passed() -> None:
    missing = LocalEvaluationAdapter(datasets={"legal-eval-2026.11": {"score": 1}})
    with pytest.raises(EvaluationGateError, match="explicit boolean"):
        missing.run(_request())
    truthy = LocalEvaluationAdapter(
        datasets={"legal-eval-2026.11": {"passed": "yes", "score": 1}}
    )
    with pytest.raises(EvaluationGateError, match="explicit boolean"):
        truthy.run(_request())
    failed = LocalEvaluationAdapter(
        datasets={"legal-eval-2026.11": {"passed": False, "score": 0}}
    )
    evidence = failed.run(_request())
    assert evidence.passed is False


def test_external_adapter_does_not_treat_truthy_strings_as_passed() -> None:
    adapter = deepeval_adapter(runner=lambda _request: {"passed": "true", "score": 1})
    with pytest.raises(EvaluationGateError, match="explicit boolean"):
        adapter.run(_request())
    passing = deepeval_adapter(runner=lambda _request: {"passed": True, "score": 1})
    evidence = passing.run(_request())
    assert evidence.passed is True

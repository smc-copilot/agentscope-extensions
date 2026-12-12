"""External evaluation adapters stay unconfigured until a runner is injected."""

from __future__ import annotations

import pytest

from agentscope_extensions.evaluation.adapters import (
    deepeval_adapter,
    promptfoo_adapter,
)
from agentscope_extensions.evaluation.models import EvaluationRequest
from agentscope_extensions.exceptions import IntegrationNotConfiguredError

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

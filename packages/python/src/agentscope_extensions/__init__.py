"""Enterprise extensions for AgentScope.

Phase 1 delivers Expert CRUD (consuming AgentScope trusted identity),
a minimal AgentScope HTTP adapter, and the Expert Console under
``packages/console``.
"""

from __future__ import annotations

__all__ = [
    "__version__",
    "AGENTSCOPE_PRODUCTION_CANDIDATE",
    "AGENTSCOPE_PRODUCTION_CANDIDATE_COMMIT",
    "AGENTSCOPE_TRACKING_VERSION",
]

__version__ = "0.7.0"

# Upstream official tag used as the production candidate core.
AGENTSCOPE_PRODUCTION_CANDIDATE = "2.0.13"
AGENTSCOPE_PRODUCTION_CANDIDATE_COMMIT = "2a736ad65c8be91f59717bb6093af0d8f7633a98"

# Fork / upstream main version used only for advance evaluation.
AGENTSCOPE_TRACKING_VERSION = "2.0.14dev"

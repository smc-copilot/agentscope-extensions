"""Enterprise extensions for AgentScope.

This package is an engineering skeleton. Business modules (identity,
authorization, adapters, assembly, invocation, and so on) are
intentionally absent until Phase 0 locates existing adapter source.
Do not invent replacements for unlocated modules.
"""

from __future__ import annotations

__all__ = [
    "__version__",
    "AGENTSCOPE_PRODUCTION_CANDIDATE",
    "AGENTSCOPE_PRODUCTION_CANDIDATE_COMMIT",
    "AGENTSCOPE_TRACKING_VERSION",
]

__version__ = "0.1.0"

# Upstream official tag used as the production candidate core.
AGENTSCOPE_PRODUCTION_CANDIDATE = "2.0.13"
AGENTSCOPE_PRODUCTION_CANDIDATE_COMMIT = "2a736ad65c8be91f59717bb6093af0d8f7633a98"

# Fork / upstream main version used only for advance evaluation.
AGENTSCOPE_TRACKING_VERSION = "2.0.14dev"

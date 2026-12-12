"""Enterprise extensions for AgentScope.

Phase 2 implements expert asset management (bundle, dependency
governance, release, saga install, evaluation gate) without modifying
AgentScope core. Phase 1 runtime modules and Phase 3 Console are out of
scope here. Historical adapter source was not located; this package is a
new implementation authorized for expert management only.
"""

from __future__ import annotations

from agentscope_extensions.expert import ExpertManagement, create_expert_management

__all__ = [
    "__version__",
    "AGENTSCOPE_PRODUCTION_CANDIDATE",
    "AGENTSCOPE_PRODUCTION_CANDIDATE_COMMIT",
    "AGENTSCOPE_TRACKING_VERSION",
    "ExpertManagement",
    "create_expert_management",
]

__version__ = "0.2.0"

# Upstream official tag used as the production candidate core.
AGENTSCOPE_PRODUCTION_CANDIDATE = "2.0.13"
AGENTSCOPE_PRODUCTION_CANDIDATE_COMMIT = "2a736ad65c8be91f59717bb6093af0d8f7633a98"

# Fork / upstream main version used only for advance evaluation.
AGENTSCOPE_TRACKING_VERSION = "2.0.14dev"

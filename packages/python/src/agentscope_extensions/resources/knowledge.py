"""Knowledge provider abstraction (WeKnora integration point)."""

from __future__ import annotations

from typing import Any, Protocol

from agentscope_extensions.auth.principal import Principal


class KnowledgeProvider(Protocol):
    def prepare_scope(
        self,
        principal: Principal,
        *,
        collection_ref: str,
        config: dict[str, Any],
    ) -> tuple[bool, str]:
        """Return (ok, reason_code)."""


class ConfiguredKnowledgeProvider:
    """Bound only when ASEXT_WEKNORA_BASE_URL is set.

    This does not query a local index and does not enable the built-in RAG
    fallback. Required knowledge stays unavailable until a WeKnora client exists.
    """

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")

    def prepare_scope(
        self,
        principal: Principal,
        *,
        collection_ref: str,
        config: dict[str, Any],
    ) -> tuple[bool, str]:
        del principal, collection_ref, config
        return False, "KNOWLEDGE_UNAVAILABLE"

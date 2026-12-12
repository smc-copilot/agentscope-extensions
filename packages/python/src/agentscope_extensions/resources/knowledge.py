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

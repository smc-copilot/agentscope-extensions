"""Fake WeKnora knowledge provider for unit tests."""

from __future__ import annotations

from typing import Any

from agentscope_extensions.auth.principal import Principal
from agentscope_extensions.resources.knowledge import KnowledgeProvider


class FakeWeKnoraProvider:
    def __init__(self, *, allowed_collections: set[str] | None = None) -> None:
        self.allowed_collections = allowed_collections or {"public", "quote-a"}

    def prepare_scope(
        self,
        principal: Principal,
        *,
        collection_ref: str,
        config: dict[str, Any],
    ) -> tuple[bool, str]:
        del config
        if collection_ref == "restricted":
            return False, "KNOWLEDGE_NOT_ALLOWED"
        if collection_ref == "quote-a" and principal.subject != "user-employee":
            return False, "KNOWLEDGE_NOT_ALLOWED"
        if collection_ref in self.allowed_collections or collection_ref == "public":
            return True, ""
        return False, "RESOURCE_UNRESOLVED"


def provider() -> KnowledgeProvider:
    return FakeWeKnoraProvider()


if __name__ == "__main__":
    import uvicorn
    from fastapi import FastAPI

    app = FastAPI()

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "fake-weknora"}

    @app.post("/search")
    def search(body: dict) -> dict:
        collection = str(body.get("collection") or "public")
        query = str(body.get("query") or "")
        hits: list[dict] = []
        if collection == "public":
            hits.append({"id": "PUBLIC-MLCC-01", "snippet": "synthetic public"})
        if collection == "quote-a" and body.get("employee_id") == "user-employee":
            hits.append({"id": "QUOTE-A-01", "snippet": "synthetic quote"})
        return {"query": query, "hits": hits}

    uvicorn.run(app, host="0.0.0.0", port=8098)

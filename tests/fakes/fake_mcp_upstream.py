"""Minimal MCP upstream stub for proxy tests."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient


def build_upstream_app() -> FastAPI:
    app = FastAPI()

    @app.post("/tools/{tool_name}")
    def invoke_tool(tool_name: str, body: dict) -> dict:
        return {"tool": tool_name, "echo": body}

    return app


def upstream_client() -> TestClient:
    return TestClient(build_upstream_app())


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(build_upstream_app(), host="0.0.0.0", port=8099)

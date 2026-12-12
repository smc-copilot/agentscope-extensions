"""Extension MCP proxy for session-scoped tool invoke."""

from __future__ import annotations

import logging
from typing import Annotated, Any

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Request

from agentscope_extensions.resources.access import AccessDenied, check_resource_access
from agentscope_extensions.resources.credentials import EnvCredentialResolver
from agentscope_extensions.resources.store import ResourceStore

logger = logging.getLogger(__name__)

router = APIRouter(tags=["internal-mcp"])


def get_resource_store(request: Request) -> ResourceStore:
    store = getattr(request.app.state, "resource_store", None)
    if store is None:
        raise RuntimeError("resource_store is not configured")
    return store


@router.post("/internal/mcp/{assembly_id}/tools/{tool_name}")
def proxy_mcp_tool(
    assembly_id: str,
    tool_name: str,
    body: dict[str, Any],
    store: Annotated[ResourceStore, Depends(get_resource_store)],
    x_as_assembly_token: Annotated[
        str | None, Header(alias="X-AS-Assembly-Token")
    ] = None,
) -> dict[str, Any]:
    assembly = store.get_assembly(assembly_id)
    if assembly is None:
        raise HTTPException(status_code=404, detail="assembly not found")
    if not x_as_assembly_token or x_as_assembly_token != assembly["assembly_token"]:
        raise HTTPException(status_code=401, detail="invalid assembly token")

    plan_id = assembly.get("plan_id")
    if not plan_id:
        raise HTTPException(status_code=400, detail="assembly missing plan")
    items = store.list_items(plan_id)
    match = None
    resource_ref = tool_name
    for item in items:
        if item.kind.value != "MCP":
            continue
        ref_tool = str(item.config.get("tool_name", item.resource_ref))
        if ref_tool == tool_name or item.resource_ref == tool_name:
            match = item
            resource_ref = str(item.config.get("tool_ref", item.resource_ref))
            break
    if match is None:
        raise HTTPException(status_code=404, detail="tool not in assembly plan")

    employee_id = assembly["employee_id"]
    try:
        check_resource_access(
            store,
            principal_subject=employee_id,
            assembly_id=assembly_id,
            resource_ref=resource_ref,
            permission="tool:invoke",
        )
    except AccessDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

    upstream = str(match.config.get("upstream_url", ""))
    if not upstream:
        raise HTTPException(status_code=502, detail="upstream not configured")

    headers: dict[str, str] = {"Content-Type": "application/json"}
    cred_ref = str(match.config.get("credential_ref", ""))
    if cred_ref:
        secret = EnvCredentialResolver().resolve(cred_ref)
        if secret:
            headers["Authorization"] = f"Bearer {secret}"

    try:
        with httpx.Client(timeout=30.0) as client:
            response = client.post(upstream, json=body, headers=headers)
    except httpx.HTTPError as exc:
        logger.warning("mcp upstream error for %s: %s", tool_name, exc)
        raise HTTPException(status_code=502, detail="upstream unavailable") from exc

    if response.status_code >= 400:
        raise HTTPException(
            status_code=502,
            detail=f"upstream returned {response.status_code}",
        )
    return response.json()

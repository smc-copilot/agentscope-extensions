"""Hindsight memory client. No local success fallback."""

from __future__ import annotations

from typing import Any

import httpx


class HindsightUnavailable(RuntimeError):
    """Raised when hindsight_base_url is empty or the service cannot be used."""


class HindsightClient:
    def __init__(
        self,
        base_url: str | None = None,
        *,
        http: httpx.Client | None = None,
    ) -> None:
        self._base_url = (base_url or "").strip().rstrip("/")
        self._http = http

    def namespace(self, employee_id: str, expert_id: str) -> str:
        return f"{employee_id}:{expert_id}"

    def search(
        self,
        employee_id: str,
        expert_id: str,
        query: str,
    ) -> list[dict[str, Any]]:
        base = self._require()
        namespace = self.namespace(employee_id, expert_id)
        response = self._request(
            "GET",
            f"{base}/v1/memories",
            params={"namespace": namespace, "q": query},
        )
        payload = response.json()
        if isinstance(payload, list):
            items = payload
        elif isinstance(payload, dict):
            items = payload.get("items") or []
        else:
            items = []
        return [
            item
            for item in items
            if isinstance(item, dict) and item.get("namespace") == namespace
        ]

    def write(
        self,
        employee_id: str,
        expert_id: str,
        content: str,
    ) -> dict[str, Any]:
        base = self._require()
        namespace = self.namespace(employee_id, expert_id)
        response = self._request(
            "POST",
            f"{base}/v1/memories",
            json={"namespace": namespace, "content": content},
        )
        payload = response.json()
        if isinstance(payload, dict) and payload.get("namespace") not in (
            None,
            namespace,
        ):
            raise HindsightUnavailable("hindsight returned a different namespace")
        if isinstance(payload, dict):
            return payload
        return {"namespace": namespace, "content": content}

    def _require(self) -> str:
        if not self._base_url:
            raise HindsightUnavailable("hindsight_base_url is not configured")
        return self._base_url

    def _request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        client = self._http or httpx.Client(timeout=10.0)
        owned = self._http is None
        try:
            response = client.request(method, url, **kwargs)
            response.raise_for_status()
            return response
        finally:
            if owned:
                client.close()

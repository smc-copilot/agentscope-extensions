"""Shared error type for expert and governance services."""

from __future__ import annotations

from typing import Any


class ExpertServiceError(Exception):
    def __init__(
        self,
        message: str,
        *,
        status_code: int = 400,
        error_code: str | None = None,
        extra: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.extra = extra or {}

    def to_detail(self) -> dict[str, Any] | str:
        if self.error_code is None and not self.extra:
            return str(self)
        payload: dict[str, Any] = {"message": str(self)}
        if self.error_code:
            payload["error_code"] = self.error_code
        payload.update(self.extra)
        return payload

"""Redis-backed auth epoch propagation (optional)."""

from __future__ import annotations

import logging
from typing import Any, Literal

from agentscope_extensions.authz.store import AuthzStore

logger = logging.getLogger(__name__)

EpochCheckResult = Literal["ok", "stale", "indeterminate"]


class AuthEpochService:
    def __init__(
        self,
        store: AuthzStore,
        redis_client: Any | None = None,
        *,
        key_prefix: str = "authz",
    ) -> None:
        self._store = store
        self._redis = redis_client
        self._prefix = key_prefix

    def _subject_key(self, subject_id: str) -> str:
        return f"{self._prefix}:subject:{subject_id}:version"

    def _expert_key(self, expert_id: str) -> str:
        return f"{self._prefix}:expert:{expert_id}:version"

    def publish_versions(self, subject_id: str, expert_id: str) -> tuple[int, int]:
        sub_v, exp_v = self._store.get_versions(subject_id, expert_id)
        if sub_v == 0:
            sub_v = self._store.bump_subject_version(subject_id)
        if exp_v == 0:
            exp_v = self._store.bump_expert_version(expert_id)
        if self._redis is None:
            return sub_v, exp_v
        try:
            self._redis.set(self._subject_key(subject_id), sub_v)
            self._redis.set(self._expert_key(expert_id), exp_v)
        except Exception:
            logger.exception("redis publish_versions failed")
        return sub_v, exp_v

    def check_versions(
        self,
        subject_id: str,
        expert_id: str,
        expected: tuple[int, int],
    ) -> EpochCheckResult:
        if self._redis is None:
            return "indeterminate"
        try:
            sub_raw = self._redis.get(self._subject_key(subject_id))
            exp_raw = self._redis.get(self._expert_key(expert_id))
        except Exception:
            logger.exception("redis check_versions failed")
            return "indeterminate"
        if sub_raw is None or exp_raw is None:
            return "indeterminate"
        try:
            sub_v = int(sub_raw)
            exp_v = int(exp_raw)
        except (TypeError, ValueError):
            return "indeterminate"
        exp_sub, exp_exp = expected
        if sub_v == exp_sub and exp_v == exp_exp:
            return "ok"
        return "stale"

    def check_epoch(
        self,
        subject_id: str,
        expert_id: str,
        expected: tuple[int, int],
    ) -> bool:
        """Fail-closed: only ``ok`` is trusted when Redis is required."""
        result = self.check_versions(subject_id, expert_id, expected)
        return result == "ok"

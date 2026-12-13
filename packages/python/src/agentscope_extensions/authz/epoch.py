"""Redis-backed auth epoch propagation (optional)."""

from __future__ import annotations

import logging
from typing import Any, Literal

from agentscope_extensions.authz.store import AuthzStore

logger = logging.getLogger(__name__)

EpochCheckResult = Literal["ok", "stale", "indeterminate"]

_MAX_SCRIPT = """
local current = redis.call('GET', KEYS[1])
local newv = tonumber(ARGV[1])
if (not current) or (tonumber(current) < newv) then
  redis.call('SET', KEYS[1], ARGV[1])
  return newv
end
return tonumber(current)
"""


class AuthEpochService:
    def __init__(
        self,
        store: AuthzStore,
        redis_client: Any | None = None,
        *,
        key_prefix: str = "authz",
        require_redis: bool = False,
    ) -> None:
        self._store = store
        self._redis = redis_client
        self._prefix = key_prefix
        self._require_redis = require_redis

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
            self._set_max(self._subject_key(subject_id), sub_v)
            self._set_max(self._expert_key(expert_id), exp_v)
        except Exception:
            logger.exception("redis publish_versions failed")
        return sub_v, exp_v

    def publish_current(self, subject_id: str, expert_id: str) -> bool:
        """Best-effort publish of the current DB versions. Never lowers Redis."""
        if self._redis is None or not subject_id or not expert_id:
            return False
        try:
            sub_v, exp_v = self._store.get_versions(subject_id, expert_id)
            self._set_max(self._subject_key(subject_id), sub_v)
            self._set_max(self._expert_key(expert_id), exp_v)
        except Exception:
            logger.exception("redis publish_current failed")
            return False
        return True

    def redis_readable(self) -> bool:
        if self._redis is None:
            return False
        try:
            self._redis.get(self._subject_key("__probe__"))
        except Exception:
            logger.exception("redis epoch unreadable")
            return False
        return True

    def protected_blocked(self) -> bool:
        """True when a required Redis epoch cannot be read."""
        if not self._require_redis:
            return False
        return not self.redis_readable()

    def republish_unpublished(self, *, limit: int = 200) -> int:
        """Publish unpublished outbox versions. Idempotent and monotonic."""
        if self._redis is None:
            return 0
        published = 0
        for event in self._store.list_unpublished_outbox(limit=limit):
            payload = event.get("payload") or {}
            subject_id = payload.get("subject_id")
            expert_id = payload.get("expert_id") or event.get("aggregate_id")
            if not subject_id or not expert_id:
                continue
            if not self.publish_current(str(subject_id), str(expert_id)):
                continue
            if self._store.mark_outbox_published(str(event["event_id"])):
                published += 1
        return published

    def _set_max(self, key: str, version: int) -> None:
        if self._redis is None:
            return
        version = int(version)
        client = self._redis
        evalfn = getattr(client, "eval", None)
        if callable(evalfn) and hasattr(client, "connection_pool"):
            try:
                evalfn(_MAX_SCRIPT, 1, key, str(version))
                return
            except Exception:
                logger.debug(
                    "redis eval MAX failed; using compare-and-set",
                    exc_info=True,
                )
        current = client.get(key)
        if current is not None:
            try:
                if int(current) >= version:
                    return
            except (TypeError, ValueError):
                pass
        client.set(key, str(version))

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

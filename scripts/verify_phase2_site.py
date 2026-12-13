#!/usr/bin/env python3
"""Phase 2 site acceptance entry. Reads targets from the environment only.

Does not connect unless ASEXT_SITE_BASE_URL is set. Missing dependencies are
recorded as BLOCKED, never filled with sample people or a mock model.
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import UTC, datetime
from pathlib import Path

CASES = [f"S2-{index:02d}" for index in range(1, 14)]

DEPENDENCIES = {
    "S2-01": "ASEXT_SITE_BASE_URL and a verified employee-to-native mapping",
    "S2-02": "organization snapshot and grant directory",
    "S2-03": "two employee sessions on the site entry",
    "S2-04": "approved model config and native runtime",
    "S2-05": "same as S2-04 plus an existing business session",
    "S2-06": "concurrent employee A and B",
    "S2-07": "sandbox mount evidence from the native runtime",
    "S2-08": "a mismatched native resource fixture on site",
    "S2-09": "revoke of employee A while B stays allowed",
    "S2-10": "two live instances plus Redis epoch",
    "S2-11": "Redis fault injection on site",
    "S2-12": "ASEXT_HINDSIGHT_BASE_URL",
    "S2-13": "composed host served at the site entry",
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument(
        "--suite",
        choices=["members", "core", "isolation", "revocation", "memory"],
    )
    parser.add_argument("--report-dir", default="deliverables/phase-02/v1.2/evidence")
    args = parser.parse_args()
    suite = "preflight" if args.preflight else (args.suite or "core")
    report = Path(args.report_dir)
    report.mkdir(parents=True, exist_ok=True)
    rows = [_case(case_id, suite) for case_id in _selected(suite)]
    path = report / "acceptance_manifest.json"
    previous = []
    if path.exists():
        try:
            previous = json.loads(path.read_text(encoding="utf-8")).get("cases", [])
        except json.JSONDecodeError:
            previous = []
    kept = [row for row in previous if row.get("suite") != suite]
    manifest = {
        "generated_at": datetime.now(UTC).isoformat(),
        "site_configured": bool(os.environ.get("ASEXT_SITE_BASE_URL")),
        "cases": kept + rows,
    }
    path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    invocations = report / "invocations.jsonl"
    if not invocations.exists():
        invocations.write_text("", encoding="utf-8")
    blocked = sum(1 for row in rows if row["status"] == "BLOCKED")
    failed = sum(1 for row in rows if row["status"] == "FAIL")
    print(json.dumps({"suite": suite, "blocked": blocked, "failed": failed}))
    if failed:
        return 1
    if any(row["status"] != "PASS" for row in rows):
        return 2
    return 0


def _selected(suite: str) -> list[str]:
    if suite == "members":
        return [f"UM-{index:02d}" for index in range(1, 11)]
    if suite == "preflight":
        return ["preflight"]
    return CASES


def _case(case_id: str, suite: str) -> dict:
    status, detail = _run(case_id, suite)
    return {
        "id": case_id,
        "suite": suite,
        "status": status,
        "detail": detail,
        "dependency": DEPENDENCIES.get(case_id, "site session and target expert"),
        "checked_at": datetime.now(UTC).isoformat(),
    }


def _run(case_id: str, suite: str) -> tuple[str, str]:
    base = os.environ.get("ASEXT_SITE_BASE_URL", "").rstrip("/")
    if suite == "preflight":
        if not base:
            return "BLOCKED", "ASEXT_SITE_BASE_URL is not set"
        return _probe(base)
    if not base:
        return "BLOCKED", "ASEXT_SITE_BASE_URL is not set"
    if suite == "memory" and not os.environ.get("ASEXT_HINDSIGHT_BASE_URL"):
        return "BLOCKED", "ASEXT_HINDSIGHT_BASE_URL is not set"
    if suite in {"members", "core", "isolation", "revocation"} and not (
        os.environ.get("ASEXT_SITE_ADMIN_TOKEN")
        and os.environ.get("ASEXT_SITE_DEV_TOKEN")
    ):
        return "BLOCKED", "site admin and developer sessions are not configured"
    return "NOT_RUN", "selected suite has no automated assertion for this case yet"


def _probe(base: str) -> tuple[str, str]:
    import urllib.request

    try:
        with urllib.request.urlopen(f"{base}/health", timeout=10) as response:
            if response.status != 200:
                return "FAIL", f"health status {response.status}"
    except Exception as exc:  # noqa: BLE001
        return "FAIL", f"health probe failed: {exc}"
    return "PASS", "health endpoint answered"


if __name__ == "__main__":
    raise SystemExit(main())

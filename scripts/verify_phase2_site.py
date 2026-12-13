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


def _status(case_id: str, suite: str) -> str:
    if not os.environ.get("ASEXT_SITE_BASE_URL"):
        return "BLOCKED"
    if case_id == "S2-12" and not os.environ.get("ASEXT_HINDSIGHT_BASE_URL"):
        return "BLOCKED"
    if suite == "preflight":
        return "NOT_RUN"
    return "NOT_RUN"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument(
        "--suite", choices=["core", "isolation", "revocation", "memory"]
    )
    parser.add_argument("--report-dir", default="deliverables/phase-02/v1.2/evidence")
    args = parser.parse_args()
    suite = "preflight" if args.preflight else (args.suite or "core")
    report = Path(args.report_dir)
    report.mkdir(parents=True, exist_ok=True)
    rows = []
    for case_id in CASES:
        rows.append(
            {
                "id": case_id,
                "suite": suite,
                "status": _status(case_id, suite),
                "dependency": DEPENDENCIES[case_id],
                "checked_at": datetime.now(UTC).isoformat(),
            }
        )
    manifest = {
        "generated_at": datetime.now(UTC).isoformat(),
        "site_configured": bool(os.environ.get("ASEXT_SITE_BASE_URL")),
        "cases": rows,
    }
    (report / "acceptance_manifest.json").write_text(
        json.dumps(manifest, indent=2),
        encoding="utf-8",
    )
    invocations = report / "invocations.jsonl"
    if not invocations.exists():
        invocations.write_text("", encoding="utf-8")
    print(
        json.dumps(
            {
                "report": str(report),
                "blocked": sum(1 for row in rows if row["status"] == "BLOCKED"),
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

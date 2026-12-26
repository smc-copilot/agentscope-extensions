#!/usr/bin/env python3
"""Workbench acceptance gate. Exit 0/1/2 per PRD §25."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(add_help=True)
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--expect-assertions", type=int, default=0)
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return 2 if exc.code else 0
    if args.expect_assertions < 0:
        return 2
    if args.evidence is None:
        print("missing --evidence", file=sys.stderr)
        return 2
    if not args.evidence.is_file():
        print("evidence file missing", file=sys.stderr)
        return 1
    try:
        payload = json.loads(args.evidence.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        print("evidence unreadable", file=sys.stderr)
        return 1
    if not isinstance(payload, dict):
        print("evidence must be an object", file=sys.stderr)
        return 1
    assertions = payload.get("assertions")
    if not isinstance(assertions, list) or not assertions:
        print("required assertion set empty", file=sys.stderr)
        return 1
    if args.expect_assertions and len(assertions) != args.expect_assertions:
        print("assertion count mismatch", file=sys.stderr)
        return 1
    seen = set()
    for row in assertions:
        identifier = row.get("id") if isinstance(row, dict) else None
        if (
            not isinstance(identifier, str)
            or not identifier.strip()
            or identifier != identifier.strip()
        ):
            print("missing assertion id", file=sys.stderr)
            return 1
        if identifier in seen:
            print("duplicate assertion id", file=sys.stderr)
            return 1
        seen.add(identifier)
    # Explicit smaller counts are fixture checks. A full run must use the
    # approved PR1 + PR2 assertion set, regardless of input row order.
    if not args.expect_assertions or len(assertions) >= 288:
        scope = Path(__file__).with_name("workbench_assertion_ids.json")
        try:
            approved = json.loads(scope.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            print("approved scope unreadable", file=sys.stderr)
            return 1
        if (
            not isinstance(approved, list)
            or len(approved) != 288
            or not all(isinstance(i, str) and i for i in approved)
            or len(set(approved)) != 288
            or seen != set(approved)
        ):
            print("approved assertion set mismatch", file=sys.stderr)
            return 1
    failed = [
        row
        for row in assertions
        if not isinstance(row, dict) or row.get("verdict") != "PASS"
    ]
    if failed:
        print("required assertion not PASS", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

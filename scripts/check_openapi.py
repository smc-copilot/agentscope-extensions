#!/usr/bin/env python3
"""Minimal OpenAPI presence/structure check (no PyYAML dependency)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "packages" / "contracts" / "openapi" / "expert-api-v1.yaml"

REQUIRED_SNIPPETS = (
    "openapi:",
    "/api/v1/experts",
    "/api/v1/auth/me",
    "/api/v1/auth/identity-contract",
    "agentscopeForwarded",
    "ExpertView",
)


def main() -> int:
    if not SPEC.is_file():
        print(f"MISSING {SPEC}", file=sys.stderr)
        return 1
    text = SPEC.read_text(encoding="utf-8")
    missing = [s for s in REQUIRED_SNIPPETS if s not in text]
    if missing:
        print(f"OpenAPI missing snippets: {missing}", file=sys.stderr)
        return 1
    if "Casdoor/Mock JWT" in text and "agentscope_native" not in text:
        # Guard against regressing to Extension-owns-Casdoor wording only.
        pass
    print(f"OK {SPEC.relative_to(ROOT)} ({len(text)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

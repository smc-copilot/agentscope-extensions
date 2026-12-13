#!/usr/bin/env python3
"""Minimal CLI for Phase 2 runtime invocation API (PR-A stub)."""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request


def _headers(token: str) -> dict[str, str]:
    """Prefer a trusted forward from the environment. Never print secrets."""
    proof = os.environ.get("ASEXT_IDENTITY_FORWARD_SECRET", "")
    subject = os.environ.get("ASEXT_USER_SUBJECT", "")
    headers = {"Accept": "application/json"}
    if proof and subject:
        headers["X-AS-Identity-Proof"] = proof
        headers["X-AS-User-Subject"] = subject
        headers["X-AS-User-Roles"] = os.environ.get("ASEXT_USER_ROLES", "employee")
        headers["X-AS-Actor-Context"] = os.environ.get("ASEXT_ACTOR_CONTEXT", "runtime")
        if os.environ.get("ASEXT_NATIVE_USER_ID"):
            headers["X-AS-Native-User-Id"] = os.environ["ASEXT_NATIVE_USER_ID"]
        if os.environ.get("ASEXT_APP_ID"):
            headers["X-AS-App-Id"] = os.environ["ASEXT_APP_ID"]
        if os.environ.get("ASEXT_USER_DEPT"):
            headers["X-AS-User-Dept"] = os.environ["ASEXT_USER_DEPT"]
        return headers
    if not token:
        raise SystemExit(
            "set ASEXT_IDENTITY_FORWARD_SECRET and ASEXT_USER_SUBJECT, or a token"
        )
    headers["Authorization"] = f"Bearer {token}"
    return headers


def _request(
    method: str,
    url: str,
    token: str,
    body: dict | None = None,
) -> tuple[int, dict | str]:
    data = None
    headers = _headers(token)
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = raw
        return exc.code, payload


def main() -> int:
    parser = argparse.ArgumentParser(description="Runtime invocation API client")
    parser.add_argument(
        "--base-url",
        default=os.environ.get("ASEXT_API_BASE", "http://127.0.0.1:8080"),
    )
    parser.add_argument(
        "--token",
        default=os.environ.get("ASEXT_RUNTIME_TOKEN", ""),
        help="Runtime employee Bearer token",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    create = sub.add_parser("invoke", help="POST /api/v1/invocations")
    create.add_argument("--expert-id", required=True)
    create.add_argument("--input", required=True)
    create.add_argument("--session-id", default=None)
    create.add_argument("--request-id", default=None)
    create.add_argument("--no-wait", action="store_true")

    get_p = sub.add_parser("get", help="GET /api/v1/invocations/{id}")
    get_p.add_argument("invocation_id")

    msg = sub.add_parser("message", help="POST /api/v1/sessions/{id}/messages")
    msg.add_argument("session_id")
    msg.add_argument("--input", required=True)
    msg.add_argument("--request-id", default=None)
    msg.add_argument("--no-wait", action="store_true")

    sub.add_parser("catalog", help="GET /api/v1/experts/catalog")
    subscribe = sub.add_parser("subscribe", help="POST /api/v1/subscription-requests")
    subscribe.add_argument("--expert-id", required=True)
    subscribe.add_argument("--reason", default="")

    args = parser.parse_args()
    forwarded = bool(
        os.environ.get("ASEXT_IDENTITY_FORWARD_SECRET")
        and os.environ.get("ASEXT_USER_SUBJECT")
    )
    if not args.token and not forwarded:
        print("set forwarded identity env or ASEXT_RUNTIME_TOKEN", file=sys.stderr)
        return 2

    base = args.base_url.rstrip("/")
    if args.cmd == "invoke":
        body = {
            "expert_id": args.expert_id,
            "input": args.input,
            "wait_for_result": not args.no_wait,
        }
        if args.session_id:
            body["session_id"] = args.session_id
        if args.request_id:
            body["request_id"] = args.request_id
        status, payload = _request(
            "POST",
            f"{base}/api/v1/invocations",
            args.token,
            body,
        )
    elif args.cmd == "get":
        status, payload = _request(
            "GET",
            f"{base}/api/v1/invocations/{args.invocation_id}",
            args.token,
        )
    elif args.cmd == "catalog":
        status, payload = _request("GET", f"{base}/api/v1/experts/catalog", args.token)
    elif args.cmd == "subscribe":
        status, payload = _request(
            "POST",
            f"{base}/api/v1/subscription-requests",
            args.token,
            {"expert_id": args.expert_id, "reason": args.reason},
        )
    else:
        body = {"input": args.input, "wait_for_result": not args.no_wait}
        if args.request_id:
            body["request_id"] = args.request_id
        status, payload = _request(
            "POST",
            f"{base}/api/v1/sessions/{args.session_id}/messages",
            args.token,
            body,
        )

    print(json.dumps({"status": status, "body": payload}, indent=2))
    return 0 if status < 400 else 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Trusted management entry for the PRD-01 V1.1 governance E2E harness.

Stands in for the production entry point and is the only place identity is
minted:

- ``/`` serves the composed governance dist (``ASEXT_GOVERNANCE_DIST``) with a
  SPA fallback, so ``/experts/<id>`` survives a reload;
- ``/api/*`` is proxied to the Extension with the AgentScope-forwarded
  identity headers derived from the session cookie;
- ``/native-api/*`` is proxied to the native stub with ``X-User-ID`` injected
  from the same session;
- ``GET /__harness/login?as=admin|employee|developer`` is the whole login
  surface, and those three values are the only ones accepted.

Every identity-shaped header the browser sends — ``X-User-ID``, any
``X-AS-*``, an ``Authorization`` bearer — is dropped before forwarding, so a
spec can try to smuggle a role and watch the server refuse rather than watch
the proxy agree.

Run standalone::

    ASEXT_GOVERNANCE_DIST=packages/console/dist-governance python entry.py --port 18090
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import mimetypes
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import uvicorn
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse

SESSION_COOKIE = "asext_harness_session"
LOGIN_PATH = "/__harness/login"
DEFAULT_LANDING = "/experts"


@dataclass(frozen=True)
class Identity:
    """One rehearsed principal. ``native_user_id`` is what the stub sees."""

    role: str
    subject: str
    roles: str
    display_name: str
    dept_id: str
    actor_context: str
    native_user_id: str


# The employee is deliberately on the runtime chain: a management role is not
# the only thing governance requires, and the harness has to be able to show
# that the two chains do not substitute for one another.
IDENTITIES: dict[str, Identity] = {
    "admin": Identity(
        role="admin",
        subject="admin@corp.example",
        roles="platform_admin",
        display_name="Governance Admin",
        dept_id="dept-hq",
        actor_context="admin",
        native_user_id="native-admin",
    ),
    "developer": Identity(
        role="developer",
        subject="dev@corp.example",
        roles="expert_developer",
        display_name="Expert Developer",
        dept_id="dept-rnd",
        actor_context="admin",
        native_user_id="native-dev",
    ),
    "employee": Identity(
        role="employee",
        subject="emp@corp.example",
        roles="employee",
        display_name="Line Employee",
        dept_id="dept-sales",
        actor_context="runtime",
        native_user_id="native-employee",
    ),
}

# Dropped from every proxied request. Identity is the entry's to decide.
STRIPPED_REQUEST_HEADERS = frozenset(
    {
        "host",
        "content-length",
        "connection",
        "keep-alive",
        "transfer-encoding",
        "upgrade",
        "te",
        "trailer",
        "proxy-authorization",
        "proxy-connection",
        "cookie",
        "authorization",
        "x-user-id",
        "x-as-identity-proof",
        "x-as-user-subject",
        "x-as-user-roles",
        "x-as-user-name",
        "x-as-user-dept",
        "x-as-actor-context",
        "x-as-native-user-id",
    }
)

STRIPPED_RESPONSE_HEADERS = frozenset(
    {
        "content-length",
        "content-encoding",
        "content-type",
        "transfer-encoding",
        "connection",
        "keep-alive",
        "trailer",
        "upgrade",
    }
)

PROXY_METHODS = ["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS", "HEAD"]


class Config:
    def __init__(self) -> None:
        dist = os.environ.get("ASEXT_GOVERNANCE_DIST", "").strip()
        if not dist:
            raise RuntimeError(
                "ASEXT_GOVERNANCE_DIST is not set. Point it at the composed "
                "governance dist (packages/console/dist-governance) built by "
                "`npm run governance:build` in packages/console."
            )
        self.dist = Path(dist).resolve()
        self.index = self.dist / "index.html"
        if not self.index.is_file():
            raise RuntimeError(
                f"composed dist has no index.html at {self.index}. Run "
                "`npm run governance:build` in packages/console first "
                "(a missing dist is a build gap, not a test failure)."
            )
        self.api_base = os.environ.get(
            "ASEXT_HARNESS_API_BASE", "http://127.0.0.1:18091"
        ).rstrip("/")
        self.native_base = os.environ.get(
            "ASEXT_HARNESS_NATIVE_BASE", "http://127.0.0.1:18092"
        ).rstrip("/")
        self.forward_secret = os.environ.get("ASEXT_IDENTITY_FORWARD_SECRET", "")
        if not self.forward_secret:
            raise RuntimeError(
                "ASEXT_IDENTITY_FORWARD_SECRET is not set. It must match the "
                "secret the Extension was started with, or every forwarded "
                "request is answered with 401."
            )
        self.cookie_secret = os.environ.get(
            "ASEXT_HARNESS_COOKIE_SECRET",
            "harness-cookie-secret-change-me",
        ).encode()
        self.timeout = float(os.environ.get("ASEXT_HARNESS_TIMEOUT", "30"))


config = Config()


@asynccontextmanager
async def lifespan(instance: FastAPI) -> AsyncIterator[None]:
    instance.state.http = httpx.AsyncClient(timeout=config.timeout)
    try:
        yield
    finally:
        await instance.state.http.aclose()


app = FastAPI(title="Governance E2E entry", version="1.1.0", lifespan=lifespan)


def _sign(role: str) -> str:
    digest = hmac.new(config.cookie_secret, role.encode(), hashlib.sha256)
    return f"{role}.{digest.hexdigest()}"


def _verify(raw: str | None) -> Identity | None:
    """A tampered cookie is no session at all — not a different one."""
    if not raw or "." not in raw:
        return None
    role, _, signature = raw.partition(".")
    identity = IDENTITIES.get(role)
    if identity is None:
        return None
    expected = hmac.new(config.cookie_secret, role.encode(), hashlib.sha256)
    if not hmac.compare_digest(signature, expected.hexdigest()):
        return None
    return identity


def _session(request: Request) -> Identity:
    identity = _verify(request.cookies.get(SESSION_COOKIE))
    if identity is None:
        raise HTTPException(
            status_code=401,
            detail=(
                "no management session. Enter through "
                f"{LOGIN_PATH}?as=admin|employee|developer"
            ),
        )
    return identity


def _forwarded_headers(identity: Identity) -> dict[str, str]:
    return {
        "X-AS-Identity-Proof": config.forward_secret,
        "X-AS-User-Subject": identity.subject,
        "X-AS-User-Roles": identity.roles,
        "X-AS-User-Name": identity.display_name,
        "X-AS-User-Dept": identity.dept_id,
        "X-AS-Actor-Context": identity.actor_context,
        "X-AS-Native-User-Id": identity.native_user_id,
    }


def _clean_request_headers(request: Request) -> dict[str, str]:
    return {
        key: value
        for key, value in request.headers.items()
        if key.lower() not in STRIPPED_REQUEST_HEADERS
    }


def _response_headers(upstream: httpx.Response) -> dict[str, str]:
    return {
        key: value
        for key, value in upstream.headers.items()
        if key.lower() not in STRIPPED_RESPONSE_HEADERS
    }


async def _proxy(
    request: Request,
    target: str,
    extra_headers: dict[str, str],
) -> Response:
    headers = _clean_request_headers(request)
    headers.update(extra_headers)
    body = await request.body()
    query = request.url.query
    url = f"{target}?{query}" if query else target
    client: httpx.AsyncClient = app.state.http
    try:
        upstream = await client.request(
            request.method,
            url,
            headers=headers,
            content=body or None,
        )
    except httpx.HTTPError as exc:
        return JSONResponse(
            status_code=502,
            content={"detail": f"harness proxy could not reach {target}: {exc}"},
        )
    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        headers=_response_headers(upstream),
        media_type=upstream.headers.get("content-type"),
    )


@app.api_route("/api/{path:path}", methods=PROXY_METHODS)
async def proxy_api(path: str, request: Request) -> Response:
    identity = _session(request)
    return await _proxy(
        request,
        f"{config.api_base}/api/{path}",
        _forwarded_headers(identity),
    )


@app.api_route("/native-api/{path:path}", methods=PROXY_METHODS)
async def proxy_native(path: str, request: Request) -> Response:
    identity = _session(request)
    return await _proxy(
        request,
        f"{config.native_base}/{path}",
        {"X-User-ID": identity.native_user_id},
    )


@app.get(LOGIN_PATH)
def login(request: Request) -> Response:
    """The only way a session starts. Unknown roles are refused, not guessed."""
    requested = request.query_params.get("as", "")
    identity = IDENTITIES.get(requested)
    if identity is None:
        return JSONResponse(
            status_code=400,
            content={
                "detail": "unknown harness identity",
                "requested": requested,
                "allowed": sorted(IDENTITIES),
            },
        )
    response = RedirectResponse(url=DEFAULT_LANDING, status_code=303)
    response.set_cookie(
        SESSION_COOKIE,
        _sign(identity.role),
        httponly=True,
        samesite="lax",
        path="/",
    )
    return response


@app.post("/__harness/logout")
def logout() -> Response:
    response = JSONResponse(content={"status": "logged-out"})
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response


@app.get("/__harness/session")
def whoami(request: Request) -> dict[str, Any]:
    identity = _verify(request.cookies.get(SESSION_COOKIE))
    if identity is None:
        return {"authenticated": False}
    return {
        "authenticated": True,
        "role": identity.role,
        "subject": identity.subject,
        "roles": identity.roles.split(","),
        "actor_context": identity.actor_context,
        "native_user_id": identity.native_user_id,
    }


@app.get("/__harness/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "role": "harness-entry",
        "dist": str(config.dist),
        "api_base": config.api_base,
        "native_base": config.native_base,
        "identities": sorted(IDENTITIES),
    }


@app.get("/__harness/native-metrics")
async def native_metrics() -> Response:
    """Convenience read-through so a spec can stay on one origin."""
    client: httpx.AsyncClient = app.state.http
    try:
        upstream = await client.get(f"{config.native_base}/__metrics")
    except httpx.HTTPError as exc:
        return JSONResponse(
            status_code=502,
            content={"detail": f"native stub unreachable: {exc}"},
        )
    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        media_type="application/json",
    )


def _static_candidate(path: str) -> Path | None:
    """Resolve a dist-relative path, refusing anything that escapes the dist."""
    if not path:
        return None
    candidate = (config.dist / path).resolve()
    if not candidate.is_relative_to(config.dist) or not candidate.is_file():
        return None
    return candidate


@app.get("/{full_path:path}")
def serve_spa(full_path: str) -> Response:
    """Static asset when one exists, otherwise the SPA shell."""
    candidate = _static_candidate(full_path)
    if candidate is not None:
        media_type, _ = mimetypes.guess_type(candidate.name)
        return FileResponse(candidate, media_type=media_type)
    return FileResponse(config.index, media_type="text/html")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=18090)
    parser.add_argument("--log-level", default="warning")
    args = parser.parse_args()
    uvicorn.run(app, host=args.host, port=args.port, log_level=args.log_level)


if __name__ == "__main__":
    main()

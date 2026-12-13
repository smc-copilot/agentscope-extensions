#!/usr/bin/env python3
"""Start the three-tier governance E2E stack, run Playwright, tear it down.

    native stub      127.0.0.1:18092   GET/POST/PATCH/DELETE /agent/, /__metrics
    Extension API    127.0.0.1:18091   uvicorn, forwarded auth, temp sqlite
    trusted entry    127.0.0.1:18090   composed dist + /api and /native-api proxies

The Extension is started with ``ASEXT_AUTH_MODE=forwarded`` and
``ASEXT_AGENTSCOPE_BASE_URL`` pointed at the stub, so the only identity it
will accept is the one the entry mints, and the only native service it can
reach is the one whose calls we count. Each run gets its own sqlite file in a
temporary directory, so a leftover binding from a previous run can never make
a later run pass.

    python run_harness.py                  # full run: stack + Playwright
    python run_harness.py --keep-running    # stack only, for manual checks
    python run_harness.py -- --headed       # extra args go to Playwright
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

HARNESS_DIR = Path(__file__).resolve().parent
E2E_DIR = HARNESS_DIR.parent
REPO_ROOT = E2E_DIR.parent.parent
PYTHON_SRC = REPO_ROOT / "packages" / "python" / "src"
DEFAULT_DIST = REPO_ROOT / "packages" / "console" / "dist-governance"

CHAT_MODEL_CONFIG = json.dumps(
    {
        "type": "openai",
        "credential_id": "cred_harness_fake",
        "model": "gpt-harness",
        "parameters": {"temperature": 0},
    }
)


@dataclass
class Service:
    name: str
    process: subprocess.Popen[bytes]
    log_path: Path
    health_url: str


def _log(message: str) -> None:
    print(f"[harness] {message}", flush=True)


def _die(message: str, *, code: int = 1) -> None:
    print(f"[harness] {message}", file=sys.stderr, flush=True)
    raise SystemExit(code)


def _port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def _await_health(service: Service, timeout: float) -> None:
    """Poll until the service answers, or report what it logged before dying."""
    deadline = time.monotonic() + timeout
    last_error = "no response"
    while time.monotonic() < deadline:
        if service.process.poll() is not None:
            _die(
                f"{service.name} exited with code {service.process.returncode} "
                f"before becoming healthy\n{_tail(service.log_path)}"
            )
        try:
            with urllib.request.urlopen(service.health_url, timeout=2) as response:
                if response.status < 400:
                    _log(f"{service.name} is up ({service.health_url})")
                    return
                last_error = f"HTTP {response.status}"
        except (urllib.error.URLError, OSError, TimeoutError) as exc:
            last_error = str(exc)
        time.sleep(0.25)
    _die(
        f"{service.name} did not become healthy within {timeout:.0f}s "
        f"({last_error})\n{_tail(service.log_path)}"
    )


def _tail(path: Path, lines: int = 40) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return f"(no log at {path})"
    tail = text.splitlines()[-lines:]
    body = "\n".join(tail) or "(empty)"
    return f"--- {path.name} (last {lines} lines) ---\n{body}"


def _spawn(
    name: str,
    argv: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    log_dir: Path,
    health_url: str,
) -> Service:
    log_path = log_dir / f"{name}.log"
    handle = log_path.open("wb")
    _log(f"starting {name}: {' '.join(argv)}")
    process = subprocess.Popen(
        argv,
        cwd=str(cwd),
        env=env,
        stdout=handle,
        stderr=subprocess.STDOUT,
    )
    return Service(name=name, process=process, log_path=log_path, health_url=health_url)


def _stop(services: list[Service]) -> None:
    for service in reversed(services):
        if service.process.poll() is not None:
            continue
        service.process.terminate()
    for service in reversed(services):
        try:
            service.process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            _log(f"{service.name} ignored terminate; killing")
            service.process.kill()


def _base_env() -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONUNBUFFERED"] = "1"
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = (
        f"{PYTHON_SRC}{os.pathsep}{existing}" if existing else str(PYTHON_SRC)
    )
    return env


def _npx() -> str:
    candidate = "npx.cmd" if os.name == "nt" else "npx"
    resolved = shutil.which(candidate) or shutil.which("npx")
    if resolved is None:
        _die("npx was not found on PATH; Node.js is required to run Playwright")
    return resolved


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--entry-port", type=int, default=18090)
    parser.add_argument("--api-port", type=int, default=18091)
    parser.add_argument("--stub-port", type=int, default=18092)
    parser.add_argument(
        "--dist",
        default=os.environ.get("ASEXT_GOVERNANCE_DIST") or str(DEFAULT_DIST),
        help="composed governance dist (default: packages/console/dist-governance)",
    )
    parser.add_argument(
        "--artifacts",
        default=str(E2E_DIR / ".artifacts"),
        help="where process logs and the Playwright report are written",
    )
    parser.add_argument("--startup-timeout", type=float, default=60.0)
    parser.add_argument(
        "--keep-running",
        action="store_true",
        help="start the stack and wait instead of running Playwright",
    )
    parser.add_argument(
        "playwright_args",
        nargs="*",
        help="extra arguments forwarded to `npx playwright test`",
    )
    args = parser.parse_args()

    dist = Path(args.dist).resolve()
    if not (dist / "index.html").is_file():
        _die(
            f"composed dist not found at {dist}\n"
            "  Build it first:  cd packages/console && npm run governance:build\n"
            "  Or point --dist / ASEXT_GOVERNANCE_DIST at an existing dist.\n"
            "  A missing dist is a build gap, not an E2E failure."
        )

    for label, port in (
        ("entry", args.entry_port),
        ("api", args.api_port),
        ("stub", args.stub_port),
    ):
        if not _port_free(port):
            _die(f"port {port} ({label}) is already in use")

    artifacts = Path(args.artifacts).resolve()
    log_dir = artifacts / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    workdir = Path(tempfile.mkdtemp(prefix="asext-e2e-"))
    forward_secret = secrets.token_urlsafe(24)
    entry_url = f"http://127.0.0.1:{args.entry_port}"
    api_url = f"http://127.0.0.1:{args.api_port}"
    stub_url = f"http://127.0.0.1:{args.stub_port}"

    services: list[Service] = []
    exit_code = 1
    try:
        stub_env = _base_env()
        services.append(
            _spawn(
                "native-stub",
                [
                    sys.executable,
                    str(HARNESS_DIR / "native_stub.py"),
                    "--port",
                    str(args.stub_port),
                ],
                cwd=HARNESS_DIR,
                env=stub_env,
                log_dir=log_dir,
                health_url=f"{stub_url}/__health",
            )
        )
        _await_health(services[-1], args.startup_timeout)

        api_env = _base_env()
        api_env.update(
            {
                "ASEXT_ENV": "development",
                "ASEXT_AUTH_MODE": "forwarded",
                "ASEXT_NATIVE_IDENTITY_MODE": "forwarded_header",
                "ASEXT_IDENTITY_FORWARD_SECRET": forward_secret,
                "ASEXT_AGENTSCOPE_BASE_URL": stub_url,
                "ASEXT_AGENTSCOPE_IDENTITY_MODE": "forward_subject",
                "ASEXT_AGENTSCOPE_TLS_VERIFY": "false",
                "ASEXT_STORAGE_BACKEND": "sqlite",
                "ASEXT_SQLITE_PATH": str(workdir / "experts.db"),
                "ASEXT_NATIVE_UI_BASE_URL": entry_url,
                "ASEXT_NATIVE_UI_AGENT_PATH_TEMPLATE": "/chat/{agent_id}",
                "ASEXT_EXTENSION_BASE_URL": api_url,
                "ASEXT_CORS_ORIGINS": json.dumps([entry_url]),
                "ASEXT_CHAT_MODEL_CONFIG": CHAT_MODEL_CONFIG,
            }
        )
        # No Redis in the harness: the epoch service falls back to sqlite.
        api_env.pop("ASEXT_REDIS_URL", None)
        services.append(
            _spawn(
                "extension-api",
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "agentscope_extensions.api.app:create_app",
                    "--factory",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(args.api_port),
                    "--log-level",
                    "warning",
                ],
                cwd=REPO_ROOT,
                env=api_env,
                log_dir=log_dir,
                health_url=f"{api_url}/health",
            )
        )
        _await_health(services[-1], args.startup_timeout)

        entry_env = _base_env()
        entry_env.update(
            {
                "ASEXT_GOVERNANCE_DIST": str(dist),
                "ASEXT_HARNESS_API_BASE": api_url,
                "ASEXT_HARNESS_NATIVE_BASE": stub_url,
                "ASEXT_IDENTITY_FORWARD_SECRET": forward_secret,
                "ASEXT_HARNESS_COOKIE_SECRET": secrets.token_urlsafe(24),
            }
        )
        services.append(
            _spawn(
                "harness-entry",
                [
                    sys.executable,
                    str(HARNESS_DIR / "entry.py"),
                    "--port",
                    str(args.entry_port),
                ],
                cwd=HARNESS_DIR,
                env=entry_env,
                log_dir=log_dir,
                health_url=f"{entry_url}/__harness/health",
            )
        )
        _await_health(services[-1], args.startup_timeout)

        _log(f"entry     {entry_url}  (login: {entry_url}/__harness/login?as=admin)")
        _log(f"api       {api_url}")
        _log(f"stub      {stub_url}  (metrics: {stub_url}/__metrics)")
        _log(f"dist      {dist}")
        _log(f"logs      {log_dir}")

        if args.keep_running:
            _log("stack is up; press Ctrl+C to tear it down")
            try:
                while all(service.process.poll() is None for service in services):
                    time.sleep(0.5)
            except KeyboardInterrupt:
                _log("interrupted")
            exit_code = 0
            return exit_code

        test_env = dict(os.environ)
        test_env.update(
            {
                "E2E_BASE_URL": entry_url,
                "E2E_API_URL": api_url,
                "E2E_NATIVE_STUB_URL": stub_url,
                "E2E_ARTIFACTS_DIR": str(artifacts),
            }
        )
        argv = [_npx(), "playwright", "test", *args.playwright_args]
        _log(f"running {' '.join(argv)}")
        result = subprocess.run(argv, cwd=str(E2E_DIR), env=test_env, check=False)
        exit_code = result.returncode
        if exit_code != 0:
            for service in services:
                print(_tail(service.log_path), file=sys.stderr)
        return exit_code
    finally:
        _stop(services)
        shutil.rmtree(workdir, ignore_errors=True)
        _log(f"stack stopped (exit {exit_code})")


if __name__ == "__main__":
    raise SystemExit(main())

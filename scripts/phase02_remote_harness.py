"""Deploy isolated Phase 2 compose on 192.168.99.69, run revoke SLA, clean up.

Only creates /tmp/asext-p2-* resources. Does not touch agentscope-* containers.
Env: ASEXT_IT_SSH_HOST/USER/PASSWORD
"""

from __future__ import annotations

import io
import os
import tarfile
import time
from pathlib import Path

import paramiko

ROOT = Path(__file__).resolve().parents[1]
RUN_ID = f"asext-p2-{int(time.time())}"
REMOTE_DIR = f"/tmp/{RUN_ID}"
PROJECT = RUN_ID
PORT_A = 19090
PORT_B = 19091


def _ssh() -> paramiko.SSHClient:
    host = os.environ.get("ASEXT_IT_SSH_HOST", "192.168.99.69")
    user = os.environ.get("ASEXT_IT_SSH_USER", "smc")
    password = os.environ.get("ASEXT_IT_SSH_PASSWORD")
    if not password:
        raise SystemExit("ASEXT_IT_SSH_PASSWORD required")
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(host, username=user, password=password, timeout=30)
    return client


def _run(client: paramiko.SSHClient, cmd: str, timeout: int = 600) -> tuple[int, str]:
    print(f"$ {cmd}")
    _stdin, stdout, stderr = client.exec_command(cmd, timeout=timeout)
    out = (stdout.read() + stderr.read()).decode("utf-8", "replace")
    code = stdout.channel.recv_exit_status()
    print(out[-4000:] if len(out) > 4000 else out)
    return code, out


def _upload_tree(client: paramiko.SSHClient) -> None:
    buf = io.BytesIO()
    exclude = {
        ".git",
        "node_modules",
        ".data",
        "dist",
        "__pycache__",
        ".pytest_cache",
        ".ruff_cache",
        "deliverables",
    }
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for path in ROOT.rglob("*"):
            if not path.is_file():
                continue
            rel = path.relative_to(ROOT).as_posix()
            if any(part in exclude for part in Path(rel).parts):
                continue
            if path.suffix in {".pyc", ".xml"} and "junit" in path.name:
                continue
            tar.add(path, arcname=rel)
    buf.seek(0)
    _run(client, f"mkdir -p {REMOTE_DIR}")
    sftp = client.open_sftp()
    remote_tar = f"{REMOTE_DIR}/src.tgz"
    with sftp.file(remote_tar, "wb") as rf:
        rf.write(buf.read())
    sftp.close()
    code, _ = _run(
        client,
        f"cd {REMOTE_DIR} && tar xzf src.tgz && rm src.tgz",
    )
    if code != 0:
        raise SystemExit("upload extract failed")


def _patch_compose_ports(client: paramiko.SSHClient) -> None:
    # Rewrite published ports to avoid collisions with production.
    compose = f"{REMOTE_DIR}/tests/integration/phase02/compose.yaml"
    _run(
        client,
        "python3 - <<'PY'\n"
        f"from pathlib import Path\n"
        f"p=Path('{compose}')\n"
        "t=p.read_text()\n"
        "t=t.replace('\"18090:8080\"', '\"%d:8080\"')\n"
        "t=t.replace('\"18091:8080\"', '\"%d:8080\"')\n"
        % (PORT_A, PORT_B)
        + "p.write_text(t)\n"
        "print('ports patched')\n"
        "PY",
    )


def main() -> int:
    client = _ssh()
    report_lines: list[str] = [f"run_id={RUN_ID}", f"remote_dir={REMOTE_DIR}"]
    try:
        _upload_tree(client)
        _patch_compose_ports(client)
        compose_file = f"{REMOTE_DIR}/tests/integration/phase02/compose.yaml"
        up = (
            f"cd {REMOTE_DIR} && docker compose -p {PROJECT} -f {compose_file} "
            f"up -d postgres redis"
        )
        code, out = _run(client, up, timeout=300)
        if code != 0:
            report_lines.append("compose_postgres_redis=FAIL")
            return 1
        # Wait healthy
        time.sleep(8)
        # Start APIs (pull python image + pip install may take long)
        code, out = _run(
            client,
            f"cd {REMOTE_DIR} && docker compose -p {PROJECT} -f {compose_file} "
            f"up -d api-a api-b",
            timeout=900,
        )
        if code != 0:
            report_lines.append("compose_api=FAIL")
            return 1
        # Wait for APIs
        for _ in range(60):
            code, out = _run(
                client,
                f"curl -sf http://127.0.0.1:{PORT_A}/health && "
                f"curl -sf http://127.0.0.1:{PORT_B}/health",
                timeout=30,
            )
            if code == 0:
                break
            time.sleep(5)
        else:
            report_lines.append("api_health=FAIL")
            log_cmd = (
                f"cd {REMOTE_DIR} && docker compose -p {PROJECT} "
                f"-f {compose_file} logs --tail=80"
            )
            _run(client, log_cmd)
            return 1
        report_lines.append("api_health=OK")
        rounds = os.environ.get("ASEXT_IT_P2_REVOKE_ROUNDS", "20")
        # Run pytest inside an ephemeral container on host network to avoid
        # modifying the host Python (PEP 668).
        pytest_cmd = (
            "docker run --rm --network host "
            f"-v {REMOTE_DIR}:/app -w /app python:3.12-slim bash -lc "
            f"\"pip install -q -e '.[dev]' && "
            f"ASEXT_IT_P2_API_A=http://127.0.0.1:{PORT_A} "
            f"ASEXT_IT_P2_API_B=http://127.0.0.1:{PORT_B} "
            f"ASEXT_IT_P2_REVOKE_ROUNDS={rounds} "
            "python -m pytest "
            "tests/integration/phase02/test_revoke_sla.py "
            '-v --tb=short"'
        )
        code, out = _run(client, pytest_cmd, timeout=900)
        report_lines.append(f"revoke_sla_exit={code}")
        report_lines.append(out[-2000:])
        return 0 if code == 0 else 1
    finally:
        compose_file = f"{REMOTE_DIR}/tests/integration/phase02/compose.yaml"
        _run(
            client,
            f"cd {REMOTE_DIR} && docker compose -p {PROJECT} -f {compose_file} "
            f"down -v --remove-orphans || true",
            timeout=300,
        )
        # Root-owned __pycache__ from containers — remove via alpine.
        _run(
            client,
            f"docker run --rm -v {REMOTE_DIR}:/wipe alpine:3.20 "
            f"rm -rf /wipe || true; rm -rf {REMOTE_DIR} || true",
            timeout=180,
        )
        client.close()
        print("REPORT:")
        print("\n".join(report_lines))


if __name__ == "__main__":
    raise SystemExit(main())

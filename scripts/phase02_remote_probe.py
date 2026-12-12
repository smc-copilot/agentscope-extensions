"""Read-only probe of 192.168.99.69 for Phase 2 harness feasibility.

Does not modify remote services. Credentials via env only:
  ASEXT_IT_SSH_HOST, ASEXT_IT_SSH_USER, ASEXT_IT_SSH_PASSWORD
"""

from __future__ import annotations

import json
import os
import sys

import paramiko


def main() -> int:
    host = os.environ.get("ASEXT_IT_SSH_HOST", "192.168.99.69")
    user = os.environ.get("ASEXT_IT_SSH_USER", "smc")
    password = os.environ.get("ASEXT_IT_SSH_PASSWORD")
    if not password:
        print("ASEXT_IT_SSH_PASSWORD required", file=sys.stderr)
        return 2
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(host, username=user, password=password, timeout=20)
    cmds = {
        "docker": "docker --version 2>/dev/null || echo MISSING",
        "compose": "docker compose version 2>/dev/null || echo MISSING",
        "disk": "df -h /data /tmp 2>/dev/null | tail -n +1",
        "agentscope": "docker ps --format '{{.Names}}' 2>/dev/null | head",
        "runsc": "which runsc 2>/dev/null || echo MISSING",
    }
    out: dict[str, str] = {}
    for key, cmd in cmds.items():
        _stdin, stdout, stderr = client.exec_command(cmd, timeout=30)
        out[key] = (stdout.read() + stderr.read()).decode("utf-8", "replace").strip()
    client.close()
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

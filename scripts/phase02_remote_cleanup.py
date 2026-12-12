"""Remove leftover /tmp/asext-p2-* harness dirs/containers on the test host."""

from __future__ import annotations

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
    cmds = [
        "docker ps -aq --filter name=asext-p2 | xargs -r docker rm -f",
        "docker volume ls -q | grep asext-p2 | xargs -r docker volume rm",
        "docker network ls -q --filter name=asext-p2 | xargs -r docker network rm",
        (
            "for d in /tmp/asext-p2-*; do "
            '[ -e "$d" ] || continue; '
            'docker run --rm -v "$d":/wipe alpine:3.20 '
            "sh -c 'rm -rf /wipe/..?* /wipe/.[!.]* /wipe/*' || true; "
            'rmdir "$d" 2>/dev/null || rm -rf "$d" || true; '
            "done"
        ),
        "ls /tmp | grep asext-p2 || echo CLEAN",
    ]
    for cmd in cmds:
        print(">", cmd)
        _i, o, e = client.exec_command(cmd, timeout=180)
        print((o.read() + e.read()).decode("utf-8", "replace"))
    client.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

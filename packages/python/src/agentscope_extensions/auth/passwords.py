"""Password hashes for governance accounts.

The hash, salt, and scrypt parameters stay in ``governance_credential``.
Callers must not log the plaintext or put it in API bodies, audits, or errors.
"""

from __future__ import annotations

import hashlib
import hmac
import os
from typing import Any

_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1


def hash_password(password: str) -> dict[str, Any]:
    salt = os.urandom(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
    )
    return {
        "password_hash": digest.hex(),
        "salt": salt.hex(),
        "scrypt_n": _SCRYPT_N,
        "scrypt_r": _SCRYPT_R,
        "scrypt_p": _SCRYPT_P,
    }


def verify_password(password: str, row: Any) -> bool:
    try:
        digest = hashlib.scrypt(
            password.encode("utf-8"),
            salt=bytes.fromhex(str(row["salt"])),
            n=int(row["scrypt_n"]),
            r=int(row["scrypt_r"]),
            p=int(row["scrypt_p"]),
        )
    except (TypeError, ValueError):
        return False
    return hmac.compare_digest(digest.hex(), str(row["password_hash"]))

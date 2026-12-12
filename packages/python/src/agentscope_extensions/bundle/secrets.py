"""Reject secrets and sensitive host paths from ExpertBundle payloads (plan §8.2)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any
from urllib.parse import ParseResult, parse_qsl, unquote, urlparse

from agentscope_extensions.exceptions import SecretDetectedError

FORBIDDEN_KEY_PATTERN = re.compile(
    r"(api[_-]?key|apikey|oauth|client_secret|access_token|refresh_token|"
    r"auth_token|private_key|secret|password|passwd|mcp_password|"
    r"credential|authorization|session_history)",
    re.IGNORECASE,
)

FORBIDDEN_VALUE_PATTERN = re.compile(
    r"("
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|(?<![A-Za-z0-9])sk-[A-Za-z0-9]{16,}"
    r"|AKIA[0-9A-Z]{16}"
    r"|ghp_[A-Za-z0-9]{20,}"
    r"|xox[baprs]-[A-Za-z0-9-]{10,}"
    r"|Bearer\s+[A-Za-z0-9._\-]+"
    r")",
    re.IGNORECASE,
)

URL_PATTERN = re.compile(r"[a-z][a-z0-9+.-]*://[^\s]+", re.IGNORECASE)

FORBIDDEN_FILENAME_PATTERN = re.compile(
    r"(^|/)("
    r"memory\.md"
    r"|\.env(\..+)?"
    r"|id_rsa"
    r"|id_dsa"
    r"|id_ecdsa"
    r"|id_ed25519"
    r"|credentials\.json"
    r"|.*\.pem"
    r"|.*\.p12"
    r"|.*\.key"
    r")$",
    re.IGNORECASE,
)

SENSITIVE_ABSOLUTE_PREFIXES = (
    "/home/",
    "/users/",
    "/root/",
    "/etc/",
    "/var/",
    "/opt/",
    "/usr/",
    "c:\\",
    "d:\\",
)


@dataclass(frozen=True)
class SecretFinding:
    location: str
    kind: str


def _userinfo_has_password(parsed: ParseResult) -> bool:
    if parsed.password:
        return True
    if "@" not in parsed.netloc:
        return False
    userinfo = unquote(parsed.netloc.rsplit("@", 1)[0])
    return ":" in userinfo


def _parse_url(candidate: str) -> ParseResult | None:
    try:
        return urlparse(candidate)
    except ValueError:
        return None


def _contains_url_credentials(text: str, *, depth: int = 0) -> bool:
    if not text or depth > 4:
        return False
    variants = [text]
    decoded = unquote(text)
    if decoded != text:
        variants.append(decoded)
    for raw in variants:
        for match in URL_PATTERN.finditer(raw):
            candidate = match.group(0).rstrip(".,);]")
            parsed = _parse_url(candidate)
            if parsed is None:
                continue
            if _userinfo_has_password(parsed):
                return True
            decoded_parsed = _parse_url(unquote(candidate))
            if decoded_parsed is not None and _userinfo_has_password(decoded_parsed):
                return True
            for part in (parsed.path, parsed.params, parsed.query, parsed.fragment):
                if part and _contains_url_credentials(part, depth=depth + 1):
                    return True
            for key, val in parse_qsl(parsed.query, keep_blank_values=True):
                if FORBIDDEN_KEY_PATTERN.search(unquote(key)):
                    return True
                if val and _contains_url_credentials(unquote(val), depth=depth + 1):
                    return True
    return False


def _scan_url(value: str, prefix: str, findings: list[SecretFinding]) -> None:
    if _contains_url_credentials(value):
        findings.append(SecretFinding(location=prefix, kind="url_credentials"))


def _is_sensitive_path(path: str) -> str | None:
    normalized = path.replace("\\", "/")
    lowered = normalized.lower()
    # URLs are not filesystem paths; credential userinfo is scanned separately.
    if "://" in normalized:
        return None
    posix = PurePosixPath(normalized)
    if posix.is_absolute() or normalized.startswith("~"):
        return "absolute_path"
    first = posix.parts[0] if posix.parts else ""
    if len(first) == 2 and first[1] == ":" and first[0].isalpha():
        return "absolute_path"
    if any(part == ".." for part in posix.parts):
        return "parent_path"
    if FORBIDDEN_FILENAME_PATTERN.search(normalized):
        return "forbidden_filename"
    if lowered.startswith(SENSITIVE_ABSOLUTE_PREFIXES):
        return "host_path"
    return None


def _scan_mapping(value: Any, prefix: str, findings: list[SecretFinding]) -> None:
    if isinstance(value, dict):
        for key, nested in value.items():
            location = f"{prefix}.{key}" if prefix else str(key)
            # Opaque publisher signatures are not scanned for secret substrings.
            if str(key) == "signature" and prefix in {"", "signature"}:
                continue
            if FORBIDDEN_KEY_PATTERN.search(str(key)):
                findings.append(SecretFinding(location=location, kind="forbidden_key"))
            _scan_mapping(nested, location, findings)
        return
    if isinstance(value, list | tuple):
        for index, nested in enumerate(value):
            _scan_mapping(nested, f"{prefix}[{index}]", findings)
        return
    if isinstance(value, str):
        if FORBIDDEN_VALUE_PATTERN.search(value):
            findings.append(SecretFinding(location=prefix, kind="secret_value"))
        _scan_url(value, prefix, findings)
        path_kind = (
            _is_sensitive_path(value) if ("/" in value or "\\" in value) else None
        )
        if path_kind:
            findings.append(SecretFinding(location=prefix, kind=path_kind))
        lowered = value.lower().replace("\\", "/")
        if "://" not in value and any(
            host_prefix in lowered for host_prefix in SENSITIVE_ABSOLUTE_PREFIXES
        ):
            findings.append(SecretFinding(location=prefix, kind="host_path"))
        if "://" not in value and FORBIDDEN_FILENAME_PATTERN.search(lowered):
            findings.append(SecretFinding(location=prefix, kind="forbidden_filename"))


def scan_bundle_payload(
    manifest: dict[str, Any],
    files: dict[str, bytes],
) -> list[SecretFinding]:
    findings: list[SecretFinding] = []
    _scan_mapping(manifest, "", findings)
    for path, content in files.items():
        path_kind = _is_sensitive_path(path)
        if path_kind:
            findings.append(SecretFinding(location=f"files.{path}", kind=path_kind))
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError:
            continue
        if FORBIDDEN_VALUE_PATTERN.search(text):
            findings.append(
                SecretFinding(location=f"files.{path}", kind="secret_value")
            )
        for line in text.splitlines():
            stripped = line.strip()
            if "://" in stripped:
                _scan_url(stripped, f"files.{path}", findings)
        if path.lower().endswith("memory.md"):
            findings.append(
                SecretFinding(location=f"files.{path}", kind="personal_memory")
            )
    return findings


def assert_no_secrets(manifest: dict[str, Any], files: dict[str, bytes]) -> None:
    findings = scan_bundle_payload(manifest, files)
    if not findings:
        return
    issues = [f"{item.location}: {item.kind}" for item in findings]
    raise SecretDetectedError(
        "bundle contains forbidden secrets or sensitive paths",
        issues=issues,
    )

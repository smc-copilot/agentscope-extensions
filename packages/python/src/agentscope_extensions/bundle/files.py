"""File manifest construction and hash verification."""

from __future__ import annotations

from pathlib import PurePosixPath

from agentscope_extensions.bundle.canonical import sha256_bytes
from agentscope_extensions.bundle.models import FileEntry
from agentscope_extensions.exceptions import BundleValidationError

FORBIDDEN_NAMES = frozenset(
    {
        "memory.md",
        ".env",
        "id_rsa",
        "id_dsa",
        "id_ecdsa",
        "id_ed25519",
        "credentials.json",
    }
)


def assert_relative_safe_path(path: str) -> None:
    posix = PurePosixPath(path)
    if not path or posix.is_absolute() or path.startswith("~") or "\\" in path:
        raise BundleValidationError(
            "file path must be a relative POSIX path",
            issues=[path],
        )
    if any(part == ".." for part in posix.parts):
        raise BundleValidationError("file path must not contain '..'", issues=[path])
    name = posix.name.lower()
    if name in FORBIDDEN_NAMES or name.endswith((".pem", ".p12", ".key")):
        raise BundleValidationError("forbidden payload filename", issues=[path])


def file_entry_for(
    path: str, content: bytes, media_type: str | None = None
) -> FileEntry:
    assert_relative_safe_path(path)
    return FileEntry(
        path=path,
        sha256=sha256_bytes(content),
        size=len(content),
        media_type=media_type,
    )


def verify_files(entries: tuple[FileEntry, ...], files: dict[str, bytes]) -> None:
    issues: list[str] = []
    entry_paths = {item.path for item in entries}
    extra = sorted(set(files) - entry_paths)
    missing = sorted(entry_paths - set(files))
    if extra:
        issues.append(f"undeclared files: {extra}")
    if missing:
        issues.append(f"missing files: {missing}")
    for item in entries:
        assert_relative_safe_path(item.path)
        content = files.get(item.path)
        if content is None:
            continue
        digest = sha256_bytes(content)
        if digest != item.sha256:
            issues.append(f"{item.path}: sha256 mismatch")
        if len(content) != item.size:
            issues.append(f"{item.path}: size mismatch")
    if issues:
        raise BundleValidationError(
            "bundle file manifest is inconsistent", issues=issues
        )

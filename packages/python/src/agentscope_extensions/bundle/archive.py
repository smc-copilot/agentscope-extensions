"""Import and export ExpertBundle archives (YAML manifest + files)."""

from __future__ import annotations

import io
import tarfile
from pathlib import PurePosixPath
from typing import Any

import yaml

from agentscope_extensions.bundle.models import BundlePackage
from agentscope_extensions.bundle.parse import bundle_from_dict
from agentscope_extensions.exceptions import BundleValidationError

MANIFEST_NAME = "manifest.yaml"
MAX_ARCHIVE_BYTES = 4 * 1024 * 1024
MAX_ARCHIVE_MEMBERS = 256
MAX_MEMBER_BYTES = 2 * 1024 * 1024
MAX_TOTAL_BYTES = 8 * 1024 * 1024


def export_archive(package: BundlePackage) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        manifest = yaml.safe_dump(
            package.bundle.to_dict(),
            sort_keys=False,
            allow_unicode=True,
        ).encode("utf-8")
        _add_bytes(archive, MANIFEST_NAME, manifest)
        for path, content in sorted(package.files.items()):
            _add_bytes(archive, f"files/{path}", content)
    return buffer.getvalue()


def load_archive(data: bytes) -> tuple[dict[str, Any], dict[str, bytes]]:
    if len(data) > MAX_ARCHIVE_BYTES:
        raise BundleValidationError(
            "archive exceeds size limit",
            issues=[f"compressed size {len(data)} > {MAX_ARCHIVE_BYTES}"],
        )
    buffer = io.BytesIO(data)
    files: dict[str, bytes] = {}
    manifest_raw: bytes | None = None
    remaining = MAX_TOTAL_BYTES
    members = 0
    with tarfile.open(fileobj=buffer, mode="r:gz") as archive:
        for member in archive.getmembers():
            if not member.isfile():
                continue
            members += 1
            if members > MAX_ARCHIVE_MEMBERS:
                raise BundleValidationError(
                    "archive has too many members",
                    issues=[str(MAX_ARCHIVE_MEMBERS)],
                )
            name = _safe_member_name(member.name)
            extracted = archive.extractfile(member)
            if extracted is None:
                continue
            payload, remaining = _read_member(extracted, member, remaining)
            if name == MANIFEST_NAME:
                manifest_raw = payload
            elif name.startswith("files/"):
                relative = name[len("files/") :]
                if not relative:
                    raise BundleValidationError("empty file path in archive")
                files[relative] = payload
            else:
                raise BundleValidationError(
                    "unexpected archive member",
                    issues=[name],
                )
    if manifest_raw is None:
        raise BundleValidationError("archive is missing manifest.yaml")
    loaded = yaml.safe_load(manifest_raw)
    if not isinstance(loaded, dict):
        raise BundleValidationError("manifest.yaml must be a mapping")
    return loaded, files


def import_archive(data: bytes) -> BundlePackage:
    loaded, files = load_archive(data)
    return BundlePackage(
        bundle=bundle_from_dict(loaded),
        files=files,
        source_manifest=loaded,
    )


def _read_member(
    extracted: Any, member: tarfile.TarInfo, remaining: int
) -> tuple[bytes, int]:
    declared = member.size
    if declared < 0 or declared > MAX_MEMBER_BYTES:
        raise BundleValidationError(
            "archive member exceeds size limit",
            issues=[member.name],
        )
    if declared > remaining:
        raise BundleValidationError(
            "archive exceeds total size limit",
            issues=[member.name],
        )
    payload = extracted.read(declared + 1)
    if len(payload) > declared:
        raise BundleValidationError(
            "archive member is larger than its declared size",
            issues=[member.name],
        )
    if len(payload) > MAX_MEMBER_BYTES:
        raise BundleValidationError(
            "archive member exceeds size limit",
            issues=[member.name],
        )
    return payload, remaining - len(payload)


def _add_bytes(archive: tarfile.TarFile, name: str, data: bytes) -> None:
    info = tarfile.TarInfo(name=name)
    info.size = len(data)
    archive.addfile(info, io.BytesIO(data))


def _safe_member_name(name: str) -> str:
    posix = PurePosixPath(name)
    if posix.is_absolute() or any(part == ".." for part in posix.parts):
        raise BundleValidationError("archive member path is unsafe", issues=[name])
    return str(posix)

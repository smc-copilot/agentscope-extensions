"""Import and export ExpertBundle archives (YAML manifest + files)."""

from __future__ import annotations

import io
import tarfile
from pathlib import PurePosixPath

import yaml

from agentscope_extensions.bundle.models import BundlePackage
from agentscope_extensions.bundle.parse import bundle_from_dict
from agentscope_extensions.exceptions import BundleValidationError

MANIFEST_NAME = "manifest.yaml"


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


def import_archive(data: bytes) -> BundlePackage:
    buffer = io.BytesIO(data)
    files: dict[str, bytes] = {}
    manifest_raw: bytes | None = None
    with tarfile.open(fileobj=buffer, mode="r:gz") as archive:
        for member in archive.getmembers():
            if not member.isfile():
                continue
            name = _safe_member_name(member.name)
            extracted = archive.extractfile(member)
            if extracted is None:
                continue
            payload = extracted.read()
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
    bundle = bundle_from_dict(loaded)
    return BundlePackage(bundle=bundle, files=files)


def _add_bytes(archive: tarfile.TarFile, name: str, data: bytes) -> None:
    info = tarfile.TarInfo(name=name)
    info.size = len(data)
    archive.addfile(info, io.BytesIO(data))


def _safe_member_name(name: str) -> str:
    posix = PurePosixPath(name)
    if posix.is_absolute() or any(part == ".." for part in posix.parts):
        raise BundleValidationError("archive member path is unsafe", issues=[name])
    return str(posix)

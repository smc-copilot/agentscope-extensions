"""PEP 440 compatibility checks against the declared AgentScope runtime."""

from __future__ import annotations

from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.version import InvalidVersion, Version


def runtime_satisfies(runtime_version: str, spec: str) -> bool:
    try:
        parsed = Version(runtime_version)
        specifier = SpecifierSet(spec)
    except (InvalidVersion, InvalidSpecifier):
        return runtime_version == spec
    return parsed in specifier

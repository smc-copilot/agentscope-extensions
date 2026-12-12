"""Load and apply the ExpertBundle JSON Schema."""

from __future__ import annotations

from functools import lru_cache
from importlib.resources import files
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import ValidationError

from agentscope_extensions.exceptions import BundleValidationError

SCHEMA_RESOURCE = "expert-bundle-v1.json"


@lru_cache(maxsize=1)
def load_schema() -> dict[str, Any]:
    resource = files("agentscope_extensions.bundle").joinpath(
        "schemas", SCHEMA_RESOURCE
    )
    import json

    return json.loads(resource.read_text(encoding="utf-8"))


def validate_schema(manifest: dict[str, Any]) -> None:
    validator = Draft202012Validator(load_schema(), format_checker=FormatChecker())
    errors = sorted(validator.iter_errors(manifest), key=lambda err: list(err.path))
    if not errors:
        return
    issues = [_format_error(error) for error in errors]
    raise BundleValidationError("ExpertBundle schema validation failed", issues=issues)


def _format_error(error: ValidationError) -> str:
    path = ".".join(str(part) for part in error.absolute_path) or "$"
    return f"{path}: {error.message}"

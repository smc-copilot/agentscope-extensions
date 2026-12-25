"""Reuse unit TestClient fixtures for local workbench integration checks."""

from tests.unit.conftest import (  # noqa: F401
    admin_token,
    as_mock,
    client,
    mock_verifier,
    settings,
)

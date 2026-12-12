"""Shared errors for expert asset management (plan §8)."""

from __future__ import annotations


class ExpertManagementError(Exception):
    """Base error for bundle, release, and evaluation flows."""


class BundleValidationError(ExpertManagementError):
    """Manifest, files, or schema failed validation."""

    def __init__(self, message: str, issues: list[str] | None = None) -> None:
        super().__init__(message)
        self.issues = issues or [message]


class SecretDetectedError(BundleValidationError):
    """Bundle contained a forbidden secret or sensitive path."""


class SignatureError(ExpertManagementError):
    """Signing or signature verification failed."""


class DependencyError(ExpertManagementError):
    """Required dependency is missing, revoked, or incompatible."""

    def __init__(self, message: str, issues: list[str] | None = None) -> None:
        super().__init__(message)
        self.issues = issues or [message]


class ReleaseStateError(ExpertManagementError):
    """Illegal version lifecycle transition."""


class EvaluationGateError(ExpertManagementError):
    """Release blocked because evaluation evidence is missing or unbound."""


class SagaError(ExpertManagementError):
    """Install saga failed, is partial, or cannot be retried."""


class IntegrationNotConfiguredError(ExpertManagementError):
    """An external system adapter was invoked without a live runner."""

"""Skeleton unit tests: package identity and AgentScope baseline pin."""

from __future__ import annotations

from importlib.metadata import version

import pytest

import agentscope_extensions

pytestmark = pytest.mark.unit


def test_version_matches_package_metadata() -> None:
    assert agentscope_extensions.__version__ == "0.7.0"
    assert version("agentscope-extensions") == "0.7.0"


def test_production_candidate_is_official_v2_0_13() -> None:
    assert agentscope_extensions.AGENTSCOPE_PRODUCTION_CANDIDATE == "2.0.13"
    assert (
        agentscope_extensions.AGENTSCOPE_PRODUCTION_CANDIDATE_COMMIT
        == "2a736ad65c8be91f59717bb6093af0d8f7633a98"
    )


def test_tracking_version_is_not_the_production_baseline() -> None:
    assert agentscope_extensions.AGENTSCOPE_TRACKING_VERSION == "2.0.14dev"
    assert (
        agentscope_extensions.AGENTSCOPE_TRACKING_VERSION
        != agentscope_extensions.AGENTSCOPE_PRODUCTION_CANDIDATE
    )

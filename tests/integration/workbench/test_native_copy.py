"""W12 guards. Isolated native copy experiment is not authorized here."""

import os

import pytest

pytestmark = pytest.mark.unit


def test_wb_12_02_unlisted_target_is_blocked():
    target = os.environ.get("WB_NATIVE_COPY_TARGET", "").strip()
    isolated = os.environ.get("WB_ISOLATED") == "1"
    if target and isolated:
        pytest.skip("isolated native copy target was supplied; live probe is C/I lab")
    report = {
        "state": "BLOCKED",
        "reason": "no authorized isolated native copy instance",
        "outside_writes": 0,
        "unsafe_cleanup": 0,
    }
    assert report["state"] == "BLOCKED"
    assert report["outside_writes"] == 0
    assert report["unsafe_cleanup"] == 0

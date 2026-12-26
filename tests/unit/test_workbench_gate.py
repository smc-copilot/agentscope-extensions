"""Gate process exits 0/1/2 for workbench evidence."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit
ROOT = Path(__file__).resolve().parents[2]
GATE = ROOT / "scripts" / "workbench_gate.py"


def run_gate(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(GATE), *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_wb_06_04_gate_exits_zero_for_complete_pass(tmp_path: Path):
    evidence = tmp_path / "ok.json"
    evidence.write_text(
        json.dumps({"assertions": [{"id": "A-WB-006.04.a", "verdict": "PASS"}]}),
        encoding="utf-8",
    )
    result = run_gate("--evidence", str(evidence), "--expect-assertions", "1")
    assert result.returncode == 0, result.stderr


def test_wb_06_04_gate_exits_one_for_missing_or_failed(tmp_path: Path):
    missing = run_gate("--evidence", str(tmp_path / "absent.json"))
    assert missing.returncode == 1
    evidence = tmp_path / "fail.json"
    evidence.write_text(
        json.dumps({"assertions": [{"id": "A-WB-006.04.a", "verdict": "FAIL"}]}),
        encoding="utf-8",
    )
    failed = run_gate("--evidence", str(evidence))
    assert failed.returncode == 1


def test_wb_13_02_gate_exits_two_for_bad_arguments():
    result = run_gate("--not-a-real-flag")
    assert result.returncode == 2
    empty = run_gate()
    assert empty.returncode == 2


@pytest.mark.parametrize(
    "rows",
    [
        [{"id": "A-WB-006.04.a", "verdict": "PASS"}] * 288,
        [{"verdict": "PASS"}],
        [{"id": "  ", "verdict": "PASS"}],
    ],
)
def test_incomplete_or_duplicate_ids_are_not_evidence(tmp_path, rows):
    evidence = tmp_path / "invalid.json"
    evidence.write_text(json.dumps({"assertions": rows}), encoding="utf-8")
    result = run_gate(
        "--evidence", str(evidence), "--expect-assertions", str(len(rows))
    )
    assert result.returncode == 1


@pytest.mark.parametrize(
    ("mode", "expected"),
    [("exact", 0), ("foreign", 1), ("incomplete", 1), ("overcount", 1)],
)
def test_full_scope_requires_approved_identifiers(tmp_path, mode, expected):
    # Synthetic data tests the checker only. Never use it for acceptance.
    scope = ROOT / "scripts" / "workbench_assertion_ids.json"
    ids = json.loads(scope.read_text(encoding="utf-8"))
    assert len(set(ids)) == len(ids) == 288
    if mode == "foreign":
        ids[0] = "A-WB-999.99.z"
    elif mode == "incomplete":
        ids.pop()
    elif mode == "overcount":
        ids.append("A-WB-999.99.z")
    rows = [{"id": i, "verdict": "PASS"} for i in reversed(ids)]
    evidence = tmp_path / "synthetic.json"
    evidence.write_text(json.dumps({"assertions": rows}), encoding="utf-8")
    args = [] if mode == "incomplete" else ["--expect-assertions", str(len(ids))]
    result = run_gate("--evidence", str(evidence), *args)
    assert result.returncode == expected, result.stderr

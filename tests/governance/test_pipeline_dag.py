from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.validate_pipeline_dag import validate_pipeline_dag


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "validate_pipeline_dag.py"


def write_dag(tmp_path: Path, stages: str) -> Path:
    path = tmp_path / "pipeline.yaml"
    path.write_text("stages:\n" + stages, encoding="utf-8")
    return path


def error_codes(result: dict[str, object]) -> set[str]:
    errors = result["errors"]
    assert isinstance(errors, list)
    return {str(error["code"]) for error in errors}


def test_valid_dag_with_transitive_flagship_gates(tmp_path: Path) -> None:
    path = write_dag(
        tmp_path,
        """\
  - id: P0
    name: control readiness
    depends_on: []
    required_gates_in: []
    gates_out: [GP5]
  - id: P1
    name: blinded validation
    depends_on: [P0]
    required_gates_in: [GP5]
    gates_out: [G11]
  - id: P2
    name: field evidence
    depends_on: [P1]
    required_gates_in: [G11]
    gates_out: [G12, G13]
  - id: P3
    name: Nature flagship submission
    depends_on: [P2]
    required_gates_in: [GP5, G11, G12, G13]
    gates_out: [G14]
""",
    )

    result = validate_pipeline_dag(path)
    assert result["valid"] is True
    assert result["errors"] == []


def test_duplicate_gate_producer_is_rejected(tmp_path: Path) -> None:
    path = write_dag(
        tmp_path,
        """\
  - {id: A, name: first, depends_on: [], required_gates_in: [], gates_out: [G0]}
  - {id: B, name: second, depends_on: [], required_gates_in: [], gates_out: [G0]}
""",
    )
    result = validate_pipeline_dag(path)
    assert result["valid"] is False
    assert "DUPLICATE_GATE_PRODUCER" in error_codes(result)


@pytest.mark.parametrize(
    ("stages", "expected_code"),
    [
        (
            "  - {id: A, name: self, depends_on: [A], "
            "required_gates_in: [], gates_out: [G0]}\n",
            "SELF_DEPENDENCY",
        ),
        (
            "  - {id: A, name: first, depends_on: [B], "
            "required_gates_in: [], gates_out: [G0]}\n"
            "  - {id: B, name: second, depends_on: [A], "
            "required_gates_in: [], gates_out: [G1]}\n",
            "DAG_CYCLE",
        ),
    ],
)
def test_self_loop_and_multi_stage_cycle_are_rejected(
    tmp_path: Path, stages: str, expected_code: str
) -> None:
    result = validate_pipeline_dag(write_dag(tmp_path, stages))
    assert result["valid"] is False
    assert expected_code in error_codes(result)
    assert "DAG_CYCLE" in error_codes(result)


def test_gate_producer_must_be_transitive_dependency(tmp_path: Path) -> None:
    path = write_dag(
        tmp_path,
        """\
  - {id: A, name: producer, depends_on: [], required_gates_in: [], gates_out: [G0]}
  - {id: B, name: other branch, depends_on: [], required_gates_in: [], gates_out: [G1]}
  - {id: C, name: consumer, depends_on: [B], required_gates_in: [G0], gates_out: [G2]}
""",
    )
    result = validate_pipeline_dag(path)
    assert result["valid"] is False
    assert "GATE_PRODUCER_NOT_ANCESTOR" in error_codes(result)


def test_flagship_submission_cannot_omit_mandatory_gates(tmp_path: Path) -> None:
    path = write_dag(
        tmp_path,
        """\
  - {id: A, name: precursor, depends_on: [], required_gates_in: [], gates_out: [GP5]}
  - {id: B, name: Nature submission, depends_on: [A], required_gates_in: [GP5], gates_out: [G14]}
""",
    )
    result = validate_pipeline_dag(path)
    missing = {
        error["gate"]
        for error in result["errors"]
        if error["code"] == "FLAGSHIP_GATE_MISSING"
    }
    assert result["valid"] is False
    assert missing == {"G11", "G12", "G13"}


def test_stage_cannot_require_its_own_output_gate(tmp_path: Path) -> None:
    path = write_dag(
        tmp_path,
        """\
  - {id: A, name: invalid, depends_on: [], required_gates_in: [G0], gates_out: [G0]}
""",
    )
    result = validate_pipeline_dag(path)
    assert result["valid"] is False
    assert "SELF_GATE_REQUIREMENT" in error_codes(result)


def test_cli_always_emits_json_and_strict_mode_fails_closed(tmp_path: Path) -> None:
    invalid_path = write_dag(
        tmp_path,
        """\
  - {id: A, name: broken, depends_on: [MISSING], required_gates_in: [], gates_out: [G0]}
""",
    )
    relaxed = subprocess.run(
        [sys.executable, str(SCRIPT), str(invalid_path)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    strict = subprocess.run(
        [sys.executable, str(SCRIPT), str(invalid_path), "--strict"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    relaxed_payload = json.loads(relaxed.stdout)
    strict_payload = json.loads(strict.stdout)
    assert relaxed.returncode == 0
    assert strict.returncode != 0
    assert relaxed_payload["valid"] is False
    assert strict_payload == relaxed_payload
    assert "UNKNOWN_DEPENDENCY" in error_codes(strict_payload)

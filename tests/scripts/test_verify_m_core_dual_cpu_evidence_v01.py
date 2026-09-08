from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

import scripts.verify_m_core_dual_cpu_evidence_v01 as verifier


def _receipt(*, complete: bool, numpy_version: str = "2.3.3") -> dict[str, Any]:
    return {
        "receipt_content_sha256": "a" * 64,
        "result": {"report_execution_complete": complete},
        "runtime": {
            "environment": {
                "MKL_NUM_THREADS": "1",
                "NUMEXPR_NUM_THREADS": "1",
                "OMP_NUM_THREADS": "1",
                "OPENBLAS_NUM_THREADS": "1",
                "PYTHONHASHSEED": "0",
                "PYTHONHOME": None,
                "PYTHONNOUSERSITE": "1",
                "PYTHONPATH": None,
            },
            "imported_modules": {"numpy": {"version": numpy_version}},
            "python": {"version": "3.13.13"},
            "sys_flags": [
                {"name": "dont_write_bytecode", "value": 1},
                {"name": "hash_randomization", "value": 0},
                {"name": "no_user_site", "value": 1},
            ],
            "user_site": {"enabled": False},
        },
    }


def _run(
    label: str,
    report: bytes | None,
    *,
    complete: bool | None,
    exit_code: int | None = 0,
) -> verifier._Run:
    host_role, slot = label.split("_")
    repeat_index = int(slot[1:])
    receipt = None if complete is None else _receipt(complete=complete)
    return verifier._Run(
        host_role=host_role,
        slot=slot,
        run_label=label,
        repeat_index=repeat_index,
        exit_code=exit_code,
        report_bytes=report,
        receipt_bytes=None if receipt is None else b"receipt\n",
        receipt=receipt,
    )


def _report(*, value: float, label: str = "fixed") -> bytes:
    return verifier._canonical_bytes(
        {
            "label": label,
            "report_content_sha256": "b" * 64,
            "value": value,
        }
    )


def test_cross_host_classification_distinguishes_all_four_protocol_cases() -> None:
    equal = _report(value=1.0)
    complete_equal = [
        _run(label, equal, complete=True) for label in ("cpu1_r1", "cpu1_r2", "cpu2_r1", "cpu2_r2")
    ]
    classification, flags = verifier._classify(complete_equal)
    assert classification == "CROSS_HOST_REPORT_BYTES_EQUAL_COMPATIBILITY_OBSERVATION"
    assert flags["all_four_reports_complete"] is True

    numerical = [
        _run(label, _report(value=float(index)), complete=True)
        for index, label in enumerate(("cpu1_r1", "cpu1_r2", "cpu2_r1", "cpu2_r2"), start=1)
    ]
    assert verifier._classify(numerical)[0] == "CROSS_HOST_NUMERICAL_SENSITIVITY"

    incomplete = [
        _run(label, equal, complete=False, exit_code=2)
        for label in ("cpu1_r1", "cpu1_r2", "cpu2_r1", "cpu2_r2")
    ]
    assert verifier._classify(incomplete)[0] == "EQUAL_INCOMPLETE_FAILURE_REPORTS"

    categorical = list(complete_equal)
    categorical[-1] = _run("cpu2_r2", _report(value=1.0, label="changed"), complete=True)
    assert verifier._classify(categorical)[0] == "NONNUMERICAL_OR_INCOMPLETE_DIVERGENCE"


def test_within_host_classification_requires_two_validated_complete_runs() -> None:
    report = _report(value=1.0)
    equal = [_run("cpu1_r1", report, complete=True), _run("cpu1_r2", report, complete=True)]
    assert verifier._within_host_classification(equal) == "WITHIN_HOST_REPORT_BYTES_EQUAL"

    different = [equal[0], _run("cpu1_r2", _report(value=2.0), complete=True)]
    assert verifier._within_host_classification(different) == "WITHIN_HOST_REPORT_BYTES_DIFFER"

    partial = [equal[0], _run("cpu1_r2", None, complete=None, exit_code=7)]
    assert verifier._within_host_classification(partial) == "INCOMPLETE_OR_INVALID_RUN"


def test_runtime_classification_uses_observed_versions_and_isolated_environment() -> None:
    assert (
        verifier._runtime_classification(_receipt(complete=True), host_role="cpu1")
        == "PROJECT_DECLARED_PYTHON_AND_NUMPY_BOUNDS_OBSERVED"
    )
    assert (
        verifier._runtime_classification(
            _receipt(complete=True, numpy_version="1.26.4"), host_role="cpu2"
        )
        == "BELOW_PROJECT_NUMPY_BOUND_COMPATIBILITY_DIAGNOSTIC"
    )
    changed = _receipt(complete=True)
    changed["runtime"]["environment"]["PYTHONHOME"] = "unexpected"
    with pytest.raises(verifier.EvidenceValidationError, match="environment"):
        verifier._runtime_classification(changed, host_role="cpu1")


def test_missing_output_is_accepted_only_when_inventory_also_lacks_it() -> None:
    assert (
        verifier._run_output_payload(
            {"state": "MISSING"},
            expected_relative="runs/r1/report.json",
            expected_role="report",
            files={},
            inventory={},
            name="fixture report",
        )
        is None
    )
    with pytest.raises(verifier.EvidenceValidationError, match="says missing"):
        verifier._run_output_payload(
            {"state": "MISSING"},
            expected_relative="runs/r1/report.json",
            expected_role="report",
            files={"runs/r1/report.json": b"present"},
            inventory={},
            name="fixture report",
        )


def test_strict_json_and_exclusive_output_fail_closed(tmp_path: Path) -> None:
    with pytest.raises(verifier.EvidenceValidationError, match="duplicate"):
        verifier._strict_document_bytes(b'{"x":1,"x":2}\n', name="duplicate fixture")
    with pytest.raises(verifier.EvidenceValidationError, match="non-finite"):
        verifier._strict_document_bytes(b'{"x":NaN}\n', name="non-finite fixture")

    tmp_path.mkdir(exist_ok=True)
    output = tmp_path / "comparison.json"
    output.write_bytes(b"competing-output")
    with pytest.raises(FileExistsError):
        verifier._exclusive_write(output, b"replacement")
    assert output.read_bytes() == b"competing-output"
    assert (
        hashlib.sha256(output.read_bytes()).hexdigest()
        == hashlib.sha256(b"competing-output").hexdigest()
    )


def test_cli_imports_from_clean_isolated_path_without_pythonpath() -> None:
    environment = dict(os.environ)
    environment.pop("PYTHONPATH", None)
    completed = subprocess.run(
        [sys.executable, "-s", "-B", os.fspath(Path(verifier.__file__)), "--help"],
        cwd=verifier.ROOT,
        env=environment,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr.decode(errors="replace")


def test_comparison_output_cannot_mutate_an_evidence_root(tmp_path: Path) -> None:
    origin = tmp_path / "origin.json"
    archive = tmp_path / "source.zip"
    cpu1 = tmp_path / "cpu1"
    cpu2 = tmp_path / "cpu2"
    cpu1.mkdir()
    cpu2.mkdir()
    origin.write_bytes(b"not parsed because path policy fails first")
    archive.write_bytes(b"not parsed because path policy fails first")

    with pytest.raises(verifier.EvidenceValidationError, match="outside both"):
        verifier.verify_dual_cpu_evidence(
            origin_record=origin,
            source_archive=archive,
            cpu1_evidence=cpu1,
            cpu2_evidence=cpu2,
            output=cpu1 / "comparison.json",
        )

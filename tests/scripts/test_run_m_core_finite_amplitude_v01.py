from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

import scripts.run_m_core_finite_amplitude_v01 as runner


@pytest.fixture
def tmp_path() -> Path:
    path = Path.cwd() / f".test-mcore-runner-{uuid.uuid4().hex}"
    try:
        yield path
    finally:
        if path.exists():
            shutil.rmtree(path)


def _seal_report(report: dict[str, Any]) -> dict[str, Any]:
    body = dict(report)
    body.pop("report_content_sha256", None)
    report["report_content_sha256"] = runner._sha256(
        json.dumps(
            body,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    )
    return report


def _fake_report(
    *,
    status: str = "DEVELOPMENT_COMPLETE",
    simulation_error: bool = False,
    measurement_error: bool = False,
) -> dict[str, Any]:
    return _seal_report(
        {
            "configuration_sha256": runner.M_CORE_V01_CONFIG_SHA256,
            "status": status,
            "simulations": [{"execution_status": "ERROR" if simulation_error else "PASS"}],
            "measurements": [{"measurement_status": "ERROR" if measurement_error else "PASS"}],
            "summary": {"summary_role": "test_fixture_only"},
        }
    )


def _identity(*, run_label: str = "cpu1_r1", repeat_index: int = 1) -> dict[str, object]:
    return {
        "run_label": run_label,
        "repeat_index": repeat_index,
        "source_archive_sha256": "b" * 64,
        "source_commit": "c" * 40,
        "source_tree": "d" * 40,
        "configuration_sha256": runner.M_CORE_V01_CONFIG_SHA256,
    }


def _execute(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    report: dict[str, Any] | None = None,
) -> tuple[Path, Path, dict[str, Any]]:
    selected_report = _fake_report() if report is None else report
    monkeypatch.setattr(
        runner,
        "run_m_core_finite_amplitude_development_v01",
        lambda: selected_report,
    )
    monkeypatch.setattr(
        runner,
        "validate_m_core_finite_amplitude_v01_report",
        lambda value, **_kwargs: None,
    )
    output = tmp_path / "report.json"
    receipt = tmp_path / "receipt.json"
    result = runner.execute(
        output=output,
        receipt=receipt,
        source_archive_sha256="b" * 64,
        source_commit="c" * 40,
        source_tree="d" * 40,
        run_label="cpu1_r1",
        repeat_index=1,
    )
    return output, receipt, result


def _reself_hash(receipt: dict[str, Any]) -> bytes:
    body = dict(receipt)
    del body["receipt_content_sha256"]
    receipt["receipt_content_sha256"] = runner._sha256(runner._canonical_bytes(body))
    return runner._canonical_bytes(receipt)


def test_runner_records_fixed_source_and_structured_runtime_and_validates_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    report = _fake_report()
    output, receipt_path, receipt = _execute(tmp_path, monkeypatch, report=report)

    report_bytes = output.read_bytes()
    receipt_bytes = receipt_path.read_bytes()
    assert report_bytes == runner._canonical_bytes(report)
    assert receipt_bytes == runner._canonical_bytes(receipt)
    assert receipt["result"]["report_execution_complete"] is True
    assert receipt["result"]["report_file_sha256"] == runner._sha256(report_bytes)
    assert receipt["empirical_evidence_claimed"] is False
    assert receipt["integrity"] == {
        "self_hash_role": "accidental_corruption_detection_only",
        "external_authenticity_provided": False,
    }
    assert set(receipt["timing"]) == {
        "model_and_validation_started_at_utc",
        "model_and_validation_finished_at_utc",
        "model_and_validation_elapsed_seconds",
    }
    runtime = receipt["runtime"]
    assert set(runtime["imported_modules"]) == {
        "numpy",
        "scipy",
        "cascade_pinn",
        "m_core",
    }
    for module in runtime["imported_modules"].values():
        assert Path(module["resolved_path"]).is_file()
        assert len(module["regular_file_sha256"]) == 64
    assert runtime["imported_modules"]["cascade_pinn"]["loaded_from_current_source_root"] is True
    assert runtime["imported_modules"]["m_core"]["loaded_from_current_source_root"] is True
    assert runtime["numpy"]["configuration"]["available"] is True
    assert isinstance(runtime["numpy"]["runtime"], dict)
    assert runtime["sys_flags"]
    assert set(runtime["environment"]) == set(runner._ENVIRONMENT_NAMES)

    validated = runner.validate_receipt_bytes(
        receipt_bytes,
        report_bytes,
        expected_run_identity=_identity(),
    )
    assert validated == receipt


def test_cross_runtime_receipt_mode_skips_only_numerical_replay(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output, receipt_path, receipt = _execute(tmp_path, monkeypatch)
    observed_modes: list[bool] = []

    def validate_structure(value: object, *, perform_numerical_replay: bool) -> None:
        assert value == _fake_report()
        observed_modes.append(perform_numerical_replay)

    monkeypatch.setattr(
        runner,
        "validate_m_core_finite_amplitude_v01_report",
        validate_structure,
    )
    validated = runner.validate_receipt_bytes(
        receipt_path.read_bytes(),
        output.read_bytes(),
        expected_run_identity=_identity(),
        perform_numerical_replay=False,
    )

    assert validated == receipt
    assert observed_modes == [False]
    with pytest.raises(TypeError, match="exact boolean"):
        runner.validate_receipt_bytes(
            receipt_path.read_bytes(),
            output.read_bytes(),
            expected_run_identity=_identity(),
            perform_numerical_replay=1,  # type: ignore[arg-type]
        )


def test_numpy_legacy_runtime_fallback_records_missing_private_fields_as_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    legacy_core = SimpleNamespace()

    def legacy_import(name: str) -> object:
        if name == "numpy._core._multiarray_umath":
            raise ModuleNotFoundError(name)
        assert name == "numpy.core._multiarray_umath"
        return legacy_core

    monkeypatch.setattr(runner.importlib, "import_module", legacy_import)
    runtime = runner._numpy_runtime_structured()

    assert runtime["numpy_core_runtime_module"] == "numpy.core._multiarray_umath"
    assert runtime["cpu_feature_capture_available"] is False
    assert runtime["cpu_baseline"] is None
    assert runtime["cpu_dispatch_found"] is None
    assert runtime["cpu_dispatch_not_found"] is None
    assert runtime["blas_fpe_probe_available"] is False
    assert runtime["blas_supports_floating_point_exceptions"] is None


def test_numpy_incompatible_private_fpe_probe_is_nonfatal_and_explicitly_unavailable() -> None:
    legacy_core = SimpleNamespace(
        __cpu_baseline__=("SSE",),
        __cpu_dispatch__=("AVX",),
        __cpu_features__={"AVX": True},
        _blas_supports_fpe=lambda: True,
    )

    runtime = runner._numpy_core_runtime_record(legacy_core)

    assert runtime["cpu_feature_capture_available"] is True
    assert runtime["cpu_dispatch_found"] == ["AVX"]
    assert runtime["blas_fpe_probe_available"] is False
    assert runtime["blas_supports_floating_point_exceptions"] is None


@pytest.mark.parametrize("legacy_config", [{"legacy": {"found": True}}, {"bad": float("nan")}])
def test_numpy_legacy_configuration_fallback_is_finite_or_explicitly_unavailable(
    monkeypatch: pytest.MonkeyPatch,
    legacy_config: dict[str, object],
) -> None:
    def legacy_show_config(*, mode: str) -> None:
        assert mode == "dicts"
        raise TypeError("NumPy 1.26 has no dicts mode")

    monkeypatch.setattr(runner.np, "show_config", legacy_show_config)
    monkeypatch.setattr(runner.np.__config__, "CONFIG", legacy_config, raising=False)
    configuration = runner._numpy_configuration_structured()

    assert configuration["capture_method"] == "numpy.__config__.CONFIG"
    if "bad" in legacy_config:
        assert configuration == {
            "available": False,
            "capture_method": "numpy.__config__.CONFIG",
            "value": None,
        }
    else:
        assert configuration["available"] is True
        assert configuration["value"] == legacy_config


@pytest.mark.parametrize(
    ("run_label", "repeat_index", "error_type"),
    [
        ("cpu1_r1", True, TypeError),
        ("cpu1_r1", 1.0, TypeError),
        ("cpu1_r1", 2, ValueError),
        ("cpu1_r2", 1, ValueError),
        ("cpu2_r1", 2, ValueError),
        ("cpu2_r2", 1, ValueError),
        ("cpu-development", 1, ValueError),
        ("test", 1, ValueError),
    ],
)
def test_execute_rejects_nonexact_repeat_or_nonproduction_label_mapping(
    tmp_path: Path,
    run_label: str,
    repeat_index: object,
    error_type: type[Exception],
) -> None:
    with pytest.raises(error_type):
        runner.execute(
            output=tmp_path / "report.json",
            receipt=tmp_path / "receipt.json",
            source_archive_sha256="b" * 64,
            source_commit="c" * 40,
            source_tree="d" * 40,
            run_label=run_label,
            repeat_index=repeat_index,  # type: ignore[arg-type]
        )


@pytest.mark.parametrize(
    "run_label,repeat_index",
    [("cpu1_r1", 1), ("cpu1_r2", 2), ("cpu2_r1", 1), ("cpu2_r2", 2)],
)
def test_fixed_production_run_label_mapping_is_accepted(run_label: str, repeat_index: int) -> None:
    identity = runner._validated_run_identity(
        source_archive_sha256="b" * 64,
        source_commit="c" * 40,
        source_tree="d" * 40,
        run_label=run_label,
        repeat_index=repeat_index,
    )
    assert identity["repeat_index"] == repeat_index


@pytest.mark.parametrize(
    "report",
    [
        _fake_report(
            status="DEVELOPMENT_COMPLETE_WITH_RETAINED_ERRORS",
            simulation_error=True,
        ),
        _fake_report(status="DEVELOPMENT_COMPLETE", measurement_error=True),
        _fake_report(status="DEVELOPMENT_NOT_COMPLETE"),
    ],
)
def test_incomplete_report_is_retained_and_explicitly_not_successful(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    report: dict[str, Any],
) -> None:
    output, receipt_path, receipt = _execute(tmp_path, monkeypatch, report=report)

    assert output.is_file()
    assert receipt_path.is_file()
    assert receipt["result"]["report_execution_complete"] is False
    assert receipt["result"]["status"] == report["status"]
    validated = runner.validate_receipt_bytes(
        receipt_path.read_bytes(),
        output.read_bytes(),
        expected_run_identity=_identity(),
    )
    assert validated["result"]["report_execution_complete"] is False


def test_main_returns_nonzero_for_incomplete_report_after_writing_evidence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    report = _fake_report(
        status="DEVELOPMENT_COMPLETE_WITH_RETAINED_ERRORS",
        simulation_error=True,
    )
    monkeypatch.setattr(
        runner,
        "run_m_core_finite_amplitude_development_v01",
        lambda: report,
    )
    monkeypatch.setattr(
        runner,
        "validate_m_core_finite_amplitude_v01_report",
        lambda value: None,
    )
    output = tmp_path / "report.json"
    receipt = tmp_path / "receipt.json"
    return_code = runner.main(
        [
            "--output",
            str(output),
            "--receipt",
            str(receipt),
            "--source-archive-sha256",
            "b" * 64,
            "--source-commit",
            "c" * 40,
            "--source-tree",
            "d" * 40,
            "--run-label",
            "cpu1_r1",
            "--repeat-index",
            "1",
        ]
    )

    assert return_code != 0
    assert output.is_file() and receipt.is_file()
    assert "incomplete" in capsys.readouterr().err


def test_receipt_write_failure_rolls_back_report_and_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    report = _fake_report()
    monkeypatch.setattr(
        runner,
        "run_m_core_finite_amplitude_development_v01",
        lambda: report,
    )
    monkeypatch.setattr(
        runner,
        "validate_m_core_finite_amplitude_v01_report",
        lambda value: None,
    )
    original_write = runner._write_and_sync
    write_count = 0

    def fail_second_write(handle: Any, payload: bytes) -> None:
        nonlocal write_count
        write_count += 1
        if write_count == 2:
            raise OSError("fixture receipt write failure")
        original_write(handle, payload)

    monkeypatch.setattr(runner, "_write_and_sync", fail_second_write)
    output = tmp_path / "report.json"
    receipt = tmp_path / "receipt.json"
    with pytest.raises(OSError, match="receipt write failure"):
        runner.execute(
            output=output,
            receipt=receipt,
            source_archive_sha256="b" * 64,
            source_commit="c" * 40,
            source_tree="d" * 40,
            run_label="cpu1_r1",
            repeat_index=1,
        )

    assert not output.exists()
    assert not receipt.exists()


def test_receipt_reservation_race_preserves_competing_file_and_removes_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_path.mkdir()
    output = tmp_path / "report.json"
    receipt = tmp_path / "receipt.json"

    def race_during_model() -> dict[str, Any]:
        receipt.write_bytes(b"competing-receipt")
        return _fake_report()

    monkeypatch.setattr(runner, "run_m_core_finite_amplitude_development_v01", race_during_model)
    monkeypatch.setattr(
        runner,
        "validate_m_core_finite_amplitude_v01_report",
        lambda value: None,
    )

    with pytest.raises(FileExistsError):
        runner.execute(
            output=output,
            receipt=receipt,
            source_archive_sha256="b" * 64,
            source_commit="c" * 40,
            source_tree="d" * 40,
            run_label="cpu1_r1",
            repeat_index=1,
        )

    assert not output.exists()
    assert receipt.read_bytes() == b"competing-receipt"


def test_runtime_capture_is_cached_before_model_and_validation_timing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    events: list[str] = []
    runtime = runner._runtime_record()

    def capture_runtime() -> dict[str, Any]:
        events.append("runtime")
        return runtime

    def run_model() -> dict[str, Any]:
        events.append("model")
        return _fake_report()

    def validate_report(value: object) -> None:
        events.append("validation")

    monkeypatch.setattr(runner, "_runtime_record", capture_runtime)
    monkeypatch.setattr(runner, "run_m_core_finite_amplitude_development_v01", run_model)
    monkeypatch.setattr(runner, "validate_m_core_finite_amplitude_v01_report", validate_report)
    runner.execute(
        output=tmp_path / "report.json",
        receipt=tmp_path / "receipt.json",
        source_archive_sha256="b" * 64,
        source_commit="c" * 40,
        source_tree="d" * 40,
        run_label="cpu1_r1",
        repeat_index=1,
    )

    assert events == ["runtime", "model", "validation"]


def test_runtime_capture_failure_blocks_before_simulation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    model_called = False

    def fail_runtime() -> dict[str, Any]:
        raise RuntimeError("fixture runtime capture failed")

    def run_model() -> dict[str, Any]:
        nonlocal model_called
        model_called = True
        return _fake_report()

    monkeypatch.setattr(runner, "_runtime_record", fail_runtime)
    monkeypatch.setattr(runner, "run_m_core_finite_amplitude_development_v01", run_model)
    with pytest.raises(RuntimeError, match="runtime capture failed"):
        runner.execute(
            output=tmp_path / "report.json",
            receipt=tmp_path / "receipt.json",
            source_archive_sha256="b" * 64,
            source_commit="c" * 40,
            source_tree="d" * 40,
            run_label="cpu1_r1",
            repeat_index=1,
        )

    assert model_called is False
    assert not tmp_path.exists()


def test_runner_refuses_overwrite_and_invalid_source_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(runner, "run_m_core_finite_amplitude_development_v01", _fake_report)
    monkeypatch.setattr(
        runner,
        "validate_m_core_finite_amplitude_v01_report",
        lambda value: None,
    )
    output = tmp_path / "report.json"
    receipt = tmp_path / "receipt.json"
    tmp_path.mkdir()
    output.write_text("existing", encoding="utf-8")

    with pytest.raises(FileExistsError):
        runner.execute(
            output=output,
            receipt=receipt,
            source_archive_sha256="b" * 64,
            source_commit="c" * 40,
            source_tree="d" * 40,
            run_label="cpu1_r1",
            repeat_index=1,
        )
    with pytest.raises(ValueError, match="source_archive_sha256"):
        runner.execute(
            output=tmp_path / "new-report.json",
            receipt=receipt,
            source_archive_sha256="NOT-A-DIGEST",
            source_commit="c" * 40,
            source_tree="d" * 40,
            run_label="cpu1_r1",
            repeat_index=1,
        )


@pytest.mark.parametrize(
    "kind",
    [
        "receipt_no_lf",
        "receipt_extra_lf",
        "receipt_duplicate_key",
        "receipt_nan",
        "report_no_lf",
        "report_non_utf8",
    ],
)
def test_receipt_validator_rejects_noncanonical_or_non_strict_bytes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    kind: str,
) -> None:
    output, receipt_path, _ = _execute(tmp_path, monkeypatch)
    report_bytes = output.read_bytes()
    receipt_bytes = receipt_path.read_bytes()
    if kind == "receipt_no_lf":
        receipt_bytes = receipt_bytes[:-1]
    elif kind == "receipt_extra_lf":
        receipt_bytes += b"\n"
    elif kind == "receipt_duplicate_key":
        receipt_bytes = b'{"schema_version":"0.2.0","schema_version":"0.2.0"}\n'
    elif kind == "receipt_nan":
        receipt_bytes = b'{"value":NaN}\n'
    elif kind == "report_no_lf":
        report_bytes = report_bytes[:-1]
    else:
        report_bytes = b"\xff\n"

    with pytest.raises((TypeError, ValueError)):
        runner.validate_receipt_bytes(
            receipt_bytes,
            report_bytes,
            expected_run_identity=_identity(),
        )


@pytest.mark.parametrize(
    "mutation",
    [
        "completion_flag",
        "report_file_digest",
        "report_internal_digest",
        "status",
        "simulation_error_count",
        "simulation_error_count_bool",
        "repeat_index_bool",
        "source_archive_digest",
        "configuration_digest",
        "cascade_source_path",
        "m_core_source_digest",
        "numpy_runtime_schema",
        "root_schema",
    ],
)
def test_edit_and_reself_hash_receipt_mutations_remain_invalid(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mutation: str,
) -> None:
    output, receipt_path, _ = _execute(tmp_path, monkeypatch)
    report_bytes = output.read_bytes()
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    if mutation == "completion_flag":
        receipt["result"]["report_execution_complete"] = False
    elif mutation == "report_file_digest":
        receipt["result"]["report_file_sha256"] = "0" * 64
    elif mutation == "report_internal_digest":
        receipt["result"]["report_content_sha256"] = "0" * 64
    elif mutation == "status":
        receipt["result"]["status"] = "DEVELOPMENT_COMPLETE_WITH_RETAINED_ERRORS"
    elif mutation == "simulation_error_count":
        receipt["result"]["simulation_error_count"] = 1
    elif mutation == "simulation_error_count_bool":
        receipt["result"]["simulation_error_count"] = False
    elif mutation == "repeat_index_bool":
        receipt["run_identity"]["repeat_index"] = True
    elif mutation == "source_archive_digest":
        receipt["run_identity"]["source_archive_sha256"] = "0" * 64
    elif mutation == "configuration_digest":
        receipt["run_identity"]["configuration_sha256"] = "0" * 64
    elif mutation == "cascade_source_path":
        receipt["runtime"]["imported_modules"]["cascade_pinn"]["resolved_path"] += ".moved"
    elif mutation == "m_core_source_digest":
        receipt["runtime"]["imported_modules"]["m_core"]["regular_file_sha256"] = "0" * 64
    elif mutation == "numpy_runtime_schema":
        del receipt["runtime"]["numpy"]["runtime"]["cpu_baseline"]
    else:
        receipt["unregistered"] = None
    mutated_bytes = _reself_hash(receipt)

    with pytest.raises((TypeError, ValueError)):
        runner.validate_receipt_bytes(
            mutated_bytes,
            report_bytes,
            expected_run_identity=_identity(),
        )


def test_receipt_validator_requires_external_expected_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output, receipt_path, _ = _execute(tmp_path, monkeypatch)
    expected = _identity()
    expected["source_tree"] = "e" * 40

    with pytest.raises(ValueError, match="external expectation"):
        runner.validate_receipt_bytes(
            receipt_path.read_bytes(),
            output.read_bytes(),
            expected_run_identity=expected,
        )

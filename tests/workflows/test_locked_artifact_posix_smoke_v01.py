from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/remote/smoke_locked_artifact_posix_v01.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("locked_artifact_posix_smoke_v01", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_source_is_python36_standard_library_and_pins_production_bytes() -> None:
    source = SCRIPT.read_text(encoding="utf-8")
    ast.parse(source, filename=str(SCRIPT), feature_version=(3, 6))
    assert "subprocess" not in source
    assert "urllib" not in source
    assert "socket" not in source
    assert "tarfile" not in source
    assert "zipfile" not in source

    module = _load_module()
    for filename, expected in module.PINNED_SOURCES.items():
        raw = (ROOT / "scripts/remote" / filename).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == expected


def test_canonical_json_is_deterministic_and_nonfinite_values_fail() -> None:
    module = _load_module()
    assert module._canonical_json_bytes({"b": False, "a": 1}) == b'{"a":1,"b":false}\n'
    with pytest.raises(ValueError):
        module._canonical_json_bytes({"bad": float("nan")})


def test_pinned_module_replacement_mutates_function_global_namespace() -> None:
    module = _load_module()
    stager = module._load_pinned_module(
        "stage_locked_artifact_bundle_v01.py", "posix_smoke_stager_injection_test"
    )

    def sentinel(*_arguments, **_keywords):
        raise AssertionError("identity-only sentinel must not be called")

    original = stager._open_https
    try:
        stager._open_https = sentinel
        assert stager.stage_bundle.__globals__["_open_https"] is sentinel
    finally:
        stager._open_https = original
    assert stager.stage_bundle.__globals__["_open_https"] is original


def test_os_proxy_is_module_local_and_rejection_helper_binds_reason() -> None:
    module = _load_module()
    original_read = os.read

    def sentinel(*_arguments, **_keywords):
        return b""

    proxy = module._isolated_os_proxy(os, sentinel)
    assert proxy.read is sentinel
    assert os.read is original_read

    class ExpectedError(ValueError):
        pass

    fake_verifier = module.types.SimpleNamespace(
        staging=module.types.SimpleNamespace(BundleError=ExpectedError)
    )

    def expected_failure():
        raise ExpectedError("locked expected reason")

    assert module._expect_bundle_rejected(
        fake_verifier, expected_failure, "fixture", "expected reason"
    )
    with pytest.raises(module.PosixSmokeError, match="unexpected verification reason"):
        module._expect_bundle_rejected(
            fake_verifier, expected_failure, "fixture", "different reason"
        )


def test_cli_sanitizes_adjacent_helper_import_failure(
    tmp_path: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    module = _load_module()

    def fail_import(_work_root):
        raise ImportError("sensitive adjacent helper detail")

    monkeypatch.setattr(module, "run_smoke", fail_import)
    assert module.main(["--work-root", str(tmp_path / "unused")]) == 2
    captured = capfd.readouterr()
    assert captured.out == ""
    failure = json.loads(captured.err)
    assert failure["error_type"] == "ImportError"
    assert "sensitive" not in captured.err
    assert failure["formal_runtime_admission"] is False
    assert failure["research_execution_authorized"] is False


def test_non_linux_cli_fails_closed_without_creating_evidence(
    tmp_path: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    if os.name == "posix":
        pytest.skip("non-Linux fail-closed path is exercised on Windows")
    module = _load_module()
    target = tmp_path / "must-not-exist"
    assert module.main(["--work-root", str(target)]) == 2
    captured = capfd.readouterr()
    assert captured.out == ""
    failure = json.loads(captured.err)
    assert failure["status"] == "FAIL"
    assert failure["formal_runtime_admission"] is False
    assert failure["research_execution_authorized"] is False
    assert not target.exists()


@pytest.mark.skipif(os.name != "posix", reason="Linux-only POSIX filesystem smoke")
def test_full_synthetic_posix_smoke_retains_false_admission(tmp_path: Path) -> None:
    module = _load_module()
    target = tmp_path / "posix-smoke"
    receipt = module.run_smoke(str(target))

    assert receipt["formal_runtime_admission"] is False
    assert receipt["research_execution_authorized"] is False
    assert receipt["configuration_independence_proven"] is False
    assert receipt["phase_a0_archive_inspection_performed"] is False
    assert all(receipt["filesystem_checks"].values())
    assert receipt["synthetic_bundle"]["bundle_tree_complete"] is True
    assert receipt["synthetic_bundle"]["deterministic_receipt_bytes_matched"] is True
    assert receipt["synthetic_bundle"]["adjacent_stager_source_sha256_matched"] is True
    assert receipt["synthetic_bundle"]["adjacent_stager_sha256_matched_before_execution"] is True
    assert receipt["synthetic_bundle"]["artifact_mode_rejected"] is True
    assert receipt["synthetic_bundle"]["manifest_control_mode_rejected"] is True
    assert receipt["synthetic_bundle"]["receipt_control_mode_rejected"] is True
    assert receipt["synthetic_bundle"]["directory_mode_rejected"] is True
    assert receipt["synthetic_bundle"]["symlinked_bundle_rejected"] is True
    assert receipt["synthetic_bundle"]["bundle_directory_mode_octal"] == "0700"
    assert (target.stat().st_mode & 0o777) == 0o700
    output = target / module.RECEIPT_FILENAME
    assert (output.stat().st_mode & 0o777) == 0o600
    assert json.loads(output.read_bytes()) == receipt
    with pytest.raises(module.PosixSmokeError, match="already exists"):
        module.run_smoke(str(target))

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
STAGER = ROOT / "scripts" / "remote" / "stage_locked_artifact_bundle_v01.py"
VERIFIER = ROOT / "scripts" / "remote" / "verify_locked_artifact_bundle_v01.py"


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, allow_nan=False, ensure_ascii=True, separators=(",", ":"), sort_keys=True)
        + "\n"
    ).encode("ascii")


def _manifest(payload: bytes) -> dict[str, Any]:
    digest = hashlib.sha256(payload).hexdigest()
    stager = _load(STAGER, "stager_manifest_helper")
    return {
        "artifacts": [
            {
                "artifact_id": "artifact_001",
                "filename": "artifact-1.0-py3-none-any.whl",
                "sha256": digest,
                "size_bytes": len(payload),
                "source_kind": "PYPI_WHEEL",
                "url": f"https://files.pythonhosted.org/artifact.whl#sha256={digest}",
            }
        ],
        "bundle_id": "verification_test_bundle",
        "execution_policy": {
            "artifact_execution_allowed": False,
            "artifact_unpacking_allowed": False,
            "pinn_training_allowed": False,
            "sumo_traffic_process_allowed": False,
            "traci_connection_allowed": False,
        },
        "network_policy": {
            "allowed_https_hosts": list(stager.ALLOWED_HTTPS_HOSTS),
            "redirect_policy": "FINAL_HOST_MUST_REMAIN_ALLOWLISTED",
            "url_credentials_forbidden": True,
        },
        "schema_version": stager.SCHEMA_VERSION,
    }


class _Response:
    def __init__(self, payload: bytes):
        self._stream = io.BytesIO(payload)
        self.headers = {"Content-Length": str(len(payload))}

    def read(self, size: int = -1) -> bytes:
        return self._stream.read(size)

    def geturl(self) -> str:
        return "https://files.pythonhosted.org/artifact.whl"

    def close(self) -> None:
        self._stream.close()


def _stage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    stager = _load(STAGER, "stager_for_verifier")
    payload = b"independently-replayed-bytes"
    manifest_raw = _canonical(_manifest(payload))
    manifest_sha256 = hashlib.sha256(manifest_raw).hexdigest()
    monkeypatch.setattr(stager, "_open_https", lambda _url, _timeout: _Response(payload))
    bundle = tmp_path / "bundle"
    stager.stage_bundle(manifest_raw, manifest_sha256, str(bundle))
    return payload, manifest_raw, manifest_sha256, bundle


def test_verifier_replays_complete_bundle_without_overclaiming(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _payload, raw, digest, bundle = _stage(tmp_path, monkeypatch)
    verifier = _load(VERIFIER, "verifier_success")
    report = verifier.verify_bundle(raw, digest, str(bundle))
    assert report["artifact_bytes_verified"] is True
    assert report["bundle_tree_complete"] is True
    assert report["artifact_execution_absence_proven"] is False
    assert report["publisher_authentication_proven"] is False
    assert report["formal_runtime_admission"] is False
    assert report["deterministic_receipt_bytes_matched"] is True
    assert report["receipt_origin_authenticated"] is False
    assert report["stager_code_identity_proven"] is False
    assert (
        report["staging_helper_sha256_expected"] == hashlib.sha256(STAGER.read_bytes()).hexdigest()
    )
    assert report["staging_helper_sha256_matched_before_execution"] is True
    assert report["staging_helper_sha256_observed"] == report["staging_helper_sha256_expected"]
    assert Path(verifier.STAGING_HELPER_PATH).resolve() == STAGER.resolve()


def test_verifier_rejects_modified_adjacent_stager_before_execution(
    tmp_path: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    isolated = tmp_path / "isolated-verifier"
    isolated.mkdir()
    verifier_path = isolated / VERIFIER.name
    stager_path = isolated / STAGER.name
    sentinel = isolated / "must-not-be-created.txt"
    verifier_path.write_bytes(VERIFIER.read_bytes())
    stager_path.write_bytes(f"open({os.fspath(sentinel)!r}, 'w').write('executed')\n".encode())

    verifier = _load(verifier_path, "verifier_modified_adjacent_stager")
    assert not sentinel.exists()
    assert verifier.staging is None
    with pytest.raises(
        verifier.VerificationBootstrapError,
        match="could not be authenticated",
    ):
        verifier.verify_bundle(b"{}\n", "0" * 64, os.fspath(isolated / "unused"))
    assert (
        verifier.main(
            [
                "--manifest",
                os.fspath(isolated / "unused-manifest.json"),
                "--expected-manifest-sha256",
                "0" * 64,
                "--bundle-dir",
                os.fspath(isolated / "unused-bundle"),
            ]
        )
        == 2
    )
    captured = capfd.readouterr()
    assert captured.out == ""
    assert "could not be authenticated" in captured.err
    assert "Traceback" not in captured.err
    assert os.fspath(isolated) not in captured.err
    assert not sentinel.exists()


def test_verifier_rejects_artifact_tamper_and_manifest_substitution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _payload, raw, digest, bundle = _stage(tmp_path, monkeypatch)
    verifier = _load(VERIFIER, "verifier_tamper")
    artifact = bundle / "artifact-1.0-py3-none-any.whl"
    if os.name != "nt":
        artifact.chmod(0o600)
    artifact.write_bytes(b"tampered-artifact-bytes----")
    if os.name != "nt":
        artifact.chmod(0o400)
    with pytest.raises(verifier.staging.BundleError):
        verifier.verify_bundle(raw, digest, str(bundle))
    with pytest.raises(verifier.staging.BundleError, match="externally expected hash"):
        verifier.verify_bundle(raw, "0" * 64, str(bundle))


def test_verifier_rejects_extra_file_and_forged_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _payload, raw, digest, bundle = _stage(tmp_path, monkeypatch)
    verifier = _load(VERIFIER, "verifier_extra")
    extra = bundle / "undeclared.txt"
    extra.write_bytes(b"undeclared")
    with pytest.raises(verifier.staging.BundleError, match="undeclared entries"):
        verifier.verify_bundle(raw, digest, str(bundle))
    extra.unlink()
    receipt = bundle / "bundle_receipt.canonical.json"
    value = json.loads(receipt.read_bytes())
    value["execution_claims"]["pinn_training_performed"] = True
    receipt.write_bytes(_canonical(value))
    with pytest.raises(
        verifier.staging.BundleError,
        match="size differs from the lock|independently derived receipt",
    ):
        verifier.verify_bundle(raw, digest, str(bundle))


def test_verifier_rejects_external_hardlink_alias(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _payload, raw, digest, bundle = _stage(tmp_path, monkeypatch)
    verifier = _load(VERIFIER, "verifier_hardlink")
    artifact = bundle / "artifact-1.0-py3-none-any.whl"
    os.link(artifact, tmp_path / "outside-alias.whl")
    with pytest.raises(verifier.staging.BundleError, match="hard-link alias"):
        verifier.verify_bundle(raw, digest, str(bundle))


def test_verifier_rejects_writable_artifact_on_linux(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _payload, raw, digest, bundle = _stage(tmp_path, monkeypatch)
    verifier = _load(VERIFIER, "verifier_mode")
    artifact = bundle / "artifact-1.0-py3-none-any.whl"
    if os.name == "nt":
        pytest.skip("POSIX mode replay is Linux-specific")
    artifact.chmod(0o600)
    with pytest.raises(verifier.staging.BundleError, match="mode is not read-only"):
        verifier.verify_bundle(raw, digest, str(bundle))


def test_verifier_rejects_writable_control_file_and_nonprivate_directory_on_linux(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _payload, raw, digest, bundle = _stage(tmp_path, monkeypatch)
    verifier = _load(VERIFIER, "verifier_control_modes")
    if os.name == "nt":
        pytest.skip("POSIX mode replay is Linux-specific")

    manifest = bundle / "bundle_manifest.canonical.json"
    manifest.chmod(0o644)
    with pytest.raises(verifier.staging.BundleError, match="mode differs from the locked mode"):
        verifier.verify_bundle(raw, digest, str(bundle))
    manifest.chmod(0o600)

    bundle.chmod(0o755)
    with pytest.raises(verifier.staging.BundleError, match="directory mode is not private"):
        verifier.verify_bundle(raw, digest, str(bundle))

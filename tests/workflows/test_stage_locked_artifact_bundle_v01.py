from __future__ import annotations

import copy
import hashlib
import importlib.util
import io
import json
import os
import types
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "remote" / "stage_locked_artifact_bundle_v01.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("stage_locked_artifact_bundle_v01", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, allow_nan=False, ensure_ascii=True, separators=(",", ":"), sort_keys=True)
        + "\n"
    ).encode("ascii")


def _manifest(payload: bytes = b"locked-bytes") -> dict[str, Any]:
    digest = hashlib.sha256(payload).hexdigest()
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
        "bundle_id": "test_bundle",
        "execution_policy": {
            "artifact_execution_allowed": False,
            "artifact_unpacking_allowed": False,
            "pinn_training_allowed": False,
            "sumo_traffic_process_allowed": False,
            "traci_connection_allowed": False,
        },
        "network_policy": {
            "allowed_https_hosts": [
                "download-r2.pytorch.org",
                "download.pytorch.org",
                "files.pythonhosted.org",
                "github.com",
                "objects.githubusercontent.com",
                "raw.githubusercontent.com",
                "release-assets.githubusercontent.com",
            ],
            "redirect_policy": "FINAL_HOST_MUST_REMAIN_ALLOWLISTED",
            "url_credentials_forbidden": True,
        },
        "schema_version": "LOCKED_ARTIFACT_BUNDLE-v0.1",
    }


class _Headers(dict[str, str]):
    pass


class _Response:
    def __init__(self, payload: bytes, *, final_url: str, content_length: int | None = None):
        self._stream = io.BytesIO(payload)
        self._url = final_url
        self.headers = _Headers()
        if content_length is not None:
            self.headers["Content-Length"] = str(content_length)

    def read(self, size: int = -1) -> bytes:
        return self._stream.read(size)

    def geturl(self) -> str:
        return self._url

    def close(self) -> None:
        self._stream.close()


def test_manifest_validation_and_exact_policy() -> None:
    module = _load_module()
    manifest = _manifest()
    assert module.validate_manifest(_canonical(manifest)) == manifest

    changed = copy.deepcopy(manifest)
    changed["execution_policy"]["pinn_training_allowed"] = True
    with pytest.raises(module.BundleError, match="prohibit unpacking and execution"):
        module.validate_manifest(_canonical(changed))


@pytest.mark.parametrize(
    "url",
    [
        "http://files.pythonhosted.org/artifact.whl",
        "https://evil.example/artifact.whl",
        "https://user:dummy_password@files.pythonhosted.org/artifact.whl",
        "https://files.pythonhosted.org/artifact.whl?token=secret",
        "https://files.pythonhosted.org/artifact.whl#sha256=" + "1" * 64,
    ],
)
def test_manifest_rejects_unsafe_or_nonbinding_urls(url: str) -> None:
    module = _load_module()
    manifest = _manifest()
    manifest["artifacts"][0]["url"] = url
    with pytest.raises(module.BundleError):
        module.validate_manifest(_canonical(manifest))


def test_manifest_rejects_duplicate_keys_floats_order_and_filename_aliases() -> None:
    module = _load_module()
    duplicate = b'{"schema_version":"a","schema_version":"b"}\n'
    with pytest.raises(module.BundleError, match="duplicate JSON"):
        module.validate_manifest(duplicate)

    manifest = _manifest()
    manifest["artifacts"][0]["size_bytes"] = 1.0
    with pytest.raises(module.BundleError, match="floats are forbidden"):
        module.validate_manifest(_canonical(manifest))

    manifest = _manifest()
    second = copy.deepcopy(manifest["artifacts"][0])
    second["artifact_id"] = "artifact_000"
    second["filename"] = "other.whl"
    manifest["artifacts"].append(second)
    with pytest.raises(module.BundleError, match="sorted and unique"):
        module.validate_manifest(_canonical(manifest))

    manifest = _manifest()
    manifest["artifacts"][0]["filename"] = "../artifact.whl"
    with pytest.raises(module.BundleError, match="filename is unsafe"):
        module.validate_manifest(_canonical(manifest))


def test_manifest_rejects_resource_bounds_control_collisions_and_name_max() -> None:
    module = _load_module()

    manifest = _manifest()
    manifest["artifacts"][0]["filename"] = "bundle_receipt.canonical.json"
    with pytest.raises(module.BundleError, match="collides"):
        module.validate_manifest(_canonical(manifest))

    manifest = _manifest()
    manifest["artifacts"][0]["filename"] = "a" * 247
    with pytest.raises(module.BundleError, match="filename is unsafe"):
        module.validate_manifest(_canonical(manifest))

    manifest = _manifest()
    template = manifest["artifacts"][0]
    manifest["artifacts"] = []
    for index in range(module.MAX_ARTIFACT_COUNT + 1):
        record = copy.deepcopy(template)
        record["artifact_id"] = f"artifact_{index:04d}"
        record["filename"] = f"artifact-{index:04d}.whl"
        manifest["artifacts"].append(record)
    with pytest.raises(module.BundleError, match="artifact count exceeds"):
        module.validate_manifest(_canonical(manifest))

    manifest = _manifest()
    manifest["artifacts"][0]["size_bytes"] = module.MAX_TOTAL_ARTIFACT_BYTES + 1
    with pytest.raises(module.BundleError, match="total artifact byte count"):
        module.validate_manifest(_canonical(manifest))


def test_stage_bundle_streams_hashes_and_never_executes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    module = _load_module()
    payload = b"locked-bytes"
    raw = _canonical(_manifest(payload))
    digest = hashlib.sha256(raw).hexdigest()

    monkeypatch.setattr(
        module,
        "_open_https",
        lambda _url, _timeout: _Response(
            payload,
            final_url="https://files.pythonhosted.org/artifact.whl",
            content_length=len(payload),
        ),
    )
    output = tmp_path / "new-bundle"
    receipt = module.stage_bundle(raw, digest, str(output))

    assert (output / "artifact-1.0-py3-none-any.whl").read_bytes() == payload
    assert not (output / ".artifact-1.0-py3-none-any.whl.partial").exists()
    assert (output / "bundle_manifest.canonical.json").read_bytes() == raw
    assert receipt["execution_claims"] == {
        "artifact_execution_performed": False,
        "artifact_unpacking_performed": False,
        "pinn_training_performed": False,
        "sumo_traffic_process_started": False,
        "traci_connection_opened": False,
    }
    assert json.loads((output / "bundle_receipt.canonical.json").read_bytes()) == receipt
    if os.name != "nt":
        assert (output.stat().st_mode & 0o777) == 0o700
        assert ((output / "bundle_manifest.canonical.json").stat().st_mode & 0o777) == 0o600
        assert ((output / "bundle_receipt.canonical.json").stat().st_mode & 0o777) == 0o600
        assert ((output / "artifact-1.0-py3-none-any.whl").stat().st_mode & 0o777) == 0o400


def test_stage_bundle_rejects_manifest_substitution_existing_output_and_bad_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    module = _load_module()
    payload = b"locked-bytes"
    raw = _canonical(_manifest(payload))
    digest = hashlib.sha256(raw).hexdigest()

    with pytest.raises(module.BundleError, match="externally expected hash"):
        module.stage_bundle(raw, "0" * 64, str(tmp_path / "substitution"))

    existing = tmp_path / "existing"
    existing.mkdir()
    with pytest.raises(module.BundleError, match="already exists"):
        module.stage_bundle(raw, digest, str(existing))

    monkeypatch.setattr(
        module,
        "_open_https",
        lambda _url, _timeout: _Response(
            b"wrong-bytes!",
            final_url="https://files.pythonhosted.org/artifact.whl",
            content_length=len(payload),
        ),
    )
    bad_output = tmp_path / "bad-bundle"
    with pytest.raises(module.BundleError, match="SHA-256 differs"):
        module.stage_bundle(raw, digest, str(bad_output))
    assert not (bad_output / "artifact-1.0-py3-none-any.whl").exists()
    assert (bad_output / ".artifact-1.0-py3-none-any.whl.partial").exists()


def test_redirect_final_host_and_content_length_are_replayed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    module = _load_module()
    payload = b"locked-bytes"
    raw = _canonical(_manifest(payload))
    digest = hashlib.sha256(raw).hexdigest()

    monkeypatch.setattr(
        module,
        "_open_https",
        lambda _url, _timeout: _Response(
            payload,
            final_url="https://evil.example/artifact.whl",
            content_length=len(payload),
        ),
    )
    with pytest.raises(module.BundleError, match="left the HTTPS allowlist"):
        module.stage_bundle(raw, digest, str(tmp_path / "bad-redirect"))

    monkeypatch.setattr(
        module,
        "_open_https",
        lambda _url, _timeout: _Response(
            payload,
            final_url="https://files.pythonhosted.org/artifact.whl",
            content_length=len(payload) + 1,
        ),
    )
    with pytest.raises(module.BundleError, match="Content-Length differs"):
        module.stage_bundle(raw, digest, str(tmp_path / "bad-length"))


def test_allowlisted_release_redirect_may_use_ephemeral_query_without_recording_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    module = _load_module()
    payload = b"locked-bytes"
    raw = _canonical(_manifest(payload))
    digest = hashlib.sha256(raw).hexdigest()
    monkeypatch.setattr(
        module,
        "_open_https",
        lambda _url, _timeout: _Response(
            payload,
            final_url="https://release-assets.githubusercontent.com/object?ephemeral=token",
            content_length=len(payload),
        ),
    )
    receipt = module.stage_bundle(raw, digest, str(tmp_path / "release-redirect"))
    serialized = _canonical(receipt)
    assert b"ephemeral" not in serialized
    assert b"token" not in serialized


def test_atomic_publication_never_replaces_a_racing_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    module = _load_module()
    payload = b"locked-bytes"
    raw = _canonical(_manifest(payload))
    digest = hashlib.sha256(raw).hexdigest()
    monkeypatch.setattr(
        module,
        "_open_https",
        lambda _url, _timeout: _Response(
            payload,
            final_url="https://files.pythonhosted.org/artifact.whl",
            content_length=len(payload),
        ),
    )
    real_link = module.os.link

    def race_link(source: str, target: str) -> None:
        Path(target).write_bytes(b"racing-target")
        real_link(source, target)

    monkeypatch.setattr(module.os, "link", race_link)
    output = tmp_path / "race"
    with pytest.raises(module.BundleError, match="appeared during publication"):
        module.stage_bundle(raw, digest, str(output))
    assert (output / "artifact-1.0-py3-none-any.whl").read_bytes() == b"racing-target"
    assert not (output / "bundle_receipt.canonical.json").exists()


def test_stage_bundle_rejects_oversized_manifest_and_symlinked_parent(
    tmp_path: Path,
) -> None:
    module = _load_module()
    with pytest.raises(module.BundleError, match="fixed bound"):
        module.validate_manifest(b"x" * (module.MAX_MANIFEST_BYTES + 1))

    real_parent = tmp_path / "real-parent"
    real_parent.mkdir()
    linked_parent = tmp_path / "linked-parent"
    try:
        linked_parent.symlink_to(real_parent, target_is_directory=True)
    except OSError:
        pytest.skip("directory symlink creation is unavailable")
    raw = _canonical(_manifest())
    with pytest.raises(module.BundleError, match="symbolic-link component"):
        module.stage_bundle(raw, hashlib.sha256(raw).hexdigest(), str(linked_parent / "bundle"))


def test_bounded_manifest_reader_and_free_space_reserve(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    module = _load_module()
    oversized = tmp_path / "oversized.json"
    oversized.write_bytes(b"x" * (module.MAX_MANIFEST_BYTES + 1))
    with pytest.raises(module.BundleError, match="bounded regular file"):
        module._read_bounded_regular_file(str(oversized), module.MAX_MANIFEST_BYTES)

    raw = _canonical(_manifest())
    monkeypatch.setattr(module.shutil, "disk_usage", lambda _path: types.SimpleNamespace(free=0))
    with pytest.raises(module.BundleError, match="free space plus reserve"):
        module.stage_bundle(raw, hashlib.sha256(raw).hexdigest(), str(tmp_path / "no-space"))
    assert not (tmp_path / "no-space").exists()


def test_redirect_handler_rejects_each_forbidden_hop_and_disables_environment_proxy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = _load_module()
    handler = module._AllowlistedRedirectHandler()
    request = module.urllib.request.Request("https://github.com/source")
    with pytest.raises(module.BundleError, match="left the HTTPS allowlist"):
        handler.redirect_request(
            request,
            None,
            302,
            "Found",
            {},
            "https://evil.example/intermediate",
        )

    captured: list[object] = []

    class _Opener:
        def open(self, _request: object, timeout: int) -> tuple[str, int]:
            return ("opened", timeout)

    def fake_build_opener(*handlers: object) -> _Opener:
        captured.extend(handlers)
        return _Opener()

    monkeypatch.setattr(module.urllib.request, "build_opener", fake_build_opener)
    assert module._open_https("https://files.pythonhosted.org/a.whl", 17) == ("opened", 17)
    proxy_handlers = [
        item for item in captured if isinstance(item, module.urllib.request.ProxyHandler)
    ]
    assert len(proxy_handlers) == 1
    assert proxy_handlers[0].proxies == {}


def test_posix_partial_replacement_cannot_publish_a_false_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if os.name == "nt":
        pytest.skip("POSIX permits unlinking a held-open partial for this adversarial test")
    module = _load_module()
    payload = b"locked-bytes"
    raw = _canonical(_manifest(payload))
    digest = hashlib.sha256(raw).hexdigest()
    monkeypatch.setattr(
        module,
        "_open_https",
        lambda _url, _timeout: _Response(
            payload,
            final_url="https://files.pythonhosted.org/artifact.whl",
            content_length=len(payload),
        ),
    )
    real_link = module.os.link

    def replace_partial_then_link(source: str, target: str) -> None:
        os.unlink(source)
        Path(source).write_bytes(b"wrong--bytes")
        Path(source).chmod(0o400)
        real_link(source, target)

    monkeypatch.setattr(module.os, "link", replace_partial_then_link)
    output = tmp_path / "partial-replacement"
    with pytest.raises(module.BundleError, match="identity differs"):
        module.stage_bundle(raw, digest, str(output))
    assert not (output / "bundle_receipt.canonical.json").exists()


def test_final_tree_replay_detects_post_publication_tamper(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    module = _load_module()
    payload = b"locked-bytes"
    raw = _canonical(_manifest(payload))
    digest = hashlib.sha256(raw).hexdigest()
    monkeypatch.setattr(
        module,
        "_open_https",
        lambda _url, _timeout: _Response(
            payload,
            final_url="https://files.pythonhosted.org/artifact.whl",
            content_length=len(payload),
        ),
    )
    original_download = module._download_one

    def download_then_tamper(
        output_dir: str, record: dict[str, Any], timeout_seconds: int, deadline: float
    ) -> dict[str, Any]:
        receipt = original_download(output_dir, record, timeout_seconds, deadline)
        retained = Path(output_dir) / record["filename"]
        if os.name != "nt":
            retained.chmod(0o600)
        retained.write_bytes(b"wrong--bytes")
        if os.name != "nt":
            retained.chmod(0o400)
        return receipt

    monkeypatch.setattr(module, "_download_one", download_then_tamper)
    output = tmp_path / "final-replay-tamper"
    with pytest.raises(module.BundleError, match="bytes differ from the lock"):
        module.stage_bundle(raw, digest, str(output))
    assert not (output / "bundle_receipt.canonical.json").exists()

from __future__ import annotations

import ast
import hashlib
import json
import os
import stat
import subprocess
import sys
import threading
from collections.abc import Callable
from pathlib import Path

import pytest

from scripts import probe_rfc3161_nonproject_capability_v01 as probe

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = (REPOSITORY_ROOT / "scripts" / "probe_rfc3161_nonproject_capability_v01.py").resolve()
REQUIRES_POSIX = pytest.mark.skipif(
    os.name != "posix",
    reason="formal bundle operations require POSIX directory-descriptor semantics",
)


def _random_values() -> tuple[bytes, bytes]:
    return bytes(range(32)), bytes(range(1, 17))


def _prepare(
    monkeypatch: pytest.MonkeyPatch,
    bundle: Path,
) -> tuple[bytes, bytes]:
    challenge, nonce = _random_values()
    values = iter((challenge, nonce))
    monkeypatch.setattr(probe.secrets, "token_bytes", lambda count: next(values))
    monkeypatch.setattr(probe, "_utc_now", lambda: "2026-09-08T00:00:00.000000Z")
    manifest = probe.prepare_nonproject_probe(bundle)
    assert manifest["outcome"] == probe.PREPARED_STATE
    assert manifest["claimed_probe_scope"] == probe.NONPROJECT_SCOPE
    assert manifest["claimed_random_generation_api_called"] == probe.RANDOM_GENERATION_API
    assert manifest["fresh_random_generation_established"] is False
    assert manifest["nonproject_origin_established"] is False
    return challenge, nonce


def _rewrite_manifest(bundle: Path, **updates: object) -> None:
    path = bundle / probe.PREPARE_MANIFEST_FILE
    manifest = json.loads(path.read_bytes())
    manifest.update(updates)
    body = dict(manifest)
    del body["prepare_manifest_body_sha256"]
    manifest["prepare_manifest_body_sha256"] = hashlib.sha256(
        probe._canonical_json_bytes(body)
    ).hexdigest()
    path.write_bytes(probe._canonical_json_bytes(manifest))


def _rewrite_inspection_manifest(raw: bytes, **updates: object) -> bytes:
    manifest = json.loads(raw)
    manifest.update(updates)
    body = dict(manifest)
    del body["inspection_manifest_body_sha256"]
    manifest["inspection_manifest_body_sha256"] = hashlib.sha256(
        probe._canonical_json_bytes(body)
    ).hexdigest()
    return probe._canonical_json_bytes(manifest)


def _request_with_parts(
    *,
    version: bytes = b"\x01",
    algorithm_oid: str = probe.SHA256_OID,
    include_null: bool = True,
    imprint: bytes = b"i" * 32,
    policy_oid: str = probe.R45_CODESIGN_POLICY_OID,
    nonce_content: bytes = bytes(range(1, 17)),
    cert_req_content: bytes = probe.DER_TRUE,
    suffix: bytes = b"",
) -> bytes:
    algorithm_content = probe._der_tlv(
        probe.DER_OBJECT_IDENTIFIER,
        probe._oid_content(algorithm_oid),
    )
    if include_null:
        algorithm_content += probe._der_tlv(probe.DER_NULL, b"")
    algorithm = probe._der_tlv(probe.DER_SEQUENCE, algorithm_content)
    message_imprint = probe._der_tlv(
        probe.DER_SEQUENCE,
        algorithm + probe._der_tlv(probe.DER_OCTET_STRING, imprint),
    )
    return probe._der_tlv(
        probe.DER_SEQUENCE,
        b"".join(
            (
                probe._der_tlv(probe.DER_INTEGER, version),
                message_imprint,
                probe._der_tlv(
                    probe.DER_OBJECT_IDENTIFIER,
                    probe._oid_content(policy_oid),
                ),
                probe._der_tlv(probe.DER_INTEGER, nonce_content),
                probe._der_tlv(probe.DER_BOOLEAN, cert_req_content),
                suffix,
            )
        ),
    )


def _spawn_cli(
    arguments: list[str],
    *,
    cwd: Path,
    environment: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, *arguments],
        cwd=cwd,
        env=environment,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )


def _run_swap_thread(
    action: Callable[[], None],
) -> tuple[threading.Event, threading.Event, threading.Thread]:
    reached = threading.Event()
    released = threading.Event()

    def worker() -> None:
        assert reached.wait(timeout=10)
        action()
        released.set()

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    return reached, released, thread


def test_strict_der_roundtrip_matches_the_fixed_independent_hex_fixture() -> None:
    imprint = bytes(range(32))
    nonce = bytes(range(1, 17))
    raw = probe._timestamp_request_der(message_imprint=imprint, nonce=nonce)

    assert raw.hex() == (
        "30580201013031300d060960864801650304020105000420000102030405060708090a0b0c0d0e0f"
        "101112131415161718191a1b1c1d1e1f060b2b06010401a032020302020210010203040506070809"
        "0a0b0c0d0e0f100101ff"
    )
    assert probe._parse_timestamp_request_der(raw) == (imprint, nonce)


@pytest.mark.parametrize(
    "raw",
    [
        _request_with_parts(version=b"\x02"),
        _request_with_parts(algorithm_oid="2.16.840.1.101.3.4.2.2"),
        _request_with_parts(include_null=False),
        _request_with_parts(imprint=b"i" * 31),
        _request_with_parts(policy_oid="1.3.6.1.4.1.4146.2.3.1.2"),
        _request_with_parts(nonce_content=bytes(range(1, 16))),
        _request_with_parts(nonce_content=b"\x00" + bytes(range(1, 17))),
        _request_with_parts(cert_req_content=b"\x00"),
        _request_with_parts(suffix=probe._der_tlv(0xA0, b"")),
    ],
)
def test_der_profile_mismatches_fail_closed(raw: bytes) -> None:
    with pytest.raises(probe.NonprojectRFC3161ProbeError):
        probe._parse_timestamp_request_der(raw)


def test_nonminimal_indefinite_trailing_and_truncated_der_fail_closed() -> None:
    valid = _request_with_parts()
    assert valid[0] == probe.DER_SEQUENCE and valid[1] < 0x80
    malformed = (
        bytes((probe.DER_SEQUENCE, 0x81, valid[1])) + valid[2:],
        bytes((probe.DER_SEQUENCE, 0x80)) + valid[2:] + b"\x00\x00",
        valid + b"\x00",
        valid[:-1],
    )
    for raw in malformed:
        with pytest.raises(probe.NonprojectRFC3161ProbeError):
            probe._parse_timestamp_request_der(raw)


def test_secrets_api_resampling_does_not_establish_random_freshness(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    nonce = bytes(range(1, 17))
    values = iter((b"\x00" + b"x" * 15, nonce))
    calls: list[int] = []

    def token_bytes(count: int) -> bytes:
        calls.append(count)
        return next(values)

    monkeypatch.setattr(probe.secrets, "token_bytes", token_bytes)
    observed = probe._fresh_random_octets(
        16,
        name="nonce",
        require_nonzero_leading=True,
    )
    assert observed == nonce
    assert calls == [16, 16]


@pytest.mark.parametrize("bad", [b"short", bytearray(b"x" * 32), None, True])
def test_malformed_secrets_api_output_fails_closed(
    monkeypatch: pytest.MonkeyPatch,
    bad: object,
) -> None:
    monkeypatch.setattr(probe.secrets, "token_bytes", lambda _count: bad)
    with pytest.raises(probe.NonprojectRFC3161ProbeError, match="malformed challenge"):
        probe._fresh_random_octets(
            probe.CHALLENGE_OCTETS,
            name="challenge",
            require_nonzero_leading=False,
        )


def test_module_has_no_transport_or_process_execution_imports_and_no_execute_command() -> None:
    source_path = Path(probe.__file__)
    tree = ast.parse(source_path.read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".", 1)[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".", 1)[0])
    assert not {"http", "requests", "socket", "ssl", "subprocess", "urllib"}.intersection(imported)
    assert "cascade_pinn" not in imported
    choices = next(
        action.choices
        for action in probe._parser()._actions
        if getattr(action, "choices", None) is not None
    )
    assert set(choices) == {"prepare", "inspect-request"}
    assert {probe.PREPARED_STATE, probe.STRUCTURE_MATCHED_STATE} == {
        "REQUEST_PREPARED_UNVALIDATED",
        "REQUEST_STRUCTURE_MATCHED_UNVALIDATED",
    }


@pytest.mark.skipif(os.name == "posix", reason="non-POSIX rejection case")
def test_nonposix_formal_cli_fails_before_creating_a_bundle(tmp_path: Path) -> None:
    bundle = (tmp_path / "probe").resolve()
    result = _spawn_cli(
        ["-I", "-S", "-B", str(SCRIPT), "prepare", "--bundle-dir", str(bundle)],
        cwd=REPOSITORY_ROOT,
    )

    assert result.returncode == 2
    assert "formal command-line probe requires POSIX" in result.stderr
    assert not bundle.exists()


@REQUIRES_POSIX
def test_isolated_absolute_cli_ignores_pythonpath_and_sitecustomize(
    tmp_path: Path,
) -> None:
    attacker = tmp_path / "attacker"
    attacker.mkdir()
    sentinel = tmp_path / "sitecustomize-ran"
    (attacker / "sitecustomize.py").write_text(
        f"from pathlib import Path\nPath({str(sentinel)!r}).write_text('ran')\n",
        encoding="utf-8",
    )
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(attacker)
    bundle = (tmp_path / "probe").resolve()

    prepared = _spawn_cli(
        ["-I", "-S", "-B", str(SCRIPT), "prepare", "--bundle-dir", str(bundle)],
        cwd=REPOSITORY_ROOT,
        environment=environment,
    )
    assert prepared.returncode == 0, prepared.stderr
    assert json.loads(prepared.stdout)["outcome"] == probe.PREPARED_STATE
    assert not sentinel.exists()

    inspected = _spawn_cli(
        [
            "-I",
            "-S",
            "-B",
            str(SCRIPT),
            "inspect-request",
            "--bundle-dir",
            str(bundle),
        ],
        cwd=REPOSITORY_ROOT,
        environment=environment,
    )
    assert inspected.returncode == 0, inspected.stderr
    report = json.loads(inspected.stdout)
    assert report["outcome"] == probe.STRUCTURE_MATCHED_STATE
    assert report["rfc3161_transport_performed"] is False
    assert report["fresh_random_generation_established"] is False
    assert report["nonproject_origin_established"] is False
    assert not sentinel.exists()


@REQUIRES_POSIX
@pytest.mark.parametrize(
    "prefix",
    [
        ["-S", "-B"],
        ["-I", "-B"],
        ["-I", "-S"],
    ],
)
def test_formal_cli_rejects_each_missing_isolation_flag(
    tmp_path: Path,
    prefix: list[str],
) -> None:
    bundle = (tmp_path / ("probe-" + "-".join(prefix))).resolve()
    result = _spawn_cli(
        [*prefix, str(SCRIPT), "prepare", "--bundle-dir", str(bundle)],
        cwd=REPOSITORY_ROOT,
    )

    assert result.returncode == 2
    assert "requires python -I -S -B" in result.stderr
    assert not bundle.exists()


@REQUIRES_POSIX
def test_formal_cli_rejects_a_relative_script_path(tmp_path: Path) -> None:
    bundle = (tmp_path / "probe-relative").resolve()
    relative_script = SCRIPT.relative_to(REPOSITORY_ROOT)
    result = _spawn_cli(
        [
            "-I",
            "-S",
            "-B",
            str(relative_script),
            "prepare",
            "--bundle-dir",
            str(bundle),
        ],
        cwd=REPOSITORY_ROOT,
    )

    assert result.returncode == 2
    assert "requires an absolute script path" in result.stderr
    assert not bundle.exists()


@REQUIRES_POSIX
def test_prepare_and_request_inspection_are_an_exact_structural_roundtrip(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    bundle = tmp_path / "probe"
    challenge, nonce = _prepare(monkeypatch, bundle)
    request = (bundle / probe.REQUEST_FILE).read_bytes()
    imprint, observed_nonce = probe._parse_timestamp_request_der(request)

    assert (bundle / probe.CHALLENGE_FILE).read_bytes() == challenge
    assert (bundle / probe.PREIMAGE_FILE).read_bytes() == probe.DOMAIN_SEPARATOR + challenge
    assert imprint == hashlib.sha256(probe.DOMAIN_SEPARATOR + challenge).digest()
    assert observed_nonce == nonce

    report = probe.inspect_nonproject_request(bundle)
    assert report["outcome"] == probe.STRUCTURE_MATCHED_STATE
    assert report["rfc3161_transport_performed"] is False
    assert report["response_inspection_performed"] is False
    assert report["cryptographic_verification_performed"] is False
    assert report["project_artifact_eligibility_assessed"] is False
    assert report["fresh_random_generation_established"] is False
    assert report["nonproject_origin_established"] is False
    assert (bundle / probe.INSPECT_REQUEST_MANIFEST_FILE).read_bytes() == (
        probe._canonical_json_bytes(report)
    )
    assert {child.name for child in bundle.iterdir()} == probe._COMPLETED_MEMBERS


@REQUIRES_POSIX
def test_prepare_resamples_a_zero_leading_nonce_without_changing_challenge(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    challenge, nonce = _random_values()
    values = iter((challenge, b"\x00" + b"x" * 15, nonce))
    calls: list[int] = []

    def token_bytes(count: int) -> bytes:
        calls.append(count)
        return next(values)

    monkeypatch.setattr(probe.secrets, "token_bytes", token_bytes)
    manifest = probe.prepare_nonproject_probe(tmp_path / "probe")

    assert calls == [32, 16, 16]
    assert manifest["nonce_magnitude_hex"] == nonce.hex()
    assert manifest["challenge_sha256"] == hashlib.sha256(challenge).hexdigest()
    assert manifest["fresh_random_generation_established"] is False


@REQUIRES_POSIX
def test_tampered_challenge_is_rejected_before_an_inspection_report_is_written(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    bundle = tmp_path / "probe"
    _prepare(monkeypatch, bundle)
    (bundle / probe.CHALLENGE_FILE).write_bytes(b"z" * probe.CHALLENGE_OCTETS)

    with pytest.raises(probe.NonprojectRFC3161ProbeError, match="challenge preimage differs"):
        probe.inspect_nonproject_request(bundle)
    assert not (bundle / probe.INSPECT_REQUEST_MANIFEST_FILE).exists()


@REQUIRES_POSIX
def test_request_substitution_fails_even_if_public_manifest_hashes_are_recomputed(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    bundle = tmp_path / "probe"
    _prepare(monkeypatch, bundle)
    request_path = bundle / probe.REQUEST_FILE
    request = bytearray(request_path.read_bytes())
    request[-1] ^= 1
    request_path.write_bytes(request)
    _rewrite_manifest(
        bundle,
        timestamp_request_der_sha256=hashlib.sha256(request).hexdigest(),
    )

    with pytest.raises(probe.NonprojectRFC3161ProbeError):
        probe.inspect_nonproject_request(bundle)


@REQUIRES_POSIX
def test_generations_and_inspections_are_never_overwritten(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    bundle = tmp_path / "probe"
    _prepare(monkeypatch, bundle)
    with pytest.raises(probe.NonprojectRFC3161ProbeError, match="already exists"):
        probe.prepare_nonproject_probe(bundle)
    probe.inspect_nonproject_request(bundle)
    with pytest.raises(probe.NonprojectRFC3161ProbeError, match="member set differs"):
        probe.inspect_nonproject_request(bundle)


@REQUIRES_POSIX
def test_extra_bundle_member_is_rejected_before_request_inspection(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    bundle = tmp_path / "probe"
    _prepare(monkeypatch, bundle)
    (bundle / "timestamp_response.tsr").write_bytes(b"not-inspected")

    with pytest.raises(probe.NonprojectRFC3161ProbeError, match="member set differs"):
        probe.inspect_nonproject_request(bundle)
    assert not (bundle / probe.INSPECT_REQUEST_MANIFEST_FILE).exists()


@REQUIRES_POSIX
def test_uppercase_nonce_and_noncanonical_time_are_rejected(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    uppercase = tmp_path / "uppercase"
    _prepare(monkeypatch, uppercase)
    manifest = json.loads((uppercase / probe.PREPARE_MANIFEST_FILE).read_bytes())
    _rewrite_manifest(uppercase, nonce_magnitude_hex=manifest["nonce_magnitude_hex"].upper())
    with pytest.raises(probe.NonprojectRFC3161ProbeError, match="nonce is malformed"):
        probe.inspect_nonproject_request(uppercase)

    invalid_time = tmp_path / "invalid-time"
    _prepare(monkeypatch, invalid_time)
    _rewrite_manifest(
        invalid_time,
        non_authoritative_prepared_at_utc="2026-02-30T00:00:00.000000Z",
    )
    with pytest.raises(probe.NonprojectRFC3161ProbeError, match="calendar timestamp"):
        probe.inspect_nonproject_request(invalid_time)


@REQUIRES_POSIX
def test_duplicate_manifest_key_is_not_collapsed(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    bundle = tmp_path / "probe"
    _prepare(monkeypatch, bundle)
    path = bundle / probe.PREPARE_MANIFEST_FILE
    raw = path.read_bytes()
    path.write_bytes(b'{"cert_req":true,' + raw[1:])
    with pytest.raises(probe.NonprojectRFC3161ProbeError, match="duplicate metadata key"):
        probe.inspect_nonproject_request(bundle)


@REQUIRES_POSIX
def test_public_self_hash_cannot_widen_claimed_origin_or_permission_semantics(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    wrong_scope = tmp_path / "wrong-scope"
    _prepare(monkeypatch, wrong_scope)
    _rewrite_manifest(wrong_scope, claimed_probe_scope="PROJECT")
    with pytest.raises(probe.NonprojectRFC3161ProbeError, match="claimed_probe_scope differs"):
        probe.inspect_nonproject_request(wrong_scope)

    asserted_origin = tmp_path / "asserted-origin"
    _prepare(monkeypatch, asserted_origin)
    _rewrite_manifest(asserted_origin, nonproject_origin_established=True)
    with pytest.raises(
        probe.NonprojectRFC3161ProbeError,
        match="nonproject_origin_established differs",
    ):
        probe.inspect_nonproject_request(asserted_origin)

    wrong_permission = tmp_path / "wrong-permission"
    _prepare(monkeypatch, wrong_permission)
    _rewrite_manifest(
        wrong_permission,
        filesystem_permission_assessment="WINDOWS_POSIX_MODE_NOT_ESTABLISHED",
    )
    with pytest.raises(
        probe.NonprojectRFC3161ProbeError,
        match="filesystem_permission_assessment differs",
    ):
        probe.inspect_nonproject_request(wrong_permission)


@REQUIRES_POSIX
def test_implementation_digest_is_bound(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    bundle = tmp_path / "probe"
    _prepare(monkeypatch, bundle)
    manifest = json.loads((bundle / probe.PREPARE_MANIFEST_FILE).read_bytes())
    assert (
        manifest["request_profile_implementation_file_sha256"]
        == hashlib.sha256(Path(probe.__file__).read_bytes()).hexdigest()
    )
    _rewrite_manifest(bundle, request_profile_implementation_file_sha256="0" * 64)
    with pytest.raises(probe.NonprojectRFC3161ProbeError, match="implementation digest differs"):
        probe.inspect_nonproject_request(bundle)


@REQUIRES_POSIX
def test_strict_inspection_loader_rejects_rehashed_semantic_promotion(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    bundle = tmp_path / "probe"
    _prepare(monkeypatch, bundle)
    probe.inspect_nonproject_request(bundle)
    raw = (bundle / probe.INSPECT_REQUEST_MANIFEST_FILE).read_bytes()

    assert probe._load_inspection_manifest(raw)["outcome"] == probe.STRUCTURE_MATCHED_STATE
    promoted = _rewrite_inspection_manifest(raw, rfc3161_transport_performed=True)
    with pytest.raises(
        probe.NonprojectRFC3161ProbeError,
        match="rfc3161_transport_performed differs",
    ):
        probe._load_inspection_manifest(promoted)


@REQUIRES_POSIX
def test_original_four_members_are_replayed_after_inspection_publication(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    bundle = tmp_path / "probe"
    _prepare(monkeypatch, bundle)

    def mutate_after_publish(stage: str) -> None:
        if stage == "inspection_published_before_replay":
            (bundle / probe.CHALLENGE_FILE).write_bytes(b"z" * probe.CHALLENGE_OCTETS)

    monkeypatch.setattr(probe, "_test_race_barrier", mutate_after_publish)
    with pytest.raises(probe.NonprojectRFC3161ProbeError):
        probe.inspect_nonproject_request(bundle)
    assert (bundle / probe.INSPECT_REQUEST_MANIFEST_FILE).exists()


@REQUIRES_POSIX
def test_parent_directory_rebinding_is_detected_at_a_concurrent_barrier(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    parent = tmp_path / "parent"
    parent.mkdir()
    displaced = tmp_path / "parent-displaced"

    def swap_parent() -> None:
        parent.rename(displaced)
        parent.mkdir()

    reached, released, thread = _run_swap_thread(swap_parent)

    def barrier(stage: str) -> None:
        if stage == "prepare_parent_opened":
            reached.set()
            assert released.wait(timeout=10)

    monkeypatch.setattr(probe, "_test_race_barrier", barrier)
    with pytest.raises(probe.NonprojectRFC3161ProbeError, match="directory binding changed"):
        probe.prepare_nonproject_probe(parent / "probe")
    thread.join(timeout=10)
    assert not thread.is_alive()


@REQUIRES_POSIX
def test_bundle_directory_rebinding_is_detected_at_a_concurrent_barrier(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    bundle = tmp_path / "probe"
    _prepare(monkeypatch, bundle)
    displaced = tmp_path / "probe-displaced"

    def swap_bundle() -> None:
        bundle.rename(displaced)
        bundle.mkdir(mode=0o700)
        bundle.chmod(0o700)

    reached, released, thread = _run_swap_thread(swap_bundle)

    def barrier(stage: str) -> None:
        if stage == "inspect_bundle_opened":
            reached.set()
            assert released.wait(timeout=10)

    monkeypatch.setattr(probe, "_test_race_barrier", barrier)
    with pytest.raises(probe.NonprojectRFC3161ProbeError, match="directory binding changed"):
        probe.inspect_nonproject_request(bundle)
    thread.join(timeout=10)
    assert not thread.is_alive()


@REQUIRES_POSIX
def test_posix_bundle_modes_and_hardlink_rejection(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    bundle = tmp_path / "probe"
    _prepare(monkeypatch, bundle)
    assert stat.S_IMODE(bundle.stat().st_mode) == 0o700
    for name in probe._PREPARE_MEMBERS:
        assert stat.S_IMODE((bundle / name).stat().st_mode) == 0o600
    linked = tmp_path / "linked-challenge.bin"
    os.link(bundle / probe.CHALLENGE_FILE, linked)
    with pytest.raises(probe.NonprojectRFC3161ProbeError, match="exactly one filesystem link"):
        probe.inspect_nonproject_request(bundle)


@REQUIRES_POSIX
def test_oserror_is_normalized_without_disclosing_its_message(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    def fail_fsync(_descriptor: int) -> None:
        raise OSError("secret-path-fragment")

    monkeypatch.setattr(probe.os, "fsync", fail_fsync)
    with pytest.raises(probe.NonprojectRFC3161ProbeError) as captured:
        probe.prepare_nonproject_probe(tmp_path / "probe")
    assert "secret-path-fragment" not in str(captured.value)


def test_public_functions_require_the_exact_platform_path_type(tmp_path: Path) -> None:
    with pytest.raises(TypeError, match="exact concrete pathlib.Path type"):
        probe.prepare_nonproject_probe(str(tmp_path / "probe"))  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="exact concrete pathlib.Path type"):
        probe.inspect_nonproject_request(str(tmp_path / "probe"))  # type: ignore[arg-type]

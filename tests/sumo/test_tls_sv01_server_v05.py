from __future__ import annotations

import ast
import base64
import hashlib
import importlib.util
import io
import json
import subprocess
import sys
import tarfile
from pathlib import Path
from xml.etree import ElementTree

import pytest

import cascade_pinn.sumo.tls_sv01 as tls
import cascade_pinn.sumo.tls_sv01_server_v05 as server
from cascade_pinn.sumo.toy_assets import original_two_corridor_asset_bytes


COMMIT = "a" * 40
ROLE = server.REFERENCE_ROLE_ID
RUN_ID = "tls-test-run"
COLLECTOR_SHA = "b" * 64
RUNTIME_RUN_ID = "runtime-attestation-run"


class _VerifiedRuntime:
    def __init__(
        self,
        *,
        is_server_capture: bool = True,
        role_id: str = ROLE,
        run_id: str = RUNTIME_RUN_ID,
        gate_statuses: object | None = None,
    ) -> None:
        self.is_server_capture = is_server_capture
        self.role_id = role_id
        self.run_id = run_id
        self.gate_statuses = (
            tuple((gate_id, "PASS") for gate_id in tls.REQUIRED_RUNTIME_GATES)
            if gate_statuses is None
            else gate_statuses
        )


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode()


def _binary_observation(raw: bytes) -> dict[str, object]:
    return {
        "base64": base64.b64encode(raw).decode("ascii"),
        "byte_count": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def _tar(
    files: dict[str, bytes],
    *,
    mode: int = 0o600,
    archive_format: int = tarfile.USTAR_FORMAT,
    first_member_metadata: dict[str, object] | None = None,
    global_pax_headers: dict[str, str] | None = None,
) -> bytes:
    output = io.BytesIO()
    with tarfile.open(
        fileobj=output,
        mode="w",
        format=archive_format,
        pax_headers=global_pax_headers,
    ) as archive:
        for index, name in enumerate(sorted(files)):
            info = tarfile.TarInfo(name)
            info.size = len(files[name])
            info.mode = mode
            info.uid = 0
            info.gid = 0
            info.uname = ""
            info.gname = ""
            info.mtime = 0
            if index == 0:
                for field, value in (first_member_metadata or {}).items():
                    setattr(info, field, value)
            archive.addfile(info, io.BytesIO(files[name]))
    return output.getvalue()


def _input_archive(
    *,
    deployment_run_id: str = RUNTIME_RUN_ID,
    tar_metadata: dict[str, object] | None = None,
) -> tuple[bytes, dict[str, str]]:
    assets = original_two_corridor_asset_bytes()
    files = {path: f"controlled:{path}\n".encode() for path in server.SOURCE_PATHS}
    for name in (
        "original_two_corridor.nod.xml",
        "original_two_corridor.edg.xml",
        "original_two_corridor.con.xml",
        "original_two_corridor.tll.xml",
    ):
        files[f"network/{name}"] = assets[name]
    files["network/empty.rou.xml"] = (
        b'<?xml version="1.0" encoding="UTF-8"?>\n<routes/>\n'
    )
    files["runtime/deployment_manifest.json"] = _canonical(
        {"git_commit": COMMIT, "run_id": deployment_run_id}
    )
    files["runtime/runtime_attestation.json"] = b"runtime-attestation\n"
    files["runtime/runtime_lock.json"] = b"runtime-lock\n"
    manifest = {
        "collector_source_sha256": COLLECTOR_SHA,
        "domain_scope": server.DOMAIN_SCOPE,
        "file_records": [
            {
                "byte_count": len(files[name]),
                "path": name,
                "sha256": hashlib.sha256(files[name]).hexdigest(),
            }
            for name in sorted(files)
        ],
        "launch_contract_sha256": tls.FROZEN_LAUNCH_CONTRACT_SHA256,
        "role_id": ROLE,
        "run_id": RUN_ID,
        "runtime_attestation_sha256": hashlib.sha256(
            files["runtime/runtime_attestation.json"]
        ).hexdigest(),
        "runtime_deployment_manifest_sha256": hashlib.sha256(
            files["runtime/deployment_manifest.json"]
        ).hexdigest(),
        "runtime_lock_sha256": hashlib.sha256(
            files["runtime/runtime_lock.json"]
        ).hexdigest(),
        "schema_version": server.INPUT_SCHEMA_VERSION,
        "source_commit": COMMIT,
    }
    manifest["manifest_payload_sha256"] = hashlib.sha256(_canonical(manifest)).hexdigest()
    files["input_manifest.json"] = _canonical(manifest)
    source_digests = {
        path: hashlib.sha256(files[path]).hexdigest() for path in server.SOURCE_PATHS
    }
    return _tar(files, first_member_metadata=tar_metadata), source_digests


def _rewrite_first_ustar_octal(raw: bytes, offset: int, value: int) -> bytes:
    changed = bytearray(raw)
    changed[offset : offset + 8] = f"{value:07o}\0".encode("ascii")
    changed[148:156] = b"        "
    checksum = sum(changed[: tarfile.BLOCKSIZE])
    changed[148:156] = f"{checksum:06o}\0 ".encode("ascii")
    return bytes(changed)


def _compiled_network_fixture() -> bytes:
    raw = original_two_corridor_asset_bytes()["original_two_corridor.tll.xml"]
    return raw.replace(b"<tlLogics>\n", b'<net version="fixture">\n', 1).replace(
        b"</tlLogics>\n", b"</net>\n", 1
    )


def _masked_compiled_tls(raw: bytes) -> bytes:
    pieces: list[bytes] = []
    cursor = 0
    for start, end, _ in server._compiled_tls_block_spans(raw):
        pieces.extend((raw[cursor:start], b"<TLS-BLOCK>"))
        cursor = end
    pieces.append(raw[cursor:])
    return b"".join(pieces)


@pytest.mark.parametrize("selected", tls.PROGRAM_IDS)
def test_selected_program_transform_loads_target_last_without_changing_blocks(
    selected: str,
) -> None:
    raw = original_two_corridor_asset_bytes()["original_two_corridor.tll.xml"]
    transformed = server.selected_program_tls_input_bytes(raw, selected)
    assert transformed == server.selected_program_tls_input_bytes(raw, selected)
    text = transformed.decode()
    for tls_id in tls.TLS_IDS:
        positions = {
            program: text.index(f'id="{tls_id}" type="static" programID="{program}"')
            for program in tls.PROGRAM_IDS
        }
        other = next(program for program in tls.PROGRAM_IDS if program != selected)
        assert positions[other] < positions[selected]
    assert text.count("<tlLogic ") == 8
    assert text.count("<phase ") == 48
    assert text.count("<connection ") == 12


@pytest.mark.parametrize("selected", tls.PROGRAM_IDS)
def test_compiled_network_transform_is_exact_deterministic_and_semantic(
    selected: str,
) -> None:
    native = _compiled_network_fixture()
    launch = server.selected_program_compiled_network_bytes(native, selected)
    assert launch == server.selected_program_compiled_network_bytes(native, selected)
    assert launch == server.selected_program_compiled_network_bytes(launch, selected)
    assert tls._compiled_tls_projection(launch) == tls._compiled_tls_projection(native)
    assert _masked_compiled_tls(launch) == _masked_compiled_tls(native)
    native_blocks = [
        native[start:end] for start, end, _ in server._compiled_tls_block_spans(native)
    ]
    launch_blocks = [
        launch[start:end] for start, end, _ in server._compiled_tls_block_spans(launch)
    ]
    assert sorted(hashlib.sha256(block).digest() for block in native_blocks) == sorted(
        hashlib.sha256(block).digest() for block in launch_blocks
    )
    text = launch.decode()
    other = next(program for program in tls.PROGRAM_IDS if program != selected)
    for tls_id in tls.TLS_IDS:
        assert text.index(f'id="{tls_id}" type="static" programID="{other}"') < (
            text.index(f'id="{tls_id}" type="static" programID="{selected}"')
        )


def test_compiled_network_transform_fails_closed_on_framing_mutations() -> None:
    native = _compiled_network_fixture()
    spans = server._compiled_tls_block_spans(native)
    first_start, first_end, _ = spans[0]
    second_start, second_end, _ = spans[1]
    duplicate = native[:second_start] + native[first_start:first_end] + native[second_end:]
    separated = native[:first_end] + b"    <edge id=\"intruder\"/>\n" + native[first_end:]
    mutants = (
        b"\xef\xbb\xbf" + native,
        native.replace(b"\n", b"\r\n", 1),
        native.replace(b'<net version="fixture">\n', b'<net version="fixture">\n<!DOCTYPE net>\n'),
        native[:first_start] + native[first_end:],
        duplicate,
        separated,
    )
    for mutant in mutants:
        with pytest.raises(server.TLSSV01ServerError):
            server.selected_program_compiled_network_bytes(mutant, "OFFSET_0")
    with pytest.raises(server.TLSSV01ServerError):
        server.selected_program_compiled_network_bytes(native, "UNKNOWN")


def test_compiled_network_transform_binds_real_elements_not_comment_lookalikes() -> None:
    native = _compiled_network_fixture()
    fake_blocks = b"\n".join(
        native[start:end] for start, end, _ in server._compiled_tls_block_spans(native)
    )
    assert b"--" not in fake_blocks
    compact = ElementTree.tostring(
        ElementTree.fromstring(native), encoding="utf-8", short_empty_elements=True
    ) + b"\n"
    root_open_end = compact.index(b">") + 1
    adversarial = (
        compact[:root_open_end]
        + b"\n<!--\n"
        + fake_blocks
        + b"\n-->\n"
        + compact[root_open_end:]
    )
    launch = server.selected_program_compiled_network_bytes(adversarial, "OFFSET_0")
    root = ElementTree.fromstring(launch)
    last_by_tls: dict[str, str] = {}
    for logic in root.findall("tlLogic"):
        last_by_tls[logic.attrib["id"]] = logic.attrib["programID"]
    assert last_by_tls == {tls_id: "OFFSET_0" for tls_id in tls.TLS_IDS}
    assert b"<!--\n" + fake_blocks + b"\n-->" in launch


def test_compile_receipt_rejects_non_integer_zero_encodings() -> None:
    expected = {"return_code": 0, "status": "PASS"}
    server._verify_exact_object_bytes(
        _canonical(expected), expected, name="compile receipt"
    )
    for mutant_value in (False, 0.0, "0"):
        mutant = {**expected, "return_code": mutant_value}
        with pytest.raises(server.TLSSV01ServerError, match="differs"):
            server._verify_exact_object_bytes(
                _canonical(mutant), expected, name="compile receipt"
            )


def test_input_bundle_is_closed_hash_bound_and_runtime_verified(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    archive, source_digests = _input_archive()

    def verify(lock: bytes, attestation: bytes) -> _VerifiedRuntime:
        assert lock == b"runtime-lock\n"
        assert attestation == b"runtime-attestation\n"
        return _VerifiedRuntime()

    monkeypatch.setattr(tls, "verify_server_runtime_attestation_bytes", verify)
    verified = server.verify_tls_sv01_input_bundle_bytes(
        archive,
        expected_collector_sha256=COLLECTOR_SHA,
        expected_role_id=ROLE,
        expected_run_id=RUN_ID,
        expected_source_commit=COMMIT,
        expected_source_sha256=source_digests,
    )
    assert verified.role_id == ROLE
    assert verified.run_id == RUN_ID
    assert verified.archive_sha256 == hashlib.sha256(archive).hexdigest()
    with pytest.raises(TypeError):
        verified.files["network/empty.rou.xml"] = b"mutated"  # type: ignore[index]

    changed = dict(source_digests)
    changed[server.SOURCE_PATHS[0]] = "0" * 64
    with pytest.raises(server.TLSSV01ServerError):
        server.verify_tls_sv01_input_bundle_bytes(
            archive,
            expected_collector_sha256=COLLECTOR_SHA,
            expected_role_id=ROLE,
            expected_run_id=RUN_ID,
            expected_source_commit=COMMIT,
            expected_source_sha256=changed,
        )


def test_input_bundle_rejects_runtime_deployment_run_mismatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    archive, source_digests = _input_archive(deployment_run_id="other-runtime-run")
    monkeypatch.setattr(
        tls,
        "verify_server_runtime_attestation_bytes",
        lambda *_: _VerifiedRuntime(),
    )
    with pytest.raises(server.TLSSV01ServerError, match="role/run/server/gate"):
        server.verify_tls_sv01_input_bundle_bytes(
            archive,
            expected_collector_sha256=COLLECTOR_SHA,
            expected_role_id=ROLE,
            expected_run_id=RUN_ID,
            expected_source_commit=COMMIT,
            expected_source_sha256=source_digests,
        )


@pytest.mark.parametrize(
    "gate_statuses",
    [
        tuple((gate_id, "PASS") for gate_id in tls.REQUIRED_RUNTIME_GATES[:-1]),
        tuple(
            (gate_id, "FAIL" if index == 2 else "PASS")
            for index, gate_id in enumerate(tls.REQUIRED_RUNTIME_GATES)
        ),
        tuple((gate_id, "PASS") for gate_id in reversed(tls.REQUIRED_RUNTIME_GATES)),
        [
            (gate_id, "PASS")
            for gate_id in tls.REQUIRED_RUNTIME_GATES
        ],
        tuple((gate_id, "PASS") for gate_id in tls.REQUIRED_RUNTIME_GATES)
        + (("T2-RUNTIME-SV05", "PASS"),),
    ],
)
def test_input_bundle_requires_exact_sv01_through_sv04_pass_tuple(
    gate_statuses: object,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    archive, source_digests = _input_archive()
    monkeypatch.setattr(
        tls,
        "verify_server_runtime_attestation_bytes",
        lambda *_: _VerifiedRuntime(gate_statuses=gate_statuses),
    )
    with pytest.raises(server.TLSSV01ServerError, match="role/run/server/gate"):
        server.verify_tls_sv01_input_bundle_bytes(
            archive,
            expected_collector_sha256=COLLECTOR_SHA,
            expected_role_id=ROLE,
            expected_run_id=RUN_ID,
            expected_source_commit=COMMIT,
            expected_source_sha256=source_digests,
        )


def test_archive_parser_rejects_nonfrozen_member_metadata() -> None:
    with pytest.raises(server.TLSSV01ServerError):
        server._read_archive(_tar({"one": b"x"}, mode=0o644), name="mutant")


@pytest.mark.parametrize(
    "metadata",
    [
        {"type": tarfile.AREGTYPE},
        {"uid": 1},
        {"gid": 1},
        {"mode": 0o640},
        {"mtime": 1},
        {"uname": "root"},
        {"gname": "root"},
        {"linkname": "unexpected"},
    ],
)
def test_archive_parser_rejects_each_noncanonical_ustar_metadata_field(
    metadata: dict[str, object],
) -> None:
    mutant = _tar({"one": b"x"}, first_member_metadata=metadata)
    with pytest.raises(server.TLSSV01ServerError):
        server._read_archive(mutant, name="metadata mutant")


def test_archive_parser_rejects_nonzero_raw_device_numbers_on_regular_members() -> None:
    canonical = _tar({"one": b"x"})
    for offset in (329, 337):
        mutant = _rewrite_first_ustar_octal(canonical, offset, 1)
        with pytest.raises(server.TLSSV01ServerError):
            server._read_archive(mutant, name="device-number mutant")


def test_archive_parser_rejects_pax_gnu_and_extension_metadata() -> None:
    archives = (
        _tar({"one": b"x"}, archive_format=tarfile.GNU_FORMAT),
        _tar(
            {"one": b"x"},
            archive_format=tarfile.PAX_FORMAT,
            first_member_metadata={"pax_headers": {"comment": "mutant"}},
        ),
        _tar(
            {"one": b"x"},
            archive_format=tarfile.PAX_FORMAT,
            global_pax_headers={"comment": "mutant"},
        ),
        _tar({"p" * 101: b"x"}, archive_format=tarfile.PAX_FORMAT),
        _tar({"g" * 101: b"x"}, archive_format=tarfile.GNU_FORMAT),
    )
    for mutant in archives:
        with pytest.raises(server.TLSSV01ServerError):
            server._read_archive(mutant, name="extension mutant")


def _mutate_tar_framing(raw: bytes, mutation: str) -> bytes:
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as archive:
        members = archive.getmembers()
    data_end = max(
        member.offset_data
        + ((member.size + tarfile.BLOCKSIZE - 1) // tarfile.BLOCKSIZE)
        * tarfile.BLOCKSIZE
        for member in members
    )
    if mutation == "partial_block":
        return raw[:-1]
    changed = bytearray(raw)
    if mutation == "missing_second_zero_block":
        changed[data_end + tarfile.BLOCKSIZE] = 1
    elif mutation == "nonzero_trailing_block":
        changed[-1] = 1
    else:
        raise AssertionError(f"unknown tar mutation: {mutation}")
    return bytes(changed)


@pytest.mark.parametrize(
    "mutation",
    ["partial_block", "missing_second_zero_block", "nonzero_trailing_block"],
)
def test_input_and_evidence_verifiers_reject_tar_framing_mutations(
    mutation: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    input_raw, source_digests = _input_archive()
    with pytest.raises(server.TLSSV01ServerError):
        server.verify_tls_sv01_input_bundle_bytes(
            _mutate_tar_framing(input_raw, mutation),
            expected_collector_sha256=COLLECTOR_SHA,
            expected_role_id=ROLE,
            expected_run_id=RUN_ID,
            expected_source_commit=COMMIT,
            expected_source_sha256=source_digests,
        )

    monkeypatch.setattr(
        tls,
        "verify_server_runtime_attestation_bytes",
        lambda *_: _VerifiedRuntime(),
    )
    verified_input = server.verify_tls_sv01_input_bundle_bytes(
        input_raw,
        expected_collector_sha256=COLLECTOR_SHA,
        expected_role_id=ROLE,
        expected_run_id=RUN_ID,
        expected_source_commit=COMMIT,
        expected_source_sha256=source_digests,
    )
    evidence_raw = _tar({"role_receipt.json": b"{}\n"})
    with pytest.raises(server.TLSSV01ServerError):
        server.verify_tls_sv01_role_evidence_bytes(
            _mutate_tar_framing(evidence_raw, mutation),
            verified_input,
        )


def test_input_and_evidence_verifiers_reject_noncanonical_member_metadata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    input_mutant, source_digests = _input_archive(tar_metadata={"uname": "root"})
    with pytest.raises(server.TLSSV01ServerError):
        server.verify_tls_sv01_input_bundle_bytes(
            input_mutant,
            expected_collector_sha256=COLLECTOR_SHA,
            expected_role_id=ROLE,
            expected_run_id=RUN_ID,
            expected_source_commit=COMMIT,
            expected_source_sha256=source_digests,
        )

    input_raw, source_digests = _input_archive()
    monkeypatch.setattr(
        tls,
        "verify_server_runtime_attestation_bytes",
        lambda *_: _VerifiedRuntime(),
    )
    verified_input = server.verify_tls_sv01_input_bundle_bytes(
        input_raw,
        expected_collector_sha256=COLLECTOR_SHA,
        expected_role_id=ROLE,
        expected_run_id=RUN_ID,
        expected_source_commit=COMMIT,
        expected_source_sha256=source_digests,
    )
    evidence_mutant = _tar(
        {"role_receipt.json": b"{}\n"},
        first_member_metadata={"gname": "root"},
    )
    with pytest.raises(server.TLSSV01ServerError):
        server.verify_tls_sv01_role_evidence_bytes(evidence_mutant, verified_input)


def test_session_and_pair_ids_are_recomputed_from_all_global_coordinates() -> None:
    expected_session = "tls-session-" + hashlib.sha256(
        f"{RUN_ID}\0{ROLE}\0OFFSET_0\0EVENT".encode("ascii")
    ).hexdigest()[:32]
    expected_pair = "tls-pair-" + hashlib.sha256(
        f"{RUN_ID}\0{ROLE}\0OFFSET_0".encode("ascii")
    ).hexdigest()[:32]
    assert (
        server.derive_tls_sv01_session_run_id(RUN_ID, ROLE, "OFFSET_0", "EVENT")
        == expected_session
    )
    assert server.derive_tls_sv01_scenario_pair_id(RUN_ID, ROLE, "OFFSET_0") == expected_pair

    old_run = "tls-old-global-run"
    cloned_artifact = {
        "run_id": server.derive_tls_sv01_session_run_id(
            old_run, ROLE, "OFFSET_0", "EVENT"
        ),
        "scenario_pair_id": server.derive_tls_sv01_scenario_pair_id(
            old_run, ROLE, "OFFSET_0"
        ),
    }
    with pytest.raises(server.TLSSV01ServerError, match="verified global coordinates"):
        server._verify_session_coordinates(
            cloned_artifact,
            global_run_id=RUN_ID,
            role_id=ROLE,
            program_id="OFFSET_0",
            arm_id="EVENT",
        )


def _process_fixture(
    *,
    process_id: str = "pid-17-start-73",
    process_start_ticks: object = 73,
    command_updates: dict[str, object] | None = None,
    combined_updates: dict[str, object] | None = None,
    diagnostic_updates: dict[str, object] | None = None,
    retry_stderr_updates: dict[str, object] | None = None,
    retry_stdout_updates: dict[str, object] | None = None,
    sumo_observation_updates: dict[str, object] | None = None,
    stderr_raw: bytes = b"",
) -> tuple[bytes, dict[str, object], dict[str, bytes], dict[str, str]]:
    launch_contract = json.loads(tls.FROZEN_LAUNCH_CONTRACT_BYTES)
    command: dict[str, object] = {
        "begin_ms": launch_contract["begin_ms"],
        "client_count": launch_contract["client_count"],
        "frozen_option_tokens": launch_contract["sumo_option_tokens"],
        "program_id": "OFFSET_0",
        "schema_version": "T2-TLS-SV01-SUMO-COMMAND-v0.1.0",
        "simulation_step_budget": launch_contract["simulation_step_budget"],
        "step_length_ms": launch_contract["step_length_ms"],
        "traci_load_budget": launch_contract["traci_load_budget"],
        "xml_validation_mode": "local",
    }
    command.update(command_updates or {})
    command_raw = _canonical(command)
    retry_stdout = _binary_observation(b"retry-output\n")
    retry_stdout.update(retry_stdout_updates or {})
    retry_stderr = _binary_observation(b"retry-error\n")
    retry_stderr.update(retry_stderr_updates or {})
    diagnostics: dict[str, object] = {
        "connection_succeeded": True,
        "owned_process_pid": 17,
        "proc_argument_bound": True,
        "retry_stderr": retry_stderr,
        "retry_stdout": retry_stdout,
        "schema_version": server.CONNECT_DIAGNOSTIC_SCHEMA_VERSION,
    }
    diagnostics.update(diagnostic_updates or {})
    diagnostics_raw = _canonical(diagnostics)
    sumo_observation = _binary_observation(b"SUMO-output\n")
    sumo_observation.update(sumo_observation_updates or {})
    combined: dict[str, object] = {
        "schema_version": server.COMBINED_STDOUT_SCHEMA_VERSION,
        "sumo_process_stdout": sumo_observation,
        "traci_connect_diagnostics": _binary_observation(diagnostics_raw),
    }
    combined.update(combined_updates or {})
    stdout_raw = _canonical(combined)
    paths = {
        "command": "sumo_command.json",
        "stderr": "sumo_stderr.bin",
        "stdout": "sumo_stdout.bin",
    }
    files = {
        paths["command"]: command_raw,
        paths["stderr"]: stderr_raw,
        paths["stdout"]: stdout_raw,
    }
    identity = {
        "capture_id": "capture-one",
        "connection_id": "connection-one",
        "launch_id": "launch-one",
        "process_id": process_id,
        "session_id": "session-one",
    }
    process = {
        "arm_id": "EVENT",
        "close_completed": True,
        "command_sha256": hashlib.sha256(command_raw).hexdigest(),
        "connection_id": identity["connection_id"],
        "domain_scope": server.DOMAIN_SCOPE,
        "environment_role_id": ROLE,
        "launch_id": identity["launch_id"],
        "process_id": process_id,
        "process_return_code": 0,
        "process_start_ticks": process_start_ticks,
        "program_id": "OFFSET_0",
        "research_execution_authorized": False,
        "run_id": "tls-session-test",
        "schema_version": server.PROCESS_SCHEMA_VERSION,
        "session_id": identity["session_id"],
        "simulation_step_called": False,
        "stderr_byte_count": len(stderr_raw),
        "stderr_sha256": hashlib.sha256(stderr_raw).hexdigest(),
        "stdout_byte_count": len(stdout_raw),
        "stdout_sha256": hashlib.sha256(stdout_raw).hexdigest(),
        "traffic_process_started": True,
        "traci_connected": True,
        "traci_load_called": False,
    }
    return _canonical(process), {"identity": identity}, files, paths


def _verify_process_fixture(
    raw: bytes,
    artifact: dict[str, object],
    files: dict[str, bytes],
    paths: dict[str, str],
) -> None:
    server._verify_process_receipt(
        raw,
        role_id=ROLE,
        run_id="tls-session-test",
        program_id="OFFSET_0",
        arm_id="EVENT",
        artifact=artifact,
        files=files,
        paths=paths,
    )


def test_process_id_strictly_encodes_and_binds_linux_start_ticks() -> None:
    _verify_process_fixture(*_process_fixture())
    for process_id, start_ticks in (
        ("process-17-73", 73),
        ("pid-017-start-73", 73),
        ("pid-17-start-073", 73),
        ("pid-17-start-73", 74),
    ):
        with pytest.raises(server.TLSSV01ServerError, match="process ID|start-tick"):
            _verify_process_fixture(
                *_process_fixture(
                    process_id=process_id,
                    process_start_ticks=start_ticks,
                )
            )


@pytest.mark.parametrize(
    ("field", "mutant"),
    [
        ("begin_ms", False),
        ("begin_ms", 1),
        ("client_count", 2),
        ("simulation_step_budget", 1),
        ("step_length_ms", 501),
        ("traci_load_budget", 1),
        ("xml_validation_mode", "never"),
        ("frozen_option_tokens", ["--route-steps=1"]),
    ],
)
def test_sumo_command_mutations_fail_even_when_command_hash_is_resealed(
    field: str,
    mutant: object,
) -> None:
    with pytest.raises(server.TLSSV01ServerError, match="SUMO command"):
        _verify_process_fixture(*_process_fixture(command_updates={field: mutant}))


def test_sumo_stderr_must_be_exact_empty_even_when_receipt_is_resealed() -> None:
    with pytest.raises(server.TLSSV01ServerError, match="stderr must be exact empty"):
        _verify_process_fixture(*_process_fixture(stderr_raw=b"warning\n"))


@pytest.mark.parametrize(
    "fixture_updates",
    [
        {"combined_updates": {"schema_version": "mutant"}},
        {"combined_updates": {"unexpected": 1}},
        {"sumo_observation_updates": {"byte_count": 999}},
        {"sumo_observation_updates": {"base64": "***"}},
        {"diagnostic_updates": {"schema_version": "mutant"}},
        {"diagnostic_updates": {"unexpected": 1}},
        {"diagnostic_updates": {"connection_succeeded": False}},
        {"diagnostic_updates": {"proc_argument_bound": False}},
        {"diagnostic_updates": {"owned_process_pid": 18}},
        {"diagnostic_updates": {"owned_process_pid": True}},
        {"retry_stdout_updates": {"byte_count": 999}},
        {"retry_stdout_updates": {"sha256": "0" * 64}},
        {"retry_stdout_updates": {"base64": "***"}},
        {"retry_stderr_updates": {"byte_count": 999}},
        {"retry_stderr_updates": {"sha256": "0" * 64}},
        {"retry_stderr_updates": {"base64": "***"}},
    ],
)
def test_combined_stdout_and_inner_connect_diagnostic_mutations_fail_closed(
    fixture_updates: dict[str, object],
) -> None:
    with pytest.raises(server.TLSSV01ServerError):
        _verify_process_fixture(*_process_fixture(**fixture_updates))  # type: ignore[arg-type]


def test_trace_replay_regenerates_exact_core_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture_path = Path(__file__).with_name("test_tls_sv01.py")
    spec = importlib.util.spec_from_file_location("_tls_sv01_test_fixture", fixture_path)
    assert spec is not None and spec.loader is not None
    fixture = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = fixture
    spec.loader.exec_module(fixture)

    monkeypatch.setattr(
        tls,
        "verify_server_runtime_attestation_bytes",
        lambda *_: fixture._VerifiedRuntime(),
    )
    inputs = fixture._inputs(program_id="OFFSET_STAGGERED")
    original = tls.collect_tls_sv01_session(
        fixture._Port("OFFSET_STAGGERED"),
        inputs=inputs,
        session_directory=tmp_path / "original",
    )
    replayed = tls.collect_tls_sv01_session(
        server._TraceReplayPort(original.trace_bytes),
        inputs=inputs,
        session_directory=tmp_path / "replayed",
    )
    assert replayed.gate_status == "PASS"
    assert replayed.trace_bytes == original.trace_bytes
    assert replayed.artifact_bytes == original.artifact_bytes
    assert replayed.physical_preimage_bytes == original.physical_preimage_bytes


def test_operator_has_no_sumo_or_traci_import_and_collector_has_no_step_call() -> None:
    root = Path(__file__).resolve().parents[2]
    operator = ast.parse(
        (root / "scripts/sumo/operator_server_tls_sv01_v05.py").read_text(encoding="utf-8")
    )
    collector = ast.parse(
        (root / "scripts/sumo/collect_server_tls_sv01_v05.py").read_text(encoding="utf-8")
    )
    operator_imports = {
        alias.name
        for node in ast.walk(operator)
        if isinstance(node, (ast.Import, ast.ImportFrom))
        for alias in node.names
    }
    assert "traci" not in operator_imports
    assert "sumolib" not in operator_imports
    forbidden_attributes = {
        node.attr
        for node in ast.walk(collector)
        if isinstance(node, ast.Attribute)
        and node.attr in {"simulationStep", "simulation_step", "load"}
    }
    assert forbidden_attributes == set()


def test_operator_plan_is_zero_step_and_eight_server_processes(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        [
            sys.executable,
            str(root / "scripts/sumo/operator_server_tls_sv01_v05.py"),
            "plan",
            "--runtime-run-dir",
            str(tmp_path / "not-opened"),
        ],
        cwd=root,
        check=True,
        capture_output=True,
    )
    value = json.loads(result.stdout)
    assert value["simulation_step_called"] is False
    assert value["sumo_sessions_per_role"] == 4
    assert value["selected_program_specific_compiles_per_role"] == 2
    assert value["first_step_action"] == "HOLD"


def _verified_role(role_id: str, nonce: str) -> server.VerifiedTLSRoleEvidence:
    matrix = tls.TLSSV01EnvironmentMatrixDecision(
        _canonical({"role_id": role_id}),
        (),
        _validation_seal=tls._SEAL,
    )
    networks = [
        (program_id, hashlib.sha256(f"{role_id}:{program_id}".encode()).hexdigest())
        for program_id in tls.PROGRAM_IDS
    ]
    artifact_digests = [
        hashlib.sha256(f"artifact:{nonce}:{index}".encode()).hexdigest()
        for index in range(4)
    ]
    identities = [f"identity-{nonce}-{index}" for index in range(16)]
    verified = server.VerifiedTLSRoleEvidence(
        hashlib.sha256(f"evidence:{nonce}".encode()).hexdigest(),
        role_id,
        RUN_ID,
        networks,  # type: ignore[arg-type]
        hashlib.sha256(f"input:{nonce}".encode()).hexdigest(),
        matrix,
        artifact_digests,  # type: ignore[arg-type]
        identities,  # type: ignore[arg-type]
        _validation_seal=server._SEAL,
    )
    networks.append(("MUTANT", "0" * 64))
    artifact_digests.append("0" * 64)
    identities.append("identity-mutant")
    return verified


def test_cross_verdict_binds_global_run_and_each_role_input_and_evidence_hash() -> None:
    roles = tuple(
        _verified_role(role_id, str(index))
        for index, role_id in enumerate(server.REQUIRED_ROLES)
    )
    cross = server.aggregate_tls_sv01_cross_environment(roles)
    payload = json.loads(cross.artifact_bytes)
    assert payload["run_id"] == RUN_ID
    assert cross.role_evidences == roles
    for row, verified in zip(payload["role_records"], roles, strict=True):
        assert row["role_id"] == verified.role_id
        assert row["input_bundle_sha256"] == verified.input_bundle_sha256
        assert row["evidence_archive_sha256"] == verified.archive_sha256
        assert len(verified.compiled_network_sha256_by_program) == len(tls.PROGRAM_IDS)
        assert len(verified.session_artifact_sha256) == 4
        assert len(verified.global_identity_values) == 16

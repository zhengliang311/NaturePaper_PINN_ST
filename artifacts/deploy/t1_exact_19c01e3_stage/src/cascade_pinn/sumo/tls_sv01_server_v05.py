"""Independent bundle verification for server-executed TLS-SV01.

The server collector emits raw files only.  This module revalidates the input
and evidence archives, reconstructs a capability-narrow replay port from every
durable TraCI trace, and invokes :mod:`tls_sv01` again locally.  Replay performs
no SUMO or TraCI import and cannot advance traffic-simulation time.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import io
import json
import re
import tarfile
import tempfile
from dataclasses import InitVar, dataclass
from pathlib import Path, PurePosixPath
from types import MappingProxyType, SimpleNamespace
from typing import Any, Mapping, Sequence
from xml.parsers import expat

from . import tls_sv01


DOMAIN_SCOPE = "road_transportation_network_only"
INPUT_SCHEMA_VERSION = "T2-TLS-SV01-SERVER-INPUT-v0.1.0"
EVIDENCE_SCHEMA_VERSION = "T2-TLS-SV01-SERVER-EVIDENCE-v0.2.0"
ROLE_SCHEMA_VERSION = "T2-TLS-SV01-SERVER-ROLE-v0.1.0"
CROSS_ENV_SCHEMA_VERSION = "T2-TLS-SV01-CROSS-ENVIRONMENT-v0.1.0"
PROCESS_SCHEMA_VERSION = "T2-TLS-SV01-SUMO-PROCESS-v0.1.0"
COMPILE_SCHEMA_VERSION = "T2-TLS-SV01-NETCONVERT-COMPILE-v0.2.0"
COMPILED_NETWORK_TRANSFORM_ID = (
    "T2-TLS-SV01-EXACT-TLLOGIC-BLOCK-PERMUTATION-v0.1.0"
)
CONNECT_DIAGNOSTIC_SCHEMA_VERSION = "T2-TRACI-CONNECT-DIAGNOSTICS-v0.1.0"
COMBINED_STDOUT_SCHEMA_VERSION = "T2-SUMO-AND-TRACI-STDOUT-EVIDENCE-v0.1.0"

REFERENCE_ROLE_ID = "GPU1_ISOLATED_SUMO_1_25_REFERENCE"
COMPATIBILITY_ROLE_ID = "GPU2_SYSTEM_SUMO_1_18_COMPATIBILITY"
REQUIRED_ROLES = (REFERENCE_ROLE_ID, COMPATIBILITY_ROLE_ID)

MAX_ARCHIVE_BYTES = 32_000_000
MAX_MEMBER_BYTES = 16_000_000
MAX_MEMBERS = 128
MAX_LOG_BYTES = 2_000_000
_SHA = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_COMMIT = re.compile(r"[0-9a-f]{40}\Z", re.ASCII)
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z", re.ASCII)
_PROCESS_ID = re.compile(
    r"pid-(?P<pid>[1-9][0-9]*)-start-(?P<start_ticks>[1-9][0-9]*)\Z",
    re.ASCII,
)
_SEAL = object()

SOURCE_PATHS = (
    "source/cascade_pinn/__init__.py",
    "source/cascade_pinn/sumo/__init__.py",
    "source/cascade_pinn/sumo/ledger.py",
    "source/cascade_pinn/sumo/mapping.py",
    "source/cascade_pinn/sumo/model.py",
    "source/cascade_pinn/sumo/server_runtime_v05.py",
    "source/cascade_pinn/sumo/server_runtime_attestation_v05.py",
    "source/cascade_pinn/sumo/tls_sv01.py",
    "source/cascade_pinn/sumo/tls_sv01_server_v05.py",
)
NETWORK_INPUT_PATHS = (
    "network/original_two_corridor.nod.xml",
    "network/original_two_corridor.edg.xml",
    "network/original_two_corridor.con.xml",
    "network/original_two_corridor.tll.xml",
    "network/empty.rou.xml",
)
RUNTIME_INPUT_PATHS = (
    "runtime/deployment_manifest.json",
    "runtime/runtime_attestation.json",
    "runtime/runtime_lock.json",
)
INPUT_PAYLOAD_PATHS = tuple(sorted((*SOURCE_PATHS, *NETWORK_INPUT_PATHS, *RUNTIME_INPUT_PATHS)))


class TLSSV01ServerError(ValueError):
    """A server input, evidence archive, or cross-environment relation failed."""


def _canonical_json(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def _sha256(raw: bytes) -> str:
    if type(raw) is not bytes:
        raise TypeError("hash input must be exact bytes")
    return hashlib.sha256(raw).hexdigest()


def _duplicate_guard(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise TLSSV01ServerError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _canonical_object(raw: object, *, name: str, maximum: int = MAX_MEMBER_BYTES) -> dict[str, Any]:
    if type(raw) is not bytes or not 1 <= len(raw) <= maximum:
        raise TLSSV01ServerError(f"{name} is not bounded exact bytes")
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw or not raw.endswith(b"\n"):
        raise TLSSV01ServerError(f"{name} is not canonical UTF-8/LF JSON")
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_duplicate_guard,
            parse_constant=lambda token: (_ for _ in ()).throw(
                TLSSV01ServerError(f"{name} contains {token}")
            ),
        )
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise TLSSV01ServerError(f"{name} is not valid JSON") from error
    if type(value) is not dict or _canonical_json(value) != raw:
        raise TLSSV01ServerError(f"{name} is not a canonical JSON object")
    return value


def _exact_keys(value: object, expected: set[str], *, name: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != expected:
        raise TLSSV01ServerError(f"{name} keys differ")
    return value


def _strict_id(value: object, *, name: str) -> str:
    if type(value) is not str or _ID.fullmatch(value) is None:
        raise TLSSV01ServerError(f"{name} is not a strict identifier")
    return value


def _strict_sha(value: object, *, name: str) -> str:
    if type(value) is not str or _SHA.fullmatch(value) is None:
        raise TLSSV01ServerError(f"{name} is not a SHA-256 digest")
    return value


def _strict_int(value: object, *, name: str, minimum: int = 0) -> int:
    if type(value) is not int or type(value) is bool or value < minimum:
        raise TLSSV01ServerError(f"{name} is not an exact integer in range")
    return value


def _strict_bool(value: object, *, name: str) -> bool:
    if type(value) is not bool:
        raise TLSSV01ServerError(f"{name} is not an exact bool")
    return value


def derive_tls_sv01_session_run_id(
    global_run_id: str,
    role_id: str,
    program_id: str,
    arm_id: str,
) -> str:
    """Derive one cell's run ID from all frozen matrix coordinates."""

    _strict_id(global_run_id, name="global run ID")
    if role_id not in REQUIRED_ROLES:
        raise TLSSV01ServerError("role is outside the two-environment matrix")
    if program_id not in tls_sv01.PROGRAM_IDS:
        raise TLSSV01ServerError("program is outside the frozen TLS programs")
    if arm_id not in {"EVENT", "NO_EVENT"}:
        raise TLSSV01ServerError("arm is outside the frozen paired arms")
    preimage = f"{global_run_id}\0{role_id}\0{program_id}\0{arm_id}".encode("ascii")
    return f"tls-session-{_sha256(preimage)[:32]}"


def derive_tls_sv01_scenario_pair_id(
    global_run_id: str,
    role_id: str,
    program_id: str,
) -> str:
    """Derive the EVENT/NO_EVENT pair ID from its global coordinates."""

    _strict_id(global_run_id, name="global run ID")
    if role_id not in REQUIRED_ROLES:
        raise TLSSV01ServerError("role is outside the two-environment matrix")
    if program_id not in tls_sv01.PROGRAM_IDS:
        raise TLSSV01ServerError("program is outside the frozen TLS programs")
    preimage = f"{global_run_id}\0{role_id}\0{program_id}".encode("ascii")
    return f"tls-pair-{_sha256(preimage)[:32]}"


def _verify_session_coordinates(
    artifact: Mapping[str, Any],
    *,
    global_run_id: str,
    role_id: str,
    program_id: str,
    arm_id: str,
) -> tuple[str, str]:
    session_run_id = _strict_id(artifact.get("run_id"), name="session run ID")
    scenario_pair_id = _strict_id(
        artifact.get("scenario_pair_id"), name="scenario pair ID"
    )
    expected_run_id = derive_tls_sv01_session_run_id(
        global_run_id,
        role_id,
        program_id,
        arm_id,
    )
    expected_pair_id = derive_tls_sv01_scenario_pair_id(
        global_run_id,
        role_id,
        program_id,
    )
    if session_run_id != expected_run_id or scenario_pair_id != expected_pair_id:
        raise TLSSV01ServerError(
            "session run/pair IDs are not derived from the verified global coordinates"
        )
    return session_run_id, scenario_pair_id


def _safe_member_name(value: object) -> str:
    if type(value) is not str or not value or "\\" in value or "\x00" in value:
        raise TLSSV01ServerError("archive member name is unsafe")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise TLSSV01ServerError("archive member path is unsafe")
    if value != path.as_posix() or len(value.encode("utf-8")) > 512:
        raise TLSSV01ServerError("archive member name is not canonical")
    return value


def _validate_ustar_framing(
    raw: bytes,
    members: Sequence[tarfile.TarInfo],
    *,
    name: str,
) -> None:
    block_size = tarfile.BLOCKSIZE
    if len(raw) % block_size != 0 or not members:
        raise TLSSV01ServerError(f"{name} block framing differs")
    cursor = 0
    zero_block = b"\0" * block_size
    for member in members:
        header_end = cursor + block_size
        header = raw[cursor:header_end]
        if (
            len(header) != block_size
            or header == zero_block
            or member.offset != cursor
            or member.offset_data != header_end
            or header[156:157] != tarfile.REGTYPE
            or header[257:263] != b"ustar\0"
            or header[263:265] != b"00"
        ):
            raise TLSSV01ServerError(f"{name} is not an exact USTAR regular-file stream")
        try:
            canonical_header = member.tobuf(
                format=tarfile.USTAR_FORMAT,
                encoding="utf-8",
                errors="strict",
            )
        except (ValueError, UnicodeError, tarfile.TarError) as error:
            raise TLSSV01ServerError(f"{name} member header is not canonical USTAR") from error
        if canonical_header != header:
            raise TLSSV01ServerError(f"{name} member header bytes are not canonical USTAR")
        payload_end = member.offset_data + member.size
        padded_end = member.offset_data + (
            (member.size + block_size - 1) // block_size
        ) * block_size
        if padded_end > len(raw) or any(raw[payload_end:padded_end]):
            raise TLSSV01ServerError(f"{name} member padding differs")
        cursor = padded_end
    end_marker = raw[cursor : cursor + (2 * block_size)]
    trailing = raw[cursor + (2 * block_size) :]
    if (
        len(end_marker) != 2 * block_size
        or end_marker != zero_block * 2
        or any(trailing)
    ):
        raise TLSSV01ServerError(
            f"{name} has a missing double-zero marker or nonzero trailing bytes"
        )


def _read_archive(raw: object, *, name: str) -> dict[str, bytes]:
    if type(raw) is not bytes or not 1 <= len(raw) <= MAX_ARCHIVE_BYTES:
        raise TLSSV01ServerError(f"{name} is not a bounded exact archive")
    result: dict[str, bytes] = {}
    try:
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as archive:
            members = archive.getmembers()
            if not 1 <= len(members) <= MAX_MEMBERS:
                raise TLSSV01ServerError(f"{name} member count is outside bounds")
            _validate_ustar_framing(raw, members, name=name)
            if archive.pax_headers != {}:
                raise TLSSV01ServerError(f"{name} has global extension metadata")
            for member in members:
                member_name = _safe_member_name(member.name)
                if (
                    not member.isfile()
                    or member.type != tarfile.REGTYPE
                    or member.issym()
                    or member.islnk()
                    or member_name in result
                    or not 0 <= member.size <= MAX_MEMBER_BYTES
                    or member.uid != 0
                    or member.gid != 0
                    or member.mode != 0o600
                    or member.mtime != 0
                    or member.uname != ""
                    or member.gname != ""
                    or member.linkname != ""
                    or member.devmajor != 0
                    or member.devminor != 0
                    or member.pax_headers != {}
                ):
                    raise TLSSV01ServerError(f"{name} member metadata differs")
                stream = archive.extractfile(member)
                if stream is None:
                    raise TLSSV01ServerError(f"{name} member cannot be read")
                payload = stream.read(MAX_MEMBER_BYTES + 1)
                if len(payload) != member.size:
                    raise TLSSV01ServerError(f"{name} member size differs")
                result[member_name] = payload
    except (tarfile.TarError, OSError) as error:
        raise TLSSV01ServerError(f"{name} cannot be parsed") from error
    return result


def _file_records(files: Mapping[str, bytes]) -> list[dict[str, object]]:
    return [
        {"byte_count": len(files[path]), "path": path, "sha256": _sha256(files[path])}
        for path in sorted(files)
    ]


def selected_program_tls_input_bytes(raw: bytes, selected_program_id: str) -> bytes:
    """Move the selected program after the other program for every TLS.

    SUMO initializes the last loaded program.  TraCI ``setProgram`` preserves
    the current phase index, so the selected program must already be active at
    time zero before the explicit idempotent setup call.  This byte transform
    is intentionally strict and retains every original line verbatim.
    """

    if selected_program_id not in tls_sv01.PROGRAM_IDS:
        raise TLSSV01ServerError("selected program is outside the frozen programs")
    if type(raw) is not bytes or raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw:
        raise TLSSV01ServerError("TLS input is not canonical exact bytes")
    try:
        lines = raw.decode("utf-8", errors="strict").splitlines(keepends=True)
    except UnicodeDecodeError as error:
        raise TLSSV01ServerError("TLS input is not UTF-8") from error
    if not lines or not all(line.endswith("\n") for line in lines):
        raise TLSSV01ServerError("TLS input line endings differ")
    blocks: dict[tuple[str, str], list[str]] = {}
    prefix: list[str] = []
    suffix: list[str] = []
    index = 0
    while index < len(lines) and "<tlLogic " not in lines[index]:
        prefix.append(lines[index])
        index += 1
    while index < len(lines) and "<tlLogic " in lines[index]:
        start = lines[index]
        tls_match = re.search(r' id="([^"]+)"', start)
        program_match = re.search(r' programID="([^"]+)"', start)
        if tls_match is None or program_match is None:
            raise TLSSV01ServerError("TLS logic header differs")
        block = [start]
        index += 1
        while index < len(lines):
            block.append(lines[index])
            if "</tlLogic>" in lines[index]:
                index += 1
                break
            index += 1
        else:
            raise TLSSV01ServerError("TLS logic block is unterminated")
        key = (tls_match.group(1), program_match.group(1))
        if key in blocks:
            raise TLSSV01ServerError("TLS logic block is duplicated")
        blocks[key] = block
    suffix.extend(lines[index:])
    expected = {
        (tls_id, program_id)
        for tls_id in tls_sv01.TLS_IDS
        for program_id in tls_sv01.PROGRAM_IDS
    }
    if set(blocks) != expected:
        raise TLSSV01ServerError("TLS logic block universe differs")
    other = next(
        item for item in tls_sv01.PROGRAM_IDS if item != selected_program_id
    )
    ordered = [*prefix]
    for program_id in (other, selected_program_id):
        for tls_id in tls_sv01.TLS_IDS:
            ordered.extend(blocks[(tls_id, program_id)])
    ordered.extend(suffix)
    return "".join(ordered).encode("utf-8")


def _compiled_tls_block_spans(
    raw: bytes,
) -> list[tuple[int, int, tuple[str, str]]]:
    parser = expat.ParserCreate()
    spans: list[tuple[int, int, tuple[str, str]]] = []
    depth = 0
    active: tuple[int, tuple[str, str]] | None = None

    def start(name: str, attributes: dict[str, str]) -> None:
        nonlocal active, depth
        if name == "tlLogic":
            if depth != 1 or active is not None:
                raise TLSSV01ServerError("compiled TLS element is not a direct child")
            tls_id = attributes.get("id")
            program_id = attributes.get("programID")
            if type(tls_id) is not str or type(program_id) is not str:
                raise TLSSV01ServerError("compiled TLS identity is absent")
            active = (parser.CurrentByteIndex, (tls_id, program_id))
        depth += 1

    def end(name: str) -> None:
        nonlocal active, depth
        depth -= 1
        if name != "tlLogic":
            return
        if depth != 1 or active is None:
            raise TLSSV01ServerError("compiled TLS element framing differs")
        closing_start = parser.CurrentByteIndex
        closing_end = raw.find(b">", closing_start)
        if closing_end < closing_start:
            raise TLSSV01ServerError("compiled TLS closing tag is absent")
        spans.append((active[0], closing_end + 1, active[1]))
        active = None

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    try:
        parser.Parse(raw, True)
    except expat.ExpatError as error:
        raise TLSSV01ServerError("compiled network is not canonical XML") from error
    if depth != 0 or active is not None:
        raise TLSSV01ServerError("compiled TLS element framing differs")
    return spans


def selected_program_compiled_network_bytes(
    raw: bytes, selected_program_id: str
) -> bytes:
    """Select the initial program by permuting only direct-child TLS elements.

    ``netconvert`` is authoritative for every byte in the native network but it
    does not promise to retain the input ``.tll.xml`` block order.  SUMO uses
    the last loaded program as the initial program.  Expat byte offsets bind
    each moved span to the actual direct-child XML element, so comments or
    alternate legal tag formatting cannot substitute a lookalike block.
    """

    if selected_program_id not in tls_sv01.PROGRAM_IDS:
        raise TLSSV01ServerError("selected program is outside the frozen programs")
    if (
        type(raw) is not bytes
        or raw.startswith(b"\xef\xbb\xbf")
        or b"\r" in raw
        or not raw.endswith(b"\n")
        or b"<!DOCTYPE" in raw
        or b"<!ENTITY" in raw
    ):
        raise TLSSV01ServerError("compiled network is not canonical exact bytes")
    try:
        raw.decode("utf-8", errors="strict")
        tls_sv01._compiled_tls_projection(raw)
    except (UnicodeDecodeError, tls_sv01.TLSSV01Error) as error:
        raise TLSSV01ServerError("compiled network semantics differ") from error

    expected = {
        (tls_id, program_id)
        for tls_id in tls_sv01.TLS_IDS
        for program_id in tls_sv01.PROGRAM_IDS
    }
    spans = _compiled_tls_block_spans(raw)
    keys = [key for _, _, key in spans]
    if len(keys) != len(expected) or set(keys) != expected:
        raise TLSSV01ServerError("compiled TLS ID/program universe differs")
    for before, after in zip(spans, spans[1:]):
        if raw[before[1] : after[0]].strip():
            raise TLSSV01ServerError("compiled TLS blocks are not one contiguous region")
    blocks = {key: raw[start:end] for start, end, key in spans}

    other = next(
        item for item in tls_sv01.PROGRAM_IDS if item != selected_program_id
    )
    desired = [
        (tls_id, program_id)
        for program_id in (other, selected_program_id)
        for tls_id in tls_sv01.TLS_IDS
    ]
    pieces: list[bytes] = []
    cursor = 0
    for (start, end, _), key in zip(spans, desired):
        pieces.append(raw[cursor:start])
        pieces.append(blocks[key])
        cursor = end
    pieces.append(raw[cursor:])
    result = b"".join(pieces)
    if len(result) != len(raw):
        raise AssertionError("exact TLS block permutation changed the byte count")
    return result


def _verify_records(value: object, files: Mapping[str, bytes], *, name: str) -> None:
    if type(value) is not list or value != _file_records(files):
        raise TLSSV01ServerError(f"{name} file records differ")


def _verify_exact_object_bytes(
    raw: object, expected: Mapping[str, object], *, name: str
) -> None:
    expected_dict = dict(expected)
    _exact_keys(
        _canonical_object(raw, name=name),
        set(expected_dict),
        name=name,
    )
    if raw != _canonical_json(expected_dict):
        raise TLSSV01ServerError(f"{name} differs")


def _strict_binary_observation(
    value: object,
    *,
    name: str,
    maximum: int = MAX_LOG_BYTES,
) -> bytes:
    observation = _exact_keys(
        value,
        {"base64", "byte_count", "sha256"},
        name=name,
    )
    encoded = observation.get("base64")
    if type(encoded) is not str or not encoded.isascii():
        raise TLSSV01ServerError(f"{name} base64 is not exact ASCII text")
    try:
        raw = base64.b64decode(encoded.encode("ascii"), validate=True)
    except (ValueError, binascii.Error) as error:
        raise TLSSV01ServerError(f"{name} base64 is invalid") from error
    if (
        len(raw) > maximum
        or base64.b64encode(raw).decode("ascii") != encoded
        or _strict_int(observation.get("byte_count"), name=f"{name} byte count")
        != len(raw)
        or _strict_sha(observation.get("sha256"), name=f"{name} digest")
        != _sha256(raw)
    ):
        raise TLSSV01ServerError(f"{name} binary observation differs")
    return raw


def _verify_combined_stdout_evidence(raw: bytes, *, expected_pid: int) -> tuple[bytes, bytes]:
    combined = _exact_keys(
        _canonical_object(raw, name="combined SUMO/TraCI stdout", maximum=MAX_LOG_BYTES),
        {"schema_version", "sumo_process_stdout", "traci_connect_diagnostics"},
        name="combined SUMO/TraCI stdout",
    )
    if combined.get("schema_version") != COMBINED_STDOUT_SCHEMA_VERSION:
        raise TLSSV01ServerError("combined SUMO/TraCI stdout schema differs")
    sumo_stdout = _strict_binary_observation(
        combined.get("sumo_process_stdout"),
        name="SUMO process stdout",
    )
    diagnostics_raw = _strict_binary_observation(
        combined.get("traci_connect_diagnostics"),
        name="TraCI connect diagnostics bytes",
    )
    diagnostics = _exact_keys(
        _canonical_object(
            diagnostics_raw,
            name="TraCI connect diagnostics",
            maximum=MAX_LOG_BYTES,
        ),
        {
            "connection_succeeded",
            "owned_process_pid",
            "proc_argument_bound",
            "retry_stderr",
            "retry_stdout",
            "schema_version",
        },
        name="TraCI connect diagnostics",
    )
    if diagnostics.get("schema_version") != CONNECT_DIAGNOSTIC_SCHEMA_VERSION:
        raise TLSSV01ServerError("TraCI connect diagnostics schema differs")
    if (
        _strict_bool(
            diagnostics.get("connection_succeeded"),
            name="TraCI connection_succeeded",
        )
        is not True
        or _strict_bool(
            diagnostics.get("proc_argument_bound"),
            name="TraCI proc_argument_bound",
        )
        is not True
        or _strict_int(
            diagnostics.get("owned_process_pid"),
            name="TraCI owned process PID",
            minimum=1,
        )
        != expected_pid
    ):
        raise TLSSV01ServerError("TraCI connection/process binding differs")
    _strict_binary_observation(
        diagnostics.get("retry_stdout"),
        name="TraCI retry stdout",
    )
    _strict_binary_observation(
        diagnostics.get("retry_stderr"),
        name="TraCI retry stderr",
    )
    return sumo_stdout, diagnostics_raw


@dataclass(frozen=True, slots=True)
class VerifiedTLSInputBundle:
    archive_sha256: str
    collector_source_sha256: str
    role_id: str
    run_id: str
    source_commit: str
    files: Mapping[str, bytes]
    _validation_seal: InitVar[object] = None

    def __post_init__(self, _validation_seal: object) -> None:
        if _validation_seal is not _SEAL:
            raise TypeError("TLS input bundle is verifier-issued only")
        immutable_files: dict[str, bytes] = {}
        for path, raw in self.files.items():
            if type(path) is not str or type(raw) is not bytes:
                raise TypeError("verified TLS input files must be exact path/byte pairs")
            immutable_files[path] = raw
        object.__setattr__(self, "files", MappingProxyType(immutable_files))


def verify_tls_sv01_input_bundle_bytes(
    archive_raw: bytes,
    *,
    expected_collector_sha256: str,
    expected_role_id: str,
    expected_run_id: str,
    expected_source_commit: str,
    expected_source_sha256: Mapping[str, str],
) -> VerifiedTLSInputBundle:
    """Verify the closed source/runtime/network input archive."""

    _strict_sha(expected_collector_sha256, name="expected collector digest")
    if expected_role_id not in REQUIRED_ROLES:
        raise TLSSV01ServerError("expected role is outside the two-environment matrix")
    _strict_id(expected_run_id, name="expected run ID")
    if type(expected_source_commit) is not str or _COMMIT.fullmatch(expected_source_commit) is None:
        raise TLSSV01ServerError("expected source commit is invalid")
    files = _read_archive(archive_raw, name="TLS-SV01 input archive")
    manifest_raw = files.pop("input_manifest.json", None)
    if manifest_raw is None or set(files) != set(INPUT_PAYLOAD_PATHS):
        raise TLSSV01ServerError("TLS-SV01 input archive member universe differs")
    manifest = _exact_keys(
        _canonical_object(manifest_raw, name="input manifest"),
        {
            "collector_source_sha256",
            "domain_scope",
            "file_records",
            "launch_contract_sha256",
            "manifest_payload_sha256",
            "role_id",
            "run_id",
            "runtime_attestation_sha256",
            "runtime_deployment_manifest_sha256",
            "runtime_lock_sha256",
            "schema_version",
            "source_commit",
        },
        name="input manifest",
    )
    supplied_payload_sha = _strict_sha(
        manifest.pop("manifest_payload_sha256"), name="input manifest payload digest"
    )
    if _sha256(_canonical_json(manifest)) != supplied_payload_sha:
        raise TLSSV01ServerError("input manifest payload digest differs")
    expected_scalars = {
        "collector_source_sha256": expected_collector_sha256,
        "domain_scope": DOMAIN_SCOPE,
        "launch_contract_sha256": tls_sv01.FROZEN_LAUNCH_CONTRACT_SHA256,
        "role_id": expected_role_id,
        "run_id": expected_run_id,
        "runtime_attestation_sha256": _sha256(files["runtime/runtime_attestation.json"]),
        "runtime_deployment_manifest_sha256": _sha256(
            files["runtime/deployment_manifest.json"]
        ),
        "runtime_lock_sha256": _sha256(files["runtime/runtime_lock.json"]),
        "schema_version": INPUT_SCHEMA_VERSION,
        "source_commit": expected_source_commit,
    }
    for key, expected in expected_scalars.items():
        if manifest.get(key) != expected:
            raise TLSSV01ServerError(f"input manifest {key} differs")
    _verify_records(manifest.get("file_records"), files, name="input manifest")
    if set(expected_source_sha256) != set(SOURCE_PATHS):
        raise TLSSV01ServerError("expected source digest universe differs")
    for path in SOURCE_PATHS:
        if _strict_sha(expected_source_sha256[path], name=f"expected {path} digest") != _sha256(
            files[path]
        ):
            raise TLSSV01ServerError(f"input source bytes differ for {path}")
    if files["network/empty.rou.xml"] != (
        b'<?xml version="1.0" encoding="UTF-8"?>\n<routes/>\n'
    ):
        raise TLSSV01ServerError("empty-route bytes differ")
    deployment = _canonical_object(
        files["runtime/deployment_manifest.json"], name="runtime deployment manifest"
    )
    if deployment.get("git_commit") != expected_source_commit:
        raise TLSSV01ServerError("runtime deployment is not bound to the source commit")
    deployment_run_id = _strict_id(
        deployment.get("run_id"), name="runtime deployment run ID"
    )
    verified_runtime = tls_sv01.verify_server_runtime_attestation_bytes(
        files["runtime/runtime_lock.json"],
        files["runtime/runtime_attestation.json"],
    )
    required_gate_statuses = tuple(
        (gate_id, "PASS") for gate_id in tls_sv01.REQUIRED_RUNTIME_GATES
    )
    if (
        not verified_runtime.is_server_capture
        or verified_runtime.role_id != expected_role_id
        or verified_runtime.run_id != deployment_run_id
        or verified_runtime.gate_statuses != required_gate_statuses
    ):
        raise TLSSV01ServerError("runtime attestation role/run/server/gate status differs")
    return VerifiedTLSInputBundle(
        _sha256(archive_raw),
        expected_collector_sha256,
        expected_role_id,
        expected_run_id,
        expected_source_commit,
        files,
        _validation_seal=_SEAL,
    )


def _trace_rows(raw: bytes) -> list[dict[str, Any]]:
    tls_sv01._verify_trace_bytes(raw)
    rows: list[dict[str, Any]] = []
    for index, line in enumerate(raw.splitlines(keepends=True)):
        rows.append(tls_sv01._parse_canonical_object(line, name=f"trace row {index}"))
    if len(rows) != tls_sv01.SUCCESS_TRACE_RECORD_COUNT:
        raise TLSSV01ServerError("successful session trace record count differs")
    return rows


class _TraceReplayPort:
    """Capability-narrow deterministic replay of one successful raw trace."""

    __slots__ = ("_calls", "_index")

    def __init__(self, trace_raw: bytes) -> None:
        rows = _trace_rows(trace_raw)
        calls: list[tuple[dict[str, Any], dict[str, Any]]] = []
        for index in range(0, len(rows), 2):
            intent = rows[index]
            receipt = rows[index + 1]
            if (
                intent.get("record_type") != "CALL_INTENT"
                or receipt.get("record_type") != "CALL_RECEIPT"
                or receipt.get("outcome") != "SUCCESS"
                or receipt.get("operation_id") != intent.get("operation_id")
                or receipt.get("traci_method") != intent.get("traci_method")
            ):
                raise TLSSV01ServerError("trace is not an all-success intent/receipt sequence")
            calls.append((intent, receipt))
        self._calls = calls
        self._index = 0

    def _take(self, method: str, arguments: dict[str, str]) -> object:
        if self._index >= len(self._calls):
            raise TLSSV01ServerError("replay exhausted its trace")
        intent, receipt = self._calls[self._index]
        self._index += 1
        if intent.get("traci_method") != method or intent.get("arguments") != arguments:
            raise TLSSV01ServerError("replay operation order/arguments differ")
        return receipt.get("return_value")

    @staticmethod
    def _binary64(value: object, *, name: str) -> float:
        if type(value) is not dict or set(value) not in (
            {"binary64_hex", "milliseconds"},
            {"absolute_ms_from_simulation_start", "binary64_hex"},
        ):
            raise TLSSV01ServerError(f"{name} binary64 payload differs")
        text = value.get("binary64_hex")
        if type(text) is not str:
            raise TLSSV01ServerError(f"{name} binary64 text is absent")
        try:
            return float.fromhex(text)
        except ValueError as error:
            raise TLSSV01ServerError(f"{name} binary64 text is invalid") from error

    def get_time(self) -> float:
        value = self._take("traci.simulation.getTime", {})
        return self._binary64(value, name="simulation time")

    def get_tls_ids(self) -> tuple[str, ...]:
        value = self._take("traci.trafficlight.getIDList", {})
        if type(value) is not list or any(type(item) is not str for item in value):
            raise TLSSV01ServerError("replayed TLS ID list differs")
        return tuple(value)

    def get_all_program_logics(self, tls_id: str) -> object:
        value = self._take(
            "traci.trafficlight.getAllProgramLogics", {"tls_id": tls_id}
        )
        if type(value) is not list:
            raise TLSSV01ServerError("replayed program logic list differs")
        logics = []
        for row in value:
            if type(row) is not dict or set(row) != {
                "logic_type",
                "phases",
                "program_id",
                "reported_current_phase_index",
                "tls_id",
            }:
                raise TLSSV01ServerError("replayed program logic row differs")
            phases_value = row["phases"]
            if type(phases_value) is not list:
                raise TLSSV01ServerError("replayed phase list differs")
            phases = []
            for phase in phases_value:
                if type(phase) is not dict or set(phase) != {
                    "duration_ms",
                    "phase_index",
                    "phase_name",
                    "state",
                }:
                    raise TLSSV01ServerError("replayed phase row differs")
                duration_ms = _strict_int(
                    phase["duration_ms"], name="replayed phase duration", minimum=1
                )
                phases.append(
                    SimpleNamespace(
                        duration=duration_ms / 1000.0,
                        state=phase["state"],
                        name=phase["phase_name"],
                        next=(),
                    )
                )
            logics.append(
                SimpleNamespace(
                    programID=row["program_id"],
                    type=row["logic_type"],
                    currentPhaseIndex=row["reported_current_phase_index"],
                    phases=phases,
                    subParameter={},
                )
            )
        return tuple(logics)

    def set_program(self, tls_id: str, program_id: str) -> None:
        value = self._take(
            "traci.trafficlight.setProgram",
            {"tls_id": tls_id, "program_id": program_id},
        )
        if value is not None:
            raise TLSSV01ServerError("replayed setProgram return differs")

    def get_program(self, tls_id: str) -> str:
        value = self._take("traci.trafficlight.getProgram", {"tls_id": tls_id})
        if type(value) is not str:
            raise TLSSV01ServerError("replayed program return differs")
        return value

    def get_phase(self, tls_id: str) -> int:
        value = self._take("traci.trafficlight.getPhase", {"tls_id": tls_id})
        if type(value) is not int or type(value) is bool:
            raise TLSSV01ServerError("replayed phase return differs")
        return value

    def get_state(self, tls_id: str) -> str:
        value = self._take(
            "traci.trafficlight.getRedYellowGreenState", {"tls_id": tls_id}
        )
        if type(value) is not str:
            raise TLSSV01ServerError("replayed state return differs")
        return value

    def get_next_switch(self, tls_id: str) -> float:
        value = self._take("traci.trafficlight.getNextSwitch", {"tls_id": tls_id})
        return self._binary64(value, name="next switch")

    def close(self) -> None:
        value = self._take("traci.close", {})
        if value is not None or self._index != len(self._calls):
            raise TLSSV01ServerError("replayed close/trace exhaustion differs")


def _session_paths(cell: str) -> dict[str, str]:
    base = f"sessions/{cell}"
    return {
        "artifact": f"{base}/tls_sv01_session.json",
        "command": f"{base}/sumo_command.json",
        "connection": f"{base}/connection_receipt.json",
        "launch": f"{base}/launch_receipt.json",
        "physical": f"{base}/physical_preimage.json",
        "process": f"{base}/process_receipt.json",
        "stderr": f"{base}/sumo_stderr.bin",
        "stdout": f"{base}/sumo_stdout.bin",
        "trace": f"{base}/tls_sv01_trace.jsonl",
    }


def _verify_process_receipt(
    raw: bytes,
    *,
    role_id: str,
    run_id: str,
    program_id: str,
    arm_id: str,
    artifact: Mapping[str, Any],
    files: Mapping[str, bytes],
    paths: Mapping[str, str],
) -> None:
    value = _exact_keys(
        _canonical_object(raw, name="SUMO process receipt"),
        {
            "arm_id",
            "close_completed",
            "command_sha256",
            "connection_id",
            "domain_scope",
            "environment_role_id",
            "launch_id",
            "process_id",
            "process_return_code",
            "process_start_ticks",
            "program_id",
            "research_execution_authorized",
            "run_id",
            "schema_version",
            "session_id",
            "simulation_step_called",
            "stderr_byte_count",
            "stderr_sha256",
            "stdout_byte_count",
            "stdout_sha256",
            "traffic_process_started",
            "traci_connected",
            "traci_load_called",
        },
        name="SUMO process receipt",
    )
    expected = {
        "arm_id": arm_id,
        "close_completed": True,
        "domain_scope": DOMAIN_SCOPE,
        "environment_role_id": role_id,
        "process_return_code": 0,
        "program_id": program_id,
        "research_execution_authorized": False,
        "run_id": run_id,
        "schema_version": PROCESS_SCHEMA_VERSION,
        "simulation_step_called": False,
        "traffic_process_started": True,
        "traci_connected": True,
        "traci_load_called": False,
    }
    for key, expected_value in expected.items():
        if value.get(key) != expected_value:
            raise TLSSV01ServerError(f"process receipt {key} differs")
    identity = _exact_keys(
        artifact.get("identity"),
        {"capture_id", "connection_id", "launch_id", "process_id", "session_id"},
        name="session artifact identity",
    )
    for key in ("connection_id", "launch_id", "session_id"):
        _strict_id(value.get(key), name=f"process {key}")
        if value[key] != identity.get(key):
            raise TLSSV01ServerError(f"process receipt {key} binding differs")
    start_ticks = _strict_int(
        value.get("process_start_ticks"), name="process start ticks", minimum=1
    )
    process_id = value.get("process_id")
    if type(process_id) is not str:
        raise TLSSV01ServerError("process ID is not an exact string")
    process_match = _PROCESS_ID.fullmatch(process_id)
    if process_match is None:
        raise TLSSV01ServerError("process ID does not encode a strict PID/start-tick pair")
    process_pid = _strict_int(
        int(process_match.group("pid")), name="process PID", minimum=1
    )
    encoded_start_ticks = _strict_int(
        int(process_match.group("start_ticks")),
        name="encoded process start ticks",
        minimum=1,
    )
    if encoded_start_ticks != start_ticks or process_id != identity.get("process_id"):
        raise TLSSV01ServerError("process ID/start-tick binding differs")
    command = _exact_keys(
        _canonical_object(files[paths["command"]], name="SUMO command receipt"),
        {
            "begin_ms",
            "client_count",
            "frozen_option_tokens",
            "program_id",
            "schema_version",
            "simulation_step_budget",
            "step_length_ms",
            "traci_load_budget",
            "xml_validation_mode",
        },
        name="SUMO command receipt",
    )
    launch_contract = tls_sv01._parse_canonical_object(
        tls_sv01.FROZEN_LAUNCH_CONTRACT_BYTES,
        name="frozen launch contract",
    )
    for key in (
        "begin_ms",
        "client_count",
        "simulation_step_budget",
        "step_length_ms",
        "traci_load_budget",
    ):
        observed = _strict_int(command.get(key), name=f"SUMO command {key}")
        expected_command_value = launch_contract[key]
        if type(expected_command_value) is not int or observed != expected_command_value:
            raise TLSSV01ServerError(f"SUMO command {key} differs")
    frozen_option_tokens = command.get("frozen_option_tokens")
    if (
        type(frozen_option_tokens) is not list
        or any(type(token) is not str for token in frozen_option_tokens)
        or frozen_option_tokens != launch_contract["sumo_option_tokens"]
    ):
        raise TLSSV01ServerError("SUMO command frozen option tokens differ")
    if (
        value.get("command_sha256") != _sha256(files[paths["command"]])
        or command.get("schema_version") != "T2-TLS-SV01-SUMO-COMMAND-v0.1.0"
        or command.get("program_id") != program_id
        or command.get("xml_validation_mode") != "local"
    ):
        raise TLSSV01ServerError("SUMO command receipt differs")
    for stream in ("stdout", "stderr"):
        stream_raw = files[paths[stream]]
        if len(stream_raw) > MAX_LOG_BYTES:
            raise TLSSV01ServerError(f"SUMO {stream} exceeds its bound")
        if (
            value.get(f"{stream}_byte_count") != len(stream_raw)
            or value.get(f"{stream}_sha256") != _sha256(stream_raw)
        ):
            raise TLSSV01ServerError(f"SUMO {stream} binding differs")
    if files[paths["stderr"]] != b"":
        raise TLSSV01ServerError("SUMO stderr must be exact empty bytes")
    _verify_combined_stdout_evidence(
        files[paths["stdout"]],
        expected_pid=process_pid,
    )


@dataclass(frozen=True, slots=True)
class VerifiedTLSRoleEvidence:
    archive_sha256: str
    role_id: str
    run_id: str
    compiled_network_sha256_by_program: tuple[tuple[str, str], ...]
    input_bundle_sha256: str
    matrix_decision: tls_sv01.TLSSV01EnvironmentMatrixDecision
    session_artifact_sha256: tuple[str, ...]
    global_identity_values: tuple[str, ...]
    _validation_seal: InitVar[object] = None

    def __post_init__(self, _validation_seal: object) -> None:
        if _validation_seal is not _SEAL:
            raise TypeError("TLS role evidence is verifier-issued only")
        object.__setattr__(
            self,
            "compiled_network_sha256_by_program",
            tuple(tuple(row) for row in self.compiled_network_sha256_by_program),
        )
        object.__setattr__(self, "session_artifact_sha256", tuple(self.session_artifact_sha256))
        object.__setattr__(self, "global_identity_values", tuple(self.global_identity_values))

    @property
    def status(self) -> str:
        return "PASS"

    @property
    def research_execution_authorized(self) -> bool:
        return False

    @property
    def first_step_action(self) -> str:
        return "HOLD"


def verify_tls_sv01_role_evidence_bytes(
    evidence_archive_raw: bytes,
    input_bundle: VerifiedTLSInputBundle,
) -> VerifiedTLSRoleEvidence:
    """Replay and byte-compare all four independent server sessions."""

    if type(input_bundle) is not VerifiedTLSInputBundle:
        raise TypeError("input_bundle must be verifier-issued evidence")
    files = _read_archive(evidence_archive_raw, name="TLS-SV01 evidence archive")
    manifest_raw = files.pop("evidence_manifest.json", None)
    if manifest_raw is None:
        raise TLSSV01ServerError("evidence archive lacks its manifest")
    manifest = _exact_keys(
        _canonical_object(manifest_raw, name="evidence manifest"),
        {
            "compiled_network_sha256_by_program",
            "domain_scope",
            "file_records",
            "input_bundle_sha256",
            "manifest_payload_sha256",
            "research_execution_authorized",
            "role_id",
            "run_id",
            "schema_version",
            "session_cells",
            "simulation_step_called",
            "source_commit",
        },
        name="evidence manifest",
    )
    supplied = _strict_sha(
        manifest.pop("manifest_payload_sha256"), name="evidence manifest payload digest"
    )
    if _sha256(_canonical_json(manifest)) != supplied:
        raise TLSSV01ServerError("evidence manifest payload digest differs")
    expected_cells = [
        f"{program_id}--{arm_id}"
        for program_id in tls_sv01.PROGRAM_IDS
        for arm_id in ("EVENT", "NO_EVENT")
    ]
    expected_scalars = {
        "domain_scope": DOMAIN_SCOPE,
        "input_bundle_sha256": input_bundle.archive_sha256,
        "research_execution_authorized": False,
        "role_id": input_bundle.role_id,
        "run_id": input_bundle.run_id,
        "schema_version": EVIDENCE_SCHEMA_VERSION,
        "session_cells": expected_cells,
        "simulation_step_called": False,
        "source_commit": input_bundle.source_commit,
    }
    for key, expected in expected_scalars.items():
        if manifest.get(key) != expected:
            raise TLSSV01ServerError(f"evidence manifest {key} differs")
    _verify_records(manifest.get("file_records"), files, name="evidence manifest")
    networks: dict[str, bytes] = {}
    network_digests: dict[str, str] = {}
    for program_id in tls_sv01.PROGRAM_IDS:
        base = f"compile/{program_id}"
        native_network_raw = files.get(f"{base}/netconvert_native.net.xml")
        network_raw = files.get(f"{base}/original_two_corridor.net.xml")
        if type(native_network_raw) is not bytes or type(network_raw) is not bytes:
            raise TLSSV01ServerError(
                f"native/launch compiled network is absent for {program_id}"
            )
        try:
            tls_sv01._compiled_tls_projection(native_network_raw)
            tls_sv01._compiled_tls_projection(network_raw)
        except tls_sv01.TLSSV01Error as error:
            raise TLSSV01ServerError(
                f"native/launch compiled network differs for {program_id}"
            ) from error
        expected_launch = selected_program_compiled_network_bytes(
            native_network_raw, program_id
        )
        if (
            network_raw != expected_launch
            or selected_program_compiled_network_bytes(network_raw, program_id)
            != network_raw
        ):
            raise TLSSV01ServerError(
                f"launch network exact TLS permutation differs for {program_id}"
            )
        networks[program_id] = network_raw
        network_digests[program_id] = _sha256(network_raw)
        effective_tls = files.get(f"{base}/selected_program.tll.xml")
        expected_tls = selected_program_tls_input_bytes(
            input_bundle.files["network/original_two_corridor.tll.xml"],
            program_id,
        )
        if effective_tls != expected_tls:
            raise TLSSV01ServerError(f"selected TLS compiler input differs for {program_id}")
        _verify_exact_object_bytes(
            files.get(f"{base}/compile_receipt.json"),
            {
                "launch_network_sha256": network_digests[program_id],
                "native_network_sha256": _sha256(native_network_raw),
                "network_transform_id": COMPILED_NETWORK_TRANSFORM_ID,
                "program_id": program_id,
                "return_code": 0,
                "schema_version": COMPILE_SCHEMA_VERSION,
                "selected_tls_input_sha256": _sha256(expected_tls),
                "simulation_step_called": False,
                "stderr_sha256": _sha256(
                    files.get(f"{base}/netconvert_stderr.bin", b"")
                ),
                "stdout_sha256": _sha256(
                    files.get(f"{base}/netconvert_stdout.bin", b"")
                ),
                "xml_validation_mode": "local",
            },
            name=f"{program_id} compile receipt",
        )
    if manifest.get("compiled_network_sha256_by_program") != network_digests:
        raise TLSSV01ServerError("compiled network manifest bindings differ")
    role_receipt = _exact_keys(
        _canonical_object(files.get("role_receipt.json"), name="role receipt"),
        {
            "compiled_network_sha256_by_program",
            "first_step_action",
            "matrix_artifact_sha256",
            "research_execution_authorized",
            "role_id",
            "run_id",
            "schema_version",
            "session_cells",
            "status",
            "traci_origin",
        },
        name="role receipt",
    )
    if (
        role_receipt.get("schema_version") != ROLE_SCHEMA_VERSION
        or role_receipt.get("status") != "PASS"
        or role_receipt.get("research_execution_authorized") is not False
        or role_receipt.get("first_step_action") != "HOLD"
        or role_receipt.get("role_id") != input_bundle.role_id
        or role_receipt.get("run_id") != input_bundle.run_id
        or role_receipt.get("compiled_network_sha256_by_program") != network_digests
        or role_receipt.get("session_cells") != expected_cells
    ):
        raise TLSSV01ServerError("role receipt differs")
    traci_origin = _exact_keys(
        role_receipt.get("traci_origin"),
        {"byte_count", "realpath", "sha256"},
        name="role TraCI origin",
    )
    runtime_value = _canonical_object(
        input_bundle.files["runtime/runtime_attestation.json"],
        name="runtime attestation",
    )
    import_rows = runtime_value.get("import_evidence")
    if type(import_rows) is not list:
        raise TLSSV01ServerError("runtime import evidence is absent")
    traci_rows = [
        row for row in import_rows if type(row) is dict and row.get("module") == "traci"
    ]
    if len(traci_rows) != 1 or traci_origin != {
        "byte_count": traci_rows[0].get("origin_byte_count"),
        "realpath": traci_rows[0].get("origin_realpath"),
        "sha256": traci_rows[0].get("origin_sha256"),
    }:
        raise TLSSV01ServerError("role TraCI origin differs from runtime attestation")

    runtime_lock = input_bundle.files["runtime/runtime_lock.json"]
    runtime_attestation = input_bundle.files["runtime/runtime_attestation.json"]
    empty_route = input_bundle.files["network/empty.rou.xml"]
    evidences: list[tls_sv01.TLSSV01SessionEvidence] = []
    artifact_digests: list[str] = []
    global_identity_values: list[str] = []
    seen_run_ids: set[str] = set()
    for cell in expected_cells:
        program_id, arm_id = cell.split("--", 1)
        paths = _session_paths(cell)
        if not set(paths.values()).issubset(files):
            raise TLSSV01ServerError(f"evidence files are incomplete for {cell}")
        artifact_raw = files[paths["artifact"]]
        artifact = _canonical_object(artifact_raw, name=f"{cell} session artifact")
        session_run_id, scenario_pair_id = _verify_session_coordinates(
            artifact,
            global_run_id=input_bundle.run_id,
            role_id=input_bundle.role_id,
            program_id=program_id,
            arm_id=arm_id,
        )
        if session_run_id in seen_run_ids:
            raise TLSSV01ServerError("session run ID is reused")
        seen_run_ids.add(session_run_id)
        if (
            artifact.get("environment_role_id") != input_bundle.role_id
            or artifact.get("selected_program_id") != program_id
            or artifact.get("arm_id") != arm_id
            or artifact.get("gate_status") != "PASS"
        ):
            raise TLSSV01ServerError(f"{cell} session coordinates/status differ")
        physical_raw = files[paths["physical"]]
        launch_raw = files[paths["launch"]]
        connection_raw = files[paths["connection"]]
        inputs = tls_sv01.TLSSV01SessionInputs(
            input_bundle.role_id,
            scenario_pair_id,
            arm_id,
            session_run_id,
            program_id,
            runtime_lock,
            runtime_attestation,
            networks[program_id],
            empty_route,
            tls_sv01.FROZEN_LAUNCH_CONTRACT_BYTES,
            launch_raw,
            connection_raw,
        )
        replay_port = _TraceReplayPort(files[paths["trace"]])
        with tempfile.TemporaryDirectory(prefix="t2-tls-sv01-replay-") as directory:
            replayed = tls_sv01.collect_tls_sv01_session(
                replay_port,
                inputs=inputs,
                session_directory=Path(directory) / "session",
            )
        if (
            replayed.gate_status != "PASS"
            or replayed.artifact_bytes != artifact_raw
            or replayed.trace_bytes != files[paths["trace"]]
            or replayed.physical_preimage_bytes != physical_raw
        ):
            raise TLSSV01ServerError(f"{cell} local trace replay bytes differ")
        _verify_process_receipt(
            files[paths["process"]],
            role_id=input_bundle.role_id,
            run_id=session_run_id,
            program_id=program_id,
            arm_id=arm_id,
            artifact=artifact,
            files=files,
            paths=paths,
        )
        replayed_identity = dict(replayed.identity_ids)
        global_identity_values.extend(
            replayed_identity[name]
            for name in ("capture_id", "connection_id", "launch_id", "session_id")
        )
        evidences.append(replayed)
        artifact_digests.append(_sha256(artifact_raw))
    expected_member_paths = {
        "role_receipt.json",
        *(
            f"compile/{program_id}/{name}"
            for program_id in tls_sv01.PROGRAM_IDS
            for name in (
                "compile_receipt.json",
                "netconvert_native.net.xml",
                "netconvert_stderr.bin",
                "netconvert_stdout.bin",
                "original_two_corridor.net.xml",
                "selected_program.tll.xml",
            )
        ),
        *(path for cell in expected_cells for path in _session_paths(cell).values()),
    }
    if set(files) != expected_member_paths:
        raise TLSSV01ServerError("evidence archive contains unexpected/missing members")
    matrix = tls_sv01.verify_tls_sv01_environment_matrix(evidences)
    if role_receipt.get("matrix_artifact_sha256") != _sha256(matrix.artifact_bytes):
        raise TLSSV01ServerError("role receipt matrix binding differs")
    return VerifiedTLSRoleEvidence(
        _sha256(evidence_archive_raw),
        input_bundle.role_id,
        input_bundle.run_id,
        tuple((program, network_digests[program]) for program in tls_sv01.PROGRAM_IDS),
        input_bundle.archive_sha256,
        matrix,
        tuple(artifact_digests),
        tuple(global_identity_values),
        _validation_seal=_SEAL,
    )


@dataclass(frozen=True, slots=True)
class VerifiedTLSCrossEnvironment:
    artifact_bytes: bytes
    role_evidences: tuple[VerifiedTLSRoleEvidence, ...]
    _validation_seal: InitVar[object] = None

    def __post_init__(self, _validation_seal: object) -> None:
        if _validation_seal is not _SEAL:
            raise TypeError("TLS cross-environment decision is verifier-issued only")
        object.__setattr__(self, "role_evidences", tuple(self.role_evidences))

    @property
    def status(self) -> str:
        return "PASS"

    @property
    def research_execution_authorized(self) -> bool:
        return False

    @property
    def first_step_action(self) -> str:
        return "HOLD"


def aggregate_tls_sv01_cross_environment(
    values: Sequence[VerifiedTLSRoleEvidence],
) -> VerifiedTLSCrossEnvironment:
    """Require one independently replayed matrix in each frozen environment."""

    if type(values) not in {tuple, list} or len(values) != 2:
        raise TLSSV01ServerError("cross-environment evidence must contain two roles")
    by_role: dict[str, VerifiedTLSRoleEvidence] = {}
    for value in values:
        if type(value) is not VerifiedTLSRoleEvidence or value.status != "PASS":
            raise TLSSV01ServerError("cross-environment member is not verified PASS")
        if value.role_id in by_role:
            raise TLSSV01ServerError("cross-environment role is duplicated")
        by_role[value.role_id] = value
    if set(by_role) != set(REQUIRED_ROLES):
        raise TLSSV01ServerError("cross-environment role universe differs")
    if len({value.run_id for value in by_role.values()}) != 1:
        raise TLSSV01ServerError("cross-environment run IDs differ")
    global_run_id = _strict_id(
        by_role[REFERENCE_ROLE_ID].run_id, name="cross-environment global run ID"
    )
    identities = [
        identity
        for value in by_role.values()
        for identity in value.global_identity_values
    ]
    if len(identities) != 32 or len(set(identities)) != len(identities):
        raise TLSSV01ServerError("cross-environment launch/connection identities are reused")
    payload = {
        "compiled_network_byte_identity_claim": "NOT_MADE_ACROSS_SUMO_VERSIONS",
        "domain_scope": DOMAIN_SCOPE,
        "first_step_action": "HOLD",
        "research_execution_authorized": False,
        "role_records": [
            {
                "compiled_network_sha256_by_program": dict(
                    by_role[role].compiled_network_sha256_by_program
                ),
                "environment_matrix_sha256": _sha256(
                    by_role[role].matrix_decision.artifact_bytes
                ),
                "evidence_archive_sha256": by_role[role].archive_sha256,
                "input_bundle_sha256": by_role[role].input_bundle_sha256,
                "role_id": role,
                "status": "PASS",
            }
            for role in REQUIRED_ROLES
        ],
        "run_id": global_run_id,
        "schema_version": CROSS_ENV_SCHEMA_VERSION,
        "session_count": 8,
        "status": "PASS",
    }
    return VerifiedTLSCrossEnvironment(
        _canonical_json(payload),
        tuple(by_role[role] for role in REQUIRED_ROLES),
        _validation_seal=_SEAL,
    )


__all__ = (
    "COMPATIBILITY_ROLE_ID",
    "COMPILE_SCHEMA_VERSION",
    "COMPILED_NETWORK_TRANSFORM_ID",
    "COMBINED_STDOUT_SCHEMA_VERSION",
    "CONNECT_DIAGNOSTIC_SCHEMA_VERSION",
    "CROSS_ENV_SCHEMA_VERSION",
    "DOMAIN_SCOPE",
    "EVIDENCE_SCHEMA_VERSION",
    "INPUT_PAYLOAD_PATHS",
    "INPUT_SCHEMA_VERSION",
    "NETWORK_INPUT_PATHS",
    "PROCESS_SCHEMA_VERSION",
    "REFERENCE_ROLE_ID",
    "REQUIRED_ROLES",
    "ROLE_SCHEMA_VERSION",
    "SOURCE_PATHS",
    "TLSSV01ServerError",
    "VerifiedTLSCrossEnvironment",
    "VerifiedTLSInputBundle",
    "VerifiedTLSRoleEvidence",
    "aggregate_tls_sv01_cross_environment",
    "derive_tls_sv01_scenario_pair_id",
    "derive_tls_sv01_session_run_id",
    "selected_program_compiled_network_bytes",
    "verify_tls_sv01_input_bundle_bytes",
    "verify_tls_sv01_role_evidence_bytes",
)

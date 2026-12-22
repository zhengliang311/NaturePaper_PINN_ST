"""Pure fixture construction and independent DB-SV02--DB-SV06 verification.

This module never imports TraCI, starts SUMO, or advances a simulation clock.
The Linux-only collector is a separate source file.  All current repository
evidence remains NOT_RUN/HOLD.  Future raw receipts can yield diagnostic replay
results only until a successor contract implements the fixed runtime/source
consumption blockers.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import io
import json
import math
import re
import tarfile
import xml.etree.ElementTree as ET
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import Any

from . import toy_assets
from .netconvert_validation import validate_compiled_network_xml
from .server_runtime_attestation_v05 import verify_server_runtime_attestation_bytes
from .server_runtime_v05 import FROZEN_RUNTIME_LOCK_PATH

CONTRACT_PATH = (
    Path(__file__).resolve().parents[3]
    / "configs"
    / "physics"
    / "t2_db_sv02_sv06_server_contract_v0.1.json"
)
COLLECTOR_PATH = (
    Path(__file__).resolve().parents[3] / "scripts" / "sumo" / "collect_server_db_sv02_sv06_v01.py"
)
CONTRACT_SHA256 = "ba5db5bc0a85fb242e1099e16360d0fa10e070b131b8b65734e5502d3c954ba9"
COLLECTOR_SHA256 = "4d76692eb9a33c075944dc48a580bf60276a3016bbf0d4a0496f5e8d8189d1ae"
CONTRACT_SCHEMA = "T2-DB-SV02-SV06-SERVER-CONTRACT-v0.1.0"
FIXTURE_SCHEMA = "T2-DB-SV02-SV06-FIXTURE-v0.1.0"
RECEIPT_SCHEMA = "T2-DB-SV02-SV06-SERVER-OBSERVATION-v0.1.0"
FAILURE_SCHEMA = "T2-DB-SV02-SV06-FAILURE-EVIDENCE-v0.1.0"
PAIR_SCHEMA = "T2-DB-SV02-SV06-PAIRED-VERDICT-v0.1.0"
TRACE_CONTEXT_SCHEMA = "T2-DB-SV02-SV06-TRACE-CONTEXT-v0.1.0"
TRACE_RECORD_SCHEMA = "T2-DB-SV02-SV06-TRACI-RECORD-v0.1.0"
REFERENCE_ROLE_ID = "GPU1_ISOLATED_SUMO_1_25_REFERENCE"
COMPATIBILITY_ROLE_ID = "GPU2_SYSTEM_SUMO_1_18_COMPATIBILITY"
CROSS_HOST_ROLE_ID = "GPU2_ISOLATED_SUMO_1_25_CROSS_HOST_CANDIDATE"
PRIMARY_ROLE_IDS = (COMPATIBILITY_ROLE_ID, REFERENCE_ROLE_ID)
ROLE_IDS = (*PRIMARY_ROLE_IDS, CROSS_HOST_ROLE_ID)
GATE_IDS = tuple(f"DB-SV{index:02d}" for index in range(2, 7))
ROUTE_IDS = (
    "LL_DIRECT",
    "LL_VIA_UPPER",
    "LU_VIA_X1",
    "LU_VIA_X2",
    "UL_VIA_X1",
    "UL_VIA_X2",
    "UU_DIRECT",
    "UU_VIA_LOWER",
)
NETWORK_INPUT_NAMES = (
    "original_two_corridor.nod.xml",
    "original_two_corridor.edg.xml",
    "original_two_corridor.con.xml",
    "original_two_corridor.tll.xml",
)
MAX_CONTRACT_BYTES = 100_000
MAX_MANIFEST_BYTES = 2_000_000
MAX_RECEIPT_BYTES = 32_000_000
MAX_TRACE_BYTES = 8_000_000
MAX_TRACE_RECORDS = 100_000
MAX_TRACE_SEQUENCE = 4096
MAX_TRACE_DEPTH = 6
MAX_STRING_BYTES = 16_384
# A failure envelope may contain up to 64 MB of raw work files; base64 and
# canonical-JSON framing require a larger envelope bound.
MAX_FAILURE_BYTES = 96_000_000
_SHA256 = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_COMMIT = re.compile(r"[0-9a-f]{40}\Z", re.ASCII)
_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z", re.ASCII)
_PROCESS_ID = re.compile(r"pid-[1-9][0-9]*-start-[1-9][0-9]*\Z", re.ASCII)
_SEMVER = re.compile(r"\b([0-9]+\.[0-9]+\.[0-9]+)\b", re.ASCII)
_SAFE_PATH = re.compile(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*\Z", re.ASCII)


class DBSV0206Error(ValueError):
    """Raised when a fixture, trace, receipt, or paired verdict fails closed."""


def _canonical(value: object) -> bytes:
    try:
        return (
            json.dumps(
                value,
                ensure_ascii=True,
                allow_nan=False,
                sort_keys=True,
                separators=(",", ":"),
            )
            + "\n"
        ).encode("ascii")
    except (TypeError, ValueError) as exc:
        raise DBSV0206Error("value is not canonical-JSON serializable") from exc


def _sha(raw: bytes) -> str:
    if type(raw) is not bytes:
        raise TypeError("hash input must be exact bytes")
    return hashlib.sha256(raw).hexdigest()


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise DBSV0206Error(f"duplicate JSON object key: {key!r}")
        result[key] = value
    return result


def _reject_constant(value: str) -> object:
    raise DBSV0206Error(f"non-finite JSON constant is forbidden: {value}")


def _json(raw: object, *, name: str, maximum: int, canonical: bool = True) -> dict[str, Any]:
    if type(raw) is not bytes or not raw or len(raw) > maximum:
        raise DBSV0206Error(f"{name} bytes are absent or exceed the bound")
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw:
        raise DBSV0206Error(f"{name} has a BOM or CR byte")
    try:
        value = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique,
            parse_constant=_reject_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise DBSV0206Error(f"{name} is not strict UTF-8 JSON") from exc
    if type(value) is not dict:
        raise DBSV0206Error(f"{name} must be a JSON object")
    if canonical and raw != _canonical(value):
        raise DBSV0206Error(f"{name} is not canonical JSON with one terminal LF")
    return value


def _keys(value: object, expected: Sequence[str] | set[str], *, name: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != set(expected):
        raise DBSV0206Error(f"{name} keys differ")
    return value


def _array(value: object, *, name: str) -> list[Any]:
    if type(value) is not list:
        raise DBSV0206Error(f"{name} must be an exact JSON array")
    return value


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str or _IDENTIFIER.fullmatch(value) is None:
        raise DBSV0206Error(f"{name} must be a safe identifier")
    return value


def _commit(value: object, *, name: str = "source_commit") -> str:
    if type(value) is not str or _COMMIT.fullmatch(value) is None:
        raise DBSV0206Error(f"{name} must be a full lowercase SHA-1 commit")
    return value


def _digest(value: object, *, name: str) -> str:
    if type(value) is not str or _SHA256.fullmatch(value) is None:
        raise DBSV0206Error(f"{name} must be lowercase SHA-256")
    return value


def _integer(value: object, *, name: str, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise DBSV0206Error(f"{name} must be an integer at least {minimum}")
    return value


def _safe_path(value: object, *, name: str) -> str:
    if type(value) is not str or _SAFE_PATH.fullmatch(value) is None:
        raise DBSV0206Error(f"{name} must be a safe relative POSIX path")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise DBSV0206Error(f"{name} is not a safe relative path")
    return value


def load_contract(raw: bytes | None = None) -> tuple[dict[str, Any], bytes]:
    if raw is None:
        try:
            raw = CONTRACT_PATH.read_bytes()
        except OSError as exc:
            raise DBSV0206Error("cannot read the fixed DB-SV02--06 contract") from exc
    contract = _json(raw, name="DB-SV02--06 contract", maximum=MAX_CONTRACT_BYTES)
    if _sha(raw) != CONTRACT_SHA256:
        raise DBSV0206Error("DB-SV02--06 contract differs from its authority hash")
    if (
        contract.get("schema_version") != CONTRACT_SCHEMA
        or contract.get("contract_id") != "T2-DB-SV02-SV06-SERVER-CONTRACT-v0.1.0"
        or contract.get("status") != "DRAFT_NOT_RUN"
        or contract.get("gate_decision") != "HOLD_BEFORE_SERVER_EXECUTION"
        or contract.get("domain_scope") != "road_transportation_network_only"
        or contract.get("current_evidence")
        != {"paired_verdict": None, "per_role_receipts": [], "status": "NOT_RUN"}
    ):
        raise DBSV0206Error("DB-SV02--06 authority status or identity differs")
    gates = _array(contract.get("gates"), name="contract gates")
    if [row.get("gate_id") for row in gates if type(row) is dict] != list(GATE_IDS) or any(
        row.get("status") != "NOT_RUN" for row in gates if type(row) is dict
    ):
        raise DBSV0206Error("DB-SV02--06 gate universe/status differs")
    roles = _array(contract.get("roles"), name="contract roles")
    if [row.get("role_id") for row in roles if type(row) is dict] != list(ROLE_IDS):
        raise DBSV0206Error("frozen SUMO role universe/order differs")
    routes = _array(contract.get("routes"), name="contract routes")
    if [row.get("route_id") for row in routes if type(row) is dict] != list(ROUTE_IDS):
        raise DBSV0206Error("frozen route universe/order differs")
    movements = _array(contract.get("movements"), name="contract movements")
    movement_ids = [row.get("movement_id") for row in movements if type(row) is dict]
    if len(movements) != 12 or movement_ids != sorted(movement_ids) or len(set(movement_ids)) != 12:
        raise DBSV0206Error("frozen 12-movement universe/order differs")
    return contract, raw


def _route_by_id(contract: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    return {row["route_id"]: row for row in contract["routes"]}


def _movement_by_id(contract: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    return {row["movement_id"]: row for row in contract["movements"]}


def _compiled_network_semantics(raw: bytes, *, contract: Mapping[str, Any]) -> dict[str, float]:
    """Derive lane lengths and connection bindings from compiled-net raw bytes."""

    if type(raw) is not bytes or not raw or len(raw) > 16_000_000:
        raise DBSV0206Error("compiled-network bytes are absent or exceed the bound")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise DBSV0206Error("compiled network is not well-formed XML") from exc
    lane_lengths: dict[str, float] = {}
    for lane in root.findall("./edge/lane"):
        lane_id = lane.get("id")
        length_text = lane.get("length")
        if type(lane_id) is not str or lane_id in lane_lengths or type(length_text) is not str:
            raise DBSV0206Error("compiled network lane identity/length differs")
        try:
            length = float(length_text)
        except ValueError as exc:
            raise DBSV0206Error("compiled network lane length is invalid") from exc
        if not math.isfinite(length) or length <= 0.0:
            raise DBSV0206Error("compiled network lane length is non-positive")
        lane_lengths[lane_id] = length
    connections = root.findall("./connection")
    maximum_step_displacement = float(contract["simulation"]["maximum_step_displacement_m_decimal"])
    if maximum_step_displacement != 13.89 * 0.5:
        raise DBSV0206Error("maximum 500 ms displacement authority differs")
    for movement in contract["movements"]:
        via = movement["via_lane_id"]
        if via not in lane_lengths or lane_lengths[via] <= maximum_step_displacement:
            raise DBSV0206Error(
                "internal-via dwell-time bound does not exceed one 500 ms grid step"
            )
        matches = []
        for connection in connections:
            if (
                connection.get("from") == movement["from_edge"]
                and connection.get("to") == movement["to_edge"]
                and connection.get("via") == via
                and connection.get("fromLane") is not None
                and connection.get("toLane") is not None
                and f"{movement['from_edge']}_{connection.get('fromLane')}" == movement["from_lane"]
                and f"{movement['to_edge']}_{connection.get('toLane')}" == movement["to_lane"]
            ):
                matches.append(connection)
        if len(matches) != 1:
            raise DBSV0206Error("compiled movement from/to/via lane binding differs")
    return lane_lengths


def _route_xml(contract: Mapping[str, Any], target_route_id: str) -> bytes:
    routes = _route_by_id(contract)
    if target_route_id not in routes:
        raise DBSV0206Error("unknown target route")
    target = routes[target_route_id]
    initial_route_id = target["initial_route_id"]
    vehicle_id = f"dbsv_{target_route_id}"
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        "<routes>",
        '    <vType id="passenger_v1" vClass="passenger" carFollowModel="Krauss" '
        'length="5.00" minGap="2.50" maxSpeed="13.89" accel="2.60" decel="4.50" '
        'emergencyDecel="9.00" tau="1.00" sigma="0.00" speedFactor="1.00" '
        'speedDev="0.00"/>',
    ]
    lines.extend(
        f'    <route id="{route_id}" edges="{" ".join(routes[route_id]["edge_ids"])}"/>'
        for route_id in ROUTE_IDS
    )
    lines.append(
        f'    <vehicle id="{vehicle_id}" type="passenger_v1" route="{initial_route_id}" '
        'depart="1.0" departLane="best" departPos="base" departSpeed="max" '
        'arrivalLane="current" arrivalPos="max" arrivalSpeed="current"/>'
    )
    lines.append("</routes>")
    return ("\n".join(lines) + "\n").encode("utf-8")


def _file_record(path: str, raw: bytes) -> dict[str, Any]:
    return {"byte_count": len(raw), "relative_path": path, "sha256": _sha(raw)}


def _runtime_deployment(raw: bytes, *, source_commit: str) -> dict[str, Any]:
    manifest = _json(raw, name="runtime deployment manifest", maximum=MAX_MANIFEST_BYTES)
    _keys(
        manifest,
        {
            "bundle",
            "files",
            "git_commit",
            "operator_controlled_sources",
            "run_id",
            "schema_version",
        },
        name="runtime deployment manifest",
    )
    if (
        manifest.get("schema_version") != "T2-SUMO-RUNTIME-DEPLOYMENT-MANIFEST-v0.1.0"
        or manifest.get("git_commit") != source_commit
    ):
        raise DBSV0206Error("runtime deployment manifest identity differs")
    _identifier(manifest.get("run_id"), name="runtime deployment run_id")
    bundle = _keys(
        manifest["bundle"], {"byte_count", "relative_path", "sha256"}, name="runtime bundle"
    )
    if (
        _integer(bundle["byte_count"], name="runtime bundle byte_count", minimum=1) < 1
        or bundle["relative_path"] != "source.tar"
    ):
        raise DBSV0206Error("runtime deployment bundle identity differs")
    _digest(bundle["sha256"], name="runtime bundle SHA-256")
    for field in ("files", "operator_controlled_sources"):
        records = _array(manifest[field], name=f"runtime deployment {field}")
        paths: list[str] = []
        for index, value in enumerate(records):
            row = _keys(
                value,
                {"byte_count", "git_mode", "path", "sha256"},
                name=f"runtime deployment {field}[{index}]",
            )
            paths.append(_safe_path(row["path"], name=f"runtime deployment {field} path"))
            _integer(row["byte_count"], name=f"runtime deployment {field} bytes", minimum=1)
            _digest(row["sha256"], name=f"runtime deployment {field} SHA-256")
            if row["git_mode"] not in {"100644", "100755"}:
                raise DBSV0206Error("runtime deployment Git mode differs")
        if paths != sorted(paths) or len(paths) != len(set(paths)):
            raise DBSV0206Error(f"runtime deployment {field} paths differ")
    return manifest


def _verified_runtime(
    runtime_lock_raw: bytes,
    runtime_receipt_raw: bytes,
    runtime_deployment_manifest_raw: bytes,
    *,
    source_commit: str,
) -> tuple[Any, dict[str, Any], dict[str, Any]]:
    deployment = _runtime_deployment(runtime_deployment_manifest_raw, source_commit=source_commit)
    try:
        verified = verify_server_runtime_attestation_bytes(runtime_lock_raw, runtime_receipt_raw)
    except (TypeError, ValueError) as exc:
        raise DBSV0206Error("runtime receipt failed production verification") from exc
    if (
        not verified.is_server_capture
        or verified.run_id != deployment["run_id"]
        or verified.role_id not in ROLE_IDS
        or verified.gate_statuses
        != tuple((f"T2-RUNTIME-SV{index:02d}", "PASS") for index in range(1, 5))
    ):
        raise DBSV0206Error("runtime receipt is not a passing frozen-role server capture")
    runtime = _json(runtime_receipt_raw, name="runtime receipt", maximum=MAX_RECEIPT_BYTES)
    return verified, runtime, deployment


def _runtime_component(runtime: Mapping[str, Any], component_id: str) -> dict[str, Any]:
    rows = _array(runtime.get("artifact_evidence"), name="runtime artifact evidence")
    matches = [row for row in rows if type(row) is dict and row.get("component_id") == component_id]
    if len(matches) != 1:
        raise DBSV0206Error(f"runtime receipt lacks unique {component_id} evidence")
    row = matches[0]
    identity = {
        "byte_count": _integer(
            row.get("final_byte_count"), name=f"{component_id} byte_count", minimum=1
        ),
        "realpath": row.get("realpath"),
        "sha256": _digest(row.get("final_sha256"), name=f"{component_id} SHA-256"),
        "version_first_line": row.get("version_first_line"),
    }
    if any(
        type(identity[key]) is not str or not identity[key]
        for key in ("realpath", "version_first_line")
    ):
        raise DBSV0206Error(f"runtime {component_id} identity is incomplete")
    return identity


def _expected_execution_environment(
    runtime: Mapping[str, Any],
) -> tuple[dict[str, str], dict[str, Any]]:
    recorded = runtime["environment"]
    child = {
        "LD_LIBRARY_PATH": recorded["ld_library_path_raw"],
        "LD_PRELOAD": recorded["ld_preload_raw"],
        "PATH": recorded["path_raw"],
        "PYTHONPATH": recorded["pythonpath_raw"],
        "SUMO_HOME": recorded["sumo_home_raw"],
        "LANG": "C",
        "LC_ALL": "C",
        "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "TZ": "UTC",
    }
    if child["LD_PRELOAD"]:
        raise DBSV0206Error("frozen DB execution requires empty LD_PRELOAD")
    record = {
        "clean_environment_allowlist": sorted(child),
        "fixed_overrides": {
            "LANG": "C",
            "LC_ALL": "C",
            "OMP_NUM_THREADS": "1",
            "OPENBLAS_NUM_THREADS": "1",
            "TZ": "UTC",
        },
        "runtime_environment_sha256": _sha(_canonical(recorded)),
    }
    return child, record


@dataclass(frozen=True)
class DBSV0206Fixture:
    role_id: str
    source_commit: str
    manifest_sha256: str
    files: Mapping[str, bytes]

    def tar_bytes(self) -> bytes:
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode="w", format=tarfile.USTAR_FORMAT) as archive:
            for name in sorted(self.files):
                raw = self.files[name]
                info = tarfile.TarInfo(name)
                info.size = len(raw)
                info.mode = 0o600
                info.mtime = 0
                info.uid = 0
                info.gid = 0
                info.uname = ""
                info.gname = ""
                archive.addfile(info, io.BytesIO(raw))
        return stream.getvalue()


def build_fixture(
    runtime_receipt_raw: bytes,
    runtime_deployment_manifest_raw: bytes,
    *,
    source_commit: str,
    runtime_lock_raw: bytes | None = None,
    contract_raw: bytes | None = None,
) -> DBSV0206Fixture:
    """Build a deterministic future-server fixture without running SUMO."""

    source_commit = _commit(source_commit)
    contract, contract_bytes = load_contract(contract_raw)
    lock_raw = (
        FROZEN_RUNTIME_LOCK_PATH.read_bytes() if runtime_lock_raw is None else runtime_lock_raw
    )
    verified, _runtime, _deployment = _verified_runtime(
        lock_raw,
        runtime_receipt_raw,
        runtime_deployment_manifest_raw,
        source_commit=source_commit,
    )
    assets = toy_assets.original_two_corridor_asset_bytes()
    expected_assets = {row["relative_path"]: row for row in contract["network_input_assets"]}
    if set(expected_assets) != set(NETWORK_INPUT_NAMES):
        raise DBSV0206Error("contract network asset universe differs")
    for name in NETWORK_INPUT_NAMES:
        if (
            len(assets[name]) != expected_assets[name]["byte_count"]
            or _sha(assets[name]) != expected_assets[name]["sha256"]
        ):
            raise DBSV0206Error(f"generated network input differs from authority: {name}")
    files: dict[str, bytes] = {
        "authority/contract.json": contract_bytes,
        "runtime/deployment_manifest.json": runtime_deployment_manifest_raw,
        "runtime/runtime_receipt.json": runtime_receipt_raw,
    }
    repository_root = Path(__file__).resolve().parents[3]
    for authority_id, authority in sorted(contract["authority_bindings"].items()):
        source_path = repository_root.joinpath(*authority["path"].split("/"))
        try:
            before = source_path.lstat()
            source_raw = source_path.read_bytes()
            after = source_path.lstat()
        except OSError as exc:
            raise DBSV0206Error(f"cannot read pinned authority source: {authority_id}") from exc

        def identity(row: Any) -> tuple[object, object, object, object]:
            return row.st_dev, row.st_ino, row.st_size, row.st_mtime_ns

        if (
            source_path.is_symlink()
            or not source_path.is_file()
            or identity(before) != identity(after)
            or len(source_raw) != authority["byte_count"]
            or _sha(source_raw) != authority["sha256"]
        ):
            raise DBSV0206Error(f"pinned authority source differs: {authority_id}")
        files[f"authority/{authority_id}/{PurePosixPath(authority['path']).name}"] = source_raw
    controlled_paths = (
        "scripts/sumo/collect_server_db_sv02_sv06_v01.py",
        "src/cascade_pinn/__init__.py",
        "src/cascade_pinn/sumo/__init__.py",
        "src/cascade_pinn/sumo/db_sv02_sv06_v01.py",
        "src/cascade_pinn/sumo/server_runtime_attestation_v05.py",
        "src/cascade_pinn/sumo/server_runtime_v05.py",
    )
    for relative in controlled_paths:
        source_path = repository_root.joinpath(*relative.split("/"))
        try:
            source_raw = source_path.read_bytes()
        except OSError as exc:
            raise DBSV0206Error(f"cannot read controlled source closure: {relative}") from exc
        if source_path.is_symlink() or not source_path.is_file() or not source_raw:
            raise DBSV0206Error(f"controlled source closure entry differs: {relative}")
        files[f"controlled_source/{relative}"] = source_raw
    for name in NETWORK_INPUT_NAMES:
        files[f"network/{name}"] = assets[name]
    for route_id in ROUTE_IDS:
        files[f"route_cases/{route_id}.rou.xml"] = _route_xml(contract, route_id)
    records = [_file_record(name, files[name]) for name in sorted(files)]
    manifest: dict[str, Any] = {
        "contract_sha256": CONTRACT_SHA256,
        "files": records,
        "fixture_payload_sha256": "0" * 64,
        "role_id": verified.role_id,
        "route_ids": list(ROUTE_IDS),
        "runtime_deployment_manifest_sha256": _sha(runtime_deployment_manifest_raw),
        "runtime_receipt_sha256": _sha(runtime_receipt_raw),
        "schema_version": FIXTURE_SCHEMA,
        "source_commit": source_commit,
    }
    preimage = dict(manifest)
    preimage.pop("fixture_payload_sha256")
    manifest["fixture_payload_sha256"] = _sha(_canonical(preimage))
    manifest_raw = _canonical(manifest)
    files["fixture_manifest.json"] = manifest_raw
    return DBSV0206Fixture(
        role_id=verified.role_id,
        source_commit=source_commit,
        manifest_sha256=_sha(manifest_raw),
        files=MappingProxyType(dict(sorted(files.items()))),
    )


def encode_trace_value(value: object, *, depth: int = 0) -> dict[str, Any]:
    """Encode one TraCI argument/result without lossy binary64 conversion."""

    if depth > MAX_TRACE_DEPTH:
        raise DBSV0206Error("TraCI trace value exceeds its depth bound")
    if value is None:
        return {"kind": "null", "value": None}
    if type(value) is bool:
        return {"kind": "boolean", "value": value}
    if type(value) is int:
        if not -(1 << 63) <= value < (1 << 63):
            raise DBSV0206Error("TraCI trace integer exceeds signed 64-bit range")
        return {"kind": "integer", "value": value}
    if type(value) is float:
        if not math.isfinite(value):
            raise DBSV0206Error("TraCI trace contains a non-finite float")
        return {"kind": "binary64", "value": value.hex()}
    if type(value) is str:
        if len(value.encode("utf-8", errors="strict")) > MAX_STRING_BYTES:
            raise DBSV0206Error("TraCI trace string exceeds its byte bound")
        return {"kind": "string", "value": value}
    if type(value) in {list, tuple}:
        if len(value) > MAX_TRACE_SEQUENCE:
            raise DBSV0206Error("TraCI trace sequence exceeds its item bound")
        return {
            "kind": "sequence",
            "sequence_type": "list" if type(value) is list else "tuple",
            "value": [encode_trace_value(item, depth=depth + 1) for item in value],
        }
    if type(value) is dict:
        if len(value) > MAX_TRACE_SEQUENCE or any(type(key) is not str for key in value):
            raise DBSV0206Error("TraCI trace mapping is too large or has non-string keys")
        return {
            "kind": "mapping",
            "value": [
                {"key": key, "value": encode_trace_value(value[key], depth=depth + 1)}
                for key in sorted(value)
            ],
        }
    raise DBSV0206Error("TraCI trace contains an unsupported value type")


def decode_trace_value(value: object, *, depth: int = 0) -> object:
    if depth > MAX_TRACE_DEPTH:
        raise DBSV0206Error("encoded TraCI value exceeds its depth bound")
    extra_keys = (
        {"sequence_type"} if type(value) is dict and value.get("kind") == "sequence" else set()
    )
    row = _keys(
        value,
        {"kind", "value"} | extra_keys,
        name="encoded TraCI value",
    )
    kind = row["kind"]
    payload = row["value"]
    if kind == "null" and payload is None:
        return None
    if kind == "boolean" and type(payload) is bool:
        return payload
    if kind == "integer" and type(payload) is int and -(1 << 63) <= payload < (1 << 63):
        return payload
    if kind == "binary64" and type(payload) is str:
        try:
            result = float.fromhex(payload)
        except ValueError as exc:
            raise DBSV0206Error("encoded binary64 is invalid") from exc
        if not math.isfinite(result) or result.hex() != payload:
            raise DBSV0206Error("encoded binary64 is non-finite or non-canonical")
        return result
    if kind == "string" and type(payload) is str:
        if len(payload.encode("utf-8", errors="strict")) > MAX_STRING_BYTES:
            raise DBSV0206Error("encoded string exceeds its byte bound")
        return payload
    if kind == "sequence" and type(payload) is list:
        if len(payload) > MAX_TRACE_SEQUENCE or row["sequence_type"] not in {"list", "tuple"}:
            raise DBSV0206Error("encoded sequence differs")
        items = [decode_trace_value(item, depth=depth + 1) for item in payload]
        return items if row["sequence_type"] == "list" else tuple(items)
    if kind == "mapping" and type(payload) is list and set(row) == {"kind", "value"}:
        if len(payload) > MAX_TRACE_SEQUENCE:
            raise DBSV0206Error("encoded mapping exceeds its item bound")
        result: dict[str, object] = {}
        ordered: list[str] = []
        for item in payload:
            pair = _keys(item, {"key", "value"}, name="encoded mapping item")
            key = pair["key"]
            if type(key) is not str or key in result:
                raise DBSV0206Error("encoded mapping key is invalid or duplicated")
            result[key] = decode_trace_value(pair["value"], depth=depth + 1)
            ordered.append(key)
        if ordered != sorted(ordered):
            raise DBSV0206Error("encoded mapping keys are not sorted")
        return result
    raise DBSV0206Error("encoded TraCI value kind/payload differs")


@dataclass(frozen=True)
class _Call:
    call_index: int
    intent_record_index: int
    receipt_record_index: int
    method: str
    arguments: tuple[object, ...]
    result: object


def trace_context_sha256(context: Mapping[str, Any]) -> str:
    expected = {
        "compiled_network_sha256",
        "contract_sha256",
        "fixture_manifest_sha256",
        "process_id",
        "role_id",
        "route_id",
        "route_xml_sha256",
        "run_id",
        "runtime_receipt_sha256",
        "schema_version",
        "session_id",
        "source_commit",
    }
    row = _keys(dict(context), expected, name="TraCI trace context")
    if row["schema_version"] != TRACE_CONTEXT_SCHEMA:
        raise DBSV0206Error("TraCI trace context schema differs")
    for field in (
        "compiled_network_sha256",
        "contract_sha256",
        "fixture_manifest_sha256",
        "route_xml_sha256",
        "runtime_receipt_sha256",
    ):
        _digest(row[field], name=field)
    if row["contract_sha256"] != CONTRACT_SHA256:
        raise DBSV0206Error("TraCI trace context contract differs")
    _commit(row["source_commit"])
    for field in ("role_id", "route_id", "run_id", "session_id"):
        _identifier(row[field], name=field)
    if row["role_id"] not in ROLE_IDS or row["route_id"] not in ROUTE_IDS:
        raise DBSV0206Error("TraCI trace context role or route differs")
    if type(row["process_id"]) is not str or _PROCESS_ID.fullmatch(row["process_id"]) is None:
        raise DBSV0206Error("TraCI trace context process identity differs")
    return _sha(_canonical(row))


def parse_trace(raw: bytes, *, context: Mapping[str, Any]) -> tuple[_Call, ...]:
    """Replay a durable INTENT/RECEIPT chain into exact completed calls."""

    if type(raw) is not bytes or not raw or len(raw) > MAX_TRACE_BYTES:
        raise DBSV0206Error("TraCI trace bytes are absent or exceed the bound")
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw or not raw.endswith(b"\n"):
        raise DBSV0206Error("TraCI trace must be UTF-8 LF JSONL")
    context_sha = trace_context_sha256(context)
    lines = raw.splitlines(keepends=True)
    if not lines or len(lines) > MAX_TRACE_RECORDS or len(lines) % 2:
        raise DBSV0206Error("TraCI trace record count is absent, excessive, or odd")
    previous = context_sha
    intents: dict[int, tuple[dict[str, Any], int, str]] = {}
    calls: list[_Call] = []
    for record_index, line in enumerate(lines, 1):
        record = _json(
            line,
            name=f"TraCI trace record {record_index}",
            maximum=MAX_TRACE_BYTES,
        )
        if record.get("record_sha256") is None:
            raise DBSV0206Error("TraCI trace record lacks its self-hash")
        preimage = dict(record)
        embedded = _digest(preimage.pop("record_sha256"), name="trace record SHA-256")
        if _sha(_canonical(preimage)) != embedded:
            raise DBSV0206Error("TraCI trace record self-hash differs")
        common = {
            "call_index",
            "context_sha256",
            "method",
            "phase",
            "previous_record_sha256",
            "record_index",
            "record_sha256",
            "schema_version",
            "session_id",
        }
        phase = record.get("phase")
        expected = common | ({"arguments"} if phase == "INTENT" else set())
        if phase == "RECEIPT":
            expected |= {"intent_record_sha256", "outcome"}
            expected |= (
                {"result"}
                if record.get("outcome") == "RETURN"
                else {
                    "error_message",
                    "error_type",
                }
            )
        _keys(record, expected, name=f"TraCI trace record {record_index}")
        if (
            record["schema_version"] != TRACE_RECORD_SCHEMA
            or record["context_sha256"] != context_sha
            or record["session_id"] != context["session_id"]
            or _integer(record["record_index"], name="trace record index", minimum=1)
            != record_index
            or record["previous_record_sha256"] != previous
        ):
            raise DBSV0206Error("TraCI trace chain context/order differs")
        call_index = _integer(record["call_index"], name="trace call index", minimum=1)
        method = record["method"]
        if type(method) is not str or not method or len(method) > 100:
            raise DBSV0206Error("TraCI trace method is invalid")
        if phase == "INTENT":
            if call_index in intents or call_index != len(calls) + 1:
                raise DBSV0206Error("TraCI intent call order differs")
            arguments_raw = _array(record["arguments"], name="TraCI intent arguments")
            for value in arguments_raw:
                decode_trace_value(value)
            intents[call_index] = (record, record_index, embedded)
        elif phase == "RECEIPT":
            if call_index not in intents or call_index != len(calls) + 1:
                raise DBSV0206Error("TraCI receipt lacks its immediately pending intent")
            intent, intent_index, intent_sha = intents.pop(call_index)
            if record["method"] != intent["method"] or record["intent_record_sha256"] != intent_sha:
                raise DBSV0206Error("TraCI receipt does not bind its exact intent")
            if record["outcome"] != "RETURN":
                raise DBSV0206Error("TraCI call returned an error receipt")
            calls.append(
                _Call(
                    call_index=call_index,
                    intent_record_index=intent_index,
                    receipt_record_index=record_index,
                    method=method,
                    arguments=tuple(decode_trace_value(value) for value in intent["arguments"]),
                    result=decode_trace_value(record["result"]),
                )
            )
        else:
            raise DBSV0206Error("TraCI trace phase differs")
        previous = embedded
    if intents or len(calls) * 2 != len(lines):
        raise DBSV0206Error("TraCI trace has unpaired or incomplete calls")
    return tuple(calls)


def _python_repr(value: object) -> str:
    if value is None or type(value) in {bool, int, float, str}:
        return repr(value)
    if type(value) is list:
        return "[" + ", ".join(_python_repr(item) for item in value) + "]"
    if type(value) is tuple:
        suffix = "," if len(value) == 1 else ""
        return "(" + ", ".join(_python_repr(item) for item in value) + suffix + ")"
    if type(value) is dict:
        return (
            "{"
            + ", ".join(f"{_python_repr(key)}: {_python_repr(value[key])}" for key in sorted(value))
            + "}"
        )
    raise DBSV0206Error("native trace argument has an unsupported type")


def expected_native_trace(calls: Sequence[_Call]) -> bytes:
    lines: list[str] = []
    for call in calls:
        if call.method == "connection.getVersion":
            continue
        arguments = ", ".join(_python_repr(value) for value in call.arguments)
        if call.method == "simulationStep":
            lines.append(f"traci.simulationStep({arguments})")
        else:
            if call.method.count(".") != 1:
                raise DBSV0206Error("native trace method is outside the exact domain grammar")
            lines.append(f"traci.{call.method}({arguments})")
    lines.append("traci.close()")
    return ("\n".join(lines) + "\n").encode("utf-8")


class _Cursor:
    def __init__(self, calls: Sequence[_Call]) -> None:
        self.calls = calls
        self.index = 0

    def take(self, method: str, arguments: tuple[object, ...] | None = None) -> _Call:
        if self.index >= len(self.calls):
            raise DBSV0206Error(f"TraCI trace ended before required call {method}")
        call = self.calls[self.index]
        self.index += 1
        if call.method != method or (arguments is not None and call.arguments != arguments):
            raise DBSV0206Error(f"TraCI call grammar differs at required call {method}")
        return call

    def assert_complete(self) -> None:
        if self.index != len(self.calls):
            raise DBSV0206Error("TraCI trace contains calls after semantic completion")


def _float(value: object, *, name: str) -> float:
    if type(value) is not float or not math.isfinite(value):
        raise DBSV0206Error(f"{name} must be one finite binary64 value")
    return value


def _string_sequence(value: object, *, name: str) -> tuple[str, ...]:
    if type(value) not in {list, tuple} or any(type(item) is not str for item in value):
        raise DBSV0206Error(f"{name} must be a string sequence")
    result = tuple(value)
    if len(result) != len(set(result)):
        raise DBSV0206Error(f"{name} contains duplicate identifiers")
    return result


def _consume_state(
    cursor: _Cursor,
    *,
    vehicle_id: str,
    expected_route: Sequence[str],
    route: Mapping[str, Any],
    contract: Mapping[str, Any],
    compiled_lane_lengths: Mapping[str, float],
) -> tuple[str | None, dict[str, Any]]:
    road_id = cursor.take("vehicle.getRoadID", (vehicle_id,)).result
    lane_id = cursor.take("vehicle.getLaneID", (vehicle_id,)).result
    route_index = cursor.take("vehicle.getRouteIndex", (vehicle_id,)).result
    lane_position = cursor.take("vehicle.getLanePosition", (vehicle_id,)).result
    if type(lane_id) is not str:
        raise DBSV0206Error("vehicle.getLaneID did not return a string")
    lane_length = cursor.take("lane.getLength", (lane_id,)).result
    full_route = cursor.take("vehicle.getRoute", (vehicle_id,)).result
    if type(road_id) is not str or type(route_index) is not int or route_index < 0:
        raise DBSV0206Error("roadID or routeIndex has an invalid type/value")
    position = _float(lane_position, name="lanePosition")
    length = _float(lane_length, name="lane length")
    if length <= 0.0 or position < 0.0 or position >= length:
        raise DBSV0206Error("lanePosition is outside the exact observed lane length")
    if lane_id not in compiled_lane_lengths or length != compiled_lane_lengths[lane_id]:
        raise DBSV0206Error("TraCI lane length differs from compiled-network raw XML")
    observed_route = _string_sequence(full_route, name="complete route readback")
    if observed_route != tuple(expected_route):
        raise DBSV0206Error("complete route readback differs from the expected route")
    if route_index >= len(observed_route):
        raise DBSV0206Error("routeIndex is outside the complete route")

    movement_id: str | None = None
    if road_id.startswith(":"):
        movements = [
            row
            for row in contract["movements"]
            if row["internal_road_id"] == road_id and row["via_lane_id"] == lane_id
        ]
        if len(movements) != 1:
            raise DBSV0206Error("internal road/lane pair is not one exact frozen movement via")
        movement = movements[0]
        if route_index >= len(observed_route) - 1:
            raise DBSV0206Error("internal movement cannot use the terminal route index")
        if (
            observed_route[route_index] != movement["from_edge"]
            or observed_route[route_index + 1] != movement["to_edge"]
            or movement["movement_id"] not in route["movement_ids"]
        ):
            raise DBSV0206Error("internal movement/routeIndex adjacency differs")
        movement_id = movement["movement_id"]
    else:
        lanes = contract["external_lanes_by_edge"].get(road_id)
        if (
            road_id != observed_route[route_index]
            or type(lanes) is not list
            or lane_id not in lanes
        ):
            raise DBSV0206Error("external road/lane/routeIndex semantics differ")
        expected_length = float(contract["edge_lengths_m"][road_id])
        if length != expected_length:
            raise DBSV0206Error("external lane length differs from the frozen edge length")
    return movement_id, {
        "lane_id": lane_id,
        "lane_length_float_hex": length.hex(),
        "lane_position_float_hex": position.hex(),
        "movement_id": movement_id,
        "road_id": road_id,
        "route_index": route_index,
    }


def verify_session_trace(
    trace_raw: bytes,
    native_trace_raw: bytes,
    *,
    compiled_network_raw: bytes,
    context: Mapping[str, Any],
    contract_raw: bytes | None = None,
) -> dict[str, Any]:
    """Verify one raw route-session trace without trusting collector summaries."""

    contract, _ = load_contract(contract_raw)
    if _sha(compiled_network_raw) != context["compiled_network_sha256"]:
        raise DBSV0206Error("compiled-network bytes differ from the trace context")
    compiled_lane_lengths = _compiled_network_semantics(compiled_network_raw, contract=contract)
    calls = parse_trace(trace_raw, context=context)
    if native_trace_raw != expected_native_trace(calls):
        raise DBSV0206Error("native TraCI trace differs from the structured call chain")
    route = _route_by_id(contract)[context["route_id"]]
    target_route = tuple(route["edge_ids"])
    initial_route = tuple(_route_by_id(contract)[route["initial_route_id"]]["edge_ids"])
    vehicle_id = f"dbsv_{route['route_id']}"
    cursor = _Cursor(calls)

    version = cursor.take("connection.getVersion", ()).result
    if type(version) not in {list, tuple} or len(version) != 2:
        raise DBSV0206Error("TraCI version receipt differs")
    api_version, version_text = version
    if type(api_version) is not int or api_version < 1 or type(version_text) is not str:
        raise DBSV0206Error("TraCI version receipt types differ")
    expected_semver = next(
        item["expected_sumo_semver"]
        for item in contract["roles"]
        if item["role_id"] == context["role_id"]
    )
    version_match = _SEMVER.search(version_text)
    if version_match is None or version_match.group(1) != expected_semver:
        raise DBSV0206Error("TraCI server version differs from the frozen role")

    if (
        _float(cursor.take("simulation.getTime", ()).result, name="initial time").hex()
        != "0x0.0p+0"
    ):
        raise DBSV0206Error("initial simulation time is not exact binary64 zero")
    if _string_sequence(cursor.take("vehicle.getIDList", ()).result, name="initial IDs"):
        raise DBSV0206Error("isolated vehicle is active before its planned departure")
    if _string_sequence(
        cursor.take("simulation.getDepartedIDList", ()).result,
        name="initial departed IDs",
    ):
        raise DBSV0206Error("a vehicle departed before the first traffic step")

    target_ms = 500
    departed_receipt_index: int | None = None
    first_addressable_index: int | None = None
    set_route_intent_index: int | None = None
    readback_receipt_index: int | None = None
    observed_movements: set[str] = set()
    external_source_states = 0
    state_rows: list[dict[str, Any]] = []
    ordered_movements: list[str] = []
    movement_sample_counts: dict[str, int] = {}
    last_target_state: dict[str, Any] | None = None
    pending_movement: dict[str, Any] | None = None
    while target_ms <= contract["simulation"]["maximum_observation_time_ms"]:
        target_seconds = target_ms / 1000.0
        step = cursor.take("simulationStep", (target_seconds,))
        if step.result != [] or type(step.result) is not list:
            raise DBSV0206Error("simulationStep did not return the frozen empty response list")
        observed_time = _float(
            cursor.take("simulation.getTime", ()).result,
            name="post-step simulation time",
        )
        if observed_time != target_seconds:
            raise DBSV0206Error("simulation time differs from the exact 500 ms target")
        departed_call = cursor.take("simulation.getDepartedIDList", ())
        departed = _string_sequence(departed_call.result, name="departed IDs")
        arrived = _string_sequence(
            cursor.take("simulation.getArrivedIDList", ()).result,
            name="arrived IDs",
        )
        teleports = _string_sequence(
            cursor.take("simulation.getStartingTeleportIDList", ()).result,
            name="starting-teleport IDs",
        )
        active_call = cursor.take("vehicle.getIDList", ())
        active = _string_sequence(active_call.result, name="active vehicle IDs")
        if arrived or teleports:
            raise DBSV0206Error("vehicle arrived/teleported before complete DB-SV06 coverage")

        if target_ms < 1000:
            if departed or active:
                raise DBSV0206Error("vehicle was inserted before its exact planned step")
        elif target_ms == 1000:
            if departed != (vehicle_id,) or active != (vehicle_id,):
                raise DBSV0206Error("planned vehicle did not depart/address at exactly 1000 ms")
            departed_receipt_index = departed_call.receipt_record_index
            first_addressable_index = active_call.receipt_record_index
            departure = _float(
                cursor.take("vehicle.getDeparture", (vehicle_id,)).result,
                name="planned departure readback",
            )
            departure_delay = _float(
                cursor.take("vehicle.getDepartDelay", (vehicle_id,)).result,
                name="departure delay",
            )
            if departure.hex() != "0x1.0000000000000p+0" or departure_delay.hex() != "0x0.0p+0":
                raise DBSV0206Error("departure time/delay readback differs")
            movement, before = _consume_state(
                cursor,
                vehicle_id=vehicle_id,
                expected_route=initial_route,
                route=_route_by_id(contract)[route["initial_route_id"]],
                contract=contract,
                compiled_lane_lengths=compiled_lane_lengths,
            )
            if (
                movement is not None
                or before["road_id"] != route["source_edge_id"]
                or before["route_index"] != 0
            ):
                raise DBSV0206Error("pre-setRoute vehicle is not on the exact source edge")
            set_route = cursor.take("vehicle.setRoute", (vehicle_id, list(target_route)))
            set_route_intent_index = set_route.intent_record_index
            if set_route.result is not None or target_route[0] != before["road_id"]:
                raise DBSV0206Error("setRoute acceptance or first-edge precondition differs")
            immediate = cursor.take("vehicle.getRoute", (vehicle_id,))
            if _string_sequence(immediate.result, name="immediate route readback") != target_route:
                raise DBSV0206Error("immediate getRoute differs from setRoute")
            readback_receipt_index = immediate.receipt_record_index
            movement, after = _consume_state(
                cursor,
                vehicle_id=vehicle_id,
                expected_route=target_route,
                route=route,
                contract=contract,
                compiled_lane_lengths=compiled_lane_lengths,
            )
            if (
                movement is not None
                or after["road_id"] != route["source_edge_id"]
                or after["route_index"] != 0
            ):
                raise DBSV0206Error("post-setRoute vehicle is not on the exact source edge")
            external_source_states += 2
            state_rows.extend((before, after))
            last_target_state = after
        else:
            if departed or active != (vehicle_id,):
                raise DBSV0206Error("isolated active/departed ledger differs after insertion")
            movement, state = _consume_state(
                cursor,
                vehicle_id=vehicle_id,
                expected_route=target_route,
                route=route,
                contract=contract,
                compiled_lane_lengths=compiled_lane_lengths,
            )
            if last_target_state is None:
                raise DBSV0206Error("target-route transition state is unavailable")
            previous_index = last_target_state["route_index"]
            if state["route_index"] < previous_index or state["route_index"] > previous_index + 1:
                raise DBSV0206Error("routeIndex is not monotonic by adjacent route edges")
            if pending_movement is not None:
                if movement == pending_movement["movement_id"]:
                    if state["route_index"] != previous_index:
                        raise DBSV0206Error("repeated internal-via sample changed routeIndex")
                    movement_sample_counts[movement] += 1
                elif movement is None:
                    if (
                        state["road_id"] != pending_movement["to_edge"]
                        or state["lane_id"] != pending_movement["to_lane"]
                        or state["route_index"] != previous_index + 1
                    ):
                        raise DBSV0206Error("internal-to-external lane transition differs")
                    pending_movement = None
                else:
                    raise DBSV0206Error("internal movements are not separated by their to-edge")
            elif movement is not None:
                expected_position = len(ordered_movements)
                if (
                    expected_position >= len(route["movement_ids"])
                    or movement != route["movement_ids"][expected_position]
                ):
                    raise DBSV0206Error("internal movement order or uniqueness differs")
                movement_row = _movement_by_id(contract)[movement]
                if (
                    last_target_state["road_id"] != movement_row["from_edge"]
                    or last_target_state["lane_id"] != movement_row["from_lane"]
                    or state["route_index"] != previous_index
                ):
                    raise DBSV0206Error("external-to-internal from-lane transition differs")
                ordered_movements.append(movement)
                observed_movements.add(movement)
                movement_sample_counts[movement] = 1
                pending_movement = movement_row
            elif state["route_index"] != previous_index:
                raise DBSV0206Error("external routeIndex advanced without an observed internal via")
            state_rows.append(state)
            last_target_state = state
        if (
            ordered_movements == list(route["movement_ids"])
            and pending_movement is None
            and last_target_state is not None
            and last_target_state["road_id"] == route["sink_edge_id"]
        ):
            break
        target_ms += 500
    else:
        raise DBSV0206Error("session ended without every route movement-via state")

    cursor.assert_complete()
    if (
        departed_receipt_index is None
        or first_addressable_index is None
        or set_route_intent_index is None
        or readback_receipt_index is None
        or not (
            departed_receipt_index
            < first_addressable_index
            < set_route_intent_index
            < readback_receipt_index
        )
    ):
        raise DBSV0206Error("same-step departure/addressability/setRoute/readback order differs")
    return {
        "covered_movement_ids": sorted(observed_movements),
        "departure_time_ms": 1000,
        "evidence_scope": "RAW_SESSION_SEMANTICS_ONLY_NOT_A_GATE_VERDICT",
        "external_source_state_count": external_source_states,
        "session_checks": {
            "departure_and_zero_delay_observed": True,
            "same_step_addressability_observed": True,
            "setRoute_returned_without_error": True,
            "immediate_route_readback_matched": True,
            "route_scoped_internal_vias_observed": True,
        },
        "last_observed_time_ms": target_ms,
        "movement_sample_counts": movement_sample_counts,
        "ordered_movement_ids": ordered_movements,
        "route_id": route["route_id"],
        "state_sequence_sha256": _sha(_canonical(state_rows)),
        "state_observation_count": len(state_rows),
        "trace_call_count": len(calls),
        "trace_artifact_sha256": _sha(trace_raw),
    }


def binary_record(raw: bytes) -> dict[str, Any]:
    if type(raw) is not bytes:
        raise TypeError("binary evidence must be exact bytes")
    return {
        "base64": base64.b64encode(raw).decode("ascii"),
        "byte_count": len(raw),
        "sha256": _sha(raw),
    }


def _binary(value: object, *, name: str, maximum: int) -> bytes:
    row = _keys(value, {"base64", "byte_count", "sha256"}, name=name)
    byte_count = _integer(row["byte_count"], name=f"{name} byte_count")
    if byte_count > maximum:
        raise DBSV0206Error(f"{name} exceeds its byte bound")
    _digest(row["sha256"], name=f"{name} SHA-256")
    encoded = row["base64"]
    if type(encoded) is not str:
        raise DBSV0206Error(f"{name} base64 is not a string")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise DBSV0206Error(f"{name} base64 is invalid") from exc
    if len(raw) != byte_count or _sha(raw) != row["sha256"]:
        raise DBSV0206Error(f"{name} byte count or hash differs")
    return raw


def _collector_identity() -> dict[str, Any]:
    if not _SHA256.fullmatch(COLLECTOR_SHA256):
        raise DBSV0206Error("collector source authority has not been finalized")
    try:
        raw = COLLECTOR_PATH.read_bytes()
    except OSError as exc:
        raise DBSV0206Error("cannot read the controlled DB-SV02--06 collector") from exc
    if _sha(raw) != COLLECTOR_SHA256:
        raise DBSV0206Error("controlled DB-SV02--06 collector source differs")
    return {"byte_count": len(raw), "sha256": COLLECTOR_SHA256}


def _expected_fixture_manifest(fixture: DBSV0206Fixture) -> dict[str, Any]:
    return _json(
        fixture.files["fixture_manifest.json"],
        name="regenerated fixture manifest",
        maximum=MAX_MANIFEST_BYTES,
    )


class VerifiedDBSV0206Observation:
    """Raw-replay diagnostic for one role; formal gates remain NOT_RUN/HOLD."""

    __slots__ = (
        "_artifact_sha256",
        "_campaign_id",
        "_machine_fingerprint",
        "_role_id",
        "_run_id",
        "_session_semantics_sha256",
        "_source_commit",
    )

    def __new__(cls, *_args: object, **_kwargs: object) -> object:
        raise TypeError("VerifiedDBSV0206Observation is verifier-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError("VerifiedDBSV0206Observation is immutable")

    @property
    def status(self) -> str:
        return "DIAGNOSTIC_REPLAY_COMPLETE_HOLD"

    @property
    def gate_ids(self) -> tuple[str, ...]:
        return GATE_IDS

    @property
    def gate_statuses(self) -> tuple[tuple[str, str], ...]:
        return tuple((gate_id, "NOT_RUN") for gate_id in GATE_IDS)

    @property
    def formal_blocker(self) -> str:
        return "CURRENT_COLLECTOR_PROCESS_EXECUTED_RUNTIME_BINDING_UNIMPLEMENTED"

    @property
    def artifact_sha256(self) -> str:
        return self._artifact_sha256

    @property
    def campaign_id(self) -> str:
        return self._campaign_id

    @property
    def machine_fingerprint(self) -> str:
        return self._machine_fingerprint

    @property
    def role_id(self) -> str:
        return self._role_id

    @property
    def run_id(self) -> str:
        return self._run_id

    @property
    def session_semantics_sha256(self) -> str:
        return self._session_semantics_sha256

    @property
    def source_commit(self) -> str:
        return self._source_commit

    @property
    def research_execution_authorized(self) -> bool:
        return False


def verify_observation_bytes(
    receipt_raw: bytes,
    runtime_receipt_raw: bytes,
    runtime_deployment_manifest_raw: bytes,
    *,
    expected_campaign_id: str,
    expected_run_id: str,
    source_commit: str,
    runtime_lock_raw: bytes | None = None,
    contract_raw: bytes | None = None,
) -> VerifiedDBSV0206Observation:
    """Replay one server receipt diagnostically without changing formal gates."""

    campaign_id = _identifier(expected_campaign_id, name="expected campaign_id")
    run_id = _identifier(expected_run_id, name="expected run_id")
    source_commit = _commit(source_commit)
    contract, contract_bytes = load_contract(contract_raw)
    lock_raw = (
        FROZEN_RUNTIME_LOCK_PATH.read_bytes() if runtime_lock_raw is None else runtime_lock_raw
    )
    verified_runtime, runtime, deployment = _verified_runtime(
        lock_raw,
        runtime_receipt_raw,
        runtime_deployment_manifest_raw,
        source_commit=source_commit,
    )
    if verified_runtime.run_id != run_id or deployment["run_id"] != run_id:
        raise DBSV0206Error("DB observation and runtime attestation run IDs differ")
    fixture = build_fixture(
        runtime_receipt_raw,
        runtime_deployment_manifest_raw,
        source_commit=source_commit,
        runtime_lock_raw=lock_raw,
        contract_raw=contract_bytes,
    )
    receipt = _json(receipt_raw, name="DB-SV02--06 receipt", maximum=MAX_RECEIPT_BYTES)
    expected_top = {
        "campaign_id",
        "capture_status",
        "collector",
        "contract_binding",
        "domain_scope",
        "execution_environment",
        "gate_ids",
        "machine_context",
        "netconvert",
        "receipt_sha256",
        "research_execution_authorized",
        "role_id",
        "run_id",
        "runtime_binding",
        "schema_version",
        "sessions",
        "source_commit",
    }
    _keys(receipt, expected_top, name="DB-SV02--06 receipt")
    preimage = dict(receipt)
    embedded = _digest(preimage.pop("receipt_sha256"), name="receipt SHA-256")
    if _sha(_canonical(preimage)) != embedded:
        raise DBSV0206Error("DB-SV02--06 receipt self-hash differs")
    if (
        receipt["schema_version"] != RECEIPT_SCHEMA
        or receipt["domain_scope"] != "road_transportation_network_only"
        or receipt["capture_status"] != "SERVER_CAPTURE_COMPLETE_UNVERIFIED"
        or receipt["gate_ids"] != list(GATE_IDS)
        or receipt["research_execution_authorized"] is not False
        or receipt["campaign_id"] != campaign_id
        or receipt["run_id"] != run_id
        or receipt["role_id"] != verified_runtime.role_id
        or receipt["source_commit"] != source_commit
    ):
        raise DBSV0206Error("DB-SV02--06 receipt identity/scope/status differs")
    if receipt["contract_binding"] != {
        "contract_byte_count": len(contract_bytes),
        "contract_sha256": CONTRACT_SHA256,
        "fixture_manifest_sha256": fixture.manifest_sha256,
    }:
        raise DBSV0206Error("contract/fixture binding differs")
    collector = _keys(
        receipt["collector"], {"python", "source", "traci"}, name="collector identity"
    )
    if collector["source"] != _collector_identity():
        raise DBSV0206Error("collector source identity differs")
    python_identity = _runtime_component(runtime, "PYTHON")
    sumo_identity = _runtime_component(runtime, "SUMO")
    netconvert_identity = _runtime_component(runtime, "NETCONVERT")
    if collector["python"] != python_identity:
        raise DBSV0206Error("collector Python identity differs from runtime receipt")
    traci_rows = [
        row
        for row in _array(runtime.get("import_evidence"), name="runtime import evidence")
        if type(row) is dict and row.get("module") == "traci"
    ]
    if len(traci_rows) != 1:
        raise DBSV0206Error("runtime receipt lacks unique TraCI import evidence")
    traci_identity = {
        "byte_count": traci_rows[0].get("final_origin_byte_count"),
        "realpath": traci_rows[0].get("final_origin_realpath"),
        "sha256": traci_rows[0].get("final_origin_sha256"),
    }
    if collector["traci"] != traci_identity:
        raise DBSV0206Error("collector TraCI identity differs from runtime receipt")
    if (
        type(traci_identity["byte_count"]) is not int
        or traci_identity["byte_count"] < 1
        or type(traci_identity["realpath"]) is not str
        or not traci_identity["realpath"]
    ):
        raise DBSV0206Error("runtime TraCI identity types differ")
    _digest(traci_identity["sha256"], name="runtime TraCI SHA-256")
    runtime_binding = _keys(
        receipt["runtime_binding"],
        {
            "capture_id",
            "capture_sequence",
            "deployment_manifest_sha256",
            "netconvert",
            "runtime_attestation_run_id",
            "runtime_receipt_sha256",
            "sumo",
        },
        name="runtime binding",
    )
    expected_runtime_binding = {
        "capture_id": verified_runtime.capture_id,
        "capture_sequence": verified_runtime.capture_sequence,
        "deployment_manifest_sha256": _sha(runtime_deployment_manifest_raw),
        "netconvert": netconvert_identity,
        "runtime_attestation_run_id": deployment["run_id"],
        "runtime_receipt_sha256": _sha(runtime_receipt_raw),
        "sumo": sumo_identity,
    }
    if runtime_binding != expected_runtime_binding:
        raise DBSV0206Error("runtime receipt/deployment binding differs")
    expected_machine_context = {
        "host_id": runtime["host_id"],
        "kernel_family": runtime["platform"]["kernel_family"],
        "kernel_release": runtime["platform"]["kernel_release"],
        "machine_architecture": runtime["platform"]["machine_architecture"],
        "python_semver": runtime["platform"]["python_semver"],
        "role_class": runtime["role_class"],
    }
    if receipt["machine_context"] != expected_machine_context:
        raise DBSV0206Error("machine context differs from the frozen runtime receipt")
    expected_child_environment, expected_execution_environment = _expected_execution_environment(
        runtime
    )
    if receipt["execution_environment"] != expected_execution_environment:
        raise DBSV0206Error("clean execution environment record differs")
    child_environment_sha256 = _sha(_canonical(expected_child_environment))
    role = next(row for row in contract["roles"] if row["role_id"] == receipt["role_id"])
    sumo_version_match = _SEMVER.search(sumo_identity["version_first_line"])
    netconvert_version_match = _SEMVER.search(netconvert_identity["version_first_line"])
    if (
        sumo_version_match is None
        or netconvert_version_match is None
        or sumo_version_match.group(1) != role["expected_sumo_semver"]
        or netconvert_version_match.group(1) != role["expected_sumo_semver"]
    ):
        raise DBSV0206Error("SUMO/netconvert semantic versions differ from the frozen role")

    netconvert = _keys(
        receipt["netconvert"],
        {
            "compiled_network",
            "child_environment_sha256",
            "option_tail",
            "return_code",
            "stderr",
            "stdout",
        },
        name="netconvert evidence",
    )
    if (
        netconvert["child_environment_sha256"] != child_environment_sha256
        or netconvert["option_tail"]
        != [
            "--no-turnarounds",
            "true",
            "--offset.disable-normalization",
            "true",
            "--xml-validation",
            "local",
        ]
        or type(netconvert["return_code"]) is not int
        or netconvert["return_code"] != 0
        or _binary(netconvert["stdout"], name="netconvert stdout", maximum=1_000_000)
        != b"Success.\n"
        or _binary(netconvert["stderr"], name="netconvert stderr", maximum=1_000_000) != b""
    ):
        raise DBSV0206Error("netconvert execution evidence differs")
    compiled_network = _binary(
        netconvert["compiled_network"], name="compiled network", maximum=16_000_000
    )
    try:
        validate_compiled_network_xml(
            compiled_network,
            netconvert_version=role["expected_sumo_semver"],
        )
    except (TypeError, ValueError, RuntimeError) as exc:
        raise DBSV0206Error("compiled network failed independent structural validation") from exc

    fixture_manifest = _expected_fixture_manifest(fixture)
    fixture_files = {row["relative_path"]: row for row in fixture_manifest["files"]}
    sessions = _array(receipt["sessions"], name="DB-SV02--06 sessions")
    if len(sessions) != 8 or [row.get("route_id") for row in sessions] != list(ROUTE_IDS):
        raise DBSV0206Error("DB-SV02--06 session universe/order differs")
    all_movement_ids: set[str] = set()
    session_reports: list[dict[str, Any]] = []
    session_ids: set[str] = set()
    process_ids: set[str] = set()
    for route_id, session in zip(ROUTE_IDS, sessions, strict=True):
        row = _keys(
            session,
            {
                "capture_status",
                "child_environment_sha256",
                "close_error_type",
                "command_option_tail",
                "native_trace",
                "process_id",
                "process_return_code",
                "route_id",
                "route_xml_sha256",
                "session_id",
                "stderr",
                "stdout",
                "trace_context",
                "trace_context_sha256",
                "traci_trace",
            },
            name=f"session {route_id}",
        )
        expected_route_file = fixture_files[f"route_cases/{route_id}.rou.xml"]
        if (
            row["capture_status"] != "COMPLETE_UNVERIFIED"
            or row["child_environment_sha256"] != child_environment_sha256
            or row["route_id"] != route_id
            or row["route_xml_sha256"] != expected_route_file["sha256"]
            or type(row["process_return_code"]) is not int
            or row["process_return_code"] != 0
            or row["close_error_type"] is not None
            or row["command_option_tail"] != contract["runtime_options"]["ordered_tail"]
            or _binary(row["stderr"], name=f"{route_id} stderr", maximum=2_000_000) != b""
        ):
            raise DBSV0206Error(f"session process/route/runtime evidence differs: {route_id}")
        stdout_raw = _binary(row["stdout"], name=f"{route_id} stdout", maximum=2_000_000)
        if any(token in stdout_raw.lower() for token in (b"warning", b"collision", b"error")):
            raise DBSV0206Error("SUMO stdout contains a warning/collision/error token")
        _identifier(row["session_id"], name="session_id")
        if row["session_id"] != f"{run_id}-{route_id}":
            raise DBSV0206Error("session ID is not the exact run/route derivation")
        if type(row["process_id"]) is not str or _PROCESS_ID.fullmatch(row["process_id"]) is None:
            raise DBSV0206Error("session process identity differs")
        if row["session_id"] in session_ids or row["process_id"] in process_ids:
            raise DBSV0206Error("session or process identity was reused")
        session_ids.add(row["session_id"])
        process_ids.add(row["process_id"])
        expected_context = {
            "compiled_network_sha256": _sha(compiled_network),
            "contract_sha256": CONTRACT_SHA256,
            "fixture_manifest_sha256": fixture.manifest_sha256,
            "process_id": row["process_id"],
            "role_id": receipt["role_id"],
            "route_id": route_id,
            "route_xml_sha256": row["route_xml_sha256"],
            "run_id": run_id,
            "runtime_receipt_sha256": _sha(runtime_receipt_raw),
            "schema_version": TRACE_CONTEXT_SCHEMA,
            "session_id": row["session_id"],
            "source_commit": source_commit,
        }
        if row["trace_context"] != expected_context or row[
            "trace_context_sha256"
        ] != trace_context_sha256(expected_context):
            raise DBSV0206Error("session trace context differs")
        trace = _binary(row["traci_trace"], name=f"{route_id} TraCI trace", maximum=MAX_TRACE_BYTES)
        native = _binary(
            row["native_trace"], name=f"{route_id} native trace", maximum=MAX_TRACE_BYTES
        )
        report = verify_session_trace(
            trace,
            native,
            compiled_network_raw=compiled_network,
            context=expected_context,
            contract_raw=contract_bytes,
        )
        session_reports.append(report)
        all_movement_ids.update(report["covered_movement_ids"])
    expected_movements = {row["movement_id"] for row in contract["movements"]}
    if all_movement_ids != expected_movements:
        raise DBSV0206Error("paired route sessions do not cover all twelve internal vias")
    result = object.__new__(VerifiedDBSV0206Observation)
    object.__setattr__(result, "_artifact_sha256", _sha(receipt_raw))
    object.__setattr__(result, "_campaign_id", campaign_id)
    object.__setattr__(result, "_machine_fingerprint", _sha(_canonical(expected_machine_context)))
    object.__setattr__(result, "_role_id", receipt["role_id"])
    object.__setattr__(result, "_run_id", run_id)
    normalized_reports = [
        {
            key: report[key]
            for key in (
                "departure_time_ms",
                "external_source_state_count",
                "last_observed_time_ms",
                "movement_sample_counts",
                "ordered_movement_ids",
                "route_id",
                "session_checks",
                "state_observation_count",
                "state_sequence_sha256",
                "trace_call_count",
            )
        }
        for report in session_reports
    ]
    object.__setattr__(result, "_session_semantics_sha256", _sha(_canonical(normalized_reports)))
    object.__setattr__(result, "_source_commit", source_commit)
    return result


def verify_failure_evidence_bytes(
    raw: bytes,
    *,
    expected_campaign_id: str,
    expected_fixture_archive_sha256: str,
    expected_role_id: str,
    expected_run_id: str,
    expected_runtime_receipt_sha256: str,
    source_commit: str,
) -> dict[str, Any]:
    """Verify one non-adversarial collector-observed failure snapshot; never PASS."""

    receipt = _json(raw, name="DB-SV02--06 failure evidence", maximum=MAX_FAILURE_BYTES)
    expected = {
        "campaign_id",
        "collector",
        "contract_sha256",
        "domain_scope",
        "error",
        "failure_receipt_sha256",
        "gate_ids",
        "expected_fixture_archive_sha256",
        "expected_runtime_receipt_sha256",
        "inventory_sha256",
        "retention_policy",
        "retained_files",
        "role_id",
        "run_id",
        "schema_version",
        "snapshot_scan_completed",
        "snapshot_scope",
        "source_commit",
        "status",
        "total_embedded_bytes",
        "work_file_count",
    }
    _keys(receipt, expected, name="failure evidence")
    preimage = dict(receipt)
    embedded = _digest(preimage.pop("failure_receipt_sha256"), name="failure receipt SHA")
    if _sha(_canonical(preimage)) != embedded:
        raise DBSV0206Error("failure evidence self-hash differs")
    if (
        receipt["schema_version"] != FAILURE_SCHEMA
        or receipt["status"] != "SERVER_CAPTURE_FAILED"
        or receipt["contract_sha256"] != CONTRACT_SHA256
        or receipt["domain_scope"] != "road_transportation_network_only"
        or receipt["gate_ids"] != list(GATE_IDS)
        or receipt["role_id"] not in ROLE_IDS
        or receipt["snapshot_scan_completed"] is not True
        or receipt["snapshot_scope"] != "COLLECTOR_OBSERVED_FINAL_DIRECTORY_STATE_NON_ADVERSARIAL"
        or receipt["retention_policy"] != "ALL_REGULAR_FILES_OBSERVED_AT_FINAL_SCAN"
        or receipt["campaign_id"]
        != _identifier(expected_campaign_id, name="expected failure campaign_id")
        or receipt["role_id"] != expected_role_id
        or receipt["run_id"] != _identifier(expected_run_id, name="expected failure run_id")
        or receipt["source_commit"] != _commit(source_commit)
        or receipt["expected_fixture_archive_sha256"]
        != _digest(
            expected_fixture_archive_sha256,
            name="expected failure fixture archive SHA-256",
        )
        or receipt["expected_runtime_receipt_sha256"]
        != _digest(
            expected_runtime_receipt_sha256,
            name="expected failure runtime receipt SHA-256",
        )
    ):
        raise DBSV0206Error("failure evidence identity/status differs")
    if expected_role_id not in ROLE_IDS:
        raise DBSV0206Error("expected failure role is outside the frozen universe")
    collector = _keys(
        receipt["collector"], {"actual_source", "expected_source_sha256"}, name="failure collector"
    )
    if (
        collector["actual_source"] != _collector_identity()
        or collector["expected_source_sha256"] != COLLECTOR_SHA256
    ):
        raise DBSV0206Error("failure collector identity differs")
    error = _keys(receipt["error"], {"message", "stage", "type"}, name="failure error")
    if any(type(error[field]) is not str or not error[field] for field in error):
        raise DBSV0206Error("failure error record is incomplete")
    if error["stage"] not in {
        "FIXTURE_RUNTIME_NETCONVERT_AND_TRACI_CAPTURE",
        "SUCCESS_RECEIPT_DURABILITY",
    }:
        raise DBSV0206Error("failure stage is outside the frozen stage universe")
    files = _array(receipt["retained_files"], name="retained failure files")
    count = _integer(receipt["work_file_count"], name="work file count")
    total = _integer(receipt["total_embedded_bytes"], name="total embedded bytes")
    if count != len(files) or count < 1 or count > 10_000 or total > 64_000_000:
        raise DBSV0206Error("failure work-file count differs")
    paths: list[str] = []
    decoded_total = 0
    for index, item in enumerate(files):
        row = _keys(item, {"content", "relative_path"}, name=f"failure file {index}")
        paths.append(_safe_path(row["relative_path"], name="failure relative path"))
        decoded_total += len(
            _binary(row["content"], name=f"failure file {index}", maximum=MAX_FAILURE_BYTES)
        )
    if paths != sorted(paths) or len(paths) != len(set(paths)) or decoded_total != total:
        raise DBSV0206Error("failure file order/universe/total differs")
    inventory = [
        {
            "byte_count": item["content"]["byte_count"],
            "relative_path": item["relative_path"],
            "sha256": item["content"]["sha256"],
        }
        for item in files
    ]
    if _digest(receipt["inventory_sha256"], name="failure inventory SHA-256") != _sha(
        _canonical(inventory)
    ):
        raise DBSV0206Error("failure evidence inventory hash differs")
    retained_by_path = {
        item["relative_path"]: _binary(
            item["content"], name=f"retained {item['relative_path']}", maximum=MAX_FAILURE_BYTES
        )
        for item in files
    }
    if "preflight.json" not in retained_by_path:
        raise DBSV0206Error("failure snapshot lacks the pre-created preflight record")
    preflight = _json(
        retained_by_path["preflight.json"],
        name="failure preflight",
        maximum=100_000,
    )
    if preflight != {
        "campaign_id": expected_campaign_id,
        "contract_sha256": CONTRACT_SHA256,
        "expected_collector_sha256": COLLECTOR_SHA256,
        "expected_fixture_archive_sha256": expected_fixture_archive_sha256,
        "expected_runtime_receipt_sha256": expected_runtime_receipt_sha256,
        "role_id": expected_role_id,
        "run_id": expected_run_id,
        "schema_version": "T2-DB-SV02-SV06-PREFLIGHT-v0.1.0",
        "source_commit": source_commit,
    }:
        raise DBSV0206Error("failure preflight binding differs")
    return {
        "artifact_sha256": _sha(raw),
        "gate_status": "HOLD",
        "retained_file_count": count,
        "status": "VERIFIED_COLLECTOR_OBSERVED_SNAPSHOT_NOT_PASS",
    }


class VerifiedDBSV0206Pair:
    __slots__ = (
        "_campaign_id",
        "_compatibility_machine_fingerprint",
        "_compatibility_semantics_sha256",
        "_compatibility_sha256",
        "_reference_machine_fingerprint",
        "_reference_semantics_sha256",
        "_reference_sha256",
        "_run_id",
        "_source_commit",
    )

    def __new__(cls, *_args: object, **_kwargs: object) -> object:
        raise TypeError("VerifiedDBSV0206Pair is verifier-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError("VerifiedDBSV0206Pair is immutable")

    @property
    def status(self) -> str:
        return "DIAGNOSTIC_PAIRED_REPLAY_COMPLETE_HOLD"

    @property
    def gate_ids(self) -> tuple[str, ...]:
        return GATE_IDS

    @property
    def research_execution_authorized(self) -> bool:
        return False

    def canonical_json_bytes(self) -> bytes:
        payload: dict[str, Any] = {
            "campaign_id": self._campaign_id,
            "claim_scope": ("SUMO_1_25_HOST_A_VS_SUMO_1_18_HOST_B_COMBINATION_COMPATIBILITY_ONLY"),
            "compatibility_artifact_sha256": self._compatibility_sha256,
            "compatibility_machine_fingerprint": self._compatibility_machine_fingerprint,
            "compatibility_role_id": COMPATIBILITY_ROLE_ID,
            "compatibility_session_semantics_sha256": (self._compatibility_semantics_sha256),
            "contract_sha256": CONTRACT_SHA256,
            "gate_ids": list(GATE_IDS),
            "gate_statuses": [{"gate_id": gate_id, "status": "NOT_RUN"} for gate_id in GATE_IDS],
            "formal_blockers": [
                "CURRENT_COLLECTOR_PROCESS_EXECUTED_RUNTIME_BINDING_UNIMPLEMENTED",
                "TRUSTED_LAUNCHER_SOURCE_AND_CONSUMPTION_CLOSURE_UNIMPLEMENTED",
            ],
            "machine_effect_identifiable": False,
            "machine_effect_status": ("MACHINE_EFFECT_NOT_IDENTIFIABLE_FROM_CONFOUNDED_ROLE_PAIR"),
            "reference_artifact_sha256": self._reference_sha256,
            "reference_machine_fingerprint": self._reference_machine_fingerprint,
            "reference_role_id": REFERENCE_ROLE_ID,
            "reference_session_semantics_sha256": self._reference_semantics_sha256,
            "research_execution_authorized": False,
            "run_id": self._run_id,
            "schema_version": PAIR_SCHEMA,
            "source_commit": self._source_commit,
            "status": "DIAGNOSTIC_PAIRED_REPLAY_COMPLETE_HOLD",
        }
        payload["paired_verdict_sha256"] = _sha(_canonical(payload))
        return _canonical(payload)


def aggregate_pair(
    reference: VerifiedDBSV0206Observation,
    compatibility: VerifiedDBSV0206Observation,
) -> VerifiedDBSV0206Pair:
    del reference, compatibility
    raise TypeError(
        "object aggregation is non-authoritative; use verify_paired_observation_bytes "
        "to replay both raw evidence sets in one call"
    )


def verify_paired_observation_bytes(
    reference_receipt_raw: bytes,
    reference_runtime_receipt_raw: bytes,
    reference_runtime_deployment_manifest_raw: bytes,
    compatibility_receipt_raw: bytes,
    compatibility_runtime_receipt_raw: bytes,
    compatibility_runtime_deployment_manifest_raw: bytes,
    *,
    expected_campaign_id: str,
    expected_run_id: str,
    source_commit: str,
    runtime_lock_raw: bytes | None = None,
    contract_raw: bytes | None = None,
) -> VerifiedDBSV0206Pair:
    """Replay both raw primary-role evidence sets before issuing a pair result."""

    reference = verify_observation_bytes(
        reference_receipt_raw,
        reference_runtime_receipt_raw,
        reference_runtime_deployment_manifest_raw,
        expected_campaign_id=expected_campaign_id,
        expected_run_id=expected_run_id,
        source_commit=source_commit,
        runtime_lock_raw=runtime_lock_raw,
        contract_raw=contract_raw,
    )
    compatibility = verify_observation_bytes(
        compatibility_receipt_raw,
        compatibility_runtime_receipt_raw,
        compatibility_runtime_deployment_manifest_raw,
        expected_campaign_id=expected_campaign_id,
        expected_run_id=expected_run_id,
        source_commit=source_commit,
        runtime_lock_raw=runtime_lock_raw,
        contract_raw=contract_raw,
    )
    if (
        reference.role_id != REFERENCE_ROLE_ID
        or compatibility.role_id != COMPATIBILITY_ROLE_ID
        or reference.source_commit != compatibility.source_commit
        or reference.campaign_id != compatibility.campaign_id
        or reference.run_id != compatibility.run_id
        or reference.artifact_sha256 == compatibility.artifact_sha256
        or reference.machine_fingerprint == compatibility.machine_fingerprint
    ):
        raise DBSV0206Error("raw-replayed primary-role pair identity differs")
    result = object.__new__(VerifiedDBSV0206Pair)
    object.__setattr__(result, "_campaign_id", reference.campaign_id)
    object.__setattr__(result, "_reference_sha256", reference.artifact_sha256)
    object.__setattr__(result, "_compatibility_sha256", compatibility.artifact_sha256)
    object.__setattr__(result, "_reference_machine_fingerprint", reference.machine_fingerprint)
    object.__setattr__(
        result, "_compatibility_machine_fingerprint", compatibility.machine_fingerprint
    )
    object.__setattr__(result, "_reference_semantics_sha256", reference.session_semantics_sha256)
    object.__setattr__(
        result,
        "_compatibility_semantics_sha256",
        compatibility.session_semantics_sha256,
    )
    object.__setattr__(result, "_run_id", reference.run_id)
    object.__setattr__(result, "_source_commit", reference.source_commit)
    return result


__all__ = [
    "COLLECTOR_SHA256",
    "COMPATIBILITY_ROLE_ID",
    "CROSS_HOST_ROLE_ID",
    "CONTRACT_PATH",
    "CONTRACT_SHA256",
    "DBSV0206Error",
    "DBSV0206Fixture",
    "GATE_IDS",
    "REFERENCE_ROLE_ID",
    "PRIMARY_ROLE_IDS",
    "ROLE_IDS",
    "ROUTE_IDS",
    "VerifiedDBSV0206Observation",
    "VerifiedDBSV0206Pair",
    "aggregate_pair",
    "binary_record",
    "build_fixture",
    "decode_trace_value",
    "encode_trace_value",
    "expected_native_trace",
    "load_contract",
    "parse_trace",
    "trace_context_sha256",
    "verify_failure_evidence_bytes",
    "verify_observation_bytes",
    "verify_paired_observation_bytes",
    "verify_session_trace",
]

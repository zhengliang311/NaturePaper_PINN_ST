"""Frozen DB-SV01 fixtures and fail-closed zero-step evidence verification.

This module is pure Python.  It neither imports TraCI nor starts SUMO.  Fixture
generation projects the twelve authorized v0.5 demand bundles into canonical
route XML and binds one already-verified server-runtime receipt.  Receipt
verification regenerates that fixture and derives only the DB-SV01 parse/load
and observable-readback verdict; it never grants campaign execution.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from pathlib import PurePosixPath
from types import MappingProxyType
from typing import Any, Mapping

from . import demand_v05, route_xml_v05, toy_assets
from .netconvert_validation import validate_compiled_network_xml
from .server_runtime_attestation_v05 import (
    verify_server_runtime_attestation_bytes,
)
from .server_runtime_v05 import FROZEN_RUNTIME_LOCK_PATH


FIXTURE_SCHEMA_VERSION = "T2-DB-SV01-FIXTURE-v0.2.0"
RECEIPT_SCHEMA_VERSION = "T2-DB-SV01-SERVER-OBSERVATION-v0.3.0"
PAIR_SCHEMA_VERSION = "T2-DB-SV01-PAIRED-VERDICT-v0.3.0"
GATE_ID = "DB-SV01"
REFERENCE_ROLE_ID = "GPU1_ISOLATED_SUMO_1_25_REFERENCE"
COMPATIBILITY_ROLE_ID = "GPU2_SYSTEM_SUMO_1_18_COMPATIBILITY"
MAX_RECEIPT_BYTES = 8_000_000
MAX_MANIFEST_BYTES = 2_000_000
_SHA256 = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_COMMIT = re.compile(r"[0-9a-f]{40}\Z", re.ASCII)
_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z", re.ASCII)
_PROCESS_ID = re.compile(
    r"pid-(?P<pid>[1-9][0-9]*)-start-(?P<start_ticks>[1-9][0-9]*)\Z",
    re.ASCII,
)
_VERSION = re.compile(r"\b(?:sumo|netconvert)(?: Version)?\s+([0-9]+\.[0-9]+\.[0-9]+)\b")
_SEMVER = re.compile(r"\b([0-9]+\.[0-9]+\.[0-9]+)\b")
_CONNECT_DIAGNOSTIC_SCHEMA_VERSION = "T2-TRACI-CONNECT-DIAGNOSTICS-v0.1.0"
_COMBINED_STDOUT_SCHEMA_VERSION = "T2-SUMO-AND-TRACI-STDOUT-EVIDENCE-v0.1.0"
_GETTER_TRACE_SCHEMA_VERSION = "T2-DB-SV01-GETTER-TRACE-RECORD-v0.1.0"
_GETTER_TRACE_CONTEXT_SCHEMA_VERSION = "T2-DB-SV01-GETTER-TRACE-CONTEXT-v0.1.0"
_MAX_TRACE_SEQUENCE_ITEMS = 2_500
_MAX_TRACE_STRING_BYTES = 4_096
_MAX_TRACE_VALUE_DEPTH = 4
_CASE_SPECS = (
    ("NOMINAL", 26082701),
    ("NOMINAL", 26082702),
    *(("NOMINAL", seed) for seed in range(26082811, 26082816)),
    *(("HIGH", seed) for seed in range(26082811, 26082816)),
)
_ROUTE_IDS = (
    "LL_DIRECT",
    "LL_VIA_UPPER",
    "LU_VIA_X1",
    "LU_VIA_X2",
    "UL_VIA_X1",
    "UL_VIA_X2",
    "UU_DIRECT",
    "UU_VIA_LOWER",
)
_NET_INPUTS = (
    "original_two_corridor.nod.xml",
    "original_two_corridor.edg.xml",
    "original_two_corridor.con.xml",
    "original_two_corridor.tll.xml",
)
_NON_OBSERVABLE = (
    "vType.carFollowModel",
    "vType.numeric_XML_lexemes",
    "vehicle.type",
    "vehicle.route",
    "vehicle.depart",
    "vehicle.departLane",
    "vehicle.departPos",
    "vehicle.departSpeed",
    "vehicle.arrivalLane",
    "vehicle.arrivalPos",
    "vehicle.arrivalSpeed",
)
_FLOAT_FIELDS = (
    ("length", "length"),
    ("minGap", "minGap"),
    ("maxSpeed", "maxSpeed"),
    ("accel", "accel"),
    ("decel", "decel"),
    ("emergencyDecel", "emergencyDecel"),
    ("tau", "tau"),
    ("sigma", "sigma"),
    ("speedFactor", "speedFactor"),
    ("speedDev", "speedDev"),
)
_VTYPE_GETTER_METHODS = (
    "getLength",
    "getMinGap",
    "getMaxSpeed",
    "getAccel",
    "getDecel",
    "getEmergencyDecel",
    "getTau",
    "getImperfection",
    "getSpeedFactor",
    "getSpeedDeviation",
)
_SESSION_OPTION_TAIL = (
    "--begin",
    "0",
    "--end",
    "4500",
    "--step-length",
    "0.5",
    "--route-steps",
    "0",
    "--ignore-route-errors",
    "false",
    "--no-internal-links",
    "false",
    "--time-to-teleport",
    "-1",
    "--collision.action",
    "warn",
    "--collision.check-junctions",
    "true",
    "--collision.mingap-factor",
    "1.0",
    "--emergencydecel.warning-threshold",
    "1",
    "--scale",
    "1",
    "--no-step-log",
    "true",
    "--xml-validation",
    "local",
)
_NETCONVERT_OPTION_NAMES = (
    ("--node-files", "original_two_corridor.nod.xml"),
    ("--edge-files", "original_two_corridor.edg.xml"),
    ("--connection-files", "original_two_corridor.con.xml"),
    ("--tllogic-files", "original_two_corridor.tll.xml"),
    ("--output-file", "original_two_corridor.net.xml"),
)
_NETCONVERT_OPTION_TAIL = (
    "--no-turnarounds",
    "true",
    "--offset.disable-normalization",
    "true",
    "--xml-validation",
    "local",
)
_COLLECTOR_SOURCE_PATH = (
    Path(__file__).resolve().parents[3]
    / "scripts"
    / "sumo"
    / "collect_server_db_sv01_v05.py"
)


class DBSV01Error(ValueError):
    """The fixture or raw server receipt is malformed or inconsistent."""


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
    return hashlib.sha256(raw).hexdigest()


def _sha(value: object, *, name: str) -> str:
    if type(value) is not str or _SHA256.fullmatch(value) is None:
        raise DBSV01Error(f"{name} must be lowercase SHA-256 hexadecimal")
    return value


def _commit(value: object, *, name: str = "source_commit") -> str:
    if type(value) is not str or _COMMIT.fullmatch(value) is None:
        raise DBSV01Error(f"{name} must be a full lowercase Git commit")
    return value


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str or _IDENTIFIER.fullmatch(value) is None:
        raise DBSV01Error(f"{name} is not a strict identifier")
    return value


def _integer(value: object, *, name: str, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise DBSV01Error(f"{name} must be an exact integer >= {minimum}")
    return value


def _boolean(value: object, *, name: str) -> bool:
    if type(value) is not bool:
        raise DBSV01Error(f"{name} must be an exact boolean")
    return value


def _object(value: object, *, name: str) -> dict[str, Any]:
    if type(value) is not dict or any(type(key) is not str for key in value):
        raise DBSV01Error(f"{name} must be an exact string-keyed object")
    return value


def _array(value: object, *, name: str) -> list[Any]:
    if type(value) is not list:
        raise DBSV01Error(f"{name} must be an exact array")
    return value


def _keys(value: object, expected: set[str] | tuple[str, ...], *, name: str) -> dict[str, Any]:
    result = _object(value, name=name)
    if set(result) != set(expected):
        raise DBSV01Error(f"{name} has extra or missing keys")
    return result


def _strict_json(raw: object, *, name: str, maximum: int) -> dict[str, Any]:
    if type(raw) is not bytes or not 1 <= len(raw) <= maximum:
        raise DBSV01Error(f"{name} must be bounded exact bytes")
    if not raw.endswith(b"\n") or raw.startswith(b"\xef\xbb\xbf"):
        raise DBSV01Error(f"{name} must be canonical UTF-8 JSON")

    def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise DBSV01Error(f"{name} has a duplicate key")
            result[key] = value
        return result

    def reject(token: str) -> None:
        raise DBSV01Error(f"{name} contains non-finite number {token}")

    try:
        value = json.loads(raw, object_pairs_hook=unique, parse_constant=reject)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise DBSV01Error(f"{name} is not strict JSON") from error
    result = _object(value, name=name)
    if _canonical_json(result) != raw:
        raise DBSV01Error(f"{name} is not canonical JSON")
    return result


def _deployment_manifest(raw: bytes, *, source_commit: str) -> dict[str, Any]:
    value = _strict_json(raw, name="runtime deployment manifest", maximum=MAX_MANIFEST_BYTES)
    if (
        value.get("schema_version")
        != "T2-SUMO-RUNTIME-DEPLOYMENT-MANIFEST-v0.1.0"
        or value.get("git_commit") != source_commit
    ):
        raise DBSV01Error("runtime deployment manifest identity differs")
    _identifier(value.get("run_id"), name="runtime attestation run_id")
    return value


def _runtime_receipt(
    raw: bytes,
    *,
    runtime_lock_raw: bytes,
    deployment: Mapping[str, Any],
) -> Any:
    try:
        verified = verify_server_runtime_attestation_bytes(runtime_lock_raw, raw)
    except (TypeError, ValueError) as error:
        raise DBSV01Error("runtime receipt failed production verification") from error
    if (
        not verified.is_server_capture
        or verified.run_id != deployment["run_id"]
        or verified.gate_statuses
        != tuple((f"T2-RUNTIME-SV{index:02d}", "PASS") for index in range(1, 5))
    ):
        raise DBSV01Error("runtime receipt is not a passing server capture")
    return verified


def _runtime_component_identity(
    runtime_receipt: Mapping[str, Any],
    component_id: str,
) -> dict[str, Any]:
    rows = _array(
        runtime_receipt.get("artifact_evidence"),
        name="runtime artifact evidence",
    )
    matches = [
        row
        for row in rows
        if type(row) is dict and row.get("component_id") == component_id
    ]
    if len(matches) != 1:
        raise DBSV01Error(f"runtime receipt lacks unique {component_id} evidence")
    row = matches[0]
    byte_count = _integer(
        row.get("final_byte_count"),
        name=f"runtime {component_id} final_byte_count",
        minimum=1,
    )
    sha256 = _sha(
        row.get("final_sha256"),
        name=f"runtime {component_id} final_sha256",
    )
    realpath = row.get("realpath")
    version = row.get("version_first_line")
    if (
        type(realpath) is not str
        or not realpath
        or type(version) is not str
        or not version
    ):
        raise DBSV01Error(f"runtime {component_id} identity is incomplete")
    return {
        "byte_count": byte_count,
        "realpath": realpath,
        "sha256": sha256,
        "version_first_line": version,
    }


def _runtime_import_identity(
    runtime_receipt: Mapping[str, Any],
    module_name: str,
) -> dict[str, Any]:
    rows = _array(
        runtime_receipt.get("import_evidence"),
        name="runtime import evidence",
    )
    matches = [
        row
        for row in rows
        if type(row) is dict and row.get("module") == module_name
    ]
    if len(matches) != 1:
        raise DBSV01Error(f"runtime receipt lacks unique {module_name} import evidence")
    row = matches[0]
    byte_count = _integer(
        row.get("final_origin_byte_count"),
        name=f"runtime {module_name} final_origin_byte_count",
        minimum=1,
    )
    sha256 = _sha(
        row.get("final_origin_sha256"),
        name=f"runtime {module_name} final_origin_sha256",
    )
    realpath = row.get("final_origin_realpath")
    if type(realpath) is not str or not realpath:
        raise DBSV01Error(f"runtime {module_name} import path is incomplete")
    return {"byte_count": byte_count, "realpath": realpath, "sha256": sha256}


def _controlled_collector_identity() -> dict[str, Any]:
    path = _COLLECTOR_SOURCE_PATH
    if path.is_symlink() or not path.is_file():
        raise DBSV01Error("controlled DB-SV01 collector source is unavailable")
    try:
        before = path.stat()
        raw = path.read_bytes()
        after = path.stat()
    except OSError as error:
        raise DBSV01Error("cannot read controlled DB-SV01 collector source") from error
    identity = lambda row: (row.st_dev, row.st_ino, row.st_size, row.st_mtime_ns)
    if (
        not 1 <= len(raw) <= 1_000_000
        or identity(before) != identity(after)
        or len(raw) != before.st_size
    ):
        raise DBSV01Error("controlled DB-SV01 collector source changed during read")
    return {"byte_count": len(raw), "sha256": _sha256(raw)}


def _linux_path(value: object, *, name: str, basename: str) -> str:
    if type(value) is not str or "\x00" in value:
        raise DBSV01Error(f"{name} must be an exact Linux path")
    path = PurePosixPath(value)
    if not path.is_absolute() or ".." in path.parts or path.name != basename:
        raise DBSV01Error(f"{name} differs from the frozen path grammar")
    return value


def _verify_netconvert_arguments(value: object) -> None:
    arguments = _array(value, name="netconvert arguments")
    if any(type(item) is not str for item in arguments):
        raise DBSV01Error("netconvert arguments must be exact strings")
    expected_length = 2 * len(_NETCONVERT_OPTION_NAMES) + len(
        _NETCONVERT_OPTION_TAIL
    )
    if len(arguments) != expected_length:
        raise DBSV01Error("netconvert argument cardinality differs")
    cursor = 0
    for option, basename in _NETCONVERT_OPTION_NAMES:
        if arguments[cursor] != option:
            raise DBSV01Error("netconvert argument order differs")
        _linux_path(
            arguments[cursor + 1],
            name=f"netconvert {option} path",
            basename=basename,
        )
        cursor += 2
    if tuple(arguments[cursor:]) != _NETCONVERT_OPTION_TAIL:
        raise DBSV01Error("netconvert fixed option tail differs")


def _case_record(profile_id: str, seed: int) -> tuple[dict[str, Any], bytes]:
    bundle = demand_v05.generate_demand_route_bundle(
        profile_id,
        seed,
        expected_contract_artifact_sha256=demand_v05.FROZEN_CONTRACT_ARTIFACT_SHA256,
    )
    route = route_xml_v05.render_route_xml_v05(bundle.canonical_json_bytes())
    preimage = bundle.preimage
    vehicle_type = preimage["vehicle_type_record"]
    field_map = {
        "type_id": "type_id",
        "vClass": "vClass",
        "carFollowModel": "carFollowModel",
        "length": "length_m_decimal",
        "minGap": "minGap_m_decimal",
        "maxSpeed": "maxSpeed_mps_decimal",
        "accel": "accel_mps2_decimal",
        "decel": "decel_mps2_decimal",
        "emergencyDecel": "emergencyDecel_mps2_decimal",
        "tau": "tau_seconds_decimal",
        "sigma": "sigma_decimal",
        "speedFactor": "speedFactor_decimal",
        "speedDev": "speedDev_decimal",
    }
    case_id = f"{profile_id}-{seed}"
    record = {
        "case_id": case_id,
        "demand_route_bundle_sha256": bundle.demand_route_bundle_sha256,
        "profile_id": profile_id,
        "route_records": [
            {"edge_ids": list(row["edge_ids"]), "route_id": row["route_id"]}
            for row in preimage["route_records"]
        ],
        "route_xml_byte_count": len(route.canonical_xml_bytes),
        "route_xml_relative_path": f"route_cases/{case_id}.rou.xml",
        "route_xml_sha256": route.route_xml_sha256,
        "seed": seed,
        "vehicle_ids": [row["vehicle_id"] for row in preimage["planned_vehicle_records"]],
        "vehicle_type": {
            output: vehicle_type[source] for output, source in field_map.items()
        },
    }
    return record, route.canonical_xml_bytes


@dataclass(frozen=True, slots=True)
class DBSV01Fixture:
    """Canonical closed fixture files for one attested server role."""

    files: Mapping[str, bytes]
    manifest_sha256: str
    role_id: str
    runtime_capture_id: str
    runtime_capture_sequence: int

    def __post_init__(self) -> None:
        if type(self.files) is not MappingProxyType:
            raise TypeError("files must be a read-only mapping")
        if any(
            type(key) is not str or type(value) is not bytes
            for key, value in self.files.items()
        ):
            raise TypeError("fixture files must be exact names and bytes")
        _sha(self.manifest_sha256, name="manifest_sha256")
        _identifier(self.role_id, name="role_id")
        _identifier(self.runtime_capture_id, name="runtime_capture_id")
        _integer(self.runtime_capture_sequence, name="runtime_capture_sequence", minimum=1)


def build_db_sv01_fixture(
    runtime_receipt_raw: bytes,
    runtime_deployment_manifest_raw: bytes,
    *,
    source_commit: str,
    runtime_lock_raw: bytes | None = None,
) -> DBSV01Fixture:
    """Regenerate all twelve demand cases and bind one runtime server capture."""

    commit = _commit(source_commit)
    deployment = _deployment_manifest(runtime_deployment_manifest_raw, source_commit=commit)
    lock_raw = (
        FROZEN_RUNTIME_LOCK_PATH.read_bytes()
        if runtime_lock_raw is None
        else runtime_lock_raw
    )
    verified = _runtime_receipt(
        runtime_receipt_raw,
        runtime_lock_raw=lock_raw,
        deployment=deployment,
    )
    assets = toy_assets.original_two_corridor_asset_bytes()
    files: dict[str, bytes] = {name: assets[name] for name in _NET_INPUTS}
    files["runtime_deployment_manifest.json"] = runtime_deployment_manifest_raw
    files["runtime_receipt.json"] = runtime_receipt_raw
    cases: list[dict[str, Any]] = []
    for profile_id, seed in _CASE_SPECS:
        record, route_raw = _case_record(profile_id, seed)
        cases.append(record)
        files[record["route_xml_relative_path"]] = route_raw
    manifest: dict[str, Any] = {
        "authority_projection_sha256": (
            demand_v05.FROZEN_AUTHORITY_PROJECTION_ARTIFACT_SHA256
        ),
        "cases": cases,
        "contract_artifact_sha256": demand_v05.FROZEN_CONTRACT_ARTIFACT_SHA256,
        "files": [
            {
                "byte_count": len(raw),
                "relative_path": name,
                "sha256": _sha256(raw),
            }
            for name, raw in files.items()
        ],
        "runtime_deployment_manifest_sha256": _sha256(
            runtime_deployment_manifest_raw
        ),
        "runtime_receipt_sha256": _sha256(runtime_receipt_raw),
        "schema_version": FIXTURE_SCHEMA_VERSION,
        "source_commit": commit,
        "structural_contract_artifact_sha256": (
            demand_v05.FROZEN_STRUCTURAL_CONTRACT_ARTIFACT_SHA256
        ),
    }
    manifest["fixture_payload_sha256"] = _sha256(_canonical_json(manifest))
    manifest_raw = _canonical_json(manifest)
    result = {"fixture_manifest.json": manifest_raw, **files}
    return DBSV01Fixture(
        MappingProxyType(result),
        _sha256(manifest_raw),
        verified.role_id,
        verified.capture_id,
        verified.capture_sequence,
    )


def _text_record(value: object, *, name: str, maximum: int) -> str:
    row = _keys(value, ("byte_count", "sha256", "text"), name=name)
    text = row["text"]
    if type(text) is not str:
        raise DBSV01Error(f"{name}.text must be an exact string")
    raw = text.encode("utf-8", errors="strict")
    if (
        len(raw) > maximum
        or _integer(row["byte_count"], name=f"{name}.byte_count") != len(raw)
        or _sha(row["sha256"], name=f"{name}.sha256") != _sha256(raw)
    ):
        raise DBSV01Error(f"{name} byte binding differs")
    return text


def _decode_getter_trace_value(
    value: object,
    *,
    name: str,
    depth: int = 0,
) -> object:
    if depth > _MAX_TRACE_VALUE_DEPTH:
        raise DBSV01Error(f"{name} exceeds its depth bound")
    row = _keys(value, ("kind", "value"), name=name)
    kind = row["kind"]
    item = row["value"]
    if kind == "null":
        if item is not None:
            raise DBSV01Error(f"{name} null value differs")
        return None
    if kind == "boolean":
        return _boolean(item, name=f"{name}.value")
    if kind == "integer":
        if type(item) is not int or not -(1 << 63) <= item < (1 << 63):
            raise DBSV01Error(f"{name} integer exceeds its bound")
        return item
    if kind == "binary64":
        if type(item) is not str:
            raise DBSV01Error(f"{name} binary64 value must be a string")
        try:
            parsed = float.fromhex(item)
        except ValueError as error:
            raise DBSV01Error(f"{name} binary64 value is invalid") from error
        if not math.isfinite(parsed) or parsed.hex() != item:
            raise DBSV01Error(f"{name} binary64 value is not canonical finite hex")
        return parsed
    if kind == "string":
        if (
            type(item) is not str
            or len(item.encode("utf-8", errors="strict")) > _MAX_TRACE_STRING_BYTES
        ):
            raise DBSV01Error(f"{name} string exceeds its byte bound")
        return item
    if kind == "sequence":
        items = _array(item, name=f"{name}.value")
        if len(items) > _MAX_TRACE_SEQUENCE_ITEMS:
            raise DBSV01Error(f"{name} sequence exceeds its item bound")
        return [
            _decode_getter_trace_value(
                child,
                name=f"{name}.value[{index}]",
                depth=depth + 1,
            )
            for index, child in enumerate(items)
        ]
    raise DBSV01Error(f"{name} kind differs")


def _trace_string_sequence(value: object, *, name: str) -> list[str]:
    values = _array(value, name=name)
    if any(type(item) is not str for item in values) or len(set(values)) != len(values):
        raise DBSV01Error(f"{name} contains invalid or duplicate strings")
    return values


def _expected_getter_calls(
    expected: Mapping[str, Any],
) -> tuple[tuple[str, tuple[object, ...]], ...]:
    type_id = expected["vehicle_type"]["type_id"]
    calls: list[tuple[str, tuple[object, ...]]] = [
        ("connection.getVersion", ()),
        ("simulation.getTime", ()),
        ("route.getIDList", ()),
    ]
    calls.extend(("route.getEdges", (route_id,)) for route_id in _ROUTE_IDS)
    calls.append(("vehicletype.getIDList", ()))
    calls.extend(
        (f"vehicletype.{method_name}", (type_id,))
        for method_name in _VTYPE_GETTER_METHODS
    )
    calls.extend(
        (
            ("vehicletype.getVehicleClass", (type_id,)),
            ("vehicle.getLoadedIDList", ()),
            ("vehicle.getIDList", ()),
            ("simulation.getDepartedIDList", ()),
            ("simulation.getTime", ()),
        )
    )
    return tuple(calls)


def _encode_getter_trace_value(value: object, *, depth: int = 0) -> dict[str, Any]:
    if depth > _MAX_TRACE_VALUE_DEPTH:
        raise DBSV01Error("TraCI getter context value exceeds its depth bound")
    if value is None:
        return {"kind": "null", "value": None}
    if type(value) is bool:
        return {"kind": "boolean", "value": value}
    if type(value) is int:
        if not -(1 << 63) <= value < (1 << 63):
            raise DBSV01Error("TraCI getter context integer exceeds its bound")
        return {"kind": "integer", "value": value}
    if type(value) is float:
        if not math.isfinite(value):
            raise DBSV01Error("TraCI getter context contains a non-finite float")
        return {"kind": "binary64", "value": value.hex()}
    if type(value) is str:
        if len(value.encode("utf-8", errors="strict")) > _MAX_TRACE_STRING_BYTES:
            raise DBSV01Error("TraCI getter context string exceeds its byte bound")
        return {"kind": "string", "value": value}
    if isinstance(value, (list, tuple)):
        if len(value) > _MAX_TRACE_SEQUENCE_ITEMS:
            raise DBSV01Error("TraCI getter context sequence exceeds its item bound")
        return {
            "kind": "sequence",
            "value": [
                _encode_getter_trace_value(item, depth=depth + 1) for item in value
            ],
        }
    raise DBSV01Error("TraCI getter context contains an unsupported value type")


def _getter_trace_context_sha256(
    *,
    execution_context: Mapping[str, Any],
    expected: Mapping[str, Any],
    expected_calls: tuple[tuple[str, tuple[object, ...]], ...],
    process_id: str,
) -> str:
    bound_execution_context = _keys(
        execution_context,
        (
            "compiled_network_sha256",
            "role_id",
            "run_id",
            "runtime_receipt_sha256",
            "source_commit",
        ),
        name="TraCI getter trace execution context",
    )
    _sha(
        bound_execution_context["compiled_network_sha256"],
        name="compiled network SHA-256",
    )
    _identifier(bound_execution_context["role_id"], name="role_id")
    _identifier(bound_execution_context["run_id"], name="run_id")
    _sha(
        bound_execution_context["runtime_receipt_sha256"],
        name="runtime receipt SHA-256",
    )
    _commit(bound_execution_context["source_commit"])
    return _sha256(
        _canonical_json(
            {
                "case_id": expected["case_id"],
                "demand_route_bundle_sha256": expected[
                    "demand_route_bundle_sha256"
                ],
                "execution_context": bound_execution_context,
                "getter_allowlist": [
                    {
                        "arguments": [
                            _encode_getter_trace_value(value)
                            for value in arguments
                        ],
                        "method": method,
                    }
                    for method, arguments in expected_calls
                ],
                "process_id": process_id,
                "route_xml_sha256": expected["route_xml_sha256"],
                "schema_version": _GETTER_TRACE_CONTEXT_SCHEMA_VERSION,
            }
        )
    )


def _expected_native_trace(expected: Mapping[str, Any]) -> str:
    type_id = expected["vehicle_type"]["type_id"]
    lines = [
        "traci.simulation.getTime()",
        "traci.route.getIDList()",
        *(f"traci.route.getEdges({route_id!r})" for route_id in _ROUTE_IDS),
        "traci.vehicletype.getIDList()",
        *(
            f"traci.vehicletype.{method_name}({type_id!r})"
            for method_name in _VTYPE_GETTER_METHODS
        ),
        f"traci.vehicletype.getVehicleClass({type_id!r})",
        "traci.vehicle.getLoadedIDList()",
        "traci.vehicle.getIDList()",
        "traci.simulation.getDepartedIDList()",
        "traci.simulation.getTime()",
        "traci.close()",
    ]
    return "\n".join(lines) + "\n"


def _verify_native_trace(value: object, *, expected: Mapping[str, Any]) -> None:
    trace = _text_record(
        value,
        name="TraCI bound-domain native trace",
        maximum=512_000,
    )
    if trace != _expected_native_trace(expected):
        raise DBSV01Error("TraCI bound-domain native trace differs from the allowlist")


def _verify_getter_trace(
    value: object,
    *,
    call_count: object,
    context_sha256: object,
    execution_context: Mapping[str, Any],
    expected: Mapping[str, Any],
    head_sha256: object,
    observations: Mapping[str, Any],
    process_id: str,
    record_count: object,
) -> None:
    case_id = expected["case_id"]
    text = _text_record(value, name="TraCI getter trace", maximum=512_000)
    raw = text.encode("utf-8", errors="strict")
    lines = raw.splitlines(keepends=True)
    expected_calls = _expected_getter_calls(expected)
    expected_context_sha256 = _getter_trace_context_sha256(
        execution_context=execution_context,
        expected=expected,
        expected_calls=expected_calls,
        process_id=process_id,
    )
    declared_context_sha256 = _sha(
        context_sha256,
        name="TraCI getter trace context SHA-256",
    )
    declared_head_sha256 = _sha(
        head_sha256,
        name="TraCI getter trace head SHA-256",
    )
    if (
        declared_context_sha256 != expected_context_sha256
        or _integer(call_count, name="TraCI getter call count") != len(expected_calls)
        or _integer(record_count, name="TraCI getter record count")
        != 2 * len(expected_calls)
        or not lines
        or b"".join(lines) != raw
        or any(not line.endswith(b"\n") for line in lines)
        or len(lines) != 2 * len(expected_calls)
    ):
        raise DBSV01Error("TraCI getter trace record universe differs")

    current_head_sha256 = expected_context_sha256
    calls: list[tuple[str, tuple[object, ...], object]] = []
    for call_index, expected_call in enumerate(expected_calls, start=1):
        intent = _keys(
            _strict_json(
                lines[2 * call_index - 2],
                name=f"TraCI getter intent {call_index}",
                maximum=512_000,
            ),
            (
                "arguments",
                "call_index",
                "case_id",
                "context_sha256",
                "method",
                "phase",
                "previous_record_sha256",
                "record_index",
                "record_sha256",
                "schema_version",
            ),
            name=f"TraCI getter intent {call_index}",
        )
        intent_sha256 = _sha(
            intent["record_sha256"],
            name=f"TraCI getter intent {call_index} SHA-256",
        )
        intent_payload = dict(intent)
        del intent_payload["record_sha256"]
        if (
            intent["schema_version"] != _GETTER_TRACE_SCHEMA_VERSION
            or intent["case_id"] != case_id
            or intent["phase"] != "INTENT"
            or type(intent["call_index"]) is not int
            or intent["call_index"] != call_index
            or type(intent["record_index"]) is not int
            or intent["record_index"] != 2 * call_index - 1
            or intent["context_sha256"] != expected_context_sha256
            or intent["previous_record_sha256"] != current_head_sha256
            or _sha256(_canonical_json(intent_payload)) != intent_sha256
        ):
            raise DBSV01Error("TraCI getter intent chain or identity differs")
        method = intent["method"]
        if type(method) is not str:
            raise DBSV01Error("TraCI getter method must be a string")
        arguments = tuple(
            _decode_getter_trace_value(
                argument,
                name=f"TraCI getter intent {call_index} argument {index}",
            )
            for index, argument in enumerate(
                _array(intent["arguments"], name="TraCI getter arguments")
            )
        )
        if (method, arguments) != expected_call:
            raise DBSV01Error("TraCI getter call differs from the exact allowlist")

        receipt = _keys(
            _strict_json(
                lines[2 * call_index - 1],
                name=f"TraCI getter receipt {call_index}",
                maximum=512_000,
            ),
            (
                "call_index",
                "case_id",
                "context_sha256",
                "intent_record_sha256",
                "method",
                "outcome",
                "phase",
                "previous_record_sha256",
                "record_index",
                "record_sha256",
                "result",
                "schema_version",
            ),
            name=f"TraCI getter receipt {call_index}",
        )
        receipt_sha256 = _sha(
            receipt["record_sha256"],
            name=f"TraCI getter receipt {call_index} SHA-256",
        )
        receipt_payload = dict(receipt)
        del receipt_payload["record_sha256"]
        if (
            receipt["schema_version"] != _GETTER_TRACE_SCHEMA_VERSION
            or receipt["case_id"] != case_id
            or receipt["phase"] != "RECEIPT"
            or receipt["outcome"] != "RETURN"
            or type(receipt["call_index"]) is not int
            or receipt["call_index"] != call_index
            or type(receipt["record_index"]) is not int
            or receipt["record_index"] != 2 * call_index
            or receipt["method"] != method
            or receipt["context_sha256"] != expected_context_sha256
            or receipt["intent_record_sha256"] != intent_sha256
            or receipt["previous_record_sha256"] != intent_sha256
            or _sha256(_canonical_json(receipt_payload)) != receipt_sha256
        ):
            raise DBSV01Error("TraCI getter receipt chain or identity differs")
        result = _decode_getter_trace_value(
            receipt["result"],
            name=f"TraCI getter receipt {call_index} result",
        )
        calls.append((method, arguments, result))
        current_head_sha256 = receipt_sha256

    if current_head_sha256 != declared_head_sha256:
        raise DBSV01Error("TraCI getter trace head SHA-256 differs")

    results = [row[2] for row in calls]
    version = _array(results[0], name="TraCI traced version")
    if (
        len(version) != 2
        or type(version[0]) is not int
        or type(version[1]) is not str
        or version[0] != observations["traci_api_version"]
        or version[1] != observations["traci_version_text"]
    ):
        raise DBSV01Error("TraCI traced version differs from observations")
    for result_index, observation_key in (
        (1, "simulation_time_before_getters_float_hex"),
        (26, "simulation_time_after_getters_float_hex"),
    ):
        traced_time = results[result_index]
        if type(traced_time) is not float or traced_time.hex() != observations[observation_key]:
            raise DBSV01Error("TraCI traced time differs from observations")

    traced_route_ids = _trace_string_sequence(results[2], name="traced route IDs")
    if sorted(traced_route_ids) != observations["observed_route_ids"]:
        raise DBSV01Error("TraCI traced route IDs differ from observations")
    expected_routes = {row["route_id"]: row["edge_ids"] for row in expected["route_records"]}
    for offset, route_id in enumerate(_ROUTE_IDS, start=3):
        edges = _trace_string_sequence(results[offset], name=f"traced route {route_id}")
        if edges != expected_routes[route_id]:
            raise DBSV01Error("TraCI traced route edges differ from the fixture")

    traced_type_ids = _trace_string_sequence(results[11], name="traced vehicle type IDs")
    vehicle_type = _object(observations["vehicle_type"], name="vehicle type observations")
    if sorted(traced_type_ids) != vehicle_type["observed_type_ids"]:
        raise DBSV01Error("TraCI traced vehicle type IDs differ from observations")
    float_rows = _array(vehicle_type["float_readback"], name="vehicle type float readback")
    for result_index, float_row in enumerate(float_rows, start=12):
        traced_float = results[result_index]
        if type(traced_float) is not float or traced_float.hex() != float_row["returned_float_hex"]:
            raise DBSV01Error("TraCI traced vehicle type float differs from observations")
    if results[22] != vehicle_type["observed_vClass"]:
        raise DBSV01Error("TraCI traced vehicle class differs from observations")

    for result_index, observation_key, name in (
        (23, "loaded_vehicle_ids", "traced loaded vehicle IDs"),
        (24, "observed_running_vehicle_ids", "traced running vehicle IDs"),
        (25, "observed_departed_vehicle_ids", "traced departed vehicle IDs"),
    ):
        traced_ids = _trace_string_sequence(results[result_index], name=name)
        if sorted(traced_ids) != observations[observation_key]:
            raise DBSV01Error(f"{name} differ from observations")


def _binary_observation_bytes(value: object, *, name: str, maximum: int) -> bytes:
    row = _keys(value, ("base64", "byte_count", "sha256"), name=name)
    encoded = row["base64"]
    if type(encoded) is not str:
        raise DBSV01Error(f"{name}.base64 must be an exact string")
    try:
        encoded_ascii = encoded.encode("ascii", errors="strict")
        raw = base64.b64decode(encoded_ascii, validate=True)
    except (UnicodeEncodeError, binascii.Error, ValueError) as error:
        raise DBSV01Error(f"{name}.base64 is not strict base64") from error
    if base64.b64encode(raw) != encoded_ascii:
        raise DBSV01Error(f"{name}.base64 is not canonical")
    if (
        len(raw) > maximum
        or _integer(row["byte_count"], name=f"{name}.byte_count") != len(raw)
        or _sha(row["sha256"], name=f"{name}.sha256") != _sha256(raw)
    ):
        raise DBSV01Error(f"{name} byte binding differs")
    return raw


def _verify_combined_stdout(value: object, *, process_id: object) -> None:
    process_id = _identifier(process_id, name="SUMO process_id")
    process_match = _PROCESS_ID.fullmatch(process_id)
    if process_match is None:
        raise DBSV01Error("SUMO process_id does not encode a strict PID/start-tick pair")
    process_pid = _integer(
        int(process_match.group("pid")),
        name="SUMO process PID",
        minimum=1,
    )
    _integer(
        int(process_match.group("start_ticks")),
        name="SUMO process start ticks",
        minimum=1,
    )

    text = _text_record(value, name="SUMO stdout", maximum=256_000)
    combined = _keys(
        _strict_json(
            text.encode("utf-8", errors="strict"),
            name="combined SUMO/TraCI stdout evidence",
            maximum=256_000,
        ),
        ("schema_version", "sumo_process_stdout", "traci_connect_diagnostics"),
        name="combined SUMO/TraCI stdout evidence",
    )
    if combined["schema_version"] != _COMBINED_STDOUT_SCHEMA_VERSION:
        raise DBSV01Error("combined SUMO/TraCI stdout schema differs")
    _binary_observation_bytes(
        combined["sumo_process_stdout"],
        name="SUMO process stdout observation",
        maximum=256_000,
    )
    diagnostic_raw = _binary_observation_bytes(
        combined["traci_connect_diagnostics"],
        name="TraCI connect diagnostic observation",
        maximum=256_000,
    )
    diagnostic = _keys(
        _strict_json(
            diagnostic_raw,
            name="TraCI connect diagnostics",
            maximum=256_000,
        ),
        (
            "connection_succeeded",
            "owned_process_pid",
            "proc_argument_bound",
            "retry_stderr",
            "retry_stdout",
            "schema_version",
        ),
        name="TraCI connect diagnostics",
    )
    if diagnostic["schema_version"] != _CONNECT_DIAGNOSTIC_SCHEMA_VERSION:
        raise DBSV01Error("TraCI connect diagnostic schema differs")
    for key in ("connection_succeeded", "proc_argument_bound"):
        if _boolean(diagnostic[key], name=f"TraCI connect diagnostics.{key}") is not True:
            raise DBSV01Error(f"TraCI connect diagnostics {key} is not true")
    if (
        _integer(
            diagnostic["owned_process_pid"],
            name="TraCI connect diagnostics.owned_process_pid",
            minimum=1,
        )
        != process_pid
    ):
        raise DBSV01Error("TraCI connect diagnostic owned PID differs from process_id")
    for stream in ("retry_stdout", "retry_stderr"):
        _binary_observation_bytes(
            diagnostic[stream],
            name=f"TraCI connect diagnostics.{stream}",
            maximum=256_000,
        )


def _case_by_id(manifest: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    cases = _array(manifest.get("cases"), name="fixture cases")
    return {row["case_id"]: row for row in cases}


def _verify_session(
    row: object,
    expected: Mapping[str, Any],
    *,
    expected_sumo_version: str,
    expected_trace_execution_context: Mapping[str, Any] | None = None,
) -> None:
    session = _keys(
        row,
        (
            "case_id",
            "close_error_type",
            "collector_elapsed_monotonic_ns",
            "command_options",
            "demand_route_bundle_sha256",
            "native_load_and_observable_readback_pass",
            "observations",
            "process_id",
            "process_return_code",
            "route_xml_byte_count",
            "route_xml_sha256",
            "stderr",
            "stderr_exactly_empty",
            "stdout",
            "traci_bound_domain_native_trace",
            "traci_bound_domain_native_trace_exact_allowlist_match",
            "traci_getter_call_count",
            "traci_getter_record_count",
            "traci_getter_trace",
            "traci_getter_trace_context_sha256",
            "traci_getter_trace_execution_context",
            "traci_getter_trace_exact_allowlist_match",
            "traci_getter_trace_head_sha256",
        ),
        name="DB-SV01 session",
    )
    if session["case_id"] != expected["case_id"] or session["close_error_type"] is not None:
        raise DBSV01Error("session case or close state differs")
    _integer(session["collector_elapsed_monotonic_ns"], name="elapsed monotonic ns", minimum=1)
    if (
        session["demand_route_bundle_sha256"]
        != expected["demand_route_bundle_sha256"]
        or session["route_xml_sha256"] != expected["route_xml_sha256"]
        or session["route_xml_byte_count"] != expected["route_xml_byte_count"]
        or type(session["process_return_code"]) is not int
        or session["process_return_code"] != 0
    ):
        raise DBSV01Error("session input/process binding differs")
    for key in (
        "native_load_and_observable_readback_pass",
        "stderr_exactly_empty",
        "traci_bound_domain_native_trace_exact_allowlist_match",
        "traci_getter_trace_exact_allowlist_match",
    ):
        if _boolean(session[key], name=key) is not True:
            raise DBSV01Error(f"session {key} is not true")
    trace_execution_context = _keys(
        session["traci_getter_trace_execution_context"],
        (
            "compiled_network_sha256",
            "role_id",
            "run_id",
            "runtime_receipt_sha256",
            "source_commit",
        ),
        name="TraCI getter trace execution context",
    )
    if expected_trace_execution_context is not None:
        expected_execution_context = _keys(
            expected_trace_execution_context,
            (
                "compiled_network_sha256",
                "role_id",
                "run_id",
                "runtime_receipt_sha256",
                "source_commit",
            ),
            name="expected TraCI getter trace execution context",
        )
        if trace_execution_context != expected_execution_context:
            raise DBSV01Error("TraCI getter trace execution context differs")
    command = _array(session["command_options"], name="command options")
    if any(type(value) is not str for value in command):
        raise DBSV01Error("command options must be exact strings")
    if (
        len(command) != 4 + len(_SESSION_OPTION_TAIL)
        or command[0] != "-n"
        or command[2] != "-r"
        or tuple(command[4:]) != _SESSION_OPTION_TAIL
    ):
        raise DBSV01Error("SUMO command option universe/order differs")
    _linux_path(
        command[1],
        name="SUMO compiled network path",
        basename="original_two_corridor.net.xml",
    )
    _linux_path(
        command[3],
        name="SUMO route XML path",
        basename=f"{expected['case_id']}.rou.xml",
    )
    observations = _keys(
        session["observations"],
        (
            "loaded_vehicle_ids",
            "loaded_vehicle_ids_exact_set_match",
            "no_departed_vehicles",
            "no_running_vehicles",
            "observed_departed_vehicle_ids",
            "observed_route_ids",
            "observed_running_vehicle_ids",
            "route_id_universe_exact_match",
            "route_readback",
            "simulation_time_after_getters_float_hex",
            "simulation_time_before_getters_float_hex",
            "simulation_time_remained_zero",
            "traci_api_version",
            "traci_version_text",
            "vehicle_type",
        ),
        name="session observations",
    )
    exact_true = (
        "loaded_vehicle_ids_exact_set_match",
        "no_departed_vehicles",
        "no_running_vehicles",
        "route_id_universe_exact_match",
        "simulation_time_remained_zero",
    )
    for key in exact_true:
        if _boolean(observations.get(key), name=key) is not True:
            raise DBSV01Error(f"observation {key} is not true")
    if (
        observations.get("simulation_time_before_getters_float_hex") != "0x0.0p+0"
        or observations.get("simulation_time_after_getters_float_hex") != "0x0.0p+0"
    ):
        raise DBSV01Error("session time did not remain exact zero")
    _integer(
        observations["traci_api_version"],
        name="TraCI API version",
        minimum=1,
    )
    version_text = observations["traci_version_text"]
    version_match = _SEMVER.search(version_text) if type(version_text) is str else None
    if version_match is None or version_match.group(1) != expected_sumo_version:
        raise DBSV01Error("TraCI server version differs from attested SUMO")
    expected_vehicle_ids = sorted(expected["vehicle_ids"])
    if observations.get("loaded_vehicle_ids") != expected_vehicle_ids:
        raise DBSV01Error("loaded vehicle ID universe differs")
    if observations.get("observed_running_vehicle_ids") != [] or observations.get(
        "observed_departed_vehicle_ids"
    ) != []:
        raise DBSV01Error("vehicle departed or ran before the first step")
    if observations.get("observed_route_ids") != sorted(_ROUTE_IDS):
        raise DBSV01Error("observed route ID universe differs")
    route_rows = _array(observations.get("route_readback"), name="route readback")
    expected_routes = {row["route_id"]: row["edge_ids"] for row in expected["route_records"]}
    if (
        len(route_rows) != len(_ROUTE_IDS)
        or any(type(value) is not dict for value in route_rows)
        or [value["route_id"] for value in route_rows] != list(_ROUTE_IDS)
    ):
        raise DBSV01Error("route readback order differs")
    for route in route_rows:
        route = _keys(
            route,
            ("edge_ids", "exact_edge_sequence_match", "route_id"),
            name="route readback row",
        )
        if (
            route.get("edge_ids") != expected_routes[route["route_id"]]
            or _boolean(
                route.get("exact_edge_sequence_match"),
                name="route exact_edge_sequence_match",
            )
            is not True
        ):
            raise DBSV01Error("route edge-sequence readback differs")
    vtype = _keys(
        observations.get("vehicle_type"),
        (
            "all_observable_binary64_values_match",
            "expected_type_id_observed_count",
            "float_readback",
            "observed_type_ids",
            "observed_vClass",
            "vClass_exact_match",
        ),
        name="vehicle type readback",
    )
    for key in (
        "all_observable_binary64_values_match",
        "vClass_exact_match",
    ):
        if _boolean(vtype.get(key), name=f"vehicle_type.{key}") is not True:
            raise DBSV01Error(f"vehicle type {key} is not true")
    if vtype.get("observed_vClass") != expected["vehicle_type"]["vClass"]:
        raise DBSV01Error("vehicle class readback differs")
    observed_type_ids = _array(
        vtype.get("observed_type_ids"),
        name="observed vehicle type IDs",
    )
    expected_type_id = expected["vehicle_type"]["type_id"]
    observed_expected_type_count = _integer(
        vtype.get("expected_type_id_observed_count"),
        name="expected vehicle type observed count",
    )
    if (
        any(type(value) is not str for value in observed_type_ids)
        or len(set(observed_type_ids)) != len(observed_type_ids)
        or observed_type_ids != sorted(observed_type_ids)
        or observed_expected_type_count != observed_type_ids.count(expected_type_id)
        or observed_expected_type_count != 1
    ):
        raise DBSV01Error("frozen vehicle type ID does not occur exactly once")
    float_rows = _array(vtype.get("float_readback"), name="vehicle type float readback")
    expected_float_hex = {
        field: float(expected["vehicle_type"][source]).hex()
        for field, source in _FLOAT_FIELDS
    }
    expected_decimal = {
        field: expected["vehicle_type"][source] for field, source in _FLOAT_FIELDS
    }
    expected_float_order = [field for field, _source in _FLOAT_FIELDS]
    if (
        len(float_rows) != len(_FLOAT_FIELDS)
        or any(type(value) is not dict for value in float_rows)
        or [value["field"] for value in float_rows] != expected_float_order
    ):
        raise DBSV01Error("vehicle type float field universe differs")
    for value in float_rows:
        value = _keys(
            value,
            (
                "exact_binary64_match",
                "expected_decimal",
                "expected_float_hex",
                "field",
                "returned_float_hex",
            ),
            name="vehicle type float row",
        )
        field = value["field"]
        if (
            value.get("expected_decimal") != expected_decimal[field]
            or value.get("expected_float_hex") != expected_float_hex[field]
            or value.get("returned_float_hex") != expected_float_hex[field]
            or _boolean(value.get("exact_binary64_match"), name=f"{field} exact match")
            is not True
        ):
            raise DBSV01Error(f"vehicle type {field} readback differs")
    stderr = _text_record(session["stderr"], name="SUMO stderr", maximum=256_000)
    _verify_combined_stdout(session["stdout"], process_id=session["process_id"])
    if stderr != "":
        raise DBSV01Error("SUMO stderr is not exactly empty")
    _verify_native_trace(
        session["traci_bound_domain_native_trace"],
        expected=expected,
    )
    _verify_getter_trace(
        session["traci_getter_trace"],
        call_count=session["traci_getter_call_count"],
        context_sha256=session["traci_getter_trace_context_sha256"],
        execution_context=trace_execution_context,
        expected=expected,
        head_sha256=session["traci_getter_trace_head_sha256"],
        observations=observations,
        process_id=session["process_id"],
        record_count=session["traci_getter_record_count"],
    )


class VerifiedDBSV01Observation:
    """Verifier-issued per-environment PASS; deliberately non-authorizing."""

    __slots__ = ("_artifact_sha256", "_fixture_manifest_sha256", "_role_id", "_source_commit")

    def __new__(cls, *_args: object, **_kwargs: object) -> object:
        raise TypeError("VerifiedDBSV01Observation is verifier-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError("VerifiedDBSV01Observation is immutable")

    @property
    def status(self) -> str:
        return "PASS"

    @property
    def gate_id(self) -> str:
        return GATE_ID

    @property
    def artifact_sha256(self) -> str:
        return self._artifact_sha256

    @property
    def fixture_manifest_sha256(self) -> str:
        return self._fixture_manifest_sha256

    @property
    def role_id(self) -> str:
        return self._role_id

    @property
    def source_commit(self) -> str:
        return self._source_commit

    @property
    def research_execution_authorized(self) -> bool:
        return False


def _issue_observation(
    *, artifact_sha256: str, fixture_manifest_sha256: str, role_id: str, source_commit: str
) -> VerifiedDBSV01Observation:
    result = object.__new__(VerifiedDBSV01Observation)
    object.__setattr__(result, "_artifact_sha256", artifact_sha256)
    object.__setattr__(result, "_fixture_manifest_sha256", fixture_manifest_sha256)
    object.__setattr__(result, "_role_id", role_id)
    object.__setattr__(result, "_source_commit", source_commit)
    return result


def verify_db_sv01_observation_bytes(
    receipt_raw: bytes,
    runtime_receipt_raw: bytes,
    runtime_deployment_manifest_raw: bytes,
    *,
    expected_run_id: str,
    source_commit: str,
    runtime_lock_raw: bytes | None = None,
) -> VerifiedDBSV01Observation:
    """Regenerate the fixture and derive one environment's DB-SV01 PASS."""

    expected_run_id = _identifier(
        expected_run_id,
        name="expected DB-SV01 run_id",
    )
    fixture = build_db_sv01_fixture(
        runtime_receipt_raw,
        runtime_deployment_manifest_raw,
        source_commit=source_commit,
        runtime_lock_raw=runtime_lock_raw,
    )
    receipt = _strict_json(receipt_raw, name="DB-SV01 receipt", maximum=MAX_RECEIPT_BYTES)
    expected_top = {
        "collector",
        "domain_scope",
        "evidence_status",
        "fixture_binding",
        "gate_id",
        "gate_observation_status",
        "native_parse_scope",
        "netconvert",
        "non_observable_xml_fields",
        "receipt_sha256",
        "research_execution_authorized",
        "role_id",
        "run_id",
        "runtime_binding",
        "schema_version",
        "sessions",
        "source_commit",
        "traffic_safety",
    }
    if set(receipt) != expected_top or receipt.get("schema_version") != RECEIPT_SCHEMA_VERSION:
        raise DBSV01Error("DB-SV01 receipt schema/keys differ")
    preimage = dict(receipt)
    embedded = _sha(preimage.pop("receipt_sha256"), name="receipt SHA")
    if _sha256(_canonical_json(preimage)) != embedded:
        raise DBSV01Error("DB-SV01 receipt self-hash differs")
    if (
        receipt["domain_scope"] != "road_transportation_network_only"
        or receipt["evidence_status"] != "SERVER_ZERO_STEP_CAPTURE"
        or receipt["gate_id"] != GATE_ID
        or receipt["gate_observation_status"] != "OBSERVED_PASS"
        or receipt["native_parse_scope"]
        != "EXACT_ROUTE_XML_BYTES_NATIVE_FULL_LOAD_ROUTE_AND_SUPPORTED_TYPE_READBACK"
        or receipt["research_execution_authorized"] is not False
        or receipt["source_commit"] != source_commit
        or receipt["role_id"] != fixture.role_id
        or receipt["run_id"] != expected_run_id
    ):
        raise DBSV01Error("DB-SV01 receipt identity/scope/status differs")
    non_observable = _array(
        receipt["non_observable_xml_fields"],
        name="non-observable XML fields",
    )
    if (
        any(type(value) is not str for value in non_observable)
        or tuple(non_observable) != _NON_OBSERVABLE
    ):
        raise DBSV01Error("DB-SV01 source-bytes-only field scope differs")
    _identifier(receipt["run_id"], name="DB-SV01 run_id")
    manifest_raw = fixture.files["fixture_manifest.json"]
    manifest = _strict_json(
        manifest_raw,
        name="regenerated fixture manifest",
        maximum=MAX_MANIFEST_BYTES,
    )
    fixture_binding = _object(receipt["fixture_binding"], name="fixture binding")
    if fixture_binding != {
        "authority_projection_sha256": (
            demand_v05.FROZEN_AUTHORITY_PROJECTION_ARTIFACT_SHA256
        ),
        "contract_artifact_sha256": demand_v05.FROZEN_CONTRACT_ARTIFACT_SHA256,
        "fixture_manifest_sha256": fixture.manifest_sha256,
        "structural_contract_artifact_sha256": (
            demand_v05.FROZEN_STRUCTURAL_CONTRACT_ARTIFACT_SHA256
        ),
    }:
        raise DBSV01Error("fixture binding differs from regeneration")
    deployment = _deployment_manifest(
        runtime_deployment_manifest_raw,
        source_commit=source_commit,
    )
    runtime = _runtime_receipt(
        runtime_receipt_raw,
        runtime_lock_raw=(
            FROZEN_RUNTIME_LOCK_PATH.read_bytes()
            if runtime_lock_raw is None
            else runtime_lock_raw
        ),
        deployment=deployment,
    )
    runtime_value = _strict_json(
        runtime_receipt_raw,
        name="runtime receipt",
        maximum=MAX_RECEIPT_BYTES,
    )
    sumo_identity = _runtime_component_identity(runtime_value, "SUMO")
    netconvert_identity = _runtime_component_identity(runtime_value, "NETCONVERT")
    python_identity = _runtime_component_identity(runtime_value, "PYTHON")
    traci_identity = _runtime_import_identity(runtime_value, "traci")
    collector = _keys(
        receipt["collector"],
        ("python", "source", "traci_origin"),
        name="collector identity",
    )
    if collector != {
        "python": python_identity,
        "source": _controlled_collector_identity(),
        "traci_origin": traci_identity,
    }:
        raise DBSV01Error("collector Python/TraCI identity differs from runtime receipt")
    runtime_binding = _keys(
        receipt["runtime_binding"],
        (
            "capture_id",
            "capture_sequence",
            "deployment_manifest_sha256",
            "netconvert",
            "runtime_attestation_run_id",
            "runtime_receipt_sha256",
            "sumo",
        ),
        name="runtime binding",
    )
    _integer(
        runtime_binding["capture_sequence"],
        name="runtime binding capture_sequence",
        minimum=1,
    )
    expected_runtime_binding = {
        "capture_id": runtime.capture_id,
        "capture_sequence": runtime.capture_sequence,
        "deployment_manifest_sha256": _sha256(runtime_deployment_manifest_raw),
        "netconvert": netconvert_identity,
        "runtime_attestation_run_id": deployment["run_id"],
        "runtime_receipt_sha256": _sha256(runtime_receipt_raw),
        "sumo": sumo_identity,
    }
    if runtime_binding != expected_runtime_binding:
        raise DBSV01Error("runtime receipt/deployment binding differs")
    netconvert = _keys(
        receipt["netconvert"],
        (
            "arguments",
            "compiled_network_byte_count",
            "compiled_network_sha256",
            "compiled_network_utf8",
            "return_code",
            "stderr_sha256",
            "stdout_sha256",
            "xml_validation",
        ),
        name="netconvert observation",
    )
    _verify_netconvert_arguments(netconvert["arguments"])
    network_text = netconvert.get("compiled_network_utf8")
    if type(network_text) is not str:
        raise DBSV01Error("compiled network bytes are absent")
    network_raw = network_text.encode("utf-8", errors="strict")
    if (
        type(netconvert.get("return_code")) is not int
        or netconvert["return_code"] != 0
        or netconvert.get("xml_validation") != "local"
        or type(netconvert.get("compiled_network_byte_count")) is not int
        or netconvert["compiled_network_byte_count"] != len(network_raw)
        or netconvert.get("compiled_network_sha256") != _sha256(network_raw)
        or netconvert.get("stdout_sha256") != _sha256(b"Success.\n")
        or netconvert.get("stderr_sha256") != _sha256(b"")
    ):
        raise DBSV01Error("netconvert compilation observation differs")
    version_line = netconvert_identity["version_first_line"]
    match = _VERSION.search(version_line)
    if match is None:
        raise DBSV01Error("cannot parse attested netconvert version")
    sumo_match = _SEMVER.search(sumo_identity["version_first_line"])
    if sumo_match is None or sumo_match.group(1) != match.group(1):
        raise DBSV01Error("attested SUMO/netconvert versions differ")
    try:
        validate_compiled_network_xml(network_raw, netconvert_version=match.group(1))
    except (TypeError, ValueError, RuntimeError) as error:
        raise DBSV01Error("compiled network failed independent structural validation") from error
    expected_cases = _case_by_id(manifest)
    sessions = _array(receipt["sessions"], name="DB-SV01 sessions")
    if (
        len(sessions) != len(_CASE_SPECS)
        or any(type(row) is not dict for row in sessions)
        or [row.get("case_id") for row in sessions] != list(expected_cases)
    ):
        raise DBSV01Error("DB-SV01 session universe/order differs")
    trace_execution_context = {
        "compiled_network_sha256": netconvert["compiled_network_sha256"],
        "role_id": receipt["role_id"],
        "run_id": receipt["run_id"],
        "runtime_receipt_sha256": runtime_binding[
            "runtime_receipt_sha256"
        ],
        "source_commit": receipt["source_commit"],
    }
    for session in sessions:
        _verify_session(
            session,
            expected_cases[session["case_id"]],
            expected_sumo_version=sumo_match.group(1),
            expected_trace_execution_context=trace_execution_context,
        )
    safety = _keys(
        receipt["traffic_safety"],
        (
            "advancement_call_observation_status",
            "all_advancement_call_observations_complete",
            "all_sessions_remained_at_time_zero",
            "all_time_observations_complete",
            "execute_move_called",
            "session_count",
            "simulation_step_called",
            "sumo_traffic_process_started",
            "time_zero_observation_status",
            "traci_imported_in_collector_process",
        ),
        name="DB-SV01 traffic safety",
    )
    if (
        safety["advancement_call_observation_status"]
        != "ALL_SESSIONS_OBSERVED_NO_ADVANCEMENT_CALL"
        or safety["all_advancement_call_observations_complete"] is not True
        or safety["all_sessions_remained_at_time_zero"] is not True
        or safety["all_time_observations_complete"] is not True
        or safety["execute_move_called"] is not False
        or type(safety["session_count"]) is not int
        or safety["session_count"] != len(_CASE_SPECS)
        or safety["simulation_step_called"] is not False
        or safety["sumo_traffic_process_started"] is not True
        or safety["time_zero_observation_status"]
        != "ALL_SESSIONS_OBSERVED_ZERO"
        or safety["traci_imported_in_collector_process"] is not True
    ):
        raise DBSV01Error("DB-SV01 traffic-safety receipt differs")
    return _issue_observation(
        artifact_sha256=_sha256(receipt_raw),
        fixture_manifest_sha256=fixture.manifest_sha256,
        role_id=fixture.role_id,
        source_commit=source_commit,
    )


class VerifiedDBSV01Pair:
    """Paired frozen-environment verdict; still not a campaign capability."""

    __slots__ = (
        "_compatibility_artifact_sha256",
        "_reference_artifact_sha256",
        "_source_commit",
    )

    def __new__(cls, *_args: object, **_kwargs: object) -> object:
        raise TypeError("VerifiedDBSV01Pair is verifier-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError("VerifiedDBSV01Pair is immutable")

    @property
    def source_commit(self) -> str:
        return self._source_commit

    @property
    def reference_artifact_sha256(self) -> str:
        return self._reference_artifact_sha256

    @property
    def compatibility_artifact_sha256(self) -> str:
        return self._compatibility_artifact_sha256

    @property
    def status(self) -> str:
        return "PASS"

    @property
    def gate_id(self) -> str:
        return GATE_ID

    @property
    def research_execution_authorized(self) -> bool:
        return False

    def canonical_json_bytes(self) -> bytes:
        return _canonical_json(
            {
                "compatibility_artifact_sha256": self.compatibility_artifact_sha256,
                "gate_id": GATE_ID,
                "research_execution_authorized": False,
                "reference_artifact_sha256": self.reference_artifact_sha256,
                "schema_version": PAIR_SCHEMA_VERSION,
                "source_commit": self.source_commit,
                "status": self.status,
            }
        )


def _issue_pair(
    *,
    source_commit: str,
    reference_artifact_sha256: str,
    compatibility_artifact_sha256: str,
) -> VerifiedDBSV01Pair:
    result = object.__new__(VerifiedDBSV01Pair)
    object.__setattr__(result, "_source_commit", _commit(source_commit))
    object.__setattr__(
        result,
        "_reference_artifact_sha256",
        _sha(reference_artifact_sha256, name="reference artifact SHA"),
    )
    object.__setattr__(
        result,
        "_compatibility_artifact_sha256",
        _sha(compatibility_artifact_sha256, name="compatibility artifact SHA"),
    )
    return result


def aggregate_db_sv01_pair(
    reference: VerifiedDBSV01Observation,
    compatibility: VerifiedDBSV01Observation,
) -> VerifiedDBSV01Pair:
    if type(reference) is not VerifiedDBSV01Observation or type(
        compatibility
    ) is not VerifiedDBSV01Observation:
        raise TypeError("both DB-SV01 observations must be verifier-issued exact types")
    if (
        reference.role_id != REFERENCE_ROLE_ID
        or compatibility.role_id != COMPATIBILITY_ROLE_ID
        or reference.source_commit != compatibility.source_commit
        or reference.artifact_sha256 == compatibility.artifact_sha256
    ):
        raise DBSV01Error("DB-SV01 environment identity/source commit differs")
    return _issue_pair(
        source_commit=reference.source_commit,
        reference_artifact_sha256=reference.artifact_sha256,
        compatibility_artifact_sha256=compatibility.artifact_sha256,
    )


__all__ = [
    "COMPATIBILITY_ROLE_ID",
    "DBSV01Error",
    "DBSV01Fixture",
    "FIXTURE_SCHEMA_VERSION",
    "GATE_ID",
    "REFERENCE_ROLE_ID",
    "RECEIPT_SCHEMA_VERSION",
    "VerifiedDBSV01Observation",
    "VerifiedDBSV01Pair",
    "aggregate_db_sv01_pair",
    "build_db_sv01_fixture",
    "verify_db_sv01_observation_bytes",
]

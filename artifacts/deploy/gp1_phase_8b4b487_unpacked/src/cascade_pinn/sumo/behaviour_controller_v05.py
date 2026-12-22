"""Pure v0.5 road-traffic behaviour-controller logic.

Every controller entry point re-verifies the exact frozen contract and demand
bundle bytes at the repository-fixed authority path.  The module advances no
traffic clock, opens no external connection, and grants no execution capability.
All server micro-gates remain NOT_RUN.
"""

from __future__ import annotations

import hashlib
import heapq
import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

from cascade_pinn.sumo.demand_v05 import (
    DEFAULT_CONTRACT_PATH,
    FROZEN_CONTRACT_ARTIFACT_SHA256,
    VerifiedDemandRouteBundle,
    load_demand_v05_authority,
    verify_demand_route_bundle,
)

STATUS = "SOFTWARE_LOGIC_ONLY_SERVER_GATES_NOT_RUN"
DB_SV_GATE_STATUS = tuple((f"DB-SV{index:02d}", "NOT_RUN") for index in range(2, 14))
DECISION_SCHEMA = "T2-BEHAVIOUR-DECISION-v0.1"
DECISION_LEDGER_SCHEMA = "T2-BEHAVIOUR-DECISION-LEDGER-v0.1"
VEHICLE_LEDGER_SCHEMA = "T2-INTEGER-VEHICLE-LEDGER-v0.1"
SIGNAL_SCHEMA = "T2-B1-SIGNAL-RECEIPT-v0.1"
B1_ISSUE_SCHEMA = "T2-B1-ISSUE-RECORD-v0.1"
B1_DEPARTURE_SCHEMA = "T2-B1-DEFERRED-DEPARTURE-v0.1"
SAMPLE_SCHEMA = "T2-B2-EDGE-SAMPLE-RECEIPT-v0.1"
LANE_STATE_SCHEMA = "T2-B2-LANE-STATE-RECEIPTS-v0.1"
B2_EPOCH_SCHEMA = "T2-B2-EPOCH-v0.1"
B2_DECISION_SCHEMA = "T2-B2-ACTIVE-DECISIONS-v0.1"
B2_DEPARTURE_SCHEMA = "T2-B2-DEFERRED-VEHICLE-RECEIPT-v0.1"
B2_DEFERRED_DECISION_SCHEMA = "T2-B2-DEFERRED-DECISION-v0.1"
MAX_RAW_BYTES = 2_000_000
MAX_NODES = 250_000
MAX_DEPTH = 64
MAX_ITEMS = 20_000
MAX_TEXT = 200_000
_IDENTIFIER_RE = re.compile(r"[A-Za-z0-9_.:-]{1,128}\Z")
_DECIMAL_RE = re.compile(r"(?:0|[1-9][0-9]*)(?:\.([0-9]+))?\Z")
FROZEN_MAPPING_BUNDLE_SOURCE_SHA256 = (
    "c20b944896c3743e568a85c562bbf0f73a42187edea88711fb432cc3cccac0f8"
)
FROZEN_COMPILED_NETWORK_VALIDATOR_SOURCE_SHA256 = (
    "f47159e76d9a409c948893824e87d9ee1103aa2f9be6d94e61c3e0ac433866cf"
)
MOVEMENT_VIA_AUTHORITY_SHA256 = (
    "ed2c0ff19c5943fca80012835ba6b8ad14cd03e3dbb49077e4a500f35126a393"
)
_FIXED_MOVEMENT_VIA_RECORDS = (
    ("L1_DIV", "L1", "l_w_1", "x1_up_0", ":L1_2_0", 1),
    ("L1_MERGE", "L1", "x1_down_0", "l_c_1", ":L1_0_0", 2),
    ("L1_ST", "L1", "l_w_0", "l_c_0", ":L1_1_0", 0),
    ("L2_DIV", "L2", "l_c_1", "x2_up_0", ":L2_2_0", 1),
    ("L2_MERGE", "L2", "x2_down_0", "l_e_0", ":L2_0_0", 2),
    ("L2_ST", "L2", "l_c_0", "l_e_0", ":L2_1_0", 0),
    ("U1_DIV", "U1", "u_w_0", "x1_down_0", ":U1_1_0", 1),
    ("U1_MERGE", "U1", "x1_up_0", "u_c_0", ":U1_0_0", 2),
    ("U1_ST", "U1", "u_w_1", "u_c_1", ":U1_2_0", 0),
    ("U2_DIV", "U2", "u_c_0", "x2_down_0", ":U2_1_0", 1),
    ("U2_MERGE", "U2", "x2_up_0", "u_e_0", ":U2_0_0", 2),
    ("U2_ST", "U2", "u_c_1", "u_e_0", ":U2_2_0", 0),
)
_FIXED_EXTERNAL_LANE_IDS = (
    "l_c_0",
    "l_c_1",
    "l_e_0",
    "l_w_0",
    "l_w_1",
    "u_c_0",
    "u_c_1",
    "u_e_0",
    "u_w_0",
    "u_w_1",
    "x1_down_0",
    "x1_up_0",
    "x2_down_0",
    "x2_up_0",
)


class BehaviourControllerV05Error(ValueError):
    """A fail-closed pure-controller validation error."""


@dataclass(frozen=True, slots=True)
class CanonicalRecord:
    """Canonical JSON bytes emitted by a pure software calculation."""

    kind: str
    canonical_json_bytes: bytes

    def __post_init__(self) -> None:
        if type(self.kind) is not str or not self.kind:
            raise BehaviourControllerV05Error("record kind must be a nonempty string")
        payload = _strict_json(self.canonical_json_bytes, name=self.kind)
        if _canonical_json(payload) != self.canonical_json_bytes:
            raise BehaviourControllerV05Error("record bytes are not canonical")

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.canonical_json_bytes).hexdigest()

    @property
    def payload(self) -> dict[str, Any]:
        return _strict_json(self.canonical_json_bytes, name=self.kind)


@dataclass(frozen=True, slots=True)
class _Context:
    contract: dict[str, Any]
    structural: dict[str, Any]
    bundle: dict[str, Any]
    bundle_sha256: str
    movement_via_records: tuple[tuple[str, str, str, str, str, int], ...]
    external_lane_ids: tuple[str, ...]


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _canonical_json(value: object) -> bytes:
    try:
        text = json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        if unicodedata.normalize("NFC", text) != text:
            raise BehaviourControllerV05Error(
                "canonical JSON text is not Unicode NFC"
            )
        return (text + "\n").encode("utf-8")
    except BehaviourControllerV05Error:
        raise
    except (RecursionError, TypeError, UnicodeError, ValueError) as error:
        raise BehaviourControllerV05Error("value is not canonical JSON data") from error


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise BehaviourControllerV05Error("JSON object contains a duplicate key")
        result[key] = value
    return result


def _reject_float(token: str) -> object:
    raise BehaviourControllerV05Error(f"JSON floating value is forbidden: {token}")


def _reject_constant(token: str) -> object:
    raise BehaviourControllerV05Error(f"JSON non-finite token is forbidden: {token}")


def _parse_int(token: str) -> int:
    digits = token[1:] if token.startswith("-") else token
    if len(digits) > 20:
        raise BehaviourControllerV05Error("JSON integer has too many digits")
    try:
        return int(token)
    except ValueError as error:
        raise BehaviourControllerV05Error("JSON integer is invalid") from error


def _resource_bounds(value: object) -> None:
    stack: list[tuple[object, int]] = [(value, 1)]
    nodes = 0
    items = 0
    text = 0
    while stack:
        current, depth = stack.pop()
        nodes += 1
        if nodes > MAX_NODES or depth > MAX_DEPTH:
            raise BehaviourControllerV05Error("JSON resource bounds exceeded")
        if type(current) is str:
            text += len(current)
            if text > MAX_TEXT:
                raise BehaviourControllerV05Error("JSON text bound exceeded")
        elif type(current) is list:
            items += len(current)
            if items > MAX_ITEMS:
                raise BehaviourControllerV05Error("JSON item bound exceeded")
            stack.extend((item, depth + 1) for item in current)
        elif type(current) is dict:
            items += len(current)
            if items > MAX_ITEMS:
                raise BehaviourControllerV05Error("JSON item bound exceeded")
            stack.extend((key, depth + 1) for key in current)
            stack.extend((item, depth + 1) for item in current.values())
        elif current is not None and type(current) not in (bool, int):
            raise BehaviourControllerV05Error("JSON contains an unsupported value")


def _strict_json(raw: object, *, name: str) -> dict[str, Any]:
    if type(raw) is not bytes:
        raise BehaviourControllerV05Error(f"{name} requires exact bytes")
    if not raw or len(raw) > MAX_RAW_BYTES:
        raise BehaviourControllerV05Error(f"{name} byte length is invalid")
    if raw.startswith(bytes((0xEF, 0xBB, 0xBF))) or b"\r" in raw:
        raise BehaviourControllerV05Error(f"{name} must be UTF-8 LF without BOM")
    try:
        text = raw.decode("utf-8", errors="strict")
        value = json.loads(
            text,
            object_pairs_hook=_unique_object,
            parse_float=_reject_float,
            parse_int=_parse_int,
            parse_constant=_reject_constant,
        )
    except BehaviourControllerV05Error:
        raise
    except (RecursionError, UnicodeError, json.JSONDecodeError, ValueError) as error:
        raise BehaviourControllerV05Error(f"{name} is not strict JSON") from error
    if type(value) is not dict:
        raise BehaviourControllerV05Error(f"{name} must be a JSON object")
    _resource_bounds(value)
    if _canonical_json(value) != raw:
        raise BehaviourControllerV05Error(f"{name} is not canonical JSON bytes")
    return value


def _keys(value: object, expected: Sequence[str], *, name: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != set(expected):
        raise BehaviourControllerV05Error(f"{name} has extra or missing fields")
    return value


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str or _IDENTIFIER_RE.fullmatch(value) is None:
        raise BehaviourControllerV05Error(f"{name} is not an exact identifier")
    return value


def _exact_int(value: object, *, name: str, minimum: int | None = None) -> int:
    if type(value) is not int:
        raise BehaviourControllerV05Error(f"{name} must be an exact integer")
    if minimum is not None and value < minimum:
        raise BehaviourControllerV05Error(f"{name} is below its minimum")
    if abs(value) > 99_999_999_999_999_999_999:
        raise BehaviourControllerV05Error(f"{name} has too many digits")
    return value


def _exact_bool(value: object, *, name: str) -> bool:
    if type(value) is not bool:
        raise BehaviourControllerV05Error(f"{name} must be an exact boolean")
    return value


def _string_list(value: object, *, name: str, sorted_unique: bool = False) -> list[str]:
    if type(value) is not list:
        raise BehaviourControllerV05Error(f"{name} must be a list")
    result = [_identifier(item, name=f"{name} item") for item in value]
    if len(result) != len(set(result)):
        raise BehaviourControllerV05Error(f"{name} contains duplicates")
    if sorted_unique and result != sorted(result):
        raise BehaviourControllerV05Error(f"{name} must be lexicographically sorted")
    return result


def _record(kind: str, payload: dict[str, Any]) -> CanonicalRecord:
    return CanonicalRecord(kind=kind, canonical_json_bytes=_canonical_json(payload))


def _fixed_mapping_authority(
    bundle: dict[str, Any],
) -> tuple[
    tuple[tuple[str, str, str, str, str, int], ...],
    tuple[str, ...],
]:
    authority_dir = Path(__file__).resolve(strict=True).parent
    expected_sources = (
        (
            authority_dir / "mapping_bundle.py",
            FROZEN_MAPPING_BUNDLE_SOURCE_SHA256,
        ),
        (
            authority_dir / "netconvert_validation.py",
            FROZEN_COMPILED_NETWORK_VALIDATOR_SOURCE_SHA256,
        ),
    )
    try:
        for source_path, expected_sha256 in expected_sources:
            resolved = source_path.resolve(strict=True)
            if (
                resolved.parent != authority_dir
                or _sha256(resolved.read_bytes()) != expected_sha256
            ):
                raise BehaviourControllerV05Error(
                    "fixed mapping or compiled-network authority drifted"
                )
    except OSError as error:
        raise BehaviourControllerV05Error(
            "fixed mapping or compiled-network authority is unavailable"
        ) from error

    records = _FIXED_MOVEMENT_VIA_RECORDS
    if type(records) is not tuple or len(records) != 12:
        raise BehaviourControllerV05Error("fixed movement-via authority drifted")
    payload_rows: list[dict[str, Any]] = []
    movement_ids: list[str] = []
    via_pairs: list[tuple[str, str]] = []
    external_lanes: set[str] = set()
    for index, value in enumerate(records):
        if type(value) is not tuple or len(value) != 6:
            raise BehaviourControllerV05Error("fixed movement-via row drifted")
        movement_id = _identifier(value[0], name=f"movement authority[{index}].id")
        tls_id = _identifier(value[1], name=f"movement authority[{index}].tls")
        from_lane = _identifier(value[2], name=f"movement authority[{index}].from")
        to_lane = _identifier(value[3], name=f"movement authority[{index}].to")
        via_lane = _identifier(value[4], name=f"movement authority[{index}].via")
        link_index = _exact_int(
            value[5], name=f"movement authority[{index}].link", minimum=0
        )
        internal_road = via_lane.rsplit("_", 1)[0]
        if (
            not internal_road.startswith(":")
            or from_lane.startswith(":")
            or to_lane.startswith(":")
            or (internal_road, via_lane) in via_pairs
        ):
            raise BehaviourControllerV05Error("movement-via authority is malformed")
        movement_ids.append(movement_id)
        via_pairs.append((internal_road, via_lane))
        external_lanes.update((from_lane, to_lane))
        payload_rows.append(
            {
                "exact_via_lane_id": via_lane,
                "from_lane_id": from_lane,
                "movement_id": movement_id,
                "tls_id": tls_id,
                "tls_link_index": link_index,
                "to_lane_id": to_lane,
            }
        )
    if (
        movement_ids != sorted(movement_ids)
        or len(movement_ids) != len(set(movement_ids))
        or tuple(sorted(external_lanes)) != _FIXED_EXTERNAL_LANE_IDS
        or _sha256(
            _canonical_json(
                {"verified_full_12_movement_via_records": payload_rows}
            )
        )
        != MOVEMENT_VIA_AUTHORITY_SHA256
    ):
        raise BehaviourControllerV05Error("fixed movement-via authority drifted")

    contract_rows = {
        row["movement_id"]: (
            row["tls_id"],
            row["from_lane"],
            row["to_lane"],
        )
        for row in bundle["movement_lane_binding_records"]
    }
    expected_contract_rows = {
        row[0]: (row[1], row[2], row[3]) for row in records
    }
    if contract_rows != expected_contract_rows:
        raise BehaviourControllerV05Error(
            "demand bundle movement records differ from fixed compiled mapping"
        )
    return records, _FIXED_EXTERNAL_LANE_IDS

def _context(contract_raw: bytes, bundle_raw: bytes) -> _Context:
    if type(contract_raw) is not bytes or len(contract_raw) > MAX_RAW_BYTES:
        raise BehaviourControllerV05Error("contract authority requires exact bounded bytes")
    if type(bundle_raw) is not bytes or len(bundle_raw) > MAX_RAW_BYTES:
        raise BehaviourControllerV05Error("bundle authority requires exact bounded bytes")
    if _sha256(contract_raw) != FROZEN_CONTRACT_ARTIFACT_SHA256:
        raise BehaviourControllerV05Error("contract bytes do not match the frozen SHA-256")
    try:
        fixed_path = Path(DEFAULT_CONTRACT_PATH).resolve(strict=True)
        onsite_raw = fixed_path.read_bytes()
    except (OSError, RuntimeError) as error:
        raise BehaviourControllerV05Error("fixed contract authority is unavailable") from error
    if contract_raw != onsite_raw:
        raise BehaviourControllerV05Error("contract bytes differ from onsite fixed authority")
    try:
        authority = load_demand_v05_authority(
            expected_contract_artifact_sha256=FROZEN_CONTRACT_ARTIFACT_SHA256
        )
        verified: VerifiedDemandRouteBundle = verify_demand_route_bundle(
            bundle_raw,
            expected_contract_artifact_sha256=FROZEN_CONTRACT_ARTIFACT_SHA256,
        )
    except (OSError, ValueError) as error:
        raise BehaviourControllerV05Error("frozen input verification failed") from error
    contract = authority.contract
    structural = authority.structural_contract
    bundle = verified.preimage
    if bundle["contract_document_id"] != contract["document_id"]:
        raise BehaviourControllerV05Error("bundle contract identity drifted")
    if bundle["behaviour_records"] != contract["behaviours"]:
        raise BehaviourControllerV05Error("bundle behaviour records drifted")
    if bundle["road_edge_records"] != {
        "speed_mps_decimal": contract["road_edge_records"]["speed_mps_decimal"],
        "records": sorted(
            contract["road_edge_records"]["records"], key=lambda row: row["edge_id"]
        ),
    }:
        raise BehaviourControllerV05Error("bundle road-edge records drifted")
    if bundle["movement_lane_binding_records"] != contract["movement_lane_bindings"]["records"]:
        raise BehaviourControllerV05Error("bundle movement records drifted")
    if bundle["route_records"] != sorted(
        contract["route_universe"]["records"], key=lambda row: row["route_id"]
    ):
        raise BehaviourControllerV05Error("bundle route records drifted")
    movement_via_records, external_lane_ids = _fixed_mapping_authority(bundle)
    return _Context(
        contract,
        structural,
        bundle,
        verified.demand_route_bundle_sha256,
        movement_via_records,
        external_lane_ids,
    )


def verify_behaviour_inputs(contract_raw: bytes, bundle_raw: bytes) -> CanonicalRecord:
    """Re-verify both raw authorities and return a non-execution summary."""

    context = _context(contract_raw, bundle_raw)
    return _record(
        "behaviour input verification",
        {
            "contract_artifact_sha256": FROZEN_CONTRACT_ARTIFACT_SHA256,
            "db_sv_gate_status": [
                {"gate_id": gate_id, "status": status}
                for gate_id, status in DB_SV_GATE_STATUS
            ],
            "demand_route_bundle_sha256": context.bundle_sha256,
            "fixed_compiled_network_validator_source_sha256": (
                FROZEN_COMPILED_NETWORK_VALIDATOR_SOURCE_SHA256
            ),
            "fixed_mapping_bundle_source_sha256": (
                FROZEN_MAPPING_BUNDLE_SOURCE_SHA256
            ),
            "movement_via_authority_sha256": MOVEMENT_VIA_AUTHORITY_SHA256,
            "status": STATUS,
        },
    )


def round_half_even_ratio(numerator: int, denominator: int) -> int:
    """Round an exact integer ratio to nearest integer, ties to even."""

    numerator = _exact_int(numerator, name="numerator")
    denominator = _exact_int(denominator, name="denominator", minimum=1)
    sign = -1 if numerator < 0 else 1
    quotient, remainder = divmod(abs(numerator), denominator)
    doubled = remainder * 2
    rounded = quotient if doubled < denominator else quotient + 1
    if doubled == denominator and quotient % 2 == 0:
        rounded = quotient
    return sign * rounded


def _decimal_ratio(text: object, *, name: str) -> tuple[int, int]:
    if type(text) is not str or len(text) > 64:
        raise BehaviourControllerV05Error(f"{name} must be a bounded decimal string")
    match = _DECIMAL_RE.fullmatch(text)
    if match is None:
        raise BehaviourControllerV05Error(f"{name} is not a canonical nonnegative decimal")
    fraction = match.group(1) or ""
    if fraction.endswith("0"):
        raise BehaviourControllerV05Error(f"{name} has a noncanonical trailing zero")
    digits = text.replace(".", "")
    return int(digits), 10 ** len(fraction)


def decimal_speed_um_per_s(mean_speed_mps_decimal: str) -> int:
    """Convert a canonical decimal speed to integer micrometres/s half-even."""

    numerator, denominator = _decimal_ratio(
        mean_speed_mps_decimal, name="mean_speed_mps_decimal"
    )
    return round_half_even_ratio(numerator * 1_000_000, denominator)


def free_flow_travel_time_us(edge_length_m: int) -> int:
    edge_length_m = _exact_int(edge_length_m, name="edge_length_m", minimum=1)
    return round_half_even_ratio(edge_length_m * 1_000_000 * 1_000_000, 13_890_000)


def occupied_sample_travel_time_us(
    edge_length_m: int,
    vehicle_count: int,
    mean_speed_mps_decimal: str | None,
) -> int:
    """Calculate one frozen edge sample travel time using integer arithmetic."""

    edge_length_m = _exact_int(edge_length_m, name="edge_length_m", minimum=1)
    vehicle_count = _exact_int(vehicle_count, name="vehicle_count", minimum=0)
    if vehicle_count == 0:
        if mean_speed_mps_decimal is not None:
            raise BehaviourControllerV05Error("empty sample speed must be null")
        return free_flow_travel_time_us(edge_length_m)
    if mean_speed_mps_decimal is None:
        raise BehaviourControllerV05Error("occupied sample requires a speed")
    speed = max(decimal_speed_um_per_s(mean_speed_mps_decimal), 100_000)
    return round_half_even_ratio(edge_length_m * 1_000_000 * 1_000_000, speed)


def aggregate_b2_window(edge_length_m: int, samples: Sequence[tuple[int, str | None]]) -> int:
    """Count-weight exactly twelve samples, or use the free-flow fallback."""

    if type(samples) not in (list, tuple) or len(samples) != 12:
        raise BehaviourControllerV05Error("B2 window must contain exactly 12 samples")
    total_count = 0
    weighted_time = 0
    for index, sample in enumerate(samples):
        if type(sample) not in (list, tuple) or len(sample) != 2:
            raise BehaviourControllerV05Error("B2 sample must be a count/speed pair")
        count = _exact_int(sample[0], name=f"sample[{index}].count", minimum=0)
        travel_time = occupied_sample_travel_time_us(edge_length_m, count, sample[1])
        total_count += count
        weighted_time += count * travel_time
    if total_count == 0:
        return free_flow_travel_time_us(edge_length_m)
    return round_half_even_ratio(weighted_time, total_count)


def update_ewma_us(previous_weight_us: int, observed_weight_us: int) -> int:
    previous = _exact_int(previous_weight_us, name="previous_weight_us", minimum=1)
    observed = _exact_int(observed_weight_us, name="observed_weight_us", minimum=1)
    return round_half_even_ratio(previous + observed, 2)

def _planned_by_id(context: _Context) -> dict[str, dict[str, Any]]:
    return {row["vehicle_id"]: row for row in context.bundle["planned_vehicle_records"]}


def _routes_by_id(context: _Context) -> dict[str, dict[str, Any]]:
    return {row["route_id"]: row for row in context.bundle["route_records"]}


def _edges_by_id(context: _Context) -> dict[str, dict[str, Any]]:
    return {
        row["edge_id"]: row for row in context.bundle["road_edge_records"]["records"]
    }


def _route_id_for_edges(context: _Context, edge_ids: Sequence[str]) -> str:
    matches = [
        row["route_id"]
        for row in context.bundle["route_records"]
        if row["edge_ids"] == list(edge_ids)
    ]
    if len(matches) != 1:
        raise BehaviourControllerV05Error("edge sequence is not one frozen route")
    return matches[0]


def _decision_payload(
    context: _Context,
    *,
    behaviour_id: str,
    vehicle_id: str,
    decision_time_ms: int | None,
    old_route_id: str,
    new_route_id: str,
    reason: str,
    consumed: bool,
) -> dict[str, Any]:
    if behaviour_id not in ("B0", "B1", "B2"):
        raise BehaviourControllerV05Error("behaviour_id is invalid")
    planned = _planned_by_id(context)
    if vehicle_id not in planned:
        raise BehaviourControllerV05Error("decision vehicle is not planned")
    routes = _routes_by_id(context)
    if old_route_id not in routes or new_route_id not in routes:
        raise BehaviourControllerV05Error("decision route is not frozen")
    old = routes[old_route_id]
    new = routes[new_route_id]
    plan = planned[vehicle_id]
    for route in (old, new):
        if (
            route["source_id"] != plan["source_id"]
            or route["destination_node_id"] != plan["destination_node_id"]
            or route["sink_edge_id"] != plan["sink_edge_id"]
        ):
            raise BehaviourControllerV05Error("decision route mutates the frozen OD")
    if decision_time_ms is not None:
        _exact_int(decision_time_ms, name="decision_time_ms", minimum=0)
    _identifier(reason, name="reason")
    return {
        "behaviour_id": behaviour_id,
        "decision_consumed": _exact_bool(consumed, name="decision_consumed"),
        "decision_time_ms": decision_time_ms,
        "demand_route_bundle_sha256": context.bundle_sha256,
        "movement_via_authority_sha256": MOVEMENT_VIA_AUTHORITY_SHA256,
        "mutator_required": old_route_id != new_route_id,
        "new_route_edge_ids": list(new["edge_ids"]),
        "new_route_id": new_route_id,
        "old_route_edge_ids": list(old["edge_ids"]),
        "old_route_id": old_route_id,
        "reason": reason,
        "schema_version": DECISION_SCHEMA,
        "status": STATUS,
        "vehicle_id": vehicle_id,
    }


def build_decision_ledger(
    contract_raw: bytes,
    bundle_raw: bytes,
    consumed_vehicle_ids: Sequence[str],
) -> CanonicalRecord:
    """Build a canonical software-only maximum-one-decision ledger snapshot."""

    context = _context(contract_raw, bundle_raw)
    if type(consumed_vehicle_ids) not in (list, tuple):
        raise BehaviourControllerV05Error("consumed_vehicle_ids must be a sequence")
    identifiers = [
        _identifier(value, name="consumed vehicle ID") for value in consumed_vehicle_ids
    ]
    if len(identifiers) != len(set(identifiers)):
        raise BehaviourControllerV05Error("decision ledger has a duplicate vehicle")
    unknown = set(identifiers) - set(_planned_by_id(context))
    if unknown:
        raise BehaviourControllerV05Error("decision ledger contains an unplanned vehicle")
    return _record(
        "decision ledger",
        {
            "consumed_vehicle_ids": sorted(identifiers),
            "demand_route_bundle_sha256": context.bundle_sha256,
            "movement_via_authority_sha256": MOVEMENT_VIA_AUTHORITY_SHA256,
            "schema_version": DECISION_LEDGER_SCHEMA,
            "status": STATUS,
        },
    )


def _decision_ledger(context: _Context, raw: bytes) -> set[str]:
    payload = _keys(
        _strict_json(raw, name="decision ledger"),
        (
            "consumed_vehicle_ids",
            "demand_route_bundle_sha256",
            "movement_via_authority_sha256",
            "schema_version",
            "status",
        ),
        name="decision ledger",
    )
    if (
        payload["schema_version"] != DECISION_LEDGER_SCHEMA
        or payload["status"] != STATUS
        or payload["demand_route_bundle_sha256"] != context.bundle_sha256
        or payload["movement_via_authority_sha256"]
        != MOVEMENT_VIA_AUTHORITY_SHA256
    ):
        raise BehaviourControllerV05Error("decision ledger identity drifted")
    identifiers = _string_list(
        payload["consumed_vehicle_ids"],
        name="consumed_vehicle_ids",
        sorted_unique=True,
    )
    if set(identifiers) - set(_planned_by_id(context)):
        raise BehaviourControllerV05Error("decision ledger contains an unplanned vehicle")
    return set(identifiers)


def build_b0_record(
    contract_raw: bytes,
    bundle_raw: bytes,
    vehicle_id: str,
) -> CanonicalRecord:
    """Emit the required B0 no-op trace; no route decision is consumed."""

    context = _context(contract_raw, bundle_raw)
    vehicle_id = _identifier(vehicle_id, name="vehicle_id")
    planned = _planned_by_id(context)
    if vehicle_id not in planned:
        raise BehaviourControllerV05Error("B0 vehicle is not planned")
    route_id = planned[vehicle_id]["initial_route_id"]
    payload = _decision_payload(
        context,
        behaviour_id="B0",
        vehicle_id=vehicle_id,
        decision_time_ms=None,
        old_route_id=route_id,
        new_route_id=route_id,
        reason=context.contract["behaviours"]["B0"]["decision_trace_reason"],
        consumed=False,
    )
    if payload["mutator_required"]:
        raise BehaviourControllerV05Error("B0 may never request route mutation")
    return _record("B0 decision trace", payload)


def _vehicle_record(
    context: _Context,
    value: object,
    *,
    name: str,
) -> dict[str, Any]:
    record = _keys(
        value,
        (
            "current_route_edge_ids",
            "lane_id",
            "lane_position_um",
            "road_id",
            "route_index",
            "vehicle_id",
        ),
        name=name,
    )
    vehicle_id = _identifier(record["vehicle_id"], name=f"{name}.vehicle_id")
    planned = _planned_by_id(context)
    if vehicle_id not in planned:
        raise BehaviourControllerV05Error(f"{name} vehicle is not planned")
    route_edges = _string_list(
        record["current_route_edge_ids"], name=f"{name}.current_route_edge_ids"
    )
    route_id = _route_id_for_edges(context, route_edges)
    route = _routes_by_id(context)[route_id]
    plan = planned[vehicle_id]
    if (
        route["source_id"] != plan["source_id"]
        or route["destination_node_id"] != plan["destination_node_id"]
        or route["sink_edge_id"] != plan["sink_edge_id"]
    ):
        raise BehaviourControllerV05Error(f"{name} current route mutates the frozen OD")
    route_index = _exact_int(record["route_index"], name=f"{name}.route_index", minimum=0)
    if route_index >= len(route_edges):
        raise BehaviourControllerV05Error(f"{name} route_index is out of range")
    road_id = _identifier(record["road_id"], name=f"{name}.road_id")
    lane_id = _identifier(record["lane_id"], name=f"{name}.lane_id")
    position = _exact_int(
        record["lane_position_um"], name=f"{name}.lane_position_um", minimum=0
    )

    movement_by_internal_pair = {
        (row[4].rsplit("_", 1)[0], row[4]): row
        for row in context.movement_via_records
    }
    internal_pair = (road_id, lane_id)
    on_internal_edge = road_id.startswith(":") or lane_id.startswith(":")
    movement_id: str | None = None
    if on_internal_edge:
        movement = movement_by_internal_pair.get(internal_pair)
        if movement is None:
            raise BehaviourControllerV05Error(
                f"{name} internal road/lane pair is not one fixed movement-via"
            )
        if route_index >= len(route_edges) - 1:
            raise BehaviourControllerV05Error(
                f"{name} internal route_index has no following route edge"
            )
        from_edge = movement[2].rsplit("_", 1)[0]
        to_edge = movement[3].rsplit("_", 1)[0]
        if (
            route_edges[route_index] != from_edge
            or route_edges[route_index + 1] != to_edge
        ):
            raise BehaviourControllerV05Error(
                f"{name} internal movement and route adjacency disagree"
            )
        movement_id = movement[0]
    else:
        if road_id != route_edges[route_index]:
            raise BehaviourControllerV05Error(f"{name} road and route index disagree")
        if lane_id not in context.external_lane_ids:
            raise BehaviourControllerV05Error(
                f"{name} lane is not one frozen external lane"
            )
        if lane_id.rsplit("_", 1)[0] != road_id:
            raise BehaviourControllerV05Error(
                f"{name} external road and lane disagree"
            )
        edge = _edges_by_id(context)[road_id]
        if position >= edge["length_m"] * 1_000_000:
            raise BehaviourControllerV05Error(f"{name} lane position is outside the edge")
    return {
        "current_route_edge_ids": route_edges,
        "current_route_id": route_id,
        "lane_id": lane_id,
        "lane_position_um": position,
        "movement_id": movement_id,
        "on_internal_edge": on_internal_edge,
        "road_id": road_id,
        "route_index": route_index,
        "vehicle_id": vehicle_id,
    }

def _validate_current_route_for_decision_state(
    context: _Context,
    record: dict[str, Any],
    consumed: set[str],
) -> None:
    vehicle_id = record["vehicle_id"]
    if (
        vehicle_id not in consumed
        and record["current_route_id"]
        != _planned_by_id(context)[vehicle_id]["initial_route_id"]
    ):
        raise BehaviourControllerV05Error(
            "undecided vehicle route differs from its frozen initial route"
        )


def _vehicle_ledger(context: _Context, raw: bytes, *, expected_time_ms: int) -> dict[str, Any]:
    payload = _keys(
        _strict_json(raw, name="integer vehicle ledger"),
        (
            "active_vehicle_records",
            "cumulative_departed_vehicle_ids",
            "schema_version",
            "time_ms",
        ),
        name="integer vehicle ledger",
    )
    if payload["schema_version"] != VEHICLE_LEDGER_SCHEMA:
        raise BehaviourControllerV05Error("vehicle ledger schema drifted")
    if _exact_int(payload["time_ms"], name="ledger time", minimum=0) != expected_time_ms:
        raise BehaviourControllerV05Error("vehicle ledger time is not exact")
    if type(payload["active_vehicle_records"]) is not list:
        raise BehaviourControllerV05Error("active_vehicle_records must be a list")
    active = [
        _vehicle_record(context, row, name=f"active_vehicle_records[{index}]")
        for index, row in enumerate(payload["active_vehicle_records"])
    ]
    active_ids = [row["vehicle_id"] for row in active]
    if active_ids != sorted(active_ids) or len(active_ids) != len(set(active_ids)):
        raise BehaviourControllerV05Error("active vehicle records must be sorted and unique")
    departed = _string_list(
        payload["cumulative_departed_vehicle_ids"],
        name="cumulative_departed_vehicle_ids",
        sorted_unique=True,
    )
    planned = _planned_by_id(context)
    planned_ids = set(planned)
    if set(departed) - planned_ids or set(active_ids) - set(departed):
        raise BehaviourControllerV05Error("vehicle ledger set relation is invalid")
    if any(planned[vehicle_id]["depart_time_ms"] > expected_time_ms for vehicle_id in departed):
        raise BehaviourControllerV05Error("vehicle ledger departs a vehicle before its plan")
    return {"active": active, "departed": departed, "time_ms": expected_time_ms}


def _signal_receipt(context: _Context, raw: bytes) -> dict[str, Any]:
    payload = _keys(
        _strict_json(raw, name="B1 signal receipt"),
        (
            "arm_id",
            "observed_time_ms",
            "passenger_disallowed_lane_ids",
            "schema_version",
            "severity_id",
            "signal",
        ),
        name="B1 signal receipt",
    )
    if payload["schema_version"] != SIGNAL_SCHEMA or payload["observed_time_ms"] != 1_500_000:
        raise BehaviourControllerV05Error("B1 signal receipt identity or time drifted")
    severity_id = _identifier(payload["severity_id"], name="severity_id")
    maps = context.contract["behaviours"]["B1"]["severity_specific_route_map"]
    if severity_id not in maps:
        raise BehaviourControllerV05Error("B1 signal severity is not frozen")
    arm_id = _identifier(payload["arm_id"], name="arm_id")
    signal = _identifier(payload["signal"], name="signal")
    expected_signal = context.contract["behaviours"]["B1"]["adapter_signal_by_arm"].get(arm_id)
    if signal != expected_signal:
        raise BehaviourControllerV05Error("B1 arm and signal disagree")
    lanes = _string_list(
        payload["passenger_disallowed_lane_ids"],
        name="passenger_disallowed_lane_ids",
    )
    expected_lanes = maps[severity_id]["impaired_lane_ids"] if arm_id == "EVENT" else []
    if lanes != expected_lanes:
        raise BehaviourControllerV05Error("B1 signal lanes disagree with frozen receipt semantics")
    return {
        "arm_id": arm_id,
        "observed_time_ms": 1_500_000,
        "passenger_disallowed_lane_ids": lanes,
        "severity_id": severity_id,
        "signal": signal,
    }


def _active_eligibility(
    context: _Context,
    record: dict[str, Any],
    consumed: set[str],
) -> tuple[bool, str]:
    vehicle_id = record["vehicle_id"]
    plan = _planned_by_id(context)[vehicle_id]
    if vehicle_id in consumed:
        return False, "ALREADY_DECIDED"
    if record["on_internal_edge"]:
        return False, "PERMANENTLY_INELIGIBLE_DOWNSTREAM"
    if (
        record["road_id"] == plan["source_edge_id"]
        and record["route_index"] == 0
        and 0 <= record["lane_position_um"]
        < _edges_by_id(context)[plan["source_edge_id"]]["length_m"] * 1_000_000
    ):
        return True, "UPSTREAM_ACTIVE_ELIGIBLE"
    return False, "PERMANENTLY_INELIGIBLE_DOWNSTREAM"


def _b1_target(context: _Context, signal: dict[str, Any], initial_route_id: str) -> tuple[str, str]:
    if signal["signal"] == "NO_INCIDENT":
        return initial_route_id, "B1_NO_INCIDENT_RETAIN"
    entries = context.contract["behaviours"]["B1"]["severity_specific_route_map"][
        signal["severity_id"]
    ]["entries"]
    mapping = {row["initial_route_id"]: row["target_route_id"] for row in entries}
    if initial_route_id in mapping:
        return mapping[initial_route_id], "B1_REGISTERED_TARGET"
    return initial_route_id, "B1_UNMAPPED_RETAIN"


def build_b1_issue_record(
    contract_raw: bytes,
    bundle_raw: bytes,
    signal_receipt_raw: bytes,
    vehicle_ledger_raw: bytes,
    decision_ledger_raw: bytes,
) -> CanonicalRecord:
    """Classify exact issue-time active/deferred vehicles and make at most one decision."""

    context = _context(contract_raw, bundle_raw)
    signal = _signal_receipt(context, signal_receipt_raw)
    issue_time = context.contract["behaviours"]["B1"]["issue_time_ms"]
    ledger = _vehicle_ledger(context, vehicle_ledger_raw, expected_time_ms=issue_time)
    consumed_before = _decision_ledger(context, decision_ledger_raw)
    planned = _planned_by_id(context)
    departed = set(ledger["departed"])
    if not consumed_before.issubset(departed):
        raise BehaviourControllerV05Error(
            "B1 decision ledger contains a vehicle that has not departed"
        )
    for row in ledger["active"]:
        _validate_current_route_for_decision_state(context, row, consumed_before)
    active_ids = {row["vehicle_id"] for row in ledger["active"]}
    deferred = sorted(set(planned) - departed)
    terminal = sorted(departed - active_ids)
    eligibility: list[dict[str, Any]] = []
    decisions: list[dict[str, Any]] = []
    consumed_after = set(consumed_before)
    for row in ledger["active"]:
        eligible, reason = _active_eligibility(context, row, consumed_before)
        eligibility.append(
            {"eligible": eligible, "reason": reason, "vehicle_id": row["vehicle_id"]}
        )
        if not eligible:
            continue
        plan = planned[row["vehicle_id"]]
        target, decision_reason = _b1_target(context, signal, plan["initial_route_id"])
        decisions.append(
            _decision_payload(
                context,
                behaviour_id="B1",
                vehicle_id=row["vehicle_id"],
                decision_time_ms=issue_time,
                old_route_id=plan["initial_route_id"],
                new_route_id=target,
                reason=decision_reason,
                consumed=True,
            )
        )
        consumed_after.add(row["vehicle_id"])
    payload = {
        "active_eligibility_records": eligibility,
        "adapter_signal_receipt_sha256": _sha256(signal_receipt_raw),
        "behaviour_id": "B1",
        "consumed_vehicle_ids_after": sorted(consumed_after),
        "consumed_vehicle_ids_before": sorted(consumed_before),
        "decision_records": decisions,
        "deferred_vehicle_ids": deferred,
        "demand_route_bundle_sha256": context.bundle_sha256,
        "issue_time_ms": issue_time,
        "movement_via_authority_sha256": MOVEMENT_VIA_AUTHORITY_SHA256,
        "permanently_ineligible_departed_vehicle_ids": terminal,
        "schema_version": B1_ISSUE_SCHEMA,
        "status": STATUS,
        "vehicle_ledger_receipt_sha256": _sha256(vehicle_ledger_raw),
    }
    return _record("B1 issue record", payload)


def _parse_b1_issue(
    context: _Context,
    raw: bytes,
    signal: dict[str, Any],
) -> dict[str, Any]:
    payload = _keys(
        _strict_json(raw, name="B1 issue record"),
        (
            "active_eligibility_records",
            "adapter_signal_receipt_sha256",
            "behaviour_id",
            "consumed_vehicle_ids_after",
            "consumed_vehicle_ids_before",
            "decision_records",
            "deferred_vehicle_ids",
            "demand_route_bundle_sha256",
            "issue_time_ms",
            "movement_via_authority_sha256",
            "permanently_ineligible_departed_vehicle_ids",
            "schema_version",
            "status",
            "vehicle_ledger_receipt_sha256",
        ),
        name="B1 issue record",
    )
    issue_time = context.contract["behaviours"]["B1"]["issue_time_ms"]
    if (
        payload["schema_version"] != B1_ISSUE_SCHEMA
        or payload["behaviour_id"] != "B1"
        or payload["issue_time_ms"] != issue_time
        or payload["status"] != STATUS
        or payload["demand_route_bundle_sha256"] != context.bundle_sha256
        or payload["movement_via_authority_sha256"]
        != MOVEMENT_VIA_AUTHORITY_SHA256
    ):
        raise BehaviourControllerV05Error("B1 issue record identity drifted")
    if payload["adapter_signal_receipt_sha256"] != signal["_raw_sha256"]:
        raise BehaviourControllerV05Error("deferred decision signal differs from issue signal")
    for field in (
        "adapter_signal_receipt_sha256",
        "vehicle_ledger_receipt_sha256",
    ):
        value = payload[field]
        if type(value) is not str or re.fullmatch(r"[0-9a-f]{64}", value) is None:
            raise BehaviourControllerV05Error(f"B1 issue {field} is not a SHA-256")

    planned = _planned_by_id(context)
    planned_ids = set(planned)
    consumed_before = _string_list(
        payload["consumed_vehicle_ids_before"],
        name="consumed_vehicle_ids_before",
        sorted_unique=True,
    )
    consumed_after = _string_list(
        payload["consumed_vehicle_ids_after"],
        name="consumed_vehicle_ids_after",
        sorted_unique=True,
    )
    deferred = _string_list(
        payload["deferred_vehicle_ids"], name="deferred_vehicle_ids", sorted_unique=True
    )
    terminal = _string_list(
        payload["permanently_ineligible_departed_vehicle_ids"],
        name="permanently_ineligible_departed_vehicle_ids",
        sorted_unique=True,
    )
    if set(consumed_before + consumed_after + deferred + terminal) - planned_ids:
        raise BehaviourControllerV05Error("B1 issue contains an unplanned vehicle")

    rows = payload["active_eligibility_records"]
    if type(rows) is not list:
        raise BehaviourControllerV05Error("B1 active eligibility records must be a list")
    active: list[dict[str, Any]] = []
    active_ids: list[str] = []
    for index, value in enumerate(rows):
        row = _keys(
            value,
            ("eligible", "reason", "vehicle_id"),
            name=f"B1 active eligibility[{index}]",
        )
        vehicle_id = _identifier(row["vehicle_id"], name="B1 active vehicle_id")
        eligible = _exact_bool(row["eligible"], name="B1 active eligible")
        reason = _identifier(row["reason"], name="B1 active reason")
        if vehicle_id not in planned:
            raise BehaviourControllerV05Error("B1 active record has an unplanned vehicle")
        expected_reason = (
            "UPSTREAM_ACTIVE_ELIGIBLE"
            if eligible
            else (
                "ALREADY_DECIDED"
                if vehicle_id in consumed_before
                else "PERMANENTLY_INELIGIBLE_DOWNSTREAM"
            )
        )
        if reason != expected_reason or (eligible and vehicle_id in consumed_before):
            raise BehaviourControllerV05Error("B1 active eligibility is internally inconsistent")
        active_ids.append(vehicle_id)
        active.append({"eligible": eligible, "reason": reason, "vehicle_id": vehicle_id})
    if active_ids != sorted(active_ids) or len(active_ids) != len(set(active_ids)):
        raise BehaviourControllerV05Error("B1 active eligibility must be sorted and unique")

    active_set = set(active_ids)
    deferred_set = set(deferred)
    terminal_set = set(terminal)
    if (
        active_set & deferred_set
        or active_set & terminal_set
        or deferred_set & terminal_set
        or active_set | deferred_set | terminal_set != planned_ids
        or not set(consumed_before).issubset(active_set | terminal_set)
    ):
        raise BehaviourControllerV05Error("B1 issue vehicle partition is inconsistent")

    eligible_ids = [row["vehicle_id"] for row in active if row["eligible"]]
    decisions = payload["decision_records"]
    if type(decisions) is not list or len(decisions) != len(eligible_ids):
        raise BehaviourControllerV05Error("B1 decision records do not match eligibility")
    for index, (decision, vehicle_id) in enumerate(zip(decisions, eligible_ids)):
        plan = planned[vehicle_id]
        target, reason = _b1_target(context, signal, plan["initial_route_id"])
        expected = _decision_payload(
            context,
            behaviour_id="B1",
            vehicle_id=vehicle_id,
            decision_time_ms=issue_time,
            old_route_id=plan["initial_route_id"],
            new_route_id=target,
            reason=reason,
            consumed=True,
        )
        if decision != expected:
            raise BehaviourControllerV05Error(
                f"B1 decision record {index} is not the exact frozen decision"
            )
    if set(consumed_after) != set(consumed_before) | set(eligible_ids):
        raise BehaviourControllerV05Error("B1 consumed ledger transition is inconsistent")

    payload["active_eligibility_records"] = active
    payload["consumed_vehicle_ids_before"] = consumed_before
    payload["consumed_vehicle_ids_after"] = consumed_after
    payload["deferred_vehicle_ids"] = deferred
    payload["permanently_ineligible_departed_vehicle_ids"] = terminal
    return payload

def build_b1_deferred_departure_record(
    contract_raw: bytes,
    bundle_raw: bytes,
    signal_receipt_raw: bytes,
    issue_record_raw: bytes,
    departure_receipt_raw: bytes,
    decision_ledger_raw: bytes,
) -> CanonicalRecord:
    """Decide one actually departed deferred vehicle before the next traffic step."""

    context = _context(contract_raw, bundle_raw)
    signal = _signal_receipt(context, signal_receipt_raw)
    signal["_raw_sha256"] = _sha256(signal_receipt_raw)
    issue = _parse_b1_issue(context, issue_record_raw, signal)
    receipt = _keys(
        _strict_json(departure_receipt_raw, name="deferred departure receipt"),
        ("schema_version", "time_ms", "vehicle_record"),
        name="deferred departure receipt",
    )
    if receipt["schema_version"] != B1_DEPARTURE_SCHEMA:
        raise BehaviourControllerV05Error("deferred departure schema drifted")
    time_ms = _exact_int(receipt["time_ms"], name="departure time", minimum=1_560_000)
    vehicle = _vehicle_record(context, receipt["vehicle_record"], name="deferred vehicle")
    vehicle_id = vehicle["vehicle_id"]
    if vehicle_id not in issue["deferred_vehicle_ids"]:
        raise BehaviourControllerV05Error("vehicle was not deferred at B1 issue")
    consumed = _decision_ledger(context, decision_ledger_raw)
    if not set(issue["consumed_vehicle_ids_after"]).issubset(consumed):
        raise BehaviourControllerV05Error("decision ledger rolled back after B1 issue")
    if vehicle_id in consumed:
        raise BehaviourControllerV05Error("maximum one route decision would be exceeded")
    _validate_current_route_for_decision_state(context, vehicle, consumed)
    plan = _planned_by_id(context)[vehicle_id]
    if time_ms != plan["depart_time_ms"]:
        raise BehaviourControllerV05Error(
            "deferred departure time differs from the frozen departure plan"
        )
    eligible, eligibility_reason = _active_eligibility(context, vehicle, consumed)
    decision: dict[str, Any] | None = None
    consumed_after = set(consumed)
    if eligible:
        plan = _planned_by_id(context)[vehicle_id]
        target, reason = _b1_target(context, signal, plan["initial_route_id"])
        decision = _decision_payload(
            context,
            behaviour_id="B1",
            vehicle_id=vehicle_id,
            decision_time_ms=time_ms,
            old_route_id=plan["initial_route_id"],
            new_route_id=target,
            reason=reason,
            consumed=True,
        )
        consumed_after.add(vehicle_id)
    remaining = sorted(
        set(issue["deferred_vehicle_ids"]) - set(consumed) - {vehicle_id}
    )
    return _record(
        "B1 deferred departure record",
        {
            "behaviour_id": "B1",
            "consumed_vehicle_ids_after": sorted(consumed_after),
            "decision_record": decision,
            "demand_route_bundle_sha256": context.bundle_sha256,
            "eligibility_reason": eligibility_reason,
            "eligible": eligible,
            "issue_record_sha256": _sha256(issue_record_raw),
            "movement_via_authority_sha256": MOVEMENT_VIA_AUTHORITY_SHA256,
            "remaining_deferred_vehicle_ids": remaining,
            "schema_version": "T2-B1-DEFERRED-DECISION-v0.1",
            "status": STATUS,
            "time_ms": time_ms,
            "vehicle_id": vehicle_id,
        },
    )

def _unavailable_from_lanes(context: _Context, lanes: Sequence[str]) -> tuple[str, ...]:
    lane_ids = list(lanes)
    if lane_ids not in ([], ["u_c_1"], ["u_c_0", "u_c_1"]):
        raise BehaviourControllerV05Error("lane-state set is not one frozen availability state")
    lane_set = set(lane_ids)
    return tuple(
        movement["movement_id"]
        for movement in context.bundle["movement_lane_binding_records"]
        if movement["from_lane"] in lane_set or movement["to_lane"] in lane_set
    )


def derive_unavailable_movements(
    contract_raw: bytes,
    bundle_raw: bytes,
    passenger_disallowed_lane_ids: Sequence[str],
) -> tuple[str, ...]:
    """Derive blocked movements in frozen movement-record order from exact lanes."""

    context = _context(contract_raw, bundle_raw)
    if type(passenger_disallowed_lane_ids) not in (list, tuple):
        raise BehaviourControllerV05Error("passenger_disallowed_lane_ids must be a sequence")
    lanes = [_identifier(item, name="disallowed lane") for item in passenger_disallowed_lane_ids]
    if len(lanes) != len(set(lanes)):
        raise BehaviourControllerV05Error("disallowed lanes contain duplicates")
    return _unavailable_from_lanes(context, lanes)


def _validated_weights(context: _Context, edge_weights_us: object) -> dict[str, int]:
    if type(edge_weights_us) is not dict:
        raise BehaviourControllerV05Error("edge weights must be a dictionary")
    expected = set(_edges_by_id(context))
    if set(edge_weights_us) != expected:
        raise BehaviourControllerV05Error("edge weight key set is not exact")
    return {
        edge_id: _exact_int(edge_weights_us[edge_id], name=f"weight[{edge_id}]", minimum=1)
        for edge_id in sorted(expected)
    }


def _dijkstra(
    context: _Context,
    source_edge_id: str,
    sink_edge_id: str,
    edge_weights_us: dict[str, int],
    unavailable_movement_ids: Sequence[str],
) -> tuple[str, ...]:
    edges = _edges_by_id(context)
    source = _identifier(source_edge_id, name="source_edge_id")
    sink = _identifier(sink_edge_id, name="sink_edge_id")
    if source not in edges or sink not in edges:
        raise BehaviourControllerV05Error("Dijkstra endpoint is not a frozen edge")
    weights = _validated_weights(context, edge_weights_us)
    movement_ids = {
        row["movement_id"] for row in context.bundle["movement_lane_binding_records"]
    }
    unavailable = [
        _identifier(item, name="unavailable movement") for item in unavailable_movement_ids
    ]
    if len(unavailable) != len(set(unavailable)) or set(unavailable) - movement_ids:
        raise BehaviourControllerV05Error("unavailable movement set is invalid")
    unavailable_set = set(unavailable)
    adjacency: dict[str, list[tuple[str, str]]] = {edge_id: [] for edge_id in edges}
    for movement in context.bundle["movement_lane_binding_records"]:
        if movement["movement_id"] in unavailable_set:
            continue
        from_edge = movement["from_lane"].rsplit("_", 1)[0]
        to_edge = movement["to_lane"].rsplit("_", 1)[0]
        adjacency[from_edge].append((to_edge, movement["movement_id"]))
    queue: list[tuple[int, tuple[str, ...], str]] = [
        (weights[source], (source,), source)
    ]
    settled: set[str] = set()
    while queue:
        cost, path, edge_id = heapq.heappop(queue)
        if edge_id in settled:
            continue
        settled.add(edge_id)
        if edge_id == sink:
            frozen = {
                tuple(row["edge_ids"]) for row in context.bundle["route_records"]
            }
            if path not in frozen or len(path) != len(set(path)):
                raise BehaviourControllerV05Error(
                    "Dijkstra result is not one loop-free frozen route"
                )
            return path
        for next_edge, movement_id in sorted(adjacency[edge_id]):
            if movement_id in unavailable_set or next_edge in path:
                continue
            heapq.heappush(
                queue,
                (cost + weights[next_edge], path + (next_edge,), next_edge),
            )
    raise BehaviourControllerV05Error("frozen OD has no available route")


def movement_resolved_dijkstra(
    contract_raw: bytes,
    bundle_raw: bytes,
    source_edge_id: str,
    sink_edge_id: str,
    edge_weights_us: dict[str, int],
    unavailable_movement_ids: Sequence[str] = (),
) -> tuple[str, ...]:
    """Run the frozen movement-resolved integer shortest-path calculation."""

    context = _context(contract_raw, bundle_raw)
    return _dijkstra(
        context,
        source_edge_id,
        sink_edge_id,
        edge_weights_us,
        unavailable_movement_ids,
    )


def _free_flow_weights(context: _Context) -> dict[str, int]:
    return {
        edge_id: free_flow_travel_time_us(row["length_m"])
        for edge_id, row in sorted(_edges_by_id(context).items())
    }


def _epoch_payload(
    context: _Context,
    *,
    epoch_index: int,
    update_time_ms: int | None,
    previous_epoch_sha256: str | None,
    sample_receipt_sha256: str | None,
    availability_receipt_sha256: str | None,
    selected_availability_observed_time_ms: int | None,
    selected_disallowed_lanes: Sequence[str],
    unavailable_movements: Sequence[str],
    observations: Sequence[dict[str, Any]],
    weights: dict[str, int],
    route_table: Sequence[dict[str, Any]],
    input_history_records: Sequence[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "availability_receipt_sha256": availability_receipt_sha256,
        "demand_route_bundle_sha256": context.bundle_sha256,
        "edge_observation_records": list(observations),
        "edge_weight_records": [
            {"edge_id": edge_id, "weight_us": weights[edge_id]}
            for edge_id in sorted(weights)
        ],
        "epoch_index": epoch_index,
        "input_history_records": list(input_history_records),
        "movement_via_authority_sha256": MOVEMENT_VIA_AUTHORITY_SHA256,
        "previous_epoch_sha256": previous_epoch_sha256,
        "route_table_records": list(route_table),
        "sample_receipt_sha256": sample_receipt_sha256,
        "schema_version": B2_EPOCH_SCHEMA,
        "selected_availability_observed_time_ms": selected_availability_observed_time_ms,
        "selected_passenger_disallowed_lane_ids": list(selected_disallowed_lanes),
        "status": STATUS,
        "unavailable_movement_ids": list(unavailable_movements),
        "update_time_ms": update_time_ms,
    }


def _initial_epoch_payload(context: _Context) -> dict[str, Any]:
    return _epoch_payload(
        context,
        epoch_index=0,
        update_time_ms=None,
        previous_epoch_sha256=None,
        sample_receipt_sha256=None,
        availability_receipt_sha256=None,
        selected_availability_observed_time_ms=None,
        selected_disallowed_lanes=(),
        unavailable_movements=(),
        observations=(),
        weights=_free_flow_weights(context),
        route_table=(),
        input_history_records=(),
    )


def build_initial_b2_epoch(contract_raw: bytes, bundle_raw: bytes) -> CanonicalRecord:
    """Create epoch zero with exact free-flow integer edge weights."""

    context = _context(contract_raw, bundle_raw)
    return _record("B2 initial epoch", _initial_epoch_payload(context))


def _replay_epoch_history(
    context: _Context,
    input_history_records: object,
) -> tuple[dict[str, Any], dict[str, int], list[dict[str, Any]]]:
    if type(input_history_records) is not list:
        raise BehaviourControllerV05Error("B2 input history must be a list")
    updates = context.contract["behaviours"]["B2"]["update_times_ms"]
    if len(input_history_records) > len(updates):
        raise BehaviourControllerV05Error("B2 input history exceeds five epochs")

    expected = _initial_epoch_payload(context)
    weights = _free_flow_weights(context)
    previous_raw = _canonical_json(expected)
    history: list[dict[str, Any]] = []
    for offset, value in enumerate(input_history_records):
        epoch_index = offset + 1
        row = _keys(
            value,
            (
                "lane_state_receipts_payload",
                "sample_receipt_payload",
                "update_time_ms",
            ),
            name=f"B2 input history[{offset}]",
        )
        update_time_ms = _exact_int(
            row["update_time_ms"], name=f"B2 input history[{offset}].time", minimum=0
        )
        if update_time_ms != updates[offset]:
            raise BehaviourControllerV05Error("B2 input history is not sequential")
        sample_raw = _canonical_json(row["sample_receipt_payload"])
        lane_raw = _canonical_json(row["lane_state_receipts_payload"])
        samples = _sample_receipt(context, sample_raw, update_time_ms=update_time_ms)
        selected_time, selected_lanes = _lane_state_selection(
            context,
            lane_raw,
            cutoff_time_ms=update_time_ms - 60_000,
        )
        unavailable = _unavailable_from_lanes(context, selected_lanes)
        observations: list[dict[str, Any]] = []
        next_weights: dict[str, int] = {}
        for edge_id in sorted(_edges_by_id(context)):
            length_m = _edges_by_id(context)[edge_id]["length_m"]
            observation = aggregate_b2_window(length_m, samples[edge_id])
            observations.append(
                {"edge_id": edge_id, "observed_weight_us": observation}
            )
            next_weights[edge_id] = update_ewma_us(weights[edge_id], observation)
        route_table = _route_table(context, next_weights, unavailable)
        history.append(
            {
                "lane_state_receipts_payload": row["lane_state_receipts_payload"],
                "sample_receipt_payload": row["sample_receipt_payload"],
                "update_time_ms": update_time_ms,
            }
        )
        expected = _epoch_payload(
            context,
            epoch_index=epoch_index,
            update_time_ms=update_time_ms,
            previous_epoch_sha256=_sha256(previous_raw),
            sample_receipt_sha256=_sha256(sample_raw),
            availability_receipt_sha256=_sha256(lane_raw),
            selected_availability_observed_time_ms=selected_time,
            selected_disallowed_lanes=selected_lanes,
            unavailable_movements=unavailable,
            observations=observations,
            weights=next_weights,
            route_table=route_table,
            input_history_records=history,
        )
        previous_raw = _canonical_json(expected)
        weights = next_weights
    return expected, weights, history


def _parse_epoch(context: _Context, raw: bytes) -> dict[str, Any]:
    payload = _keys(
        _strict_json(raw, name="B2 epoch"),
        (
            "availability_receipt_sha256",
            "demand_route_bundle_sha256",
            "edge_observation_records",
            "edge_weight_records",
            "epoch_index",
            "input_history_records",
            "movement_via_authority_sha256",
            "previous_epoch_sha256",
            "route_table_records",
            "sample_receipt_sha256",
            "schema_version",
            "selected_availability_observed_time_ms",
            "selected_passenger_disallowed_lane_ids",
            "status",
            "unavailable_movement_ids",
            "update_time_ms",
        ),
        name="B2 epoch",
    )
    if (
        payload["schema_version"] != B2_EPOCH_SCHEMA
        or payload["status"] != STATUS
        or payload["demand_route_bundle_sha256"] != context.bundle_sha256
        or payload["movement_via_authority_sha256"]
        != MOVEMENT_VIA_AUTHORITY_SHA256
    ):
        raise BehaviourControllerV05Error("B2 epoch identity drifted")
    expected, weights, history = _replay_epoch_history(
        context, payload["input_history_records"]
    )
    if payload != expected:
        raise BehaviourControllerV05Error(
            "B2 epoch fails complete sequential replay validation"
        )
    result = dict(payload)
    result["_weights"] = weights
    result["_epoch_index"] = len(history)
    result["_input_history_records"] = history
    return result

def _sample_receipt(
    context: _Context,
    raw: bytes,
    *,
    update_time_ms: int,
) -> dict[str, list[tuple[int, str | None]]]:
    payload = _keys(
        _strict_json(raw, name="B2 sample receipt"),
        ("samples", "schema_version"),
        name="B2 sample receipt",
    )
    if payload["schema_version"] != SAMPLE_SCHEMA or type(payload["samples"]) is not list:
        raise BehaviourControllerV05Error("B2 sample receipt schema drifted")
    edges = sorted(_edges_by_id(context))
    times = list(range(update_time_ms - 120_000, update_time_ms - 60_000, 5_000))
    expected_pairs = [(time_ms, edge_id) for time_ms in times for edge_id in edges]
    if len(payload["samples"]) != len(expected_pairs):
        raise BehaviourControllerV05Error("B2 sample receipt is not a 12-sample complete window")
    by_edge: dict[str, list[tuple[int, str | None]]] = {edge_id: [] for edge_id in edges}
    for index, (row, expected_pair) in enumerate(zip(payload["samples"], expected_pairs)):
        row = _keys(
            row,
            ("edge_id", "mean_speed_mps_decimal", "sample_time_ms", "vehicle_count"),
            name=f"sample[{index}]",
        )
        edge_id = _identifier(row["edge_id"], name=f"sample[{index}].edge_id")
        sample_time = _exact_int(
            row["sample_time_ms"], name=f"sample[{index}].sample_time_ms", minimum=0
        )
        if (sample_time, edge_id) != expected_pair:
            raise BehaviourControllerV05Error("B2 sample order or time window drifted")
        count = _exact_int(
            row["vehicle_count"], name=f"sample[{index}].vehicle_count", minimum=0
        )
        speed = row["mean_speed_mps_decimal"]
        if count == 0:
            if speed is not None:
                raise BehaviourControllerV05Error("empty B2 sample speed must be null")
        else:
            _decimal_ratio(speed, name=f"sample[{index}].mean_speed_mps_decimal")
        by_edge[edge_id].append((count, speed))
    if max(times) >= update_time_ms - 60_000:
        raise BehaviourControllerV05Error("B2 sample receipt leaks beyond the lag cutoff")
    return by_edge


def _lane_state_selection(
    context: _Context,
    raw: bytes,
    *,
    cutoff_time_ms: int,
) -> tuple[int, list[str]]:
    payload = _keys(
        _strict_json(raw, name="B2 lane-state receipts"),
        ("receipts", "schema_version"),
        name="B2 lane-state receipts",
    )
    if payload["schema_version"] != LANE_STATE_SCHEMA or type(payload["receipts"]) is not list:
        raise BehaviourControllerV05Error("B2 lane-state receipt schema drifted")
    if not payload["receipts"]:
        raise BehaviourControllerV05Error("B2 lane-state receipts are empty")
    parsed: list[tuple[int, list[str]]] = []
    for index, row in enumerate(payload["receipts"]):
        row = _keys(
            row,
            ("observed_time_ms", "passenger_disallowed_lane_ids"),
            name=f"lane receipt[{index}]",
        )
        time_ms = _exact_int(
            row["observed_time_ms"], name=f"lane receipt[{index}].time", minimum=0
        )
        if time_ms > cutoff_time_ms:
            raise BehaviourControllerV05Error("lane-state evidence crosses the lag cutoff")
        lanes = _string_list(
            row["passenger_disallowed_lane_ids"],
            name=f"lane receipt[{index}].lanes",
        )
        _unavailable_from_lanes(context, lanes)
        parsed.append((time_ms, lanes))
    times = [row[0] for row in parsed]
    if times != sorted(times) or len(times) != len(set(times)):
        raise BehaviourControllerV05Error("lane-state receipts must have unique sorted times")
    return parsed[-1]


def _route_table(
    context: _Context,
    weights: dict[str, int],
    unavailable: Sequence[str],
) -> list[dict[str, Any]]:
    source_edges = {
        row["source_id"]: row["source_edge_id"]
        for row in context.bundle["source_records"]
    }
    od_rows: dict[str, tuple[str, str]] = {}
    for planned in context.bundle["planned_vehicle_records"]:
        od_rows[planned["od_id"]] = (
            source_edges[planned["source_id"]], planned["sink_edge_id"]
        )
    if len(od_rows) != 4:
        raise BehaviourControllerV05Error("frozen bundle does not contain exactly four ODs")
    result: list[dict[str, Any]] = []
    for od_id in sorted(od_rows):
        source, sink = od_rows[od_id]
        edge_ids = _dijkstra(context, source, sink, weights, unavailable)
        result.append(
            {
                "edge_ids": list(edge_ids),
                "od_id": od_id,
                "route_id": _route_id_for_edges(context, edge_ids),
            }
        )
    return result


def build_b2_epoch(
    contract_raw: bytes,
    bundle_raw: bytes,
    previous_epoch_raw: bytes,
    sample_receipt_raw: bytes,
    lane_state_receipts_raw: bytes,
    update_time_ms: int,
) -> CanonicalRecord:
    """Build one of five exact lagged B2 weight-and-route-table epochs."""

    context = _context(contract_raw, bundle_raw)
    previous = _parse_epoch(context, previous_epoch_raw)
    requested_time = _exact_int(update_time_ms, name="update_time_ms", minimum=0)
    next_index = previous["_epoch_index"] + 1
    updates = context.contract["behaviours"]["B2"]["update_times_ms"]
    if next_index > len(updates) or requested_time != updates[next_index - 1]:
        raise BehaviourControllerV05Error("requested B2 update is not the next frozen epoch")
    sample_payload = _strict_json(sample_receipt_raw, name="B2 sample receipt")
    lane_payload = _strict_json(lane_state_receipts_raw, name="B2 lane-state receipts")
    history = list(previous["_input_history_records"])
    history.append(
        {
            "lane_state_receipts_payload": lane_payload,
            "sample_receipt_payload": sample_payload,
            "update_time_ms": requested_time,
        }
    )
    expected, _, replayed_history = _replay_epoch_history(context, history)
    if len(replayed_history) != next_index:
        raise BehaviourControllerV05Error("B2 epoch replay length drifted")
    return _record("B2 epoch", expected)

def build_b2_active_decisions(
    contract_raw: bytes,
    bundle_raw: bytes,
    epoch_raw: bytes,
    vehicle_ledger_raw: bytes,
    decision_ledger_raw: bytes,
) -> CanonicalRecord:
    """Apply one frozen B2 epoch table to undecided upstream active vehicles."""

    context = _context(contract_raw, bundle_raw)
    epoch = _parse_epoch(context, epoch_raw)
    if epoch["_epoch_index"] == 0:
        raise BehaviourControllerV05Error("B2 route table is unavailable before first epoch")
    update_time = epoch["update_time_ms"]
    ledger = _vehicle_ledger(context, vehicle_ledger_raw, expected_time_ms=update_time)
    consumed_before = _decision_ledger(context, decision_ledger_raw)
    planned = _planned_by_id(context)
    if not consumed_before.issubset(set(ledger["departed"])):
        raise BehaviourControllerV05Error(
            "B2 decision ledger contains a vehicle that has not departed"
        )
    for vehicle in ledger["active"]:
        _validate_current_route_for_decision_state(context, vehicle, consumed_before)
    table_rows = epoch["route_table_records"]
    if type(table_rows) is not list or len(table_rows) != 4:
        raise BehaviourControllerV05Error("B2 epoch route table is incomplete")
    table: dict[str, str] = {}
    for row in table_rows:
        row = _keys(row, ("edge_ids", "od_id", "route_id"), name="route table row")
        route_id = _identifier(row["route_id"], name="route table route_id")
        if route_id != _route_id_for_edges(context, row["edge_ids"]):
            raise BehaviourControllerV05Error("B2 route-table route identity drifted")
        table[_identifier(row["od_id"], name="route table od_id")] = route_id
    if len(table) != 4:
        raise BehaviourControllerV05Error("B2 route table has duplicate ODs")
    eligibility: list[dict[str, Any]] = []
    decisions: list[dict[str, Any]] = []
    consumed_after = set(consumed_before)
    for vehicle in ledger["active"]:
        eligible, reason = _active_eligibility(context, vehicle, consumed_before)
        eligibility.append(
            {
                "eligible": eligible,
                "reason": reason,
                "vehicle_id": vehicle["vehicle_id"],
            }
        )
        if not eligible:
            continue
        plan = planned[vehicle["vehicle_id"]]
        if plan["od_id"] not in table:
            raise BehaviourControllerV05Error("planned OD is absent from the B2 route table")
        decisions.append(
            _decision_payload(
                context,
                behaviour_id="B2",
                vehicle_id=vehicle["vehicle_id"],
                decision_time_ms=update_time,
                old_route_id=plan["initial_route_id"],
                new_route_id=table[plan["od_id"]],
                reason="B2_EPOCH_ROUTE",
                consumed=True,
            )
        )
        consumed_after.add(vehicle["vehicle_id"])
    deferred = sorted(set(planned) - set(ledger["departed"]))
    return _record(
        "B2 active decisions",
        {
            "active_eligibility_records": eligibility,
            "behaviour_id": "B2",
            "consumed_vehicle_ids_after": sorted(consumed_after),
            "decision_records": decisions,
            "deferred_vehicle_ids": deferred,
            "demand_route_bundle_sha256": context.bundle_sha256,
            "epoch_sha256": _sha256(epoch_raw),
            "movement_via_authority_sha256": MOVEMENT_VIA_AUTHORITY_SHA256,
            "schema_version": B2_DECISION_SCHEMA,
            "status": STATUS,
            "update_time_ms": update_time,
            "vehicle_ledger_receipt_sha256": _sha256(vehicle_ledger_raw),
        },
    )

def build_b2_deferred_departure_decision(
    contract_raw: bytes,
    bundle_raw: bytes,
    flushed_epoch_raws: Sequence[bytes],
    departure_receipt_raw: bytes,
    decision_ledger_raw: bytes,
) -> CanonicalRecord:
    """Use the greatest fully replayed B2 epoch before an exact planned departure."""

    context = _context(contract_raw, bundle_raw)
    receipt = _keys(
        _strict_json(departure_receipt_raw, name="B2 deferred departure receipt"),
        ("schema_version", "time_ms", "vehicle_record"),
        name="B2 deferred departure receipt",
    )
    if receipt["schema_version"] != B2_DEPARTURE_SCHEMA:
        raise BehaviourControllerV05Error("B2 deferred departure schema drifted")
    time_ms = _exact_int(receipt["time_ms"], name="B2 departure time", minimum=0)
    vehicle = _vehicle_record(context, receipt["vehicle_record"], name="B2 deferred vehicle")
    vehicle_id = vehicle["vehicle_id"]
    plan = _planned_by_id(context)[vehicle_id]
    if time_ms != plan["depart_time_ms"]:
        raise BehaviourControllerV05Error(
            "B2 deferred departure time differs from the frozen departure plan"
        )

    updates = context.contract["behaviours"]["B2"]["update_times_ms"]
    if time_ms in updates:
        raise BehaviourControllerV05Error(
            "departure at a B2 update belongs to the flushed active snapshot"
        )
    required_updates = [update for update in updates if update < time_ms]
    if not required_updates:
        raise BehaviourControllerV05Error(
            "B2 route table is unavailable before the first epoch"
        )
    if type(flushed_epoch_raws) not in (list, tuple):
        raise BehaviourControllerV05Error("flushed_epoch_raws must be a list or tuple")
    if len(flushed_epoch_raws) != len(required_updates):
        raise BehaviourControllerV05Error(
            "B2 deferred decision lacks the complete flushed epoch prefix"
        )

    parsed_epochs: list[dict[str, Any]] = []
    previous_raw: bytes | None = None
    for index, (raw, expected_time) in enumerate(
        zip(flushed_epoch_raws, required_updates), start=1
    ):
        if type(raw) is not bytes:
            raise BehaviourControllerV05Error("each flushed B2 epoch requires exact bytes")
        epoch = _parse_epoch(context, raw)
        if epoch["_epoch_index"] != index or epoch["update_time_ms"] != expected_time:
            raise BehaviourControllerV05Error("flushed B2 epoch prefix is not exact")
        if previous_raw is not None and epoch["previous_epoch_sha256"] != _sha256(
            previous_raw
        ):
            raise BehaviourControllerV05Error("flushed B2 epoch chain is discontinuous")
        parsed_epochs.append(epoch)
        previous_raw = raw
    selected = parsed_epochs[-1]
    if selected["update_time_ms"] >= time_ms:
        raise BehaviourControllerV05Error("selected B2 epoch is not earlier than departure")

    consumed = _decision_ledger(context, decision_ledger_raw)
    if vehicle_id in consumed:
        raise BehaviourControllerV05Error("maximum one route decision would be exceeded")
    _validate_current_route_for_decision_state(context, vehicle, consumed)
    eligible, eligibility_reason = _active_eligibility(context, vehicle, consumed)
    decision: dict[str, Any] | None = None
    consumed_after = set(consumed)
    if eligible:
        table = {
            row["od_id"]: row["route_id"] for row in selected["route_table_records"]
        }
        if plan["od_id"] not in table:
            raise BehaviourControllerV05Error("planned OD is absent from the B2 route table")
        decision = _decision_payload(
            context,
            behaviour_id="B2",
            vehicle_id=vehicle_id,
            decision_time_ms=time_ms,
            old_route_id=plan["initial_route_id"],
            new_route_id=table[plan["od_id"]],
            reason="B2_GREATEST_FLUSHED_EPOCH_ROUTE",
            consumed=True,
        )
        consumed_after.add(vehicle_id)
    return _record(
        "B2 deferred departure decision",
        {
            "behaviour_id": "B2",
            "consumed_vehicle_ids_after": sorted(consumed_after),
            "decision_record": decision,
            "departure_receipt_sha256": _sha256(departure_receipt_raw),
            "demand_route_bundle_sha256": context.bundle_sha256,
            "eligibility_reason": eligibility_reason,
            "eligible": eligible,
            "movement_via_authority_sha256": MOVEMENT_VIA_AUTHORITY_SHA256,
            "schema_version": B2_DEFERRED_DECISION_SCHEMA,
            "selected_epoch_index": selected["_epoch_index"],
            "selected_epoch_sha256": _sha256(flushed_epoch_raws[-1]),
            "selected_epoch_update_time_ms": selected["update_time_ms"],
            "status": STATUS,
            "time_ms": time_ms,
            "vehicle_id": vehicle_id,
        },
    )

__all__ = [
    "B1_DEPARTURE_SCHEMA",
    "B1_ISSUE_SCHEMA",
    "B2_DECISION_SCHEMA",
    "B2_DEFERRED_DECISION_SCHEMA",
    "B2_DEPARTURE_SCHEMA",
    "B2_EPOCH_SCHEMA",
    "BehaviourControllerV05Error",
    "CanonicalRecord",
    "DB_SV_GATE_STATUS",
    "DECISION_LEDGER_SCHEMA",
    "FROZEN_COMPILED_NETWORK_VALIDATOR_SOURCE_SHA256",
    "FROZEN_MAPPING_BUNDLE_SOURCE_SHA256",
    "LANE_STATE_SCHEMA",
    "MOVEMENT_VIA_AUTHORITY_SHA256",
    "SAMPLE_SCHEMA",
    "SIGNAL_SCHEMA",
    "STATUS",
    "VEHICLE_LEDGER_SCHEMA",
    "aggregate_b2_window",
    "build_b0_record",
    "build_b1_deferred_departure_record",
    "build_b1_issue_record",
    "build_b2_active_decisions",
    "build_b2_deferred_departure_decision",
    "build_b2_epoch",
    "build_decision_ledger",
    "build_initial_b2_epoch",
    "decimal_speed_um_per_s",
    "derive_unavailable_movements",
    "free_flow_travel_time_us",
    "movement_resolved_dijkstra",
    "occupied_sample_travel_time_us",
    "round_half_even_ratio",
    "update_ewma_us",
    "verify_behaviour_inputs",
]

"""Fail-closed v0.5 road-traffic demand/route bundle generator.

This module never imports TraCI and never starts SUMO. It only creates and
verifies canonical development-input artifacts. The caller must bind the exact
v0.5 contract file SHA-256; that contract binds the v0.4 movement authority.
Generation does not lift DRAFT/HOLD/NOT_RUN governance.
"""

from __future__ import annotations

import hashlib
import json
import math
import unicodedata
from collections import defaultdict
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

CONTRACT_SCHEMA_VERSION = "0.5.0-DRAFT-NOT-RUN"
STRUCTURAL_SCHEMA_VERSION = "0.4.0"
BUNDLE_SCHEMA_VERSION = "T2-DEMAND-ROUTE-BUNDLE-v0.5.0"
BUNDLE_DIGEST_FIELD = "demand_route_bundle_sha256"
AUTHORITY_PROJECTION_SCHEMA_VERSION = "T2-DEMAND-AUTHORITY-PROJECTION-v0.1.0"
AUTHORITY_PROJECTION_ALGORITHM_ID = (
    "T2-DUAL-YAML-TO-CANONICAL-ORDERED-JSON-PROJECTION-v0.1.0"
)
FROZEN_CONTRACT_ARTIFACT_SHA256 = (
    "e53b81fe2d5ad0558066e86febae50a0e332d834ec310379a2656237541d36b6"
)
FROZEN_CONTRACT_PAYLOAD_SHA256 = (
    "a5b029ce03c99e9978d3085a945c06d8df431b41f33bfaf8abc6be28272e15e6"
)
FROZEN_STRUCTURAL_CONTRACT_ARTIFACT_SHA256 = (
    "e717f076bada5bd79095ee0b63cdc6c41eadcc5e415dbcc98391e91ee73c0ca0"
)
FROZEN_AUTHORITY_PROJECTION_ARTIFACT_SHA256 = (
    "600d0e50b6ac85c98b1d0d8ead54cd4b39c52429b0163932d31cce6a01ac3a4e"
)
FROZEN_AUTHORITY_PROJECTION_PAYLOAD_SHA256 = (
    "6b2ab664df3763974f79268a481dfad6785a362b027054304d75337b1d55c879"
)
SECOND_IMPLEMENTATION_STATUS = "AVAILABLE_SOFTWARE_CROSSCHECK_NOT_EXTERNAL"
SECOND_IMPLEMENTATION_EXTERNAL_INDEPENDENT_EVIDENCE = False
MAX_AUTHORITY_BYTES = 512_000
MAX_BUNDLE_BYTES = 1_500_000
MAX_PARSE_DEPTH = 64
MAX_PARSE_NODES = 250_000
MAX_STRING_CHARACTERS = 100_000
MAX_IDENTIFIER_CHARACTERS = 128
MAX_INTEGER_DIGITS = 20
MAX_COLLECTION_ITEMS = 10_000
_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONTRACT_PATH = (
    _ROOT / "configs" / "physics" / "t2_demand_behaviour_contract_v0.5.yaml"
)
DEFAULT_STRUCTURAL_CONTRACT_PATH = (
    _ROOT / "configs" / "physics" / "t2_sumo_structural_contract.yaml"
)
DEFAULT_AUTHORITY_PROJECTION_PATH = (
    _ROOT / "configs" / "physics" / "t2_demand_authority_projection_v0.5.json"
)
_CONTRACT_KEYS = (
    "schema_version", "document_id", "decision_date", "status", "gate_decision",
    "contract_payload_sha256", "domain_scope", "authority",
    "reference_implementation", "canonicalization", "simulation_clock",
    "hash_counter", "source_records", "demand_profiles", "departure_generation",
    "od_and_initial_route_assignment", "vehicle_type_record", "road_edge_records",
    "movement_lane_bindings", "route_universe", "planned_vehicle_record",
    "behaviours", "bundle_contract", "paired_arm_identity", "sumo_api_micro_gates",
    "pre_execution_invariants", "failure_governance",
)
_SOURCE_FIELDS = (
    "source_id", "source_order", "source_code", "origin_node_id", "source_edge_id",
    "same_corridor_destination_node_id", "cross_corridor_destination_node_id",
)
_PROFILE_FIELDS = (
    "profile_id", "vehicles_per_hour_per_source", "vehicles_per_source",
    "total_vehicles", "departure_stratum_width_slots",
)
_EDGE_FIELDS = ("edge_id", "from_node", "to_node", "length_m")
_MOVEMENT_FIELDS = ("movement_id", "tls_id", "from_lane", "to_lane")
_ROUTE_FIELDS = (
    "route_id", "source_id", "destination_node_id", "sink_edge_id", "edge_ids",
    "node_ids", "movement_records", "ordered_event_lane_requirements",
    "event_edge_internal_lane_change",
)
_PLANNED_FIELDS = (
    "vehicle_id", "source_id", "source_order", "source_ordinal", "origin_node_id",
    "source_edge_id", "destination_node_id", "sink_edge_id", "od_id",
    "vehicle_type_id", "depart_step", "depart_time_ms",
    "depart_time_seconds_decimal", "departLane", "departPos", "departSpeed",
    "arrivalLane", "arrivalPos", "arrivalSpeed", "initial_route_id",
    "initial_route_edge_ids",
)
_PREIMAGE_KEYS = (
    "bundle_schema_version", "contract_document_id", "generator_algorithm_ids",
    "seed", "profile_id", "vehicle_type_record", "source_records",
    "road_edge_records", "movement_lane_binding_records", "route_records",
    "planned_vehicle_records", "behaviour_records",
)
# De-facto frozen by the twelve goldens and named executable reference. A later
# contract revision should also list this exact mapping; the loader validates it
# when present.
GENERATOR_ALGORITHM_IDS = MappingProxyType({
    "counter": "T2-SHA256-COUNTER-v1",
    "departure": "T2-STRATIFIED-DEPARTURE-v1",
    "od": "T2-HASH-RANK-BALANCED-OD-v1",
    "initial_route": "T2-HASH-RANK-VARIANT-v1",
})
_COUNTER_PURPOSES = frozenset({"DEPART_SLOT", "OD_RANK", "ROUTE_RANK"})
_AUTHORIZED_PROFILE_SEEDS = frozenset(
    {
        ("NOMINAL", 26082701),
        ("NOMINAL", 26082702),
        *(("NOMINAL", seed) for seed in range(26082811, 26082816)),
        *(("HIGH", seed) for seed in range(26082811, 26082816)),
    }
)
_SERVER_POLICY = {
    "owner_constraint": "all_road_traffic_experiments_execute_on_servers_only",
    "local_allowed_operations": [
        "pure_reference_tests",
        "XML_parse_without_traffic_step",
        "netconvert_without_traffic_step",
    ],
    "local_simulationStep_calls": "FORBIDDEN",
    "local_SUMO_traffic_runs": "FORBIDDEN",
    "server_only_operations": [
        "SV_micro_gates",
        "DB_SV_micro_gates",
        "smoke_runs",
        "campaign_runs",
    ],
    "frozen_server_environments": [
        "frozen_server_sumo_1_25_reference",
        "frozen_server_sumo_1_18_compatibility",
    ],
}
_COUNTER_DECLARATION = {
    "algorithm_id": "T2-SHA256-COUNTER-v1",
    "digest": "SHA-256",
    "text_encoding": "strict_ASCII",
    "message_fields_in_order": [
        "T2DB05",
        "purpose",
        "seed_unsigned_decimal",
        "profile_id",
        "source_id",
        "ordinal_unsigned_decimal",
    ],
    "separator": "|",
    "trailing_separator": False,
    "seed_rendering": "base10_no_sign_no_leading_zero_except_zero",
    "ordinal_rendering": "base10_no_sign_no_leading_zero_except_zero",
    "unsigned_integer_extraction": "first_8_digest_bytes_big_endian",
    "modulo_semantics": "mathematical_nonnegative_remainder",
    "hash_rank_sort_key": ["full_digest_bytes_lexicographic", "source_ordinal"],
    "collision_tie_break": "source_ordinal_ascending",
}
_DEPARTURE_DECLARATION = {
    "purpose": "DEPART_SLOT",
    "source_ordinal_domain": "0_through_vehicles_per_source_minus_1",
    "stratum_start_slot_equation": "600+ordinal*departure_stratum_width_slots",
    "stratum_width_equation": "6000/vehicles_per_source",
    "offset_equation": "counter_u64_mod_departure_stratum_width_slots",
    "depart_step_equation": "stratum_start_slot+offset",
    "depart_time_ms_equation": "depart_step*500",
    "within_source_ties": "IMPOSSIBLE_BY_DISJOINT_STRATA",
    "cross_source_ties": "ALLOWED",
    "vehicle_id_format": "veh_{source_code}_{source_ordinal_zero_padded_4}",
    "vehicle_id_examples": ["veh_U_0000", "veh_L_0999"],
    "canonical_vehicle_sort_key": ["depart_step", "source_order", "source_ordinal"],
    "route_xml_vehicle_order": "canonical_vehicle_sort_key",
    "invalid_or_rejected_trip_count_max": 0,
    "scheduled_departure_delay_ms_max": 0,
}
_FAILURE_GOVERNANCE = {
    "any_invariant_or_call_failure": "CURRENT_RUN_AND_BATCH_HARD_FAILURE",
    "retain_failed_null_and_reverse_runs": True,
    "auto_seed_change": "FORBIDDEN",
    "auto_threshold_change": "FORBIDDEN",
    "selective_run_deletion": "FORBIDDEN",
    "post_result_contract_change": "REQUIRES_NEW_VERSION_AND_ALL_SMOKE_RERUN",
    "current_smoke_status": "NOT_RUN",
    "current_campaign_status": "NOT_RUN",
}
_DB_SV01_ASSUMPTION = (
    "frozen_route_XML_native_load_and_scoped_official_TraCI_readback_are_exact"
)
_DB_SV01_OBSERVATION_CONTRACT = {
    "formal_coverage": {
        "profile_seed_route_XML_artifacts_per_environment": 12,
        "frozen_server_environments": 2,
        "independent_zero_step_sessions_total": 24,
        "canary_sessions_count_as_formal_evidence": False,
    },
    "observation_boundary": "after_TraCI_connect_before_first_simulationStep",
    "required_runtime_options": {
        "route-steps": 0,
        "ignore-route-errors": False,
    },
    "zero_step_invariants": {
        "simulationStep_calls": 0,
        "simulation_time_api": "traci.simulation.getTime",
        "simulation_time_before_and_after_seconds": "exact_binary64_zero",
        "active_vehicle_ID_api": "traci.vehicle.getIDList",
        "active_vehicle_ID_set": "exact_empty_set",
    },
    "official_TraCI_readback": {
        "vehicle_type_ID_membership": {
            "api": "traci.vehicletype.getIDList",
            "comparison": "expected_ID_present_exactly_once",
        },
        "vehicle_type_string_fields": {
            "vClass": "traci.vehicletype.getVehicleClass",
        },
        "vehicle_type_binary64_fields": {
            "length_m_decimal": "traci.vehicletype.getLength",
            "minGap_m_decimal": "traci.vehicletype.getMinGap",
            "maxSpeed_mps_decimal": "traci.vehicletype.getMaxSpeed",
            "accel_mps2_decimal": "traci.vehicletype.getAccel",
            "decel_mps2_decimal": "traci.vehicletype.getDecel",
            "emergencyDecel_mps2_decimal": (
                "traci.vehicletype.getEmergencyDecel"
            ),
            "tau_seconds_decimal": "traci.vehicletype.getTau",
            "sigma_decimal": "traci.vehicletype.getImperfection",
            "speedFactor_decimal": "traci.vehicletype.getSpeedFactor",
            "speedDev_decimal": "traci.vehicletype.getSpeedDeviation",
        },
        "route_ID_set": {
            "api": "traci.route.getIDList",
            "comparison": "exact_expected_set_cardinality_and_no_duplicates",
        },
        "route_ordered_edge_sequences": {
            "api": "traci.route.getEdges",
            "comparison": "exact_ordered_edge_ID_sequence_for_every_route",
        },
        "loaded_vehicle_ID_set": {
            "api": "traci.vehicle.getLoadedIDList",
            "comparison": "exact_expected_set_cardinality_and_no_duplicates",
        },
    },
    "comparison_semantics": {
        "binary64_fields": (
            "finite_exact_IEEE754_binary64_bits_of_frozen_decimal_parse"
        ),
        "unordered_ID_collections": "exact_set_cardinality_and_no_duplicates",
        "ordered_edge_sequences": "exact_order_and_exact_membership",
    },
    "source_bytes_and_native_load_only": [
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
    ],
    "prohibited_surrogate_evidence": [
        "generic_parameter_shadow_fields",
        "undocumented_getters",
        "active_vehicle_getters_for_future_loaded_vehicle_attributes",
    ],
    "native_load_acceptance": {
        "complete_route_file_loaded_before_observation": True,
        "SUMO_route_errors": 0,
        "SUMO_process_exit_code": 0,
    },
    "failure_action": "ANY_SESSION_MISMATCH_FAILS_FORMAL_BATCH_AND_KEEPS_NOT_RUN",
}
_TLS_PASS_CONDITION = (
    "Both compiled program definitions exist, explicit setup and readback name the "
    "selected tls_plan_id at every controlled TLS, and all four required evidence "
    "objects exactly match between EVENT and NO_EVENT before the first simulation "
    "step."
)
_REFERENCE_KEYS = (
    "path",
    "source_bytes_sha256",
    "role",
    "campaign_generator_status",
    "campaign_generator_source_sha256",
    "required_before_smoke",
    "no_stochastic_library_calls",
)
_VEHICLE_TYPE_KEYS = (
    "record_order",
    "type_id",
    "vClass",
    "carFollowModel",
    "length_m_decimal",
    "minGap_m_decimal",
    "maxSpeed_mps_decimal",
    "accel_mps2_decimal",
    "decel_mps2_decimal",
    "emergencyDecel_mps2_decimal",
    "tau_seconds_decimal",
    "sigma_decimal",
    "speedFactor_decimal",
    "speedDev_decimal",
    "vehicle_attributes",
    "unresolved_default_attributes_forbidden",
    "exact_SUMO_parse_readback_micro_gate_required",
)
_BUNDLE_CONTRACT_KEYS = (
    "schema_version",
    "generator_algorithm_ids",
    "preimage_exact_keys",
    "complete_records_required",
    "record_hash_without_complete_record",
    "canonical_bytes",
    "digest_field",
    "retained_preimage_required",
    "golden_bundle_digests",
)


class DemandV05Error(ValueError):
    """A frozen-authority or canonical-bundle validation failure."""


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _sha256_hex(value: object, *, name: str) -> str:
    if type(value) is not str or len(value) != 64:
        raise DemandV05Error(f"{name} must be lowercase SHA-256 hexadecimal")
    if any(character not in "0123456789abcdef" for character in value):
        raise DemandV05Error(f"{name} must be lowercase SHA-256 hexadecimal")
    return value


def _canonical_json(value: object) -> bytes:
    try:
        text = json.dumps(
            value, allow_nan=False, ensure_ascii=False, separators=(",", ":"),
            sort_keys=True,
        )
    except (RecursionError, TypeError, UnicodeError, ValueError) as error:
        raise DemandV05Error("value is not finite canonical JSON data") from error
    if unicodedata.normalize("NFC", text) != text:
        raise DemandV05Error("canonical JSON must already be Unicode NFC")
    try:
        return (text + "\n").encode("utf-8")
    except UnicodeError as error:
        raise DemandV05Error("canonical JSON contains an invalid Unicode scalar") from error


def _exact_str(value: object, *, name: str) -> str:
    if type(value) is not str or not value:
        raise DemandV05Error(f"{name} must be a nonempty exact string")
    if unicodedata.normalize("NFC", value) != value:
        raise DemandV05Error(f"{name} must already be Unicode NFC")
    return value


def _identifier(value: object, *, name: str) -> str:
    result = _exact_str(value, name=name)
    if len(result) > MAX_IDENTIFIER_CHARACTERS:
        raise DemandV05Error(f"{name} exceeds the identifier resource limit")
    if (
        not result.isascii()
        or "|" in result
        or any(ord(character) < 33 or ord(character) == 127 for character in result)
    ):
        raise DemandV05Error(
            f"{name} must be separator/control-free strict ASCII"
        )
    return result


def _nonnegative_int(value: object, *, name: str) -> int:
    if type(value) is not int or value < 0:
        raise DemandV05Error(f"{name} must be an exact nonnegative integer")
    if len(str(value)) > MAX_INTEGER_DIGITS:
        raise DemandV05Error(f"{name} exceeds the integer resource limit")
    return value


def _positive_int(value: object, *, name: str) -> int:
    result = _nonnegative_int(value, name=name)
    if result == 0:
        raise DemandV05Error(f"{name} must be strictly positive")
    return result


def _list(value: object, *, name: str) -> list[Any]:
    if type(value) is not list:
        raise DemandV05Error(f"{name} must be an exact array")
    return value


def _keys(value: object, expected: tuple[str, ...], *, name: str) -> dict[str, Any]:
    if type(value) is not dict or tuple(value) != expected:
        raise DemandV05Error(f"{name} fields or field order are not exact")
    return value


def _assert_exact(value: object, expected: object, *, name: str) -> None:
    if type(value) is not type(expected):
        raise DemandV05Error(f"{name} has the wrong exact type")
    if type(expected) is dict:
        if tuple(value) != tuple(expected):
            raise DemandV05Error(f"{name} fields or field order are not exact")
        for key in expected:
            _assert_exact(value[key], expected[key], name=f"{name}.{key}")
        return
    if type(expected) is list:
        if len(value) != len(expected):
            raise DemandV05Error(f"{name} array length is not exact")
        for index, (item, expected_item) in enumerate(zip(value, expected, strict=True)):
            _assert_exact(item, expected_item, name=f"{name}[{index}]")
        return
    if value != expected:
        raise DemandV05Error(f"{name} value is not exact")


def _reject_non_json_or_float(
    value: object, *, name: str, allow_float: bool = False,
) -> None:
    if value is None or type(value) in {str, int, bool}:
        return
    if type(value) is float:
        if allow_float and math.isfinite(value):
            return
        raise DemandV05Error(f"{name} contains forbidden binary floating point")
    if type(value) is list:
        for index, item in enumerate(value):
            _reject_non_json_or_float(
                item, name=f"{name}[{index}]", allow_float=allow_float,
            )
        return
    if type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise DemandV05Error(f"{name} contains a non-string object key")
            _reject_non_json_or_float(
                item, name=f"{name}.{key}", allow_float=allow_float,
            )
        return
    raise DemandV05Error(f"{name} contains non-JSON type {type(value).__name__}")


def _validate_resource_bounds(value: object, *, name: str) -> None:
    """Bound parsed trees before recursive validation or canonicalization."""

    stack: list[tuple[object, int]] = [(value, 0)]
    seen_containers: set[int] = set()
    nodes = 0
    while stack:
        item, depth = stack.pop()
        nodes += 1
        if nodes > MAX_PARSE_NODES:
            raise DemandV05Error(f"{name} exceeds the parsed-node resource limit")
        if depth > MAX_PARSE_DEPTH:
            raise DemandV05Error(f"{name} exceeds the parse-depth resource limit")
        if type(item) is str:
            if len(item) > MAX_STRING_CHARACTERS:
                raise DemandV05Error(f"{name} exceeds the string resource limit")
            continue
        if type(item) is int:
            try:
                digits = len(str(abs(item)))
            except ValueError as error:
                raise DemandV05Error(
                    f"{name} exceeds the integer resource limit"
                ) from error
            if digits > MAX_INTEGER_DIGITS:
                raise DemandV05Error(f"{name} exceeds the integer resource limit")
            continue
        if item is None or type(item) in {bool, float}:
            continue
        if type(item) is list:
            if len(item) > MAX_COLLECTION_ITEMS:
                raise DemandV05Error(
                    f"{name} exceeds the collection-cardinality resource limit"
                )
            container_id = id(item)
            if container_id in seen_containers:
                raise DemandV05Error(f"{name} contains a YAML alias or cycle")
            seen_containers.add(container_id)
            stack.extend((child, depth + 1) for child in reversed(item))
            continue
        if type(item) is dict:
            if len(item) > MAX_COLLECTION_ITEMS:
                raise DemandV05Error(
                    f"{name} exceeds the collection-cardinality resource limit"
                )
            container_id = id(item)
            if container_id in seen_containers:
                raise DemandV05Error(f"{name} contains a YAML alias or cycle")
            seen_containers.add(container_id)
            for key, child in reversed(tuple(item.items())):
                stack.append((child, depth + 1))
                stack.append((key, depth + 1))
            continue
        raise DemandV05Error(f"{name} contains a non-JSON parsed type")


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise DemandV05Error(f"duplicate JSON object key: {key!r}")
        result[key] = value
    return result


def _reject_constant(token: str) -> None:
    raise DemandV05Error(f"nonfinite JSON token is forbidden: {token}")


def _strict_json(
    raw: object,
    *,
    name: str,
    allow_float: bool = False,
) -> dict[str, Any]:
    if type(raw) is not bytes:
        raise DemandV05Error(f"{name} must be exact bytes")
    if len(raw) > MAX_BUNDLE_BYTES:
        raise DemandV05Error(f"{name} exceeds the byte resource limit")
    if raw.startswith(b"\xef\xbb\xbf"):
        raise DemandV05Error(f"{name} must not have a UTF-8 BOM")
    if b"\r" in raw or not raw.endswith(b"\n"):
        raise DemandV05Error(f"{name} must use LF with a terminal LF")
    try:
        text = raw.decode("utf-8", errors="strict")
        value = json.loads(
            text, object_pairs_hook=_unique_json_object,
            parse_constant=_reject_constant,
        )
    except DemandV05Error:
        raise
    except (
        OverflowError,
        RecursionError,
        UnicodeDecodeError,
        ValueError,
    ) as error:
        raise DemandV05Error(f"{name} is not strict UTF-8 JSON") from error
    if unicodedata.normalize("NFC", text) != text:
        raise DemandV05Error(f"{name} is not Unicode NFC")
    if type(value) is not dict:
        raise DemandV05Error(f"{name} root must be an exact object")
    _validate_resource_bounds(value, name=name)
    _reject_non_json_or_float(value, name=name, allow_float=allow_float)
    if raw != _canonical_json(value):
        raise DemandV05Error(f"{name} is not canonical UTF-8/LF JSON")
    return value


def _strict_yaml(text: str, *, allow_float: bool = False) -> dict[str, Any]:
    try:
        import yaml
    except ImportError:
        try:
            from ruamel.yaml import YAML
        except ImportError as error:
            raise DemandV05Error("PyYAML or ruamel.yaml is required") from error
        loader = YAML(typ="safe")
        loader.allow_duplicate_keys = False
        try:
            value = loader.load(text)
        except Exception as error:
            raise DemandV05Error("authority YAML is invalid or has duplicate keys") from error
    else:
        class UniqueKeyLoader(yaml.SafeLoader):
            pass

        def construct_mapping(loader: Any, node: Any, deep: bool = False) -> dict[Any, Any]:
            result: dict[Any, Any] = {}
            for key_node, value_node in node.value:
                key = loader.construct_object(key_node, deep=deep)
                if key in result:
                    raise DemandV05Error(f"duplicate YAML key: {key!r}")
                result[key] = loader.construct_object(value_node, deep=deep)
            return result

        UniqueKeyLoader.add_constructor(
            yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, construct_mapping,
        )
        try:
            value = yaml.load(text, Loader=UniqueKeyLoader)
        except DemandV05Error:
            raise
        except Exception as error:
            raise DemandV05Error("authority YAML is invalid") from error
    if type(value) is not dict:
        raise DemandV05Error("authority YAML root must be an exact object")
    _validate_resource_bounds(value, name="authority")
    _reject_non_json_or_float(value, name="authority", allow_float=allow_float)
    return value


def _authority_artifact_text(
    raw: object,
    *,
    expected_sha256: str,
    name: str,
) -> str:
    expected_sha256 = _sha256_hex(expected_sha256, name=f"expected {name} SHA-256")
    if type(raw) is not bytes:
        raise DemandV05Error(f"{name} must be exact bytes")
    if len(raw) > MAX_AUTHORITY_BYTES:
        raise DemandV05Error(f"{name} exceeds the byte resource limit")
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw or not raw.endswith(b"\n"):
        raise DemandV05Error(f"{name} must be strict UTF-8, no BOM, LF terminated")
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as error:
        raise DemandV05Error(f"{name} is not strict UTF-8") from error
    if unicodedata.normalize("NFC", text) != text:
        raise DemandV05Error(f"{name} is not Unicode NFC")
    if _sha256(raw) != expected_sha256:
        raise DemandV05Error(f"{name} does not match caller-bound artifact SHA-256")
    return text


def _parse_authority_bytes(
    raw: bytes,
    *,
    expected_sha256: str,
    name: str,
    allow_float: bool = False,
) -> dict[str, Any]:
    text = _authority_artifact_text(
        raw,
        expected_sha256=expected_sha256,
        name=name,
    )
    return _strict_yaml(text, allow_float=allow_float)


def _decode_ordered_projection(
    value: object,
    *,
    name: str,
    depth: int = 0,
) -> object:
    if depth > MAX_PARSE_DEPTH:
        raise DemandV05Error(f"{name} exceeds the nesting resource limit")
    if type(value) is dict:
        wrapper = _keys(value, ("ordered_pairs",), name=f"{name} mapping wrapper")
        pairs = wrapper["ordered_pairs"]
        if type(pairs) is not list or len(pairs) > MAX_COLLECTION_ITEMS:
            raise DemandV05Error(f"{name} mapping pairs differ")
        result: dict[str, object] = {}
        for index, pair in enumerate(pairs):
            if type(pair) is not list or len(pair) != 2 or type(pair[0]) is not str:
                raise DemandV05Error(f"{name} mapping pair {index} differs")
            key = pair[0]
            if key in result:
                raise DemandV05Error(f"{name} contains duplicate key {key!r}")
            result[key] = _decode_ordered_projection(
                pair[1],
                name=f"{name}.{key}",
                depth=depth + 1,
            )
        return result
    if type(value) is list:
        if len(value) > MAX_COLLECTION_ITEMS:
            raise DemandV05Error(f"{name} exceeds the collection resource limit")
        return [
            _decode_ordered_projection(
                child,
                name=f"{name}[{index}]",
                depth=depth + 1,
            )
            for index, child in enumerate(value)
        ]
    if value is None or type(value) in {bool, int, float, str}:
        return value
    raise DemandV05Error(f"{name} contains a forbidden projection type")


def _frozen_authority_projections(
    contract_raw: bytes,
    structural_raw: bytes,
) -> tuple[dict[str, Any], dict[str, Any]]:
    _authority_artifact_text(
        contract_raw,
        expected_sha256=FROZEN_CONTRACT_ARTIFACT_SHA256,
        name="frozen v0.5 demand/behaviour contract",
    )
    _authority_artifact_text(
        structural_raw,
        expected_sha256=FROZEN_STRUCTURAL_CONTRACT_ARTIFACT_SHA256,
        name="frozen v0.4 structural contract",
    )
    try:
        projection_raw = DEFAULT_AUTHORITY_PROJECTION_PATH.read_bytes()
    except OSError as error:
        raise DemandV05Error("cannot read frozen authority projection") from error
    if _sha256(projection_raw) != FROZEN_AUTHORITY_PROJECTION_ARTIFACT_SHA256:
        raise DemandV05Error("frozen authority projection artifact SHA-256 differs")
    projection = _strict_json(
        projection_raw,
        name="frozen authority projection",
        allow_float=True,
    )
    _keys(
        projection,
        (
            "demand_contract_artifact",
            "demand_contract_projection",
            "projection_algorithm_id",
            "projection_payload_sha256",
            "schema_version",
            "structural_contract_artifact",
            "structural_contract_projection",
        ),
        name="frozen authority projection",
    )
    if (
        projection["schema_version"] != AUTHORITY_PROJECTION_SCHEMA_VERSION
        or projection["projection_algorithm_id"] != AUTHORITY_PROJECTION_ALGORITHM_ID
    ):
        raise DemandV05Error("frozen authority projection identity differs")
    supplied_payload_sha256 = _sha256_hex(
        projection["projection_payload_sha256"],
        name="authority projection payload SHA-256",
    )
    payload = dict(projection)
    payload.pop("projection_payload_sha256")
    if (
        supplied_payload_sha256 != FROZEN_AUTHORITY_PROJECTION_PAYLOAD_SHA256
        or _sha256(_canonical_json(payload)) != supplied_payload_sha256
    ):
        raise DemandV05Error("frozen authority projection payload SHA-256 differs")

    def verify_artifact(
        value: object,
        raw: bytes,
        expected_sha256: str,
        *,
        name: str,
    ) -> None:
        record = _keys(value, ("byte_count", "sha256"), name=name)
        if (
            _positive_int(record["byte_count"], name=f"{name}.byte_count") != len(raw)
            or _sha256_hex(record["sha256"], name=f"{name}.sha256")
            != expected_sha256
            or _sha256(raw) != expected_sha256
        ):
            raise DemandV05Error(f"{name} source binding differs")

    verify_artifact(
        projection["demand_contract_artifact"],
        contract_raw,
        FROZEN_CONTRACT_ARTIFACT_SHA256,
        name="demand contract projection binding",
    )
    verify_artifact(
        projection["structural_contract_artifact"],
        structural_raw,
        FROZEN_STRUCTURAL_CONTRACT_ARTIFACT_SHA256,
        name="structural contract projection binding",
    )
    data = _decode_ordered_projection(
        projection["demand_contract_projection"],
        name="demand contract projection",
    )
    structural = _decode_ordered_projection(
        projection["structural_contract_projection"],
        name="structural contract projection",
    )
    if type(data) is not dict or type(structural) is not dict:
        raise DemandV05Error("frozen authority projections must be exact objects")
    _validate_resource_bounds(data, name="demand contract projection")
    _validate_resource_bounds(structural, name="structural contract projection")
    _reject_non_json_or_float(data, name="demand contract projection")
    _reject_non_json_or_float(
        structural,
        name="structural contract projection",
        allow_float=True,
    )
    return data, structural


def _read_authority(
    path: Path | str,
    *,
    expected_sha256: str,
    name: str,
    allow_float: bool = False,
) -> tuple[dict[str, Any], bytes]:
    try:
        raw = Path(path).read_bytes()
    except OSError as error:
        raise DemandV05Error(f"cannot read {name}") from error
    data = _parse_authority_bytes(
        raw,
        expected_sha256=expected_sha256,
        name=name,
        allow_float=allow_float,
    )
    return data, raw


def _records(
    value: object,
    *,
    key: str,
    fields: tuple[str, ...],
    name: str,
) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(_list(value, name=name)):
        row = _keys(item, fields, name=f"{name}[{index}]")
        record_id = _identifier(row[key], name=f"{name}[{index}].{key}")
        if record_id in result:
            raise DemandV05Error(f"duplicate {key} in {name}")
        result[record_id] = row
    return result


def _lane_edge(lane_id: object, *, name: str) -> str:
    lane = _identifier(lane_id, name=name)
    try:
        edge_id, lane_index = lane.rsplit("_", 1)
    except ValueError as error:
        raise DemandV05Error(f"{name} has no lane index") from error
    if not edge_id or not lane_index.isdecimal() or not lane_index.isascii():
        raise DemandV05Error(f"{name} has a noncanonical lane index")
    return edge_id


def _simple_paths(
    edges: list[dict[str, Any]], origin: str, destination: str,
) -> set[tuple[str, ...]]:
    adjacency: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for edge in edges:
        adjacency[edge["from_node"]].append(edge)
    found: set[tuple[str, ...]] = set()

    def visit(node: str, seen: frozenset[str], path: tuple[str, ...]) -> None:
        if node == destination:
            found.add(path)
            return
        for edge in sorted(adjacency[node], key=lambda row: row["edge_id"]):
            next_node = edge["to_node"]
            if next_node not in seen:
                visit(next_node, seen | {next_node}, path + (edge["edge_id"],))

    visit(origin, frozenset({origin}), ())
    return found


def _validate_routes(data: dict[str, Any]) -> None:
    edge_section = _keys(
        data["road_edge_records"],
        ("speed_mps_decimal", "records"),
        name="road_edge_records",
    )
    edges = _records(
        edge_section["records"], key="edge_id", fields=_EDGE_FIELDS,
        name="road_edge_records.records",
    )
    for edge in edges.values():
        _identifier(edge["from_node"], name="edge from_node")
        _identifier(edge["to_node"], name="edge to_node")
        _positive_int(edge["length_m"], name="edge length_m")
    movements = _records(
        data["movement_lane_bindings"]["records"], key="movement_id",
        fields=_MOVEMENT_FIELDS, name="movement_lane_bindings.records",
    )
    sources = _records(
        data["source_records"]["records"], key="source_id",
        fields=_SOURCE_FIELDS, name="source_records.records",
    )
    routes = _records(
        data["route_universe"]["records"], key="route_id", fields=_ROUTE_FIELDS,
        name="route_universe.records",
    )
    by_od: dict[tuple[str, str], set[tuple[str, ...]]] = defaultdict(set)
    event_edge = data["route_universe"]["event_edge_id"]
    for route_id, route in routes.items():
        source = sources.get(route["source_id"])
        if source is None:
            raise DemandV05Error(f"{route_id} has unknown source")
        edge_ids = tuple(route["edge_ids"])
        node_ids = tuple(route["node_ids"])
        if not edge_ids or len(edge_ids) != len(set(edge_ids)):
            raise DemandV05Error(f"{route_id} is not an edge-simple path")
        if len(node_ids) != len(edge_ids) + 1 or len(node_ids) != len(set(node_ids)):
            raise DemandV05Error(f"{route_id} is not a node-simple path")
        expected_nodes = [edges[edge_ids[0]]["from_node"]]
        for index, edge_id in enumerate(edge_ids):
            if edge_id not in edges:
                raise DemandV05Error(f"{route_id} has unknown edge")
            edge = edges[edge_id]
            if index and edges[edge_ids[index - 1]]["to_node"] != edge["from_node"]:
                raise DemandV05Error(f"{route_id} is disconnected")
            expected_nodes.append(edge["to_node"])
        if tuple(expected_nodes) != node_ids:
            raise DemandV05Error(f"{route_id} node sequence disagrees with its edges")
        if node_ids[0] != source["origin_node_id"]:
            raise DemandV05Error(f"{route_id} does not start at its source")
        if node_ids[-1] != route["destination_node_id"]:
            raise DemandV05Error(f"{route_id} does not reach its destination")
        if edge_ids[0] != source["source_edge_id"] or edge_ids[-1] != route["sink_edge_id"]:
            raise DemandV05Error(f"{route_id} source/sink edges are inconsistent")
        route_movements = route["movement_records"]
        if len(route_movements) != len(edge_ids) - 1:
            raise DemandV05Error(f"{route_id} movement count is inconsistent")
        for index, movement in enumerate(route_movements):
            movement_id = movement.get("movement_id")
            if movement_id not in movements or movement != movements[movement_id]:
                raise DemandV05Error(f"{route_id} movement is not authoritative")
            if _lane_edge(movement["from_lane"], name="from_lane") != edge_ids[index]:
                raise DemandV05Error(f"{route_id} movement from-lane is inconsistent")
            if _lane_edge(movement["to_lane"], name="to_lane") != edge_ids[index + 1]:
                raise DemandV05Error(f"{route_id} movement to-lane is inconsistent")
        requirements: list[str] = []
        if event_edge in edge_ids:
            event_index = edge_ids.index(event_edge)
            requirements = [
                route_movements[event_index - 1]["to_lane"],
                route_movements[event_index]["from_lane"],
            ]
        if route["ordered_event_lane_requirements"] != requirements:
            raise DemandV05Error(f"{route_id} event lane requirements are not derived")
        transition = {
            "required": bool(requirements and requirements[0] != requirements[1]),
            "from_lane": requirements[0] if requirements else None,
            "to_lane": requirements[1] if requirements else None,
        }
        if route["event_edge_internal_lane_change"] != transition:
            raise DemandV05Error(f"{route_id} event lane change is inconsistent")
        by_od[(source["origin_node_id"], route["destination_node_id"])].add(edge_ids)
    expected_ods = {
        (source["origin_node_id"], source[key])
        for source in sources.values()
        for key in (
            "same_corridor_destination_node_id",
            "cross_corridor_destination_node_id",
        )
    }
    if set(by_od) != expected_ods or len(routes) != 8:
        raise DemandV05Error("route universe does not contain exactly eight routes/four ODs")
    for od in expected_ods:
        if by_od[od] != _simple_paths(list(edges.values()), *od):
            raise DemandV05Error("route universe is not all and only loop-free OD paths")


def _validate_cross_topology(data: dict[str, Any], structural: dict[str, Any]) -> None:
    network = _keys(
        structural["original_network"],
        (
            "topology_id",
            "provenance",
            "coordinate_unit",
            "nodes",
            "edge_defaults",
            "edges",
            "topology_properties",
        ),
        name="v0.4 original_network",
    )
    nodes = _records(
        network["nodes"],
        key="node_id",
        fields=("node_id", "x", "y", "type"),
        name="v0.4 original_network.nodes",
    )
    for node_id, node in nodes.items():
        if type(node["x"]) is not int or type(node["y"]) is not int:
            raise DemandV05Error(f"v0.4 node {node_id} coordinates must be exact integers")
        _identifier(node["type"], name=f"v0.4 node {node_id} type")
    structural_edges = _records(
        network["edges"],
        key="edge_id",
        fields=("edge_id", "from", "to", "length_metres", "lanes"),
        name="v0.4 original_network.edges",
    )
    v05_edges = _records(
        data["road_edge_records"]["records"],
        key="edge_id",
        fields=_EDGE_FIELDS,
        name="v0.5 road_edge_records.records",
    )
    if set(structural_edges) != set(v05_edges):
        raise DemandV05Error("v0.5 and v0.4 road-edge ID sets differ")
    # v0.5 has no standalone lane-count field. Do not invent one: bind lane
    # counts by requiring its movement-lane universe to equal all v0.4 lanes.
    expected_lanes: set[str] = set()
    for edge_id, structural_edge in structural_edges.items():
        lanes = _positive_int(structural_edge["lanes"], name=f"{edge_id} lane count")
        v05_edge = v05_edges[edge_id]
        if (
            structural_edge["from"] != v05_edge["from_node"]
            or structural_edge["to"] != v05_edge["to_node"]
            or structural_edge["length_metres"] != v05_edge["length_m"]
        ):
            raise DemandV05Error(f"v0.5 edge {edge_id} differs from v0.4 topology")
        expected_lanes.update(f"{edge_id}_{index}" for index in range(lanes))
    defaults = _keys(
        network["edge_defaults"],
        ("speed_metres_per_second", "vehicle_classes"),
        name="v0.4 original_network.edge_defaults",
    )
    structural_speed = defaults["speed_metres_per_second"]
    if type(structural_speed) is not float or not math.isfinite(structural_speed):
        raise DemandV05Error("v0.4 default road speed must be one finite float")
    if str(structural_speed) != data["road_edge_records"]["speed_mps_decimal"]:
        raise DemandV05Error("v0.5 road speed decimal differs from v0.4 default speed")
    if defaults["vehicle_classes"] != ["passenger"]:
        raise DemandV05Error("v0.4 road class authority is not exact passenger-only")
    movement_lanes = {
        movement[field]
        for movement in data["movement_lane_bindings"]["records"]
        for field in ("from_lane", "to_lane")
    }
    if movement_lanes != expected_lanes:
        raise DemandV05Error(
            "v0.5 movement lanes do not cover all and only v0.4 lane-count IDs"
        )
    properties = _keys(
        network["topology_properties"],
        (
            "parallel_corridors",
            "diversion_connectors",
            "explicit_external_source_edges",
            "explicit_external_sink_edges",
            "loop_free_vehicle_routes_required",
            "repeated_node_or_edge_in_one_route",
        ),
        name="v0.4 topology_properties",
    )
    sources = data["source_records"]["records"]
    if [row["source_edge_id"] for row in sources] != properties[
        "explicit_external_source_edges"
    ]:
        raise DemandV05Error("v0.5 source edges differ from v0.4 explicit sources")
    sink_edges = properties["explicit_external_sink_edges"]
    destinations = {
        row[key]
        for row in sources
        for key in (
            "same_corridor_destination_node_id",
            "cross_corridor_destination_node_id",
        )
    }
    if destinations != {structural_edges[edge_id]["to"] for edge_id in sink_edges}:
        raise DemandV05Error("v0.5 destinations differ from v0.4 explicit sinks")
    for source in sources:
        edge = structural_edges[source["source_edge_id"]]
        if edge["from"] != source["origin_node_id"]:
            raise DemandV05Error("v0.5 source origin differs from v0.4 source edge")


def _validate_od_and_behaviour_schemas(data: dict[str, Any]) -> None:
    od = _keys(
        data["od_and_initial_route_assignment"],
        (
            "od_rank_purpose",
            "route_rank_purpose",
            "od_rank_scope",
            "same_corridor_rule",
            "cross_corridor_rule",
            "exact_od_share",
            "route_rank_scope",
            "route_variant_equation",
            "variant_zero_gets_extra_when_group_count_is_odd",
            "mapping",
        ),
        name="od_and_initial_route_assignment",
    )
    expected_od_declaration = {
        "od_rank_purpose": "OD_RANK",
        "route_rank_purpose": "ROUTE_RANK",
        "od_rank_scope": "within_each_profile_seed_and_source",
        "same_corridor_rule": "OD_rank_less_than_vehicles_per_source_divided_by_2",
        "cross_corridor_rule": "all_other_OD_ranks",
        "exact_od_share": {
            "same_corridor_numerator": 1,
            "same_corridor_denominator": 2,
            "cross_corridor_numerator": 1,
            "cross_corridor_denominator": 2,
        },
        "route_rank_scope": "within_each_source_and_destination_group",
        "route_variant_equation": "route_rank_mod_2",
        "variant_zero_gets_extra_when_group_count_is_odd": True,
    }
    for field, expected in expected_od_declaration.items():
        if od[field] != expected or type(od[field]) is not type(expected):
            raise DemandV05Error(f"OD declaration {field} differs from implementation")
    sources = {row["source_id"]: row for row in data["source_records"]["records"]}
    routes = {row["route_id"]: row for row in data["route_universe"]["records"]}
    mappings: dict[tuple[str, str], dict[str, Any]] = {}
    used_routes: set[str] = set()
    for index, value in enumerate(_list(od["mapping"], name="OD mapping")):
        row = _keys(
            value,
            ("source_id", "destination_node_id", "variant_0", "variant_1"),
            name=f"OD mapping[{index}]",
        )
        key = (row["source_id"], row["destination_node_id"])
        if key in mappings:
            raise DemandV05Error("duplicate OD mapping row is forbidden")
        source = sources.get(row["source_id"])
        if source is None:
            raise DemandV05Error("OD mapping references an unknown source")
        allowed_destinations = {
            source["same_corridor_destination_node_id"],
            source["cross_corridor_destination_node_id"],
        }
        if row["destination_node_id"] not in allowed_destinations:
            raise DemandV05Error("OD mapping references an unknown destination")
        variants = (row["variant_0"], row["variant_1"])
        if variants[0] == variants[1]:
            raise DemandV05Error("OD route variants must be distinct")
        for route_id in variants:
            route = routes.get(route_id)
            if route is None:
                raise DemandV05Error("OD mapping references an unknown route")
            if route["source_id"] != key[0] or route["destination_node_id"] != key[1]:
                raise DemandV05Error("OD mapping route does not preserve source/destination")
            if route_id in used_routes:
                raise DemandV05Error("one route is reused across multiple OD mappings")
            used_routes.add(route_id)
        mappings[key] = row
    expected_keys = {
        (source_id, destination)
        for source_id, source in sources.items()
        for destination in (
            source["same_corridor_destination_node_id"],
            source["cross_corridor_destination_node_id"],
        )
    }
    if set(mappings) != expected_keys or used_routes != set(routes):
        raise DemandV05Error("OD mapping is not a complete bijection over eight routes")

    behaviours = _keys(
        data["behaviours"], ("common", "B0", "B1", "B2"), name="behaviours"
    )
    _keys(
        behaviours["common"],
        (
            "selected_behaviour_ids",
            "destination_mutation",
            "maximum_route_decisions_per_vehicle",
            "concrete_future_vehicle_TraCI_mutation",
            "active_route_mutator",
            "active_route_readback",
            "route_first_edge_precondition",
            "route_call_scope",
            "route_id_inference_after_setRoute",
            "per_vehicle_trace_required",
            "all_intents_and_receipts_flushed",
            "hidden_future_clearance_or_future_SPaT",
            "per_step_execution_order",
            "time_1500000_sample_semantics",
            "time_1560000_departure_semantics",
        ),
        name="behaviours.common",
    )
    _keys(
        behaviours["B0"],
        (
            "name",
            "event_information_reads",
            "postlaunch_route_mutator_calls",
            "edge_observation_calls",
            "decision_trace_reason",
        ),
        name="behaviours.B0",
    )
    b1 = _keys(
        behaviours["B1"],
        (
            "name",
            "issue_time_ms",
            "information_cutoff_ms",
            "issue_minus_cutoff_ms",
            "adapter_signal_by_arm",
            "signal_source",
            "signal_receipt_must_precede_decision_snapshot",
            "active_eligibility_all",
            "future_vehicle_rule",
            "already_downstream_or_terminal_rule",
            "active_issue_call_order",
            "deferred_departure_call_order",
            "tie_rule",
            "no_incident_rule",
            "severity_specific_route_map",
            "unmapped_initial_route_rule",
        ),
        name="behaviours.B1",
    )
    severity_map = _keys(
        b1["severity_specific_route_map"],
        ("PARTIAL_ONE_OF_TWO_LANES", "FULL_TWO_OF_TWO_LANES"),
        name="B1 severity_specific_route_map",
    )
    for severity, value in severity_map.items():
        row = _keys(value, ("impaired_lane_ids", "entries"), name=f"B1 {severity}")
        seen: set[str] = set()
        for index, entry in enumerate(row["entries"]):
            entry = _keys(
                entry,
                ("initial_route_id", "target_route_id"),
                name=f"B1 {severity} entry[{index}]",
            )
            initial = entry["initial_route_id"]
            target = entry["target_route_id"]
            if initial in seen or initial not in routes or target not in routes:
                raise DemandV05Error("B1 route map is duplicate or unresolved")
            seen.add(initial)
            if (
                routes[initial]["source_id"] != routes[target]["source_id"]
                or routes[initial]["destination_node_id"]
                != routes[target]["destination_node_id"]
            ):
                raise DemandV05Error("B1 route map mutates source or destination")
    b2 = _keys(
        behaviours["B2"],
        (
            "name",
            "update_times_ms",
            "update_period_ms",
            "adaptation_step_count",
            "observation_lag_ms",
            "observation_window_width_ms",
            "observation_window_equation",
            "sample_period_ms",
            "samples_per_edge_per_window",
            "sample_times_ms",
            "edge_sample_call_order",
            "last_step_interval_equation",
            "event_boundary_order",
            "sample_methods",
            "raw_validation",
            "integer_conversion",
            "window_aggregation",
            "ewma",
            "delayed_availability",
            "dijkstra",
            "decision_schedule",
        ),
        name="behaviours.B2",
    )
    nested_schemas = {
        "sample_times_ms": ("first", "last", "rule"),
        "sample_methods": ("count", "mean_speed"),
        "raw_validation": ("count", "mean_speed", "missing_invalid_or_nonfinite"),
        "integer_conversion": (
            "speed_unit",
            "speed_equation",
            "speed_floor_micrometres_per_second",
            "length_unit",
            "travel_time_unit",
            "occupied_sample_time_equation",
            "empty_sample_rule",
            "free_flow_time_equation",
        ),
        "window_aggregation": (
            "if_total_vehicle_count_positive",
            "if_all_sample_counts_zero",
            "observation_timestamp_max_rule",
        ),
        "ewma": (
            "initial_edge_weight",
            "observation_weight_numerator",
            "observation_weight_denominator",
            "update_equation",
            "updates_are_sequential_and_exactly_five",
        ),
        "delayed_availability": (
            "receipt_source",
            "receipt_selection",
            "impaired_lane_source",
            "movement_lane_source",
            "derivation_rule",
            "partial_unavailable_movements",
            "full_unavailable_movements",
            "no_event_unavailable_movements",
            "unavailable_rule",
            "router_blocking_scope",
            "grandfathered_vehicle_exit_scope",
            "cross_layer_executable_test",
            "missing_or_ambiguous_receipt",
            "invalid_travel_time_does_not_mean_unavailable",
        ),
        "dijkstra": (
            "graph",
            "states",
            "arcs",
            "start_state",
            "target_state",
            "path_cost",
            "positive_weights_required",
            "settled_state_revisit",
            "primary_sort",
            "tie_break",
            "result_must_equal_one_frozen_route",
            "loop_free_result_required",
        ),
        "decision_schedule": (
            "first_decision_time_ms",
            "active_predicate",
            "active_epoch_rule",
            "deferred_rule",
            "route_table_before_first_epoch",
            "maximum_decisions_per_vehicle",
            "per_epoch_call_order",
            "no_route_or_OD_mutation_on_failure",
        ),
    }
    for field, schema in nested_schemas.items():
        _keys(b2[field], schema, name=f"behaviours.B2.{field}")
    cross_layer = _keys(
        b2["delayed_availability"]["cross_layer_executable_test"],
        (
            "priority",
            "status",
            "test_id",
            "required_assertion",
            "static_contract_test_is_execution_evidence",
        ),
        name="B2 DB-SV13 cross-layer gate",
    )
    if cross_layer["status"] != "NOT_RUN" or cross_layer["test_id"] != "DB-SV13":
        raise DemandV05Error("B2 DB-SV13 cross-layer gate must remain NOT_RUN")


def _validate_execution_gates(data: dict[str, Any]) -> None:
    paired = _keys(
        data["paired_arm_identity"],
        (
            "pair_members",
            "identity_preimage_exact_keys",
            "initial_state_record_exact_keys",
            "tls_active_program_hard_gate",
            "arm_id_in_identity_preimage",
            "adapter_plan_in_identity_preimage",
            "required_byte_identical_fields",
            "only_exogenous_pair_difference",
            "dynamic_route_decisions_may_differ_only_through_observed_adapter_state",
            "mismatch_action",
        ),
        name="paired_arm_identity",
    )
    _assert_exact(paired["pair_members"], ["EVENT", "NO_EVENT"], name="pair members")
    _assert_exact(
        paired["identity_preimage_exact_keys"],
        [
            "demand_route_bundle_preimage",
            "selected_behaviour_id",
            "demand_profile_id",
            "seed",
            "tls_plan_id",
            "severity_id",
            "latent_event_schedule",
            "initial_state_record",
        ],
        name="pair identity preimage keys",
    )
    _assert_exact(
        paired["initial_state_record_exact_keys"],
        [
            "simulation_time_ms",
            "registered_vehicle_ids",
            "lane_baseline_state_sha256",
            "tls_initial_state_sha256",
        ],
        name="pair initial-state keys",
    )
    _assert_exact(
        paired["required_byte_identical_fields"],
        [
            "vehicle_ids",
            "planned_departures",
            "origin_destination_assignments",
            "vehicle_type",
            "latent_initial_routes",
            "seed",
            "tls_plan",
            "initial_state",
            "latent_event_schedule",
        ],
        name="pair byte-identical fields",
    )
    if (
        paired["arm_id_in_identity_preimage"] is not False
        or paired["adapter_plan_in_identity_preimage"] is not False
        or paired["only_exogenous_pair_difference"] != "event_adapter_arm"
        or paired[
            "dynamic_route_decisions_may_differ_only_through_observed_adapter_state"
        ] is not True
        or paired["mismatch_action"]
        != "PAIR_HARD_FAILURE_BEFORE_FIRST_SIMULATION_STEP"
    ):
        raise DemandV05Error("paired-arm identity governance is not exact")
    tls = _keys(
        paired["tls_active_program_hard_gate"],
        (
            "gate_id",
            "priority",
            "status",
            "execution_location",
            "environments",
            "required_before_first_simulation_step",
            "compiled_tls_plan_file",
            "active_program_initialization",
            "paired_exact_match_required",
            "pass_condition",
            "failure_action",
        ),
        name="T2 TLS gate",
    )
    environments = [
        "frozen_server_sumo_1_25_reference",
        "frozen_server_sumo_1_18_compatibility",
    ]
    if (
        tls["gate_id"] != "T2-TLS-SV01"
        or tls["status"] != "NOT_RUN"
        or tls["execution_location"] != "SERVER_ONLY"
        or tls["environments"] != environments
        or tls["required_before_first_simulation_step"] is not True
        or tls["priority"] != "P1_EXECUTION"
        or tls["pass_condition"] != _TLS_PASS_CONDITION
        or tls["failure_action"]
        != "PAIR_HARD_FAILURE_BEFORE_FIRST_SIMULATION_STEP"
    ):
        raise DemandV05Error("T2 TLS gate must remain server-only NOT_RUN")
    _assert_exact(
        tls["paired_exact_match_required"],
        [
            "complete_tls_plan_bytes",
            "active_program_setup_receipts",
            "active_program_readback_receipts",
            "initial_tls_state",
        ],
        name="T2 TLS paired evidence",
    )
    compiled = _keys(
        tls["compiled_tls_plan_file"],
        (
            "required_program_ids",
            "contains_both_required_programs",
            "complete_plan_bytes_retained",
            "complete_plan_bytes_pair_byte_identical",
        ),
        name="T2 TLS compiled plan gate",
    )
    _assert_exact(
        compiled,
        {
            "required_program_ids": ["OFFSET_0", "OFFSET_STAGGERED"],
            "contains_both_required_programs": True,
            "complete_plan_bytes_retained": True,
            "complete_plan_bytes_pair_byte_identical": True,
        },
        name="T2 TLS compiled plan gate",
    )
    active = _keys(
        tls["active_program_initialization"],
        (
            "default_active_program_assumption",
            "explicit_program_setup_for_each_controlled_tls",
            "setup_receipt_required",
            "active_program_readback_receipt_required",
        ),
        name="T2 TLS active program gate",
    )
    _assert_exact(
        active,
        {
            "default_active_program_assumption": "FORBIDDEN",
            "explicit_program_setup_for_each_controlled_tls": True,
            "setup_receipt_required": True,
            "active_program_readback_receipt_required": True,
        },
        name="T2 TLS active program gate",
    )

    micro = _keys(
        data["sumo_api_micro_gates"],
        (
            "status",
            "execution_location",
            "all_required_before_smoke",
            "gates",
            "forbidden_assumption",
            "failure_action",
        ),
        name="sumo_api_micro_gates",
    )
    if (
        micro["status"] != "NOT_RUN"
        or micro["execution_location"] != "SERVER_ONLY"
        or micro["all_required_before_smoke"] is not True
        or micro["forbidden_assumption"]
        != "pending_vehicle_setRoute_or_setRouteID_support"
        or micro["failure_action"] != "KEEP_NOT_RUN_AND_OPEN_VERSIONED_CORRECTION"
    ):
        raise DemandV05Error("DB-SV suite must remain server-only NOT_RUN")
    gates = _list(micro["gates"], name="DB-SV gates")
    expected_ids = [f"DB-SV{index:02d}" for index in range(1, 14)]
    if len(gates) != 13:
        raise DemandV05Error("exactly DB-SV01 through DB-SV13 are required")
    for index, value in enumerate(gates):
        expected_id = expected_ids[index]
        expected_fields = (
            ("gate_id", "priority", "status", "assumption", "environments")
            if expected_id == "DB-SV13"
            else (
                "gate_id",
                "assumption",
                "observation_contract",
                "environments",
            )
            if expected_id == "DB-SV01"
            else ("gate_id", "assumption", "environments")
        )
        gate = _keys(value, expected_fields, name=expected_id)
        if gate["gate_id"] != expected_id or gate["environments"] != environments:
            raise DemandV05Error("DB-SV IDs/order/server environments are not exact")
        if expected_id == "DB-SV01" and gate["assumption"] != _DB_SV01_ASSUMPTION:
            raise DemandV05Error("DB-SV01 assumption is not exact")
        if expected_id == "DB-SV01":
            _assert_exact(
                gate["observation_contract"],
                _DB_SV01_OBSERVATION_CONTRACT,
                name="DB-SV01.observation_contract",
            )
        if expected_id == "DB-SV13" and gate["status"] != "NOT_RUN":
            raise DemandV05Error("DB-SV13 must remain NOT_RUN")


def _validate_contract(
    data: dict[str, Any],
    structural: dict[str, Any],
    *,
    require_frozen_hashes: bool = True,
) -> None:
    try:
        _validate_contract_impl(
            data,
            structural,
            require_frozen_hashes=require_frozen_hashes,
        )
    except DemandV05Error:
        raise
    except (IndexError, KeyError, StopIteration, TypeError, ValueError) as error:
        raise DemandV05Error("v0.5 authority schema or type validation failed") from error


def _validate_contract_impl(
    data: dict[str, Any],
    structural: dict[str, Any],
    *,
    require_frozen_hashes: bool,
) -> None:
    _keys(data, _CONTRACT_KEYS, name="v0.5 contract")
    authority = _keys(
        data["authority"],
        (
            "structural_contract",
            "scope",
            "event_adapter_contract_unchanged",
            "scientific_role",
            "execution_status",
            "execution_location_policy",
            "prohibited_claims",
        ),
        name="authority",
    )
    _assert_exact(
        authority["execution_location_policy"],
        _SERVER_POLICY,
        name="server-only execution policy",
    )
    reference = _keys(
        data["reference_implementation"],
        _REFERENCE_KEYS,
        name="reference_implementation",
    )
    if (
        reference["campaign_generator_status"] != "NOT_IMPLEMENTED"
        or reference["campaign_generator_source_sha256"] is not None
        or reference["no_stochastic_library_calls"] is not True
    ):
        raise DemandV05Error("reference generator must remain NOT_IMPLEMENTED/null")
    _keys(
        data["domain_scope"],
        ("network_meaning", "included", "excluded"),
        name="domain_scope",
    )
    if data["schema_version"] != CONTRACT_SCHEMA_VERSION:
        raise DemandV05Error("v0.5 schema version is not exact")
    if data["status"] != "DRAFT_NOT_RUN":
        raise DemandV05Error("v0.5 status must remain DRAFT_NOT_RUN")
    if data["gate_decision"] != "HOLD_BEFORE_ANY_SUMO_TRAFFIC_RUN":
        raise DemandV05Error("v0.5 traffic-run gate must remain HOLD")
    if data["authority"]["execution_status"] != "NOT_RUN":
        raise DemandV05Error("v0.5 execution status must remain NOT_RUN")
    if data["domain_scope"]["network_meaning"] != "road_transportation_network_only":
        raise DemandV05Error("authority is not scoped to road transportation networks")
    payload = deepcopy(data)
    embedded = _sha256_hex(
        payload.pop("contract_payload_sha256", None), name="contract_payload_sha256",
    )
    if _sha256(_canonical_json(payload)) != embedded:
        raise DemandV05Error("self-excluding v0.5 payload SHA-256 verification failed")
    if require_frozen_hashes and embedded != FROZEN_CONTRACT_PAYLOAD_SHA256:
        raise DemandV05Error("v0.5 payload SHA-256 is not the module-frozen authority")
    _assert_exact(
        data["canonicalization"],
        {
            "text_encoding": "UTF-8",
            "line_endings": "LF",
            "unicode_normalization": "NFC",
            "json_object_keys": "lexicographically_sorted",
            "json_array_order": "contract_defined_and_preserved",
            "json_separators": [",", ":"],
            "json_ensure_ascii": False,
            "json_terminal_lf": True,
            "numeric_policy": {
                "identifiers_and_times": "integers_or_decimal_strings_only",
                "nonfinite_values": "FORBIDDEN",
                "binary_floating_point_in_bundle_preimage": "FORBIDDEN",
            },
            "digest_algorithm": "SHA-256",
            "contract_payload_digest": {
                "preimage": (
                    "canonical_JSON_of_full_contract_except_contract_payload_sha256"
                ),
                "terminal_lf": True,
            },
        },
        name="canonicalization",
    )
    structural_binding = _keys(
        data["authority"]["structural_contract"],
        ("path", "schema_version", "content_sha256"),
        name="authority.structural_contract",
    )
    if structural_binding["path"] != (
        "configs/physics/t2_sumo_structural_contract.yaml"
    ):
        raise DemandV05Error("structural authority path is not exact")
    structural_sha = _sha256_hex(
        structural_binding["content_sha256"], name="structural authority SHA-256",
    )
    if (
        require_frozen_hashes
        and structural_sha != FROZEN_STRUCTURAL_CONTRACT_ARTIFACT_SHA256
    ):
        raise DemandV05Error("v0.4 SHA-256 is not the module-frozen authority")
    if structural.get("schema_version") != STRUCTURAL_SCHEMA_VERSION:
        raise DemandV05Error("v0.4 structural schema version is not exact")
    if structural_binding["schema_version"] != STRUCTURAL_SCHEMA_VERSION:
        raise DemandV05Error("v0.5-to-v0.4 schema binding is inconsistent")
    movement_binding = _keys(
        data["movement_lane_bindings"],
        ("authority_path", "authority_content_sha256", "equality_rule", "records"),
        name="movement_lane_bindings",
    )
    if movement_binding["authority_content_sha256"] != structural_sha:
        raise DemandV05Error("movement and structural SHA-256 bindings disagree")
    structural_movements = structural["lane_movement_binding"]["movement_records"]
    if len(structural_movements) != 12:
        raise DemandV05Error("v0.4 must contain exactly 12 movement records")
    if _canonical_json(movement_binding["records"]) != _canonical_json(structural_movements):
        raise DemandV05Error("v0.5 movement rows do not equal v0.4 authority rows")

    clock = data["simulation_clock"]
    _assert_exact(
        clock,
        {
            "step_length_ms": 500,
            "release_start_ms": 300000,
            "release_end_ms_exclusive": 3300000,
            "release_slot_count": 6000,
            "interval_semantics": "left_closed_right_open",
            "event_onset_ms": 1500000,
            "information_delay_ms": 60000,
            "information_issue_ms": 1560000,
            "final_time_ms": 4500000,
        },
        name="simulation_clock",
    )
    _assert_exact(data["hash_counter"], _COUNTER_DECLARATION, name="hash_counter")
    _assert_exact(
        data["departure_generation"],
        _DEPARTURE_DECLARATION,
        name="departure_generation",
    )

    source_section = _keys(
        data["source_records"], ("sort_key", "records"), name="source_records",
    )
    source_rows = source_section["records"]
    sources = _records(
        source_rows, key="source_id", fields=_SOURCE_FIELDS,
        name="source_records.records",
    )
    _assert_exact(
        source_rows,
        [
            {
                "source_id": "UPPER",
                "source_order": 0,
                "source_code": "U",
                "origin_node_id": "U0",
                "source_edge_id": "u_w",
                "same_corridor_destination_node_id": "U3",
                "cross_corridor_destination_node_id": "L3",
            },
            {
                "source_id": "LOWER",
                "source_order": 1,
                "source_code": "L",
                "origin_node_id": "L0",
                "source_edge_id": "l_w",
                "same_corridor_destination_node_id": "L3",
                "cross_corridor_destination_node_id": "U3",
            },
        ],
        name="source_records.records",
    )
    if source_section["sort_key"] != ["source_order"]:
        raise DemandV05Error("source sort key is not exact")
    if [row["source_order"] for row in source_rows] != list(range(len(source_rows))):
        raise DemandV05Error("source order must be contiguous and authoritative")
    if len({row["source_code"] for row in source_rows}) != len(source_rows):
        raise DemandV05Error("source codes are not unique")

    profile_section = _keys(
        data["demand_profiles"],
        ("count_equation", "count_must_be_exact_integer", "records"),
        name="demand_profiles",
    )
    if (
        profile_section["count_equation"]
        != "vehicles_per_hour_per_source*3000/3600"
        or profile_section["count_must_be_exact_integer"] is not True
    ):
        raise DemandV05Error("demand count declaration differs from implementation")
    _assert_exact(
        profile_section["records"],
        [
            {
                "profile_id": "NOMINAL",
                "vehicles_per_hour_per_source": 900,
                "vehicles_per_source": 750,
                "total_vehicles": 1500,
                "departure_stratum_width_slots": 8,
            },
            {
                "profile_id": "HIGH",
                "vehicles_per_hour_per_source": 1200,
                "vehicles_per_source": 1000,
                "total_vehicles": 2000,
                "departure_stratum_width_slots": 6,
            },
        ],
        name="demand_profiles.records",
    )
    profiles = _records(
        profile_section["records"],
        key="profile_id",
        fields=_PROFILE_FIELDS,
        name="demand_profiles.records",
    )
    duration_ms = clock["release_end_ms_exclusive"] - clock["release_start_ms"]
    for profile_id, profile in profiles.items():
        rate = _positive_int(
            profile["vehicles_per_hour_per_source"], name=f"{profile_id} rate",
        )
        count = _positive_int(profile["vehicles_per_source"], name=f"{profile_id} count")
        width = _positive_int(
            profile["departure_stratum_width_slots"], name=f"{profile_id} width",
        )
        numerator = rate * duration_ms
        if numerator % 3_600_000 or numerator // 3_600_000 != count:
            raise DemandV05Error(f"{profile_id} count equation is not exact")
        if clock["release_slot_count"] != count * width:
            raise DemandV05Error(f"{profile_id} strata do not partition release slots")
        if profile["total_vehicles"] != count * len(sources):
            raise DemandV05Error(f"{profile_id} total count is inconsistent")

    vehicle_type = _keys(
        data["vehicle_type_record"],
        _VEHICLE_TYPE_KEYS,
        name="vehicle_type_record",
    )
    _assert_exact(
        vehicle_type["record_order"],
        list(_VEHICLE_TYPE_KEYS[1:14]),
        name="vehicle_type_record.record_order",
    )
    _assert_exact(
        vehicle_type["vehicle_attributes"],
        {
            "departLane": "best",
            "departPos": "base",
            "departSpeed": "max",
            "arrivalLane": "current",
            "arrivalPos": "max",
            "arrivalSpeed": "current",
        },
        name="vehicle_type_record.vehicle_attributes",
    )
    for field in _VEHICLE_TYPE_KEYS[4:14]:
        _exact_str(vehicle_type[field], name=f"vehicle_type_record.{field}")
    if (
        vehicle_type["unresolved_default_attributes_forbidden"] is not True
        or vehicle_type["exact_SUMO_parse_readback_micro_gate_required"] is not True
    ):
        raise DemandV05Error("vehicle type gates must remain exact true booleans")
    route_universe = _keys(
        data["route_universe"],
        (
            "completeness_rule",
            "route_sort_key",
            "repeated_node_or_edge",
            "event_edge_id",
            "event_lane_derivation",
            "internal_event_lane_change_rule",
            "records",
        ),
        name="route_universe",
    )
    if route_universe["route_sort_key"] != ["route_id"]:
        raise DemandV05Error("route sort key is not exact")
    planned = _keys(
        data["planned_vehicle_record"],
        (
            "exact_fields",
            "od_id_format",
            "depart_time_seconds_rendering",
            "complete_records_embedded_in_bundle_preimage",
        ),
        name="planned_vehicle_record",
    )
    if planned["complete_records_embedded_in_bundle_preimage"] is not True:
        raise DemandV05Error("complete planned vehicle records must remain embedded")
    bundle = _keys(
        data["bundle_contract"],
        _BUNDLE_CONTRACT_KEYS,
        name="bundle_contract",
    )
    _assert_exact(
        bundle["generator_algorithm_ids"],
        dict(GENERATOR_ALGORITHM_IDS),
        name="bundle_contract.generator_algorithm_ids",
    )
    _assert_exact(
        bundle["complete_records_required"],
        [
            "vehicle_type_record",
            "source_records",
            "road_edge_records",
            "movement_lane_binding_records",
            "route_records",
            "planned_vehicle_records",
            "behaviour_records",
        ],
        name="bundle_contract.complete_records_required",
    )
    if (
        bundle["record_hash_without_complete_record"] != "FORBIDDEN"
        or bundle["canonical_bytes"] != "UTF-8_LF_canonical_JSON"
        or bundle["retained_preimage_required"] is not True
    ):
        raise DemandV05Error("bundle retention/canonicalization declarations are not exact")
    if bundle["schema_version"] != BUNDLE_SCHEMA_VERSION:
        raise DemandV05Error("bundle schema version is not exact")
    if tuple(bundle["preimage_exact_keys"]) != _PREIMAGE_KEYS:
        raise DemandV05Error("bundle preimage fields are not exact")
    if bundle["digest_field"] != BUNDLE_DIGEST_FIELD:
        raise DemandV05Error("bundle digest field is not exact")
    if tuple(data["planned_vehicle_record"]["exact_fields"]) != _PLANNED_FIELDS:
        raise DemandV05Error("planned vehicle fields are not exact")
    if tuple(data["behaviours"]) != ("common", "B0", "B1", "B2"):
        raise DemandV05Error("behaviour records are not all and only common/B0/B1/B2")
    goldens: set[tuple[str, int]] = set()
    for index, value in enumerate(bundle["golden_bundle_digests"]):
        row = _keys(
            value,
            ("profile_id", "seed", BUNDLE_DIGEST_FIELD),
            name=f"golden_bundle_digests[{index}]",
        )
        profile_id = _identifier(row["profile_id"], name="golden profile_id")
        seed = _nonnegative_int(row["seed"], name="golden seed")
        key = (profile_id, seed)
        _sha256_hex(row[BUNDLE_DIGEST_FIELD], name="golden bundle digest")
        if key in goldens or profile_id not in profiles:
            raise DemandV05Error("golden profile/seed rows are invalid or duplicated")
        goldens.add(key)
    if goldens != _AUTHORIZED_PROFILE_SEEDS:
        raise DemandV05Error("golden profile/seed combination set is not exact")
    _assert_exact(data["failure_governance"], _FAILURE_GOVERNANCE, name="failure_governance")
    _validate_routes(data)
    _validate_cross_topology(data, structural)
    _validate_od_and_behaviour_schemas(data)
    _validate_execution_gates(data)


class DemandV05Authority:
    """Factory-issued immutable authority retaining its exact YAML artifacts."""

    __slots__ = (
        "_contract_artifact_bytes",
        "_structural_artifact_bytes",
        "_contract_json_bytes",
        "_structural_json_bytes",
        "_contract_artifact_sha256",
        "_structural_artifact_sha256",
        "_production_frozen",
    )

    def __new__(cls, *_args: object, **_kwargs: object) -> DemandV05Authority:
        raise DemandV05Error("DemandV05Authority is factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError("DemandV05Authority is immutable")

    @property
    def contract(self) -> dict[str, Any]:
        return json.loads(self._contract_json_bytes)

    @property
    def structural_contract(self) -> dict[str, Any]:
        return json.loads(self._structural_json_bytes)

    @property
    def contract_artifact_sha256(self) -> str:
        return self._contract_artifact_sha256

    @property
    def structural_artifact_sha256(self) -> str:
        return self._structural_artifact_sha256


def _issue_authority(
    *,
    data: dict[str, Any],
    structural: dict[str, Any],
    contract_raw: bytes,
    structural_raw: bytes,
    contract_sha256: str,
    structural_sha256: str,
    production_frozen: bool,
) -> DemandV05Authority:
    authority = object.__new__(DemandV05Authority)
    values = {
        "_contract_artifact_bytes": bytes(contract_raw),
        "_structural_artifact_bytes": bytes(structural_raw),
        "_contract_json_bytes": _canonical_json(data),
        "_structural_json_bytes": _canonical_json(structural),
        "_contract_artifact_sha256": contract_sha256,
        "_structural_artifact_sha256": structural_sha256,
        "_production_frozen": production_frozen,
    }
    for field_name, value in values.items():
        object.__setattr__(authority, field_name, value)
    return authority


def _load_demand_v05_authority(
    *,
    expected_contract_artifact_sha256: str,
    contract_path: Path | str,
    structural_contract_path: Path | str,
    production_frozen: bool,
) -> DemandV05Authority:
    expected = _sha256_hex(
        expected_contract_artifact_sha256,
        name="expected v0.5 demand/behaviour contract SHA-256",
    )
    if production_frozen:
        try:
            contract_raw = Path(contract_path).read_bytes()
            structural_raw = Path(structural_contract_path).read_bytes()
        except OSError as error:
            raise DemandV05Error("cannot read frozen authority artifacts") from error
        data, structural = _frozen_authority_projections(contract_raw, structural_raw)
    else:
        data, contract_raw = _read_authority(
            contract_path,
            expected_sha256=expected,
            name="v0.5 demand/behaviour contract",
        )
    try:
        structural_sha = _sha256_hex(
            data["authority"]["structural_contract"]["content_sha256"],
            name="v0.4 structural content SHA-256",
        )
    except DemandV05Error:
        raise
    except (KeyError, TypeError) as error:
        raise DemandV05Error("v0.5 structural binding is invalid") from error
    if production_frozen:
        if structural_sha != FROZEN_STRUCTURAL_CONTRACT_ARTIFACT_SHA256:
            raise DemandV05Error("v0.5 frozen structural binding differs")
    else:
        structural, structural_raw = _read_authority(
            structural_contract_path,
            expected_sha256=structural_sha,
            name="v0.4 structural contract",
            allow_float=True,
        )
    _validate_contract(
        data,
        structural,
        require_frozen_hashes=production_frozen,
    )
    return _issue_authority(
        data=data,
        structural=structural,
        contract_raw=contract_raw,
        structural_raw=structural_raw,
        contract_sha256=expected,
        structural_sha256=structural_sha,
        production_frozen=production_frozen,
    )


def _same_resolved_path(candidate: Path | str, expected: Path) -> bool:
    try:
        return Path(candidate).resolve(strict=False) == expected.resolve(strict=False)
    except (OSError, RuntimeError) as error:
        raise DemandV05Error("authority path cannot be resolved") from error


def load_demand_v05_authority(
    *,
    expected_contract_artifact_sha256: str,
    contract_path: Path | str = DEFAULT_CONTRACT_PATH,
    structural_contract_path: Path | str = DEFAULT_STRUCTURAL_CONTRACT_PATH,
) -> DemandV05Authority:
    """Load only the three module-frozen production authority artifacts."""

    expected = _sha256_hex(
        expected_contract_artifact_sha256,
        name="expected v0.5 demand/behaviour contract SHA-256",
    )
    if expected != FROZEN_CONTRACT_ARTIFACT_SHA256:
        raise DemandV05Error(
            "caller-bound v0.5 SHA-256 is not the module-frozen authority"
        )
    if not _same_resolved_path(contract_path, DEFAULT_CONTRACT_PATH):
        raise DemandV05Error("production v0.5 authority path cannot be re-rooted")
    if not _same_resolved_path(
        structural_contract_path,
        DEFAULT_STRUCTURAL_CONTRACT_PATH,
    ):
        raise DemandV05Error("production v0.4 authority path cannot be re-rooted")
    return _load_demand_v05_authority(
        expected_contract_artifact_sha256=expected,
        contract_path=contract_path,
        structural_contract_path=structural_contract_path,
        production_frozen=True,
    )


def load_demand_v05_authority_for_test(
    *,
    expected_contract_artifact_sha256: str,
    contract_path: Path | str,
    structural_contract_path: Path | str = DEFAULT_STRUCTURAL_CONTRACT_PATH,
) -> DemandV05Authority:
    """Load a self-consistent re-rooted authority for negative tests only."""

    return _load_demand_v05_authority(
        expected_contract_artifact_sha256=expected_contract_artifact_sha256,
        contract_path=contract_path,
        structural_contract_path=structural_contract_path,
        production_frozen=False,
    )


def _validated_frozen_authority(authority: DemandV05Authority) -> dict[str, Any]:
    if type(authority) is not DemandV05Authority:
        raise DemandV05Error("generation requires a production-frozen authority")
    try:
        production_frozen = authority._production_frozen
    except AttributeError as error:
        raise DemandV05Error("authority was not factory-issued") from error
    if production_frozen is not True:
        raise DemandV05Error("generation requires a production-frozen authority")
    if authority.contract_artifact_sha256 != FROZEN_CONTRACT_ARTIFACT_SHA256:
        raise DemandV05Error("authority v0.5 artifact SHA-256 is not frozen")
    if (
        authority.structural_artifact_sha256
        != FROZEN_STRUCTURAL_CONTRACT_ARTIFACT_SHA256
    ):
        raise DemandV05Error("authority v0.4 artifact SHA-256 is not frozen")
    data, structural = _frozen_authority_projections(
        authority._contract_artifact_bytes,
        authority._structural_artifact_bytes,
    )
    _validate_contract(data, structural, require_frozen_hashes=True)
    if _canonical_json(data) != authority._contract_json_bytes:
        raise DemandV05Error("retained v0.5 parsed authority bytes drifted")
    if _canonical_json(structural) != authority._structural_json_bytes:
        raise DemandV05Error("retained v0.4 parsed authority bytes drifted")
    return data


def round_half_even_ratio(numerator: int, denominator: int) -> int:
    """Round an integer ratio to nearest integer with ties to even."""

    if type(numerator) is not int:
        raise DemandV05Error("numerator must be an exact integer")
    if type(denominator) is not int or denominator <= 0:
        raise DemandV05Error("denominator must be a positive exact integer")
    quotient, remainder = divmod(numerator, denominator)
    doubled = remainder * 2
    if doubled < denominator:
        return quotient
    if doubled > denominator:
        return quotient + 1
    return quotient + quotient % 2


def sha256_counter_digest(
    purpose: str,
    seed: int,
    profile_id: str,
    source_id: str,
    ordinal: int,
) -> bytes:
    """Evaluate the exact T2-SHA256-COUNTER-v1 message."""

    purpose = _identifier(purpose, name="purpose")
    if purpose not in _COUNTER_PURPOSES:
        raise DemandV05Error("purpose is not frozen by v0.5")
    seed = _nonnegative_int(seed, name="seed")
    profile_id = _identifier(profile_id, name="profile_id")
    source_id = _identifier(source_id, name="source_id")
    ordinal = _nonnegative_int(ordinal, name="ordinal")
    message = "|".join(
        ("T2DB05", purpose, str(seed), profile_id, source_id, str(ordinal))
    )
    return hashlib.sha256(message.encode("ascii", errors="strict")).digest()


def sha256_counter_u64(
    purpose: str,
    seed: int,
    profile_id: str,
    source_id: str,
    ordinal: int,
) -> int:
    digest = sha256_counter_digest(purpose, seed, profile_id, source_id, ordinal)
    return int.from_bytes(digest[:8], "big", signed=False)


def _goldens(data: dict[str, Any]) -> dict[tuple[str, int], str]:
    return {
        (row["profile_id"], row["seed"]): row[BUNDLE_DIGEST_FIELD]
        for row in data["bundle_contract"]["golden_bundle_digests"]
    }


def _planned_vehicles(
    data: dict[str, Any], *, profile_id: str, seed: int,
) -> list[dict[str, Any]]:
    profile = next(
        row for row in data["demand_profiles"]["records"]
        if row["profile_id"] == profile_id
    )
    routes = {row["route_id"]: row for row in data["route_universe"]["records"]}
    mapping = {
        (row["source_id"], row["destination_node_id"]): row
        for row in data["od_and_initial_route_assignment"]["mapping"]
    }
    count = profile["vehicles_per_source"]
    width = profile["departure_stratum_width_slots"]
    attributes = data["vehicle_type_record"]["vehicle_attributes"]
    result: list[dict[str, Any]] = []
    sources = sorted(
        data["source_records"]["records"], key=lambda row: row["source_order"]
    )
    for source in sources:
        source_id = source["source_id"]
        ordinals = list(range(count))
        od_ranked = sorted(
            ordinals,
            key=lambda ordinal: (
                sha256_counter_digest("OD_RANK", seed, profile_id, source_id, ordinal),
                ordinal,
            ),
        )
        same = frozenset(od_ranked[: count // 2])
        destinations = {
            ordinal: (
                source["same_corridor_destination_node_id"]
                if ordinal in same
                else source["cross_corridor_destination_node_id"]
            )
            for ordinal in ordinals
        }
        route_for: dict[int, str] = {}
        for destination in sorted(set(destinations.values())):
            group = [ordinal for ordinal in ordinals if destinations[ordinal] == destination]
            ranked = sorted(
                group,
                key=lambda ordinal: (
                    sha256_counter_digest(
                        "ROUTE_RANK", seed, profile_id, source_id, ordinal,
                    ),
                    ordinal,
                ),
            )
            row = mapping.get((source_id, destination))
            if row is None:
                raise DemandV05Error("OD-to-route mapping is incomplete")
            for rank, ordinal in enumerate(ranked):
                route_for[ordinal] = row[f"variant_{rank % 2}"]
        for ordinal in ordinals:
            offset = sha256_counter_u64(
                "DEPART_SLOT", seed, profile_id, source_id, ordinal,
            ) % width
            depart_step = 600 + ordinal * width + offset
            depart_ms = depart_step * data["simulation_clock"]["step_length_ms"]
            destination = destinations[ordinal]
            route = routes[route_for[ordinal]]
            if route["source_id"] != source_id or route["destination_node_id"] != destination:
                raise DemandV05Error("selected initial route violates its OD")
            record = {
                "vehicle_id": f"veh_{source['source_code']}_{ordinal:04d}",
                "source_id": source_id,
                "source_order": source["source_order"],
                "source_ordinal": ordinal,
                "origin_node_id": source["origin_node_id"],
                "source_edge_id": source["source_edge_id"],
                "destination_node_id": destination,
                "sink_edge_id": route["sink_edge_id"],
                "od_id": f"{source['origin_node_id']}_TO_{destination}",
                "vehicle_type_id": data["vehicle_type_record"]["type_id"],
                "depart_step": depart_step,
                "depart_time_ms": depart_ms,
                "depart_time_seconds_decimal": (
                    f"{depart_ms // 1000}.{(depart_ms % 1000) // 100}"
                ),
                "departLane": attributes["departLane"],
                "departPos": attributes["departPos"],
                "departSpeed": attributes["departSpeed"],
                "arrivalLane": attributes["arrivalLane"],
                "arrivalPos": attributes["arrivalPos"],
                "arrivalSpeed": attributes["arrivalSpeed"],
                "initial_route_id": route["route_id"],
                "initial_route_edge_ids": list(route["edge_ids"]),
            }
            if tuple(record) != _PLANNED_FIELDS:
                raise DemandV05Error("planned vehicle construction fields drifted")
            result.append(record)
    result.sort(
        key=lambda row: (
            row["depart_step"], row["source_order"], row["source_ordinal"]
        )
    )
    _validate_planned(data, profile_id=profile_id, records=result)
    return result


def _validate_planned(
    data: dict[str, Any], *, profile_id: str, records: list[dict[str, Any]],
) -> None:
    profile = next(
        row for row in data["demand_profiles"]["records"]
        if row["profile_id"] == profile_id
    )
    routes = {row["route_id"]: row for row in data["route_universe"]["records"]}
    if len(records) != profile["total_vehicles"]:
        raise DemandV05Error("planned table total count is wrong")
    if len({row["vehicle_id"] for row in records}) != len(records):
        raise DemandV05Error("planned vehicle IDs are not unique")
    start = data["simulation_clock"]["release_start_ms"]
    end = data["simulation_clock"]["release_end_ms_exclusive"]
    width = profile["departure_stratum_width_slots"]
    for source in data["source_records"]["records"]:
        rows = [row for row in records if row["source_id"] == source["source_id"]]
        if len(rows) != profile["vehicles_per_source"]:
            raise DemandV05Error("per-source planned count is wrong")
        if len({row["depart_step"] for row in rows}) != len(rows):
            raise DemandV05Error("within-source departure slots are not unique")
        destinations: dict[str, int] = defaultdict(int)
        variants: dict[tuple[str, str], int] = defaultdict(int)
        for row in rows:
            ordinal = row["source_ordinal"]
            if row["vehicle_id"] != f"veh_{source['source_code']}_{ordinal:04d}":
                raise DemandV05Error("vehicle ID is not stable")
            if not start <= row["depart_time_ms"] < end:
                raise DemandV05Error("departure is outside [300,3300) seconds")
            if row["depart_time_ms"] != row["depart_step"] * 500:
                raise DemandV05Error("departure is not on the 0.5-second grid")
            lower = 600 + ordinal * width
            if not lower <= row["depart_step"] < lower + width:
                raise DemandV05Error("departure is outside its stratum")
            route = routes[row["initial_route_id"]]
            if (
                route["source_id"] != row["source_id"]
                or route["destination_node_id"] != row["destination_node_id"]
                or route["sink_edge_id"] != row["sink_edge_id"]
                or route["edge_ids"] != row["initial_route_edge_ids"]
            ):
                raise DemandV05Error("planned route does not preserve its OD")
            destinations[row["destination_node_id"]] += 1
            variants[(row["destination_node_id"], row["initial_route_id"])] += 1
        expected_half = profile["vehicles_per_source"] // 2
        if sorted(destinations.values()) != [expected_half, expected_half]:
            raise DemandV05Error("OD allocation is not exact half/half")
        for destination in destinations:
            counts = [
                count
                for (candidate, _route), count in variants.items()
                if candidate == destination
            ]
            if len(counts) != 2 or max(counts) - min(counts) > 1:
                raise DemandV05Error("initial-route variants are not balanced")


@dataclass(frozen=True, slots=True)
class UnverifiedDemandRouteBundle:
    """Complete canonical preimage plus its frozen SHA-256."""

    _preimage_bytes: bytes
    demand_route_bundle_sha256: str

    def __post_init__(self) -> None:
        preimage = _strict_json(self._preimage_bytes, name="bundle preimage")
        if tuple(preimage) != tuple(sorted(_PREIMAGE_KEYS)):
            raise DemandV05Error("bundle preimage has extra or missing fields")
        digest = _sha256_hex(
            self.demand_route_bundle_sha256, name=BUNDLE_DIGEST_FIELD,
        )
        if _sha256(self._preimage_bytes) != digest:
            raise DemandV05Error("bundle preimage digest is invalid")

    @property
    def preimage(self) -> dict[str, Any]:
        return json.loads(self._preimage_bytes)

    @property
    def preimage_canonical_json_bytes(self) -> bytes:
        return bytes(self._preimage_bytes)

    def artifact_payload(self) -> dict[str, Any]:
        payload = self.preimage
        payload[BUNDLE_DIGEST_FIELD] = self.demand_route_bundle_sha256
        return payload

    def canonical_json_bytes(self) -> bytes:
        return _canonical_json(self.artifact_payload())

    @property
    def artifact_bytes(self) -> bytes:
        return self.canonical_json_bytes()


class VerifiedDemandRouteBundle:
    """Read-only result issued after fixed-authority golden regeneration."""

    __slots__ = ("_preimage_bytes", "_demand_route_bundle_sha256")

    def __new__(cls, *_args: object, **_kwargs: object) -> VerifiedDemandRouteBundle:
        raise DemandV05Error(
            "VerifiedDemandRouteBundle is issued only by fixed regeneration"
        )

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError("VerifiedDemandRouteBundle is immutable")

    @property
    def demand_route_bundle_sha256(self) -> str:
        return self._demand_route_bundle_sha256

    @property
    def preimage(self) -> dict[str, Any]:
        return json.loads(self._preimage_bytes)

    @property
    def preimage_canonical_json_bytes(self) -> bytes:
        return bytes(self._preimage_bytes)

    def artifact_payload(self) -> dict[str, Any]:
        payload = self.preimage
        payload[BUNDLE_DIGEST_FIELD] = self.demand_route_bundle_sha256
        return payload

    def canonical_json_bytes(self) -> bytes:
        return _canonical_json(self.artifact_payload())

    @property
    def artifact_bytes(self) -> bytes:
        return self.canonical_json_bytes()

    def __eq__(self, other: object) -> bool:
        return (
            type(other) is VerifiedDemandRouteBundle
            and self._preimage_bytes == other._preimage_bytes
            and self.demand_route_bundle_sha256
            == other.demand_route_bundle_sha256
        )

    def __hash__(self) -> int:
        return hash((self._preimage_bytes, self.demand_route_bundle_sha256))


def _generate(
    authority: DemandV05Authority, *, profile_id: str, seed: int,
) -> VerifiedDemandRouteBundle:
    profile_id = _identifier(profile_id, name="profile_id")
    seed = _nonnegative_int(seed, name="seed")
    data = _validated_frozen_authority(authority)
    goldens = _goldens(data)
    if (profile_id, seed) not in goldens:
        raise DemandV05Error("profile/seed is not one of the 12 frozen authorities")
    preimage = {
        "bundle_schema_version": data["bundle_contract"]["schema_version"],
        "contract_document_id": data["document_id"],
        "generator_algorithm_ids": dict(GENERATOR_ALGORITHM_IDS),
        "seed": seed,
        "profile_id": profile_id,
        "vehicle_type_record": deepcopy(data["vehicle_type_record"]),
        "source_records": sorted(
            deepcopy(data["source_records"]["records"]),
            key=lambda row: row["source_order"],
        ),
        "road_edge_records": {
            "speed_mps_decimal": data["road_edge_records"]["speed_mps_decimal"],
            "records": sorted(
                deepcopy(data["road_edge_records"]["records"]),
                key=lambda row: row["edge_id"],
            ),
        },
        "movement_lane_binding_records": deepcopy(
            data["movement_lane_bindings"]["records"]
        ),
        "route_records": sorted(
            deepcopy(data["route_universe"]["records"]),
            key=lambda row: row["route_id"],
        ),
        "planned_vehicle_records": _planned_vehicles(
            data, profile_id=profile_id, seed=seed,
        ),
        "behaviour_records": deepcopy(data["behaviours"]),
    }
    if tuple(preimage) != _PREIMAGE_KEYS:
        raise DemandV05Error("bundle preimage construction order drifted")
    preimage_bytes = _canonical_json(preimage)
    digest = _sha256(preimage_bytes)
    if digest != goldens[(profile_id, seed)]:
        raise DemandV05Error("generated bundle does not match its frozen golden")
    result = object.__new__(VerifiedDemandRouteBundle)
    object.__setattr__(result, "_preimage_bytes", preimage_bytes)
    object.__setattr__(result, "_demand_route_bundle_sha256", digest)
    return result


def generate_demand_route_bundle(
    profile_id: str,
    seed: int,
    *,
    expected_contract_artifact_sha256: str,
    contract_path: Path | str = DEFAULT_CONTRACT_PATH,
    structural_contract_path: Path | str = DEFAULT_STRUCTURAL_CONTRACT_PATH,
) -> VerifiedDemandRouteBundle:
    """Generate one of the twelve frozen demand/route artifacts."""

    authority = load_demand_v05_authority(
        expected_contract_artifact_sha256=expected_contract_artifact_sha256,
        contract_path=contract_path,
        structural_contract_path=structural_contract_path,
    )
    return _generate(authority, profile_id=profile_id, seed=seed)


def load_demand_route_bundle(
    raw: bytes,
    *,
    expected_contract_artifact_sha256: str,
    contract_path: Path | str = DEFAULT_CONTRACT_PATH,
    structural_contract_path: Path | str = DEFAULT_STRUCTURAL_CONTRACT_PATH,
) -> VerifiedDemandRouteBundle:
    """Strictly load and regenerate one fixed-authority canonical artifact."""

    payload = _strict_json(raw, name="demand/route bundle")
    expected_keys = tuple(sorted((*_PREIMAGE_KEYS, BUNDLE_DIGEST_FIELD)))
    if tuple(payload) != expected_keys:
        raise DemandV05Error("bundle has extra or missing fields")
    supplied_digest = _sha256_hex(
        payload.pop(BUNDLE_DIGEST_FIELD), name=BUNDLE_DIGEST_FIELD,
    )
    if _sha256(_canonical_json(payload)) != supplied_digest:
        raise DemandV05Error("bundle digest does not hash the complete preimage")
    authority = load_demand_v05_authority(
        expected_contract_artifact_sha256=expected_contract_artifact_sha256,
        contract_path=contract_path,
        structural_contract_path=structural_contract_path,
    )
    expected = _generate(
        authority, profile_id=payload.get("profile_id"), seed=payload.get("seed"),
    )
    if raw != expected.canonical_json_bytes():
        raise DemandV05Error("bundle differs from fixed-authority regeneration")
    return expected


def verify_demand_route_bundle(
    raw: bytes,
    *,
    expected_contract_artifact_sha256: str,
    contract_path: Path | str = DEFAULT_CONTRACT_PATH,
    structural_contract_path: Path | str = DEFAULT_STRUCTURAL_CONTRACT_PATH,
) -> VerifiedDemandRouteBundle:
    """Verify canonical bytes by regeneration from fixed artifact authority."""

    if type(raw) is not bytes:
        raise DemandV05Error("pair-facing verification requires exact bundle bytes")
    return load_demand_route_bundle(
        raw,
        expected_contract_artifact_sha256=expected_contract_artifact_sha256,
        contract_path=contract_path,
        structural_contract_path=structural_contract_path,
    )


__all__ = [
    "AUTHORITY_PROJECTION_ALGORITHM_ID",
    "AUTHORITY_PROJECTION_SCHEMA_VERSION",
    "BUNDLE_DIGEST_FIELD",
    "BUNDLE_SCHEMA_VERSION",
    "CONTRACT_SCHEMA_VERSION",
    "DEFAULT_CONTRACT_PATH",
    "DEFAULT_AUTHORITY_PROJECTION_PATH",
    "DEFAULT_STRUCTURAL_CONTRACT_PATH",
    "FROZEN_AUTHORITY_PROJECTION_ARTIFACT_SHA256",
    "FROZEN_AUTHORITY_PROJECTION_PAYLOAD_SHA256",
    "FROZEN_CONTRACT_ARTIFACT_SHA256",
    "FROZEN_CONTRACT_PAYLOAD_SHA256",
    "FROZEN_STRUCTURAL_CONTRACT_ARTIFACT_SHA256",
    "SECOND_IMPLEMENTATION_EXTERNAL_INDEPENDENT_EVIDENCE",
    "SECOND_IMPLEMENTATION_STATUS",
    "UnverifiedDemandRouteBundle",
    "VerifiedDemandRouteBundle",
    "DemandV05Authority",
    "DemandV05Error",
    "GENERATOR_ALGORITHM_IDS",
    "generate_demand_route_bundle",
    "load_demand_route_bundle",
    "load_demand_v05_authority",
    "round_half_even_ratio",
    "sha256_counter_digest",
    "sha256_counter_u64",
    "verify_demand_route_bundle",
]

"""Second, standalone T2 v0.5 demand-bundle oracle.

This implementation shares only the frozen written specification and its hash
roots with the production generator. It contains no production imports and
never starts or advances a road-traffic simulation.
"""

from __future__ import annotations

import hashlib
import json
import unicodedata
from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import Any


CONTRACT_ARTIFACT_SHA256 = (
    "e53b81fe2d5ad0558066e86febae50a0e332d834ec310379a2656237541d36b6"
)
CONTRACT_PAYLOAD_SHA256 = (
    "a5b029ce03c99e9978d3085a945c06d8df431b41f33bfaf8abc6be28272e15e6"
)
STRUCTURAL_ARTIFACT_SHA256 = (
    "e717f076bada5bd79095ee0b63cdc6c41eadcc5e415dbcc98391e91ee73c0ca0"
)
CONTRACT_ARTIFACT_BYTES = 39302
STRUCTURAL_ARTIFACT_BYTES = 66238
MAX_AUTHORITY_BYTES = 100000
MAX_YAML_DEPTH = 40
MAX_YAML_NODES = 250000
MAX_STRING_UTF8_BYTES = 65536
MAX_SEED = (1 << 63) - 1
SOFTWARE_CROSSCHECK_STATUS = "AVAILABLE_SOFTWARE_CROSSCHECK_NOT_EXTERNAL"
DB_SV01_ASSUMPTION = (
    "frozen_route_XML_native_load_and_scoped_official_TraCI_readback_are_exact"
)
DB_SV01_OBSERVATION_FIELDS = (
    "formal_coverage",
    "observation_boundary",
    "required_runtime_options",
    "zero_step_invariants",
    "official_TraCI_readback",
    "comparison_semantics",
    "source_bytes_and_native_load_only",
    "prohibited_surrogate_evidence",
    "native_load_acceptance",
    "failure_action",
)
DB_SV01_SOURCE_ONLY_FIELDS = [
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
]

_ROOT = Path(__file__).resolve().parents[2]
CONTRACT_PATH = _ROOT / "configs" / "physics" / "t2_demand_behaviour_contract_v0.5.yaml"
STRUCTURAL_PATH = _ROOT / "configs" / "physics" / "t2_sumo_structural_contract.yaml"

BUNDLE_DIGEST_FIELD = "demand_route_bundle_sha256"
BUNDLE_SCHEMA_VERSION = "T2-DEMAND-ROUTE-BUNDLE-v0.5.0"
ALGORITHM_IDS = {
    "counter": "T2-SHA256-COUNTER-v1",
    "departure": "T2-STRATIFIED-DEPARTURE-v1",
    "initial_route": "T2-HASH-RANK-VARIANT-v1",
    "od": "T2-HASH-RANK-BALANCED-OD-v1",
}
COUNTER_PURPOSES = frozenset({"DEPART_SLOT", "OD_RANK", "ROUTE_RANK"})
PREIMAGE_FIELDS = (
    "bundle_schema_version",
    "contract_document_id",
    "generator_algorithm_ids",
    "seed",
    "profile_id",
    "vehicle_type_record",
    "source_records",
    "road_edge_records",
    "movement_lane_binding_records",
    "route_records",
    "planned_vehicle_records",
    "behaviour_records",
)
VEHICLE_FIELDS = frozenset(
    {
        "arrivalLane",
        "arrivalPos",
        "arrivalSpeed",
        "departLane",
        "departPos",
        "departSpeed",
        "depart_step",
        "depart_time_ms",
        "depart_time_seconds_decimal",
        "destination_node_id",
        "initial_route_edge_ids",
        "initial_route_id",
        "od_id",
        "origin_node_id",
        "sink_edge_id",
        "source_edge_id",
        "source_id",
        "source_order",
        "source_ordinal",
        "vehicle_id",
        "vehicle_type_id",
    }
)
GOLDEN_PREIMAGE_SHA256 = {
    ("NOMINAL", 26082701): "019d14803670d62f8c505a34705b610539338763adb78d4c40c4e58fb15d00ee",
    ("NOMINAL", 26082702): "a2b72058877d35219b9d97edac2db2667bcf4cad722b2f8345f101740b4f4551",
    ("NOMINAL", 26082811): "9973bae4be7650cf88ea36283a0f22226a552e7535d0a057f782bbe06337f5ba",
    ("NOMINAL", 26082812): "56d2e1bad2b818f44333f7719f1a5bc6761365ee56a7af68cbc7d0bae1e1abbc",
    ("NOMINAL", 26082813): "94c844478216795241a76ae9e09406c37287f30ca2044a6dfe91f59ccae1b70c",
    ("NOMINAL", 26082814): "3bbf98066803eb988ad1f9de1757ea3df401e721c48f5fbaa9b69da0b5e8abbf",
    ("NOMINAL", 26082815): "85372948984bd930fcd2e9bbe80a209b2b44a91c7f60e196c7ea3f1d28acfedc",
    ("HIGH", 26082811): "ca78f8563fa7505056d919b121f399833f203022a8dc14c0cc2ec8e53513e79d",
    ("HIGH", 26082812): "867b19548fd5f8a53f9e0c0353e868f33fcf9a4aff4becb96fb030b4e0b02c53",
    ("HIGH", 26082813): "330df40be6a0e7d9e805a129782881c2ce3a47f18766a699b5357bb55ef74eb3",
    ("HIGH", 26082814): "b7167d4712b4112f963f4268e843af2cca7899727a156fd03ab90276320b4419",
    ("HIGH", 26082815): "8941ef3b3305a3192bc33a5ff7229da0c8c21cf06019c5b66475ff9efc3f5cae",
}


class IndependentDemandOracleError(ValueError):
    """Frozen authority or independent generation failed closed."""


@dataclass(frozen=True, slots=True)
class IndependentDemandBundle:
    """Complete independent oracle output; not an execution authorization."""

    profile_id: str
    seed: int
    preimage_bytes: bytes
    demand_route_bundle_sha256: str
    artifact_bytes: bytes
    artifact_sha256: str

    @property
    def preimage(self) -> dict[str, Any]:
        value = json.loads(self.preimage_bytes)
        if type(value) is not dict:
            raise IndependentDemandOracleError("retained preimage is not an object")
        return value

    @property
    def research_authorized(self) -> bool:
        return False


def _validate_json_value(
    value: object,
    *,
    depth: int = 0,
    budget: list[int] | None = None,
) -> None:
    if budget is None:
        budget = [0]
    if depth > MAX_YAML_DEPTH:
        raise IndependentDemandOracleError("authority nesting exceeds the limit")
    budget[0] += 1
    if budget[0] > MAX_YAML_NODES:
        raise IndependentDemandOracleError("authority node count exceeds the limit")
    if value is None or type(value) in {bool, int}:
        return
    if type(value) is str:
        try:
            encoded = value.encode("utf-8", errors="strict")
            normalized = unicodedata.normalize("NFC", value)
        except UnicodeError as error:
            raise IndependentDemandOracleError("authority has an invalid string") from error
        if len(encoded) > MAX_STRING_UTF8_BYTES:
            raise IndependentDemandOracleError("authority string exceeds the limit")
        if normalized != value:
            raise IndependentDemandOracleError("authority string is not NFC")
        if any(unicodedata.category(character) == "Cc" for character in value):
            raise IndependentDemandOracleError("authority string has a control")
        return
    if type(value) is list:
        for item in value:
            _validate_json_value(item, depth=depth + 1, budget=budget)
        return
    if type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise IndependentDemandOracleError("authority key is not a string")
            _validate_json_value(key, depth=depth + 1, budget=budget)
            _validate_json_value(item, depth=depth + 1, budget=budget)
        return
    raise IndependentDemandOracleError(
        f"authority has forbidden type {type(value).__name__}"
    )


def canonical_json_bytes(value: object) -> bytes:
    try:
        _validate_json_value(value)
        text = json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        return (text + "\n").encode("utf-8", errors="strict")
    except IndependentDemandOracleError:
        raise
    except (
        MemoryError,
        OverflowError,
        RecursionError,
        TypeError,
        UnicodeError,
        ValueError,
    ) as error:
        raise IndependentDemandOracleError("value is not canonical JSON") from error


def _validate_text_artifact(raw: bytes, *, name: str, max_bytes: int) -> str:
    if type(raw) is not bytes:
        raise TypeError(f"{name} must be exact bytes")
    if not raw or len(raw) > max_bytes:
        raise IndependentDemandOracleError(f"{name} byte count is outside the limit")
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw or b"\t" in raw:
        raise IndependentDemandOracleError(f"{name} is not strict UTF-8 LF text")
    if not raw.endswith(b"\n") or raw.endswith(b"\n\n"):
        raise IndependentDemandOracleError(f"{name} needs exactly one terminal LF")
    try:
        return raw.decode("utf-8", errors="strict")
    except UnicodeError as error:
        raise IndependentDemandOracleError(f"{name} is not strict UTF-8") from error


def _strict_yaml_object(raw: bytes, *, name: str) -> dict[str, Any]:
    text = _validate_text_artifact(raw, name=name, max_bytes=MAX_AUTHORITY_BYTES)
    try:
        try:
            import yaml
        except ImportError:
            from ruamel.yaml import YAML
            from ruamel.yaml.constructor import DuplicateKeyError

            parser = YAML(typ="safe")
            parser.allow_duplicate_keys = False
            try:
                value = parser.load(text)
            except DuplicateKeyError as error:
                raise IndependentDemandOracleError("duplicate YAML key") from error
        else:
            class NoDuplicateLoader(yaml.SafeLoader):
                pass

            def construct_mapping(loader: Any, node: Any, deep: bool = False) -> Any:
                mapping: dict[Any, Any] = {}
                for key_node, value_node in node.value:
                    key = loader.construct_object(key_node, deep=deep)
                    if key in mapping:
                        raise IndependentDemandOracleError(
                            f"duplicate YAML key: {key!r}"
                        )
                    mapping[key] = loader.construct_object(value_node, deep=deep)
                return mapping

            NoDuplicateLoader.add_constructor(
                yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
                construct_mapping,
            )
            value = yaml.load(text, Loader=NoDuplicateLoader)
    except IndependentDemandOracleError:
        raise
    except Exception as error:
        raise IndependentDemandOracleError(f"{name} YAML parsing failed") from error
    if type(value) is not dict:
        raise IndependentDemandOracleError(f"{name} root must be a mapping")
    _validate_json_value(value)
    return value


def _exact_identifier(value: object, *, name: str) -> str:
    if type(value) is not str or not value or not value.isascii():
        raise IndependentDemandOracleError(f"{name} must be nonempty strict ASCII")
    if "|" in value or any(ord(character) < 33 or ord(character) == 127 for character in value):
        raise IndependentDemandOracleError(f"{name} has a forbidden character")
    return value


def counter_digest(
    purpose: str,
    seed: int,
    profile_id: str,
    source_id: str,
    ordinal: int,
) -> bytes:
    """Independent evaluation of T2-SHA256-COUNTER-v1."""

    purpose = _exact_identifier(purpose, name="purpose")
    if purpose not in COUNTER_PURPOSES:
        raise IndependentDemandOracleError("counter purpose is not frozen")
    if type(seed) is not int or not 0 <= seed <= MAX_SEED:
        raise IndependentDemandOracleError("seed must be a bounded exact integer")
    profile_id = _exact_identifier(profile_id, name="profile_id")
    source_id = _exact_identifier(source_id, name="source_id")
    if type(ordinal) is not int or ordinal < 0:
        raise IndependentDemandOracleError("ordinal must be an exact nonnegative integer")
    fields = ("T2DB05", purpose, str(seed), profile_id, source_id, str(ordinal))
    encoded = "|".join(fields).encode("ascii", errors="strict")
    return hashlib.sha256(encoded).digest()


def counter_u64(
    purpose: str,
    seed: int,
    profile_id: str,
    source_id: str,
    ordinal: int,
) -> int:
    return int.from_bytes(
        counter_digest(purpose, seed, profile_id, source_id, ordinal)[:8],
        byteorder="big",
        signed=False,
    )


def _frozen_contract(contract_raw: bytes, structural_raw: bytes) -> dict[str, Any]:
    _validate_text_artifact(
        contract_raw,
        name="demand contract",
        max_bytes=MAX_AUTHORITY_BYTES,
    )
    if len(contract_raw) != CONTRACT_ARTIFACT_BYTES:
        raise IndependentDemandOracleError("demand contract byte count drifted")
    if hashlib.sha256(contract_raw).hexdigest() != CONTRACT_ARTIFACT_SHA256:
        raise IndependentDemandOracleError("demand contract artifact hash drifted")
    _validate_text_artifact(
        structural_raw,
        name="structural contract",
        max_bytes=MAX_AUTHORITY_BYTES,
    )
    if len(structural_raw) != STRUCTURAL_ARTIFACT_BYTES:
        raise IndependentDemandOracleError("structural contract byte count drifted")
    if hashlib.sha256(structural_raw).hexdigest() != STRUCTURAL_ARTIFACT_SHA256:
        raise IndependentDemandOracleError("structural contract artifact hash drifted")
    contract = _strict_yaml_object(contract_raw, name="demand contract")
    digest_preimage = deepcopy(contract)
    embedded = digest_preimage.pop("contract_payload_sha256", None)
    computed = hashlib.sha256(canonical_json_bytes(digest_preimage)).hexdigest()
    if embedded != computed or embedded != CONTRACT_PAYLOAD_SHA256:
        raise IndependentDemandOracleError("demand contract payload hash drifted")
    _require_frozen_semantics(contract)
    return contract


def _require_frozen_semantics(contract: dict[str, Any]) -> None:
    if contract.get("schema_version") != "0.5.0-DRAFT-NOT-RUN":
        raise IndependentDemandOracleError("contract schema is not frozen")
    if contract.get("status") != "DRAFT_NOT_RUN":
        raise IndependentDemandOracleError("contract status is not DRAFT_NOT_RUN")
    if contract.get("gate_decision") != "HOLD_BEFORE_ANY_SUMO_TRAFFIC_RUN":
        raise IndependentDemandOracleError("contract decision is not HOLD")
    authority = contract["authority"]
    if authority["execution_status"] != "NOT_RUN":
        raise IndependentDemandOracleError("authority execution status was rewritten")
    if authority["structural_contract"]["content_sha256"] != STRUCTURAL_ARTIFACT_SHA256:
        raise IndependentDemandOracleError("structural cross-binding drifted")
    if authority["execution_location_policy"]["local_simulationStep_calls"] != "FORBIDDEN":
        raise IndependentDemandOracleError("local traffic-step policy was rewritten")
    reference = contract["reference_implementation"]
    if reference["campaign_generator_status"] != "NOT_IMPLEMENTED":
        raise IndependentDemandOracleError("campaign status was rewritten")
    if reference["campaign_generator_source_sha256"] is not None:
        raise IndependentDemandOracleError("campaign source must remain null")
    bundle = contract["bundle_contract"]
    if bundle["schema_version"] != BUNDLE_SCHEMA_VERSION:
        raise IndependentDemandOracleError("bundle schema drifted")
    if bundle["generator_algorithm_ids"] != ALGORITHM_IDS:
        raise IndependentDemandOracleError("algorithm identifiers drifted")
    if tuple(bundle["preimage_exact_keys"]) != PREIMAGE_FIELDS:
        raise IndependentDemandOracleError("preimage field list drifted")
    observed_goldens = {
        (row["profile_id"], row["seed"]): row[BUNDLE_DIGEST_FIELD]
        for row in bundle["golden_bundle_digests"]
    }
    if observed_goldens != GOLDEN_PREIMAGE_SHA256:
        raise IndependentDemandOracleError("golden digest table drifted")
    tls_gate = contract["paired_arm_identity"]["tls_active_program_hard_gate"]
    if tls_gate["status"] != "NOT_RUN" or tls_gate["execution_location"] != "SERVER_ONLY":
        raise IndependentDemandOracleError("TLS server gate was rewritten")
    micro = contract["sumo_api_micro_gates"]
    if micro["status"] != "NOT_RUN":
        raise IndependentDemandOracleError("DB-SV group status was rewritten")
    expected_gate_ids = [f"DB-SV{index:02d}" for index in range(1, 14)]
    if [row["gate_id"] for row in micro["gates"]] != expected_gate_ids:
        raise IndependentDemandOracleError("DB-SV identifiers drifted")
    if any(row.get("status", "NOT_RUN") != "NOT_RUN" for row in micro["gates"]):
        raise IndependentDemandOracleError("a DB-SV gate was rewritten")
    db_sv01 = micro["gates"][0]
    if db_sv01.get("assumption") != DB_SV01_ASSUMPTION:
        raise IndependentDemandOracleError("DB-SV01 assumption drifted")
    observation = db_sv01.get("observation_contract")
    if type(observation) is not dict or tuple(observation) != DB_SV01_OBSERVATION_FIELDS:
        raise IndependentDemandOracleError("DB-SV01 observation fields drifted")
    if observation["formal_coverage"] != {
        "profile_seed_route_XML_artifacts_per_environment": 12,
        "frozen_server_environments": 2,
        "independent_zero_step_sessions_total": 24,
        "canary_sessions_count_as_formal_evidence": False,
    }:
        raise IndependentDemandOracleError("DB-SV01 formal coverage drifted")
    if observation["required_runtime_options"] != {
        "route-steps": 0,
        "ignore-route-errors": False,
    }:
        raise IndependentDemandOracleError("DB-SV01 runtime options drifted")
    if observation["source_bytes_and_native_load_only"] != DB_SV01_SOURCE_ONLY_FIELDS:
        raise IndependentDemandOracleError("DB-SV01 source-only scope drifted")
    if observation["prohibited_surrogate_evidence"] != [
        "generic_parameter_shadow_fields",
        "undocumented_getters",
        "active_vehicle_getters_for_future_loaded_vehicle_attributes",
    ]:
        raise IndependentDemandOracleError("DB-SV01 surrogate policy drifted")
    if observation["failure_action"] != (
        "ANY_SESSION_MISMATCH_FAILS_FORMAL_BATCH_AND_KEEPS_NOT_RUN"
    ):
        raise IndependentDemandOracleError("DB-SV01 failure action drifted")


def _ranked_ordinals(
    ordinals: list[int],
    *,
    purpose: str,
    seed: int,
    profile_id: str,
    source_id: str,
) -> list[int]:
    decorated = [
        (
            counter_digest(purpose, seed, profile_id, source_id, ordinal),
            ordinal,
        )
        for ordinal in ordinals
    ]
    decorated.sort(key=lambda item: (item[0], item[1]))
    return [ordinal for _digest, ordinal in decorated]


def _planned_vehicle_table(
    contract: dict[str, Any],
    *,
    profile_id: str,
    seed: int,
) -> list[dict[str, Any]]:
    profile = next(
        row
        for row in contract["demand_profiles"]["records"]
        if row["profile_id"] == profile_id
    )
    count = profile["vehicles_per_source"]
    stratum_width = profile["departure_stratum_width_slots"]
    step_length = contract["simulation_clock"]["step_length_ms"]
    routes = {
        row["route_id"]: row
        for row in contract["route_universe"]["records"]
    }
    od_routes = {
        (row["source_id"], row["destination_node_id"]): row
        for row in contract["od_and_initial_route_assignment"]["mapping"]
    }
    attributes = contract["vehicle_type_record"]["vehicle_attributes"]
    records: list[dict[str, Any]] = []
    sources = sorted(
        contract["source_records"]["records"],
        key=lambda row: row["source_order"],
    )
    for source in sources:
        source_id = source["source_id"]
        ordinals = list(range(count))
        od_order = _ranked_ordinals(
            ordinals,
            purpose="OD_RANK",
            seed=seed,
            profile_id=profile_id,
            source_id=source_id,
        )
        same_corridor = set(od_order[: count // 2])
        destination_for = {
            ordinal: (
                source["same_corridor_destination_node_id"]
                if ordinal in same_corridor
                else source["cross_corridor_destination_node_id"]
            )
            for ordinal in ordinals
        }
        route_for: dict[int, str] = {}
        for destination in sorted(set(destination_for.values())):
            group = [
                ordinal
                for ordinal in ordinals
                if destination_for[ordinal] == destination
            ]
            route_order = _ranked_ordinals(
                group,
                purpose="ROUTE_RANK",
                seed=seed,
                profile_id=profile_id,
                source_id=source_id,
            )
            mapping = od_routes[(source_id, destination)]
            for rank, ordinal in enumerate(route_order):
                route_for[ordinal] = mapping[f"variant_{rank % 2}"]
        for ordinal in ordinals:
            offset = (
                counter_u64(
                    "DEPART_SLOT",
                    seed,
                    profile_id,
                    source_id,
                    ordinal,
                )
                % stratum_width
            )
            depart_step = 600 + ordinal * stratum_width + offset
            depart_ms = depart_step * step_length
            destination = destination_for[ordinal]
            route = routes[route_for[ordinal]]
            record = {
                "arrivalLane": attributes["arrivalLane"],
                "arrivalPos": attributes["arrivalPos"],
                "arrivalSpeed": attributes["arrivalSpeed"],
                "departLane": attributes["departLane"],
                "departPos": attributes["departPos"],
                "departSpeed": attributes["departSpeed"],
                "depart_step": depart_step,
                "depart_time_ms": depart_ms,
                "depart_time_seconds_decimal": (
                    f"{depart_ms // 1000}.{(depart_ms % 1000) // 100}"
                ),
                "destination_node_id": destination,
                "initial_route_edge_ids": list(route["edge_ids"]),
                "initial_route_id": route["route_id"],
                "od_id": f"{source['origin_node_id']}_TO_{destination}",
                "origin_node_id": source["origin_node_id"],
                "sink_edge_id": route["sink_edge_id"],
                "source_edge_id": source["source_edge_id"],
                "source_id": source_id,
                "source_order": source["source_order"],
                "source_ordinal": ordinal,
                "vehicle_id": f"veh_{source['source_code']}_{ordinal:04d}",
                "vehicle_type_id": contract["vehicle_type_record"]["type_id"],
            }
            if set(record) != VEHICLE_FIELDS:
                raise IndependentDemandOracleError("vehicle record fields drifted")
            records.append(record)
    records.sort(
        key=lambda row: (
            row["depart_step"],
            row["source_order"],
            row["source_ordinal"],
        )
    )
    _audit_planned_table(contract, profile_id=profile_id, records=records)
    return records


def _audit_planned_table(
    contract: dict[str, Any],
    *,
    profile_id: str,
    records: list[dict[str, Any]],
) -> None:
    profile = next(
        row
        for row in contract["demand_profiles"]["records"]
        if row["profile_id"] == profile_id
    )
    if len(records) != profile["total_vehicles"]:
        raise IndependentDemandOracleError("total vehicle count is wrong")
    if len({row["vehicle_id"] for row in records}) != len(records):
        raise IndependentDemandOracleError("vehicle identifiers are duplicated")
    routes = {
        row["route_id"]: row
        for row in contract["route_universe"]["records"]
    }
    release_start = contract["simulation_clock"]["release_start_ms"]
    release_end = contract["simulation_clock"]["release_end_ms_exclusive"]
    width = profile["departure_stratum_width_slots"]
    for source in contract["source_records"]["records"]:
        subset = [row for row in records if row["source_id"] == source["source_id"]]
        if len(subset) != profile["vehicles_per_source"]:
            raise IndependentDemandOracleError("per-source count is wrong")
        if len({row["depart_step"] for row in subset}) != len(subset):
            raise IndependentDemandOracleError("within-source departure collision")
        destinations = Counter(row["destination_node_id"] for row in subset)
        if sorted(destinations.values()) != [len(subset) // 2, len(subset) // 2]:
            raise IndependentDemandOracleError("OD allocation is not half/half")
        variants: dict[str, Counter[str]] = defaultdict(Counter)
        for row in subset:
            ordinal = row["source_ordinal"]
            lower_step = 600 + ordinal * width
            if not lower_step <= row["depart_step"] < lower_step + width:
                raise IndependentDemandOracleError("departure left its stratum")
            if not release_start <= row["depart_time_ms"] < release_end:
                raise IndependentDemandOracleError("departure left the release interval")
            route = routes[row["initial_route_id"]]
            if (
                route["source_id"] != row["source_id"]
                or route["destination_node_id"] != row["destination_node_id"]
                or route["sink_edge_id"] != row["sink_edge_id"]
                or route["edge_ids"] != row["initial_route_edge_ids"]
            ):
                raise IndependentDemandOracleError("route does not preserve its OD")
            variants[row["destination_node_id"]][row["initial_route_id"]] += 1
        for counts in variants.values():
            if len(counts) != 2 or max(counts.values()) - min(counts.values()) > 1:
                raise IndependentDemandOracleError("route variants are not balanced")


def generate_bundle_from_frozen_bytes(
    profile_id: str,
    seed: int,
    *,
    contract_raw: bytes,
    structural_raw: bytes,
) -> IndependentDemandBundle:
    """Generate one exact frozen bundle from independently verified raw authority."""

    profile_id = _exact_identifier(profile_id, name="profile_id")
    if type(seed) is not int or not 0 <= seed <= MAX_SEED:
        raise IndependentDemandOracleError("seed must be a bounded exact integer")
    expected_golden = GOLDEN_PREIMAGE_SHA256.get((profile_id, seed))
    if expected_golden is None:
        raise IndependentDemandOracleError("profile/seed is not one of the 12 goldens")
    contract = _frozen_contract(contract_raw, structural_raw)
    profiles = {
        row["profile_id"] for row in contract["demand_profiles"]["records"]
    }
    if profile_id not in profiles:
        raise IndependentDemandOracleError("profile is missing from the contract")
    preimage = {
        "behaviour_records": deepcopy(contract["behaviours"]),
        "bundle_schema_version": contract["bundle_contract"]["schema_version"],
        "contract_document_id": contract["document_id"],
        "generator_algorithm_ids": deepcopy(
            contract["bundle_contract"]["generator_algorithm_ids"]
        ),
        "movement_lane_binding_records": deepcopy(
            contract["movement_lane_bindings"]["records"]
        ),
        "planned_vehicle_records": _planned_vehicle_table(
            contract,
            profile_id=profile_id,
            seed=seed,
        ),
        "profile_id": profile_id,
        "road_edge_records": {
            "records": sorted(
                deepcopy(contract["road_edge_records"]["records"]),
                key=lambda row: row["edge_id"],
            ),
            "speed_mps_decimal": contract["road_edge_records"][
                "speed_mps_decimal"
            ],
        },
        "route_records": sorted(
            deepcopy(contract["route_universe"]["records"]),
            key=lambda row: row["route_id"],
        ),
        "seed": seed,
        "source_records": sorted(
            deepcopy(contract["source_records"]["records"]),
            key=lambda row: row["source_order"],
        ),
        "vehicle_type_record": deepcopy(contract["vehicle_type_record"]),
    }
    if set(preimage) != set(PREIMAGE_FIELDS):
        raise IndependentDemandOracleError("preimage keys are not complete")
    preimage_bytes = canonical_json_bytes(preimage)
    preimage_digest = hashlib.sha256(preimage_bytes).hexdigest()
    if preimage_digest != expected_golden:
        raise IndependentDemandOracleError("independent preimage misses its golden")
    artifact_payload = dict(preimage)
    artifact_payload[BUNDLE_DIGEST_FIELD] = preimage_digest
    artifact_bytes = canonical_json_bytes(artifact_payload)
    return IndependentDemandBundle(
        profile_id=profile_id,
        seed=seed,
        preimage_bytes=preimage_bytes,
        demand_route_bundle_sha256=preimage_digest,
        artifact_bytes=artifact_bytes,
        artifact_sha256=hashlib.sha256(artifact_bytes).hexdigest(),
    )


def generate_bundle(profile_id: str, seed: int) -> IndependentDemandBundle:
    """Read only the two repository-frozen authorities and generate a bundle."""

    try:
        contract_raw = CONTRACT_PATH.read_bytes()
        structural_raw = STRUCTURAL_PATH.read_bytes()
    except OSError as error:
        raise IndependentDemandOracleError("frozen authority files are unavailable") from error
    return generate_bundle_from_frozen_bytes(
        profile_id,
        seed,
        contract_raw=contract_raw,
        structural_raw=structural_raw,
    )


__all__ = (
    "IndependentDemandBundle",
    "IndependentDemandOracleError",
    "counter_digest",
    "counter_u64",
    "generate_bundle",
    "generate_bundle_from_frozen_bytes",
)

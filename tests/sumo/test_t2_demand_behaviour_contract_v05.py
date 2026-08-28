from __future__ import annotations

import hashlib
import heapq
import json
from collections import defaultdict
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest


ROOT = Path(__file__).resolve().parents[2]
CONTRACT_PATH = (
    ROOT / "configs" / "physics" / "t2_demand_behaviour_contract_v0.5.yaml"
)
TEST_PATH = Path(__file__).resolve()
AUTHORIZED_PROFILE_SEEDS = (
    ("NOMINAL", 26082701),
    ("NOMINAL", 26082702),
    ("NOMINAL", 26082811),
    ("NOMINAL", 26082812),
    ("NOMINAL", 26082813),
    ("NOMINAL", 26082814),
    ("NOMINAL", 26082815),
    ("HIGH", 26082811),
    ("HIGH", 26082812),
    ("HIGH", 26082813),
    ("HIGH", 26082814),
    ("HIGH", 26082815),
)
EXPECTED_GENERATOR_ALGORITHM_IDS = {
    "counter": "T2-SHA256-COUNTER-v1",
    "departure": "T2-STRATIFIED-DEPARTURE-v1",
    "od": "T2-HASH-RANK-BALANCED-OD-v1",
    "initial_route": "T2-HASH-RANK-VARIANT-v1",
}
FROZEN_SERVER_ENVIRONMENTS = [
    "frozen_server_sumo_1_25_reference",
    "frozen_server_sumo_1_18_compatibility",
]
EXPECTED_DB_SV01_ASSUMPTION = (
    "frozen_route_XML_native_load_and_scoped_official_TraCI_readback_are_exact"
)
EXPECTED_DB_SV01_OBSERVATION_CONTRACT = {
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
STRUCTURAL_CONTRACT_PATH = (
    ROOT / "configs" / "physics" / "t2_sumo_structural_contract.yaml"
)

def _strict_yaml_load(text: str) -> dict[str, Any]:
    try:
        from ruamel.yaml import YAML
    except ImportError:
        import yaml

        class UniqueKeyLoader(yaml.SafeLoader):
            pass

        def construct_mapping(loader, node, deep=False):
            mapping = {}
            for key_node, value_node in node.value:
                key = loader.construct_object(key_node, deep=deep)
                if key in mapping:
                    raise ValueError(f"duplicate YAML key: {key!r}")
                mapping[key] = loader.construct_object(value_node, deep=deep)
            return mapping

        UniqueKeyLoader.add_constructor(
            yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
            construct_mapping,
        )
        loaded = yaml.load(text, Loader=UniqueKeyLoader)
    else:
        loader = YAML(typ="safe")
        loader.allow_duplicate_keys = False
        loaded = loader.load(text)
    assert isinstance(loaded, dict)
    return loaded


def _raw_contract() -> bytes:
    payload = CONTRACT_PATH.read_bytes()
    assert not payload.startswith(b"\xef\xbb\xbf")
    assert b"\r" not in payload
    assert payload.endswith(b"\n")
    return payload


@pytest.fixture(scope="module")
def contract() -> dict[str, Any]:
    return _strict_yaml_load(_raw_contract().decode("utf-8"))


@pytest.fixture(scope="module")
def structural_contract() -> dict[str, Any]:
    payload = STRUCTURAL_CONTRACT_PATH.read_bytes()
    assert not payload.startswith(bytes((0xEF, 0xBB, 0xBF)))
    assert bytes((13,)) not in payload
    return _strict_yaml_load(payload.decode("utf-8"))

def _canonical_json(value: Any) -> bytes:
    text = json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return (text + "\n").encode("utf-8")


def _counter_digest(
    purpose: str,
    seed: int,
    profile_id: str,
    source_id: str,
    ordinal: int,
) -> bytes:
    message = "|".join(
        ("T2DB05", purpose, str(seed), profile_id, source_id, str(ordinal))
    )
    return hashlib.sha256(message.encode("ascii")).digest()


def _counter_u64(
    purpose: str,
    seed: int,
    profile_id: str,
    source_id: str,
    ordinal: int,
) -> int:
    digest = _counter_digest(purpose, seed, profile_id, source_id, ordinal)
    return int.from_bytes(digest[:8], "big", signed=False)


def _records_by_id(records: list[dict[str, Any]], key: str) -> dict[str, dict[str, Any]]:
    return {record[key]: record for record in records}


def _derive_blocked_movements(
    data: dict[str, Any],
    structural_data: dict[str, Any],
    severity_id: str,
) -> tuple[str, ...]:
    if severity_id == "NO_EVENT":
        return ()
    severity = data["behaviours"]["B1"]["severity_specific_route_map"][
        severity_id
    ]
    impaired_lanes = set(severity["impaired_lane_ids"])
    authoritative = structural_data["lane_movement_binding"][
        "movement_records"
    ]
    return tuple(
        movement["movement_id"]
        for movement in authoritative
        if movement["from_lane"] in impaired_lanes
        or movement["to_lane"] in impaired_lanes
    )


def _planned_vehicles(
    data: dict[str, Any],
    profile_id: str,
    seed: int,
) -> list[dict[str, Any]]:
    profiles = _records_by_id(data["demand_profiles"]["records"], "profile_id")
    profile = profiles[profile_id]
    routes = _records_by_id(data["route_universe"]["records"], "route_id")
    route_mapping = {
        (row["source_id"], row["destination_node_id"]): row
        for row in data["od_and_initial_route_assignment"]["mapping"]
    }
    records: list[dict[str, Any]] = []
    count = profile["vehicles_per_source"]
    width = profile["departure_stratum_width_slots"]

    for source in data["source_records"]["records"]:
        source_id = source["source_id"]
        ordinals = list(range(count))
        od_ranked = sorted(
            ordinals,
            key=lambda ordinal: (
                _counter_digest("OD_RANK", seed, profile_id, source_id, ordinal),
                ordinal,
            ),
        )
        same_ordinals = set(od_ranked[: count // 2])
        destination_for: dict[int, str] = {}
        for ordinal in ordinals:
            if ordinal in same_ordinals:
                destination = source["same_corridor_destination_node_id"]
            else:
                destination = source["cross_corridor_destination_node_id"]
            destination_for[ordinal] = destination

        route_for: dict[int, str] = {}
        for destination in sorted(set(destination_for.values())):
            group = [
                ordinal
                for ordinal in ordinals
                if destination_for[ordinal] == destination
            ]
            route_ranked = sorted(
                group,
                key=lambda ordinal: (
                    _counter_digest(
                        "ROUTE_RANK",
                        seed,
                        profile_id,
                        source_id,
                        ordinal,
                    ),
                    ordinal,
                ),
            )
            mapping = route_mapping[(source_id, destination)]
            for rank, ordinal in enumerate(route_ranked):
                route_for[ordinal] = mapping[f"variant_{rank % 2}"]

        for ordinal in ordinals:
            offset = (
                _counter_u64(
                    "DEPART_SLOT",
                    seed,
                    profile_id,
                    source_id,
                    ordinal,
                )
                % width
            )
            depart_step = 600 + ordinal * width + offset
            depart_time_ms = depart_step * 500
            destination = destination_for[ordinal]
            route = routes[route_for[ordinal]]
            records.append(
                {
                    "vehicle_id": (
                        f"veh_{source['source_code']}_{ordinal:04d}"
                    ),
                    "source_id": source_id,
                    "source_order": source["source_order"],
                    "source_ordinal": ordinal,
                    "origin_node_id": source["origin_node_id"],
                    "source_edge_id": source["source_edge_id"],
                    "destination_node_id": destination,
                    "sink_edge_id": route["sink_edge_id"],
                    "od_id": (
                        f"{source['origin_node_id']}_TO_{destination}"
                    ),
                    "vehicle_type_id": data["vehicle_type_record"]["type_id"],
                    "depart_step": depart_step,
                    "depart_time_ms": depart_time_ms,
                    "depart_time_seconds_decimal": (
                        f"{depart_time_ms // 1000}."
                        f"{(depart_time_ms % 1000) // 100}"
                    ),
                    "departLane": "best",
                    "departPos": "base",
                    "departSpeed": "max",
                    "arrivalLane": "current",
                    "arrivalPos": "max",
                    "arrivalSpeed": "current",
                    "initial_route_id": route["route_id"],
                    "initial_route_edge_ids": list(route["edge_ids"]),
                }
            )
    return sorted(
        records,
        key=lambda row: (
            row["depart_step"],
            row["source_order"],
            row["source_ordinal"],
        ),
    )


def _bundle_preimage(
    data: dict[str, Any],
    profile_id: str,
    seed: int,
) -> dict[str, Any]:
    return {
        "bundle_schema_version": data["bundle_contract"]["schema_version"],
        "contract_document_id": data["document_id"],
        "generator_algorithm_ids": data["bundle_contract"][
            "generator_algorithm_ids"
        ],
        "seed": seed,
        "profile_id": profile_id,
        "vehicle_type_record": data["vehicle_type_record"],
        "source_records": sorted(
            data["source_records"]["records"],
            key=lambda row: row["source_order"],
        ),
        "road_edge_records": {
            "speed_mps_decimal": data["road_edge_records"][
                "speed_mps_decimal"
            ],
            "records": sorted(
                data["road_edge_records"]["records"],
                key=lambda row: row["edge_id"],
            ),
        },
        "movement_lane_binding_records": data["movement_lane_bindings"][
            "records"
        ],
        "route_records": sorted(
            data["route_universe"]["records"],
            key=lambda row: row["route_id"],
        ),
        "planned_vehicle_records": _planned_vehicles(
            data,
            profile_id,
            seed,
        ),
        "behaviour_records": data["behaviours"],
    }


def _bundle_sha256(
    data: dict[str, Any],
    profile_id: str,
    seed: int,
) -> str:
    return hashlib.sha256(
        _canonical_json(_bundle_preimage(data, profile_id, seed))
    ).hexdigest()


def _round_half_even_ratio(numerator: int, denominator: int) -> int:
    quotient, remainder = divmod(numerator, denominator)
    doubled = 2 * remainder
    if doubled < denominator:
        return quotient
    if doubled > denominator:
        return quotient + 1
    return quotient + (quotient % 2)


def _simple_paths(
    edges: list[dict[str, Any]],
    origin: str,
    destination: str,
) -> set[tuple[str, ...]]:
    adjacency: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for edge in edges:
        adjacency[edge["from_node"]].append(edge)
    result: set[tuple[str, ...]] = set()

    def visit(
        node: str,
        visited_nodes: frozenset[str],
        path: tuple[str, ...],
    ) -> None:
        if node == destination:
            result.add(path)
            return
        for edge in sorted(adjacency[node], key=lambda row: row["edge_id"]):
            next_node = edge["to_node"]
            if next_node in visited_nodes:
                continue
            visit(
                next_node,
                visited_nodes | {next_node},
                path + (edge["edge_id"],),
            )

    visit(origin, frozenset({origin}), ())
    return result


def _dijkstra_route(
    data: dict[str, Any],
    source_edge: str,
    sink_edge: str,
    weights: dict[str, int],
    blocked_movements: frozenset[str] = frozenset(),
) -> tuple[str, ...]:
    adjacency: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for movement in data["movement_lane_bindings"]["records"]:
        movement_id = movement["movement_id"]
        if movement_id in blocked_movements:
            continue
        from_edge = movement["from_lane"].rsplit("_", 1)[0]
        to_edge = movement["to_lane"].rsplit("_", 1)[0]
        adjacency[from_edge].append((to_edge, movement_id))
    queue = [(weights[source_edge], (source_edge,), source_edge)]
    settled: set[str] = set()
    while queue:
        cost, path, edge_id = heapq.heappop(queue)
        if edge_id in settled:
            continue
        settled.add(edge_id)
        if edge_id == sink_edge:
            frozen = {
                tuple(row["edge_ids"])
                for row in data["route_universe"]["records"]
            }
            assert path in frozen
            return path
        for next_edge, _movement_id in sorted(adjacency[edge_id]):
            if next_edge in path:
                continue
            heapq.heappush(
                queue,
                (cost + weights[next_edge], path + (next_edge,), next_edge),
            )
    raise AssertionError("frozen OD became unreachable")


def _route_compatible(
    route: dict[str, Any],
    blocked_movements: frozenset[str],
) -> bool:
    route_movements = {
        row["movement_id"] for row in route["movement_records"]
    }
    return route_movements.isdisjoint(blocked_movements)


def _derived_event_lane_requirements(
    route: dict[str, Any],
) -> list[str]:
    if "u_c" not in route["edge_ids"]:
        return []
    event_index = route["edge_ids"].index("u_c")
    entry = route["movement_records"][event_index - 1]
    exit_movement = route["movement_records"][event_index]
    assert entry["to_lane"].rsplit("_", 1)[0] == "u_c"
    assert exit_movement["from_lane"].rsplit("_", 1)[0] == "u_c"
    return [entry["to_lane"], exit_movement["from_lane"]]


def _pair_identity_bytes(
    bundle: dict[str, Any],
    behaviour_id: str,
    profile_id: str,
    seed: int,
) -> bytes:
    return _canonical_json(
        {
            "demand_route_bundle_preimage": bundle,
            "selected_behaviour_id": behaviour_id,
            "demand_profile_id": profile_id,
            "seed": seed,
            "tls_plan_id": "OFFSET_0",
            "severity_id": "PARTIAL_ONE_OF_TWO_LANES",
            "latent_event_schedule": {
                "onset_ms": 1500000,
                "impairment_end_ms": 2400000,
                "recovery_end_ms": 3000000,
            },
            "initial_state_record": {
                "simulation_time_ms": 0,
                "registered_vehicle_ids": [],
                "lane_baseline_state_sha256": "a" * 64,
                "tls_initial_state_sha256": "b" * 64,
            },
        }
    )


def _assert_no_float(value: Any) -> None:
    assert not isinstance(value, float)
    if isinstance(value, dict):
        for item in value.values():
            _assert_no_float(item)
    elif isinstance(value, list):
        for item in value:
            _assert_no_float(item)


def test_contract_is_strict_utf8_lf_typed_and_self_hashed(
    contract: dict[str, Any],
) -> None:
    assert contract["schema_version"] == "0.5.0-DRAFT-NOT-RUN"
    assert contract["status"] == "DRAFT_NOT_RUN"
    assert contract["authority"]["execution_status"] == "NOT_RUN"
    assert contract["domain_scope"]["network_meaning"] == (
        "road_transportation_network_only"
    )
    _assert_no_float(contract)
    payload = deepcopy(contract)
    expected = payload.pop("contract_payload_sha256")
    actual = hashlib.sha256(_canonical_json(payload)).hexdigest()
    assert expected == actual
    assert max(map(len, _raw_contract().decode("utf-8").splitlines())) <= 100


def test_strict_loader_rejects_duplicate_keys() -> None:
    with pytest.raises(Exception):
        _strict_yaml_load("schema_version: one\nschema_version: two\n")


def test_traffic_execution_is_server_only_and_local_is_pure(
    contract: dict[str, Any],
) -> None:
    policy = contract["authority"]["execution_location_policy"]
    assert policy["owner_constraint"] == (
        "all_road_traffic_experiments_execute_on_servers_only"
    )
    assert policy["local_allowed_operations"] == [
        "pure_reference_tests",
        "XML_parse_without_traffic_step",
        "netconvert_without_traffic_step",
    ]
    assert policy["local_simulationStep_calls"] == "FORBIDDEN"
    assert policy["local_SUMO_traffic_runs"] == "FORBIDDEN"
    assert policy["server_only_operations"] == [
        "SV_micro_gates",
        "DB_SV_micro_gates",
        "smoke_runs",
        "campaign_runs",
    ]
    assert policy["frozen_server_environments"] == FROZEN_SERVER_ENVIRONMENTS
    required = contract["reference_implementation"]["required_before_smoke"]
    assert required == [
        "implement_generator_from_this_contract",
        "freeze_generator_source_bytes_sha256",
        "pass_T2_TLS_SV01_server_only_in_both_frozen_server_environments",
        "pass_all_SV_and_DB_SV_server_only_in_both_frozen_server_environments",
    ]


def test_reference_source_bytes_are_frozen(contract: dict[str, Any]) -> None:
    actual = hashlib.sha256(TEST_PATH.read_bytes()).hexdigest()
    assert contract["reference_implementation"]["source_bytes_sha256"] == actual
    assert contract["reference_implementation"]["campaign_generator_status"] == (
        "NOT_IMPLEMENTED"
    )


@pytest.mark.parametrize(
    ("profile_id", "expected_per_source", "expected_total", "width"),
    (
        ("NOMINAL", 750, 1500, 8),
        ("HIGH", 1000, 2000, 6),
    ),
)
def test_exact_counts_departure_grid_ids_and_interval(
    contract: dict[str, Any],
    profile_id: str,
    expected_per_source: int,
    expected_total: int,
    width: int,
) -> None:
    records = _planned_vehicles(contract, profile_id, 26082811)
    assert len(records) == expected_total
    assert len({row["vehicle_id"] for row in records}) == expected_total
    for source_id in ("UPPER", "LOWER"):
        source_rows = [row for row in records if row["source_id"] == source_id]
        assert len(source_rows) == expected_per_source
        steps = [row["depart_step"] for row in source_rows]
        assert len(set(steps)) == expected_per_source
        assert all(600 <= step < 6600 for step in steps)
        for row in source_rows:
            ordinal = row["source_ordinal"]
            assert 600 + ordinal * width <= row["depart_step"]
            assert row["depart_step"] < 600 + (ordinal + 1) * width
            assert row["depart_time_ms"] % 500 == 0
    assert records == sorted(
        records,
        key=lambda row: (
            row["depart_step"],
            row["source_order"],
            row["source_ordinal"],
        ),
    )


@pytest.mark.parametrize("profile_id", ("NOMINAL", "HIGH"))
def test_exact_od_balance_route_share_and_od_preservation(
    contract: dict[str, Any],
    profile_id: str,
) -> None:
    records = _planned_vehicles(contract, profile_id, 26082812)
    routes = _records_by_id(contract["route_universe"]["records"], "route_id")
    per_source = len(records) // 2
    for source_id in ("UPPER", "LOWER"):
        source_rows = [row for row in records if row["source_id"] == source_id]
        destinations = defaultdict(list)
        for row in source_rows:
            destinations[row["destination_node_id"]].append(row)
            route = routes[row["initial_route_id"]]
            assert route["destination_node_id"] == row["destination_node_id"]
            assert route["source_id"] == row["source_id"]
            assert route["sink_edge_id"] == row["sink_edge_id"]
            assert route["edge_ids"] == row["initial_route_edge_ids"]
        assert sorted(map(len, destinations.values())) == [
            per_source // 2,
            per_source // 2,
        ]
        for group in destinations.values():
            counts = defaultdict(int)
            for row in group:
                counts[row["initial_route_id"]] += 1
            assert len(counts) == 2
            assert max(counts.values()) - min(counts.values()) <= 1


def test_generator_algorithm_ids_are_exact_and_bundle_reads_mapping(
    contract: dict[str, Any],
) -> None:
    frozen = contract["bundle_contract"]["generator_algorithm_ids"]
    assert frozen == EXPECTED_GENERATOR_ALGORITHM_IDS
    assert frozen["counter"] == contract["hash_counter"]["algorithm_id"]
    preimage = _bundle_preimage(contract, "NOMINAL", 26082701)
    assert preimage["generator_algorithm_ids"] == frozen

    sentinel = deepcopy(contract)
    sentinel["bundle_contract"]["generator_algorithm_ids"]["counter"] = (
        "SENTINEL-MUST-FLOW-FROM-CONTRACT"
    )
    sentinel_preimage = _bundle_preimage(sentinel, "NOMINAL", 26082701)
    assert sentinel_preimage["generator_algorithm_ids"] == sentinel[
        "bundle_contract"
    ]["generator_algorithm_ids"]


def test_planned_sink_edge_is_derived_from_selected_route_record(
    contract: dict[str, Any],
) -> None:
    sentinel = deepcopy(contract)
    for route in sentinel["route_universe"]["records"]:
        route["sink_edge_id"] = f"SINK_FROM_{route['route_id']}"
    routes = _records_by_id(sentinel["route_universe"]["records"], "route_id")
    records = _planned_vehicles(sentinel, "NOMINAL", 26082701)
    assert all(
        row["sink_edge_id"] == routes[row["initial_route_id"]]["sink_edge_id"]
        for row in records
    )


def test_v05_movement_lane_records_cross_bind_exact_v04_authority(
    contract: dict[str, Any],
    structural_contract: dict[str, Any],
) -> None:
    authority = contract["movement_lane_bindings"]
    structural_bytes = STRUCTURAL_CONTRACT_PATH.read_bytes()
    assert hashlib.sha256(structural_bytes).hexdigest() == (
        authority["authority_content_sha256"]
    )
    v04_records = structural_contract["lane_movement_binding"][
        "movement_records"
    ]
    v05_records = authority["records"]
    assert v05_records == v04_records
    assert _canonical_json(v05_records) == _canonical_json(v04_records)
    assert len(v05_records) == 12


def test_all_and_only_eight_loop_free_routes_have_exact_lane_movements(
    contract: dict[str, Any],
) -> None:
    edges = contract["road_edge_records"]["records"]
    routes = contract["route_universe"]["records"]
    bindings = _records_by_id(
        contract["movement_lane_bindings"]["records"],
        "movement_id",
    )
    assert len(routes) == 8
    assert len({row["route_id"] for row in routes}) == 8
    by_od: dict[tuple[str, str], set[tuple[str, ...]]] = defaultdict(set)
    source_origin = {"UPPER": "U0", "LOWER": "L0"}
    for route in routes:
        assert len(route["edge_ids"]) == len(set(route["edge_ids"]))
        assert len(route["node_ids"]) == len(set(route["node_ids"]))
        movement_records = route["movement_records"]
        assert len(movement_records) == len(route["edge_ids"]) - 1
        for index, movement in enumerate(movement_records):
            assert movement == bindings[movement["movement_id"]]
            assert movement["from_lane"].rsplit("_", 1)[0] == (
                route["edge_ids"][index]
            )
            assert movement["to_lane"].rsplit("_", 1)[0] == (
                route["edge_ids"][index + 1]
            )
        requirements = _derived_event_lane_requirements(route)
        assert route["ordered_event_lane_requirements"] == requirements
        transition = route["event_edge_internal_lane_change"]
        if requirements:
            assert transition == {
                "required": requirements[0] != requirements[1],
                "from_lane": requirements[0],
                "to_lane": requirements[1],
            }
        else:
            assert transition == {
                "required": False,
                "from_lane": None,
                "to_lane": None,
            }
        key = (
            source_origin[route["source_id"]],
            route["destination_node_id"],
        )
        by_od[key].add(tuple(route["edge_ids"]))
    for od, frozen_paths in by_od.items():
        assert frozen_paths == _simple_paths(edges, *od)
        assert len(frozen_paths) == 2
    route_ids = {row["route_id"] for row in routes}
    assert {"UU_VIA_LOWER", "LL_VIA_UPPER"} <= route_ids
    by_id = _records_by_id(routes, "route_id")
    assert by_id["LU_VIA_X1"]["ordered_event_lane_requirements"] == [
        "u_c_0",
        "u_c_1",
    ]
    assert by_id["UL_VIA_X2"]["ordered_event_lane_requirements"] == [
        "u_c_1",
        "u_c_0",
    ]

def test_generation_is_deterministic_and_seed_separated(
    contract: dict[str, Any],
) -> None:
    first = _bundle_preimage(contract, "NOMINAL", 26082701)
    repeat = _bundle_preimage(contract, "NOMINAL", 26082701)
    second = _bundle_preimage(contract, "NOMINAL", 26082702)
    assert _canonical_json(first) == _canonical_json(repeat)
    assert _canonical_json(first) != _canonical_json(second)
    assert _bundle_sha256(contract, "NOMINAL", 26082701) != (
        _bundle_sha256(contract, "NOMINAL", 26082702)
    )


def test_bundle_embeds_complete_records_and_matches_golden_digests(
    contract: dict[str, Any],
) -> None:
    golden = {
        (row["profile_id"], row["seed"]): row["demand_route_bundle_sha256"]
        for row in contract["bundle_contract"]["golden_bundle_digests"]
    }
    assert set(golden) == set(AUTHORIZED_PROFILE_SEEDS)
    for profile_id, seed in AUTHORIZED_PROFILE_SEEDS:
        preimage = _bundle_preimage(contract, profile_id, seed)
        assert list(preimage) == contract["bundle_contract"]["preimage_exact_keys"]
        expected_count = 1500 if profile_id == "NOMINAL" else 2000
        assert len(preimage["planned_vehicle_records"]) == expected_count
        assert len(preimage["route_records"]) == 8
        assert set(preimage["behaviour_records"]) == {"common", "B0", "B1", "B2"}
        assert golden[(profile_id, seed)] == _bundle_sha256(
            contract,
            profile_id,
            seed,
        )


def test_pair_identity_is_arm_independent_and_mutation_sensitive(
    contract: dict[str, Any],
) -> None:
    bundle = _bundle_preimage(contract, "NOMINAL", 26082701)
    event_bytes = _pair_identity_bytes(bundle, "B1", "NOMINAL", 26082701)
    no_event_bytes = _pair_identity_bytes(bundle, "B1", "NOMINAL", 26082701)
    assert event_bytes == no_event_bytes
    mutated = deepcopy(bundle)
    mutated["planned_vehicle_records"][0]["depart_time_ms"] += 500
    assert _pair_identity_bytes(mutated, "B1", "NOMINAL", 26082701) != event_bytes
    pair = contract["paired_arm_identity"]
    assert pair["arm_id_in_identity_preimage"] is False
    assert pair["only_exogenous_pair_difference"] == "event_adapter_arm"


def test_tls_active_program_gate_is_server_only_not_run_and_pre_step(
    contract: dict[str, Any],
    structural_contract: dict[str, Any],
) -> None:
    pair = contract["paired_arm_identity"]
    assert pair["initial_state_record_exact_keys"] == [
        "simulation_time_ms",
        "registered_vehicle_ids",
        "lane_baseline_state_sha256",
        "tls_initial_state_sha256",
    ]
    gate = pair["tls_active_program_hard_gate"]
    assert gate["gate_id"] == "T2-TLS-SV01"
    assert gate["status"] == "NOT_RUN"
    assert gate["execution_location"] == "SERVER_ONLY"
    assert gate["environments"] == FROZEN_SERVER_ENVIRONMENTS
    assert gate["required_before_first_simulation_step"] is True

    compiled = gate["compiled_tls_plan_file"]
    structural_plan_ids = [
        row["plan_id"] for row in structural_contract["tls_contract"]["plans"]
    ]
    assert compiled["required_program_ids"] == structural_plan_ids
    assert compiled["required_program_ids"] == [
        "OFFSET_0",
        "OFFSET_STAGGERED",
    ]
    assert compiled["contains_both_required_programs"] is True
    assert compiled["complete_plan_bytes_retained"] is True
    assert compiled["complete_plan_bytes_pair_byte_identical"] is True

    active = gate["active_program_initialization"]
    assert active["default_active_program_assumption"] == "FORBIDDEN"
    assert active["explicit_program_setup_for_each_controlled_tls"] is True
    assert active["setup_receipt_required"] is True
    assert active["active_program_readback_receipt_required"] is True
    assert gate["paired_exact_match_required"] == [
        "complete_tls_plan_bytes",
        "active_program_setup_receipts",
        "active_program_readback_receipts",
        "initial_tls_state",
    ]
    assert gate["failure_action"] == (
        "PAIR_HARD_FAILURE_BEFORE_FIRST_SIMULATION_STEP"
    )


def test_B1_maps_are_severity_specific_complete_and_destination_preserving(
    contract: dict[str, Any],
) -> None:
    routes = _records_by_id(contract["route_universe"]["records"], "route_id")
    maps = contract["behaviours"]["B1"]["severity_specific_route_map"]
    partial = maps["PARTIAL_ONE_OF_TWO_LANES"]["entries"]
    full = maps["FULL_TWO_OF_TWO_LANES"]["entries"]
    assert {row["initial_route_id"] for row in partial} == {
        route_id
        for route_id, route in routes.items()
        if "u_c_1" in route["ordered_event_lane_requirements"]
    }
    assert {row["initial_route_id"] for row in full} == {
        route_id
        for route_id, route in routes.items()
        if route["ordered_event_lane_requirements"]
    }
    assert len(partial) == 3
    assert len(full) == 4
    assert {
        (row["initial_route_id"], row["target_route_id"])
        for row in partial
    } == {
        ("UU_DIRECT", "UU_VIA_LOWER"),
        ("UL_VIA_X2", "UL_VIA_X1"),
        ("LU_VIA_X1", "LU_VIA_X2"),
    }
    for row in full:
        old = routes[row["initial_route_id"]]
        new = routes[row["target_route_id"]]
        assert old["source_id"] == new["source_id"]
        assert old["destination_node_id"] == new["destination_node_id"]
        assert old["sink_edge_id"] == new["sink_edge_id"]
        assert new["ordered_event_lane_requirements"] == []
    b1 = contract["behaviours"]["B1"]
    assert b1["issue_time_ms"] - b1["information_cutoff_ms"] == 60000
    assert "setRoute" in " ".join(b1["active_issue_call_order"])
    assert "getRoute" in " ".join(b1["active_issue_call_order"])


def test_exact_route_compatibility_truth_table_for_all_severities(
    contract: dict[str, Any],
    structural_contract: dict[str, Any],
) -> None:
    routes = _records_by_id(contract["route_universe"]["records"], "route_id")
    expected = {
        "LL_DIRECT": (True, True, True),
        "LL_VIA_UPPER": (True, True, False),
        "LU_VIA_X1": (True, False, False),
        "LU_VIA_X2": (True, True, True),
        "UL_VIA_X1": (True, True, True),
        "UL_VIA_X2": (True, False, False),
        "UU_DIRECT": (True, False, False),
        "UU_VIA_LOWER": (True, True, True),
    }
    severities = (
        "NO_EVENT",
        "PARTIAL_ONE_OF_TWO_LANES",
        "FULL_TWO_OF_TWO_LANES",
    )
    derived = {
        severity: _derive_blocked_movements(
            contract,
            structural_contract,
            severity,
        )
        for severity in severities
    }
    availability = contract["behaviours"]["B2"]["delayed_availability"]
    assert list(derived["PARTIAL_ONE_OF_TWO_LANES"]) == (
        availability["partial_unavailable_movements"]
    )
    assert list(derived["FULL_TWO_OF_TWO_LANES"]) == (
        availability["full_unavailable_movements"]
    )
    assert list(derived["NO_EVENT"]) == (
        availability["no_event_unavailable_movements"]
    )
    assert availability["movement_lane_source"] == (
        "v0.4_exact_lane_movement_binding_records"
    )
    assert "from_lane" in availability["derivation_rule"]
    assert "to_lane" in availability["derivation_rule"]
    assert "exact from_lane or to_lane" in availability["unavailable_rule"]
    assert "Never block u_c as a whole edge" in availability["unavailable_rule"]
    assert "never revokes" in availability["grandfathered_vehicle_exit_scope"]
    for route_id, truth in expected.items():
        observed = tuple(
            _route_compatible(routes[route_id], frozenset(derived[severity]))
            for severity in severities
        )
        assert observed == truth

def test_B2_windows_have_exact_lag_and_no_future_leakage(
    contract: dict[str, Any],
) -> None:
    b2 = contract["behaviours"]["B2"]
    samples = range(
        b2["sample_times_ms"]["first"],
        b2["sample_times_ms"]["last"] + 1,
        b2["sample_period_ms"],
    )
    used_samples: list[int] = []
    for update_time in b2["update_times_ms"]:
        window = [
            sample
            for sample in samples
            if update_time - 120000 <= sample < update_time - 60000
        ]
        assert len(window) == 12
        assert max(window) < update_time - b2["observation_lag_ms"]
        used_samples.extend(window)
    assert len(used_samples) == len(set(used_samples)) == 60
    common = contract["behaviours"]["common"]
    assert common["hidden_future_clearance_or_future_SPaT"] == "FORBIDDEN"
    assert b2["adaptation_step_count"] == len(b2["update_times_ms"]) == 5


def test_same_time_execution_order_closes_1500_and_1560_ambiguity(
    contract: dict[str, Any],
) -> None:
    common = contract["behaviours"]["common"]
    assert common["per_step_execution_order"] == [
        "outer_loop_simulationStep_to_time_t",
        "getTime_and_flush_exact_time_t_receipt",
        "refresh_and_flush_departed_arrived_active_integer_vehicle_ledger_for_t",
        "on_5s_grid_read_and_flush_last_step_edge_samples_for_[t-500,t]",
        "at_1500000_execute_event_setters_then_flush_availability_receipt",
        "at_B1_or_B2_epoch_consume_only_already_flushed_evidence_then_decide",
        "complete_all_receipts_before_next_simulationStep",
    ]
    assert common["time_1500000_sample_semantics"] == (
        "completed_pre_event_interval_[1499500,1500000]"
    )
    assert "never classified deferred" in (
        common["time_1560000_departure_semantics"]
    )
    b2 = contract["behaviours"]["B2"]
    assert b2["last_step_interval_equation"] == (
        "[sample_time-500,sample_time]"
    )
    assert b2["event_boundary_order"] == (
        "sample_at_1500000_before_any_event_setter"
    )
    assert contract["behaviours"]["B1"]["active_issue_call_order"][0] == (
        "consume_global_exact_time_receipt_for_1560000"
    )


def test_integer_travel_time_EWMA_and_movement_resolved_dijkstra(
    contract: dict[str, Any],
) -> None:
    edge_lengths = {
        row["edge_id"]: row["length_m"]
        for row in contract["road_edge_records"]["records"]
    }
    weights = {
        edge_id: _round_half_even_ratio(
            length_m * 1_000_000 * 1_000_000,
            13_890_000,
        )
        for edge_id, length_m in edge_lengths.items()
    }
    assert all(isinstance(value, int) and value > 0 for value in weights.values())
    observation = {
        edge_id: value + 1_000_000 for edge_id, value in weights.items()
    }
    current = dict(weights)
    for _ in range(5):
        current = {
            edge_id: _round_half_even_ratio(
                current[edge_id] + observation[edge_id],
                2,
            )
            for edge_id in sorted(current)
        }
    assert all(weights[edge_id] < current[edge_id] for edge_id in weights)
    assert _dijkstra_route(contract, "u_w", "u_e", weights) == (
        "u_w",
        "u_c",
        "u_e",
    )


def test_all_OD_severity_adversarial_weight_dijkstra_properties(
    contract: dict[str, Any],
    structural_contract: dict[str, Any],
) -> None:
    edge_ids = [
        row["edge_id"] for row in contract["road_edge_records"]["records"]
    ]
    routes = contract["route_universe"]["records"]
    source_edges = {
        row["source_id"]: row["source_edge_id"]
        for row in contract["source_records"]["records"]
    }
    weight_sets = []
    weight_sets.append({edge_id: 1 for edge_id in edge_ids})
    weight_sets.append(
        {
            edge_id: (index + 1) * 101
            for index, edge_id in enumerate(sorted(edge_ids))
        }
    )
    for expensive_edge in (
        "l_c",
        "u_c",
        "x1_down",
        "x1_up",
        "x2_down",
        "x2_up",
    ):
        weights = {edge_id: 17 for edge_id in edge_ids}
        weights[expensive_edge] = 1_000_000_000
        weight_sets.append(weights)

    od_groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for route in routes:
        key = (source_edges[route["source_id"]], route["sink_edge_id"])
        od_groups[key].append(route)
    assert len(od_groups) == 4
    assert all(len(group) == 2 for group in od_groups.values())

    blocked_sets = {
        severity: frozenset(
            _derive_blocked_movements(
                contract,
                structural_contract,
                severity,
            )
        )
        for severity in (
            "NO_EVENT",
            "PARTIAL_ONE_OF_TWO_LANES",
            "FULL_TWO_OF_TWO_LANES",
        )
    }
    for blocked in blocked_sets.values():
        for weights in weight_sets:
            for (source_edge, sink_edge), candidates in od_groups.items():
                compatible = [
                    route
                    for route in candidates
                    if _route_compatible(route, blocked)
                ]
                assert compatible
                expected = min(
                    compatible,
                    key=lambda route: (
                        sum(weights[edge] for edge in route["edge_ids"]),
                        tuple(route["edge_ids"]),
                    ),
                )
                observed = _dijkstra_route(
                    contract,
                    source_edge,
                    sink_edge,
                    weights,
                    blocked,
                )
                assert observed == tuple(expected["edge_ids"])

    l_c_high = {edge_id: 1 for edge_id in edge_ids}
    l_c_high["l_c"] = 1_000_000_000
    assert _dijkstra_route(
        contract,
        "l_w",
        "u_e",
        l_c_high,
        blocked_sets["PARTIAL_ONE_OF_TWO_LANES"],
    ) == ("l_w", "l_c", "x2_up", "u_e")
    assert _dijkstra_route(
        contract,
        "l_w",
        "u_e",
        l_c_high,
        blocked_sets["NO_EVENT"],
    ) == ("l_w", "x1_up", "u_c", "u_e")


def test_B0_route_mutation_is_zero_and_pending_API_is_not_assumed(
    contract: dict[str, Any],
) -> None:
    behaviours = contract["behaviours"]
    assert behaviours["B0"]["postlaunch_route_mutator_calls"] == 0
    assert behaviours["common"]["concrete_future_vehicle_TraCI_mutation"] == (
        "FORBIDDEN"
    )
    b1 = behaviours["B1"]
    assert "cumulative-departed" in b1["future_vehicle_rule"]
    assert "issue_time_integer_vehicle_ledger" in b1["active_issue_call_order"][2]
    gates = contract["sumo_api_micro_gates"]
    assert gates["status"] == "NOT_RUN"
    assert gates["execution_location"] == "SERVER_ONLY"
    assert gates["forbidden_assumption"] == (
        "pending_vehicle_setRoute_or_setRouteID_support"
    )
    assert [row["gate_id"] for row in gates["gates"]] == [
        f"DB-SV{index:02d}" for index in range(1, 14)
    ]
    db_sv01 = gates["gates"][0]
    assert db_sv01["assumption"] == EXPECTED_DB_SV01_ASSUMPTION
    assert (
        db_sv01["observation_contract"]
        == EXPECTED_DB_SV01_OBSERVATION_CONTRACT
    )
    route_gate = gates["gates"][10]["assumption"]
    assert "eight frozen routes" in route_gate
    assert "0-to-1 and 1-to-0 lane changes" in route_gate
    assert "zero teleport, stuck, removal, rejection, or route error" in (
        route_gate
    )
    assert "1560 departure is active" in gates["gates"][11]["assumption"]
    availability = behaviours["B2"]["delayed_availability"]
    assert availability["router_blocking_scope"] == (
        "upstream_new_route_choice_only"
    )
    cross_layer = availability["cross_layer_executable_test"]
    assert cross_layer["priority"] == "P1_IMPLEMENTATION"
    assert cross_layer["status"] == "NOT_RUN"
    assert cross_layer["test_id"] == "DB-SV13"
    assert cross_layer["static_contract_test_is_execution_evidence"] is False
    gate_13 = gates["gates"][12]
    assert gate_13["priority"] == "P1_IMPLEMENTATION"
    assert gate_13["status"] == "NOT_RUN"
    assert "does not revoke grandfathered" in gate_13["assumption"]
    assert all(
        row["environments"] == FROZEN_SERVER_ENVIRONMENTS
        for row in gates["gates"]
    )


def test_failure_governance_keeps_all_execution_not_run(
    contract: dict[str, Any],
) -> None:
    governance = contract["failure_governance"]
    assert governance["current_smoke_status"] == "NOT_RUN"
    assert governance["current_campaign_status"] == "NOT_RUN"
    assert governance["auto_seed_change"] == "FORBIDDEN"
    assert governance["selective_run_deletion"] == "FORBIDDEN"
    assert contract["gate_decision"] == "HOLD_BEFORE_ANY_SUMO_TRAFFIC_RUN"

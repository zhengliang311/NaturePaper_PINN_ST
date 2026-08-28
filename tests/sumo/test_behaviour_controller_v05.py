from __future__ import annotations

import ast
import json
from pathlib import Path
from typing import Any

import pytest

from cascade_pinn.sumo import behaviour_controller_v05 as controller_module
from cascade_pinn.sumo.behaviour_controller_v05 import (
    B1_DEPARTURE_SCHEMA,
    B2_DEPARTURE_SCHEMA,
    B2_EPOCH_SCHEMA,
    DB_SV_GATE_STATUS,
    FROZEN_COMPILED_NETWORK_VALIDATOR_SOURCE_SHA256,
    FROZEN_MAPPING_BUNDLE_SOURCE_SHA256,
    LANE_STATE_SCHEMA,
    MOVEMENT_VIA_AUTHORITY_SHA256,
    SAMPLE_SCHEMA,
    SIGNAL_SCHEMA,
    STATUS,
    VEHICLE_LEDGER_SCHEMA,
    BehaviourControllerV05Error,
    CanonicalRecord,
    aggregate_b2_window,
    build_b0_record,
    build_b1_deferred_departure_record,
    build_b1_issue_record,
    build_b2_active_decisions,
    build_b2_deferred_departure_decision,
    build_b2_epoch,
    build_decision_ledger,
    build_initial_b2_epoch,
    decimal_speed_um_per_s,
    derive_unavailable_movements,
    free_flow_travel_time_us,
    movement_resolved_dijkstra,
    occupied_sample_travel_time_us,
    round_half_even_ratio,
    update_ewma_us,
    verify_behaviour_inputs,
)
from cascade_pinn.sumo.demand_v05 import (
    FROZEN_CONTRACT_ARTIFACT_SHA256,
    generate_demand_route_bundle,
)

ROOT = Path(__file__).resolve().parents[2]
CONTRACT_PATH = ROOT / "configs" / "physics" / "t2_demand_behaviour_contract_v0.5.yaml"
MODULE_PATH = ROOT / "src" / "cascade_pinn" / "sumo" / "behaviour_controller_v05.py"
CONTRACT_RAW = CONTRACT_PATH.read_bytes()


def _json_bytes(value: object) -> bytes:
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


@pytest.fixture(scope="module")
def bundle_raw() -> bytes:
    return generate_demand_route_bundle(
        "NOMINAL",
        26082701,
        expected_contract_artifact_sha256=FROZEN_CONTRACT_ARTIFACT_SHA256,
    ).artifact_bytes


@pytest.fixture(scope="module")
def bundle(bundle_raw: bytes) -> dict[str, Any]:
    return json.loads(bundle_raw)


def _planned(
    bundle: dict[str, Any],
    route_id: str,
    *,
    after_ms: int | None = None,
) -> dict[str, Any]:
    rows = [
        row
        for row in bundle["planned_vehicle_records"]
        if row["initial_route_id"] == route_id
        and (after_ms is None or row["depart_time_ms"] >= after_ms)
    ]
    if not rows:
        raise AssertionError(f"no planned record for {route_id}")
    return rows[0]


def _vehicle(plan: dict[str, Any], *, route_index: int = 0) -> dict[str, Any]:
    edges = plan["initial_route_edge_ids"]
    road_id = edges[route_index]
    return {
        "current_route_edge_ids": edges,
        "lane_id": f"{road_id}_0",
        "lane_position_um": 1,
        "road_id": road_id,
        "route_index": route_index,
        "vehicle_id": plan["vehicle_id"],
    }


def _internal_vehicle_records_for_all_movements(
    bundle: dict[str, Any],
    *,
    latest_departure_ms: int = 1_560_000,
) -> list[dict[str, Any]]:
    used: set[str] = set()
    result: list[dict[str, Any]] = []
    for movement in controller_module._FIXED_MOVEMENT_VIA_RECORDS:
        from_edge = movement[2].rsplit("_", 1)[0]
        to_edge = movement[3].rsplit("_", 1)[0]
        selected: tuple[dict[str, Any], int] | None = None
        for plan in bundle["planned_vehicle_records"]:
            if (
                plan["vehicle_id"] in used
                or plan["depart_time_ms"] > latest_departure_ms
            ):
                continue
            edges = plan["initial_route_edge_ids"]
            for route_index in range(len(edges) - 1):
                if edges[route_index : route_index + 2] == [from_edge, to_edge]:
                    selected = (plan, route_index)
                    break
            if selected is not None:
                break
        if selected is None:
            raise AssertionError(f"no planned vehicle covers movement {movement[0]}")
        plan, route_index = selected
        used.add(plan["vehicle_id"])
        via_lane = movement[4]
        result.append(
            {
                "current_route_edge_ids": plan["initial_route_edge_ids"],
                "lane_id": via_lane,
                "lane_position_um": 1,
                "road_id": via_lane.rsplit("_", 1)[0],
                "route_index": route_index,
                "vehicle_id": plan["vehicle_id"],
            }
        )
    return sorted(result, key=lambda row: row["vehicle_id"])

def _vehicle_ledger(
    active: list[dict[str, Any]],
    departed: list[str],
    *,
    time_ms: int = 1_560_000,
) -> bytes:
    return _json_bytes(
        {
            "active_vehicle_records": sorted(active, key=lambda row: row["vehicle_id"]),
            "cumulative_departed_vehicle_ids": sorted(departed),
            "schema_version": VEHICLE_LEDGER_SCHEMA,
            "time_ms": time_ms,
        }
    )


def _signal(*, event: bool, severity: str = "PARTIAL_ONE_OF_TWO_LANES") -> bytes:
    lanes = {
        "PARTIAL_ONE_OF_TWO_LANES": ["u_c_1"],
        "FULL_TWO_OF_TWO_LANES": ["u_c_0", "u_c_1"],
    }[severity]
    return _json_bytes(
        {
            "arm_id": "EVENT" if event else "NO_EVENT",
            "observed_time_ms": 1_500_000,
            "passenger_disallowed_lane_ids": lanes if event else [],
            "schema_version": SIGNAL_SCHEMA,
            "severity_id": severity,
            "signal": "INCIDENT_REGISTERED" if event else "NO_INCIDENT",
        }
    )


def _empty_decisions(bundle_raw: bytes) -> bytes:
    return build_decision_ledger(CONTRACT_RAW, bundle_raw, []).canonical_json_bytes


def _weights(bundle: dict[str, Any], value: int = 1) -> dict[str, int]:
    return {
        row["edge_id"]: value
        for row in bundle["road_edge_records"]["records"]
    }


def _samples(
    bundle: dict[str, Any],
    update_time_ms: int,
    *,
    count: int = 0,
    speed: str | None = None,
) -> bytes:
    edges = sorted(row["edge_id"] for row in bundle["road_edge_records"]["records"])
    rows = []
    for time_ms in range(update_time_ms - 120_000, update_time_ms - 60_000, 5_000):
        for edge_id in edges:
            rows.append(
                {
                    "edge_id": edge_id,
                    "mean_speed_mps_decimal": speed if count else None,
                    "sample_time_ms": time_ms,
                    "vehicle_count": count,
                }
            )
    return _json_bytes({"samples": rows, "schema_version": SAMPLE_SCHEMA})


def _lane_receipts(cutoff_ms: int, lanes: list[str], *, earlier: bool = False) -> bytes:
    rows = []
    if earlier:
        rows.append(
            {
                "observed_time_ms": cutoff_ms - 60_000,
                "passenger_disallowed_lane_ids": [],
            }
        )
    rows.append(
        {
            "observed_time_ms": cutoff_ms,
            "passenger_disallowed_lane_ids": lanes,
        }
    )
    return _json_bytes({"receipts": rows, "schema_version": LANE_STATE_SCHEMA})


def test_status_is_software_only_and_all_controller_gates_not_run() -> None:
    assert STATUS == "SOFTWARE_LOGIC_ONLY_SERVER_GATES_NOT_RUN"
    assert DB_SV_GATE_STATUS == tuple(
        (f"DB-SV{index:02d}", "NOT_RUN") for index in range(2, 14)
    )


def test_raw_authorities_are_reverified_onsite(bundle_raw: bytes) -> None:
    result = verify_behaviour_inputs(CONTRACT_RAW, bundle_raw).payload
    assert result["contract_artifact_sha256"] == FROZEN_CONTRACT_ARTIFACT_SHA256
    assert result["fixed_mapping_bundle_source_sha256"] == (
        FROZEN_MAPPING_BUNDLE_SOURCE_SHA256
    )
    assert result["fixed_compiled_network_validator_source_sha256"] == (
        FROZEN_COMPILED_NETWORK_VALIDATOR_SOURCE_SHA256
    )
    assert result["movement_via_authority_sha256"] == MOVEMENT_VIA_AUTHORITY_SHA256
    assert result["status"] == STATUS
    assert len(result["db_sv_gate_status"]) == 12


def test_contract_byte_mutation_fails_before_logic(bundle_raw: bytes) -> None:
    mutated = CONTRACT_RAW.replace(b"schema_version:", b"schema_versioN:", 1)
    with pytest.raises(BehaviourControllerV05Error, match="frozen SHA"):
        verify_behaviour_inputs(mutated, bundle_raw)


def test_bundle_noncanonical_or_nonbytes_fails(bundle_raw: bytes) -> None:
    with pytest.raises(BehaviourControllerV05Error, match="verification failed"):
        verify_behaviour_inputs(CONTRACT_RAW, bundle_raw.rstrip() + b" \n")
    with pytest.raises(BehaviourControllerV05Error, match="exact bounded bytes"):
        verify_behaviour_inputs(CONTRACT_RAW, "not bytes")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("numerator", "denominator", "expected"),
    [(1, 2, 0), (3, 2, 2), (5, 2, 2), (7, 2, 4), (-1, 2, 0), (-3, 2, -2)],
)
def test_integer_half_even_has_exact_ties(
    numerator: int,
    denominator: int,
    expected: int,
) -> None:
    assert round_half_even_ratio(numerator, denominator) == expected


def test_decimal_speed_conversion_is_exact_and_canonical() -> None:
    assert decimal_speed_um_per_s("13.89") == 13_890_000
    assert decimal_speed_um_per_s("0.1000005") == 100_000
    assert decimal_speed_um_per_s("0.1000015") == 100_002
    with pytest.raises(BehaviourControllerV05Error, match="trailing zero"):
        decimal_speed_um_per_s("13.890")
    with pytest.raises(BehaviourControllerV05Error, match="canonical"):
        decimal_speed_um_per_s("1e1")


def test_free_flow_and_empty_sample_are_identical() -> None:
    expected = round_half_even_ratio(500 * 1_000_000 * 1_000_000, 13_890_000)
    assert free_flow_travel_time_us(500) == expected
    assert occupied_sample_travel_time_us(500, 0, None) == expected
    with pytest.raises(BehaviourControllerV05Error, match="null"):
        occupied_sample_travel_time_us(500, 0, "13.89")


def test_occupied_sample_uses_exact_speed_floor() -> None:
    at_floor = occupied_sample_travel_time_us(500, 1, "0.1")
    below_floor = occupied_sample_travel_time_us(500, 1, "0.01")
    assert at_floor == below_floor == 5_000_000_000


def test_window_requires_exactly_twelve_and_count_weights() -> None:
    samples = [(1, "10") for _ in range(6)] + [(3, "5") for _ in range(6)]
    fast = occupied_sample_travel_time_us(500, 1, "10")
    slow = occupied_sample_travel_time_us(500, 3, "5")
    assert aggregate_b2_window(500, samples) == round_half_even_ratio(
        6 * fast + 18 * slow, 24
    )
    with pytest.raises(BehaviourControllerV05Error, match="exactly 12"):
        aggregate_b2_window(500, samples[:-1])


def test_empty_window_falls_back_to_free_flow() -> None:
    assert aggregate_b2_window(300, [(0, None)] * 12) == free_flow_travel_time_us(300)


def test_ewma_is_integer_half_even() -> None:
    assert update_ewma_us(9, 10) == 10
    assert update_ewma_us(10, 11) == 10
    with pytest.raises(BehaviourControllerV05Error, match="minimum"):
        update_ewma_us(0, 1)


def test_b0_is_a_canonical_noop(bundle_raw: bytes, bundle: dict[str, Any]) -> None:
    plan = bundle["planned_vehicle_records"][0]
    record = build_b0_record(CONTRACT_RAW, bundle_raw, plan["vehicle_id"])
    assert record.canonical_json_bytes.endswith(b"\n")
    assert record.payload["reason"] == "B0_FIXED_INITIAL_ROUTE"
    assert record.payload["decision_consumed"] is False
    assert record.payload["mutator_required"] is False
    assert record.payload["old_route_id"] == record.payload["new_route_id"]


def test_decision_ledger_is_sorted_unique_and_bundle_bound(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    ids = [row["vehicle_id"] for row in bundle["planned_vehicle_records"][:2]]
    result = build_decision_ledger(CONTRACT_RAW, bundle_raw, list(reversed(ids))).payload
    assert result["consumed_vehicle_ids"] == sorted(ids)
    with pytest.raises(BehaviourControllerV05Error, match="duplicate"):
        build_decision_ledger(CONTRACT_RAW, bundle_raw, [ids[0], ids[0]])
    with pytest.raises(BehaviourControllerV05Error, match="unplanned"):
        build_decision_ledger(CONTRACT_RAW, bundle_raw, ["veh_unknown"])


def test_b1_partial_event_uses_exact_severity_table(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    plan = _planned(bundle, "UU_DIRECT")
    ledger = _vehicle_ledger([_vehicle(plan)], [plan["vehicle_id"]])
    issue = build_b1_issue_record(
        CONTRACT_RAW,
        bundle_raw,
        _signal(event=True),
        ledger,
        _empty_decisions(bundle_raw),
    ).payload
    assert issue["decision_records"][0]["old_route_id"] == "UU_DIRECT"
    assert issue["decision_records"][0]["new_route_id"] == "UU_VIA_LOWER"
    assert issue["decision_records"][0]["mutator_required"] is True
    assert issue["decision_records"][0]["decision_consumed"] is True


def test_b1_no_incident_retains_route_without_mutator(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    plan = _planned(bundle, "UU_DIRECT")
    ledger = _vehicle_ledger([_vehicle(plan)], [plan["vehicle_id"]])
    decision = build_b1_issue_record(
        CONTRACT_RAW,
        bundle_raw,
        _signal(event=False),
        ledger,
        _empty_decisions(bundle_raw),
    ).payload["decision_records"][0]
    assert decision["reason"] == "B1_NO_INCIDENT_RETAIN"
    assert decision["old_route_id"] == decision["new_route_id"]
    assert decision["mutator_required"] is False


def test_b1_downstream_active_is_permanently_ineligible(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    plan = _planned(bundle, "UU_DIRECT")
    ledger = _vehicle_ledger([_vehicle(plan, route_index=1)], [plan["vehicle_id"]])
    issue = build_b1_issue_record(
        CONTRACT_RAW,
        bundle_raw,
        _signal(event=True),
        ledger,
        _empty_decisions(bundle_raw),
    ).payload
    assert issue["decision_records"] == []
    assert issue["active_eligibility_records"] == [
        {
            "eligible": False,
            "reason": "PERMANENTLY_INELIGIBLE_DOWNSTREAM",
            "vehicle_id": plan["vehicle_id"],
        }
    ]


def test_b1_planned_minus_cumulative_departed_is_exact_deferred_set(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    plan = _planned(bundle, "UU_DIRECT")
    issue = build_b1_issue_record(
        CONTRACT_RAW,
        bundle_raw,
        _signal(event=True),
        _vehicle_ledger([_vehicle(plan)], [plan["vehicle_id"]]),
        _empty_decisions(bundle_raw),
    ).payload
    all_ids = {row["vehicle_id"] for row in bundle["planned_vehicle_records"]}
    assert set(issue["deferred_vehicle_ids"]) == all_ids - {plan["vehicle_id"]}
    assert plan["vehicle_id"] not in issue["deferred_vehicle_ids"]


def test_b1_existing_consumption_prevents_second_decision(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    plan = _planned(bundle, "UU_DIRECT")
    consumed = build_decision_ledger(
        CONTRACT_RAW, bundle_raw, [plan["vehicle_id"]]
    ).canonical_json_bytes
    issue = build_b1_issue_record(
        CONTRACT_RAW,
        bundle_raw,
        _signal(event=True),
        _vehicle_ledger([_vehicle(plan)], [plan["vehicle_id"]]),
        consumed,
    ).payload
    assert issue["decision_records"] == []
    assert issue["active_eligibility_records"][0]["reason"] == "ALREADY_DECIDED"


def test_b1_signal_lane_or_arm_mismatch_fails_closed(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    plan = _planned(bundle, "UU_DIRECT")
    bad = json.loads(_signal(event=True))
    bad["passenger_disallowed_lane_ids"] = []
    with pytest.raises(BehaviourControllerV05Error, match="signal lanes"):
        build_b1_issue_record(
            CONTRACT_RAW,
            bundle_raw,
            _json_bytes(bad),
            _vehicle_ledger([_vehicle(plan)], [plan["vehicle_id"]]),
            _empty_decisions(bundle_raw),
        )


def test_b1_deferred_departure_uses_same_signal_and_removes_id(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    plan = _planned(bundle, "UU_DIRECT", after_ms=1_560_001)
    signal = _signal(event=True)
    issue_raw = build_b1_issue_record(
        CONTRACT_RAW,
        bundle_raw,
        signal,
        _vehicle_ledger([], []),
        _empty_decisions(bundle_raw),
    ).canonical_json_bytes
    departure = _json_bytes(
        {
            "schema_version": B1_DEPARTURE_SCHEMA,
            "time_ms": plan["depart_time_ms"],
            "vehicle_record": _vehicle(plan),
        }
    )
    result = build_b1_deferred_departure_record(
        CONTRACT_RAW,
        bundle_raw,
        signal,
        issue_raw,
        departure,
        _empty_decisions(bundle_raw),
    ).payload
    assert result["eligible"] is True
    assert result["decision_record"]["new_route_id"] == "UU_VIA_LOWER"
    assert plan["vehicle_id"] not in result["remaining_deferred_vehicle_ids"]


def test_b1_deferred_vehicle_cannot_consume_twice(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    plan = _planned(bundle, "UU_DIRECT", after_ms=1_560_001)
    signal = _signal(event=True)
    issue_raw = build_b1_issue_record(
        CONTRACT_RAW,
        bundle_raw,
        signal,
        _vehicle_ledger([], []),
        _empty_decisions(bundle_raw),
    ).canonical_json_bytes
    departure = _json_bytes(
        {
            "schema_version": B1_DEPARTURE_SCHEMA,
            "time_ms": plan["depart_time_ms"],
            "vehicle_record": _vehicle(plan),
        }
    )
    consumed = build_decision_ledger(
        CONTRACT_RAW, bundle_raw, [plan["vehicle_id"]]
    ).canonical_json_bytes
    with pytest.raises(BehaviourControllerV05Error, match="maximum one"):
        build_b1_deferred_departure_record(
            CONTRACT_RAW, bundle_raw, signal, issue_raw, departure, consumed
        )

def test_unavailable_movements_are_derived_from_exact_lane_bindings(
    bundle_raw: bytes,
) -> None:
    assert derive_unavailable_movements(CONTRACT_RAW, bundle_raw, []) == ()
    assert derive_unavailable_movements(CONTRACT_RAW, bundle_raw, ["u_c_1"]) == (
        "U1_ST",
        "U2_ST",
    )
    assert derive_unavailable_movements(
        CONTRACT_RAW, bundle_raw, ["u_c_0", "u_c_1"]
    ) == ("U1_ST", "U1_MERGE", "U2_ST", "U2_DIV")
    with pytest.raises(BehaviourControllerV05Error, match="availability state"):
        derive_unavailable_movements(CONTRACT_RAW, bundle_raw, ["l_c_0"])


def test_dijkstra_includes_start_and_target_and_matches_frozen_route(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    weights = {
        row["edge_id"]: free_flow_travel_time_us(row["length_m"])
        for row in bundle["road_edge_records"]["records"]
    }
    assert movement_resolved_dijkstra(
        CONTRACT_RAW, bundle_raw, "u_w", "u_e", weights
    ) == ("u_w", "u_c", "u_e")


def test_dijkstra_full_sequence_lexicographic_tie_break(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    assert movement_resolved_dijkstra(
        CONTRACT_RAW,
        bundle_raw,
        "l_w",
        "u_e",
        _weights(bundle),
    ) == ("l_w", "l_c", "x2_up", "u_e")


def test_dijkstra_is_movement_resolved_not_whole_edge_blocked(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    partial = derive_unavailable_movements(CONTRACT_RAW, bundle_raw, ["u_c_1"])
    path = movement_resolved_dijkstra(
        CONTRACT_RAW,
        bundle_raw,
        "l_w",
        "l_e",
        _weights(bundle),
        partial,
    )
    assert path == ("l_w", "l_c", "l_e")
    assert "u_c" not in path
    upper_path = movement_resolved_dijkstra(
        CONTRACT_RAW,
        bundle_raw,
        "l_w",
        "u_e",
        _weights(bundle),
        partial,
    )
    assert upper_path == ("l_w", "l_c", "x2_up", "u_e")


def test_dijkstra_rejects_nonpositive_incomplete_or_unreachable_graph(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    weights = _weights(bundle)
    bad = dict(weights)
    bad["u_c"] = 0
    with pytest.raises(BehaviourControllerV05Error, match="minimum"):
        movement_resolved_dijkstra(CONTRACT_RAW, bundle_raw, "u_w", "u_e", bad)
    bad.pop("u_c")
    with pytest.raises(BehaviourControllerV05Error, match="key set"):
        movement_resolved_dijkstra(CONTRACT_RAW, bundle_raw, "u_w", "u_e", bad)
    with pytest.raises(BehaviourControllerV05Error, match="no available route"):
        movement_resolved_dijkstra(
            CONTRACT_RAW,
            bundle_raw,
            "u_w",
            "u_e",
            weights,
            ["U1_ST", "U1_DIV"],
        )


def test_initial_b2_epoch_is_exact_free_flow_and_has_no_route_table(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    epoch = build_initial_b2_epoch(CONTRACT_RAW, bundle_raw).payload
    assert epoch["schema_version"] == B2_EPOCH_SCHEMA
    assert epoch["epoch_index"] == 0
    assert epoch["update_time_ms"] is None
    assert epoch["route_table_records"] == []
    expected = {
        row["edge_id"]: free_flow_travel_time_us(row["length_m"])
        for row in bundle["road_edge_records"]["records"]
    }
    observed = {row["edge_id"]: row["weight_us"] for row in epoch["edge_weight_records"]}
    assert observed == expected


def test_first_b2_epoch_consumes_exact_twelve_sample_window(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    initial = build_initial_b2_epoch(CONTRACT_RAW, bundle_raw)
    epoch = build_b2_epoch(
        CONTRACT_RAW,
        bundle_raw,
        initial.canonical_json_bytes,
        _samples(bundle, 1_560_000),
        _lane_receipts(1_500_000, []),
        1_560_000,
    ).payload
    assert epoch["epoch_index"] == 1
    assert epoch["selected_availability_observed_time_ms"] == 1_500_000
    assert epoch["unavailable_movement_ids"] == []
    assert len(epoch["edge_observation_records"]) == 10
    assert len(epoch["route_table_records"]) == 4
    by_od = {row["od_id"]: row["route_id"] for row in epoch["route_table_records"]}
    assert by_od["U0_TO_U3"] == "UU_DIRECT"


def test_b2_epoch_selects_greatest_receipt_not_beyond_cutoff(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    initial = build_initial_b2_epoch(CONTRACT_RAW, bundle_raw)
    epoch = build_b2_epoch(
        CONTRACT_RAW,
        bundle_raw,
        initial.canonical_json_bytes,
        _samples(bundle, 1_560_000),
        _lane_receipts(1_500_000, ["u_c_1"], earlier=True),
        1_560_000,
    ).payload
    assert epoch["selected_passenger_disallowed_lane_ids"] == ["u_c_1"]
    assert epoch["unavailable_movement_ids"] == ["U1_ST", "U2_ST"]
    table = {row["od_id"]: row["route_id"] for row in epoch["route_table_records"]}
    assert table["U0_TO_U3"] == "UU_VIA_LOWER"
    assert table["U0_TO_L3"] == "UL_VIA_X1"


def test_b2_epoch_rejects_missing_or_reordered_sample(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    initial = build_initial_b2_epoch(CONTRACT_RAW, bundle_raw)
    payload = json.loads(_samples(bundle, 1_560_000))
    payload["samples"].pop()
    with pytest.raises(BehaviourControllerV05Error, match="complete window"):
        build_b2_epoch(
            CONTRACT_RAW,
            bundle_raw,
            initial.canonical_json_bytes,
            _json_bytes(payload),
            _lane_receipts(1_500_000, []),
            1_560_000,
        )
    payload = json.loads(_samples(bundle, 1_560_000))
    payload["samples"][0], payload["samples"][1] = payload["samples"][1], payload["samples"][0]
    with pytest.raises(BehaviourControllerV05Error, match="order or time"):
        build_b2_epoch(
            CONTRACT_RAW,
            bundle_raw,
            initial.canonical_json_bytes,
            _json_bytes(payload),
            _lane_receipts(1_500_000, []),
            1_560_000,
        )


def test_b2_epoch_rejects_lane_state_after_lag_cutoff(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    initial = build_initial_b2_epoch(CONTRACT_RAW, bundle_raw)
    future = _json_bytes(
        {
            "receipts": [
                {
                    "observed_time_ms": 1_500_001,
                    "passenger_disallowed_lane_ids": [],
                }
            ],
            "schema_version": LANE_STATE_SCHEMA,
        }
    )
    with pytest.raises(BehaviourControllerV05Error, match="lag cutoff"):
        build_b2_epoch(
            CONTRACT_RAW,
            bundle_raw,
            initial.canonical_json_bytes,
            _samples(bundle, 1_560_000),
            future,
            1_560_000,
        )


def test_b2_epoch_schedule_is_strictly_sequential(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    initial = build_initial_b2_epoch(CONTRACT_RAW, bundle_raw)
    with pytest.raises(BehaviourControllerV05Error, match="next frozen epoch"):
        build_b2_epoch(
            CONTRACT_RAW,
            bundle_raw,
            initial.canonical_json_bytes,
            _samples(bundle, 1_620_000),
            _lane_receipts(1_560_000, []),
            1_620_000,
        )


def test_b2_occupied_samples_update_exact_ewma(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    initial = build_initial_b2_epoch(CONTRACT_RAW, bundle_raw)
    epoch = build_b2_epoch(
        CONTRACT_RAW,
        bundle_raw,
        initial.canonical_json_bytes,
        _samples(bundle, 1_560_000, count=1, speed="10"),
        _lane_receipts(1_500_000, []),
        1_560_000,
    ).payload
    lengths = {row["edge_id"]: row["length_m"] for row in bundle["road_edge_records"]["records"]}
    observations = {
        row["edge_id"]: row["observed_weight_us"]
        for row in epoch["edge_observation_records"]
    }
    weights = {row["edge_id"]: row["weight_us"] for row in epoch["edge_weight_records"]}
    for edge_id, length_m in lengths.items():
        expected_observation = occupied_sample_travel_time_us(length_m, 1, "10")
        assert observations[edge_id] == expected_observation
        assert weights[edge_id] == update_ewma_us(
            free_flow_travel_time_us(length_m), expected_observation
        )


def test_b2_active_decisions_use_epoch_table_and_consume_once(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    plan = next(
        row
        for row in bundle["planned_vehicle_records"]
        if row["initial_route_id"] == "UU_DIRECT" and row["depart_time_ms"] <= 1_560_000
    )
    initial = build_initial_b2_epoch(CONTRACT_RAW, bundle_raw)
    epoch = build_b2_epoch(
        CONTRACT_RAW,
        bundle_raw,
        initial.canonical_json_bytes,
        _samples(bundle, 1_560_000),
        _lane_receipts(1_500_000, ["u_c_1"]),
        1_560_000,
    )
    ledger = _vehicle_ledger([_vehicle(plan)], [plan["vehicle_id"]])
    result = build_b2_active_decisions(
        CONTRACT_RAW,
        bundle_raw,
        epoch.canonical_json_bytes,
        ledger,
        _empty_decisions(bundle_raw),
    ).payload
    assert result["decision_records"][0]["new_route_id"] == "UU_VIA_LOWER"
    assert result["decision_records"][0]["decision_consumed"] is True
    consumed = build_decision_ledger(
        CONTRACT_RAW, bundle_raw, [plan["vehicle_id"]]
    ).canonical_json_bytes
    second = build_b2_active_decisions(
        CONTRACT_RAW,
        bundle_raw,
        epoch.canonical_json_bytes,
        ledger,
        consumed,
    ).payload
    assert second["decision_records"] == []
    assert second["active_eligibility_records"][0]["reason"] == "ALREADY_DECIDED"


def test_b2_decisions_fail_before_first_epoch(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    plan = next(
        row for row in bundle["planned_vehicle_records"] if row["depart_time_ms"] <= 1_560_000
    )
    initial = build_initial_b2_epoch(CONTRACT_RAW, bundle_raw)
    with pytest.raises(BehaviourControllerV05Error, match="unavailable before first"):
        build_b2_active_decisions(
            CONTRACT_RAW,
            bundle_raw,
            initial.canonical_json_bytes,
            _vehicle_ledger([_vehicle(plan)], [plan["vehicle_id"]]),
            _empty_decisions(bundle_raw),
        )


def test_vehicle_ledger_rejects_future_departure(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    future = next(
        row for row in bundle["planned_vehicle_records"] if row["depart_time_ms"] > 1_560_000
    )
    with pytest.raises(BehaviourControllerV05Error, match="before its plan"):
        build_b1_issue_record(
            CONTRACT_RAW,
            bundle_raw,
            _signal(event=True),
            _vehicle_ledger([_vehicle(future)], [future["vehicle_id"]]),
            _empty_decisions(bundle_raw),
        )


def test_authority_and_integer_resource_bounds_fail_closed(bundle_raw: bytes) -> None:
    with pytest.raises(BehaviourControllerV05Error, match="bundle authority"):
        verify_behaviour_inputs(CONTRACT_RAW, b"x" * 2_000_001)
    with pytest.raises(BehaviourControllerV05Error, match="too many digits"):
        round_half_even_ratio(10**100, 1)
    signal = json.loads(_signal(event=True))
    signal["observed_time_ms"] = 10**20
    with pytest.raises(BehaviourControllerV05Error, match="too many digits"):
        build_b1_issue_record(
            CONTRACT_RAW,
            bundle_raw,
            _json_bytes(signal),
            _vehicle_ledger([], []),
            _empty_decisions(bundle_raw),
        )


def test_canonical_output_is_immutable_and_object_forgery_is_not_input_authority(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    plan = bundle["planned_vehicle_records"][0]
    record = build_b0_record(CONTRACT_RAW, bundle_raw, plan["vehicle_id"])
    mutable_view = record.payload
    mutable_view["reason"] = "FORGED"
    assert record.payload["reason"] == "B0_FIXED_INITIAL_ROUTE"
    forged_object = CanonicalRecord(
        kind="caller object",
        canonical_json_bytes=build_initial_b2_epoch(
            CONTRACT_RAW, bundle_raw
        ).canonical_json_bytes,
    )
    with pytest.raises(BehaviourControllerV05Error, match="exact bytes"):
        build_b2_epoch(
            CONTRACT_RAW,
            bundle_raw,
            forged_object,  # type: ignore[arg-type]
            _samples(bundle, 1_560_000),
            _lane_receipts(1_500_000, []),
            1_560_000,
        )


def test_already_decided_vehicle_may_report_its_valid_changed_route(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    plan = next(
        row
        for row in bundle["planned_vehicle_records"]
        if row["initial_route_id"] == "UU_DIRECT"
        and row["depart_time_ms"] <= 1_560_000
    )
    alternate = next(
        row for row in bundle["route_records"] if row["route_id"] == "UU_VIA_LOWER"
    )
    changed = _vehicle(plan)
    changed["current_route_edge_ids"] = alternate["edge_ids"]
    changed["road_id"] = alternate["edge_ids"][0]
    consumed = build_decision_ledger(
        CONTRACT_RAW, bundle_raw, [plan["vehicle_id"]]
    ).canonical_json_bytes
    issue = build_b1_issue_record(
        CONTRACT_RAW,
        bundle_raw,
        _signal(event=True),
        _vehicle_ledger([changed], [plan["vehicle_id"]]),
        consumed,
    ).payload
    assert issue["decision_records"] == []
    assert issue["active_eligibility_records"][0]["reason"] == "ALREADY_DECIDED"
    with pytest.raises(BehaviourControllerV05Error, match="undecided vehicle route"):
        build_b1_issue_record(
            CONTRACT_RAW,
            bundle_raw,
            _signal(event=True),
            _vehicle_ledger([changed], [plan["vehicle_id"]]),
            _empty_decisions(bundle_raw),
        )


def test_arrived_or_removed_vehicle_is_terminal_not_deferred(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    plan = next(
        row
        for row in bundle["planned_vehicle_records"]
        if row["depart_time_ms"] <= 1_560_000
    )
    issue = build_b1_issue_record(
        CONTRACT_RAW,
        bundle_raw,
        _signal(event=True),
        _vehicle_ledger([], [plan["vehicle_id"]]),
        _empty_decisions(bundle_raw),
    ).payload
    assert plan["vehicle_id"] in issue["permanently_ineligible_departed_vehicle_ids"]
    assert plan["vehicle_id"] not in issue["deferred_vehicle_ids"]


def test_b1_deferred_receipt_requires_exact_planned_time(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    plan = _planned(bundle, "UU_DIRECT", after_ms=1_560_001)
    signal = _signal(event=True)
    issue = build_b1_issue_record(
        CONTRACT_RAW,
        bundle_raw,
        signal,
        _vehicle_ledger([], []),
        _empty_decisions(bundle_raw),
    )
    departure = _json_bytes(
        {
            "schema_version": B1_DEPARTURE_SCHEMA,
            "time_ms": plan["depart_time_ms"] + 500,
            "vehicle_record": _vehicle(plan),
        }
    )
    with pytest.raises(BehaviourControllerV05Error, match="frozen departure plan"):
        build_b1_deferred_departure_record(
            CONTRACT_RAW,
            bundle_raw,
            signal,
            issue.canonical_json_bytes,
            departure,
            _empty_decisions(bundle_raw),
        )


def test_b1_deferred_path_rejects_issue_ledger_rollback(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    active = next(
        row
        for row in bundle["planned_vehicle_records"]
        if row["initial_route_id"] == "UU_DIRECT"
        and row["depart_time_ms"] <= 1_560_000
    )
    deferred = _planned(bundle, "UU_DIRECT", after_ms=1_560_001)
    signal = _signal(event=True)
    issue = build_b1_issue_record(
        CONTRACT_RAW,
        bundle_raw,
        signal,
        _vehicle_ledger([_vehicle(active)], [active["vehicle_id"]]),
        _empty_decisions(bundle_raw),
    )
    departure = _json_bytes(
        {
            "schema_version": B1_DEPARTURE_SCHEMA,
            "time_ms": deferred["depart_time_ms"],
            "vehicle_record": _vehicle(deferred),
        }
    )
    with pytest.raises(BehaviourControllerV05Error, match="rolled back"):
        build_b1_deferred_departure_record(
            CONTRACT_RAW,
            bundle_raw,
            signal,
            issue.canonical_json_bytes,
            departure,
            _empty_decisions(bundle_raw),
        )


def test_b1_remaining_deferred_excludes_prior_consumed_departures(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    candidates = [
        row
        for row in bundle["planned_vehicle_records"]
        if row["initial_route_id"] == "UU_DIRECT"
        and row["depart_time_ms"] > 1_560_000
    ][:2]
    assert len(candidates) == 2
    first, second = candidates
    signal = _signal(event=True)
    issue = build_b1_issue_record(
        CONTRACT_RAW,
        bundle_raw,
        signal,
        _vehicle_ledger([], []),
        _empty_decisions(bundle_raw),
    )
    departure = _json_bytes(
        {
            "schema_version": B1_DEPARTURE_SCHEMA,
            "time_ms": second["depart_time_ms"],
            "vehicle_record": _vehicle(second),
        }
    )
    consumed = build_decision_ledger(
        CONTRACT_RAW, bundle_raw, [first["vehicle_id"]]
    ).canonical_json_bytes
    result = build_b1_deferred_departure_record(
        CONTRACT_RAW,
        bundle_raw,
        signal,
        issue.canonical_json_bytes,
        departure,
        consumed,
    ).payload
    assert first["vehicle_id"] not in result["remaining_deferred_vehicle_ids"]
    assert second["vehicle_id"] not in result["remaining_deferred_vehicle_ids"]
def test_b2_nonzero_epoch_is_fully_replayed_not_caller_asserted(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    initial = build_initial_b2_epoch(CONTRACT_RAW, bundle_raw)
    epoch = build_b2_epoch(
        CONTRACT_RAW,
        bundle_raw,
        initial.canonical_json_bytes,
        _samples(bundle, 1_560_000),
        _lane_receipts(1_500_000, []),
        1_560_000,
    )
    forged = epoch.payload
    forged["edge_weight_records"][0]["weight_us"] += 1
    with pytest.raises(BehaviourControllerV05Error, match="sequential replay"):
        build_b2_epoch(
            CONTRACT_RAW,
            bundle_raw,
            _json_bytes(forged),
            _samples(bundle, 1_620_000),
            _lane_receipts(1_560_000, []),
            1_620_000,
        )
    forged = epoch.payload
    forged["route_table_records"][0]["route_id"] = "UU_DIRECT"
    with pytest.raises(BehaviourControllerV05Error, match="sequential replay"):
        build_b2_active_decisions(
            CONTRACT_RAW,
            bundle_raw,
            _json_bytes(forged),
            _vehicle_ledger([], []),
            _empty_decisions(bundle_raw),
        )


def test_b2_all_five_epochs_are_exactly_sequential(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    epoch = build_initial_b2_epoch(CONTRACT_RAW, bundle_raw)
    updates = [1_560_000, 1_620_000, 1_680_000, 1_740_000, 1_800_000]
    for update_time in updates:
        epoch = build_b2_epoch(
            CONTRACT_RAW,
            bundle_raw,
            epoch.canonical_json_bytes,
            _samples(bundle, update_time),
            _lane_receipts(update_time - 60_000, []),
            update_time,
        )
    assert epoch.payload["epoch_index"] == 5
    assert len(epoch.payload["input_history_records"]) == 5
    expected = {
        row["edge_id"]: free_flow_travel_time_us(row["length_m"])
        for row in bundle["road_edge_records"]["records"]
    }
    assert {
        row["edge_id"]: row["weight_us"]
        for row in epoch.payload["edge_weight_records"]
    } == expected


def test_b2_deferred_departure_uses_greatest_complete_epoch_prefix(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    initial = build_initial_b2_epoch(CONTRACT_RAW, bundle_raw)
    first = build_b2_epoch(
        CONTRACT_RAW,
        bundle_raw,
        initial.canonical_json_bytes,
        _samples(bundle, 1_560_000),
        _lane_receipts(1_500_000, ["u_c_1"]),
        1_560_000,
    )
    second = build_b2_epoch(
        CONTRACT_RAW,
        bundle_raw,
        first.canonical_json_bytes,
        _samples(bundle, 1_620_000),
        _lane_receipts(1_560_000, []),
        1_620_000,
    )
    plan = next(
        row
        for row in bundle["planned_vehicle_records"]
        if row["initial_route_id"] == "UU_DIRECT"
        and 1_620_000 < row["depart_time_ms"] < 1_680_000
    )
    departure = _json_bytes(
        {
            "schema_version": B2_DEPARTURE_SCHEMA,
            "time_ms": plan["depart_time_ms"],
            "vehicle_record": _vehicle(plan),
        }
    )
    result = build_b2_deferred_departure_decision(
        CONTRACT_RAW,
        bundle_raw,
        [first.canonical_json_bytes, second.canonical_json_bytes],
        departure,
        _empty_decisions(bundle_raw),
    ).payload
    assert result["selected_epoch_index"] == 2
    assert result["selected_epoch_update_time_ms"] == 1_620_000
    assert result["decision_record"]["reason"] == "B2_GREATEST_FLUSHED_EPOCH_ROUTE"
    assert result["decision_record"]["new_route_id"] == "UU_DIRECT"
    with pytest.raises(BehaviourControllerV05Error, match="complete flushed epoch prefix"):
        build_b2_deferred_departure_decision(
            CONTRACT_RAW,
            bundle_raw,
            [first.canonical_json_bytes],
            departure,
            _empty_decisions(bundle_raw),
        )


def test_b2_deferred_departure_before_first_epoch_fails_closed(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    plan = next(
        row
        for row in bundle["planned_vehicle_records"]
        if row["depart_time_ms"] < 1_560_000
    )
    departure = _json_bytes(
        {
            "schema_version": B2_DEPARTURE_SCHEMA,
            "time_ms": plan["depart_time_ms"],
            "vehicle_record": _vehicle(plan),
        }
    )
    with pytest.raises(BehaviourControllerV05Error, match="unavailable before"):
        build_b2_deferred_departure_decision(
            CONTRACT_RAW,
            bundle_raw,
            [],
            departure,
            _empty_decisions(bundle_raw),
        )
def test_all_twelve_internal_movements_remain_active_but_ineligible_in_b1_and_b2(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    active = _internal_vehicle_records_for_all_movements(bundle)
    active_ids = [row["vehicle_id"] for row in active]
    assert len(active) == 12
    assert len({(row["road_id"], row["lane_id"]) for row in active}) == 12
    ledger = _vehicle_ledger(active, active_ids)
    issue = build_b1_issue_record(
        CONTRACT_RAW,
        bundle_raw,
        _signal(event=True),
        ledger,
        _empty_decisions(bundle_raw),
    ).payload
    assert issue["decision_records"] == []
    assert {row["vehicle_id"] for row in issue["active_eligibility_records"]} == set(
        active_ids
    )
    assert all(
        row["reason"] == "PERMANENTLY_INELIGIBLE_DOWNSTREAM"
        for row in issue["active_eligibility_records"]
    )
    assert set(active_ids).isdisjoint(issue["deferred_vehicle_ids"])
    assert set(active_ids).isdisjoint(
        issue["permanently_ineligible_departed_vehicle_ids"]
    )

    initial = build_initial_b2_epoch(CONTRACT_RAW, bundle_raw)
    epoch = build_b2_epoch(
        CONTRACT_RAW,
        bundle_raw,
        initial.canonical_json_bytes,
        _samples(bundle, 1_560_000),
        _lane_receipts(1_500_000, []),
        1_560_000,
    )
    b2 = build_b2_active_decisions(
        CONTRACT_RAW,
        bundle_raw,
        epoch.canonical_json_bytes,
        ledger,
        _empty_decisions(bundle_raw),
    ).payload
    assert b2["decision_records"] == []
    assert {row["vehicle_id"] for row in b2["active_eligibility_records"]} == set(
        active_ids
    )
    assert set(active_ids).isdisjoint(b2["deferred_vehicle_ids"])


def test_forged_internal_and_route_adjacency_states_fail_closed(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    valid = _internal_vehicle_records_for_all_movements(bundle)[0]
    variants: list[tuple[dict[str, Any], str]] = []
    forged = dict(valid)
    forged["lane_id"] = f'{valid["lane_id"]}_FORGED'
    variants.append((forged, "not one fixed movement-via"))
    mismatched_pair = dict(valid)
    mismatched_pair["road_id"] = ":FORGED_INTERNAL_EDGE"
    variants.append((mismatched_pair, "not one fixed movement-via"))
    wrong_adjacency = dict(valid)
    edge_count = len(valid["current_route_edge_ids"])
    wrong_adjacency["route_index"] = (
        1 if valid["route_index"] == 0 and edge_count > 2 else 0
    )
    variants.append((wrong_adjacency, "route adjacency disagree"))
    for record, match in variants:
        with pytest.raises(BehaviourControllerV05Error, match=match):
            build_b1_issue_record(
                CONTRACT_RAW,
                bundle_raw,
                _signal(event=True),
                _vehicle_ledger([record], [record["vehicle_id"]]),
                _empty_decisions(bundle_raw),
            )


def test_external_road_lane_and_required_lane_field_are_exact(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    plan = next(
        row
        for row in bundle["planned_vehicle_records"]
        if row["depart_time_ms"] <= 1_560_000
    )
    mismatched = _vehicle(plan)
    mismatched["lane_id"] = (
        "l_w_0" if mismatched["road_id"] != "l_w" else "u_w_0"
    )
    with pytest.raises(BehaviourControllerV05Error, match="external road and lane disagree"):
        build_b1_issue_record(
            CONTRACT_RAW,
            bundle_raw,
            _signal(event=True),
            _vehicle_ledger([mismatched], [plan["vehicle_id"]]),
            _empty_decisions(bundle_raw),
        )
    missing_lane = _vehicle(plan)
    del missing_lane["lane_id"]
    with pytest.raises(BehaviourControllerV05Error, match="extra or missing"):
        build_b1_issue_record(
            CONTRACT_RAW,
            bundle_raw,
            _signal(event=True),
            _vehicle_ledger([missing_lane], [plan["vehicle_id"]]),
            _empty_decisions(bundle_raw),
        )


def test_internal_active_partition_cannot_overlap_not_departed_set(
    bundle_raw: bytes,
    bundle: dict[str, Any],
) -> None:
    internal = _internal_vehicle_records_for_all_movements(bundle)[0]
    with pytest.raises(BehaviourControllerV05Error, match="set relation"):
        build_b1_issue_record(
            CONTRACT_RAW,
            bundle_raw,
            _signal(event=True),
            _vehicle_ledger([internal], []),
            _empty_decisions(bundle_raw),
        )


def test_fixed_mapping_authority_drift_is_not_caller_selectable(
    monkeypatch: pytest.MonkeyPatch,
    bundle_raw: bytes,
) -> None:
    monkeypatch.setattr(
        controller_module,
        "_FIXED_MOVEMENT_VIA_RECORDS",
        tuple(reversed(controller_module._FIXED_MOVEMENT_VIA_RECORDS)),
    )
    with pytest.raises(BehaviourControllerV05Error, match="authority drifted"):
        verify_behaviour_inputs(CONTRACT_RAW, bundle_raw)


def test_unpaired_surrogate_is_normalized_to_controller_error() -> None:
    with pytest.raises(BehaviourControllerV05Error, match="canonical JSON data"):
        CanonicalRecord(
            kind="surrogate counterexample",
            canonical_json_bytes=b'{"value":"\\ud800"}\n',
        )
def test_module_has_no_forbidden_runtime_imports_or_calls() -> None:
    source = MODULE_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".", 1)[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".", 1)[0])
    assert roots.isdisjoint(
        {"random", "numpy", "traci", "libsumo", "sumolib", "subprocess", "socket"}
    )
    assert "simulationStep" not in source
    assert "setRoute(" not in source
    assert "getRoute(" not in source
    assert "__import__" not in source
    assert "importlib" not in source
    assert "exec(" not in source
    assert "eval(" not in source
    assert "getattr(" not in source


def test_all_created_files_are_utf8_lf_no_bom() -> None:
    for path in (MODULE_PATH, Path(__file__)):
        raw = path.read_bytes()
        assert not raw.startswith(bytes((0xEF, 0xBB, 0xBF)))
        assert b"\r" not in raw
        assert raw.endswith(b"\n")

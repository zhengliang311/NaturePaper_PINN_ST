from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import sys
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
COLLECTOR_PATH = ROOT / "scripts" / "sumo" / "collect_server_db_sv07_12_v01.py"
VERIFIER_PATH = ROOT / "scripts" / "sumo" / "verify_server_db_sv07_12_v01.py"
CONTRACT_PATH = ROOT / "configs" / "physics" / "t2_db_sv07_12_server_contract_v0.1.json"


def _load(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


collector = _load(COLLECTOR_PATH, "test_dbsv0712_collector")
verifier = _load(VERIFIER_PATH, "test_dbsv0712_verifier")


def _context(session_id: str) -> dict[str, object]:
    return {
        "collector_sha256": "1" * 64,
        "contract_sha256": "2" * 64,
        "domain_scope": verifier.DOMAIN_SCOPE,
        "network_sha256": "3" * 64,
        "role_id": verifier.REFERENCE_ROLE,
        "run_id": "dbsv0712-test-run",
        "runtime_attestation_sha256": "4" * 64,
        "schema_version": verifier.CONTEXT_SCHEMA_VERSION,
        "session_id": session_id,
        "source_commit": "5" * 40,
        "tls_evidence_sha256": "6" * 64,
    }


def _db07_trace(
    tmp_path: Path,
    *,
    invalid_step_return: bool = False,
    raw_mean_speed_consumed: bool = False,
) -> Any:
    trace_path = tmp_path / "logical_trace.jsonl"
    recorder = collector.TraceRecorder(
        trace_path,
        _context("SV07_08_PREVIOUS_STEP_EMPTY_EDGE"),
    )

    def call(operation: str, time_ms: int, result: object, *arguments: object) -> None:
        recorder.call(operation, time_ms, lambda *_: result, *arguments)

    call("traci.simulation.getTime", 0, 0.0)
    call("traci.edge.getLastStepVehicleNumber", 0, 0, "l_w")
    call("traci.edge.getLastStepMeanSpeed", 0, float("nan"), "l_w")
    call("traci.edge.getLastStepVehicleIDs", 0, [], "l_w")
    call("traci.simulationStep", 500, None if invalid_step_return else [], 0.5)
    call("traci.simulation.getTime", 500, 0.5)
    call("traci.simulation.getDepartedIDList", 500, [verifier.PREVIOUS_STEP_ID])
    call("traci.simulation.getArrivedIDList", 500, [])
    call("traci.vehicle.getIDList", 500, [verifier.PREVIOUS_STEP_ID])
    ledger_sha = recorder.marker(
        "controller.ledger.flush",
        500,
        arguments={"time_ms": 500},
        result={
            "active_ids": [verifier.PREVIOUS_STEP_ID],
            "arrived_step_ids": [],
            "cumulative_departed_ids": [verifier.PREVIOUS_STEP_ID],
            "departed_step_ids": [verifier.PREVIOUS_STEP_ID],
        },
    )
    call("traci.edge.getLastStepVehicleNumber", 500, 1, "l_w")
    call("traci.edge.getLastStepMeanSpeed", 500, 0.0, "l_w")
    call(
        "traci.edge.getLastStepVehicleIDs",
        500,
        [verifier.PREVIOUS_STEP_ID],
        "l_w",
    )
    call("traci.vehicle.getSpeed", 500, 0.0, verifier.PREVIOUS_STEP_ID)
    recorder.marker(
        "controller.previous_step_sample.flush",
        500,
        arguments={"edge_id": "l_w", "sample_time_ms": 500},
        result={
            "completed_interval_ms": [0, 500],
            "count": 1,
            "ledger_receipt_sha256": ledger_sha,
            "mean_speed_binary64": (0.0).hex(),
            "vehicle_ids": [verifier.PREVIOUS_STEP_ID],
            "vehicle_speed_binary64": (0.0).hex(),
        },
    )
    call("traci.edge.getLastStepVehicleNumber", 500, 0, "u_e")
    call("traci.edge.getLastStepMeanSpeed", 500, float("nan"), "u_e")
    recorder.marker(
        "controller.production.empty_edge_fallback.flush",
        500,
        arguments={"edge_id": "u_e", "sample_time_ms": 500},
        result={
            "count": 0,
            "fallback_300m_travel_time_us": 21_598_272,
            "fallback_500m_travel_time_us": 35_997_120,
            "normalized_mean_speed": None,
            "production_function": "occupied_sample_travel_time_us",
            "raw_mean_speed_binary64": "nan",
            "raw_mean_speed_consumed": raw_mean_speed_consumed,
        },
    )
    recorder.close()
    return verifier.parse_logical_trace_bytes(
        (tmp_path / "context.json").read_bytes(),
        trace_path.read_bytes(),
    )


def _fake_trace(operations: list[tuple[str, int]]) -> Any:
    calls = []
    for index, (operation, time_ms) in enumerate(operations, start=1):
        calls.append(
            verifier.TraceCall(
                index,
                2 * index - 1,
                f"{2 * index - 1:064x}",
                operation,
                time_ms,
                [],
                2 * index,
                f"{2 * index:064x}",
                None,
            )
        )
    return verifier.ParsedTrace(
        tuple(calls),
        MappingProxyType({}),
        "0" * 64,
        "0" * 64,
        2 * len(calls),
    )


def _authoritative_lane_lengths() -> dict[str, float]:
    rows = ["<net>"]
    for edge_id, lane_ids in verifier.EXTERNAL_LANES.items():
        length = 300.0 if edge_id.startswith("x") else 500.0
        for lane_id in sorted(lane_ids):
            rows.append(f'<lane id="{lane_id}" length="{length:.2f}"/>')
    for lane_id in sorted(verifier.INTERNAL_LANE_BY_ROAD.values()):
        rows.append(f'<lane id="{lane_id}" length="8.00"/>')
    rows.append("</net>")
    return dict(verifier._compiled_lane_lengths("\n".join(rows).encode()))


def _route_trace(
    route_id: str = "LL_DIRECT",
    *,
    event_lane_history: tuple[str, str] | None = None,
    active_before_departure: bool = False,
    depart_late: bool = False,
    omit_internal: bool = False,
    omit_terminal_internal: bool = False,
    progress_step_m: float = 6.0,
    unexpected_road: bool = False,
    wrong_movement_lane: bool = False,
) -> tuple[Any, dict[str, float]]:
    calls = []
    call_index = 0

    def add(operation: str, time_ms: int, arguments: object, result: object) -> Any:
        nonlocal call_index
        call_index += 1
        call = verifier.TraceCall(
            call_index,
            2 * call_index - 1,
            f"{2 * call_index - 1:064x}",
            operation,
            time_ms,
            arguments,
            2 * call_index,
            f"{2 * call_index:064x}",
            result,
        )
        calls.append(call)
        return call

    vehicle_id = f"dbsv_route_{route_id}"
    route = list(verifier.ROUTES[route_id])
    frozen_history = verifier.EVENT_LANE_TRANSITIONS[route_id]
    if event_lane_history is None:
        event_lane_history = frozen_history if frozen_history else None
    roads = list(verifier._route_road_sequence(route_id))
    segment_lengths = {
        road_id: (8.0 if road_id.startswith(":") else 300.0 if road_id.startswith("x") else 500.0)
        for road_id in roads
    }
    incoming_lanes: dict[str, str] = {}
    outgoing_lanes: dict[str, str] = {}
    for from_edge, to_edge in zip(route, route[1:], strict=False):
        internal_road = verifier._internal_road_between(from_edge, to_edge)
        from_lane, to_lane = verifier.MOVEMENT_LANES_BY_INTERNAL_ROAD[internal_road]
        outgoing_lanes[from_edge] = from_lane
        incoming_lanes[to_edge] = to_lane

    def external_lane(road_id: str, lane_position: float) -> str:
        if road_id == "u_c" and event_lane_history is not None:
            return (
                event_lane_history[0]
                if lane_position < segment_lengths[road_id] / 2.0
                else event_lane_history[-1]
            )
        incoming = incoming_lanes.get(road_id)
        outgoing = outgoing_lanes.get(road_id)
        if incoming is not None and outgoing is not None and incoming != outgoing:
            return incoming if lane_position < segment_lengths[road_id] / 2.0 else outgoing
        return outgoing or incoming or sorted(verifier.EXTERNAL_LANES[road_id])[0]

    state_rows: list[tuple[str, str, int, float, float]] = []
    total_length = sum(segment_lengths.values())
    global_progress = 6.0
    while global_progress < total_length:
        segment_start = 0.0
        for road_id in roads:
            length = segment_lengths[road_id]
            if global_progress < segment_start + length:
                lane_position = global_progress - segment_start
                if road_id.startswith(":"):
                    lane_id = verifier.INTERNAL_LANE_BY_ROAD[road_id]
                    route_index = route.index(verifier.INTERNAL_ADJACENCY[road_id][0])
                else:
                    lane_id = external_lane(road_id, lane_position)
                    route_index = route.index(road_id)
                state_rows.append((road_id, lane_id, route_index, lane_position, length))
                break
            segment_start += length
        global_progress += progress_step_m
    if omit_internal:
        omitted_road = next(road_id for road_id in roads if road_id.startswith(":"))
        state_rows = [row for row in state_rows if row[0] != omitted_road]
    if wrong_movement_lane:
        first_internal = next(road_id for road_id in roads if road_id.startswith(":"))
        from_edge = verifier.INTERNAL_ADJACENCY[first_internal][0]
        required_lane = verifier.MOVEMENT_LANES_BY_INTERNAL_ROAD[first_internal][0]
        alternative = next(
            lane_id for lane_id in verifier.EXTERNAL_LANES[from_edge] if lane_id != required_lane
        )
        last_index = max(index for index, row in enumerate(state_rows) if row[0] == from_edge)
        road_id, _lane_id, route_index, lane_position, length = state_rows[last_index]
        state_rows[last_index] = (road_id, alternative, route_index, lane_position, length)
    if unexpected_road:
        mutation_index = next(
            index for index, row in enumerate(state_rows) if not row[0].startswith(":")
        )
        _road_id, lane_id, route_index, lane_position, length = state_rows[mutation_index]
        state_rows[mutation_index] = ("evil", lane_id, route_index, lane_position, length)
    lane_lengths = {lane_id: length for _, lane_id, _, _, length in state_rows}
    observed_event_lanes = [lane_id for road_id, lane_id, _, _, _ in state_rows if road_id == "u_c"]
    observed_external_roads = verifier._collapsed(
        [road_id for road_id, _, _, _, _ in state_rows if not road_id.startswith(":")]
    )
    observed_internal_roads = verifier._collapsed(
        [road_id for road_id, _, _, _, _ in state_rows if road_id.startswith(":")]
    )
    cumulative: list[str] = []
    state_offset = 1 if depart_late else 0
    terminal_time_ms = 500 * (len(state_rows) + state_offset + 1)
    for step_index, time_ms in enumerate(range(500, terminal_time_ms + 1, 500)):
        departure_time_ms = 1_000 if depart_late else 500
        departed = [vehicle_id] if time_ms == departure_time_ms else []
        if departed:
            cumulative.extend(departed)
        arrived = [vehicle_id] if time_ms == terminal_time_ms else []
        active = [] if arrived or (depart_late and time_ms == 500) else [vehicle_id]
        if active_before_departure and time_ms == 500:
            departed = []
            cumulative.clear()
            active = [vehicle_id]
        add("traci.simulationStep", time_ms, [time_ms / 1000.0], [])
        add("traci.simulation.getTime", time_ms, [], time_ms / 1000.0)
        add("traci.simulation.getDepartedIDList", time_ms, [], departed)
        add("traci.simulation.getArrivedIDList", time_ms, [], arrived)
        add("traci.vehicle.getIDList", time_ms, [], active)
        ledger = add(
            "controller.ledger.flush",
            time_ms,
            {"time_ms": time_ms},
            {
                "active_ids": active,
                "arrived_step_ids": arrived,
                "cumulative_departed_ids": list(cumulative),
                "departed_step_ids": departed,
            },
        )
        add("traci.simulation.getStartingTeleportIDList", time_ms, [], [])
        add("traci.simulation.getEndingTeleportIDList", time_ms, [], [])
        if active:
            state_index = step_index - state_offset
            road_id, lane_id, route_index, lane_position, lane_length = state_rows[state_index]
            add("traci.vehicle.getRoadID", time_ms, [vehicle_id], road_id)
            add("traci.vehicle.getLaneID", time_ms, [vehicle_id], lane_id)
            add("traci.vehicle.getRouteIndex", time_ms, [vehicle_id], route_index)
            add("traci.vehicle.getLanePosition", time_ms, [vehicle_id], lane_position)
            add("traci.lane.getLength", time_ms, [lane_id], lane_length)
            add("traci.vehicle.getRoute", time_ms, [vehicle_id], route)
            add(
                "controller.route_state.flush",
                time_ms,
                {"route_id": route_id, "vehicle_id": vehicle_id},
                {
                    "lane_id": lane_id,
                    "lane_length_binary64": lane_length.hex(),
                    "lane_position_binary64": lane_position.hex(),
                    "ledger_receipt_sha256": ledger.receipt_sha256,
                    "road_id": road_id,
                    "route_edge_ids": route,
                    "route_index": route_index,
                },
            )
    terminal_result = {
        "arrived_count": 1,
        "collapsed_event_lane_ids": verifier._collapsed(observed_event_lanes),
        "collapsed_external_edge_ids": observed_external_roads,
        "collapsed_internal_road_ids": observed_internal_roads,
        "departed_count": 1,
        "expected_edge_ids": route,
        "rejection_count": 0,
        "route_error_count": 0,
        "stuck_count": 0,
        "teleport_count": 0,
        "terminal_time_ms": terminal_time_ms,
        "unexpected_removal_count": 0,
    }
    if omit_terminal_internal:
        del terminal_result["collapsed_internal_road_ids"]
    add(
        "controller.route_terminal.flush",
        terminal_time_ms,
        {"route_id": route_id, "vehicle_id": vehicle_id},
        terminal_result,
    )
    return (
        verifier.ParsedTrace(
            tuple(calls),
            MappingProxyType({}),
            "0" * 64,
            calls[-1].receipt_sha256,
            2 * len(calls),
        ),
        lane_lengths,
    )


def _pending_trace() -> Any:
    calls: list[Any] = []

    def add(operation: str, time_ms: int, arguments: object, result: object) -> Any:
        call_index = len(calls) + 1
        call = verifier.TraceCall(
            call_index,
            2 * call_index - 1,
            f"{2 * call_index - 1:064x}",
            operation,
            time_ms,
            arguments,
            2 * call_index,
            f"{2 * call_index:064x}",
            result,
        )
        calls.append(call)
        return call

    add("traci.simulation.getTime", 0, [], 0.0)
    add("traci.vehicle.getLoadedIDList", 0, [], [verifier.PENDING_ID])
    add("traci.simulationStep", verifier.ISSUE_MS, [1560.0], [])
    add("traci.simulation.getTime", verifier.ISSUE_MS, [], 1560.0)
    add("traci.simulation.getDepartedIDList", verifier.ISSUE_MS, [], [])
    add("traci.simulation.getArrivedIDList", verifier.ISSUE_MS, [], [])
    add("traci.vehicle.getIDList", verifier.ISSUE_MS, [], [])
    issue_ledger = add(
        "controller.ledger.flush",
        verifier.ISSUE_MS,
        {"time_ms": verifier.ISSUE_MS},
        {
            "active_ids": [],
            "arrived_step_ids": [],
            "cumulative_departed_ids": [],
            "departed_step_ids": [],
        },
    )
    add(
        "controller.pending_snapshot.flush",
        verifier.ISSUE_MS,
        {"time_ms": verifier.ISSUE_MS},
        {
            "loaded_ids": [verifier.PENDING_ID],
            "pending_ids": [verifier.PENDING_ID],
            "vehicle_mutator_call_count": 0,
        },
    )
    issue_marker = add(
        "controller.production.b1_issue.flush",
        verifier.ISSUE_MS,
        {"ledger_receipt_sha256": issue_ledger.receipt_sha256},
        {"artifact_sha256": "a" * 64, "pending_vehicle_is_deferred": True},
    )
    departure_time_ms = 1_560_500
    add("traci.simulationStep", departure_time_ms, [1560.5], [])
    add("traci.simulation.getTime", departure_time_ms, [], 1560.5)
    add("traci.simulation.getDepartedIDList", departure_time_ms, [], [verifier.PENDING_ID])
    add("traci.simulation.getArrivedIDList", departure_time_ms, [], [])
    add("traci.vehicle.getIDList", departure_time_ms, [], [verifier.PENDING_ID])
    departure_ledger = add(
        "controller.ledger.flush",
        departure_time_ms,
        {"time_ms": departure_time_ms},
        {
            "active_ids": [verifier.PENDING_ID],
            "arrived_step_ids": [],
            "cumulative_departed_ids": [verifier.PENDING_ID],
            "departed_step_ids": [verifier.PENDING_ID],
        },
    )
    old_route = list(verifier.ROUTES["LU_VIA_X1"])
    target_route = list(verifier.ROUTES["LU_VIA_X2"])
    add("traci.vehicle.getRoadID", departure_time_ms, [verifier.PENDING_ID], "l_w")
    add("traci.vehicle.getLaneID", departure_time_ms, [verifier.PENDING_ID], "l_w_1")
    add("traci.vehicle.getRouteIndex", departure_time_ms, [verifier.PENDING_ID], 0)
    add("traci.vehicle.getLanePosition", departure_time_ms, [verifier.PENDING_ID], 0.0)
    add("traci.vehicle.getRoute", departure_time_ms, [verifier.PENDING_ID], old_route)
    deferred_marker = add(
        "controller.production.b1_deferred_decision.flush",
        departure_time_ms,
        {
            "departure_ledger_receipt_sha256": departure_ledger.receipt_sha256,
            "issue_marker_sha256": issue_marker.receipt_sha256,
        },
        {
            "artifact_sha256": "b" * 64,
            "mutator_required": True,
            "target_edge_ids": target_route,
            "vehicle_id": verifier.PENDING_ID,
        },
    )
    add(
        "traci.vehicle.setRoute",
        departure_time_ms,
        [verifier.PENDING_ID, target_route],
        None,
    )
    add("traci.vehicle.getRoute", departure_time_ms, [verifier.PENDING_ID], target_route)
    add(
        "controller.production.post_departure_mutation.flush",
        departure_time_ms,
        {"deferred_decision_marker_sha256": deferred_marker.receipt_sha256},
        {
            "departure_ledger_receipt_sha256": departure_ledger.receipt_sha256,
            "readback_edge_ids": target_route,
            "set_route_edge_ids": target_route,
            "vehicle_id": verifier.PENDING_ID,
        },
    )
    return verifier.ParsedTrace(
        tuple(calls),
        MappingProxyType({}),
        "0" * 64,
        calls[-1].receipt_sha256,
        2 * len(calls),
    )


def _single_ledger_trace(
    *,
    departed: list[str],
    arrived: list[str],
    active: list[str],
    cumulative_departed: list[str],
) -> Any:
    operations = (
        ("traci.simulation.getDepartedIDList", departed),
        ("traci.simulation.getArrivedIDList", arrived),
        ("traci.vehicle.getIDList", active),
    )
    calls = [
        verifier.TraceCall(
            index,
            2 * index - 1,
            f"{2 * index - 1:064x}",
            operation,
            verifier.ISSUE_MS,
            [],
            2 * index,
            f"{2 * index:064x}",
            result,
        )
        for index, (operation, result) in enumerate(operations, start=1)
    ]
    calls.append(
        verifier.TraceCall(
            4,
            7,
            f"{7:064x}",
            "controller.ledger.flush",
            verifier.ISSUE_MS,
            {"time_ms": verifier.ISSUE_MS},
            8,
            f"{8:064x}",
            {
                "active_ids": active,
                "arrived_step_ids": arrived,
                "cumulative_departed_ids": cumulative_departed,
                "departed_step_ids": departed,
            },
        )
    )
    return verifier.ParsedTrace(
        tuple(calls),
        MappingProxyType({}),
        "0" * 64,
        calls[-1].receipt_sha256,
        2 * len(calls),
    )


def _issued_role(role_id: str, *, network_sha: str) -> Any:
    return verifier.VerifiedServerRoleDiagnostic(
        archive_sha256=("a" if role_id == verifier.REFERENCE_ROLE else "b") * 64,
        collector_sha256="c" * 64,
        contract_sha256="d" * 64,
        network_sha256=network_sha,
        production_bundle_sha256="e" * 64,
        program_id="OFFSET_0",
        role_id=role_id,
        run_id="shared-run",
        source_commit="f" * 40,
        upstream_tls_run_id="shared-tls-run",
        session_trace_sha256=(),
        _validation_seal=verifier._SEAL,
    )


def test_collector_is_server_guarded_and_verifier_is_traci_free() -> None:
    for path in (COLLECTOR_PATH, VERIFIER_PATH):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        assert not any(
            isinstance(node, ast.Import | ast.ImportFrom)
            and (
                any(alias.name == "traci" for alias in node.names)
                if isinstance(node, ast.Import)
                else node.module == "traci"
            )
            for node in ast.walk(tree)
        )
    collector_source = COLLECTOR_PATH.read_text(encoding="utf-8")
    verifier_source = VERIFIER_PATH.read_text(encoding="utf-8")
    assert "SERVER_ONLY_TRAFFIC_EXECUTION_AUTHORIZED" in collector_source
    assert '__import__("traci")' in collector_source
    assert '__import__("traci")' not in verifier_source
    assert "simulationStep(" not in verifier_source


def test_contract_is_fixed_not_run_hold_and_machine_effect_is_blocked() -> None:
    raw = CONTRACT_PATH.read_bytes()
    contract = json.loads(raw)
    assert raw == verifier._canonical_json(contract)
    assert contract["schema_version"] == verifier.CONTRACT_SCHEMA_VERSION
    verifier._validate_contract(contract)
    assert [row["status"] for row in contract["gates"]] == ["NOT_RUN"] * 6
    assert (
        contract["formal_admission_policy"]["formal_DB_SV07_through_DB_SV12_admission_passed"]
        is False
    )
    assert contract["formal_admission_policy"]["machine_effect_claim_authorized"] is False
    assert "MACHINE_EFFECT_NOT_IDENTIFIABLE_FROM_CONFOUNDED_ROLE_PAIR" in verifier.FORMAL_BLOCKERS


def test_exact_integer_half_even_fallback_vectors() -> None:
    assert verifier.exact_free_flow_time_us(300_000_000) == 21_598_272
    assert verifier.exact_free_flow_time_us(500_000_000) == 35_997_120
    assert verifier._round_half_even_ratio(5, 2) == 2
    assert verifier._round_half_even_ratio(7, 2) == 4


def test_db07_db08_raw_replay_and_native_trace_are_exact(tmp_path: Path) -> None:
    trace = _db07_trace(tmp_path)
    result = verifier.audit_previous_step_and_empty_edge(trace)
    assert result["db_sv07_raw_replay_check_passed"] is True
    assert result["db_sv08_raw_replay_check_passed"] is True
    native = verifier.expected_native_trace_bytes(trace)
    assert native.endswith(b"traci.close()\n")
    assert b"controller." not in native


def test_logical_trace_hash_mutation_is_rejected(tmp_path: Path) -> None:
    _db07_trace(tmp_path)
    context_raw = (tmp_path / "context.json").read_bytes()
    raw = bytearray((tmp_path / "logical_trace.jsonl").read_bytes())
    raw[-3] = ord("0") if raw[-3] != ord("0") else ord("1")
    with pytest.raises(verifier.VerificationError):
        verifier.parse_logical_trace_bytes(context_raw, bytes(raw))


def test_empty_edge_raw_mean_speed_cannot_be_consumed(tmp_path: Path) -> None:
    trace = _db07_trace(tmp_path, raw_mean_speed_consumed=True)
    with pytest.raises(verifier.VerificationError, match="safely ignore"):
        verifier.audit_previous_step_and_empty_edge(trace)


def test_subscription_free_simulation_step_requires_exact_empty_list(tmp_path: Path) -> None:
    trace = _db07_trace(tmp_path, invalid_step_return=True)
    with pytest.raises(verifier.VerificationError, match="simulation step"):
        verifier.audit_previous_step_and_empty_edge(trace)


def test_vehicle_mutator_before_departed_receipt_is_rejected() -> None:
    trace = _fake_trace([("traci.vehicle.setRoute", 1_560_000)])
    trace.calls[0].arguments.append("veh_future")
    trace.calls[0].arguments.append(["l_w", "l_c", "l_e"])
    with pytest.raises(verifier.VerificationError, match="precedes"):
        verifier._assert_mutators_follow_departure(trace)


def test_db10_all_departure_state_and_mutation_calls_require_1560500_ms() -> None:
    trace = _pending_trace()
    result = verifier.audit_pending_mutation(trace)
    assert result["db_sv10_raw_replay_check_passed"] is True
    bad_calls = tuple(
        replace(call, time_ms=0) if 16 <= index <= 24 else call
        for index, call in enumerate(trace.calls)
    )
    bad_trace = replace(trace, calls=bad_calls)
    with pytest.raises(verifier.VerificationError, match="logical times"):
        verifier.audit_pending_mutation(bad_trace)
    argument_calls = list(trace.calls)
    argument_calls[11] = replace(argument_calls[11], arguments=["forged"])
    with pytest.raises(verifier.VerificationError, match="departure step/time"):
        verifier.audit_pending_mutation(replace(trace, calls=tuple(argument_calls)))


def test_ledger_rejects_active_before_departure_and_ghost_vehicle() -> None:
    active_before_departure = _single_ledger_trace(
        departed=[],
        arrived=[],
        active=[verifier.CANARY_ID],
        cumulative_departed=[],
    )
    with pytest.raises(verifier.VerificationError, match="departed-minus-arrived"):
        verifier._validate_ledger_chain(
            active_before_departure,
            expected_vehicle_ids={verifier.CANARY_ID},
        )
    ghost = _single_ledger_trace(
        departed=["ghost"],
        arrived=[],
        active=["ghost"],
        cumulative_departed=["ghost"],
    )
    with pytest.raises(verifier.VerificationError, match="outside the isolated session"):
        verifier._validate_ledger_chain(ghost, expected_vehicle_ids={verifier.CANARY_ID})


def test_ledger_raw_getters_reject_any_forged_argument() -> None:
    trace = _single_ledger_trace(
        departed=[verifier.CANARY_ID],
        arrived=[],
        active=[verifier.CANARY_ID],
        cumulative_departed=[verifier.CANARY_ID],
    )
    for getter_index in range(3):
        calls = list(trace.calls)
        calls[getter_index] = replace(calls[getter_index], arguments=["forged"])
        with pytest.raises(verifier.VerificationError, match="unexpectedly have arguments"):
            verifier._validate_ledger_chain(
                replace(trace, calls=tuple(calls)),
                expected_vehicle_ids={verifier.CANARY_ID},
            )


def test_ledger_arrival_requires_a_prior_departure_receipt() -> None:
    same_step_departure_and_arrival = _single_ledger_trace(
        departed=[verifier.CANARY_ID],
        arrived=[verifier.CANARY_ID],
        active=[],
        cumulative_departed=[verifier.CANARY_ID],
    )
    with pytest.raises(verifier.VerificationError, match="prior departure receipt"):
        verifier._validate_ledger_chain(
            same_step_departure_and_arrival,
            expected_vehicle_ids={verifier.CANARY_ID},
        )


def test_event_adapter_and_issue_getters_reject_zero_time_replay() -> None:
    adapter_operations = [
        "traci.lane.setDisallowed",
        "traci.lane.setAllowed",
        "traci.lane.setMaxSpeed",
        "traci.lane.getAllowed",
        "traci.lane.getDisallowed",
        "traci.lane.getMaxSpeed",
        "traci.vehicle.updateBestLanes",
    ]
    issue_operations = [
        "traci.vehicle.getRoadID",
        "traci.vehicle.getLaneID",
        "traci.vehicle.getRouteIndex",
        "traci.vehicle.getLanePosition",
        "traci.vehicle.getRoute",
    ]
    adapter_calls = _fake_trace([(operation, 0) for operation in adapter_operations]).calls
    issue_calls = _fake_trace([(operation, 0) for operation in issue_operations]).calls
    with pytest.raises(verifier.VerificationError, match="logical times"):
        verifier._require_calls_at_time(
            adapter_calls,
            verifier.EVENT_MS,
            name="event adapter red-team replay",
        )
    with pytest.raises(verifier.VerificationError, match="logical times"):
        verifier._require_calls_at_time(
            issue_calls,
            verifier.ISSUE_MS,
            name="issue getter red-team replay",
        )


def test_event_setter_before_same_time_sample_marker_is_rejected() -> None:
    valid = [
        ("controller.ledger.flush", verifier.EVENT_MS),
        ("controller.edge_samples.flush", verifier.EVENT_MS),
        ("traci.lane.setDisallowed", verifier.EVENT_MS),
        ("controller.ledger.flush", verifier.ISSUE_MS),
        ("controller.production.b2_epoch.flush", verifier.ISSUE_MS),
        ("controller.production.b1_issue.flush", verifier.ISSUE_MS),
        ("controller.production.b2_active_decisions.flush", verifier.ISSUE_MS),
    ]
    verifier._assert_event_boundary_marker_order(_fake_trace(valid))
    reordered = [valid[0], valid[2], valid[1], *valid[3:]]
    with pytest.raises(verifier.VerificationError, match="mutator precedes"):
        verifier._assert_event_boundary_marker_order(_fake_trace(reordered))


def test_db11_replays_all_external_states_and_rejects_unknown_road() -> None:
    trace, _ = _route_trace()
    authoritative = _authoritative_lane_lengths()
    result = verifier.audit_route_completion(
        trace,
        "LL_DIRECT",
        expected_lane_lengths=authoritative,
    )
    assert result["db_sv11_raw_replay_check_passed"] is True
    bad_trace, _ = _route_trace(unexpected_road=True)
    with pytest.raises(verifier.VerificationError, match="external road/lane/index"):
        verifier.audit_route_completion(
            bad_trace,
            "LL_DIRECT",
            expected_lane_lengths=authoritative,
        )


@pytest.mark.parametrize(
    ("trace_kwargs", "message"),
    [
        ({"omit_internal": True}, "omits, repeats, or jumps"),
        ({"wrong_movement_lane": True}, "movement-lane binding"),
        ({"progress_step_m": 7.0}, "unreachable|nonphysical"),
        ({"omit_terminal_internal": True}, "terminal marker"),
        ({"depart_late": True}, "isolated departure"),
        ({"active_before_departure": True}, "departed-minus-arrived"),
    ],
)
def test_db11_redteam_impossible_or_incomplete_routes_are_rejected(
    trace_kwargs: dict[str, object],
    message: str,
) -> None:
    trace, _ = _route_trace(**trace_kwargs)
    with pytest.raises(verifier.VerificationError, match=message):
        verifier.audit_route_completion(
            trace,
            "LL_DIRECT",
            expected_lane_lengths=_authoritative_lane_lengths(),
        )


@pytest.mark.parametrize("route_id", list(verifier.ROUTES))
def test_db11_all_eight_isolated_routes_pass_compiled_lane_map(route_id: str) -> None:
    trace, _ = _route_trace(route_id)
    result = verifier.audit_route_completion(
        trace,
        route_id,
        expected_lane_lengths=_authoritative_lane_lengths(),
    )
    assert result["route_id"] == route_id
    assert result["db_sv11_raw_replay_check_passed"] is True


@pytest.mark.parametrize(
    ("route_id", "expected_history"),
    [
        ("LL_VIA_UPPER", ("u_c_0", "u_c_0")),
        ("LU_VIA_X1", ("u_c_0", "u_c_1")),
        ("UL_VIA_X2", ("u_c_1", "u_c_0")),
        ("UU_DIRECT", ("u_c_1", "u_c_1")),
    ],
)
def test_db11_all_four_uc_histories_use_compiled_lane_lengths(
    route_id: str,
    expected_history: tuple[str, str],
) -> None:
    trace, _ = _route_trace(route_id)
    lane_lengths = _authoritative_lane_lengths()
    assert all(lane_id in lane_lengths for lane_id in expected_history)
    result = verifier.audit_route_completion(
        trace,
        route_id,
        expected_lane_lengths=lane_lengths,
    )
    assert result["event_lane_transition"] == list(expected_history)
    mutated_lengths = dict(lane_lengths)
    mutated_lengths[expected_history[0]] += 0.25
    with pytest.raises(verifier.VerificationError, match="state type/bounds/route"):
        verifier.audit_route_completion(
            trace,
            route_id,
            expected_lane_lengths=mutated_lengths,
        )


def test_db11_lane_history_mutation_is_rejected() -> None:
    trace, _ = _route_trace(
        "LU_VIA_X1",
        event_lane_history=("u_c_0", "u_c_0"),
    )
    with pytest.raises(verifier.VerificationError, match="movement-lane|lane transition"):
        verifier.audit_route_completion(
            trace,
            "LU_VIA_X1",
            expected_lane_lengths=_authoritative_lane_lengths(),
        )


def test_compiled_network_lane_map_is_complete_and_exact_binary64() -> None:
    lane_lengths = _authoritative_lane_lengths()
    required = set().union(
        *verifier.EXTERNAL_LANES.values(),
        verifier.INTERNAL_LANE_BY_ROAD.values(),
    )
    assert required.issubset(lane_lengths)
    assert lane_lengths["u_c_0"].hex() == (500.0).hex()
    assert lane_lengths["x1_up_0"].hex() == (300.0).hex()


def test_cross_machine_pair_is_compatibility_only_not_a_machine_effect() -> None:
    reference = _issued_role(verifier.REFERENCE_ROLE, network_sha="1" * 64)
    compatibility = _issued_role(verifier.COMPATIBILITY_ROLE, network_sha="2" * 64)
    result = verifier.aggregate_server_cross_environment(reference, compatibility)
    assert result.status == "COMPATIBILITY_DIAGNOSTIC_COMPLETE"
    assert result.machine_effect_identifiable is False
    assert result.scientific_replicate_count == 0
    assert result.formal_admission_passed is False
    assert set(result.formal_gate_statuses) == {
        (f"DB-SV{index:02d}", "NOT_RUN") for index in range(7, 13)
    }
    with pytest.raises(verifier.VerificationError, match="role order"):
        verifier.aggregate_server_cross_environment(compatibility, reference)


def test_failure_archive_can_only_preserve_not_run_hold(tmp_path: Path) -> None:
    raw = collector._failure_archive(
        tmp_path / "failure-work",
        error=RuntimeError("synthetic bounded failure"),
        spec_raw=b"{}\n",
    )
    result = verifier.verify_failure_archive_bytes(raw)
    assert result.status == "FAIL_HOLD"
    assert result.first_step_action == "HOLD"
    assert result.formal_admission_passed is False
    assert all(status == "NOT_RUN" for _, status in result.formal_gate_statuses)


def test_implementation_bindings_match_exact_current_bytes() -> None:
    contract = json.loads(CONTRACT_PATH.read_bytes())
    bindings = contract["implementation_bindings"]
    expected = {
        "collector": COLLECTOR_PATH,
        "independent_verifier": VERIFIER_PATH,
    }
    assert set(bindings) == set(expected)
    for name, path in expected.items():
        raw = path.read_bytes()
        assert bindings[name] == {
            "byte_count": len(raw),
            "path": path.relative_to(ROOT).as_posix(),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }


def test_verifier_issued_objects_cannot_claim_formal_pass() -> None:
    with pytest.raises(TypeError, match="verifier-issued"):
        verifier.VerifiedServerRoleDiagnostic(
            archive_sha256="a" * 64,
            collector_sha256="b" * 64,
            contract_sha256="c" * 64,
            network_sha256="d" * 64,
            production_bundle_sha256="e" * 64,
            program_id="OFFSET_0",
            role_id=verifier.REFERENCE_ROLE,
            run_id="run",
            source_commit="f" * 40,
            upstream_tls_run_id="tls-run",
            session_trace_sha256=(),
        )
    issued = _issued_role(verifier.REFERENCE_ROLE, network_sha="1" * 64)
    payload = verifier._diagnostic_payload(issued)
    assert payload["formal_admission_passed"] is False
    assert payload["first_step_action"] == "HOLD"
    assert {status for _, status in payload["formal_gate_statuses"]} == {"NOT_RUN"}

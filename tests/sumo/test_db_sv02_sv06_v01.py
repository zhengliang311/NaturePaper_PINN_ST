from __future__ import annotations

import ast
import hashlib
import json
import xml.etree.ElementTree as ET
from collections.abc import Iterable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

import cascade_pinn.sumo.db_sv02_sv06_v01 as subject

ROOT = Path(__file__).resolve().parents[2]
CONTRACT_PATH = ROOT / "configs" / "physics" / "t2_db_sv02_sv06_server_contract_v0.1.json"
COLLECTOR_PATH = ROOT / "scripts" / "sumo" / "collect_server_db_sv02_sv06_v01.py"
COMMIT = "1" * 40
CAMPAIGN = "dbsv0206-campaign"
RUN = "dbsv0206-run"


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("ascii")


def _compiled_network(contract: dict[str, Any]) -> bytes:
    lines = ["<net>"]
    for edge_id, lane_ids in sorted(contract["external_lanes_by_edge"].items()):
        lines.append(f'  <edge id="{edge_id}">')
        for lane_id in lane_ids:
            lines.append(
                f'    <lane id="{lane_id}" length="{contract["edge_lengths_m"][edge_id]}"/>'
            )
        lines.append("  </edge>")
    for movement in contract["movements"]:
        lines.extend(
            (
                f'  <edge id="{movement["internal_road_id"]}" function="internal">',
                f'    <lane id="{movement["via_lane_id"]}" length="8.00"/>',
                "  </edge>",
            )
        )
    for movement in contract["movements"]:
        from_index = movement["from_lane"].removeprefix(f"{movement['from_edge']}_")
        to_index = movement["to_lane"].removeprefix(f"{movement['to_edge']}_")
        lines.append(
            f'  <connection from="{movement["from_edge"]}" '
            f'to="{movement["to_edge"]}" fromLane="{from_index}" '
            f'toLane="{to_index}" via="{movement["via_lane_id"]}"/>'
        )
    lines.append("</net>")
    return ("\n".join(lines) + "\n").encode()


def _context(route_id: str, compiled: bytes) -> dict[str, Any]:
    role_id = subject.REFERENCE_ROLE_ID
    return {
        "compiled_network_sha256": hashlib.sha256(compiled).hexdigest(),
        "contract_sha256": subject.CONTRACT_SHA256,
        "fixture_manifest_sha256": "2" * 64,
        "process_id": "pid-123-start-456",
        "role_id": role_id,
        "route_id": route_id,
        "route_xml_sha256": "3" * 64,
        "run_id": RUN,
        "runtime_receipt_sha256": "4" * 64,
        "schema_version": subject.TRACE_CONTEXT_SCHEMA,
        "session_id": f"{RUN}-{route_id}",
        "source_commit": COMMIT,
    }


def _state_calls(
    vehicle_id: str,
    *,
    lane_id: str,
    lane_length: float,
    position: float,
    road_id: str,
    route: Iterable[str],
    route_index: int,
) -> list[tuple[str, tuple[object, ...], object]]:
    return [
        ("vehicle.getRoadID", (vehicle_id,), road_id),
        ("vehicle.getLaneID", (vehicle_id,), lane_id),
        ("vehicle.getRouteIndex", (vehicle_id,), route_index),
        ("vehicle.getLanePosition", (vehicle_id,), position),
        ("lane.getLength", (lane_id,), lane_length),
        ("vehicle.getRoute", (vehicle_id,), tuple(route)),
    ]


def _step_prefix(
    target: float, vehicle_id: str, *, departed: tuple[str, ...] = ()
) -> list[tuple[str, tuple[object, ...], object]]:
    active = (vehicle_id,) if target >= 1.0 else ()
    return [
        ("simulationStep", (target,), []),
        ("simulation.getTime", (), target),
        ("simulation.getDepartedIDList", (), departed),
        ("simulation.getArrivedIDList", (), ()),
        ("simulation.getStartingTeleportIDList", (), ()),
        ("vehicle.getIDList", (), active),
    ]


def _synthetic_calls(
    route_id: str, contract: dict[str, Any]
) -> list[tuple[str, tuple[object, ...], object]]:
    routes = {item["route_id"]: item for item in contract["routes"]}
    movements = {item["movement_id"]: item for item in contract["movements"]}
    route = routes[route_id]
    initial = routes[route["initial_route_id"]]
    target_edges = route["edge_ids"]
    vehicle_id = f"dbsv_{route_id}"
    first = movements[route["movement_ids"][0]]
    calls: list[tuple[str, tuple[object, ...], object]] = [
        ("connection.getVersion", (), (22, "Eclipse SUMO sumo 1.25.0")),
        ("simulation.getTime", (), 0.0),
        ("vehicle.getIDList", (), ()),
        ("simulation.getDepartedIDList", (), ()),
        *_step_prefix(0.5, vehicle_id),
        *_step_prefix(1.0, vehicle_id, departed=(vehicle_id,)),
        ("vehicle.getDeparture", (vehicle_id,), 1.0),
        ("vehicle.getDepartDelay", (vehicle_id,), 0.0),
        *_state_calls(
            vehicle_id,
            lane_id=first["from_lane"],
            lane_length=float(contract["edge_lengths_m"][route["source_edge_id"]]),
            position=10.0,
            road_id=route["source_edge_id"],
            route=initial["edge_ids"],
            route_index=0,
        ),
        ("vehicle.setRoute", (vehicle_id, list(target_edges)), None),
        ("vehicle.getRoute", (vehicle_id,), tuple(target_edges)),
        *_state_calls(
            vehicle_id,
            lane_id=first["from_lane"],
            lane_length=float(contract["edge_lengths_m"][route["source_edge_id"]]),
            position=10.0,
            road_id=route["source_edge_id"],
            route=target_edges,
            route_index=0,
        ),
    ]
    target = 1.5
    for movement_position, movement_id in enumerate(route["movement_ids"]):
        movement = movements[movement_id]
        route_index = target_edges.index(movement["from_edge"])
        if movement_position > 0:
            calls.extend(_step_prefix(target, vehicle_id))
            calls.extend(
                _state_calls(
                    vehicle_id,
                    lane_id=movement["from_lane"],
                    lane_length=float(contract["edge_lengths_m"][movement["from_edge"]]),
                    position=100.0,
                    road_id=movement["from_edge"],
                    route=target_edges,
                    route_index=route_index,
                )
            )
            target += 0.5
        calls.extend(_step_prefix(target, vehicle_id))
        calls.extend(
            _state_calls(
                vehicle_id,
                lane_id=movement["via_lane_id"],
                lane_length=8.0,
                position=1.0,
                road_id=movement["internal_road_id"],
                route=target_edges,
                route_index=route_index,
            )
        )
        target += 0.5
        calls.extend(_step_prefix(target, vehicle_id))
        calls.extend(
            _state_calls(
                vehicle_id,
                lane_id=movement["to_lane"],
                lane_length=float(contract["edge_lengths_m"][movement["to_edge"]]),
                position=1.0,
                road_id=movement["to_edge"],
                route=target_edges,
                route_index=route_index + 1,
            )
        )
        target += 0.5
    return calls


def _trace(calls: list[tuple[str, tuple[object, ...], object]], context: dict[str, Any]) -> bytes:
    context_sha = subject.trace_context_sha256(context)
    previous = context_sha
    records: list[bytes] = []
    record_index = 0
    for call_index, (method, arguments, result) in enumerate(calls, 1):
        record_index += 1
        intent = {
            "arguments": [subject.encode_trace_value(value) for value in arguments],
            "call_index": call_index,
            "context_sha256": context_sha,
            "method": method,
            "phase": "INTENT",
            "previous_record_sha256": previous,
            "record_index": record_index,
            "schema_version": subject.TRACE_RECORD_SCHEMA,
            "session_id": context["session_id"],
        }
        intent_sha = hashlib.sha256(_canonical(intent)).hexdigest()
        records.append(_canonical({**intent, "record_sha256": intent_sha}))
        previous = intent_sha
        record_index += 1
        receipt = {
            "call_index": call_index,
            "context_sha256": context_sha,
            "intent_record_sha256": intent_sha,
            "method": method,
            "outcome": "RETURN",
            "phase": "RECEIPT",
            "previous_record_sha256": previous,
            "record_index": record_index,
            "result": subject.encode_trace_value(result),
            "schema_version": subject.TRACE_RECORD_SCHEMA,
            "session_id": context["session_id"],
        }
        receipt_sha = hashlib.sha256(_canonical(receipt)).hexdigest()
        records.append(_canonical({**receipt, "record_sha256": receipt_sha}))
        previous = receipt_sha
    return b"".join(records)


def _artifacts(
    route_id: str, mutator: Any | None = None
) -> tuple[bytes, bytes, bytes, dict[str, Any], list[tuple[str, tuple[object, ...], object]]]:
    contract, _ = subject.load_contract()
    compiled = _compiled_network(contract)
    context = _context(route_id, compiled)
    calls = _synthetic_calls(route_id, contract)
    if mutator is not None:
        mutator(calls)
    trace = _trace(calls, context)
    native = subject.expected_native_trace(subject.parse_trace(trace, context=context))
    return trace, native, compiled, context, calls


def test_contract_is_canonical_not_run_hold_and_machine_claim_is_false() -> None:
    contract, raw = subject.load_contract()
    assert hashlib.sha256(raw).hexdigest() == subject.CONTRACT_SHA256
    assert raw == _canonical(contract)
    assert contract["status"] == "DRAFT_NOT_RUN"
    assert contract["gate_decision"] == "HOLD_BEFORE_SERVER_EXECUTION"
    assert {item["status"] for item in contract["gates"]} == {"NOT_RUN"}
    assert contract["current_evidence"] == {
        "paired_verdict": None,
        "per_role_receipts": [],
        "status": "NOT_RUN",
    }
    assert (
        contract["machine_difference_policy"]["machine_effect_identifiable_from_primary_pair"]
        is False
    )
    assert contract["machine_difference_policy"]["machine_effect_status"] == (
        "MACHINE_EFFECT_NOT_IDENTIFIABLE_FROM_CONFOUNDED_ROLE_PAIR"
    )
    assert [item["role_id"] for item in contract["roles"]] == list(subject.ROLE_IDS)
    assert contract["trace_contract"]["departure_delay_getter"] == "vehicle.getDepartDelay"
    assert contract["formal_verdict_policy"] == {
        "db_gate_status_after_semantic_raw_replay": "NOT_RUN",
        "formal_pass_issuance_implemented": False,
        "raw_replay_classification": "DIAGNOSTIC_REPLAY_ONLY_HOLD",
        "semantic_success_receipt_can_substitute_for_formal_pass": False,
    }
    assert contract["current_formal_blockers"] == [
        "CURRENT_COLLECTOR_PROCESS_EXECUTED_RUNTIME_BINDING_UNIMPLEMENTED",
        "TRUSTED_LAUNCHER_SOURCE_AND_CONSUMPTION_CLOSURE_UNIMPLEMENTED",
    ]


def test_collector_has_one_server_only_advancement_site_and_real_api_name() -> None:
    tree = ast.parse(COLLECTOR_PATH.read_text(encoding="utf-8"))
    top_imports = {
        alias.name for node in tree.body if isinstance(node, ast.Import) for alias in node.names
    }
    assert "traci" not in top_imports
    advancement = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute) and node.attr == "simulationStep"
    ]
    assert len(advancement) == 1
    assert any(
        isinstance(node, ast.Attribute) and node.attr == "getDepartDelay" for node in ast.walk(tree)
    )
    assert not any(
        isinstance(node, ast.Attribute) and node.attr == "getDepartureDelay"
        for node in ast.walk(tree)
    )
    source = COLLECTOR_PATH.read_text(encoding="utf-8")
    assert 'if sys.platform != "linux"' in source
    assert "SERVER_CAPTURE_COMPLETE_UNVERIFIED" in source
    assert "research_execution_authorized" in source


def test_fixture_routes_are_deterministic_and_controlled_source_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        subject,
        "_verified_runtime",
        lambda *_args, **_kwargs: (
            SimpleNamespace(role_id=subject.REFERENCE_ROLE_ID),
            {},
            {},
        ),
    )
    fixture = subject.build_fixture(
        b"runtime\n",
        b"deployment\n",
        source_commit=COMMIT,
        runtime_lock_raw=b"lock\n",
    )
    assert fixture.tar_bytes() == fixture.tar_bytes()
    assert "controlled_source/scripts/sumo/collect_server_db_sv02_sv06_v01.py" in fixture.files
    assert "controlled_source/src/cascade_pinn/sumo/db_sv02_sv06_v01.py" in fixture.files
    contract, _ = subject.load_contract()
    routes = {item["route_id"]: item for item in contract["routes"]}
    for route_id in subject.ROUTE_IDS:
        root = ET.fromstring(fixture.files[f"route_cases/{route_id}.rou.xml"])
        vehicle = root.find("vehicle")
        assert vehicle is not None
        assert vehicle.get("id") == f"dbsv_{route_id}"
        assert vehicle.get("depart") == "1.0"
        assert vehicle.get("route") == routes[route_id]["initial_route_id"]
        assert routes[vehicle.get("route")]["source_edge_id"] == routes[route_id]["source_edge_id"]
        assert routes[vehicle.get("route")]["sink_edge_id"] == routes[route_id]["sink_edge_id"]


@pytest.mark.parametrize("route_id", subject.ROUTE_IDS)
def test_synthetic_route_trace_closes_strict_ordered_semantics_without_gate_verdict(
    route_id: str,
) -> None:
    trace, native, compiled, context, _ = _artifacts(route_id)
    report = subject.verify_session_trace(
        trace,
        native,
        compiled_network_raw=compiled,
        context=context,
    )
    contract, _ = subject.load_contract()
    route = next(item for item in contract["routes"] if item["route_id"] == route_id)
    assert report["ordered_movement_ids"] == route["movement_ids"]
    assert report["covered_movement_ids"] == sorted(route["movement_ids"])
    assert report["evidence_scope"] == "RAW_SESSION_SEMANTICS_ONLY_NOT_A_GATE_VERDICT"
    assert "gate_results" not in report
    assert report["session_checks"] == {
        "departure_and_zero_delay_observed": True,
        "immediate_route_readback_matched": True,
        "route_scoped_internal_vias_observed": True,
        "same_step_addressability_observed": True,
        "setRoute_returned_without_error": True,
    }


def _replace_first(
    calls: list[tuple[str, tuple[object, ...], object]],
    method: str,
    replacement: tuple[str, tuple[object, ...], object],
) -> None:
    index = next(index for index, item in enumerate(calls) if item[0] == method)
    calls[index] = replacement


@pytest.mark.parametrize(
    "mutator",
    [
        lambda calls: _replace_first(
            calls, "vehicle.getDepartDelay", ("vehicle.getDepartureDelay", ("dbsv_LL_DIRECT",), 0.0)
        ),
        lambda calls: _replace_first(
            calls, "vehicle.getDepartDelay", ("vehicle.getDepartDelay", ("dbsv_LL_DIRECT",), -0.0)
        ),
        lambda calls: _replace_first(calls, "simulationStep", ("simulationStep", (0.5,), {})),
    ],
    ids=("wrong_api_name", "negative_zero_delay", "nonempty_step_response_type"),
)
def test_trace_api_and_exact_binary64_redteam_fail_closed(mutator: Any) -> None:
    trace, native, compiled, context, _ = _artifacts("LL_DIRECT", mutator)
    with pytest.raises(subject.DBSV0206Error):
        subject.verify_session_trace(
            trace,
            native,
            compiled_network_raw=compiled,
            context=context,
        )


def test_internal_lane_shorter_than_step_displacement_is_rejected() -> None:
    trace, native, compiled, context, _ = _artifacts("LL_DIRECT")
    compiled = compiled.replace(b'length="8.00"', b'length="6.90"', 1)
    context = {**context, "compiled_network_sha256": hashlib.sha256(compiled).hexdigest()}
    trace, native, _, _, _ = _artifacts("LL_DIRECT")
    # Re-encode against the changed context so rejection is structural, not a context-hash mismatch.
    contract, _ = subject.load_contract()
    calls = _synthetic_calls("LL_DIRECT", contract)
    trace = _trace(calls, context)
    native = subject.expected_native_trace(subject.parse_trace(trace, context=context))
    with pytest.raises(subject.DBSV0206Error, match="dwell-time"):
        subject.verify_session_trace(
            trace,
            native,
            compiled_network_raw=compiled,
            context=context,
        )


def test_internal_movement_order_route_index_and_to_lane_redteam_fail_closed() -> None:
    def wrong_to_lane(calls: list[tuple[str, tuple[object, ...], object]]) -> None:
        internal_index = next(
            index
            for index, item in enumerate(calls)
            if item[0] == "vehicle.getRoadID" and item[2] == ":L1_1"
        )
        next_external_lane = next(
            index
            for index in range(internal_index + 1, len(calls))
            if calls[index][0] == "vehicle.getLaneID"
        )
        method, arguments, _ = calls[next_external_lane]
        calls[next_external_lane] = (method, arguments, "l_c_1")

    trace, native, compiled, context, _ = _artifacts("LL_DIRECT", wrong_to_lane)
    with pytest.raises(subject.DBSV0206Error):
        subject.verify_session_trace(
            trace,
            native,
            compiled_network_raw=compiled,
            context=context,
        )


def test_native_trace_is_only_call_sequence_consistency_evidence() -> None:
    trace, native, compiled, context, _ = _artifacts("LL_DIRECT")
    with pytest.raises(subject.DBSV0206Error, match="native TraCI trace"):
        subject.verify_session_trace(
            trace,
            native + b"# forged\n",
            compiled_network_raw=compiled,
            context=context,
        )


def test_trace_record_self_hash_and_pairing_tampering_fail_closed() -> None:
    trace, native, compiled, context, _ = _artifacts("LL_DIRECT")
    tampered = trace.replace(b'"call_index":1', b'"call_index":2', 1)
    with pytest.raises(subject.DBSV0206Error):
        subject.verify_session_trace(
            tampered,
            native,
            compiled_network_raw=compiled,
            context=context,
        )
    with pytest.raises(subject.DBSV0206Error):
        subject.verify_session_trace(
            trace.rsplit(b"\n", 2)[0] + b"\n",
            native,
            compiled_network_raw=compiled,
            context=context,
        )


def test_wrong_server_version_and_immediate_route_readback_fail_closed() -> None:
    def wrong_version(calls: list[tuple[str, tuple[object, ...], object]]) -> None:
        _replace_first(
            calls,
            "connection.getVersion",
            ("connection.getVersion", (), (22, "Eclipse SUMO sumo 1.18.0")),
        )

    trace, native, compiled, context, _ = _artifacts("LL_DIRECT", wrong_version)
    with pytest.raises(subject.DBSV0206Error, match="version differs"):
        subject.verify_session_trace(trace, native, compiled_network_raw=compiled, context=context)

    def wrong_readback(calls: list[tuple[str, tuple[object, ...], object]]) -> None:
        setter = next(index for index, item in enumerate(calls) if item[0] == "vehicle.setRoute")
        method, arguments, _ = calls[setter + 1]
        calls[setter + 1] = (method, arguments, ("l_w", "l_e"))

    trace, native, compiled, context, _ = _artifacts("LL_DIRECT", wrong_readback)
    with pytest.raises(subject.DBSV0206Error, match="immediate getRoute"):
        subject.verify_session_trace(trace, native, compiled_network_raw=compiled, context=context)


def test_setroute_first_edge_and_full_route_drift_fail_closed() -> None:
    def wrong_setroute(calls: list[tuple[str, tuple[object, ...], object]]) -> None:
        index = next(index for index, item in enumerate(calls) if item[0] == "vehicle.setRoute")
        method, arguments, result = calls[index]
        calls[index] = (method, (arguments[0], ["u_w", "u_c", "u_e"]), result)

    trace, native, compiled, context, _ = _artifacts("LL_DIRECT", wrong_setroute)
    with pytest.raises(subject.DBSV0206Error):
        subject.verify_session_trace(trace, native, compiled_network_raw=compiled, context=context)

    def drift(calls: list[tuple[str, tuple[object, ...], object]]) -> None:
        indices = [index for index, item in enumerate(calls) if item[0] == "vehicle.getRoute"]
        method, arguments, _ = calls[indices[-1]]
        calls[indices[-1]] = (method, arguments, ("l_w", "l_e"))

    trace, native, compiled, context, _ = _artifacts("LL_DIRECT", drift)
    with pytest.raises(subject.DBSV0206Error, match="complete route readback"):
        subject.verify_session_trace(trace, native, compiled_network_raw=compiled, context=context)


def test_compiled_from_lane_binding_and_internal_length_readback_fail_closed() -> None:
    trace, native, compiled, context, _ = _artifacts("LL_DIRECT")
    broken = compiled.replace(
        b'from="l_w" to="l_c" fromLane="0"',
        b'from="l_w" to="l_c" fromLane="1"',
        1,
    )
    context = {**context, "compiled_network_sha256": hashlib.sha256(broken).hexdigest()}
    contract, _ = subject.load_contract()
    calls = _synthetic_calls("LL_DIRECT", contract)
    trace = _trace(calls, context)
    native = subject.expected_native_trace(subject.parse_trace(trace, context=context))
    with pytest.raises(subject.DBSV0206Error, match="binding differs"):
        subject.verify_session_trace(trace, native, compiled_network_raw=broken, context=context)

    def wrong_length(calls: list[tuple[str, tuple[object, ...], object]]) -> None:
        index = next(
            index
            for index, item in enumerate(calls)
            if item[0] == "lane.getLength" and item[1] == (":L1_1_0",)
        )
        method, arguments, _ = calls[index]
        calls[index] = (method, arguments, 9.0)

    trace, native, compiled, context, _ = _artifacts("LL_DIRECT", wrong_length)
    with pytest.raises(subject.DBSV0206Error, match="compiled-network raw XML"):
        subject.verify_session_trace(trace, native, compiled_network_raw=compiled, context=context)


def test_cross_runtime_run_splicing_is_rejected_before_receipt_parsing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    verified = SimpleNamespace(run_id="different-run")
    monkeypatch.setattr(
        subject,
        "_verified_runtime",
        lambda *_args, **_kwargs: (verified, {}, {"run_id": "different-run"}),
    )
    with pytest.raises(subject.DBSV0206Error, match="run IDs differ"):
        subject.verify_observation_bytes(
            b"not reached",
            b"runtime",
            b"deployment",
            expected_campaign_id=CAMPAIGN,
            expected_run_id=RUN,
            source_commit=COMMIT,
            runtime_lock_raw=b"lock",
        )


def test_object_only_pair_aggregation_is_permanently_non_authoritative() -> None:
    forged_reference = object.__new__(subject.VerifiedDBSV0206Observation)
    forged_compatibility = object.__new__(subject.VerifiedDBSV0206Observation)
    with pytest.raises(TypeError, match="raw evidence"):
        subject.aggregate_pair(forged_reference, forged_compatibility)


def test_raw_pair_path_replays_both_sets_and_rejects_identity_splicing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def observation(
        *,
        role_id: str,
        artifact_sha256: str,
        machine_fingerprint: str,
        campaign_id: str = CAMPAIGN,
        run_id: str = RUN,
        source_commit: str = COMMIT,
    ) -> SimpleNamespace:
        return SimpleNamespace(
            artifact_sha256=artifact_sha256,
            campaign_id=campaign_id,
            machine_fingerprint=machine_fingerprint,
            role_id=role_id,
            run_id=run_id,
            session_semantics_sha256=(
                "7" * 64 if role_id == subject.REFERENCE_ROLE_ID else "8" * 64
            ),
            source_commit=source_commit,
        )

    reference_raw = (b"reference-receipt", b"reference-runtime", b"reference-deployment")
    compatibility_raw = (
        b"compatibility-receipt",
        b"compatibility-runtime",
        b"compatibility-deployment",
    )
    responses: dict[bytes, SimpleNamespace] = {
        reference_raw[0]: observation(
            role_id=subject.REFERENCE_ROLE_ID,
            artifact_sha256="a" * 64,
            machine_fingerprint="c" * 64,
        ),
        compatibility_raw[0]: observation(
            role_id=subject.COMPATIBILITY_ROLE_ID,
            artifact_sha256="b" * 64,
            machine_fingerprint="d" * 64,
        ),
    }
    calls: list[tuple[bytes, bytes, bytes, dict[str, object]]] = []

    def replay(
        receipt_raw: bytes,
        runtime_receipt_raw: bytes,
        runtime_deployment_manifest_raw: bytes,
        **kwargs: object,
    ) -> SimpleNamespace:
        calls.append(
            (
                receipt_raw,
                runtime_receipt_raw,
                runtime_deployment_manifest_raw,
                kwargs,
            )
        )
        return responses[receipt_raw]

    monkeypatch.setattr(subject, "verify_observation_bytes", replay)
    pair = subject.verify_paired_observation_bytes(
        *reference_raw,
        *compatibility_raw,
        expected_campaign_id=CAMPAIGN,
        expected_run_id=RUN,
        source_commit=COMMIT,
        runtime_lock_raw=b"runtime-lock",
        contract_raw=b"contract",
    )
    expected_kwargs = {
        "expected_campaign_id": CAMPAIGN,
        "expected_run_id": RUN,
        "source_commit": COMMIT,
        "runtime_lock_raw": b"runtime-lock",
        "contract_raw": b"contract",
    }
    assert calls == [
        (*reference_raw, expected_kwargs),
        (*compatibility_raw, expected_kwargs),
    ]
    assert pair.status == "DIAGNOSTIC_PAIRED_REPLAY_COMPLETE_HOLD"

    incompatible_pairs = (
        (
            "role",
            responses[reference_raw[0]],
            observation(
                role_id=subject.REFERENCE_ROLE_ID,
                artifact_sha256="b" * 64,
                machine_fingerprint="d" * 64,
            ),
        ),
        (
            "run",
            responses[reference_raw[0]],
            observation(
                role_id=subject.COMPATIBILITY_ROLE_ID,
                artifact_sha256="b" * 64,
                machine_fingerprint="d" * 64,
                run_id="spliced-run",
            ),
        ),
        (
            "campaign",
            responses[reference_raw[0]],
            observation(
                role_id=subject.COMPATIBILITY_ROLE_ID,
                artifact_sha256="b" * 64,
                machine_fingerprint="d" * 64,
                campaign_id="spliced-campaign",
            ),
        ),
        (
            "source",
            responses[reference_raw[0]],
            observation(
                role_id=subject.COMPATIBILITY_ROLE_ID,
                artifact_sha256="b" * 64,
                machine_fingerprint="d" * 64,
                source_commit="9" * 40,
            ),
        ),
        (
            "machine",
            responses[reference_raw[0]],
            observation(
                role_id=subject.COMPATIBILITY_ROLE_ID,
                artifact_sha256="b" * 64,
                machine_fingerprint="c" * 64,
            ),
        ),
        (
            "artifact",
            responses[reference_raw[0]],
            observation(
                role_id=subject.COMPATIBILITY_ROLE_ID,
                artifact_sha256="a" * 64,
                machine_fingerprint="d" * 64,
            ),
        ),
    )
    for _splice_kind, reference, compatibility in incompatible_pairs:
        responses[reference_raw[0]] = reference
        responses[compatibility_raw[0]] = compatibility
        with pytest.raises(
            subject.DBSV0206Error,
            match="raw-replayed primary-role pair identity differs",
        ):
            subject.verify_paired_observation_bytes(
                *reference_raw,
                *compatibility_raw,
                expected_campaign_id=CAMPAIGN,
                expected_run_id=RUN,
                source_commit=COMMIT,
                runtime_lock_raw=b"runtime-lock",
                contract_raw=b"contract",
            )


def test_diagnostic_objects_cannot_report_db_gate_pass() -> None:
    observation = object.__new__(subject.VerifiedDBSV0206Observation)
    assert observation.status == "DIAGNOSTIC_REPLAY_COMPLETE_HOLD"
    assert observation.gate_statuses == tuple((gate_id, "NOT_RUN") for gate_id in subject.GATE_IDS)
    pair = object.__new__(subject.VerifiedDBSV0206Pair)
    assert pair.status == "DIAGNOSTIC_PAIRED_REPLAY_COMPLETE_HOLD"


def _failure_bytes(*, retained_files: list[dict[str, Any]]) -> bytes:
    preflight = _canonical(
        {
            "campaign_id": CAMPAIGN,
            "contract_sha256": subject.CONTRACT_SHA256,
            "expected_collector_sha256": subject.COLLECTOR_SHA256,
            "expected_fixture_archive_sha256": "5" * 64,
            "expected_runtime_receipt_sha256": "6" * 64,
            "role_id": subject.REFERENCE_ROLE_ID,
            "run_id": RUN,
            "schema_version": "T2-DB-SV02-SV06-PREFLIGHT-v0.1.0",
            "source_commit": COMMIT,
        }
    )
    if retained_files == [{}]:
        retained_files = [
            {"content": subject.binary_record(preflight), "relative_path": "preflight.json"}
        ]
    inventory = [
        {
            "byte_count": item["content"]["byte_count"],
            "relative_path": item["relative_path"],
            "sha256": item["content"]["sha256"],
        }
        for item in retained_files
    ]
    payload = {
        "campaign_id": CAMPAIGN,
        "collector": {
            "actual_source": {
                "byte_count": COLLECTOR_PATH.stat().st_size,
                "sha256": subject.COLLECTOR_SHA256,
            },
            "expected_source_sha256": subject.COLLECTOR_SHA256,
        },
        "contract_sha256": subject.CONTRACT_SHA256,
        "domain_scope": "road_transportation_network_only",
        "error": {
            "message": "synthetic failure",
            "stage": "FIXTURE_RUNTIME_NETCONVERT_AND_TRACI_CAPTURE",
            "type": "CollectionError",
        },
        "expected_fixture_archive_sha256": "5" * 64,
        "expected_runtime_receipt_sha256": "6" * 64,
        "gate_ids": list(subject.GATE_IDS),
        "inventory_sha256": hashlib.sha256(_canonical(inventory)).hexdigest(),
        "retained_files": retained_files,
        "retention_policy": "ALL_REGULAR_FILES_OBSERVED_AT_FINAL_SCAN",
        "role_id": subject.REFERENCE_ROLE_ID,
        "run_id": RUN,
        "schema_version": subject.FAILURE_SCHEMA,
        "snapshot_scan_completed": True,
        "snapshot_scope": "COLLECTOR_OBSERVED_FINAL_DIRECTORY_STATE_NON_ADVERSARIAL",
        "source_commit": COMMIT,
        "status": "SERVER_CAPTURE_FAILED",
        "total_embedded_bytes": sum(item["content"]["byte_count"] for item in retained_files),
        "work_file_count": len(retained_files),
    }
    payload["failure_receipt_sha256"] = hashlib.sha256(_canonical(payload)).hexdigest()
    return _canonical(payload)


def test_empty_failure_snapshot_is_rejected_and_preflight_snapshot_never_passes() -> None:
    with pytest.raises(subject.DBSV0206Error):
        subject.verify_failure_evidence_bytes(
            _failure_bytes(retained_files=[]),
            expected_campaign_id=CAMPAIGN,
            expected_fixture_archive_sha256="5" * 64,
            expected_role_id=subject.REFERENCE_ROLE_ID,
            expected_run_id=RUN,
            expected_runtime_receipt_sha256="6" * 64,
            source_commit=COMMIT,
        )
    result = subject.verify_failure_evidence_bytes(
        _failure_bytes(retained_files=[{}]),
        expected_campaign_id=CAMPAIGN,
        expected_fixture_archive_sha256="5" * 64,
        expected_role_id=subject.REFERENCE_ROLE_ID,
        expected_run_id=RUN,
        expected_runtime_receipt_sha256="6" * 64,
        source_commit=COMMIT,
    )
    assert result["gate_status"] == "HOLD"
    assert result["status"] == "VERIFIED_COLLECTOR_OBSERVED_SNAPSHOT_NOT_PASS"


def test_fixture_network_asset_hashes_are_independently_enforced(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        subject,
        "_verified_runtime",
        lambda *_args, **_kwargs: (
            SimpleNamespace(role_id=subject.REFERENCE_ROLE_ID),
            {},
            {},
        ),
    )
    original = subject.toy_assets.original_two_corridor_asset_bytes

    def tampered() -> dict[str, bytes]:
        assets = original()
        assets[subject.NETWORK_INPUT_NAMES[0]] += b" "
        return assets

    monkeypatch.setattr(subject.toy_assets, "original_two_corridor_asset_bytes", tampered)
    with pytest.raises(subject.DBSV0206Error, match="network input differs"):
        subject.build_fixture(
            b"runtime\n",
            b"deployment\n",
            source_commit=COMMIT,
            runtime_lock_raw=b"lock\n",
        )

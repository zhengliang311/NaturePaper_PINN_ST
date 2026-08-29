from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from cascade_pinn.sumo import native_result_adapter as module

ROOT = Path(__file__).resolve().parents[2]
CONTRACT_RAW = (ROOT / "configs/physics/sumo_native_result_adapter_contract_v0.1.json").read_bytes()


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


def _canonical_text(value: object) -> str:
    return json.dumps(
        value,
        allow_nan=False,
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    )


def _execution_trace(
    *,
    run_authority_sha256: str,
    prelaunch_trace_head_sha256: str,
    output_namespace_sha256: str,
) -> tuple[bytes, str, str, int]:
    genesis = prelaunch_trace_head_sha256
    records: list[dict[str, Any]] = []
    previous = genesis

    def append_record(
        *,
        record_type: str,
        time_ms: int,
        operation_id: str,
        payload: dict[str, Any],
    ) -> str:
        nonlocal previous
        record = {
            "canonical_payload_json": _canonical_text(payload),
            "execution_trace_schema": module.EXECUTION_TRACE_SCHEMA_VERSION,
            "normalized_time_ms": time_ms,
            "previous_record_sha256": previous,
            "record_type": record_type,
            "template_operation_id": operation_id,
            "trace_sequence": len(records),
        }
        record["record_sha256"] = module.execution_trace_record_sha256(record)
        records.append(record)
        previous = record["record_sha256"]
        return previous

    def append_call(
        *,
        method: str,
        kind: str,
        time_ms: int,
        operation_id: str,
        raw_return: object,
        resolved_arguments: dict[str, Any] | None = None,
    ) -> None:
        intent_hash = append_record(
            record_type="CALL_INTENT",
            time_ms=time_ms,
            operation_id=operation_id,
            payload={
                "canonical_resolved_arguments": resolved_arguments or {},
                "fully_resolved_method": method,
                "kind": kind,
            },
        )
        append_record(
            record_type="CALL_RECEIPT",
            time_ms=time_ms,
            operation_id=operation_id,
            payload={
                "call_status": "SUCCEEDED",
                "exception_message": None,
                "exception_type": None,
                "linked_intent_record_sha256": intent_hash,
                "raw_return": raw_return,
            },
        )

    append_record(
        record_type="BOUNDARY_RECEIPT",
        time_ms=0,
        operation_id="campaign_start_boundary",
        payload={
            "boundary_kind": "CAMPAIGN_START",
            "boundary_time_ms": 0,
            "prelaunch_execution_trace_head_sha256": prelaunch_trace_head_sha256,
            "run_authority_raw_sha256": run_authority_sha256,
            "source_output_namespace_sha256": output_namespace_sha256,
        },
    )
    for step_index in (1, 2):
        before = (step_index - 1) * 500
        after = before + 500
        append_call(
            method="traci.simulation.getTime",
            kind="GETTER",
            time_ms=before,
            operation_id=f"step_{step_index:04d}_pre_time",
            raw_return=before / 1000,
        )
        append_call(
            method="traci.simulationStep",
            kind="SIMULATION_STEP",
            time_ms=before,
            operation_id=f"step_{step_index:04d}",
            raw_return=None,
        )
        append_call(
            method="traci.simulation.getTime",
            kind="GETTER",
            time_ms=after,
            operation_id=f"step_{step_index:04d}_post_time",
            raw_return=after / 1000,
        )
    append_record(
        record_type="BOUNDARY_RECEIPT",
        time_ms=1000,
        operation_id="campaign_end_boundary",
        payload={
            "boundary_kind": "CAMPAIGN_END",
            "boundary_time_ms": 1000,
            "prelaunch_execution_trace_head_sha256": prelaunch_trace_head_sha256,
            "run_authority_raw_sha256": run_authority_sha256,
            "source_output_namespace_sha256": output_namespace_sha256,
        },
    )
    return (
        b"".join(_canonical(record) for record in records),
        genesis,
        previous,
        len(records),
    )


def _fixture(
    *,
    run_id: str = "sumo_native_adapter_test",
    runtime_receipt_raw: bytes = b"synthetic-runtime-receipt",
) -> module.SumoNativeResultEvidence:
    source_commit = "1" * 40
    output_namespace_id = f"synthetic_output_namespace_{run_id}"
    output_namespace_sha256 = module._sha256(output_namespace_id.encode("ascii"))
    prelaunch_trace_head_sha256 = module._sha256(
        f"synthetic-prelaunch-trace-head:{run_id}".encode("ascii")
    )
    sumo_cli_argv = [
        "sumo",
        "--step-length",
        "0.5",
        "--summary-output",
        "summary.xml",
    ]
    route_raw = _canonical(
        {
            "run_id": run_id,
            "schema_version": "SUMO-ROUTE-LEDGER-v0.1",
            "vehicles": [
                {
                    "planned_depart_time_ms": 0,
                    "route_edge_ids": ["edge_0", "edge_1"],
                    "vehicle_id": "veh_1",
                },
                {
                    "planned_depart_time_ms": 500,
                    "route_edge_ids": ["edge_0", "edge_2"],
                    "vehicle_id": "veh_2",
                },
            ],
        }
    )
    event_raw = _canonical(
        {
            "records": [
                {
                    "affected_road_element_ids": ["edge_1"],
                    "event_id": "incident_1",
                    "event_state": "START",
                    "time_ms": 0,
                },
                {
                    "affected_road_element_ids": ["edge_1"],
                    "event_id": "incident_1",
                    "event_state": "END",
                    "time_ms": 1000,
                },
            ],
            "run_id": run_id,
            "schema_version": "SUMO-EVENT-LEDGER-v0.1",
        }
    )
    run_authority_raw = _canonical(
        {
            "adapter_contract_raw_sha256": module.EXPECTED_CONTRACT_SHA256,
            "authority_id": f"synthetic_run_authority_{run_id}",
            "extreme_event_ledger_raw_sha256": module._sha256(event_raw),
            "output_namespace_id": output_namespace_id,
            "output_namespace_sha256": output_namespace_sha256,
            "planned_route_ledger_raw_sha256": module._sha256(route_raw),
            "prelaunch_execution_trace_head_sha256": prelaunch_trace_head_sha256,
            "run_id": run_id,
            "runtime_receipt_sha256": module._sha256(runtime_receipt_raw),
            "schema_version": module.RUN_AUTHORITY_SCHEMA_VERSION,
            "scientific_input_manifest_sha256": module._sha256(
                b"synthetic-scientific-input-manifest"
            ),
            "source_commit": source_commit,
            "start_time_ms": 0,
            "step_length_ms": 500,
            "sumo_binary_sha256": module._sha256(b"synthetic-sumo-binary"),
            "sumo_cli_argv": sumo_cli_argv,
            "sumo_cli_argv_sha256": module._sha256(_canonical(sumo_cli_argv)),
            "sumo_semantic_version": "1.25.0",
            "terminal_time_ms": 1000,
        }
    )
    run_authority = json.loads(run_authority_raw)
    trace_raw, _, trace_head, trace_count = _execution_trace(
        run_authority_sha256=module._sha256(run_authority_raw),
        prelaunch_trace_head_sha256=prelaunch_trace_head_sha256,
        output_namespace_sha256=output_namespace_sha256,
    )
    vehicle_raw = _canonical(
        {
            "planned_vehicle_ids": ["veh_1", "veh_2"],
            "run_id": run_id,
            "schema_version": "SUMO-VEHICLE-LEDGER-v0.1",
            "steps": [
                {
                    "active_after_ids": ["veh_1"],
                    "arrived_ids": [],
                    "departed_ids": ["veh_1"],
                    "fcd_vehicle_ids": ["veh_1"],
                    "pending_after_ids": ["veh_2"],
                    "removed_ids": [],
                    "step_index": 1,
                    "time_after_ms": 500,
                    "time_before_ms": 0,
                },
                {
                    "active_after_ids": ["veh_2"],
                    "arrived_ids": ["veh_1"],
                    "departed_ids": ["veh_2"],
                    "fcd_vehicle_ids": ["veh_1", "veh_2"],
                    "pending_after_ids": [],
                    "removed_ids": [],
                    "step_index": 2,
                    "time_after_ms": 1000,
                    "time_before_ms": 500,
                },
            ],
            "terminal": {
                "active_ids": ["veh_2"],
                "arrived_ids": ["veh_1"],
                "pending_ids": [],
                "removed_ids": [],
                "time_ms": 1000,
            },
        }
    )
    signal_raw = _canonical(
        {
            "records": [
                {
                    "phase_index": 0,
                    "program_id": "program_0",
                    "signal_state": "Gr",
                    "time_ms": 0,
                    "tls_id": "tls_1",
                },
                {
                    "phase_index": 1,
                    "program_id": "program_0",
                    "signal_state": "yr",
                    "time_ms": 500,
                    "tls_id": "tls_1",
                },
            ],
            "run_id": run_id,
            "schema_version": "SUMO-SIGNAL-LEDGER-v0.1",
        }
    )
    quality_raw = _canonical(
        {
            "run_id": run_id,
            "schema_version": "SUMO-QUALITY-LEDGER-v0.1",
            "steps": [
                {
                    "collision_vehicle_ids": [],
                    "emergency_stop_vehicle_ids": [],
                    "step_index": 1,
                    "teleport_end_vehicle_ids": [],
                    "teleport_start_vehicle_ids": [],
                    "time_after_ms": 500,
                },
                {
                    "collision_vehicle_ids": [],
                    "emergency_stop_vehicle_ids": [],
                    "step_index": 2,
                    "teleport_end_vehicle_ids": [],
                    "teleport_start_vehicle_ids": [],
                    "time_after_ms": 1000,
                },
            ],
            "terminal": {
                "fatal_error_count": 0,
                "outputs_closed": True,
                "sumo_closed": True,
                "time_ms": 1000,
            },
        }
    )
    summary_raw = (
        b'<?xml version="1.0" encoding="UTF-8"?>\n'
        b"<summary>\n"
        b'  <step time="0.00" loaded="2" inserted="1" running="1" waiting="1" '
        b'ended="0" arrived="0" collisions="0" teleports="0"/>\n'
        b'  <step time="0.50" loaded="2" inserted="2" running="1" waiting="0" '
        b'ended="1" arrived="1" collisions="0" teleports="0"/>\n'
        b"</summary>\n"
    )
    fcd_raw = (
        b'<?xml version="1.0" encoding="UTF-8"?>\n'
        b"<fcd-export>\n"
        b'  <timestep time="0.00">\n'
        b'    <vehicle id="veh_1" x="0.00" y="0.00" speed="10.00" pos="0.00" '
        b'lane="edge_0_0" edge="edge_0"/>\n'
        b"  </timestep>\n"
        b'  <timestep time="0.50">\n'
        b'    <vehicle id="veh_1" x="10.00" y="0.00" speed="10.00" pos="10.00" '
        b'lane="edge_1_0" edge="edge_1"/>\n'
        b'    <vehicle id="veh_2" x="0.00" y="1.00" speed="5.00" pos="0.00" '
        b'lane="edge_0_0" edge="edge_0"/>\n'
        b"  </timestep>\n"
        b"</fcd-export>\n"
    )
    tripinfo_raw = (
        b'<?xml version="1.0" encoding="UTF-8"?>\n'
        b"<tripinfos>\n"
        b'  <tripinfo id="veh_1" depart="0.00" departDelay="0.00" arrival="1.00" '
        b'duration="1.00" waitingTime="0.10" waitingCount="1" timeLoss="0.20" '
        b'vaporized=""/>\n'
        b'  <tripinfo id="veh_2" depart="0.50" departDelay="0.00" arrival="-1.00" '
        b'duration="0.50" waitingTime="0.20" waitingCount="2" timeLoss="0.10" '
        b'vaporized=""/>\n'
        b"</tripinfos>\n"
    )
    statistic_raw = b"""<?xml version="1.0" encoding="UTF-8"?>
<statistics>
  <safety collisions="0" emergencyStops="0" emergencyBraking="0"/>
</statistics>
"""
    evidence_without_manifest = module.SumoNativeResultEvidence(
        run_authority_raw=run_authority_raw,
        source_output_manifest_raw=b"placeholder",
        execution_trace_raw=trace_raw,
        summary_xml_raw=summary_raw,
        fcd_xml_raw=fcd_raw,
        tripinfo_xml_raw=tripinfo_raw,
        statistic_xml_raw=statistic_raw,
        vehicle_ledger_raw=vehicle_raw,
        route_ledger_raw=route_raw,
        event_ledger_raw=event_raw,
        signal_ledger_raw=signal_raw,
        quality_ledger_raw=quality_raw,
    )
    artifacts = {
        artifact_id: getattr(evidence_without_manifest, field)
        for artifact_id, field in module.ARTIFACT_FIELDS.items()
    }
    manifest_raw = _canonical(
        {
            "adapter_contract_raw_sha256": module.EXPECTED_CONTRACT_SHA256,
            "artifacts": [
                {
                    "artifact_id": artifact_id,
                    "byte_length": len(raw),
                    "raw_sha256": module._sha256(raw),
                }
                for artifact_id, raw in sorted(artifacts.items())
            ],
            "expected_successful_simulation_step_count": 2,
            "extreme_event_ledger_raw_sha256": run_authority["extreme_event_ledger_raw_sha256"],
            "execution_trace_head_sha256": trace_head,
            "execution_trace_record_count": trace_count,
            "fcd_device_probability_decimal": "1",
            "fcd_output_attributes": ["edge", "id", "lane", "pos", "speed", "x", "y"],
            "fcd_output_period_ms": 500,
            "output_namespace_id": run_authority["output_namespace_id"],
            "output_namespace_sha256": run_authority["output_namespace_sha256"],
            "planned_route_ledger_raw_sha256": run_authority["planned_route_ledger_raw_sha256"],
            "run_id": run_id,
            "run_authority_raw_sha256": module._sha256(run_authority_raw),
            "runner_reported_scalar_metrics_present": False,
            "runtime_receipt_sha256": run_authority["runtime_receipt_sha256"],
            "schema_version": module.MANIFEST_SCHEMA_VERSION,
            "scientific_input_manifest_sha256": run_authority["scientific_input_manifest_sha256"],
            "source_commit": source_commit,
            "start_time_ms": 0,
            "step_length_ms": 500,
            "sumo_binary_sha256": run_authority["sumo_binary_sha256"],
            "sumo_cli_argv_sha256": run_authority["sumo_cli_argv_sha256"],
            "sumo_semantic_version": "1.25.0",
            "summary_output_period_ms": 500,
            "terminal_time_ms": 1000,
            "tripinfo_device_probability_decimal": "1",
            "tripinfo_write_unfinished": True,
        }
    )
    return replace(evidence_without_manifest, source_output_manifest_raw=manifest_raw)


def _rebind(
    evidence: module.SumoNativeResultEvidence,
    *,
    field: str,
    raw: bytes,
) -> module.SumoNativeResultEvidence:
    changed = replace(evidence, **{field: raw})
    artifact_id = next(
        artifact_id
        for artifact_id, artifact_field in module.ARTIFACT_FIELDS.items()
        if artifact_field == field
    )
    manifest = json.loads(changed.source_output_manifest_raw)
    row = next(item for item in manifest["artifacts"] if item["artifact_id"] == artifact_id)
    row["byte_length"] = len(raw)
    row["raw_sha256"] = module._sha256(raw)
    if artifact_id == "execution_trace":
        records = _records(raw)
        manifest["execution_trace_record_count"] = len(records)
        manifest["execution_trace_head_sha256"] = records[-1]["record_sha256"]
    return replace(changed, source_output_manifest_raw=_canonical(manifest))


def _reauthorize_bound_artifact(
    evidence: module.SumoNativeResultEvidence,
    *,
    field: str,
    raw: bytes,
) -> module.SumoNativeResultEvidence:
    authority_field_by_artifact_field = {
        "event_ledger_raw": "extreme_event_ledger_raw_sha256",
        "route_ledger_raw": "planned_route_ledger_raw_sha256",
    }
    authority_field = authority_field_by_artifact_field[field]
    changed = _rebind(evidence, field=field, raw=raw)
    authority = json.loads(changed.run_authority_raw)
    authority[authority_field] = module._sha256(raw)
    authority_raw = _canonical(authority)
    authority_raw_sha256 = module._sha256(authority_raw)

    records = _records(changed.execution_trace_raw)
    for index in (0, len(records) - 1):
        payload = _trace_payload(records[index])
        payload["run_authority_raw_sha256"] = authority_raw_sha256
        records[index]["canonical_payload_json"] = _canonical_text(payload)
    trace_raw = _rehash_records(
        records,
        genesis=authority["prelaunch_execution_trace_head_sha256"],
    )
    changed = replace(
        changed,
        execution_trace_raw=trace_raw,
        run_authority_raw=authority_raw,
    )

    manifest = json.loads(changed.source_output_manifest_raw)
    manifest[authority_field] = authority[authority_field]
    manifest["run_authority_raw_sha256"] = authority_raw_sha256
    trace_row = next(
        item for item in manifest["artifacts"] if item["artifact_id"] == "execution_trace"
    )
    trace_row["byte_length"] = len(trace_raw)
    trace_row["raw_sha256"] = module._sha256(trace_raw)
    manifest["execution_trace_head_sha256"] = records[-1]["record_sha256"]
    manifest["execution_trace_record_count"] = len(records)
    return replace(changed, source_output_manifest_raw=_canonical(manifest))


def _ledger(evidence: module.SumoNativeResultEvidence, field: str) -> dict[str, Any]:
    return json.loads(getattr(evidence, field))


def _authority(evidence: module.SumoNativeResultEvidence) -> dict[str, Any]:
    return json.loads(evidence.run_authority_raw)


def _trace_genesis(evidence: module.SumoNativeResultEvidence) -> str:
    return _authority(evidence)["prelaunch_execution_trace_head_sha256"]


def _records(raw: bytes) -> list[dict[str, Any]]:
    return [json.loads(line) for line in raw.splitlines()]


def _rehash_records(
    records: list[dict[str, Any]],
    *,
    genesis: str,
    rewrite_sequence: bool = True,
) -> bytes:
    previous = genesis
    for index, record in enumerate(records):
        if rewrite_sequence:
            record["trace_sequence"] = index
        record["previous_record_sha256"] = previous
        if record["record_type"] == "CALL_RECEIPT" and index:
            prior = records[index - 1]
            if prior["record_type"] == "CALL_INTENT":
                payload = json.loads(record["canonical_payload_json"])
                payload["linked_intent_record_sha256"] = prior["record_sha256"]
                record["canonical_payload_json"] = _canonical_text(payload)
        record.pop("record_sha256", None)
        record["record_sha256"] = module.execution_trace_record_sha256(record)
        previous = record["record_sha256"]
    return b"".join(_canonical(record) for record in records)


def _trace_payload(record: dict[str, Any]) -> dict[str, Any]:
    return json.loads(record["canonical_payload_json"])


def _first_call_index(records: list[dict[str, Any]], method: str) -> int:
    return next(
        index
        for index, record in enumerate(records)
        if record["record_type"] == "CALL_INTENT"
        and _trace_payload(record)["fully_resolved_method"] == method
    )


def _derive(
    evidence: module.SumoNativeResultEvidence,
    *,
    expected_run_authority_sha256: str | None = None,
) -> dict[str, Any]:
    if expected_run_authority_sha256 is None:
        expected_run_authority_sha256 = module._sha256(evidence.run_authority_raw)
    return json.loads(
        module.derive_native_result_receipt(
            evidence=evidence,
            expected_run_authority_sha256=expected_run_authority_sha256,
            contract_raw=CONTRACT_RAW,
        )
    )


def test_valid_raw_bundle_derives_metrics_and_spatiotemporal_coverage() -> None:
    evidence = _fixture()
    receipt_raw = module.derive_native_result_receipt(
        evidence=evidence,
        expected_run_authority_sha256=module._sha256(evidence.run_authority_raw),
        contract_raw=CONTRACT_RAW,
    )
    receipt = json.loads(receipt_raw)
    metrics = {row["metric_id"]: row for row in receipt["metric_records"]}

    assert receipt_raw == _canonical(receipt)
    assert receipt["diagnostic_native_result_derivation_pass"] is True
    assert receipt["successful_simulation_step_count"] == 2
    assert receipt["native_work_count_replay_passed"] is True
    assert receipt["native_statistic_safety"]["zero_safety_constraint_satisfied"] is True
    assert receipt["native_statistic_safety"]["emergency_braking"] == 0
    assert receipt["joint_feasibility_for_primary_comparison"] is True
    assert receipt["selection_eligible"] is True
    assert receipt["efficiency_metric_derivation_valid"] is True
    assert receipt["formal_admission"] is False
    assert receipt["scientific_inference_supported"] is False
    assert metrics["arrived_vehicle_count"]["numerator"] == 1
    assert metrics["completion_rate"] == {
        "denominator": 2,
        "metric_id": "completion_rate",
        "numerator": 1,
        "unit": "fraction",
    }
    assert metrics["unfinished_vehicle_count"]["numerator"] == 1
    assert (
        metrics["planned_demand_finite_horizon_system_time_lower_bound_sum_ms"]["numerator"] == 1500
    )
    assert metrics["duration_sum_ms"]["numerator"] == 1500
    assert metrics["time_loss_sum_ms"]["numerator"] == 300
    assert metrics["waiting_time_sum_ms"]["numerator"] == 300
    assert metrics["waiting_count_sum"]["numerator"] == 3
    assert receipt["fcd_spatiotemporal_coverage"]["observed_vehicle_step_observation_count"] == 3
    assert (
        receipt["metric_eligibility"]["departed_only_tripinfo_efficiency_sums_comparison_eligible"]
        is False
    )
    assert receipt["metric_eligibility"]["selection_eligible"] is True
    assert receipt["city_scale_streaming_fcd_adapter_implemented"] is False
    assert receipt["run_authority"]["trusted_external_chronology_established"] is False
    assert "CITY_SCALE_STREAMING_FCD_ADAPTER_UNIMPLEMENTED" in receipt["reason_codes"]
    assert "TRUSTED_LAUNCHER_CLOSURE_UNIMPLEMENTED" in receipt["reason_codes"]


def test_pending_demand_cannot_reduce_primary_efficiency_total() -> None:
    evidence = _fixture()
    baseline = _derive(evidence)
    baseline_metrics = {row["metric_id"]: row for row in baseline["metric_records"]}

    vehicle = _ledger(evidence, "vehicle_ledger_raw")
    vehicle["steps"][1].update(
        {
            "active_after_ids": [],
            "departed_ids": [],
            "fcd_vehicle_ids": ["veh_1"],
            "pending_after_ids": ["veh_2"],
        }
    )
    vehicle["terminal"].update(
        {
            "active_ids": [],
            "pending_ids": ["veh_2"],
        }
    )
    changed = _rebind(evidence, field="vehicle_ledger_raw", raw=_canonical(vehicle))

    summary_raw = changed.summary_xml_raw.replace(
        b'inserted="2" running="1" waiting="0"',
        b'inserted="1" running="0" waiting="1"',
    )
    changed = _rebind(changed, field="summary_xml_raw", raw=summary_raw)
    fcd_row = (
        b'    <vehicle id="veh_2" x="0.00" y="1.00" speed="5.00" pos="0.00" '
        b'lane="edge_0_0" edge="edge_0"/>\n'
    )
    changed = _rebind(
        changed,
        field="fcd_xml_raw",
        raw=changed.fcd_xml_raw.replace(fcd_row, b""),
    )
    trip_row = (
        b'  <tripinfo id="veh_2" depart="0.50" departDelay="0.00" arrival="-1.00" '
        b'duration="0.50" waitingTime="0.20" waitingCount="2" timeLoss="0.10" '
        b'vaporized=""/>\n'
    )
    changed = _rebind(
        changed,
        field="tripinfo_xml_raw",
        raw=changed.tripinfo_xml_raw.replace(trip_row, b""),
    )
    pending = _derive(changed)
    pending_metrics = {row["metric_id"]: row for row in pending["metric_records"]}
    primary = "planned_demand_finite_horizon_system_time_lower_bound_sum_ms"

    assert (
        pending_metrics["duration_sum_ms"]["numerator"]
        < baseline_metrics["duration_sum_ms"]["numerator"]
    )
    assert pending_metrics[primary]["numerator"] == baseline_metrics[primary]["numerator"]
    assert pending_metrics[primary]["numerator"] == 1500
    assert pending["metric_eligibility"]["primary_efficiency_metric_comparison_eligible"] is True
    assert (
        pending["metric_eligibility"]["departed_only_tripinfo_efficiency_sums_comparison_eligible"]
        is False
    )


def test_early_removed_demand_cannot_reduce_primary_efficiency_total() -> None:
    evidence = _fixture()
    vehicle = _ledger(evidence, "vehicle_ledger_raw")
    vehicle["steps"][0].update(
        {
            "active_after_ids": [],
            "removed_ids": ["veh_1"],
        }
    )
    vehicle["steps"][1].update(
        {
            "arrived_ids": [],
            "fcd_vehicle_ids": ["veh_2"],
        }
    )
    vehicle["terminal"].update(
        {
            "arrived_ids": [],
            "removed_ids": ["veh_1"],
        }
    )
    changed = _rebind(evidence, field="vehicle_ledger_raw", raw=_canonical(vehicle))
    summary_raw = changed.summary_xml_raw.replace(
        b'inserted="1" running="1" waiting="1" ended="0" arrived="0"',
        b'inserted="1" running="0" waiting="1" ended="1" arrived="0"',
    ).replace(
        b'inserted="2" running="1" waiting="0" ended="1" arrived="1"',
        b'inserted="2" running="1" waiting="0" ended="1" arrived="0"',
    )
    changed = _rebind(changed, field="summary_xml_raw", raw=summary_raw)
    fcd_row = (
        b'    <vehicle id="veh_1" x="10.00" y="0.00" speed="10.00" pos="10.00" '
        b'lane="edge_1_0" edge="edge_1"/>\n'
    )
    changed = _rebind(
        changed,
        field="fcd_xml_raw",
        raw=changed.fcd_xml_raw.replace(fcd_row, b""),
    )
    tripinfo_raw = changed.tripinfo_xml_raw.replace(
        b'arrival="1.00" duration="1.00"',
        b'arrival="-1.00" duration="0.50"',
    ).replace(b'vaporized=""', b'vaporized="true"', 1)
    changed = _rebind(changed, field="tripinfo_xml_raw", raw=tripinfo_raw)
    receipt = _derive(changed)
    metrics = {row["metric_id"]: row for row in receipt["metric_records"]}

    assert metrics["duration_sum_ms"]["numerator"] == 1000
    assert (
        metrics["planned_demand_finite_horizon_system_time_lower_bound_sum_ms"]["numerator"] == 1500
    )
    assert metrics["failed_vehicle_count"]["numerator"] == 1


def test_rejects_non_strict_evidence_object() -> None:
    with pytest.raises(module.SumoNativeResultAdapterError, match="exact.*Evidence"):
        module.derive_native_result_receipt(  # type: ignore[arg-type]
            evidence={},
            expected_run_authority_sha256="0" * 64,
            contract_raw=CONTRACT_RAW,
        )


def test_rejects_target_time_simulation_step_call() -> None:
    evidence = _fixture()
    records = _records(evidence.execution_trace_raw)
    step_index = _first_call_index(records, "traci.simulationStep")
    payload = _trace_payload(records[step_index])
    payload["canonical_resolved_arguments"] = {"target_seconds": 0.5}
    records[step_index]["canonical_payload_json"] = _canonical_text(payload)
    raw = _rehash_records(records, genesis=_trace_genesis(evidence))
    changed = _rebind(evidence, field="execution_trace_raw", raw=raw)
    with pytest.raises(module.SumoNativeResultAdapterError, match="target-time"):
        _derive(changed)


def test_rejects_unexpected_traci_setter_even_when_rechained() -> None:
    evidence = _fixture()
    records = _records(evidence.execution_trace_raw)
    intent = dict(records[1])
    intent["canonical_payload_json"] = _canonical_text(
        {
            "canonical_resolved_arguments": {
                "allowedClasses": [],
                "laneID": "edge_0_0",
            },
            "fully_resolved_method": "traci.lane.setAllowed",
            "kind": "SETTER",
        }
    )
    intent["template_operation_id"] = "unplanned_lane_setter"
    receipt = dict(records[2])
    receipt["template_operation_id"] = "unplanned_lane_setter"
    records[1:1] = [intent, receipt]
    raw = _rehash_records(records, genesis=_trace_genesis(evidence))
    changed = _rebind(evidence, field="execution_trace_raw", raw=raw)

    with pytest.raises(module.SumoNativeResultAdapterError, match="unexpected TraCI call"):
        _derive(changed)


def test_rejects_operation_id_order_drift() -> None:
    evidence = _fixture()
    records = _records(evidence.execution_trace_raw)
    records[1]["template_operation_id"] = "step_0002_pre_time"
    records[2]["template_operation_id"] = "step_0002_pre_time"
    raw = _rehash_records(records, genesis=_trace_genesis(evidence))
    changed = _rebind(evidence, field="execution_trace_raw", raw=raw)

    with pytest.raises(module.SumoNativeResultAdapterError, match="operation id/time"):
        _derive(changed)


@pytest.mark.parametrize("drop_indexes", [{3}, {4}, {3, 4}])
def test_rejects_missing_intent_receipt_or_step(drop_indexes: set[int]) -> None:
    evidence = _fixture()
    records = [
        record
        for index, record in enumerate(_records(evidence.execution_trace_raw))
        if index not in drop_indexes
    ]
    raw = _rehash_records(records, genesis=_trace_genesis(evidence))
    changed = _rebind(evidence, field="execution_trace_raw", raw=raw)
    with pytest.raises(module.SumoNativeResultAdapterError, match="lacks|missing/extra"):
        _derive(changed)


def test_rejects_duplicate_or_terminal_extra_step() -> None:
    evidence = _fixture()
    records = _records(evidence.execution_trace_raw)
    records.extend([dict(record) for record in records[7:13]])
    raw = _rehash_records(records, genesis=_trace_genesis(evidence))
    changed = _rebind(evidence, field="execution_trace_raw", raw=raw)
    with pytest.raises(module.SumoNativeResultAdapterError, match="missing/extra|time decreased"):
        _derive(changed)


def test_rejects_broken_step_record_self_hash() -> None:
    evidence = _fixture()
    records = _records(evidence.execution_trace_raw)
    records[3]["record_sha256"] = "0" * 64
    raw = b"".join(_canonical(record) for record in records)
    changed = _rebind(evidence, field="execution_trace_raw", raw=raw)
    with pytest.raises(module.SumoNativeResultAdapterError, match="self hash"):
        _derive(changed)


def test_rejects_bool_trace_sequence_and_boundary_payload_time() -> None:
    evidence = _fixture()
    records = _records(evidence.execution_trace_raw)
    records[0]["trace_sequence"] = False
    raw = _rehash_records(
        records,
        genesis=_trace_genesis(evidence),
        rewrite_sequence=False,
    )
    changed = _rebind(evidence, field="execution_trace_raw", raw=raw)
    with pytest.raises(module.SumoNativeResultAdapterError, match="trace sequence.*exact integer"):
        _derive(changed)

    records = _records(evidence.execution_trace_raw)
    payload = _trace_payload(records[0])
    payload["boundary_time_ms"] = False
    records[0]["canonical_payload_json"] = _canonical_text(payload)
    raw = _rehash_records(records, genesis=_trace_genesis(evidence))
    changed = _rebind(evidence, field="execution_trace_raw", raw=raw)
    with pytest.raises(module.SumoNativeResultAdapterError, match="boundary time.*exact integer"):
        _derive(changed)


def test_rejects_non_none_campaign_step_receipt() -> None:
    evidence = _fixture()
    records = _records(evidence.execution_trace_raw)
    step_index = _first_call_index(records, "traci.simulationStep")
    payload = _trace_payload(records[step_index + 1])
    payload["raw_return"] = []
    records[step_index + 1]["canonical_payload_json"] = _canonical_text(payload)
    raw = _rehash_records(records, genesis=_trace_genesis(evidence))
    changed = _rebind(evidence, field="execution_trace_raw", raw=raw)
    with pytest.raises(module.SumoNativeResultAdapterError, match="Python None"):
        _derive(changed)


def test_rejects_step_time_gap() -> None:
    evidence = _fixture()
    records = _records(evidence.execution_trace_raw)
    step_index = _first_call_index(records, "traci.simulationStep")
    post_receipt_index = step_index + 3
    payload = _trace_payload(records[post_receipt_index])
    payload["raw_return"] = 0.501
    records[post_receipt_index]["canonical_payload_json"] = _canonical_text(payload)
    raw = _rehash_records(records, genesis=_trace_genesis(evidence))
    changed = _rebind(evidence, field="execution_trace_raw", raw=raw)
    with pytest.raises(module.SumoNativeResultAdapterError, match="post-step getTime"):
        _derive(changed)


def test_rejects_step_only_rechained_projection() -> None:
    evidence = _fixture()
    records = [
        record
        for record in _records(evidence.execution_trace_raw)
        if record["record_type"] in {"CALL_INTENT", "CALL_RECEIPT"}
    ]
    raw = _rehash_records(records, genesis=_trace_genesis(evidence))
    changed = _rebind(evidence, field="execution_trace_raw", raw=raw)
    with pytest.raises(module.SumoNativeResultAdapterError, match="boundary receipts"):
        _derive(changed)


def test_rejects_unknown_trace_type_and_malformed_boundary_payload() -> None:
    evidence = _fixture()
    records = _records(evidence.execution_trace_raw)
    records[0]["record_type"] = "CALL_METADATA"
    raw = _rehash_records(records, genesis=_trace_genesis(evidence))
    changed = _rebind(evidence, field="execution_trace_raw", raw=raw)
    with pytest.raises(module.SumoNativeResultAdapterError, match="record type is not allowed"):
        _derive(changed)

    records = _records(evidence.execution_trace_raw)
    payload = _trace_payload(records[0])
    payload["run_authority_raw_sha256"] = "0" * 64
    records[0]["canonical_payload_json"] = _canonical_text(payload)
    raw = _rehash_records(records, genesis=_trace_genesis(evidence))
    changed = _rebind(evidence, field="execution_trace_raw", raw=raw)
    with pytest.raises(module.SumoNativeResultAdapterError, match="exact run authority"):
        _derive(changed)


def test_trace_genesis_cannot_be_self_anchored_by_manifest() -> None:
    evidence = _fixture()
    records = _records(evidence.execution_trace_raw)
    raw = _rehash_records(records, genesis=module._sha256(b"caller-selected-genesis"))
    changed = _rebind(evidence, field="execution_trace_raw", raw=raw)
    with pytest.raises(module.SumoNativeResultAdapterError, match="predecessor differs"):
        _derive(changed)


def test_fixed_run_authority_rejects_overall_relabel_and_cross_run_splice() -> None:
    evidence = _fixture()
    expected = module._sha256(evidence.run_authority_raw)
    authority = _authority(evidence)
    authority["run_id"] = "relabeled_run"
    relabeled_authority_raw = _canonical(authority)
    manifest = json.loads(evidence.source_output_manifest_raw)
    manifest["run_id"] = "relabeled_run"
    manifest["run_authority_raw_sha256"] = module._sha256(relabeled_authority_raw)
    relabeled = replace(
        evidence,
        run_authority_raw=relabeled_authority_raw,
        source_output_manifest_raw=_canonical(manifest),
    )
    with pytest.raises(module.SumoNativeResultAdapterError, match="externally expected"):
        _derive(relabeled, expected_run_authority_sha256=expected)

    route = _ledger(evidence, "route_ledger_raw")
    route["run_id"] = "foreign_run"
    spliced = _rebind(evidence, field="route_ledger_raw", raw=_canonical(route))
    with pytest.raises(module.SumoNativeResultAdapterError, match="externally fixed run authority"):
        _derive(spliced, expected_run_authority_sha256=expected)


@pytest.mark.parametrize(
    ("field", "mutate"),
    [
        (
            "route_ledger_raw",
            lambda value: value["vehicles"][1].update({"planned_depart_time_ms": 999}),
        ),
        (
            "event_ledger_raw",
            lambda value: value["records"][1].update(
                {"affected_road_element_ids": ["foreign_edge"]}
            ),
        ),
    ],
)
def test_externally_fixed_authority_rejects_posthoc_plan_or_event_rewrite(
    field: str,
    mutate: Any,
) -> None:
    evidence = _fixture()
    ledger = _ledger(evidence, field)
    mutate(ledger)
    changed = _rebind(evidence, field=field, raw=_canonical(ledger))

    with pytest.raises(module.SumoNativeResultAdapterError, match="externally fixed run authority"):
        _derive(changed)


def test_manifest_scientific_input_or_output_namespace_cannot_drift_from_authority() -> None:
    evidence = _fixture()
    for field in ("scientific_input_manifest_sha256", "output_namespace_sha256"):
        manifest = json.loads(evidence.source_output_manifest_raw)
        manifest[field] = "0" * 64
        changed = replace(evidence, source_output_manifest_raw=_canonical(manifest))
        with pytest.raises(module.SumoNativeResultAdapterError, match=f"{field} differs"):
            _derive(changed)


def test_rejects_bool_manifest_time_before_authority_equality() -> None:
    evidence = _fixture()
    manifest = json.loads(evidence.source_output_manifest_raw)
    manifest["start_time_ms"] = False
    changed = replace(evidence, source_output_manifest_raw=_canonical(manifest))

    with pytest.raises(module.SumoNativeResultAdapterError, match="start time.*exact integer"):
        _derive(changed)


def test_rejects_manifest_raw_hash_drift() -> None:
    evidence = _fixture()
    manifest = json.loads(evidence.source_output_manifest_raw)
    manifest["artifacts"][0]["raw_sha256"] = "0" * 64
    changed = replace(evidence, source_output_manifest_raw=_canonical(manifest))
    with pytest.raises(module.SumoNativeResultAdapterError, match="binding drifted"):
        _derive(changed)


def test_rejects_runner_reported_scalar_substitution() -> None:
    evidence = _fixture()
    manifest = json.loads(evidence.source_output_manifest_raw)
    manifest["runner_reported_scalar_metrics_present"] = True
    manifest["reported_total_time_loss"] = "0.30"
    changed = replace(evidence, source_output_manifest_raw=_canonical(manifest))
    with pytest.raises(module.SumoNativeResultAdapterError, match="keys differ"):
        _derive(changed)


@pytest.mark.parametrize("bad_numeric", ["NaN", "Inf", "-Infinity"])
def test_rejects_nonfinite_native_xml_numeric_values(bad_numeric: str) -> None:
    evidence = _fixture()
    raw = evidence.fcd_xml_raw.replace(b'speed="10.00"', f'speed="{bad_numeric}"'.encode(), 1)
    changed = _rebind(evidence, field="fcd_xml_raw", raw=raw)
    with pytest.raises(module.SumoNativeResultAdapterError, match="finite plain decimal"):
        _derive(changed)


def test_identifier_containing_nan_substring_is_not_treated_as_a_number() -> None:
    evidence = _fixture()
    raw = evidence.fcd_xml_raw.replace(b'edge="edge_0"', b'edge="banana_edge"', 1)
    changed = _rebind(evidence, field="fcd_xml_raw", raw=raw)
    receipt = _derive(changed)
    assert receipt["diagnostic_native_result_derivation_pass"] is True


def test_rejects_fcd_missing_vehicle_or_duplicate_vehicle() -> None:
    evidence = _fixture()
    missing_raw = evidence.fcd_xml_raw.replace(
        (
            b'    <vehicle id="veh_2" x="0.00" y="1.00" speed="5.00" pos="0.00" '
            b'lane="edge_0_0" edge="edge_0"/>\n'
        ),
        b"",
    )
    missing = _rebind(evidence, field="fcd_xml_raw", raw=missing_raw)
    with pytest.raises(module.SumoNativeResultAdapterError, match="FCD vehicle ids"):
        _derive(missing)

    line = (
        b'    <vehicle id="veh_1" x="10.00" y="0.00" speed="10.00" pos="10.00" '
        b'lane="edge_1_0" edge="edge_1"/>\n'
    )
    duplicate_raw = evidence.fcd_xml_raw.replace(line, line + line)
    duplicate = _rebind(evidence, field="fcd_xml_raw", raw=duplicate_raw)
    with pytest.raises(module.SumoNativeResultAdapterError, match="duplicates a vehicle"):
        _derive(duplicate)


def test_rejects_summary_count_drift() -> None:
    evidence = _fixture()
    raw = evidence.summary_xml_raw.replace(b'ended="1"', b'ended="0"')
    changed = _rebind(evidence, field="summary_xml_raw", raw=raw)
    with pytest.raises(module.SumoNativeResultAdapterError, match="lifecycle replay"):
        _derive(changed)


def test_rejects_native_statistic_cross_source_drift_but_retains_nonzero_outcome() -> None:
    evidence = _fixture()
    collision_raw = evidence.statistic_xml_raw.replace(b'collisions="0"', b'collisions="1"')
    collision = _rebind(evidence, field="statistic_xml_raw", raw=collision_raw)
    with pytest.raises(module.SumoNativeResultAdapterError, match="zero status differs"):
        _derive(collision)

    braking_raw = evidence.statistic_xml_raw.replace(
        b'emergencyBraking="0"', b'emergencyBraking="1"'
    )
    braking = _rebind(evidence, field="statistic_xml_raw", raw=braking_raw)
    receipt = _derive(braking)
    assert receipt["diagnostic_native_result_derivation_pass"] is True
    assert receipt["native_statistic_safety"]["zero_safety_constraint_satisfied"] is False
    assert receipt["native_statistic_safety"]["constraint_violation_codes"] == [
        "EMERGENCY_BRAKING_NONZERO"
    ]
    assert (
        receipt["native_statistic_safety"]["predefined_feasibility_status"]
        == "CONSTRAINT_VIOLATION_RETAINED"
    )
    assert receipt["efficiency_metric_derivation_valid"] is True
    assert receipt["joint_feasibility_for_primary_comparison"] is False
    assert receipt["selection_eligible"] is False
    assert receipt["metric_eligibility"]["primary_efficiency_metric_comparison_eligible"] is False


def test_coherent_collision_and_emergency_stop_events_are_retained() -> None:
    evidence = _fixture()
    quality = _ledger(evidence, "quality_ledger_raw")
    quality["steps"][1]["collision_vehicle_ids"] = ["veh_2"]
    quality["steps"][1]["emergency_stop_vehicle_ids"] = ["veh_2"]
    changed = _rebind(evidence, field="quality_ledger_raw", raw=_canonical(quality))
    changed = _rebind(
        changed,
        field="summary_xml_raw",
        raw=changed.summary_xml_raw.replace(
            b'ended="1" arrived="1" collisions="0" teleports',
            b'ended="1" arrived="1" collisions="1" teleports',
        ),
    )
    statistic_raw = changed.statistic_xml_raw.replace(
        b'collisions="0" emergencyStops="0"',
        b'collisions="1" emergencyStops="1"',
    )
    changed = _rebind(changed, field="statistic_xml_raw", raw=statistic_raw)
    receipt = _derive(changed)

    assert receipt["diagnostic_native_result_derivation_pass"] is True
    assert receipt["native_statistic_safety"]["constraint_violation_codes"] == [
        "COLLISIONS_NONZERO",
        "EMERGENCY_STOPS_NONZERO",
    ]
    assert receipt["native_statistic_safety"]["predefined_penalty_status"] == (
        "SAFETY_PENALTY_FLAG_REQUIRED_NO_NUMERIC_MAGNITUDE"
    )
    assert receipt["quality_observations"]["collision_vehicle_observation_count"] == 1
    assert receipt["quality_observations"]["emergency_stop_vehicle_observation_count"] == 1
    assert receipt["joint_feasibility_for_primary_comparison"] is False
    assert receipt["metric_eligibility"]["selection_eligible"] is False


@pytest.mark.parametrize(
    ("quality_field", "message"),
    [
        ("collision_vehicle_ids", "collision ids"),
        ("emergency_stop_vehicle_ids", "emergency-stop ids"),
    ],
)
def test_rejects_safety_event_for_pending_vehicle(quality_field: str, message: str) -> None:
    evidence = _fixture()
    quality = _ledger(evidence, "quality_ledger_raw")
    quality["steps"][0][quality_field] = ["veh_2"]
    changed = _rebind(evidence, field="quality_ledger_raw", raw=_canonical(quality))

    with pytest.raises(module.SumoNativeResultAdapterError, match=message):
        _derive(changed)


def test_rejects_teleport_end_before_start_and_terminally_unclosed_start() -> None:
    evidence = _fixture()
    quality = _ledger(evidence, "quality_ledger_raw")
    quality["steps"][0]["teleport_end_vehicle_ids"] = ["veh_1"]
    quality["steps"][1]["teleport_start_vehicle_ids"] = ["veh_1"]
    changed = _rebind(evidence, field="quality_ledger_raw", raw=_canonical(quality))
    with pytest.raises(module.SumoNativeResultAdapterError, match="END occurs before"):
        _derive(changed)

    quality = _ledger(evidence, "quality_ledger_raw")
    quality["steps"][1]["teleport_start_vehicle_ids"] = ["veh_2"]
    changed = _rebind(evidence, field="quality_ledger_raw", raw=_canonical(quality))
    vehicle = _ledger(changed, "vehicle_ledger_raw")
    vehicle["steps"][1]["active_after_ids"] = []
    vehicle["terminal"]["active_ids"] = []
    changed = _rebind(changed, field="vehicle_ledger_raw", raw=_canonical(vehicle))
    with pytest.raises(module.SumoNativeResultAdapterError, match="buffer is not empty"):
        _derive(changed)


@pytest.mark.parametrize(
    "case",
    [
        "start_same_step_arrival",
        "start_same_step_removal",
        "buffer_without_end_arrival",
        "buffer_without_end_removal",
    ],
)
def test_rejects_teleport_terminal_transition_without_required_end(case: str) -> None:
    evidence = _fixture()
    quality = _ledger(evidence, "quality_ledger_raw")
    vehicle = _ledger(evidence, "vehicle_ledger_raw")

    if case.startswith("start_same_step"):
        quality["steps"][1]["teleport_start_vehicle_ids"] = ["veh_1"]
    else:
        quality["steps"][0]["teleport_start_vehicle_ids"] = ["veh_1"]
        vehicle["steps"][0]["active_after_ids"] = []
    if case.endswith("removal"):
        vehicle["steps"][1]["arrived_ids"] = []
        vehicle["steps"][1]["removed_ids"] = ["veh_1"]
        vehicle["terminal"]["arrived_ids"] = []
        vehicle["terminal"]["removed_ids"] = ["veh_1"]

    changed = _rebind(evidence, field="quality_ledger_raw", raw=_canonical(quality))
    changed = _rebind(changed, field="vehicle_ledger_raw", raw=_canonical(vehicle))
    message = "cannot coincide" if case.startswith("start_same_step") else "without same-step"
    with pytest.raises(module.SumoNativeResultAdapterError, match=message):
        _derive(changed)


def test_retains_teleport_end_then_same_step_arrival_but_marks_joint_ineligible() -> None:
    evidence = _fixture()
    quality = _ledger(evidence, "quality_ledger_raw")
    quality["steps"][0]["teleport_start_vehicle_ids"] = ["veh_1"]
    quality["steps"][1]["teleport_end_vehicle_ids"] = ["veh_1"]
    changed = _rebind(evidence, field="quality_ledger_raw", raw=_canonical(quality))

    vehicle = _ledger(changed, "vehicle_ledger_raw")
    vehicle["steps"][0]["active_after_ids"] = []
    vehicle["steps"][1]["fcd_vehicle_ids"] = ["veh_2"]
    changed = _rebind(changed, field="vehicle_ledger_raw", raw=_canonical(vehicle))
    fcd_row = (
        b'    <vehicle id="veh_1" x="10.00" y="0.00" speed="10.00" pos="10.00" '
        b'lane="edge_1_0" edge="edge_1"/>\n'
    )
    changed = _rebind(
        changed,
        field="fcd_xml_raw",
        raw=changed.fcd_xml_raw.replace(fcd_row, b""),
    )
    summary_raw = changed.summary_xml_raw.replace(
        b'inserted="1" running="1" waiting="1"',
        b'inserted="1" running="0" waiting="1"',
    ).replace(
        b'collisions="0" teleports="0"/>\n</summary>',
        b'collisions="0" teleports="1"/>\n</summary>',
    )
    changed = _rebind(changed, field="summary_xml_raw", raw=summary_raw)
    receipt = _derive(changed)

    assert receipt["diagnostic_native_result_derivation_pass"] is True
    assert receipt["efficiency_metric_derivation_valid"] is True
    assert receipt["joint_constraint_violation_codes"] == [
        "TELEPORT_STARTS_NONZERO",
        "TELEPORT_ENDS_NONZERO",
    ]
    assert receipt["joint_feasibility_for_primary_comparison"] is False
    assert receipt["selection_eligible"] is False


def test_rejects_native_statistic_dtd_before_safety_parser() -> None:
    evidence = _fixture()
    raw = evidence.statistic_xml_raw.replace(
        b"<statistics>",
        b'<!DOCTYPE statistics [<!ENTITY x "0">]>\n<statistics>',
    )
    changed = _rebind(evidence, field="statistic_xml_raw", raw=raw)
    with pytest.raises(module.SumoNativeResultAdapterError, match="DTD/entity"):
        _derive(changed)


def test_rejects_tripinfo_duplicate_missing_and_duration_drift() -> None:
    evidence = _fixture()
    row = (
        b'  <tripinfo id="veh_1" depart="0.00" departDelay="0.00" arrival="1.00" '
        b'duration="1.00" waitingTime="0.10" waitingCount="1" timeLoss="0.20" '
        b'vaporized=""/>\n'
    )
    duplicate_raw = evidence.tripinfo_xml_raw.replace(row, row + row)
    duplicate = _rebind(evidence, field="tripinfo_xml_raw", raw=duplicate_raw)
    with pytest.raises(module.SumoNativeResultAdapterError, match="duplicates a vehicle"):
        _derive(duplicate)

    missing_raw = evidence.tripinfo_xml_raw.replace(row, b"")
    missing = _rebind(evidence, field="tripinfo_xml_raw", raw=missing_raw)
    with pytest.raises(module.SumoNativeResultAdapterError, match="omits or adds"):
        _derive(missing)

    duration_raw = evidence.tripinfo_xml_raw.replace(b'duration="1.00"', b'duration="0.99"')
    duration = _rebind(evidence, field="tripinfo_xml_raw", raw=duration_raw)
    with pytest.raises(module.SumoNativeResultAdapterError, match="duration differs"):
        _derive(duration)


def test_rejects_tripinfo_vaporized_status_drift() -> None:
    evidence = _fixture()
    raw = evidence.tripinfo_xml_raw.replace(b'vaporized=""', b'vaporized="true"', 1)
    changed = _rebind(evidence, field="tripinfo_xml_raw", raw=raw)
    with pytest.raises(module.SumoNativeResultAdapterError, match="vaporized trip lifecycle"):
        _derive(changed)


def test_rejects_vehicle_lifecycle_duplicate_departure() -> None:
    evidence = _fixture()
    ledger = _ledger(evidence, "vehicle_ledger_raw")
    ledger["steps"][1]["departed_ids"] = ["veh_1", "veh_2"]
    changed = _rebind(evidence, field="vehicle_ledger_raw", raw=_canonical(ledger))
    with pytest.raises(module.SumoNativeResultAdapterError, match="departs twice"):
        _derive(changed)


@pytest.mark.parametrize(
    ("artifact_field", "numeric_field", "bad_value"),
    [
        ("vehicle_ledger_raw", "step_index", True),
        ("vehicle_ledger_raw", "time_before_ms", False),
        ("quality_ledger_raw", "step_index", True),
        ("quality_ledger_raw", "time_after_ms", False),
    ],
)
def test_rejects_bool_for_vehicle_and_quality_integer_fields(
    artifact_field: str,
    numeric_field: str,
    bad_value: bool,
) -> None:
    evidence = _fixture()
    ledger = _ledger(evidence, artifact_field)
    ledger["steps"][0][numeric_field] = bad_value
    changed = _rebind(evidence, field=artifact_field, raw=_canonical(ledger))

    with pytest.raises(module.SumoNativeResultAdapterError, match="exact integer"):
        _derive(changed)


def test_rejects_route_vehicle_universe_drift() -> None:
    evidence = _fixture()
    ledger = _ledger(evidence, "route_ledger_raw")
    ledger["vehicles"].pop()
    changed = _reauthorize_bound_artifact(
        evidence,
        field="route_ledger_raw",
        raw=_canonical(ledger),
    )
    with pytest.raises(module.SumoNativeResultAdapterError, match="planned universes"):
        _derive(changed)


def test_rejects_event_pair_or_signal_grid_gap() -> None:
    evidence = _fixture()
    event = _ledger(evidence, "event_ledger_raw")
    event["records"].pop()
    changed_event = _reauthorize_bound_artifact(
        evidence,
        field="event_ledger_raw",
        raw=_canonical(event),
    )
    with pytest.raises(module.SumoNativeResultAdapterError, match="one START"):
        _derive(changed_event)

    signal = _ledger(evidence, "signal_ledger_raw")
    signal["records"].pop()
    changed_signal = _rebind(evidence, field="signal_ledger_raw", raw=_canonical(signal))
    with pytest.raises(module.SumoNativeResultAdapterError, match="time boundary"):
        _derive(changed_signal)


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        (lambda ledger: ledger.update({"records": []}), "non-empty"),
        (
            lambda ledger: ledger["records"][1].update(
                {"affected_road_element_ids": ["foreign_edge"]}
            ),
            "affected road-element sets differ",
        ),
    ],
)
def test_event_semantics_reject_empty_or_start_end_scope_drift(
    mutation: Any,
    message: str,
) -> None:
    evidence = _fixture()
    event = _ledger(evidence, "event_ledger_raw")
    mutation(event)
    changed = _reauthorize_bound_artifact(
        evidence,
        field="event_ledger_raw",
        raw=_canonical(event),
    )

    with pytest.raises(module.SumoNativeResultAdapterError, match=message):
        _derive(changed)


def test_rejects_unclosed_quality_outputs() -> None:
    evidence = _fixture()
    quality = _ledger(evidence, "quality_ledger_raw")
    quality["terminal"]["outputs_closed"] = False
    changed = _rebind(evidence, field="quality_ledger_raw", raw=_canonical(quality))
    with pytest.raises(module.SumoNativeResultAdapterError, match="closure"):
        _derive(changed)

    quality = _ledger(evidence, "quality_ledger_raw")
    quality["terminal"]["fatal_error_count"] = False
    changed = _rebind(evidence, field="quality_ledger_raw", raw=_canonical(quality))
    with pytest.raises(
        module.SumoNativeResultAdapterError, match="fatal-error count.*exact integer"
    ):
        _derive(changed)


def test_rejects_xml_dtd_and_noncanonical_json_ledger() -> None:
    evidence = _fixture()
    dtd_raw = evidence.summary_xml_raw.replace(
        b"<summary>", b'<!DOCTYPE summary [<!ENTITY x "1">]>\n<summary>'
    )
    dtd = _rebind(evidence, field="summary_xml_raw", raw=dtd_raw)
    with pytest.raises(module.SumoNativeResultAdapterError, match="DTD/entity"):
        _derive(dtd)

    noncanonical_raw = evidence.route_ledger_raw.replace(b"\n", b" \n")
    noncanonical = _reauthorize_bound_artifact(
        evidence,
        field="route_ledger_raw",
        raw=noncanonical_raw,
    )
    with pytest.raises(module.SumoNativeResultAdapterError, match="not canonical JSON"):
        _derive(noncanonical)


def test_contract_is_pinned_and_cannot_enable_formal_admission() -> None:
    contract = json.loads(CONTRACT_RAW)
    assert module._sha256(CONTRACT_RAW) == module.EXPECTED_CONTRACT_SHA256
    assert contract["admission_policy"]["formal_admission_can_pass"] is False
    assert contract["admission_policy"]["scientific_inference_can_pass"] is False
    assert contract["execution_trace_replay"]["target_time_argument_allowed"] is False
    assert contract["execution_trace_replay"]["bounded_mixed_execution_trace_required"] is True
    assert contract["execution_trace_replay"]["step_only_rechained_projection_allowed"] is False
    assert contract["execution_trace_replay"]["allowed_record_types"] == [
        "BOUNDARY_RECEIPT",
        "CALL_INTENT",
        "CALL_RECEIPT",
    ]
    assert (
        contract["run_authority_policy"]["expected_raw_sha256_must_be_supplied_outside_manifest"]
        is True
    )
    assert "planned_route_ledger_raw_sha256" in contract["run_authority_policy"]["required_fields"]
    assert "extreme_event_ledger_raw_sha256" in contract["run_authority_policy"]["required_fields"]
    assert contract["run_authority_policy"]["trusted_external_chronology_established"] is False
    assert (
        contract["metric_derivation"]["departed_only_tripinfo_efficiency_sums_comparison_eligible"]
        is False
    )
    assert contract["safety_event_policy"]["nonzero_action"] == (
        "RETAIN_RESULT_AND_MARK_PREDEFINED_CONSTRAINT_VIOLATION"
    )
    assert contract["safety_event_policy"]["joint_feasibility_required_for_primary_comparison"]
    assert contract["execution_trace_replay"]["unexpected_traci_call_action"] == "HARD_FAILURE"
    assert contract["execution_trace_replay"]["control_action_evidence_integrated"] is False
    assert "FOUR_STAGE_SIX_BOUNDARY_CONTROL_READBACK_UNIMPLEMENTED" in contract["formal_blockers"]
    assert contract["json_policy"]["all_json_integer_fields_require_exact_int_not_bool"]
    assert contract["cross_source_requirements"][
        "teleport_buffer_terminal_event_requires_same_step_end"
    ]
    assert contract["cross_source_requirements"]["teleport_start_disjoint_from_arrival_and_removal"]
    assert contract["scale_boundary"]["city_scale_streaming_fcd_adapter_implemented"] is False

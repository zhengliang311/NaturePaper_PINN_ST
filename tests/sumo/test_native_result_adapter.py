from __future__ import annotations

import json
from dataclasses import replace
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

from cascade_pinn.sumo import baseline_selection_raw_replay_v05 as baseline_module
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
        "TELEPORT_ENDS_NONZERO",
        "TELEPORT_STARTS_NONZERO",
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


def _reauthorize_scientific_input(
    evidence: module.SumoNativeResultEvidence,
    scientific_input_raw: bytes,
) -> module.SumoNativeResultEvidence:
    authority = json.loads(evidence.run_authority_raw)
    authority["adapter_contract_raw_sha256"] = module.EXPECTED_PAIRED_EVENT_CONTRACT_SHA256
    authority["scientific_input_manifest_sha256"] = module._sha256(scientific_input_raw)
    authority_raw = _canonical(authority)
    authority_raw_sha256 = module._sha256(authority_raw)
    records = _records(evidence.execution_trace_raw)
    for index in (0, len(records) - 1):
        payload = _trace_payload(records[index])
        payload["run_authority_raw_sha256"] = authority_raw_sha256
        records[index]["canonical_payload_json"] = _canonical_text(payload)
    trace_raw = _rehash_records(
        records,
        genesis=authority["prelaunch_execution_trace_head_sha256"],
    )
    manifest = json.loads(evidence.source_output_manifest_raw)
    manifest["adapter_contract_raw_sha256"] = module.EXPECTED_PAIRED_EVENT_CONTRACT_SHA256
    manifest["run_authority_raw_sha256"] = authority_raw_sha256
    manifest["scientific_input_manifest_sha256"] = module._sha256(scientific_input_raw)
    trace_row = next(
        item for item in manifest["artifacts"] if item["artifact_id"] == "execution_trace"
    )
    trace_row["byte_length"] = len(trace_raw)
    trace_row["raw_sha256"] = module._sha256(trace_raw)
    manifest["execution_trace_head_sha256"] = records[-1]["record_sha256"]
    manifest["execution_trace_record_count"] = len(records)
    return replace(
        evidence,
        execution_trace_raw=trace_raw,
        run_authority_raw=authority_raw,
        source_output_manifest_raw=_canonical(manifest),
    )


def _reauthorize_sumo_cli(
    evidence: module.SumoNativeResultEvidence,
    argv: list[str],
) -> module.SumoNativeResultEvidence:
    authority = json.loads(evidence.run_authority_raw)
    authority["sumo_cli_argv"] = argv
    authority["sumo_cli_argv_sha256"] = module._sha256(_canonical(argv))
    authority_raw = _canonical(authority)
    authority_raw_sha256 = module._sha256(authority_raw)
    records = _records(evidence.execution_trace_raw)
    for index in (0, len(records) - 1):
        payload = _trace_payload(records[index])
        payload["run_authority_raw_sha256"] = authority_raw_sha256
        records[index]["canonical_payload_json"] = _canonical_text(payload)
    trace_raw = _rehash_records(
        records,
        genesis=authority["prelaunch_execution_trace_head_sha256"],
    )
    manifest = json.loads(evidence.source_output_manifest_raw)
    manifest["run_authority_raw_sha256"] = authority_raw_sha256
    manifest["sumo_cli_argv_sha256"] = authority["sumo_cli_argv_sha256"]
    trace_row = next(
        item for item in manifest["artifacts"] if item["artifact_id"] == "execution_trace"
    )
    trace_row["byte_length"] = len(trace_raw)
    trace_row["raw_sha256"] = module._sha256(trace_raw)
    manifest["execution_trace_head_sha256"] = records[-1]["record_sha256"]
    manifest["execution_trace_record_count"] = len(records)
    return replace(
        evidence,
        execution_trace_raw=trace_raw,
        run_authority_raw=authority_raw,
        source_output_manifest_raw=_canonical(manifest),
    )


def _baseline_selection_fixture() -> tuple[
    baseline_module.BaselineSelectionRawEvidenceV05,
    str,
]:
    source_commit = "1" * 40
    methods = ["alternate_baseline", "strongest_baseline"]
    configurations = {method_id: f"configuration:{method_id}".encode() for method_id in methods}
    dependencies = {method_id: f"dependency:{method_id}".encode() for method_id in methods}
    implementations = {method_id: f"implementation:{method_id}".encode() for method_id in methods}
    budgets = {method_id: b"fixed-work:two-sumo-steps" for method_id in methods}
    builds = {method_id: f"build:{method_id}".encode() for method_id in methods}
    entrypoints = {method_id: f"entrypoint:{method_id}".encode() for method_id in methods}
    registry_raw = _canonical(
        {
            "comparator_universe_id": "baseline-universe-test",
            "comparators": [
                {
                    "budget_specification_raw_sha256": module._sha256(budgets[method_id]),
                    "build_manifest_raw_sha256": module._sha256(builds[method_id]),
                    "configuration_raw_sha256": module._sha256(configurations[method_id]),
                    "dependency_lock_raw_sha256": module._sha256(dependencies[method_id]),
                    "entrypoint_argv_raw_sha256": module._sha256(entrypoints[method_id]),
                    "implementation_artifact_raw_sha256": module._sha256(
                        implementations[method_id]
                    ),
                    "method_id": method_id,
                }
                for method_id in methods
            ],
            "frozen_source_commit": source_commit,
            "schema_version": baseline_module.REGISTRY_SCHEMA_VERSION,
        }
    )
    locked_design_artifacts = {
        role: f"locked-design:{role}".encode()
        for role in baseline_module.LOCKED_DESIGN_ARTIFACT_ROLES
    }
    main_template_raw = _canonical(
        {
            "baseline_method_ids_retained_in_locked_evaluation": methods,
            "calibration_parent_event_cluster_ids": [
                "event-cluster-001",
                "event-cluster-002",
            ],
            "candidate_method_id": "cascade_pinn_candidate",
            "event_arms": ["EVENT", "NO_EVENT"],
            "frozen_source_commit": source_commit,
            "locked_design_artifact_raw_sha256_by_role": {
                role: module._sha256(locked_design_artifacts[role])
                for role in baseline_module.LOCKED_DESIGN_ARTIFACT_ROLES
            },
            "locked_design_id": "locked-design-test",
            "locked_parent_event_cluster_ids": ["locked-event-cluster-001"],
            "locked_result_artifact_raw_sha256_values": [],
            "primary_metric_id": baseline_module.PRIMARY_METRIC_ID,
            "schema_version": baseline_module.MAIN_TEMPLATE_SCHEMA_VERSION,
        }
    )
    case_template_native = _fixture(run_id="event_record_template")
    event_records = json.loads(case_template_native.event_ledger_raw)["records"]
    planned_route_vehicles = json.loads(case_template_native.route_ledger_raw)["vehicles"]
    case_rows: list[dict[str, Any]] = []
    case_specs: dict[str, bytes] = {}
    road_networks: dict[str, bytes] = {}
    traffic_demands: dict[str, bytes] = {}
    planned_route_plans: dict[str, bytes] = {}
    event_specifications: dict[str, bytes] = {}
    signal_specifications: dict[str, bytes] = {}
    seed_specifications: dict[str, bytes] = {}
    sumo_configurations: dict[str, bytes] = {}
    sumo_command_specifications: dict[str, bytes] = {}
    exact_sumo_cli_argv = [
        "sumo",
        "--step-length",
        "0.5",
        "--summary-output",
        "summary.xml",
    ]
    unit_weights = {
        "unit-001": {"denominator": 3, "numerator": 1},
        "unit-002": {"denominator": 3, "numerator": 2},
    }
    for unit_number in (1, 2):
        unit_id = f"unit-{unit_number:03d}"
        city_id = f"city-{unit_number:03d}"
        cluster_id = f"event-cluster-{unit_number:03d}"
        demand_replicate_id = f"demand-replicate-{unit_number:03d}"
        for repeat_number in (1, 2):
            repeat_id = f"repeat-{repeat_number:03d}"
            seed_raw = _canonical(
                {
                    "algorithmic_initialization_seed": repeat_number,
                    "event_realization_seed": 40 + 10 * unit_number + 3,
                    "route_choice_seed": 40 + 10 * unit_number + 2,
                    "schema_version": baseline_module.RANDOM_SEED_SPEC_SCHEMA_VERSION,
                    "sumo_simulation_seed": 40 + 10 * unit_number + 4,
                    "traffic_demand_seed": 40 + 10 * unit_number + 1,
                }
            )
            for event_arm in ("EVENT", "NO_EVENT"):
                arm_id = event_arm.lower().replace("_", "-")
                case_id = f"{unit_id}-{repeat_id}-{arm_id}"
                road_networks[case_id] = f"road-network:{unit_id}".encode()
                traffic_demands[case_id] = f"traffic-demand:{unit_id}".encode()
                planned_route_plans[case_id] = _canonical(
                    {
                        "schema_version": baseline_module.PLANNED_ROUTE_PLAN_SCHEMA_VERSION,
                        "vehicles": planned_route_vehicles,
                    }
                )
                signal_specifications[case_id] = (
                    f"signal-evaluation-context:{unit_id}".encode()
                )
                seed_specifications[case_id] = seed_raw
                sumo_configurations[case_id] = f"sumo-configuration:{unit_id}".encode()
                sumo_command_specifications[case_id] = _canonical(
                    {
                        "caller_classified_semantic_tokens_allowed": False,
                        "exact_sumo_cli_argv": exact_sumo_cli_argv,
                        "output_namespace_transport": (
                            "OUT_OF_BAND_ISOLATED_WORKING_DIRECTORY"
                        ),
                        "schema_version": baseline_module.SUMO_COMMAND_SPEC_SCHEMA_VERSION,
                        "shell_command_allowed": False,
                        "sumo_configuration_raw_sha256": module._sha256(
                            sumo_configurations[case_id]
                        ),
                    }
                )
                event_specifications[case_id] = _canonical(
                    {
                        "event_arm": event_arm,
                        "records": event_records if event_arm == "EVENT" else [],
                        "schema_version": (
                            "T2-BASELINE-EXTREME-EVENT-SPECIFICATION-v0.5.0"
                        ),
                    }
                )
                case_specs[case_id] = _canonical(
                    {
                        "algorithmic_repeat_id": repeat_id,
                        "algorithmic_repeat_type": baseline_module.ALGORITHMIC_REPEAT_TYPE,
                        "calibration_case_id": case_id,
                        "city_id": city_id,
                        "event_arm": event_arm,
                        "extreme_event_specification_raw_sha256": module._sha256(
                            event_specifications[case_id]
                        ),
                        "parent_event_cluster_id": cluster_id,
                        "planned_route_vehicle_plan_raw_sha256": module._sha256(
                            planned_route_plans[case_id]
                        ),
                        "random_seed_specification_raw_sha256": module._sha256(
                            seed_specifications[case_id]
                        ),
                        "road_network_raw_sha256": module._sha256(road_networks[case_id]),
                        "schema_version": baseline_module.CASE_SPEC_SCHEMA_VERSION,
                        "scientific_unit_id": unit_id,
                        "signal_control_evaluation_specification_raw_sha256": (
                            module._sha256(signal_specifications[case_id])
                        ),
                        "start_time_ms": 0,
                        "step_length_ms": 500,
                        "sumo_command_specification_raw_sha256": module._sha256(
                            sumo_command_specifications[case_id]
                        ),
                        "sumo_configuration_raw_sha256": module._sha256(
                            sumo_configurations[case_id]
                        ),
                        "terminal_time_ms": 1000,
                        "traffic_demand_raw_sha256": module._sha256(
                            traffic_demands[case_id]
                        ),
                        "traffic_demand_replicate_id": demand_replicate_id,
                    }
                )
                case_rows.append(
                    {
                        "algorithmic_repeat_id": repeat_id,
                        "algorithmic_repeat_type": (
                            baseline_module.ALGORITHMIC_REPEAT_TYPE
                        ),
                        "calibration_case_id": case_id,
                        "case_specification_raw_sha256": module._sha256(
                            case_specs[case_id]
                        ),
                        "city_id": city_id,
                        "event_arm": event_arm,
                        "parent_event_cluster_id": cluster_id,
                        "scientific_unit_id": unit_id,
                        "split_role": "CALIBRATION",
                        "traffic_demand_replicate_id": demand_replicate_id,
                        "unit_weight": unit_weights[unit_id],
                    }
                )

    native_by_execution: dict[str, module.SumoNativeResultEvidence] = {}
    scientific_inputs: dict[str, bytes] = {}
    execution_records: list[dict[str, Any]] = []
    comparator_hash_fields = (
        "budget_specification_raw_sha256",
        "build_manifest_raw_sha256",
        "configuration_raw_sha256",
        "dependency_lock_raw_sha256",
        "entrypoint_argv_raw_sha256",
        "implementation_artifact_raw_sha256",
    )
    comparator_by_method = {
        row["method_id"]: row for row in json.loads(registry_raw)["comparators"]
    }
    for method_id in methods:
        for case_row in case_rows:
            case_id = case_row["calibration_case_id"]
            execution_id = f"{method_id}:{case_id}"
            attempt_id = f"attempt:{execution_id}"
            native = _fixture(run_id=f"baseline_{method_id}_{case_id}")
            if case_row["event_arm"] == "NO_EVENT":
                event_ledger = json.loads(native.event_ledger_raw)
                event_ledger["records"] = []
                native = _reauthorize_bound_artifact(
                    native,
                    field="event_ledger_raw",
                    raw=_canonical(event_ledger),
                )
            authority = json.loads(native.run_authority_raw)
            scientific_input_raw = _canonical(
                {
                    "attempt_id": attempt_id,
                    "attempt_index": 1,
                    "attempt_policy_id": "ONE_FROZEN_ATTEMPT_PER_METHOD_CASE_v0.5",
                    "calibration_case_specification_raw_sha256": module._sha256(
                        case_specs[case_id]
                    ),
                    "comparator_artifact_raw_sha256_by_role": {
                        field: comparator_by_method[method_id][field]
                        for field in comparator_hash_fields
                    },
                    "main_experiment_template_raw_sha256": module._sha256(main_template_raw),
                    "method_id": method_id,
                    "output_namespace_sha256": authority["output_namespace_sha256"],
                    "schema_version": baseline_module.SCIENTIFIC_INPUT_SCHEMA_VERSION,
                    "source_commit": source_commit,
                    "sumo_command_specification_raw_sha256": module._sha256(
                        sumo_command_specifications[case_id]
                    ),
                }
            )
            native = _reauthorize_scientific_input(native, scientific_input_raw)
            authority = json.loads(native.run_authority_raw)
            scientific_inputs[execution_id] = scientific_input_raw
            native_by_execution[execution_id] = native
            execution_records.append(
                {
                    "attempt_id": attempt_id,
                    "attempt_index": 1,
                    "attempt_policy_id": "ONE_FROZEN_ATTEMPT_PER_METHOD_CASE_v0.5",
                    "calibration_case_id": case_id,
                    "execution_id": execution_id,
                    "expected_run_authority_raw_sha256": module._sha256(
                        native.run_authority_raw
                    ),
                    "expected_scientific_input_manifest_raw_sha256": module._sha256(
                        scientific_input_raw
                    ),
                    "method_id": method_id,
                    "output_namespace_sha256": authority["output_namespace_sha256"],
                }
            )
    roster_raw = _canonical(
        {
            "calibration_cases": case_rows,
            "comparator_registry_raw_sha256": module._sha256(registry_raw),
            "eligibility_policy": {
                "maximum_failed_vehicle_fraction_per_case": {
                    "denominator": 1,
                    "numerator": 0,
                },
                "maximum_no_event_excess_per_repeat_case_ms_per_planned_vehicle": {
                    "denominator": 1,
                    "numerator": 0,
                },
                "maximum_no_event_excess_per_scientific_unit_mean_ms_per_planned_vehicle": {
                    "denominator": 1,
                    "numerator": 0,
                },
                "maximum_no_event_excess_weighted_mean_ms_per_planned_vehicle": {
                    "denominator": 1,
                    "numerator": 0,
                },
                "maximum_weighted_no_event_mean_ms_per_planned_vehicle": {
                    "denominator": 1,
                    "numerator": 1000,
                },
                "minimum_completion_rate_per_case": {"denominator": 2, "numerator": 1},
                "no_event_guard_reference_method_id": "alternate_baseline",
            },
            "execution_records": execution_records,
            "frozen_source_commit": source_commit,
            "main_experiment_template_raw_sha256": module._sha256(main_template_raw),
            "roster_id": "baseline-calibration-roster-test",
            "schema_version": baseline_module.ROSTER_SCHEMA_VERSION,
        }
    )
    return (
        baseline_module.BaselineSelectionRawEvidenceV05(
            comparator_registry_raw=registry_raw,
            calibration_roster_raw=roster_raw,
            main_experiment_template_raw=main_template_raw,
            locked_design_artifact_raw_by_role=locked_design_artifacts,
            calibration_case_specification_raw_by_case=case_specs,
            road_network_raw_by_case=road_networks,
            traffic_demand_raw_by_case=traffic_demands,
            planned_route_vehicle_plan_raw_by_case=planned_route_plans,
            extreme_event_specification_raw_by_case=event_specifications,
            signal_control_evaluation_specification_raw_by_case=signal_specifications,
            random_seed_specification_raw_by_case=seed_specifications,
            sumo_configuration_raw_by_case=sumo_configurations,
            sumo_command_specification_raw_by_case=sumo_command_specifications,
            comparator_configuration_raw_by_method=configurations,
            comparator_dependency_lock_raw_by_method=dependencies,
            comparator_implementation_artifact_raw_by_method=implementations,
            comparator_budget_specification_raw_by_method=budgets,
            comparator_build_manifest_raw_by_method=builds,
            comparator_entrypoint_argv_raw_by_method=entrypoints,
            scientific_input_manifest_raw_by_execution_id=scientific_inputs,
            native_evidence_by_execution_id=native_by_execution,
        ),
        source_commit,
    )


def _baseline_candidate() -> tuple[
    bytes,
    baseline_module.BaselineSelectionRawEvidenceV05,
    str,
]:
    evidence, source_commit = _baseline_selection_fixture()
    raw = baseline_module.generate_baseline_selection_candidate_v05(
        evidence=evidence,
        generator_source_commit=source_commit,
    )
    return raw, evidence, source_commit


def test_baseline_selection_replays_native_metrics_with_exact_rational_tie_break() -> None:
    raw, evidence, source_commit = _baseline_candidate()
    candidate = json.loads(raw)
    assert candidate["diagnostic_primary_comparator_method_id_or_null"] is None
    assert candidate["exact_primary_co_winner_method_ids"] == [
        "alternate_baseline",
        "strongest_baseline",
    ]
    assert (
        candidate["administrative_tie_break_representative_method_id_or_null"]
        == "alternate_baseline"
    )
    assert candidate["selection_scope"] == baseline_module.SELECTION_SCOPE
    assert candidate["aggregation_rule"] == baseline_module.AGGREGATION_RULE
    assert candidate["external_selection_chronology_established"] is False
    assert candidate["production_city_scale_native_replay_supported"] is False
    assert candidate["extreme_event_actuation_and_readback_closure_established"] is False
    assert candidate["traffic_signal_control_action_closure_established"] is False
    assert candidate["formal_no_event_noninferiority_established"] is False
    assert candidate["scientifically_supported_primary_comparator_method_id_or_null"] is None
    assert candidate["scientifically_unique_primary_comparator_established"] is False
    assert candidate["selection_stability_established"] is False
    assert candidate["trusted_attempt_chronology_established"] is False
    assert candidate["trusted_launcher_input_consumption_established"] is False
    assert all(value is False for value in candidate["admission_policy"].values())
    assert "score_hex" not in raw.decode("ascii")
    assert '"selected_method_id"' not in raw.decode("ascii")
    for record in candidate["method_score_records"]:
        assert record["primary_selection_eligible"] is True
        assert record["weighted_event_mean_ms_per_planned_vehicle"] == {
            "denominator": 1,
            "numerator": 750,
        }
        assert record["weighted_no_event_mean_ms_per_planned_vehicle"] == {
            "denominator": 1,
            "numerator": 750,
        }
        assert record["weighted_paired_degradation_ms_per_planned_vehicle"] == {
            "denominator": 1,
            "numerator": 0,
        }
        assert len(record["scientific_unit_records"]) == 2
        assert all(
            len(unit_record["repeat_records"]) == 2
            for unit_record in record["scientific_unit_records"]
        )
    verified = baseline_module.verify_baseline_selection_candidate_v05(
        raw,
        expected_candidate_raw_sha256=module._sha256(raw),
        evidence=evidence,
        expected_generator_source_commit=source_commit,
    )
    assert verified == candidate


def test_baseline_selection_rejects_incomplete_or_swapped_native_roster() -> None:
    evidence, source_commit = _baseline_selection_fixture()
    missing = dict(evidence.native_evidence_by_execution_id)
    missing.pop(sorted(missing)[0])
    with pytest.raises(
        baseline_module.BaselineSelectionRawReplayV05Error,
        match="complete frozen execution roster",
    ):
        baseline_module.generate_baseline_selection_candidate_v05(
            evidence=replace(evidence, native_evidence_by_execution_id=missing),
            generator_source_commit=source_commit,
        )

    swapped = dict(evidence.native_evidence_by_execution_id)
    first, second = sorted(swapped)[:2]
    swapped[first], swapped[second] = swapped[second], swapped[first]
    with pytest.raises(
        baseline_module.BaselineSelectionRawReplayV05Error,
        match="native calibration replay failed",
    ):
        baseline_module.generate_baseline_selection_candidate_v05(
            evidence=replace(evidence, native_evidence_by_execution_id=swapped),
            generator_source_commit=source_commit,
        )


def test_baseline_selection_rejects_locked_split_and_comparator_byte_drift() -> None:
    evidence, source_commit = _baseline_selection_fixture()
    roster = json.loads(evidence.calibration_roster_raw)
    roster["calibration_cases"][0]["split_role"] = "LOCKED_TEST"
    with pytest.raises(
        baseline_module.BaselineSelectionRawReplayV05Error,
        match="locked or unknown split",
    ):
        baseline_module.generate_baseline_selection_candidate_v05(
            evidence=replace(evidence, calibration_roster_raw=_canonical(roster)),
            generator_source_commit=source_commit,
        )

    configurations = dict(evidence.comparator_configuration_raw_by_method)
    configurations["alternate_baseline"] += b":post-freeze-mutation"
    with pytest.raises(
        baseline_module.BaselineSelectionRawReplayV05Error,
        match="configuration evidence raw hash differs",
    ):
        baseline_module.generate_baseline_selection_candidate_v05(
            evidence=replace(
                evidence,
                comparator_configuration_raw_by_method=configurations,
            ),
            generator_source_commit=source_commit,
        )


def test_baseline_selection_complete_regeneration_rejects_rehashed_selected_method() -> None:
    raw, evidence, source_commit = _baseline_candidate()
    forged = json.loads(raw)
    forged["diagnostic_primary_comparator_method_id_or_null"] = "strongest_baseline"
    forged.pop("selection_candidate_payload_sha256")
    forged["selection_candidate_payload_sha256"] = baseline_module._payload_sha256(forged)
    forged_raw = _canonical(forged)
    with pytest.raises(
        baseline_module.BaselineSelectionRawReplayV05Error,
        match="complete native regeneration",
    ):
        baseline_module.verify_baseline_selection_candidate_v05(
            forged_raw,
            expected_candidate_raw_sha256=module._sha256(forged_raw),
            evidence=evidence,
            expected_generator_source_commit=source_commit,
        )


def test_baseline_selection_rejects_method_specific_sumo_traffic_semantics() -> None:
    evidence, source_commit = _baseline_selection_fixture()
    execution_id = next(
        item
        for item in evidence.native_evidence_by_execution_id
        if item.startswith("strongest_baseline:")
        and item.endswith("event")
        and not item.endswith("no-event")
    )
    native = evidence.native_evidence_by_execution_id[execution_id]
    authority = json.loads(native.run_authority_raw)
    changed_native = _reauthorize_sumo_cli(
        native,
        [*authority["sumo_cli_argv"], "--time-to-teleport", "999"],
    )
    native_by_execution = dict(evidence.native_evidence_by_execution_id)
    native_by_execution[execution_id] = changed_native
    roster = json.loads(evidence.calibration_roster_raw)
    roster_row = next(
        row for row in roster["execution_records"] if row["execution_id"] == execution_id
    )
    roster_row["expected_run_authority_raw_sha256"] = module._sha256(
        changed_native.run_authority_raw
    )
    with pytest.raises(
        baseline_module.BaselineSelectionRawReplayV05Error,
        match="native SUMO CLI argv differs",
    ):
        baseline_module.generate_baseline_selection_candidate_v05(
            evidence=replace(
                evidence,
                calibration_roster_raw=_canonical(roster),
                native_evidence_by_execution_id=native_by_execution,
            ),
            generator_source_commit=source_commit,
        )


def test_baseline_case_validation_rejects_repeat_scenario_drift_and_seed_reuse() -> None:
    evidence, _ = _baseline_selection_fixture()
    roster = json.loads(evidence.calibration_roster_raw)
    original_rows = {
        row["calibration_case_id"]: dict(row) for row in roster["calibration_cases"]
    }

    case_specs = dict(evidence.calibration_case_specification_raw_by_case)
    traffic_demands = dict(evidence.traffic_demand_raw_by_case)
    drift_raw = b"traffic-demand:unit-001:forged-repeat-drift"
    for case_id in original_rows:
        if "unit-001-repeat-002" not in case_id:
            continue
        traffic_demands[case_id] = drift_raw
        spec = json.loads(case_specs[case_id])
        spec["traffic_demand_raw_sha256"] = module._sha256(drift_raw)
        case_specs[case_id] = _canonical(spec)
        original_rows[case_id]["case_specification_raw_sha256"] = module._sha256(
            case_specs[case_id]
        )
    with pytest.raises(
        baseline_module.BaselineSelectionRawReplayV05Error,
        match="algorithmic repeats change frozen traffic or simulation inputs",
    ):
        baseline_module._case_specifications(
            evidence=replace(
                evidence,
                calibration_case_specification_raw_by_case=case_specs,
                traffic_demand_raw_by_case=traffic_demands,
            ),
            case_rows=original_rows,
        )

    case_specs = dict(evidence.calibration_case_specification_raw_by_case)
    route_plans = dict(evidence.planned_route_vehicle_plan_raw_by_case)
    rows = {
        row["calibration_case_id"]: dict(row) for row in roster["calibration_cases"]
    }
    for case_id in rows:
        if "unit-001-repeat-002" not in case_id:
            continue
        plan = json.loads(route_plans[case_id])
        plan["vehicles"][0]["route_edge_ids"][-1] = "edge_forged"
        route_plans[case_id] = _canonical(plan)
        spec = json.loads(case_specs[case_id])
        spec["planned_route_vehicle_plan_raw_sha256"] = module._sha256(
            route_plans[case_id]
        )
        case_specs[case_id] = _canonical(spec)
        rows[case_id]["case_specification_raw_sha256"] = module._sha256(case_specs[case_id])
    with pytest.raises(
        baseline_module.BaselineSelectionRawReplayV05Error,
        match="algorithmic repeats change frozen traffic or simulation inputs",
    ):
        baseline_module._case_specifications(
            evidence=replace(
                evidence,
                calibration_case_specification_raw_by_case=case_specs,
                planned_route_vehicle_plan_raw_by_case=route_plans,
            ),
            case_rows=rows,
        )

    case_specs = dict(evidence.calibration_case_specification_raw_by_case)
    seed_specifications = dict(evidence.random_seed_specification_raw_by_case)
    repeat_one_seed = next(
        raw
        for case_id, raw in seed_specifications.items()
        if "unit-001-repeat-001" in case_id
    )
    rows = {
        row["calibration_case_id"]: dict(row) for row in roster["calibration_cases"]
    }
    for case_id in rows:
        if "unit-001-repeat-002" not in case_id:
            continue
        seed_specifications[case_id] = repeat_one_seed
        spec = json.loads(case_specs[case_id])
        spec["random_seed_specification_raw_sha256"] = module._sha256(repeat_one_seed)
        case_specs[case_id] = _canonical(spec)
        rows[case_id]["case_specification_raw_sha256"] = module._sha256(case_specs[case_id])
    with pytest.raises(
        baseline_module.BaselineSelectionRawReplayV05Error,
        match="algorithmic repeats reuse an initialization seed",
    ):
        baseline_module._case_specifications(
            evidence=replace(
                evidence,
                calibration_case_specification_raw_by_case=case_specs,
                random_seed_specification_raw_by_case=seed_specifications,
            ),
            case_rows=rows,
        )


def test_baseline_selection_rejects_locked_design_or_attempt_drift() -> None:
    evidence, source_commit = _baseline_selection_fixture()
    locked_artifacts = dict(evidence.locked_design_artifact_raw_by_role)
    locked_artifacts["analysis_plan"] += b":post-freeze-drift"
    with pytest.raises(
        baseline_module.BaselineSelectionRawReplayV05Error,
        match="locked-design artifact raw hash differs",
    ):
        baseline_module.generate_baseline_selection_candidate_v05(
            evidence=replace(evidence, locked_design_artifact_raw_by_role=locked_artifacts),
            generator_source_commit=source_commit,
        )

    roster = json.loads(evidence.calibration_roster_raw)
    roster["execution_records"][0]["attempt_index"] = 2
    with pytest.raises(
        baseline_module.BaselineSelectionRawReplayV05Error,
        match="calibration attempt policy differs",
    ):
        baseline_module.generate_baseline_selection_candidate_v05(
            evidence=replace(evidence, calibration_roster_raw=_canonical(roster)),
            generator_source_commit=source_commit,
        )

    evidence, source_commit = _baseline_selection_fixture()
    manifests = dict(evidence.scientific_input_manifest_raw_by_execution_id)
    execution_id = sorted(manifests)[0]
    manifest = json.loads(manifests[execution_id])
    manifest["attempt_index"] = True
    manifests[execution_id] = _canonical(manifest)
    native_by_execution = dict(evidence.native_evidence_by_execution_id)
    native_by_execution[execution_id] = _reauthorize_scientific_input(
        native_by_execution[execution_id], manifests[execution_id]
    )
    roster = json.loads(evidence.calibration_roster_raw)
    execution_row = next(
        row for row in roster["execution_records"] if row["execution_id"] == execution_id
    )
    execution_row["expected_scientific_input_manifest_raw_sha256"] = module._sha256(
        manifests[execution_id]
    )
    execution_row["expected_run_authority_raw_sha256"] = module._sha256(
        native_by_execution[execution_id].run_authority_raw
    )
    with pytest.raises(
        baseline_module.BaselineSelectionRawReplayV05Error,
        match="scientific-input manifest differs",
    ):
        baseline_module.generate_baseline_selection_candidate_v05(
            evidence=replace(
                evidence,
                calibration_roster_raw=_canonical(roster),
                scientific_input_manifest_raw_by_execution_id=manifests,
                native_evidence_by_execution_id=native_by_execution,
            ),
            generator_source_commit=source_commit,
        )

    roster["execution_records"][0]["attempt_index"] = True
    with pytest.raises(
        baseline_module.BaselineSelectionRawReplayV05Error,
        match="calibration attempt policy differs",
    ):
        baseline_module.generate_baseline_selection_candidate_v05(
            evidence=replace(evidence, calibration_roster_raw=_canonical(roster)),
            generator_source_commit=source_commit,
        )


@pytest.mark.parametrize(
    ("excess_by_coordinate", "expected_reason", "unexpected_reason"),
    [
        (
            {
                ("unit-001", "repeat-001"): 10,
                ("unit-001", "repeat-002"): -10,
            },
            "ONE_OR_MORE_NO_EVENT_REPEAT_CASE_GUARDS_EXCEEDED",
            "ONE_OR_MORE_NO_EVENT_SCIENTIFIC_UNIT_GUARDS_EXCEEDED",
        ),
        (
            {
                ("unit-001", "repeat-001"): 10,
                ("unit-001", "repeat-002"): 10,
                ("unit-002", "repeat-001"): -5,
                ("unit-002", "repeat-002"): -5,
            },
            "ONE_OR_MORE_NO_EVENT_SCIENTIFIC_UNIT_GUARDS_EXCEEDED",
            "WEIGHTED_NO_EVENT_GUARD_EXCEEDED",
        ),
    ],
)
def test_no_event_guard_forbids_repeat_or_unit_compensation(
    monkeypatch: pytest.MonkeyPatch,
    excess_by_coordinate: dict[tuple[str, str], int],
    expected_reason: str,
    unexpected_reason: str,
) -> None:
    evidence, source_commit = _baseline_selection_fixture()
    original_projection = baseline_module._native_projection

    def changed_projection(**kwargs: Any) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
        record, traffic, environment = original_projection(**kwargs)
        execution_id = kwargs["execution"]["execution_id"]
        if execution_id.startswith("strongest_baseline:") and execution_id.endswith(
            "no-event"
        ):
            case_id = kwargs["execution"]["calibration_case_id"]
            parts = case_id.split("-")
            coordinate = ("-".join(parts[:2]), "-".join(parts[2:4]))
            excess = excess_by_coordinate.get(coordinate, 0)
            fraction = record["primary_metric_per_planned_vehicle"]
            value = Fraction(fraction["numerator"], fraction["denominator"]) + excess
            record = dict(record)
            record["primary_metric_per_planned_vehicle"] = {
                "denominator": value.denominator,
                "numerator": value.numerator,
            }
        return record, traffic, environment

    monkeypatch.setattr(baseline_module, "_native_projection", changed_projection)
    candidate = json.loads(
        baseline_module.generate_baseline_selection_candidate_v05(
            evidence=evidence,
            generator_source_commit=source_commit,
        )
    )
    strongest = next(
        record
        for record in candidate["method_score_records"]
        if record["method_id"] == "strongest_baseline"
    )
    assert strongest["primary_selection_eligible"] is False
    assert expected_reason in strongest["ineligibility_reason_codes"]
    assert unexpected_reason not in strongest["ineligibility_reason_codes"]


def test_no_event_guard_applies_distinct_weighted_margin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    evidence, source_commit = _baseline_selection_fixture()
    roster = json.loads(evidence.calibration_roster_raw)
    for field in (
        "maximum_no_event_excess_per_repeat_case_ms_per_planned_vehicle",
        "maximum_no_event_excess_per_scientific_unit_mean_ms_per_planned_vehicle",
    ):
        roster["eligibility_policy"][field] = {"denominator": 1, "numerator": 10}
    evidence = replace(evidence, calibration_roster_raw=_canonical(roster))
    original_projection = baseline_module._native_projection

    def changed_projection(**kwargs: Any) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
        record, traffic, environment = original_projection(**kwargs)
        execution_id = kwargs["execution"]["execution_id"]
        if execution_id.startswith("strongest_baseline:") and execution_id.endswith(
            "no-event"
        ):
            fraction = record["primary_metric_per_planned_vehicle"]
            value = Fraction(fraction["numerator"], fraction["denominator"]) + 1
            record = dict(record)
            record["primary_metric_per_planned_vehicle"] = {
                "denominator": value.denominator,
                "numerator": value.numerator,
            }
        return record, traffic, environment

    monkeypatch.setattr(baseline_module, "_native_projection", changed_projection)
    candidate = json.loads(
        baseline_module.generate_baseline_selection_candidate_v05(
            evidence=evidence,
            generator_source_commit=source_commit,
        )
    )
    strongest = next(
        record
        for record in candidate["method_score_records"]
        if record["method_id"] == "strongest_baseline"
    )
    assert strongest["ineligibility_reason_codes"] == [
        "WEIGHTED_NO_EVENT_GUARD_EXCEEDED"
    ]
    assert strongest["weighted_no_event_guard_pass"] is False


def test_nonuniform_unit_weights_and_repeat_means_use_exact_rationals(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    evidence, source_commit = _baseline_selection_fixture()
    event_score_by_coordinate = {
        ("unit-001", "repeat-001"): Fraction(701, 2),
        ("unit-001", "repeat-002"): Fraction(1000, 3),
        ("unit-002", "repeat-001"): Fraction(901, 2),
        ("unit-002", "repeat-002"): Fraction(1400, 3),
    }
    original_projection = baseline_module._native_projection

    def changed_projection(**kwargs: Any) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
        record, traffic, environment = original_projection(**kwargs)
        execution_id = kwargs["execution"]["execution_id"]
        if execution_id.startswith("strongest_baseline:") and not execution_id.endswith(
            "no-event"
        ):
            parts = kwargs["execution"]["calibration_case_id"].split("-")
            value = event_score_by_coordinate[
                ("-".join(parts[:2]), "-".join(parts[2:4]))
            ]
            record = dict(record)
            record["primary_metric_per_planned_vehicle"] = {
                "denominator": value.denominator,
                "numerator": value.numerator,
            }
        return record, traffic, environment

    monkeypatch.setattr(baseline_module, "_native_projection", changed_projection)
    candidate = json.loads(
        baseline_module.generate_baseline_selection_candidate_v05(
            evidence=evidence,
            generator_source_commit=source_commit,
        )
    )
    strongest = next(
        record
        for record in candidate["method_score_records"]
        if record["method_id"] == "strongest_baseline"
    )
    assert strongest["weighted_event_mean_ms_per_planned_vehicle"] == {
        "denominator": 36,
        "numerator": 15109,
    }
    assert strongest["weighted_paired_degradation_ms_per_planned_vehicle"] == {
        "denominator": 36,
        "numerator": -11891,
    }
    assert candidate["diagnostic_primary_comparator_method_id_or_null"] == (
        "strongest_baseline"
    )
    assert candidate["scientifically_supported_primary_comparator_method_id_or_null"] is None


def test_paired_event_contract_accepts_empty_control_ledger_but_legacy_contract_rejects() -> None:
    native = _fixture(run_id="paired_no_event_control")
    event_ledger = json.loads(native.event_ledger_raw)
    event_ledger["records"] = []
    empty_event = _reauthorize_bound_artifact(
        native,
        field="event_ledger_raw",
        raw=_canonical(event_ledger),
    )
    with pytest.raises(module.SumoNativeResultAdapterError, match="non-empty list"):
        module.derive_native_result_receipt(
            evidence=empty_event,
            expected_run_authority_sha256=module._sha256(empty_event.run_authority_raw),
            contract_raw=CONTRACT_RAW,
        )

    paired = _reauthorize_scientific_input(empty_event, b"paired-scientific-input")
    paired_contract_raw = (ROOT / module.PAIRED_EVENT_CONTRACT).read_bytes()
    receipt = json.loads(
        module.derive_native_result_receipt(
            evidence=paired,
            expected_run_authority_sha256=module._sha256(paired.run_authority_raw),
            contract_raw=paired_contract_raw,
        )
    )
    assert receipt["event_count"] == 0
    assert (
        receipt["adapter_contract_raw_sha256"]
        == module.EXPECTED_PAIRED_EVENT_CONTRACT_SHA256
    )


def test_baseline_selection_threshold_ineligibility_is_retained_without_partial_ranking() -> None:
    evidence, source_commit = _baseline_selection_fixture()
    roster = json.loads(evidence.calibration_roster_raw)
    roster["eligibility_policy"]["minimum_completion_rate_per_case"] = {
        "denominator": 4,
        "numerator": 3,
    }
    raw = baseline_module.generate_baseline_selection_candidate_v05(
        evidence=replace(evidence, calibration_roster_raw=_canonical(roster)),
        generator_source_commit=source_commit,
    )
    candidate = json.loads(raw)
    assert candidate["diagnostic_primary_comparator_method_id_or_null"] is None
    assert candidate["exact_primary_co_winner_method_ids"] == []
    assert candidate["administrative_tie_break_representative_method_id_or_null"] is None
    assert all(
        record["ineligibility_reason_codes"]
        == [
            "ONE_OR_MORE_PAIRED_CELLS_INELIGIBLE",
            "NO_EVENT_GUARD_REFERENCE_HAS_INELIGIBLE_CELL",
            "ONE_OR_MORE_NO_EVENT_REPEAT_CASE_GUARDS_EXCEEDED",
            "ONE_OR_MORE_NO_EVENT_SCIENTIFIC_UNIT_GUARDS_EXCEEDED",
            "WEIGHTED_NO_EVENT_GUARD_EXCEEDED",
        ]
        for record in candidate["method_score_records"]
    )
    assert all(
        record["selection_eligible_under_frozen_policy"] is False
        for record in candidate["native_execution_records"]
    )


def test_absolute_weighted_no_event_ceiling_is_applied_separately() -> None:
    evidence, source_commit = _baseline_selection_fixture()
    roster = json.loads(evidence.calibration_roster_raw)
    roster["eligibility_policy"][
        "maximum_weighted_no_event_mean_ms_per_planned_vehicle"
    ] = {"denominator": 1, "numerator": 749}
    candidate = json.loads(
        baseline_module.generate_baseline_selection_candidate_v05(
            evidence=replace(evidence, calibration_roster_raw=_canonical(roster)),
            generator_source_commit=source_commit,
        )
    )
    assert candidate["exact_primary_co_winner_method_ids"] == []
    assert all(
        record["ineligibility_reason_codes"]
        == ["WEIGHTED_NO_EVENT_PERFORMANCE_EXCEEDS_FROZEN_CEILING"]
        for record in candidate["method_score_records"]
    )


def test_baseline_selection_retains_safety_outcome_and_uses_feasible_method() -> None:
    evidence, source_commit = _baseline_selection_fixture()
    native = dict(evidence.native_evidence_by_execution_id)
    execution_id = next(
        item
        for item in sorted(native)
        if item.startswith("alternate_baseline:") and not item.endswith("no-event")
    )
    braking_raw = native[execution_id].statistic_xml_raw.replace(
        b'emergencyBraking="0"', b'emergencyBraking="1"'
    )
    native[execution_id] = _rebind(
        native[execution_id],
        field="statistic_xml_raw",
        raw=braking_raw,
    )
    raw = baseline_module.generate_baseline_selection_candidate_v05(
        evidence=replace(evidence, native_evidence_by_execution_id=native),
        generator_source_commit=source_commit,
    )
    candidate = json.loads(raw)
    assert candidate["diagnostic_primary_comparator_method_id_or_null"] == "strongest_baseline"
    assert candidate["exact_primary_co_winner_method_ids"] == ["strongest_baseline"]
    alternate = next(
        item
        for item in candidate["method_score_records"]
        if item["method_id"] == "alternate_baseline"
    )
    assert alternate["ineligibility_reason_codes"] == [
        "ONE_OR_MORE_PAIRED_CELLS_INELIGIBLE"
    ]
    unsafe = next(
        item
        for item in candidate["native_execution_records"]
        if item["execution_id"] == execution_id
    )
    assert unsafe["native_selection_eligible"] is False
    assert unsafe["selection_eligible_under_frozen_policy"] is False


def test_baseline_selection_rejects_scientific_input_method_relabel_and_contract_drift() -> None:
    evidence, source_commit = _baseline_selection_fixture()
    manifests = dict(evidence.scientific_input_manifest_raw_by_execution_id)
    execution_id = sorted(manifests)[0]
    manifest = json.loads(manifests[execution_id])
    manifest["method_id"] = "strongest_baseline"
    manifests[execution_id] = _canonical(manifest)
    with pytest.raises(
        baseline_module.BaselineSelectionRawReplayV05Error,
        match="raw hash differs from the frozen roster",
    ):
        baseline_module.generate_baseline_selection_candidate_v05(
            evidence=replace(
                evidence,
                scientific_input_manifest_raw_by_execution_id=manifests,
            ),
            generator_source_commit=source_commit,
        )

    contract_raw = baseline_module.DEFAULT_CONTRACT.read_bytes()
    with pytest.raises(
        baseline_module.BaselineSelectionRawReplayV05Error,
        match="contract bytes differ",
    ):
        baseline_module.generate_baseline_selection_candidate_v05(
            evidence=evidence,
            generator_source_commit=source_commit,
            contract_raw=contract_raw[:-2] + b" \n",
        )


def test_baseline_selection_contract_is_pinned_and_fail_closed() -> None:
    raw = baseline_module.DEFAULT_CONTRACT.read_bytes()
    contract = json.loads(raw)
    assert module._sha256(raw) == baseline_module.EXPECTED_CONTRACT_RAW_SHA256
    assert all(value is False for value in contract["admission_policy"].values())
    assert contract["chronology_policy"]["trusted_external_chronology_established"] is False
    assert (
        contract["machine_binding_policy"]["formal_cross_machine_equivalence_established"]
        is False
    )
    assert contract["native_adapter_policy"]["city_scale_streaming_v0_3_implemented"] is False
    assert contract["native_adapter_policy"]["source_raw_sha256"] == module._sha256(
        (ROOT / "src/cascade_pinn/sumo/native_result_adapter.py").read_bytes()
    )
    assert (
        contract["actuation_and_input_consumption_policy"][
            "extreme_event_actuation_and_readback_closure_established"
        ]
        is False
    )
    assert (
        contract["actuation_and_input_consumption_policy"][
            "traffic_signal_control_action_closure_established"
        ]
        is False
    )
    assert contract["selection_uncertainty_policy"]["selection_stability_established"] is False
    assert (
        contract["selection_claim_policy"]["strongest_resilience_baseline_claim_allowed"]
        is False
    )

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from xml.etree import ElementTree

import pytest

from cascade_pinn.sumo.adapter_plan import (
    ACTIVE_PASSENGER_SELECTOR_ID,
    ADAPTER_NAME,
    ADAPTER_VERSION,
    EXECUTION_TRACE_SCHEMA_VERSION,
    GRANDFATHER_SELECTOR_ID,
    OBSERVATION_TIMES_MS,
    PLAN_TEMPLATE_SCHEMA_VERSION,
    AdapterPlanTemplate,
    BoundaryTemplate,
    OperationRole,
    TargetKind,
    build_adapter_plan_template,
    load_and_validate_adapter_plan_template,
    validate_adapter_plan_template,
)
from cascade_pinn.sumo.event_schedule import (
    CAMPAIGN_END_MS,
    EVENT_LANES,
    EVENT_ONSET_MS,
    IMPAIRMENT_END_MS,
    BaselineLaneState,
    BaselineSnapshot,
    PairMember,
    Severity,
)
from cascade_pinn.sumo.mapping_bundle import (
    EventLaneBaselineRecord,
    MappingBaselineBundle,
    build_mapping_baseline_bundle,
)
from cascade_pinn.sumo.runtime_options import (
    FROZEN_RUNTIME_OPTIONS,
    RuntimeOptionEvidence,
    RuntimeOptionFlushReceipt,
    RuntimeOptionReadback,
    ValidatedRuntimeOptionEvidence,
    option_lock_sha256,
)


_MOVEMENTS = (
    ("U1_ST", "U1", "u_w", 1, "u_c", 1, 0, ":U1_2_0"),
    ("U1_DIV", "U1", "u_w", 0, "x1_down", 0, 1, ":U1_1_0"),
    ("U1_MERGE", "U1", "x1_up", 0, "u_c", 0, 2, ":U1_0_0"),
    ("L1_ST", "L1", "l_w", 0, "l_c", 0, 0, ":L1_1_0"),
    ("L1_DIV", "L1", "l_w", 1, "x1_up", 0, 1, ":L1_2_0"),
    ("L1_MERGE", "L1", "x1_down", 0, "l_c", 1, 2, ":L1_0_0"),
    ("U2_ST", "U2", "u_c", 1, "u_e", 0, 0, ":U2_2_0"),
    ("U2_DIV", "U2", "u_c", 0, "x2_down", 0, 1, ":U2_1_0"),
    ("U2_MERGE", "U2", "x2_up", 0, "u_e", 0, 2, ":U2_0_0"),
    ("L2_ST", "L2", "l_c", 0, "l_e", 0, 0, ":L2_1_0"),
    ("L2_DIV", "L2", "l_c", 1, "x2_up", 0, 1, ":L2_2_0"),
    ("L2_MERGE", "L2", "x2_down", 0, "l_e", 0, 2, ":L2_0_0"),
)
_EDGE_LANES = {
    "u_w": 2,
    "u_c": 2,
    "u_e": 1,
    "l_w": 2,
    "l_c": 2,
    "l_e": 1,
    "x1_down": 1,
    "x1_up": 1,
    "x2_down": 1,
    "x2_up": 1,
}
_TLS_IDS = ("U1", "L1", "U2", "L2")
_NODE_IDS = ("U0", "U1", "U2", "U3", "L0", "L1", "L2", "L3")
_PHASES = (
    ("28", "GGr", "CORRIDOR_GREEN"),
    ("3", "yyr", "CORRIDOR_YELLOW"),
    ("2", "rrr", "ALL_RED_1"),
    ("22", "rrG", "CONNECTOR_GREEN"),
    ("3", "rry", "CONNECTOR_YELLOW"),
    ("2", "rrr", "ALL_RED_2"),
)


def _synthetic_compiled_network() -> bytes:
    root = ElementTree.Element("net")
    for edge_id, lane_count in _EDGE_LANES.items():
        edge = ElementTree.SubElement(root, "edge", {"id": edge_id})
        for lane_index in range(lane_count):
            ElementTree.SubElement(
                edge,
                "lane",
                {"id": f"{edge_id}_{lane_index}"},
            )
    for node_id in _NODE_IDS:
        attributes = {"id": node_id}
        if node_id in _TLS_IDS:
            attributes["intLanes"] = " ".join(
                f":{node_id}_{index}_0" for index in range(3)
            )
        junction = ElementTree.SubElement(root, "junction", attributes)
        if node_id in _TLS_IDS:
            for index in range(3):
                ElementTree.SubElement(
                    junction,
                    "request",
                    {"index": str(index), "response": "000", "foes": "000"},
                )
    for (
        _movement_id,
        tls_id,
        source,
        source_lane,
        target,
        target_lane,
        link_index,
        via_lane,
    ) in _MOVEMENTS:
        ElementTree.SubElement(
            root,
            "connection",
            {
                "from": source,
                "fromLane": str(source_lane),
                "linkIndex": str(link_index),
                "tl": tls_id,
                "to": target,
                "toLane": str(target_lane),
                "via": via_lane,
            },
        )
    offsets = {"U1": "0", "L1": "15", "U2": "30", "L2": "45"}
    for tls_id in _TLS_IDS:
        for program_id in ("OFFSET_0", "OFFSET_STAGGERED"):
            logic = ElementTree.SubElement(
                root,
                "tlLogic",
                {
                    "id": tls_id,
                    "offset": (
                        "0"
                        if program_id == "OFFSET_0"
                        else offsets[tls_id]
                    ),
                    "programID": program_id,
                    "type": "static",
                },
            )
            for duration, state, name in _PHASES:
                ElementTree.SubElement(
                    logic,
                    "phase",
                    {"duration": duration, "name": name, "state": state},
                )
    return ElementTree.tostring(root, encoding="utf-8")


def build_test_mapping_bundle() -> MappingBaselineBundle:
    return build_mapping_baseline_bundle(
        compiled_network_xml=_synthetic_compiled_network(),
        netconvert_version="1.25.0",
        event_lane_baseline_records=(
            EventLaneBaselineRecord(
                "u_c_1",
                ("passenger",),
                (),
                13.89,
            ),
            EventLaneBaselineRecord(
                "u_c_0",
                (),
                ("truck",),
                12.5,
            ),
        ),
    )


CONTRACT_SHA256 = "1" * 64
PRELAUNCH_HEAD_SHA256 = "2" * 64
PRELAUNCH_RECORD_COUNT = 31

EXPECTED_PLAN_KEYS = {
    "adapter_name",
    "adapter_version",
    "arm_id",
    "baseline_state_sha256",
    "contract_sha256",
    "execution_trace_schema",
    "expected_lane_states_sha256",
    "fixed_event_lane_ids",
    "fixed_impaired_lane_ids",
    "mapping_bundle_sha256",
    "ordered_static_operation_rows",
    "plan_template_schema",
    "prelaunch_traci_trace_head_sha256",
    "prelaunch_traci_trace_record_count",
    "runtime_option_lock_sha256",
    "runtime_option_readback_sha256",
    "runtime_selector_declarations",
    "severity_id",
}
REQUIRED_ROW_KEYS = {
    "argument_source",
    "arm_scope",
    "boundary_time_seconds",
    "expected_readback_source",
    "operation_index",
    "operation_kind",
    "template_operation_id",
    "traci_method",
}


def _baseline(bundle=None) -> BaselineSnapshot:
    authority = build_test_mapping_bundle() if bundle is None else bundle
    return BaselineSnapshot(
        tuple(
            BaselineLaneState(
                row.lane_id,
                row.allowed_classes,
                row.disallowed_classes,
                row.max_speed_mps,
            )
            for row in authority.event_lane_baseline_records
        )
    )


def _runtime_options() -> ValidatedRuntimeOptionEvidence:
    evidence = RuntimeOptionEvidence(
        tuple(
            RuntimeOptionReadback(spec, spec.raw_argument)
            for spec in FROZEN_RUNTIME_OPTIONS
        )
    )
    receipt = RuntimeOptionFlushReceipt(
        "runtime_option_readback.json",
        len(evidence.records),
        option_lock_sha256(),
        evidence.readback_sha256,
        1,
        True,
        True,
    )
    return ValidatedRuntimeOptionEvidence(evidence, receipt)


def _build(
    member: PairMember = PairMember.EVENT,
    severity: Severity = Severity.PARTIAL_ONE_OF_TWO_LANES,
    *,
    contract_sha256: str = CONTRACT_SHA256,
    prelaunch_count: int = PRELAUNCH_RECORD_COUNT,
    prelaunch_head: str = PRELAUNCH_HEAD_SHA256,
) -> AdapterPlanTemplate:
    bundle = build_test_mapping_bundle()
    return build_adapter_plan_template(
        _baseline(bundle),
        mapping_bundle=bundle,
        runtime_option_evidence=_runtime_options(),
        contract_sha256=contract_sha256,
        prelaunch_traci_trace_record_count=prelaunch_count,
        prelaunch_traci_trace_head_sha256=prelaunch_head,
        pair_member=member,
        severity=severity,
    )


def _boundary(plan: AdapterPlanTemplate, time_ms: int) -> BoundaryTemplate:
    return next(
        item for item in plan.boundary_templates if item.time_ms == time_ms
    )


def _nested_keys(value: object) -> set[str]:
    if isinstance(value, dict):
        result = set(value)
        for child in value.values():
            result.update(_nested_keys(child))
        return result
    if isinstance(value, list):
        result = set()
        for child in value:
            result.update(_nested_keys(child))
        return result
    return set()


def _canonical(payload: object) -> bytes:
    return (
        json.dumps(
            payload,
            allow_nan=False,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("ascii")


def _load(plan: AdapterPlanTemplate, artifact: bytes):
    return load_and_validate_adapter_plan_template(
        artifact,
        plan.baseline,
        mapping_bundle=plan.mapping_bundle,
        runtime_option_evidence=plan.runtime_option_evidence,
        contract_sha256=plan.contract_sha256,
        prelaunch_traci_trace_record_count=(
            plan.prelaunch_traci_trace_record_count
        ),
        prelaunch_traci_trace_head_sha256=(
            plan.prelaunch_traci_trace_head_sha256
        ),
        pair_member=plan.pair_member,
        severity=plan.severity,
    )


def test_exact_top_level_schema_and_self_hash_exclusion() -> None:
    plan = _build()
    payload = plan.payload()
    artifact = plan.artifact_payload()

    assert set(payload) == EXPECTED_PLAN_KEYS
    assert set(artifact) == {
        *EXPECTED_PLAN_KEYS,
        "adapter_plan_template_sha256",
    }
    assert payload["plan_template_schema"] == PLAN_TEMPLATE_SCHEMA_VERSION
    assert PLAN_TEMPLATE_SCHEMA_VERSION == "2.0.0"
    assert payload["execution_trace_schema"] == EXECUTION_TRACE_SCHEMA_VERSION
    assert EXECUTION_TRACE_SCHEMA_VERSION == "1.0.0"
    assert payload["adapter_name"] == ADAPTER_NAME
    assert payload["adapter_version"] == ADAPTER_VERSION
    assert plan.adapter_plan_template_sha256 == hashlib.sha256(
        _canonical(payload)
    ).hexdigest()
    assert "adapter_plan_template_sha256" not in payload


def test_artifact_is_canonical_utf8_lf_and_strictly_reloadable() -> None:
    plan = _build()
    encoded = plan.canonical_json_bytes()

    assert encoded == _canonical(json.loads(encoded))
    assert encoded.endswith(b"\n")
    assert b"\r" not in encoded
    assert not encoded.startswith(b"\xef\xbb\xbf")
    assert _load(plan, encoded).canonical_json_bytes() == encoded
    assert validate_adapter_plan_template(plan).canonical_json_bytes() == encoded


def test_verified_bundle_options_and_prelaunch_trace_are_bound() -> None:
    plan = _build()
    payload = plan.payload()

    assert payload["mapping_bundle_sha256"] == (
        plan.mapping_bundle.mapping_bundle_sha256
    )
    assert payload["baseline_state_sha256"] == (
        plan.mapping_bundle.baseline_state_sha256
    )
    assert plan.mapping_sha256 == plan.mapping_bundle_sha256
    assert payload["runtime_option_lock_sha256"] == (
        plan.runtime_option_evidence.option_lock_sha256
    )
    assert payload["runtime_option_readback_sha256"] == (
        plan.runtime_option_evidence.readback_sha256
    )
    assert payload["prelaunch_traci_trace_record_count"] == 31
    assert payload["prelaunch_traci_trace_head_sha256"] == (
        PRELAUNCH_HEAD_SHA256
    )
    assert plan.baseline_state_sha256 != plan.baseline.state_sha256


def test_every_boundary_has_gettime_first_and_exact_row_fields() -> None:
    plan = _build()
    rows = plan.payload()["ordered_static_operation_rows"]

    for time_ms in OBSERVATION_TIMES_MS:
        boundary_rows = [
            row
            for row in rows
            if row["boundary_time_seconds"] == time_ms // 1000
        ]
        first = boundary_rows[0]
        assert first["operation_index"] == 0
        assert first["traci_method"] == "traci.simulation.getTime"
        assert first["template_operation_id"] == (
            plan.time_readback_template_operation_id(time_ms)
        )
        assert [row["operation_index"] for row in boundary_rows] == list(
            range(len(boundary_rows))
        )
        assert len(
            [
                row
                for row in boundary_rows
                if row["traci_method"].startswith("traci.lane.get")
            ]
        ) == 6
        for row in boundary_rows:
            optional = {"lane_id"} if "lane_id" in row else set()
            if "selector_id" in row:
                optional = {"selector_id"}
            assert set(row) == REQUIRED_ROW_KEYS | optional

    ids = [row["template_operation_id"] for row in rows]
    assert len(ids) == len(set(ids))


def test_event_onset_uses_one_joint_snapshot_and_concrete_lane_rows() -> None:
    plan = _build(
        severity=Severity.FULL_TWO_OF_TWO_LANES,
    )
    onset = _boundary(plan, EVENT_ONSET_MS)

    assert onset.operations[0].operation_role is (
        OperationRole.GRANDFATHER_CAPTURE
    )
    assert sum(
        item.target_kind is TargetKind.SELECTOR_CAPTURE
        for item in onset.operations
    ) == 1
    assert not any(
        item.operation_role is OperationRole.ACTIVE_PASSENGER_CAPTURE
        for item in onset.operations
    )
    assert tuple(
        (item.method, item.lane_id)
        for item in onset.operations
        if item.operation_role is OperationRole.LANE_MUTATION
    ) == (
        ("traci.lane.setDisallowed", "u_c_0"),
        ("traci.lane.setDisallowed", "u_c_1"),
    )
    assert tuple(item.operation_role for item in onset.operations[-3:]) == (
        OperationRole.ROUTE_BEFORE,
        OperationRole.UPDATE_BEST_LANES,
        OperationRole.ROUTE_AFTER,
    )
    assert plan.vehicle_selector_rules[0].selector_id == (
        GRANDFATHER_SELECTOR_ID
    )
    assert plan.vehicle_selector_rules[1].selector_id == (
        ACTIVE_PASSENGER_SELECTOR_ID
    )
    grandfather, active = plan.payload()["runtime_selector_declarations"]
    assert grandfather["mapping_bundle_sha256"] == (
        plan.mapping_bundle_sha256
    )
    assert "mapping_sha256" not in grandfather
    assert active["boundary_times_seconds"] == [1500, 2400]
    assert active["runtime_instance_ids"] == [
        "FOREACH_ACTIVE_PASSENGER_SORTED_AT_1500",
        "FOREACH_ACTIVE_PASSENGER_SORTED_AT_2400",
    ]
    onset_rows = [
        row
        for row in plan.ordered_static_operation_rows
        if row["boundary_time_seconds"] == 1500
        and row["operation_kind"].startswith("FOREACH_VEHICLE")
    ]
    assert {row["selector_id"] for row in onset_rows} == {
        "FOREACH_ACTIVE_PASSENGER_SORTED_AT_1500"
    }


def test_2400_refreshes_selector_and_e100_is_speed_only() -> None:
    plan = _build(
        severity=Severity.FULL_TWO_OF_TWO_LANES,
    )
    recovery = _boundary(plan, IMPAIRMENT_END_MS)
    e100 = _boundary(plan, 3_000_000)

    assert sum(
        item.operation_role is OperationRole.ACTIVE_PASSENGER_CAPTURE
        for item in recovery.operations
    ) == 1
    selector_rows = [
        row
        for row in plan.ordered_static_operation_rows
        if row["boundary_time_seconds"] == 2400
        and "selector_id" in row
    ]
    assert {row["selector_id"] for row in selector_rows} == {
        "FOREACH_ACTIVE_PASSENGER_SORTED_AT_2400"
    }
    mutations = [
        item
        for item in recovery.operations
        if item.operation_role is OperationRole.LANE_MUTATION
    ]
    assert tuple(item.method for item in mutations) == (
        "traci.lane.setMaxSpeed",
        "traci.lane.setMaxSpeed",
        "traci.lane.setAllowed",
        "traci.lane.setAllowed",
    )
    e100_mutations = [
        item
        for item in e100.operations
        if item.operation_role is OperationRole.LANE_MUTATION
    ]
    assert {item.method for item in e100_mutations} == {
        "traci.lane.setMaxSpeed"
    }
    assert not any(
        item.operation_role is OperationRole.UPDATE_BEST_LANES
        for item in e100.operations
    )


@pytest.mark.parametrize("severity", tuple(Severity))
def test_no_event_is_six_boundary_getter_only(
    severity: Severity,
) -> None:
    plan = _build(PairMember.NO_EVENT, severity)
    payload = plan.payload()

    assert payload["arm_id"] == "NO_EVENT"
    assert payload["runtime_selector_declarations"] == []
    assert plan.vehicle_selector_rules == ()
    for time_ms in OBSERVATION_TIMES_MS:
        rows = [
            row
            for row in payload["ordered_static_operation_rows"]
            if row["boundary_time_seconds"] == time_ms // 1000
        ]
        methods = [row["traci_method"] for row in rows]
        assert methods[0] == "traci.simulation.getTime"
        assert not any(".set" in method for method in methods)
        assert "traci.vehicle.updateBestLanes" not in methods
        assert not any("selector" in method for method in methods)
        expected_count = 8 if time_ms == CAMPAIGN_END_MS else 7
        assert len(methods) == expected_count


def test_static_payload_contains_no_dynamic_vehicle_or_observation_fields() -> None:
    payload = _build().payload()
    keys = _nested_keys(payload)

    assert keys.isdisjoint(
        {
            "call_status",
            "concrete_selector_members",
            "concrete_vehicle_ids",
            "observed_value",
            "runtime_exception",
            "selected_vehicle_ids",
            "selector_membership",
            "vehicle_id",
        }
    )
    assert "traci.vehicle.getVehicleClass" not in json.dumps(payload)
    assert "traci.vehicletype.getVehicleClass" in json.dumps(payload)


def test_baseline_bundle_mismatch_and_non_authority_inputs_are_rejected() -> None:
    bundle = build_test_mapping_bundle()
    wrong = BaselineSnapshot(
        tuple(
            BaselineLaneState(
                lane.lane_id,
                lane.allowed_classes,
                lane.disallowed_classes,
                lane.max_speed_mps + 1.0,
            )
            for lane in _baseline(bundle).lanes
        )
    )
    arguments = {
        "mapping_bundle": bundle,
        "runtime_option_evidence": _runtime_options(),
        "contract_sha256": CONTRACT_SHA256,
        "prelaunch_traci_trace_record_count": 31,
        "prelaunch_traci_trace_head_sha256": PRELAUNCH_HEAD_SHA256,
        "pair_member": PairMember.EVENT,
        "severity": Severity.PARTIAL_ONE_OF_TWO_LANES,
    }
    with pytest.raises(ValueError, match="exactly match"):
        build_adapter_plan_template(wrong, **arguments)
    with pytest.raises(TypeError, match="exact MappingBaselineBundle"):
        build_adapter_plan_template(
            _baseline(bundle),
            **{**arguments, "mapping_bundle": object()},
        )
    with pytest.raises(TypeError, match="ValidatedRuntimeOptionEvidence"):
        build_adapter_plan_template(
            _baseline(bundle),
            **{**arguments, "runtime_option_evidence": object()},
        )
    with pytest.raises(TypeError, match="unexpected keyword"):
        build_adapter_plan_template(
            _baseline(bundle),
            **arguments,
            mapping_sha256="3" * 64,
        )


@pytest.mark.parametrize(
    ("field", "value", "message"),
    (
        ("prelaunch_traci_trace_record_count", 0, "strictly positive"),
        ("prelaunch_traci_trace_record_count", True, "integer"),
        ("prelaunch_traci_trace_head_sha256", "ABC", "SHA-256"),
        ("pair_member", "EVENT", "exact PairMember"),
        ("severity", "FULL_TWO_OF_TWO_LANES", "exact Severity"),
    ),
)
def test_strict_authority_types(
    field: str,
    value: object,
    message: str,
) -> None:
    plan = _build()
    arguments = {
        "mapping_bundle": plan.mapping_bundle,
        "runtime_option_evidence": plan.runtime_option_evidence,
        "contract_sha256": plan.contract_sha256,
        "prelaunch_traci_trace_record_count": (
            plan.prelaunch_traci_trace_record_count
        ),
        "prelaunch_traci_trace_head_sha256": (
            plan.prelaunch_traci_trace_head_sha256
        ),
        "pair_member": plan.pair_member,
        "severity": plan.severity,
    }
    arguments[field] = value
    with pytest.raises((TypeError, ValueError), match=message):
        build_adapter_plan_template(plan.baseline, **arguments)


def test_hash_binds_contract_trace_arm_severity_and_exact_rows() -> None:
    base = _build()
    hashes = {
        base.adapter_plan_template_sha256,
        _build(contract_sha256="4" * 64).adapter_plan_template_sha256,
        _build(prelaunch_count=32).adapter_plan_template_sha256,
        _build(prelaunch_head="5" * 64).adapter_plan_template_sha256,
        _build(PairMember.NO_EVENT).adapter_plan_template_sha256,
        _build(
            severity=Severity.FULL_TWO_OF_TWO_LANES
        ).adapter_plan_template_sha256,
    }

    assert len(hashes) == 6


def test_constructor_and_loader_reject_nested_and_artifact_tampering() -> None:
    plan = _build()
    onset = plan.boundary_templates[0]
    changed = replace(
        onset.operations[1],
        method="traci.lane.setAllowed",
    )
    forged_boundary = BoundaryTemplate(
        onset.time_ms,
        onset.boundary_role,
        (onset.operations[0], changed, *onset.operations[2:]),
    )
    with pytest.raises(ValueError, match="templates drifted"):
        replace(
            plan,
            boundary_templates=(forged_boundary, *plan.boundary_templates[1:]),
        )

    payload = json.loads(plan.canonical_json_bytes())
    payload["contract_sha256"] = "9" * 64
    payload["adapter_plan_template_sha256"] = hashlib.sha256(
        _canonical(
            {
                key: value
                for key, value in payload.items()
                if key != "adapter_plan_template_sha256"
            }
        )
    ).hexdigest()
    with pytest.raises(ValueError, match="mismatched"):
        _load(plan, _canonical(payload))

    extra = json.loads(plan.canonical_json_bytes())
    extra["extra"] = 1
    with pytest.raises(ValueError, match="top-level"):
        _load(plan, _canonical(extra))
    with pytest.raises(ValueError, match="UTF-8/LF"):
        _load(plan, b"\xef\xbb\xbf" + plan.canonical_json_bytes())
    with pytest.raises(ValueError, match="noncanonical"):
        _load(plan, plan.canonical_json_bytes().replace(b":", b": ", 1))


def test_terminal_static_row_and_compatibility_operation_ids() -> None:
    plan = _build()
    terminal = _boundary(plan, CAMPAIGN_END_MS)
    ledger = terminal.operations[-1]

    assert ledger.operation_role is OperationRole.TERMINAL_LEDGER_SNAPSHOT
    assert ledger.target_kind is TargetKind.READ_ONLY_LEDGER_SNAPSHOT
    assert ledger.method == "adapter.ledger.getTerminalPartitionSnapshot"
    row_ids = {
        row["template_operation_id"]
        for row in plan.ordered_static_operation_rows
    }
    assert plan.static_template_operation_id(ledger) in row_ids
    with pytest.raises(ValueError, match="frozen boundary"):
        plan.time_readback_template_operation_id(1)

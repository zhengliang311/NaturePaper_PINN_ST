from __future__ import annotations

import hashlib
import inspect
import json
from dataclasses import fields
from pathlib import Path
from xml.etree import ElementTree

import pytest

from cascade_pinn.sumo.adapter_plan import (
    ACTIVE_PASSENGER_SELECTOR_ID,
    ADAPTER_NAME,
    ADAPTER_VERSION,
    GRANDFATHER_SELECTOR_ID,
    OBSERVATION_TIMES_MS,
    PLAN_TEMPLATE_SCHEMA_VERSION,
    BoundaryRole,
    OperationRole,
    TargetKind,
    build_adapter_plan_template,
)
from cascade_pinn.sumo.event_schedule import (
    ADAPTER_ID,
    CAMPAIGN_END_MS,
    EVENT_LANES,
    EVENT_ONSET_MS,
    IMPAIRMENT_END_MS,
    RECOVERY_E50_MS,
    RECOVERY_E75_MS,
    RECOVERY_END_MS,
    REFERENCE_SUMO_SEMANTICS,
    TRANSITION_BOUNDARIES_MS,
    BaselineLaneState,
    BaselineSnapshot,
    EventStage,

    PairMember,
    Severity,
    affected_lanes,

    expected_lane_states,
    state_stage_at,
)
from cascade_pinn.sumo.grandfather import (
    VEHICLE_CLASS_SOURCE,
    ViaTargetBinding,
    ViaTargetMapping,
)
from cascade_pinn.sumo.ledger import VehicleLedger, VehicleStepRecord
from cascade_pinn.sumo.mapping_bundle import (
    EventLaneBaselineRecord,
    MappingBaselineBundle,
    build_mapping_baseline_bundle,
)
from cascade_pinn.sumo.model import SimulationClock
from cascade_pinn.sumo.runtime_options import (
    FROZEN_OPTION_LOCK_SHA256,
    FROZEN_RUNTIME_OPTIONS,
    OPTION_LOCK_SCHEMA_VERSION,
    RuntimeOptionEvidence,
    RuntimeOptionFlushReceipt,
    RuntimeOptionReadback,
    ValidatedRuntimeOptionEvidence,
    option_lock_payload,
    option_lock_sha256,
    ordered_command_line_arguments,
)
from cascade_pinn.sumo.statistic_safety import (
    PARSER_SCHEMA_VERSION,
    STATISTIC_ARTIFACT_NAME,
    DurableArtifactReceipt,
    StatisticSafetyError,
    StatisticSafetyObservation,
    parse_final_statistic_safety,
)
from cascade_pinn.sumo.toy_assets import (
    CONTRACT_CONTENT_SHA256,
    MANIFEST_NAME,
    original_two_corridor_asset_bytes,
)


ROOT = Path(__file__).resolve().parents[2]
CONTRACT_PATH = ROOT / "configs" / "physics" / "t2_sumo_structural_contract.yaml"


def _strict_yaml_load(text: str):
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
        return yaml.load(text, Loader=UniqueKeyLoader)
    loader = YAML(typ="safe")
    loader.allow_duplicate_keys = False
    return loader.load(text)


def _contract():
    payload = CONTRACT_PATH.read_bytes()
    assert not payload.startswith(b"\xef\xbb\xbf")
    assert b"\r" not in payload
    return _strict_yaml_load(payload.decode("utf-8"))


def _baseline() -> BaselineSnapshot:
    return BaselineSnapshot(
        tuple(
            BaselineLaneState(lane_id, ("passenger",), ("bus",), 4.0)
            for lane_id in EVENT_LANES
        )
    )


_MOVEMENT_BINDING_SHA256 = "a" * 64
_COMPILED_NETWORK_SHA256 = "b" * 64
_PRELAUNCH_TRACE_HEAD_SHA256 = "c" * 64
_PRELAUNCH_TRACE_RECORD_COUNT = 30


def _via_mapping(severity: Severity) -> ViaTargetMapping:
    bindings = {
        Severity.PARTIAL_ONE_OF_TWO_LANES: (
            ViaTargetBinding(":U1_2_0", "u_c_1"),
        ),
        Severity.FULL_TWO_OF_TWO_LANES: (
            ViaTargetBinding(":U1_0_0", "u_c_0"),
            ViaTargetBinding(":U1_2_0", "u_c_1"),
        ),
    }[severity]
    return ViaTargetMapping(
        severity,
        bindings,
        _MOVEMENT_BINDING_SHA256,
        _COMPILED_NETWORK_SHA256,
    )


def _synthetic_compiled_network() -> bytes:
    contract = _contract()
    original = contract["original_network"]
    tls = contract["tls_contract"]
    root = ElementTree.Element("net")
    for row in original["edges"]:
        edge = ElementTree.SubElement(root, "edge", {"id": row["edge_id"]})
        for lane_index in range(row["lanes"]):
            ElementTree.SubElement(
                edge,
                "lane",
                {"id": f"{row['edge_id']}_{lane_index}"},
            )
    controlled_nodes = tuple(tls["controlled_nodes"])
    for row in original["nodes"]:
        attributes = {"id": row["node_id"]}
        if row["node_id"] in controlled_nodes:
            attributes["intLanes"] = " ".join(
                f":{row['node_id']}_{index}_0" for index in range(3)
            )
        junction = ElementTree.SubElement(root, "junction", attributes)
        if row["node_id"] in controlled_nodes:
            for index in range(3):
                ElementTree.SubElement(
                    junction,
                    "request",
                    {"index": str(index), "response": "000", "foes": "000"},
                )
    via_indices = {
        "U1_ST": 2,
        "U1_DIV": 1,
        "U1_MERGE": 0,
        "L1_ST": 1,
        "L1_DIV": 2,
        "L1_MERGE": 0,
        "U2_ST": 2,
        "U2_DIV": 1,
        "U2_MERGE": 0,
        "L2_ST": 1,
        "L2_DIV": 2,
        "L2_MERGE": 0,
    }
    link_indices = {tls_id: 0 for tls_id in controlled_nodes}
    for row in contract["lane_movement_binding"]["movement_records"]:
        link_index = link_indices[row["tls_id"]]
        link_indices[row["tls_id"]] += 1
        from_edge, from_lane = row["from_lane"].rsplit("_", 1)
        to_edge, to_lane = row["to_lane"].rsplit("_", 1)
        ElementTree.SubElement(
            root,
            "connection",
            {
                "from": from_edge,
                "fromLane": from_lane,
                "linkIndex": str(link_index),
                "tl": row["tls_id"],
                "to": to_edge,
                "toLane": to_lane,
                "via": (
                    f":{row['tls_id']}_{via_indices[row['movement_id']]}_0"
                ),
            },
        )
    phases = (
        ("28", "GGr", "CORRIDOR_GREEN"),
        ("3", "yyr", "CORRIDOR_YELLOW"),
        ("2", "rrr", "ALL_RED_1"),
        ("22", "rrG", "CONNECTOR_GREEN"),
        ("3", "rry", "CONNECTOR_YELLOW"),
        ("2", "rrr", "ALL_RED_2"),
    )
    for plan in tls["plans"]:
        for tls_id in controlled_nodes:
            logic = ElementTree.SubElement(
                root,
                "tlLogic",
                {
                    "id": tls_id,
                    "offset": str(plan["offsets_seconds"][tls_id]),
                    "programID": plan["plan_id"],
                    "type": "static",
                },
            )
            for duration, state, name in phases:
                ElementTree.SubElement(
                    logic,
                    "phase",
                    {"duration": duration, "name": name, "state": state},
                )
    return ElementTree.tostring(root, encoding="utf-8")


def _mapping_bundle() -> MappingBaselineBundle:
    return build_mapping_baseline_bundle(
        compiled_network_xml=_synthetic_compiled_network(),
        netconvert_version="1.25.0",
        event_lane_baseline_records=tuple(
            EventLaneBaselineRecord(
                lane_id,
                ("passenger",),
                ("bus",),
                4.0,
            )
            for lane_id in EVENT_LANES
        ),
    )


def _runtime_option_evidence() -> ValidatedRuntimeOptionEvidence:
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


def _adapter_template(
    pair_member: PairMember,
    severity: Severity,
):
    bundle = _mapping_bundle()
    return build_adapter_plan_template(
        _baseline(),
        mapping_bundle=bundle,
        runtime_option_evidence=_runtime_option_evidence(),
        contract_sha256=hashlib.sha256(CONTRACT_PATH.read_bytes()).hexdigest(),
        prelaunch_traci_trace_record_count=_PRELAUNCH_TRACE_RECORD_COUNT,
        prelaunch_traci_trace_head_sha256=_PRELAUNCH_TRACE_HEAD_SHA256,
        pair_member=pair_member,
        severity=severity,
    )


def _nested_keys(value: object) -> set[str]:
    if isinstance(value, dict):
        result = set(value)
        for child in value.values():
            result.update(_nested_keys(child))
        return result
    if isinstance(value, list):
        result: set[str] = set()
        for child in value:
            result.update(_nested_keys(child))
        return result
    return set()

def test_domain_and_claim_boundaries_are_road_transport_only() -> None:
    contract = _contract()
    assert contract["schema_version"] == "0.4.0"
    assert contract["domain_scope"] == {
        "network_meaning": "road_transportation_network_only",
        "included": (
            "road_links_lanes_movements_vehicles_signals_and_local_supply_loss"
        ),
        "excluded": [
            "computer_networks",
            "cyber_attacks",
            "vulnerability_exploitation",
            "penetration_testing",
        ],
    }
    assert contract["environment_contract"]["campaign_status"] == "NOT_RUN"
    assert contract["statistical_contract"]["scientific_inference_unit"] is None
    assert contract["statistical_contract"]["confirmatory_inference"] == "FORBIDDEN"


def test_runtime_option_lock_matches_generated_sumocfg_and_startup_readback() -> None:
    contract = _contract()
    lock = contract["environment_contract"]["runtime_option_lock"]
    expected = (
        (1, "route-steps", "--route-steps", "0", "integer", 0, int),
        (
            2,
            "ignore-route-errors",
            "--ignore-route-errors",
            "false",
            "boolean",
            False,
            bool,
        ),
        (
            3,
            "no-internal-links",
            "--no-internal-links",
            "false",
            "boolean",
            False,
            bool,
        ),
        (4, "time-to-teleport", "--time-to-teleport", "-1", "integer", -1, int),
        (
            5,
            "collision.action",
            "--collision.action",
            "warn",
            "string",
            "warn",
            str,
        ),
        (
            6,
            "collision.check-junctions",
            "--collision.check-junctions",
            "true",
            "boolean",
            True,
            bool,
        ),
        (
            7,
            "collision.mingap-factor",
            "--collision.mingap-factor",
            "1.0",
            "float",
            1.0,
            float,
        ),
        (
            8,
            "emergencydecel.warning-threshold",
            "--emergencydecel.warning-threshold",
            "1",
            "float",
            1.0,
            float,
        ),
        (9, "scale", "--scale", "1", "float", 1.0, float),
    )
    assert set(lock) == {
        "status",
        "source_of_truth",
        "listed_option_override_forbidden",
        "ordered_options",
        "ordered_argument_list_must_match_exactly",
        "option_lock_sha256_required",
        "startup_readback",
    }
    assert lock["status"] == "FROZEN_NOT_RUN"
    assert lock["source_of_truth"] == "ordered_command_line_arguments"
    assert lock["listed_option_override_forbidden"] is True
    assert lock["ordered_argument_list_must_match_exactly"] is True
    assert lock["option_lock_sha256_required"] is True

    rows = lock["ordered_options"]
    assert type(rows) is list
    assert len(rows) == len(expected) == 9
    expected_fields = [
        "order",
        "option_name",
        "cli_flag",
        "raw_argument",
        "normalized_type",
        "normalized_value",
    ]
    for row, frozen in zip(rows, expected, strict=True):
        assert list(row) == expected_fields
        assert type(row["order"]) is int
        assert type(row["option_name"]) is str
        assert type(row["cli_flag"]) is str
        assert type(row["raw_argument"]) is str
        assert type(row["normalized_type"]) is str
        assert type(row["normalized_value"]) is frozen[6]
        assert (
            row["order"],
            row["option_name"],
            row["cli_flag"],
            row["raw_argument"],
            row["normalized_type"],
            row["normalized_value"],
        ) == frozen[:6]

    assert tuple(spec.payload() for spec in FROZEN_RUNTIME_OPTIONS) == tuple(rows)
    assert option_lock_payload() == {
        "ordered_options": rows,
        "schema_version": OPTION_LOCK_SCHEMA_VERSION,
    }
    assert option_lock_sha256() == FROZEN_OPTION_LOCK_SHA256
    assert option_lock_sha256() == hashlib.sha256(
        (
            json.dumps(
                option_lock_payload(),
                allow_nan=False,
                ensure_ascii=True,
                separators=(",", ":"),
                sort_keys=True,
            )
            + "\n"
        ).encode("ascii")
    ).hexdigest()
    assert ordered_command_line_arguments() == tuple(
        value
        for row in rows
        for value in (row["cli_flag"], row["raw_argument"])
    )
    assets = original_two_corridor_asset_bytes()
    root = ElementTree.fromstring(assets["original_two_corridor.sumocfg"])
    processing = root.find("processing")
    assert processing is not None
    assert tuple((child.tag, child.attrib) for child in processing) == tuple(
        (spec.option_name, {"value": spec.raw_argument})
        for spec in FROZEN_RUNTIME_OPTIONS
    )

    startup = lock["startup_readback"]
    assert startup == {
        "required": True,
        "traci_method": "traci.simulation.getOption",
        "timing": "after_TraCI_connect_before_first_simulationStep",
        "option_names_in_frozen_order": [row[1] for row in expected],
        "record_fields": [
            "ordered_index",
            "option_name",
            "cli_flag",
            "raw_argument",
            "raw_readback",
            "normalized_type",
            "normalized_argument",
            "normalized_readback",
            "exact_normalized_match",
        ],
        "raw_and_normalized_values_required": True,
        "boolean_normalization": "casefold_true_false_then_parse",
        "numeric_normalization": "finite_decimal_then_declared_type",
        "string_normalization": "identity",
        "mismatch_action": "RUN_HARD_FAILURE_BEFORE_FIRST_SIMULATION_STEP",
    }

def test_contract_topology_matches_the_generated_asset_manifest() -> None:
    contract = _contract()
    manifest = json.loads(original_two_corridor_asset_bytes()[MANIFEST_NAME])
    assert hashlib.sha256(CONTRACT_PATH.read_bytes()).hexdigest() == (
        CONTRACT_CONTENT_SHA256
    )
    assert manifest["contract"]["content_sha256"] == CONTRACT_CONTENT_SHA256
    assert manifest["contract"]["binding_status"] == "CONTENT_SHA256_BOUND"
    network = contract["original_network"]

    assert len(network["nodes"]) == manifest["topology_counts"]["nodes"] == 8
    assert len(network["edges"]) == manifest["topology_counts"]["directed_edges"] == 10
    records = contract["lane_movement_binding"]["movement_records"]
    assert len(records) == manifest["topology_counts"]["explicit_movements"] == 12
    assert len(contract["tls_contract"]["controlled_nodes"]) == 4

    contract_bindings = {
        (
            row["movement_id"],
            row["tls_id"],
            row["from_lane"],
            row["to_lane"],
        )
        for row in records
    }
    manifest_bindings = {
        (
            row["movement_id"],
            row["tls_id"],
            row["from_lane"],
            row["to_lane"],
        )
        for row in manifest["movement_bindings"]
    }
    assert contract_bindings == manifest_bindings


def test_tls_plain_xml_matches_the_frozen_phase_and_offset_contract() -> None:
    contract = _contract()
    assets = original_two_corridor_asset_bytes()
    tls_name = "original_two_corridor.tll.xml"
    root = ElementTree.fromstring(assets[tls_name])
    logics = root.findall("tlLogic")
    phases = contract["tls_contract"]["phase_sequence"]

    assert len(logics) == 8
    assert contract["tls_contract"]["cycle_seconds"] == 60
    assert contract["tls_contract"]["lost_time_seconds_per_cycle"] == 10
    for logic in logics:
        assert logic.attrib["type"] == "static"
        assert [int(float(row.attrib["duration"])) for row in logic.findall("phase")] == [
            row["duration_seconds"] for row in phases
        ]
        assert [row.attrib["name"] for row in logic.findall("phase")] == [
            row["phase_role"] for row in phases
        ]


def test_event_adapter_identity_clock_and_geometry_are_aligned() -> None:
    contract = _contract()
    event = contract["event_contract"]
    clock = contract["simulation_clock"]

    assert event["closure_semantics"]["adapter_id"] == ADAPTER_ID
    assert (
        event["closure_semantics"]["reference_sumo_semantics"]
        == REFERENCE_SUMO_SEMANTICS
    )
    assert clock["event_onset_seconds"] * 1000 == EVENT_ONSET_MS
    assert clock["impairment_end_seconds"] * 1000 == IMPAIRMENT_END_MS
    assert clock["recovery_end_seconds"] * 1000 == RECOVERY_END_MS
    assert TRANSITION_BOUNDARIES_MS == (
        EVENT_ONSET_MS,
        IMPAIRMENT_END_MS,
        RECOVERY_E50_MS,
        RECOVERY_E75_MS,
        RECOVERY_END_MS,
    )

    by_id = {row["severity_id"]: row for row in event["severity_profiles"]}
    for severity in Severity:
        profile = by_id[severity.value]
        assert tuple(profile["impaired_lanes"]) == affected_lanes(severity)
        assert tuple(profile["unimpaired_lanes"]) == tuple(
            lane_id
            for lane_id in EVENT_LANES
            if lane_id not in affected_lanes(severity)
        )
        assert profile["calibrated_capacity_loss_fraction"] is None
    assert by_id[Severity.PARTIAL_ONE_OF_TWO_LANES.value][
        "entry_movements_into_impaired_lanes"
    ] == ["U1_ST"]
    assert by_id[Severity.PARTIAL_ONE_OF_TWO_LANES.value][
        "exit_movements_from_impaired_lanes"
    ] == ["U2_ST"]


def test_transition_execution_clock_transactions_and_six_time_matrix() -> None:
    contract = _contract()
    event = contract["event_contract"]
    execution = event["transition_execution"]
    assert execution["boundary_clock"] == {
        "ordered_boundary_seconds": [1500, 2400, 2550, 2700, 3000, 4500],
        "authoritative_time_call": "traci.simulation.getTime",
        "normalized_comparison_unit": "integer_milliseconds",
        "required_normalized_times_ms": list(OBSERVATION_TIMES_MS),
        "exact_equality_required": True,
        "time_readback_is_first_boundary_TraCI_transaction": True,
        "boundary_order_must_match_frozen_order": True,
        "exact_boundary_execution_count_per_arm": 1,
        "skipped_duplicate_or_out_of_order_boundary_action": "RUN_HARD_FAILURE",
        "no_argument_simulationStep_required": True,
        "simulationStep_between_boundary_operations": False,
        "simulationStep_after_terminal_4500_allowed": False,
    }
    assert execution["traci_call_transaction"] == {
        "applies_to_every_TraCI_call_including_simulationStep": True,
        "trace_segment_rule": {
            "before_plan_template": "prelaunch_traci_trace_jsonl",
            "after_launch_manifest": "adapter_execution_trace_jsonl",
        },
        "ordered_actions": [
            "append_and_flush_CALL_INTENT_to_execution_trace",
            "invoke_exactly_one_TraCI_call",
            "append_and_flush_CALL_RECEIPT_to_execution_trace",
        ],
        "intent_required_fields": [
            "template_operation_id",
            "normalized_time_ms",
            "fully_resolved_method",
            "canonical_resolved_arguments",
        ],
        "receipt_required_fields": [
            "linked_intent_record_sha256",
            "call_status",
            "raw_return_or_null",
            "exception_type_or_null",
            "exception_message_or_null",
        ],
        "call_status_values": ["SUCCEEDED", "RAISED"],
        "call_without_flushed_intent": "FORBIDDEN",
        "duplicate_call_for_one_intent": "FORBIDDEN",
        "missing_receipt_after_return_or_exception": "RUN_HARD_FAILURE",
        "automatic_call_retry": "FORBIDDEN",
    }
    assert execution["setter_boundary_authority"] == {
        "setDisallowed_seconds": [1500],
        "setAllowed_seconds": [2400],
        "setMaxSpeed_seconds": [2400, 2550, 2700, 3000],
        "updateBestLanes_seconds": [1500, 2400],
        "only_recovery_permission_and_update_boundary_seconds": 2400,
    }
    assert execution["runtime_selector_execution"] == {
        "active_passenger_resolution_calls_in_order": [
            "traci.vehicle.getIDList",
            "traci.vehicle.getTypeID_for_each_sorted_vehicle_id",
            "traci.vehicletype.getVehicleClass_for_each_sorted_unique_type_id",
        ],
        "exact_passenger_rule": "resolved_vehicle_type_class_equals_passenger",
        "nonexistent_vehicle_getVehicleClass_assumption_forbidden": True,
        "all_resolution_calls_use_intent_call_receipt": True,
        "selector_snapshot_record_fields": [
            "selector_id",
            "normalized_time_ms",
            "ordered_vehicle_ids",
            "ordered_vehicle_id_to_type_id",
            "ordered_type_id_to_vehicle_class",
            "exact_passenger_vehicle_ids",
            "selector_snapshot_sha256",
        ],
        "concrete_selector_ids_forbidden_outside_execution_trace_adapter_records": True,
        "selector_snapshot_must_flush_before_first_FOREACH_call": True,
        "FOREACH_iteration": "sorted_exact_passenger_vehicle_ids",
        "selector_snapshot_reuse_after_simulationStep": "FORBIDDEN",
    }
    assert execution["dual_event_lane_raw_snapshot"] == {
        "fixed_lane_ids": ["u_c_0", "u_c_1"],
        "lane_order": "sorted_lane_id",
        "getter_calls_per_lane_in_order": [
            "traci.lane.getAllowed",
            "traci.lane.getDisallowed",
            "traci.lane.getMaxSpeed",
        ],
        "record_raw_return_before_normalization": True,
        "max_speed_ieee754_hex_derived_and_recorded": True,
        "all_getters_use_intent_call_receipt": True,
    }

    event_rows = execution["event_arm_boundary_templates"]
    assert event_rows == [
        {
            "boundary_seconds": 1500,
            "transition_role": "INCIDENT_ONSET",
            "ordered_operations": [
                "exact_time_readback",
                "runtime_grandfather_and_active_passenger_snapshot",
                "validate_append_and_flush_onset_receipt",
                "setDisallowed_each_fixed_impaired_lane",
                "dual_event_lane_raw_snapshot",
                "FOREACH_active_passenger_updateBestLanes",
            ],
            "lane_setter_method": "traci.lane.setDisallowed",
            "lane_setter_argument_source": "baseline_disallowed_union_passenger",
            "FOREACH_selector_id": "FOREACH_ACTIVE_PASSENGER_SORTED_AT_1500",
        },
        {
            "boundary_seconds": 2400,
            "transition_role": "RECOVERY_E25",
            "ordered_operations": [
                "exact_time_readback",
                "setMaxSpeed_each_fixed_impaired_lane_to_E25",
                "setAllowed_each_fixed_impaired_lane_to_exact_baseline",
                "dual_event_lane_raw_snapshot",
                "capture_append_and_flush_active_passenger_selector_snapshot",
                "FOREACH_active_passenger_updateBestLanes",
            ],
            "lane_setter_methods": [
                "traci.lane.setMaxSpeed",
                "traci.lane.setAllowed",
            ],
            "FOREACH_selector_id": "FOREACH_ACTIVE_PASSENGER_SORTED_AT_2400",
        },
        {
            "boundary_seconds": 2550,
            "transition_role": "RECOVERY_E50",
            "ordered_operations": [
                "exact_time_readback",
                "setMaxSpeed_each_fixed_impaired_lane_to_E50",
                "dual_event_lane_raw_snapshot",
            ],
            "lane_setter_methods": ["traci.lane.setMaxSpeed"],
        },
        {
            "boundary_seconds": 2700,
            "transition_role": "RECOVERY_E75",
            "ordered_operations": [
                "exact_time_readback",
                "setMaxSpeed_each_fixed_impaired_lane_to_E75",
                "dual_event_lane_raw_snapshot",
            ],
            "lane_setter_methods": ["traci.lane.setMaxSpeed"],
        },
        {
            "boundary_seconds": 3000,
            "transition_role": "RESTORED_E100_SPEED_ONLY",
            "ordered_operations": [
                "exact_time_readback",
                "setMaxSpeed_each_fixed_impaired_lane_to_exact_baseline",
                "dual_event_lane_raw_snapshot",
            ],
            "lane_setter_methods": ["traci.lane.setMaxSpeed"],
            "setAllowed_call_count": 0,
            "updateBestLanes_call_count": 0,
        },
        {
            "boundary_seconds": 4500,
            "transition_role": "READ_ONLY_TERMINAL_AUDIT",
            "ordered_operations": [
                "exact_time_readback",
                "dual_event_lane_raw_snapshot",
                "read_terminal_vehicle_partition_sets",
            ],
            "setter_call_count": 0,
            "updateBestLanes_call_count": 0,
            "simulationStep_after_boundary": False,
        },
    ]
    assert [row["boundary_seconds"] * 1000 for row in event_rows] == list(
        OBSERVATION_TIMES_MS
    )

    no_event = event["paired_no_event_control"]
    assert no_event == {
        "required": True,
        "preserves_latent_event_edge_timing_and_severity": True,
        "arm_id": "NO_EVENT",
        "exact_boundary_seconds": [1500, 2400, 2550, 2700, 3000, 4500],
        "each_boundary_execution_count": 1,
        "boundary_order_is_frozen": True,
        "getter_only_at_all_six_boundaries": True,
        "ordered_operations_at_1500_through_3000": [
            "exact_time_readback",
            "dual_event_lane_raw_snapshot",
        ],
        "ordered_operations_at_4500": [
            "exact_time_readback",
            "dual_event_lane_raw_snapshot",
            "read_terminal_vehicle_partition_sets",
        ],
        "fixed_getter_lane_ids": ["u_c_0", "u_c_1"],
        "all_getters_materialized_as_static_plan_template_rows": True,
        "setter_calls_allowed": False,
        "updateBestLanes_calls_allowed": False,
        "runtime_FOREACH_selectors_allowed": False,
        "grandfather_runtime_capture_allowed": False,
        "mutated_lane_ids": [],
        "every_boundary_must_read_exact_baseline": True,
        "every_TraCI_getter_uses_intent_call_receipt": True,
        "adapter_absent_traffic_output_equivalence_required": True,
        "invariant_fields": [
            "demand_profile_id",
            "behavior_id",
            "tls_plan_id",
            "route_set_hash",
            "vehicle_generation_seed",
            "initial_state",
        ],
    }

    getter_methods = tuple(
        method
        for lane_id in EVENT_LANES
        for method in (
            "traci.lane.getAllowed",
            "traci.lane.getDisallowed",
            "traci.lane.getMaxSpeed",
        )
    )
    for severity in Severity:
        lanes = affected_lanes(severity)
        event_plan = _adapter_template(PairMember.EVENT, severity)
        assert tuple(row.time_ms for row in event_plan.boundary_templates) == (
            OBSERVATION_TIMES_MS
        )
        assert tuple(
            row.boundary_role for row in event_plan.boundary_templates
        ) == (BoundaryRole.TRANSITION,) * 5 + (BoundaryRole.TERMINAL_AUDIT,)
        expected_event_methods = {
            EVENT_ONSET_MS: (
                "adapter.selector.capture",
                *("traci.lane.setDisallowed" for _ in lanes),
                *getter_methods,
                "traci.vehicle.getRoute",
                "traci.vehicle.updateBestLanes",
                "traci.vehicle.getRoute",
            ),
            IMPAIRMENT_END_MS: (
                *("traci.lane.setMaxSpeed" for _ in lanes),
                *("traci.lane.setAllowed" for _ in lanes),
                *getter_methods,
                "adapter.selector.capture",
                "traci.vehicle.getRoute",
                "traci.vehicle.updateBestLanes",
                "traci.vehicle.getRoute",
            ),
            RECOVERY_E50_MS: (
                *("traci.lane.setMaxSpeed" for _ in lanes),
                *getter_methods,
            ),
            RECOVERY_E75_MS: (
                *("traci.lane.setMaxSpeed" for _ in lanes),
                *getter_methods,
            ),
            RECOVERY_END_MS: (
                *("traci.lane.setMaxSpeed" for _ in lanes),
                *getter_methods,
            ),
            CAMPAIGN_END_MS: (
                *getter_methods,
                "adapter.ledger.getTerminalPartitionSnapshot",
            ),
        }
        for boundary in event_plan.boundary_templates:
            assert tuple(operation.method for operation in boundary.operations) == (
                expected_event_methods[boundary.time_ms]
            )

        no_event_plan = _adapter_template(PairMember.NO_EVENT, severity)
        assert no_event_plan.vehicle_selector_rules == ()
        for boundary in no_event_plan.boundary_templates[:-1]:
            assert tuple(operation.method for operation in boundary.operations) == (
                getter_methods
            )
        assert tuple(
            operation.method
            for operation in no_event_plan.boundary_templates[-1].operations
        ) == (*getter_methods, "adapter.ledger.getTerminalPartitionSnapshot")

    assert execution["failure_evidence"] == {
        "trigger": "any_boundary_selector_call_receipt_or_validation_failure",
        "further_setter_or_update_calls_allowed": False,
        "best_effort_dual_event_lane_snapshot_required": True,
        "snapshot_lane_ids_even_for_partial_severity": ["u_c_0", "u_c_1"],
        "continue_remaining_getters_after_one_getter_failure": True,
        "each_attempt_uses_intent_call_receipt": True,
        "required_record_fields": [
            "failure_trigger_record_sha256",
            "lane_id",
            "getter_method",
            "attempted",
            "call_status",
            "raw_value_or_null",
            "missing",
            "missing_reason_or_null",
        ],
        "missing_values_must_be_explicit_not_fabricated": True,
        "snapshot_record_append_and_flush_best_effort": True,
        "snapshot_incomplete_is_retained_failure_evidence": True,
        "simulation_must_not_advance_during_failure_snapshot": True,
    }
    terminal = execution["terminal_state_audit"]
    assert terminal == {
        "time_seconds": 4500,
        "role": "read_only_terminal_audit_not_an_event_transition",
        "setter_calls_allowed": False,
        "updateBestLanes_allowed": False,
        "read_only_lane_fields": [
            "allowed_classes",
            "disallowed_classes",
            "max_speed_mps",
            "max_speed_ieee754_hex",
        ],
        "read_only_vehicle_partition_sets": [
            "planned",
            "pending",
            "arrived",
            "removed",
            "on_network_active",
            "teleport_buffer",
            "registered",
        ],
        "getter_records_and_hash_required": True,
        "any_setter_or_vehicle_update_action": "RUN_HARD_FAILURE",
    }
    assert terminal["time_seconds"] * 1000 == CAMPAIGN_END_MS
    assert CAMPAIGN_END_MS not in TRANSITION_BOUNDARIES_MS
    assert state_stage_at(CAMPAIGN_END_MS) is EventStage.RESTORED_E100

def test_baseline_mapping_preimage_and_exact_via_mapping_are_complete() -> None:
    contract = _contract()
    closure = contract["event_contract"]["closure_semantics"]
    capture = closure["baseline_capture"]
    binding = capture["baseline_state_binding"]
    assert capture["time_seconds"] == 0
    assert capture["timing"] == (
        "after_runtime_option_readback_before_plan_template_and_first_simulationStep"
    )
    assert capture["startup_preconditions"] == {
        "runtime_option_lock_verified": True,
        "runtime_option_readback_verified_and_flushed": True,
    }
    assert capture["lane_ids"] == ["u_c_0", "u_c_1"]
    assert binding == {
        "schema_version": "2.0.0",
        "digest_field": "baseline_state_sha256",
        "digest_algorithm": "SHA-256",
        "canonical_serialization": "UTF-8_LF_canonical_JSON_sorted_object_keys",
        "mapping_schema_version": "T2-MAPPING-BINDING-v1.0.0",
        "mapping_normalization": (
            "exact_UTF-8_identifiers_sorted_records_no_path_aliases_and_integer_link_indices"
        ),
        "preimage_required_material_in_order": [
            "baseline_state_binding_schema_version",
            "mapping_schema_version",
            "mapping_normalization",
            "compiled_network_sha256",
            "verified_full_12_movement_via_records",
            "derived_via_to_affected_lane_pairs",
            "road_lane_model_to_sumo_mapping_records",
            "event_lane_baseline_records",
        ],
        "compiled_network_sha256_required": True,
        "verified_full_movement_via_mapping": {
            "exact_record_count": 12,
            "validation_status_required": "PASS",
            "sort_key": ["movement_id"],
            "required_fields": [
                "movement_id",
                "tls_id",
                "from_lane_id",
                "to_lane_id",
                "exact_via_lane_id",
                "tls_link_index",
            ],
            "complete_records_embedded_in_preimage": True,
            "record_hashes_without_records_are_insufficient": True,
        },
        "derived_via_to_affected_lane_pairs": {
            "derived_only_from_verified_movement_via_records": True,
            "sort_key": [
                "severity_id",
                "exact_via_lane_id",
                "affected_lane_id",
            ],
            "required_fields": [
                "severity_id",
                "entry_movement_id",
                "exact_via_lane_id",
                "affected_lane_id",
            ],
            "complete_records_embedded_in_preimage": True,
            "missing_duplicate_or_ambiguous_pair_action": (
                "HARD_FAILURE_BEFORE_TEMPLATE"
            ),
        },
        "road_lane_model_to_sumo_mapping": {
            "mapping_domains": ["road", "lane", "movement", "tls"],
            "sort_key": ["mapping_domain", "model_identifier"],
            "required_fields": [
                "mapping_domain",
                "model_identifier",
                "sumo_identifier",
            ],
            "complete_records_embedded_in_preimage": True,
            "all_references_must_resolve_in_compiled_network": True,
        },
        "event_lane_baseline_records": {
            "sort_key": ["lane_id"],
            "exact_lane_ids": ["u_c_0", "u_c_1"],
            "required_fields": [
                "allowed_classes",
                "disallowed_classes",
                "max_speed_mps",
                "max_speed_ieee754_hex",
            ],
            "complete_records_embedded_in_preimage": True,
        },
        "mapping_bundle_digest_field": "mapping_bundle_sha256",
        "mapping_bundle_digest_excludes_event_lane_baseline_records": True,
        "preimage_and_digest_must_be_retained": True,
    }
    artifact = contract["output_contract"]["required_files"][
        "baseline_state_binding_json"
    ]
    assert artifact == {
        "grain": "one_verified_pre_step_baseline_binding_per_run",
        "required_fields": [
            "baseline_state_binding_schema_version",
            "mapping_schema_version",
            "mapping_normalization",
            "compiled_network_sha256",
            "verified_full_12_movement_via_records",
            "derived_via_to_affected_lane_pairs",
            "road_lane_model_to_sumo_mapping_records",
            "event_lane_baseline_records",
            "mapping_bundle_sha256",
            "baseline_state_sha256",
        ],
        "full_preimage_records_required_not_only_subhashes": True,
    }

    movement_records = contract["lane_movement_binding"]["movement_records"]
    manifest = json.loads(original_two_corridor_asset_bytes()[MANIFEST_NAME])
    assert len(movement_records) == len(manifest["movement_bindings"]) == 12
    assert len({row["movement_id"] for row in movement_records}) == 12
    movement_by_id = {row["movement_id"]: row for row in movement_records}
    mappings = {severity: _via_mapping(severity) for severity in Severity}
    derived_pairs = []
    profiles = contract["event_contract"]["severity_profiles"]
    for profile in profiles:
        severity = Severity(profile["severity_id"])
        mapping = mappings[severity]
        for movement_id in profile["entry_movements_into_impaired_lanes"]:
            target_lane = movement_by_id[movement_id]["to_lane"]
            exact_via = next(
                row.exact_via_lane_id
                for row in mapping.bindings
                if row.affected_lane_id == target_lane
            )
            derived_pairs.append(
                (
                    severity.value,
                    movement_id,
                    exact_via,
                    target_lane,
                )
            )
    assert sorted(derived_pairs) == [
        ("FULL_TWO_OF_TWO_LANES", "U1_MERGE", ":U1_0_0", "u_c_0"),
        ("FULL_TWO_OF_TWO_LANES", "U1_ST", ":U1_2_0", "u_c_1"),
        ("PARTIAL_ONE_OF_TWO_LANES", "U1_ST", ":U1_2_0", "u_c_1"),
    ]
    for severity, mapping in mappings.items():
        assert mapping.severity is severity
        assert mapping.compiled_network_sha256 == _COMPILED_NETWORK_SHA256
        assert mapping.movement_binding_sha256 == _MOVEMENT_BINDING_SHA256
        assert mapping.canonical_payload["compiled_network_sha256"] == (
            _COMPILED_NETWORK_SHA256
        )
        assert mapping.canonical_payload["vehicle_class_source"] == dict(
            VEHICLE_CLASS_SOURCE
        )


def test_static_adapter_plan_selectors_schemas_and_hash_material_are_aligned() -> None:
    contract = _contract()
    closure = contract["event_contract"]["closure_semantics"]
    binding = closure["adapter_plan_binding"]
    assert set(binding) == {
        "status",
        "plan_template_schema",
        "execution_trace_schema",
        "startup_order_before_first_simulationStep",
        "plan_template",
        "runtime_selector_templates",
        "execution_trace",
    }
    assert binding["status"] == "FROZEN_NOT_RUN"
    assert binding["plan_template_schema"] == PLAN_TEMPLATE_SCHEMA_VERSION == "2.0.0"
    assert binding["execution_trace_schema"] == "1.0.0"
    assert binding["startup_order_before_first_simulationStep"] == [
        "verify_ordered_runtime_option_lock",
        "capture_flush_and_verify_runtime_option_readback",
        "capture_and_verify_baseline_state_binding",
        "materialize_and_hash_static_plan_template",
        "write_and_flush_launch_manifest",
    ]

    template_contract = binding["plan_template"]
    assert template_contract["role"] == "static_pre_step_executable_template"
    assert template_contract["freeze_timing"] == (
        "after_verified_baseline_binding_before_launch_manifest_and_first_simulationStep"
    )
    assert template_contract["digest_field"] == "adapter_plan_template_sha256"
    assert template_contract["digest_algorithm"] == "SHA-256"
    assert template_contract["digest_field_excluded_from_hashed_payload"] is True
    assert template_contract["bound_material_in_order"] == [
        "plan_template_schema",
        "execution_trace_schema",
        "adapter_name",
        "adapter_version",
        "contract_sha256",
        "runtime_option_lock_sha256",
        "runtime_option_readback_sha256",
        "prelaunch_traci_trace_head_sha256",
        "baseline_state_sha256",
        "mapping_bundle_sha256",
        "arm_id",
        "severity_id",
        "fixed_event_lane_ids",
        "fixed_impaired_lane_ids",
        "ordered_static_operation_rows",
        "runtime_selector_declarations",
        "expected_lane_states_sha256",
    ]
    assert template_contract["concrete_runtime_content_forbidden"] == [
        "concrete_vehicle_ids",
        "selector_membership",
        "runtime_observed_values",
        "TraCI_return_values",
        "event_outcomes",
        "terminal_outcomes",
    ]
    assert template_contract["operation_row_forbidden_fields"] == [
        "vehicle_id",
        "concrete_selector_members",
        "observed_value",
        "runtime_exception",
    ]
    assert template_contract["fixed_lane_operation_materialization"] == {
        "event_lane_ids": ["u_c_0", "u_c_1"],
        "one_row_per_concrete_lane_and_TraCI_method": True,
        "lane_id_must_be_concrete_in_each_lane_row": True,
        "runtime_lane_expansion_forbidden": True,
        "event_setter_lanes_derive_from_frozen_severity": True,
        "all_six_boundary_getters_expand_both_event_lanes": True,
        "terminal_4500_template_required": True,
    }

    selector_contract = binding["runtime_selector_templates"]
    active_contract = selector_contract["FOREACH_ACTIVE_PASSENGER_SORTED"]
    assert active_contract == {
        "boundaries_seconds": [1500, 2400],
        "role": "dynamic_FOREACH_vehicle_update_template",
        "id_source_call": "traci.vehicle.getIDList",
        "per_vehicle_type_call": "traci.vehicle.getTypeID",
        "per_unique_type_class_call": "traci.vehicletype.getVehicleClass",
        "type_id_iteration": "sorted_unique",
        "vehicle_id_iteration": "sorted_unique",
        "class_match": "exact_string_passenger",
        "forbidden_api_assumption": "traci.vehicle.getVehicleClass",
        "concrete_ids_forbidden_in_plan_template": True,
        "runtime_snapshot_append_and_flush_before_FOREACH_calls": True,
        "exactly_one_updateBestLanes_call_per_snapshot_member": True,
    }
    grandfather_contract = selector_contract["GRANDFATHER_ONSET_RUNTIME_SNAPSHOT"]
    assert grandfather_contract["boundary_time_seconds"] == 1500
    assert grandfather_contract["reuses_exact_passenger_class_resolution"] is True
    assert grandfather_contract["per_passenger_lane_call"] == (
        "traci.vehicle.getLaneID"
    )
    assert grandfather_contract["concrete_ids_forbidden_in_plan_template"] is True
    assert grandfather_contract["capture_before_any_event_setter"] is True
    assert grandfather_contract["receipt_append_and_flush_before_any_event_setter"] is True

    trace = binding["execution_trace"]
    assert trace == {
        "role": "runtime_dynamic_evidence_and_call_ledger",
        "canonical_format": "UTF-8_LF_canonical_JSONL",
        "hash_chain_algorithm": "SHA-256",
        "genesis_predecessor": "adapter_plan_template_sha256",
        "required_record_fields": [
            "execution_trace_schema",
            "trace_sequence",
            "previous_record_sha256",
            "record_type",
            "normalized_time_ms",
            "template_operation_id",
            "canonical_payload_json",
            "record_sha256",
        ],
        "concrete_selector_vehicle_ids_location": "execution_trace_hash_chain_only",
        "dynamic_observations_location": "execution_trace_hash_chain_only",
        "append_only_after_launch": True,
        "plan_template_mutation_from_runtime_trace": "FORBIDDEN",
        "final_chain_head_field": "adapter_execution_trace_head_sha256",
        "final_record_count_field": "adapter_execution_trace_record_count",
    }

    plan = _adapter_template(
        PairMember.EVENT,
        Severity.PARTIAL_ONE_OF_TWO_LANES,
    )
    payload = plan.payload()
    assert payload["plan_template_schema"] == PLAN_TEMPLATE_SCHEMA_VERSION
    assert payload["adapter_name"] == ADAPTER_NAME
    assert payload["adapter_version"] == ADAPTER_VERSION
    assert payload["contract_sha256"] == hashlib.sha256(
        CONTRACT_PATH.read_bytes()
    ).hexdigest()
    assert payload["mapping_bundle_sha256"] == (
        plan.mapping_bundle.mapping_bundle_sha256
    )
    assert payload["runtime_option_lock_sha256"] == option_lock_sha256()
    assert payload["runtime_option_readback_sha256"] == (
        plan.runtime_option_evidence.readback_sha256
    )
    assert payload["prelaunch_traci_trace_record_count"] == (
        _PRELAUNCH_TRACE_RECORD_COUNT
    )
    assert payload["prelaunch_traci_trace_head_sha256"] == (
        _PRELAUNCH_TRACE_HEAD_SHA256
    )
    assert payload["baseline_state_sha256"] == (
        plan.mapping_bundle.baseline_state_sha256
    )
    assert payload["expected_lane_states_sha256"] == plan.expected_lane_states_sha256
    canonical_plan_payload = (
        json.dumps(
            payload,
            allow_nan=False,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("ascii")
    assert plan.adapter_plan_template_sha256 == hashlib.sha256(
        canonical_plan_payload
    ).hexdigest()

    grandfather_rule, active_rule = plan.vehicle_selector_rules
    assert grandfather_rule.selector_id == GRANDFATHER_SELECTOR_ID
    assert active_rule.selector_id == ACTIVE_PASSENGER_SELECTOR_ID
    expected_type_resolution = (
        "traci.vehicle.getIDList",
        "FOREACH_active_vehicle:traci.vehicle.getTypeID",
        "FOREACH_sorted_unique_typeID:traci.vehicletype.getVehicleClass",
    )
    assert active_rule.source_methods == expected_type_resolution
    assert grandfather_rule.source_methods == (
        *expected_type_resolution,
        "FOREACH_active_vehicle:traci.vehicle.getLaneID",
    )
    assert "traci.vehicle.getVehicleClass" not in active_rule.source_methods
    assert "traci.vehicle.getVehicleClass" not in grandfather_rule.source_methods

    forbidden_dynamic_keys = {
        "call_status",
        "concrete_vehicle_id",
        "error",
        "error_type",
        "exception",
        "observed_value",
        "outcome",
        "outcome_value",
        "selected_vehicle_ids",
        "status",
        "vehicle_id",
    }
    assert _nested_keys(payload).isdisjoint(forbidden_dynamic_keys)
    assert all(
        isinstance(value, str) and len(value) == 64
        for value in (
            plan.adapter_plan_template_sha256,
            plan.expected_lane_states_sha256,
            plan.vehicle_selector_rules_sha256,
        )
    )

    e100 = next(
        row for row in plan.boundary_templates if row.time_ms == RECOVERY_END_MS
    )
    assert tuple(
        operation.method
        for operation in e100.operations
        if operation.operation_role is OperationRole.LANE_MUTATION
    ) == ("traci.lane.setMaxSpeed",)
    terminal = plan.boundary_templates[-1]
    assert terminal.time_ms == CAMPAIGN_END_MS
    assert terminal.boundary_role is BoundaryRole.TERMINAL_AUDIT
    assert terminal.operations[-1].target_kind is TargetKind.READ_ONLY_LEDGER_SNAPSHOT

    no_event = _adapter_template(
        PairMember.NO_EVENT,
        Severity.PARTIAL_ONE_OF_TWO_LANES,
    )
    full_event = _adapter_template(
        PairMember.EVENT,
        Severity.FULL_TWO_OF_TWO_LANES,
    )
    assert no_event.vehicle_selector_rules == ()
    assert len(no_event.boundary_templates) == len(full_event.boundary_templates) == 6
    assert len(
        {
            plan.adapter_plan_template_sha256,
            no_event.adapter_plan_template_sha256,
            full_event.adapter_plan_template_sha256,
        }
    ) == 3

    output_template = contract["output_contract"]["required_files"][
        "adapter_plan_template_json"
    ]
    assert output_template == {
        "grain": "one_static_pre_step_template_per_run",
        "schema_field": "plan_template_schema",
        "required_schema_value": PLAN_TEMPLATE_SCHEMA_VERSION,
        "required_payload_fields": [
            "adapter_name",
            "adapter_version",
            "contract_sha256",
            "runtime_option_lock_sha256",
            "runtime_option_readback_sha256",
            "prelaunch_traci_trace_record_count",
            "prelaunch_traci_trace_head_sha256",
            "mapping_bundle_sha256",
            "baseline_state_sha256",
            "arm_id",
            "severity_id",
            "fixed_event_lane_ids",
            "fixed_impaired_lane_ids",
            "ordered_static_operation_rows",
            "runtime_selector_declarations",
            "expected_lane_states_sha256",
        ],
        "concrete_vehicle_ids_or_runtime_observations_allowed": False,
        "digest_field": "adapter_plan_template_sha256",
    }

def test_expected_lane_state_table_matches_the_pure_schedule() -> None:
    event = _contract()["event_contract"]
    stages = {row["stage_id"]: row for row in event["recovery_stages"]}
    for severity in Severity:
        frozen = event["expected_lane_states"][severity.value]
        for stage_id, frozen_lanes in frozen.items():
            begin_ms = stages[stage_id]["begin_seconds"] * 1000
            expected = {
                row.lane_id: row
                for row in expected_lane_states(
                    _baseline(),
                    pair_member=PairMember.EVENT,
                    severity=severity,
                    time_ms=begin_ms,
                )
            }
            for lane_id, state in frozen_lanes.items():
                pure = expected[lane_id]
                assert state["permission_role"] == pure.permission_role.value
                assert float(state["speed_multiplier"]) == (
                    pure.speed_multiplier_numerator
                    / pure.speed_multiplier_denominator
                )
    assert event["closure_semantics"]["lane_speed_multiplier_is_capacity_multiplier"] is False
    assert event["closure_semantics"]["capacity_restoration_fraction"] is None
    assert event["paired_no_event_control"]["setter_calls_allowed"] is False
    assert event["paired_no_event_control"]["mutated_lane_ids"] == []


def test_native_statistic_safety_and_stepwise_traci_sources_are_independent() -> None:
    contract = _contract()
    definitions = contract["hard_gates"]["safety_metric_definitions"]
    assert definitions == {
        "traci_last_step_emergency_stop": {
            "raw_source": "traci.simulation.getEmergencyStoppingVehiclesIDList",
            "observation_frequency": "every_simulation_step",
            "run_value": "maximum_raw_last_step_identifier_count_over_all_steps",
            "raw_identifier_lists_required": True,
            "append_and_flush_before_gate": True,
            "pass_value": 0,
        },
        "native_statistic_output_safety": {
            "raw_source": "closed_and_hashed_statistic-output.xml_safety_element",
            "counter_origin_for_fresh_SUMO_process": 0,
            "strict_nonnegative_integer_attributes": [
                "collisions",
                "emergencyStops",
                "emergencyBraking",
            ],
            "run_values": {
                "native_collisions_delta_from_zero": "parsed_collisions_minus_zero",
                "native_emergency_stops_delta_from_zero": (
                    "parsed_emergencyStops_minus_zero"
                ),
                "native_emergency_braking_delta_from_zero": (
                    "parsed_emergencyBraking_minus_zero"
                ),
            },
            "pass_value_for_each": 0,
            "normal_close_retain_and_hash_before_parse": True,
            "missing_unclosed_unhashed_or_invalid_action": "RUN_HARD_FAILURE",
        },
        "emergency_stop_dual_source_rule": {
            "independent_sources": [
                "TraCI_last_step_identifier_run_maximum",
                "native_final_statistic_emergencyStops",
            ],
            "zero_consistency_requires_both_equal_zero": True,
            "one_source_cannot_substitute_for_the_other": True,
            "nonzero_values_are_not_required_to_be_numerically_equal": True,
        },
        "impossible_source_assumptions_forbidden": [
            "TraCI_stepwise_stats.safety.emergencyBraking_getter",
            "startup_statistic-output_cumulative_baseline_read",
        ],
    }

    outputs = contract["output_contract"]["required_files"]
    assert outputs["traci_emergency_stop_trace_csv"] == {
        "grain": "one_raw_observation_per_simulation_step",
        "keys": ["run_id", "step_index"],
        "fields": [
            "time_seconds",
            "raw_source_name",
            "raw_last_step_emergency_stop_ids",
            "raw_last_step_emergency_stop_count",
            "raw_record_flush_sequence",
            "raw_record_flush_acknowledged",
            "gate_evaluated_after_flush",
            "gate_pass",
        ],
        "raw_source_name": (
            "traci.simulation.getEmergencyStoppingVehiclesIDList"
        ),
        "only_stepwise_emergency_metric": True,
    }
    native_output = outputs["native_statistic_safety_json"]
    assert native_output == {
        "grain": "one_post_close_native_statistic_safety_parse_per_run",
        "source_file": "statistic-output.xml",
        "source_element": "safety",
        "source_xsd_attributes": [
            "collisions",
            "emergencyStops",
            "emergencyBraking",
        ],
        "fresh_SUMO_process_counter_origin": {
            "collisions": 0,
            "emergencyStops": 0,
            "emergencyBraking": 0,
        },
        "required_fields": [
            "statistic_output_closed",
            "statistic_output_sha256",
            "xsd_validation_pass",
            "safety_element_count",
            "raw_collisions",
            "raw_emergencyStops",
            "raw_emergencyBraking",
            "parsed_collisions",
            "parsed_emergencyStops",
            "parsed_emergencyBraking",
            "collisions_delta_from_zero",
            "emergencyStops_delta_from_zero",
            "emergencyBraking_delta_from_zero",
            "traci_max_last_step_emergency_stop_count",
            "dual_source_zero_consistency_pass",
            "gate_pass",
        ],
        "parse_type": "strict_nonnegative_integer",
        "exact_safety_element_count": 1,
        "all_three_final_native_values_must_equal_zero": True,
        "TraCI_last_step_and_native_emergencyStops_are_independent_sources": True,
        "dual_source_consistency_definition": (
            "traci_run_max_last_step_count_equals_zero_and_native_final_"
            "emergencyStops_equals_zero"
        ),
        "numerical_equality_outside_the_zero_pass_case_required": False,
        "missing_unclosed_unhashed_invalid_or_noninteger_action": (
            "RUN_HARD_FAILURE"
        ),
    }

    order = contract["output_contract"]["safety_gate_evaluation_order"]
    assert order == {
        "stepwise_TraCI_emergency_stop": {
            "source": "traci.simulation.getEmergencyStoppingVehiclesIDList",
            "ordered_actions": [
                "capture_raw_last_step_identifier_list",
                "append_raw_identifiers_and_count_to_step_trace",
                "flush_step_trace_and_obtain_acknowledgement",
                "evaluate_zero_gate_only_after_successful_flush",
            ],
            "run_metric": (
                "maximum_raw_last_step_count_over_all_simulation_steps"
            ),
            "pass_value": 0,
            "raw_identifiers_must_be_retained_on_failure": True,
        },
        "final_native_statistic_safety": {
            "source": "closed_statistic-output.xml_safety_element",
            "startup_TraCI_or_file_counter_read": "FORBIDDEN_AND_NOT_AVAILABLE",
            "declared_fresh_process_origin": 0,
            "ordered_actions": [
                "close_SUMO_normally",
                "retain_closed_native_statistic_output",
                "hash_closed_native_statistic_output",
                "validate_XSD_and_exactly_one_safety_element",
                "parse_three_raw_attributes_as_nonnegative_integers",
                "compute_each_final_value_minus_declared_zero_origin",
                "evaluate_three_independent_zero_gates",
                "evaluate_TraCI_native_emergency_stop_dual_source_zero_consistency",
            ],
            "required_zero_attributes": [
                "collisions",
                "emergencyStops",
                "emergencyBraking",
            ],
            "parse_or_close_before_native_file_hash": "FORBIDDEN",
            "missing_unclosed_or_unhashed_file_action": "RUN_HARD_FAILURE",
            "missing_invalid_duplicate_or_noninteger_safety_action": (
                "RUN_HARD_FAILURE"
            ),
            "native_file_and_parse_evidence_must_be_retained_on_failure": True,
        },
        "gate_before_required_raw_flush_or_native_hash_forbidden": True,
        "flush_failure_action": (
            "RUN_HARD_FAILURE_WITH_IN_MEMORY_AND_NATIVE_OUTPUT_RETENTION"
        ),
    }

    raw_xml = (
        b'<statistics><safety collisions="0" emergencyStops="0" '
        b'emergencyBraking="0"/></statistics>'
    )
    receipt = DurableArtifactReceipt(
        artifact_name=STATISTIC_ARTIFACT_NAME,
        byte_count=len(raw_xml),
        sha256=hashlib.sha256(raw_xml).hexdigest(),
        flush_sequence=1,
        acknowledged=True,
        closed=True,
    )
    observation = parse_final_statistic_safety(
        raw_xml,
        durable_receipt=receipt,
    )
    assert PARSER_SCHEMA_VERSION == "1.0.0"
    assert STATISTIC_ARTIFACT_NAME == native_output["source_file"]
    assert tuple(field.name for field in fields(StatisticSafetyObservation)) == (
        "raw_xml_sha256",
        "raw_xml_byte_count",
        "collisions",
        "emergency_stops",
        "emergency_braking",
    )
    assert (
        observation.collisions,
        observation.emergency_stops,
        observation.emergency_braking,
    ) == (0, 0, 0)
    assert observation.raw_xml_sha256 == receipt.sha256
    assert observation.raw_xml_byte_count == receipt.byte_count
    assert len(observation.observation_sha256) == 64
    observation.assert_zero_hard_gates()

    for field_name in ("collisions", "emergency_stops", "emergency_braking"):
        values = {
            "collisions": 0,
            "emergency_stops": 0,
            "emergency_braking": 0,
        }
        values[field_name] = 1
        nonzero = StatisticSafetyObservation(
            raw_xml_sha256=receipt.sha256,
            raw_xml_byte_count=receipt.byte_count,
            **values,
        )
        with pytest.raises(StatisticSafetyError):
            nonzero.assert_zero_hard_gates()

    every_run = contract["hard_gates"]["every_run"]
    assert every_run["traci_last_step_emergency_stop_run_max_count"] == 0
    assert every_run["native_statistic_safety_parse_error_count"] == 0
    assert every_run["native_collisions_delta_from_zero"] == 0
    assert every_run["native_emergency_stops_delta_from_zero"] == 0
    assert every_run["native_emergency_braking_delta_from_zero"] == 0
    assert every_run[
        "emergency_stop_dual_source_zero_consistency_error_count"
    ] == 0

def test_vehicle_ledger_final_limits_match_python_completion_hard_gates() -> None:
    contract = _contract()
    ledger_contract = contract["integer_vehicle_ledger"]
    assert ledger_contract["state_partition_rule"] == (
        "on_network_active_intersection_teleport_buffer_is_empty"
    )
    assert ledger_contract["run_options"] == {
        "time_to_teleport_seconds": -1,
        "hidden_vehicle_vaporization": "FORBIDDEN",
    }
    assert ledger_contract["final_hard_limits"] == {
        "pending_vehicle_count": 0,
        "on_network_active_vehicle_count": 0,
        "teleport_buffer_vehicle_count": 0,
        "registered_vehicle_count": 0,
        "removed_vehicle_count": 0,
        "teleport_start_event_count": 0,
        "teleport_end_event_count": 0,
        "cumulative_unique_teleported_vehicle_count": 0,
    }
    assert contract["hard_gates"]["every_run"][
        "vehicle_ledger_identity_error_count"
    ] == 0
    assert contract["hard_gates"]["campaign_acceptance"][
        "all_final_vehicle_ledger_limits_must_pass"
    ] is True

    signature = inspect.signature(VehicleLedger.assert_completion_hard_gates)
    assert tuple(signature.parameters) == ("self", "expected_step_count")
    assert signature.parameters["expected_step_count"].kind is (
        inspect.Parameter.KEYWORD_ONLY
    )

    clock = SimulationClock(step_length_ms=500)
    empty_step = VehicleStepRecord(
        key=clock.key(0),
        active_before=(),
        teleport_buffer_before=(),
        departed=(),
        arrived=(),
        removed=(),
        active_after=(),
        teleport_buffer_after=(),
    )
    ledger = VehicleLedger(
        clock=clock,
        planned_vehicle_ids=(),
        initial_active=(),
        initial_teleport_buffer=(),
        steps=(empty_step,),
        final_pending=(),
        final_active=(),
        final_teleport_buffer=(),
    )
    ledger.assert_completion_hard_gates(expected_step_count=1)

    required_fields = contract["output_contract"]["required_files"][
        "vehicle_ledger_csv"
    ]["fields"]
    assert required_fields == [
        "time_seconds",
        "planned_vehicle_count",
        "planned_vehicle_ids",
        "pending_after_count",
        "pending_after_ids",
        "on_network_active_before_count",
        "on_network_active_before_ids",
        "teleport_buffer_before_count",
        "teleport_buffer_before_ids",
        "registered_before_count",
        "registered_before_ids",
        "departed_step_count",
        "departed_step_ids",
        "arrived_step_count",
        "arrived_step_ids",
        "removed_step_count",
        "removed_step_ids",
        "teleport_start_count",
        "teleport_start_ids",
        "teleport_end_count",
        "teleport_end_ids",
        "on_network_active_after_count",
        "on_network_active_after_ids",
        "teleport_buffer_after_count",
        "teleport_buffer_after_ids",
        "registered_after_count",
        "registered_after_ids",
        "cumulative_unique_teleported_count",
        "cumulative_unique_teleported_ids",
        "state_partition_pass",
        "registered_identity_pass",
    ]


def test_launch_and_completion_manifests_split_static_and_runtime_evidence() -> None:
    contract = _contract()
    outputs = contract["output_contract"]["required_files"]
    assert outputs["launch_manifest_json"] == {
        "role": "immutable_pre_step_launch_authority",
        "write_timing": (
            "after_option_readback_baseline_and_plan_template_flush_before_first_"
            "simulationStep"
        ),
        "append_and_flush_before_first_simulationStep": True,
        "mutation_after_flush": "FORBIDDEN",
        "dynamic_vehicle_ids_or_runtime_outcomes_allowed": False,
        "keys": [
            "run_id",
            "source_commit",
            "contract_sha256",
            "config_sha256",
            "compiled_network_sha256",
            "route_sha256",
            "environment_sha256",
            "runtime_option_lock_sha256",
            "runtime_option_readback_sha256",
            "prelaunch_traci_trace_record_count",
            "prelaunch_traci_trace_head_sha256",
            "mapping_bundle_sha256",
            "baseline_state_sha256",
            "expected_lane_states_sha256",
            "plan_template_schema",
            "execution_trace_schema",
            "adapter_plan_template_sha256",
            "seed",
            "scenario_pair_id",
            "arm_id",
            "severity_id",
            "started_at_utc",
            "launch_manifest_sha256",
        ],
        "forbidden_keys": [
            "ended_at_utc",
            "exit_code",
            "runtime_vehicle_ids",
            "terminal_state_audit_sha256",
            "adapter_execution_trace_head_sha256",
            "output_file_hashes",
        ],
    }
    assert outputs["completion_manifest_json"] == {
        "role": "post_close_completion_and_failure_evidence",
        "write_timing": (
            "after_native_outputs_close_and_all_available_hashes_are_recorded"
        ),
        "launch_manifest_mutation_allowed": False,
        "required_keys": [
            "run_id",
            "launch_manifest_sha256",
            "ended_at_utc",
            "exit_code",
            "completion_status",
            "execution_trace_schema",
            "adapter_execution_trace_record_count",
            "adapter_execution_trace_head_sha256",
            "terminal_state_audit_sha256_or_null",
            "statistic_output_sha256_or_null",
            "output_file_hashes",
            "hard_gate_summary",
            "completion_manifest_sha256",
        ],
        "completion_status_values": [
            "COMPLETED_PASS",
            "COMPLETED_HARD_FAILURE",
            "PROCESS_ABORTED_WITH_PARTIAL_EVIDENCE",
        ],
        "write_on_failure_when_process_can_write": True,
        "missing_artifact_fields_are_explicit_null_with_reason": True,
        "dynamic_vehicle_ids_allowed": False,
    }
    launch_keys = outputs["launch_manifest_json"]["keys"]
    completion_keys = outputs["completion_manifest_json"]["required_keys"]
    assert launch_keys.count("launch_manifest_sha256") == 1
    assert completion_keys.count("launch_manifest_sha256") == 1
    assert contract["environment_contract"]["campaign_status"] == "NOT_RUN"
    assert contract["campaign_design"]["smoke_75_minute"]["status"] == "NOT_RUN"
    assert contract["campaign_design"]["frozen_structural_campaign"]["status"] == (
        "NOT_RUN"
    )
    assert contract["hard_gates"]["adapter_micro_suite"]["status"] == "NOT_RUN"
    assert contract["domain_scope"]["network_meaning"] == (
        "road_transportation_network_only"
    )

def test_sv01_through_sv13_are_exactly_frozen_and_not_run() -> None:
    suite = _contract()["hard_gates"]["adapter_micro_suite"]
    expected_tests = [
        {
            "test_id": "SV01",
            "name": "permission_and_speed_baseline_roundtrip",
            "hard_assertion": (
                "permission_is_restored_only_at_2400_speed_is_restored_at_3000_and_both "
                "read_back_exactly_equal_baseline"
            ),
        },
        {
            "test_id": "SV02",
            "name": "partial_incumbent_native_clearance_on_u_c_1",
            "hard_assertion": (
                "identity_preserved_no_forced_mutation_and_single_vehicle_clears"
            ),
        },
        {
            "test_id": "SV03",
            "name": "full_incumbent_native_clearance_each_lane",
            "hard_assertion": (
                "one_vehicle_per_run_clears_u_c_0_and_u_c_1_without_removal"
            ),
        },
        {
            "test_id": "SV04",
            "name": "exact_via_lane_one_shot_grandfathering",
            "hard_assertion": (
                "exact_via_vehicle_may_enter_mapped_lane_once_and_cannot_reenter_after_exit"
            ),
        },
        {
            "test_id": "SV05",
            "name": "partial_upstream_entry_block",
            "hard_assertion": (
                "unauthorized_passenger_never_enters_u_c_1_before_2400"
            ),
        },
        {
            "test_id": "SV06",
            "name": "full_upstream_entry_block",
            "hard_assertion": (
                "unauthorized_passenger_never_enters_either_u_c_lane_before_2400"
            ),
        },
        {
            "test_id": "SV07",
            "name": "fixed_route_departure_during_closure",
            "hard_assertion": (
                "no_auto_reroute_removal_rejection_or_ignored_route_error"
            ),
        },
        {
            "test_id": "SV08",
            "name": "exact_recovery_and_terminal_readback",
            "hard_assertion": (
                "2400_restores_permission_and_updates_once_2550_2700_are_speed_only_3000 "
                "is_setMaxSpeed_only_and_4500_is_getter_only"
            ),
        },
        {
            "test_id": "SV09",
            "name": "wait_then_reopen_at_E25",
            "hard_assertion": (
                "entry_occurs_only_after_reopen_and_lane_speed_equals_E25_state"
            ),
        },
        {
            "test_id": "SV10",
            "name": "latent_no_event_adapter_noop",
            "hard_assertion": (
                "no_setter_calls_and_traffic_outputs_equal_adapter_absent_reference"
            ),
        },
        {
            "test_id": "SV11",
            "name": "exact_onset_boundary_classification",
            "hard_assertion": (
                "exact_connection_via_ids_classify_commitment_without_colon_prefix_heuristics"
            ),
        },
        {
            "test_id": "SV12",
            "name": "netconvert_movement_reachability_truth_table",
            "hard_assertion": (
                "u_c_1_is_ST_chain_u_c_0_is_MERGE_DIV_and_severities_match"
            ),
        },
        {
            "test_id": "SV13",
            "name": "native_statistic_safety_parse_and_metric_independence",
            "hard_assertion": (
                "empty_and_controlled_emergency_deceleration_microcases_verify_"
                "post_close_hash_first strict_three_attribute_parsing_and_"
                "independence_from_TraCI_last_step_identifiers"
            ),
        },
    ]
    assert suite == {
        "status": "NOT_RUN",
        "execution_environments": [
            "local_SUMO_1.25.0_development_reference",
            "frozen_remote_campaign_environment",
        ],
        "pass_rule": "SV01_through_SV13_all_pass_in_each_environment",
        "research_outcome_access_during_suite": False,
        "required_tests": expected_tests,
    }
    assert [row["test_id"] for row in expected_tests] == [
        f"SV{index:02d}" for index in range(1, 14)
    ]


def test_campaign_factorials_have_exact_pair_counts_and_no_inference_role() -> None:
    campaign = _contract()["campaign_design"]
    smoke = campaign["smoke_75_minute"]
    frozen = campaign["frozen_structural_campaign"]

    assert smoke["status"] == frozen["status"] == "NOT_RUN"
    assert 2 * 3 * 2 == smoke["scenario_pair_count"] == 12
    assert smoke["sumo_run_count"] == 24
    assert 2 * 3 * 2 * 2 * 5 == frozen["scenario_pair_count"] == 120
    assert frozen["sumo_run_count"] == 240

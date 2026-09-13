from __future__ import annotations

import importlib.util
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from cascade_pinn.sumo import recirculation_metering_pilot_v01 as pilot


ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = (
    ROOT
    / "configs"
    / "physics"
    / "m_core_recirculation_sumo_identity_metering_v0.1.json"
)
RUNNER_PATH = (
    ROOT / "scripts" / "sumo" / "run_m_core_recirculation_metering_pilot_v01.py"
)
SPEC = importlib.util.spec_from_file_location("recirculation_metering_runner", RUNNER_PATH)
assert SPEC is not None and SPEC.loader is not None
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def test_config_matches_fixed_executable_design() -> None:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    assert config["design_id"] == pilot.DESIGN_ID
    assert config["case_matrix"]["planned_case_count"] == len(pilot.case_matrix()) == 8
    assert config["simulation"]["step_seconds"] == pilot.STEP_SECONDS
    assert config["fixed_network_and_demand"]["source_vehicle_count"] == 150
    assert config["fixed_network_and_demand"]["source_headway_seconds"] == 8.0
    assert config["simulation"]["saved_state_branching_allowed"] is False
    assert config["common_pre_event_state"]["hash_or_fingerprint_required"] is False
    assert config["meter_program"]["commanded_red_steps"] == 700
    assert config["meter_program"]["recovery_green_seconds_by_successive_cycle"] == list(
        pilot.METER_RECOVERY_GREEN_SECONDS
    )
    assert "-9.0 m/s^2" in config["policy_harms_not_exclusions"][
        "emergency_braking_definition"
    ]
    runner_source = RUNNER_PATH.read_text(encoding="utf-8")
    assert "getEmergencyStoppingVehiclesIDList" not in runner_source
    assert "EMERGENCY_DECELERATION_MPS2" in runner_source


def test_vehicle_population_and_assets_are_arm_invariant() -> None:
    plans = pilot.build_vehicle_plans()
    assert len(plans) == 150
    assert [plan.vehicle_id for plan in plans] == [
        f"source_{index:04d}" for index in range(1, 151)
    ]
    assert plans[0].depart_seconds == 0.0
    assert plans[-1].depart_seconds == 1192.0
    assert all(plan.edge_ids[:2] == ("SOURCE_HOLD", "SOURCE_RELEASE") for plan in plans)
    assert sum(plan.recirculation_count for plan in plans[:64]) == 64

    for geometry in pilot.ApproachGeometry:
        assets = [
            pilot.plain_xml_assets(pilot.PilotCase(geometry, arm))
            for arm in pilot.StudyArm
        ]
        assert all(candidate == assets[0] for candidate in assets[1:])
        routes = ET.fromstring(assets[0]["routes.rou.xml"])
        vehicles = [row for row in routes if row.tag == "vehicle"]
        assert len(vehicles) == 150
        assert {row.attrib["id"] for row in vehicles} == {
            f"source_{index:04d}" for index in range(1, 151)
        }
        assert all("departPos" not in row.attrib for row in vehicles)


def test_assets_fix_meter_storage_and_signal_movements() -> None:
    case = pilot.PilotCase(
        pilot.ApproachGeometry.SEPARATE_LANES,
        pilot.StudyArm.NO_EVENT_NO_METER,
    )
    assets = pilot.plain_xml_assets(case)
    nodes = ET.fromstring(assets["nodes.nod.xml"])
    node_types = {row.attrib["id"]: row.attrib["type"] for row in nodes}
    assert node_types["A"] == node_types["B"] == "priority"
    assert node_types[pilot.C_TLS_ID] == "traffic_light"
    assert node_types[pilot.SOURCE_METER_TLS_ID] == "traffic_light"
    assert node_types[pilot.RETURN_METER_TLS_ID] == "traffic_light"

    edges = ET.fromstring(assets["edges.edg.xml"])
    lengths = {row.attrib["id"]: float(row.attrib["length"]) for row in edges}
    assert lengths["SOURCE_HOLD"] == 80.0
    assert lengths["SOURCE_RELEASE"] == 20.0
    assert lengths["RETURN_OUT"] + lengths["RETURN_HOLD"] == 80.0
    assert lengths["RETURN_RELEASE"] == 20.0

    connections = ET.fromstring(assets["connections.con.xml"])
    controlled = {
        (row.attrib["from"], row.attrib["to"]): (
            row.attrib.get("tl"),
            row.attrib.get("linkIndex"),
            row.attrib["fromLane"],
        )
        for row in connections
        if "tl" in row.attrib
    }
    assert controlled[("SOURCE_HOLD", "SOURCE_RELEASE")][:2] == (
        pilot.SOURCE_METER_TLS_ID,
        "0",
    )
    assert controlled[("RETURN_HOLD", "RETURN_RELEASE")][:2] == (
        pilot.RETURN_METER_TLS_ID,
        "0",
    )
    assert controlled[("DOWNSTREAM", "RETURN_OUT")] == (pilot.C_TLS_ID, "0", "0")
    assert controlled[("DOWNSTREAM", "PRIMARY_SHARED")][0::2] == (
        pilot.C_TLS_ID,
        "1",
    )
    assert controlled[("DOWNSTREAM", "PRIMARY_DEDICATED")][0::2] == (
        pilot.C_TLS_ID,
        "1",
    )
    assert {
        controlled[("DOWNSTREAM", "PRIMARY_SHARED")][1],
        controlled[("DOWNSTREAM", "PRIMARY_DEDICATED")][1],
    } == {"1", "2"}
    assert runner._expected_controlled_links(
        pilot.ApproachGeometry.SEPARATE_LANES
    )[pilot.C_TLS_ID] == (
        (("DOWNSTREAM_0", "RETURN_OUT_0"),),
        (("DOWNSTREAM_1", "PRIMARY_DEDICATED_0"),),
        (("DOWNSTREAM_1", "PRIMARY_SHARED_0"),),
    )


def test_equal_action_meter_clock_has_exact_700_red_steps() -> None:
    times = [index * pilot.STEP_SECONDS for index in range(6000)]
    return_states = [
        pilot.meter_signal_states(time_seconds, pilot.StudyArm.EVENT_RETURN_METER)
        for time_seconds in times
    ]
    source_states = [
        pilot.meter_signal_states(time_seconds, pilot.StudyArm.EVENT_SOURCE_METER)
        for time_seconds in times
    ]
    assert sum(row.return_state == "r" for row in return_states) == 700
    assert sum(row.source_state == "r" for row in source_states) == 700
    assert all(row.source_state == "G" for row in return_states)
    assert all(row.return_state == "G" for row in source_states)
    assert pilot.meter_signal_states(
        599.8, pilot.StudyArm.EVENT_RETURN_METER
    ).return_state == "G"
    assert pilot.meter_signal_states(
        603.0, pilot.StudyArm.EVENT_RETURN_METER
    ).return_state == "r"
    assert pilot.meter_signal_states(
        840.0, pilot.StudyArm.EVENT_RETURN_METER
    ).return_state == "G"


def test_event_clock_and_strict_cascade_order() -> None:
    assert pilot.primary_exit_service_state(
        599.8, pilot.StudyArm.EVENT_NO_METER
    ).red_yellow_green_state == "GGG"
    assert pilot.primary_exit_service_state(
        602.0, pilot.StudyArm.EVENT_NO_METER
    ).red_yellow_green_state == "Grr"
    assert pilot.primary_exit_service_state(
        602.0, pilot.StudyArm.NO_EVENT_NO_METER
    ).red_yellow_green_state == "GGG"
    assert pilot.primary_exit_service_state(
        840.0, pilot.StudyArm.EVENT_NO_METER
    ).red_yellow_green_state == "GGG"

    b_flags = [False] * 10 + [True] * 25 + [False] * 20
    a_flags = [False] * 20 + [True] * 25 + [False] * 10
    cascade = pilot.classify_cascade(b_flags, a_flags)
    assert cascade.label == "K2"
    assert cascade.cascade_depth == 2
    assert cascade.first_b_start_seconds == pytest.approx(602.0)
    assert cascade.first_a_start_seconds == pytest.approx(604.0)
    assert pilot.classify_cascade(a_flags, b_flags).cascade_depth is None


def test_prefix_comparison_is_direct_and_fail_closed() -> None:
    reference = {
        "simulation_time": 600.0,
        "active_vehicle_ids": ["source_0001"],
        "vehicle_states": [{"vehicle_id": "source_0001", "speed": 5.0}],
    }
    equal = runner._compare_prefix_states(reference, dict(reference))
    assert equal == {
        "equal": True,
        "comparison_method": "DIRECT_STRUCTURED_EQUALITY",
        "mismatched_top_level_fields": [],
    }
    changed = dict(reference)
    changed["vehicle_states"] = [{"vehicle_id": "source_0001", "speed": 4.8}]
    mismatch = runner._compare_prefix_states(reference, changed)
    assert mismatch["equal"] is False
    assert mismatch["mismatched_top_level_fields"] == ["vehicle_states"]


def _case_summary(
    *,
    label: str,
    depth: int,
    time_960: float,
    time_1200: float,
    terminal_1200: int,
    exposure: bool = True,
    target_queue: bool = False,
    harms: list[str] | None = None,
) -> dict[str, object]:
    return {
        "status": "SUCCESS",
        "technically_valid": True,
        "prefix_comparison": {"equal": True},
        "classification": {"label": label, "cascade_depth": depth},
        "C_stopped_exposure_passed": exposure,
        "target_red_queue_persistent": target_queue,
        "policy_harms": list(harms or []),
        "endpoint_metrics": [
            {
                "end_time_seconds": 960.0,
                "total_system_vehicle_time_seconds": time_960,
            },
            {
                "end_time_seconds": 1200.0,
                "total_system_vehicle_time_seconds": time_1200,
            },
        ],
        "terminal_counts": {
            "960": {"system": terminal_1200},
            "1200": {"system": terminal_1200},
        },
    }


def test_phase_one_and_strict_support_follow_registered_conditions_only() -> None:
    no_event = _case_summary(
        label="K0", depth=0, time_960=100.0, time_1200=200.0, terminal_1200=2
    )
    event_open = _case_summary(
        label="K2", depth=2, time_960=160.0, time_1200=300.0, terminal_1200=8
    )
    phase = runner._phase_one_assessment(no_event, event_open)
    assert phase["status"] == "PASS"
    assert phase["metered_arms_authorized"] is True

    return_meter = _case_summary(
        label="K0",
        depth=0,
        time_960=120.0,
        time_1200=230.0,
        terminal_1200=4,
        target_queue=True,
    )
    # Source-meter K is deliberately K0: it is not an extra registered support
    # requirement.  Only return depth <= source depth is required.
    source_meter = _case_summary(
        label="K0",
        depth=0,
        time_960=140.0,
        time_1200=260.0,
        terminal_1200=5,
        target_queue=True,
    )
    support = runner._strict_return_support(event_open, return_meter, source_meter)
    assert support["status"] == "SUPPORTED"
    assert support["supported"] is True
    assert "source_meter_is_K2" not in support["checks"]

    harmed = dict(return_meter)
    harmed["policy_harms"] = ["return_meter_queue_propagates_to_C"]
    assert runner._strict_return_support(event_open, harmed, source_meter)[
        "supported"
    ] is False

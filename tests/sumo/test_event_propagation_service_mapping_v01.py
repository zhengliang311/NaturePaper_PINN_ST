from __future__ import annotations

import ast
import importlib.util
import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path

from cascade_pinn.sumo import event_propagation_service_mapping_v01 as mapping


ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = (
    ROOT
    / "configs"
    / "physics"
    / "m_core_event_propagation_sumo_service_mapping_v0.1.json"
)
RUNNER_PATH = (
    ROOT
    / "scripts"
    / "sumo"
    / "run_m_core_event_propagation_service_mapping_v01.py"
)
SPEC = importlib.util.spec_from_file_location("service_mapping_runner", RUNNER_PATH)
assert SPEC is not None and SPEC.loader is not None
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def test_config_and_execution_grid_are_aligned() -> None:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    assert config["design_id"] == mapping.DESIGN_ID
    assert config["execution_location"] == "GPU2_SUMO_1_25_SERVER_ONLY"
    assert len(mapping.mapping_points()) == 51
    assert mapping.GREEN_DURATIONS_SECONDS == tuple(
        round(index * 0.2, 10) for index in range(51)
    )
    assert config["signal_grid"]["planned_point_count"] == 51
    assert config["observation"]["observation_cycles"] == 120
    assert config["target_mapping"]["recovery_cycle_count"] == 8
    assert config["target_mapping"]["platform_cycle_count"] == 8
    runner._validate_config(config)


def test_capacity_stream_is_all_primary_and_phi_only_changes_targets() -> None:
    movements = mapping.planned_movements()
    assert len(movements) == mapping.SOURCE_VEHICLE_COUNT == 6400
    assert movements == ("PRIMARY",) * 6400
    assert mapping.primary_target_rate(0.5, 0.3) == 0.5 * mapping.primary_target_rate(
        0.0, 0.3
    )


def test_plain_xml_has_one_shared_lane_and_existing_vehicle_parameters() -> None:
    assets = mapping.plain_xml_assets()
    edges = ET.fromstring(assets["edges.edg.xml"])
    approach = next(row for row in edges if row.attrib["id"] == "APPROACH")
    assert approach.attrib["numLanes"] == "1"
    assert approach.attrib["speed"] == "5.0"

    connections = ET.fromstring(assets["connections.con.xml"])
    assert [
        (
            row.attrib["from"],
            row.attrib["to"],
            row.attrib["fromLane"],
            row.attrib["linkIndex"],
        )
        for row in connections
    ] == [
        ("APPROACH", "PRIMARY_EXIT", "0", "0"),
        ("APPROACH", "RETURN_EXIT", "0", "1"),
    ]

    routes = ET.fromstring(assets["routes.rou.xml"])
    vehicle_type = next(row for row in routes if row.tag == "vType")
    assert vehicle_type.attrib["length"] == "5.0"
    assert vehicle_type.attrib["minGap"] == "7.0"
    assert vehicle_type.attrib["tau"] == "0.6"
    assert vehicle_type.attrib["sigma"] == "0.0"
    vehicles = [row for row in routes if row.tag == "vehicle"]
    assert len(vehicles) == 6400
    assert {row.attrib["route"] for row in vehicles} == {"primary_route"}
    assert all(row.attrib["departLane"] == "best" for row in vehicles)
    assert all(row.attrib["departSpeed"] == "max" for row in vehicles)


def test_signal_clock_and_ctm_scaled_targets_are_exact() -> None:
    assert mapping.signal_state(99.8, 10.0) == "rG"
    assert mapping.signal_state(100.0, 3.0) == "GG"
    assert mapping.signal_state(102.8, 3.0) == "GG"
    assert mapping.signal_state(103.0, 3.0) == "rG"
    assert mapping.signal_state(109.8, 3.0) == "rG"
    assert mapping.signal_state(110.0, 3.0) == "GG"

    assert mapping.primary_target_rate(0.0, 0.3) == 0.125
    assert mapping.primary_target_rate(0.0, 0.4) == 1.0 / 6.0
    assert mapping.primary_target_rate(0.5, 0.3) == 0.0625
    assert mapping.primary_target_rate(0.5, 0.4) == 1.0 / 12.0


def _synthetic_complete_grid() -> list[dict[str, object]]:
    anchors = (
        (0.0, 0.0),
        (1.6, 0.03125),
        (2.0, 1.0 / 24.0),
        (3.0, 0.0625),
        (4.0, 1.0 / 12.0),
        (6.0, 0.125),
        (8.0, 1.0 / 6.0),
        (10.0, 0.21),
    )

    def rate_at(green: float) -> float:
        for (low_green, low_rate), (high_green, high_rate) in zip(
            anchors, anchors[1:], strict=True
        ):
            if low_green <= green <= high_green:
                fraction = (green - low_green) / (high_green - low_green)
                return low_rate + fraction * (high_rate - low_rate)
        raise AssertionError("green is outside synthetic anchors")

    rows: list[dict[str, object]] = []
    for point in mapping.mapping_points():
        primary_crossings = round(rate_at(point.primary_green_seconds) * 1200)
        rows.append(
            {
                "point_id": point.point_id,
                "primary_green_seconds": point.primary_green_seconds,
                "primary_crossings": primary_crossings,
                "primary_rate_veh_per_s": primary_crossings / 1200.0,
                "technically_valid": True,
            }
        )
    return rows


def test_selection_requires_baseline_half_recovery_and_deficit_area() -> None:
    decision = mapping.select_service_programs(
        _synthetic_complete_grid(),
        absolute_rate_tolerance_veh_per_s=1.0 / 1200.0,
        relative_rate_tolerance=0.01,
        cumulative_deficit_absolute_tolerance_vehicles=0.5,
        cumulative_deficit_relative_tolerance=0.05,
    )
    assert decision["status"] == "CHARACTERIZED"
    assert decision["authorizes_event_propagation_matrix"] is False
    assert len(decision["service_programs"]) == 4
    assert len(decision["required_direct_sequence_validations"]) == 8
    for programme in decision["service_programs"]:
        assert (
            programme["baseline_schedule"]["predicted_rate_veh_per_s"]
            >= programme["nominal_baseline_rate_veh_per_s"]
        )
        assert programme["half_service_schedule"]["target_rate_veh_per_s"] == (
            0.5 * programme["nominal_baseline_rate_veh_per_s"]
        )
        assert set(programme["event_programmes"]) == {"PARTIAL", "FULL"}
        for event in programme["event_programmes"].values():
            recovery = event["recovery_cycles"]
            assert len(recovery) == 8
            expected = [
                event["minimum_service_ratio"]
                + (1.0 - event["minimum_service_ratio"]) * ((index + 0.5) / 8)
                for index in range(8)
            ]
            assert [row["midpoint_service_ratio"] for row in recovery] == expected
            assert [row["green_seconds"] for row in recovery] == sorted(
                row["green_seconds"] for row in recovery
            )
            assert math.isclose(
                event["predicted_cumulative_deficit_error_vehicles"],
                event["predicted_cumulative_deficit_vehicles"]
                - event["nominal_cumulative_deficit_vehicles"],
                abs_tol=1e-12,
            )


def test_selection_fails_closed_on_missing_invalid_or_unavailable_data() -> None:
    complete = _synthetic_complete_grid()
    common = {
        "absolute_rate_tolerance_veh_per_s": 1.0 / 1200.0,
        "relative_rate_tolerance": 0.01,
        "cumulative_deficit_absolute_tolerance_vehicles": 0.5,
        "cumulative_deficit_relative_tolerance": 0.05,
    }
    assert mapping.select_service_programs(complete[:-1], **common)["reason"] == (
        "INCOMPLETE_OBSERVATION_GRID"
    )

    invalid_unused = [dict(row) for row in complete]
    invalid_unused[-1]["technically_valid"] = False
    unused_decision = mapping.select_service_programs(invalid_unused, **common)
    assert unused_decision["status"] == "CHARACTERIZED"
    assert unused_decision["unused_technically_invalid_point_ids"] == ["g50"]

    no_service = [dict(row) for row in complete]
    for row in no_service:
        row["primary_crossings"] = 0
        row["primary_rate_veh_per_s"] = 0.0
    assert mapping.select_service_programs(no_service, **common)["reason"] == (
        "BASELINE_CAPACITY_TARGET_UNAVAILABLE"
    )

    below_highest_target = [dict(row) for row in complete]
    for row in below_highest_target:
        rate = min(float(row["primary_rate_veh_per_s"]), 199.0 / 1200.0)
        row["primary_rate_veh_per_s"] = rate
        row["primary_crossings"] = round(rate * 1200)
    assert mapping.select_service_programs(
        below_highest_target, **common
    )["reason"] == "BASELINE_CAPACITY_TARGET_UNAVAILABLE"


def test_baseline_never_selects_below_target_and_can_interleave_adjacent_greens() -> None:
    candidates = [
        {
            "point_id": "low",
            "primary_green_seconds": 4.0,
            "primary_rate_veh_per_s": 0.095,
        },
        {
            "point_id": "high",
            "primary_green_seconds": 4.2,
            "primary_rate_veh_per_s": 0.105,
        },
    ]
    schedule = mapping._target_schedule(
        candidates,
        target_rate=0.1,
        tolerance=0.001,
        require_at_or_above=True,
    )
    assert schedule is not None
    assert schedule["selection"] == "EIGHT_CYCLE_ADJACENT_GREEN_INTERLEAVE"
    assert schedule["predicted_rate_veh_per_s"] >= 0.1
    assert schedule["requires_additional_direct_rate_validation"] is True


def test_compound_baseline_is_listed_for_direct_server_rate_validation() -> None:
    rows = _synthetic_complete_grid()
    row = next(candidate for candidate in rows if candidate["point_id"] == "g30")
    row["primary_crossings"] = 149
    row["primary_rate_veh_per_s"] = 149.0 / 1200.0
    decision = mapping.select_service_programs(
        rows,
        absolute_rate_tolerance_veh_per_s=1.0 / 1200.0,
        relative_rate_tolerance=0.01,
        cumulative_deficit_absolute_tolerance_vehicles=0.5,
        cumulative_deficit_relative_tolerance=0.05,
    )
    assert decision["status"] == "CHARACTERIZED"
    validation = next(
        row
        for row in decision["required_direct_sequence_validations"]
        if row["validation_id"] == "phi000_delta30_baseline"
    )
    assert validation["kind"].startswith("DIRECT_SATURATED_120_CYCLE")
    assert validation["realized_rate_must_be_at_or_above_target"] is True


def test_runner_is_server_bound_and_has_no_trajectory_outputs() -> None:
    tree = ast.parse(RUNNER_PATH.read_text(encoding="utf-8"))
    module_imports = {
        alias.name
        for node in tree.body
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    assert "traci" not in module_imports
    source = RUNNER_PATH.read_text(encoding="utf-8")
    assert "simulationStep" in source
    assert "GPU2_SUMO_1_25_SERVER_ONLY" in CONFIG_PATH.read_text(encoding="utf-8")
    for suffix in (".csv", ".npz", ".npy", ".ckpt", "trace.jsonl"):
        assert suffix not in source
    assert runner._due_vehicle_count(0.0) == 1
    assert runner._due_vehicle_count(99.8) == 500
    assert runner._due_vehicle_count(1280.0) == 6400


def test_server_sumo_125_banner_is_accepted() -> None:
    assert runner._reports_sumo_125(
        {
            "return_code": 0,
            "first_line": "Eclipse SUMO sumo 1.25.0",
        }
    )
    assert runner._reports_sumo_125(
        {
            "return_code": 0,
            "first_line": "Eclipse SUMO netconvert 1.25.0",
        }
    )
    assert not runner._reports_sumo_125(
        {
            "return_code": 0,
            "first_line": "Eclipse SUMO sumo 1.24.0",
        }
    )

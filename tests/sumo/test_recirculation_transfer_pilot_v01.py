from __future__ import annotations

import importlib.util
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from cascade_pinn.sumo import recirculation_transfer_pilot_v01 as pilot


ROOT = Path(__file__).resolve().parents[2]
RUNNER_PATH = (
    ROOT / "scripts" / "sumo" / "run_m_core_recirculation_sumo_transfer_pilot_v01.py"
)
SPEC = importlib.util.spec_from_file_location("recirculation_transfer_runner", RUNNER_PATH)
assert SPEC is not None and SPEC.loader is not None
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def test_baseline_recalibration_config_matches_executable_design() -> None:
    config = json.loads(
        (
            ROOT
            / "configs"
            / "physics"
            / "m_core_recirculation_sumo_transfer_baseline_v0.2.json"
        ).read_text(encoding="utf-8")
    )
    assert config["design_id"] == pilot.DESIGN_ID
    assert config["case_matrix"]["planned_case_count"] == len(
        runner._baseline_cases()
    )
    assert config["demand"]["source_headway_seconds"] == pilot.SOURCE_HEADWAY_SECONDS
    assert config["demand"]["source_vehicle_count"] == 150
    assert config["demand"]["cut_total_planned_vehicle_count_including_future_feeds"] == 297
    assert config["simulation"]["planned_total_steps"] == 24000
    assert config["baseline_acceptance"]["timeseries_bin_seconds"] == runner.BASELINE_BIN_SECONDS
    assert config["execution_stop"]["disturbed_cases_enabled"] is False


def test_fixed_case_matrix_and_loop_block() -> None:
    matrix = pilot.case_matrix()
    assert len(matrix) == 8
    assert len({case.case_id for case in matrix}) == 8
    assert sum(case.event_arm is pilot.EventArm.NO_EVENT for case in matrix) == 4
    counts = pilot.loop_counts_for_block()
    assert len(counts) == 64
    assert sum(counts) == 64
    assert counts[63] == 7
    assert counts[:8] == (0, 1, 0, 2, 0, 1, 0, 3)


def test_vehicle_plans_cover_full_source_horizon_and_cut_unfolding() -> None:
    on = pilot.build_vehicle_plans(pilot.Topology.ON)
    cut = pilot.build_vehicle_plans(pilot.Topology.CUT)
    on_sources = [plan for plan in on if plan.source_edge_id == "SOURCE"]
    cut_sources = [plan for plan in cut if plan.source_edge_id == "SOURCE"]
    feeds = [plan for plan in cut if plan.source_edge_id == "RETURN_IN"]
    assert len(on_sources) == len(cut_sources) == 150
    assert on_sources[0].depart_seconds == 0.0
    assert max(plan.depart_seconds for plan in on_sources) == pytest.approx(1192.0)
    assert all(plan.depart_seconds < 1200.0 for plan in on_sources)
    assert len(feeds) == sum(plan.recirculation_count for plan in cut_sources)
    assert len(feeds) == 147
    assert len(cut) == 297
    assert any(plan.depart_seconds >= 1200.0 for plan in feeds)
    assert not pilot.is_pending_vehicle(1250.0, 1200.0, inserted=False)
    assert pilot.is_pending_vehicle(100.0, 100.0, inserted=False)
    assert not pilot.is_pending_vehicle(100.0, 101.0, inserted=True)


def test_cut_feed_clock_and_route_correspondence() -> None:
    plans = pilot.build_vehicle_plans(pilot.Topology.CUT)
    source_two = next(plan for plan in plans if plan.vehicle_id == "source_0002")
    feed = next(plan for plan in plans if plan.vehicle_id == "feed_0002_01")
    assert source_two.recirculation_count == 1
    assert feed.depart_seconds == pytest.approx(source_two.depart_seconds + 70.0)
    assert source_two.edge_ids[-1] == "RETURN_OUT"
    assert feed.edge_ids[0] == "RETURN_IN"
    assert feed.edge_ids[-1] == source_two.final_exit


def test_assets_fix_junction_control_lane_geometry_and_tls_indices() -> None:
    separate = pilot.PilotCase(
        pilot.Topology.ON,
        pilot.ApproachGeometry.SEPARATE_LANES,
        pilot.EventArm.NO_EVENT,
    )
    shared = pilot.PilotCase(
        pilot.Topology.CUT,
        pilot.ApproachGeometry.SHARED_APPROACH,
        pilot.EventArm.EVENT,
    )
    separate_assets = pilot.plain_xml_assets(separate)
    shared_assets = pilot.plain_xml_assets(shared)
    assert set(separate_assets) == {
        "nodes.nod.xml",
        "edges.edg.xml",
        "connections.con.xml",
        "tls.tll.xml",
        "routes.rou.xml",
        "pilot.sumocfg",
    }
    nodes = ET.fromstring(separate_assets["nodes.nod.xml"])
    types = {node.attrib["id"]: node.attrib["type"] for node in nodes}
    assert types["A"] == types["B"] == "priority"
    assert types["C"] == "traffic_light"

    def c_connections(xml: str) -> dict[str, tuple[str, str]]:
        root = ET.fromstring(xml)
        return {
            row.attrib["to"]: (row.attrib["fromLane"], row.attrib["linkIndex"])
            for row in root
            if row.attrib.get("from") == "DOWNSTREAM"
        }

    assert c_connections(separate_assets["connections.con.xml"]) == {
        "RETURN_OUT": ("0", "0"),
        "PRIMARY_SHARED": ("1", "1"),
        "PRIMARY_DEDICATED": ("1", "2"),
    }
    assert c_connections(shared_assets["connections.con.xml"]) == {
        "RETURN_OUT": ("0", "0"),
        "PRIMARY_SHARED": ("0", "1"),
        "PRIMARY_DEDICATED": ("1", "2"),
    }


def test_service_clock_affects_both_primary_movements_only() -> None:
    assert pilot.primary_exit_service_state(599.8, pilot.EventArm.EVENT).red_yellow_green_state == "GGG"
    assert pilot.primary_exit_service_state(600.0, pilot.EventArm.EVENT).red_yellow_green_state == "GGG"
    closed = pilot.primary_exit_service_state(602.0, pilot.EventArm.EVENT)
    assert closed.target_fraction == pytest.approx(0.2)
    assert closed.red_yellow_green_state == "Grr"
    assert not closed.primary_exit_open
    assert pilot.primary_exit_service_state(720.0, pilot.EventArm.EVENT).red_yellow_green_state == "GGG"
    assert pilot.primary_exit_service_state(602.0, pilot.EventArm.NO_EVENT).red_yellow_green_state == "GGG"


def _baseline_summary(
    topology: pilot.Topology,
    geometry: pilot.ApproachGeometry,
    *,
    mean_pending: float,
) -> dict[str, object]:
    bins = [
        {
            "start_seconds": 400.0 + 40.0 * index,
            "end_seconds": 440.0 + 40.0 * index,
            "mean_active": 20.0,
            "mean_scheduled_due_pending": mean_pending,
            "mean_occupancy": {"UPSTREAM": 0.2, "DOWNSTREAM": 0.2},
            "entry_flows": {name: 5 for name in runner.FLOW_EDGES},
        }
        for index in range(5)
    ]
    return {
        "case": {
            "topology": topology.value,
            "approach_geometry": geometry.value,
            "event_arm": pilot.EventArm.NO_EVENT.value,
        },
        "classification": {"cascade_depth": 0},
        "integrity_passed": True,
        "external_lane_storage_m": 800.0,
        "baseline_bins": bins,
    }


def test_baseline_assessment_requires_low_pending_on_each_topology() -> None:
    acceptable = [
        _baseline_summary(topology, geometry, mean_pending=0.2)
        for topology in pilot.Topology
        for geometry in pilot.ApproachGeometry
    ]
    assert runner._baseline_assessment(acceptable)["status"] == "PASS"

    excessive_but_equal = [
        _baseline_summary(topology, geometry, mean_pending=0.3)
        for topology in pilot.Topology
        for geometry in pilot.ApproachGeometry
    ]
    assessment = runner._baseline_assessment(excessive_but_equal)
    assert assessment["status"] == "FAIL"
    assert assessment["baseline_bin_seconds"] == 40.0
    assert all(
        not comparison["component_checks"]["on_mean_due_pending_le_0.25"]
        for comparison in assessment["comparisons"]
    )


def test_runner_execution_matrix_contains_only_four_no_event_cases() -> None:
    cases = runner._baseline_cases()
    assert len(cases) == 4
    assert all(case.event_arm is pilot.EventArm.NO_EVENT for case in cases)


def test_persistent_classification_requires_strict_b_then_a() -> None:
    b = [False] * 10 + [True] * 25 + [False] * 20
    a = [False] * 20 + [True] * 25 + [False] * 10
    classified = pilot.classify_cascade(b, a)
    assert classified.label == "K2"
    assert classified.cascade_depth == 2
    assert classified.first_b_start_seconds == pytest.approx(602.0)
    assert classified.first_a_start_seconds == pytest.approx(604.0)
    too_short = pilot.classify_cascade([True] * 24, [False] * 24)
    assert too_short.label == "K0"
    reverse = pilot.classify_cascade(a, b)
    assert reverse.cascade_depth is None
    assert reverse.label == "UNORDERED_A_BEFORE_B"


def _outcome(
    topology: pilot.Topology,
    geometry: pilot.ApproachGeometry,
    event: pilot.EventArm,
    depth: int,
    primary_total: float,
    tail_total: float,
    primary_terminal: int,
    tail_terminal: int,
) -> pilot.PilotOutcome:
    classification = pilot.CascadeClassification(
        label=f"K{depth}",
        cascade_depth=depth,
        activation_order=() if depth == 0 else (("B",) if depth == 1 else ("B", "A")),
        b_intervals=(),
        a_intervals=(),
        first_b_start_seconds=None,
        first_a_start_seconds=None,
    )
    return pilot.PilotOutcome(
        case=pilot.PilotCase(topology, geometry, event),
        classification=classification,
        endpoint_metrics=(
            pilot.EndpointMetrics(960.0, primary_total, 0.0, primary_terminal),
            pilot.EndpointMetrics(1200.0, tail_total, 0.0, tail_terminal),
        ),
    )


def test_fixed_difference_in_differences_disposition() -> None:
    outcomes = []
    for geometry in pilot.ApproachGeometry:
        for topology in pilot.Topology:
            outcomes.append(_outcome(topology, geometry, pilot.EventArm.NO_EVENT, 0, 10, 20, 1, 1))
            if geometry is pilot.ApproachGeometry.SEPARATE_LANES:
                effect = 4 if topology is pilot.Topology.ON else 2
                depth = 2 if topology is pilot.Topology.ON else 1
            else:
                effect = 2 if topology is pilot.Topology.ON else 4
                depth = 2
            outcomes.append(
                _outcome(
                    topology,
                    geometry,
                    pilot.EventArm.EVENT,
                    depth,
                    10 + effect,
                    20 + effect,
                    3 if topology is pilot.Topology.ON else 2,
                    3 if topology is pilot.Topology.ON else 2,
                )
            )
    effects = pilot.summarize_event_effects(outcomes)
    correspondence = pilot.summarize_cut_minus_on(effects)
    assert correspondence["status"] == "CORRESPONDENCE_MET"
    assert correspondence["all_conditions_met"] is True

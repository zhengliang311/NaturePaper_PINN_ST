"""Finite hand fixtures for the duration readout; no traffic solver or real data."""
from fractions import Fraction as Q
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import analyze_t1_two_signal_closure_duration as reader


def affine(rate, horizon=180):
    return reader.AffineCurve([{"start_s": "0", "end_s": str(horizon),
        "initial_count_veh": "0", "rate_veh_per_s": str(rate)}], Q(horizon))


def fixture_documents():
    base = {
        "horizon_seconds": "180",
        "fundamental_diagram": {"capacity_veh_per_s": "25/52"},
        "source": {"demand_veh_per_s": "75/416"},
        "signals": {"cycle_seconds": "60", "permitted_local_interval_seconds": ["0", "26"]},
    }
    config = {
        "horizon_s": "180", "event_start_s": "60", "closure_durations_s": ["60"],
        "comparators": {"baseline_point_arrival_boundary_index": 3},
        "prefixes": [{"node_id": "J2", "baseline_boundary_index": 2, "storage_veh": "12",
                      "initial_inventory_veh": "0", "backward_time_s": "30", "signal_offset_s": "0"}],
    }
    return base, config


def test_independent_service_curve_is_hand_computable():
    arrival = affine(1, 10)
    result = reader.independent_service_curve(arrival, [(0, 2, 0), (2, 10, 3)])
    assert result.rows == [(Q(0), Q(2), Q(0), Q(0)),
                           (Q(2), Q(3), Q(0), Q(3)),
                           (Q(3), Q(10), Q(3), Q(1))]
    assert result.value(10) == 10


def test_independent_formula_end_to_end_has_fixed_exact_answer():
    base, config = fixture_documents()
    curves = [affine(Q(75, 416)) for _ in range(5)]
    result = reader.independent_predictions(curves, config, base, "60")
    mean = result["mean_demand_storage"]["J2"]
    phase = result["phase_causal_storage"]["J2"]
    assert not mean["predicted_receiving_loss"] and mean["first_interval_s"] is None
    assert phase["predicted_receiving_loss"]
    assert phase["first_interval_s"] == ["3164/25", "146"]
    assert phase["positive_pressure_intervals_s"] == [["3164/25", "146"]]
    assert phase["exact_physical_receiving_equivalence_claimed"] is False
    assert curves[0].value(180) == Q(13500, 416)


def test_one_arm_overlay_uses_only_the_prescribed_duration_and_new_windows():
    config = json.loads((ROOT / "configs/physics/t1_closure_duration_development_design.json").read_text())
    base = json.loads((ROOT / config["base_design_path"]).read_text())
    design = reader.arm_design(config, base, "60")
    assert [row["arm_id"] for row in design["arms"]] == ["EVENT_INTERNAL_CLOSURE"]
    assert design["arms"][0]["capacity_stages"] == [
        {"start_s": "0", "end_s": "1200", "capacity_fraction": "1"},
        {"start_s": "1200", "end_s": "1260", "capacity_fraction": "0"},
        {"start_s": "1260", "end_s": "5400", "capacity_fraction": "1"},
    ]
    assert design["grids"] == [config["grid"]]
    assert design["readout"]["fixed_comparison_windows_s"] == config["readout"]["continuous_windows_s"]


def references(first_times):
    result = {}
    for arm_id in reader.ARM_IDS:
        result[arm_id] = {"summary": {"nodes": {
            node: {"first_positive_loss_interval_s": first_times[arm_id][node]}
            for node in reader.NODES}}}
    return result


def predictions(first_times):
    result = {}
    for arm_id in reader.ARM_IDS:
        result[arm_id] = {}
        for method in reader.METHODS:
            result[arm_id][method] = {}
            for node in reader.NODES:
                first = first_times[arm_id][node]
                result[arm_id][method][node] = {
                    "predicted_receiving_loss": first is not None,
                    "first_interval_s": first,
                    "positive_pressure_intervals_s": [] if first is None else [first],
                    "exact_physical_receiving_equivalence_claimed": False,
                }
    return result


def test_sixteen_rows_keep_missing_timing_as_na_not_success():
    absent = {arm: {node: None for node in reader.NODES} for arm in reader.ARM_IDS}
    rows, summary = reader.compare_predictions(predictions(absent), references(absent), "1")
    assert len(rows) == 16
    assert all(row["occurrence_match"] and row["first_time_absolute_error_s"] is None for row in rows)
    for method in reader.METHODS:
        assert summary[method]["occurrence_agreement_all_eight"]
        assert summary[method]["all_common_first_times_within_tolerance"] is None
        assert summary[method]["timing_sufficiency"] is False


def test_occurrence_order_and_time_are_separate_judgments():
    observed = {arm: {"J2": ["10", "11"], "J1": ["12", "13"]} for arm in reader.ARM_IDS}
    predicted = {arm: {"J2": ["21/2", "11"], "J1": ["12", "13"]} for arm in reader.ARM_IDS}
    rows, summary = reader.compare_predictions(predictions(predicted), references(observed), "1")
    assert all(row["occurrence_match"] for row in rows)
    assert {row["first_time_absolute_error_s"] for row in rows} == {"0", "1/2"}
    for method in reader.METHODS:
        assert summary[method]["ordering_or_missing_pattern_agreement_all_four"]
        assert summary[method]["all_common_first_times_within_tolerance"] is True
        assert summary[method]["timing_sufficiency"] is True


def test_node_pattern_preserves_missing_and_inversion():
    assert reader.node_pattern({"J2": None, "J1": Q(4)}) == "J1_ONLY"
    assert reader.node_pattern({"J2": Q(5), "J1": Q(4)}) == "J1_BEFORE_J2"


def test_environment_matches_reused_parent_child_contract(monkeypatch):
    monkeypatch.setattr(reader.os, "sched_getaffinity", lambda _pid: {7, 3}, raising=False)
    environment = reader._environment("ARTIFICIAL_ALLOCATION")
    assert environment["python_executable"] == sys.executable
    assert environment["numpy_module_file"] == reader.np.__file__
    assert environment["cpu_affinity"] == [3, 7]
    assert environment["analysis_allocation_id"] == "ARTIFICIAL_ALLOCATION"

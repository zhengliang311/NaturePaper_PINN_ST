"""Independent readout on finite artificial records and curves, never traffic."""
from copy import deepcopy
from fractions import Fraction as Q
import importlib.util
import inspect
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
SPEC = importlib.util.spec_from_file_location(
    "density_readout_artificial", ROOT / "scripts/analyze_t1_lagged_density_bounds.py")
READOUT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(READOUT)
# Tests may use the constructor implementation; the actual independent script may not.
from cascade_pinn.observations.lagged_density_bounds import transported_interval


def row(channel, observed, value=0.0):
    b = channel == "DENSITY_B"
    return {"channel_id": channel, "kind": "SPATIAL_MEAN_DENSITY",
            "segment_index": 1 if b else 2, "left_m": "100" if b else "75",
            "right_m": "125" if b else "100", "observed_at_s": str(observed),
            "available_at_s": str(observed + (8 if b else 11)), "revised_at_s": None,
            "sampling_model": "TRUNCATED_NORMAL", "value": value}


def fixture(observed_value=0.0):
    config = {"count_source_commit": "old-count", "origin_source_commit": "old-origin"}
    inputs, old, new = {"panels": []}, {"source_commit": "old-count", "results": [],
        "all_requested_checks_passed": True, "error": None}, {"source_commit": "new-density",
        "all_requested_checks_passed": True, "error": None, "evaluation_labels_read": False, "results": []}
    stream = []
    for issue, clocks in zip(READOUT.ISSUES, READOUT.CLOCKS):
        selected = [row(c, s, observed_value) for c, s in zip(("DENSITY_B", "DENSITY_C_UP"), clocks)]
        stream.extend(selected)
        count = {"channel_id": "COUNT_J1", "kind": "COUNT_INCREMENT", "value": 0,
                 "observed_at_s": "915", "available_at_s": "920"}
        panel = {"issue_time_s": issue, "design_id": READOUT.DESIGN,
                 "observations": [count, *selected], "phase_history": [], "known_fixed_timing_plan": {}}
        inputs["panels"].append({"event_id": "TUNE_00", "role": "tune", "issue_time_s": issue,
                                 "design_id": READOUT.DESIGN, "observation_panel": panel})
        bounds = [["0", "75/2"] for _ in range(3)]
        old["results"].append({"event_id": "TUNE_00", "issue_time_s": issue,
            "design_id": "BOUNDARY_COUNTS", "observation_panel": {**panel,
                "design_id": "BOUNDARY_COUNTS", "observations": [count]}, "methods": [{
                "method_id": "CAUSAL_COUNTS", "solution": {"status": "FEASIBLE",
                    "inventory_intervals_veh": bounds}}]})
        transport = [transported_interval(r, issue) for r in selected]
        combined = deepcopy(bounds)
        for t in transport:
            combined[t["road_index"]] = t["inventory_interval_veh"]
        new["results"].append({"event_id": "TUNE_00", "issue_time_s": issue,
            "design_id": READOUT.DESIGN, "selected_observations": selected, "transport": transport,
            "count_intervals_veh": bounds, "combined_intervals_veh": combined, "status": "FEASIBLE"})
    boundaries = [[{"start_s": "0", "end_s": "5400", "initial_count_veh": "0",
                    "rate_veh_per_s": "0"}] for _ in range(5)]
    original = {"source_commit": "old-origin", "events": [{"candidate_id": "TUNE_00", "boundaries": boundaries}],
                "observation_streams": {"TUNE_00": stream}, "evaluation_observation_means": {"TUNE_00": [0.0]*6}}
    return new, inputs, old, config, original


def checked(parts):
    new, inputs, old, config, _ = parts
    return READOUT.verify_inference(new, inputs, old, config, "new-density")


def test_independent_windows_and_constructor_primitive_agree_fresh_and_stale():
    parts = fixture(0.1)
    prepared = checked(parts)
    assert [p["transports"][0]["age_s"] for p in prepared] == ["10", "60", "10"]
    assert [p["transports"][1]["age_s"] for p in prepared] == ["70", "45", "70"]
    assert prepared[0]["transports"][0]["outflow_allowance_veh"] == "0"
    assert Q(prepared[0]["transports"][1]["outflow_allowance_veh"]) == Q(370, 13)
    lo = Q(prepared[0]["transports"][0]["density_interval"][0])
    assert lo == Q.from_float(0.1) - Q(1, 50) - Q(1, 2**40)


def test_zero_curves_six_density_and_nine_inventory_rows_without_solver():
    parts = fixture()
    density, scientific = READOUT.evaluate(parts[-1], checked(parts), parts[3])
    assert len(density) == 6 and len(scientific) == 9
    assert all(r["exact_density_veh_per_m"] == "0" and r["density_contained"] for r in density)
    assert all(r["density_count_reference_contained"] for r in scientific)
    assert any(r["width_reduction_vehicles"] > 0 for r in scientific)


def test_density_miss_is_retained_and_is_not_technical_failure():
    parts = fixture(0.15)
    density, scientific = READOUT.evaluate(parts[-1], checked(parts), parts[3])
    assert len(density) == 6 and not any(r["density_contained"] for r in density)
    assert any(not r["density_count_reference_contained"] for r in scientific)


@pytest.mark.parametrize("key", ["outflow_allowance_veh", "earliest_vacancy_exit_s"])
def test_changed_transport_rejected_before_truth_access(key):
    parts = fixture()
    parts[0]["results"][0]["transport"][0][key] = "999"
    with pytest.raises(ValueError, match="transport calculation"):
        checked(parts)


def test_future_density_record_cannot_replace_last_visible_record():
    parts = fixture()
    future = row("DENSITY_B", 1265)
    parts[1]["panels"][0]["observation_panel"]["observations"].append(future)
    parts[0]["results"][0]["selected_observations"][0] = future
    with pytest.raises(ValueError, match="transport calculation"):
        checked(parts)


def test_count_input_change_or_evaluation_access_is_rejected():
    parts = fixture()
    parts[2]["results"][0]["observation_panel"]["phase_history"] = [{"unexpected": True}]
    with pytest.raises(ValueError, match="same information"):
        checked(parts)
    parts = fixture()
    parts[0]["evaluation_labels_read"] = True
    with pytest.raises(ValueError, match="evaluation labels"):
        checked(parts)


def test_projection_uses_original_segment_lengths_and_negative_time_initial_zero():
    curves = [[{"start_s": "0", "end_s": "5400", "initial_count_veh": "0",
                "rate_veh_per_s": "1/10"}] for _ in range(5)]
    value = READOUT.curve_values(curves)
    assert value(0, -1) == 0
    assert READOUT.zone_density(value, row("DENSITY_B", 1260)) == Q(9, 1250)
    assert READOUT.zone_density(value, row("DENSITY_C_UP", 1200)) == Q(9, 1250)
    # A stopped downstream boundary forces the congested branch in both zones.
    curves[2][0]["rate_veh_per_s"] = "0"
    curves[3][0]["rate_veh_per_s"] = "0"
    value = READOUT.curve_values(curves)
    assert READOUT.zone_density(value, row("DENSITY_B", 1260)) == Q(3, 20)
    assert READOUT.zone_density(value, row("DENSITY_C_UP", 1200)) == 0


def test_original_location_mismatch_is_rejected_without_rechecking_old_physics():
    parts = fixture()
    parts[-1]["evaluation_observation_means"]["TUNE_00"][0] = 0.001
    with pytest.raises(ValueError, match="location conversion"):
        READOUT.evaluate(parts[-1], checked(parts), parts[3])


def test_truth_open_follows_complete_new_inference_check_and_no_constructor_import():
    source = inspect.getsource(READOUT.run)
    assert source.index("verify_inference(") < source.index('origin / "dataset-readout.json"')
    complete = inspect.getsource(READOUT)
    assert "from cascade_pinn.observations.lagged_density_bounds" not in complete
    assert "import read_t1_lagged_density_bounds" not in complete

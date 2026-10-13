"""New readout on hand-written curves only; no traffic solver or recorded data."""
from copy import deepcopy
from fractions import Fraction as Q
import importlib.util
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
SPEC = importlib.util.spec_from_file_location(
    "count_envelope_readout_artificial", ROOT / "scripts/analyze_t1_cumulative_count_envelope.py")
READOUT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(READOUT)


def zero_curves():
    return [[{"start_s": "0", "end_s": "100", "initial_count_veh": "0",
              "rate_veh_per_s": "0"}] for _ in range(5)]


def projection_fixture(value=0):
    panel = {"observations": [{"node_index": 1, "interval_start_s": "0", "observed_at_s": "15"}]}
    graph = {"vertices": [[0, "0"], [1, "0"], [1, "15"]],
             "edges": [{"u": 0, "v": 1, "bound": "0", "kind": "INITIAL"},
                       {"u": 1, "v": 2, "bound": "15/2", "kind": "CAPACITY"},
                       {"u": 2, "v": 1, "bound": "0", "kind": "NONNEGATIVE"},
                       {"u": 1, "v": 2, "bound": "8", "kind": "COUNT"}],
             "intervals": [{"kind": "COUNT", "channel_id": "COUNT_J1", "start_s": "0",
                            "end_s": "15", "members": [0], "lower_veh": str(value),
                            "upper_veh": "8"}], "target_nodes": [[0, 1], [1, 2], [0, 2]]}
    return graph, panel


def test_original_boundary_serialization_and_exact_segment_endpoints():
    curves = zero_curves()
    curves[1] = [{"start_s": "0", "end_s": "30", "initial_count_veh": "0",
                   "rate_veh_per_s": "1/3"},
                  {"start_s": "30", "end_s": "100", "initial_count_veh": "10",
                   "rate_veh_per_s": "0"}]
    value = READOUT.curve_values(curves)
    assert value(1, "15") == 5 and value(1, "30") == 10 and value(1, "100") == 10
    assert value(1, Q(1, 2)) == Q(1, 6)
    assert value(1, "15") == 5  # cache returns the same exact rational
    with pytest.raises(ValueError, match="precedes"):
        value(1, -1)
    with pytest.raises(ValueError, match="outside"):
        value(1, 101)


def test_zero_flow_projects_onto_new_constraints_without_traffic_revalidation():
    graph, panel = projection_fixture()
    result = READOUT.projection_readout(graph, panel, READOUT.curve_values(zero_curves()))
    assert result["physical_edge_count"] == 3
    assert result["maximum_physical_excess_veh"] == "0"
    assert result["inventory_truth_veh"] == ["0", "0", "0"]
    assert result["all_mean_intervals_contain_truth"]
    assert result["mean_intervals"][0]["conversion_margin_valid"]


def test_count_mean_noncontainment_is_retained_not_a_physics_failure():
    graph, panel = projection_fixture(value=1)
    result = READOUT.projection_readout(graph, panel, READOUT.curve_values(zero_curves()))
    assert result["all_mean_intervals_contain_truth"] is False
    assert result["mean_intervals"][0]["exact_mean_veh"] == "0"
    assert result["mean_intervals"][0]["mean_contained"] is False


def test_new_physical_constraint_excluding_existing_curve_is_rejected():
    graph, panel = projection_fixture()
    curves = zero_curves()
    curves[1][0]["rate_veh_per_s"] = "1"
    with pytest.raises(ValueError, match="physical outer constraint"):
        READOUT.projection_readout(graph, panel, READOUT.curve_values(curves))


def test_pool_mean_sums_only_observed_members_not_the_unobserved_gap():
    curves = zero_curves()
    curves[1][0]["rate_veh_per_s"] = "1/3"
    panel = {"observations": [{"node_index": 1, "interval_start_s": "0", "observed_at_s": "15"},
                               {"node_index": 1, "interval_start_s": "75", "observed_at_s": "90"}]}
    graph = {"vertices": [[0, "0"]], "edges": [], "target_nodes": [[0, 0]] * 3,
             "intervals": [{"kind": "POOL", "channel_id": "COUNT_J1", "start_s": "0",
                            "end_s": "90", "members": [0, 1], "lower_veh": "0",
                            "upper_veh": "20"}]}
    result = READOUT.projection_readout(graph, panel, READOUT.curve_values(curves))
    assert result["mean_intervals"][0]["exact_mean_veh"] == "10"
    assert result["mean_intervals"][0]["sampled_mean_veh"] == "10"


def test_paired_rows_keep_exact_bounds_and_report_nesting_without_rescoring():
    base = {"fundamental_diagram": {"jam_density_veh_per_m": "1/10"},
            "physical_links": [{"length_m": "100", "physical_link_id": name} for name in ("A", "B", "C")]}
    broad = {"graph": {"vertices": [[0, "0"], [1, "0"]],
                        "edges": [{"u": 0, "v": 1, "bound": "3"}]},
             "solution": {"status": "FEASIBLE", "inventory_intervals_veh": [["0", "3"]] * 3}}
    narrow = deepcopy(broad)
    narrow["graph"]["edges"].append({"u": 0, "v": 1, "bound": "2"})
    narrow["solution"]["inventory_intervals_veh"] = [["0", "2"]] * 3
    checked = [{"projection": {"inventory_truth_veh": ["1", "1", "1"]}}] * 2
    rows, reduction = READOUT.paired_rows(base, {"issue_time_s": "100", "methods": [broad, narrow]}, checked)
    assert len(rows) == 6 and reduction == ["1", "1", "1"]
    assert all(row["reference_contained"] for row in rows)
    assert rows[0]["width_fraction_of_storage"] == .3
    narrow["solution"]["inventory_intervals_veh"][0] = ["0", "4"]
    with pytest.raises(ValueError, match="not nested"):
        READOUT.paired_rows(base, {"issue_time_s": "100", "methods": [broad, narrow]}, checked)

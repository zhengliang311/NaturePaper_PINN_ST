"""Hand-written affine boundaries only; no real traffic files or solver calls."""
from copy import deepcopy
from fractions import Fraction as Q
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import analyze_t1_demand_cohort as reader
from read_t1_demand_cohort import row_ledger


def rows(*pieces):
    return [{"start_s": str(a), "end_s": str(b), "initial_count_veh": str(n),
             "rate_veh_per_s": str(q)} for a, b, n, q in pieces]


def boundaries(entered, exited):
    return [entered, deepcopy(entered), deepcopy(entered), deepcopy(entered), exited]


def test_free_flow_keeps_unfinished_travellers_without_excess_delay():
    result = reader.independent_ledger(boundaries(rows((0, 10, 0, 1)),
        rows((0, 2, 0, 0), (2, 10, 0, 1))), 10, 1, 2)
    assert result == {
        "attempted_vehicles": Q(10), "entered_vehicles": Q(10), "completed_vehicles": Q(8),
        "not_entered_vehicles": Q(0), "unfinished_vehicles": Q(2),
        "unentered_cohort_exposure_veh_s": Q(0), "in_network_vehicle_time_veh_s": Q(18),
        "total_cohort_vehicle_time_veh_s": Q(18), "truncated_free_flow_exposure_veh_s": Q(18),
        "finite_horizon_delay_lower_bound_veh_s": Q(0), "delay_lower_bound_s_per_attempt": Q(0)}


def test_rate_moments_preserve_external_and_internal_unfinished_exposure():
    result = reader.independent_ledger(boundaries(rows((0, 4, 0, Q(1, 2)), (4, 10, 2, 1)),
        rows((0, 4, 0, 0), (4, 10, 0, 1))), 10, 1, 2)
    assert result["unentered_cohort_exposure_veh_s"] == 16
    assert result["in_network_vehicle_time_veh_s"] == 16
    assert result["finite_horizon_delay_lower_bound_veh_s"] == 14
    assert result["delay_lower_bound_s_per_attempt"] == Q(7, 5)
    assert (result["not_entered_vehicles"], result["unfinished_vehicles"]) == (2, 4)


def test_constructor_and_independent_reader_agree_on_rational_hand_fixture():
    record = boundaries(rows((0, 4, 0, Q(1, 2)), (4, 10, 2, 1)),
                        rows((0, 4, 0, 0), (4, 10, 0, 1)))
    constructed = row_ledger(record, Q(10), Q(1), Q(2))
    independent = reader.independent_ledger(record, Q(10), Q(1), Q(2))
    assert len(constructed) == 11 and constructed == independent
    assert {key: str(value) for key, value in constructed.items()} == {
        key: str(value) for key, value in independent.items()}


def test_zero_completion_and_horizon_shorter_than_free_flow():
    record = boundaries(rows((0, 1, 0, Q(1, 2))), rows((0, 1, 0, 0)))
    result = reader.independent_ledger(record, 1, 1, 2)
    assert result["truncated_free_flow_exposure_veh_s"] == Q(1, 2)
    assert result["finite_horizon_delay_lower_bound_veh_s"] == 0
    assert result["unfinished_vehicles"] == 1


@pytest.mark.parametrize("change", ("discontinuity", "negative_rate", "gap", "initial_inventory"))
def test_invalid_boundary_piece_is_rejected(change):
    record = boundaries(rows((0, 5, 0, 1), (5, 10, 5, 1)), rows((0, 10, 0, 0)))
    target = record[2]
    if change == "discontinuity":
        target[1]["initial_count_veh"] = "6"
    elif change == "negative_rate":
        target[1]["rate_veh_per_s"] = "-1"
    elif change == "gap":
        target[1]["start_s"] = "6"
    else:
        target[0]["initial_count_veh"] = "1"
    with pytest.raises(ValueError):
        reader.independent_ledger(record, 10, 1, 2)


@pytest.mark.parametrize("entered,exited", [
    (rows((0, 10, 0, 2)), rows((0, 10, 0, 0))),
    (rows((0, 10, 0, Q(1, 2))), rows((0, 2, 0, 0), (2, 10, 0, 1))),
    (rows((0, 10, 0, 1)), rows((0, 1, 0, 0), (1, 10, 0, 1))),
])
def test_attempt_order_and_free_flow_causality_are_not_relaxed(entered, exited):
    with pytest.raises(ValueError):
        reader.independent_ledger(boundaries(entered, exited), 10, 1, 2)


def test_scientific_rows_subtract_once_without_internal_identifiers():
    base = reader.independent_ledger(boundaries(rows((0, 10, 0, 1)),
        rows((0, 2, 0, 0), (2, 10, 0, 1))), 10, 1, 2)
    event = reader.independent_ledger(boundaries(rows((0, 10, 0, 1)),
        rows((0, 4, 0, 0), (4, 10, 0, 1))), 10, 1, 2)
    result = reader.scientific_rows([{"arm_id": arm, "ledger": base if i == 0 else event}
                                   for i, arm in enumerate(reader.ARMS)])
    assert len(result) == 5
    assert result[1]["cohort"]["finite_horizon_delay_lower_bound_veh_s"]["exact_fraction"] == "14"
    assert result[1]["event_minus_no_event"]["unfinished_vehicles"]["exact_fraction"] == "2"
    assert "arm_id" not in json.dumps(result) and "source_commit" not in json.dumps(result)


def test_fixed_config_and_cli_are_bounded_without_traffic_input(tmp_path):
    config = {"horizon_s": "5400", "demand_veh_per_s": "75/416", "free_flow_time_s": "54",
              "budget": dict(reader.BUDGET),
              "origins": {"baseline": {"arms": ["NO_EVENT"]},
                          "duration": {"arms": ["D060", "D180", "D300", "D420"]}}}
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    assert reader.read_config(path) == config
    args = reader.parser().parse_args(["--config", str(path), "--input-dir", "synthetic_input",
                                       "--output-dir", "synthetic_output", "--source-commit", "test"])
    assert args.source_commit == "test" and args.input_dir == Path("synthetic_input")
    config["origins"]["duration"]["arms"].pop()
    path.write_text(json.dumps(config), encoding="utf-8")
    with pytest.raises(ValueError, match="all five"):
        reader.read_config(path)

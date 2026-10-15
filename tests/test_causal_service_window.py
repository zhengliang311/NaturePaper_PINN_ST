"""Small invented cumulative curves and ledgers; no actual traffic is loaded."""
from copy import deepcopy
from fractions import Fraction as Q
import importlib.util
from pathlib import Path

import pytest

PATH = Path(__file__).resolve().parents[1]/"scripts/read_t1_causal_service_window.py"
SPEC = importlib.util.spec_from_file_location("causal_window_constructor", PATH)
m = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(m)


def piece(a, b, count, rate):
    return dict(start_s=str(a), end_s=str(b), initial_count_veh=str(count), rate_veh_per_s=str(rate))


def toy_record(entering="13", rate="0"):
    return {"boundaries": [[], [], [piece(0, 10, 0, Q(entering)/10), piece(10, 30, "future", "future")],
                            [piece(0, 7, 0, Q(3, 7)), piece(7, 10, 3, rate),
                             piece(10, 30, "future", "future")]]}


def toy_origin():
    return {"signals": {"startup_no_entry_s": "1", "yellow_s": "1", "all_red_s": "1", "cycle_s": "16"},
            "intervention": {"start_s": "10", "actions": [
                {"id": "KEEP", "main_green_s": "6", "side_green_s": "6"},
                {"id": "TO_SIDE", "main_green_s": "4", "side_green_s": "8"}]}}


def toy_table():
    rows = []
    for load in ("LOW", "HIGH"):
        for action, delay in (("KEEP", "5"), ("TO_SIDE", "4")):
            values = ["20", "20", "18", "0", "2", "0", "7", "7", "2", delay, str(Q(delay)/20)]
            rows.append([load, "2100", action, "SIDE_J2", *values])
    return {"group_columns": ["load", "clearance_s", "action", "group", *m.FIELDS], "group_rows": rows}


def prefix(record=None):
    return m.prefix_certificate(record or toy_record(), "10", "10", "10/3", "1")


def test_zero_margin_and_flat_exit_are_supported_past():
    result = prefix()
    assert result["gamma_veh"] == "0"
    assert result["zero_past_exit"] and result["zero_storage_margin"]
    assert result["past_exit_pieces"] == [piece(7, 10, 3, 0)]


def test_positive_margin_is_valid_but_not_a_certificate():
    result = prefix(toy_record("12"))
    assert result["gamma_veh"] == "1" and not result["zero_storage_margin"]


def test_nonzero_past_flow_is_valid_but_not_a_certificate():
    result = prefix(toy_record(rate="1/2"))
    assert result["exit_at_decision_veh"] == "9/2" and not result["zero_past_exit"]


def test_future_values_are_not_parsed_or_used():
    original = toy_record()
    changed = deepcopy(original)
    for boundary in (2, 3):
        changed["boundaries"][boundary][-1].update(initial_count_veh="999999", rate_veh_per_s="-9999", end_s="invalid")
    assert prefix(original) == prefix(changed)


def test_future_segment_at_decision_is_not_the_endpoint_source():
    assert m.value_from_past(toy_record()["boundaries"][2], 10) == 13


def test_clip_a_long_past_segment_exactly():
    rows = [piece(0, 20, 0, "1/2")]
    assert m.clipped_past_pieces(rows, 7, 10, 256) == [piece(7, 10, "7/2", "1/2")]


@pytest.mark.parametrize("rows", [[piece(7, 9, 3, 0)], [piece(7, 8, 3, 0), piece(9, 10, 3, 0)],
                                  [piece(7, 8, 3, 0), piece(8, 10, 4, 0)]])
def test_missing_or_discontinuous_past_pieces_are_not_accepted(rows):
    with pytest.raises(ValueError):
        m.clipped_past_pieces(rows, 7, 10, 256)


def test_piece_budget_is_not_extended():
    with pytest.raises(RuntimeError, match="budget"):
        m.clipped_past_pieces([piece(7, 8, 3, 0), piece(8, 10, 3, 0)], 7, 10, 1)


def test_effective_service_windows_keep_end_and_startup():
    windows = m.effective_windows(toy_origin(), 10, 8)
    assert windows == {"baseline_main": ["11", "16"], "baseline_side": ["19", "24"],
                       "transfer_main": ["11", "14"], "transfer_side": ["17", "24"],
                       "removed_main": ["14", "16"], "added_side": ["17", "19"], "causal_horizon": ["10", "18"]}


@pytest.mark.parametrize("delay,expected", [("5", False), ("6", True), ("8", True)])
def test_removed_window_must_fit_entirely_before_causal_end(delay, expected):
    result = m.combine_certificate(prefix(), m.effective_windows(toy_origin(), 10, delay),
                                   m.side_ledger_differences(toy_table()))
    assert result["certificate_supported"] is expected


def test_side_differences_keep_all_eleven_endpoints():
    result = m.side_ledger_differences(toy_table())
    assert len(result) == 2 and tuple(result[0]["difference"]) == m.FIELDS
    assert result[0]["difference"][m.FIELDS[9]] == "-1"
    assert result[0]["difference"][m.FIELDS[10]] == "-1/20"


@pytest.mark.parametrize("field", m.HARM)
def test_any_positive_direction_harm_blocks_support(field):
    table = toy_table()
    index = table["group_columns"].index(field)
    table["group_rows"][1][index] = str(Q(table["group_rows"][0][index])+1)
    comparisons = m.side_ledger_differences(table)
    assert not comparisons[0]["no_harm"]
    assert not m.combine_certificate(prefix(), m.effective_windows(toy_origin(), 10, 8), comparisons)["certificate_supported"]


def test_main_future_costs_never_enter_side_comparison():
    table = toy_table()
    expected = m.side_ledger_differences(table)
    table["group_rows"].append(["LOW", "2100", "TO_SIDE", "MAIN", "unread"])
    assert m.side_ledger_differences(table) == expected


def test_duplicate_side_row_rejected():
    table = toy_table()
    table["group_rows"].append(table["group_rows"][0])
    with pytest.raises(ValueError, match="unique"):
        m.side_ledger_differences(table)


def test_discontinuous_retarded_endpoint_is_rejected():
    record = toy_record()
    record["boundaries"][3][1]["initial_count_veh"] = "4"
    with pytest.raises(ValueError, match="endpoints"):
        prefix(record)


def test_complete_pure_readout_keeps_unsupported_result():
    origin = toy_origin()
    origin.update(fundamental_diagram={"w_mps": "10/3", "jam_vehpm": "1"},
                  main_lengths_m=["1", "1", "10", "1"])
    config = {"decision_s": "10", "link_index": 2, "loads": ["LOW", "HIGH"],
              "side_ledger_provenance_clearance_s": "2100", "budget": {"maximum_prefix_pieces": 256}}
    result = m.readout_from_records(config, origin, toy_record(), toy_table())
    assert result["certificate_supported"] is False
    assert result["removed_window_within_causal_horizon"] is False
    assert len(result["side_comparisons"]) == 2
    assert result["interpretation"]["future_main_outcomes_used"] is False

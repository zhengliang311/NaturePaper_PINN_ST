"""Artificial finite prefixes only; no old traffic evidence is evaluated here."""
import ast
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
SPEC = importlib.util.spec_from_file_location("causal_window_independent", ROOT / "scripts/analyze_t1_causal_service_window.py")
M = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(M)


def piece(start, end, initial, rate):
    return dict(zip(("start_s", "end_s", "initial_count_veh", "rate_veh_per_s"),
                    map(str, (start, end, initial, rate))))


def fixture():
    config = json.loads((ROOT / "configs/physics/t1_causal_service_window_readout_design.json").read_text(encoding="utf-8"))
    origin = json.loads((ROOT / "configs/physics/t1_competing_service_development_design.json").read_text(encoding="utf-8"))
    # Hand-chosen cumulative levels, not a saved physical solution.
    curves = [[], [], [piece(0, 1000, 0, "23/800"), piece(1000, 1517, "115/4", 0),
                       piece(1517, 2000, "DO_NOT_READ", "DO_NOT_READ")],
              [piece(0, 100, 0, "1/10"), piece(100, 1490, 10, 0),
               piece(1490, 1517, 10, 0), piece(1517, 2000, "DO_NOT_READ", "DO_NOT_READ")], []]
    prefix = {"decision_s": "1517", "backward_delay_s": "30", "storage_veh": "75/4",
              "entering_at_decision_veh": "115/4", "exit_at_retarded_s_veh": "10",
              "exit_at_decision_veh": "10", "gamma_veh": "0", "exit_segment_count": 2,
              "past_exit_pieces": [piece(1487, 1490, 10, 0), piece(1490, 1517, 10, 0)],
              "zero_past_exit": True, "zero_storage_margin": True}
    windows = {"baseline_main": ["1520", "1543"], "baseline_side": ["1550", "1573"],
               "transfer_main": ["1520", "1535"], "transfer_side": ["1542", "1573"],
               "removed_main": ["1535", "1543"], "added_side": ["1542", "1550"],
               "causal_horizon": ["1517", "1547"]}
    scientific = {"group_columns": ["load", "clearance_s", "action", "group", *M.FIELDS], "group_rows": []}
    side = []
    for load in ("LOW", "HIGH"):
        baseline = dict(zip(M.FIELDS, ("10", "8", "6", "2", "4", "5", "25", "30", "10", "20", "2")))
        transfer = dict(zip(M.FIELDS, ("10", "8", "6", "2", "4", "5", "22", "27", "10", "17", "17/10")))
        difference = dict(zip(M.FIELDS, ("0", "0", "0", "0", "0", "0", "-3", "-3", "0", "-3", "-3/10")))
        for action, values in (("KEEP", baseline), ("TO_SIDE", transfer)):
            scientific["group_rows"].append([load, "2100", action, "SIDE_J2", *values.values()])
        side.append({"load": load, "baseline": baseline, "transfer": transfer,
                     "difference": difference, "strict_delay_improvement": True, "no_harm": True})
    # The independent code must never inspect any MAIN outcome value.
    scientific["group_rows"].append(["LOW", "2100", "KEEP", "MAIN", "DO_NOT_READ"])
    saved = {"prefix": prefix, "windows": windows, "side_comparisons": side,
             "certificate_supported": True, "removed_window_within_causal_horizon": True,
             "main_flow_unchanged_for_all_continuations": True}
    return config, origin, curves, scientific, saved


def test_independent_exact_prefix_and_eleven_differences():
    result = M.verify_readout(*fixture())
    assert result["certificate_supported"] is True and result["side_row_count"] == 2
    assert result["prefix"]["gamma_veh"] == "0"
    assert result["side_comparisons"][0]["difference"][M.FIELDS[9]] == "-3"
    assert len(result["side_comparisons"][0]["difference"]) == 11


@pytest.mark.parametrize("field,value", [("gamma_veh", "1"), ("zero_past_exit", False),
                                        ("entering_at_decision_veh", "0"), ("exit_segment_count", 1)])
def test_rejects_tampered_premise(field, value):
    args = fixture()
    args[-1]["prefix"][field] = value
    with pytest.raises(ValueError, match="prefix premises"):
        M.verify_readout(*args)


def test_rejects_saved_future_piece_and_missing_prefix_piece():
    args = fixture()
    args[-1]["prefix"]["past_exit_pieces"].append(piece(1517, 1520, 10, 0))
    with pytest.raises(ValueError, match="prefix premises"):
        M.verify_readout(*args)
    args = fixture()
    args[-1]["prefix"]["past_exit_pieces"].pop()
    with pytest.raises(ValueError, match="prefix premises"):
        M.verify_readout(*args)


def test_rejects_original_prefix_gap():
    args = fixture()
    args[2][3][2]["start_s"] = "1491"
    with pytest.raises(ValueError, match="gap"):
        M.verify_readout(*args)


def test_left_endpoint_uses_no_future_rate_or_count():
    args = fixture()
    assert M.left_value(args[2][2], 1517) == M.Q(115, 4)
    assert M.verify_readout(*args)["certificate_supported"]


def test_false_margin_is_complete_but_unsupported():
    args = fixture()
    args[2][2][1]["initial_count_veh"] = "111/4"
    args[-1]["prefix"].update(entering_at_decision_veh="111/4", gamma_veh="1", zero_storage_margin=False)
    args[-1].update(certificate_supported=False, main_flow_unchanged_for_all_continuations=False)
    result = M.verify_readout(*args)
    assert result["side_row_count"] == 2 and result["certificate_supported"] is False


def test_positive_past_exit_is_complete_but_unsupported():
    args = fixture()
    args[2][3][2]["rate_veh_per_s"] = "1/100"
    args[-1]["prefix"]["past_exit_pieces"][1]["rate_veh_per_s"] = "1/100"
    args[-1]["prefix"].update(exit_at_decision_veh="1027/100", zero_past_exit=False)
    args[-1].update(certificate_supported=False, main_flow_unchanged_for_all_continuations=False)
    result = M.verify_readout(*args)
    assert result["certificate_supported"] is False


def test_side_harm_is_complete_but_unsupported():
    args = fixture()
    row = args[3]["group_rows"][1]
    row[4 + M.FIELDS.index("not_entered_vehicles")] = "3"
    saved_side = args[-1]["side_comparisons"][0]
    saved_side["transfer"]["not_entered_vehicles"] = "3"
    saved_side["difference"]["not_entered_vehicles"] = "1"
    saved_side["no_harm"] = False
    args[-1]["certificate_supported"] = False
    assert M.verify_readout(*args)["certificate_supported"] is False


@pytest.mark.parametrize("name", ["baseline", "transfer", "difference"])
def test_rejects_tampered_side_levels_or_double_subtraction(name):
    args = fixture()
    args[-1]["side_comparisons"][0][name][M.FIELDS[9]] = "-6"
    with pytest.raises(ValueError, match="side levels or differences"):
        M.verify_readout(*args)


def test_rejects_duplicate_or_missing_original_side_rows():
    args = fixture()
    args[3]["group_rows"].append(deepcopy(args[3]["group_rows"][0]))
    with pytest.raises(ValueError, match="one original side ledger"):
        M.verify_readout(*args)


def test_rejects_changed_windows_or_false_main_implication():
    args = fixture()
    args[-1]["windows"]["removed_main"][1] = "1548"
    with pytest.raises(ValueError, match="windows differ"):
        M.verify_readout(*args)
    args = fixture()
    args[-1]["main_flow_unchanged_for_all_continuations"] = False
    with pytest.raises(ValueError, match="main-path implication"):
        M.verify_readout(*args)


def test_prefix_budget_and_negative_margin_do_not_turn_into_support():
    args = fixture()
    with pytest.raises(ValueError, match="piece budget"):
        M.independent_prefix(args[2], maximum=1)
    args[2][2][1]["initial_count_veh"] = "119/4"
    with pytest.raises(ValueError, match="negative receiving"):
        M.independent_prefix(args[2])


def test_budget_interruption_retains_already_checked_prefix():
    args, partial, count = fixture(), {}, []
    def guard():
        count.append(1)
        if len(count) == 2:
            raise RuntimeError("artificial budget stop")
    with pytest.raises(RuntimeError, match="budget stop"):
        M.verify_readout(*args, guard=guard, result=partial)
    assert partial["prefix"]["gamma_veh"] == "0" and "side_comparisons" not in partial


def test_fixed_config_and_no_constructor_or_solver_import():
    assert M.read_config(ROOT / "configs/physics/t1_causal_service_window_readout_design.json")["loads"] == ["LOW", "HIGH"]
    parsed = ast.parse((ROOT / "scripts/analyze_t1_causal_service_window.py").read_text(encoding="utf-8"))
    imports = [node.module for node in ast.walk(parsed) if isinstance(node, ast.ImportFrom)]
    assert not any(name and ("read_t1_causal_service_window" in name or "serial_signal_reference" in name)
                   for name in imports)

"""Artificial tables only: exercise visibility, harm and source associations."""
from copy import deepcopy
from fractions import Fraction as Q
import importlib.util
from pathlib import Path
import sys

import pytest


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
SPEC = importlib.util.spec_from_file_location("message_independent", ROOT / "scripts/analyze_t1_clearance_message_reselection.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def fixture():
    """Hand chosen costs, not any completed traffic record or model solution."""
    m = MODULE
    config = {"loads": ["LOW", "HIGH"], "finite_clearance_histories_s": ["100", "200"],
        "regimes": [
            {"id": "ORIGINAL_COMMIT", "decision_s": "80", "new_message": "none"},
            {"id": "CURRENT_STATUS", "decision_s": "120", "new_message": "exact_status", "observed_at_s": "120", "available_at_s": "120"},
            {"id": "ONE_CYCLE_OLD", "decision_s": "120", "new_message": "exact_status", "observed_at_s": "60", "available_at_s": "120"},
            {"id": "UNAVAILABLE", "decision_s": "120", "new_message": "missing"}],
        "selector": {"supported_action_order": ["TO_SIDE", "TO_MAIN"]},
        "readout": {"decision_rows": 16}, "budget": {"maximum_action_history_checks_per_child": 64}}
    original = {"group_columns": ["load", "clearance_s", "action", "group", *m.FIELDS],
        "total_columns": ["load", "clearance_s", "action", *m.FIELDS],
        "comparison_columns": ["load", "clearance_s", "action", "total_delay_change_veh_s", "delay_change_s_per_attempt",
            *[g+"_"+f+"_change" for g in m.GROUPS for f in m.HARM_FIELDS], "conditional_benefit"],
        "component_columns": ["component", "maximum_inventory_veh", "receiving_limited_intervals"],
        "group_rows": [], "total_rows": [], "comparison_rows": [], "component_rows": []}
    group_index, total_index, comparison_index = {}, {}, {}
    for load in config["loads"]:
        for history in ("100", "200"):
            for action in m.ACTIONS:
                changes = {"KEEP": (0, 0, 0),
                           "TO_SIDE": (8 if history == "100" else 0, 0, -3),
                           "TO_MAIN": (-10 if history == "100" else 0, 0, 2)}[action]
                ledger_rows = []
                for group, delay, change in zip(m.GROUPS, (20, 30, 40), changes):
                    values = [Q(v) for v in (10, 8, 6, 2, 4, 1, 1, 2, 1, delay + change, Q(delay + change, 10))]
                    group_index[(load, history, action, group)] = len(original["group_rows"])
                    original["group_rows"].append([load, history, action, group, *map(str, values)])
                    ledger_rows.append(values)
                total = [sum(row[i] for row in ledger_rows) for i in range(10)]
                total.append(total[9]/total[0])
                total_index[(load, history, action)] = len(original["total_rows"])
                original["total_rows"].append([load, history, action, *map(str, total)])
                if action != "KEEP":
                    delta = Q(sum(changes))
                    comparison_index[(load, history, action)] = len(original["comparison_rows"])
                    original["comparison_rows"].append([load, history, action, str(delta), str(delta/30),
                        *[str(v) for change in changes for v in (change, 0, 0)],
                        delta < 0 and all(change <= 0 for change in changes)])
    names = [f"M_{history}_{action}" for history in ("100", "200") for action in m.ACTIONS]
    names += [f"S1_{load}" for load in config["loads"]]
    names += [f"S2_{load}_{action}" for load in config["loads"] for action in m.ACTIONS]
    original["component_rows"] = [[name, ["1", "2", "3"], []] for name in names]
    component_index = {name: i for i, name in enumerate(names)}
    rows = []
    for regime in config["regimes"]:
        for load in config["loads"]:
            for history in ("100", "200"):
                fresh = regime["id"] == "CURRENT_STATUS"
                old = regime["id"] == "ONE_CYCLE_OLD"
                message = None
                if fresh or old:
                    message = {"observed_at": "120" if fresh else "60", "available_at": "120",
                        "status": "RESTORED" if fresh and history == "100" else "CLOSED"}
                selected = "TO_SIDE" if fresh and history == "200" else "KEEP"
                ids = {"groups": [group_index[(load, history, selected, group)] for group in m.GROUPS],
                       "total": total_index[(load, history, selected)],
                       "comparison": None if selected == "KEEP" else comparison_index[(load, history, selected)],
                       "components": [component_index[name] for name in
                           (f"M_{history}_{selected}", f"S1_{load}", f"S2_{load}_{selected}")]}
                rows.append({"regime": regime["id"], "load": load, "actual_clearance_s": history,
                    "decision_s": regime["decision_s"], "visible_message": message,
                    "compatible_histories": [history] if fresh else ["100", "200"],
                    "action_support": {"TO_SIDE": selected == "TO_SIDE", "TO_MAIN": False},
                    "selected_action": selected,
                    "reason": "SUPPORTED_TRANSFER" if selected != "KEEP" else "NO_SUPPORTED_TRANSFER",
                    "source_row_ids": ids,
                    "group_rows": [deepcopy(original["group_rows"][i]) for i in ids["groups"]],
                    "total_row": deepcopy(original["total_rows"][ids["total"]]),
                    "comparison_row": None if ids["comparison"] is None else deepcopy(original["comparison_rows"][ids["comparison"]]),
                    "component_rows": [deepcopy(original["component_rows"][i]) for i in ids["components"]]})
    saved = {"source_commit": "artificial", "action_history_checks": 56,
             "origin_columns": {key: deepcopy(original[key]) for key in m.COLUMN_KEYS},
             "fixed_comparators": deepcopy(original), "decision_rows": rows}
    return config, original, saved


def test_independent_readout_exact_16_rows_and_no_double_subtraction():
    result = MODULE.verify_replay(*fixture())
    assert result["row_count"] == 16 and result["action_history_checks"] == 56
    assert result["rows"][5][7:11] == ["TO_SIDE", "SUPPORTED_TRANSFER", "-3", "-1/10"]
    assert result["rows"][4][7:11] == ["KEEP", "NO_SUPPORTED_TRANSFER", "0", "0"]


@pytest.mark.parametrize("regime,expected", [
    ({"new_message": "exact_status", "observed_at_s": "120", "available_at_s": "121", "decision_s": "120"}, None),
    ({"new_message": "exact_status", "observed_at_s": "100", "available_at_s": "120", "decision_s": "120"},
     {"observed_at": "100", "available_at": "120", "status": "RESTORED"}),
    ({"new_message": "missing", "decision_s": "120"}, None)])
def test_cutoff_and_clearance_right_continuity(regime, expected):
    assert MODULE.expected_message(regime, "100") == expected


def test_stale_and_incompatible_message_sets():
    assert MODULE.compatible(["100", "200"], {"observed_at": "60", "status": "CLOSED"}) == ["100", "200"]
    assert MODULE.compatible(["100", "200"], {"observed_at": "250", "status": "CLOSED"}) == []


@pytest.mark.parametrize("mutation,match", [
    (lambda s: s["decision_rows"][8].update(compatible_histories=["200"]), "compatibility"),
    (lambda s: s["decision_rows"][12].update(visible_message={"observed_at": "120", "available_at": "120", "status": "CLOSED"}), "message clock"),
    (lambda s: s["decision_rows"][5]["visible_message"].update(actual_clearance_s="200"), "message clock"),
    (lambda s: s["decision_rows"][4].update(selected_action="TO_MAIN"), "support or action"),
    (lambda s: s["decision_rows"][5]["source_row_ids"].update(total=0), "source row association"),
    (lambda s: s["decision_rows"][5]["comparison_row"].__setitem__(3, "-6"), "source row association"),
    (lambda s: s["decision_rows"].pop(), "all ordered decision"),
    (lambda s: s.update(action_history_checks=55), "count differs"),
    (lambda s: s["fixed_comparators"]["total_rows"].pop(), "comparators")])
def test_detects_visibility_selection_or_source_corruption(mutation, match):
    config, original, saved = fixture()
    mutation(saved)
    with pytest.raises(ValueError, match=match):
        MODULE.verify_replay(config, original, saved)


@pytest.mark.parametrize("field", ["not_entered_vehicles", "unfinished_vehicles", "finite_horizon_delay_lower_bound_veh_s"])
def test_directional_harm_rejects_total_improvement(field):
    config, original, saved = fixture()
    row = next(row for row in original["group_rows"] if row[:4] == ["LOW", "200", "TO_SIDE", "MAIN"])
    index = 4 + MODULE.FIELDS.index(field)
    row[index] = str(Q(row[index]) + 1)
    saved["fixed_comparators"] = deepcopy(original)
    with pytest.raises(ValueError, match="support or action"):
        MODULE.verify_replay(config, original, saved)


def test_support_does_not_trust_original_boolean():
    config, original, saved = fixture()
    for row in original["comparison_rows"]:
        row[-1] = False
    saved["fixed_comparators"] = deepcopy(original)
    for row in saved["decision_rows"]:
        if row["comparison_row"] is not None:
            row["comparison_row"][-1] = False
    assert MODULE.verify_replay(config, original, saved)["row_count"] == 16


def test_zero_total_improvement_is_not_support():
    config, original, saved = fixture()
    total = next(row for row in original["total_rows"] if row[:3] == ["LOW", "200", "TO_SIDE"])
    total[12] = "90"
    saved["fixed_comparators"] = deepcopy(original)
    with pytest.raises(ValueError, match="support or action"):
        MODULE.verify_replay(config, original, saved)


def test_independent_script_does_not_import_constructor():
    import ast
    parsed = ast.parse((ROOT / "scripts/analyze_t1_clearance_message_reselection.py").read_text(encoding="utf-8"))
    imports = [node.module for node in ast.walk(parsed) if isinstance(node, ast.ImportFrom)]
    assert "read_t1_clearance_message_reselection" not in imports


def test_interruption_retains_verified_prefix_counts():
    config, original, saved = fixture()
    result = {"rows": [], "action_history_checks": 0, "row_count": 0}
    calls = []

    def guard():
        calls.append(None)
        if len(calls) == 3:
            raise RuntimeError("artificial budget interruption")

    with pytest.raises(RuntimeError, match="artificial budget"):
        MODULE.verify_replay(config, original, saved, guard, result)
    assert result["row_count"] == len(result["rows"]) == 2
    assert result["action_history_checks"] == 8

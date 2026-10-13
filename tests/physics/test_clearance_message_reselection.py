"""Artificial integer messages/costs only; no traffic evidence is evaluated here."""
from copy import deepcopy
import importlib.util
import inspect
from pathlib import Path
import sys

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))
spec = importlib.util.spec_from_file_location("message_constructor", SCRIPTS / "read_t1_clearance_message_reselection.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def toy_comparisons():
    columns = ["load", "clearance_s", "action", "total_delay_change_veh_s",
               "delay_change_s_per_attempt"] + [g + "_" + f + "_change" for g in module.GROUPS for f in module.HARM] + ["conditional_benefit"]
    rows = []
    for future in ("100", "200"):
        # The preferred branch deliberately differs from the real study.
        rows.append(["TOY", future, "TO_SIDE", "-1" if future == "100" else "1", "0",
                     "0", "0", "0", "0", "0", "0", "-1" if future == "100" else "1", "0", "0", future == "100"])
        rows.append(["TOY", future, "TO_MAIN", "-1", "0", "-2", "0", "0", "0", "0", "0", "1", "0", "0", False])
    return {"comparison_columns": columns, "comparison_rows": rows}


@pytest.mark.parametrize("record,deadline,expected", [
    ({"observed_at": "120", "available_at": "120", "status": "RESTORED"}, 120, ["100"]),
    ({"observed_at": "120", "available_at": "120", "status": "CLOSED"}, 120, ["200"]),
    ({"observed_at": "60", "available_at": "120", "status": "CLOSED"}, 120, ["100", "200"]),
    (None, 120, ["100", "200"]),
    ({"observed_at": "120", "available_at": "121", "status": "RESTORED"}, 120, ["100", "200"]),
    ({"observed_at": "100", "available_at": "120", "status": "RESTORED"}, 120, ["100"]),
    ({"observed_at": "250", "available_at": "250", "status": "CLOSED"}, 250, []),
])
def test_visible_status_uses_observation_clock(record, deadline, expected):
    visible = module.visible_message(record, deadline)
    histories, _, _, _, _ = module.select_action("TOY", ["100", "200"], visible, toy_comparisons())
    assert histories == expected


def test_total_benefit_cannot_offset_directional_harm():
    message = {"observed_at": "120", "available_at": "120", "status": "RESTORED"}
    result = module.select_action("TOY", ["100", "200"], message, toy_comparisons())
    assert result[1:4] == ({"TO_SIDE": True, "TO_MAIN": False}, "TO_SIDE", "SUPPORTED_TRANSFER")
    assert result[4] == 2


def test_all_compatible_histories_must_support_transfer():
    result = module.select_action("TOY", ["100", "200"], None, toy_comparisons())
    assert result[1:4] == ({"TO_SIDE": False, "TO_MAIN": False}, "KEEP", "NO_SUPPORTED_TRANSFER")
    assert result[4] == 4


def test_empty_compatibility_is_not_vacuous_support():
    message = {"observed_at": "250", "available_at": "250", "status": "CLOSED"}
    result = module.select_action("TOY", ["100", "200"], message, toy_comparisons())
    assert result[1:4] == ({"TO_SIDE": False, "TO_MAIN": False}, "KEEP", "INCOMPATIBLE")
    assert result[4] == 0


@pytest.mark.parametrize("changed_field,value", [
    ("total_delay_change_veh_s", "0"),
    ("MAIN_not_entered_vehicles_change", "1"),
    ("SIDE_J1_unfinished_vehicles_change", "1"),
])
def test_each_required_harm_condition_is_effective(changed_field, value):
    table = toy_comparisons()
    table["comparison_rows"][0][table["comparison_columns"].index(changed_field)] = value
    result = module.select_action("TOY", ["100"], None, table)
    assert result[2] == "KEEP"


def test_fixed_action_order_when_both_supported():
    table = toy_comparisons()
    table["comparison_rows"][1][11] = "0"
    assert module.select_action("TOY", ["100"], None, table)[2] == "TO_SIDE"


def test_selector_has_no_actual_future_argument():
    assert tuple(inspect.signature(module.select_action).parameters) == (
        "known_load", "candidate_histories", "message", "outcome_table")


def test_message_rejects_hidden_future_field():
    with pytest.raises(ValueError, match="outside"):
        module.visible_message({"observed_at": "120", "available_at": "120", "status": "CLOSED", "actual_future": "200"}, 120)


def test_impossible_observation_delivery_order_rejected():
    with pytest.raises(ValueError, match="after"):
        module.visible_message({"observed_at": "121", "available_at": "120", "status": "CLOSED"}, 120)


def test_original_association_preserves_values_and_single_baseline_difference():
    table = toy_comparisons()
    table.update(group_rows=[["TOY", "100", "TO_SIDE", g, "7/3"] for g in module.GROUPS],
                 total_rows=[["TOY", "100", "TO_SIDE", "13/7"]],
                 component_rows=[[n, ["1/2"], {}] for n in ("M_100_TO_SIDE", "S1_TOY", "S2_TOY_TO_SIDE")])
    before = deepcopy(table)
    record = module.original_rows(table, "TOY", "100", "TO_SIDE")
    assert record["comparison_row"] == table["comparison_rows"][0]
    assert record["source_row_ids"] == {"groups": [0, 1, 2], "total": 0, "comparison": 0, "components": [0, 1, 2]}
    assert table == before


def test_ambiguous_original_row_is_not_silently_selected():
    table = {"group_rows": [["TOY", "100", "KEEP", "MAIN", "1"]] * 2}
    with pytest.raises(ValueError, match="unique"):
        module.original_rows(table, "TOY", "100", "KEEP")


def test_partial_readout_keeps_completed_decisions(monkeypatch):
    config = {"regimes": [{"id": "ORIGINAL_COMMIT", "new_message": "none", "decision_s": "90"}],
              "loads": ["TOY"], "finite_clearance_histories_s": ["100", "200"],
              "budget": {"maximum_action_history_checks_per_child": 64}}
    monkeypatch.setattr(module, "original_rows", lambda *args: {})
    result = {}
    def stop_after_first():
        raise RuntimeError("artificial budget stop")
    with pytest.raises(RuntimeError, match="budget stop"):
        module.replay(config, toy_comparisons(), stop_after_first, result)
    assert len(result["decision_rows"]) == 1
    assert result["action_history_checks"] == 4

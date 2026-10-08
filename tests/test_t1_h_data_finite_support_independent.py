"""Artificial retained arrays only; no physical, likelihood or score analysis."""
from copy import deepcopy
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import analyze_t1_h_data_finite_support as reader


def panel(values=None, truth=.5, interval=None):
    values = [.2, .8] + [.5] * 30 if values is None else list(values)
    interval = [.4, .6] if interval is None else interval
    targets = {component: [{"truth": truth, "central_95_interval": list(interval),
        "truth_in_interval": interval[0] <= truth <= interval[1]} for _ in range(length)]
        for component, length in (("state", 3), ("severity", 1), ("recovery", 3))}
    return {"panel_id": "TUNE_00:2170:BOUNDARY_COUNTS", "event_id": "TUNE_00", "issue_time_s": "2170",
        "design_id": "BOUNDARY_COUNTS", "error": None,
        "posterior": {"status": "EVALUABLE", "weights": [1 / 32] * 32},
        "score": {"h": {"status": "EVALUABLE", "component_scores": {
            component: {"targets": rows} for component, rows in targets.items()}}},
        "proposals": [{"forward_id": f"F{i:05d}", "error": None,
            "targets": {"state": [value] * 3, "severity": [value], "recovery": [value] * 3},
            "log_prior": -.5, "log_proposal": -.1, "log_likelihood": -2., "zero_likelihood": False}
            for i, value in enumerate(values)]}


def make_cases():
    outside_a = panel(truth=.9)
    outside_l = panel([.2, .8] + [.5] * 30, truth=.3, interval=[.5, .8])
    outside_l["proposals"][0].update(log_likelihood=None, zero_likelihood=True)
    outside_l["posterior"]["weights"][0] = 0.
    outside_w = panel([.2, .8] + [.5] * 30, truth=.3, interval=[.5, .8])
    outside_w["proposals"][0]["log_likelihood"] = -1000.
    outside_w["posterior"]["weights"][0] = 0.
    outside_interval = panel(truth=.3)
    contained = panel()
    return [(outside_a, "OUTSIDE_A_RANGE"), (outside_l, "OUTSIDE_L_RANGE"),
            (outside_w, "OUTSIDE_W_RANGE"), (outside_interval, "OUTSIDE_ORIGINAL_CENTRAL_INTERVAL"),
            (contained, "CONTAINED_IN_ORIGINAL_CENTRAL_INTERVAL")]


@pytest.mark.parametrize("retained,expected", make_cases())
def test_each_predeclared_sequential_category(retained, expected):
    row = reader.marginal(retained, "state", 0)
    assert row["classification"] == expected and row["error"] is None
    assert row["A"] == {"count": 32, "range": [.2, .8]}
    if expected == "OUTSIDE_L_RANGE":
        assert row["L"]["range"] == row["W"]["range"] == [.5, .8]
        assert row["hard_zero_likelihood_count"] == 1 and row["finite_log_zero_weight_count"] == 0
    elif expected == "OUTSIDE_W_RANGE":
        assert row["L"]["range"] == [.2, .8] and row["W"]["range"] == [.5, .8]
        assert row["hard_zero_likelihood_count"] == 0 and row["finite_log_zero_weight_count"] == 1


@pytest.mark.parametrize("truth", [.2, .8])
def test_inclusive_binary64_endpoints(truth):
    row = reader.marginal(panel(truth=truth, interval=[.2, .8]), "severity", 0)
    assert row["classification"] == "CONTAINED_IN_ORIGINAL_CENTRAL_INTERVAL"
    assert row["truth"] == truth and row["central_95_interval"] == [.2, .8]


@pytest.mark.parametrize("empty,error", [("A", "EMPTY_COMPLETED_RANGE"), ("L", "EMPTY_FINITE_LOG_RANGE"),
                                        ("W", "EMPTY_POSITIVE_WEIGHT_RANGE")])
def test_empty_sets_are_unresolved_not_traffic_exclusion(empty, error):
    retained = panel()
    if empty == "A":
        retained["proposals"] = []
        retained["posterior"]["weights"] = []
    elif empty == "L":
        for proposal in retained["proposals"]:
            proposal.update(log_likelihood=None, zero_likelihood=True)
        retained["posterior"]["weights"] = [0.] * 32
    else:
        retained["posterior"]["weights"] = [0.] * 32
    row = reader.marginal(retained, "recovery", 0)
    assert row["classification"] == "UNRESOLVED" and row["error"] == error
    assert row[empty] == {"count": 0, "range": None}


@pytest.mark.parametrize("change", ["positive_hard_zero", "finite_hard_zero", "missing_likelihood",
                                  "negative_weight", "invalid_target", "invalid_interval", "wrong_interval_flag",
                                  "wrong_length", "failed_candidate", "wrong_posterior_status"])
def test_inconsistent_record_is_not_relabelled_as_a_scientific_result(change):
    retained = panel()
    if change == "positive_hard_zero":
        retained["proposals"][0].update(zero_likelihood=True, log_likelihood=None)
    elif change == "finite_hard_zero":
        retained["proposals"][0]["zero_likelihood"] = True
    elif change == "missing_likelihood":
        retained["proposals"][0]["log_likelihood"] = None
    elif change == "negative_weight":
        retained["posterior"]["weights"][0] = -.1
    elif change == "invalid_target":
        retained["proposals"][0]["targets"]["state"][0] = 1.1
    elif change == "invalid_interval":
        retained["score"]["h"]["component_scores"]["state"]["targets"][0]["central_95_interval"] = [.1, .9]
    elif change == "wrong_interval_flag":
        retained["score"]["h"]["component_scores"]["state"]["targets"][0]["truth_in_interval"] = False
    elif change == "wrong_length":
        retained["posterior"]["weights"].pop()
    elif change == "failed_candidate":
        retained["proposals"][0]["error"] = "ARTIFICIAL_PHYSICAL_FAILURE"
    else:
        retained["posterior"]["status"] = "ZERO_FINITE_SUPPORT"
    row = reader.marginal(retained, "state", 0)
    assert row["classification"] == "UNRESOLVED" and row["error"] == "INVALID_RETAINED_RECORD"


def test_ranges_do_not_fill_holes_or_form_a_joint_support_claim():
    retained = panel([0., 1.] * 16, truth=.5, interval=[0., 1.])
    row = reader.marginal(retained, "recovery", 2)
    assert row["A"]["range"] == [0., 1.] and row["classification"] == "CONTAINED_IN_ORIGINAL_CENTRAL_INTERVAL"
    assert all(proposal["targets"]["recovery"][2] != .5 for proposal in retained["proposals"])
    assert "joint_support" not in row


def test_hard_zero_and_underflow_are_separate_counts():
    retained = panel([.2, .3, .8] + [.5] * 29, interval=[.5, .8])
    retained["proposals"][0].update(log_likelihood=None, zero_likelihood=True)
    retained["proposals"][1]["log_likelihood"] = -1000.
    retained["posterior"]["weights"][:2] = [0., 0.]
    row = reader.marginal(retained, "state", 0)
    assert row["A"] == {"count": 32, "range": [.2, .8]}
    assert row["L"] == {"count": 31, "range": [.3, .8]}
    assert row["W"] == {"count": 30, "range": [.5, .8]}
    assert row["hard_zero_likelihood_count"] == row["finite_log_zero_weight_count"] == 1


def configured_original():
    config = json.loads((ROOT / "configs/physics/t1_h_data_finite_support_readout_design.json").read_text())
    panels = []
    for event in config["panels"]["event_ids"]:
        for design in config["panels"]["design_ids"]:
            row = panel()
            row.update(panel_id=f"{event}:2170:{design}", event_id=event, design_id=design)
            panels.append(row)
    # Earlier records are not inspected by the new late diagnostic.
    panels.insert(0, {"issue_time_s": "1270", "proposals": "MUST_NOT_BE_INSPECTED"})
    return config, {"panels": panels}


def test_exact_56_row_order_and_no_earlier_panel_reanalysis():
    config, original = configured_original()
    rows = reader.rows_from_original(original, config)
    assert len(rows) == 56
    assert [(r["component"], r["target_index"]) for r in rows[:7]] == [
        ("state", 0), ("state", 1), ("state", 2), ("severity", 0), ("recovery", 0), ("recovery", 1), ("recovery", 2)]
    assert rows[0]["event_id"] == "TUNE_00" and rows[-1]["event_id"] == "TUNE_03"
    original["panels"].append(deepcopy(original["panels"][-1]))
    with pytest.raises(ValueError, match="duplicate"):
        reader.rows_from_original(original, config)


def test_current_budget_and_old_completion_receipt_not_old_science_recomputed():
    config, _ = configured_original()
    reader.design_check(config)
    source = config["origin_source_commit"]
    original = {"source_commit": source, "all_requested_checks_passed": True, "error": None}
    receipt = dict(original)
    host = {"source": {"commit": source}, "status": "COMPLETED", "actual_child_exit_code": 0,
        "actual_independent_exit_code": 0, "runtime_and_source_unchanged": True,
        "child_runtime_and_allocation_match": [True, True], "child_inputs_unchanged": [True, True],
        "all_requested_checks_passed": True, "process_record_failure": None}
    reader.completed_origin(original, receipt, host, config)
    host["actual_independent_exit_code"] = 2
    with pytest.raises(ValueError, match="actual-exit"):
        reader.completed_origin(original, receipt, host, config)
    config["budget"]["maximum_independent_wall_seconds"] = 61
    with pytest.raises(ValueError, match="budget"):
        reader.design_check(config)


def test_exact_new_readout_comparison_rejects_one_binary64_change():
    recorded = reader.marginal(panel(), "state", 0)
    altered = deepcopy(recorded)
    altered["truth"] = float.fromhex("0x1.0000000000001p-1")
    with pytest.raises(ValueError, match="mismatch"):
        reader.exact(altered, recorded, "artificial one-ulp changed truth")


@pytest.mark.parametrize("field", ["truth", "central_95_interval"])
def test_nonfinite_unresolved_fields_remain_json_saveable(field):
    retained = panel()
    target = retained["score"]["h"]["component_scores"]["state"]["targets"][0]
    target[field] = float("nan") if field == "truth" else [.1, float("nan")]
    row = reader.marginal(retained, "state", 0)
    assert row["classification"] == "UNRESOLVED" and row["error"] == "INVALID_RETAINED_RECORD"
    assert row[field] is None
    json.dumps(row, allow_nan=False)


def test_analysis_environment_uses_current_allocation_key(monkeypatch):
    monkeypatch.setattr(reader.environment.__globals__["os"], "sched_getaffinity", lambda pid: {23}, raising=False)
    current = reader.environment("ARTIFICIAL_CURRENT_ALLOCATION")
    assert current["analysis_allocation_id"] == "ARTIFICIAL_CURRENT_ALLOCATION"
    assert current["cpu_affinity"] == [23] and "measurement_allocation_id" not in current

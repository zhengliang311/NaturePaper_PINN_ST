"""Artificial retained scalars only; no traffic evidence or numerical rescoring."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location("finite_ranges", Path(__file__).parents[1] / "scripts/read_t1_h_data_finite_support.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def panel(truth=.5):
    values = [.1, .9, .2, .8, .3, .4, .6, .7] + [.5] * 24
    weights = [0.] * 4 + [.01, .49, .49, .01] + [0.] * 24
    proposals = [{"targets": {c: [v] * n for c, n in MODULE.COMPONENTS.items()},
                  "forward_id": f"F{i}", "error": None, "log_prior": 0., "log_proposal": 0.,
                  "log_likelihood": None if i < 2 else -1000., "zero_likelihood": i < 2}
                 for i, v in enumerate(values)]
    score = {c: {"targets": [{"truth": truth, "central_95_interval": [.4, .6],
                              "truth_in_interval": .4 <= truth <= .6} for _ in range(n)]}
             for c, n in MODULE.COMPONENTS.items()}
    return {"panel_id": "TUNE_00:2170:BOUNDARY_COUNTS", "event_id": "TUNE_00",
            "issue_time_s": "2170", "design_id": "BOUNDARY_COUNTS", "error": None,
            "proposals": proposals, "posterior": {"weights": weights, "status": "EVALUABLE"},
            "score": {"h": {"component_scores": score}}}


@pytest.mark.parametrize("truth,category", [(.05, "OUTSIDE_A_RANGE"), (.15, "OUTSIDE_L_RANGE"),
    (.25, "OUTSIDE_W_RANGE"), (.35, "OUTSIDE_ORIGINAL_CENTRAL_INTERVAL"),
    (.5, "CONTAINED_IN_ORIGINAL_CENTRAL_INTERVAL"), (.1, "OUTSIDE_L_RANGE"),
    (.2, "OUTSIDE_W_RANGE"), (.3, "OUTSIDE_ORIGINAL_CENTRAL_INTERVAL"),
    (.4, "CONTAINED_IN_ORIGINAL_CENTRAL_INTERVAL"), (.6, "CONTAINED_IN_ORIGINAL_CENTRAL_INTERVAL"),
    (.7, "OUTSIDE_ORIGINAL_CENTRAL_INTERVAL"), (.8, "OUTSIDE_W_RANGE"), (.9, "OUTSIDE_L_RANGE")])
def test_five_classes_and_inclusive_endpoints(truth, category):
    result = MODULE.marginal_row(panel(truth), "state", 0)
    assert result["classification"] == category and result["error"] is None
    assert result["A"] == {"count": 32, "range": [.1, .9]}
    assert result["L"] == {"count": 30, "range": [.2, .8]}
    assert result["W"] == {"count": 4, "range": [.3, .7]}
    assert result["hard_zero_likelihood_count"] == 2
    assert result["finite_log_zero_weight_count"] == 26


@pytest.mark.parametrize("change", ["hardzero", "negativeweight", "interval", "target", "flag", "short"])
def test_inconsistent_completed_records_remain_unresolved(change):
    row = panel()
    if change == "hardzero": row["posterior"]["weights"][0] = .1
    if change == "negativeweight": row["posterior"]["weights"][4] = -.1
    if change == "interval": row["score"]["h"]["component_scores"]["state"]["targets"][0]["central_95_interval"] = [.1, .9]
    if change == "target": row["proposals"][0]["targets"]["state"][0] = float("nan")
    if change == "flag": row["score"]["h"]["component_scores"]["state"]["targets"][0]["truth_in_interval"] = False
    if change == "short": row["proposals"].pop()
    result = MODULE.marginal_row(row, "state", 0)
    assert result["classification"] == "UNRESOLVED"
    assert result["error"] == "INVALID_RETAINED_RECORD"


def test_empty_retained_sets_are_not_predictions():
    for kind, reason in (("completed", "EMPTY_COMPLETED_RANGE"), ("finite", "EMPTY_FINITE_LOG_RANGE"),
                         ("positive", "EMPTY_POSITIVE_WEIGHT_RANGE")):
        row = panel()
        row["posterior"]["weights"] = [0.] * 32
        if kind == "completed":
            for proposal in row["proposals"]:
                proposal.update(error="artificial unavailable candidate", forward_id=None)
        if kind == "finite":
            for proposal in row["proposals"]:
                proposal.update(zero_likelihood=True, log_likelihood=None)
        result = MODULE.marginal_row(row, "state", 0)
        assert result["classification"] == "UNRESOLVED" and result["error"] == reason
        assert result["W"] == {"count": 0, "range": None}


@pytest.mark.parametrize("field", ["truth", "central_95_interval"])
def test_nonfinite_original_fields_preserve_json_safe_unresolved_rows(field):
    row = panel()
    original = row["score"]["h"]["component_scores"]["state"]["targets"][0]
    original[field] = float("nan") if field == "truth" else [0., float("nan")]
    result = MODULE.marginal_row(row, "state", 0)
    assert result["error"] == "INVALID_RETAINED_RECORD" and result[field] is None
    json.dumps(result, allow_nan=False)


def test_eight_panels_all_seven_marginals_and_no_input_mutation():
    config = {"panels": {"event_ids": [f"TUNE_{i:02d}" for i in range(4)], "issue_time_s": "2170",
                         "design_ids": ["BOUNDARY_COUNTS", "BOUNDARY_COUNTS_AND_TWO_DENSITY_ZONES"],
                         "proposals_per_panel": 32}}
    rows = []
    for event in config["panels"]["event_ids"]:
        for design in config["panels"]["design_ids"]:
            row = panel(); row.update(event_id=event, design_id=design, panel_id=f"{event}:2170:{design}")
            rows.append(row)
    original = deepcopy(rows)
    result = list(MODULE.retained_rows({"panels": rows}, config))
    assert len(result) == len(MODULE.scientific_rows(result)) == 56 and rows == original
    with pytest.raises(ValueError, match="eight"):
        list(MODULE.retained_rows({"panels": rows + [rows[0]]}, config))

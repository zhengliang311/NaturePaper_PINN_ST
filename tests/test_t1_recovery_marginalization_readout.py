"""Finite hand distributions only, without old evidence or traffic evolution."""
from copy import deepcopy
from fractions import Fraction as Q
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import analyze_t1_recovery_marginalization as reader


def design():
    return json.loads((ROOT / "configs/physics/t1_recovery_marginalization_development_design.json").read_text())


def hand_origin(config):
    candidates = [{"candidate_id": f"P_{index:02d}", "parameters": {"a0": "0", "t1_s": "1500"}}
                  for index in range(32)]
    score = {"component_scores": {"state": {"mean_crps": .1}, "severity": {"mean_crps": .2},
                                  "recovery": {"status": "EVALUABLE", "mean_crps": .3, "targets": []}},
             "three_component_crps": .2}
    rows = [{"development_event_id": event, "issue_time_s": "1270", "design_id": scheme,
             "posterior": {"candidate_ids": [c["candidate_id"] for c in candidates],
                           "prior_weights": [1 / 32] * 32, "posterior_weights": [1 / 32] * 32,
                           "effective_support": 32.},
             "observation_panel": {"observations": [{"available_at_s": 1000.}]},
             "evaluation_truth": {"recovery": [0., .5, 1.]},
             "prior_score": deepcopy(score), "posterior_score": deepcopy(score)}
            for event in config["origin"]["development_events"] for scheme in config["observation_designs"]]
    return {"candidates": candidates, "results": rows}


def test_rectangle_areas_match_hand_future_probabilities():
    law = design()["restoration_law"]
    for delta, first, full in ((1050, Q(29, 34), Q(625, 1768)),
                               (1250, Q(1), Q(28, 51)), (1450, Q(1), Q(899, 1224))):
        pending, intermediate, complete = reader.restoration_probabilities(delta, law)
        assert complete == full and intermediate == first - full and pending == 1 - first
    assert reader.restoration_probabilities(0, law) == (1, 0, 0)
    assert reader.restoration_probabilities(2100, law) == (0, 0, 1)


def test_uniform_segment_endpoint_square_crps_and_quantiles():
    distribution = reader.MarginalCDF(["1"], [1.], (0, 1, 0))
    assert distribution.trace(Q(1, 4), "right") == Q(1, 4)
    assert distribution.quantile(Q(1, 40)) == Q(1, 40)
    assert distribution.quantile(Q(39, 40)) == Q(39, 40)
    assert distribution.crps(Q(1, 2)) == Q(1, 12)
    assert distribution.crps(Q(0)) == Q(1, 3)
    assert distribution.mean() == Q(1, 2)


def test_point_masses_and_repeated_initial_losses_preserve_jumps():
    distribution = reader.MarginalCDF(["0", "1", "1"], [1., 1., 2.], (1, 0, 0))
    assert distribution.trace(0, "left") == 0 and distribution.trace(0, "right") == Q(1, 4)
    assert distribution.trace(1, "left") == Q(1, 4) and distribution.trace(1, "right") == 1
    assert distribution.quantile(Q(1, 4)) == 0
    assert distribution.quantile(Q(1, 4) + Q(1, 1000)) == 1
    assert distribution.mean() == Q(3, 4)
    zero = reader.MarginalCDF(["0"], [1.], (Q(1, 3), Q(1, 3), Q(1, 3)))
    assert zero.quantile(Q(39, 40)) == 0 and zero.crps(Q(1, 2)) == Q(1, 2)


def test_mixed_jump_linear_quantile_and_probability_normalization():
    distribution = reader.MarginalCDF(["1"], [.9999999999999999], (Q(1, 4), Q(1, 2), Q(1, 4)))
    assert distribution.quantile(Q(1, 8)) == 0
    assert distribution.quantile(Q(1, 2)) == Q(1, 2)
    assert distribution.quantile(Q(7, 8)) == 1
    assert distribution.crps(Q(1, 2)) == Q(7, 48)


def test_exact_containment_is_not_float_rounding_or_comparison_tolerance():
    config = design()
    # At the first target the upper quantile is the q atom. Binary64 0.1 is
    # strictly above exact 1/10 despite identical serialized float endpoints.
    score = reader.integrated_score(["1/10"], [1.], [.1] * 3, config)
    assert score["targets"][0]["central_95_interval"][1] == .1
    assert Q.from_float(.1) > Q(1, 10)
    assert score["targets"][0]["truth_in_interval"] is False
    # Exercise an exact lower endpoint: zero loss is contained whenever the
    # complete-restoration atom exceeds the declared lower quantile level.
    zeros = reader.integrated_score(["1"], [1.], [0.] * 3, config)
    assert all(row["central_95_interval"][0] == 0. and row["truth_in_interval"] for row in zeros["targets"])


def test_artificial_protocol_event_status_and_missing_support_not_reweighted():
    config, origin = design(), hand_origin(design())
    losses, rows = reader.expected_rows(origin, config)
    aggregate = reader.aggregation(rows, config)
    assert all(event["status"] == "EVALUABLE" for event in aggregate["prior"]["events"])
    readout = {"initial_loss_values": losses, "rows": rows, "aggregation": aggregate}
    assert reader.analyse(origin, readout, config)["all_requested_checks_passed"]
    missing_status = deepcopy(readout)
    del missing_status["aggregation"]["prior"]["events"][0]["status"]
    with pytest.raises(ValueError, match=r"events\[0\] fields"):
        reader.analyse(origin, missing_status, config)
    origin["results"][0]["posterior"]["posterior_weights"] = None
    origin["results"][0]["posterior"]["effective_support"] = None
    origin["results"][0]["posterior_score"] = None
    _losses, changed = reader.expected_rows(origin, config)
    assert changed[0]["conditioned"] is None and changed[0]["unchanged_component_scores"]["conditioned"] is None
    aggregate = reader.aggregation(changed, config)
    assert aggregate["conditioned"]["status"] == "NOT_EVALUABLE"
    assert aggregate["conditioned"]["events"][0]["status"] == "NOT_EVALUABLE"
    assert all(aggregate["conditioned"][key] is None for key in reader.AGGREGATE_FIELDS)


def test_later_issue_cannot_enter_early_marginalization():
    config = design()
    origin = hand_origin(config)
    config["issue_time_s"] = "1470"
    with pytest.raises(ValueError, match="only early causal issue"):
        reader.expected_rows(origin, config)

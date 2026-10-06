"""Artificial records only; no saved physics evidence is read locally."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("recovery_run", ROOT / "scripts/run_t1_recovery_marginalization.py")
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


def fixture():
    config = json.loads((ROOT / "configs/physics/t1_recovery_marginalization_development_design.json").read_text())
    candidates = [{"candidate_id": f"P_{i:02d}", "parameters": {"a0": "0", "t1_s": "1380"}} for i in range(32)]
    score = {"component_scores": {"state": {"mean_crps": .3}, "severity": {"mean_crps": .6},
             "recovery": {"mean_crps": .9, "targets": [{"crps": .9} for _ in range(3)]}}, "three_component_crps": .6}
    rows = []
    for event in config["origin"]["development_events"]:
        for design in config["observation_designs"]:
            rows.append({"development_event_id": event, "issue_time_s": "1270", "design_id": design,
                "observation_panel": {"observations": [{"available_at_s": 1265}]},
                "posterior": {"candidate_ids": [c["candidate_id"] for c in candidates],
                    "prior_weights": [1 / 32] * 32, "posterior_weights": [1 / 32] * 32, "effective_support": 32},
                "evaluation_truth": {"recovery": [0., 0., 0.]}, "prior_score": deepcopy(score), "posterior_score": deepcopy(score)})
    return config, {"source_commit": config["origin"]["source_commit"], "candidates": candidates, "results": rows}


def test_only_early_panels_and_current_scores_are_preserved():
    config, full = fixture()
    full["results"].append({"issue_time_s": "1470"})
    before = deepcopy(full)
    result = runner.construct(full, config)
    assert full == before
    assert len(result["rows"]) == 8
    assert result["rows"][0]["prior"]["sampled_recovery_score"]["mean_crps"] == .9
    assert result["rows"][0]["unchanged_component_scores"]["prior"] == {"state": .3, "severity": .6}
    assert result["aggregation"]["prior"]["sampled_mean_composite_crps"] == pytest.approx(.6)


def test_later_available_observation_is_not_accepted():
    config, full = fixture()
    full["results"][0]["observation_panel"]["observations"][0]["available_at_s"] = 1271
    with pytest.raises(ValueError, match="future observation"):
        runner.construct(full, config)


def test_no_support_is_retained_without_component_reweighting():
    config, full = fixture()
    full["results"][0]["posterior"]["posterior_weights"] = None
    full["results"][0]["posterior"]["effective_support"] = None
    full["results"][0]["posterior_score"] = None
    result = runner.construct(full, config)
    assert result["rows"][0]["conditioned"] is None
    assert result["aggregation"]["conditioned"]["status"] == "NOT_EVALUABLE"
    assert result["aggregation"]["conditioned"]["integrated_mean_composite_crps"] is None


def test_artificial_constructor_output_matches_independent_endpoint_integrals():
    independent_spec = importlib.util.spec_from_file_location(
        "recovery_independent", ROOT / "scripts/analyze_t1_recovery_marginalization.py")
    independent = importlib.util.module_from_spec(independent_spec)
    independent_spec.loader.exec_module(independent)
    config, full = fixture()
    result = runner.construct(full, config)
    assert independent.analyse(full, result, config)["all_requested_checks_passed"] is True

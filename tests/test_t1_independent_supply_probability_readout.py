"""Artificial finite records only; every traffic solver remains uncalled."""
from fractions import Fraction as Q
import json
import math
from pathlib import Path
import sys
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))
import analyze_t1_independent_supply_probability as reader
import run_t1_independent_supply_probability as producer


def designs():
    config = json.loads((ROOT / "configs/physics/t1_independent_supply_probability_development_design.json").read_text())
    base = json.loads((ROOT / config["base_design_path"]).read_text())
    return config, base


def target(value):
    return {"state": [value] * 3, "severity": [value], "recovery": [value] * 3}


def test_exact_parameter_seed_replay_matches_actual_pure_sampler_interface():
    config, base = designs()
    independent = reader.specifications(config, base["horizon_seconds"])
    assert independent == producer.sample_specs(config, Q(base["horizon_seconds"]))
    assert len(independent) == 36
    for spec in independent:
        parameters = spec["parameters"]
        assert 0 <= Q(parameters["a0"]) <= Q(parameters["a1"]) <= 1
        assert 180 <= Q(parameters["t1_s"]) - 1200 <= 1200
        assert 120 <= Q(parameters["t2_s"]) - Q(parameters["t1_s"]) <= 900


def test_one_schedule_reused_without_future_panel_records():
    config, base = designs()
    template = reader.schedule(config)
    assert template == producer.schedule_rows(config)
    stream = [{**row, "value": 0 if row["kind"] == "COUNT_INCREMENT" else .03} for row in template]
    previous = {}
    for issue, expected in zip(config["issue_times_s"], [(15, 24), (23, 37), (51, 84)]):
        for design, count in zip(config["observations"]["designs"], expected):
            panel = reader.panel(stream, config, issue, design, base)
            assert len(panel["observations"]) == count
            assert panel == producer.observation_panel(stream, config, issue, design, base)
            assert all(row["available_at_s"] <= float(issue) for row in panel["observations"] + panel["phase_history"])
            if design in previous:
                assert panel["observations"][:len(previous[design])] == previous[design]
            previous[design] = panel["observations"]


def test_poisson_support_and_density_truncation_normalizer_are_retained():
    row = {"kind": "COUNT_INCREMENT", "value": 0}
    assert reader.log_likelihood([row], [0.], .005, .15) == 0.
    row["value"] = 1
    assert reader.log_likelihood([row], [0.], .005, .15) == -math.inf
    assert reader.log_likelihood([row], [2.], .005, .15) == pytest.approx(math.log(2) - 2)
    density = {"kind": "SPATIAL_MEAN_DENSITY", "value": 0.}
    actual = reader.log_likelihood([density], [0.], .005, .15)
    expected = -math.log(.005) - math.log(2 * math.pi) / 2 + math.log(2)
    assert actual == pytest.approx(expected)
    with pytest.raises(ValueError, match="bounded density"):
        reader.log_likelihood([{**density, "value": .151}], [0.], .005, .15)


def test_particle_zero_support_is_not_rescued_by_epsilon():
    config, base = designs()
    records = [{"candidate_id": "HAND_A"}, {"candidate_id": "HAND_B"}]
    panel = {"issue_time_s": 1270., "observations": [{"kind": "COUNT_INCREMENT", "value": 1}]}
    atoms = [target(0.), target(1.)]
    result = reader.posterior(records, [[0.], [2.]], atoms, panel, config, base)
    assert result["posterior_weights"] == [0., 1.]
    assert result["zero_likelihood_flags"] == [True, False]
    assert result["log_likelihood"][0] is None and result["effective_support"] == 1.
    empty = reader.posterior(records, [[0.], [0.]], atoms, panel, config, base)
    assert empty["status"] == "ZERO_FINITE_SUPPORT"
    assert empty["posterior_weights"] is None and empty["effective_support"] is None
    assert empty["targets_by_candidate"] == atoms


def test_cdf_score_quantiles_and_missing_component_truth():
    score = reader.finite.scores([target(0.), target(1.)], [.5, .5], target(.25))
    assert score["three_component_crps"] == .25
    for component in score["component_scores"].values():
        assert all(row["central_95_interval"] == [0., 1.] and row["truth_in_interval"] for row in component["targets"])
    truth = target(.25)
    truth["recovery"] = None
    missing = reader.finite.scores([target(0.), target(1.)], [.5, .5], truth)
    assert missing["status"] == "NOT_EVALUABLE" and missing["three_component_crps"] is None
    assert missing["semantic_component_weights"] == [1 / 3] * 3


def test_event_first_aggregation_does_not_reweight_a_missing_conditioned_row():
    config, _base = designs()
    score = reader.finite.scores([target(0.), target(1.)], [.5, .5], target(.25))
    rows = [{"development_event_id": f"DEV_{event:02d}", "prior_score": score, "posterior_score": score}
            for event in range(4) for _ in range(6)]
    assert reader.aggregate(rows, config)["conditioned"]["mean_three_component_crps"] == .25
    rows[0]["posterior_score"] = None
    aggregate = reader.aggregate(rows, config)
    assert aggregate["prior"]["status"] == "EVALUABLE"
    assert aggregate["conditioned"]["status"] == "NOT_EVALUABLE"
    assert aggregate["conditioned"]["mean_three_component_crps"] is None
    assert aggregate["conditioned"]["events"][0]["status"] == "NOT_EVALUABLE"
    assert all(event["status"] == "EVALUABLE" for event in aggregate["conditioned"]["events"][1:])


def test_actual_posterior_schema_with_two_hand_particles_without_traffic():
    config, base = designs()
    records = [{"candidate_id": "HAND_A"}, {"candidate_id": "HAND_B"}]
    visible = {"issue_time_s": 1270., "observations": [
        {"kind": "COUNT_INCREMENT", "value": 0},
        {"kind": "SPATIAL_MEAN_DENSITY", "value": .01}]}
    predictions, atoms = [[1., 0.], [.5, .02]], [target(0.), target(1.)]
    independent = reader.posterior(records, predictions, atoms, visible, config, base)
    actual = producer.condition(records, visible, predictions, atoms, config, base)
    reader.equal("two hand particles actual interface", actual, independent)

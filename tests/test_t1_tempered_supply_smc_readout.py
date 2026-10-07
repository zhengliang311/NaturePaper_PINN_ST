"""Artificial latent/likelihood traces only: no traffic or server evidence."""
from copy import deepcopy
from fractions import Fraction as Q
import json
import math
from pathlib import Path
import sys

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))
import analyze_t1_tempered_supply_smc as reader
from cascade_pinn.physics import tempered_supply_smc as core


def artificial_trace(likelihood, n=4, limit=68, initial=None):
    initial = np.random.default_rng(619041).random((n, 5)) if initial is None else np.asarray(initial, float)
    calls, transitions = [], []
    def callback(z):
        row = {"call_index": len(calls) + 1, "latent": z.tolist(), "forward_id": None,
               "means": None, "log_likelihood": None, "zero_likelihood": False, "error": None}
        try:
            value = likelihood(z)
            row.update(log_likelihood=value if math.isfinite(value) else None, zero_likelihood=value == -math.inf)
            calls.append(row)
            return value
        except Exception as exc:
            row["error"] = {"type": type(exc).__name__, "message": str(exc)}
            calls.append(row)
            raise
    result = core.run_tempered_supply_smc(callback, n_particles=n, initial_latents=initial,
        rng=np.random.default_rng(np.random.SeedSequence([619201, n, 0, 0])), evaluation_limit=limit,
        trace_callback=transitions.append)
    return initial, calls, transitions, result, n, limit


def check_trace(fixture):
    initial, calls, transitions, result, n, limit = fixture
    replayed = reader.replay(transitions, calls, n, initial,
        np.random.default_rng(np.random.SeedSequence([619201, n, 0, 0])), limit)
    assert replayed["finished"]
    reader.equal("artificial core interface matches independent replay", replayed["sampler"], result)
    return replayed


def test_prior_mapping_and_prefix_are_independent_exact_arithmetic():
    initial = np.random.default_rng(619041).random((64, 5))
    assert np.array_equal(initial[:32], np.random.default_rng(619041).random((32, 5)))
    for z in initial[:4]:
        assert reader.parameters(z) == core.supply_from_unit_latents(z)
    atom = reader.parameters([.1, .75, .5, .5, .25])
    assert atom["initial_zero_atom"] and Q(atom["a0"]) == 0 and Q(atom["a1"]) == Q(1, 2)


@pytest.mark.parametrize("likelihood", [lambda z: 3., lambda z: -100 * float(z[0]), lambda z: -math.inf])
def test_artificial_constant_multibridge_and_no_support_traces(likelihood):
    check_trace(artificial_trace(likelihood))


def test_hard_zero_update_preserves_ancestry_after_systematic_resampling():
    cube = [[gate, .5, .5, .5, .5] for gate in (.1, .5, .6, .7)]
    result = check_trace(artificial_trace(lambda z: 0. if z[0] < .25 else -math.inf, initial=cube))["sampler"]
    assert result["support_conditioning"]["post_weight_ess"] == 1
    assert result["support_conditioning"]["post_resample_ess"] == 4
    assert result["unique_ancestors"] == 1


@pytest.mark.parametrize("limit", [1, 5])
def test_initial_and_mid_move_budget_stops_retain_actual_calls(limit):
    replayed = check_trace(artificial_trace(lambda z: 0., limit=limit))["sampler"]
    assert replayed["status"] == "BUDGET_STOPPED" and replayed["evaluation_count"] == limit


def test_real_callback_error_is_retained_not_a_zero_likelihood():
    def fail(_z):
        raise RuntimeError("ARTIFICIAL_CALLBACK_FAILURE")
    result = check_trace(artificial_trace(fail))["sampler"]
    assert result["status"] == "UNRESOLVED_LIKELIHOOD" and "ARTIFICIAL_CALLBACK_FAILURE" in result["error"]


@pytest.mark.parametrize("field", ["proposal_raw", "accepted", "ancestors_after", "beta_after"])
def test_reachable_trace_corruption_is_not_numerical_disagreement(field):
    fixture = list(artificial_trace(lambda z: -100 * float(z[0])))
    transitions = deepcopy(fixture[2])
    event = next(row for row in transitions if field in row and row[field] is not None)
    if field == "proposal_raw":
        event[field][0] += .01
    elif field == "accepted":
        event[field] = not event[field]
    elif field == "ancestors_after":
        event[field][0] = 999
    else:
        event[field] += .01
    fixture[2] = transitions
    with pytest.raises(ValueError, match="independent"):
        check_trace(fixture)


def test_marginal_difference_can_fail_without_a_transition_error():
    config = json.loads((ROOT / "configs/physics/t1_tempered_supply_smc_development_design.json").read_text())
    rows = [{"issue_time_s": issue, "design_id": design, "n_particles": n,
             "sampler": {"status": "COMPLETE", "weights": [1.]},
             "targets": [{"state": [value] * 3, "severity": [value], "recovery": [value] * 3}]}
            for issue in config["issue_times_s"] for design in config["observation_designs"]
            for n, value in ((32, 0.), (64, .1))]
    compared = reader.compare_marginals(rows, config)
    assert len(compared) == 6 and all(r["status"] == "EVALUABLE" and not r["agreement"] for r in compared)
    assert all(t["wasserstein_1"] == .1 for r in compared for t in r["targets"])
    assert sum(len(r["targets"]) for r in compared) == 42


def test_zero_callback_and_failed_forward_remain_separate():
    key = ("1270", "BOUNDARY_COUNTS")
    latent = [.1, .5, .5, .5, .5]
    cache = {"F00000": {"parameters": reader.parameters(latent), "error": None, "means": {key: [0.]}}}
    row = {"call_index": 1, "latent": latent, "forward_id": "F00000", "means": [0.],
           "log_likelihood": None, "zero_likelihood": True, "error": None}
    assert reader.verify_calls([row], cache, {"observations": [{"kind": "COUNT_INCREMENT", "value": 1}]}, key, .005, .15) == [row]
    row["zero_likelihood"] = False
    with pytest.raises(ValueError, match="exact zero"):
        reader.verify_calls([row], cache, {"observations": [{"kind": "COUNT_INCREMENT", "value": 1}]}, key, .005, .15)


def test_complete_panel_prefix_in_partial_allocation_keeps_targets_without_scores():
    config = json.loads((ROOT / "configs/physics/t1_tempered_supply_smc_development_design.json").read_text())
    population = json.loads((ROOT / "configs/physics/t1_independent_supply_probability_development_design.json").read_text())
    base = json.loads((ROOT / population["base_design_path"]).read_text())
    initial, calls, trace, sampler, n, _limit = artificial_trace(lambda z: 0., n=32, limit=544)
    issue, design = "1270", "BOUNDARY_COUNTS"
    panel_id, key = f"TUNE_00:{issue}:{design}:N32", (issue, design)
    cache, physical = {}, {}
    target = {"state": [.1, .2, .3], "severity": [.4], "recovery": [.3, .2, .1]}
    for call in calls:
        p = reader.parameters(call["latent"])
        physical_key = reader.key_of(p)
        if physical_key not in physical:
            identifier = f"F{len(cache):05d}"
            physical[physical_key] = identifier
            cache[identifier] = {"parameters": p, "error": None, "means": {key: []}, "targets": {issue: target}}
        call.update(panel_id=panel_id, forward_id=physical[physical_key], means=[])
    row = {"panel_id": panel_id, "event_id": "TUNE_00", "issue_time_s": issue, "design_id": design,
           "n_particles": n, "initial_seed": 619041, "move_seed": [619201, n, 0, 0], "issue_index": 0, "design_index": 0,
           "sampler": sampler, "forward_ids": [physical[reader.key_of(reader.parameters(z))] for z in sampler["latents"]],
           "targets": [target] * n, "score": None}
    full = {"panels": [row], "likelihood_callback_count": len(calls)}
    rows, count, transitions = reader.analyse_panels(full, config, {key: {"observations": []}}, {}, cache,
        iter([(panel_id, calls)]), iter([(panel_id, trace)]), base, population)
    assert rows == [row] and count == 64 and transitions == 68
    assert row["score"] is None and len(row["targets"]) == 32


def test_local_server_entry_cannot_read_actual_traffic(monkeypatch):
    monkeypatch.setattr(reader.platform, "system", lambda: "Windows")
    with pytest.raises(RuntimeError, match="admitted server allocation"):
        reader.run(type("Args", (), {"allocation_id": "ARTIFICIAL"})())

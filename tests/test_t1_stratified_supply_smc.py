"""Artificial finite likelihoods and in-memory adapters; no traffic evolution."""
from fractions import Fraction as Q
import io
import json
import math
from pathlib import Path
import sys

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from cascade_pinn.physics.stratified_supply_smc import (
    BRANCHES, combine_branch_evidence, log_normalizing_increment,
    run_branch_smc, supply_from_branch_latents,
)
import cascade_pinn.physics.stratified_supply_smc as core
import run_t1_stratified_supply_smc as entry


def branch(branch_id="ZERO", likelihood=lambda z: -2., limit=136, initial=None, rng=None, trace=None):
    dimension = 3 if branch_id == "ZERO" else 4
    if initial is None:
        initial = np.random.default_rng(17).random((8, dimension))
    return run_branch_smc(likelihood, branch_id=branch_id, n_particles=len(initial),
        initial_latents=initial, rng=np.random.default_rng(29) if rng is None else rng,
        evaluation_limit=limit, trace_callback=None if trace is None else trace.append)


def test_branch_coordinates_retain_original_conditional_law():
    zero = supply_from_branch_latents("ZERO", [0., .5, 1.])
    positive = supply_from_branch_latents("POSITIVE", [.25, 0., .5, 1.])
    assert zero == {"onset_s": "1200", "a0": "0", "t1_s": "1380", "a1": "1/2", "t2_s": "2280"}
    assert positive == {"onset_s": "1200", "a0": "1/4", "t1_s": "1380", "a1": "5/8", "t2_s": "2280"}
    assert list(zero) == ["onset_s", "a0", "t1_s", "a1", "t2_s"]


@pytest.mark.parametrize("name,values", [("ZERO", [.1] * 4), ("POSITIVE", [.1] * 3),
                                          ("ZERO", [.1, .2, 1.1]), ("ZERO", [.1, np.nan, .3])])
def test_invalid_branch_input_is_not_a_likelihood(name, values):
    with pytest.raises(ValueError):
        supply_from_branch_latents(name, values)


def test_scalar_initial_seed_and_32_particle_prefix():
    prepared = entry.initial_branch_particles()
    rng = np.random.default_rng(619041)
    assert np.array_equal(prepared["ZERO"], rng.random((64, 3)))
    assert np.array_equal(prepared["POSITIVE"], rng.random((64, 4)))
    assert np.array_equal(prepared["ZERO"][:32], entry.initial_branch_particles()["ZERO"][:32])


def test_log_increment_is_stable_and_uses_old_normalized_weights():
    expected = -1000 + math.log(.25 + .75 * math.exp(-1))
    assert log_normalizing_increment([.25, .75], [-1000., -1001.], 1.) == pytest.approx(expected)


def test_constant_likelihood_has_known_evidence_after_completed_move():
    trace = []
    result = branch(trace=trace)
    assert result["status"] == "COMPLETE" and result["beta"] == 1
    assert result["log_evidence"] == pytest.approx(-2)
    assert result["evaluation_count"] == 16 and result["moves_attempted"] == result["moves_accepted"] == 8
    assert result["ess"] == pytest.approx(8)
    assert [r["sequence"] for r in trace] == list(range(len(trace)))
    assert len([r for r in trace if r["event"] == "finish"]) == 1


def test_mixture_mass_is_prior_mass_times_evidence_not_equal_branches():
    combined = combine_branch_evidence({"ZERO": branch(likelihood=lambda z: -1),
                                       "POSITIVE": branch("POSITIVE", lambda z: -3)})
    expected_zero = .25 * math.exp(-1) / (.25 * math.exp(-1) + .75 * math.exp(-3))
    assert combined["branch_mass"]["ZERO"] == pytest.approx(expected_zero)
    assert math.fsum(combined["weights"]) == pytest.approx(1.)
    assert math.fsum(combined["weights"][:8]) == pytest.approx(expected_zero)


def test_initial_hard_zero_support_fraction_enters_evidence():
    initial = np.array([[.1, .2, .3], [.2, .3, .4], [.7, .8, .9], [.8, .7, .6]])
    trace = []
    result = branch(likelihood=lambda z: 0. if z[0] < .5 else -math.inf, initial=initial, trace=trace)
    assert result["status"] == "COMPLETE"
    assert result["log_evidence"] == pytest.approx(math.log(.5))
    support = next(r for r in trace if r["event"] == "support_conditioning")
    assert support["zero_count"] == 2 and support["weights_after"] == [.5, .5, 0., 0.]
    assert result["positive_weight_particles"] == result["positive_weight_unique_ancestors"] == 2
    assert result["positive_weight_unique_supply_parameters"] <= result["unique_supply_parameters"]


def test_empty_particle_support_does_not_prove_zero_physical_branch_evidence():
    zero = branch(likelihood=lambda z: -math.inf)
    assert zero["status"] == "NO_SUPPORT" and zero["log_evidence"] is None
    assert not zero["evidence_estimable"] and zero["evaluation_count"] == 8
    mixed = combine_branch_evidence({"ZERO": zero, "POSITIVE": branch("POSITIVE")})
    assert mixed["branch_mass"] is None and mixed["weights"] is None


def test_beta_one_with_unfinished_move_is_partial():
    trace = []
    result = branch(limit=8, trace=trace)
    assert result["status"] == "BUDGET_STOPPED" and result["beta"] == 1
    assert not result["evidence_estimable"] and result["moves_attempted"] == 0
    event = next(r for r in trace if r["event"] == "move")
    assert event["status"] == "BUDGET_NOT_ATTEMPTED" and event["proposal_latent"] is None


def test_sixteen_unclosed_bridges_retain_tempered_not_full_evidence(monkeypatch):
    monkeypatch.setattr(core, "next_tempering_beta", lambda beta, weights, values: beta + .001)
    result = branch()
    assert result["status"] == "UNRESOLVED_BRIDGE_LIMIT"
    assert result["beta"] == pytest.approx(.016)
    assert len(result["bridges"]) == 16 and result["evaluation_count"] == 136
    assert not result["evidence_estimable"]


def test_initial_callback_exception_retains_evaluated_flags():
    calls = 0
    def likelihood(z):
        nonlocal calls
        calls += 1
        if calls == 3:
            raise RuntimeError("artificial callback failure")
        return 0.
    result = branch(likelihood=likelihood)
    assert result["status"] == "UNRESOLVED_LIKELIHOOD" and result["evaluation_count"] == 3
    assert result["evaluated_flags"] == [True, True, False, False, False, False, False, False]


@pytest.mark.parametrize("bad", [math.nan, math.inf])
def test_non_likelihood_values_are_not_hard_zero(bad):
    result = branch(likelihood=lambda z: bad)
    assert result["status"] == "UNRESOLVED_LIKELIHOOD"
    assert result["zero_likelihood_flags"] == [False] * 8


class RejectingDraws:
    def random(self, size=None):
        return .99 if size is None else np.full(size, .99)

    def normal(self, mean, sigma, size):
        assert (mean, sigma) == (0., .1)
        return np.linspace(.11, .23, size)


def test_reflected_coordinate_kernel_and_rejection_leave_current_state():
    initial = np.full((4, 3), .4)
    trace = []
    result = branch(likelihood=lambda z: 0. if np.array_equal(z, initial[0]) else -100,
                    initial=initial, rng=RejectingDraws(), trace=trace)
    assert result["status"] == "COMPLETE" and result["moves_accepted"] == 0
    assert np.array_equal(result["latents"], initial)
    for row in (r for r in trace if r["event"] == "move"):
        assert row["proposal_latent"] == pytest.approx((initial[0] + np.linspace(.11, .23, 3)).tolist())
        assert row["log_prior_ratio"] == row["log_proposal_ratio"] == 0
        assert row["log_ratio"] == -100 and not row["accepted"]


class UniformDraws:
    def random(self, size=None):
        return .01 if size is None else np.full(size, .9)


def test_independent_prior_uniform_component_has_zero_density_ratio():
    trace = []
    result = branch("POSITIVE", rng=UniformDraws(), trace=trace)
    assert result["status"] == "COMPLETE" and result["moves_accepted"] == 8
    for row in (r for r in trace if r["event"] == "move"):
        assert row["kernel"] == "INDEPENDENT_UNIFORM" and row["proposal_latent"] == [.9] * 4
        assert row["log_proposal_ratio"] == row["log_prior_ratio"] == 0.


def test_reflected_gaussian_image_density_is_symmetric_at_cube_faces():
    def density(y, x):
        return math.fsum(math.exp(-((y - x + 2 * k) / .1) ** 2 / 2)
                         + math.exp(-((y + x + 2 * k) / .1) ** 2 / 2) for k in range(-10, 11))
    for x, y in [(0., .03), (.96, .99), (.15, .3)]:
        assert density(y, x) == pytest.approx(density(x, y), rel=1e-12)


def test_prefix_tuple_ignores_only_not_yet_visible_supply_stages():
    first = supply_from_branch_latents("ZERO", [.2, .4, .6])
    second = supply_from_branch_latents("ZERO", [.8, .9, .1])
    assert entry.prefix_key(first, Q(1260)) == entry.prefix_key(second, Q(1260))
    assert entry.physical_key(first) != entry.physical_key(second)
    assert entry.prefix_key(first, Q(2160)) != entry.prefix_key(second, Q(2160))


class ArtificialCache:
    def __init__(self, streams, no_support=False):
        self.streams, self.no_support = streams, no_support
        self.prefix_cost = self.full_cost = 0.
        self.forecasts = 0
        self.population = {"population": {"onset_s": "1200"}}

    def callback(self, panel_id, branch, issue, scheme):
        index = 0
        def likelihood(latent):
            nonlocal index
            self.streams.append("likelihood", {"panel_id": panel_id, "branch_id": branch, "call_index": index})
            index += 1
            return -math.inf if self.no_support else 0.
        return likelihood

    def forecast(self, parameters, issue, panel_id):
        self.forecasts += 1
        return "FAKE_FINITE_TARGET", {"state": [0., 0., 0.], "severity": [0.], "recovery": [0., 0., 0.]}


def artificial_panel(no_support=False):
    handles = {k: io.StringIO() for k in ("forward", "likelihood", "transition")}
    streams = entry.EvidenceStreams(handles)
    cache = ArtificialCache(streams, no_support)
    config = {"event_id": "TUNE_00", "issue_times_s": ["1270", "1470", "2170"],
              "observation_designs": ["BOUNDARY_COUNTS", "BOUNDARY_COUNTS_AND_TWO_DENSITY_ZONES"]}
    row = entry.construct_panel(cache, streams, config, entry.initial_branch_particles(), "P000", 0, 0, 4)
    return row, cache, handles


def test_closed_panel_forecasts_only_completed_mixed_branches():
    row, cache, handles = artificial_panel()
    assert row["status"] == "COMPLETE" and cache.forecasts == 8
    assert row["posterior"]["branch_mass"] == pytest.approx({"ZERO": .25, "POSITIVE": .75})
    assert len(row["posterior"]["targets"]) == len(row["posterior"]["weights"]) == 8
    assert row["stream_ranges"]["likelihood"] == [0, 16]
    transition_rows = list(map(json.loads, handles["transition"].getvalue().splitlines()))
    assert all(r["panel_id"] == "P000" for r in transition_rows)
    assert row["stream_ranges"]["transition"][1] == len(transition_rows)


def test_unresolved_branch_does_not_generate_a_mixed_posterior_forecast():
    row, cache, _handles = artificial_panel(no_support=True)
    assert row["status"] == "PARTIAL" and cache.forecasts == 0
    assert row["posterior"]["targets"] == [] and row["posterior"]["weights"] is None


def test_failed_callback_stops_later_branch_without_forecast_or_rescue():
    handles = {k: io.StringIO() for k in ("forward", "likelihood", "transition")}
    streams = entry.EvidenceStreams(handles)
    cache = ArtificialCache(streams)
    invoked = []
    def callback(panel, branch, issue, scheme):
        invoked.append(branch)
        def failing(z):
            raise RuntimeError("artificial physical failure")
        return failing
    cache.callback = callback
    config = {"event_id": "TUNE_00", "issue_times_s": ["1270", "1470", "2170"],
              "observation_designs": ["BOUNDARY_COUNTS", "BOUNDARY_COUNTS_AND_TWO_DENSITY_ZONES"]}
    row = entry.construct_panel(cache, streams, config, entry.initial_branch_particles(), "P000", 0, 0, 4)
    assert invoked == ["ZERO"] and cache.forecasts == 0
    assert row["status"] == "PARTIAL" and row["error"] is not None
    assert row["branches"]["ZERO"]["status"] == "UNRESOLVED_LIKELIHOOD"


def test_current_config_matches_fixed_new_budget_and_method():
    config = json.loads((ROOT / "configs/physics/t1_stratified_supply_smc_development_design.json").read_text())
    entry.check_design(config)
    config["budget"]["maximum_constructor_wall_seconds"] = 5401
    with pytest.raises(ValueError):
        entry.check_design(config)

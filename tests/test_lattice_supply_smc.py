"""Artificial likelihoods only: no traffic trajectories or real observations."""
from fractions import Fraction
import math

import numpy as np
import pytest

from cascade_pinn.physics.lattice_supply_smc import (
    M, combine_branch_evidence, domain_mass, initial_branch_lattice,
    lattice_bounds, run_lattice_branch,
)


def run(callback=lambda z: 0., *, bounds=None, lattice=None, budget=100, rng=None, trace=None):
    bounds = np.array([M] * 3 if bounds is None else bounds, dtype=np.int64)
    lattice = np.array([[M // 2] * 3] * 2 if lattice is None else lattice, dtype=np.int64)
    return run_lattice_branch(callback, branch_id="ZERO", n_particles=len(lattice),
                              rng=np.random.default_rng(83) if rng is None else rng,
                              evaluation_limit=budget, initial_lattice=lattice, bounds=bounds,
                              trace_callback=None if trace is None else trace.append)


def test_exact_late_mass_and_no_early_visibility():
    k = (13 * M + 84) // 85
    assert lattice_bounds("ZERO", 2170).tolist() == [k, M, M]
    for issue in (1270, 1470):
        assert lattice_bounds("ZERO", issue).tolist() == [M] * 3
    assert lattice_bounds("POSITIVE", 2170).tolist() == [M] * 4
    mass = domain_mass([k, M, M])
    assert Fraction(mass["numerator"], mass["denominator"]) == Fraction(k, M)
    assert Fraction(k - 1, M) < Fraction(13, 85) <= Fraction(k, M)


def test_initial_integer_draw_order_and_prefix():
    actual = initial_branch_lattice(2170)
    rng = np.random.default_rng(619041)
    for branch in ("ZERO", "POSITIVE"):
        expected = np.column_stack([rng.integers(0, int(b), size=64, dtype=np.int64)
                                    for b in lattice_bounds(branch, 2170)])
        np.testing.assert_array_equal(actual[branch], expected)
        np.testing.assert_array_equal(actual[branch][:32], expected[:32])
        assert np.all(actual[branch] / M < 1)


def test_small_lattice_kernel_symmetry_with_rejected_boundaries():
    # Explicit finite transition matrix, including local rejection and global refresh.
    size = 13
    width = size // 10
    kernel = np.full((size, size), Fraction(1, 10 * size), dtype=object)
    for old in range(size):
        for delta in range(-width, width + 1):
            proposed = old + delta
            new = proposed if 0 <= proposed < size else old
            kernel[old, new] += Fraction(9, 10 * (2 * width + 1))
    assert all(sum(row) == 1 for row in kernel)
    np.testing.assert_array_equal(kernel, kernel.T)


def test_constant_likelihood_retains_domain_evidence():
    k = (13 * M + 84) // 85
    seen, trace = [], []
    result = run(lambda z: seen.append(z.copy()) or math.log(.4), bounds=[k, M, M],
                 lattice=[[k // 2, M // 2, M // 2]] * 2, trace=trace)
    assert result["status"] == "COMPLETE"
    assert result["log_evidence"] == pytest.approx(math.log(k / M) + math.log(.4))
    assert all(0 <= z[0] < k / M for z in seen)
    assert result["bridges"][0]["moves_completed"] == 6
    assert result["moves_attempted"] == 6
    assert [e["coordinate_index"] for e in trace if e["event"] == "move"] == [0, 1, 2, 0, 1, 2]
    assert [e["sequence"] for e in trace] == list(range(len(trace)))


def test_residual_zero_support_mass_is_counted_once():
    result = run(lambda z: 0. if z[1] >= .5 else -math.inf,
                 bounds=[M // 2, M, M], lattice=[[M // 4, M // 4, 0], [M // 4, 3 * M // 4, 0]])
    assert result["status"] == "COMPLETE"
    assert result["log_evidence"] == pytest.approx(math.log(.5) + math.log(.5))
    assert result["support_conditioning"]["zero_count"] == 1


def test_original_branch_mass_is_retained():
    result = combine_branch_evidence({
        "ZERO": {"status": "COMPLETE", "log_evidence": math.log(.5), "weights": [1.]},
        "POSITIVE": {"status": "COMPLETE", "log_evidence": 0., "weights": [1.]},
    })
    assert result["branch_mass"]["ZERO"] == pytest.approx(1 / 7)


def test_no_support_is_unresolved_not_zero_evidence():
    result = run(lambda z: -math.inf)
    assert result["status"] == "NO_SUPPORT"
    assert result["log_evidence"] is None
    assert result["evidence_estimable"] is False
    assert result["moves_attempted"] == 0


def test_beta_one_without_complete_sweep_is_budget_stopped():
    trace = []
    result = run(budget=2, trace=trace)
    assert result["beta"] == 1.
    assert result["status"] == "BUDGET_STOPPED"
    assert result["evidence_estimable"] is False
    assert result["bridges"][0]["moves_completed"] < result["bridges"][0]["moves_expected"]
    assert any(e.get("status") == "BUDGET_NOT_ATTEMPTED" for e in trace)


class OutwardOnly:
    def __init__(self):
        self.uniform_calls = 0

    def random(self):
        self.uniform_calls += 1
        return .5

    def integers(self, low, high):
        return low


def test_out_of_bounds_does_not_call_likelihood_or_accept_rng():
    rng = OutwardOnly()
    trace = []
    result = run(lattice=[[0, 0, 0]] * 2, budget=2, rng=rng, trace=trace)
    assert result["status"] == "COMPLETE"
    assert result["evaluation_count"] == 2
    assert result["out_of_bounds_rejections"] == 6
    assert rng.uniform_calls == 6
    moves = [e for e in trace if e["event"] == "move"]
    assert all(e["status"] == "OUT_OF_BOUNDS" and e["accept_uniform"] is None for e in moves)


@pytest.mark.parametrize("invalid", [math.nan, math.inf])
def test_invalid_likelihood_retains_error(invalid):
    result = run(lambda z: invalid)
    assert result["status"] == "UNRESOLVED_LIKELIHOOD"
    assert result["evaluation_count"] == 1
    assert result["evaluated_flags"] == [False, False]


def test_actual_callback_cap_is_never_exceeded():
    calls = []
    result = run(lambda z: calls.append(z.copy()) or -10 * float(z[0]), budget=5)
    assert len(calls) == result["evaluation_count"] <= 5
    assert result["status"] == "BUDGET_STOPPED"

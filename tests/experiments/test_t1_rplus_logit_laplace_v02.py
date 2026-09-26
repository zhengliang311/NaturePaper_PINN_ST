"""Zero-traffic checks of the R+ logit-space 4D-Var prototype."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np
from scipy.optimize import minimize


MODULE_PATH = (
    Path(__file__).resolve().parents[2]
    / "scripts/experiments/t1_rplus_logit_laplace_v02.py"
)
specification = importlib.util.spec_from_file_location("rplus_logit_laplace_v02", MODULE_PATH)
assert specification is not None and specification.loader is not None
MODULE = importlib.util.module_from_spec(specification)
specification.loader.exec_module(MODULE)


def test_uniform_x_prior_has_finite_logit_mode_and_half_identity_hessian() -> None:
    objective = lambda z: MODULE.logit_negative_log_posterior(z, lambda _x: 0.0)
    start = MODULE.normalized_to_logit(np.asarray([0.1, 0.4, 0.8]))
    fitted = minimize(objective, start, method="L-BFGS-B", jac="2-point")
    assert fitted.success
    assert np.allclose(fitted.x, np.zeros(3), atol=1e-5)
    hessian_calls: list[np.ndarray] = []

    def counted_objective(z: np.ndarray) -> float:
        hessian_calls.append(z.copy())
        return objective(z)

    hessian = MODULE.central_difference_hessian_logit_3d(
        counted_objective, np.zeros(3), step=0.01
    )
    assert len(hessian_calls) == 19
    assert np.allclose(hessian, 0.5 * np.eye(3), atol=5e-6, rtol=0.0)


def test_boundary_tending_likelihood_has_finite_mode_and_mapped_draws() -> None:
    def negative_log_likelihood(x: np.ndarray) -> float:
        return 200.0 * (x[0] - 1.0) ** 2 + 10.0 * np.sum((x[1:] - 0.5) ** 2)

    objective = lambda z: MODULE.logit_negative_log_posterior(
        z, negative_log_likelihood
    )
    start = MODULE.normalized_to_logit(np.asarray([0.25, 0.5, 0.5]))
    fitted = minimize(objective, start, method="L-BFGS-B", jac="2-point")
    assert fitted.success
    assert np.all(np.isfinite(fitted.x))
    hessian = MODULE.central_difference_hessian_logit_3d(
        objective, fitted.x, step=0.01
    )
    result = MODULE.logit_laplace_draws(
        fitted.x, hessian, draw_count=512, rng=np.random.default_rng(33)
    )
    assert 0.9 < result["mode_normalized"][0] < 1.0
    assert np.all(result["hessian_eigenvalues"] > 0.0)
    assert result["parameters"].shape == (512, 3)
    assert np.all((result["parameters"] > 0.0) & (result["parameters"] < 1.0))
    assert result["laplace_proposal_count"] == 512


def test_logit_objective_can_use_the_existing_capped_objective_interface() -> None:
    old_runner_path = (
        Path(__file__).resolve().parents[2]
        / "scripts/experiments/run_t1_probabilistic_rplus_rg5_rw8_v01.py"
    )
    old_specification = importlib.util.spec_from_file_location(
        "rplus_v01_cap_interface", old_runner_path
    )
    assert old_specification is not None and old_specification.loader is not None
    old_runner = importlib.util.module_from_spec(old_specification)
    old_specification.loader.exec_module(old_runner)
    objective = lambda z: MODULE.logit_negative_log_posterior(
        z, lambda x: 3.0 * float(np.sum((x - 0.6) ** 2))
    )
    capped = old_runner.CappedObjective(objective, call_cap=23)
    _ = minimize(
        capped,
        MODULE.normalized_to_logit(np.asarray([0.3, 0.4, 0.5])),
        method="L-BFGS-B",
        jac="2-point",
        options={"maxiter": 3},
    )
    best_logit, best_value = capped.best_evaluated()
    assert 0 < capped.call_count <= 23
    assert np.isfinite(best_value)
    best_normalized = MODULE.logit_to_normalized(best_logit)
    assert np.all((best_normalized > 0.0) & (best_normalized < 1.0))

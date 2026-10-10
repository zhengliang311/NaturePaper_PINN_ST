"""Interior weak entropy quadrature for a proposed neural traffic density.

The caller supplies a nonnegative C1 test function compactly supported inside
one homogeneous road rectangle, away from signals and point constraints.
Boundary samples being zero are a necessary numerical check, not proof of that
functional support. No neural model, optimizer or traffic solver is owned here.
This NumPy interface is for artificial fixtures and independent readout only.
Its Python float return is not a Torch differentiable training loss; training
must evaluate the same integral with connected Torch operations.
Rectangular vehicle balance already exists in
``pinn_moving_shock_vertical_slice_v01.control_volume_mass_residuals_from_faces``.
"""
from __future__ import annotations

import math

import numpy as np

from .fundamental_diagram import TriangularFundamentalDiagram


def interior_kruzkov_entropy_integral(
    fd: TriangularFundamentalDiagram, *, density, k: float, test_function,
    test_time_derivative, test_space_derivative, area_weights, boundary_test_values,
) -> float:
    """Return signed integral of ``eta_k*phi_t + q_k*phi_x``.

    ``eta_k=abs(rho-k)`` and ``q_k=sign(rho-k)*(f(rho)-f(k))``.
    For an entropy solution and the declared interior test function this is
    nonnegative, since ``partial_t eta_k + partial_x q_k <= 0``. Weights already
    include physical dt*dx and must not receive a second rectangle scaling.
    Arrays contain quadrature samples only; no derivative is inferred here.
    This is a single sampled integral, not all-k or network entropy validation.
    """
    rho = np.asarray(density, dtype=float)
    phi = np.asarray(test_function, dtype=float)
    phi_t = np.asarray(test_time_derivative, dtype=float)
    phi_x = np.asarray(test_space_derivative, dtype=float)
    weights = np.asarray(area_weights, dtype=float)
    boundary = np.asarray(boundary_test_values, dtype=float)
    if (rho.size == 0 or not all(a.shape == rho.shape for a in (phi, phi_t, phi_x, weights))
            or not all(np.all(np.isfinite(a)) for a in (rho, phi, phi_t, phi_x, weights))):
        raise ValueError("finite quadrature density, test values, derivatives and weights must share shape")
    if np.any(phi < 0):
        raise ValueError("Kruzkov weak entropy needs a nonnegative test function")
    if boundary.size == 0 or not np.all(np.isfinite(boundary)) or np.any(boundary != 0):
        raise ValueError("the compact interior test must vanish on the rectangle boundary")
    if np.any(weights < 0) or not np.any(weights > 0):
        raise ValueError("physical quadrature weights must be nonnegative with positive total area")
    k = float(k)
    if not math.isfinite(k) or not 0 <= k <= fd.jam_density:
        raise ValueError("entropy level must lie in the physical density interval")
    flux, flux_k = fd.flux(rho), float(fd.flux(k))
    eta = np.abs(rho - k)
    entropy_flux = np.sign(rho - k) * (flux - flux_k)
    return math.fsum(map(float, (weights * (eta * phi_t + entropy_flux * phi_x)).flat))

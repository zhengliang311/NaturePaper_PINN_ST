"""Connected Torch quadratures for a proposed neural traffic density.

These finite integrals supply differentiable training terms, not a traffic
solver or a certificate of conservation, entropy admissibility or accuracy.
All quadrature weights already contain physical dx, dt or dx*dt. Integrals
retain their physical units; normalization and optimization belong to the
declared experiment. The unchanged fundamental diagram is supplied explicitly.
"""
from __future__ import annotations

import torch

from .fundamental_diagram import TriangularFundamentalDiagram


def _check_density(fd: TriangularFundamentalDiagram, density: torch.Tensor) -> None:
    if (density.numel() == 0 or not torch.isfinite(density).all()
            or torch.any(density < 0) or torch.any(density > fd.jam_density)):
        raise ValueError("finite density samples must lie in the physical density interval")


def triangular_demand(fd: TriangularFundamentalDiagram, density: torch.Tensor) -> torch.Tensor:
    """Sending flow min(v*rho,C), in vehicles per second."""
    _check_density(fd, density)
    return torch.minimum(fd.free_flow_speed * density, torch.full_like(density, fd.capacity))


def triangular_supply(fd: TriangularFundamentalDiagram, density: torch.Tensor) -> torch.Tensor:
    """Receiving flow min(C,w*(k_j-rho)), in vehicles per second."""
    _check_density(fd, density)
    return torch.minimum(
        torch.full_like(density, fd.capacity),
        fd.congestion_wave_speed * (fd.jam_density - density),
    )


def triangular_flux(fd: TriangularFundamentalDiagram, density: torch.Tensor) -> torch.Tensor:
    """Equilibrium flow, preserving the original triangular diagram."""
    return torch.minimum(triangular_demand(fd, density), triangular_supply(fd, density))


def shared_interface_flow(
    fd: TriangularFundamentalDiagram, left_density: torch.Tensor,
    right_density: torch.Tensor, capacity: torch.Tensor | float,
) -> torch.Tensor:
    """Return min(D(left),S(right),capacity), not an admissible-trace verdict.

    Torch's piecewise derivative is used; no classical Jacobian is asserted at
    limiter ties. The same returned tensor must enter both adjacent balances.
    """
    cap = torch.as_tensor(capacity, dtype=left_density.dtype, device=left_density.device)
    if not torch.isfinite(cap).all() or torch.any(cap < 0) or torch.any(cap > fd.capacity):
        raise ValueError("point or signal capacity must lie in [0, diagram capacity]")
    return torch.minimum(
        torch.minimum(triangular_demand(fd, left_density), triangular_supply(fd, right_density)),
        cap,
    )


def canonical_interface_traces(
    fd: TriangularFundamentalDiagram, left_density: torch.Tensor,
    right_density: torch.Tensor, capacity: torch.Tensor | float,
) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    """Return instantaneous q,left_trace,right_trace with the existing exact ties.

    This is the canonical constrained Riemann map, not full-time trace or germ
    validation. A proposed stationary trace pair can be compared with its map
    separately from its two flux defects. No epsilon changes the active set.
    """
    demand, supply = triangular_demand(fd, left_density), triangular_supply(fd, right_density)
    q = shared_interface_flow(fd, left_density, right_density, capacity)
    critical = torch.full_like(q, fd.critical_density)
    free_root = torch.where(q == fd.capacity, critical, q / fd.free_flow_speed)
    congested_root = torch.where(
        q == fd.capacity, critical, fd.jam_density - q / fd.congestion_wave_speed,
    )
    left_trace = torch.where((left_density <= fd.critical_density) & (q == demand),
                             left_density, congested_root)
    right_trace = torch.where((right_density >= fd.critical_density) & (q == supply),
                              right_density, free_root)
    return q, left_trace, right_trace


def _weights(weights: torch.Tensor, values: torch.Tensor) -> torch.Tensor:
    weights = torch.broadcast_to(weights, values.shape)
    if (not torch.isfinite(weights).all() or torch.any(weights < 0)
            or torch.any(weights.sum(dim=-1) <= 0)):
        raise ValueError("physical quadrature weights need nonnegative values and positive measure")
    return weights


def control_volume_mass_integral(
    fd: TriangularFundamentalDiagram, *, rho_bottom: torch.Tensor, rho_top: torch.Tensor,
    rho_left: torch.Tensor, rho_right: torch.Tensor, space_weights: torch.Tensor,
    time_weights: torch.Tensor, left_flow: torch.Tensor | None = None,
    right_flow: torch.Tensor | None = None,
) -> torch.Tensor:
    """Integrate top-bottom inventory plus right-left passage, in vehicles.

    The last axis holds quadrature nodes; preceding axes identify rectangles.
    Space and time quadratures may use different numbers of nodes. Direct
    boundary flows replace equilibrium flux at external or shared boundaries;
    those supplied tensors remain connected to autograd. No width/height
    multiplier is applied because weights already carry metres and seconds.
    """
    if (rho_bottom.ndim == 0 or rho_left.ndim == 0
            or rho_top.shape != rho_bottom.shape or rho_left.shape != rho_right.shape
            or rho_bottom.shape[:-1] != rho_left.shape[:-1]):
        raise ValueError("top/bottom and left/right faces must share rectangle and node shapes")
    for density in (rho_bottom, rho_top, rho_left, rho_right):
        _check_density(fd, density)
    space = _weights(space_weights, rho_bottom)
    time = _weights(time_weights, rho_left)
    q_left = triangular_flux(fd, rho_left) if left_flow is None else left_flow
    q_right = triangular_flux(fd, rho_right) if right_flow is None else right_flow
    q_left, q_right = torch.broadcast_to(q_left, rho_left.shape), torch.broadcast_to(q_right, rho_right.shape)
    if (not torch.isfinite(q_left).all() or not torch.isfinite(q_right).all()
            or torch.any(q_left < 0) or torch.any(q_right < 0)):
        raise ValueError("boundary flows must be finite and nonnegative")
    return ((rho_top - rho_bottom) * space).sum(dim=-1) + ((q_right - q_left) * time).sum(dim=-1)


def interior_kruzkov_entropy_integral_torch(
    fd: TriangularFundamentalDiagram, *, density: torch.Tensor, k: torch.Tensor | float,
    test_function: torch.Tensor, test_time_derivative: torch.Tensor,
    test_space_derivative: torch.Tensor, area_weights: torch.Tensor,
    boundary_test_values: torch.Tensor,
) -> torch.Tensor:
    """Return signed E_k=sum dx*dt*(|rho-k| phi_t+q_k(rho) phi_x).

    Entropy requires E_k>=0 for the supplied nonnegative compact interior test;
    relu(-E_k) is its defect. The caller owns a C1 test supported away from
    signals and point constraints. Sampled zero boundary values do not prove
    that functional support. A finite family is not an all-test entropy proof.
    The last two axes are time/space nodes; any preceding rectangle axes are
    retained so opposite defects cannot cancel before a per-rectangle penalty.
    """
    _check_density(fd, density)
    arrays = (test_function, test_time_derivative, test_space_derivative, area_weights)
    if density.ndim < 2 or any(a.shape != density.shape or not torch.isfinite(a).all() for a in arrays):
        raise ValueError("finite entropy quadrature samples and weights must share shape")
    if torch.any(test_function < 0):
        raise ValueError("weak entropy needs a nonnegative test function")
    if (boundary_test_values.numel() == 0 or not torch.isfinite(boundary_test_values).all()
            or torch.any(boundary_test_values != 0)):
        raise ValueError("the compact interior test must vanish on the rectangle boundary")
    if torch.any(area_weights < 0) or torch.any(area_weights.sum(dim=(-2, -1)) <= 0):
        raise ValueError("physical area weights must be nonnegative with positive measure")
    level = torch.as_tensor(k, dtype=density.dtype, device=density.device)
    if level.numel() != 1:
        raise ValueError("one physical entropy level is required per integral")
    _check_density(fd, level)
    eta = torch.abs(density - level)
    entropy_flux = torch.sign(density - level) * (
        triangular_flux(fd, density) - triangular_flux(fd, level)
    )
    return (area_weights * (eta * test_time_derivative + entropy_flux * test_space_derivative)).sum(dim=(-2, -1))

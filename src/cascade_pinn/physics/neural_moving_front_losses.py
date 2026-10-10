"""Connected moving-wedge physics terms, not a traffic solver or certification.

The region map is x=t*(a+width*r). Its Jacobian and moving-face velocities
remain Torch tensors, so upstream front geometry receives shape gradients.
Finite quadrature, front and trace terms do not certify the full entropy law.
"""
from __future__ import annotations

import math

import numpy as np
import torch

from .fundamental_diagram import TriangularFundamentalDiagram
from .neural_density_losses import (
    canonical_interface_traces,
    interior_kruzkov_entropy_integral_torch,
    triangular_flux,
)


def reynolds_mass_integral(
    fd: TriangularFundamentalDiagram, *, rho_bottom: torch.Tensor, rho_top: torch.Tensor,
    rho_left: torch.Tensor, rho_right: torch.Tensor, bottom_space_weights: torch.Tensor,
    top_space_weights: torch.Tensor, time_weights: torch.Tensor,
    left_velocity: torch.Tensor, right_velocity: torch.Tensor,
    left_flow: torch.Tensor | None = None, right_flow: torch.Tensor | None = None,
) -> torch.Tensor:
    """Return d inventory + integral[(f-c*rho)_right-(f-c*rho)_left], in veh.

    The final axis contains face nodes. Supplied dx and dt weights already
    carry physical measures; a collapsed t=0 bottom face may have zero width.
    Shared node flows may override equilibrium flux, with trace defects read
    separately. None of the geometry, density or supplied flows is detached.
    """
    left = triangular_flux(fd, rho_left) if left_flow is None else left_flow
    right = triangular_flux(fd, rho_right) if right_flow is None else right_flow
    inventory = ((rho_top * top_space_weights).sum(dim=-1)
                 - (rho_bottom * bottom_space_weights).sum(dim=-1))
    passage = ((right - right_velocity * rho_right
                - left + left_velocity * rho_left) * time_weights).sum(dim=-1)
    return inventory + passage


def front_rankine_hugoniot_residual(
    fd: TriangularFundamentalDiagram, left_density: torch.Tensor,
    right_density: torch.Tensor, speed: torch.Tensor,
) -> torch.Tensor:
    """Signed [f]-speed*[rho], in veh/s, for left/right physical front states."""
    return (triangular_flux(fd, right_density) - triangular_flux(fd, left_density)
            - speed * (right_density - left_density))


def front_entropy_production(
    fd: TriangularFundamentalDiagram, left_density: torch.Tensor,
    right_density: torch.Tensor, speed: torch.Tensor, levels: torch.Tensor,
) -> torch.Tensor:
    """Return [Q_k]-speed*[eta_k], in veh/s; homogeneous entropy requires <=0.

    The final output axis indexes levels. This is for moving road-internal
    fronts, never the active constrained stationary interface at the node.
    """
    left, right = left_density[..., None], right_density[..., None]
    flux_k = triangular_flux(fd, levels)
    q_left = torch.sign(left - levels) * (triangular_flux(fd, left) - flux_k)
    q_right = torch.sign(right - levels) * (triangular_flux(fd, right) - flux_k)
    return q_right - q_left - speed[..., None] * (torch.abs(right - levels) - torch.abs(left - levels))


class NeuralMovingFrontProblem:
    """Six equally weighted finite physics terms on two outgoing neural wedges.

    Four uniform r-cells and four time slabs are sampled with replacement.
    Gauss-two nodes belong to training, not independent physical evaluation.
    The only prescribed states are the model's input far fields and capacity;
    no exact interior density, front speed or reference curve is supplied.
    """

    def __init__(self, *, horizon_s: float = 12.0, quadrature_order: int = 2):
        self.horizon_s = float(horizon_s)
        if not math.isfinite(self.horizon_s) or self.horizon_s <= 0 or quadrature_order != 2:
            raise ValueError("the moving-wedge objective needs positive horizon and Gauss order two")

    def objective(self, model, rng: np.random.Generator, *, batch_per_field: int = 32):
        """Return connected total and mass/entropy/front/trace component means."""
        if batch_per_field < 1 or model.horizon_s != self.horizon_s:
            raise ValueError("positive batches and matching model/problem horizons are required")
        parameter = next(model.parameters())
        def tensor(value):
            return torch.as_tensor(value, dtype=parameter.dtype, device=parameter.device)

        fd, capacity = model.fd, model.fd.capacity
        nodes = tensor([-1 / math.sqrt(3), 1 / math.sqrt(3)])
        tau, dr = (nodes + 1.0) / 2.0, .25
        temporal, spatial = tau.square() * (1.0 - tau).square(), (1.0 - nodes.square()).square()
        phi = temporal[:, None] * spatial[None, :]
        derivative_tau = 2.0 * tau * (1.0 - tau) * (1.0 - 2.0 * tau)
        derivative_r = temporal[:, None] * (-4.0 * nodes * (1.0 - nodes.square()))[None, :] * (2.0 / dr)
        levels = tensor([0.0, fd.critical_density / 2, fd.critical_density,
                         (fd.critical_density + fd.jam_density) / 2, fd.jam_density])
        slabs = rng.integers(0, 4, size=batch_per_field)
        ta, tb = tensor(slabs * self.horizon_s / 4), tensor((slabs + 1) * self.horizon_s / 4)
        dt = tb - ta
        tq = ta[:, None] + dt[:, None] * tau
        node_left = model.wedge_density("left", tq, torch.ones_like(tq))
        node_right = model.wedge_density("right", tq, torch.zeros_like(tq))
        shared, canonical_left, canonical_right = canonical_interface_traces(
            fd, node_left, node_right, model.point_capacity,
        )
        mass_terms, interior_terms, rh_terms, front_entropy_terms = [], [], [], []
        for side in ("left", "right"):
            cell = rng.integers(0, 4, size=batch_per_field)
            rlo, rhi = tensor(cell / 4), tensor((cell + 1) / 4)
            rq = rlo[:, None] + dr * tau
            a, width = model.coefficients(side)
            c_left, c_right = a + width * rlo[:, None], a + width * rhi[:, None]
            bottom = model.wedge_density(side, ta[:, None], rq)
            top = model.wedge_density(side, tb[:, None], rq)
            left = model.wedge_density(side, tq, rlo[:, None])
            right = model.wedge_density(side, tq, rhi[:, None])
            q_left, q_right = triangular_flux(fd, left), triangular_flux(fd, right)
            if side == "left":
                q_right = torch.where(tensor(cell == 3)[:, None].bool(), shared, q_right)
            else:
                q_left = torch.where(tensor(cell == 0)[:, None].bool(), shared, q_left)
            balance = reynolds_mass_integral(
                fd, rho_bottom=bottom, rho_top=top, rho_left=left, rho_right=right,
                bottom_space_weights=(width * dr * ta[:, None] / 2).expand_as(bottom),
                top_space_weights=(width * dr * tb[:, None] / 2).expand_as(top),
                time_weights=(dt[:, None] / 2).expand_as(tq),
                left_velocity=c_left, right_velocity=c_right, left_flow=q_left, right_flow=q_right,
            )
            mass_terms.append((balance / (capacity * dt)).square().mean())
            density = model.wedge_density(side, tq[:, :, None], rq[:, None, :])
            time = tq[:, :, None]
            r_velocity = -(a + width * rq[:, None, :]) / (width * time)
            phi_r = derivative_r.expand_as(density)
            phi_t = derivative_tau[None, :, None] * spatial[None, None, :] / dt[:, None, None]
            phi_t = phi_t + phi_r * r_velocity
            phi_x = phi_r / (width * time)
            area = (width * time * dr * dt[:, None, None] / 4).expand_as(density)
            entropy_terms = []
            for level in levels:
                entropy = interior_kruzkov_entropy_integral_torch(
                    fd, density=density, k=level, test_function=phi.expand_as(density),
                    test_time_derivative=phi_t, test_space_derivative=phi_x,
                    area_weights=area, boundary_test_values=torch.zeros_like(nodes),
                )
                entropy_terms.append((torch.relu(-entropy) / (capacity * dt)).square())
            interior_terms.append(torch.stack(entropy_terms).mean())
            front = model.wedge_density(side, tq, torch.zeros_like(tq) if side == "left" else torch.ones_like(tq))
            outside = torch.full_like(front, model.left_density if side == "left" else model.right_density)
            state_left, state_right = (outside, front) if side == "left" else (front, outside)
            speed = model.front_speed(side)
            rh_terms.append((front_rankine_hugoniot_residual(
                fd, state_left, state_right, speed,
            ) / capacity).square().mean())
            production = front_entropy_production(fd, state_left, state_right, speed, levels)
            front_entropy_terms.append((torch.relu(production) / capacity).square().mean())
        metrics = {
            "mass": torch.stack(mass_terms).mean(),
            "interior_entropy": torch.stack(interior_terms).mean(),
            "front_rh": torch.stack(rh_terms).mean(),
            "front_entropy": torch.stack(front_entropy_terms).mean(),
            "trace_flux": torch.stack((
                ((triangular_flux(fd, node_left) - shared) / capacity).square(),
                ((triangular_flux(fd, node_right) - shared) / capacity).square(),
            )).mean(),
            "trace_density": torch.stack((
                ((node_left - canonical_left) / fd.jam_density).square(),
                ((node_right - canonical_right) / fd.jam_density).square(),
            )).mean(),
        }
        return torch.stack(tuple(metrics.values())).sum(), metrics

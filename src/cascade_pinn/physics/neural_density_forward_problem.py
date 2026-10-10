"""Fixed weak-form objective for a known-supply, four-field neural forward map.

This module samples finite control volumes and returns connected Torch losses.
It performs no optimization, traffic evolution, analytical decoding or data fit.
The finite entropy tests and soft boundary defects are not an accuracy theorem.
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from fractions import Fraction

import numpy as np
import torch

from .fundamental_diagram import TriangularFundamentalDiagram
from .neural_density_losses import (
    canonical_interface_traces,
    control_volume_mass_integral,
    interior_kruzkov_entropy_integral_torch,
    triangular_flux,
)

FIELD_IDS = ("A", "B", "C_UP", "C_DOWN")
LENGTHS_M = {"A": 250.0, "B": 250.0, "C_UP": 125.0, "C_DOWN": 125.0}
FACE_IDS = ("A:left", "A:right", "B:left", "B:right",
            "C_UP:left", "C_UP:right", "C_DOWN:left", "C_DOWN:right")


def _number(value: object) -> float:
    return float(Fraction(str(value)))


def _capacity_stages(stages: Sequence[Mapping[str, object]], horizon: float):
    parsed = tuple((_number(s["start_s"]), _number(s["end_s"]),
                    _number(s["capacity_fraction"])) for s in stages)
    if (not parsed or parsed[0][0] != 0.0 or parsed[-1][1] != horizon
            or any(not all(math.isfinite(x) for x in (a, b, c)) or not a < b
                   or not 0.0 <= c <= 1.0 for a, b, c in parsed)
            or any(left[1] != right[0] for left, right in zip(parsed, parsed[1:]))):
        raise ValueError("capacity stages must continuously cover [0,H] with fractions in [0,1]")
    return parsed


def build_time_knots(
    capacity_stages: Sequence[Mapping[str, object]], *, horizon: float = 5400.0,
    max_width_s: float = 10.0,
) -> np.ndarray:
    """Partition at the regular grid and every signal/capacity switch."""
    if not all(math.isfinite(x) and x > 0 for x in (horizon, max_width_s)):
        raise ValueError("horizon and maximum slab width must be positive and finite")
    stages = _capacity_stages(capacity_stages, horizon)
    knots = {0.0, float(horizon)}
    knots.update(i * max_width_s for i in range(math.ceil(horizon / max_width_s))
                 if i * max_width_s < horizon)
    knots.update(t for start, end, _ in stages for t in (start, end))
    for offset in (0.0, 18.0):
        for cycle in range(-1, math.ceil(horizon / 60.0) + 1):
            for local in (0.0, 26.0):
                switch = 60.0 * cycle + offset + local
                if 0.0 <= switch <= horizon:
                    knots.add(switch)
    return np.asarray(sorted(knots), dtype=np.float64)


class NeuralDensityForwardProblem:
    """Prescribed signals, supply stages and Gauss-two training rectangles.

    Each field has four equal spatial cells. A batch samples time slabs and
    cells uniformly, with replacement. Quadrature weights carry physical
    measures; component means are equally weighted in the objective.
    """

    def __init__(self, capacity_stages: Sequence[Mapping[str, object]], *,
                 horizon_s: float = 5400.0, max_width_s: float = 10.0):
        self.horizon_s = float(horizon_s)
        self.time_knots = build_time_knots(
            capacity_stages, horizon=self.horizon_s, max_width_s=max_width_s,
        )
        self.capacity_stages = _capacity_stages(capacity_stages, self.horizon_s)
        self.fd = TriangularFundamentalDiagram(125.0 / 9.0, 25.0 / 6.0, 3.0 / 20.0)
        self.source_demand = 75.0 / 416.0

    def capacity_fraction(self, times: torch.Tensor) -> torch.Tensor:
        """Right-continuous capacity, retaining the final stage at H."""
        fraction = torch.zeros_like(times)
        for start, end, value in self.capacity_stages:
            mask = (times >= start) & (times < end)
            if end == self.horizon_s:
                mask = mask | (times == end)
            fraction = torch.where(mask, torch.full_like(times, value), fraction)
        return fraction

    def boundary_flows(self, model, times: torch.Tensor) -> dict:
        """Five shared passage flows and defects at the eight physical faces.

        Source/sink ghosts specify reservoir Riemann data, not additional road
        traces: only their physical road side receives flux/trace penalties.
        Penalizing f(source ghost)-q would incorrectly forbid demand rejection.
        """
        sides = {name: (model(name, times, torch.zeros_like(times)),
                        model(name, times, torch.full_like(times, LENGTHS_M[name])))
                 for name in FIELD_IDS}
        ghost_source = torch.full_like(times, self.source_demand / self.fd.free_flow_speed)
        ghost_sink = torch.zeros_like(times)
        def permission(offset):
            return (torch.remainder(times - offset, 60.0) < 26.0).to(times.dtype)

        definitions = (
            ("SOURCE", ghost_source, sides["A"][0], self.fd.capacity),
            ("J1", sides["A"][1], sides["B"][0], self.fd.capacity * permission(0.0)),
            ("J2", sides["B"][1], sides["C_UP"][0], self.fd.capacity * permission(18.0)),
            ("I_INTERNAL", sides["C_UP"][1], sides["C_DOWN"][0],
             self.fd.capacity * self.capacity_fraction(times)),
            ("SINK", sides["C_DOWN"][1], ghost_sink, self.fd.capacity),
        )
        flows, flux_defects, trace_defects = {}, [], []
        for node, left, right, capacity in definitions:
            q, left_trace, right_trace = canonical_interface_traces(self.fd, left, right, capacity)
            flows[node] = q
            if node != "SOURCE":
                flux_defects.append(triangular_flux(self.fd, left) - q)
                trace_defects.append(left - left_trace)
            if node != "SINK":
                flux_defects.append(triangular_flux(self.fd, right) - q)
                trace_defects.append(right - right_trace)
        return {"flows": flows, "face_ids": FACE_IDS,
                "flux_residuals": torch.stack(flux_defects, dim=-1),
                "trace_residuals": torch.stack(trace_defects, dim=-1)}

    def initial_loss(self, model) -> torch.Tensor:
        """Empty initial state at eight interior Gauss points per field."""
        parameter = next(model.parameters())
        nodes = torch.tensor([-1 / math.sqrt(3), 1 / math.sqrt(3)],
                             dtype=parameter.dtype, device=parameter.device)
        losses = []
        for name in FIELD_IDS:
            dx = LENGTHS_M[name] / 4.0
            centres = (torch.arange(4, device=parameter.device, dtype=parameter.dtype) + 0.5) * dx
            positions = centres[:, None] + 0.5 * dx * nodes
            density = model(name, torch.zeros_like(positions), positions)
            losses.append((density / self.fd.jam_density).square().mean())
        return torch.stack(losses).mean()

    def objective(self, model, rng: np.random.Generator, *,
                  batch_per_field: int = 64) -> tuple[torch.Tensor, dict[str, torch.Tensor]]:
        """Return total and five connected dimensionless component means.

        All terms retain autograd; the caller controls training and reporting.
        Entropy is penalized per rectangle and level before any averaging.
        """
        if batch_per_field < 1:
            raise ValueError("each field needs a positive rectangle batch")
        parameter = next(model.parameters())
        def tensor(value):
            return torch.as_tensor(value, dtype=parameter.dtype, device=parameter.device)

        nodes = tensor([-1 / math.sqrt(3), 1 / math.sqrt(3)])
        tau = (nodes + 1.0) / 2.0
        temporal = tau.square() * (1.0 - tau).square()
        spatial = (1.0 - nodes.square()).square()
        phi = temporal[:, None] * spatial[None, :]
        mass_terms, entropy_terms, flux_terms, trace_terms = [], [], [], []
        left_nodes = ("SOURCE", "J1", "J2", "I_INTERNAL")
        right_nodes = ("J1", "J2", "I_INTERNAL", "SINK")
        for field_index, name in enumerate(FIELD_IDS):
            slab = rng.integers(0, len(self.time_knots) - 1, size=batch_per_field)
            cell = rng.integers(0, 4, size=batch_per_field)
            ta, tb = tensor(self.time_knots[slab]), tensor(self.time_knots[slab + 1])
            dt, dx = tb - ta, LENGTHS_M[name] / 4.0
            xa, xb = tensor(cell * dx), tensor((cell + 1) * dx)
            tq = (ta[:, None] + tb[:, None]) / 2.0 + dt[:, None] * nodes / 2.0
            xq = (xa[:, None] + xb[:, None]) / 2.0 + dx * nodes / 2.0
            top = model(name, tb[:, None], xq)
            bottom = model(name, ta[:, None], xq)
            left = model(name, tq, xa[:, None])
            right = model(name, tq, xb[:, None])
            boundary = self.boundary_flows(model, tq)
            q_left = torch.where(
                tensor(cell == 0)[:, None].bool(), boundary["flows"][left_nodes[field_index]],
                triangular_flux(self.fd, left),
            )
            q_right = torch.where(
                tensor(cell == 3)[:, None].bool(), boundary["flows"][right_nodes[field_index]],
                triangular_flux(self.fd, right),
            )
            balance = control_volume_mass_integral(
                self.fd, rho_bottom=bottom, rho_top=top, rho_left=left, rho_right=right,
                space_weights=torch.full_like(xq, dx / 2.0),
                time_weights=dt[:, None].expand_as(tq) / 2.0,
                left_flow=q_left, right_flow=q_right,
            )
            mass_terms.append((balance / (self.fd.jam_density * dx)).square().mean())
            density = model(name, tq[:, :, None], xq[:, None, :])
            phi_t = (2 * tau * (1 - tau) * (1 - 2 * tau))[None, :, None]
            phi_t = phi_t * spatial[None, None, :] / dt[:, None, None]
            phi_x = temporal[None, :, None] * (-4 * nodes * (1 - nodes.square()))[None, None, :]
            phi_x = (phi_x * (2.0 / dx)).expand_as(density)
            area = (dt[:, None, None] * dx / 4.0).expand_as(density)
            violations = []
            for level in (0.0, self.fd.critical_density, self.fd.jam_density):
                entropy = interior_kruzkov_entropy_integral_torch(
                    self.fd, density=density, k=level,
                    test_function=phi.expand_as(density), test_time_derivative=phi_t,
                    test_space_derivative=phi_x, area_weights=area,
                    boundary_test_values=torch.zeros(
                        4, dtype=parameter.dtype, device=parameter.device,
                    ),
                )
                violations.append((torch.relu(-entropy) / (self.fd.jam_density * dx)).square())
            entropy_terms.append(torch.stack(violations).mean())
            flux_terms.append((boundary["flux_residuals"] / self.fd.capacity).square().mean())
            trace_terms.append((boundary["trace_residuals"] / self.fd.jam_density).square().mean())
        metrics = {"mass": torch.stack(mass_terms).mean(),
                   "entropy": torch.stack(entropy_terms).mean(),
                   "initial": self.initial_loss(model),
                   "trace_flux": torch.stack(flux_terms).mean(),
                   "trace_density": torch.stack(trace_terms).mean()}
        return torch.stack(tuple(metrics.values())).sum(), metrics

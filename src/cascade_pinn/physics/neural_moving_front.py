"""Neural density on two outgoing wedges after one local capacity reduction.

This representation is limited to a strict upstream shock and a downstream
free-flow contact from constant free initial states. The two interior density
fields are independent neural functions, not analytical Riemann densities.
The left speed is learned in (-w,0); the right characteristic speed is v.
No corridor, signal schedule or wave interaction is represented here.
"""
from __future__ import annotations

import math
from fractions import Fraction

import torch
from torch import nn

from .fundamental_diagram import TriangularFundamentalDiagram


class NeuralMovingFront(nn.Module):
    """Two 2x16 tanh fields in x=t*(a+b*r), 0<=r<=1.

    The upstream wedge runs from its moving front (r=0) to the constraint
    (r=1). The downstream wedge runs from the constraint (r=0) to the free
    contact (r=1). Shape-sensitive training integrals must use these wedge
    coordinates and their b*t Jacobian, not differentiate a hard mask in
    ``predict``. The parametrization alone guarantees neither conservation
    nor entropy admissibility.
    """

    sides = ("left", "right")

    def __init__(
        self, *, fd: TriangularFundamentalDiagram, horizon_s: float,
        left_density: float, right_density: float, point_capacity: float,
    ) -> None:
        super().__init__()
        self.fd = fd
        self.horizon_s = float(horizon_s)
        self.left_density, self.right_density = float(left_density), float(right_density)
        self.point_capacity = float(point_capacity)
        if not math.isfinite(self.horizon_s) or self.horizon_s <= 0.0:
            raise ValueError("horizon_s must be positive and finite")
        # The single-switch case has a strict congesting upstream wave and a
        # nonzero downstream free-flow contact, not an arbitrary Riemann pair.
        left_flow, right_flow = float(fd.flux(self.left_density)), float(fd.flux(self.right_density))
        if not (0.0 < self.left_density < fd.critical_density
                and 0.0 < self.right_density < fd.critical_density
                and math.isfinite(self.point_capacity)
                and 0.0 < self.point_capacity < min(left_flow, right_flow)):
            raise ValueError("the patch requires positive free states and a strict capacity reduction")
        self.raw_left_speed = nn.Parameter(torch.zeros((), dtype=torch.float64))
        self.fields = nn.ModuleDict({
            side: nn.Sequential(
                nn.Linear(2, 16, dtype=torch.float64), nn.Tanh(),
                nn.Linear(16, 16, dtype=torch.float64), nn.Tanh(),
                nn.Linear(16, 1, dtype=torch.float64),
            ) for side in self.sides
        })

    def _side(self, side: str) -> None:
        if side not in self.sides:
            raise ValueError("side must be 'left' or 'right'")

    def _tensor(self, value: torch.Tensor | float) -> torch.Tensor:
        return torch.as_tensor(value, dtype=self.raw_left_speed.dtype,
                               device=self.raw_left_speed.device)

    def _time(self, time_s: torch.Tensor | float) -> torch.Tensor:
        time = self._tensor(time_s)
        if (not torch.isfinite(time).all() or torch.any(time < 0.0)
                or torch.any(time > self.horizon_s)):
            raise ValueError("time_s must lie in [0,horizon_s]")
        return time

    def front_speed(self, side: str) -> torch.Tensor:
        """Return signed m/s, keeping the learned upstream speed connected."""
        self._side(side)
        if side == "left":
            return -self.fd.congestion_wave_speed * torch.sigmoid(self.raw_left_speed)
        return self.raw_left_speed.new_tensor(self.fd.free_flow_speed)

    def coefficients(self, side: str) -> tuple[torch.Tensor, torch.Tensor]:
        """Return (a,b) for x=t*(a+b*r), with b>0 and no detached geometry."""
        speed = self.front_speed(side)
        return (speed, -speed) if side == "left" else (torch.zeros_like(speed), speed)

    def wedge_density(
        self, side: str, time_s: torch.Tensor | float, r: torch.Tensor | float,
    ) -> torch.Tensor:
        """Evaluate k_j*sin(raw(t/H,r))^2, preserving tensor broadcast shape.

        At precisely t=0 the collapsed wedge takes its given initial state.
        For every positive time the network has its full amplitude range;
        there is no initial-time amplitude ramp or analytical interior label.
        """
        self._side(side)
        time, coordinate = torch.broadcast_tensors(self._time(time_s), self._tensor(r))
        if (not torch.isfinite(coordinate).all() or torch.any(coordinate < 0.0)
                or torch.any(coordinate > 1.0)):
            raise ValueError("wedge coordinate r must lie in [0,1]")
        raw = self.fields[side](torch.stack((time / self.horizon_s, coordinate), dim=-1)).squeeze(-1)
        density = self.fd.jam_density * torch.sin(raw).square()
        initial = self.left_density if side == "left" else self.right_density
        return torch.where(time == 0.0, torch.full_like(density, initial), density)

    def predict(
        self, x_m: torch.Tensor | float, time_s: torch.Tensor | float,
        interface_side: str | None = None,
    ) -> torch.Tensor:
        """Evaluate the physical field, with given far states outside wedges.

        x=0 needs an explicit side. Its value comes from the same continuous
        wedge field as neighbouring interior points (left r=1/right r=0),
        not an independently assigned endpoint. Moving fronts themselves
        take their wedge value. This hard region selection is for physical
        evaluation, not for learning front-location shape derivatives.
        """
        x, time = torch.broadcast_tensors(self._tensor(x_m), self._time(time_s))
        if not torch.isfinite(x).all():
            raise ValueError("x_m must be finite")
        if torch.any(x == 0.0) and interface_side not in self.sides:
            raise ValueError("x=0 requires interface_side='left' or 'right'")
        left_side = (x < 0.0) | ((x == 0.0) & (interface_side == "left"))
        safe_time = torch.where(time > 0.0, time, torch.ones_like(time))
        left_a, left_b = self.coefficients("left")
        right_a, right_b = self.coefficients("right")
        left_r = ((x / safe_time - left_a) / left_b).clamp(0.0, 1.0)
        right_r = ((x / safe_time - right_a) / right_b).clamp(0.0, 1.0)
        left_inside = (x >= left_a * time) & (x <= 0.0) & (time > 0.0)
        right_inside = (x >= 0.0) & (x <= right_b * time) & (time > 0.0)
        left_value = torch.where(left_inside, self.wedge_density("left", time, left_r),
                                 torch.full_like(x, self.left_density))
        right_value = torch.where(right_inside, self.wedge_density("right", time, right_r),
                                  torch.full_like(x, self.right_density))
        return torch.where(left_side, left_value, right_value)


class NeuralActiveSupplyFront(NeuralMovingFront):
    """Known active capacity drop: congested left and free right wedge fields.

    This branch restriction uses the known local forward problem, not an
    inferred capacity or an analytical density decoder. Interior densities
    and the upstream front speed remain neural unknowns. Initial and
    far-field values retain the given nonempty free states.
    """

    def wedge_density(
        self, side: str, time_s: torch.Tensor | float, r: torch.Tensor | float,
    ) -> torch.Tensor:
        """Evaluate the declared branch density at positive times.

        Left is k_c+(k_j-k_c)*sin(raw)^2; right is k_c*sin(raw)^2.
        At precisely t=0 the collapsed wedge retains its initial state,
        without a time amplitude ramp or a separately assigned node trace.
        """
        self._side(side)
        time, coordinate = torch.broadcast_tensors(self._time(time_s), self._tensor(r))
        if (not torch.isfinite(coordinate).all() or torch.any(coordinate < 0.0)
                or torch.any(coordinate > 1.0)):
            raise ValueError("wedge coordinate r must lie in [0,1]")
        raw = self.fields[side](torch.stack((time / self.horizon_s, coordinate), dim=-1)).squeeze(-1)
        amplitude = torch.sin(raw).square()
        critical = self.fd.critical_density
        density = (critical + (self.fd.jam_density - critical) * amplitude
                   if side == "left" else critical * amplitude)
        initial = self.left_density if side == "left" else self.right_density
        return torch.where(time == 0.0, torch.full_like(density, initial), density)


def build_model(config):
    """Construct either declared local neural output, without a fallback."""
    fd = config["fundamental_diagram"]
    number = lambda value: float(Fraction(str(value)))
    output = config["architecture"]["output"]
    if output == "jam_density*sin(raw)^2":
        model_type = NeuralMovingFront
    elif output == ("left:critical_density+(jam_density-critical_density)*sin(raw)^2;"
                    "right:critical_density*sin(raw)^2"):
        model_type = NeuralActiveSupplyFront
    else:
        raise ValueError("unknown local moving-front architecture output")
    return model_type(
        fd=TriangularFundamentalDiagram(*(number(fd[key]) for key in (
            "free_flow_speed_m_per_s", "backward_wave_speed_m_per_s", "jam_density_veh_per_m"))),
        horizon_s=config["horizon_s"], left_density=number(config["left_density_veh_per_m"]),
        right_density=number(config["right_density_veh_per_m"]),
        point_capacity=number(config["point_capacity_veh_per_s"]),
    )

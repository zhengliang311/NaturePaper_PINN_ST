"""Finite eager neural density candidate, without training or traffic evolution.

The four independent fields use physical seconds and local metres. On the
declared road/time domains the sigmoid enforces the interval [0, k_j]. Initial
empty density is an explicit interior initial-condition loss, not a global
time mask: the latter excludes the prescribed early entrance trace. This
interface establishes neither conservation nor physical accuracy.
"""
from __future__ import annotations

import math
from collections.abc import Mapping

import torch
from torch import nn


class NeuralDensityField(nn.Module):
    """Four separate 2x32 tanh fields with a fixed 60-second signal clock."""

    field_ids = ("A", "B", "C_UP", "C_DOWN")

    def __init__(
        self, *, lengths_m: Mapping[str, float], horizon_s: float,
        jam_density: float,
    ) -> None:
        super().__init__()
        self.lengths_m = {name: float(lengths_m[name]) for name in self.field_ids}
        self.horizon_s = float(horizon_s)
        self.jam_density = float(jam_density)
        if not all(math.isfinite(v) and v > 0 for v in (
            *self.lengths_m.values(), self.horizon_s, self.jam_density,
        )):
            raise ValueError("road lengths, time horizon and jam density must be positive and finite")
        self.fields = nn.ModuleDict({
            name: nn.Sequential(
                nn.Linear(4, 32, dtype=torch.float64), nn.Tanh(),
                nn.Linear(32, 32, dtype=torch.float64), nn.Tanh(),
                nn.Linear(32, 1, dtype=torch.float64),
            )
            for name in self.field_ids
        })

    def forward(
        self, field_id: str, time_s: torch.Tensor,
        local_position_m: torch.Tensor,
    ) -> torch.Tensor:
        """Evaluate only supplied artificial or server-controlled coordinates.

        Inputs are broadcastable physical tensors on 0<=t<=H and 0<=x<=L.
        Features are t/H, x/L, sin(2*pi*t/60), cos(2*pi*t/60); output retains
        their broadcast shape. Float64 conversion preserves autograd.
        """
        time_s, local_position_m = torch.broadcast_tensors(
            time_s.to(dtype=torch.float64), local_position_m.to(dtype=torch.float64),
        )
        clock = (2.0 * math.pi / 60.0) * time_s
        features = torch.stack((
            time_s / self.horizon_s,
            local_position_m / self.lengths_m[field_id],
            torch.sin(clock), torch.cos(clock),
        ), dim=-1)
        raw = self.fields[field_id](features).squeeze(-1)
        return self.jam_density * torch.sigmoid(raw)

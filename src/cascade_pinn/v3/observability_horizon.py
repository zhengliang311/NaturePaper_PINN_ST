"""Stage S3 strictly causal observability replay & horizon-inversion phase diagram (H2).

Guarantees zero future leakage via explicit `available_at_s` timestamps on every
sensor packet and incident report, evaluates the Info-0..Info-4 information ladder,
and computes the physical resampling phase diagram:
    (L_det, dt_agg, tau_report) -> fraction of cascades with actionable lead time > 0.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np

from .wave_shadow_theory import compute_horizon_inversion


class CausalLeakageError(RuntimeError):
    """Raised if an online decision attempts to consume data available after t_decision."""


@dataclass(frozen=True, slots=True)
class CausalPacket:
    """One timestamped real-world observation packet."""

    channel: str  # e.g. "count", "occupancy", "speed", "incident_report", "signal_phase"
    sensor_id: str
    measurement_end_s: float
    available_at_s: float
    value: float

    def __post_init__(self) -> None:
        if self.available_at_s < self.measurement_end_s - 1e-9:
            raise CausalLeakageError(
                f"Packet {self.channel}/{self.sensor_id} has available_at_s "
                f"({self.available_at_s}) < measurement_end_s ({self.measurement_end_s})"
            )


def filter_causal_information_set(
    packets: Sequence[CausalPacket],
    *,
    decision_time_s: float,
    info_rung: str,
) -> list[CausalPacket]:
    """Return strictly causal packets available by `decision_time_s` for an info rung.

    Rungs:
      - Info-0: climatology + geometry only (no live packets)
      - Info-1: boundary counts only
      - Info-2: counts + occupancy + speed
      - Info-3: Info-2 + real-time incident reports (with observed reporting lag)
      - Info-4: Info-3 + high-frequency executed signal phases (ideal upper benchmark)
    """
    allowed_by_rung: dict[str, frozenset[str]] = {
        "Info-0": frozenset(),
        "Info-1": frozenset({"count"}),
        "Info-2": frozenset({"count", "occupancy", "speed"}),
        "Info-3": frozenset({"count", "occupancy", "speed", "incident_report"}),
        "Info-4": frozenset({"count", "occupancy", "speed", "incident_report", "signal_phase"}),
    }
    if info_rung not in allowed_by_rung:
        raise ValueError(f"Unknown info_rung={info_rung!r}; expected one of {sorted(allowed_by_rung)}")
    allowed = allowed_by_rung[info_rung]
    if not allowed:
        return []
    return [
        p for p in packets
        if p.channel in allowed and p.available_at_s <= decision_time_s + 1e-12
    ]


def audit_no_future_leakage(used_packets: Sequence[CausalPacket], *, decision_time_s: float) -> None:
    """Hard runtime audit guard proving no packet with available_at_s > decision_time_s was used."""
    for p in used_packets:
        if p.available_at_s > decision_time_s + 1e-12:
            raise CausalLeakageError(
                f"Future leakage detected at t_d={decision_time_s}: packet {p.channel}/{p.sensor_id} "
                f"was not available until {p.available_at_s}"
            )


@dataclass(frozen=True, slots=True)
class EventCascadeSample:
    """Observed or calibrated cascade event attributes for resampling phase diagram."""

    event_id: str
    link_length_m: float
    shock_speed_s_back: float
    observed_report_delay_s: float | None = None


def compute_horizon_inversion_grid(
    events: Sequence[EventCascadeSample],
    *,
    detector_offsets_m: Sequence[float],
    aggregation_grid_s: Sequence[float],
    report_delay_grid_s: Sequence[float],
    execution_delay_s: float = 15.0,
) -> dict[str, object]:
    """Compute exact (L_det, dt_agg, tau_report) -> actionable cascade fraction tensor.

    Actionable means Lambda_act > 0 AND detector_offset_m < link_length_m.
    """
    if not events:
        raise ValueError("events must be non-empty")

    shape = (len(detector_offsets_m), len(aggregation_grid_s), len(report_delay_grid_s))
    actionable_frac = np.zeros(shape, dtype=np.float64)
    median_lead_s = np.zeros(shape, dtype=np.float64)

    for i, l_det in enumerate(detector_offsets_m):
        for j, dt_agg in enumerate(aggregation_grid_s):
            for k, tau_rep in enumerate(report_delay_grid_s):
                leads = []
                act_count = 0
                for ev in events:
                    m = compute_horizon_inversion(
                        link_length_m=ev.link_length_m,
                        detector_offset_m=l_det,
                        shock_speed_s_back=ev.shock_speed_s_back,
                        aggregation_s=dt_agg,
                        report_delay_s=tau_rep,
                        execution_delay_s=execution_delay_s,
                    )
                    leads.append(m.actionable_lead_time_s)
                    if not m.horizon_inverted:
                        act_count += 1
                actionable_frac[i, j, k] = act_count / len(events)
                median_lead_s[i, j, k] = float(np.median(leads))

    return {
        "n_events": len(events),
        "detector_offsets_m": list(detector_offsets_m),
        "aggregation_grid_s": list(aggregation_grid_s),
        "report_delay_grid_s": list(report_delay_grid_s),
        "execution_delay_s": execution_delay_s,
        "actionable_fraction": actionable_frac,
        "median_lead_time_s": median_lead_s,
    }


def post_clearance_indistinguishable_rate(
    *,
    shadow_lags_s: Sequence[float],
    aggregation_s: float,
) -> float:
    """Fraction of post-clearance shadows where >= 1 full aggregation bin stays congested post-t_c.

    During every full aggregation bin whose occupancy remains elevated after physical
    clearance t_c, a downstream-blind fixed-detector monitor cannot distinguish ongoing
    blockage from post-clearance queue dissipation (empirical realization of observability
    equivalence under coarse aggregation).
    """
    if not shadow_lags_s or aggregation_s <= 0.0:
        raise ValueError("shadow_lags_s must be non-empty and aggregation_s > 0")
    indist = sum(1 for lag in shadow_lags_s if lag >= aggregation_s)
    return indist / len(shadow_lags_s)

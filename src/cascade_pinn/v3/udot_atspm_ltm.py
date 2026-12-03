"""Stage S2 UDOT 0.1-second ATSPM high-resolution signal & detector parser.

Decodes standard Indiana / UDOT ATSPM controller event codes:
  - 1:  Phase Begin Green
  - 7:  Phase Green Termination
  - 8:  Phase Begin Yellow Clearance
  - 10: Phase Begin Red Clearance
  - 11: Phase End Red Clearance
  - 81: Detector Off
  - 82: Detector On

Reconstructs exact sub-second executed green/yellow/red intervals, cycle-by-cycle
green ratios, and 1-second/0.1-second binary service masks ready to feed directly
into `simulate_link_ltm_pulse` (comparing pulse-resolved LTM vs cycle-averaged LTM).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Iterable

import numpy as np

EVENT_PHASE_BEGIN_GREEN = 1
EVENT_PHASE_END_GREEN = 7
EVENT_PHASE_BEGIN_YELLOW = 8
EVENT_PHASE_BEGIN_RED = 10
EVENT_PHASE_END_RED = 11
EVENT_DETECTOR_OFF = 81
EVENT_DETECTOR_ON = 82


@dataclass(frozen=True, slots=True)
class AtspmEvent:
    timestamp_s: float
    event_code: int
    event_param: int


@dataclass(frozen=True, slots=True)
class SignalPhaseCycle:
    phase: int
    green_start_s: float
    green_end_s: float
    green_duration_s: float
    cycle_length_s: float | None
    green_ratio: float | None


def parse_atspm_timestamp_s(raw: str) -> float:
    """Parse common UDOT ATSPM timestamp formats into POSIX-like seconds."""
    s = raw.strip()
    for fmt in (
        "%Y-%m-%d %H:%M:%S.%f",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M:%S.%f",
        "%Y-%m-%dT%H:%M:%S",
        "%m/%d/%Y %H:%M:%S.%f",
        "%m/%d/%Y %H:%M:%S",
    ):
        try:
            dt = datetime.strptime(s, fmt)
            return dt.timestamp()
        except ValueError:
            continue
    raise ValueError(f"Unrecognized ATSPM timestamp: {raw!r}")


def reconstruct_phase_cycles(
    events: Iterable[AtspmEvent],
    *,
    phase: int,
) -> list[SignalPhaseCycle]:
    """Extract ordered green intervals and inter-green cycle lengths for one phase."""
    ev_sorted = sorted(
        (e for e in events if e.event_param == phase and e.event_code in (EVENT_PHASE_BEGIN_GREEN, EVENT_PHASE_END_GREEN, EVENT_PHASE_BEGIN_YELLOW)),
        key=lambda e: e.timestamp_s,
    )
    intervals: list[tuple[float, float]] = []
    cur_start: float | None = None
    for ev in ev_sorted:
        if ev.event_code == EVENT_PHASE_BEGIN_GREEN:
            cur_start = ev.timestamp_s
        elif ev.event_code in (EVENT_PHASE_END_GREEN, EVENT_PHASE_BEGIN_YELLOW):
            if cur_start is not None and ev.timestamp_s > cur_start:
                intervals.append((cur_start, ev.timestamp_s))
                cur_start = None

    cycles: list[SignalPhaseCycle] = []
    for i, (g0, g1) in enumerate(intervals):
        g_dur = g1 - g0
        cyc_len = (intervals[i + 1][0] - g0) if i + 1 < len(intervals) else None
        g_ratio = (g_dur / cyc_len) if (cyc_len is not None and cyc_len > 0.0) else None
        cycles.append(
            SignalPhaseCycle(
                phase=phase,
                green_start_s=g0,
                green_end_s=g1,
                green_duration_s=g_dur,
                cycle_length_s=cyc_len,
                green_ratio=g_ratio,
            )
        )
    return cycles


def build_signal_capacity_series(
    cycles: Iterable[SignalPhaseCycle],
    *,
    t_start_s: float,
    dt_s: float,
    n_steps: int,
    saturation_flow_veh_per_s: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Build exact pulse-resolved and cycle-averaged downstream capacity arrays.

    Returns (pulse_capacity_rate, cycle_avg_capacity_rate), both length `n_steps`.
    """
    cycle_list = list(cycles)
    pulse = np.zeros(n_steps, dtype=np.float64)
    avg = np.zeros(n_steps, dtype=np.float64)

    t_edges = t_start_s + np.arange(n_steps + 1, dtype=np.float64) * dt_s
    t_mid = 0.5 * (t_edges[:-1] + t_edges[1:])

    for cyc in cycle_list:
        # Exact overlap fraction inside each dt_s step
        lo = np.maximum(t_edges[:-1], cyc.green_start_s)
        hi = np.minimum(t_edges[1:], cyc.green_end_s)
        overlap = np.maximum(0.0, hi - lo)
        pulse += (overlap / dt_s) * saturation_flow_veh_per_s

        if cyc.cycle_length_s is not None and cyc.green_ratio is not None:
            c_end = cyc.green_start_s + cyc.cycle_length_s
            in_cyc = (t_mid >= cyc.green_start_s) & (t_mid < c_end)
            avg[in_cyc] = cyc.green_ratio * saturation_flow_veh_per_s

    # Fill trailing partial cycle with mean observed green ratio if present
    valid_ratios = [c.green_ratio for c in cycle_list if c.green_ratio is not None]
    if valid_ratios and np.any(avg == 0.0):
        mean_r = float(np.mean(valid_ratios))
        # Only fill steps covered by at least one cycle window
        if cycle_list:
            span_mask = (t_mid >= cycle_list[0].green_start_s) & (t_mid <= cycle_list[-1].green_end_s)
            avg[span_mask & (avg == 0.0)] = mean_r * saturation_flow_veh_per_s

    return np.minimum(pulse, saturation_flow_veh_per_s), avg


def compute_detector_occupancy_series(
    events: Iterable[AtspmEvent],
    *,
    detector_channel: int,
    t_start_s: float,
    bin_s: float,
    n_bins: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Compute exact occupancy fraction [0, 1] and actuation count per bin from 82/81 events."""
    ev_sorted = sorted(
        (e for e in events if e.event_param == detector_channel and e.event_code in (EVENT_DETECTOR_ON, EVENT_DETECTOR_OFF)),
        key=lambda e: e.timestamp_s,
    )
    occ_time = np.zeros(n_bins, dtype=np.float64)
    counts = np.zeros(n_bins, dtype=np.int64)
    t_end_s = t_start_s + n_bins * bin_s

    on_t: float | None = None
    for ev in ev_sorted:
        if ev.event_code == EVENT_DETECTOR_ON:
            on_t = ev.timestamp_s
            if t_start_s <= on_t < t_end_s:
                b = int((on_t - t_start_s) // bin_s)
                if 0 <= b < n_bins:
                    counts[b] += 1
        elif ev.event_code == EVENT_DETECTOR_OFF:
            if on_t is not None and ev.timestamp_s > on_t:
                seg0 = max(on_t, t_start_s)
                seg1 = min(ev.timestamp_s, t_end_s)
                if seg1 > seg0:
                    b0 = max(0, int((seg0 - t_start_s) // bin_s))
                    b1 = min(n_bins - 1, int((seg1 - t_start_s) // bin_s))
                    for b in range(b0, b1 + 1):
                        bs = t_start_s + b * bin_s
                        be = bs + bin_s
                        ov = min(seg1, be) - max(seg0, bs)
                        if ov > 0.0:
                            occ_time[b] += ov
            on_t = None

    return np.clip(occ_time / bin_s, 0.0, 1.0), counts

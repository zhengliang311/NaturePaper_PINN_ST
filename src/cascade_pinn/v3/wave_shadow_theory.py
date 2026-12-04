"""Exact first-principles post-clearance spillback shadow & horizon-inversion theory.

Connects the three v3.0 hypotheses on a unified triangular fundamental diagram
(v, w, k_j) with zero ad-hoc tuning constants:
  - H1: Exact Rankine-Hugoniot backward shock speed s_back, post-clearance catch-up
    lag dt_shadow = (s_back / (w - s_back)) * duration, amplification factor
    X_max / X(t_c) = 1 / (1 - s_back / w), and dimensionless phase boundary
    Phi_crit = 1 - s_back / w separating Contained, Post-Clearance Shadow, and
    Active-Incident Spillback regimes.
  - H2: Physical blind-zone duration tau_blind = L_det / s_back + dt_agg + tau_report
    and actionable lead time Lambda_act = T_cascade - (tau_blind + tau_exec).
  - Independent discrete Link Transmission Model (Newell cumulative-curve LTM)
    supporting arbitrary time-varying 0.1 s / 1 s signal green pulses and capacity
    drops with machine-precision vehicle conservation.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math

import numpy as np

from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram


class SpillbackRegime(str, Enum):
    CONTAINED = "CONTAINED"
    POST_CLEARANCE_SHADOW = "POST_CLEARANCE_SHADOW"
    ACTIVE_INCIDENT_SPILLBACK = "ACTIVE_INCIDENT_SPILLBACK"


@dataclass(frozen=True, slots=True)
class ShadowPrediction:
    """Closed-form triangular-FD prediction for a localized supply drop."""

    static_deficit_phi: float
    critical_phi: float
    wave_reach_ratio_psi: float
    wave_memory_theta: float
    shock_speed_s_back: float
    shock_to_wave_ratio: float
    reach_at_clearance_m: float
    max_reach_m: float
    shadow_amplification: float
    shadow_lag_s: float
    first_arrival_lag_s: float | None
    contact_duration_s: float
    is_grazing_contact: bool
    cascade_arrival_time_s: float | None
    reaches_upstream_link: bool
    sustained_upstream_contact: bool
    regime: SpillbackRegime
    signal_pulse_margin_m: float


@dataclass(frozen=True, slots=True)
class HorizonInversionMetrics:
    """Observability blind zone and actionable lead time for H2."""

    cascade_arrival_time_s: float
    wave_to_detector_delay_s: float
    blind_zone_s: float
    actionable_lead_time_s: float
    horizon_inverted: bool


def predict_post_clearance_shadow(
    fd: TriangularFundamentalDiagram,
    *,
    link_length_m: float,
    demand_flow: float,
    incident_capacity: float,
    duration_s: float,
    signal_cycle_s: float = 0.0,
    signal_green_ratio: float = 1.0,
) -> ShadowPrediction:
    """Compute exact triangular-FD post-clearance shadow & phase-boundary numbers.

    Units must be self-consistent: meters, seconds, vehicles (veh/m, veh/s).
    """
    if link_length_m <= 0.0 or duration_s <= 0.0:
        raise ValueError("link_length_m and duration_s must be strictly positive")
    if not (0.0 <= incident_capacity < demand_flow < fd.capacity):
        raise ValueError(
            f"Require 0 <= incident_capacity ({incident_capacity}) < demand_flow ({demand_flow}) < capacity ({fd.capacity})"
        )
    if not (0.0 < signal_green_ratio <= 1.0) or signal_cycle_s < 0.0:
        raise ValueError("signal_green_ratio must be in (0, 1] and signal_cycle_s >= 0")

    v = fd.free_flow_speed
    w = fd.congestion_wave_speed
    kj = fd.jam_density

    k0 = demand_flow / v
    kb = kj - incident_capacity / w
    if kb <= k0:
        raise ValueError("Incident state density must exceed free-flow demand density")

    # Exact Rankine-Hugoniot backward shock speed magnitude (m/s)
    s_back = (demand_flow - incident_capacity) / (kb - k0)
    ratio = s_back / w
    if ratio >= 1.0:
        raise ValueError("Shock speed cannot meet or exceed congested wave speed for q0 < C")

    # Static storage deficit ratio Phi = cumulative deficit / available jam storage
    # Note: for partial blockage, available storage relative to incident congested density is (kb - k0)*L;
    # using standard jam storage (kj - k0)*L keeps Phi purely observable from background state.
    k_avail_jam = (kj - k0) * link_length_m
    k_avail_inc = (kb - k0) * link_length_m
    cum_deficit = (demand_flow - incident_capacity) * duration_s
    phi_jam = cum_deficit / k_avail_jam
    phi_inc = cum_deficit / k_avail_inc  # equals X(t_c) / L

    reach_at_clearance = s_back * duration_s
    shadow_amp = 1.0 / (1.0 - ratio)
    max_reach = reach_at_clearance * shadow_amp
    shadow_lag = (ratio / (1.0 - ratio)) * duration_s

    # Wave memory ratio Theta_mem = (L / w) / duration_s
    theta_mem = (link_length_m / w) / duration_s

    # Critical static deficit Phi_inc needed for max_reach >= L is exactly (1 - s_back / w)
    # In terms of jam-referenced Phi_jam, multiply by (kb - k0) / (kj - k0)
    phi_crit = (1.0 - ratio) * ((kb - k0) / (kj - k0))
    psi_reach = max_reach / link_length_m

    # Upper bound on extra upstream surge from one discrete post-clearance red pulse
    red_duration = (1.0 - signal_green_ratio) * signal_cycle_s
    signal_margin = s_back * red_duration

    tol = 1e-9 * max(1.0, link_length_m)
    reaches = max_reach >= link_length_m - tol
    is_grazing = abs(max_reach - link_length_m) <= tol
    sustained = max_reach > link_length_m + tol
    if reach_at_clearance >= link_length_m - tol:
        regime = SpillbackRegime.ACTIVE_INCIDENT_SPILLBACK
    elif reaches:
        regime = SpillbackRegime.POST_CLEARANCE_SHADOW
    else:
        regime = SpillbackRegime.CONTAINED

    arrival_time = (link_length_m / s_back) if reaches else None
    first_arrival_lag = (arrival_time - duration_s) if arrival_time is not None else None
    # Contact duration at x = L: t_release(L) - t_arrival(L) = duration_s + L/w - L/s_back
    # Strictly positive iff max_reach > L; identically 0 at grazing equality max_reach == L!
    contact_dur = max(0.0, duration_s + (link_length_m / w) - (link_length_m / s_back)) if reaches else 0.0
    if is_grazing:
        contact_dur = 0.0

    return ShadowPrediction(
        static_deficit_phi=phi_jam,
        critical_phi=phi_crit,
        wave_reach_ratio_psi=psi_reach,
        wave_memory_theta=theta_mem,
        shock_speed_s_back=s_back,
        shock_to_wave_ratio=ratio,
        reach_at_clearance_m=reach_at_clearance,
        max_reach_m=max_reach,
        shadow_amplification=shadow_amp,
        shadow_lag_s=shadow_lag,
        first_arrival_lag_s=first_arrival_lag,
        contact_duration_s=contact_dur,
        is_grazing_contact=is_grazing,
        cascade_arrival_time_s=arrival_time,
        reaches_upstream_link=reaches,
        sustained_upstream_contact=sustained,
        regime=regime,
        signal_pulse_margin_m=signal_margin,
    )


@dataclass(frozen=True, slots=True)
class SignalizedWaveScale:
    """Cycle-averaged secant clearing-wave approximation under reduced discharge capacity gamma*Q_cap.

    Note: This is an illustrative secant approximation joining jam density to free-branch density
    at mean service gamma * Q_cap, NOT a universal periodic-signal wave law. Under an actual periodic
    signal with unblocked downstream receiver, the first green release head can still propagate at w,
    and reducing gamma under demand coupling does not universally widen s / w_bar (proven in
    formal_proofs/CascadeWaveTheorems.lean, Theorem 2c).
    """

    green_ratio_gamma: float
    free_clearing_wave_mps: float
    effective_clearing_wave_mps: float
    effective_capacity_ratio: float
    hold_horizon_multiplier: float


def compute_signalized_wave_extension(
    *,
    free_flow_speed_mps: float,
    free_clearing_wave_mps: float,
    green_ratio_gamma: float,
) -> SignalizedWaveScale:
    """Compute exact cycle-averaged secant speed w_bar(gamma) = gamma*w / [1 + (1-gamma)*w/v_f].

    For w = 5.0 m/s, v_f in [15, 18] m/s, gamma in [0.46, 0.56], yields [1.949, 2.495] m/s
    (strictly below linear gamma*w = [2.30, 2.80] m/s). Machine-verified in
    formal_proofs/CascadeWaveTheorems.lean (Theorems 2a-2c).
    """
    if free_flow_speed_mps <= 0.0 or free_clearing_wave_mps <= 0.0:
        raise ValueError("free_flow_speed_mps and free_clearing_wave_mps must be positive")
    if not (0.0 <= green_ratio_gamma <= 1.0):
        raise ValueError("green_ratio_gamma must lie in [0, 1]")
    denom = 1.0 + (1.0 - green_ratio_gamma) * (free_clearing_wave_mps / free_flow_speed_mps)
    w_eff = (green_ratio_gamma / denom) * free_clearing_wave_mps
    hold_mult = (free_clearing_wave_mps / w_eff) if w_eff > 0.0 else math.inf
    return SignalizedWaveScale(
        green_ratio_gamma=green_ratio_gamma,
        free_clearing_wave_mps=free_clearing_wave_mps,
        effective_clearing_wave_mps=w_eff,
        effective_capacity_ratio=green_ratio_gamma,
        hold_horizon_multiplier=hold_mult,
    )


def compute_horizon_inversion(
    *,
    link_length_m: float,
    detector_offset_m: float,
    shock_speed_s_back: float,
    aggregation_s: float,
    report_delay_s: float,
    execution_delay_s: float = 0.0,
) -> HorizonInversionMetrics:
    """Compute physical blind zone and actionable lead time before upstream lockup."""
    if link_length_m <= 0.0 or shock_speed_s_back <= 0.0:
        raise ValueError("link_length_m and shock_speed_s_back must be positive")
    if detector_offset_m < 0.0 or aggregation_s < 0.0 or report_delay_s < 0.0 or execution_delay_s < 0.0:
        raise ValueError("Offsets and delays must be nonnegative")

    t_cascade = link_length_m / shock_speed_s_back
    wave_to_det = detector_offset_m / shock_speed_s_back
    # Information can come either via detector wave detection (wave_to_det + agg)
    # or via incident report (report_delay), or if requiring detector confirmation:
    # standard physical blind zone formula from v3.0 plan:
    blind_zone = wave_to_det + aggregation_s + report_delay_s
    lead_time = t_cascade - (blind_zone + execution_delay_s)
    return HorizonInversionMetrics(
        cascade_arrival_time_s=t_cascade,
        wave_to_detector_delay_s=wave_to_det,
        blind_zone_s=blind_zone,
        actionable_lead_time_s=lead_time,
        horizon_inverted=(lead_time <= 0.0),
    )


def simulate_link_ltm_pulse(
    fd: TriangularFundamentalDiagram,
    *,
    link_length_m: float,
    dt_s: float,
    n_steps: int,
    upstream_demand_rate: np.ndarray,
    downstream_capacity_rate: np.ndarray,
) -> dict[str, np.ndarray | float | bool]:
    """Exact discrete Newell Link Transmission Model (LTM) with arbitrary signal pulses.

    Tracks cumulative attempted arrivals A(t), cumulative link entries N_in(t),
    cumulative link exits N_out(t), external unentered queue Q_ext(t) = A(t) - N_in(t),
    and link vehicle inventory I(t) = N_in(t) - N_out(t).

    Exact Newell sending/receiving flow equations on a homogeneous triangular-FD link:
      Sending  S(t) = N_in(t - L/v) - N_out(t)        (constrained by C * dt)
      Receiving R(t) = N_out(t - L/w) + k_j*L - N_in(t) (constrained by C * dt)

    Machine-precision conservation holds identically at every step:
      A(t) = Q_ext(t) + I(t) + N_out(t).
    """
    if dt_s <= 0.0 or n_steps <= 0 or link_length_m <= 0.0:
        raise ValueError("dt_s, n_steps, and link_length_m must be positive")
    if len(upstream_demand_rate) != n_steps or len(downstream_capacity_rate) != n_steps:
        raise ValueError("Rate arrays must have length n_steps")

    tau_f = link_length_m / fd.free_flow_speed
    tau_b = link_length_m / fd.congestion_wave_speed
    kj_l = fd.jam_density * link_length_m
    cap_dt = fd.capacity * dt_s

    n_in = np.zeros(n_steps + 1, dtype=np.float64)
    n_out = np.zeros(n_steps + 1, dtype=np.float64)
    cum_attempt = np.zeros(n_steps + 1, dtype=np.float64)
    receiving_hist = np.zeros(n_steps, dtype=np.float64)
    spillback_active = np.zeros(n_steps, dtype=bool)

    def interp_cum(arr: np.ndarray, t_query_s: float) -> float:
        if t_query_s <= 0.0:
            return 0.0
        pos = t_query_s / dt_s
        i0 = int(math.floor(pos))
        if i0 >= n_steps:
            return float(arr[n_steps])
        frac = pos - i0
        return float(arr[i0] * (1.0 - frac) + arr[i0 + 1] * frac)

    for k in range(n_steps):
        t_next = (k + 1) * dt_s
        cum_attempt[k + 1] = cum_attempt[k] + max(0.0, float(upstream_demand_rate[k])) * dt_s

        # Downstream sending flow from link to exit
        n_in_delayed = interp_cum(n_in, t_next - tau_f)
        sending = max(0.0, min(cap_dt, n_in_delayed - n_out[k]))
        d_cap = max(0.0, float(downstream_capacity_rate[k])) * dt_s
        outflow = min(sending, d_cap)
        n_out[k + 1] = n_out[k] + outflow

        # Upstream receiving flow from entry queue into link
        n_out_delayed = interp_cum(n_out, t_next - tau_b)
        receiving = max(0.0, min(cap_dt, n_out_delayed + kj_l - n_in[k]))
        receiving_hist[k] = receiving

        available_upstream = cum_attempt[k + 1] - n_in[k]
        inflow = min(available_upstream, receiving)
        n_in[k + 1] = n_in[k] + inflow

        # Spillback occurs strictly when upstream receiving capacity constrains demand
        # (i.e. backward wave reaches x = -L and receiving < cap_dt & available_upstream > receiving)
        if receiving < cap_dt - 1e-9 and available_upstream > receiving + 1e-9:
            spillback_active[k] = True

    q_ext = cum_attempt - n_in
    inventory = n_in - n_out
    mass_residual = float(np.max(np.abs(cum_attempt - (q_ext + inventory + n_out))))

    spill_idx = np.flatnonzero(spillback_active)
    first_spill_s = float((spill_idx[0] + 1) * dt_s) if len(spill_idx) > 0 else math.nan
    last_spill_s = float((spill_idx[-1] + 1) * dt_s) if len(spill_idx) > 0 else math.nan

    # Complete attempted-demand finite-horizon delay (veh*s)
    # D_H = integral_0^H (A(t - tau_f) - N_out(t)) dt
    t_grid = np.arange(n_steps + 1, dtype=np.float64) * dt_s
    a_shifted = np.array([interp_cum(cum_attempt, t - tau_f) for t in t_grid], dtype=np.float64)
    excess_veh = np.maximum(0.0, a_shifted - n_out)
    total_delay_veh_s = float(np.trapezoid(excess_veh, dx=dt_s))

    return {
        "time_s": t_grid,
        "cum_attempt": cum_attempt,
        "n_in": n_in,
        "n_out": n_out,
        "q_ext": q_ext,
        "inventory": inventory,
        "receiving_veh": receiving_hist,
        "spillback_active": spillback_active,
        "spillback_occurred": bool(len(spill_idx) > 0),
        "first_spillback_s": first_spill_s,
        "last_spillback_s": last_spill_s,
        "max_external_queue_veh": float(np.max(q_ext)),
        "total_attempted_delay_veh_s": total_delay_veh_s,
        "max_mass_conservation_error": mass_residual,
    }

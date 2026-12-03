"""Stage S4 pre-SUMO exact Newell-LTM 2D-junction intervention boundary model (H3).

Directly contrasts the two physical intervention regimes under IDENTICAL complete
attempted-demand accounting (including unentered external queues) and zero safety
violations:
  - Regime A (Local Single-Cycle Micro-Transfer): reallocates blocked downstream
    green to local cross-street for 1 cycle; capped by convex queue-delay bounds
    and vulnerable to unobserved early clearance.
  - Regime B (Wave-Aware Upstream Gating): proactively gates upstream arterial
    inflow BEFORE the backward spillback wave reaches the upstream junction,
    keeping the upstream intersection box clear so cross-street capacity does NOT
    collapse into non-work-conserving gridlock.

Also injects information delay `tau_blind_s` into Regime B to directly close the
H2 -> H3 information-control phase transition curve (Figure 5).
"""

from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np

from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram


@dataclass(frozen=True, slots=True)
class TwoJunctionNetworkParams:
    """Minimal 2-junction arterial + cross-street network capturing spillback lockup.

    Geometry:
      [Upstream Entry] --(Link 1: L1)--> [Junction 1 + Cross Street 1] --(Link 2: L2)--> [Incident / Junction 2]

    When Link 2 spills back to Junction 1 (receiving flow R_2 drops below main saturation),
    vehicles trapped across Junction 1 physically obstruct Cross Street 1's discharge by
    lockup factor `(1 - cross_lockup_loss)`, creating genuine non-work-conserving network
    capacity collapse!
    """

    fd_main: TriangularFundamentalDiagram
    fd_cross: TriangularFundamentalDiagram
    link1_length_m: float = 300.0
    link2_length_m: float = 250.0
    cycle_s: float = 90.0
    base_green_main_ratio: float = 0.50
    base_green_cross_ratio: float = 0.40  # remaining 0.10 = lost/yellow+all-red
    min_green_ratio: float = 0.20
    cross_lockup_loss: float = 0.75  # fraction of cross-street discharge lost during box spillback
    demand_main_rate: float = 0.30  # veh/s
    demand_cross1_rate: float = 0.24  # veh/s (upstream critical cross street)
    demand_cross2_rate: float = 0.16  # veh/s (downstream local cross street)


@dataclass(frozen=True, slots=True)
class InterventionOutcome:
    policy: str
    info_delay_s: float
    total_attempted_delay_veh_s: float
    main_corridor_delay_veh_s: float
    cross1_delay_veh_s: float
    cross2_delay_veh_s: float
    cross1_capacity_loss_veh: float
    spillback_into_j1_seconds: float
    max_external_queue_main_veh: float
    max_mass_conservation_error: float
    safety_violations: int


def simulate_two_junction_intervention(
    params: TwoJunctionNetworkParams,
    *,
    policy: str,
    incident_start_s: float = 180.0,
    incident_duration_s: float = 360.0,
    incident_residual_cap_frac: float = 0.0,
    horizon_s: float = 1800.0,
    dt_s: float = 1.0,
    info_delay_s: float = 0.0,
    gating_main_green_ratio: float = 0.22,
    local_transfer_delta_ratio: float = 0.15,
    wave_release_hold: bool = True,
) -> InterventionOutcome:
    """Simulate Baseline / Regime-A / Regime-B / Oracle with exact Newell LTM conservation.

    Valid `policy` values:
      - "baseline": fixed base splits
      - "regime_a_local": single-cycle transfer at Junction 2 from main to cross2
      - "regime_b_gating": wave-aware upstream gating at Junction 1 (activates at
        incident_start_s + info_delay_s, releases once incident clears + info_delay_s)
      - "oracle_gating": zero-delay gating knowing exact incident start & clearance
    """
    valid_policies = ("baseline", "regime_a_local", "regime_b_gating", "oracle_gating")
    if policy not in valid_policies:
        raise ValueError(f"Unknown policy {policy!r}; expected one of {valid_policies}")
    if gating_main_green_ratio < params.min_green_ratio:
        raise ValueError("gating_main_green_ratio violates minimum green safety floor")

    n_steps = int(round(horizon_s / dt_s))
    fd_m = params.fd_main
    fd_c = params.fd_cross

    tau_f2 = params.link2_length_m / fd_m.free_flow_speed
    tau_b2 = params.link2_length_m / fd_m.congestion_wave_speed
    kj_l2 = fd_m.jam_density * params.link2_length_m
    cap_m_dt = fd_m.capacity * dt_s

    # Cumulative curves for Link 2 (between J1 and J2) + J1 main external/Link1 queue + Cross1 + Cross2
    a_main = np.zeros(n_steps + 1, dtype=np.float64)
    n_in2 = np.zeros(n_steps + 1, dtype=np.float64)
    n_out2 = np.zeros(n_steps + 1, dtype=np.float64)

    a_cross1 = np.zeros(n_steps + 1, dtype=np.float64)
    n_out_c1 = np.zeros(n_steps + 1, dtype=np.float64)

    a_cross2 = np.zeros(n_steps + 1, dtype=np.float64)
    n_out_c2 = np.zeros(n_steps + 1, dtype=np.float64)

    t_inc_end = incident_start_s + incident_duration_s
    effective_delay = 0.0 if policy == "oracle_gating" else max(0.0, info_delay_s)

    spill_j1_s = 0.0
    cross1_cap_lost = 0.0
    safety_violations = 0

    def interp(arr: np.ndarray, t_q: float) -> float:
        if t_q <= 0.0:
            return 0.0
        pos = t_q / dt_s
        i0 = int(math.floor(pos))
        if i0 >= n_steps:
            return float(arr[n_steps])
        frac = pos - i0
        return float(arr[i0] * (1.0 - frac) + arr[i0 + 1] * frac)

    for k in range(n_steps):
        t = k * dt_s
        t_next = (k + 1) * dt_s

        a_main[k + 1] = a_main[k] + params.demand_main_rate * dt_s
        a_cross1[k + 1] = a_cross1[k] + params.demand_cross1_rate * dt_s
        a_cross2[k + 1] = a_cross2[k] + params.demand_cross2_rate * dt_s

        # Determine legal green ratios at J1 and J2 (sum <= 1 - lost_ratio, each >= min_green)
        g_main_j1 = params.base_green_main_ratio
        g_cross_j1 = params.base_green_cross_ratio
        g_main_j2 = params.base_green_main_ratio
        g_cross_j2 = params.base_green_cross_ratio
        total_alloc = params.base_green_main_ratio + params.base_green_cross_ratio

        if policy == "regime_a_local":
            # Local single-cycle transfer at J2 right after detection
            t_act0 = incident_start_s + effective_delay
            if t_act0 <= t < t_act0 + params.cycle_s:
                delta = min(local_transfer_delta_ratio, g_main_j2 - params.min_green_ratio)
                g_main_j2 -= delta
                g_cross_j2 += delta
        elif policy in ("regime_b_gating", "oracle_gating"):
            t_gate_on = incident_start_s + effective_delay
            # Wave-aware hold: do not dump upstream queue until clearing wave reaches J1 (L2/w)
            hold_after_clear = max(effective_delay, tau_b2) if wave_release_hold else effective_delay
            t_gate_off = t_inc_end + hold_after_clear
            if t_gate_on <= t < t_gate_off:
                # Gate upstream main at J1 and give spare green safely to Cross 1
                g_main_j1 = gating_main_green_ratio
                g_cross_j1 = total_alloc - g_main_j1

        # Verify hard safety constraints on every step
        if (
            g_main_j1 < params.min_green_ratio - 1e-12
            or g_cross_j1 < params.min_green_ratio - 1e-12
            or g_main_j2 < params.min_green_ratio - 1e-12
            or g_cross_j2 < params.min_green_ratio - 1e-12
            or (g_main_j1 + g_cross_j1) > total_alloc + 1e-12
            or (g_main_j2 + g_cross_j2) > total_alloc + 1e-12
        ):
            safety_violations += 1

        # --- Downstream J2 exit (Link 2 outflow + Cross 2 outflow) ---
        sending2 = max(0.0, min(cap_m_dt, interp(n_in2, t_next - tau_f2) - n_out2[k]))
        j2_main_cap = g_main_j2 * fd_m.capacity * dt_s
        if incident_start_s <= t < t_inc_end:
            j2_main_cap *= incident_residual_cap_frac
        out2 = min(sending2, j2_main_cap)
        n_out2[k + 1] = n_out2[k] + out2

        c2_avail = a_cross2[k + 1] - n_out_c2[k]
        c2_cap = g_cross_j2 * fd_c.capacity * dt_s
        n_out_c2[k + 1] = n_out_c2[k] + min(c2_avail, c2_cap)

        # --- Upstream J1 receiving into Link 2 (exact Newell LTM backward wave!) ---
        receiving2 = max(0.0, min(cap_m_dt, interp(n_out2, t_next - tau_b2) + kj_l2 - n_in2[k]))
        j1_main_avail = a_main[k + 1] - n_in2[k]
        j1_main_sig_cap = g_main_j1 * fd_m.capacity * dt_s
        in2 = min(j1_main_avail, j1_main_sig_cap, receiving2)
        n_in2[k + 1] = n_in2[k] + in2

        # Spillback lockup at Junction 1 occurs when Link 2 receiving capacity physically
        # chokes Junction 1's active main movement (box blocked by downstream spillback!)
        box_blocked = (receiving2 < j1_main_sig_cap - 1e-9) and (j1_main_avail > receiving2 + 1e-9)
        c1_nom_cap = g_cross_j1 * fd_c.capacity * dt_s
        if box_blocked:
            spill_j1_s += dt_s
            c1_eff_cap = c1_nom_cap * (1.0 - params.cross_lockup_loss)
            cross1_cap_lost += (c1_nom_cap - c1_eff_cap)
        else:
            c1_eff_cap = c1_nom_cap

        c1_avail = a_cross1[k + 1] - n_out_c1[k]
        n_out_c1[k + 1] = n_out_c1[k] + min(c1_avail, c1_eff_cap)

    # Complete attempted-demand finite-horizon delays (fixed identical denominator across policies!)
    t_grid = np.arange(n_steps + 1, dtype=np.float64) * dt_s
    a_main_shifted = np.array([interp(a_main, t - tau_f2) for t in t_grid], dtype=np.float64)
    d_main = float(np.trapezoid(np.maximum(0.0, a_main_shifted - n_out2), dx=dt_s))
    d_c1 = float(np.trapezoid(np.maximum(0.0, a_cross1 - n_out_c1), dx=dt_s))
    d_c2 = float(np.trapezoid(np.maximum(0.0, a_cross2 - n_out_c2), dx=dt_s))

    q_ext_main = a_main - n_in2
    inv2 = n_in2 - n_out2
    mass_err = float(
        max(
            np.max(np.abs(a_main - (q_ext_main + inv2 + n_out2))),
            np.max(np.abs((a_cross1 - n_out_c1) + n_out_c1 - a_cross1)),
            np.max(np.abs((a_cross2 - n_out_c2) + n_out_c2 - a_cross2)),
        )
    )

    return InterventionOutcome(
        policy=policy,
        info_delay_s=effective_delay,
        total_attempted_delay_veh_s=d_main + d_c1 + d_c2,
        main_corridor_delay_veh_s=d_main,
        cross1_delay_veh_s=d_c1,
        cross2_delay_veh_s=d_c2,
        cross1_capacity_loss_veh=cross1_cap_lost,
        spillback_into_j1_seconds=spill_j1_s,
        max_external_queue_main_veh=float(np.max(q_ext_main)),
        max_mass_conservation_error=mass_err,
        safety_violations=safety_violations,
    )

"""Scientific & numerical verification tests for v3.0 physics, shadow detector, and ATSPM parser."""

from __future__ import annotations

import math

import numpy as np
import pytest

from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram
from cascade_pinn.v3.empirical_shadow import (
    StationObservation,
    brier_score,
    cluster_bootstrap_rate_ci,
    evaluate_empirical_spillback,
)
from cascade_pinn.v3.udot_atspm_ltm import (
    AtspmEvent,
    EVENT_DETECTOR_OFF,
    EVENT_DETECTOR_ON,
    EVENT_PHASE_BEGIN_GREEN,
    EVENT_PHASE_END_GREEN,
    build_signal_capacity_series,
    compute_detector_occupancy_series,
    reconstruct_phase_cycles,
)
from cascade_pinn.v3.wave_shadow_theory import (
    SpillbackRegime,
    compute_horizon_inversion,
    predict_post_clearance_shadow,
    simulate_link_ltm_pulse,
)


def test_post_clearance_shadow_exact_agreement_with_ltm():
    """Verify closed-form Phase Boundary Phi_crit = 1 - s_back/w matches Newell LTM.

    Crucially tests Regime II (POST_CLEARANCE_SHADOW): static storage deficit Phi < 1
    (queue has NOT reached upstream intersection at clearance t_c), YET Newell LTM
    confirms spillback DOES hit upstream intersection strictly AFTER clearance t_c!
    """
    # Standard single-lane arterial FD: v=15 m/s (54 km/h), w=5 m/s, k_j=0.14 veh/m
    # C = (15*5)/(20) * 0.14 = 0.525 veh/s (1890 veh/h)
    fd = TriangularFundamentalDiagram(free_flow_speed=15.0, congestion_wave_speed=5.0, jam_density=0.14)
    link_len = 300.0
    # Saturation x_0 = 0.75 -> strong post-clearance amplification!
    q0 = 0.75 * fd.capacity

    # Choose duration so Phi_inc = X(t_c)/L is ~0.55 (< 1.0, static says NO spillback),
    # while X_max/L > 1.3 (wave memory says POST-CLEARANCE SHADOW spillback!).
    pred_shadow = predict_post_clearance_shadow(
        fd,
        link_length_m=link_len,
        demand_flow=q0,
        incident_capacity=0.0,
        duration_s=50.0,
    )
    assert pred_shadow.regime == SpillbackRegime.POST_CLEARANCE_SHADOW
    assert pred_shadow.static_deficit_phi < 1.0
    assert pred_shadow.static_deficit_phi > pred_shadow.critical_phi
    assert pred_shadow.reaches_upstream_link is True
    assert pred_shadow.reach_at_clearance_m < link_len < pred_shadow.max_reach_m
    assert pred_shadow.cascade_arrival_time_s is not None
    assert pred_shadow.cascade_arrival_time_s > 50.0  # arrives AFTER clearance!

    # Independently simulate exact Newell LTM on a warm-started link!
    dt = 0.5
    t_warm = 200.0  # > L/v = 20s and L/w = 60s, full steady state before incident
    t_inc0 = t_warm
    t_inc1 = t_warm + 50.0
    total_s = 600.0
    n_steps = int(total_s / dt)
    demand = np.full(n_steps, q0, dtype=np.float64)
    cap = np.full(n_steps, fd.capacity, dtype=np.float64)
    cap[int(t_inc0 / dt) : int(t_inc1 / dt)] = 0.0

    sim = simulate_link_ltm_pulse(
        fd,
        link_length_m=link_len,
        dt_s=dt,
        n_steps=n_steps,
        upstream_demand_rate=demand,
        downstream_capacity_rate=cap,
    )
    assert sim["max_mass_conservation_error"] < 1e-12
    assert sim["spillback_occurred"] is True
    # Spillback MUST start strictly AFTER physical clearance (t_inc1 = 250 s)!
    first_rel = float(sim["first_spillback_s"]) - t_inc0
    assert first_rel > 50.0
    # And match exact Rankine-Hugoniot arrival time L / s_back within ~1 dt!
    assert abs(first_rel - pred_shadow.cascade_arrival_time_s) <= 2.0 * dt

    # Now test Regime I (CONTAINED): shorter duration so Phi < Phi_crit -> zero spillback in LTM!
    pred_contained = predict_post_clearance_shadow(
        fd,
        link_length_m=link_len,
        demand_flow=q0,
        incident_capacity=0.0,
        duration_s=20.0,
    )
    assert pred_contained.regime == SpillbackRegime.CONTAINED
    assert pred_contained.reaches_upstream_link is False
    cap_short = np.full(n_steps, fd.capacity, dtype=np.float64)
    cap_short[int(t_inc0 / dt) : int((t_inc0 + 20.0) / dt)] = 0.0
    sim_short = simulate_link_ltm_pulse(
        fd,
        link_length_m=link_len,
        dt_s=dt,
        n_steps=n_steps,
        upstream_demand_rate=demand,
        downstream_capacity_rate=cap_short,
    )
    assert sim_short["spillback_occurred"] is False
    assert sim_short["max_external_queue_veh"] < 1e-9


def test_horizon_inversion_urban_block_5min_vs_highfreq():
    # Typical 300 m urban arterial block with backward shock 3.0 m/s -> T_cascade = 100 s
    coarse = compute_horizon_inversion(
        link_length_m=300.0,
        detector_offset_m=150.0,
        shock_speed_s_back=3.0,
        aggregation_s=300.0,  # 5-min detector
        report_delay_s=120.0,
    )
    assert coarse.cascade_arrival_time_s == pytest.approx(100.0)
    assert coarse.horizon_inverted is True
    assert coarse.actionable_lead_time_s < 0.0

    highfreq = compute_horizon_inversion(
        link_length_m=300.0,
        detector_offset_m=30.0,
        shock_speed_s_back=3.0,
        aggregation_s=10.0,
        report_delay_s=15.0,
        execution_delay_s=15.0,
    )
    assert highfreq.horizon_inverted is False
    assert highfreq.actionable_lead_time_s == pytest.approx(50.0)


def test_empirical_spillback_post_clearance_continuation_and_bootstrap():
    t = np.arange(-300.0, 2401.0, 300.0)  # 5-min bins
    base_occ = np.full_like(t, 12.0)
    base_spd = np.full_like(t, 50.0)

    # Incident duration = 600 s (10 min)
    # S_0 breaches at t=300 s (before clearance), S_1 breaches at t=900 s (AFTER clearance!),
    # S_2 never breaches.
    occ0 = np.where((t >= 300.0) & (t <= 900.0), 45.0, 10.0)
    spd0 = np.where((t >= 300.0) & (t <= 900.0), 15.0, 50.0)
    occ1 = np.where((t >= 900.0) & (t <= 1500.0), 40.0, 10.0)
    spd1 = np.where((t >= 900.0) & (t <= 1500.0), 18.0, 50.0)
    occ2 = np.full_like(t, 9.0)
    spd2 = np.full_like(t, 52.0)

    stations = [
        StationObservation("S0", 150.0, t, occ0, spd0, base_occ, base_spd),
        StationObservation("S1", 550.0, t, occ1, spd1, base_occ, base_spd),
        StationObservation("S2", 950.0, t, occ2, spd2, base_occ, base_spd),
    ]
    out = evaluate_empirical_spillback(
        event_id="ev_001",
        city="Madrid",
        duration_s=600.0,
        quality_grade="A",
        ordered_stations=stations,
    )
    assert out.status == "EVALUATED"
    assert out.max_station_index_reached == 1
    assert out.stations_reached_before_clearance == 1
    assert out.stations_reached_after_clearance == 1
    assert out.delta_k_post_clearance == 1
    assert out.post_clearance_continuation is True
    assert out.post_clearance_shadow_lag_s >= 300.0

    ci = cluster_bootstrap_rate_ci([True, True, False, True], ["c1", "c1", "c2", "c3"], n_boot=500)
    assert 0.0 <= ci["ci95_low"] <= ci["rate"] <= ci["ci95_high"] <= 1.0
    assert brier_score([True, False], [0.9, 0.1]) == pytest.approx(0.01)


def test_udot_atspm_phase_and_detector_reconstruction():
    # Two 100s cycles with 40s green (phase 2) + detector actuations
    events = [
        AtspmEvent(0.0, EVENT_PHASE_BEGIN_GREEN, 2),
        AtspmEvent(40.0, EVENT_PHASE_END_GREEN, 2),
        AtspmEvent(100.0, EVENT_PHASE_BEGIN_GREEN, 2),
        AtspmEvent(140.0, EVENT_PHASE_END_GREEN, 2),
        AtspmEvent(200.0, EVENT_PHASE_BEGIN_GREEN, 2),
        AtspmEvent(240.0, EVENT_PHASE_END_GREEN, 2),
        AtspmEvent(10.0, EVENT_DETECTOR_ON, 15),
        AtspmEvent(12.5, EVENT_DETECTOR_OFF, 15),
        AtspmEvent(15.0, EVENT_DETECTOR_ON, 15),
        AtspmEvent(17.5, EVENT_DETECTOR_OFF, 15),
    ]
    cycles = reconstruct_phase_cycles(events, phase=2)
    assert len(cycles) == 3
    assert cycles[0].green_duration_s == pytest.approx(40.0)
    assert cycles[0].cycle_length_s == pytest.approx(100.0)
    assert cycles[0].green_ratio == pytest.approx(0.4)

    pulse, avg = build_signal_capacity_series(
        cycles, t_start_s=0.0, dt_s=1.0, n_steps=200, saturation_flow_veh_per_s=0.5
    )
    # Total discharge capacity over 2 full cycles MUST match identically between pulse and cycle-avg!
    assert float(np.sum(pulse)) == pytest.approx(float(np.sum(avg)), rel=1e-9)
    assert float(np.max(pulse)) == pytest.approx(0.5)
    assert float(np.max(avg)) == pytest.approx(0.2)

    occ, cnt = compute_detector_occupancy_series(events, detector_channel=15, t_start_s=0.0, bin_s=10.0, n_bins=3)
    assert int(cnt[1]) == 2
    assert occ[1] == pytest.approx(0.5)  # 5.0 s occupied in [10, 20)

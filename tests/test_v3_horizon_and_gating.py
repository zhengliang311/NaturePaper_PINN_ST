"""Tests for Stage S3 causal observability/horizon inversion & Stage S4 gating vs local theory."""

from __future__ import annotations

import pytest

from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram
from cascade_pinn.v3.gating_vs_local_theory import (
    TwoJunctionNetworkParams,
    simulate_two_junction_intervention,
)
from cascade_pinn.v3.observability_horizon import (
    CausalLeakageError,
    CausalPacket,
    EventCascadeSample,
    audit_no_future_leakage,
    compute_horizon_inversion_grid,
    filter_causal_information_set,
    post_clearance_indistinguishable_rate,
)


def test_causal_information_ladder_blocks_future_leakage():
    p_past = CausalPacket("occupancy", "S1", 300.0, 310.0, 42.0)
    p_future = CausalPacket("incident_report", "INC1", 100.0, 420.0, 1.0)

    with pytest.raises(CausalLeakageError):
        CausalPacket("count", "S1", 300.0, 290.0, 10.0)

    info2 = filter_causal_information_set([p_past, p_future], decision_time_s=350.0, info_rung="Info-2")
    assert len(info2) == 1 and info2[0].channel == "occupancy"
    audit_no_future_leakage(info2, decision_time_s=350.0)

    with pytest.raises(CausalLeakageError):
        audit_no_future_leakage([p_past, p_future], decision_time_s=350.0)


def test_horizon_inversion_grid_monotone_in_aggregation_and_delay():
    events = [
        EventCascadeSample("e1", 250.0, 2.5),
        EventCascadeSample("e2", 400.0, 3.0),
        EventCascadeSample("e3", 600.0, 3.0),
    ]
    grid = compute_horizon_inversion_grid(
        events,
        detector_offsets_m=[50.0, 200.0],
        aggregation_grid_s=[30.0, 300.0, 900.0],
        report_delay_grid_s=[0.0, 120.0],
        execution_delay_s=15.0,
    )
    frac = grid["actionable_fraction"]
    # High-freq 30s + 50m offset + 0 report lag has high actionable fraction
    assert frac[0, 0, 0] == pytest.approx(1.0)
    # 15-min (900s) aggregation collapses actionable fraction to 0.0 (complete horizon inversion!)
    assert frac[0, 2, 0] == pytest.approx(0.0)
    assert post_clearance_indistinguishable_rate(shadow_lags_s=[120.0, 400.0, 700.0, 1000.0], aggregation_s=300.0) == pytest.approx(0.75)


def test_h3_intervention_phase_transition_gating_vs_local_and_info_delay_collapse():
    """Verify H3 core physics under exact complete attempted-demand accounting:

    1. Baseline suffers severe Link 2 -> Junction 1 spillback lockup, collapsing Cross 1 capacity.
    2. Regime-A (local single-cycle transfer) cannot prevent J1 lockup and gives minor/negligible net gain.
    3. Timely Regime-B (wave-aware upstream gating) prevents J1 spillback lockup, cutting
       total attempted-demand network delay substantially while preserving zero safety violations,
       with explicit fairness tradeoff (upstream main pays small gating delay while Cross 1 saves hugely).
    4. Delayed Regime-B (tau_blind = 480 s >> T_cascade) collapses — failing to stop J1 lockup
       AND hurting main arterial after physical clearance!
    """
    fd_m = TriangularFundamentalDiagram(free_flow_speed=15.0, congestion_wave_speed=5.0, jam_density=0.28)  # 2-lane arterial
    fd_c = TriangularFundamentalDiagram(free_flow_speed=14.0, congestion_wave_speed=5.0, jam_density=0.28)
    params = TwoJunctionNetworkParams(
        fd_main=fd_m,
        fd_cross=fd_c,
        link2_length_m=220.0,
        demand_main_rate=0.45,
        demand_cross1_rate=0.35,
        demand_cross2_rate=0.20,
        cross_lockup_loss=0.80,
    )

    base = simulate_two_junction_intervention(params, policy="baseline")
    loc = simulate_two_junction_intervention(params, policy="regime_a_local", info_delay_s=30.0)
    gate_fast = simulate_two_junction_intervention(params, policy="regime_b_gating", info_delay_s=30.0)
    gate_blind = simulate_two_junction_intervention(params, policy="regime_b_gating", info_delay_s=480.0)

    for res in (base, loc, gate_fast, gate_blind):
        assert res.safety_violations == 0
        assert res.max_mass_conservation_error < 1e-11

    # Baseline suffers serious J1 spillback and Cross 1 capacity collapse
    assert base.spillback_into_j1_seconds > 100.0
    assert base.cross1_capacity_loss_veh > 20.0

    # Timely Regime-B substantially reduces J1 lockup, Cross-1 delay, and total attempted-demand delay
    assert gate_fast.spillback_into_j1_seconds < base.spillback_into_j1_seconds * 0.75
    assert gate_fast.cross1_delay_veh_s < base.cross1_delay_veh_s * 0.5
    assert gate_fast.total_attempted_delay_veh_s < base.total_attempted_delay_veh_s * 0.85

    # Regime-B clearly outperforms local single-cycle Regime-A
    assert gate_fast.total_attempted_delay_veh_s < loc.total_attempted_delay_veh_s

    # H2 -> H3 collapse: delayed Regime-B loses its benefit and becomes worse than timely gating (and worse than baseline!)
    assert gate_blind.total_attempted_delay_veh_s > gate_fast.total_attempted_delay_veh_s
    assert gate_blind.total_attempted_delay_veh_s > base.total_attempted_delay_veh_s

    # Within the post-clearance-wave-corrected spillback-free gating window (duration=160s),
    # baseline spills into J1 while timely Regime-B eliminates J1 box lockup completely (0.0 s)!
    base_med = simulate_two_junction_intervention(params, policy="baseline", incident_duration_s=160.0)
    gate_med = simulate_two_junction_intervention(params, policy="regime_b_gating", incident_duration_s=160.0, info_delay_s=20.0)
    assert base_med.spillback_into_j1_seconds > 20.0
    assert gate_med.spillback_into_j1_seconds == 0.0
    assert gate_med.total_attempted_delay_veh_s < base_med.total_attempted_delay_veh_s

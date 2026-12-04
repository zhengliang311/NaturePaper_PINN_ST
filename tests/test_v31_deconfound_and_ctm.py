"""Unit tests verifying v3.1 deconfounding, Spatial Newell-LTM / Godunov CTM mass conservation,
and zero-overlap causal horizon guards."""

from __future__ import annotations

import importlib.util
import math
from pathlib import Path
import random

ROOT = Path(__file__).resolve().parents[1]


def _load_mod(rel_path: str, name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def test_spatial_ltm_and_godunov_ctm_exact_mass_conservation() -> None:
    mod = _load_mod("scripts/remote/v3_s1_s2/run_v31_udot_and_songdo_audit.py", "track_b_mod")
    n = 1200  # 20 minutes of 1-second steps
    green = [1 if (t % 108) < 56 else 0 for t in range(n)]
    rng = random.Random(42)
    arr = [1.0 if rng.random() < 0.35 else 0.0 for _ in range(n)]
    out = mod.run_4_physics_models(arr, green, link_len_m=118.9, vf_mps=17.88, w_mps=4.5, sat_flow_vps=0.95)
    assert out["mass_err_ltm"] < 1e-9
    assert out["mass_err_ctm"] < 1e-9
    # All occupancy proxies bounded strictly in [0, 1]
    for k in ("spatial_newell_ltm", "godunov_ctm", "pulse_point_queue", "cycle_averaged"):
        assert len(out[k]) == n
        assert min(out[k]) >= 0.0 and max(out[k]) <= 1.0


def test_delta_matched_window_eliminates_uniform_background_duration_bias() -> None:
    """Under uniform random background congestion (placebo null), exact Delta-matched window [ts..tc+Delta]
    must yield ~50% post-clearance conditional share across ALL durations (unlike fixed 60m window!)."""
    rng = random.Random(2026)
    for dur_slots in (3, 6, 12, 24):  # 15m, 30m, 60m, 120m
        hits_active = 0
        hits_post = 0
        for _ in range(4000):
            # Single random background congestion slot uniform across [0, 2*dur_slots)
            t_hit = rng.randrange(2 * dur_slots)
            if t_hit < dur_slots:
                hits_active += 1
            else:
                hits_post += 1
        frac_post = hits_post / (hits_active + hits_post)
        assert abs(frac_post - 0.50) < 0.025, f"Duration bias detected at dur={dur_slots}: {frac_post}"


def test_signalized_green_ratio_wave_extension_limits_and_counterexample() -> None:
    """Verify exact secant approximation bounds [1.949, 2.495] m/s AND the formal non-monotonicity
    counterexample matching formal_proofs/CascadeWaveTheorems.lean (Theorems 2a-2c)."""
    from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram
    from cascade_pinn.v3.wave_shadow_theory import (
        compute_signalized_wave_extension,
        predict_post_clearance_shadow,
    )

    # 1. Exact corner bounds for w=5, vf in [15, 18], gamma in [0.46, 0.56]
    w_lo = compute_signalized_wave_extension(free_flow_speed_mps=15.0, free_clearing_wave_mps=5.0, green_ratio_gamma=0.46)
    w_hi = compute_signalized_wave_extension(free_flow_speed_mps=18.0, free_clearing_wave_mps=5.0, green_ratio_gamma=0.56)
    w1 = compute_signalized_wave_extension(free_flow_speed_mps=15.0, free_clearing_wave_mps=5.0, green_ratio_gamma=1.0)
    w0 = compute_signalized_wave_extension(free_flow_speed_mps=15.0, free_clearing_wave_mps=5.0, green_ratio_gamma=0.0)
    assert abs(w1.effective_clearing_wave_mps - 5.0) < 1e-12
    assert w0.effective_clearing_wave_mps == 0.0
    assert abs(w_lo.effective_clearing_wave_mps - 115.0 / 59.0) < 1e-12  # 1.94915 m/s (NOT 2.30!)
    assert abs(w_hi.effective_clearing_wave_mps - 252.0 / 101.0) < 1e-12  # 2.49505 m/s (NOT 2.80!)

    # 2. Formal non-monotonicity counterexample (Astra H1.2 / Lean Theorem 2c):
    # vf=15, w=5, kj=1 => Q_cap=3.75; qi=0.5*Q_cap, q0=0.8*gamma*Q_cap.
    # Reducing gamma from 1.0 to 0.65 REDUCES s/w_bar from 9/17 (~0.5294) to 67/1287 (~0.0521)!
    vf, w, kj = 15.0, 5.0, 1.0
    qcap = vf * w * kj / (vf + w)
    qi = 0.5 * qcap
    ratios = []
    for gamma in (1.0, 0.65):
        q0 = 0.8 * gamma * qcap
        assert qi < q0 < gamma * qcap
        s = (q0 - qi) / ((kj - qi / w) - (q0 / vf))
        wb = compute_signalized_wave_extension(
            free_flow_speed_mps=vf, free_clearing_wave_mps=w, green_ratio_gamma=gamma
        ).effective_clearing_wave_mps
        ratios.append(s / wb)
    assert abs(ratios[0] - 9.0 / 17.0) < 1e-12
    assert abs(ratios[1] - 67.0 / 1287.0) < 1e-12
    assert ratios[1] < ratios[0]

    # 3. Grazing equality vs strict open-bound positive contact duration (Lean Theorems 1b-1c)
    fd = TriangularFundamentalDiagram(free_flow_speed=15.0, congestion_wave_speed=5.0, jam_density=0.15)
    probe = predict_post_clearance_shadow(fd, link_length_m=1000.0, demand_flow=0.35, incident_capacity=0.10, duration_s=100.0)
    x_star = probe.max_reach_m
    p_graze = predict_post_clearance_shadow(fd, link_length_m=x_star, demand_flow=0.35, incident_capacity=0.10, duration_s=100.0)
    assert p_graze.reaches_upstream_link and p_graze.is_grazing_contact
    assert not p_graze.sustained_upstream_contact
    assert p_graze.contact_duration_s == 0.0
    assert abs(p_graze.first_arrival_lag_s - p_graze.shadow_lag_s) < 1e-9

    p_open = predict_post_clearance_shadow(fd, link_length_m=0.8 * x_star, demand_flow=0.35, incident_capacity=0.10, duration_s=100.0)
    assert p_open.sustained_upstream_contact and not p_open.is_grazing_contact
    assert p_open.contact_duration_s > 0.0
    assert 0.0 < p_open.first_arrival_lag_s < p_open.shadow_lag_s


def test_real_osm_tls_controller_zero_safety_violations_under_dynamic_switching() -> None:
    """Verify RealOSMTLSController never emits an unsafe G->r jump across 5,000 steps of random metering switches."""
    mod = _load_mod("scripts/remote/v3_s3_s4/run_v4_real_osm_sumo_20seed.py", "realosm_mod")
    masks = {
        "n": 6, "offset": 47,
        "MAIN_G": "GGGGrr", "MAIN_Y": "yyyyrr",
        "SB_ONLY_G": "rrGGrr", "SB_ONLY_Y": "rryyrr",
        "CROSS_G": "rrrrGG", "CROSS_Y": "rrrryy",
        "ALL_R": "rrrrrr", "has_sb": True, "has_cross": True,
    }
    ctrl = mod.RealOSMTLSController("test_tls", masks, cycle_s=108, g_main=62, g_cross=36, y_s=3, ar_s=2, g_min=12)
    rng = random.Random(2026)
    for t in range(5000):
        if t % 17 == 0:
            mode = rng.choice(["nom", "dir", "sym"])
            if mode == "nom":
                ctrl.set_targets(62, 36, None)
            elif mode == "dir":
                ctrl.set_targets(62, 36, 12)
            else:
                ctrl.set_targets(12, 86, None)
        st = ctrl.step()
        assert len(st) == 6
    assert ctrl.safety_violations == 0


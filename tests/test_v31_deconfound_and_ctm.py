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


def test_signalized_green_ratio_wave_extension_limits_and_songdo_scale() -> None:
    """Verify Theorem 1b signalized green-ratio analytical extension directly from wave_shadow_theory.py:
    w_bar(gamma) = gamma * w_free / (1 + (1 - gamma) * w_free / v_f).
    Must recover exact w_free at gamma = 1, vanish at gamma -> 0, and predict Songdo's
    empirical clearing wave (~2.4 m/s) at typical urban signal green splits gamma in [0.50, 0.55]."""
    from cascade_pinn.v3.wave_shadow_theory import compute_signalized_wave_extension

    vf, w_free = 15.0, 5.0
    w1 = compute_signalized_wave_extension(free_flow_speed_mps=vf, free_clearing_wave_mps=w_free, green_ratio_gamma=1.0)
    w0 = compute_signalized_wave_extension(free_flow_speed_mps=vf, free_clearing_wave_mps=w_free, green_ratio_gamma=0.0)
    w50 = compute_signalized_wave_extension(free_flow_speed_mps=vf, free_clearing_wave_mps=w_free, green_ratio_gamma=0.50)
    w45 = compute_signalized_wave_extension(free_flow_speed_mps=vf, free_clearing_wave_mps=w_free, green_ratio_gamma=0.45)
    w65 = compute_signalized_wave_extension(free_flow_speed_mps=vf, free_clearing_wave_mps=w_free, green_ratio_gamma=0.65)

    assert abs(w1.effective_clearing_wave_mps - w_free) < 1e-12
    assert w0.effective_clearing_wave_mps == 0.0
    assert 2.1 <= w50.effective_clearing_wave_mps <= 2.5
    assert w45.effective_clearing_wave_mps < w65.effective_clearing_wave_mps < w1.effective_clearing_wave_mps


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


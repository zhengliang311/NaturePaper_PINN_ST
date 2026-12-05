#!/usr/bin/env python3
"""v10.0 Stage V10-3 Worker: Decisive Same-Target, Same-Clock Online Observation ->
Prediction -> Delayed-Feedback Conformal Abstention -> Causal-Exit Control Bridge.

Eliminates ALL target, clock, oracle-exit, and bypass-confounding mismatches (`I9-05`, `I9-06`,
`I9-08`, `C03`, `C05`):
  - Real OpenStreetMap Salt Lake City `700 East` network (`slc_700e_central_real.net.xml`).
  - **100% REAL registered physical incidents** for BOTH `Y = 0` AND `Y = 1`:
      `n_blk in {1, 2, 3}` lanes closed on `1294636794`, heterogeneous `dur_s in [60, 540]`,
      randomized onset `t_0 in [480, 720]` s relative to the 108-s signal cycle.
      500 disjoint incidents locked by deterministic seed `20261205`:
        * Train (`1..180`, seeds `7001..7180`): nominal load factor `U[0.85, 1.15]`
        * Cal   (`181..300`, seeds `7181..7300`): nominal load factor `U[0.85, 1.15]`
        * Test nominal (`301..400`, seeds `8001..8100`): nominal `U[0.85, 1.15]`
        * Test surge   (`401..500`, seeds `8101..8200`): `+15%` demand shift `U[1.00, 1.30]`
  - **Same target**: `Y_true = 1` iff unmitigated baseline critical upstream block (`crit_block_edges`,
    402 m) reaches physical spillback `rho_crit(t) >= 0.65` during `(t_issue, t_0 + 1200]`
    (secondary thresholds `0.55` and `0.45` also recorded transparently; already-spilled at
    `<= t_issue` explicitly flagged!).
  - **Same clock**:
      * Live 10-s detector features over STRICTLY `[t_0 - 300, t_issue = t_0 + 60 s]`
      * Actuation begins at `t_act = t_issue + 10 s = t_0 + 70 s`
      * Exit uses STRICTLY CAUSAL downstream detector discharge recovery (`CausalClearanceDetector`,
        ZERO access to oracle `inc_end_s`!) + wave-hold (`89 s` FixedHold / `67 s` SA_WH_Dir).
  - **Three modes**:
      1. `c1_collect`: Runs unmitigated `Baseline_Fixed` (at `bypass_frac = 0.0` or `0.20`), records
         10-s causal sensor stream, exact feature vector at `t_issue`, stopping-time `t_hit`, and
         exact `Y_true` label + full `tripinfo.xml`/`summary.xml` reconciliation!
      2. `c3_counterfactual`: Runs exact counterfactual control arms on the `200` held-out test
         incidents (`301..500`) for the PURE `2x2` Bypass (`0%` vs `20%`) x Controller
         (`Upstream_FixedHold` vs `SA_WH_Dir`) factorial (with causal exit AND optional oracle-exit
         reference) + true movement-level `Varaiya_2013_MP_IncAware_Exact` &
         `Gregoire_2015_CA_BP_IncAware_Exact`!
      3. `c3_continuous_shift`: Runs `40` paired continuous **90-min (5,400-s) multi-event shifts**
         (3 real registered physical incidents per shift at ~`600, 2100, 3600 s`, `n_blk in {1,2,3}`,
         `dur in [60, 540] s`, shifts `1..20` nominal `1.0x`, `21..40` `+15%` demand surge!) executing
         the **ACTUAL frozen probabilistic classifier & online delayed-feedback Mondrian ACI LIVE
         inside TraCI at `t_issue = t_0 + 60 s`**, acting at `t_act = t_0 + 70 s`, exiting via
         `CausalClearanceDetector`, with mandatory `tripinfo.xml`/`summary.xml` verification AND
         10-s throughput + exit-queue time series saved for tail-delay episodes!
"""

from __future__ import annotations

import argparse
from collections import deque
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
import math
import os
from pathlib import Path
import random
import shutil
import sys
import tempfile
import time
from typing import Any

import numpy as np

_HERE = Path(__file__).resolve().parent
for _cand in (
    _HERE,
    _HERE.parent / "v8_audit",
    Path("/home/zhengliang01/scheduleurm_work/v10_sumo_stage/scripts"),
    Path("/home/zhengliang01/scheduleurm_work/v8_sumo_stage/scripts"),
):
    if (_cand / "run_v8_r3_faithful_sumo_worker.py").exists() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))

import run_v8_r3_faithful_sumo_worker as v8  # noqa: E402
import run_v10_r2_movement_and_ppv_worker as r2  # noqa: E402

FEATURE_NAMES = [
    "n_blk_frac",
    "still_blocked_at_issue",
    "sin_phase_t0",
    "cos_phase_t0",
    "pre_blk_occ_mean",
    "pre_blk_spd_mean",
    "pre_crit_occ_mean",
    "pre_crit_spd_mean",
    "pre_up_occ_mean",
    "pre_opp_occ_mean",
    "pre_cross_occ_mean",
    "post_blk_occ_mean",
    "post_blk_occ_last",
    "post_blk_spd_last",
    "post_blk_halt_last",
    "post_crit_occ_mean",
    "post_crit_occ_last",
    "post_crit_occ_slope",
    "post_crit_spd_drop",
    "post_up_occ_last",
]


# ======================================================================================
# 1. PURE CAUSAL FEATURE EXTRACTOR, CATALOG & CAUSAL CLEARANCE DETECTOR
# ======================================================================================
def build_incident_catalog(seed_master: int = 20261205) -> list[dict[str, Any]]:
    """Pre-registered deterministic 500-incident catalog (100% REAL registered blockages!)."""
    rng = random.Random(seed_master)
    splits = [
        ("train", "train_nominal", 180, 7001, 0.85, 1.15),
        ("cal", "cal_nominal", 120, 7181, 0.85, 1.15),
        ("test", "test_nominal", 100, 8001, 0.85, 1.15),
        ("test", "test_surge_15pct", 100, 8101, 1.00, 1.30),
    ]
    cat: list[dict[str, Any]] = []
    inc_id = 1
    test_ord = 0
    for split, regime, n_ev, seed0, lf_lo, lf_hi in splits:
        for k in range(n_ev):
            u_l = rng.random()
            if u_l < 0.30:
                n_blk = 1
                dur_s = rng.randint(60, 360)
            elif u_l < 0.65:
                n_blk = 2
                dur_s = rng.randint(90, 480)
            else:
                n_blk = 3
                dur_s = rng.randint(120, 540)
            t_0 = rng.randint(480, 720)
            load_factor = round(rng.uniform(lf_lo, lf_hi), 4)
            # Chronological dispatch timestamp on test stream: 5-min (300 s) spacing so 20-min horizons overlap!
            disp_s = (test_ord * 300) if split == "test" else -1
            if split == "test":
                test_ord += 1
            cat.append({
                "inc_id": inc_id,
                "split": split,
                "regime": regime,
                "seed": seed0 + k,
                "t_0": t_0,
                "t_issue": t_0 + 60,
                "t_act": t_0 + 70,
                "n_blk": n_blk,
                "dur_s": dur_s,
                "load_factor": load_factor,
                "dispatch_clock_s": disp_s,
            })
            inc_id += 1
    return cat


def build_continuous_shift_catalog(n_shifts: int = 40, seed_master: int = 20261206) -> list[dict[str, Any]]:
    """40 paired continuous 90-min (5,400-s) multi-event shifts (3 REAL physical incidents/shift).
    Shifts 1..20: nominal demand `U[0.88, 1.12]`; shifts 21..40: `+15%` demand surge `U[1.03, 1.27]`."""
    rng = random.Random(seed_master)
    shifts: list[dict[str, Any]] = []
    for i in range(n_shifts):
        is_surge = i >= (n_shifts // 2)
        lf = round(rng.uniform(1.03, 1.27) if is_surge else rng.uniform(0.88, 1.12), 4)
        events = []
        for slot, base_t0 in enumerate((600, 2100, 3600)):
            t_0 = base_t0 + rng.randint(-90, 90)
            u_l = rng.random()
            if u_l < 0.30:
                n_blk = 1
                dur_s = rng.randint(60, 360)
            elif u_l < 0.65:
                n_blk = 2
                dur_s = rng.randint(90, 480)
            else:
                n_blk = 3
                dur_s = rng.randint(120, 540)
            events.append({
                "slot": slot,
                "t_0": t_0,
                "t_issue": t_0 + 60,
                "t_act": t_0 + 70,
                "n_blk": n_blk,
                "dur_s": dur_s,
            })
        shifts.append({
            "shift_id": i + 1,
            "seed": 9101 + i,
            "regime": "surge_15pct" if is_surge else "nominal",
            "load_factor": lf,
            "sim_end_s": 5400,
            "events": events,
        })
    return shifts


def extract_causal_features_at_issue(
    series_10s: list[dict[str, float]],
    t_0: int,
    t_issue: int,
    n_blk: int,
    cycle_s: int = 108,
) -> list[float]:
    """Extract 20 strictly causal operational features using ONLY detector bins with `t_end <= t_issue`.
    HARD-FILTERS out any `t_end > t_issue` before reading a single field -> guaranteed bit-invariant
    under future corruption!"""
    causal_rows = [r for r in series_10s if float(r["t_end"]) <= float(t_issue)]
    pre = [r for r in causal_rows if (t_0 - 300) < float(r["t_end"]) <= float(t_0)]
    post = [r for r in causal_rows if float(t_0) < float(r["t_end"]) <= float(t_issue)]
    post.sort(key=lambda r: float(r["t_end"]))

    def _mean(rows: list[dict[str, float]], key: str, default: float = 0.0) -> float:
        if not rows:
            return default
        vals = [float(r[key]) for r in rows]
        return sum(vals) / len(vals)

    pre_blk_occ = _mean(pre, "blk_occ", 0.05)
    pre_blk_spd = _mean(pre, "blk_spd", 13.5)
    pre_crit_occ = _mean(pre, "crit_occ", 0.10)
    pre_crit_spd = _mean(pre, "crit_spd", 13.0)
    pre_up_occ = _mean(pre, "up_occ", 0.10)
    pre_opp_occ = _mean(pre, "opp_occ", 0.10)
    pre_cross_occ = _mean(pre, "cross_occ", 0.08)

    post_blk_occ_mean = _mean(post, "blk_occ", pre_blk_occ)
    post_blk_occ_last = float(post[-1]["blk_occ"]) if post else pre_blk_occ
    post_blk_spd_last = float(post[-1]["blk_spd"]) if post else pre_blk_spd
    post_blk_halt_last = float(post[-1]["blk_halt"]) if post else 0.0
    post_crit_occ_mean = _mean(post, "crit_occ", pre_crit_occ)
    post_crit_occ_last = float(post[-1]["crit_occ"]) if post else pre_crit_occ
    post_crit_occ_first = float(post[0]["crit_occ"]) if post else pre_crit_occ
    post_crit_occ_slope = post_crit_occ_last - post_crit_occ_first
    post_crit_spd_last = float(post[-1]["crit_spd"]) if post else pre_crit_spd
    post_crit_spd_drop = pre_crit_spd - post_crit_spd_last
    post_up_occ_last = float(post[-1]["up_occ"]) if post else pre_up_occ
    still_blk = float(post[-1]["still_blk"]) if post else 0.0

    ang = 2.0 * math.pi * (float(t_0 % cycle_s) / float(cycle_s))
    return [
        round(float(n_blk) / 3.0, 6),
        round(still_blk, 6),
        round(math.sin(ang), 6),
        round(math.cos(ang), 6),
        round(pre_blk_occ, 6),
        round(pre_blk_spd, 6),
        round(pre_crit_occ, 6),
        round(pre_crit_spd, 6),
        round(pre_up_occ, 6),
        round(pre_opp_occ, 6),
        round(pre_cross_occ, 6),
        round(post_blk_occ_mean, 6),
        round(post_blk_occ_last, 6),
        round(post_blk_spd_last, 6),
        round(post_blk_halt_last, 6),
        round(post_crit_occ_mean, 6),
        round(post_crit_occ_last, 6),
        round(post_crit_occ_slope, 6),
        round(post_crit_spd_drop, 6),
        round(post_up_occ_last, 6),
    ]


class CausalClearanceDetector:
    """Strictly causal downstream detector clearance exit (ZERO access to oracle `inc_end_s`!).
    Declares clearance once `t >= t_act + min_active_s` and for `confirm_s` consecutive seconds the
    trailing 20-s incident-link speed >= `0.50 * v_ff`, occupancy <= `0.25`, and halted <= `2`,
    OR at a hard safety timeout `t >= t_0 + max_cap_s`."""

    def __init__(
        self,
        t_0: int,
        t_act: int,
        v_ff: float = 15.0,
        min_active_s: int = 30,
        confirm_s: int = 15,
        max_cap_s: int = 660,
    ):
        self.t_0 = int(t_0)
        self.t_act = int(t_act)
        self.v_ff = max(4.0, float(v_ff))
        self.min_active_s = int(min_active_s)
        self.confirm_s = int(confirm_s)
        self.max_cap_s = int(max_cap_s)
        self.spd_win: deque[float] = deque(maxlen=20)
        self.occ_win: deque[float] = deque(maxlen=20)
        self.ok_streak = 0
        self.cleared = False
        self.cleared_at: int | None = None
        self.exit_reason = "active"

    def update(self, t: int, spd_mps: float, occ: float, halted: float) -> bool:
        if self.cleared:
            return True
        self.spd_win.append(float(spd_mps))
        self.occ_win.append(float(occ))
        if t >= self.t_0 + self.max_cap_s:
            self.cleared = True
            self.cleared_at = int(t)
            self.exit_reason = "safety_cap"
            return True
        if t < self.t_act + self.min_active_s:
            return False
        spd_avg = sum(self.spd_win) / len(self.spd_win)
        occ_avg = sum(self.occ_win) / len(self.occ_win)
        if spd_avg >= 0.50 * self.v_ff and occ_avg <= 0.25 and halted <= 2.0:
            self.ok_streak += 1
        else:
            self.ok_streak = 0
        if self.ok_streak >= self.confirm_s:
            self.cleared = True
            self.cleared_at = int(t)
            self.exit_reason = "detector_recovery"
            return True
        return False


def predict_frozen_logreg(feats: list[float], model_dict: dict[str, Any]) -> float:
    """Pure-Python deterministic prediction for a frozen standardized L2 logistic regression."""
    mu = model_dict["scaler_mean"]
    sd = model_dict["scaler_scale"]
    coef = model_dict["coef"]
    b = float(model_dict["intercept"])
    z = b + sum(float(c) * (float(x) - float(m)) / max(1e-9, float(s)) for x, m, s, c in zip(feats, mu, sd, coef))
    z = max(-35.0, min(35.0, z))
    return 1.0 / (1.0 + math.exp(-z))


def _scaled_spec(base_spec: dict, load_factor: float, t_0: int, dur_s: int, sim_end_s: int = 2700) -> dict:
    sp = dict(base_spec)
    sp["sim_end_s"] = sim_end_s
    sp["inc_start_s"] = int(t_0)
    sp["inc_dur_s"] = int(dur_s)
    sp["inc_end_s"] = int(t_0) + int(dur_s)
    sp["main_aff_vph"] = float(base_spec["main_aff_vph"]) * float(load_factor)
    sp["main_opp_vph"] = float(base_spec["main_opp_vph"]) * float(load_factor)
    sp["cross_vph_per_dir"] = float(base_spec["cross_vph_per_dir"]) * float(load_factor)
    return sp


def generate_multi_event_demand(
    base_spec: dict,
    bypass_route: list[str],
    turn_routes: dict[str, list[str]],
    seed: int,
    load_factor: float,
    events: list[dict[str, Any]],
    bypass_frac: float,
    sim_end_s: int = 5400,
) -> list[tuple[float, str, str, str, str]]:
    """Decoupled demand_rng vs route_rng for continuous 90-min (5,400-s) multi-event shift.
    Exact identical departure schedule across ALL trigger policies!"""
    demand_rng = random.Random(seed * 7919 + 17)
    route_rng = random.Random(seed * 104729 + 31)
    vehs: list[tuple[float, str, str, str, str]] = []
    # Exogenous traveler navigation diversion during real physical incidents [t_0 + 70, t_0 + dur + 180]
    div_windows = [(int(ev["t_act"]), int(ev["t_0"]) + int(ev["dur_s"]) + 180) for ev in events]

    def in_div(t: float) -> bool:
        return any(lo <= t <= hi for lo, hi in div_windows)

    def gen_stream(prefix: str, base_rid: str, vph: float, div_rid: str | None = None):
        if vph <= 0:
            return
        lam = vph / 3600.0
        t = demand_rng.expovariate(lam)
        idx = 0
        while t < sim_end_s - 60:
            u_div = route_rng.random()
            rid = base_rid
            vid = f"{prefix}_{idx}"
            if div_rid and bypass_frac > 0.0 and in_div(t) and u_div < bypass_frac:
                rid = div_rid
                vid = f"byp_{idx}"
            vehs.append((round(t, 2), vid, rid, base_rid, v8.classify_subgroup(vid, base_spec)))
            idx += 1
            t += demand_rng.expovariate(lam)

    gen_stream("aff", "r_main_aff", base_spec["main_aff_vph"] * load_factor, "r_bypass_aff" if bypass_route else None)
    gen_stream("opp", "r_main_opp", base_spec["main_opp_vph"] * load_factor)
    tf = float(base_spec.get("turn_frac", 0.0))
    for cname in base_spec["cross_routes"]:
        vph = base_spec["cross_vph_per_dir"] * load_factor
        if cname in turn_routes and tf > 0:
            gen_stream(cname, f"r_{cname}", vph * (1.0 - tf))
            gen_stream(f"{cname}_T", f"r_{cname}_T", vph * tf)
        else:
            gen_stream(cname, f"r_{cname}", vph)
    vehs.sort(key=lambda x: (x[0], x[1]))
    return vehs


# ======================================================================================
# 2. SINGLE-INCIDENT RUNNER (C1 DATA COLLECTION & C3 COUNTERFACTUAL ARMS)
# ======================================================================================
def run_single_incident_v10(job: dict[str, Any]) -> dict[str, Any]:
    sumo_bin, _ = v8.configure_sumo_runtime()
    import traci  # noqa: E402

    ev = job["event"]
    base_spec = job["base_spec"]
    t_0 = int(ev["t_0"])
    t_issue = int(ev["t_issue"])
    t_act = int(ev["t_act"])
    dur_s = int(ev["dur_s"])
    n_blk = int(ev["n_blk"])
    lf = float(ev["load_factor"])
    seed = int(ev["seed"])
    bypass_frac = float(job["bypass_frac"])
    arm = job["arm"]  # Baseline_Fixed | FixedHold_Causal | SA_WH_Dir_Causal | FixedHold_OracleExit | Varaiya_Exact | Gregoire_Exact
    sim_end_s = 2700
    spec = _scaled_spec(base_spec, lf, t_0, dur_s, sim_end_s=sim_end_s)

    net_path = Path(job["net_path"])
    byp = job["bypass_route"]
    trs = job["turn_routes"]
    masks = job["tls_masks"]
    rff = job["route_ff_map"]
    elen = job["edge_len_m"]
    elan = job["edge_lanes_net"]
    mov_caps = job["mov_caps"]
    route_turn_lut = job["route_turn_lut"]
    collect_feats = bool(job.get("collect_feats", False))
    params = dict(v8.FROZEN_OPERATING_LAW_PARAMS)

    tmpdir = Path(tempfile.mkdtemp(prefix=f"v10r3_i{ev['inc_id']}_{arm}_"))
    try:
        rou_path = tmpdir / "routes.rou.xml"
        trip_path = tmpdir / "tripinfo.xml"
        summ_path = tmpdir / "summary.xml"
        # Diversion window begins strictly at t_act (identical for baseline and metered arms at bypass_frac!)
        spec_dem = dict(spec)
        spec_dem["inc_start_s"] = t_act - 30  # generate_decoupled_demand uses inc_start_s + 30 == t_act!
        vehs = v8.generate_decoupled_demand(spec_dem, byp, trs, seed, True, bypass_frac, diversion_window_active=(bypass_frac > 0.0))
        v8.write_routes_xml_v8(rou_path, spec_dem, byp, trs, vehs)
        veh_meta = {vid: (dep, base_rid, sg) for dep, vid, _, base_rid, sg in vehs}
        veh_rid = {vid: rid for _, vid, rid, _, _ in vehs}
        dem_hash = hashlib.sha256(
            ";".join(f"{dep:.2f},{vid},{rid}" for dep, vid, rid, _, _ in vehs).encode("utf-8")
        ).hexdigest()[:16]

        cmd = [
            sumo_bin, "-n", str(net_path), "-r", str(rou_path),
            "--tripinfo-output", str(trip_path),
            "--tripinfo-output.write-unfinished", "true",
            "--summary-output", str(summ_path),
            "--step-length", "1.0",
            "--time-to-teleport", "-1",
            "--collision.action", "warn",
            "--seed", str(seed),
            "--no-warnings", "true",
            "--no-step-log", "true",
        ]
        traci.start(cmd)

        ctrls = {
            tid: v8.FairNEMAControllerV8(
                tid, masks[tid], spec["cycle_s"], spec["g_main"], spec["g_cross"],
                spec["yellow_s"], spec["allred_s"], spec["g_min"],
            )
            for _, tid, _ in spec["tls_ordered"]
        }
        zone_tids = set(spec["tls_mp_edges"].keys())
        block_edge = spec["block_edge"]
        all_mon = set(spec["upstream_guard_edges"]) | set(spec["crit_block_edges"]) | {block_edge}
        cross_in_all: set[str] = set()
        for med in spec["tls_mp_edges"].values():
            all_mon.update(med["in_aff"])
            all_mon.update(med["dn_aff"])
            all_mon.update(med["in_opp"])
            all_mon.update(med["dn_opp"])
            for cm in med["cross_movements"]:
                all_mon.update(cm["in"])
                all_mon.update(cm["dn"])
                cross_in_all.update(cm["in"])
        valid_edges = set(traci.edge.getIDList())
        valid_lanes = set(traci.lane.getIDList())
        blk_lane_ids = [f"{block_edge}_{li}" for li in range(n_blk) if f"{block_edge}_{li}" in valid_lanes]
        orig_spds = {lid: traci.lane.getMaxSpeed(lid) for lid in blk_lane_ids}
        v_ff_blk = max(5.0, float(traci.lane.getMaxSpeed(f"{block_edge}_0")))

        def block_cap(elist: list[str]) -> float:
            return max(1.0, sum(float(elen.get(e, 0.0)) * max(1, int(elan.get(e, 1))) / 7.0 for e in elist if e in elen))

        all_caps = [1.0]
        for med in spec["tls_mp_edges"].values():
            for grp in (med["in_aff"], med["dn_aff"], med["in_opp"], med["dn_opp"]):
                if grp:
                    all_caps.append(block_cap(grp))
            for cm in med["cross_movements"]:
                all_caps.append(block_cap(cm["in"]))
                all_caps.append(block_cap(cm["dn"]))
        C_inf_zone = max(all_caps)

        is_mp = arm in ("Varaiya_Exact", "Gregoire_Exact")
        use_causal_exit = arm in ("FixedHold_Causal", "SA_WH_Dir_Causal")
        is_dir = arm in ("SA_WH_Dir_Causal", "SA_WH_Dir_OracleExit")
        clr_det = CausalClearanceDetector(t_0=t_0, t_act=t_act, v_ff=v_ff_blk, min_active_s=30, confirm_s=15, max_cap_s=660)
        hold_fixed = int(round(spec["block_len_m"] / spec["wave_w_mps"]))
        hold_sawh = int(round(hold_fixed * float(params["sawh_hold_scale"])))
        g_m_nom, g_c_nom, g_min = spec["g_main"], spec["g_cross"], spec["g_min"]
        tot_g = g_m_nom + g_c_nom
        meter_list = spec["meter_tls"]
        local_tid = spec["local_tls"]

        # Sensor latency buffer for real-time control = 10 s (matches t_act = t_issue + 10 s!)
        buf: deque[dict[str, Any]] = deque(maxlen=11)

        # 10-s accumulator for strictly causal feature extraction at t_issue
        series_10s: list[dict[str, float]] = []
        acc = {k: 0.0 for k in ("blk_occ", "blk_spd", "blk_halt", "crit_occ", "crit_spd", "crit_halt", "up_occ", "up_spd", "opp_occ", "cross_occ")}
        acc_n = 0

        # Physical target trackers
        t_end_phys = t_0 + dur_s
        hor_end = min(sim_end_s - 1, t_0 + 1200)
        pre_issue_max_crit_rho = 0.0
        post_issue_max_crit_rho = 0.0
        t_hit_map: dict[str, int | None] = {"0.45": None, "0.55": None, "0.65": None}
        pre_hit_map: dict[str, int] = {"0.45": 0, "0.55": 0, "0.65": 0}
        crit_lockup_s = crit_cross_g_s = collisions = teleports = 0

        opp_edges = ["1190619813", "1024402665#0"]
        cross_edges = spec["crit_cross_edges"]

        for t in range(sim_end_s):
            if t == t_0:
                for lid in blk_lane_ids:
                    traci.lane.setMaxSpeed(lid, 0.001)
            elif t == t_end_phys:
                for lid in blk_lane_ids:
                    traci.lane.setMaxSpeed(lid, orig_spds[lid])

            ev_now = {e: float(traci.edge.getLastStepVehicleNumber(e)) for e in all_mon if e in valid_edges}
            _, _, up_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, spec["upstream_guard_edges"])
            _, _, crit_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, spec["crit_block_edges"])
            _, _, blk_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, [block_edge])
            blk_spd = float(traci.edge.getLastStepMeanSpeed(block_edge))
            blk_halt = float(traci.edge.getLastStepHaltingNumber(block_edge))

            if t_0 <= t <= t_issue:
                pre_issue_max_crit_rho = max(pre_issue_max_crit_rho, crit_rho)
                for th_s, th_v in (("0.45", 0.45), ("0.55", 0.55), ("0.65", 0.65)):
                    if crit_rho >= th_v:
                        pre_hit_map[th_s] = 1
            elif t_issue < t <= hor_end:
                post_issue_max_crit_rho = max(post_issue_max_crit_rho, crit_rho)
                for th_s, th_v in (("0.45", 0.45), ("0.55", 0.55), ("0.65", 0.65)):
                    if t_hit_map[th_s] is None and crit_rho >= th_v:
                        t_hit_map[th_s] = t

            if collect_feats and (t_0 - 300) <= t <= (t_issue + 120):
                crit_spd = float(np.mean([traci.edge.getLastStepMeanSpeed(e) for e in spec["crit_block_edges"] if e in valid_edges]))
                crit_halt = float(sum(traci.edge.getLastStepHaltingNumber(e) for e in spec["crit_block_edges"] if e in valid_edges))
                up_spd = float(np.mean([traci.edge.getLastStepMeanSpeed(e) for e in spec["upstream_guard_edges"] if e in valid_edges]))
                _, _, opp_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, opp_edges)
                _, _, cr_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, cross_edges)
                acc["blk_occ"] += blk_rho
                acc["blk_spd"] += blk_spd
                acc["blk_halt"] += blk_halt
                acc["crit_occ"] += crit_rho
                acc["crit_spd"] += crit_spd
                acc["crit_halt"] += crit_halt
                acc["up_occ"] += up_rho
                acc["up_spd"] += up_spd
                acc["opp_occ"] += opp_rho
                acc["cross_occ"] += cr_rho
                acc_n += 1
                if acc_n == 10 or t == t_issue:
                    row10 = {k: acc[k] / acc_n for k in acc}
                    row10["t_end"] = float(t)
                    row10["still_blk"] = 1.0 if (t_0 <= t < t_end_phys) else 0.0
                    series_10s.append(row10)
                    for k in acc:
                        acc[k] = 0.0
                    acc_n = 0

            # Causal exit state uses ONLY delayed detector readings (zero oracle inc_end_s!)
            mp_snap = {}
            if is_mp:
                cvids = {e: traci.edge.getLastStepVehicleIDs(e) for e in cross_in_all if e in valid_edges}
                for mtid, med in spec["tls_mp_edges"].items():
                    n_aff, c_aff, _, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, med["in_aff"])
                    n_dn, c_dn, _, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, med["dn_aff"])
                    n_opp, c_opp, _, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, med["in_opp"])
                    n_dno, c_dno, _, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, med["dn_opp"])
                    cr_l = []
                    for ci, cm in enumerate(med["cross_movements"]):
                        nci, cci, _, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, cm["in"])
                        ncd, ccd, _, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, cm["dn"])
                        xt = xr = 0.0
                        for ce in cm["in"]:
                            for vid in cvids.get(ce, ()):
                                if route_turn_lut.get(veh_rid.get(vid, ""), {}).get((mtid, ci), "thru") == "turn_aff":
                                    xr += 1.0
                                else:
                                    xt += 1.0
                        cr_l.append({
                            "X_in": nci, "C_in": cci, "x_thru": xt, "x_turn": xr,
                            "X_dn": ncd, "C_dn": ccd,
                            "c_thru": mov_caps[mtid]["cross"][ci]["c_thru"],
                            "c_turn": mov_caps[mtid]["cross"][ci]["c_turn"],
                            "turn_to_aff": float(cm.get("turn_to_aff", 0.0)),
                        })
                    mp_snap[mtid] = {
                        "x_aff": n_aff, "C_aff": c_aff, "c_aff_lanes": mov_caps[mtid]["c_aff"],
                        "X_dn": n_dn, "C_dn": c_dn,
                        "x_opp": n_opp, "C_opp": c_opp, "c_opp_lanes": mov_caps[mtid]["c_opp"],
                        "X_dn_opp": n_dno, "C_dn_opp": c_dno,
                        "cross": cr_l,
                    }

            buf.append({
                "t": t, "up_rho": up_rho, "crit_rho": crit_rho,
                "blk_spd": blk_spd, "blk_rho": blk_rho, "blk_halt": blk_halt,
                "mp": mp_snap,
            })
            obs = buf[0]

            if (use_causal_exit or is_mp) and t >= t_act and not clr_det.cleared:
                clr_det.update(t, obs["blk_spd"], obs["blk_rho"], obs["blk_halt"])

            for _, tid, _ in spec["tls_ordered"]:
                desired_phase: str | None = None
                cut_aff_now = False
                gm, gc, g_aff = g_m_nom, g_c_nom, None

                if arm == "Baseline_Fixed" or tid not in zone_tids:
                    pass
                elif arm == "Varaiya_Exact":
                    ms = obs["mp"][tid]
                    dn_blk = bool(tid == local_tid and (t >= t_act) and (n_blk == 3) and (not clr_det.cleared))
                    main_mvs = [
                        {"x_lm": ms["x_aff"], "c_lm": ms["c_aff_lanes"], "dn": [(1.0, ms["X_dn"])], "blocked": dn_blk},
                        {"x_lm": ms["x_opp"], "c_lm": ms["c_opp_lanes"], "dn": [(1.0, ms["X_dn_opp"])], "blocked": False},
                    ]
                    cross_mvs = []
                    for cm in ms["cross"]:
                        cross_mvs.append({"x_lm": cm["x_thru"], "c_lm": cm["c_thru"], "dn": [(1.0, cm["X_dn"])], "blocked": False})
                        if cm["c_turn"] > 0 and cm["turn_to_aff"] > 0:
                            cross_mvs.append({"x_lm": cm["x_turn"], "c_lm": cm["c_turn"], "dn": [(1.0, ms["X_dn"])], "blocked": dn_blk})
                    p_m, q_m = r2.varaiya_2013_phase_pressure(main_mvs)
                    p_c, q_c = r2.varaiya_2013_phase_pressure(cross_mvs)
                    desired_phase = r2.select_work_conserving_phase(p_m, p_c, q_m, q_c, ctrls[tid].phase)
                elif arm == "Gregoire_Exact":
                    ms = obs["mp"][tid]
                    dn_blk = bool(tid == local_tid and (t >= t_act) and (n_blk == 3) and (not clr_det.cleared))
                    main_mvs = [
                        {"x_ab": ms["x_aff"], "X_a": ms["x_aff"], "C_a": ms["C_aff"], "X_b": ms["X_dn"], "C_b": ms["C_dn"], "c_ab": ms["c_aff_lanes"], "downstream_blocked": dn_blk},
                        {"x_ab": ms["x_opp"], "X_a": ms["x_opp"], "C_a": ms["C_opp"], "X_b": ms["X_dn_opp"], "C_b": ms["C_dn_opp"], "c_ab": ms["c_opp_lanes"], "downstream_blocked": False},
                    ]
                    cross_mvs = []
                    for cm in ms["cross"]:
                        cross_mvs.append({"x_ab": cm["x_thru"], "X_a": cm["X_in"], "C_a": cm["C_in"], "X_b": cm["X_dn"], "C_b": cm["C_dn"], "c_ab": cm["c_thru"], "downstream_blocked": False})
                        if cm["c_turn"] > 0 and cm["turn_to_aff"] > 0:
                            cross_mvs.append({"x_ab": cm["x_turn"], "X_a": cm["X_in"], "C_a": cm["C_in"], "X_b": ms["X_dn"], "C_b": ms["C_dn"], "c_ab": cm["c_turn"], "downstream_blocked": dn_blk})
                    p_m, _, q_m = r2.gregoire_2015_alg1_phase_pressure(main_mvs, C_inf_zone, m=2.0)
                    p_c, _, q_c = r2.gregoire_2015_alg1_phase_pressure(cross_mvs, C_inf_zone, m=2.0)
                    desired_phase = r2.select_work_conserving_phase(p_m, p_c, q_m, q_c, ctrls[tid].phase)
                elif arm in ("FixedHold_Causal", "SA_WH_Dir_Causal", "FixedHold_OracleExit", "SA_WH_Dir_OracleExit"):
                    if use_causal_exit:
                        active_inc = bool(t >= t_act and not clr_det.cleared)
                        since_clr = (t - clr_det.cleared_at) if (clr_det.cleared and clr_det.cleared_at is not None) else -1
                    else:
                        active_inc = bool(t_act <= t < t_end_phys + 10)
                        since_clr = (t - (t_end_phys + 10)) if t >= (t_end_phys + 10) else -1
                    if arm.startswith("FixedHold"):
                        gate_on = active_inc or (0 <= since_clr < hold_fixed)
                        strength = 1.0 if gate_on else 0.0
                    else:
                        gate_on = active_inc or (0 <= since_clr < hold_sawh)
                        if gate_on:
                            r_lo, r_hi = float(params["sawh_rho_lo"]), float(params["sawh_rho_hi"])
                            hd = max(0.0, min(1.0, (r_hi - obs["up_rho"]) / (r_hi - r_lo)))
                            if (not active_inc) and obs["crit_rho"] < 0.22:
                                hd *= 0.35
                            strength = hd
                        else:
                            strength = 0.0
                    if gate_on and strength > 0.02:
                        if tid in meter_list:
                            hop_w = 1.0 if tid == meter_list[0] else 0.72
                            eff_s = strength * hop_w
                            if is_dir:
                                gm, gc = g_m_nom, g_c_nom
                                g_aff = max(g_min, int(round(g_m_nom - eff_s * (g_m_nom - g_min))))
                            else:
                                t_gm = max(g_min, int(round(float(params["sawh_min_share"]) * tot_g)))
                                gm = max(g_min, int(round(g_m_nom - eff_s * (g_m_nom - t_gm))))
                                gc = tot_g - gm
                        elif tid == local_tid and (active_inc or obs["crit_rho"] > 0.35):
                            t_gm = max(g_min, int(round(0.45 * tot_g)))
                            gm = max(g_min, int(round(g_m_nom - 0.75 * strength * (g_m_nom - t_gm))))
                            gc = tot_g - gm
                else:
                    raise ValueError(f"Unknown arm: {arm}")

                ctrls[tid].set_targets(gm, gc, g_aff)
                traci.trafficlight.setRedYellowGreenState(tid, ctrls[tid].step(desired_phase=desired_phase, cut_aff_now=cut_aff_now))

            traci.simulationStep()
            if ctrls[spec["crit_junction_tls"]].phase == "CROSS_G":
                crit_cross_g_s += 1
                if any(traci.edge.getLastStepHaltingNumber(e) >= 3 and traci.edge.getLastStepMeanSpeed(e) < 1.5 for e in cross_edges if e in valid_edges):
                    crit_lockup_s += 1
            collisions += traci.simulation.getCollidingVehiclesNumber()
            teleports += traci.simulation.getStartingTeleportNumber()

        traci.close()

        recon = r2.verify_and_reconcile_sumo_outputs(trip_path, summ_path, veh_meta, rff, float(sim_end_s), teleports)
        safety_viols = sum(c.safety_violations for c in ctrls.values())
        max_cont_g = max((c.max_link_cont_green for tid, c in ctrls.items() if tid in zone_tids), default=0)
        g_max_zone = max((ctrls[tid].g_max for tid in zone_tids), default=0)
        if safety_viols > 0 or max_cont_g > g_max_zone:
            raise RuntimeError(f"Safety violation inc={ev['inc_id']} arm={arm}: viols={safety_viols} maxG={max_cont_g}")

        rec: dict[str, Any] = {
            "inc_id": int(ev["inc_id"]),
            "split": ev["split"],
            "regime": ev["regime"],
            "seed": seed,
            "t_0": t_0,
            "t_issue": t_issue,
            "t_act": t_act,
            "n_blk": n_blk,
            "dur_s": dur_s,
            "load_factor": lf,
            "dispatch_clock_s": int(ev["dispatch_clock_s"]),
            "bypass_frac": round(bypass_frac, 4),
            "arm": arm,
            "demand_hash": dem_hash,
            "pre_issue_max_crit_rho": round(pre_issue_max_crit_rho, 4),
            "post_issue_max_crit_rho": round(post_issue_max_crit_rho, 4),
            "pre_hit_065": pre_hit_map["0.65"],
            "pre_hit_055": pre_hit_map["0.55"],
            "pre_hit_045": pre_hit_map["0.45"],
            "y_065": int(t_hit_map["0.65"] is not None),
            "y_055": int(t_hit_map["0.55"] is not None),
            "y_045": int(t_hit_map["0.45"] is not None),
            "t_hit_065": t_hit_map["0.65"],
            "t_hit_055": t_hit_map["0.55"],
            "t_hit_045": t_hit_map["0.45"],
            "causal_exit_t": clr_det.cleared_at if (use_causal_exit or is_mp) else None,
            "causal_exit_reason": clr_det.exit_reason if (use_causal_exit or is_mp) else None,
            "causal_exit_lag_s": (clr_det.cleared_at - t_end_phys) if (clr_det.cleared_at is not None) else None,
            "crit_lockup_pct": round(100.0 * crit_lockup_s / max(1, crit_cross_g_s), 3),
            "max_link_cont_green_zone": int(max_cont_g),
            "g_max_zone": int(g_max_zone),
            "collisions": int(collisions),
            "teleports": int(teleports),
            "safety_violations": int(safety_viols),
            **recon,
        }
        if collect_feats:
            rec["features_at_issue"] = extract_causal_features_at_issue(series_10s, t_0=t_0, t_issue=t_issue, n_blk=n_blk)
            # Runtime self-check: corrupt t_end > t_issue rows -> assert exact bit-identical feature vector!
            corr = [({k: (1e9 if k != "t_end" else v) for k, v in r.items()} if r["t_end"] > t_issue else r) for r in series_10s]
            assert rec["features_at_issue"] == extract_causal_features_at_issue(corr, t_0=t_0, t_issue=t_issue, n_blk=n_blk), "Causality violation!"
        return rec
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


# ======================================================================================
# 3. CONTINUOUS 90-MIN (5,400-s) MULTI-EVENT LIVE-PREDICTOR SHIFT RUNNER
# ======================================================================================
def run_continuous_shift_v10(job: dict[str, Any]) -> dict[str, Any]:
    """Run one 5,400-s (90-min) real-OSM SLC shift with 3 real registered physical incidents,
    evaluating the FROZEN probabilistic classifier LIVE inside TraCI at each `t_issue = t_0 + 60 s`!"""
    sumo_bin, _ = v8.configure_sumo_runtime()
    import traci  # noqa: E402

    sh = job["shift"]
    base_spec = job["base_spec"]
    events = sh["events"]
    seed = int(sh["seed"])
    lf = float(sh["load_factor"])
    sim_end_s = int(sh["sim_end_s"])
    bypass_frac = float(job["bypass_frac"])
    ctrl_mode = job["ctrl_mode"]        # FixedHold | SA_WH_Dir
    trigger_pol = job["trigger_pol"]    # Baseline_Fixed | Always_Meter | EqualRate_Prob | Live_Conformal_1 | Oracle_TrueLabel
    model_bundle = job["model_bundle"]  # frozen logreg + thresholds (+ pre-computed per-shift alpha_0/1 for ACI!)
    oracle_labels = job.get("oracle_labels", [0, 0, 0])

    net_path = Path(job["net_path"])
    byp = job["bypass_route"]
    trs = job["turn_routes"]
    masks = job["tls_masks"]
    rff = job["route_ff_map"]
    elen = job["edge_len_m"]
    elan = job["edge_lanes_net"]
    params = dict(v8.FROZEN_OPERATING_LAW_PARAMS)

    tmpdir = Path(tempfile.mkdtemp(prefix=f"v10sh_{sh['shift_id']}_{ctrl_mode}_{trigger_pol}_"))
    try:
        rou_path = tmpdir / "routes.rou.xml"
        trip_path = tmpdir / "tripinfo.xml"
        summ_path = tmpdir / "summary.xml"
        vehs = generate_multi_event_demand(base_spec, byp, trs, seed, lf, events, bypass_frac, sim_end_s=sim_end_s)
        v8.write_routes_xml_v8(rou_path, base_spec, byp, trs, vehs)
        veh_meta = {vid: (dep, base_rid, sg) for dep, vid, _, base_rid, sg in vehs}
        dem_hash = hashlib.sha256(
            ";".join(f"{dep:.2f},{vid},{rid}" for dep, vid, rid, _, _ in vehs).encode("utf-8")
        ).hexdigest()[:16]

        cmd = [
            sumo_bin, "-n", str(net_path), "-r", str(rou_path),
            "--tripinfo-output", str(trip_path),
            "--tripinfo-output.write-unfinished", "true",
            "--summary-output", str(summ_path),
            "--step-length", "1.0",
            "--time-to-teleport", "-1",
            "--collision.action", "warn",
            "--seed", str(seed),
            "--no-warnings", "true",
            "--no-step-log", "true",
        ]
        traci.start(cmd)

        ctrls = {
            tid: v8.FairNEMAControllerV8(
                tid, masks[tid], base_spec["cycle_s"], base_spec["g_main"], base_spec["g_cross"],
                base_spec["yellow_s"], base_spec["allred_s"], base_spec["g_min"],
            )
            for _, tid, _ in base_spec["tls_ordered"]
        }
        zone_tids = set(base_spec["tls_mp_edges"].keys())
        block_edge = base_spec["block_edge"]
        all_mon = set(base_spec["upstream_guard_edges"]) | set(base_spec["crit_block_edges"]) | {block_edge}
        opp_edges = ["1190619813", "1024402665#0"]
        cross_edges = base_spec["crit_cross_edges"]
        all_mon.update(opp_edges)
        all_mon.update(cross_edges)
        valid_edges = set(traci.edge.getIDList())
        valid_lanes = set(traci.lane.getIDList())
        orig_lane_spds = {f"{block_edge}_{li}": traci.lane.getMaxSpeed(f"{block_edge}_{li}") for li in range(3) if f"{block_edge}_{li}" in valid_lanes}
        v_ff_blk = max(5.0, float(orig_lane_spds[f"{block_edge}_0"]))

        hold_fixed = int(round(base_spec["block_len_m"] / base_spec["wave_w_mps"]))
        hold_sawh = int(round(hold_fixed * float(params["sawh_hold_scale"])))
        g_m_nom, g_c_nom, g_min = base_spec["g_main"], base_spec["g_cross"], base_spec["g_min"]
        tot_g = g_m_nom + g_c_nom
        meter_list = base_spec["meter_tls"]
        local_tid = base_spec["local_tls"]
        is_dir = (ctrl_mode == "SA_WH_Dir")

        buf: deque[dict[str, Any]] = deque(maxlen=11)
        series_10s: list[dict[str, float]] = []
        acc = {k: 0.0 for k in ("blk_occ", "blk_spd", "blk_halt", "crit_occ", "crit_spd", "crit_halt", "up_occ", "up_spd", "opp_occ", "cross_occ")}
        acc_n = 0

        decisions: list[dict[str, Any]] = []
        active_det: CausalClearanceDetector | None = None
        hold_until_t = -1
        ev_max_crit_rho = [0.0, 0.0, 0.0]
        ev_t_hit_065: list[int | None] = [None, None, None]

        # Compact 60-s throughput & exit-queue trajectory (saved for high-delay analysis!)
        traj_arrived_60s: list[int] = []
        traj_halted_60s: list[int] = []
        traj_crit_rho_60s: list[float] = []
        arr_acc_60 = 0
        collisions = teleports = 0

        # Online threshold bundle
        lr_mod = model_bundle["logreg"]
        q0_thr = float(model_bundle["q0_single_1_prob_thresh"])  # P(Y=1) >= q0_thr excludes 0 -> {1} under Mondrian!
        eq_thr = float(model_bundle["equal_rate_prob_thresh"])
        # Adaptive alpha_0 per shift supplied from causal prior-shift ACI state (updated strictly across completed shifts!)
        cal_s0 = model_bundle["cal_scores_y0_sorted"]
        alpha0_live = float(job.get("alpha0_init", model_bundle.get("alpha", 0.10)))
        n_c0 = len(cal_s0)

        def _mondrian_q(scores_sorted: list[float], a_t: float) -> float:
            if a_t <= 0.0:
                return 1.0
            if a_t >= 1.0:
                return 0.0
            idx = min(len(scores_sorted) - 1, max(0, int(math.ceil((len(scores_sorted) + 1) * (1.0 - a_t))) - 1))
            return float(scores_sorted[idx])

        # Also track within-shift online matured feedback (event 0 completes before event 2!)
        ev_issued_p: dict[int, float] = {}
        ev_acted: dict[int, bool] = {}
        ev_updated: set[int] = set()

        for t in range(sim_end_s):
            # Apply physical lane blockages across the 3 events
            blk_now_n = 0
            for ev in events:
                if ev["t_0"] <= t < ev["t_0"] + ev["dur_s"]:
                    blk_now_n = max(blk_now_n, int(ev["n_blk"]))
            for ev in events:
                if t == ev["t_0"]:
                    for li in range(int(ev["n_blk"])):
                        lid = f"{block_edge}_{li}"
                        if lid in orig_lane_spds:
                            traci.lane.setMaxSpeed(lid, 0.001)
                elif t == ev["t_0"] + ev["dur_s"]:
                    for li in range(3):
                        lid = f"{block_edge}_{li}"
                        if lid in orig_lane_spds:
                            traci.lane.setMaxSpeed(lid, orig_lane_spds[lid])

            ev_now = {e: float(traci.edge.getLastStepVehicleNumber(e)) for e in all_mon if e in valid_edges}
            _, _, up_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, base_spec["upstream_guard_edges"])
            _, _, crit_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, base_spec["crit_block_edges"])
            _, _, blk_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, [block_edge])
            blk_spd = float(traci.edge.getLastStepMeanSpeed(block_edge))
            blk_halt = float(traci.edge.getLastStepHaltingNumber(block_edge))
            crit_spd = float(np.mean([traci.edge.getLastStepMeanSpeed(e) for e in base_spec["crit_block_edges"] if e in valid_edges]))
            crit_halt = float(sum(traci.edge.getLastStepHaltingNumber(e) for e in base_spec["crit_block_edges"] if e in valid_edges))
            up_spd = float(np.mean([traci.edge.getLastStepMeanSpeed(e) for e in base_spec["upstream_guard_edges"] if e in valid_edges]))
            _, _, opp_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, opp_edges)
            _, _, cr_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, cross_edges)

            for si, ev in enumerate(events):
                if ev["t_issue"] < t <= min(sim_end_s - 1, ev["t_0"] + 1200):
                    ev_max_crit_rho[si] = max(ev_max_crit_rho[si], crit_rho)
                    if ev_t_hit_065[si] is None and crit_rho >= 0.65:
                        ev_t_hit_065[si] = t
                # Causal within-shift ACI update on matured un-metered Y=0 horizon (1200 s)
                if trigger_pol == "Live_Conformal_1" and si in ev_issued_p and si not in ev_updated:
                    if t >= ev["t_0"] + 1200 and not ev_acted.get(si, False):
                        y_obs = 1 if ev_t_hit_065[si] is not None else 0
                        if y_obs == 0 and n_c0 > 0:
                            q0_cur = _mondrian_q(cal_s0, alpha0_live)
                            err0 = 1.0 if ev_issued_p[si] > q0_cur else 0.0
                            alpha0_live = max(0.005, min(0.50, alpha0_live + 0.02 * (0.10 - err0)))
                        ev_updated.add(si)

            acc["blk_occ"] += blk_rho
            acc["blk_spd"] += blk_spd
            acc["blk_halt"] += blk_halt
            acc["crit_occ"] += crit_rho
            acc["crit_spd"] += crit_spd
            acc["crit_halt"] += crit_halt
            acc["up_occ"] += up_rho
            acc["up_spd"] += up_spd
            acc["opp_occ"] += opp_rho
            acc["cross_occ"] += cr_rho
            acc_n += 1
            if acc_n == 10 or any(t == ev["t_issue"] for ev in events):
                row10 = {k: acc[k] / acc_n for k in acc}
                row10["t_end"] = float(t)
                row10["still_blk"] = 1.0 if blk_now_n > 0 else 0.0
                series_10s.append(row10)
                for k in acc:
                    acc[k] = 0.0
                acc_n = 0

            # Live prediction strictly at t == t_issue!
            for si, ev in enumerate(events):
                if t == ev["t_issue"]:
                    feats = extract_causal_features_at_issue(series_10s, t_0=ev["t_0"], t_issue=ev["t_issue"], n_blk=ev["n_blk"])
                    p_hat = predict_frozen_logreg(feats, lr_mod)
                    ev_issued_p[si] = p_hat
                    q0_cur = _mondrian_q(cal_s0, alpha0_live) if n_c0 > 0 else q0_thr
                    if trigger_pol == "Baseline_Fixed":
                        act = False
                    elif trigger_pol == "Always_Meter":
                        act = True
                    elif trigger_pol == "EqualRate_Prob":
                        act = (p_hat >= eq_thr)
                    elif trigger_pol == "Live_Conformal_1":
                        act = (p_hat > q0_cur)
                    elif trigger_pol == "Oracle_TrueLabel":
                        act = bool(oracle_labels[si] == 1)
                    else:
                        raise ValueError(f"Unknown trigger_pol: {trigger_pol}")
                    ev_acted[si] = act
                    decisions.append({
                        "slot": si, "t_0": ev["t_0"], "t_issue": ev["t_issue"], "t_act": ev["t_act"],
                        "n_blk": ev["n_blk"], "dur_s": ev["dur_s"],
                        "p_hat": round(p_hat, 5), "q0_used": round(q0_cur, 5), "acted": int(act),
                    })
                if t == ev["t_act"] and ev_acted.get(si, False):
                    active_det = CausalClearanceDetector(t_0=ev["t_0"], t_act=ev["t_act"], v_ff=v_ff_blk, min_active_s=30, confirm_s=15, max_cap_s=660)

            buf.append({"up_rho": up_rho, "crit_rho": crit_rho, "blk_spd": blk_spd, "blk_rho": blk_rho, "blk_halt": blk_halt})
            obs = buf[0]

            active_inc = False
            if active_det is not None:
                if active_det.update(t, obs["blk_spd"], obs["blk_rho"], obs["blk_halt"]):
                    hold_until_t = max(hold_until_t, t + (hold_sawh if is_dir else hold_fixed))
                    active_det = None
                else:
                    active_inc = True
            in_hold = (not active_inc) and (t < hold_until_t)

            for _, tid, _ in base_spec["tls_ordered"]:
                gm, gc, g_aff = g_m_nom, g_c_nom, None
                if trigger_pol != "Baseline_Fixed" and tid in zone_tids and (active_inc or in_hold):
                    if not is_dir:
                        strength = 1.0
                    else:
                        r_lo, r_hi = float(params["sawh_rho_lo"]), float(params["sawh_rho_hi"])
                        hd = max(0.0, min(1.0, (r_hi - obs["up_rho"]) / (r_hi - r_lo)))
                        if in_hold and obs["crit_rho"] < 0.22:
                            hd *= 0.35
                        strength = hd
                    if strength > 0.02:
                        if tid in meter_list:
                            eff_s = strength * (1.0 if tid == meter_list[0] else 0.72)
                            if is_dir:
                                g_aff = max(g_min, int(round(g_m_nom - eff_s * (g_m_nom - g_min))))
                            else:
                                t_gm = max(g_min, int(round(float(params["sawh_min_share"]) * tot_g)))
                                gm = max(g_min, int(round(g_m_nom - eff_s * (g_m_nom - t_gm))))
                                gc = tot_g - gm
                        elif tid == local_tid and (active_inc or obs["crit_rho"] > 0.35):
                            t_gm = max(g_min, int(round(0.45 * tot_g)))
                            gm = max(g_min, int(round(g_m_nom - 0.75 * strength * (g_m_nom - t_gm))))
                            gc = tot_g - gm
                ctrls[tid].set_targets(gm, gc, g_aff)
                traci.trafficlight.setRedYellowGreenState(tid, ctrls[tid].step())

            traci.simulationStep()
            arr_acc_60 += traci.simulation.getArrivedNumber()
            collisions += traci.simulation.getCollidingVehiclesNumber()
            teleports += traci.simulation.getStartingTeleportNumber()
            if (t + 1) % 60 == 0:
                traj_arrived_60s.append(int(arr_acc_60))
                arr_acc_60 = 0
                traj_halted_60s.append(int(sum(traci.edge.getLastStepHaltingNumber(e) for e in all_mon if e in valid_edges)))
                traj_crit_rho_60s.append(round(crit_rho, 3))

        traci.close()

        recon = r2.verify_and_reconcile_sumo_outputs(trip_path, summ_path, veh_meta, rff, float(sim_end_s), teleports)
        safety_viols = sum(c.safety_violations for c in ctrls.values())
        max_cont_g = max((c.max_link_cont_green for tid, c in ctrls.items() if tid in zone_tids), default=0)
        g_max_zone = max((ctrls[tid].g_max for tid in zone_tids), default=0)
        if safety_viols > 0 or max_cont_g > g_max_zone:
            raise RuntimeError(f"Shift safety violation: viols={safety_viols}, maxG={max_cont_g}")

        return {
            "shift_id": int(sh["shift_id"]),
            "seed": seed,
            "regime": sh["regime"],
            "load_factor": lf,
            "bypass_frac": round(bypass_frac, 4),
            "ctrl_mode": ctrl_mode,
            "trigger_pol": trigger_pol,
            "demand_hash": dem_hash,
            "n_acted": sum(d["acted"] for d in decisions),
            "decisions": decisions,
            "ev_max_crit_rho": [round(x, 4) for x in ev_max_crit_rho],
            "ev_y_065": [int(x is not None) for x in ev_t_hit_065],
            "ev_t_hit_065": ev_t_hit_065,
            "end_halted_zone": traj_halted_60s[-1] if traj_halted_60s else 0,
            "peak_halted_zone": max(traj_halted_60s) if traj_halted_60s else 0,
            "last_10min_arrived": sum(traj_arrived_60s[-10:]) if len(traj_arrived_60s) >= 10 else sum(traj_arrived_60s),
            "traj_60s": {
                "arrived": traj_arrived_60s,
                "halted_zone": traj_halted_60s,
                "crit_rho": traj_crit_rho_60s,
            } if recon["common_od_delay_vehh"] >= 300.0 or sh["shift_id"] in (1, 21) else None,
            "max_link_cont_green_zone": int(max_cont_g),
            "g_max_zone": int(g_max_zone),
            "collisions": int(collisions),
            "teleports": int(teleports),
            "safety_violations": int(safety_viols),
            **recon,
        }
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", required=True, choices=["c1_collect", "c3_counterfactual", "c3_continuous_shift"])
    ap.add_argument("--shard-id", required=True)
    ap.add_argument("--git-commit", default="")
    ap.add_argument("--id-range", required=True, help="1-based inclusive range e.g. 1-40")
    ap.add_argument("--bypass-frac", type=float, default=0.0)
    ap.add_argument("--arms", default="Baseline_Fixed")
    ap.add_argument("--ctrl-modes", default="FixedHold,SA_WH_Dir")
    ap.add_argument("--trigger-pols", default="Baseline_Fixed,Always_Meter,EqualRate_Prob,Live_Conformal_1")
    ap.add_argument("--model-bundle-json", default="")
    ap.add_argument("--shift-oracle-json", default="")
    ap.add_argument("--net-dir", required=True)
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--out-json", required=True)
    args = ap.parse_args()

    t0 = time.monotonic()
    v8.configure_sumo_runtime()
    spec = v8.REAL_OSM_SPECS["slc_700e_sb_osm"]
    net_path = Path(args.net_dir) / spec["net_file"]
    byp, trs, masks, rff, elen, elan = v8.prepare_city_runtime_v8(spec, net_path)
    mov_caps = r2.parse_movement_usable_lanes(net_path, spec, elan)
    route_turn_lut = r2._build_route_turn_lookup(spec, byp, trs)

    a_id, b_id = (int(x) for x in args.id_range.split("-"))
    jobs = []
    runs = []

    if args.mode in ("c1_collect", "c3_counterfactual"):
        cat = [ev for ev in build_incident_catalog() if a_id <= ev["inc_id"] <= b_id]
        arms = [x.strip() for x in args.arms.split(",") if x.strip()]
        for ev in cat:
            for arm in arms:
                jobs.append({
                    "event": ev,
                    "base_spec": spec,
                    "net_path": str(net_path),
                    "bypass_route": byp,
                    "turn_routes": trs,
                    "tls_masks": masks,
                    "route_ff_map": rff,
                    "edge_len_m": elen,
                    "edge_lanes_net": elan,
                    "mov_caps": mov_caps,
                    "route_turn_lut": route_turn_lut,
                    "bypass_frac": args.bypass_frac,
                    "arm": arm,
                    "collect_feats": (args.mode == "c1_collect" and arm == "Baseline_Fixed"),
                })
        with ProcessPoolExecutor(max_workers=args.workers) as ex:
            futs = [ex.submit(run_single_incident_v10, j) for j in jobs]
            for fut in as_completed(futs):
                runs.append(fut.result())
        runs.sort(key=lambda r: (r["inc_id"], r["arm"]))
    else:
        bundle = json.loads(Path(args.model_bundle_json).read_text(encoding="utf-8"))
        oracle_map = json.loads(Path(args.shift_oracle_json).read_text(encoding="utf-8")) if args.shift_oracle_json and Path(args.shift_oracle_json).exists() else {}
        shifts = [s for s in build_continuous_shift_catalog() if a_id <= s["shift_id"] <= b_id]
        cmodes = [x.strip() for x in args.ctrl_modes.split(",") if x.strip()]
        tpols = [x.strip() for x in args.trigger_pols.split(",") if x.strip()]
        for sh in shifts:
            for cm in cmodes:
                for tp in tpols:
                    if tp == "Baseline_Fixed" and cm != cmodes[0]:
                        continue
                    ok_key = f"{sh['shift_id']}_{args.bypass_frac:.2f}"
                    jobs.append({
                        "shift": sh,
                        "base_spec": spec,
                        "net_path": str(net_path),
                        "bypass_route": byp,
                        "turn_routes": trs,
                        "tls_masks": masks,
                        "route_ff_map": rff,
                        "edge_len_m": elen,
                        "edge_lanes_net": elan,
                        "bypass_frac": args.bypass_frac,
                        "ctrl_mode": cm,
                        "trigger_pol": tp,
                        "model_bundle": bundle,
                        "oracle_labels": oracle_map.get(ok_key, [0, 0, 0]),
                    })
        with ProcessPoolExecutor(max_workers=args.workers) as ex:
            futs = [ex.submit(run_continuous_shift_v10, j) for j in jobs]
            for fut in as_completed(futs):
                runs.append(fut.result())
        runs.sort(key=lambda r: (r["shift_id"], r["ctrl_mode"], r["trigger_pol"]))

    out = {
        "shard_id": args.shard_id,
        "task_id": os.environ.get("SCHEDULEURM_TASK_ID", ""),
        "git_commit": args.git_commit,
        "worker_sha256_16": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:16],
        "mode": args.mode,
        "bypass_frac": round(args.bypass_frac, 4),
        "feature_names": FEATURE_NAMES,
        "n_runs": len(runs),
        "elapsed_s": round(time.monotonic() - t0, 2),
        "exit_code": 0,
        "runs": runs,
    }
    out_p = Path(args.out_json)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps({
        "ok": True,
        "shard_id": args.shard_id,
        "mode": args.mode,
        "n_runs": len(runs),
        "maxG": max((r["max_link_cont_green_zone"] for r in runs), default=0),
        "teleports": sum(r["teleports"] for r in runs),
        "elapsed_s": out["elapsed_s"],
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

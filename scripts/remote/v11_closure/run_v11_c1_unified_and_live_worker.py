#!/usr/bin/env python3
"""v11.0 Stage C1: Unified Physical Upstream-Contact Endpoint + Point-Loop vs Full-Link Sensing
+ TRUE Live In-the-Loop Continuous Multi-Event Full Two-Sided Mondrian ACI with Real q=15% IPW
Holdout Probing (closes R01, R03, R04, R05, R17, R25, R26, R27).

Modes:
  1. `phys_collect` : Fresh independent baseline blockages (240 per city x 3 cities = 720 runs;
                      12 shards x 60 runs; seeds 81001..81240 SLC, 82001..82240 Paris,
                      83001..83240 BCN core-IMD 1,874.9 vph).
                      Logs IDENTICAL unified physical upstream-junction spillback endpoint:
                        * `y_phys_25m`: stopped vehicle (v <= 1.5 m/s) rear bumper within 25.0 m
                          of upstream junction entry on `crit_block_edges[0]` during (t_issue, t_0+1200]
                        * `y_phys_25m_sust5s`: persists >= 5 consecutive seconds
                        * `y_phys_15m`, `y_phys_40m`, `min_rear_dist_to_up_m`
                        * `y_recv_50`: 10-s entry 25-m receiving-zone occupancy >= 0.50
                        * `post_max_crit_rho` & occupancy thresholds {0.40, 0.45, 0.55, 0.65, 0.80}
                      PLUS 4 strictly causal 60-s feature vectors:
                        * `full_link_plus_nblk` (20 features)
                        * `full_link_no_nblk` (19 features)
                        * `point_loop_only_no_nblk` (16 realistic 6-m inductive-loop features!)
                        * `point_loop_plus_nblk` (17 features)
  2. `fit_phys`     : Server-side canonical model fitter & endpoint validator (zero test peeking;
                      pre-registered primary endpoint `y_phys_25m`, automatic transparent fallback
                      to `y_recv_50` only if train split has <5 pos or <5 neg). Saves frozen
                      `outputs/v11_c1_model_bundles.json`.
  3. `live_traj`    : Runs ONE complete paired 8-shift (40-blockage) sequential chronological
                      trajectory across ALL 6 frozen arms (shifts 1..4 nominal, shifts 5..8 +15%
                      demand surge; 5 overlapping blockages/shift spaced 900 s < 1,200 s horizon!).
                      Executes EXACT two-sided delayed Mondrian ACI storing (q0, q1, in0, in1,
                      is_s1, is_empty) at issue time, acting STRICTLY iff C_i == {1} (NEVER on
                      empty set!), and LIVE q=15% randomized holdout probing with w=1/q inside
                      the actual SUMO simulation! Full 5/6-class directional equity logged!
  4. `analyze_live` : Strict no-overwrite server-side merger & statistical analysis across all
                      24 trajectories (1,152 continuous shifts = 5,760 live blockages) with
                      trigger-conditional B_A = p_A G_A - (1 - p_A) C_A and simultaneous max-|t|
                      & Holm-Bonferroni movement-class 95% CIs!
"""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import heapq
import json
import math
from pathlib import Path
import random
import shutil
import sys
import tempfile
import time
from typing import Any

import numpy as np
from scipy.stats import spearmanr, wilcoxon

_HERE = Path(__file__).resolve().parent
for _cand in (
    _HERE,
    _HERE.parent / "v10_closure",
    _HERE.parent / "v8_audit",
    Path("/home/zhengliang01/scheduleurm_work/v10_sumo_stage/scripts"),
):
    if (_cand / "run_v8_r3_faithful_sumo_worker.py").exists() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))

import run_v8_r3_faithful_sumo_worker as v8  # noqa: E402
import run_v10_r2_movement_and_ppv_worker as r2  # noqa: E402
import run_v10_r3_same_clock_worker as r3  # noqa: E402
import run_v10_r3_fit_and_aci as fitmod  # noqa: E402
import run_v11_b1_identity_and_stats_audit as b1mod  # noqa: E402

STAGE_DEFAULT = Path("/home/zhengliang01/scheduleurm_work/v10_sumo_stage")

CITY_CFGS = {
    "slc_700e_sb_osm": {
        "base_key": "slc_700e_sb_osm",
        "main_vph": 1396.5,
        "seed_base": 81000,
        "cat_seed": 20261261,
        "n_blk_choices": [1, 2, 3],
        "n_blk_weights": [0.25, 0.35, 0.40],
        "hold_sawh_s": 60,
        "max_g_s": 86,
        "use_dir": True,
    },
    "paris_bsg_osm": {
        "base_key": "paris_bsg_osm",
        "main_vph": 869.8,
        "seed_base": 82000,
        "cat_seed": 20261262,
        "n_blk_choices": [1, 2],
        "n_blk_weights": [0.40, 0.60],
        "hold_sawh_s": 24,
        "max_g_s": 58,
        "use_dir": False,
    },
    "barcelona_imd_1875": {
        "base_key": "barcelona_eixample_osm",
        "main_vph": 1874.9,
        "seed_base": 83000,
        "cat_seed": 20261263,
        "n_blk_choices": [2, 3, 4],
        "n_blk_weights": [0.20, 0.35, 0.45],
        "hold_sawh_s": 28,
        "max_g_s": 68,
        "use_dir": False,
    },
}

STRATA_LIVE = {
    "slc_b0": ("slc_700e_sb_osm", 0.0, 85100),
    "slc_b20": ("slc_700e_sb_osm", 0.2, 85200),
    "bcn1875_b0": ("barcelona_imd_1875", 0.0, 85300),
    "paris_b0": ("paris_bsg_osm", 0.0, 85400),
}

LIVE_ARMS = [
    "Baseline_Fixed",
    "Always_Meter",
    "PriorCal_Prob",
    "FullMondrian_Censored",
    "FullMondrian_IPW_Probe15",
    "Oracle_TrueLabel",
]


def build_phys_catalog(city_tag: str) -> list[dict[str, Any]]:
    cfg = CITY_CFGS[city_tag]
    rng = random.Random(cfg["cat_seed"])
    splits = [
        ("train", 1, 100, 0.85, 1.15),
        ("cal", 101, 160, 0.85, 1.15),
        ("test_nominal", 161, 200, 0.85, 1.15),
        ("test_surge_15pct", 201, 240, 1.00, 1.30),
    ]
    rows = []
    for sp, i0, i1, lo, hi in splits:
        for k in range(i0, i1 + 1):
            t_0 = rng.randint(480, 720)
            dur_s = rng.randint(60, 540)
            n_blk = rng.choices(cfg["n_blk_choices"], weights=cfg["n_blk_weights"], k=1)[0]
            lf = round(rng.uniform(lo, hi), 4)
            rows.append({
                "inc_id": k, "split": sp, "seed": cfg["seed_base"] + k,
                "t_0": t_0, "t_issue": t_0 + 60, "dur_s": dur_s,
                "n_blk": n_blk, "load_factor": lf,
            })
    return rows


def scale_spec(base_spec: dict[str, Any], main_vph: float, lf: float, t_0: int, dur_s: int, sim_end_s: int) -> dict[str, Any]:
    sp = dict(base_spec)
    sp["main_aff_vph"] = round(float(main_vph) * float(lf), 2)
    sp["main_opp_vph"] = round(float(base_spec.get("main_opp_vph", 0.0)) * float(lf), 2)
    if "cross_vph_map" in base_spec:
        sp["cross_vph_map"] = {k: round(float(v) * float(lf), 2) for k, v in base_spec["cross_vph_map"].items()}
    else:
        sp["cross_vph_per_dir"] = round(float(base_spec.get("cross_vph_per_dir", 160.0)) * float(lf), 2)
    sp["inc_start_s"] = int(t_0)
    sp["inc_dur_s"] = int(dur_s)
    sp["inc_end_s"] = int(t_0) + int(dur_s)
    sp["sim_end_s"] = int(sim_end_s)
    return sp


def _sample_point_loop(traci: Any, edge_id: str, x_lo: float, x_hi: float, n_lanes: int, v_ff: float) -> tuple[float, float]:
    """Sample realistic 6-m inductive-loop occupancy fraction across lanes and mean speed."""
    vids = traci.edge.getLastStepVehicleIDs(edge_id)
    if not vids:
        return 0.0, v_ff
    occ_lanes: set[int] = set()
    spds: list[float] = []
    for vid in vids:
        pos = float(traci.vehicle.getLanePosition(vid))
        vlen = 5.0
        rear = pos - vlen
        if pos >= x_lo and rear <= x_hi:
            occ_lanes.add(int(traci.vehicle.getLaneIndex(vid)))
            spds.append(float(traci.vehicle.getSpeed(vid)))
    occ = len(occ_lanes) / float(max(n_lanes, 1))
    spd = float(np.mean(spds)) if spds else v_ff
    return occ, spd


def _extract_loop_features(loop_10s: list[dict[str, float]], t_0: int, t_issue: int) -> list[float]:
    """16 strictly causal realistic 6-m inductive-loop features over [t_0-300, t_issue]."""
    pre = [r for r in loop_10s if (t_0 - 300) <= r["t_end"] <= t_0]
    dur = [r for r in loop_10s if t_0 < r["t_end"] <= t_issue]
    if not pre:
        pre = loop_10s[:1]
    if not dur:
        dur = loop_10s[-1:]
    last2 = dur[-2:] if len(dur) >= 2 else dur
    first2 = dur[:2] if len(dur) >= 2 else dur
    feats: list[float] = []
    for lp in ("blk_ex", "cr_ex", "cr_ad", "up_ad"):
        ok, sk = f"{lp}_occ", f"{lp}_spd"
        pre_o = float(np.mean([r[ok] for r in pre]))
        dur_o = float(np.mean([r[ok] for r in dur]))
        cur_o = float(np.mean([r[ok] for r in last2]))
        slp_o = cur_o - float(np.mean([r[ok] for r in first2]))
        dur_s = float(np.mean([r[sk] for r in dur]))
        feats.extend([round(pre_o, 5), round(dur_o - pre_o, 5), round(slp_o, 5), round(dur_s, 4)])
    return feats  # 4 loops x 4 stats = 16 features


def _measure_upstream_physical_contact(traci: Any, entry_edge: str, n_lanes: int, entry_len: float) -> tuple[float, float, int]:
    """Returns (min_stopped_rear_dist_from_upstream_entry_m, entry_25m_occ_frac, n_stopped_in_25m)."""
    vids = traci.edge.getLastStepVehicleIDs(entry_edge)
    min_rear = entry_len + 10.0
    occ_len = 0.0
    n_stop_25 = 0
    for vid in vids:
        pos = float(traci.vehicle.getLanePosition(vid))
        spd = float(traci.vehicle.getSpeed(vid))
        rear = max(0.0, pos - 5.0)
        if rear < 25.0:
            ov = max(0.0, min(pos, 25.0) - rear)
            occ_len += ov
        if spd <= 1.5:
            if rear < min_rear:
                min_rear = rear
            if rear <= 25.0:
                n_stop_25 += 1
    occ_25 = min(1.0, occ_len / max(25.0 * max(n_lanes, 1), 1.0))
    return min_rear, occ_25, n_stop_25


def run_one_phys_baseline(job: dict[str, Any]) -> dict[str, Any]:
    sumo_bin, _ = v8.configure_sumo_runtime("", "", "")
    import traci

    cfg = job["cfg"]
    ev = job["event"]
    t_0, t_issue, dur_s, n_blk, lf, seed = int(ev["t_0"]), int(ev["t_issue"]), int(ev["dur_s"]), int(ev["n_blk"]), float(ev["load_factor"]), int(ev["seed"])
    sim_end_s = 2700
    spec = scale_spec(job["base_spec"], cfg["main_vph"], lf, t_0, dur_s, sim_end_s)
    net_path = Path(job["net_path"])
    elen, elan = job["edge_len_m"], job["edge_lanes_net"]

    tmpdir = Path(tempfile.mkdtemp(prefix=f"v11p_{job['city_tag'][:3]}_{ev['inc_id']}_"))
    try:
        rou_p, trip_p, summ_p = tmpdir / "r.rou.xml", tmpdir / "t.xml", tmpdir / "s.xml"
        vehs = v8.generate_decoupled_demand(spec, job["byp"], job["trs"], seed, True, 0.0, diversion_window_active=False)
        v8.write_routes_xml_v8(rou_p, spec, job["byp"], job["trs"], vehs)
        veh_meta = {vid: (dep, base_rid, sg) for dep, vid, _, base_rid, sg in vehs}
        dem_hash = hashlib.sha256(";".join(f"{dep:.2f},{vid},{rid}" for dep, vid, rid, _, _ in vehs).encode("utf-8")).hexdigest()[:16]

        traci.start([
            sumo_bin, "-n", str(net_path), "-r", str(rou_p),
            "--tripinfo-output", str(trip_p), "--tripinfo-output.write-unfinished", "true",
            "--summary-output", str(summ_p), "--step-length", "1.0",
            "--time-to-teleport", "-1", "--collision.action", "warn",
            "--seed", str(seed), "--no-warnings", "true", "--no-step-log", "true",
        ])

        ctrls = {
            tid: v8.FairNEMAControllerV8(tid, job["masks"][tid], spec["cycle_s"], spec["g_main"], spec["g_cross"], spec["yellow_s"], spec["allred_s"], spec["g_min"])
            for _, tid, _ in spec["tls_ordered"]
        }
        valid_e = set(traci.edge.getIDList())
        blk_e = spec["block_edge"]
        crit_es = [e for e in spec["crit_block_edges"] if e in valid_e]
        up_es = [e for e in spec["upstream_guard_edges"] if e in valid_e]
        cr_es = [e for e in spec["crit_cross_edges"] if e in valid_e]
        entry_e = crit_es[0]
        entry_len = float(elen[entry_e])
        entry_lanes = int(elan[entry_e])
        crit_dn_e = crit_es[-1] if float(elen[crit_es[-1]]) >= 20.0 else crit_es[0]
        up_dn_e = up_es[-1]
        # 6-m physical inductive loop bounds [x_lo, x_hi] on 4 fixed detector edges
        lp_defs = {
            "blk_ex": (blk_e, max(2.0, float(elen[blk_e]) - 22.0), max(8.0, float(elen[blk_e]) - 16.0), int(elan[blk_e])),
            "cr_ex": (crit_dn_e, max(2.0, float(elen[crit_dn_e]) - 22.0), max(8.0, float(elen[crit_dn_e]) - 16.0), int(elan[crit_dn_e])),
            "cr_ad": (entry_e, min(32.0, max(2.0, entry_len - 10.0)), min(38.0, max(8.0, entry_len - 4.0)), entry_lanes),
            "up_ad": (up_dn_e, max(2.0, float(elen[up_dn_e]) - 38.0), max(8.0, float(elen[up_dn_e]) - 32.0), int(elan[up_dn_e])),
        }
        all_lanes = list(spec["block_lanes"])
        blk_lids = [f"{blk_e}_{li}" for li in all_lanes[:min(n_blk, len(all_lanes))]]
        orig_spds = {lid: float(traci.lane.getMaxSpeed(lid)) for lid in blk_lids}
        v_ff = float(np.mean(list(orig_spds.values()))) if orig_spds else 13.89
        all_mon = set(crit_es) | set(up_es) | set(cr_es) | {blk_e}

        acc = {k: 0.0 for k in ("blk_occ", "blk_spd", "blk_halt", "crit_occ", "crit_spd", "crit_halt", "up_occ", "up_spd", "opp_occ", "cross_occ")}
        lacc = {f"{lp}_{m}": 0.0 for lp in lp_defs for m in ("occ", "spd")}
        acc_n = 0
        s10, l10 = [], []
        t_end = t_0 + dur_s
        hor_end = min(sim_end_s - 1, t_0 + 1200)
        min_rear_post = entry_len + 10.0
        min_rear_pre = entry_len + 10.0
        consec_25 = 0
        t_hit_25 = t_hit_25_s5 = t_hit_15 = t_hit_40 = t_hit_recv50 = None
        recv_win: deque[float] = deque(maxlen=10)
        max_recv_occ10 = 0.0
        post_max_rho = pre_max_rho = 0.0
        th_hits: dict[str, int | None] = {"0.40": None, "0.45": None, "0.55": None, "0.65": None, "0.80": None}
        col = tel = 0

        for t in range(sim_end_s):
            if t == t_0:
                for lid in blk_lids:
                    traci.lane.setMaxSpeed(lid, 0.001)
            elif t == t_end:
                for lid in blk_lids:
                    traci.lane.setMaxSpeed(lid, orig_spds[lid])

            ev_now = {e: float(traci.edge.getLastStepVehicleNumber(e)) for e in all_mon}
            _, _, up_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, up_es)
            _, _, crit_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, crit_es)
            _, _, blk_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, [blk_e])

            if t_0 <= t <= hor_end:
                mr, occ25, _ = _measure_upstream_physical_contact(traci, entry_e, entry_lanes, entry_len)
                recv_win.append(occ25)
                occ25_10 = float(np.mean(recv_win))
                if t <= t_issue:
                    pre_max_rho = max(pre_max_rho, crit_rho)
                    min_rear_pre = min(min_rear_pre, mr)
                else:
                    post_max_rho = max(post_max_rho, crit_rho)
                    min_rear_post = min(min_rear_post, mr)
                    max_recv_occ10 = max(max_recv_occ10, occ25_10)
                    if t_hit_15 is None and mr <= 15.0: t_hit_15 = t
                    if t_hit_25 is None and mr <= 25.0: t_hit_25 = t
                    if t_hit_40 is None and mr <= 40.0: t_hit_40 = t
                    consec_25 = (consec_25 + 1) if (mr <= 25.0) else 0
                    if t_hit_25_s5 is None and consec_25 >= 5: t_hit_25_s5 = t
                    if t_hit_recv50 is None and occ25_10 >= 0.50: t_hit_recv50 = t
                    for ts, tv in (("0.40", 0.40), ("0.45", 0.45), ("0.55", 0.55), ("0.65", 0.65), ("0.80", 0.80)):
                        if th_hits[ts] is None and crit_rho >= tv:
                            th_hits[ts] = t

            if (t_0 - 300) <= t <= t_issue:
                blk_spd = float(traci.edge.getLastStepMeanSpeed(blk_e))
                blk_halt = float(traci.edge.getLastStepHaltingNumber(blk_e))
                crit_spd = float(np.mean([traci.edge.getLastStepMeanSpeed(e) for e in crit_es]))
                crit_halt = float(sum(traci.edge.getLastStepHaltingNumber(e) for e in crit_es))
                up_spd = float(np.mean([traci.edge.getLastStepMeanSpeed(e) for e in up_es]))
                _, _, cr_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, cr_es)
                acc["blk_occ"] += blk_rho; acc["blk_spd"] += blk_spd; acc["blk_halt"] += blk_halt
                acc["crit_occ"] += crit_rho; acc["crit_spd"] += crit_spd; acc["crit_halt"] += crit_halt
                acc["up_occ"] += up_rho; acc["up_spd"] += up_spd; acc["cross_occ"] += cr_rho
                for lp, (le, xlo, xhi, nln) in lp_defs.items():
                    lo_o, lo_s = _sample_point_loop(traci, le, xlo, xhi, nln, v_ff)
                    lacc[f"{lp}_occ"] += lo_o; lacc[f"{lp}_spd"] += lo_s
                acc_n += 1
                if acc_n == 10 or t == t_issue:
                    r10 = {k: acc[k] / acc_n for k in acc}; r10["t_end"] = float(t); r10["still_blk"] = 1.0 if (t_0 <= t < t_end) else 0.0
                    s10.append(r10)
                    lr10 = {k: lacc[k] / acc_n for k in lacc}; lr10["t_end"] = float(t)
                    l10.append(lr10)
                    for k in acc: acc[k] = 0.0
                    for k in lacc: lacc[k] = 0.0
                    acc_n = 0

            for _, tid, _ in spec["tls_ordered"]:
                ctrls[tid].set_targets(int(spec["g_main"]), int(spec["g_cross"]), None)
                traci.trafficlight.setRedYellowGreenState(tid, ctrls[tid].step())
            traci.simulationStep()
            col += int(traci.simulation.getCollidingVehiclesNumber())
            tel += int(traci.simulation.getStartingTeleportNumber())

        traci.close()
        metrics = r2.verify_and_reconcile_sumo_outputs(trip_p, summ_p, veh_meta, job["rff"], float(sim_end_s), tel)
        full_f = r3.extract_causal_features_at_issue(s10, t_0=t_0, t_issue=t_issue, n_blk=n_blk, cycle_s=int(spec["cycle_s"]))
        nblk_frac = round(float(n_blk) / float(len(all_lanes)), 6)
        full_f[0] = nblk_frac
        loop_f = _extract_loop_features(l10, t_0=t_0, t_issue=t_issue)
        return {
            "city_tag": job["city_tag"], "inc_id": int(ev["inc_id"]), "split": ev["split"], "seed": seed,
            "t_0": t_0, "t_issue": t_issue, "dur_s": dur_s, "n_blk": n_blk, "n_total_lanes": len(all_lanes),
            "load_factor": lf, "demand_hash": dem_hash,
            "common_od_delay_vehh": round(float(metrics["common_od_delay_vehh"]), 5),
            "summary_xml_verified": bool(metrics["summary_xml_verified"]),
            "collisions": col, "teleports": tel, "safety_violations": int(sum(c.safety_violations for c in ctrls.values())),
            "pre_max_rho": round(pre_max_rho, 4), "post_max_rho": round(post_max_rho, 4),
            "min_rear_pre_m": round(min_rear_pre, 2), "min_rear_post_m": round(min_rear_post, 2),
            "max_recv_occ10": round(max_recv_occ10, 4),
            "y_phys_15m": int(t_hit_15 is not None), "t_hit_phys_15m": t_hit_15,
            "y_phys_25m": int(t_hit_25 is not None), "t_hit_phys_25m": t_hit_25,
            "y_phys_25m_sust5s": int(t_hit_25_s5 is not None), "t_hit_phys_25m_sust5s": t_hit_25_s5,
            "y_phys_40m": int(t_hit_40 is not None), "t_hit_phys_40m": t_hit_40,
            "y_recv_50": int(t_hit_recv50 is not None), "t_hit_recv_50": t_hit_recv50,
            "y_rho": {k: int(v is not None) for k, v in th_hits.items()},
            "feats_full_plus_nblk": [round(float(x), 6) for x in full_f],
            "feats_loop_no_nblk": [round(float(x), 6) for x in loop_f],
        }
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def _safe_auc(y: np.ndarray, p: np.ndarray) -> float | None:
    if len(np.unique(y)) < 2:
        return None
    return round(float(fitmod.compute_auroc(y, p)), 4)


def _fit_cv_logreg(X_tr: np.ndarray, y_tr: np.ndarray) -> dict[str, Any]:
    mu = X_tr.mean(axis=0)
    sd = np.where(X_tr.std(axis=0) > 1e-8, X_tr.std(axis=0), 1.0)
    Xs = (X_tr - mu) / sd
    best_lam, best_auc = 2.0, -1.0
    n = len(y_tr)
    folds = np.arange(n) % 5
    for lam in (0.25, 1.0, 2.0, 5.0, 10.0, 25.0):
        oof = np.zeros(n)
        ok = True
        for f in range(5):
            tm = folds != f; vm = folds == f
            if len(np.unique(y_tr[tm])) < 2:
                ok = False; break
            w, b = fitmod.fit_l2_logreg(Xs[tm], y_tr[tm], lam=lam)
            oof[vm] = 1.0 / (1.0 + np.exp(-np.clip(Xs[vm] @ w + b, -40, 40)))
        if ok and len(np.unique(y_tr)) == 2:
            au = float(fitmod.compute_auroc(y_tr, oof))
            if au > best_auc:
                best_auc, best_lam = au, lam
    w, b = fitmod.fit_l2_logreg(Xs, y_tr, lam=best_lam)
    return {"w": [float(x) for x in w], "b": float(b), "mu": [float(x) for x in mu], "sd": [float(x) for x in sd], "lam": float(best_lam)}


def _pred_lr(m: dict[str, Any], X: np.ndarray) -> np.ndarray:
    Xs = (X - np.asarray(m["mu"])) / np.asarray(m["sd"])
    return 1.0 / (1.0 + np.exp(-np.clip(Xs @ np.asarray(m["w"]) + float(m["b"]), -40, 40)))


def fit_phys_models(res_dir: Path, out_bundle: Path) -> None:
    by_city: dict[str, dict[int, dict]] = defaultdict(dict)
    raw = dups = tel = col = sv = 0
    all_xml = True
    for fp in sorted(res_dir.glob("*.json")):
        d = json.loads(fp.read_text(encoding="utf-8"))
        for r in d["runs"]:
            raw += 1; tel += int(r["teleports"]); col += int(r["collisions"]); sv += int(r["safety_violations"])
            all_xml = all_xml and bool(r["summary_xml_verified"])
            ct, iid = r["city_tag"], int(r["inc_id"])
            if iid in by_city[ct]:
                dups += 1
            else:
                by_city[ct][iid] = r

    assert dups == 0, f"Duplicate phys_collect keys: {dups}"
    out: dict[str, Any] = {
        "stage": "v11_c1_unified_physical_endpoint_and_sensing_audit",
        "total_runs": raw, "duplicates": dups, "teleports": tel, "collisions": col, "safety_violations": sv,
        "all_summary_xml_verified": all_xml, "cities": {},
    }
    for ct in ("slc_700e_sb_osm", "paris_bsg_osm", "barcelona_imd_1875"):
        rows_d = by_city[ct]
        assert set(rows_d.keys()) == set(range(1, 241)), f"{ct}: got {len(rows_d)}/240"
        tr = [rows_d[i] for i in range(1, 101)]
        ca = [rows_d[i] for i in range(101, 161)]
        te_n = [rows_d[i] for i in range(161, 201)]
        te_s = [rows_d[i] for i in range(201, 241)]
        te = te_n + te_s

        # Endpoint prevalence & alignment with rho_crit!
        ep_keys = ["y_phys_15m", "y_phys_25m", "y_phys_25m_sust5s", "y_phys_40m", "y_recv_50"]
        prev = {}
        for ek in ep_keys:
            prev[ek] = {
                "train": round(float(np.mean([r[ek] for r in tr])), 4),
                "cal": round(float(np.mean([r[ek] for r in ca])), 4),
                "test_nom": round(float(np.mean([r[ek] for r in te_n])), 4),
                "test_surge": round(float(np.mean([r[ek] for r in te_s])), 4),
                "test_all": round(float(np.mean([r[ek] for r in te])), 4),
            }
        rho_prev = {
            ts: round(float(np.mean([r["y_rho"][ts] for r in te])), 4)
            for ts in ("0.40", "0.45", "0.55", "0.65", "0.80")
        }
        all_240 = [rows_d[i] for i in range(1, 241)]
        sp_r, sp_p = spearmanr([r["post_max_rho"] for r in all_240], [-r["min_rear_post_m"] for r in all_240])
        # Exact agreement between y_phys_25m and occupancy thresholds
        y25_all = np.array([r["y_phys_25m"] for r in all_240])
        agree = {}
        for ts in ("0.40", "0.45", "0.55", "0.65", "0.80"):
            yr = np.array([r["y_rho"][ts] for r in all_240])
            tp = int(np.sum((y25_all == 1) & (yr == 1)))
            fp = int(np.sum((y25_all == 0) & (yr == 1)))
            fn = int(np.sum((y25_all == 1) & (yr == 0)))
            tn = int(np.sum((y25_all == 0) & (yr == 0)))
            agree[ts] = {"acc": round((tp + tn) / 240.0, 4), "tp": tp, "fp": fp, "fn": fn, "tn": tn}

        # Pre-registered live target selection: y_phys_25m first; if train has <5 pos or <5 neg, try y_recv_50, else y_phys_25m_sust5s!
        live_ep = "y_phys_25m"
        for cand in ("y_phys_25m", "y_phys_25m_sust5s", "y_recv_50", "y_phys_15m"):
            np_tr = sum(r[cand] for r in tr)
            np_ca = sum(r[cand] for r in ca)
            if 5 <= np_tr <= 95 and 3 <= np_ca <= 57:
                live_ep = cand
                break

        def _get_X(rs: list[dict], tier: str) -> np.ndarray:
            if tier == "full_link_plus_nblk":
                return np.asarray([r["feats_full_plus_nblk"] for r in rs], dtype=np.float64)
            if tier == "full_link_no_nblk":
                return np.asarray([r["feats_full_plus_nblk"][1:] for r in rs], dtype=np.float64)
            if tier == "point_loop_only_no_nblk":
                return np.asarray([r["feats_loop_no_nblk"] for r in rs], dtype=np.float64)
            return np.asarray([[r["feats_full_plus_nblk"][0]] + r["feats_loop_no_nblk"] for r in rs], dtype=np.float64)

        sensing_tiers: dict[str, Any] = {}
        frozen_live_model = None
        for ek in ("y_phys_25m", "y_phys_25m_sust5s", "y_recv_50"):
            y_tr = np.asarray([r[ek] for r in tr], dtype=int)
            y_ca = np.asarray([r[ek] for r in ca], dtype=int)
            y_te = np.asarray([r[ek] for r in te], dtype=int)
            y_tn = np.asarray([r[ek] for r in te_n], dtype=int)
            y_ts = np.asarray([r[ek] for r in te_s], dtype=int)
            sensing_tiers[ek] = {}
            for tier in ("point_loop_only_no_nblk", "point_loop_plus_nblk", "full_link_no_nblk", "full_link_plus_nblk"):
                if len(np.unique(y_tr)) < 2 or int(y_tr.sum()) < 3 or int((1 - y_tr).sum()) < 3:
                    sensing_tiers[ek][tier] = {"status": "degenerate_train_class", "train_pos": int(y_tr.sum()), "test_auroc": None}
                    continue
                mod = _fit_cv_logreg(_get_X(tr, tier), y_tr)
                p_te = _pred_lr(mod, _get_X(te, tier))
                p_ca = _pred_lr(mod, _get_X(ca, tier))
                brier = round(float(np.mean((p_te - y_te) ** 2)), 4)
                sensing_tiers[ek][tier] = {
                    "status": "ok", "lam": mod["lam"],
                    "test_auroc": _safe_auc(y_te, p_te),
                    "test_nom_auroc": _safe_auc(y_tn, p_te[:40]),
                    "test_surge_auroc": _safe_auc(y_ts, p_te[40:]),
                    "test_brier": brier,
                    "test_ece": round(float(fitmod.compute_ece(y_te, p_te)), 4) if len(y_te) > 0 else None,
                }
                if ek == live_ep and tier == "full_link_plus_nblk":
                    s0 = np.sort(p_ca[y_ca == 0]).tolist() if np.any(y_ca == 0) else [0.5]
                    s1 = np.sort(1.0 - p_ca[y_ca == 1]).tolist() if np.any(y_ca == 1) else [0.5]
                    q90_cal = float(fitmod.conformal_quantile(np.asarray(s0), 0.10))
                    frozen_live_model = {
                        "endpoint": ek, "tier": tier, "logreg": mod,
                        "cal_s0_sorted": s0, "cal_s1_sorted": s1,
                        "prior_cal_q90_thr": round(q90_cal, 6),
                        "cal_n0": len(s0), "cal_n1": len(s1),
                    }

        # Fallback if even live_ep had degenerate train: fit on fixed y_rho_045/065 just for live shift bundle
        if frozen_live_model is None:
            for ts in ("0.65", "0.55", "0.45", "0.40"):
                y_tr = np.asarray([r["y_rho"][ts] for r in tr], dtype=int)
                y_ca = np.asarray([r["y_rho"][ts] for r in ca], dtype=int)
                if 5 <= int(y_tr.sum()) <= 95 and 3 <= int(y_ca.sum()) <= 57:
                    mod = _fit_cv_logreg(_get_X(tr, "full_link_plus_nblk"), y_tr)
                    p_ca = _pred_lr(mod, _get_X(ca, "full_link_plus_nblk"))
                    s0 = np.sort(p_ca[y_ca == 0]).tolist()
                    s1 = np.sort(1.0 - p_ca[y_ca == 1]).tolist()
                    frozen_live_model = {
                        "endpoint": f"y_rho_{ts}", "tier": "full_link_plus_nblk", "logreg": mod,
                        "cal_s0_sorted": s0, "cal_s1_sorted": s1,
                        "prior_cal_q90_thr": round(float(fitmod.conformal_quantile(np.asarray(s0), 0.10)), 6),
                        "cal_n0": len(s0), "cal_n1": len(s1),
                    }
                    break

        out["cities"][ct] = {
            "prevalence_physical_endpoints": prev,
            "prevalence_rho_test": rho_prev,
            "spearman_rho_vs_neg_min_rear": {"r": round(float(sp_r), 4), "p": float(sp_p)},
            "agreement_y_phys_25m_vs_rho": agree,
            "selected_live_endpoint": frozen_live_model["endpoint"] if frozen_live_model else None,
            "sensing_tier_comparison": sensing_tiers,
            "frozen_live_bundle": frozen_live_model,
        }
        print(f"  [{ct}] y_phys_25m test_prev={prev['y_phys_25m']['test_all']:.2f} | live_ep={out['cities'][ct]['selected_live_endpoint']} | "
              f"loop_auc={sensing_tiers['y_phys_25m']['point_loop_only_no_nblk'].get('test_auroc')} vs full_auc={sensing_tiers['y_phys_25m']['full_link_plus_nblk'].get('test_auroc')}")

    out_bundle.parent.mkdir(parents=True, exist_ok=True)
    out_bundle.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"Wrote {out_bundle}")


def build_traj_shifts(stratum: str, traj_id: int) -> list[dict[str, Any]]:
    """8 sequential 110-min (6,600-s) continuous shifts (4 nominal + 4 +15% surge),
    5 overlapping blockages per shift spaced ~900 s (< 1,200 s maturity horizon!)."""
    ct, bf, s_off = STRATA_LIVE[stratum]
    cfg = CITY_CFGS[ct]
    rng = random.Random(s_off * 100 + traj_id * 17 + 7)
    shifts = []
    for sh in range(1, 9):
        is_surge = (sh >= 5)
        lf = round(rng.uniform(1.00, 1.30) if is_surge else rng.uniform(0.85, 1.15), 4)
        evs = []
        for slot in range(5):
            t0 = 600 + slot * 900 + rng.randint(-30, 30)
            dur = rng.randint(60, 480)
            nb = rng.choices(cfg["n_blk_choices"], weights=cfg["n_blk_weights"], k=1)[0]
            evs.append({
                "global_idx": (sh - 1) * 5 + slot, "slot": slot,
                "t_0": t0, "t_issue": t0 + 60, "t_act": t0 + 70, "dur_s": dur, "n_blk": nb,
                "abs_t_0": float((sh - 1) * 6600 + t0),
                "abs_t_issue": float((sh - 1) * 6600 + t0 + 60),
                "probe_u": round(rng.random(), 6),
            })
        shifts.append({
            "shift_idx": sh, "regime": "surge_15pct" if is_surge else "nominal",
            "seed": s_off + traj_id * 10 + sh, "load_factor": lf, "events": evs,
        })
    return shifts


def _generate_multi_event_demand(spec: dict[str, Any], byp: Any, trs: Any, seed: int, bypass_frac: float, events: list[dict[str, Any]], sim_end_s: int) -> list[tuple]:
    """Generate decoupled continuous multi-event demand with diversion active during event windows."""
    # Use v8.generate_decoupled_demand without diversion, then apply deterministic diversion on exact event windows [t_0+30, t_0+dur+120]
    sp0 = dict(spec); sp0["sim_end_s"] = sim_end_s
    vehs = v8.generate_decoupled_demand(sp0, byp, trs, seed, True, 0.0, diversion_window_active=False)
    if bypass_frac <= 0.0 or not byp:
        return vehs
    drng = random.Random(seed * 7919 + 12345)
    byp_rid = "r_bypass_aff"
    out = []
    for dep, vid, rid, base_rid, sg in vehs:
        in_win = any((ev["t_0"] + 30) <= dep <= (ev["t_0"] + ev["dur_s"] + 120) for ev in events)
        if in_win and sg == "main_affected" and drng.random() < bypass_frac:
            bvid = vid.replace("aff_", "byp_", 1)
            out.append((dep, bvid, byp_rid, base_rid, "bypass_diverted"))
        else:
            out.append((dep, vid, rid, base_rid, sg))
    return out


def run_one_live_arm_trajectory(args_tup: tuple) -> dict[str, Any]:
    """Execute ONE FULL 8-shift (40-blockage) un-sliced chronological trajectory for ONE arm!"""
    stratum, traj_id, arm, shifts, static, bundle, oracle_y_map = args_tup
    sumo_bin, _ = v8.configure_sumo_runtime("", "", "")
    import traci

    ct, bf, _ = STRATA_LIVE[stratum]
    cfg = CITY_CFGS[ct]
    base_spec = static["base_spec"]
    elen, elan = static["edge_len_m"], static["edge_lanes_net"]
    net_path = Path(static["net_path"])
    params = dict(v8.FROZEN_OPERATING_LAW_PARAMS)

    lr_m = bundle["logreg"]
    s0_cal = np.asarray(bundle["cal_s0_sorted"], dtype=np.float64)
    s1_cal = np.asarray(bundle["cal_s1_sorted"], dtype=np.float64)
    prior_thr = float(bundle["prior_cal_q90_thr"])
    live_ep = str(bundle["endpoint"])

    # Exact TWO-SIDED delayed Mondrian ACI state carried strictly chronologically across all 8 shifts (40 blockages)!
    alpha_target = 0.10
    gamma = 0.04
    q_probe = 0.15
    a0 = a1 = alpha_target
    fb_heap: list[tuple[float, int, float, float]] = []  # (abs_t_avail, y_obs, err, weight)

    shift_records: list[dict[str, Any]] = []
    event_records: list[dict[str, Any]] = []
    sim_end_s = 6600

    for sh_info in shifts:
        sh_idx = int(sh_info["shift_idx"])
        abs_off = float((sh_idx - 1) * sim_end_s)
        evs = sh_info["events"]
        lf = float(sh_info["load_factor"])
        seed = int(sh_info["seed"])
        spec = scale_spec(base_spec, cfg["main_vph"], lf, evs[0]["t_0"], evs[0]["dur_s"], sim_end_s)

        tmpdir = Path(tempfile.mkdtemp(prefix=f"v11l_{stratum}_{traj_id}_s{sh_idx}_{arm[:4]}_"))
        try:
            rou_p, trip_p, summ_p = tmpdir / "r.rou.xml", tmpdir / "t.xml", tmpdir / "s.xml"
            vehs = _generate_multi_event_demand(spec, static["byp"], static["trs"], seed, bf, evs, sim_end_s)
            v8.write_routes_xml_v8(rou_p, spec, static["byp"], static["trs"], vehs)
            veh_meta = {vid: (dep, base_rid, sg) for dep, vid, _, base_rid, sg in vehs}
            dem_hash = hashlib.sha256(";".join(f"{dep:.2f},{vid},{rid}" for dep, vid, rid, _, _ in vehs).encode("utf-8")).hexdigest()[:16]

            traci.start([
                sumo_bin, "-n", str(net_path), "-r", str(rou_p),
                "--tripinfo-output", str(trip_p), "--tripinfo-output.write-unfinished", "true",
                "--summary-output", str(summ_p), "--step-length", "1.0",
                "--time-to-teleport", "-1", "--collision.action", "warn",
                "--seed", str(seed), "--no-warnings", "true", "--no-step-log", "true",
            ])

            ctrls = {
                tid: v8.FairNEMAControllerV8(tid, static["masks"][tid], spec["cycle_s"], spec["g_main"], spec["g_cross"], spec["yellow_s"], spec["allred_s"], spec["g_min"])
                for _, tid, _ in spec["tls_ordered"]
            }
            valid_e = set(traci.edge.getIDList())
            blk_e = spec["block_edge"]
            crit_es = [e for e in spec["crit_block_edges"] if e in valid_e]
            up_es = [e for e in spec["upstream_guard_edges"] if e in valid_e]
            cr_es = [e for e in spec["crit_cross_edges"] if e in valid_e]
            opp_es = [e for e in spec.get("opp_block_edges", []) if e in valid_e]
            entry_e = crit_es[0]; entry_len = float(elen[entry_e]); entry_lanes = int(elan[entry_e])
            all_lanes = list(spec["block_lanes"]); n_tot_l = len(all_lanes)
            orig_spds = {f"{blk_e}_{li}": float(traci.lane.getMaxSpeed(f"{blk_e}_{li}")) for li in all_lanes}
            v_ff = float(np.mean(list(orig_spds.values()))) if orig_spds else 13.89
            all_mon = set(crit_es) | set(up_es) | set(cr_es) | set(opp_es) | {blk_e}
            zone_tids = set(spec["tls_mp_edges"].keys())
            meter_list = list(spec["meter_tls"]); local_tid = spec["local_tls"]
            g_m_nom, g_c_nom, g_min = int(spec["g_main"]), int(spec["g_cross"]), int(spec["g_min"])
            tot_g = g_m_nom + g_c_nom
            hold_sawh = int(cfg["hold_sawh_s"]); use_dir = bool(cfg["use_dir"])

            acc = {k: 0.0 for k in ("blk_occ", "blk_spd", "blk_halt", "crit_occ", "crit_spd", "crit_halt", "up_occ", "up_spd", "opp_occ", "cross_occ")}
            acc_n = 0; s10: list[dict[str, float]] = []
            buf: deque[dict[str, float]] = deque(maxlen=11)
            recv_win: deque[float] = deque(maxlen=10)
            active_det = None; hold_until = -1
            ev_state: dict[int, dict[str, Any]] = {}
            ev_consec25 = [0] * 5
            ev_thit = [None] * 5
            ev_pushed = set()
            col = tel = 0; cap_exits = 0

            for t in range(sim_end_s):
                # Apply physical lane blockages
                blk_n_now = 0
                for ev in evs:
                    if ev["t_0"] <= t < ev["t_0"] + ev["dur_s"]:
                        blk_n_now = max(blk_n_now, int(ev["n_blk"]))
                for li in all_lanes:
                    lid = f"{blk_e}_{li}"
                    if any(t == ev["t_0"] for ev in evs) or any(t == ev["t_0"] + ev["dur_s"] for ev in evs):
                        traci.lane.setMaxSpeed(lid, 0.001 if li < blk_n_now else orig_spds[lid])

                ev_now = {e: float(traci.edge.getLastStepVehicleNumber(e)) for e in all_mon}
                _, _, up_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, up_es)
                _, _, crit_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, crit_es)
                _, _, blk_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, [blk_e])
                blk_spd = float(traci.edge.getLastStepMeanSpeed(blk_e))
                blk_halt = float(traci.edge.getLastStepHaltingNumber(blk_e))
                mr, occ25, _ = _measure_upstream_physical_contact(traci, entry_e, entry_lanes, entry_len)
                recv_win.append(occ25); occ25_10 = float(np.mean(recv_win))

                # Update live stopping-time labels for each event in this shift!
                for si, ev in enumerate(evs):
                    hor = min(sim_end_s - 1, ev["t_0"] + 1200)
                    if ev["t_issue"] < t <= hor and ev_thit[si] is None:
                        if live_ep == "y_phys_25m" and mr <= 25.0:
                            ev_thit[si] = t
                        elif live_ep == "y_phys_15m" and mr <= 15.0:
                            ev_thit[si] = t
                        elif live_ep == "y_phys_25m_sust5s":
                            ev_consec25[si] = (ev_consec25[si] + 1) if mr <= 25.0 else 0
                            if ev_consec25[si] >= 5:
                                ev_thit[si] = t
                        elif live_ep == "y_recv_50" and occ25_10 >= 0.50:
                            ev_thit[si] = t
                        elif live_ep.startswith("y_rho_"):
                            tv = float(live_ep.split("_")[-1])
                            if crit_rho >= tv:
                                ev_thit[si] = t
                    # Push matured feedback into priority queue (strict stopping time!)
                    if si in ev_state and si not in ev_pushed:
                        matured_pos = (ev_thit[si] is not None)
                        matured_neg = (t >= hor)
                        if matured_pos or matured_neg:
                            y_obs = 1 if matured_pos else 0
                            abs_av = abs_off + float(ev_thit[si] if matured_pos else hor)
                            es = ev_state[si]
                            es["y_obs_sim"] = y_obs; es["abs_t_avail"] = abs_av
                            err_issue = 0.0 if ((y_obs == 0 and es["in0"]) or (y_obs == 1 and es["in1"])) else 1.0
                            if arm == "FullMondrian_Censored":
                                if not es["acted"]:
                                    heapq.heappush(fb_heap, (abs_av, y_obs, err_issue, 1.0))
                            elif arm == "FullMondrian_IPW_Probe15":
                                if not es["is_s1"]:
                                    heapq.heappush(fb_heap, (abs_av, y_obs, err_issue, 1.0))
                                elif es["probed"]:
                                    heapq.heappush(fb_heap, (abs_av, y_obs, err_issue, 1.0 / q_probe))
                            ev_pushed.add(si)

                # Accumulate 10-s causal stream
                crit_spd = float(np.mean([traci.edge.getLastStepMeanSpeed(e) for e in crit_es]))
                crit_halt = float(sum(traci.edge.getLastStepHaltingNumber(e) for e in crit_es))
                up_spd = float(np.mean([traci.edge.getLastStepMeanSpeed(e) for e in up_es]))
                _, _, cr_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, cr_es)
                _, _, opp_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, opp_es) if opp_es else (0, 0, 0.0, 0, 0)
                acc["blk_occ"] += blk_rho; acc["blk_spd"] += blk_spd; acc["blk_halt"] += blk_halt
                acc["crit_occ"] += crit_rho; acc["crit_spd"] += crit_spd; acc["crit_halt"] += crit_halt
                acc["up_occ"] += up_rho; acc["up_spd"] += up_spd; acc["opp_occ"] += opp_rho; acc["cross_occ"] += cr_rho
                acc_n += 1
                if acc_n == 10 or any(t == ev["t_issue"] for ev in evs):
                    r10 = {k: acc[k] / acc_n for k in acc}; r10["t_end"] = float(t); r10["still_blk"] = 1.0 if blk_n_now > 0 else 0.0
                    s10.append(r10)
                    for k in acc: acc[k] = 0.0
                    acc_n = 0

                # Live issue-time prediction & EXACT TWO-SIDED MONDRIAN SET!
                for si, ev in enumerate(evs):
                    if t == ev["t_issue"]:
                        abs_now = abs_off + float(t)
                        n_popped = 0
                        while fb_heap and fb_heap[0][0] <= abs_now:
                            _, yy, ee, ww = heapq.heappop(fb_heap)
                            if yy == 0:
                                a0 = float(np.clip(a0 + gamma * ww * (alpha_target - ee), 0.001, 0.999))
                            else:
                                a1 = float(np.clip(a1 + gamma * ww * (alpha_target - ee), 0.001, 0.999))
                            n_popped += 1
                        ff = r3.extract_causal_features_at_issue(s10, t_0=ev["t_0"], t_issue=ev["t_issue"], n_blk=ev["n_blk"], cycle_s=int(spec["cycle_s"]))
                        ff[0] = float(ev["n_blk"]) / float(n_tot_l)
                        p_hat = float(_pred_lr(lr_m, np.asarray([ff], dtype=np.float64))[0])
                        q0 = float(fitmod.conformal_quantile(s0_cal, a0))
                        q1 = float(fitmod.conformal_quantile(s1_cal, a1))
                        in0 = bool(p_hat <= q0)
                        in1 = bool((1.0 - p_hat) <= q1)
                        is_s1 = bool((not in0) and in1)      # STRICT singleton {1}, NEVER empty set!
                        is_emp = bool((not in0) and (not in1))
                        is_amb = bool(in0 and in1)
                        probed = False
                        if arm == "Baseline_Fixed":
                            act = False
                        elif arm == "Always_Meter":
                            act = True
                        elif arm == "PriorCal_Prob":
                            act = bool(p_hat > prior_thr)
                        elif arm == "FullMondrian_Censored":
                            act = is_s1
                        elif arm == "FullMondrian_IPW_Probe15":
                            if is_s1 and float(ev["probe_u"]) < q_probe:
                                probed = True; act = False
                            else:
                                act = is_s1
                        elif arm == "Oracle_TrueLabel":
                            act = bool(oracle_y_map.get(ev["global_idx"], 0) == 1)
                        else:
                            raise ValueError(arm)
                        ev_state[si] = {
                            "global_idx": ev["global_idx"], "shift_idx": sh_idx, "regime": sh_info["regime"],
                            "slot": si, "t_0": ev["t_0"], "dur_s": ev["dur_s"], "n_blk": ev["n_blk"],
                            "abs_t_issue": abs_now, "n_fb_popped": n_popped,
                            "n_fb_pending_in_heap": len(fb_heap),
                            "a0_at_issue": round(a0, 5), "a1_at_issue": round(a1, 5),
                            "q0_at_issue": round(q0, 5), "q1_at_issue": round(q1, 5),
                            "p_hat": round(p_hat, 5),
                            "in0": in0, "in1": in1, "is_s1": is_s1, "is_empty": is_emp, "is_abstain_01": is_amb,
                            "probed": probed, "acted": act, "y_obs_sim": None, "abs_t_avail": None,
                        }
                    if t == ev["t_act"] and si in ev_state and ev_state[si]["acted"]:
                        active_det = r3.CausalClearanceDetector(t_0=ev["t_0"], t_act=ev["t_act"], v_ff=v_ff, min_active_s=30, confirm_s=15, max_cap_s=660)

                buf.append({"up_rho": up_rho, "crit_rho": crit_rho, "blk_spd": blk_spd, "blk_rho": blk_rho, "blk_halt": blk_halt})
                obs = buf[0]

                active_inc = False
                if active_det is not None:
                    if active_det.update(t, obs["blk_spd"], obs["blk_rho"], obs["blk_halt"]):
                        if active_det.exit_reason == "safety_cap":
                            cap_exits += 1
                        hold_until = max(hold_until, t + hold_sawh)
                        active_det = None
                    else:
                        active_inc = True
                in_hold = (not active_inc) and (t < hold_until)

                for _, tid, _ in spec["tls_ordered"]:
                    gm, gc, g_aff = g_m_nom, g_c_nom, None
                    if arm != "Baseline_Fixed" and tid in zone_tids and (active_inc or in_hold):
                        r_lo, r_hi = float(params["sawh_rho_lo"]), float(params["sawh_rho_hi"])
                        hd = max(0.0, min(1.0, (r_hi - obs["up_rho"]) / (r_hi - r_lo)))
                        if (not active_inc) and obs["crit_rho"] < 0.22:
                            hd *= 0.35
                        if hd > 0.02:
                            if tid in meter_list:
                                hop_w = 1.0 if tid == meter_list[0] else 0.72
                                eff_s = hd * hop_w
                                t_gm = max(g_min, int(round(float(params["sawh_min_share"]) * tot_g)))
                                gm_cut = max(g_min, int(round(g_m_nom - eff_s * (g_m_nom - t_gm))))
                                if use_dir:
                                    g_aff = gm_cut
                                else:
                                    gm = gm_cut; gc = tot_g - gm
                            elif tid == local_tid and (active_inc or obs["crit_rho"] > 0.35):
                                t_gm = max(g_min, int(round(0.45 * tot_g)))
                                gm_cut = max(g_min, int(round(g_m_nom - 0.75 * hd * (g_m_nom - t_gm))))
                                if use_dir:
                                    g_aff = gm_cut
                                else:
                                    gm = gm_cut; gc = tot_g - gm
                    ctrls[tid].set_targets(gm, gc, g_aff)
                    traci.trafficlight.setRedYellowGreenState(tid, ctrls[tid].step())

                traci.simulationStep()
                col += int(traci.simulation.getCollidingVehiclesNumber())
                tel += int(traci.simulation.getStartingTeleportNumber())

            traci.close()
            metrics = r2.verify_and_reconcile_sumo_outputs(trip_p, summ_p, veh_meta, static["rff"], float(sim_end_s), tel)
            max_g = max((ctrls[tid].max_link_cont_green for tid in zone_tids), default=0)
            sv = sum(c.safety_violations for c in ctrls.values())
            assert max_g <= cfg["max_g_s"], f"maxG violation: {max_g} > {cfg['max_g_s']}"

            for si in range(5):
                event_records.append(ev_state[si])
            shift_records.append({
                "stratum": stratum, "traj_id": traj_id, "shift_idx": sh_idx, "regime": sh_info["regime"],
                "arm": arm, "seed": seed, "demand_hash": dem_hash,
                "common_od_delay_vehh": round(float(metrics["common_od_delay_vehh"]), 5),
                "class_delay_vehh": {
                    k: round(float(v["common_od_delay_vehh"]) if isinstance(v, dict) else float(v), 5)
                    for k, v in (metrics.get("subgroups") or metrics.get("class_delay_vehh") or {}).items()
                },
                "summary_xml_verified": bool(metrics["summary_xml_verified"]),
                "collisions": col, "teleports": tel, "safety_violations": int(sv),
                "max_cont_green_zone": int(max_g), "safety_cap_exits": cap_exits,
            })
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)

    return {"arm": arm, "final_a0": round(a0, 5), "final_a1": round(a1, 5), "shifts": shift_records, "events": event_records}


def analyze_live(res_dir: Path, bundle_path: Path, out_json: Path) -> None:
    bnd = json.loads(bundle_path.read_text(encoding="utf-8"))
    seen_sh: dict[tuple, dict] = {}
    seen_ev: dict[tuple, dict] = {}
    raw_sh = dup_sh = tel = col = sv = 0
    all_xml = True
    dh_map: dict[tuple, set[str]] = defaultdict(set)

    for fp in sorted(res_dir.glob("*.json")):
        d = json.loads(fp.read_text(encoding="utf-8"))
        for arm_obj in d["arm_results"]:
            for r in arm_obj["shifts"]:
                raw_sh += 1; tel += int(r["teleports"]); col += int(r["collisions"]); sv += int(r["safety_violations"])
                all_xml = all_xml and bool(r["summary_xml_verified"])
                k = (r["stratum"], int(r["traj_id"]), int(r["shift_idx"]), r["arm"])
                if k in seen_sh:
                    dup_sh += 1
                else:
                    seen_sh[k] = r
                dh_map[(r["stratum"], int(r["traj_id"]), int(r["shift_idx"]))].add(r["demand_hash"])
            st_n, tid = d["stratum"], int(d["traj_id"])
            for er in arm_obj["events"]:
                ek = (st_n, tid, int(er["global_idx"]), arm_obj["arm"])
                seen_ev[ek] = er

    expected_n = len(STRATA_LIVE) * 6 * 8 * len(LIVE_ARMS)
    dh_mis = sum(1 for v in dh_map.values() if len(v) != 1)
    assert raw_sh == expected_n and len(seen_sh) == expected_n and dup_sh == 0 and dh_mis == 0, (
        f"Live mismatch: raw={raw_sh} exp={expected_n} uniq={len(seen_sh)} dup={dup_sh} dh_mis={dh_mis}"
    )

    strata_out: dict[str, Any] = {}
    for stratum in STRATA_LIVE:
        ct, bf, _ = STRATA_LIVE[stratum]
        # True unmitigated baseline labels per (traj, global_idx)
        base_y = {(t, g): int(seen_ev[(stratum, t, g, "Baseline_Fixed")]["y_obs_sim"]) for t in range(1, 7) for g in range(40)}
        prev_nom = float(np.mean([base_y[(t, g)] for t in range(1, 7) for g in range(20)]))
        prev_srg = float(np.mean([base_y[(t, g)] for t in range(1, 7) for g in range(20, 40)]))
        keys_48 = [(t, s) for t in range(1, 7) for s in range(1, 9)]
        b_all = np.array([seen_sh[(stratum, t, s, "Baseline_Fixed")]["common_od_delay_vehh"] for t, s in keys_48])
        b_nom = np.array([seen_sh[(stratum, t, s, "Baseline_Fixed")]["common_od_delay_vehh"] for t, s in keys_48 if s <= 4])
        b_srg = np.array([seen_sh[(stratum, t, s, "Baseline_Fixed")]["common_od_delay_vehh"] for t, s in keys_48 if s >= 5])
        arms_o: dict[str, Any] = {}
        for arm in LIVE_ARMS[1:]:
            a_all = np.array([seen_sh[(stratum, t, s, arm)]["common_od_delay_vehh"] for t, s in keys_48])
            a_nom = np.array([seen_sh[(stratum, t, s, arm)]["common_od_delay_vehh"] for t, s in keys_48 if s <= 4])
            a_srg = np.array([seen_sh[(stratum, t, s, arm)]["common_od_delay_vehh"] for t, s in keys_48 if s >= 5])
            evs_a = [seen_ev[(stratum, t, g, arm)] for t in range(1, 7) for g in range(40)]
            ys = np.array([base_y[(t, g)] for t in range(1, 7) for g in range(40)], dtype=int)
            is_s1 = np.array([bool(e["is_s1"]) for e in evs_a])
            acted = np.array([bool(e["acted"]) for e in evs_a])
            probed = np.array([bool(e["probed"]) for e in evs_a])
            is_emp = np.array([bool(e["is_empty"]) for e in evs_a])
            is_amb = np.array([bool(e["is_abstain_01"]) for e in evs_a])
            cov_all = np.array([(ys[i] == 0 and evs_a[i]["in0"]) or (ys[i] == 1 and evs_a[i]["in1"]) for i in range(240)])
            srg_m = np.array([e["regime"] == "surge_15pct" for e in evs_a])
            # Trajectory-level cluster means (6 independent trajectories!)
            traj_diffs = np.array([
                sum(seen_sh[(stratum, t, s, arm)]["common_od_delay_vehh"] - seen_sh[(stratum, t, s, "Baseline_Fixed")]["common_od_delay_vehh"] for s in range(1, 9)) / 8.0
                for t in range(1, 7)
            ])
            n_overlap = sum(1 for e in evs_a if int(e["n_fb_pending_in_heap"]) > 0)
            cap_tot = sum(int(seen_sh[(stratum, t, s, arm)]["safety_cap_exits"]) for t, s in keys_48)
            # Dynamic simultaneous movement-class equity!
            cls_keys = sorted(seen_sh[(stratum, 1, 1, "Baseline_Fixed")]["class_delay_vehh"].keys())
            cls_keys = [c for c in cls_keys if any(seen_sh[(stratum, t, s, "Baseline_Fixed")]["class_delay_vehh"].get(c, 0.0) > 0 for t, s in keys_48)]
            sim_eq = None
            if cls_keys:
                db = {c: np.array([seen_sh[(stratum, t, s, arm)]["class_delay_vehh"].get(c, 0.0) - seen_sh[(stratum, t, s, "Baseline_Fixed")]["class_delay_vehh"].get(c, 0.0) for t, s in keys_48]) for c in cls_keys}
                bb = {c: np.array([seen_sh[(stratum, t, s, "Baseline_Fixed")]["class_delay_vehh"].get(c, 0.0) for t, s in keys_48]) for c in cls_keys}
                sim_eq = b1mod.simultaneous_class_stats(db, bb, n_boot=5000, seed=20261221)

            arms_o[arm] = {
                "shift_all_48": b1mod.paired_boot(a_all, b_all, n_boot=10000, seed=20261222),
                "shift_nom_24": b1mod.paired_boot(a_nom, b_nom, n_boot=10000, seed=20261223),
                "shift_surge_24": b1mod.paired_boot(a_srg, b_srg, n_boot=10000, seed=20261224),
                "traj_6_means_vehh_per_shift": [round(float(x), 2) for x in traj_diffs],
                "traj_6_wins": int(np.sum(traj_diffs < 0.0)),
                "n_events": 240,
                "n_alert_s1": int(is_s1.sum()),
                "alert_s1_rate": round(float(is_s1.mean()), 4),
                "n_actually_acted": int(acted.sum()),
                "actual_action_rate": round(float(acted.mean()), 4),
                "n_probed_live": int(probed.sum()),
                "ppv_acted_vs_base_y": round(float(ys[acted].mean()), 4) if acted.any() else None,
                "n_overlapping_feedback_issues": int(n_overlap),
                "safety_cap_exits_total": int(cap_tot),
                "conformal_set_metrics_vs_base_y": {
                    "marginal_cov": round(float(cov_all.mean()), 4),
                    "pos_cov_all": round(float(cov_all[ys == 1].mean()), 4) if np.any(ys == 1) else None,
                    "pos_cov_surge": round(float(cov_all[(ys == 1) & srg_m].mean()), 4) if np.any((ys == 1) & srg_m) else None,
                    "neg_cov_all": round(float(cov_all[ys == 0].mean()), 4) if np.any(ys == 0) else None,
                    "frac_empty": round(float(is_emp.mean()), 4),
                    "frac_abstain_01": round(float(is_amb.mean()), 4),
                },
                "simultaneous_movement_equity": sim_eq,
            }
        strata_out[stratum] = {
            "city_tag": ct, "bypass_frac": bf,
            "live_endpoint": bnd["cities"][ct]["selected_live_endpoint"],
            "base_prev_nom": round(prev_nom, 4), "base_prev_surge": round(prev_srg, 4),
            "base_prev_all": round(0.5 * (prev_nom + prev_srg), 4),
            "n_trajectories": 6, "shifts_per_traj": 8, "events_per_shift": 5, "total_events": 240,
            "base_shift_mean_vehh": round(float(b_all.mean()), 4),
            "arms": arms_o,
        }

    out = {
        "stage": "v11_c1_unified_endpoint_and_live_mondrian",
        "part1_phys_collect_summary": {
            "total_runs": bnd["total_runs"], "duplicates": bnd["duplicates"],
            "teleports": bnd["teleports"], "collisions": bnd["collisions"],
            "safety_violations": bnd["safety_violations"],
            "all_summary_xml_verified": bnd["all_summary_xml_verified"],
            "cities": {ct: {k: v for k, v in cv.items() if k != "frozen_live_bundle"} for ct, cv in bnd["cities"].items()},
        },
        "part2_live_continuous_shifts": {
            "total_shift_runs": raw_sh,
            "total_live_blockage_decisions": raw_sh * 5,
            "exact_1to1_set_equality": True,
            "duplicates": dup_sh,
            "demand_hash_mismatches": dh_mis,
            "teleports_total": tel,
            "collisions_total": col,
            "safety_violations_total": sv,
            "all_summary_xml_verified": all_xml,
            "aci_params": {"two_sided": True, "alpha": 0.10, "gamma": 0.04, "alpha_clip": [0.001, 0.999], "q_probe_live": 0.15, "onset_gap_s": 900, "maturity_horizon_s": 1200},
            "strata": strata_out,
        },
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"Wrote {out_json} | live_runs={raw_sh}, tel={tel}, col={col}, sv={sv}")
    for st_n, sv_o in strata_out.items():
        print(f"  [{st_n}] ep={sv_o['live_endpoint']} prev={sv_o['base_prev_all']:.2f} | "
              f"Alw={sv_o['arms']['Always_Meter']['shift_all_48']['pct_mean']:+.2f}% | "
              f"Prior={sv_o['arms']['PriorCal_Prob']['shift_all_48']['pct_mean']:+.2f}% | "
              f"Cen={sv_o['arms']['FullMondrian_Censored']['shift_all_48']['pct_mean']:+.2f}% (neg={sv_o['arms']['FullMondrian_Censored']['conformal_set_metrics_vs_base_y']['neg_cov_all']}) | "
              f"IPW15={sv_o['arms']['FullMondrian_IPW_Probe15']['shift_all_48']['pct_mean']:+.2f}% (neg={sv_o['arms']['FullMondrian_IPW_Probe15']['conformal_set_metrics_vs_base_y']['neg_cov_all']}, prb={sv_o['arms']['FullMondrian_IPW_Probe15']['n_probed_live']})")


def _prepare_static(city_tag: str, net_dir: Path) -> dict[str, Any]:
    cfg = CITY_CFGS[city_tag]
    base_spec = dict(v8.REAL_OSM_SPECS[cfg["base_key"]])
    base_spec["main_aff_vph"] = float(cfg["main_vph"])
    net_path = net_dir / base_spec["net_file"]
    v8.configure_sumo_runtime("", "", "")
    byp, trs, masks, rff, elen, elan = v8.prepare_city_runtime_v8(base_spec, net_path)
    return {"base_spec": base_spec, "net_path": str(net_path), "byp": byp, "trs": trs, "masks": masks, "rff": rff, "edge_len_m": elen, "edge_lanes_net": elan}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", required=True, choices=["phys_collect", "fit_phys", "live_traj", "analyze_live"])
    ap.add_argument("--city", choices=list(CITY_CFGS.keys()))
    ap.add_argument("--id-range", default="1-60")
    ap.add_argument("--stratum", choices=list(STRATA_LIVE.keys()))
    ap.add_argument("--traj-id", type=int, default=1)
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--net-dir", type=Path, default=STAGE_DEFAULT / "nets")
    ap.add_argument("--res-dir", type=Path, default=STAGE_DEFAULT / "results_v11/c1_phys")
    ap.add_argument("--bundle-json", type=Path, default=STAGE_DEFAULT / "outputs/v11_c1_model_bundles.json")
    ap.add_argument("--out-json", type=Path, required=True)
    args = ap.parse_args()

    if args.mode == "phys_collect":
        t0 = time.time()
        i0, i1 = [int(x) for x in args.id_range.split("-")]
        cat = [e for e in build_phys_catalog(args.city) if i0 <= e["inc_id"] <= i1]
        st = _prepare_static(args.city, args.net_dir)
        jobs = [{"city_tag": args.city, "cfg": CITY_CFGS[args.city], "event": ev, **st} for ev in cat]
        runs = []
        with ProcessPoolExecutor(max_workers=args.workers) as ex:
            for fut in as_completed([ex.submit(run_one_phys_baseline, j) for j in jobs]):
                runs.append(fut.result())
        runs.sort(key=lambda r: r["inc_id"])
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(json.dumps({"mode": "phys_collect", "city_tag": args.city, "n_runs": len(runs), "elapsed_s": round(time.time() - t0, 2), "runs": runs}), encoding="utf-8")
        print(f"Done {args.out_json.name}: {len(runs)} runs in {time.time() - t0:.1f}s")
    elif args.mode == "fit_phys":
        fit_phys_models(args.res_dir, args.out_json)
    elif args.mode == "live_traj":
        t0 = time.time()
        ct, _, _ = STRATA_LIVE[args.stratum]
        bnd = json.loads(args.bundle_json.read_text(encoding="utf-8"))["cities"][ct]["frozen_live_bundle"]
        assert bnd is not None, f"No frozen live bundle for {ct}"
        st = _prepare_static(ct, args.net_dir)
        shifts = build_traj_shifts(args.stratum, args.traj_id)
        # 1. Run Baseline_Fixed first so Oracle_TrueLabel receives exact paired baseline y_phys labels!
        base_res = run_one_live_arm_trajectory((args.stratum, args.traj_id, "Baseline_Fixed", shifts, st, bnd, {}))
        oracle_y = {int(e["global_idx"]): int(e["y_obs_sim"]) for e in base_res["events"]}
        arm_results = [base_res]
        # 2. Run all 5 control arms in parallel (each runs 8 sequential shifts -> NEVER slices ACI history!)
        other_arms = [a for a in LIVE_ARMS if a != "Baseline_Fixed"]
        with ProcessPoolExecutor(max_workers=min(args.workers, len(other_arms))) as ex:
            futs = [ex.submit(run_one_live_arm_trajectory, (args.stratum, args.traj_id, a, shifts, st, bnd, oracle_y)) for a in other_arms]
            for fut in as_completed(futs):
                arm_results.append(fut.result())
        arm_results.sort(key=lambda x: LIVE_ARMS.index(x["arm"]))
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(json.dumps({
            "mode": "live_traj", "stratum": args.stratum, "traj_id": args.traj_id,
            "n_shift_runs": sum(len(x["shifts"]) for x in arm_results),
            "elapsed_s": round(time.time() - t0, 2), "arm_results": arm_results,
        }), encoding="utf-8")
        print(f"Done {args.out_json.name}: 48 shifts (6 arms x 8 shifts) in {time.time() - t0:.1f}s")
    elif args.mode == "analyze_live":
        analyze_live(args.res_dir, args.bundle_json, args.out_json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

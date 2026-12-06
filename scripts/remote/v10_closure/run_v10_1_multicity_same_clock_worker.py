#!/usr/bin/env python3
"""v10.1-B Multi-City Same-Target, Same-Clock Online Forecast-to-Control Worker
(Paris Bd Saint-Germain [direct 1-h loop 869.8 veh/h] & Barcelona Eixample
[official 2024 Ajuntament loop-IMD-anchored 1,874.9 veh/h, stations 4073/4063 x K=0.070]).

Reuses the exact verified V8/V10 building blocks:
  - `FairNEMAControllerV8` (strict per-movement max-green enforcement: <= 58 s Paris, <= 68 s BCN)
  - Exact signed `varaiya_2013_phase_pressure` (Eq. 21, NO max(0, .) clip)
  - Exact turn-level `gregoire_2015_alg1_phase_pressure` (Eq. 5 & Alg. 1, d_{a,b} max(0, P_a - P_b))
  - `extract_causal_features_at_issue` (20 strictly causal features over [t_0-300, t_0+60])
  - `CausalClearanceDetector` (strictly causal downstream speed/occ/halt exit, zero oracle inc_end_s)
  - `reconcile_tripinfo_and_summary` (mandatory tripinfo.xml + summary.xml reconciliation, 0 teleports)
"""

from __future__ import annotations

import argparse
from collections import deque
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
import run_v10_r3_same_clock_worker as r3  # noqa: E402
import run_v10_r3_fit_and_aci as fitmod  # noqa: E402


CITY_CONFIGS = {
    "paris_bsg_osm": {
        "base_key": "paris_bsg_osm",
        "main_vph": 869.8,
        "seed_master": 20261211,
        "spill_thresh": 0.55,  # calibrated physically for 2-lane short urban block; 0.45/0.55/0.65 all logged!
        "n_blk_choices": [1, 2],
        "n_blk_weights": [0.40, 0.60],
        "hold_fixed_s": 32,    # ~113 m / 3.5 m/s
        "hold_sawh_s": 24,
        "max_g_limit_s": 58,
    },
    "barcelona_imd_1875": {
        "base_key": "barcelona_eixample_osm",
        "main_vph": 1874.9,    # Official 2024 IMD stations 4073 (27,013) & 4063 (26,556) mean 26,784.5 x K=0.070
        "seed_master": 20261212,
        "spill_thresh": 0.55,  # 0.45/0.55/0.65 all logged verbatim!
        "n_blk_choices": [2, 3, 4],
        "n_blk_weights": [0.20, 0.35, 0.45],
        "hold_fixed_s": 38,    # 151.2 m / 4.0 m/s
        "hold_sawh_s": 28,
        "max_g_limit_s": 68,
    },
    "barcelona_imd_1357": {
        "base_key": "barcelona_eixample_osm",
        "main_vph": 1357.2,    # Official 2024 IMD station 4047 (Valencia-Girona, 19,388) x K=0.070
        "seed_master": 20261213,
        "spill_thresh": 0.55,
        "n_blk_choices": [2, 3, 4],
        "n_blk_weights": [0.20, 0.35, 0.45],
        "hold_fixed_s": 38,
        "hold_sawh_s": 28,
        "max_g_limit_s": 68,
    },
}


def build_city_catalog(city_tag: str) -> list[dict[str, Any]]:
    cfg = CITY_CONFIGS[city_tag]
    rng = random.Random(cfg["seed_master"])
    splits = [
        ("train", 1, 120, 0.85, 1.15, 11000),
        ("cal", 121, 200, 0.85, 1.15, 11000),
        ("test_nominal", 201, 250, 0.85, 1.15, 12000),
        ("test_surge_15pct", 251, 300, 1.00, 1.30, 12000),
    ]
    rows: list[dict[str, Any]] = []
    for sp_name, i0, i1, lf_lo, lf_hi, s_off in splits:
        for k in range(i0, i1 + 1):
            t_0 = rng.randint(480, 720)
            dur_s = rng.randint(60, 540)
            n_blk = rng.choices(cfg["n_blk_choices"], weights=cfg["n_blk_weights"], k=1)[0]
            lf = round(rng.uniform(lf_lo, lf_hi), 4)
            rows.append({
                "inc_id": k,
                "split": sp_name,
                "seed": s_off + k,
                "t_0": t_0,
                "t_issue": t_0 + 60,
                "t_act": t_0 + 70,
                "dur_s": dur_s,
                "n_blk": n_blk,
                "load_factor": lf,
                "dispatch_clock_s": float(k - 1) * 1800.0 + float(t_0),
            })
    return rows


def make_scaled_spec(base_spec: dict[str, Any], main_vph: float, lf: float, t_0: int, dur_s: int, sim_end_s: int = 2700) -> dict[str, Any]:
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


def run_one_city_incident(job: dict[str, Any]) -> dict[str, Any]:
    sumo_bin, _ = v8.configure_sumo_runtime("", "", "")
    import traci  # noqa: E402

    cfg = job["cfg"]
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
    arm = job["arm"]
    collect_feats = bool(job.get("collect_feats", False))
    sim_end_s = 2700

    spec = make_scaled_spec(base_spec, cfg["main_vph"], lf, t_0, dur_s, sim_end_s=sim_end_s)
    net_path = Path(job["net_path"])
    byp = job["bypass_route"]
    trs = job["turn_routes"]
    masks = job["tls_masks"]
    rff = job["route_ff_map"]
    elen = job["edge_len_m"]
    elan = job["edge_lanes_net"]
    mov_caps = job["mov_caps"]
    route_turn_lut = job["route_turn_lut"]
    params = dict(v8.FROZEN_OPERATING_LAW_PARAMS)

    tmpdir = Path(tempfile.mkdtemp(prefix=f"v101_{job['city_tag'][:3]}_i{ev['inc_id']}_{arm[:4]}_"))
    try:
        rou_path = tmpdir / "routes.rou.xml"
        trip_path = tmpdir / "tripinfo.xml"
        summ_path = tmpdir / "summary.xml"
        spec_dem = dict(spec)
        spec_dem["inc_start_s"] = t_act - 30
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
            all_mon.update(med["in_aff"]); all_mon.update(med["dn_aff"])
            all_mon.update(med["in_opp"]); all_mon.update(med["dn_opp"])
            for cm in med["cross_movements"]:
                all_mon.update(cm["in"]); all_mon.update(cm["dn"])
                cross_in_all.update(cm["in"])
        all_mon.update(spec["crit_cross_edges"])
        valid_edges = set(traci.edge.getIDList())
        all_lanes_avail = list(spec["block_lanes"])
        n_total_lanes = len(all_lanes_avail)
        use_lanes = all_lanes_avail[:min(n_blk, n_total_lanes)]
        blk_lane_ids = [f"{block_edge}_{li}" for li in use_lanes]
        orig_spds = {lid: float(traci.lane.getMaxSpeed(lid)) for lid in blk_lane_ids}
        v_ff_blk = float(np.mean(list(orig_spds.values()))) if orig_spds else 13.89

        # Gregoire C_inf_zone
        cap_list = []
        for med in spec["tls_mp_edges"].values():
            for ek in ("in_aff", "dn_aff", "in_opp", "dn_opp"):
                _, c_val, _, _, _ = v8.compute_physical_block_density_v8({}, elen, elan, med[ek])
                if c_val > 0:
                    cap_list.append(c_val)
            for cm in med["cross_movements"]:
                for ek in ("in", "dn"):
                    _, c_val, _, _, _ = v8.compute_physical_block_density_v8({}, elen, elan, cm[ek])
                    if c_val > 0:
                        cap_list.append(c_val)
        C_inf_zone = max(cap_list) if cap_list else 60.0

        g_m_nom, g_c_nom, g_min = int(spec["g_main"]), int(spec["g_cross"]), int(spec["g_min"])
        tot_g = g_m_nom + g_c_nom
        meter_list = list(spec["meter_tls"])
        local_tid = spec["local_tls"]
        is_mp = arm in ("Varaiya_Exact", "Gregoire_Exact", "Varaiya_IncAware_Exact", "Gregoire_IncAware_Exact")
        use_causal_exit = arm.endswith("_Causal") or is_mp
        clr_det = r3.CausalClearanceDetector(t_0=t_0, t_act=t_act, v_ff=v_ff_blk)
        buf: deque[dict[str, Any]] = deque(maxlen=11)  # 10-s communication/sensing lag

        acc = {k: 0.0 for k in ("blk_occ", "blk_spd", "blk_halt", "crit_occ", "crit_spd", "crit_halt", "up_occ", "up_spd", "opp_occ", "cross_occ")}
        acc_n = 0
        series_10s: list[dict[str, float]] = []
        t_end_phys = t_0 + dur_s
        hor_end = min(sim_end_s - 1, t_0 + 1200)
        pre_max_rho = post_max_rho = 0.0
        t_hit_map: dict[str, int | None] = {"0.40": None, "0.45": None, "0.55": None, "0.65": None}
        pre_hit_map: dict[str, int] = {"0.40": 0, "0.45": 0, "0.55": 0, "0.65": 0}
        collisions = teleports = 0
        cross_edges = spec["crit_cross_edges"]
        hold_fixed = int(cfg["hold_fixed_s"])
        hold_sawh = int(cfg["hold_sawh_s"])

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
                pre_max_rho = max(pre_max_rho, crit_rho)
                for th_s, th_v in (("0.40", 0.40), ("0.45", 0.45), ("0.55", 0.55), ("0.65", 0.65)):
                    if crit_rho >= th_v:
                        pre_hit_map[th_s] = 1
            elif t_issue < t <= hor_end:
                post_max_rho = max(post_max_rho, crit_rho)
                for th_s, th_v in (("0.40", 0.40), ("0.45", 0.45), ("0.55", 0.55), ("0.65", 0.65)):
                    if t_hit_map[th_s] is None and crit_rho >= th_v:
                        t_hit_map[th_s] = t

            if collect_feats and (t_0 - 300) <= t <= (t_issue + 10):
                crit_spd = float(np.mean([traci.edge.getLastStepMeanSpeed(e) for e in spec["crit_block_edges"] if e in valid_edges]))
                crit_halt = float(sum(traci.edge.getLastStepHaltingNumber(e) for e in spec["crit_block_edges"] if e in valid_edges))
                up_spd = float(np.mean([traci.edge.getLastStepMeanSpeed(e) for e in spec["upstream_guard_edges"] if e in valid_edges]))
                _, _, cr_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, cross_edges)
                acc["blk_occ"] += blk_rho; acc["blk_spd"] += blk_spd; acc["blk_halt"] += blk_halt
                acc["crit_occ"] += crit_rho; acc["crit_spd"] += crit_spd; acc["crit_halt"] += crit_halt
                acc["up_occ"] += up_rho; acc["up_spd"] += up_spd
                acc["opp_occ"] += 0.0; acc["cross_occ"] += cr_rho
                acc_n += 1
                if acc_n == 10 or t == t_issue:
                    row10 = {k: acc[k] / acc_n for k in acc}
                    row10["t_end"] = float(t)
                    row10["still_blk"] = 1.0 if (t_0 <= t < t_end_phys) else 0.0
                    series_10s.append(row10)
                    for k in acc:
                        acc[k] = 0.0
                    acc_n = 0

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
                        "X_dn_opp": n_dno, "C_dn_opp": c_dno, "cross": cr_l,
                    }

            buf.append({"t": t, "up_rho": up_rho, "crit_rho": crit_rho, "blk_spd": blk_spd, "blk_rho": blk_rho, "blk_halt": blk_halt, "mp": mp_snap})
            obs = buf[0]

            if use_causal_exit and t >= t_act and not clr_det.cleared:
                clr_det.update(t, obs["blk_spd"], obs["blk_rho"], obs["blk_halt"])

            for _, tid, _ in spec["tls_ordered"]:
                desired_phase: str | None = None
                gm, gc = g_m_nom, g_c_nom
                if arm == "Baseline_Fixed" or tid not in zone_tids:
                    pass
                elif arm in ("Varaiya_Exact", "Varaiya_IncAware_Exact"):
                    ms = obs["mp"][tid]
                    dn_blk = bool(arm == "Varaiya_IncAware_Exact" and tid == local_tid and t >= t_act and n_blk == n_total_lanes and not clr_det.cleared)
                    main_mvs = [{"x_lm": ms["x_aff"], "c_lm": ms["c_aff_lanes"], "dn": [(1.0, ms["X_dn"])], "blocked": dn_blk}]
                    if ms["c_opp_lanes"] > 0:
                        main_mvs.append({"x_lm": ms["x_opp"], "c_lm": ms["c_opp_lanes"], "dn": [(1.0, ms["X_dn_opp"])], "blocked": False})
                    cross_mvs = []
                    for cm in ms["cross"]:
                        cross_mvs.append({"x_lm": cm["x_thru"], "c_lm": cm["c_thru"], "dn": [(1.0, cm["X_dn"])], "blocked": False})
                        if cm["c_turn"] > 0 and cm["turn_to_aff"] > 0:
                            cross_mvs.append({"x_lm": cm["x_turn"], "c_lm": cm["c_turn"], "dn": [(1.0, ms["X_dn"])], "blocked": dn_blk})
                    pm, qm = r2.varaiya_2013_phase_pressure(main_mvs)
                    pc, qc = r2.varaiya_2013_phase_pressure(cross_mvs)
                    desired_phase = r2.select_work_conserving_phase(pm, pc, qm, qc, ctrls[tid].phase)
                elif arm in ("Gregoire_Exact", "Gregoire_IncAware_Exact"):
                    ms = obs["mp"][tid]
                    dn_blk = bool(arm == "Gregoire_IncAware_Exact" and tid == local_tid and t >= t_act and n_blk == n_total_lanes and not clr_det.cleared)
                    main_mvs = [{"x_ab": ms["x_aff"], "X_a": ms["x_aff"], "C_a": ms["C_aff"], "X_b": ms["X_dn"], "C_b": ms["C_dn"], "c_ab": ms["c_aff_lanes"], "downstream_blocked": dn_blk}]
                    if ms["c_opp_lanes"] > 0:
                        main_mvs.append({"x_ab": ms["x_opp"], "X_a": ms["x_opp"], "C_a": ms["C_opp"], "X_b": ms["X_dn_opp"], "C_b": ms["C_dn_opp"], "c_ab": ms["c_opp_lanes"], "downstream_blocked": False})
                    cross_mvs = []
                    for cm in ms["cross"]:
                        cross_mvs.append({"x_ab": cm["x_thru"], "X_a": cm["X_in"], "C_a": cm["C_in"], "X_b": cm["X_dn"], "C_b": cm["C_dn"], "c_ab": cm["c_thru"], "downstream_blocked": False})
                        if cm["c_turn"] > 0 and cm["turn_to_aff"] > 0:
                            cross_mvs.append({"x_ab": cm["x_turn"], "X_a": cm["X_in"], "C_a": cm["C_in"], "X_b": ms["X_dn"], "C_b": ms["C_dn"], "c_ab": cm["c_turn"], "downstream_blocked": dn_blk})
                    pm, _, qm = r2.gregoire_2015_alg1_phase_pressure(main_mvs, C_inf_zone, m=2.0)
                    pc, _, qc = r2.gregoire_2015_alg1_phase_pressure(cross_mvs, C_inf_zone, m=2.0)
                    desired_phase = r2.select_work_conserving_phase(pm, pc, qm, qc, ctrls[tid].phase)
                elif arm in ("NoHold_Causal", "FixedHold_Causal", "SA_WH_Causal"):
                    active_inc = bool(t >= t_act and not clr_det.cleared)
                    since_clr = (t - clr_det.cleared_at) if (clr_det.cleared and clr_det.cleared_at is not None) else -1
                    if arm == "NoHold_Causal":
                        gate_on = active_inc
                        strength = 1.0 if gate_on else 0.0
                    elif arm == "FixedHold_Causal":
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
                            t_gm = max(g_min, int(round(float(params["sawh_min_share"]) * tot_g)))
                            gm = max(g_min, int(round(g_m_nom - eff_s * (g_m_nom - t_gm))))
                            gc = tot_g - gm
                        elif tid == local_tid and (active_inc or obs["crit_rho"] > 0.35):
                            t_gm = max(g_min, int(round(0.45 * tot_g)))
                            gm = max(g_min, int(round(g_m_nom - 0.75 * strength * (g_m_nom - t_gm))))
                            gc = tot_g - gm
                else:
                    raise ValueError(f"Unknown arm: {arm}")

                ctrls[tid].set_targets(gm, gc, None)
                state_str = ctrls[tid].step(desired_phase=desired_phase, cut_aff_now=False)
                traci.trafficlight.setRedYellowGreenState(tid, state_str)

            traci.simulationStep()
            collisions += int(traci.simulation.getCollidingVehiclesNumber())
            teleports += int(traci.simulation.getStartingTeleportNumber())

        traci.close()
        metrics = r2.verify_and_reconcile_sumo_outputs(trip_path, summ_path, veh_meta, rff, float(sim_end_s), teleports)
        max_g_obs = max((ctrls[tid].max_link_cont_green for tid in zone_tids), default=0)
        safety_viol = sum(c.safety_violations for c in ctrls.values())
        assert max_g_obs <= cfg["max_g_limit_s"], f"maxG violation: {max_g_obs} > {cfg['max_g_limit_s']}"

        feats = None
        if collect_feats:
            raw_f = r3.extract_causal_features_at_issue(series_10s, t_0=t_0, t_issue=t_issue, n_blk=n_blk, cycle_s=int(spec["cycle_s"]))
            raw_f[0] = round(float(n_blk) / float(n_total_lanes), 6)
            feats = raw_f

        return {
            "city_tag": job["city_tag"],
            "inc_id": int(ev["inc_id"]),
            "split": ev["split"],
            "seed": seed,
            "t_0": t_0,
            "t_issue": t_issue,
            "t_act": t_act,
            "dur_s": dur_s,
            "n_blk": n_blk,
            "load_factor": lf,
            "dispatch_clock_s": float(ev["dispatch_clock_s"]),
            "bypass_frac": bypass_frac,
            "arm": arm,
            "demand_hash": dem_hash,
            "metrics": metrics,
            "pre_issue_max_crit_rho": round(pre_max_rho, 4),
            "post_issue_max_crit_rho": round(post_max_rho, 4),
            "y_true_040": int(t_hit_map["0.40"] is not None),
            "y_true_045": int(t_hit_map["0.45"] is not None),
            "y_true_055": int(t_hit_map["0.55"] is not None),
            "y_true_065": int(t_hit_map["0.65"] is not None),
            "t_hit_map": t_hit_map,
            "pre_hit_map": pre_hit_map,
            "exit_reason": clr_det.exit_reason if use_causal_exit else "none",
            "exit_cleared_at": clr_det.cleared_at if use_causal_exit else None,
            "exit_lag_s": (clr_det.cleared_at - t_end_phys) if (use_causal_exit and clr_det.cleared_at is not None) else None,
            "collisions": collisions,
            "teleports": teleports,
            "max_cont_green_zone": int(max_g_obs),
            "safety_violations": int(safety_viol),
            "features_at_issue": feats,
        }
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def prepare_city_static(city_tag: str, net_dir: Path) -> dict[str, Any]:
    cfg = CITY_CONFIGS[city_tag]
    base_spec = dict(v8.REAL_OSM_SPECS[cfg["base_key"]])
    base_spec["main_aff_vph"] = float(cfg["main_vph"])
    net_path = net_dir / base_spec["net_file"]
    v8.configure_sumo_runtime("", "", "")
    byp, trs, masks, rff, elen, elan = v8.prepare_city_runtime_v8(base_spec, net_path)
    mov_caps = r2.parse_movement_usable_lanes(net_path, base_spec, elan)
    route_turn_lut = r2._build_route_turn_lookup(base_spec, byp, trs)
    return {
        "cfg": cfg,
        "base_spec": base_spec,
        "net_path": str(net_path),
        "bypass_route": byp,
        "turn_routes": trs,
        "tls_masks": masks,
        "route_ff_map": rff,
        "edge_len_m": elen,
        "edge_lanes_net": elan,
        "mov_caps": mov_caps,
        "route_turn_lut": route_turn_lut,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--city", required=True, choices=list(CITY_CONFIGS.keys()))
    ap.add_argument("--mode", required=True, choices=["smoke", "c1_collect", "c3_counterfactual", "fixed360_20seed"])
    ap.add_argument("--id-range", default="1-300")
    ap.add_argument("--bypass-frac", type=float, default=0.0)
    ap.add_argument("--arms", default="Baseline_Fixed")
    ap.add_argument("--net-dir", default="/home/zhengliang01/scheduleurm_work/v10_sumo_stage/nets")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out-json", required=True)
    args = ap.parse_args()

    t0_w = time.time()
    static = prepare_city_static(args.city, Path(args.net_dir))
    arms = [x.strip() for x in args.arms.split(",") if x.strip()]
    jobs: list[dict[str, Any]] = []

    if args.mode == "smoke":
        cat = build_city_catalog(args.city)[:4]
        for ev in cat:
            jobs.append({"city_tag": args.city, "event": ev, "bypass_frac": args.bypass_frac, "arm": arms[0], "collect_feats": True, **static})
    elif args.mode in ("c1_collect", "c3_counterfactual"):
        a_s, b_s = args.id_range.split("-")
        i0, i1 = int(a_s), int(b_s)
        cat = [ev for ev in build_city_catalog(args.city) if i0 <= ev["inc_id"] <= i1]
        for ev in cat:
            for arm in arms:
                jobs.append({
                    "city_tag": args.city, "event": ev,
                    "bypass_frac": args.bypass_frac, "arm": arm,
                    "collect_feats": (args.mode == "c1_collect"),
                    **static,
                })
    elif args.mode == "fixed360_20seed":
        a_s, b_s = args.id_range.split("-")
        i0, i1 = int(a_s), int(b_s)
        n_all = len(static["base_spec"]["block_lanes"])
        for seed in range(i0, i1 + 1):
            ev = {
                "inc_id": seed, "split": "fixed360", "seed": 5000 + seed,
                "t_0": 600, "t_issue": 630, "t_act": 630, "dur_s": 360,
                "n_blk": n_all, "load_factor": 1.0, "dispatch_clock_s": float(seed) * 1800.0,
            }
            for arm in arms:
                jobs.append({"city_tag": args.city, "event": ev, "bypass_frac": args.bypass_frac, "arm": arm, "collect_feats": False, **static})

    runs: list[dict[str, Any]] = []
    if args.workers <= 1 or len(jobs) <= 1:
        for j in jobs:
            runs.append(run_one_city_incident(j))
    else:
        with ProcessPoolExecutor(max_workers=args.workers) as ex:
            futs = [ex.submit(run_one_city_incident, j) for j in jobs]
            for fu in as_completed(futs):
                runs.append(fu.result())
    runs.sort(key=lambda r: (r["inc_id"], r["bypass_frac"], r["arm"]))

    out = {
        "city_tag": args.city,
        "mode": args.mode,
        "main_vph": static["cfg"]["main_vph"],
        "n_runs": len(runs),
        "teleports_total": sum(r["teleports"] for r in runs),
        "safety_violations_total": sum(r["safety_violations"] for r in runs),
        "collisions_total": sum(r["collisions"] for r in runs),
        "all_summary_xml_verified": all(r["metrics"]["summary_xml_verified"] for r in runs),
        "elapsed_s": round(time.time() - t0_w, 2),
        "runs": runs,
    }
    op = Path(args.out_json)
    op.parent.mkdir(parents=True, exist_ok=True)
    op.write_text(json.dumps(out) + "\n", encoding="utf-8")
    print(f"DONE {args.city} {args.mode} n={len(runs)} tel={out['teleports_total']} col={out['collisions_total']} sv={out['safety_violations_total']} in {out['elapsed_s']:.1f}s -> {op.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

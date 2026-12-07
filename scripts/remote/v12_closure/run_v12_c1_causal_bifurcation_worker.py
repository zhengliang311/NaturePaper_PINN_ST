#!/usr/bin/env python3
"""v12.0 Stage V12-C1: Pre-Registered Decisive Causal-Bifurcation Experiment.

Strictly implements `docs/first_paper_v12_decisive_causal_closure_plan_2026-12-07.md`
with ZERO parameter deviations:
  - True blockage-connected queue-spillback endpoint (`y_conn_25m`, `y_conn_sust5s`,
    plus diagnostics `y_conn_blk_25m` & disconnected `y_local_25m`; closes F04).
  - Exact standard finite-sample augmented Mondrian quantile (`q = 1.0` when
    `ceil((n + 1)*(1 - alpha)) > n`, `0.0` when `<= 0`) compared head-to-head against
    capped max-rank Mondrian (`min(n, max(1, k))`; closes F02).
  - Decision-time feasible `ExAnte_NetBenefit` trigger (`p_hat*G_cal - (1-p_hat)*C_cal > 0`)
    using paired counterfactuals frozen strictly on `cal` (`inc_id 101..200`; closes F10).
  - `N_traj = 20` completely independent adaptive histories per eligible stratum
    (1 shard = 1 un-sliced 4-shift trajectory; traffic continuous inside each 90-min shift,
    reinitialized across shifts while calibration state persists; closes F03).
  - Exact pre-decision same-state twin bifurcation (`traci.simulation.saveState` +
    `--load-state`) on every eligible `{1}` alert of `Mondrian_Aug_IPW20` and
    `Mondrian_Cap_IPW20` over `[t_issue, min(5400, t_0+1200)]` toggling ONLY `A_i` under
    frozen continuation `pi_{>i} = 0`, separating:
      * realized trajectory label `Y_i(H_i, 0; pi_{>i})`
      * exact same-state counterfactual `Y_i(H_i, 0; pi_0)`
      * all-baseline counterfactual `Y_i(0_bar)`
      * direct single-event probe delay delta vs downstream policy cascade (closes F01, F05).
"""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
from concurrent.futures import ProcessPoolExecutor, as_completed
import copy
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
from scipy.stats import spearmanr

_HERE = Path(__file__).resolve().parent
for _cand in (
    _HERE,
    _HERE.parent / "v11_closure",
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
import run_v12_b1_existing_live_audit as b1_12  # noqa: E402

STAGE_DEFAULT = Path("/home/zhengliang01/scheduleurm_work/v10_sumo_stage")

# LOCKED pre-registered parameters (match first_paper_v12_decisive_causal_closure_plan_2026-12-07.md 1-to-1!)
N_TRAJ_LOCKED = 20
N_SHIFTS_PER_TRAJ = 4          # 2 nominal + 2 surge (+15%)
SHIFT_END_S = 5400             # 90 min
N_EVENTS_PER_SHIFT = 4         # 900-s spacing < 1,200-s label horizon
EVENT_SPACING_S = 900
LABEL_HORIZON_S = 1200
ALPHA_TARGET = 0.10
GAMMA_LOCKED = 0.04
CLIP_LO, CLIP_HI = 0.001, 0.999
Q_PROBE_LOCKED = 0.20
ANCHOR_DIST_M = 25.0
QUEUE_GAP_M = 15.0
ENTRY_THRESH_M = 25.0
STOP_SPEED_MPS = 1.5

CITY_CFGS = {
    "slc_700e_sb_osm": {
        "base_key": "slc_700e_sb_osm",
        "main_vph": 1396.5,
        "seed_base": 91000,
        "cat_seed": 20261281,
        "n_blk_choices": [1, 2, 3],
        "n_blk_weights": [0.25, 0.35, 0.40],
        "hold_sawh_s": 60,
        "max_g_s": 86,
        "use_dir": True,
    },
    "paris_bsg_osm": {
        "base_key": "paris_bsg_osm",
        "main_vph": 869.8,
        "seed_base": 92000,
        "cat_seed": 20261282,
        "n_blk_choices": [1, 2],
        "n_blk_weights": [0.40, 0.60],
        "hold_sawh_s": 24,
        "max_g_s": 58,
        "use_dir": False,
    },
    "barcelona_imd_1875": {
        "base_key": "barcelona_eixample_osm",
        "main_vph": 1874.9,
        "seed_base": 93000,
        "cat_seed": 20261283,
        "n_blk_choices": [2, 3, 4],
        "n_blk_weights": [0.20, 0.35, 0.45],
        "hold_sawh_s": 28,
        "max_g_s": 68,
        "use_dir": False,
    },
}

STRATA_POOL = {
    "slc_b0": ("slc_700e_sb_osm", 0.0, 95100),
    "slc_b20": ("slc_700e_sb_osm", 0.2, 95400),
    "bcn1875_b0": ("barcelona_imd_1875", 0.0, 95700),
    "paris_b0": ("paris_bsg_osm", 0.0, 96000),
}

LIVE_ARMS = [
    "Baseline_Fixed",
    "Always_Meter",
    "PriorCal_Prob",
    "ExAnte_NetBenefit",
    "Mondrian_Aug_Censored",
    "Mondrian_Aug_IPW20",
    "Mondrian_Cap_IPW20",
]


def conformal_quantile_standard_augmented(scores_sorted: np.ndarray | list[float], alpha_t: float, upper_bound: float = 1.0) -> float:
    """Standard finite-sample augmented split-conformal quantile (Vovk et al. 2005; Angelopoulos & Bates 2023).

    With calibration scores s_{(1)} <= ... <= s_{(n)} bounded in [0, upper_bound]:
      k = ceil((n + 1) * (1 - alpha_t))
      - if n == 0 or k > n: returns `upper_bound` (represents +inf -> always include class y!)
      - if k <= 0:          returns `0.0` (strictly below positive scores, or `-inf` when open; for [0,1] scores `-1e-12` guarantees exclusion)
      - otherwise:          returns s_{(k)} (1-indexed -> scores_sorted[k - 1]).
    """
    arr = np.asarray(scores_sorted, dtype=np.float64)
    n = len(arr)
    if n == 0:
        return float(upper_bound)
    k = int(math.ceil((n + 1) * (1.0 - float(alpha_t))))
    if k > n:
        return float(upper_bound)
    if k <= 0:
        return -1e-12
    return float(arr[k - 1])


def conformal_quantile_capped(scores_sorted: np.ndarray | list[float], alpha_t: float) -> float:
    """Capped max-rank conformal quantile (matches archived v10/v11 `fitmod.conformal_quantile`)."""
    arr = np.asarray(scores_sorted, dtype=np.float64)
    n = len(arr)
    if n == 0:
        return 1.0
    k = int(math.ceil((n + 1) * (1.0 - float(alpha_t))))
    k = max(1, min(n, k))
    return float(arr[k - 1])


def compute_connected_queue_tail_from_positions(
    slow_front_rear_m: list[tuple[float, float]],
    L_crit_m: float,
    anchor_dist_m: float = ANCHOR_DIST_M,
    max_gap_m: float = QUEUE_GAP_M,
    entry_thresh_m: float = ENTRY_THRESH_M,
) -> tuple[bool, float, int]:
    """Pure, testable downstream-anchored contiguous queue-chain operator (F04).

    `slow_front_rear_m` lists `(d_front, d_rear)` in meters UPSTREAM from the downstream stop line
    of `crit_block_edges[-1]` for slow/stopped vehicles (`v <= 1.5 m/s`).
    Returns `(reached_entry_25m, connected_tail_d_rear_m, chain_count)`.
    An isolated stopped vehicle near the upstream entry (`d_front ~ L_crit - 10`) with no
    downstream-anchored queue returns `(False, 0.0, 0)`.
    """
    if not slow_front_rear_m:
        return False, 0.0, 0
    s_list = sorted(slow_front_rear_m, key=lambda x: x[0])
    lead_df, lead_dr = s_list[0]
    if lead_df > anchor_dist_m:
        return False, 0.0, 0
    tail_dr = lead_dr
    prev_dr = lead_dr
    cnt = 1
    for df, dr in s_list[1:]:
        if (df - prev_dr) <= max_gap_m:
            if dr > tail_dr:
                tail_dr = dr
            if dr > prev_dr:
                prev_dr = dr
            cnt += 1
        else:
            break
    reached = bool(tail_dr >= (L_crit_m - entry_thresh_m))
    return reached, float(tail_dr), cnt


def measure_corridor_endpoints(
    traci: Any,
    crit_edges: list[str],
    edge_len_m: dict[str, float],
    blk_edge: str,
    entry_lanes: int,
) -> dict[str, Any]:
    """Measure both blockage-connected queue spillback AND legacy disconnected local contact."""
    cum_off = {}
    off = 0.0
    for e in crit_edges:
        cum_off[e] = off
        off += float(edge_len_m[e])
    L_crit = off
    slow_fr: list[tuple[float, float]] = []
    entry_e = crit_edges[0]
    entry_len = float(edge_len_m[entry_e])
    min_rear_local = entry_len + 10.0
    occ_len = 0.0

    for e in crit_edges:
        e_off = cum_off[e]
        for vid in traci.edge.getLastStepVehicleIDs(e):
            pos = float(traci.vehicle.getLanePosition(vid))
            spd = float(traci.vehicle.getSpeed(vid))
            vlen = float(traci.vehicle.getLength(vid))
            if e == entry_e:
                rear_e = max(0.0, pos - vlen)
                if rear_e < ENTRY_THRESH_M:
                    occ_len += max(0.0, min(pos, ENTRY_THRESH_M) - rear_e)
                if spd <= STOP_SPEED_MPS and rear_e < min_rear_local:
                    min_rear_local = rear_e
            if spd <= STOP_SPEED_MPS:
                df = max(0.0, L_crit - (e_off + pos))
                dr = df + vlen
                slow_fr.append((df, dr))

    conn_hit, tail_m, chain_n = compute_connected_queue_tail_from_positions(slow_fr, L_crit)
    blk_has_slow = False
    for vid in traci.edge.getLastStepVehicleIDs(blk_edge):
        if float(traci.vehicle.getSpeed(vid)) <= STOP_SPEED_MPS:
            blk_has_slow = True
            break
    occ_25 = min(1.0, occ_len / max(ENTRY_THRESH_M * max(entry_lanes, 1), 1.0))
    return {
        "conn_hit": conn_hit,
        "conn_blk_hit": bool(conn_hit and blk_has_slow),
        "conn_tail_m": tail_m,
        "conn_chain_n": chain_n,
        "local_hit": bool(min_rear_local <= ENTRY_THRESH_M),
        "min_rear_local_m": min_rear_local,
        "occ_25": occ_25,
        "L_crit_m": L_crit,
    }


def ex_ante_net_benefit_decision(p_hat: float, g_cal: float, c_cal: float) -> tuple[bool, float]:
    """Decision-time feasible expected net benefit rule using ONLY calibration-frozen (G_cal, C_cal).

    `g_cal` = mean delay saved (base - metered) on cal positives (Y=1); positive = beneficial.
    `c_cal` = mean delay added (metered - base) on cal negatives (Y=0); positive = harmful.
    Returns `(act, expected_saved_vehh)`.
    """
    exp_saved = float(p_hat) * float(g_cal) - (1.0 - float(p_hat)) * float(c_cal)
    return bool(exp_saved > 0.0), exp_saved


def build_c1a_catalog(city_tag: str) -> list[dict[str, Any]]:
    """Single locked train (1..100) / cal (101..200) split per city (nominal 0.85-1.15x)."""
    cfg = CITY_CFGS[city_tag]
    rng = random.Random(cfg["cat_seed"])
    rows = []
    for sp, i0, i1 in (("train", 1, 100), ("cal", 101, 200)):
        for k in range(i0, i1 + 1):
            t_0 = rng.randint(480, 720)
            dur_s = rng.randint(60, 540)
            n_blk = rng.choices(cfg["n_blk_choices"], weights=cfg["n_blk_weights"], k=1)[0]
            lf = round(rng.uniform(0.85, 1.15), 4)
            rows.append({
                "inc_id": k, "split": sp, "seed": cfg["seed_base"] + k,
                "t_0": t_0, "t_issue": t_0 + 60, "t_act": t_0 + 70,
                "dur_s": dur_s, "n_blk": n_blk, "load_factor": lf,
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


def _prepare_static(stage_dir: Path, city_tag: str) -> dict[str, Any]:
    cfg = CITY_CFGS[city_tag]
    corrs = v8.build_corridor_specs_v8(stage_dir / "nets")
    base_spec = corrs[cfg["base_key"]]
    net_path = Path(base_spec["net_path"])
    elen, elan, _, _, _ = v8.parse_net_xml_v8(net_path)
    byp, trs = v8.build_routes_from_net_v8(base_spec, net_path)
    rff = v8.compute_route_freeflow_s_v8(base_spec, byp, trs, elen, net_path)
    masks = {tid: v8.build_tls_masks_v8(net_path, tid, base_spec["main_aff_edges"], base_spec.get("main_opp_edges", [])) for _, tid, _ in base_spec["tls_ordered"]}
    return {
        "base_spec": base_spec, "net_path": str(net_path),
        "edge_len_m": elen, "edge_lanes_net": elan,
        "byp": byp, "trs": trs, "rff": rff, "masks": masks,
    }


def _gen_multi_demand(spec: dict[str, Any], byp: Any, trs: Any, seed: int, bypass_frac: float, events: list[dict[str, Any]], sim_end_s: int) -> list[tuple]:
    sp0 = dict(spec); sp0["sim_end_s"] = sim_end_s
    vehs = v8.generate_decoupled_demand(sp0, byp, trs, seed, True, 0.0, diversion_window_active=False)
    if bypass_frac <= 0.0 or not byp:
        return vehs
    drng = random.Random(seed * 7919 + 12345)
    out = []
    for dep, vid, rid, base_rid, sg in vehs:
        in_win = any((ev["t_0"] + 30) <= dep <= (ev["t_0"] + ev["dur_s"] + 120) for ev in events)
        if in_win and sg == "main_affected" and drng.random() < bypass_frac:
            out.append((dep, vid.replace("aff_", "byp_", 1), "r_bypass_aff", base_rid, "bypass_diverted"))
        else:
            out.append((dep, vid, rid, base_rid, sg))
    return out


def _apply_sawh_step(
    traci: Any, spec: dict, cfg: dict, ctrls: dict, zone_tids: set, meter_list: list,
    local_tid: str, obs: dict, active_inc: bool, in_hold: bool, params: dict, enable_meter: bool,
) -> None:
    g_m_nom, g_c_nom, g_min = int(spec["g_main"]), int(spec["g_cross"]), int(spec["g_min"])
    tot_g = g_m_nom + g_c_nom
    use_dir = bool(cfg["use_dir"])
    for _, tid, _ in spec["tls_ordered"]:
        gm, gc, g_aff = g_m_nom, g_c_nom, None
        if enable_meter and tid in zone_tids and (active_inc or in_hold):
            r_lo, r_hi = float(params["sawh_rho_lo"]), float(params["sawh_rho_hi"])
            hd = max(0.0, min(1.0, (r_hi - obs["up_rho"]) / (r_hi - r_lo)))
            if (not active_inc) and obs["crit_rho"] < 0.22:
                hd *= 0.35
            if hd > 0.02:
                if tid in meter_list:
                    hop_w = 1.0 if tid == meter_list[0] else 0.72
                    t_gm = max(g_min, int(round(float(params["sawh_min_share"]) * tot_g)))
                    gm_cut = max(g_min, int(round(g_m_nom - (hd * hop_w) * (g_m_nom - t_gm))))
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


def run_one_c1a(job: dict[str, Any]) -> dict[str, Any]:
    """Single 2,700-s event run (`mode_arm` in `{'base', 'meter'}`)."""
    sumo_bin, _ = v8.configure_sumo_runtime("", "", "")
    import traci
    ct, bf, arm = job["city_tag"], float(job["bypass_frac"]), job["mode_arm"]
    cfg = CITY_CFGS[ct]
    ev = job["event"]
    st = job["static"]
    t_0, t_issue, t_act, dur_s, n_blk, lf, seed = (
        int(ev["t_0"]), int(ev["t_issue"]), int(ev["t_act"]),
        int(ev["dur_s"]), int(ev["n_blk"]), float(ev["load_factor"]), int(ev["seed"]),
    )
    sim_end_s = 2700
    spec = scale_spec(st["base_spec"], cfg["main_vph"], lf, t_0, dur_s, sim_end_s)
    elen, elan = st["edge_len_m"], st["edge_lanes_net"]
    params = dict(v8.FROZEN_OPERATING_LAW_PARAMS)
    tmpdir = Path(tempfile.mkdtemp(prefix=f"v12a_{ct[:3]}_{ev['inc_id']}_{arm[:1]}_"))
    try:
        rou_p, trip_p, summ_p = tmpdir / "r.rou.xml", tmpdir / "t.xml", tmpdir / "s.xml"
        vehs = _gen_multi_demand(spec, st["byp"], st["trs"], seed, bf, [ev], sim_end_s)
        v8.write_routes_xml_v8(rou_p, spec, st["byp"], st["trs"], vehs)
        veh_meta = {vid: (dep, base_rid, sg) for dep, vid, _, base_rid, sg in vehs}
        dem_hash = hashlib.sha256(";".join(f"{dep:.2f},{vid},{rid}" for dep, vid, rid, _, _ in vehs).encode()).hexdigest()[:16]

        traci.start([
            sumo_bin, "-n", st["net_path"], "-r", str(rou_p),
            "--tripinfo-output", str(trip_p), "--tripinfo-output.write-unfinished", "true",
            "--summary-output", str(summ_p), "--step-length", "1.0",
            "--time-to-teleport", "-1", "--collision.action", "warn",
            "--seed", str(seed), "--no-warnings", "true", "--no-step-log", "true",
        ])
        ctrls = {
            tid: v8.FairNEMAControllerV8(tid, st["masks"][tid], spec["cycle_s"], spec["g_main"], spec["g_cross"], spec["yellow_s"], spec["allred_s"], spec["g_min"])
            for _, tid, _ in spec["tls_ordered"]
        }
        valid_e = set(traci.edge.getIDList())
        blk_e = spec["block_edge"]
        crit_es = [e for e in spec["crit_block_edges"] if e in valid_e]
        up_es = [e for e in spec["upstream_guard_edges"] if e in valid_e]
        cr_es = [e for e in spec["crit_cross_edges"] if e in valid_e]
        opp_es = [e for e in spec.get("opp_block_edges", []) if e in valid_e]
        entry_lanes = int(elan[crit_es[0]])
        all_lanes = list(spec["block_lanes"]); n_tot_l = len(all_lanes)
        orig_spds = {f"{blk_e}_{li}": float(traci.lane.getMaxSpeed(f"{blk_e}_{li}")) for li in all_lanes}
        v_ff = float(np.mean(list(orig_spds.values()))) if orig_spds else 13.89
        all_mon = set(crit_es) | set(up_es) | set(cr_es) | set(opp_es) | {blk_e}
        zone_tids = set(spec["tls_mp_edges"].keys())
        meter_list = list(spec["meter_tls"]); local_tid = spec["local_tls"]
        hold_sawh = int(cfg["hold_sawh_s"])

        acc = {k: 0.0 for k in ("blk_occ", "blk_spd", "blk_halt", "crit_occ", "crit_spd", "crit_halt", "up_occ", "up_spd", "opp_occ", "cross_occ")}
        acc_n = 0; s10: list[dict[str, float]] = []
        buf: deque[dict[str, float]] = deque(maxlen=11)
        active_det = None; hold_until = -1; cap_exits = 0
        feats_60 = None
        col = tel = 0
        hor = min(sim_end_s - 1, t_0 + LABEL_HORIZON_S)
        y_conn = y_conn_s5 = y_conn_blk = y_local = 0
        consec_conn = 0
        max_crit_rho = 0.0
        max_conn_tail = 0.0
        thit_conn = thit_conn_s5 = None

        for t in range(sim_end_s):
            if t == t_0:
                for li in all_lanes[:n_blk]:
                    traci.lane.setMaxSpeed(f"{blk_e}_{li}", 0.001)
            elif t == t_0 + dur_s:
                for li in all_lanes:
                    traci.lane.setMaxSpeed(f"{blk_e}_{li}", orig_spds[f"{blk_e}_{li}"])

            ev_now = {e: float(traci.edge.getLastStepVehicleNumber(e)) for e in all_mon}
            _, _, up_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, up_es)
            _, _, crit_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, crit_es)
            _, _, blk_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, [blk_e])
            blk_spd = float(traci.edge.getLastStepMeanSpeed(blk_e))
            blk_halt = float(traci.edge.getLastStepHaltingNumber(blk_e))

            if arm == "base" and t_issue < t <= hor:
                epm = measure_corridor_endpoints(traci, crit_es, elen, blk_e, entry_lanes)
                if crit_rho > max_crit_rho:
                    max_crit_rho = crit_rho
                if epm["conn_tail_m"] > max_conn_tail:
                    max_conn_tail = epm["conn_tail_m"]
                if epm["conn_hit"]:
                    y_conn = 1
                    if thit_conn is None:
                        thit_conn = t
                    consec_conn += 1
                    if consec_conn >= 5:
                        y_conn_s5 = 1
                        if thit_conn_s5 is None:
                            thit_conn_s5 = t
                else:
                    consec_conn = 0
                if epm["conn_blk_hit"]:
                    y_conn_blk = 1
                if epm["local_hit"]:
                    y_local = 1

            if arm == "base" and t <= t_issue:
                crit_spd = float(np.mean([traci.edge.getLastStepMeanSpeed(e) for e in crit_es]))
                crit_halt = float(sum(traci.edge.getLastStepHaltingNumber(e) for e in crit_es))
                up_spd = float(np.mean([traci.edge.getLastStepMeanSpeed(e) for e in up_es]))
                _, _, cr_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, cr_es)
                _, _, opp_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, opp_es) if opp_es else (0, 0, 0.0, 0, 0)
                acc["blk_occ"] += blk_rho; acc["blk_spd"] += blk_spd; acc["blk_halt"] += blk_halt
                acc["crit_occ"] += crit_rho; acc["crit_spd"] += crit_spd; acc["crit_halt"] += crit_halt
                acc["up_occ"] += up_rho; acc["up_spd"] += up_spd; acc["opp_occ"] += opp_rho; acc["cross_occ"] += cr_rho
                acc_n += 1
                if acc_n == 10 or t == t_issue:
                    r10 = {k: acc[k] / acc_n for k in acc}; r10["t_end"] = float(t); r10["still_blk"] = 1.0 if (t_0 <= t < t_0 + dur_s) else 0.0
                    s10.append(r10)
                    for k in acc: acc[k] = 0.0
                    acc_n = 0
                if t == t_issue:
                    ff = r3.extract_causal_features_at_issue(s10, t_0=t_0, t_issue=t_issue, n_blk=n_blk, cycle_s=int(spec["cycle_s"]))
                    ff[0] = float(n_blk) / float(n_tot_l)
                    feats_60 = [round(float(x), 6) for x in ff]

            if arm == "meter" and t == t_act:
                active_det = r3.CausalClearanceDetector(t_0=t_0, t_act=t_act, v_ff=v_ff, min_active_s=30, confirm_s=15, max_cap_s=660)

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
            _apply_sawh_step(traci, spec, cfg, ctrls, zone_tids, meter_list, local_tid, obs, active_inc, in_hold, params, enable_meter=(arm == "meter"))
            traci.simulationStep()
            col += int(traci.simulation.getCollidingVehiclesNumber())
            tel += int(traci.simulation.getStartingTeleportNumber())

        traci.close()
        metrics = r2.verify_and_reconcile_sumo_outputs(trip_p, summ_p, veh_meta, st["rff"], float(sim_end_s), tel)
        max_g = max((ctrls[tid].max_link_cont_green for tid in zone_tids), default=0)
        sv = sum(c.safety_violations for c in ctrls.values())
        assert max_g <= cfg["max_g_s"], f"maxG violation {max_g} > {cfg['max_g_s']}"
        return {
            "city_tag": ct, "bypass_frac": bf, "mode_arm": arm,
            "inc_id": int(ev["inc_id"]), "split": ev["split"], "seed": seed,
            "t_0": t_0, "dur_s": dur_s, "n_blk": n_blk, "load_factor": lf,
            "demand_hash": dem_hash,
            "common_od_delay_vehh": round(float(metrics["common_od_delay_vehh"]), 5),
            "summary_xml_verified": bool(metrics["summary_xml_verified"]),
            "collisions": col, "teleports": tel, "safety_violations": int(sv),
            "cap_exits": cap_exits,
            "features_60s": feats_60,
            "y_conn_25m": y_conn, "y_conn_sust5s": y_conn_s5,
            "y_conn_blk_25m": y_conn_blk, "y_local_25m": y_local,
            "thit_conn_25m": thit_conn, "thit_conn_sust5s": thit_conn_s5,
            "max_crit_rho": round(max_crit_rho, 5),
            "max_conn_tail_m": round(max_conn_tail, 2),
        }
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def fit_and_check_eligibility(res_dir: Path, out_json: Path) -> dict[str, Any]:
    """Strict pre-registered model fitting, endpoint eligibility & cal-only (G_cal, C_cal)."""
    seen: dict[tuple, dict] = {}
    dup = col = tel = sv = raw = 0
    for fp in sorted(res_dir.glob("*.json")):
        d = json.loads(fp.read_text(encoding="utf-8"))
        for r in d["records"]:
            raw += 1; col += int(r["collisions"]); tel += int(r["teleports"]); sv += int(r["safety_violations"])
            k = (r["city_tag"], round(float(r["bypass_frac"]), 2), r["mode_arm"], int(r["inc_id"]))
            if k in seen:
                dup += 1
            else:
                seen[k] = r
    assert dup == 0 and raw == len(seen) == 1100, f"C1a mismatch raw={raw} uniq={len(seen)} dup={dup}"

    city_bundles: dict[str, Any] = {}
    for ct in ("slc_700e_sb_osm", "paris_bsg_osm", "barcelona_imd_1875"):
        tr_rows = [seen[(ct, 0.0, "base", i)] for i in range(1, 101)]
        ca_rows = [seen[(ct, 0.0, "base", i)] for i in range(101, 201)]
        all_rows = tr_rows + ca_rows
        diag = {}
        for ep in ("y_conn_25m", "y_conn_sust5s", "y_conn_blk_25m", "y_local_25m"):
            tp = sum(int(r[ep]) for r in tr_rows); cp = sum(int(r[ep]) for r in ca_rows)
            diag[ep] = {
                "train_pos": tp, "train_neg": 100 - tp, "train_prev": round(tp / 100.0, 4),
                "cal_pos": cp, "cal_neg": 100 - cp, "cal_prev": round(cp / 100.0, 4),
                "all_200_prev": round((tp + cp) / 200.0, 4),
            }
        # Pre-registered concordance with disconnected y_local_25m and peak crit_rho >= 0.65
        yl = np.array([int(r["y_local_25m"]) for r in all_rows])
        yc = np.array([int(r["y_conn_25m"]) for r in all_rows])
        rc = np.array([float(r["max_crit_rho"]) for r in all_rows])
        mt = np.array([float(r["max_conn_tail_m"]) for r in all_rows])
        sp_r, sp_p = spearmanr(mt, rc) if np.std(mt) > 0 and np.std(rc) > 0 else (0.0, 1.0)
        false_local = int(np.sum((yl == 1) & (yc == 0)))

        # LOCKED pre-registered stopping / eligibility rule!
        chosen_ep = None
        for cand in ("y_conn_25m", "y_conn_sust5s"):
            de = diag[cand]
            if de["train_pos"] >= 5 and de["train_neg"] >= 5 and de["cal_pos"] >= 1 and de["cal_neg"] >= 1:
                chosen_ep = cand
                break

        b_info: dict[str, Any] = {
            "eligible_for_c1b": chosen_ep is not None,
            "chosen_endpoint": chosen_ep,
            "endpoint_diagnostics": diag,
            "local_only_not_connected_count_of_200": false_local,
            "spearman_conn_tail_vs_crit_rho": [round(float(sp_r), 4), float(f"{sp_p:.3e}")],
        }
        if chosen_ep is not None:
            X_tr = np.array([r["features_60s"] for r in tr_rows], dtype=np.float64)
            y_tr = np.array([int(r[chosen_ep]) for r in tr_rows], dtype=int)
            X_ca = np.array([r["features_60s"] for r in ca_rows], dtype=np.float64)
            y_ca = np.array([int(r[chosen_ep]) for r in ca_rows], dtype=int)
            mu = X_tr.mean(axis=0); sc = np.where(X_tr.std(axis=0) > 1e-8, X_tr.std(axis=0), 1.0)
            X_tr_s = (X_tr - mu) / sc; X_ca_s = (X_ca - mu) / sc
            # 5-fold stratified-order CV over L2 penalty
            best_lam, best_ll = 1.0, 1e18
            for lam in (0.1, 0.5, 1.0, 3.0, 10.0, 30.0):
                lls = []
                for fld in range(5):
                    vm = (np.arange(len(y_tr)) % 5) == fld
                    tm = ~vm
                    if len(np.unique(y_tr[tm])) < 2:
                        continue
                    w, b = fitmod.fit_l2_logreg(X_tr_s[tm], y_tr[tm], lam=lam)
                    z = np.clip(X_tr_s[vm] @ w + b, -35.0, 35.0)
                    lls.append(float(np.mean(np.logaddexp(0.0, z) - y_tr[vm] * z)))
                ml = float(np.mean(lls)) if lls else 1e18
                if ml < best_ll:
                    best_ll, best_lam = ml, lam
            w, b = fitmod.fit_l2_logreg(X_tr_s, y_tr, lam=best_lam)
            p_ca = 1.0 / (1.0 + np.exp(-np.clip(X_ca_s @ w + b, -35.0, 35.0)))
            s0 = sorted(float(x) for x in p_ca[y_ca == 0])
            s1 = sorted(float(1.0 - x) for x in p_ca[y_ca == 1])
            q0_aug = conformal_quantile_standard_augmented(s0, ALPHA_TARGET)
            q0_cap = conformal_quantile_capped(s0, ALPHA_TARGET)
            q1_aug = conformal_quantile_standard_augmented(s1, ALPHA_TARGET)
            prior_fallback_used = bool(q0_aug >= 1.0)
            prior_thr = float(np.quantile(p_ca, 0.90)) if prior_fallback_used else float(q0_aug)
            b_info.update({
                "best_lam": best_lam,
                "cal_auroc": round(float(fitmod.compute_auroc(y_ca, p_ca)), 4) if len(np.unique(y_ca)) == 2 else None,
                "logreg": {
                    "scaler_mean": [round(float(x), 6) for x in mu],
                    "scaler_scale": [round(float(x), 6) for x in sc],
                    "coef": [round(float(x), 6) for x in w],
                    "intercept": round(float(b), 6),
                },
                "cal_n0": len(s0), "cal_n1": len(s1),
                "cal_s0_sorted": [round(x, 6) for x in s0],
                "cal_s1_sorted": [round(x, 6) for x in s1],
                "init_q0_aug": round(q0_aug, 6),
                "init_q0_cap": round(q0_cap, 6),
                "init_q1_aug": round(q1_aug, 6),
                "small_n0_triggers_aug_at_alpha10": bool((len(s0) + 1) * 1 < 10),
                "prior_cal_thr": round(prior_thr, 6),
                "prior_cal_fallback_p90_used": prior_fallback_used,
            })
        city_bundles[ct] = b_info

    # Compute calibration-ONLY paired (G_cal, C_cal) per stratum for ExAnte_NetBenefit!
    strata_bundles: dict[str, Any] = {}
    for st_k, (ct, bf, _) in STRATA_POOL.items():
        cb = city_bundles[ct]
        ep = cb["chosen_endpoint"]
        if not cb["eligible_for_c1b"]:
            strata_bundles[st_k] = {"eligible_for_c1b": False, "city_tag": ct, "bypass_frac": bf, "reason": "degenerate_on_both_y_conn_25m_and_y_conn_sust5s"}
            continue
        bf_r = round(float(bf), 2)
        g_vals, c_vals = [], []
        for i in range(101, 201):
            rb = seen[(ct, bf_r, "base", i)]
            rm = seen[(ct, bf_r, "meter", i)]
            assert rb["demand_hash"] == rm["demand_hash"], f"demand mismatch cal {st_k} {i}"
            yi = int(rb[ep])
            db = float(rb["common_od_delay_vehh"])
            dm = float(rm["common_od_delay_vehh"])
            if yi == 1:
                g_vals.append(db - dm)   # saved veh-h
            else:
                c_vals.append(dm - db)   # added veh-h
        g_cal = float(np.mean(g_vals)) if g_vals else 0.0
        c_cal = float(np.mean(c_vals)) if c_vals else 0.0
        if g_cal > 0 and c_cal > 0:
            ex_thr = c_cal / (g_cal + c_cal); ex_regime = "selective_threshold"
        elif g_cal > 0 and c_cal <= 0:
            ex_thr = 0.0; ex_regime = "always_act_cal_dominates"
        elif g_cal <= 0 and c_cal >= 0:
            ex_thr = 1.0; ex_regime = "never_act_cal_dominated"
        else:
            ex_thr = 0.0 if abs(c_cal) > abs(g_cal) else 1.0; ex_regime = "inverted_cal_quadrant"
        strata_bundles[st_k] = {
            "eligible_for_c1b": True, "city_tag": ct, "bypass_frac": bf,
            "endpoint": ep,
            "cal_n_pos_stratum": len(g_vals), "cal_n_neg_stratum": len(c_vals),
            "G_cal_saved_vehh": round(g_cal, 4), "C_cal_added_vehh": round(c_cal, 4),
            "ex_ante_breakeven_p_thr": round(ex_thr, 6),
            "ex_ante_regime": ex_regime,
            "logreg": cb["logreg"],
            "cal_s0_sorted": cb["cal_s0_sorted"],
            "cal_s1_sorted": cb["cal_s1_sorted"],
            "cal_n0": cb["cal_n0"], "cal_n1": cb["cal_n1"],
            "init_q0_aug": cb["init_q0_aug"], "init_q0_cap": cb["init_q0_cap"],
            "prior_cal_thr": cb["prior_cal_thr"],
            "prior_cal_fallback_p90_used": cb["prior_cal_fallback_p90_used"],
        }

    out = {
        "stage": "v12_c1a_connected_endpoint_and_cal_bundles",
        "total_runs": raw, "unique_keys": len(seen), "duplicates": dup,
        "collisions_total": col, "teleports_total": tel, "safety_violations_total": sv,
        "cities": city_bundles,
        "strata": strata_bundles,
        "eligible_strata_list": [k for k, v in strata_bundles.items() if v["eligible_for_c1b"]],
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print("V12-C1a eligible strata:", out["eligible_strata_list"])
    for ct, cb in city_bundles.items():
        print(f"  {ct}: chosen={cb['chosen_endpoint']} false_local={cb['local_only_not_connected_count_of_200']}/200 conn25={cb['endpoint_diagnostics']['y_conn_25m']}")
    return out


def build_traj_shifts(stratum: str, traj_id: int) -> list[dict[str, Any]]:
    ct, _, s_off = STRATA_POOL[stratum]
    cfg = CITY_CFGS[ct]
    rng = random.Random(s_off * 100 + traj_id * 37 + 1207)
    shifts = []
    for sh in range(1, N_SHIFTS_PER_TRAJ + 1):
        is_surge = (sh > N_SHIFTS_PER_TRAJ // 2)
        lf = round(rng.uniform(1.00, 1.30) if is_surge else rng.uniform(0.85, 1.15), 4)
        evs = []
        for slot in range(N_EVENTS_PER_SHIFT):
            t0 = 600 + slot * EVENT_SPACING_S + rng.randint(-30, 30)
            dur = rng.randint(60, 480)
            nb = rng.choices(cfg["n_blk_choices"], weights=cfg["n_blk_weights"], k=1)[0]
            evs.append({
                "global_idx": (sh - 1) * N_EVENTS_PER_SHIFT + slot, "slot": slot,
                "t_0": t0, "t_issue": t0 + 60, "t_act": t0 + 70, "dur_s": dur, "n_blk": nb,
                "abs_t_0": float((sh - 1) * SHIFT_END_S + t0),
                "abs_t_issue": float((sh - 1) * SHIFT_END_S + t0 + 60),
                "probe_u": round(rng.random(), 6),
            })
        shifts.append({
            "shift_idx": sh, "regime": "surge_15pct" if is_surge else "nominal",
            "seed": s_off + traj_id * 10 + sh, "load_factor": lf, "events": evs,
        })
    return shifts


def _run_twin_rollout(
    sumo_bin: str, net_path: str, state_p: Path, rou_p: Path,
    t_start: int, t_end: int, seed: int, evs: list[dict], target_slot: int,
    twin_act_flag: bool, spec: dict, cfg: dict, elen: dict, elan: dict,
    ctrls_snap: dict, buf_snap: list[dict], active_det_snap: Any, hold_until_snap: int,
    orig_spds: dict, v_ff: float, live_ep: str, params: dict,
) -> dict[str, Any]:
    """Exact pre-decision twin rollout over [t_start, t_end] from saved SUMO state under pi_{>i} = 0."""
    import traci
    ctrls = copy.deepcopy(ctrls_snap)
    buf = deque(copy.deepcopy(buf_snap), maxlen=11)
    active_det = copy.deepcopy(active_det_snap)
    hold_until = int(hold_until_snap)
    all_lanes = list(spec["block_lanes"])
    blk_e = spec["block_edge"]
    traci.start([
        sumo_bin, "-n", net_path, "-r", str(rou_p),
        "--load-state", str(state_p), "--begin", str(t_start),
        "--step-length", "1.0", "--time-to-teleport", "-1",
        "--collision.action", "warn", "--seed", str(seed),
        "--no-warnings", "true", "--no-step-log", "true",
    ])
    try:
        valid_e = set(traci.edge.getIDList())
        crit_es = [e for e in spec["crit_block_edges"] if e in valid_e]
        up_es = [e for e in spec["upstream_guard_edges"] if e in valid_e]
        all_mon = set(crit_es) | set(up_es) | {blk_e}
        zone_tids = set(spec["tls_mp_edges"].keys())
        meter_list = list(spec["meter_tls"]); local_tid = spec["local_tls"]
        entry_lanes = int(elan[crit_es[0]])
        hold_sawh = int(cfg["hold_sawh_s"])
        tev = evs[target_slot]

        y_twin = 0; consec = 0; thit = None
        occ_veh_s = 0.0
        for t in range(t_start, t_end + 1):
            blk_n_now = 0
            for ev in evs:
                if ev["t_0"] <= t < ev["t_0"] + ev["dur_s"]:
                    blk_n_now = max(blk_n_now, int(ev["n_blk"]))
            if t == t_start or any(t == ev["t_0"] or t == ev["t_0"] + ev["dur_s"] for ev in evs):
                for li in all_lanes:
                    traci.lane.setMaxSpeed(f"{blk_e}_{li}", 0.001 if li < blk_n_now else orig_spds[f"{blk_e}_{li}"])

            ev_now = {e: float(traci.edge.getLastStepVehicleNumber(e)) for e in all_mon}
            _, _, up_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, up_es)
            _, _, crit_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, crit_es)
            _, _, blk_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, [blk_e])
            blk_spd = float(traci.edge.getLastStepMeanSpeed(blk_e))
            blk_halt = float(traci.edge.getLastStepHaltingNumber(blk_e))

            if t > t_start and thit is None:
                epm = measure_corridor_endpoints(traci, crit_es, elen, blk_e, entry_lanes)
                if live_ep == "y_conn_25m" and epm["conn_hit"]:
                    y_twin = 1; thit = t
                elif live_ep == "y_conn_sust5s":
                    consec = (consec + 1) if epm["conn_hit"] else 0
                    if consec >= 5:
                        y_twin = 1; thit = t

            # Toggle ONLY target_slot; subsequent events i+1 stay un-metered (pi_{>i} = 0)!
            if t == tev["t_act"] and twin_act_flag:
                active_det = r3.CausalClearanceDetector(t_0=tev["t_0"], t_act=tev["t_act"], v_ff=v_ff, min_active_s=30, confirm_s=15, max_cap_s=660)

            buf.append({"up_rho": up_rho, "crit_rho": crit_rho, "blk_spd": blk_spd, "blk_rho": blk_rho, "blk_halt": blk_halt})
            obs = buf[0]
            active_inc = False
            if active_det is not None:
                if active_det.update(t, obs["blk_spd"], obs["blk_rho"], obs["blk_halt"]):
                    hold_until = max(hold_until, t + hold_sawh)
                    active_det = None
                else:
                    active_inc = True
            in_hold = (not active_inc) and (t < hold_until)
            _apply_sawh_step(traci, spec, cfg, ctrls, zone_tids, meter_list, local_tid, obs, active_inc, in_hold, params, enable_meter=True)
            occ_veh_s += float(traci.simulation.getMinExpectedNumber())
            traci.simulationStep()
        return {"y_twin": y_twin, "thit": thit, "occ_vehh": round(occ_veh_s / 3600.0, 6)}
    finally:
        traci.close()


def _pred_lr(lr: dict, ff: list[float]) -> float:
    x = np.asarray(ff, dtype=np.float64)
    mu = np.asarray(lr["scaler_mean"], dtype=np.float64)
    sc = np.asarray(lr["scaler_scale"], dtype=np.float64)
    w = np.asarray(lr["coef"], dtype=np.float64)
    z = float(np.dot((x - mu) / sc, w) + float(lr["intercept"]))
    return float(1.0 / (1.0 + math.exp(-max(-35.0, min(35.0, z)))))


def run_one_live_arm(args_tup: tuple) -> dict[str, Any]:
    stratum, traj_id, arm, shifts, st, bnd = args_tup
    sumo_bin, _ = v8.configure_sumo_runtime("", "", "")
    import traci

    ct, bf, _ = STRATA_POOL[stratum]
    cfg = CITY_CFGS[ct]
    elen, elan = st["edge_len_m"], st["edge_lanes_net"]
    params = dict(v8.FROZEN_OPERATING_LAW_PARAMS)
    lr_m = bnd["logreg"]
    s0_cal = np.asarray(bnd["cal_s0_sorted"], dtype=np.float64)
    s1_cal = np.asarray(bnd["cal_s1_sorted"], dtype=np.float64)
    prior_thr = float(bnd["prior_cal_thr"])
    g_cal = float(bnd["G_cal_saved_vehh"])
    c_cal = float(bnd["C_cal_added_vehh"])
    live_ep = str(bnd["endpoint"])
    use_aug = arm in ("Mondrian_Aug_Censored", "Mondrian_Aug_IPW20")
    do_twins = arm in ("Mondrian_Aug_IPW20", "Mondrian_Cap_IPW20")

    a0 = a1 = ALPHA_TARGET
    fb_heap: list[tuple[float, int, float, float]] = []
    shift_records: list[dict[str, Any]] = []
    event_records: list[dict[str, Any]] = []

    for sh_info in shifts:
        sh_idx = int(sh_info["shift_idx"])
        abs_off = float((sh_idx - 1) * SHIFT_END_S)
        evs = sh_info["events"]
        lf = float(sh_info["load_factor"])
        seed = int(sh_info["seed"])
        spec = scale_spec(st["base_spec"], cfg["main_vph"], lf, evs[0]["t_0"], evs[0]["dur_s"], SHIFT_END_S)
        tmpdir = Path(tempfile.mkdtemp(prefix=f"v12l_{stratum}_{traj_id}_s{sh_idx}_{arm[:5]}_"))
        try:
            rou_p, trip_p, summ_p = tmpdir / "r.rou.xml", tmpdir / "t.xml", tmpdir / "s.xml"
            vehs = _gen_multi_demand(spec, st["byp"], st["trs"], seed, bf, evs, SHIFT_END_S)
            v8.write_routes_xml_v8(rou_p, spec, st["byp"], st["trs"], vehs)
            veh_meta = {vid: (dep, base_rid, sg) for dep, vid, _, base_rid, sg in vehs}
            dem_hash = hashlib.sha256(";".join(f"{dep:.2f},{vid},{rid}" for dep, vid, rid, _, _ in vehs).encode()).hexdigest()[:16]

            traci.start([
                sumo_bin, "-n", st["net_path"], "-r", str(rou_p),
                "--tripinfo-output", str(trip_p), "--tripinfo-output.write-unfinished", "true",
                "--summary-output", str(summ_p), "--step-length", "1.0",
                "--time-to-teleport", "-1", "--collision.action", "warn",
                "--seed", str(seed), "--no-warnings", "true", "--no-step-log", "true",
            ])
            ctrls = {
                tid: v8.FairNEMAControllerV8(tid, st["masks"][tid], spec["cycle_s"], spec["g_main"], spec["g_cross"], spec["yellow_s"], spec["allred_s"], spec["g_min"])
                for _, tid, _ in spec["tls_ordered"]
            }
            valid_e = set(traci.edge.getIDList())
            blk_e = spec["block_edge"]
            crit_es = [e for e in spec["crit_block_edges"] if e in valid_e]
            up_es = [e for e in spec["upstream_guard_edges"] if e in valid_e]
            cr_es = [e for e in spec["crit_cross_edges"] if e in valid_e]
            opp_es = [e for e in spec.get("opp_block_edges", []) if e in valid_e]
            entry_lanes = int(elan[crit_es[0]])
            all_lanes = list(spec["block_lanes"]); n_tot_l = len(all_lanes)
            orig_spds = {f"{blk_e}_{li}": float(traci.lane.getMaxSpeed(f"{blk_e}_{li}")) for li in all_lanes}
            v_ff = float(np.mean(list(orig_spds.values()))) if orig_spds else 13.89
            all_mon = set(crit_es) | set(up_es) | set(cr_es) | set(opp_es) | {blk_e}
            zone_tids = set(spec["tls_mp_edges"].keys())
            meter_list = list(spec["meter_tls"]); local_tid = spec["local_tls"]
            hold_sawh = int(cfg["hold_sawh_s"])

            acc = {k: 0.0 for k in ("blk_occ", "blk_spd", "blk_halt", "crit_occ", "crit_spd", "crit_halt", "up_occ", "up_spd", "opp_occ", "cross_occ")}
            acc_n = 0; s10: list[dict[str, float]] = []
            buf: deque[dict[str, float]] = deque(maxlen=11)
            active_det = None; hold_until = -1; cap_exits = 0
            ev_state: dict[int, dict[str, Any]] = {}
            ev_consec = [0] * N_EVENTS_PER_SHIFT
            ev_thit = [None] * N_EVENTS_PER_SHIFT
            ev_pushed = set()
            twin_queue: list[tuple[int, Path, int, dict, list, Any, int]] = []
            col = tel = 0

            for t in range(SHIFT_END_S):
                blk_n_now = 0
                for ev in evs:
                    if ev["t_0"] <= t < ev["t_0"] + ev["dur_s"]:
                        blk_n_now = max(blk_n_now, int(ev["n_blk"]))
                if any(t == ev["t_0"] or t == ev["t_0"] + ev["dur_s"] for ev in evs):
                    for li in all_lanes:
                        traci.lane.setMaxSpeed(f"{blk_e}_{li}", 0.001 if li < blk_n_now else orig_spds[f"{blk_e}_{li}"])

                ev_now = {e: float(traci.edge.getLastStepVehicleNumber(e)) for e in all_mon}
                _, _, up_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, up_es)
                _, _, crit_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, crit_es)
                _, _, blk_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, [blk_e])
                blk_spd = float(traci.edge.getLastStepMeanSpeed(blk_e))
                blk_halt = float(traci.edge.getLastStepHaltingNumber(blk_e))

                epm = measure_corridor_endpoints(traci, crit_es, elen, blk_e, entry_lanes)
                for si, ev in enumerate(evs):
                    hor = min(SHIFT_END_S - 1, ev["t_0"] + LABEL_HORIZON_S)
                    if ev["t_issue"] < t <= hor and ev_thit[si] is None:
                        if live_ep == "y_conn_25m" and epm["conn_hit"]:
                            ev_thit[si] = t
                        elif live_ep == "y_conn_sust5s":
                            ev_consec[si] = (ev_consec[si] + 1) if epm["conn_hit"] else 0
                            if ev_consec[si] >= 5:
                                ev_thit[si] = t
                    if si in ev_state and si not in ev_pushed:
                        m_pos = ev_thit[si] is not None
                        m_neg = t >= hor
                        if m_pos or m_neg:
                            y_obs = 1 if m_pos else 0
                            abs_av = abs_off + float(ev_thit[si] if m_pos else hor)
                            es = ev_state[si]
                            es["y_obs_sim"] = y_obs
                            es["abs_t_avail"] = abs_av
                            err = 0.0 if ((y_obs == 0 and es["in0"]) or (y_obs == 1 and es["in1"])) else 1.0
                            if arm == "Mondrian_Aug_Censored":
                                if not es["acted"]:
                                    heapq.heappush(fb_heap, (abs_av, y_obs, err, 1.0))
                            elif arm in ("Mondrian_Aug_IPW20", "Mondrian_Cap_IPW20"):
                                if not es["is_s1"]:
                                    heapq.heappush(fb_heap, (abs_av, y_obs, err, 1.0))
                                elif es["probed"]:
                                    heapq.heappush(fb_heap, (abs_av, y_obs, err, 1.0 / Q_PROBE_LOCKED))
                            ev_pushed.add(si)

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

                for si, ev in enumerate(evs):
                    if t == ev["t_issue"]:
                        abs_now = abs_off + float(t)
                        n_pop = 0
                        while fb_heap and fb_heap[0][0] <= abs_now:
                            _, yy, ee, ww = heapq.heappop(fb_heap)
                            if yy == 0:
                                a0 = float(np.clip(a0 + GAMMA_LOCKED * ww * (ALPHA_TARGET - ee), CLIP_LO, CLIP_HI))
                            else:
                                a1 = float(np.clip(a1 + GAMMA_LOCKED * ww * (ALPHA_TARGET - ee), CLIP_LO, CLIP_HI))
                            n_pop += 1
                        ff = r3.extract_causal_features_at_issue(s10, t_0=ev["t_0"], t_issue=ev["t_issue"], n_blk=ev["n_blk"], cycle_s=int(spec["cycle_s"]))
                        ff[0] = float(ev["n_blk"]) / float(n_tot_l)
                        p_hat = _pred_lr(lr_m, ff)
                        q_fn = conformal_quantile_standard_augmented if use_aug else conformal_quantile_capped
                        q0 = float(q_fn(s0_cal, a0))
                        q1 = float(q_fn(s1_cal, a1))
                        in0 = bool(p_hat <= q0)
                        in1 = bool((1.0 - p_hat) <= q1)
                        is_s1 = bool((not in0) and in1)
                        is_emp = bool((not in0) and (not in1))
                        is_amb = bool(in0 and in1)
                        probed = False
                        exp_b = None
                        if arm == "Baseline_Fixed":
                            act = False
                        elif arm == "Always_Meter":
                            act = True
                        elif arm == "PriorCal_Prob":
                            act = bool(p_hat > prior_thr)
                        elif arm == "ExAnte_NetBenefit":
                            act, exp_b = ex_ante_net_benefit_decision(p_hat, g_cal, c_cal)
                        elif arm == "Mondrian_Aug_Censored":
                            act = is_s1
                        elif arm in ("Mondrian_Aug_IPW20", "Mondrian_Cap_IPW20"):
                            if is_s1 and float(ev["probe_u"]) < Q_PROBE_LOCKED:
                                probed = True; act = False
                            else:
                                act = is_s1
                        else:
                            raise ValueError(arm)
                        if do_twins and is_s1:
                            sp_file = tmpdir / f"st_s{si}.xml"
                            traci.simulation.saveState(str(sp_file))
                            twin_queue.append((si, sp_file, t, copy.deepcopy(ctrls), list(copy.deepcopy(buf)), copy.deepcopy(active_det), hold_until))
                        ev_state[si] = {
                            "global_idx": ev["global_idx"], "shift_idx": sh_idx, "regime": sh_info["regime"],
                            "slot": si, "t_0": ev["t_0"], "dur_s": ev["dur_s"], "n_blk": ev["n_blk"],
                            "abs_t_issue": abs_now, "n_fb_popped": n_pop,
                            "a0_at_issue": round(a0, 5), "a1_at_issue": round(a1, 5),
                            "q0_at_issue": round(q0, 5), "q1_at_issue": round(q1, 5),
                            "p_hat": round(p_hat, 5),
                            "ex_ante_B_hat": round(exp_b, 4) if exp_b is not None else None,
                            "in0": in0, "in1": in1, "is_s1": is_s1, "is_empty": is_emp, "is_abstain_01": is_amb,
                            "probed": probed, "acted": act,
                            "y_obs_sim": None, "abs_t_avail": None,
                            "y_twin_a0_pi0": None, "y_twin_a1_pi0": None,
                            "twin_occ_a0_vehh": None, "twin_occ_a1_vehh": None,
                            "twin_direct_probe_cost_vehh": None,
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
                _apply_sawh_step(traci, spec, cfg, ctrls, zone_tids, meter_list, local_tid, obs, active_inc, in_hold, params, enable_meter=(arm != "Baseline_Fixed"))
                traci.simulationStep()
                col += int(traci.simulation.getCollidingVehiclesNumber())
                tel += int(traci.simulation.getStartingTeleportNumber())

            traci.close()
            metrics = r2.verify_and_reconcile_sumo_outputs(trip_p, summ_p, veh_meta, st["rff"], float(SHIFT_END_S), tel)
            max_g = max((ctrls[tid].max_link_cont_green for tid in zone_tids), default=0)
            sv = sum(c.safety_violations for c in ctrls.values())
            assert max_g <= cfg["max_g_s"], f"maxG violation: {max_g} > {cfg['max_g_s']}"

            # Run EXACT same-state pre-decision twin branches under identical --load-state semantics!
            for si, sp_file, t_iss, c_sn, b_sn, d_sn, h_sn in twin_queue:
                hor = min(SHIFT_END_S - 1, evs[si]["t_0"] + LABEL_HORIZON_S)
                tw0 = _run_twin_rollout(sumo_bin, st["net_path"], sp_file, rou_p, t_iss, hor, seed, evs, si, False, spec, cfg, elen, elan, c_sn, b_sn, d_sn, h_sn, orig_spds, v_ff, live_ep, params)
                tw1 = _run_twin_rollout(sumo_bin, st["net_path"], sp_file, rou_p, t_iss, hor, seed, evs, si, True, spec, cfg, elen, elan, c_sn, b_sn, d_sn, h_sn, orig_spds, v_ff, live_ep, params)
                es = ev_state[si]
                es["y_twin_a0_pi0"] = int(tw0["y_twin"])
                es["y_twin_a1_pi0"] = int(tw1["y_twin"])
                es["twin_occ_a0_vehh"] = tw0["occ_vehh"]
                es["twin_occ_a1_vehh"] = tw1["occ_vehh"]
                # Positive = withholding metering (probing A=0 vs A=1) adds vehicle-hours inside [t_issue, hor]!
                es["twin_direct_probe_cost_vehh"] = round(tw0["occ_vehh"] - tw1["occ_vehh"], 5)

            # For non-eligible events (is_s1==False), realized action IS A_i=0!
            for si in range(N_EVENTS_PER_SHIFT):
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


def analyze_live_v12(res_dir: Path, bundle_path: Path, out_json: Path) -> dict[str, Any]:
    bnd_all = json.loads(bundle_path.read_text(encoding="utf-8"))
    eligible = list(bnd_all["eligible_strata_list"])
    seen_sh: dict[tuple, dict] = {}
    seen_ev: dict[tuple, dict] = {}
    raw_sh = dup_sh = raw_ev = dup_ev = tel = col = sv = 0
    all_xml = True
    dh_map: dict[tuple, set[str]] = defaultdict(set)

    shard_files = sorted(res_dir.glob("*.json"))
    for fp in shard_files:
        d = json.loads(fp.read_text(encoding="utf-8"))
        st_n, tid = str(d["stratum"]), int(d["traj_id"])
        for ao in d["arm_results"]:
            arm = str(ao["arm"])
            for r in ao["shifts"]:
                raw_sh += 1; tel += int(r["teleports"]); col += int(r["collisions"]); sv += int(r["safety_violations"])
                all_xml = all_xml and bool(r["summary_xml_verified"])
                sk = (st_n, tid, int(r["shift_idx"]), arm)
                if sk in seen_sh:
                    dup_sh += 1
                else:
                    seen_sh[sk] = r
                dh_map[(st_n, tid, int(r["shift_idx"]))].add(r["demand_hash"])
            for er in ao["events"]:
                raw_ev += 1
                ek = (st_n, tid, int(er["global_idx"]), arm)
                if ek in seen_ev:
                    dup_ev += 1
                else:
                    seen_ev[ek] = er

    n_ev_traj = N_SHIFTS_PER_TRAJ * N_EVENTS_PER_SHIFT
    exp_sh = {(st, t, s, arm) for st in eligible for t in range(1, N_TRAJ_LOCKED + 1) for s in range(1, N_SHIFTS_PER_TRAJ + 1) for arm in LIVE_ARMS}
    exp_ev = {(st, t, g, arm) for st in eligible for t in range(1, N_TRAJ_LOCKED + 1) for g in range(n_ev_traj) for arm in LIVE_ARMS}
    dh_mis = sum(1 for v in dh_map.values() if len(v) != 1)
    assert dup_sh == 0 and dup_ev == 0 and set(seen_sh) == exp_sh and set(seen_ev) == exp_ev and dh_mis == 0, (
        f"V12-C1b identity error: sh={len(seen_sh)}/{len(exp_sh)} dup_sh={dup_sh} ev={len(seen_ev)}/{len(exp_ev)} dup_ev={dup_ev} dh={dh_mis}"
    )

    strata_out: dict[str, Any] = {}
    for st in eligible:
        sb = bnd_all["strata"][st]
        base_y = {(t, g): int(seen_ev[(st, t, g, "Baseline_Fixed")]["y_obs_sim"]) for t in range(1, N_TRAJ_LOCKED + 1) for g in range(n_ev_traj)}
        base_traj_all = np.array([np.mean([seen_sh[(st, t, s, "Baseline_Fixed")]["common_od_delay_vehh"] for s in range(1, N_SHIFTS_PER_TRAJ + 1)]) for t in range(1, N_TRAJ_LOCKED + 1)])
        base_traj_nom = np.array([np.mean([seen_sh[(st, t, s, "Baseline_Fixed")]["common_od_delay_vehh"] for s in range(1, 3)]) for t in range(1, N_TRAJ_LOCKED + 1)])
        base_traj_srg = np.array([np.mean([seen_sh[(st, t, s, "Baseline_Fixed")]["common_od_delay_vehh"] for s in range(3, 5)]) for t in range(1, N_TRAJ_LOCKED + 1)])

        cls_keys = sorted(seen_sh[(st, 1, 1, "Baseline_Fixed")]["class_delay_vehh"].keys())
        cls_keys = [c for c in cls_keys if any(seen_sh[(st, t, s, "Baseline_Fixed")]["class_delay_vehh"].get(c, 0.0) > 0 for t in range(1, N_TRAJ_LOCKED + 1) for s in range(1, N_SHIFTS_PER_TRAJ + 1))]

        arm_trajs: dict[str, np.ndarray] = {"Baseline_Fixed": base_traj_all}
        arms_o: dict[str, Any] = {}
        for arm in LIVE_ARMS[1:]:
            at_all = np.array([np.mean([seen_sh[(st, t, s, arm)]["common_od_delay_vehh"] for s in range(1, N_SHIFTS_PER_TRAJ + 1)]) for t in range(1, N_TRAJ_LOCKED + 1)])
            at_nom = np.array([np.mean([seen_sh[(st, t, s, arm)]["common_od_delay_vehh"] for s in range(1, 3)]) for t in range(1, N_TRAJ_LOCKED + 1)])
            at_srg = np.array([np.mean([seen_sh[(st, t, s, arm)]["common_od_delay_vehh"] for s in range(3, 5)]) for t in range(1, N_TRAJ_LOCKED + 1)])
            arm_trajs[arm] = at_all

            evs_all = [seen_ev[(st, t, g, arm)] for t in range(1, N_TRAJ_LOCKED + 1) for g in range(n_ev_traj)]
            yb_arr = np.array([base_y[(t, g)] for t in range(1, N_TRAJ_LOCKED + 1) for g in range(n_ev_traj)], dtype=int)
            # Same-state no-action counterfactual label Y_i(H_i, 0; pi_0): twin when is_s1==True, realized y_obs_sim when is_s1==False!
            has_twin = arm in ("Mondrian_Aug_IPW20", "Mondrian_Cap_IPW20")
            yh_arr = np.array([int(e["y_twin_a0_pi0"]) if (has_twin and e["y_twin_a0_pi0"] is not None) else int(e["y_obs_sim"]) for e in evs_all], dtype=int)
            is_s1 = np.array([bool(e["is_s1"]) for e in evs_all])
            acted = np.array([bool(e["acted"]) for e in evs_all])
            probed = np.array([bool(e["probed"]) for e in evs_all])
            is_emp = np.array([bool(e["is_empty"]) for e in evs_all])
            is_amb = np.array([bool(e["is_abstain_01"]) for e in evs_all])
            cov_b = np.array([(yb_arr[i] == 0 and evs_all[i]["in0"]) or (yb_arr[i] == 1 and evs_all[i]["in1"]) for i in range(len(evs_all))], dtype=float)
            cov_h = np.array([(yh_arr[i] == 0 and evs_all[i]["in0"]) or (yh_arr[i] == 1 and evs_all[i]["in1"]) for i in range(len(evs_all))], dtype=float)
            srg_m = np.array([e["regime"] == "surge_15pct" for e in evs_all])

            # Direct probe cost vs total delay diff (F05!)
            twin_probe_costs = [float(e["twin_direct_probe_cost_vehh"]) for e in evs_all if e["probed"] and e["twin_direct_probe_cost_vehh"] is not None]
            twin_all_s1_costs = [float(e["twin_direct_probe_cost_vehh"]) for e in evs_all if e["is_s1"] and e["twin_direct_probe_cost_vehh"] is not None]
            # Three-way label concordance on probed events (where y_obs_sim, y_twin_a0_pi0, and base_y are ALL observed for A_i=0!)
            n_pr = int(probed.sum())
            pr_dis_obs_vs_twin = sum(1 for e in evs_all if e["probed"] and e["y_twin_a0_pi0"] is not None and int(e["y_obs_sim"]) != int(e["y_twin_a0_pi0"]))
            pr_dis_twin_vs_base = sum(1 for i, e in enumerate(evs_all) if e["probed"] and e["y_twin_a0_pi0"] is not None and int(e["y_twin_a0_pi0"]) != int(yb_arr[i]))
            s1_dis_twin_vs_base = sum(1 for i, e in enumerate(evs_all) if e["is_s1"] and e["y_twin_a0_pi0"] is not None and int(e["y_twin_a0_pi0"]) != int(yb_arr[i]))
            unmet_dis_obs_vs_base = sum(1 for i, e in enumerate(evs_all) if (not e["acted"]) and int(e["y_obs_sim"]) != int(yb_arr[i]))
            n_unmet = int((~acted).sum())
            # Also per-trajectory coverage SD for n=20 independent histories!
            traj_neg_cov_h = []
            traj_neg_cov_b = []
            for t in range(1, N_TRAJ_LOCKED + 1):
                i0, i1 = (t - 1) * n_ev_traj, t * n_ev_traj
                mh = yh_arr[i0:i1] == 0
                mb = yb_arr[i0:i1] == 0
                if np.any(mh):
                    traj_neg_cov_h.append(float(np.mean(cov_h[i0:i1][mh])))
                if np.any(mb):
                    traj_neg_cov_b.append(float(np.mean(cov_b[i0:i1][mb])))

            db_t = {c: np.array([np.mean([seen_sh[(st, t, s, arm)]["class_delay_vehh"].get(c, 0.0) - seen_sh[(st, t, s, "Baseline_Fixed")]["class_delay_vehh"].get(c, 0.0) for s in range(1, N_SHIFTS_PER_TRAJ + 1)]) for t in range(1, N_TRAJ_LOCKED + 1)]) for c in cls_keys}
            bb_t = {c: np.array([np.mean([seen_sh[(st, t, s, "Baseline_Fixed")]["class_delay_vehh"].get(c, 0.0) for s in range(1, N_SHIFTS_PER_TRAJ + 1)]) for t in range(1, N_TRAJ_LOCKED + 1)]) for c in cls_keys}
            eq_20 = b1mod.simultaneous_class_stats(db_t, bb_t, n_boot=10000, seed=20261288) if cls_keys else None

            arms_o[arm] = {
                "traj_n20_all": b1_12.trajectory_paired_stats(at_all, base_traj_all, n_boot=10000, seed=20261285),
                "traj_n20_nom": b1_12.trajectory_paired_stats(at_nom, base_traj_nom, n_boot=10000, seed=20261286),
                "traj_n20_surge": b1_12.trajectory_paired_stats(at_srg, base_traj_srg, n_boot=10000, seed=20261287),
                "n_events": len(evs_all),
                "n_alert_s1": int(is_s1.sum()), "alert_s1_rate": round(float(is_s1.mean()), 4),
                "n_actually_acted": int(acted.sum()), "actual_action_rate": round(float(acted.mean()), 4),
                "n_probed_live": n_pr,
                "frac_empty": round(float(is_emp.mean()), 4),
                "frac_abstain_01": round(float(is_amb.mean()), 4),
                "safety_cap_exits_total": int(sum(seen_sh[(st, t, s, arm)]["safety_cap_exits"] for t in range(1, N_TRAJ_LOCKED + 1) for s in range(1, N_SHIFTS_PER_TRAJ + 1))),
                "cov_vs_all_baseline_Y0bar": {
                    "marginal": round(float(cov_b.mean()), 4),
                    "pos_all": round(float(cov_b[yb_arr == 1].mean()), 4) if np.any(yb_arr == 1) else None,
                    "pos_surge": round(float(cov_b[(yb_arr == 1) & srg_m].mean()), 4) if np.any((yb_arr == 1) & srg_m) else None,
                    "neg_all": round(float(cov_b[yb_arr == 0].mean()), 4) if np.any(yb_arr == 0) else None,
                    "neg_traj_mean": round(float(np.mean(traj_neg_cov_b)), 4) if traj_neg_cov_b else None,
                    "neg_traj_p05_p95": [round(float(np.quantile(traj_neg_cov_b, 0.05)), 4), round(float(np.quantile(traj_neg_cov_b, 0.95)), 4)] if len(traj_neg_cov_b) >= 2 else None,
                    "ppv_acted": round(float(yb_arr[acted].mean()), 4) if acted.any() else None,
                },
                "cov_vs_same_state_twin_Y_H_0": {
                    "exact_for_all_events": has_twin,
                    "marginal": round(float(cov_h.mean()), 4) if has_twin else None,
                    "pos_all": round(float(cov_h[yh_arr == 1].mean()), 4) if (has_twin and np.any(yh_arr == 1)) else None,
                    "pos_surge": round(float(cov_h[(yh_arr == 1) & srg_m].mean()), 4) if (has_twin and np.any((yh_arr == 1) & srg_m)) else None,
                    "neg_all": round(float(cov_h[yh_arr == 0].mean()), 4) if (has_twin and np.any(yh_arr == 0)) else None,
                    "neg_traj_mean": round(float(np.mean(traj_neg_cov_h)), 4) if (has_twin and traj_neg_cov_h) else None,
                    "neg_traj_p05_p95": [round(float(np.quantile(traj_neg_cov_h, 0.05)), 4), round(float(np.quantile(traj_neg_cov_h, 0.95)), 4)] if (has_twin and len(traj_neg_cov_h) >= 2) else None,
                    "ppv_acted": round(float(yh_arr[acted].mean()), 4) if (has_twin and acted.any()) else None,
                    "unmetered_disagree_obs_vs_base": [unmet_dis_obs_vs_base, n_unmet],
                    "probed_disagree_obs_vs_twin_pi0": [pr_dis_obs_vs_twin, n_pr] if has_twin else None,
                    "probed_disagree_twin_vs_base": [pr_dis_twin_vs_base, n_pr] if has_twin else None,
                    "all_s1_disagree_twin_vs_base": [s1_dis_twin_vs_base, int(is_s1.sum())] if has_twin else None,
                },
                "twin_direct_probe_cost": {
                    "n_probed_twins": len(twin_probe_costs),
                    "total_direct_probe_cost_vehh_over_80shifts": round(float(np.sum(twin_probe_costs)), 3) if has_twin else None,
                    "direct_probe_cost_per_shift_vehh": round(float(np.sum(twin_probe_costs)) / (N_TRAJ_LOCKED * N_SHIFTS_PER_TRAJ), 3) if has_twin else None,
                    "mean_direct_cost_per_probed_event_vehh": round(float(np.mean(twin_probe_costs)), 3) if twin_probe_costs else None,
                    "mean_direct_effect_per_s1_event_vehh": round(float(np.mean(twin_all_s1_costs)), 3) if twin_all_s1_costs else None,
                },
                "simultaneous_movement_equity_n20": eq_20,
            }

        pairs = [
            ("Always_Meter", "ExAnte_NetBenefit"),
            ("Always_Meter", "Mondrian_Aug_IPW20"),
            ("Always_Meter", "Mondrian_Cap_IPW20"),
            ("Always_Meter", "PriorCal_Prob"),
            ("ExAnte_NetBenefit", "Mondrian_Aug_IPW20"),
            ("ExAnte_NetBenefit", "PriorCal_Prob"),
            ("Mondrian_Aug_IPW20", "Mondrian_Aug_Censored"),
            ("Mondrian_Aug_IPW20", "Mondrian_Cap_IPW20"),
            ("Mondrian_Cap_IPW20", "Mondrian_Aug_Censored"),
        ]
        direct_pairs = {f"{a1}__minus__{a2}": b1_12.trajectory_paired_stats(arm_trajs[a1], arm_trajs[a2], n_boot=10000, seed=20261289) for a1, a2 in pairs}
        # Probe cost decomposition: total (Aug_IPW20 - Aug_Censored) per shift = direct twin probe cost + downstream policy divergence!
        tot_gap_aug = direct_pairs["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]["diff_mean"]
        dir_aug = arms_o["Mondrian_Aug_IPW20"]["twin_direct_probe_cost"]["direct_probe_cost_per_shift_vehh"] or 0.0
        strata_out[st] = {
            "city_tag": sb["city_tag"], "bypass_frac": sb["bypass_frac"],
            "live_endpoint": sb["endpoint"],
            "cal_n0": sb["cal_n0"], "cal_n1": sb["cal_n1"],
            "init_q0_aug": sb["init_q0_aug"], "init_q0_cap": sb["init_q0_cap"],
            "G_cal_saved_vehh": sb["G_cal_saved_vehh"], "C_cal_added_vehh": sb["C_cal_added_vehh"],
            "ex_ante_regime": sb["ex_ante_regime"],
            "base_prev_all": round(float(np.mean(list(base_y.values()))), 4),
            "base_prev_nom": round(float(np.mean([base_y[(t, g)] for t in range(1, N_TRAJ_LOCKED + 1) for g in range(8)])), 4),
            "base_prev_surge": round(float(np.mean([base_y[(t, g)] for t in range(1, N_TRAJ_LOCKED + 1) for g in range(8, 16)])), 4),
            "probe_cost_decomp_aug_vehh_per_shift": {
                "total_policy_diff_ipw20_minus_censored": round(tot_gap_aug, 3),
                "direct_in_window_twin_probe_cost": round(dir_aug, 3),
                "residual_downstream_and_tail_divergence": round(tot_gap_aug - dir_aug, 3),
            },
            "arms": arms_o,
            "direct_paired_arm_contrasts_n20": direct_pairs,
        }

    out = {
        "stage": "v12_c1b_decisive_causal_bifurcation",
        "pre_registered_plan": "docs/first_paper_v12_decisive_causal_closure_plan_2026-12-07.md",
        "parameters_locked": {
            "n_traj_per_stratum": N_TRAJ_LOCKED, "shifts_per_traj": N_SHIFTS_PER_TRAJ,
            "shift_end_s": SHIFT_END_S, "events_per_shift": N_EVENTS_PER_SHIFT,
            "event_spacing_s": EVENT_SPACING_S, "label_horizon_s": LABEL_HORIZON_S,
            "alpha": ALPHA_TARGET, "gamma": GAMMA_LOCKED, "clip": [CLIP_LO, CLIP_HI],
            "q_probe": Q_PROBE_LOCKED,
        },
        "continuity_statement": "Traffic and signal states carry over among the 4 blockages inside each 90-min shift; across the 4 shifts only calibration state (alpha_0, alpha_1, feedback queue) persists while traffic is reinitialized.",
        "shard_files_read": len(shard_files),
        "total_shift_runs": raw_sh, "unique_shift_keys": len(seen_sh), "dup_shifts": dup_sh,
        "total_event_records": raw_ev, "unique_event_keys": len(seen_ev), "dup_events": dup_ev,
        "exogenous_disruption_slots": len(eligible) * N_TRAJ_LOCKED * n_ev_traj,
        "demand_hash_mismatches": dh_mis,
        "teleports_total": tel, "collisions_total": col, "safety_violations_total": sv,
        "all_summary_xml_verified": all_xml,
        "c1a_summary_ref": bnd_all["cities"],
        "strata": strata_out,
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"V12-C1b OK | shifts={raw_sh} ev={raw_ev} dup={dup_sh}/{dup_ev} tel={tel} col={col} sv={sv}")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", required=True, choices=["c1a_shard", "fit_c1a", "live_traj", "analyze_live"])
    ap.add_argument("--stage-dir", type=Path, default=STAGE_DEFAULT)
    ap.add_argument("--city", type=str)
    ap.add_argument("--bypass-frac", type=float, default=0.0)
    ap.add_argument("--mode-arm", choices=["base", "meter"], default="base")
    ap.add_argument("--id-range", type=str)
    ap.add_argument("--stratum", type=str)
    ap.add_argument("--traj-id", type=int)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--res-dir", type=Path)
    ap.add_argument("--bundle-json", type=Path)
    ap.add_argument("--out-json", type=Path, required=True)
    args = ap.parse_args()

    t0 = time.time()
    if args.mode == "c1a_shard":
        i0, i1 = (int(x) for x in args.id_range.split("-"))
        st = _prepare_static(args.stage_dir, args.city)
        cat = [r for r in build_c1a_catalog(args.city) if i0 <= r["inc_id"] <= i1]
        jobs = [{"city_tag": args.city, "bypass_frac": args.bypass_frac, "mode_arm": args.mode_arm, "event": ev, "static": st} for ev in cat]
        recs = []
        with ProcessPoolExecutor(max_workers=args.workers) as ex:
            for r in ex.map(run_one_c1a, jobs):
                recs.append(r)
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(json.dumps({"city": args.city, "bypass_frac": args.bypass_frac, "mode_arm": args.mode_arm, "id_range": args.id_range, "elapsed_s": round(time.time() - t0, 2), "records": recs}), encoding="utf-8")
        print(f"c1a_shard {args.city} b={args.bypass_frac} {args.mode_arm} {args.id_range}: {len(recs)} runs in {time.time()-t0:.1f}s")
    elif args.mode == "fit_c1a":
        fit_and_check_eligibility(args.res_dir, args.out_json)
    elif args.mode == "live_traj":
        bnd_all = json.loads(args.bundle_json.read_text(encoding="utf-8"))
        sb = bnd_all["strata"][args.stratum]
        assert sb["eligible_for_c1b"], f"{args.stratum} not eligible under pre-registered stopping rule!"
        ct = sb["city_tag"]
        st = _prepare_static(args.stage_dir, ct)
        shifts = build_traj_shifts(args.stratum, args.traj_id)
        tasks = [(args.stratum, args.traj_id, arm, shifts, st, sb) for arm in LIVE_ARMS]
        arm_results = []
        with ProcessPoolExecutor(max_workers=min(args.workers, len(tasks))) as ex:
            futs = [ex.submit(run_one_live_arm, tp) for tp in tasks]
            for fu in as_completed(futs):
                arm_results.append(fu.result())
        arm_order = {nm: i for i, nm in enumerate(LIVE_ARMS)}
        arm_results.sort(key=lambda x: arm_order[x["arm"]])
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(json.dumps({"stratum": args.stratum, "traj_id": args.traj_id, "elapsed_s": round(time.time() - t0, 2), "arm_results": arm_results}), encoding="utf-8")
        print(f"live_traj {args.stratum} t{args.traj_id} done in {time.time()-t0:.1f}s")
    elif args.mode == "analyze_live":
        analyze_live_v12(args.res_dir, args.bundle_json, args.out_json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

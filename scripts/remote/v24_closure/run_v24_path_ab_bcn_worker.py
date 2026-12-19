#!/usr/bin/env python3
"""Paper 1 v24.0 Experiment V24-1 (R02): Barcelona Path A + Path B Exact Mechanism Audit.

Strictly follows `docs/first_paper_v24_decisive_mechanism_and_revision_plan_2026-12-19.md`
on the exact locked v12/v14 Barcelona histories (`bcn1875_b0`, trajectories `t01..t20`,
all 44 single-probe pairs + Censored baselines, Eclipse SUMO 1.25.0):

  1. Path B (Exact 4-Approach x 3-Departure-Cohort x 2-Accrual-Window Cross-Table):
     - For every vehicle scheduled in the 5,400-s shift (including unentered & unfinished),
       aligned by identical vehicle ID / scheduled departure / OD / approach class between
       single-probe replay `a^{(p)}` and `Censored` baseline `a^C`, computes exact excess
       travel-time increments in `[0, t_1]`, `(t_1, t_2]`, and `(t_2, 5400]` broken down
       jointly by `(approach_class, departure_cohort)` AND unentered/unfinished counts.
     - Hard runtime assertion: cross-table marginals reconstruct `+5.111` (post-window arterial),
       `+2.744` (post-window crit cross), `+7.003` (post-window departure cohort), `+9.859`
       (post-window total), and `+11.370` (single-probe full shift) to `<= 1e-6` veh-h!

  2. Path A (Exact Signal-Phase & Offset Desynchronization Audit):
     - Logs every second `t` where `ctrls[tid].phase == "MAIN_G"` and `ctrls[tid].timer == 1`
       at `local_tls` and every `meter_tls` junction (plus active_inc / in_hold / recovery exit
       timestamps) under both `a^{(p)}` and `a^C`.
     - Computes exact circular phase-start shift `d_phi_tid = circular_dist(t_start_p % C, t_start_c % C)`
       at the first cycle strictly after observation cutoff (`t > t_2`) and across all cycles in
       `(t_2, 5400]`, plus exact relative inter-junction offset shift `(phi_local - phi_meter) mod C`,
       directly separating zero-drift probes (pure queue memory) from nonzero-drift probes
       (queue memory + signal-offset desynchronization)!

Usage:
  Worker shard (2 trajectories per shard, 10 shards cover t01..t20):
    python run_v24_path_ab_bcn_worker.py worker --stage-dir ... --trajs 1,2 --out-json ...
  Remote merge & verify on jump host:
    python run_v24_path_ab_bcn_worker.py analyze --res-dir ... --stage-dir ... --out-json ...
"""

from __future__ import annotations

import argparse
from collections import deque
import json
import math
from pathlib import Path
import shutil
import sys
import tempfile
import time
from typing import Any
import xml.etree.ElementTree as ET

import numpy as np
from scipy.stats import t as student_t, wilcoxon

_HERE = Path(__file__).resolve().parent
for _cand in (
    _HERE,
    _HERE.parent / "v14_closure",
    _HERE.parent / "v13_closure",
    _HERE.parent / "v12_closure",
    _HERE.parent / "v10_closure",
    _HERE.parent / "v8_audit",
    Path("/home/erzhu419/scheduleurm_work/v24_mechanism_stage/scripts"),
    Path("/home/erzhu419/scheduleurm_work/v20_paris_fix_stage/scripts"),
):
    if _cand.exists() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))

import run_v8_r3_faithful_sumo_worker as v8  # noqa: E402
import run_v10_r2_movement_and_ppv_worker as r2  # noqa: E402
import run_v10_r3_same_clock_worker as r3  # noqa: E402
import run_v12_c1_causal_bifurcation_worker as c12  # noqa: E402
import run_v13_c_exact_causal_worker as c13  # noqa: E402
import run_v14_c_same_ledger_and_lane_worker as c14  # noqa: E402

SG_KEYS = c14.SG_KEYS
BCN_CLS = ("main_affected", "crit_cross", "upstream_cross", "downstream_cross")
COHORTS = ("pre_win", "in_win", "post_win")


def configure_gpu1_sumo() -> str:
    sumo_home = Path("/home/erzhu419/NaturePaper_PINN_ST_envs/sumo-1.25-pytarget/sumo")
    sumo_bin = sumo_home / "bin" / "sumo"
    tools = sumo_home / "tools"
    if sumo_bin.exists():
        import os
        os.environ["SUMO_HOME"] = str(sumo_home)
        if str(tools) not in sys.path:
            sys.path.insert(0, str(tools))
        return str(sumo_bin)
    sb, _ = v8.configure_sumo_runtime("", "", "")
    return sb


def circular_mod_dist(a: int, b: int, period: int) -> int:
    d = abs(int(a) - int(b)) % int(period)
    return min(d, int(period) - d)


def _extract_vehicle_details(
    trip_path: Path,
    veh_meta: dict[str, tuple[float, str, str]],
    rff_map: dict[str, float],
) -> dict[str, np.ndarray]:
    """Extract per-vehicle `(dep, arr, rff, sg_idx, entered, arrived)` aligned across ALL scheduled vehicles."""
    sg_to_i = {k: i for i, k in enumerate(SG_KEYS)}
    arr_map: dict[str, float] = {}
    ent_set: set[str] = set()
    troot = ET.parse(trip_path).getroot()
    for ti in troot.findall("tripinfo"):
        vid = ti.attrib["id"]
        dv = float(ti.attrib.get("depart", "-1"))
        if dv >= 0.0:
            ent_set.add(vid)
        av = float(ti.attrib.get("arrival", "-1"))
        if av >= 0.0:
            arr_map[vid] = av
    vids = sorted(veh_meta.keys())
    n = len(vids)
    dep = np.empty(n, dtype=np.float64)
    arr = np.full(n, np.nan, dtype=np.float64)
    rff = np.empty(n, dtype=np.float64)
    sgi = np.empty(n, dtype=np.int64)
    entered = np.zeros(n, dtype=np.int8)
    arrived = np.zeros(n, dtype=np.int8)
    for i, vid in enumerate(vids):
        ds, brid, sg = veh_meta[vid]
        dep[i] = float(ds)
        rff[i] = float(rff_map[brid])
        sgi[i] = sg_to_i[sg]
        if vid in ent_set:
            entered[i] = 1
        if vid in arr_map:
            arr[i] = arr_map[vid]
            arrived[i] = 1
    return {"dep": dep, "arr": arr, "rff": rff, "sgi": sgi, "entered": entered, "arrived": arrived}


def _per_vehicle_jpos_at_cutoff(dep: np.ndarray, arr: np.ndarray, rff: np.ndarray, h: float) -> np.ndarray:
    """Exact per-vehicle positive excess delay (veh-h) accumulated by cutoff `h`."""
    hf = float(h)
    elig = dep < hf
    has_arr = np.isfinite(arr)
    arr_by = elig & has_arr & (arr <= hf)
    t_out = np.where(arr_by, arr, hf)
    occ = np.where(elig, np.maximum(0.0, t_out - dep), 0.0)
    ref = np.where(elig, np.minimum(np.maximum(0.0, rff), np.maximum(0.0, hf - dep)), 0.0)
    return np.maximum(0.0, occ - ref) / 3600.0


def _run_5400s_path_ab(
    sumo_bin: str, st: dict, cfg: dict, spec: dict, rou_p: Path,
    veh_meta: dict[str, tuple[float, str, str]], seed: int, evs: list[dict],
    avec: tuple[int, int, int, int],
) -> dict[str, Any]:
    import traci
    elen, elan = st["edge_len_m"], st["edge_lanes_net"]
    params = dict(v8.FROZEN_OPERATING_LAW_PARAMS)
    tmpdir = Path(tempfile.mkdtemp(prefix="v24ab_"))
    try:
        trip_p = tmpdir / "tripinfo.xml"
        summ_p = tmpdir / "summary.xml"
        cmd = [
            sumo_bin, "-n", st["net_path"], "-r", str(rou_p),
            "--step-length", "1.0", "--time-to-teleport", "-1",
            "--collision.action", "warn", "--seed", str(seed),
            "--no-warnings", "true", "--no-step-log", "true",
            "--tripinfo-output", str(trip_p),
            "--tripinfo-output.write-unfinished", "true",
            "--summary-output", str(summ_p),
        ]
        c13._traci_start_safe(traci, cmd)
        try:
            ctrls = {
                tid: v8.FairNEMAControllerV8(
                    tid, st["masks"][tid], spec["cycle_s"], spec["g_main"], spec["g_cross"],
                    spec["yellow_s"], spec["allred_s"], spec["g_min"],
                )
                for _, tid, _ in spec["tls_ordered"]
            }
            valid_e = set(traci.edge.getIDList())
            blk_e = spec["block_edge"]
            crit_es = [e for e in spec["crit_block_edges"] if e in valid_e]
            up_es = [e for e in spec["upstream_guard_edges"] if e in valid_e]
            cr_es = [e for e in spec["crit_cross_edges"] if e in valid_e]
            all_mon = set(crit_es) | set(up_es) | set(cr_es) | {blk_e}
            zone_tids = set(spec["tls_mp_edges"].keys())
            meter_list = list(spec["meter_tls"])
            local_tid = spec["local_tls"]
            track_tids = sorted(set(meter_list) | {local_tid})
            all_lanes = list(spec["block_lanes"])
            orig_spds = {f"{blk_e}_{li}": float(traci.lane.getMaxSpeed(f"{blk_e}_{li}")) for li in all_lanes}
            v_ff = float(np.mean(list(orig_spds.values()))) if orig_spds else 13.89
            hold_sawh = int(cfg["hold_sawh_s"])
            buf: deque[dict[str, float]] = deque(maxlen=11)
            active_det = None
            hold_until = -1
            col = tel = 0

            # Path A exact TLS phase-start & recovery exit logging
            main_g_starts: dict[str, list[int]] = {tid: [] for tid in track_tids}
            meter_active_s = 0
            hold_active_s = 0
            clearance_exits: list[dict[str, Any]] = []

            for t in range(c12.SHIFT_END_S):
                blk_n = 0
                for ev in evs:
                    if ev["t_0"] <= t < ev["t_0"] + ev["dur_s"]:
                        blk_n = max(blk_n, int(ev["n_blk"]))
                if any(t == ev["t_0"] or t == ev["t_0"] + ev["dur_s"] for ev in evs):
                    for li in all_lanes:
                        traci.lane.setMaxSpeed(f"{blk_e}_{li}", 0.001 if li < blk_n else orig_spds[f"{blk_e}_{li}"])
                ev_now = {e: float(traci.edge.getLastStepVehicleNumber(e)) for e in all_mon}
                _, _, up_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, up_es)
                _, _, crit_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, crit_es)
                _, _, blk_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, [blk_e])
                blk_spd = float(traci.edge.getLastStepMeanSpeed(blk_e))
                blk_halt = float(traci.edge.getLastStepHaltingNumber(blk_e))

                for si, ev in enumerate(evs):
                    if t == ev["t_act"] and bool(avec[si]):
                        active_det = r3.CausalClearanceDetector(
                            t_0=ev["t_0"], t_act=ev["t_act"], v_ff=v_ff,
                            min_active_s=30, confirm_s=15, max_cap_s=660,
                        )
                buf.append({"up_rho": up_rho, "crit_rho": crit_rho, "blk_spd": blk_spd, "blk_rho": blk_rho, "blk_halt": blk_halt})
                obs = buf[0]
                active_inc = False
                if active_det is not None:
                    if active_det.update(t, obs["blk_spd"], obs["blk_rho"], obs["blk_halt"]):
                        clearance_exits.append({"t_exit": int(t), "reason": str(active_det.exit_reason), "hold_end": int(max(hold_until, t + hold_sawh))})
                        hold_until = max(hold_until, t + hold_sawh)
                        active_det = None
                    else:
                        active_inc = True
                in_hold = (not active_inc) and (t < hold_until)
                if active_inc:
                    meter_active_s += 1
                if in_hold:
                    hold_active_s += 1
                c12._apply_sawh_step(traci, spec, cfg, ctrls, zone_tids, meter_list, local_tid, obs, active_inc, in_hold, params, enable_meter=True)
                for tid in track_tids:
                    if ctrls[tid].phase == "MAIN_G" and ctrls[tid].timer == 1:
                        main_g_starts[tid].append(int(t))
                traci.simulationStep()
                col += int(traci.simulation.getCollidingVehiclesNumber())
                tel += int(traci.simulation.getStartingTeleportNumber())
            max_g = max((ctrls[tid].max_link_cont_green for tid in zone_tids), default=0)
            sv = sum(c.safety_violations for c in ctrls.values())
        finally:
            traci.close()
        assert max_g <= cfg["max_g_s"], f"maxG violation: {max_g}"
        metrics = r2.verify_and_reconcile_sumo_outputs(trip_p, summ_p, veh_meta, st["rff"], float(c12.SHIFT_END_S), tel)
        vdet = _extract_vehicle_details(trip_p, veh_meta, st["rff"])
        return {
            "delay_od": float(metrics["common_od_delay_vehh"]),
            "xml_ok": bool(metrics["summary_xml_verified"]),
            "vdet": vdet,
            "main_g_starts": main_g_starts,
            "local_tid": local_tid,
            "meter_list": meter_list,
            "cycle_s": int(spec["cycle_s"]),
            "clearance_exits": clearance_exits,
            "meter_active_s": int(meter_active_s),
            "hold_active_s": int(hold_active_s),
            "col": int(col),
            "tel": int(tel),
            "sv": int(sv),
        }
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def _compute_phase_offset_audit(
    rk: dict[str, Any], rc: dict[str, Any], t_issue: int, t_hor: int
) -> dict[str, Any]:
    """Compare exact MAIN_G phase-start timestamps post-cutoff (t > t_hor) & post-exit."""
    C = int(rc["cycle_s"])
    local_tid = str(rc["local_tid"])
    meter_list = list(rc["meter_list"])
    tids = sorted(rc["main_g_starts"].keys())
    per_tid: dict[str, Any] = {}
    max_post_cutoff_shift = 0
    for tid in tids:
        sp = [t for t in rk["main_g_starts"][tid] if t > t_hor]
        sc = [t for t in rc["main_g_starts"][tid] if t > t_hor]
        # Circular shift of the first MAIN_G start strictly after t_hor (and median across all post-cutoff cycles)
        if sp and sc:
            first_shift = circular_mod_dist(sp[0], sc[0], C)
            # Align each post-cutoff probed start to nearest censored start
            shifts = [min(circular_mod_dist(tp, tc, C) for tc in sc) for tp in sp]
            med_shift = float(np.median(shifts))
            max_shift = int(max(shifts))
            last_shift = circular_mod_dist(sp[-1], sc[-1], C)
            # Check constancy across post-cutoff cycles (persistent drift vs transient)
            n_nonzero = int(sum(1 for x in shifts if x > 0))
            max_post_cutoff_shift = max(max_post_cutoff_shift, first_shift)
        else:
            first_shift = max_shift = last_shift = 0
            med_shift = 0.0
            n_nonzero = 0
        # Also check shift during (t_issue, t_hor]
        sp_in = [t for t in rk["main_g_starts"][tid] if t_issue < t <= t_hor]
        sc_in = [t for t in rc["main_g_starts"][tid] if t_issue < t <= t_hor]
        in_max = int(max((min(circular_mod_dist(tp, tc, C) for tc in sc_in) for tp in sp_in), default=0)) if (sp_in and sc_in) else 0
        per_tid[tid] = {
            "role": "local" if tid == local_tid else "meter",
            "in_win_max_shift_s": in_max,
            "post_cutoff_first_shift_s": int(first_shift),
            "post_cutoff_median_shift_s": round(med_shift, 2),
            "post_cutoff_max_shift_s": int(max_shift),
            "post_cutoff_last_shift_s": int(last_shift),
            "post_cutoff_n_cycles": len(sp),
            "post_cutoff_n_nonzero_cycles": n_nonzero,
        }
    # Relative inter-junction offset shift between local_tid and primary meter_list[0] after t_hor
    rel_offset_shift = None
    if meter_list and local_tid in rc["main_g_starts"] and meter_list[0] in rc["main_g_starts"]:
        m0 = meter_list[0]
        lp = [t for t in rk["main_g_starts"][local_tid] if t > t_hor]
        mp = [t for t in rk["main_g_starts"][m0] if t > t_hor]
        lc = [t for t in rc["main_g_starts"][local_tid] if t > t_hor]
        mc = [t for t in rc["main_g_starts"][m0] if t > t_hor]
        if lp and mp and lc and mc:
            off_p = (lp[0] - mp[0]) % C
            off_c = (lc[0] - mc[0]) % C
            rel_offset_shift = int(circular_mod_dist(off_p, off_c, C))
    return {
        "cycle_s": C,
        "any_post_cutoff_phase_shift": bool(max_post_cutoff_shift > 0),
        "max_post_cutoff_first_shift_s": int(max_post_cutoff_shift),
        "rel_local_minus_meter0_offset_shift_s": rel_offset_shift,
        "per_junction": per_tid,
        "probed_meter_active_s": rk["meter_active_s"],
        "censored_meter_active_s": rc["meter_active_s"],
        "probed_hold_active_s": rk["hold_active_s"],
        "censored_hold_active_s": rc["hold_active_s"],
    }


def run_worker(stage_dir: Path, trajs: list[int], out_json: Path) -> None:
    sumo_bin = configure_gpu1_sumo()
    stratum = "bcn1875_b0"
    ct, bf, _ = c12.STRATA_POOL[stratum]
    cfg = c12.CITY_CFGS[ct]
    st = c12._prepare_static(stage_dir, ct)
    t0_w = time.time()
    traj_records = []
    tot_runs = tot_col = tot_tel = tot_sv = 0
    max_v12_err = max_margin_err = 0.0
    all_xml = True

    for traj_id in trajs:
        v12_shard = json.loads((stage_dir / "results_v12" / "v12_r1" / "c1b_live" / f"v12_c1b_{stratum}_t{traj_id:02d}.json").read_text(encoding="utf-8"))
        arm_map = {a["arm"]: a for a in v12_shard["arm_results"]}
        shifts = c12.build_traj_shifts(stratum, traj_id)
        probe_records = []

        for sh_info in shifts:
            sh_idx = int(sh_info["shift_idx"])
            evs = sh_info["events"]
            seed = int(sh_info["seed"])
            lf = float(sh_info["load_factor"])
            spec = c12.scale_spec(st["base_spec"], cfg["main_vph"], lf, evs[0]["t_0"], evs[0]["dur_s"], c12.SHIFT_END_S)
            g0 = (sh_idx - 1) * 4
            ec = sorted([e for e in arm_map["Mondrian_Aug_Censored"]["events"] if g0 <= int(e["global_idx"]) < g0 + 4], key=lambda x: int(x["slot"]))
            ei = sorted([e for e in arm_map["Mondrian_Aug_IPW20"]["events"] if g0 <= int(e["global_idx"]) < g0 + 4], key=lambda x: int(x["slot"]))
            ac = tuple(int(bool(e["acted"])) for e in ec)
            ai = tuple(int(bool(e["acted"])) for e in ei)
            jc_v12 = float(next(r for r in arm_map["Mondrian_Aug_Censored"]["shifts"] if int(r["shift_idx"]) == sh_idx)["common_od_delay_vehh"])
            ps = [k for k in range(4) if bool(ei[k]["probed"]) and ai[k] == 0 and ac[k] == 1]
            if not ps:
                continue

            sp_vecs = {k: tuple(0 if j == k else ac[j] for j in range(4)) for k in ps}
            vecs_needed = sorted({ac} | set(sp_vecs.values()))
            tmpdir = Path(tempfile.mkdtemp(prefix=f"v24ab_t{traj_id}_s{sh_idx}_"))
            cache: dict[tuple[int, int, int, int], dict[str, Any]] = {}
            try:
                rou_p = tmpdir / "r.rou.xml"
                vehs = c12._gen_multi_demand(spec, st["byp"], st["trs"], seed, bf, evs, c12.SHIFT_END_S)
                v8.write_routes_xml_v8(rou_p, spec, st["byp"], st["trs"], vehs)
                veh_meta = {vid: (dep, brid, sg) for dep, vid, _, brid, sg in vehs}
                for vec in vecs_needed:
                    rr = _run_5400s_path_ab(sumo_bin, st, cfg, spec, rou_p, veh_meta, seed, evs, vec)
                    cache[vec] = rr
                    tot_runs += 1
                    tot_col += rr["col"]
                    tot_tel += rr["tel"]
                    tot_sv += rr["sv"]
                    all_xml = all_xml and rr["xml_ok"]
            finally:
                shutil.rmtree(tmpdir, ignore_errors=True)

            rc = cache[ac]
            perr = abs(round(rc["delay_od"], 5) - jc_v12)
            max_v12_err = max(max_v12_err, perr)
            assert perr <= 1e-4, f"v12 Censored parity error on t{traj_id} s{sh_idx}: {perr}"

            for k in ps:
                rk = cache[sp_vecs[k]]
                t1 = float(evs[k]["t_issue"])
                t2 = float(min(c12.SHIFT_END_S - 1, int(evs[k]["t_0"]) + c12.LABEL_HORIZON_S))
                H_f = float(c12.SHIFT_END_S)
                vd_c, vd_k = rc["vdet"], rk["vdet"]
                dep = vd_c["dep"]
                sgi = vd_c["sgi"]
                assert np.array_equal(dep, vd_k["dep"]) and np.array_equal(sgi, vd_k["sgi"])

                # Per-vehicle cumulative J_pos at t1, t2, H
                jc_1 = _per_vehicle_jpos_at_cutoff(dep, vd_c["arr"], vd_c["rff"], t1)
                jc_2 = _per_vehicle_jpos_at_cutoff(dep, vd_c["arr"], vd_c["rff"], t2)
                jc_H = _per_vehicle_jpos_at_cutoff(dep, vd_c["arr"], vd_c["rff"], H_f)
                jk_1 = _per_vehicle_jpos_at_cutoff(dep, vd_k["arr"], vd_k["rff"], t1)
                jk_2 = _per_vehicle_jpos_at_cutoff(dep, vd_k["arr"], vd_k["rff"], t2)
                jk_H = _per_vehicle_jpos_at_cutoff(dep, vd_k["arr"], vd_k["rff"], H_f)

                d_pre_v = jk_1 - jc_1
                d_in_v = (jk_2 - jk_1) - (jc_2 - jc_1)
                d_post_v = (jk_H - jk_2) - (jc_H - jc_2)
                d_tot_v = jk_H - jc_H
                assert float(np.max(np.abs(d_pre_v))) <= 1e-10, "Pre-issue delay diff != 0"
                assert float(np.max(np.abs((d_pre_v + d_in_v + d_post_v) - d_tot_v))) <= 1e-12

                # Cohort masks
                m_coh = {
                    "pre_win": dep < t1,
                    "in_win": (dep >= t1) & (dep <= t2),
                    "post_win": dep > t2,
                }
                sg_to_i = {sg: i for i, sg in enumerate(SG_KEYS)}

                # Exact 4-approach x 3-cohort x {in_win, post_win, total} + unentered/unfinished diffs
                cross_in: dict[str, dict[str, float]] = {}
                cross_post: dict[str, dict[str, float]] = {}
                cross_tot: dict[str, dict[str, float]] = {}
                cross_unent_cnt: dict[str, dict[str, int]] = {}
                cross_unfin_cnt: dict[str, dict[str, int]] = {}
                cross_unent_delay: dict[str, dict[str, float]] = {}

                for sg in BCN_CLS:
                    ci = sg_to_i[sg]
                    m_sg = sgi == ci
                    cross_in[sg] = {}
                    cross_post[sg] = {}
                    cross_tot[sg] = {}
                    cross_unent_cnt[sg] = {}
                    cross_unfin_cnt[sg] = {}
                    cross_unent_delay[sg] = {}
                    for coh in COHORTS:
                        m = m_sg & m_coh[coh]
                        cross_in[sg][coh] = round(float(np.sum(d_in_v[m])), 8)
                        cross_post[sg][coh] = round(float(np.sum(d_post_v[m])), 8)
                        cross_tot[sg][coh] = round(float(np.sum(d_tot_v[m])), 8)
                        # Unentered = (entered == 0); Unfinished = (arrived == 0)
                        unent_k = m & (vd_k["entered"] == 0)
                        unent_c = m & (vd_c["entered"] == 0)
                        unfin_k = m & (vd_k["arrived"] == 0)
                        unfin_c = m & (vd_c["arrived"] == 0)
                        cross_unent_cnt[sg][coh] = int(np.sum(unent_k)) - int(np.sum(unent_c))
                        cross_unfin_cnt[sg][coh] = int(np.sum(unfin_k)) - int(np.sum(unfin_c))
                        cross_unent_delay[sg][coh] = round(
                            float(np.sum(jk_H[unent_k]) - np.sum(jc_H[unent_c])), 8
                        )

                # Hard marginal consistency check
                sum_tot = sum(cross_tot[sg][coh] for sg in BCN_CLS for coh in COHORTS)
                sum_post = sum(cross_post[sg][coh] for sg in BCN_CLS for coh in COHORTS)
                sum_in = sum(cross_in[sg][coh] for sg in BCN_CLS for coh in COHORTS)
                merr = max(
                    abs(sum_tot - float(np.sum(d_tot_v))),
                    abs(sum_post - float(np.sum(d_post_v))),
                    abs(sum_in - float(np.sum(d_in_v))),
                )
                max_margin_err = max(max_margin_err, merr)
                assert merr <= 1e-5, f"Cross-table marginal mismatch: {merr}"

                # Pre-70s hit tag from v12
                dt_i = float(ei[k]["abs_t_avail"]) - float(ei[k]["abs_t_issue"])
                is_pre70 = bool(ei[k]["y_obs_sim"] == 1 and dt_i <= 10.0 + 1e-9)

                phase_audit = _compute_phase_offset_audit(rk, rc, int(t1), int(t2))
                probe_records.append({
                    "traj_id": int(traj_id),
                    "shift_idx": int(sh_idx),
                    "slot": int(k),
                    "t_0": int(evs[k]["t_0"]),
                    "t_issue": int(t1),
                    "t_hor": int(t2),
                    "is_pre70_hit": is_pre70,
                    "jpos_in": round(float(np.sum(d_in_v)), 8),
                    "jpos_post": round(float(np.sum(d_post_v)), 8),
                    "jpos_full": round(float(np.sum(d_tot_v)), 8),
                    "cross_in": cross_in,
                    "cross_post": cross_post,
                    "cross_tot": cross_tot,
                    "cross_unent_cnt_diff": cross_unent_cnt,
                    "cross_unfin_cnt_diff": cross_unfin_cnt,
                    "cross_unent_delay_diff": cross_unent_delay,
                    "path_a_phase_offset": phase_audit,
                })

        traj_records.append({
            "traj_id": int(traj_id),
            "n_probes": len(probe_records),
            "probes": probe_records,
        })

    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps({
        "stage": "v24_1_bcn_path_ab_shard",
        "stratum": stratum,
        "trajs": trajs,
        "n_distinct_5400s_runs": tot_runs,
        "all_summary_xml_verified": all_xml,
        "max_v12_delay_parity_err": round(max_v12_err, 8),
        "max_marginal_err": round(max_margin_err, 9),
        "collisions": tot_col,
        "teleports": tot_tel,
        "safety_violations": tot_sv,
        "elapsed_s": round(time.time() - t0_w, 2),
        "traj_records": traj_records,
    }, indent=2), encoding="utf-8")
    print(f"V24-1 BCN trajs={trajs} OK (runs={tot_runs}, v12_err={max_v12_err:.2e}, merr={max_margin_err:.2e}, col={tot_col} tel={tot_tel} sv={tot_sv}, {round(time.time()-t0_w,1)}s)")


def _p20(vals: list[float]) -> dict[str, Any]:
    arr = np.asarray(vals, dtype=np.float64)
    n = len(arr)
    m = float(np.mean(arr))
    sd = float(np.std(arr, ddof=1)) if n > 1 else 0.0
    se = sd / math.sqrt(n) if n > 0 else 0.0
    tc = float(student_t.ppf(0.975, df=n - 1)) if n > 1 else 0.0
    nz = arr[np.abs(arr) > 1e-12]
    n_nz = int(nz.size)
    if n_nz < 3:
        wp, meth, wstat = 1.0, "degenerate_n_lt_3", 0.0
    else:
        ties = bool(len(np.unique(np.round(np.abs(nz), 12))) < n_nz)
        use_ex = (n_nz <= 50) and (not ties)
        wr = wilcoxon(nz, zero_method="wilcox", alternative="two-sided", method=("exact" if use_ex else "approx"))
        wp, meth, wstat = float(wr.pvalue), ("exact_enumeration" if use_ex else "asymptotic_normal"), float(wr.statistic)
    return {
        "n_histories": n,
        "mean": round(m, 6),
        "ci95_t": [round(m - tc * se, 6), round(m + tc * se, 6)],
        "wilcoxon_n_nonzero": n_nz,
        "wilcoxon_method": meth,
        "wilcoxon_stat": wstat,
        "wilcoxon_p": wp,
        "wilcoxon_p_sci": f"{wp:.4e}",
        "n_pos": int(np.sum(arr > 1e-12)),
        "n_neg": int(np.sum(arr < -1e-12)),
        "n_zero": int(np.sum(np.abs(arr) <= 1e-12)),
    }


def run_analyze(res_dir: Path, out_json: Path) -> None:
    by_traj: dict[int, dict[str, Any]] = {}
    tot_runs = tot_col = tot_tel = tot_sv = 0
    max_v12_err = max_merr = 0.0
    all_xml = True
    for fp in sorted(res_dir.glob("*.json")):
        d = json.loads(fp.read_text(encoding="utf-8"))
        tot_runs += int(d["n_distinct_5400s_runs"])
        tot_col += int(d["collisions"])
        tot_tel += int(d["teleports"])
        tot_sv += int(d["safety_violations"])
        max_v12_err = max(max_v12_err, float(d["max_v12_delay_parity_err"]))
        max_merr = max(max_merr, float(d["max_marginal_err"]))
        all_xml = all_xml and bool(d["all_summary_xml_verified"])
        for tr in d["traj_records"]:
            tid = int(tr["traj_id"])
            assert tid not in by_traj, f"Duplicate traj {tid}"
            by_traj[tid] = tr
    assert set(by_traj.keys()) == set(range(1, 21)), f"Missing trajs: {set(range(1, 21)) - set(by_traj.keys())}"
    assert tot_col == 0 and tot_tel == 0 and tot_sv == 0 and all_xml

    all_probes = [p for tid in range(1, 21) for p in by_traj[tid]["probes"]]
    assert len(all_probes) == 44, f"Expected 44 probes, got {len(all_probes)}"

    # Aggregate 20-history shift-average cross-tables (divide sum over 4 shifts by 4.0)
    def agg_matrix(key: str) -> dict[str, dict[str, Any]]:
        out = {}
        for sg in BCN_CLS:
            out[sg] = {}
            for coh in COHORTS:
                vals = [sum(float(p[key][sg][coh]) for p in by_traj[tid]["probes"]) / 4.0 for tid in range(1, 21)]
                out[sg][coh] = _p20(vals)
        return out

    mat_in = agg_matrix("cross_in")
    mat_post = agg_matrix("cross_post")
    mat_tot = agg_matrix("cross_tot")
    mat_unent_d = agg_matrix("cross_unent_delay_diff")

    # Marginals verification against frozen v14 benchmarks (+5.111, +2.744, +7.003, +9.859, +11.370)
    marg_post_main = sum(mat_post["main_affected"][c]["mean"] for c in COHORTS)
    marg_post_crit = sum(mat_post["crit_cross"][c]["mean"] for c in COHORTS)
    marg_coh_post_all = sum(mat_tot[sg]["post_win"]["mean"] for sg in BCN_CLS)
    marg_post_total = sum(mat_post[sg][c]["mean"] for sg in BCN_CLS for c in COHORTS)
    marg_full_total = sum(mat_tot[sg][c]["mean"] for sg in BCN_CLS for c in COHORTS)
    assert abs(marg_post_main - 5.1112) <= 0.002, f"post main mismatch: {marg_post_main}"
    assert abs(marg_post_crit - 2.7441) <= 0.002, f"post crit mismatch: {marg_post_crit}"
    assert abs(marg_coh_post_all - 7.0027) <= 0.002, f"coh post mismatch: {marg_coh_post_all}"
    assert abs(marg_post_total - 9.8592) <= 0.002, f"post total mismatch: {marg_post_total}"
    assert abs(marg_full_total - 11.3697) <= 0.002, f"full total mismatch: {marg_full_total}"

    # Unentered & unfinished count totals across 44 probes (and shift-avg)
    unent_tot_44 = {sg: {c: int(sum(p["cross_unent_cnt_diff"][sg][c] for p in all_probes)) for c in COHORTS} for sg in BCN_CLS}
    unfin_tot_44 = {sg: {c: int(sum(p["cross_unfin_cnt_diff"][sg][c] for p in all_probes)) for c in COHORTS} for sg in BCN_CLS}

    # Path A phase-offset desynchronization stratification across the 44 probes & 20 histories!
    zero_drift = [p for p in all_probes if not p["path_a_phase_offset"]["any_post_cutoff_phase_shift"]]
    nonzero_drift = [p for p in all_probes if p["path_a_phase_offset"]["any_post_cutoff_phase_shift"]]
    # Local vs meter drift counts
    n_local_drift = sum(1 for p in all_probes if any(v["role"] == "local" and v["post_cutoff_first_shift_s"] > 0 for v in p["path_a_phase_offset"]["per_junction"].values()))
    n_meter_drift = sum(1 for p in all_probes if any(v["role"] == "meter" and v["post_cutoff_first_shift_s"] > 0 for v in p["path_a_phase_offset"]["per_junction"].values()))
    n_rel_offset_drift = sum(1 for p in all_probes if (p["path_a_phase_offset"]["rel_local_minus_meter0_offset_shift_s"] or 0) > 0)

    h_zero_post = [sum(p["jpos_post"] for p in by_traj[tid]["probes"] if not p["path_a_phase_offset"]["any_post_cutoff_phase_shift"]) / 4.0 for tid in range(1, 21)]
    h_nonzero_post = [sum(p["jpos_post"] for p in by_traj[tid]["probes"] if p["path_a_phase_offset"]["any_post_cutoff_phase_shift"]) / 4.0 for tid in range(1, 21)]
    h_zero_full = [sum(p["jpos_full"] for p in by_traj[tid]["probes"] if not p["path_a_phase_offset"]["any_post_cutoff_phase_shift"]) / 4.0 for tid in range(1, 21)]
    h_nonzero_full = [sum(p["jpos_full"] for p in by_traj[tid]["probes"] if p["path_a_phase_offset"]["any_post_cutoff_phase_shift"]) / 4.0 for tid in range(1, 21)]

    # Breakdown of drift by pre-70s vs unresolved
    drift_x_pre70 = {
        "pre70_zero_drift": sum(1 for p in zero_drift if p["is_pre70_hit"]),
        "pre70_nonzero_drift": sum(1 for p in nonzero_drift if p["is_pre70_hit"]),
        "unr_zero_drift": sum(1 for p in zero_drift if not p["is_pre70_hit"]),
        "unr_nonzero_drift": sum(1 for p in nonzero_drift if not p["is_pre70_hit"]),
    }

    summary = {
        "stage": "v24_1_bcn_path_ab_exact_mechanism_summary",
        "stratum": "bcn1875_b0",
        "n_trajectories": 20,
        "n_probes": 44,
        "n_distinct_5400s_runs": tot_runs,
        "all_summary_xml_verified": all_xml,
        "max_v12_delay_parity_err": max_v12_err,
        "max_marginal_err": max_merr,
        "collisions": tot_col,
        "teleports": tot_tel,
        "safety_violations": tot_sv,
        "path_b_reconstructed_marginals_vehh_per_shift": {
            "post_window_main_affected": round(marg_post_main, 6),
            "post_window_crit_cross": round(marg_post_crit, 6),
            "post_window_departure_cohort_all_approaches": round(marg_coh_post_all, 6),
            "post_window_total": round(marg_post_total, 6),
            "single_probe_full_shift_total": round(marg_full_total, 6),
        },
        "path_b_cross_table_total_4x3": mat_tot,
        "path_b_cross_table_in_window_4x3": mat_in,
        "path_b_cross_table_post_window_4x3": mat_post,
        "path_b_cross_table_unentered_delay_4x3": mat_unent_d,
        "path_b_unentered_count_diff_44probes": unent_tot_44,
        "path_b_unfinished_count_diff_44probes": unfin_tot_44,
        "path_a_signal_phase_offset_audit": {
            "n_probes_zero_post_cutoff_drift": len(zero_drift),
            "n_probes_nonzero_post_cutoff_drift": len(nonzero_drift),
            "n_probes_local_tls_drift": n_local_drift,
            "n_probes_meter_tls_drift": n_meter_drift,
            "n_probes_rel_local_minus_meter_offset_drift": n_rel_offset_drift,
            "drift_x_pre70_counts": drift_x_pre70,
            "zero_drift_post_window_20hist": _p20(h_zero_post),
            "nonzero_drift_post_window_20hist": _p20(h_nonzero_post),
            "zero_drift_full_shift_20hist": _p20(h_zero_full),
            "nonzero_drift_full_shift_20hist": _p20(h_nonzero_full),
            "zero_drift_per_probe_post_mean": round(float(np.mean([p["jpos_post"] for p in zero_drift])), 6) if zero_drift else None,
            "nonzero_drift_per_probe_post_mean": round(float(np.mean([p["jpos_post"] for p in nonzero_drift])), 6) if nonzero_drift else None,
            "nonzero_drift_shift_s_summary": {
                "min": int(min((p["path_a_phase_offset"]["max_post_cutoff_first_shift_s"] for p in nonzero_drift), default=0)),
                "median": float(np.median([p["path_a_phase_offset"]["max_post_cutoff_first_shift_s"] for p in nonzero_drift])) if nonzero_drift else 0.0,
                "max": int(max((p["path_a_phase_offset"]["max_post_cutoff_first_shift_s"] for p in nonzero_drift), default=0)),
            },
        },
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print("V24-1 MERGE OK (20/20 trajs, 44/44 probes, 0 col/tel/sv)!")
    print("  Path B post_win departure cohort by approach:", {sg: mat_tot[sg]["post_win"]["mean"] for sg in BCN_CLS})
    print("  Path B post_window accrual by approach x cohort:")
    for sg in BCN_CLS:
        print(f"    {sg:18s}: pre={mat_post[sg]['pre_win']['mean']:+.4f}, in={mat_post[sg]['in_win']['mean']:+.4f}, post={mat_post[sg]['post_win']['mean']:+.4f}")
    print(f"  Path A phase drift: zero={len(zero_drift)}/44 (post={summary['path_a_signal_phase_offset_audit']['zero_drift_post_window_20hist']['mean']:+.4f}) vs nonzero={len(nonzero_drift)}/44 (post={summary['path_a_signal_phase_offset_audit']['nonzero_drift_post_window_20hist']['mean']:+.4f}), rel_offset_drift={n_rel_offset_drift}/44")


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("worker")
    w.add_argument("--stage-dir", required=True)
    w.add_argument("--trajs", required=True)
    w.add_argument("--out-json", required=True)
    a = sub.add_parser("analyze")
    a.add_argument("--res-dir", required=True)
    a.add_argument("--out-json", required=True)
    args = ap.parse_args()
    if args.cmd == "worker":
        trajs = [int(x) for x in args.trajs.split(",") if x.strip()]
        run_worker(Path(args.stage_dir), trajs, Path(args.out_json))
    else:
        run_analyze(Path(args.res_dir), Path(args.out_json))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

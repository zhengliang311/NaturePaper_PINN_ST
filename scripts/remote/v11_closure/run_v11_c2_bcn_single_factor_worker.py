#!/usr/bin/env python3
"""v11.0 Stage C2: Strictly Controlled Single-Factor Barcelona Eixample Demand x Protocol Factorial
(800 paired real-OSM SUMO runs; closes R08 & R09).

Decomposes the v10.1 difference between synthetic peak (1,350 veh/h, old protocol) and official
2024 core-IMD demand scenario (1,874.9 veh/h = mean(4073, 4063) x K=0.070, new protocol) into:
  - PURE demand effect (1,350 vs 1,874.9 veh/h holding geometry, seeds 9001..9020, timing,
    sensing buffer, exit rule, and 4-lane 360-s blockage 100% identical!),
  - PURE protocol effect (`P_old`: minor_feeder 68/12, 30-s lag, clearance-time exit vs
    `P_new`: uniform 52/28, 10-s lag, state-recovery exit holding demand 100% identical!),
  - Demand x protocol interaction.

Factorial size:
  2 demands (1350.0, 1874.9) x 2 protocols (P_old, P_new) x 2 bypass (0%, 20%)
  x 5 arms (Baseline_Fixed, NoHold, FixedHold, SA_WH, Gregoire_Exact)
  x 20 fresh identical seeds (9001..9020) = 800 runs (16 HPC shards x 50 runs).
All runs enforce 100% dual tripinfo.xml + summary.xml reconciliation, 0 teleports, maxG <= 68 s,
and bit-identical decoupled demand_hash across paired arms within each (demand, bypass, seed).
"""

from __future__ import annotations

import argparse
from collections import deque
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import time
from typing import Any

import numpy as np
from scipy.stats import wilcoxon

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

ARMS = ["Baseline_Fixed", "NoHold", "FixedHold", "SA_WH", "Gregoire_Exact"]
DEMANDS = {"d1350": 1350.0, "d1875": 1874.9}
PROTOCOLS = {
    "P_old": {"minor_68_12": True, "lag_s": 30, "state_exit": False, "t_act_offset_s": 30},
    "P_new": {"minor_68_12": False, "lag_s": 10, "state_exit": True, "t_act_offset_s": 70},
}
SEEDS = list(range(9001, 9021))


def run_one(job: dict[str, Any]) -> dict[str, Any]:
    sumo_bin, _ = v8.configure_sumo_runtime("", "", "")
    import traci

    dem_tag = job["dem_tag"]
    main_vph = float(DEMANDS[dem_tag])
    proto_tag = job["proto_tag"]
    pcfg = PROTOCOLS[proto_tag]
    bypass_frac = float(job["bypass_frac"])
    arm = str(job["arm"])
    seed = int(job["seed"])

    spec = dict(job["base_spec"])
    spec["main_aff_vph"] = main_vph
    t_0 = 600
    dur_s = 360
    t_end = t_0 + dur_s
    t_act = t_0 + int(pcfg["t_act_offset_s"])
    sim_end_s = 2700
    spec["inc_start_s"] = t_0
    spec["inc_dur_s"] = dur_s
    spec["inc_end_s"] = t_end
    spec["sim_end_s"] = sim_end_s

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

    tmpdir = Path(tempfile.mkdtemp(prefix=f"v11c2_{dem_tag}_{proto_tag}_s{seed}_{arm[:4]}_"))
    try:
        rou_path = tmpdir / "routes.rou.xml"
        trip_path = tmpdir / "tripinfo.xml"
        summ_path = tmpdir / "summary.xml"
        # IDENTICAL demand file across BOTH protocols & all 5 arms for each (demand, bypass, seed)!
        spec_dem = dict(spec)
        spec_dem["inc_start_s"] = t_0
        vehs = v8.generate_decoupled_demand(spec_dem, byp, trs, seed, True, bypass_frac, diversion_window_active=(bypass_frac > 0.0))
        v8.write_routes_xml_v8(rou_path, spec_dem, byp, trs, vehs)
        veh_meta = {vid: (dep, base_rid, sg) for dep, vid, _, base_rid, sg in vehs}
        veh_rid = {vid: rid for _, vid, rid, _, _ in vehs}
        dem_hash = hashlib.sha256(";".join(f"{dep:.2f},{vid},{rid}" for dep, vid, rid, _, _ in vehs).encode("utf-8")).hexdigest()[:16]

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
        minor_set = set(spec.get("minor_feeder_tls", set()))
        block_edge = spec["block_edge"]
        all_mon = set(spec["upstream_guard_edges"]) | set(spec["crit_block_edges"]) | {block_edge}
        cross_in_all: set[str] = set()
        for med in spec["tls_mp_edges"].values():
            all_mon.update(med["in_aff"]); all_mon.update(med["dn_aff"])
            all_mon.update(med["in_opp"]); all_mon.update(med["dn_opp"])
            for cm in med["cross_movements"]:
                all_mon.update(cm["in"]); all_mon.update(cm["dn"])
                cross_in_all.update(cm["in"])
        valid_edges = set(traci.edge.getIDList())
        blk_lane_ids = [f"{block_edge}_{li}" for li in spec["block_lanes"]]
        orig_spds = {lid: float(traci.lane.getMaxSpeed(lid)) for lid in blk_lane_ids}
        v_ff_blk = float(np.mean(list(orig_spds.values()))) if orig_spds else 13.89

        cap_list = []
        for med in spec["tls_mp_edges"].values():
            for ek in ("in_aff", "dn_aff", "in_opp", "dn_opp"):
                _, cv, _, _, _ = v8.compute_physical_block_density_v8({}, elen, elan, med[ek])
                if cv > 0:
                    cap_list.append(cv)
            for cm in med["cross_movements"]:
                for ek in ("in", "dn"):
                    _, cv, _, _, _ = v8.compute_physical_block_density_v8({}, elen, elan, cm[ek])
                    if cv > 0:
                        cap_list.append(cv)
        C_inf_zone = max(cap_list) if cap_list else 60.0

        g_m_nom, g_c_nom, g_min = int(spec["g_main"]), int(spec["g_cross"]), int(spec["g_min"])
        tot_g = g_m_nom + g_c_nom
        meter_list = list(spec["meter_tls"])
        local_tid = spec["local_tls"]
        lag_s = int(pcfg["lag_s"])
        buf: deque[dict[str, Any]] = deque(maxlen=lag_s + 1)
        clr_det = r3.CausalClearanceDetector(t_0=t_0, t_act=t_act, v_ff=v_ff_blk)
        hold_fixed, hold_sawh = 38, 28
        collisions = teleports = 0

        for t in range(sim_end_s):
            if t == t_0:
                for lid in blk_lane_ids:
                    traci.lane.setMaxSpeed(lid, 0.001)
            elif t == t_end:
                for lid in blk_lane_ids:
                    traci.lane.setMaxSpeed(lid, orig_spds[lid])

            ev_now = {e: float(traci.edge.getLastStepVehicleNumber(e)) for e in all_mon if e in valid_edges}
            _, _, up_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, spec["upstream_guard_edges"])
            _, _, crit_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, spec["crit_block_edges"])
            _, _, blk_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, [block_edge])
            blk_spd = float(traci.edge.getLastStepMeanSpeed(block_edge))
            blk_halt = float(traci.edge.getLastStepHaltingNumber(block_edge))

            mp_snap = {}
            if arm == "Gregoire_Exact":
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

            buf.append({
                "t": t, "up_rho": up_rho, "crit_rho": crit_rho,
                "blk_spd": blk_spd, "blk_rho": blk_rho, "blk_halt": blk_halt,
                "inc_active": bool(t_0 <= t < t_end),
                "since_clr": (t - t_end) if t >= t_end else -1,
                "mp": mp_snap,
            })
            obs = buf[0]

            if pcfg["state_exit"] and t >= t_act and not clr_det.cleared:
                clr_det.update(t, obs["blk_spd"], obs["blk_rho"], obs["blk_halt"])

            if pcfg["state_exit"]:
                active_inc = bool(t >= t_act and not clr_det.cleared)
                since_clr = (t - clr_det.cleared_at) if (clr_det.cleared and clr_det.cleared_at is not None) else -1
            else:
                active_inc = bool(obs["inc_active"])
                since_clr = int(obs["since_clr"])

            for _, tid, _ in spec["tls_ordered"]:
                desired_phase: str | None = None
                gm, gc = g_m_nom, g_c_nom
                if pcfg["minor_68_12"] and tid in minor_set:
                    gm, gc = tot_g - g_min, g_min
                elif arm == "Baseline_Fixed" or tid not in zone_tids:
                    pass
                elif arm == "Gregoire_Exact":
                    ms = obs["mp"][tid]
                    main_mvs = [{"x_ab": ms["x_aff"], "X_a": ms["x_aff"], "C_a": ms["C_aff"], "X_b": ms["X_dn"], "C_b": ms["C_dn"], "c_ab": ms["c_aff_lanes"], "downstream_blocked": False}]
                    if ms["c_opp_lanes"] > 0:
                        main_mvs.append({"x_ab": ms["x_opp"], "X_a": ms["x_opp"], "C_a": ms["C_opp"], "X_b": ms["X_dn_opp"], "C_b": ms["C_dn_opp"], "c_ab": ms["c_opp_lanes"], "downstream_blocked": False})
                    cross_mvs = []
                    for cm in ms["cross"]:
                        cross_mvs.append({"x_ab": cm["x_thru"], "X_a": cm["X_in"], "C_a": cm["C_in"], "X_b": cm["X_dn"], "C_b": cm["C_dn"], "c_ab": cm["c_thru"], "downstream_blocked": False})
                        if cm["c_turn"] > 0 and cm["turn_to_aff"] > 0:
                            cross_mvs.append({"x_ab": cm["x_turn"], "X_a": cm["X_in"], "C_a": cm["C_in"], "X_b": ms["X_dn"], "C_b": ms["C_dn"], "c_ab": cm["c_turn"], "downstream_blocked": False})
                    pm, _, qm = r2.gregoire_2015_alg1_phase_pressure(main_mvs, C_inf_zone, m=2.0)
                    pc, _, qc = r2.gregoire_2015_alg1_phase_pressure(cross_mvs, C_inf_zone, m=2.0)
                    desired_phase = r2.select_work_conserving_phase(pm, pc, qm, qc, ctrls[tid].phase)
                elif arm in ("NoHold", "FixedHold", "SA_WH"):
                    if arm == "NoHold":
                        gate_on = active_inc; strength = 1.0 if gate_on else 0.0
                    elif arm == "FixedHold":
                        gate_on = active_inc or (0 <= since_clr < hold_fixed); strength = 1.0 if gate_on else 0.0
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

                ctrls[tid].set_targets(gm, gc, None)
                traci.trafficlight.setRedYellowGreenState(tid, ctrls[tid].step(desired_phase=desired_phase, cut_aff_now=False))

            traci.simulationStep()
            collisions += int(traci.simulation.getCollidingVehiclesNumber())
            teleports += int(traci.simulation.getStartingTeleportNumber())

        traci.close()
        metrics = r2.verify_and_reconcile_sumo_outputs(trip_path, summ_path, veh_meta, rff, float(sim_end_s), teleports)
        max_g = max((ctrls[tid].max_link_cont_green for tid in zone_tids), default=0)
        sv = sum(c.safety_violations for c in ctrls.values())
        assert max_g <= 68, f"maxG violation: {max_g}"
        return {
            "dem_tag": dem_tag,
            "main_vph": main_vph,
            "proto_tag": proto_tag,
            "bypass_frac": round(bypass_frac, 2),
            "arm": arm,
            "seed": seed,
            "demand_hash": dem_hash,
            "common_od_delay_vehh": round(float(metrics["common_od_delay_vehh"]), 5),
            "signed_excess_vehh": round(float(metrics.get("signed_excess_vehh", metrics["common_od_delay_vehh"])), 5),
            "summary_xml_verified": bool(metrics["summary_xml_verified"]),
            "exit_reason": clr_det.exit_reason if pcfg["state_exit"] else "clearance_fixed",
            "exit_lag_s": (clr_det.cleared_at - t_end) if (pcfg["state_exit"] and clr_det.cleared_at is not None) else 0,
            "collisions": collisions,
            "teleports": teleports,
            "max_cont_green_zone": int(max_g),
            "safety_violations": int(sv),
        }
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def paired_boot(a: np.ndarray, b: np.ndarray, n_boot: int = 10000, seed: int = 20261215) -> dict[str, Any]:
    diff = a - b
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(diff), size=(n_boot, len(diff)))
    bd = diff[idx].mean(axis=1)
    bm = b[idx].mean(axis=1)
    bp = np.where(bm > 1e-9, 100.0 * bd / bm, 0.0)
    nz = diff[np.abs(diff) > 1e-12]
    pw = 1.0 if len(nz) < 3 else float(wilcoxon(nz, alternative="two-sided").pvalue)
    return {
        "n": int(len(diff)),
        "base_mean": round(float(b.mean()), 4),
        "arm_mean": round(float(a.mean()), 4),
        "diff_mean": round(float(diff.mean()), 4),
        "diff_ci95": [round(float(np.percentile(bd, 2.5)), 4), round(float(np.percentile(bd, 97.5)), 4)],
        "pct_mean": round(float(100.0 * diff.mean() / b.mean()), 2) if b.mean() > 1e-9 else 0.0,
        "pct_ci95": [round(float(np.percentile(bp, 2.5)), 2), round(float(np.percentile(bp, 97.5)), 2)],
        "win_rate_lt_base": round(float(np.mean(diff < -1e-9)), 4),
        "wilcoxon_p": round(pw, 8),
    }


def analyze_c2(res_dir: Path, out_json: Path) -> None:
    seen: dict[tuple, dict] = {}
    raw = dups = tel = col = sv = 0
    all_xml = True
    dh_check: dict[tuple, set[str]] = {}
    for fp in sorted(res_dir.glob("*.json")):
        d = json.loads(fp.read_text(encoding="utf-8"))
        for r in d["runs"]:
            raw += 1
            tel += int(r["teleports"]); col += int(r["collisions"]); sv += int(r["safety_violations"])
            all_xml = all_xml and bool(r["summary_xml_verified"])
            k = (r["dem_tag"], r["proto_tag"], round(float(r["bypass_frac"]), 2), r["arm"], int(r["seed"]))
            if k in seen:
                dups += 1
            else:
                seen[k] = r
            dk = (r["dem_tag"], round(float(r["bypass_frac"]), 2), int(r["seed"]))
            dh_check.setdefault(dk, set()).add(r["demand_hash"])

    expected = {(dt, pt, bf, arm, sd) for dt in DEMANDS for pt in PROTOCOLS for bf in (0.0, 0.2) for arm in ARMS for sd in SEEDS}
    dh_mis = sum(1 for v in dh_check.values() if len(v) != 1)
    assert raw == 800 and len(seen) == 800 and dups == 0 and set(seen) == expected, f"C2 mismatch: raw={raw} uniq={len(seen)} dup={dups}"
    assert dh_mis == 0, f"demand_hash mismatch count: {dh_mis}"

    cells: dict[str, Any] = {}
    decomp: dict[str, Any] = {}
    for bf, bl in ((0.0, "b0"), (0.2, "b20")):
        for dt in ("d1350", "d1875"):
            for pt in ("P_old", "P_new"):
                bv = np.array([seen[(dt, pt, bf, "Baseline_Fixed", s)]["common_od_delay_vehh"] for s in SEEDS])
                ck = f"{dt}_{pt}_{bl}"
                cells[ck] = {"base_mean_vehh": round(float(bv.mean()), 4), "arms": {}}
                for arm in ARMS[1:]:
                    av = np.array([seen[(dt, pt, bf, arm, s)]["common_od_delay_vehh"] for s in SEEDS])
                    cap_n = sum(1 for s in SEEDS if seen[(dt, pt, bf, arm, s)]["exit_reason"] == "safety_cap")
                    st = paired_boot(av, bv)
                    st["safety_cap_exits"] = cap_n
                    cells[ck]["arms"][arm] = st
        # Exact 2x2 factorial decomposition of delta (arm - own baseline) in veh-h AND %!
        decomp[bl] = {}
        for arm in ARMS[1:]:
            def _dv(dt: str, pt: str) -> np.ndarray:
                return np.array([seen[(dt, pt, bf, arm, s)]["common_od_delay_vehh"] - seen[(dt, pt, bf, "Baseline_Fixed", s)]["common_od_delay_vehh"] for s in SEEDS])
            d_lo_old = _dv("d1350", "P_old")
            d_hi_old = _dv("d1875", "P_old")
            d_lo_new = _dv("d1350", "P_new")
            d_hi_new = _dv("d1875", "P_new")
            decomp[bl][arm] = {
                "total_gap_hiNew_minus_loOld_vehh": paired_boot(d_hi_new, d_lo_old)["diff_mean"],
                "total_gap_ci95": paired_boot(d_hi_new, d_lo_old)["diff_ci95"],
                "pure_demand_under_P_old_vehh": paired_boot(d_hi_old, d_lo_old)["diff_mean"],
                "pure_demand_under_P_old_ci95": paired_boot(d_hi_old, d_lo_old)["diff_ci95"],
                "pure_demand_under_P_new_vehh": paired_boot(d_hi_new, d_lo_new)["diff_mean"],
                "pure_demand_under_P_new_ci95": paired_boot(d_hi_new, d_lo_new)["diff_ci95"],
                "pure_protocol_under_d1350_vehh": paired_boot(d_lo_new, d_lo_old)["diff_mean"],
                "pure_protocol_under_d1350_ci95": paired_boot(d_lo_new, d_lo_old)["diff_ci95"],
                "pure_protocol_under_d1875_vehh": paired_boot(d_hi_new, d_hi_old)["diff_mean"],
                "pure_protocol_under_d1875_ci95": paired_boot(d_hi_new, d_hi_old)["diff_ci95"],
                "interaction_dd_vehh": round(float(((d_hi_new - d_hi_old) - (d_lo_new - d_lo_old)).mean()), 4),
            }

    out = {
        "stage": "v11_c2_bcn_single_factor_demand_protocol_factorial",
        "total_runs": 800,
        "seeds": [SEEDS[0], SEEDS[-1]],
        "exact_1to1_set_equality": True,
        "duplicates": 0,
        "demand_hash_mismatches": 0,
        "teleports_total": tel,
        "collisions_total": col,
        "safety_violations_total": sv,
        "all_summary_xml_verified": all_xml,
        "protocols": PROTOCOLS,
        "cells": cells,
        "factorial_decomposition": decomp,
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"Wrote {out_json} | 800/800 verified, tel={tel}, col={col}, sv={sv}")
    for bl in ("b0", "b20"):
        print(f"  [{bl}] NoHold pct: 1350_old={cells[f'd1350_P_old_{bl}']['arms']['NoHold']['pct_mean']:+.2f}% | 1875_old={cells[f'd1875_P_old_{bl}']['arms']['NoHold']['pct_mean']:+.2f}% | 1350_new={cells[f'd1350_P_new_{bl}']['arms']['NoHold']['pct_mean']:+.2f}% | 1875_new={cells[f'd1875_P_new_{bl}']['arms']['NoHold']['pct_mean']:+.2f}%")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", required=True, choices=["run", "analyze"])
    ap.add_argument("--dem-tag", choices=list(DEMANDS.keys()))
    ap.add_argument("--proto-tag", choices=list(PROTOCOLS.keys()))
    ap.add_argument("--bypass-frac", type=float, default=0.0)
    ap.add_argument("--seed-range", default="9001-9010")
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--net-dir", type=Path, default=Path("/home/zhengliang01/scheduleurm_work/v10_sumo_stage/nets"))
    ap.add_argument("--res-dir", type=Path, default=Path("/home/zhengliang01/scheduleurm_work/v10_sumo_stage/results_v11/c2_bcn"))
    ap.add_argument("--out-json", type=Path, required=True)
    args = ap.parse_args()

    if args.mode == "analyze":
        analyze_c2(args.res_dir, args.out_json)
        return 0

    t0 = time.time()
    s0, s1 = [int(x) for x in args.seed_range.split("-")]
    base_spec = dict(v8.REAL_OSM_SPECS["barcelona_eixample_osm"])
    net_path = args.net_dir / base_spec["net_file"]
    v8.configure_sumo_runtime("", "", "")
    byp, trs, masks, rff, elen, elan = v8.prepare_city_runtime_v8(base_spec, net_path)
    mov_caps = r2.parse_movement_usable_lanes(net_path, base_spec, elan)
    route_turn_lut = r2._build_route_turn_lookup(base_spec, byp, trs)

    jobs = [
        {
            "dem_tag": args.dem_tag, "proto_tag": args.proto_tag,
            "bypass_frac": args.bypass_frac, "arm": arm, "seed": sd,
            "base_spec": base_spec, "net_path": str(net_path),
            "bypass_route": byp, "turn_routes": trs, "tls_masks": masks,
            "route_ff_map": rff, "edge_len_m": elen, "edge_lanes_net": elan,
            "mov_caps": mov_caps, "route_turn_lut": route_turn_lut,
        }
        for sd in range(s0, s1 + 1)
        for arm in ARMS
    ]
    runs = []
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(run_one, j) for j in jobs]
        for fut in as_completed(futs):
            runs.append(fut.result())
    runs.sort(key=lambda r: (r["seed"], r["arm"]))
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps({"stage": "v11_c2_shard", "n_runs": len(runs), "elapsed_s": round(time.time() - t0, 2), "runs": runs}), encoding="utf-8")
    print(f"Done {args.out_json.name}: {len(runs)} runs in {time.time() - t0:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

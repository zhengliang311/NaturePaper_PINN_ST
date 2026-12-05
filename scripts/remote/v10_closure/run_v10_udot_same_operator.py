#!/usr/bin/env python3
"""v10.0 Stage V10-1B: UDOT Signal 7181 Matched-Boundary & Explicit-State 5-Model Verification.

Runs strictly on gpu2 using the exact May 2018 BIFF8 relational join (`VersionID=1923`:
NB Ph2 = 2 strict through `ch 19,20` + 1 shared `ch 21`, L = 115.82 m, dx_eff = 28.955 m;
SB Ph6 = 3 strict through `ch 32,33,34`, L = 118.87 m, dx_eff = 29.7175 m — NOT 15 m!):
  1. Reproduces the exact v8 raw-inflow 5-model representation comparison (`15:00-19:00`, DEV May 1-18 & CONF May 21-31).
  2. Adds the STRICTLY MATCHED-ADMISSION comparison where ALL five models receive the IDENTICAL
     CTM-admitted boundary inflow stream `f_in_ctm(t)` (removing the 3.86-3.95% boundary-admission
     discrepancy so internal gating/wave dynamics are isolated cleanly).
  3. Also reports a 3L+3L shared-lane sensitivity (`ch 19,20,21` NB + `ch 32,33,34` SB).
  4. Reports BOTH per-approach-day mean RMSE (v8 protocol) AND pooled RMSE, BOTH terminal-cell-scaled
     state (`state / cap_cell`) AND whole-link average density (`inventory / cap_link`), with explicit
     structural state definitions for each model family.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path
import sys
import time
from typing import Any

import numpy as np

_HERE = Path(__file__).resolve().parent
for _cand in (_HERE, _HERE.parent / "v8_audit", Path("/home/erzhu419/NaturePaper_PINN_ST_runs/v8_audit/scripts")):
    if (_cand / "run_v8_r1a_udot_relational_and_cluster.py").exists() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))
import run_v8_r1a_udot_relational_and_cluster as r1a  # noqa: E402

MODEL_NAMES = (
    "CycleAvg_4h_Const",
    "CycleAvg_108s_Rolling",
    "PointQueue",
    "Newell_LTM",
    "Godunov_CTM",
)

STATE_DEFINITIONS = {
    "CycleAvg_4h_Const": "whole-link inventory (4-h constant green fraction); terminal-zone metric scales total Q / cap_cell",
    "CycleAvg_108s_Rolling": "whole-link inventory (causal 108-s trailing green fraction); terminal-zone metric scales total Q / cap_cell",
    "PointQueue": "whole-link inventory (1-s signal gating, zero transit delay); terminal-zone metric scales total Q / cap_cell",
    "Newell_LTM": "delayed-exit stopped count N_up(t-tau_ff)-N_dn(t) scaled by cap_cell [zone] / total inventory N_up-N_dn by cap_link [link]",
    "Godunov_CTM": "physical terminal ~29-m cell vehicle count (incl. moving vehicles) / cap_cell [zone] / sum of 4 cells / cap_link [link]",
}


def run_five_models_matched_inflow(
    qin: np.ndarray,
    green: np.ndarray,
    L: float,
    n_lanes: int,
    vf: float = 17.88,
    w_spd: float = 4.5,
    k_jam_lane: float = 1.0 / 7.0,
    dx_target: float = 29.0,
    rolling_cycle_s: int = 108,
) -> dict[str, Any]:
    """Extract exact Godunov-CTM admitted boundary stream f_in_ctm(t), then feed that IDENTICAL
    stream to ALL FIVE models so boundary admission is strictly identical."""
    T = len(qin)
    k_jam = n_lanes * k_jam_lane
    q_cap_lane = (vf * w_spd * k_jam_lane) / (vf + w_spd)
    q_cap = n_lanes * q_cap_lane

    n_cells = max(4, int(round(L / dx_target)))
    dx_eff = L / n_cells
    cap_cell = k_jam * dx_eff
    cap_link = k_jam * L
    tau_ff = int(round(L / vf))
    tau_bw = int(round(L / w_spd))

    # Pass 1: Godunov CTM to obtain matched admitted boundary inflow f_in_ctm(t)
    veh = np.zeros(n_cells, dtype=np.float64)
    f_in_ctm = np.zeros(T, dtype=np.float64)
    ctm_last_cell = np.zeros(T, dtype=np.float64)
    ctm_link_avg = np.zeros(T, dtype=np.float64)
    cum_in_c = cum_out_c = max_err_c = 0.0
    for t in range(T):
        send = np.minimum(q_cap, (vf / dx_eff) * veh)
        recv = np.minimum(q_cap, (w_spd / dx_eff) * np.maximum(0.0, cap_cell - veh))
        fi = min(float(qin[t]), float(recv[0]))
        f_in_ctm[t] = fi
        f_int = np.minimum(send[:-1], recv[1:])
        fo = min(float(send[-1]), q_cap * float(green[t]))
        veh[0] += fi - f_int[0]
        for ci in range(1, n_cells - 1):
            veh[ci] += f_int[ci - 1] - f_int[ci]
        veh[-1] += f_int[-1] - fo
        cum_in_c += fi
        cum_out_c += fo
        inv = float(np.sum(veh))
        max_err_c = max(max_err_c, abs((cum_in_c - cum_out_c) - inv))
        ctm_last_cell[t] = min(1.0, veh[-1] / cap_cell)
        ctm_link_avg[t] = min(1.0, inv / cap_link)

    raw_tot = float(np.sum(qin))
    matched_in_tot = float(np.sum(f_in_ctm))
    g_const = np.full(T, float(np.mean(green)), dtype=np.float64)
    g_roll = r1a.causal_trailing_mean(green, w=rolling_cycle_s)

    def run_lumped_matched(g_ser: np.ndarray) -> dict[str, Any]:
        q_st = cum_in = cum_out = merr = 0.0
        o_link = np.zeros(T, dtype=np.float64)
        o_cell = np.zeros(T, dtype=np.float64)
        for t in range(T):
            ad = min(float(f_in_ctm[t]), max(0.0, cap_link - q_st))
            out = min(q_st + ad, q_cap * float(g_ser[t]))
            q_st = q_st + ad - out
            cum_in += ad
            cum_out += out
            merr = max(merr, abs((cum_in - cum_out) - q_st))
            o_link[t] = min(1.0, q_st / cap_link)
            o_cell[t] = min(1.0, q_st / cap_cell)
        return {
            "occ_zon": o_cell,
            "occ_link": o_link,
            "admitted": cum_in,
            "unadmitted_vs_matched": max(0.0, matched_in_tot - cum_in),
            "max_mass_err": merr,
        }

    N_up = np.zeros(T + 1, dtype=np.float64)
    N_dn = np.zeros(T + 1, dtype=np.float64)
    inv_step = cum_in_l = cum_out_l = merr_l = 0.0
    ltm_stop = np.zeros(T, dtype=np.float64)
    ltm_link = np.zeros(T, dtype=np.float64)
    for t in range(T):
        recv_up = max(0.0, N_dn[max(0, t - tau_bw)] + cap_link - N_up[t])
        fi = min(float(f_in_ctm[t]), q_cap, recv_up)
        N_up[t + 1] = N_up[t] + fi
        send_dn = max(0.0, N_up[max(0, t - tau_ff)] - N_dn[t])
        fo = min(send_dn, q_cap * float(green[t]))
        N_dn[t + 1] = N_dn[t] + fo
        inv_step += fi - fo
        cum_in_l += fi
        cum_out_l += fo
        merr_l = max(merr_l, abs(inv_step - (N_up[t + 1] - N_dn[t + 1])), abs((cum_in_l - cum_out_l) - inv_step))
        q_stop = max(0.0, N_up[max(0, t + 1 - tau_ff)] - N_dn[t + 1])
        ltm_stop[t] = min(1.0, q_stop / cap_cell)
        ltm_link[t] = min(1.0, max(0.0, inv_step) / cap_link)

    return {
        "dx_eff_m": round(dx_eff, 4),
        "n_cells": int(n_cells),
        "cap_cell_veh": round(cap_cell, 4),
        "cap_link_veh": round(cap_link, 4),
        "tau_ff_s": int(tau_ff),
        "tau_bw_s": int(tau_bw),
        "cfl": round(vf * 1.0 / dx_eff, 4),
        "raw_inflow_veh": raw_tot,
        "matched_admitted_inflow_veh": matched_in_tot,
        "models": {
            "CycleAvg_4h_Const": run_lumped_matched(g_const),
            "CycleAvg_108s_Rolling": run_lumped_matched(g_roll),
            "PointQueue": run_lumped_matched(green),
            "Newell_LTM": {
                "occ_zon": ltm_stop,
                "occ_link": ltm_link,
                "admitted": cum_in_l,
                "unadmitted_vs_matched": max(0.0, matched_in_tot - cum_in_l),
                "max_mass_err": merr_l,
            },
            "Godunov_CTM": {
                "occ_zon": ctm_last_cell,
                "occ_link": ctm_link_avg,
                "admitted": cum_in_c,
                "unadmitted_vs_matched": 0.0,
                "max_mass_err": max_err_c,
            },
        },
    }


def eval_config(
    ph_ev: dict[tuple[str, str], list[tuple[float, int]]],
    det_ev: dict[tuple[str, str], list[tuple[float, int]]],
    approaches_cfg: list[dict[str, Any]],
    days: list[str],
) -> dict[str, Any]:
    t_start, t_end = 15 * 3600, 19 * 3600
    T = t_end - t_start

    day_rmse_z: dict[str, list[float]] = defaultdict(list)
    day_rmse_l: dict[str, list[float]] = defaultdict(list)
    preds_z: dict[str, list[np.ndarray]] = defaultdict(list)
    preds_l: dict[str, list[np.ndarray]] = defaultdict(list)
    obs_all: list[np.ndarray] = []
    max_err: dict[str, float] = {m: 0.0 for m in MODEL_NAMES}
    extra_unadm: dict[str, float] = {m: 0.0 for m in MODEL_NAMES}
    # Also compute exact raw-inflow v8 comparison side by side
    raw_day_rmse_z: dict[str, list[float]] = defaultdict(list)
    raw_day_rmse_l: dict[str, list[float]] = defaultdict(list)
    raw_unadm: dict[str, float] = {m: 0.0 for m in MODEL_NAMES}
    raw_max_err: dict[str, float] = {m: 0.0 for m in MODEL_NAMES}

    raw_tot_all = 0.0
    mat_tot_all = 0.0
    geom_info: dict[str, dict[str, Any]] = {}
    n_app_days = 0

    for day in days:
        for app in approaches_cfg:
            pe = ph_ev.get((day, app["phase"]), [])
            ae = det_ev.get((day, app["adv"]), [])
            se_list = [det_ev.get((day, ch), []) for ch in app["stop"]]
            if len(pe) < 20 or len(ae) < 100 or not any(len(s) > 100 for s in se_list):
                continue
            n_app_days += 1
            green = np.zeros(T, dtype=np.float64)
            st_g = 0
            p_idx = 0
            while p_idx < len(pe) and pe[p_idx][0] < t_start:
                st_g = 1 if pe[p_idx][1] == 1 else (0 if pe[p_idx][1] == 10 else st_g)
                p_idx += 1
            for s_i in range(T):
                ts = t_start + s_i
                while p_idx < len(pe) and pe[p_idx][0] <= ts:
                    st_g = 1 if pe[p_idx][1] == 1 else (0 if pe[p_idx][1] == 10 else st_g)
                    p_idx += 1
                green[s_i] = float(st_g)

            qin = np.zeros(T, dtype=np.float64)
            for ts, ec in ae:
                if ec == 82 and t_start <= ts < t_end:
                    qin[int(ts - t_start)] += 1.0

            s_occs = [r1a.compute_occ_1s(se, float(t_start), float(t_end)) for se in se_list if len(se) > 50]
            obs_10s = np.mean(s_occs, axis=0).reshape(-1, 10).mean(axis=1)
            obs_all.append(obs_10s)

            res_m = run_five_models_matched_inflow(qin, green, L=float(app["L_m"]), n_lanes=int(app["n_lanes"]))
            geom_info[app["name"]] = {
                "L_m": float(app["L_m"]),
                "n_lanes": int(app["n_lanes"]),
                "stop_channels": list(app["stop"]),
                "n_cells": res_m["n_cells"],
                "dx_eff_m": res_m["dx_eff_m"],
                "cap_cell_veh": res_m["cap_cell_veh"],
                "cap_link_veh": res_m["cap_link_veh"],
                "tau_ff_s": res_m["tau_ff_s"],
                "tau_bw_s": res_m["tau_bw_s"],
                "cfl": res_m["cfl"],
            }
            raw_tot_all += res_m["raw_inflow_veh"]
            mat_tot_all += res_m["matched_admitted_inflow_veh"]
            for m in MODEL_NAMES:
                mo = res_m["models"][m]
                pz = mo["occ_zon"].reshape(-1, 10).mean(axis=1)
                pl = mo["occ_link"].reshape(-1, 10).mean(axis=1)
                day_rmse_z[m].append(float(np.sqrt(np.mean((pz - obs_10s) ** 2))))
                day_rmse_l[m].append(float(np.sqrt(np.mean((pl - obs_10s) ** 2))))
                preds_z[m].append(pz)
                preds_l[m].append(pl)
                max_err[m] = max(max_err[m], float(mo["max_mass_err"]))
                extra_unadm[m] += float(mo["unadmitted_vs_matched"])

            res_r = r1a.simulate_five_models_stepwise(qin, green, L=float(app["L_m"]), n_lanes=int(app["n_lanes"]))
            for m in MODEL_NAMES:
                mr = res_r[m]
                pz = mr["occ_zon"].reshape(-1, 10).mean(axis=1)
                pl = mr["occ_nat"].reshape(-1, 10).mean(axis=1)
                raw_day_rmse_z[m].append(float(np.sqrt(np.mean((pz - obs_10s) ** 2))))
                raw_day_rmse_l[m].append(float(np.sqrt(np.mean((pl - obs_10s) ** 2))))
                raw_unadm[m] += float(mr["unadmitted"])
                raw_max_err[m] = max(raw_max_err[m], float(mr["max_mass_err"]))

    obs_cat = np.concatenate(obs_all) if obs_all else np.array([])
    b_4h_z = float(np.mean(day_rmse_z["CycleAvg_4h_Const"]))
    b_rl_z = float(np.mean(day_rmse_z["CycleAvg_108s_Rolling"]))
    b_4h_l = float(np.mean(day_rmse_l["CycleAvg_4h_Const"]))
    b_raw_4h_z = float(np.mean(raw_day_rmse_z["CycleAvg_4h_Const"]))

    matched_out = {}
    raw_out = {}
    for m in MODEL_NAMES:
        pzc = np.concatenate(preds_z[m])
        plc = np.concatenate(preds_l[m])
        mz_day = float(np.mean(day_rmse_z[m]))
        ml_day = float(np.mean(day_rmse_l[m]))
        mz_pool = float(np.sqrt(np.mean((pzc - obs_cat) ** 2)))
        ml_pool = float(np.sqrt(np.mean((plc - obs_cat) ** 2)))
        rz = float(np.corrcoef(pzc, obs_cat)[0, 1]) if np.std(pzc) > 1e-12 else 0.0
        rl = float(np.corrcoef(plc, obs_cat)[0, 1]) if np.std(plc) > 1e-12 else 0.0
        matched_out[m] = {
            "state_definition": STATE_DEFINITIONS[m],
            "rmse_10s_daymean_stopzone": round(mz_day, 4),
            "rmse_10s_pooled_stopzone": round(mz_pool, 4),
            "vs_4h_const_daymean_stopzone_pct": round(100.0 * (mz_day - b_4h_z) / b_4h_z, 2),
            "vs_108s_rolling_daymean_stopzone_pct": round(100.0 * (mz_day - b_rl_z) / b_rl_z, 2),
            "pearson_r_stopzone": round(rz, 4),
            "rmse_10s_daymean_link_avg": round(ml_day, 4),
            "rmse_10s_pooled_link_avg": round(ml_pool, 4),
            "vs_4h_const_daymean_link_avg_pct": round(100.0 * (ml_day - b_4h_l) / b_4h_l, 2),
            "pearson_r_link_avg": round(rl, 4),
            "extra_unadmitted_vs_ctm_stream_veh": round(extra_unadm[m], 4),
            "extra_unadmitted_pct": round(100.0 * extra_unadm[m] / max(1.0, mat_tot_all), 5),
            "max_stepwise_mass_error_veh": float(f"{max_err[m]:.3e}"),
        }
        rz_raw = float(np.mean(raw_day_rmse_z[m]))
        rl_raw = float(np.mean(raw_day_rmse_l[m]))
        raw_out[m] = {
            "rmse_10s_daymean_stopzone": round(rz_raw, 4),
            "vs_4h_const_daymean_stopzone_pct": round(100.0 * (rz_raw - b_raw_4h_z) / b_raw_4h_z, 2),
            "rmse_10s_daymean_link_avg": round(rl_raw, 4),
            "total_unadmitted_veh": round(raw_unadm[m], 2),
            "unadmitted_pct_of_raw": round(100.0 * raw_unadm[m] / max(1.0, raw_tot_all), 4),
            "max_stepwise_mass_error_veh": float(f"{raw_max_err[m]:.3e}"),
        }

    return {
        "n_approach_days": n_app_days,
        "geometry": geom_info,
        "total_raw_advance_arrivals_veh": round(raw_tot_all, 1),
        "shared_ctm_admitted_inflow_veh": round(mat_tot_all, 2),
        "shared_unadmitted_pct_of_raw": round(100.0 * (raw_tot_all - mat_tot_all) / max(1.0, raw_tot_all), 4),
        "models_matched_ctm_inflow": matched_out,
        "models_raw_inflow_v8_reference": raw_out,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--udot-dir", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0/udot_atspm_8229485")
    ap.add_argument("--out-json", required=True)
    args = ap.parse_args()

    t0 = time.monotonic()
    u_dir = Path(args.udot_dir)
    need_det = {"2", "4", "19", "20", "21", "32", "33", "34"}
    ph_ev: dict[tuple[str, str], list[tuple[float, int]]] = defaultdict(list)
    det_ev: dict[tuple[str, str], list[tuple[float, int]]] = defaultdict(list)

    with (u_dir / "5_7181.csv").open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        for row in csv.reader(f):
            if len(row) < 4:
                continue
            p = r1a.parse_dt_s(row[1])
            if p is None:
                continue
            day, sec = p
            if day not in r1a.DEV_DAYS and day not in r1a.CONF_DAYS:
                continue
            if not (14 * 3600 + 45 * 60 <= sec <= 19 * 3600 + 30 * 60):
                continue
            try:
                ec = int(row[2])
            except ValueError:
                continue
            ep = row[3].strip()
            if ec in (1, 8, 10) and ep in ("2", "6"):
                ph_ev[(day, ep)].append((sec, ec))
            elif ec in (81, 82) and ep in need_det:
                det_ev[(day, ep)].append((sec, ec))

    for k in ph_ev:
        ph_ev[k].sort()
    for k in det_ev:
        det_ev[k].sort()

    cfg_strict_2l3l = [
        {"name": "NB_Ph2_Strict2L", "phase": "2", "L_m": 115.82, "adv": "2", "stop": ["19", "20"], "n_lanes": 2},
        {"name": "SB_Ph6_Strict3L", "phase": "6", "L_m": 118.87, "adv": "4", "stop": ["32", "33", "34"], "n_lanes": 3},
    ]
    cfg_shared_3l3l = [
        {"name": "NB_Ph2_InclShared3L", "phase": "2", "L_m": 115.82, "adv": "2", "stop": ["19", "20", "21"], "n_lanes": 3},
        {"name": "SB_Ph6_Strict3L", "phase": "6", "L_m": 118.87, "adv": "4", "stop": ["32", "33", "34"], "n_lanes": 3},
    ]

    out = {
        "stage": "V10_1B_udot_signal7181_matched_boundary_5model_audit",
        "window_local": "15:00-19:00 (14,400 s per approach-day)",
        "method_note": (
            "Exact May 2018 BIFF8 relational join (VersionID=1923) for UDOT Signal 7181 (US-89 / 700 East corridor). "
            "Matches exact 29-m CTM discretization (4 cells: dx_eff = 28.955 m NB, 29.7175 m SB; vf = 17.88 m/s, "
            "w = 4.5 m/s, k_jam = 1/7.0 veh/m/lane; CFL = 0.6175 / 0.6017 — identical to v8). "
            "Under `models_matched_ctm_inflow`, ALL five models receive the identical CTM-admitted boundary stream "
            "f_in_ctm(t) to isolate internal dynamics from boundary-admission differences. State-to-occupancy mappings "
            "remain structurally family-specific and are explicitly reported for both terminal-cell scaling and whole-link density."
        ),
        "strict_through_2L_NB_3L_SB": {
            "DEV_May01_18": eval_config(ph_ev, det_ev, cfg_strict_2l3l, list(r1a.DEV_DAYS)),
            "CONF_May21_31": eval_config(ph_ev, det_ev, cfg_strict_2l3l, list(r1a.CONF_DAYS)),
        },
        "incl_shared_right_3L_NB_3L_SB_sensitivity": {
            "DEV_May01_18": eval_config(ph_ev, det_ev, cfg_shared_3l3l, list(r1a.DEV_DAYS)),
            "CONF_May21_31": eval_config(ph_ev, det_ev, cfg_shared_3l3l, list(r1a.CONF_DAYS)),
        },
        "elapsed_s": round(time.monotonic() - t0, 2),
    }

    out_p = Path(args.out_json)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(out, indent=2), encoding="utf-8")
    conf = out["strict_through_2L_NB_3L_SB"]["CONF_May21_31"]
    print(json.dumps({
        "ok": True,
        "conf_n_app_days": conf["n_approach_days"],
        "shared_unadm_pct": conf["shared_unadmitted_pct_of_raw"],
        "geometry": conf["geometry"],
        "matched_ctm_inflow_stopzone": {
            m: {
                "rmse": conf["models_matched_ctm_inflow"][m]["rmse_10s_daymean_stopzone"],
                "vs_4h_pct": conf["models_matched_ctm_inflow"][m]["vs_4h_const_daymean_stopzone_pct"],
                "extra_unadm_veh": conf["models_matched_ctm_inflow"][m]["extra_unadmitted_vs_ctm_stream_veh"],
                "r": conf["models_matched_ctm_inflow"][m]["pearson_r_stopzone"],
            }
            for m in MODEL_NAMES
        },
        "elapsed_s": out["elapsed_s"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

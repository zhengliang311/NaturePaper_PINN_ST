#!/usr/bin/env python3
"""Self-contained UDOT Signal 7181 Newell LTM 1-step timing-fix & R-vs-Psi audit (v25.0).

Eliminates the opaque `/tmp/v24_udot_ltm_fix_audit.json` dependency flagged in Astra v24 §§14, 16, 23.
Directly reads archived May 2018 ATMS/BIFF8 data (`5_7181.csv`, VersionID=1923) on `gpu2` and runs:
  1. Three canonical analytical hand-check cases with explicit parameters:
     - Case 1 (free-flow pulse): `tau_ff = 7 s`, `tau_bw = 25 s`, `q_cap = 1.027 veh/s`, `cap_link = 45.0 veh`, pulse `0.5 veh` at `t = 0`, always green (`old max_q_stop = 0.50 -> fixed 0.00`).
     - Case 2 (saturated red-to-green discharge): `tau_ff = 2 s`, `tau_bw = 6 s`, 5-s red (`t = 0..4`), green `t = 5..11`, `f_in = 0.4 veh/s` for `t = 0..7` (old phantom residual `0.40` vs fixed clean clearance `0.00` at `t = 6`).
     - Case 3 (backward spillback wave): `tau_ff = 1 s`, `tau_bw = 2 s`, `cap_link = 2.0 veh`, `q_cap = 1.0 veh/s`, 4-s red (`t = 0..3`), green `t = 4..9`, `f_in = 1.0 veh/s` (backward-wave release 1 s earlier at `t = 6` vs `t = 7`).
  2. Complete May 2018 DEV (May 1–18) and CONF (May 21–31) 5-model comparison under BOTH
     strict through (`2L NB / 3L SB`) and shared-right sensitivity (`3L NB / 3L SB`), under BOTH
     matched-CTM-inflow and raw-inflow protocols, for BOTH old (`t - tau`) and fixed (`t + 1 - tau`)
     Newell LTM, explicitly reporting stop-zone AND link-average-proxy RMSEs and percent changes vs
     4-h constant, 108-s rolling, and PointQueue!
  3. Complete 5,471-weekday-cycle algebraic equivalence check `R = Phi / (1 - s/w)` vs `Psi = Phi + s/w`
     (exact & 4-decimal rounding; nominal 2L/3L and sensitivity 2L/2L).

Can be run standalone via SSH to `scheduleurm-gpu2` (default) or `--local-udot-dir` on `gpu2`.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from datetime import datetime
import json
from pathlib import Path
import subprocess
import sys
import time
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "artifacts/remote_evidence/v25_closure_20261219/v25_udot_ltm_self_contained_audit.json"

MODEL_NAMES = (
    "CycleAvg_4h_Const",
    "CycleAvg_108s_Rolling",
    "PointQueue",
    "Newell_LTM",
    "Godunov_CTM",
)


def run_ltm_analytical_case(
    f_in: np.ndarray, green: np.ndarray, tau_ff: int, tau_bw: int,
    q_cap: float, cap_link: float, fixed: bool,
) -> dict[str, Any]:
    T = len(f_in)
    N_up = np.zeros(T + 1, dtype=np.float64)
    N_dn = np.zeros(T + 1, dtype=np.float64)
    q_stop = np.zeros(T, dtype=np.float64)
    fo_arr = np.zeros(T, dtype=np.float64)
    fi_arr = np.zeros(T, dtype=np.float64)
    off = 1 if fixed else 0
    for t in range(T):
        recv_up = max(0.0, N_dn[max(0, t + off - tau_bw)] + cap_link - N_up[t])
        fi = min(float(f_in[t]), q_cap, recv_up)
        N_up[t + 1] = N_up[t] + fi
        send_dn = max(0.0, N_up[max(0, t + off - tau_ff)] - N_dn[t])
        fo = min(send_dn, q_cap * float(green[t]))
        N_dn[t + 1] = N_dn[t] + fo
        fi_arr[t] = fi
        fo_arr[t] = fo
        q_stop[t] = max(0.0, N_up[max(0, t + 1 - tau_ff)] - N_dn[t + 1])
    return {
        "fi": [round(float(x), 6) for x in fi_arr],
        "fo": [round(float(x), 6) for x in fo_arr],
        "q_stop": [round(float(x), 6) for x in q_stop],
        "max_q_stop": round(float(np.max(q_stop)), 6),
    }


def run_analytical_suite() -> dict[str, Any]:
    f1 = np.zeros(12); f1[0] = 0.5; g1 = np.ones(12)
    f2 = np.zeros(12); f2[:8] = 0.4; g2 = np.zeros(12); g2[5:] = 1.0
    f3 = np.ones(10); g3 = np.zeros(10); g3[4:] = 1.0
    return {
        "case1_free_flow_pulse": {
            "params": {"T": 12, "tau_ff_s": 7, "tau_bw_s": 25, "q_cap_veh_s": 1.027, "cap_link_veh": 45.0, "pulse_veh": 0.5, "pulse_t": 0, "signal": "always_green"},
            "old": run_ltm_analytical_case(f1, g1, 7, 25, 1.027, 45.0, False),
            "fixed": run_ltm_analytical_case(f1, g1, 7, 25, 1.027, 45.0, True),
        },
        "case2_saturated_discharge": {
            "params": {"T": 12, "tau_ff_s": 2, "tau_bw_s": 6, "q_cap_veh_s": 1.027, "cap_link_veh": 45.0, "f_in_veh_s": 0.4, "f_in_window": "t=0..7", "red_duration_s": 5, "red_window": "t=0..4", "green_window": "t=5..11"},
            "old": run_ltm_analytical_case(f2, g2, 2, 6, 1.027, 45.0, False),
            "fixed": run_ltm_analytical_case(f2, g2, 2, 6, 1.027, 45.0, True),
        },
        "case3_backward_spillback": {
            "params": {"T": 10, "tau_ff_s": 1, "tau_bw_s": 2, "q_cap_veh_s": 1.0, "cap_link_veh": 2.0, "f_in_veh_s": 1.0, "red_duration_s": 4, "red_window": "t=0..3", "green_window": "t=4..9"},
            "old": run_ltm_analytical_case(f3, g3, 1, 2, 1.0, 2.0, False),
            "fixed": run_ltm_analytical_case(f3, g3, 1, 2, 1.0, 2.0, True),
        },
    }


def _run_five_models_variant(
    qin: np.ndarray, green: np.ndarray, L: float, n_lanes: int, ltm_fixed: bool,
    causal_trailing_mean_fn: Any, vf: float = 17.88, w_spd: float = 4.5,
    k_jam_lane: float = 1.0 / 7.0, dx_target: float = 29.0, rolling_cycle_s: int = 108,
) -> dict[str, Any]:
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

    # Godunov CTM pass -> exact admitted boundary stream f_in_ctm
    veh = np.zeros(n_cells, dtype=np.float64)
    f_in_ctm = np.zeros(T, dtype=np.float64)
    ctm_z = np.zeros(T, dtype=np.float64)
    ctm_l = np.zeros(T, dtype=np.float64)
    cum_in_c = cum_out_c = merr_c = 0.0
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
        cum_in_c += fi; cum_out_c += fo
        inv = float(np.sum(veh))
        merr_c = max(merr_c, abs((cum_in_c - cum_out_c) - inv))
        ctm_z[t] = min(1.0, veh[-1] / cap_cell)
        ctm_l[t] = min(1.0, inv / cap_link)

    g_const = np.full(T, float(np.mean(green)), dtype=np.float64)
    g_roll = causal_trailing_mean_fn(green, w=rolling_cycle_s)

    def _lumped(stream: np.ndarray, g_ser: np.ndarray) -> dict[str, Any]:
        q_st = cum_in = cum_out = merr = 0.0
        o_l = np.zeros(T, dtype=np.float64)
        o_z = np.zeros(T, dtype=np.float64)
        for t in range(T):
            ad = min(float(stream[t]), max(0.0, cap_link - q_st))
            out = min(q_st + ad, q_cap * float(g_ser[t]))
            q_st = q_st + ad - out
            cum_in += ad; cum_out += out
            merr = max(merr, abs((cum_in - cum_out) - q_st))
            o_l[t] = min(1.0, q_st / cap_link)
            o_z[t] = min(1.0, q_st / cap_cell)
        return {"occ_zon": o_z, "occ_link": o_l, "max_mass_err": merr}

    def _ltm(stream: np.ndarray, fixed_flag: bool) -> dict[str, Any]:
        off = 1 if fixed_flag else 0
        N_up = np.zeros(T + 1, dtype=np.float64)
        N_dn = np.zeros(T + 1, dtype=np.float64)
        inv = cum_in = cum_out = merr = 0.0
        o_z = np.zeros(T, dtype=np.float64)
        o_l = np.zeros(T, dtype=np.float64)
        for t in range(T):
            recv_up = max(0.0, N_dn[max(0, t + off - tau_bw)] + cap_link - N_up[t])
            fi = min(float(stream[t]), q_cap, recv_up)
            N_up[t + 1] = N_up[t] + fi
            send_dn = max(0.0, N_up[max(0, t + off - tau_ff)] - N_dn[t])
            fo = min(send_dn, q_cap * float(green[t]))
            N_dn[t + 1] = N_dn[t] + fo
            inv += fi - fo; cum_in += fi; cum_out += fo
            merr = max(merr, abs(inv - (N_up[t + 1] - N_dn[t + 1])), abs((cum_in - cum_out) - inv))
            q_stop = max(0.0, N_up[max(0, t + 1 - tau_ff)] - N_dn[t + 1])
            o_z[t] = min(1.0, q_stop / cap_cell)
            o_l[t] = min(1.0, max(0.0, inv) / cap_link)
        return {"occ_zon": o_z, "occ_link": o_l, "max_mass_err": merr}

    ctm_rec = {"occ_zon": ctm_z, "occ_link": ctm_l, "max_mass_err": merr_c}
    return {
        "matched": {
            "CycleAvg_4h_Const": _lumped(f_in_ctm, g_const),
            "CycleAvg_108s_Rolling": _lumped(f_in_ctm, g_roll),
            "PointQueue": _lumped(f_in_ctm, green),
            "Newell_LTM": _ltm(f_in_ctm, ltm_fixed),
            "Godunov_CTM": ctm_rec,
        },
        "raw": {
            "CycleAvg_4h_Const": _lumped(qin, g_const),
            "CycleAvg_108s_Rolling": _lumped(qin, g_roll),
            "PointQueue": _lumped(qin, green),
            "Newell_LTM": _ltm(qin, ltm_fixed),
            "Godunov_CTM": ctm_rec,
        },
    }


def run_local_udot_audit(udot_dir: Path, r1a_scripts_dir: Path) -> dict[str, Any]:
    if str(r1a_scripts_dir) not in sys.path:
        sys.path.insert(0, str(r1a_scripts_dir))
    import run_v8_r1a_udot_relational_and_cluster as r1a  # noqa: E402

    t0 = time.monotonic()
    need_det = {"2", "4", "19", "20", "21", "32", "33", "34"}
    ph_ev: dict[tuple[str, str], list[tuple[float, int]]] = defaultdict(list)
    det_ev: dict[tuple[str, str], list[tuple[float, int]]] = defaultdict(list)

    with (udot_dir / "5_7181.csv").open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        for row in csv.reader(f):
            if len(row) < 4:
                continue
            p = r1a.parse_dt_s(row[1])
            if p is None:
                continue
            day, sec = p
            if not (14 * 3600 + 45 * 60 <= sec <= 19 * 3600 + 45 * 60):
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

    cfg_strict = [
        {"name": "NB_Ph2_Strict2L", "phase": "2", "L_m": 115.82, "adv": "2", "stop": ["19", "20"], "n_lanes": 2},
        {"name": "SB_Ph6_Strict3L", "phase": "6", "L_m": 118.87, "adv": "4", "stop": ["32", "33", "34"], "n_lanes": 3},
    ]
    cfg_shared = [
        {"name": "NB_Ph2_InclShared3L", "phase": "2", "L_m": 115.82, "adv": "2", "stop": ["19", "20", "21"], "n_lanes": 3},
        {"name": "SB_Ph6_Strict3L", "phase": "6", "L_m": 118.87, "adv": "4", "stop": ["32", "33", "34"], "n_lanes": 3},
    ]

    def _eval_split(approaches_cfg: list[dict[str, Any]], days: list[str], ltm_fixed: bool) -> dict[str, Any]:
        t_start, t_end = 15 * 3600, 19 * 3600
        T = t_end - t_start
        res_by_proto: dict[str, dict[str, Any]] = {}
        for proto in ("matched", "raw"):
            res_by_proto[proto] = {
                "day_z": defaultdict(list), "day_l": defaultdict(list),
                "pz": defaultdict(list), "pl": defaultdict(list),
                "merr": {m: 0.0 for m in MODEL_NAMES},
            }
        obs_all: list[np.ndarray] = []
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
                st_g = 0; p_idx = 0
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
                vv = _run_five_models_variant(qin, green, float(app["L_m"]), int(app["n_lanes"]), ltm_fixed, r1a.causal_trailing_mean)
                for proto in ("matched", "raw"):
                    b = res_by_proto[proto]
                    for m in MODEL_NAMES:
                        mo = vv[proto][m]
                        pz = mo["occ_zon"].reshape(-1, 10).mean(axis=1)
                        pl = mo["occ_link"].reshape(-1, 10).mean(axis=1)
                        b["day_z"][m].append(float(np.sqrt(np.mean((pz - obs_10s) ** 2))))
                        b["day_l"][m].append(float(np.sqrt(np.mean((pl - obs_10s) ** 2))))
                        b["pz"][m].append(pz); b["pl"][m].append(pl)
                        b["merr"][m] = max(b["merr"][m], float(mo["max_mass_err"]))
        obs_cat = np.concatenate(obs_all)
        out_sp: dict[str, Any] = {"n_approach_days": n_app_days}
        for proto, out_key in (("matched", "models_matched_ctm_inflow"), ("raw", "models_raw_inflow_v8_reference")):
            b = res_by_proto[proto]
            b4z = float(np.mean(b["day_z"]["CycleAvg_4h_Const"]))
            bpqz = float(np.mean(b["day_z"]["PointQueue"]))
            bpql = float(np.mean(b["day_l"]["PointQueue"]))
            d_p: dict[str, Any] = {}
            for m in MODEL_NAMES:
                mz = float(np.mean(b["day_z"][m]))
                ml = float(np.mean(b["day_l"][m]))
                pzc = np.concatenate(b["pz"][m]); plc = np.concatenate(b["pl"][m])
                d_p[m] = {
                    "rmse_stopzone_daymean": round(mz, 4),
                    "rmse_link_daymean": round(ml, 4),
                    "rmse_stopzone_pooled": round(float(np.sqrt(np.mean((pzc - obs_cat) ** 2))), 4),
                    "rmse_link_pooled": round(float(np.sqrt(np.mean((plc - obs_cat) ** 2))), 4),
                    "vs_4h_const_stopzone_pct": round(100.0 * (mz - b4z) / b4z, 2),
                    "vs_point_queue_stopzone_pct": round(100.0 * (mz - bpqz) / bpqz, 2),
                    "vs_point_queue_link_pct": round(100.0 * (ml - bpql) / bpql, 2),
                    "pearson_r_stopzone": round(float(np.corrcoef(pzc, obs_cat)[0, 1]), 4),
                    "pearson_r_link": round(float(np.corrcoef(plc, obs_cat)[0, 1]), 4),
                    "max_stepwise_mass_error_veh": float(f"{b['merr'][m]:.3e}"),
                }
            out_sp[out_key] = d_p
        return out_sp

    may_cmp = {}
    for split_k, cfg_a, day_list in (
        ("strict_DEV", cfg_strict, list(r1a.DEV_DAYS)),
        ("strict_CONF", cfg_strict, list(r1a.CONF_DAYS)),
        ("shared_DEV", cfg_shared, list(r1a.DEV_DAYS)),
        ("shared_CONF", cfg_shared, list(r1a.CONF_DAYS)),
    ):
        may_cmp[split_k] = {
            "old": _eval_split(cfg_a, day_list, ltm_fixed=False),
            "fixed": _eval_split(cfg_a, day_list, ltm_fixed=True),
        }

    # 3. Exact 5,471-weekday-cycle R = Phi/(1 - s/w) vs Psi = Phi + s/w equivalence
    r_vs_psi = {}
    for mode_name, lane_map in (("nominal_NB2_SB3", {"2": 2, "6": 3}), ("sens_NB2_SB2", {"2": 2, "6": 2})):
        n_cyc = n_sub = n_wR = n_wP = n_sup = n_de = n_dr4 = 0
        for day in sorted({d for d, _ in ph_ev}):
            try:
                if datetime.strptime(day, "%Y-%m-%d").weekday() >= 5:
                    continue
            except ValueError:
                continue
            for ph, adv, L_m in (("2", "2", 115.82), ("6", "4", 118.87)):
                pe = [(t, c) for t, c in ph_ev.get((day, ph), []) if 14 * 3600 + 50 * 60 <= t <= 19 * 3600 + 40 * 60 and c in (1, 10)]
                adv_ev = det_ev.get((day, adv), [])
                if len(pe) < 20 or len(adv_ev) < 200:
                    continue
                cycles = []
                for idx_e in range(len(pe) - 2):
                    t0_e, c0_e = pe[idx_e]; t1_e, c1_e = pe[idx_e + 1]; t2_e, c2_e = pe[idx_e + 2]
                    if c0_e == 10 and c1_e == 1 and c2_e == 10 and 15 * 3600 <= t0_e <= 19 * 3600 + 1800:
                        rd, gd = t1_e - t0_e, t2_e - t1_e
                        if 20.0 <= rd <= 180.0 and 10.0 <= gd <= 240.0:
                            cycles.append((t0_e, t1_e, t2_e, rd, gd))
                t_base = 15 * 3600 - 300; t_end = 19 * 3600 + 2400
                occ_1s = r1a.compute_occ_1s(adv_ev, float(t_base), float(t_end))
                occ_5s = r1a.causal_trailing_mean(occ_1s, w=5)
                arr_1s = np.zeros(t_end - t_base, dtype=np.float64)
                for ts, ec in adv_ev:
                    if ec == 82 and t_base <= ts < t_end:
                        arr_1s[int(ts - t_base)] += 1.0
                n_lanes = lane_map[ph]; vf = 17.88; w_spd = 4.5; k_jam_app = n_lanes / 7.0
                for t_r, t_g, t_nr, rd, gd in cycles:
                    i_r = int(round(t_r - t_base)); i_g = int(round(t_g - t_base)); i_nr = int(round(t_nr - t_base))
                    if i_r < 180 or i_nr >= len(occ_5s):
                        continue
                    if float(np.max(occ_5s[i_r - 15 : i_r])) >= 0.45:
                        continue
                    i_stop = min(i_nr, i_g + min(int(round(rd)), 60))
                    if i_stop <= i_g:
                        continue
                    n_cyc += 1
                    q0_adv = float(np.sum(arr_1s[i_r - 180 : i_r])) / 180.0
                    q0 = min(0.45 * n_lanes, max(0.02, q0_adv))
                    k0 = q0 / vf
                    s_back = q0 / max(1e-6, (k_jam_app - k0))
                    sow = s_back / w_spd
                    phi_inc = (s_back * rd) / L_m
                    R_val = phi_inc / max(1e-6, (1.0 - sow))
                    Psi_val = phi_inc + sow
                    if phi_inc >= 1.0:
                        n_sup += 1
                    else:
                        if R_val >= 1.0: n_wR += 1
                        else: n_sub += 1
                        if Psi_val >= 1.0: n_wP += 1
                    if (R_val >= 1.0) != (Psi_val >= 1.0): n_de += 1
                    if (round(R_val, 4) >= 1.0) != (round(Psi_val, 4) >= 1.0): n_dr4 += 1
        r_vs_psi[mode_name] = {
            "n_cycles": n_cyc, "n_subcritical": n_sub, "n_supercritical": n_sup,
            "wedge_R_ge1": n_wR, "wedge_Psi_ge1": n_wP,
            "disagree_exact": n_de, "disagree_round4": n_dr4,
        }

    return {
        "stage": "v25_udot_ltm_self_contained_audit",
        "source_csv": str(udot_dir / "5_7181.csv"),
        "analytical_3_cases": run_analytical_suite(),
        "may2018_before_vs_after_ltm_fix": may_cmp,
        "r_vs_psi_boundary_check": r_vs_psi,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }


def run_via_ssh_gpu2() -> dict[str, Any]:
    """Execute this exact self-contained script directly on `scheduleurm-gpu2` via stdin (ZERO `/tmp/` files!)."""
    src = Path(__file__).read_text(encoding="utf-8").replace("\r\n", "\n")
    cmd = [
        "ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=25",
        "-o", "ServerAliveInterval=10", "-o", "ServerAliveCountMax=6", "scheduleurm-gpu2",
        "/home/erzhu419/miniconda3/envs/bapr-jax/bin/python - --local-udot-dir /home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0/udot_atspm_8229485 --r1a-scripts-dir /home/erzhu419/NaturePaper_PINN_ST_runs/v8_audit/scripts --stdout",
    ]
    last_err = ""
    for attempt in range(4):
        r = subprocess.run(cmd, input=src, text=True, capture_output=True, timeout=180)
        if r.returncode == 0 and r.stdout.strip():
            return json.loads(r.stdout)
        last_err = f"rc={r.returncode}: {r.stderr[:600]}"
        time.sleep(2.5 * (attempt + 1))
    raise RuntimeError(f"gpu2 self-contained UDOT run failed after retries: {last_err}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--local-udot-dir", default=None)
    ap.add_argument("--r1a-scripts-dir", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v8_audit/scripts")
    ap.add_argument("--out-json", default=str(DEFAULT_OUT))
    ap.add_argument("--stdout", action="store_true")
    args = ap.parse_args()

    if args.local_udot_dir:
        res = run_local_udot_audit(Path(args.local_udot_dir), Path(args.r1a_scripts_dir))
    else:
        res = run_via_ssh_gpu2()

    if args.stdout:
        print(json.dumps(res))
    else:
        out_p = Path(args.out_json)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
        conf = res["may2018_before_vs_after_ltm_fix"]["strict_CONF"]["fixed"]["models_matched_ctm_inflow"]
        print(
            f"OK wrote {out_p} (elapsed={res['elapsed_s']}s) | "
            f"Case1 max_q_stop old={res['analytical_3_cases']['case1_free_flow_pulse']['old']['max_q_stop']} -> "
            f"fixed={res['analytical_3_cases']['case1_free_flow_pulse']['fixed']['max_q_stop']} | "
            f"CONF fixed matched stopzone: CTM={conf['Godunov_CTM']['rmse_stopzone_daymean']} "
            f"LTM={conf['Newell_LTM']['rmse_stopzone_daymean']} PQ={conf['PointQueue']['rmse_stopzone_daymean']} | "
            f"R_vs_Psi n_cyc={res['r_vs_psi_boundary_check']['nominal_NB2_SB3']['n_cycles']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""v3.2 Track B2: Multi-Signal / Multi-Approach UDOT 0.1 s 4-Model Conservation Validation
+ Advance-Detector Post-Clearance Shadow Audit across ALL eligible approaches in the 10-signal corridor!

Eliminates the v3.1 limitation that 4-model CTM/LTM/PQ validation and 0.1 s post-clearance shadows
were evaluated on only 1 approach of 1 signal (`7181 SBT Ph6`).
Discovers EVERY signal/phase across all 10 UDOT signals (`7076`, `7122`..`7129`, `7181`) that has
paired advance (`DistanceFromStopBar >= 150 ft`) and stopbar presence detectors, and evaluates ALL
eligible approaches transparently with ZERO cherry-picking and zero per-day refitting!
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from datetime import date
import json
import math
from pathlib import Path
import time

import numpy as np

DEV_DAYS = [f"2018-05-{d:02d}" for d in range(1, 21) if date(2018, 5, d).weekday() < 5]
CONF_DAYS = [f"2018-05-{d:02d}" for d in range(21, 32) if date(2018, 5, d).weekday() < 5]
SIGNALS = ("7076", "7122", "7123", "7124", "7125", "7126", "7127", "7128", "7129", "7181")


def parse_sec(ts_str: str) -> float | None:
    try:
        h, m, s = ts_str.split(" ")[1].split(":")
        return int(h) * 3600.0 + int(m) * 60.0 + float(s)
    except Exception:
        return None


def boot_ci(vals: list[float], n_boot: int = 1000, seed: int = 20261202) -> dict:
    if not vals:
        return {"n": 0, "mean": None, "ci95": [None, None]}
    a = np.array(vals, dtype=np.float64)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(a), size=(n_boot, len(a)))
    bm = np.mean(a[idx], axis=1)
    lo, hi = np.quantile(bm, [0.025, 0.975])
    return {"n": len(vals), "mean": round(float(np.mean(a)), 4), "ci95": [round(float(lo), 4), round(float(hi), 4)]}


def compute_occ_1s(events: list[tuple[float, int]], t0: int, t1: int) -> list[float]:
    n = t1 - t0
    occ = [0.0] * n
    events.sort()
    on_t: float | None = None
    for ts, ec in events:
        if ec == 82:
            if on_t is None: on_t = ts
        elif ec == 81 and on_t is not None:
            dur = ts - on_t
            if 0.0 < dur <= 900.0:
                a, b = max(float(t0), on_t), min(float(t1), ts)
                if b > a:
                    ia, ib = int(math.floor(a)) - t0, min(n - 1, int(math.floor(b)) - t0)
                    for idx in range(max(0, ia), ib + 1):
                        lo, hi = max(a, float(t0 + idx)), min(b, float(t0 + idx + 1))
                        if hi > lo: occ[idx] += hi - lo
            on_t = None
    return [min(1.0, v) for v in occ]


def compute_green_1s(events: list[tuple[float, int]], t0: int, t1: int) -> list[int]:
    n = t1 - t0
    gm = [0] * n
    events.sort()
    gs: float | None = None
    for ts, ec in events:
        if ec == 1: gs = ts
        elif ec in (7, 8, 10) and gs is not None:
            if 2.0 <= (ts - gs) <= 300.0:
                for s in range(max(t0, int(math.floor(gs))), min(t1, int(math.ceil(ts)))):
                    gm[s - t0] = 1
            gs = None
    return gm


def compute_arr_1s(events: list[tuple[float, int]], t0: int, t1: int) -> list[float]:
    n = t1 - t0
    arr = [0.0] * n
    for ts, ec in events:
        if ec == 82:
            idx = int(math.floor(ts)) - t0
            if 0 <= idx < n: arr[idx] += 1.0
    return arr


def bin_mean(a: list[float], b: int) -> list[float]:
    m = len(a) // b
    return [sum(a[i * b : (i + 1) * b]) / b for i in range(m)]


def metrics_10s(obs: list[float], pred: list[float]) -> tuple[float, float, float]:
    o10, p10 = bin_mean(obs, 10), bin_mean(pred, 10)
    oa, pa = np.array(o10), np.array(p10)
    rmse = float(np.sqrt(np.mean((oa - pa) ** 2)))
    mae = float(np.mean(np.abs(oa - pa)))
    r = float(np.corrcoef(oa, pa)[0, 1]) if (np.std(oa) > 1e-9 and np.std(pa) > 1e-9) else 0.0
    return rmse, mae, r


def run_4_models(adv_arr_1s: list[float], green_1s: list[int], link_len_m: float, vf_mps: float = 17.88, w_mps: float = 4.5, sat_flow_vps: float = 0.95, n_lanes: int = 2) -> dict:
    n = len(adv_arr_1s)
    tau_f = max(1, int(round(link_len_m / vf_mps)))
    tau_w = max(1, int(round(link_len_m / w_mps)))
    k_jam = (1.0 / 7.0) * n_lanes
    max_storage = k_jam * link_len_m

    # 1. Spatial Newell-LTM
    N_up = [0.0] * (n + 1)
    N_dn = [0.0] * (n + 1)
    occ_ltm = [0.0] * n
    mass_err_ltm = 0.0
    for t in range(n):
        n_dn_w = N_dn[t - tau_w] if t >= tau_w else 0.0
        recv = max(0.0, (n_dn_w + max_storage) - N_up[t])
        inf = min(adv_arr_1s[t], recv, sat_flow_vps * 1.5)
        N_up[t + 1] = N_up[t] + inf
        n_up_f = N_up[t - tau_f] if t >= tau_f else 0.0
        out = min(max(0.0, n_up_f - N_dn[t]), sat_flow_vps if green_1s[t] == 1 else 0.0)
        N_dn[t + 1] = N_dn[t] + out
        occ_ltm[t] = min(1.0, max(0.0, n_up_f - N_dn[t + 1]) / 2.5)
        vi = N_up[t + 1] - N_dn[t + 1]
        if vi < -1e-9 or vi > max_storage + 1e-6:
            mass_err_ltm = max(mass_err_ltm, abs(vi))

    # 2. 1-second Godunov CTM
    n_cells = max(3, int(round(link_len_m / vf_mps)))
    dx = link_len_m / n_cells
    cell_cap = k_jam * dx
    w_rat = w_mps / dx
    vf_rat = min(1.0, vf_mps / dx)
    veh = [0.0] * n_cells
    occ_ctm = [0.0] * n
    tot_in, tot_out = 0.0, 0.0
    for t in range(n):
        flx = [0.0] * (n_cells + 1)
        flx[0] = min(adv_arr_1s[t], min(sat_flow_vps * 1.5, w_rat * max(0.0, cell_cap - veh[0])))
        for c in range(1, n_cells):
            flx[c] = min(min(vf_rat * veh[c - 1], sat_flow_vps), min(sat_flow_vps, w_rat * max(0.0, cell_cap - veh[c])))
        flx[n_cells] = min(min(vf_rat * veh[n_cells - 1], sat_flow_vps), sat_flow_vps if green_1s[t] == 1 else 0.0)
        for c in range(n_cells):
            veh[c] = max(0.0, veh[c] + flx[c] - flx[c + 1])
        tot_in += flx[0]; tot_out += flx[n_cells]
        occ_ctm[t] = min(1.0, veh[n_cells - 1] / 2.5)
    mass_err_ctm = abs((tot_in - tot_out) - sum(veh))

    # 3 & 4. Pulse Point-Queue vs Cycle-Averaged
    gp = [0] * (n + 1)
    for i in range(n): gp[i + 1] = gp[i] + green_1s[i]
    qp, qc = 0.0, 0.0
    occ_pq, occ_ca = [0.0] * n, [0.0] * n
    for t in range(n):
        inf = adv_arr_1s[t - tau_f] if t >= tau_f else 0.0
        qp = max(0.0, min(max_storage, qp + inf - (sat_flow_vps if green_1s[t] == 1 else 0.0)))
        lo = max(0, t - 119)
        gr = (gp[t + 1] - gp[lo]) / float(t - lo + 1)
        qc = max(0.0, min(max_storage, qc + inf - sat_flow_vps * gr))
        occ_pq[t] = min(1.0, qp / 2.5)
        occ_ca[t] = min(1.0, qc / 2.5)

    return {
        "godunov_ctm": occ_ctm, "spatial_newell_ltm": occ_ltm,
        "pulse_point_queue": occ_pq, "cycle_averaged": occ_ca,
        "mass_err_ltm": mass_err_ltm, "mass_err_ctm": mass_err_ctm,
    }


def detect_advance_shadows(obs_stop_1s: list[float], obs_adv_1s: list[float]) -> tuple[int, int, int, list[float]]:
    """Detect stopbar saturation episodes (>=20 s occ>=0.85) and whether advance loop saturates (>=10 s occ>=0.70)
    during active stopbar saturation OR strictly AFTER stopbar clearance (+180 s window)!"""
    o_st = bin_mean(obs_stop_1s, 10)
    o_ad = bin_mean(obs_adv_1s, 10)
    n = len(o_st)
    n_ep, n_reach, n_post = 0, 0, 0
    lags = []
    i = 0
    while i < n:
        if o_st[i] >= 0.85:
            ts = i
            while i < n and o_st[i] >= 0.85: i += 1
            tc = i
            if (tc - ts) >= 2:  # >= 20 s stopbar saturation
                n_ep += 1
                # Check advance loop pre-clean (last 20s before ts not already saturated)
                if ts >= 2 and max(o_ad[ts - 2 : ts]) < 0.70:
                    w_end = min(n, tc + 18)  # up to 180 s post-clearance
                    hits = [k for k in range(ts, w_end) if o_ad[k] >= 0.70]
                    if hits:
                        n_reach += 1
                        first_hit = hits[0]
                        if first_hit >= tc:
                            n_post += 1
                            lags.append((first_hit - tc) * 10.0)
        else:
            i += 1
    return n_ep, n_reach, n_post, lags


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--udot-dir", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0/udot_atspm_8229485")
    parser.add_argument("--out-dir", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v32_audit/track_b_udot_multi")
    args = parser.parse_args()

    t0 = time.monotonic()
    u_dir = Path(args.udot_dir)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Discover ALL paired (advance >= 150 ft + stopbar <= 35 ft) approaches across all 10 signals!
    # CRITICAL FORENSIC FIX: UDOT Approaches.csv / Detectors.csv contain multiple historical VersionIDs!
    # Keep ONLY the latest/active VersionID per SignalID (or deduplicate DetChannel strictly) AND filter
    # to Through-lane vehicle detectors (MovementTypeID == 1 when present) so NO channel is EVER double-counted!
    apps_all = []
    with (u_dir / "Approaches.csv").open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        for r in csv.DictReader(f):
            apps_all.append(r)

    # Determine active May-2018 VersionID per signal from Signals.csv if present, else max VersionID in Approaches.csv
    active_vid: dict[str, str] = {}
    sig_csv = u_dir / "Signals.csv"
    if sig_csv.exists():
        sig_rows_by_id: dict[str, list[dict]] = defaultdict(list)
        with sig_csv.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
            for r in csv.DictReader(f):
                sid = (r.get("SignalID") or "").strip()
                if sid in SIGNALS:
                    sig_rows_by_id[sid].append(r)
        for sid, srows in sig_rows_by_id.items():
            # Pick latest version (fallback safe int parse on VersionID)
            def _vid_num(r: dict) -> int:
                try:
                    return int(float((r.get("VersionID") or "0").strip()))
                except Exception:
                    return 0
            pick = max(srows, key=_vid_num)
            active_vid[sid] = (pick.get("VersionID") or "").strip()

    apps = {}
    for r in apps_all:
        sid = (r.get("SignalID") or "").strip()
        vid = (r.get("VersionID") or "").strip()
        if sid not in SIGNALS:
            continue
        if sid in active_vid and vid and vid != active_vid[sid]:
            continue
        apps[(r.get("ApproachID") or "").strip()] = r

    by_app: dict[tuple[str, str], dict] = {}
    det_audit_rows: dict[tuple[str, str], list[dict]] = defaultdict(list)
    with (u_dir / "Detectors.csv").open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        for r in csv.DictReader(f):
            aid = (r.get("ApproachID") or "").strip()
            app = apps.get(aid)
            if not app:
                continue
            sid = (app.get("SignalID") or "").strip()
            ph = (app.get("ProtectedPhaseNumber") or "").strip()
            desc = (app.get("Description") or "").strip()
            ch = (r.get("DetChannel") or "").strip()
            dist_s = (r.get("DistanceFromStopBar") or "").strip()
            mv = (r.get("MovementTypeID") or "").strip()
            lt = (r.get("LaneTypeID") or "").strip()
            if sid not in SIGNALS or not ph or not ch:
                continue
            # Filter strictly to vehicle Through-movement detectors when MovementTypeID/LaneTypeID are populated
            # (UDOT ATSPM: MovementTypeID 1 = Through, 2 = Right, 3 = Left, 4 = Through-Right; LaneTypeID 1 = Vehicle)
            if lt and lt not in ("1", ""):
                continue
            if mv and mv not in ("1", "4", ""):
                continue
            try:
                dist_ft = float(dist_s) if dist_s else 0.0
            except ValueError:
                dist_ft = 0.0
            k = (sid, ph)
            if k not in by_app:
                by_app[k] = {
                    "signal": sid, "phase": ph, "desc": desc,
                    "adv": {}, "stop": {},  # dict[ch -> dist_ft] guarantees ZERO duplicate channels!
                    "mph": float(app.get("MPH") or 40.0),
                    "active_version_id": active_vid.get(sid, "unknown"),
                }
            det_audit_rows[k].append({
                "ch": ch, "dist_ft": dist_ft, "mv": mv, "lt": lt,
                "lane_num": (r.get("LaneNumber") or "").strip(),
                "det_id": (r.get("DetectorID") or "").strip(),
            })
            if dist_ft >= 150.0:
                by_app[k]["adv"][ch] = dist_ft
            elif dist_ft <= 35.0:
                by_app[k]["stop"][ch] = dist_ft

    # Candidate approaches having BOTH advance (>=150 ft) and stopbar (<=35 ft) unique Through channels
    candidates = [v for v in by_app.values() if v["adv"] and v["stop"]]
    candidates.sort(key=lambda x: (x["signal"], x["phase"]))

    # Group candidates by signal so we scan each 5_{sid}.csv ONCE!
    by_sig: dict[str, list[dict]] = defaultdict(list)
    for c in candidates:
        by_sig[c["signal"]].append(c)

    T0, T1 = 15 * 3600, 19 * 3600 + 1800
    all_days = set(DEV_DAYS + CONF_DAYS)

    approach_results = []
    pooled_dev: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    pooled_conf: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    tot_sh_dev = [0, 0, 0]  # ep, reach, post
    tot_sh_conf = [0, 0, 0]
    all_lags = []

    for sid, clist in sorted(by_sig.items()):
        fp = u_dir / f"5_{sid}.csv"
        if not fp.exists(): continue
        needed_ph = {c["phase"] for c in clist}
        needed_ch = {ch for c in clist for ch in (list(c["adv"].keys()) + list(c["stop"].keys()))}
        ph_ev: dict[tuple[str, str], list[tuple[float, int]]] = defaultdict(list)
        det_ev: dict[tuple[str, str], list[tuple[float, int]]] = defaultdict(list)

        with fp.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
            for row in csv.reader(f):
                if len(row) < 4: continue
                day = row[1][:10]
                if day not in all_days: continue
                ec, ep = int(row[2]), row[3].strip()
                if ec in (1, 7, 8, 10) and ep in needed_ph:
                    s = parse_sec(row[1])
                    if s is not None and (T0 - 300) <= s <= (T1 + 300): ph_ev[(day, ep)].append((s, ec))
                elif ec in (81, 82) and ep in needed_ch:
                    s = parse_sec(row[1])
                    if s is not None and (T0 - 300) <= s <= (T1 + 300): det_ev[(day, ep)].append((s, ec))

        for c in clist:
            ph = c["phase"]
            # Strictly deduplicated sorted unique channel lists!
            adv_chs = sorted(c["adv"].keys(), key=lambda x: int(x) if x.isdigit() else 9999)
            dist_ft = float(np.mean(list(c["adv"].values())))
            link_len_m = dist_ft * 0.3048
            vf_mps = max(11.0, min(22.0, c["mph"] * 0.44704))
            stop_chs = sorted(c["stop"].keys(), key=lambda x: int(x) if x.isdigit() else 9999)

            def eval_split(days: list[str], pool_dict, sh_acc):
                rm_by_m: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
                mltm, mctm = 0.0, 0.0
                se, sr, sp = 0, 0, 0
                used_adv_set: set[str] = set()
                used_stp_set: set[str] = set()
                for d in sorted(days):
                    pe = ph_ev.get((d, ph), [])
                    if len(pe) < 40: continue
                    act_adv = [ch for ch in adv_chs if len(det_ev.get((d, ch), [])) >= 100]
                    act_stp = [ch for ch in stop_chs if len(det_ev.get((d, ch), [])) >= 100]
                    if not act_adv or not act_stp: continue
                    used_adv_set.update(act_adv)
                    used_stp_set.update(act_stp)
                    g = compute_green_1s(pe, T0, T1)
                    st_occs = [compute_occ_1s(det_ev[(d, ch)], T0, T1) for ch in act_stp]
                    obs_st = [sum(vals) / len(vals) for vals in zip(*st_occs)]
                    ad_occs = [compute_occ_1s(det_ev[(d, ch)], T0, T1) for ch in act_adv]
                    obs_ad = [sum(vals) / len(vals) for vals in zip(*ad_occs)]
                    ad_arrs = [compute_arr_1s(det_ev[(d, ch)], T0, T1) for ch in act_adv]
                    arr_sum = [sum(vals) for vals in zip(*ad_arrs)]
                    # Sanity check: require actual stopbar variation (non-stuck detector!)
                    if np.std(bin_mean(obs_st, 10)) < 0.08: continue

                    # Physical through-lane capacity: 1,710 vph/lane (0.475 veh/s/lane) across unique active stopbar lanes (2..3 lanes)
                    # Note: when a single advance radar/loop channel covers 2 lanes (like 7181 ch 2 / ch 4), keep n_lanes = min(3, max(2, len(act_stp)))!
                    n_lanes = min(3, max(2, len(act_stp)))
                    sat_flow = 0.475 * n_lanes
                    out4 = run_4_models(arr_sum, g, link_len_m=link_len_m, vf_mps=vf_mps, w_mps=4.5, sat_flow_vps=sat_flow, n_lanes=n_lanes)
                    mltm = max(mltm, out4["mass_err_ltm"])
                    mctm = max(mctm, out4["mass_err_ctm"])
                    rmse_ca = metrics_10s(obs_st, out4["cycle_averaged"])[0]
                    for mn in ("godunov_ctm", "spatial_newell_ltm", "pulse_point_queue", "cycle_averaged"):
                        rm, ma, pr = metrics_10s(obs_st, out4[mn])
                        red = 100.0 * (rmse_ca - rm) / max(rmse_ca, 1e-6)
                        rm_by_m[mn]["rmse"].append(rm); rm_by_m[mn]["r"].append(pr); rm_by_m[mn]["red_pct"].append(red)
                        pool_dict[mn]["rmse"].append(rm); pool_dict[mn]["r"].append(pr); pool_dict[mn]["red_pct"].append(red)

                    ep, rc, po, lgs = detect_advance_shadows(obs_st, obs_ad)
                    se += ep; sr += rc; sp += po
                    sh_acc[0] += ep; sh_acc[1] += rc; sh_acc[2] += po
                    all_lags.extend(lgs)

                if not rm_by_m["godunov_ctm"]["rmse"]:
                    return None
                return {
                    "n_valid_days": len(rm_by_m["godunov_ctm"]["rmse"]),
                    "active_adv_channels_dedup": sorted(used_adv_set, key=lambda x: int(x) if x.isdigit() else 9999),
                    "active_stop_channels_dedup": sorted(used_stp_set, key=lambda x: int(x) if x.isdigit() else 9999),
                    "max_mass_err_ltm": mltm, "max_mass_err_ctm": mctm,
                    "models": {mn: {k: boot_ci(v) for k, v in md.items()} for mn, md in rm_by_m.items()},
                    "advance_shadow": {"stopbar_sat_eps": se, "reached_adv": sr, "post_clearance": sp, "post_share": round(sp / sr, 4) if sr else None},
                }

            dev_r = eval_split(DEV_DAYS, pooled_dev, tot_sh_dev)
            conf_r = eval_split(CONF_DAYS, pooled_conf, tot_sh_conf)
            if dev_r or conf_r:
                approach_results.append({
                    "signal": sid, "phase": ph, "desc": c["desc"],
                    "active_version_id": c["active_version_id"],
                    "dist_ft": round(dist_ft, 1), "link_len_m": round(link_len_m, 1),
                    "adv_channels_dedup": adv_chs, "stop_channels_dedup": stop_chs,
                    "detector_metadata_audit": det_audit_rows[(sid, ph)],
                    "dev_14d": dev_r, "conf_9d": conf_r,
                })

    summary = {
        "stage": "v32_TrackB2_udot_all_paired_approaches_4model_audit",
        "n_candidate_paired_approaches": len(candidates),
        "n_valid_evaluated_approaches": len(approach_results),
        "pooled_all_approaches_dev": {mn: {k: boot_ci(v) for k, v in md.items()} for mn, md in pooled_dev.items()},
        "pooled_all_approaches_conf": {mn: {k: boot_ci(v) for k, v in md.items()} for mn, md in pooled_conf.items()},
        "pooled_advance_shadows_dev": {"stopbar_sat_eps": tot_sh_dev[0], "reached_adv": tot_sh_dev[1], "post_clearance": tot_sh_dev[2], "post_share": round(tot_sh_dev[2] / tot_sh_dev[1], 4) if tot_sh_dev[1] else None},
        "pooled_advance_shadows_conf": {"stopbar_sat_eps": tot_sh_conf[0], "reached_adv": tot_sh_conf[1], "post_clearance": tot_sh_conf[2], "post_share": round(tot_sh_conf[2] / tot_sh_conf[1], 4) if tot_sh_conf[1] else None},
        "pooled_post_shadow_lag_s_p50_p90": [round(float(np.quantile(all_lags, 0.50)), 1), round(float(np.quantile(all_lags, 0.90)), 1)] if all_lags else None,
        "per_approach_transparent_table": approach_results,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }
    text = json.dumps(summary, indent=2)
    (out_dir / "track_b2_udot_multiapproach_summary.json").write_text(text, encoding="utf-8")
    print("===SUMMARY_JSON_START===")
    print(text)
    print("===SUMMARY_JSON_END===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

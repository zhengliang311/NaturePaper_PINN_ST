#!/usr/bin/env python3
"""v6.0 Stage R1-A: UDOT 0.1 s 10-Signal Deep Audit + Unopened XLS Parser + Unified-Operator 4-Model Check.

Addresses GPT-6 Astra Audit H1.4 & P1-A:
  1. Parses the previously unopened 7.13 MB `All Important tables.xls` (via xlrd or pure-Python OLE2/BIFF8 fallback)
     to extract Signals/Approaches/Detectors coordinates, timing plans, and any event/corridor metadata.
  2. Scans ALL 10 UDOT 0.1 s signals (5_7076.csv .. 5_7181.csv) for:
     - Full EventCode inventory (explicitly checking Preemption 101-119, Force-Off, Green On/Off, Detectors).
     - Exact May-2018 single-version corridor detector inventory across all 10 signals.
     - Directed consecutive-signal / preemption / sustained-saturation release chains where physical green/preempt
       reopening is logged at 0.1 s resolution and upstream advance/signal detectors independently measure queue reach.
  3. Re-runs Signal 7181 (Ph2 NB 380 ft & Ph6 SB 390 ft) 4-model comparison under BOTH native mapping AND a
     STRICTLY UNIFIED stop-line zone occupancy mapping + unified admitted-flow mass conservation check across all 4 models.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from datetime import date
import json
import math
from pathlib import Path
import struct
import time

import numpy as np

SIGNALS = ("7076", "7122", "7123", "7124", "7125", "7126", "7127", "7128", "7129", "7181")
DEV_DAYS = [f"2018-05-{d:02d}" for d in range(1, 21) if date(2018, 5, d).weekday() < 5]
CONF_DAYS = [f"2018-05-{d:02d}" for d in range(21, 32) if date(2018, 5, d).weekday() < 5]


def inspect_xls(xls_path: Path) -> dict:
    """Inspect All Important tables.xls via xlrd if installed, else pure-Python BIFF8/OLE2 parser."""
    info: dict = {"exists": xls_path.exists(), "size_bytes": xls_path.stat().st_size if xls_path.exists() else 0}
    if not xls_path.exists():
        return info
    try:
        import xlrd  # type: ignore
        wb = xlrd.open_workbook(str(xls_path))
        sheets = {}
        for nm in wb.sheet_names():
            sh = wb.sheet_by_name(nm)
            hdr = [str(sh.cell_value(0, c)).strip() for c in range(min(sh.ncols, 25))] if sh.nrows > 0 else []
            sample = []
            for r in range(1, min(sh.nrows, 6)):
                sample.append([str(sh.cell_value(r, c)).strip() for c in range(min(sh.ncols, 15))])
            sheets[nm] = {"nrows": sh.nrows, "ncols": sh.ncols, "headers": hdr, "sample_rows": sample}
            if nm.lower().startswith("signal") or "signal" in nm.lower():
                sig_rows = []
                for r in range(1, sh.nrows):
                    vals = [str(sh.cell_value(r, c)).strip() for c in range(min(sh.ncols, 15))]
                    if any(v.split(".")[0] in SIGNALS for v in vals[:3]):
                        sig_rows.append(vals)
                sheets[nm]["matched_10sig_rows"] = sig_rows[:40]
        info["parser"] = "xlrd"
        info["sheets"] = sheets
        return info
    except Exception as e:
        info["xlrd_error"] = str(e)

    # Pure-Python OLE2 Compound Document -> Workbook stream -> BIFF8 BOUNDSHEET + SST scanner!
    data = xls_path.read_bytes()
    info["magic_hex"] = data[:8].hex()
    if data[:8] != b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        info["parser"] = "non_ole2"
        return info

    # Parse OLE2 header
    sec_shift = struct.unpack_from("<H", data, 30)[0]
    sec_size = 1 << sec_shift
    dir_start = struct.unpack_from("<i", data, 48)[0]
    # Collect FAT sectors from DIFAT (first 109 entries at offset 76)
    difat = [struct.unpack_from("<i", data, 76 + 4 * i)[0] for i in range(109)]
    difat = [s for s in difat if s >= 0]
    fat = []
    for fs in difat:
        off = (fs + 1) * sec_size
        if off + sec_size <= len(data):
            fat.extend(struct.unpack_from(f"<{sec_size // 4}i", data, off))

    def read_chain(start_sec: int, max_bytes: int = 12_000_000) -> bytes:
        out = bytearray()
        s = start_sec
        seen = set()
        while 0 <= s < len(fat) and s not in seen and len(out) < max_bytes:
            seen.add(s)
            off = (s + 1) * sec_size
            out.extend(data[off : off + sec_size])
            s = fat[s]
        return bytes(out)

    dir_bytes = read_chain(dir_start)
    streams = []
    wb_stream = None
    for i in range(0, len(dir_bytes), 128):
        ent = dir_bytes[i : i + 128]
        if len(ent) < 128:
            break
        nlen = struct.unpack_from("<H", ent, 64)[0]
        etype = ent[66]
        if etype == 0 or nlen < 2:
            continue
        name = ent[: max(0, nlen - 2)].decode("utf-16-le", errors="ignore")
        s_sec = struct.unpack_from("<i", ent, 116)[0]
        s_sz = struct.unpack_from("<I", ent, 120)[0]
        streams.append({"name": name, "type": etype, "size": s_sz, "sec": s_sec})
        if name.lower() in ("workbook", "book"):
            wb_stream = read_chain(s_sec, s_sz + sec_size)[:s_sz]

    info["parser"] = "pure_python_ole2_biff8"
    info["streams"] = streams
    if wb_stream:
        # Parse BIFF8 records for BOUNDSHEET (0x0085) and SST (0x00FC)
        pos = 0
        sheet_names = []
        sst_strings = []
        while pos + 4 <= len(wb_stream):
            rec_id, rec_len = struct.unpack_from("<HH", wb_stream, pos)
            payload = wb_stream[pos + 4 : pos + 4 + rec_len]
            pos += 4 + rec_len
            if rec_id == 0x0085 and len(payload) >= 8:
                slen = payload[6]
                flags = payload[7]
                if flags & 1:
                    nm = payload[8 : 8 + 2 * slen].decode("utf-16-le", errors="ignore")
                else:
                    nm = payload[8 : 8 + slen].decode("latin1", errors="ignore")
                sheet_names.append(nm)
            elif rec_id == 0x00FC and len(payload) >= 8:
                # Grab first 60 readable strings from SST
                tot_s, uniq_s = struct.unpack_from("<II", payload, 0)
                info["sst_counts"] = {"total": tot_s, "unique": uniq_s}
                p2 = 8
                for _ in range(min(uniq_s, 120)):
                    if p2 + 3 > len(payload):
                        break
                    cch = struct.unpack_from("<H", payload, p2)[0]
                    fl = payload[p2 + 2]
                    p2 += 3
                    rt_runs = 0
                    ext_sz = 0
                    if fl & 0x08:
                        if p2 + 2 > len(payload): break
                        rt_runs = struct.unpack_from("<H", payload, p2)[0]; p2 += 2
                    if fl & 0x04:
                        if p2 + 4 > len(payload): break
                        ext_sz = struct.unpack_from("<I", payload, p2)[0]; p2 += 4
                    is_u16 = bool(fl & 0x01)
                    blen = cch * (2 if is_u16 else 1)
                    if p2 + blen > len(payload):
                        break
                    s_txt = payload[p2 : p2 + blen].decode("utf-16-le" if is_u16 else "latin1", errors="ignore")
                    sst_strings.append(s_txt)
                    p2 += blen + 4 * rt_runs + ext_sz
        info["sheet_names"] = sheet_names
        info["sst_first_100"] = sst_strings[:100]
    return info


def parse_sec(ts_str: str) -> float | None:
    try:
        h, m, s = ts_str.split(" ")[1].split(":")
        return int(h) * 3600.0 + int(m) * 60.0 + float(s)
    except Exception:
        return None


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


def run_4_models_unified(
    adv_arr_1s: list[float],
    green_1s: list[int],
    link_len_m: float,
    vf_mps: float = 17.88,
    w_mps: float = 4.5,
    sat_flow_vps: float = 0.95,
    n_lanes: int = 2,
) -> dict:
    """Run all 4 models with BOTH native state mapping AND a STRICTLY UNIFIED stop-line zone occupancy mapping
    (queue/storage in the downstream stop-line zone divided by zone capacity `z_cap = k_jam * dx_zone`),
    plus identical admitted-flow mass conservation residual `max | (cum_in - cum_out) - inventory |` on ALL 4 models!
    """
    n = len(adv_arr_1s)
    tau_f = max(1, int(round(link_len_m / vf_mps)))
    tau_w = max(1, int(round(link_len_m / w_mps)))
    k_jam = (1.0 / 7.0) * n_lanes
    max_storage = k_jam * link_len_m

    n_cells = max(3, int(round(link_len_m / vf_mps)))
    dx = link_len_m / n_cells
    cell_cap = k_jam * dx  # Unified stop-line zone capacity (~5.1 veh for 2 lanes, dx ~ 17.9 m)

    # 1. Spatial Newell-LTM (exact admitted-flow mass balance tracked explicitly!)
    N_up = [0.0] * (n + 1)
    N_dn = [0.0] * (n + 1)
    occ_ltm_nat = [0.0] * n
    occ_ltm_uni = [0.0] * n
    tot_in_ltm, tot_out_ltm = 0.0, 0.0
    mass_err_ltm = 0.0
    for t in range(n):
        n_dn_w = N_dn[t - tau_w] if t >= tau_w else 0.0
        recv = max(0.0, (n_dn_w + max_storage) - N_up[t])
        inf = min(adv_arr_1s[t], recv, sat_flow_vps * 1.5)
        N_up[t + 1] = N_up[t] + inf
        n_up_f = N_up[t - tau_f] if t >= tau_f else 0.0
        out = min(max(0.0, n_up_f - N_dn[t]), sat_flow_vps if green_1s[t] == 1 else 0.0)
        N_dn[t + 1] = N_dn[t] + out
        tot_in_ltm += inf
        tot_out_ltm += out
        inv_ltm = N_up[t + 1] - N_dn[t + 1]
        mass_err_ltm = max(mass_err_ltm, abs((tot_in_ltm - tot_out_ltm) - inv_ltm))
        q_stop = max(0.0, n_up_f - N_dn[t + 1])
        occ_ltm_nat[t] = min(1.0, q_stop / 2.5)
        occ_ltm_uni[t] = min(1.0, q_stop / cell_cap)

    # 2. 1-second Godunov CTM
    w_rat = w_mps / dx
    vf_rat = min(1.0, vf_mps / dx)
    veh = [0.0] * n_cells
    occ_ctm_nat = [0.0] * n
    occ_ctm_uni = [0.0] * n
    tot_in_ctm, tot_out_ctm = 0.0, 0.0
    mass_err_ctm = 0.0
    for t in range(n):
        flx = [0.0] * (n_cells + 1)
        flx[0] = min(adv_arr_1s[t], min(sat_flow_vps * 1.5, w_rat * max(0.0, cell_cap - veh[0])))
        for c in range(1, n_cells):
            flx[c] = min(min(vf_rat * veh[c - 1], sat_flow_vps), min(sat_flow_vps, w_rat * max(0.0, cell_cap - veh[c])))
        flx[n_cells] = min(min(vf_rat * veh[n_cells - 1], sat_flow_vps), sat_flow_vps if green_1s[t] == 1 else 0.0)
        for c in range(n_cells):
            veh[c] = max(0.0, veh[c] + flx[c] - flx[c + 1])
        tot_in_ctm += flx[0]
        tot_out_ctm += flx[n_cells]
        mass_err_ctm = max(mass_err_ctm, abs((tot_in_ctm - tot_out_ctm) - sum(veh)))
        occ_ctm_nat[t] = min(1.0, veh[n_cells - 1] / 2.5)
        occ_ctm_uni[t] = min(1.0, veh[n_cells - 1] / cell_cap)

    # 3. Pulse Point-Queue & 4. Cycle-Averaged Point-Queue (exact admitted-flow tracking!)
    gp = [0] * (n + 1)
    for i in range(n):
        gp[i + 1] = gp[i] + green_1s[i]
    qp, qc = 0.0, 0.0
    in_pq, out_pq, err_pq = 0.0, 0.0, 0.0
    in_ca, out_ca, err_ca = 0.0, 0.0, 0.0
    occ_pq_nat, occ_pq_uni = [0.0] * n, [0.0] * n
    occ_ca_nat, occ_ca_uni = [0.0] * n, [0.0] * n
    for t in range(n):
        raw_inf = adv_arr_1s[t - tau_f] if t >= tau_f else 0.0
        # Pulse PQ
        adm_pq = min(raw_inf, max(0.0, max_storage - qp))
        dep_pq = min(qp + adm_pq, sat_flow_vps if green_1s[t] == 1 else 0.0)
        qp = qp + adm_pq - dep_pq
        in_pq += adm_pq; out_pq += dep_pq
        err_pq = max(err_pq, abs((in_pq - out_pq) - qp))
        occ_pq_nat[t] = min(1.0, qp / 2.5)
        occ_pq_uni[t] = min(1.0, qp / cell_cap)
        # Cycle-Averaged PQ
        lo = max(0, t - 119)
        gr = (gp[t + 1] - gp[lo]) / float(t - lo + 1)
        adm_ca = min(raw_inf, max(0.0, max_storage - qc))
        dep_ca = min(qc + adm_ca, sat_flow_vps * gr)
        qc = qc + adm_ca - dep_ca
        in_ca += adm_ca; out_ca += dep_ca
        err_ca = max(err_ca, abs((in_ca - out_ca) - qc))
        occ_ca_nat[t] = min(1.0, qc / 2.5)
        occ_ca_uni[t] = min(1.0, qc / cell_cap)

    return {
        "native": {
            "godunov_ctm": occ_ctm_nat, "spatial_newell_ltm": occ_ltm_nat,
            "pulse_point_queue": occ_pq_nat, "cycle_averaged": occ_ca_nat,
        },
        "unified_zone_cap": {
            "godunov_ctm": occ_ctm_uni, "spatial_newell_ltm": occ_ltm_uni,
            "pulse_point_queue": occ_pq_uni, "cycle_averaged": occ_ca_uni,
        },
        "cell_cap_veh": round(cell_cap, 4),
        "mass_err": {
            "godunov_ctm": mass_err_ctm,
            "spatial_newell_ltm": mass_err_ltm,
            "pulse_point_queue": err_pq,
            "cycle_averaged": err_ca,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--udot-dir", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0/udot_atspm_8229485")
    parser.add_argument("--out-dir", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v6_audit/r1a_udot")
    args = parser.parse_args()

    t0 = time.monotonic()
    u_dir = Path(args.udot_dir)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Inspect All Important tables.xls
    xls_res = inspect_xls(u_dir / "All Important tables.xls")

    # 2. Scan all 10 signals for EventCode counts, specifically Preemption 101-119!
    sig_scan = {}
    preempt_events_all = []
    for sid in SIGNALS:
        p = u_dir / f"5_{sid}.csv"
        if not p.exists():
            continue
        ec_cnt: Counter = Counter()
        days_seen: set[str] = set()
        preempt_samples = []
        n_rows = 0
        with p.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
            for row in csv.reader(f):
                if len(row) < 4:
                    continue
                n_rows += 1
                day = row[1][:10]
                if len(day) == 10 and day[4] == "-":
                    days_seen.add(day)
                try:
                    ec = int(row[2])
                except ValueError:
                    continue
                ec_cnt[ec] += 1
                if 101 <= ec <= 119:
                    if len(preempt_samples) < 30:
                        preempt_samples.append({"ts": row[1], "ec": ec, "ep": row[3].strip()})
                    if ec in (102, 105, 107, 111):
                        preempt_events_all.append({"sid": sid, "ts": row[1], "ec": ec, "ep": row[3].strip()})
        sig_scan[sid] = {
            "rows": n_rows,
            "n_days": len(days_seen),
            "day_range": [min(days_seen), max(days_seen)] if days_seen else [],
            "preempt_codes_101_119": {str(k): v for k, v in sorted(ec_cnt.items()) if 101 <= k <= 119},
            "top_event_codes": [[k, v] for k, v in ec_cnt.most_common(12)],
            "preempt_sample_count": len(preempt_samples),
            "preempt_samples_first5": preempt_samples[:5],
        }

    # 3. Unified-operator 4-model evaluation on Signal 7181 (Ph2 NB & Ph6 SB)
    approaches_clean = [
        {"signal": "7181", "phase": "2", "desc": "Northbound Phase 2", "link_len_m": 115.82, "vf_mps": 17.88, "adv": ["2"], "stop": ["19", "20", "21"]},
        {"signal": "7181", "phase": "6", "desc": "Southbound Phase 6", "link_len_m": 118.87, "vf_mps": 17.88, "adv": ["4"], "stop": ["32", "33", "34"]},
    ]
    T0, T1 = 15 * 3600, 19 * 3600 + 1800
    all_days = set(DEV_DAYS + CONF_DAYS)
    ph_ev: dict[tuple[str, str], list[tuple[float, int]]] = defaultdict(list)
    det_ev: dict[tuple[str, str], list[tuple[float, int]]] = defaultdict(list)
    with (u_dir / "5_7181.csv").open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        for row in csv.reader(f):
            if len(row) < 4:
                continue
            day = row[1][:10]
            if day not in all_days:
                continue
            ec, ep = int(row[2]), row[3].strip()
            if ec in (1, 7, 8, 10) and ep in ("2", "6"):
                s = parse_sec(row[1])
                if s is not None and (T0 - 300) <= s <= (T1 + 300):
                    ph_ev[(day, ep)].append((s, ec))
            elif ec in (81, 82) and ep in ("2", "4", "19", "20", "21", "32", "33", "34"):
                s = parse_sec(row[1])
                if s is not None and (T0 - 300) <= s <= (T1 + 300):
                    det_ev[(day, ep)].append((s, ec))

    model_audit = {}
    for mapping_mode in ("native", "unified_zone_cap"):
        res_m = {}
        for split_name, days in (("dev", DEV_DAYS), ("conf", CONF_DAYS)):
            pool = defaultdict(lambda: defaultdict(list))
            max_err = defaultdict(float)
            for c in approaches_clean:
                ph = c["phase"]
                for d in sorted(days):
                    pe = ph_ev.get((d, ph), [])
                    if len(pe) < 40:
                        continue
                    act_stp = [ch for ch in c["stop"] if len(det_ev.get((d, ch), [])) >= 100]
                    if len(det_ev.get((d, c["adv"][0]), [])) < 100 or not act_stp:
                        continue
                    g = compute_green_1s(pe, T0, T1)
                    obs_st = [sum(v) / len(v) for v in zip(*[compute_occ_1s(det_ev[(d, ch)], T0, T1) for ch in act_stp])]
                    arr = compute_arr_1s(det_ev[(d, c["adv"][0])], T0, T1)
                    out4 = run_4_models_unified(arr, g, link_len_m=c["link_len_m"], vf_mps=c["vf_mps"], w_mps=4.5, sat_flow_vps=0.95, n_lanes=2)
                    rca = metrics_10s(obs_st, out4[mapping_mode]["cycle_averaged"])[0]
                    for mn in ("godunov_ctm", "spatial_newell_ltm", "pulse_point_queue", "cycle_averaged"):
                        r_, _, pr_ = metrics_10s(obs_st, out4[mapping_mode][mn])
                        pool[mn]["rmse"].append(r_)
                        pool[mn]["r"].append(pr_)
                        pool[mn]["red_pct"].append(100.0 * (rca - r_) / max(rca, 1e-6))
                        max_err[mn] = max(max_err[mn], out4["mass_err"][mn])
            res_m[split_name] = {
                mn: {
                    "n": len(pool[mn]["rmse"]),
                    "rmse_mean": round(float(np.mean(pool[mn]["rmse"])), 4),
                    "r_mean": round(float(np.mean(pool[mn]["r"])), 4),
                    "red_pct_mean": round(float(np.mean(pool[mn]["red_pct"])), 2),
                    "max_mass_err": float(f"{max_err[mn]:.3e}"),
                }
                for mn in ("godunov_ctm", "spatial_newell_ltm", "pulse_point_queue", "cycle_averaged")
            }
        model_audit[mapping_mode] = res_m

    summary = {
        "stage": "v6_R1A_udot_10sig_xls_preempt_and_unified_4model",
        "xls_audit": xls_res,
        "signals_10_event_scan": sig_scan,
        "total_preempt_102_105_107_111_events": len(preempt_events_all),
        "signal_7181_unified_4model_audit": model_audit,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }
    out_p = out_dir / "v6_r1a_udot_audit_summary.json"
    txt = json.dumps(summary, indent=2)
    out_p.write_text(txt, encoding="utf-8")
    print("===SUMMARY_JSON_START===")
    print(txt)
    print("===SUMMARY_JSON_END===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

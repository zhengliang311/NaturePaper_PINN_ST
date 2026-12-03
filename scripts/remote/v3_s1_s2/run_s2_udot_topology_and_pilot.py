#!/usr/bin/env python3
"""Stage S2B-0: UDOT 0.1 s ATSPM Salt Lake City 10-Signal Corridor Topology, Detector Mapping & 1-Day Pulse Pilot.

Reads the MD5-verified UDOT Zenodo 8229485 metadata tables (`Approaches.csv`, `Detectors.csv`,
`Lanetypes.csv`, `MovementTypes.csv`, `All Important tables.xls`) and a 1-day DEV pilot slice
(2018-05-02, Wednesday) from our 10 downloaded Month-5 signals (`7076`, `7122`-`7129`, `7181`)
strictly on `gpu2`.

Outputs:
  1. Exact corridor topology: SignalIDs, coordinates/street names (if in XLS/CSVs), approaches,
     directions, MPH, protected phases, and stopbar vs advance detector channels + `DistanceFromStopBar`.
  2. Verified join between `5_<SignalID>.csv` headerless 4-column 0.1 s events
     (SignalID, Timestamp, EventCode, EventParam) and `Detectors.csv` (`DetChannel`) + `Approaches.csv` (`ProtectedPhaseNumber`).
  3. 1-day (2018-05-02, Wednesday, DEV ONLY!) high-resolution cycle-by-cycle green/red pulse &
     simultaneous stopbar-vs-advance detector occupancy statistics proving real split-failure and
     queue-spillback observability across consecutive Salt Lake City signals!
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime
import json
import os
from pathlib import Path
import sys
import time


SIGNALS = ("7076", "7122", "7123", "7124", "7125", "7126", "7127", "7128", "7129", "7181")


def read_csv_rows(path: Path) -> tuple[list[str], list[dict]]:
    with path.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        rdr = csv.DictReader(f)
        cols = rdr.fieldnames or []
        return cols, list(rdr)


def parse_ts_sec_of_day(ts_str: str) -> float | None:
    # Format: '2018-05-02 20:31:34.6000000'
    try:
        t_part = ts_str.split(" ")[1]
        h, m, s = t_part.split(":")
        return int(h) * 3600.0 + int(m) * 60.0 + float(s)
    except Exception:
        return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--s0-root", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0")
    parser.add_argument("--out-dir", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s2/udot_pilot_r1")
    parser.add_argument("--pilot-day", default="2018-05-02")
    args = parser.parse_args()

    t0 = time.monotonic()
    u_dir = Path(args.s0_root) / "udot_atspm_8229485"
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Read metadata CSVs
    app_cols, app_rows = read_csv_rows(u_dir / "Approaches.csv")
    det_cols, det_rows = read_csv_rows(u_dir / "Detectors.csv")
    lt_cols, lt_rows = read_csv_rows(u_dir / "Lanetypes.csv")
    mt_cols, mt_rows = read_csv_rows(u_dir / "MovementTypes.csv")

    lt_map = {r.get(lt_cols[0], ""): r.get(lt_cols[1], "") for r in lt_rows if lt_cols}
    mt_map = {r.get(mt_cols[0], ""): r.get(mt_cols[1], "") for r in mt_rows if mt_cols}

    # Index approaches by ApproachID and by SignalID
    app_by_id: dict[str, dict] = {}
    apps_by_sig: dict[str, list[dict]] = defaultdict(list)
    for r in app_rows:
        aid = (r.get("ApproachID") or "").strip()
        sid = (r.get("SignalID") or "").strip()
        if aid:
            app_by_id[aid] = r
        if sid in SIGNALS:
            apps_by_sig[sid].append(r)

    # Index detectors for our 10 signals (deduplicate by latest Version/DateAdded or DetChannel)
    dets_by_sig: dict[str, dict[str, dict]] = defaultdict(dict)
    for r in det_rows:
        aid = (r.get("ApproachID") or "").strip()
        app = app_by_id.get(aid)
        if not app:
            continue
        sid = (app.get("SignalID") or "").strip()
        if sid not in SIGNALS:
            continue
        ch = (r.get("DetChannel") or "").strip()
        if not ch:
            continue
        dist_s = (r.get("DistanceFromStopBar") or "").strip()
        try:
            dist = float(dist_s) if dist_s and dist_s.upper() != "NULL" else None
        except ValueError:
            dist = None
        # Keep record with valid distance / latest DateAdded
        prev = dets_by_sig[sid].get(ch)
        if prev is None or (prev["dist_ft"] is None and dist is not None) or (
            (r.get("DateAdded") or "") > (prev.get("date_added") or "")
        ):
            dets_by_sig[sid][ch] = {
                "ch": ch,
                "approach_id": aid,
                "desc": (app.get("Description") or "").strip(),
                "dir_id": (app.get("DirectionTypeID") or "").strip(),
                "prot_phase": (app.get("ProtectedPhaseNumber") or "").strip(),
                "perm_phase": (app.get("PermissivePhaseNumber") or "").strip(),
                "mph": (app.get("MPH") or "").strip(),
                "dist_ft": dist,
                "lane": (r.get("LaneNumber") or "").strip(),
                "mov_type": mt_map.get((r.get("MovementTypeID") or "").strip(), (r.get("MovementTypeID") or "").strip()),
                "lane_type": lt_map.get((r.get("LaneTypeID") or "").strip(), (r.get("LaneTypeID") or "").strip()),
                "date_added": (r.get("DateAdded") or "").strip(),
            }

    # Check if pandas/xlrd/openpyxl can peek at sheet names & SignalID coordinates in 'All Important tables.xls'
    xls_info: dict = {"available": False}
    xls_path = u_dir / "All Important tables.xls"
    if xls_path.exists():
        xls_info["size_mb"] = round(xls_path.stat().st_size / 1e6, 2)
        # Try scanning Signals coordinates/names using lightweight OLE/text or pandas if installed
        try:
            import pandas as pd  # type: ignore

            xl = pd.ExcelFile(xls_path)
            xls_info["available"] = True
            xls_info["sheets"] = xl.sheet_names
            for sh in xl.sheet_names:
                if "signal" in sh.lower() or "direction" in sh.lower():
                    df = xl.parse(sh)
                    cols = [str(c) for c in df.columns]
                    if "signal" in sh.lower():
                        # Filter to our 10 signals
                        sid_col = next((c for c in df.columns if "signalid" in str(c).lower()), None)
                        if sid_col is not None:
                            sub = df[df[sid_col].astype(str).isin(SIGNALS)]
                            xls_info[f"sheet_{sh}_cols"] = cols[:15]
                            xls_info[f"sheet_{sh}_matched"] = sub[cols[:10]].astype(str).to_dict(orient="records")[:15]
                    else:
                        xls_info[f"sheet_{sh}"] = df.astype(str).to_dict(orient="records")[:15]
        except Exception as exc:
            xls_info["note"] = f"{type(exc).__name__}: {exc}"

    # 2. Scan 1-day pilot (2018-05-02, Wednesday) across all 10 signals to verify:
    #    - Active signal phases (EventCode 1=GreenBegin, 8=YellowBegin, 10=RedBegin)
    #    - Active detector channels (EventCode 82=DetOn, 81=DetOff) & exact join rate with Detectors.csv!
    #    - 5-min binned detector occupancy (from exact 0.1 s On->Off pulses!) for stopbar vs advance detectors!
    day_prefix = args.pilot_day + " "
    signal_pilot: dict[str, dict] = {}
    corridor_topology: dict[str, dict] = {}

    for sid in SIGNALS:
        # Topology summary
        apps_clean = []
        seen_ap = set()
        for a in apps_by_sig.get(sid, []):
            key = (a.get("Description"), a.get("DirectionTypeID"), a.get("ProtectedPhaseNumber"), a.get("MPH"))
            if key not in seen_ap:
                seen_ap.add(key)
                apps_clean.append({
                    "desc": (a.get("Description") or "").strip(),
                    "dir_id": (a.get("DirectionTypeID") or "").strip(),
                    "prot_ph": (a.get("ProtectedPhaseNumber") or "").strip(),
                    "mph": (a.get("MPH") or "").strip(),
                })
        dets = dets_by_sig.get(sid, {})
        stopbar_chs = [d["ch"] for d in dets.values() if d["dist_ft"] is not None and d["dist_ft"] <= 50.0]
        advance_chs = [d["ch"] for d in dets.values() if d["dist_ft"] is not None and d["dist_ft"] > 50.0]
        corridor_topology[sid] = {
            "n_approaches": len(apps_clean),
            "approaches": apps_clean[:8],
            "n_det_channels_meta": len(dets),
            "stopbar_channels_le50ft": sorted(stopbar_chs, key=lambda x: int(x) if x.isdigit() else 999),
            "advance_channels_gt50ft": [
                {"ch": d["ch"], "dist_ft": d["dist_ft"], "desc": d["desc"], "ph": d["prot_phase"], "mov": d["mov_type"]}
                for d in sorted(dets.values(), key=lambda x: int(x["ch"]) if x["ch"].isdigit() else 999)
                if d["dist_ft"] is not None and d["dist_ft"] > 50.0
            ][:10],
        }

        csv_path = u_dir / f"5_{sid}.csv"
        if not csv_path.exists():
            signal_pilot[sid] = {"missing": True}
            continue

        # Stream-filter single pilot day (fast!)
        phase_events: dict[str, list[tuple[float, int]]] = defaultdict(list)
        det_events: dict[str, list[tuple[float, int]]] = defaultdict(list)
        day_rows = 0
        ec_counts: Counter = Counter()

        with csv_path.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
            rdr = csv.reader(f)
            for row in rdr:
                if len(row) < 4:
                    continue
                ts = row[1]
                if not ts.startswith(day_prefix):
                    continue
                day_rows += 1
                ec = int(row[2])
                ep = row[3].strip()
                ec_counts[ec] += 1
                if ec in (1, 7, 8, 10, 11):
                    t_s = parse_ts_sec_of_day(ts)
                    if t_s is not None:
                        phase_events[ep].append((t_s, ec))
                elif ec in (81, 82):
                    t_s = parse_ts_sec_of_day(ts)
                    if t_s is not None:
                        det_events[ep].append((t_s, ec))

        # Compute exact cycle green statistics for main through phases (2, 6, 4, 8)
        phase_stats = {}
        for ph in sorted(phase_events.keys(), key=lambda x: int(x) if x.isdigit() else 999):
            evs = sorted(phase_events[ph])
            green_durs = []
            cycle_durs = []
            last_g = None
            cur_g = None
            for t_s, ec in evs:
                if ec == 1:
                    if last_g is not None and 20.0 <= (t_s - last_g) <= 300.0:
                        cycle_durs.append(t_s - last_g)
                    last_g = t_s
                    cur_g = t_s
                elif ec in (7, 8, 10) and cur_g is not None:
                    gd = t_s - cur_g
                    if 2.0 <= gd <= 240.0:
                        green_durs.append(gd)
                    cur_g = None
            if len(green_durs) >= 10:
                green_durs.sort()
                cycle_durs.sort()
                phase_stats[ph] = {
                    "n_greens": len(green_durs),
                    "green_p50_s": round(green_durs[len(green_durs) // 2], 1),
                    "green_p90_s": round(green_durs[int(0.9 * (len(green_durs) - 1))], 1),
                    "cycle_p50_s": round(cycle_durs[len(cycle_durs) // 2], 1) if cycle_durs else None,
                }

        # Compute peak-hour (16:00-19:00 = 57600..68400s) 5-min occupancy per active detector channel
        # AND check how many active channels join cleanly to Detectors.csv!
        active_chs = set(det_events.keys())
        matched_chs = active_chs & set(dets.keys())
        peak_high_occ_chs = []
        for ch, evs in det_events.items():
            evs.sort()
            # 5-min bins during 06:00-21:00 (bins 72..252)
            occ_by_bin: dict[int, float] = defaultdict(float)
            on_t = None
            for t_s, ec in evs:
                if ec == 82:
                    on_t = t_s
                elif ec == 81 and on_t is not None:
                    dur = t_s - on_t
                    if 0.0 < dur <= 600.0:
                        b0 = int(on_t // 300)
                        b1 = int(t_s // 300)
                        if b0 == b1:
                            occ_by_bin[b0] += dur
                        else:
                            for b in range(b0, b1 + 1):
                                lo = max(on_t, b * 300.0)
                                hi = min(t_s, (b + 1) * 300.0)
                                if hi > lo:
                                    occ_by_bin[b] += hi - lo
                    on_t = None
            if occ_by_bin:
                # Peak 5-min occupancy fraction in daytime (07:00-20:00 -> bins 84..240)
                day_occs = [(b, v / 300.0) for b, v in occ_by_bin.items() if 84 <= b < 240]
                if day_occs:
                    pk_b, pk_occ = max(day_occs, key=lambda x: x[1])
                    if pk_occ >= 0.35:
                        meta = dets.get(ch, {})
                        peak_high_occ_chs.append({
                            "ch": ch,
                            "dist_ft": meta.get("dist_ft"),
                            "ph": meta.get("prot_phase"),
                            "desc": meta.get("desc"),
                            "peak_5m_occ": round(pk_occ, 3),
                            "peak_hhmm": f"{(pk_b * 5) // 60:02d}:{(pk_b * 5) % 60:02d}",
                        })
        peak_high_occ_chs.sort(key=lambda x: -x["peak_5m_occ"])

        signal_pilot[sid] = {
            "day_rows": day_rows,
            "n_active_phases": len(phase_stats),
            "phase_stats": phase_stats,
            "n_active_det_chs": len(active_chs),
            "n_matched_meta_chs": len(matched_chs),
            "n_congested_chs_ge35pct": len(peak_high_occ_chs),
            "top_congested_chs": peak_high_occ_chs[:6],
        }

    summary = {
        "stage": "v3_S2B0_udot_topology_and_pilot",
        "pilot_day_dev": args.pilot_day,
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": os.uname().nodename if hasattr(os, "uname") else sys.platform,
        "meta_tables": {
            "approaches_cols": app_cols,
            "detectors_cols": det_cols,
            "lane_types": lt_map,
            "movement_types": mt_map,
            "xls_info": xls_info,
        },
        "corridor_topology_10_signals": corridor_topology,
        "pilot_day_10_signals": signal_pilot,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }

    (out_dir / "udot_topology_and_pilot_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    # Print compact version (< 25 KiB) to stdout so task_log never truncates!
    compact = {
        "stage": summary["stage"],
        "pilot_day_dev": summary["pilot_day_dev"],
        "xls_info": xls_info,
        "corridor_summary": {
            sid: {
                "n_app": corridor_topology[sid]["n_approaches"],
                "sample_app": corridor_topology[sid]["approaches"][:3],
                "n_stopbar": len(corridor_topology[sid]["stopbar_channels_le50ft"]),
                "n_advance": len(corridor_topology[sid]["advance_channels_gt50ft"]),
                "advance_sample": corridor_topology[sid]["advance_channels_gt50ft"][:3],
                "day_rows": signal_pilot[sid].get("day_rows"),
                "matched_det": f"{signal_pilot[sid].get('n_matched_meta_chs')}/{signal_pilot[sid].get('n_active_det_chs')}",
                "n_cong_ge35pct": signal_pilot[sid].get("n_congested_chs_ge35pct"),
                "top3_cong": (signal_pilot[sid].get("top_congested_chs") or [])[:3],
                "ph2_ph6": {k: v for k, v in (signal_pilot[sid].get("phase_stats") or {}).items() if k in ("2", "6", "4", "8")},
            }
            for sid in SIGNALS
        },
        "elapsed_s": summary["elapsed_s"],
    }
    print("===SUMMARY_JSON_START===")
    print(json.dumps(compact, indent=2, ensure_ascii=False))
    print("===SUMMARY_JSON_END===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

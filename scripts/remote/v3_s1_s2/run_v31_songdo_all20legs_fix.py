#!/usr/bin/env python3
"""v3.1 Track B2: Complete Non-Truncated Songdo 1 s Aerial Audit across ALL legs (all 6 CRC32-verified sessions)."""

from __future__ import annotations

from collections import defaultdict
import json
import math
from pathlib import Path
import numpy as np


def qsum(vals: list[float]) -> dict:
    if not vals:
        return {"n": 0}
    a = np.array(vals, dtype=np.float64)
    return {
        "n": len(vals),
        "min": round(float(np.min(a)), 3),
        "p25": round(float(np.quantile(a, 0.25)), 3),
        "p50": round(float(np.median(a)), 3),
        "p75": round(float(np.quantile(a, 0.75)), 3),
        "max": round(float(np.max(a)), 3),
    }


def main() -> int:
    src = Path("/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s2/songdo_leg_kinematics_r1/songdo_leg_kinematics_summary.json")
    data = json.loads(src.read_text(encoding="utf-8"))
    # Auto-locate sessions dict (could be 'sessions', 'files', 'results', or top-level keys like 'A_AM3')
    sess_dict = None
    for cand in ("sessions", "files", "results", "by_session"):
        if isinstance(data.get(cand), dict) and data[cand]:
            sess_dict = data[cand]
            break
    if sess_dict is None:
        sess_dict = {k: v for k, v in data.items() if isinstance(v, dict) and "legs" in v}

    all_legs, s_backs, w_clears, sows, anom, best_vs_q90 = [], [], [], [], [], []
    vl_r: dict[str, list[float]] = defaultdict(list)
    vl_miss: dict[str, list[float]] = defaultdict(list)

    for sk, sd in sorted(sess_dict.items()):
        for lk, ld in sorted(sd.get("legs", {}).items()):
            sb_n, sb_p50, _ = ld.get("s_back_n_p50_p75", [0, None, None])
            wc_n, wc_p50, _ = ld.get("w_clear_n_p50_p75", [0, None, None])
            t50, t90, tmax = ld.get("tail_p50_p90_max_m", [None, None, None])
            ratio = round(sb_p50 / wc_p50, 3) if (sb_p50 and wc_p50 and wc_p50 > 0) else None
            all_legs.append({
                "session": sk, "leg": lk, "span_m": ld.get("span_m"), "queued_frac": ld.get("queued_frac"),
                "tail_p90_m": t90, "s_back_n": sb_n, "s_back_p50": sb_p50,
                "w_clear_n": wc_n, "w_clear_p50": wc_p50, "s_over_w": ratio,
                "virtual_loop_h2": ld.get("virtual_loop_h2", {}),
            })
            if sb_n >= 5 and sb_p50 is not None:
                s_backs.append(sb_p50)
            if wc_n >= 5 and wc_p50 is not None:
                w_clears.append(wc_p50)
            if sb_n >= 5 and wc_n >= 5 and ratio is not None:
                sows.append(ratio)
                if ratio >= 1.0:
                    anom.append({"session": sk, "leg": lk, "s_back": sb_p50, "w": wc_p50, "ratio": ratio})
            best_l, best_r = None, -9.0
            for dk, vd in ld.get("virtual_loop_h2", {}).items():
                rv, mv = vd.get("r_tail"), vd.get("miss_q_ge35m")
                if rv is not None and math.isfinite(rv):
                    vl_r[dk].append(rv)
                    if rv > best_r:
                        best_r = rv; best_l = int(dk.replace("L_", "").replace("m", ""))
                if mv is not None and math.isfinite(mv):
                    vl_miss[dk].append(mv)
            if best_l is not None and t90 is not None:
                best_vs_q90.append({"session": sk, "leg": lk, "q90_m": round(t90, 1), "best_L_m": best_l, "best_r": round(best_r, 3)})

    # Correlation between optimal loop offset best_L_m and actual queue extent q90_m!
    q90s = [x["q90_m"] for x in best_vs_q90]
    bls = [x["best_L_m"] for x in best_vs_q90]
    corr_opt_q90 = round(float(np.corrcoef(q90s, bls)[0, 1]), 3) if len(q90s) >= 5 else None

    out = {
        "source_file": str(src),
        "top_level_keys_found": list(data.keys()),
        "n_total_legs_all_6_sessions": len(all_legs),
        "s_back_mps_all_legs_n_ge_5": qsum(s_backs),
        "w_clear_mps_all_legs_n_ge_5": qsum(w_clears),
        "s_over_w_all_paired_legs_n_ge_5": qsum(sows),
        "anomalous_legs_s_ge_w": anom,
        "virtual_loop_r_tail_pooled_all_legs": {k: qsum(v) for k, v in sorted(vl_r.items())},
        "virtual_loop_miss_q_ge35m_pooled_all_legs": {k: qsum(v) for k, v in sorted(vl_miss.items())},
        "corr_best_L_vs_q90": corr_opt_q90,
        "best_offset_vs_q90_all_legs": best_vs_q90,
        "all_legs_table": all_legs,
    }
    out_p = Path("/home/erzhu419/NaturePaper_PINN_ST_runs/v31_audit/track_b_udot_songdo/songdo_full_all_legs_v31.json")
    out_p.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print("===SUMMARY_JSON_START===")
    print(json.dumps(out, indent=2))
    print("===SUMMARY_JSON_END===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

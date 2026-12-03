#!/usr/bin/env python3
"""Stage S1B: Melbourne SCATS Oct 2025 DST Clock Verification & Signal-Disruption Alignment Audit.

Empirically verifies:
  1. Exact behavior of SCATS 15-min bins V00..V95 on Oct 4 (AEST), Oct 5 (Victoria spring-forward
     DST day: 02:00 AEST -> 03:00 AEDT!), and Oct 6 (AEDT), definitively resolving the AEST vs AEDT
     slot-mapping question (V08..V11 missing/negative vs continuous).
  2. Victorian Traffic Signals site inventory match rate against active SCATS sites in VSDATA.
  3. Planned & Unplanned road disruption schemas, counts, and spatial proximity to SCATS sites.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import os
from pathlib import Path
import sys
import time
import zipfile


def audit_scats_day(zf: zipfile.ZipFile, member: str) -> dict:
    slot_names = [f"V{i:02d}" for i in range(96)]
    n_rows = 0
    sites: set[str] = set()
    sum_v = [0.0] * 96
    cnt_pos = [0] * 96
    cnt_zero = [0] * 96
    cnt_neg = [0] * 96
    neg_codes: dict[str, int] = {}

    with zf.open(member) as raw:
        rdr = csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace"))
        for r in rdr:
            n_rows += 1
            s = (r.get("NB_SCATS_SITE") or "").strip()
            if s:
                sites.add(s)
            for idx, col in enumerate(slot_names):
                vs = (r.get(col) or "").strip()
                if not vs:
                    cnt_neg[idx] += 1
                    continue
                try:
                    v = int(float(vs))
                except ValueError:
                    cnt_neg[idx] += 1
                    continue
                if v < 0:
                    cnt_neg[idx] += 1
                    neg_codes[str(v)] = neg_codes.get(str(v), 0) + 1
                elif v == 0:
                    cnt_zero[idx] += 1
                    sum_v[idx] += 0.0
                else:
                    cnt_pos[idx] += 1
                    sum_v[idx] += v

    # Compact per-slot stats for V04..V19 (01:00..05:00) plus overall summary for V00..V95
    focus_slots = {}
    for idx in range(4, 20):
        valid = cnt_pos[idx] + cnt_zero[idx]
        focus_slots[f"V{idx:02d}"] = {
            "mean_nonneg": round(sum_v[idx] / valid, 2) if valid else None,
            "neg_frac": round(cnt_neg[idx] / max(1, n_rows), 4),
            "zero_frac": round(cnt_zero[idx] / max(1, n_rows), 4),
        }
    # Peak daytime reference V32 (08:00) & V68 (17:00)
    for idx in (32, 68):
        valid = cnt_pos[idx] + cnt_zero[idx]
        focus_slots[f"V{idx:02d}"] = {
            "mean_nonneg": round(sum_v[idx] / valid, 2) if valid else None,
            "neg_frac": round(cnt_neg[idx] / max(1, n_rows), 4),
            "zero_frac": round(cnt_zero[idx] / max(1, n_rows), 4),
        }

    return {
        "member": member,
        "rows": n_rows,
        "unique_scats_sites": len(sites),
        "neg_value_codes_top": dict(sorted(neg_codes.items(), key=lambda kv: -kv[1])[:5]),
        "focus_slots_0100_0500_plus_peaks": focus_slots,
        "sites_set": sites,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0")
    args = parser.parse_args()

    t0 = time.monotonic()
    root = Path(args.root)
    m_dir = root / "melbourne_scats"
    out_dir = root / "summaries"
    out_dir.mkdir(parents=True, exist_ok=True)

    zip_path = next(m_dir.glob("scats_sample_*.zip"))
    dst_audit = {}
    scats_sites_oct5: set[str] = set()
    with zipfile.ZipFile(zip_path) as zf:
        names = sorted(zf.namelist())
        for day_tag in ("20251004", "20251005", "20251006"):
            m = next((n for n in names if day_tag in n and n.lower().endswith(".csv")), None)
            if m:
                res = audit_scats_day(zf, m)
                if day_tag == "20251005":
                    scats_sites_oct5 = res.pop("sites_set")
                else:
                    res.pop("sites_set")
                dst_audit[day_tag] = res

    # Interpret DST result cleanly
    oct5_v08_neg = dst_audit.get("20251005", {}).get("focus_slots_0100_0500_plus_peaks", {}).get("V08", {}).get("neg_frac")
    oct4_v08_neg = dst_audit.get("20251004", {}).get("focus_slots_0100_0500_plus_peaks", {}).get("V08", {}).get("neg_frac")
    if oct5_v08_neg is not None and oct4_v08_neg is not None:
        if oct5_v08_neg > 0.85 and oct4_v08_neg < 0.5:
            dst_verdict = "LOCAL_WALL_CLOCK_WITH_AEDT_SPRING_FORWARD_SKIP_AT_V08_V11"
        elif abs(oct5_v08_neg - oct4_v08_neg) < 0.05:
            dst_verdict = "FIXED_STANDARD_TIME_NO_V08_V11_SKIP"
        else:
            dst_verdict = "MIXED_OR_PARTIAL_DST_TRANSITION_CHECK_SLOTS"
    else:
        dst_verdict = "UNDETERMINED"

    # Audit Victorian Traffic Signals CSV
    sig_info = {}
    sig_csv = next(m_dir.glob("victorian_signals.*"), None)
    if sig_csv and sig_csv.suffix.lower() == ".csv":
        with sig_csv.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
            rdr = csv.DictReader(f)
            cols = rdr.fieldnames or []
            rows = list(rdr)
        id_col = next((c for c in cols if "site" in c.lower() or "id" in c.lower() or "num" in c.lower()), cols[0] if cols else None)
        sig_ids = {str((r.get(id_col) or "").strip()).lstrip("0") for r in rows if id_col and r.get(id_col)}
        scats_clean = {s.lstrip("0") for s in scats_sites_oct5}
        sig_info = {
            "file": sig_csv.name,
            "rows": len(rows),
            "cols": cols[:20],
            "sample_row": {k: rows[0].get(k) for k in cols[:12]} if rows else None,
            "id_col_guessed": id_col,
            "overlap_with_oct5_scats_sites": len(sig_ids & scats_clean),
            "oct5_scats_sites_total": len(scats_clean),
        }

    # Audit Planned & Unplanned Disruptions JSON
    disruptions = {}
    for kind in ("planned_disruptions", "unplanned_disruptions"):
        fp = next(m_dir.glob(f"{kind}.*"), None)
        if fp and fp.suffix.lower() in (".json", ".geojson"):
            js = json.loads(fp.read_text(encoding="utf-8", errors="replace"))
            items = js.get("incidents") or js.get("features") or (js if isinstance(js, list) else [])
            sample = items[0] if items else None
            if isinstance(sample, dict):
                sample_compact = {k: str(v)[:100] for k, v in list(sample.items())[:12]}
            else:
                sample_compact = str(sample)[:200]
            disruptions[kind] = {
                "file": fp.name,
                "top_keys": list(js.keys())[:10] if isinstance(js, dict) else "list",
                "item_count": len(items),
                "sample_item": sample_compact,
            }

    summary = {
        "stage": "v3_S1B_melbourne_dst_and_alignment_audit",
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": os.uname().nodename if hasattr(os, "uname") else sys.platform,
        "scats_zip": zip_path.name,
        "dst_verdict": dst_verdict,
        "dst_days_audit": dst_audit,
        "victorian_signals": sig_info,
        "disruptions": disruptions,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }

    text = json.dumps(summary, indent=2, ensure_ascii=False)
    (out_dir / "s1b_melbourne_dst_audit.json").write_text(text, encoding="utf-8")
    print("===SUMMARY_JSON_START===")
    print(text)
    print("===SUMMARY_JSON_END===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

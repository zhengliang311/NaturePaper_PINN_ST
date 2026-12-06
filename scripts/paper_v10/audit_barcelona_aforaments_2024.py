#!/usr/bin/env python3
"""Audit official Ajuntament de Barcelona Open Data 2024 inductive-loop vehicle gauging
(`aforaments-descriptiu` + `aforaments-detall`) along Carrer de València and neighboring
Eixample streets surrounding `barcelona_eixample_real.net.xml`."""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[2]
IN_DIR = ROOT / "artifacts/local_data/barcelona_aforaments_2024"
OUT_JSON = ROOT / "artifacts/remote_evidence/v10_closure_20261205/v10_1_barcelona_official_aforaments_2024.json"


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    h.update(p.read_bytes())
    return h.hexdigest()


def main() -> int:
    p_d = IN_DIR / "2024_desc.csv"
    p_v = IN_DIR / "2024_val.csv"

    stations = {}
    with p_d.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if r["Codi_tipus_aforament"].strip() != "1":  # 1 = Trànsit (motor vehicles only)
                continue
            lat = float(r["Latitud"])
            lon = float(r["Longitud"])
            desc = r["Desc_aforament"].strip()
            if abs(lat - 41.3924) < 0.008 and abs(lon - 2.1636) < 0.012:
                sid = r["Id_aforament"].strip()
                stations[sid] = {
                    "id_aforament": sid,
                    "desc": desc,
                    "num_carrils": int(r["Num_carrils"].strip()) if r["Num_carrils"].strip().isdigit() else None,
                    "equip_type": r["Desc_tipus_equip_mesura"].strip(),
                    "lat": round(lat, 6),
                    "lon": round(lon, 6),
                }

    # Collect monthly laborables (Codi_tipus_dia == 2) & divendres (3) Valor_IMD
    wk_vals = {sid: [] for sid in stations}
    fri_vals = {sid: [] for sid in stations}
    with p_v.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            sid = r["Id_aforament"].strip()
            if sid not in stations:
                continue
            raw_v = r["Valor_IMD"].strip()
            if not raw_v.isdigit():
                continue
            val = int(raw_v)
            if val <= 0:
                continue
            dtype = r["Codi_tipus_dia"].strip()
            if dtype == "2":
                wk_vals[sid].append((int(r["Mes"].strip()), val))
            elif dtype == "3":
                fri_vals[sid].append((int(r["Mes"].strip()), val))

    corridor_rows = []
    keywords = ("valència", "valencia", "rossell", "gràcia", "balmes", "claris", "llúria", "rambla", "mallorca", "provença")
    for sid, meta in sorted(stations.items(), key=lambda kv: kv[1]["desc"]):
        if not any(w in meta["desc"].lower() for w in keywords):
            continue
        vs = [v for _, v in sorted(wk_vals[sid])]
        fs = [v for _, v in sorted(fri_vals[sid])]
        if not vs:
            continue
        mean_wk = statistics.mean(vs)
        med_wk = statistics.median(vs)
        mean_fri = statistics.mean(fs) if fs else None
        row = {
            **meta,
            "n_months_laborables": len(vs),
            "imd_laborables_mean": round(mean_wk, 1),
            "imd_laborables_median": round(med_wk, 1),
            "imd_laborables_min": min(vs),
            "imd_laborables_max": max(vs),
            "imd_divendres_mean": round(mean_fri, 1) if mean_fri is not None else None,
            "derived_peak_vph_K070": round(mean_wk * 0.070, 1),
            "derived_peak_vph_K080": round(mean_wk * 0.080, 1),
            "derived_peak_vph_K085": round(mean_wk * 0.085, 1),
            "derived_peak_vph_K090": round(mean_wk * 0.090, 1),
        }
        corridor_rows.append(row)
        print(
            f"{sid:>5s} | L={str(meta['num_carrils']):>2s} | {meta['equip_type']:6s} | "
            f"mo={len(vs):2d} | IMD_wk={mean_wk:7.0f} (fri={mean_fri or 0:7.0f}) | "
            f"K7={mean_wk*0.07:4.0f} K8={mean_wk*0.08:4.0f} K8.5={mean_wk*0.085:4.0f} | {meta['desc']}"
        )

    valencia_main = [r for r in corridor_rows if r["desc"].upper().startswith("VALÈNCIA")]
    out = {
        "source_portal": "https://opendata-ajuntament.barcelona.cat",
        "packages": {
            "aforaments_descriptiu": {
                "resource_name": "2024_aforament_descripcio.csv",
                "resource_id": "f24b813b-f7ca-44fa-98e8-62efb35e72c5",
                "sha256": sha256_file(p_d),
                "bytes": p_d.stat().st_size,
            },
            "aforaments_detall": {
                "resource_name": "2024_aforament_detall_valor.csv",
                "resource_id": "5b2c39d8-2f51-4fc5-9478-a479b77f9a48",
                "sha256": sha256_file(p_v),
                "bytes": p_v.stat().st_size,
            },
        },
        "note": "Official annual-monthly weekday mean daily vehicle counts (IMD, Codi_tipus_dia=2 laborables, Codi_tipus_aforament=1 Transit). Hourly peak flow = K * IMD is explicitly converted via standard urban arterial K-factor (0.07-0.09), NOT direct 1-h loop counts; therefore we explicitly report the K-factor conversion provenance and compare against our prior 1,350 veh/h peak!",
        "valencia_mainline_stations": valencia_main,
        "all_nearby_eixample_stations": corridor_rows,
    }
    OUT_JSON.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\nSaved {OUT_JSON.name} ({len(corridor_rows)} nearby Transit stations, {len(valencia_main)} Valencia mainline).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

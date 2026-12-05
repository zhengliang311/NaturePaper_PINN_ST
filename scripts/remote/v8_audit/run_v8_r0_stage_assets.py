#!/usr/bin/env python3
"""v8.0 Stage V8-0: Stage Session-Disambiguated NGSIM v_length + Real-OSM Barcelona Eixample Grid."""

from __future__ import annotations

import csv
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

ROOT = Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST")
NGSIM_OUT = ROOT / "artifacts/local_data/ngsim_v7_official/ngsim_vehicle_lengths_session.csv"
BCN_OSM = ROOT / "artifacts/local_data/real_osm_v4/barcelona_eixample_real.osm"
BCN_NET = ROOT / "artifacts/local_data/real_osm_v4/barcelona_eixample_real.net.xml"
REPORT_OUT = ROOT / "artifacts/remote_evidence/v8_audit_20261205/v8_r0_stage_assets_report.json"

UA = "NaturePaper_PINN_ST/8.0 (scientific-research)"


def fetch_ngsim_session_vlengths(out_csv: Path) -> dict:
    """Fetch exact per-(location, vehicle_id, total_frames, min_gt, max_gt) vehicle lengths from Socrata 8ect-6jqj."""
    t0 = time.monotonic()
    rows_all: list[dict] = []
    for loc in ("lankershim", "peachtree"):
        offset = 0
        while True:
            params = {
                "$select": "location,vehicle_id,total_frames,v_length,v_width,v_class,min(global_time) as min_gt,max(global_time) as max_gt,count(*) as n_rows",
                "$where": f"location='{loc}'",
                "$group": "location,vehicle_id,total_frames,v_length,v_width,v_class",
                "$limit": "50000",
                "$offset": str(offset),
            }
            url = f"https://data.transportation.gov/resource/8ect-6jqj.json?{urlencode(params)}"
            req = Request(url, headers={"User-Agent": UA})
            with urlopen(req, timeout=120) as resp:
                batch = json.loads(resp.read().decode("utf-8"))
            if not batch:
                break
            rows_all.extend(batch)
            if len(batch) < 50000:
                break
            offset += 50000

    out_csv.parent.mkdir(parents=True, exist_ok=True)
    fields = ["location", "vehicle_id", "total_frames", "v_length", "v_width", "v_class", "min_gt", "max_gt", "n_rows"]
    with out_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows_all:
            w.writerow({k: r.get(k, "") for k in fields})

    # Count how many (location, vehicle_id) had multiple distinct (total_frames, v_length) across sessions!
    by_loc_vid: dict[tuple[str, str], list[dict]] = {}
    for r in rows_all:
        by_loc_vid.setdefault((str(r.get("location")), str(r.get("vehicle_id"))), []).append(r)
    n_multi = sum(1 for v in by_loc_vid.values() if len(v) > 1)
    n_diff_len = sum(1 for v in by_loc_vid.values() if len({str(x.get("v_length")) for x in v}) > 1)

    return {
        "out_csv": str(out_csv),
        "n_rows": len(rows_all),
        "n_unique_loc_vid": len(by_loc_vid),
        "n_loc_vid_with_multiple_sessions": n_multi,
        "n_loc_vid_with_conflicting_vlengths_across_sessions": n_diff_len,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }


def fetch_barcelona_osm_and_convert(osm_path: Path, net_path: Path) -> dict:
    """Download real OpenStreetMap Eixample grid (Barcelona) and convert cleanly with netconvert."""
    t0 = time.monotonic()
    osm_path.parent.mkdir(parents=True, exist_ok=True)
    if not osm_path.exists() or osm_path.stat().st_size < 50_000:
        # Eixample central grid covering Gran Via, Diputació, Consell de Cent, Aragó, València, Mallorca
        # and cross streets Urgell, Villarroel, Casanova, Muntaner, Aribau, Enric Granados, Balmes,
        # Rambla Catalunya, Passeig de Gràcia, Pau Claris, Roger de Llúria, Bruc, Girona, Bailèn.
        q = (
            "[out:xml][timeout:90];"
            "(way['highway'~'^(primary|secondary|tertiary|residential|unclassified|primary_link|secondary_link)$']"
            "(41.3845,2.1550,41.3985,2.1775);>;);out body;"
        )
        endpoints = [
            "https://overpass-api.de/api/interpreter",
            "https://overpass.kumi.systems/api/interpreter",
            "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
        ]
        last_err = None
        for ep in endpoints:
            try:
                data = urlencode({"data": q}).encode("utf-8")
                req = Request(ep, data=data, headers={"User-Agent": UA})
                with urlopen(req, timeout=120) as resp:
                    raw = resp.read()
                if len(raw) > 50_000 and b"<osm" in raw[:500]:
                    osm_path.write_bytes(raw)
                    break
            except Exception as e:
                last_err = e
        if not osm_path.exists() or osm_path.stat().st_size < 50_000:
            raise RuntimeError(f"Failed to download Barcelona Eixample OSM from Overpass: {last_err}")

    nc_candidates = [
        r"D:\Sumo\bin\netconvert.exe",
        shutil.which("netconvert") or "",
    ]
    nc_bin = next((c for c in nc_candidates if c and os.path.isfile(c)), "")
    if not nc_bin:
        raise RuntimeError("netconvert not found locally")

    cmd = [
        nc_bin,
        "--osm-files", str(osm_path),
        "-o", str(net_path),
        "--geometry.remove", "true",
        "--ramps.guess", "true",
        "--junctions.join", "true",
        "--tls.guess-signals", "true",
        "--tls.discard-simple", "true",
        "--tls.join", "true",
        "--tls.default-type", "static",
        "--keep-edges.by-vclass", "passenger",
        "--remove-edges.isolated", "true",
        "--no-turnarounds.tls", "true",
        "--no-warnings", "true",
    ]
    subprocess.run(cmd, check=True)

    # Inspect converted network topology
    root = ET.parse(net_path).getroot()
    edges = [e for e in root.findall("edge") if e.attrib.get("function") != "internal"]
    tls = root.findall("tlLogic")
    street_counts: dict[str, int] = {}
    for e in edges:
        nm = (e.attrib.get("name") or "").strip()
        if nm:
            street_counts[nm] = street_counts.get(nm, 0) + 1
    top_streets = sorted(street_counts.items(), key=lambda x: x[1], reverse=True)[:25]
    return {
        "osm_bytes": osm_path.stat().st_size,
        "net_file": str(net_path),
        "n_edges": len(edges),
        "n_tls": len(tls),
        "top_streets": top_streets,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }


def main() -> int:
    report = {
        "ngsim_session_vlengths": fetch_ngsim_session_vlengths(NGSIM_OUT),
        "barcelona_eixample_osm": fetch_barcelona_osm_and_convert(BCN_OSM, BCN_NET),
    }
    REPORT_OUT.parent.mkdir(parents=True, exist_ok=True)
    REPORT_OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

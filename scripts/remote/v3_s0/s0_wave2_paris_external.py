#!/usr/bin/env python3
"""Stage S0 Wave-2 (Tier 1D External Holdout: Paris Open Data v2.1) ingestion script.

Ingests Paris directed signalized arterial topology (iu_nd_amont -> iu_nd_aval),
flow (q), occupancy (k), road-closure state (etat_barre), and planned disruptive
roadworks (chantiers-perturbants) via opendata.paris.fr Explore API v2.1.
Explicitly handles gzip-compressed HTTP responses and keeps planned roadworks
strictly stratified from unplanned incidents.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import os
from pathlib import Path
import shutil
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

USER_AGENT = "NaturePaper_PINN_ST-v3-StageS0-Paris/1.0"
API_BASE = "https://opendata.paris.fr/api/explore/v2.1/catalog/datasets"


def fetch_bytes(url: str, *, timeout: int = 90, max_bytes: int = 128 * 1024 * 1024, retries: int = 4) -> bytes:
    last_err = None
    for attempt in range(retries):
        req = Request(url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"})
        try:
            with urlopen(req, timeout=timeout) as resp:
                bufs = []
                total = 0
                while total < max_bytes:
                    chunk = resp.read(min(1024 * 1024, max_bytes - total))
                    if not chunk:
                        break
                    bufs.append(chunk)
                    total += len(chunk)
                raw = b"".join(bufs)
                if raw[:2] == b"\x1f\x8b":
                    raw = gzip.decompress(raw)
                return raw
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            last_err = exc
            if isinstance(exc, HTTPError) and exc.code in (400, 403, 404):
                raise
            if attempt + 1 < retries:
                time.sleep(min(20.0, 2.0 ** (attempt + 1)))
    raise RuntimeError(f"Paris API fetch failed for {url}: {last_err}")


def fetch_json(url: str) -> dict:
    return json.loads(fetch_bytes(url, max_bytes=16 * 1024 * 1024).decode("utf-8", errors="replace"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0")
    args = parser.parse_args()

    started = time.monotonic()
    root = Path(args.root)
    out_dir = root / "paris_external"
    out_dir.mkdir(parents=True, exist_ok=True)
    (root / "summaries").mkdir(parents=True, exist_ok=True)

    summary: dict = {
        "stage": "v3_S0_wave2_paris_external",
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": os.uname().nodename if hasattr(os, "uname") else sys.platform,
        "disk_free_gib_start": round(shutil.disk_usage(root).free / (1024 ** 3), 2),
        "datasets": {},
    }

    # 1. Full export of planned disruptive roadworks (chantiers-perturbants)
    try:
        meta = fetch_json(f"{API_BASE}/chantiers-perturbants")
        csv_bytes = fetch_bytes(f"{API_BASE}/chantiers-perturbants/exports/csv?use_labels=false")
        dest = out_dir / "paris_chantiers_perturbants.csv"
        dest.write_bytes(csv_bytes)
        with dest.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
            rdr = csv.DictReader(f, delimiter=";")
            rows = list(rdr)
        summary["datasets"]["chantiers_perturbants"] = {
            "status": "OK",
            "records_meta": (meta.get("metas") or {}).get("default", {}).get("records_count"),
            "downloaded_rows": len(rows),
            "bytes": len(csv_bytes),
            "columns": list(rows[0].keys()) if rows else [],
        }
    except Exception as exc:
        summary["datasets"]["chantiers_perturbants"] = {"status": "ERROR", "error": f"{type(exc).__name__}: {exc}"}

    # 2. Comptages routiers permanents: metadata, date bounds, directed arc topology, and recent sample
    try:
        meta = fetch_json(f"{API_BASE}/comptages-routiers-permanents")
        latest_rec = fetch_json(
            f"{API_BASE}/comptages-routiers-permanents/records?order_by="
            + quote("t_1h DESC")
            + "&limit=1"
        )
        earliest_rec = fetch_json(
            f"{API_BASE}/comptages-routiers-permanents/records?order_by="
            + quote("t_1h ASC")
            + "&limit=1"
        )
        min_t = ((earliest_rec.get("results") or [{}])[0]).get("t_1h")
        max_t = ((latest_rec.get("results") or [{}])[0]).get("t_1h")
        # Export unique directed arcs (iu_ac, iu_nd_amont, iu_nd_aval, libelle)
        arcs = fetch_json(
            f"{API_BASE}/comptages-routiers-permanents/records?select="
            + quote("iu_ac, libelle, iu_nd_amont, iu_nd_aval")
            + "&group_by="
            + quote("iu_ac, libelle, iu_nd_amont, iu_nd_aval")
            + "&limit=100"
        )
        # Export 24h recent sample CSV + check etat_barre closed-road records
        sample_info = {}
        if max_t:
            day_str = str(max_t)[:10]
            where = quote(f"t_1h >= '{day_str}T00:00:00Z'")
            sample_csv = fetch_bytes(
                f"{API_BASE}/comptages-routiers-permanents/exports/csv?where={where}&limit=100000",
                max_bytes=100 * 1024 * 1024,
            )
            s_dest = out_dir / f"paris_comptages_sample_{day_str}.csv"
            s_dest.write_bytes(sample_csv)
            sample_info = {
                "file": s_dest.name,
                "bytes": len(sample_csv),
                "lines": sample_csv.count(b"\n"),
            }
        # Count barred/closed road records (etat_barre != 'Invalide' and etat_barre != 'Ouvert')
        barred = fetch_json(
            f"{API_BASE}/comptages-routiers-permanents/records?select="
            + quote("etat_barre, count(*) as n")
            + "&group_by=etat_barre&limit=20"
        )

        summary["datasets"]["comptages_routiers_permanents"] = {
            "status": "OK",
            "records_meta": (meta.get("metas") or {}).get("default", {}).get("records_count"),
            "time_bounds": {"min_t": min_t, "max_t": max_t},
            "etat_barre_distribution": barred.get("results"),
            "arc_topology_sample_count": len(arcs.get("results") or []),
            "arc_topology_preview": (arcs.get("results") or [])[:10],
            "sample_export": sample_info,
        }
    except Exception as exc:
        summary["datasets"]["comptages_routiers_permanents"] = {"status": "ERROR", "error": f"{type(exc).__name__}: {exc}"}

    summary["elapsed_seconds"] = round(time.monotonic() - started, 3)
    text = json.dumps(summary, indent=2, ensure_ascii=False)
    (root / "summaries" / "s0_wave2_paris_summary.json").write_text(text, encoding="utf-8")
    print("===SUMMARY_JSON_START===")
    print(text)
    print("===SUMMARY_JSON_END===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

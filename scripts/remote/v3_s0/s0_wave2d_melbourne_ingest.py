#!/usr/bin/env python3
"""Stage S0 Wave-2D: Melbourne SCATS + Victorian Traffic Signals + Planned/Unplanned Disruptions on gpu2.

Downloads from opendata.transport.vic.gov.au (verified HTTP 200 on gpu2):
  1. Victorian Traffic Signals GIS / CSV inventory
  2. Planned Disruptions - Road & Unplanned Disruptions - Road
  3. 1 recent monthly Traffic Signal Volume Data (SCATS) ZIP (preferring an October
     month to empirically verify the AEST/AEDT DST clock transition!)
  4. Catalog of Traffic Signal Configuration Data Sheets (operation sheets).
"""

from __future__ import annotations

import argparse
import csv
from http.client import HTTPException
import io
import json
import os
from pathlib import Path
import shutil
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen
import zipfile

USER_AGENT = "NaturePaper_PINN_ST-v3-StageS0-Melbourne/1.0"
CKAN_API = "https://opendata.transport.vic.gov.au/api/3/action"


def http_get_json(url: str, timeout: int = 45) -> dict:
    req = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def download_bounded(url: str, dest: Path, max_bytes: int = 250 * 1024 * 1024, timeout: int = 120) -> dict:
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    t0 = time.monotonic()
    last_err = None
    for attempt in range(4):
        existing = part.stat().st_size if part.exists() else 0
        headers = {"User-Agent": USER_AGENT}
        if existing > 0:
            headers["Range"] = f"bytes={existing}-"
        try:
            with urlopen(Request(url, headers=headers), timeout=timeout) as resp:
                code = getattr(resp, "status", resp.getcode())
                mode = "ab" if (existing > 0 and code == 206) else "wb"
                if mode == "wb":
                    existing = 0
                with part.open(mode) as out:
                    while True:
                        buf = resp.read(1024 * 1024)
                        if not buf:
                            break
                        if existing + len(buf) > max_bytes:
                            raise ValueError(f"Exceeded max_bytes={max_bytes}")
                        out.write(buf)
                        existing += len(buf)
            part.replace(dest)
            return {"status": "OK", "bytes": existing, "elapsed_s": round(time.monotonic() - t0, 2)}
        except (HTTPError, URLError, TimeoutError, OSError, HTTPException, ValueError) as exc:
            last_err = f"{type(exc).__name__}: {exc}"
            if isinstance(exc, ValueError):
                break
            time.sleep(min(20.0, 2.0 ** (attempt + 1)))
    return {"status": "ERROR", "error": str(last_err)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0")
    args = parser.parse_args()

    started = time.monotonic()
    root = Path(args.root)
    out_dir = root / "melbourne_scats"
    out_dir.mkdir(parents=True, exist_ok=True)
    (root / "summaries").mkdir(parents=True, exist_ok=True)

    summary: dict = {
        "stage": "v3_S0_wave2d_melbourne_ingest",
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": os.uname().nodename if hasattr(os, "uname") else sys.platform,
        "disk_free_gib_start": round(shutil.disk_usage(root).free / (1024 ** 3), 2),
        "packages": {},
    }

    queries = {
        "scats_volumes": "traffic-signal-volume-data",
        "victorian_signals": "victorian-traffic-signals",
        "planned_disruptions": "planned-disruptions-road",
        "unplanned_disruptions": "unplanned-disruptions-road",
        "config_sheets": "traffic-signal-configuration-data-sheets",
    }

    for label, slug in queries.items():
        pkg = None
        try:
            js = http_get_json(f"{CKAN_API}/package_show?id={quote(slug)}")
            if js.get("success"):
                pkg = js["result"]
        except Exception:
            pass
        if pkg is None:
            q_str = slug.replace("-", " ")
            try:
                js = http_get_json(f"{CKAN_API}/package_search?q={quote(q_str)}&rows=3")
                results = (js.get("result") or {}).get("results", [])
                if results:
                    pkg = results[0]
            except Exception as exc:
                summary["packages"][label] = {"error": f"{type(exc).__name__}: {exc}"}
                continue
        if pkg is None:
            summary["packages"][label] = {"error": "NOT_FOUND"}
            continue

        resources = pkg.get("resources", [])
        p_rec: dict = {
            "title": pkg.get("title"),
            "name": pkg.get("name"),
            "license": pkg.get("license_id"),
            "resource_count": len(resources),
            "resources_preview": [
                {"name": (r.get("name") or "")[:80], "format": r.get("format"), "url": r.get("url")}
                for r in (resources[:5] + resources[-5:] if len(resources) > 10 else resources)
            ],
        }

        # Download compact GIS/disruptions and 1 October SCATS volume zip
        if label in ("victorian_signals", "planned_disruptions", "unplanned_disruptions"):
            for r in resources[:2]:
                u = r.get("url")
                if not u:
                    continue
                ext = Path(u.split("?")[0]).suffix or ("." + str(r.get("format") or "dat").lower())
                dest = out_dir / f"{label}{ext}"
                dl = download_bounded(u, dest, max_bytes=100 * 1024 * 1024)
                p_rec["download"] = {"file": dest.name, **dl}
                if dl.get("status") == "OK":
                    if dest.suffix.lower() == ".json" or dest.suffix.lower() == ".geojson":
                        try:
                            j = json.loads(dest.read_text(encoding="utf-8", errors="replace"))
                            if isinstance(j, dict):
                                p_rec["json_keys"] = list(j.keys())[:15]
                                if "features" in j:
                                    p_rec["feature_count"] = len(j["features"])
                                elif "incidents" in j:
                                    p_rec["incident_count"] = len(j["incidents"])
                            elif isinstance(j, list):
                                p_rec["list_len"] = len(j)
                        except Exception as exc:
                            p_rec["parse_err"] = str(exc)
                    elif dest.suffix.lower() == ".zip":
                        try:
                            with zipfile.ZipFile(dest) as zf:
                                p_rec["zip_members"] = zf.namelist()[:20]
                        except Exception as exc:
                            p_rec["zip_err"] = str(exc)
                break
        elif label == "scats_volumes":
            # Prefer a recent October ZIP (to check DST transition) or smallest recent ZIP
            chosen = None
            for hint in ("october 2025", "oct 2025", "202510", "october 2024", "oct 2024", "202410", "2025", "2024"):
                for r in resources:
                    txt = ((r.get("name") or "") + " " + (r.get("url") or "")).lower()
                    if hint in txt and (str(r.get("format") or "").lower() == "zip" or ".zip" in txt):
                        chosen = r
                        break
                if chosen:
                    break
            if not chosen and resources:
                chosen = resources[0]
            if chosen and chosen.get("url"):
                dest = out_dir / f"scats_sample_{Path(chosen['url'].split('?')[0]).name}"
                dl = download_bounded(chosen["url"], dest, max_bytes=250 * 1024 * 1024)
                p_rec["chosen"] = {"name": chosen.get("name"), "url": chosen.get("url")}
                p_rec["download"] = {"file": dest.name, **dl}
                if dl.get("status") == "OK" and dest.suffix.lower() == ".zip":
                    try:
                        with zipfile.ZipFile(dest) as zf:
                            names = zf.namelist()
                            p_rec["zip_member_count"] = len(names)
                            p_rec["zip_members_sample"] = names[:10]
                            csv_m = next((n for n in names if n.lower().endswith(".csv")), None)
                            if csv_m:
                                with zf.open(csv_m) as raw:
                                    head = raw.read(256 * 1024).decode("utf-8-sig", errors="replace")
                                rdr = csv.reader(io.StringIO(head))
                                hdr = next(rdr, [])
                                r1 = next(rdr, [])
                                p_rec["scats_csv_preview"] = {
                                    "member": csv_m,
                                    "num_cols": len(hdr),
                                    "cols_head": hdr[:15],
                                    "cols_tail": hdr[-6:],
                                    "row1_head": r1[:10],
                                }
                    except Exception as exc:
                        p_rec["zip_err"] = str(exc)

        summary["packages"][label] = p_rec

    summary["disk_free_gib_end"] = round(shutil.disk_usage(root).free / (1024 ** 3), 2)
    summary["elapsed_seconds"] = round(time.monotonic() - started, 2)
    text = json.dumps(summary, indent=2, ensure_ascii=False)
    (root / "summaries" / "s0_wave2d_melbourne_summary.json").write_text(text, encoding="utf-8")
    print("===SUMMARY_JSON_START===")
    print(text)
    print("===SUMMARY_JSON_END===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

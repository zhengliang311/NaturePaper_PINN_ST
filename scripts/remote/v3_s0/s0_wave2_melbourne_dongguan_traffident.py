#!/usr/bin/env python3
"""Stage S0 Wave-2: Melbourne SCATS + TraffiDent/Kaggle + Dongguan Mendeley + extra HTTP-200 portals on gpu2."""

from __future__ import annotations

import argparse
from http.client import HTTPException
import json
import os
from pathlib import Path
import shutil
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

USER_AGENT = "NaturePaper_PINN_ST-v3-StageS0-Wave2/1.0"


def http_get(url: str, *, timeout: int = 45, max_bytes: int = 16 * 1024 * 1024, method: str = "GET", retries: int = 3):
    last_err = None
    for attempt in range(retries):
        req = Request(url, headers={"User-Agent": USER_AGENT}, method=method)
        try:
            with urlopen(req, timeout=timeout) as resp:
                status = getattr(resp, "status", resp.getcode())
                headers = {k.lower(): v for k, v in resp.headers.items()}
                body = b"" if method == "HEAD" else resp.read(max_bytes)
                return status, headers, body
        except HTTPError as exc:
            return exc.code, dict(exc.headers.items()) if exc.headers else {}, f"HTTPError {exc.code}: {exc.reason}".encode()
        except (URLError, TimeoutError, OSError, HTTPException) as exc:
            last_err = exc
            if attempt + 1 < retries:
                time.sleep(min(15.0, 2.0 ** (attempt + 1)))
    raise RuntimeError(f"{method} failed for {url}: {last_err}")


def probe_melbourne(root: Path) -> dict:
    out_dir = root / "melbourne_scats"
    out_dir.mkdir(parents=True, exist_ok=True)
    res: dict = {"portal": "https://opendata.transport.vic.gov.au"}
    queries = {
        "scats_volumes": "traffic signal volume",
        "signal_sites": "traffic lights",
        "disruptions": "disruptions",
        "roadworks": "roadworks",
    }
    res["searches"] = {}
    for label, q in queries.items():
        try:
            st, _, raw = http_get(
                f"https://opendata.transport.vic.gov.au/api/3/action/package_search?q={quote(q)}&rows=5"
            )
            js = json.loads(raw.decode("utf-8", errors="replace"))
            pkgs = []
            for p in (js.get("result") or {}).get("results", []):
                rlist = [
                    {
                        "name": (r.get("name") or "")[:90],
                        "format": r.get("format"),
                        "url": r.get("url"),
                        "size": r.get("size"),
                    }
                    for r in p.get("resources", [])
                ]
                pkgs.append({
                    "id": p.get("id"),
                    "name": p.get("name"),
                    "title": p.get("title"),
                    "license_id": p.get("license_id"),
                    "resource_count": len(rlist),
                    "resources_preview": rlist[:4] + rlist[-4:] if len(rlist) > 8 else rlist,
                })
            res["searches"][label] = {"http_status": st, "count": (js.get("result") or {}).get("count"), "packages": pkgs}
        except Exception as exc:
            res["searches"][label] = {"error": f"{type(exc).__name__}: {exc}"}
    return res


def probe_traffident_and_kaggle(root: Path) -> dict:
    out_dir = root / "traffident_xtraffic"
    out_dir.mkdir(parents=True, exist_ok=True)
    res: dict = {}
    # 1. Fetch official xtraffic-metadata.json (MLCommons Croissant)
    try:
        st, _, raw = http_get("https://raw.githubusercontent.com/XAITraffic/XTraffic/main/xtraffic-metadata.json")
        res["croissant_status"] = st
        if st == 200:
            (out_dir / "xtraffic-metadata.json").write_bytes(raw)
            js = json.loads(raw.decode("utf-8", errors="replace"))
            dist = js.get("distribution", [])
            res["croissant_distribution_preview"] = [
                {k: d.get(k) for k in ("name", "contentUrl", "encodingFormat", "contentSize", "description") if k in d}
                for d in dist[:20]
            ]
    except Exception as exc:
        res["croissant_error"] = f"{type(exc).__name__}: {exc}"

    # 2. Check Kaggle direct public download endpoint (HEAD / small byte probe)
    try:
        st, hdrs, raw = http_get(
            "https://www.kaggle.com/api/v1/datasets/download/gpxlcj/xtraffic",
            max_bytes=4096,
            timeout=30,
        )
        res["kaggle_direct_download_probe"] = {
            "http_status": st,
            "content_type": hdrs.get("content-type"),
            "content_length": hdrs.get("content-length"),
            "magic_hex": raw[:16].hex() if isinstance(raw, bytes) else None,
        }
    except Exception as exc:
        res["kaggle_direct_error"] = f"{type(exc).__name__}: {exc}"

    # 3. Check if kaggle CLI or credentials exist locally on host
    res["kaggle_cli"] = shutil.which("kaggle")
    res["kaggle_json_exists"] = (Path.home() / ".kaggle" / "kaggle.json").exists()
    return res


def probe_dongguan_mendeley(root: Path) -> dict:
    out_dir = root / "dongguan_cityartery"
    out_dir.mkdir(parents=True, exist_ok=True)
    res: dict = {"dataset_id": "ftzzmh2cmt"}
    for api_url in (
        "https://data.mendeley.com/public-api/datasets/ftzzmh2cmt?version=1",
        "https://data.mendeley.com/public-api/datasets/ftzzmh2cmt/files?version=1",
    ):
        try:
            st, _, raw = http_get(api_url)
            js = json.loads(raw.decode("utf-8", errors="replace"))
            if "files" in api_url:
                if isinstance(js, list):
                    res["files"] = [
                        {
                            "filename": f.get("filename"),
                            "size": f.get("size"),
                            "content_url": (f.get("content_details") or {}).get("download_url"),
                        }
                        for f in js[:25]
                    ]
                    res["file_count"] = len(js)
                else:
                    res["files_raw_keys"] = list(js.keys()) if isinstance(js, dict) else str(type(js))
            else:
                res["meta_status"] = st
                res["name"] = js.get("name")
                res["doi"] = (js.get("doi") or {}).get("id")
        except Exception as exc:
            res[api_url.split("/")[-1]] = f"ERROR: {type(exc).__name__}: {exc}"
    return res


def probe_bonus_open_portals() -> dict:
    """Check extra open European/North American traffic portals reachable with HTTP 200 on gpu2."""
    targets = {
        "tampere_signals": "https://data.tampere.fi/data/api/3/action/package_search?q=traffic+lights&rows=3",
        "chicago_crashes": "https://data.cityofchicago.org/api/views/85ca-t3if.json",
        "nyc_traffic_speed": "https://data.cityofnewyork.us/api/views/i4gi-tjbc.json",
        "nyc_collisions": "https://data.cityofnewyork.us/api/views/h9gi-nx95.json",
        "zenodo_utd19": "https://zenodo.org/api/records?q=UTD19+traffic&size=3",
        "zenodo_incident_loop": "https://zenodo.org/api/records?q=%22traffic+incident%22+%22occupancy%22&size=5",
    }
    out = {}
    for k, u in targets.items():
        try:
            st, _, raw = http_get(u, max_bytes=65536, timeout=20)
            entry = {"http_status": st, "bytes": len(raw)}
            if st == 200:
                try:
                    js = json.loads(raw.decode("utf-8", errors="replace"))
                    if "hits" in js:
                        entry["hits"] = [
                            {"id": h.get("id"), "title": (h.get("metadata") or {}).get("title", "")[:80]}
                            for h in (js["hits"].get("hits") or [])[:5]
                        ]
                    elif "name" in js:
                        entry["name"] = js.get("name")
                    elif "result" in js and isinstance(js["result"], dict):
                        entry["count"] = js["result"].get("count")
                except Exception:
                    pass
            out[k] = entry
        except Exception as exc:
            out[k] = {"error": f"{type(exc).__name__}: {exc}"}
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0")
    args = parser.parse_args()

    started = time.monotonic()
    root = Path(args.root)
    (root / "summaries").mkdir(parents=True, exist_ok=True)

    summary = {
        "stage": "v3_S0_wave2_melbourne_dongguan_traffident",
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": os.uname().nodename if hasattr(os, "uname") else sys.platform,
        "disk_free_gib_start": round(shutil.disk_usage(root).free / (1024 ** 3), 2),
        "melbourne": probe_melbourne(root),
        "traffident": probe_traffident_and_kaggle(root),
        "dongguan": probe_dongguan_mendeley(root),
        "bonus_portals": probe_bonus_open_portals(),
        "elapsed_seconds": round(time.monotonic() - started, 3),
    }

    text = json.dumps(summary, indent=2, ensure_ascii=False)
    (root / "summaries" / "s0_wave2_melbourne_dongguan_traffident_summary.json").write_text(text, encoding="utf-8")
    print("===SUMMARY_JSON_START===")
    print(text)
    print("===SUMMARY_JSON_END===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

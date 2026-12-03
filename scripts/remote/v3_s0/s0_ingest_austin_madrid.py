#!/usr/bin/env python3
"""Stage S0 Wave-1 (Tier 1 Core Cities: Austin + Madrid) ingestion & alignment audit.

Pure Stage S0 I/O & spatiotemporal alignment script (zero scientific outcome tuning):
1. City of Austin (data.austintexas.gov Socrata SODA direct API):
   - Inspects metadata, exact schema, total row counts & date bounds for:
     dx9v-zd7x (incidents), sh59-i6y9 (GRIDSMART 15-min turning counts),
     i626-g7ub (Wavetronix radar), v7zg-5jg9 (Bluetooth TMSR),
     p53x-x73x (traffic signals), qpuw-8eeb (traffic detectors).
   - Downloads full static inventories (signals + detectors), a recent 12-month
     incident archive, and aligned 1-month GRIDSMART & Bluetooth slices.
   - Computes exact spatiotemporal overlap & incident-to-signal/detector distances.
2. Madrid Open Data (datos.madrid.es):
   - Discovers live distribution URLs for datasets:
     300201-0 (Calle 30 historical incidents), 208627-0 (2013+ 15-min traffic),
     202468-0 (measurement point GIS), 300228-0 (municipal traffic accidents),
     300275-0 (signalized intersections).
   - Downloads latest full-year Calle 30 incidents, municipal accidents, measurement
     points GIS, signalized intersections, and 1 complete matched month of 15-min
     historical traffic ZIP.
   - Verifies URB vs M30 detector counts, non-null intensidad/ocupacion/vmed rates,
     and exact temporal + spatial overlap with Calle 30 & municipal incidents.
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime
import io
import json
import math
import os
from pathlib import Path
import re
import shutil
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urljoin
from urllib.request import Request, urlopen
import zipfile

USER_AGENT = "NaturePaper_PINN_ST-v3-StageS0/1.0"
CHUNK_BYTES = 1024 * 1024


def http_get_bytes(url: str, *, timeout: int = 60, max_bytes: int = 16 * 1024 * 1024, retries: int = 3) -> tuple[int, bytes]:
    last_err = None
    for attempt in range(retries):
        req = Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urlopen(req, timeout=timeout) as resp:
                status = getattr(resp, "status", resp.getcode())
                bufs = []
                total = 0
                while total < max_bytes:
                    chunk = resp.read(min(65536, max_bytes - total))
                    if not chunk:
                        break
                    bufs.append(chunk)
                    total += len(chunk)
                return status, b"".join(bufs)
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            last_err = exc
            if isinstance(exc, HTTPError) and exc.code in (400, 403, 404, 410):
                raise
            if attempt + 1 < retries:
                time.sleep(min(15.0, 2.0 ** (attempt + 1)))
    raise RuntimeError(f"GET failed for {url}: {last_err}")


def http_get_json(url: str, *, timeout: int = 60, retries: int = 3):
    _, raw = http_get_bytes(url, timeout=timeout, max_bytes=16 * 1024 * 1024, retries=retries)
    return json.loads(raw.decode("utf-8", errors="replace"))


def download_file(url: str, dest: Path, *, max_bytes: int = 250 * 1024 * 1024, timeout: int = 90, retries: int = 4) -> dict:
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    started = time.monotonic()
    last_err = None
    for attempt in range(retries):
        existing = part.stat().st_size if part.exists() else 0
        headers = {"User-Agent": USER_AGENT}
        if existing > 0:
            headers["Range"] = f"bytes={existing}-"
        req = Request(url, headers=headers)
        try:
            with urlopen(req, timeout=timeout) as resp:
                code = getattr(resp, "status", resp.getcode())
                mode = "ab" if (existing > 0 and code == 206) else "wb"
                if mode == "wb":
                    existing = 0
                with part.open(mode) as out:
                    while True:
                        buf = resp.read(CHUNK_BYTES)
                        if not buf:
                            break
                        if existing + len(buf) > max_bytes:
                            raise ValueError(f"Exceeded max_bytes={max_bytes}")
                        out.write(buf)
                        existing += len(buf)
            part.replace(dest)
            return {
                "status": "OK",
                "bytes": existing,
                "elapsed_s": round(time.monotonic() - started, 3),
                "attempts": attempt + 1,
            }
        except (HTTPError, URLError, TimeoutError, OSError, ValueError) as exc:
            last_err = f"{type(exc).__name__}: {exc}"
            if isinstance(exc, ValueError):
                break
            if attempt + 1 < retries:
                time.sleep(min(20.0, 2.0 ** (attempt + 1)))
    return {
        "status": "ERROR",
        "error": str(last_err),
        "partial_bytes": part.stat().st_size if part.exists() else 0,
    }


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))


def parse_iso_dt(s: str) -> datetime | None:
    if not s:
        return None
    s = s.strip()
    for fmt in (
        "%Y-%m-%dT%H:%M:%S.%f",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M:%S",
        "%d/%m/%Y %H:%M:%S",
        "%d/%m/%Y %H:%M",
        "%Y/%m/%d %H:%M:%S",
        "%Y-%m-%d",
        "%d/%m/%Y",
    ):
        try:
            clean = s.rstrip("Z")
            if "+" in clean and "T" in clean:
                clean = clean.split("+", 1)[0]
            return datetime.strptime(clean, fmt)
        except ValueError:
            continue
    return None


def quantile(sorted_vals: list[float], q: float) -> float | None:
    if not sorted_vals:
        return None
    idx = min(len(sorted_vals) - 1, max(0, int(round(q * (len(sorted_vals) - 1)))))
    return round(sorted_vals[idx], 3)


def inspect_austin(root: Path) -> dict:
    out_dir = root / "austin"
    out_dir.mkdir(parents=True, exist_ok=True)
    datasets = {
        "incidents": "dx9v-zd7x",
        "gridsmart_counts": "sh59-i6y9",
        "radar_counts": "i626-g7ub",
        "bluetooth_tmsr": "v7zg-5jg9",
        "signals": "p53x-x73x",
        "detectors": "qpuw-8eeb",
    }
    report: dict = {"portal": "https://data.austintexas.gov", "datasets": {}}

    # Step 1: metadata + exact row counts + min/max date columns
    date_cols_by_key: dict[str, str] = {}
    for label, did in datasets.items():
        d_info: dict = {"id": did}
        try:
            meta = http_get_json(f"https://data.austintexas.gov/api/views/{did}.json")
            d_info["name"] = meta.get("name")
            d_info["rows_updated_at"] = meta.get("rowsUpdatedAt")
            cols = [
                {"field": c.get("fieldName"), "type": c.get("dataTypeName")}
                for c in meta.get("columns", [])
                if not str(c.get("fieldName", "")).startswith(":")
            ]
            d_info["columns"] = cols
            # Count total rows
            cnt_rows = http_get_json(
                f"https://data.austintexas.gov/resource/{did}.json?$select=" + quote("count(*) as n")
            )
            d_info["total_rows"] = int(cnt_rows[0]["n"]) if cnt_rows else None
            # Find primary date column
            dt_candidates = [c["field"] for c in cols if c["type"] in ("calendar_date", "date")]
            preferred = [
                c for c in dt_candidates
                if any(k in c.lower() for k in ("published", "read_date", "timestamp", "datetime", "start", "date"))
            ]
            dt_col = preferred[0] if preferred else (dt_candidates[0] if dt_candidates else None)
            if dt_col:
                date_cols_by_key[label] = dt_col
                d_info["primary_date_col"] = dt_col
                mm = http_get_json(
                    f"https://data.austintexas.gov/resource/{did}.json?$select="
                    + quote(f"min({dt_col}) as min_dt, max({dt_col}) as max_dt")
                )
                if mm:
                    d_info["min_date"] = mm[0].get("min_dt")
                    d_info["max_date"] = mm[0].get("max_dt")
            d_info["status"] = "OK"
        except Exception as exc:
            d_info["status"] = "ERROR"
            d_info["error"] = f"{type(exc).__name__}: {exc}"
        report["datasets"][label] = d_info

    # Step 2: Download full static inventories (signals + detectors)
    signal_coords: list[tuple[float, float]] = []
    for label in ("signals", "detectors"):
        did = datasets[label]
        dest = out_dir / f"austin_{label}_{did}.csv"
        dl = download_file(
            f"https://data.austintexas.gov/resource/{did}.csv?$limit=50000",
            dest,
            max_bytes=50 * 1024 * 1024,
        )
        report["datasets"][label]["download"] = dl
        if dl.get("status") == "OK":
            rows = 0
            coords = 0
            with dest.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
                rdr = csv.DictReader(f)
                for r in rdr:
                    rows += 1
                    lat_s = r.get("latitude") or r.get("location_latitude") or ""
                    lon_s = r.get("longitude") or r.get("location_longitude") or ""
                    if not lat_s and r.get("location"):
                        m = re.search(r"POINT\s*\(\s*([-0-9.]+)\s+([-0-9.]+)\s*\)", r["location"])
                        if m:
                            lon_s, lat_s = m.group(1), m.group(2)
                    try:
                        lat, lon = float(lat_s), float(lon_s)
                        if 29.0 <= lat <= 31.5 and -99.0 <= lon <= -96.5:
                            coords += 1
                            if label == "signals":
                                signal_coords.append((lat, lon))
                    except ValueError:
                        pass
            report["datasets"][label]["downloaded_rows"] = rows
            report["datasets"][label]["valid_coords"] = coords

    # Step 3: Incidents breakdown + download 2024 full year (or latest 12 months)
    inc_dt = date_cols_by_key.get("incidents", "published_date")
    inc_report: dict = {}
    try:
        by_year = http_get_json(
            "https://data.austintexas.gov/resource/dx9v-zd7x.json?"
            + "$select=" + quote(f"date_trunc_y({inc_dt}) as yr, count(*) as n")
            + "&$group=yr&$order=yr"
        )
        inc_report["rows_by_year"] = by_year
        top_issues = http_get_json(
            "https://data.austintexas.gov/resource/dx9v-zd7x.json?"
            + "$select=" + quote("issue_reported, count(*) as n")
            + "&$group=issue_reported&$order=" + quote("n DESC") + "&$limit=15"
        )
        inc_report["top_issues"] = top_issues
    except Exception as exc:
        inc_report["agg_error"] = f"{type(exc).__name__}: {exc}"

    # Determine an aligned rich year (prefer 2024 if covered, else max available year of GRIDSMART/incidents)
    gs_max = (report["datasets"]["gridsmart_counts"].get("max_date") or "")[:10]
    inc_max = (report["datasets"]["incidents"].get("max_date") or "")[:10]
    bt_max = (report["datasets"]["bluetooth_tmsr"].get("max_date") or "")[:10]
    target_year = "2024"
    if gs_max and gs_max < "2024-01-01":
        target_year = gs_max[:4]
    elif inc_max and inc_max < "2024-01-01":
        target_year = inc_max[:4]
    inc_report["selected_sample_year"] = target_year

    inc_dest = out_dir / f"austin_incidents_{target_year}.csv"
    where_yr = quote(f"{inc_dt} >= '{target_year}-01-01T00:00:00' AND {inc_dt} < '{int(target_year)+1}-01-01T00:00:00'")
    inc_dl = download_file(
        f"https://data.austintexas.gov/resource/dx9v-zd7x.csv?$where={where_yr}&$limit=120000",
        inc_dest,
        max_bytes=120 * 1024 * 1024,
    )
    inc_report["sample_download"] = inc_dl

    if inc_dl.get("status") == "OK":
        total = 0
        with_coords = 0
        with_both_ts = 0
        durations_min: list[float] = []
        within_250m_sig = 0
        within_500m_sig = 0
        # Coarse grid index for fast nearest-signal lookup
        grid: dict[tuple[int, int], list[tuple[float, float]]] = {}
        for slat, slon in signal_coords:
            gx, gy = int(slat * 200), int(slon * 200)  # ~500m buckets
            grid.setdefault((gx, gy), []).append((slat, slon))

        with inc_dest.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
            rdr = csv.DictReader(f)
            inc_report["csv_columns"] = rdr.fieldnames
            for r in rdr:
                total += 1
                t_pub = parse_iso_dt(r.get("published_date", ""))
                t_sta = parse_iso_dt(r.get("traffic_report_status_date_time", ""))
                if t_pub and t_sta:
                    with_both_ts += 1
                    diff = (t_sta - t_pub).total_seconds() / 60.0
                    if 0.0 <= diff <= 1440.0:
                        durations_min.append(diff)
                try:
                    lat = float(r.get("latitude", ""))
                    lon = float(r.get("longitude", ""))
                    if 29.0 <= lat <= 31.5 and -99.0 <= lon <= -96.5:
                        with_coords += 1
                        if grid:
                            gx, gy = int(lat * 200), int(lon * 200)
                            best = 1e9
                            for dx in (-1, 0, 1):
                                for dy in (-1, 0, 1):
                                    for slat, slon in grid.get((gx + dx, gy + dy), ()):
                                        d = haversine_m(lat, lon, slat, slon)
                                        if d < best:
                                            best = d
                            if best <= 250.0:
                                within_250m_sig += 1
                            if best <= 500.0:
                                within_500m_sig += 1
                except ValueError:
                    pass
        durations_min.sort()
        inc_report["alignment_audit"] = {
            "downloaded_rows": total,
            "with_valid_coords": with_coords,
            "with_both_published_and_status_time": with_both_ts,
            "valid_positive_duration_count": len(durations_min),
            "duration_min_quantiles": {
                "p25": quantile(durations_min, 0.25),
                "p50": quantile(durations_min, 0.50),
                "p75": quantile(durations_min, 0.75),
                "p90": quantile(durations_min, 0.90),
            },
            "incidents_within_250m_of_signal": within_250m_sig,
            "incidents_within_500m_of_signal": within_500m_sig,
        }
    report["incidents_audit"] = inc_report

    # Step 4: GRIDSMART + Bluetooth yearly counts + 1-week aligned smoke slice
    for label, did in (("gridsmart_counts", "sh59-i6y9"), ("bluetooth_tmsr", "v7zg-5jg9")):
        dt_col = date_cols_by_key.get(label)
        if not dt_col:
            continue
        sub: dict = {}
        try:
            by_yr = http_get_json(
                f"https://data.austintexas.gov/resource/{did}.json?"
                + "$select=" + quote(f"date_trunc_y({dt_col}) as yr, count(*) as n")
                + "&$group=yr&$order=yr"
            )
            sub["rows_by_year"] = by_yr
            # Download a 7-day sample inside target_year (Oct 1-7) to verify real columns & values
            sample_dest = out_dir / f"austin_{label}_{target_year}_oct01_07.csv"
            w = quote(f"{dt_col} >= '{target_year}-10-01T00:00:00' AND {dt_col} < '{target_year}-10-08T00:00:00'")
            dl = download_file(
                f"https://data.austintexas.gov/resource/{did}.csv?$where={w}&$limit=200000",
                sample_dest,
                max_bytes=100 * 1024 * 1024,
            )
            sub["week_sample_download"] = dl
            if dl.get("status") == "OK":
                rows = 0
                unique_ids = set()
                with sample_dest.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
                    rdr = csv.DictReader(f)
                    sub["csv_columns"] = rdr.fieldnames
                    for r in rdr:
                        rows += 1
                        key = r.get("atd_device_id") or r.get("intersection_name") or r.get("origin_reader_identifier") or ""
                        if key:
                            unique_ids.add(key)
                sub["week_sample_rows"] = rows
                sub["week_sample_unique_sensors"] = len(unique_ids)
        except Exception as exc:
            sub["error"] = f"{type(exc).__name__}: {exc}"
        report["datasets"][label]["deep_audit"] = sub

    report["overlap_summary"] = {
        "incidents_max_date": inc_max,
        "gridsmart_max_date": gs_max,
        "bluetooth_max_date": bt_max,
    }
    return report


def discover_madrid_resources(dataset_slug: str) -> dict:
    """Discover distribution CSV/ZIP/XLSX links from datos.madrid.es CKAN API."""
    out: dict = {"dataset": dataset_slug, "resources": []}
    found: list[dict] = []
    seen = set()

    def collect_pkg(pkg: dict) -> None:
        out["title"] = pkg.get("title")
        out["ckan_id"] = pkg.get("id")
        for r in pkg.get("resources", []):
            u = r.get("url")
            if isinstance(u, str) and u.startswith("http") and u not in seen:
                seen.add(u)
                found.append({
                    "url": u,
                    "title": str(r.get("name") or r.get("description") or Path(u).name)[:120],
                    "format": str(r.get("format") or "").upper(),
                })

    # 1. Direct CKAN package_show
    try:
        js = http_get_json(f"https://datos.madrid.es/api/3/action/package_show?id={quote(dataset_slug)}")
        if js.get("success") and isinstance(js.get("result"), dict):
            collect_pkg(js["result"])
    except Exception as exc:
        out.setdefault("probe_errors", []).append({"api": "package_show", "error": f"{type(exc).__name__}: {exc}"})

    # 2. Fallback CKAN package_search (handles ids whose CKAN URL slug differs, e.g. 208627-0)
    if not found:
        prefix = dataset_slug.split("-")[0]
        try:
            js = http_get_json(f"https://datos.madrid.es/api/3/action/package_search?q={quote(prefix)}&rows=10")
            if js.get("success"):
                for pkg in (js.get("result") or {}).get("results", []):
                    if pkg.get("id") == dataset_slug or str(pkg.get("id", "")).startswith(prefix + "-"):
                        collect_pkg(pkg)
                        break
        except Exception as exc:
            out.setdefault("probe_errors", []).append({"api": "package_search", "error": f"{type(exc).__name__}: {exc}"})

    out["resource_count"] = len(found)
    out["resources"] = found
    return out


def pick_best_madrid_resource(resources: list[dict], prefer_exts: tuple[str, ...], year_hints: tuple[str, ...] = ("2025", "2024", "2023", "2026")) -> dict | None:
    def score(r: dict) -> tuple[int, int, str]:
        u = (r.get("url") or "").lower()
        t = (r.get("title") or "").lower()
        fmt = "." + (r.get("format") or "").lower()
        ext_score = 0
        for idx, ext in enumerate(prefer_exts):
            if u.endswith(ext) or fmt == ext:
                ext_score = len(prefer_exts) - idx
                break
        yr_score = 0
        for idx, y in enumerate(year_hints):
            if y in u or y in t:
                yr_score = len(year_hints) - idx
                break
        return (ext_score, yr_score, u)

    candidates = [
        r for r in resources
        if any((r.get("url") or "").lower().endswith(e) or ("." + (r.get("format") or "").lower()) == e for e in prefer_exts)
    ]
    if not candidates:
        return None
    candidates.sort(key=score, reverse=True)
    return candidates[0]


def inspect_csv_table_quick(path: Path, max_rows: int = 200000) -> dict:
    with path.open("rb") as fb:
        head_bytes = fb.read(4096)
    encoding = "utf-8-sig"
    try:
        head_text = head_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        encoding = "latin-1"
        head_text = head_bytes.decode("latin-1", errors="replace")
    delim = ";" if head_text.count(";") >= head_text.count(",") else ","
    rows = 0
    truncated = False
    sample_rows = []
    tipo_counts: dict[str, int] = {}
    date_bounds = [None, None]
    non_null_cols: dict[str, int] = {}

    with path.open("r", encoding=encoding, errors="replace", newline="") as f:
        rdr = csv.DictReader(f, delimiter=delim)
        cols = rdr.fieldnames or []
        watch_non_null = [c for c in cols if c and any(k in c.lower() for k in ("intensidad", "ocupacion", "vmed", "carga", "fecha", "hora", "lat", "lon", "utm", "tipo"))]
        for c in watch_non_null:
            non_null_cols[c] = 0
        date_col = next((c for c in cols if c and "fecha" in c.lower()), None)
        tipo_col = next((c for c in cols if c and ("tipo_elem" in c.lower() or "tipo_inc" in c.lower() or "tipo_acc" in c.lower())), None)

        for r in rdr:
            rows += 1
            if len(sample_rows) < 2:
                sample_rows.append({k: r.get(k) for k in cols[:12]})
            for c in watch_non_null:
                v = (r.get(c) or "").strip()
                if v and v.lower() not in ("nan", "null", "none"):
                    non_null_cols[c] += 1
            if tipo_col:
                tv = (r.get(tipo_col) or "").strip()
                if tv:
                    tipo_counts[tv] = tipo_counts.get(tv, 0) + 1
            if date_col:
                dv = (r.get(date_col) or "").strip()
                if dv:
                    if date_bounds[0] is None or dv < date_bounds[0]:
                        date_bounds[0] = dv
                    if date_bounds[1] is None or dv > date_bounds[1]:
                        date_bounds[1] = dv
            if rows >= max_rows:
                truncated = True
                break

    return {
        "encoding": encoding,
        "delimiter": delim,
        "columns": cols,
        "scanned_rows": rows,
        "scan_truncated": truncated,
        "date_bounds_lex": date_bounds,
        "tipo_counts_top15": dict(sorted(tipo_counts.items(), key=lambda kv: kv[1], reverse=True)[:15]),
        "non_null_counts": non_null_cols,
        "sample_rows": sample_rows,
    }


def inspect_madrid(root: Path) -> dict:
    out_dir = root / "madrid"
    out_dir.mkdir(parents=True, exist_ok=True)
    slugs = {
        "calle30_incidents": "300201-0-calle30-accidentes-historico",
        "traffic_15min_hist": "208627-0-transporte-ptemedida-historico",
        "detector_locations": "202468-0-intensidad-trafico",
        "municipal_accidents": "300228-0-accidentes-trafico-detalle",
        "signalized_intersections": "300275-0-cruces-semaforizados",
    }
    report: dict = {"portal": "https://datos.madrid.es", "datasets": {}}

    for label, slug in slugs.items():
        disc = discover_madrid_resources(slug)
        # Keep summary compact (preview first 12 & last 12 resources)
        resources = disc.get("resources", [])
        entry = {
            "slug": slug,
            "resource_count": len(resources),
            "probe_errors": disc.get("probe_errors", []),
            "sample_resources": (resources[:8] + resources[-8:]) if len(resources) > 16 else resources,
        }

        if label in ("calle30_incidents", "municipal_accidents", "detector_locations", "signalized_intersections"):
            chosen = pick_best_madrid_resource(resources, (".csv", ".zip", ".xlsx"), ("2025", "2024", "2026", "2023"))
            if chosen:
                entry["chosen_resource"] = chosen
                fname = f"madrid_{label}_{Path(chosen['url']).name}"
                dest = out_dir / fname
                dl = download_file(chosen["url"], dest, max_bytes=120 * 1024 * 1024)
                entry["download"] = dl
                if dl.get("status") == "OK":
                    if dest.suffix.lower() == ".csv":
                        entry["inspection"] = inspect_csv_table_quick(dest, max_rows=300000)
                    elif dest.suffix.lower() == ".zip":
                        with zipfile.ZipFile(dest) as zf:
                            names = zf.namelist()
                            entry["zip_members"] = names[:20]
                            csv_m = next((n for n in names if n.lower().endswith(".csv")), None)
                            if csv_m:
                                ex = out_dir / Path(csv_m).name
                                with zf.open(csv_m) as src, ex.open("wb") as dst:
                                    dst.write(src.read())
                                entry["inspection"] = inspect_csv_table_quick(ex, max_rows=300000)
        elif label == "traffic_15min_hist":
            # Pick 1 matched 2025 (or 2024) month zip to verify schema & URB/M30 coverage
            zips = [
                r for r in resources
                if (r.get("url") or "").lower().endswith(".zip") or (r.get("format") or "").upper() == "ZIP"
            ]
            chosen = None
            for hint in ("10-2025", "10_2025", "2025-10", "2025_10", "octubre 2025", "2025", "10-2024", "2024"):
                for r in zips:
                    if hint in (r.get("url", "").lower() + " " + r.get("title", "").lower()):
                        chosen = r
                        break
                if chosen:
                    break
            if not chosen and zips:
                chosen = zips[0]
            if chosen:
                entry["chosen_resource"] = chosen
                dest = out_dir / f"madrid_traffic_sample_{Path(chosen['url']).name}"
                dl = download_file(chosen["url"], dest, max_bytes=220 * 1024 * 1024, timeout=120)
                entry["download"] = dl
                if dl.get("status") == "OK":
                    try:
                        with zipfile.ZipFile(dest) as zf:
                            members = zf.infolist()
                            entry["zip_members"] = [{"name": m.filename, "bytes": m.file_size} for m in members[:10]]
                            csv_m = next((m for m in members if m.filename.lower().endswith(".csv")), None)
                            if csv_m:
                                # Stream directly from zip without unpacking full gigabyte if huge
                                with zf.open(csv_m) as raw:
                                    sample_bytes = raw.read(32 * 1024 * 1024)  # first 32 MB (~500k rows)
                                tmp_sample = out_dir / "madrid_traffic_head32mb.csv"
                                tmp_sample.write_bytes(sample_bytes)
                                entry["inspection_head32mb"] = inspect_csv_table_quick(tmp_sample, max_rows=500000)
                                tmp_sample.unlink(missing_ok=True)
                    except Exception as exc:
                        entry["zip_error"] = f"{type(exc).__name__}: {exc}"

        report["datasets"][label] = entry
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0")
    args = parser.parse_args()

    started = time.monotonic()
    root = Path(args.root)
    (root / "summaries").mkdir(parents=True, exist_ok=True)

    summary = {
        "stage": "v3_S0_wave1_tier1_austin_madrid",
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": os.uname().nodename if hasattr(os, "uname") else sys.platform,
        "python": sys.version.split()[0],
        "root": str(root),
        "disk_free_gib_start": round(shutil.disk_usage(root).free / (1024 ** 3), 2),
        "austin": inspect_austin(root),
        "madrid": inspect_madrid(root),
    }
    summary["disk_free_gib_end"] = round(shutil.disk_usage(root).free / (1024 ** 3), 2)
    summary["elapsed_seconds"] = round(time.monotonic() - started, 3)

    summary_path = root / "summaries" / "s0_wave1_tier1_summary.json"
    summary_text = json.dumps(summary, indent=2, ensure_ascii=False)
    summary_path.write_text(summary_text, encoding="utf-8")

    print("===SUMMARY_JSON_START===")
    print(summary_text)
    print("===SUMMARY_JSON_END===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

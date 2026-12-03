#!/usr/bin/env python3
"""v4.0 Flagship Tier-1 Signalized 15-Min Urban Arterial Ingestion: Austin, Texas (Zero-Email Socrata Open Data).

Pre-registered out-of-time split (frozen BEFORE examining any traffic outcomes):
  - DEV:         May 2019 (2019-05-01..31) + October 2019 (2019-10-01..31) [62 pre-COVID days]
  - LOCKED_TEST: May 2021 (2021-05-01..31) [31 days, 2 years out-of-time]

Streams compact CSV slices directly from City of Austin Open Data (data.austintexas.gov):
  1. p53x-x73x: Traffic Signals GIS registry (for exact reader-to-signal GPS matching)
  2. 6yd9-yz29: Travel Sensors (Bluetooth reader GPS locations)
  3. dx9v-zd7x: Real-Time Traffic Incident Reports (exact published_date & status_date_time clearance clock)
  4. v7zg-5jg9: Bluetooth Travel Sensors 15-min directed signalized arterial segment travel times & speeds
"""

from __future__ import annotations

import csv
from datetime import date, timedelta
import gzip
import hashlib
import json
from pathlib import Path
import time
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts" / "local_data" / "austin_v4"
OUT.mkdir(parents=True, exist_ok=True)


def fetch_bytes(url: str, *, timeout: int = 45, retries: int = 4) -> bytes:
    last_err = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) NaturePaperAudit/4.0"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:
            last_err = e
            time.sleep(2.0 * (attempt + 1))
    raise RuntimeError(f"Failed after {retries} tries: {url} -> {last_err}")


def download_signals_and_sensors() -> None:
    sig_p = OUT / "signals_p53x.json"
    if not sig_p.exists():
        b = fetch_bytes("https://data.austintexas.gov/resource/p53x-x73x.json?$limit=5000")
        sig_p.write_bytes(b)
        print(f"Saved signals_p53x.json: {len(b):,} bytes", flush=True)
    ts_p = OUT / "travel_sensors_6yd9.json"
    if not ts_p.exists():
        b = fetch_bytes("https://data.austintexas.gov/resource/6yd9-yz29.json?$limit=5000")
        ts_p.write_bytes(b)
        print(f"Saved travel_sensors_6yd9.json: {len(b):,} bytes", flush=True)


def download_incidents_month(yr: int, mo: int) -> Path:
    dst = OUT / f"incidents_{yr}_{mo:02d}.csv.gz"
    if dst.exists() and dst.stat().st_size > 1000:
        print(f"Cached {dst.name} ({dst.stat().st_size:,} B)", flush=True)
        return dst
    nxt_yr, nxt_mo = (yr + 1, 1) if mo == 12 else (yr, mo + 1)
    sel = urllib.parse.quote("traffic_report_id,published_date,traffic_report_status_date_time,issue_reported,traffic_report_status,latitude,longitude,address")
    wh = urllib.parse.quote(f"published_date >= '{yr}-{mo:02d}-01T00:00:00' AND published_date < '{nxt_yr}-{nxt_mo:02d}-01T00:00:00'")
    url = f"https://data.austintexas.gov/resource/dx9v-zd7x.csv?$select={sel}&$where={wh}&$limit=50000"
    b = fetch_bytes(url, timeout=60)
    with gzip.open(dst, "wb") as gz:
        gz.write(b)
    n_lines = b.count(b"\n") - 1
    print(f"Downloaded {dst.name}: {n_lines:,} incidents ({dst.stat().st_size:,} B gz)", flush=True)
    return dst


def download_bluetooth_month(yr: int, mo: int) -> Path:
    dst = OUT / f"bluetooth_15m_{yr}_{mo:02d}.csv.gz"
    if dst.exists() and dst.stat().st_size > 100000:
        print(f"Cached {dst.name} ({dst.stat().st_size:,} B)", flush=True)
        return dst
    start_d = date(yr, mo, 1)
    end_d = date(yr + 1, 1, 1) if mo == 12 else date(yr, mo + 1, 1)
    sel = urllib.parse.quote(
        "origin_reader_identifier,destination_reader_identifier,origin_roadway,origin_cross_street,"
        "origin_direction,destination_roadway,destination_cross_street,segment_length_miles,"
        "timestamp,average_travel_time_seconds,average_speed_mph,summary_interval_minutes"
    )
    tmp = OUT / f"bluetooth_15m_{yr}_{mo:02d}.csv.gz.tmp"
    tot_rows = 0
    wrote_hdr = False
    cur = start_d
    with gzip.open(tmp, "wb") as gz:
        while cur < end_d:
            nxt = min(end_d, cur + timedelta(days=3))
            offset = 0
            while True:
                wh = urllib.parse.quote(f"timestamp >= '{cur.isoformat()}T00:00:00' AND timestamp < '{nxt.isoformat()}T00:00:00'")
                url = f"https://data.austintexas.gov/resource/v7zg-5jg9.csv?$select={sel}&$where={wh}&$order=timestamp&$limit=100000&$offset={offset}"
                b = fetch_bytes(url, timeout=60)
                lines = b.splitlines(keepends=True)
                if len(lines) <= 1:
                    break
                if not wrote_hdr:
                    gz.write(lines[0])
                    wrote_hdr = True
                for ln in lines[1:]:
                    gz.write(ln)
                n_got = len(lines) - 1
                tot_rows += n_got
                if n_got < 100000:
                    break
                offset += 100000
            cur = nxt
            print(f"  BT {yr}-{mo:02d} up to {cur.isoformat()}: {tot_rows:,} rows", flush=True)
    tmp.replace(dst)
    print(f"Finished {dst.name}: {tot_rows:,} rows ({dst.stat().st_size:,} B gz)", flush=True)
    return dst


def main() -> int:
    t0 = time.monotonic()
    download_signals_and_sensors()
    receipt = {"stage": "v4_austin_15min_signalized_ingestion", "months": {}}
    for split, yr, mo in [("DEV", 2019, 5), ("DEV", 2019, 10), ("LOCKED_TEST", 2021, 5)]:
        ip = download_incidents_month(yr, mo)
        bp = download_bluetooth_month(yr, mo)
        receipt["months"][f"{yr}-{mo:02d}"] = {
            "split": split,
            "incidents_gz": ip.name, "incidents_bytes": ip.stat().st_size,
            "incidents_sha256": hashlib.sha256(ip.read_bytes()).hexdigest()[:16],
            "bt_gz": bp.name, "bt_bytes": bp.stat().st_size,
            "bt_sha256": hashlib.sha256(bp.read_bytes()).hexdigest()[:16],
        }
    receipt["elapsed_s"] = round(time.monotonic() - t0, 2)
    (OUT / "austin_ingestion_receipt.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print("AUSTIN INGESTION COMPLETE:", json.dumps(receipt, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

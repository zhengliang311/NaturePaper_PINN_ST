import csv, gzip, io, json, pathlib, time, urllib.parse, urllib.request

OUT = pathlib.Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST\artifacts\local_data\austin_v4")

def download_month(yr: int, mo: int):
    t0 = time.monotonic()
    nm = mo + 1 if mo < 12 else 1
    ny = yr if mo < 12 else yr + 1
    s0, s1 = f"{yr}-{mo:02d}-01T00:00:00", f"{ny}-{nm:02d}-01T00:00:00"
    # Incidents
    inc_p = OUT / f"incidents_{yr}_{mo:02d}.csv.gz"
    if not inc_p.exists():
        cols = "traffic_report_id,published_date,traffic_report_status_date_time,issue_reported,traffic_report_status,latitude,longitude,address"
        w = urllib.parse.quote(f"published_date >= '{s0}' AND published_date < '{s1}'")
        u = f"https://data.austintexas.gov/resource/dx9v-zd7x.csv?$select={cols}&$where={w}&$limit=50000"
        data = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "NatureCitiesV4"}), timeout=60).read()
        with gzip.open(inc_p, "wb") as f: f.write(data)
        print(f"Saved {inc_p.name}: {data.count(b'\\n')-1} rows ({inc_p.stat().st_size} B gz)", flush=True)
    # Bluetooth 15-min in 3-day chunks
    bt_p = OUT / f"bluetooth_15m_{yr}_{mo:02d}.csv.gz"
    if not bt_p.exists():
        cols = "origin_reader_identifier,destination_reader_identifier,origin_roadway,origin_cross_street,origin_direction,destination_roadway,destination_cross_street,segment_length_miles,timestamp,average_travel_time_seconds,average_speed_mph,summary_interval_minutes"
        days = 31 if mo in (1, 3, 5, 7, 8, 10, 12) else 30
        tot = 0
        with gzip.open(bt_p, "wt", encoding="utf-8", newline="") as out_f:
            wrote_hdr = False
            for d0 in range(1, days + 1, 3):
                d1 = min(days + 1, d0 + 3)
                a = f"{yr}-{mo:02d}-{d0:02d}T00:00:00"
                b = f"{ny}-{nm:02d}-01T00:00:00" if d1 > days else f"{yr}-{mo:02d}-{d1:02d}T00:00:00"
                w = urllib.parse.quote(f"timestamp >= '{a}' AND timestamp < '{b}'")
                u = f"https://data.austintexas.gov/resource/v7zg-5jg9.csv?$select={cols}&$where={w}&$limit=250000"
                txt = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "NatureCitiesV4"}), timeout=90).read().decode("utf-8", errors="replace")
                lines = txt.splitlines()
                if len(lines) <= 1: continue
                if not wrote_hdr:
                    out_f.write(lines[0] + "\n"); wrote_hdr = True
                for ln in lines[1:]:
                    out_f.write(ln + "\n"); tot += 1
                print(f"  BT {yr}-{mo:02d} up to {b[:10]}: {tot:,} rows", flush=True)
        print(f"Finished {bt_p.name}: {tot:,} rows ({bt_p.stat().st_size} B gz) in {time.monotonic()-t0:.1f}s", flush=True)

download_month(2021, 3)

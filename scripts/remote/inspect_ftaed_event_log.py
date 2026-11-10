"""One fixed public event-log structure inspection; no radar or traffic outcomes.

2023-10-02 is the first Monday of the published October main window, chosen
before reading records. This file is technical-development material, not an
independent evaluation event. One GET, <=32768 bytes, 50 s/512 MiB, no retry.
Original bytes remain on the server; stdout contains a small structural summary.
"""
import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import io
import json
import math
from pathlib import Path
import platform
import re
import sys
import time
import urllib.error
import urllib.request

URL = ("https://vanderbilt.box.com/index.php?rm=box_download_shared_file"
       "&shared_name=f2hs7pvrivdzgzklui31uvutwggbuttz&file_id=f_1622801619738")
FIELDS = ["event_update_time", "milemarker", "event_update_type",
          "event_id", "classification", "status"]
LIMIT = 32768
EXPECTED_BYTES = 7497  # Observed Box item metadata; stop if this selected asset changes.


def small_counts(values):
    counts = Counter(values)
    items = counts.most_common(8)
    return {"distinct": len(counts), "top": [
        {"value": k[:160], "count": v, "text_truncated": len(k) > 160}
        for k, v in items], "other_rows": sum(counts.values()) - sum(v for _, v in items)}


def summarize(raw):
    text = raw.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text), delimiter=";", strict=True)
    if reader.fieldnames != FIELDS:
        raise ValueError("Unexpected schema; do not reinterpret or select another file")
    rows = list(reader)
    if any(None in r or any(v is None for v in r.values()) for r in rows):
        raise ValueError("Inconsistent CSV record width")
    # A separate positional reading detects row-width/count errors before grouping.
    positions = list(csv.reader(io.StringIO(text), delimiter=";", strict=True))
    nonblank = [r for r in positions[1:] if r]
    if len(nonblank) != len(rows) or any(len(r) != len(FIELDS) for r in nonblank):
        raise ValueError("Positional and named record readings disagree")
    ids = Counter(r["event_id"] for r in rows if r["event_id"])
    types = Counter()
    aware = naive = 0
    for r in rows:
        value = r["event_update_time"]
        if not value:
            types["missing"] += 1
        elif re.fullmatch(r"[+-]?\d+(\.\d+)?", value):
            types["numeric_units_unestablished"] += 1
        else:
            try:
                stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
                types["ISO_parseable"] += 1
                aware += stamp.tzinfo is not None
                naive += stamp.tzinfo is None
            except ValueError:
                types["other_text"] += 1
    miles = []
    for r in rows:
        try:
            value = float(r["milemarker"])
            if math.isfinite(value):
                miles.append(value)
        except ValueError:
            pass
    return {
        "fields": FIELDS, "row_count": len(rows), "positional_row_count": len(nonblank),
        "unique_nonempty_event_ids": len(ids),
        "ids_with_multiple_rows": sum(n > 1 for n in ids.values()),
        "rows_per_id_histogram": dict(Counter(ids.values())),
        "exact_duplicate_rows": len(rows) - len({tuple(r[f] for f in FIELDS) for r in rows}),
        "missing_by_field": {f: sum(not r[f] for r in rows) for f in FIELDS},
        "update_types": small_counts(r["event_update_type"] for r in rows),
        "classifications": small_counts(r["classification"] for r in rows),
        "statuses": small_counts(r["status"] for r in rows),
        "time_forms": dict(types), "ISO_with_offset": aware, "ISO_without_offset": naive,
        "time_examples": list(dict.fromkeys(r["event_update_time"] for r in rows))[:3],
        "finite_milemarker_count": len(miles),
        "milemarker_range": [min(miles), max(miles)] if miles else None,
        "time_semantics": "source update field; units/timezone/availability not inferred",
        "physical_onset_clearance": "not established by structure inspection",
        "rows_are_independent_events": False,
    }


def self_test():
    header = ";".join(FIELDS) + "\n"
    row = "2023-10-02 01:02:03;60.5;update;fixture_1;closure;\"two; terms\"\n"
    result = summarize((header + row + row).encode())
    assert (result["row_count"], result["unique_nonempty_event_ids"],
            result["exact_duplicate_rows"], result["ISO_without_offset"]) == (2, 1, 1, 2)
    assert result["statuses"]["top"][0]["value"] == "two; terms"
    assert summarize(header.encode())["row_count"] == 0
    bad = header + "bad;row\n"
    try:
        summarize(bad.encode())
    except ValueError:
        pass
    else:
        raise AssertionError("Width mismatch was not exposed")
    print("4 artificial structure checks passed; no network or real records")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--source-commit")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    if args.output_dir is None or args.source_commit is None:
        parser.error("--output-dir and --source-commit are required")
    import os
    import resource
    import signal
    resource.setrlimit(resource.RLIMIT_AS, (512 * 1024**2, 512 * 1024**2))
    resource.setrlimit(resource.RLIMIT_CPU, (15, 15))
    args.output_dir.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    report = {"source_commit": args.source_commit, "source_url": URL,
              "file_id": "1622801619738", "file_name": "2023-10-02.csv",
              "started_utc": datetime.now(timezone.utc).isoformat(),
              "host": platform.node(), "python": sys.version, "executable": sys.executable,
              "cpu_affinity_before": sorted(os.sched_getaffinity(0)),
              "scope": "event_log_structure_only", "download_attempts_allowed": 1,
              "max_bytes": LIMIT, "max_seconds": 50, "max_memory_MiB": 512,
              "traffic_response_read": False, "automatic_retries": 0,
              "formal_physical_runtime_profile": "NA: no physics or statistical evaluation"}
    def expired(*_):
        raise TimeoutError("Fixed 50 s metadata budget exhausted")
    signal.signal(signal.SIGALRM, expired)
    signal.alarm(50)
    code = 1
    try:
        if report["cpu_affinity_before"] != [23] or sys.version_info[:2] != (3, 11):
            raise RuntimeError("Expected Python 3.11 and CPU23 before any data access")
        request = urllib.request.Request(URL, headers={"User-Agent": "NaturePaper-metadata/1"})
        with urllib.request.urlopen(request, timeout=20) as response:
            report["http_status"] = response.status
            report["content_type"] = response.headers.get("Content-Type")
            report["content_length"] = response.headers.get("Content-Length")
            if response.status != 200:
                raise ValueError("Expected complete HTTP200, not a partial body")
            raw = response.read(LIMIT + 1)
        if len(raw) > LIMIT:
            raise ValueError("Download exceeds fixed metadata budget")
        with (args.output_dir / "2023-10-02.csv").open("xb") as stream:
            stream.write(raw)
        report["bytes"] = len(raw)
        declared = report["content_length"]
        if len(raw) != EXPECTED_BYTES or (declared is not None and int(declared) != len(raw)):
            raise ValueError("Incomplete or changed asset; preserve bytes and stop")
        report["structure"] = summarize(raw)
        report["status"] = "STRUCTURE_READ_COMPLETE"
        code = 0
    except Exception as exc:
        report["status"] = "FAILED_METADATA_READ"
        report["error_type"] = type(exc).__name__
        # Do not log redirect query strings or a server response body.
        report["error"] = str(exc)[:200] if not isinstance(exc, urllib.error.URLError) else "HTTP/network error; no retry"
    finally:
        signal.alarm(0)
        report["cpu_affinity_after"] = sorted(os.sched_getaffinity(0))
        report["elapsed_seconds"] = time.monotonic() - started
        report["ended_utc"] = datetime.now(timezone.utc).isoformat()
        report["exit_code"] = code
        report["peak_rss_KiB"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        output = json.dumps(report, ensure_ascii=False, sort_keys=True)
        with (args.output_dir / "structure-summary.json").open("x", encoding="utf-8") as stream:
            stream.write(output + "\n")
        print(output, flush=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())

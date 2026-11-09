"""Fetch one fixed public network on the server; report nt1 structure, not traffic."""
from __future__ import annotations

import argparse
import json
import os
import platform
import signal
import sys
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen
import xml.etree.ElementTree as ET


URL = ("https://raw.githubusercontent.com/Pi-Star-Lab/RESCO/v1.0/"
       "resco_benchmark/environments/arterial4x4/arterial4x4.net.xml")


def nt1_metadata(data: bytes) -> dict:
    root = ET.fromstring(data)
    programs = [element for element in root.findall("tlLogic")
                if element.get("id") == "nt1"]
    junctions = [element for element in root.findall("junction")
                 if element.get("id") == "nt1"]
    connections = [dict(element.attrib) for element in root.findall("connection")
                   if element.get("tl") == "nt1"]
    if not programs or len(junctions) != 1 or not connections:
        raise ValueError("The fixed source does not provide complete nt1 program/junction/connections")
    edges = {connection[side] for connection in connections for side in ("from", "to")}
    via = {connection["via"] for connection in connections if "via" in connection}
    adjacent = []
    for edge in root.findall("edge"):
        lanes = [dict(lane.attrib) for lane in edge.findall("lane")
                 if edge.get("id") in edges or lane.get("id") in via]
        if lanes:
            adjacent.append({"edge": dict(edge.attrib), "lanes": lanes})
    return {
        "programs": [{"attributes": dict(program.attrib),
                      "phases": [dict(phase.attrib) for phase in program.findall("phase")]}
                     for program in programs],
        "junction": dict(junctions[0].attrib),
        "requests": [dict(request.attrib) for request in junctions[0].findall("request")],
        "connections": connections,
        "adjacent_lanes": adjacent,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=False)
    signal.alarm(60)
    started = time.monotonic()
    summary = {
        "kind": "public_source_static_metadata_only", "source_url": URL,
        "reader_commit": args.source_commit, "target": "nt1",
        "hostname": platform.node(), "python": platform.python_version(),
        "cpu_affinity": sorted(os.sched_getaffinity(0)),
        "traffic_values_read": False, "simulator_started": False,
        "new_traffic_solutions": 0, "automatic_fetch_retry": 0,
    }
    result = 2
    try:
        with urlopen(URL, timeout=20) as response:
            summary.update(http_status=response.status, final_url=response.url)
            data = response.read(4 * 1024 * 1024 + 1)
        if len(data) > 4 * 1024 * 1024:
            raise ValueError("The fixed network exceeds the four-MiB source-read budget")
        (args.output_dir / "arterial4x4.net.xml").write_bytes(data)
        summary["source_bytes"] = len(data)
        summary["metadata"] = nt1_metadata(data)
        summary["status"] = "STRUCTURE_READ_NOT_PHYSICAL_VALIDATION"
        result = 0
    except HTTPError as error:
        summary.update(status="SOURCE_FETCH_FAILED", http_status=error.code,
                       error_type=type(error).__name__, error=str(error))
    except Exception as error:
        summary.update(status="SOURCE_READ_FAILED", error_type=type(error).__name__,
                       error=str(error))
    summary.update(exit_code=result, elapsed_s=time.monotonic() - started)
    encoded = json.dumps(summary, ensure_ascii=False, indent=2)
    if len(encoded.encode("utf-8")) > 65536:
        summary.pop("metadata", None)
        summary.update(status="SMALL_SUMMARY_BUDGET_EXCEEDED", exit_code=2)
        encoded = json.dumps(summary, ensure_ascii=False, indent=2)
        result = 2
    (args.output_dir / "source-metadata.json").write_text(encoded + "\n", encoding="utf-8")
    print(encoded, flush=True)
    return result


if __name__ == "__main__":
    sys.exit(main())

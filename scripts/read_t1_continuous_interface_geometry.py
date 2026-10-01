#!/usr/bin/env python3
"""Read physical-domain interface classes from existing continuous evidence."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import sys
from time import monotonic

from analyze_t1_continuous_boundary_evidence import Endpoint, Q, Readout


def location_class(x: Endpoint, length: Q) -> str:
    if x == Endpoint.rational(0):
        return "upstream_boundary"
    if x == Endpoint.rational(length):
        return "downstream_boundary"
    if Endpoint.rational(0) < x < Endpoint.rational(length):
        return "interior"
    raise ValueError("interface is outside the physical road domain")


def write(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, separators=(",", ":"))
        stream.write("\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--summary", required=True, type=Path)
    args = parser.parse_args()
    if platform.system() != "Linux":
        raise RuntimeError("traffic-evidence analysis is server-only")
    if args.output.exists() or args.summary.exists():
        raise FileExistsError("preserve the existing geometry readout")
    started = monotonic()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    evidence = json.loads(args.evidence.read_text(encoding="utf-8"))
    length = Q(config["link"]["length_m"])
    width = Q(config["representation"]["maximum_front_root_enclosure_width_m"])
    verifier, all_rows, small = Readout(), {}, {}
    for arm_id, arm in evidence["arms"].items():
        counts = {"interior": 0, "upstream_boundary": 0, "downstream_boundary": 0}
        corrections, rows, selected = 0, [], []
        for row in arm["public_readout"]:
            verifier.time()
            fronts = []
            for old in row["fronts"]:
                x = verifier.endpoint(old["position_m"], width)
                location = location_class(x, length)
                counts[location] += 1
                kind = old["kind"] if location == "interior" else location + "_contact"
                corrections += int(kind != old["kind"])
                fronts.append({"position_m": old["position_m"], "location_class": location,
                               "kind": kind, "interior_interface": location == "interior"})
            out = {"time_s": row["time_s"], "interfaces": fronts}
            rows.append(out)
            if row["time_s"] in {"80", "1650", "5400"}:
                selected.append(out)
        all_rows[arm_id] = rows
        small[arm_id] = {"interface_location_counts": counts,
                         "known_original_boundary_label_corrections": corrections,
                         "selected_readout": selected}
    if not all(verifier.checks.values()):
        raise ValueError("stored algebraic coordinate enclosures are invalid")
    common = {"scope": "EXISTING_EVIDENCE_PHYSICAL_DOMAIN_GEOMETRY_READOUT",
              "source_evidence": str(args.evidence), "traffic_evolution_executed": False,
              "original_evidence_modified": False, "full_spacetime_front_lineage_closed": False}
    write(args.output, {**common, "arms": all_rows})
    summary = {**common, "arms": small, "elapsed_seconds": monotonic() - started,
               "environment": {"hostname": platform.node(), "python_executable": sys.executable,
                               "cpu_affinity": sorted(os.sched_getaffinity(0)),
                               "analysis_allocation_id": os.environ.get("T1_REFERENCE_ALLOCATION_ID")}}
    write(args.summary, summary)
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

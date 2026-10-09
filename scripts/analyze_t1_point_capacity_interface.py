#!/usr/bin/env python3
"""Independent scalar conservation, half-line wave and constrained-trace equations.

No interface constructor, numerical traffic solver or neural model is imported.
Only the existing execution-environment collector is reused.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import platform
from time import monotonic

from analyze_t1_two_signal_finite_measurement import environment


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify_case(case, row, config):
    """Direct elementary equations for one declared instantaneous interface."""
    p, tolerance = config["fundamental_diagram"], config["comparison"]
    v, w, jam = (float(p[key]) for key in
                 ("free_flow_speed", "congestion_wave_speed", "jam_density"))
    if v <= w:
        critical = jam / (1. + v / w)
        maximum = v * critical
    else:
        critical = jam * ((w / v) / (1. + w / v))
        maximum = w * (jam / (1. + w / v))
    flow = lambda density: min(v * density, w * (jam - density), maximum)
    left, right, capacity = (float(case[key]) for key in
                             ("left_density", "right_density", "point_capacity"))
    require(all(math.isfinite(value) for value in (left, right, capacity))
            and 0 <= left <= jam and 0 <= right <= jam and 0 <= capacity <= maximum,
            "inadmissible fixed interface input")
    demand, supply = min(v * left, maximum), min(maximum, w * (jam - right))
    natural, q = min(demand, supply), min(demand, supply, capacity)
    free = critical if q == maximum else q / v
    congested = critical if q == maximum else jam - q / w
    a = left if left <= critical and q == demand else congested
    b = right if right >= critical and q == supply else free
    active = q < natural
    jump = "NONE" if a == b else ("CONSTRAINED_STATIONARY" if active else "CLASSICAL_STATIONARY")
    limiters = [name for name, value in (("DEMAND", demand), ("SUPPLY", supply),
                                        ("POINT_CAPACITY", capacity)) if value == q]
    ft, dt, st = (float(tolerance[key]) for key in
                  ("absolute_flux_tolerance", "absolute_density_tolerance", "absolute_speed_tolerance"))
    def close(name, value, expected, tol):
        require(isinstance(value, (int, float)) and not isinstance(value, bool)
                and math.isfinite(value) and abs(value - expected) <= tol, name + " differs")
    require(row["case_id"] == case["case_id"], "case_id differs")
    for key, expected in (("flux", q), ("unconstrained_flux", natural)):
        close(key, row[key], expected, ft)
    for key, expected in (("left_trace", a), ("right_trace", b)):
        close(key, row[key], expected, dt)
    require(row["active_limiters"] == limiters and row["point_constraint_active"] == active
            and row["interface_jump_kind"] == jump, "exact activity or tie convention differs")
    require(0 <= a <= jam and 0 <= b <= jam and q <= capacity, "capacity or invariant domain failure")
    shared_defect = max(abs(flow(a) - q), abs(flow(b) - q), abs(flow(a) - flow(b)))
    require(shared_defect <= ft, "one-sided shared flux differs")
    entropy_defects = []
    for side, start, end, record in (("left", left, a, row["left_wave"]),
                                   ("right", b, right, row["right_wave"])):
        close(side + ".left_density", record["left_density"], start, dt)
        close(side + ".right_density", record["right_density"], end, dt)
        if start == end:
            kind, lo, hi = "NONE", None, None
        elif max(start, end) <= critical:
            kind, lo, hi = "CONTACT", v, v
        elif min(start, end) >= critical:
            kind, lo, hi = "CONTACT", -w, -w
        elif start < end:
            kind = "SHOCK"
            lo = hi = (flow(end) - flow(start)) / (end - start)
        else:
            kind, lo, hi = "RAREFACTION", -w, v
        require(record["kind"] == kind, side + ".kind differs")
        if lo is None:
            require(record["minimum_speed"] is record["maximum_speed"] is None,
                    side + ".NONE has a speed")
            continue
        close(side + ".minimum_speed", record["minimum_speed"], lo, st)
        close(side + ".maximum_speed", record["maximum_speed"], hi, st)
        require(hi <= st if side == "left" else lo >= -st, side + " wave travels toward interface")
        if kind == "RAREFACTION":
            require(start > end and lo == -w and hi == v, "incorrect rarefaction fan")
            continue
        rh = flow(end) - flow(start) - lo * (end - start)
        require(abs(rh) <= ft, side + " Rankine-Hugoniot failure")
        for k in (0., critical, jam, start, end, (start + end) / 2):
            sign = lambda density: (density > k) - (density < k)
            defect = (sign(end) * (flow(end) - flow(k)) - sign(start) * (flow(start) - flow(k))
                      - lo * (abs(end - k) - abs(start - k)))
            require(defect <= ft, side + " off-interface entropy failure")
            entropy_defects.append(defect)
    # The active gate intentionally has a nonclassical stationary jump; its
    # homogeneous entropy defect is reported, not mistakenly vetoed.
    sign_a, sign_b = (a > critical) - (a < critical), (b > critical) - (b < critical)
    interface_defect = sign_b * (flow(b) - flow(critical)) - sign_a * (flow(a) - flow(critical))
    if not active:
        require(interface_defect <= ft, "inactive interface homogeneous entropy failure")
    else:
        require(a >= critical >= b and abs(q - capacity) <= ft,
                "active constrained trace orientation differs")
    return {"case_id": case["case_id"], "all_checks_passed": True,
            "point_constraint_active": active, "interface_jump_kind": jump,
            "maximum_shared_flux_defect": shared_defect,
            "maximum_off_interface_entropy_defect": max(entropy_defects, default=0.),
            "interface_homogeneous_entropy_enforced": not active,
            "interface_homogeneous_entropy_defect_at_critical": interface_defect}


def run(args):
    if platform.system() != "Linux" or os.environ.get("T1_REFERENCE_ALLOCATION_ID") != args.allocation_id:
        raise RuntimeError("point-interface independent analysis requires its server allocation")
    import resource
    import signal
    args.output_dir.mkdir(parents=True, exist_ok=False)
    started, rows, error = monotonic(), [], None
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    def guard(_signum=None, _frame=None):
        if monotonic() - started > 60 or peak() > 512:
            signal.setitimer(signal.ITIMER_REAL, 0)
            raise RuntimeError("point-interface independent 60 s/512 MiB budget")
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    with (args.output_dir / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        try:
            config = json.loads(args.config.read_text(encoding="utf-8"))
            full = json.loads((args.construction_dir / "point-capacity-readout.json").read_text(encoding="utf-8"))
            small = json.loads((args.construction_dir / "point-capacity-summary.json").read_text(encoding="utf-8"))
            require(len(config["cases"]) == len(full["rows"]) == full["case_count"] == 125,
                    "fixed matrix incomplete")
            for current in (full, small):
                require(current["source_commit"] == args.source_commit and current["scope"] == config["scope"]
                        and current["environment"]["analysis_allocation_id"] == args.allocation_id
                        and current["all_requested_checks_passed"] is True and current["error"] is None
                        and current["elapsed_seconds"] <= 60 and current["peak_rss_mib"] <= 512,
                        "current constructor incomplete, source/allocation differs or budget exceeded")
            for case, row in zip(config["cases"], full["rows"]):
                guard()
                rows.append(verify_case(case, row, config))
                log.write(f"{datetime.now(timezone.utc).isoformat()} {case['case_id']} INDEPENDENT_PASS\n")
            guard()
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        complete = error is None and len(rows) == 125
        summary = {"scope": "T1_POINT_CAPACITY_INTERFACE_DEVELOPMENT_ONLY",
            "source_commit": args.source_commit, "environment": environment(args.allocation_id),
            "all_requested_checks_passed": complete, "scientific_status": "POINT_INTERFACE_INDEPENDENT_COMPLETE" if complete else "PARTIAL",
            "case_count": len(rows), "error": error, "elapsed_seconds": monotonic() - started,
            "peak_rss_mib": peak(), "jump_kind_counts": dict(Counter(r["interface_jump_kind"] for r in rows)),
            "active_point_constraint_count": sum(r["point_constraint_active"] for r in rows),
            "maximum_shared_flux_defect": max((r["maximum_shared_flux_defect"] for r in rows), default=None),
            "maximum_off_interface_entropy_defect": max((r["maximum_off_interface_entropy_defect"] for r in rows), default=None),
            "new_traffic_evolution_count": 0, "neural_training_count": 0}
        for filename, value in (("independent-readout.json", {**summary, "rows": rows}),
                                ("independent-summary.json", summary)):
            with (args.output_dir / filename).open("x", encoding="utf-8") as stream:
                json.dump(value, stream, separators=(",", ":"), allow_nan=False)
        log.write(f"{datetime.now(timezone.utc).isoformat()} {summary['scientific_status']}\n")
    print(json.dumps({"all_requested_checks_passed": complete, "case_count": len(rows), "error": error}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("config", "construction-dir", "output-dir"):
        parser.add_argument("--" + key, type=Path, required=True)
    for key in ("source-commit", "allocation-id"):
        parser.add_argument("--" + key, required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())

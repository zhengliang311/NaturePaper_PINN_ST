#!/usr/bin/env python3
"""Server-only instantaneous point-capacity traces; no traffic evolution."""
from __future__ import annotations

import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram
from cascade_pinn.physics.point_capacity_interface import solve_point_capacity_riemann
from analyze_t1_two_signal_finite_measurement import environment

ACK = "ACK_SERVER_ONLY_T1_POINT_CAPACITY_INTERFACE"


def run(args):
    if (platform.system() != "Linux" or args.server_execution_ack != ACK
            or os.environ.get("T1_REFERENCE_ALLOCATION_ID") != args.allocation_id):
        raise RuntimeError("instantaneous interface construction requires its server allocation")
    import resource
    import signal
    config = json.loads(args.config.read_text(encoding="utf-8"))
    fd = TriangularFundamentalDiagram(**config["fundamental_diagram"])
    args.output_dir.mkdir(parents=True, exist_ok=False)
    started, rows, error = monotonic(), [], None
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    def guard(_signum=None, _frame=None):
        if monotonic() - started > 60 or peak() > 512:
            signal.setitimer(signal.ITIMER_REAL, 0)
            raise RuntimeError("point-interface 60 s/512 MiB budget")
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    with (args.output_dir / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        try:
            if len(config["cases"]) != 125:
                raise ValueError("the fixed interface matrix must contain 125 instantaneous states")
            for case in config["cases"]:
                guard()
                solution = solve_point_capacity_riemann(
                    fd, case["left_density"], case["right_density"], case["point_capacity"]
                )
                rows.append({"case_id": case["case_id"], **asdict(solution)})
                log.write(f"{datetime.now(timezone.utc).isoformat()} {case['case_id']} {solution.interface_jump_kind}\n")
            guard()
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        complete = error is None and len(rows) == 125
        summary = {"scope": config["scope"], "source_commit": args.source_commit,
            "environment": environment(args.allocation_id), "all_requested_checks_passed": complete,
            "scientific_status": "POINT_INTERFACE_CONSTRUCTED_PENDING_INDEPENDENT" if complete else "PARTIAL",
            "case_count": len(rows), "error": error, "elapsed_seconds": monotonic() - started,
            "peak_rss_mib": peak(), "new_traffic_evolution_count": 0, "neural_training_count": 0}
        for filename, value in (("point-capacity-readout.json", {**summary, "rows": rows}),
                                ("point-capacity-summary.json", summary)):
            with (args.output_dir / filename).open("x", encoding="utf-8") as stream:
                json.dump(value, stream, separators=(",", ":"), allow_nan=False)
        log.write(f"{datetime.now(timezone.utc).isoformat()} {summary['scientific_status']}\n")
    print(json.dumps({"all_requested_checks_passed": complete, "case_count": len(rows), "error": error}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("config", "output-dir"):
        parser.add_argument("--" + key, type=Path, required=True)
    for key in ("source-commit", "allocation-id", "server-execution-ack"):
        parser.add_argument("--" + key, required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())

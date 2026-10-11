#!/usr/bin/env python3
"""Read complete attempted-demand accounting from existing continuous curves."""
from __future__ import annotations

import argparse
from fractions import Fraction as Q
import json
import os
from pathlib import Path
import platform
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from cascade_pinn.physics.closure_duration_predictors import Curve
from cascade_pinn.physics.demand_cohort_ledger import cohort_ledger
from run_t1_two_signal_supply_loss_reference import environment, write_new

ACK = "ACK_SERVER_ONLY_T1_DEMAND_COHORT"
ARMS = ("NO_EVENT", "D060", "D180", "D300", "D420")


def read_config(path):
    config = json.loads(path.read_text(encoding="utf-8"))
    if ([arm for origin in config["origins"].values() for arm in origin["arms"]] != list(ARMS)
            or tuple(Q(config[k]) for k in ("horizon_s", "demand_veh_per_s", "free_flow_time_s"))
            != (Q(5400), Q(75, 416), Q(54))
            or config["budget"] != {"maximum_seconds_per_child": 20, "maximum_peak_rss_mib": 512,
                "threads": 1, "new_continuous_solutions": 0, "new_ctm_solutions": 0,
                "maximum_local_small_records_bytes": 131072, "automatic_retry_or_extension": False}):
        raise ValueError("fixed five-arm accounting inputs or budget differ")
    return config


def load_origins(config):
    for name, origin in config["origins"].items():
        path = Path(origin["run_dir"])
        host = json.loads((path / "host-completion.json").read_text(encoding="utf-8"))
        done = json.loads((path / "independent-analysis/independent-summary.json").read_text(encoding="utf-8"))
        complete = (done.get("all_independent_physical_checks_passed") and done.get("all_requested_cells_analyzed")
                    if name == "baseline" else done.get("all_requested_checks_passed") and done.get("all_requested_cells_analyzed"))
        if (host["status"] != "COMPLETED" or host["source"]["commit"] != origin["source_commit"]
                or host["actual_child_exit_code"] != 0 or host["actual_independent_exit_code"] != 0
                or done["source_commit"] != origin["source_commit"] or done["error"] is not None or not complete):
            raise ValueError("specified original completion evidence differs")
        for arm in origin["arms"]:
            record = json.loads((path / "traffic-results" / (arm + "_reference-boundaries.json")).read_text(encoding="utf-8"))
            if (record["status"] != "SERIAL_BOUNDARIES_CLOSED" or Q(record["completed_until_s"]) != 5400
                    or len(record["boundaries"]) != 5):
                raise ValueError("specified complete continuous boundary record required")
            yield arm, record["boundaries"]


def row_ledger(boundaries, horizon, demand, free_time):
    curves = [Curve([(r["start_s"], r["end_s"], r["initial_count_veh"], r["rate_veh_per_s"])
                     for r in boundaries[index]]) for index in (0, 4)]
    attempts = Curve([(0, horizon, 0, demand)])
    return cohort_ledger(attempts, *curves, free_time)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "output-dir"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("source-commit", "server-execution-ack"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    if (platform.system() != "Linux" or args.server_execution_ack != ACK
            or not os.environ.get("T1_REFERENCE_ALLOCATION_ID")):
        raise RuntimeError("actual evidence accounting requires the declared server allocation")
    import resource
    import signal
    config = read_config(args.config)
    args.output_dir.mkdir(parents=True, exist_ok=False)
    start, rows, error = monotonic(), [], None
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    def guard(_signum=None, _frame=None):
        if monotonic() - start > 20 or peak() > 512:
            raise RuntimeError("fixed accounting 20 s/512 MiB budget exhausted")
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    with (args.output_dir / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        try:
            for arm, boundaries in load_origins(config):
                values = row_ledger(boundaries, *(Q(config[k]) for k in
                    ("horizon_s", "demand_veh_per_s", "free_flow_time_s")))
                rows.append({"arm_id": arm, "closure_duration_s": 0 if arm == "NO_EVENT" else int(arm[1:]),
                             "ledger": {k: str(v) for k, v in values.items()}})
                guard()
                log.write(arm + " COHORT_ACCOUNTING_COMPLETE\n")
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        complete = error is None and [r["arm_id"] for r in rows] == list(ARMS)
        summary = {"source_commit": args.source_commit, "environment": environment(),
            "all_requested_checks_passed": complete, "error": error, "row_count": len(rows),
            "elapsed_seconds": monotonic() - start, "peak_rss_mib": peak(),
            "new_continuous_solutions": 0, "new_ctm_solutions": 0,
            "scientific_status": "PENDING_INDEPENDENT_INTEGRATION" if complete else "PARTIAL"}
        write_new(args.output_dir / "cohort-readout.json", {**summary, "rows": rows})
        write_new(args.output_dir / "cohort-summary.json", summary)
        log.write(summary["scientific_status"] + "\n")
    print(json.dumps({"complete": complete, "error": error}))
    return 0 if complete else 2


if __name__ == "__main__":
    raise SystemExit(main())

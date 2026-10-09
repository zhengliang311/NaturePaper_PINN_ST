#!/usr/bin/env python3
"""Server-only finite one-step density pairs; no trajectory or neural training."""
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
from cascade_pinn.physics.conservative_density_update import (
    conservative_density_step, weighted_l1,
)
from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram
from analyze_t1_two_signal_finite_measurement import environment

ACK = "ACK_SERVER_ONLY_T1_CONSERVATIVE_DENSITY_UPDATE"


def pair_readout(fd, pair, widths, dt, gates, point_fraction, source_fraction, sink_fraction, alpha):
    first, second = tuple(pair["first"]), tuple(pair["second"])
    lower = tuple(min(a, b) for a, b in zip(first, second))
    upper = tuple(max(a, b) for a, b in zip(first, second))
    inputs = {"first": first, "second": second, "lower": lower, "upper": upper}
    steps = {key: conservative_density_step(fd, value, widths, dt, gates, point_fraction,
                source_demand=source_fraction * fd.capacity, sink_supply=sink_fraction * fd.capacity)
             for key, value in inputs.items()}
    updated = {key: step.densities for key, step in steps.items()}
    field_next = tuple((1-alpha) * a + alpha * b for a, b in zip(updated["first"], second))
    residual = tuple(a-b for a, b in zip(field_next, updated["first"]))
    before = weighted_l1([a-b for a, b in zip(first, second)], widths)
    after = weighted_l1([a-b for a, b in zip(updated["first"], updated["second"])], widths)
    residual_norm = weighted_l1(residual, widths)
    field_error = weighted_l1([a-b for a, b in zip(field_next, updated["second"])], widths)
    return {"pair_id": pair["pair_id"], "time_step_s": dt, "signal_gates": list(gates),
            "point_capacity_fraction": point_fraction, "inputs": inputs,
            "steps": {key: asdict(value) for key, value in steps.items()},
            "field_next": field_next, "field_discrete_residual": residual,
            "weighted_l1_before_veh": before, "weighted_l1_after_veh": after,
            "weighted_residual_norm_veh": residual_norm, "field_error_next_veh": field_error,
            "field_error_upper_bound_veh": before + residual_norm}


def run(args):
    if (platform.system() != "Linux" or args.server_execution_ack != ACK
            or os.environ.get("T1_REFERENCE_ALLOCATION_ID") != args.allocation_id):
        raise RuntimeError("finite density construction requires its current server allocation")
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
            raise RuntimeError("finite-density 60s/512MiB budget")
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    with (args.output_dir / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        try:
            for pair in config["density_pairs"]:
                for gates in config["signal_gate_pairs"]:
                    for capacity in config["point_capacity_fractions"]:
                        for dt in config["time_steps_s"]:
                            guard()
                            rows.append(pair_readout(fd, pair, config["control_volume_widths_m"], dt,
                                gates, capacity, config["source_demand_capacity_fraction"],
                                config["sink_supply_capacity_fraction"], config["field_next_mixing_fraction"]))
                            log.write(f"{datetime.now(timezone.utc).isoformat()} P{len(rows):03d} CONSTRUCTED\n")
            if len(rows) != 144 or config["budget"]["declared_pair_gate_dt_count"] != 144:
                raise ValueError("declared 144 finite pairs incomplete")
            guard()
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        complete = error is None and len(rows) == 144
        summary = {"scope": config["scope"], "source_commit": args.source_commit,
            "environment": environment(args.allocation_id), "all_requested_checks_passed": complete,
            "scientific_status": "CONSERVATIVE_DENSITY_CONSTRUCTED_PENDING_INDEPENDENT" if complete else "PARTIAL",
            "pair_gate_dt_count": len(rows), "finite_euler_map_evaluation_count": 4*len(rows),
            "error": error, "elapsed_seconds": monotonic() - started, "peak_rss_mib": peak(),
            "full_traffic_trajectory_count": 0, "neural_training_count": 0,
            "new_reference_truth_count": 0, "old_traffic_recomputed": False}
        for name, value in (("conservative-density-readout.json", {**summary, "rows": rows}),
                             ("conservative-density-summary.json", summary)):
            with (args.output_dir / name).open("x", encoding="utf-8") as stream:
                json.dump(value, stream, separators=(",", ":"), allow_nan=False)
        log.write(f"{datetime.now(timezone.utc).isoformat()} {summary['scientific_status']}\n")
    print(json.dumps({"all_requested_checks_passed": complete, "pair_gate_dt_count": len(rows), "error": error}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "output-dir"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("source-commit", "allocation-id", "server-execution-ack"):
        parser.add_argument("--" + name, required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Aggregate twelve independently read panels without running traffic or inference."""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import platform
import signal
from time import monotonic

from analyze_t1_stratified_supply_smc import compare_marginals
from run_t1_two_signal_supply_loss_reference import write_new


def collect(batch, config, commit):
    rows, slots = [], []
    order = [(issue, design, n) for issue in config["issue_times_s"]
             for design in config["observation_designs"] for n in (32, 64)]
    for index, (issue, design, n) in enumerate(order):
        directory = batch / f"P{index:03d}"
        slot = {"panel_id": directory.name, "issue_time_s": issue, "design_id": design,
                "n_particles": n, "status": "NOT_EVALUABLE", "error": None}
        try:
            records = {key: json.loads(path.read_text(encoding="utf-8")) for key, path in {
                "host": directory / "host-completion.json", "preflight": directory / "preflight.json",
                "parent": batch / f"P{index:03d}-parent-exit.json",
                "construction": directory / "smc-results/smc-summary.json",
                "independent": directory / "independent-analysis/independent-summary.json",
                "p0": directory / "0-process.json", "p1": directory / "1-process.json"}.items()}
            h, c, a = records["host"], records["construction"], records["independent"]
            slot.update(parent_exit_code=records["parent"]["exit_code"],
                constructor_exit_code=records["p0"]["exit_code"], independent_exit_code=records["p1"]["exit_code"],
                callback_count=c["likelihood_callback_count"], new_prefix_count=c["new_prefix_solution_count"],
                new_forecast_count=c["new_full_horizon_solution_count"],
                constructor_seconds=c["elapsed_seconds"], independent_seconds=a["elapsed_seconds"],
                constructor_peak_rss_mib=c["peak_rss_mib"], independent_peak_rss_mib=a["peak_rss_mib"])
            if not (h["source"]["commit"] == commit and not h["source"]["dirty"]
                    and c["source_commit"] == a["source_commit"] == commit
                    and h["panel_index"] == index and h["n_particles"] == n
                    and records["parent"]["panel_index"] == index
                    and records["parent"]["source_commit"] == commit
                    and records["preflight"]["admitted"] is True
                    and records["preflight"]["allocation_id"] == h["allocation_id"]
                    and c["environment"]["measurement_allocation_id"] == h["allocation_id"]
                    and a["allocation_id"] == a["environment"]["analysis_allocation_id"] == h["allocation_id"]
                    and h["runtime_and_source_unchanged"] is True
                    and h["child_runtime_and_allocation_match"] == [True, True]
                    and h["child_inputs_unchanged"] == [True, True]
                    and c["evaluation_labels_opened"] is False and a["evaluation_labels_opened"] is False):
                raise ValueError("panel identity, source, allocation, inputs or labels mismatch")
            for stage in ("constructor", "independent"):
                if (not math.isfinite(slot[stage + "_seconds"]) or slot[stage + "_seconds"] >
                        config["budget"][stage + "_wall_seconds_by_particle_count"][str(n)]
                        or slot[stage + "_peak_rss_mib"] > 512):
                    raise ValueError(stage + " exceeded fixed budget")
            if not (slot["callback_count"] <= 114*n and slot["new_prefix_count"] <= 114*n
                    and slot["new_forecast_count"] <= 2*n):
                raise ValueError("per-panel physical allocation exceeded")
            if not (all(slot[k] == 0 for k in ("parent_exit_code", "constructor_exit_code", "independent_exit_code"))
                    and h["status"] == "COMPLETED" and h["all_requested_checks_passed"] is True
                    and c["all_requested_checks_passed"] is True and a["all_requested_checks_passed"] is True):
                raise ValueError("failed or partial panel retained without comparison")
            verified = json.loads((directory / "independent-analysis/verified-panel.json").read_text(encoding="utf-8"))
            if not (verified["source_commit"] == commit and verified["allocation_id"] == h["allocation_id"]
                    and verified["panel_index"] == index):
                raise ValueError("verified distribution identity differs")
            row = verified["panel"]
            if ((row["panel_id"], row["issue_time_s"], row["design_id"], row["n_particles"])
                    != (directory.name, issue, design, n) or row["posterior"]["status"] != "COMPLETE"):
                raise ValueError("verified distribution is not the declared complete panel")
            fields = ("status", "beta", "log_evidence", "evaluation_count", "ess", "unique_ancestors",
                      "positive_weight_unique_ancestors", "positive_weight_unique_supply_parameters",
                      "moves_attempted", "moves_accepted", "out_of_bounds_rejections", "domain_mass")
            slot["bridge_columns"] = a["bridge_diagnostic_columns"]
            slot["branches"] = {b: {**{k: r[k] for k in fields},
                "bridge_diagnostics": r["bridge_diagnostics"]}
                for b, r in a["panels"][0]["branches"].items()}
            rows.append(row)
            slot.update(status="INDEPENDENTLY_READ", branch_mass=row["posterior"]["branch_mass"])
        except (OSError, KeyError, ValueError) as exc:
            slot["error"] = f"{type(exc).__name__}: {exc}"
        slots.append(slot)
    comparisons = compare_marginals(rows, config)
    complete = len(rows) == 12
    return {"source_commit": commit, "scope": config["scope"], "slots": slots,
        "all_panels_independently_read": complete, "marginal_comparisons": comparisons,
        "compared_marginal_count": sum(len(c["targets"]) for c in comparisons),
        "numerical_agreement": all(c.get("agreement", False) for c in comparisons) if complete else None,
        "matching_marginal_count": sum(t["agreement"] for c in comparisons for t in c["targets"]),
        "evaluation_labels_opened": False, "new_traffic_solutions": 0,
        "calibration_or_pinn_advantage_established": False,
        "status": "COMPLETE_NUMERICAL_COMPARISON" if complete else "PARTIAL_NUMERICAL_COMPARISON"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("batch-dir", "config", "output-dir"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    if platform.system() != "Linux":
        raise RuntimeError("scientific aggregation runs on the server only")
    import resource
    started = monotonic()
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError("30 s aggregation limit")))
    signal.alarm(30)
    args.output_dir.mkdir(parents=True, exist_ok=False)
    config = json.loads(args.config.read_text(encoding="utf-8"))
    result = collect(args.batch_dir, config, args.source_commit)
    result.update(elapsed_seconds=monotonic()-started, peak_rss_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,
                  hostname=platform.node(), cpu_affinity=sorted(os.sched_getaffinity(0)))
    if result["peak_rss_mib"] > 512:
        raise RuntimeError("aggregation memory budget exceeded")
    if len(json.dumps(result).encode()) > 262144:
        raise ValueError("compact numerical summary exceeds transfer budget; preserve server evidence")
    write_new(args.output_dir / "numerical-summary.json", result)
    signal.alarm(0)
    print(json.dumps({k: result[k] for k in ("status", "compared_marginal_count", "numerical_agreement")}))
    return 0 if result["all_panels_independently_read"] else 2


if __name__ == "__main__":
    raise SystemExit(main())

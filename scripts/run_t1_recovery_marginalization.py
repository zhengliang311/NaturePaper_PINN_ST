#!/usr/bin/env python3
"""Server-only finite recovery integration using completed early development panels."""
from __future__ import annotations

import argparse
from copy import deepcopy
from fractions import Fraction as Q
import json
import math
import os
from pathlib import Path
import platform
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from cascade_pinn.physics.recovery_marginalization import recovery_score
from run_t1_two_signal_supply_loss_reference import write_new
from run_t1_two_signal_finite_measurement import environment

ACK = "ACK_SERVER_ONLY_T1_RECOVERY_MARGINALIZATION"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def aggregate(rows, config):
    result = {}
    fields = ("sampled_mean_recovery_crps", "integrated_mean_recovery_crps",
              "sampled_mean_composite_crps", "integrated_mean_composite_crps")
    for model in ("prior", "conditioned"):
        events = []
        for event_id in config["origin"]["development_events"]:
            selected = [r[model] for r in rows if r["development_event_id"] == event_id]
            complete = len(selected) == 2 and all(r is not None for r in selected)
            event = {"development_event_id": event_id,
                     "status": "EVALUABLE" if complete else "NOT_EVALUABLE"}
            for key, getter in zip(fields, (
                lambda r: r["sampled_recovery_score"]["mean_crps"],
                lambda r: r["integrated_recovery_score"]["mean_crps"],
                lambda r: r["sampled_composite_crps"], lambda r: r["integrated_composite_crps"],
            )):
                event[key] = math.fsum(getter(r) for r in selected) / 2 if complete else None
            events.append(event)
        complete = len(events) == 4 and all(e["status"] == "EVALUABLE" for e in events)
        result[model] = {"status": "EVALUABLE" if complete else "NOT_EVALUABLE", "events": events,
            **{key: math.fsum(e[key] for e in events) / 4 if complete else None for key in fields}}
    return result


def construct(full, config, guard=lambda: None):
    require(config["issue_time_s"] == "1270" and config["onset_s"] == "1200"
            and config["earliest_first_restoration_s"] == "1380", "fixed early causal domain changed")
    require(config["future_times_s"] == ["2250", "2450", "2650"], "future targets changed")
    require(config["restoration_law"]["first_delay_s"] == ["180", "1200"]
            and config["restoration_law"]["second_delay_s"] == ["120", "900"], "restoration law changed")
    require(full["source_commit"] == config["origin"]["source_commit"], "wrong completed source")
    candidates = full["candidates"]
    require(len(candidates) == config["origin"]["prior_particle_count"] == 32, "initial proposal count changed")
    ids = [c["candidate_id"] for c in candidates]
    q_values = [1 - Q(c["parameters"]["a0"]) for c in candidates]
    require(all(Q(c["parameters"]["t1_s"]) >= Q("1380") for c in candidates),
            "a proposal can restore before the early issue")
    selected = [r for r in full["results"] if r["issue_time_s"] == "1270"]
    order = [(event, design) for event in config["origin"]["development_events"]
             for design in config["observation_designs"]]
    require(len(selected) == 8 and [(r["development_event_id"], r["design_id"]) for r in selected] == order,
            "the eight fixed early panels are incomplete or reordered")
    deltas = [Q(t) - Q(config["onset_s"]) for t in config["future_times_s"]]
    rows = []
    for original in selected:
        guard()
        posterior, panel = original["posterior"], original["observation_panel"]
        require(posterior["candidate_ids"] == ids, "weights do not use the unchanged proposal ordering")
        require(posterior["prior_weights"] == [1 / 32] * 32, "prior weights changed")
        require(all(r["available_at_s"] <= 1270 for r in panel["observations"]), "future observation in early panel")
        truth = original["evaluation_truth"]["recovery"]
        require(len(truth) == 3, "future evaluation truth is incomplete")
        row = {"development_event_id": original["development_event_id"], "issue_time_s": "1270",
               "design_id": original["design_id"], "observation_count": len(panel["observations"]),
               "effective_support": posterior["effective_support"], "unchanged_component_scores": {}}
        for model, score_key, weight_key in (
            ("prior", "prior_score", "prior_weights"),
            ("conditioned", "posterior_score", "posterior_weights"),
        ):
            old_score, weights = original[score_key], posterior[weight_key]
            if weights is None:
                require(old_score is None, "missing support has a fabricated conditioned score")
                row[model] = None
                row["unchanged_component_scores"][model] = None
                continue
            require(len(weights) == 32 and all(math.isfinite(w) and w >= 0 for w in weights)
                    and math.isclose(math.fsum(weights), 1., rel_tol=0., abs_tol=1e-12), "invalid stored weights")
            scores = [recovery_score(q_values, weights, delta, value) for delta, value in zip(deltas, truth)]
            integrated = {"targets": scores, "mean_crps": math.fsum(s["crps"] for s in scores) / 3}
            unchanged = {key: old_score["component_scores"][key]["mean_crps"] for key in ("state", "severity")}
            row["unchanged_component_scores"][model] = unchanged
            row[model] = {"sampled_recovery_score": deepcopy(old_score["component_scores"]["recovery"]),
                          "integrated_recovery_score": integrated,
                          "sampled_composite_crps": old_score["three_component_crps"],
                          "integrated_composite_crps": math.fsum([*unchanged.values(), integrated["mean_crps"]]) / 3}
        rows.append(row)
    guard()
    return {"initial_loss_values": [str(q) for q in q_values], "rows": rows,
            "aggregation": aggregate(rows, config), "all_requested_checks_passed": True,
            "analytic_law": "IDEAL_CONTINUOUS_RESTORATION_CONDITIONAL_ON_STORED_INITIAL_PROPOSALS",
            "origin_law": "U53_NUMERICAL_GRID_APPROXIMATION_NOT_IDENTICAL_FINITE_GRID_IDENTITY"}


def read_origin(origin, config):
    require(origin.resolve() == Path(config["origin"]["run_dir"]).resolve(), "wrong original directory")
    names = ("measurement-results/measurement-readout.json", "measurement-results/measurement-summary.json",
             "host-completion.json", "independent-analysis/independent-summary.json")
    require(sum((origin / n).stat().st_size for n in names) <= config["budget"]["maximum_source_bytes"],
            "source exceeds the fixed read budget")
    full, summary, host, independent = [json.loads((origin / n).read_text(encoding="utf-8")) for n in names]
    require(full["source_commit"] == summary["source_commit"] == independent["source_commit"]
            == host["source"]["commit"] == config["origin"]["source_commit"], "original source receipt mismatch")
    require(host["status"] == "COMPLETED" and host["actual_child_exit_code"] == 0
            and host["actual_independent_exit_code"] == 0 and host["all_requested_checks_passed"] is True
            and summary["all_requested_checks_passed"] is True and independent["all_requested_checks_passed"] is True,
            "original evidence was not actually completed")
    return full


def run(args):
    require(platform.system() == "Linux" and args.server_execution_ack == ACK
            and os.environ.get("T1_REFERENCE_ALLOCATION_ID") == args.allocation_id,
            "actual development integration requires its current server allocation")
    import resource
    import signal
    args.output_dir.mkdir(parents=True, exist_ok=False)
    config = json.loads(args.config.read_text(encoding="utf-8"))
    budget = config["budget"]
    require(budget["maximum_wall_seconds_construction_total"] == 60
            and budget["maximum_peak_rss_mib"] == 512 and budget["threads"] == 1
            and budget["maximum_new_continuous_solutions"] == budget["maximum_new_ctm_solutions"] == 0,
            "bounded integration budget changed")
    started, readout, error = monotonic(), {}, None
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    def guard(_signum=None, _frame=None):
        require(monotonic() - started <= 60 and peak() <= 512 * 1024, "integration exceeded 60 s or 512 MiB")
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    try:
        readout = construct(read_origin(args.origin_run_dir, config), config, guard)
        guard()
    except Exception as exc:
        error = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    complete = error is None and readout.get("all_requested_checks_passed") is True
    metadata = {"scope": config["scope"], "source_commit": args.source_commit,
        "environment": environment(args.allocation_id), "error": error,
        "all_requested_checks_passed": complete, "elapsed_seconds": monotonic() - started,
        "peak_rss_mib": peak() / 1024, "new_exact_solution_count": 0, "new_ctm_solution_count": 0,
        "scientific_status": "DEVELOPMENT_INTEGRATION_PENDING_INDEPENDENT_READOUT" if complete else "PARTIAL",
        "formal_rplus_result_changed": False, "rw2700_enabled": False, "gp3_pinn_or_real_validation": False}
    write_new(args.output_dir / "recovery-readout.json", {**readout, **metadata})
    write_new(args.output_dir / "recovery-summary.json", {**metadata, "panel_count": len(readout.get("rows", [])),
        "rows": readout.get("rows", []), "aggregation": readout.get("aggregation")})
    (args.output_dir / "run.log").write_text(json.dumps({"complete": complete, "error": error}) + "\n", encoding="utf-8")
    print(json.dumps({"all_requested_checks_passed": complete, "panel_count": len(readout.get("rows", [])), "error": error}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("config", "origin-run-dir", "output-dir"):
        parser.add_argument("--" + key, type=Path, required=True)
    for key in ("source-commit", "allocation-id", "server-execution-ack"):
        parser.add_argument("--" + key, required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())

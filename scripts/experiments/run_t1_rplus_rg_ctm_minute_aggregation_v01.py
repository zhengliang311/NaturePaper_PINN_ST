"""RG-only replay of CTM minute-count aggregation; no assimilation or RW traffic.

The frozen CTM observation path differences cumulative sums at minute boundaries.
This study evolves each already-consumed RG CTM reference once, then also sums
the same 240 step masses inside each minute.  Archived RG counts must be
reproduced exactly before either change in prior coverage is interpreted.
"""

from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
DIAGNOSTIC_RUNNER = (
    ROOT / "scripts/experiments/run_t1_rplus_rg_cross_generator_diagnostic_v01.py"
)
DIAGNOSTIC_SUMMARY = (
    ROOT / "artifacts/remote_evidence/t1_rplus_rgdiag_8d9dff6_gpu2_r1/run-summary.json"
)
ACK = "ACK_SERVER_ONLY_T1_RPLUS_RG_CTM_MINUTE_AGGREGATION_V01"
EXPERIMENT_ID = "T1-RPLUS-RG-CTM-MINUTE-AGGREGATION-v0.1"


def _load_module(name: str, path: Path) -> ModuleType:
    specification = importlib.util.spec_from_file_location(name, path)
    if specification is None or specification.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(specification)
    sys.modules[specification.name] = module
    specification.loader.exec_module(module)
    return module


DIAG = _load_module("t1_rplus_ctm_aggregation_diagnostic_v01", DIAGNOSTIC_RUNNER)
RPLUS = DIAG.RPLUS
MECHANISM_RUNNER = RPLUS.BASE.DOWNSTREAM_RUNNER.PARENT_RUNNER
PHYSICS_RUNNER = MECHANISM_RUNNER.PHYSICAL_RUNNER


def _evidence() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    config = json.loads(DIAG.DEFAULT_CONFIG.read_text(encoding="utf-8"))
    validated = DIAG._validate_contract(copy.deepcopy(config))
    prior = json.loads(DIAGNOSTIC_SUMMARY.read_text(encoding="utf-8"))
    if (
        prior.get("status") != DIAG.COMPLETED_STATUS
        or prior.get("accounting", {}).get("ctm_reference_run_count") != 10
        or prior.get("claim_boundary", {}).get("rw_validation_remains_unseen") is not True
        or prior.get("decision_diagnostic", {}).get("rw_profiles_consumed") is not False
        or set(prior.get("mechanisms", {})) != set(RPLUS.MECHANISMS)
        or len(validated["references"]) != 10
    ):
        raise ValueError("the completed RG diagnostic evidence differs")
    return config, validated, prior


def contract_preflight() -> dict[str, Any]:
    _, validated, _ = _evidence()
    return {
        "status": "ZERO_TRAFFIC_RG_CTM_AGGREGATION_PREFLIGHT_PASSED",
        "rg_reference_count": len(validated["references"]),
        "ctm_run_cap": 10,
        "ltm_run_count": 0,
        "rw_run_count": 0,
        "traffic_evolution_performed": False,
    }


def aggregate_minute_counts(
    sink_step_mass: np.ndarray,
    diverge_step_mass: np.ndarray,
    *,
    start_step: int,
    end_step: int,
    steps_per_minute: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Apply both observation arithmetic paths to one identical CTM history."""

    sink = np.asarray(sink_step_mass, dtype=np.float64)
    diverge = np.asarray(diverge_step_mass, dtype=np.float64)
    if (
        sink.ndim != 2
        or sink.shape[1] != 2
        or diverge.shape != sink.shape
        or not np.all(np.isfinite(sink))
        or not np.all(np.isfinite(diverge))
        or not 0 <= start_step < end_step <= sink.shape[0]
        or steps_per_minute <= 0
        or (end_step - start_step) % steps_per_minute != 0
    ):
        raise ValueError("CTM step history or minute bounds differ")
    boundaries = np.arange(start_step, end_step + 1, steps_per_minute)
    old_sink = PHYSICS_RUNNER._cumulative_rows(sink)
    old_diverge = PHYSICS_RUNNER._cumulative_rows(diverge)
    old = np.diff(
        np.column_stack(
            (old_sink[boundaries, 0], old_sink[boundaries, 1],
             old_diverge[boundaries, 0])
        ),
        axis=0,
    )
    local_steps = np.column_stack(
        (sink[start_step:end_step, 0], sink[start_step:end_step, 1],
         diverge[start_step:end_step, 0])
    )
    local = local_steps.reshape(-1, steps_per_minute, 3).sum(
        axis=1, dtype=np.float64
    )
    return old, local


def _archived_arrays(
    diagnostic: dict[str, Any], mechanism: str, profile_id: str,
    sensor_order: list[str],
) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    values = np.full((40, 3), np.nan, dtype=np.float64)
    quantiles = {
        name: np.full((40, 3), np.nan, dtype=np.float64)
        for name in ("q05", "q10", "q90", "q95")
    }
    sensors = {name: index for index, name in enumerate(sensor_order)}
    for row in diagnostic["mechanisms"][mechanism]["coordinate_diagnostics"]:
        time_index = (int(row["interval_end_seconds"]) - 1260) // 60
        sensor_index = sensors[row["sensor"]]
        truth = next(
            item for item in row["development_truths"]
            if item["profile_id"] == profile_id
        )
        values[time_index, sensor_index] = float(truth["ctm_vehicles"])
        for name in quantiles:
            quantiles[name][time_index, sensor_index] = float(
                row[f"prior_{name}_vehicles"]
            )
    if not np.all(np.isfinite(values)) or any(
        not np.all(np.isfinite(array)) for array in quantiles.values()
    ):
        raise ValueError("the archived RG coordinate table is incomplete")
    return values, quantiles


def _ctm_histories(
    reference: dict[str, Any], reference_context: dict[str, Any]
) -> tuple[np.ndarray, np.ndarray]:
    """Run exactly the frozen mechanism-specific CTM model once."""

    parent = reference_context["ctm_parent_config"]
    ctm_config = copy.deepcopy(reference_context["base_config"])
    duration = int(parent["simulation"]["duration_seconds"])
    dt = float(parent["simulation"]["time_step_seconds"])
    ctm_config["simulation"]["duration_seconds"] = duration
    ctm_config["simulation"]["duration_minutes"] = duration / 60.0
    ctm_config["simulation"]["time_step_seconds"] = dt
    cell_width = float(
        parent["generators"]["stage_b_external_references"]["cell_width_m"]
    )
    profile = RPLUS.normalized_profile(reference["truth_normalized"])
    mechanism = reference["truth_mechanism"]
    if mechanism == MECHANISM_RUNNER.MECHANISM_SUPPLY:
        model, links = PHYSICS_RUNNER._build_ctm_model(
            ctm_config, MECHANISM_RUNNER._supply_ctm_arm(parent, profile),
            cell_width,
        )
    elif mechanism == MECHANISM_RUNNER.MECHANISM_DEMAND:
        base_model, links = PHYSICS_RUNNER._build_ctm_model(
            ctm_config,
            {"arm_id": "NO_EVENT", "primary_sink_supply_profile": "constant_one"},
            cell_width,
        )
        capacity = float(
            ctm_config["fundamental_diagram"]["derived_capacity_vehicles_per_s"]
        )
        source_fractions = {
            row["downstream_link_id"]: float(
                row["scheduled_demand_fraction_of_capacity"]
            )
            for row in ctm_config["network"]["external_sources"]
        }

        def source_signal(time_seconds: float, *, fraction: float) -> float:
            return capacity * fraction * MECHANISM_RUNNER.demand_multiplier_interval_mean(
                profile, parent,
                interval_start_seconds=float(time_seconds), interval_seconds=dt,
            )

        model = PHYSICS_RUNNER.SynchronousNetworkCTM(
            links=base_model.links,
            junctions=base_model.junctions,
            dt=base_model.dt,
            source_demands={
                source_id: (
                    lambda time_seconds, fraction=fraction: source_signal(
                        time_seconds, fraction=fraction
                    )
                )
                for source_id, fraction in source_fractions.items()
            },
            sink_supplies=base_model.sink_supplies,
            mass_balance_tolerance=base_model.mass_balance_tolerance,
            require_acyclic=base_model.require_acyclic,
        )
    else:
        raise ValueError("an RG truth mechanism differs")
    initial = {link.link_id: np.zeros(link.n_cells, dtype=np.float64) for link in links}
    result = model.run(initial, steps=int(duration / dt))
    sink = np.column_stack(
        [np.asarray(result.sink_outflows[link_id]) * dt
         for link_id in PHYSICS_RUNNER.SINK_IDS]
    )
    diverge = np.stack(
        [records[PHYSICS_RUNNER.DIVERGE_ID].result.outgoing_flows * dt
         for records in result.node_flow_history]
    )
    return sink, diverge


def _coverage_counts(
    old: np.ndarray, local: np.ndarray, quantiles: dict[str, np.ndarray],
    issue: int, level: float,
) -> dict[str, Any]:
    future = np.arange(1260, 3601, 60) > issue
    low, high = ("q10", "q90") if level == 0.8 else ("q05", "q95")
    lower = quantiles[low][future]
    upper = quantiles[high][future]
    old_covered = (old[future] >= lower) & (old[future] <= upper)
    local_covered = (local[future] >= lower) & (local[future] <= upper)
    old_miss_local_cover = ~old_covered & local_covered
    old_cover_local_miss = old_covered & ~local_covered
    old_excess = np.maximum(lower - old[future], old[future] - upper)
    local_excess = np.maximum(lower - local[future], local[future] - upper)
    return {
        "target_count": int(old_covered.size),
        "old_covered_count": int(np.count_nonzero(old_covered)),
        "local_covered_count": int(np.count_nonzero(local_covered)),
        "old_missed_local_covered_count": int(np.count_nonzero(old_miss_local_cover)),
        "old_covered_local_missed_count": int(np.count_nonzero(old_cover_local_miss)),
        "maximum_old_excess_if_local_covered_vehicles": float(
            np.max(old_excess[old_miss_local_cover])
        ) if np.any(old_miss_local_cover) else 0.0,
        "maximum_local_excess_if_old_covered_vehicles": float(
            np.max(local_excess[old_cover_local_miss])
        ) if np.any(old_cover_local_miss) else 0.0,
    }


def run(output_dir: Path, acknowledgement: str) -> dict[str, Any]:
    config, validated, diagnostic = _evidence()
    if acknowledgement != ACK:
        raise RuntimeError("the RG CTM aggregation server acknowledgement differs")
    DIAG._require_server(config, DIAG.SERVER_EXECUTION_ACK)
    output_dir.mkdir(parents=True, exist_ok=False)
    reference_context = validated["base"]["parent_validated"]["reference_context"]
    sensor_order = list(validated["base_config"]["observation_process"]["sensor_order"])
    rows: list[dict[str, Any]] = []
    status = "RG_CTM_MINUTE_AGGREGATION_COMPLETED"
    with (output_dir / "run.log").open("x", encoding="utf-8") as log:
        log.write(json.dumps({"event": "RUN_STARTED", "experiment_id": EXPERIMENT_ID}) + "\n")
        for reference in validated["references"]:
            mechanism = str(reference["truth_mechanism"])
            profile_id = str(reference["profile"]["profile_id"])
            sink, diverge = _ctm_histories(reference, reference_context)
            old, local = aggregate_minute_counts(
                sink, diverge, start_step=4800, end_step=14400,
                steps_per_minute=240,
            )
            archived, quantiles = _archived_arrays(
                diagnostic, mechanism, profile_id, sensor_order
            )
            if not np.array_equal(old, archived):
                status = "OLD_CTM_OBSERVATION_REPLAY_MISMATCH"
                result = {
                    "status": status,
                    "reference_id": str(reference["reference_id"]),
                    "completed_ctm_run_count": len(rows) + 1,
                    "old_vs_archived_max_abs_vehicles": float(
                        np.max(np.abs(old - archived))
                    ),
                    "new_aggregation_not_interpreted": True,
                    "rw_run_count": 0,
                }
                break
            changes = {
                str(issue): {
                    str(level): _coverage_counts(old, local, quantiles, issue, level)
                    for level in (0.8, 0.9)
                }
                for issue in (2100, 2700)
            }
            rows.append({
                "reference_id": str(reference["reference_id"]),
                "profile_id": profile_id,
                "mechanism": mechanism,
                "local_minus_old_minute_counts_vehicles": (local - old).tolist(),
                "maximum_absolute_minute_count_change_vehicles": float(
                    np.max(np.abs(local - old))
                ),
                "strict_common_prior_coverage": changes,
            })
            log.write(json.dumps({
                "event": "RG_REFERENCE_COMPLETED",
                "reference_id": str(reference["reference_id"]),
            }) + "\n")
            log.flush()
        else:
            aggregate: dict[str, Any] = {}
            for mechanism in RPLUS.MECHANISMS:
                selected = [row for row in rows if row["mechanism"] == mechanism]
                aggregate[mechanism] = {}
                for issue in (2100, 2700):
                    aggregate[mechanism][str(issue)] = {}
                    for level in (0.8, 0.9):
                        key = str(level)
                        count_fields = (
                            "target_count", "old_covered_count", "local_covered_count",
                            "old_missed_local_covered_count",
                            "old_covered_local_missed_count",
                        )
                        margin_fields = (
                            "maximum_old_excess_if_local_covered_vehicles",
                            "maximum_local_excess_if_old_covered_vehicles",
                        )
                        combined = {
                            name: sum(
                                row["strict_common_prior_coverage"][str(issue)][key][name]
                                for row in selected
                            )
                            for name in count_fields
                        }
                        combined.update({
                            name: max(
                                row["strict_common_prior_coverage"][str(issue)][key][name]
                                for row in selected
                            )
                            for name in margin_fields
                        })
                        archived_coverage = diagnostic["mechanisms"][mechanism]["issues"][str(issue)]["prior_predictive_ctm_truth"][key]["empirical_coverage"]
                        if abs(combined["old_covered_count"] / combined["target_count"] - float(archived_coverage)) > 1e-15:
                            raise ValueError("the archived prior coverage does not replay")
                        aggregate[mechanism][str(issue)][key] = combined
            result = {
                "status": status,
                "experiment_id": EXPERIMENT_ID,
                "ctm_run_count": len(rows),
                "ctm_solver_steps": len(rows) * 14400,
                "ctm_cell_updates": len(rows) * 14400 * 400,
                "ltm_run_count": 0,
                "rw_run_count": 0,
                "strict_common_prior_coverage": aggregate,
                "references": rows,
                "claim_boundary": "RG numerical diagnostic only; no posterior or qualification result",
            }
        log.write(json.dumps({"event": "FINAL", "status": status}) + "\n")
    (output_dir / "run-summary.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contract-preflight", action="store_true")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--server-execution-ack", default="")
    args = parser.parse_args()
    if args.contract_preflight:
        print(json.dumps(contract_preflight(), sort_keys=True))
        return 0
    if args.output_dir is None:
        parser.error("--output-dir is required for a server traffic run")
    result = run(args.output_dir, args.server_execution_ack)
    print(json.dumps({"status": result["status"]}, sort_keys=True))
    return 0 if result["status"] == "RG_CTM_MINUTE_AGGREGATION_COMPLETED" else 2


if __name__ == "__main__":
    raise SystemExit(main())

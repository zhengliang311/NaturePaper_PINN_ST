"""Independent numerical posterior reference for two consumed 2100-s RG cases.

The target is the original continuous uniform prior and visible Anscombe-Gaussian
likelihood. Four independently scrambled Sobol batches run exact LTM on a server;
CTM/LTM truths are read only after all importance weights have been computed.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from multiprocessing import get_context
from pathlib import Path
from types import ModuleType
from typing import Any, Callable, Mapping

import numpy as np
from scipy.special import logsumexp
from scipy.stats import qmc


ROOT = Path(__file__).resolve().parents[2]
VISIBLE_PATH = ROOT / "scripts/experiments/diagnose_t1_rplus_rg_visible_observations_v01.py"
ISSUE = 2100
SERVER_ACK = "ACK_SERVER_ONLY_T1_RPLUS_RG_2100_QMC_REFERENCE_V01"
MASTER_SEED = 2026092701
BATCH_EXPONENT = 12
BATCH_SIZE = 1 << BATCH_EXPONENT
BATCHES_PER_REFERENCE = 2
WORKERS = 4
TOTAL_LTM_CAP = 2 * BATCHES_PER_REFERENCE * BATCH_SIZE
PREFIX_SIZES = (1024, 2048, 4096)
QUANTILES = (0.05, 0.10, 0.50, 0.90, 0.95)
WINDOWS = {
    "RG03": (("RECOVERY", 2400, 2760),),
    "RG01": (("EARLY", 2160, 2400), ("LATE", 3180, 3300)),
}


def _load_module(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


VISIBLE = _load_module("t1_rplus_rg_qmc_visible_source_v01", VISIBLE_PATH)
RPLUS = VISIBLE.RPLUS


def preflight(replay_log_path: Path = VISIBLE.REPLAY_LOG) -> dict[str, Any]:
    """Read archived identities and recreate original visible packets; no traffic."""

    admitted = VISIBLE.preflight(replay_log_path)
    config = admitted["config"]
    if (
        len(admitted["selected"]) != 2
        or config["common_prior"]["distribution"]
        != "INDEPENDENT_UNIFORM_ON_NORMALIZED_PARAMETER_CUBE"
        or config["observation_process"]["likelihood_for_all_methods"]
        != "ANSCOMBE_TRANSFORMED_UNIT_VARIANCE_GAUSSIAN"
    ):
        raise ValueError("the original continuous prior or visible likelihood differs")
    for row in admitted["selected"]:
        if row["reference"]["profile"]["profile_id"] not in WINDOWS:
            raise ValueError("the selected future window differs")
        if row["packet"].issue_time_seconds != ISSUE:
            raise ValueError("the visible observation issue differs")
    return {
        **admitted,
        "audit": {
            "status": "ZERO_TRAFFIC_RG_2100_QMC_PREFLIGHT_PASSED",
            "reference_count": 2,
            "issue_time_seconds": ISSUE,
            "batch_count_per_reference": BATCHES_PER_REFERENCE,
            "points_per_batch": BATCH_SIZE,
            "total_ltm_run_cap": TOTAL_LTM_CAP,
            "max_workers": WORKERS,
            "seed_derivation": "SeedSequence([2026092701, reference_ordinal, batch_index])",
            "new_ctm_run_count": 0,
            "rw_run_count": 0,
            "issue_2700_run_count": 0,
        },
    }


def sobol_points(reference_ordinal: int, batch_index: int, *, exponent: int = BATCH_EXPONENT) -> np.ndarray:
    """One independently scrambled, nested three-dimensional uniform batch."""

    seed = np.random.default_rng(
        np.random.SeedSequence([MASTER_SEED, int(reference_ordinal), int(batch_index)])
    )
    return qmc.Sobol(d=3, scramble=True, seed=seed).random_base2(m=int(exponent))


def _weights(log_likelihood: np.ndarray) -> tuple[np.ndarray, dict[str, float]]:
    values = np.asarray(log_likelihood, dtype=np.float64)
    if values.ndim != 1 or values.size == 0 or not np.all(np.isfinite(values)):
        raise ValueError("the numerical-reference likelihood vector is invalid")
    normalizer = float(logsumexp(values))
    weights = np.exp(values - normalizer)
    return weights, {
        "importance_ess": float(1.0 / np.sum(weights * weights)),
        "largest_normalized_weight": float(np.max(weights)),
        "log_mean_likelihood_kernel": normalizer - float(np.log(values.size)),
    }


def weighted_quantiles(values: np.ndarray, weights: np.ndarray) -> np.ndarray:
    """Left-continuous weighted posterior quantiles, column by column."""

    array = np.asarray(values, dtype=np.float64)
    weight = np.asarray(weights, dtype=np.float64)
    if array.ndim != 2 or weight.shape != (array.shape[0],):
        raise ValueError("weighted quantile dimensions differ")
    result = np.empty((len(QUANTILES), array.shape[1]), dtype=np.float64)
    for column in range(array.shape[1]):
        order = np.argsort(array[:, column], kind="stable")
        cumulative = np.cumsum(weight[order])
        indices = np.searchsorted(cumulative, QUANTILES, side="left")
        result[:, column] = array[order[np.minimum(indices, order.size - 1)], column]
    return result


def _window_quantiles(
    predictions: np.ndarray, weights: np.ndarray, profile_id: str
) -> list[dict[str, Any]]:
    ends = RPLUS.interval_end_seconds(1200, 3600, 60)
    rows = []
    for name, first, last in WINDOWS[profile_id]:
        mask = (ends >= first) & (ends <= last)
        selected = predictions[:, mask, :]
        quantiles = weighted_quantiles(selected.reshape(selected.shape[0], -1), weights)
        rows.append({
            "window": name,
            "first_interval_end_seconds": first,
            "last_interval_end_seconds": last,
            "quantiles_vehicles": quantiles.reshape(len(QUANTILES), mask.sum(), 3).tolist(),
        })
    return rows


def summarize_batch(
    parameters: np.ndarray,
    predictions: np.ndarray,
    log_likelihood: np.ndarray,
    profile_id: str,
    *,
    prefix_sizes: tuple[int, ...] = PREFIX_SIZES,
) -> dict[str, Any]:
    """Summarize likelihood-weighted LTM outputs without receiving any truth."""

    n = len(parameters)
    if predictions.shape != (n, 40, 3) or log_likelihood.shape != (n,):
        raise ValueError("numerical-reference sample dimensions differ")
    if not prefix_sizes or prefix_sizes[-1] != n:
        raise ValueError("the nested prefix schedule does not end at the batch size")
    prefixes = []
    for size in prefix_sizes:
        weights, diagnostics = _weights(log_likelihood[:size])
        prefixes.append({
            "point_count": size,
            **diagnostics,
            "parameter_quantiles_normalized": weighted_quantiles(parameters[:size], weights).tolist(),
            "windows": _window_quantiles(predictions[:size], weights, profile_id),
        })
    final = prefixes[-1]
    drift = []
    for earlier in prefixes[:-1]:
        drift.append({
            "from_point_count": earlier["point_count"],
            "parameter_quantile_max_abs_shift_normalized": float(np.max(np.abs(
                np.asarray(earlier["parameter_quantiles_normalized"])
                - np.asarray(final["parameter_quantiles_normalized"])
            ))),
            "window_quantile_max_abs_shift_vehicles": {
                row["window"]: float(np.max(np.abs(
                    np.asarray(row["quantiles_vehicles"])
                    - np.asarray(final["windows"][index]["quantiles_vehicles"])
                )))
                for index, row in enumerate(earlier["windows"])
            },
        })
    return {"prefixes": prefixes, "nested_prefix_drift": drift}


def evaluate_batch(
    reference_ordinal: int,
    batch_index: int,
    profile_id: str,
    packet: Any,
    evaluator: Callable[[np.ndarray], Any],
    *,
    exponent: int = BATCH_EXPONENT,
    prefix_sizes: tuple[int, ...] = PREFIX_SIZES,
    progress_sink: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute one reference/batch using only pre-2100 observations and LTM."""

    # The original forward-call interface evaluates normalized coordinates to
    # 12 decimal places, including in the R+ methods being compared.
    parameters = np.round(sobol_points(reference_ordinal, batch_index, exponent=exponent), 12)
    calls = RPLUS.ForwardCallBudget(
        evaluator, total_cap=len(parameters), phase_caps={"QMC_REFERENCE": len(parameters)},
        summary_sink=progress_sink,
    )
    try:
        predictions = RPLUS._evaluate_parameter_batch(calls, parameters, phase="QMC_REFERENCE")
    except Exception:
        if progress_sink is not None:
            progress_sink.clear()
            progress_sink.update(calls.summary())
        raise
    budget = calls.summary()
    if budget["solver_attempt_count"] != len(parameters) or budget["cache_hit_count"] != 0:
        raise ValueError("the independent QMC batch did not use one LTM solve per point")
    log_likelihood = RPLUS._packet_log_likelihoods(predictions, packet)
    summary = summarize_batch(
        parameters, predictions, log_likelihood, profile_id, prefix_sizes=prefix_sizes
    )
    return {
        "parameters": parameters,
        "predictions": predictions,
        "log_likelihood": log_likelihood,
        "budget": budget,
        "summary": summary,
    }


def _server_batch(task: Mapping[str, Any]) -> dict[str, Any]:
    config = task["config"]
    progress: dict[str, Any] = {}
    try:
        physics = RPLUS.ServerPhysicsAdapter(
            config, server_execution_ack=config["execution_policy"]["required_server_acknowledgement"]
        )
        packet = RPLUS.AssimilationPacket(**task["packet"])
        result = evaluate_batch(
            task["reference_ordinal"], task["batch_index"], task["profile_id"], packet,
            physics.conditioned_ltm_evaluator(task["mechanism"]), progress_sink=progress,
        )
        output = Path(task["full_output"])
        np.savez_compressed(
            output,
            parameters=result["parameters"],
            interval_counts=result["predictions"],
            visible_log_likelihood=result["log_likelihood"],
        )
    except Exception as exc:
        return {
            "ok": False,
            "reference_id": task["reference_id"],
            "batch_index": task["batch_index"],
            "error_type": type(exc).__name__,
            "error": str(exc),
            "partial_forward_accounting": progress,
        }
    return {
        "ok": True,
        "reference_id": task["reference_id"],
        "profile_id": task["profile_id"],
        "mechanism": task["mechanism"],
        "reference_ordinal": task["reference_ordinal"],
        "batch_index": task["batch_index"],
        "full_server_artifact": output.name,
        "ltm_run_count": result["budget"]["solver_attempt_count"],
        "forward_accounting": result["budget"],
        **result["summary"],
    }


def _truth_comparison(window: Mapping[str, Any], truth: np.ndarray) -> dict[str, Any]:
    quantiles = np.asarray(window["quantiles_vehicles"], dtype=np.float64)
    results = {}
    for level, lower_index, upper_index in (("0.8", 1, 3), ("0.9", 0, 4)):
        outside = np.maximum(np.maximum(quantiles[lower_index] - truth, truth - quantiles[upper_index]), 0.0)
        results[level] = {
            "covered_target_count": int(np.count_nonzero(outside == 0.0)),
            "target_count": int(outside.size),
            "largest_outside_distance_vehicles": float(np.max(outside)),
        }
    return results


def _compare_after_weighting(batches: list[dict[str, Any]], admitted: Mapping[str, Any]) -> None:
    by_id = {row["reference"]["reference_id"]: row for row in admitted["selected"]}
    ends = RPLUS.interval_end_seconds(1200, 3600, 60)
    for batch in batches:
        truth_row = by_id[batch["reference_id"]]
        for window in batch["prefixes"][-1]["windows"]:
            mask = (ends >= window["first_interval_end_seconds"]) & (ends <= window["last_interval_end_seconds"])
            window["truth_comparison_after_weighting"] = {
                "ctm": _truth_comparison(window, truth_row["ctm"][mask, :]),
                "same_coordinate_ltm": _truth_comparison(window, truth_row["ltm"][mask, :]),
            }


def run_study(admitted: Mapping[str, Any], output_dir: Path) -> dict[str, Any]:
    """Run exactly four server processes; each owns one 4096-point batch."""

    config = admitted["config"]
    tasks = []
    for row in admitted["selected"]:
        reference = row["reference"]
        for batch_index in range(BATCHES_PER_REFERENCE):
            tasks.append({
                "config": config,
                "reference_id": reference["reference_id"],
                "reference_ordinal": int(reference["reference_ordinal"]),
                "profile_id": reference["profile"]["profile_id"],
                "mechanism": reference["truth_mechanism"],
                "packet": {
                    "candidate_mechanism": row["packet"].candidate_mechanism,
                    "issue_time_seconds": row["packet"].issue_time_seconds,
                    "flat_indices": row["packet"].flat_indices,
                    "transformed_counts": row["packet"].transformed_counts,
                },
                "batch_index": batch_index,
                "full_output": str(output_dir / f"{reference['profile']['profile_id']}-batch-{batch_index}.npz"),
            })
    if len(tasks) != WORKERS or len(tasks) * BATCH_SIZE != TOTAL_LTM_CAP:
        raise ValueError("the fixed four-batch LTM cap differs")
    completed = {}
    with ProcessPoolExecutor(max_workers=WORKERS, mp_context=get_context("fork")) as pool:
        futures = {pool.submit(_server_batch, task): index for index, task in enumerate(tasks)}
        for future in as_completed(futures):
            index = futures[future]
            completed[index] = future.result()
            event = "QMC_BATCH_COMPLETED" if completed[index]["ok"] else "QMC_BATCH_FAILED"
            print(f"{event} {tasks[index]['reference_id']} {tasks[index]['batch_index']}", flush=True)
    batches = [completed[index] for index in range(len(tasks))]
    failures = [batch for batch in batches if not batch["ok"]]
    if failures:
        with (output_dir / "failure.json").open("x", encoding="utf-8") as handle:
            json.dump({"failed_batches": failures}, handle, sort_keys=True, separators=(",", ":"))
        raise RuntimeError("a numerical-reference LTM batch failed; see failure.json")
    if sum(batch["ltm_run_count"] for batch in batches) != TOTAL_LTM_CAP:
        raise ValueError("the QMC total LTM solver count differs")
    _compare_after_weighting(batches, admitted)
    batch_spread = []
    for offset in (0, 2):
        first, second = batches[offset:offset + 2]
        first_final, second_final = first["prefixes"][-1], second["prefixes"][-1]
        batch_spread.append({
            "reference_id": first["reference_id"],
            "parameter_quantile_max_abs_difference_normalized": float(np.max(np.abs(
                np.asarray(first_final["parameter_quantiles_normalized"])
                - np.asarray(second_final["parameter_quantiles_normalized"])
            ))),
            "window_quantile_max_abs_difference_vehicles": {
                row["window"]: float(np.max(np.abs(
                    np.asarray(row["quantiles_vehicles"])
                    - np.asarray(second_final["windows"][index]["quantiles_vehicles"])
                )))
                for index, row in enumerate(first_final["windows"])
            },
        })
    return {
        "status": "RG_2100_CONTINUOUS_PRIOR_QMC_NUMERICAL_REFERENCE_COMPLETED",
        "role": "POST_CONSUMPTION_NUMERICAL_DIAGNOSTIC_NOT_FORMAL_RESCORING",
        "issue_time_seconds": ISSUE,
        "prior": "INDEPENDENT_UNIFORM_ON_NORMALIZED_PARAMETER_CUBE",
        "likelihood": "ANSCOMBE_TRANSFORMED_UNIT_VARIANCE_GAUSSIAN_VISIBLE_2100_ONLY",
        "quantile_definition": "LEFT_CONTINUOUS_WEIGHTED_INVERSE_CDF",
        "quantile_probabilities": list(QUANTILES),
        "seed_derivation": "SeedSequence([2026092701, reference_ordinal, batch_index])",
        "reference_count": 2,
        "batch_count": len(batches),
        "total_ltm_run_count": len(batches) * BATCH_SIZE,
        "total_ltm_run_cap": TOTAL_LTM_CAP,
        "new_ctm_run_count": 0,
        "rw_run_count": 0,
        "issue_2700_run_count": 0,
        "max_workers": WORKERS,
        "batches": batches,
        "independent_batch_spread": batch_spread,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--replay-log", type=Path, default=VISIBLE.REPLAY_LOG)
    parser.add_argument("--server-ack", default="")
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args(argv)
    admitted = preflight(args.replay_log)
    if args.preflight:
        print(json.dumps(admitted["audit"], sort_keys=True))
        return 0
    if args.output_dir is None:
        parser.error("--output-dir is required")
    if args.server_ack != SERVER_ACK:
        raise RuntimeError("the exact QMC server acknowledgement is required")
    RPLUS._require_server_execution(
        admitted["config"], admitted["config"]["execution_policy"]["required_server_acknowledgement"]
    )
    args.output_dir.mkdir(parents=True, exist_ok=False)
    result = run_study(admitted, args.output_dir)
    with (args.output_dir / "summary.json").open("x", encoding="utf-8") as handle:
        json.dump(result, handle, sort_keys=True, separators=(",", ":"))
    print(json.dumps({key: result[key] for key in (
        "status", "reference_count", "batch_count", "total_ltm_run_count"
    )}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

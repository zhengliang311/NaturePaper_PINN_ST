"""Reweight the four archived RG QMC batches under the exact Poisson likelihood.

No traffic model is evaluated. This is a result-after sensitivity diagnostic for
two consumed development references, not a new formal R+ score.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path
import sys
from types import ModuleType
from typing import Any, Mapping

import numpy as np
from scipy.special import gammaln, logsumexp, xlogy


ROOT = Path(__file__).resolve().parents[2]
QMC_PATH = ROOT / "scripts/experiments/reference_t1_rplus_rg_2100_qmc_v01.py"
SERVER_ACK = "ACK_SERVER_ONLY_T1_RPLUS_RG_2100_QMC_POISSON_REWEIGHT_V01"


def _load_module(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


QMC = _load_module("t1_rplus_rg_poisson_qmc_source_v01", QMC_PATH)
RPLUS = QMC.RPLUS


def visible_integer_counts(packet: Any) -> np.ndarray:
    """Invert the archived regenerated 2100-s Anscombe packet exactly."""
    transformed = np.asarray(packet.transformed_counts, dtype=np.float64)
    raw = (transformed / 2.0) ** 2 - 3.0 / 8.0
    counts = np.rint(raw)
    if (
        transformed.ndim != 1 or not np.all(np.isfinite(transformed))
        or np.any(counts < 0) or np.any(np.abs(raw - counts) > 1e-8)
        or not np.allclose(
            RPLUS.anscombe_transform(counts), transformed, rtol=0.0, atol=1e-12
        )
    ):
        raise ValueError("the visible packet does not invert to integer Poisson counts")
    return counts.astype(np.int64)


def exact_poisson_log_likelihood(
    interval_counts: np.ndarray, flat_indices: np.ndarray, observed_counts: np.ndarray,
) -> np.ndarray:
    predictions = np.asarray(interval_counts, dtype=np.float64)
    indices = np.asarray(flat_indices, dtype=np.int64)
    observed = np.asarray(observed_counts, dtype=np.int64)
    if (
        predictions.ndim != 3 or predictions.shape[1:] != (40, 3)
        or not np.all(np.isfinite(predictions)) or np.any(predictions < 0)
        or indices.ndim != 1 or observed.shape != indices.shape
        or np.any(indices < 0) or np.any(indices >= 120)
        or np.any(observed < 0)
    ):
        raise ValueError("Poisson QMC predictions or visible slots are invalid")
    rates = predictions.reshape(predictions.shape[0], 120)[:, indices]
    # xlogy(0, 0) = 0; positive observed count with zero rate gives -inf.
    return np.sum(
        xlogy(observed[None, :], rates) - rates - gammaln(observed[None, :] + 1),
        axis=1,
    )


def normalized_poisson_weights(log_likelihood: np.ndarray) -> tuple[np.ndarray, dict[str, float]]:
    values = np.asarray(log_likelihood, dtype=np.float64)
    if values.ndim != 1 or values.size == 0 or np.any(np.isnan(values) | np.isposinf(values)):
        raise ValueError("Poisson QMC log likelihood vector is invalid")
    normalizer = float(logsumexp(values))
    if not np.isfinite(normalizer):
        raise ValueError("all Poisson QMC points have zero likelihood")
    weights = np.exp(values - normalizer)
    return weights, {
        "importance_ess": float(1.0 / np.sum(weights * weights)),
        "largest_normalized_weight": float(np.max(weights)),
    }


def _prefix_summaries(
    parameters: np.ndarray, predictions: np.ndarray, poisson_log_likelihood: np.ndarray,
    profile_id: str, *, prefix_sizes: tuple[int, ...] = QMC.PREFIX_SIZES,
) -> list[dict[str, Any]]:
    prefixes = []
    if prefix_sizes[-1] != len(parameters):
        raise ValueError("Poisson QMC prefix schedule differs from saved batch")
    for size in prefix_sizes:
        weights, diagnostics = normalized_poisson_weights(poisson_log_likelihood[:size])
        prefixes.append({
            "point_count": size,
            **diagnostics,
            "parameter_quantiles_normalized": QMC.weighted_quantiles(
                parameters[:size], weights
            ).tolist(),
            "windows": QMC._window_quantiles(predictions[:size], weights, profile_id),
        })
    return prefixes


def _assert_saved_anscombe_summary(
    parameters: np.ndarray, predictions: np.ndarray, saved_log_likelihood: np.ndarray,
    packet: Any, saved_batch: Mapping[str, Any],
) -> None:
    recomputed = RPLUS._packet_log_likelihoods(predictions, packet)
    if not np.allclose(recomputed, saved_log_likelihood, rtol=0.0, atol=1e-10):
        raise ValueError("saved QMC visible likelihood differs from original packet")
    weights, _ = QMC._weights(saved_log_likelihood)
    final = saved_batch["prefixes"][-1]
    parameter_quantiles = QMC.weighted_quantiles(parameters, weights)
    if not np.allclose(
        parameter_quantiles, final["parameter_quantiles_normalized"], rtol=0.0, atol=1e-10
    ):
        raise ValueError("saved QMC parameter summary differs from its sample file")
    windows = QMC._window_quantiles(predictions, weights, saved_batch["profile_id"])
    for computed, archived in zip(windows, final["windows"], strict=True):
        if computed["window"] != archived["window"] or not np.allclose(
            computed["quantiles_vehicles"], archived["quantiles_vehicles"],
            rtol=0.0, atol=1e-10,
        ):
            raise ValueError("saved QMC future-window summary differs from its sample file")


def preflight(qmc_dir: Path, replay_log: Path) -> dict[str, Any]:
    admitted = QMC.preflight(replay_log)
    summary = json.loads((qmc_dir / "summary.json").read_text(encoding="utf-8"))
    batches = summary["batches"]
    expected_names = [f"{profile}-batch-{batch}.npz" for profile in QMC.WINDOWS for batch in (0, 1)]
    if (
        summary["status"] != "RG_2100_CONTINUOUS_PRIOR_QMC_NUMERICAL_REFERENCE_COMPLETED"
        or summary["issue_time_seconds"] != QMC.ISSUE
        or summary["likelihood"] != "ANSCOMBE_TRANSFORMED_UNIT_VARIANCE_GAUSSIAN_VISIBLE_2100_ONLY"
        or summary["total_ltm_run_count"] != QMC.TOTAL_LTM_CAP
        or len(batches) != 4
        or [row["full_server_artifact"] for row in batches] != expected_names
    ):
        raise ValueError("the four archived RG QMC batches differ from the fixed study")
    return {**admitted, "qmc_summary": summary}


def analyze_saved_batch(
    archive_path: Path, saved_batch: Mapping[str, Any], packet: Any,
    observed_counts: np.ndarray,
) -> dict[str, Any]:
    with np.load(archive_path, allow_pickle=False) as archive:
        if set(archive.files) != {"parameters", "interval_counts", "visible_log_likelihood"}:
            raise ValueError("saved QMC archive has different arrays")
        parameters = np.asarray(archive["parameters"], dtype=np.float64)
        predictions = np.asarray(archive["interval_counts"], dtype=np.float64)
        saved_likelihood = np.asarray(archive["visible_log_likelihood"], dtype=np.float64)
    if (
        parameters.shape != (QMC.BATCH_SIZE, 3)
        or predictions.shape != (QMC.BATCH_SIZE, 40, 3)
        or saved_likelihood.shape != (QMC.BATCH_SIZE,)
    ):
        raise ValueError("saved QMC array dimensions differ")
    _assert_saved_anscombe_summary(
        parameters, predictions, saved_likelihood, packet, saved_batch
    )
    poisson_log_likelihood = exact_poisson_log_likelihood(
        predictions, np.asarray(packet.flat_indices), observed_counts
    )
    anscombe_weights, _ = QMC._weights(saved_likelihood)
    poisson_weights, _ = normalized_poisson_weights(poisson_log_likelihood)
    prefixes = _prefix_summaries(
        parameters, predictions, poisson_log_likelihood, saved_batch["profile_id"]
    )
    anscombe_final = saved_batch["prefixes"][-1]
    poisson_final = prefixes[-1]
    return {
        "reference_id": saved_batch["reference_id"],
        "profile_id": saved_batch["profile_id"],
        "batch_index": saved_batch["batch_index"],
        "visible_observation_count": len(observed_counts),
        "normalized_weight_total_variation": float(
            0.5 * np.sum(np.abs(poisson_weights - anscombe_weights))
        ),
        "anscombe_final": {
            "importance_ess": anscombe_final["importance_ess"],
            "largest_normalized_weight": anscombe_final["largest_normalized_weight"],
            "parameter_quantiles_normalized": anscombe_final["parameter_quantiles_normalized"],
            "windows": anscombe_final["windows"],
        },
        "poisson_prefixes": prefixes,
        "poisson_minus_anscombe_parameter_quantile_max_abs_normalized": float(
            np.max(np.abs(
                np.asarray(poisson_final["parameter_quantiles_normalized"])
                - np.asarray(anscombe_final["parameter_quantiles_normalized"])
            ))
        ),
        "poisson_minus_anscombe_window_quantile_max_abs_vehicles": {
            window["window"]: float(np.max(np.abs(
                np.asarray(window["quantiles_vehicles"])
                - np.asarray(anscombe_final["windows"][index]["quantiles_vehicles"])
            )))
            for index, window in enumerate(poisson_final["windows"])
        },
    }


def run_study(admitted: Mapping[str, Any], qmc_dir: Path) -> dict[str, Any]:
    by_reference = {
        row["reference"]["reference_id"]: row for row in admitted["selected"]
    }
    integer_counts = {
        ref_id: visible_integer_counts(row["packet"])
        for ref_id, row in by_reference.items()
    }
    batches = []
    for saved in admitted["qmc_summary"]["batches"]:
        row = by_reference[saved["reference_id"]]
        if row["reference"]["profile"]["profile_id"] != saved["profile_id"]:
            raise ValueError("QMC summary reference and visible packet differ")
        batches.append(analyze_saved_batch(
            qmc_dir / saved["full_server_artifact"], saved, row["packet"],
            integer_counts[saved["reference_id"]],
        ))
    # Future CTM and same-coordinate LTM counts enter only after both likelihoods
    # have produced their weighted distributions and all four batches are fixed.
    ends = RPLUS.interval_end_seconds(1200, 3600, 60)
    for batch in batches:
        row = by_reference[batch["reference_id"]]
        for window in batch["poisson_prefixes"][-1]["windows"]:
            mask = (ends >= window["first_interval_end_seconds"]) & (
                ends <= window["last_interval_end_seconds"]
            )
            window["truth_comparison_after_weighting"] = {
                "ctm": QMC._truth_comparison(window, row["ctm"][mask, :]),
                "same_coordinate_ltm": QMC._truth_comparison(window, row["ltm"][mask, :]),
            }
    spread = []
    for first, second in (batches[:2], batches[2:]):
        left = first["poisson_prefixes"][-1]
        right = second["poisson_prefixes"][-1]
        spread.append({
            "reference_id": first["reference_id"],
            "parameter_quantile_max_abs_difference_normalized": float(np.max(np.abs(
                np.asarray(left["parameter_quantiles_normalized"])
                - np.asarray(right["parameter_quantiles_normalized"])
            ))),
            "window_quantile_max_abs_difference_vehicles": {
                window["window"]: float(np.max(np.abs(
                    np.asarray(window["quantiles_vehicles"])
                    - np.asarray(right["windows"][index]["quantiles_vehicles"])
                )))
                for index, window in enumerate(left["windows"])
            },
        })
    return {
        "status": "RG_2100_QMC_POISSON_REWEIGHT_COMPLETED",
        "role": "POST_CONSUMPTION_LIKELIHOOD_SENSITIVITY_NOT_FORMAL_RESCORING",
        "issue_time_seconds": QMC.ISSUE,
        "observation_likelihoods": ["ANSCOMBE_UNIT_VARIANCE_GAUSSIAN", "EXACT_POISSON"],
        "prior": "INDEPENDENT_UNIFORM_ON_NORMALIZED_PARAMETER_CUBE",
        "quantile_definition": "LEFT_CONTINUOUS_WEIGHTED_INVERSE_CDF",
        "quantile_probabilities": list(QMC.QUANTILES),
        "reference_count": 2,
        "batch_count": 4,
        "reused_ltm_prediction_count": QMC.TOTAL_LTM_CAP,
        "new_ltm_run_count": 0,
        "new_ctm_run_count": 0,
        "rw_run_count": 0,
        "issue_2700_run_count": 0,
        "batches": batches,
        "poisson_independent_batch_spread": spread,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qmc-dir", required=True, type=Path)
    parser.add_argument("--replay-log", type=Path, default=QMC.VISIBLE.REPLAY_LOG)
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--server-ack", default="")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    admitted = preflight(args.qmc_dir, args.replay_log)
    if args.preflight:
        print(json.dumps({
            "status": "ZERO_TRAFFIC_POISSON_QMC_PREFLIGHT_PASSED",
            "reference_count": 2,
            "batch_count": 4,
            "new_traffic_runs": 0,
        }, sort_keys=True))
        return 0
    if args.output is None:
        parser.error("--output is required")
    if args.server_ack != SERVER_ACK or os.name != "posix":
        raise RuntimeError("Poisson QMC reweighting is server-only")
    result = run_study(admitted, args.qmc_dir)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, sort_keys=True, separators=(",", ":"))
    print(json.dumps({key: result[key] for key in (
        "status", "batch_count", "new_ltm_run_count", "new_ctm_run_count"
    )}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Replay only the frozen 2100-s ES-MDA/SMC posterior for two consumed RG cases.

The diagnostic uses archived CTM observations, recomputes the shared LTM prior,
and retains only compact support summaries. It does not run CTM, 2700-s inference,
RW, 4D-Var, or a revised qualification score.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Mapping, Sequence

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
VISIBLE_PATH = ROOT / "scripts/experiments/diagnose_t1_rplus_rg_visible_observations_v01.py"
SERVER_ACK = "ACK_SERVER_ONLY_T1_RPLUS_RG_POSTERIOR_SUPPORT_2100_V01"
ISSUE = 2100
PRIOR_LTM_CAP = 1024
METHOD_REQUEST_CAP = 2048
TOTAL_LTM_RUN_CAP = 9216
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


VISIBLE = _load_module("t1_rplus_rg_support_visible_source_v01", VISIBLE_PATH)
RPLUS = VISIBLE.RPLUS
REPLAY = VISIBLE.REPLAY


def preflight(replay_log_path: Path = VISIBLE.REPLAY_LOG) -> dict[str, Any]:
    admitted = VISIBLE.preflight(replay_log_path)
    if len(admitted["selected"]) != 2:
        raise ValueError("the two-reference development diagnostic differs")
    config = admitted["config"]
    selected = []
    for row in admitted["selected"]:
        observations = RPLUS.build_observation_bundle(config, row["reference"], row["ctm"])
        if observations.full_packets[ISSUE] != row["packet"]:
            raise ValueError("the original visible observation packet differs")
        selected.append({**row, "observations": observations})
    return {
        **admitted,
        "validated": RPLUS._validate_contract(config),
        "formal": REPLAY._read_json(REPLAY.FORMAL_PATH),
        "selected": selected,
        "audit": {
            "status": "ZERO_TRAFFIC_RG_POSTERIOR_SUPPORT_PREFLIGHT_PASSED",
            "reference_count": 2,
            "issue_time_seconds": ISSUE,
            "prior_ltm_run_cap": PRIOR_LTM_CAP,
            "method_request_cap_per_method_reference": METHOD_REQUEST_CAP,
            "method_reference_count": 4,
            "total_ltm_run_cap": TOTAL_LTM_RUN_CAP,
            "new_ctm_run_count": 0,
            "rw_run_count": 0,
            "issue_2700_method_request_count": 0,
        },
    }


def _run_es_2100(
    config: dict[str, Any], reference: Mapping[str, Any], observations: Any,
    prior_parameters: np.ndarray, prior_records: Sequence[Any], evaluator: Any,
) -> tuple[Any, dict[str, Any]]:
    method = next(row for row in config["methods"] if row["method_id"] == "ES_MDA")
    ensemble = np.asarray(prior_parameters, dtype=np.float64).copy()
    calls = RPLUS.ForwardCallBudget(
        evaluator, total_cap=METHOD_REQUEST_CAP,
        phase_caps={"ISSUE_2100_INFERENCE": 1536, "ISSUE_2100_PREDICTION": 512},
        initial_cache=RPLUS.prior_trajectory_cache(prior_parameters, prior_records),
    )
    packet = observations.full_packets[ISSUE]
    for stage, inflation in enumerate(method["issue_2100_inflation_factors"]):
        predictions = RPLUS._evaluate_parameter_batch(calls, ensemble, phase="ISSUE_2100_INFERENCE")
        ensemble = RPLUS.es_mda_update(
            ensemble, RPLUS.packet_predictions(predictions, packet), packet,
            inflation_factor=float(inflation),
            rng=RPLUS._method_random_generator(
                config, reference, method_id="ES_MDA", issue_time_seconds=ISSUE,
                purpose="ES_MDA_OBSERVATION_PERTURBATION", stage_index=stage,
            ),
        )
    predictions = RPLUS._evaluate_parameter_batch(calls, ensemble, phase="ISSUE_2100_PREDICTION")
    posterior = RPLUS.PosteriorIssueResult(
        ensemble.copy(), predictions, RPLUS.ensemble_spread_diagnostics(ensemble)
    )
    budget = calls.summary()
    if budget["request_count"] != METHOD_REQUEST_CAP or budget["phase_request_count"] != {
        "ISSUE_2100_INFERENCE": 1536, "ISSUE_2100_PREDICTION": 512,
    }:
        raise RPLUS.ForwardBudgetExceeded("the 2100 ES-MDA request schedule differs")
    return posterior, budget


def _run_smc_2100(
    config: dict[str, Any], reference: Mapping[str, Any], observations: Any,
    prior_parameters: np.ndarray, prior_records: Sequence[Any], evaluator: Any,
) -> tuple[Any, dict[str, Any]]:
    prior_predictions = np.stack([record.observations for record in prior_records], axis=0)
    calls = RPLUS.ForwardCallBudget(
        evaluator, total_cap=METHOD_REQUEST_CAP,
        phase_caps={"ISSUE_2100_MOVE": 1536, "ISSUE_2100_PREDICTION": 512},
        initial_cache=RPLUS.prior_trajectory_cache(prior_parameters, prior_records),
    )
    likelihood = RPLUS._packet_log_likelihoods(prior_predictions, observations.full_packets[ISSUE])
    posterior, _ = RPLUS._run_smc_issue(
        config, reference, observations, calls, issue_time_seconds=ISSUE,
        particles=prior_parameters, weights=np.full(512, 1.0 / 512.0),
        trajectories=prior_predictions, log_likelihood_2100=likelihood,
    )
    budget = calls.summary()
    if budget["request_count"] != METHOD_REQUEST_CAP or budget["phase_request_count"] != {
        "ISSUE_2100_MOVE": 1536, "ISSUE_2100_PREDICTION": 512,
    }:
        raise RPLUS.ForwardBudgetExceeded("the 2100 SMC request schedule differs")
    return posterior, budget


def _assert_2100_score_parity(actual: Mapping[str, Any], formal_scores: Mapping[str, Any], label: str) -> None:
    # The existing comparator also requires a 2700 key; that side is passed
    # through unchanged and no 2700 posterior is generated or scored here.
    REPLAY._assert_score_parity(
        {"2100": actual, "2700": formal_scores["2700"]}, formal_scores, label
    )


def _parameter_support(draws: np.ndarray, true_theta: Sequence[float]) -> dict[str, Any]:
    points = np.asarray(draws, dtype=np.float64)
    truth = np.asarray(true_theta, dtype=np.float64)
    quantiles = np.quantile(points, [0.05, 0.5, 0.95], axis=0, method="linear")
    return {
        "true_theta": truth.tolist(),
        "minimum": np.min(points, axis=0).tolist(),
        "q05": quantiles[0].tolist(),
        "median": quantiles[1].tolist(),
        "q95": quantiles[2].tolist(),
        "maximum": np.max(points, axis=0).tolist(),
        "nearest_euclidean_distance": float(np.min(np.linalg.norm(points - truth, axis=1))),
    }


def _likelihood_support(predictions: np.ndarray, packet: Any, true_ltm: np.ndarray, true_ctm: np.ndarray) -> dict[str, Any]:
    values = RPLUS._packet_log_likelihoods(predictions, packet)
    true_ltm_value = float(RPLUS._packet_log_likelihoods(true_ltm[None, :, :], packet)[0])
    true_ctm_value = float(RPLUS._packet_log_likelihoods(true_ctm[None, :, :], packet)[0])
    return {
        "true_ltm_log_likelihood_kernel": true_ltm_value,
        "true_ctm_log_likelihood_kernel": true_ctm_value,
        "draw_minimum": float(np.min(values)),
        "draw_q05_median_q95": np.quantile(values, [0.05, 0.5, 0.95], method="linear").tolist(),
        "draw_maximum": float(np.max(values)),
        "draw_fraction_log_likelihood_at_most_true_ltm": float(np.mean(values <= true_ltm_value)),
    }


def _window_support(draws: np.ndarray, truth: np.ndarray) -> dict[str, Any]:
    low, high = np.min(draws, axis=0), np.max(draws, axis=0)
    tail80 = (1.0 - 0.8) / 2.0
    tail90 = (1.0 - 0.9) / 2.0
    q05, q10, q90, q95 = np.quantile(
        draws, [tail90, tail80, 1.0 - tail80, 1.0 - tail90], axis=0, method="linear"
    )
    result: dict[str, Any] = {"target_count": int(truth.size)}
    for name, lower, upper in (("sample_range", low, high), ("central_80", q10, q90), ("central_90", q05, q95)):
        outside = np.maximum(np.maximum(lower - truth, truth - upper), 0.0)
        result[name] = {
            "strict_inside_count": int(np.count_nonzero(outside == 0.0)),
            "tau_1e_10_inside_count": int(np.count_nonzero(outside <= 1e-10)),
            "largest_outside_distance_vehicles": float(np.max(outside)),
        }
    return result


def _future_support(profile_id: str, predictions: np.ndarray, ctm: np.ndarray, ltm: np.ndarray) -> list[dict[str, Any]]:
    ends = RPLUS.interval_end_seconds(1200, 3600, 60)
    result = []
    for name, start, end in WINDOWS[profile_id]:
        mask = (ends >= start) & (ends <= end)
        result.append({
            "window": name, "first_interval_end_seconds": start, "last_interval_end_seconds": end,
            "ctm_truth": _window_support(predictions[:, mask, :], ctm[mask, :]),
            "same_coordinate_ltm_truth": _window_support(predictions[:, mask, :], ltm[mask, :]),
        })
    return result


def run_study(admitted: dict[str, Any]) -> dict[str, Any]:
    config = admitted["config"]
    physics = RPLUS.ServerPhysicsAdapter(
        config, server_execution_ack=config["execution_policy"]["required_server_acknowledgement"]
    )
    prior_bank = RPLUS.build_common_prior_bank(admitted["validated"], physics)
    if prior_bank["accounting"]["ltm_run_count"] != PRIOR_LTM_CAP:
        raise ValueError("the original common-prior run count differs")
    prior_parameters = np.asarray(prior_bank["parameters"], dtype=np.float64)
    print("COMMON_PRIOR_COMPLETED 1024", flush=True)
    total_solver_attempts = PRIOR_LTM_CAP
    prior_predictions_by_reference = {}
    for selected in admitted["selected"]:
        reference = selected["reference"]
        ref_id = reference["reference_id"]
        mechanism = reference["truth_mechanism"]
        records = prior_bank["records_by_mechanism"][mechanism]
        prior_predictions = np.stack([record.observations for record in records], axis=0)
        formal_row = admitted["formal"]["development"]["references"][reference["reference_ordinal"]]
        prior_score = RPLUS.score_posterior_issue(
            config, candidate_mechanism=mechanism,
            truth_normalized=reference["truth_normalized"],
            truth_interval_counts=selected["ctm"], issue_time_seconds=ISSUE,
            posterior=RPLUS.PosteriorIssueResult(
                prior_parameters, prior_predictions, {"role": "COMMON_PRIOR"}
            ),
        )
        _assert_2100_score_parity(
            prior_score, formal_row["common_prior_scores"], f"prior/{ref_id}"
        )
        prior_predictions_by_reference[ref_id] = prior_predictions
        print(f"PRIOR_REFERENCE_2100_PARITY_PASSED {ref_id}", flush=True)
    results = []
    for selected in admitted["selected"]:
        reference = selected["reference"]
        ref_id = reference["reference_id"]
        mechanism = reference["truth_mechanism"]
        profile_id = reference["profile"]["profile_id"]
        observations = selected["observations"]
        records = prior_bank["records_by_mechanism"][mechanism]
        prior_predictions = prior_predictions_by_reference[ref_id]
        evaluator = physics.conditioned_ltm_evaluator(mechanism)
        formal_row = admitted["formal"]["development"]["references"][reference["reference_ordinal"]]
        method_results = {}
        for method_id, runner in (("ES_MDA", _run_es_2100), ("RESAMPLE_MOVE_SMC", _run_smc_2100)):
            posterior, budget = runner(
                config, reference, observations, prior_parameters, records, evaluator
            )
            formal_method = next(row for row in formal_row["methods"] if row["method_id"] == method_id)
            if not formal_method["valid"]:
                raise ValueError(f"the formal method was not evaluable for {ref_id}/{method_id}")
            score = RPLUS.score_posterior_issue(
                config, candidate_mechanism=mechanism,
                truth_normalized=reference["truth_normalized"],
                truth_interval_counts=selected["ctm"], issue_time_seconds=ISSUE,
                posterior=posterior,
            )
            _assert_2100_score_parity(score, formal_method["scores"], f"{ref_id}/{method_id}")
            print(f"REFERENCE_2100_PARITY_PASSED {ref_id} {method_id}", flush=True)
            total_solver_attempts += int(budget["solver_attempt_count"])
            method_results[method_id] = {
                "request_count": int(budget["request_count"]),
                "solver_attempt_count": int(budget["solver_attempt_count"]),
                "parameter_support": _parameter_support(posterior.parameters, reference["truth_normalized"]),
                "visible_log_likelihood": _likelihood_support(
                    posterior.predictions, observations.full_packets[ISSUE], selected["ltm"], selected["ctm"]
                ),
                "future_windows": _future_support(profile_id, posterior.predictions, selected["ctm"], selected["ltm"]),
                "method_diagnostics": posterior.diagnostics,
            }
        results.append({
            "reference_id": ref_id, "profile_id": profile_id, "mechanism": mechanism,
            "prior": {
                "parameter_support": _parameter_support(prior_parameters, reference["truth_normalized"]),
                "visible_log_likelihood": _likelihood_support(
                    prior_predictions, observations.full_packets[ISSUE], selected["ltm"], selected["ctm"]
                ),
                "future_windows": _future_support(profile_id, prior_predictions, selected["ctm"], selected["ltm"]),
            },
            "methods": method_results,
        })
    if total_solver_attempts > TOTAL_LTM_RUN_CAP:
        raise ValueError("the RG support replay exceeded its LTM run cap")
    return {
        "status": "RG_POSTERIOR_SUPPORT_2100_PARITY_PASSED",
        "role": "RESULT_AFTER_CONSUMED_RG_DIAGNOSTIC_NOT_FORMAL_RESCORING",
        "reference_count": len(results), "issue_time_seconds": ISSUE,
        "new_ctm_run_count": 0, "rw_run_count": 0,
        "issue_2700_method_request_count": 0,
        "common_prior_ltm_run_count": PRIOR_LTM_CAP,
        "method_request_count": 4 * METHOD_REQUEST_CAP,
        "total_ltm_solver_attempt_count": total_solver_attempts,
        "references": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--replay-log", type=Path, default=VISIBLE.REPLAY_LOG)
    parser.add_argument("--server-ack", default="")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    admitted = preflight(args.replay_log)
    if args.preflight:
        print(json.dumps(admitted["audit"], sort_keys=True))
        return 0
    if args.output is None:
        parser.error("--output is required")
    if args.server_ack != SERVER_ACK:
        raise RuntimeError("the posterior-support server acknowledgement is required")
    result = run_study(admitted)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, sort_keys=True, separators=(",", ":"))
    print(json.dumps({"status": result["status"], "reference_count": result["reference_count"], "ltm_solver_attempts": result["total_ltm_solver_attempt_count"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Replay the consumed RG ES-MDA/SMC posteriors without new CTM or RW traffic.

This result-after diagnostic leaves the formal v0.1 runner and scoring contract
untouched.  It uses the archived *old cumulative* CTM minute counts to recreate
the original Poisson observations.  Locally summed CTM counts are only compared
after inference; they never enter an assimilation packet.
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
from typing import Any, Mapping

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
RPLUS_PATH = ROOT / "scripts/experiments/run_t1_probabilistic_rplus_rg5_rw8_v01.py"
FORMAL_PATH = ROOT / "artifacts/remote_evidence/t1_rplus_d7510d8_gpu2_r1/run-summary.json"
RG_PATH = ROOT / "artifacts/remote_evidence/t1_rplus_rgdiag_8d9dff6_gpu2_r1/run-summary.json"
MINUTE_PATH = ROOT / "artifacts/remote_evidence/t1_rplus_ctmminute_5192197_gpu2_r1/run-summary.json"
SERVER_ACK = "ACK_SERVER_ONLY_T1_RPLUS_RG_POSTERIOR_ENDPOINT_REPLAY_V01"
METHODS = ("ES_MDA", "RESAMPLE_MOVE_SMC")
ISSUES = (2100, 2700)
TAU_VEHICLES = 1e-10
METHOD_REQUEST_CAP = 81_920
PRIOR_RUN_CAP = 1_024


def _load_module(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


RPLUS = _load_module("t1_rplus_rg_posterior_replay_source_v01", RPLUS_PATH)


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _archive_truths(
    config: Mapping[str, Any],
    references: list[dict[str, Any]],
    formal: Mapping[str, Any],
    rg: Mapping[str, Any],
    minute: Mapping[str, Any],
) -> dict[str, dict[str, np.ndarray]]:
    """Reconstruct only already-consumed RG counts, in frozen sensor/bin order."""

    expected_ids = [str(row["reference_id"]) for row in references]
    formal_refs = formal["development"]["references"]
    if [row["reference"] for row in formal_refs] != references:
        raise ValueError("formal RG reference definitions differ from the v0.1 source")
    minute_rows = {str(row["reference_id"]): row for row in minute["references"]}
    if len(minute_rows) != 10 or set(minute_rows) != set(expected_ids):
        raise ValueError("the CTM-minute RG reference set differs")
    sensors = tuple(config["observation_process"]["sensor_order"])
    ends = RPLUS.interval_end_seconds(1200, 3600, 60)
    by_mechanism: dict[str, dict[tuple[int, str], Mapping[str, Any]]] = {}
    for mechanism in RPLUS.MECHANISMS:
        coordinates = rg["mechanisms"][mechanism]["coordinate_diagnostics"]
        mapped = {
            (int(row["interval_end_seconds"]), str(row["sensor"])): row
            for row in coordinates
        }
        expected_coordinates = {(int(end), sensor) for end in ends for sensor in sensors}
        if len(coordinates) != 120 or set(mapped) != expected_coordinates:
            raise ValueError("the RG archive coordinate grid differs")
        by_mechanism[mechanism] = mapped
    reconstructed: dict[str, dict[str, np.ndarray]] = {}
    for reference in references:
        ref_id = str(reference["reference_id"])
        profile_id = str(reference["profile"]["profile_id"])
        mechanism = str(reference["truth_mechanism"])
        old_ctm = np.empty((40, 3), dtype=np.float64)
        truth_ltm = np.empty((40, 3), dtype=np.float64)
        for t, end in enumerate(ends):
            for s, sensor in enumerate(sensors):
                coordinate = by_mechanism[mechanism][(int(end), sensor)]
                rows = {str(row["profile_id"]): row for row in coordinate["development_truths"]}
                if len(rows) != 5 or profile_id not in rows:
                    raise ValueError("the RG archive profile matrix differs")
                truth = rows[profile_id]
                old_ctm[t, s] = float(truth["ctm_vehicles"])
                truth_ltm[t, s] = float(truth["same_coordinate_ltm_vehicles"])
        minute_row = minute_rows[ref_id]
        if (
            minute_row["profile_id"] != profile_id
            or minute_row["mechanism"] != mechanism
        ):
            raise ValueError("the CTM-minute delta is attached to another RG reference")
        delta = np.asarray(minute_row["local_minus_old_minute_counts_vehicles"], dtype=np.float64)
        if (
            delta.shape != (40, 3)
            or not np.all(np.isfinite(old_ctm))
            or not np.all(np.isfinite(truth_ltm))
            or not np.all(np.isfinite(delta))
            or np.any(old_ctm < -1e-10)
            or np.any(truth_ltm < -1e-10)
        ):
            raise ValueError("archived RG count arrays have invalid shape or values")
        reconstructed[ref_id] = {
            "old_ctm": old_ctm,
            "same_coordinate_ltm": truth_ltm,
            "local_sum_ctm": old_ctm + delta,
        }
    return reconstructed


def preflight(
    config_path: Path = RPLUS.DEFAULT_CONFIG,
    formal_path: Path = FORMAL_PATH,
    rg_path: Path = RG_PATH,
    minute_path: Path = MINUTE_PATH,
) -> dict[str, Any]:
    """Read-only admission; no physics adapter, observations, or traffic runs."""

    config = _read_json(config_path)
    validated = RPLUS._validate_contract(config)
    formal, rg, minute = map(_read_json, (formal_path, rg_path, minute_path))
    if (
        formal.get("source_commit") != "d7510d8"
        or formal.get("status")
        != "DEVELOPMENT_CONDITIONAL_SYNTHETIC_RPLUS_NOT_QUALIFIED_RW_NOT_RUN"
        or formal.get("validation", {}).get("started") is not False
        or formal.get("development", {}).get("reference_count") != 10
        or rg.get("status") != "RG_CROSS_GENERATOR_DIAGNOSTIC_COMPLETED"
        or rg.get("formal_v0_1_evidence", {}).get("source_commit") != "d7510d8"
        or minute.get("status") != "RG_CTM_MINUTE_AGGREGATION_COMPLETED"
        or minute.get("ctm_run_count") != 10
        or minute.get("rw_run_count") != 0
    ):
        raise ValueError("the three archived RG evidence sources are not admitted")
    references = list(validated["development_references"])
    if len(references) != 10 or any(
        row["analysis_cohort"] != "DEVELOPMENT"
        or not str(row["profile"]["profile_id"]).startswith("RG")
        for row in references
    ):
        raise ValueError("the replay development reference set differs")
    truths = _archive_truths(config, references, formal, rg, minute)
    return {
        "config": config,
        "validated": validated,
        "formal": formal,
        "references": references,
        "truths": truths,
        "audit": {
            "status": "ZERO_TRAFFIC_RG_REPLAY_PREFLIGHT_PASSED",
            "reference_count": len(references),
            "methods": list(METHODS),
            "issue_times_seconds": list(ISSUES),
            "common_prior_ltm_run_cap": PRIOR_RUN_CAP,
            "method_ltm_request_cap": METHOD_REQUEST_CAP,
            "reference_worker_count": int(config["execution_policy"]["development_reference_worker_count"]),
            "reference_start_method": "fork",
            "new_ctm_run_count": 0,
            "new_truth_ltm_run_count": 0,
            "rw_run_count": 0,
            "assimilation_truth": "ARCHIVED_OLD_CUMULATIVE_CTM_MINUTE_COUNTS",
            "local_sum_ctm_role": "POST_INFERENCE_NUMERICAL_SENSITIVITY_ONLY",
            "traffic_evolution_performed": False,
        },
    }


def _assert_score_parity(actual: Mapping[str, Any], expected: Mapping[str, Any], label: str) -> None:
    """Stop if v0.1 CRPS, coverage or interval width was not reproduced."""

    for issue in ("2100", "2700"):
        a, e = actual[issue], expected[issue]
        for component in ("FUTURE_TRAFFIC_STATE", "EVENT_SEVERITY", "RECOVERY_TRAJECTORY"):
            fields = [(a["component_crps"][component], e["component_crps"][component])]
            for level in ("0.8", "0.9"):
                ac, ec = a["coverage"][component][level], e["coverage"][component][level]
                if (ac["covered_count"], ac["target_count"]) != (
                    ec["covered_count"], ec["target_count"]
                ):
                    raise ValueError(f"v0.1 replay coverage count mismatch: {label}/{issue}/{component}/{level}")
                fields.extend(
                    (
                        (ac["empirical_coverage"], ec["empirical_coverage"]),
                        (ac["mean_interval_width"], ec["mean_interval_width"]),
                    )
                )
            if not all(np.isclose(x, y, rtol=0.0, atol=1e-10) for x, y in fields):
                raise ValueError(f"v0.1 replay score mismatch: {label}/{issue}/{component}")
        if not np.isclose(a["primary_score"], e["primary_score"], rtol=0.0, atol=1e-10):
            raise ValueError(f"v0.1 replay primary CRPS mismatch: {label}/{issue}")


def _future_payload(
    posterior: Any,
    issue: int,
    truths: Mapping[str, np.ndarray],
) -> dict[str, Any]:
    ends = RPLUS.interval_end_seconds(1200, 3600, 60)
    future = RPLUS.future_interval_mask(ends, issue_time_seconds=issue, evaluation_end_seconds=3600)
    draws = np.asarray(posterior.predictions, dtype=np.float64)[:, future, :]
    if draws.shape != (512, 25 if issue == 2100 else 15, 3):
        raise ValueError("the replay posterior prediction shape differs")
    tail80 = (1.0 - 0.8) / 2.0
    tail90 = (1.0 - 0.9) / 2.0
    q05, q10, q90, q95 = np.quantile(
        draws, [tail90, tail80, 1.0 - tail80, 1.0 - tail90],
        axis=0, method="linear",
    )
    result: dict[str, Any] = {
        "future_interval_end_seconds": ends[future].astype(int).tolist(),
        "q05_vehicles": q05.tolist(),
        "q10_vehicles": q10.tolist(),
        "q90_vehicles": q90.tolist(),
        "q95_vehicles": q95.tolist(),
        "posterior_mass": {},
        "truth_comparison": {},
    }
    for level, lower, upper in (("0.8", q10, q90), ("0.9", q05, q95)):
        result["posterior_mass"][level] = {
            "strict": np.mean((draws >= lower) & (draws <= upper), axis=0).tolist(),
            "tau_1e-10_vehicles": np.mean(
                (draws >= lower - TAU_VEHICLES) & (draws <= upper + TAU_VEHICLES),
                axis=0,
            ).tolist(),
        }
    for name, full_truth in truths.items():
        target = np.asarray(full_truth, dtype=np.float64)[future, :]
        comparison: dict[str, Any] = {"truth_vehicles": target.tolist()}
        for level, lower, upper in (("0.8", q10, q90), ("0.9", q05, q95)):
            from_lower, from_upper = target - lower, upper - target
            comparison[level] = {
                "signed_distance_from_lower_vehicles": from_lower.tolist(),
                "signed_distance_from_upper_vehicles": from_upper.tolist(),
                "inside_strict": ((from_lower >= 0.0) & (from_upper >= 0.0)).tolist(),
                "inside_tau_1e-10_vehicles": (
                    (from_lower >= -TAU_VEHICLES) & (from_upper >= -TAU_VEHICLES)
                ).tolist(),
            }
        result["truth_comparison"][name] = comparison
    return result


def _replay_reference_process_task(task: Mapping[str, Any]) -> dict[str, Any]:
    """Run both original methods for one RG reference in its own fork worker."""

    config = task["config"]
    reference = task["reference"]
    ref_id = str(reference["reference_id"])
    mechanism = str(reference["truth_mechanism"])
    truths = task["truths"]
    counts = truths["old_ctm"]
    prior_bank = task["prior_bank"]
    prior_parameters = np.asarray(prior_bank["parameters"], dtype=np.float64)
    records = prior_bank["records_by_mechanism"][mechanism]
    physics = RPLUS.ServerPhysicsAdapter(
        config, server_execution_ack=task["server_execution_ack"]
    )
    evaluator = physics.conditioned_ltm_evaluator(mechanism)
    observations = RPLUS.build_observation_bundle(config, reference, counts)
    ref_output: dict[str, Any] = {
        "reference_id": ref_id,
        "profile_id": reference["profile"]["profile_id"],
        "mechanism": mechanism,
        "methods": {},
        "scores": {},
    }
    for method in METHODS:
        runner = RPLUS.run_es_mda_method if method == "ES_MDA" else RPLUS.run_smc_method
        replay = runner(
            config, reference, observations, prior_parameters, records, evaluator
        )
        requests = int(replay["budget"]["request_count"])
        if requests != 4096:
            raise ValueError(f"the {method} request count differs for {ref_id}")
        scored = {
            str(issue): RPLUS.score_posterior_issue(
                config,
                candidate_mechanism=mechanism,
                truth_normalized=reference["truth_normalized"],
                truth_interval_counts=counts,
                issue_time_seconds=issue,
                posterior=replay["issues"][str(issue)],
            )
            for issue in ISSUES
        }
        formal_method = next(
            row for row in task["formal_ref"]["methods"] if row["method_id"] == method
        )
        if not formal_method["valid"]:
            raise ValueError(f"formal {method} was not evaluable on {ref_id}")
        _assert_score_parity(scored, formal_method["scores"], f"{method}/{ref_id}")
        ref_output["scores"][method] = scored
        ref_output["methods"][method] = {
            "request_count": requests,
            "issues": {
                str(issue): _future_payload(replay["issues"][str(issue)], issue, truths)
                for issue in ISSUES
            },
        }
    return ref_output


def _ordered_reference_results(
    references: list[dict[str, Any]], completed: Mapping[int, Mapping[str, Any]]
) -> tuple[list[dict[str, Any]], int]:
    """Restore fixed RG order and account for every method request once."""

    if set(completed) != set(range(len(references))):
        raise ValueError("the RG replay process result matrix is incomplete")
    ordered: list[dict[str, Any]] = []
    request_count = 0
    for index, reference in enumerate(references):
        result = dict(completed[index])
        if result["reference_id"] != reference["reference_id"]:
            raise ValueError("an RG replay process result has the wrong reference")
        if set(result["methods"]) != set(METHODS):
            raise ValueError("an RG replay process result has an incomplete method pair")
        for method in METHODS:
            requests = int(result["methods"][method]["request_count"])
            if requests != 4096:
                raise ValueError("an RG replay method-request count differs")
            request_count += requests
            if request_count > METHOD_REQUEST_CAP:
                raise ValueError("the RG replay method-request cap was exceeded")
        ordered.append(result)
    if len(ordered) != 10 or request_count != METHOD_REQUEST_CAP:
        raise ValueError("the completed RG replay accounting differs")
    return ordered, request_count


def _run_reference_batch_processes(
    config: dict[str, Any],
    references: list[dict[str, Any]],
    prior_bank: Mapping[str, Any],
    truths: Mapping[str, Mapping[str, np.ndarray]],
    formal: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], int]:
    """Fork one reference per worker, as in the formal v0.1 development run."""

    worker_count = int(config["execution_policy"]["development_reference_worker_count"])
    if worker_count != 10 or len(references) != 10:
        raise ValueError("the frozen RG fork worker/reference count differs")
    completed: dict[int, dict[str, Any]] = {}
    with ProcessPoolExecutor(
        max_workers=worker_count, mp_context=get_context("fork")
    ) as executor:
        futures = {}
        for index, reference in enumerate(references):
            task = {
                "config": config,
                "reference": reference,
                "prior_bank": prior_bank,
                "truths": truths[reference["reference_id"]],
                "formal_ref": formal["development"]["references"][index],
                "server_execution_ack": config["execution_policy"]["required_server_acknowledgement"],
            }
            futures[executor.submit(_replay_reference_process_task, task)] = index
        for future in as_completed(futures):
            index = futures[future]
            completed[index] = future.result()
            print(
                f"REFERENCE_V0_1_PARITY_PASSED {references[index]['reference_id']}",
                flush=True,
            )
    return _ordered_reference_results(references, completed)


def run_replay(admitted: Mapping[str, Any], *, server_ack: str) -> dict[str, Any]:
    if server_ack != SERVER_ACK:
        raise RuntimeError("the exact RG replay server acknowledgement is required")
    config = admitted["config"]
    RPLUS._require_server_execution(config, config["execution_policy"]["required_server_acknowledgement"])
    physics = RPLUS.ServerPhysicsAdapter(
        config, server_execution_ack=config["execution_policy"]["required_server_acknowledgement"]
    )
    prior_bank = RPLUS.build_common_prior_bank(admitted["validated"], physics)
    if prior_bank["accounting"]["ltm_run_count"] != PRIOR_RUN_CAP:
        raise ValueError("the common-prior run count differs")
    formal = admitted["formal"]
    references = admitted["references"]
    prior_parameters = np.asarray(prior_bank["parameters"], dtype=np.float64)
    prior_scores: list[dict[str, Any]] = []
    for reference in references:
        ref_id = reference["reference_id"]
        mechanism = reference["truth_mechanism"]
        records = prior_bank["records_by_mechanism"][mechanism]
        predictions = np.stack([record.observations for record in records], axis=0)
        scored = {
            str(issue): RPLUS.score_posterior_issue(
                config,
                candidate_mechanism=mechanism,
                truth_normalized=reference["truth_normalized"],
                truth_interval_counts=admitted["truths"][ref_id]["old_ctm"],
                issue_time_seconds=issue,
                posterior=RPLUS.PosteriorIssueResult(prior_parameters, predictions, {}),
            )
            for issue in ISSUES
        }
        formal_ref = formal["development"]["references"][reference["reference_ordinal"]]
        _assert_score_parity(scored, formal_ref["common_prior_scores"], f"prior/{ref_id}")
        prior_scores.append(scored)
    _assert_score_parity(
        RPLUS.aggregate_scored_references(prior_scores)["issues"],
        formal["development"]["common_prior"]["issues"],
        "prior/aggregate",
    )
    print("COMMON_PRIOR_V0_1_PARITY_PASSED", flush=True)

    result_refs, request_count = _run_reference_batch_processes(
        config, references, prior_bank, admitted["truths"], formal
    )
    method_scores: dict[str, list[dict[str, Any]]] = {method: [] for method in METHODS}
    for ref_output in result_refs:
        for method in METHODS:
            method_scores[method].append(ref_output["scores"][method])
    reproduced: dict[str, Any] = {}
    for method in METHODS:
        aggregate = RPLUS.aggregate_scored_references(method_scores[method])["issues"]
        _assert_score_parity(
            aggregate,
            formal["development"]["methods"][method]["aggregate"]["issues"],
            f"{method}/aggregate",
        )
        reproduced[method] = {
            issue: {
                "primary_crps": aggregate[issue]["primary_score"],
                "future_state_crps": aggregate[issue]["component_crps"]["FUTURE_TRAFFIC_STATE"],
                "future_state_covered_count": {
                    level: aggregate[issue]["coverage"]["FUTURE_TRAFFIC_STATE"][level]["covered_count"]
                    for level in ("0.8", "0.9")
                },
            }
            for issue in ("2100", "2700")
        }
    for ref_output in result_refs:
        del ref_output["scores"]
    return {
        "status": "RG_POSTERIOR_ENDPOINT_REPLAY_PARITY_PASSED",
        "role": "RESULT_AFTER_CONSUMED_RG_DIAGNOSTIC_NOT_FORMAL_V0_1_OR_RW",
        "formal_v0_1_source_commit": formal["source_commit"],
        "reference_count": len(result_refs),
        "common_prior_ltm_run_count": PRIOR_RUN_CAP,
        "method_request_count": request_count,
        "reference_parallelism": {
            "start_method": "fork",
            "worker_count": int(config["execution_policy"]["development_reference_worker_count"]),
            "parallel_unit": "ONE_RG_REFERENCE_WITH_BOTH_METHODS",
        },
        "new_ctm_run_count": 0,
        "new_truth_ltm_run_count": 0,
        "rw_run_count": 0,
        "interval_endpoint_quantiles": [0.05, 0.10, 0.90, 0.95],
        "numerical_sensitivity_tau_vehicles": TAU_VEHICLES,
        "sensor_order": list(config["observation_process"]["sensor_order"]),
        "formal_score_parity": reproduced,
        "references": result_refs,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=RPLUS.DEFAULT_CONFIG)
    parser.add_argument("--formal-summary", type=Path, default=FORMAL_PATH)
    parser.add_argument("--rg-summary", type=Path, default=RG_PATH)
    parser.add_argument("--minute-summary", type=Path, default=MINUTE_PATH)
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--server-ack", default="")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    admitted = preflight(args.config, args.formal_summary, args.rg_summary, args.minute_summary)
    if args.preflight:
        print(json.dumps(admitted["audit"], sort_keys=True))
        return 0
    if args.output is None:
        parser.error("--output is required for the server replay")
    result = run_replay(admitted, server_ack=args.server_ack)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, sort_keys=True, separators=(",", ":")), encoding="utf-8")
    print(json.dumps({key: result[key] for key in ("status", "reference_count", "method_request_count")}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Run the frozen RG-only cross-generator calibration diagnostic.

The diagnostic reuses only the already consumed RG01--RG05 development
profiles.  It does not rerun an assimilator and never constructs an RW
reference.  Its purpose is to distinguish same-coordinate LTM prediction
errors from Godunov-CTM versus independent-LTM predictive discrepancy before declaring an
R+ v0.2 algorithm.
"""

from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import os
import platform
import socket
import sys
import time
from importlib.metadata import PackageNotFoundError, version as package_version
from pathlib import Path
from types import ModuleType
from typing import Any, Mapping, Sequence, TextIO

import numpy as np
from scipy.stats import t as student_t


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = (
    ROOT / "configs/physics/t1_rplus_rg_cross_generator_diagnostic_v0.1.json"
)
RPLUS_RUNNER = (
    ROOT / "scripts/experiments/run_t1_probabilistic_rplus_rg5_rw8_v01.py"
)
SERVER_EXECUTION_ACK = (
    "ACK_SERVER_ONLY_T1_RPLUS_RG_CROSS_GENERATOR_DIAGNOSTIC_V01"
)
COMPLETED_STATUS = "RG_CROSS_GENERATOR_DIAGNOSTIC_COMPLETED"


def _load_module(name: str, path: Path) -> ModuleType:
    specification = importlib.util.spec_from_file_location(name, path)
    if specification is None or specification.loader is None:
        raise RuntimeError(f"cannot load module from {path}")
    module = importlib.util.module_from_spec(specification)
    sys.modules[specification.name] = module
    specification.loader.exec_module(module)
    return module


RPLUS = _load_module("t1_rplus_rg_diagnostic_source_v01", RPLUS_RUNNER)


def _json_ready(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_ready(item) for item in value]
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    return value


def _compact_json(value: Any) -> str:
    return json.dumps(
        _json_ready(value), ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )


def _write_json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(_json_ready(value), ensure_ascii=False, indent=2, sort_keys=True)
        + "\n",
        encoding="utf-8",
    )


def _log(handle: TextIO, event: str, **fields: Any) -> None:
    handle.write(_compact_json({"event": event, **fields}) + "\n")
    handle.flush()


def _project_path(value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def _validate_formal_v0_1(config: Mapping[str, Any]) -> dict[str, Any]:
    evidence = config["formal_v0_1_evidence"]
    summary = json.loads(_project_path(evidence["summary"]).read_text(encoding="utf-8"))
    events = [
        json.loads(line)
        for line in _project_path(evidence["log"]).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    validation = summary.get("validation", {})
    development = summary.get("development", {})
    if (
        summary.get("source_commit") != evidence["required_source_commit"]
        or summary.get("status") != evidence["required_status"]
        or int(development.get("reference_count", -1))
        != int(evidence["required_development_reference_count"])
        or development.get("selected_method") is not None
        or development.get("qualifying_methods") != []
        or validation.get("started") is not False
        or validation.get("profiles_consumed") is not False
        or any(event.get("event") == "VALIDATION_QUEUE_CONSUMED" for event in events)
        or events[-1]
        != {"event": "FINAL", "status": evidence["required_status"]}
    ):
        raise ValueError("the formal R+ v0.1 negative evidence differs")
    return summary


def _validate_contract(config: dict[str, Any]) -> dict[str, Any]:
    if config.get("schema_version") != "1.0":
        raise ValueError("the diagnostic schema version differs")
    base_config = json.loads(
        _project_path(config["base_config_relative_path"]).read_text(encoding="utf-8")
    )
    base = RPLUS._validate_contract(copy.deepcopy(base_config))
    formal = _validate_formal_v0_1(config)
    contract = config["diagnostic_contract"]
    loo = contract["loo_discrepancy_model"]
    if (
        contract["cohort"]
        != "DEVELOPMENT_ONLY_RG01_RG05_CROSSED_WITH_BOTH_MECHANISMS"
        or contract["rerun_assimilation_methods"] is not False
        or contract["simulate_or_observe_validation_profiles"] is not False
        or contract["issue_times_seconds"] != [2100, 2700]
        or contract["coverage_levels"] != [0.8, 0.9]
        or float(contract["prior_bank_numerical_constancy_tolerance_vehicles"])
        != 1e-12
        or float(contract["cross_generator_numerical_agreement_tolerance_vehicles"])
        != 1e-12
        or contract["future_state_coordinates_remain_in_crps_and_estimand"] is not True
        or contract["reported_prior_quantiles"] != [0.05, 0.1, 0.9, 0.95]
        or contract["diagnostic_question_1"]
        != "WHICH_COMMON_PRIOR_MISSES_ARE_ALREADY_PRESENT_FOR_SAME_COORDINATE_LTM_TRUTH"
        or contract["diagnostic_question_2"]
        != "WHICH_ADDITIONAL_MISSES_ARE_INTRODUCED_BY_CTM_MINUS_LTM_GENERATOR_DISCREPANCY"
        or contract["diagnostic_question_3"]
        != "DOES_MECHANISM_SPECIFIC_COORDINATEWISE_LOO_STUDENT_T_PREDICT_HELD_OUT_GENERATOR_DISCREPANCY"
        or int(loo["training_reference_count_per_holdout_and_mechanism"]) != 4
        or int(loo["degrees_of_freedom"]) != 3
        or loo["location"]
        != "TRAINING_RESIDUAL_MEAN_BY_INTERVAL_AND_SENSOR"
        or loo["scale"]
        != "TRAINING_SAMPLE_STANDARD_DEVIATION_TIMES_SQRT_1_PLUS_1_OVER_4"
        or loo["zero_sample_standard_deviation_gives_point_INTERVAL_AT_TRAINING_MEAN"]
        is not True
        or loo["fit_and_score_the_same_reference"] is not False
    ):
        raise ValueError("the RG-only diagnostic contract differs")
    expected_budget = {
        "shared_prior_ltm_run_count": 1024,
        "same_coordinate_truth_ltm_run_count": 10,
        "ctm_reference_run_count": 10,
        "total_ltm_run_count": 1034,
        "total_traffic_run_count": 1044,
        "ltm_solver_steps": 3722400,
        "ltm_link_steps": 18612000,
        "ctm_solver_steps": 144000,
        "ctm_cell_updates": 57600000,
        "total_solver_steps": 3866400,
    }
    if config["execution_budget"] != expected_budget:
        raise ValueError("the RG-only diagnostic execution budget differs")
    decision = config["decision_contract"]
    if (
        decision["primary_future_state_estimand_keeps_all_coordinates"] is not True
        or decision["prior_bank_constant_coordinates_may_be_excluded_only_from_a_named_secondary_active_coordinate_diagnostic"] is not True
        or decision["secondary_exclusion_requires_cross_generator_numerical_agreement_for_every_development_reference"] is not True
        or decision["generator_discrepancy_revision_requires_evaluation_when_ltm_is_covered_but_ctm_is_not_or_prior_bank_constant_generators_disagree"] is not True
        or decision["common_prior_or_parameter_predictive_revision_requires_evaluation_when_same_coordinate_ltm_truth_is_not_covered"] is not True
        or decision["both_revisions_may_be_required"] is not True
        or decision["loo_student_t_is_exploratory_and_cannot_alone_freeze_v0_2"] is not True
        or decision["v0_2_threshold_relaxation_allowed"] is not False
        or decision["v0_2_may_consume_rw"] is not False
        or int(decision["maximum_algorithm_versions_including_v0_1_remains"]) != 3
        or int(base_config["development_rule"]["maximum_algorithm_versions_including_v0_1"])
        != 3
        or float(
            base_config["development_rule"][
                "absolute_coverage_error_maximum_for_each_issue_and_component"
            ]
        )
        != 0.15
    ):
        raise ValueError("the post-diagnostic decision contract differs")
    policy = config["execution_policy"]
    if (
        policy["traffic_evolution"] != "SERVER_ONLY"
        or policy["required_operating_system"] != "Linux"
        or policy["supported_python"] != ">=3.11,<3.14"
        or policy["required_numpy_version"] != "2.4.4"
        or policy["required_scipy_version"] != "1.17.1"
        or policy["required_server_acknowledgement"] != SERVER_EXECUTION_ACK
        or policy["all_runs_share_one_host_and_environment"] is not True
        or policy["machines_workers_and_diagnostic_coordinates_are_not_scientific_replicates"]
        is not True
        or policy["allowed_output_files"] != ["run.log", "run-summary.json"]
    ):
        raise ValueError("the diagnostic execution policy differs")
    if config["claim_boundary"] != {
        "consumed_rg_development_only": True,
        "rw_validation_remains_unseen": True,
        "not_an_algorithm_qualification": True,
        "not_an_independent_validation": True,
        "does_not_authorize_hybrid_pinn_real_network_or_submission_claims": True,
    }:
        raise ValueError("the diagnostic claim boundary differs")
    references = list(base["development_references"])
    if (
        len(references) != 10
        or {str(row["analysis_cohort"]) for row in references} != {"DEVELOPMENT"}
        or {str(row["profile"]["profile_id"]) for row in references}
        != {f"RG{index:02d}" for index in range(1, 6)}
        or {str(row["truth_mechanism"]) for row in references}
        != set(RPLUS.MECHANISMS)
    ):
        raise ValueError("the diagnostic RG reference set differs")
    return {
        "base_config": base_config,
        "base": base,
        "formal": formal,
        "references": references,
    }


def contract_preflight(config: dict[str, Any]) -> dict[str, Any]:
    validated = _validate_contract(copy.deepcopy(config))
    return {
        "status": "ZERO_TRAFFIC_RG_DIAGNOSTIC_PREFLIGHT_PASSED",
        "experiment_id": config["experiment_id"],
        "development_reference_count": len(validated["references"]),
        "validation_traffic_evolution_count": 0,
        "validation_profiles_consumed": False,
        "traffic_evolution_performed": False,
    }


def _require_server(config: Mapping[str, Any], acknowledgement: str) -> None:
    policy = config["execution_policy"]
    if platform.system() != policy["required_operating_system"]:
        raise RuntimeError("the diagnostic traffic evolution requires Linux")
    if not (3, 11) <= tuple(sys.version_info[:2]) < (3, 14):
        raise RuntimeError("the diagnostic Python version is unsupported")
    if np.__version__ != policy["required_numpy_version"]:
        raise RuntimeError("the diagnostic NumPy version differs")
    try:
        scipy_version = package_version("scipy")
    except PackageNotFoundError as exc:
        raise RuntimeError("the diagnostic requires SciPy") from exc
    if scipy_version != policy["required_scipy_version"]:
        raise RuntimeError("the diagnostic SciPy version differs")
    if acknowledgement != policy["required_server_acknowledgement"]:
        raise RuntimeError("the diagnostic server acknowledgement is absent")


def leave_one_out_student_t_intervals(
    residuals: np.ndarray,
    *,
    nominal_level: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Predict each held-out residual from the other mechanism-matched rows."""

    values = np.asarray(residuals, dtype=np.float64)
    level = float(nominal_level)
    if (
        values.ndim != 3
        or values.shape[0] != 5
        or not np.all(np.isfinite(values))
        or not 0.0 < level < 1.0
    ):
        raise ValueError("LOO Student-t residual inputs differ")
    quantile = float(student_t.ppf((1.0 + level) / 2.0, df=3))
    lower = np.empty_like(values)
    upper = np.empty_like(values)
    covered = np.empty(values.shape, dtype=bool)
    for holdout in range(values.shape[0]):
        training = np.delete(values, holdout, axis=0)
        location = np.mean(training, axis=0)
        sample_sd = np.std(training, axis=0, ddof=1)
        scale = sample_sd * np.sqrt(1.0 + 1.0 / training.shape[0])
        half_width = quantile * scale
        lower[holdout] = location - half_width
        upper[holdout] = location + half_width
        covered[holdout] = np.logical_and(
            values[holdout] >= lower[holdout], values[holdout] <= upper[holdout]
        )
    return lower, upper, covered


def _subset_mean(values: np.ndarray, selector: np.ndarray) -> float | None:
    selected = np.asarray(values)[np.asarray(selector, dtype=bool)]
    return None if selected.size == 0 else float(np.mean(selected))


def _coverage_partition(
    draws: np.ndarray,
    truths: np.ndarray,
    *,
    coordinate_mask: np.ndarray,
    constant_mask: np.ndarray,
    nominal_level: float,
) -> dict[str, Any]:
    predictions = np.asarray(draws, dtype=np.float64)
    targets = np.asarray(truths, dtype=np.float64)
    mask = np.asarray(coordinate_mask, dtype=bool)
    constant = np.logical_and(np.asarray(constant_mask, dtype=bool), mask)
    variable = np.logical_and(~np.asarray(constant_mask, dtype=bool), mask)
    if predictions.ndim != 3 or targets.ndim != 3 or targets.shape[1:] != mask.shape:
        raise ValueError("coverage-partition shapes differ")
    per_reference: list[dict[str, Any]] = []
    all_covered: list[np.ndarray] = []
    all_crps: list[np.ndarray] = []
    for truth in targets:
        interval = RPLUS.central_interval_coverage(
            predictions[:, mask], truth[mask], float(nominal_level)
        )
        covered_full = np.zeros(mask.shape, dtype=bool)
        covered_full[mask] = interval.covered
        crps_full = np.full(mask.shape, np.nan, dtype=np.float64)
        crps_full[mask] = RPLUS.empirical_crps(predictions[:, mask], truth[mask])
        all_covered.append(covered_full)
        all_crps.append(crps_full)
        per_reference.append(
            {
                "empirical_coverage": float(np.mean(covered_full[mask])),
                "constant_coordinate_coverage": _subset_mean(covered_full, constant),
                "nonconstant_coordinate_coverage": _subset_mean(covered_full, variable),
                "mean_crps": float(np.nanmean(crps_full[mask])),
                "constant_coordinate_mean_crps": _subset_mean(crps_full, constant),
                "nonconstant_coordinate_mean_crps": _subset_mean(crps_full, variable),
            }
        )
    stacked_covered = np.stack(all_covered, axis=0)
    stacked_crps = np.stack(all_crps, axis=0)
    constant_targets = np.broadcast_to(constant, stacked_covered.shape)
    variable_targets = np.broadcast_to(variable, stacked_covered.shape)
    return {
        "nominal_level": float(nominal_level),
        "reference_count": int(targets.shape[0]),
        "coordinate_count_per_reference": int(np.count_nonzero(mask)),
        "constant_coordinate_count_per_reference": int(np.count_nonzero(constant)),
        "nonconstant_coordinate_count_per_reference": int(np.count_nonzero(variable)),
        "empirical_coverage": float(
            np.mean([row["empirical_coverage"] for row in per_reference])
        ),
        "constant_coordinate_coverage": _subset_mean(
            stacked_covered, constant_targets
        ),
        "nonconstant_coordinate_coverage": _subset_mean(
            stacked_covered, variable_targets
        ),
        "uncovered_target_count": int(np.count_nonzero(~stacked_covered[:, mask])),
        "uncovered_constant_target_count": int(
            np.count_nonzero(np.logical_and(~stacked_covered, constant_targets))
        ),
        "uncovered_nonconstant_target_count": int(
            np.count_nonzero(np.logical_and(~stacked_covered, variable_targets))
        ),
        "mean_crps": float(
            np.mean([row["mean_crps"] for row in per_reference])
        ),
        "constant_coordinate_mean_crps": _subset_mean(stacked_crps, constant_targets),
        "nonconstant_coordinate_mean_crps": _subset_mean(
            stacked_crps, variable_targets
        ),
        "per_reference": per_reference,
    }


def _loo_discrepancy_partition(
    residuals: np.ndarray,
    *,
    coordinate_mask: np.ndarray,
    constant_mask: np.ndarray,
    nominal_level: float,
) -> dict[str, Any]:
    values = np.asarray(residuals, dtype=np.float64)
    mask = np.asarray(coordinate_mask, dtype=bool)
    constant = np.logical_and(np.asarray(constant_mask, dtype=bool), mask)
    variable = np.logical_and(~np.asarray(constant_mask, dtype=bool), mask)
    lower, upper, covered = leave_one_out_student_t_intervals(
        values, nominal_level=nominal_level
    )
    widths = upper - lower
    constant_targets = np.broadcast_to(constant, covered.shape)
    variable_targets = np.broadcast_to(variable, covered.shape)
    per_reference = [float(np.mean(row[mask])) for row in covered]
    return {
        "nominal_level": float(nominal_level),
        "reference_count": int(values.shape[0]),
        "coordinate_count_per_reference": int(np.count_nonzero(mask)),
        "empirical_coverage": float(np.mean(per_reference)),
        "constant_coordinate_coverage": _subset_mean(covered, constant_targets),
        "nonconstant_coordinate_coverage": _subset_mean(covered, variable_targets),
        "mean_interval_width_vehicles": float(np.mean(widths[:, mask])),
        "constant_coordinate_mean_interval_width_vehicles": _subset_mean(
            widths, constant_targets
        ),
        "nonconstant_coordinate_mean_interval_width_vehicles": _subset_mean(
            widths, variable_targets
        ),
        "per_reference_empirical_coverage": per_reference,
    }


def _paired_prior_attribution(
    draws: np.ndarray,
    ctm_truths: np.ndarray,
    ltm_truths: np.ndarray,
    *,
    coordinate_mask: np.ndarray,
    constant_mask: np.ndarray,
    nominal_level: float,
    generator_agreement_tolerance: float,
) -> dict[str, Any]:
    """Classify common-prior misses using the two truths at the same parameters."""

    mask = np.asarray(coordinate_mask, dtype=bool)
    constant = np.broadcast_to(np.asarray(constant_mask, dtype=bool), ctm_truths.shape)
    tail = (1.0 - nominal_level) / 2.0
    lower, upper = np.quantile(
        draws, [tail, 1.0 - tail], axis=0, method="linear"
    )
    ctm_inside = (ctm_truths >= lower) & (ctm_truths <= upper)
    ltm_inside = (ltm_truths >= lower) & (ltm_truths <= upper)
    both_outside = ~ctm_inside & ~ltm_inside
    same_side = ((ctm_truths < lower) & (ltm_truths < lower)) | (
        (ctm_truths > upper) & (ltm_truths > upper)
    )
    masks = {
        "both_covered": ctm_inside & ltm_inside,
        "ltm_covered_ctm_missed": ltm_inside & ~ctm_inside,
        "ltm_missed_ctm_covered": ~ltm_inside & ctm_inside,
        "both_missed_same_side": both_outside & same_side,
        "both_missed_opposite_sides": both_outside & ~same_side,
    }
    targets = np.broadcast_to(mask, ctm_truths.shape)
    constant_targets = targets & constant
    generator_differs = (
        np.abs(ctm_truths - ltm_truths) > generator_agreement_tolerance
    )
    counts = {
        name: int(np.count_nonzero(category & targets))
        for name, category in masks.items()
    }
    sensor_counts = []
    for sensor_index in range(mask.shape[1]):
        sensor_targets = np.zeros_like(targets)
        sensor_targets[:, :, sensor_index] = targets[:, :, sensor_index]
        sensor_counts.append(
            {
                "sensor_index": sensor_index,
                "target_count": int(np.count_nonzero(sensor_targets)),
                "ltm_missed_count": int(np.count_nonzero(~ltm_inside & sensor_targets)),
                "ctm_missed_count": int(np.count_nonzero(~ctm_inside & sensor_targets)),
                "ltm_covered_ctm_missed_count": int(
                    np.count_nonzero(masks["ltm_covered_ctm_missed"] & sensor_targets)
                ),
            }
        )
    return {
        "nominal_level": float(nominal_level),
        "target_count": int(np.count_nonzero(targets)),
        "ctm_coverage": float(np.mean(ctm_inside[targets])),
        "same_coordinate_ltm_coverage": float(np.mean(ltm_inside[targets])),
        "ctm_missed_count": int(np.count_nonzero(~ctm_inside & targets)),
        "same_coordinate_ltm_missed_count": int(
            np.count_nonzero(~ltm_inside & targets)
        ),
        "miss_attribution_counts": counts,
        "prior_bank_constant_target_count": int(np.count_nonzero(constant_targets)),
        "prior_bank_constant_generator_disagreement_count": int(
            np.count_nonzero(constant_targets & generator_differs)
        ),
        "prior_bank_constant_generator_agreement_count": int(
            np.count_nonzero(constant_targets & ~generator_differs)
        ),
        "by_sensor": sensor_counts,
    }


def analyze_mechanism(
    config: Mapping[str, Any],
    base_config: Mapping[str, Any],
    *,
    mechanism: str,
    prior_predictions: np.ndarray,
    reference_rows: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    predictions = np.asarray(prior_predictions, dtype=np.float64)
    rows = list(reference_rows)
    if predictions.shape != (512, 40, 3) or len(rows) != 5:
        raise ValueError("the mechanism diagnostic inputs differ")
    truths = np.stack([np.asarray(row["ctm_counts"], dtype=np.float64) for row in rows])
    ltm_truths = np.stack(
        [np.asarray(row["ltm_truth_counts"], dtype=np.float64) for row in rows]
    )
    residuals = truths - ltm_truths
    if truths.shape != (5, 40, 3) or ltm_truths.shape != (5, 40, 3):
        raise ValueError("the reference traffic-count shapes differ")
    prior_minimum = np.min(predictions, axis=0)
    prior_maximum = np.max(predictions, axis=0)
    prior_range = prior_maximum - prior_minimum
    prior_quantiles = np.quantile(
        predictions,
        config["diagnostic_contract"]["reported_prior_quantiles"],
        axis=0,
        method="linear",
    )
    tolerance = float(
        config["diagnostic_contract"][
            "prior_bank_numerical_constancy_tolerance_vehicles"
        ]
    )
    constant = prior_range <= tolerance
    generator_agreement_tolerance = float(
        config["diagnostic_contract"][
            "cross_generator_numerical_agreement_tolerance_vehicles"
        ]
    )
    observation = base_config["observation_process"]
    ends = RPLUS.interval_end_seconds(
        observation["observation_start_seconds"],
        observation["observation_end_seconds"],
        observation["observation_interval_seconds"],
    )
    sensors = list(observation["sensor_order"])
    issue_summaries: dict[str, Any] = {}
    development_tolerance = float(
        base_config["development_rule"][
            "absolute_coverage_error_maximum_for_each_issue_and_component"
        ]
    )
    for issue in config["diagnostic_contract"]["issue_times_seconds"]:
        future = RPLUS.future_interval_mask(
            ends, issue_time_seconds=int(issue), evaluation_end_seconds=3600
        )[:, None]
        future = np.broadcast_to(future, (40, 3))
        prior_coverage: dict[str, Any] = {}
        same_coordinate_ltm_coverage: dict[str, Any] = {}
        paired_attribution: dict[str, Any] = {}
        loo_coverage: dict[str, Any] = {}
        for level in config["diagnostic_contract"]["coverage_levels"]:
            key = str(float(level))
            prior_coverage[key] = _coverage_partition(
                predictions,
                truths,
                coordinate_mask=future,
                constant_mask=constant,
                nominal_level=float(level),
            )
            same_coordinate_ltm_coverage[key] = _coverage_partition(
                predictions,
                ltm_truths,
                coordinate_mask=future,
                constant_mask=constant,
                nominal_level=float(level),
            )
            paired_attribution[key] = _paired_prior_attribution(
                predictions,
                truths,
                ltm_truths,
                coordinate_mask=future,
                constant_mask=constant,
                nominal_level=float(level),
                generator_agreement_tolerance=generator_agreement_tolerance,
            )
            for sensor_row in paired_attribution[key]["by_sensor"]:
                sensor_row["sensor"] = str(sensors[sensor_row.pop("sensor_index")])
            loo_coverage[key] = _loo_discrepancy_partition(
                residuals,
                coordinate_mask=future,
                constant_mask=constant,
                nominal_level=float(level),
            )
        nonconstant_errors = [
            abs(
                float(prior_coverage[str(float(level))][
                    "nonconstant_coordinate_coverage"
                ])
                - float(level)
            )
            for level in config["diagnostic_contract"]["coverage_levels"]
            if prior_coverage[str(float(level))]["nonconstant_coordinate_coverage"]
            is not None
        ]
        issue_summaries[str(issue)] = {
            "future_interval_count": int(np.count_nonzero(future[:, 0])),
            "prior_predictive_ctm_truth": prior_coverage,
            "prior_predictive_same_coordinate_ltm_truth": same_coordinate_ltm_coverage,
            "paired_prior_miss_attribution": paired_attribution,
            "loo_student_t_discrepancy": loo_coverage,
            "nonconstant_common_prior_within_existing_development_tolerance": bool(
                nonconstant_errors
                and max(nonconstant_errors) <= development_tolerance + 1e-12
            ),
        }
    coordinate_rows: list[dict[str, Any]] = []
    for time_index, end in enumerate(ends):
        for sensor_index, sensor in enumerate(sensors):
            coordinate_rows.append(
                {
                    "interval_end_seconds": int(end),
                    "sensor": str(sensor),
                    "prior_minimum_vehicles": float(prior_minimum[time_index, sensor_index]),
                    "prior_maximum_vehicles": float(prior_maximum[time_index, sensor_index]),
                    "prior_range_vehicles": float(prior_range[time_index, sensor_index]),
                    "prior_q05_vehicles": float(prior_quantiles[0, time_index, sensor_index]),
                    "prior_q10_vehicles": float(prior_quantiles[1, time_index, sensor_index]),
                    "prior_q90_vehicles": float(prior_quantiles[2, time_index, sensor_index]),
                    "prior_q95_vehicles": float(prior_quantiles[3, time_index, sensor_index]),
                    "numerically_constant_on_prior_bank": bool(constant[time_index, sensor_index]),
                    "development_truths": [
                        {
                            "profile_id": str(row["profile_id"]),
                            "ctm_vehicles": float(truths[index, time_index, sensor_index]),
                            "same_coordinate_ltm_vehicles": float(
                                ltm_truths[index, time_index, sensor_index]
                            ),
                            "ctm_minus_ltm_vehicles": float(
                                residuals[index, time_index, sensor_index]
                            ),
                            "generators_agree_numerically": bool(
                                abs(residuals[index, time_index, sensor_index])
                                <= generator_agreement_tolerance
                            ),
                            "ctm_in_80_interval": bool(
                                prior_quantiles[1, time_index, sensor_index]
                                <= truths[index, time_index, sensor_index]
                                <= prior_quantiles[2, time_index, sensor_index]
                            ),
                            "ltm_in_80_interval": bool(
                                prior_quantiles[1, time_index, sensor_index]
                                <= ltm_truths[index, time_index, sensor_index]
                                <= prior_quantiles[2, time_index, sensor_index]
                            ),
                            "ctm_in_90_interval": bool(
                                prior_quantiles[0, time_index, sensor_index]
                                <= truths[index, time_index, sensor_index]
                                <= prior_quantiles[3, time_index, sensor_index]
                            ),
                            "ltm_in_90_interval": bool(
                                prior_quantiles[0, time_index, sensor_index]
                                <= ltm_truths[index, time_index, sensor_index]
                                <= prior_quantiles[3, time_index, sensor_index]
                            ),
                        }
                        for index, row in enumerate(rows)
                    ],
                    "development_residuals_ctm_minus_ltm_vehicles": [
                        float(value)
                        for value in residuals[:, time_index, sensor_index]
                    ],
                    "residual_mean_vehicles": float(
                        np.mean(residuals[:, time_index, sensor_index])
                    ),
                    "residual_sample_standard_deviation_vehicles": float(
                        np.std(residuals[:, time_index, sensor_index], ddof=1)
                    ),
                }
            )
    return {
        "mechanism": mechanism,
        "profile_ids": [str(row["profile_id"]) for row in rows],
        "numerically_constant_prior_bank_coordinate_count_full_horizon": int(
            np.count_nonzero(constant)
        ),
        "residual_mean_absolute_vehicles_full_horizon": float(
            np.mean(np.abs(residuals))
        ),
        "residual_maximum_absolute_vehicles_full_horizon": float(
            np.max(np.abs(residuals))
        ),
        "issues": issue_summaries,
        "coordinate_diagnostics": coordinate_rows,
    }


def _accounting(
    config: Mapping[str, Any],
    prior_bank: Mapping[str, Any],
    truth_ltm_records: Sequence[Any],
    ctm_summaries: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    prior_budget = dict(prior_bank["accounting"]["budget_totals"])
    truth_budget = RPLUS._sum_budget_rows(
        [record.budget for record in truth_ltm_records]
    )
    ltm_budget = RPLUS._sum_budget_rows([prior_budget, truth_budget])
    ctm_budget = RPLUS._sum_budget_rows(
        [summary["budget"] for summary in ctm_summaries]
    )
    result = {
        "shared_prior_ltm_run_count": int(prior_bank["accounting"]["ltm_run_count"]),
        "same_coordinate_truth_ltm_run_count": len(truth_ltm_records),
        "ctm_reference_run_count": len(ctm_summaries),
        "total_ltm_run_count": int(prior_bank["accounting"]["ltm_run_count"])
        + len(truth_ltm_records),
        "total_traffic_run_count": int(prior_bank["accounting"]["ltm_run_count"])
        + len(truth_ltm_records)
        + len(ctm_summaries),
        "ltm_solver_steps": int(ltm_budget.get("solver_steps", 0)),
        "ltm_link_steps": int(ltm_budget.get("link_steps", 0)),
        "ctm_solver_steps": int(ctm_budget.get("solver_steps", 0)),
        "ctm_cell_updates": int(ctm_budget.get("ctm_cell_updates", 0)),
        "total_solver_steps": int(ltm_budget.get("solver_steps", 0))
        + int(ctm_budget.get("solver_steps", 0)),
        "ltm_budget_totals": ltm_budget,
        "ctm_budget_totals": ctm_budget,
    }
    expected = config["execution_budget"]
    if any(int(result[key]) != int(value) for key, value in expected.items()):
        raise RuntimeError("the realized RG diagnostic accounting differs")
    return result


def run_diagnostic(
    config: dict[str, Any],
    *,
    output_dir: Path,
    source_commit: str,
    server_execution_ack: str,
) -> dict[str, Any]:
    _require_server(config, server_execution_ack)
    validated = _validate_contract(copy.deepcopy(config))
    if not source_commit:
        raise ValueError("source commit must be specified")
    output_dir.mkdir(parents=True, exist_ok=False)
    log_path = output_dir / "run.log"
    summary_path = output_dir / "run-summary.json"
    started = time.perf_counter()
    result: dict[str, Any]
    with log_path.open("x", encoding="utf-8", newline="\n") as log_handle:
        _log(
            log_handle,
            "RUN_STARTED",
            experiment_id=config["experiment_id"],
            source_commit=source_commit,
        )
        try:
            physics = RPLUS.ServerPhysicsAdapter(
                validated["base_config"],
                server_execution_ack=RPLUS.SERVER_EXECUTION_ACK,
            )
            _log(log_handle, "FORMAL_V0_1_NEGATIVE_EVIDENCE_ADMITTED")
            prior_bank = RPLUS.build_common_prior_bank(validated["base"], physics)
            _log(
                log_handle,
                "COMMON_PRIOR_COMPLETED",
                ltm_run_count=prior_bank["accounting"]["ltm_run_count"],
            )
            diagnostic_rows: list[dict[str, Any]] = []
            truth_ltm_records: list[Any] = []
            ctm_summaries: list[Mapping[str, Any]] = []
            for reference in validated["references"]:
                ctm_counts, ctm_summary = physics.ctm_reference(
                    str(reference["truth_mechanism"]), reference["truth_normalized"]
                )
                truth_ltm = physics.exact_ltm_record(
                    str(reference["truth_mechanism"]), reference["truth_normalized"]
                )
                if not truth_ltm.physical_valid:
                    raise RPLUS.PhysicalInvalidity(
                        "a diagnostic same-coordinate LTM trajectory is invalid",
                        budget=truth_ltm.budget,
                    )
                truth_ltm_records.append(truth_ltm)
                ctm_summaries.append(ctm_summary)
                diagnostic_rows.append(
                    {
                        "reference_id": str(reference["reference_id"]),
                        "profile_id": str(reference["profile"]["profile_id"]),
                        "truth_mechanism": str(reference["truth_mechanism"]),
                        "reference_ordinal": int(reference["reference_ordinal"]),
                        "ctm_counts": np.asarray(ctm_counts, dtype=np.float64),
                        "ltm_truth_counts": np.asarray(
                            truth_ltm.observations, dtype=np.float64
                        ),
                    }
                )
                _log(
                    log_handle,
                    "RG_REFERENCE_DIAGNOSTIC_COMPLETED",
                    reference_id=str(reference["reference_id"]),
                )
            mechanisms: dict[str, Any] = {}
            for mechanism in RPLUS.MECHANISMS:
                rows = sorted(
                    [
                        row
                        for row in diagnostic_rows
                        if row["truth_mechanism"] == mechanism
                    ],
                    key=lambda row: int(row["reference_ordinal"]),
                )
                prior_predictions = np.stack(
                    [
                        record.observations
                        for record in prior_bank["records_by_mechanism"][mechanism]
                    ],
                    axis=0,
                )
                mechanisms[mechanism] = analyze_mechanism(
                    config,
                    validated["base_config"],
                    mechanism=mechanism,
                    prior_predictions=prior_predictions,
                    reference_rows=rows,
                )
            paired_results = [
                mechanisms[mechanism]["issues"][str(issue)][
                    "paired_prior_miss_attribution"
                ][str(float(level))]
                for mechanism in RPLUS.MECHANISMS
                for issue in config["diagnostic_contract"]["issue_times_seconds"]
                for level in config["diagnostic_contract"]["coverage_levels"]
            ]
            ltm_prior_miss_observed = any(
                row["same_coordinate_ltm_missed_count"] > 0
                for row in paired_results
            )
            generator_only_miss_observed = any(
                row["miss_attribution_counts"]["ltm_covered_ctm_missed"] > 0
                for row in paired_results
            )
            prior_bank_constant_generator_disagreement_observed = any(
                row["prior_bank_constant_generator_disagreement_count"] > 0
                for row in paired_results
            )
            accounting = _accounting(
                config, prior_bank, truth_ltm_records, ctm_summaries
            )
            result = {
                "schema_version": config["schema_version"],
                "experiment_id": config["experiment_id"],
                "scientific_role": config["scientific_role"],
                "source_commit": source_commit,
                "status": COMPLETED_STATUS,
                "host_environment": {
                    "hostname": socket.gethostname(),
                    "operating_system": platform.system(),
                    "machine": platform.machine(),
                    "logical_cpu_count": os.cpu_count(),
                    "python_version": platform.python_version(),
                    "numpy_version": np.__version__,
                    "scipy_version": package_version("scipy"),
                    "linear_algebra_thread_environment": {
                        key: os.environ.get(key)
                        for key in (
                            "OMP_NUM_THREADS",
                            "OPENBLAS_NUM_THREADS",
                            "MKL_NUM_THREADS",
                        )
                    },
                },
                "formal_v0_1_evidence": {
                    "status": validated["formal"]["status"],
                    "source_commit": validated["formal"]["source_commit"],
                    "validation_started": False,
                    "validation_profiles_consumed": False,
                },
                "mechanisms": mechanisms,
                "decision_diagnostic": {
                    "same_coordinate_ltm_prior_misses_observed": ltm_prior_miss_observed,
                    "ltm_covered_ctm_missed_observed": generator_only_miss_observed,
                    "prior_bank_constant_generator_disagreement_observed": prior_bank_constant_generator_disagreement_observed,
                    "common_prior_or_parameter_predictive_revision_trigger_observed": ltm_prior_miss_observed,
                    "cross_generator_discrepancy_revision_trigger_observed": (
                        generator_only_miss_observed
                        or prior_bank_constant_generator_disagreement_observed
                    ),
                    "loo_student_t_diagnostic_is_exploratory": True,
                    "primary_future_state_estimand_keeps_all_coordinates": True,
                    "qualification_thresholds_changed": False,
                    "rw_traffic_or_observations_generated": False,
                    "rw_profiles_consumed": False,
                },
                "accounting": accounting,
                "claim_boundary": config["claim_boundary"],
            }
            _log(log_handle, "DIAGNOSTIC_COMPLETED", status=COMPLETED_STATUS)
        except Exception as exc:
            physical = isinstance(exc, RPLUS.PhysicalInvalidity)
            result = {
                "schema_version": config["schema_version"],
                "experiment_id": config["experiment_id"],
                "source_commit": source_commit,
                "status": (
                    "PHYSICAL_INVALIDITY" if physical else "TECHNICAL_INVALIDITY"
                ),
                "error_type": type(exc).__name__,
                "error": str(exc),
                "claim_boundary": config["claim_boundary"],
            }
            _log(
                log_handle,
                "RUN_FAILED",
                status=result["status"],
                error_type=result["error_type"],
                error=result["error"],
            )
        result["elapsed_wall_seconds"] = float(time.perf_counter() - started)
        _write_json(summary_path, result)
        _log(log_handle, "FINAL", status=result["status"])
    return result


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--contract-preflight-only", action="store_true")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--source-commit")
    parser.add_argument("--server-execution-ack")
    return parser.parse_args(list(argv))


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(sys.argv[1:] if argv is None else argv)
    config = json.loads(args.config.read_text(encoding="utf-8"))
    if args.contract_preflight_only:
        print(_compact_json(contract_preflight(config)))
        return 0
    if args.output_dir is None or args.source_commit is None or args.server_execution_ack is None:
        raise SystemExit(
            "--output-dir, --source-commit and --server-execution-ack are required"
        )
    result = run_diagnostic(
        config,
        output_dir=args.output_dir,
        source_commit=args.source_commit,
        server_execution_ack=args.server_execution_ack,
    )
    print(
        _compact_json(
            {
                "status": result["status"],
                "output_dir": str(args.output_dir),
                "summary_path": str(args.output_dir / "run-summary.json"),
            }
        )
    )
    return 0 if result["status"] == COMPLETED_STATUS else 2


if __name__ == "__main__":
    raise SystemExit(main())

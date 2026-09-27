"""Server-only prospective crossed R+ diagnostic at the 2100-s issue time.

This is new synthetic development evidence, not a rerun or replacement of the
formal R+ experiment. QMC trajectories are shared across the four observation
realizations within each conditioned mechanism. No 2700-s or RW method path is
reachable from this driver.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Callable, Mapping, Sequence

import numpy as np
from scipy.stats import poisson, qmc


ROOT = Path(__file__).resolve().parents[2]
QMC_PATH = ROOT / "scripts/experiments/reference_t1_rplus_rg_2100_qmc_v01.py"
POISSON_PATH = ROOT / "scripts/experiments/reweight_t1_rplus_rg_2100_qmc_poisson_v01.py"
CONFIG_PATH = ROOT / "configs/physics/t1_probabilistic_rplus_rg5_rw8_v0.1.json"
SERVER_ACK = "ACK_SERVER_ONLY_T1_RPLUS_PROSPECTIVE_CROSSED_2100_V01"
ISSUE = 2100
COORDINATE = np.asarray((11 / 32, 21 / 32, 15 / 32), dtype=np.float64)
WINDOWS = (("EARLY", 2160, 2400), ("RECOVERY", 2220, 2760), ("LATE", 3180, 3300))
QUANTILES = np.asarray((0.05, 0.10, 0.50, 0.90, 0.95))
BATCH_SIZE = 4096


def _load_module(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


QMC = _load_module("t1_crossed_qmc_source_v01", QMC_PATH)
POISSON = _load_module("t1_crossed_poisson_source_v01", POISSON_PATH)
RPLUS = QMC.RPLUS


def preflight() -> dict[str, Any]:
    """Validate the reused physics contract without evolving traffic."""

    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    validated = RPLUS._validate_contract(config)
    if tuple(RPLUS.MECHANISMS) != (
        "SUPPLY_LOSS", "FLOW_EQUIVALENT_DEMAND_CONTRACTION"
    ) or tuple(config["observation_process"]["sensor_delay_seconds"]) != (0, 60, 120):
        raise ValueError("the conditioned mechanisms or sensor delays differ")
    if config["observation_process"]["likelihood_for_all_methods"] != (
        "ANSCOMBE_TRANSFORMED_UNIT_VARIANCE_GAUSSIAN"
    ):
        raise ValueError("the source Anscombe likelihood differs")
    return {"config": config, "validated": validated}


def inverse_poisson_counts(
    means: np.ndarray, uniforms: np.ndarray, retained: np.ndarray
) -> np.ndarray:
    """Common-uniform inverse-Poisson counts; missing slots remain hidden."""

    rates = np.asarray(means, dtype=np.float64)
    draws = np.asarray(uniforms, dtype=np.float64)
    keep = np.asarray(retained, dtype=bool)
    if (
        rates.shape != (40, 3) or draws.shape != rates.shape or keep.shape != rates.shape
        or not np.all(np.isfinite(rates)) or np.any(rates < 0.0)
        or not np.all(np.isfinite(draws)) or np.any(draws < 0.0) or np.any(draws >= 1.0)
    ):
        raise ValueError("inverse-Poisson inputs differ from the 40-by-3 observation contract")
    result = np.full(rates.shape, np.nan, dtype=np.float64)
    selected = draws[keep]
    result[keep] = np.where(
        selected == 0.0, 0.0, poisson.ppf(selected, rates[keep])
    )
    if not np.all(np.isfinite(result[keep])):
        raise ValueError("the inverse-Poisson map produced invalid counts")
    return result


def shared_observation_packets(
    config: Mapping[str, Any], truths: Mapping[tuple[int, str], np.ndarray]
) -> dict[tuple[int, str, int], Any]:
    """Make eight 2100-s packets using one mask and two common-uniform arrays."""

    observation = config["observation_process"]
    missingness = observation["missingness"]
    retained = RPLUS.mcar_retained_mask(
        total_slots_per_sensor=int(missingness["total_slots_per_sensor"]),
        sensor_count=len(observation["sensor_order"]),
        missing_slots_per_sensor=int(missingness["missing_slots_per_sensor"]),
        seed=np.random.SeedSequence([2026092702, 1]),
    )
    ends = RPLUS.interval_end_seconds(
        observation["observation_start_seconds"],
        observation["observation_end_seconds"],
        observation["observation_interval_seconds"],
    )
    visible = RPLUS.availability_mask(
        retained, interval_ends_seconds=ends,
        sensor_delay_seconds=observation["sensor_delay_seconds"],
        issue_time_seconds=ISSUE,
    )
    if np.count_nonzero(visible) < int(missingness["minimum_available_slots_at_2100"]):
        raise ValueError("the common missingness realization leaves too few visible slots")
    packets = {}
    for realization in (0, 1):
        uniforms = np.random.default_rng(
            np.random.SeedSequence([2026092702, 2, realization])
        ).random((40, 3))
        for mechanism_index, mechanism in enumerate(RPLUS.MECHANISMS):
            for generator in ("CTM", "LTM"):
                counts = inverse_poisson_counts(
                    truths[(mechanism_index, generator)], uniforms, retained
                )
                packets[(mechanism_index, generator, realization)] = (
                    RPLUS.assimilation_packet(mechanism, ISSUE, counts, visible)
                )
    return packets


def sobol_points(mechanism_index: int, batch_index: int, *, exponent: int = 12) -> np.ndarray:
    seed = np.random.default_rng(
        np.random.SeedSequence([2026092703, int(mechanism_index), int(batch_index)])
    )
    return np.round(qmc.Sobol(d=3, scramble=True, seed=seed).random_base2(m=exponent), 12)


def qmc_trajectory_batch(
    mechanism_index: int, batch_index: int,
    evaluator: Callable[[np.ndarray], Any], *, exponent: int = 12,
) -> dict[str, Any]:
    """Solve one mechanism-specific trajectory bank before receiving any packet."""

    parameters = sobol_points(mechanism_index, batch_index, exponent=exponent)
    calls = RPLUS.ForwardCallBudget(
        evaluator, total_cap=len(parameters), phase_caps={"QMC_2100": len(parameters)}
    )
    predictions = RPLUS._evaluate_parameter_batch(calls, parameters, phase="QMC_2100")
    budget = calls.summary()
    if budget["request_count"] != len(parameters):
        raise ValueError("the QMC forward-request count differs")
    return {"parameters": parameters, "predictions": predictions, "budget": budget}


def es_mda_2100(
    config: Mapping[str, Any], packet: Any, prior_parameters: np.ndarray,
    prior_records: Sequence[Any], evaluator: Callable[[np.ndarray], Any],
) -> dict[str, Any]:
    """Three original ES-MDA updates and one prediction, with no later issue path."""

    ensemble = np.asarray(prior_parameters, dtype=np.float64).copy()
    if ensemble.shape != (512, 3) or packet.issue_time_seconds != ISSUE:
        raise ValueError("the ES-MDA prior or issue time differs")
    method = next(row for row in config["methods"] if row["method_id"] == "ES_MDA")
    calls = RPLUS.ForwardCallBudget(
        evaluator, total_cap=2048,
        phase_caps={"ISSUE_2100_INFERENCE": 1536, "ISSUE_2100_PREDICTION": 512},
        initial_cache=RPLUS.prior_trajectory_cache(prior_parameters, prior_records),
    )
    for stage, inflation in enumerate(method["issue_2100_inflation_factors"]):
        predictions = RPLUS._evaluate_parameter_batch(
            calls, ensemble, phase="ISSUE_2100_INFERENCE"
        )
        ensemble = RPLUS.es_mda_update(
            ensemble, RPLUS.packet_predictions(predictions, packet), packet,
            inflation_factor=float(inflation),
            rng=np.random.default_rng(
                np.random.SeedSequence([2026092711, ISSUE, 11, stage])
            ),
        )
    posterior = RPLUS._evaluate_parameter_batch(
        calls, ensemble, phase="ISSUE_2100_PREDICTION"
    )
    budget = calls.summary()
    if budget["phase_request_count"] != {
        "ISSUE_2100_INFERENCE": 1536, "ISSUE_2100_PREDICTION": 512
    }:
        raise ValueError("the 2100-s ES-MDA request schedule differs")
    return {"parameters": ensemble, "predictions": posterior, "budget": budget}


def weighted_crps(
    draws: np.ndarray, weights: np.ndarray, target: np.ndarray
) -> np.ndarray:
    """Weighted empirical CRPS, with posterior points on the first axis."""

    samples = np.asarray(draws, dtype=np.float64)
    truth = np.asarray(target, dtype=np.float64)
    weight = np.asarray(weights, dtype=np.float64)
    if (
        samples.ndim < 1 or samples.shape[1:] != truth.shape
        or weight.shape != (samples.shape[0],) or samples.shape[0] < 1
        or not np.all(np.isfinite(samples)) or not np.all(np.isfinite(truth))
        or not np.all(np.isfinite(weight)) or np.any(weight < 0.0)
        or not np.isclose(np.sum(weight), 1.0, rtol=0.0, atol=1e-10)
    ):
        raise ValueError("weighted CRPS inputs differ")
    flat = samples.reshape(samples.shape[0], -1)
    flat_truth = truth.reshape(-1)
    order = np.argsort(flat, axis=0, kind="stable")
    sorted_draws = np.take_along_axis(flat, order, axis=0)
    sorted_weights = weight[order]
    cumulative_weight_before = np.cumsum(sorted_weights, axis=0) - sorted_weights
    weighted_values = sorted_weights * sorted_draws
    cumulative_value_before = np.cumsum(weighted_values, axis=0) - weighted_values
    pair_term = np.sum(
        sorted_weights * (
            sorted_draws * cumulative_weight_before - cumulative_value_before
        ), axis=0,
    )
    first_term = np.sum(weight[:, None] * np.abs(flat - flat_truth[None, :]), axis=0)
    return np.maximum(first_term - pair_term, 0.0).reshape(truth.shape)


def score_posterior(
    config: Mapping[str, Any], mechanism: str, parameters: np.ndarray,
    predictions: np.ndarray, weights: np.ndarray, truth: np.ndarray,
) -> dict[str, Any]:
    """Score only after posterior weights and predictions are fixed."""

    points = np.asarray(parameters, dtype=np.float64)
    forecast = np.asarray(predictions, dtype=np.float64)
    actual = np.asarray(truth, dtype=np.float64)
    if points.shape != (len(weights), 3) or forecast.shape != (len(weights), 40, 3) or actual.shape != (40, 3):
        raise ValueError("posterior scoring arrays differ")
    ends = RPLUS.interval_end_seconds(1200, 3600, 60)
    future = RPLUS.future_interval_mask(
        ends, issue_time_seconds=ISSUE, evaluation_end_seconds=3600
    )
    normalizers = np.asarray(
        config["estimands"]["scoring_contract"][
            "future_state_normalization_vehicles_per_60_seconds_by_sensor"
        ], dtype=np.float64,
    )
    recovery_times = RPLUS.recovery_target_times(
        config, candidate_mechanism=mechanism, issue_time_seconds=ISSUE
    )
    component_draws = {
        "FUTURE_TRAFFIC_STATE": forecast[:, future, :] / normalizers[None, None, :],
        "EVENT_SEVERITY": points[:, 0],
        "RECOVERY_TRAJECTORY": np.stack(
            [RPLUS.recovery_factor(mechanism, point, recovery_times) for point in points]
        ),
    }
    component_truth = {
        "FUTURE_TRAFFIC_STATE": actual[future, :] / normalizers[None, :],
        "EVENT_SEVERITY": COORDINATE[0],
        "RECOVERY_TRAJECTORY": RPLUS.recovery_factor(mechanism, COORDINATE, recovery_times),
    }
    components = {
        name: float(np.mean(weighted_crps(draws, weights, np.asarray(component_truth[name]))))
        for name, draws in component_draws.items()
    }
    windows = {}
    for name, first, last in (("ALL_FUTURE", 2160, 3600), *WINDOWS):
        mask = (ends >= first) & (ends <= last)
        predicted = forecast[:, mask, :].reshape(len(weights), -1)
        target = actual[mask, :].reshape(-1)
        quantiles = QMC.weighted_quantiles(predicted, weights)
        levels = {}
        for label, lower_index, upper_index in (("80", 1, 3), ("90", 0, 4)):
            lower, upper = quantiles[lower_index], quantiles[upper_index]
            outside = np.maximum(np.maximum(lower - target, target - upper), 0.0)
            levels[label] = {
                "covered_target_count": int(np.count_nonzero(outside == 0.0)),
                "target_count": int(target.size),
                "mean_width_vehicles": float(np.mean(upper - lower)),
                "max_outside_distance_vehicles": float(np.max(outside)),
            }
        windows[name] = {
            "target_count": int(target.size),
            "crps_vehicles": float(np.mean(weighted_crps(predicted, weights, target))),
            "quantiles_vehicles": quantiles.tolist(),
            "intervals": levels,
        }
    return {
        "component_crps": components,
        "three_component_mean_crps": float(np.mean(list(components.values()))),
        "windows": windows,
    }


def weighted_qmc(packet: Any, trajectories: Mapping[str, Any], *, likelihood: str) -> dict[str, Any]:
    predictions = trajectories["predictions"]
    if likelihood == "ANSCOMBE":
        log_likelihood = RPLUS._packet_log_likelihoods(predictions, packet)
        weights, diagnostics = QMC._weights(log_likelihood)
    elif likelihood == "POISSON":
        log_likelihood = POISSON.exact_poisson_log_likelihood(
            predictions, np.asarray(packet.flat_indices),
            POISSON.visible_integer_counts(packet),
        )
        weights, diagnostics = POISSON.normalized_poisson_weights(log_likelihood)
    else:
        raise ValueError("the QMC likelihood differs")
    return {"weights": weights, "diagnostics": diagnostics}


def run_study(admitted: Mapping[str, Any], output_dir: Path) -> dict[str, Any]:
    """Evaluate four new truths and eight observation panels on one server."""

    config = admitted["config"]
    physics = RPLUS.ServerPhysicsAdapter(
        config, server_execution_ack=config["execution_policy"]["required_server_acknowledgement"]
    )
    truths = {}
    truth_budget = {}
    with (output_dir / "run.log").open("x", encoding="utf-8") as log:
        for mechanism_index, mechanism in enumerate(RPLUS.MECHANISMS):
            ctm, ctm_summary = physics.ctm_reference(mechanism, COORDINATE)
            ltm = physics.exact_ltm_record(mechanism, COORDINATE)
            if not ltm.physical_valid:
                raise RPLUS.PhysicalInvalidity("a crossed LTM truth is physically invalid")
            truths[(mechanism_index, "CTM")] = ctm
            truths[(mechanism_index, "LTM")] = ltm.observations
            truth_budget[mechanism] = {"CTM": ctm_summary["budget"], "LTM": ltm.budget}
            log.write(f"TRUTH_COMPLETED {mechanism}\n")
            log.flush()
        np.savez_compressed(
            output_dir / "truths.npz",
            **{
                f"mechanism_{index}_{generator.lower()}": truths[(index, generator)]
                for index in range(2) for generator in ("CTM", "LTM")
            },
        )
        packets = shared_observation_packets(config, truths)
        np.savez_compressed(
            output_dir / "visible-observations.npz",
            visible_flat_indices=np.asarray(packets[(0, "CTM", 0)].flat_indices),
            **{
                f"mechanism_{index}_{generator.lower()}_noise_{realization}":
                    POISSON.visible_integer_counts(
                        packets[(index, generator, realization)]
                    )
                for index in range(2) for generator in ("CTM", "LTM")
                for realization in (0, 1)
            },
        )
        prior = RPLUS.build_common_prior_bank(admitted["validated"], physics)
        log.write("COMMON_PRIOR_COMPLETED\n")
        log.flush()
        batches = {}
        for mechanism_index, mechanism in enumerate(RPLUS.MECHANISMS):
            evaluator = physics.conditioned_ltm_evaluator(mechanism)
            for batch_index in (0, 1):
                batch = qmc_trajectory_batch(mechanism_index, batch_index, evaluator)
                batches[(mechanism_index, batch_index)] = batch
                np.savez_compressed(
                    output_dir / f"qmc-mechanism-{mechanism_index}-batch-{batch_index}.npz",
                    parameters=batch["parameters"], interval_counts=batch["predictions"],
                )
                log.write(f"QMC_BATCH_COMPLETED {mechanism} {batch_index}\n")
                log.flush()
        cells = []
        es_budgets = []
        for mechanism_index, mechanism in enumerate(RPLUS.MECHANISMS):
            evaluator = physics.conditioned_ltm_evaluator(mechanism)
            for generator in ("CTM", "LTM"):
                for realization in (0, 1):
                    packet = packets[(mechanism_index, generator, realization)]
                    actual = truths[(mechanism_index, generator)]
                    es = es_mda_2100(
                        config, packet, prior["parameters"],
                        prior["records_by_mechanism"][mechanism], evaluator,
                    )
                    np.savez_compressed(
                        output_dir / f"es-mda-mechanism-{mechanism_index}-{generator.lower()}-noise-{realization}.npz",
                        parameters=es["parameters"], interval_counts=es["predictions"],
                    )
                    es_budgets.append(es["budget"])
                    methods = {"ES_MDA": score_posterior(
                        config, mechanism, es["parameters"], es["predictions"],
                        np.full(512, 1 / 512), actual,
                    )}
                    methods["ES_MDA"]["forward_accounting"] = es["budget"]
                    for batch_index in (0, 1):
                        batch = batches[(mechanism_index, batch_index)]
                        for likelihood in ("ANSCOMBE", "POISSON"):
                            weighted = weighted_qmc(packet, batch, likelihood=likelihood)
                            method_key = f"{likelihood}_QMC_BATCH_{batch_index}"
                            methods[method_key] = score_posterior(
                                config, mechanism, batch["parameters"], batch["predictions"],
                                weighted["weights"], actual,
                            )
                            methods[method_key]["importance"] = weighted["diagnostics"]
                    batch_spread = {}
                    for likelihood in ("ANSCOMBE", "POISSON"):
                        first = methods[f"{likelihood}_QMC_BATCH_0"]
                        second = methods[f"{likelihood}_QMC_BATCH_1"]
                        batch_spread[likelihood] = {
                            "component_crps_max_abs_difference": float(max(
                                abs(first["component_crps"][name] - second["component_crps"][name])
                                for name in first["component_crps"]
                            )),
                            "window_quantile_max_abs_difference_vehicles": {
                                name: float(np.max(np.abs(
                                    np.asarray(first["windows"][name]["quantiles_vehicles"])
                                    - np.asarray(second["windows"][name]["quantiles_vehicles"])
                                )))
                                for name in first["windows"]
                            },
                        }
                    cells.append({
                        "mechanism": mechanism, "truth_generator": generator,
                        "noise_realization": realization,
                        "visible_observation_count": len(packet.flat_indices),
                        "methods": methods,
                        "qmc_batch_spread": batch_spread,
                    })
                    log.write(f"CELL_COMPLETED {mechanism} {generator} {realization}\n")
                    log.flush()
    return {
        "status": "PROSPECTIVE_CROSSED_DEVELOPMENT_DIAGNOSTIC_COMPLETED",
        "role": "SYNTHETIC_DEVELOPMENT_NOT_FORMAL_RPLUS_OR_RW",
        "issue_time_seconds": ISSUE,
        "truth_coordinate_normalized": COORDINATE.tolist(),
        "truth_budget": truth_budget,
        "prior_accounting": prior["accounting"],
        "qmc_forward_accounting": [
            {"mechanism": RPLUS.MECHANISMS[index], "batch_index": batch,
             **batches[(index, batch)]["budget"]}
            for index in range(2) for batch in (0, 1)
        ],
        "es_mda_forward_accounting": es_budgets,
        "cells": cells,
        "qmc_ltm_request_cap": 16384,
        "es_mda_ltm_request_cap": 16384,
        "prior_ltm_run_cap": 1024,
        "ctm_truth_count": 2,
        "ltm_truth_count": 2,
        "issue_2700_run_count": 0,
        "rw_run_count": 0,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--server-ack", default="")
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args(argv)
    admitted = preflight()
    if args.preflight:
        print(json.dumps({
            "status": "ZERO_TRAFFIC_PREFLIGHT_PASSED",
            "coordinate_normalized": COORDINATE.tolist(),
            "issue_time_seconds": ISSUE,
            "maximum_ltm_requests_excluding_truth": 33792,
            "new_ctm_truths": 2, "new_ltm_truths": 2,
            "issue_2700_run_count": 0, "rw_run_count": 0,
        }, sort_keys=True))
        return 0
    if args.output_dir is None:
        parser.error("--output-dir is required")
    if args.server_ack != SERVER_ACK:
        raise RuntimeError("the exact server acknowledgement is required")
    RPLUS._require_server_execution(
        admitted["config"], admitted["config"]["execution_policy"]["required_server_acknowledgement"]
    )
    args.output_dir.mkdir(parents=True, exist_ok=False)
    result = run_study(admitted, args.output_dir)
    (args.output_dir / "summary.json").write_text(
        json.dumps(RPLUS._json_ready(result), ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"status": result["status"], "cells": len(result["cells"])}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

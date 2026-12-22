#!/usr/bin/env python3
"""Run the frozen downstream-only T1 mechanism counterexample."""

from __future__ import annotations

import argparse
import importlib.util
import json
import platform
import socket
import sys
import time
from pathlib import Path
from types import ModuleType
from typing import Any, TextIO

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

DEFAULT_CONFIG = (
    ROOT
    / "configs"
    / "physics"
    / "t1_downstream_only_upstream_observation_necessity_counterexample_v0.1.json"
)
PARENT_RUNNER_PATH = (
    ROOT
    / "scripts"
    / "experiments"
    / "run_t1_supply_demand_mechanism_confusion_v02.py"
)


def _load_module(name: str, path: Path) -> ModuleType:
    specification = importlib.util.spec_from_file_location(name, path)
    if specification is None or specification.loader is None:
        raise ImportError(f"cannot load module from {path}")
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


PARENT_RUNNER = _load_module("t1_mechanism_parent_v02", PARENT_RUNNER_PATH)
MECHANISM_SUPPLY = PARENT_RUNNER.MECHANISM_SUPPLY
MECHANISM_DEMAND = PARENT_RUNNER.MECHANISM_DEMAND
MECHANISMS = (MECHANISM_SUPPLY, MECHANISM_DEMAND)
SOURCE_SENSOR_ORDER = tuple(PARENT_RUNNER.SENSOR_ORDER)
DOWNSTREAM_SENSOR_ORDER = (
    "PRIMARY_SINK_DISCHARGE",
    "BYPASS_SINK_DISCHARGE",
    "DIVERGE_PRIMARY_MOVEMENT",
)


class DownstreamMaskView:
    """Read-only column view of the already realised parent sparse mask."""

    def __init__(self, source_mask: Any, source_column_indices: tuple[int, ...]):
        self.source_mask = source_mask
        self.source_column_indices = tuple(source_column_indices)

    @property
    def identification_status(self) -> str:
        return str(self.source_mask.identification_status)

    @property
    def realised_observed_fraction(self) -> float:
        observed = self.observed_array()
        return float(np.count_nonzero(observed) / observed.size)

    def observed_array(self) -> np.ndarray:
        return np.asarray(self.source_mask.observed_array(), dtype=bool)[
            :, self.source_column_indices
        ].copy()

    def delay_array(self) -> np.ndarray:
        return np.asarray(self.source_mask.delay_array(), dtype=np.int64)[
            :, self.source_column_indices
        ].copy()

    def available_by(self, issue_step: int) -> np.ndarray:
        return np.asarray(
            self.source_mask.available_by(issue_step), dtype=bool
        )[:, self.source_column_indices].copy()


def _compact_json(value: Any) -> str:
    def numpy_scalar(item: Any) -> Any:
        if isinstance(item, np.generic):
            return item.item()
        raise TypeError(f"unsupported JSON value: {type(item).__name__}")

    return json.dumps(
        value,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
        default=numpy_scalar,
    )


def _write_json(path: Path, value: Any) -> None:
    path.write_text(_compact_json(value) + "\n", encoding="utf-8")


def _log(handle: TextIO, event: str, **fields: Any) -> None:
    handle.write(_compact_json({"event": event, **fields}) + "\n")
    handle.flush()


def _require_server_execution(
    config: dict[str, Any], server_execution_ack: str
) -> None:
    policy = config["execution_policy"]
    if platform.system() != policy["required_operating_system"]:
        raise RuntimeError("traffic evolution is restricted to the declared server OS")
    if server_execution_ack != policy["required_server_acknowledgement"]:
        raise RuntimeError("the explicit server-execution acknowledgement is absent")


def _parent_config(config: dict[str, Any]) -> dict[str, Any]:
    path = ROOT / config["reuse_contract"]["parent_config_path"]
    return json.loads(path.read_text(encoding="utf-8"))


def _expected_budget(
    config: dict[str, Any], *, include_stage_b: bool
) -> dict[str, Any]:
    candidate_count = int(config["reuse_contract"]["candidate_count"])
    reference_count = len(MECHANISMS) if include_stage_b else 0
    steps = int(config["reuse_contract"]["simulation"]["duration_seconds"])
    bins = int(config["observation_operator"]["expected_time_bin_count"])
    sensors = int(config["observation_operator"]["sensor_count"])
    cell_width = float(config["reuse_contract"]["stage_b_cell_width_m"])
    ctm_cells = 5 * int(round(500.0 / cell_width))
    full_slots = sum(
        int(value)
        for value in config["information_designs"]["full_zero_delay_reference"][
            "expected_available_slot_count_by_issue_time"
        ].values()
    )
    sparse_slots = sum(
        int(value)
        for value in config["information_designs"]["sparse_async"][
            "expected_available_slot_count_by_issue_time"
        ].values()
    )
    ltm_steps = candidate_count * steps
    ctm_steps = reference_count * steps
    internal_full = len(MECHANISMS) * candidate_count * full_slots
    internal_sparse = len(MECHANISMS) * candidate_count * sparse_slots
    external_full = reference_count * candidate_count * full_slots
    external_sparse = reference_count * candidate_count * sparse_slots
    return {
        "reference_ctm_run_count": reference_count,
        "candidate_ltm_run_count": candidate_count,
        "total_run_count": candidate_count + reference_count,
        "solver_steps_per_run": steps,
        "total_solver_steps": ltm_steps + ctm_steps,
        "ltm_solver_steps": ltm_steps,
        "ltm_link_count": 5,
        "ltm_link_steps": 5 * ltm_steps,
        "ltm_sending_and_receiving_evaluations": 10 * ltm_steps,
        "ltm_internal_node_steps": 2 * ltm_steps,
        "ltm_external_boundary_steps": 4 * ltm_steps,
        "ctm_solver_steps": ctm_steps,
        "ctm_cell_width_m": cell_width,
        "ctm_cell_count_per_run": ctm_cells,
        "ctm_cell_updates": ctm_cells * ctm_steps,
        "ctm_internal_node_steps": 2 * ctm_steps,
        "ctm_external_boundary_steps": 4 * ctm_steps,
        "total_internal_node_steps": 2 * (ltm_steps + ctm_steps),
        "total_external_boundary_steps": 4 * (ltm_steps + ctm_steps),
        "generated_minute_candidate_cells": candidate_count * bins * sensors,
        "generated_minute_reference_cells": reference_count * bins * sensors,
        "generated_minute_total_cells": (
            candidate_count + reference_count
        )
        * bins
        * sensors,
        "internal_full_information_candidate_cell_checks": internal_full,
        "internal_sparse_async_candidate_cell_checks": internal_sparse,
        "external_full_information_candidate_cell_checks": external_full,
        "external_sparse_async_candidate_cell_checks": external_sparse,
        "total_candidate_cell_checks": (
            internal_full + internal_sparse + external_full + external_sparse
        ),
        "traffic_random_seed_count": 0,
        "mask_seed_count": 1,
    }


def _validate_contract(
    config: dict[str, Any],
) -> tuple[
    dict[str, Any],
    list[dict[str, Any]],
    dict[str, int],
    dict[str, Any],
    Any,
    DownstreamMaskView,
]:
    reuse = config["reuse_contract"]
    parent = _parent_config(config)
    if parent["experiment_id"] != reuse["parent_experiment_id"]:
        raise ValueError("parent experiment identifier differs from the frozen source")
    if parent["schema_version"] != reuse["parent_schema_version"]:
        raise ValueError("parent schema version differs from the frozen source")
    if config["execution_policy"]["allowed_output_files"] != [
        "run.log",
        "run-summary.json",
    ]:
        raise ValueError("allowed outputs differ from the compact artifact contract")

    candidates, targets, base_config, source_mask = PARENT_RUNNER._validate_contract(
        parent
    )
    if len(candidates) != int(reuse["candidate_count"]):
        raise ValueError("the reused candidate count differs")
    if parent["mechanism_library"]["mechanism_order"] != reuse["mechanism_order"]:
        raise ValueError("the reused mechanism order differs")
    if (
        parent["mechanism_library"]["target_candidate_ids"]
        != reuse["target_candidate_ids"]
    ):
        raise ValueError("the reused target identifiers differ")
    if (
        parent["generators"]["stage_a_candidate_library"]["solver"]
        != reuse["stage_a_solver"]
    ):
        raise ValueError("the reused Stage A solver differs")
    if (
        parent["generators"]["stage_b_external_references"]["solver"]
        != reuse["stage_b_solver"]
        or float(
            parent["generators"]["stage_b_external_references"]["cell_width_m"]
        )
        != float(reuse["stage_b_cell_width_m"])
    ):
        raise ValueError("the reused Stage B solver or CTM grid differs")
    if parent["simulation"] != reuse["simulation"]:
        raise ValueError("the reused simulation clock differs")
    if parent["issue_times_seconds"] != reuse["issue_times_seconds"]:
        raise ValueError("the reused issue times differ")
    if (
        parent["issue_step_indices_relative_to_first_measurement_end"]
        != reuse["issue_step_indices_relative_to_first_measurement_end"]
    ):
        raise ValueError("the reused issue-time indices differ")
    if config["issue_times_seconds"] != reuse["issue_times_seconds"]:
        raise ValueError("the downstream issue times differ from the parent")
    if (
        config["issue_step_indices_relative_to_first_measurement_end"]
        != reuse["issue_step_indices_relative_to_first_measurement_end"]
    ):
        raise ValueError("the downstream issue-time indices differ from the parent")
    if (
        float(parent["compatibility"]["absolute_tolerance_vehicles"])
        != float(reuse["absolute_tolerance_vehicles"])
        or float(config["compatibility"]["absolute_tolerance_vehicles"])
        != float(reuse["absolute_tolerance_vehicles"])
    ):
        raise ValueError("the reused half-vehicle tolerance differs")
    if parent["physical_validity"] != reuse["physical_validity"]:
        raise ValueError("the reused physical-validity contract differs")

    source_sparse = reuse["source_sparse_mask"]
    parent_sparse = parent["information_designs"]["sparse_async"]
    for key in (
        "mechanism",
        "observed_fraction",
        "seed",
        "delay_steps",
        "delay_step_seconds",
        "expected_observed_slot_count",
        "expected_observed_slot_count_by_sensor",
    ):
        if parent_sparse[key] != source_sparse[key]:
            raise ValueError(f"the reused sparse-mask source differs: {key}")
    if config["information_designs"]["sparse_async"]["resampling_allowed"]:
        raise ValueError("the downstream sparse mask must not be resampled")
    if (
        int(config["information_designs"]["sparse_async"]["source_seed"])
        != int(source_sparse["seed"])
    ):
        raise ValueError("the downstream mask seed differs from its source")

    operator = config["observation_operator"]
    if tuple(operator["source_sensor_order"]) != SOURCE_SENSOR_ORDER:
        raise ValueError("the declared source sensor order differs from the parent")
    if tuple(operator["sensor_order"]) != DOWNSTREAM_SENSOR_ORDER:
        raise ValueError("the downstream sensor restriction differs")
    expected_columns = tuple(
        SOURCE_SENSOR_ORDER.index(sensor) for sensor in DOWNSTREAM_SENSOR_ORDER
    )
    columns = tuple(int(value) for value in operator["source_column_indices"])
    if columns != expected_columns:
        raise ValueError("the downstream columns are not the named parent-mask slice")
    if int(operator["sensor_count"]) != len(DOWNSTREAM_SENSOR_ORDER):
        raise ValueError("the downstream sensor count differs")
    if int(operator["expected_time_bin_count"]) != int(
        parent["observation_operator"]["expected_time_bin_count"]
    ):
        raise ValueError("the downstream time-bin count differs from the parent")
    if int(operator["expected_slot_count"]) != int(
        operator["expected_time_bin_count"]
    ) * len(DOWNSTREAM_SENSOR_ORDER):
        raise ValueError("the downstream slot count differs from its dimensions")

    downstream_mask = DownstreamMaskView(source_mask, columns)
    observed = downstream_mask.observed_array()
    sparse_design = config["information_designs"]["sparse_async"]
    if int(np.count_nonzero(observed)) != int(
        sparse_design["expected_observed_slot_count"]
    ):
        raise ValueError("the sliced observed-slot count differs")
    if np.count_nonzero(observed, axis=0).astype(int).tolist() != [
        int(value) for value in sparse_design["expected_observed_slot_count_by_sensor"]
    ]:
        raise ValueError("the sliced per-channel slot counts differ")
    for issue_time in config["issue_times_seconds"]:
        issue_index = int(
            config["issue_step_indices_relative_to_first_measurement_end"][
                str(issue_time)
            ]
        )
        sparse_count = int(np.count_nonzero(downstream_mask.available_by(issue_index)))
        expected_sparse = int(
            sparse_design["expected_available_slot_count_by_issue_time"][
                str(issue_time)
            ]
        )
        if sparse_count != expected_sparse:
            raise ValueError("the sliced sparse availability count differs")
        expected_full = (issue_index + 1) * len(DOWNSTREAM_SENSOR_ORDER)
        recorded_full = int(
            config["information_designs"]["full_zero_delay_reference"][
                "expected_available_slot_count_by_issue_time"
            ][str(issue_time)]
        )
        if expected_full != recorded_full:
            raise ValueError("the downstream full-information count differs")

    if config["execution_budget"]["stage_a"] != _expected_budget(
        config, include_stage_b=False
    ):
        raise ValueError("the Stage A budget differs from its derivation")
    if config["execution_budget"]["maximum"] != _expected_budget(
        config, include_stage_b=True
    ):
        raise ValueError("the maximum budget differs from its derivation")
    return parent, candidates, targets, base_config, source_mask, downstream_mask


def _design_screen(
    parent_config: dict[str, Any],
    base_config: dict[str, Any],
    candidates: list[dict[str, Any]],
    source_mask: Any,
    downstream_mask: DownstreamMaskView,
) -> dict[str, Any]:
    """Run formula-only identity and immutable mask-slice checks."""

    del base_config
    source_observed_before = np.asarray(source_mask.observed_array(), dtype=bool).copy()
    source_delays_before = np.asarray(source_mask.delay_array(), dtype=np.int64).copy()
    screen = parent_config["analytic_screen"]
    tolerance = float(screen["absolute_tolerance"])
    dt = float(parent_config["simulation"]["time_step_seconds"])
    steps = int(float(parent_config["simulation"]["duration_seconds"]) / dt)
    total_demand = float(
        parent_config["base_physics"][
            "baseline_total_source_demand_fraction_of_capacity"
        ]
    )
    maximum_identity_error = 0.0
    evaluated_intervals = 0
    profiles = PARENT_RUNNER._unique_profiles(candidates)
    for profile in profiles:
        for step in range(steps):
            start = step * dt
            demand_equivalent = total_demand * PARENT_RUNNER.demand_multiplier_interval_mean(
                profile,
                parent_config,
                interval_start_seconds=start,
                interval_seconds=dt,
            )
            supply_limited = (
                PARENT_RUNNER._supply_limited_total_throughput_fraction_interval_mean(
                    profile,
                    parent_config,
                    interval_start_seconds=start,
                    interval_seconds=dt,
                )
            )
            maximum_identity_error = max(
                maximum_identity_error, abs(demand_equivalent - supply_limited)
            )
            evaluated_intervals += 1
    identity = {
        "passed": maximum_identity_error <= tolerance,
        "profile_count": len(profiles),
        "evaluated_interval_count": evaluated_intervals,
        "maximum_absolute_error_in_capacity_fraction": maximum_identity_error,
        "absolute_tolerance": tolerance,
    }
    columns = downstream_mask.source_column_indices
    observed_slice_exact = np.array_equal(
        downstream_mask.observed_array(), source_observed_before[:, columns]
    )
    delay_slice_exact = np.array_equal(
        downstream_mask.delay_array(), source_delays_before[:, columns]
    )
    source_unchanged = np.array_equal(
        source_observed_before, np.asarray(source_mask.observed_array(), dtype=bool)
    ) and np.array_equal(
        source_delays_before, np.asarray(source_mask.delay_array(), dtype=np.int64)
    )
    return {
        "passed": bool(
            identity["passed"]
            and observed_slice_exact
            and delay_slice_exact
            and source_unchanged
        ),
        "traffic_evolution_call_count": 0,
        "flow_equivalence_identity": identity,
        "parent_mask_column_slice": {
            "passed": observed_slice_exact and delay_slice_exact and source_unchanged,
            "source_column_indices": list(columns),
            "source_mask_was_not_modified": source_unchanged,
            "observed_cells_are_exact_slice": observed_slice_exact,
            "delay_cells_are_exact_slice": delay_slice_exact,
        },
    }


def _run_ltm_candidate(
    parent_config: dict[str, Any],
    base_config: dict[str, Any],
    candidate: dict[str, Any],
    source_column_indices: tuple[int, ...],
) -> tuple[np.ndarray, dict[str, Any], dict[str, int]]:
    observations, physical, budget = PARENT_RUNNER._run_ltm_candidate(
        parent_config, base_config, candidate
    )
    return observations[:, source_column_indices].copy(), physical, budget


def _run_ctm_reference(
    parent_config: dict[str, Any],
    base_config: dict[str, Any],
    mechanism: str,
    profile: dict[str, Any],
    source_column_indices: tuple[int, ...],
) -> tuple[np.ndarray, dict[str, Any]]:
    observations, summary = PARENT_RUNNER._run_ctm_reference(
        parent_config, base_config, mechanism, profile
    )
    return observations[:, source_column_indices].copy(), summary


def _information_set_rows(
    config: dict[str, Any],
    candidates: list[dict[str, Any]],
    candidate_observations: np.ndarray,
    reference_observations: np.ndarray,
    sparse_mask: DownstreamMaskView,
    *,
    design: str,
    correct_target_index: int,
) -> tuple[list[dict[str, Any]], int]:
    return PARENT_RUNNER._information_set_rows(
        config,
        candidates,
        candidate_observations,
        reference_observations,
        sparse_mask,
        design=design,
        correct_target_index=correct_target_index,
    )


def _diagnostic_sets_valid(
    diagnostic: dict[str, dict[str, Any]],
) -> bool:
    return PARENT_RUNNER._diagnostic_sets_valid(diagnostic)


def _terminal_diagnosis(
    candidates: list[dict[str, Any]],
    targets: dict[str, int],
    diagnostic: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for mechanism in MECHANISMS:
        compatible = list(
            diagnostic[mechanism]["full_zero_delay_reference"][-1][
                "compatible_candidate_indices"
            ]
        )
        target = targets[mechanism]
        result[mechanism] = {
            "compatible_candidate_indices": compatible,
            "compatible_candidate_ids": [
                candidates[index]["candidate_id"] for index in compatible
            ],
            "empty": not compatible,
            "non_target_singleton": len(compatible) == 1 and compatible != [target],
            "target_excluded": bool(compatible) and target not in compatible,
            "mechanism_confusion": target in compatible
            and any(candidates[index]["mechanism"] != mechanism for index in compatible),
            "profile_ambiguity": target in compatible
            and all(candidates[index]["mechanism"] == mechanism for index in compatible)
            and compatible != [target],
            "target_singleton": compatible == [target],
        }
    return result


def _classify_terminal_full_sets(
    candidates: list[dict[str, Any]],
    targets: dict[str, int],
    diagnostic: dict[str, dict[str, Any]],
    *,
    stage_prefix: str,
) -> str:
    diagnosis = _terminal_diagnosis(candidates, targets, diagnostic)
    ordered = (
        ("empty", "EMPTY_SET"),
        ("non_target_singleton", "NON_TARGET_SINGLETON"),
        ("target_excluded", "TARGET_EXCLUDED"),
        ("mechanism_confusion", "MECHANISM_CONFUSION"),
        ("profile_ambiguity", "PROFILE_AMBIGUITY"),
    )
    for field, suffix in ordered:
        if any(bool(row[field]) for row in diagnosis.values()):
            return f"{stage_prefix}_FULL_INFORMATION_{suffix}"
    if all(bool(row["target_singleton"]) for row in diagnosis.values()):
        return f"{stage_prefix}_FULL_INFORMATION_TARGET_SINGLETON"
    raise ValueError("terminal compatible sets do not match an ordered condition")


def _mask_records(
    config: dict[str, Any], sparse_mask: DownstreamMaskView
) -> list[dict[str, Any]]:
    observed = sparse_mask.observed_array()
    delays = sparse_mask.delay_array()
    interval = int(config["reuse_contract"]["simulation"]["observation_interval_seconds"])
    first_end = int(
        config["reuse_contract"]["simulation"]["observation_start_seconds"]
    ) + interval
    return [
        {
            "time_bin_index": int(time_index),
            "measurement_end_seconds": first_end + int(time_index) * interval,
            "sensor_index": int(sensor_index),
            "sensor_id": DOWNSTREAM_SENSOR_ORDER[int(sensor_index)],
            "source_sensor_index": int(
                sparse_mask.source_column_indices[int(sensor_index)]
            ),
            "delay_steps": int(delays[time_index, sensor_index]),
            "available_from_issue_time_seconds": (
                first_end
                + (int(time_index) + int(delays[time_index, sensor_index])) * interval
            ),
        }
        for time_index, sensor_index in np.argwhere(observed)
    ]


def _stage_a_budget(
    config: dict[str, Any],
    candidate_observations: np.ndarray,
    ltm_totals: dict[str, int],
    *,
    full_checks: int,
    sparse_checks: int,
) -> dict[str, Any]:
    expected = _expected_budget(config, include_stage_b=False)
    return {
        **expected,
        "total_solver_steps": ltm_totals["solver_steps"],
        "ltm_solver_steps": ltm_totals["solver_steps"],
        "ltm_link_steps": ltm_totals["link_steps"],
        "ltm_sending_and_receiving_evaluations": ltm_totals[
            "sending_and_receiving_evaluations"
        ],
        "ltm_internal_node_steps": ltm_totals["internal_node_steps"],
        "ltm_external_boundary_steps": ltm_totals["external_boundary_steps"],
        "total_internal_node_steps": ltm_totals["internal_node_steps"],
        "total_external_boundary_steps": ltm_totals["external_boundary_steps"],
        "generated_minute_candidate_cells": int(candidate_observations.size),
        "generated_minute_total_cells": int(candidate_observations.size),
        "internal_full_information_candidate_cell_checks": full_checks,
        "internal_sparse_async_candidate_cell_checks": sparse_checks,
        "total_candidate_cell_checks": full_checks + sparse_checks,
    }


def _maximum_budget(
    config: dict[str, Any],
    stage_a_budget: dict[str, Any],
    ctm_summaries: dict[str, dict[str, Any]],
    reference_observations: dict[str, np.ndarray],
    *,
    external_full_checks: int,
    external_sparse_checks: int,
) -> dict[str, Any]:
    ctm_steps = sum(
        int(summary["budget"]["solver_steps"]) for summary in ctm_summaries.values()
    )
    ctm_updates = sum(
        int(summary["budget"]["ctm_cell_updates"])
        for summary in ctm_summaries.values()
    )
    expected = _expected_budget(config, include_stage_b=True)
    reference_cells = sum(int(values.size) for values in reference_observations.values())
    return {
        **expected,
        "total_solver_steps": stage_a_budget["ltm_solver_steps"] + ctm_steps,
        "ctm_solver_steps": ctm_steps,
        "ctm_cell_updates": ctm_updates,
        "ctm_internal_node_steps": 2 * ctm_steps,
        "ctm_external_boundary_steps": 4 * ctm_steps,
        "total_internal_node_steps": (
            stage_a_budget["ltm_internal_node_steps"] + 2 * ctm_steps
        ),
        "total_external_boundary_steps": (
            stage_a_budget["ltm_external_boundary_steps"] + 4 * ctm_steps
        ),
        "generated_minute_reference_cells": reference_cells,
        "generated_minute_total_cells": (
            stage_a_budget["generated_minute_candidate_cells"] + reference_cells
        ),
        "external_full_information_candidate_cell_checks": external_full_checks,
        "external_sparse_async_candidate_cell_checks": external_sparse_checks,
        "total_candidate_cell_checks": (
            stage_a_budget["internal_full_information_candidate_cell_checks"]
            + stage_a_budget["internal_sparse_async_candidate_cell_checks"]
            + external_full_checks
            + external_sparse_checks
        ),
    }


def _host_environment() -> dict[str, str]:
    return {
        "hostname": socket.gethostname(),
        "operating_system": platform.system(),
        "python_version": platform.python_version(),
        "numpy_version": np.__version__,
    }


def run_experiment(
    config: dict[str, Any],
    *,
    output_dir: Path,
    source_commit: str,
    server_execution_ack: str,
) -> dict[str, Any]:
    _require_server_execution(config, server_execution_ack)
    (
        parent_config,
        candidates,
        targets,
        base_config,
        source_mask,
        sparse_mask,
    ) = _validate_contract(config)
    columns = sparse_mask.source_column_indices
    output_dir.mkdir(parents=True, exist_ok=False)
    log_path = output_dir / "run.log"
    summary_path = output_dir / "run-summary.json"
    started = time.perf_counter()
    with log_path.open("x", encoding="utf-8", newline="\n") as log_handle:
        _log(log_handle, "RUN_STARTED", experiment_id=config["experiment_id"])
        try:
            design_screen = _design_screen(
                parent_config,
                base_config,
                candidates,
                source_mask,
                sparse_mask,
            )
            _log(
                log_handle,
                "DESIGN_SCREEN_COMPLETED",
                passed=design_screen["passed"],
            )
            common: dict[str, Any] = {
                "schema_version": config["schema_version"],
                "experiment_id": config["experiment_id"],
                "source_commit": source_commit,
                "host_environment": _host_environment(),
                "candidate_generator": "REUSED_INDEPENDENT_CUMULATIVE_CURVE_LTM",
                "candidate_table": candidates,
                "target_indices": targets,
                "target_candidate_ids": {
                    mechanism: candidates[index]["candidate_id"]
                    for mechanism, index in targets.items()
                },
                "observation_restriction": {
                    "sensor_order": list(DOWNSTREAM_SENSOR_ORDER),
                    "source_sensor_order": list(SOURCE_SENSOR_ORDER),
                    "source_column_indices": list(columns),
                    "mask_was_sliced_without_resampling": True,
                },
                "sparse_mask": {
                    "source_seed": int(
                        config["information_designs"]["sparse_async"]["source_seed"]
                    ),
                    "identification_status": sparse_mask.identification_status,
                    "realised_observed_fraction_within_downstream_slice": (
                        sparse_mask.realised_observed_fraction
                    ),
                    "records": _mask_records(config, sparse_mask),
                },
                "design_screen": design_screen,
                "claim_boundary": config["claim_boundary"],
            }
            if not design_screen["passed"]:
                result_summary = {
                    **common,
                    "status": "DESIGN_SCREEN_FAILED",
                    "stage_a_executed": False,
                    "stage_b_executed": False,
                    "realized_budget": {
                        "candidate_ltm_run_count": 0,
                        "reference_ctm_run_count": 0,
                        "total_run_count": 0,
                    },
                    "elapsed_wall_seconds": time.perf_counter() - started,
                }
            else:
                observation_shape = (
                    len(candidates),
                    int(config["observation_operator"]["expected_time_bin_count"]),
                    len(DOWNSTREAM_SENSOR_ORDER),
                )
                candidate_observations = np.empty(observation_shape, dtype=np.float64)
                candidate_diagnostics: list[dict[str, Any]] = []
                ltm_totals = {
                    "solver_steps": 0,
                    "link_steps": 0,
                    "sending_and_receiving_evaluations": 0,
                    "internal_node_steps": 0,
                    "external_boundary_steps": 0,
                }
                for index, candidate in enumerate(candidates):
                    candidate_started = time.perf_counter()
                    observations, physical, budget = _run_ltm_candidate(
                        parent_config, base_config, candidate, columns
                    )
                    if observations.shape != observation_shape[1:]:
                        raise ValueError("a sliced LTM observation shape differs")
                    candidate_observations[index] = observations
                    for key, value in budget.items():
                        ltm_totals[key] += int(value)
                    candidate_diagnostics.append(
                        {
                            **candidate,
                            **physical,
                            "elapsed_wall_seconds": time.perf_counter()
                            - candidate_started,
                        }
                    )
                    _log(
                        log_handle,
                        "LTM_CANDIDATE_COMPLETED",
                        candidate_id=candidate["candidate_id"],
                        hard_violation_count=physical["hard_violation_count"],
                        maximum_relative_ledger_error=physical[
                            "maximum_relative_ledger_error"
                        ],
                    )

                internal: dict[str, dict[str, Any]] = {}
                internal_full_checks = 0
                internal_sparse_checks = 0
                for mechanism in MECHANISMS:
                    target_index = targets[mechanism]
                    reference = candidate_observations[target_index]
                    sparse_rows, sparse_checks = _information_set_rows(
                        config,
                        candidates,
                        candidate_observations,
                        reference,
                        sparse_mask,
                        design="sparse_async",
                        correct_target_index=target_index,
                    )
                    full_rows, full_checks = _information_set_rows(
                        config,
                        candidates,
                        candidate_observations,
                        reference,
                        sparse_mask,
                        design="full_zero_delay_reference",
                        correct_target_index=target_index,
                    )
                    internal[mechanism] = {
                        "reference_kind": "INTERNAL_REUSED_LTM_TARGET_ROW",
                        "sparse_async": sparse_rows,
                        "full_zero_delay_reference": full_rows,
                    }
                    internal_full_checks += full_checks
                    internal_sparse_checks += sparse_checks
                stage_a_budget = _stage_a_budget(
                    config,
                    candidate_observations,
                    ltm_totals,
                    full_checks=internal_full_checks,
                    sparse_checks=internal_sparse_checks,
                )
                if stage_a_budget != config["execution_budget"]["stage_a"]:
                    raise ValueError("realized Stage A budget differs from the contract")
                internal_sets_valid = _diagnostic_sets_valid(internal)
                stage_a_status = (
                    _classify_terminal_full_sets(
                        candidates,
                        targets,
                        internal,
                        stage_prefix="STAGE_A",
                    )
                    if internal_sets_valid
                    else "TECHNICAL_INVALID"
                )
                stage_a_passed = (
                    stage_a_status
                    == "STAGE_A_FULL_INFORMATION_TARGET_SINGLETON"
                )
                _log(
                    log_handle,
                    "STAGE_A_COMPLETED",
                    status=stage_a_status,
                    ctm_run_count=0,
                )
                common.update(
                    {
                        "stage_a_executed": True,
                        "stage_a_internal_downstream_information_sets": internal,
                        "stage_a_terminal_diagnosis": _terminal_diagnosis(
                            candidates, targets, internal
                        ),
                        "candidate_physical_diagnostics": candidate_diagnostics,
                    }
                )
                if not stage_a_passed:
                    result_summary = {
                        **common,
                        "status": stage_a_status,
                        "stage_b_executed": False,
                        "checks": {
                            "stage_a_sets_nested_and_full_subset_sparse": (
                                internal_sets_valid
                            ),
                            "stage_a_terminal_targets_are_singletons": False,
                            "minimax_diagnostics_do_not_change_classification": True,
                        },
                        "realized_budget": stage_a_budget,
                        "elapsed_wall_seconds": time.perf_counter() - started,
                    }
                else:
                    reference_observations: dict[str, np.ndarray] = {}
                    ctm_summaries: dict[str, dict[str, Any]] = {}
                    for mechanism in MECHANISMS:
                        profile = candidates[targets[mechanism]]
                        observations, ctm_summary = _run_ctm_reference(
                            parent_config,
                            base_config,
                            mechanism,
                            profile,
                            columns,
                        )
                        if observations.shape != observation_shape[1:]:
                            raise ValueError("a sliced CTM observation shape differs")
                        if (
                            ctm_summary["method"] != "GODUNOV_CTM"
                            or float(ctm_summary["cell_width_m"]) != 25.0
                        ):
                            raise ValueError("a Stage B reference is not the reused 25 m CTM")
                        if int(ctm_summary["hard_violation_count"]) > int(
                            config["reuse_contract"]["physical_validity"][
                                "hard_violation_count_max"
                            ]
                        ):
                            raise ValueError("a Stage B CTM reference has a hard violation")
                        if float(
                            ctm_summary["maximum_relative_ledger_error"]
                        ) > float(
                            config["reuse_contract"]["physical_validity"][
                                "maximum_open_boundary_relative_ledger_error"
                            ]
                        ):
                            raise ValueError("a Stage B CTM reference exceeds ledger tolerance")
                        reference_observations[mechanism] = observations
                        ctm_summaries[mechanism] = ctm_summary
                        _log(
                            log_handle,
                            "CTM_REFERENCE_COMPLETED",
                            mechanism=mechanism,
                            hard_violation_count=ctm_summary["hard_violation_count"],
                            maximum_relative_ledger_error=ctm_summary[
                                "maximum_relative_ledger_error"
                            ],
                        )

                    external: dict[str, dict[str, Any]] = {}
                    external_full_checks = 0
                    external_sparse_checks = 0
                    for mechanism in MECHANISMS:
                        target_index = targets[mechanism]
                        sparse_rows, sparse_checks = _information_set_rows(
                            config,
                            candidates,
                            candidate_observations,
                            reference_observations[mechanism],
                            sparse_mask,
                            design="sparse_async",
                            correct_target_index=target_index,
                        )
                        full_rows, full_checks = _information_set_rows(
                            config,
                            candidates,
                            candidate_observations,
                            reference_observations[mechanism],
                            sparse_mask,
                            design="full_zero_delay_reference",
                            correct_target_index=target_index,
                        )
                        external[mechanism] = {
                            "reference_kind": "EXTERNAL_REUSED_CTM25",
                            "sparse_async": sparse_rows,
                            "full_zero_delay_reference": full_rows,
                        }
                        external_full_checks += full_checks
                        external_sparse_checks += sparse_checks
                    maximum_budget = _maximum_budget(
                        config,
                        stage_a_budget,
                        ctm_summaries,
                        reference_observations,
                        external_full_checks=external_full_checks,
                        external_sparse_checks=external_sparse_checks,
                    )
                    if maximum_budget != config["execution_budget"]["maximum"]:
                        raise ValueError("realized maximum budget differs from the contract")
                    external_sets_valid = _diagnostic_sets_valid(external)
                    stage_b_status = (
                        _classify_terminal_full_sets(
                            candidates,
                            targets,
                            external,
                            stage_prefix="STAGE_B",
                        )
                        if external_sets_valid
                        else "TECHNICAL_INVALID"
                    )
                    result_summary = {
                        **common,
                        "status": stage_b_status,
                        "stage_b_executed": True,
                        "stage_b_external_ctm_references": {
                            mechanism: {
                                "method": "GODUNOV_CTM",
                                "cell_width_m": 25.0,
                                "external_to_candidate_tensor": True,
                                "physical_diagnostics": (
                                    PARENT_RUNNER.CROSS_RUNNER._compact_ctm_diagnostics(
                                        ctm_summaries[mechanism]
                                    )
                                ),
                            }
                            for mechanism in MECHANISMS
                        },
                        "stage_b_external_downstream_information_sets": external,
                        "stage_b_terminal_diagnosis": _terminal_diagnosis(
                            candidates, targets, external
                        ),
                        "checks": {
                            "stage_a_sets_nested_and_full_subset_sparse": True,
                            "stage_a_terminal_targets_are_singletons": True,
                            "stage_b_sets_nested_and_full_subset_sparse": (
                                external_sets_valid
                            ),
                            "minimax_diagnostics_do_not_change_classification": True,
                            "target_tolerance_slack_is_not_statistical_confidence": True,
                        },
                        "realized_budget": maximum_budget,
                        "elapsed_wall_seconds": time.perf_counter() - started,
                    }
        except Exception as exc:
            result_summary = {
                "schema_version": config.get("schema_version"),
                "experiment_id": config.get("experiment_id"),
                "status": "TECHNICAL_INVALID",
                "source_commit": source_commit,
                "error_type": type(exc).__name__,
                "error": str(exc),
                "elapsed_wall_seconds": time.perf_counter() - started,
            }
        _write_json(summary_path, result_summary)
        _log(log_handle, "FINAL", status=result_summary["status"])
    return result_summary


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the frozen downstream-only T1 mechanism counterexample."
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--server-execution-ack", required=True)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    arguments = _parse_args(sys.argv[1:] if argv is None else argv)
    config = json.loads(arguments.config.read_text(encoding="utf-8"))
    try:
        result = run_experiment(
            config,
            output_dir=arguments.output_dir,
            source_commit=arguments.source_commit,
            server_execution_ack=arguments.server_execution_ack,
        )
    except (OSError, RuntimeError, ValueError) as exc:
        print(_compact_json({"status": "TECHNICAL_INVALID", "error": str(exc)}))
        return 2
    print(
        _compact_json(
            {"status": result["status"], "output_dir": str(arguments.output_dir)}
        )
    )
    return 2 if result["status"] == "TECHNICAL_INVALID" else 0


if __name__ == "__main__":
    raise SystemExit(main())

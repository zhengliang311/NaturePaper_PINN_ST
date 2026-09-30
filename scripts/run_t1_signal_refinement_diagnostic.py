#!/usr/bin/env python3
"""Run the registered half- or quarter-second T1 refinement on one server."""

from __future__ import annotations

import argparse
import copy
import json
import os
import platform
import sys
import time
import traceback
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))
import run_t1_physical_signal_merge_diverge_ltm_ctm_v01 as REF  # noqa: E402

SERVER_ACK = "ACK_SERVER_ONLY_T1_SIGNAL_REFINEMENT"
METHODS = (("LTM_dt0p5", None), ("CTM_25m_dt0p5", 25.0), ("CTM_12p5m_dt0p5", 12.5))
QUARTER_METHODS = (
    ("LTM_dt0p25", None),
    ("CTM_12p5m_dt0p25", 12.5),
    ("CTM_6p25m_dt0p25", 6.25),
)


def registered_methods(design: dict[str, Any]) -> tuple[tuple[str, float | None], ...]:
    if design["design_id"] == "T1_SIGNAL_REFERENCE_SPACE_TIME_REFINEMENT_DEVELOPMENT":
        dt, methods = 0.5, METHODS
    elif design["design_id"] == "T1_SIGNAL_REFERENCE_QUARTER_SECOND_DEVELOPMENT":
        dt, methods = 0.25, QUARTER_METHODS
    else:
        raise ValueError("this runner supports only the registered half- and quarter-second designs")
    cohort = design["new_six_cells"]
    declared = tuple((row["method_id"], row["cell_width_m"]) for row in cohort["methods"])
    if cohort["time_step_seconds"] != dt or declared != methods:
        raise ValueError("the registered time step or method cohort differs")
    return methods


def refined_base(design: dict[str, Any], original: dict[str, Any]) -> dict[str, Any]:
    cohort = design["new_six_cells"]
    methods = registered_methods(design)
    if (
        cohort["arms"] != ["NO_EVENT", "EVENT_RECOVERY"]
        or original["simulation"]["duration_seconds"] != 5400
        or cohort["common_output_interval_seconds"] != 10.0
    ):
        raise ValueError("the registered refinement six-cell cohort differs")
    base = copy.deepcopy(original)
    base["simulation"]["time_step_seconds"] = cohort["time_step_seconds"]
    base["simulation"]["common_output_interval_seconds"] = 10.0
    base["simulation"]["ctm_cell_widths_m"] = [width for _, width in methods if width is not None]
    base["criteria"]["restriction_flow_tolerance_vehicles_per_step"] = float(
        design["readout_fixed_before_new_results"][
            "receiving_restriction_flow_rate_tolerance_vehicles_per_second"
        ]
    ) * float(cohort["time_step_seconds"])
    return base


def build_phase_schedule(
    design: dict[str, Any], signal: dict[str, Any], base: dict[str, Any]
) -> tuple[np.ndarray, np.ndarray]:
    """Advance only the signal controller, with no traffic state or solver."""
    dt = float(base["simulation"]["time_step_seconds"])
    steps = int(base["simulation"]["duration_seconds"] / dt)
    declared = tuple(
        (row["segment_id"], row["duration_seconds"], tuple(row["movement_factors"]))
        for row in signal["signal_cycle"]
    )
    registered_methods(design)
    if declared != REF._CYCLE or signal["signal_cycle_seconds"] != 60:
        raise ValueError("the physical signal phase sequence differs from the registered reference")
    durations = [int(row["duration_seconds"] / dt) for row in signal["signal_cycle"]]
    if durations != design["new_six_cells"]["phase_steps_per_cycle"]:
        raise ValueError("the declared phase step counts differ from the actual dt")
    expected = np.repeat(
        np.asarray([row["movement_factors"] for row in signal["signal_cycle"]]), durations, axis=0
    )
    segments = np.repeat(np.arange(len(durations), dtype=np.int8), durations)
    movements = (REF.SignalMovement("SOURCE_A", "TRUNK"), REF.SignalMovement("SOURCE_B", "TRUNK"))
    controller = REF.SignalConfiguration(
        movements=movements,
        phases=(REF.SignalPhase("A", (movements[0],)), REF.SignalPhase("B", (movements[1],))),
        conflicts=((movements[0], movements[1]),),
        dt=dt,
        minimum_green=26.0,
        yellow=3.0,
        all_red=1.0,
        yellow_factor=0.0,
    )
    state = controller.initial_state("A")
    factors = np.empty((steps, 2), dtype=np.float64)
    segment_index = np.empty(steps, dtype=np.int8)
    half_cycle_steps = int(30.0 / dt)
    green_steps = int(26.0 / dt)
    cycle_steps = int(60.0 / dt)
    for step in range(steps):
        request = None
        if step % half_cycle_steps == green_steps:
            request = "B" if (step // half_cycle_steps) % 2 == 0 else "A"
        result = state.step(request)
        if not np.array_equal(result.movement_factors, expected[step % cycle_steps]):
            raise RuntimeError("the refinement controller differs from the physical phase table")
        factors[step] = result.movement_factors
        segment_index[step] = segments[step % cycle_steps]
        state = result.next_state
    return factors, segment_index


def restriction_readout(
    raw: np.ndarray,
    actual: np.ndarray,
    times: np.ndarray,
    rate_tolerance: float,
    recovery_start: float,
) -> dict[str, Any]:
    dt = np.diff(times)
    mass_tolerance = rate_tolerance * dt
    restricted = (raw > mass_tolerance) & (actual < raw - mass_tolerance)
    indices = np.flatnonzero(restricted)
    first, last = (int(indices[0]), int(indices[-1])) if indices.size else (None, None)
    return {
        "onset_seconds": float(times[first]) if first is not None else None,
        "first_restricted_interval_end_seconds": float(times[first + 1])
        if first is not None
        else None,
        "last_restricted_interval_start_seconds": float(times[last]) if last is not None else None,
        "last_restricted_interval_end_seconds": float(times[last + 1])
        if last is not None
        else None,
        "clearance_seconds": float(times[last + 1])
        if last is not None and last + 1 < raw.size
        else None,
        "restricted_step_count": int(indices.size),
        "restricted_seconds": float(np.sum(dt[restricted])),
        "duration_before_pre_recovery_end_seconds": float(
            np.sum(dt[restricted & (times[:-1] < recovery_start)])
        ),
        "first_shortfall_vehicles_per_interval": float(raw[first] - actual[first])
        if first is not None
        else None,
        "first_shortfall_vehicles_per_second": float((raw[first] - actual[first]) / dt[first])
        if first is not None
        else None,
        "flow_rate_tolerance_vehicles_per_second": rate_tolerance,
        "interval_mass_tolerance_vehicles": float(mass_tolerance[0]),
    }


def corrected_readout(
    summary: dict[str, Any],
    details: dict[str, np.ndarray],
    times: np.ndarray,
    rate_tolerance: float,
    recovery_start: float,
) -> dict[str, Any]:
    summary["downstream_receiving_restriction_at_merge"] = restriction_readout(
        details["merge_permitted"].sum(1),
        details["merge_actual"].sum(1),
        times,
        rate_tolerance,
        recovery_start,
    )
    summary["diverge_restriction"] = restriction_readout(
        details["diverge_raw"], details["diverge_actual"], times, rate_tolerance, recovery_start
    )
    summary["source_boundary_restrictions"] = {
        source: restriction_readout(
            details["source_request"][:, index],
            details["source_admission"][:, index],
            times,
            rate_tolerance,
            recovery_start,
        )
        for index, source in enumerate(REF.BASE.SOURCE_IDS)
    }
    admissions = np.vstack((np.zeros((1, 2)), np.cumsum(details["source_admission"], axis=0)))
    discharges = np.vstack((np.zeros((1, 2)), np.cumsum(details["sink_discharge"], axis=0)))
    total_storage = details["link_storage"].sum(1)
    ledger = total_storage - admissions.sum(1) + discharges.sum(1)
    scale = max(
        1.0,
        float(np.max(np.abs(total_storage))),
        float(np.sum(details["source_admission"])),
        float(np.sum(details["sink_discharge"])),
    )
    summary["maximum_absolute_independent_ledger_error_vehicles"] = float(np.max(np.abs(ledger)))
    summary["maximum_relative_independent_ledger_error"] = float(np.max(np.abs(ledger)) / scale)
    summary["maximum_recorded_vs_independent_ledger_difference_vehicles"] = float(
        np.max(np.abs(details["ledger_residual"] - ledger))
    )
    summary.pop("sampled_curves", None)
    return summary


def environment() -> dict[str, Any]:
    return {
        "hostname": platform.node(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "kernel_release": platform.release(),
        "python": sys.version,
        "python_executable": sys.executable,
        "numpy": np.__version__,
        "numpy_module_file": np.__file__,
        "pid": os.getpid(),
        "ppid": os.getppid(),
        "cpu_affinity": sorted(os.sched_getaffinity(0)),
        "thread_environment": {
            name: os.environ.get(name)
            for name in (
                "OMP_NUM_THREADS",
                "OPENBLAS_NUM_THREADS",
                "MKL_NUM_THREADS",
                "PYTHONNOUSERSITE",
                "PYTHONHASHSEED",
            )
        },
        "t1_reference_allocation_id": os.environ.get("T1_REFERENCE_ALLOCATION_ID"),
    }


def finite_json(value: Any) -> Any:
    if isinstance(value, float):
        return value if np.isfinite(value) else None
    if isinstance(value, dict):
        return {key: finite_json(item) for key, item in value.items()}
    if isinstance(value, list):
        return [finite_json(item) for item in value]
    return value


def write_outputs(
    output_dir: Path, per_step: dict[str, np.ndarray], result: dict[str, Any], log: str
) -> None:
    np.savez_compressed(output_dir / "per-step-evidence.npz", **per_step)
    REF.BASE._write_json(output_dir / "run-summary.json", finite_json(result))
    (output_dir / "run.log").write_text(log, encoding="utf-8")


def compare_curves(
    candidate: dict[str, np.ndarray], reference: dict[str, np.ndarray], names: list[str]
) -> dict[str, float]:
    if not np.array_equal(candidate["time_seconds"], reference["time_seconds"]):
        raise ValueError("the common physical output times differ")
    return REF.BASE._curve_differences(candidate, reference, names)


def green_window_readout(
    details: dict[str, np.ndarray],
    times: np.ndarray,
    windows: list[list[float]],
    rate_tolerance: float,
    capacity: float,
) -> list[dict[str, Any]]:
    """Describe fixed windows; interval opportunities are not distinct vehicles."""
    dt = np.diff(times)
    permitted = details["merge_permitted"].sum(1)
    actual = details["merge_actual"].sum(1)
    shortfall = permitted - actual
    restricted = (permitted > rate_tolerance * dt) & (shortfall > rate_tolerance * dt)
    rows = []
    for start, end in windows:
        mask = (times[:-1] >= start) & (times[1:] <= end)
        indices = np.flatnonzero(mask & restricted)
        first = int(indices[0]) if indices.size else None
        rows.append(
            {
                "interval_seconds": [start, end],
                "first_registered_restriction_seconds": float(times[first])
                if first is not None else None,
                "first_restricted_interval_end_seconds": float(times[first + 1])
                if first is not None else None,
                "first_shortfall_vehicles_per_second": float(shortfall[first] / dt[first])
                if first is not None else None,
                "active_movement_at_first_restriction": ("A", "B")[
                    int(np.argmax(details["merge_permitted"][first]))
                ] if first is not None else None,
                "restricted_interval_count": int(indices.size),
                "minimum_receiving_fraction_of_capacity": float(
                    np.min(details["merge_receiving"][mask] / (capacity * dt[mask]))
                ),
                "maximum_shortfall_vehicles_per_second": float(np.max(shortfall[mask] / dt[mask])),
                "integrated_sending_opportunity_shortfall_vehicles": float(shortfall[mask].sum()),
            }
        )
    return rows


def exit_storage_extrema(
    candidate: dict[str, np.ndarray], reference: dict[str, np.ndarray]
) -> dict[str, Any]:
    """Decompose each exit's sampled storage-error extremum into arrival/departure errors."""
    storage_error = np.column_stack(
        [candidate[f"{link}_link_storage_vehicles"] - reference[f"{link}_link_storage_vehicles"]
         for link in ("PRIMARY_EXIT", "BYPASS_EXIT")]
    )
    arrivals = np.column_stack(
        [candidate[f"cumulative_diverge_{sink}_vehicles"]
         - reference[f"cumulative_diverge_{sink}_vehicles"] for sink in ("PRIMARY", "BYPASS")]
    )
    departures = np.column_stack(
        [candidate[f"cumulative_{sink}_sink_discharge_vehicles"]
         - reference[f"cumulative_{sink}_sink_discharge_vehicles"]
         for sink in ("PRIMARY", "BYPASS")]
    )
    extrema = []
    for column, link in enumerate(("PRIMARY_EXIT", "BYPASS_EXIT")):
        index = int(np.argmax(np.abs(storage_error[:, column])))
        extrema.append(
            {
                "exit": link,
                "time_seconds": float(candidate["time_seconds"][index]),
                "signed_storage_error_vehicles": float(storage_error[index, column]),
                "both_exit_storage_errors_vehicles": storage_error[index].tolist(),
                "cumulative_arrival_errors_vehicles": arrivals[index].tolist(),
                "cumulative_departure_errors_vehicles": departures[index].tolist(),
            }
        )
    return {
        "sampling_interval_seconds": 10.0,
        "extrema": extrema,
        "maximum_abs_primary_minus_three_bypass_error_vehicles": float(
            np.max(np.abs(storage_error[:, 0] - 3.0 * storage_error[:, 1]))
        ),
    }


def physical_checks(
    summaries: dict[str, Any],
    per_step: dict[str, np.ndarray],
    factors: np.ndarray,
    criteria: dict[str, Any],
) -> dict[str, bool]:
    conflict_count = int(np.count_nonzero(np.all(factors > 0, axis=1)))
    hard_count = sum(row["hard_violation_count"] for row in summaries.values())
    storage_bad = sum(
        int(np.count_nonzero(~np.isfinite(values)) + np.count_nonzero(values < -1e-10))
        for key, values in per_step.items()
        if key.endswith("__link_storage")
    )
    ledger_max = max(
        max(row["maximum_relative_ledger_error"], row["maximum_relative_independent_ledger_error"])
        for row in summaries.values()
    )
    rejected = max(
        max(row["final_cumulative_source_rejected_demand_vehicles"].values())
        for key, row in summaries.items()
        if key.endswith("_NO_EVENT")
    )
    return {
        "no_conflicting_positive_grants": conflict_count
        <= criteria["positive_grant_on_both_conflicting_movements_count"],
        "no_node_or_signal_hard_violation": hard_count
        <= criteria["node_or_signal_hard_violation_count"],
        "finite_nonnegative_storage": storage_bad
        <= criteria["nonfinite_or_negative_storage_count"],
        "vehicle_ledger": ledger_max <= criteria["maximum_relative_open_boundary_ledger_error"],
        "no_event_external_admission": rejected
        <= criteria["no_event_external_rejected_demand_max_vehicles_per_source"],
    }


def run(
    config_path: Path,
    output_dir: Path,
    source_commit: str,
    server_execution_ack: str,
    origin_run_dir: Path,
) -> int:
    if platform.system() != "Linux" or server_execution_ack != SERVER_ACK:
        raise RuntimeError("the registered refinement requires its Linux server acknowledgement")
    design = json.loads(config_path.read_text(encoding="utf-8"))
    signal = json.loads((ROOT / design["signal_design_path"]).read_text(encoding="utf-8"))
    original_base = json.loads((ROOT / design["base_design_path"]).read_text(encoding="utf-8"))
    base = refined_base(design, original_base)
    methods = registered_methods(design)
    quarter_second = float(base["simulation"]["time_step_seconds"]) == 0.25
    if quarter_second:
        origin_pairs = design["origin_method_pairs"]
        if origin_pairs != {
            "LTM_dt0p25": "LTM_dt0p5", "CTM_12p5m_dt0p25": "CTM_12p5m_dt0p5"
        }:
            raise ValueError("the registered quarter-second origin method pairs differ")
        origin_design_id = "T1_SIGNAL_REFERENCE_SPACE_TIME_REFINEMENT_DEVELOPMENT"
        if design["origin_result_commit"] != "393e4d32d7d421d1ebe9d16ea2013151d4db5649":
            raise ValueError("the quarter-second comparison requires its registered half-second source")
        fixed_readout = design["readout_fixed_before_new_results"]
        if (
            fixed_readout["fixed_green_windows_seconds"]
            != [[1680, 1706], [1710, 1736], [1740, 1766], [1770, 1796]]
            or fixed_readout["exit_storage_extrema_output_interval_seconds"] != 10.0
        ):
            raise ValueError("the prospectively fixed quarter-second diagnostic windows differ")
    else:
        origin_pairs = {"LTM_dt0p5": "LTM", "CTM_25m_dt0p5": "CTM_25m"}
        origin_design_id = signal["design_id"]
    origin_summary = json.loads((origin_run_dir / "run-summary.json").read_text(encoding="utf-8"))
    if (
        origin_summary["source_commit"] != design["origin_result_commit"]
        or origin_summary["design_id"] != origin_design_id
    ):
        raise ValueError("the origin source and design are not the registered comparison")
    curves = list(base["comparison"]["common_curves"])
    rate_tolerance = float(
        design["readout_fixed_before_new_results"][
            "receiving_restriction_flow_rate_tolerance_vehicles_per_second"
        ]
    )
    if rate_tolerance != 1e-10:
        raise ValueError("the registered receiving restriction rate tolerance differs")
    event = next(arm for arm in base["arms"] if arm["arm_id"] == "EVENT_RECOVERY")
    recovery_start = float(event["plateau_end_seconds"])
    origin_samples, origin_restrictions = {}, {}
    with np.load(origin_run_dir / "per-step-evidence.npz", allow_pickle=False) as evidence:
        original_times = evidence["time_seconds"]
        for method in origin_pairs.values():
            for arm in base["arms"]:
                key = f"{method}_{arm['arm_id']}"
                origin_samples[key] = {
                    name: evidence[f"{key}__sampled_{name}"] for name in ["time_seconds"] + curves
                }
                if quarter_second:
                    origin_restrictions[key] = {
                        "merge": origin_summary["runs"][key][
                            "downstream_receiving_restriction_at_merge"
                        ],
                        "diverge": origin_summary["runs"][key]["diverge_restriction"],
                    }
                else:
                    origin_restrictions[key] = {
                        "merge": restriction_readout(
                            evidence[f"{key}__merge_permitted"].sum(1),
                            evidence[f"{key}__merge_actual"].sum(1),
                            original_times, rate_tolerance, recovery_start,
                        ),
                        "diverge": restriction_readout(
                            evidence[f"{key}__diverge_raw"],
                            evidence[f"{key}__diverge_actual"],
                            original_times, rate_tolerance, recovery_start,
                        ),
                    }
    factors, segments = build_phase_schedule(design, signal, base)
    dt = float(base["simulation"]["time_step_seconds"])
    times = np.arange(factors.shape[0] + 1, dtype=np.float64) * dt
    fd = base["fundamental_diagram"]
    cfl = {
        method: {
            "forward": float(fd["free_flow_speed_mps"]) * dt / width,
            "backward": float(fd["congestion_wave_speed_mps"]) * dt / width,
        }
        for method, width in methods
        if width is not None
    }
    if any(max(row.values()) > 1.0 for row in cfl.values()):
        raise ValueError("the registered grid/time step violates the physical CFL condition")
    if output_dir.exists():
        raise FileExistsError(f"output directory already exists: {output_dir}")
    output_dir.mkdir(parents=True)
    started = time.perf_counter()
    per_step = {"time_seconds": times, "signal_factors": factors, "signal_segment_index": segments}
    summaries, samples = {}, {}
    result = {
        "design_id": design["design_id"],
        "source_commit": source_commit,
        "environment": environment(),
        "time_step_seconds": dt,
        "origin_run_dir": str(origin_run_dir),
        "origin_source_commit": origin_summary["source_commit"],
        "restriction_rate_tolerance_vehicles_per_second": rate_tolerance,
        "restriction_interval_mass_tolerance_vehicles": rate_tolerance * dt,
        "cfl": cfl,
        "runs": summaries,
        "evidence_layout": origin_summary["evidence_layout"],
        "signal_cycle": signal["signal_cycle"],
        "signal_segment_step_counts": {
            row["segment_id"]: int(np.count_nonzero(segments == index))
            for index, row in enumerate(signal["signal_cycle"])
        },
        "claim_boundary": (
            "Descriptive synthetic numerical refinement; "
            "no field calibration, traffic control effect or PINN claim."
        ),
    }
    current_key = None
    original_criteria = signal["comparison"]["development_acceptance"]
    try:
        for arm in base["arms"]:
            for method, width in methods:
                current_key = f"{method}_{arm['arm_id']}"
                if width is None:
                    summary, sampled, details = REF._run_ltm(base, arm, factors)
                else:
                    summary, sampled, details = REF._run_ctm(base, arm, factors, width)
                summaries[current_key] = corrected_readout(
                    summary, details, times, rate_tolerance, recovery_start
                )
                if quarter_second:
                    capacity = (
                        float(fd["free_flow_speed_mps"]) * float(fd["congestion_wave_speed_mps"])
                        * float(fd["jam_density_vehicles_per_m"])
                        / (float(fd["free_flow_speed_mps"]) + float(fd["congestion_wave_speed_mps"]))
                    )
                    summaries[current_key]["fixed_green_window_diagnostics"] = green_window_readout(
                        details, times, fixed_readout["fixed_green_windows_seconds"],
                        rate_tolerance, capacity,
                    )
                samples[current_key] = sampled
                for field, values in details.items():
                    per_step[f"{current_key}__{field}"] = values
                for field, values in sampled.items():
                    per_step[f"{current_key}__sampled_{field}"] = values
                completed_checks = physical_checks(summaries, per_step, factors, original_criteria)
                if not all(completed_checks.values()):
                    result.update(
                        {
                            "status": "DEVELOPMENT_REFINEMENT_HOLD",
                            "physical_checks": completed_checks,
                            "completed_cell_ids": list(summaries),
                            "stopped_after_cell": current_key,
                            "stop_reason": (
                                "a completed cell violates an existing physical condition; "
                                "remaining cells were not run"
                            ),
                            "elapsed_wall_seconds": time.perf_counter() - started,
                        }
                    )
                    write_outputs(
                        output_dir,
                        per_step,
                        result,
                        f"status=DEVELOPMENT_REFINEMENT_HOLD stopped_after_cell={current_key}\n",
                    )
                    return 2
        current_key = None
        comparisons_to_origin = {}
        for method, old_method in origin_pairs.items():
            comparisons_to_origin[method] = {}
            for arm in base["arms"]:
                key, old_key = f"{method}_{arm['arm_id']}", f"{old_method}_{arm['arm_id']}"
                new_restrictions = {
                    "merge": summaries[key]["downstream_receiving_restriction_at_merge"],
                    "diverge": summaries[key]["diverge_restriction"],
                }
                comparisons_to_origin[method][arm["arm_id"]] = {
                    "common_curve_max_absolute_errors_vehicles": compare_curves(
                        samples[key], origin_samples[old_key], curves
                    ),
                    "restriction_onset_signed_differences_seconds": {
                        node: (
                            float(
                                new_restrictions[node]["onset_seconds"]
                                - origin_restrictions[old_key][node]["onset_seconds"]
                            )
                            if new_restrictions[node]["onset_seconds"] is not None
                            and origin_restrictions[old_key][node]["onset_seconds"] is not None
                            else None
                        )
                        for node in ("merge", "diverge")
                    },
                }
        same_time_comparisons = {
            f"{candidate}_vs_{reference}": {
                arm["arm_id"]: compare_curves(
                    samples[f"{candidate}_{arm['arm_id']}"],
                    samples[f"{reference}_{arm['arm_id']}"],
                    curves,
                )
                for arm in base["arms"]
            }
            for candidate, reference in (
                (methods[1][0], methods[0][0]),
                (methods[2][0], methods[0][0]),
                (methods[2][0], methods[1][0]),
            )
        }
        final_checks = physical_checks(summaries, per_step, factors, original_criteria)
        realized_budget = {
            "traffic_evolutions": len(summaries),
            "solver_steps_total": sum(row["budget"]["solver_steps"] for row in summaries.values()),
            "ctm_cell_updates_total": sum(
                row["budget"]["ctm_cell_updates"] for row in summaries.values()
            ),
            "by_cell": {key: row["budget"] for key, row in summaries.items()},
        }
        cohort = design["new_six_cells"]
        budget_matches = (
            realized_budget["traffic_evolutions"] == cohort["maximum_traffic_evolutions"]
            and realized_budget["solver_steps_total"] == cohort["maximum_solver_steps_total"]
            and realized_budget["ctm_cell_updates_total"]
            == cohort["maximum_ctm_cell_updates_total"]
        )
        paired_recovery = {}
        storage_fields = [f"{link}_link_storage_vehicles" for link in REF.BASE.LINK_IDS] + [
            "total_internal_storage_vehicles"
        ]
        for method, _ in methods:
            no_event, event_key = f"{method}_NO_EVENT", f"{method}_EVENT_RECOVERY"
            paired_recovery[method] = {
                "tail_storage": REF.BASE._tail_recovery(
                    samples[no_event],
                    samples[event_key],
                    tail_start_seconds=4800.0,
                    tail_end_seconds=5400.0,
                ),
                "terminal_event_minus_no_event_storage_vehicles": {
                    field: float(samples[event_key][field][-1] - samples[no_event][field][-1])
                    for field in storage_fields
                },
                "event_source_rejected_demand_vehicles": summaries[event_key][
                    "final_cumulative_source_rejected_demand_vehicles"
                ],
                "event_minus_no_event_cumulative_sink_discharge_vehicles": {
                    sink: float(
                        samples[event_key][f"cumulative_{sink}_sink_discharge_vehicles"][-1]
                        - samples[no_event][f"cumulative_{sink}_sink_discharge_vehicles"][-1]
                    )
                    for sink in ("PRIMARY", "BYPASS")
                },
            }
        result.update(
            {
                "status": "DEVELOPMENT_REFINEMENT_COMPLETED_DESCRIPTIVE"
                if all(final_checks.values()) and budget_matches
                else "DEVELOPMENT_REFINEMENT_HOLD",
                "physical_checks": final_checks,
                "execution_budget": realized_budget,
                "execution_budget_matches_registered": budget_matches,
                ("comparisons_to_original_half_second" if quarter_second
                 else "comparisons_to_original_one_second"): comparisons_to_origin,
                ("comparisons_at_quarter_second" if quarter_second
                 else "comparisons_at_half_second"): same_time_comparisons,
                ("origin_restrictions_from_recorded_summary" if quarter_second
                 else "origin_restrictions_recomputed"): origin_restrictions,
                "paired_recovery_diagnostics": paired_recovery,
                "elapsed_wall_seconds": time.perf_counter() - started,
            }
        )
        if quarter_second:
            result["fixed_green_windows_seconds"] = fixed_readout["fixed_green_windows_seconds"]
            result["exit_storage_extrema_vs_ltm"] = {
                method: {
                    arm["arm_id"]: exit_storage_extrema(
                        samples[f"{method}_{arm['arm_id']}"],
                        samples[f"{methods[0][0]}_{arm['arm_id']}"],
                    )
                    for arm in base["arms"]
                }
                for method, width in methods if width is not None
            }
            result["same_cfl_joint_refinement_common_curve_errors_vehicles"] = {
                arm["arm_id"]: compare_curves(
                    samples[f"CTM_6p25m_dt0p25_{arm['arm_id']}"],
                    origin_samples[f"CTM_12p5m_dt0p5_{arm['arm_id']}"], curves,
                )
                for arm in base["arms"]
            }
        write_outputs(
            output_dir,
            per_step,
            result,
            f"status={result['status']} physical_checks={REF.BASE._compact_json(final_checks)}\n",
        )
        return 0 if all(final_checks.values()) and budget_matches else 2
    except Exception as error:
        result.update(
            {
                "status": "EXECUTION_FAILED",
                "completed_cell_ids": list(summaries),
                "failed_cell_id": current_key,
                "error": {"type": type(error).__name__, "message": str(error)},
                "incomplete_cell_solver_steps": "unknown; no successful completion count inferred",
                "elapsed_wall_seconds": time.perf_counter() - started,
            }
        )
        write_outputs(output_dir, per_step, result, traceback.format_exc())
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--server-execution-ack", required=True)
    parser.add_argument("--origin-run-dir", required=True, type=Path)
    args = parser.parse_args()
    return run(
        args.config.resolve(),
        args.output_dir.resolve(),
        args.source_commit,
        args.server_execution_ack,
        args.origin_run_dir.resolve(),
    )


if __name__ == "__main__":
    raise SystemExit(main())

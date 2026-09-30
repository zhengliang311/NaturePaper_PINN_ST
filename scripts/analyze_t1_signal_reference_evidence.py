#!/usr/bin/env python3
"""Independently read the fixed T1 signal-reference evidence on its server."""

from __future__ import annotations

import argparse
import json
import platform
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def _maximum_absolute(values: np.ndarray) -> float | None:
    if not np.all(np.isfinite(values)):
        return None
    return float(np.max(np.abs(values)))


def _within(value: float | None, limit: float) -> bool:
    return value is not None and value <= limit


def _finite_json(value: Any) -> Any:
    if isinstance(value, float):
        return value if np.isfinite(value) else None
    if isinstance(value, dict):
        return {key: _finite_json(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_finite_json(item) for item in value]
    return value


def _cumulative(mass: np.ndarray) -> np.ndarray:
    return np.vstack((np.zeros((1, mass.shape[1])), np.cumsum(mass, axis=0)))


def _restriction(
    raw: np.ndarray, actual: np.ndarray, times: np.ndarray, tolerance: float, recovery_start: float
) -> dict[str, Any]:
    mask = (raw > tolerance) & (actual < raw - tolerance)
    indices = np.flatnonzero(mask)
    return {
        "first_interval_start_seconds": float(times[indices[0]]) if indices.size else None,
        "first_interval_end_seconds": float(times[indices[0] + 1]) if indices.size else None,
        "last_interval_end_seconds": float(times[indices[-1] + 1]) if indices.size else None,
        "first_interval_shortfall_vehicles": float(raw[indices[0]] - actual[indices[0]])
        if indices.size
        else None,
        "first_interval_shortfall_rate_vehicles_per_second": float(
            (raw[indices[0]] - actual[indices[0]]) / (times[indices[0] + 1] - times[indices[0]])
        )
        if indices.size
        else None,
        "restricted_interval_count": int(indices.size),
        "restricted_seconds_before_supply_recovery": float(
            np.sum(np.diff(times)[mask & (times[:-1] < recovery_start)])
        ),
    }


def _green_windows(
    permitted: np.ndarray,
    actual: np.ndarray,
    receiving: np.ndarray,
    times: np.ndarray,
    windows: list[list[float]],
    tolerance: float,
    capacity: float,
) -> list[dict[str, Any]]:
    dt = np.diff(times)
    requested = permitted.sum(1)
    shortfall = requested - actual.sum(1)
    restricted = (requested > tolerance) & (shortfall > tolerance)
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
                    int(np.argmax(permitted[first]))
                ] if first is not None else None,
                "restricted_interval_count": int(indices.size),
                "minimum_receiving_fraction_of_capacity": float(
                    np.min(receiving[mask] / (capacity * dt[mask]))
                ),
                "maximum_shortfall_vehicles_per_second": float(np.max(shortfall[mask] / dt[mask])),
                "integrated_sending_opportunity_shortfall_vehicles": float(shortfall[mask].sum()),
            }
        )
    return rows


def _exit_extrema(
    candidate: dict[str, np.ndarray], reference: dict[str, np.ndarray]
) -> dict[str, Any]:
    storage = np.column_stack(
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
        index = int(np.argmax(np.abs(storage[:, column])))
        extrema.append(
            {
                "exit": link,
                "time_seconds": float(candidate["time_seconds"][index]),
                "signed_storage_error_vehicles": float(storage[index, column]),
                "both_exit_storage_errors_vehicles": storage[index].tolist(),
                "cumulative_arrival_errors_vehicles": arrivals[index].tolist(),
                "cumulative_departure_errors_vehicles": departures[index].tolist(),
            }
        )
    return {
        "sampling_interval_seconds": 10.0,
        "extrema": extrema,
        "maximum_abs_primary_minus_three_bypass_error_vehicles": float(
            np.max(np.abs(storage[:, 0] - 3.0 * storage[:, 1]))
        ),
    }


def analyze(
    run_dir: Path, config_path: Path, output: Path, origin_run_dir: Path | None = None
) -> None:
    if platform.system() != "Linux":
        raise RuntimeError("T1 traffic-result analysis is restricted to the server")
    if output.exists():
        raise FileExistsError(f"analysis output already exists: {output}")
    design = json.loads(config_path.read_text(encoding="utf-8"))
    refinement = design["design_id"] in (
        "T1_SIGNAL_REFERENCE_SPACE_TIME_REFINEMENT_DEVELOPMENT",
        "T1_SIGNAL_REFERENCE_QUARTER_SECOND_DEVELOPMENT",
    )
    quarter_second = design["design_id"] == "T1_SIGNAL_REFERENCE_QUARTER_SECOND_DEVELOPMENT"
    if refinement:
        if origin_run_dir is None:
            raise ValueError("refinement readout requires the original server evidence")
        signal = json.loads((ROOT / design["signal_design_path"]).read_text(encoding="utf-8"))
        base = json.loads((ROOT / design["base_design_path"]).read_text(encoding="utf-8"))
        cohort = design["new_six_cells"]
        base["simulation"]["time_step_seconds"] = cohort["time_step_seconds"]
        base["simulation"]["common_output_interval_seconds"] = cohort[
            "common_output_interval_seconds"
        ]
        methods = [row["method_id"] for row in cohort["methods"]]
        ctm_widths = {
            row["method_id"]: row["cell_width_m"]
            for row in cohort["methods"]
            if row["cell_width_m"] is not None
        }
        if quarter_second:
            expected_methods = ["LTM_dt0p25", "CTM_12p5m_dt0p25", "CTM_6p25m_dt0p25"]
            if (
                cohort["time_step_seconds"] != 0.25 or methods != expected_methods
                or list(ctm_widths.values()) != [12.5, 6.25]
                or design["origin_result_commit"]
                != "393e4d32d7d421d1ebe9d16ea2013151d4db5649"
                or design["origin_method_pairs"]
                != {"LTM_dt0p25": "LTM_dt0p5", "CTM_12p5m_dt0p25": "CTM_12p5m_dt0p5"}
            ):
                raise ValueError("the registered quarter-second methods or origin differ")
            fixed_readout = design["readout_fixed_before_new_results"]
            if (
                fixed_readout["fixed_green_windows_seconds"]
                != [[1680, 1706], [1710, 1736], [1740, 1766], [1770, 1796]]
                or fixed_readout["exit_storage_extrema_output_interval_seconds"] != 10.0
                or fixed_readout["receiving_restriction_flow_rate_tolerance_vehicles_per_second"]
                != 1e-10
            ):
                raise ValueError("the fixed quarter-second readout differs")
        ltm_method = methods[0]
        base["criteria"]["restriction_flow_tolerance_vehicles_per_step"] = (
            design["readout_fixed_before_new_results"][
                "receiving_restriction_flow_rate_tolerance_vehicles_per_second"
            ]
            * cohort["time_step_seconds"]
        )
    else:
        signal = design
        base = json.loads((ROOT / design["base_config_path"]).read_text(encoding="utf-8"))
        methods = design["comparison"]["methods"]
        ltm_method = "LTM"
        ctm_widths = dict(
            zip(
                [method for method in methods if method != ltm_method],
                base["simulation"]["ctm_cell_widths_m"],
                strict=True,
            )
        )
    summary = json.loads((run_dir / "run-summary.json").read_text(encoding="utf-8"))
    criteria = signal["comparison"]["development_acceptance"]
    dt = float(base["simulation"]["time_step_seconds"])
    steps = int(base["simulation"]["duration_seconds"] / dt)
    stride = int(base["simulation"]["common_output_interval_seconds"] / dt)
    tolerance = float(base["criteria"]["restriction_flow_tolerance_vehicles_per_step"])
    fd = base["fundamental_diagram"]
    v, w, jam = (
        float(fd[key])
        for key in (
            "free_flow_speed_mps",
            "congestion_wave_speed_mps",
            "jam_density_vehicles_per_m",
        )
    )
    capacity = v * w * jam / (v + w)
    cap_mass = capacity * dt
    links = base["network"]["links"]
    link_ids = [row["link_id"] for row in links]
    lengths = np.asarray([row["length_m"] for row in links], dtype=np.float64)
    storage_limits = lengths * jam
    ratios = np.asarray(base["network"]["diverge"]["turning_ratios"])
    event = next(row for row in base["arms"] if row["arm_id"] == "EVENT_RECOVERY")
    recovery_start = float(event["plateau_end_seconds"])
    phase_steps = [int(row["duration_seconds"] / dt) for row in signal["signal_cycle"]]
    cycle_rows = np.repeat(
        np.asarray([row["movement_factors"] for row in signal["signal_cycle"]]),
        phase_steps,
        axis=0,
    )
    expected_factors = cycle_rows[np.arange(steps) % cycle_rows.shape[0]]
    if np.any(np.count_nonzero(expected_factors > 0, axis=1) > 1):
        raise ValueError("this reference analysis requires the fixed single-active phase table")
    expected_segments = np.repeat(
        np.arange(len(signal["signal_cycle"])),
        phase_steps,
    )[np.arange(steps) % cycle_rows.shape[0]]
    run_metrics: dict[str, Any] = {}
    samples: dict[str, dict[str, np.ndarray]] = {}
    storage_histories: dict[str, np.ndarray] = {}
    rejected_histories: dict[str, np.ndarray] = {}
    independent_hard_total = 0
    maximum_relative_ledger: float | None = 0.0
    storage_bad_total = 0

    with np.load(run_dir / "per-step-evidence.npz", allow_pickle=False) as evidence:
        times = evidence["time_seconds"]
        if not np.array_equal(times, np.arange(steps + 1) * dt):
            raise ValueError("the recorded state-time grid differs from the fixed configuration")
        factors = evidence["signal_factors"]
        phase_error = _maximum_absolute(factors - expected_factors)
        segment_mismatches = int(
            np.count_nonzero(evidence["signal_segment_index"] != expected_segments)
        )
        conflict_count = int(np.count_nonzero(np.all(factors > 0, axis=1)))
        for arm in base["arms"]:
            for method in methods:
                key = f"{method}_{arm['arm_id']}"
                names = (
                    "merge_raw",
                    "merge_permitted",
                    "merge_actual",
                    "merge_outgoing",
                    "merge_receiving",
                    "diverge_raw",
                    "diverge_actual",
                    "diverge_outgoing",
                    "diverge_receiving",
                    "diverge_effective_receiving",
                    "source_request",
                    "source_admission",
                    "source_rejected",
                    "sink_supply",
                    "sink_discharge",
                    "link_storage",
                    "ledger_residual",
                )
                a = {name: evidence[f"{key}__{name}"] for name in names}
                n = a["link_storage"]
                if n.shape != (steps + 1, len(links)):
                    raise ValueError(f"{key}: incomplete five-link state history")
                storage_histories[key] = n
                rejected_histories[key] = a["source_rejected"]
                nonfinite_count = sum(
                    int(np.count_nonzero(~np.isfinite(a[name])))
                    for name in (
                        "source_request",
                        "source_admission",
                        "source_rejected",
                        "sink_discharge",
                        "merge_actual",
                        "diverge_outgoing",
                        "link_storage",
                        "ledger_residual",
                    )
                )
                source_identity = a["source_request"] - a["source_admission"] - a["source_rejected"]
                merge = a["merge_actual"]
                outgoing = a["diverge_outgoing"]
                node_residual = np.column_stack(
                    (
                        merge.sum(1) - a["merge_outgoing"],
                        a["diverge_actual"] - outgoing.sum(1),
                    )
                )
                active = outgoing.sum(1) > tolerance
                ratio_error = (
                    _maximum_absolute(outgoing[active] / outgoing[active].sum(1)[:, None] - ratios)
                    if np.any(active)
                    else 0.0
                )
                if method == ltm_method:
                    entries = evidence[f"{key}__cumulative_entries"]
                    exits = evidence[f"{key}__cumulative_exits"]
                    free_lags = np.rint(lengths / (v * dt)).astype(int)
                    backward_lags = np.rint(lengths / (w * dt)).astype(int)
                    indices = np.arange(steps)[:, None] + 1
                    columns = np.arange(len(links))
                    sending = np.clip(
                        entries[np.maximum(indices - free_lags, 0), columns] - exits[:-1],
                        0,
                        cap_mass,
                    )
                    receiving = np.clip(
                        exits[np.maximum(indices - backward_lags, 0), columns]
                        + storage_limits
                        - entries[:-1],
                        0,
                        cap_mass,
                    )
                    method_hard = int(
                        np.count_nonzero(n < -tolerance)
                        + np.count_nonzero(n > storage_limits + tolerance)
                        + np.count_nonzero(np.diff(entries, axis=0) < -tolerance)
                        + np.count_nonzero(np.diff(exits, axis=0) < -tolerance)
                        + np.count_nonzero(merge > a["merge_permitted"] + tolerance)
                        + np.count_nonzero(merge.sum(1) > a["merge_receiving"] + tolerance)
                    )
                    method_errors = {
                        "recorded_link_sending_vs_cumulative_formula": _maximum_absolute(
                            evidence[f"{key}__link_sending"] - sending
                        ),
                        "recorded_link_receiving_vs_cumulative_formula": _maximum_absolute(
                            evidence[f"{key}__link_receiving"] - receiving
                        ),
                        "storage_vs_cumulative_entries_minus_exits": _maximum_absolute(
                            n - entries + exits
                        ),
                    }
                    receiving_for_diverge = receiving[:, 3:]
                    factor_count_provenance = "phase-permitted mass independently checked"
                else:
                    density = evidence[f"{key}__cell_density"]
                    width = float(ctm_widths[method])
                    if density.shape != (steps + 1, len(links), int(lengths[0] / width)):
                        raise ValueError(f"{key}: density export differs from its declared grid")
                    sending = np.minimum(v * density[:-1, :, -1], capacity) * dt
                    receiving = np.minimum(w * (jam - density[:-1, :, 0]), capacity) * dt
                    factor_mismatches = int(summary["runs"][key]["factor_mismatch_count"])
                    method_hard = int(
                        np.count_nonzero(density < -tolerance)
                        + np.count_nonzero(density > jam + tolerance)
                        + factor_mismatches
                    )
                    method_errors = {
                        "storage_vs_cell_density_integral": _maximum_absolute(
                            n - density.sum(2) * width
                        ),
                        "boundary_density_vs_full_density": _maximum_absolute(
                            evidence[f"{key}__boundary_cell_density"] - density[:, :, [0, -1]]
                        ),
                        "full_density_nonfinite_count": int(
                            np.count_nonzero(~np.isfinite(density))
                        ),
                        "recorded_cell_width_error_m": abs(
                            float(summary["runs"][key]["cell_width_m"]) - width
                        ),
                    }
                    receiving_for_diverge = np.minimum(receiving[:, 3:], ratios * cap_mass)
                    factor_count_provenance = (
                        "recorded factor_mismatch_count; permitted mass independently checked"
                    )
                expected_permission = np.minimum(sending[:, :2], expected_factors * cap_mass)
                expected_merge = np.minimum(expected_permission, receiving[:, 2, None])
                expected_diverge = np.minimum.reduce(
                    (
                        sending[:, 2],
                        receiving_for_diverge[:, 0] / ratios[0],
                        receiving_for_diverge[:, 1] / ratios[1],
                    )
                )
                expected_request = np.tile(
                    capacity
                    * dt
                    * np.asarray(
                        [
                            source["scheduled_demand_fraction_of_capacity"]
                            for source in base["network"]["external_sources"]
                        ]
                    ),
                    (steps, 1),
                )
                start = times[:-1]
                primary_factor = np.ones(steps)
                if arm["arm_id"] == "EVENT_RECOVERY":
                    onset, end = float(arm["onset_seconds"]), float(arm["recovery_end_seconds"])
                    reduced = float(arm["plateau_supply_fraction_of_capacity"])
                    recovered = float(arm["recovered_supply_fraction_of_capacity"])
                    primary_factor[:] = recovered
                    primary_factor[(start >= onset) & (start < recovery_start)] = reduced
                    ramp = (start >= recovery_start) & (start < end)
                    primary_factor[ramp] = reduced + (recovered - reduced) * (
                        start[ramp] + 0.5 * dt - recovery_start
                    ) / (end - recovery_start)
                expected_supply = cap_mass * np.column_stack((primary_factor, np.ones(steps)))
                net = np.column_stack(
                    (
                        a["source_admission"][:, 0] - merge[:, 0],
                        a["source_admission"][:, 1] - merge[:, 1],
                        a["merge_outgoing"] - a["diverge_actual"],
                        outgoing[:, 0] - a["sink_discharge"][:, 0],
                        outgoing[:, 1] - a["sink_discharge"][:, 1],
                    )
                )
                admissions = _cumulative(a["source_admission"])
                discharges = _cumulative(a["sink_discharge"])
                ledger = n.sum(1) - admissions.sum(1) + discharges.sum(1)
                ledger_error = _maximum_absolute(ledger)
                scale = max(
                    1.0,
                    float(np.max(np.abs(n.sum(1)))),
                    float(np.sum(a["source_admission"])),
                    float(np.sum(a["sink_discharge"])),
                )
                relative_ledger = ledger_error / scale if ledger_error is not None else None
                if maximum_relative_ledger is not None:
                    maximum_relative_ledger = (
                        max(maximum_relative_ledger, relative_ledger)
                        if relative_ledger is not None
                        else None
                    )
                hard_counts = {
                    "method_domain_and_recorded_factor_count": method_hard,
                    "nonfinite_values": nonfinite_count,
                    "negative_flows": sum(
                        int(np.count_nonzero(a[name] < -tolerance))
                        for name in (
                            "source_admission",
                            "source_rejected",
                            "sink_discharge",
                            "merge_actual",
                            "diverge_outgoing",
                        )
                    ),
                    "flow_bounds": int(
                        np.count_nonzero(a["source_admission"] > a["source_request"] + tolerance)
                        + np.count_nonzero(a["sink_discharge"] > a["sink_supply"] + tolerance)
                        + np.count_nonzero(merge > a["merge_permitted"] + tolerance)
                        + np.count_nonzero(a["diverge_actual"] > a["diverge_raw"] + tolerance)
                    ),
                    "source_decomposition": int(
                        np.count_nonzero(np.abs(source_identity) > tolerance)
                    ),
                    "node_conservation": int(np.count_nonzero(np.abs(node_residual) > tolerance)),
                    "fifo_ratio": int(not _within(ratio_error, tolerance)),
                }
                hard_count = sum(hard_counts.values())
                independent_hard_total += hard_count
                storage_bad_total += int(
                    np.count_nonzero(~np.isfinite(n)) + np.count_nonzero(n < -tolerance)
                )
                errors = {
                    "merge_raw_vs_link_sending": _maximum_absolute(a["merge_raw"] - sending[:, :2]),
                    "permission_vs_signal_and_sending": _maximum_absolute(
                        a["merge_permitted"] - expected_permission
                    ),
                    "merge_receiving_vs_link_receiving": _maximum_absolute(
                        a["merge_receiving"] - receiving[:, 2]
                    ),
                    "merge_actual_vs_single_active_node_formula": _maximum_absolute(
                        merge - expected_merge
                    ),
                    "diverge_raw_vs_link_sending": _maximum_absolute(
                        a["diverge_raw"] - sending[:, 2]
                    ),
                    "diverge_receiving_vs_link_receiving": _maximum_absolute(
                        a["diverge_receiving"] - receiving[:, 3:]
                    ),
                    "diverge_effective_receiving_vs_node_formula": _maximum_absolute(
                        a["diverge_effective_receiving"] - receiving_for_diverge
                    ),
                    "diverge_actual_vs_fifo_formula": _maximum_absolute(
                        a["diverge_actual"] - expected_diverge
                    ),
                    "diverge_outgoing_vs_fifo_ratios": _maximum_absolute(
                        outgoing - expected_diverge[:, None] * ratios
                    ),
                    "source_request_vs_fixed_demand": _maximum_absolute(
                        a["source_request"] - expected_request
                    ),
                    "source_admission_vs_receiving": _maximum_absolute(
                        a["source_admission"] - np.minimum(expected_request, receiving[:, :2])
                    ),
                    "sink_supply_vs_fixed_profile": _maximum_absolute(
                        a["sink_supply"] - expected_supply
                    ),
                    "sink_discharge_vs_sending_and_supply": _maximum_absolute(
                        a["sink_discharge"] - np.minimum(sending[:, 3:], expected_supply)
                    ),
                    "source_decomposition": _maximum_absolute(source_identity),
                    "node_conservation": _maximum_absolute(node_residual),
                    "per_link_step_ledger": _maximum_absolute(np.diff(n, axis=0) - net),
                    "recorded_ledger_vs_independent_ledger": _maximum_absolute(
                        a["ledger_residual"] - ledger
                    ),
                    "initial_empty_storage": _maximum_absolute(n[0]),
                }
                run_metrics[key] = {
                    "errors_vehicles": errors,
                    "method_diagnostics": method_errors,
                    "errors_within_existing_flow_tolerance": {
                        name: _within(value, tolerance) for name, value in errors.items()
                    },
                    "hard_violation_counts_recomputed": hard_counts,
                    "hard_violation_count_recomputed": hard_count,
                    "hard_violation_count_recorded": summary["runs"][key]["hard_violation_count"],
                    "hard_violation_count_matches_recorded": hard_count
                    == summary["runs"][key]["hard_violation_count"],
                    "actual_fifo_ratio_max_absolute_error": ratio_error,
                    "factor_count_provenance": factor_count_provenance,
                    "maximum_absolute_global_ledger_error_vehicles": ledger_error,
                    "maximum_relative_global_ledger_error": relative_ledger,
                    "final_source_rejected_demand_vehicles": a["source_rejected"].sum(0).tolist(),
                    "merge_receiving_restriction": _restriction(
                        expected_permission.sum(1), merge.sum(1), times, tolerance, recovery_start
                    ),
                    "diverge_receiving_restriction": _restriction(
                        sending[:, 2], a["diverge_actual"], times, tolerance, recovery_start
                    ),
                }
                if quarter_second:
                    run_metrics[key]["fixed_green_window_diagnostics"] = _green_windows(
                        expected_permission, merge, receiving[:, 2], times,
                        fixed_readout["fixed_green_windows_seconds"], tolerance, capacity,
                    )
                recorded_samples = {
                    name: evidence[f"{key}__sampled_{name}"]
                    for name in ["time_seconds"] + base["comparison"]["common_curves"]
                }
                reconstructed = {
                    "time_seconds": times,
                    "total_internal_storage_vehicles": n.sum(1),
                }
                cumulative_fields = {
                    "planned_demand": _cumulative(a["source_request"]),
                    "admission": admissions,
                    "rejected_demand": _cumulative(a["source_rejected"]),
                    "merge": _cumulative(merge),
                    "sink_discharge": discharges,
                    "diverge": _cumulative(outgoing),
                }
                for index, source in enumerate(("SOURCE_A", "SOURCE_B")):
                    for field in ("planned_demand", "admission", "rejected_demand"):
                        reconstructed[f"cumulative_{source}_{field}_vehicles"] = cumulative_fields[
                            field
                        ][:, index]
                    reconstructed[f"cumulative_merge_{source}_vehicles"] = cumulative_fields[
                        "merge"
                    ][:, index]
                for index, sink in enumerate(("PRIMARY", "BYPASS")):
                    reconstructed[f"cumulative_{sink}_sink_discharge_vehicles"] = cumulative_fields[
                        "sink_discharge"
                    ][:, index]
                    reconstructed[f"cumulative_diverge_{sink}_vehicles"] = cumulative_fields[
                        "diverge"
                    ][:, index]
                for index, link_id in enumerate(link_ids):
                    reconstructed[f"{link_id}_link_storage_vehicles"] = n[:, index]
                run_metrics[key]["sampled_curve_export_errors"] = {
                    name: _maximum_absolute(recorded_samples[name] - values[::stride])
                    for name, values in reconstructed.items()
                }
                samples[key] = {name: values[::stride] for name, values in reconstructed.items()}

    comparisons: dict[str, Any] = {}
    for method in ctm_widths:
        comparisons[method] = {
            arm["arm_id"]: {
                name: _maximum_absolute(
                    samples[f"{method}_{arm['arm_id']}"][name]
                    - samples[f"{ltm_method}_{arm['arm_id']}"][name]
                )
                for name in base["comparison"]["common_curves"]
            }
            for arm in base["arms"]
        }
    no_event_rejected = [
        value
        for key, metrics in run_metrics.items()
        if key.endswith("_NO_EVENT")
        for value in metrics["final_source_rejected_demand_vehicles"]
    ]
    checks = {
        "no_conflicting_positive_grants": conflict_count
        <= criteria["positive_grant_on_both_conflicting_movements_count"],
        "no_node_or_signal_hard_violation": independent_hard_total
        <= criteria["node_or_signal_hard_violation_count"],
        "finite_nonnegative_storage": storage_bad_total
        <= criteria["nonfinite_or_negative_storage_count"],
        "vehicle_ledger": _within(
            maximum_relative_ledger, criteria["maximum_relative_open_boundary_ledger_error"]
        ),
        "no_event_external_admission": all(
            _within(value, criteria["no_event_external_rejected_demand_max_vehicles_per_source"])
            for value in no_event_rejected
        ),
    }
    if not refinement:
        checks.update(
            {
                "ctm50_curve_agreement": all(
                    _within(
                        value,
                        criteria["ctm50_vs_ltm_max_abs_common_cumulative_curve_error_vehicles"],
                    )
                    for arm in comparisons["CTM_50m"].values()
                    for value in arm.values()
                ),
                "ctm25_curve_agreement": all(
                    _within(
                        value,
                        criteria["ctm25_vs_ltm_max_abs_common_cumulative_curve_error_vehicles"],
                    )
                    for arm in comparisons["CTM_25m"].values()
                    for value in arm.values()
                ),
            }
        )
    recovery = {}
    for method in methods:
        event_key, baseline_key = f"{method}_EVENT_RECOVERY", f"{method}_NO_EVENT"
        difference = storage_histories[event_key] - storage_histories[baseline_key]
        paired = np.column_stack((difference, difference.sum(1)))
        tail_start = float(base["criteria"]["tail_start_seconds"])
        tail_end = float(base["criteria"]["tail_end_seconds"])
        full_tail = (times >= tail_start) & (times <= tail_end)
        sample_times = samples[baseline_key]["time_seconds"]
        common_tail = (sample_times >= tail_start) & (sample_times <= tail_end)
        storage_fields = [f"{link_id}_link_storage_vehicles" for link_id in link_ids] + [
            "total_internal_storage_vehicles"
        ]
        recovery[method] = {
            "storage_field_order": storage_fields,
            "terminal_event_minus_no_event_vehicles": paired[-1].tolist(),
            (
                "full_quarter_second_tail_max_absolute_vehicles" if quarter_second
                else "full_half_second_tail_max_absolute_vehicles" if refinement
                else "full_one_second_tail_max_absolute_vehicles"
            ): [_maximum_absolute(paired[full_tail, i]) for i in range(paired.shape[1])],
            "common_ten_second_tail_max_absolute_vehicles": {
                field: _maximum_absolute(
                    samples[event_key][field][common_tail]
                    - samples[baseline_key][field][common_tail]
                )
                for field in storage_fields
            },
            "full_tail_state_count": int(np.count_nonzero(full_tail)),
            "common_tail_state_count": int(np.count_nonzero(common_tail)),
            "event_source_rejected_demand_vehicles": rejected_histories[event_key].sum(0).tolist(),
            "no_event_source_rejected_demand_vehicles": rejected_histories[baseline_key]
            .sum(0)
            .tolist(),
            "event_minus_no_event_cumulative_sink_discharge_vehicles": [
                float(
                    samples[event_key][f"cumulative_{sink}_sink_discharge_vehicles"][-1]
                    - samples[baseline_key][f"cumulative_{sink}_sink_discharge_vehicles"][-1]
                )
                for sink in ("PRIMARY", "BYPASS")
            ],
        }
    result = {
        "design_id": design["design_id"],
        "source_commit": summary["source_commit"],
        "recorded_run_status": summary["status"],
        "analysis_role": "independent_readout_of_synthetic_reference_evidence",
        "phase_diagnostics": {
            "maximum_factor_error": phase_error,
            "segment_mismatch_count": segment_mismatches,
            "conflicting_positive_grant_count": conflict_count,
        },
        "run_metrics": run_metrics,
        "ctm_vs_ltm_common_curve_max_absolute_errors_vehicles": comparisons,
        "paired_recovery_diagnostics": recovery,
        "interpretation": {
            "receiving_onsets": (
                f"first affected {dt}-second interval, with its start and end reported"
            ),
            "continuous_bounds": (
                "1680/1980 s existence bounds are analytical references, "
                "not additional acceptance criteria"
            ),
            "flow_shortfall": (
                "interval sending opportunities do not count distinct blocked vehicles"
            ),
            "rejected_demand": (
                "unadmitted scheduled demand is discarded rather than queued or later readmitted"
            ),
            "diagnostic_flags": (
                "formula/export errors are separate diagnostics; "
                "original acceptance conditions are unchanged"
            ),
        },
    }
    if refinement:
        result["physical_checks_recomputed"] = checks
        result["physical_check_agreement_with_recorded"] = {
            name: value == summary["physical_checks"][name] for name, value in checks.items()
        }
        origin_summary = json.loads(
            (origin_run_dir / "run-summary.json").read_text(encoding="utf-8")
        )
        if origin_summary["source_commit"] != design["origin_result_commit"]:
            raise ValueError("original source differs from the registered comparison")
        if quarter_second:
            if origin_summary["design_id"] != "T1_SIGNAL_REFERENCE_SPACE_TIME_REFINEMENT_DEVELOPMENT":
                raise ValueError("the quarter-second origin is not the registered half-second design")
            origin_pairs = design["origin_method_pairs"]
        else:
            origin_pairs = {"LTM_dt0p5": "LTM", "CTM_25m_dt0p5": "CTM_25m"}
        with np.load(origin_run_dir / "per-step-evidence.npz", allow_pickle=False) as origin:
            temporal_comparisons = {}
            for method, origin_method in origin_pairs.items():
                temporal_comparisons[method] = {}
                for arm in base["arms"]:
                    arm_id = arm["arm_id"]
                    origin_key = f"{origin_method}_{arm_id}__sampled_"
                    if not np.array_equal(
                        origin[origin_key + "time_seconds"],
                        samples[f"{method}_{arm_id}"]["time_seconds"],
                    ):
                        raise ValueError("original and refined common clocks differ")
                    temporal_comparisons[method][arm_id] = {
                        name: _maximum_absolute(
                            samples[f"{method}_{arm_id}"][name] - origin[origin_key + name]
                        )
                        for name in base["comparison"]["common_curves"]
                    }
            result["temporal_refinement_common_curve_errors_vehicles"] = temporal_comparisons
            if quarter_second:
                result["same_cfl_joint_refinement_common_curve_errors_vehicles"] = {
                    arm["arm_id"]: {
                        name: _maximum_absolute(
                            samples[f"CTM_6p25m_dt0p25_{arm['arm_id']}"][name]
                            - origin[f"CTM_12p5m_dt0p5_{arm['arm_id']}__sampled_{name}"]
                        )
                        for name in base["comparison"]["common_curves"]
                    }
                    for arm in base["arms"]
                }
        coarse, fine = list(ctm_widths)
        result["spatial_refinement_common_curve_errors_vehicles"] = {
            arm["arm_id"]: {
                name: _maximum_absolute(
                    samples[f"{fine}_{arm['arm_id']}"][name]
                    - samples[f"{coarse}_{arm['arm_id']}"][name]
                )
                for name in base["comparison"]["common_curves"]
            }
            for arm in base["arms"]
        }
        if quarter_second:
            result["fixed_green_windows_seconds"] = fixed_readout["fixed_green_windows_seconds"]
            result["exit_storage_extrema_vs_ltm"] = {
                method: {
                    arm["arm_id"]: _exit_extrema(
                        samples[f"{method}_{arm['arm_id']}"],
                        samples[f"{ltm_method}_{arm['arm_id']}"],
                    )
                    for arm in base["arms"]
                }
                for method in ctm_widths
            }
            budget = {
                "traffic_evolutions": len(methods) * len(base["arms"]),
                "solver_steps_total": steps * len(methods) * len(base["arms"]),
                "ctm_cell_updates_total": steps * len(base["arms"]) * sum(
                    int(np.sum(lengths / width)) for width in ctm_widths.values()
                ),
            }
            result["execution_budget_recomputed"] = budget
            result["execution_budget_matches_registered"] = all(
                value == cohort[f"maximum_{name}"] for name, value in budget.items()
            )
    else:
        result["frozen_seven_checks_recomputed"] = checks
        result["frozen_check_agreement_with_recorded"] = {
            name: value == summary["checks"][name] for name, value in checks.items()
        }
    output.write_text(
        json.dumps(_finite_json(result), allow_nan=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", required=True, type=Path)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--origin-run-dir", type=Path)
    args = parser.parse_args()
    analyze(
        args.run_dir.resolve(),
        args.config.resolve(),
        args.output.resolve(),
        args.origin_run_dir.resolve() if args.origin_run_dir is not None else None,
    )


if __name__ == "__main__":
    main()

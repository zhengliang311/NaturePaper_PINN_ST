#!/usr/bin/env python3
"""Server-only physical T1 signal/merge reference with an independent LTM."""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
for module_root in (ROOT / "scripts", ROOT / "src"):
    if str(module_root) not in sys.path:
        sys.path.insert(0, str(module_root))

import run_t1_physical_merge_diverge_ltm_ctm_v01 as BASE  # noqa: E402
from cascade_pinn.physics import (  # noqa: E402
    SignalConfiguration,
    SignalMovement,
    SignalPhase,
)


_CYCLE = (
    ("A_GREEN", 26, (1.0, 0.0)),
    ("A_YELLOW", 3, (0.0, 0.0)),
    ("ALL_RED_AB", 1, (0.0, 0.0)),
    ("B_GREEN", 26, (0.0, 1.0)),
    ("B_YELLOW", 3, (0.0, 0.0)),
    ("ALL_RED_BA", 1, (0.0, 0.0)),
)
_METHODS = (
    ("LTM", None),
    ("CTM_50m", 50.0),
    ("CTM_25m", 25.0),
)


def build_phase_schedule(
    design: dict[str, Any], base: dict[str, Any]
) -> tuple[np.ndarray, np.ndarray]:
    """Build the prespecified zero-traffic phase table on the one-second grid."""

    simulation = base["simulation"]
    if (
        simulation["duration_seconds"] != 5400
        or simulation["time_step_seconds"] != 1.0
        or design["signal_node_id"] != BASE.MERGE_ID
        or design["signal_movement_order"]
        != ["SOURCE_A_TO_TRUNK", "SOURCE_B_TO_TRUNK"]
        or design["signal_cycle_seconds"] != 60
    ):
        raise ValueError("the fixed physical-time signal cohort was changed")
    declared = tuple(
        (
            row["segment_id"],
            row["duration_seconds"],
            tuple(row["movement_factors"]),
        )
        for row in design["signal_cycle"]
    )
    if declared != _CYCLE:
        raise ValueError("the fixed 60-second phase sequence was changed")
    if tuple(row["arm_id"] for row in base["arms"]) != (
        "NO_EVENT",
        "EVENT_RECOVERY",
    ):
        raise ValueError("the fixed no-event/event pairing was changed")
    if tuple(design["comparison"]["methods"]) != tuple(row[0] for row in _METHODS):
        raise ValueError("the fixed independent-LTM/CTM cohort was changed")

    movements = (
        SignalMovement("SOURCE_A", "TRUNK"),
        SignalMovement("SOURCE_B", "TRUNK"),
    )
    controller = SignalConfiguration(
        movements=movements,
        phases=(
            SignalPhase("A", (movements[0],)),
            SignalPhase("B", (movements[1],)),
        ),
        conflicts=((movements[0], movements[1]),),
        dt=1.0,
        minimum_green=26.0,
        yellow=3.0,
        all_red=1.0,
        yellow_factor=0.0,
    )
    state = controller.initial_state("A")
    cycle_rows = [
        (segment_index, expected)
        for segment_index, (_, duration, expected) in enumerate(_CYCLE)
        for _ in range(duration)
    ]
    factors = np.empty((5400, 2), dtype=np.float64)
    segment_index = np.empty(5400, dtype=np.int8)
    for step in range(5400):
        request = None
        if step % 30 == 26:
            request = "B" if (step // 30) % 2 == 0 else "A"
        result = state.step(request)
        expected_segment, expected_factors = cycle_rows[step % 60]
        if not np.array_equal(result.movement_factors, expected_factors):
            raise RuntimeError("controller factors differ from the fixed phase table")
        factors[step] = result.movement_factors
        segment_index[step] = expected_segment
        state = result.next_state
    return factors, segment_index


def _movement_summary(
    summary: dict[str, Any], permitted: np.ndarray, actual: np.ndarray
) -> dict[str, Any]:
    restriction = summary.pop("merge_restriction")
    restricted_steps = np.flatnonzero(
        (np.sum(permitted, axis=1) > 1e-10)
        & (np.sum(actual, axis=1) < np.sum(permitted, axis=1) - 1e-10)
    )
    summary["downstream_receiving_restriction_at_merge"] = {
        "first_restricted_phase_permitted_step_seconds": restriction["onset_seconds"],
        "last_restricted_phase_permitted_step_end_seconds": (
            float(restricted_steps[-1] + 1) if restricted_steps.size else None
        ),
        "restricted_phase_permitted_step_count": restriction["restricted_step_count"],
        "restricted_phase_permitted_seconds_before_recovery": restriction[
            "duration_before_pre_recovery_end_seconds"
        ],
    }
    summary["total_merge_actual_flow_vehicles"] = np.sum(actual, axis=0).tolist()
    summary["maximum_movement_flow_above_phase_permission_vehicles"] = float(
        np.max(actual - permitted)
    )
    return summary


def _run_ltm(
    base: dict[str, Any], arm: dict[str, Any], factors: np.ndarray
) -> tuple[dict[str, Any], dict[str, np.ndarray], dict[str, np.ndarray]]:
    started = time.perf_counter()
    fd = base["fundamental_diagram"]
    simulation = base["simulation"]
    dt = float(simulation["time_step_seconds"])
    steps = int(simulation["duration_seconds"] / dt)
    source_rates, sink_rates = BASE._boundary_rates(base, arm)
    result = BASE.run_empty_merge_diverge_ltm(
        link_lengths_m=BASE._link_lengths(base),
        free_flow_speed_mps=float(fd["free_flow_speed_mps"]),
        congestion_wave_speed_mps=float(fd["congestion_wave_speed_mps"]),
        jam_density_vehicles_per_m=float(fd["jam_density_vehicles_per_m"]),
        dt_seconds=dt,
        steps=steps,
        source_demand_rates_vehicles_per_second=source_rates,
        sink_supply_rates_vehicles_per_second=sink_rates,
        merge_movement_factors_by_step=factors,
    )
    raw = result.link_sending_mass[:, :2]
    permitted = result.merge_phase_permitted_mass
    actual = result.merge_incoming_mass
    tolerance = 1e-10
    storage = result.link_vehicle_storage
    hard_violations = int(
        np.count_nonzero(storage < -tolerance)
        + np.count_nonzero(storage > result.link_storage_vehicles[None, :] + tolerance)
        + np.count_nonzero(np.diff(result.cumulative_entries, axis=0) < -tolerance)
        + np.count_nonzero(np.diff(result.cumulative_exits, axis=0) < -tolerance)
        + np.count_nonzero(actual > permitted + tolerance)
        + np.count_nonzero(
            np.sum(actual, axis=1) > result.link_receiving_mass[:, 2] + tolerance
        )
    )
    summary, sampled = BASE._summarize_histories(
        config=base,
        arm=arm,
        method="INDEPENDENT_CUMULATIVE_CURVE_LTM_SIGNAL",
        times=result.times_seconds,
        source_request_mass=result.source_request_mass,
        source_admission_mass=result.source_admission_mass,
        source_rejected_mass=result.source_rejected_mass,
        sink_supply_mass=sink_rates * dt,
        sink_discharge_mass=result.sink_discharge_mass,
        merge_raw_incoming_mass=permitted,
        merge_actual_incoming_mass=actual,
        diverge_raw_incoming_mass=result.link_sending_mass[:, 2],
        diverge_actual_incoming_mass=np.sum(result.diverge_outgoing_mass, axis=1),
        diverge_outgoing_mass=result.diverge_outgoing_mass,
        link_storage=storage,
        ledger_residual=result.ledger_residual,
        hard_violation_count=hard_violations,
        node_conservation_residual=np.zeros((steps, 2), dtype=np.float64),
        budget={
            "solver_steps": result.solver_steps,
            "ltm_link_steps": result.ltm_link_steps,
            "ltm_node_steps": result.ltm_node_steps,
            "ltm_boundary_steps": result.ltm_boundary_steps,
            "sending_and_receiving_evaluations": (
                result.sending_and_receiving_evaluations
            ),
            "ctm_cell_updates": 0,
        },
        method_metadata={
            "free_flow_lag_steps": result.free_flow_lag_steps.tolist(),
            "backward_wave_lag_steps": result.backward_wave_lag_steps.tolist(),
        },
        elapsed_wall_seconds=time.perf_counter() - started,
    )
    return _movement_summary(summary, permitted, actual), sampled, {
        "merge_raw": raw,
        "merge_permitted": permitted,
        "merge_actual": actual,
        "merge_outgoing": np.diff(result.cumulative_entries[:, 2]),
        "merge_receiving": result.link_receiving_mass[:, 2],
        "diverge_raw": result.link_sending_mass[:, 2],
        "diverge_actual": np.sum(result.diverge_outgoing_mass, axis=1),
        "diverge_outgoing": result.diverge_outgoing_mass,
        "diverge_receiving": result.link_receiving_mass[:, 3:],
        "diverge_effective_receiving": result.link_receiving_mass[:, 3:],
        "source_request": result.source_request_mass,
        "source_admission": result.source_admission_mass,
        "sink_supply": sink_rates * dt,
        "sink_discharge": result.sink_discharge_mass,
        "cumulative_entries": result.cumulative_entries,
        "cumulative_exits": result.cumulative_exits,
        "link_sending": result.link_sending_mass,
        "link_receiving": result.link_receiving_mass,
        "link_storage": storage,
        "source_rejected": result.source_rejected_mass,
        "ledger_residual": result.ledger_residual,
    }


def _run_ctm(
    base: dict[str, Any], arm: dict[str, Any], factors: np.ndarray, width: float
) -> tuple[dict[str, Any], dict[str, np.ndarray], dict[str, np.ndarray]]:
    started = time.perf_counter()
    dt = float(base["simulation"]["time_step_seconds"])
    steps = factors.shape[0]
    model, links = BASE._build_ctm_model(base, arm, width)

    def movement_factor(index: int):
        def evaluate(time_seconds: float) -> float:
            step = int(time_seconds / dt)
            if step < 0 or step >= steps or step * dt != time_seconds:
                raise ValueError(
                    "merge signal requested outside its one-second intervals"
                )
            return float(factors[step, index])

        return evaluate

    merge = next(node for node in model.junctions if node.node_id == BASE.MERGE_ID)
    model = replace(
        model,
        junctions=tuple(
            replace(
                node,
                movement_capacity_factors=(movement_factor(0), movement_factor(1)),
            )
            if node is merge
            else node
            for node in model.junctions
        ),
    )
    initial = {link.link_id: np.zeros(link.n_cells, dtype=np.float64) for link in links}
    result = model.run(initial, steps=steps)
    source_request = np.column_stack(
        [np.asarray(result.source_demand_history[key]) * dt for key in BASE.SOURCE_IDS]
    )
    source_admission = np.column_stack(
        [np.asarray(result.source_inflows[key]) * dt for key in BASE.SOURCE_IDS]
    )
    source_rejected = source_request - source_admission
    sink_supply = np.column_stack(
        [np.asarray(result.sink_supply_history[key]) * dt for key in BASE.SINK_IDS]
    )
    sink_discharge = np.column_stack(
        [np.asarray(result.sink_outflows[key]) * dt for key in BASE.SINK_IDS]
    )
    raw = np.empty((steps, 2), dtype=np.float64)
    permitted = np.empty_like(raw)
    actual = np.empty_like(raw)
    merge_outgoing = np.empty(steps, dtype=np.float64)
    merge_receiving = np.empty(steps, dtype=np.float64)
    diverge_raw = np.empty(steps, dtype=np.float64)
    diverge_actual = np.empty(steps, dtype=np.float64)
    diverge_outgoing = np.empty((steps, 2), dtype=np.float64)
    diverge_receiving = np.empty_like(diverge_outgoing)
    diverge_effective_receiving = np.empty_like(diverge_outgoing)
    node_residual = np.empty((steps, 2), dtype=np.float64)
    factor_mismatch = 0
    for step, records in enumerate(result.node_flow_history):
        merge_record = records[BASE.MERGE_ID]
        diverge_record = records[BASE.DIVERGE_ID]
        raw[step] = merge_record.raw_incoming_demands * dt
        permitted[step] = merge_record.effective_incoming_demands * dt
        actual[step] = merge_record.result.incoming_flows * dt
        merge_outgoing[step] = float(merge_record.result.outgoing_flows[0] * dt)
        merge_receiving[step] = float(merge_record.raw_outgoing_supplies[0] * dt)
        factor_mismatch += int(
            not np.array_equal(merge_record.movement_capacity_factors, factors[step])
        )
        diverge_raw[step] = float(diverge_record.raw_incoming_demands[0] * dt)
        diverge_actual[step] = float(diverge_record.result.incoming_flows[0] * dt)
        diverge_outgoing[step] = diverge_record.result.outgoing_flows * dt
        diverge_receiving[step] = diverge_record.raw_outgoing_supplies * dt
        diverge_effective_receiving[step] = (
            diverge_record.effective_outgoing_supplies * dt
        )
        node_residual[step] = (
            merge_record.result.conservation_residual * dt,
            diverge_record.result.conservation_residual * dt,
        )
    storage = np.column_stack(
        [
            np.sum(np.asarray(result.link_densities[link.link_id]), axis=1) * link.dx
            for link in links
        ]
    )
    cell_density = np.stack(
        [np.asarray(result.link_densities[link.link_id]) for link in links],
        axis=1,
    )
    boundary_cell_density = cell_density[:, :, [0, -1]]
    density_violations = sum(
        int(
            np.count_nonzero(np.asarray(result.link_densities[link.link_id]) < -1e-10)
            + np.count_nonzero(
                np.asarray(result.link_densities[link.link_id])
                > link.fd.jam_density + 1e-10
            )
        )
        for link in links
    )
    ledger = np.asarray(
        [0.0] + [row.cumulative_balance_residual for row in result.ledger.steps]
    )
    summary, sampled = BASE._summarize_histories(
        config=base,
        arm=arm,
        method="GODUNOV_CTM_SIGNAL",
        times=np.asarray(result.times),
        source_request_mass=source_request,
        source_admission_mass=source_admission,
        source_rejected_mass=source_rejected,
        sink_supply_mass=sink_supply,
        sink_discharge_mass=sink_discharge,
        merge_raw_incoming_mass=permitted,
        merge_actual_incoming_mass=actual,
        diverge_raw_incoming_mass=diverge_raw,
        diverge_actual_incoming_mass=diverge_actual,
        diverge_outgoing_mass=diverge_outgoing,
        link_storage=storage,
        ledger_residual=ledger,
        hard_violation_count=density_violations + factor_mismatch,
        node_conservation_residual=node_residual,
        budget={
            "solver_steps": steps,
            "ltm_link_steps": 0,
            "ltm_node_steps": 0,
            "ltm_boundary_steps": 0,
            "sending_and_receiving_evaluations": 0,
            "ctm_cell_updates": steps * sum(link.n_cells for link in links),
        },
        method_metadata={
            "cell_width_m": width,
            "factor_mismatch_count": factor_mismatch,
        },
        elapsed_wall_seconds=time.perf_counter() - started,
    )
    return _movement_summary(summary, permitted, actual), sampled, {
        "merge_raw": raw,
        "merge_permitted": permitted,
        "merge_actual": actual,
        "merge_outgoing": merge_outgoing,
        "merge_receiving": merge_receiving,
        "diverge_raw": diverge_raw,
        "diverge_actual": diverge_actual,
        "diverge_outgoing": diverge_outgoing,
        "diverge_receiving": diverge_receiving,
        "diverge_effective_receiving": diverge_effective_receiving,
        "source_request": source_request,
        "source_admission": source_admission,
        "sink_supply": sink_supply,
        "sink_discharge": sink_discharge,
        "cell_density": cell_density,
        "boundary_cell_density": boundary_cell_density,
        "link_storage": storage,
        "source_rejected": source_rejected,
        "ledger_residual": ledger,
    }


def run(
    config_path: Path, output_dir: Path, source_commit: str, server_execution_ack: str
) -> int:
    design = json.loads(config_path.read_text(encoding="utf-8"))
    base_path = ROOT / design["base_config_path"]
    base = json.loads(base_path.read_text(encoding="utf-8"))
    factors, segment_index = build_phase_schedule(design, base)
    if (
        platform.system() != "Linux"
        or server_execution_ack
        != design["execution_policy"]["required_server_acknowledgement"]
    ):
        raise RuntimeError(
            "traffic evolution requires the declared Linux server acknowledgement"
        )
    if output_dir.exists():
        raise FileExistsError(f"output directory already exists: {output_dir}")
    output_dir.mkdir(parents=True)
    started = time.time()
    summaries: dict[str, dict[str, Any]] = {}
    samples: dict[str, dict[str, np.ndarray]] = {}
    per_step: dict[str, np.ndarray] = {
        "time_seconds": np.arange(factors.shape[0] + 1, dtype=np.float64)
        * float(base["simulation"]["time_step_seconds"]),
        "signal_factors": factors,
        "signal_segment_index": segment_index,
    }
    for arm in base["arms"]:
        arm_id = arm["arm_id"]
        for method, width in _METHODS:
            if width is None:
                summary, sampled, details = _run_ltm(base, arm, factors)
            else:
                summary, sampled, details = _run_ctm(base, arm, factors, width)
            key = f"{method}_{arm_id}"
            summaries[key] = summary
            samples[key] = sampled
            for field, values in details.items():
                per_step[f"{key}__{field}"] = values
            for field, values in sampled.items():
                per_step[f"{key}__sampled_{field}"] = values
            summary.pop("sampled_curves")

    curve_names = list(base["comparison"]["common_curves"])
    comparisons = {
        method: {
            arm["arm_id"]: BASE._curve_differences(
                samples[f"{method}_{arm['arm_id']}"],
                samples[f"LTM_{arm['arm_id']}"],
                curve_names,
            )
            for arm in base["arms"]
        }
        for method in ("CTM_50m", "CTM_25m")
    }
    criteria = design["comparison"]["development_acceptance"]
    conflict_count = int(np.count_nonzero(np.all(factors > 0.0, axis=1)))
    hard_count = sum(row["hard_violation_count"] for row in summaries.values())
    ledger_max = max(row["maximum_relative_ledger_error"] for row in summaries.values())
    no_event_rejected_max = max(
        max(row["final_cumulative_source_rejected_demand_vehicles"].values())
        for key, row in summaries.items()
        if key.endswith("NO_EVENT")
    )
    curve_max = {
        method: max(max(values.values()) for values in by_arm.values())
        for method, by_arm in comparisons.items()
    }
    nonfinite_or_negative_storage = sum(
        int(np.count_nonzero(~np.isfinite(values)) + np.count_nonzero(values < -1e-10))
        for key, values in per_step.items()
        if key.endswith("__link_storage")
    )
    event_minus_no_event_tail = {
        method: BASE._tail_recovery(
            samples[f"{method}_NO_EVENT"],
            samples[f"{method}_EVENT_RECOVERY"],
            tail_start_seconds=4800.0,
            tail_end_seconds=5400.0,
        )
        for method, _ in _METHODS
    }
    storage_fields = [f"{link_id}_link_storage_vehicles" for link_id in BASE.LINK_IDS]
    storage_fields.append("total_internal_storage_vehicles")
    event_minus_no_event_terminal = {
        method: {
            field: float(
                samples[f"{method}_EVENT_RECOVERY"][field][-1]
                - samples[f"{method}_NO_EVENT"][field][-1]
            )
            for field in storage_fields
        }
        for method, _ in _METHODS
    }
    checks = {
        "no_conflicting_positive_grants": conflict_count
        <= criteria["positive_grant_on_both_conflicting_movements_count"],
        "no_node_or_signal_hard_violation": hard_count
        <= criteria["node_or_signal_hard_violation_count"],
        "finite_nonnegative_storage": nonfinite_or_negative_storage
        <= criteria["nonfinite_or_negative_storage_count"],
        "vehicle_ledger": ledger_max
        <= criteria["maximum_relative_open_boundary_ledger_error"],
        "no_event_external_admission": no_event_rejected_max
        <= criteria["no_event_external_rejected_demand_max_vehicles_per_source"],
        "ctm50_curve_agreement": curve_max["CTM_50m"]
        <= criteria["ctm50_vs_ltm_max_abs_common_cumulative_curve_error_vehicles"],
        "ctm25_curve_agreement": curve_max["CTM_25m"]
        <= criteria["ctm25_vs_ltm_max_abs_common_cumulative_curve_error_vehicles"],
    }
    status = "DEVELOPMENT_COMPLETED" if all(checks.values()) else "DEVELOPMENT_HOLD"
    np.savez_compressed(output_dir / "per-step-evidence.npz", **per_step)
    result = {
        "design_id": design["design_id"],
        "status": status,
        "source_commit": source_commit,
        "base_config_path": str(base_path),
        "environment": {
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
            "t1_reference_allocation_id": os.environ.get(
                "T1_REFERENCE_ALLOCATION_ID"
            ),
        },
        "signal_cycle": design["signal_cycle"],
        "evidence_layout": {
            "link_order": list(BASE.LINK_IDS),
            "source_order": list(BASE.SOURCE_IDS),
            "sink_order": list(BASE.SINK_IDS),
            "flow_interval": "[time_seconds[k],time_seconds[k+1])",
            "flow_units": "vehicles_per_interval",
            "density_units": "vehicles_per_m",
            "ctm_cell_order": "upstream_to_downstream",
            "ctm_boundary_cell_order": ["first", "last"],
        },
        "signal_segment_step_counts": {
            row["segment_id"]: int(np.count_nonzero(segment_index == index))
            for index, row in enumerate(design["signal_cycle"])
        },
        "conflicting_positive_grant_count": conflict_count,
        "nonfinite_or_negative_storage_count": nonfinite_or_negative_storage,
        "runs": summaries,
        "ctm_vs_independent_ltm_max_absolute_curve_differences_vehicles": comparisons,
        "phase_matched_event_minus_no_event_terminal_storage": (
            event_minus_no_event_terminal
        ),
        "phase_matched_event_minus_no_event_tail_max_absolute_storage": (
            event_minus_no_event_tail
        ),
        "checks": checks,
        "elapsed_wall_seconds": time.time() - started,
        "claim_boundary": (
            "Synthetic first-order reference comparison only; not field calibration, "
            "resilience or PINN evidence."
        ),
    }
    BASE._write_json(output_dir / "run-summary.json", result)
    (output_dir / "run.log").write_text(
        f"status={status} checks={BASE._compact_json(checks)}\n", encoding="utf-8"
    )
    return 0 if status == "DEVELOPMENT_COMPLETED" else 2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--server-execution-ack", required=True)
    arguments = parser.parse_args()
    return run(
        arguments.config.resolve(),
        arguments.output_dir.resolve(),
        arguments.source_commit,
        arguments.server_execution_ack,
    )


if __name__ == "__main__":
    raise SystemExit(main())

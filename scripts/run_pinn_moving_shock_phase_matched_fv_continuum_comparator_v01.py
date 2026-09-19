"""Run the phase-matched finite-volume continuum comparator.

The server-only experiment averages terminal, density-jump-normalized L1
errors over sixteen matched shock phases.  It performs no PINN training and
does not by itself qualify GP1 or authorize a publication claim.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import socket
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import scripts.run_pinn_moving_shock_diagnostic_qualification_v02 as base


SCHEMA_VERSION = (
    "PINN-MOVING-SHOCK-PHASE-MATCHED-FV-CONTINUUM-COMPARATOR-v0.1"
)
SERVER_ACK = "GP1_PHASE_MATCHED_FV_CONTINUUM_COMPARATOR_ON_SERVER"
STATUS_REJECTED = "CONTINUUM_COMPARATOR_REJECTED"
STATUS_QUALIFIED = "CONTINUUM_COMPARATOR_QUALIFIED"
EXPECTED_SCENARIO_IDS = tuple(f"MS{index:02d}" for index in range(1, 17))
EXPECTED_CELLS = (400, 800, 1600)
EXPECTED_PHASES = tuple((index + 0.5) / 16.0 for index in range(16))
EXPECTED_BUDGET = {
    "training_runs": 0,
    "optimizer_steps": 0,
    "backward_passes": 0,
    "godunov_runs": 768,
    "godunov_total_time_steps": 215_040,
    "godunov_cell_updates": 258_048_000,
    "terminal_error_evaluations": 768,
}
REQUIRED_COMBINATION = (
    "PINN-MOVING-SHOCK-DIAGNOSTIC-QUALIFICATION-v0.2_ANALYTIC_AND_SMOOTH_ROUTES",
    "PINN-MOVING-SHOCK-FV-ARITHMETIC-PHASE-CERTIFICATE-v0.1",
)


class ComparatorContractError(ValueError):
    """The frozen comparator design or its execution contract drifted."""


@dataclass(frozen=True, slots=True)
class FrozenComparator:
    document: dict[str, Any]
    qualification: base.FrozenQualification
    scenarios: tuple[base.Scenario, ...]
    cells: tuple[int, ...]
    phases: tuple[float, ...]
    order_minimum: float


@dataclass(frozen=True, slots=True)
class PhaseMatch:
    phase_index: int
    target_phase: float
    target_final_cell_index: int
    initial_shift: float
    initial_shift_cells: float
    shifted_discontinuity: float
    target_final_position: float
    realized_final_position: float
    phase_residual_cells: float


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _runtime_environment() -> dict[str, str]:
    return {
        "hostname": socket.gethostname(),
        "operating_system": platform.system(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "python_version": platform.python_version(),
        "numpy_version": np.__version__,
        "omp_num_threads": os.environ.get("OMP_NUM_THREADS", "UNSET"),
        "mkl_num_threads": os.environ.get("MKL_NUM_THREADS", "UNSET"),
    }


def _require_exact(value: object, expected: object, *, name: str) -> None:
    if value != expected:
        raise ComparatorContractError(f"{name} must equal {expected!r}")


def _mapping(parent: dict[str, Any], key: str) -> dict[str, Any]:
    value = parent.get(key)
    if not isinstance(value, dict):
        raise ComparatorContractError(f"{key} must be an object")
    return value


def _derived_budget(spec: base.FrozenQualification) -> dict[str, int]:
    steps = {
        cells: int(
            round(
                spec.final_time
                / (
                    spec.finite_volume_cfl
                    * (spec.domain_length / cells)
                    / spec.fd.maximum_wave_speed
                )
            )
        )
        for cells in EXPECTED_CELLS
    }
    arms = len(EXPECTED_SCENARIO_IDS) * len(EXPECTED_PHASES)
    return {
        "training_runs": 0,
        "optimizer_steps": 0,
        "backward_passes": 0,
        "godunov_runs": arms * len(EXPECTED_CELLS),
        "godunov_total_time_steps": arms * sum(steps.values()),
        "godunov_cell_updates": arms
        * sum(cells * steps[cells] for cells in EXPECTED_CELLS),
        "terminal_error_evaluations": arms * len(EXPECTED_CELLS),
    }


def load_frozen_comparator(path: str | Path) -> FrozenComparator:
    with Path(path).open("r", encoding="utf-8") as handle:
        document = json.load(handle)
    if not isinstance(document, dict):
        raise ComparatorContractError("comparator root must be an object")
    _require_exact(document.get("schema_version"), SCHEMA_VERSION, name="schema")
    _require_exact(
        document.get("experiment_id"), SCHEMA_VERSION, name="experiment id"
    )
    _require_exact(
        document.get("status"), "FIXED_BEFORE_FIRST_EXECUTION", name="status"
    )
    _require_exact(
        document.get("scope"),
        "FINITE_VOLUME_CONTINUUM_COMPARATOR_ONLY",
        name="scope",
    )
    base_relative = document.get("base_qualification_config")
    _require_exact(
        base_relative,
        "configs/physics/pinn_moving_shock_diagnostic_qualification_v0.2.json",
        name="base qualification config",
    )
    qualification = base.load_frozen_qualification(ROOT / str(base_relative))
    runtime = _mapping(document, "runtime_requirements")
    _require_exact(runtime.get("platform"), "Linux", name="platform")
    _require_exact(runtime.get("server_execution_ack"), SERVER_ACK, name="ack")

    design = _mapping(document, "design")
    _require_exact(
        tuple(design.get("scenario_ids", ())),
        EXPECTED_SCENARIO_IDS,
        name="scenario ids",
    )
    _require_exact(
        tuple(design.get("ordered_cell_counts", ())),
        EXPECTED_CELLS,
        name="cell counts",
    )
    _require_exact(
        tuple(design.get("terminal_phase_midpoints", ())),
        EXPECTED_PHASES,
        name="terminal phase midpoints",
    )
    _require_exact(
        design.get("phase_matching_rule"),
        "m=floor((x0+s*T)/h-theta+1/2); shifted_x0=(m+theta)*h-s*T",
        name="phase matching rule",
    )
    _require_exact(
        design.get("maximum_initial_shift_cells"),
        0.5,
        name="maximum initial shift",
    )
    _require_exact(
        design.get("initialization"),
        "EXACT_CELL_AVERAGES_OF_THE_SHIFTED_RIEMANN_SHOCK",
        name="initialization",
    )
    _require_exact(
        design.get("boundary_condition"),
        "CONSTANT_LEFT_AND_RIGHT_RESERVOIR_DENSITIES",
        name="boundary condition",
    )
    _require_exact(
        design.get("evaluation_time"),
        qualification.final_time,
        name="evaluation time",
    )
    _require_exact(
        design.get("cfl"), qualification.finite_volume_cfl, name="CFL"
    )
    _require_exact(
        tuple(item.scenario_id for item in qualification.scenarios),
        EXPECTED_SCENARIO_IDS,
        name="base scenario ids",
    )
    _require_exact(
        tuple(qualification.finite_volume_cells),
        EXPECTED_CELLS,
        name="base finite-volume grids",
    )

    metric = _mapping(document, "metric")
    _require_exact(
        metric.get("per_run_error"),
        "e=h*sum_i(abs(rho_i(T)-rho_exact_cell_average_i(T)))",
        name="per-run error",
    )
    _require_exact(
        metric.get("density_jump"),
        "delta_rho=rho_right-rho_left",
        name="density jump",
    )
    _require_exact(
        metric.get("phase_mean_error"),
        "E_N=mean_theta(e_N_theta/delta_rho)",
        name="phase mean error",
    )
    _require_exact(
        metric.get("qualification_order"),
        "p=log(E_400/E_1600)/log(4)",
        name="qualification order",
    )
    order_minimum = float(metric.get("qualification_order_minimum"))
    if not math.isclose(order_minimum, 0.5, rel_tol=0.0, abs_tol=0.0):
        raise ComparatorContractError("qualification order minimum must equal 0.5")
    _require_exact(
        metric.get("qualification_rule"),
        "EVERY_SCENARIO_HAS_P_NOT_LESS_THAN_0.5",
        name="qualification rule",
    )
    _require_exact(_mapping(document, "budget"), EXPECTED_BUDGET, name="budget")
    _require_exact(_derived_budget(qualification), EXPECTED_BUDGET, name="derived budget")

    decision = _mapping(document, "decision")
    _require_exact(
        decision,
        {
            "ordered_statuses": [STATUS_REJECTED, STATUS_QUALIFIED],
            "requires_combination_with": list(REQUIRED_COMBINATION),
            "gp1_decision_authorized": False,
            "pinn_training_authorized": False,
            "publication_claim_authorized": False,
        },
        name="decision boundary",
    )
    _require_exact(
        _mapping(document, "output_policy"),
        {
            "allowed_files": ["run-summary.json", "run.log"],
            "save_trajectories": False,
            "save_checkpoints": False,
        },
        name="output policy",
    )
    return FrozenComparator(
        document=document,
        qualification=qualification,
        scenarios=qualification.scenarios,
        cells=EXPECTED_CELLS,
        phases=EXPECTED_PHASES,
        order_minimum=order_minimum,
    )


def construct_phase_match(
    spec: base.FrozenQualification,
    scenario: base.Scenario,
    *,
    cells: int,
    phase_index: int,
    target_phase: float,
) -> PhaseMatch:
    if cells not in EXPECTED_CELLS:
        raise ComparatorContractError("phase matching received an unfrozen grid")
    if phase_index not in range(len(EXPECTED_PHASES)):
        raise ComparatorContractError("phase index left the frozen phase set")
    if target_phase != EXPECTED_PHASES[phase_index]:
        raise ComparatorContractError("target phase left the frozen midpoint set")
    dx = spec.domain_length / cells
    problem = scenario.problem(spec.fd)
    unshifted_final = float(problem.shock_position(spec.final_time))
    quotient = unshifted_final / dx
    final_cell_index = math.floor(quotient - target_phase + 0.5)
    target_final = (final_cell_index + target_phase) * dx
    shifted_discontinuity = target_final - problem.shock_speed * spec.final_time
    initial_shift = shifted_discontinuity - scenario.discontinuity
    initial_shift_cells = initial_shift / dx
    tolerance = 128.0 * np.finfo(np.float64).eps * max(
        1.0, abs(quotient), abs(final_cell_index)
    )
    if abs(initial_shift_cells) > 0.5 + tolerance:
        raise ComparatorContractError("phase matching exceeded half a cell")
    shifted = base.Scenario(
        scenario_id=scenario.scenario_id,
        left_density=scenario.left_density,
        right_density=scenario.right_density,
        discontinuity=shifted_discontinuity,
    )
    shifted_problem = shifted.problem(spec.fd)
    realized_final = float(shifted_problem.shock_position(spec.final_time))
    phase_residual_cells = abs(realized_final - target_final) / dx
    if phase_residual_cells > tolerance:
        raise ComparatorContractError("terminal phase construction drifted")
    if not (
        0.0 < shifted_discontinuity < spec.domain_length
        and 0.0 < target_final < spec.domain_length
    ):
        raise ComparatorContractError("phase-matched shock left the road domain")
    return PhaseMatch(
        phase_index=phase_index,
        target_phase=target_phase,
        target_final_cell_index=final_cell_index,
        initial_shift=initial_shift,
        initial_shift_cells=initial_shift_cells,
        shifted_discontinuity=shifted_discontinuity,
        target_final_position=target_final,
        realized_final_position=realized_final,
        phase_residual_cells=phase_residual_cells,
    )


def run_phase_case(
    spec: base.FrozenQualification,
    scenario: base.Scenario,
    *,
    cells: int,
    phase_index: int,
    target_phase: float,
) -> dict[str, int | float]:
    match = construct_phase_match(
        spec,
        scenario,
        cells=cells,
        phase_index=phase_index,
        target_phase=target_phase,
    )
    dx = spec.domain_length / cells
    dt = spec.finite_volume_cfl * dx / spec.fd.maximum_wave_speed
    steps = int(round(spec.final_time / dt))
    if not math.isclose(steps * dt, spec.final_time, rel_tol=0.0, abs_tol=1e-14):
        raise ComparatorContractError("final time left the finite-volume time grid")
    shifted = base.Scenario(
        scenario_id=scenario.scenario_id,
        left_density=scenario.left_density,
        right_density=scenario.right_density,
        discontinuity=match.shifted_discontinuity,
    )
    problem = shifted.problem(spec.fd)
    solver = base.GodunovCTM(
        fd=spec.fd,
        length=spec.domain_length,
        n_cells=cells,
        dt=dt,
        boundary=base.OpenBoundary.from_reservoir_densities(
            spec.fd,
            upstream_density=scenario.left_density,
            downstream_density=scenario.right_density,
        ),
    )
    initial = problem.exact_shock_cell_averages(solver.cell_edges, time=0.0)
    result = solver.run(initial, steps=steps)
    if not math.isclose(
        float(result.times[-1]), spec.final_time, rel_tol=0.0, abs_tol=1e-12
    ):
        raise ComparatorContractError("solver did not reach the frozen final time")
    exact = problem.exact_shock_cell_averages(
        solver.cell_edges, time=spec.final_time
    )
    terminal = np.asarray(result.densities[-1], dtype=np.float64)
    l1_error = float(dx * np.sum(np.abs(terminal - exact)))
    density_jump = scenario.right_density - scenario.left_density
    if density_jump <= 0.0 or not math.isfinite(l1_error) or l1_error < 0.0:
        raise ComparatorContractError("terminal error is not a valid L1 error")
    return {
        "phase_index": phase_index,
        "target_phase": target_phase,
        "target_final_cell_index": match.target_final_cell_index,
        "initial_shift": match.initial_shift,
        "initial_shift_cells": match.initial_shift_cells,
        "shifted_discontinuity": match.shifted_discontinuity,
        "target_final_position": match.target_final_position,
        "realized_final_position": match.realized_final_position,
        "phase_residual_cells": match.phase_residual_cells,
        "steps": steps,
        "cell_updates": cells * steps,
        "l1_error": l1_error,
        "normalized_l1_error": l1_error / density_jump,
    }


def summarize_scenario(
    scenario: base.Scenario,
    grids: list[dict[str, Any]],
    *,
    order_minimum: float,
) -> dict[str, Any]:
    if [int(row["cells"]) for row in grids] != list(EXPECTED_CELLS):
        raise ComparatorContractError("scenario grid rows left frozen order")
    means = [float(row["phase_mean_normalized_l1_error"]) for row in grids]
    if any(not math.isfinite(value) or value <= 0.0 for value in means):
        raise ComparatorContractError("phase-mean errors must be finite and positive")
    local_400_800 = math.log(means[0] / means[1]) / math.log(2.0)
    local_800_1600 = math.log(means[1] / means[2]) / math.log(2.0)
    qualification_order = math.log(means[0] / means[2]) / math.log(4.0)
    return {
        "scenario_id": scenario.scenario_id,
        "density_jump": scenario.right_density - scenario.left_density,
        "grids": grids,
        "phase_mean_normalized_l1_errors": {
            str(cells): value
            for cells, value in zip(EXPECTED_CELLS, means, strict=True)
        },
        "reported_local_orders": {
            "400_to_800": local_400_800,
            "800_to_1600": local_800_1600,
        },
        "qualification_order_400_to_1600": qualification_order,
        "order_minimum": order_minimum,
        "continuum_comparator_qualified": qualification_order >= order_minimum,
    }


def _observed_budget(rows: list[dict[str, Any]]) -> dict[str, int]:
    phase_rows = [
        phase
        for scenario in rows
        for grid in scenario["grids"]
        for phase in grid["phase_rows"]
    ]
    return {
        "training_runs": 0,
        "optimizer_steps": 0,
        "backward_passes": 0,
        "godunov_runs": len(phase_rows),
        "godunov_total_time_steps": sum(int(row["steps"]) for row in phase_rows),
        "godunov_cell_updates": sum(
            int(row["cell_updates"]) for row in phase_rows
        ),
        "terminal_error_evaluations": len(phase_rows),
    }


def _write_json(path: Path, value: object) -> None:
    with path.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, sort_keys=True, allow_nan=False)
        handle.write("\n")


def _log(handle: Any, event: str, **fields: object) -> None:
    payload = {"time_utc": _utc_now(), "event": event, **fields}
    handle.write(json.dumps(payload, sort_keys=True, allow_nan=False) + "\n")
    handle.flush()


def _require_server(server_execution_ack: str) -> None:
    if platform.system() != "Linux":
        raise RuntimeError("phase-matched comparator is server-only and requires Linux")
    if server_execution_ack != SERVER_ACK:
        raise RuntimeError("explicit server execution acknowledgement is required")


def run_comparator(
    config_path: str | Path,
    *,
    output_dir: str | Path,
    source_revision: str,
) -> dict[str, Any]:
    frozen = load_frozen_comparator(config_path)
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=False)
    with (output / "run.log").open("w", encoding="utf-8") as log:
        _log(
            log,
            "RUN_STARTED",
            experiment_id=SCHEMA_VERSION,
            source_revision=source_revision,
            planned_budget=EXPECTED_BUDGET,
        )
        scenario_rows: list[dict[str, Any]] = []
        for scenario in frozen.scenarios:
            grid_rows: list[dict[str, Any]] = []
            for cells in frozen.cells:
                phase_rows = [
                    run_phase_case(
                        frozen.qualification,
                        scenario,
                        cells=cells,
                        phase_index=index,
                        target_phase=phase,
                    )
                    for index, phase in enumerate(frozen.phases)
                ]
                grid_rows.append(
                    {
                        "cells": cells,
                        "phase_mean_normalized_l1_error": float(
                            np.mean(
                                [
                                    float(row["normalized_l1_error"])
                                    for row in phase_rows
                                ]
                            )
                        ),
                        "phase_rows": phase_rows,
                    }
                )
            scenario_row = summarize_scenario(
                scenario,
                grid_rows,
                order_minimum=frozen.order_minimum,
            )
            scenario_rows.append(scenario_row)
            _log(
                log,
                "SCENARIO_COMPLETED",
                scenario_id=scenario.scenario_id,
                qualification_order=scenario_row[
                    "qualification_order_400_to_1600"
                ],
                continuum_comparator_qualified=scenario_row[
                    "continuum_comparator_qualified"
                ],
            )
        observed_budget = _observed_budget(scenario_rows)
        if observed_budget != EXPECTED_BUDGET:
            raise ComparatorContractError(
                f"observed budget drifted: {observed_budget!r}"
            )
        rejected = [
            str(row["scenario_id"])
            for row in scenario_rows
            if not row["continuum_comparator_qualified"]
        ]
        status = STATUS_REJECTED if rejected else STATUS_QUALIFIED
        summary = {
            "schema_version": SCHEMA_VERSION,
            "experiment_id": SCHEMA_VERSION,
            "source_revision": source_revision,
            "completed_at_utc": _utc_now(),
            "status": status,
            "environment": _runtime_environment(),
            "decision": {
                "status": status,
                "continuum_comparator_qualified": not rejected,
                "rejected_scenarios": rejected,
                "requires_combination_with": list(REQUIRED_COMBINATION),
                "combined_gp1_qualification_evaluated": False,
                "gp1_decision_authorized": False,
                "pinn_training_authorized": False,
                "publication_claim_authorized": False,
                "qualification_status_changed": False,
            },
            "planned_budget": EXPECTED_BUDGET,
            "observed_budget": observed_budget,
            "scenario_rows": scenario_rows,
        }
        _write_json(output / "run-summary.json", summary)
        _log(log, "RUN_COMPLETED", status=status, rejected_scenarios=rejected)
    return summary


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=(
            ROOT
            / "configs"
            / "physics"
            / "pinn_moving_shock_phase_matched_fv_continuum_comparator_v0.1.json"
        ),
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--source-revision", required=True)
    parser.add_argument("--server-execution-ack", required=True)
    return parser


def main() -> int:
    args = _parser().parse_args()
    _require_server(args.server_execution_ack)
    run_comparator(
        args.config,
        output_dir=args.output_dir,
        source_revision=args.source_revision,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

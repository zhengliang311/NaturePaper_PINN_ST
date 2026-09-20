#!/usr/bin/env python3
"""Run the fixed discontinuous-flux entropy-germ qualification on Linux."""

from __future__ import annotations

import argparse
import json
import math
import platform
import sys
import time
from pathlib import Path
from typing import Any

SERVER_ACK = "ACK_LINUX_SERVER_ONLY_PINN_LWR_DISCONTINUOUS_FLUX_GERM_V01"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--project-revision", required=True)
    parser.add_argument("--server-execution-ack", required=True)
    return parser


def _require_server_execution(server_execution_ack: str) -> None:
    if platform.system() != "Linux":
        raise RuntimeError("traffic evolution is restricted to a declared Linux server")
    if not (3, 11) <= tuple(sys.version_info[:2]) < (3, 14):
        raise RuntimeError("traffic evolution requires the project's Python 3.11--3.13 range")
    if server_execution_ack != SERVER_ACK:
        raise RuntimeError(f"--server-execution-ack must equal {SERVER_ACK!r}")


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def _wave_payload(wave: Any) -> dict[str, Any]:
    return {
        "kind": wave.kind,
        "left_density": wave.left_density,
        "right_density": wave.right_density,
        "minimum_speed_mps": wave.minimum_speed_mps,
        "maximum_speed_mps": wave.maximum_speed_mps,
    }


def _exact_step_average(edges: Any, left_value: float, right_value: float, front: float) -> Any:
    import numpy as np

    widths = edges[1:] - edges[:-1]
    left_lengths = np.clip(front - edges[:-1], 0.0, widths)
    return (left_value * left_lengths + right_value * (widths - left_lengths)) / widths


def _exact_cell_averages(
    contract: Any, scenario: Any, germ: Any, edges: Any, time_value: float
) -> Any:
    import numpy as np

    interface_index = edges.size // 2
    left_edges = edges[: interface_index + 1]
    right_edges = edges[interface_index:]
    if germ.left_wave.kind == "RAREFACTION" or germ.right_wave.kind == "RAREFACTION":
        raise RuntimeError("the fixed qualification cohort unexpectedly requires a fan profile")
    left_speed = 0.0 if germ.left_wave.is_none else germ.left_wave.minimum_speed_mps
    right_speed = 0.0 if germ.right_wave.is_none else germ.right_wave.maximum_speed_mps
    left = _exact_step_average(
        left_edges,
        scenario.left_density,
        germ.left_trace,
        float(left_speed) * time_value,
    )
    right = _exact_step_average(
        right_edges,
        germ.right_trace,
        scenario.right_density,
        float(right_speed) * time_value,
    )
    return np.concatenate((left, right))


def _shock_midpoint_position(
    density: Any,
    centers: Any,
    *,
    left_state: float,
    right_state: float,
) -> float:
    import numpy as np

    midpoint = 0.5 * (left_state + right_state)
    shifted = density - midpoint
    crossings = np.flatnonzero(shifted[:-1] * shifted[1:] <= 0.0)
    crossings = [int(index) for index in crossings if density[index] != density[index + 1]]
    if len(crossings) != 1:
        raise RuntimeError(
            f"shock midpoint must have one resolved crossing, observed {len(crossings)}"
        )
    index = crossings[0]
    weight = (midpoint - float(density[index])) / (
        float(density[index + 1]) - float(density[index])
    )
    return float(centers[index] + weight * (centers[index + 1] - centers[index]))


def _simulate_run(contract: Any, scenario: Any, germ: Any, dx: float) -> dict[str, Any]:
    import numpy as np

    from cascade_pinn.physics.fundamental_diagram import validate_cfl
    from cascade_pinn.pinn_lwr_discontinuous_flux_germ_qualification_v01 import grid_plan

    plan = grid_plan(contract, dx)
    cells = int(plan["cell_count"])
    steps = int(plan["solver_steps"])
    dt = float(plan["time_step_seconds"])
    validate_cfl(scenario.left_fd, dt=dt, dx=dx, limit=contract.maximum_cfl)
    validate_cfl(scenario.right_fd, dt=dt, dx=dx, limit=contract.maximum_cfl)
    half = cells // 2
    density = np.empty(cells, dtype=np.float64)
    density[:half] = scenario.left_density
    density[half:] = scenario.right_density
    edges = np.linspace(contract.left_boundary_m, contract.right_boundary_m, cells + 1)
    centers = 0.5 * (edges[:-1] + edges[1:])
    initial_mass = float(density.sum()) * dx
    cumulative_inflow = 0.0
    cumulative_outflow = 0.0
    cumulative_interface = 0.0
    maximum_relative_mass_error = 0.0
    maximum_step_mass_residual = 0.0
    maximum_steady_density_error = 0.0
    evaluation_steps = {
        int(round(value / dt)): value for value in contract.evaluation_times_seconds
    }
    snapshots: list[dict[str, Any]] = []

    for step in range(1, steps + 1):
        fluxes = np.empty(cells + 1, dtype=np.float64)
        fluxes[0] = min(
            float(scenario.left_fd.demand(scenario.left_density)),
            float(scenario.left_fd.supply(density[0])),
        )
        fluxes[1:half] = np.minimum(
            scenario.left_fd.demand(density[: half - 1]),
            scenario.left_fd.supply(density[1:half]),
        )
        fluxes[half] = min(
            float(scenario.left_fd.demand(density[half - 1])),
            float(scenario.right_fd.supply(density[half])),
        )
        fluxes[half + 1 : -1] = np.minimum(
            scenario.right_fd.demand(density[half:-1]),
            scenario.right_fd.supply(density[half + 1 :]),
        )
        fluxes[-1] = min(
            float(scenario.right_fd.demand(density[-1])),
            float(scenario.right_fd.supply(scenario.right_density)),
        )
        mass_before = float(density.sum()) * dx
        updated = density + (dt / dx) * (fluxes[:-1] - fluxes[1:])
        if (
            not np.all(np.isfinite(updated))
            or np.any(updated < 0.0)
            or np.any(updated[:half] > scenario.left_fd.jam_density)
            or np.any(updated[half:] > scenario.right_fd.jam_density)
        ):
            raise RuntimeError(
                f"density-domain hard failure in {scenario.scenario_id} at dx={dx}, step={step}"
            )
        mass_after = float(updated.sum()) * dx
        step_expected = mass_before + dt * (float(fluxes[0]) - float(fluxes[-1]))
        step_residual = mass_after - step_expected
        maximum_step_mass_residual = max(maximum_step_mass_residual, abs(step_residual))
        cumulative_inflow += dt * float(fluxes[0])
        cumulative_outflow += dt * float(fluxes[-1])
        cumulative_interface += dt * float(fluxes[half])
        cumulative_residual = mass_after - (initial_mass + cumulative_inflow - cumulative_outflow)
        relative_error = abs(cumulative_residual) / max(
            1.0, abs(initial_mass), abs(initial_mass + cumulative_inflow)
        )
        maximum_relative_mass_error = max(maximum_relative_mass_error, relative_error)
        density = updated
        if scenario.class_id == "DEMAND_LIMITED_FF_STEADY":
            maximum_steady_density_error = max(
                maximum_steady_density_error,
                float(np.max(np.abs(density - scenario.left_density))),
            )
        if step in evaluation_steps:
            time_value = float(evaluation_steps[step])
            exact = _exact_cell_averages(contract, scenario, germ, edges, time_value)
            shock_errors: list[dict[str, Any]] = []
            if germ.left_wave.kind == "SHOCK":
                estimate = _shock_midpoint_position(
                    density[:half],
                    centers[:half],
                    left_state=scenario.left_density,
                    right_state=germ.left_trace,
                )
                expected = float(germ.left_wave.minimum_speed_mps) * time_value
                shock_errors.append(
                    {
                        "side": "left",
                        "estimated_position_m": estimate,
                        "expected_position_m": expected,
                        "absolute_error_m": abs(estimate - expected),
                    }
                )
            if germ.right_wave.kind == "SHOCK":
                estimate = _shock_midpoint_position(
                    density[half:],
                    centers[half:],
                    left_state=germ.right_trace,
                    right_state=scenario.right_density,
                )
                expected = float(germ.right_wave.maximum_speed_mps) * time_value
                shock_errors.append(
                    {
                        "side": "right",
                        "estimated_position_m": estimate,
                        "expected_position_m": expected,
                        "absolute_error_m": abs(estimate - expected),
                    }
                )
            snapshots.append(
                {
                    "time_seconds": time_value,
                    "integrated_l1_density_error_vehicles": float(
                        np.abs(density - exact).sum() * dx
                    ),
                    "interface_cumulative_flow_vehicles": cumulative_interface,
                    "expected_interface_cumulative_flow_vehicles": germ.flux * time_value,
                    "interface_cumulative_flow_absolute_error_vehicles": abs(
                        cumulative_interface - germ.flux * time_value
                    ),
                    "shock_position_errors": shock_errors,
                }
            )

    return {
        "scenario_id": scenario.scenario_id,
        "class_id": scenario.class_id,
        "alpha": scenario.alpha,
        "cell_width_m": dx,
        "cell_count": cells,
        "solver_steps": steps,
        "time_step_seconds": dt,
        "realized_cfl": plan["realized_cfl"],
        "cell_updates": cells * steps,
        "maximum_relative_mass_error": maximum_relative_mass_error,
        "maximum_absolute_step_mass_residual_vehicles": maximum_step_mass_residual,
        "density_domain_hard_violation_count": 0,
        "mass_ledger_hard_failure_count": 0,
        "maximum_steady_density_error": maximum_steady_density_error,
        "snapshots": snapshots,
    }


def _qualification_summary(
    contract: Any, germs: dict[str, Any], runs: list[dict[str, Any]]
) -> dict[str, Any]:
    criteria = contract.document["qualification_criteria"]
    by_key = {(row["scenario_id"], float(row["cell_width_m"])): row for row in runs}
    finest_plan = min(runs, key=lambda row: float(row["cell_width_m"]))
    finest_dt = float(finest_plan["time_step_seconds"])
    convergence: list[dict[str, Any]] = []
    convergence_pass = True
    error_floor = float(criteria["nonzero_integrated_l1_error_floor"])
    minimum_order = float(criteria["observed_order_50m_to_12_5m_min"])
    for scenario in contract.scenarios:
        if scenario.class_id == "DEMAND_LIMITED_FF_STEADY":
            continue
        for snapshot_index, time_value in enumerate(contract.evaluation_times_seconds):
            errors = {
                dx: float(
                    by_key[(scenario.scenario_id, dx)]["snapshots"][snapshot_index][
                        "integrated_l1_density_error_vehicles"
                    ]
                )
                for dx in contract.cell_widths_m
            }
            coarse = errors[50.0]
            fine = errors[12.5]
            if max(errors.values()) <= error_floor:
                observed_order = None
                passed = True
            else:
                observed_order = math.log(coarse / max(fine, error_floor)) / math.log(4.0)
                passed = observed_order >= minimum_order
            convergence_pass = convergence_pass and passed
            convergence.append(
                {
                    "scenario_id": scenario.scenario_id,
                    "time_seconds": time_value,
                    "errors_by_cell_width_m": {str(key): value for key, value in errors.items()},
                    "observed_order_50m_to_12_5m": observed_order,
                    "passed": passed,
                }
            )

    flux_checks: list[dict[str, Any]] = []
    shock_errors: list[float] = []
    for row in runs:
        germ = germs[row["scenario_id"]]
        tolerance = germ.flux * finest_dt
        maximum_error = max(
            float(item["interface_cumulative_flow_absolute_error_vehicles"])
            for item in row["snapshots"]
        )
        flux_checks.append(
            {
                "scenario_id": row["scenario_id"],
                "cell_width_m": row["cell_width_m"],
                "maximum_error_vehicles": maximum_error,
                "tolerance_vehicles": tolerance,
                "passed": maximum_error <= tolerance,
            }
        )
        shock_errors.extend(
            float(item["absolute_error_m"])
            for snapshot in row["snapshots"]
            for item in snapshot["shock_position_errors"]
        )

    steady_rows = [row for row in runs if row["class_id"] == "DEMAND_LIMITED_FF_STEADY"]
    checks = {
        "unique_admissible_trace_pairs_15_of_15": len(germs)
        == int(criteria["unique_admissible_trace_pairs_required"]),
        "technical_runs_45_of_45": len(runs) == int(criteria["technical_runs_required"]),
        "density_domain_invariant": all(
            int(row["density_domain_hard_violation_count"])
            <= int(criteria["density_domain_hard_violation_count_max"])
            for row in runs
        ),
        "mass_ledger_no_hard_failure": all(
            int(row["mass_ledger_hard_failure_count"])
            <= int(criteria["mass_ledger_hard_failure_count_max"])
            for row in runs
        ),
        "open_boundary_relative_mass_error": all(
            float(row["maximum_relative_mass_error"])
            <= float(criteria["open_boundary_relative_mass_error_max"])
            for row in runs
        ),
        "steady_states_exactly_retained": all(
            float(row["maximum_steady_density_error"])
            <= float(criteria["steady_state_maximum_absolute_density_error"])
            for row in steady_rows
        ),
        "interface_cumulative_flow": all(row["passed"] for row in flux_checks),
        "integrated_l1_refinement": convergence_pass,
        "shock_position": bool(shock_errors)
        and max(shock_errors) <= float(criteria["shock_position_absolute_error_m_max"]),
    }
    return {
        "checks": checks,
        "passed": all(checks.values()),
        "convergence": convergence,
        "interface_cumulative_flow_checks": flux_checks,
        "maximum_shock_position_absolute_error_m": max(shock_errors) if shock_errors else None,
    }


def run_qualification(
    config_path: Path,
    output_dir: Path,
    project_revision: str,
    server_execution_ack: str,
) -> int:
    _require_server_execution(server_execution_ack)
    sys.dont_write_bytecode = True
    project_root = Path(__file__).resolve().parents[1]
    source_root = str(project_root / "src")
    if source_root not in sys.path:
        sys.path.insert(0, source_root)

    import numpy as np

    from cascade_pinn.pinn_lwr_discontinuous_flux_germ_qualification_v01 import (
        construct_interface_germ,
        derive_execution_budget,
        load_germ_qualification_contract,
    )

    contract = load_germ_qualification_contract(config_path)
    germs = {
        scenario.scenario_id: construct_interface_germ(
            scenario, tolerance=contract.uniqueness_tolerance
        )
        for scenario in contract.scenarios
    }
    if output_dir.exists():
        raise FileExistsError(f"output directory already exists: {output_dir}")
    output_dir.mkdir(parents=True)
    started = time.time()
    runs = [
        _simulate_run(contract, scenario, germs[scenario.scenario_id], dx)
        for scenario in contract.scenarios
        for dx in contract.cell_widths_m
    ]
    realized_budget = {
        "scenario_count": len(contract.scenarios),
        "run_count": len(runs),
        "total_solver_steps": sum(int(row["solver_steps"]) for row in runs),
        "finite_volume_cell_updates": sum(int(row["cell_updates"]) for row in runs),
    }
    planned_budget = derive_execution_budget(contract)
    qualification = _qualification_summary(contract, germs, runs)
    qualification["checks"]["execution_budget_matches"] = realized_budget == planned_budget
    qualification["passed"] = all(qualification["checks"].values())
    status = (
        "QUALIFIED_FOR_TIME_VARYING_INTERFACE_DESIGN"
        if qualification["passed"]
        else "QUALIFICATION_NEGATIVE_NO_ADAPTATION"
    )
    summary = {
        "schema_version": contract.document["schema_version"],
        "experiment_id": contract.document["experiment_id"],
        "status": status,
        "project_revision": project_revision,
        "environment": {
            "hostname": platform.node(),
            "platform": platform.platform(),
            "python": sys.version,
            "numpy": np.__version__,
        },
        "server_execution_confirmed": True,
        "admissible_trace_pairs": [
            {
                "scenario_id": scenario.scenario_id,
                "class_id": scenario.class_id,
                "alpha": scenario.alpha,
                "left_density": scenario.left_density,
                "right_density": scenario.right_density,
                "flux": germs[scenario.scenario_id].flux,
                "left_trace": germs[scenario.scenario_id].left_trace,
                "right_trace": germs[scenario.scenario_id].right_trace,
                "left_wave": _wave_payload(germs[scenario.scenario_id].left_wave),
                "right_wave": _wave_payload(germs[scenario.scenario_id].right_wave),
            }
            for scenario in contract.scenarios
        ],
        "runs": runs,
        "execution_budget": {"planned": planned_budget, "realized": realized_budget},
        "qualification": qualification,
        "elapsed_wall_seconds": time.time() - started,
        "claim_boundary": contract.document["claim_boundary"],
    }
    _write_json(output_dir / "run-summary.json", summary)
    (output_dir / "run.log").write_text(
        f"status={status} checks={json.dumps(qualification['checks'], sort_keys=True)}\n",
        encoding="utf-8",
    )
    return 0 if qualification["passed"] else 2


def main() -> int:
    args = _parser().parse_args()
    return run_qualification(
        args.config.resolve(),
        args.output_dir.resolve(),
        args.project_revision,
        args.server_execution_ack,
    )


if __name__ == "__main__":
    raise SystemExit(main())

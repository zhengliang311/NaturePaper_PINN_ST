#!/usr/bin/env python3
"""Run the prospective triangular-LWR contact-phase oracle on Linux."""

from __future__ import annotations

import argparse
import json
import math
import platform
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any


SERVER_ACK = "ACK_LINUX_SERVER_ONLY_PINN_LWR_CONTACT_PHASE_ORACLE_V01"
PYTHON_MINIMUM = (3, 11)
PYTHON_MAXIMUM_EXCLUSIVE = (3, 14)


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
    if server_execution_ack != SERVER_ACK:
        raise RuntimeError(f"--server-execution-ack must equal {SERVER_ACK!r}")
    version = tuple(sys.version_info[:2])
    if not PYTHON_MINIMUM <= version < PYTHON_MAXIMUM_EXCLUSIVE:
        raise RuntimeError(
            "contact-phase execution requires Python >=3.11,<3.14; "
            f"observed {version[0]}.{version[1]}"
        )


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def _exact_step_average(
    edges: Any, left_value: float, right_value: float, front: float
) -> Any:
    import numpy as np

    widths = edges[1:] - edges[:-1]
    left_lengths = np.clip(front - edges[:-1], 0.0, widths)
    return (left_value * left_lengths + right_value * (widths - left_lengths)) / widths


def _binomial_probabilities(steps: int, courant: float) -> Any:
    import numpy as np

    probabilities = np.empty(steps + 1, dtype=np.float64)
    probabilities[0] = (1.0 - courant) ** steps
    ratio = courant / (1.0 - courant)
    for index in range(steps):
        probabilities[index + 1] = (
            probabilities[index]
            * (steps - index)
            / (index + 1)
            * ratio
        )
    total = math.fsum(float(value) for value in probabilities)
    probabilities /= total
    return probabilities


def _binomial_contact_density(
    *,
    cell_count: int,
    steps: int,
    courant: float,
    left_density: float,
    right_density: float,
    speed_mps: float,
) -> Any:
    import numpy as np

    probabilities = _binomial_probabilities(steps, courant)
    upper_tails = np.cumsum(probabilities[::-1])[::-1]
    half = cell_count // 2
    indices = np.arange(cell_count, dtype=np.int64) - half
    if speed_mps > 0.0:
        left_probability = np.zeros(cell_count, dtype=np.float64)
        left_probability[indices < 0] = 1.0
        transition = (indices >= 0) & (indices < steps)
        left_probability[transition] = upper_tails[indices[transition] + 1]
        return right_density + (left_density - right_density) * left_probability
    right_probability = np.zeros(cell_count, dtype=np.float64)
    right_probability[indices >= 0] = 1.0
    transition = (indices < 0) & (indices >= -steps)
    right_probability[transition] = upper_tails[-indices[transition]]
    return left_density + (right_density - left_density) * right_probability


def _simulate_contact(contract: Any, contact: Any, dx: float) -> dict[str, Any]:
    import numpy as np

    from cascade_pinn.physics.fundamental_diagram import validate_cfl
    from cascade_pinn.pinn_lwr_contact_phase_oracle_v01 import (
        grid_plan,
        observation_plan,
    )

    plan = grid_plan(contract, dx)
    observations = observation_plan(contract, contact, dx)
    observation_by_step = {int(row["solver_step"]): row for row in observations}
    cells = int(plan["cell_count"])
    half = cells // 2
    dt = float(plan["time_step_seconds"])
    validate_cfl(contract.fd, dt=dt, dx=dx, limit=contract.maximum_cfl)
    density = np.empty(cells, dtype=np.float64)
    density[:half] = contact.left_density
    density[half:] = contact.right_density
    edges = np.linspace(contract.left_boundary_m, contract.right_boundary_m, cells + 1)
    initial_mass = float(density.sum()) * dx
    cumulative_inflow = 0.0
    cumulative_outflow = 0.0
    maximum_relative_mass_error = 0.0
    maximum_step_mass_residual = 0.0
    records: list[dict[str, Any]] = []
    characteristic_courant = abs(contact.speed_mps) * dt / dx

    for step in range(1, int(plan["solver_steps"]) + 1):
        fluxes = np.empty(cells + 1, dtype=np.float64)
        fluxes[0] = min(
            float(contract.fd.demand(contact.left_density)),
            float(contract.fd.supply(density[0])),
        )
        fluxes[1:-1] = np.minimum(
            contract.fd.demand(density[:-1]),
            contract.fd.supply(density[1:]),
        )
        fluxes[-1] = min(
            float(contract.fd.demand(density[-1])),
            float(contract.fd.supply(contact.right_density)),
        )
        mass_before = float(density.sum()) * dx
        updated = density + (dt / dx) * (fluxes[:-1] - fluxes[1:])
        if (
            not np.all(np.isfinite(updated))
            or np.any(updated < 0.0)
            or np.any(updated > contract.fd.jam_density)
        ):
            raise RuntimeError(
                f"density-domain hard failure for {contact.contact_id}, dx={dx}, step={step}"
            )
        mass_after = float(updated.sum()) * dx
        expected_mass_after = mass_before + dt * (
            float(fluxes[0]) - float(fluxes[-1])
        )
        maximum_step_mass_residual = max(
            maximum_step_mass_residual, abs(mass_after - expected_mass_after)
        )
        cumulative_inflow += dt * float(fluxes[0])
        cumulative_outflow += dt * float(fluxes[-1])
        cumulative_residual = mass_after - (
            initial_mass + cumulative_inflow - cumulative_outflow
        )
        relative_mass_error = abs(cumulative_residual) / max(
            1.0, abs(initial_mass), abs(initial_mass + cumulative_inflow)
        )
        maximum_relative_mass_error = max(
            maximum_relative_mass_error, relative_mass_error
        )
        density = updated

        if step in observation_by_step:
            observation = observation_by_step[step]
            time_value = float(observation["time_seconds"])
            exact = _exact_step_average(
                edges,
                contact.left_density,
                contact.right_density,
                contact.speed_mps * time_value,
            )
            binomial = _binomial_contact_density(
                cell_count=cells,
                steps=step,
                courant=characteristic_courant,
                left_density=contact.left_density,
                right_density=contact.right_density,
                speed_mps=contact.speed_mps,
            )
            absolute_oracle_difference = np.abs(density - binomial)
            records.append(
                {
                    **observation,
                    "godunov_continuum_integrated_l1_vehicles": float(
                        np.abs(density - exact).sum() * dx
                    ),
                    "binomial_continuum_integrated_l1_vehicles": float(
                        np.abs(binomial - exact).sum() * dx
                    ),
                    "godunov_binomial_maximum_absolute_density_difference": float(
                        absolute_oracle_difference.max()
                    ),
                    "godunov_binomial_integrated_l1_difference_vehicles": float(
                        absolute_oracle_difference.sum() * dx
                    ),
                }
            )

    return {
        "contact_id": contact.contact_id,
        "branch": contact.branch,
        "speed_mps": contact.speed_mps,
        "cell_width_m": dx,
        "cell_count": cells,
        "solver_steps": int(plan["solver_steps"]),
        "time_step_seconds": dt,
        "free_characteristic_cfl": plan["free_characteristic_cfl"],
        "contact_characteristic_cfl": characteristic_courant,
        "cell_updates": cells * int(plan["solver_steps"]),
        "density_domain_hard_violation_count": 0,
        "maximum_relative_mass_error": maximum_relative_mass_error,
        "maximum_absolute_step_mass_residual_vehicles": maximum_step_mass_residual,
        "observations": records,
    }


def _regression_slope(cell_widths: list[float], errors: list[float]) -> float:
    log_widths = [math.log(value) for value in cell_widths]
    log_errors = [math.log(value) for value in errors]
    mean_width = math.fsum(log_widths) / len(log_widths)
    mean_error = math.fsum(log_errors) / len(log_errors)
    numerator = math.fsum(
        (x_value - mean_width) * (y_value - mean_error)
        for x_value, y_value in zip(log_widths, log_errors, strict=True)
    )
    denominator = math.fsum((value - mean_width) ** 2 for value in log_widths)
    return numerator / denominator


def _strictly_decreases(values: list[float]) -> bool:
    return all(
        left > right
        for left, right in zip(values[:-1], values[1:], strict=True)
    )


def _qualification_summary(contract: Any, runs: list[dict[str, Any]]) -> dict[str, Any]:
    import numpy as np

    criteria = contract.document["qualification_criteria"]
    domain_length = contract.right_boundary_m - contract.left_boundary_m
    pointwise_roundoff_tolerance = (
        4096.0 * np.finfo(np.float64).eps * max(1.0, contract.fd.jam_density)
    )
    integrated_roundoff_tolerance = pointwise_roundoff_tolerance * domain_length
    aggregates: list[dict[str, Any]] = []
    regression_checks: list[bool] = []
    monotonic_checks: list[bool] = []
    phase_checks: list[bool] = []
    finest_four = [float(value) for value in criteria["finest_four_cell_widths_m"]]
    for contact in contract.contacts:
        contact_runs = {
            float(row["cell_width_m"]): row
            for row in runs
            if row["contact_id"] == contact.contact_id
        }
        grid_rows: list[dict[str, Any]] = []
        for dx in contract.cell_widths_m:
            run = contact_runs[dx]
            godunov_mean = math.fsum(
                float(row["godunov_continuum_integrated_l1_vehicles"])
                for row in run["observations"]
            ) / len(run["observations"])
            binomial_mean = math.fsum(
                float(row["binomial_continuum_integrated_l1_vehicles"])
                for row in run["observations"]
            ) / len(run["observations"])
            phase_counts = Counter(
                float(row["subcell_phase"]) for row in run["observations"]
            )
            expected_unique = int(
                contract.document["phase_observations"]["expected_unique_phase_count"][
                    contact.contact_id
                ]
            )
            expected_repetitions = int(
                contract.document["phase_observations"][
                    "expected_repetitions_per_phase"
                ][contact.contact_id]
            )
            phase_passed = (
                len(phase_counts) == expected_unique
                and set(phase_counts.values()) == {expected_repetitions}
            )
            phase_checks.append(phase_passed)
            grid_rows.append(
                {
                    "cell_width_m": dx,
                    "godunov_phase_mean_integrated_l1_vehicles": godunov_mean,
                    "binomial_phase_mean_integrated_l1_vehicles": binomial_mean,
                    "unique_phase_count": len(phase_counts),
                    "repetitions_per_phase": sorted(set(phase_counts.values())),
                    "phase_cycle_passed": phase_passed,
                }
            )
        godunov_means = [
            float(row["godunov_phase_mean_integrated_l1_vehicles"])
            for row in grid_rows
        ]
        binomial_means = [
            float(row["binomial_phase_mean_integrated_l1_vehicles"])
            for row in grid_rows
        ]
        strictly_decreasing = (
            _strictly_decreases(godunov_means)
            and _strictly_decreases(binomial_means)
        )
        monotonic_checks.append(strictly_decreasing)
        finest_indices = [contract.cell_widths_m.index(value) for value in finest_four]
        godunov_slope = _regression_slope(
            finest_four, [godunov_means[index] for index in finest_indices]
        )
        binomial_slope = _regression_slope(
            finest_four, [binomial_means[index] for index in finest_indices]
        )
        slope_passed = all(
            float(criteria["phase_mean_loglog_regression_slope_min"])
            <= value
            <= float(criteria["phase_mean_loglog_regression_slope_max"])
            for value in (godunov_slope, binomial_slope)
        )
        regression_checks.append(slope_passed)
        aggregates.append(
            {
                "contact_id": contact.contact_id,
                "grids": grid_rows,
                "phase_mean_strictly_decreases": strictly_decreasing,
                "godunov_finest_four_regression_slope": godunov_slope,
                "binomial_finest_four_regression_slope": binomial_slope,
                "regression_slope_passed": slope_passed,
            }
        )

    checks = {
        "technical_runs_10_of_10": len(runs)
        == int(criteria["technical_runs_required"]),
        "density_domain_invariant": all(
            int(row["density_domain_hard_violation_count"])
            <= int(criteria["density_domain_hard_violation_count_max"])
            for row in runs
        ),
        "open_boundary_relative_mass_error": all(
            float(row["maximum_relative_mass_error"])
            <= float(criteria["open_boundary_relative_mass_error_max"])
            for row in runs
        ),
        "godunov_matches_binomial_pointwise_at_roundoff": all(
            float(observation["godunov_binomial_maximum_absolute_density_difference"])
            <= pointwise_roundoff_tolerance
            for row in runs
            for observation in row["observations"]
        ),
        "godunov_matches_binomial_integrated_at_roundoff": all(
            float(observation["godunov_binomial_integrated_l1_difference_vehicles"])
            <= integrated_roundoff_tolerance
            for row in runs
            for observation in row["observations"]
        ),
        "complete_reachable_phase_cycles": all(phase_checks),
        "phase_mean_integrated_l1_strictly_decreases": all(monotonic_checks),
        "finest_four_phase_mean_regression_slopes": all(regression_checks),
    }
    return {
        "checks": checks,
        "passed": all(checks.values()),
        "pointwise_roundoff_tolerance": pointwise_roundoff_tolerance,
        "integrated_roundoff_tolerance_vehicles": integrated_roundoff_tolerance,
        "contact_aggregates": aggregates,
    }


def run_contact_phase_oracle(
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

    from cascade_pinn.pinn_lwr_contact_phase_oracle_v01 import (
        derive_execution_budget,
        load_contact_phase_contract,
    )

    contract = load_contact_phase_contract(config_path)
    if output_dir.exists():
        raise FileExistsError(f"output directory already exists: {output_dir}")
    output_dir.mkdir(parents=True)
    started = time.time()
    runs = [
        _simulate_contact(contract, contact, dx)
        for contact in contract.contacts
        for dx in contract.cell_widths_m
    ]
    realized_budget = {
        "contact_count": len(contract.contacts),
        "run_count": len(runs),
        "total_solver_steps": sum(int(row["solver_steps"]) for row in runs),
        "finite_volume_cell_updates": sum(int(row["cell_updates"]) for row in runs),
        "observation_record_count": sum(len(row["observations"]) for row in runs),
        "closed_form_cell_evaluations": sum(
            int(row["cell_count"]) * len(row["observations"]) for row in runs
        ),
        "continuum_cell_average_evaluations": sum(
            int(row["cell_count"]) * len(row["observations"]) for row in runs
        ),
    }
    planned_budget = derive_execution_budget(contract)
    qualification = _qualification_summary(contract, runs)
    qualification["checks"]["execution_budget_matches"] = realized_budget == planned_budget
    qualification["passed"] = all(qualification["checks"].values())
    status = (
        "CONTACT_PHASE_SOURCE_DIAGNOSED"
        if qualification["passed"]
        else "CONTACT_PHASE_DIAGNOSTIC_NEGATIVE_NO_ADAPTATION"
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
        "contacts": [
            {
                "contact_id": contact.contact_id,
                "branch": contact.branch,
                "left_density": contact.left_density,
                "right_density": contact.right_density,
                "speed_mps": contact.speed_mps,
            }
            for contact in contract.contacts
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
    return run_contact_phase_oracle(
        args.config.resolve(),
        args.output_dir.resolve(),
        args.project_revision,
        args.server_execution_ack,
    )


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Run the fixed cross-critical triangular-LWR rarefaction development check."""

from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from cascade_pinn.physics import (  # noqa: E402
    GodunovCTM,
    OpenBoundary,
    RiemannProblem,
    TriangularFundamentalDiagram,
)


def _write_json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))
        + "\n",
        encoding="utf-8",
    )


def _solve(config: dict[str, Any], n_cells: int) -> dict[str, float | int]:
    fd_spec = config["fundamental_diagram"]
    problem_spec = config["riemann_problem"]
    fd = TriangularFundamentalDiagram(
        float(fd_spec["free_flow_speed"]),
        float(fd_spec["congestion_wave_speed"]),
        float(fd_spec["jam_density"]),
    )
    problem = RiemannProblem(
        fd=fd,
        left_density=float(problem_spec["left_density"]),
        right_density=float(problem_spec["right_density"]),
        discontinuity=float(problem_spec["discontinuity"]),
    )
    dx = float(problem_spec["link_length"]) / n_cells
    dt = float(config["numerics"]["cfl_fraction"]) * dx / fd.maximum_wave_speed
    duration = float(problem_spec["duration"])
    solver = GodunovCTM(
        fd=fd,
        length=float(problem_spec["link_length"]),
        n_cells=n_cells,
        dt=dt,
        boundary=OpenBoundary.from_reservoir_densities(
            fd,
            upstream_density=problem.left_density,
            downstream_density=problem.right_density,
        ),
    )
    initial = problem.exact_rarefaction_cell_averages(solver.cell_edges, time=0.0)
    result = solver.run_for(initial, duration=duration)
    exact = problem.exact_rarefaction_cell_averages(
        solver.cell_edges, time=duration
    )
    return {
        "n_cells": n_cells,
        "dx": dx,
        "dt": dt,
        "steps": len(result.ledger.steps),
        "l1_error": float(np.sum(np.abs(result.final_density - exact)) * dx),
        "exact_mass_error": abs(
            result.ledger.final_mass - float(np.sum(exact) * dx)
        ),
        "relative_ledger_error": result.ledger.relative_balance_error,
        "minimum_density": float(np.min(result.densities)),
        "maximum_density": float(np.max(result.densities)),
        "minimum_flux": float(np.min(result.fluxes)),
        "maximum_flux": float(np.max(result.fluxes)),
    }


def run(config_path: Path, output_dir: Path, source_commit: str) -> int:
    if output_dir.exists():
        raise FileExistsError(f"output directory already exists: {output_dir}")
    output_dir.mkdir(parents=True)
    started = time.time()
    config = json.loads(config_path.read_text(encoding="utf-8"))
    resolutions = [int(value) for value in config["numerics"]["resolutions"]]
    rows = [_solve(config, n_cells) for n_cells in resolutions]

    fd_spec = config["fundamental_diagram"]
    fd = TriangularFundamentalDiagram(
        float(fd_spec["free_flow_speed"]),
        float(fd_spec["congestion_wave_speed"]),
        float(fd_spec["jam_density"]),
    )
    criteria = config["criteria"]
    errors = [float(row["l1_error"]) for row in rows]
    checks = {
        "strict_l1_decrease": all(
            errors[index + 1] < errors[index] for index in range(len(errors) - 1)
        ),
        "finest_to_coarsest_l1_ratio": errors[-1] / errors[0]
        <= float(criteria["finest_to_coarsest_l1_ratio_max"]),
        "exact_mass": max(float(row["exact_mass_error"]) for row in rows)
        <= float(criteria["exact_mass_error_max"]),
        "mass_ledger": max(float(row["relative_ledger_error"]) for row in rows)
        <= float(criteria["relative_ledger_error_max"]),
        "density_bounds": min(float(row["minimum_density"]) for row in rows)
        >= -float(criteria["hard_constraint_tolerance"])
        and max(float(row["maximum_density"]) for row in rows)
        <= fd.jam_density + float(criteria["hard_constraint_tolerance"]),
        "flux_bounds": min(float(row["minimum_flux"]) for row in rows)
        >= -float(criteria["hard_constraint_tolerance"])
        and max(float(row["maximum_flux"]) for row in rows)
        <= fd.capacity + float(criteria["hard_constraint_tolerance"]),
    }
    passed = all(checks.values())
    summary = {
        "design_id": config["design_id"],
        "status": "DEVELOPMENT_PASS" if passed else "DEVELOPMENT_HOLD",
        "source_commit": source_commit,
        "environment": {
            "hostname": platform.node(),
            "platform": platform.platform(),
            "python": sys.version,
            "numpy": np.__version__,
        },
        "runs": rows,
        "checks": checks,
        "elapsed_wall_seconds": time.time() - started,
        "claim_boundary": config["claim_boundary"],
    }
    _write_json(output_dir / "run-summary.json", summary)
    (output_dir / "run.log").write_text(
        f"status={summary['status']} resolutions={resolutions} "
        f"l1_errors={errors}\n",
        encoding="utf-8",
    )
    return 0 if passed else 2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--source-commit", required=True)
    arguments = parser.parse_args()
    return run(
        arguments.config.resolve(),
        arguments.output_dir.resolve(),
        arguments.source_commit,
    )


if __name__ == "__main__":
    raise SystemExit(main())

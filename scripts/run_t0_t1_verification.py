#!/usr/bin/env python3
"""Run deterministic T0/T1 software verification and emit an auditable JSON report.

This runner exercises only numerical and software contracts.  Its output is
deliberately marked as non-scientific evidence: a successful run cannot pass a
research gate, validate a causal claim, or support a publication claim by
itself.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import numpy as np

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = REPOSITORY_ROOT / "src"
if str(SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(SOURCE_ROOT))

from cascade_pinn.physics import (  # noqa: E402
    ClosedBoundary,
    DAGNetworkCTM,
    GodunovCTM,
    NetworkJunction,
    NetworkLink,
    OpenBoundary,
    RiemannProblem,
    TriangularFundamentalDiagram,
    full_fifo_diverge,
    general_full_fifo_junction,
    incident_with_recovery,
    priority_merge,
)

REPORT_SCHEMA_VERSION = "1.2.0"
RUNNER_VERSION = "1.2.0"
DEFAULT_OUTPUT = REPOSITORY_ROOT / "reports" / "verification" / (
    "t0_t1_software_verification.json"
)

SOURCE_PATHS = (
    "scripts/run_t0_t1_verification.py",
    "src/cascade_pinn/physics/fundamental_diagram.py",
    "src/cascade_pinn/physics/ctm.py",
    "src/cascade_pinn/physics/scenarios.py",
    "src/cascade_pinn/physics/junctions.py",
    "src/cascade_pinn/physics/general_junction.py",
    "src/cascade_pinn/physics/network.py",
    "configs/physics/base.yaml",
    "configs/physics/t1_junction.yaml",
    "configs/physics/t1_small_network.yaml",
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _git_provenance() -> dict[str, Any]:
    """Return best-effort repository provenance without making it a pass criterion."""

    def run_git(*arguments: str) -> subprocess.CompletedProcess[str] | None:
        try:
            return subprocess.run(
                ["git", *arguments],
                cwd=REPOSITORY_ROOT,
                check=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=5.0,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
            return None

    revision_result = run_git("rev-parse", "HEAD")
    status_result = run_git("status", "--porcelain=v1")
    revision = None
    if revision_result is not None and revision_result.returncode == 0:
        revision = revision_result.stdout.strip() or None
    dirty = None
    if status_result is not None and status_result.returncode == 0:
        dirty = bool(status_result.stdout)
    return {
        "revision": revision,
        "working_tree_dirty": dirty,
        "provenance_is_a_verification_criterion": False,
    }


def _source_hashes() -> dict[str, str | None]:
    return {
        relative: _sha256(REPOSITORY_ROOT / relative)
        if (REPOSITORY_ROOT / relative).is_file()
        else None
        for relative in SOURCE_PATHS
    }


def _fd() -> TriangularFundamentalDiagram:
    return TriangularFundamentalDiagram(
        free_flow_speed=1.0,
        congestion_wave_speed=0.5,
        jam_density=1.0,
    )


def _capacity_violation_count(
    result: Any,
    fd: TriangularFundamentalDiagram,
) -> int:
    if result.fluxes.size == 0:
        return 0
    limits = fd.capacity * result.capacity_multipliers
    tolerance = 512.0 * np.finfo(np.float64).eps * max(1.0, fd.capacity)
    return int(np.count_nonzero(result.fluxes > limits + tolerance))


def _density_violation_count(result: Any, fd: TriangularFundamentalDiagram) -> int:
    tolerance = 512.0 * np.finfo(np.float64).eps * max(1.0, fd.jam_density)
    return int(
        np.count_nonzero(
            (result.densities < -tolerance)
            | (result.densities > fd.jam_density + tolerance)
        )
    )


def _max_step_residual(result: Any) -> float:
    return max((abs(step.balance_residual) for step in result.ledger.steps), default=0.0)


def _closed_boundary_check() -> dict[str, Any]:
    fd = _fd()
    solver = GodunovCTM(
        fd=fd,
        length=2.0,
        n_cells=50,
        dt=0.032,
        boundary=ClosedBoundary(),
    )
    initial = np.linspace(0.04, 0.91, solver.n_cells, dtype=np.float64)
    result = solver.run(initial, steps=300)
    mass_error = abs(result.ledger.final_mass - result.ledger.initial_mass)
    density_violations = _density_violation_count(result, fd)
    capacity_violations = _capacity_violation_count(result, fd)
    relative_limit = 1.0e-6
    step_limit = 1.0e-12
    criteria = {
        "relative_mass_error_within_contract": (
            result.ledger.relative_balance_error <= relative_limit
        ),
        "absolute_mass_closure_within_roundoff_guard": mass_error <= step_limit,
        "boundary_inflow_is_zero": result.ledger.cumulative_inflow_mass == 0.0,
        "boundary_outflow_is_zero": result.ledger.cumulative_outflow_mass == 0.0,
        "source_mass_is_zero": result.ledger.cumulative_source_mass == 0.0,
        "density_domain_is_invariant": density_violations == 0,
        "interface_capacity_is_respected": capacity_violations == 0,
        "stepwise_balance_within_roundoff_guard": _max_step_residual(result) <= step_limit,
    }
    return {
        "requirement": "Closed-boundary conservative CTM mass balance",
        "contract_source": "configs/physics/base.yaml#verification_gates",
        "configuration": {
            "length": solver.length,
            "n_cells": solver.n_cells,
            "dt": solver.dt,
            "steps": 300,
            "cfl": solver.cfl,
            "boundary": "closed",
        },
        "thresholds": {
            "relative_mass_error_max": relative_limit,
            "roundoff_guard_max": step_limit,
            "hard_density_violations_max": 0,
            "hard_capacity_violations_max": 0,
        },
        "metrics": {
            "initial_mass": result.ledger.initial_mass,
            "final_mass": result.ledger.final_mass,
            "absolute_mass_error": mass_error,
            "relative_balance_error": result.ledger.relative_balance_error,
            "max_step_abs_balance_residual": _max_step_residual(result),
            "cumulative_inflow_mass": result.ledger.cumulative_inflow_mass,
            "cumulative_outflow_mass": result.ledger.cumulative_outflow_mass,
            "cumulative_source_mass": result.ledger.cumulative_source_mass,
            "density_min": float(np.min(result.densities)),
            "density_max": float(np.max(result.densities)),
            "hard_density_violations": density_violations,
            "hard_capacity_violations": capacity_violations,
        },
        "criterion_results": criteria,
    }


def _open_boundary_check() -> dict[str, Any]:
    fd = _fd()
    solver = GodunovCTM(
        fd=fd,
        length=1.0,
        n_cells=25,
        dt=0.032,
        boundary=OpenBoundary(upstream_demand=0.24, downstream_supply=0.28),
    )
    result = solver.run(0.05, steps=120)
    expected_final = (
        result.ledger.initial_mass
        + result.ledger.cumulative_inflow_mass
        - result.ledger.cumulative_outflow_mass
        + result.ledger.cumulative_source_mass
    )
    closure_error = abs(result.ledger.final_mass - expected_final)
    density_violations = _density_violation_count(result, fd)
    capacity_violations = _capacity_violation_count(result, fd)
    relative_limit = 1.0e-3
    step_limit = 1.0e-12
    criteria = {
        "relative_ledger_error_within_contract": (
            result.ledger.relative_balance_error <= relative_limit
        ),
        "cumulative_ledger_closes": closure_error <= step_limit,
        "every_step_ledger_closes": _max_step_residual(result) <= step_limit,
        "nontrivial_inflow_was_accounted": result.ledger.cumulative_inflow_mass > 0.0,
        "nontrivial_outflow_was_accounted": result.ledger.cumulative_outflow_mass > 0.0,
        "source_mass_is_zero": result.ledger.cumulative_source_mass == 0.0,
        "density_domain_is_invariant": density_violations == 0,
        "interface_capacity_is_respected": capacity_violations == 0,
    }
    return {
        "requirement": "Open-boundary inflow/outflow mass ledger",
        "contract_source": "configs/physics/base.yaml#verification_gates",
        "configuration": {
            "length": solver.length,
            "n_cells": solver.n_cells,
            "dt": solver.dt,
            "steps": 120,
            "cfl": solver.cfl,
            "boundary": "open_demand_supply",
            "upstream_demand": 0.24,
            "downstream_supply": 0.28,
        },
        "thresholds": {
            "relative_ledger_error_max": relative_limit,
            "roundoff_guard_max": step_limit,
            "hard_density_violations_max": 0,
            "hard_capacity_violations_max": 0,
        },
        "metrics": {
            "initial_mass": result.ledger.initial_mass,
            "final_mass": result.ledger.final_mass,
            "ledger_expected_final_mass": expected_final,
            "absolute_ledger_closure_error": closure_error,
            "relative_balance_error": result.ledger.relative_balance_error,
            "max_step_abs_balance_residual": _max_step_residual(result),
            "cumulative_inflow_mass": result.ledger.cumulative_inflow_mass,
            "cumulative_outflow_mass": result.ledger.cumulative_outflow_mass,
            "cumulative_source_mass": result.ledger.cumulative_source_mass,
            "hard_density_violations": density_violations,
            "hard_capacity_violations": capacity_violations,
        },
        "criterion_results": criteria,
    }


def _solve_moving_shock(n_cells: int) -> dict[str, float | int]:
    fd = _fd()
    problem = RiemannProblem(
        fd=fd,
        left_density=0.2,
        right_density=0.8,
        discontinuity=0.6,
    )
    dx = 1.0 / n_cells
    dt = 0.8 * dx / fd.maximum_wave_speed
    duration = 0.24
    solver = GodunovCTM(
        fd=fd,
        length=1.0,
        n_cells=n_cells,
        dt=dt,
        boundary=OpenBoundary.from_reservoir_densities(
            fd,
            upstream_density=problem.left_density,
            downstream_density=problem.right_density,
        ),
    )
    initial = problem.exact_shock_cell_averages(solver.cell_edges, time=0.0)
    result = solver.run_for(initial, duration=duration)
    exact = problem.exact_shock_cell_averages(solver.cell_edges, time=duration)
    l1_error = float(np.sum(np.abs(result.final_density - exact), dtype=np.float64) * dx)
    jump_index = int(np.argmax(np.diff(result.final_density)))
    numerical_position = float(solver.cell_edges[jump_index + 1])
    exact_position = problem.shock_position(duration)
    return {
        "n_cells": n_cells,
        "dx": dx,
        "dt": dt,
        "steps": int(round(duration / dt)),
        "l1_error": l1_error,
        "numerical_shock_position": numerical_position,
        "exact_shock_position": exact_position,
        "absolute_position_error": abs(numerical_position - exact_position),
        "position_error_cell_widths": abs(numerical_position - exact_position) / dx,
        "total_variation": float(np.sum(np.abs(np.diff(result.final_density)))),
        "relative_balance_error": result.ledger.relative_balance_error,
    }


def _riemann_direction_check() -> dict[str, Any]:
    fd = _fd()
    problem = RiemannProblem(fd, 0.2, 0.8, 0.6)
    duration = 0.24
    exact_position = problem.shock_position(duration)
    resolutions = (50, 100, 200)
    runs = [_solve_moving_shock(n_cells) for n_cells in resolutions]
    position_tolerance_cells = 2.0
    criteria = {
        "riemann_solution_is_a_shock": problem.wave_type == "shock",
        "rankine_hugoniot_speed_is_upstream": problem.shock_speed < 0.0,
        "exact_shock_moves_upstream": exact_position < problem.discontinuity,
        "all_numerical_shocks_move_upstream": all(
            float(run["numerical_shock_position"]) < problem.discontinuity for run in runs
        ),
        "all_positions_within_two_cells": all(
            float(run["position_error_cell_widths"]) <= position_tolerance_cells
            for run in runs
        ),
    }
    return {
        "requirement": "Riemann shock direction and Rankine-Hugoniot consistency",
        "contract_source": (
            "configs/physics/base.yaml#verification_gates."
            "require_shock_direction_consistency"
        ),
        "configuration": {
            "left_density": problem.left_density,
            "right_density": problem.right_density,
            "initial_discontinuity": problem.discontinuity,
            "duration": duration,
            "resolutions": list(resolutions),
        },
        "thresholds": {"position_error_cell_widths_max": position_tolerance_cells},
        "metrics": {
            "wave_type": problem.wave_type,
            "rankine_hugoniot_speed": problem.shock_speed,
            "exact_final_shock_position": exact_position,
            "runs": runs,
        },
        "criterion_results": criteria,
    }


def _riemann_convergence_check() -> dict[str, Any]:
    resolutions = (50, 100, 200)
    runs = [_solve_moving_shock(n_cells) for n_cells in resolutions]
    errors = [float(run["l1_error"]) for run in runs]
    fine_to_coarse_ratio = errors[-1] / errors[0]
    maximum_ratio = 0.8
    variation_limit = 0.6 + 2.0e-12
    criteria = {
        "l1_error_strictly_decreases_at_each_refinement": (
            errors[1] < errors[0] and errors[2] < errors[1]
        ),
        "fine_grid_error_reduction_meets_guard": fine_to_coarse_ratio < maximum_ratio,
        "total_variation_does_not_increase_above_initial_jump": all(
            float(run["total_variation"]) <= variation_limit for run in runs
        ),
        "mass_ledger_remains_closed": all(
            float(run["relative_balance_error"]) <= 1.0e-12 for run in runs
        ),
    }
    return {
        "requirement": "Riemann shock finite-volume grid convergence",
        "contract_source": (
            "configs/physics/base.yaml#verification_gates.require_grid_convergence"
        ),
        "configuration": {"resolutions": list(resolutions), "refinement_factor": 2},
        "thresholds": {
            "fine_to_coarse_l1_error_ratio_max_exclusive": maximum_ratio,
            "total_variation_max": variation_limit,
            "relative_mass_error_max": 1.0e-12,
        },
        "metrics": {
            "l1_errors": errors,
            "successive_error_ratios": [errors[1] / errors[0], errors[2] / errors[1]],
            "fine_to_coarse_l1_error_ratio": fine_to_coarse_ratio,
            "runs": runs,
        },
        "criterion_results": criteria,
    }


def _incident_interface_check() -> dict[str, Any]:
    fd = _fd()
    interface = 10
    incident = incident_with_recovery(
        interface=interface,
        onset=0.08,
        clearance=0.24,
        recovery_end=0.40,
        reduced_multiplier=0.0,
        name="verification_full_closure",
    )
    solver = GodunovCTM(
        fd=fd,
        length=1.0,
        n_cells=20,
        dt=0.04,
        boundary=OpenBoundary.from_reservoir_densities(
            fd,
            upstream_density=0.2,
            downstream_density=0.2,
        ),
        incidents=(incident,),
    )
    state = np.full(solver.n_cells, 0.2, dtype=np.float64)
    sample_times = {"pre": 0.04, "closed": 0.12, "recovering_midpoint": 0.32, "post": 0.40}
    samples: dict[str, dict[str, float]] = {}
    closed_multipliers: np.ndarray | None = None
    for phase, time in sample_times.items():
        fluxes, multipliers = solver.interface_fluxes(state, time=time)
        samples[phase] = {
            "time": time,
            "multiplier": float(multipliers[interface]),
            "flux": float(fluxes[interface]),
        }
        if phase == "closed":
            closed_multipliers = multipliers
    assert closed_multipliers is not None
    result = solver.run(state, steps=12)
    capacity_violations = _capacity_violation_count(result, fd)
    other_multipliers = np.delete(closed_multipliers, interface)
    criteria = {
        "capacity_restriction_is_local_to_named_interface": bool(
            np.all(other_multipliers == 1.0)
        ),
        "complete_closure_has_zero_interface_flux": samples["closed"]["flux"] == 0.0,
        "linear_recovery_multiplier_is_half_at_midpoint": bool(
            np.isclose(samples["recovering_midpoint"]["multiplier"], 0.5)
        ),
        "recovery_flux_obeys_reduced_interface_capacity": bool(
            np.isclose(samples["recovering_midpoint"]["flux"], 0.5 * fd.capacity)
        ),
        "post_recovery_multiplier_is_one": samples["post"]["multiplier"] == 1.0,
        "incident_never_enters_mass_ledger_as_source": (
            result.ledger.cumulative_source_mass == 0.0
        ),
        "ledger_closes_during_incident": result.ledger.relative_balance_error <= 1.0e-12,
        "restricted_capacity_is_never_exceeded": capacity_violations == 0,
    }
    return {
        "requirement": "Localized incident interface capacity without a mass source/sink",
        "contract_source": "configs/physics/base.yaml#physics_contract",
        "configuration": {
            "interface": interface,
            "onset": 0.08,
            "clearance": 0.24,
            "recovery_end": 0.40,
            "reduced_multiplier": 0.0,
            "n_cells": solver.n_cells,
            "dt": solver.dt,
            "steps": 12,
        },
        "thresholds": {
            "relative_mass_error_max": 1.0e-12,
            "hard_capacity_violations_max": 0,
        },
        "metrics": {
            "phase_samples": samples,
            "cumulative_source_mass": result.ledger.cumulative_source_mass,
            "relative_balance_error": result.ledger.relative_balance_error,
            "hard_capacity_violations": capacity_violations,
        },
        "criterion_results": criteria,
    }


def _full_fifo_diverge_check() -> dict[str, Any]:
    tolerance = 1.0e-12
    demand = 0.8
    ratios = np.array([0.25, 0.50, 0.25])
    supplies = np.array([0.12, 0.15, 0.40])
    result = full_fifo_diverge(demand, ratios, supplies)

    zero_ratios = np.array([0.60, 0.0, 0.40])
    zero_supplies = np.array([0.30, 0.0, 0.30])
    zero_result = full_fifo_diverge(0.4, zero_ratios, zero_supplies)
    conservation_error = abs(result.conservation_residual)
    zero_conservation_error = abs(zero_result.conservation_residual)
    criteria = {
        "incoming_flow_respects_demand": float(result.incoming_flows[0]) <= demand + tolerance,
        "outgoing_flows_respect_supplies": bool(
            np.all(result.outgoing_flows <= supplies + tolerance)
        ),
        "full_fifo_turning_ratios_are_preserved": bool(
            np.allclose(
                result.outgoing_flows,
                ratios * result.incoming_flows[0],
                rtol=0.0,
                atol=tolerance,
            )
        ),
        "node_conservation_holds": conservation_error <= tolerance,
        "binding_receiving_constraint_is_reported": (
            "outgoing_supply[1]" in result.active_constraints
        ),
        "zero_turning_blocked_exit_does_not_constrain_other_movements": bool(
            np.isclose(zero_result.incoming_flows[0], 0.4)
            and zero_result.outgoing_flows[1] == 0.0
        ),
        "zero_turning_case_is_conservative": zero_conservation_error <= tolerance,
    }
    return {
        "requirement": "T1 one-to-many full-FIFO diverge hard constraints",
        "contract_source": (
            "configs/physics/t1_junction.yaml#t1_scope.implemented.full_fifo_diverge"
        ),
        "configuration": {
            "main_case": {
                "incoming_demand": demand,
                "turning_ratios": ratios.tolist(),
                "outgoing_supplies": supplies.tolist(),
            },
            "zero_turning_case": {
                "incoming_demand": 0.4,
                "turning_ratios": zero_ratios.tolist(),
                "outgoing_supplies": zero_supplies.tolist(),
            },
        },
        "thresholds": {"mass_tolerance": tolerance},
        "metrics": {
            "main_incoming_flows": result.incoming_flows.tolist(),
            "main_outgoing_flows": result.outgoing_flows.tolist(),
            "main_conservation_residual": result.conservation_residual,
            "main_active_constraints": list(result.active_constraints),
            "zero_turning_incoming_flows": zero_result.incoming_flows.tolist(),
            "zero_turning_outgoing_flows": zero_result.outgoing_flows.tolist(),
            "zero_turning_conservation_residual": zero_result.conservation_residual,
        },
        "criterion_results": criteria,
    }


def _priority_merge_check() -> dict[str, Any]:
    tolerance = 1.0e-12
    demands = np.array([0.05, 0.50, 0.50])
    priorities = np.array([1.0, 2.0, 1.0])
    supply = 0.40
    result = priority_merge(demands, priorities, supply)
    scaled_result = priority_merge(demands, 17.0 * priorities, supply)
    unsaturated = np.array([1, 2])
    water_levels = result.incoming_flows[unsaturated] / priorities[unsaturated]
    criteria = {
        "incoming_flows_respect_demands": bool(
            np.all(result.incoming_flows <= demands + tolerance)
        ),
        "outgoing_flow_respects_supply": float(result.outgoing_flows[0]) <= supply + tolerance,
        "node_conservation_holds": abs(result.conservation_residual) <= tolerance,
        "unused_share_is_redistributed_by_priority": bool(
            np.allclose(water_levels, water_levels[0], rtol=0.0, atol=tolerance)
        ),
        "demand_limited_input_is_reported": (
            "incoming_demand[0]" in result.active_constraints
        ),
        "receiving_constraint_is_reported": (
            "outgoing_supply[0]" in result.active_constraints
        ),
        "allocation_is_priority_common_scale_invariant": bool(
            np.allclose(
                result.incoming_flows,
                scaled_result.incoming_flows,
                rtol=0.0,
                atol=tolerance,
            )
        ),
        "all_flows_are_nonnegative": bool(
            np.all(result.incoming_flows >= 0.0) and np.all(result.outgoing_flows >= 0.0)
        ),
    }
    return {
        "requirement": "T1 many-to-one priority merge hard constraints",
        "contract_source": "configs/physics/t1_junction.yaml#t1_scope.implemented.priority_merge",
        "configuration": {
            "incoming_demands": demands.tolist(),
            "priorities": priorities.tolist(),
            "outgoing_supply": supply,
            "priority_scale_invariance_factor": 17.0,
        },
        "thresholds": {"mass_tolerance": tolerance},
        "metrics": {
            "incoming_flows": result.incoming_flows.tolist(),
            "outgoing_flows": result.outgoing_flows.tolist(),
            "conservation_residual": result.conservation_residual,
            "active_constraints": list(result.active_constraints),
            "unsaturated_water_levels": water_levels.tolist(),
            "scaled_priority_incoming_flows": scaled_result.incoming_flows.tolist(),
        },
        "criterion_results": criteria,
    }


def _network_link(
    link_id: str,
    upstream_node: str | None,
    downstream_node: str | None,
    *,
    length: float = 1.0,
    n_cells: int = 4,
) -> NetworkLink:
    return NetworkLink(
        link_id=link_id,
        fd=_fd(),
        length=length,
        n_cells=n_cells,
        upstream_node=upstream_node,
        downstream_node=downstream_node,
    )


def _one_to_one_network(
    *,
    factor: float | Callable[[float], float] = 1.0,
    source_demand: float = 0.0,
    sink_supply: float = 0.0,
    upstream_length: float = 1.0,
    downstream_length: float = 1.0,
) -> DAGNetworkCTM:
    links = (
        _network_link("up", None, "junction", length=upstream_length),
        _network_link("down", "junction", None, length=downstream_length),
    )
    junction = NetworkJunction(
        node_id="junction",
        node_type="one_to_one",
        incoming_links=("up",),
        outgoing_links=("down",),
        movement_capacity_factors=(factor,),
    )
    return DAGNetworkCTM(
        links=links,
        junctions=(junction,),
        dt=0.2,
        source_demands={"up": source_demand},
        sink_supplies={"down": sink_supply},
    )


def _network_density_violations(
    result: Any,
    network: DAGNetworkCTM,
) -> int:
    violations = 0
    for link in network.links:
        density = result.link_densities[link.link_id]
        tolerance = 512.0 * np.finfo(np.float64).eps * max(1.0, link.fd.jam_density)
        violations += int(
            np.count_nonzero(
                (density < -tolerance) | (density > link.fd.jam_density + tolerance)
            )
        )
    return violations


def _small_network_mass_check() -> dict[str, Any]:
    links = (
        _network_link("source_a", None, "merge", length=1.0),
        _network_link("source_b", None, "merge", length=1.2),
        _network_link("trunk", "merge", "diverge", length=2.0),
        _network_link("sink_a", "diverge", None, length=1.6),
        _network_link("sink_b", "diverge", None, length=1.0),
    )
    merge = NetworkJunction(
        node_id="merge",
        node_type="priority_merge",
        incoming_links=("source_a", "source_b"),
        outgoing_links=("trunk",),
        priorities=(1.0, 2.0),
    )
    diverge = NetworkJunction(
        node_id="diverge",
        node_type="full_fifo_diverge",
        incoming_links=("trunk",),
        outgoing_links=("sink_a", "sink_b"),
        turning_ratios=(0.4, 0.6),
    )
    network = DAGNetworkCTM(
        links=links,
        junctions=(merge, diverge),
        dt=0.2,
        source_demands={"source_a": 0.12, "source_b": 0.18},
        sink_supplies={"sink_a": 0.11, "sink_b": 0.17},
    )
    initial = {
        "source_a": 0.10,
        "source_b": 0.12,
        "trunk": 0.16,
        "sink_a": 0.08,
        "sink_b": 0.09,
    }
    result = network.run(initial, steps=120)
    ledger = result.ledger
    expected_final = (
        ledger.initial_mass
        + ledger.cumulative_inflow_mass
        - ledger.cumulative_outflow_mass
        + ledger.cumulative_source_mass
    )
    closure_error = abs(ledger.final_mass - expected_final)
    step_residual = max(
        (abs(step.balance_residual) for step in ledger.steps),
        default=0.0,
    )
    node_residual = max(
        (
            abs(node.result.conservation_residual)
            for history in result.node_flow_history
            for node in history.values()
        ),
        default=0.0,
    )
    density_violations = _network_density_violations(result, network)
    tolerance = 1.0e-12
    criteria = {
        "whole_network_cumulative_ledger_closes": closure_error <= tolerance,
        "whole_network_relative_balance_meets_contract": (
            ledger.relative_balance_error <= tolerance
        ),
        "every_step_whole_network_ledger_closes": step_residual <= tolerance,
        "internal_node_transfers_are_conservative": node_residual <= tolerance,
        "only_external_boundaries_change_network_mass": (
            ledger.cumulative_source_mass == 0.0
        ),
        "nontrivial_external_inflow_is_accounted": ledger.cumulative_inflow_mass > 0.0,
        "nontrivial_external_outflow_is_accounted": ledger.cumulative_outflow_mass > 0.0,
        "all_link_density_domains_are_invariant": density_violations == 0,
        "both_supported_node_types_are_integrated": all(
            set(history) == {"merge", "diverge"}
            for history in result.node_flow_history
        ),
    }
    return {
        "requirement": "T1 multi-node small-DAG whole-network mass conservation",
        "contract_source": (
            "configs/physics/t1_small_network.yaml#numerical_contract."
            "whole_network_mass_ledger"
        ),
        "configuration": {
            "topology": "two_sources->priority_merge->trunk->full_fifo_diverge->two_sinks",
            "link_lengths": {
                link.link_id: link.length for link in network.links
            },
            "cells_per_link": 4,
            "dt": network.dt,
            "steps": 120,
            "source_demands": {"source_a": 0.12, "source_b": 0.18},
            "sink_supplies": {"sink_a": 0.11, "sink_b": 0.17},
            "merge_priorities": [1.0, 2.0],
            "diverge_turning_ratios": [0.4, 0.6],
        },
        "thresholds": {
            "absolute_and_relative_mass_error_max": tolerance,
            "hard_density_violations_max": 0,
        },
        "metrics": {
            "initial_mass": ledger.initial_mass,
            "final_mass": ledger.final_mass,
            "ledger_expected_final_mass": expected_final,
            "absolute_ledger_closure_error": closure_error,
            "relative_balance_error": ledger.relative_balance_error,
            "max_step_abs_balance_residual": step_residual,
            "max_node_abs_conservation_residual": node_residual,
            "cumulative_inflow_mass": ledger.cumulative_inflow_mass,
            "cumulative_outflow_mass": ledger.cumulative_outflow_mass,
            "cumulative_source_mass": ledger.cumulative_source_mass,
            "hard_density_violations": density_violations,
        },
        "criterion_results": criteria,
    }


def _finite_storage_spillback_check() -> dict[str, Any]:
    network = _one_to_one_network(source_demand=0.30, sink_supply=0.0)
    initial_density = 0.05
    result = network.run(
        {"up": np.full(4, initial_density), "down": np.full(4, initial_density)},
        steps=80,
    )
    junction_flows = np.asarray(
        [
            history["junction"].result.incoming_flows[0]
            for history in result.node_flow_history
        ],
        dtype=np.float64,
    )
    receiving_supplies = np.asarray(
        [
            history["junction"].raw_outgoing_supplies[0]
            for history in result.node_flow_history
        ],
        dtype=np.float64,
    )
    fd = _fd()
    downstream_entrance_final = float(result.link_densities["down"][-1, 0])
    upstream_source_cell_final = float(result.link_densities["up"][-1, 0])
    closure_error = abs(
        result.ledger.final_mass
        - result.ledger.initial_mass
        - result.ledger.cumulative_inflow_mass
        + result.ledger.cumulative_outflow_mass
    )
    density_violations = _network_density_violations(result, network)
    tolerance = 1.0e-12
    criteria = {
        "closed_sink_has_zero_external_outflow": bool(
            np.all(result.sink_outflows["down"] == 0.0)
        ),
        "downstream_entrance_becomes_congested": (
            downstream_entrance_final > fd.critical_density
        ),
        "receiving_supply_falls_as_storage_fills": (
            receiving_supplies[-1] < receiving_supplies[0]
        ),
        "junction_flow_is_restricted_by_downstream_storage": (
            junction_flows[-1] < junction_flows[0]
        ),
        "queue_reaches_upstream_source_cell": (
            upstream_source_cell_final > initial_density
        ),
        "finite_storage_densities_remain_bounded": density_violations == 0,
        "spillback_run_whole_network_ledger_closes": closure_error <= tolerance,
        "spillback_is_not_encoded_as_a_mass_source": (
            result.ledger.cumulative_source_mass == 0.0
        ),
    }
    return {
        "requirement": "T1 finite-storage spillback through downstream receiving supply",
        "contract_source": (
            "configs/physics/t1_small_network.yaml#scope.links.spillback_mechanism"
        ),
        "configuration": {
            "topology": "external_source->one_to_one->closed_external_sink",
            "cells_per_link": 4,
            "dt": network.dt,
            "steps": 80,
            "initial_density": initial_density,
            "source_demand": 0.30,
            "sink_supply": 0.0,
        },
        "thresholds": {
            "absolute_mass_error_max": tolerance,
            "hard_density_violations_max": 0,
        },
        "metrics": {
            "critical_density": fd.critical_density,
            "downstream_entrance_density_final": downstream_entrance_final,
            "upstream_source_cell_density_final": upstream_source_cell_final,
            "junction_flow_initial": float(junction_flows[0]),
            "junction_flow_final": float(junction_flows[-1]),
            "receiving_supply_initial": float(receiving_supplies[0]),
            "receiving_supply_final": float(receiving_supplies[-1]),
            "absolute_ledger_closure_error": closure_error,
            "relative_balance_error": result.ledger.relative_balance_error,
            "cumulative_inflow_mass": result.ledger.cumulative_inflow_mass,
            "cumulative_outflow_mass": result.ledger.cumulative_outflow_mass,
            "hard_density_violations": density_violations,
        },
        "criterion_results": criteria,
    }


def _time_varying_movement_capacity_check() -> dict[str, Any]:
    def signal_factor(time: float) -> float:
        if time < 0.4:
            return 0.0
        if time < 0.8:
            return 0.5
        return 1.0

    network = _one_to_one_network(factor=signal_factor)
    state = {"up": np.full(4, 0.60), "down": np.full(4, 0.10)}
    sample_specification = (
        ("closed", 0.20, 0.0),
        ("half_capacity", 0.60, 0.5),
        ("recovered", 1.00, 1.0),
    )
    samples: dict[str, dict[str, float]] = {}
    capacity = _fd().capacity
    for label, time, expected_factor in sample_specification:
        node = network.compute_flows(state, time=time).node_flows["junction"]
        samples[label] = {
            "time": time,
            "expected_factor": expected_factor,
            "observed_factor": float(node.movement_capacity_factors[0]),
            "flow": float(node.result.incoming_flows[0]),
            "capacity_limit": expected_factor * capacity,
        }

    result = network.run(state, steps=6)
    runtime_factors = np.asarray(
        [
            history["junction"].movement_capacity_factors[0]
            for history in result.node_flow_history
        ],
        dtype=np.float64,
    )
    runtime_flows = np.asarray(
        [
            history["junction"].result.incoming_flows[0]
            for history in result.node_flow_history
        ],
        dtype=np.float64,
    )
    expected_runtime_factors = np.asarray([0.0, 0.0, 0.5, 0.5, 1.0, 1.0])
    tolerance = 1.0e-12
    hard_capacity_violations = int(
        np.count_nonzero(runtime_flows > runtime_factors * capacity + tolerance)
    )
    max_node_residual = max(
        abs(history["junction"].result.conservation_residual)
        for history in result.node_flow_history
    )
    criteria = {
        "movement_factor_is_evaluated_on_each_time_step": bool(
            np.array_equal(runtime_factors, expected_runtime_factors)
        ),
        "shutdown_has_exactly_zero_movement_flow": samples["closed"]["flow"] == 0.0,
        "half_capacity_phase_enforces_half_nominal_capacity": bool(
            np.isclose(
                samples["half_capacity"]["flow"],
                0.5 * capacity,
                rtol=0.0,
                atol=tolerance,
            )
        ),
        "recovery_restores_nominal_capacity": bool(
            np.isclose(
                samples["recovered"]["flow"],
                capacity,
                rtol=0.0,
                atol=tolerance,
            )
        ),
        "runtime_movement_capacity_is_never_exceeded": hard_capacity_violations == 0,
        "time_varying_node_flow_is_conservative": max_node_residual <= tolerance,
        "time_varying_run_whole_network_ledger_closes": (
            result.ledger.relative_balance_error <= tolerance
        ),
        "time_varying_run_density_domain_is_invariant": (
            _network_density_violations(result, network) == 0
        ),
    }
    return {
        "requirement": "T1 deterministic time-varying movement-capacity-factor constraint",
        "contract_source": (
            "configs/physics/t1_small_network.yaml#movement_capacity"
        ),
        "configuration": {
            "movement_factor_schedule": [
                {"start": 0.0, "end": 0.4, "factor": 0.0},
                {"start": 0.4, "end": 0.8, "factor": 0.5},
                {"start": 0.8, "end": None, "factor": 1.0},
            ],
            "dt": network.dt,
            "steps": 6,
            "nominal_capacity": capacity,
        },
        "thresholds": {
            "movement_capacity_tolerance": tolerance,
            "mass_tolerance": tolerance,
            "hard_capacity_violations_max": 0,
        },
        "metrics": {
            "phase_samples": samples,
            "runtime_factors": runtime_factors.tolist(),
            "runtime_flows": runtime_flows.tolist(),
            "hard_capacity_violations": hard_capacity_violations,
            "max_node_abs_conservation_residual": max_node_residual,
            "relative_balance_error": result.ledger.relative_balance_error,
            "hard_density_violations": _network_density_violations(result, network),
        },
        "criterion_results": criteria,
    }


def _execute_check(
    check_id: str,
    builder: Callable[[], dict[str, Any]],
    *,
    required: bool = True,
) -> dict[str, Any]:
    try:
        payload = builder()
        criterion_results = {
            name: bool(value) for name, value in payload["criterion_results"].items()
        }
        payload["criterion_results"] = criterion_results
        status = "PASS" if all(criterion_results.values()) else "FAIL"
        failed_criteria = [name for name, value in criterion_results.items() if not value]
        return {
            "check_id": check_id,
            "required_for_implemented_scope": required,
            "status": status,
            "failed_criteria": failed_criteria,
            **payload,
        }
    except Exception as exc:  # pragma: no cover - exercised only by unexpected defects
        return {
            "check_id": check_id,
            "required_for_implemented_scope": required,
            "status": "ERROR",
            "requirement": check_id,
            "error_type": type(exc).__name__,
            "error_message": str(exc),
        }


def _general_mxn_full_fifo_check() -> dict[str, Any]:
    published_demands = np.array([500.0, 2000.0, 800.0, 1700.0])
    published_ratios = np.array(
        [
            [0.0, 0.1, 0.3, 0.6],
            [0.05, 0.0, 0.15, 0.8],
            [0.125, 0.125, 0.0, 0.75],
            [1.0 / 17.0, 8.0 / 17.0, 8.0 / 17.0, 0.0],
        ]
    )
    published_priorities = np.array([1000.0, 2000.0, 1000.0, 2000.0])
    published_supplies = np.array([1000.0, 2000.0, 1000.0, 2000.0])
    published_table = np.array(
        [
            [0.0, 50.0, 150.0, 300.0],
            [68.5, 0.0, 205.5, 1096.0],
            [100.0, 100.0, 0.0, 600.0],
            [80.6, 644.5, 644.5, 0.0],
        ]
    )
    published_rounding_tolerances = np.array(
        [
            [1.0e-12, 0.5, 0.5, 0.5],
            [0.05, 1.0e-12, 0.05, 0.5],
            [0.5, 0.5, 1.0e-12, 0.5],
            [0.05, 0.05, 0.05, 1.0e-12],
        ]
    )
    standalone = general_full_fifo_junction(
        incoming_demands=published_demands,
        turning_ratios=published_ratios,
        priorities=published_priorities,
        outgoing_supplies=published_supplies,
    )
    published_deviation = np.abs(standalone.movement_flows - published_table)
    maximum_published_deviation = float(np.max(published_deviation))
    maximum_rounding_interval_fraction = float(
        np.max(published_deviation / published_rounding_tolerances)
    )

    unequal_priority = general_full_fifo_junction(
        incoming_demands=[100.0, 100.0],
        turning_ratios=[[0.5, 0.5], [0.25, 0.75]],
        priorities=[1.0, 3.0],
        outgoing_supplies=[30.0, 60.0],
    )
    expected_unequal_priority = np.array(
        [[120.0 / 11.0, 120.0 / 11.0], [180.0 / 11.0, 540.0 / 11.0]]
    )
    zero_time_isolation = general_full_fifo_junction(
        incoming_demands=[1.0, 1.0e-14],
        turning_ratios=[[1.0, 0.0], [0.0, 1.0]],
        priorities=[1.0, 1.0],
        outgoing_supplies=[0.0, 1.0],
    )
    tiny_turning = general_full_fifo_junction(
        incoming_demands=[0.1, 100.0],
        turning_ratios=[[1.0, 0.0], [1.0 - 1.0e-16, 1.0e-16]],
        priorities=[1.0, 1.0],
        outgoing_supplies=[1.0e6, 1.0e-14],
    )
    inactive_extreme_priority = general_full_fifo_junction(
        incoming_demands=[0.0, 1.0e20],
        turning_ratios=[[1.0], [1.0]],
        priorities=[1.0e300, 1.0],
        outgoing_supplies=[1.0e20],
    )

    links = (
        _network_link("in_a", None, "general"),
        _network_link("in_b", None, "general"),
        _network_link("out_a", "general", None),
        _network_link("out_b", "general", None),
    )
    junction = NetworkJunction(
        node_id="general",
        node_type="general_full_fifo",
        incoming_links=("in_a", "in_b"),
        outgoing_links=("out_a", "out_b"),
        turning_ratios=((0.8, 0.2), (0.2, 0.8)),
        priorities=(1.0, 1.0),
    )
    network = DAGNetworkCTM(
        links=links,
        junctions=(junction,),
        dt=0.2,
        source_demands={"in_a": 0.12, "in_b": 0.18},
        sink_supplies={"out_a": 0.11, "out_b": 0.17},
    )
    initial = {
        "in_a": np.full(4, 0.6),
        "in_b": np.full(4, 0.6),
        "out_a": np.full(4, 0.8),
        "out_b": np.full(4, 0.1),
    }
    first = network.compute_flows(initial).node_flows["general"].result
    expected_integrated_movement = np.array([[0.08, 0.02], [0.02, 0.08]])
    network_result = network.run(initial, steps=30)
    ledger = network_result.ledger
    expected_final_mass = (
        ledger.initial_mass
        + ledger.cumulative_inflow_mass
        - ledger.cumulative_outflow_mass
        + ledger.cumulative_source_mass
    )
    closure_error = abs(ledger.final_mass - expected_final_mass)
    step_residual = max(
        (abs(step.balance_residual) for step in ledger.steps),
        default=0.0,
    )
    node_residual = max(
        abs(history["general"].result.conservation_residual)
        for history in network_result.node_flow_history
    )
    density_violations = _network_density_violations(network_result, network)
    numerical_tolerance = 2.0e-12
    expected_first_source_flows = {"in_a": 0.12, "in_b": 0.18}
    expected_first_sink_flows = {"out_a": 0.11, "out_b": 0.10}
    observed_first_source_flows = {
        link_id: float(values[0])
        for link_id, values in network_result.source_inflows.items()
    }
    observed_first_sink_flows = {
        link_id: float(values[0])
        for link_id, values in network_result.sink_outflows.items()
    }
    expected_first_mass_delta = network.dt * (
        sum(expected_first_source_flows.values())
        - sum(expected_first_sink_flows.values())
    )
    observed_first_mass_delta = ledger.steps[0].mass_after - ledger.steps[0].mass_before
    history_inflow_mass = network.dt * sum(
        float(np.sum(values, dtype=np.float64)) for values in network_result.source_inflows.values()
    )
    history_outflow_mass = network.dt * sum(
        float(np.sum(values, dtype=np.float64)) for values in network_result.sink_outflows.values()
    )
    criteria = {
        "published_four_by_four_table_reproduced_within_rounding": bool(
            np.all(published_deviation <= published_rounding_tolerances)
        ),
        "published_case_conserves_total_node_flow": (
            abs(standalone.conservation_residual) <= 1.0e-9
        ),
        "published_case_respects_input_demands": bool(
            np.all(standalone.incoming_flows <= published_demands + 1.0e-9)
        ),
        "published_case_respects_output_supplies": bool(
            np.all(standalone.outgoing_flows <= published_supplies + 1.0e-9)
        ),
        "published_case_preserves_fixed_turning_fractions": bool(
            np.allclose(
                standalone.movement_flows,
                standalone.incoming_flows[:, None] * published_ratios,
                rtol=1.0e-13,
                atol=1.0e-10,
            )
        ),
        "unequal_priority_multioutput_analytic_case_matches": bool(
            np.allclose(
                unequal_priority.movement_flows,
                expected_unequal_priority,
                rtol=0.0,
                atol=1.0e-12,
            )
        ),
        "zero_time_event_preserves_unrelated_tiny_demand": bool(
            np.allclose(
                zero_time_isolation.incoming_flows,
                [0.0, 1.0e-14],
                rtol=1.0e-13,
                atol=0.0,
            )
        ),
        "tiny_turning_fraction_reaches_its_true_event": bool(
            np.allclose(tiny_turning.incoming_flows, [0.1, 100.0], rtol=1.0e-13)
        ),
        "inactive_extreme_priority_does_not_rescale_active_problem": bool(
            np.allclose(
                inactive_extreme_priority.incoming_flows,
                [0.0, 1.0e20],
            )
        ),
        "general_node_is_integrated_into_network_solver": bool(
            np.allclose(
                first.movement_flows,
                expected_integrated_movement,
                rtol=0.0,
                atol=numerical_tolerance,
            )
        ),
        "analytical_first_source_boundary_flows_match": all(
            np.isclose(
                observed_first_source_flows[link_id], expected, rtol=0.0, atol=1.0e-12
            )
            for link_id, expected in expected_first_source_flows.items()
        ),
        "analytical_first_sink_boundary_flows_match": all(
            np.isclose(
                observed_first_sink_flows[link_id], expected, rtol=0.0, atol=1.0e-12
            )
            for link_id, expected in expected_first_sink_flows.items()
        ),
        "analytical_first_step_mass_delta_matches": (
            abs(observed_first_mass_delta - expected_first_mass_delta)
            <= numerical_tolerance
        ),
        "boundary_flow_histories_reconcile_to_ledger": (
            abs(history_inflow_mass - ledger.cumulative_inflow_mass) <= numerical_tolerance
            and abs(history_outflow_mass - ledger.cumulative_outflow_mass)
            <= numerical_tolerance
        ),
        "general_network_cumulative_mass_ledger_closes": (
            closure_error <= numerical_tolerance
        ),
        "general_network_stepwise_mass_ledger_closes": (
            step_residual <= numerical_tolerance
        ),
        "general_network_internal_node_flow_is_conservative": (
            node_residual <= numerical_tolerance
        ),
        "general_network_density_domain_is_invariant": density_violations == 0,
        "general_network_external_mass_is_fully_accounted": (
            ledger.cumulative_source_mass == 0.0
            and ledger.cumulative_inflow_mass > 0.0
            and ledger.cumulative_outflow_mass > 0.0
        ),
    }
    return {
        "requirement": (
            "T1 single-commodity fixed-turning positive-priority general MxN full-FIFO"
        ),
        "contract_source": (
            "configs/physics/t1_small_network.yaml#scope.implemented_nodes."
            "general_full_fifo"
        ),
        "implemented": True,
        "external_reference": {
            "citation": (
                "Wright et al. (2017), On node models for high-dimensional road "
                "networks, Transportation Research Part B 105, Example 1, Table 2"
            ),
            "doi": "10.1016/j.trb.2017.09.001",
            "published_reference_is_external": True,
            "independent_executable_reference_available": False,
            "note": (
                "The published rounded table is an external numerical reference; "
                "an independent executable implementation is still required."
            ),
        },
        "configuration": {
            "published_case_shape": [4, 4],
            "network_case_shape": [2, 2],
            "network_topology": "two_inputs->general_full_fifo->two_outputs",
            "network_dt": network.dt,
            "numerical_regression_cases": [
                "unequal_priority_multioutput",
                "zero_time_tiny_demand_isolation",
                "tiny_turning_fraction",
                "inactive_extreme_priority",
            ],
            "network_steps": 30,
        },
        "thresholds": {
            "published_table_cellwise_rounding_tolerances": (
                published_rounding_tolerances.tolist()
            ),
            "maximum_rounding_interval_fraction": 1.0,
            "standalone_conservation_tolerance": 1.0e-9,
            "network_numerical_tolerance": numerical_tolerance,
            "hard_density_violations_max": 0,
        },
        "metrics": {
            "published_movement_flows": standalone.movement_flows.tolist(),
            "published_reference_table": published_table.tolist(),
            "maximum_published_table_abs_deviation": maximum_published_deviation,
            "published_outgoing_flows": standalone.outgoing_flows.tolist(),
            "published_conservation_residual": standalone.conservation_residual,
            "maximum_rounding_interval_fraction": maximum_rounding_interval_fraction,
            "published_active_constraints": list(standalone.active_constraints),
            "unequal_priority_movement_flows": unequal_priority.movement_flows.tolist(),
            "expected_unequal_priority_movement_flows": (
                expected_unequal_priority.tolist()
            ),
            "zero_time_isolation_incoming_flows": (
                zero_time_isolation.incoming_flows.tolist()
            ),
            "tiny_turning_incoming_flows": tiny_turning.incoming_flows.tolist(),
            "inactive_extreme_priority_incoming_flows": (
                inactive_extreme_priority.incoming_flows.tolist()
            ),
            "published_iterations": standalone.iterations,
            "integrated_first_movement_flows": first.movement_flows.tolist(),
            "integrated_expected_movement_flows": (
                expected_integrated_movement.tolist()
            ),
            "expected_first_source_flows": expected_first_source_flows,
            "observed_first_source_flows": observed_first_source_flows,
            "expected_first_sink_flows": expected_first_sink_flows,
            "observed_first_sink_flows": observed_first_sink_flows,
            "expected_first_mass_delta": expected_first_mass_delta,
            "observed_first_mass_delta": observed_first_mass_delta,
            "history_inflow_mass": history_inflow_mass,
            "history_outflow_mass": history_outflow_mass,
            "absolute_ledger_closure_error": closure_error,
            "relative_balance_error": ledger.relative_balance_error,
            "ledger_expected_final_mass": expected_final_mass,
            "cumulative_inflow_mass": ledger.cumulative_inflow_mass,
            "cumulative_outflow_mass": ledger.cumulative_outflow_mass,
            "cumulative_source_mass": ledger.cumulative_source_mass,
            "max_step_abs_balance_residual": step_residual,
            "max_node_abs_conservation_residual": node_residual,
            "hard_density_violations": density_violations,
        },
        "criterion_results": criteria,
    }


def _blocked_phase_conflict_signals_record() -> dict[str, Any]:
    return {
        "check_id": "T1_MOVEMENT_PHASE_CONFLICT_SIGNALS",
        "required_for_implemented_scope": False,
        "status": "BLOCKED",
        "requirement": "T1 movement-level phase, conflict, and intergreen signal behavior",
        "contract_source": (
            "configs/physics/t1_small_network.yaml#scope.implemented_nodes."
            "general_full_fifo.movement_capacity_factors"
        ),
        "implemented": False,
        "reason": (
            "A scalar one-to-one capacity schedule does not encode movement conflicts, "
            "phase exclusivity, amber/all-red intervals, or controller safety logic."
        ),
        "gate_effect": "Do not claim full SPaT or phase-conflict signal coverage.",
        "unblock_requires": [
            "preregistered movement-conflict graph and phase state machine",
            "amber, all-red, lost-time, and transition semantics",
            "independent conflict-safety, conservation, and capacity tests",
        ],
    }


def _blocked_partial_fifo_record() -> dict[str, Any]:
    return {
        "check_id": "T1_PARTIAL_FIFO",
        "required_for_implemented_scope": False,
        "status": "BLOCKED",
        "requirement": "T1 partial-FIFO/lane-group junction behavior",
        "contract_source": "configs/physics/t1_junction.yaml#t1_scope.not_implemented.partial_fifo",
        "implemented": False,
        "reason": "Requires a preregistered lane-group and mutual-restriction model.",
        "gate_effect": "Do not claim partial-FIFO or lane-group T1 coverage.",
        "unblock_requires": [
            "preregistered lane-group representation",
            "preregistered mutual-restriction model",
            "independent tests for conservation, demand, supply, and restriction semantics",
        ],
    }


def build_verification_report(*, generated_at_utc: str | None = None) -> dict[str, Any]:
    """Build a JSON-serializable report for all implemented T0/T1 contracts."""

    generated_at = generated_at_utc or datetime.now(timezone.utc).isoformat().replace(
        "+00:00", "Z"
    )
    checks = [
        _execute_check("T0_CLOSED_BOUNDARY_MASS", _closed_boundary_check),
        _execute_check("T0_OPEN_BOUNDARY_LEDGER", _open_boundary_check),
        _execute_check("T0_RIEMANN_SHOCK_DIRECTION", _riemann_direction_check),
        _execute_check("T0_RIEMANN_GRID_CONVERGENCE", _riemann_convergence_check),
        _execute_check("T0_INCIDENT_INTERFACE", _incident_interface_check),
        _execute_check("T1_FULL_FIFO_DIVERGE", _full_fifo_diverge_check),
        _execute_check("T1_PRIORITY_MERGE", _priority_merge_check),
        _execute_check("T1_SMALL_NETWORK_MASS", _small_network_mass_check),
        _execute_check("T1_FINITE_STORAGE_SPILLBACK", _finite_storage_spillback_check),
        _execute_check(
            "T1_TIME_VARYING_MOVEMENT_CAPACITY", _time_varying_movement_capacity_check
        ),
        _execute_check("T1_GENERAL_MXN_FULL_FIFO", _general_mxn_full_fifo_check),
        _blocked_partial_fifo_record(),
        _blocked_phase_conflict_signals_record(),
    ]
    status_counts = {
        status: sum(check["status"] == status for check in checks)
        for status in ("PASS", "FAIL", "ERROR", "BLOCKED")
    }
    required = [check for check in checks if check["required_for_implemented_scope"]]
    implemented_scope_passed = all(check["status"] == "PASS" for check in required)
    if not implemented_scope_passed:
        verification_status = "FAILED"
    elif status_counts["BLOCKED"]:
        verification_status = "PASSED_WITH_BLOCKED_SCOPE"
    else:
        verification_status = "PASSED"
    summary = {
        "verification_status": verification_status,
        "implemented_scope_passed": implemented_scope_passed,
        "required_checks_total": len(required),
        "required_checks_passed": sum(check["status"] == "PASS" for check in required),
        "status_counts": status_counts,
        "exit_code": 0 if implemented_scope_passed else 1,
    }
    report = {
        "schema_version": REPORT_SCHEMA_VERSION,
        "report_id": "T0-T1-SOFTWARE-VERIFICATION-v3",
        "report_type": "SOFTWARE_VERIFICATION_ONLY",
        "runner_version": RUNNER_VERSION,
        "generated_at_utc": generated_at,
        "evidence_use": {
            "scientific_evidence": False,
            "paper_evidence": False,
            "causal_evidence": False,
            "field_validation": False,
            "statement": (
                "This report verifies deterministic software and numerical contracts only. "
                "It cannot by itself pass a research gate or support a publication claim."
            ),
        },
        "gate_mapping": {
            "candidate_gate": "G3",
            "gate_decision": "NOT_ASSESSED",
            "gp2_decision": "NOT_ASSESSED",
            "automatic_gate_transition_allowed": False,
            "reason": (
                "Software verification is necessary but insufficient for scientific gate G3 "
                "and cannot constitute a GP2 decision."
            ),
        },
        "provenance": {
            "repository_root": ".",
            "python_version": platform.python_version(),
            "platform": platform.platform(),
            "numpy_version": np.__version__,
            "floating_dtype": "float64",
            "deterministic": True,
            "random_seed": None,
            "git": _git_provenance(),
            "source_sha256": _source_hashes(),
        },
        "coverage": {
            "t0": [
                "closed_boundary_mass_conservation",
                "open_boundary_mass_ledger",
                "riemann_shock_direction",
                "riemann_grid_convergence",
                "localized_incident_interface",
            ],
            "t1_implemented": [
                "full_fifo_diverge",
                "priority_merge",
                "small_dag_whole_network_mass_conservation",
                "finite_storage_spillback",
                "deterministic_time_varying_movement_capacity_factor",
                "single_commodity_fixed_turning_positive_priority_general_mxn_full_fifo",
            ],
            "t1_not_implemented": {
                "partial_fifo": {
                    "status": "BLOCKED",
                    "claim_allowed": False,
                },
                "movement_phase_conflict_signals": {
                    "status": "BLOCKED",
                    "claim_allowed": False,
                }
            },
        },
        "checks": checks,
        "summary": summary,
    }
    # Refuse to produce non-standard JSON (NaN or infinities) even in memory.
    json.dumps(report, allow_nan=False)
    return report


def write_report(report: dict[str, Any], destination: Path) -> None:
    destination = destination.resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.name}.{os.getpid()}.tmp")
    try:
        serialized = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
        with temporary.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(serialized)
            handle.flush()
            # Persist file contents before the atomic replacement.  Directory
            # fsync is not portable to the supported Windows runtime.
            os.fsync(handle.fileno())
        os.replace(temporary, destination)
    finally:
        if temporary.exists():
            temporary.unlink()


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run deterministic T0/T1 software checks and emit JSON."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="JSON report path, or '-' to write the complete report to stdout.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    report = build_verification_report()
    exit_code = int(report["summary"]["exit_code"])
    if str(args.output) == "-":
        print(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False))
    else:
        write_report(report, args.output)
        print(
            json.dumps(
                {
                    "output": str(args.output.resolve()),
                    "verification_status": report["summary"]["verification_status"],
                    "implemented_scope_passed": report["summary"][
                        "implemented_scope_passed"
                    ],
                    "status_counts": report["summary"]["status_counts"],
                    "gate_decision": report["gate_mapping"]["gate_decision"],
                    "exit_code": exit_code,
                },
                ensure_ascii=False,
                allow_nan=False,
            )
        )
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())

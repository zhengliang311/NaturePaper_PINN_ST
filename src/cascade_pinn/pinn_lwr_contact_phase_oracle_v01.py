"""Prospective contract and arithmetic for the contact-phase oracle.

The module derives states, grid timing, reachable phases and exact budgets.  It
contains no traffic-evolution loop; the Linux-only runner owns that operation.
"""

from __future__ import annotations

import json
import math
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram


SCHEMA_VERSION = "PINN-LWR-CONTACT-PHASE-ORACLE-v0.1"
EXPERIMENT_SCOPE = "HOMOGENEOUS_TRIANGULAR_LWR_CONTACT_PHASE_DIAGNOSTIC_ONLY"
REQUIRED_ACK = "ACK_LINUX_SERVER_ONLY_PINN_LWR_CONTACT_PHASE_ORACLE_V01"
SUPPORTED_PYTHON_MINIMUM = (3, 11)
SUPPORTED_PYTHON_MAXIMUM_EXCLUSIVE = (3, 14)
CONTACT_ORDER = ("CONGESTED_LEFT_CONTACT", "FREE_RIGHT_CONTACT")
CELL_WIDTHS_M = (50.0, 25.0, 12.5, 6.25, 3.125)
COARSEST_STEPS = tuple(range(1, 26))

CONTACT_RULES = {
    "CONGESTED_LEFT_CONTACT": (
        "CONGESTED",
        "k_j_minus_0.5_times_Q_over_w",
        "k_j_minus_0.25_times_Q_over_w",
        "minus_w",
    ),
    "FREE_RIGHT_CONTACT": (
        "FREE",
        "0.5_times_Q_over_v",
        "0.25_times_Q_over_v",
        "plus_v",
    ),
}


class ContactPhaseContractError(ValueError):
    """The prospective contact-phase design is inconsistent."""


@dataclass(frozen=True, slots=True)
class ContactSpec:
    contact_id: str
    branch: str
    left_density: float
    right_density: float
    speed_mps: float


@dataclass(frozen=True, slots=True)
class ContactPhaseContract:
    document: dict[str, Any]
    fd: TriangularFundamentalDiagram
    contacts: tuple[ContactSpec, ...]
    left_boundary_m: float
    discontinuity_m: float
    right_boundary_m: float
    cell_widths_m: tuple[float, ...]
    maximum_cfl: float
    coarsest_step_indices: tuple[int, ...]


def _mapping(parent: dict[str, Any], key: str) -> dict[str, Any]:
    value = parent.get(key)
    if not isinstance(value, dict):
        raise ContactPhaseContractError(f"{key} must be an object")
    return value


def _exact(actual: object, expected: object, *, name: str) -> None:
    if actual != expected:
        raise ContactPhaseContractError(f"{name} must equal {expected!r}")


def _finite(value: object, *, name: str, positive: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ContactPhaseContractError(f"{name} must be numeric")
    result = float(value)
    if not math.isfinite(result) or (positive and result <= 0.0):
        raise ContactPhaseContractError(
            f"{name} must be finite" + (" and positive" if positive else "")
        )
    return result


def _close(actual: float, expected: float, *, name: str) -> None:
    if not math.isclose(actual, expected, rel_tol=1e-12, abs_tol=1e-15):
        raise ContactPhaseContractError(
            f"{name}={actual!r} is inconsistent with {expected!r}"
        )


def _load_contacts(
    document: dict[str, Any], fd: TriangularFundamentalDiagram
) -> tuple[ContactSpec, ...]:
    rows = document.get("contacts")
    if not isinstance(rows, list) or len(rows) != 2:
        raise ContactPhaseContractError("contacts must contain the two fixed contacts")
    identifiers = tuple(row.get("contact_id") for row in rows if isinstance(row, dict))
    _exact(identifiers, CONTACT_ORDER, name="contact order")
    contacts: list[ContactSpec] = []
    for row in rows:
        contact_id = row["contact_id"]
        actual_rules = (
            row.get("branch"),
            row.get("left_density_rule"),
            row.get("right_density_rule"),
            row.get("characteristic_speed_rule"),
        )
        _exact(actual_rules, CONTACT_RULES[contact_id], name=f"{contact_id} rules")
        if contact_id == "CONGESTED_LEFT_CONTACT":
            left = fd.jam_density - 0.5 * fd.capacity / fd.congestion_wave_speed
            right = fd.jam_density - 0.25 * fd.capacity / fd.congestion_wave_speed
            speed = -fd.congestion_wave_speed
            if not fd.critical_density < left < right < fd.jam_density:
                raise ContactPhaseContractError("congested contact left its linear branch")
        else:
            left = 0.5 * fd.capacity / fd.free_flow_speed
            right = 0.25 * fd.capacity / fd.free_flow_speed
            speed = fd.free_flow_speed
            if not 0.0 < right < left < fd.critical_density:
                raise ContactPhaseContractError("free contact left its linear branch")
        rankine_hugoniot = (float(fd.flux(right)) - float(fd.flux(left))) / (
            right - left
        )
        _close(rankine_hugoniot, speed, name=f"{contact_id} wave speed")
        contacts.append(ContactSpec(contact_id, row["branch"], left, right, speed))
    return tuple(contacts)


def load_contact_phase_contract(path: str | Path) -> ContactPhaseContract:
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        raise ContactPhaseContractError("configuration root must be an object")
    _exact(document.get("schema_version"), SCHEMA_VERSION, name="schema_version")
    _exact(document.get("status"), "FIXED_BEFORE_FIRST_TRAFFIC_EVOLUTION", name="status")
    _exact(document.get("scope"), EXPERIMENT_SCOPE, name="scope")

    runtime = _mapping(document, "runtime_requirements")
    _exact(runtime.get("platform"), "Linux", name="runtime platform")
    _exact(
        tuple(runtime.get("python_minimum_inclusive", ())),
        SUPPORTED_PYTHON_MINIMUM,
        name="minimum Python",
    )
    _exact(
        tuple(runtime.get("python_maximum_exclusive", ())),
        SUPPORTED_PYTHON_MAXIMUM_EXCLUSIVE,
        name="maximum Python",
    )
    _exact(
        runtime.get("required_server_acknowledgement"),
        REQUIRED_ACK,
        name="server acknowledgement",
    )
    _exact(
        runtime.get("local_checks"),
        "CONFIGURATION_FORMULA_BUDGET_AND_MOCKED_NO_SOLVER_ONLY",
        name="local-check policy",
    )
    _exact(
        _mapping(document, "units"),
        {
            "distance": "m",
            "time": "s",
            "density": "vehicles_per_m_effective_cross_section",
            "flow": "vehicles_per_s_effective_cross_section",
            "mass": "vehicles",
        },
        name="physical units",
    )

    fd_row = _mapping(document, "fundamental_diagram")
    _exact(fd_row.get("type"), "triangular", name="fundamental-diagram type")
    fd = TriangularFundamentalDiagram(
        _finite(fd_row.get("free_flow_speed_mps"), name="free-flow speed", positive=True),
        _finite(fd_row.get("congestion_wave_speed_mps"), name="wave speed", positive=True),
        _finite(fd_row.get("jam_density_vehicles_per_m"), name="jam density", positive=True),
    )
    _close(
        _finite(
            fd_row.get("derived_critical_density_vehicles_per_m"),
            name="derived critical density",
            positive=True,
        ),
        fd.critical_density,
        name="critical density",
    )
    _close(
        _finite(
            fd_row.get("derived_capacity_vehicles_per_s"),
            name="derived capacity",
            positive=True,
        ),
        fd.capacity,
        name="capacity",
    )

    domain = _mapping(document, "road_domain")
    left_boundary = _finite(domain.get("left_boundary_m"), name="left boundary")
    discontinuity = _finite(
        domain.get("initial_discontinuity_m"), name="initial discontinuity"
    )
    right_boundary = _finite(domain.get("right_boundary_m"), name="right boundary")
    _exact(
        (left_boundary, discontinuity, right_boundary),
        (-2000.0, 0.0, 2000.0),
        name="road domain",
    )
    _exact(
        domain.get("boundary_condition"),
        "FIXED_INITIAL_RIEMANN_RESERVOIRS",
        name="boundary condition",
    )

    solver = _mapping(document, "finite_volume_reference")
    _exact(solver.get("solver"), "FIRST_ORDER_GODUNOV_DEMAND_SUPPLY", name="solver")
    _exact(
        solver.get("closed_form_discrete_oracle"),
        "LINEAR_UPWIND_BINOMIAL_CONVOLUTION",
        name="discrete oracle",
    )
    _exact(
        solver.get("continuum_oracle"),
        "EXACT_TRANSLATED_STEP_CELL_AVERAGES",
        name="continuum oracle",
    )
    widths_raw = solver.get("cell_widths_m")
    if not isinstance(widths_raw, list):
        raise ContactPhaseContractError("cell_widths_m must be an array")
    widths = tuple(
        _finite(value, name=f"cell_widths_m[{index}]", positive=True)
        for index, value in enumerate(widths_raw)
    )
    _exact(widths, CELL_WIDTHS_M, name="cell widths")
    maximum_cfl = _finite(
        solver.get("maximum_characteristic_cfl"), name="maximum CFL", positive=True
    )
    _exact(maximum_cfl, 0.8, name="maximum CFL")
    _exact(
        solver.get("time_step_rule"),
        "maximum_cfl_times_dx_over_free_flow_speed",
        name="time-step rule",
    )
    _exact(
        solver.get("same_characteristic_cfl_on_every_grid"),
        True,
        name="same-CFL policy",
    )

    phase = _mapping(document, "phase_observations")
    raw_steps = phase.get("coarsest_grid_step_indices")
    if not isinstance(raw_steps, list):
        raise ContactPhaseContractError("coarsest step indices must be an array")
    if any(isinstance(value, bool) or not isinstance(value, int) for value in raw_steps):
        raise ContactPhaseContractError("coarsest step indices must be integers")
    coarsest_steps = tuple(raw_steps)
    _exact(coarsest_steps, COARSEST_STEPS, name="coarsest step indices")
    for key, expected in {
        "common_physical_time_rule": (
            "coarsest_step_index_times_coarsest_grid_dt"
        ),
        "phase_definition": (
            "fractional_part_of_absolute_wave_displacement_over_dx"
        ),
        "complete_reachable_phase_cycle_required": True,
        "expected_unique_phase_count": {
            "CONGESTED_LEFT_CONTACT": 25,
            "FREE_RIGHT_CONTACT": 5,
        },
        "expected_repetitions_per_phase": {
            "CONGESTED_LEFT_CONTACT": 1,
            "FREE_RIGHT_CONTACT": 5,
        },
    }.items():
        _exact(phase.get(key), expected, name=f"phase_observations.{key}")

    contacts = _load_contacts(document, fd)
    contract = ContactPhaseContract(
        document=document,
        fd=fd,
        contacts=contacts,
        left_boundary_m=left_boundary,
        discontinuity_m=discontinuity,
        right_boundary_m=right_boundary,
        cell_widths_m=widths,
        maximum_cfl=maximum_cfl,
        coarsest_step_indices=coarsest_steps,
    )
    _validate_fixed_policies(document)
    planned = _mapping(document, "execution_budget")
    if derive_execution_budget(contract) != {key: int(value) for key, value in planned.items()}:
        raise ContactPhaseContractError("execution budget does not match the fixed design")
    return contract


def _validate_fixed_policies(document: dict[str, Any]) -> None:
    _exact(
        _mapping(document, "qualification_criteria"),
        {
            "technical_runs_required": 10,
            "density_domain_hard_violation_count_max": 0,
            "open_boundary_relative_mass_error_max": 1e-12,
            "godunov_binomial_maximum_absolute_density_difference_rule": (
                "4096_times_float64_epsilon_times_maximum_of_one_and_jam_density"
            ),
            "godunov_binomial_integrated_l1_difference_rule": (
                "pointwise_roundoff_tolerance_times_domain_length"
            ),
            "phase_cycle_must_match_declared_counts": True,
            "phase_mean_integrated_l1_must_strictly_decrease": True,
            "finest_four_cell_widths_m": [25.0, 12.5, 6.25, 3.125],
            "phase_mean_loglog_regression_slope_min": 0.45,
            "phase_mean_loglog_regression_slope_max": 0.55,
        },
        name="qualification criteria",
    )
    _exact(
        _mapping(document, "stopping_rules"),
        {
            "godunov_binomial_roundoff_mismatch": (
                "STOP_AS_NUMERICAL_IMPLEMENTATION_FAILURE"
            ),
            "phase_cycle_mismatch": "STOP_AS_DESIGN_IMPLEMENTATION_FAILURE",
            "phase_mean_or_regression_failure": (
                "RETAIN_NEGATIVE_DIAGNOSTIC_WITHOUT_ADAPTATION"
            ),
            "adaptive_grid_phase_set_or_tolerance_after_result": False,
        },
        name="stopping rules",
    )
    _exact(
        _mapping(document, "output_policy"),
        {
            "allowed_files": ["run-summary.json", "run.log"],
            "save_cell_trajectories": False,
            "save_checkpoints": False,
        },
        name="output policy",
    )
    _exact(
        _mapping(document, "claim_boundary"),
        {
            "pass_interpretation": (
                "DIAGNOSES_CONTACT_REPRESENTATION_AND_PHASE_SOURCE_OF_"
                "PRIOR_QUALIFICATION_FAILURE_ONLY"
            ),
            "retroactive_reclassification_of_prior_negative_result": False,
            "time_varying_interface_authorized": False,
            "pinn_execution_authorized": False,
            "publication_claim_authorized": False,
        },
        name="claim boundary",
    )


def grid_plan(contract: ContactPhaseContract, dx: float) -> dict[str, Any]:
    domain_length = contract.right_boundary_m - contract.left_boundary_m
    raw_cells = domain_length / dx
    cells = int(round(raw_cells))
    if not math.isclose(raw_cells, cells, rel_tol=0.0, abs_tol=1e-12) or cells % 2:
        raise ContactPhaseContractError("each grid must align x=0 with a cell face")
    dt = contract.maximum_cfl * dx / contract.fd.free_flow_speed
    coarsest_dt = (
        contract.maximum_cfl * contract.cell_widths_m[0] / contract.fd.free_flow_speed
    )
    refinement = contract.cell_widths_m[0] / dx
    refinement_integer = int(round(refinement))
    if not math.isclose(refinement, refinement_integer, rel_tol=0.0, abs_tol=1e-12):
        raise ContactPhaseContractError("grids must be nested refinements of 50 m")
    observation_steps = tuple(
        coarse_step * refinement_integer for coarse_step in contract.coarsest_step_indices
    )
    final_steps = observation_steps[-1]
    if final_steps * dx >= 0.5 * domain_length:
        raise ContactPhaseContractError("numerical stencil can reach an external boundary")
    return {
        "cell_width_m": dx,
        "cell_count": cells,
        "time_step_seconds": dt,
        "free_characteristic_cfl": contract.fd.free_flow_speed * dt / dx,
        "congested_characteristic_cfl": contract.fd.congestion_wave_speed * dt / dx,
        "refinement_from_50m": refinement_integer,
        "observation_steps": observation_steps,
        "solver_steps": final_steps,
        "final_time_seconds": final_steps * dt,
    }


def _phase(value: float) -> float:
    fraction = value - math.floor(value)
    if math.isclose(fraction, 0.0, rel_tol=0.0, abs_tol=1e-12) or math.isclose(
        fraction, 1.0, rel_tol=0.0, abs_tol=1e-12
    ):
        return 0.0
    return round(fraction, 12)


def observation_plan(
    contract: ContactPhaseContract, contact: ContactSpec, dx: float
) -> tuple[dict[str, float | int], ...]:
    plan = grid_plan(contract, dx)
    coarsest_dt = (
        contract.maximum_cfl * contract.cell_widths_m[0] / contract.fd.free_flow_speed
    )
    rows = tuple(
        {
            "coarsest_step_index": coarse_step,
            "solver_step": int(plan["refinement_from_50m"]) * coarse_step,
            "time_seconds": coarse_step * coarsest_dt,
            "subcell_phase": _phase(
                abs(contact.speed_mps) * coarse_step * coarsest_dt / dx
            ),
        }
        for coarse_step in contract.coarsest_step_indices
    )
    counts = Counter(float(row["subcell_phase"]) for row in rows)
    expected_unique = int(
        contract.document["phase_observations"]["expected_unique_phase_count"][
            contact.contact_id
        ]
    )
    expected_repetition = int(
        contract.document["phase_observations"]["expected_repetitions_per_phase"][
            contact.contact_id
        ]
    )
    if len(counts) != expected_unique or set(counts.values()) != {expected_repetition}:
        raise ContactPhaseContractError(
            f"{contact.contact_id} does not cover its complete reachable phase cycle"
        )
    return rows


def derive_execution_budget(contract: ContactPhaseContract) -> dict[str, int]:
    plans = [grid_plan(contract, dx) for dx in contract.cell_widths_m]
    contact_count = len(contract.contacts)
    observations_per_run = len(contract.coarsest_step_indices)
    cell_observations_per_contact = sum(
        int(plan["cell_count"]) * observations_per_run for plan in plans
    )
    return {
        "contact_count": contact_count,
        "run_count": contact_count * len(plans),
        "total_solver_steps": contact_count
        * sum(int(plan["solver_steps"]) for plan in plans),
        "finite_volume_cell_updates": contact_count
        * sum(
            int(plan["solver_steps"]) * int(plan["cell_count"])
            for plan in plans
        ),
        "observation_record_count": contact_count * len(plans) * observations_per_run,
        "closed_form_cell_evaluations": contact_count * cell_observations_per_contact,
        "continuum_cell_average_evaluations": contact_count
        * cell_observations_per_contact,
    }


__all__ = [
    "CELL_WIDTHS_M",
    "COARSEST_STEPS",
    "ContactPhaseContract",
    "ContactPhaseContractError",
    "ContactSpec",
    "REQUIRED_ACK",
    "SUPPORTED_PYTHON_MAXIMUM_EXCLUSIVE",
    "SUPPORTED_PYTHON_MINIMUM",
    "derive_execution_budget",
    "grid_plan",
    "load_contact_phase_contract",
    "observation_plan",
]

"""Fixed formulas for the discontinuous-flux traffic-interface qualification.

This module parses the prospective design, constructs the entropy-germ traces,
and derives its finite-volume budget.  It contains no traffic-evolution loop;
that loop is owned by the Linux-server runner.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram

SCHEMA_VERSION = "PINN-LWR-DISCONTINUOUS-FLUX-GERM-QUALIFICATION-v0.1"
EXPERIMENT_SCOPE = "PHYSICALLY_DIMENSIONED_FIXED_DISCONTINUOUS_FLUX_INTERFACE_QUALIFICATION"
REQUIRED_ACK = "ACK_LINUX_SERVER_ONLY_PINN_LWR_DISCONTINUOUS_FLUX_GERM_V01"

CLASS_ORDER = (
    "DEMAND_LIMITED_FF_STEADY",
    "INTERFACE_CAPACITY_LIMITED_FF",
    "RECEIVING_SUPPLY_LIMITED_FC",
    "INTERFACE_CAPACITY_LIMITED_CF",
    "RECEIVING_SUPPLY_LIMITED_CC",
)

CLASS_RULES = {
    "DEMAND_LIMITED_FF_STEADY": (
        "0.5_times_Q_R_over_v",
        "0.5_times_Q_R_over_v",
        "0.5_times_Q_R",
    ),
    "INTERFACE_CAPACITY_LIMITED_FF": (
        "0.9_times_Q_over_v",
        "0.5_times_Q_R_over_v",
        "Q_R",
    ),
    "RECEIVING_SUPPLY_LIMITED_FC": (
        "0.9_times_Q_over_v",
        "k_j_R_minus_0.5_times_Q_R_over_w",
        "0.5_times_Q_R",
    ),
    "INTERFACE_CAPACITY_LIMITED_CF": (
        "k_j_minus_0.5_times_Q_over_w",
        "0.5_times_Q_R_over_v",
        "Q_R",
    ),
    "RECEIVING_SUPPLY_LIMITED_CC": (
        "k_j_minus_0.5_times_Q_over_w",
        "k_j_R_minus_0.5_times_Q_R_over_w",
        "0.5_times_Q_R",
    ),
}


class GermQualificationContractError(ValueError):
    """The result-blind interface qualification design is inconsistent."""


@dataclass(frozen=True, slots=True)
class InterfaceScenario:
    scenario_id: str
    class_id: str
    alpha: float
    left_density: float
    right_density: float
    expected_flux: float
    left_fd: TriangularFundamentalDiagram
    right_fd: TriangularFundamentalDiagram


@dataclass(frozen=True, slots=True)
class Wave:
    kind: str
    left_density: float
    right_density: float
    minimum_speed_mps: float | None
    maximum_speed_mps: float | None

    @property
    def is_none(self) -> bool:
        return self.kind == "NONE"


@dataclass(frozen=True, slots=True)
class InterfaceGerm:
    flux: float
    left_trace: float
    right_trace: float
    left_wave: Wave
    right_wave: Wave
    left_candidate_count: int
    right_candidate_count: int


@dataclass(frozen=True, slots=True)
class GermQualificationContract:
    document: dict[str, Any]
    upstream_fd: TriangularFundamentalDiagram
    scenarios: tuple[InterfaceScenario, ...]
    left_boundary_m: float
    interface_m: float
    right_boundary_m: float
    cell_widths_m: tuple[float, ...]
    evaluation_times_seconds: tuple[float, ...]
    final_time_seconds: float
    maximum_cfl: float
    uniqueness_tolerance: float


def _mapping(parent: dict[str, Any], key: str) -> dict[str, Any]:
    value = parent.get(key)
    if not isinstance(value, dict):
        raise GermQualificationContractError(f"{key} must be an object")
    return value


def _finite(value: object, *, name: str, positive: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise GermQualificationContractError(f"{name} must be numeric")
    result = float(value)
    if not math.isfinite(result) or (positive and result <= 0.0):
        raise GermQualificationContractError(
            f"{name} must be finite" + (" and positive" if positive else "")
        )
    return result


def _exact(actual: object, expected: object, *, name: str) -> None:
    if actual != expected:
        raise GermQualificationContractError(f"{name} must equal {expected!r}")


def _close(actual: float, expected: float, *, name: str) -> None:
    if not math.isclose(actual, expected, rel_tol=1e-12, abs_tol=1e-15):
        raise GermQualificationContractError(
            f"{name}={actual!r} is inconsistent with derived value {expected!r}"
        )


def _scenario_values(
    class_id: str,
    *,
    alpha: float,
    fd: TriangularFundamentalDiagram,
) -> tuple[float, float, float]:
    q = fd.capacity
    q_right = alpha * q
    jam_right = alpha * fd.jam_density
    if class_id == "DEMAND_LIMITED_FF_STEADY":
        return 0.5 * q_right / fd.free_flow_speed, 0.5 * q_right / fd.free_flow_speed, 0.5 * q_right
    if class_id == "INTERFACE_CAPACITY_LIMITED_FF":
        return 0.9 * q / fd.free_flow_speed, 0.5 * q_right / fd.free_flow_speed, q_right
    if class_id == "RECEIVING_SUPPLY_LIMITED_FC":
        return (
            0.9 * q / fd.free_flow_speed,
            jam_right - 0.5 * q_right / fd.congestion_wave_speed,
            0.5 * q_right,
        )
    if class_id == "INTERFACE_CAPACITY_LIMITED_CF":
        return (
            fd.jam_density - 0.5 * q / fd.congestion_wave_speed,
            0.5 * q_right / fd.free_flow_speed,
            q_right,
        )
    if class_id == "RECEIVING_SUPPLY_LIMITED_CC":
        return (
            fd.jam_density - 0.5 * q / fd.congestion_wave_speed,
            jam_right - 0.5 * q_right / fd.congestion_wave_speed,
            0.5 * q_right,
        )
    raise GermQualificationContractError(f"unsupported state class {class_id!r}")


def _load_scenarios(
    document: dict[str, Any],
    *,
    upstream_fd: TriangularFundamentalDiagram,
) -> tuple[InterfaceScenario, ...]:
    scaling = _mapping(document, "downstream_incident_scaling")
    alpha_raw = scaling.get("remaining_capacity_fractions")
    if not isinstance(alpha_raw, list):
        raise GermQualificationContractError("remaining_capacity_fractions must be an array")
    alphas = tuple(
        _finite(value, name=f"remaining_capacity_fractions[{index}]", positive=True)
        for index, value in enumerate(alpha_raw)
    )
    _exact(alphas, (0.25, 0.5, 0.75), name="remaining capacity fractions")
    for key, expected in {
        "critical_density_rule": "alpha_times_upstream_critical_density",
        "jam_density_rule": "alpha_times_upstream_jam_density",
        "capacity_rule": "alpha_times_upstream_capacity",
        "free_flow_speed_rule": "unchanged",
        "congestion_wave_speed_rule": "unchanged",
    }.items():
        _exact(scaling.get(key), expected, name=f"downstream_incident_scaling.{key}")

    rows = document.get("state_classes")
    if not isinstance(rows, list) or len(rows) != len(CLASS_ORDER):
        raise GermQualificationContractError("state_classes must contain the five fixed classes")
    class_ids = tuple(row.get("class_id") for row in rows if isinstance(row, dict))
    _exact(class_ids, CLASS_ORDER, name="state-class order")
    for row in rows:
        class_id = row["class_id"]
        expected_rules = CLASS_RULES[class_id]
        actual_rules = (
            row.get("left_density_rule"),
            row.get("right_density_rule"),
            row.get("expected_flux_rule"),
        )
        _exact(actual_rules, expected_rules, name=f"{class_id} rules")

    scenarios: list[InterfaceScenario] = []
    for alpha in alphas:
        right_fd = TriangularFundamentalDiagram(
            upstream_fd.free_flow_speed,
            upstream_fd.congestion_wave_speed,
            alpha * upstream_fd.jam_density,
        )
        _close(
            right_fd.critical_density,
            alpha * upstream_fd.critical_density,
            name="scaled critical density",
        )
        _close(right_fd.capacity, alpha * upstream_fd.capacity, name="scaled capacity")
        for class_id in CLASS_ORDER:
            left, right, expected_flux = _scenario_values(class_id, alpha=alpha, fd=upstream_fd)
            scenario_id = (
                f"DFG-A{int(round(100 * alpha)):02d}-{CLASS_ORDER.index(class_id) + 1:02d}"
            )
            scenario = InterfaceScenario(
                scenario_id=scenario_id,
                class_id=class_id,
                alpha=alpha,
                left_density=left,
                right_density=right,
                expected_flux=expected_flux,
                left_fd=upstream_fd,
                right_fd=right_fd,
            )
            _validate_scenario_regime(scenario)
            scenarios.append(scenario)
    if len(scenarios) != 15 or len({row.scenario_id for row in scenarios}) != 15:
        raise GermQualificationContractError("the fixed design must expand to 15 scenarios")
    return tuple(scenarios)


def _validate_scenario_regime(scenario: InterfaceScenario) -> None:
    left_free = scenario.left_density < scenario.left_fd.critical_density
    right_free = scenario.right_density < scenario.right_fd.critical_density
    expected_branches = {
        "DEMAND_LIMITED_FF_STEADY": (True, True),
        "INTERFACE_CAPACITY_LIMITED_FF": (True, True),
        "RECEIVING_SUPPLY_LIMITED_FC": (True, False),
        "INTERFACE_CAPACITY_LIMITED_CF": (False, True),
        "RECEIVING_SUPPLY_LIMITED_CC": (False, False),
    }[scenario.class_id]
    if (left_free, right_free) != expected_branches:
        raise GermQualificationContractError(
            f"{scenario.scenario_id} is degenerate with respect to its named branches"
        )
    demand = float(scenario.left_fd.demand(scenario.left_density))
    supply = float(scenario.right_fd.supply(scenario.right_density))
    flux = min(demand, supply)
    _close(flux, scenario.expected_flux, name=f"{scenario.scenario_id} expected flux")
    if scenario.class_id == "DEMAND_LIMITED_FF_STEADY":
        if not demand < supply:
            raise GermQualificationContractError("steady class must be strictly demand limited")
    elif "INTERFACE_CAPACITY_LIMITED" in scenario.class_id:
        if not demand > supply or not math.isclose(supply, scenario.right_fd.capacity):
            raise GermQualificationContractError("interface-capacity class is not nondegenerate")
    elif not supply < demand:
        raise GermQualificationContractError(
            "receiving-supply class must be strictly supply limited"
        )


def load_germ_qualification_contract(path: str | Path) -> GermQualificationContract:
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        raise GermQualificationContractError("configuration root must be an object")
    _exact(document.get("schema_version"), SCHEMA_VERSION, name="schema_version")
    _exact(document.get("status"), "FIXED_BEFORE_FIRST_TRAFFIC_EVOLUTION", name="status")
    _exact(document.get("scope"), EXPERIMENT_SCOPE, name="scope")

    policy = _mapping(document, "execution_policy")
    _exact(policy.get("traffic_evolution"), "LINUX_SERVER_ONLY", name="traffic_evolution")
    _exact(
        policy.get("required_server_acknowledgement"), REQUIRED_ACK, name="server acknowledgement"
    )
    _exact(
        policy.get("local_checks"),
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

    fd_row = _mapping(document, "upstream_fundamental_diagram")
    _exact(fd_row.get("type"), "triangular", name="fundamental-diagram type")
    upstream_fd = TriangularFundamentalDiagram(
        _finite(fd_row.get("free_flow_speed_mps"), name="free_flow_speed_mps", positive=True),
        _finite(
            fd_row.get("congestion_wave_speed_mps"), name="congestion_wave_speed_mps", positive=True
        ),
        _finite(
            fd_row.get("jam_density_vehicles_per_m"),
            name="jam_density_vehicles_per_m",
            positive=True,
        ),
    )
    _close(
        float(fd_row.get("derived_critical_density_vehicles_per_m")),
        upstream_fd.critical_density,
        name="upstream critical density",
    )
    _close(
        float(fd_row.get("derived_capacity_vehicles_per_s")),
        upstream_fd.capacity,
        name="upstream capacity",
    )

    domain = _mapping(document, "road_domain")
    left_boundary = _finite(domain.get("left_boundary_m"), name="left_boundary_m")
    interface = _finite(domain.get("fixed_interface_m"), name="fixed_interface_m")
    right_boundary = _finite(domain.get("right_boundary_m"), name="right_boundary_m")
    if (left_boundary, interface, right_boundary) != (-1000.0, 0.0, 1000.0):
        raise GermQualificationContractError("the fixed road domain must be [-1000, 1000] m")
    _exact(
        domain.get("initial_condition"),
        "RIEMANN_STATE_CONSTANT_ON_EACH_SIDE",
        name="initial condition",
    )
    _exact(
        domain.get("boundary_condition"),
        "FIXED_INITIAL_RIEMANN_RESERVOIRS",
        name="boundary condition",
    )

    solver = _mapping(document, "finite_volume_reference")
    _exact(
        solver.get("solver"),
        "FIRST_ORDER_GODUNOV_DEMAND_SUPPLY_WITH_FIXED_DISCONTINUOUS_INTERFACE",
        name="finite-volume solver",
    )
    widths_raw = solver.get("cell_widths_m")
    times_raw = solver.get("evaluation_times_seconds")
    if not isinstance(widths_raw, list) or not isinstance(times_raw, list):
        raise GermQualificationContractError("grid widths and evaluation times must be arrays")
    widths = tuple(_finite(value, name="cell width", positive=True) for value in widths_raw)
    times = tuple(_finite(value, name="evaluation time", positive=True) for value in times_raw)
    _exact(widths, (50.0, 25.0, 12.5), name="cell widths")
    _exact(times, (20.0, 40.0, 60.0), name="evaluation times")
    final_time = _finite(solver.get("final_time_seconds"), name="final time", positive=True)
    _exact(final_time, 60.0, name="final time")
    maximum_cfl = _finite(solver.get("maximum_cfl"), name="maximum CFL", positive=True)
    _exact(maximum_cfl, 0.8, name="maximum CFL")
    _exact(
        solver.get("time_step_rule"),
        ("final_time_divided_by_ceiling_of_max_speed_times_final_time_over_maximum_cfl_times_dx"),
        name="time-step rule",
    )
    _exact(
        solver.get("analytic_riemann_interface_flux_constant"),
        True,
        name="analytic Riemann interface-flux constancy",
    )
    _exact(
        solver.get("numerical_interface_flux_recomputed_from_adjacent_cell_states_each_step"),
        True,
        name="numerical interface-flux update rule",
    )

    interface_solver = _mapping(document, "interface_solver")
    for key, expected in {
        "flux_rule": "q_star_equals_minimum_of_upstream_demand_and_downstream_supply",
        "left_trace_rule": "unique_equal_flux_trace_with_no_wave_or_strictly_negative_entropy_wave",
        "right_trace_rule": (
            "unique_equal_flux_trace_with_no_wave_or_strictly_positive_entropy_wave"
        ),
        "stationary_same_road_trace_jump_admissible": False,
        "germ_rule": (
            "conservative_maximal_throughput_pair_with_strictly_outgoing_nonstationary_waves"
        ),
    }.items():
        _exact(interface_solver.get(key), expected, name=f"interface_solver.{key}")
    tolerance = _finite(
        interface_solver.get("uniqueness_tolerance"), name="uniqueness tolerance", positive=True
    )

    scenarios = _load_scenarios(document, upstream_fd=upstream_fd)
    _exact(
        _mapping(document, "qualification_criteria"),
        {
            "unique_admissible_trace_pairs_required": 15,
            "technical_runs_required": 45,
            "density_domain_hard_violation_count_max": 0,
            "mass_ledger_hard_failure_count_max": 0,
            "open_boundary_relative_mass_error_max": 0.001,
            "steady_state_maximum_absolute_density_error": 1e-12,
            "interface_cumulative_flow_error_rule": ("at_most_q_star_times_finest_time_step"),
            "nonzero_integrated_l1_error_floor": 1e-14,
            "observed_order_50m_to_12_5m_min": 0.5,
            "shock_position_absolute_error_m_max": 12.5,
        },
        name="qualification criteria",
    )
    _exact(
        _mapping(document, "stopping_rules"),
        {
            "nonunique_admissible_trace_pair": ("STOP_BEFORE_TRAFFIC_EVOLUTION_AS_THEORY_FAILURE"),
            "steady_flux_mass_or_density_failure": "QUALIFICATION_BLOCKED",
            "convergence_failure": ("RETAIN_NEGATIVE_RESULT_WITHOUT_GRID_OR_TOLERANCE_CHANGE"),
            "adaptive_grid_or_tolerance_after_result": False,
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
            "pass_authorizes": ("PROSPECTIVE_TIME_VARYING_DISCONTINUOUS_INTERFACE_DESIGN_ONLY"),
            "sumo_execution_authorized": False,
            "gp1_execution_authorized": False,
            "publication_claim_authorized": False,
        },
        name="claim boundary",
    )
    contract = GermQualificationContract(
        document=document,
        upstream_fd=upstream_fd,
        scenarios=scenarios,
        left_boundary_m=left_boundary,
        interface_m=interface,
        right_boundary_m=right_boundary,
        cell_widths_m=widths,
        evaluation_times_seconds=times,
        final_time_seconds=final_time,
        maximum_cfl=maximum_cfl,
        uniqueness_tolerance=tolerance,
    )
    planned = _mapping(document, "execution_budget")
    if derive_execution_budget(contract) != {key: int(value) for key, value in planned.items()}:
        raise GermQualificationContractError("execution budget does not match the fixed design")
    return contract


def _flux_roots(
    fd: TriangularFundamentalDiagram, flux: float, *, tolerance: float
) -> tuple[float, ...]:
    if flux < -tolerance or flux > fd.capacity + tolerance:
        return ()
    if math.isclose(flux, fd.capacity, rel_tol=0.0, abs_tol=tolerance):
        return (fd.critical_density,)
    free = flux / fd.free_flow_speed
    congested = fd.jam_density - flux / fd.congestion_wave_speed
    return (free, congested)


def entropy_wave(
    left_density: float,
    right_density: float,
    fd: TriangularFundamentalDiagram,
    *,
    tolerance: float,
) -> Wave:
    if math.isclose(left_density, right_density, rel_tol=0.0, abs_tol=tolerance):
        return Wave("NONE", left_density, right_density, None, None)
    critical = fd.critical_density
    if left_density <= critical + tolerance and right_density <= critical + tolerance:
        speed = fd.free_flow_speed
        return Wave("CONTACT", left_density, right_density, speed, speed)
    if left_density >= critical - tolerance and right_density >= critical - tolerance:
        speed = -fd.congestion_wave_speed
        return Wave("CONTACT", left_density, right_density, speed, speed)
    if left_density < right_density:
        speed = (float(fd.flux(right_density)) - float(fd.flux(left_density))) / (
            right_density - left_density
        )
        return Wave("SHOCK", left_density, right_density, speed, speed)
    return Wave(
        "RAREFACTION",
        left_density,
        right_density,
        -fd.congestion_wave_speed,
        fd.free_flow_speed,
    )


def construct_interface_germ(scenario: InterfaceScenario, *, tolerance: float) -> InterfaceGerm:
    """Construct the maximal-throughput germ without using expected traces."""

    demand = float(scenario.left_fd.demand(scenario.left_density))
    supply = float(scenario.right_fd.supply(scenario.right_density))
    flux = min(demand, supply)
    left_candidates: list[tuple[float, Wave]] = []
    for trace in _flux_roots(scenario.left_fd, flux, tolerance=tolerance):
        wave = entropy_wave(scenario.left_density, trace, scenario.left_fd, tolerance=tolerance)
        if wave.is_none or (
            wave.maximum_speed_mps is not None and wave.maximum_speed_mps < -tolerance
        ):
            left_candidates.append((trace, wave))
    right_candidates: list[tuple[float, Wave]] = []
    for trace in _flux_roots(scenario.right_fd, flux, tolerance=tolerance):
        wave = entropy_wave(trace, scenario.right_density, scenario.right_fd, tolerance=tolerance)
        if wave.is_none or (
            wave.minimum_speed_mps is not None and wave.minimum_speed_mps > tolerance
        ):
            right_candidates.append((trace, wave))
    if len(left_candidates) != 1 or len(right_candidates) != 1:
        raise GermQualificationContractError(
            f"{scenario.scenario_id} has nonunique admissible traces: "
            f"left={len(left_candidates)}, right={len(right_candidates)}"
        )
    left_trace, left_wave = left_candidates[0]
    right_trace, right_wave = right_candidates[0]
    _close(float(scenario.left_fd.flux(left_trace)), flux, name="left trace flux")
    _close(float(scenario.right_fd.flux(right_trace)), flux, name="right trace flux")
    return InterfaceGerm(
        flux=flux,
        left_trace=left_trace,
        right_trace=right_trace,
        left_wave=left_wave,
        right_wave=right_wave,
        left_candidate_count=len(left_candidates),
        right_candidate_count=len(right_candidates),
    )


def grid_plan(contract: GermQualificationContract, dx: float) -> dict[str, float | int]:
    length = contract.right_boundary_m - contract.left_boundary_m
    raw_cells = length / dx
    cells = int(round(raw_cells))
    if not math.isclose(raw_cells, cells, rel_tol=0.0, abs_tol=1e-12) or cells % 2:
        raise GermQualificationContractError("each grid must align a face with x=0")
    required_steps = math.ceil(
        contract.upstream_fd.maximum_wave_speed
        * contract.final_time_seconds
        / (contract.maximum_cfl * dx)
    )
    dt = contract.final_time_seconds / required_steps
    for time_value in contract.evaluation_times_seconds:
        if not math.isclose(time_value / dt, round(time_value / dt), abs_tol=1e-12):
            raise GermQualificationContractError("evaluation time is not a solver time")
    return {
        "cell_width_m": dx,
        "cell_count": cells,
        "solver_steps": required_steps,
        "time_step_seconds": dt,
        "realized_cfl": contract.upstream_fd.maximum_wave_speed * dt / dx,
    }


def derive_execution_budget(contract: GermQualificationContract) -> dict[str, int]:
    plans = [grid_plan(contract, dx) for dx in contract.cell_widths_m]
    scenario_count = len(contract.scenarios)
    return {
        "scenario_count": scenario_count,
        "run_count": scenario_count * len(plans),
        "total_solver_steps": scenario_count * sum(int(plan["solver_steps"]) for plan in plans),
        "finite_volume_cell_updates": scenario_count
        * sum(int(plan["solver_steps"]) * int(plan["cell_count"]) for plan in plans),
    }


__all__ = [
    "GermQualificationContract",
    "GermQualificationContractError",
    "InterfaceGerm",
    "InterfaceScenario",
    "REQUIRED_ACK",
    "Wave",
    "construct_interface_germ",
    "derive_execution_budget",
    "entropy_wave",
    "grid_plan",
    "load_germ_qualification_contract",
]

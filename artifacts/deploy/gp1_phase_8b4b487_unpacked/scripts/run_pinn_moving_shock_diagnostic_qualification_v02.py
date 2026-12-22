"""Qualify representation-specific moving-shock conservation diagnostics.

The server-only experiment performs no neural-network training.  It evaluates
known discontinuous weak solutions with interface-exact physical traces,
manufactured smooth fields with a frozen composite-quadrature sequence, and
Godunov finite-volume histories with their native numerical fluxes.
"""

from __future__ import annotations

import argparse
import json
import math
import platform
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Callable


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

import numpy as np
from numpy.typing import NDArray

from cascade_pinn.physics import GodunovCTM, OpenBoundary
from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram
from cascade_pinn.physics.scenarios import RiemannProblem
from cascade_pinn.pinn_moving_shock_vertical_slice_v01 import (
    gauss_legendre_unit,
    godunov_flux_numpy,
    triangular_flux_numpy,
)


SCHEMA_VERSION = "PINN-MOVING-SHOCK-DIAGNOSTIC-QUALIFICATION-v0.2"
SERVER_ACK = "GP1_DIAGNOSTIC_QUALIFICATION_ON_SERVER"
ANALYTIC_EVALUATOR_ID = "INTERFACE_EXACT_PHYSICAL_TRACE_CV_KRUZKOV_V02"
SMOOTH_EVALUATOR_ID = "SMOOTH_COMPOSITE_GL8_PHYSICAL_TRACE_CV_KRUZKOV_V02"
FINITE_VOLUME_EVALUATOR_ID = "NATIVE_GODUNOV_NUMERICAL_FLUX_CV_KRUZKOV_V02"

STATUS_ANALYTIC_REJECTED = "PAUSE_ANALYTIC_ROUTE_REJECTED"
STATUS_SMOOTH_REJECTED = "PAUSE_SMOOTH_ROUTE_REJECTED"
STATUS_FINITE_VOLUME_REJECTED = "PAUSE_FINITE_VOLUME_ROUTE_REJECTED"
STATUS_SMOOTH_INDETERMINATE = "INDETERMINATE_SMOOTH_QUADRATURE"
STATUS_MESH_INDETERMINATE = "INDETERMINATE_FINITE_VOLUME_MESH"
STATUS_QUALIFIED = "REPRESENTATION_SPECIFIC_DIAGNOSTICS_QUALIFIED"
DECISION_STATUSES = (
    STATUS_ANALYTIC_REJECTED,
    STATUS_SMOOTH_REJECTED,
    STATUS_FINITE_VOLUME_REJECTED,
    STATUS_SMOOTH_INDETERMINATE,
    STATUS_MESH_INDETERMINATE,
    STATUS_QUALIFIED,
)

PHYSICAL_ARM = "ANALYTIC_ENTROPY_SHOCK"
ANTI_ENTROPY_ARM = "ANALYTIC_ANTI_ENTROPY_RH_DISCONTINUITY"
EXPECTED_SCENARIO_IDS = tuple(f"MS{index:02d}" for index in range(1, 17))
EXPECTED_SMOOTH_FIELD_IDS = (
    "FREE_FLOW_EXACT_TRAVELLING_WAVE",
    "CONGESTED_EXACT_TRAVELLING_WAVE",
    "FREE_FLOW_WRONG_SPEED_POSITIVE_CONTROL",
)
EXPECTED_BUDGET = {
    "training_runs": 0,
    "optimizer_steps": 0,
    "backward_passes": 0,
    "analytic_scenario_arms": 32,
    "analytic_face_integrals": 16_384,
    "analytic_exact_face_segments": 16_946,
    "smooth_manufactured_fields": 3,
    "smooth_field_value_evaluations": 380_928,
    "godunov_runs": 48,
    "godunov_total_time_steps": 13_440,
    "godunov_cell_updates": 16_128_000,
}


class QualificationContractError(ValueError):
    """The frozen design or a representation-specific result drifted."""


@dataclass(frozen=True, slots=True)
class Scenario:
    scenario_id: str
    left_density: float
    right_density: float
    discontinuity: float

    def problem(self, fd: TriangularFundamentalDiagram) -> RiemannProblem:
        return RiemannProblem(
            fd=fd,
            left_density=self.left_density,
            right_density=self.right_density,
            discontinuity=self.discontinuity,
        )


@dataclass(frozen=True, slots=True)
class SmoothField:
    field_id: str
    branch: str
    base_density: float
    amplitude: float
    phase_speed: float
    expected_role: str


@dataclass(frozen=True, slots=True)
class FrozenQualification:
    document: dict[str, Any]
    fd: TriangularFundamentalDiagram
    domain_length: float
    final_time: float
    nx: int
    nt: int
    roundoff_safety_factor: float
    smooth_quadrature_order: int
    smooth_panel_counts: tuple[int, ...]
    smooth_convergence_tolerance: float
    finite_volume_cells: tuple[int, ...]
    finite_volume_cfl: float
    evaluation_times: tuple[float, ...]
    scenarios: tuple[Scenario, ...]
    smooth_fields: tuple[SmoothField, ...]


@dataclass(frozen=True, slots=True)
class CompositeResult:
    normalized_mass: NDArray[np.float64]
    normalized_entropy_supremum: NDArray[np.float64]
    field_value_evaluations: int


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _exact(value: object, expected: object, *, name: str) -> None:
    if value != expected:
        raise QualificationContractError(f"{name} must equal {expected!r}")


def _mapping(parent: dict[str, Any], key: str) -> dict[str, Any]:
    value = parent.get(key)
    if not isinstance(value, dict):
        raise QualificationContractError(f"{key} must be an object")
    return value


def _finite(value: object, *, name: str, positive: bool = False) -> float:
    if isinstance(value, bool):
        raise QualificationContractError(f"{name} must be a real number")
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise QualificationContractError(f"{name} must be a real number") from exc
    if not math.isfinite(number) or (positive and number <= 0.0):
        raise QualificationContractError(f"{name} must be finite and valid")
    return number


def _positive_int(value: object, *, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise QualificationContractError(f"{name} must be a positive integer")
    return value


def _load_scenarios(
    raw: object,
    *,
    fd: TriangularFundamentalDiagram,
    domain_length: float,
    final_time: float,
) -> tuple[Scenario, ...]:
    if not isinstance(raw, list):
        raise QualificationContractError("scenarios must be an array")
    scenarios: list[Scenario] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise QualificationContractError(f"scenarios[{index}] must be an object")
        scenario_id = item.get("scenario_id")
        if not isinstance(scenario_id, str):
            raise QualificationContractError(f"scenarios[{index}].scenario_id must be text")
        scenario = Scenario(
            scenario_id=scenario_id,
            left_density=_finite(
                item.get("left_density"), name=f"{scenario_id}.left_density"
            ),
            right_density=_finite(
                item.get("right_density"), name=f"{scenario_id}.right_density"
            ),
            discontinuity=_finite(
                item.get("discontinuity"), name=f"{scenario_id}.discontinuity"
            ),
        )
        if not (
            0.0
            <= scenario.left_density
            < fd.critical_density
            < scenario.right_density
            <= fd.jam_density
        ):
            raise QualificationContractError(
                f"{scenario_id} is not a cross-critical compressive shock"
            )
        if not 0.0 < scenario.discontinuity < domain_length:
            raise QualificationContractError(f"{scenario_id} starts outside the road")
        problem = scenario.problem(fd)
        if problem.wave_type != "shock" or not (
            0.0 < problem.shock_position(final_time) < domain_length
        ):
            raise QualificationContractError(
                f"{scenario_id} is not an in-domain moving shock"
            )
        if problem.shock_speed == 0.0:
            raise QualificationContractError(
                f"{scenario_id} must retain its frozen non-stationary shock speed"
            )
        scenarios.append(scenario)
    _exact(
        tuple(item.scenario_id for item in scenarios),
        EXPECTED_SCENARIO_IDS,
        name="ordered scenario ids",
    )
    return tuple(scenarios)


def _load_smooth_fields(
    raw: object, fd: TriangularFundamentalDiagram
) -> tuple[SmoothField, ...]:
    if not isinstance(raw, list):
        raise QualificationContractError("smooth_manufactured_fields must be an array")
    fields: list[SmoothField] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise QualificationContractError(
                f"smooth_manufactured_fields[{index}] must be an object"
            )
        field_id = item.get("field_id")
        branch = item.get("branch")
        role = item.get("expected_role")
        if not all(isinstance(value, str) for value in (field_id, branch, role)):
            raise QualificationContractError("smooth field identifiers must be text")
        field = SmoothField(
            field_id=str(field_id),
            branch=str(branch),
            base_density=_finite(item.get("base_density"), name=f"{field_id}.base"),
            amplitude=_finite(
                item.get("amplitude"), name=f"{field_id}.amplitude", positive=True
            ),
            phase_speed=_finite(
                item.get("phase_speed"), name=f"{field_id}.phase_speed"
            ),
            expected_role=str(role),
        )
        lower = field.base_density - field.amplitude
        upper = field.base_density + field.amplitude
        if field.branch == "FREE_FLOW":
            if not 0.0 <= lower < upper < fd.critical_density:
                raise QualificationContractError(f"{field_id} leaves the free-flow branch")
        elif field.branch == "CONGESTED":
            if not fd.critical_density < lower < upper <= fd.jam_density:
                raise QualificationContractError(f"{field_id} leaves the congested branch")
        else:
            raise QualificationContractError(f"{field_id} has an unknown branch")
        fields.append(field)
    _exact(
        tuple(item.field_id for item in fields),
        EXPECTED_SMOOTH_FIELD_IDS,
        name="ordered smooth field ids",
    )
    _exact(
        [
            (
                item.branch,
                item.base_density,
                item.amplitude,
                item.phase_speed,
                item.expected_role,
            )
            for item in fields
        ],
        [
            ("FREE_FLOW", 0.20, 0.05, 1.0, "EXACT_SMOOTH_SOLUTION"),
            ("CONGESTED", 0.75, 0.05, -0.5, "EXACT_SMOOTH_SOLUTION"),
            (
                "FREE_FLOW",
                0.20,
                0.05,
                -1.0,
                "MASS_IMBALANCE_POSITIVE_CONTROL",
            ),
        ],
        name="smooth manufactured field definitions",
    )
    return tuple(fields)


def _shock_segment_count(
    scenario: Scenario,
    *,
    fd: TriangularFundamentalDiagram,
    domain_length: float,
    final_time: float,
    nx: int,
    nt: int,
) -> int:
    speed = scenario.problem(fd).shock_speed
    count = 0
    for jt in range(nt):
        t_bottom = jt * final_time / nt
        t_top = (jt + 1) * final_time / nt
        for ix in range(nx):
            x_left = ix * domain_length / nx
            x_right = (ix + 1) * domain_length / nx
            for time_value in (t_bottom, t_top):
                crossing = scenario.discontinuity + speed * time_value
                count += 1 + int(x_left < crossing < x_right)
            for x_value in (x_left, x_right):
                crossing_time = (x_value - scenario.discontinuity) / speed
                count += 1 + int(t_bottom < crossing_time < t_top)
    return count


def _derived_budget(spec: FrozenQualification) -> dict[str, int]:
    panel_sum = sum(spec.smooth_panel_counts)
    steps_by_grid = [
        int(
            round(
                spec.final_time
                / (
                    spec.finite_volume_cfl
                    * (spec.domain_length / cells)
                    / spec.fd.maximum_wave_speed
                )
            )
        )
        for cells in spec.finite_volume_cells
    ]
    segment_count = 2 * sum(
        _shock_segment_count(
            scenario,
            fd=spec.fd,
            domain_length=spec.domain_length,
            final_time=spec.final_time,
            nx=spec.nx,
            nt=spec.nt,
        )
        for scenario in spec.scenarios
    )
    return {
        "training_runs": 0,
        "optimizer_steps": 0,
        "backward_passes": 0,
        "analytic_scenario_arms": 2 * len(spec.scenarios),
        "analytic_face_integrals": 2 * len(spec.scenarios) * spec.nx * spec.nt * 4,
        "analytic_exact_face_segments": segment_count,
        "smooth_manufactured_fields": len(spec.smooth_fields),
        "smooth_field_value_evaluations": (
            len(spec.smooth_fields)
            * spec.nx
            * spec.nt
            * 4
            * spec.smooth_quadrature_order
            * panel_sum
        ),
        "godunov_runs": len(spec.scenarios) * len(spec.finite_volume_cells),
        "godunov_total_time_steps": len(spec.scenarios) * sum(steps_by_grid),
        "godunov_cell_updates": len(spec.scenarios)
        * sum(
            cells * steps
            for cells, steps in zip(
                spec.finite_volume_cells, steps_by_grid, strict=True
            )
        ),
    }


def load_frozen_qualification(path: str | Path) -> FrozenQualification:
    try:
        document = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise QualificationContractError(f"cannot read qualification config: {exc}") from exc
    if not isinstance(document, dict):
        raise QualificationContractError("qualification config must be an object")
    _exact(document.get("schema_version"), SCHEMA_VERSION, name="schema_version")
    _exact(document.get("status"), "FIXED_BEFORE_FIRST_EXECUTION", name="status")
    _exact(
        document.get("scope"),
        "ZERO_TRAINING_REPRESENTATION_SPECIFIC_DIAGNOSTIC_QUALIFICATION",
        name="scope",
    )
    runtime = _mapping(document, "runtime_requirements")
    _exact(runtime, {"platform": "Linux", "server_execution_ack": SERVER_ACK}, name="runtime")

    problem = _mapping(document, "problem")
    _exact(problem.get("equation"), "rho_t + f(rho)_x = 0", name="equation")
    _exact(problem.get("flux"), "min(v*rho, w*(rho_j-rho))", name="flux")
    fd_raw = _mapping(problem, "fundamental_diagram")
    fd = TriangularFundamentalDiagram(
        free_flow_speed=_finite(
            fd_raw.get("free_flow_speed"), name="free_flow_speed", positive=True
        ),
        congestion_wave_speed=_finite(
            fd_raw.get("congestion_wave_speed"),
            name="congestion_wave_speed",
            positive=True,
        ),
        jam_density=_finite(fd_raw.get("jam_density"), name="jam_density", positive=True),
    )
    domain_length = _finite(
        problem.get("domain_length"), name="domain_length", positive=True
    )
    final_time = _finite(problem.get("final_time"), name="final_time", positive=True)
    _exact(
        (fd.free_flow_speed, fd.congestion_wave_speed, fd.jam_density),
        (1.0, 0.5, 1.0),
        name="fundamental diagram",
    )
    _exact((domain_length, final_time), (1.0, 0.24), name="space-time domain")

    geometry = _mapping(document, "control_volume_geometry")
    nx = _positive_int(geometry.get("space_cells"), name="space_cells")
    nt = _positive_int(geometry.get("time_cells"), name="time_cells")
    roundoff_safety_factor = _finite(
        geometry.get("roundoff_safety_factor"),
        name="roundoff_safety_factor",
        positive=True,
    )
    _exact((nx, nt), (16, 8), name="control-volume grid")
    _exact(
        geometry.get("normalization"),
        "JAM_DENSITY_TIMES_CONTROL_VOLUME_WIDTH",
        name="normalization",
    )
    _exact(
        geometry.get("roundoff_bound"),
        "GAMMA_N_TIMES_SUM_OF_ABSOLUTE_TERMS",
        name="roundoff bound",
    )
    _exact(roundoff_safety_factor, 8.0, name="roundoff safety factor")

    routes = _mapping(document, "representation_routes")
    analytic = _mapping(routes, "analytic_discontinuity")
    smooth = _mapping(routes, "smooth_field")
    finite_volume = _mapping(routes, "finite_volume")
    _exact(
        analytic,
        {
            "evaluator_id": ANALYTIC_EVALUATOR_ID,
            "face_rule": "SPLIT_EACH_FACE_AT_THE_KNOWN_RANKINE_HUGONIOT_INTERFACE_CROSSING",
            "k_breakpoints": "ZERO_CRITICAL_JAM_AND_EXACT_TRACE_STATES",
            "physical_entropy_shock_rule": "MASS_AND_ENTROPY_SUPREMUM_WITHIN_CONDITION_SCALED_ROUNDOFF",
            "anti_entropy_rule": "AT_LEAST_ONE_CONTROL_VOLUME_HAS_ENTROPY_SUPREMUM_LOWER_BOUND_ABOVE_ZERO",
        },
        name="analytic route",
    )
    smooth_quadrature_order = _positive_int(
        smooth.get("quadrature_order"), name="smooth quadrature order"
    )
    panel_raw = smooth.get("ordered_panel_counts")
    if not isinstance(panel_raw, list):
        raise QualificationContractError("ordered_panel_counts must be an array")
    smooth_panel_counts = tuple(
        _positive_int(value, name="smooth panel count") for value in panel_raw
    )
    smooth_convergence_tolerance = _finite(
        smooth.get("normalized_convergence_tolerance"),
        name="smooth convergence tolerance",
        positive=True,
    )
    _exact(
        (smooth_quadrature_order, smooth_panel_counts, smooth_convergence_tolerance),
        (8, (1, 2, 4, 8, 16), 1e-5),
        name="smooth quadrature contract",
    )
    _exact(
        smooth,
        {
            "evaluator_id": SMOOTH_EVALUATOR_ID,
            "quadrature_order": 8,
            "ordered_panel_counts": [1, 2, 4, 8, 16],
            "k_breakpoints": "ZERO_CRITICAL_JAM_AND_ALL_QUADRATURE_TRACE_VALUES_AT_EACH_LEVEL",
            "normalized_convergence_tolerance": 1e-5,
            "uncertainty_rule": "PREVIOUS_REFINEMENT_DIFFERENCE_PLUS_FINAL_REFINEMENT_DIFFERENCE_PLUS_ROUNDOFF",
            "convergence_rule": "FINAL_DIFFERENCE_NOT_GREATER_THAN_PREVIOUS_DIFFERENCE_AND_UNCERTAINTY_NOT_GREATER_THAN_TOLERANCE",
            "indeterminate_rule": "NO_ADDITIONAL_PANELS; RETURN_INDETERMINATE_IF_EITHER_RULE_FAILS",
            "exact_field_rule": "EVERY_CONTROL_VOLUME_MASS_AND_ENTROPY_INTERVAL_CONTAINS_ZERO",
            "positive_control_rule": "AT_LEAST_ONE_CONTROL_VOLUME_MASS_INTERVAL_EXCLUDES_ZERO",
        },
        name="smooth route",
    )
    cell_raw = finite_volume.get("ordered_cell_counts")
    if not isinstance(cell_raw, list):
        raise QualificationContractError("ordered_cell_counts must be an array")
    finite_volume_cells = tuple(
        _positive_int(value, name="finite-volume cell count") for value in cell_raw
    )
    finite_volume_cfl = _finite(
        finite_volume.get("cfl"), name="finite-volume CFL", positive=True
    )
    _exact(
        (finite_volume_cells, finite_volume_cfl),
        ((400, 800, 1600), 0.8),
        name="finite-volume grid contract",
    )
    _exact(
        finite_volume,
        {
            "evaluator_id": FINITE_VOLUME_EVALUATOR_ID,
            "ordered_cell_counts": [400, 800, 1600],
            "cfl": 0.8,
            "mass_rule": "CELL_AVERAGES_WITH_SAVED_NATIVE_INTERFACE_FLUXES",
            "entropy_flux": "G(max(a,k),max(b,k))-G(min(a,k),min(b,k))",
            "k_breakpoints": "ZERO_CRITICAL_JAM_AND_ALL_NATIVE_STATES_TOUCHING_THE_DISCRETE_CONTROL_VOLUME",
            "native_rule": "MASS_AND_POSITIVE_ENTROPY_DEFECT_WITHIN_CONDITION_SCALED_ROUNDOFF_ON_EVERY_GRID",
            "mesh_rule": "PER_SCENARIO_MEAN_L1_NONINCREASING_ACROSS_400_800_1600",
            "mesh_indeterminate_rule": "KEEP_NATIVE_DIAGNOSTIC_RESULT_BUT_MARK_CONTINUUM_COMPARATOR_INDETERMINATE; DO_NOT_ADD_A_GRID",
        },
        name="finite-volume route",
    )
    for cells in finite_volume_cells:
        dt = finite_volume_cfl * (domain_length / cells) / fd.maximum_wave_speed
        steps = final_time / dt
        if not math.isclose(steps, round(steps), rel_tol=0.0, abs_tol=1e-12):
            raise QualificationContractError(f"grid {cells} does not end at final_time")
        if cells % nx or int(round(steps)) % nt:
            raise QualificationContractError(
                f"grid {cells} does not align with every evaluation control volume"
            )

    evaluation_raw = document.get("evaluation_times")
    if not isinstance(evaluation_raw, list):
        raise QualificationContractError("evaluation_times must be an array")
    evaluation_times = tuple(
        _finite(value, name="evaluation time", positive=True)
        for value in evaluation_raw
    )
    _exact(evaluation_times, (0.06, 0.12, 0.18, 0.24), name="evaluation times")
    scenarios = _load_scenarios(
        document.get("scenarios"),
        fd=fd,
        domain_length=domain_length,
        final_time=final_time,
    )
    smooth_fields = _load_smooth_fields(document.get("smooth_manufactured_fields"), fd)
    spec = FrozenQualification(
        document=document,
        fd=fd,
        domain_length=domain_length,
        final_time=final_time,
        nx=nx,
        nt=nt,
        roundoff_safety_factor=roundoff_safety_factor,
        smooth_quadrature_order=smooth_quadrature_order,
        smooth_panel_counts=smooth_panel_counts,
        smooth_convergence_tolerance=smooth_convergence_tolerance,
        finite_volume_cells=finite_volume_cells,
        finite_volume_cfl=finite_volume_cfl,
        evaluation_times=evaluation_times,
        scenarios=scenarios,
        smooth_fields=smooth_fields,
    )
    _exact(_derived_budget(spec), EXPECTED_BUDGET, name="derived execution budget")
    _exact(document.get("budget"), EXPECTED_BUDGET, name="frozen execution budget")
    decision = _mapping(document, "decision")
    _exact(
        decision.get("ordered_fail_closed_statuses"),
        list(DECISION_STATUSES),
        name="decision statuses",
    )
    _exact(decision.get("gp1_decision_authorized"), False, name="GP1 authorization")
    _exact(decision.get("pinn_training_authorized"), False, name="training authorization")
    _exact(
        decision.get("publication_claim_authorized"),
        False,
        name="publication authorization",
    )
    _exact(
        _mapping(document, "output_policy"),
        {
            "allowed_files": ["run-summary.json", "run.log"],
            "save_trajectories": False,
            "save_checkpoints": False,
        },
        name="output policy",
    )
    return spec


def _roundoff_bound(
    absolute_terms: NDArray[np.float64] | list[float],
    *,
    normalizer: float,
    safety_factor: float,
) -> float:
    values = np.abs(np.asarray(absolute_terms, dtype=np.float64).reshape(-1))
    operation_count = max(1, values.size)
    scaled = safety_factor * operation_count * np.finfo(np.float64).eps
    if scaled >= 1.0:
        raise QualificationContractError("roundoff-bound operation count is invalid")
    gamma = scaled / (1.0 - scaled)
    return float(
        gamma * math.fsum(float(value) for value in values) / normalizer
        + safety_factor * np.finfo(np.float64).eps
    )


def _entropy_flux(
    density: NDArray[np.float64] | float,
    k: NDArray[np.float64] | float,
    fd: TriangularFundamentalDiagram,
) -> NDArray[np.float64]:
    density_array = np.asarray(density, dtype=np.float64)
    k_array = np.asarray(k, dtype=np.float64)
    upper = np.maximum(density_array, k_array)
    lower = np.minimum(density_array, k_array)
    return triangular_flux_numpy(upper, fd) - triangular_flux_numpy(lower, fd)


def _piecewise_trace_integrals(
    *,
    low: float,
    high: float,
    crossing: float | None,
    state_at: Callable[[float], float],
    functions: tuple[Callable[[float], float], ...],
) -> tuple[NDArray[np.float64], int]:
    boundaries = [low]
    if crossing is not None and low < crossing < high:
        boundaries.append(crossing)
    boundaries.append(high)
    totals = np.zeros(len(functions), dtype=np.float64)
    for start, stop in zip(boundaries[:-1], boundaries[1:], strict=True):
        state = state_at(0.5 * (start + stop))
        length = stop - start
        for index, function in enumerate(functions):
            totals[index] += length * function(state)
    return totals, len(boundaries) - 1


def evaluate_analytic_arm(
    spec: FrozenQualification,
    scenario: Scenario,
    *,
    swap_states: bool,
) -> dict[str, Any]:
    left_state = scenario.right_density if swap_states else scenario.left_density
    right_state = scenario.left_density if swap_states else scenario.right_density
    flux_pair = triangular_flux_numpy(np.array([left_state, right_state]), spec.fd)
    speed = float((flux_pair[1] - flux_pair[0]) / (right_state - left_state))
    candidates = np.unique(
        np.array(
            [
                0.0,
                spec.fd.critical_density,
                spec.fd.jam_density,
                left_state,
                right_state,
            ],
            dtype=np.float64,
        )
    )
    normalizer = spec.fd.jam_density * (spec.domain_length / spec.nx)
    mass_failures = 0
    entropy_positive = 0
    maximum_mass = 0.0
    maximum_entropy_excess = 0.0
    face_integrals = 0
    exact_segments = 0
    for jt in range(spec.nt):
        t_bottom = jt * spec.final_time / spec.nt
        t_top = (jt + 1) * spec.final_time / spec.nt
        for ix in range(spec.nx):
            x_left = ix * spec.domain_length / spec.nx
            x_right = (ix + 1) * spec.domain_length / spec.nx
            horizontal: list[tuple[NDArray[np.float64], int]] = []
            for time_value in (t_bottom, t_top):
                shock_x = scenario.discontinuity + speed * time_value

                def horizontal_state(x_value: float, sx: float = shock_x) -> float:
                    return left_state if x_value < sx else right_state

                functions = (lambda value: value,) + tuple(
                    lambda value, k=k_value: abs(value - k)
                    for k_value in candidates
                )
                horizontal.append(
                    _piecewise_trace_integrals(
                        low=x_left,
                        high=x_right,
                        crossing=shock_x,
                        state_at=horizontal_state,
                        functions=functions,
                    )
                )
            vertical: list[tuple[NDArray[np.float64], int]] = []
            for x_value in (x_left, x_right):
                crossing_time = (x_value - scenario.discontinuity) / speed

                def vertical_state(time_value: float, xv: float = x_value) -> float:
                    return (
                        left_state
                        if xv < scenario.discontinuity + speed * time_value
                        else right_state
                    )

                functions = (lambda value: float(triangular_flux_numpy(value, spec.fd)),) + tuple(
                    lambda value, k=k_value: float(_entropy_flux(value, k, spec.fd))
                    for k_value in candidates
                )
                vertical.append(
                    _piecewise_trace_integrals(
                        low=t_bottom,
                        high=t_top,
                        crossing=crossing_time,
                        state_at=vertical_state,
                        functions=functions,
                    )
                )
            bottom, top = horizontal[0][0], horizontal[1][0]
            left, right = vertical[0][0], vertical[1][0]
            mass_terms = np.array([top[0], -bottom[0], right[0], -left[0]])
            mass = float(np.sum(mass_terms)) / normalizer
            mass_bound = _roundoff_bound(
                mass_terms,
                normalizer=normalizer,
                safety_factor=spec.roundoff_safety_factor,
            )
            maximum_mass = max(maximum_mass, abs(mass))
            mass_failures += int(abs(mass) > mass_bound)
            defects = top[1:] - bottom[1:] + right[1:] - left[1:]
            bounds = np.array(
                [
                    _roundoff_bound(
                        [top[index], -bottom[index], right[index], -left[index]],
                        normalizer=normalizer,
                        safety_factor=spec.roundoff_safety_factor,
                    )
                    for index in range(1, candidates.size + 1)
                ]
            )
            normalized_defects = defects / normalizer
            excess = float(np.max(normalized_defects - bounds))
            maximum_entropy_excess = max(maximum_entropy_excess, excess)
            entropy_positive += int(excess > 0.0)
            face_integrals += 4
            exact_segments += sum(item[1] for item in horizontal + vertical)
    return {
        "evaluator_id": ANALYTIC_EVALUATOR_ID,
        "rankine_hugoniot_speed": speed,
        "mass_failure_control_volumes": mass_failures,
        "resolved_positive_entropy_control_volumes": entropy_positive,
        "maximum_normalized_absolute_mass_residual": maximum_mass,
        "maximum_normalized_entropy_excess_above_roundoff": maximum_entropy_excess,
        "face_integrals": face_integrals,
        "exact_face_segments": exact_segments,
    }


def run_analytic_route(spec: FrozenQualification) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for scenario in spec.scenarios:
        physical = evaluate_analytic_arm(spec, scenario, swap_states=False)
        anti = evaluate_analytic_arm(spec, scenario, swap_states=True)
        rows.append(
            {
                "scenario_id": scenario.scenario_id,
                "arms": {PHYSICAL_ARM: physical, ANTI_ENTROPY_ARM: anti},
            }
        )
    physical_failures = [
        row["scenario_id"]
        for row in rows
        if row["arms"][PHYSICAL_ARM]["mass_failure_control_volumes"]
        or row["arms"][PHYSICAL_ARM]["resolved_positive_entropy_control_volumes"]
    ]
    anti_failures = [
        row["scenario_id"]
        for row in rows
        if row["arms"][ANTI_ENTROPY_ARM]["mass_failure_control_volumes"]
        or not row["arms"][ANTI_ENTROPY_ARM][
            "resolved_positive_entropy_control_volumes"
        ]
    ]
    return {
        "evaluator_id": ANALYTIC_EVALUATOR_ID,
        "status": "QUALIFIED" if not physical_failures and not anti_failures else "REJECTED",
        "physical_failures": physical_failures,
        "anti_entropy_failures": anti_failures,
        "rows": rows,
    }


def _smooth_sampler(
    field: SmoothField, domain_length: float
) -> Callable[[NDArray[np.float64], NDArray[np.float64]], NDArray[np.float64]]:
    def sample(
        x_value: NDArray[np.float64], time_value: NDArray[np.float64]
    ) -> NDArray[np.float64]:
        phase = 2.0 * np.pi * (x_value - field.phase_speed * time_value) / domain_length
        return field.base_density + field.amplitude * np.sin(phase)

    return sample


def _composite_face_samples(
    low: float,
    high: float,
    *,
    panels: int,
    nodes: NDArray[np.float64],
    weights: NDArray[np.float64],
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    edges = np.linspace(low, high, panels + 1, dtype=np.float64)
    midpoints = 0.5 * (edges[:-1] + edges[1:])
    half_widths = 0.5 * (edges[1:] - edges[:-1])
    points = (midpoints[:, None] + half_widths[:, None] * nodes[None, :]).reshape(-1)
    scaled_weights = (half_widths[:, None] * weights[None, :]).reshape(-1)
    return points, scaled_weights


def evaluate_smooth_field_level(
    spec: FrozenQualification,
    field: SmoothField,
    *,
    panels: int,
) -> CompositeResult:
    nodes, weights = gauss_legendre_unit(spec.smooth_quadrature_order)
    sampler = _smooth_sampler(field, spec.domain_length)
    masses: list[float] = []
    entropies: list[float] = []
    evaluations = 0
    normalizer = spec.fd.jam_density * (spec.domain_length / spec.nx)
    for jt in range(spec.nt):
        t_bottom = jt * spec.final_time / spec.nt
        t_top = (jt + 1) * spec.final_time / spec.nt
        for ix in range(spec.nx):
            x_left = ix * spec.domain_length / spec.nx
            x_right = (ix + 1) * spec.domain_length / spec.nx
            x_points, x_weights = _composite_face_samples(
                x_left, x_right, panels=panels, nodes=nodes, weights=weights
            )
            t_points, t_weights = _composite_face_samples(
                t_bottom, t_top, panels=panels, nodes=nodes, weights=weights
            )
            bottom = sampler(x_points, np.full_like(x_points, t_bottom))
            top = sampler(x_points, np.full_like(x_points, t_top))
            left = sampler(np.full_like(t_points, x_left), t_points)
            right = sampler(np.full_like(t_points, x_right), t_points)
            evaluations += bottom.size + top.size + left.size + right.size
            mass = (
                np.sum(x_weights * (top - bottom))
                + np.sum(
                    t_weights
                    * (
                        triangular_flux_numpy(right, spec.fd)
                        - triangular_flux_numpy(left, spec.fd)
                    )
                )
            )
            masses.append(float(mass) / normalizer)
            candidates = np.unique(
                np.concatenate(
                    (
                        np.array(
                            [0.0, spec.fd.critical_density, spec.fd.jam_density]
                        ),
                        bottom,
                        top,
                        left,
                        right,
                    )
                )
            )
            k = candidates[:, None]
            entropy_values = (
                np.sum(
                    x_weights[None, :]
                    * (np.abs(top[None, :] - k) - np.abs(bottom[None, :] - k)),
                    axis=1,
                )
                + np.sum(
                    t_weights[None, :]
                    * (
                        _entropy_flux(right[None, :], k, spec.fd)
                        - _entropy_flux(left[None, :], k, spec.fd)
                    ),
                    axis=1,
                )
            )
            entropies.append(float(np.max(entropy_values)) / normalizer)
    return CompositeResult(
        normalized_mass=np.asarray(masses, dtype=np.float64),
        normalized_entropy_supremum=np.asarray(entropies, dtype=np.float64),
        field_value_evaluations=evaluations,
    )


def evaluate_smooth_field(
    spec: FrozenQualification, field: SmoothField
) -> dict[str, Any]:
    levels = [
        evaluate_smooth_field_level(spec, field, panels=panels)
        for panels in spec.smooth_panel_counts
    ]
    before_previous, previous, final = levels[-3:]
    previous_mass_difference = np.abs(
        previous.normalized_mass - before_previous.normalized_mass
    )
    final_mass_difference = np.abs(final.normalized_mass - previous.normalized_mass)
    previous_entropy_difference = np.abs(
        previous.normalized_entropy_supremum
        - before_previous.normalized_entropy_supremum
    )
    final_entropy_difference = np.abs(
        final.normalized_entropy_supremum - previous.normalized_entropy_supremum
    )
    floor = spec.roundoff_safety_factor * np.finfo(np.float64).eps
    mass_uncertainty = previous_mass_difference + final_mass_difference + floor
    entropy_uncertainty = (
        previous_entropy_difference + final_entropy_difference + floor
    )
    decreasing = bool(
        np.all(final_mass_difference <= previous_mass_difference + floor)
        and np.all(final_entropy_difference <= previous_entropy_difference + floor)
    )
    within_tolerance = bool(
        np.all(mass_uncertainty <= spec.smooth_convergence_tolerance)
        and np.all(entropy_uncertainty <= spec.smooth_convergence_tolerance)
    )
    converged = decreasing and within_tolerance
    exact_consistent = bool(
        np.all(np.abs(final.normalized_mass) <= mass_uncertainty)
        and np.all(
            np.abs(final.normalized_entropy_supremum) <= entropy_uncertainty
        )
    )
    positive_control_detected = bool(
        np.any(np.abs(final.normalized_mass) > mass_uncertainty)
    )
    return {
        "field_id": field.field_id,
        "evaluator_id": SMOOTH_EVALUATOR_ID,
        "expected_role": field.expected_role,
        "converged": converged,
        "refinement_difference_decreased": decreasing,
        "uncertainty_within_tolerance": within_tolerance,
        "maximum_normalized_mass": float(np.max(np.abs(final.normalized_mass))),
        "maximum_normalized_entropy_supremum": float(
            np.max(final.normalized_entropy_supremum)
        ),
        "maximum_mass_uncertainty": float(np.max(mass_uncertainty)),
        "maximum_entropy_uncertainty": float(np.max(entropy_uncertainty)),
        "exact_field_consistent": exact_consistent,
        "positive_control_detected": positive_control_detected,
        "field_value_evaluations": sum(
            level.field_value_evaluations for level in levels
        ),
    }


def run_smooth_route(spec: FrozenQualification) -> dict[str, Any]:
    rows = [evaluate_smooth_field(spec, field) for field in spec.smooth_fields]
    indeterminate = [row["field_id"] for row in rows if not row["converged"]]
    failures: list[str] = []
    for row in rows:
        if not row["converged"]:
            continue
        if row["expected_role"] == "EXACT_SMOOTH_SOLUTION":
            if not row["exact_field_consistent"]:
                failures.append(str(row["field_id"]))
        elif not row["positive_control_detected"]:
            failures.append(str(row["field_id"]))
    if failures:
        status = "REJECTED"
    elif indeterminate:
        status = "INDETERMINATE"
    else:
        status = "QUALIFIED"
    return {
        "evaluator_id": SMOOTH_EVALUATOR_ID,
        "status": status,
        "failures": failures,
        "indeterminate_fields": indeterminate,
        "rows": rows,
    }


def _numerical_entropy_flux(
    left: NDArray[np.float64],
    right: NDArray[np.float64],
    k: NDArray[np.float64],
    fd: TriangularFundamentalDiagram,
) -> NDArray[np.float64]:
    return godunov_flux_numpy(np.maximum(left, k), np.maximum(right, k), fd) - godunov_flux_numpy(
        np.minimum(left, k), np.minimum(right, k), fd
    )


def _native_control_volume_diagnostics(
    spec: FrozenQualification,
    scenario: Scenario,
    result: Any,
) -> dict[str, Any]:
    densities = np.asarray(result.densities, dtype=np.float64)
    fluxes = np.asarray(result.fluxes, dtype=np.float64)
    cells = densities.shape[1]
    steps = densities.shape[0] - 1
    if cells % spec.nx or steps % spec.nt:
        raise QualificationContractError("finite-volume history does not align with CV grid")
    cells_per_cv = cells // spec.nx
    steps_per_cv = steps // spec.nt
    dx = float(result.dx)
    dt = float(result.dt)
    normalizer = spec.fd.jam_density * (spec.domain_length / spec.nx)
    mass_failures = 0
    entropy_positive = 0
    maximum_mass = 0.0
    maximum_entropy_excess = 0.0
    left_ghost = scenario.left_density
    right_ghost = scenario.right_density
    expected_fluxes = np.empty_like(fluxes)
    for step in range(steps):
        state = densities[step]
        extended_left = np.concatenate(([left_ghost], state))
        extended_right = np.concatenate((state, [right_ghost]))
        expected_fluxes[step] = godunov_flux_numpy(
            extended_left, extended_right, spec.fd
        )
    native_flux_identity = bool(np.array_equal(fluxes, expected_fluxes))
    for jt in range(spec.nt):
        n0 = jt * steps_per_cv
        n1 = (jt + 1) * steps_per_cv
        for ix in range(spec.nx):
            i0 = ix * cells_per_cv
            i1 = (ix + 1) * cells_per_cv
            mass_terms = np.concatenate(
                (
                    dx * densities[n1, i0:i1],
                    -dx * densities[n0, i0:i1],
                    dt * fluxes[n0:n1, i1],
                    -dt * fluxes[n0:n1, i0],
                )
            )
            mass = float(np.sum(mass_terms)) / normalizer
            mass_bound = _roundoff_bound(
                mass_terms,
                normalizer=normalizer,
                safety_factor=spec.roundoff_safety_factor,
            )
            maximum_mass = max(maximum_mass, abs(mass))
            mass_failures += int(abs(mass) > mass_bound)
            left_inner = densities[n0:n1, i0]
            left_outer = (
                np.full(steps_per_cv, left_ghost)
                if i0 == 0
                else densities[n0:n1, i0 - 1]
            )
            right_inner = densities[n0:n1, i1 - 1]
            right_outer = (
                np.full(steps_per_cv, right_ghost)
                if i1 == cells
                else densities[n0:n1, i1]
            )
            candidates = np.unique(
                np.concatenate(
                    (
                        np.array(
                            [0.0, spec.fd.critical_density, spec.fd.jam_density]
                        ),
                        densities[n0, i0:i1],
                        densities[n1, i0:i1],
                        left_outer,
                        left_inner,
                        right_inner,
                        right_outer,
                    )
                )
            )
            k = candidates[:, None]
            temporal_top = dx * np.abs(densities[n1, i0:i1][None, :] - k)
            temporal_bottom = -dx * np.abs(densities[n0, i0:i1][None, :] - k)
            right_entropy = dt * _numerical_entropy_flux(
                right_inner[None, :], right_outer[None, :], k, spec.fd
            )
            left_entropy = -dt * _numerical_entropy_flux(
                left_outer[None, :], left_inner[None, :], k, spec.fd
            )
            defects = (
                np.sum(temporal_top, axis=1)
                + np.sum(temporal_bottom, axis=1)
                + np.sum(right_entropy, axis=1)
                + np.sum(left_entropy, axis=1)
            ) / normalizer
            bounds = np.array(
                [
                    _roundoff_bound(
                        np.concatenate(
                            (
                                temporal_top[index],
                                temporal_bottom[index],
                                right_entropy[index],
                                left_entropy[index],
                            )
                        ),
                        normalizer=normalizer,
                        safety_factor=spec.roundoff_safety_factor,
                    )
                    for index in range(candidates.size)
                ]
            )
            excess = float(np.max(defects - bounds))
            maximum_entropy_excess = max(maximum_entropy_excess, excess)
            entropy_positive += int(excess > 0.0)
    return {
        "native_flux_identity": native_flux_identity,
        "mass_failure_control_volumes": mass_failures,
        "resolved_positive_entropy_control_volumes": entropy_positive,
        "maximum_normalized_absolute_mass_residual": maximum_mass,
        "maximum_normalized_entropy_excess_above_roundoff": maximum_entropy_excess,
    }


def run_finite_volume_case(
    spec: FrozenQualification,
    scenario: Scenario,
    *,
    cells: int,
) -> dict[str, Any]:
    dx = spec.domain_length / cells
    dt = spec.finite_volume_cfl * dx / spec.fd.maximum_wave_speed
    steps = int(round(spec.final_time / dt))
    solver = GodunovCTM(
        fd=spec.fd,
        length=spec.domain_length,
        n_cells=cells,
        dt=dt,
        boundary=OpenBoundary.from_reservoir_densities(
            spec.fd,
            upstream_density=scenario.left_density,
            downstream_density=scenario.right_density,
        ),
    )
    initial = scenario.problem(spec.fd).exact_shock_cell_averages(
        solver.cell_edges, time=0.0
    )
    result = solver.run(initial, steps=steps)
    native = _native_control_volume_diagnostics(spec, scenario, result)
    errors: list[float] = []
    problem = scenario.problem(spec.fd)
    for time_value in spec.evaluation_times:
        index = int(round(time_value / dt))
        if not math.isclose(
            float(result.times[index]), time_value, rel_tol=0.0, abs_tol=1e-12
        ):
            raise QualificationContractError("evaluation time left the finite-volume grid")
        exact = problem.exact_shock_cell_averages(solver.cell_edges, time=time_value)
        errors.append(float(np.sum(np.abs(result.densities[index] - exact)) * dx))
    return {
        "cells": cells,
        "steps": steps,
        "cell_updates": cells * steps,
        "time_step": dt,
        "mean_l1_error": float(np.mean(errors)),
        "maximum_l1_error": float(np.max(errors)),
        **native,
    }


def run_finite_volume_route(spec: FrozenQualification) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    native_failures: list[str] = []
    mesh_indeterminate: list[str] = []
    for scenario in spec.scenarios:
        grids = [
            run_finite_volume_case(spec, scenario, cells=cells)
            for cells in spec.finite_volume_cells
        ]
        for grid in grids:
            if (
                not grid["native_flux_identity"]
                or grid["mass_failure_control_volumes"]
                or grid["resolved_positive_entropy_control_volumes"]
            ):
                native_failures.append(f"{scenario.scenario_id}:{grid['cells']}")
        errors = [float(grid["mean_l1_error"]) for grid in grids]
        tolerance = 64.0 * np.finfo(np.float64).eps * max(1.0, *errors)
        mesh_converged = bool(
            errors[1] <= errors[0] + tolerance
            and errors[2] <= errors[1] + tolerance
        )
        if not mesh_converged:
            mesh_indeterminate.append(scenario.scenario_id)
        rows.append(
            {
                "scenario_id": scenario.scenario_id,
                "mesh_converged": mesh_converged,
                "grids": grids,
            }
        )
    if native_failures:
        status = "REJECTED"
    elif mesh_indeterminate:
        status = "MESH_INDETERMINATE"
    else:
        status = "QUALIFIED"
    return {
        "evaluator_id": FINITE_VOLUME_EVALUATOR_ID,
        "status": status,
        "native_failures": native_failures,
        "mesh_indeterminate_scenarios": mesh_indeterminate,
        "rows": rows,
    }


def _observed_budget(
    analytic: dict[str, Any],
    smooth: dict[str, Any],
    finite_volume: dict[str, Any],
) -> dict[str, int]:
    analytic_rows = analytic["rows"]
    smooth_rows = smooth["rows"]
    finite_rows = finite_volume["rows"]
    grids = [grid for row in finite_rows for grid in row["grids"]]
    return {
        "training_runs": 0,
        "optimizer_steps": 0,
        "backward_passes": 0,
        "analytic_scenario_arms": 2 * len(analytic_rows),
        "analytic_face_integrals": sum(
            int(arm["face_integrals"])
            for row in analytic_rows
            for arm in row["arms"].values()
        ),
        "analytic_exact_face_segments": sum(
            int(arm["exact_face_segments"])
            for row in analytic_rows
            for arm in row["arms"].values()
        ),
        "smooth_manufactured_fields": len(smooth_rows),
        "smooth_field_value_evaluations": sum(
            int(row["field_value_evaluations"]) for row in smooth_rows
        ),
        "godunov_runs": len(grids),
        "godunov_total_time_steps": sum(int(grid["steps"]) for grid in grids),
        "godunov_cell_updates": sum(int(grid["cell_updates"]) for grid in grids),
    }


def classify_routes(
    analytic: dict[str, Any],
    smooth: dict[str, Any],
    finite_volume: dict[str, Any],
) -> dict[str, Any]:
    if analytic["status"] != "QUALIFIED":
        status = STATUS_ANALYTIC_REJECTED
    elif smooth["status"] == "REJECTED":
        status = STATUS_SMOOTH_REJECTED
    elif finite_volume["status"] == "REJECTED":
        status = STATUS_FINITE_VOLUME_REJECTED
    elif smooth["status"] == "INDETERMINATE":
        status = STATUS_SMOOTH_INDETERMINATE
    elif finite_volume["status"] == "MESH_INDETERMINATE":
        status = STATUS_MESH_INDETERMINATE
    else:
        status = STATUS_QUALIFIED
    return {
        "status": status,
        "gp1_decision_authorized": False,
        "pinn_training_authorized": False,
        "publication_claim_authorized": False,
    }


def _write_json(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")


def _log(handle: Any, event: str, **fields: object) -> None:
    handle.write(
        json.dumps(
            {"time_utc": _utc_now(), "event": event, **fields},
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n"
    )
    handle.flush()


def _require_server(server_execution_ack: str) -> None:
    if platform.system() != "Linux":
        raise RuntimeError("the Godunov traffic evolution must run on a Linux server")
    if server_execution_ack != SERVER_ACK:
        raise RuntimeError(f"--server-execution-ack must equal {SERVER_ACK!r}")


def run_qualification(
    spec: FrozenQualification,
    *,
    output_dir: Path,
    source_revision: str,
) -> dict[str, Any]:
    if not source_revision.strip():
        raise QualificationContractError("source_revision must be non-empty")
    if output_dir.exists():
        raise FileExistsError(f"output directory already exists: {output_dir}")
    output_dir.mkdir(parents=True)
    with (output_dir / "run.log").open("x", encoding="utf-8", newline="\n") as log:
        _log(
            log,
            "RUN_STARTED",
            experiment_id=spec.document["experiment_id"],
            source_revision=source_revision,
            planned_budget=EXPECTED_BUDGET,
        )
        analytic = run_analytic_route(spec)
        _log(log, "ANALYTIC_ROUTE_COMPLETED", status=analytic["status"])
        smooth = run_smooth_route(spec)
        _log(log, "SMOOTH_ROUTE_COMPLETED", status=smooth["status"])
        finite_volume = run_finite_volume_route(spec)
        _log(log, "FINITE_VOLUME_ROUTE_COMPLETED", status=finite_volume["status"])
        observed_budget = _observed_budget(analytic, smooth, finite_volume)
        if observed_budget != EXPECTED_BUDGET:
            raise QualificationContractError(
                f"observed execution budget drifted: {observed_budget!r}"
            )
        decision = classify_routes(analytic, smooth, finite_volume)
        summary = {
            "schema_version": SCHEMA_VERSION,
            "experiment_id": spec.document["experiment_id"],
            "source_revision": source_revision,
            "completed_at_utc": _utc_now(),
            "status": decision["status"],
            "decision": decision,
            "planned_budget": EXPECTED_BUDGET,
            "observed_budget": observed_budget,
            "routes": {
                "analytic_discontinuity": analytic,
                "smooth_field": smooth,
                "finite_volume": finite_volume,
            },
        }
        _write_json(output_dir / "run-summary.json", summary)
        _log(log, "RUN_COMPLETED", status=decision["status"])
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
            / "pinn_moving_shock_diagnostic_qualification_v0.2.json"
        ),
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--source-revision", required=True)
    parser.add_argument("--server-execution-ack", required=True)
    return parser


def main() -> int:
    args = _parser().parse_args()
    _require_server(args.server_execution_ack)
    spec = load_frozen_qualification(args.config)
    run_qualification(
        spec,
        output_dir=args.output_dir,
        source_revision=args.source_revision,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

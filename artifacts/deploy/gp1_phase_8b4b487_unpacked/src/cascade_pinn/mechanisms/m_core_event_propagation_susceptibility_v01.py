"""Fixed non-adaptive CTM map of event-propagation susceptibility.

The study crosses aggregate feedback-passage share, pre-event density and
primary-exit service loss on one five-link shared-approach network.  It is a
mechanism experiment: it neither tunes a controller nor treats solver grids as
statistical replicates.  The feedback coordinate is an aggregate C-junction
passage share, not a claim that every vehicle completes the same number of
loops.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from cascade_pinn.physics import queued_network
from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram
from cascade_pinn.physics.network import NetworkJunction, NetworkLink, SynchronousNetworkCTM
from cascade_pinn.physics.scenarios import IncidentCapacityProfile

PROJECT_ROOT = Path(__file__).resolve().parents[3]
CONFIG_PATH = (
    PROJECT_ROOT
    / "configs"
    / "physics"
    / "m_core_event_propagation_susceptibility_v0.1.json"
)

LINK_ORDER = (
    "SOURCE",
    "UPSTREAM",
    "DOWNSTREAM",
    "FEEDBACK_RETURN",
    "PRIMARY_EXIT",
)
NODE_ORDER = ("A", "B", "C")
OUTPUT_ORDER = ("FEEDBACK_RETURN", "PRIMARY_EXIT")
SOURCE_IDS = ("SOURCE",)
SINK_IDS = ("PRIMARY_EXIT",)
CLASS_IDS = ("AGGREGATE_VEHICLE_CLASS",)
GRID_IDS = ("G2", "G3")
EVENT_IDS = ("NO_EVENT", "PARTIAL", "FULL")
PLANNED_FEEDBACK_PASSAGE_SHARES = (0.0, 0.5)
DENSITY_FRACTIONS = (0.3, 0.4)
REMAINING_SERVICE_RATIOS = (1.0, 0.5, 0.0)
FREE_FLOW_TIME = 1.0
EVENT_ONSET = 30.0
CLEARANCE_START = 34.0
RECOVERY_END = 38.0
PRIMARY_ENDPOINT = 48.0
ANALYSIS_END = 60.0
ENDPOINTS = (PRIMARY_ENDPOINT, ANALYSIS_END)
MINIMUM_PERSISTENT_DURATION = 0.25
MASS_RESIDUAL_LIMIT = 1.0e-12
FLOW_COMPARISON_TOLERANCE = 1.0e-12

_GRID_PARAMETERS = {
    "G2": (16, 0.025, 2400),
    "G3": (32, 0.0125, 4800),
}
_EVENT_SERVICE = dict(zip(EVENT_IDS, REMAINING_SERVICE_RATIOS, strict=True))
_FEEDBACK_LABELS = {0.0: "PHI000", 0.5: "PHI050"}
_DENSITY_LABELS = {0.3: "D030", 0.4: "D040"}


def _expected_condition_id(
    planned_feedback_passage_share: float,
    density_fraction: float,
    event_id: str,
) -> str:
    return (
        f"{_FEEDBACK_LABELS[planned_feedback_passage_share]}_"
        f"{_DENSITY_LABELS[density_fraction]}_{event_id}"
    )


def _expected_chi(
    planned_feedback_passage_share: float,
    density_fraction: float,
    remaining_service_ratio: float,
) -> Fraction:
    phi = Fraction(str(planned_feedback_passage_share))
    density = Fraction(str(density_fraction))
    service = Fraction(str(remaining_service_ratio))
    return 6 * (1 - phi) * density * (1 - service) / (1 - density)


def _expected_shared_lane_forcing(
    density_fraction: float,
    remaining_service_ratio: float,
) -> Fraction:
    density = Fraction(str(density_fraction))
    service = Fraction(str(remaining_service_ratio))
    return 6 * density * (1 - service) / (1 - density)


@dataclass(frozen=True, slots=True)
class SusceptibilityCondition:
    """One of the twelve fixed physical conditions, independent of solver grid."""

    condition_id: str
    planned_feedback_passage_share: float
    density_fraction: float
    event_id: str
    remaining_service_ratio: float
    source_arrival_rate: float
    chi_numerator: int
    chi_denominator: int

    def __post_init__(self) -> None:
        if self.planned_feedback_passage_share not in PLANNED_FEEDBACK_PASSAGE_SHARES:
            raise ValueError("planned_feedback_passage_share must be 0.0 or 0.5")
        if self.density_fraction not in DENSITY_FRACTIONS:
            raise ValueError("density_fraction must be 0.3 or 0.4")
        if self.event_id not in EVENT_IDS:
            raise ValueError("event_id must be NO_EVENT, PARTIAL or FULL")
        if self.remaining_service_ratio != _EVENT_SERVICE[self.event_id]:
            raise ValueError("remaining_service_ratio disagrees with event_id")
        expected_id = _expected_condition_id(
            self.planned_feedback_passage_share, self.density_fraction, self.event_id
        )
        if self.condition_id != expected_id:
            raise ValueError("condition_id disagrees with the fixed physical coordinates")
        expected_arrival = (
            1.0 - self.planned_feedback_passage_share
        ) * self.density_fraction
        if not math.isclose(self.source_arrival_rate, expected_arrival, abs_tol=1.0e-15):
            raise ValueError("source_arrival_rate disagrees with stationary flow")
        if isinstance(self.chi_numerator, bool) or not isinstance(self.chi_numerator, int):
            raise TypeError("chi_numerator must be an integer")
        if isinstance(self.chi_denominator, bool) or not isinstance(self.chi_denominator, int):
            raise TypeError("chi_denominator must be an integer")
        if self.chi_denominator <= 0:
            raise ValueError("chi_denominator must be positive")
        observed_chi = Fraction(self.chi_numerator, self.chi_denominator)
        expected_chi = _expected_chi(
            self.planned_feedback_passage_share,
            self.density_fraction,
            self.remaining_service_ratio,
        )
        if observed_chi != expected_chi:
            raise ValueError("chi fraction disagrees with the fixed susceptibility coordinate")

    @property
    def chi(self) -> float:
        return float(Fraction(self.chi_numerator, self.chi_denominator))

    @property
    def shared_lane_forcing(self) -> Fraction:
        return _expected_shared_lane_forcing(
            self.density_fraction, self.remaining_service_ratio
        )

    @property
    def reference_condition_id(self) -> str:
        return _expected_condition_id(
            self.planned_feedback_passage_share, self.density_fraction, "NO_EVENT"
        )


@dataclass(frozen=True, slots=True)
class SusceptibilityRun:
    """A fixed physical condition evaluated on one of the two planned grids."""

    solver_grid_id: str
    condition: SusceptibilityCondition

    def __post_init__(self) -> None:
        if self.solver_grid_id not in GRID_IDS:
            raise ValueError("solver_grid_id must be G2 or G3")
        if not isinstance(self.condition, SusceptibilityCondition):
            raise TypeError("condition must be a SusceptibilityCondition")

    @property
    def run_id(self) -> str:
        return f"{self.solver_grid_id}_{self.condition.condition_id}"


@dataclass(frozen=True, slots=True)
class SusceptibilityInputs:
    run: SusceptibilityRun
    network: SynchronousNetworkCTM
    initial_densities: Mapping[str, NDArray[np.float64]]
    lane_counts: Mapping[str, int]
    arrival_rates: NDArray[np.float64]
    planned_source_volume: float


@dataclass(frozen=True, slots=True)
class SusceptibilityRunResult:
    inputs: SusceptibilityInputs
    simulation: queued_network.QueuedNetworkSimulationResult


@dataclass(frozen=True, slots=True)
class DemandRelativeServiceProfile:
    """Scale interval-mean event service to the stationary primary flow."""

    baseline_capacity_factor: float
    service_profile: IncidentCapacityProfile
    interval_duration: float

    def __post_init__(self) -> None:
        if not 0.0 < self.baseline_capacity_factor <= 1.0:
            raise ValueError("baseline_capacity_factor must lie in (0, 1]")
        if not isinstance(self.service_profile, IncidentCapacityProfile):
            raise TypeError("service_profile must be an IncidentCapacityProfile")
        if not math.isfinite(self.interval_duration) or self.interval_duration <= 0.0:
            raise ValueError("interval_duration must be finite and positive")

    def _cumulative_service_loss(self, time: float) -> float:
        profile = self.service_profile
        loss = 1.0 - profile.reduced_multiplier
        if time <= profile.onset:
            return 0.0
        plateau_duration = profile.clearance - profile.onset
        if time <= profile.clearance:
            return loss * (time - profile.onset)
        plateau_loss = loss * plateau_duration
        if time >= profile.recovery_end:
            return plateau_loss + 0.5 * loss * (
                profile.recovery_end - profile.clearance
            )
        recovery_duration = profile.recovery_end - profile.clearance
        elapsed = time - profile.clearance
        return plateau_loss + loss * (
            elapsed - elapsed * elapsed / (2.0 * recovery_duration)
        )

    def interval_mean_service_ratio(self, time: float) -> float:
        """Mean continuous service over the CTM interval starting at ``time``."""

        start = float(time)
        end = start + self.interval_duration
        profile = self.service_profile
        if end <= profile.onset:
            return 1.0
        if start >= profile.recovery_end:
            return 1.0
        if start >= profile.onset and end <= profile.clearance:
            return profile.reduced_multiplier
        if start >= profile.clearance and end <= profile.recovery_end:
            return profile(0.5 * (start + end))
        lost_area = self._cumulative_service_loss(end) - self._cumulative_service_loss(start)
        mean_service = 1.0 - lost_area / self.interval_duration
        if abs(mean_service) <= FLOW_COMPARISON_TOLERANCE:
            return 0.0
        if abs(mean_service - 1.0) <= FLOW_COMPARISON_TOLERANCE:
            return 1.0
        return mean_service

    def __call__(self, time: float) -> float:
        return self.baseline_capacity_factor * self.interval_mean_service_ratio(time)


def _condition_from_record(record: object) -> SusceptibilityCondition:
    if type(record) is not dict:
        raise ValueError("each fixed condition must be a JSON object")
    expected_keys = {
        "condition_id",
        "planned_feedback_passage_share",
        "density_fraction",
        "event_id",
        "remaining_service_ratio",
        "source_arrival_rate",
        "chi_numerator",
        "chi_denominator",
    }
    if set(record) != expected_keys:
        raise ValueError("a fixed-condition record has missing or extra fields")
    return SusceptibilityCondition(**record)


def load_fixed_conditions(path: Path = CONFIG_PATH) -> tuple[SusceptibilityCondition, ...]:
    """Load and verify the declarative twelve-condition design."""

    document = json.loads(path.read_text(encoding="utf-8"))
    if type(document) is not dict:
        raise ValueError("susceptibility configuration must be a JSON object")
    rows = document.get("fixed_conditions")
    if type(rows) is not list:
        raise ValueError("fixed_conditions must be a JSON array")
    conditions = tuple(_condition_from_record(record) for record in rows)
    expected_coordinates = tuple(
        (feedback, density, event)
        for feedback in PLANNED_FEEDBACK_PASSAGE_SHARES
        for density in DENSITY_FRACTIONS
        for event in EVENT_IDS
    )
    observed_coordinates = tuple(
        (
            condition.planned_feedback_passage_share,
            condition.density_fraction,
            condition.event_id,
        )
        for condition in conditions
    )
    if observed_coordinates != expected_coordinates:
        raise ValueError("fixed_conditions must contain the planned 2 x 2 x 3 matrix in order")

    grids = document.get("grids")
    if type(grids) is not list or len(grids) != len(GRID_IDS):
        raise ValueError("configuration must contain the two planned grids")
    observed_grids = tuple(
        (
            row.get("solver_grid_id"),
            row.get("cells_per_link"),
            row.get("time_step_free_flow_times"),
            row.get("steps_per_condition"),
        )
        for row in grids
        if type(row) is dict
    )
    expected_grids = tuple(
        (grid_id, *_GRID_PARAMETERS[grid_id]) for grid_id in GRID_IDS
    )
    if observed_grids != expected_grids:
        raise ValueError("grid definitions disagree with the fixed G2/G3 design")
    return conditions


def fixed_runs(path: Path = CONFIG_PATH) -> tuple[SusceptibilityRun, ...]:
    """Return all twenty-four planned executions without running a solver."""

    conditions = load_fixed_conditions(path)
    return tuple(
        SusceptibilityRun(grid_id, condition)
        for grid_id in GRID_IDS
        for condition in conditions
    )


def build_susceptibility_inputs(run: SusceptibilityRun) -> SusceptibilityInputs:
    """Construct one fixed CTM input without advancing the simulation."""

    if not isinstance(run, SusceptibilityRun):
        raise TypeError("run must be a SusceptibilityRun")
    cells, dt, steps = _GRID_PARAMETERS[run.solver_grid_id]
    condition = run.condition
    fd = TriangularFundamentalDiagram(
        free_flow_speed=1.0,
        congestion_wave_speed=1.0,
        jam_density=1.0,
    )
    endpoints = (
        (None, "A"),
        ("A", "B"),
        ("B", "C"),
        ("C", "A"),
        ("C", None),
    )
    links = tuple(
        NetworkLink(
            link_id=link_id,
            fd=fd,
            length=1.0,
            n_cells=cells,
            upstream_node=upstream,
            downstream_node=downstream,
        )
        for link_id, (upstream, downstream) in zip(LINK_ORDER, endpoints, strict=True)
    )
    profile = DemandRelativeServiceProfile(
        baseline_capacity_factor=2.0 * condition.density_fraction,
        service_profile=IncidentCapacityProfile(
            onset=EVENT_ONSET,
            clearance=CLEARANCE_START,
            recovery_end=RECOVERY_END,
            reduced_multiplier=condition.remaining_service_ratio,
        ),
        interval_duration=dt,
    )
    turning = (
        condition.planned_feedback_passage_share,
        1.0 - condition.planned_feedback_passage_share,
    )
    junctions = (
        NetworkJunction(
            node_id="A",
            node_type="priority_merge",
            incoming_links=("SOURCE", "FEEDBACK_RETURN"),
            outgoing_links=("UPSTREAM",),
            priorities=(1.0, 1.0),
        ),
        NetworkJunction(
            node_id="B",
            node_type="one_to_one",
            incoming_links=("UPSTREAM",),
            outgoing_links=("DOWNSTREAM",),
        ),
        NetworkJunction(
            node_id="C",
            node_type="full_fifo_diverge",
            incoming_links=("DOWNSTREAM",),
            outgoing_links=OUTPUT_ORDER,
            turning_ratios=turning,
            movement_capacity_factors=(1.0, profile),
        ),
    )
    source_rate = condition.source_arrival_rate
    network = SynchronousNetworkCTM(
        links=links,
        junctions=junctions,
        dt=dt,
        source_demands={"SOURCE": source_rate},
        sink_supplies={"PRIMARY_EXIT": 0.5},
        mass_balance_tolerance=MASS_RESIDUAL_LIMIT,
        require_acyclic=False,
    )
    density = condition.density_fraction
    steady_flow = {
        "SOURCE": source_rate,
        "UPSTREAM": density,
        "DOWNSTREAM": density,
        "FEEDBACK_RETURN": condition.planned_feedback_passage_share * density,
        "PRIMARY_EXIT": source_rate,
    }
    initial_densities = {
        link_id: np.full(cells, flow / fd.free_flow_speed, dtype=np.float64)
        for link_id, flow in steady_flow.items()
    }
    return SusceptibilityInputs(
        run=run,
        network=network,
        initial_densities=initial_densities,
        lane_counts={link_id: 1 for link_id in LINK_ORDER},
        arrival_rates=np.full((steps, 1, 1), source_rate, dtype=np.float64),
        planned_source_volume=source_rate * ANALYSIS_END,
    )


def run_susceptibility_case(run: SusceptibilityRun) -> SusceptibilityRunResult:
    """Run one fixed condition in memory; persistence belongs to a later runner."""

    inputs = build_susceptibility_inputs(run)
    simulation = queued_network.run_queued_synchronous_network(
        inputs.network,
        inputs.initial_densities,
        source_link_ids=SOURCE_IDS,
        sink_link_ids=SINK_IDS,
        class_ids=CLASS_IDS,
        lane_counts=inputs.lane_counts,
        initial_queues=np.zeros((1, 1), dtype=np.float64),
        arrival_rates=inputs.arrival_rates,
        start_time=0.0,
    )
    return SusceptibilityRunResult(inputs=inputs, simulation=simulation)


def _boundary_index(times: NDArray[np.float64], target: float) -> int:
    hits = np.flatnonzero(np.abs(times - target) <= FLOW_COMPARISON_TOLERANCE)
    if hits.size != 1:
        raise ValueError(f"simulation time axis does not contain {target:g}")
    return int(hits[0])


def nominal_primary_service_deficit(condition: SusceptibilityCondition) -> float:
    """Continuous-time primary-flow loss implied by the fixed service profile."""

    if not isinstance(condition, SusceptibilityCondition):
        raise TypeError("condition must be a SusceptibilityCondition")
    equivalent_full_loss_duration = 6.0 * (1.0 - condition.remaining_service_ratio)
    return condition.source_arrival_rate * equivalent_full_loss_duration


def _activation_summary(
    times: NDArray[np.float64], flags: NDArray[np.bool_]
) -> dict[str, float | bool | None]:
    if flags.shape != (len(times) - 1,):
        raise ValueError("activation flags must have one value per time interval")
    interval_durations = np.diff(times)
    runs: list[tuple[int, int, float]] = []
    start: int | None = None
    for index, active in enumerate(flags):
        if active and start is None:
            start = index
        if start is not None and (not active or index == len(flags) - 1):
            end = index if not active else index + 1
            runs.append((start, end, float(np.sum(interval_durations[start:end]))))
            start = None
    persistent = next(
        (
            run
            for run in runs
            if run[2] + FLOW_COMPARISON_TOLERANCE >= MINIMUM_PERSISTENT_DURATION
        ),
        None,
    )
    return {
        "first_onset_after_event_tf": (
            None if not runs else float((times[runs[0][0]] - EVENT_ONSET) / FREE_FLOW_TIME)
        ),
        "first_persistent_onset_after_event_tf": (
            None
            if persistent is None
            else float((times[persistent[0]] - EVENT_ONSET) / FREE_FLOW_TIME)
        ),
        "longest_continuous_duration_tf": max(
            (run[2] / FREE_FLOW_TIME for run in runs), default=0.0
        ),
        "total_duration_tf": float(np.sum(interval_durations[flags]) / FREE_FLOW_TIME),
        "persistent": persistent is not None,
    }


def _constraint_flags(
    result: SusceptibilityRunResult,
) -> dict[str, NDArray[np.bool_]]:
    simulation = result.simulation
    densities = simulation.link_densities
    fluxes = simulation.network_result.link_fluxes
    fd = result.inputs.network.links[0].fd

    source_demand = np.asarray(fd.demand(densities["SOURCE"][:-1, -1]))
    return_demand = np.asarray(fd.demand(densities["FEEDBACK_RETURN"][:-1, -1]))
    upstream_supply = np.asarray(fd.supply(densities["UPSTREAM"][:-1, 0]))
    actual_a = fluxes["SOURCE"][:, -1] + fluxes["FEEDBACK_RETURN"][:, -1]
    total_a_demand = source_demand + return_demand
    a_flags = (total_a_demand > upstream_supply + FLOW_COMPARISON_TOLERANCE) & (
        np.abs(actual_a - upstream_supply) <= FLOW_COMPARISON_TOLERANCE
    )

    upstream_demand = np.asarray(fd.demand(densities["UPSTREAM"][:-1, -1]))
    downstream_supply = np.asarray(fd.supply(densities["DOWNSTREAM"][:-1, 0]))
    actual_b = fluxes["DOWNSTREAM"][:, 0]
    b_flags = (upstream_demand > downstream_supply + FLOW_COMPARISON_TOLERANCE) & (
        np.abs(actual_b - downstream_supply) <= FLOW_COMPARISON_TOLERANCE
    )
    return {
        "B": np.asarray(b_flags, dtype=bool),
        "A": np.asarray(a_flags, dtype=bool),
    }


def _constraint_summaries(
    result: SusceptibilityRunResult,
) -> dict[str, dict[str, float | bool | None]]:
    times = result.simulation.times
    start = _boundary_index(times, EVENT_ONSET)
    end = _boundary_index(times, ANALYSIS_END)
    flags = _constraint_flags(result)
    return {
        node: _activation_summary(times[start : end + 1], values[start:end])
        for node, values in flags.items()
    }


def _cascade_classification(
    summaries: Mapping[str, Mapping[str, float | bool | None]],
) -> str:
    b = summaries["B"]
    a = summaries["A"]
    b_persistent = bool(b["persistent"])
    a_persistent = bool(a["persistent"])
    if not b_persistent and not a_persistent:
        return "K0"
    if b_persistent and not a_persistent:
        return "K1"
    if a_persistent and not b_persistent:
        return "UNORDERED_A_ONLY"
    b_start = b["first_persistent_onset_after_event_tf"]
    a_start = a["first_persistent_onset_after_event_tf"]
    if not isinstance(b_start, float) or not isinstance(a_start, float):
        raise ValueError("persistent receiving constraints require finite onset times")
    if a_start > b_start + FLOW_COMPARISON_TOLERANCE:
        return "K2"
    if abs(a_start - b_start) <= FLOW_COMPARISON_TOLERANCE:
        return "UNORDERED_SIMULTANEOUS"
    return "UNORDERED_A_BEFORE_B"


def _source_backlog_summary(
    result: SusceptibilityRunResult,
) -> dict[str, float | bool | None]:
    times = result.simulation.times
    start = _boundary_index(times, EVENT_ONSET)
    end = _boundary_index(times, ANALYSIS_END)
    queue_active = result.simulation.queues[start:end, 0, 0] > FLOW_COMPARISON_TOLERANCE
    return _activation_summary(times[start : end + 1], queue_active)


def _minimum_remaining_storage_fraction(
    result: SusceptibilityRunResult,
    link_id: str,
    endpoint: float,
) -> float:
    times = result.simulation.times
    start = _boundary_index(times, EVENT_ONSET)
    end = _boundary_index(times, endpoint)
    link = next(link for link in result.inputs.network.links if link.link_id == link_id)
    densities = result.simulation.link_densities[link_id][start : end + 1]
    remaining = np.sum(link.fd.jam_density - densities, axis=1) * link.dx
    capacity = link.fd.jam_density * link.length
    return float(np.min(remaining / capacity))


def _remaining_storage_at_onset(
    result: SusceptibilityRunResult,
    link_id: str,
) -> float:
    index = _boundary_index(result.simulation.times, EVENT_ONSET)
    link = next(link for link in result.inputs.network.links if link.link_id == link_id)
    density = result.simulation.link_densities[link_id][index]
    return float(np.sum(link.fd.jam_density - density) * link.dx)


def _cumulative_primary_exit(
    result: SusceptibilityRunResult,
    endpoint: float,
) -> float:
    times = result.simulation.times
    start = _boundary_index(times, EVENT_ONSET)
    end = _boundary_index(times, endpoint)
    primary_index = SINK_IDS.index("PRIMARY_EXIT")
    rates = result.simulation.sink_discharge_rates[start:end, primary_index, 0]
    return float(np.dot(rates, np.diff(times[start : end + 1])))


def _system_vehicle_time(
    result: SusceptibilityRunResult,
    endpoint: float,
) -> float:
    times = result.simulation.times
    start = _boundary_index(times, EVENT_ONSET)
    end = _boundary_index(times, endpoint)
    system_count = (
        result.simulation.reconstructed_network_mass[start : end + 1]
        + result.simulation.queues[start : end + 1, 0, 0]
    )
    return float(np.trapezoid(system_count, x=times[start : end + 1]))


def _mass_residual_maximum(result: SusceptibilityRunResult) -> float:
    simulation = result.simulation
    return max(
        float(np.max(np.abs(simulation.augmented_mass_ledger.step_residuals))),
        float(np.max(np.abs(simulation.augmented_mass_ledger.cumulative_residuals))),
        float(np.max(np.abs(simulation.solver_independent_mass_difference))),
    )


def _pairing_reasons(
    event: SusceptibilityRunResult,
    reference: SusceptibilityRunResult,
) -> list[str]:
    event_run = event.inputs.run
    reference_run = reference.inputs.run
    reasons: list[str] = []
    if reference_run.condition.event_id != "NO_EVENT":
        reasons.append("REFERENCE_IS_NOT_NO_EVENT")
    if event_run.solver_grid_id != reference_run.solver_grid_id:
        reasons.append("SOLVER_GRID_MISMATCH")
    if (
        event_run.condition.planned_feedback_passage_share
        != reference_run.condition.planned_feedback_passage_share
        or event_run.condition.density_fraction != reference_run.condition.density_fraction
    ):
        reasons.append("PHYSICAL_COORDINATE_MISMATCH")
    return reasons


def _pre_event_state_equal(
    event: SusceptibilityRunResult,
    reference: SusceptibilityRunResult,
) -> bool:
    event_index = _boundary_index(event.simulation.times, EVENT_ONSET)
    reference_index = _boundary_index(reference.simulation.times, EVENT_ONSET)
    return all(
        np.array_equal(
            event.simulation.link_densities[link_id][event_index],
            reference.simulation.link_densities[link_id][reference_index],
        )
        for link_id in LINK_ORDER
    ) and np.array_equal(
        event.simulation.queues[event_index], reference.simulation.queues[reference_index]
    )


def _condition_payload(condition: SusceptibilityCondition) -> dict[str, Any]:
    return {
        "condition_id": condition.condition_id,
        "reference_condition_id": condition.reference_condition_id,
        "planned_feedback_passage_share": condition.planned_feedback_passage_share,
        "density_fraction": condition.density_fraction,
        "event_id": condition.event_id,
        "remaining_service_ratio": condition.remaining_service_ratio,
        "source_arrival_rate": condition.source_arrival_rate,
        "chi": {
            "name": "NOMINAL_PRIMARY_EXIT_DEFICIT_TO_DOWNSTREAM_STORAGE",
            "numerator": condition.chi_numerator,
            "denominator": condition.chi_denominator,
            "value": condition.chi,
        },
        "shared_lane_forcing": {
            "numerator": condition.shared_lane_forcing.numerator,
            "denominator": condition.shared_lane_forcing.denominator,
            "value": float(condition.shared_lane_forcing),
        },
    }


def build_compact_result(
    event: SusceptibilityRunResult,
    reference: SusceptibilityRunResult,
) -> dict[str, Any]:
    """Construct JSON-ready diagnostics and primary observables, without trajectories."""

    if not isinstance(event, SusceptibilityRunResult) or not isinstance(
        reference, SusceptibilityRunResult
    ):
        raise TypeError("event and reference must be SusceptibilityRunResult objects")
    condition = event.inputs.run.condition
    pairing_reasons = _pairing_reasons(event, reference)
    technical_reasons = list(pairing_reasons)
    pre_event_equal: bool | None = None
    if not pairing_reasons:
        pre_event_equal = _pre_event_state_equal(event, reference)
        if not pre_event_equal:
            technical_reasons.append("PRE_EVENT_STATE_MISMATCH")
    event_residual = _mass_residual_maximum(event)
    reference_residual = _mass_residual_maximum(reference)
    if event_residual > MASS_RESIDUAL_LIMIT:
        technical_reasons.append("EVENT_MASS_RESIDUAL_EXCEEDS_LIMIT")
    if reference_residual > MASS_RESIDUAL_LIMIT:
        technical_reasons.append("REFERENCE_MASS_RESIDUAL_EXCEEDS_LIMIT")

    cells, _, steps = _GRID_PARAMETERS[event.inputs.run.solver_grid_id]
    compact: dict[str, Any] = {
        "schema_version": "M-CORE-EVENT-PROPAGATION-SUSCEPTIBILITY-COMPACT-v0.1",
        "run_id": event.inputs.run.run_id,
        "solver_grid_id": event.inputs.run.solver_grid_id,
        "condition": _condition_payload(condition),
        "schedule_free_flow_times": {
            "onset": EVENT_ONSET,
            "clearance_start": CLEARANCE_START,
            "recovery_end": RECOVERY_END,
            "endpoints": list(ENDPOINTS),
            "nominal_primary_service_deficit": nominal_primary_service_deficit(condition),
        },
        "budget": {
            "network_steps": steps,
            "cell_updates": steps * cells * len(LINK_ORDER),
        },
        "technical_validity": {
            "status": "VALID" if not technical_reasons else "TECHNICALLY_INVALID",
            "reasons": technical_reasons,
            "pre_event_state_equal": pre_event_equal,
            "mass_residual_limit": MASS_RESIDUAL_LIMIT,
            "event_mass_residual_max_abs": event_residual,
            "reference_mass_residual_max_abs": reference_residual,
        },
        "baseline": None,
        "observables": None,
        "event_increment_interpretable": False,
    }
    if pairing_reasons:
        return compact

    baseline_constraints = _constraint_summaries(reference)
    baseline_backlog = _source_backlog_summary(reference)
    baseline_reasons = []
    if any(values["persistent"] for values in baseline_constraints.values()):
        baseline_reasons.append("PERSISTENT_NO_EVENT_RECEIVING_CONSTRAINT")
    if baseline_backlog["persistent"]:
        baseline_reasons.append("PERSISTENT_NO_EVENT_SOURCE_BACKLOG")
    baseline_status = "STABLE" if not baseline_reasons else "BASELINE_UNSTABLE"
    compact["baseline"] = {
        "status": baseline_status,
        "reasons": baseline_reasons,
        "receiving_constraints": baseline_constraints,
        "source_backlog": baseline_backlog,
    }

    onset_storage = _remaining_storage_at_onset(reference, "DOWNSTREAM")
    primary_deficit: dict[str, Any] = {}
    storage: dict[str, Any] = {}
    system_time: dict[str, Any] = {}
    for endpoint in ENDPOINTS:
        endpoint_key = f"{int(endpoint)}_tf"
        raw_deficit = _cumulative_primary_exit(reference, endpoint) - _cumulative_primary_exit(
            event, endpoint
        )
        primary_deficit[endpoint_key] = {
            "raw_vehicle_units": raw_deficit,
            "normalized_by_downstream_onset_storage": raw_deficit / onset_storage,
        }
        storage[endpoint_key] = {
            link_id: _minimum_remaining_storage_fraction(event, link_id, endpoint)
            for link_id in ("DOWNSTREAM", "UPSTREAM")
        }
        raw_system_increment = _system_vehicle_time(event, endpoint) - _system_vehicle_time(
            reference, endpoint
        )
        denominator = event.inputs.planned_source_volume * FREE_FLOW_TIME
        system_time[endpoint_key] = {
            "raw_vehicle_time_units": raw_system_increment,
            "normalized_by_planned_source_volume_tf": raw_system_increment / denominator,
        }
    event_constraints = _constraint_summaries(event)
    compact["observables"] = {
        "primary_exit_deficit": primary_deficit,
        "minimum_remaining_storage_fraction": storage,
        "receiving_constraints": event_constraints,
        "source_backlog": _source_backlog_summary(event),
        "system_vehicle_time_increment": system_time,
        "secondary_cascade_classification": _cascade_classification(event_constraints),
    }
    compact["event_increment_interpretable"] = bool(
        not technical_reasons and baseline_status == "STABLE"
    )
    return compact


def _effect_sign(value: float) -> int:
    if value > FLOW_COMPARISON_TOLERANCE:
        return 1
    if value < -FLOW_COMPARISON_TOLERANCE:
        return -1
    return 0


def compare_grid_results(
    g2_event: SusceptibilityRunResult,
    g2_reference: SusceptibilityRunResult,
    g3_event: SusceptibilityRunResult,
    g3_reference: SusceptibilityRunResult,
) -> dict[str, Any]:
    """Compare planned grids without creating an adaptive refinement branch."""

    g2 = build_compact_result(g2_event, g2_reference)
    g3 = build_compact_result(g3_event, g3_reference)
    if g2["solver_grid_id"] != "G2" or g3["solver_grid_id"] != "G3":
        raise ValueError("compare_grid_results requires G2 inputs followed by G3 inputs")
    if g2["condition"]["condition_id"] != g3["condition"]["condition_id"]:
        raise ValueError("G2 and G3 must evaluate the same physical condition")

    technical_valid = all(
        compact["technical_validity"]["status"] == "VALID" for compact in (g2, g3)
    )
    baseline_stable = technical_valid and all(
        compact["baseline"] is not None and compact["baseline"]["status"] == "STABLE"
        for compact in (g2, g3)
    )
    qualitative_checks: dict[str, bool] = {}
    if technical_valid:
        qualitative_checks["cascade_classification_agrees"] = (
            g2["observables"]["secondary_cascade_classification"]
            == g3["observables"]["secondary_cascade_classification"]
        )
        for family in ("primary_exit_deficit", "system_vehicle_time_increment"):
            value_key = (
                "normalized_by_downstream_onset_storage"
                if family == "primary_exit_deficit"
                else "normalized_by_planned_source_volume_tf"
            )
            for endpoint in ("48_tf", "60_tf"):
                qualitative_checks[f"{family}_{endpoint}_direction_agrees"] = _effect_sign(
                    g2["observables"][family][endpoint][value_key]
                ) == _effect_sign(g3["observables"][family][endpoint][value_key])

    if not technical_valid:
        status = "TECHNICALLY_INVALID"
    elif not baseline_stable:
        status = "BASELINE_UNSTABLE"
    elif all(qualitative_checks.values()):
        status = "QUALITATIVELY_CONSISTENT"
    else:
        status = "QUALITATIVELY_INCONSISTENT"
    return {
        "condition_id": g2["condition"]["condition_id"],
        "status": status,
        "qualitative_checks": qualitative_checks,
        "continuous_observables_by_grid": {
            "G2": g2["observables"],
            "G3": g3["observables"],
        },
        "numerical_convergence_claimed": False,
        "extra_grid_authorized": False,
    }


__all__ = [
    "ANALYSIS_END",
    "CLASS_IDS",
    "CLEARANCE_START",
    "CONFIG_PATH",
    "DENSITY_FRACTIONS",
    "DemandRelativeServiceProfile",
    "ENDPOINTS",
    "EVENT_IDS",
    "EVENT_ONSET",
    "GRID_IDS",
    "LINK_ORDER",
    "MASS_RESIDUAL_LIMIT",
    "MINIMUM_PERSISTENT_DURATION",
    "NODE_ORDER",
    "OUTPUT_ORDER",
    "PLANNED_FEEDBACK_PASSAGE_SHARES",
    "PRIMARY_ENDPOINT",
    "RECOVERY_END",
    "REMAINING_SERVICE_RATIOS",
    "SINK_IDS",
    "SOURCE_IDS",
    "SusceptibilityCondition",
    "SusceptibilityInputs",
    "SusceptibilityRun",
    "SusceptibilityRunResult",
    "build_compact_result",
    "build_susceptibility_inputs",
    "compare_grid_results",
    "fixed_runs",
    "load_fixed_conditions",
    "nominal_primary_service_deficit",
    "run_susceptibility_case",
]

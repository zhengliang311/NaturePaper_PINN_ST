"""Prospective no-event design under SUMO's default internal-link model.

This module is SUMO-free.  It consumes only the four strict service-boundary
observations produced by the fresh internal-links calibration and preserves
their set-valued meaning: the two green times bound the target service, but
neither interpolation nor a unique continuous-route capacity is inferred.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Mapping, Sequence

from cascade_pinn.sumo import event_propagation_internal_links_witness_v01 as witness
from cascade_pinn.sumo import event_propagation_physical_recalibration_v01 as prior


DESIGN_ID = "M_CORE_EVENT_PROPAGATION_INTERNAL_LINKS_NO_EVENT_V01"
REQUIRED_SERVER_ACKNOWLEDGEMENT = (
    "RUN_M_CORE_INTERNAL_LINKS_NO_EVENT_ON_DECLARED_LINUX_SERVER"
)
REQUIRED_SUMO_HOME = witness.REQUIRED_SUMO_HOME
REQUIRED_SERVICE_CALIBRATION_DESIGN_ID = (
    "M_CORE_EVENT_PROPAGATION_INTERNAL_LINKS_SERVICE_CALIBRATION_V01"
)
REQUIRED_SERVICE_CALIBRATION_STATUS = (
    "INTERNAL_LINKS_SERVICE_CALIBRATION_CHARACTERIZED"
)

STEP_SECONDS = prior.STEP_SECONDS
ANALYSIS_END_SECONDS = prior.NETWORK_END_SECONDS
ANALYSIS_STEPS_PER_RUN = prior.NETWORK_STEPS_PER_RUN
MAXIMUM_PASSAGE_CLOSURE_TAIL_SECONDS = 10.0
MAXIMUM_PASSAGE_CLOSURE_TAIL_STEPS = round(
    MAXIMUM_PASSAGE_CLOSURE_TAIL_SECONDS / STEP_SECONDS
)
MAXIMUM_STEPS_PER_RUN = (
    ANALYSIS_STEPS_PER_RUN + MAXIMUM_PASSAGE_CLOSURE_TAIL_STEPS
)
MAXIMUM_RUN_END_SECONDS = (
    ANALYSIS_END_SECONDS + MAXIMUM_PASSAGE_CLOSURE_TAIL_SECONDS
)
RUN_COUNT = 4
MAXIMUM_SUMO_STEPS = RUN_COUNT * MAXIMUM_STEPS_PER_RUN
MAXIMUM_SIGNAL_COMMANDS = MAXIMUM_SUMO_STEPS
MAXIMUM_SIGNAL_READBACKS = MAXIMUM_SUMO_STEPS

TARGET_FEEDBACK_SHARES = prior.TARGET_FEEDBACK_SHARES
TARGET_SERVICE_VEHICLES_PER_CYCLE_BY_PHI = (
    prior.TARGET_SERVICE_VEHICLES_PER_CYCLE_BY_PHI
)
BASELINE_WINDOW_START_SECONDS = prior.BASELINE_WINDOW_START_SECONDS
ANALYSIS_WINDOW_START_SECONDS = prior.EVENT_ONSET_SECONDS
MINIMUM_PERSISTENT_SECONDS = prior.MINIMUM_PERSISTENT_SECONDS
STOPPED_SPEED_MPS = prior.STOPPED_SPEED_MPS
UPSTREAM_BOUNDARY_ZONE_METERS = prior.UPSTREAM_BOUNDARY_ZONE_METERS
YELLOW_SECONDS = prior.YELLOW_SECONDS
TLS_ID = prior.TLS_ID

EXPECTED_SERVICE_BOUNDARIES = {
    0.0: {
        "LOWER": {
            "point_id": "g18",
            "primary_green_seconds": 3.6,
            "service_vehicles_per_cycle": 1.0,
        },
        "UPPER": {
            "point_id": "g19",
            "primary_green_seconds": 3.8,
            "service_vehicles_per_cycle": 1.5,
        },
    },
    0.5: {
        "LOWER": {
            "point_id": "g04",
            "primary_green_seconds": 0.8,
            "service_vehicles_per_cycle": 0.5,
        },
        "UPPER": {
            "point_id": "g05",
            "primary_green_seconds": 1.0,
            "service_vehicles_per_cycle": 1.0,
        },
    },
}


class EnvelopeSide(str, Enum):
    LOWER = "LOWER"
    UPPER = "UPPER"


@dataclass(frozen=True)
class ServiceBoundary:
    point_id: str
    primary_green_seconds: float
    observed_service_vehicles_per_cycle: float


@dataclass(frozen=True)
class NoEventCase:
    planned_feedback_share: float
    side: EnvelopeSide
    boundary: ServiceBoundary

    @property
    def case_id(self) -> str:
        return (
            f"PHI{int(round(100 * self.planned_feedback_share)):03d}_"
            f"D030_INTERNAL_LINKS_NO_EVENT_{self.side.value}"
        )


@dataclass(frozen=True)
class ActiveInternalPassage:
    vehicle_id: str
    ordinal: int
    from_lane_id: str
    via_lane_id: str
    to_lane_id: str
    a_entry_owner: str | None

    @property
    def movement_id(self) -> str:
        return f"{self.from_lane_id}->{self.to_lane_id}"


class InternalPassageAccountingError(ValueError):
    """A critical internal-lane transition cannot be paired unambiguously."""


class InternalPassageTracker:
    """Track entry-to-exit closure for every compiled internal via lane.

    A-junction ownership is intentionally passage scoped.  Leaving A's
    internal lanes clears the cached SOURCE/RETURN_IN owner, so a later return
    traversal by the same vehicle is attributed from its new external entry.
    """

    def __init__(
        self,
        via_contract: Mapping[str, Mapping[str, str]],
        a_internal_lane_ids: Sequence[str],
        atomic_external_pair_via_lane_ids: Sequence[str] = (),
    ) -> None:
        self._contract = {
            str(via): {
                "from_lane_id": str(row["from_lane_id"]),
                "to_lane_id": str(row["to_lane_id"]),
            }
            for via, row in via_contract.items()
        }
        self._internal_lanes = set(self._contract)
        self._a_internal_lanes = set(a_internal_lane_ids)
        self._atomic_external_pair_vias = set(
            atomic_external_pair_via_lane_ids
        )
        if not self._a_internal_lanes <= self._internal_lanes:
            raise InternalPassageAccountingError(
                "A internal lanes are absent from the compiled via contract"
            )
        if not self._atomic_external_pair_vias <= self._internal_lanes:
            raise InternalPassageAccountingError(
                "atomic external-pair vias are absent from the compiled contract"
            )
        self._via_by_external_pair: dict[tuple[str, str], str] = {}
        for via, row in self._contract.items():
            pair = (row["from_lane_id"], row["to_lane_id"])
            if pair in self._via_by_external_pair:
                raise InternalPassageAccountingError(
                    f"external lane pair maps ambiguously to internal vias: {pair}"
                )
            self._via_by_external_pair[pair] = via
        self.previous_lane_by_vehicle: dict[str, str] = {}
        self.a_owner_by_vehicle: dict[str, str] = {}
        self.active_by_vehicle: dict[str, ActiveInternalPassage] = {}
        self.ordinal_by_vehicle: dict[str, int] = {}
        self.started_by_movement: dict[str, int] = {}
        self.completed_by_movement: dict[str, int] = {}
        self.atomic_completed_by_movement: dict[str, int] = {}
        self.a_started_by_owner = {"SOURCE": 0, "RETURN_IN": 0}
        self.a_completed_by_owner = {"SOURCE": 0, "RETURN_IN": 0}
        self._close_existing_only = False
        self.analysis_boundary_pending_count: int | None = None
        self.analysis_boundary_passage_keys: frozenset[tuple[str, int]] = frozenset()
        self.analysis_boundary_passages_completed_in_tail = 0
        self.post_analysis_new_internal_entries_ignored = 0

    @property
    def pending_count(self) -> int:
        return len(self.active_by_vehicle)

    def _start(self, vehicle_id: str, previous_lane: str, via_lane: str) -> None:
        if vehicle_id in self.active_by_vehicle:
            raise InternalPassageAccountingError(
                f"{vehicle_id} began a second internal passage before closure"
            )
        contract = self._contract[via_lane]
        if previous_lane != contract["from_lane_id"]:
            raise InternalPassageAccountingError(
                f"{vehicle_id} entered {via_lane} from unexpected lane {previous_lane}"
            )
        prior_owner = self.a_owner_by_vehicle.get(vehicle_id)
        owner = witness.current_internal_passage_owner(
            previous_lane,
            via_lane,
            prior_owner,
            self._a_internal_lanes,
        )
        if via_lane in self._a_internal_lanes and owner is None:
            raise InternalPassageAccountingError(
                f"{vehicle_id} has no passage-scoped owner at junction A"
            )
        ordinal = self.ordinal_by_vehicle.get(vehicle_id, 0) + 1
        self.ordinal_by_vehicle[vehicle_id] = ordinal
        passage = ActiveInternalPassage(
            vehicle_id=vehicle_id,
            ordinal=ordinal,
            from_lane_id=previous_lane,
            via_lane_id=via_lane,
            to_lane_id=contract["to_lane_id"],
            a_entry_owner=owner,
        )
        self.active_by_vehicle[vehicle_id] = passage
        self.started_by_movement[passage.movement_id] = (
            self.started_by_movement.get(passage.movement_id, 0) + 1
        )
        if owner is not None:
            self.a_owner_by_vehicle[vehicle_id] = owner
            self.a_started_by_owner[owner] += 1

    def _complete(
        self, vehicle_id: str, current_lane: str
    ) -> ActiveInternalPassage:
        passage = self.active_by_vehicle.get(vehicle_id)
        if passage is None:
            raise InternalPassageAccountingError(
                f"{vehicle_id} exited an internal lane without an active passage"
            )
        if current_lane != passage.to_lane_id:
            raise InternalPassageAccountingError(
                f"{vehicle_id} exited {passage.via_lane_id} to {current_lane}, "
                f"expected {passage.to_lane_id}"
            )
        self.active_by_vehicle.pop(vehicle_id)
        self.completed_by_movement[passage.movement_id] = (
            self.completed_by_movement.get(passage.movement_id, 0) + 1
        )
        if passage.a_entry_owner is not None:
            self.a_completed_by_owner[passage.a_entry_owner] += 1
            self.a_owner_by_vehicle.pop(vehicle_id, None)
        return passage

    def _observe_atomic_external_crossing(
        self, vehicle_id: str, previous_lane: str, current_lane: str
    ) -> bool:
        """Pair a short via crossed wholly between two 0.2 s observations."""

        via = self._via_by_external_pair.get((previous_lane, current_lane))
        if via is None:
            return False
        if via not in self._atomic_external_pair_vias:
            raise InternalPassageAccountingError(
                f"{vehicle_id} skipped stepwise-observable internal lane {via}"
            )
        self._start(vehicle_id, previous_lane, via)
        passage = self._complete(vehicle_id, current_lane)
        self.atomic_completed_by_movement[passage.movement_id] = (
            self.atomic_completed_by_movement.get(passage.movement_id, 0) + 1
        )
        return True

    def begin_close_existing_only(self) -> None:
        """Freeze the active set at the analysis boundary.

        Subsequent observations close only these right-censored passages.
        New post-analysis entries remain outside both the scientific horizon
        and the closure target, so continuing traffic cannot create a moving
        all-network-empty stopping condition.
        """

        if self._close_existing_only:
            raise InternalPassageAccountingError(
                "close-existing-only mode was already started"
            )
        self._close_existing_only = True
        self.analysis_boundary_pending_count = self.pending_count
        self.analysis_boundary_passage_keys = frozenset(
            (vehicle_id, passage.ordinal)
            for vehicle_id, passage in self.active_by_vehicle.items()
        )

    def _observe_close_existing_only(
        self, current_lane_by_vehicle: Mapping[str, str]
    ) -> None:
        current_ids = set(current_lane_by_vehicle)
        disappeared = set(self.active_by_vehicle) - current_ids
        if disappeared:
            raise InternalPassageAccountingError(
                "analysis-boundary vehicle disappeared before passage closure: "
                f"{sorted(disappeared)}"
            )

        for vehicle_id in tuple(self.active_by_vehicle):
            passage = self.active_by_vehicle[vehicle_id]
            if (
                vehicle_id,
                passage.ordinal,
            ) not in self.analysis_boundary_passage_keys:
                raise InternalPassageAccountingError(
                    "post-analysis passage entered the frozen closure cohort"
                )
            current_lane = str(current_lane_by_vehicle[vehicle_id])
            if current_lane == passage.via_lane_id:
                continue
            if current_lane == passage.to_lane_id:
                self._complete(vehicle_id, current_lane)
                self.analysis_boundary_passages_completed_in_tail += 1
                continue
            raise InternalPassageAccountingError(
                f"{vehicle_id} left frozen passage {passage.via_lane_id} "
                f"for {current_lane}, expected {passage.to_lane_id}"
            )

        # Count, but deliberately do not enroll, a new post-analysis entry.
        # It is outside the fixed scientific horizon and was not right-censored
        # at the boundary whose closure the optional tail exists to observe.
        for vehicle_id, current_lane in current_lane_by_vehicle.items():
            if vehicle_id in self.active_by_vehicle:
                continue
            previous_lane = self.previous_lane_by_vehicle.get(vehicle_id)
            if (
                current_lane in self._internal_lanes
                and previous_lane not in self._internal_lanes
            ):
                self.post_analysis_new_internal_entries_ignored += 1
            elif (
                previous_lane is not None
                and previous_lane not in self._internal_lanes
                and current_lane not in self._internal_lanes
                and previous_lane != current_lane
            ):
                via = self._via_by_external_pair.get(
                    (previous_lane, current_lane)
                )
                if via is None:
                    continue
                if via not in self._atomic_external_pair_vias:
                    raise InternalPassageAccountingError(
                        f"{vehicle_id} skipped stepwise-observable internal lane {via}"
                    )
                self.post_analysis_new_internal_entries_ignored += 1

        self.previous_lane_by_vehicle = {
            str(vehicle_id): str(lane_id)
            for vehicle_id, lane_id in current_lane_by_vehicle.items()
        }

    def observe(self, current_lane_by_vehicle: Mapping[str, str]) -> None:
        if self._close_existing_only:
            self._observe_close_existing_only(current_lane_by_vehicle)
            return
        current_ids = set(current_lane_by_vehicle)
        disappeared = set(self.previous_lane_by_vehicle) - current_ids
        still_active = disappeared & set(self.active_by_vehicle)
        if still_active:
            raise InternalPassageAccountingError(
                "vehicle disappeared before closing an internal passage: "
                f"{sorted(still_active)}"
            )
        for vehicle_id in disappeared:
            self.a_owner_by_vehicle.pop(vehicle_id, None)

        for vehicle_id, current_lane in current_lane_by_vehicle.items():
            previous_lane = self.previous_lane_by_vehicle.get(vehicle_id)
            previous_internal = previous_lane in self._internal_lanes
            current_internal = current_lane in self._internal_lanes
            if current_internal and not previous_internal:
                if previous_lane is None:
                    raise InternalPassageAccountingError(
                        f"{vehicle_id} first appeared on an internal lane"
                    )
                self._start(vehicle_id, previous_lane, current_lane)
            elif previous_internal and not current_internal:
                self._complete(vehicle_id, current_lane)
            elif current_internal:
                passage = self.active_by_vehicle.get(vehicle_id)
                if passage is None:
                    raise InternalPassageAccountingError(
                        f"{vehicle_id} occupies an internal lane without a passage"
                    )
                if current_lane != passage.via_lane_id:
                    raise InternalPassageAccountingError(
                        f"{vehicle_id} moved from {passage.via_lane_id} to "
                        f"unexpected internal lane {current_lane}"
                    )
            elif previous_lane is not None and previous_lane != current_lane:
                self._observe_atomic_external_crossing(
                    vehicle_id, previous_lane, current_lane
                )

            prior_owner = self.a_owner_by_vehicle.get(vehicle_id)
            owner = witness.current_internal_passage_owner(
                previous_lane,
                current_lane,
                prior_owner,
                self._a_internal_lanes,
            )
            if owner is None:
                self.a_owner_by_vehicle.pop(vehicle_id, None)
            else:
                self.a_owner_by_vehicle[vehicle_id] = owner

        self.previous_lane_by_vehicle = {
            str(vehicle_id): str(lane_id)
            for vehicle_id, lane_id in current_lane_by_vehicle.items()
        }

    def summary(self) -> dict[str, Any]:
        started = sum(self.started_by_movement.values())
        completed = sum(self.completed_by_movement.values())
        return {
            "analysis_scoped_internal_passages_started": started,
            "analysis_scoped_internal_passages_completed": completed,
            "passage_closure_mode": "CLOSE_ANALYSIS_BOUNDARY_ACTIVE_ONLY",
            "analysis_boundary_active_internal_passage_count": (
                self.analysis_boundary_pending_count
            ),
            "analysis_boundary_passages_completed_in_tail": (
                self.analysis_boundary_passages_completed_in_tail
            ),
            "pending_analysis_boundary_passage_count": (
                self.pending_count if self._close_existing_only else None
            ),
            "post_analysis_new_internal_entry_count_ignored": (
                self.post_analysis_new_internal_entries_ignored
            ),
            "passages_started_by_movement": dict(
                sorted(self.started_by_movement.items())
            ),
            "passages_completed_by_movement": dict(
                sorted(self.completed_by_movement.items())
            ),
            "atomic_external_pair_passages_completed_by_movement": dict(
                sorted(self.atomic_completed_by_movement.items())
            ),
            "A_passages_started_by_owner": dict(self.a_started_by_owner),
            "A_passages_completed_by_owner": dict(self.a_completed_by_owner),
            "maximum_internal_passage_ordinal_by_vehicle": max(
                self.ordinal_by_vehicle.values(), default=0
            ),
            "all_analysis_scoped_passages_closed": (
                self.pending_count == 0 and started == completed
            ),
        }


def _require_exact_boundary_row(
    phi: float,
    side: EnvelopeSide,
    row: Mapping[str, Any],
) -> ServiceBoundary:
    expected = EXPECTED_SERVICE_BOUNDARIES[phi][side.value]
    checks = {
        "fresh": row.get("fresh_internal_links_calibration") is True,
        "passage_measure": row.get("passage_measure")
        == "APPROACH_TO_PRIMARY_INTERNAL_LANE",
        "technical": row.get("technically_valid") is True,
        "warnings": int(row.get("road_traffic_physical_warning_count", -1)) == 0,
        "point": row.get("point_id") == expected["point_id"],
        "green": float(row.get("primary_green_seconds", -1.0))
        == expected["primary_green_seconds"],
        "service": float(row.get("service_vehicles_per_cycle", -1.0))
        == expected["service_vehicles_per_cycle"],
        "passage_closure": int(row.get("primary_internal_entries", -1))
        == int(row.get("completed_observed_primary_passages", -2)),
    }
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise ValueError(
            f"service boundary {phi:.1f}/{side.value} is not the fresh "
            f"internal-links observation: {failed}"
        )
    return ServiceBoundary(
        point_id=str(row["point_id"]),
        primary_green_seconds=float(row["primary_green_seconds"]),
        observed_service_vehicles_per_cycle=float(
            row["service_vehicles_per_cycle"]
        ),
    )


def no_event_case_matrix(
    service_summary: Mapping[str, Any],
) -> tuple[NoEventCase, ...]:
    """Build four arms from only the fresh, exact calibrated boundaries."""

    if service_summary.get("design_id") != REQUIRED_SERVICE_CALIBRATION_DESIGN_ID:
        raise ValueError("service evidence has the wrong design identity")
    if service_summary.get("status") != REQUIRED_SERVICE_CALIBRATION_STATUS:
        raise ValueError("fresh internal-links service calibration did not pass")
    if service_summary.get("service_brackets_available") is not True:
        raise ValueError("fresh internal-links service brackets are unavailable")
    selected = service_summary.get("selected_service_brackets")
    if not isinstance(selected, Mapping) or set(selected) != {"0.0", "0.5"}:
        raise ValueError("service evidence must contain exactly the two phi brackets")
    cases: list[NoEventCase] = []
    for phi in TARGET_FEEDBACK_SHARES:
        rows = selected[f"{phi:.1f}"]
        if not isinstance(rows, Mapping) or set(rows) != {"LOWER", "UPPER"}:
            raise ValueError(f"service evidence has an invalid bracket for phi={phi}")
        for side in EnvelopeSide:
            cases.append(
                NoEventCase(
                    planned_feedback_share=phi,
                    side=side,
                    boundary=_require_exact_boundary_row(phi, side, rows[side.value]),
                )
            )
    return tuple(cases)


def network_plain_xml_assets(planned_feedback_share: float) -> dict[str, str]:
    """Reuse the corrected A merge and yellow-bearing C programme."""

    return prior.network_plain_xml_assets(planned_feedback_share)


def build_vehicle_plans(planned_feedback_share: float):
    return prior.build_vehicle_plans(planned_feedback_share)


def commanded_signal_state(
    absolute_time_seconds: float, primary_green_seconds: float
) -> str:
    if absolute_time_seconds < 0.0:
        raise ValueError("simulation time must be nonnegative")
    if absolute_time_seconds < ANALYSIS_END_SECONDS - 1e-12:
        return prior.signal_state(absolute_time_seconds, primary_green_seconds)
    # The optional tail closes a passage already active at the analysis
    # boundary.  PRIMARY remains red, while RETURN keeps its unchanged green.
    return "Gr"


classify_diagnostic_lines = prior.classify_diagnostic_lines
classify_cascade = prior.classify_cascade
persistent_intervals = prior.persistent_intervals
classification_contract = prior.classification_contract


def assess_no_event_condition(result: Mapping[str, Any]) -> dict[str, Any]:
    passage = result.get("internal_passage_accounting", {})
    checks = {
        "technical_valid": result.get("technical_valid") is True,
        "all_analysis_scoped_passages_closed": passage.get(
            "all_analysis_scoped_passages_closed"
        )
        is True,
        "pre_event_class_is_K0": (
            result.get("pre_event_classification", {}).get("label") == "K0"
        ),
        "analysis_class_is_K0": (
            result.get("classification", {}).get("label") == "K0"
        ),
        "no_persistent_pre_event_source_queue": not bool(
            result.get("pre_event_source_queue_intervals")
        ),
        "no_persistent_analysis_source_queue": not bool(
            result.get("source_queue_intervals")
        ),
    }
    return {"passed": all(checks.values()), "checks": checks}


def terminal_decision(results: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    expected = {
        (phi, side.value) for phi in TARGET_FEEDBACK_SHARES for side in EnvelopeSide
    }
    by_key = {
        (float(row["planned_feedback_share"]), str(row["side"])): row
        for row in results
    }
    if len(results) != 4 or len(by_key) != 4 or set(by_key) != expected:
        return {
            "status": "INTERNAL_LINKS_NO_EVENT_MATRIX_INCOMPLETE",
            "future_event_design_eligible": False,
            "claim_authorized": False,
        }
    if any(row.get("technical_valid") is not True for row in by_key.values()):
        return {
            "status": "INTERNAL_LINKS_NO_EVENT_TECHNICAL_VALIDITY_FAILED",
            "future_event_design_eligible": False,
            "claim_authorized": False,
        }

    pair_states: dict[str, str] = {}
    for phi in TARGET_FEEDBACK_SHARES:
        lower = assess_no_event_condition(
            by_key[(phi, EnvelopeSide.LOWER.value)]
        )["passed"]
        upper = assess_no_event_condition(
            by_key[(phi, EnvelopeSide.UPPER.value)]
        )["passed"]
        if lower and upper:
            state = "K0_AT_BOTH_OBSERVED_SERVICE_BOUNDARIES"
        elif not lower and upper:
            state = "NO_EVENT_RESPONSE_SENSITIVE_TO_OBSERVED_SERVICE_BOUNDARY"
        elif lower and not upper:
            state = "NONMONOTONE_NO_EVENT_RESPONSE"
        else:
            state = "CONGESTION_AT_BOTH_OBSERVED_SERVICE_BOUNDARIES"
        pair_states[f"{phi:.1f}"] = state

    if set(pair_states.values()) == {"K0_AT_BOTH_OBSERVED_SERVICE_BOUNDARIES"}:
        status = "INTERNAL_LINKS_NO_EVENT_BASELINE_ADMISSIBLE"
        eligible = True
    elif "NONMONOTONE_NO_EVENT_RESPONSE" in pair_states.values():
        status = "INTERNAL_LINKS_NO_EVENT_NONMONOTONE"
        eligible = False
    elif "CONGESTION_AT_BOTH_OBSERVED_SERVICE_BOUNDARIES" in pair_states.values():
        status = "INTERNAL_LINKS_NO_EVENT_CONGESTION_PERSISTS"
        eligible = False
    else:
        status = "INTERNAL_LINKS_NO_EVENT_SERVICE_BOUNDARY_SENSITIVE"
        eligible = False
    return {
        "status": status,
        "pair_states": pair_states,
        "future_event_design_eligible": eligible,
        "claim_authorized": False,
    }


def planned_budget() -> dict[str, int]:
    # Across two arms per phi, planned route passages are 600 at A and 600 at C.
    return {
        "sumo_version_probe_invocations": 1,
        "netconvert_version_probe_invocations": 1,
        "network_compilation_invocations": 2,
        "traffic_run_count": RUN_COUNT,
        "analysis_sumo_steps": RUN_COUNT * ANALYSIS_STEPS_PER_RUN,
        "maximum_passage_closure_tail_steps": (
            RUN_COUNT * MAXIMUM_PASSAGE_CLOSURE_TAIL_STEPS
        ),
        "maximum_sumo_steps": MAXIMUM_SUMO_STEPS,
        "maximum_signal_commands": MAXIMUM_SIGNAL_COMMANDS,
        "maximum_signal_readbacks": MAXIMUM_SIGNAL_READBACKS,
        "maximum_active_vehicle_state_observations_upper_bound": 2_722_500,
        "planned_A_passages": 600,
        "planned_C_passages": 600,
    }


if MAXIMUM_STEPS_PER_RUN != 6050 or MAXIMUM_SUMO_STEPS != 24_200:
    raise AssertionError("the prospective no-event budget must remain 4 x 6050")


__all__ = [
    "ANALYSIS_END_SECONDS",
    "ANALYSIS_STEPS_PER_RUN",
    "ANALYSIS_WINDOW_START_SECONDS",
    "ActiveInternalPassage",
    "DESIGN_ID",
    "EnvelopeSide",
    "EXPECTED_SERVICE_BOUNDARIES",
    "InternalPassageAccountingError",
    "InternalPassageTracker",
    "MAXIMUM_RUN_END_SECONDS",
    "MAXIMUM_STEPS_PER_RUN",
    "MAXIMUM_SUMO_STEPS",
    "NoEventCase",
    "REQUIRED_SERVER_ACKNOWLEDGEMENT",
    "REQUIRED_SERVICE_CALIBRATION_DESIGN_ID",
    "REQUIRED_SERVICE_CALIBRATION_STATUS",
    "REQUIRED_SUMO_HOME",
    "RUN_COUNT",
    "ServiceBoundary",
    "STEP_SECONDS",
    "TARGET_FEEDBACK_SHARES",
    "TARGET_SERVICE_VEHICLES_PER_CYCLE_BY_PHI",
    "TLS_ID",
    "YELLOW_SECONDS",
    "assess_no_event_condition",
    "build_vehicle_plans",
    "classification_contract",
    "classify_cascade",
    "classify_diagnostic_lines",
    "commanded_signal_state",
    "network_plain_xml_assets",
    "no_event_case_matrix",
    "persistent_intervals",
    "planned_budget",
    "terminal_decision",
]

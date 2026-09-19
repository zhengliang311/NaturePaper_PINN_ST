"""Physical-network repair and post-yellow service recalibration design.

The module is SUMO-free.  It changes only the two microscopic specifications
that were contradicted by the prior stderr evidence: the merge at A and the
green-to-red transition at C.  Capacity is measured again; no value from the
earlier 51-point staircase is consumed here.
"""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from enum import Enum
from typing import Any, Mapping, Sequence

from cascade_pinn.sumo import event_propagation_service_envelope_v01 as network_base
from cascade_pinn.sumo import event_propagation_service_mapping_v01 as mapping_base
from cascade_pinn.sumo import recirculation_transfer_pilot_v01 as legacy


DESIGN_ID = "M_CORE_EVENT_PROPAGATION_PHYSICAL_RECALIBRATION_V01"
REQUIRED_SERVER_ACKNOWLEDGEMENT = (
    "RUN_M_CORE_PHYSICAL_RECALIBRATION_ON_DECLARED_LINUX_SERVER"
)
STEP_SECONDS = 0.2
SERVICE_CYCLE_SECONDS = 10.0
FREE_FLOW_SPEED_MPS = 5.0
DESIGN_DECELERATION_MPS2 = 3.0
REACTION_TIME_SECONDS = 1.0
RAW_YELLOW_SECONDS = REACTION_TIME_SECONDS + FREE_FLOW_SPEED_MPS / (
    2.0 * DESIGN_DECELERATION_MPS2
)
YELLOW_SECONDS = (
    math.ceil((RAW_YELLOW_SECONDS - 1e-12) / STEP_SECONDS) * STEP_SECONDS
)
if not math.isclose(YELLOW_SECONDS, 2.0, abs_tol=1e-12):
    raise AssertionError("the frozen yellow-time rule must yield 2.0 seconds")

TLS_ID = network_base.TLS_ID
TARGET_FEEDBACK_SHARES = network_base.TARGET_FEEDBACK_SHARES
TARGET_SERVICE_VEHICLES_PER_CYCLE_BY_PHI = {0.0: 1.25, 0.5: 0.625}

TECHNICAL_WITNESS_PHI = 0.5
TECHNICAL_WITNESS_GREEN_SECONDS = 1.0
TECHNICAL_WITNESS_END_SECONDS = 200.0
TECHNICAL_WITNESS_STEPS = 1000

CALIBRATION_WARMUP_SECONDS = 100.0
CALIBRATION_OBSERVATION_CYCLES = 120
CALIBRATION_END_SECONDS = 1300.0
CALIBRATION_STEPS_PER_RUN = 6500
CALIBRATION_GREEN_SECONDS = tuple(round(0.2 * index, 10) for index in range(1, 22))
CALIBRATION_RUN_COUNT = 21

NETWORK_END_SECONDS = network_base.RUN_END_SECONDS
NETWORK_STEPS_PER_RUN = network_base.STEPS_PER_RUN
NETWORK_RUN_COUNT = 4

MAXIMUM_RUN_COUNT = 26
MAXIMUM_SUMO_STEPS = 161_500

BASELINE_WINDOW_START_SECONDS = network_base.BASELINE_WINDOW_START_SECONDS
EVENT_ONSET_SECONDS = network_base.EVENT_ONSET_SECONDS
MINIMUM_PERSISTENT_SECONDS = network_base.MINIMUM_PERSISTENT_SECONDS
STOPPED_SPEED_MPS = network_base.STOPPED_SPEED_MPS
UPSTREAM_BOUNDARY_ZONE_METERS = network_base.UPSTREAM_BOUNDARY_ZONE_METERS

classify_cascade = legacy.classify_cascade
persistent_intervals = legacy.persistent_intervals
CascadeClassification = legacy.CascadeClassification


class EnvelopeSide(str, Enum):
    LOWER = "LOWER"
    UPPER = "UPPER"


@dataclass(frozen=True)
class CalibrationPoint:
    primary_green_seconds: float

    def __post_init__(self) -> None:
        if self.primary_green_seconds not in CALIBRATION_GREEN_SECONDS:
            raise ValueError("green duration is outside the frozen 21-point grid")

    @property
    def point_id(self) -> str:
        return f"g{round(self.primary_green_seconds / STEP_SECONDS):02d}"


@dataclass(frozen=True)
class NoEventCase:
    planned_feedback_share: float
    side: EnvelopeSide
    primary_green_seconds: float
    observed_service_vehicles_per_cycle: float

    @property
    def case_id(self) -> str:
        return (
            f"PHI{int(round(100 * self.planned_feedback_share)):03d}_"
            f"D030_NO_EVENT_{self.side.value}"
        )


def calibration_points() -> tuple[CalibrationPoint, ...]:
    """Return only the new post-yellow grid; zero is an analytic strict-zero point."""

    return tuple(CalibrationPoint(green) for green in CALIBRATION_GREEN_SECONDS)


def yellow_time_derivation() -> dict[str, float]:
    """Return the pre-result level-grade yellow-time derivation."""

    return {
        "reaction_time_seconds": REACTION_TIME_SECONDS,
        "free_flow_speed_mps": FREE_FLOW_SPEED_MPS,
        "design_deceleration_mps2": DESIGN_DECELERATION_MPS2,
        "unrounded_yellow_seconds": RAW_YELLOW_SECONDS,
        "simulation_step_seconds": STEP_SECONDS,
        "rounded_yellow_seconds": YELLOW_SECONDS,
    }


def signal_state(time_seconds: float, primary_green_seconds: float) -> str:
    """Return RETURN/PRIMARY state with a dynamic two-second yellow interval."""

    if primary_green_seconds < 0.0 or (
        primary_green_seconds + YELLOW_SECONDS > SERVICE_CYCLE_SECONDS + 1e-12
    ):
        raise ValueError("green duration leaves no valid cycle for the yellow interval")
    # A zero-green point is exactly zero service: it has no preceding green and
    # therefore must not synthesize an opening yellow interval.
    if math.isclose(primary_green_seconds, 0.0, abs_tol=1e-12):
        return "Gr"
    position = round(time_seconds % SERVICE_CYCLE_SECONDS, 10)
    if position < primary_green_seconds - 1e-12:
        return "GG"
    if position < primary_green_seconds + YELLOW_SECONDS - 1e-12:
        return "Gy"
    return "Gr"


def _serialize_xml(root: ET.Element) -> str:
    ET.indent(root, space="  ")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(
        root, encoding="unicode", short_empty_elements=True
    ) + "\n"


def _three_state_tls_xml() -> str:
    root = ET.Element("additional")
    logic = ET.SubElement(
        root,
        "tlLogic",
        id=TLS_ID,
        type="static",
        programID="physical_recalibration",
        offset="0",
    )
    ET.SubElement(logic, "phase", duration="1.0", state="GG")
    ET.SubElement(logic, "phase", duration="2.0", state="Gy")
    ET.SubElement(logic, "phase", duration="7.0", state="Gr")
    return _serialize_xml(root)


def calibration_plain_xml_assets() -> dict[str, str]:
    """Reuse vehicle geometry, but replace the signal definition before remeasurement."""

    assets = dict(mapping_base.plain_xml_assets())
    assets["tls.tll.xml"] = _three_state_tls_xml()
    return assets


def network_plain_xml_assets(planned_feedback_share: float) -> dict[str, str]:
    """Return the unchanged network except for A zipper semantics and the C signal."""

    assets = dict(network_base.full_network_plain_xml_assets(planned_feedback_share))

    nodes = ET.fromstring(assets["nodes.nod.xml"])
    node_a = next((node for node in nodes if node.attrib.get("id") == "A"), None)
    if node_a is None:
        raise AssertionError("base network has no junction A")
    node_a.set("type", "zipper")
    assets["nodes.nod.xml"] = _serialize_xml(nodes)

    connections = ET.fromstring(assets["connections.con.xml"])
    merge_rows = [
        row
        for row in connections
        if row.attrib.get("from") in {"SOURCE", "RETURN_IN"}
        and row.attrib.get("to") == "UPSTREAM"
    ]
    if len(merge_rows) != 2:
        raise AssertionError("base network must expose the two A merge connections")
    for row in merge_rows:
        row.set("visibility", "50.0")
    assets["connections.con.xml"] = _serialize_xml(connections)
    assets["tls.tll.xml"] = _three_state_tls_xml()
    return assets


def build_vehicle_plans(planned_feedback_share: float):
    """Reuse the established demand and exact recirculation roster."""

    return network_base.build_vehicle_plans(planned_feedback_share)


def select_observed_service_brackets(
    observations: Sequence[Mapping[str, Any]],
) -> dict[float, dict[EnvelopeSide, Mapping[str, Any]]]:
    """Select strict observed brackets without consuming the prior staircase."""

    expected = {point.point_id for point in calibration_points()}
    by_id = {str(row.get("point_id")): row for row in observations}
    if set(by_id) != expected or len(by_id) != len(observations):
        raise ValueError("the complete unique 21-point recalibration is required")
    for point in calibration_points():
        row = by_id[point.point_id]
        if not math.isclose(
            float(row.get("primary_green_seconds", -1.0)),
            point.primary_green_seconds,
            abs_tol=1e-12,
        ):
            raise ValueError(f"green duration mismatch for {point.point_id}")
        if row.get("technically_valid") is not True:
            raise ValueError(f"technically invalid recalibration point: {point.point_id}")
        if int(row.get("road_traffic_physical_warning_count", -1)) != 0:
            raise ValueError(f"physical warning at recalibration point: {point.point_id}")

    rows: list[Mapping[str, Any]] = [
        {
            "point_id": "g00_STRICT_ZERO",
            "primary_green_seconds": 0.0,
            "primary_crossings": 0,
            "service_vehicles_per_cycle": 0.0,
            "technically_valid": True,
            "road_traffic_physical_warning_count": 0,
            "analytic_strict_zero": True,
        },
        *[by_id[point.point_id] for point in calibration_points()],
    ]
    selected: dict[float, dict[EnvelopeSide, Mapping[str, Any]]] = {}
    for phi in TARGET_FEEDBACK_SHARES:
        target = TARGET_SERVICE_VEHICLES_PER_CYCLE_BY_PHI[phi]
        lower_candidates = [
            row
            for row in rows
            if float(row["service_vehicles_per_cycle"]) <= target
        ]
        upper_candidates = [
            row
            for row in rows
            if float(row["service_vehicles_per_cycle"]) > target
        ]
        if not lower_candidates or not upper_candidates:
            raise ValueError(f"strict observed bracket unavailable for phi={phi}")
        lower_service = max(
            float(row["service_vehicles_per_cycle"]) for row in lower_candidates
        )
        upper_service = min(
            float(row["service_vehicles_per_cycle"]) for row in upper_candidates
        )
        lower = max(
            (
                row
                for row in lower_candidates
                if math.isclose(
                    float(row["service_vehicles_per_cycle"]),
                    lower_service,
                    abs_tol=1e-15,
                )
            ),
            key=lambda row: float(row["primary_green_seconds"]),
        )
        upper = min(
            (
                row
                for row in upper_candidates
                if math.isclose(
                    float(row["service_vehicles_per_cycle"]),
                    upper_service,
                    abs_tol=1e-15,
                )
            ),
            key=lambda row: float(row["primary_green_seconds"]),
        )
        if not lower_service <= target < upper_service:
            raise AssertionError("selected observations do not strictly bracket target")
        selected[phi] = {
            EnvelopeSide.LOWER: lower,
            EnvelopeSide.UPPER: upper,
        }
    return selected


def no_event_case_matrix(
    selected: Mapping[float, Mapping[EnvelopeSide, Mapping[str, Any]]],
) -> tuple[NoEventCase, ...]:
    cases: list[NoEventCase] = []
    for phi in TARGET_FEEDBACK_SHARES:
        for side in EnvelopeSide:
            row = selected[phi][side]
            cases.append(
                NoEventCase(
                    planned_feedback_share=phi,
                    side=side,
                    primary_green_seconds=float(row["primary_green_seconds"]),
                    observed_service_vehicles_per_cycle=float(
                        row["service_vehicles_per_cycle"]
                    ),
                )
            )
    return tuple(cases)


_WARNING_RE = re.compile(r"\bwarning\b", flags=re.IGNORECASE)
_ERROR_RE = re.compile(r"\berror\b", flags=re.IGNORECASE)
_FATAL_RE = re.compile(r"\bfatal\b", flags=re.IGNORECASE)


def _warning_category(line: str) -> str:
    lowered = line.lower()
    if "emergency braking" in lowered:
        return "EMERGENCY_BRAKING"
    if "emergency stop" in lowered:
        return "EMERGENCY_STOP"
    if "collision" in lowered:
        return "COLLISION"
    if "teleport" in lowered:
        return "TELEPORT"
    if any(term in lowered for term in ("green phase", "traffic light", "tls")):
        return "SIGNAL_PROGRAM"
    if any(term in lowered for term in ("junction", "right-of-way", "right of way", "zipper")):
        return "JUNCTION_OR_PRIORITY"
    if any(term in lowered for term in ("vehicle", "route", "lane", "edge")):
        return "VEHICLE_ROUTE_OR_LANE"
    if (
        "sumo_home" in lowered
        and any(term in lowered for term in ("not set", "disabled", "disabling", "skipped"))
        and any(term in lowered for term in ("schema", "xml validation"))
    ):
        return "ENVIRONMENT_OR_XML_VALIDATION"
    # An unrecognized SUMO warning is not silently exempted.  It remains a
    # road-traffic warning until the design is revised before another run.
    return "OTHER_ROAD_TRAFFIC_WARNING"


def classify_diagnostic_lines(lines: Sequence[str]) -> dict[str, Any]:
    category_counts: dict[str, int] = {}
    examples: dict[str, list[str]] = {}
    warning_count = 0
    physical_warning_count = 0
    error_count = 0
    fatal_count = 0
    for raw in lines:
        line = str(raw).strip()
        if not line or line.startswith("=== "):
            continue
        if _WARNING_RE.search(line):
            warning_count += 1
            category = _warning_category(line)
            category_counts[category] = category_counts.get(category, 0) + 1
            examples.setdefault(category, [])
            if len(examples[category]) < 3:
                examples[category].append(line)
            if category != "ENVIRONMENT_OR_XML_VALIDATION":
                physical_warning_count += 1
        else:
            if _ERROR_RE.search(line):
                error_count += 1
            if _FATAL_RE.search(line):
                fatal_count += 1
    return {
        "warning_line_count": warning_count,
        "classified_warning_line_count": sum(category_counts.values()),
        "road_traffic_physical_warning_count": physical_warning_count,
        "error_line_count": error_count,
        "fatal_line_count": fatal_count,
        "category_counts": dict(sorted(category_counts.items())),
        "examples": {key: examples[key] for key in sorted(examples)},
        "all_warnings_classified": warning_count == sum(category_counts.values()),
    }


def classification_contract(classification: CascadeClassification) -> dict[str, bool]:
    return network_base.classification_contract(classification)


def assess_no_event_condition(result: Mapping[str, Any]) -> dict[str, Any]:
    checks = {
        "technical_valid": result.get("technical_valid") is True,
        "no_road_traffic_physical_warning": int(
            result.get("road_traffic_physical_warning_count", -1)
        )
        == 0,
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


def root_cause_decision(results: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Interpret the four fixed no-event arms without authorizing an event claim."""

    expected = {
        (phi, side.value) for phi in TARGET_FEEDBACK_SHARES for side in EnvelopeSide
    }
    by_key = {
        (float(row["planned_feedback_share"]), str(row["side"])): row
        for row in results
    }
    if (
        len(results) != len(expected)
        or len(by_key) != len(results)
        or set(by_key) != expected
    ):
        return {
            "status": "NO_EVENT_MATRIX_INCOMPLETE",
            "root_cause_final": "UNRESOLVED",
            "future_event_design_eligible": False,
            "ctm_transfer_authorized": False,
        }
    if any(
        row.get("technical_valid") is not True
        or int(row.get("road_traffic_physical_warning_count", -1)) != 0
        for row in by_key.values()
    ):
        return {
            "status": "MICROSCOPIC_PHYSICAL_VALIDITY_UNRESOLVED",
            "root_cause_final": "UNRESOLVED",
            "future_event_design_eligible": False,
            "ctm_transfer_authorized": False,
        }

    pair_states: dict[str, str] = {}
    for phi in TARGET_FEEDBACK_SHARES:
        lower_pass = assess_no_event_condition(
            by_key[(phi, EnvelopeSide.LOWER.value)]
        )["passed"]
        upper_pass = assess_no_event_condition(
            by_key[(phi, EnvelopeSide.UPPER.value)]
        )["passed"]
        if lower_pass and upper_pass:
            state = "K0_ROBUST_WITHIN_OBSERVED_BRACKET"
        elif not lower_pass and upper_pass:
            state = "SERVICE_MARGIN_SENSITIVE_WITHIN_OBSERVED_BRACKET"
        elif lower_pass and not upper_pass:
            state = "NONMONOTONE_NO_EVENT_RESPONSE"
        else:
            state = "NO_EVENT_CONGESTION_PERSISTS_ABOVE_TARGET"
        pair_states[f"{phi:.1f}"] = state

    states = set(pair_states.values())
    if states == {"K0_ROBUST_WITHIN_OBSERVED_BRACKET"}:
        status = "CORRECTED_MICROSCOPIC_BASELINE_PHYSICALLY_ADMISSIBLE"
        root_cause = (
            "PRIOR_INVALIDITY_NOT_REPRODUCED_AFTER_COUPLED_SIGNAL_MERGE_CORRECTION"
        )
        eligible = True
    elif states <= {
        "K0_ROBUST_WITHIN_OBSERVED_BRACKET",
        "SERVICE_MARGIN_SENSITIVE_WITHIN_OBSERVED_BRACKET",
    }:
        status = "POST_CORRECTION_SERVICE_MARGIN_SENSITIVITY_SUPPORTED"
        root_cause = "SERVICE_MARGIN_WITHIN_THE_CORRECTED_MICROSCOPIC_MODEL"
        eligible = False
    elif "NONMONOTONE_NO_EVENT_RESPONSE" in states:
        status = "MICROSCOPIC_ROOT_CAUSE_UNRESOLVED"
        root_cause = "UNRESOLVED"
        eligible = False
    else:
        status = "NO_EVENT_CONGESTION_PERSISTS_AFTER_PHYSICAL_CORRECTION"
        root_cause = "FIXED_NETWORK_ROUTE_REMAINS_PHYSICALLY_INADMISSIBLE"
        eligible = False
    return {
        "status": status,
        "root_cause_final": root_cause,
        "pair_states": pair_states,
        "future_event_design_eligible": eligible,
        "ctm_transfer_authorized": False,
    }


__all__ = [
    "CALIBRATION_GREEN_SECONDS",
    "CALIBRATION_RUN_COUNT",
    "CALIBRATION_STEPS_PER_RUN",
    "DESIGN_ID",
    "EnvelopeSide",
    "MAXIMUM_RUN_COUNT",
    "MAXIMUM_SUMO_STEPS",
    "NETWORK_RUN_COUNT",
    "NoEventCase",
    "REQUIRED_SERVER_ACKNOWLEDGEMENT",
    "TECHNICAL_WITNESS_STEPS",
    "YELLOW_SECONDS",
    "assess_no_event_condition",
    "build_vehicle_plans",
    "calibration_plain_xml_assets",
    "calibration_points",
    "classification_contract",
    "classify_diagnostic_lines",
    "network_plain_xml_assets",
    "no_event_case_matrix",
    "persistent_intervals",
    "root_cause_decision",
    "select_observed_service_brackets",
    "signal_state",
    "yellow_time_derivation",
]

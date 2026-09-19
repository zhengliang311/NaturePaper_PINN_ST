#!/usr/bin/env python3
"""Run the two-arm no-event SUMO baseline service-margin diagnostic."""

from __future__ import annotations

import argparse
import json
import platform
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Mapping, TextIO


ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
for entry in (ROOT, SRC):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from cascade_pinn.sumo import event_propagation_service_envelope_v01 as design  # noqa: E402
from scripts.sumo import run_m_core_event_propagation_service_envelope_v01 as base_runner  # noqa: E402


DESIGN_ID = "M_CORE_EVENT_PROPAGATION_SUMO_BASELINE_SERVICE_MARGIN_V01"
REQUIRED_ACKNOWLEDGEMENT = "ACK_SERVER_ONLY_M_CORE_SUMO_BASELINE_SERVICE_MARGIN_V01"
FIXED_NO_EVENT_CASES = design.network_case_matrix()[:2]


class BaselineMarginRunError(RuntimeError):
    """The diagnostic cannot produce an interpretable result."""


def _load_config(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise BaselineMarginRunError("config root must be an object")
    return value


def _compact_json(value: Any) -> str:
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))


def _write_json(path: Path, value: Any) -> None:
    path.write_text(_compact_json(value) + "\n", encoding="utf-8")


def _log(handle: TextIO, event: str, **fields: Any) -> None:
    handle.write(_compact_json({"event": event, **fields}) + "\n")
    handle.flush()


def _require_server_execution(server_execution_ack: str) -> None:
    if platform.system() != "Linux":
        raise BaselineMarginRunError(
            "traffic evolution is restricted to the declared Linux server"
        )
    if server_execution_ack != REQUIRED_ACKNOWLEDGEMENT:
        raise BaselineMarginRunError(
            "the explicit server-execution acknowledgement is absent"
        )


def minimum_upper_capacity_point(
    planned_feedback_share: float,
) -> design.CapacityPoint:
    target = (
        design.baseline_rate_vehicles_per_second(planned_feedback_share)
        * design.SERVICE_CYCLE_SECONDS
    )
    candidates = [
        point
        for point in design.capacity_points()
        if point.service_vehicles_per_cycle >= target - 1e-15
    ]
    if not candidates:
        raise BaselineMarginRunError("no measured capacity point brackets the target")
    minimum_service = min(point.service_vehicles_per_cycle for point in candidates)
    return min(
        (
            point
            for point in candidates
            if abs(point.service_vehicles_per_cycle - minimum_service) <= 1e-15
        ),
        key=lambda point: point.primary_green_seconds,
    )


def fixed_green_seconds_by_phi() -> dict[float, float]:
    return {
        phi: minimum_upper_capacity_point(phi).primary_green_seconds
        for phi in design.TARGET_FEEDBACK_SHARES
    }


def baseline_margin_green_seconds(
    case: design.NetworkCase, cycle_index: int
) -> float:
    if case.arm is not design.NetworkArm.NO_EVENT:
        raise ValueError("the service-margin diagnostic accepts no-event arms only")
    if cycle_index < 0:
        raise ValueError("cycle_index must be nonnegative")
    return fixed_green_seconds_by_phi()[case.planned_feedback_share]


def _validate_config(config: Mapping[str, Any]) -> None:
    matrix = config["diagnostic_matrix"]
    inherited = config["inherited_without_modification"]
    budget = config["budget"]
    points = {
        phi: minimum_upper_capacity_point(phi)
        for phi in design.TARGET_FEEDBACK_SHARES
    }
    checks = {
        "design_id": config.get("design_id") == DESIGN_ID,
        "required_os": config["execution_policy"].get(
            "required_operating_system"
        )
        == "Linux",
        "required_acknowledgement": config["execution_policy"].get(
            "required_server_acknowledgement"
        )
        == REQUIRED_ACKNOWLEDGEMENT,
        "server_only": config["execution_policy"].get("execution_location")
        == "GPU2_SUMO_1_25_SERVER_ONLY",
        "allowed_outputs": config["execution_policy"].get("allowed_output_files")
        == ["run.log", "run-summary.json"],
        "source_design": config["frozen_source"].get(
            "service_envelope_design_id"
        )
        == design.DESIGN_ID,
        "capacity_points": config["frozen_source"].get("capacity_point_count")
        == len(design.capacity_points())
        == 51,
        "fixed_order": matrix.get("fixed_order")
        == [case.case_id for case in FIXED_NO_EVENT_CASES],
        "fixed_green": matrix.get("primary_green_seconds_every_cycle")
        == {
            f"{phi:.1f}": points[phi].primary_green_seconds
            for phi in design.TARGET_FEEDBACK_SHARES
        },
        "target_service": matrix.get("continuous_target_vehicles_per_cycle")
        == {
            f"{phi:.1f}": design.baseline_rate_vehicles_per_second(phi)
            * design.SERVICE_CYCLE_SECONDS
            for phi in design.TARGET_FEEDBACK_SHARES
        },
        "upper_service": matrix.get("measured_upper_service_vehicles_per_cycle")
        == {
            f"{phi:.1f}": points[phi].service_vehicles_per_cycle
            for phi in design.TARGET_FEEDBACK_SHARES
        },
        "no_events": matrix.get("event_run_count") == 0,
        "clock": inherited.get("run_end_seconds") == design.RUN_END_SECONDS
        and inherited.get("step_seconds") == design.STEP_SECONDS,
        "persistence": inherited.get("minimum_persistent_seconds")
        == design.MINIMUM_PERSISTENT_SECONDS,
        "inheritance": all(
            inherited.get(name) is True
            for name in (
                "source_demand",
                "recirculation_roster",
                "network_geometry_and_storage",
                "vehicle_parameters",
            )
        ),
        "budget": budget
        == {
            "run_count": 2,
            "sumo_steps_per_run": 6000,
            "maximum_sumo_steps": 12000,
            "statistical_replicate_count": 0,
        },
        "claim_closed": config["decision_rule"].get(
            "ctm_transfer_authorized_in_all_outcomes"
        )
        is False,
    }
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise BaselineMarginRunError(
            f"config differs from executable frozen design: {failed}"
        )


def _public_result(result: Mapping[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in result.items() if not key.startswith("_")}


def _decision(results: list[Mapping[str, Any]]) -> dict[str, Any]:
    if len(results) != 2:
        return {
            "status": "BASELINE_MARGIN_DIAGNOSTIC_INCOMPLETE",
            "zero_margin_failure_mechanism_supported": False,
            "ctm_transfer_authorized": False,
        }
    if any(result.get("technical_valid") is not True for result in results):
        return {
            "status": "BASELINE_MARGIN_DIAGNOSTIC_TECHNICAL_INVALID",
            "zero_margin_failure_mechanism_supported": False,
            "ctm_transfer_authorized": False,
        }
    validity = [design.assess_no_event_physical_validity(result) for result in results]
    both_valid = all(row["passed"] for row in validity)
    return {
        "status": (
            "ZERO_MARGIN_BASELINE_FAILURE_MECHANISM_SUPPORTED"
            if both_valid
            else "FIXED_NETWORK_ROSTER_TRANSFER_ROUTE_CLOSED"
        ),
        "zero_margin_failure_mechanism_supported": both_valid,
        "ctm_transfer_authorized": False,
        "physical_validity_by_case": {
            str(result["case_id"]): row
            for result, row in zip(results, validity, strict=True)
        },
    }


def _run_cases(
    scratch_root: Path,
    *,
    sumo_binary: str,
    netconvert_binary: str,
    log_handle: TextIO,
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for case in FIXED_NO_EVENT_CASES:
        assets = scratch_root / case.case_id.lower()
        base_runner._compile_assets(
            assets,
            design.full_network_plain_xml_assets(case.planned_feedback_share),
            netconvert_binary=netconvert_binary,
        )
        result = base_runner._execute_network_case(
            case,
            assets,
            sumo_binary=sumo_binary,
            green_seconds_function=baseline_margin_green_seconds,
        )
        results.append(_public_result(result))
        validity = design.assess_no_event_physical_validity(result)
        _log(
            log_handle,
            "NO_EVENT_MARGIN_CASE_COMPLETED",
            case_id=case.case_id,
            primary_green_seconds=baseline_margin_green_seconds(case, 0),
            classification=result["classification"]["label"],
            physical_validity_passed=validity["passed"],
            executed_simulation_steps=result["executed_simulation_steps"],
        )
    return results


def run_study(arguments: argparse.Namespace) -> int:
    # This precedes binary calls, output creation and every traffic-evolution call.
    _require_server_execution(arguments.server_execution_ack)
    config = _load_config(arguments.config.resolve())
    _validate_config(config)

    sumo_version = base_runner._binary_version(arguments.sumo_binary)
    netconvert_version = base_runner._binary_version(arguments.netconvert_binary)
    if not base_runner._reports_sumo_125(
        sumo_version
    ) or not base_runner._reports_sumo_125(netconvert_version):
        raise BaselineMarginRunError(
            "SUMO and netconvert must both report version 1.25.0"
        )

    output = arguments.output_dir.resolve()
    if output.exists():
        raise BaselineMarginRunError(f"output directory already exists: {output}")
    output.mkdir(parents=True, exist_ok=False)
    started = time.perf_counter()
    results: list[dict[str, Any]] = []
    with (output / "run.log").open("x", encoding="utf-8", newline="\n") as log:
        _log(log, "RUN_STARTED", design_id=DESIGN_ID)
        with tempfile.TemporaryDirectory(prefix="mcore-baseline-margin-") as temporary:
            results = _run_cases(
                Path(temporary),
                sumo_binary=arguments.sumo_binary,
                netconvert_binary=arguments.netconvert_binary,
                log_handle=log,
            )
        decision = _decision(results)
        _log(log, "RUN_COMPLETED", status=decision["status"])

    executed_steps = sum(
        int(result["executed_simulation_steps"]) for result in results
    )
    if executed_steps > 12000:
        raise BaselineMarginRunError("the frozen 12,000-step budget was exceeded")
    summary = {
        "schema_version": config["schema_version"],
        "design_id": DESIGN_ID,
        "status": decision["status"],
        "ctm_transfer_authorized": False,
        "decision": decision,
        "environment": {
            "operating_system": platform.system(),
            "python_version": platform.python_version(),
            "sumo": sumo_version,
            "netconvert": netconvert_version,
        },
        "budget": {
            "planned_run_count": 2,
            "executed_run_count": len(results),
            "maximum_sumo_steps": 12000,
            "executed_sumo_steps": executed_steps,
        },
        "fixed_green_seconds_by_phi": {
            f"{phi:.1f}": green
            for phi, green in fixed_green_seconds_by_phi().items()
        },
        "network_results": results,
        "claim_boundary": config["claim_boundary"],
        "elapsed_wall_seconds": time.perf_counter() - started,
    }
    _write_json(output / "run-summary.json", summary)
    return 0 if decision["zero_margin_failure_mechanism_supported"] else 2


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--sumo-binary", required=True)
    parser.add_argument("--netconvert-binary", required=True)
    parser.add_argument("--server-execution-ack", required=True)
    return parser


def main() -> int:
    arguments = _parser().parse_args()
    output = arguments.output_dir.resolve()
    existed = output.exists()
    try:
        return run_study(arguments)
    except Exception as error:
        if not existed and output.is_dir():
            _write_json(
                output / "run-summary.json",
                {
                    "status": "FAILED",
                    "ctm_transfer_authorized": False,
                    "error": f"{type(error).__name__}: {error}",
                },
            )
        raise


if __name__ == "__main__":
    raise SystemExit(main())

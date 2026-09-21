"""Exploratory CTM grid-refinement diagnosis for three consumed T1 profiles."""

from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import platform
import sys
import time
from pathlib import Path
from types import ModuleType
from typing import Any, TextIO

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = ROOT / "configs/physics/t1_ctm_grid_refinement_diagnostic_v0.1.json"
QUALIFICATION_RUNNER = (
    ROOT / "scripts/experiments/run_t1_ctm25_ltm_set_valued_sequential_qualification_v01.py"
)


def _load_module(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load module from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


QUAL = _load_module("t1_ctm25_qualification_for_grid_diagnosis", QUALIFICATION_RUNNER)
PhysicalInvalidity = QUAL.PhysicalInvalidity
DESIGNS = ("sparse_async", "full_zero_delay_reference")


def _log(handle: TextIO, event: str, **fields: Any) -> None:
    handle.write(json.dumps({"event": event, **fields}, sort_keys=True) + "\n")
    handle.flush()


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _require_server_execution(config: dict[str, Any], acknowledgement: str) -> None:
    policy = config["execution_policy"]
    if platform.system() != policy["required_operating_system"]:
        raise RuntimeError("traffic evolution requires the declared server OS")
    if not ((3, 11) <= tuple(sys.version_info[:2]) < (3, 14)):
        raise RuntimeError("traffic evolution requires project-supported Python >=3.11,<3.14")
    if acknowledgement != policy["required_server_acknowledgement"]:
        raise RuntimeError("the exact server-only execution acknowledgement is required")


def _expected_budget(config: dict[str, Any]) -> dict[str, int]:
    profile_count = len(config["reuse_contract"]["selected_supply_loss_profiles"])
    ctm_steps = sum(
        profile_count * int(grid["solver_steps_per_run"])
        for grid in config["grid_refinements"]
    )
    ctm_updates = sum(
        profile_count * int(grid["solver_steps_per_run"]) * 5 * int(grid["cells_per_link"])
        for grid in config["grid_refinements"]
    )
    ltm_steps = profile_count * 3600
    return {
        "ctm_run_count": profile_count * len(config["grid_refinements"]),
        "ltm_run_count": profile_count,
        "total_run_count": profile_count * (len(config["grid_refinements"]) + 1),
        "ctm_solver_steps": ctm_steps,
        "ltm_solver_steps": ltm_steps,
        "total_solver_steps": ctm_steps + ltm_steps,
        "ctm_cell_updates": ctm_updates,
        "ltm_link_steps": 5 * ltm_steps,
        "residual_row_count": profile_count * len(config["grid_refinements"]) * len(DESIGNS) * len(config["reuse_contract"]["issue_times_seconds"]),
    }


def _validate_contract(config: dict[str, Any]) -> dict[str, Any]:
    reuse = config["reuse_contract"]
    parent = json.loads((ROOT / reuse["set_valued_config_path"]).read_text(encoding="utf-8"))
    if parent["experiment_id"] != reuse["set_valued_experiment_id"]:
        raise ValueError("the reused qualification experiment identity differs")
    context = QUAL._validate_contract(parent)
    if reuse["selected_supply_loss_profiles"] != ["XG01", "XG06", "XG02"]:
        raise ValueError("the post-result diagnostic profile selection differs")
    if (
        reuse["issue_times_seconds"] != parent["reuse_contract"]["issue_times_seconds"]
        or reuse["information_designs"] != list(DESIGNS)
        or float(reuse["absolute_tolerance_vehicles_is_not_changed"])
        != float(parent["reuse_contract"]["absolute_tolerance_vehicles"])
        or not reuse["existing_25m_summary_is_read_only_and_not_recomputed"]
        or reuse["unchanged_25m_qualification_status"]
        != parent["qualification_rule"]["scientific_negative_status"]
    ):
        raise ValueError("the frozen observation and qualification boundary differs")
    if (
        config["observation_operator"]["sensor_order"]
        != parent["observation_operator"]["sensor_order"]
        or int(config["observation_operator"]["expected_time_bin_count"])
        != int(parent["observation_operator"]["expected_time_bin_count"])
        or int(config["observation_operator"]["sensor_count"])
        != int(parent["observation_operator"]["sensor_count"])
        or float(config["observation_operator"]["observation_start_seconds"])
        != float(context["parent_config"]["simulation"]["observation_start_seconds"])
        or float(config["observation_operator"]["minute_interval_seconds"])
        != float(context["parent_config"]["simulation"]["observation_interval_seconds"])
    ):
        raise ValueError("the downstream minute observation operator differs")
    if config["execution_policy"]["allowed_output_files"] != ["run.log", "run-summary.json"]:
        raise ValueError("the compact output contract differs")
    if config["execution_policy"]["supported_python"] != ">=3.11,<3.14":
        raise ValueError("the supported Python contract differs")
    grids = config["grid_refinements"]
    if [(float(row["cell_width_m"]), float(row["time_step_seconds"])) for row in grids] != [
        (12.5, 0.5), (6.25, 0.25)
    ]:
        raise ValueError("the two diagnostic refinement grids differ")
    duration = int(context["parent_config"]["simulation"]["duration_seconds"])
    baseline_dx = float(parent["reference_generator"]["cell_width_m"])
    baseline_dt = float(context["parent_config"]["simulation"]["time_step_seconds"])
    for grid in grids:
        dx = float(grid["cell_width_m"])
        dt = float(grid["time_step_seconds"])
        if (
            int(grid["cells_per_link"]) != int(500 / dx)
            or 500 / dx != int(500 / dx)
            or duration / dt != int(duration / dt)
            or 60 / dt != int(60 / dt)
            or int(grid["solver_steps_per_run"]) != int(duration / dt)
            or dt / dx != baseline_dt / baseline_dx
        ):
            raise ValueError("a refinement grid violates the link, output, or Courant alignment")
    if config["execution_budget"] != _expected_budget(config):
        raise ValueError("the diagnostic budget differs from its derivation")
    profiles = {row["profile_id"]: row for row in parent["prospective_profiles"]}
    if len(profiles) != 8 or any(profile_id not in profiles for profile_id in reuse["selected_supply_loss_profiles"]):
        raise ValueError("a diagnostic profile is absent from the frozen XG cohort")
    context["diagnostic_profiles"] = [profiles[profile_id] for profile_id in reuse["selected_supply_loss_profiles"]]
    masks = {}
    for design in DESIGNS:
        for issue_time in reuse["issue_times_seconds"]:
            masks[(design, issue_time)] = QUAL.BASE._available_mask(context, design, issue_time)
    context["diagnostic_masks"] = masks
    return context


def _residual_row(
    config: dict[str, Any],
    profile_id: str,
    grid: dict[str, Any],
    design: str,
    issue_time: int,
    ctm: np.ndarray,
    ltm: np.ndarray,
    mask: np.ndarray,
) -> dict[str, Any]:
    if ctm.shape != (40, 3) or ltm.shape != (40, 3) or mask.shape != (40, 3):
        raise PhysicalInvalidity("a trajectory or availability mask has the wrong shape")
    if not np.all(np.isfinite(ctm)) or not np.all(np.isfinite(ltm)) or not np.any(mask):
        raise PhysicalInvalidity("a trajectory or availability mask is invalid")
    differences = np.abs(ctm - ltm)
    available = differences[mask]
    maximum = float(np.max(available))
    mean = float(np.mean(available))
    locations = np.argwhere(mask & (differences == maximum))
    time_index, sensor_index = (int(value) for value in locations[0])
    interval = float(config["observation_operator"]["minute_interval_seconds"])
    return {
        "profile_id": profile_id,
        "mechanism": "SUPPLY_LOSS",
        "ctm_cell_width_m": float(grid["cell_width_m"]),
        "ctm_time_step_seconds": float(grid["time_step_seconds"]),
        "information_design": design,
        "issue_time_seconds": issue_time,
        "available_observation_count": int(np.count_nonzero(mask)),
        "maximum_absolute_residual_vehicles": maximum,
        "mean_absolute_residual_vehicles": mean,
        "maximum_residual_location": {
            "minute_bin_index_zero_based": time_index,
            "minute_end_seconds": float(config["observation_operator"]["observation_start_seconds"]) + (time_index + 1) * interval,
            "sensor_index_zero_based": sensor_index,
            "sensor": config["observation_operator"]["sensor_order"][sensor_index],
        },
    }


def _empty_budget() -> dict[str, int]:
    return {key: 0 for key in (
        "ctm_run_count", "ltm_run_count", "total_run_count", "ctm_solver_steps",
        "ltm_solver_steps", "total_solver_steps", "ctm_cell_updates", "ltm_link_steps",
        "residual_row_count",
    )}


def run_experiment(
    config: dict[str, Any], *, output_dir: Path, source_commit: str, server_execution_ack: str
) -> dict[str, Any]:
    _require_server_execution(config, server_execution_ack)
    context = _validate_contract(config)
    if not source_commit:
        raise ValueError("source commit must be specified")
    output_dir.mkdir(parents=True, exist_ok=False)
    budget = _empty_budget()
    rows: list[dict[str, Any]] = []
    physical: list[dict[str, Any]] = []
    started = time.perf_counter()
    with (output_dir / "run.log").open("x", encoding="utf-8", newline="\n") as handle:
        _log(handle, "RUN_STARTED", experiment_id=config["experiment_id"], source_commit=source_commit)
        status = "EXPLORATORY_DIAGNOSTIC_COMPLETED"
        error: dict[str, str] | None = None
        try:
            for profile in context["diagnostic_profiles"]:
                profile_id = profile["profile_id"]
                candidate = QUAL.BASE._candidate_row(
                    context["config"], "SUPPLY_LOSS", profile, prefix="GRID_DIAG"
                )
                _log(handle, "LTM_STARTED", profile_id=profile_id)
                ltm, ltm_physical, ltm_budget = QUAL.BASE._execute_ltm(context, candidate)
                budget["ltm_run_count"] += 1
                budget["total_run_count"] += 1
                budget["ltm_solver_steps"] += int(ltm_budget["solver_steps"])
                budget["total_solver_steps"] += int(ltm_budget["solver_steps"])
                budget["ltm_link_steps"] += int(ltm_budget["link_steps"])
                if not QUAL.BASE._physical_valid(context["config"], ltm_physical):
                    raise PhysicalInvalidity("a same-coordinate exact-LTM trajectory is invalid")
                physical.append({
                    "profile_id": profile_id, "method": "EXACT_LTM",
                    "hard_violation_count": int(ltm_physical["hard_violation_count"]),
                    "maximum_relative_ledger_error": float(ltm_physical["maximum_relative_ledger_error"]),
                })
                _log(handle, "LTM_COMPLETED", profile_id=profile_id, solver_steps=ltm_budget["solver_steps"])
                for grid in config["grid_refinements"]:
                    dx = float(grid["cell_width_m"])
                    refined = copy.deepcopy(context["parent_config"])
                    refined["simulation"]["time_step_seconds"] = float(grid["time_step_seconds"])
                    refined["generators"]["stage_b_external_references"]["cell_width_m"] = dx
                    _log(handle, "CTM_STARTED", profile_id=profile_id, cell_width_m=dx)
                    ctm, ctm_summary = QUAL.BASE.DOWNSTREAM_RUNNER._run_ctm_reference(
                        refined, context["base_config"], "SUPPLY_LOSS", profile,
                        context["source_column_indices"],
                    )
                    steps = int(ctm_summary["budget"]["solver_steps"])
                    budget["ctm_run_count"] += 1
                    budget["total_run_count"] += 1
                    budget["ctm_solver_steps"] += steps
                    budget["total_solver_steps"] += steps
                    budget["ctm_cell_updates"] += int(ctm_summary["budget"]["ctm_cell_updates"])
                    free_flow = float(context["base_config"]["fundamental_diagram"]["free_flow_speed_mps"])
                    congestion_wave = float(context["base_config"]["fundamental_diagram"]["congestion_wave_speed_mps"])
                    expected_cfl = max(free_flow, congestion_wave) * float(grid["time_step_seconds"]) / dx
                    if (
                        ctm_summary["method"] != "GODUNOV_CTM"
                        or float(ctm_summary["cell_width_m"]) != dx
                        or not np.isclose(float(ctm_summary["cfl"]), expected_cfl, rtol=0.0, atol=1e-12)
                        or steps != int(grid["solver_steps_per_run"])
                        or int(ctm_summary["budget"]["ctm_cell_updates"])
                        != steps * 5 * int(grid["cells_per_link"])
                        or not QUAL.BASE._physical_valid(context["config"], ctm_summary)
                    ):
                        raise PhysicalInvalidity("a refined CTM trajectory violates the physical contract")
                    physical.append({
                        "profile_id": profile_id, "method": "GODUNOV_CTM",
                        "cell_width_m": dx,
                        "cfl": float(ctm_summary["cfl"]),
                        "hard_violation_count": int(ctm_summary["hard_violation_count"]),
                        "maximum_relative_ledger_error": float(ctm_summary["maximum_relative_ledger_error"]),
                    })
                    for design in DESIGNS:
                        for issue_time in config["reuse_contract"]["issue_times_seconds"]:
                            rows.append(_residual_row(
                                config, profile_id, grid, design, int(issue_time),
                                np.asarray(ctm), np.asarray(ltm),
                                context["diagnostic_masks"][(design, issue_time)],
                            ))
                            budget["residual_row_count"] += 1
                    _log(handle, "CTM_COMPLETED", profile_id=profile_id, cell_width_m=dx, solver_steps=steps)
            if budget != config["execution_budget"]:
                raise ValueError("the completed diagnostic budget differs from the declared budget")
        except Exception as exc:
            status = (
                "PHYSICAL_INVALIDITY"
                if QUAL._is_physical_failure(exc)
                else "TECHNICAL_INVALIDITY"
            )
            error = {"type": type(exc).__name__, "message": str(exc)}
            _log(handle, "RUN_FAILED", status=status, **error)
        summary = {
            "experiment_id": config["experiment_id"],
            "scientific_role": config["scientific_role"],
            "status": status,
            "source_commit": source_commit,
            "python_version": platform.python_version(),
            "numpy_version": np.__version__,
            "platform": platform.platform(),
            "elapsed_wall_seconds": time.perf_counter() - started,
            "qualification_status_unchanged": config["reuse_contract"]["unchanged_25m_qualification_status"],
            "existing_25m_summary_recomputed": False,
            "realized_budget": budget,
            "declared_budget": config["execution_budget"],
            "rows": rows,
            "physical_diagnostics": physical,
            "error": error,
        }
        _write_json(output_dir / "run-summary.json", summary)
        _log(handle, "RUN_FINISHED", status=status, residual_row_count=len(rows))
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--server-execution-ack", required=True)
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    summary = run_experiment(
        config, output_dir=args.output_dir, source_commit=args.source_commit,
        server_execution_ack=args.server_execution_ack,
    )
    print(json.dumps({"status": summary["status"], "realized_budget": summary["realized_budget"]}, sort_keys=True))
    return 0 if summary["status"] == "EXPLORATORY_DIAGNOSTIC_COMPLETED" else 1


if __name__ == "__main__":
    raise SystemExit(main())

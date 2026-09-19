#!/usr/bin/env python3
"""Run the fixed 12.5 m physical CTM event-arm development refinement."""

from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from run_t0_physical_ltm_ctm_vertical_slice_v01 import (  # noqa: E402
    _require_server_execution,
    _run_ctm_arm,
    _write_json,
)


def _realized_budget(run_summary: dict[str, Any]) -> dict[str, int]:
    return {
        "run_count": 1,
        "total_solver_steps": int(run_summary["budget"]["solver_steps"]),
        "ctm_cell_updates": int(run_summary["budget"]["ctm_cell_updates"]),
    }


def run(
    config_path: Path,
    output_dir: Path,
    source_commit: str,
    server_execution_ack: str,
) -> int:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    _require_server_execution(config, server_execution_ack)
    if output_dir.exists():
        raise FileExistsError(f"output directory already exists: {output_dir}")
    output_dir.mkdir(parents=True)
    started = time.time()

    arm = config["arm"]
    cell_width_m = float(config["simulation"]["ctm_cell_width_m"])
    run_summary, _ = _run_ctm_arm(config, arm, cell_width_m)
    observed_onset = run_summary["source_restriction_onset_seconds"]
    reference = config["reference"]
    analytic_onset = float(reference["arrival_time_seconds"])
    onset_error = (
        None
        if observed_onset is None
        else abs(float(observed_onset) - analytic_onset)
    )

    planned_budget = {
        key: int(value) for key, value in config["execution_budget"].items()
    }
    realized_budget = _realized_budget(run_summary)
    criteria = config["criteria"]
    frozen_25m_error = float(reference["frozen_25m_absolute_error_seconds"])
    checks = {
        "execution_budget_matches": realized_budget == planned_budget,
        "mass_ledger": run_summary["maximum_relative_ledger_error"]
        <= float(criteria["open_boundary_relative_ledger_error_max"]),
        "hard_constraints": run_summary["hard_violation_count"]
        <= int(criteria["hard_violation_count_max"]),
        "event_source_restriction_observed": observed_onset is not None,
        "analytic_onset_within_tolerance": onset_error is not None
        and onset_error
        <= float(criteria["source_restriction_onset_absolute_error_seconds_max"]),
        "strictly_improves_frozen_25m_onset_error": onset_error is not None
        and onset_error < frozen_25m_error,
    }
    passed = all(checks.values())
    summary = {
        "design_id": config["design_id"],
        "status": "DEVELOPMENT_COMPLETED" if passed else "DEVELOPMENT_HOLD",
        "source_commit": source_commit,
        "environment": {
            "hostname": platform.node(),
            "platform": platform.platform(),
            "python": sys.version,
            "numpy": np.__version__,
        },
        "server_execution_confirmed": True,
        "run": run_summary,
        "rankine_hugoniot_reference": {
            "source_restriction_onset_seconds": analytic_onset,
            "observed_absolute_error_seconds": onset_error,
            "frozen_25m_absolute_error_seconds": frozen_25m_error,
        },
        "execution_budget": {
            "planned": planned_budget,
            "realized": realized_budget,
        },
        "checks": checks,
        "elapsed_wall_seconds": time.time() - started,
        "claim_boundary": config["claim_boundary"],
    }
    _write_json(output_dir / "run-summary.json", summary)
    (output_dir / "run.log").write_text(
        f"status={summary['status']} checks={json.dumps(checks, sort_keys=True)}\n",
        encoding="utf-8",
    )
    return 0 if passed else 2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--server-execution-ack", required=True)
    arguments = parser.parse_args()
    return run(
        arguments.config.resolve(),
        arguments.output_dir.resolve(),
        arguments.source_commit,
        arguments.server_execution_ack,
    )


if __name__ == "__main__":
    raise SystemExit(main())

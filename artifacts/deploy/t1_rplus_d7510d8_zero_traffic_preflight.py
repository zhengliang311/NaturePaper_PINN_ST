"""Linux import and fork-process preflight for the R+ formal run.

This probe validates the frozen contract and sends an actual-shaped shared-prior
payload through the process pool.  Its worker is deliberately synthetic and
cannot call either traffic generator.
"""

from __future__ import annotations

import importlib.util
import json
import platform
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Mapping

import numpy as np
import scipy


ROOT = Path(__file__).resolve().parent
RUNNER_PATH = (
    ROOT / "scripts/experiments/run_t1_probabilistic_rplus_rg5_rw8_v01.py"
)


def load_runner() -> ModuleType:
    specification = importlib.util.spec_from_file_location(
        "t1_rplus_zero_traffic_preflight_runner", RUNNER_PATH
    )
    if specification is None or specification.loader is None:
        raise RuntimeError("cannot load the R+ runner")
    module = importlib.util.module_from_spec(specification)
    sys.modules[specification.name] = module
    specification.loader.exec_module(module)
    return module


RUNNER = load_runner()


class NoTrafficPhysicsAdapter:
    def __init__(self, config: dict[str, Any], *, server_execution_ack: str) -> None:
        if server_execution_ack != RUNNER.SERVER_EXECUTION_ACK:
            raise RuntimeError("the preflight acknowledgement differs")


def synthetic_reference_worker(
    config: dict[str, Any],
    reference: Mapping[str, Any],
    prior_bank: Mapping[str, Any],
    physics: Any,
    *,
    progress_sink: dict[str, Any] | None = None,
) -> dict[str, Any]:
    parameters = np.asarray(prior_bank["parameters"], dtype=np.float64)
    record = prior_bank["probe_record"]
    if parameters.shape != (512, 3) or not isinstance(record, RUNNER.TrajectoryRecord):
        raise RuntimeError("the process-pool payload changed during serialization")
    if progress_sink is not None:
        progress_sink.update({"synthetic_worker_completed": True})
    return {
        "reference_id": str(reference["reference_id"]),
        "parameter_sum": float(np.sum(parameters)),
    }


def main() -> None:
    config = json.loads(
        (ROOT / "configs/physics/t1_probabilistic_rplus_rg5_rw8_v0.1.json").read_text(
            encoding="utf-8"
        )
    )
    contract = RUNNER.contract_preflight(config)
    RUNNER.ServerPhysicsAdapter = NoTrafficPhysicsAdapter
    RUNNER.run_reference_study = synthetic_reference_worker
    prior_bank = {
        "parameters": np.zeros((512, 3), dtype=np.float64),
        "probe_record": RUNNER.TrajectoryRecord(
            observations=np.zeros((60, 3), dtype=np.float64),
            physical={"probe": True},
            budget={"ltm_run_count": 0},
            physical_valid=True,
        ),
    }
    events: list[str] = []
    results = RUNNER._run_reference_batch_processes(
        config,
        [{"reference_id": "PREFLIGHT-0"}, {"reference_id": "PREFLIGHT-1"}],
        prior_bank,
        worker_count=2,
        server_execution_ack=RUNNER.SERVER_EXECUTION_ACK,
        event_sink=lambda event, fields: events.append(str(event)),
    )
    if [row["reference_id"] for row in results] != ["PREFLIGHT-0", "PREFLIGHT-1"]:
        raise RuntimeError("the process-pool result order differs")
    if events.count("REFERENCE_COMPLETED") != 2:
        raise RuntimeError("the process-pool completion events differ")
    print(
        json.dumps(
            {
                "status": "ZERO_TRAFFIC_LINUX_FORK_PREFLIGHT_PASSED",
                "contract_status": contract["status"],
                "python_version": platform.python_version(),
                "numpy_version": np.__version__,
                "scipy_version": scipy.__version__,
                "worker_count": 2,
                "traffic_evolution_performed": False,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )


if __name__ == "__main__":
    main()

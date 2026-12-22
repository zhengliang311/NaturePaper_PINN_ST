from __future__ import annotations

import importlib.util
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent / "t1_setvalued_e89de75"
RUNNER = (
    ROOT
    / "scripts"
    / "experiments"
    / "run_t1_downstream_mechanism_family_feasibility_extent_v01.py"
)
CONFIG = (
    ROOT
    / "configs"
    / "physics"
    / "t1_downstream_mechanism_family_feasibility_extent_v0.1.json"
)


def load_runner():
    specification = importlib.util.spec_from_file_location("t1_setvalued_preflight", RUNNER)
    if specification is None or specification.loader is None:
        raise RuntimeError("runner import specification is unavailable")
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


runner = load_runner()
config = json.loads(CONFIG.read_text(encoding="utf-8"))
context = runner._validate_contract(config)
maximum = config["execution_budget"]["maximum"]
expected = {
    "maximum_ltm_run_count": 91160,
    "maximum_total_solver_steps": 328176000,
    "maximum_ltm_link_steps": 1640880000,
    "maximum_exact_objective_evaluations": 869376,
}
actual = {key: int(maximum[key]) for key in expected}
if actual != expected:
    raise RuntimeError(f"maximum budget differs: {actual!r}")
if len(context["development_references"]) != 8:
    raise RuntimeError("development reference count differs")
if len(context["holdout_references"]) != 16:
    raise RuntimeError("holdout reference count differs")


def traffic_must_not_run(*args, **kwargs):
    raise RuntimeError("local traffic evolution was reached")


runner._execute_ltm = traffic_must_not_run
guard_output = Path(__file__).resolve().parent / "server_guard_output_must_not_exist"
try:
    runner.run_experiment(
        config,
        output_dir=guard_output,
        source_commit="e89de7518478",
        server_execution_ack=config["execution_policy"][
            "required_server_acknowledgement"
        ],
    )
except RuntimeError as error:
    if "declared server OS" not in str(error):
        raise
else:
    raise RuntimeError("local server boundary did not stop execution")
if guard_output.exists():
    raise RuntimeError("server boundary created local output")

print(
    json.dumps(
        {
            "status": "PREFLIGHT_PASSED_NO_TRAFFIC",
            "runner_imported": True,
            "contract_validated": True,
            "maximum_budget": actual,
            "development_reference_count": 8,
            "holdout_reference_count": 16,
            "local_server_boundary": "PASSED_BEFORE_OUTPUT_AND_TRAFFIC",
        },
        sort_keys=True,
    )
)

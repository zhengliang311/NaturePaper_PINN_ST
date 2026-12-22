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


specification = importlib.util.spec_from_file_location("t1_setvalued_remote_preflight", RUNNER)
if specification is None or specification.loader is None:
    raise RuntimeError("runner import specification is unavailable")
runner = importlib.util.module_from_spec(specification)
specification.loader.exec_module(runner)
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
if len(context["development_references"]) != 8 or len(context["holdout_references"]) != 16:
    raise RuntimeError("cohort reference counts differ")


def work_must_not_run(*args, **kwargs):
    raise RuntimeError("validation or traffic work was reached before acknowledgement")


runner._validate_contract = work_must_not_run
runner._execute_ltm = work_must_not_run
guard_output = Path(__file__).resolve().parent / "remote_guard_output_must_not_exist"
try:
    runner.run_experiment(
        config,
        output_dir=guard_output,
        source_commit="e89de7518478",
        server_execution_ack="WRONG_ACK_FOR_PREFLIGHT",
    )
except RuntimeError as error:
    if "acknowledgement is absent" not in str(error):
        raise
else:
    raise RuntimeError("server acknowledgement boundary did not stop execution")
if guard_output.exists():
    raise RuntimeError("acknowledgement boundary created output")

print(
    json.dumps(
        {
            "status": "REMOTE_PREFLIGHT_PASSED_NO_TRAFFIC",
            "runner_imported": True,
            "contract_validated": True,
            "maximum_budget": actual,
            "development_reference_count": 8,
            "holdout_reference_count": 16,
            "acknowledgement_boundary": "PASSED_BEFORE_VALIDATION_OUTPUT_AND_TRAFFIC",
        },
        sort_keys=True,
    )
)

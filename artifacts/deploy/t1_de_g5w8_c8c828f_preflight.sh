#!/usr/bin/env bash
set -euo pipefail

run_root=/home/erzhu419/NaturePaper_PINN_ST_runs/t1_de_g5w8_c8c828f
archive=/home/erzhu419/NaturePaper_PINN_ST_runs/t1_de_g5w8_c8c828f.tar.gz
python_bin=/home/erzhu419/NaturePaper_PINN_ST_envs/pinn_py311_torch260_cu118/bin/python

test ! -e "${run_root}"
mkdir -p "${run_root}/source"
tar -xzf "${archive}" -C "${run_root}/source"
rm -f "${archive}"
cd "${run_root}/source"

OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 "${python_bin}" - <<'PY'
import importlib.util
import io
import json
import sys
from pathlib import Path

import numpy as np

root = Path.cwd()
runner_path = root / "scripts/experiments/run_t1_de_global_search_g5_w8_cross_generator_v01.py"
config_path = root / "configs/physics/t1_de_global_search_g5_w8_cross_generator_v0.1.json"
module_name = "server_preflight_de_g5w8_c8c828f"
spec = importlib.util.spec_from_file_location(module_name, runner_path)
assert spec is not None and spec.loader is not None
runner = importlib.util.module_from_spec(spec)
sys.modules[module_name] = runner
spec.loader.exec_module(runner)

def forbidden(*args, **kwargs):
    raise AssertionError("server preflight must not evolve traffic")

runner.BASE._execute_ltm = forbidden
runner.BASE.DOWNSTREAM_RUNNER._run_ctm_reference = forbidden
config = json.loads(config_path.read_text(encoding="utf-8"))
validated = runner._validate_contract(config)
assert len(validated["development_references"]) == 10
assert len(validated["validation_references"]) == 16
assert np.__version__ == "2.4.4"

def fake_ctm_references(context, definitions, budget, log_handle):
    return [
        {
            **definition,
            "reference_generator": "ZERO_EVOLUTION_PREFLIGHT_STUB",
            "observations": np.zeros((40, 3), dtype=np.float64),
            "physical_diagnostics": {},
        }
        for definition in definitions
    ]

def fake_search(search_contract, search_context, search_input, runtime):
    runtime.budget["search_count"] += 1
    return {
        "candidate_mechanism": search_input.candidate_mechanism,
        "finite_feasible_set_nonempty": False,
        "minimum_residual_vehicles": 1.0,
    }

runner.D4._ctm_references = fake_ctm_references
runner._run_de_search = fake_search
states = [
    runner.ReferenceState(definition=row)
    for row in validated["development_references"][:2]
]
runner._parallel_apply(
    states,
    2,
    operation="SEARCH",
    config=config,
    validated=validated,
    stage="SERVER_ZERO_EVOLUTION_PROCESS_SMOKE",
    conditions=(("sparse_async", 3600),),
    log_handle=runner._LockedWriter(io.StringIO()),
)
assert [state.definition["reference_id"] for state in states] == [
    row["reference_id"] for row in validated["development_references"][:2]
]
assert all(len(state.rows) == 1 for state in states)
assert all(state.active_cache is None for state in states)
print("SERVER_ZERO_EVOLUTION_PROCESSPOOL_PREFLIGHT_OK")
print("PROCESS_WORKERS=2")
print("DEVELOPMENT_REFERENCES=10")
print("VALIDATION_REFERENCES=16")
PY

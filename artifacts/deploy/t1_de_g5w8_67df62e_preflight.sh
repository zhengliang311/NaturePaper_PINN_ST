#!/usr/bin/env bash
set -euo pipefail

run_root=/home/erzhu419/NaturePaper_PINN_ST_runs/t1_de_g5w8_67df62e
archive=/home/erzhu419/NaturePaper_PINN_ST_runs/t1_de_g5w8_67df62e.tar.gz
python_bin=/home/erzhu419/NaturePaper_PINN_ST_envs/pinn_py311_torch260_cu118/bin/python

test ! -e "${run_root}"
mkdir -p "${run_root}/source"
tar -xzf "${archive}" -C "${run_root}/source"
rm -f "${archive}"
cd "${run_root}/source"

"${python_bin}" - <<'PY'
import importlib.util
import inspect
import json
from pathlib import Path

import numpy as np

root = Path.cwd()
runner_path = root / "scripts/experiments/run_t1_de_global_search_g5_w8_cross_generator_v01.py"
config_path = root / "configs/physics/t1_de_global_search_g5_w8_cross_generator_v0.1.json"
spec = importlib.util.spec_from_file_location("server_preflight_de_g5w8", runner_path)
assert spec is not None and spec.loader is not None
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)

def forbidden(*args, **kwargs):
    raise AssertionError("server preflight must not evolve traffic")

runner.BASE._execute_ltm = forbidden
runner.BASE.DOWNSTREAM_RUNNER._run_ctm_reference = forbidden
config = json.loads(config_path.read_text(encoding="utf-8"))
validated = runner._validate_contract(config)
assert tuple(inspect.signature(runner._run_de_search).parameters) == (
    "search_contract",
    "search_context",
    "search_input",
    "runtime",
)
assert len(validated["development_references"]) == 10
assert len(validated["validation_references"]) == 16
assert np.__version__ == "2.4.4"
downstream = runner.BASE.PARENT_RUNNER
parent_config = validated["base_context"]["parent_config"]
for profile in config["validation_profiles"]:
    arm = downstream._supply_ctm_arm(parent_config, profile)
    start = float(profile["recovery_start_seconds"])
    duration = float(profile["recovery_duration_seconds"])
    assert arm["plateau_end_seconds"] == start
    assert arm["recovery_end_seconds"] == start + duration
print("SERVER_ZERO_EVOLUTION_PREFLIGHT_OK")
print("DEVELOPMENT_REFERENCES=10")
print("VALIDATION_REFERENCES=16")
PY

"""Check the deployed entries and finite arithmetic, without a traffic solve."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))
import numpy as np
import scipy
from threadpoolctl import threadpool_info
import run_t1_inventory_outer_evaluation as construction
import analyze_t1_inventory_outer_evaluation as analysis
from cascade_pinn.observations.cumulative_count_envelope import solve_graph
from cascade_pinn.observations.cumulative_count_envelope_check import check_solution


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", choices=("node004", "node005", "node006"), required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    profile = json.loads((ROOT / f"configs/environments/t1_inventory_outer_{args.node}_runtime.json").read_text())
    expected = profile["expected_runtime"]
    observed = {"system": platform.system(), "machine": platform.machine(), "kernel": platform.release(),
        "hostname": platform.node(), "python_executable": sys.executable, "python_version": platform.python_version(),
        "numpy_version": np.__version__, "numpy_file": np.__file__, "float64_itemsize": np.dtype(np.float64).itemsize,
        "cpu_affinity": sorted(os.sched_getaffinity(0)),
        "thread_environment": {k: os.environ.get(k) for k in expected["thread_environment"]}}
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    dirty = bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT, text=True))
    checks = {"source": commit == args.source_commit and not dirty, "runtime": observed == expected,
        "scipy": scipy.__version__ == "1.13.1", "blas_single_thread": all(p["num_threads"] == 1 for p in threadpool_info())}
    config = json.loads((ROOT / profile["design_path"]).read_text())
    construction.validate_config(config)
    analysis.validate_config(config)
    graph = {"vertices": [[0, "0"], [1, "0"]],
        "edges": [{"u": 0, "v": 1, "bound": "0"}, {"u": 1, "v": 0, "bound": "5"}],
        "target_nodes": [[0, 1]] * 3}
    solution = solve_graph(graph)
    check_solution(graph, solution)
    checks["finite_feasible_graph"] = solution["inventory_intervals_veh"] == [["0", "5"]] * 3
    graph["edges"][1]["bound"] = "-1"
    solution = solve_graph(graph)
    check_solution(graph, solution)
    checks["finite_incompatible_graph"] = solution["status"] == "INFEASIBLE"
    helpers = {}
    for script in ("scripts/run_t1_inventory_outer_evaluation.py", "scripts/analyze_t1_inventory_outer_evaluation.py",
                   "scripts/remote/run_t1_inventory_outer_evaluation.py", "scripts/remote/run_t1_inventory_outer_pool.py",
                   "scripts/summarize_t1_inventory_outer_evaluation.py"):
        result = subprocess.run([sys.executable, "-B", str(ROOT / script), "--help"], cwd=ROOT,
                                capture_output=True, text=True, timeout=15)
        helpers[script] = {"exit_code": result.returncode, "stderr": result.stderr[-2000:]}
    checks["entry_imports"] = all(v["exit_code"] == 0 for v in helpers.values())
    result = {"node": args.node, "source_commit": commit, "dirty": dirty, "runtime": observed,
        "scipy_version": scipy.__version__, "checks": checks, "entry_help": helpers,
        "ready_for_fixed_dispatch": all(checks.values()), "scientific_result": False, "new_traffic_solutions": 0}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, sort_keys=True)
    print(json.dumps(result))
    return 0 if result["ready_for_fixed_dispatch"] else 2


if __name__ == "__main__":
    raise SystemExit(main())

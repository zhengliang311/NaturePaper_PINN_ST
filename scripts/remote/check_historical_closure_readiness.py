"""Check this source's Linux entries and current dependencies; no traffic solve."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

import scipy
from threadpoolctl import threadpool_info

from run_t1_signal_reference_attempt import runtime, source

ROOT = Path(__file__).resolve().parents[2]
ENTRIES = ("scripts/run_t1_historical_closure_evaluation.py",
           "scripts/analyze_t1_historical_closure_evaluation.py",
           "scripts/remote/run_t1_historical_closure_evaluation.py",
           "scripts/remote/run_t1_historical_closure_pool.py",
           "scripts/merge_t1_historical_closure_evaluation.py")


def check(node, commit):
    profile_path = f"configs/environments/t1_historical_closure_{node}_runtime.json"
    profile = json.loads((ROOT / profile_path).read_text(encoding="utf-8"))
    expected = profile["expected_runtime"]
    observed, actual_source = runtime(list(expected["thread_environment"])), source()
    checks = {"source": actual_source["commit"] == commit and not actual_source["dirty"],
              "runtime": observed == expected, "scipy": scipy.__version__ == profile["scipy_version"],
              "blas_single_thread": all(p["num_threads"] == 1 for p in threadpool_info())}
    helps = {}
    for entry in ENTRIES:
        result = subprocess.run([sys.executable, "-B", str(ROOT / entry), "--help"], cwd=ROOT,
                                capture_output=True, text=True, timeout=15)
        helps[entry] = {"exit_code": result.returncode, "stderr": result.stderr[-2000:]}
    checks["entry_imports"] = all(item["exit_code"] == 0 for item in helps.values())
    dependency_result = subprocess.run(
        [sys.executable, "-B", str(ROOT / "scripts/remote/run_t1_historical_closure_evaluation.py"),
         "--check-runtime-imports"], cwd=ROOT, capture_output=True, text=True, timeout=15)
    dependency_record = {"exit_code": dependency_result.returncode,
                         "stdout": dependency_result.stdout[-2000:], "stderr": dependency_result.stderr[-2000:]}
    checks["parent_runtime_imports"] = dependency_result.returncode == 0
    if node == "gpu2":
        base = Path("/home/erzhu419/NaturePaper_PINN_ST_runs")
        old = base / "t1_competing_2e0ef42_r1"
        files = [old / "preflight.json", old / "host-completion.json", old / "0-process.json",
                 old / "1-process.json", old / "independent-analysis/independent-summary.json",
                 old / "independent-analysis/scientific-source-data.json",
                 base / "t1_competing_2e0ef42_stage/parent-exit.json"]
        checks["unchanged_side_provenance_available"] = all(p.is_file() for p in files)
    return {"node": node, "source_commit": actual_source["commit"], "dirty": actual_source["dirty"],
            "source_root": str(ROOT), "python_executable": sys.executable, "runtime_profile": profile_path,
            "runtime": observed, "physical_cpu_ids": profile["physical_cpu_ids"], "checks": checks,
            "entry_help": helps, "parent_runtime_imports": dependency_record,
            "admitted": all(checks.values()), "scientific_result": False,
            "new_traffic_solutions": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", choices=("node002", "node003", "node006", "gpu2"), required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = check(args.node, args.source_commit)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
    print(json.dumps(result), flush=True)
    return 0 if result["admitted"] else 2


if __name__ == "__main__":
    raise SystemExit(main())

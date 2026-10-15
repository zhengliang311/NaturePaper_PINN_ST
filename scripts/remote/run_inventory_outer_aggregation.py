"""Record the actual fixed merge process and current jump-server environment."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import subprocess
import sys

import numpy
import scipy


def snapshot(root):
    return {
        "source_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(),
        "dirty": bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=root, text=True)),
        "hostname": platform.node(), "kernel": platform.release(), "machine": platform.machine(),
        "python": sys.executable, "python_version": platform.python_version(),
        "numpy": numpy.__version__, "scipy": scipy.__version__,
        "cpu_affinity": sorted(os.sched_getaffinity(0)),
        "threads": {k: os.environ.get(k) for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("source-root", "manifest", "output-dir", "receipt-dir"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    args.receipt_dir.mkdir(parents=True, exist_ok=False)
    before = snapshot(args.source_root)
    if (before["source_commit"] != args.source_commit or before["dirty"]
            or before["python_version"] != "3.11.15" or before["numpy"] != "2.0.2"
            or before["scipy"] != "1.13.1" or any(v != "1" for v in before["threads"].values())):
        raise ValueError("fixed source or jump-server dependencies differ; no aggregation started")
    command = [sys.executable, "-B", str(args.source_root / "scripts/summarize_t1_inventory_outer_evaluation.py"),
        "--manifest", str(args.manifest), "--config", str(args.source_root / "configs/physics/t1_inventory_outer_evaluation_design.json"),
        "--source-commit", args.source_commit, "--output-dir", str(args.output_dir)]
    receipt = {"before": before, "started_at": datetime.now(timezone.utc).isoformat(),
        "parent_pid": os.getpid(), "command": command, "budget_seconds": 60,
        "actual_exit_code": None, "technical_timeout": False}
    with (args.receipt_dir / "stdout.log").open("xb") as stdout, (args.receipt_dir / "stderr.log").open("xb") as stderr:
        process = subprocess.Popen(command, cwd=args.source_root, stdout=stdout, stderr=stderr)
        receipt["child_pid"] = process.pid
        try:
            receipt["actual_exit_code"] = process.wait(timeout=75)
        except subprocess.TimeoutExpired:
            process.kill()
            receipt["actual_exit_code"] = process.wait()
            receipt["technical_timeout"] = True
    receipt.update(after=snapshot(args.source_root), finished_at=datetime.now(timezone.utc).isoformat())
    receipt["source_environment_unchanged"] = receipt["before"] == receipt["after"]
    with (args.receipt_dir / "actual-exit.json").open("x", encoding="utf-8") as stream:
        json.dump(receipt, stream, indent=2)
    print(json.dumps({k: receipt[k] for k in ("actual_exit_code", "technical_timeout", "source_environment_unchanged")}))
    return receipt["actual_exit_code"] if receipt["source_environment_unchanged"] else 3


if __name__ == "__main__":
    raise SystemExit(main())

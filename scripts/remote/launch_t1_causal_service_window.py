"""Run the fixed readout parent once and retain its actual process exit."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("stage-dir", "output-dir"):
        parser.add_argument("--" + key, required=True, type=Path)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    stage = args.stage_dir.resolve()
    root = Path(__file__).resolve().parents[2]
    names = [stage / n for n in ("launch.log", "parent-start.json", "parent-exit.json")]
    if not stage.is_dir() or args.output_dir.exists() or any(p.exists() for p in names):
        raise ValueError("inspect existing output or launch records; never launch twice")
    command = [sys.executable, "-B", str(root / "scripts/remote/run_t1_causal_service_window.py"),
        "--config", str(root / "configs/physics/t1_causal_service_window_readout_design.json"),
        "--runtime-profile", str(root / "configs/environments/t1_causal_service_window_gpu2_runtime.json"),
        "--output-dir", str(args.output_dir.resolve()), "--source-commit", args.source_commit]
    with names[0].open("x", encoding="utf-8") as log:
        process = subprocess.Popen(command, cwd=root, stdout=log, stderr=subprocess.STDOUT)
        receipt = {"parent_pid": process.pid, "source_commit": args.source_commit,
                   "command": command, "started_at_utc": datetime.now(timezone.utc).isoformat()}
        with names[1].open("x", encoding="utf-8") as stream:
            json.dump(receipt, stream, indent=2)
        code = process.wait()
        receipt.update(exit_code=code, finished_at_utc=datetime.now(timezone.utc).isoformat())
        with names[2].open("x", encoding="utf-8") as stream:
            json.dump(receipt, stream, indent=2)
    print(json.dumps({"actual_parent_exit_code": code}))
    return code


if __name__ == "__main__":
    raise SystemExit(main())

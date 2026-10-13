#!/usr/bin/env python3
"""Launch the fixed parent once and preserve its actual process exit."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys


def write_new(path, record):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(record, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("stage-dir", "config", "runtime-profile", "output-dir"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    stage = args.stage_dir.resolve()
    start_path, exit_path, log_path = [stage / name for name in
                                     ("parent-start.json", "parent-exit.json", "launch.log")]
    if not stage.is_dir() or any(path.exists() for path in (start_path, exit_path, log_path)):
        raise ValueError("existing stage and unused parent records required; inspect prior state first")
    parent = Path(__file__).with_name("run_t1_propagation_memory.py")
    command = [sys.executable, "-B", str(parent), "--config", str(args.config),
               "--runtime-profile", str(args.runtime_profile), "--source-commit", args.source_commit,
               "--output-dir", str(args.output_dir.resolve())]
    with log_path.open("x", encoding="utf-8", buffering=1) as log:
        process = subprocess.Popen(command, cwd=parent.parents[2], stdout=log, stderr=subprocess.STDOUT)
        common = {"watcher_pid": os.getpid(), "parent_pid": process.pid,
                  "source_commit": args.source_commit, "command": command,
                  "output_dir": str(args.output_dir.resolve()),
                  "started_at_utc": datetime.now(timezone.utc).isoformat()}
        write_new(start_path, common)
        exit_code = process.wait()
        write_new(exit_path, {**common, "finished_at_utc": datetime.now(timezone.utc).isoformat(),
                              "exit_code": exit_code})
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())

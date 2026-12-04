"""Submit clean 5-second 1-seed SUMO 1.25 preflight task on HPC shared NFS."""

import json
import pathlib
import subprocess

cmd = (
    "PY=/home/zhengliang01/NaturePaper_PINN_ST_envs/first_paper_cpu_20261015_r2/venv/bin/python; "
    'test -x "$PY" || PY=/home/zhengliang01/scheduleurm_work/paperb_env/bin/python3; '
    'echo "HOST=$(hostname) PY=$PY"; '
    '"$PY" -B /home/zhengliang01/scheduleurm_work/v6_sumo_stage/scripts/run_v6_r3_fair_sumo_worker.py '
    "--mode suite_b_main --city paris_bsg_osm --seeds 999 --policies Baseline_Fixed "
    "--net-dir /home/zhengliang01/scheduleurm_work/v6_sumo_stage/nets "
    "--work-dir /home/zhengliang01/scheduleurm_work/v6_sumo_stage/work "
    "--out-json /home/zhengliang01/scheduleurm_work/v6_sumo_stage/preflight_paris_s999.json "
    "--workers 1"
)

spec = {
    "description": "v6 R3 HPC 1-seed SUMO 1.25 preflight on shared NFS",
    "cmd": cmd,
    "cwd": "/home/zhengliang01/scheduleurm_work",
    "signature": "v6_r3_hpc_preflight_1seed_nostage",
    "allowed_nodes": ["node001", "node002", "node003", "node004", "node005", "node006"],
    "skip_launch_staging": True,
    "vram": 0, "cpu": 2, "ram_mb": 4096, "max_auto_retry": 0, "priority": "high",
    "allow_cpu_training": True,
    "cpu_training_justification": "Single-seed 5s SUMO 1.25 preflight verification on HPC shared NFS before sharded Stage R3 batch",
}

p = pathlib.Path("artifacts/local_data/v6_jobs/hpc_preflight_tiny.jsonl")
p.write_text(json.dumps(spec) + "\n", encoding="utf-8", newline="\n")
r = subprocess.run(
    [r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd", "submit-jsonl", "--file", str(p), "--trusted", "--json"],
    capture_output=True, text=True,
)
print("RC:", r.returncode, r.stdout, r.stderr)

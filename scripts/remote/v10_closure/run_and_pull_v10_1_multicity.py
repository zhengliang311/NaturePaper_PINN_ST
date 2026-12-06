#!/usr/bin/env python3
"""Run server-side canonical multi-city v10.1 analysis & pull compact summary JSON locally."""
from __future__ import annotations
import json
from pathlib import Path
import subprocess

ROOT = Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST")
SSH_KEY = r"C:\Users\Liang\.ssh\id_ed25519"
PROXY = "ssh -o ConnectTimeout=25 -o BatchMode=yes -W %h:%p scheduleurm-gpu1"
HOST = "zhengliang01@202.197.46.16"
STAGE = "/home/zhengliang01/scheduleurm_work/v10_sumo_stage"
PY = "/home/zhengliang01/NaturePaper_PINN_ST_envs/first_paper_cpu_20261015_r2/venv/bin/python"

cmd = f"{PY} {STAGE}/scripts/run_v10_1_multicity_analyze.py"
r = subprocess.run([
    "ssh", "-o", "ConnectTimeout=25", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=no",
    "-i", SSH_KEY, "-o", f"ProxyCommand={PROXY}", "-o", "IdentitiesOnly=yes", HOST, cmd,
], capture_output=True, text=True)
print("RC:", r.returncode)
print(r.stdout)
if r.stderr:
    print("STDERR:", r.stderr[-1500:])
if r.returncode != 0:
    raise SystemExit(r.returncode)

r2 = subprocess.run([
    "ssh", "-o", "ConnectTimeout=25", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=no",
    "-i", SSH_KEY, "-o", f"ProxyCommand={PROXY}", "-o", "IdentitiesOnly=yes", HOST,
    f"cat {STAGE}/outputs/v10_1_multicity_same_clock_summary.json",
], capture_output=True, check=True)
dst = ROOT / "artifacts/remote_evidence/v10_closure_20261205/v10_1_multicity_same_clock_summary.json"
dst.write_bytes(r2.stdout)
print(f"Pulled {dst.name} ({dst.stat().st_size:,} bytes)")

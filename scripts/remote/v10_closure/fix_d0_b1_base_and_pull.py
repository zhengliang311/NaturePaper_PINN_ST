#!/usr/bin/env python3
"""Confirm exact V10-2 demand_hash mismatch (d0_fa_b1 baseline diversion window),
upload fixed worker, re-run ONLY `v10_2b_d0_b1_base` (20 runs) via scheduleurm."""
from __future__ import annotations

import base64
from pathlib import Path
import subprocess

ROOT = Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST")
KEY = r"C:\Users\Liang\.ssh\id_ed25519"
HOST = "zhengliang01@202.197.46.16"
PX = "ssh -o ConnectTimeout=15 -o BatchMode=yes -W %h:%p scheduleurm-gpu1"
STAGE = "/home/zhengliang01/scheduleurm_work/v10_sumo_stage"
PY = "/home/zhengliang01/NaturePaper_PINN_ST_envs/first_paper_cpu_20261015_r2/venv/bin/python"
SC = r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd"

chk_src = (
    "import json, pathlib, collections\n"
    "m = collections.defaultdict(set)\n"
    f"for fp in pathlib.Path('{STAGE}/results_r2').glob('*.json'):\n"
    "    for r in json.loads(fp.read_text())['runs']:\n"
    "        m[(r['suite'], r['scenario'], r['submode'], r['seed'])].add(r['demand_hash'])\n"
    "bad = sorted({(k[0], k[1], k[2]) for k, v in m.items() if len(v) > 1})\n"
    "print('MISMATCHED_SUBMODES:', bad)\n"
)
b64 = base64.b64encode(chk_src.encode()).decode()
r_chk = subprocess.run([
    "ssh", "-i", KEY, "-o", "StrictHostKeyChecking=no", "-o", "BatchMode=yes",
    "-o", f"ProxyCommand={PX}", HOST,
    f"{PY} -c 'import base64; exec(base64.b64decode(\"{b64}\").decode())'",
], capture_output=True, text=True, check=True)
print(r_chk.stdout.strip())

# Upload fixed worker
wp = ROOT / "scripts/remote/v10_closure/run_v10_r2_movement_and_ppv_worker.py"
wp.write_bytes(wp.read_bytes().replace(b"\r\n", b"\n"))
subprocess.run([
    "scp", "-i", KEY, "-o", "StrictHostKeyChecking=no", "-o", "BatchMode=yes",
    "-o", f"ProxyCommand={PX}", str(wp), f"{HOST}:{STAGE}/scripts/run_v10_r2_movement_and_ppv_worker.py",
], check=True)

git_sha = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=str(ROOT), text=True).strip()
cmd = (
    f"{PY} {STAGE}/scripts/run_v10_r2_movement_and_ppv_worker.py "
    f"--suite v10_2b_matched_ppv --shard-id v10_2b_d0_b1_base --git-commit {git_sha} "
    f"--scenario slc_700e_sb_osm --submode d0_fa_b1 --param-tag frozen "
    f"--policies Baseline_Fixed --seeds 501-520 --tau-blind 30 --bypass-frac 0.2 "
    f"--inc-enabled 0 --false-alarm-trigger 0 --inc-dur-s 0 --alert-dur-s 360 --div-on 1 "
    f"--sawh-rho-hi 0.65 --sawh-hold-scale 0.75 --net-dir {STAGE}/nets --workers 10 "
    f"--out-json {STAGE}/results_r2/v10_2b_d0_b1_base.json"
)
r_sub = subprocess.run([
    SC, "submit", "--skip-launch-staging", "--max-auto-retry", "0",
    "--vram", "0", "--cpu", "10", "--ram-mb", "4096",
    "--project", "v10_closure",
    "--signature", "NaturePaper_PINN_ST/v10_2b_d0_b1_base_fixdiv",
    "--description", "v10.0 fix d0_fa_b1 baseline diversion window [630,1140] matching false-alarm trigger (20 runs)",
    "--cwd", STAGE, "--cmd", cmd,
    "--allowed-node", "node001", "--allowed-node", "node004",
    "--allowed-node", "node005", "--allowed-node", "node006", "--allowed-node", "node007",
], capture_output=True, text=True, check=True)
print("Submitted:", r_sub.stdout.strip().splitlines()[0])
subprocess.run([SC, "dispatch"], capture_output=True, text=True)
print("Dispatched!")

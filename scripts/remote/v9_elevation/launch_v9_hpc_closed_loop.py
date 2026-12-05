#!/usr/bin/env python3
"""v9.0 Stage E2 Launcher: Upload dynamic multi-event closed-loop worker to HPC NFS and dispatch
20 parallel shards (1,000 continuous 5,400-s real-OSM SLC shifts = 3,000 alert episodes) across
idle HPC nodes (node001..node006) via scheduleurm."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess

ROOT = Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST")
SCHED_CMD = r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd"
SSH_KEY = r"C:\Users\Liang\.ssh\id_ed25519"
HPC_HOST = "zhengliang01@202.197.46.16"
PROXY_CMD = "ssh -o ConnectTimeout=15 -o BatchMode=yes -W %h:%p scheduleurm-gpu1"

REMOTE_PY = "/home/zhengliang01/NaturePaper_PINN_ST_envs/first_paper_cpu_20261015_r2/venv/bin/python"
REMOTE_STAGE = "/home/zhengliang01/scheduleurm_work/v8_sumo_stage"
REMOTE_SCRIPTS = f"{REMOTE_STAGE}/scripts"
REMOTE_NETS = f"{REMOTE_STAGE}/nets"
REMOTE_V9_RES = f"{REMOTE_STAGE}/v9_closed_loop_results_v2"
ALLOWED_NODES = ["node001", "node002", "node003", "node004", "node005", "node006", "node007"]

OUT_MAN = ROOT / "artifacts/remote_evidence/v9_elevation_20261205/manifests/v9_closed_loop_submitted.json"
OUT_MAN.parent.mkdir(parents=True, exist_ok=True)


def run_ssh(cmd: str) -> str:
    full = [
        "ssh", "-i", SSH_KEY, "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=15",
        "-o", "ServerAliveInterval=10", "-o", "ServerAliveCountMax=3", "-o", "BatchMode=yes",
        "-o", f"ProxyCommand={PROXY_CMD}", HPC_HOST, cmd,
    ]
    r = subprocess.run(full, capture_output=True, text=True, encoding="utf-8", errors="replace", check=True, timeout=60)
    return r.stdout


def run_scp(local_paths: list[Path], remote_dir: str) -> None:
    full = [
        "scp", "-i", SSH_KEY, "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=15",
        "-o", "ServerAliveInterval=10", "-o", "ServerAliveCountMax=3", "-o", "BatchMode=yes",
        "-o", f"ProxyCommand={PROXY_CMD}",
        *[str(p) for p in local_paths],
        f"{HPC_HOST}:{remote_dir}/",
    ]
    subprocess.run(full, check=True, timeout=60)


def main() -> int:
    # 1. Stage v9 worker & merger right alongside v8 worker on HPC NFS
    print(f"Creating {REMOTE_V9_RES} on HPC...", flush=True)
    run_ssh(f"mkdir -p {REMOTE_V9_RES}")
    print("Uploading fixed v9 worker & merger...", flush=True)
    run_scp([
        ROOT / "scripts/remote/v9_elevation/run_v9_dynamic_closed_loop_worker.py",
        ROOT / "scripts/remote/v9_elevation/run_v9_merge_closed_loop.py",
    ], REMOTE_SCRIPTS)
    print("Staged v9 closed-loop worker & merger on HPC NFS.", flush=True)

    # 2. Submit 20 shards: 10 shards for bypass20_fixedhold (seeds 9001..9100), 10 for nobypass_dir_sawh (9001..9100)
    #    Each shard = 10 shifts x 5 trigger policies = 50 runs on 10 CPU workers (~28 s wall-clock!)
    submitted = []
    for mode in ("bypass20_fixedhold", "nobypass_dir_sawh"):
        for bi in range(10):
            s0 = 9001 + bi * 10
            s1 = s0 + 9
            sid = f"v9_cl_{mode[:6]}_s{bi:02d}"
            out_json = f"{REMOTE_V9_RES}/{sid}.json"
            remote_cmd = (
                f"{REMOTE_PY} {REMOTE_SCRIPTS}/run_v9_dynamic_closed_loop_worker.py "
                f"--shard-id {sid} --control-mode {mode} --seed-start {s0} --seed-end {s1} "
                f"--net-dir {REMOTE_NETS} --workers 10 --out-json {out_json}"
            )
            sub_cmd = [
                SCHED_CMD, "submit",
                "--skip-launch-staging",
                "--max-auto-retry", "0",
                "--vram", "0",
                "--cpu", "10",
                "--ram-mb", "4096",
                "--project", "v9_closed_loop",
                "--signature", f"NaturePaper_PINN_ST/v9_r2_{sid}",
                "--description", f"v9.0 E2 exact-v8 dynamic closed-loop {sid} (50 x 5400s runs)",
                "--cwd", REMOTE_STAGE,
                "--cmd", remote_cmd,
            ]
            for nd in ALLOWED_NODES:
                sub_cmd.extend(["--allowed-node", nd])
            r = subprocess.run(sub_cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=True)
            out_line = (r.stdout + "\n" + r.stderr).strip()
            tid = ""
            for tok in out_line.split():
                if tok.startswith("t") and tok[1:].isdigit():
                    tid = tok
                    break
            submitted.append({"shard_id": sid, "task_id": tid, "mode": mode, "seeds": [s0, s1], "out_json": out_json})
            print(f"Submitted {sid:22s} -> {tid}", flush=True)

    OUT_MAN.write_text(json.dumps({"n_shards": len(submitted), "total_runs": 1000, "shards": submitted}, indent=2), encoding="utf-8")
    print(f"Saved manifest ({len(submitted)} shards, 1,000 runs) to {OUT_MAN}. Dispatching...", flush=True)
    subprocess.run([SCHED_CMD, "dispatch"], check=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

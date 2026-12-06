#!/usr/bin/env python3
"""Check v10.1 multi-city SUMO shard status in scheduleurm queue & on HPC."""
from __future__ import annotations
from collections import Counter
import json
from pathlib import Path
import subprocess

q = json.loads(Path(r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\queue.json").read_text(encoding="utf-8"))
sub = [t for t in q.get("tasks", []) if t.get("id", "") >= "t44765" and t.get("project") == "v10_closure"]
print("Hot queue counts:", dict(Counter(t.get("status") for t in sub)), f"(n={len(sub)})")
by_node = Counter(f"{t.get('node')}:{t.get('status')}" for t in sub if t.get("status") in ("running", "launching", "failed"))
if by_node:
    print("By node:", dict(sorted(by_node.items())))
failed = [(t["id"], t.get("signature"), t.get("exit_code")) for t in sub if t.get("status") == "failed"]
if failed:
    print("FAILED:", failed[:10])

SSH_KEY = r"C:\Users\Liang\.ssh\id_ed25519"
PROXY = "ssh -o ConnectTimeout=25 -o BatchMode=yes -W %h:%p scheduleurm-gpu1"
HOST = "zhengliang01@202.197.46.16"
py = "/home/zhengliang01/NaturePaper_PINN_ST_envs/first_paper_cpu_20261015_r2/venv/bin/python"
cmd = f"{py} -c \"import glob, os; base='/home/zhengliang01/scheduleurm_work/v10_sumo_stage/results_v10_1'; print('PARIS', len(glob.glob(base+'/paris/*.json')), '/28 | BCN', len(glob.glob(base+'/bcn_1875/*.json')), '/28 | F360', len(glob.glob(base+'/bcn_fixed360/*.json')), '/4')\""
r = subprocess.run([
    "ssh", "-o", "ConnectTimeout=25", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=no",
    "-i", SSH_KEY, "-o", f"ProxyCommand={PROXY}", "-o", "IdentitiesOnly=yes", HOST, cmd,
], capture_output=True, text=True)
print("REMOTE:", r.stdout.strip())
if r.returncode != 0:
    print("SSH_ERR:", r.stderr.strip()[:250])

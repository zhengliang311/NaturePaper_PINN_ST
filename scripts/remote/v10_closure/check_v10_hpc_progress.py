#!/usr/bin/env python3
"""Check exact completed JSON shard counts & any missing shard IDs on HPC NFS."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess

ROOT = Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST")
SSH_KEY = r"C:\Users\Liang\.ssh\id_ed25519"
HPC_HOST = "zhengliang01@202.197.46.16"
PROXY_CMD = "ssh -o ConnectTimeout=15 -o BatchMode=yes -W %h:%p scheduleurm-gpu1"
STAGE = "/home/zhengliang01/scheduleurm_work/v10_sumo_stage"

cmd = (
    f"python3 -c 'import json, pathlib; s=pathlib.Path(\"{STAGE}\"); "
    f"print(json.dumps({{k: sorted(p.stem for p in (s/k).glob(\"*.json\")) for k in (\"results_r2\",\"results_r3_c1\",\"results_r3_c3\",\"results_r3_shifts\",\"outputs\")}}))'"
)
r = subprocess.run([
    "ssh", "-i", SSH_KEY, "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=15",
    "-o", "BatchMode=yes", "-o", f"ProxyCommand={PROXY_CMD}", HPC_HOST, cmd,
], capture_output=True, text=True, check=True)
d = json.loads(r.stdout.strip())
man_dir = ROOT / "artifacts/remote_evidence/v10_closure_20261205/manifests"
r2_sub = json.loads((man_dir / "v10_r2_submitted_shards.json").read_text())["submitted"]
r3_sub = json.loads((man_dir / "v10_r3_phaseA_submitted.json").read_text())["submitted"]
miss_r2 = [(x["shard_id"], x["task_id"]) for x in r2_sub if x["shard_id"] not in set(d["results_r2"])]
miss_c3 = [(x["shard_id"], x["task_id"]) for x in r3_sub if "c3_" in x["shard_id"] and x["shard_id"] not in set(d["results_r3_c3"])]
print(f"R2: {len(d['results_r2'])}/51  missing={miss_r2}")
print(f"C1: {len(d['results_r3_c1'])}/10")
print(f"C3: {len(d['results_r3_c3'])}/52  missing={miss_c3}")
print(f"SH: {len(d['results_r3_shifts'])}  files={d['results_r3_shifts'][:10]}")
print(f"OUT: {d['outputs']}")

# Also show queue.json status for any missing task IDs
q = json.load(open(r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\queue.json", encoding="utf-8"))
by_id = {t["id"]: t for t in q.get("tasks", [])}
for sid, tid in miss_r2 + miss_c3:
    t = by_id.get(tid, {})
    print(f"  MISS {tid} ({sid}): status={t.get('status')} node={t.get('node')} rc={t.get('exit_code')} note={str(t.get('last_error',''))[:100]}")

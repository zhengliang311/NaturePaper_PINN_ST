#!/usr/bin/env python3
"""Verify 153/153 HPC shards (5,420 runs), run Stage V10-4 canonical server-side statistical
compilation on HPC, and pull compact `v10_master_statistics.json` to local workspace."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess

ROOT = Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST")
SSH_KEY = r"C:\Users\Liang\.ssh\id_ed25519"
HPC_HOST = "zhengliang01@202.197.46.16"
PROXY_CMD = "ssh -o ConnectTimeout=15 -o BatchMode=yes -W %h:%p scheduleurm-gpu1"
REMOTE_PY = "/home/zhengliang01/NaturePaper_PINN_ST_envs/first_paper_cpu_20261015_r2/venv/bin/python"
STAGE = "/home/zhengliang01/scheduleurm_work/v10_sumo_stage"
LOCAL_OUT = ROOT / "artifacts/remote_evidence/v10_closure_20261205/v10_master_statistics.json"


def ssh(cmd: str) -> str:
    r = subprocess.run([
        "ssh", "-i", SSH_KEY, "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=15",
        "-o", "BatchMode=yes", "-o", f"ProxyCommand={PROXY_CMD}", HPC_HOST, cmd,
    ], capture_output=True, text=True)
    if r.returncode != 0:
        print("SSH STDERR:", r.stderr)
        print("SSH STDOUT:", r.stdout)
        raise SystemExit(r.returncode)
    return r.stdout


def main() -> int:
    chk = ssh(
        f"python3 -c 'import json, pathlib; s=pathlib.Path(\"{STAGE}\"); "
        f"print(json.dumps({{k: sorted(p.stem for p in (s/k).glob(\"*.json\")) for k in (\"results_r2\",\"results_r3_c1\",\"results_r3_c3\",\"results_r3_shifts\")}}))'"
    )
    d = json.loads(chk.strip())
    counts = {k: len(v) for k, v in d.items()}
    print("HPC shard counts:", counts)
    if counts != {"results_r2": 51, "results_r3_c1": 10, "results_r3_c3": 52, "results_r3_shifts": 40}:
        # Identify exact missing shift shard names
        exp_sh = []
        for bf in (0, 20):
            for s0 in (1, 11, 21, 31):
                exp_sh.append(f"v10_r3_sh_b{bf}_base_{s0:02d}_{s0+9:02d}")
                for cm in ("fh", "sd"):
                    for g in ("g1", "g2"):
                        exp_sh.append(f"v10_r3_sh_b{bf}_{cm}_{g}_{s0:02d}_{s0+9:02d}")
        miss_sh = sorted(set(exp_sh) - set(d["results_r3_shifts"]))
        print("Missing shift shards:", miss_sh)
        q = json.load(open(r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\queue.json", encoding="utf-8"))
        for ms in miss_sh:
            for t in q["tasks"]:
                if t.get("signature", "").endswith("/" + ms):
                    print(f"  {t['id']} {ms}: status={t.get('status')} node={t.get('node')} pid={t.get('pid')}")
        return 2

    # Upload run_v10_master_analysis.py (LF normalized)
    ap = ROOT / "scripts/remote/v10_closure/run_v10_master_analysis.py"
    ap.write_bytes(ap.read_bytes().replace(b"\r\n", b"\n"))
    subprocess.run([
        "scp", "-i", SSH_KEY, "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=15",
        "-o", "BatchMode=yes", "-o", f"ProxyCommand={PROXY_CMD}",
        str(ap), f"{HPC_HOST}:{STAGE}/scripts/run_v10_master_analysis.py",
    ], check=True)
    print("Uploaded run_v10_master_analysis.py. Executing strictly on HPC (10,000-resample bootstraps)...")
    res = ssh(
        f"{REMOTE_PY} {STAGE}/scripts/run_v10_master_analysis.py "
        f"--stage-dir {STAGE} "
        f"--v9-cl-dir /home/zhengliang01/scheduleurm_work/v8_sumo_stage/v9_closed_loop_results_v2 "
        f"--out-json {STAGE}/outputs/v10_master_statistics.json"
    )
    print("HPC Master Stats Result:\n", res.strip())

    # Pull compact master statistics JSON
    LOCAL_OUT.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        "scp", "-i", SSH_KEY, "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=15",
        "-o", "BatchMode=yes", "-o", f"ProxyCommand={PROXY_CMD}",
        f"{HPC_HOST}:{STAGE}/outputs/v10_master_statistics.json", str(LOCAL_OUT),
    ], check=True)
    print(f"Pulled {LOCAL_OUT.name}: {LOCAL_OUT.stat().st_size:,} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

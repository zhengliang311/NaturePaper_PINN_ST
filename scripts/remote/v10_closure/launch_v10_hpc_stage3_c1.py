#!/usr/bin/env python3
"""Stage V10-3 ultra-parallel HPC launcher — Phase A:
  - Step C1: `1..500` Baseline_Fixed (`b0=0.0`, causal feature collection) + `301..500` Baseline_Fixed (`b1=0.20`)
  - Step C3 Single-Incident Counterfactuals on ALL `200` held-out test incidents (`301..500`):
      * PURE `2x2` Bypass (`0%` vs `20%`) x Controller (`FixedHold_Causal` vs `SA_WH_Dir_Causal`) factorial!
      * Oracle-exit comparator (`FixedHold_OracleExit`, `SA_WH_Dir_OracleExit`) at both `0%` & `20%`!
      * True movement-level `Varaiya_Exact` & `Gregoire_Exact` at `0%` & `20%`!
All dispatched in parallel across `node001..node007` (zero dependence on fitted model!).
"""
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
REMOTE_STAGE = "/home/zhengliang01/scheduleurm_work/v10_sumo_stage"
REMOTE_WORKER = f"{REMOTE_STAGE}/scripts/run_v10_r3_same_clock_worker.py"
REMOTE_FITTER = f"{REMOTE_STAGE}/scripts/run_v10_r3_fit_and_aci.py"
REMOTE_NETS = f"{REMOTE_STAGE}/nets"

ALLOWED_NODES = ["node001", "node002", "node003", "node004", "node005", "node006", "node007"]


def get_git_head() -> str:
    return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=str(ROOT), text=True).strip()


def run_ssh(cmd: str) -> str:
    r = subprocess.run([
        "ssh", "-o", "ConnectTimeout=15", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=no",
        "-i", SSH_KEY, "-o", f"ProxyCommand={PROXY_CMD}", "-o", "IdentitiesOnly=yes",
        HPC_HOST, cmd,
    ], capture_output=True, text=True, check=True)
    return r.stdout


def run_scp(local_p: Path, remote_p: str) -> None:
    subprocess.run([
        "scp", "-o", "ConnectTimeout=15", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=no",
        "-i", SSH_KEY, "-o", f"ProxyCommand={PROXY_CMD}", "-o", "IdentitiesOnly=yes",
        str(local_p), f"{HPC_HOST}:{remote_p}",
    ], check=True)


def main() -> int:
    git_sha = get_git_head()
    for fn in ("run_v10_r3_same_clock_worker.py", "run_v10_r3_fit_and_aci.py"):
        p = ROOT / "scripts/remote/v10_closure" / fn
        p.write_bytes(p.read_bytes().replace(b"\r\n", b"\n"))
    run_ssh(f"mkdir -p {REMOTE_STAGE}/results_r3_c1 {REMOTE_STAGE}/results_r3_c3 {REMOTE_STAGE}/results_r3_shifts {REMOTE_STAGE}/outputs")
    run_scp(ROOT / "scripts/remote/v10_closure/run_v10_r3_same_clock_worker.py", REMOTE_WORKER)
    run_scp(ROOT / "scripts/remote/v10_closure/run_v10_r3_fit_and_aci.py", REMOTE_FITTER)

    shards = []
    manifest_c1 = []
    manifest_c3 = []

    # 1. C1 baseline collection: 1..500 @ b0=0.0 (10 shards of 50 runs, 10 workers each!)
    for i0 in range(1, 501, 50):
        i1 = i0 + 49
        sid = f"v10_r3_c1_b0_{i0:03d}_{i1:03d}"
        out_j = f"{REMOTE_STAGE}/results_r3_c1/{sid}.json"
        for k in range(i0, i1 + 1):
            manifest_c1.append({"mode": "c1_collect", "inc_id": k, "bypass_frac": 0.0, "arm": "Baseline_Fixed"})
        shards.append({
            "shard_id": sid, "n_runs": 50, "workers": 10, "out_json": out_j,
            "cmd": f"{REMOTE_PY} {REMOTE_WORKER} --mode c1_collect --shard-id {sid} --git-commit {git_sha} --id-range {i0}-{i1} --bypass-frac 0.0 --arms Baseline_Fixed --net-dir {REMOTE_NETS} --workers 10 --out-json {out_j}",
        })

    # 2. C3 counterfactuals on held-out test 301..500 (chunks of 50 incidents = 4 chunks!)
    #    - b1=0.20 Baseline_Fixed (200 runs, 4 shards)
    #    - b0=0.00 & b1=0.20: FixedHold_Causal, SA_WH_Dir_Causal (800 runs, 16 shards)
    #    - b0=0.00 & b1=0.20: FixedHold_OracleExit, SA_WH_Dir_OracleExit (400? 800 runs -> combine 2 arms per 25-inc shard? Wait: 50 runs/shard x 10 workers = ~120 s!)
    #    - b0=0.00 & b1=0.20: Varaiya_Exact, Gregoire_Exact (800 runs, 16 shards -> 25 inc x 2 arms = 50 runs/shard)
    arm_groups = [
        ("b1_base", 0.20, ["Baseline_Fixed"]),
        ("b0_fh_c", 0.00, ["FixedHold_Causal"]),
        ("b0_sd_c", 0.00, ["SA_WH_Dir_Causal"]),
        ("b1_fh_c", 0.20, ["FixedHold_Causal"]),
        ("b1_sd_c", 0.20, ["SA_WH_Dir_Causal"]),
        ("b0_fh_o", 0.00, ["FixedHold_OracleExit"]),
        ("b0_sd_o", 0.00, ["SA_WH_Dir_OracleExit"]),
        ("b1_fh_o", 0.20, ["FixedHold_OracleExit"]),
        ("b1_sd_o", 0.20, ["SA_WH_Dir_OracleExit"]),
        ("b0_var", 0.00, ["Varaiya_Exact"]),
        ("b0_greg", 0.00, ["Gregoire_Exact"]),
        ("b1_var", 0.20, ["Varaiya_Exact"]),
        ("b1_greg", 0.20, ["Gregoire_Exact"]),
    ]
    for tag, bf, arms in arm_groups:
        for i0 in range(301, 501, 50):
            i1 = i0 + 49
            sid = f"v10_r3_c3_{tag}_{i0}_{i1}"
            out_j = f"{REMOTE_STAGE}/results_r3_c3/{sid}.json"
            for k in range(i0, i1 + 1):
                for a in arms:
                    manifest_c3.append({"mode": "c3_counterfactual", "inc_id": k, "bypass_frac": round(bf, 4), "arm": a})
            shards.append({
                "shard_id": sid, "n_runs": 50 * len(arms), "workers": 10, "out_json": out_j,
                "cmd": f"{REMOTE_PY} {REMOTE_WORKER} --mode c3_counterfactual --shard-id {sid} --git-commit {git_sha} --id-range {i0}-{i1} --bypass-frac {bf} --arms {','.join(arms)} --net-dir {REMOTE_NETS} --workers 10 --out-json {out_j}",
            })

    man_dir = ROOT / "artifacts/remote_evidence/v10_closure_20261205/manifests"
    man_dir.mkdir(parents=True, exist_ok=True)
    m_c1_p = man_dir / "v10_r3_c1_expected_manifest.jsonl"
    m_c3_p = man_dir / "v10_r3_c3_expected_manifest.jsonl"
    m_c1_p.write_text("\n".join(json.dumps(r) for r in manifest_c1) + "\n", encoding="utf-8", newline="\n")
    m_c3_p.write_text("\n".join(json.dumps(r) for r in manifest_c3) + "\n", encoding="utf-8", newline="\n")
    run_scp(m_c1_p, f"{REMOTE_STAGE}/manifests/v10_r3_c1_expected_manifest.jsonl")
    run_scp(m_c3_p, f"{REMOTE_STAGE}/manifests/v10_r3_c3_expected_manifest.jsonl")

    done_ls = run_ssh(f"ls -1 {REMOTE_STAGE}/results_r3_c1/*.json {REMOTE_STAGE}/results_r3_c3/*.json 2>/dev/null || true")
    done_names = {Path(ln.strip()).name for ln in done_ls.splitlines() if ln.strip()}
    print(f"V10-3 Phase A: {len(manifest_c1)} C1 + {len(manifest_c3)} C3 = {len(manifest_c1)+len(manifest_c3)} runs across {len(shards)} shards ({len(done_names)} already done).")

    submitted = []
    for sh in shards:
        if f"{sh['shard_id']}.json" in done_names:
            continue
        args = [
            SCHED_CMD, "submit",
            "--skip-launch-staging",
            "--max-auto-retry", "0",
            "--vram", "0",
            "--cpu", str(sh["workers"]),
            "--ram-mb", "4096",
            "--project", "v10_closure",
            "--signature", f"NaturePaper_PINN_ST/{sh['shard_id']}",
            "--description", f"v10.0 Stage V10-3 shard {sh['shard_id']} ({sh['n_runs']} runs)",
            "--cwd", REMOTE_STAGE,
            "--cmd", sh["cmd"],
        ]
        for nd in ALLOWED_NODES:
            args += ["--allowed-node", nd]
        r = subprocess.run(args, capture_output=True, text=True, check=True)
        line = (r.stdout or "").strip().splitlines()[0] if (r.stdout or "").strip() else ""
        tid = line.split()[1] if line.startswith("submitted ") else "unknown"
        submitted.append({"shard_id": sh["shard_id"], "task_id": tid, "n_runs": sh["n_runs"], "out_json": sh["out_json"]})

    print(f"Submitted {len(submitted)} V10-3 Phase A shards.")
    disp = subprocess.run([SCHED_CMD, "dispatch"], capture_output=True, text=True)
    print("Dispatch RC=", disp.returncode)

    (man_dir / "v10_r3_phaseA_submitted.json").write_text(json.dumps({
        "git_commit": git_sha,
        "n_c1": len(manifest_c1),
        "n_c3": len(manifest_c3),
        "total_shards": len(shards),
        "submitted": submitted,
    }, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

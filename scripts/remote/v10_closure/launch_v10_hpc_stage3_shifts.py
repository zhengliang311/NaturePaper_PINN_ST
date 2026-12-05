#!/usr/bin/env python3
"""Stage V10-3 Phase B launcher:
  1. First executes `run_v10_r3_fit_and_aci.py` on HPC (fits frozen L2 LogReg + GBDT strictly on
     180 train, calibrates on 120 cal, runs live chronological delayed-feedback Mondrian ACI on
     200 test incidents, saves `v10_r3_model_bundle.json`).
  2. Launches 40 paired continuous 90-min (5,400-s) multi-event live-predictor shifts in parallel:
     - First runs Baseline_Fixed (`b0` & `b1`, 80 runs = 8 shards) to extract independent unmitigated
       oracle event labels `ev_y_065` -> `shift_oracle_labels.json`
     - Or with `--phase all-arms`, runs `Always_Meter`, `EqualRate_Prob`, `Live_Conformal_1`, and
       `Oracle_TrueLabel` across the PURE `2x2` (`0%/20%` x `FixedHold/SA_WH_Dir`) factorial = 640 runs
       across 32 ultra-parallel shards!
"""
from __future__ import annotations

import argparse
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


def submit_shard(sid: str, workers: int, cmd: str, desc: str) -> str:
    args = [
        SCHED_CMD, "submit",
        "--skip-launch-staging", "--max-auto-retry", "0",
        "--vram", "0", "--cpu", str(workers), "--ram-mb", "4096",
        "--project", "v10_closure",
        "--signature", f"NaturePaper_PINN_ST/{sid}",
        "--description", desc,
        "--cwd", REMOTE_STAGE,
        "--cmd", cmd,
    ]
    for nd in ALLOWED_NODES:
        args += ["--allowed-node", nd]
    r = subprocess.run(args, capture_output=True, text=True, check=True)
    ln = (r.stdout or "").strip().splitlines()[0]
    return ln.split()[1] if ln.startswith("submitted ") else "unknown"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--step", required=True, choices=["fit_and_base", "all_arms", "master_stats"])
    args = ap.parse_args()
    git_sha = get_git_head()
    man_dir = ROOT / "artifacts/remote_evidence/v10_closure_20261205/manifests"
    man_dir.mkdir(parents=True, exist_ok=True)
    bundle_p = f"{REMOTE_STAGE}/outputs/v10_r3_model_bundle.json"
    c2_sum_p = f"{REMOTE_STAGE}/outputs/v10_r3_forecast_and_aci_summary.json"
    oracle_p = f"{REMOTE_STAGE}/outputs/v10_r3_shift_oracle_labels.json"

    if args.step == "fit_and_base":
        # Run fast C2 fitting & live delayed ACI strictly on HPC (takes <3 s)
        out_fit = run_ssh(
            f"{REMOTE_PY} {REMOTE_STAGE}/scripts/run_v10_r3_fit_and_aci.py "
            f"--c1-dir {REMOTE_STAGE}/results_r3_c1 --target-key y_065 "
            f"--out-bundle {bundle_p} --out-summary {c2_sum_p}"
        )
        print("C2 fit & delayed ACI result:\n", out_fit)
        # Submit 8 baseline shift shards (40 shifts x {0%, 20% bypass} = 80 runs!)
        sub = []
        for bf in (0.0, 0.20):
            bt = f"b{int(bf*100)}"
            for s0 in range(1, 41, 10):
                s1 = s0 + 9
                sid = f"v10_r3_sh_{bt}_base_{s0:02d}_{s1:02d}"
                oj = f"{REMOTE_STAGE}/results_r3_shifts/{sid}.json"
                cmd = (
                    f"{REMOTE_PY} {REMOTE_WORKER} --mode c3_continuous_shift --shard-id {sid} "
                    f"--git-commit {git_sha} --id-range {s0}-{s1} --bypass-frac {bf} "
                    f"--ctrl-modes FixedHold --trigger-pols Baseline_Fixed "
                    f"--model-bundle-json {bundle_p} --net-dir {REMOTE_STAGE}/nets --workers 10 --out-json {oj}"
                )
                tid = submit_shard(sid, 10, cmd, f"v10.0 continuous shift baseline {sid}")
                sub.append({"shard_id": sid, "task_id": tid})
        subprocess.run([SCHED_CMD, "dispatch"], check=False)
        print(f"Submitted {len(sub)} baseline continuous-shift shards:", sub)

    elif args.step == "all_arms":
        # Build shift_oracle_labels.json on HPC from completed baseline shift shards (zero quote escaping!)
        import base64
        py_src = (
            "import json, pathlib\n"
            f"d = {{}}\n"
            f"for fp in sorted(pathlib.Path('{REMOTE_STAGE}/results_r3_shifts').glob('v10_r3_sh_*_base_*.json')):\n"
            f"    for r in json.loads(fp.read_text())['runs']:\n"
            f"        d[f\"{{r['shift_id']}}_{{r['bypass_frac']:.2f}}\"] = r['ev_y_065']\n"
            f"assert len(d) == 80, f'Expected 80 baseline shift labels, got {{len(d)}}'\n"
            f"pathlib.Path('{oracle_p}').write_text(json.dumps(d, indent=2))\n"
            f"print('Oracle labels built:', len(d), 'pos_b0=', sum(sum(v) for k,v in d.items() if k.endswith('0.00')), 'pos_b20=', sum(sum(v) for k,v in d.items() if k.endswith('0.20')))\n"
        )
        b64 = base64.b64encode(py_src.encode("utf-8")).decode("ascii")
        print(run_ssh(f"{REMOTE_PY} -c 'import base64; exec(base64.b64decode(\"{b64}\").decode())'"))

        # Write full immutable manifest for ALL 80 base + 640 active = 720 continuous 90-min runs!
        manifest = []
        for bf in (0.0, 0.20):
            for s in range(1, 41):
                manifest.append({"shift_id": s, "bypass_frac": round(bf, 2), "ctrl_mode": "FixedHold", "trigger_pol": "Baseline_Fixed"})
                for cm in ("FixedHold", "SA_WH_Dir"):
                    for tp in ("Always_Meter", "EqualRate_Prob", "Live_Conformal_1", "Oracle_TrueLabel"):
                        manifest.append({"shift_id": s, "bypass_frac": round(bf, 2), "ctrl_mode": cm, "trigger_pol": tp})
        mp = man_dir / "v10_r3_shifts_expected_manifest.jsonl"
        mp.write_text("\n".join(json.dumps(r) for r in manifest) + "\n", encoding="utf-8", newline="\n")
        run_scp(mp, f"{REMOTE_STAGE}/manifests/v10_r3_shifts_expected_manifest.jsonl")

        done_ls = run_ssh(f"ls -1 {REMOTE_STAGE}/results_r3_shifts/*.json 2>/dev/null || true")
        done_names = {Path(ln.strip()).name for ln in done_ls.splitlines() if ln.strip()}
        sub = []
        for bf in (0.0, 0.20):
            bt = f"b{int(bf*100)}"
            for cm in ("FixedHold", "SA_WH_Dir"):
                cmt = "fh" if cm == "FixedHold" else "sd"
                for gname, tps in (("g1", "Always_Meter,EqualRate_Prob"), ("g2", "Live_Conformal_1,Oracle_TrueLabel")):
                    for s0 in range(1, 41, 10):
                        s1 = s0 + 9
                        sid = f"v10_r3_sh_{bt}_{cmt}_{gname}_{s0:02d}_{s1:02d}"
                        if f"{sid}.json" in done_names:
                            continue
                        oj = f"{REMOTE_STAGE}/results_r3_shifts/{sid}.json"
                        cmd = (
                            f"{REMOTE_PY} {REMOTE_WORKER} --mode c3_continuous_shift --shard-id {sid} "
                            f"--git-commit {git_sha} --id-range {s0}-{s1} --bypass-frac {bf} "
                            f"--ctrl-modes {cm} --trigger-pols {tps} "
                            f"--model-bundle-json {bundle_p} --shift-oracle-json {oracle_p} "
                            f"--net-dir {REMOTE_STAGE}/nets --workers 10 --out-json {oj}"
                        )
                        tid = submit_shard(sid, 10, cmd, f"v10.0 live 90-min shifts {sid} (20 runs)")
                        sub.append({"shard_id": sid, "task_id": tid})
        subprocess.run([SCHED_CMD, "dispatch"], check=False)
        print(f"Submitted {len(sub)} continuous-shift active shards (manifest total={len(manifest)}).")

    elif args.step == "master_stats":
        ap_local = ROOT / "scripts/remote/v10_closure/run_v10_master_analysis.py"
        ap_local.write_bytes(ap_local.read_bytes().replace(b"\r\n", b"\n"))
        run_scp(ap_local, f"{REMOTE_STAGE}/scripts/run_v10_master_analysis.py")
        cmd = (
            f"{REMOTE_PY} {REMOTE_STAGE}/scripts/run_v10_master_analysis.py "
            f"--stage-dir {REMOTE_STAGE} "
            f"--v9-cl-dir /home/zhengliang01/scheduleurm_work/v8_sumo_stage/v9_closed_loop_results_v2 "
            f"--out-json {REMOTE_STAGE}/outputs/v10_master_statistics.json"
        )
        tid = submit_shard("v10_4_master_statistics", 4, cmd, "v10.0 Stage V10-4 canonical server-side master statistical compilation")
        subprocess.run([SCHED_CMD, "dispatch"], check=False)
        print("Submitted master stats job:", tid)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

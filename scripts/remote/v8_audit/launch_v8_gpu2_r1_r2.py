#!/usr/bin/env python3
"""Upload v8.0 Stage V8-1 & V8-2 scripts + session NGSIM v_length CSV to gpu2 and submit all 5 jobs in parallel."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess

ROOT = Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST")
SCHED_CMD = r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd"
SSH_KEY = r"C:\Users\Liang\.ssh\id_ed25519"
GPU2_HOST = "erzhu419@scheduleurm-gpu2"
GPU2_PORT = "23035"
GPU2_ALIAS = "[tf290q6n.zjz-service.cn]:23035"
GPU2_PY = "/home/erzhu419/NaturePaper_PINN_ST_envs/pinn_py311_torch260_cu118/bin/python"
GPU2_BASE = "/home/erzhu419/NaturePaper_PINN_ST_runs/v8_audit"

SCRIPTS = [
    "run_v8_r1a_udot_relational_and_cluster.py",
    "run_v8_r1b_ngsim_session_lane0_and_loop.py",
    "run_v8_r1c_paris_mcnemar.py",
    "run_v8_r1d_austin_excluded.py",
    "run_v8_r2_ca_stopping_time_and_sharp_bounds.py",
]


def ssh_gpu2(cmd: str) -> None:
    subprocess.run([
        "ssh", "-o", "ConnectTimeout=15", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
        "-i", SSH_KEY, "-p", GPU2_PORT, "-o", f"HostKeyAlias={GPU2_ALIAS}", GPU2_HOST, cmd,
    ], check=True)


def scp_gpu2(local_p: Path, remote_p: str) -> None:
    subprocess.run([
        "scp", "-o", "ConnectTimeout=15", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
        "-i", SSH_KEY, "-P", GPU2_PORT, "-o", f"HostKeyAlias={GPU2_ALIAS}",
        str(local_p), f"{GPU2_HOST}:{remote_p}",
    ], check=True)


def main() -> int:
    ssh_gpu2(f"mkdir -p {GPU2_BASE}/scripts {GPU2_BASE}/outputs {GPU2_BASE}/data")
    for fn in SCRIPTS:
        p = ROOT / "scripts/remote/v8_audit" / fn
        p.write_bytes(p.read_bytes().replace(b"\r\n", b"\n"))
        scp_gpu2(p, f"{GPU2_BASE}/scripts/{fn}")
    vlen_csv = ROOT / "artifacts/local_data/ngsim_v7_official/ngsim_vehicle_lengths_session.csv"
    scp_gpu2(vlen_csv, f"{GPU2_BASE}/data/ngsim_vehicle_lengths_session.csv")
    print("Uploaded all 5 scripts + ngsim_vehicle_lengths_session.csv to gpu2.")

    jobs = [
        (
            "NaturePaper_PINN_ST/v8_r1a_udot_rel_cluster",
            "v8.0 V8-1A: UDOT BIFF8 relational join + day-clustered contrast + 5-model stepwise conservation",
            2, 6144,
            f"{GPU2_PY} {GPU2_BASE}/scripts/run_v8_r1a_udot_relational_and_cluster.py "
            f"--udot-dir /home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0/udot_atspm_8229485 "
            f"--out-json {GPU2_BASE}/outputs/v8_r1a_udot_relational_cluster_summary.json",
        ),
        (
            "NaturePaper_PINN_ST/v8_r1b_ngsim_session_lane0_loop",
            "v8.0 V8-1B: NGSIM session v_length + Lane0 continuity + Int5 NB diagnosis + decomposed physical-body loop",
            2, 8192,
            f"{GPU2_PY} {GPU2_BASE}/scripts/run_v8_r1b_ngsim_session_lane0_and_loop.py "
            f"--ngsim-dir /home/erzhu419/NaturePaper_PINN_ST_runs/v7_audit/ngsim_official "
            f"--peachtree-sig-dir /home/erzhu419/NaturePaper_PINN_ST_runs/v7_audit/ngsim_official/peachtree_signal_change_csv "
            f"--vlen-session-csv {GPU2_BASE}/data/ngsim_vehicle_lengths_session.csv "
            f"--out-json {GPU2_BASE}/outputs/v8_r1b_ngsim_session_lane0_loop_summary.json",
        ),
        (
            "NaturePaper_PINN_ST/v8_r1c_paris_mcnemar",
            "v8.0 V8-1C: Paris 1:1 paired McNemar discordant pairs + day/arc-clustered CIs",
            1, 4096,
            f"{GPU2_PY} {GPU2_BASE}/scripts/run_v8_r1c_paris_mcnemar.py "
            f"--s0-root /home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0 "
            f"--out-json {GPU2_BASE}/outputs/v8_r1c_paris_mcnemar_summary.json",
        ),
        (
            "NaturePaper_PINN_ST/v8_r1d_austin_excluded",
            "v8.0 V8-1D: Austin raw-incident excluded comparison windows + McNemar audit",
            1, 4096,
            f"{GPU2_PY} {GPU2_BASE}/scripts/run_v8_r1d_austin_excluded.py "
            f"--data-dir /home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0/austin "
            f"--out-json {GPU2_BASE}/outputs/v8_r1d_austin_excluded_summary.json",
        ),
        (
            "NaturePaper_PINN_ST/v8_r2_ca_stopping_sharp",
            "v8.0 V8-2: CA stopping-time delayed-feedback ACI + exact O(n log n) sharp AUROC bounds + I7-05/I7-08 fixes",
            5, 24576,
            f"{GPU2_PY} {GPU2_BASE}/scripts/run_v8_r2_ca_stopping_time_and_sharp_bounds.py "
            f"--td-dir /home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0/traffident_xtraffic/range_extracted "
            f"--out-json {GPU2_BASE}/outputs/v8_r2_ca_stopping_sharp_summary.json",
        ),
    ]

    submitted = []
    for sig, desc, cpus, ram_mb, cmd in jobs:
        r = subprocess.run([
            SCHED_CMD, "submit",
            "--skip-launch-staging",
            "--max-auto-retry", "0",
            "--require-node", "gpu2",
            "--vram", "0",
            "--cpu", str(cpus),
            "--ram-mb", str(ram_mb),
            "--project", "v8_audit",
            "--signature", sig,
            "--description", desc,
            "--cwd", GPU2_BASE,
            "--cmd", cmd,
        ], capture_output=True, text=True, check=True)
        out_line = (r.stdout or "").strip()
        print(f"Submitted {sig}: {out_line}")
        submitted.append({"signature": sig, "stdout": out_line})

    out_rec = ROOT / "artifacts/remote_evidence/v8_audit_20261205/manifests/v8_gpu2_submitted.json"
    out_rec.parent.mkdir(parents=True, exist_ok=True)
    out_rec.write_text(json.dumps(submitted, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

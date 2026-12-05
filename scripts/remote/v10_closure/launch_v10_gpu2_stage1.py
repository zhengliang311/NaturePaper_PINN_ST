#!/usr/bin/env python3
"""Stage V10-1 launcher: upload 3 V10-1 scripts + 40 raw OSM snapshots to gpu2, submit V10-1A/1B/1C
in parallel via scheduleurm, dispatch immediately, and probe HPC Python venv libraries."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import tarfile
import tempfile

ROOT = Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST")
SCHED_CMD = r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd"
SSH_KEY = r"C:\Users\Liang\.ssh\id_ed25519"

GPU2_HOST = "erzhu419@scheduleurm-gpu2"
GPU2_PORT = "23035"
GPU2_ALIAS = "[tf290q6n.zjz-service.cn]:23035"
GPU2_PY = "/home/erzhu419/NaturePaper_PINN_ST_envs/pinn_py311_torch260_cu118/bin/python"
GPU2_BASE = "/home/erzhu419/NaturePaper_PINN_ST_runs/v10_closure"

HPC_HOST = "zhengliang01@202.197.46.16"
PROXY_CMD = "ssh -o ConnectTimeout=15 -o BatchMode=yes -W %h:%p scheduleurm-gpu1"
HPC_PY = "/home/zhengliang01/NaturePaper_PINN_ST_envs/first_paper_cpu_20261015_r2/venv/bin/python"

SCRIPTS = [
    "run_v10_ngsim_ambiguity_audit.py",
    "run_v10_udot_same_operator.py",
    "run_v10_40city_boeing_topology.py",
]


def ssh_gpu2(cmd: str) -> str:
    r = subprocess.run([
        "ssh", "-o", "ConnectTimeout=15", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
        "-i", SSH_KEY, "-p", GPU2_PORT, "-o", f"HostKeyAlias={GPU2_ALIAS}", GPU2_HOST, cmd,
    ], capture_output=True, text=True, check=True)
    return r.stdout


def scp_gpu2(local_p: Path, remote_p: str) -> None:
    subprocess.run([
        "scp", "-o", "ConnectTimeout=15", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
        "-i", SSH_KEY, "-P", GPU2_PORT, "-o", f"HostKeyAlias={GPU2_ALIAS}",
        str(local_p), f"{GPU2_HOST}:{remote_p}",
    ], check=True)


def main() -> int:
    # 1. Probe HPC venv packages cleanly without PowerShell pipe mangling
    probe = subprocess.run([
        "ssh", "-o", "ConnectTimeout=15", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=no",
        "-i", SSH_KEY, "-o", f"ProxyCommand={PROXY_CMD}", HPC_HOST,
        f"{HPC_PY} -m pip list",
    ], capture_output=True, text=True)
    hpc_pkgs = [ln.strip() for ln in (probe.stdout or "").splitlines() if any(k in ln.lower() for k in ("numpy", "scipy", "scikit", "lightgbm", "traci", "sumo", "joblib"))]
    print("HPC venv packages:", hpc_pkgs)

    # 2. Create gpu2 directories & upload 3 scripts (LF normalized)
    ssh_gpu2(f"mkdir -p {GPU2_BASE}/scripts {GPU2_BASE}/outputs {GPU2_BASE}/osm_40city")
    for fn in SCRIPTS:
        p = ROOT / "scripts/remote/v10_closure" / fn
        p.write_bytes(p.read_bytes().replace(b"\r\n", b"\n"))
        scp_gpu2(p, f"{GPU2_BASE}/scripts/{fn}")
    print("Uploaded 3 V10-1 scripts to gpu2.")

    # 3. Tar & upload 40 raw OSM *_4km.json files if not already present on gpu2
    cnt_str = ssh_gpu2(f"ls -1 {GPU2_BASE}/osm_40city/*_4km.json 2>/dev/null | wc -l").strip()
    if int(cnt_str or "0") < 40:
        osm_dir = ROOT / "artifacts/local_data/global_osm_v9"
        files = sorted(osm_dir.glob("*_4km.json"))
        assert len(files) == 40, f"Expected 40 *_4km.json files, found {len(files)}"
        with tempfile.TemporaryDirectory() as td:
            tgz = Path(td) / "osm_40city.tar.gz"
            with tarfile.open(tgz, "w:gz") as tf:
                for fp in files:
                    tf.add(fp, arcname=fp.name)
            print(f"Packed 40 raw OSM snapshots into {tgz.stat().st_size / 1e6:.2f} MB; uploading to gpu2...")
            scp_gpu2(tgz, f"{GPU2_BASE}/osm_40city.tar.gz")
        ssh_gpu2(f"tar -xzf {GPU2_BASE}/osm_40city.tar.gz -C {GPU2_BASE}/osm_40city && rm -f {GPU2_BASE}/osm_40city.tar.gz")
        cnt_after = ssh_gpu2(f"ls -1 {GPU2_BASE}/osm_40city/*_4km.json | wc -l").strip()
        print(f"Extracted {cnt_after} OSM JSON snapshots on gpu2.")
    else:
        print(f"40 OSM JSON snapshots already staged on gpu2 ({cnt_str}).")

    # 4. Submit V10-1A, V10-1B, V10-1C in parallel on gpu2 via scheduleurm
    jobs = [
        (
            "NaturePaper_PINN_ST/v10_1a_ngsim_ambiguity",
            "v10.0 Stage V10-1A: NGSIM 542-entity v_length envelope + Lane0 flag + Int5 distinct veh + NA FNR",
            2, 8192,
            f"{GPU2_PY} {GPU2_BASE}/scripts/run_v10_ngsim_ambiguity_audit.py "
            f"--ngsim-dir /home/erzhu419/NaturePaper_PINN_ST_runs/v7_audit/ngsim_official "
            f"--peachtree-sig-dir /home/erzhu419/NaturePaper_PINN_ST_runs/v7_audit/ngsim_official/peachtree_signal_change_csv "
            f"--vlen-session-csv /home/erzhu419/NaturePaper_PINN_ST_runs/v8_audit/data/ngsim_vehicle_lengths_session.csv "
            f"--out-json {GPU2_BASE}/outputs/v10_r1_ngsim_ambiguity_summary.json",
        ),
        (
            "NaturePaper_PINN_ST/v10_1b_udot_matched_boundary",
            "v10.0 Stage V10-1B: UDOT Signal 7181 matched-CTM-inflow 5-model verification + 3L sensitivity",
            2, 6144,
            f"{GPU2_PY} {GPU2_BASE}/scripts/run_v10_udot_same_operator.py "
            f"--udot-dir /home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0/udot_atspm_8229485 "
            f"--out-json {GPU2_BASE}/outputs/v10_r1_udot_matched_boundary_summary.json",
        ),
        (
            "NaturePaper_PINN_ST/v10_1c_40city_boeing_osm",
            "v10.0 Stage V10-1C: Boeing (2025)-aligned 40-city OSM topology rebuild (cos-lat, overpass split, 4km clip, L_sig)",
            4, 8192,
            f"{GPU2_PY} {GPU2_BASE}/scripts/run_v10_40city_boeing_topology.py "
            f"--cache-dir {GPU2_BASE}/osm_40city "
            f"--out-json {GPU2_BASE}/outputs/v10_r1_40city_boeing_morphology.json",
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
            "--project", "v10_closure",
            "--signature", sig,
            "--description", desc,
            "--cwd", GPU2_BASE,
            "--cmd", cmd,
        ], capture_output=True, text=True, check=True)
        out_line = (r.stdout or "").strip().splitlines()[0] if (r.stdout or "").strip() else ""
        print(f"Submitted {sig}: {out_line}")
        submitted.append({"signature": sig, "stdout": out_line})

    disp = subprocess.run([SCHED_CMD, "dispatch"], capture_output=True, text=True)
    print("Dispatch RC=", disp.returncode, (disp.stdout or "").strip()[:500])

    rec_p = ROOT / "artifacts/remote_evidence/v10_closure_20261205/manifests/v10_gpu2_stage1_submitted.json"
    rec_p.parent.mkdir(parents=True, exist_ok=True)
    rec_p.write_text(json.dumps({"hpc_pkgs": hpc_pkgs, "submitted": submitted}, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

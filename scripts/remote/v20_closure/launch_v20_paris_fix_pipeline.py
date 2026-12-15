#!/usr/bin/env python3
"""v20.0 Pre-Specified Bounded Paris Danton Fix Scheduleurm Launcher (16 ultra-parallel shards = 800 runs).

Supports `--target gpu1` (single-hop Linux server with verified Eclipse SUMO 1.25.0, 12 CPUs, 497 GB RAM)
and `--target hpc` (HPC NFS compute nodes `node007`, `node005`, `node001`), submitting all 16 shards
through `scheduleurm` with `OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1`.
"""

from __future__ import annotations

import argparse
import io
import json
from pathlib import Path
import subprocess
import tarfile
import time

ROOT = Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST")
SCHED_CMD = r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd"
SSH_KEY = r"C:\Users\Liang\.ssh\id_ed25519"
SSH_OPTS = ["-o", "ConnectTimeout=25", "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes", "-i", SSH_KEY]

TARGETS = {
    "gpu1": {
        "ssh_base": ["ssh", "-o", "ConnectTimeout=20", "-o", "BatchMode=yes", "scheduleurm-gpu1"],
        "stage": "/home/erzhu419/scheduleurm_work/v20_paris_fix_stage",
        "py": "/home/erzhu419/NaturePaper_PINN_ST_envs/first_paper_cpu_20261015_r2/venv/bin/python",
        "env_prefix": (
            "env OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 "
            "SUMO_HOME=/home/erzhu419/NaturePaper_PINN_ST_envs/sumo-1.25-pytarget/sumo "
            "PYTHONPATH=/home/erzhu419/NaturePaper_PINN_ST_envs/sumo-1.25-pytarget:/home/erzhu419/NaturePaper_PINN_ST_envs/sumo-1.25-pytarget/sumo/tools "
            "PATH=/home/erzhu419/NaturePaper_PINN_ST_envs/sumo-1.25-pytarget/sumo/bin:/usr/local/bin:/usr/bin:/bin"
        ),
        "nodes": ["gpu1"],
        "cpu_per_shard": 2,
        "workers_per_shard": 2,
        "ram_mb": 2048,
        "full_stage": True,
    },
    "gpu2": {
        "ssh_base": ["ssh", "-o", "ConnectTimeout=20", "-o", "BatchMode=yes", "scheduleurm-gpu2"],
        "scp_host": "scheduleurm-gpu2",
        "stage": "/home/erzhu419/scheduleurm_work/v20_paris_fix_stage",
        "py": "/home/erzhu419/NaturePaper_PINN_ST_envs/first_paper_cpu_20261015_r2/venv/bin/python",
        "env_prefix": (
            "env OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 "
            "SUMO_HOME=/home/erzhu419/NaturePaper_PINN_ST_envs/sumo-1.25-pytarget/sumo "
            "PYTHONPATH=/home/erzhu419/NaturePaper_PINN_ST_envs/sumo-1.25-pytarget:/home/erzhu419/NaturePaper_PINN_ST_envs/sumo-1.25-pytarget/sumo/tools "
            "PATH=/home/erzhu419/NaturePaper_PINN_ST_envs/sumo-1.25-pytarget/sumo/bin:/usr/local/bin:/usr/bin:/bin"
        ),
        "nodes": ["gpu2"],
        "cpu_per_shard": 2,
        "workers_per_shard": 2,
        "ram_mb": 2048,
        "full_stage": True,
    },
    "both_gpu": {
        "ssh_base": ["ssh", "-o", "ConnectTimeout=20", "-o", "BatchMode=yes", "scheduleurm-gpu1"],
        "stage": "/home/erzhu419/scheduleurm_work/v20_paris_fix_stage",
        "py": "/home/erzhu419/NaturePaper_PINN_ST_envs/first_paper_cpu_20261015_r2/venv/bin/python",
        "env_prefix": (
            "env OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 "
            "SUMO_HOME=/home/erzhu419/NaturePaper_PINN_ST_envs/sumo-1.25-pytarget/sumo "
            "PYTHONPATH=/home/erzhu419/NaturePaper_PINN_ST_envs/sumo-1.25-pytarget:/home/erzhu419/NaturePaper_PINN_ST_envs/sumo-1.25-pytarget/sumo/tools "
            "PATH=/home/erzhu419/NaturePaper_PINN_ST_envs/sumo-1.25-pytarget/sumo/bin:/usr/local/bin:/usr/bin:/bin"
        ),
        "nodes": ["gpu1", "gpu2"],
        "cpu_per_shard": 2,
        "workers_per_shard": 2,
        "ram_mb": 2048,
        "full_stage": True,
    },
    "hpc": {
        "ssh_base": [
            "ssh", *SSH_OPTS,
            "-o", "ProxyCommand=ssh -o ConnectTimeout=25 -o BatchMode=yes -W %h:%p scheduleurm-gpu1",
            "zhengliang01@202.197.46.16",
        ],
        "stage": "/home/zhengliang01/scheduleurm_work/v10_sumo_stage",
        "py": "/home/zhengliang01/NaturePaper_PINN_ST_envs/first_paper_cpu_20261015_r2/venv/bin/python",
        "env_prefix": "env OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1",
        "nodes": ["node007", "node005", "node001"],
        "cpu_per_shard": 8,
        "workers_per_shard": 8,
        "ram_mb": 4096,
        "full_stage": False,
    },
}

OUT_LOCAL = ROOT / "artifacts/remote_evidence/v20_closure_20261214"
MANIFEST_DIR = OUT_LOCAL / "manifests"


def resolve_dirs(stage: str, run_tag: str) -> dict[str, str]:
    base = f"{stage}/results_v20/{run_tag}"
    return {
        "run_tag": run_tag,
        "stage": stage,
        "net_dir": f"{stage}/nets",
        "base_dir": base,
        "p10_dir": f"{base}/p10",
        "p10b_dir": f"{base}/p10b",
        "out_summary": f"{stage}/outputs/v20_paris_danton_fix_summary.json",
    }


def _make_tgz(files: list[tuple[Path, str]]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for lp, arc in files:
            data = lp.read_bytes()
            if lp.suffix in (".py", ".sh", ".json", ".txt"):
                data = data.replace(b"\r\n", b"\n")
            ti = tarfile.TarInfo(name=arc)
            ti.size = len(data)
            ti.mode = 0o644
            tf.addfile(ti, io.BytesIO(data))
    return buf.getvalue()


def stage_files(cfg: dict, dirs: dict[str, str]) -> None:
    files: list[tuple[Path, str]] = [
        (ROOT / "scripts/remote/v20_closure/run_v20_paris_danton_fix_worker.py", "scripts/run_v20_paris_danton_fix_worker.py"),
    ]
    if cfg["full_stage"]:
        files.extend([
            (ROOT / "scripts/remote/v8_audit/run_v8_r3_faithful_sumo_worker.py", "scripts/run_v8_r3_faithful_sumo_worker.py"),
            (ROOT / "scripts/remote/v10_closure/run_v10_r2_movement_and_ppv_worker.py", "scripts/run_v10_r2_movement_and_ppv_worker.py"),
            (ROOT / "scripts/remote/v10_closure/run_v10_r3_same_clock_worker.py", "scripts/run_v10_r3_same_clock_worker.py"),
            (ROOT / "scripts/remote/v10_closure/run_v10_r3_fit_and_aci.py", "scripts/run_v10_r3_fit_and_aci.py"),
            (ROOT / "scripts/remote/v10_closure/run_v10_1_multicity_same_clock_worker.py", "scripts/run_v10_1_multicity_same_clock_worker.py"),
            (ROOT / "artifacts/local_data/real_osm_v4/paris_bsg_real.net.xml", "nets/paris_bsg_real.net.xml"),
            (ROOT / "artifacts/local_data/real_osm_v4/slc_700e_central_real.net.xml", "nets/slc_700e_central_real.net.xml"),
            (ROOT / "artifacts/local_data/real_osm_v4/barcelona_eixample_real.net.xml", "nets/barcelona_eixample_real.net.xml"),
        ])
    tgz = _make_tgz(files)
    stage = dirs["stage"]
    cmd = f"mkdir -p {stage}/scripts {stage}/nets {stage}/outputs {dirs['p10_dir']} {dirs['p10b_dir']} && tar -xzf - -C {stage}"
    p = subprocess.run([*cfg["ssh_base"], cmd], input=tgz, capture_output=True)
    if p.returncode != 0:
        raise RuntimeError(f"stage_files failed: {p.stderr.decode(errors='ignore')}")
    print(f"STAGE_V20_OK ({len(files)} files -> {stage})", flush=True)

    # Verify 3-city movement conservation invariant directly on remote host!
    vcmd = f"{cfg['env_prefix']} {cfg['py']} {stage}/scripts/run_v20_paris_danton_fix_worker.py --mode verify_only --net-dir {dirs['net_dir']}"
    pv = subprocess.run([*cfg["ssh_base"], vcmd], capture_output=True, text=True)
    if pv.returncode != 0:
        raise RuntimeError(f"remote verify_only failed:\n{pv.stdout}\n{pv.stderr}")
    print("REMOTE_VERIFY_ONLY_OK", flush=True)


def submit_one(sig: str, desc: str, cmd: str, cfg: dict, node: str) -> str:
    cli = [
        SCHED_CMD, "submit",
        "--skip-launch-staging",
        "--vram", "0",
        "--cpu", str(cfg["cpu_per_shard"]),
        "--ram-mb", str(cfg["ram_mb"]),
        "--project", "v20_paris_fix",
        "--signature", sig,
        "--description", desc,
        "--cwd", cfg["stage"],
        "--cmd", cmd,
    ]
    for nd in cfg["nodes"]:
        cli.extend(["--allowed-node", nd])
    cli.extend(["--preferred-node", node])
    r = subprocess.run(cli, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError(f"submit failed {sig}: {r.stdout}\n{r.stderr}")
    out = r.stdout.strip()
    tid = next((tok for tok in out.split() if tok.startswith("t") and tok[1:].isdigit()), out)
    print(f"  SUBMITTED {tid} ({node}, cpu={cfg['cpu_per_shard']}): {sig}", flush=True)
    return tid


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", default="gpu1", choices=["gpu1", "gpu2", "both_gpu", "hpc"])
    ap.add_argument("--phase", required=True, choices=["stage_and_wave", "status", "pull_all"])
    ap.add_argument("--run-tag", default="v20_gpu1_r1")
    ap.add_argument("--skip-stage", action="store_true")
    ap.add_argument("--only-missing", action="store_true")
    args = ap.parse_args()
    cfg = TARGETS[args.target]
    dirs = resolve_dirs(cfg["stage"], args.run_tag)
    wpy = f"{cfg['env_prefix']} {cfg['py']} {dirs['stage']}/scripts/run_v20_paris_danton_fix_worker.py"
    wk = cfg["workers_per_shard"]
    ndir = dirs["net_dir"]

    if args.phase == "stage_and_wave":
        if not args.skip_stage:
            stage_files(cfg, dirs)
        else:
            vcmd = f"mkdir -p {dirs['p10_dir']} {dirs['p10b_dir']} {dirs['stage']}/outputs && {wpy} --mode verify_only --net-dir {ndir}"
            pv = subprocess.run([*cfg["ssh_base"], vcmd], capture_output=True, text=True)
            if pv.returncode != 0:
                raise RuntimeError(f"remote verify_only failed:\n{pv.stdout}\n{pv.stderr}")
            print("REMOTE_VERIFY_ONLY_OK", flush=True)
        submitted = []
        idx = 0
        existing_sids: set[str] = set()
        if args.only_missing:
            ls_cmd = f"ls -1 {dirs['p10_dir']}/*.json {dirs['p10b_dir']}/*.json 2>/dev/null || true"
            out_ls = subprocess.check_output([*cfg["ssh_base"], ls_cmd], text=True)
            for line in out_ls.splitlines():
                line = line.strip()
                if line.endswith(".json"):
                    existing_sids.add(Path(line).stem)
            print(f"SKIPPING {len(existing_sids)} ALREADY-COMPLETED SHARDS", flush=True)

        # Suite A: P10 (4 shards x 50 runs = 200 runs; seeds 501-520)
        p10_pols = "Baseline_Fixed,Varaiya_2013_MP_Exact,Varaiya_2013_MP_IncAware_Exact,Gregoire_2015_CA_BP_Exact,Gregoire_2015_CA_BP_IncAware_Exact"
        for sm, bf in (("main_b0", 0.0), ("div_b1_20", 0.20)):
            for stag, srng in (("s1", "501-510"), ("s2", "511-520")):
                sid = f"v20_p10_paris_{sm}_{stag}"
                if sid in existing_sids:
                    continue
                of = f"{dirs['p10_dir']}/{sid}.json"
                cmd = (
                    f"{wpy} --mode p10_shard --net-dir {ndir} --shard-id {sid} --submode {sm} --bypass-frac {bf} "
                    f"--seeds {srng} --policies {p10_pols} --workers {wk} --out-json {of}"
                )
                node = cfg["nodes"][idx % len(cfg["nodes"])]
                idx += 1
                tid = submit_one(f"NaturePaper_PINN_ST/{sid}_{args.run_tag}", f"Paper1 v20 Paris Danton fix P10 {sm} {srng}", cmd, cfg, node)
                submitted.append([sid, tid, node])
                time.sleep(0.15)

        # Suite B: P10b (12 shards x 50 runs = 600 runs; test events 201-300)
        for bk, bf in (("b0", 0.0), ("b20", 0.20)):
            for arm in ("Baseline_Fixed", "Varaiya_Exact", "Gregoire_Exact"):
                for r_rng in ("201-250", "251-300"):
                    sid = f"v20_p10b_paris_{bk}_{arm}_{r_rng.replace('-', '_')}"
                    if sid in existing_sids:
                        continue
                    of = f"{dirs['p10b_dir']}/{sid}.json"
                    cmd = (
                        f"{wpy} --mode p10b_shard --net-dir {ndir} --shard-id {sid} --bypass-frac {bf} "
                        f"--id-range {r_rng} --arms {arm} --workers {wk} --out-json {of}"
                    )
                    node = cfg["nodes"][idx % len(cfg["nodes"])]
                    idx += 1
                    tid = submit_one(f"NaturePaper_PINN_ST/{sid}_{args.run_tag}", f"Paper1 v20 Paris Danton fix P10b {bk} {arm} {r_rng}", cmd, cfg, node)
                    submitted.append([sid, tid, node])
                    time.sleep(0.15)

        MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
        (MANIFEST_DIR / f"v20_paris_fix_submitted_{args.target}.json").write_text(json.dumps(submitted, indent=2) + "\n", encoding="utf-8")
        print(f"SUBMITTED_TOTAL={len(submitted)} on {args.target} (800 runs total)", flush=True)
        return 0

    if args.phase == "status":
        cmd = (
            f"echo P10=$(ls -1 {dirs['p10_dir']}/*.json 2>/dev/null | wc -l)/4 "
            f"P10B=$(ls -1 {dirs['p10b_dir']}/*.json 2>/dev/null | wc -l)/12"
        )
        subprocess.run([*cfg["ssh_base"], cmd], check=True)
        return 0

    if args.phase == "pull_all":
        merge_cmd = (
            f"{wpy} --mode analyze --net-dir {ndir} --res-dir {dirs['base_dir']} --out-json {dirs['out_summary']}"
        )
        subprocess.run([*cfg["ssh_base"], merge_cmd], check=True)
        OUT_LOCAL.mkdir(parents=True, exist_ok=True)
        data = subprocess.check_output([*cfg["ssh_base"], f"cat {dirs['out_summary']}"])
        loc = OUT_LOCAL / "v20_paris_danton_fix_summary.json"
        loc.write_bytes(data)
        print(f"PULLED {loc.name} ({len(data):,} B)", flush=True)
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

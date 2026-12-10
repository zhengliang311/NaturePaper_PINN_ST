#!/usr/bin/env python3
"""v15.0 Ultra-Parallel Surgical Scheduleurm Launcher (25 shards: 1 V15-B + 24 V15-C2).

Paces submissions gently across alive free HPC nodes (`node001, node002, node003, node005, node007`)
with `OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1`, exact matching read/write
directories, and zero overlap with any other projects or historical runs.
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
HPC_HOST = "zhengliang01@202.197.46.16"
PROXY_CMD = "ssh -o ConnectTimeout=25 -o BatchMode=yes -W %h:%p scheduleurm-gpu1"
HPC_PY = "/home/zhengliang01/NaturePaper_PINN_ST_envs/first_paper_cpu_20261015_r2/venv/bin/python"
ENV_1T = "env OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1"
HPC_STAGE = "/home/zhengliang01/scheduleurm_work/v10_sumo_stage"
HPC_FREE_NODES = ["node001", "node002", "node003", "node005", "node007"]

OUT_LOCAL = ROOT / "artifacts/remote_evidence/v15_closure_20261210"
MANIFEST_DIR = OUT_LOCAL / "manifests"
CITIES_LANE = ["slc_700e_sb_osm", "barcelona_imd_1875", "paris_bsg_osm"]


def resolve_dirs(run_tag: str = "v15_r1") -> dict[str, str]:
    base = f"{HPC_STAGE}/results_v15/{run_tag}"
    return {
        "run_tag": run_tag,
        "base_dir": base,
        "c2_dir": f"{base}/c2_through_int",
        "b_out": f"{HPC_STAGE}/outputs/v15_b_surgical_audit.json",
        "c2_out": f"{HPC_STAGE}/outputs/v15_c2_through_and_internal_lane_audit.json",
    }


def _make_tgz(files: list[tuple[Path, str]]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for lp, arc in files:
            data = lp.read_bytes().replace(b"\r\n", b"\n")
            ti = tarfile.TarInfo(name=arc)
            ti.size = len(data)
            ti.mode = 0o644
            tf.addfile(ti, io.BytesIO(data))
    return buf.getvalue()


def _ssh_base() -> list[str]:
    return ["ssh", *SSH_OPTS, "-o", f"ProxyCommand={PROXY_CMD}", HPC_HOST]


def stage_scripts() -> None:
    files = [
        (ROOT / "scripts/remote/v15_closure/run_v15_b_zero_sumo_audit.py", "scripts/run_v15_b_zero_sumo_audit.py"),
        (ROOT / "scripts/remote/v15_closure/run_v15_c2_through_and_internal_lane_worker.py", "scripts/run_v15_c2_through_and_internal_lane_worker.py"),
    ]
    tgz = _make_tgz(files)
    cmd = f"mkdir -p {HPC_STAGE}/scripts {HPC_STAGE}/outputs {HPC_STAGE}/results_v15 && tar -xzf - -C {HPC_STAGE}"
    p = subprocess.run([*_ssh_base(), cmd], input=tgz, capture_output=True)
    if p.returncode != 0:
        raise RuntimeError(f"stage_scripts failed: {p.stderr.decode(errors='ignore')}")
    print("STAGE_V15_OK")


def submit_one(sig: str, desc: str, cmd: str, node: str | None = None, cpu: int = 1, ram_mb: int = 2500) -> str:
    cli = [
        SCHED_CMD, "submit",
        "--skip-launch-staging",
        "--vram", "0",
        "--cpu", str(cpu),
        "--ram-mb", str(ram_mb),
        "--project", "v15_closure",
        "--signature", sig,
        "--description", desc,
        "--cwd", HPC_STAGE,
        "--cmd", cmd,
    ]
    for nd in HPC_FREE_NODES:
        cli.extend(["--allowed-node", nd])
    if node:
        cli.extend(["--preferred-node", node])
    r = subprocess.run(cli, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError(f"submit failed {sig}: {r.stdout}\n{r.stderr}")
    out = r.stdout.strip()
    tid = ""
    for tok in out.split():
        if tok.startswith("t") and tok[1:].isdigit():
            tid = tok
            break
    print(f"  SUBMITTED {tid or '?'} ({node or 'auto'}): {sig}")
    return tid or out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", required=True, choices=["stage_and_wave", "status", "pull_all"])
    ap.add_argument("--run-tag", default="v15_r1")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    dirs = resolve_dirs(args.run_tag)
    if args.dry_run:
        print(json.dumps({"dry_run": True, "phase": args.phase, "env_1t": ENV_1T, "dirs": dirs, "n_shards_total": 25}, indent=2))
        return 0

    if args.phase == "stage_and_wave":
        stage_scripts()
        submitted = []
        # 1. V15-B zero-SUMO audit (1 task, ~2 s)
        b_cmd = (
            f"{ENV_1T} {HPC_PY} {HPC_STAGE}/scripts/run_v15_b_zero_sumo_audit.py "
            f"--stage-dir {HPC_STAGE} --out-json {dirs['b_out']}"
        )
        tid_b = submit_one(
            f"NaturePaper_PINN_ST/v15_b_audit_{args.run_tag}",
            f"Paper1 v15.0 V15-B surgical zero-SUMO audit ({args.run_tag})",
            b_cmd, node=HPC_FREE_NODES[0], cpu=1, ram_mb=2000,
        )
        submitted.append(["v15_b", tid_b])
        time.sleep(0.35)

        # 2. V15-C2 24 ultra-parallel shards (3 cities x 8 chunks of 25 episodes = 600 locked baseline runs)
        idx = 0
        for city in CITIES_LANE:
            for s0 in range(1, 201, 25):
                s1 = s0 + 24
                out_f = f"{dirs['c2_dir']}/v15_c2_{city}_{s0:03d}_{s1:03d}.json"
                c2_cmd = (
                    f"{ENV_1T} {HPC_PY} {HPC_STAGE}/scripts/run_v15_c2_through_and_internal_lane_worker.py "
                    f"--mode shard --stage-dir {HPC_STAGE} --city-tag {city} "
                    f"--start-id {s0} --end-id {s1} --out-json {out_f}"
                )
                node = HPC_FREE_NODES[idx % len(HPC_FREE_NODES)]
                idx += 1
                tid = submit_one(
                    f"NaturePaper_PINN_ST/v15_c2_{city}_{s0:03d}_{s1:03d}_{args.run_tag}",
                    f"Paper1 v15.0 V15-C2 through+internal {city} {s0}..{s1} ({args.run_tag})",
                    c2_cmd, node=node, cpu=1, ram_mb=2500,
                )
                submitted.append([f"c2_{city}_{s0:03d}_{s1:03d}", tid])
                time.sleep(0.35)

        MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
        (MANIFEST_DIR / "v15_submitted_all.json").write_text(json.dumps(submitted, indent=2), encoding="utf-8")
        print(f"SUBMITTED_TOTAL={len(submitted)}; triggering dispatch...")
        subprocess.run([SCHED_CMD, "dispatch"], check=False)
        return 0

    if args.phase == "status":
        cmd = (
            f"echo V15_B=$(test -f {dirs['b_out']} && echo 1 || echo 0) "
            f"V15_C2=$(ls -1 {dirs['c2_dir']}/*.json 2>/dev/null | wc -l)/24"
        )
        subprocess.run([*_ssh_base(), cmd], check=True)
        return 0

    if args.phase == "pull_all":
        merge_cmd = (
            f"{ENV_1T} {HPC_PY} {HPC_STAGE}/scripts/run_v15_c2_through_and_internal_lane_worker.py "
            f"--mode analyze --stage-dir {HPC_STAGE} --res-dir {dirs['c2_dir']} --out-json {dirs['c2_out']}"
        )
        subprocess.run([*_ssh_base(), merge_cmd], check=True)
        OUT_LOCAL.mkdir(parents=True, exist_ok=True)
        for rem, loc_fn in (
            (dirs["b_out"], "v15_b_surgical_audit.json"),
            (dirs["c2_out"], "v15_c2_through_and_internal_lane_audit.json"),
        ):
            data = subprocess.check_output([*_ssh_base(), f"cat {rem}"])
            (OUT_LOCAL / loc_fn).write_bytes(data)
            print(f"PULLED {loc_fn} ({len(data):,} B)")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

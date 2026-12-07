#!/usr/bin/env python3
"""v12.0 Single-Entry Ultra-Parallel Scheduleurm Launcher (strict matching read/write paths).

Phases:
  --phase stage_and_wave1 : Upload LF-normalized v12 scripts to HPC shared NFS + dispatch
                            V12-B1 (1 job, existing c1_live_r2 audit) +
                            V12-C1a (22 shards x 50 runs = 1,100 runs: 3 cities baseline + paired cal).
  --phase wave2_c1b       : Run `fit_c1a` (pre-registered stopping rule!) + pull B1 & C1a bundles +
                            dispatch `20 x n_eligible` independent adaptive trajectory shards
                            (1 shard = 1 un-sliced 4-shift x 7-arm history w/ exact saveState twins!).
  --phase status          : Check HPC shard counts against locked expected totals.
  --phase pull_all        : Run `analyze_live` on HPC & pull compact verified JSON summary.
  --dry-run               : Print canonical write/read paths with zero SSH/submission (F11 test!).
"""

from __future__ import annotations

import argparse
import io
import json
from pathlib import Path
import subprocess
import tarfile

ROOT = Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST")
SCHED_CMD = r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd"
SSH_KEY = r"C:\Users\Liang\.ssh\id_ed25519"
SSH_OPTS = ["-o", "ConnectTimeout=25", "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes", "-i", SSH_KEY]
HPC_HOST = "zhengliang01@202.197.46.16"
PROXY_CMD = "ssh -o ConnectTimeout=25 -o BatchMode=yes -W %h:%p scheduleurm-gpu1"
HPC_PY = "/home/zhengliang01/NaturePaper_PINN_ST_envs/first_paper_cpu_20261015_r2/venv/bin/python"
HPC_STAGE = "/home/zhengliang01/scheduleurm_work/v10_sumo_stage"
HPC_NODES = ["node001", "node002", "node003", "node004", "node005", "node006", "node007"]

OUT_LOCAL = ROOT / "artifacts/remote_evidence/v12_closure_20261207"
MANIFEST_DIR = OUT_LOCAL / "manifests"


def resolve_dirs(run_tag: str = "v12_r1") -> dict[str, str]:
    base = f"{HPC_STAGE}/results_v12/{run_tag}"
    return {
        "c1a_dir": f"{base}/c1a_cal",
        "c1b_dir": f"{base}/c1b_live",
        "b1_out": f"{HPC_STAGE}/outputs/v12_b1_existing_live_and_paired_audit.json",
        "c1a_bundle": f"{HPC_STAGE}/outputs/v12_c1a_connected_endpoint_bundles.json",
        "c1b_out": f"{HPC_STAGE}/outputs/v12_c1b_decisive_causal_bifurcation.json",
    }


def _make_tgz(files: list[tuple[Path, str]]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for lp, arc in files:
            data = lp.read_bytes().replace(b"\r\n", b"\n")
            ti = tarfile.TarInfo(name=arc)
            ti.size = len(data)
            ti.mode = 0o755
            tf.addfile(ti, io.BytesIO(data))
    return buf.getvalue()


def ssh_hpc(cmd: str, stdin_bytes: bytes | None = None, timeout: int = 180) -> str:
    full = ["ssh", *SSH_OPTS, "-o", "StrictHostKeyChecking=no", "-o", f"ProxyCommand={PROXY_CMD}", HPC_HOST, cmd]
    r = subprocess.run(full, input=stdin_bytes, capture_output=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(f"HPC SSH rc={r.returncode}: {r.stderr.decode('utf-8','replace')}")
    return r.stdout.decode("utf-8", "replace")


def _active_sigs() -> dict[str, str]:
    qp = Path(r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\queue.json")
    if not qp.exists():
        return {}
    d = json.loads(qp.read_text(encoding="utf-8"))
    ts = d if isinstance(d, list) else d.get("tasks", list(d.values()))
    if isinstance(ts, dict):
        ts = list(ts.values())
    out: dict[str, str] = {}
    for t in ts:
        if isinstance(t, dict) and t.get("status") in ("queued", "launching", "running", "done"):
            s = str(t.get("signature", ""))
            if s.startswith("NaturePaper_PINN_ST/v12_"):
                out[s] = str(t.get("id", ""))
    return out


def submit_sched(sig: str, desc: str, cmd: str, cpus: int, ram_mb: int) -> str:
    import time
    full_sig = f"NaturePaper_PINN_ST/{sig}"
    act = _active_sigs()
    if full_sig in act:
        return act[full_sig]
    args = [
        SCHED_CMD, "submit",
        "--skip-launch-staging",
        "--max-auto-retry", "0",
        "--vram", "0",
        "--cpu", str(cpus),
        "--ram-mb", str(ram_mb),
        "--project", "v12_closure",
        "--signature", full_sig,
        "--description", desc,
        "--cwd", HPC_STAGE,
        "--cmd", cmd,
    ]
    for nd in HPC_NODES:
        args += ["--allowed-node", nd]
    last_err = ""
    for attempt in range(6):
        try:
            r = subprocess.run(args, capture_output=True, text=True, timeout=45)
        except subprocess.TimeoutExpired:
            last_err = "timeout=45s"
            time.sleep(2.0 * (attempt + 1))
            continue
        if r.returncode == 0:
            line = (r.stdout or "").strip().splitlines()[0]
            return line.split()[1] if line.startswith("submitted ") else line
        last_err = f"rc={r.returncode} out={r.stdout.strip()[:160]} err={r.stderr.strip()[:240]}"
        time.sleep(2.0 * (attempt + 1))
    raise RuntimeError(f"submit_sched failed for {sig}: {last_err}")


def build_c1a_specs() -> list[tuple[str, float, str, int, int, str]]:
    """22 shards x 50 runs = 1,100 runs matching first_paper_v12 plan 1-to-1!"""
    specs = []
    # 3 cities x 200 baseline (0% bypass) = 12 shards x 50 = 600 runs
    for ct, tag in (("slc_700e_sb_osm", "slc"), ("paris_bsg_osm", "paris"), ("barcelona_imd_1875", "bcn")):
        for i0 in (1, 51, 101, 151):
            specs.append((ct, 0.0, "base", i0, i0 + 49, f"v12_c1a_{tag}_b0_base_{i0:03d}_{i0+49:03d}"))
    # SLC 20% bypass cal baseline (101..200) = 2 shards x 50 = 100 runs
    for i0 in (101, 151):
        specs.append(("slc_700e_sb_osm", 0.2, "base", i0, i0 + 49, f"v12_c1a_slc_b20_base_{i0:03d}_{i0+49:03d}"))
    # Paired metered cal counterfactuals (101..200) for SLC 0%, SLC 20%, Paris 0%, BCN 0% = 8 shards x 50 = 400 runs
    for ct, bf, tag in (
        ("slc_700e_sb_osm", 0.0, "slc_b0"),
        ("slc_700e_sb_osm", 0.2, "slc_b20"),
        ("paris_bsg_osm", 0.0, "paris_b0"),
        ("barcelona_imd_1875", 0.0, "bcn_b0"),
    ):
        for i0 in (101, 151):
            specs.append((ct, bf, "meter", i0, i0 + 49, f"v12_c1a_{tag}_meter_{i0:03d}_{i0+49:03d}"))
    assert len(specs) == 22
    return specs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", required=True, choices=["stage_and_wave1", "wave2_c1b", "status", "pull_all"])
    ap.add_argument("--run-tag", default="v12_r1")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-dispatch", action="store_true")
    args = ap.parse_args()
    dirs = resolve_dirs(args.run_tag)
    if args.dry_run:
        print(json.dumps({"phase": args.phase, "run_tag": args.run_tag, "c1a_shards": len(build_c1a_specs()), **dirs}, indent=2))
        return 0

    OUT_LOCAL.mkdir(parents=True, exist_ok=True)
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)

    if args.phase == "stage_and_wave1":
        tgz = _make_tgz([
            (ROOT / "scripts/remote/v12_closure/run_v12_b1_existing_live_audit.py", "run_v12_b1_existing_live_audit.py"),
            (ROOT / "scripts/remote/v12_closure/run_v12_c1_causal_bifurcation_worker.py", "run_v12_c1_causal_bifurcation_worker.py"),
        ])
        chk = ssh_hpc(
            f"mkdir -p {HPC_STAGE}/scripts {HPC_STAGE}/outputs {dirs['c1a_dir']} {dirs['c1b_dir']} && "
            f"tar -xzf - -C {HPC_STAGE}/scripts && "
            f"ls -1 {HPC_STAGE}/results_v11/c1_live_r2/*.json | wc -l",
            stdin_bytes=tgz,
        )
        print(f"Staged v12 scripts ({len(tgz):,} B). c1_live_r2 count: {chk.strip()}")

        tasks = []
        # 1. V12-B1 existing-asset audit (zero new traffic!)
        tid_b1 = submit_sched(
            "v12_b1_existing_audit",
            "v12.0 V12-B1 existing c1_live_r2 event-key, two-world divergence & n=6 trajectory-clustered audit",
            f"{HPC_PY} {HPC_STAGE}/scripts/run_v12_b1_existing_live_audit.py --stage-dir {HPC_STAGE} --out-json {dirs['b1_out']}",
            cpus=4, ram_mb=4096,
        )
        tasks.append({"group": "b1", "sig": "v12_b1_existing_audit", "id": tid_b1})

        # 2. V12-C1a: 22 shards x 50 runs = 1,100 runs (16 CPUs each = 352 CPUs across 608 free!)
        c1_py = f"{HPC_PY} {HPC_STAGE}/scripts/run_v12_c1_causal_bifurcation_worker.py"
        for ct, bf, arm, i0, i1, sig in build_c1a_specs():
            oj = f"{dirs['c1a_dir']}/{sig}.json"
            tid = submit_sched(
                sig,
                f"v12.0 C1a {ct} b={bf} {arm} {i0}-{i1} (50 runs)",
                f"{c1_py} --mode c1a_shard --city {ct} --bypass-frac {bf} --mode-arm {arm} --id-range {i0}-{i1} --workers 16 --out-json {oj}",
                cpus=16, ram_mb=6144,
            )
            tasks.append({"group": "c1a", "sig": sig, "id": tid})
        (MANIFEST_DIR / "v12_wave1_submitted.json").write_text(json.dumps({"count": len(tasks), "run_tag": args.run_tag, "tasks": tasks}, indent=2), encoding="utf-8")
        if tasks:
            print(f"Submitted {len(tasks)} Wave-1 tasks ({tasks[0]['id']}..{tasks[-1]['id']})!")
        if not args.no_dispatch:
            subprocess.Popen([SCHED_CMD, "dispatch"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    elif args.phase == "wave2_c1b":
        c1_py = f"{HPC_PY} {HPC_STAGE}/scripts/run_v12_c1_causal_bifurcation_worker.py"
        out_fit = ssh_hpc(f"{c1_py} --mode fit_c1a --res-dir {dirs['c1a_dir']} --out-json {dirs['c1a_bundle']}", timeout=180)
        print("fit_c1a:\n" + out_fit.strip())
        # Pull compact B1 & C1a bundles
        for r_path, l_name in (
            (dirs["b1_out"], "v12_b1_existing_live_and_paired_audit.json"),
            (dirs["c1a_bundle"], "v12_c1a_connected_endpoint_bundles.json"),
        ):
            data = ssh_hpc(f"cat {r_path}")
            (OUT_LOCAL / l_name).write_text(data, encoding="utf-8")
            print(f"Pulled {l_name} ({len(data):,} chars)")

        bnd = json.loads((OUT_LOCAL / "v12_c1a_connected_endpoint_bundles.json").read_text(encoding="utf-8"))
        eligible = bnd["eligible_strata_list"]
        print(f"Dispatching 20 independent histories x {len(eligible)} eligible strata = {20*len(eligible)} shards: {eligible}")
        tasks = []
        for st in eligible:
            for tidx in range(1, 21):
                sig = f"v12_c1b_{st}_t{tidx:02d}"
                oj = f"{dirs['c1b_dir']}/{sig}.json"
                tid = submit_sched(
                    sig,
                    f"v12.0 C1b {st} traj {tidx}/20 (4 shifts x 7 arms + saveState twins)",
                    f"{c1_py} --mode live_traj --stratum {st} --traj-id {tidx} --workers 7 --bundle-json {dirs['c1a_bundle']} --out-json {oj}",
                    cpus=8, ram_mb=6144,
                )
                tasks.append({"group": "c1b", "stratum": st, "traj_id": tidx, "sig": sig, "id": tid})
        (MANIFEST_DIR / "v12_wave2_submitted.json").write_text(json.dumps({"count": len(tasks), "run_tag": args.run_tag, "eligible_strata": eligible, "tasks": tasks}, indent=2), encoding="utf-8")
        if tasks:
            print(f"Submitted {len(tasks)} Wave-2 shards ({tasks[0]['id']}..{tasks[-1]['id']})!")
        if not args.no_dispatch:
            subprocess.Popen([SCHED_CMD, "dispatch"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    elif args.phase == "status":
        s = ssh_hpc(
            f"echo b1=$(test -f {dirs['b1_out']} && echo 1 || echo 0); "
            f"echo c1a=$(ls -1 {dirs['c1a_dir']}/*.json 2>/dev/null | wc -l)/22; "
            f"echo c1b=$(ls -1 {dirs['c1b_dir']}/*.json 2>/dev/null | wc -l)"
        )
        print(s.strip())

    elif args.phase == "pull_all":
        c1_py = f"{HPC_PY} {HPC_STAGE}/scripts/run_v12_c1_causal_bifurcation_worker.py"
        out_an = ssh_hpc(f"{c1_py} --mode analyze_live --res-dir {dirs['c1b_dir']} --bundle-json {dirs['c1a_bundle']} --out-json {dirs['c1b_out']}", timeout=240)
        print("analyze_live:\n" + out_an.strip())
        data = ssh_hpc(f"cat {dirs['c1b_out']}")
        (OUT_LOCAL / "v12_c1b_decisive_causal_bifurcation.json").write_text(data, encoding="utf-8")
        print(f"Pulled v12_c1b_decisive_causal_bifurcation.json ({len(data):,} chars)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

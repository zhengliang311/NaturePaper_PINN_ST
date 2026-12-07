#!/usr/bin/env python3
"""v11.0 Pre-Registered Ultra-Parallel Scheduleurm Pipeline Launcher.

Safely stages LF-normalized scripts via single tar.gz SSH streams (no MaxStartups drops),
verifies remote dependencies, and submits strictly to `gpu2` and HPC `node001..node007`
(NEVER touching `gpu1` or other projects!).

Phases:
  --phase stage_and_wave1 : Upload scripts + launch gpu2 C3 (2 jobs) + HPC B1 (1 job)
                            + HPC C2 single-factor BCN (16 shards = 800 runs)
                            + HPC C1 Part-1 unified physical endpoint & loops (12 shards = 720 runs)
                            = 31 ultra-parallel jobs!
  --phase wave2_live      : Run fit_phys + analyze_c2 on HPC, then launch HPC C1 Part-2
                            24 independent un-sliced 8-shift (40-blockage) trajectory shards
                            (1,152 continuous SUMO shifts = 5,760 live blockages, full 2-sided
                            Mondrian ACI + live q=15% IPW probing)!
  --phase pull_all        : Run analyze_live on HPC and pull ONLY compact verified JSON summaries
                            to `artifacts/remote_evidence/v11_closure_20261206/`!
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

SSH_OPTS = [
    "-o", "ConnectTimeout=25",
    "-o", "BatchMode=yes",
    "-o", "IdentitiesOnly=yes",
    "-i", SSH_KEY,
]

GPU2_HOST = "erzhu419@scheduleurm-gpu2"
GPU2_PORT = "23035"
GPU2_ALIAS = "[tf290q6n.zjz-service.cn]:23035"
GPU2_PY = "/home/erzhu419/NaturePaper_PINN_ST_envs/pinn_py311_torch260_cu118/bin/python"
GPU2_BASE = "/home/erzhu419/NaturePaper_PINN_ST_runs/v10_closure"

HPC_HOST = "zhengliang01@202.197.46.16"
PROXY_CMD = "ssh -o ConnectTimeout=25 -o BatchMode=yes -W %h:%p scheduleurm-gpu1"
HPC_PY = "/home/zhengliang01/NaturePaper_PINN_ST_envs/first_paper_cpu_20261015_r2/venv/bin/python"
HPC_STAGE = "/home/zhengliang01/scheduleurm_work/v10_sumo_stage"
HPC_NODES = ["node002", "node003", "node007", "node001", "node004", "node005", "node006"]

OUT_LOCAL = ROOT / "artifacts/remote_evidence/v11_closure_20261206"
MANIFEST_DIR = OUT_LOCAL / "manifests"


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


def ssh_hpc(cmd: str, stdin_bytes: bytes | None = None, timeout: int = 120) -> str:
    full = ["ssh", *SSH_OPTS, "-o", "StrictHostKeyChecking=no", "-o", f"ProxyCommand={PROXY_CMD}", HPC_HOST, cmd]
    r = subprocess.run(full, input=stdin_bytes, capture_output=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(f"HPC SSH rc={r.returncode}: {r.stderr.decode('utf-8','replace')}")
    return r.stdout.decode("utf-8", "replace")


def ssh_gpu2(cmd: str, stdin_bytes: bytes | None = None, timeout: int = 120) -> str:
    full = ["ssh", *SSH_OPTS, "-o", "StrictHostKeyChecking=yes", "-p", GPU2_PORT, "-o", f"HostKeyAlias={GPU2_ALIAS}", GPU2_HOST, cmd]
    r = subprocess.run(full, input=stdin_bytes, capture_output=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(f"GPU2 SSH rc={r.returncode}: {r.stderr.decode('utf-8','replace')}")
    return r.stdout.decode("utf-8", "replace")


def submit_sched(sig: str, desc: str, cmd: str, cwd: str, nodes: list[str], cpus: int, ram_mb: int) -> str:
    args = [
        SCHED_CMD, "submit",
        "--skip-launch-staging",
        "--max-auto-retry", "0",
        "--vram", "0",
        "--cpu", str(cpus),
        "--ram-mb", str(ram_mb),
        "--project", "v11_closure",
        "--signature", f"NaturePaper_PINN_ST/{sig}",
        "--description", desc,
        "--cwd", cwd,
        "--cmd", cmd,
    ]
    for nd in nodes:
        args += ["--allowed-node", nd]
    r = subprocess.run(args, capture_output=True, text=True, check=True)
    line = (r.stdout or "").strip().splitlines()[0]
    return line.split()[1] if line.startswith("submitted ") else line


def stage_scripts(live_subdir: str = "c1_live_r2") -> None:
    hpc_files = [
        (ROOT / "scripts/remote/v11_closure/run_v11_b1_identity_and_stats_audit.py", "run_v11_b1_identity_and_stats_audit.py"),
        (ROOT / "scripts/remote/v11_closure/run_v11_c2_bcn_single_factor_worker.py", "run_v11_c2_bcn_single_factor_worker.py"),
        (ROOT / "scripts/remote/v11_closure/run_v11_c1_unified_and_live_worker.py", "run_v11_c1_unified_and_live_worker.py"),
    ]
    tgz_hpc = _make_tgz(hpc_files)
    chk_hpc = ssh_hpc(
        f"mkdir -p {HPC_STAGE}/scripts {HPC_STAGE}/outputs {HPC_STAGE}/results_v11/c2_bcn "
        f"{HPC_STAGE}/results_v11/c1_phys {HPC_STAGE}/results_v11/{live_subdir} && "
        f"tar -xzf - -C {HPC_STAGE}/scripts && "
        f"test -x {HPC_PY} && ls -1 {HPC_STAGE}/nets/*.net.xml | wc -l && "
        f"ls -1 {HPC_STAGE}/results_v10_1/*/*.json | wc -l",
        stdin_bytes=tgz_hpc,
    )
    print(f"Staged 3 scripts to HPC ({len(tgz_hpc):,} B). Net/v10.1 shard counts:\n{chk_hpc.strip()}")

    gpu2_files = [
        (ROOT / "scripts/remote/v10_closure/run_v10_ngsim_ambiguity_audit.py", "run_v10_ngsim_ambiguity_audit.py"),
        (ROOT / "scripts/remote/v11_closure/run_v11_c3_ngsim_and_40city_closure.py", "run_v11_c3_ngsim_and_40city_closure.py"),
    ]
    tgz_g2 = _make_tgz(gpu2_files)
    chk_g2 = ssh_gpu2(
        f"mkdir -p {GPU2_BASE}/scripts {GPU2_BASE}/outputs && "
        f"tar -xzf - -C {GPU2_BASE}/scripts && "
        f"ls -1 {GPU2_BASE}/osm_40city/*_4km.json | wc -l && "
        f"test -f {GPU2_BASE}/outputs/v10_r1_40city_boeing_morphology.json && echo OSM_OK",
        stdin_bytes=tgz_g2,
    )
    print(f"Staged 2 scripts to gpu2 ({len(tgz_g2):,} B). Check:\n{chk_g2.strip()}")


def resolve_live_dir(live_subdir: str = "c1_live_r2") -> str:
    """Single canonical path resolver shared by stage, status, wave2_live, and pull_all."""
    return f"{HPC_STAGE}/results_v11/{live_subdir}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", required=True, choices=["stage_and_wave1", "status", "wave2_live", "pull_all"])
    ap.add_argument("--live-subdir", default="c1_live_r2", help="Isolated live trajectory subdir (default: c1_live_r2; old pre-fix c1_live excluded).")
    ap.add_argument("--dry-run", action="store_true", help="Print resolved read/write paths without SSH or job submission.")
    args = ap.parse_args()
    live_dir = resolve_live_dir(args.live_subdir)
    if args.dry_run:
        print(json.dumps({
            "phase": args.phase,
            "live_subdir": args.live_subdir,
            "wave2_write_dir": live_dir,
            "status_check_dir": live_dir,
            "pull_all_read_dir": live_dir,
            "consistent": True,
        }, indent=2))
        return 0
    OUT_LOCAL.mkdir(parents=True, exist_ok=True)
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)

    if args.phase == "stage_and_wave1":
        stage_scripts(args.live_subdir)
        tasks = []

        # gpu2 C3: 2 parallel tasks (NGSIM conservative bounds + 40-city directed signal & WCC audit)
        t_ng = submit_sched(
            "v11_c3_ngsim_bounds",
            "v11.0 C3-A: NGSIM provable mixed-assignment conservative queue-growth bounds",
            (
                f"{GPU2_PY} {GPU2_BASE}/scripts/run_v11_c3_ngsim_and_40city_closure.py --mode ngsim "
                f"--ngsim-dir /home/erzhu419/NaturePaper_PINN_ST_runs/v7_audit/ngsim_official "
                f"--peachtree-sig-dir /home/erzhu419/NaturePaper_PINN_ST_runs/v7_audit/ngsim_official/peachtree_signal_change_csv "
                f"--vlen-session-csv /home/erzhu419/NaturePaper_PINN_ST_runs/v8_audit/data/ngsim_vehicle_lengths_session.csv "
                f"--out-json {GPU2_BASE}/outputs/v11_c3_ngsim_conservative_bounds.json"
            ),
            GPU2_BASE, ["gpu2"], cpus=4, ram_mb=8192,
        )
        tasks.append({"group": "c3_gpu2", "sig": "v11_c3_ngsim_bounds", "id": t_ng})

        t_osm = submit_sched(
            "v11_c3_osm40_audit",
            "v11.0 C3-B: 40-city directed signal spacing, Boeing induced-WCC vs path40, unique clipped edges",
            (
                f"{GPU2_PY} {GPU2_BASE}/scripts/run_v11_c3_ngsim_and_40city_closure.py --mode osm40 "
                f"--cache-dir {GPU2_BASE}/osm_40city "
                f"--v10-osm-json {GPU2_BASE}/outputs/v10_r1_40city_boeing_morphology.json "
                f"--out-json {GPU2_BASE}/outputs/v11_c3_40city_topology_audit.json"
            ),
            GPU2_BASE, ["gpu2"], cpus=4, ram_mb=8192,
        )
        tasks.append({"group": "c3_gpu2", "sig": "v11_c3_osm40_audit", "id": t_osm})

        # HPC B1: 1 job auditing ALL 8,540 existing runs (zero silent overwrite) + 4-quadrant PPV* + B_A + sim CIs + BCN 2L/3L/4L
        t_b1 = submit_sched(
            "v11_b1_identity_stats",
            "v11.0 B1: Exact 8,540-run identity/duplicate audit + 4-quadrant PPV* + B_A + sim CIs + BCN lane strata",
            f"{HPC_PY} {HPC_STAGE}/scripts/run_v11_b1_identity_and_stats_audit.py --stage {HPC_STAGE} --out-json {HPC_STAGE}/outputs/v11_b1_identity_and_stats_closure.json",
            HPC_STAGE, HPC_NODES, cpus=8, ram_mb=12288,
        )
        tasks.append({"group": "b1_hpc", "sig": "v11_b1_identity_stats", "id": t_b1})

        # HPC C2: 16 shards x 50 runs = 800 runs (controlled single-factor BCN demand x protocol factorial!)
        c2_py = f"{HPC_PY} {HPC_STAGE}/scripts/run_v11_c2_bcn_single_factor_worker.py"
        for dt in ("d1350", "d1875"):
            for pt in ("P_old", "P_new"):
                for bf, bl in ((0.0, "b0"), (0.2, "b20")):
                    for sr, stg in (("9001-9010", "s1"), ("9011-9020", "s2")):
                        sig = f"v11_c2_{dt}_{pt}_{bl}_{stg}"
                        oj = f"{HPC_STAGE}/results_v11/c2_bcn/{sig}.json"
                        tid = submit_sched(
                            sig, f"v11.0 C2 BCN {dt} {pt} {bl} {sr} (50 runs)",
                            f"{c2_py} --mode run --dem-tag {dt} --proto-tag {pt} --bypass-frac {bf} --seed-range {sr} --workers 10 --out-json {oj}",
                            HPC_STAGE, HPC_NODES, cpus=10, ram_mb=4096,
                        )
                        tasks.append({"group": "c2_bcn", "sig": sig, "id": tid})

        # HPC C1 Part-1: 12 shards x 60 runs = 720 runs (unified physical upstream-contact endpoint + point-loop vs full-link!)
        c1_py = f"{HPC_PY} {HPC_STAGE}/scripts/run_v11_c1_unified_and_live_worker.py"
        for ct, sub in (("slc_700e_sb_osm", "slc"), ("paris_bsg_osm", "paris"), ("barcelona_imd_1875", "bcn")):
            for i0 in (1, 61, 121, 181):
                i1 = i0 + 59
                sig = f"v11_c1p_{sub}_{i0:03d}_{i1:03d}"
                oj = f"{HPC_STAGE}/results_v11/c1_phys/{sig}.json"
                tid = submit_sched(
                    sig, f"v11.0 C1-phys {sub} {i0}-{i1} (60 runs)",
                    f"{c1_py} --mode phys_collect --city {ct} --id-range {i0}-{i1} --workers 12 --out-json {oj}",
                    HPC_STAGE, HPC_NODES, cpus=12, ram_mb=4096,
                )
                tasks.append({"group": "c1_phys", "sig": sig, "id": tid})

        (MANIFEST_DIR / "v11_wave1_submitted.json").write_text(json.dumps({"count": len(tasks), "tasks": tasks}, indent=2), encoding="utf-8")
        print(f"Submitted {len(tasks)} Wave-1 parallel tasks! ({tasks[0]['id']}..{tasks[-1]['id']})")
        subprocess.run([SCHED_CMD, "dispatch"], check=False)

    elif args.phase == "status":
        hpc_s = ssh_hpc(
            f"echo b1=$(test -f {HPC_STAGE}/outputs/v11_b1_identity_and_stats_closure.json && echo 1 || echo 0); "
            f"echo c2=$(ls -1 {HPC_STAGE}/results_v11/c2_bcn/*.json 2>/dev/null | wc -l)/16; "
            f"echo c1p=$(ls -1 {HPC_STAGE}/results_v11/c1_phys/*.json 2>/dev/null | wc -l)/12; "
            f"echo c1l=$(ls -1 {live_dir}/*.json 2>/dev/null | wc -l)/24"
        )
        g2_s = ssh_gpu2(
            f"echo ngsim=$(test -f {GPU2_BASE}/outputs/v11_c3_ngsim_conservative_bounds.json && echo 1 || echo 0); "
            f"echo osm40=$(test -f {GPU2_BASE}/outputs/v11_c3_40city_topology_audit.json && echo 1 || echo 0)"
        )
        print("HPC:\n" + hpc_s.strip())
        print("GPU2:\n" + g2_s.strip())

    elif args.phase == "wave2_live":
        # 1. Run fit_phys + analyze_c2 directly on HPC (takes ~3 s total!)
        out_fit = ssh_hpc(
            f"{HPC_PY} {HPC_STAGE}/scripts/run_v11_c1_unified_and_live_worker.py --mode fit_phys "
            f"--res-dir {HPC_STAGE}/results_v11/c1_phys --out-json {HPC_STAGE}/outputs/v11_c1_model_bundles.json && "
            f"{HPC_PY} {HPC_STAGE}/scripts/run_v11_c2_bcn_single_factor_worker.py --mode analyze "
            f"--res-dir {HPC_STAGE}/results_v11/c2_bcn --out-json {HPC_STAGE}/outputs/v11_c2_bcn_single_factor_demand.json",
            timeout=180,
        )
        print("HPC fit_phys + analyze_c2:\n" + out_fit.strip())

        # 2. Pull completed B1, C2, and gpu2 C3 JSONs immediately!
        for fn in ("v11_b1_identity_and_stats_closure.json", "v11_c2_bcn_single_factor_demand.json"):
            data = ssh_hpc(f"cat {HPC_STAGE}/outputs/{fn}")
            (OUT_LOCAL / fn).write_text(data, encoding="utf-8")
            print(f"Pulled {fn} ({len(data):,} chars)")
        for fn in ("v11_c3_ngsim_conservative_bounds.json", "v11_c3_40city_topology_audit.json"):
            try:
                data = ssh_gpu2(f"test -f {GPU2_BASE}/outputs/{fn} && cat {GPU2_BASE}/outputs/{fn}")
                if data.strip():
                    (OUT_LOCAL / fn).write_text(data, encoding="utf-8")
                    print(f"Pulled {fn} ({len(data):,} chars)")
            except Exception as exc:
                print(f"Skipping {fn} for now: {exc}")

        # 3. Submit Wave 2: 24 independent un-sliced 8-shift (40-blockage) full 2-sided Mondrian ACI trajectories!
        c1_py = f"{HPC_PY} {HPC_STAGE}/scripts/run_v11_c1_unified_and_live_worker.py"
        tasks = []
        for stratum in ("slc_b0", "slc_b20", "bcn1875_b0", "paris_b0"):
            for tidx in range(1, 7):
                sig = f"v11_c1l_{stratum}_t{tidx}"
                oj = f"{live_dir}/{sig}.json"
                tid = submit_sched(
                    sig, f"v11.0 C1-live {stratum} traj {tidx} (48 continuous shifts, 240 live blockages)",
                    f"{c1_py} --mode live_traj --stratum {stratum} --traj-id {tidx} --workers 6 "
                    f"--bundle-json {HPC_STAGE}/outputs/v11_c1_model_bundles.json --out-json {oj}",
                    HPC_STAGE, HPC_NODES, cpus=8, ram_mb=6144,
                )
                tasks.append({"group": "c1_live", "stratum": stratum, "traj_id": tidx, "sig": sig, "id": tid})
        (MANIFEST_DIR / "v11_wave2_submitted.json").write_text(json.dumps({"count": len(tasks), "tasks": tasks}, indent=2), encoding="utf-8")
        print(f"Submitted {len(tasks)} Wave-2 live continuous trajectory shards ({tasks[0]['id']}..{tasks[-1]['id']})!")
        subprocess.run([SCHED_CMD, "dispatch"], check=False)

    elif args.phase == "pull_all":
        out_an = ssh_hpc(
            f"{HPC_PY} {HPC_STAGE}/scripts/run_v11_c1_unified_and_live_worker.py --mode analyze_live "
            f"--res-dir {live_dir} "
            f"--bundle-json {HPC_STAGE}/outputs/v11_c1_model_bundles.json "
            f"--out-json {HPC_STAGE}/outputs/v11_c1_unified_endpoint_and_live_mondrian.json",
            timeout=180,
        )
        print("HPC analyze_live:\n" + out_an.strip())
        fn = "v11_c1_unified_endpoint_and_live_mondrian.json"
        data = ssh_hpc(f"cat {HPC_STAGE}/outputs/{fn}")
        (OUT_LOCAL / fn).write_text(data, encoding="utf-8")
        print(f"Pulled {fn} ({len(data):,} chars)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

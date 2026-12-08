#!/usr/bin/env python3
"""v14.0 Single-Entry Ultra-Parallel Scheduleurm Launcher (strict matching read/write paths).

All commands prepend `OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1` from the start
to prevent multi-process OpenBLAS thread contention (`RLIMIT_NPROC`).

Phases:
  --phase stage_and_wave : Upload LF-normalized v14 scripts to HPC shared NFS + submit ALL
                           82 ultra-parallel shards cleanly across node001..node007:
                             *  1 task   V14-B  (zero-new-SUMO archive re-audit, ~2 s)
                             *  9 shards V14-C0 (expanded 9-fork micro-state fidelity gate)
                             * 12 shards V14-C2 (strict zero-fallback XML lane audit, 600 runs)
                             * 60 shards V14-C1 (same-ledger J(h) & spatial queue, 276 runs)
  --phase status         : Print HPC shard counts vs locked expected totals (9 / 12 / 60).
  --phase pull_all       : Run exact-Cartesian remote mergers on HPC & pull compact JSONs locally.
  --dry-run              : Print canonical read/write paths with zero SSH/submission.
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
HPC_NODES = ["node001", "node002", "node003", "node004", "node005", "node006", "node007"]

OUT_LOCAL = ROOT / "artifacts/remote_evidence/v14_closure_20261208"
MANIFEST_DIR = OUT_LOCAL / "manifests"
CITIES_LANE = ["slc_700e_sb_osm", "barcelona_imd_1875", "paris_bsg_osm"]
ELIGIBLE_STRATA = ["slc_b0", "slc_b20", "bcn1875_b0"]


def resolve_dirs(run_tag: str = "v14_r1") -> dict[str, str]:
    base = f"{HPC_STAGE}/results_v14/{run_tag}"
    return {
        "run_tag": run_tag,
        "base_dir": base,
        "c0_dir": f"{base}/c0_forks",
        "c2_dir": f"{base}/c2_strict_lane",
        "c1_dir": f"{base}/c1_same_ledger",
        "b_out": f"{HPC_STAGE}/outputs/v14_b_zero_sumo_audit.json",
        "c0_out": f"{HPC_STAGE}/outputs/v14_c0_expanded_restoration_fidelity_gate.json",
        "c2_out": f"{HPC_STAGE}/outputs/v14_c2_strict_xml_lane_endpoint_audit.json",
        "c1_out": f"{HPC_STAGE}/outputs/v14_c1_same_ledger_time_and_spatial_decomp.json",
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


def ssh_hpc(cmd: str, stdin_bytes: bytes | None = None, timeout: int = 240) -> str:
    full = ["ssh", *SSH_OPTS, "-o", "StrictHostKeyChecking=no", "-o", f"ProxyCommand={PROXY_CMD}", HPC_HOST, cmd]
    r = subprocess.run(full, input=stdin_bytes, capture_output=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(f"HPC SSH rc={r.returncode}: {r.stderr.decode('utf-8', 'replace')}")
    return r.stdout.decode("utf-8", "replace")


def pull_file_hpc(remote_path: str, local_path: Path) -> int:
    data = ssh_hpc(f"cat '{remote_path}'", timeout=240).encode("utf-8")
    local_path.parent.mkdir(parents=True, exist_ok=True)
    local_path.write_bytes(data)
    return len(data)


def _active_sigs() -> dict[str, str]:
    qp = Path(r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\queue.json")
    if not qp.exists():
        return {}
    raw = json.loads(qp.read_text(encoding="utf-8"))
    tasks = raw if isinstance(raw, list) else raw.get("tasks", [])
    return {
        str(t.get("signature", "")): str(t["id"])
        for t in tasks
        if isinstance(t, dict) and t.get("status") in ("queued", "launching", "running", "done")
    }


def submit_sched(sig: str, desc: str, cmd: str, cpus: int = 1, ram_mb: int = 3500, allow_dup: bool = False) -> str:
    full_sig = f"NaturePaper_PINN_ST/{sig}"
    if not allow_dup:
        act = _active_sigs()
        if full_sig in act:
            return act[full_sig]
    wrapped = f"{ENV_1T} {cmd}" if not cmd.startswith("env ") else cmd
    args = [
        SCHED_CMD, "submit",
        "--project", "NaturePaper_PINN_ST",
        "--resource-family", "cpu",
        "--cpu-cores", str(cpus),
        "--ram-mb", str(ram_mb),
        "--priority", "80",
        "--skip-launch-staging",
        "--signature", full_sig,
        "--description", desc,
        "--cwd", HPC_STAGE,
        "--cmd", wrapped,
    ]
    for nd in HPC_NODES:
        args += ["--allowed-node", nd]
    if allow_dup:
        args.append("--allow-duplicate")
    last_err = ""
    for att in range(6):
        try:
            r = subprocess.run(args, capture_output=True, text=True, timeout=45)
            out = (r.stdout + "\n" + r.stderr).strip()
            if r.returncode == 0:
                for tok in out.replace(",", " ").replace(":", " ").split():
                    if tok.startswith("t") and tok[1:].isdigit():
                        return tok
                return out[:60]
            last_err = out[:240]
        except Exception as exc:
            last_err = str(exc)
        time.sleep(1.5 * (att + 1))
    raise RuntimeError(f"submit_sched failed for {sig}: {last_err}")


def stage_scripts() -> None:
    files = [
        (ROOT / "scripts/remote/v14_closure/run_v14_b_zero_sumo_audit.py", "scripts/run_v14_b_zero_sumo_audit.py"),
        (ROOT / "scripts/remote/v14_closure/run_v14_c_same_ledger_and_lane_worker.py", "scripts/run_v14_c_same_ledger_and_lane_worker.py"),
    ]
    tgz = _make_tgz(files)
    ssh_hpc(f"mkdir -p {HPC_STAGE}/scripts {HPC_STAGE}/outputs && tar -xzf - -C {HPC_STAGE}", stdin_bytes=tgz, timeout=90)
    chk = ssh_hpc(
        f"{ENV_1T} {HPC_PY} -m py_compile "
        f"{HPC_STAGE}/scripts/run_v14_b_zero_sumo_audit.py "
        f"{HPC_STAGE}/scripts/run_v14_c_same_ledger_and_lane_worker.py && echo STAGE_V14_OK"
    )
    print(chk.strip())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", required=True, choices=["stage_and_wave", "status", "pull_all"])
    ap.add_argument("--run-tag", type=str, default="v14_r1")
    ap.add_argument("--subset", type=str, default="all", choices=["all", "b", "c0", "c2", "c1"])
    ap.add_argument("--no-dispatch", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    d = resolve_dirs(args.run_tag)
    if args.dry_run:
        print(json.dumps({"dry_run": True, "phase": args.phase, "subset": args.subset, "dirs": d, "env_1t": ENV_1T}, indent=2))
        return 0

    w_b = f"{HPC_STAGE}/scripts/run_v14_b_zero_sumo_audit.py"
    w_c = f"{HPC_STAGE}/scripts/run_v14_c_same_ledger_and_lane_worker.py"

    if args.phase == "stage_and_wave":
        stage_scripts()
        ssh_hpc(f"mkdir -p '{d['c0_dir']}' '{d['c2_dir']}' '{d['c1_dir']}'")
        submitted = []
        if args.subset in ("all", "b"):
            tid = submit_sched(
                f"v14_b_zero_sumo_{args.run_tag}",
                f"Paper1 v14.0 V14-B zero-SUMO archive re-audit ({args.run_tag})",
                f"{HPC_PY} -u {w_b} --stage-dir {HPC_STAGE} --out-json {d['b_out']}",
                cpus=1, ram_mb=2000,
            )
            submitted.append(("b", tid))
        if args.subset in ("all", "c0"):
            for fi in range(9):
                tid = submit_sched(
                    f"v14_c0_fork_{fi:02d}",
                    f"Paper1 v14.0 V14-C0 expanded restoration fork {fi}/8",
                    f"{HPC_PY} -u {w_c} --mode c0_fork --stage-dir {HPC_STAGE} --fork-idx {fi} --out-json {d['c0_dir']}/v14_c0_fork_{fi:02d}.json",
                    cpus=1, ram_mb=3500,
                )
                submitted.append((f"c0_{fi:02d}", tid))
        if args.subset in ("all", "c2"):
            for ct in CITIES_LANE:
                for s0 in (1, 51, 101, 151):
                    s1 = s0 + 49
                    tid = submit_sched(
                        f"v14_c2_lane_{ct}_{s0:03d}_{s1:03d}",
                        f"Paper1 v14.0 V14-C2 strict XML lane {ct} {s0}..{s1}",
                        f"{HPC_PY} -u {w_c} --mode c2_strict_lane --stage-dir {HPC_STAGE} --city-tag {ct} --start-id {s0} --end-id {s1} --out-json {d['c2_dir']}/v14_c2_{ct}_{s0:03d}_{s1:03d}.json",
                        cpus=1, ram_mb=3500,
                    )
                    submitted.append((f"c2_{ct}_{s0}", tid))
        if args.subset in ("all", "c1"):
            for st in ELIGIBLE_STRATA:
                for tr in range(1, 21):
                    tid = submit_sched(
                        f"v14_c1_j_{st}_t{tr:02d}",
                        f"Paper1 v14.0 V14-C1 same-ledger J(h) {st} traj {tr:02d}",
                        f"{HPC_PY} -u {w_c} --mode c1_same_ledger --stage-dir {HPC_STAGE} --stratum {st} --traj-id {tr} --out-json {d['c1_dir']}/v14_c1_{st}_t{tr:02d}.json",
                        cpus=1, ram_mb=4000,
                    )
                    submitted.append((f"c1_{st}_t{tr:02d}", tid))
        MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
        (MANIFEST_DIR / f"v14_submitted_{args.subset}.json").write_text(json.dumps(submitted, indent=2), encoding="utf-8")
        print(f"Submitted/tracked {len(submitted)} v14 tasks.")
        if not args.no_dispatch:
            subprocess.run([SCHED_CMD, "dispatch"], timeout=60, check=False)

    elif args.phase == "status":
        out = ssh_hpc(
            f"echo b=$(test -f '{d['b_out']}' && echo 1 || echo 0)/1; "
            f"echo c0=$(ls -1 '{d['c0_dir']}'/*.json 2>/dev/null | wc -l)/9; "
            f"echo c2=$(ls -1 '{d['c2_dir']}'/*.json 2>/dev/null | wc -l)/12; "
            f"echo c1=$(ls -1 '{d['c1_dir']}'/*.json 2>/dev/null | wc -l)/60"
        )
        print(out.strip())

    elif args.phase == "pull_all":
        OUT_LOCAL.mkdir(parents=True, exist_ok=True)
        if args.subset in ("all", "b"):
            sz = pull_file_hpc(d["b_out"], OUT_LOCAL / "v14_b_zero_sumo_audit.json")
            print(f"PULLED v14_b_zero_sumo_audit.json ({sz:,} B)")
        if args.subset in ("all", "c0"):
            print(ssh_hpc(f"{ENV_1T} {HPC_PY} {w_c} --mode analyze_c0 --res-dir '{d['c0_dir']}' --out-json '{d['c0_out']}'").strip())
            sz = pull_file_hpc(d["c0_out"], OUT_LOCAL / "v14_c0_expanded_restoration_fidelity_gate.json")
            print(f"PULLED v14_c0_expanded_restoration_fidelity_gate.json ({sz:,} B)")
        if args.subset in ("all", "c2"):
            print(ssh_hpc(f"{ENV_1T} {HPC_PY} {w_c} --mode analyze_c2 --stage-dir {HPC_STAGE} --res-dir '{d['c2_dir']}' --out-json '{d['c2_out']}'").strip())
            sz = pull_file_hpc(d["c2_out"], OUT_LOCAL / "v14_c2_strict_xml_lane_endpoint_audit.json")
            print(f"PULLED v14_c2_strict_xml_lane_endpoint_audit.json ({sz:,} B)")
        if args.subset in ("all", "c1"):
            print(ssh_hpc(f"{ENV_1T} {HPC_PY} {w_c} --mode analyze_c1 --res-dir '{d['c1_dir']}' --out-json '{d['c1_out']}'", timeout=240).strip())
            sz = pull_file_hpc(d["c1_out"], OUT_LOCAL / "v14_c1_same_ledger_time_and_spatial_decomp.json")
            print(f"PULLED v14_c1_same_ledger_time_and_spatial_decomp.json ({sz:,} B)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

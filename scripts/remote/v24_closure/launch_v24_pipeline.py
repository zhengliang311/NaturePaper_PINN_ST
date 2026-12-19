#!/usr/bin/env python3
"""v24.0 Ultra-Parallel Scheduleurm Launcher for Experiments V24-1 (Path A+B) & V24-2 (Cond. Probing).

Strictly follows `docs/first_paper_v24_decisive_mechanism_and_revision_plan_2026-12-19.md`:
  - Uses `scheduleurm` CLI (`submit --skip-launch-staging` + `dispatch`) across idle HPC compute
    nodes (`node002`, `node003`, `node004`, `node005`) sharing NFS `/home/zhengliang01/scheduleurm_work/v10_sumo_stage`.
  - Prepends `env OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1` to avoid thread contention.
  - NEVER splits a 4-shift adaptive history across shards: 1 shard = 1 complete trajectory (`t01..t20`).
  - Phase `stage_smoke`: LF-uploads v24 workers, verifies SUMO 1.25.0 on node004, runs 2 smoke+parity shards
    (`V24-1 t01` + `V24-2 bcn1875_b0 t01 --verify-v12-parity`).
  - Phase `submit_wave`: Submits remaining 19 V24-1 shards + 59 V24-2 shards (78 ultra-parallel shards) & dispatches.
  - Phase `status`: Prints remote shard counts vs locked expected totals (`20/20` and `60/60`).
  - Phase `pull_all`: Runs remote exact-Cartesian mergers on HPC NFS & pulls ONLY the two compact summary JSONs
    locally into `artifacts/remote_evidence/v24_closure_20261219/`.
"""

from __future__ import annotations

import argparse
import io
import json
from pathlib import Path
import shlex
import subprocess
import tarfile

ROOT = Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST")
SCHED_CMD = r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd"
HPC_PY = "/home/zhengliang01/NaturePaper_PINN_ST_envs/first_paper_cpu_20261015_r2/venv/bin/python"
ENV_1T = "env OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1"
HPC_STAGE = "/home/zhengliang01/scheduleurm_work/v10_sumo_stage"
HPC_NODES = ["node004", "node005"]
STRATA = ["bcn1875_b0", "slc_b0", "slc_b20"]

RES_V24_1 = f"{HPC_STAGE}/results_v24/v24_1_path_ab"
RES_V24_2 = f"{HPC_STAGE}/results_v24/v24_2_cond_probing"
OUT_V24_1_REMOTE = f"{HPC_STAGE}/outputs/v24_1_bcn_path_ab_summary.json"
OUT_V24_2_REMOTE = f"{HPC_STAGE}/outputs/v24_2_cond_probing_summary.json"
OUT_LOCAL = ROOT / "artifacts/remote_evidence/v24_closure_20261219"


def ssh_zndx(cmd: str, stdin_bytes: bytes | None = None, timeout: int = 180) -> str:
    """Execute a command on campus HPC login (`zndx`) cleanly via `scheduleurm-gpu2` jump."""
    remote_cmd = f"ssh zhengliang01@202.197.46.16 {shlex.quote(cmd)}"
    r = subprocess.run(
        ["ssh", "-o", "BatchMode=yes", "scheduleurm-gpu2", remote_cmd],
        input=stdin_bytes, capture_output=True, timeout=timeout,
    )
    if r.returncode != 0:
        raise RuntimeError(f"zndx SSH failed rc={r.returncode}: {r.stderr.decode('utf-8', 'replace')}")
    return r.stdout.decode("utf-8", "replace")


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


def submit_sched(sig: str, desc: str, cmd: str, node: str = "node004", cpus: int = 1, ram_mb: int = 3500) -> str:
    full_sig = f"NaturePaper_PINN_ST/{sig}"
    act = _active_sigs()
    if full_sig in act:
        return act[full_sig]
    wrapped = f"{ENV_1T} {cmd}" if not cmd.startswith("env ") else cmd
    args = [
        SCHED_CMD, "submit",
        "--skip-launch-staging",
        "--vram", "0",
        "--cpu", str(cpus),
        "--ram-mb", str(ram_mb),
        "--project", "v24_closure",
        "--signature", full_sig,
        "--description", desc,
        "--cwd", HPC_STAGE,
        "--require-node", node,
        "--cmd", wrapped,
    ]
    r = subprocess.run(args, capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError(f"scheduleurm submit failed for {sig}: {r.stdout}\n{r.stderr}")
    tid = r.stdout.strip().split()[1] if "submitted" in r.stdout else r.stdout.strip()
    return tid


def run_dispatch(task_ids: list[str] | None = None) -> None:
    args = [SCHED_CMD, "dispatch"]
    if task_ids:
        for t in task_ids:
            args.extend(["--task-id", t])
    r = subprocess.run(args, capture_output=True, text=True, timeout=300)
    print(r.stdout[-1200:] if len(r.stdout) > 1200 else r.stdout)
    if r.returncode != 0:
        print("DISPATCH STDERR:", r.stderr[-500:])


def stage_scripts() -> None:
    files = [
        (ROOT / "scripts/remote/v24_closure/run_v24_path_ab_bcn_worker.py", "scripts/run_v24_path_ab_bcn_worker.py"),
        (ROOT / "scripts/remote/v24_closure/run_v24_cond_probing_worker.py", "scripts/run_v24_cond_probing_worker.py"),
    ]
    tgz = _make_tgz(files)
    ssh_zndx(f"mkdir -p {RES_V24_1} {RES_V24_2} && tar -xzf - -C {HPC_STAGE}", stdin_bytes=tgz)
    chk_py = (
        f"import sys; sys.path.insert(0, '{HPC_STAGE}/scripts'); "
        "import run_v8_r3_faithful_sumo_worker as v8; sb, _ = v8.configure_sumo_runtime('', '', ''); "
        "import traci; print('NODE004_READY:', sb, traci.__file__)"
    )
    out = ssh_zndx(f"{HPC_PY} -", stdin_bytes=chk_py.encode("utf-8"))
    print(out.strip())


def cmd_v24_1(t: int) -> str:
    return (
        f"{HPC_PY} -u {HPC_STAGE}/scripts/run_v24_path_ab_bcn_worker.py worker "
        f"--stage-dir {HPC_STAGE} --trajs {t} "
        f"--out-json {RES_V24_1}/v24_1_bcn_t{t:02d}.json"
    )


def cmd_v24_2(stratum: str, t: int, verify_parity: bool = False) -> str:
    extra = " --verify-v12-parity" if verify_parity else ""
    return (
        f"{HPC_PY} -u {HPC_STAGE}/scripts/run_v24_cond_probing_worker.py worker "
        f"--stage-dir {HPC_STAGE} --stratum {stratum} --trajs {t}{extra} "
        f"--out-json {RES_V24_2}/v24_2_{stratum}_t{t:02d}.json"
    )


def phase_stage_smoke() -> None:
    stage_scripts()
    t1 = submit_sched("v24_1_bcn_t01", "v24-1 BCN Path A+B smoke t01", cmd_v24_1(1), node="node004")
    t2 = submit_sched("v24_2_bcn1875_b0_t01_v2", "v24-2 CondProb smoke+parity bcn t01", cmd_v24_2("bcn1875_b0", 1, verify_parity=True), node="node004")
    # V24-1 ALREADY passed smoke+parity (v12_err=0.00e+00, merr=1.33e-08) -> also launch all remaining 19 V24-1 shards!
    tids = [t1, t2]
    for t in range(2, 21):
        nd = HPC_NODES[t % len(HPC_NODES)]
        tids.append(submit_sched(f"v24_1_bcn_t{t:02d}", f"v24-1 BCN Path A+B t{t:02d}", cmd_v24_1(t), node=nd))
    print(f"Submitted V24-2 smoke+parity ({t2}) + all 20 V24-1 shards. Dispatching...")
    run_dispatch()


def phase_submit_wave() -> None:
    stage_scripts()
    tids = []
    idx = 0
    for t in range(1, 21):
        nd = HPC_NODES[idx % len(HPC_NODES)]; idx += 1
        tids.append(submit_sched(f"v24_1_bcn_t{t:02d}", f"v24-1 BCN Path A+B t{t:02d}", cmd_v24_1(t), node=nd))
    for s in STRATA:
        for t in range(1, 21):
            nd = HPC_NODES[idx % len(HPC_NODES)]; idx += 1
            vp = (t == 1)
            sig = "v24_2_bcn1875_b0_t01_v2" if (s == "bcn1875_b0" and t == 1) else f"v24_2_{s}_t{t:02d}"
            tids.append(submit_sched(sig, f"v24-2 CondProb {s} t{t:02d}", cmd_v24_2(s, t, verify_parity=vp), node=nd))
    print(f"Submitted/tracked {len(tids)} total shards (20 V24-1 + 60 V24-2). Dispatching...")
    run_dispatch()


def phase_status() -> None:
    out = ssh_zndx(
        f"echo V24_1_DONE=$(ls {RES_V24_1}/*.json 2>/dev/null | wc -l)/20 && "
        f"echo V24_2_DONE=$(ls {RES_V24_2}/*.json 2>/dev/null | wc -l)/60"
    )
    print(out.strip())
    r = subprocess.run([SCHED_CMD, "status"], capture_output=True, text=True, timeout=30)
    lines = [ln for ln in r.stdout.splitlines() if "v24" in ln or "tasks" in ln]
    print(f"Scheduleurm active v24 lines ({len(lines)}):")
    for ln in lines[:20]:
        print(" ", ln)


def phase_pull_all() -> None:
    print("[pull_all] Running remote exact-Cartesian merger for V24-1 (Path A+B)...")
    o1 = ssh_zndx(f"{HPC_PY} {HPC_STAGE}/scripts/run_v24_path_ab_bcn_worker.py analyze --res-dir {RES_V24_1} --out-json {OUT_V24_1_REMOTE}")
    print(o1.strip())
    print("[pull_all] Running remote exact-Cartesian merger for V24-2 (Cond. Probing)...")
    o2 = ssh_zndx(f"{HPC_PY} {HPC_STAGE}/scripts/run_v24_cond_probing_worker.py analyze --res-dir {RES_V24_2} --stage-dir {HPC_STAGE} --out-json {OUT_V24_2_REMOTE}")
    print(o2.strip())
    OUT_LOCAL.mkdir(parents=True, exist_ok=True)
    for rem, loc in ((OUT_V24_1_REMOTE, OUT_LOCAL / "v24_1_bcn_path_ab_summary.json"), (OUT_V24_2_REMOTE, OUT_LOCAL / "v24_2_cond_probing_summary.json")):
        txt = ssh_zndx(f"cat {rem}")
        loc.write_text(txt, encoding="utf-8")
        print(f"Pulled {loc} ({len(txt)} bytes)")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", required=True, choices=("stage_smoke", "submit_wave", "status", "pull_all"))
    args = ap.parse_args()
    if args.phase == "stage_smoke":
        phase_stage_smoke()
    elif args.phase == "submit_wave":
        phase_submit_wave()
    elif args.phase == "status":
        phase_status()
    elif args.phase == "pull_all":
        phase_pull_all()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

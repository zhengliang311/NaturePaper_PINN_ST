#!/usr/bin/env python3
"""v25.0 Ultra-Parallel Scheduleurm Launcher for Experiments V25-1 & V25-2.

Pre-registered in `docs/first_paper_v25_pre_registered_protocol_and_revision_plan_2026-12-19.md`:
  - Records SHA-256 cryptographic pre-dispatch freeze manifest strictly BEFORE submitting any job.
  - Uses `scheduleurm` CLI (`submit --skip-launch-staging` + `dispatch`) across idle HPC compute
    nodes (`node004`, `node005`, 192 total idle cores) sharing NFS `/home/zhengliang01/scheduleurm_work/v10_sumo_stage`.
  - Prepends `env OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1`.
  - 1 shard = 1 complete 4-shift independent adaptive history (`60` shards for V25-1 + `40` shards for V25-2).
  - Remote exact-Cartesian merge on HPC NFS; pulls ONLY compact JSON summaries locally.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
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

V25_1_STRATA = ["bcn1875_b0", "slc_b0", "slc_b20"]
V25_2_STRATA = ["bcn1875_b0_oos", "bcn1875_b20_oos"]

RES_V25_1 = f"{HPC_STAGE}/results_v25/v25_1_armB_true_cont"
RES_V25_2 = f"{HPC_STAGE}/results_v25/v25_2_oos_transfer"
OUT_V25_1_REMOTE = f"{HPC_STAGE}/outputs/v25_1_armB_and_true_cont_summary.json"
OUT_V25_2_REMOTE = f"{HPC_STAGE}/outputs/v25_2_oos_transfer_and_sensor_summary.json"
OUT_LOCAL = ROOT / "artifacts/remote_evidence/v25_closure_20261219"
FREEZE_PATH = OUT_LOCAL / "manifests/pre_dispatch_protocol_freeze.json"

FROZEN_FILES = [
    ROOT / "docs/first_paper_v25_pre_registered_protocol_and_revision_plan_2026-12-19.md",
    ROOT / "scripts/remote/v25_closure/run_v25_1_armB_and_true_cont_worker.py",
    ROOT / "scripts/remote/v25_closure/run_v25_2_oos_transfer_and_sensor_worker.py",
]


def _sha256_lf(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def ensure_pre_dispatch_freeze() -> None:
    if FREEZE_PATH.exists():
        # Verify frozen files still match pre-dispatch hashes!
        old = json.loads(FREEZE_PATH.read_text(encoding="utf-8"))
        for rel, expected in old["files_sha256_lf"].items():
            actual = _sha256_lf(ROOT / rel)
            if actual != expected:
                raise RuntimeError(f"PRE-DISPATCH FREEZE VIOLATION: {rel} changed after freeze ({actual[:12]} != {expected[:12]})")
        print(f"Pre-dispatch freeze verified intact ({FREEZE_PATH.name}, frozen_utc={old['frozen_utc']})")
        return
    FREEZE_PATH.parent.mkdir(parents=True, exist_ok=True)
    rec = {
        "stage": "v25_pre_dispatch_protocol_freeze",
        "base_git_commit": "c5e4ebb",
        "frozen_utc": datetime.now(timezone.utc).isoformat(),
        "files_sha256_lf": {str(p.relative_to(ROOT)).replace("\\", "/"): _sha256_lf(p) for p in FROZEN_FILES},
        "locked_v25_1_shards": 60,
        "locked_v25_2_shards": 40,
        "oos_traj_ids": [21, 40],
        "oos_seed_offsets": {"bcn1875_b0_oos": 97100, "bcn1875_b20_oos": 97600},
        "sensor_params": {"lag_s": 5, "fn": 0.10, "fp": 0.02},
    }
    FREEZE_PATH.write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE pre-dispatch freeze manifest: {FREEZE_PATH} ({rec['frozen_utc']})")


def ssh_zndx(cmd: str, stdin_bytes: bytes | None = None, timeout: int = 60) -> str:
    import time
    remote_cmd = f"ssh -o BatchMode=yes -o ConnectTimeout=15 -o ServerAliveInterval=5 -o ServerAliveCountMax=2 zhengliang01@202.197.46.16 {shlex.quote(cmd)}"
    last_err = ""
    jumps = ("scheduleurm-gpu2", "scheduleurm-gpu1", "scheduleurm-gpu2")
    for attempt, jmp in enumerate(jumps):
        try:
            r = subprocess.run(
                ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=2", jmp, remote_cmd],
                input=stdin_bytes, capture_output=True, timeout=timeout,
            )
            if r.returncode == 0:
                return r.stdout.decode("utf-8", "replace")
            last_err = f"{jmp} rc={r.returncode}: {r.stderr.decode('utf-8', 'replace')[:400]}"
        except subprocess.TimeoutExpired:
            last_err = f"{jmp} timed out after {timeout}s"
        time.sleep(2.0 * (attempt + 1))
    raise RuntimeError(f"zndx SSH failed after retries: {last_err}")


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


def submit_sched(sig: str, desc: str, cmd: str, node: str = "node004", cpus: int = 1, ram_mb: int = 1500) -> str:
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
        "--project", "v25_closure",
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
    r = subprocess.run(args, capture_output=True, text=True, timeout=360)
    print(r.stdout[-1500:] if len(r.stdout) > 1500 else r.stdout)
    if r.returncode != 0:
        print("DISPATCH STDERR:", r.stderr[-500:])


def stage_scripts() -> None:
    ensure_pre_dispatch_freeze()
    files = [
        (ROOT / "scripts/remote/v25_closure/run_v25_1_armB_and_true_cont_worker.py", "scripts/run_v25_1_armB_and_true_cont_worker.py"),
        (ROOT / "scripts/remote/v25_closure/run_v25_2_oos_transfer_and_sensor_worker.py", "scripts/run_v25_2_oos_transfer_and_sensor_worker.py"),
    ]
    tgz = _make_tgz(files)
    ssh_zndx(f"mkdir -p {RES_V25_1} {RES_V25_2} && tar -xzf - -C {HPC_STAGE}", stdin_bytes=tgz)
    chk_py = (
        f"import sys; sys.path.insert(0, '{HPC_STAGE}/scripts'); "
        "import run_v25_1_armB_and_true_cont_worker as w1, run_v25_2_oos_transfer_and_sensor_worker as w2; "
        "print('V25_STAGE_READY:', w1.configure_sumo_bin(), list(w2.OOS_STRATA.keys()))"
    )
    out = ssh_zndx(f"{HPC_PY} -", stdin_bytes=chk_py.encode("utf-8"))
    print(out.strip())


def cmd_v25_1(stratum: str, t: int, verify_censored: bool = False) -> str:
    extra = " --verify-censored-parity" if verify_censored else ""
    return (
        f"{HPC_PY} -u {HPC_STAGE}/scripts/run_v25_1_armB_and_true_cont_worker.py worker "
        f"--stage-dir {HPC_STAGE} --stratum {stratum} --trajs {t}{extra} "
        f"--out-json {RES_V25_1}/v25_1_{stratum}_t{t:02d}.json"
    )


def cmd_v25_2(stratum: str, t: int) -> str:
    return (
        f"{HPC_PY} -u {HPC_STAGE}/scripts/run_v25_2_oos_transfer_and_sensor_worker.py worker "
        f"--stage-dir {HPC_STAGE} --stratum {stratum} --trajs {t} "
        f"--out-json {RES_V25_2}/v25_2_{stratum}_t{t:02d}.json"
    )


def phase_stage_smoke() -> None:
    stage_scripts()
    t1 = submit_sched("v25_1_bcn1875_b0_t01", "v25-1 ArmB+TrueCont smoke+parity bcn t01", cmd_v25_1("bcn1875_b0", 1, verify_censored=True), node="node004")
    t2 = submit_sched("v25_2_bcn1875_b0_oos_t21", "v25-2 OOS+SensorNoise smoke bcn_b0_oos t21", cmd_v25_2("bcn1875_b0_oos", 21), node="node004")
    t3 = submit_sched("v25_2_bcn1875_b20_oos_t21", "v25-2 OOS bypass20 smoke bcn_b20_oos t21", cmd_v25_2("bcn1875_b20_oos", 21), node="node005")
    print(f"Submitted 3 smoke+parity shards: {t1}, {t2}, {t3}. Dispatching...")
    run_dispatch([t1, t2, t3])


def phase_submit_wave() -> None:
    stage_scripts()
    tids = []
    idx = 0
    for s in V25_1_STRATA:
        for t in range(1, 21):
            nd = HPC_NODES[idx % len(HPC_NODES)]; idx += 1
            vc = (t == 1)
            tids.append(submit_sched(f"v25_1_{s}_t{t:02d}", f"v25-1 ArmB+TrueCont {s} t{t:02d}", cmd_v25_1(s, t, verify_censored=vc), node=nd))
    for s in V25_2_STRATA:
        for t in range(21, 41):
            nd = HPC_NODES[idx % len(HPC_NODES)]; idx += 1
            tids.append(submit_sched(f"v25_2_{s}_t{t:02d}", f"v25-2 OOS {s} t{t:02d}", cmd_v25_2(s, t), node=nd))
    print(f"Submitted/tracked {len(tids)} total ultra-parallel shards (60 V25-1 + 40 V25-2 across {HPC_NODES}). Dispatching...")
    run_dispatch()


def phase_status() -> None:
    out = ssh_zndx(
        f"echo V25_1_DONE=$(ls {RES_V25_1}/*.json 2>/dev/null | wc -l)/60 && "
        f"echo V25_2_DONE=$(ls {RES_V25_2}/*.json 2>/dev/null | wc -l)/40"
    )
    print(out.strip())
    qp = Path(r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\queue.json")
    if qp.exists():
        from collections import Counter
        raw = json.loads(qp.read_text(encoding="utf-8"))
        tasks = raw if isinstance(raw, list) else raw.get("tasks", [])
        v25 = [t for t in tasks if "v25" in str(t.get("project", "")) or "v25" in str(t.get("signature", ""))]
        print("Queue v25 status counts:", dict(Counter(str(t.get("status")) for t in v25)))
        for t in v25[:15]:
            print(f"  {t.get('id')} {t.get('status'):10s} {str(t.get('node') or t.get('require_node')):8s} rc={t.get('exit_code')} {t.get('signature')}")


def phase_pull_all() -> None:
    print("[pull_all] Running remote exact-Cartesian merger for V25-1 (60/60 histories)...")
    o1 = ssh_zndx(f"{HPC_PY} {HPC_STAGE}/scripts/run_v25_1_armB_and_true_cont_worker.py analyze --res-dir {RES_V25_1} --stage-dir {HPC_STAGE} --out-json {OUT_V25_1_REMOTE}")
    print(o1.strip())
    print("[pull_all] Running remote exact-Cartesian merger for V25-2 (40/40 unseen OOS histories)...")
    o2 = ssh_zndx(f"{HPC_PY} {HPC_STAGE}/scripts/run_v25_2_oos_transfer_and_sensor_worker.py analyze --res-dir {RES_V25_2} --out-json {OUT_V25_2_REMOTE}")
    print(o2.strip())
    OUT_LOCAL.mkdir(parents=True, exist_ok=True)
    for rem, loc in ((OUT_V25_1_REMOTE, OUT_LOCAL / "v25_1_armB_and_true_cont_summary.json"), (OUT_V25_2_REMOTE, OUT_LOCAL / "v25_2_oos_transfer_and_sensor_summary.json")):
        txt = ssh_zndx(f"cat {rem}")
        loc.write_text(txt, encoding="utf-8")
        print(f"Pulled {loc} ({len(txt)} bytes)")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", required=True, choices=("freeze", "stage_smoke", "submit_wave", "status", "pull_all"))
    args = ap.parse_args()
    if args.phase == "freeze":
        ensure_pre_dispatch_freeze()
    elif args.phase == "stage_smoke":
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

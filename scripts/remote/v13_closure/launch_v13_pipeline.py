#!/usr/bin/env python3
"""v13.0 Single-Entry Ultra-Parallel Scheduleurm Launcher (strict matching read/write paths).

Phases:
  --phase stage_and_c0 : Upload LF-normalized v13 scripts to HPC shared NFS + dispatch
                         V13-B (1 job, zero-new-SUMO readout of existing v10/v12 shards) +
                         V13-C0 (1 job, 9-fork exact pathwise restoration fidelity pre-gate).
  --phase check_c0     : Pull V13-B & V13-C0 compact JSONs and verify C0 hard gate passed.
  --phase wave_c1_c2   : Dispatch 132 ultra-parallel shards across free HPC nodes (ONLY after
                         V13-C0 gate_passed == True!):
                           * 12 shards V13-C1-lane (3 cities x 200 baseline, 50/shard)
                           * 60 shards V13-C1-hom  (3 strata x 20 traj, all 16 events x 3 arms)
                           * 60 shards V13-C2-tel  (3 strata x 20 traj, exact 5,400-s Shapley/tel)
  --phase status       : Verify HPC shard counts vs locked expected totals (12 / 60 / 60).
  --phase pull_all     : Run exact-Cartesian remote mergers on HPC & pull compact JSONs locally.
  --dry-run            : Print canonical read/write paths with zero SSH/submission (test_v13!).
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

OUT_LOCAL = ROOT / "artifacts/remote_evidence/v13_closure_20261208"
MANIFEST_DIR = OUT_LOCAL / "manifests"

CITIES_LANE = ["slc_700e_sb_osm", "barcelona_imd_1875", "paris_bsg_osm"]
ELIGIBLE_STRATA = ["slc_b0", "slc_b20", "bcn1875_b0"]


def resolve_dirs(run_tag: str = "v13_r1") -> dict[str, str]:
    base = f"{HPC_STAGE}/results_v13/{run_tag}"
    return {
        "run_tag": run_tag,
        "base_dir": base,
        "lane_dir": f"{base}/c1_lane",
        "hom_dir": f"{base}/c1_hom",
        "tel_dir": f"{base}/c2_tel",
        "b_out": f"{HPC_STAGE}/outputs/v13_b_existing_c1_and_stats_audit.json",
        "c0_out": f"{HPC_STAGE}/outputs/v13_c0_restoration_fidelity_gate.json",
        "lane_out": f"{HPC_STAGE}/outputs/v13_c1_lane_endpoint_sensitivity.json",
        "hom_out": f"{HPC_STAGE}/outputs/v13_c1_homogeneous_all_event_targets.json",
        "tel_out": f"{HPC_STAGE}/outputs/v13_c2_exact_telescoping_hybrid_decomposition.json",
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
    data = ssh_hpc(f"cat '{remote_path}'", timeout=180).encode("utf-8")
    local_path.parent.mkdir(parents=True, exist_ok=True)
    local_path.write_bytes(data)
    return len(data)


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
            if s.startswith("NaturePaper_PINN_ST/v13_"):
                out[s] = str(t.get("id", ""))
    return out


def submit_sched(sig: str, desc: str, cmd: str, cpus: int, ram_mb: int, allow_dup: bool = False) -> str:
    full_sig = f"NaturePaper_PINN_ST/{sig}"
    if not allow_dup:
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
        "--project", "v13_closure",
        "--signature", full_sig,
        "--description", desc,
        "--cwd", HPC_STAGE,
        "--cmd", f"{ENV_1T} {cmd}" if not cmd.startswith("env ") else cmd,
    ]
    if allow_dup:
        args.append("--allow-duplicate")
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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", required=True, choices=["stage_and_c0", "check_c0", "wave_c1_c2", "status", "pull_all"])
    ap.add_argument("--run-tag", default="v13_r1")
    ap.add_argument("--subset", default="all", choices=["all", "lane", "hom", "tel"])
    ap.add_argument("--no-dispatch", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    dirs = resolve_dirs(args.run_tag)
    if args.dry_run:
        print(json.dumps({
            "phase": args.phase,
            "expected_shards": {"c1_lane": 12, "c1_hom": 60, "c2_tel": 60, "total_wave": 132},
            "write_dirs_equal_read_dirs": True,
            **dirs,
        }, indent=2))
        return 0

    if args.phase == "stage_and_c0":
        files = [
            (ROOT / "scripts/remote/v13_closure/run_v13_b_existing_c1_audit.py", "scripts/run_v13_b_existing_c1_audit.py"),
            (ROOT / "scripts/remote/v13_closure/run_v13_c_exact_causal_worker.py", "scripts/run_v13_c_exact_causal_worker.py"),
        ]
        tgz = _make_tgz(files)
        ssh_hpc(
            f"mkdir -p {dirs['lane_dir']} {dirs['hom_dir']} {dirs['tel_dir']} {HPC_STAGE}/outputs && "
            f"tar -xzf - -C {HPC_STAGE} && "
            f"{HPC_PY} -m py_compile {HPC_STAGE}/scripts/run_v13_b_existing_c1_audit.py {HPC_STAGE}/scripts/run_v13_c_exact_causal_worker.py && "
            f"echo STAGED_V13_OK",
            stdin_bytes=tgz,
        )
        print("Uploaded & py_compiled v13 scripts to HPC shared NFS.")
        tid_b = submit_sched(
            f"v13_b_existing_audit_{args.run_tag}",
            "Paper1 v13.0 V13-B zero-SUMO audit (unrounded P, SLC20 shift, n=20 movement equity, action inventory)",
            f"{HPC_PY} {HPC_STAGE}/scripts/run_v13_b_existing_c1_audit.py --stage-dir {HPC_STAGE} --out-json {dirs['b_out']}",
            cpus=2, ram_mb=4096,
        )
        tid_c0 = submit_sched(
            f"v13_c0_fidelity_gate_{args.run_tag}",
            "Paper1 v13.0 V13-C0 9-fork restoration fidelity pre-gate (v12_def vs rng_prec8 vs prefix_t0)",
            f"{HPC_PY} {HPC_STAGE}/scripts/run_v13_c_exact_causal_worker.py --mode c0_fidelity --stage-dir {HPC_STAGE} --out-json {dirs['c0_out']}",
            cpus=2, ram_mb=4096,
        )
        print(f"Submitted V13-B={tid_b} | V13-C0={tid_c0}")
        return 0

    if args.phase == "check_c0":
        nb = pull_file_hpc(dirs["b_out"], OUT_LOCAL / "v13_b_existing_c1_and_stats_audit.json")
        nc = pull_file_hpc(dirs["c0_out"], OUT_LOCAL / "v13_c0_restoration_fidelity_gate.json")
        c0 = json.loads((OUT_LOCAL / "v13_c0_restoration_fidelity_gate.json").read_text(encoding="utf-8"))
        print(f"Pulled V13-B ({nb} B) & V13-C0 ({nc} B)")
        print(f"V13-C0 gate_passed={c0['gate_passed']} | selected_method={c0['selected_method']} | SUMO={c0['sumo_version']}")
        for k, v in c0["summary"].items():
            print(f"  {k:24s}: pass={v['n_exact_pass']}/{v['n_forks']} flips={v['n_y_conn_flips']} max_occ_diff={v['max_occ_win_diff_vehh']} max_pos={v['max_pos_diff_at_fork_m']}")
        return 0 if c0["gate_passed"] else 2

    if args.phase == "wave_c1_c2":
        c0_p = OUT_LOCAL / "v13_c0_restoration_fidelity_gate.json"
        if not c0_p.exists():
            raise SystemExit("ERROR: Pull and verify V13-C0 pre-gate first (`--phase check_c0`).")
        c0 = json.loads(c0_p.read_text(encoding="utf-8"))
        if not c0.get("gate_passed"):
            raise SystemExit(f"ERROR: V13-C0 gate FAILED (selected={c0.get('selected_method')}); aborting bulk launch!")

        submitted = []
        if args.subset in ("all", "lane"):
            for ct in CITIES_LANE:
                tag = ct.split("_")[0]
                for s0 in (1, 51, 101, 151):
                    s1 = s0 + 49
                    out_p = f"{dirs['lane_dir']}/v13_lane_{tag}_{s0:03d}_{s1:03d}.json"
                    tid = submit_sched(
                        f"v13_c1_lane_{tag}_{s0:03d}_{s1:03d}",
                        f"Paper1 v13.0 C1-lane {tag} {s0}..{s1} (50 baseline runs)",
                        f"{HPC_PY} {HPC_STAGE}/scripts/run_v13_c_exact_causal_worker.py --mode c1_lane_endpoint --stage-dir {HPC_STAGE} --city-tag {ct} --start-id {s0} --end-id {s1} --out-json {out_p}",
                        cpus=2, ram_mb=3072,
                    )
                    submitted.append(tid)
        if args.subset in ("all", "hom"):
            for st in ELIGIBLE_STRATA:
                for tr in range(1, 21):
                    out_p = f"{dirs['hom_dir']}/v13_hom_{st}_t{tr:02d}.json"
                    tid = submit_sched(
                        f"v13_c1_hom_{st}_t{tr:02d}",
                        f"Paper1 v13.0 C1-hom {st} traj {tr:02d} (3 arms x 16 events unmixed pi0 & pi_cont)",
                        f"{HPC_PY} {HPC_STAGE}/scripts/run_v13_c_exact_causal_worker.py --mode c1_homogeneous_targets --stage-dir {HPC_STAGE} --stratum {st} --traj-id {tr} --out-json {out_p}",
                        cpus=2, ram_mb=3072,
                    )
                    submitted.append(tid)
        if args.subset in ("all", "tel"):
            for st in ELIGIBLE_STRATA:
                for tr in range(1, 21):
                    out_p = f"{dirs['tel_dir']}/v13_tel_{st}_t{tr:02d}.json"
                    tid = submit_sched(
                        f"v13_c2_tel_{st}_t{tr:02d}",
                        f"Paper1 v13.0 C2-tel {st} traj {tr:02d} (exact 5400-s Shapley/telescoping)",
                        f"{HPC_PY} {HPC_STAGE}/scripts/run_v13_c_exact_causal_worker.py --mode c2_telescoping_decomp --stage-dir {HPC_STAGE} --stratum {st} --traj-id {tr} --out-json {out_p}",
                        cpus=2, ram_mb=3072,
                    )
                    submitted.append(tid)
        print(f"Wave C1/C2 subset={args.subset}: submitted/existing {len(submitted)} tasks ({submitted[0]}..{submitted[-1]})")
        return 0

    if args.phase == "status":
        cmd = (
            f"echo lane=$(ls {dirs['lane_dir']}/*.json 2>/dev/null | wc -l)/12; "
            f"echo hom=$(ls {dirs['hom_dir']}/*.json 2>/dev/null | wc -l)/60; "
            f"echo tel=$(ls {dirs['tel_dir']}/*.json 2>/dev/null | wc -l)/60"
        )
        print(ssh_hpc(cmd).strip())
        return 0

    if args.phase == "pull_all":
        merge_cmd = (
            f"{HPC_PY} {HPC_STAGE}/scripts/run_v13_c_exact_causal_worker.py --mode analyze_lane --stage-dir {HPC_STAGE} --res-dir {dirs['lane_dir']} --out-json {dirs['lane_out']} && "
            f"{HPC_PY} {HPC_STAGE}/scripts/run_v13_c_exact_causal_worker.py --mode analyze_hom --stage-dir {HPC_STAGE} --res-dir {dirs['hom_dir']} --out-json {dirs['hom_out']} && "
            f"{HPC_PY} {HPC_STAGE}/scripts/run_v13_c_exact_causal_worker.py --mode analyze_tel --stage-dir {HPC_STAGE} --res-dir {dirs['tel_dir']} --out-json {dirs['tel_out']}"
        )
        print(ssh_hpc(merge_cmd, timeout=240).strip())
        for rkey, lname in (
            ("b_out", "v13_b_existing_c1_and_stats_audit.json"),
            ("c0_out", "v13_c0_restoration_fidelity_gate.json"),
            ("lane_out", "v13_c1_lane_endpoint_sensitivity.json"),
            ("hom_out", "v13_c1_homogeneous_all_event_targets.json"),
            ("tel_out", "v13_c2_exact_telescoping_hybrid_decomposition.json"),
        ):
            nb = pull_file_hpc(dirs[rkey], OUT_LOCAL / lname)
            print(f"Pulled {lname}: {nb:,} B")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

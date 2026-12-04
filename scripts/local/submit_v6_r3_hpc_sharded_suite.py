"""Ultra-Parallel Sharded Scheduleurm Orchestrator for Stage R3 (3,120 Strictly Fair SUMO Simulations)
across HPC compute nodes node001..node007 (~500 free CPU cores!).

Phases:
  --phase wave1_a_and_c : 10 shards of Suite A (700 runs, L_up in {120,180,250,350,480}m, N=20 unseen seeds 401..420)
                          + 2 shards of Suite C (480 runs, disjoint DEV calibration seeds 201..205 -> 24-eval convergence traces)
  --phase wave2_b       : First merges Suite C DEV winners into `calib/frozen_dev_params.json`, then dispatches
                          39 shards of Suite B (1,940 real-OSM runs: N=30 main, N=20 B1/B2 diversion, N=20 9-pt tau_blind
                          for SA_WH + Upstream_FixedHold + CA_MP_Gregoire, and N=20 equal-action-space directional appendix)
  --phase wave3_merge   : Runs strict remote aggregator & conservation/completeness verifier on HPC, producing compact
                          `v6_r3_fair_sumo_master_summary.json` + `v6_r3_spatial_maps.json`.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import subprocess

ROOT = pathlib.Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST")
STAGE = "/home/zhengliang01/scheduleurm_work/v6_sumo_stage"
HPC_NODES = ["node001", "node002", "node003", "node004", "node005", "node006"]

PY_PREFIX = (
    "PY=/home/zhengliang01/NaturePaper_PINN_ST_envs/first_paper_cpu_20261015_r2/venv/bin/python; "
    'test -x "$PY" || PY=/home/zhengliang01/scheduleurm_work/paperb_env/bin/python3; '
)


def make_spec(sig: str, desc: str, worker_args: str, cpu: int = 12, ram_mb: int = 12288) -> dict:
    cmd = (
        f"{PY_PREFIX}"
        f"OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 "
        f'"$PY" -B {STAGE}/scripts/run_v6_r3_fair_sumo_worker.py {worker_args}'
    )
    return {
        "description": desc,
        "cmd": cmd,
        "cwd": "/home/zhengliang01/scheduleurm_work",
        "signature": sig,
        "allowed_nodes": HPC_NODES,
        "skip_launch_staging": True,
        "vram": 0, "cpu": cpu, "ram_mb": ram_mb, "max_auto_retry": 0, "priority": "high",
        "allow_cpu_training": True,
        "cpu_training_justification": "Ultra-parallel sharded microscopic SUMO traffic simulation for Stage R3 (CPU-only)",
    }


def submit_specs(specs: list[dict], jsonl_name: str) -> int:
    out_dir = ROOT / "artifacts/local_data/v6_jobs"
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / jsonl_name
    p.write_text("\n".join(json.dumps(s) for s in specs) + "\n", encoding="utf-8", newline="\n")
    res = subprocess.run(
        [r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd", "submit-jsonl", "--file", str(p), "--trusted", "--json"],
        capture_output=True, text=True,
    )
    print(f"SUBMITTED {len(specs)} tasks ({jsonl_name}) RC={res.returncode}")
    print(res.stdout[:1200])
    if res.stderr:
        print("STDERR:", res.stderr[:600])
    return res.returncode


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", required=True, choices=["wave1_a_and_c", "wave2_b", "wave3_merge"])
    args = ap.parse_args()

    specs: list[dict] = []

    if args.phase == "wave1_a_and_c":
        # Suite C: Disjoint DEV calibration (seeds 201..205, 24 evals x 2 methods per city = 240 runs/shard)
        for ck in ("slc_700e_sb_osm", "paris_bsg_osm"):
            specs.append(make_spec(
                sig=f"v6_r3_suite_c_calib_{ck}",
                desc=f"v6 R3 Suite C disjoint DEV calibration (24 evals x 2 methods) {ck}",
                worker_args=(
                    f"--mode suite_c_calib --city {ck} --seeds 201..205 "
                    f"--net-dir {STAGE}/nets --work-dir {STAGE}/work "
                    f"--out-json {STAGE}/calib/calib_{ck}.json --workers 10"
                ),
                cpu=10, ram_mb=12288,
            ))
        # Suite A: Single-network single-variable L_up causal sweep (5 L_up x 2 seed halves = 10 shards, 70 runs/shard)
        for L_up in (120, 180, 250, 350, 480):
            for tag, s_rng in (("s1", "401..410"), ("s2", "411..420")):
                specs.append(make_spec(
                    sig=f"v6_r3_suite_a_L{L_up}_{tag}",
                    desc=f"v6 R3 Suite A single-network causal L_up={L_up}m seeds {s_rng} (70 runs)",
                    worker_args=(
                        f"--mode suite_a --L-up {L_up} --seeds {s_rng} "
                        f"--net-dir {STAGE}/nets --work-dir {STAGE}/work/a_L{L_up}_{tag} "
                        f"--out-json {STAGE}/results/suite_a_L{L_up}_{tag}.json --workers 12"
                    ),
                    cpu=12, ram_mb=12288,
                ))
        return submit_specs(specs, "v6_r3_wave1_a_and_c.jsonl")

    if args.phase == "wave2_b":
        # Suite B uses FROZEN DEV params produced by Suite C!
        # First combine calib_slc_700e_sb_osm.json + calib_paris_bsg_osm.json into calib/frozen_dev_params.json
        # inside each shard's preamble (idempotent atomic write) OR pre-merged before calling --phase wave2_b!
        p_json = f"{STAGE}/calib/frozen_dev_params.json"
        for ck in ("slc_700e_sb_osm", "paris_bsg_osm"):
            # 1) B_main: N=30 unseen seeds 401..430 split into 6 shards of 5 seeds (35 runs/shard)
            for idx, (a, b) in enumerate(((401, 405), (406, 410), (411, 415), (416, 420), (421, 425), (426, 430)), 1):
                specs.append(make_spec(
                    sig=f"v6_r3_b_main_{ck}_p{idx}",
                    desc=f"v6 R3 Suite B main {ck} seeds {a}..{b} (7 policies x 5 seeds)",
                    worker_args=(
                        f"--mode suite_b_main --city {ck} --seeds {a}..{b} "
                        f"--net-dir {STAGE}/nets --work-dir {STAGE}/work --params-json {p_json} "
                        f"--out-json {STAGE}/results/b_main_{ck}_p{idx}.json --workers 10"
                    ),
                    cpu=10, ram_mb=10240,
                ))
            # 2) B_div: B1 (20%) & B2 (40%) diversion on N=20 unseen seeds 401..420 (4 shards per city, 50 runs/shard)
            for bf in ("0.20", "0.40"):
                bf_tag = bf.replace(".", "")
                for tag, s_rng in (("s1", "401..410"), ("s2", "411..420")):
                    specs.append(make_spec(
                        sig=f"v6_r3_b_div_{ck}_{bf_tag}_{tag}",
                        desc=f"v6 R3 Suite B diversion {ck} bf={bf} seeds {s_rng} (50 runs)",
                        worker_args=(
                            f"--mode suite_b_div --city {ck} --bypass-fracs {bf} --seeds {s_rng} "
                            f"--net-dir {STAGE}/nets --work-dir {STAGE}/work --params-json {p_json} "
                            f"--out-json {STAGE}/results/b_div_{ck}_{bf_tag}_{tag}.json --workers 10"
                        ),
                        cpu=10, ram_mb=10240,
                    ))
            # 3) B_tau: Full 9-pt dispatch-delay sweep for 3 policies (SA_WH, Upstream_FixedHold, CA_MP_Gregoire) x 20 seeds (9 shards/city, 60 runs/shard)
            for tb in (0, 30, 60, 90, 120, 180, 240, 300, 420):
                specs.append(make_spec(
                    sig=f"v6_r3_b_tau_{ck}_t{tb}",
                    desc=f"v6 R3 Suite B tau_blind={tb}s {ck} (3 policies x 20 seeds = 60 runs)",
                    worker_args=(
                        f"--mode suite_b_tau --city {ck} --taus {tb} --seeds 401..420 "
                        f"--net-dir {STAGE}/nets --work-dir {STAGE}/work --params-json {p_json} "
                        f"--out-json {STAGE}/results/b_tau_{ck}_t{tb}.json --workers 12"
                    ),
                    cpu=12, ram_mb=12288,
                ))
        # 4) B_dir: Equal-action-space Directional-Phase Appendix on SLC (CA_MP_Gregoire_Dir vs SA_WH_Dir, N=20 seeds = 40 runs)
        specs.append(make_spec(
            sig="v6_r3_b_dir_slc_appendix",
            desc="v6 R3 Suite B equal-action-space directional appendix SLC (40 runs)",
            worker_args=(
                f"--mode suite_b_dir --city slc_700e_sb_osm --seeds 401..420 "
                f"--net-dir {STAGE}/nets --work-dir {STAGE}/work --params-json {p_json} "
                f"--out-json {STAGE}/results/b_dir_slc_appendix.json --workers 10"
            ),
            cpu=10, ram_mb=10240,
        ))
        return submit_specs(specs, "v6_r3_wave2_b_39shards.jsonl")

    if args.phase == "wave3_merge":
        cmd = (
            f"{PY_PREFIX}"
            f'"$PY" -B {STAGE}/scripts/run_v6_r3_merge_and_verify.py '
            f"--shards-dir {STAGE}/results --calib-dir {STAGE}/calib "
            f"--out-master {STAGE}/v6_r3_fair_sumo_master_summary.json "
            f"--out-spatial {STAGE}/v6_r3_spatial_maps.json"
        )
        specs.append({
            "description": "v6 R3 strict HPC merge & conservation/bootstrap verifier across all 3,120 SUMO runs",
            "cmd": cmd,
            "cwd": "/home/zhengliang01/scheduleurm_work",
            "signature": "v6_r3_wave3_merge_and_verify",
            "allowed_nodes": HPC_NODES,
        "skip_launch_staging": True,
            "vram": 0, "cpu": 4, "ram_mb": 8192, "max_auto_retry": 0, "priority": "high",
            "allow_cpu_training": True,
            "cpu_training_justification": "Aggregate and verify all Stage R3 SUMO shard JSONs directly on HPC NFS",
        })
        return submit_specs(specs, "v6_r3_wave3_merge.jsonl")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

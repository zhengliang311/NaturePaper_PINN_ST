#!/usr/bin/env python3
"""Launch v10.1 HPC tasks via `scheduleurm.cmd` (using proven `--skip-launch-staging`
+ `--allowed-node node001..node007`, NEVER touching `gpu1` or other projects!).

Phases:
  --phase probe_and_smoke : Submit V10.1-A (SLC 1,000-MC IPW holdout probing) +
                            4-run smoke checks on Paris (869.8 vph) & Barcelona IMD (1,874.9 vph)
  --phase full_multicity  : Submit ALL parallel shards for:
                              * Paris (300 C1 + 1,100 C3 = 1,400 runs, 28 shards x 50 runs)
                              * Barcelona official 2024 IMD 1,874.9 vph (300 C1 + 1,100 C3 = 1,400 runs, 28 shards)
                              * Barcelona official 2024 IMD 360-s 20-seed benchmark (280 runs, 4 shards)
                              = 3,080 new 100%-reconciled real-OSM SUMO runs!
  --phase analyze         : Submit canonical server-side analysis `run_v10_1_multicity_analyze.py`
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess

ROOT = Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST")
SCHED_CMD = r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd"
REMOTE_PY = "/home/zhengliang01/NaturePaper_PINN_ST_envs/first_paper_cpu_20261015_r2/venv/bin/python"
REMOTE_STAGE = "/home/zhengliang01/scheduleurm_work/v10_sumo_stage"
ALLOWED_NODES = ["node002", "node003", "node007", "node001", "node004", "node005", "node006"]


def submit_one(sig: str, desc: str, cmd: str, cpus: int = 10, ram_mb: int = 4096) -> str:
    args = [
        SCHED_CMD, "submit",
        "--skip-launch-staging",
        "--max-auto-retry", "0",
        "--vram", "0",
        "--cpu", str(cpus),
        "--ram-mb", str(ram_mb),
        "--project", "v10_closure",
        "--signature", f"NaturePaper_PINN_ST/{sig}",
        "--description", desc,
        "--cwd", REMOTE_STAGE,
        "--cmd", cmd,
    ]
    for nd in ALLOWED_NODES:
        args += ["--allowed-node", nd]
    r = subprocess.run(args, capture_output=True, text=True, check=True)
    line = (r.stdout or "").strip().splitlines()[0] if (r.stdout or "").strip() else ""
    return line.split()[1] if line.startswith("submitted ") else line


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", required=True, choices=["probe_and_smoke", "full_multicity", "analyze"])
    ap.add_argument("--no-dispatch", action="store_true")
    args = ap.parse_args()

    out_ids = []
    if args.phase == "probe_and_smoke":
        t1 = submit_one(
            "v10_1_slc_holdout_ipw_r2",
            "v10.1-A SLC Holdout Probing & IPW ACI (1000 MC seeds)",
            f"{REMOTE_PY} {REMOTE_STAGE}/scripts/run_v10_1_holdout_probing_ipw.py --n-mc 1000 --seed 20261206 --gamma 0.02",
            cpus=4, ram_mb=4096,
        )
        t2 = submit_one(
            "v10_1_multicity_smoke_r2",
            "v10.1-B smoke check Paris 869.8 & BCN IMD 1874.9 vph",
            (
                f"{REMOTE_PY} {REMOTE_STAGE}/scripts/run_v10_1_multicity_same_clock_worker.py "
                f"--city paris_bsg_osm --mode smoke --workers 4 --out-json {REMOTE_STAGE}/outputs/smoke_paris.json && "
                f"{REMOTE_PY} {REMOTE_STAGE}/scripts/run_v10_1_multicity_same_clock_worker.py "
                f"--city barcelona_imd_1875 --mode smoke --workers 4 --out-json {REMOTE_STAGE}/outputs/smoke_bcn1875.json"
            ),
            cpus=4, ram_mb=4096,
        )
        out_ids = [("ipw", t1), ("smoke", t2)]

    elif args.phase == "full_multicity":
        wpy = f"{REMOTE_PY} {REMOTE_STAGE}/scripts/run_v10_1_multicity_same_clock_worker.py"
        for city_tag, sub in (("paris_bsg_osm", "paris"), ("barcelona_imd_1875", "bcn_1875")):
            # C1: 1..300 in 6 shards of 50 runs (12 workers each!)
            for i0 in range(1, 301, 50):
                i1 = i0 + 49
                sid = f"v10_1_{sub}_c1_{i0:03d}_{i1:03d}"
                oj = f"{REMOTE_STAGE}/results_v10_1/{sub}/{sid}.json"
                tid = submit_one(
                    sid, f"v10.1 {sub} C1 {i0}-{i1} (50 runs)",
                    f"{wpy} --city {city_tag} --mode c1_collect --id-range {i0}-{i1} --bypass-frac 0.0 --arms Baseline_Fixed --workers 12 --out-json {oj}",
                    cpus=12, ram_mb=4096,
                )
                out_ids.append((sid, tid))
            # C3: 201..300 across 0% & 20% bypass (chunked 50 runs/shard for ultra-fast load balance!)
            c3_groups = [
                ("b1_base", 0.20, "Baseline_Fixed"),
                ("b0_nh", 0.00, "NoHold_Causal"),
                ("b0_fh", 0.00, "FixedHold_Causal"),
                ("b0_sw", 0.00, "SA_WH_Causal"),
                ("b0_var", 0.00, "Varaiya_Exact"),
                ("b0_grg", 0.00, "Gregoire_Exact"),
                ("b1_nh", 0.20, "NoHold_Causal"),
                ("b1_fh", 0.20, "FixedHold_Causal"),
                ("b1_sw", 0.20, "SA_WH_Causal"),
                ("b1_var", 0.20, "Varaiya_Exact"),
                ("b1_grg", 0.20, "Gregoire_Exact"),
            ]
            for gname, bf, arm in c3_groups:
                for i0, i1 in ((201, 250), (251, 300)):
                    sid = f"v10_1_{sub}_c3_{gname}_{i0}_{i1}"
                    oj = f"{REMOTE_STAGE}/results_v10_1/{sub}/{sid}.json"
                    tid = submit_one(
                        sid, f"v10.1 {sub} C3 {gname} {i0}-{i1} (50 runs)",
                        f"{wpy} --city {city_tag} --mode c3_counterfactual --id-range {i0}-{i1} --bypass-frac {bf} --arms {arm} --workers 12 --out-json {oj}",
                        cpus=12, ram_mb=4096,
                    )
                    out_ids.append((sid, tid))
        # BCN official IMD fixed 360-s 20-seed comparison (0% & 20% bypass x 8 arms = 320 runs in 4 shards!)
        f_arms_a = "Baseline_Fixed,NoHold_Causal,FixedHold_Causal,SA_WH_Causal"
        f_arms_b = "Varaiya_Exact,Varaiya_IncAware_Exact,Gregoire_Exact,Gregoire_IncAware_Exact"
        for bf, bl in ((0.0, "b0"), (0.2, "b1")):
            for gname, alist in (("ctrl", f_arms_a), ("mp", f_arms_b)):
                sid = f"v10_1_bcn1875_f360_{bl}_{gname}"
                oj = f"{REMOTE_STAGE}/results_v10_1/bcn_fixed360/{sid}.json"
                tid = submit_one(
                    sid, f"v10.1 BCN IMD1875 fixed360 {bl} {gname} (80 runs)",
                    f"{wpy} --city barcelona_imd_1875 --mode fixed360_20seed --id-range 1-20 --bypass-frac {bf} --arms {alist} --workers 12 --out-json {oj}",
                    cpus=12, ram_mb=4096,
                )
                out_ids.append((sid, tid))

    elif args.phase == "analyze":
        tid = submit_one(
            "v10_1_multicity_analyze",
            "v10.1-B canonical multi-city same-clock analysis",
            f"{REMOTE_PY} {REMOTE_STAGE}/scripts/run_v10_1_multicity_analyze.py",
            cpus=4, ram_mb=8192,
        )
        out_ids.append(("analyze", tid))

    print(f"Submitted {len(out_ids)} tasks for phase={args.phase}:")
    for s, t in out_ids[:10]:
        print(f"  {t}: {s}")
    if len(out_ids) > 10:
        print(f"  ... ({len(out_ids)} total; last: {out_ids[-1]})")

    rec_p = ROOT / f"artifacts/remote_evidence/v10_closure_20261205/manifests/v10_1_{args.phase}_submitted.json"
    rec_p.write_text(json.dumps({"phase": args.phase, "count": len(out_ids), "tasks": [{"sig": s, "id": t} for s, t in out_ids]}, indent=2) + "\n", encoding="utf-8")

    if not args.no_dispatch:
        print("Triggering `scheduleurm.cmd dispatch`...")
        subprocess.run([SCHED_CMD, "dispatch"], check=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

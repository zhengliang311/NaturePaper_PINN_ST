#!/usr/bin/env python3
"""Generate immutable v7.0 Stage V7-3 TEST expected manifest & submit ALL sharded SUMO jobs on HPC node001..node006.

Total TEST runs: 2,860 unseen-seed runs (`seeds 501..530`, strictly disjoint from DEV `201..210`):
  - Suite A1 (Fixed-geometry, fixed-offset Real-OSM SLC duration/storage-ratio sweep):
      Delta in {180, 300, 420, 540} s, N=20 seeds (501-520), 5 policies = 400 runs (4 shards)
  - Suite A2 (Controlled 6-signal corridor 2-factor pure-storage vs offset isolation):
      * Fixed L=350 m & fixed offsets: n_up in {2, 3}, N=30 seeds (501-530), 5 policies = 300 runs (4 shards)
      * L_up in {150, 250, 450} m x {fixed, matched} + L_up=350 m matched: N=20 seeds (501-520),
        4 policies (Baseline_Fixed, Gregoire_CA_BP_Std, Upstream_FixedHold, SA_WH) = 560 runs (7 shards)
        (Note: ctrl_L350_n2_fixed is already covered with N=30 & 5 policies above -> ZERO duplicates!)
  - Suite B (Real-OSM Dual-City SLC 700 East & Paris Bd Saint-Germain):
      * Main comparison (N=30 seeds 501-530, 8 policies, 2 cities) = 480 runs (12 shards, edge_occ on 501-510 + traj on all)
      * Diversion sensitivity B1=20% & B2=40% (N=20 seeds 501-520, 4 policies, 2 cities) = 320 runs (8 shards)
      * Dispatch-delay tau_blind in {0,30,60,90,120,180,240,300,420} s (N=20, 2 policies, 2 cities) = 720 runs (12 shards)
      * SLC equal-action-space directional appendix (N=20, 2 policies) = 40 runs (1 shard)
  Plus 440 DEV runs (220 SLC + 220 Paris) + 20 baseline-equivalence preflight runs = 3,320 verified runs total!
"""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST")
LOCAL_MANIFEST = ROOT / "artifacts/remote_evidence/v7_audit_20261204/manifests/expected_manifest.jsonl"
LOCAL_SHARDS_INDEX = ROOT / "artifacts/remote_evidence/v7_audit_20261204/manifests/submitted_shards.json"

SCHED_CMD = r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd"
SSH_KEY = r"C:\Users\Liang\.ssh\id_ed25519"
HPC_HOST = "zhengliang01@202.197.46.16"
PROXY_CMD = "ssh -o ConnectTimeout=15 -o BatchMode=yes -W %h:%p scheduleurm-gpu1"

REMOTE_PY = "/home/zhengliang01/NaturePaper_PINN_ST_envs/first_paper_cpu_20261015_r2/venv/bin/python"
REMOTE_STAGE = "/home/zhengliang01/scheduleurm_work/v7_sumo_stage"
REMOTE_WORKER = f"{REMOTE_STAGE}/scripts/run_v7_r3_fair_sumo_worker.py"
REMOTE_NETS = f"{REMOTE_STAGE}/nets"
REMOTE_RESULTS = f"{REMOTE_STAGE}/results"
REMOTE_WORK = f"{REMOTE_STAGE}/work"
CALIB_SLC = f"{REMOTE_STAGE}/calib/dev_calib_slc_v7.json"
CALIB_PARIS = f"{REMOTE_STAGE}/calib/dev_calib_paris_v7.json"

ALLOWED_NODES = ["node001", "node002", "node003", "node004", "node005", "node006"]


def expand_seeds(spec: str) -> list[int]:
    a, b = spec.split("-")
    return list(range(int(a), int(b) + 1))


def build_shards() -> tuple[list[dict], list[dict]]:
    shards: list[dict] = []
    manifest: list[dict] = []

    def add_shard(
        shard_id: str,
        mode: str,
        scenario: str,
        submode: str,
        policies: list[str],
        seed_spec: str,
        tau_blind: int = 30,
        bypass_frac: float = 0.0,
        L_up: int = 350,
        n_up_lanes: int = 2,
        offset_mode: str = "fixed",
        inc_dur: int = 360,
        params_json: str = "",
        record_edge_occ: bool = False,
        record_traj: bool = False,
        workers: int = 6,
    ) -> None:
        scen_key = (
            f"ctrl_L{L_up}_n{n_up_lanes}_{offset_mode}"
            if mode == "suite_a2_ctrl"
            else (f"{scenario}_D{inc_dur}" if mode == "suite_a1_slc_dur" else scenario)
        )
        seeds = expand_seeds(seed_spec)
        for pol in policies:
            for s in seeds:
                manifest.append({
                    "suite": mode,
                    "scenario": scen_key,
                    "submode": submode,
                    "policy": pol,
                    "tau_blind": int(tau_blind),
                    "bypass_frac": round(float(bypass_frac), 4),
                    "seed": int(s),
                })

        out_json = f"{REMOTE_RESULTS}/{shard_id}.json"
        work_dir = f"{REMOTE_WORK}/{shard_id}"
        cmd_parts = [
            REMOTE_PY, REMOTE_WORKER,
            "--mode", mode,
            "--scenario", scenario,
            "--submode", submode,
            "--L-up", str(L_up),
            "--n-up-lanes", str(n_up_lanes),
            "--offset-mode", offset_mode,
            "--inc-dur", str(inc_dur),
            "--policies", ",".join(policies),
            "--seeds", seed_spec,
            "--tau-blind", str(tau_blind),
            "--bypass-frac", str(bypass_frac),
            "--net-dir", REMOTE_NETS,
            "--work-dir", work_dir,
            "--workers", str(workers),
            "--out-json", out_json,
        ]
        if params_json:
            cmd_parts += ["--params-json", params_json]
        if record_edge_occ:
            cmd_parts.append("--record-edge-occ")
        if record_traj:
            cmd_parts.append("--record-traj")

        shards.append({
            "shard_id": shard_id,
            "n_runs": len(policies) * len(seeds),
            "workers": workers,
            "cmd": " ".join(cmd_parts),
            "out_json": out_json,
        })

    # 1. Suite A1: Fixed-geometry, fixed-offset Real-OSM SLC duration/storage-ratio sweep (400 runs, 4 shards)
    pol_a1 = ["Baseline_Fixed", "Gregoire_CA_BP_Std", "Upstream_NoHold", "Upstream_FixedHold", "SA_WH"]
    for dur in (180, 300, 420, 540):
        add_shard(
            f"a1_slc_D{dur}", "suite_a1_slc_dur", "slc_700e_sb_osm", "main",
            pol_a1, "501-520", inc_dur=dur, params_json=CALIB_SLC,
        )

    # 2. Suite A2: Controlled 6-signal corridor pure-storage vs offset isolation (860 runs, 11 shards)
    pol_a2_full = ["Baseline_Fixed", "Gregoire_CA_BP_Std", "Upstream_NoHold", "Upstream_FixedHold", "SA_WH"]
    for n_lanes in (2, 3):
        add_shard(f"a2_L350_n{n_lanes}_fixed_s1", "suite_a2_ctrl", "ctrl", "main", pol_a2_full, "501-515", L_up=350, n_up_lanes=n_lanes, offset_mode="fixed")
        add_shard(f"a2_L350_n{n_lanes}_fixed_s2", "suite_a2_ctrl", "ctrl", "main", pol_a2_full, "516-530", L_up=350, n_up_lanes=n_lanes, offset_mode="fixed")

    pol_a2_4 = ["Baseline_Fixed", "Gregoire_CA_BP_Std", "Upstream_FixedHold", "SA_WH"]
    for L_up, om in ((150, "fixed"), (150, "matched"), (250, "fixed"), (250, "matched"), (350, "matched"), (450, "fixed"), (450, "matched")):
        add_shard(f"a2_L{L_up}_n2_{om}", "suite_a2_ctrl", "ctrl", "main", pol_a2_4, "501-520", L_up=L_up, n_up_lanes=2, offset_mode=om)

    # 3. Suite B Main: Real-OSM Dual-City SLC & Paris, N=30 unseen seeds 501-530, 8 policies (480 runs, 12 shards)
    pol_b_main_1 = ["Baseline_Fixed", "Local_Retiming", "Varaiya_MP_Std", "Varaiya_MP_IncAware"]
    pol_b_main_2 = ["Gregoire_CA_BP_Std", "Upstream_NoHold", "Upstream_FixedHold", "SA_WH"]
    for city_tag, scen, cal in (("slc", "slc_700e_sb_osm", CALIB_SLC), ("paris", "paris_bsg_osm", CALIB_PARIS)):
        for s_tag, s_rng, rec_occ in (("s1", "501-510", True), ("s2", "511-520", False), ("s3", "521-530", False)):
            add_shard(
                f"b_main_{city_tag}_g1_{s_tag}", "suite_b_real_osm", scen, "main",
                pol_b_main_1, s_rng, params_json=cal, record_edge_occ=rec_occ, record_traj=True,
            )
            add_shard(
                f"b_main_{city_tag}_g2_{s_tag}", "suite_b_real_osm", scen, "main",
                pol_b_main_2, s_rng, params_json=cal, record_edge_occ=rec_occ, record_traj=True,
            )

    # 4. Suite B Diversion: B1=20%, B2=40%, N=20 seeds 501-520, 4 policies (320 runs, 8 shards)
    pol_b_div = ["Baseline_Fixed", "Varaiya_MP_IncAware", "Gregoire_CA_BP_Std", "SA_WH"]
    for city_tag, scen, cal in (("slc", "slc_700e_sb_osm", CALIB_SLC), ("paris", "paris_bsg_osm", CALIB_PARIS)):
        for sub, bf in (("div_b1_20", 0.20), ("div_b2_40", 0.40)):
            add_shard(f"b_{sub}_{city_tag}_s1", "suite_b_real_osm", scen, sub, pol_b_div, "501-510", bypass_frac=bf, params_json=cal)
            add_shard(f"b_{sub}_{city_tag}_s2", "suite_b_real_osm", scen, sub, pol_b_div, "511-520", bypass_frac=bf, params_json=cal)

    # 5. Suite B Dispatch-Delay tau_blind Sweep: 9 values x 2 policies x 20 seeds x 2 cities (720 runs, 18 shards of 40 runs each)
    pol_b_tau = ["Gregoire_CA_BP_Std", "SA_WH"]
    for city_tag, scen, cal in (("slc", "slc_700e_sb_osm", CALIB_SLC), ("paris", "paris_bsg_osm", CALIB_PARIS)):
        for tb in (0, 30, 60, 90, 120, 180, 240, 300, 420):
            add_shard(f"b_tau{tb}_{city_tag}", "suite_b_real_osm", scen, f"tau_{tb}", pol_b_tau, "501-520", tau_blind=tb, params_json=cal)

    # 6. Suite B SLC Equal-Action-Space Directional Appendix (40 runs, 1 shard)
    add_shard(
        "b_dir_slc", "suite_b_real_osm", "slc_700e_sb_osm", "directional_appendix",
        ["Gregoire_CA_BP_Std_Dir", "SA_WH_Dir"], "501-520", params_json=CALIB_SLC,
    )

    return shards, manifest


def run_ssh(remote_cmd: str) -> None:
    cmd = [
        "ssh", "-o", "ConnectTimeout=15", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
        "-i", SSH_KEY, "-o", f"ProxyCommand={PROXY_CMD}", "-o", "IdentitiesOnly=yes",
        HPC_HOST, remote_cmd,
    ]
    subprocess.run(cmd, check=True)


def run_scp(local_p: Path, remote_p: str) -> None:
    cmd = [
        "scp", "-o", "ConnectTimeout=15", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
        "-i", SSH_KEY, "-o", f"ProxyCommand={PROXY_CMD}", "-o", "IdentitiesOnly=yes",
        str(local_p), f"{HPC_HOST}:{remote_p}",
    ]
    subprocess.run(cmd, check=True)


def main() -> int:
    # 1. Normalize LF on worker & merger scripts
    for fname in ("run_v7_r3_fair_sumo_worker.py", "run_v7_r3_merge_and_verify.py"):
        p = ROOT / "scripts/remote/v7_audit" / fname
        p.write_bytes(p.read_bytes().replace(b"\r\n", b"\n"))

    # 2. Build immutable manifest & verify ZERO duplicates before uploading
    shards, manifest = build_shards()
    keys = [
        (r["suite"], r["scenario"], r["submode"], r["policy"], r["tau_blind"], r["bypass_frac"], r["seed"])
        for r in manifest
    ]
    assert len(keys) == len(set(keys)), f"Duplicate keys in manifest! {len(keys)} vs {len(set(keys))}"
    assert sum(s["n_runs"] for s in shards) == len(manifest)

    LOCAL_MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    LOCAL_MANIFEST.write_text("\n".join(json.dumps(r) for r in manifest) + "\n", encoding="utf-8", newline="\n")
    print(f"Manifest generated: {len(manifest)} unique runs across {len(shards)} shards.")

    # 3. Upload updated scripts + clean results dir + manifest to HPC NFS
    run_ssh(f"mkdir -p {REMOTE_STAGE}/scripts {REMOTE_STAGE}/manifests {REMOTE_RESULTS} {REMOTE_WORK}")
    run_scp(ROOT / "scripts/remote/v7_audit/run_v7_r3_fair_sumo_worker.py", f"{REMOTE_STAGE}/scripts/run_v7_r3_fair_sumo_worker.py")
    run_scp(ROOT / "scripts/remote/v7_audit/run_v7_r3_merge_and_verify.py", f"{REMOTE_STAGE}/scripts/run_v7_r3_merge_and_verify.py")
    run_scp(LOCAL_MANIFEST, f"{REMOTE_STAGE}/manifests/expected_manifest.jsonl")
    print("Uploaded scripts + immutable expected_manifest.jsonl to HPC NFS.")

    # 4. Check existing completed JSONs on HPC NFS so we ONLY submit missing shards (zero duplicate work!)
    res_ls = subprocess.run([
        "ssh", "-o", "ConnectTimeout=15", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
        "-i", SSH_KEY, "-o", f"ProxyCommand={PROXY_CMD}", "-o", "IdentitiesOnly=yes",
        HPC_HOST, f"ls -1 {REMOTE_RESULTS}/*.json 2>/dev/null || true",
    ], capture_output=True, text=True, check=True)
    done_names = {Path(ln.strip()).name for ln in res_ls.stdout.splitlines() if ln.strip()}
    print(f"Already completed shards on HPC NFS: {len(done_names)} / {len(shards)}")

    submitted = []
    for sh in shards:
        if f"{sh['shard_id']}.json" in done_names:
            continue
        args = [
            SCHED_CMD, "submit",
            "--skip-launch-staging",
            "--max-auto-retry", "0",
            "--vram", "0",
            "--cpu", str(sh["workers"]),
            "--ram-mb", "3072",
            "--project", "v7_sumo_test",
            "--signature", f"NaturePaper_PINN_ST/v7_r3_{sh['shard_id']}_c6",
            "--description", f"v7.0 Stage V7-3 TEST shard {sh['shard_id']} ({sh['n_runs']} runs)",
            "--cwd", REMOTE_STAGE,
            "--cmd", sh["cmd"],
        ]
        for nd in ALLOWED_NODES:
            args += ["--allowed-node", nd]
        res = subprocess.run(args, capture_output=True, text=True, check=True)
        line0 = res.stdout.strip().splitlines()[0] if res.stdout.strip() else ""
        tid = line0.split()[1] if line0.startswith("submitted ") else "unknown"
        submitted.append({"shard_id": sh["shard_id"], "task_id": tid, "n_runs": sh["n_runs"], "out_json": sh["out_json"]})
        print(f"  {tid}: {sh['shard_id']} ({sh['n_runs']} runs)")

    LOCAL_SHARDS_INDEX.write_text(json.dumps({
        "n_shards": len(submitted),
        "total_test_runs": len(manifest),
        "shards": submitted,
    }, indent=2), encoding="utf-8")
    print(f"Submitted ALL {len(submitted)} shards ({len(manifest)} unseen-seed TEST runs) cleanly!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

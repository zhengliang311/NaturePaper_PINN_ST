#!/usr/bin/env python3
"""Stage v8.0 Stage V8-3 SUMO suite on HPC NFS, generate immutable expected manifest, and dispatch ALL
shards across idle HPC nodes (node001..node006) via scheduleurm."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess

ROOT = Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST")
LOCAL_MANIFEST = ROOT / "artifacts/remote_evidence/v8_audit_20261205/manifests/v8_expected_manifest.jsonl"
LOCAL_SHARDS = ROOT / "artifacts/remote_evidence/v8_audit_20261205/manifests/v8_hpc_submitted_shards.json"

SCHED_CMD = r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd"
SSH_KEY = r"C:\Users\Liang\.ssh\id_ed25519"
HPC_HOST = "zhengliang01@202.197.46.16"
PROXY_CMD = "ssh -o ConnectTimeout=15 -o BatchMode=yes -W %h:%p scheduleurm-gpu1"

REMOTE_PY = "/home/zhengliang01/NaturePaper_PINN_ST_envs/first_paper_cpu_20261015_r2/venv/bin/python"
REMOTE_V7_NETS = "/home/zhengliang01/scheduleurm_work/v7_sumo_stage/nets"
REMOTE_STAGE = "/home/zhengliang01/scheduleurm_work/v8_sumo_stage"
REMOTE_WORKER = f"{REMOTE_STAGE}/scripts/run_v8_r3_faithful_sumo_worker.py"
REMOTE_NETS = f"{REMOTE_STAGE}/nets"
REMOTE_RESULTS = f"{REMOTE_STAGE}/results"

ALLOWED_NODES = ["node001", "node002", "node003", "node004", "node005", "node006"]


def expand_seeds(spec: str) -> list[int]:
    a, b = spec.split("-")
    return list(range(int(a), int(b) + 1))


def get_git_head() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=str(ROOT), text=True).strip()
    except Exception:
        return "unknown"


def build_shards(git_sha: str) -> tuple[list[dict], list[dict]]:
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
        inc_enabled: int = 1,
        false_alarm_trigger: int = 0,
        sawh_rho_hi: float = 0.65,
        sawh_hold_scale: float = 0.75,
        record_edge_occ: bool = False,
        record_traj: bool = False,
        workers: int = 6,
    ) -> None:
        seeds = expand_seeds(seed_spec)
        for pol in policies:
            for s in seeds:
                manifest.append({
                    "suite": mode,
                    "scenario": scenario,
                    "submode": submode,
                    "policy": pol,
                    "tau_blind": int(tau_blind),
                    "bypass_frac": round(float(bypass_frac), 4),
                    "inc_enabled": int(inc_enabled),
                    "false_alarm_trigger": int(false_alarm_trigger),
                    "seed": int(s),
                })

        out_json = f"{REMOTE_RESULTS}/{shard_id}.json"
        cmd_parts = [
            REMOTE_PY, REMOTE_WORKER,
            "--mode", mode,
            "--shard-id", shard_id,
            "--git-commit", git_sha,
            "--scenario", scenario,
            "--submode", submode,
            "--policies", ",".join(policies),
            "--seeds", seed_spec,
            "--tau-blind", str(tau_blind),
            "--bypass-frac", str(bypass_frac),
            "--inc-enabled", str(inc_enabled),
            "--false-alarm-trigger", str(false_alarm_trigger),
            "--sawh-rho-hi", str(sawh_rho_hi),
            "--sawh-hold-scale", str(sawh_hold_scale),
            "--net-dir", REMOTE_NETS,
            "--workers", str(workers),
            "--out-json", out_json,
        ]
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

    # 1. Suite B Faithful Original Real-OSM Main (0% bypass, N=30 unseen seeds 501-530, SLC & Paris = 300 runs, 12 shards)
    pol_b0_g1 = ["Baseline_Fixed", "Varaiya_2013_MP", "Varaiya_2013_MP_IncAware"]
    pol_b0_g2 = ["Gregoire_2015_CA_BP_IncAware", "SA_WH"]
    for ctag, scen in (("slc", "slc_700e_sb_osm"), ("paris", "paris_bsg_osm")):
        for stag, srng, rec_occ in (("s1", "501-510", True), ("s2", "511-520", False), ("s3", "521-530", False)):
            add_shard(f"v8_b0_{ctag}_g1_{stag}", "suite_b_faithful_osm", scen, "main", pol_b0_g1, srng, record_edge_occ=rec_occ, record_traj=True)
            add_shard(f"v8_b0_{ctag}_g2_{stag}", "suite_b_faithful_osm", scen, "main", pol_b0_g2, srng, record_edge_occ=rec_occ, record_traj=True)

    # 2. Suite B Faithful Original Diversion (20% bypass, N=20 unseen seeds 501-520, SLC & Paris = 200 runs, 8 shards)
    pol_b1_g1 = ["Baseline_Fixed", "Varaiya_2013_MP_IncAware", "Gregoire_2015_CA_BP_IncAware"]
    pol_b1_g2 = ["Upstream_FixedHold", "SA_WH"]
    for ctag, scen in (("slc", "slc_700e_sb_osm"), ("paris", "paris_bsg_osm")):
        for stag, srng in (("s1", "501-510"), ("s2", "511-520")):
            add_shard(f"v8_b1_{ctag}_g1_{stag}", "suite_b_faithful_osm", scen, "div_b1_20", pol_b1_g1, srng, bypass_frac=0.20)
            add_shard(f"v8_b1_{ctag}_g2_{stag}", "suite_b_faithful_osm", scen, "div_b1_20", pol_b1_g2, srng, bypass_frac=0.20)

    # 3. Suite B Movement-Safe Directional Equal-Action-Space on SLC (0% bypass, N=20 seeds 501-520 = 40 runs, 2 shards)
    add_shard("v8_dir_slc_s1", "suite_b_faithful_osm", "slc_700e_sb_osm", "directional_safe", ["Gregoire_2015_CA_BP_IncAware_Dir", "SA_WH_Dir"], "501-510")
    add_shard("v8_dir_slc_s2", "suite_b_faithful_osm", "slc_700e_sb_osm", "directional_safe", ["Gregoire_2015_CA_BP_IncAware_Dir", "SA_WH_Dir"], "511-520")

    # 3b. SLC Disjoint-DEV-Calibrated Parameters (`rho_hi=0.80, hold_scale=1.0`, locked on DEV 201-210) on B1=20% & Movement-Safe Directional (40 runs, 2 shards)
    add_shard("v8_slc_b1_devcal", "suite_b_faithful_osm", "slc_700e_sb_osm", "div_b1_20_devcal", ["SA_WH"], "501-520", bypass_frac=0.20, sawh_rho_hi=0.80, sawh_hold_scale=1.0, record_edge_occ=True)
    add_shard("v8_slc_dir_devcal", "suite_b_faithful_osm", "slc_700e_sb_osm", "directional_safe_devcal", ["SA_WH_Dir"], "501-520", bypass_frac=0.0, sawh_rho_hi=0.80, sawh_hold_scale=1.0)

    # 4. Pillar 1: H2->H3 Conformal-Abstention Coupling — Non-Incident Background Days (inc_enabled=0, N=20 seeds 501-520 = 80 runs, 4 shards)
    #    (a) Abstain/No-Action baseline (`Baseline_Fixed`, false_alarm=0)
    #    (b) Uncalibrated False-Alarm Metering (`SA_WH`, `SA_WH_Dir`, `Gregoire_2015_CA_BP_IncAware` with false_alarm=1!)
    add_shard("v8_h2h3_noinc_base_s1", "suite_h2_h3_coupling", "slc_700e_sb_osm", "no_incident_abstain", ["Baseline_Fixed"], "501-520", inc_enabled=0, false_alarm_trigger=0)
    add_shard("v8_h2h3_noinc_fa_s1", "suite_h2_h3_coupling", "slc_700e_sb_osm", "no_incident_false_alarm", ["SA_WH", "SA_WH_Dir", "Gregoire_2015_CA_BP_IncAware"], "501-510", inc_enabled=0, false_alarm_trigger=1)
    add_shard("v8_h2h3_noinc_fa_s2", "suite_h2_h3_coupling", "slc_700e_sb_osm", "no_incident_false_alarm", ["SA_WH", "SA_WH_Dir", "Gregoire_2015_CA_BP_IncAware"], "511-520", inc_enabled=0, false_alarm_trigger=1)

    # 5. Pillar 2: Zero-Tuning Out-of-Sample 3rd City — Barcelona Eixample (N=20 unseen seeds 601-620, 240 runs, 12 shards)
    bcn_b0_g1 = ["Baseline_Fixed", "Local_Retiming", "Varaiya_2013_MP"]
    bcn_b0_g2 = ["Varaiya_2013_MP_IncAware", "Gregoire_2015_CA_BP_IncAware", "SA_WH"]
    for stag, srng, rec_occ in (("s1", "601-610", True), ("s2", "611-620", False)):
        add_shard(f"v8_bcn_b0_g1_{stag}", "suite_barcelona_oos", "barcelona_eixample_osm", "main", bcn_b0_g1, srng, record_edge_occ=rec_occ, record_traj=True)
        add_shard(f"v8_bcn_b0_g2_{stag}", "suite_barcelona_oos", "barcelona_eixample_osm", "main", bcn_b0_g2, srng, record_edge_occ=rec_occ, record_traj=True)

    bcn_b1_g1 = ["Baseline_Fixed", "Varaiya_2013_MP_IncAware", "Gregoire_2015_CA_BP_IncAware"]
    bcn_b1_g2 = ["Upstream_NoHold", "Upstream_FixedHold", "SA_WH"]
    for stag, srng, rec_occ in (("s1", "601-610", True), ("s2", "611-620", False)):
        add_shard(f"v8_bcn_b1_g1_{stag}", "suite_barcelona_oos", "barcelona_eixample_osm", "div_b1_20", bcn_b1_g1, srng, bypass_frac=0.20, record_edge_occ=rec_occ)
        add_shard(f"v8_bcn_b1_g2_{stag}", "suite_barcelona_oos", "barcelona_eixample_osm", "div_b1_20", bcn_b1_g2, srng, bypass_frac=0.20, record_edge_occ=rec_occ)

    return shards, manifest


def run_ssh(remote_cmd: str) -> None:
    subprocess.run([
        "ssh", "-o", "ConnectTimeout=15", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
        "-i", SSH_KEY, "-o", f"ProxyCommand={PROXY_CMD}", "-o", "IdentitiesOnly=yes",
        HPC_HOST, remote_cmd,
    ], check=True)


def run_scp(local_p: Path, remote_p: str) -> None:
    subprocess.run([
        "scp", "-o", "ConnectTimeout=15", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
        "-i", SSH_KEY, "-o", f"ProxyCommand={PROXY_CMD}", "-o", "IdentitiesOnly=yes",
        str(local_p), f"{HPC_HOST}:{remote_p}",
    ], check=True)


def main() -> int:
    for fname in ("run_v8_r3_faithful_sumo_worker.py", "run_v8_r3_merge_and_verify.py"):
        p = ROOT / "scripts/remote/v8_audit" / fname
        p.write_bytes(p.read_bytes().replace(b"\r\n", b"\n"))

    git_sha = get_git_head()
    shards, manifest = build_shards(git_sha)
    keys = [
        (r["suite"], r["scenario"], r["submode"], r["policy"], r["tau_blind"], r["bypass_frac"], r["inc_enabled"], r["false_alarm_trigger"], r["seed"])
        for r in manifest
    ]
    assert len(keys) == len(set(keys)), f"Duplicate keys in manifest! {len(keys)} vs {len(set(keys))}"
    assert sum(s["n_runs"] for s in shards) == len(manifest)

    LOCAL_MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    LOCAL_MANIFEST.write_text("\n".join(json.dumps(r) for r in manifest) + "\n", encoding="utf-8", newline="\n")
    print(f"v8 Manifest generated: {len(manifest)} unique runs across {len(shards)} shards (git={git_sha}).")

    # Stage dirs, copy SLC & Paris nets from v7_sumo_stage/nets, upload Barcelona net + scripts + manifest
    run_ssh(
        f"mkdir -p {REMOTE_STAGE}/scripts {REMOTE_STAGE}/nets {REMOTE_STAGE}/manifests {REMOTE_RESULTS} && "
        f"cp -n {REMOTE_V7_NETS}/slc_700e_central_real.net.xml {REMOTE_NETS}/ && "
        f"cp -n {REMOTE_V7_NETS}/paris_bsg_real.net.xml {REMOTE_NETS}/"
    )
    run_scp(ROOT / "artifacts/local_data/real_osm_v4/barcelona_eixample_real.net.xml", f"{REMOTE_NETS}/barcelona_eixample_real.net.xml")
    run_scp(ROOT / "scripts/remote/v8_audit/run_v8_r3_faithful_sumo_worker.py", f"{REMOTE_STAGE}/scripts/run_v8_r3_faithful_sumo_worker.py")
    run_scp(ROOT / "scripts/remote/v8_audit/run_v8_r3_merge_and_verify.py", f"{REMOTE_STAGE}/scripts/run_v8_r3_merge_and_verify.py")
    run_scp(LOCAL_MANIFEST, f"{REMOTE_STAGE}/manifests/v8_expected_manifest.jsonl")
    print("Staged Barcelona Eixample net + v8 worker/merger + immutable expected manifest onto HPC NFS.")

    res_ls = subprocess.run([
        "ssh", "-o", "ConnectTimeout=15", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
        "-i", SSH_KEY, "-o", f"ProxyCommand={PROXY_CMD}", "-o", "IdentitiesOnly=yes",
        HPC_HOST, f"ls -1 {REMOTE_RESULTS}/*.json 2>/dev/null || true",
    ], capture_output=True, text=True, check=True)
    done_names = {Path(ln.strip()).name for ln in res_ls.stdout.splitlines() if ln.strip()}
    print(f"Already completed v8 shards on HPC NFS: {len(done_names)} / {len(shards)}")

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
            "--project", "v8_sumo_test",
            "--signature", f"NaturePaper_PINN_ST/{sh['shard_id']}",
            "--description", f"v8.0 Stage V8-3 shard {sh['shard_id']} ({sh['n_runs']} runs)",
            "--cwd", REMOTE_STAGE,
            "--cmd", sh["cmd"],
        ]
        for nd in ALLOWED_NODES:
            args += ["--allowed-node", nd]
        r = subprocess.run(args, capture_output=True, text=True, check=True)
        out_line = (r.stdout or "").strip().splitlines()[0] if (r.stdout or "").strip() else ""
        tid = out_line.split()[1] if out_line.startswith("submitted ") else "unknown"
        submitted.append({"shard_id": sh["shard_id"], "task_id": tid, "n_runs": sh["n_runs"], "out_json": sh["out_json"]})
        print(f"  {tid}: {sh['shard_id']} ({sh['n_runs']} runs)")

    LOCAL_SHARDS.write_text(json.dumps({
        "git_commit": git_sha,
        "total_manifest_runs": len(manifest),
        "total_shards": len(shards),
        "submitted_count": len(submitted),
        "submitted": submitted,
    }, indent=2), encoding="utf-8")
    print(f"All {len(submitted)} new v8 HPC shards submitted!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

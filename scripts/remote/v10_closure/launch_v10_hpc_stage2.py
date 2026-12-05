#!/usr/bin/env python3
"""Stage V10-2 ultra-parallel HPC launcher (`V10-2A` True Movement-Level Pressure + `V10-2B` Matched-Policy PPV).

Generates an immutable expected manifest (`v10_r2_expected_manifest.jsonl`), stages frozen workers + 3 OSM
networks under `/home/zhengliang01/scheduleurm_work/v10_sumo_stage/`, submits ALL shards across idle
HPC compute nodes via `scheduleurm.cmd`, and calls `dispatch`.
"""
from __future__ import annotations

import json
from pathlib import Path
import subprocess

ROOT = Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST")
SCHED_CMD = r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd"
SSH_KEY = r"C:\Users\Liang\.ssh\id_ed25519"
HPC_HOST = "zhengliang01@202.197.46.16"
PROXY_CMD = "ssh -o ConnectTimeout=15 -o BatchMode=yes -W %h:%p scheduleurm-gpu1"

REMOTE_PY = "/home/zhengliang01/NaturePaper_PINN_ST_envs/first_paper_cpu_20261015_r2/venv/bin/python"
REMOTE_V8_STAGE = "/home/zhengliang01/scheduleurm_work/v8_sumo_stage"
REMOTE_STAGE = "/home/zhengliang01/scheduleurm_work/v10_sumo_stage"
REMOTE_WORKER = f"{REMOTE_STAGE}/scripts/run_v10_r2_movement_and_ppv_worker.py"
REMOTE_NETS = f"{REMOTE_STAGE}/nets"
REMOTE_RES = f"{REMOTE_STAGE}/results_r2"

ALLOWED_NODES = ["node001", "node002", "node003", "node004", "node005", "node006", "node007"]


def expand_seeds(spec: str) -> list[int]:
    a, b = spec.split("-")
    return list(range(int(a), int(b) + 1))


def get_git_head() -> str:
    return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=str(ROOT), text=True).strip()


def build_shards(git_sha: str) -> tuple[list[dict], list[dict]]:
    shards: list[dict] = []
    manifest: list[dict] = []

    def add_shard(
        shard_id: str,
        suite: str,
        scenario: str,
        submode: str,
        policies: list[str],
        seed_spec: str,
        bypass_frac: float = 0.0,
        inc_enabled: int = 1,
        false_alarm_trigger: int = 0,
        inc_dur_s: int = 360,
        alert_dur_s: int = -1,
        div_on: int = -1,
        param_tag: str = "frozen",
        sawh_rho_hi: float = 0.65,
        sawh_hold_scale: float = 0.75,
        workers: int = 10,
    ) -> None:
        seeds = expand_seeds(seed_spec)
        eff_alert = alert_dur_s if alert_dur_s > 0 else (360 if (false_alarm_trigger and inc_dur_s == 0) else inc_dur_s)
        eff_div = inc_enabled if div_on < 0 else div_on
        for pol in policies:
            for s in seeds:
                manifest.append({
                    "suite": suite,
                    "scenario": scenario,
                    "submode": submode,
                    "param_tag": param_tag,
                    "policy": pol,
                    "tau_blind": 30,
                    "bypass_frac": round(float(bypass_frac), 4),
                    "inc_enabled": int(inc_enabled),
                    "false_alarm_trigger": int(false_alarm_trigger),
                    "inc_dur_s": int(inc_dur_s),
                    "alert_dur_s": int(eff_alert),
                    "diversion_window_active": int(eff_div),
                    "seed": int(s),
                })
        out_json = f"{REMOTE_RES}/{shard_id}.json"
        cmd = " ".join([
            REMOTE_PY, REMOTE_WORKER,
            "--suite", suite,
            "--shard-id", shard_id,
            "--git-commit", git_sha,
            "--scenario", scenario,
            "--submode", submode,
            "--param-tag", param_tag,
            "--policies", ",".join(policies),
            "--seeds", seed_spec,
            "--tau-blind", "30",
            "--bypass-frac", str(bypass_frac),
            "--inc-enabled", str(inc_enabled),
            "--false-alarm-trigger", str(false_alarm_trigger),
            "--inc-dur-s", str(inc_dur_s),
            "--alert-dur-s", str(eff_alert),
            "--div-on", str(eff_div),
            "--sawh-rho-hi", str(sawh_rho_hi),
            "--sawh-hold-scale", str(sawh_hold_scale),
            "--net-dir", REMOTE_NETS,
            "--workers", str(workers),
            "--out-json", out_json,
        ])
        shards.append({
            "shard_id": shard_id,
            "n_runs": len(policies) * len(seeds),
            "workers": workers,
            "cmd": cmd,
            "out_json": out_json,
        })

    # ==================================================================================
    # V10-2A: TRUE MOVEMENT-LEVEL VARAIYA (2013 EQ. 21) & GREGOIRE (2015 ALG. 1)
    # 3 real OSM cities (SLC 501-520, Paris 501-520, Barcelona 601-620) x {0%, 20% bypass}
    # x {Baseline_Fixed, Varaiya_Exact, Varaiya_IncAware_Exact, Gregoire_Exact, Gregoire_IncAware_Exact}
    # + SLC directional {Varaiya_IncAware_Exact_Dir, Gregoire_IncAware_Exact_Dir} at 0% bypass!
    # ==================================================================================
    city_cfgs = [
        ("slc", "slc_700e_sb_osm", [("s1", "501-510"), ("s2", "511-520")]),
        ("paris", "paris_bsg_osm", [("s1", "501-510"), ("s2", "511-520")]),
        ("bcn", "barcelona_eixample_osm", [("s1", "601-610"), ("s2", "611-620")]),
    ]
    g_var = ["Baseline_Fixed", "Varaiya_2013_MP_Exact", "Varaiya_2013_MP_IncAware_Exact"]
    g_reg = ["Gregoire_2015_CA_BP_Exact", "Gregoire_2015_CA_BP_IncAware_Exact"]
    for ctag, scen, srngs in city_cfgs:
        for btag, bval, sm in (("b0", 0.0, "main_b0"), ("b1", 0.20, "div_b1_20")):
            for stag, srng in srngs:
                add_shard(f"v10_2a_{ctag}_{btag}_var_{stag}", "v10_2a_movement_mp", scen, sm, g_var, srng, bypass_frac=bval, workers=10)
                add_shard(f"v10_2a_{ctag}_{btag}_reg_{stag}", "v10_2a_movement_mp", scen, sm, g_reg, srng, bypass_frac=bval, workers=10)
    # SLC directional true movement-level pressure (0% bypass, N=20 seeds 501-520)
    for stag, srng in (("s1", "501-510"), ("s2", "511-520")):
        add_shard(
            f"v10_2a_slc_dir_{stag}", "v10_2a_movement_mp", "slc_700e_sb_osm", "dir_b0",
            ["Varaiya_2013_MP_IncAware_Exact_Dir", "Gregoire_2015_CA_BP_IncAware_Exact_Dir"],
            srng, bypass_frac=0.0, workers=10,
        )

    # ==================================================================================
    # V10-2B: STRICTLY MATCHED-POLICY, MATCHED-PARAMETER, MATCHED-BYPASS BREAK-EVEN PPV
    # SLC 700 East, N=20 seeds (501-520):
    #   (i)  dur=0 (incident-free false alarm, alert_dur=360 s, div_on=0) — compares ALL policies!
    #   (ii) dur=120 s & dur=180 s (REAL short incidents, both 0% & 20% bypass with div_on=1!)
    #   (iii) dur=360 s (REAL propagating incidents, full matched grid for TP gain G_TP!)
    # ==================================================================================
    scen_s = "slc_700e_sb_osm"
    # (i) Incident-free false alarms (dur=0, alert_dur=360 s, div_on=0 -> identical normal-day demand!)
    add_shard("v10_2b_d0_base", "v10_2b_matched_ppv", scen_s, "d0_fa_b0", ["Baseline_Fixed"], "501-520", bypass_frac=0.0, inc_enabled=0, false_alarm_trigger=0, inc_dur_s=0, alert_dur_s=360, div_on=0, workers=10)
    add_shard("v10_2b_d0_froz_1", "v10_2b_matched_ppv", scen_s, "d0_fa_b0", ["Upstream_FixedHold", "SA_WH"], "501-520", bypass_frac=0.0, inc_enabled=0, false_alarm_trigger=1, inc_dur_s=0, alert_dur_s=360, div_on=0, param_tag="frozen", workers=10)
    add_shard("v10_2b_d0_froz_2", "v10_2b_matched_ppv", scen_s, "d0_fa_b0", ["SA_WH_Dir"], "501-520", bypass_frac=0.0, inc_enabled=0, false_alarm_trigger=1, inc_dur_s=0, alert_dur_s=360, div_on=0, param_tag="frozen", workers=10)
    add_shard("v10_2b_d0_devcal", "v10_2b_matched_ppv", scen_s, "d0_fa_b0", ["SA_WH", "SA_WH_Dir"], "501-520", bypass_frac=0.0, inc_enabled=0, false_alarm_trigger=1, inc_dur_s=0, alert_dur_s=360, div_on=0, param_tag="devcal", sawh_rho_hi=0.80, sawh_hold_scale=1.00, workers=10)

    # Also dur=0 with div_on=1 & bypass=0.20 (matched route choice if alert triggers 20% diversion on both base & metered!)
    add_shard("v10_2b_d0_b1_base", "v10_2b_matched_ppv", scen_s, "d0_fa_b1", ["Baseline_Fixed"], "501-520", bypass_frac=0.20, inc_enabled=0, false_alarm_trigger=0, inc_dur_s=0, alert_dur_s=360, div_on=1, workers=10)
    add_shard("v10_2b_d0_b1_froz", "v10_2b_matched_ppv", scen_s, "d0_fa_b1", ["Upstream_FixedHold", "SA_WH", "SA_WH_Dir"], "501-520", bypass_frac=0.20, inc_enabled=0, false_alarm_trigger=1, inc_dur_s=0, alert_dur_s=360, div_on=1, param_tag="frozen", workers=10)
    add_shard("v10_2b_d0_b1_devcal", "v10_2b_matched_ppv", scen_s, "d0_fa_b1", ["SA_WH", "SA_WH_Dir"], "501-520", bypass_frac=0.20, inc_enabled=0, false_alarm_trigger=1, inc_dur_s=0, alert_dur_s=360, div_on=1, param_tag="devcal", sawh_rho_hi=0.80, sawh_hold_scale=1.00, workers=10)

    # (ii) REAL short incidents (dur=120 s & dur=180 s) & (iii) REAL propagating incidents (dur=360 s)
    # Full matched 2x{0%, 20%} bypass x {Baseline_Fixed, Upstream_FixedHold, SA_WH(frozen), SA_WH_Dir(frozen), SA_WH(devcal), SA_WH_Dir(devcal)}
    for dur in (120, 180, 360):
        for btag, bval in (("b0", 0.0), ("b1", 0.20)):
            sm = f"d{dur}_{btag}"
            add_shard(f"v10_2b_{sm}_g1", "v10_2b_matched_ppv", scen_s, sm, ["Baseline_Fixed", "Upstream_FixedHold"], "501-520", bypass_frac=bval, inc_enabled=1, inc_dur_s=dur, div_on=1 if bval > 0 else 0, param_tag="frozen", workers=10)
            add_shard(f"v10_2b_{sm}_g2", "v10_2b_matched_ppv", scen_s, sm, ["SA_WH", "SA_WH_Dir"], "501-520", bypass_frac=bval, inc_enabled=1, inc_dur_s=dur, div_on=1 if bval > 0 else 0, param_tag="frozen", workers=10)
            add_shard(f"v10_2b_{sm}_g3", "v10_2b_matched_ppv", scen_s, sm, ["SA_WH", "SA_WH_Dir"], "501-520", bypass_frac=bval, inc_enabled=1, inc_dur_s=dur, div_on=1 if bval > 0 else 0, param_tag="devcal", sawh_rho_hi=0.80, sawh_hold_scale=1.00, workers=10)

    return shards, manifest


def run_ssh(cmd: str) -> str:
    r = subprocess.run([
        "ssh", "-o", "ConnectTimeout=15", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=no",
        "-i", SSH_KEY, "-o", f"ProxyCommand={PROXY_CMD}", "-o", "IdentitiesOnly=yes",
        HPC_HOST, cmd,
    ], capture_output=True, text=True, check=True)
    return r.stdout


def run_scp(local_p: Path, remote_p: str) -> None:
    subprocess.run([
        "scp", "-o", "ConnectTimeout=15", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=no",
        "-i", SSH_KEY, "-o", f"ProxyCommand={PROXY_CMD}", "-o", "IdentitiesOnly=yes",
        str(local_p), f"{HPC_HOST}:{remote_p}",
    ], check=True)


def main() -> int:
    git_sha = get_git_head()
    shards, manifest = build_shards(git_sha)
    keys = [
        (r["suite"], r["scenario"], r["submode"], r["param_tag"], r["policy"], r["bypass_frac"], r["inc_enabled"], r["false_alarm_trigger"], r["inc_dur_s"], r["diversion_window_active"], r["seed"])
        for r in manifest
    ]
    assert len(keys) == len(set(keys)), f"Duplicate keys in V10-2 manifest: {len(keys)} vs {len(set(keys))}"
    assert sum(s["n_runs"] for s in shards) == len(manifest)

    man_dir = ROOT / "artifacts/remote_evidence/v10_closure_20261205/manifests"
    man_dir.mkdir(parents=True, exist_ok=True)
    man_p = man_dir / "v10_r2_expected_manifest.jsonl"
    man_p.write_text("\n".join(json.dumps(r) for r in manifest) + "\n", encoding="utf-8", newline="\n")
    print(f"V10-2 manifest built: {len(manifest)} unique runs across {len(shards)} shards.")

    # Normalize LF & stage fresh v10_sumo_stage on HPC NFS
    wp = ROOT / "scripts/remote/v10_closure/run_v10_r2_movement_and_ppv_worker.py"
    wp.write_bytes(wp.read_bytes().replace(b"\r\n", b"\n"))
    run_ssh(
        f"mkdir -p {REMOTE_STAGE}/scripts {REMOTE_STAGE}/nets {REMOTE_STAGE}/manifests {REMOTE_RES} "
        f"{REMOTE_STAGE}/results_r3_c1 {REMOTE_STAGE}/results_r3_c3 {REMOTE_STAGE}/results_r3_shifts {REMOTE_STAGE}/outputs && "
        f"cp -n {REMOTE_V8_STAGE}/nets/*.net.xml {REMOTE_NETS}/ && "
        f"cp -n {REMOTE_V8_STAGE}/scripts/run_v8_r3_faithful_sumo_worker.py {REMOTE_STAGE}/scripts/"
    )
    run_scp(wp, REMOTE_WORKER)
    run_scp(man_p, f"{REMOTE_STAGE}/manifests/v10_r2_expected_manifest.jsonl")
    print("Staged V10-2 worker, v8 library, nets & expected manifest onto HPC NFS.")

    done_ls = run_ssh(f"ls -1 {REMOTE_RES}/*.json 2>/dev/null || true")
    done_names = {Path(ln.strip()).name for ln in done_ls.splitlines() if ln.strip()}
    print(f"Already done V10-2 shards: {len(done_names)} / {len(shards)}")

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
            "--ram-mb", "4096",
            "--project", "v10_closure",
            "--signature", f"NaturePaper_PINN_ST/{sh['shard_id']}",
            "--description", f"v10.0 Stage V10-2 shard {sh['shard_id']} ({sh['n_runs']} runs)",
            "--cwd", REMOTE_STAGE,
            "--cmd", sh["cmd"],
        ]
        for nd in ALLOWED_NODES:
            args += ["--allowed-node", nd]
        r = subprocess.run(args, capture_output=True, text=True, check=True)
        out_line = (r.stdout or "").strip().splitlines()[0] if (r.stdout or "").strip() else ""
        tid = out_line.split()[1] if out_line.startswith("submitted ") else "unknown"
        submitted.append({"shard_id": sh["shard_id"], "task_id": tid, "n_runs": sh["n_runs"], "out_json": sh["out_json"]})
    print(f"Submitted {len(submitted)} V10-2 shards via scheduleurm.")

    disp = subprocess.run([SCHED_CMD, "dispatch"], capture_output=True, text=True)
    print("Dispatch RC=", disp.returncode, (disp.stdout or "").strip()[:500])

    (man_dir / "v10_r2_submitted_shards.json").write_text(json.dumps({
        "git_commit": git_sha,
        "total_manifest_runs": len(manifest),
        "total_shards": len(shards),
        "submitted": submitted,
    }, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

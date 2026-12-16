#!/usr/bin/env python3
"""Read-only extraction of:
  1. Exact 20-history paired time x approach interaction statistics and terminal-slot (slot 4)
     vs non-terminal-slot (slots 1-3) single-probe splits from existing archived v14_merged
     per-history shards on HPC NFS (ZERO new SUMO simulations).
  2. Exact per-seed (80/80) and per-event (200/200) Paris Baseline_Fixed parity audit between
     archived v10/v10_1 shards on HPC NFS and v20 shards on gpu1 (ZERO new SUMO simulations).

Outputs:
  artifacts/remote_evidence/v21_closure_20261215/v21_time_approach_interaction_audit.json
"""
from __future__ import annotations

import base64
import json
import math
import subprocess
from pathlib import Path
from typing import Any

import numpy as np
from scipy import stats

REPO_ROOT = Path(__file__).resolve().parents[2]
V14_LOCAL_SUMMARY = REPO_ROOT / "artifacts/remote_evidence/v14_closure_20261208/v14_c1_same_ledger_time_and_spatial_decomp.json"
V20_LOCAL_SUMMARY = REPO_ROOT / "artifacts/remote_evidence/v20_closure_20261214/v20_paris_danton_fix_summary.json"
V20_69_MANIFEST = REPO_ROOT / "artifacts/remote_evidence/v21_closure_20261215/manifests/v20_paris_fix_complete_69_task_manifest.json"
OUT_JSON = REPO_ROOT / "artifacts/remote_evidence/v21_closure_20261215/v21_time_approach_interaction_audit.json"

SSH_BASE = [
    "ssh", "-n",
    "-o", "ConnectTimeout=20",
    "-o", "ServerAliveInterval=5",
    "-o", "ServerAliveCountMax=3",
    "-o", "BatchMode=yes",
]


def _run_remote_py(host_args: list[str], code: str, timeout_s: int = 90) -> dict[str, Any]:
    b64 = base64.b64encode(code.encode("utf-8")).decode("ascii")
    inner = f"python3 -c \"import base64; exec(base64.b64decode('{b64}').decode())\""
    cmd = SSH_BASE + host_args + [inner]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s)
    if p.returncode != 0:
        raise RuntimeError(f"Remote command failed (rc={p.returncode}):\nSTDOUT:\n{p.stdout}\nSTDERR:\n{p.stderr}")
    return json.loads(p.stdout)


def _paired_stats(vals: list[float], label: str, exploratory: bool = False) -> dict[str, Any]:
    arr = np.asarray(vals, dtype=float)
    n = len(arr)
    mean = float(np.mean(arr))
    sd = float(np.std(arr, ddof=1)) if n > 1 else 0.0
    se = sd / math.sqrt(n) if n > 1 else 0.0
    t_crit = float(stats.t.ppf(0.975, df=n - 1)) if n > 1 else float("nan")
    ci_lo = mean - t_crit * se if n > 1 else mean
    ci_hi = mean + t_crit * se if n > 1 else mean
    t_stat = mean / se if se > 0 else float("nan")
    t_p = float(2.0 * stats.t.sf(abs(t_stat), df=n - 1)) if se > 0 and n > 1 else 1.0

    nz = arr[np.abs(arr) > 1e-12]
    if len(nz) > 0:
        try:
            w_res = stats.wilcoxon(nz, alternative="two-sided", method="exact")
        except TypeError:
            w_res = stats.wilcoxon(nz, alternative="two-sided", mode="exact")
        w_stat = float(w_res.statistic)
        w_p = float(w_res.pvalue)
    else:
        w_stat, w_p = 0.0, 1.0

    loo_means = [float(np.mean(np.delete(arr, i))) for i in range(n)] if n > 1 else [mean]
    return {
        "label": label,
        "inferential_tier": "exploratory_post_hoc" if exploratory else "descriptive_or_paired_check",
        "n_histories": n,
        "mean": round(mean, 6),
        "sd": round(sd, 6),
        "se": round(se, 6),
        "ci95_t": [round(ci_lo, 6), round(ci_hi, 6)],
        "t_stat": round(t_stat, 6) if math.isfinite(t_stat) else None,
        "t_p_two_sided": float(f"{t_p:.6g}"),
        "wilcoxon_stat": w_stat,
        "wilcoxon_p_exact_two_sided": float(f"{w_p:.6g}"),
        "median": round(float(np.median(arr)), 6),
        "iqr": [round(float(np.percentile(arr, 25)), 6), round(float(np.percentile(arr, 75)), 6)],
        "n_pos": int(np.sum(arr > 1e-12)),
        "n_neg": int(np.sum(arr < -1e-12)),
        "n_zero": int(np.sum(np.abs(arr) <= 1e-12)),
        "loo_mean_range": [round(min(loo_means), 6), round(max(loo_means), 6)],
        "ci_excludes_zero": bool((ci_lo > 0.0) or (ci_hi < 0.0)),
    }


def _extract_hpc_v14_and_v10_paris() -> dict[str, Any]:
    remote_code = r"""
import glob, json, os

base = '/home/zhengliang01/scheduleurm_work/v10_sumo_stage'
c1_dir = os.path.join(base, 'results_v14', 'v14_merged', 'c1_same_ledger')
files = sorted(glob.glob(os.path.join(c1_dir, '*.json')))

strata_data = {}
for fp in files:
    d = json.load(open(fp, 'r', encoding='utf-8'))
    st = d['stratum']
    tid = int(d['traj_id'])
    strata_data.setdefault(st, {})
    for pair_name, shifts in d['pairs'].items():
        strata_data[st].setdefault(pair_name, {})
        # Average across 4 shifts per history (matches v14 summary exact shift-average unit)
        n_sh = len(shifts)
        def _avg(fn):
            return sum(fn(s) for s in shifts) / float(n_sh)

        cls_keys = ['main_affected', 'crit_cross', 'upstream_cross', 'downstream_cross', 'main_opposing', 'bypass_diverted']
        cls_in = {k: _avg(lambda s, kk=k: float(s['sp_cls_in'].get(kk, 0.0))) for k in cls_keys}
        cls_post = {k: _avg(lambda s, kk=k: float(s['sp_cls_post'].get(kk, 0.0))) for k in cls_keys}

        # Collect per-probe details across shifts
        probes = []
        slot3_in_sum = 0.0
        slot3_post_sum = 0.0
        slot3_coh_post_sum = 0.0
        slot012_in_sum = 0.0
        slot012_post_sum = 0.0
        slot012_coh_post_sum = 0.0
        n_slot3_probes = 0
        n_slot012_probes = 0
        for s in shifts:
            for det in s.get('sp_rel_details', []):
                sl = int(det['slot'])
                rec = {
                    'traj_id': tid,
                    'shift_idx': int(s['shift_idx']),
                    'slot': sl,
                    't_issue': float(det['t_issue']),
                    't_hor': float(det['t_hor']),
                    'jpos_in': float(det['jpos_in']),
                    'jpos_post': float(det['jpos_post']),
                    'jpos_full': float(det['jpos_full']),
                    'coh_pre': float(det['coh_pre']),
                    'coh_in': float(det['coh_in']),
                    'coh_post': float(det['coh_post']),
                }
                probes.append(rec)
                if sl == 3:
                    n_slot3_probes += 1
                    slot3_in_sum += rec['jpos_in']
                    slot3_post_sum += rec['jpos_post']
                    slot3_coh_post_sum += rec['coh_post']
                else:
                    n_slot012_probes += 1
                    slot012_in_sum += rec['jpos_in']
                    slot012_post_sum += rec['jpos_post']
                    slot012_coh_post_sum += rec['coh_post']

        strata_data[st][pair_name][str(tid)] = {
            'traj_id': tid,
            'n_shifts': n_sh,
            'total_diff': _avg(lambda s: float(s['total_diff'])),
            'sp_jpos_in': _avg(lambda s: float(s['sp_jpos_in'])),
            'sp_jpos_post': _avg(lambda s: float(s['sp_jpos_post'])),
            'sp_jpos_full': _avg(lambda s: float(s['sp_jpos_full'])),
            'sp_cohort_pre': _avg(lambda s: float(s['sp_cohort_pre'])),
            'sp_cohort_in': _avg(lambda s: float(s['sp_cohort_in'])),
            'sp_cohort_post': _avg(lambda s: float(s['sp_cohort_post'])),
            'sp_cls_in': cls_in,
            'sp_cls_post': cls_post,
            'slot3_shift_avg_in': slot3_in_sum / float(n_sh),
            'slot3_shift_avg_post': slot3_post_sum / float(n_sh),
            'slot3_shift_avg_coh_post': slot3_coh_post_sum / float(n_sh),
            'slot012_shift_avg_in': slot012_in_sum / float(n_sh),
            'slot012_shift_avg_post': slot012_post_sum / float(n_sh),
            'slot012_shift_avg_coh_post': slot012_coh_post_sum / float(n_sh),
            'n_slot3_probes': n_slot3_probes,
            'n_slot012_probes': n_slot012_probes,
            'probes': probes,
        }

# Also extract old Paris Baseline_Fixed per-seed (results_r2) and per-event (results_v10_1/paris)
old_p10 = {}
for fp in sorted(glob.glob(os.path.join(base, 'results_r2', 'v10_2a_paris_*.json'))):
    d = json.load(open(fp, 'r', encoding='utf-8'))
    submode = d.get('submode', '')
    for r in d.get('runs', []):
        if r.get('policy') == 'Baseline_Fixed':
            key = f"{submode}_s{int(r['seed'])}"
            val = r.get('common_od_delay_vehh')
            if val is not None:
                old_p10[key] = float(val)

old_p10b = {}
for fp in sorted(glob.glob(os.path.join(base, 'results_v10_1', 'paris', 'v10_1_paris_*.json'))):
    d = json.load(open(fp, 'r', encoding='utf-8'))
    for r in d.get('runs', []):
        arm = r.get('arm', r.get('policy', ''))
        if int(r.get('inc_id', -1)) >= 201 and arm in ('Baseline_Fixed', ''):
            m = r.get('metrics', {})
            val = m.get('common_od_delay_vehh') if isinstance(m, dict) else None
            if val is not None:
                bk = f"b{int(round(float(r.get('bypass_frac', 0.0))*100))}"
                old_p10b[f"{bk}_e{int(r['inc_id'])}"] = float(val)

print(json.dumps({
    'n_c1_files': len(files),
    'strata': strata_data,
    'old_p10_count': len(old_p10),
    'old_p10': old_p10,
    'old_p10b_count': len(old_p10b),
    'old_p10b': old_p10b,
}))
"""
    host_args = [
        "-J", "scheduleurm-gpu1",
        "-i", "C:/Users/Liang/.ssh/id_ed25519",
        "-o", "IdentitiesOnly=yes",
        "zhengliang01@202.197.46.16",
    ]
    return _run_remote_py(host_args, remote_code, timeout_s=90)


def _extract_gpu1_v20_paris_baselines() -> dict[str, Any]:
    remote_code = r"""
import glob, json, os

base = '/home/erzhu419/scheduleurm_work/v20_paris_fix_stage/results_v20/v20_gpu1_r1'
out = {'base_dir': base, 'p10': {}, 'p10b': {}, 'n_p10_files': 0, 'n_p10b_files': 0}
for fp in sorted(glob.glob(os.path.join(base, 'p10', '*.json'))):
    out['n_p10_files'] += 1
    d = json.load(open(fp, 'r', encoding='utf-8'))
    sm = d.get('submode', '')
    for r in d.get('runs', []):
        if r.get('policy') == 'Baseline_Fixed':
            key = f"{r.get('submode', sm)}_s{int(r['seed'])}"
            out['p10'][key] = float(r['common_od_delay_vehh'])
for fp in sorted(glob.glob(os.path.join(base, 'p10b', '*.json'))):
    out['n_p10b_files'] += 1
    d = json.load(open(fp, 'r', encoding='utf-8'))
    for r in d.get('runs', []):
        if r.get('arm') == 'Baseline_Fixed':
            bk = f"b{int(round(float(r['bypass_frac'])*100))}"
            out['p10b'][f"{bk}_e{int(r['inc_id'])}"] = float(r['metrics']['common_od_delay_vehh'])
print(json.dumps(out))
"""
    return _run_remote_py(["scheduleurm-gpu1"], remote_code, timeout_s=45)


def main() -> None:
    print("Querying HPC archived v14_merged (60 shards) and old v10/v10_1 Paris baselines...")
    hpc = _extract_hpc_v14_and_v10_paris()
    assert hpc["n_c1_files"] == 60, f"Expected 60 c1 files, got {hpc['n_c1_files']}"
    print(f"  Loaded {hpc['n_c1_files']} v14_merged/c1_same_ledger shards from HPC NFS.")

    v14_local = json.loads(V14_LOCAL_SUMMARY.read_text(encoding="utf-8"))

    results: dict[str, Any] = {
        "schema_version": "v21.0",
        "zero_new_simulations": True,
        "source_hpc_dir": "/home/zhengliang01/scheduleurm_work/v10_sumo_stage/results_v14/v14_merged/c1_same_ledger",
        "n_source_shards": hpc["n_c1_files"],
        "strata": {},
    }

    for st in ["bcn1875_b0", "slc_b0", "slc_b20"]:
        results["strata"][st] = {}
        for pair_name in ["Mondrian_Aug_IPW20", "Mondrian_Cap_IPW20"]:
            hmap = hpc["strata"][st][pair_name]
            tids = sorted(int(k) for k in hmap.keys())
            assert tids == list(range(1, 21)), f"Missing histories in {st}/{pair_name}: {tids}"

            hist_rows = []
            all_probes = []
            for tid in tids:
                rec = hmap[str(tid)]
                in_main = rec["sp_cls_in"]["main_affected"]
                post_main = rec["sp_cls_post"]["main_affected"]
                in_crit = rec["sp_cls_in"]["crit_cross"]
                post_crit = rec["sp_cls_post"]["crit_cross"]
                in_upcr = rec["sp_cls_in"]["upstream_cross"]
                post_upcr = rec["sp_cls_post"]["upstream_cross"]
                in_dn = rec["sp_cls_in"]["downstream_cross"]
                post_dn = rec["sp_cls_post"]["downstream_cross"]

                d_main = post_main - in_main
                d_crit = post_crit - in_crit
                inter_I = d_main - d_crit
                in_crit_minus_main = in_crit - in_main
                post_main_minus_crit = post_main - post_crit

                hist_rows.append({
                    "traj_id": tid,
                    "total_diff": round(rec["total_diff"], 6),
                    "sp_jpos_in": round(rec["sp_jpos_in"], 6),
                    "sp_jpos_post": round(rec["sp_jpos_post"], 6),
                    "sp_jpos_full": round(rec["sp_jpos_full"], 6),
                    "post_minus_in_all": round(rec["sp_jpos_post"] - rec["sp_jpos_in"], 6),
                    "sp_cohort_pre": round(rec["sp_cohort_pre"], 6),
                    "sp_cohort_in": round(rec["sp_cohort_in"], 6),
                    "sp_cohort_post": round(rec["sp_cohort_post"], 6),
                    "in_main": round(in_main, 6),
                    "post_main": round(post_main, 6),
                    "in_crit": round(in_crit, 6),
                    "post_crit": round(post_crit, 6),
                    "in_upcr": round(in_upcr, 6),
                    "post_upcr": round(post_upcr, 6),
                    "in_dn": round(in_dn, 6),
                    "post_dn": round(post_dn, 6),
                    "delta_main_post_minus_in": round(d_main, 6),
                    "delta_crit_post_minus_in": round(d_crit, 6),
                    "interaction_I": round(inter_I, 6),
                    "in_crit_minus_main": round(in_crit_minus_main, 6),
                    "post_main_minus_crit": round(post_main_minus_crit, 6),
                    "n_slot3_probes": rec["n_slot3_probes"],
                    "n_slot012_probes": rec["n_slot012_probes"],
                    "slot3_shift_avg_in": round(rec["slot3_shift_avg_in"], 6),
                    "slot3_shift_avg_post": round(rec["slot3_shift_avg_post"], 6),
                    "slot3_shift_avg_coh_post": round(rec["slot3_shift_avg_coh_post"], 6),
                    "slot012_shift_avg_in": round(rec["slot012_shift_avg_in"], 6),
                    "slot012_shift_avg_post": round(rec["slot012_shift_avg_post"], 6),
                    "slot012_shift_avg_coh_post": round(rec["slot012_shift_avg_coh_post"], 6),
                })
                all_probes.extend(rec["probes"])

            # Hard parity assertion against local archived v14 summary
            ref_key = f"{pair_name}__minus__Aug_Censored"
            ref = v14_local["strata"][st][ref_key]
            comps = ref["components_vehh_per_shift"]
            checks = [
                ("total_diff", comps["total_diff"]["mean"]),
                ("sp_jpos_in", comps["sp_jpos_in"]["mean"]),
                ("sp_jpos_post", comps["sp_jpos_post"]["mean"]),
                ("sp_cohort_post", comps["sp_cohort_post"]["mean"]),
                ("in_main", ref["single_probe_by_class_in"]["main_affected"]["mean"]),
                ("post_main", ref["single_probe_by_class_post"]["main_affected"]["mean"]),
                ("in_crit", ref["single_probe_by_class_in"]["crit_cross"]["mean"]),
                ("post_crit", ref["single_probe_by_class_post"]["crit_cross"]["mean"]),
                ("in_upcr", ref["single_probe_by_class_in"]["upstream_cross"]["mean"]),
                ("post_upcr", ref["single_probe_by_class_post"]["upstream_cross"]["mean"]),
                ("in_dn", ref["single_probe_by_class_in"]["downstream_cross"]["mean"]),
                ("post_dn", ref["single_probe_by_class_post"]["downstream_cross"]["mean"]),
            ]
            max_err = 0.0
            for col, ref_val in checks:
                calc_mean = float(np.mean([r[col] for r in hist_rows]))
                err = abs(calc_mean - float(ref_val))
                max_err = max(max_err, err)
                assert err < 1e-4, f"Parity mismatch on {st}/{pair_name}/{col}: {calc_mean} vs {ref_val} (err={err})"

            # Terminal slot (slot 3 = slot 4 in 1-indexed) vs non-terminal slots (0,1,2 = slots 1-3)
            p_s3 = [p for p in all_probes if p["slot"] == 3]
            p_s012 = [p for p in all_probes if p["slot"] in (0, 1, 2)]

            def _probe_summary(plist: list[dict]) -> dict[str, Any]:
                if not plist:
                    return {"n_probes": 0}
                return {
                    "n_probes": len(plist),
                    "n_histories_with_probe": len(set(p["traj_id"] for p in plist)),
                    "mean_jpos_in": round(float(np.mean([p["jpos_in"] for p in plist])), 6),
                    "mean_jpos_post": round(float(np.mean([p["jpos_post"] for p in plist])), 6),
                    "mean_jpos_full": round(float(np.mean([p["jpos_full"] for p in plist])), 6),
                    "mean_coh_pre": round(float(np.mean([p["coh_pre"] for p in plist])), 6),
                    "mean_coh_in": round(float(np.mean([p["coh_in"] for p in plist])), 6),
                    "mean_coh_post": round(float(np.mean([p["coh_post"] for p in plist])), 6),
                    "n_probes_post_gt_0": int(sum(1 for p in plist if p["jpos_post"] > 0.0)),
                    "n_probes_post_gt_in": int(sum(1 for p in plist if p["jpos_post"] > p["jpos_in"])),
                    "sum_jpos_in_per_shift": round(sum(p["jpos_in"] for p in plist) / 80.0, 6),
                    "sum_jpos_post_per_shift": round(sum(p["jpos_post"] for p in plist) / 80.0, 6),
                    "sum_coh_post_per_shift": round(sum(p["coh_post"] for p in plist) / 80.0, 6),
                }

            contrasts = {
                "interaction_I_main_vs_crit": _paired_stats(
                    [r["interaction_I"] for r in hist_rows],
                    "(Post - In)_main - (Post - In)_crit",
                    exploratory=True,
                ),
                "in_window_crit_minus_main": _paired_stats(
                    [r["in_crit_minus_main"] for r in hist_rows],
                    "In_crit - In_main",
                    exploratory=True,
                ),
                "post_window_main_minus_crit": _paired_stats(
                    [r["post_main_minus_crit"] for r in hist_rows],
                    "Post_main - Post_crit",
                    exploratory=True,
                ),
                "main_post_minus_in": _paired_stats(
                    [r["delta_main_post_minus_in"] for r in hist_rows],
                    "Post_main - In_main",
                    exploratory=True,
                ),
                "crit_post_minus_in": _paired_stats(
                    [r["delta_crit_post_minus_in"] for r in hist_rows],
                    "Post_crit - In_crit",
                    exploratory=True,
                ),
                "all_approaches_post_minus_in": _paired_stats(
                    [r["post_minus_in_all"] for r in hist_rows],
                    "Post_all - In_all",
                    exploratory=False,
                ),
                "slot3_terminal_shift_avg_post": _paired_stats(
                    [r["slot3_shift_avg_post"] for r in hist_rows],
                    "Slot-4 (terminal, zero subsequent blockage) post-window delay per shift",
                    exploratory=True,
                ),
                "slot012_nonterminal_shift_avg_post": _paired_stats(
                    [r["slot012_shift_avg_post"] for r in hist_rows],
                    "Slots 1-3 (non-terminal) post-window delay per shift",
                    exploratory=True,
                ),
            }

            results["strata"][st][pair_name] = {
                "max_parity_err_vs_v14_summary": round(max_err, 9),
                "n_total_probes": len(all_probes),
                "terminal_vs_nonterminal_slots": {
                    "terminal_slot4_zero_subsequent_blockage": _probe_summary(p_s3),
                    "nonterminal_slots123": _probe_summary(p_s012),
                },
                "paired_20_history_contrasts": contrasts,
                "per_history_20": hist_rows,
            }

    # Check Paris per-seed / per-event fixed-timing parity between HPC v10/v10_1 and gpu1 v20
    print("Checking Paris Baseline_Fixed per-seed / per-event parity between HPC v10 and gpu1 v20...")
    gpu1_v20 = _extract_gpu1_v20_paris_baselines()
    p10_shared = sorted(set(hpc.get("old_p10", {}).keys()) & set(gpu1_v20.get("p10", {}).keys()))
    p10_diffs = [abs(hpc["old_p10"][k] - gpu1_v20["p10"][k]) for k in p10_shared]
    p10b_shared = sorted(set(hpc.get("old_p10b", {}).keys()) & set(gpu1_v20.get("p10b", {}).keys()))
    p10b_diffs = [abs(hpc["old_p10b"][k] - gpu1_v20["p10b"][k]) for k in p10b_shared]
    paris_parity: dict[str, Any] = {
        "hpc_old_p10_count": hpc.get("old_p10_count"),
        "gpu1_v20_p10_count": len(gpu1_v20.get("p10", {})),
        "p10_shared_per_seed_keys": len(p10_shared),
        "p10_max_abs_per_seed_diff_vehh": round(max(p10_diffs), 9) if p10_diffs else None,
        "p10_exact_zero_diff_count": sum(1 for d in p10_diffs if d == 0.0),
        "hpc_old_p10b_count": hpc.get("old_p10b_count"),
        "gpu1_v20_p10b_count": len(gpu1_v20.get("p10b", {})),
        "p10b_shared_per_event_keys": len(p10b_shared),
        "p10b_max_abs_per_event_diff_vehh": round(max(p10b_diffs), 9) if p10b_diffs else None,
        "p10b_exact_zero_diff_count": sum(1 for d in p10b_diffs if d == 0.0),
        "old_p10_sample_keys": sorted(hpc.get("old_p10", {}).keys())[:4],
        "new_p10_sample_keys": sorted(gpu1_v20.get("p10", {}).keys())[:4],
        "old_p10b_sample_keys": sorted(hpc.get("old_p10b", {}).keys())[:4],
        "new_p10b_sample_keys": sorted(gpu1_v20.get("p10b", {}).keys())[:4],
    }
    results["paris_baseline_parity_probe"] = paris_parity

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUT_JSON}")

    # Print key Barcelona results immediately
    bcn = results["strata"]["bcn1875_b0"]["Mondrian_Aug_IPW20"]
    print("\n=== KEY BARCELONA (Mondrian_Aug_IPW20, 20 paired histories) ===")
    print(f"Max parity err vs v14 summary: {bcn['max_parity_err_vs_v14_summary']}")
    print(f"Total probes: {bcn['n_total_probes']}")
    for k, v in bcn["paired_20_history_contrasts"].items():
        print(
            f"  {k:36s}: mean={v['mean']:+.4f}, 95%CI=[{v['ci95_t'][0]:+.4f}, {v['ci95_t'][1]:+.4f}], "
            f"t_p={v['t_p_two_sided']:.4g}, W_p={v['wilcoxon_p_exact_two_sided']:.4g}, "
            f"+/-/0={v['n_pos']}/{v['n_neg']}/{v['n_zero']}, LOO=[{v['loo_mean_range'][0]:+.4f}, {v['loo_mean_range'][1]:+.4f}]"
        )
    print("\n=== BARCELONA TERMINAL SLOT 4 vs SLOTS 1-3 ===")
    print(json.dumps(bcn["terminal_vs_nonterminal_slots"], indent=2))
    print("\n=== PARIS BASELINE PARITY PROBE ===")
    print(json.dumps(paris_parity, indent=2))


if __name__ == "__main__":
    main()

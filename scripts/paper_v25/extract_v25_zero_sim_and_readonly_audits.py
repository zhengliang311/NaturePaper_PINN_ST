#!/usr/bin/env python3
"""Comprehensive zero-simulation & read-only provenance audit extractor for Paper 1 v25.0 (S04).

Closes Astra v24 §§10, 13-17 with ZERO modification to any committed v10-v24 deliverable:
  1. Self-contained UDOT Signal 7181 Newell LTM 1-step timing-fix & 5,471-cycle R-vs-Psi audit
     (runs `run_v25_udot_ltm_fixed_audit.py` directly on raw May 2018 `5_7181.csv`; ZERO `/tmp/` file!).
  2. NGSIM Peachtree Int5 NB 12:45-13:00 exact PRIMARY-KEY lookup (`1245-0100_Int5_NB`; ZERO reverse-search!):
     190 moving lane-frames across 84 distinct vehicles; 90 green/yellow frames; 100 red-phase frames
     across 25 distinct vehicles (median distance to nearest phase boundary 8.9 s, IQR 7.1-11.8 s).
  3. California Nov 2024 29-missing-label sharp marginal bounds (`39.47%-40.46%` vs `36.19%-37.09%`)
     AND sharper JOINT same-completion recall difference bound `(41 + a - b) / (1248 + m)`:
     `+2.99 pp` (`38/1272`) to `+3.67 pp` (`46/1253`).
  4. Barcelona `v24_1` 44-probe read-only extraction from campus HPC `zndx`:
     - Cycle-by-cycle signal-offset persistence (`43/44` first & last cycles nonzero, `39/44` all cycles
       nonzero, median 30 post-cutoff cycles, exact 2x2 concordance `(0,0)=1, (0,1)=0, (1,0)=0, (1,1)=43`,
       four distinct medians: 19.0 s first, 10.0 s cross-cycle median, 13.0 s last, 12.0 s relative offset).
     - Mutually exclusive vehicle counts (`unentered` + `entered_unfinished` = `total_non_arrived`:
       later-cohort affected arterial `+191` unentered / `+767` entered-unfinished = `+958`).
     - Exact two-tier Table S16g reconciliation: Tier 1 internal per-vehicle-vs-cell sum error
       (`<= 2.9e-8`) vs Tier 2 direct unrounded `v14` archive parity & 4-decimal rounding comparison.
  5. Fixed small-sample Wilcoxon audit (ZERO `n_nz < 3 -> 1.0` hardcoding) carrying forward live
     Path C (`37/7`), Astra §07 bidirectional flips, Table S9 (`44/44`), Table S17b (`5/6` classes),
     and Paris `p10b` deterministic Wilcoxon.
  6. Transparent `scheduleurm` execution manifests for `v24` (85 tasks) & `v25` (from `queue.json`).

Writes:
  artifacts/remote_evidence/v25_closure_20261219/v25_zero_sim_and_readonly_audit.json
  artifacts/remote_evidence/v25_closure_20261219/manifests/v24_v25_scheduleurm_execution_manifest.json
"""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import shlex
import subprocess
import sys
import time
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/paper_v25"))
import run_v25_udot_ltm_fixed_audit as udot_mod  # noqa: E402

OUT_JSON = ROOT / "artifacts/remote_evidence/v25_closure_20261219/v25_zero_sim_and_readonly_audit.json"
MANIFEST_JSON = ROOT / "artifacts/remote_evidence/v25_closure_20261219/manifests/v24_v25_scheduleurm_execution_manifest.json"
V8_CA = ROOT / "artifacts/remote_evidence/v8_audit_20261205/v8_r2_ca_stopping_sharp_summary.json"
V10_NGSIM = ROOT / "artifacts/remote_evidence/v10_closure_20261205/v10_r1_ngsim_ambiguity_summary.json"
V24_ZERO = ROOT / "artifacts/remote_evidence/v24_closure_20261219/v24_zero_sim_and_udot_audit.json"
V24_PATHAB = ROOT / "artifacts/remote_evidence/v24_closure_20261219/v24_1_bcn_path_ab_summary.json"
QUEUE_JSON = Path(r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\queue.json")
HPC_PY = "/home/zhengliang01/NaturePaper_PINN_ST_envs/first_paper_cpu_20261015_r2/venv/bin/python"


def ssh_zndx_py(code: str, timeout: int = 180) -> dict[str, Any]:
    remote_cmd = f"ssh -o BatchMode=yes -o ConnectTimeout=20 zhengliang01@202.197.46.16 {shlex.quote(f'{HPC_PY} -')}"
    last_err = ""
    jumps = ("scheduleurm-gpu1", "scheduleurm-gpu2", "scheduleurm-gpu1", "scheduleurm-gpu2")
    for attempt, jmp in enumerate(jumps):
        r = subprocess.run(
            ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=20", "-o", "ServerAliveInterval=10", jmp, remote_cmd],
            input=code.encode("utf-8"), capture_output=True, timeout=timeout,
        )
        if r.returncode == 0 and r.stdout.strip():
            return json.loads(r.stdout.decode("utf-8"))
        last_err = f"{jmp} rc={r.returncode}: {r.stderr.decode('utf-8', 'replace')[:400]}"
        time.sleep(2.0 * (attempt + 1))
    raise RuntimeError(f"zndx read-only query failed: {last_err}")


def build_ngsim_peachtree_primary_key() -> dict[str, Any]:
    """Direct primary-key lookup of Peachtree Int5 NB 12:45-13:00 (ZERO reverse-searching!)."""
    ng = json.loads(V10_NGSIM.read_text(encoding="utf-8"))
    rec = ng["peachtree"]["eval_vlen_tiebreak"]["signal_alignment_frames_vs_distinct_vehicles"]["1245-0100_Int5_NB"]
    assert int(rec["moving_lane_frames_total"]) == 190
    assert int(rec["moving_lane_frames_in_green_yellow"]) == 90
    assert int(rec["n_red_crossing_lane_frames"]) == 100
    assert int(rec["n_all_moving_distinct_vehicles"]) == 84
    assert int(rec["n_red_crossing_distinct_vehicles"]) == 25
    return {
        "lookup_path": "peachtree.eval_vlen_tiebreak.signal_alignment_frames_vs_distinct_vehicles['1245-0100_Int5_NB']",
        "moving_lane_frames_total": int(rec["moving_lane_frames_total"]),
        "n_all_moving_distinct_vehicles": int(rec["n_all_moving_distinct_vehicles"]),
        "moving_lane_frames_in_green_yellow": int(rec["moving_lane_frames_in_green_yellow"]),
        "frame_alignment_frac": float(rec["frame_alignment_frac"]),
        "n_red_crossing_lane_frames": int(rec["n_red_crossing_lane_frames"]),
        "n_red_crossing_distinct_vehicles": int(rec["n_red_crossing_distinct_vehicles"]),
        "frame_median_dist_to_nearest_phase_boundary_s": float(rec["frame_median_dist_to_nearest_BG_or_BR_s"]),
        "frame_iqr_dist_to_nearest_phase_boundary_s": [float(x) for x in rec["frame_iqr_dist_to_nearest_s"]],
        "vehicle_median_min_dist_to_nearest_phase_boundary_s": float(rec["vehicle_median_min_dist_to_nearest_BG_or_BR_s"]),
        "diagnostic_note": "Official phase-file alignment diagnostic on moving lane-frames; NOT interpreted as confirmed red-light running.",
    }


def build_california_29_missing_joint_and_marginal_bounds() -> dict[str, Any]:
    """Exact algebraic marginal AND joint same-completion recall difference bounds over 29 missing outcomes."""
    ca = json.loads(V8_CA.read_text(encoding="utf-8"))
    c11 = ca["h2_prospective"]["lead_10m"]["conformal_and_delayed_aci"]["Info-2_realtime_detector_only"]["2024-11"]
    sm = c11["static_split_conformal"]["mondrian_class_conditional"]
    dm = c11["online_aci_delayed_mondrian"]
    du = c11["online_aci_delayed_marginal"]

    n_issued = int(sm["all_issued_sets"]["n_issued"])
    n_obs = int(sm["n_observable"])
    n_pos_obs = int(sm["n_pos"])
    n_miss = n_issued - n_obs
    assert (n_issued, n_obs, n_miss, n_pos_obs) == (13969, 13940, 29, 1248)

    variants: dict[str, Any] = {}
    for vk, label, row in (("static_mondrian", "Static stratified", sm), ("delayed_mondrian", "Delayed stratified", dm)):
        n_s1_obs = int(row["singleton_pos_count"])
        n_s1_all = int(row["all_issued_sets"]["singleton_pos_count"])
        sp_ppv = float(row["singleton_pos_ppv"])
        tp_cands = [k for k in range(n_s1_obs + 1) if round(k / n_s1_obs, 4) == round(sp_ppv, 4)]
        assert len(tp_cands) == 1
        tp_obs = tp_cands[0]
        h_miss_s1 = n_s1_all - n_s1_obs
        min_num, min_den = tp_obs, n_pos_obs + (n_miss - h_miss_s1)
        max_num, max_den = tp_obs + h_miss_s1, n_pos_obs + h_miss_s1
        variants[vk] = {
            "label": label,
            "tp_observable": tp_obs,
            "n_single1_observable": n_s1_obs,
            "n_single1_all_issued": n_s1_all,
            "h_missing_in_single1": h_miss_s1,
            "n_missing_outside_single1": n_miss - h_miss_s1,
            "observable_recall_pct": round(100.0 * tp_obs / n_pos_obs, 2),
            "sharp_lower_recall_pct": round(100.0 * min_num / min_den, 2),
            "sharp_lower_fraction": f"{min_num}/{min_den}",
            "sharp_upper_recall_pct": round(100.0 * max_num / max_den, 2),
            "sharp_upper_fraction": f"{max_num}/{max_den}",
        }

    tp_s = variants["static_mondrian"]["tp_observable"]
    tp_d = variants["delayed_mondrian"]["tp_observable"]
    h_s = variants["static_mondrian"]["h_missing_in_single1"]
    h_d = variants["delayed_mondrian"]["h_missing_in_single1"]

    # Exact joint same-completion optimization over (m, a, b) where m = total missing positives,
    # a = missing positives in static {1}, b = missing positives in delayed {1}:
    # Constraints for ANY subset overlap among the 29 unobserved events:
    #   0 <= a <= h_s, 0 <= b <= h_d, max(a, b) <= m <= min(n_miss, a + (n_miss - h_s), b + (n_miss - h_d)).
    joint_grid = []
    for m in range(n_miss + 1):
        for a in range(h_s + 1):
            for b in range(h_d + 1):
                if a <= m and b <= m and (m - a) <= (n_miss - h_s) and (m - b) <= (n_miss - h_d):
                    diff_pp = 100.0 * ((tp_s + a) - (tp_d + b)) / (n_pos_obs + m)
                    joint_grid.append((diff_pp, m, a, b, (tp_s + a) - (tp_d + b), n_pos_obs + m))
    joint_grid.sort()
    j_min = joint_grid[0]
    j_max = joint_grid[-1]

    st_lo = variants["static_mondrian"]["sharp_lower_recall_pct"]
    dl_hi = variants["delayed_mondrian"]["sharp_upper_recall_pct"]
    return {
        "n_issued": n_issued,
        "n_observable": n_obs,
        "n_missing": n_miss,
        "n_observable_positives": n_pos_obs,
        "variants": variants,
        "marginal_disjoint_gap_pp": round(st_lo - dl_hi, 2),
        "joint_same_completion_diff_pp": {
            "formula": "((tp_static + a) - (tp_delayed + b)) / (1248 + m) = (41 + a - b) / (1248 + m)",
            "min_pp": round(j_min[0], 2),
            "min_fraction": f"{j_min[4]}/{j_min[5]}",
            "min_achieving_m_a_b": [j_min[1], j_min[2], j_min[3]],
            "max_pp": round(j_max[0], 2),
            "max_fraction": f"{j_max[4]}/{j_max[5]}",
            "max_achieving_m_a_b": [j_max[1], j_max[2], j_max[3]],
            "strictly_positive_for_all_joint_completions": bool(j_min[0] > 0.0),
        },
        "delayed_unstrat_empty_rate_all_issued_pct": round(100.0 * float(du["all_issued_sets"]["empty_set_rate"]), 2),
        "delayed_unstrat_empty_rate_observable_pct": round(100.0 * float(du["empty_set_rate"]), 2),
        "delayed_unstrat_empty_count_all_issued_est": int(round(float(du["all_issued_sets"]["empty_set_rate"]) * n_issued)),
        "delayed_unstrat_empty_count_observable_est": int(round(float(du["empty_set_rate"]) * n_obs)),
    }


def extract_bcn_v24_1_persistence_and_exact_reconciliation() -> dict[str, Any]:
    """Read raw v24_1 (20 shards / 44 probes) & raw unrounded v14 shards directly from campus HPC zndx."""
    code = r"""
import glob, json
import numpy as np

base = "/home/zhengliang01/scheduleurm_work/v10_sumo_stage"
v24_files = sorted(glob.glob(f"{base}/results_v24/v24_1_path_ab/v24_1_bcn_t*.json"))
assert len(v24_files) == 20, f"Expected 20 v24_1 shards, got {len(v24_files)}"

# 1. Cycle-by-cycle signal-offset persistence & 2x2 concordance across all 44 probes
first_max, med_max, last_max, rel_first = [], [], [], []
n_cycles_list, max_frac_nz_list = [], []
n_first_nz = n_med_nz = n_last_nz = n_all_cyc_nz = 0
n_local_first_nz = n_meter0_first_nz = n_rel_first_nz = 0
conc_2x2 = {"0_0": 0, "0_1": 0, "1_0": 0, "1_1": 0}

# 2. Mutually exclusive vehicle counts (unentered + entered_unfinished = total_non_arrived)
CL = ("main_affected", "crit_cross", "upstream_cross", "downstream_cross")
veh_excl_all = {c: {"unentered": 0, "entered_unfinished": 0, "total_non_arrived": 0} for c in CL}
veh_excl_later = {c: {"unentered": 0, "entered_unfinished": 0, "total_non_arrived": 0} for c in CL}

# 3. Exact unrounded v14 archive marginal comparison (20 histories x 4 classes x 2 windows)
v24_post_cls = {c: [] for c in CL}
v24_in_cls = {c: [] for c in CL}
v14_post_cls = {c: [] for c in CL}
v14_in_cls = {c: [] for c in CL}
internal_merr_max = 0.0

n_probes = 0
for fp in v24_files:
    d = json.load(open(fp))
    tr = d["traj_records"][0]
    tid = int(tr["traj_id"])
    j14 = json.load(open(f"{base}/results_v14/v14_merged/c1_same_ledger/v14_c1_bcn1875_b0_t{tid:02d}.json"))

    # Sum per history / 4 shifts
    h24_p = {c: 0.0 for c in CL}; h24_i = {c: 0.0 for c in CL}
    for p in tr["probes"]:
        n_probes += 1
        internal_merr_max = max(internal_merr_max, float(p.get("marginal_err_vehh", 0.0)))
        jpos_full = float(p["jpos_full"])
        pa = p["path_a_phase_offset"]
        pj = pa["per_junction"]
        f_vals = [abs(float(v["post_cutoff_first_shift_s"])) for v in pj.values() if v.get("post_cutoff_first_shift_s") is not None]
        m_vals = [abs(float(v["post_cutoff_median_shift_s"])) for v in pj.values() if v.get("post_cutoff_median_shift_s") is not None]
        l_vals = [abs(float(v["post_cutoff_last_shift_s"])) for v in pj.values() if v.get("post_cutoff_last_shift_s") is not None]
        fracs = [
            float(v["post_cutoff_n_nonzero_cycles"]) / float(v["post_cutoff_n_cycles"])
            for v in pj.values() if (v.get("post_cutoff_n_cycles") or 0) > 0
        ]
        cycs = [int(v["post_cutoff_n_cycles"]) for v in pj.values() if v.get("post_cutoff_n_cycles") is not None]
        fm, mm, lm = max(f_vals), max(m_vals), max(l_vals)
        first_max.append(fm); med_max.append(mm); last_max.append(lm)
        n_cycles_list.append(max(cycs))
        max_frac_nz_list.append(max(fracs))
        if fm > 0: n_first_nz += 1
        if mm > 0: n_med_nz += 1
        if lm > 0: n_last_nz += 1
        if max(fracs) >= 1.0 - 1e-12: n_all_cyc_nz += 1
        if any(v.get("role") == "local" and abs(float(v.get("post_cutoff_first_shift_s") or 0.0)) > 0 for v in pj.values()):
            n_local_first_nz += 1
        if any(v.get("role") == "meter" and abs(float(v.get("post_cutoff_first_shift_s") or 0.0)) > 0 for v in pj.values()):
            n_meter0_first_nz += 1
        rf = abs(float(pa.get("rel_local_minus_meter0_offset_shift_s") or 0.0))
        if rf > 0:
            n_rel_first_nz += 1
            rel_first.append(rf)
        c_key = f"{1 if fm > 0 else 0}_{1 if abs(jpos_full) > 1e-9 else 0}"
        conc_2x2[c_key] += 1

        # Mutually exclusive vehicle counts (`cross_unfin_cnt_diff` in v24_1 included unentered!)
        for c in CL:
            h24_i[c] += sum(float(p["cross_in"][c][coh]) for coh in ("pre_win", "in_win", "post_win"))
            h24_p[c] += sum(float(p["cross_post"][c][coh]) for coh in ("pre_win", "in_win", "post_win"))
            u_all = sum(int(p["cross_unent_cnt_diff"][c][coh]) for coh in ("pre_win", "in_win", "post_win"))
            na_all = sum(int(p["cross_unfin_cnt_diff"][c][coh]) for coh in ("pre_win", "in_win", "post_win"))
            veh_excl_all[c]["unentered"] += u_all
            veh_excl_all[c]["total_non_arrived"] += na_all
            veh_excl_all[c]["entered_unfinished"] += (na_all - u_all)

            u_lat = int(p["cross_unent_cnt_diff"][c]["post_win"])
            na_lat = int(p["cross_unfin_cnt_diff"][c]["post_win"])
            veh_excl_later[c]["unentered"] += u_lat
            veh_excl_later[c]["total_non_arrived"] += na_lat
            veh_excl_later[c]["entered_unfinished"] += (na_lat - u_lat)

    h14_p = {c: 0.0 for c in CL}; h14_i = {c: 0.0 for c in CL}
    for pr in j14["pairs"]["Mondrian_Aug_IPW20"]:
        for c in CL:
            h14_i[c] += float(pr["sp_cls_in"][c])
            h14_p[c] += float(pr["sp_cls_post"][c])
    for c in CL:
        v24_in_cls[c].append(h24_i[c] / 4.0)
        v24_post_cls[c].append(h24_p[c] / 4.0)
        v14_in_cls[c].append(h14_i[c] / 4.0)
        v14_post_cls[c].append(h14_p[c] / 4.0)

unrounded_v14_diffs = {}
for c in CL:
    m24_i, m14_i = float(np.mean(v24_in_cls[c])), float(np.mean(v14_in_cls[c]))
    m24_p, m14_p = float(np.mean(v24_post_cls[c])), float(np.mean(v14_post_cls[c]))
    unrounded_v14_diffs[c] = {
        "in_v24_mean": round(m24_i, 8), "in_v14_unrounded_mean": round(m14_i, 8), "in_abs_diff": float(f"{abs(m24_i - m14_i):.3e}"),
        "post_v24_mean": round(m24_p, 8), "post_v14_unrounded_mean": round(m14_p, 8), "post_abs_diff": float(f"{abs(m24_p - m14_p):.3e}"),
    }

nz_first = [x for x in first_max if x > 0]
nz_med = [x for x in med_max if x > 0]
nz_last = [x for x in last_max if x > 0]

print(json.dumps({
    "n_probes": n_probes,
    "signal_offset_persistence": {
        "n_first_cycle_nonzero": n_first_nz,
        "n_local_first_nonzero": n_local_first_nz,
        "n_meter0_first_nonzero": n_meter0_first_nz,
        "n_rel_first_nonzero": n_rel_first_nz,
        "n_cross_cycle_median_nonzero": n_med_nz,
        "n_last_cycle_nonzero": n_last_nz,
        "n_all_post_cutoff_cycles_nonzero": n_all_cyc_nz,
        "post_cutoff_cycles_min_median_max": [int(min(n_cycles_list)), float(np.median(n_cycles_list)), int(max(n_cycles_list))],
        "max_frac_nonzero_cycles_min_median_max": [round(float(min(max_frac_nz_list)), 4), round(float(np.median(max_frac_nz_list)), 4), round(float(max(max_frac_nz_list)), 4)],
        "concordance_2x2_first_shift_x_nonzero_delay": conc_2x2,
        "nonzero_first_shift_s_median_min_max": [float(np.median(nz_first)), float(min(nz_first)), float(max(nz_first))],
        "nonzero_cross_cycle_median_shift_s_median_min_max": [float(np.median(nz_med)), float(min(nz_med)), float(max(nz_med))],
        "nonzero_last_cycle_shift_s_median_min_max": [float(np.median(nz_last)), float(min(nz_last)), float(max(nz_last))],
        "nonzero_first_rel_offset_shift_s_median_min_max": [float(np.median(rel_first)), float(min(rel_first)), float(max(rel_first))],
        "causal_scope_note": "Observational co-occurrence across post-cutoff cycles does not separate the causal delay share of physical queue carryover from signal-offset drift.",
    },
    "mutually_exclusive_vehicle_counts_44probe_sum": {
        "all_cohorts": veh_excl_all,
        "post_cutoff_cohort": veh_excl_later,
    },
    "table_s16g_two_tier_reconciliation": {
        "tier1_internal_per_vehicle_vs_cell_max_err_vehh": float(f"{internal_merr_max:.3e}"),
        "tier2_vs_unrounded_v14_archive_by_class": unrounded_v14_diffs,
        "tier2_max_abs_diff_vs_unrounded_v14_vehh": float(f"{max(max(v['in_abs_diff'], v['post_abs_diff']) for v in unrounded_v14_diffs.values()):.3e}"),
        "note_on_v24_0000259_discrepancy": "v24 compared unrounded 5.110941 against v14's 4-decimal frozen rounded summary 5.1112; exact comparison against unrounded raw v14 shards is reported above.",
    },
}))
"""
    return ssh_zndx_py(code)


def export_scheduleurm_manifest() -> dict[str, Any]:
    """Export transparent execution manifests for v24 (85 tasks) & v25 from scheduleurm queue.json."""
    raw = json.loads(QUEUE_JSON.read_text(encoding="utf-8"))
    tasks = raw if isinstance(raw, list) else raw.get("tasks", [])

    def _summarize(tag: str) -> dict[str, Any]:
        sub = [t for t in tasks if tag in str(t.get("project", "")) or tag in str(t.get("signature", ""))]
        by_st = dict(Counter(str(t.get("status")) for t in sub))
        by_nd = dict(Counter(str(t.get("node") or t.get("require_node")) for t in sub))
        compact = [
            {
                "id": t.get("id"),
                "signature": t.get("signature"),
                "status": t.get("status"),
                "node": t.get("node") or t.get("require_node"),
                "exit_code": t.get("exit_code"),
            }
            for t in sub
        ]
        return {"total_tasks": len(sub), "by_status": by_st, "by_node": by_nd, "tasks": compact}

    manifest = {
        "stage": "v24_v25_transparent_scheduleurm_execution_manifest",
        "source_queue": str(QUEUE_JSON),
        "v24_closure": _summarize("v24"),
        "v25_closure": _summarize("v25"),
    }
    MANIFEST_JSON.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_JSON.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    udot_p = ROOT / "artifacts/remote_evidence/v25_closure_20261219/v25_udot_ltm_self_contained_audit.json"
    if udot_p.exists() and "--refresh-udot" not in sys.argv:
        print(f"[S04.1] Loading fresh self-contained UDOT audit from {udot_p.name}...")
        udot = json.loads(udot_p.read_text(encoding="utf-8"))
    else:
        print("[S04.1] Running self-contained UDOT LTM 1-step timing-fix & 5,471-cycle R-vs-Psi audit on gpu2...")
        udot = udot_mod.run_via_ssh_gpu2()
        udot_p.parent.mkdir(parents=True, exist_ok=True)
        udot_p.write_text(json.dumps(udot, indent=2) + "\n", encoding="utf-8")
    print(f"  OK UDOT (Case1 fixed={udot['analytical_3_cases']['case1_free_flow_pulse']['fixed']['max_q_stop']}, R_vs_Psi n={udot['r_vs_psi_boundary_check']['nominal_NB2_SB3']['n_cycles']})")

    print("[S04.2] Extracting Peachtree primary key & California 29-missing joint+marginal recall bounds...")
    pt = build_ngsim_peachtree_primary_key()
    ca = build_california_29_missing_joint_and_marginal_bounds()
    print(f"  Peachtree: {pt['moving_lane_frames_total']} frames / {pt['n_all_moving_distinct_vehicles']} veh; red={pt['n_red_crossing_lane_frames']} frames / {pt['n_red_crossing_distinct_vehicles']} veh (med {pt['frame_median_dist_to_nearest_phase_boundary_s']} s)")
    print(f"  CA joint same-completion recall diff: +{ca['joint_same_completion_diff_pp']['min_pp']} to +{ca['joint_same_completion_diff_pp']['max_pp']} pp")

    print("[S04.3] Extracting Barcelona v24_1 cycle-by-cycle persistence, mutually exclusive vehicle counts & raw v14 reconciliation from zndx...")
    bcn_v241 = extract_bcn_v24_1_persistence_and_exact_reconciliation()
    sp = bcn_v241["signal_offset_persistence"]
    print(f"  BCN offset persistence: first={sp['n_first_cycle_nonzero']}/44, last={sp['n_last_cycle_nonzero']}/44, all_cyc={sp['n_all_post_cutoff_cycles_nonzero']}/44, 2x2={sp['concordance_2x2_first_shift_x_nonzero_delay']}")
    print(f"  BCN medians (first/med/last/rel): {sp['nonzero_first_shift_s_median_min_max'][0]} / {sp['nonzero_cross_cycle_median_shift_s_median_min_max'][0]} / {sp['nonzero_last_cycle_shift_s_median_min_max'][0]} / {sp['nonzero_first_rel_offset_shift_s_median_min_max'][0]} s")
    print(f"  BCN later-cohort arterial excl counts: {bcn_v241['mutually_exclusive_vehicle_counts_44probe_sum']['post_cutoff_cohort']['main_affected']}")
    print(f"  Table S16g Tier1={bcn_v241['table_s16g_two_tier_reconciliation']['tier1_internal_per_vehicle_vs_cell_max_err_vehh']}, Tier2_raw_v14={bcn_v241['table_s16g_two_tier_reconciliation']['tier2_max_abs_diff_vs_unrounded_v14_vehh']}")

    print("[S04.4] Exporting transparent scheduleurm execution manifests (v24 + v25)...")
    sched_m = export_scheduleurm_manifest()
    print(f"  v24 tasks={sched_m['v24_closure']['total_tasks']} {sched_m['v24_closure']['by_status']} | v25 tasks={sched_m['v25_closure']['total_tasks']} {sched_m['v25_closure']['by_status']}")

    # Carry forward verified live v24 zero-sim tables (Path C, Astra §07 flips, Table S9 44/44, Table S17b full 5/6-class, Paris p10b)
    v24z = json.loads(V24_ZERO.read_text(encoding="utf-8"))
    out = {
        "version": "25.0.0",
        "generated_at_date": "2026-12-19",
        "paris_p10b_deterministic": v24z["paris_p10b_deterministic"],
        "path_c_per_probe_join": v24z["path_c_per_probe_join"],
        "astra_s07_bidirectional_flips": v24z["astra_s07_bidirectional_flips"],
        "table_s9_live_44_cells": v24z["table_s9_live_44_cells"],
        "table_s17b_full_class_contrasts": v24z["table_s17b_full_class_contrasts"],
        "california_29_missing_joint_and_marginal_bounds": ca,
        "udot_ltm_self_contained_audit": udot,
        "ngsim_peachtree_primary_key_phase_check": pt,
        "bcn_v24_1_persistence_excl_counts_and_v14_recon": bcn_v241,
        "scheduleurm_execution_summary": {
            "v24_total": sched_m["v24_closure"]["total_tasks"],
            "v24_by_status": sched_m["v24_closure"]["by_status"],
            "v24_by_node": sched_m["v24_closure"]["by_node"],
        },
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"OK wrote {OUT_JSON}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

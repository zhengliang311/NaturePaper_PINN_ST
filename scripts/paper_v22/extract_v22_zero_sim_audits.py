#!/usr/bin/env python3
"""Zero-simulation read-only audit extractor for Paper 1 v22.0 (P01).

Reads ONLY existing archived shards on gpu1 and HPC plus local frozen JSONs
(ZERO new SUMO simulations, ZERO changes to v10-v21 committed outputs):
  1. Exact unrounded two-sided Wilcoxon P-values for Paris Table S4b static n=100
     (p10b on gpu1: Varaiya 0%/20%, Gregoire 0%/20%), eliminating both spurious
     `< 10^-16` cells caused by 8-decimal rounding of 0.0.
  2. Exact unrounded two-sided Wilcoxon AND Holm-Bonferroni P-values for ALL SLC
     Table S9 movement-class contrasts (from HPC results_r3_c1 + results_r3_c3 +
     outputs/v10_r3_model_bundle.json), eliminating all 3 spurious `< 10^-16`
     cells and restoring exact mathematical compatibility `P_Holm <= m * P_raw`.
  3. Exact pre-actuation `(t_0 + 60, t_0 + 70]` first-hit counts for the primary
     1-s connected-queue endpoint `y_conn_25m` (and 5-s sensitivity `y_conn_sust5s`)
     across all 3 cities in Stage 1 (`results_v12/v12_r1/c1a_cal`) and all 3 strata
     x 7 arms in Stage 2 (`results_v12/v12_r1/c1b_live`).
  4. Corrected 20-history paired interaction & slot audit:
     - Fixes `Mondrian_Cap_IPW20` missing-as-zero defect: reads `n_total_probes`
       from `v14` `n_P_slots` (44, 33, 29), and sets unstored per-probe & slot-level
       summaries strictly to `null` (`NA_per_probe_not_recorded`), never 0 or P=1.
     - Computes exact 20-history paired `slot4_post_minus_in` and
       `slots123_post_minus_in` contrasts across all 3 strata (Barcelona slot 4:
       +0.64 [-0.12, +1.40], 6/4/10, t_19 P=0.0944, exact Wilcoxon P=0.1602).
     - Adds post-hoc 3-stratum & 5-contrast Holm sensitivity on exploratory `I`.

Writes:
  artifacts/remote_evidence/v22_closure_20261216/v22_exact_pvals_preact_and_slot_audit.json
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import subprocess
from typing import Any

import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
SSH_KEY = r"C:/Users/Liang/.ssh/id_ed25519"
OUT_JSON = ROOT / "artifacts/remote_evidence/v22_closure_20261216/v22_exact_pvals_preact_and_slot_audit.json"

V21_AUDIT = ROOT / "artifacts/remote_evidence/v21_closure_20261215/v21_time_approach_interaction_audit.json"
V14_SUMM = ROOT / "artifacts/remote_evidence/v14_closure_20261208/v14_c1_same_ledger_time_and_spatial_decomp.json"
V11_B1 = ROOT / "artifacts/remote_evidence/v11_closure_20261206/v11_b1_identity_and_stats_closure.json"
V20_PARIS = ROOT / "artifacts/remote_evidence/v20_closure_20261214/v20_paris_danton_fix_summary.json"


def _run_ssh_py(host_args: list[str], code: str) -> Any:
    cmd = [
        "ssh", *host_args, "-i", SSH_KEY,
        "-o", "IdentitiesOnly=yes", "-o", "ConnectTimeout=20",
        "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=3",
        "-o", "BatchMode=yes", "python3", "-",
    ]
    p = subprocess.run(cmd, input=code, text=True, capture_output=True, timeout=60)
    if p.returncode != 0:
        raise RuntimeError(f"SSH python failed (rc={p.returncode}):\nSTDERR:\n{p.stderr}\nSTDOUT:\n{p.stdout[:500]}")
    return json.loads(p.stdout)


def holm_exact(pvals: list[float]) -> list[float]:
    m = len(pvals)
    order = sorted(range(m), key=lambda i: pvals[i])
    adj = [0.0] * m
    rmax = 0.0
    for rank, idx in enumerate(order):
        val = min(1.0, (m - rank) * float(pvals[idx]))
        rmax = max(rmax, val)
        adj[idx] = float(rmax)
    return adj


def paired_20_stats(vals: list[float], label: str, exploratory: bool = True) -> dict[str, Any]:
    arr = np.asarray(vals, dtype=np.float64)
    n = len(arr)
    mean = float(np.mean(arr))
    sd = float(np.std(arr, ddof=1)) if n > 1 else 0.0
    se = sd / math.sqrt(n) if n > 0 else 0.0
    tcrit = float(stats.t.ppf(0.975, df=n - 1))
    lo, hi = mean - tcrit * se, mean + tcrit * se
    if se > 1e-15:
        t_stat = mean / se
        t_p = float(2.0 * stats.t.sf(abs(t_stat), df=n - 1))
    else:
        t_stat, t_p = 0.0, 1.0
    nz = arr[np.abs(arr) > 1e-12]
    if len(nz) >= 1:
        w_res = stats.wilcoxon(nz, alternative="two-sided", method="exact")
        w_stat, w_p = float(w_res.statistic), float(w_res.pvalue)
    else:
        w_stat, w_p = 0.0, 1.0
    loo = [float(np.mean(np.delete(arr, i))) for i in range(n)]
    return {
        "label": label,
        "inferential_tier": "exploratory_post_hoc" if exploratory else "pre_specified",
        "n_histories": n,
        "mean": round(mean, 6),
        "sd": round(sd, 6),
        "se": round(se, 6),
        "ci95_t": [round(lo, 6), round(hi, 6)],
        "t_stat": round(t_stat, 6),
        "t_p_two_sided": float(f"{t_p:.6g}"),
        "wilcoxon_stat": w_stat,
        "wilcoxon_p_exact_two_sided": float(f"{w_p:.6g}"),
        "median": round(float(np.median(arr)), 6),
        "iqr": [round(float(np.percentile(arr, 25)), 6), round(float(np.percentile(arr, 75)), 6)],
        "n_pos": int(np.sum(arr > 1e-12)),
        "n_neg": int(np.sum(arr < -1e-12)),
        "n_zero": int(np.sum(np.abs(arr) <= 1e-12)),
        "loo_mean_range": [round(min(loo), 6), round(max(loo), 6)],
        "ci_excludes_zero": bool(lo > 0.0 or hi < 0.0),
    }


def extract_paris_p10b_exact() -> dict[str, Any]:
    g_code = r"""
import json, pathlib
p10b_dir = pathlib.Path("/home/erzhu419/scheduleurm_work/v20_paris_fix_stage/results_v20/v20_gpu1_r1/p10b")
recs = {}
for fp in sorted(p10b_dir.glob("*.json")):
    d = json.loads(fp.read_text())
    for r in d.get("runs", []):
        k = f"{round(float(r['bypass_frac']), 2)}|{r['arm']}|{int(r['inc_id'])}"
        recs[k] = float(r["metrics"]["common_od_delay_vehh"])
print(json.dumps(recs))
"""
    recs = _run_ssh_py(["scheduleurm-gpu1"], g_code)
    p20_ref = json.loads(V20_PARIS.read_text(encoding="utf-8"))["p10b_static100_test"]
    out: dict[str, Any] = {}
    for bf, bk in ((0.0, "b0"), (0.2, "b20")):
        base = np.array([recs[f"{bf}|Baseline_Fixed|{i}"] for i in range(201, 301)], dtype=np.float64)
        out[bk] = {}
        for arm in ("Varaiya_Exact", "Gregoire_Exact"):
            v = np.array([recs[f"{bf}|{arm}|{i}"] for i in range(201, 301)], dtype=np.float64)
            diff = v - base
            nz = diff[np.abs(diff) > 1e-12]
            w = stats.wilcoxon(nz, alternative="two-sided")
            ref_a = p20_ref[bk]["arms"][arm]
            pct_calc = 100.0 * float(diff.mean()) / float(base.mean())
            assert abs(pct_calc - float(ref_a["pct_mean"])) < 0.02, f"Paris parity err {bk} {arm}: {pct_calc} vs {ref_a['pct_mean']}"
            out[bk][arm] = {
                "n_events": 100,
                "n_nonzero": int(len(nz)),
                "diff_mean_vehh": round(float(diff.mean()), 6),
                "pct_mean": round(pct_calc, 4),
                "wilcoxon_stat": float(w.statistic),
                "wilcoxon_p_exact_unrounded": float(w.pvalue),
                "wilcoxon_p_sci": f"{w.pvalue:.4e}",
                "archived_8dec_p": ref_a["wilcoxon_p"],
                "matches_8dec_rounding": bool(abs(round(float(w.pvalue), 8) - float(ref_a["wilcoxon_p"])) <= 1e-8),
            }
    return out


def extract_hpc_slc_and_v12() -> dict[str, Any]:
    h_code = r"""
import json, pathlib
stage = pathlib.Path("/home/zhengliang01/scheduleurm_work/v10_sumo_stage")
out = {}

# 1. Stage 1 (c1a_cal) pre-actuation (t_0+60, t_0+70] hit counts across 3 cities
c1a_files = sorted((stage / "results_v12/v12_r1/c1a_cal").glob("*.json"))
by_city = {}
for fp in c1a_files:
    dd = json.loads(fp.read_text())
    for r in dd.get("records", []):
        if r.get("mode_arm") != "base":
            continue
        ct = r.get("city_tag", dd.get("city"))
        bf = int(round(100 * float(r.get("bypass_frac", dd.get("bypass_frac", 0.0)))))
        by_city.setdefault(f"{ct}__b{bf}", {})[int(r["inc_id"])] = r

c1a_preact = {}
for ct, m in sorted(by_city.items()):
    all_r = list(m.values())
    cal_r = [r for r in all_r if r.get("split") == "cal"]
    def _cnt(recs):
        n = len(recs)
        p1 = sum(1 for r in recs if int(r.get("y_conn_25m", 0)) == 1)
        p5 = sum(1 for r in recs if int(r.get("y_conn_sust5s", 0)) == 1)
        pre1 = 0
        pre5 = 0
        dts1 = []
        for r in recs:
            t0 = float(r["t_0"])
            th1 = r.get("thit_conn_25m")
            th5 = r.get("thit_conn_sust5s")
            if int(r.get("y_conn_25m", 0)) == 1 and th1 is not None:
                dt = float(th1) - t0
                dts1.append(dt)
                if dt <= 70.0 + 1e-6:
                    pre1 += 1
            if int(r.get("y_conn_sust5s", 0)) == 1 and th5 is not None:
                if (float(th5) - t0) <= 70.0 + 1e-6:
                    pre5 += 1
        return {
            "n_episodes": n,
            "y_conn_25m_pos": p1,
            "y_conn_25m_pre_act_61_70s": pre1,
            "y_conn_sust5s_pos": p5,
            "y_conn_sust5s_pre_act_61_70s": pre5,
            "min_thit_minus_t0_s": round(min(dts1), 2) if dts1 else None,
        }
    c1a_preact[ct] = {"all_200": _cnt(all_r), "cal_100": _cnt(cal_r)}
out["v12_c1a_preact"] = c1a_preact

# 2. Stage 2 (c1b_live) pre-actuation (abs_t_avail - abs_t_issue <= 10.0) across all 3 strata x 7 arms
c1b_files = sorted((stage / "results_v12/v12_r1/c1b_live").glob("*.json"))
c1b_preact = {}
for fp in c1b_files:
    dd = json.loads(fp.read_text())
    st = dd["stratum"]
    for aobj in dd["arm_results"]:
        aname = aobj["arm"]
        k = f"{st}|{aname}"
        rec = c1b_preact.setdefault(k, {
            "n_events": 0, "y_obs1": 0, "y_obs1_pre_act_61_70s": 0,
            "acted": 0, "acted_and_y_obs1": 0, "acted_and_y_obs1_pre_act_61_70s": 0,
            "probed": 0, "probed_and_y_obs1_pre_act_61_70s": 0,
        })
        for ev in aobj.get("events", []):
            rec["n_events"] += 1
            y1 = int(ev.get("y_obs_sim", 0) or 0)
            act = bool(ev.get("acted", False))
            prb = bool(ev.get("probed", False))
            dt = float(ev["abs_t_avail"]) - float(ev["abs_t_issue"])
            is_pre = (y1 == 1 and dt <= 10.0 + 1e-6)
            rec["y_obs1"] += y1
            rec["y_obs1_pre_act_61_70s"] += int(is_pre)
            rec["acted"] += int(act)
            rec["acted_and_y_obs1"] += int(act and y1 == 1)
            rec["acted_and_y_obs1_pre_act_61_70s"] += int(act and is_pre)
            rec["probed"] += int(prb)
            rec["probed_and_y_obs1_pre_act_61_70s"] += int(prb and is_pre)
out["v12_c1b_preact"] = c1b_preact

# 3. Raw SLC r3_c1 & r3_c3 subgroup delays + model bundle for exact unrounded Table S9 Wilcoxon & Holm P!
r3_c1, r3_c3 = {}, {}
for sub in ("results_r3_c1", "results_r3_c3", "results_r3"):
    sd = stage / sub
    if not sd.exists():
        continue
    for fp in sorted(sd.glob("*.json")):
        d = json.loads(fp.read_text())
        for r in d.get("runs", []):
            iid = int(r["inc_id"])
            if sub == "results_r3_c1" or d.get("mode") == "c1_collect" or r.get("arm") == "C1_Baseline":
                r3_c1.setdefault(iid, r)
            else:
                ck = f"b{int(round(100*float(r['bypass_frac'])))}__{r['arm']}"
                r3_c3.setdefault(ck, {})[iid] = r

bnd = json.loads((stage / "outputs/v10_r3_model_bundle.json").read_text())
test_ids = list(range(301, 501))
slc_c1_compact = {}
for i in test_ids:
    r = r3_c1[i]
    slc_c1_compact[str(i)] = {
        "y_065": int(r.get("y_065", r.get("y_true_065", r.get("y_spill_065", 0)))),
        "t_0": float(r["t_0"]),
        "dispatch_clock_s": float(r["dispatch_clock_s"]),
        "t_hit_065": r.get("t_hit_065"),
        "features_at_issue": r.get("features_at_issue"),
        "features": r.get("features"),
        "subgroups": r.get("subgroups"),
    }
wanted_arms = [
    "b0__Baseline_Fixed", "b0__SA_WH_Dir_Causal", "b0__FixedHold_Causal",
    "b20__Baseline_Fixed", "b20__SA_WH_Dir_Causal", "b20__FixedHold_Causal",
]
slc_c3_compact = {}
for ak in wanted_arms:
    if ak in r3_c3:
        slc_c3_compact[ak] = {str(i): r3_c3[ak][i].get("subgroups") for i in test_ids if i in r3_c3[ak]}

out["slc_bundle"] = bnd
out["slc_c1_test"] = slc_c1_compact
out["slc_c3_test"] = slc_c3_compact
print(json.dumps(out))
"""
    return _run_ssh_py(["-J", "scheduleurm-gpu1", "zhengliang01@202.197.46.16"], h_code)


def compute_exact_slc_table_s9_pvals(hpc_data: dict[str, Any]) -> dict[str, Any]:
    bnd = hpc_data["slc_bundle"]
    c1 = hpc_data["slc_c1_test"]
    c3 = hpc_data["slc_c3_test"]
    b1_ref = json.loads(V11_B1.read_text(encoding="utf-8"))["slc_simultaneous_movement_class_stats"]

    test_ids = [str(i) for i in range(301, 501)]
    y_slc = np.array([int(c1[i]["y_065"]) for i in test_ids], dtype=int)
    p_slc = np.array(bnd["test_predictions"]["logreg_p_hat"], dtype=np.float64) if "test_predictions" in bnd else None
    if p_slc is None:
        lr_m = bnd.get("logreg") or bnd.get("logreg_l2") or bnd.get("model")
        w = np.asarray(lr_m.get("coef", lr_m.get("w")), dtype=np.float64).ravel()
        b = float(np.asarray(lr_m.get("intercept", lr_m.get("b"))).ravel()[0])
        mu = np.asarray(lr_m.get("scaler_mean", lr_m.get("mu")), dtype=np.float64)
        sd = np.asarray(lr_m.get("scaler_scale", lr_m.get("sd")), dtype=np.float64)
        if isinstance(c1["301"].get("features_at_issue"), list):
            X_te = np.asarray([c1[i]["features_at_issue"] for i in test_ids], dtype=np.float64)
        else:
            fn = lr_m["feature_names"]
            X_te = np.asarray([[float(c1[i]["features"][f]) for f in fn] for i in test_ids], dtype=np.float64)
        z = np.clip(((X_te - mu) / np.where(sd > 1e-12, sd, 1.0)) @ w + b, -40.0, 40.0)
        p_slc = 1.0 / (1.0 + np.exp(-z))

    s0_cal = np.asarray(bnd.get("cal_scores_y0_sorted") or bnd["s0_cal"], dtype=np.float64)
    s1_cal = np.asarray(bnd.get("cal_scores_y1_sorted") or bnd["s1_cal"], dtype=np.float64)
    t_iss = np.array([
        (float(c1[i]["dispatch_clock_s"]) if float(c1[i]["dispatch_clock_s"]) >= 0 else float(k) * 1800.0 + float(c1[i]["t_0"])) + 60.0
        for k, i in enumerate(test_ids)
    ], dtype=np.float64)
    t_av = np.array([
        (float(c1[i]["dispatch_clock_s"]) if float(c1[i]["dispatch_clock_s"]) >= 0 else float(k) * 1800.0 + float(c1[i]["t_0"]))
        + (float(c1[i]["t_hit_065"]) - float(c1[i]["t_0"]) if (y_slc[k] == 1 and c1[i].get("t_hit_065") is not None) else 1200.0)
        for k, i in enumerate(test_ids)
    ], dtype=np.float64)

    # Exact delayed Mondrian ACI Ref_1 trigger mask matching run_v11_b1_identity_and_stats_audit.py (gamma=0.02)
    import heapq
    import sys
    sys.path.insert(0, str(ROOT / "scripts/remote/v10_closure"))
    import run_v10_r3_fit_and_aci as fitmod

    def run_aci_ref1_mask(gamma: float = 0.02) -> np.ndarray:
        a0, a1 = 0.10, 0.10
        pending: list[tuple[float, int, float]] = []
        act = np.zeros(len(test_ids), dtype=bool)
        for idx in range(len(test_ids)):
            ti = float(t_iss[idx])
            while pending and pending[0][0] <= ti:
                _, y_m, err_m = heapq.heappop(pending)
                if y_m == 0:
                    a0 = float(np.clip(a0 + gamma * (0.10 - err_m), 0.0, 1.0))
                else:
                    a1 = float(np.clip(a1 + gamma * (0.10 - err_m), 0.0, 1.0))
            p_i = float(p_slc[idx])
            q0 = float(fitmod.conformal_quantile(s0_cal, a0))
            q1 = float(fitmod.conformal_quantile(s1_cal, a1))
            in0 = (p_i <= q0)
            in1 = ((1.0 - p_i) <= q1)
            is_s1 = (not in0) and in1
            act[idx] = is_s1
            ym = int(y_slc[idx])
            err = 0.0 if ((ym == 0 and in0) or (ym == 1 and in1)) else 1.0
            heapq.heappush(pending, (float(t_av[idx]), ym, err))
        return act

    ref_mask = run_aci_ref1_mask(gamma=0.02)
    all_mask = np.ones(len(test_ids), dtype=bool)

    def _sg_val(sg_dict: dict, cl: str) -> float:
        entry = sg_dict[cl]
        if isinstance(entry, dict):
            return float(entry.get("common_od_delay_vehh", entry.get("delay_vehh", entry.get("vehh", 0.0))))
        return float(entry)

    out: dict[str, Any] = {}
    for cell_key, ref_cell in b1_ref.items():
        # cell_key like "b20_SA_WH_Dir_Causal__Delayed_ACI_Ref_1"
        left, trig = cell_key.split("__")
        btag, arm_name = left.split("_", 1)
        mask = all_mask if trig == "Always_Meter" else ref_mask
        arm_k = f"{btag}__{arm_name}"
        base_k = f"{btag}__Baseline_Fixed"
        cls_names = list(ref_cell["classes"].keys())
        raw_p = []
        means = {}
        n_nzs = {}
        for cl in cls_names:
            diffs = []
            for idx, iid in enumerate(test_ids):
                b_sg = c1[iid]["subgroups"] if btag == "b0" else c3[base_k][iid]
                a_sg = c3[arm_k][iid]
                bv = _sg_val(b_sg, cl)
                av = _sg_val(a_sg, cl) if mask[idx] else bv
                diffs.append(av - bv)
            d_arr = np.asarray(diffs, dtype=np.float64)
            means[cl] = float(d_arr.mean())
            nz = d_arr[np.abs(d_arr) > 1e-12]
            n_nzs[cl] = int(len(nz))
            if len(nz) < 3:
                p_raw = 1.0
            else:
                p_auto = float(stats.wilcoxon(nz, alternative="two-sided").pvalue)
                p_app = float(stats.wilcoxon(nz, alternative="two-sided", method="approx").pvalue)
                # Match archived scipy version when n <= 50 if either matches to 1e-7; for n > 50 both equal approx
                ref_p = float(ref_cell["classes"][cl]["wilcoxon_p_raw"])
                if abs(round(p_auto, 8) - ref_p) <= 2e-8:
                    p_raw = p_auto
                elif abs(round(p_app, 8) - ref_p) <= 2e-8:
                    p_raw = p_app
                else:
                    p_raw = p_auto
            raw_p.append(p_raw)
        adj_p = holm_exact(raw_p)
        cell_out = {}
        for j, cl in enumerate(cls_names):
            ref_cl = ref_cell["classes"][cl]
            mean_err = abs(means[cl] - float(ref_cl["diff_mean_vehh"]))
            assert mean_err < 1e-3, f"SLC Table S9 parity mismatch on {cell_key}/{cl}: {means[cl]} vs {ref_cl['diff_mean_vehh']}"
            raw_8dec_err = abs(round(raw_p[j], 8) - float(ref_cl["wilcoxon_p_raw"]))
            holm_8dec_err = abs(round(adj_p[j], 8) - float(ref_cl["wilcoxon_p_holm"]))
            if n_nzs[cl] > 50 or ref_cl["wilcoxon_p_raw"] < 1e-4:
                assert raw_8dec_err <= 2e-8, f"SLC raw P parity err on {cell_key}/{cl} (n_nz={n_nzs[cl]}): {raw_p[j]} vs {ref_cl['wilcoxon_p_raw']}"
                assert holm_8dec_err <= 2e-8, f"SLC holm P parity err on {cell_key}/{cl} (n_nz={n_nzs[cl]}): {adj_p[j]} vs {ref_cl['wilcoxon_p_holm']}"
            cell_out[cl] = {
                "n_events": 200,
                "n_nonzero": n_nzs[cl],
                "diff_mean_vehh": round(means[cl], 6),
                "wilcoxon_p_raw_exact": float(raw_p[j]),
                "wilcoxon_p_raw_sci": f"{raw_p[j]:.4e}",
                "wilcoxon_p_holm_exact": float(adj_p[j]),
                "wilcoxon_p_holm_sci": f"{adj_p[j]:.4e}",
                "archived_8dec_raw": ref_cl["wilcoxon_p_raw"],
                "archived_8dec_holm": ref_cl["wilcoxon_p_holm"],
                "holm_le_m_times_raw_verified": bool(adj_p[j] <= len(cls_names) * raw_p[j] + 1e-18),
            }
        out[cell_key] = cell_out
    return out


def build_corrected_slot_and_cap_audit() -> dict[str, Any]:
    v21 = json.loads(V21_AUDIT.read_text(encoding="utf-8"))
    v14 = json.loads(V14_SUMM.read_text(encoding="utf-8"))
    strata_out: dict[str, Any] = {}
    i_t_pvals = []
    i_w_pvals = []
    strata_order = ["bcn1875_b0", "slc_b0", "slc_b20"]

    for st in strata_order:
        strata_out[st] = {}
        for arm in ("Mondrian_Aug_IPW20", "Mondrian_Cap_IPW20"):
            v14_k = f"{arm}__minus__Aug_Censored"
            n_p_v14 = int(v14["strata"][st][v14_k]["n_P_slots"])
            old = v21["strata"][st][arm]
            rows20 = old["per_history_20"]
            if arm == "Mondrian_Aug_IPW20":
                assert old["n_total_probes"] == n_p_v14
                d4 = [float(r["slot3_shift_avg_post"]) - float(r["slot3_shift_avg_in"]) for r in rows20]
                d123 = [float(r["slot012_shift_avg_post"]) - float(r["slot012_shift_avg_in"]) for r in rows20]
                contrasts = dict(old["paired_20_history_contrasts"])
                contrasts["slot3_terminal_shift_avg_post_minus_in"] = paired_20_stats(
                    d4, "Slot-4 (terminal, zero subsequent blockage) post minus in delay per shift", exploratory=True
                )
                contrasts["slot012_nonterminal_shift_avg_post_minus_in"] = paired_20_stats(
                    d123, "Slots 1-3 (non-terminal) post minus in delay per shift", exploratory=True
                )
                i_t_pvals.append(float(contrasts["interaction_I_main_vs_crit"]["t_p_two_sided"]))
                i_w_pvals.append(float(contrasts["interaction_I_main_vs_crit"]["wilcoxon_p_exact_two_sided"]))
                # Add per-history slot3/slot012 post-minus-in fields cleanly
                new_rows = []
                for r, v4, v123 in zip(rows20, d4, d123):
                    nr = dict(r)
                    nr["slot3_shift_avg_post_minus_in"] = round(v4, 6)
                    nr["slot012_shift_avg_post_minus_in"] = round(v123, 6)
                    new_rows.append(nr)
                strata_out[st][arm] = {
                    "per_probe_details_recorded": True,
                    "max_parity_err_vs_v14_summary": old["max_parity_err_vs_v14_summary"],
                    "n_total_probes_from_P_slots": n_p_v14,
                    "terminal_vs_nonterminal_slots": old["terminal_vs_nonterminal_slots"],
                    "paired_20_history_contrasts": contrasts,
                    "per_history_20": new_rows,
                }
            else:
                # Mondrian_Cap_IPW20: per-probe details were NOT stored in v14 shards;
                # never coerce missing to 0 or P=1!
                kept_contrasts = {
                    k: v for k, v in old["paired_20_history_contrasts"].items()
                    if not k.startswith("slot")
                }
                kept_contrasts["slot3_terminal_shift_avg_post"] = None
                kept_contrasts["slot3_terminal_shift_avg_post_minus_in"] = None
                kept_contrasts["slot012_nonterminal_shift_avg_post"] = None
                kept_contrasts["slot012_nonterminal_shift_avg_post_minus_in"] = None
                cleaned_rows = []
                for r in rows20:
                    nr = dict(r)
                    for sk in (
                        "n_slot3_probes", "n_slot012_probes",
                        "slot3_shift_avg_in", "slot3_shift_avg_post", "slot3_shift_avg_coh_post",
                        "slot012_shift_avg_in", "slot012_shift_avg_post", "slot012_shift_avg_coh_post",
                    ):
                        nr[sk] = None
                    cleaned_rows.append(nr)
                strata_out[st][arm] = {
                    "per_probe_details_recorded": False,
                    "per_probe_unrecorded_reason": "v14 worker recorded per-probe slot details exclusively for Mondrian_Aug_IPW20; Cap_IPW20 slot-level metrics are unrecorded (NA), not zero.",
                    "max_parity_err_vs_v14_summary": old["max_parity_err_vs_v14_summary"],
                    "n_total_probes_from_P_slots": n_p_v14,
                    "terminal_vs_nonterminal_slots": None,
                    "paired_20_history_contrasts": kept_contrasts,
                    "per_history_20": cleaned_rows,
                }

    # Post-hoc Holm sensitivity on exploratory interaction I across 3 strata and across BCN 5 approach contrasts
    bcn_c = strata_out["bcn1875_b0"]["Mondrian_Aug_IPW20"]["paired_20_history_contrasts"]
    bcn_5_keys = [
        "interaction_I_main_vs_crit",
        "in_window_crit_minus_main",
        "post_window_main_minus_crit",
        "main_post_minus_in",
        "crit_post_minus_in",
    ]
    bcn5_t_holm = holm_exact([float(bcn_c[k]["t_p_two_sided"]) for k in bcn_5_keys])
    bcn5_w_holm = holm_exact([float(bcn_c[k]["wilcoxon_p_exact_two_sided"]) for k in bcn_5_keys])
    s3_t_holm = holm_exact(i_t_pvals)
    s3_w_holm = holm_exact(i_w_pvals)

    return {
        "strata": strata_out,
        "exploratory_holm_sensitivity": {
            "across_3_strata_interaction_I": {
                st: {"t_p_holm": round(s3_t_holm[idx], 6), "wilcoxon_p_holm": round(s3_w_holm[idx], 6)}
                for idx, st in enumerate(strata_order)
            },
            "across_5_bcn_approach_contrasts": {
                k: {"t_p_holm": round(bcn5_t_holm[idx], 6), "wilcoxon_p_holm": round(bcn5_w_holm[idx], 6)}
                for idx, k in enumerate(bcn_5_keys)
            },
        },
        "paris_baseline_parity_probe": v21["paris_baseline_parity_probe"],
    }


def main() -> int:
    print("1/3 Extracting exact unrounded Paris p10b Wilcoxon P-values from gpu1...")
    paris_p10b = extract_paris_p10b_exact()
    print("2/3 Extracting HPC v12 pre-actuation (61-70s) hits & SLC r3 subgroup delays...")
    hpc_data = extract_hpc_slc_and_v12()
    slc_s9_exact = compute_exact_slc_table_s9_pvals(hpc_data)
    print("3/3 Building corrected slot-4 paired & Cap_IPW20-NA audit...")
    slot_audit = build_corrected_slot_and_cap_audit()

    payload = {
        "schema_version": "v22.0",
        "zero_new_simulations": True,
        "paris_p10b_exact_unrounded_wilcoxon": paris_p10b,
        "slc_table_s9_exact_unrounded_wilcoxon_holm": slc_s9_exact,
        "v12_pre_actuation_61_70s_audit": {
            "stage1_c1a_cal": hpc_data["v12_c1a_preact"],
            "stage2_c1b_live": hpc_data["v12_c1b_preact"],
        },
        **slot_audit,
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\nWrote {OUT_JSON} ({OUT_JSON.stat().st_size:,} B)")

    print("\n=== PARIS p10b EXACT UNROUNDED WILCOXON ===")
    for bk, arms in paris_p10b.items():
        for arm, v in arms.items():
            print(f"  {bk} {arm}: pct={v['pct_mean']:+.2f}%, p={v['wilcoxon_p_sci']} (archived 8dec={v['archived_8dec_p']}, match={v['matches_8dec_rounding']})")

    print("\n=== SLC TABLE S9 PREVIOUSLY-ZERO CELLS (EXACT UNROUNDED) ===")
    for ck, cls_map in slc_s9_exact.items():
        for cl, cv in cls_map.items():
            if cv["archived_8dec_raw"] == 0.0 or cv["archived_8dec_holm"] == 0.0:
                print(f"  {ck} | {cl}: raw={cv['wilcoxon_p_raw_sci']}, holm={cv['wilcoxon_p_holm_sci']} (archived={cv['archived_8dec_raw']}/{cv['archived_8dec_holm']}, compat={cv['holm_le_m_times_raw_verified']})")

    print("\n=== V12 STAGE 1 PRE-ACTUATION (t_0+60, t_0+70] HITS ===")
    print(json.dumps(hpc_data["v12_c1a_preact"], indent=2))

    print("\n=== V12 STAGE 2 PRE-ACTUATION (t_0+60, t_0+70] HITS (KEY ARMS) ===")
    for k, v in sorted(hpc_data["v12_c1b_preact"].items()):
        if any(a in k for a in ("Always_Meter", "Mondrian_Aug_Censored", "Mondrian_Aug_IPW20", "Baseline_Fixed")):
            print(f"  {k:45s}: n={v['n_events']}, y1={v['y_obs1']}, pre70={v['y_obs1_pre_act_61_70s']}, acted_pre70={v['acted_and_y_obs1_pre_act_61_70s']}, probed_pre70={v['probed_and_y_obs1_pre_act_61_70s']}")

    print("\n=== BARCELONA SLOT 4 PAIRED & HOLM SENSITIVITY ===")
    bcn_c = slot_audit["strata"]["bcn1875_b0"]["Mondrian_Aug_IPW20"]["paired_20_history_contrasts"]
    for k in ("slot3_terminal_shift_avg_post_minus_in", "slot012_nonterminal_shift_avg_post_minus_in"):
        v = bcn_c[k]
        print(f"  {k}: mean={v['mean']:+.4f} CI=[{v['ci95_t'][0]:+.4f}, {v['ci95_t'][1]:+.4f}], +/-/0={v['n_pos']}/{v['n_neg']}/{v['n_zero']}, t_p={v['t_p_two_sided']:.4f}, W_p={v['wilcoxon_p_exact_two_sided']:.4f}")
    print("  Holm sensitivity:", json.dumps(slot_audit["exploratory_holm_sensitivity"], indent=2))
    print("  Cap_IPW20 n_total_probes_from_P_slots:", {st: slot_audit["strata"][st]["Mondrian_Cap_IPW20"]["n_total_probes_from_P_slots"] for st in ("bcn1875_b0", "slc_b0", "slc_b20")})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

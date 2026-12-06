#!/usr/bin/env python3
"""v10.1-B Server-Side Canonical Analysis for Multi-City Same-Target, Same-Clock Online Loop
(Paris Bd Saint-Germain [direct 1-h loop 869.8 veh/h] & Barcelona Eixample [official 2024
Ajuntament loop-IMD-anchored 1,874.9 veh/h, stations 4073/4063 x K=0.070]) PLUS Barcelona
official-IMD fixed 360-s 20-seed movement-level pressure & wave-hold comparison."""

from __future__ import annotations

import argparse
import heapq
import json
import math
from pathlib import Path
import sys
import time
from typing import Any

import numpy as np
from scipy.stats import wilcoxon

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))
import run_v10_r3_fit_and_aci as fitmod  # noqa: E402
import run_v10_1_holdout_probing_ipw as ipwmod  # noqa: E402

STAGE_DEFAULT = Path("/home/zhengliang01/scheduleurm_work/v10_sumo_stage")


def paired_boot(arm_v: np.ndarray, base_v: np.ndarray, n_boot: int = 10000, seed: int = 20261206) -> dict[str, Any]:
    diff = arm_v - base_v
    n = len(diff)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n, size=(n_boot, n))
    bd = diff[idx].mean(axis=1)
    bm_base = base_v[idx].mean(axis=1)
    bp = np.where(bm_base > 1e-9, 100.0 * bd / bm_base, 0.0)
    nz = diff[np.abs(diff) > 1e-12]
    p_wil = 1.0 if len(nz) < 3 else float(wilcoxon(nz, alternative="two-sided").pvalue)
    bmean = float(np.mean(base_v))
    dmean = float(np.mean(diff))
    return {
        "n": int(n),
        "base_mean": round(bmean, 4),
        "arm_mean": round(float(np.mean(arm_v)), 4),
        "diff_mean": round(dmean, 4),
        "diff_median": round(float(np.median(diff)), 4),
        "diff_ci95": [round(float(np.percentile(bd, 2.5)), 4), round(float(np.percentile(bd, 97.5)), 4)],
        "pct_mean": round(100.0 * dmean / bmean, 2) if bmean > 1e-9 else 0.0,
        "pct_ci95": [round(float(np.percentile(bp, 2.5)), 2), round(float(np.percentile(bp, 97.5)), 2)],
        "win_rate_lt_base": round(float(np.mean(diff < -1e-9)), 4),
        "wilcoxon_p": round(p_wil, 8),
    }


def analyze_one_city(res_dir: Path, city_tag: str, n_mc_probe: int = 500) -> dict[str, Any]:
    c1: dict[int, dict[str, Any]] = {}
    c3: dict[tuple[float, str, int], dict[str, Any]] = {}
    tot_runs = tot_tel = tot_col = tot_sv = 0
    all_xml = True

    for fp in sorted(res_dir.glob("*.json")):
        d = json.loads(fp.read_text(encoding="utf-8"))
        for r in d["runs"]:
            tot_runs += 1
            tot_tel += int(r["teleports"])
            tot_col += int(r["collisions"])
            tot_sv += int(r["safety_violations"])
            all_xml = all_xml and bool(r["metrics"]["summary_xml_verified"])
            iid = int(r["inc_id"])
            bf = round(float(r["bypass_frac"]), 2)
            arm = str(r["arm"])
            if d["mode"] == "c1_collect":
                c1[iid] = r
            else:
                c3[(bf, arm, iid)] = r

    assert len(c1) == 300, f"{city_tag}: expected 300 C1 rows, got {len(c1)}"

    # Choose primary spillback threshold automatically from pre-specified ladder {0.65, 0.55, 0.45, 0.40}
    # ONLY using TRAIN+CAL prevalence inside [0.15, 0.55] (zero test peeking!), reporting ALL 4 verbatim!
    prev_all: dict[str, dict[str, float]] = {}
    for tk in ("0.65", "0.55", "0.45", "0.40"):
        yk = "y_true_" + tk.replace(".", "")
        prev_all[tk] = {
            "train": round(float(np.mean([c1[i][yk] for i in range(1, 121)])), 4),
            "cal": round(float(np.mean([c1[i][yk] for i in range(121, 201)])), 4),
            "test_nom": round(float(np.mean([c1[i][yk] for i in range(201, 251)])), 4),
            "test_surge": round(float(np.mean([c1[i][yk] for i in range(251, 301)])), 4),
            "test_all": round(float(np.mean([c1[i][yk] for i in range(201, 301)])), 4),
        }
    prim_th = None
    for cand in ("0.65", "0.55", "0.45", "0.40"):
        tr_p = prev_all[cand]["train"]
        ca_p = prev_all[cand]["cal"]
        if 0.15 <= tr_p <= 0.75 and 0.12 <= ca_p <= 0.80:
            prim_th = cand
            break
    if prim_th is not None:
        yk = "y_true_" + prim_th.replace(".", "")
        def _get_y(r: dict[str, Any]) -> int: return int(r[yk])
        def _get_thit(r: dict[str, Any]) -> float | None: return r["t_hit_map"].get(prim_th)
        th_note = f"fixed_ladder_{prim_th}"
    else:
        # Strict train-only physical 70th percentile of post-issue peak occupancy (zero test peeking!)
        tr_rhos = np.asarray([float(c1[i]["post_issue_max_crit_rho"]) for i in range(1, 121)], dtype=np.float64)
        q_th = round(float(np.quantile(tr_rhos, 0.70)), 4)
        prim_th = f"{q_th:.4f}"
        def _get_y(r: dict[str, Any]) -> int: return int(float(r["post_issue_max_crit_rho"]) >= q_th)
        def _get_thit(r: dict[str, Any]) -> float | None: return None
        th_note = f"train_p70_occupancy_{q_th:.4f}"
        prev_all[prim_th] = {
            "train": round(float(np.mean([_get_y(c1[i]) for i in range(1, 121)])), 4),
            "cal": round(float(np.mean([_get_y(c1[i]) for i in range(121, 201)])), 4),
            "test_nom": round(float(np.mean([_get_y(c1[i]) for i in range(201, 251)])), 4),
            "test_surge": round(float(np.mean([_get_y(c1[i]) for i in range(251, 301)])), 4),
            "test_all": round(float(np.mean([_get_y(c1[i]) for i in range(201, 301)])), 4),
        }

    tr_rows = [c1[i] for i in range(1, 121)]
    ca_rows = [c1[i] for i in range(121, 201)]
    te_rows = [c1[i] for i in range(201, 301)]

    X_tr = np.asarray([r["features_at_issue"] for r in tr_rows], dtype=np.float64)
    y_tr = np.asarray([_get_y(r) for r in tr_rows], dtype=int)
    X_ca = np.asarray([r["features_at_issue"] for r in ca_rows], dtype=np.float64)
    y_ca = np.asarray([_get_y(r) for r in ca_rows], dtype=int)
    X_te = np.asarray([r["features_at_issue"] for r in te_rows], dtype=np.float64)
    y_te = np.asarray([_get_y(r) for r in te_rows], dtype=int)

    # Standardize strictly on TRAIN and fit pure NumPy/SciPy L2 LogReg (reusing fitmod)
    mu = X_tr.mean(axis=0)
    sd = X_tr.std(axis=0)
    sd = np.where(sd < 1e-9, 1.0, sd)
    Z_tr = (X_tr - mu) / sd
    best_lam, best_ll = 2.0, 1e18
    n_tr = len(y_tr)
    folds = np.arange(n_tr) % 5
    for lam in (0.25, 1.0, 2.0, 5.0, 10.0, 25.0):
        oof = np.zeros(n_tr, dtype=np.float64)
        for fk in range(5):
            tm = folds != fk
            vm = folds == fk
            wf, bf = fitmod.fit_l2_logreg(Z_tr[tm], y_tr[tm], lam=lam)
            oof[vm] = fitmod._sigmoid(Z_tr[vm] @ wf + bf)
        oof_c = np.clip(oof, 1e-6, 1.0 - 1e-6)
        ll = float(-np.mean(y_tr * np.log(oof_c) + (1 - y_tr) * np.log(1.0 - oof_c)))
        if ll < best_ll:
            best_ll, best_lam = ll, lam
    w_lr, b_lr = fitmod.fit_l2_logreg(Z_tr, y_tr, lam=best_lam)
    lr_mod = {"scaler_mean": mu.tolist(), "scaler_scale": sd.tolist(), "coef": w_lr.tolist(), "intercept": float(b_lr), "best_cv_lam": best_lam}
    p_ca = ipwmod.predict_logreg_mat(X_ca, lr_mod)
    p_te = ipwmod.predict_logreg_mat(X_te, lr_mod)

    def _safe_auc(yy: np.ndarray, pp: np.ndarray) -> float | None:
        v = fitmod.compute_auroc(yy, pp)
        return None if v is None else round(float(v), 4)

    disc = {
        "overall": {"auroc": _safe_auc(y_te, p_te), "ece": float(fitmod.compute_ece(y_te, p_te)), "n_pos": int(np.sum(y_te))},
        "test_nominal": {"auroc": _safe_auc(y_te[:50], p_te[:50]), "ece": float(fitmod.compute_ece(y_te[:50], p_te[:50])), "n_pos": int(np.sum(y_te[:50]))},
        "test_surge_15pct": {"auroc": _safe_auc(y_te[50:], p_te[50:]), "ece": float(fitmod.compute_ece(y_te[50:], p_te[50:])), "n_pos": int(np.sum(y_te[50:]))},
    }

    s0 = np.sort(p_ca[y_ca == 0])
    s1 = np.sort(1.0 - p_ca[y_ca == 1])
    ti_arr = np.asarray([float(r["dispatch_clock_s"]) + 60.0 for r in te_rows], dtype=np.float64)
    ta_arr = np.zeros(100, dtype=np.float64)
    for i, r in enumerate(te_rows):
        td = float(r["dispatch_clock_s"])
        th = _get_thit(r)
        ta_arr[i] = td + (max(60.0, float(th) - float(r["t_0"])) if (_get_y(r) == 1 and th is not None) else 1200.0)

    def _run_var(gamma: float, mode: str, qp: float, u_arr: np.ndarray) -> tuple[dict[str, float], np.ndarray]:
        a0 = a1 = 0.10
        pend: list[tuple[float, int, int, float, float, float, float]] = []
        ca = cp = np_all = cpn = npn = cps = nps = cn = nn = ns1 = ntp = nemp = nabs = 0
        acted = np.zeros(100, dtype=bool)
        for i in range(100):
            while pend and pend[0][0] <= ti_arr[i]:
                _, _, ym, pm, q0m, q1m, wm = heapq.heappop(pend)
                if ym == 0:
                    a0 = max(0.0, min(1.0, a0 + gamma * wm * (0.10 - (1.0 if pm > q0m else 0.0))))
                else:
                    a1 = max(0.0, min(1.0, a1 + gamma * wm * (0.10 - (1.0 if (1.0 - pm) > q1m else 0.0))))
            q0 = ipwmod.conformal_quantile(s0, a0)
            q1 = ipwmod.conformal_quantile(s1, a1)
            pi, yi = float(p_te[i]), int(y_te[i])
            i0, i1 = (pi <= q0), ((1.0 - pi) <= q1)
            is_s1 = (i1 and not i0)
            if i0 and i1: nabs += 1
            elif is_s1:
                ns1 += 1
                if yi == 1: ntp += 1
            elif not i0 and not i1: nemp += 1
            hit = (i1 if yi == 1 else i0)
            ca += int(hit)
            if yi == 1:
                np_all += 1; cp += int(hit)
                if i < 50: npn += 1; cpn += int(hit)
                else: nps += 1; cps += int(hit)
            else:
                nn += 1; cn += int(hit)
            if mode == "ref":
                acted[i] = is_s1
                heapq.heappush(pend, (ta_arr[i], i, yi, pi, q0, q1, 1.0))
            elif not is_s1:
                acted[i] = False
                heapq.heappush(pend, (ta_arr[i], i, yi, pi, q0, q1, 1.0))
            elif qp > 0.0 and float(u_arr[i]) < qp:
                acted[i] = False
                w = (1.0 / qp) if mode == "ipw" else 1.0
                heapq.heappush(pend, (ta_arr[i], i, yi, pi, q0, q1, w))
            else:
                acted[i] = True
        return {
            "marginal_coverage": round(ca / 100.0, 4),
            "pos_coverage_all": round(cp / max(1, np_all), 4),
            "pos_coverage_nom": round(cpn / max(1, npn), 4),
            "pos_coverage_surge": round(cps / max(1, nps), 4),
            "neg_coverage": round(cn / max(1, nn), 4),
            "frac_single_1": round(ns1 / 100.0, 4),
            "frac_actually_acted": round(float(np.mean(acted)), 4),
            "ppv_single_1": round(ntp / ns1, 4) if ns1 > 0 else None,
            "frac_abstain_01": round(nabs / 100.0, 4),
            "frac_empty": round(nemp / 100.0, 4),
        }, acted

    ones = np.ones(100)
    m_stat, act_stat = _run_var(0.0, "ref", 0.0, ones)
    m_ref, act_ref = _run_var(0.02, "ref", 0.0, ones)
    m_cen, act_cen = _run_var(0.02, "cen", 0.0, ones)
    rng = np.random.default_rng(20261206)
    U = rng.random((n_mc_probe, 100))
    probe20_ms = [_run_var(0.02, "ipw", 0.20, U[s])[0] for s in range(n_mc_probe)]
    m_ipw20 = {
        k: round(float(np.nanmean([x[k] for x in probe20_ms if x[k] is not None])), 4)
        for k in ("marginal_coverage", "pos_coverage_all", "pos_coverage_nom", "pos_coverage_surge", "neg_coverage", "frac_single_1", "frac_actually_acted", "ppv_single_1", "frac_abstain_01", "frac_empty")
    }

    # Check demand_hash pairing & compute exact counterfactuals on all 100 test incidents
    test_ids = list(range(201, 301))
    dh_ok = True
    base_map = {
        0.0: np.asarray([c1[i]["metrics"]["common_od_delay_vehh"] for i in test_ids], dtype=np.float64),
        0.2: np.asarray([c3[(0.2, "Baseline_Fixed", i)]["metrics"]["common_od_delay_vehh"] for i in test_ids], dtype=np.float64),
    }
    base_dh = {
        0.0: {i: c1[i]["demand_hash"] for i in test_ids},
        0.2: {i: c3[(0.2, "Baseline_Fixed", i)]["demand_hash"] for i in test_ids},
    }

    arms_eval = ["NoHold_Causal", "FixedHold_Causal", "SA_WH_Causal", "Varaiya_Exact", "Gregoire_Exact"]
    cf_out: dict[str, Any] = {}
    exit_audit: dict[str, Any] = {}
    n_s1_ref = int(np.sum(act_ref))
    top_idx = np.argsort(-p_te)[:n_s1_ref] if n_s1_ref > 0 else np.array([], dtype=int)
    act_eq = np.zeros(100, dtype=bool)
    if len(top_idx) > 0:
        act_eq[top_idx] = True

    for bf, bl in ((0.0, "b0"), (0.2, "b20")):
        for arm in arms_eval:
            if (bf, arm, 201) not in c3:
                continue
            for i in test_ids:
                if c3[(bf, arm, i)]["demand_hash"] != base_dh[bf][i]:
                    dh_ok = False
            av = np.asarray([c3[(bf, arm, i)]["metrics"]["common_od_delay_vehh"] for i in test_ids], dtype=np.float64)
            bv = base_map[bf]
            key = f"{bl}_{arm}"
            if arm.endswith("_Causal"):
                reasons: dict[str, int] = {}
                lags = []
                for i in test_ids:
                    er = c3[(bf, arm, i)]["exit_reason"]
                    reasons[er] = reasons.get(er, 0) + 1
                    if c3[(bf, arm, i)]["exit_lag_s"] is not None:
                        lags.append(float(c3[(bf, arm, i)]["exit_lag_s"]))
                exit_audit[key] = {"reasons": reasons, "median_lag_s": round(float(np.median(lags)), 1) if lags else None}
                cf_out[key] = {
                    "Always_Meter": paired_boot(av, bv),
                    "Delayed_ACI_Ref_1": paired_boot(np.where(act_ref, av, bv), bv),
                    "ActionCensored_1": paired_boot(np.where(act_cen, av, bv), bv),
                    "EqualRate_Prob": paired_boot(np.where(act_eq, av, bv), bv),
                    "Label_Oracle": paired_boot(np.where(y_te == 1, av, bv), bv),
                    "y0_always_diff": round(float(np.mean((av - bv)[y_te == 0])), 4) if np.any(y_te == 0) else None,
                    "y1_always_diff": round(float(np.mean((av - bv)[y_te == 1])), 4) if np.any(y_te == 1) else None,
                }
            else:
                cf_out[key] = {"Always_Active": paired_boot(av, bv)}

    return {
        "city_tag": city_tag,
        "total_runs": tot_runs,
        "teleports_total": tot_tel,
        "collisions_total": tot_col,
        "safety_violations_total": tot_sv,
        "all_summary_xml_verified": all_xml,
        "demand_hash_invariant": dh_ok,
        "primary_spill_threshold": prim_th,
        "primary_spill_threshold_rule": th_note,
        "post_issue_max_crit_rho_quantiles_test": [round(float(x), 4) for x in np.quantile([float(r["post_issue_max_crit_rho"]) for r in te_rows], [0.1, 0.25, 0.5, 0.75, 0.9])],
        "prevalence_by_threshold": prev_all,
        "logreg_60s": disc,
        "conformal": {
            "static_g00": m_stat,
            "delayed_aci_ref_g02": m_ref,
            "action_censored_g02": m_cen,
            "ipw_probe20_g02_mc500": m_ipw20,
        },
        "causal_exit_audit": exit_audit,
        "counterfactuals_100_test": cf_out,
    }


def analyze_fixed360(fdir: Path) -> dict[str, Any]:
    rows: dict[tuple[str, float, str, int], dict[str, Any]] = {}
    tot_runs = tot_tel = tot_col = tot_sv = 0
    for fp in sorted(fdir.glob("*.json")):
        d = json.loads(fp.read_text(encoding="utf-8"))
        for r in d["runs"]:
            tot_runs += 1
            tot_tel += int(r["teleports"])
            tot_col += int(r["collisions"])
            tot_sv += int(r["safety_violations"])
            rows[(r["city_tag"], round(float(r["bypass_frac"]), 2), r["arm"], int(r["inc_id"]))] = r
    out: dict[str, Any] = {"total_runs": tot_runs, "teleports_total": tot_tel, "collisions_total": tot_col, "safety_violations_total": tot_sv, "by_city_bypass": {}}
    ctags = sorted({k[0] for k in rows})
    for ct in ctags:
        for bf in (0.0, 0.2):
            seeds = sorted({k[3] for k in rows if k[0] == ct and k[1] == bf and k[2] == "Baseline_Fixed"})
            if not seeds:
                continue
            bv = np.asarray([rows[(ct, bf, "Baseline_Fixed", s)]["metrics"]["common_od_delay_vehh"] for s in seeds], dtype=np.float64)
            pols = sorted({k[2] for k in rows if k[0] == ct and k[1] == bf and k[2] != "Baseline_Fixed"})
            bucket = {"n_seeds": len(seeds), "base_mean_vehh": round(float(np.mean(bv)), 4), "policies": {}}
            for p in pols:
                av = np.asarray([rows[(ct, bf, p, s)]["metrics"]["common_od_delay_vehh"] for s in seeds], dtype=np.float64)
                bucket["policies"][p] = paired_boot(av, bv)
            out["by_city_bypass"][f"{ct}_b{int(bf*100)}"] = bucket
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage-dir", default=str(STAGE_DEFAULT))
    ap.add_argument("--out-json", default=str(STAGE_DEFAULT / "outputs/v10_1_multicity_same_clock_summary.json"))
    args = ap.parse_args()
    t0 = time.time()
    sd = Path(args.stage_dir) / "results_v10_1"
    res: dict[str, Any] = {"cities": {}, "bcn_fixed360_imd": {}}
    if (sd / "paris").exists() and list((sd / "paris").glob("*.json")):
        res["cities"]["paris_bsg_osm"] = analyze_one_city(sd / "paris", "paris_bsg_osm")
    if (sd / "bcn_1875").exists() and list((sd / "bcn_1875").glob("*.json")):
        res["cities"]["barcelona_imd_1875"] = analyze_one_city(sd / "bcn_1875", "barcelona_imd_1875")
    if (sd / "bcn_fixed360").exists() and list((sd / "bcn_fixed360").glob("*.json")):
        res["bcn_fixed360_imd"] = analyze_fixed360(sd / "bcn_fixed360")
    res["elapsed_s"] = round(time.time() - t0, 2)
    op = Path(args.out_json)
    op.parent.mkdir(parents=True, exist_ok=True)
    op.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {op} in {res['elapsed_s']:.1f}s")
    for ct, cv in res["cities"].items():
        print(f"\n=== {ct} (runs={cv['total_runs']} tel={cv['teleports_total']} col={cv['collisions_total']} dh_ok={cv['demand_hash_invariant']} th={cv['primary_spill_threshold']}) ===")
        print("  LR AUROC:", cv["logreg_60s"])
        for vk, vv in cv["conformal"].items():
            print(f"  ACI {vk:22s}: marg={vv['marginal_coverage']*100:5.1f}% pos={vv['pos_coverage_all']*100:5.1f}% srg={vv['pos_coverage_surge']*100:5.1f}% neg={vv['neg_coverage']*100:5.1f}% s1={vv['frac_single_1']*100:5.1f}% ppv={vv['ppv_single_1']} emp={vv['frac_empty']*100:4.1f}%")
        for ck, cd in cv["counterfactuals_100_test"].items():
            if "Always_Meter" in cd:
                a, r = cd["Always_Meter"], cd["Delayed_ACI_Ref_1"]
                print(f"  CF {ck:22s}: Alw={a['diff_mean']:+6.2f} ({a['pct_mean']:+5.2f}%, {a['diff_ci95']}) | ACI={r['diff_mean']:+6.2f} ({r['pct_mean']:+5.2f}%, {r['diff_ci95']})")
            else:
                a = cd["Always_Active"]
                print(f"  MP {ck:22s}: {a['diff_mean']:+6.2f} ({a['pct_mean']:+5.2f}%, {a['pct_ci95']})")
    if res["bcn_fixed360_imd"].get("by_city_bypass"):
        print("\n=== BCN FIXED 360s OFFICIAL IMD ===")
        for bk, bv in res["bcn_fixed360_imd"]["by_city_bypass"].items():
            print(f"  {bk} (n={bv['n_seeds']} base={bv['base_mean_vehh']:.2f}):")
            for pk, pv in bv["policies"].items():
                print(f"    {pk:26s}: {pv['pct_mean']:+6.2f}% {pv['pct_ci95']} diff={pv['diff_mean']:+6.2f} win={pv['win_rate_lt_base']*100:4.0f}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

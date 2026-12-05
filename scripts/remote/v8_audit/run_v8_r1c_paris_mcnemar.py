#!/usr/bin/env python3
"""v8.0 Stage V8-1C: Paris OpenData 1-Hour Permanent Loop Archive — Exact 1:1 Paired McNemar
Discordant-Pair Test + Day/Corridor-Clustered Paired Bootstrap 95% CIs (F13)."""

from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from datetime import datetime, timezone
import gzip
import json
import math
from pathlib import Path
import time
from zoneinfo import ZoneInfo

import numpy as np

TZ_PARIS = ZoneInfo("Europe/Paris")


def mcnemar_exact_two_sided(n10: int, n01: int) -> float:
    """Exact two-sided binomial McNemar p-value on discordant pair counts (real=1,plc=0) vs (real=0,plc=1)."""
    m = n10 + n01
    if m == 0:
        return 1.0
    k = min(n10, n01)
    denom = 2.0 ** m
    tail = sum(math.comb(m, i) for i in range(0, k + 1)) / denom
    return min(1.0, 2.0 * tail)


def paired_mcnemar_and_clustered_boot(
    r_vals: list[int],
    p_vals: list[int],
    cluster_keys: list[str],
    n_boot: int = 10000,
    seed: int = 20261205,
) -> dict:
    """Exact paired McNemar test + pair-level AND day-clustered bootstrap 95% CIs for paired risk difference & RR."""
    n = len(r_vals)
    assert n == len(p_vals) == len(cluster_keys)
    if n == 0:
        return {"n_pairs": 0}
    ra = np.array(r_vals, dtype=np.int64)
    pa = np.array(p_vals, dtype=np.int64)
    n11 = int(np.sum((ra == 1) & (pa == 1)))
    n10 = int(np.sum((ra == 1) & (pa == 0)))
    n01 = int(np.sum((ra == 0) & (pa == 1)))
    n00 = int(np.sum((ra == 0) & (pa == 0)))
    p_mcnemar = mcnemar_exact_two_sided(n10, n01)

    diff = (ra - pa).astype(np.float64)
    rng = np.random.default_rng(seed)

    # 1. Pair-level bootstrap (matches 1:1 matched design)
    idx_p = rng.integers(0, n, size=(n_boot, n))
    b_r = np.mean(ra[idx_p], axis=1)
    b_p = np.mean(pa[idx_p], axis=1)
    b_diff = b_r - b_p
    b_rr = b_r / np.maximum(1e-9, b_p)
    d_lo, d_hi = np.quantile(b_diff, [0.025, 0.975])
    rr_lo, rr_hi = np.quantile(b_rr, [0.025, 0.975])

    # 2. Day/corridor-clustered paired bootstrap
    by_c: dict[str, list[int]] = defaultdict(list)
    for i, ck in enumerate(cluster_keys):
        by_c[ck].append(i)
    ckeys = sorted(by_c.keys())
    K = len(ckeys)
    c_r = np.array([int(np.sum(ra[by_c[k]])) for k in ckeys], dtype=np.float64)
    c_p = np.array([int(np.sum(pa[by_c[k]])) for k in ckeys], dtype=np.float64)
    c_n = np.array([len(by_c[k]) for k in ckeys], dtype=np.float64)
    idx_c = rng.integers(0, K, size=(n_boot, K))
    bc_r = np.sum(c_r[idx_c], axis=1) / np.maximum(1.0, np.sum(c_n[idx_c], axis=1))
    bc_p = np.sum(c_p[idx_c], axis=1) / np.maximum(1.0, np.sum(c_n[idx_c], axis=1))
    cd_lo, cd_hi = np.quantile(bc_r - bc_p, [0.025, 0.975])
    crr_lo, crr_hi = np.quantile(bc_r / np.maximum(1e-9, bc_p), [0.025, 0.975])

    r_rate = float(np.mean(ra))
    p_rate = float(np.mean(pa))
    return {
        "n_pairs": n,
        "n_clusters": K,
        "paired_2x2_table": {"n11_both": n11, "n10_real_only": n10, "n01_placebo_only": n01, "n00_neither": n00},
        "real_rate": round(r_rate, 4),
        "placebo_rate": round(p_rate, 4),
        "rate_ratio": round(r_rate / max(1e-9, p_rate), 3),
        "paired_diff": round(float(np.mean(diff)), 4),
        "paired_diff_ci95": [round(float(d_lo), 4), round(float(d_hi), 4)],
        "rate_ratio_ci95": [round(float(rr_lo), 3), round(float(rr_hi), 3)],
        "clustered_paired_diff_ci95": [round(float(cd_lo), 4), round(float(cd_hi), 4)],
        "clustered_rate_ratio_ci95": [round(float(crr_lo), 3), round(float(crr_hi), 3)],
        "mcnemar_exact_two_sided_p": float(f"{p_mcnemar:.6e}"),
    }


def compute_auroc(y: np.ndarray, s: np.ndarray) -> float | None:
    y = np.asarray(y, dtype=np.int64)
    s = np.asarray(s, dtype=np.float64)
    n1, n0 = int(np.sum(y == 1)), int(np.sum(y == 0))
    if n1 == 0 or n0 == 0:
        return None
    order = np.argsort(s, kind="mergesort")
    sr, yr = s[order], y[order]
    ranks = np.empty(len(s), dtype=np.float64)
    i = 0
    while i < len(sr):
        j = i + 1
        while j < len(sr) and sr[j] == sr[i]:
            j += 1
        ranks[i:j] = 0.5 * (i + j - 1) + 1.0
        i = j
    return round((float(np.sum(ranks[yr == 1])) - n1 * (n1 + 1) / 2.0) / (n1 * n0), 4)


def local_wk_hod_day(epoch_h: int) -> tuple[int, int, str, str]:
    dt = datetime.fromtimestamp(epoch_h * 3600, tz=timezone.utc).astimezone(TZ_PARIS)
    return (1 if dt.weekday() >= 5 else 0), dt.hour, dt.strftime("%Y-%m-%d"), dt.tzname() or ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--s0-root", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0")
    ap.add_argument("--out-json", required=True)
    args = ap.parse_args()

    t0 = time.monotonic()
    p_dir = Path(args.s0_root) / "paris_external"
    dev_files = sorted(
        list((p_dir / "dev_2026_05_09").glob("paris_*.csv.gz"))
        + list((p_dir / "dev_2026_09").glob("paris_*.csv.gz"))
    )
    topo = json.loads((p_dir / "paris_directed_topology.json").read_text(encoding="utf-8"))
    up1 = topo["upstream_1hop"]
    undir: dict[str, set[str]] = defaultdict(set)
    for a, ups in up1.items():
        for u in ups:
            undir[a].add(u)
            undir[u].add(a)

    series: dict[str, dict[int, tuple[int, float | None, float | None]]] = defaultdict(dict)
    tz_names_seen: dict[str, int] = defaultdict(int)
    for gz in dev_files:
        with gzip.open(gz, "rt", encoding="utf-8-sig", errors="replace", newline="") as f:
            for r in csv.DictReader(f, delimiter=";"):
                iu = (r.get("iu_ac") or "").strip()
                ts = (r.get("t_1h") or "").strip()
                if not iu or not ts:
                    continue
                if ts.endswith("Z"):
                    ts = ts[:-1] + "+00:00"
                try:
                    dt = datetime.fromisoformat(ts)
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=timezone.utc)
                    h = int(round(dt.timestamp() // 3600))
                except ValueError:
                    continue
                eb = (r.get("etat_barre") or "").strip()
                st = 1 if eb == "Ouvert" else (2 if eb == "Barré" else 0)
                qs, ks = (r.get("q") or "").strip(), (r.get("k") or "").strip()
                series[iu][h] = (st, float(qs) if qs else None, float(ks) if ks else None)

    for h in sorted({h for hm in series.values() for h in hm}):
        _, _, _, tzn = local_wk_hod_day(h)
        tz_names_seen[tzn] += 1

    raw_eps: list[dict] = []
    barre_h: dict[str, set[int]] = defaultdict(set)
    for iu, hmap in series.items():
        hs = sorted(hmap.keys())
        for h in hs:
            if hmap[h][0] == 2:
                barre_h[iu].add(h)
        i, n = 0, len(hs)
        while i < n:
            h = hs[i]
            if hmap[h][0] == 2 and hmap.get(h - 1, (0, None, None))[0] == 1:
                ts, j = h, h
                while hmap.get(j, (0, None, None))[0] == 2:
                    j += 1
                tc = j
                dur = tc - ts
                if 1 <= dur <= 24 and hmap.get(tc, (0, None, None))[0] == 1:
                    raw_eps.append({"arc": iu, "ts": ts, "tc": tc, "dur_h": dur})
                while i < n and hs[i] < tc:
                    i += 1
                continue
            i += 1

    parent = list(range(len(raw_eps)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    by_arc: dict[str, list[int]] = defaultdict(list)
    for idx, e in enumerate(raw_eps):
        by_arc[e["arc"]].append(idx)
    nb2 = {a: ({a} | undir[a] | {y for x in undir[a] for y in undir[x]}) for a in by_arc}
    for idx, e in enumerate(raw_eps):
        for nb in nb2[e["arc"]]:
            for jdx in by_arc.get(nb, []):
                if jdx > idx and not (raw_eps[jdx]["tc"] < e["ts"] - 1 or raw_eps[jdx]["ts"] > e["tc"] + 1):
                    ra, rb = find(idx), find(jdx)
                    if ra != rb:
                        parent[ra] = rb
    cls: dict[int, list[dict]] = defaultdict(list)
    for idx, e in enumerate(raw_eps):
        cls[find(idx)].append(e)

    rel = set()
    for e in raw_eps:
        rel.add(e["arc"])
        for u1 in up1.get(e["arc"], []):
            rel.add(u1)

    obs_by_key: dict[tuple[str, int, int], list[tuple[int, float]]] = defaultdict(list)
    q_by_arc: dict[str, list[tuple[int, float]]] = defaultdict(list)
    for a in rel:
        excl = {h + d for h in barre_h[a] for d in range(-3, 4)}
        for h, (st, qv, kv) in sorted(series.get(a, {}).items()):
            if st != 1 or h in excl:
                continue
            wk, hod, _, _ = local_wk_hod_day(h)
            if kv is not None and 0.0 <= kv <= 100.0:
                obs_by_key[(a, wk, hod)].append((h, kv))
            if qv is not None and qv >= 0.0:
                q_by_arc[a].append((h, qv))

    def get_k_stats(arc: str, ts_ref: int, wk: int, hod: int, causal_only: bool) -> tuple[float, float] | None:
        arr = obs_by_key.get((arc, wk, hod), [])
        vals = [kv for hh, kv in arr if (ts_ref - 45 * 24) <= hh <= (ts_ref - 24)] if causal_only else [kv for _, kv in arr]
        if len(vals) < 4:
            return None
        return float(np.median(vals)), float(np.quantile(vals, 0.90))

    def get_qcap(arc: str, ts_ref: int, causal_only: bool) -> float:
        arr = q_by_arc.get(arc, [])
        vals = [qv for hh, qv in arr if (ts_ref - 45 * 24) <= hh <= (ts_ref - 24)] if causal_only else [qv for _, qv in arr]
        return max(float(np.quantile(vals, 0.95)), 50.0) if len(vals) >= 24 else 500.0

    def eval_cohort(causal_only: bool) -> dict:
        reals: list[dict] = []
        matched_reals: list[dict] = []
        plcs: list[dict] = []

        def eval_one(cid: int, arc: str, u1: str, ts: int, tc: int, dur: int) -> dict | None:
            def is_c(h: int) -> bool | None:
                rec = series.get(u1, {}).get(h)
                if not rec or rec[2] is None:
                    return None
                wk, hod, _, _ = local_wk_hod_day(h)
                st = get_k_stats(u1, ts, wk, hod, causal_only)
                if not st:
                    return None
                return (rec[2] > max(st[1], 15.0)) and ((rec[2] - st[0]) >= 5.0)

            pre = is_c(ts - 1)
            if pre is None or pre:
                return None
            act = [is_c(h) for h in range(ts, tc)]
            pst = [is_c(h) for h in range(tc, tc + dur)]
            if sum(x is not None for x in act) < max(1, int(0.75 * len(act))):
                return None
            if sum(x is not None for x in pst) < max(1, int(0.75 * len(pst))):
                return None
            a_hit = any(x is True for x in act)
            p_hit = any(x is True for x in pst)
            q_pre = series.get(u1, {}).get(ts - 1, (0, None, None))[1]
            qcap = get_qcap(u1, ts, causal_only)
            rho0 = min(max((q_pre or 0.0) / qcap, 0.0), 1.3)
            sow = min(0.92, max(0.02, rho0 * 0.85))
            phi = rho0 * dur
            psi = phi / max(1.0 - sow, 0.08)
            _, hod, day_str, _ = local_wk_hod_day(ts)
            return {
                "cid": cid, "arc": arc, "day": day_str, "dur_h": dur,
                "prop_dm": int(a_hit or p_hit),
                "sh_n_dm": int((not a_hit) and p_hit),
                "sh_b_dm": int(p_hit),
                "rho0": rho0, "phi": phi, "psi": psi,
            }

        for cid, eps in sorted(cls.items()):
            e = max(eps, key=lambda x: (x["dur_h"], -x["ts"]))
            ts, tc, dur = e["ts"], e["tc"], e["dur_h"]
            u1s = [u for u in up1.get(e["arc"], []) if series.get(u, {}).get(ts - 1, (0, None, None))[0] == 1 and not any(series.get(u, {}).get(h, (0, None, None))[0] == 2 for h in range(ts, tc + dur))]
            if not u1s:
                continue
            u1 = u1s[0]
            rec = eval_one(cid, e["arc"], u1, ts, tc, dur)
            if rec is None:
                continue
            reals.append(rec)
            for sh_days in (-7, 7, -14, 14):
                pts = ts + sh_days * 24
                ptc = pts + dur
                if any(h in barre_h[e["arc"]] or h in barre_h[u1] for h in range(pts - 2, ptc + dur + 2)):
                    continue
                if series.get(e["arc"], {}).get(pts, (0, None, None))[0] != 1:
                    continue
                prec = eval_one(cid, e["arc"], u1, pts, ptc, dur)
                if prec is not None:
                    matched_reals.append(rec)
                    plcs.append(prec)
                    break

        days_k = [r["day"] for r in matched_reals]
        arcs_k = [r["arc"] for r in matched_reals]
        return {
            "n_full_unpaired_real": len(reals),
            "n_matched_pairs": len(matched_reals),
            "paired_1to1_mcnemar_day_clustered": {
                "prop_dm": paired_mcnemar_and_clustered_boot([r["prop_dm"] for r in matched_reals], [p["prop_dm"] for p in plcs], days_k),
                "sh_b_dm": paired_mcnemar_and_clustered_boot([r["sh_b_dm"] for r in matched_reals], [p["sh_b_dm"] for p in plcs], days_k),
                "sh_n_dm": paired_mcnemar_and_clustered_boot([r["sh_n_dm"] for r in matched_reals], [p["sh_n_dm"] for p in plcs], days_k),
            },
            "paired_1to1_mcnemar_arc_clustered": {
                "prop_dm": paired_mcnemar_and_clustered_boot([r["prop_dm"] for r in matched_reals], [p["prop_dm"] for p in plcs], arcs_k),
                "sh_b_dm": paired_mcnemar_and_clustered_boot([r["sh_b_dm"] for r in matched_reals], [p["sh_b_dm"] for p in plcs], arcs_k),
            },
            "matched_real_auroc_psi": compute_auroc(np.array([r["prop_dm"] for r in matched_reals]), np.array([r["psi"] for r in matched_reals])),
        }

    summary = {
        "stage": "V8_1C_paris_mcnemar_discordant_pairs_and_clustered_ci",
        "timezone": "Europe/Paris",
        "tz_names_observed": dict(tz_names_seen),
        "n_files": len(dev_files),
        "n_raw_closures": len(raw_eps),
        "n_clusters": len(cls),
        "strictly_causal_past_only_baseline": eval_cohort(causal_only=True),
        "archive_baseline_reference": eval_cohort(causal_only=False),
        "elapsed_s": round(time.monotonic() - t0, 2),
    }
    out_p = Path(args.out_json)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    p_mc = summary["strictly_causal_past_only_baseline"]["paired_1to1_mcnemar_day_clustered"]["prop_dm"]
    print(json.dumps({"ok": True, "n_pairs": p_mc["n_pairs"], "mcnemar_p": p_mc["mcnemar_exact_two_sided_p"], "table": p_mc["paired_2x2_table"], "elapsed_s": summary["elapsed_s"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""v7.0 Stage V7-1C: Paris OpenData 1-Hour Permanent Loop Archive — Exact 1:1 Paired Real-vs-Placebo
Subset Alongside Full Unpaired Cohort (Europe/Paris IANA DST + Strictly Past-Only Causal Baseline)."""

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


def fisher_exact_two_sided(a: int, b: int, c: int, d: int) -> float:
    n = a + b + c + d
    r1 = a + b
    c1 = a + c
    denom = math.comb(n, c1)
    if denom == 0:
        return 1.0

    def ph(x: int) -> float:
        return (math.comb(r1, x) * math.comb(n - r1, c1 - x)) / denom

    po = ph(a)
    s = 0.0
    for x in range(max(0, c1 - (n - r1)), min(r1, c1) + 1):
        px = ph(x)
        if px <= po * (1.0 + 1e-12):
            s += px
    return min(1.0, s)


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


def cluster_boot_rate(cids: list[int], vals: list[int], n_boot: int = 2000, seed: int = 20261204) -> dict:
    n = len(vals)
    if n == 0:
        return {"n": 0, "rate": None, "ci95": None}
    by_c: dict[int, list[int]] = defaultdict(list)
    for c, v in zip(cids, vals):
        by_c[c].append(int(v))
    keys = sorted(by_c.keys())
    sums = np.array([sum(by_c[k]) for k in keys], dtype=np.float64)
    cnts = np.array([len(by_c[k]) for k in keys], dtype=np.float64)
    rate = float(np.sum(sums) / max(1.0, np.sum(cnts)))
    if len(keys) < 5:
        return {"n": n, "n_clusters": len(keys), "rate": round(rate, 4), "ci95": None}
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(keys), size=(n_boot, len(keys)))
    br = np.sum(sums[idx], axis=1) / np.maximum(1.0, np.sum(cnts[idx], axis=1))
    lo, hi = np.quantile(br, [0.025, 0.975])
    return {"n": n, "n_clusters": len(keys), "rate": round(rate, 4), "ci95": [round(float(lo), 4), round(float(hi), 4)]}


def paired_diff_boot(r_vals: list[int], p_vals: list[int], n_boot: int = 2000, seed: int = 20261204) -> dict:
    n = len(r_vals)
    assert n == len(p_vals)
    if n == 0:
        return {"n_pairs": 0}
    ra = np.array(r_vals, dtype=np.float64)
    pa = np.array(p_vals, dtype=np.float64)
    diff = ra - pa
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n, size=(n_boot, n))
    bd = np.mean(diff[idx], axis=1)
    lo, hi = np.quantile(bd, [0.025, 0.975])
    a, b = int(np.sum(ra)), int(n - np.sum(ra))
    c, d = int(np.sum(pa)), int(n - np.sum(pa))
    return {
        "n_pairs": n,
        "real_rate": round(float(np.mean(ra)), 4),
        "placebo_rate": round(float(np.mean(pa)), 4),
        "rate_ratio": round(float(np.mean(ra)) / max(1e-9, float(np.mean(pa))), 3),
        "paired_diff": round(float(np.mean(diff)), 4),
        "paired_diff_ci95": [round(float(lo), 4), round(float(hi), 4)],
        "fisher_two_sided_p": float(f"{fisher_exact_two_sided(a, b, c, d):.6e}"),
    }


def local_wk_hod(epoch_h: int) -> tuple[int, int, str]:
    dt = datetime.fromtimestamp(epoch_h * 3600, tz=timezone.utc).astimezone(TZ_PARIS)
    return (1 if dt.weekday() >= 5 else 0), dt.hour, dt.tzname() or ""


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
        _, _, tzn = local_wk_hod(h)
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
            wk, hod, _ = local_wk_hod(h)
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
                wk, hod, _ = local_wk_hod(h)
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
            _, hod, _ = local_wk_hod(ts)
            return {
                "cid": cid, "dur_h": dur, "daytime": int(7 <= hod <= 20),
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

        def grp_stats(sub: list[dict]) -> dict:
            if len(sub) < 10:
                return {"n": len(sub)}
            y = np.array([r["prop_dm"] for r in sub])
            cids = [r["cid"] for r in sub]
            return {
                "n": len(sub),
                "prop_dm": cluster_boot_rate(cids, [r["prop_dm"] for r in sub]),
                "sh_n_dm": cluster_boot_rate(cids, [r["sh_n_dm"] for r in sub]),
                "sh_b_dm": cluster_boot_rate(cids, [r["sh_b_dm"] for r in sub]),
                "auroc_rho0": compute_auroc(y, np.array([r["rho0"] for r in sub])),
                "auroc_phi": compute_auroc(y, np.array([r["phi"] for r in sub])),
                "auroc_psi": compute_auroc(y, np.array([r["psi"] for r in sub])),
            }

        return {
            "full_unpaired_real": grp_stats(reals),
            "paired_1to1_real": grp_stats(matched_reals),
            "paired_1to1_placebo": grp_stats(plcs),
            "paired_1to1_comparisons": {
                "prop_dm": paired_diff_boot([r["prop_dm"] for r in matched_reals], [p["prop_dm"] for p in plcs]),
                "sh_b_dm": paired_diff_boot([r["sh_b_dm"] for r in matched_reals], [p["sh_b_dm"] for p in plcs]),
                "sh_n_dm": paired_diff_boot([r["sh_n_dm"] for r in matched_reals], [p["sh_n_dm"] for p in plcs]),
            },
        }

    summary = {
        "stage": "V7_1C_paris_iana_1to1_paired_and_full_audit",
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
    print(json.dumps({"ok": True, "n_pairs": len(summary["strictly_causal_past_only_baseline"]["paired_1to1_comparisons"]["prop_dm"]), "elapsed_s": summary["elapsed_s"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

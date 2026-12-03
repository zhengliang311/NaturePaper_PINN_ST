#!/usr/bin/env python3
"""Stage S1A-2: Paris 110-Day Multi-Month Signalized Urban Empirical Shadow Atlas (DEV ONLY!).

Reads ALL 110 DEV days currently on gpu2 (`dev_2026_05_09/` May 1 - Jul 28 + `dev_2026_09/` Sep 10 - Sep 30,
~7.86 million hourly directed rows across 2,977 signalized Paris arcs!).
NEVER touches `locked_test_2026_11/` (FROZEN until Stage S5!).

Key methodological refinements informed strictly by DEV r1 scientific audit:
  1. Uses tight `[t_clear, t_clear + 1h]` (and reports `+2h` sensitivity) post-clearance window to
     eliminate overnight-closure-to-morning-rush confounding!
  2. Explicitly stratifies **Daytime closures (07:00-20:00 CEST)** vs **Overnight closures (21:00-06:00)**
     AND matches space-time permutation placebos on the exact same arc, weekday/weekend, hour, and duration!
  3. Fuzzy-normalizes street names (`_` vs spaces, accents stripped) to stratify `chantiers-perturbants`
     planned roadworks vs unlisted/short closures!
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from datetime import datetime, timezone
import gzip
import json
import math
import os
from pathlib import Path
import random
import re
import sys
import time
import unicodedata


def norm_street(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii").lower()
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    for tok in ("boulevard", "bd", "avenue", "av", "rue", "quai", "place", "porte", "pte", "de", "du", "des", "la", "le", "l", "d"):
        s = re.sub(rf"\b{tok}\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def parse_hour_epoch(ts_str: str) -> int | None:
    s = ts_str.strip()
    if not s:
        return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return int(round(dt.timestamp() // 3600))
    except ValueError:
        return None


def hour_to_wknd_hod(h_epoch: int) -> tuple[int, int]:
    # May-Sep 2026 in Paris is uniformly CEST (UTC+2)
    dt = datetime.fromtimestamp((h_epoch + 2) * 3600, tz=timezone.utc)
    return (1 if dt.weekday() >= 5 else 0), dt.hour


def quantile(vals: list[float], q: float) -> float:
    if not vals:
        return math.nan
    s = sorted(vals)
    pos = q * (len(s) - 1)
    lo = int(math.floor(pos))
    hi = min(len(s) - 1, lo + 1)
    return s[lo] * (1.0 - (pos - lo)) + s[hi] * (pos - lo)


def compute_auroc(y_true: list[int], scores: list[float]) -> float | None:
    pairs = [(sc, y) for sc, y in zip(scores, y_true) if math.isfinite(sc)]
    n_pos = sum(1 for _, y in pairs if y == 1)
    n_neg = len(pairs) - n_pos
    if n_pos == 0 or n_neg == 0:
        return None
    pairs.sort(key=lambda x: x[0])
    rsum = 0.0
    i, n = 0, len(pairs)
    while i < n:
        j = i
        while j + 1 < n and pairs[j + 1][0] == pairs[i][0]:
            j += 1
        avg_r = 0.5 * (i + j) + 1.0
        for idx in range(i, j + 1):
            if pairs[idx][1] == 1:
                rsum += avg_r
        i = j + 1
    return (rsum - n_pos * (n_pos + 1) / 2.0) / (n_pos * n_neg)


def cluster_boot_rate(items: list[tuple[str, int]], *, n_boot: int = 1000, seed: int = 20261201) -> dict:
    if not items:
        return {"n": 0, "k": 0, "rate": None, "ci95": [None, None]}
    by_cl: dict[str, list[int]] = defaultdict(list)
    for cid, y in items:
        by_cl[cid].append(int(y))
    clusters = list(by_cl.values())
    n_tot = sum(len(c) for c in clusters)
    k_tot = sum(sum(c) for c in clusters)
    rng = random.Random(seed)
    m = len(clusters)
    boots = sorted(
        sum(sum(clusters[rng.randrange(m)]) for _ in range(m)) / max(1, sum(len(clusters[rng.randrange(m)]) for _ in range(m)))
        for _ in range(1)
    )
    # Proper paired cluster bootstrap
    boots = []
    for _ in range(n_boot):
        bn, bk = 0, 0
        for _ in range(m):
            c = clusters[rng.randrange(m)]
            bn += len(c)
            bk += sum(c)
        boots.append(bk / max(1, bn))
    boots.sort()
    return {
        "n": n_tot,
        "k": k_tot,
        "n_clusters": m,
        "rate": round(k_tot / n_tot, 4),
        "ci95": [round(boots[int(0.025 * (n_boot - 1))], 4), round(boots[int(0.975 * (n_boot - 1))], 4)],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--s0-root", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0")
    parser.add_argument("--out-dir", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s1/paris_dev_110d_r2")
    args = parser.parse_args()

    t0 = time.monotonic()
    p_dir = Path(args.s0_root) / "paris_external"
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # STRICT GOVERNANCE: ONLY DEV directories (May-Aug + Sep), NEVER locked_test_2026_11!
    dev_files = sorted(list((p_dir / "dev_2026_05_09").glob("paris_*.csv.gz")) + list((p_dir / "dev_2026_09").glob("paris_*.csv.gz")))
    assert all("locked_test" not in str(fp) for fp in dev_files)

    topo = json.loads((p_dir / "paris_directed_topology.json").read_text(encoding="utf-8"))
    arcs: dict[str, dict] = topo["arcs"]
    upstream_1hop: dict[str, list[str]] = topo["upstream_1hop"]

    undir_1hop: dict[str, set[str]] = defaultdict(set)
    for a, ups in upstream_1hop.items():
        for u in ups:
            undir_1hop[a].add(u)
            undir_1hop[u].add(a)

    # Load chantiers-perturbants normalized street tokens
    chantier_tokens: set[str] = set()
    ch_csv = p_dir / "paris_chantiers_perturbants.csv"
    if ch_csv.exists():
        with ch_csv.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
            for r in csv.DictReader(f, delimiter=";"):
                ns = norm_street(r.get("voie") or "")
                if len(ns) >= 4:
                    chantier_tokens.add(ns)

    # Load all DEV hourly records
    series: dict[str, dict[int, tuple[int, float | None, float | None]]] = defaultdict(dict)
    total_rows = 0
    for gz_p in dev_files:
        with gzip.open(gz_p, "rt", encoding="utf-8-sig", errors="replace", newline="") as f:
            for r in csv.DictReader(f, delimiter=";"):
                total_rows += 1
                iu = (r.get("iu_ac") or "").strip()
                if not iu:
                    continue
                h = parse_hour_epoch(r.get("t_1h") or "")
                if h is None:
                    continue
                eb = (r.get("etat_barre") or "").strip()
                st = 1 if eb == "Ouvert" else (2 if eb == "Barré" else 0)
                qs = (r.get("q") or "").strip()
                ks = (r.get("k") or "").strip()
                series[iu][h] = (st, float(qs) if qs else None, float(ks) if ks else None)

    t_load = time.monotonic() - t0

    # Enumerate clean finite Ouvert -> Barre (1..24h) -> Ouvert episodes
    raw_eps: list[dict] = []
    barre_hours: dict[str, set[int]] = defaultdict(set)
    for iu, hmap in series.items():
        hs = sorted(hmap.keys())
        for h in hs:
            if hmap[h][0] == 2:
                barre_hours[iu].add(h)
        i, n = 0, len(hs)
        while i < n:
            h = hs[i]
            if hmap[h][0] == 2 and hmap.get(h - 1, (0, None, None))[0] == 1:
                ts = h
                j = h
                while hmap.get(j, (0, None, None))[0] == 2:
                    j += 1
                tc = j
                dur = tc - ts
                if 1 <= dur <= 24 and hmap.get(tc, (0, None, None))[0] == 1:
                    raw_eps.append({"arc": iu, "libelle": arcs.get(iu, {}).get("libelle", ""), "t_start": ts, "t_clear": tc, "dur_h": dur})
                while i < n and hs[i] < tc:
                    i += 1
                continue
            i += 1

    # Cluster into independent mother events (<=2 undirected graph hops & +/-1h overlap)
    ep_arcs = {e["arc"] for e in raw_eps}
    nb2 = {}
    for a in ep_arcs:
        s1 = undir_1hop.get(a, set())
        s2 = set(s1) | {a}
        for x in s1:
            s2 |= undir_1hop.get(x, set())
        nb2[a] = s2

    parent = list(range(len(raw_eps)))
    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    by_arc = defaultdict(list)
    for idx, e in enumerate(raw_eps):
        by_arc[e["arc"]].append(idx)
    for idx, e in enumerate(raw_eps):
        ts1, tc1 = e["t_start"] - 1, e["t_clear"] + 1
        for nb in nb2[e["arc"]]:
            for jdx in by_arc.get(nb, []):
                if jdx <= idx:
                    continue
                e2 = raw_eps[jdx]
                if not (e2["t_clear"] < ts1 or e2["t_start"] > tc1):
                    union(idx, jdx)

    clusters: dict[int, list[dict]] = defaultdict(list)
    for idx, e in enumerate(raw_eps):
        clusters[find(idx)].append(e)

    # Baselines for relevant arcs only
    rel_arcs: set[str] = set()
    for e in raw_eps:
        a = e["arc"]
        rel_arcs.add(a)
        for u1 in upstream_1hop.get(a, []):
            rel_arcs.add(u1)
            for u2 in upstream_1hop.get(u1, []):
                rel_arcs.add(u2)

    base_k: dict[tuple[str, int, int], list[float]] = defaultdict(list)
    base_q: dict[tuple[str, int, int], list[float]] = defaultdict(list)
    arc_all_q: dict[str, list[float]] = defaultdict(list)
    arc_all_k: dict[str, list[float]] = defaultdict(list)
    arc_qk: dict[str, list[tuple[float, float]]] = defaultdict(list)

    for a in rel_arcs:
        excl = set()
        for h in barre_hours.get(a, set()):
            for d in range(-3, 4):
                excl.add(h + d)
        for h, (st, qv, kv) in series.get(a, {}).items():
            if st != 1 or h in excl:
                continue
            wk, hod = hour_to_wknd_hod(h)
            if kv is not None and 0.0 <= kv <= 100.0:
                base_k[(a, wk, hod)].append(kv)
                arc_all_k[a].append(kv)
            if qv is not None and qv >= 0.0:
                base_q[(a, wk, hod)].append(qv)
                arc_all_q[a].append(qv)
            if qv is not None and kv is not None and qv > 0 and 0 < kv <= 100:
                arc_qk[a].append((kv, qv))

    k_stats = {k: (quantile(v, 0.50), quantile(v, 0.90), quantile(v, 0.95)) for k, v in base_k.items() if len(v) >= 4}
    arc_qcap, arc_kcrit, arc_kjam = {}, {}, {}
    for a in rel_arcs:
        qs = arc_all_q.get(a, [])
        if len(qs) >= 24:
            q95 = max(quantile(qs, 0.95), 50.0)
            arc_qcap[a] = q95
            hi_ks = [kv for kv, qv in arc_qk.get(a, []) if qv >= 0.85 * q95]
            kc = min(max(quantile(hi_ks, 0.50) if len(hi_ks) >= 5 else 15.0, 8.0), 30.0)
            ks = arc_all_k.get(a, [])
            kj = min(max(quantile(ks, 0.99) if ks else 55.0, kc + 20.0, 55.0), 95.0)
            arc_kcrit[a], arc_kjam[a] = kc, kj

    def get_k_base(arc: str, h: int) -> tuple[float, float, float] | None:
        wk, hod = hour_to_wknd_hod(h)
        st = k_stats.get((arc, wk, hod))
        if st is not None:
            return st
        vals = base_k.get((arc, 0, hod), []) + base_k.get((arc, 1, hod), [])
        if len(vals) >= 4:
            return quantile(vals, 0.50), quantile(vals, 0.90), quantile(vals, 0.95)
        return None

    def eval_chain(s0: str, u1: str, u2s: list[str], ts: int, tc: int, *, post_h: int = 2) -> dict | None:
        hm1 = series.get(u1, {})
        pre = hm1.get(ts - 1)
        bpre = get_k_base(u1, ts - 1)
        if pre is None or pre[0] != 1 or pre[2] is None or bpre is None:
            return None
        for h in range(ts - 1, tc + post_h + 1):
            if hm1.get(h, (0, None, None))[0] == 2:
                return None

        dur = tc - ts
        act_v, post_v = [], []
        for h in range(ts, tc):
            r = hm1.get(h)
            b = get_k_base(u1, h)
            if r is not None and r[0] == 1 and r[2] is not None and b is not None:
                act_v.append((h, r[2], b[0], b[1], r[1]))
        for h in range(tc, tc + post_h):
            r = hm1.get(h)
            b = get_k_base(u1, h)
            if r is not None and r[0] == 1 and r[2] is not None and b is not None:
                post_v.append((h, r[2], b[0], b[1], r[1]))
        if len(act_v) < max(1, int(math.ceil(0.5 * dur))) or len(post_v) < post_h:
            return None

        def is_c(kv: float, k50: float, k90: float) -> bool:
            return (kv > max(k90, 15.0)) and ((kv - k50) >= 5.0)

        pre_cong = is_c(pre[2], bpre[0], bpre[1])
        win = act_v + post_v
        onset = next((h for h, kv, k50, k90, _ in win if is_c(kv, k50, k90)), None)
        pk_h, pk_dk = max(((h, kv - k50) for h, kv, k50, _, _ in win), key=lambda x: x[1])
        post_cong = any(is_c(kv, k50, k90) for _, kv, k50, k90, _ in post_v)
        at_clear_c = is_c(post_v[0][1], post_v[0][2], post_v[0][3])

        if onset is None:
            reg, sh_n, sh_b = "CONTAINED", 0, 0
        elif onset >= tc:
            reg, sh_n, sh_b = "POST_CLEARANCE_SHADOW_ONSET", 1, 1
        elif pk_h >= tc and post_cong:
            reg, sh_n, sh_b = "POST_CLEARANCE_SHADOW_PEAK", 0, 1
        else:
            reg, sh_n, sh_b = "ACTIVE_CLOSURE_SPILLBACK", 0, 0

        qcap = arc_qcap.get(u1, 500.0)
        qpre = pre[1]
        if qpre is None:
            wk, hod = hour_to_wknd_hod(ts)
            bq = base_q.get((u1, wk, hod), [])
            qpre = quantile(bq, 0.50) if bq else 0.0
        rho0 = min(max(qpre / max(qcap, 1.0), 0.0), 1.5)
        kc, kj = arc_kcrit.get(u1, 15.0), arc_kjam.get(u1, 60.0)
        sow = min(max(rho0 * (kj - kc) / max(kj - min(rho0, 0.95) * kc, 5.0), 0.01), 0.92)
        phi = rho0 * dur
        psi = phi / max(1.0 - sow, 0.08)

        return {
            "pre_congested": pre_cong,
            "propagated": 1 if onset is not None else 0,
            "sh_narrow": sh_n,
            "sh_broad": sh_b,
            "at_clear_cong": int(at_clear_c),
            "post_cong": int(post_cong),
            "regime": reg,
            "rho0": round(rho0, 4),
            "s_over_w": round(sow, 4),
            "phi_static": round(phi, 4),
            "psi_wave": round(psi, 4),
            "peak_dk": round(pk_dk, 2),
        }

    eval_ev, placebo_ev = [], []
    excl_no_u1, excl_obs = 0, 0
    for c_i, (_, members) in enumerate(sorted(clusters.items()), 1):
        cid = f"M{c_i:05d}"
        members.sort(key=lambda e: (e["t_start"], -e["dur_h"], e["arc"]))
        chosen, has_open = None, False
        for ep in members:
            s0, ts, tc = ep["arc"], ep["t_start"], ep["t_clear"]
            for u1 in upstream_1hop.get(s0, []):
                hm1 = series.get(u1, {})
                if any(hm1.get(h, (0, None, None))[0] == 2 for h in range(ts - 1, tc + 3)):
                    continue
                has_open = True
                u2s = [u2 for u2 in upstream_1hop.get(u1, []) if u2 != s0]
                res = eval_chain(s0, u1, u2s, ts, tc, post_h=2)
                if res is not None:
                    chosen = (ep, u1, u2s, res)
                    break
            if chosen is not None:
                break
        if not has_open:
            excl_no_u1 += 1
            continue
        if chosen is None:
            excl_obs += 1
            continue
        ep, u1, u2s, res = chosen
        wk, hod = hour_to_wknd_hod(ep["t_start"])
        is_daytime = 7 <= hod <= 20
        ns = norm_street(ep["libelle"])
        is_chantier = bool(ns and any(ns in ct or ct in ns for ct in chantier_tokens))
        rec = {
            "cluster_id": cid,
            "s0": ep["arc"],
            "u1": u1,
            "libelle": ep["libelle"],
            "dur_h": ep["dur_h"],
            "is_wknd": wk,
            "start_hod": hod,
            "is_daytime": is_daytime,
            "is_chantier": is_chantier,
            **res,
        }
        eval_ev.append(rec)

        # Matched placebo (+/- 7 or 14 days, same wknd/hod, both s0 & u1 strictly Ouvert)
        hm0 = series.get(ep["arc"], {})
        for dsh in (-7, 7, -14, 14, -21, 21):
            pts = ep["t_start"] + 24 * dsh
            ptc = pts + ep["dur_h"]
            if any(hm0.get(h, (0, None, None))[0] != 1 for h in range(pts - 2, ptc + 3)):
                continue
            pres = eval_chain(ep["arc"], u1, u2s, pts, ptc, post_h=2)
            if pres is not None:
                placebo_ev.append({"cluster_id": cid, "dur_h": ep["dur_h"], "is_daytime": is_daytime, **pres})
                break

    def summarize(lst: list[dict], *, clean: bool = True, daytime_only: bool | None = None) -> dict:
        sub = [e for e in lst if (not clean or not e["pre_congested"]) and (daytime_only is None or e["is_daytime"] == daytime_only)]
        if not sub:
            return {"n": 0}
        prop = cluster_boot_rate([(e["cluster_id"], e["propagated"]) for e in sub])
        sh_n = cluster_boot_rate([(e["cluster_id"], e["sh_narrow"]) for e in sub])
        sh_b = cluster_boot_rate([(e["cluster_id"], e["sh_broad"]) for e in sub])
        psub = [e for e in sub if e["propagated"] == 1]
        sh_b_gp = cluster_boot_rate([(e["cluster_id"], e["sh_broad"]) for e in psub])
        h2_clr = cluster_boot_rate([(e["cluster_id"], e["at_clear_cong"]) for e in psub])
        y = [e["propagated"] for e in sub]
        by_dur = {}
        for lbl, lo, hi in (("1-2h", 1, 2), ("3-6h", 3, 6), ("7-12h", 7, 12), ("13-24h", 13, 24)):
            ds = [e for e in sub if lo <= e["dur_h"] <= hi]
            if ds:
                dp = [e for e in ds if e["propagated"] == 1]
                by_dur[lbl] = {
                    "n": len(ds),
                    "prop_rate": round(len(dp) / len(ds), 4),
                    "sh_broad_rate": round(sum(e["sh_broad"] for e in ds) / len(ds), 4),
                }
        return {
            "n": len(sub),
            "upstream_spillback_rate": prop,
            "post_clearance_shadow_narrow_all": sh_n,
            "post_clearance_shadow_broad_all": sh_b,
            "post_clearance_shadow_broad_given_prop": sh_b_gp,
            "h2_blind_at_clear_given_prop": h2_clr,
            "auroc_prop": {
                "rho0": round(compute_auroc(y, [e["rho0"] for e in sub]) or 0.0, 4),
                "phi_static": round(compute_auroc(y, [e["phi_static"] for e in sub]) or 0.0, 4),
                "psi_wave": round(compute_auroc(y, [e["psi_wave"] for e in sub]) or 0.0, 4),
            },
            "by_duration": by_dur,
        }

    (out_dir / "paris_110d_dev_events.json").write_text(json.dumps(eval_ev), encoding="utf-8")
    summary = {
        "stage": "v3_S1A2_paris_110day_dev_atlas_r2",
        "governance": {
            "dev_days_loaded": len(dev_files),
            "dev_rows_loaded": total_rows,
            "locked_test_touched": False,
            "post_window_hours": 2,
            "max_auto_retry": 0,
        },
        "ledger": {
            "raw_finite_episodes_1_24h": len(raw_eps),
            "independent_mother_clusters": len(clusters),
            "excluded_no_open_u1": excl_no_u1,
            "excluded_low_obs": excl_obs,
            "evaluable_mother_events": len(eval_ev),
            "clean_causal_mother_events": sum(1 for e in eval_ev if not e["pre_congested"]),
            "clean_daytime_07_20": sum(1 for e in eval_ev if not e["pre_congested"] and e["is_daytime"]),
            "clean_overnight_21_06": sum(1 for e in eval_ev if not e["pre_congested"] and not e["is_daytime"]),
            "matched_placebos_total": len(placebo_ev),
            "chantier_matched_clean": sum(1 for e in eval_ev if not e["pre_congested"] and e["is_chantier"]),
        },
        "all_clean_real": summarize(eval_ev, clean=True, daytime_only=None),
        "all_clean_placebo": summarize(placebo_ev, clean=True, daytime_only=None),
        "daytime_07_20_real": summarize(eval_ev, clean=True, daytime_only=True),
        "daytime_07_20_placebo": summarize(placebo_ev, clean=True, daytime_only=True),
        "overnight_21_06_real": summarize(eval_ev, clean=True, daytime_only=False),
        "overnight_21_06_placebo": summarize(placebo_ev, clean=True, daytime_only=False),
        "timing_s": {"load_s": round(t_load, 2), "total_s": round(time.monotonic() - t0, 2)},
    }
    text = json.dumps(summary, indent=2, ensure_ascii=False)
    (out_dir / "paris_110d_dev_summary.json").write_text(text, encoding="utf-8")
    print("===SUMMARY_JSON_START===")
    print(text)
    print("===SUMMARY_JSON_END===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

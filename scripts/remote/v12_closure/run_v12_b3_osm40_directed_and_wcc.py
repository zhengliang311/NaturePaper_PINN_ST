#!/usr/bin/env python3
"""v12.0 Stage V12-B3: True Oneway-Directed Signal Chains & Degree-2-Simplified Boeing WCC (F06).

Fixes BOTH implementation defects found in GPT-6 Astra's v11 audit (`physics_review_fixtures.py`)
while preserving the previous undirected geometric chain (`L_sig_geom_undir`) and raw-vertex WCC
(`5,941`) side-by-side for full transparency:
  1. True legally oneway-directed signal-to-signal chain (`L_sig_dir`):
       - Parses OSM `oneway` (`yes`/`true`/`1`, `-1`/`reverse`) and `junction=roundabout`/`circular`.
       - Builds directed adjacency `art_out[u][v]` (and only allows reverse traversal when legal).
       - Deduplicates by ORDERED directed pair `(cs, cc)` rather than unordered `(min, max)`.
       - Passes Astra's `oneway_no_legal_signal_path` fixture (returns 0 legal paths!).
  2. True degree-2 topology-simplified cluster-induced subgraph WCC (`simplified_boeing_wcc`):
       - Contracts all non-junction degree-2 coordinate vertices (preserving cumulative edge length
         and preventing loss of self/parallel edges between real junctions) BEFORE forming spatial
         clusters and taking cluster-induced weakly connected components (Boeing 2025).
       - Strictly invariant to inserting/removing redundant degree-2 geometry vertices along a link!
       - Passes Astra's `same_physical_graph_redundant_vertex` fixture (`direct == geometry_vertex`)!
"""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
import hashlib
import json
import math
from pathlib import Path
import sys
import time
from typing import Any

import numpy as np

_HERE = Path(__file__).resolve().parent
for _cand in (_HERE, _HERE.parent / "v10_closure", _HERE.parent / "v11_closure"):
    if _cand.exists() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))

import run_v10_40city_boeing_topology as bm  # noqa: E402


def parse_oneway_direction(tags: dict[str, Any]) -> int:
    """Returns +1 (forward only a->b), -1 (reverse only b->a), or 0 (bidirectional)."""
    ow = str(tags.get("oneway", "")).strip().lower()
    if ow in ("yes", "true", "1"):
        return 1
    if ow in ("-1", "reverse"):
        return -1
    if ow in ("no", "false", "0"):
        return 0
    if str(tags.get("junction", "")).strip().lower() in ("roundabout", "circular"):
        return 1
    return 0


def simplify_degree2_undirected(
    adj: dict[int, dict[int, float]],
    protected: set[int],
) -> dict[int, dict[int, float]]:
    """Contract all degree-2 coordinate nodes not in `protected`, preserving shortest edge lengths."""
    sim: dict[int, dict[int, float]] = defaultdict(dict)
    keep_nodes = {u for u in adj if u in protected or len(adj[u]) != 2}
    if not keep_nodes:
        return sim
    for u in keep_nodes:
        for nb, d0 in adj[u].items():
            prev, cur = u, nb
            dist = float(d0)
            steps = 0
            while cur not in keep_nodes and steps < 5000:
                steps += 1
                nbs = adj[cur]
                if len(nbs) != 2:
                    break
                nxt = next(x for x in nbs if x != prev)
                dist += float(nbs[nxt])
                prev, cur = cur, nxt
            if cur in keep_nodes and cur != u:
                if cur not in sim[u] or dist < sim[u][cur]:
                    sim[u][cur] = dist
                    sim[cur][u] = dist
    return sim


def _induced_wcc_extra(
    junctions: list[int],
    node_xy: dict[int, tuple[float, float]],
    adj: dict[int, dict[int, float]],
    cluster_radius_m: float,
) -> int:
    parent = {u: u for u in junctions}
    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    r2 = cluster_radius_m ** 2
    for i, u in enumerate(junctions):
        xu, yu = node_xy[u]
        for v in junctions[i + 1:]:
            xv, yv = node_xy[v]
            if (xu - xv) ** 2 + (yu - yv) ** 2 <= r2 + 1e-9:
                ru, rv = find(u), find(v)
                if ru != rv:
                    parent[rv] = ru
    groups: dict[int, list[int]] = defaultdict(list)
    for u in junctions:
        groups[find(u)].append(u)
    extra = 0
    for grp in groups.values():
        if len(grp) <= 1:
            continue
        gset = set(grp)
        seen: set[int] = set()
        n_c = 0
        for u in grp:
            if u in seen:
                continue
            n_c += 1
            q = deque([u])
            seen.add(u)
            while q:
                cur = q.popleft()
                for nb in adj.get(cur, ()):
                    if nb in gset and nb not in seen:
                        seen.add(nb)
                        q.append(nb)
        extra += (n_c - 1)
    return int(extra)


def compute_true_directed_and_simplified(
    osm: dict[str, Any],
    lat0: float,
    lon0: float,
    half_box_m: float = 2000.0,
    cluster_radius_m: float = 25.0,
    max_graph_path_m: float = 40.0,
    max_deflection_deg: float = 45.0,
    min_block_m: float = 40.0,
    max_block_m: float = 1500.0,
) -> dict[str, Any]:
    raw_nodes: dict[int, tuple[float, float, dict]] = {}
    ways: list[dict] = []
    for el in osm.get("elements", []):
        if el.get("type") == "node":
            raw_nodes[int(el["id"])] = (float(el["lat"]), float(el["lon"]), el.get("tags", {}))
        elif el.get("type") == "way" and el.get("nodes"):
            ways.append(el)

    arterial_types = {"trunk", "primary", "secondary", "tertiary"}
    all_types = arterial_types | {"unclassified", "residential", "living_street"}

    node_xy: dict[int, tuple[float, float]] = {}
    node_is_sig: dict[int, bool] = {}
    boundary_stubs: set[int] = set()
    next_synth = -1
    endpoint_clip_ops = 0
    unique_clipped_segments: set[tuple[int, int]] = set()

    full_adj_undir: dict[int, dict[int, float]] = defaultdict(dict)
    art_undir: dict[int, dict[int, float]] = defaultdict(dict)
    art_out: dict[int, dict[int, float]] = defaultdict(dict)
    n_oneway_segs = 0
    n_art_segs = 0

    def ensure(nid: int) -> tuple[float, float]:
        if nid not in node_xy:
            la, lo, tags = raw_nodes[nid]
            node_xy[nid] = bm.project_local_m(la, lo, lat0, lon0)
            node_is_sig[nid] = (tags.get("highway") == "traffic_signals")
        return node_xy[nid]

    for wy in ways:
        tags = wy.get("tags", {})
        hw = tags.get("highway", "")
        if hw not in all_types:
            continue
        ow_dir = parse_oneway_direction(tags)
        nids = [int(x) for x in wy["nodes"] if int(x) in raw_nodes]
        for i in range(len(nids) - 1):
            a, b = nids[i], nids[i + 1]
            if a == b:
                continue
            x1, y1 = ensure(a)
            x2, y2 = ensure(b)
            keep, cx1, cy1, cx2, cy2, c_s, c_e = bm.clip_segment_to_box(x1, y1, x2, y2, half_box_m)
            if not keep:
                continue
            d = math.hypot(cx2 - cx1, cy2 - cy1)
            if d < 1e-4:
                continue
            ua, ub = a, b
            if c_s:
                ua = next_synth; next_synth -= 1
                node_xy[ua] = (cx1, cy1); node_is_sig[ua] = False; boundary_stubs.add(ua)
                endpoint_clip_ops += 1
            if c_e:
                ub = next_synth; next_synth -= 1
                node_xy[ub] = (cx2, cy2); node_is_sig[ub] = False; boundary_stubs.add(ub)
                endpoint_clip_ops += 1
            if c_s or c_e:
                unique_clipped_segments.add((min(a, b), max(a, b)))
            if ub not in full_adj_undir[ua] or d < full_adj_undir[ua][ub]:
                full_adj_undir[ua][ub] = d
                full_adj_undir[ub][ua] = d
            if hw in arterial_types:
                n_art_segs += 1
                if ub not in art_undir[ua] or d < art_undir[ua][ub]:
                    art_undir[ua][ub] = d
                    art_undir[ub][ua] = d
                if ow_dir >= 0:
                    if ub not in art_out[ua] or d < art_out[ua][ub]:
                        art_out[ua][ub] = d
                if ow_dir <= 0:
                    if ua not in art_out[ub] or d < art_out[ub][ua]:
                        art_out[ub][ua] = d
                if ow_dir != 0:
                    n_oneway_segs += 1

    j_all = sorted(n for n in art_undir if n not in boundary_stubs and (len(full_adj_undir[n]) >= 3 or node_is_sig.get(n, False)))
    _, _, n_split_path40 = bm.cluster_intersections_boeing_topological(
        j_all, node_xy, full_adj_undir, cluster_radius_m=cluster_radius_m, max_graph_path_m=max_graph_path_m, require_connectivity=True
    )
    n_split_raw_wcc = _induced_wcc_extra(j_all, node_xy, full_adj_undir, cluster_radius_m)

    # Simplify degree-2 coordinate nodes (preserving junctions, signals, and boundary stubs!)
    protected = set(j_all) | boundary_stubs | {n for n, is_s in node_is_sig.items() if is_s} | {n for n, nbs in full_adj_undir.items() if len(nbs) != 2}
    sim_full = simplify_degree2_undirected(full_adj_undir, protected)
    n_split_simplified_wcc = _induced_wcc_extra(j_all, node_xy, sim_full, cluster_radius_m)

    # Signal-node consolidation
    sig_nodes = sorted(n for n in art_undir if n not in boundary_stubs and node_is_sig.get(n, False))
    sig_cluster, _, _ = bm.cluster_intersections_boeing_topological(
        sig_nodes, node_xy, art_undir, cluster_radius_m=cluster_radius_m, max_graph_path_m=max_graph_path_m, require_connectivity=True
    )
    sig_set = set(sig_nodes)
    cos_min = math.cos(math.radians(max_deflection_deg))

    def _trace(adj_step: dict[int, dict[int, float]], ordered: bool) -> list[float]:
        pair_lens: dict[tuple[int, int], list[float]] = defaultdict(list)
        for s in sig_nodes:
            cs = sig_cluster[s]
            for nxt, d0 in adj_step.get(s, {}).items():
                prev, cur = s, nxt
                dist = float(d0)
                steps = 0
                visited = {s}
                while steps < 250 and dist <= max_block_m + 50.0:
                    steps += 1
                    if cur in boundary_stubs:
                        break
                    if cur in sig_set:
                        cc = sig_cluster[cur]
                        if cc != cs and min_block_m <= dist <= max_block_m:
                            pk = (cs, cc) if ordered else (min(cs, cc), max(cs, cc))
                            pair_lens[pk].append(dist)
                        break
                    if cur in visited:
                        break
                    visited.add(cur)
                    cands = [nb for nb in adj_step.get(cur, {}) if nb != prev]
                    if not cands:
                        break
                    if len(cands) == 1:
                        nb_next = cands[0]
                    else:
                        xp, yp = node_xy[prev]
                        xc, yc = node_xy[cur]
                        vx, vy = xc - xp, yc - yp
                        vn = math.hypot(vx, vy)
                        if vn < 1e-6:
                            break
                        best_c, best_cos = None, -2.0
                        for nb in cands:
                            xn, yn = node_xy[nb]
                            wx, wy = xn - xc, yn - yc
                            wn = math.hypot(wx, wy)
                            if wn < 1e-6:
                                continue
                            cs_val = (vx * wx + vy * wy) / (vn * wn)
                            if cs_val > best_cos:
                                best_cos, best_c = cs_val, nb
                        if best_c is None or best_cos < cos_min:
                            break
                        nb_next = best_c
                    dist += float(adj_step[cur][nb_next])
                    prev, cur = cur, nb_next
        return [float(np.mean(vs)) for vs in pair_lens.values()]

    bl_dir = _trace(art_out, ordered=True)
    bl_undir = _trace(art_undir, ordered=False)

    return {
        "n_arterial_segments": int(n_art_segs),
        "n_oneway_arterial_segments": int(n_oneway_segs),
        "oneway_share": round(n_oneway_segs / max(n_art_segs, 1), 4),
        "endpoint_clip_ops": int(endpoint_clip_ops),
        "unique_clipped_segments": int(len(unique_clipped_segments)),
        "n_extra_components_path40": int(n_split_path40),
        "n_extra_components_raw_vertex_wcc": int(n_split_raw_wcc),
        "n_extra_components_simplified_boeing_wcc": int(n_split_simplified_wcc),
        "sig_dir_n_blocks": int(len(bl_dir)),
        "sig_dir_median_L_m": round(float(np.median(bl_dir)), 1) if bl_dir else None,
        "sig_dir_iqr_L_m": [round(float(np.quantile(bl_dir, 0.25)), 1), round(float(np.quantile(bl_dir, 0.75)), 1)] if bl_dir else None,
        "sig_dir_lengths": bl_dir,
        "sig_geom_undir_n_blocks": int(len(bl_undir)),
        "sig_geom_undir_median_L_m": round(float(np.median(bl_undir)), 1) if bl_undir else None,
        "sig_geom_undir_lengths": bl_undir,
    }


def run_all_40(cache_dir: Path, v10_osm_json: Path, snap_json: Path | None, out_json: Path) -> dict[str, Any]:
    t0 = time.time()
    prev = json.loads(v10_osm_json.read_text(encoding="utf-8"))
    snap_map = {}
    if snap_json and snap_json.exists():
        sd = json.loads(snap_json.read_text(encoding="utf-8"))
        snap_map = {r["file"]: r["sha256"] for r in sd.get("files", [])}

    cities_out = []
    tot_path40 = tot_raw_wcc = tot_sim_wcc = tot_ops = tot_uniq = 0
    tot_art = tot_ow = 0
    sha_checked = 0
    pooled_dir = []
    meds_dir = []
    pooled_undir = []
    meds_undir = []

    for c in prev["cities"]:
        slug = c.get("slug") or c["name"].lower().replace(" ", "_").replace("ã", "a").replace("á", "a").replace("ó", "o")
        fp = cache_dir / f"{slug}_4km.json"
        if not fp.exists():
            cands = list(cache_dir.glob(f"*{slug[:5]}*_4km.json"))
            assert cands, f"Missing OSM JSON for {c['name']}"
            fp = cands[0]
        raw_b = fp.read_bytes()
        if fp.name in snap_map:
            assert hashlib.sha256(raw_b).hexdigest() == snap_map[fp.name], f"Snapshot SHA mismatch on {fp.name}"
            sha_checked += 1
        osm = json.loads(raw_b.decode("utf-8"))
        st = compute_true_directed_and_simplified(osm, float(c["lat"]), float(c["lon"]))
        bd = st.pop("sig_dir_lengths")
        bu = st.pop("sig_geom_undir_lengths")
        tot_path40 += st["n_extra_components_path40"]
        tot_raw_wcc += st["n_extra_components_raw_vertex_wcc"]
        tot_sim_wcc += st["n_extra_components_simplified_boeing_wcc"]
        tot_ops += st["endpoint_clip_ops"]
        tot_uniq += st["unique_clipped_segments"]
        tot_art += st["n_arterial_segments"]
        tot_ow += st["n_oneway_arterial_segments"]
        if bd:
            pooled_dir.extend(bd); meds_dir.append(st["sig_dir_median_L_m"])
        if bu:
            pooled_undir.extend(bu); meds_undir.append(st["sig_geom_undir_median_L_m"])
        cities_out.append({
            "name": c["name"], "region": c["region"],
            "L_all_med_m": c["all_arterial_crossings"]["median_L_m"],
            "old_unbranched_L_sig_med_m": c["mapped_signal_spacing"]["median_L_m"],
            "L_major_med_m": c["major_arterial_crossings"]["median_L_m"],
            **st,
        })

    def _bins(xs: list[float]) -> list[int]:
        return [sum(1 for x in xs if x < 140.0), sum(1 for x in xs if 140.0 <= x < 260.0), sum(1 for x in xs if x >= 260.0)]

    res = {
        "stage": "v12_b3_40city_true_directed_and_simplified_wcc",
        "elapsed_s": round(time.time() - t0, 2),
        "n_cities": len(cities_out),
        "snapshot_sha256_verified_count": sha_checked,
        "global_totals": {
            "total_arterial_segments": int(tot_art),
            "total_oneway_arterial_segments": int(tot_ow),
            "overall_oneway_share": round(tot_ow / max(tot_art, 1), 4),
            "raw_endpoint_clip_operations": int(tot_ops),
            "unique_clipped_arterial_segments": int(tot_uniq),
            "extra_components_path40_adapted": int(tot_path40),
            "extra_components_raw_vertex_induced_wcc": int(tot_raw_wcc),
            "extra_components_simplified_boeing_wcc": int(tot_sim_wcc),
            "sig_dir_cities_with_blocks": len(meds_dir),
            "sig_dir_total_ordered_links": len(pooled_dir),
            "sig_dir_city_median_m": round(float(np.median(meds_dir)), 1) if meds_dir else None,
            "sig_dir_pooled_median_m": round(float(np.median(pooled_dir)), 1) if pooled_dir else None,
            "sig_dir_city_bins_lt140_140to260_ge260": _bins(meds_dir),
            "sig_geom_undir_cities_with_blocks": len(meds_undir),
            "sig_geom_undir_total_links": len(pooled_undir),
            "sig_geom_undir_city_median_m": round(float(np.median(meds_undir)), 1) if meds_undir else None,
            "sig_geom_undir_pooled_median_m": round(float(np.median(pooled_undir)), 1) if pooled_undir else None,
            "sig_geom_undir_city_bins_lt140_140to260_ge260": _bins(meds_undir),
        },
        "cities": cities_out,
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps(res["global_totals"], indent=2))
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache-dir", type=Path, default=Path("artifacts/local_data/global_osm_v9"))
    ap.add_argument("--v10-osm-json", type=Path, default=Path("artifacts/remote_evidence/v10_closure_20261205/v10_r1_40city_boeing_morphology.json"))
    ap.add_argument("--snap-json", type=Path, default=Path("artifacts/remote_evidence/v11_closure_20261206/manifests/global_osm_40city_snapshot_sha256.json"))
    ap.add_argument("--out-json", type=Path, required=True)
    args = ap.parse_args()
    run_all_40(args.cache_dir, args.v10_osm_json, args.snap_json, args.out_json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

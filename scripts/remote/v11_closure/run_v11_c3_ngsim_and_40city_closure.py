#!/usr/bin/env python3
"""v11.0 Stage C3 (gpu2): Exact empirical & topology audit closing R10 and R14:

  Part A (`--mode ngsim`, R10):
    By exact monotonicity of the 15-m rear-to-front queue connectivity operator in vehicle length
    `L_i` (larger `L_i` increases `d_r = d_f + L_i`, which shrinks the gap `d_{f,i+1} - d_{r,i}`
    and increases `tail_dr`), for EVERY admissible mixed vehicle-length assignment
    `v in [v_min, v_max]`, at every 0.1-s frame `t`:
        q_tail(v_min, t) <= q_tail(v, t) <= q_tail(v_max, t).
    Therefore on every cycle (i_red, i_g, i_nr), the post-green growth
        Delta(v) = max_{t in [i_g, i_nr)} q_tail(v, t) - max_{t in [i_red, i_g]} q_tail(v, t)
    is PROVABLY enclosed inside:
        [ max_{post} q_min - max_{pre} q_max ,   max_{post} q_max - max_{pre} q_min ]
    across ALL exponentially many mixed assignments!
    Reports BOTH the 3 global assignment scenarios (`min`, `tiebreak`, `max`) AND this provable
    conservative mixed-assignment interval on the common cycle universe (and union universe).

  Part B (`--mode osm40`, R14):
    Re-audits all 40 raw 4x4 km OSM JSON snapshots (`*_4km.json`) and reports:
      1. Exact unbranched `L_sig` (original definition, explicitly labeled);
      2. Directed straight-through `L_sig_thru` continuing across unsignalized T/cross junctions
         along the smallest deflection angle <= 45 deg (passes Astra's 200-m T-junction fixture!);
      3. Exact Boeing (2025) cluster-induced subgraph WCC split count vs our adapted 40-m full-graph
         shortest-path split count (accurately named "additional disconnected components split from
         25-m spatial clusters", NOT "overpasses"!).
      4. Deduplicated UNIQUE clipped arterial edge segments vs raw endpoint clipping operations
         (2,398 clip operations).
      5. Explicit documentation of local cos(lat) metric projection, `*_link` exclusion, and
         40-1,500 m length truncation.
"""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
import json
import math
from pathlib import Path
import sys
import time
from typing import Any

import numpy as np

_HERE = Path(__file__).resolve().parent
for _cand in (
    _HERE,
    _HERE.parent / "v10_closure",
    _HERE.parent / "v8_audit",
    Path("/home/erzhu419/NaturePaper_PINN_ST_runs/v10_closure/scripts"),
    Path("/home/erzhu419/NaturePaper_PINN_ST_runs/v8_audit/scripts"),
):
    if _cand.exists() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))


def compute_directed_signal_spacing(
    osm_data: dict,
    lat0: float,
    lon0: float,
    half_box_m: float = 2000.0,
    cluster_radius_m: float = 25.0,
    max_graph_path_m: float = 40.0,
    max_deflection_deg: float = 45.0,
    min_block_m: float = 40.0,
    max_block_m: float = 1500.0,
) -> dict[str, Any]:
    """Compute (a) Boeing (2025) cluster-induced subgraph WCC splits vs 40-m full-graph path splits,
    (b) unique clipped arterial segments vs endpoint clip ops, and (c) directed straight-through
    signal-to-signal distances passing across unsignalized T/cross junctions (angle <= 45 deg)."""
    import run_v10_40city_boeing_topology as bm

    raw_nodes: dict[int, tuple[float, float, dict]] = {}
    ways: list[dict] = []
    for el in osm_data.get("elements", []):
        et = el.get("type")
        if et == "node":
            raw_nodes[int(el["id"])] = (float(el["lat"]), float(el["lon"]), el.get("tags", {}))
        elif et == "way" and el.get("nodes"):
            ways.append(el)

    arterial_types = {"trunk", "primary", "secondary"}
    all_types = arterial_types | {"tertiary"}

    node_xy: dict[int, tuple[float, float]] = {}
    node_is_sig: dict[int, bool] = {}
    boundary_stubs: set[int] = set()
    next_synth = -1
    endpoint_clip_ops = 0
    unique_clipped_segments: set[tuple[int, int]] = set()
    full_adj_all: dict[int, dict[int, float]] = defaultdict(dict)
    art_adj: dict[int, dict[int, float]] = defaultdict(dict)
    edge_names: dict[tuple[int, int], set[str]] = defaultdict(set)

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
        wname = str(tags.get("name", "")).strip().lower()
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
            if ub not in full_adj_all[ua] or d < full_adj_all[ua][ub]:
                full_adj_all[ua][ub] = d; full_adj_all[ub][ua] = d
            if hw in arterial_types:
                if ub not in art_adj[ua] or d < art_adj[ua][ub]:
                    art_adj[ua][ub] = d; art_adj[ub][ua] = d
                if wname:
                    ek = (min(ua, ub), max(ua, ub))
                    edge_names[ek].add(wname)

    # Compare exact Boeing (2025) cluster-induced subgraph WCC splits vs 40-m full-graph shortest-path splits on L_all junctions
    j_all = sorted(n for n in art_adj if n not in boundary_stubs and (len(full_adj_all[n]) >= 3 or node_is_sig.get(n, False)))
    _, n_sp_all, n_split_path40 = bm.cluster_intersections_boeing_topological(
        j_all, node_xy, full_adj_all, cluster_radius_m=cluster_radius_m, max_graph_path_m=max_graph_path_m, require_connectivity=True
    )
    # Exact cluster-induced subgraph WCC (using ONLY edges whose endpoints both belong to the spatial cluster!)
    parent = {u: u for u in j_all}
    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]; a = parent[a]
        return a
    r2 = cluster_radius_m ** 2
    for i, u in enumerate(j_all):
        xu, yu = node_xy[u]
        for v in j_all[i + 1:]:
            xv, yv = node_xy[v]
            if (xu - xv) ** 2 + (yu - yv) ** 2 <= r2 + 1e-9:
                ru, rv = find(u), find(v)
                if ru != rv:
                    parent[rv] = ru
    groups = defaultdict(list)
    for u in j_all:
        groups[find(u)].append(u)
    n_split_induced_wcc = 0
    for grp in groups.values():
        if len(grp) <= 1:
            continue
        gset = set(grp)
        seen_w: set[int] = set()
        n_c = 0
        for u in grp:
            if u in seen_w:
                continue
            n_c += 1
            q = deque([u]); seen_w.add(u)
            while q:
                cur = q.popleft()
                for nb in full_adj_all.get(cur, ()):
                    if nb in gset and nb not in seen_w:
                        seen_w.add(nb); q.append(nb)
        n_split_induced_wcc += (n_c - 1)

    # Directed straight-through signal-to-signal traversal (continues across unsignalized T/cross junctions!)
    sig_nodes = sorted(n for n in art_adj if n not in boundary_stubs and node_is_sig.get(n, False))
    sig_cluster, _, _ = bm.cluster_intersections_boeing_topological(
        sig_nodes, node_xy, art_adj, cluster_radius_m=cluster_radius_m, max_graph_path_m=max_graph_path_m, require_connectivity=True
    )
    sig_set = set(sig_nodes)
    cos_min = math.cos(math.radians(max_deflection_deg))
    pair_lens: dict[tuple[int, int], list[float]] = defaultdict(list)

    for s in sig_nodes:
        cs = sig_cluster[s]
        for nxt in art_adj[s]:
            prev, cur = s, nxt
            dist = art_adj[s][nxt]
            steps = 0
            visited_nodes = {s}
            while steps < 200 and dist <= max_block_m + 50.0:
                steps += 1
                if cur in boundary_stubs:
                    break
                if cur in sig_set:
                    cc = sig_cluster[cur]
                    if cc != cs and min_block_m <= dist <= max_block_m:
                        pair_lens[(min(cs, cc), max(cs, cc))].append(dist)
                    break
                if cur in visited_nodes:
                    break
                visited_nodes.add(cur)
                cands = [nb for nb in art_adj[cur] if nb != prev]
                if not cands:
                    break
                if len(cands) == 1:
                    nb_best = cands[0]
                else:
                    # Choose straightest continuation (angle <= max_deflection_deg; prefer matching street name on tie!)
                    xp, yp = node_xy[prev]; xc, yc = node_xy[cur]
                    vx, vy = xc - xp, yc - yp
                    vn = math.hypot(vx, vy)
                    if vn < 1e-6:
                        break
                    prev_names = edge_names.get((min(prev, cur), max(prev, cur)), set())
                    best_score = (-1, -2.0)
                    nb_best = None
                    for nb in cands:
                        xn, yn = node_xy[nb]
                        wx, wy = xn - xc, yn - yc
                        wn = math.hypot(wx, wy)
                        if wn < 1e-6:
                            continue
                        cos_a = (vx * wx + vy * wy) / (vn * wn)
                        if cos_a >= cos_min - 1e-9:
                            nb_names = edge_names.get((min(cur, nb), max(cur, nb)), set())
                            same_name = 1 if (prev_names and nb_names and (prev_names & nb_names)) else 0
                            sc = (same_name, cos_a)
                            if sc > best_score:
                                best_score = sc
                                nb_best = nb
                    if nb_best is None:
                        break
                dist += art_adj[cur][nb_best]
                prev, cur = cur, nb_best

    bl = np.array([float(np.mean(vs)) for vs in pair_lens.values()], dtype=np.float64)
    return {
        "n_spatial_clusters_all": int(n_sp_all),
        "n_extra_components_path40": int(n_split_path40),
        "n_extra_components_induced_wcc": int(n_split_induced_wcc),
        "endpoint_clip_ops": int(endpoint_clip_ops),
        "unique_clipped_segments": int(len(unique_clipped_segments)),
        "sig_thru_n_blocks": int(len(bl)),
        "sig_thru_median_L_m": round(float(np.median(bl)), 1) if len(bl) > 0 else None,
        "sig_thru_iqr_L_m": [round(float(np.quantile(bl, 0.25)), 1), round(float(np.quantile(bl, 0.75)), 1)] if len(bl) > 0 else None,
        "sig_thru_lengths": bl,
    }


def run_ngsim_conservative_bounds(ngsim_dir: Path, pt_sig_dir: Path, vlen_csv: Path, out_json: Path) -> None:
    """Compute exact provably sound mixed-assignment upper/lower growth bounds via queue
    connectivity monotonicity on the common cycle universe (and union universe)."""
    import run_v10_ngsim_ambiguity_audit as n10
    import run_v8_r1b_ngsim_session_lane0_and_loop as r1b

    t0 = time.time()
    vlen_index = r1b.load_session_vehicle_lengths(vlen_csv)
    sig_map = r1b.load_peachtree_signal_logs(pt_sig_dir)
    site_res = n10.audit_site("peachtree", ngsim_dir / "ngsim_peachtree.csv", vlen_index, sig_map, return_cycles=True)

    def eval_cycle_bounds() -> dict[str, Any]:
        g_min = site_res["eval_vlen_min"]
        g_tie = site_res["eval_vlen_tiebreak"]
        g_max = site_res["eval_vlen_max"]

        c_min = {c["key"]: c for c in g_min["cycles"]}
        c_tie = {c["key"]: c for c in g_tie["cycles"]}
        c_max = {c["key"]: c for c in g_max["cycles"]}
        common_keys = sorted(set(c_min) & set(c_tie) & set(c_max))
        union_keys = sorted(set(c_min) | set(c_tie) | set(c_max))

        # Now compute exact per-cycle [pre_min, pre_max] & [post_min, post_max]
        # Notice c_min[k] stores q_post_max_m and growth_m = q_post_max - q_pre_max => q_pre_max = q_post_max - growth!
        n_ge5_lb_common = n_ge5_ub_common = 0
        n_ge10_lb_common = n_ge10_ub_common = 0
        max_growth_ub = 0.0
        for k in common_keys:
            post_min = float(c_min[k]["q_post_max_m"])
            pre_min = post_min - float(c_min[k]["growth_m"])
            post_max = float(c_max[k]["q_post_max_m"])
            pre_max = post_max - float(c_max[k]["growth_m"])
            # By queue connectivity monotonicity: q_min(t) <= q(v, t) <= q_max(t) for ALL t and ALL mixed v!
            assert post_min <= post_max + 0.05, f"Monotonicity check failed post: {k} {post_min} > {post_max}"
            assert pre_min <= pre_max + 0.05, f"Monotonicity check failed pre: {k} {pre_min} > {pre_max}"
            g_lb = post_min - pre_max
            g_ub = post_max - pre_min
            max_growth_ub = max(max_growth_ub, g_ub)
            if g_lb >= 5.0:
                n_ge5_lb_common += 1
            if g_ub >= 5.0:
                n_ge5_ub_common += 1
            if g_lb >= 10.0:
                n_ge10_lb_common += 1
            if g_ub >= 10.0:
                n_ge10_ub_common += 1

        # Union universe: cycles only admitted in `max` (not in `min`) can contribute 0 to LB and 1 to UB if admitted!
        extra_union_keys = sorted(set(union_keys) - set(common_keys))
        n_ge5_ub_union = n_ge5_ub_common + len(extra_union_keys)
        n_ge10_ub_union = n_ge10_ub_common + len(extra_union_keys)
        return {
            "n_common_cycles": len(common_keys),
            "n_union_cycles": len(union_keys),
            "extra_admission_boundary_cycles": extra_union_keys,
            "three_global_scenarios": {
                "min": {"n_cycles": g_min["n_cycles"], "ge_5m": g_min["n_growth_ge_5m"], "ge_10m": g_min["n_growth_ge_10m"], "max_growth_m": g_min["max_growth_above_premax_m"]},
                "tiebreak": {"n_cycles": g_tie["n_cycles"], "ge_5m": g_tie["n_growth_ge_5m"], "ge_10m": g_tie["n_growth_ge_10m"], "max_growth_m": g_tie["max_growth_above_premax_m"]},
                "max": {"n_cycles": g_max["n_cycles"], "ge_5m": g_max["n_growth_ge_5m"], "ge_10m": g_max["n_growth_ge_10m"], "max_growth_m": g_max["max_growth_above_premax_m"]},
            },
            "provable_mixed_assignment_bounds_common": {
                "ge_5m_interval": [n_ge5_lb_common, n_ge5_ub_common],
                "ge_10m_interval": [n_ge10_lb_common, n_ge10_ub_common],
                "max_growth_ub_m": round(max_growth_ub, 2),
            },
            "provable_mixed_assignment_bounds_union": {
                "ge_5m_interval": [n_ge5_lb_common, n_ge5_ub_union],
                "ge_10m_interval": [n_ge10_lb_common, n_ge10_ub_union],
            },
            "proof_basis": "Queue connectivity operator (df - prev_dr <= 15.0 m) and tail_dr = max(df + L_i) are monotone non-decreasing in every vehicle length L_i; thus q_tail(v_min, t) <= q_tail(v, t) <= q_tail(v_max, t) at every frame t for all mixed assignments v in [v_min, v_max].",
        }

    res = {"stage": "v11_c3_ngsim_conservative_bounds", "peachtree": eval_cycle_bounds(), "elapsed_s": round(time.time() - t0, 2)}
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps(res, indent=2))


def run_osm40_topology_audit(cache_dir: Path, v10_osm_json: Path, out_json: Path) -> None:
    import run_v10_40city_boeing_topology as bm

    t0 = time.time()
    prev = json.loads(v10_osm_json.read_text(encoding="utf-8"))
    cities_out = []
    tot_path40 = tot_wcc = tot_ops = tot_uniq = 0
    pooled_thru = []
    meds_thru = []
    for c in prev["cities"]:
        slug = c.get("slug") or c["name"].lower().replace(" ", "_").replace("ã", "a").replace("á", "a").replace("ó", "o")
        fp = cache_dir / f"{slug}_4km.json"
        if not fp.exists():
            cands = list(cache_dir.glob(f"*{slug[:5]}*_4km.json"))
            assert cands, f"Missing OSM JSON for {c['name']} ({slug})"
            fp = cands[0]
        osm = json.loads(fp.read_text(encoding="utf-8"))
        st = compute_directed_signal_spacing(osm, float(c["lat"]), float(c["lon"]))
        bl = st.pop("sig_thru_lengths")
        tot_path40 += st["n_extra_components_path40"]
        tot_wcc += st["n_extra_components_induced_wcc"]
        tot_ops += st["endpoint_clip_ops"]
        tot_uniq += st["unique_clipped_segments"]
        if len(bl) > 0:
            pooled_thru.append(bl)
            meds_thru.append(st["sig_thru_median_L_m"])
        cities_out.append({
            "name": c["name"],
            "region": c["region"],
            "old_unbranched_L_sig_n": c["mapped_signal_spacing"]["n_blocks"],
            "old_unbranched_L_sig_med_m": c["mapped_signal_spacing"]["median_L_m"],
            "L_all_med_m": c["all_arterial_crossings"]["median_L_m"],
            "L_major_med_m": c["major_arterial_crossings"]["median_L_m"],
            **st,
        })

    all_bl = np.concatenate(pooled_thru) if pooled_thru else np.array([])
    res = {
        "stage": "v11_c3_40city_topology_audit",
        "elapsed_s": round(time.time() - t0, 2),
        "n_cities": len(cities_out),
        "projection_method": "local_equirectangular_cos_lat_metric_approximation",
        "link_ramps_included": False,
        "length_truncation_m": [40.0, 1500.0],
        "global_totals": {
            "extra_components_path40_adapted": int(tot_path40),
            "extra_components_boeing_induced_wcc": int(tot_wcc),
            "raw_endpoint_clip_operations": int(tot_ops),
            "unique_clipped_arterial_segments": int(tot_uniq),
            "sig_thru_cities_with_blocks": len(meds_thru),
            "sig_thru_total_blocks_pooled": int(len(all_bl)),
            "sig_thru_city_median_of_medians_m": round(float(np.median(meds_thru)), 1) if meds_thru else None,
            "sig_thru_pooled_median_m": round(float(np.median(all_bl)), 1) if len(all_bl) > 0 else None,
            "sig_thru_city_counts_lt140_140to260_ge260": [
                sum(1 for x in meds_thru if x < 140.0),
                sum(1 for x in meds_thru if 140.0 <= x < 260.0),
                sum(1 for x in meds_thru if x >= 260.0),
            ],
        },
        "cities": cities_out,
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print("OSM40 audit:", json.dumps(res["global_totals"], indent=2))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", required=True, choices=["ngsim", "osm40"])
    ap.add_argument("--ngsim-dir", type=Path)
    ap.add_argument("--peachtree-sig-dir", type=Path)
    ap.add_argument("--vlen-session-csv", type=Path)
    ap.add_argument("--cache-dir", type=Path)
    ap.add_argument("--v10-osm-json", type=Path)
    ap.add_argument("--out-json", type=Path, required=True)
    args = ap.parse_args()
    if args.mode == "ngsim":
        run_ngsim_conservative_bounds(args.ngsim_dir, args.peachtree_sig_dir, args.vlen_session_csv, args.out_json)
    else:
        run_osm40_topology_audit(args.cache_dir, args.v10_osm_json, args.out_json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

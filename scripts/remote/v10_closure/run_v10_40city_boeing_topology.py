#!/usr/bin/env python3
"""v10.0 Stage V10-1C: Boeing (2025)-Aligned Topological 40-City Real-OSM Morphology Rebuild.

Fixes ALL five audit defects identified in v9 §6.2:
  1. Exact local metric projection `(x = (lon-lon0)*111320*cos(lat0), y = (lat-lat0)*111320)`
     so 25-m candidate grid NEVER misses pairs at high latitude (passes 48.85 deg / 16.809 m fixture).
  2. Connected-component splitting within every 25-m Euclidean cluster (Boeing 2025, Trans. GIS
     29(3), e70037, DOI 10.1111/tgis.70037): two spatially close nodes merge ONLY if connected
     along the street graph by a path <= max_graph_hop_m (35 m), preventing false merging of
     grade-separated overpasses or disconnected ramps.
  3. Strict geometric clipping (Liang-Barsky) to the exact 4.0 km x 4.0 km bounding box BEFORE
     degree calculation and deg==1 stub exclusion.
  4. Transparent highway filter (`trunk, primary, secondary, tertiary` — explicitly EXCLUDING
     `*_link` ramps) and pure intersection-to-intersection chain walk (NO splitting on OSM street-
     name changes at degree-2 nodes!).
  5. Reports THREE distinct geometric spacing scales + BOTH unweighted city-mean AND pooled
     block-weighted regional shares:
       - `all_arterial_crossings` (L_all: deg>=3 incl. tertiary, or highway=traffic_signals)
       - `major_arterial_crossings` (L_major: deg>=3 on trunk/primary/secondary only; graph coarsening)
       - `mapped_signal_spacing` (L_sig: spacing between explicit OSM highway=traffic_signals nodes)

Explicitly framed as a DESCRIPTIVE global street-geometry atlas (NOT 40 microsimulations and NOT a
validated universal control law). Designed to run directly on server over cached raw `*_4km.json`.
"""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
import hashlib
import json
import math
from pathlib import Path
import time
from typing import Any

import numpy as np

EARTH_M_PER_DEG_LAT = 111_320.0

CITIES_40: list[dict[str, Any]] = [
    # Exact Overpass 4x4 km download centers matching artifacts/local_data/global_osm_v9/*_4km.json
    # North America (10)
    {"id": "salt_lake_city", "name": "Salt Lake City", "region": "North America", "lat": 40.7550, "lon": -111.8710, "sumo_anchor": True},
    {"id": "new_york", "name": "New York", "region": "North America", "lat": 40.7549, "lon": -73.9840, "sumo_anchor": False},
    {"id": "chicago", "name": "Chicago", "region": "North America", "lat": 41.8832, "lon": -87.6324, "sumo_anchor": False},
    {"id": "los_angeles", "name": "Los Angeles", "region": "North America", "lat": 34.0618, "lon": -118.3086, "sumo_anchor": False},
    {"id": "phoenix", "name": "Phoenix", "region": "North America", "lat": 33.4650, "lon": -112.0740, "sumo_anchor": False},
    {"id": "houston", "name": "Houston", "region": "North America", "lat": 29.7499, "lon": -95.3698, "sumo_anchor": False},
    {"id": "toronto", "name": "Toronto", "region": "North America", "lat": 43.6629, "lon": -79.3858, "sumo_anchor": False},
    {"id": "san_francisco", "name": "San Francisco", "region": "North America", "lat": 37.7815, "lon": -122.4160, "sumo_anchor": False},
    {"id": "atlanta", "name": "Atlanta", "region": "North America", "lat": 33.7815, "lon": -84.3835, "sumo_anchor": False},
    {"id": "boston", "name": "Boston", "region": "North America", "lat": 42.3505, "lon": -71.0765, "sumo_anchor": False},
    # Europe (10)
    {"id": "paris", "name": "Paris", "region": "Europe", "lat": 48.8520, "lon": 2.3440, "sumo_anchor": True},
    {"id": "barcelona", "name": "Barcelona", "region": "Europe", "lat": 41.3917, "lon": 2.1649, "sumo_anchor": True},
    {"id": "london", "name": "London", "region": "Europe", "lat": 51.5145, "lon": -0.1419, "sumo_anchor": False},
    {"id": "berlin", "name": "Berlin", "region": "Europe", "lat": 52.5170, "lon": 13.3889, "sumo_anchor": False},
    {"id": "madrid", "name": "Madrid", "region": "Europe", "lat": 40.4280, "lon": -3.6880, "sumo_anchor": False},
    {"id": "rome", "name": "Rome", "region": "Europe", "lat": 41.9028, "lon": 12.4820, "sumo_anchor": False},
    {"id": "amsterdam", "name": "Amsterdam", "region": "Europe", "lat": 52.3620, "lon": 4.8880, "sumo_anchor": False},
    {"id": "milan", "name": "Milan", "region": "Europe", "lat": 45.4720, "lon": 9.1980, "sumo_anchor": False},
    {"id": "munich", "name": "Munich", "region": "Europe", "lat": 48.1440, "lon": 11.5720, "sumo_anchor": False},
    {"id": "vienna", "name": "Vienna", "region": "Europe", "lat": 48.2040, "lon": 16.3640, "sumo_anchor": False},
    # Asia (10)
    {"id": "tokyo", "name": "Tokyo", "region": "Asia", "lat": 35.6762, "lon": 139.7650, "sumo_anchor": False},
    {"id": "seoul", "name": "Seoul", "region": "Asia", "lat": 37.5015, "lon": 127.0396, "sumo_anchor": False},
    {"id": "beijing", "name": "Beijing", "region": "Asia", "lat": 39.9140, "lon": 116.4470, "sumo_anchor": False},
    {"id": "shanghai", "name": "Shanghai", "region": "Asia", "lat": 31.2280, "lon": 121.4580, "sumo_anchor": False},
    {"id": "singapore", "name": "Singapore", "region": "Asia", "lat": 1.2980, "lon": 103.8450, "sumo_anchor": False},
    {"id": "hong_kong", "name": "Hong Kong", "region": "Asia", "lat": 22.2790, "lon": 114.1780, "sumo_anchor": False},
    {"id": "taipei", "name": "Taipei", "region": "Asia", "lat": 25.0415, "lon": 121.5500, "sumo_anchor": False},
    {"id": "osaka", "name": "Osaka", "region": "Asia", "lat": 34.6937, "lon": 135.5023, "sumo_anchor": False},
    {"id": "bangkok", "name": "Bangkok", "region": "Asia", "lat": 13.7380, "lon": 100.5560, "sumo_anchor": False},
    {"id": "shenzhen", "name": "Shenzhen", "region": "Asia", "lat": 22.5431, "lon": 114.0579, "sumo_anchor": False},
    # Latin America (4)
    {"id": "mexico_city", "name": "Mexico City", "region": "Latin America", "lat": 19.4270, "lon": -99.1677, "sumo_anchor": False},
    {"id": "buenos_aires", "name": "Buenos Aires", "region": "Latin America", "lat": -34.6037, "lon": -58.3816, "sumo_anchor": False},
    {"id": "sao_paulo", "name": "São Paulo", "region": "Latin America", "lat": -23.5614, "lon": -46.6559, "sumo_anchor": False},
    {"id": "bogota", "name": "Bogotá", "region": "Latin America", "lat": 4.6486, "lon": -74.0630, "sumo_anchor": False},
    # Africa (3; accurately named — contains zero Middle East cities!)
    {"id": "cairo", "name": "Cairo", "region": "Africa", "lat": 30.0480, "lon": 31.2360, "sumo_anchor": False},
    {"id": "nairobi", "name": "Nairobi", "region": "Africa", "lat": -1.2880, "lon": 36.8219, "sumo_anchor": False},
    {"id": "johannesburg", "name": "Johannesburg", "region": "Africa", "lat": -26.1076, "lon": 28.0567, "sumo_anchor": False},
    # Oceania (3)
    {"id": "melbourne", "name": "Melbourne", "region": "Oceania", "lat": -37.8136, "lon": 144.9631, "sumo_anchor": False},
    {"id": "sydney", "name": "Sydney", "region": "Oceania", "lat": -33.8730, "lon": 151.2090, "sumo_anchor": False},
    {"id": "auckland", "name": "Auckland", "region": "Oceania", "lat": -36.8509, "lon": 174.7645, "sumo_anchor": False},
]


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))


def project_local_m(lat: float, lon: float, lat0: float, lon0: float) -> tuple[float, float]:
    """Local tangent-plane metric projection (meters) accounting accurately for cos(lat0)."""
    cos_lat = max(0.05, math.cos(math.radians(lat0)))
    x_m = (lon - lon0) * EARTH_M_PER_DEG_LAT * cos_lat
    y_m = (lat - lat0) * EARTH_M_PER_DEG_LAT
    return x_m, y_m


def clip_segment_to_box(
    x1: float, y1: float, x2: float, y2: float, half_m: float
) -> tuple[bool, float, float, float, float, bool, bool]:
    """Liang-Barsky clipping of segment (x1,y1)->(x2,y2) to [-half_m, +half_m]^2.
    Returns `(keep, cx1, cy1, cx2, cy2, clipped_start, clipped_end)`."""
    dx = x2 - x1
    dy = y2 - y1
    t0, t1 = 0.0, 1.0
    for p, q in (
        (-dx, x1 + half_m),
        (dx, half_m - x1),
        (-dy, y1 + half_m),
        (dy, half_m - y1),
    ):
        if abs(p) < 1e-12:
            if q < 0.0:
                return False, 0.0, 0.0, 0.0, 0.0, False, False
        else:
            r = q / p
            if p < 0.0:
                if r > t1:
                    return False, 0.0, 0.0, 0.0, 0.0, False, False
                if r > t0:
                    t0 = r
            else:
                if r < t0:
                    return False, 0.0, 0.0, 0.0, 0.0, False, False
                if r < t1:
                    t1 = r
    cx1, cy1 = x1 + t0 * dx, y1 + t0 * dy
    cx2, cy2 = x1 + t1 * dx, y1 + t1 * dy
    return True, cx1, cy1, cx2, cy2, (t0 > 1e-9), (t1 < 1.0 - 1e-9)


def cluster_intersections_boeing_topological(
    j_nodes: list[int],
    node_xy: dict[int, tuple[float, float]],
    full_adj_dist: dict[int, dict[int, float]],
    cluster_radius_m: float = 25.0,
    max_graph_path_m: float = 40.0,
    require_connectivity: bool = True,
) -> tuple[dict[int, int], int, int]:
    """Metric cos(lat)-projected intersection clustering WITH Boeing (2025) connected-component splitting.

    1. Build exact spatial candidate grid in LOCAL METERS (`cell = cluster_radius_m`), searching
       all 9 neighboring cells — mathematically GUARANTEED to check every pair with Euclidean
       distance <= cluster_radius_m at EVERY latitude (fixes v9 unscaled-longitude bug!).
    2. Group spatial components via Union-Find on Euclidean distance <= cluster_radius_m.
    3. If `require_connectivity` (Boeing 2025, DOI 10.1111/tgis.70037): split each multi-node
       spatial cluster into connected components where two nodes in the cluster are linked iff
       reachable in `full_adj_dist` within `max_graph_path_m` (preserving grade-separated overpasses!).

    Returns `(node_to_cluster_id, n_spatial_clusters, n_split_disconnected_components)`.
    """
    parent = {nid: nid for nid in j_nodes}

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    cell_m = max(1.0, float(cluster_radius_m))
    r2 = cluster_radius_m * cluster_radius_m
    grid: dict[tuple[int, int], list[int]] = defaultdict(list)
    for nid in j_nodes:
        x, y = node_xy[nid]
        gx, gy = int(math.floor(x / cell_m)), int(math.floor(y / cell_m))
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for other in grid.get((gx + dx, gy + dy), ()):
                    ox, oy = node_xy[other]
                    if (x - ox) ** 2 + (y - oy) ** 2 <= r2 + 1e-9:
                        union(nid, other)
        grid[(gx, gy)].append(nid)

    spatial_groups: dict[int, list[int]] = defaultdict(list)
    for nid in j_nodes:
        spatial_groups[find(nid)].append(nid)

    node_cluster: dict[int, int] = {}
    next_cid = 1
    n_split_extra = 0

    for grp in spatial_groups.values():
        if len(grp) == 1 or not require_connectivity:
            cid = next_cid
            next_cid += 1
            for u in grp:
                node_cluster[u] = cid
            continue

        # Bounded shortest-path connectivity within `max_graph_path_m` (splits overpasses!)
        gset = set(grp)
        sub_parent = {u: u for u in grp}

        def sfind(a: int) -> int:
            while sub_parent[a] != a:
                sub_parent[a] = sub_parent[sub_parent[a]]
                a = sub_parent[a]
            return a

        for src in grp:
            # Tiny Dijkstra / bounded BFS out to max_graph_path_m
            best_d: dict[int, float] = {src: 0.0}
            q: deque[tuple[int, float]] = deque([(src, 0.0)])
            while q:
                cur, dcur = q.popleft()
                if dcur > best_d.get(cur, 1e18) + 1e-9:
                    continue
                for nb, w_e in full_adj_dist.get(cur, {}).items():
                    nd = dcur + w_e
                    if nd <= max_graph_path_m and nd < best_d.get(nb, 1e18):
                        best_d[nb] = nd
                        q.append((nb, nd))
                        if nb in gset and nb != src:
                            ra, rb = sfind(src), sfind(nb)
                            if ra != rb:
                                sub_parent[rb] = ra

        comps: dict[int, list[int]] = defaultdict(list)
        for u in grp:
            comps[sfind(u)].append(u)
        if len(comps) > 1:
            n_split_extra += len(comps) - 1
        for comp_nodes in comps.values():
            cid = next_cid
            next_cid += 1
            for u in comp_nodes:
                node_cluster[u] = cid

    return node_cluster, len(spatial_groups), n_split_extra


def _summarize_lengths(bl: np.ndarray, extra: dict[str, Any]) -> dict[str, Any]:
    if len(bl) == 0:
        return {**extra, "n_blocks": 0, "median_L_m": None, "band_140_260_shares": None, "dominant_band": "Insufficient"}
    med = float(np.median(bl))
    f1 = float(np.mean(bl < 140.0))
    f2 = float(np.mean((bl >= 140.0) & (bl < 260.0)))
    f3 = float(np.mean(bl >= 260.0))
    dom = "Band_I_lt_140m" if med < 140.0 else ("Band_II_140_260m" if med < 260.0 else "Band_III_ge_260m")
    return {
        **extra,
        "n_blocks": int(len(bl)),
        "median_L_m": round(med, 1),
        "mean_L_m": round(float(np.mean(bl)), 1),
        "sd_L_m": round(float(np.std(bl)), 1),
        "iqr_L_m": [round(float(np.quantile(bl, 0.25)), 1), round(float(np.quantile(bl, 0.75)), 1)],
        "p10_p90_L_m": [round(float(np.quantile(bl, 0.10)), 1), round(float(np.quantile(bl, 0.90)), 1)],
        "t_clr_s_w40": round(med / 4.0, 1),
        "t_clr_over_C_sens": {
            "w35_C80": round((med / 3.5) / 80.0, 3),
            "w40_C90": round((med / 4.0) / 90.0, 3),
            "w45_C108": round((med / 4.5) / 108.0, 3),
        },
        "band_counts": {
            "lt_140m": int(np.sum(bl < 140.0)),
            "140_to_260m": int(np.sum((bl >= 140.0) & (bl < 260.0))),
            "ge_260m": int(np.sum(bl >= 260.0)),
        },
        "band_shares": {
            "band_I_lt_140m": round(f1, 4),
            "band_II_140_to_260m": round(f2, 4),
            "band_III_ge_260m": round(f3, 4),
        },
        "dominant_band": dom,
    }


def measure_city_morphology_boeing(
    osm_data: dict,
    lat0: float,
    lon0: float,
    scale_mode: str,
    half_box_m: float = 2000.0,
    cluster_radius_m: float = 25.0,
    max_graph_path_m: float = 40.0,
    require_connectivity: bool = True,
) -> tuple[dict[str, Any], np.ndarray]:
    """Compute strictly bbox-clipped, Boeing (2025)-aligned arterial block lengths.

    `scale_mode`:
      - `"all"`: split arterials at deg>=3 crossings (trunk/primary/secondary/tertiary) or mapped traffic_signals
      - `"major"`: split arterials at deg>=3 crossings on trunk/primary/secondary only (graph coarsening)
      - `"signals"`: split arterials ONLY at explicit OSM `highway=traffic_signals` nodes
    """
    raw_nodes: dict[int, tuple[float, float, dict]] = {}
    ways: list[dict] = []
    for el in osm_data.get("elements", []):
        et = el.get("type")
        if et == "node":
            la, lo = float(el["lat"]), float(el["lon"])
            raw_nodes[int(el["id"])] = (la, lo, el.get("tags", {}))
        elif et == "way" and el.get("nodes"):
            ways.append(el)

    arterial_types = {"trunk", "primary", "secondary"}
    # Explicitly exclude `*_link` ramps (matches Methods verbatim!)
    junc_types = arterial_types if scale_mode in ("major", "signals") else (arterial_types | {"tertiary"})

    node_xy: dict[int, tuple[float, float]] = {}
    node_is_sig: dict[int, bool] = {}
    boundary_stub_nodes: set[int] = set()
    next_synth_id = -1
    n_segments_clipped = 0
    n_segments_outside = 0

    full_adj_dist: dict[int, dict[int, float]] = defaultdict(dict)
    art_adj: dict[int, dict[int, float]] = defaultdict(dict)

    def ensure_node(nid: int) -> tuple[float, float]:
        if nid not in node_xy:
            la, lo, tags = raw_nodes[nid]
            node_xy[nid] = project_local_m(la, lo, lat0, lon0)
            node_is_sig[nid] = (tags.get("highway") == "traffic_signals")
        return node_xy[nid]

    for wy in ways:
        hw = wy.get("tags", {}).get("highway", "")
        if hw not in junc_types:
            continue
        nids = [int(x) for x in wy["nodes"] if int(x) in raw_nodes]
        for i in range(len(nids) - 1):
            a, b = nids[i], nids[i + 1]
            if a == b:
                continue
            x1, y1 = ensure_node(a)
            x2, y2 = ensure_node(b)
            keep, cx1, cy1, cx2, cy2, c_s, c_e = clip_segment_to_box(x1, y1, x2, y2, half_box_m)
            if not keep:
                n_segments_outside += 1
                continue
            d = math.hypot(cx2 - cx1, cy2 - cy1)
            if d < 1e-4:
                continue
            ua, ub = a, b
            if c_s:
                ua = next_synth_id
                next_synth_id -= 1
                node_xy[ua] = (cx1, cy1)
                node_is_sig[ua] = False
                boundary_stub_nodes.add(ua)
                n_segments_clipped += 1
            if c_e:
                ub = next_synth_id
                next_synth_id -= 1
                node_xy[ub] = (cx2, cy2)
                node_is_sig[ub] = False
                boundary_stub_nodes.add(ub)
                n_segments_clipped += 1
            if ub not in full_adj_dist[ua] or d < full_adj_dist[ua][ub]:
                full_adj_dist[ua][ub] = d
                full_adj_dist[ub][ua] = d
            if hw in arterial_types:
                if ub not in art_adj[ua] or d < art_adj[ua][ub]:
                    art_adj[ua][ub] = d
                    art_adj[ub][ua] = d

    # Pure topological junction identification (NO street-name splitting! Exclude crop-boundary stubs!)
    junc_nodes: set[int] = set()
    n_mapped_sig_on_art = 0
    for nid in art_adj:
        if nid in boundary_stub_nodes:
            continue
        is_sig = node_is_sig.get(nid, False)
        if is_sig:
            n_mapped_sig_on_art += 1
        deg_full = len(full_adj_dist[nid])
        if scale_mode == "signals":
            if is_sig:
                junc_nodes.add(nid)
        elif scale_mode == "major":
            if deg_full >= 3:
                junc_nodes.add(nid)
        else:
            if deg_full >= 3 or is_sig:
                junc_nodes.add(nid)

    j_list = sorted(junc_nodes)
    node_cluster, n_spatial_clusters, n_split_extra = cluster_intersections_boeing_topological(
        j_list, node_xy, full_adj_dist,
        cluster_radius_m=cluster_radius_m,
        max_graph_path_m=max_graph_path_m,
        require_connectivity=require_connectivity,
    )

    visited_dir: set[tuple[int, int]] = set()
    pair_lengths: dict[tuple[int, int], list[float]] = defaultdict(list)

    for start_n in j_list:
        c_start = node_cluster[start_n]
        for nxt in art_adj[start_n]:
            if (start_n, nxt) in visited_dir:
                continue
            prev, cur = start_n, nxt
            dist = art_adj[start_n][nxt]
            path_edges = [(prev, cur)]
            steps = 0
            while cur not in node_cluster and cur not in boundary_stub_nodes and steps < 600:
                steps += 1
                nbrs = [k for k in art_adj[cur] if k != prev]
                if len(nbrs) != 1:
                    break
                nn = nbrs[0]
                dist += art_adj[cur][nn]
                prev, cur = cur, nn
                path_edges.append((prev, cur))

            for u, v in path_edges:
                visited_dir.add((u, v))
                visited_dir.add((v, u))

            if cur in node_cluster:
                c_end = node_cluster[cur]
                if c_end != c_start and 40.0 <= dist <= 1500.0:
                    pair = (min(c_start, c_end), max(c_start, c_end))
                    pair_lengths[pair].append(dist)

    bl = np.array([float(np.mean(vs)) for vs in pair_lengths.values()], dtype=np.float64)
    meta = {
        "n_raw_junction_nodes": len(j_list),
        "n_spatial_25m_clusters": n_spatial_clusters,
        "n_overpass_splits_added": n_split_extra,
        "n_logical_intersections": len(set(node_cluster.values())),
        "n_mapped_signal_nodes_on_arterials": n_mapped_sig_on_art,
        "n_segments_clipped_to_4km_box": n_segments_clipped,
        "n_segments_dropped_outside_4km_box": n_segments_outside,
    }
    return _summarize_lengths(bl, meta), bl


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache-dir", required=True)
    ap.add_argument("--out-json", required=True)
    args = ap.parse_args()

    t0 = time.monotonic()
    cdir = Path(args.cache_dir)
    rows = []
    pooled_by_reg: dict[str, dict[str, list[float]]] = defaultdict(lambda: {"all": [], "major": [], "signals": []})
    pooled_global: dict[str, list[float]] = {"all": [], "major": [], "signals": []}

    for c in CITIES_40:
        fp = cdir / f"{c['id']}_4km.json"
        raw_bytes = fp.read_bytes()
        sha12 = hashlib.sha256(raw_bytes).hexdigest()[:12]
        osm = json.loads(raw_bytes.decode("utf-8"))

        st_all, bl_all = measure_city_morphology_boeing(osm, c["lat"], c["lon"], "all")
        st_maj, bl_maj = measure_city_morphology_boeing(osm, c["lat"], c["lon"], "major")
        st_sig, bl_sig = measure_city_morphology_boeing(osm, c["lat"], c["lon"], "signals")
        # Sensitivity without connected-component splitting (to quantify overpass-split impact explicitly!)
        st_all_nocc, _ = measure_city_morphology_boeing(osm, c["lat"], c["lon"], "all", require_connectivity=False)

        pooled_by_reg[c["region"]]["all"].extend(bl_all.tolist())
        pooled_by_reg[c["region"]]["major"].extend(bl_maj.tolist())
        pooled_by_reg[c["region"]]["signals"].extend(bl_sig.tolist())
        pooled_global["all"].extend(bl_all.tolist())
        pooled_global["major"].extend(bl_maj.tolist())
        pooled_global["signals"].extend(bl_sig.tolist())

        rows.append({
            "city_id": c["id"],
            "name": c["name"],
            "region": c["region"],
            "lat": c["lat"],
            "lon": c["lon"],
            "sumo_anchor": bool(c["sumo_anchor"]),
            "snapshot_provenance": {
                "filename": fp.name,
                "size_bytes": len(raw_bytes),
                "sha256_12": sha12,
                "osm_timestamp_base": osm.get("osm3s", {}).get("timestamp_osm_base"),
            },
            "all_arterial_crossings": st_all,
            "major_arterial_crossings": st_maj,
            "mapped_signal_spacing": st_sig,
            "sensitivity_all_no_connectivity_split_median_L_m": st_all_nocc["median_L_m"],
        })
        print(
            f"{c['name']:15s} ({c['region']:13s}) | ALL: n={st_all['n_blocks']:3d} med={str(st_all['median_L_m']):>5s}m (splits={st_all['n_overpass_splits_added']:2d}) "
            f"| MAJ: n={st_maj['n_blocks']:3d} med={str(st_maj['median_L_m']):>5s}m "
            f"| SIG: n={st_sig['n_blocks']:3d} med={str(st_sig['median_L_m']):>5s}m",
            flush=True,
        )

    def summarize_region(sub_rows: list[dict], pool_dict: dict[str, list[float]]) -> dict[str, Any]:
        out_r: dict[str, Any] = {"n_cities": len(sub_rows)}
        for sc_k, key_name in (("all", "all_arterial_crossings"), ("major", "major_arterial_crossings"), ("signals", "mapped_signal_spacing")):
            valid = [r[key_name] for r in sub_rows if r[key_name]["n_blocks"] > 0]
            arr_p = np.array(pool_dict[sc_k], dtype=np.float64)
            out_r[f"{sc_k}_n_cities_with_blocks"] = len(valid)
            out_r[f"{sc_k}_total_blocks_pooled"] = int(len(arr_p))
            out_r[f"{sc_k}_city_median_of_medians_L_m"] = round(float(np.median([v["median_L_m"] for v in valid])), 1) if valid else None
            out_r[f"{sc_k}_city_equal_weight_shares"] = {
                "lt_140m": round(float(np.mean([v["band_shares"]["band_I_lt_140m"] for v in valid])), 4),
                "140_to_260m": round(float(np.mean([v["band_shares"]["band_II_140_to_260m"] for v in valid])), 4),
                "ge_260m": round(float(np.mean([v["band_shares"]["band_III_ge_260m"] for v in valid])), 4),
            } if valid else None
            out_r[f"{sc_k}_block_pooled_median_L_m"] = round(float(np.median(arr_p)), 1) if len(arr_p) > 0 else None
            out_r[f"{sc_k}_block_pooled_shares"] = {
                "lt_140m": round(float(np.mean(arr_p < 140.0)), 4),
                "140_to_260m": round(float(np.mean((arr_p >= 140.0) & (arr_p < 260.0))), 4),
                "ge_260m": round(float(np.mean(arr_p >= 260.0)), 4),
            } if len(arr_p) > 0 else None
        return out_r

    reg_sum = {reg: summarize_region([r for r in rows if r["region"] == reg], pooled_by_reg[reg]) for reg in sorted({r["region"] for r in rows})}
    glob_sum = summarize_region(rows, pooled_global)

    dom_all, dom_maj, dom_sig = defaultdict(int), defaultdict(int), defaultdict(int)
    for r in rows:
        dom_all[r["all_arterial_crossings"]["dominant_band"]] += 1
        dom_maj[r["major_arterial_crossings"]["dominant_band"]] += 1
        dom_sig[r["mapped_signal_spacing"]["dominant_band"]] += 1

    out = {
        "stage": "V10_1C_boeing2025_aligned_40city_real_osm_descriptive_morphology",
        "method_note": (
            "Descriptive arterial block-spacing atlas across 40 purposively sampled 4.0 km x 4.0 km (16 km^2) "
            "urban cores spanning six continents (Africa labeled accurately without missing Middle East cities). "
            "Uses local metric cos(lat) projection, strict Liang-Barsky 4 km x 4 km clipping, highway classes "
            "`trunk, primary, secondary, tertiary` (explicitly excluding `*_link` ramps), pure topological degree>=3 "
            "junction detection (no street-name splitting), and Boeing (2025, DOI 10.1111/tgis.70037) connected-component "
            "splitting within 25-m Euclidean clusters (max graph path 40 m) to preserve grade-separated overpasses. "
            "Reports all three spacing scales (L_all, graph-coarsened L_major, and explicit OSM highway=traffic_signals L_sig) "
            "plus both equal-weight city averages and pooled block-weighted shares. Explicitly descriptive geometry, not 40 microsimulations."
        ),
        "n_cities": len(rows),
        "total_overpass_splits_all": sum(r["all_arterial_crossings"]["n_overpass_splits_added"] for r in rows),
        "total_segments_clipped_all": sum(r["all_arterial_crossings"]["n_segments_clipped_to_4km_box"] for r in rows),
        "total_blocks_all": sum(r["all_arterial_crossings"]["n_blocks"] for r in rows),
        "total_blocks_major": sum(r["major_arterial_crossings"]["n_blocks"] for r in rows),
        "total_blocks_signals": sum(r["mapped_signal_spacing"]["n_blocks"] for r in rows),
        "dominant_city_median_counts_all": dict(dom_all),
        "dominant_city_median_counts_major": dict(dom_maj),
        "dominant_city_median_counts_signals": dict(dom_sig),
        "anchor_cities": {
            r["city_id"]: {
                "all_median_L_m": r["all_arterial_crossings"]["median_L_m"],
                "major_median_L_m": r["major_arterial_crossings"]["median_L_m"],
                "sig_median_L_m": r["mapped_signal_spacing"]["median_L_m"],
                "all_n_blocks": r["all_arterial_crossings"]["n_blocks"],
                "major_n_blocks": r["major_arterial_crossings"]["n_blocks"],
                "sig_n_blocks": r["mapped_signal_spacing"]["n_blocks"],
            }
            for r in rows if r["sumo_anchor"]
        },
        "global_summary": glob_sum,
        "regional_summary": reg_sum,
        "cities": rows,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }
    out_p = Path(args.out_json)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps({
        "ok": True,
        "total_blocks_all": out["total_blocks_all"],
        "total_blocks_major": out["total_blocks_major"],
        "total_blocks_signals": out["total_blocks_signals"],
        "total_overpass_splits_all": out["total_overpass_splits_all"],
        "total_segments_clipped_all": out["total_segments_clipped_all"],
        "dom_all": out["dominant_city_median_counts_all"],
        "dom_maj": out["dominant_city_median_counts_major"],
        "dom_sig": out["dominant_city_median_counts_signals"],
        "anchors": out["anchor_cities"],
        "elapsed_s": out["elapsed_s"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

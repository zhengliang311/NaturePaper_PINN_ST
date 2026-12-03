#!/usr/bin/env python3
"""Extract exact edge-by-edge spatial occupancy footprints on verbatim OpenStreetMap GIS networks
(Salt Lake City 700 East & Paris Boulevard Saint-Germain) for Paper 1 v5.0 Hero GIS Figure 4.

Imports CITY_SPECS, compute_bypass_route, parse_tls_masks, RealOSMTLSController, and write_routes_xml
DIRECTLY from scripts/remote/v3_s3_s4/run_v4_real_osm_sumo_20seed.py (zero logic drift!).
Saves per-edge mean occupancy during peak active+post-clearance shadow window (t = 780..1200 s)
averaged over N = 5 unseen seeds (301..305) for Baseline, Strong_MP, Strong_MP_IncAware, and
RegimeB_Sym_WaveHold into artifacts/remote_evidence/v4_flagship_20261202/v5_real_osm_spatial_occupancy.json.
"""

from __future__ import annotations

from collections import deque
from concurrent.futures import ProcessPoolExecutor, as_completed
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "remote" / "v3_s3_s4"))
import run_v4_real_osm_sumo_20seed as eng  # noqa: E402

for p in ("/usr/share/sumo/tools", r"D:\Sumo\tools"):
    if os.path.isdir(p) and p not in sys.path:
        sys.path.insert(0, p)
import traci  # noqa: E402


def run_spatial_sim(args: tuple) -> dict:
    city_key, net_path_str, bypass_route, tls_masks, policy, seed = args
    spec = eng.CITY_SPECS[city_key]
    net_path = Path(net_path_str)
    tmpdir = Path(tempfile.mkdtemp(prefix=f"v5map_{city_key}_{policy}_s{seed}_"))
    try:
        rou_path = tmpdir / "routes.rou.xml"
        eng.write_routes_xml(rou_path, spec, bypass_route, seed, True, 0.0)
        cmd = [
            eng.SUMO_BIN, "-n", str(net_path), "-r", str(rou_path),
            "--step-length", "1.0",
            "--time-to-teleport", "-1",
            "--collision.action", "warn",
            "--seed", str(seed),
            "--no-warnings", "true",
            "--no-step-log", "true",
        ]
        traci.start(cmd)

        ctrls = {
            tid: eng.RealOSMTLSController(tid, tls_masks[tid], spec["cycle_s"], spec["g_main"], spec["g_cross"], spec["yellow_s"], spec["allred_s"], spec["g_min"])
            for _, tid, _ in spec["tls_ordered"]
        }
        eff_tau = 30
        buf: deque[dict] = deque(maxlen=eff_tau + 1)
        inc_s, inc_e = spec["inc_start_s"], spec["inc_end_s"]
        hold_dur = int(round(spec["block_len_m"] / spec["wave_w_mps"]))
        block_edge = spec["block_edge"]
        valid_lanes = set(traci.lane.getIDList())
        block_lanes = [f"{block_edge}_{li}" for li in spec["block_lanes"] if f"{block_edge}_{li}" in valid_lanes]
        orig_lane_speeds = {lid: traci.lane.getMaxSpeed(lid) for lid in block_lanes}

        # Track all non-internal real OSM edges
        all_edges = [e for e in traci.edge.getIDList() if not e.startswith(":")]
        occ_sum = {e: 0.0 for e in all_edges}
        occ_max = {e: 0.0 for e in all_edges}
        n_samp = 0
        # Window covering late active + post-clearance shadow (t = 780..1260 s; sampled every 5 s for speed)
        win_lo, win_hi = 780, 1260

        # We only need up to t = 1300 s for peak spatial occupancy snapshot!
        sim_stop = 1300
        for t in range(sim_stop):
            if t == inc_s:
                for lid in block_lanes:
                    traci.lane.setMaxSpeed(lid, 0.001)
            elif t == inc_e:
                for lid in block_lanes:
                    traci.lane.setMaxSpeed(lid, orig_lane_speeds[lid])

            up_occ = max((traci.edge.getLastStepOccupancy(e) for e in spec["upstream_guard_edges"]), default=0.0)
            crit_occ = max((traci.edge.getLastStepOccupancy(e) for e in spec["crit_block_edges"]), default=0.0)
            mp_snap = {}
            for mtid, medges in spec.get("tls_mp_edges", {}).items():
                q_in = sum(traci.edge.getLastStepVehicleNumber(e) for e in medges["in_nb"])
                occ_dn = max((traci.edge.getLastStepOccupancy(e) for e in medges["dn_nb"]), default=0.0)
                q_cr = sum(traci.edge.getLastStepVehicleNumber(e) for e in medges["in_cr"])
                mp_snap[mtid] = (q_in, occ_dn, q_cr)
            raw_inc_active = bool(inc_s <= t < inc_e)
            raw_since_inc = (t - inc_s) if t >= inc_s else -1
            raw_since_clr = (t - inc_e) if t >= inc_e else -1
            buf.append({
                "t": t, "up_occ": up_occ, "crit_occ": crit_occ, "mp": mp_snap,
                "inc_active": raw_inc_active, "since_inc": raw_since_inc, "since_clr": raw_since_clr,
            })
            obs = buf[0]

            g_m_nom, g_c_nom, g_min = spec["g_main"], spec["g_cross"], spec["g_min"]
            tot_g = g_m_nom + g_c_nom
            minor_set = spec.get("minor_feeder_tls", set())
            for _, tid, _ in spec["tls_ordered"]:
                if tid in minor_set:
                    gm, gc, gnb = tot_g - g_min, g_min, None
                else:
                    gm, gc, gnb = g_m_nom, g_c_nom, None
                if policy == "Baseline":
                    pass
                elif policy == "RegimeB_Sym_WaveHold":
                    target_meters = spec["meter_tls"]
                    detected = obs["since_inc"] >= 0
                    in_window = obs["inc_active"] or (0 <= obs["since_clr"] <= hold_dur)
                    guard_ok = obs["up_occ"] < 0.72
                    if tid in target_meters and detected and in_window and guard_ok:
                        gm = g_min
                        gc = tot_g - gm
                elif policy in ("Strong_MP", "Strong_MP_IncAware"):
                    if tid in obs["mp"]:
                        q_in, occ_dn, q_cr = obs["mp"][tid]
                        eff_occ_dn = 1.0 if (policy == "Strong_MP_IncAware" and obs["inc_active"] and tid == spec["local_tls"]) else occ_dn
                        if eff_occ_dn > 0.28 or (policy == "Strong_MP_IncAware" and obs["inc_active"] and tid in spec["meter_tls"] and obs["crit_occ"] > 0.25):
                            p_nb = max(0.0, (q_in + 1.0) * (1.0 - min(1.0, max(eff_occ_dn, obs["crit_occ"] if (policy == "Strong_MP_IncAware" and obs["inc_active"]) else 0.0) / 0.62)))
                            p_cr = q_cr + 2.0
                            frac = p_nb / max(1e-6, p_nb + p_cr)
                            if tls_masks[tid]["has_sb"]:
                                gnb = max(g_min, min(g_m_nom, int(round(g_min + frac * (g_m_nom - g_min)))))
                                gm, gc = g_m_nom, g_c_nom
                            else:
                                gm = max(g_min, min(tot_g - g_min, int(round(g_min + frac * (tot_g - 2 * g_min)))))
                                gc = tot_g - gm
                ctrls[tid].set_targets(gm, gc, gnb)
                traci.trafficlight.setRedYellowGreenState(tid, ctrls[tid].step())

            traci.simulationStep()
            if win_lo <= t <= win_hi and (t % 5 == 0):
                n_samp += 1
                for e in all_edges:
                    ov = traci.edge.getLastStepOccupancy(e)
                    occ_sum[e] += ov
                    if ov > occ_max[e]:
                        occ_max[e] = ov
        traci.close()
        return {
            "city": city_key, "policy": policy, "seed": seed,
            "edge_mean_occ": {e: round(occ_sum[e] / max(1, n_samp), 4) for e in all_edges if occ_sum[e] > 0.0},
            "edge_max_occ": {e: round(occ_max[e], 4) for e in all_edges if occ_max[e] > 0.0},
        }
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def main() -> int:
    t0 = time.monotonic()
    net_dir = ROOT / "artifacts" / "local_data" / "real_osm_v4"
    out_path = ROOT / "artifacts" / "remote_evidence" / "v4_flagship_20261202" / "v5_real_osm_spatial_occupancy.json"
    policies = ["Baseline", "Strong_MP", "Strong_MP_IncAware", "RegimeB_Sym_WaveHold"]
    seeds = [301, 302, 303, 304, 305]

    jobs = []
    meta_by_city = {}
    for city_key in ("slc_700e_osm", "paris_bsg_osm"):
        spec = eng.CITY_SPECS[city_key]
        net_path = net_dir / spec["net_file"]
        bypass_route = eng.compute_bypass_route(net_path, spec["main_nb_route"][0], spec["main_nb_route"][-1], spec["bypass_forbid"])
        tls_masks = eng.parse_tls_masks(net_path, spec)
        meta_by_city[city_key] = {
            "net_file": spec["net_file"],
            "block_edge": spec["block_edge"],
            "crit_block_edges": spec["crit_block_edges"],
            "crit_cross_edges": spec["crit_cross_edges"],
            "main_nb_route": spec["main_nb_route"],
            "bypass_route": bypass_route,
            "meter_tls": spec["meter_tls"],
            "crit_junction_tls": spec["crit_junction_tls"],
            "tls_ordered": spec["tls_ordered"],
        }
        for pol in policies:
            for s in seeds:
                jobs.append((city_key, str(net_path), bypass_route, tls_masks, pol, s))

    print(f"Running {len(jobs)} real-OSM spatial occupancy snapshots (t=780..1260s, seeds 301..305) across 6 local workers...", flush=True)
    raw = []
    with ProcessPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(run_spatial_sim, j) for j in jobs]
        for idx, fu in enumerate(as_completed(futs), 1):
            raw.append(fu.result())
            if idx % 8 == 0 or idx == len(jobs):
                print(f"  Completed {idx}/{len(jobs)} ({time.monotonic() - t0:.1f}s)", flush=True)

    # Aggregate mean across 5 seeds per (city, policy)
    agg = {}
    for city_key in ("slc_700e_osm", "paris_bsg_osm"):
        agg[city_key] = {"meta": meta_by_city[city_key], "policies": {}}
        for pol in policies:
            sub = [r for r in raw if r["city"] == city_key and r["policy"] == pol]
            edges = set()
            for r in sub:
                edges.update(r["edge_mean_occ"].keys())
            mean_map = {}
            max_map = {}
            for e in sorted(edges):
                mean_map[e] = round(float(np.mean([r["edge_mean_occ"].get(e, 0.0) for r in sub])), 4)
                max_map[e] = round(float(np.mean([r["edge_max_occ"].get(e, 0.0) for r in sub])), 4)
            agg[city_key]["policies"][pol] = {"edge_mean_occ": mean_map, "edge_max_occ": max_map}

    out = {
        "purpose": "v5.0 Real-OSM spatial edge occupancy footprints for Hero GIS Figure 4",
        "window_s": [780, 1260],
        "seeds": seeds,
        "sumo_bin": eng.SUMO_BIN,
        "cities": agg,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }
    out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"Saved {out_path} in {time.monotonic() - t0:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

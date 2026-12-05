#!/usr/bin/env python3
"""v9.0 Stage E2: True End-to-End Dynamic Multi-Event Closed-Loop H2->H3 SUMO Worker.

Simulates continuous 5,400-s (90-min) operational shifts on real OpenStreetMap Salt Lake City
700 East (`slc_700e_central_real.net.xml`), each containing 3 consecutive operational alert slots
(t = 450 s, 1,950 s, 3,450 s) with natural inter-episode queue carryover and heterogeneous physical
blockage durations ({240, 300, 360, 420} s when Y=1; zero blockage when Y=0).

Episode realizations (Y, ConformalSet) are drawn verbatim from the verified California 2024-11
Info-2 stopping-time delayed-feedback Mondrian ACI (alpha=0.10, gamma=0.01) empirical confusion
matrix (N=13,940 observable alerts: base rate 8.95%, singleton {1} PPV 26.69%, abstention 56.90%).

Five closed-loop trigger architectures are evaluated on IDENTICAL episode streams and IDENTICAL
decoupled vehicle demand draws:
  1. Baseline_Fixed_NeverMeter
  2. Uncalibrated_AlwaysMeter
  3. NoAbstain_ActOn_1_or_01
  4. Conformal_Abstain_Singleton1
  5. Oracle_PerfectForesight

Enforces full 4-invariant hardware safety monitor (max continuous green <= 86 s per link,
0 teleports, exact finite-horizon Common-OD excess travel time across the full 5,400-s shift).
"""

from __future__ import annotations

import argparse
from collections import deque
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import random
import shutil
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

# Support both HPC flat `scripts/` layout and local repo layout
_HERE = Path(__file__).resolve().parent
for _cand in (_HERE, _HERE.parent / "v8_audit"):
    if (_cand / "run_v8_r3_faithful_sumo_worker.py").exists() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))
import run_v8_r3_faithful_sumo_worker as v8w  # noqa: E402


# Exact verified California 2024-11 Info-2 stopping-time delayed-feedback Mondrian ACI (alpha=0.10)
# joint counts across N = 13,940 observable alerts (v8_r2_ca_stopping_sharp_summary.json)
CA_2024_11_I2_CELLS: list[tuple[int, str, int]] = [
    (1, "S1", 461),    # TP: singleton {1}, true cascade
    (1, "AMB", 657),   # Abstained positive: {0,1}, true cascade
    (1, "S0", 130),    # FN: singleton {0}, true cascade
    (0, "S1", 1266),   # FP: singleton {1}, false alarm
    (0, "AMB", 7275),  # Abstained negative: {0,1}, no cascade
    (0, "S0", 4151),   # TN: singleton {0}, no cascade
]
CA_CELL_WEIGHTS = [c[2] for c in CA_2024_11_I2_CELLS]
# True upstream-propagating incidents (Y=1) exceed SLC's cascade threshold t_cascade=250 s:
CA_DUR_CHOICES_S = [300, 360, 420, 480]
EPISODE_STARTS_S = [450, 1950, 3450]
SHIFT_END_S = 5400


def sample_shift_episodes(shift_seed: int) -> list[dict]:
    """Deterministically sample 3 consecutive alert episodes from the exact CA 2024-11 Info-2 ACI law."""
    rng = random.Random(shift_seed * 10007 + 90210)
    eps = []
    for slot_idx, t_start in enumerate(EPISODE_STARTS_S):
        y, cset, _ = rng.choices(CA_2024_11_I2_CELLS, weights=CA_CELL_WEIGHTS, k=1)[0]
        dur = rng.choice(CA_DUR_CHOICES_S) if y == 1 else 360
        eps.append({
            "slot": slot_idx,
            "t_start": t_start,
            "y_true": int(y),
            "conformal_set": cset,
            "block_dur_s": int(dur) if y == 1 else 0,
            "meter_dur_s": int(dur),
        })
    return eps


def trigger_active_for_policy(trigger_policy: str, ep: dict) -> bool:
    if trigger_policy == "Baseline_Fixed_NeverMeter":
        return False
    if trigger_policy == "Uncalibrated_AlwaysMeter":
        return True
    if trigger_policy == "NoAbstain_ActOn_1_or_01":
        return ep["conformal_set"] in ("S1", "AMB")
    if trigger_policy == "Conformal_Abstain_Singleton1":
        return ep["conformal_set"] == "S1"
    if trigger_policy == "Oracle_PerfectForesight":
        return ep["y_true"] == 1
    raise ValueError(f"Unknown trigger_policy: {trigger_policy}")


def generate_shift_decoupled_demand(
    spec: dict,
    bypass_route: list[str],
    turn_routes: dict[str, list[str]],
    shift_seed: int,
    bypass_frac: float,
    div_windows: list[tuple[int, int]],
) -> tuple[list[tuple[float, str, str, str, str]], str]:
    """Decoupled demand_rng vs route_rng across the entire 5,400-s shift (identical across all 5 policies)."""
    demand_rng = random.Random(shift_seed * 7919 + 17)
    route_rng = random.Random(shift_seed * 104729 + 31)
    end_s = int(spec["sim_end_s"])
    vehs: list[tuple[float, str, str, str, str]] = []

    def gen_stream(prefix: str, base_rid: str, vph: float, div_rid: str | None = None):
        if vph <= 0:
            return
        lam = vph / 3600.0
        t = demand_rng.expovariate(lam)
        idx = 0
        while t < end_s - 60:
            u_div = route_rng.random()
            rid = base_rid
            vid = f"{prefix}_{idx}"
            if div_rid and bypass_frac > 0.0 and any(a <= t <= b for a, b in div_windows):
                if u_div < bypass_frac:
                    rid = div_rid
                    vid = f"byp_{idx}"
            vehs.append((round(t, 2), vid, rid, base_rid, v8w.classify_subgroup(vid, spec)))
            idx += 1
            t += demand_rng.expovariate(lam)

    gen_stream("aff", "r_main_aff", spec["main_aff_vph"], "r_bypass_aff" if bypass_route else None)
    if spec["main_opp_vph"] > 0 and spec["main_opp_route"]:
        gen_stream("opp", "r_main_opp", spec["main_opp_vph"])

    turn_frac = float(spec.get("turn_frac", 0.0))
    for cname in spec["cross_routes"]:
        vph = spec["cross_vph_map"][cname] if "cross_vph_map" in spec else spec["cross_vph_per_dir"]
        if cname in turn_routes and turn_frac > 0:
            gen_stream(cname, f"r_{cname}", vph * (1.0 - turn_frac))
            gen_stream(f"{cname}_T", f"r_{cname}_T", vph * turn_frac)
        else:
            gen_stream(cname, f"r_{cname}", vph)

    vehs.sort(key=lambda x: (x[0], x[1]))
    h = hashlib.sha256("\n".join(f"{t:.2f},{v},{r}" for t, v, r, _, _ in vehs).encode("utf-8")).hexdigest()[:16]
    return vehs, h


def run_single_shift(job: dict) -> dict:
    t0 = time.monotonic()
    sumo_bin, _ = v8w.configure_sumo_runtime()
    import traci  # type: ignore

    spec = dict(job["spec"])
    spec["sim_end_s"] = SHIFT_END_S
    net_path = Path(job["net_path"])
    bypass_route = job["bypass_route"]
    turn_routes = job["turn_routes"]
    tls_masks = job["tls_masks"]
    route_ff_map = job["route_ff_map"]
    edge_len_m = job["edge_len_m"]
    edge_lanes_net = job["edge_lanes_net"]

    shift_seed = int(job["shift_seed"])
    control_mode = str(job["control_mode"])
    trigger_policy = str(job["trigger_policy"])
    bypass_frac = 0.20 if control_mode == "bypass20_fixedhold" else 0.0
    tau_blind = 30
    episodes = sample_shift_episodes(shift_seed)

    block_windows = [(ep["t_start"], ep["t_start"] + ep["block_dur_s"]) for ep in episodes if ep["y_true"] == 1]
    # Parallel bypass advisory opens during true disruption windows (IDENTICAL across all 5 policies on the same shift!)
    div_windows = [(ep["t_start"] + 30, ep["t_start"] + ep["block_dur_s"] + 180) for ep in episodes if ep["y_true"] == 1]

    hold_s = int(round(spec["block_len_m"] / spec["wave_w_mps"]))  # 89 s for 402-m SLC block
    alert_active_windows: list[tuple[int, int]] = []
    n_triggers = n_tp = n_fp = 0
    for ep in episodes:
        if trigger_active_for_policy(trigger_policy, ep):
            n_triggers += 1
            if ep["y_true"] == 1:
                n_tp += 1
            else:
                n_fp += 1
            # Exact active-incident alert interval [t_start, t_start + dur); 30-s detection lag is applied via obs buffer `buf`
            alert_active_windows.append((ep["t_start"], ep["t_start"] + ep["meter_dur_s"]))

    tmp_dir = Path(tempfile.mkdtemp(prefix=f"v9cl_{shift_seed}_{trigger_policy[:6]}_"))
    try:
        rou_path = tmp_dir / "routes.rou.xml"
        trip_path = tmp_dir / "tripinfo.xml"
        sum_path = tmp_dir / "summary.xml"

        vehs, demand_hash = generate_shift_decoupled_demand(spec, bypass_route, turn_routes, shift_seed, bypass_frac, div_windows)
        v8w.write_routes_xml_v8(rou_path, spec, bypass_route, turn_routes, vehs)
        veh_meta = {vid: (dep, base_rid, sg) for dep, vid, _, base_rid, sg in vehs}

        cmd = [
            sumo_bin, "-n", str(net_path), "-r", str(rou_path),
            "--tripinfo-output", str(trip_path),
            "--tripinfo-output.write-unfinished", "true",
            "--summary-output", str(sum_path),
            "--step-length", "1.0",
            "--time-to-teleport", "-1",
            "--collision.action", "warn",
            "--seed", str(shift_seed),
            "--no-warnings", "true",
            "--no-step-log", "true",
        ]
        lbl = f"v9cl_{shift_seed}_{control_mode[:4]}_{trigger_policy[:6]}_{os.getpid()}_{random.randint(1000,9999)}"
        traci.start(cmd, label=lbl)
        conn = traci.getConnection(lbl)

        ctrls = {
            tid: v8w.FairNEMAControllerV8(
                tid, tls_masks[tid], spec["cycle_s"], spec["g_main"], spec["g_cross"],
                spec["yellow_s"], spec["allred_s"], spec["g_min"],
            )
            for _, tid, _ in spec["tls_ordered"]
        }

        valid_edges = set(conn.edge.getIDList())
        valid_lanes = set(conn.lane.getIDList())
        block_edge = spec["block_edge"]
        block_lanes = [f"{block_edge}_{li}" for li in spec["block_lanes"] if f"{block_edge}_{li}" in valid_lanes]
        orig_speeds = {lid: conn.lane.getMaxSpeed(lid) for lid in block_lanes}
        meter_list = spec["meter_tls"]
        meter_tls_set = set(meter_list)
        local_tid = spec["local_tls"]
        crit_j_tid = spec["crit_junction_tls"]
        crit_cross_edges = [e for e in spec["crit_cross_edges"] if e in valid_edges]
        up_guard_edges = [e for e in spec["upstream_guard_edges"] if e in valid_edges]
        crit_edges = [e for e in spec["crit_block_edges"] if e in valid_edges]
        monitored = set(up_guard_edges) | set(crit_edges)

        g_m_nom, g_c_nom, g_min = spec["g_main"], spec["g_cross"], spec["g_min"]
        tot_g = g_m_nom + g_c_nom
        min_sh = 0.20  # Exact v8 Upstream_FixedHold min_share of tot_g (20 s at 600 S, 32 s at 500 S)
        r_lo, r_hi = 0.25, 0.80  # Exact v8 DEV-calibrated SA_WH_Dir parameters
        buf: deque[dict] = deque(maxlen=tau_blind + 1)

        blocked_now = False
        crit_lockup_s = 0
        crit_cross_g_total_s = 0
        max_raw_rho = 0.0
        n_rho_clipped = 0
        total_collisions = 0
        total_teleports = 0

        for t in range(SHIFT_END_S):
            should_block = any(a <= t < b for a, b in block_windows)
            if should_block and not blocked_now:
                for lid in block_lanes:
                    conn.lane.setMaxSpeed(lid, 0.001)
                blocked_now = True
            elif (not should_block) and blocked_now:
                for lid, sp_orig in orig_speeds.items():
                    conn.lane.setMaxSpeed(lid, sp_orig)
                blocked_now = False

            ev_now = {eid: float(conn.edge.getLastStepVehicleNumber(eid)) for eid in monitored}
            _, _, rho_up, raw_up, cl_up = v8w.compute_physical_block_density_v8(ev_now, edge_len_m, edge_lanes_net, up_guard_edges)
            _, _, rho_cr, raw_cr, cl_cr = v8w.compute_physical_block_density_v8(ev_now, edge_len_m, edge_lanes_net, crit_edges)
            max_raw_rho = max(max_raw_rho, raw_up, raw_cr)
            n_rho_clipped += int(cl_up) + int(cl_cr)

            alert_now = any(a <= t < b for a, b in alert_active_windows)
            since_clr = -1
            for a, b in alert_active_windows:
                if b <= t < b + hold_s:
                    since_clr = t - b
                    break
            buf.append({
                "up_rho": rho_up,
                "crit_rho": rho_cr,
                "inc_active": alert_now,
                "since_clr": since_clr,
            })
            obs = buf[0]

            active_inc = bool(obs["inc_active"])
            in_hold = (0 <= int(obs["since_clr"]) < hold_s)
            gate_on = active_inc or in_hold
            if gate_on:
                if control_mode == "bypass20_fixedhold":
                    strength = 1.0
                else:
                    headroom = max(0.0, min(1.0, (r_hi - obs["up_rho"]) / (r_hi - r_lo)))
                    if (not active_inc) and obs["crit_rho"] < 0.22:
                        headroom *= 0.35
                    strength = headroom
            else:
                strength = 0.0

            for tid, ctrl in ctrls.items():
                gm, gc, g_aff = g_m_nom, g_c_nom, None
                if gate_on and strength > 0.02:
                    if tid in meter_tls_set:
                        hop_w = 1.0 if tid == meter_list[0] else 0.72
                        eff_s = strength * hop_w
                        if control_mode == "bypass20_fixedhold":
                            target_gm = max(g_min, int(round(min_sh * tot_g)))
                            gm = max(g_min, int(round(g_m_nom - eff_s * (g_m_nom - target_gm))))
                            gc = tot_g - gm
                        else:
                            gm, gc = g_m_nom, g_c_nom
                            g_aff = max(g_min, int(round(g_m_nom - eff_s * (g_m_nom - g_min))))
                    elif tid == local_tid:
                        if active_inc or obs["crit_rho"] > 0.35:
                            target_gm = max(g_min, int(round(0.45 * tot_g)))
                            gm = max(g_min, int(round(g_m_nom - 0.75 * strength * (g_m_nom - target_gm))))
                            gc = tot_g - gm
                ctrl.set_targets(gm, gc, g_aff=g_aff)
                st = ctrl.step(desired_phase=None, cut_aff_now=False)
                conn.trafficlight.setRedYellowGreenState(tid, st)

            conn.simulationStep()
            if ctrls[crit_j_tid].phase == "CROSS_G":
                crit_cross_g_total_s += 1
                if any(
                    conn.edge.getLastStepHaltingNumber(e) >= 3 and conn.edge.getLastStepMeanSpeed(e) < 1.5
                    for e in crit_cross_edges
                ):
                    crit_lockup_s += 1
            total_collisions += int(conn.simulation.getCollidingVehiclesNumber())
            total_teleports += int(conn.simulation.getStartingTeleportNumber())

        conn.close()

        sum_ok = False
        sum_teleports = 0
        if sum_path.exists():
            sroot = ET.parse(sum_path).getroot()
            steps = sroot.findall("step")
            if steps and int(float(steps[-1].attrib.get("time", "0"))) >= SHIFT_END_S - 2:
                sum_ok = True
                sum_teleports = int(steps[-1].attrib.get("teleports", "0"))

        arrived_map: dict[str, tuple[float, float]] = {}
        unfinished_ids: set[str] = set()
        if trip_path.exists():
            troot = ET.parse(trip_path).getroot()
            for ti in troot.findall("tripinfo"):
                vid = ti.attrib["id"]
                dep = float(ti.attrib.get("depart", "-1"))
                arr = float(ti.attrib.get("arrival", "-1"))
                if dep >= 0.0:
                    if arr >= 0.0:
                        arrived_map[vid] = (dep, arr)
                    else:
                        unfinished_ids.add(vid)

        tot_common_od_s = 0.0
        n_unentered = n_unfinished = 0
        for vid, (sched_dep, base_rid, _) in veh_meta.items():
            ff_base = float(route_ff_map.get(base_rid, 0.0))
            if vid in arrived_map:
                _, arr_s = arrived_map[vid]
                _, _, ex_s = v8w.compute_common_od_excess_time(sched_dep, arr_s, float(SHIFT_END_S), ff_base)
            else:
                _, _, ex_s = v8w.compute_common_od_excess_time(sched_dep, None, float(SHIFT_END_S), ff_base)
                if vid in unfinished_ids:
                    n_unfinished += 1
                else:
                    n_unentered += 1
            tot_common_od_s += ex_s

        tot_safety_viol = sum(c.safety_violations for c in ctrls.values())
        max_cont_g = max(c.max_link_cont_green for c in ctrls.values())
        g_max_zone = max(c.g_max for c in ctrls.values())

        return {
            "control_mode": control_mode,
            "trigger_policy": trigger_policy,
            "shift_seed": shift_seed,
            "bypass_frac": bypass_frac,
            "episodes": episodes,
            "n_true_incidents": sum(ep["y_true"] for ep in episodes),
            "n_triggers": n_triggers,
            "n_tp": n_tp,
            "n_fp": n_fp,
            "common_od_delay_vehh": round(tot_common_od_s / 3600.0, 4),
            "n_scheduled_veh": len(veh_meta),
            "n_unentered_veh": n_unentered,
            "n_unfinished_veh": n_unfinished,
            "crit_lockup_pct": round(100.0 * crit_lockup_s / max(1, crit_cross_g_total_s), 3),
            "max_link_cont_green": int(max_cont_g),
            "g_max_zone": int(g_max_zone),
            "max_cont_green_violation": int(max_cont_g > g_max_zone),
            "safety_violations": int(tot_safety_viol),
            "teleports": int(max(total_teleports, sum_teleports)),
            "collisions": int(total_collisions),
            "max_raw_rho": round(max_raw_rho, 4),
            "n_rho_clipped": int(n_rho_clipped),
            "summary_xml_verified": bool(sum_ok),
            "demand_hash": demand_hash,
            "elapsed_s": round(time.monotonic() - t0, 2),
        }
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shard-id", required=True)
    ap.add_argument("--control-mode", required=True, choices=("bypass20_fixedhold", "nobypass_dir_sawh"))
    ap.add_argument("--seed-start", type=int, required=True)
    ap.add_argument("--seed-end", type=int, required=True)
    ap.add_argument("--net-dir", required=True)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out-json", required=True)
    args = ap.parse_args()

    t0 = time.monotonic()
    v8w.configure_sumo_runtime()
    spec = dict(v8w.REAL_OSM_SPECS["slc_700e_sb_osm"])
    net_path = Path(args.net_dir) / spec["net_file"]
    byp, trs, masks, rff, elen, elan = v8w.prepare_city_runtime_v8(spec, net_path)

    policies = [
        "Baseline_Fixed_NeverMeter",
        "Uncalibrated_AlwaysMeter",
        "NoAbstain_ActOn_1_or_01",
        "Conformal_Abstain_Singleton1",
        "Oracle_PerfectForesight",
    ]
    jobs = []
    for s in range(args.seed_start, args.seed_end + 1):
        for pol in policies:
            jobs.append({
                "spec": spec,
                "net_path": str(net_path),
                "bypass_route": byp,
                "turn_routes": trs,
                "tls_masks": masks,
                "route_ff_map": rff,
                "edge_len_m": elen,
                "edge_lanes_net": elan,
                "control_mode": args.control_mode,
                "trigger_policy": pol,
                "shift_seed": s,
            })

    rows = []
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(run_single_shift, j) for j in jobs]
        for f in as_completed(futs):
            rows.append(f.result())

    rows.sort(key=lambda r: (r["shift_seed"], r["trigger_policy"]))
    out_p = Path(args.out_json)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps({
        "shard_id": args.shard_id,
        "control_mode": args.control_mode,
        "n_runs": len(rows),
        "elapsed_s": round(time.monotonic() - t0, 2),
        "runs": rows,
    }, indent=2), encoding="utf-8")
    print(json.dumps({"ok": True, "shard_id": args.shard_id, "n_runs": len(rows), "elapsed_s": round(time.monotonic() - t0, 2)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

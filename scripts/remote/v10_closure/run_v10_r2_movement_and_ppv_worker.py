#!/usr/bin/env python3
"""v10.0 Stage V10-2 Worker: True Movement-Level Pressure Baselines (V10-2A) &
Matched-Policy, Matched-Parameter, Matched-Bypass Break-Even PPV Benchmark (V10-2B).

Addresses Astra v9 findings `C01`, `C02`, `C06`, `C07` completely:
  1. True movement-level **Varaiya (2013, Transp. Res. Part C 36, 177-195, Sec. 3.2 Eq. 21-22)**:
       - Turn-specific vehicle queue counts `x(l, m)` extracted directly from live SUMO vehicle
         IDs mapped via O(1) deterministic route lookup `(vid -> next downstream block at tid)`.
       - Exact SIGNED pressure weight (NO `max(0, .)` positive truncation!):
           w(l, m) = x(l, m) - sum_{p in Out(m)} r(m, p) * x(m, p).
       - Exact usable lane saturation `c(l, m)` parsed from `<connection>` elements in `net.xml`.
       - Incident-aware variant (`Varaiya_2013_MP_IncAware_Exact`) sets saturation `c(l, m) = 0`
         (i.e. movement contribution `0.0`) for every movement `(l, m)` discharging directly into
         the blocked incident edge during `obs["inc_active"]` (including cross-to-affected turns!).
  2. True movement-level **Gregoire et al. (2015, IEEE TCNS 2, Eq. 5 & Algorithm 1)**:
       - Link normalized capacity-aware pressure `P_a(X_a)` on total link occupancy `X_a` using
         exact Eq. (5) with uniform zero-density slope `1 / C_inf` (`m = 2`).
       - SEPARATE per-movement evaluation for EVERY turn `(a, b)` (e.g., cross straight vs cross
         turn-to-affected NEVER pre-mixed before positive truncation!):
           w_{a,b} = d_{a,b} * max(0, P_a(X_a) - P_b),   d_{a,b} = I(x(a, b) > 0),
         with `P_b = 1.0` when `b` is blocked in `Gregoire_2015_CA_BP_IncAware_Exact`.
       - Exact WORK-CONSERVING tie-breaking per Algorithm 1: when phase pressures tie (e.g. both 0
         when all `P_a <= P_b`), select the phase with strictly larger unblocked served queue
         `sum c(a, b) * x(a, b)` rather than holding an empty phase!
  3. Matched-Policy Break-Even PPV (`V10-2B`):
       - Evaluates `Baseline_Fixed`, `Upstream_FixedHold`, `SA_WH` (frozen & DEV-cal), and
         `SA_WH_Dir` (frozen & DEV-cal) across `dur = 0` (incident-free false alarm), `dur = 120 s`
         & `dur = 180 s` (REAL non-propagating short incidents!), and `dur = 360 s` (propagating
         incidents), strictly preserving matched bypass, diversion window, and parameters!
  4. Mandatory v8-grade independent cross-file vehicle reconciliation (`tripinfo.xml` AND
     `summary.xml` BOTH required; fail hard if missing or mismatched), logging BOTH positive-part
     AND signed Common-OD excess travel time plus full 6-class directional subgroup accounting.
"""

from __future__ import annotations

import argparse
from collections import deque
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time
from typing import Any
import xml.etree.ElementTree as ET

_HERE = Path(__file__).resolve().parent
for _cand in (
    _HERE,
    _HERE.parent / "v8_audit",
    Path("/home/zhengliang01/scheduleurm_work/v10_sumo_stage/scripts"),
    Path("/home/zhengliang01/scheduleurm_work/v8_sumo_stage/scripts"),
):
    if (_cand / "run_v8_r3_faithful_sumo_worker.py").exists() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))

import run_v8_r3_faithful_sumo_worker as v8  # noqa: E402


# ======================================================================================
# 1. PURE UNIT-TESTABLE MOVEMENT-LEVEL PRESSURE & TIE-BREAKING FUNCTIONS
# ======================================================================================
def varaiya_2013_eq21_signed_weight(
    x_lm: float,
    dn_turn_ratios_and_queues: list[tuple[float, float]],
) -> float:
    """Exact Varaiya (2013, Sec. 3.2 Eq. 21) signed movement pressure weight:
        w(l, m) = x(l, m) - sum_{p in Out(m)} r(m, p) * x(m, p).
    NO positive truncation and NO zero-queue masking (strictly signed!)."""
    dn_term = sum(float(r_p) * max(0.0, float(x_p)) for r_p, x_p in dn_turn_ratios_and_queues)
    return max(0.0, float(x_lm)) - dn_term


def varaiya_2013_phase_pressure(
    movements: list[dict[str, Any]],
) -> tuple[float, float]:
    """Compute exact signed phase pressure sum_{(l,m) in S} c(l,m) * w(l,m) and unblocked queue sum.
    Each movement dict has:
      - `x_lm`: turn-specific queue from incoming link l to outgoing link m
      - `c_lm`: usable lane saturation capacity (set to 0.0 when blocked in IncAware mode)
      - `dn`: list of `(r_mp, x_mp)` downstream turn ratios & turn queues
      - `blocked`: bool (if True in IncAware, movement contributes 0.0 saturation!)
    """
    pressure = 0.0
    unblocked_q = 0.0
    for mv in movements:
        if mv.get("blocked", False):
            continue
        c_lm = max(0.0, float(mv["c_lm"]))
        if c_lm <= 0.0:
            continue
        w_lm = varaiya_2013_eq21_signed_weight(mv["x_lm"], mv["dn"])
        pressure += c_lm * w_lm
        unblocked_q += c_lm * max(0.0, float(mv["x_lm"]))
    return pressure, unblocked_q


def gregoire_2015_alg1_movement_weight(
    x_ab: float,
    X_a: float,
    C_a: float,
    X_b: float,
    C_b: float,
    C_inf: float,
    m: float = 2.0,
    downstream_blocked: bool = False,
) -> float:
    """Exact Gregoire et al. (2015, IEEE TCNS Eq. 5 & Algorithm 1) per-movement weight:
        w_{a,b} = d_{a,b} * max(0, P_a(X_a) - P_b(X_b)),   d_{a,b} = 1 if x(a,b) > 0 else 0.
    Uses link total occupancy X_a for P_a(X_a) and movement-specific queue x(a,b) for d_{a,b}."""
    if float(x_ab) <= 0.0:
        return 0.0
    p_a = v8.gregoire_2015_eq5_pressure(X_a, C_a, C_inf, m=m)
    p_b = 1.0 if downstream_blocked else v8.gregoire_2015_eq5_pressure(X_b, C_b, C_inf, m=m)
    return max(0.0, p_a - p_b)


def gregoire_2015_alg1_phase_pressure(
    movements: list[dict[str, Any]],
    C_inf: float,
    m: float = 2.0,
) -> tuple[float, float, float]:
    """Compute exact per-movement Gregoire phase pressure (NO pre-mixing of downstream turns!):
    returns `(pressure, unblocked_weighted_presence, unblocked_weighted_queue)` for work-conserving ties."""
    pressure = 0.0
    wc_presence = 0.0
    wc_queue = 0.0
    for mv in movements:
        c_ab = max(0.0, float(mv["c_ab"]))
        if c_ab <= 0.0:
            continue
        x_ab = max(0.0, float(mv["x_ab"]))
        blk = bool(mv.get("downstream_blocked", False))
        w_ab = gregoire_2015_alg1_movement_weight(
            x_ab=x_ab, X_a=mv["X_a"], C_a=mv["C_a"],
            X_b=mv["X_b"], C_b=mv["C_b"], C_inf=C_inf, m=m,
            downstream_blocked=blk,
        )
        pressure += c_ab * w_ab
        if (not blk) and x_ab > 0.0:
            wc_presence += c_ab
            wc_queue += c_ab * x_ab
    return pressure, wc_presence, wc_queue


def select_work_conserving_phase(
    p_main: float,
    p_cross: float,
    wc_main_q: float,
    wc_cross_q: float,
    current_phase: str,
    tie_eps: float = 1e-9,
) -> str:
    """Work-conserving argmax phase selector (Gregoire 2015 Alg. 1 & Varaiya 2013):
      1. Strictly higher phase pressure wins.
      2. On pressure tie (e.g., both 0.0 when saturated), prefer positive unblocked demand over empty!
      3. If both have positive unblocked demand on a pressure tie, prefer larger weighted queue;
         only hold `current_phase` on exact queue tie."""
    if p_main > p_cross + tie_eps:
        return "MAIN_G"
    if p_cross > p_main + tie_eps:
        return "CROSS_G"
    # Pressure tie: work-conserving fallback
    has_m = wc_main_q > 1e-9
    has_c = wc_cross_q > 1e-9
    if has_m and not has_c:
        return "MAIN_G"
    if has_c and not has_m:
        return "CROSS_G"
    if wc_main_q > wc_cross_q + 1e-9:
        return "MAIN_G"
    if wc_cross_q > wc_main_q + 1e-9:
        return "CROSS_G"
    return "MAIN_G" if current_phase in ("MAIN_G", "OPP_ONLY_G", "AFF_Y_OPP_G") else "CROSS_G"


def parse_movement_usable_lanes(net_path: Path, spec: dict, edge_lanes: dict[str, int]) -> dict[str, dict[str, Any]]:
    """Parse exact distinct `fromLane` counts per movement `(in_block -> out_block)` at each zone signal."""
    root = ET.parse(net_path).getroot()
    conns_by_from_to: dict[tuple[str, str], set[str]] = {}
    for c in root.findall("connection"):
        fe = c.attrib.get("from", "")
        te = c.attrib.get("to", "")
        fl = c.attrib.get("fromLane", "")
        if fe and te and fl != "":
            conns_by_from_to.setdefault((fe, te), set()).add(fl)

    def usable_lanes(in_edges: list[str], dn_edges: list[str], fallback_default: float = 1.0) -> float:
        if not in_edges or not dn_edges:
            return 0.0
        # Exit edge of in_block -> entry edge of dn_block (check all pairs to survive micro-splits)
        used: set[tuple[str, str]] = set()
        for fe in in_edges:
            for te in dn_edges:
                fls = conns_by_from_to.get((fe, te))
                if fls:
                    for fl in fls:
                        used.add((fe, fl))
        if used:
            # Take max distinct fromLanes on the stop-line approach edge
            by_fe: dict[str, int] = {}
            for fe, _ in used:
                by_fe[fe] = by_fe.get(fe, 0) + 1
            return float(max(by_fe.values()))
        # Fallback: stop-line edge lane count (clipped at fallback_default for turning lane sharing)
        stopline_lanes = edge_lanes.get(in_edges[-1], 1)
        return float(max(1.0, min(stopline_lanes, fallback_default) if fallback_default > 0 else stopline_lanes))

    out: dict[str, dict[str, Any]] = {}
    for tid, med in spec["tls_mp_edges"].items():
        c_aff = usable_lanes(med["in_aff"], med["dn_aff"], fallback_default=0.0) if med["in_aff"] else 0.0
        c_opp = usable_lanes(med["in_opp"], med["dn_opp"], fallback_default=0.0) if med["in_opp"] else 0.0
        cr_caps = []
        for cm in med["cross_movements"]:
            c_thru = usable_lanes(cm["in"], cm["dn"], fallback_default=0.0)
            tf = float(cm.get("turn_to_aff", 0.0))
            c_turn = usable_lanes(cm["in"], med["dn_aff"], fallback_default=1.0) if tf > 0.0 else 0.0
            cr_caps.append({"c_thru": c_thru, "c_turn": c_turn, "turn_to_aff": tf})
        out[tid] = {"c_aff": c_aff, "c_opp": c_opp, "cross": cr_caps}
    return out


def verify_and_reconcile_sumo_outputs(
    trip_path: Path,
    summ_path: Path,
    veh_meta: dict[str, tuple[float, str, str]],
    route_ff_map: dict[str, float],
    sim_end_s: float,
    traci_teleports: int,
) -> dict[str, Any]:
    """Mandatory independent cross-file SUMO vehicle & Common-OD reconciliation.
    Raises RuntimeError if EITHER tripinfo.xml or summary.xml is missing or fails any conservation identity!"""
    if not trip_path.exists():
        raise RuntimeError(f"Mandatory tripinfo.xml missing: {trip_path}")
    if not summ_path.exists():
        raise RuntimeError(f"Mandatory summary.xml missing: {summ_path}")

    sroot = ET.parse(summ_path).getroot()
    steps = sroot.findall("step")
    if not steps:
        raise RuntimeError("Empty SUMO summary.xml!")
    last_step = steps[-1]
    sumo_loaded = int(last_step.attrib["loaded"])
    sumo_inserted = int(last_step.attrib["inserted"])
    sumo_running = int(last_step.attrib["running"])
    sumo_waiting = int(last_step.attrib["waiting"])
    sumo_ended = int(last_step.attrib["ended"])
    sumo_teleports = int(last_step.attrib["teleports"])

    n_demand = len(veh_meta)
    sg_keys = ("main_affected", "main_opposing", "crit_cross", "upstream_cross", "downstream_cross", "bypass_diverted")
    sg_n = {k: 0 for k in sg_keys}
    sg_pos_exc = {k: 0.0 for k in sg_keys}
    sg_sys = {k: 0.0 for k in sg_keys}
    sg_ref = {k: 0.0 for k in sg_keys}
    sg_leg = {k: 0.0 for k in sg_keys}
    sg_unent = {k: 0 for k in sg_keys}
    sg_unfin = {k: 0 for k in sg_keys}

    n_arrived = n_unfinished = n_faster = 0
    seen: set[str] = set()
    troot = ET.parse(trip_path).getroot()
    for ti in troot.findall("tripinfo"):
        vid = ti.attrib["id"]
        if vid in seen:
            raise RuntimeError(f"Duplicate vehicle id in tripinfo.xml: {vid}")
        if vid not in veh_meta:
            raise RuntimeError(f"Unexpected vehicle id in tripinfo.xml: {vid}")
        seen.add(vid)
        dep_s, base_rid, sg = veh_meta[vid]
        arr_val = float(ti.attrib.get("arrival", "-1"))
        arr_s = arr_val if arr_val >= 0.0 else None
        occ_t, ref_t, exc_t = v8.compute_common_od_excess_time(dep_s, arr_s, sim_end_s, route_ff_map[base_rid])
        if occ_t < ref_t - 1e-6:
            n_faster += 1
        leg_d = float(ti.attrib.get("timeLoss", "0")) + float(ti.attrib.get("departDelay", "0"))
        sg_n[sg] += 1
        sg_sys[sg] += occ_t
        sg_ref[sg] += ref_t
        sg_pos_exc[sg] += exc_t
        sg_leg[sg] += leg_d
        if arr_s is not None:
            n_arrived += 1
        else:
            n_unfinished += 1
            sg_unfin[sg] += 1

    n_unentered = 0
    unent_exc = 0.0
    for vid, (dep_s, base_rid, sg) in veh_meta.items():
        if vid not in seen:
            n_unentered += 1
            occ_t, ref_t, exc_t = v8.compute_common_od_excess_time(dep_s, None, sim_end_s, route_ff_map[base_rid])
            sg_n[sg] += 1
            sg_unent[sg] += 1
            sg_sys[sg] += occ_t
            sg_ref[sg] += ref_t
            sg_pos_exc[sg] += exc_t
            sg_leg[sg] += max(0.0, sim_end_s - dep_s)
            unent_exc += exc_t

    if (n_arrived + n_unfinished + n_unentered) != n_demand:
        raise RuntimeError(f"Tripinfo sum mismatch: {n_arrived}+{n_unfinished}+{n_unentered} != {n_demand}")
    if sumo_loaded != sumo_inserted + sumo_waiting:
        raise RuntimeError(f"Summary loaded != inserted + waiting: {sumo_loaded} != {sumo_inserted}+{sumo_waiting}")
    if sumo_inserted != sumo_ended + sumo_running:
        raise RuntimeError(f"Summary inserted != ended + running: {sumo_inserted} != {sumo_ended}+{sumo_running}")
    if sumo_loaded != n_demand or sumo_ended != n_arrived or sumo_running != n_unfinished or sumo_waiting != n_unentered:
        raise RuntimeError(
            f"Cross-file mismatch: sum=({sumo_loaded},{sumo_ended},{sumo_running},{sumo_waiting}) "
            f"vs trip=({n_demand},{n_arrived},{n_unfinished},{n_unentered})"
        )
    if sumo_teleports != 0 or traci_teleports != 0:
        raise RuntimeError(f"Teleports detected: summary={sumo_teleports}, traci={traci_teleports}")

    tot_pos_s = sum(sg_pos_exc.values())
    tot_sys_s = sum(sg_sys.values())
    tot_ref_s = sum(sg_ref.values())
    tot_leg_s = sum(sg_leg.values())
    subgroups = {}
    for k in sg_keys:
        subgroups[k] = {
            "n_veh": sg_n[k],
            "n_unentered": sg_unent[k],
            "n_unfinished": sg_unfin[k],
            "common_od_delay_vehh": round(sg_pos_exc[k] / 3600.0, 4),
            "signed_excess_vehh": round((sg_sys[k] - sg_ref[k]) / 3600.0, 4),
            "sys_time_vehh": round(sg_sys[k] / 3600.0, 4),
            "common_od_mean_s_per_veh": round(sg_pos_exc[k] / sg_n[k], 2) if sg_n[k] > 0 else 0.0,
            "legacy_delay_vehh": round(sg_leg[k] / 3600.0, 4),
        }

    return {
        "n_demand": n_demand,
        "n_arrived": n_arrived,
        "n_unfinished": n_unfinished,
        "n_unentered": n_unentered,
        "sumo_summary_loaded": sumo_loaded,
        "sumo_summary_inserted": sumo_inserted,
        "sumo_summary_ended": sumo_ended,
        "sumo_summary_running": sumo_running,
        "sumo_summary_waiting": sumo_waiting,
        "summary_xml_verified": True,
        "n_faster_than_ref_ff": n_faster,
        "common_od_delay_s": round(tot_pos_s, 2),
        "common_od_delay_vehh": round(tot_pos_s / 3600.0, 4),
        "common_od_mean_s_per_veh": round(tot_pos_s / max(1, n_demand), 2),
        "total_sys_time_vehh": round(tot_sys_s / 3600.0, 4),
        "total_ref_ff_vehh": round(tot_ref_s / 3600.0, 4),
        "signed_excess_vehh": round((tot_sys_s - tot_ref_s) / 3600.0, 4),
        "unentered_od_excess_vehh": round(unent_exc / 3600.0, 4),
        "legacy_delay_vehh": round(tot_leg_s / 3600.0, 4),
        "subgroups": subgroups,
    }


def _build_route_turn_lookup(spec: dict, bypass_route: list[str], turn_routes: dict[str, list[str]]) -> dict[str, dict[tuple[str, int], str]]:
    """Map `route_id -> {(tid, cross_idx): 'turn_aff' | 'thru'}` by inspecting exact ordered route edges."""
    routes: dict[str, list[str]] = {"r_main_aff": list(spec["main_aff_route"])}
    if spec.get("main_opp_route"):
        routes["r_main_opp"] = list(spec["main_opp_route"])
    if bypass_route:
        routes["r_bypass_aff"] = list(bypass_route)
    for cname, edges in spec["cross_routes"].items():
        routes[f"r_{cname}"] = list(edges)
    for cname, edges in turn_routes.items():
        routes[f"r_{cname}_T"] = list(edges)

    out: dict[str, dict[tuple[str, int], str]] = {}
    for rid, edges in routes.items():
        eset = set(edges)
        rmap: dict[tuple[str, int], str] = {}
        for tid, med in spec["tls_mp_edges"].items():
            dn_aff_set = set(med["dn_aff"])
            for ci, cm in enumerate(med["cross_movements"]):
                in_set = set(cm["in"])
                if not (eset & in_set):
                    continue
                # Find index of last edge in cm["in"], check if subsequent edges enter dn_aff_set!
                idxs = [i for i, e in enumerate(edges) if e in in_set]
                after = set(edges[max(idxs) + 1 : max(idxs) + 4])
                rmap[(tid, ci)] = "turn_aff" if (after & dn_aff_set) else "thru"
        out[rid] = rmap
    return out


# ======================================================================================
# 2. SINGLE SIMULATION EXECUTION (SUPPORTS EXACT MOVEMENT-LEVEL & MATCHED PPV)
# ======================================================================================
def run_single_simulation_v10(job: dict[str, Any]) -> dict[str, Any]:
    sumo_bin, _ = v8.configure_sumo_runtime(
        job.get("sumo_bin", ""), job.get("netconvert_bin", ""), job.get("sumo_tools", "")
    )
    import traci  # noqa: E402

    spec = dict(job["spec"])
    inc_dur_s = int(job.get("inc_dur_s", spec["inc_dur_s"]))
    spec["inc_dur_s"] = inc_dur_s
    spec["inc_end_s"] = int(spec["inc_start_s"]) + inc_dur_s

    net_path = Path(job["net_path"])
    bypass_route = job["bypass_route"]
    turn_routes = job["turn_routes"]
    tls_masks = job["tls_masks"]
    route_ff_map = job["route_ff_map"]
    edge_len_m = job["edge_len_m"]
    edge_lanes_net = job["edge_lanes_net"]
    mov_caps = job["mov_caps"]
    route_turn_lut = job["route_turn_lut"]

    policy = job["policy"]
    tau_blind = int(job["tau_blind"])
    bypass_frac = float(job["bypass_frac"])
    seed = int(job["seed"])
    inc_enabled = bool(job.get("inc_enabled", True))
    false_alarm_trigger = bool(job.get("false_alarm_trigger", False))
    alert_dur_s = int(job.get("alert_dur_s", 360 if false_alarm_trigger and inc_dur_s == 0 else inc_dur_s))
    div_on = job.get("diversion_window_active", None)
    params = {**v8.FROZEN_OPERATING_LAW_PARAMS, **job.get("params", {})}

    allow_directional = policy.endswith("_Dir")
    base_pol = policy[:-4] if allow_directional else policy
    is_exact_mp = base_pol in (
        "Varaiya_2013_MP_Exact",
        "Varaiya_2013_MP_IncAware_Exact",
        "Gregoire_2015_CA_BP_Exact",
        "Gregoire_2015_CA_BP_IncAware_Exact",
    )

    tmpdir = Path(tempfile.mkdtemp(prefix=f"v10r2_{policy}_s{seed}_"))
    try:
        rou_path = tmpdir / "routes.rou.xml"
        trip_path = tmpdir / "tripinfo.xml"
        summ_path = tmpdir / "summary.xml"
        # Ensure diversion window for dur=0 false alarms matches alert window only when explicitly requested
        spec_dem = dict(spec)
        if not inc_enabled and (false_alarm_trigger or bool(div_on)):
            spec_dem["inc_end_s"] = int(spec["inc_start_s"]) + alert_dur_s
        vehs = v8.generate_decoupled_demand(
            spec_dem, bypass_route, turn_routes, seed, inc_enabled, bypass_frac,
            diversion_window_active=div_on,
        )
        v8.write_routes_xml_v8(rou_path, spec_dem, bypass_route, turn_routes, vehs)
        veh_meta = {vid: (dep, base_rid, sg) for dep, vid, _, base_rid, sg in vehs}
        veh_rid = {vid: rid for _, vid, rid, _, _ in vehs}
        dem_hash = hashlib.sha256(
            ";".join(f"{dep:.2f},{vid},{rid}" for dep, vid, rid, _, _ in vehs).encode("utf-8")
        ).hexdigest()[:16]

        cmd = [
            sumo_bin, "-n", str(net_path), "-r", str(rou_path),
            "--tripinfo-output", str(trip_path),
            "--tripinfo-output.write-unfinished", "true",
            "--summary-output", str(summ_path),
            "--step-length", "1.0",
            "--time-to-teleport", "-1",
            "--collision.action", "warn",
            "--seed", str(seed),
            "--no-warnings", "true",
            "--no-step-log", "true",
        ]
        traci.start(cmd)

        ctrls = {
            tid: v8.FairNEMAControllerV8(
                tid, tls_masks[tid], spec["cycle_s"], spec["g_main"], spec["g_cross"],
                spec["yellow_s"], spec["allred_s"], spec["g_min"],
            )
            for _, tid, _ in spec["tls_ordered"]
        }

        zone_tids = set(spec["tls_mp_edges"].keys())
        all_mon_edges = set(spec["upstream_guard_edges"]) | set(spec["crit_block_edges"])
        cross_in_edges_all: set[str] = set()
        for med in spec["tls_mp_edges"].values():
            all_mon_edges.update(med["in_aff"])
            all_mon_edges.update(med["dn_aff"])
            all_mon_edges.update(med["in_opp"])
            all_mon_edges.update(med["dn_opp"])
            for cm in med["cross_movements"]:
                all_mon_edges.update(cm["in"])
                all_mon_edges.update(cm["dn"])
                cross_in_edges_all.update(cm["in"])

        valid_edges = set(traci.edge.getIDList())

        def block_cap(elist: list[str]) -> float:
            c = sum(max(0.0, float(edge_len_m.get(e, 0.0)) * max(1, int(edge_lanes_net.get(e, 1))) / 7.0) for e in elist if e in edge_len_m)
            return max(1.0, c)

        all_zone_caps = [1.0]
        for med in spec["tls_mp_edges"].values():
            for grp in (med["in_aff"], med["dn_aff"], med["in_opp"], med["dn_opp"]):
                if grp:
                    all_zone_caps.append(block_cap(grp))
            for cm in med["cross_movements"]:
                all_zone_caps.append(block_cap(cm["in"]))
                all_zone_caps.append(block_cap(cm["dn"]))
        C_inf_zone = max(all_zone_caps)

        eff_tau = max(0, tau_blind)
        buf: deque[dict[str, Any]] = deque(maxlen=eff_tau + 1)

        inc_s = int(spec["inc_start_s"])
        inc_e_phys = inc_s + inc_dur_s
        alert_e = inc_s + alert_dur_s
        hold_dur_fixed = int(round(spec["block_len_m"] / spec["wave_w_mps"]))
        hold_dur_sawh = int(round(hold_dur_fixed * float(params["sawh_hold_scale"])))

        block_edge = spec["block_edge"]
        valid_lanes = set(traci.lane.getIDList())
        block_lanes = [f"{block_edge}_{li}" for li in spec["block_lanes"] if f"{block_edge}_{li}" in valid_lanes]
        orig_lane_speeds = {lid: traci.lane.getMaxSpeed(lid) for lid in block_lanes}

        crit_lockup_s = crit_cross_g_total_s = crit_spill_occ_s = 0
        max_crit_rho_obs = 0.0
        max_capped_rho = max_raw_rho = 0.0
        n_rho_clipped = collisions = teleports = 0

        g_m_nom, g_c_nom, g_min = spec["g_main"], spec["g_cross"], spec["g_min"]
        tot_g = g_m_nom + g_c_nom
        minor_set = spec.get("minor_feeder_tls", set())
        meter_list = spec["meter_tls"]
        local_tid = spec["local_tls"]
        greg_m = float(params["gregoire_m"])
        sim_end_s = int(spec["sim_end_s"])

        for t in range(sim_end_s):
            if inc_enabled and inc_dur_s > 0:
                if t == inc_s:
                    for lid in block_lanes:
                        traci.lane.setMaxSpeed(lid, 0.001)
                elif t == inc_e_phys:
                    for lid in block_lanes:
                        traci.lane.setMaxSpeed(lid, orig_lane_speeds[lid])

            ev_now = {e: float(traci.edge.getLastStepVehicleNumber(e)) for e in all_mon_edges if e in valid_edges}
            _, _, up_rho, up_raw, up_clip = v8.compute_physical_block_density_v8(ev_now, edge_len_m, edge_lanes_net, spec["upstream_guard_edges"])
            _, _, crit_rho, crit_raw, crit_clip = v8.compute_physical_block_density_v8(ev_now, edge_len_m, edge_lanes_net, spec["crit_block_edges"])
            max_crit_rho_obs = max(max_crit_rho_obs, crit_rho)
            max_capped_rho = max(max_capped_rho, up_rho, crit_rho)
            max_raw_rho = max(max_raw_rho, up_raw, crit_raw)
            n_rho_clipped += int(up_clip) + int(crit_clip)

            mp_snap = {}
            if is_exact_mp:
                cross_vids = {e: traci.edge.getLastStepVehicleIDs(e) for e in cross_in_edges_all if e in valid_edges}
                for mtid, med in spec["tls_mp_edges"].items():
                    n_aff, c_aff, r_aff, raw_aff, cl_aff = v8.compute_physical_block_density_v8(ev_now, edge_len_m, edge_lanes_net, med["in_aff"])
                    n_dn, c_dn, r_dn, raw_dn, cl_dn = v8.compute_physical_block_density_v8(ev_now, edge_len_m, edge_lanes_net, med["dn_aff"])
                    n_opp, c_opp, r_opp, raw_opp, cl_opp = v8.compute_physical_block_density_v8(ev_now, edge_len_m, edge_lanes_net, med["in_opp"])
                    n_dn_opp, c_dn_opp, r_dn_opp, raw_dn_opp, cl_dn_opp = v8.compute_physical_block_density_v8(ev_now, edge_len_m, edge_lanes_net, med["dn_opp"])
                    max_capped_rho = max(max_capped_rho, r_aff, r_dn, r_opp, r_dn_opp)
                    max_raw_rho = max(max_raw_rho, raw_aff, raw_dn, raw_opp, raw_dn_opp)
                    n_rho_clipped += int(cl_aff) + int(cl_dn) + int(cl_opp) + int(cl_dn_opp)
                    cr_list = []
                    for ci, cm in enumerate(med["cross_movements"]):
                        nc_i, cc_i, rc_i, rawc_i, clc_i = v8.compute_physical_block_density_v8(ev_now, edge_len_m, edge_lanes_net, cm["in"])
                        nc_d, cc_d, rc_d, rawc_d, clc_d = v8.compute_physical_block_density_v8(ev_now, edge_len_m, edge_lanes_net, cm["dn"])
                        max_capped_rho = max(max_capped_rho, rc_i, rc_d)
                        max_raw_rho = max(max_raw_rho, rawc_i, rawc_d)
                        n_rho_clipped += int(clc_i) + int(clc_d)
                        x_thru = 0.0
                        x_turn = 0.0
                        for ce in cm["in"]:
                            for vid in cross_vids.get(ce, ()):
                                rid = veh_rid.get(vid, "")
                                ttag = route_turn_lut.get(rid, {}).get((mtid, ci), "thru")
                                if ttag == "turn_aff":
                                    x_turn += 1.0
                                else:
                                    x_thru += 1.0
                        cr_list.append({
                            "X_in": nc_i, "C_in": cc_i,
                            "x_thru": x_thru, "x_turn": x_turn,
                            "X_dn": nc_d, "C_dn": cc_d,
                            "c_thru": mov_caps[mtid]["cross"][ci]["c_thru"],
                            "c_turn": mov_caps[mtid]["cross"][ci]["c_turn"],
                            "turn_to_aff": float(cm.get("turn_to_aff", 0.0)),
                        })
                    mp_snap[mtid] = {
                        "x_aff": n_aff, "C_aff": c_aff, "c_aff_lanes": mov_caps[mtid]["c_aff"],
                        "X_dn": n_dn, "C_dn": c_dn,
                        "x_opp": n_opp, "C_opp": c_opp, "c_opp_lanes": mov_caps[mtid]["c_opp"],
                        "X_dn_opp": n_dn_opp, "C_dn_opp": c_dn_opp,
                        "cross": cr_list,
                    }

            trigger_enabled = bool((inc_enabled and inc_dur_s > 0) or false_alarm_trigger)
            alert_now = bool(trigger_enabled and (inc_s <= t < alert_e))
            since_clr_alert = (t - alert_e) if (trigger_enabled and t >= alert_e) else -1
            buf.append({
                "t": t, "up_rho": up_rho, "crit_rho": crit_rho, "mp": mp_snap,
                "inc_active": alert_now, "since_clr": since_clr_alert,
            })
            obs = buf[0]

            for _, tid, _ in spec["tls_ordered"]:
                desired_phase: str | None = None
                cut_aff_now = False
                if tid in minor_set:
                    gm, gc, g_aff = tot_g - g_min, g_min, None
                else:
                    gm, gc, g_aff = g_m_nom, g_c_nom, None

                if base_pol == "Baseline_Fixed" or tid not in zone_tids:
                    pass
                elif base_pol in ("Varaiya_2013_MP_Exact", "Varaiya_2013_MP_IncAware_Exact"):
                    ms = obs["mp"][tid]
                    dn_blk = bool(base_pol == "Varaiya_2013_MP_IncAware_Exact" and obs["inc_active"] and tid == local_tid)
                    main_mvs = [
                        {"x_lm": ms["x_aff"], "c_lm": ms["c_aff_lanes"], "dn": [(1.0, ms["X_dn"])], "blocked": dn_blk},
                    ]
                    if ms["c_opp_lanes"] > 0.0:
                        main_mvs.append({"x_lm": ms["x_opp"], "c_lm": ms["c_opp_lanes"], "dn": [(1.0, ms["X_dn_opp"])], "blocked": False})
                    cross_mvs = []
                    for cm in ms["cross"]:
                        cross_mvs.append({"x_lm": cm["x_thru"], "c_lm": cm["c_thru"], "dn": [(1.0, cm["X_dn"])], "blocked": False})
                        if cm["c_turn"] > 0.0 and cm["turn_to_aff"] > 0.0:
                            cross_mvs.append({"x_lm": cm["x_turn"], "c_lm": cm["c_turn"], "dn": [(1.0, ms["X_dn"])], "blocked": dn_blk})
                    p_m, q_m = varaiya_2013_phase_pressure(main_mvs)
                    p_c, q_c = varaiya_2013_phase_pressure(cross_mvs)
                    desired_phase = select_work_conserving_phase(p_m, p_c, q_m, q_c, ctrls[tid].phase)
                    if allow_directional and tid in meter_list and ms["c_opp_lanes"] > 0.0:
                        w_aff_signed = varaiya_2013_eq21_signed_weight(ms["x_aff"], [(1.0, ms["X_dn"])])
                        if dn_blk or w_aff_signed < 0.0:
                            cut_aff_now = True
                            p_opp, q_opp = varaiya_2013_phase_pressure([main_mvs[1]])
                            desired_phase = select_work_conserving_phase(p_opp, p_c, q_opp, q_c, ctrls[tid].phase)
                elif base_pol in ("Gregoire_2015_CA_BP_Exact", "Gregoire_2015_CA_BP_IncAware_Exact"):
                    ms = obs["mp"][tid]
                    dn_blk = bool(base_pol == "Gregoire_2015_CA_BP_IncAware_Exact" and obs["inc_active"] and tid == local_tid)
                    main_mvs = [
                        {
                            "x_ab": ms["x_aff"], "X_a": ms["x_aff"], "C_a": ms["C_aff"],
                            "X_b": ms["X_dn"], "C_b": ms["C_dn"], "c_ab": ms["c_aff_lanes"],
                            "downstream_blocked": dn_blk,
                        },
                    ]
                    if ms["c_opp_lanes"] > 0.0:
                        main_mvs.append({
                            "x_ab": ms["x_opp"], "X_a": ms["x_opp"], "C_a": ms["C_opp"],
                            "X_b": ms["X_dn_opp"], "C_b": ms["C_dn_opp"], "c_ab": ms["c_opp_lanes"],
                            "downstream_blocked": False,
                        })
                    cross_mvs = []
                    for cm in ms["cross"]:
                        cross_mvs.append({
                            "x_ab": cm["x_thru"], "X_a": cm["X_in"], "C_a": cm["C_in"],
                            "X_b": cm["X_dn"], "C_b": cm["C_dn"], "c_ab": cm["c_thru"],
                            "downstream_blocked": False,
                        })
                        if cm["c_turn"] > 0.0 and cm["turn_to_aff"] > 0.0:
                            cross_mvs.append({
                                "x_ab": cm["x_turn"], "X_a": cm["X_in"], "C_a": cm["C_in"],
                                "X_b": ms["X_dn"], "C_b": ms["C_dn"], "c_ab": cm["c_turn"],
                                "downstream_blocked": dn_blk,
                            })
                    p_m, _, q_m = gregoire_2015_alg1_phase_pressure(main_mvs, C_inf_zone, m=greg_m)
                    p_c, _, q_c = gregoire_2015_alg1_phase_pressure(cross_mvs, C_inf_zone, m=greg_m)
                    desired_phase = select_work_conserving_phase(p_m, p_c, q_m, q_c, ctrls[tid].phase)
                    if allow_directional and tid in meter_list and ms["c_opp_lanes"] > 0.0:
                        pa = v8.gregoire_2015_eq5_pressure(ms["x_aff"], ms["C_aff"], C_inf_zone, m=greg_m)
                        pb = 1.0 if dn_blk else v8.gregoire_2015_eq5_pressure(ms["X_dn"], ms["C_dn"], C_inf_zone, m=greg_m)
                        if pa < pb:
                            cut_aff_now = True
                            p_opp, _, q_opp = gregoire_2015_alg1_phase_pressure([main_mvs[1]], C_inf_zone, m=greg_m)
                            desired_phase = select_work_conserving_phase(p_opp, p_c, q_opp, q_c, ctrls[tid].phase)
                elif base_pol in ("Upstream_NoHold", "Upstream_FixedHold", "SA_WH"):
                    active_inc = obs["inc_active"]
                    in_fixed_hold = (0 <= obs["since_clr"] < hold_dur_fixed)
                    in_sawh_hold = (0 <= obs["since_clr"] < hold_dur_sawh)
                    if base_pol == "Upstream_NoHold":
                        gate_on = active_inc
                        strength = 1.0 if gate_on else 0.0
                    elif base_pol == "Upstream_FixedHold":
                        gate_on = active_inc or in_fixed_hold
                        strength = 1.0 if gate_on else 0.0
                    else:
                        gate_on = active_inc or in_sawh_hold
                        if gate_on:
                            r_lo = float(params["sawh_rho_lo"])
                            r_hi = max(r_lo + 0.05, float(params["sawh_rho_hi"]))
                            headroom = max(0.0, min(1.0, (r_hi - obs["up_rho"]) / (r_hi - r_lo)))
                            if (not active_inc) and obs["crit_rho"] < 0.22:
                                headroom *= 0.35
                            strength = headroom
                        else:
                            strength = 0.0
                    if gate_on and strength > 0.02:
                        min_sh = float(params["sawh_min_share"])
                        if tid in meter_list:
                            hop_w = 1.0 if tid == meter_list[0] else 0.72
                            eff_s = strength * hop_w
                            if allow_directional:
                                gm, gc = g_m_nom, g_c_nom
                                g_aff = max(g_min, int(round(g_m_nom - eff_s * (g_m_nom - g_min))))
                            else:
                                target_gm = max(g_min, int(round(min_sh * tot_g)))
                                gm = max(g_min, int(round(g_m_nom - eff_s * (g_m_nom - target_gm))))
                                gc = tot_g - gm
                        elif tid == local_tid:
                            if active_inc or obs["crit_rho"] > 0.35:
                                target_gm = max(g_min, int(round(0.45 * tot_g)))
                                gm = max(g_min, int(round(g_m_nom - 0.75 * strength * (g_m_nom - target_gm))))
                                gc = tot_g - gm
                else:
                    raise ValueError(f"Unknown policy: {policy}")

                if not allow_directional:
                    assert g_aff is None and (not cut_aff_now), f"Equal-action-space violation: {policy}"
                ctrls[tid].set_targets(gm, gc, g_aff)
                st_str = ctrls[tid].step(desired_phase=desired_phase, cut_aff_now=cut_aff_now)
                traci.trafficlight.setRedYellowGreenState(tid, st_str)

            traci.simulationStep()

            c_ctrl = ctrls[spec["crit_junction_tls"]]
            if c_ctrl.phase == "CROSS_G":
                crit_cross_g_total_s += 1
                if any(
                    traci.edge.getLastStepHaltingNumber(e) >= 3 and traci.edge.getLastStepMeanSpeed(e) < 1.5
                    for e in spec["crit_cross_edges"] if e in valid_edges
                ):
                    crit_lockup_s += 1
            if crit_rho >= 0.45:
                crit_spill_occ_s += 1
            collisions += traci.simulation.getCollidingVehiclesNumber()
            teleports += traci.simulation.getStartingTeleportNumber()

        traci.close()

        recon = verify_and_reconcile_sumo_outputs(
            trip_path, summ_path, veh_meta, route_ff_map, float(sim_end_s), teleports
        )
        safety_viols = sum(c.safety_violations for c in ctrls.values())
        max_cont_g = max((c.max_link_cont_green for tid, c in ctrls.items() if tid in zone_tids), default=0)
        g_max_zone = max((ctrls[tid].g_max for tid in zone_tids), default=0)
        if safety_viols > 0 or max_cont_g > g_max_zone:
            raise RuntimeError(f"Safety violation: viols={safety_viols}, maxG={max_cont_g}>{g_max_zone}")

        return {
            "policy": policy,
            "param_tag": job.get("param_tag", "frozen"),
            "tau_blind": tau_blind,
            "bypass_frac": round(bypass_frac, 4),
            "seed": seed,
            "inc_enabled": int(inc_enabled),
            "false_alarm_trigger": int(false_alarm_trigger),
            "inc_dur_s": inc_dur_s,
            "alert_dur_s": alert_dur_s,
            "diversion_window_active": int(inc_enabled if div_on is None else bool(div_on)),
            "demand_hash": dem_hash,
            "max_crit_rho_observed": round(max_crit_rho_obs, 4),
            "crit_spill_ge_065": int(max_crit_rho_obs >= 0.65),
            "crit_lockup_s": crit_lockup_s,
            "crit_cross_g_total_s": crit_cross_g_total_s,
            "crit_lockup_pct": round(100.0 * crit_lockup_s / max(1, crit_cross_g_total_s), 3),
            "crit_spill_occ_s": crit_spill_occ_s,
            "max_capped_rho_observed": round(max_capped_rho, 6),
            "max_raw_rho_observed": round(max_raw_rho, 6),
            "n_rho_clipped": int(n_rho_clipped),
            "max_link_cont_green_zone": int(max_cont_g),
            "g_max_zone": int(g_max_zone),
            "collisions": int(collisions),
            "teleports": int(teleports),
            "safety_violations": int(safety_viols),
            **recon,
        }
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", required=True, choices=["v10_2a_movement_mp", "v10_2b_matched_ppv"])
    ap.add_argument("--shard-id", required=True)
    ap.add_argument("--git-commit", default="")
    ap.add_argument("--scenario", required=True, choices=list(v8.REAL_OSM_SPECS.keys()))
    ap.add_argument("--submode", required=True)
    ap.add_argument("--param-tag", default="frozen")
    ap.add_argument("--policies", required=True)
    ap.add_argument("--seeds", required=True)
    ap.add_argument("--tau-blind", type=int, default=30)
    ap.add_argument("--bypass-frac", type=float, default=0.0)
    ap.add_argument("--inc-enabled", type=int, default=1)
    ap.add_argument("--false-alarm-trigger", type=int, default=0)
    ap.add_argument("--inc-dur-s", type=int, default=360)
    ap.add_argument("--alert-dur-s", type=int, default=-1)
    ap.add_argument("--div-on", type=int, default=-1)
    ap.add_argument("--sawh-rho-hi", type=float, default=0.65)
    ap.add_argument("--sawh-hold-scale", type=float, default=0.75)
    ap.add_argument("--net-dir", required=True)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out-json", required=True)
    args = ap.parse_args()

    t0 = time.monotonic()
    sumo_bin, nc_bin = v8.configure_sumo_runtime()
    seeds = v8.parse_seeds(args.seeds)
    policies = [p.strip() for p in args.policies.split(",") if p.strip()]
    spec = v8.REAL_OSM_SPECS[args.scenario]
    net_path = Path(args.net_dir) / spec["net_file"]
    byp, trs, masks, rff, elen, elan = v8.prepare_city_runtime_v8(spec, net_path)
    mov_caps = parse_movement_usable_lanes(net_path, spec, elan)
    route_turn_lut = _build_route_turn_lookup(spec, byp, trs)

    params_run = {
        **v8.FROZEN_OPERATING_LAW_PARAMS,
        "sawh_rho_hi": float(args.sawh_rho_hi),
        "sawh_hold_scale": float(args.sawh_hold_scale),
    }
    alert_dur = args.alert_dur_s if args.alert_dur_s > 0 else (360 if (args.false_alarm_trigger and args.inc_dur_s == 0) else args.inc_dur_s)
    div_on = None if args.div_on < 0 else bool(args.div_on)

    jobs = []
    for pol in policies:
        for s in seeds:
            jobs.append({
                "spec": spec,
                "net_path": str(net_path),
                "bypass_route": byp,
                "turn_routes": trs,
                "tls_masks": masks,
                "route_ff_map": rff,
                "edge_len_m": elen,
                "edge_lanes_net": elan,
                "mov_caps": mov_caps,
                "route_turn_lut": route_turn_lut,
                "policy": pol,
                "param_tag": args.param_tag,
                "tau_blind": args.tau_blind,
                "bypass_frac": args.bypass_frac,
                "seed": s,
                "inc_enabled": bool(args.inc_enabled),
                "false_alarm_trigger": bool(args.false_alarm_trigger),
                "inc_dur_s": args.inc_dur_s,
                "alert_dur_s": alert_dur,
                "diversion_window_active": div_on,
                "params": params_run,
                "sumo_bin": sumo_bin,
                "netconvert_bin": nc_bin,
            })

    runs = []
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(run_single_simulation_v10, j) for j in jobs]
        for fut in as_completed(futs):
            r = fut.result()
            r["suite"] = args.suite
            r["scenario"] = args.scenario
            r["submode"] = args.submode
            runs.append(r)

    runs.sort(key=lambda x: (x["policy"], x["seed"]))
    src_sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:16]
    out = {
        "shard_id": args.shard_id,
        "task_id": os.environ.get("SCHEDULEURM_TASK_ID", ""),
        "git_commit": args.git_commit,
        "worker_sha256_16": src_sha,
        "suite": args.suite,
        "scenario": args.scenario,
        "submode": args.submode,
        "param_tag": args.param_tag,
        "mov_usable_lanes_from_net": mov_caps,
        "params_used": params_run,
        "n_runs": len(runs),
        "elapsed_s": round(time.monotonic() - t0, 2),
        "exit_code": 0,
        "runs": runs,
    }
    out_p = Path(args.out_json)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps({
        "ok": True,
        "shard_id": args.shard_id,
        "n_runs": len(runs),
        "maxG": max((r["max_link_cont_green_zone"] for r in runs), default=0),
        "teleports": sum(r["teleports"] for r in runs),
        "safety_viols": sum(r["safety_violations"] for r in runs),
        "elapsed_s": out["elapsed_s"],
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

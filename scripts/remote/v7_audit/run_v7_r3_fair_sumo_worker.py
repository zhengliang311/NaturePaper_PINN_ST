#!/usr/bin/env python3
"""v7.0 Stage V7-3: Strictly Fair, Textbook-Standard Microscopic SUMO Engine with:
  1. Length-weighted physical-block density `rho_block(E) in [0, 1]` (100% immune to Paris 0.20 m edge 668237354!).
  2. Exact Lean-4-verified normalized bounded capacity-aware pressure:
         psi_tilde(rho; beta) = ((1 - beta) * rho) / (1 - beta * rho) in [0, 1],  beta in [0, 1)
     eliminating the v6 `1.1 - r` singularity mathematically.
  3. Faithful textbook phase-weight `argmax` NEMA controllers sharing identical 3-signal control zone,
     identical legal phase set `{MAIN_G, CROSS_G}`, identical `(g_min, g_max, yellow_s, allred_s)`,
     and identical `eff_tau`-second delayed telemetry ring buffer:
       - `Baseline_Fixed`: coordinated fixed timing
       - `Local_Retiming`: local incident-site split shift
       - `Varaiya_MP_Std`: faithful Varaiya (2013) queue-difference phase-weight `argmax`
       - `Varaiya_MP_IncAware`: Varaiya (2013) `argmax` with same delayed incident flag on blocked link
       - `Gregoire_CA_BP_Std`: faithful Gregoire et al. (2015) normalized `[0,1]` capacity-aware
         backpressure phase-weight `argmax` with same delayed incident flag
       - `Upstream_NoHold`: upstream metering strictly during active blockage
       - `Upstream_FixedHold`: upstream metering + rigid analytical clearing-wave hold `L/w`
       - `SA_WH`: Storage-Aware Wave-Hold gated by physical-block upstream density `rho_up in [0, 1]`
       - Directional equal-action-space appendix on SLC: `Gregoire_CA_BP_Dir` vs `SA_WH_Dir`.
  4. Decoupled `demand_rng(seed)` vs `route_rng(seed)` ensuring BIT-FOR-BIT IDENTICAL vehicle demand
     across all policies AND across `B0 / B1 (20%) / B2 (40%)` diversion regimes!
  5. Exact Common-OD Finite-Horizon Excess Travel Time (PRIMARY metric, unaffected by SUMO's `0.001 m/s`
     incident speed clamp and charging exact extra free-flow travel time of bypass trips!) alongside
     legacy `timeLoss + departDelay + unentered` as secondary diagnostic.
  6. Zero-confound pure-storage causal isolation:
       - Suite A1: Fixed-geometry, fixed-offset Real-OSM SLC duration/storage-ratio sweep (`Delta in {180, 300, 420, 540} s`).
       - Suite A2: Controlled 6-signal corridor 2-factor decomposition:
           (i) fixed `L=350 m` & fixed offsets comparing `n_up_lanes in {2, 3}` (pure upstream storage lanes),
           (ii) `L_up in {150, 250, 350, 450} m` comparing `fixed_offsets` vs `matched_offsets`.
  7. Per-run logged executed phase durations, switch counts, min-green compliance, and `max_rho_observed <= 1.0`.
"""

from __future__ import annotations

import argparse
from collections import deque
from concurrent.futures import ProcessPoolExecutor, as_completed
import heapq
import json
import math
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any
import xml.etree.ElementTree as ET

import numpy as np


# ======================================================================================
# PURE MATHEMATICAL FUNCTIONS (UNIT-TESTED & SYNCHRONIZED WITH LEAN 4 + SI VERBATIM!)
# ======================================================================================
def compute_physical_block_density(
    edge_veh: dict[str, float],
    edge_len_m: dict[str, float],
    edge_lanes: dict[str, int],
    edge_list: list[str],
    jam_spacing_m: float = 7.0,
) -> tuple[float, float, float]:
    """Length-weighted physical-block density in [0, 1], strictly invariant to short OSM fragments.

    Returns `(n_veh_total, cap_veh_total, rho_block in [0, 1])`.
    """
    n_veh = 0.0
    cap_veh = 0.0
    for e in edge_list:
        if e in edge_len_m:
            n_veh += max(0.0, float(edge_veh.get(e, 0.0)))
            cap_veh += max(0.0, float(edge_len_m[e]) * max(1, int(edge_lanes.get(e, 1))) / jam_spacing_m)
    if cap_veh <= 0.0:
        return 0.0, 1.0, 0.0
    cap_eff = max(1.0, cap_veh)
    rho = min(1.0, max(0.0, n_veh / cap_eff))
    return n_veh, cap_eff, rho


def gregoire_normalized_psi(rho: float, beta: float = 0.75) -> float:
    """Normalized bounded convex capacity-aware pressure function (Lean 4 Theorem 4c):
         psi_tilde(rho; beta) = ((1 - beta) * rho) / (1 - beta * rho)  in [0, 1].
    Strictly defined and monotone for all rho in [0, 1] and beta in [0, 1).
    """
    r = min(1.0, max(0.0, float(rho)))
    b = min(0.95, max(0.0, float(beta)))
    return ((1.0 - b) * r) / (1.0 - b * r)


def select_argmax_phase(
    p_main: float,
    p_cross: float,
    current_phase: str,
    tie_eps: float = 1e-6,
) -> str:
    """Faithful textbook phase-weight argmax over legal phases `{MAIN_G, CROSS_G}`."""
    if current_phase == "MAIN_G":
        return "CROSS_G" if (p_cross > p_main + tie_eps) else "MAIN_G"
    return "MAIN_G" if (p_main > p_cross + tie_eps) else "CROSS_G"


def compute_common_od_excess_time(
    depart_s: float,
    arrival_s: float | None,
    sim_end_s: float,
    base_od_ff_s: float,
) -> tuple[float, float]:
    """Exact common-OD finite-horizon system occupancy time & excess travel time (Lean 4 Theorem 4d).

    Returns `(occ_time_s, excess_time_s)`, strictly independent of SUMO's lane speed clamps and
    automatically charging extra free-flow travel time of bypass-diverted vehicles relative to base OD!
    """
    t_out = arrival_s if (arrival_s is not None and arrival_s >= 0.0) else sim_end_s
    occ_time = max(0.0, float(t_out) - float(depart_s))
    ref_ff = min(max(0.0, float(base_od_ff_s)), max(0.0, float(sim_end_s) - float(depart_s)))
    excess = max(0.0, occ_time - ref_ff)
    return occ_time, excess


def configure_sumo_runtime(
    sumo_bin_arg: str = "",
    netconvert_arg: str = "",
    sumo_tools_arg: str = "",
) -> tuple[str, str]:
    tool_candidates = [
        sumo_tools_arg,
        "/home/zhengliang01/scheduleurm_work/sumo-1.25.0/site-packages/sumo/tools",
        "/home/zhengliang01/scheduleurm_work/python_pkgs/eclipse_sumo_1_25/sumo/tools",
        "/usr/share/sumo/tools",
        r"D:\Sumo\tools",
    ]
    bin_candidates = [
        sumo_bin_arg,
        "/home/zhengliang01/scheduleurm_work/sumo-1.25.0/site-packages/sumo/bin/sumo",
        "/home/zhengliang01/scheduleurm_work/python_pkgs/eclipse_sumo_1_25/sumo/bin/sumo",
        "/usr/bin/sumo",
        r"D:\Sumo\bin\sumo.exe",
        shutil.which("sumo") or "",
    ]
    nc_candidates = [
        netconvert_arg,
        "/home/zhengliang01/scheduleurm_work/sumo-1.25.0/site-packages/sumo/bin/netconvert",
        "/home/zhengliang01/scheduleurm_work/python_pkgs/eclipse_sumo_1_25/sumo/bin/netconvert",
        "/usr/bin/netconvert",
        r"D:\Sumo\bin\netconvert.exe",
        shutil.which("netconvert") or "",
    ]
    for sp in (
        "/home/zhengliang01/scheduleurm_work/sumo-1.25.0/site-packages",
        "/home/zhengliang01/scheduleurm_work/python_pkgs/eclipse_sumo_1_25",
    ):
        if os.path.isdir(sp) and sp not in sys.path:
            sys.path.insert(0, sp)
    for tp in tool_candidates:
        if tp and os.path.isdir(tp) and tp not in sys.path:
            sys.path.insert(0, tp)
            parent = str(Path(tp).parent)
            if os.path.isdir(os.path.join(parent, "data")):
                os.environ.setdefault("SUMO_HOME", parent)

    sumo_bin = next((c for c in bin_candidates if c and os.path.isfile(c)), "sumo")
    nc_bin = next((c for c in nc_candidates if c and os.path.isfile(c)), "netconvert")
    if "SUMO_HOME" not in os.environ and os.path.isfile(sumo_bin):
        cand_home = str(Path(sumo_bin).parent.parent)
        if os.path.isdir(os.path.join(cand_home, "data")):
            os.environ["SUMO_HOME"] = cand_home
    return sumo_bin, nc_bin


# ======================================================================================
# VERIFIED REAL-OSM CORRIDOR SPECS (SLC SB-ALIGNED & PARIS BSG)
# ======================================================================================
REAL_OSM_SPECS: dict[str, dict] = {
    "slc_700e_sb_osm": {
        "label": "Salt Lake City (Real OSM 700 East SB-Aligned, UT-71)",
        "net_file": "slc_700e_central_real.net.xml",
        "main_street_sub": "700 east",
        "affected_dir": "sb",
        "cycle_s": 108,
        "g_main": 62,
        "g_cross": 36,
        "yellow_s": 3,
        "allred_s": 2,
        "g_min": 12,
        "sim_end_s": 2700,
        "inc_start_s": 600,
        "inc_dur_s": 360,
        "inc_end_s": 960,
        "block_edge": "1294636794",
        "block_lanes": [0, 1, 2],
        "block_len_m": 402.0,
        "wave_w_mps": 4.5,
        "t_cascade_s": 250.0,
        "main_aff_vph": 1396.5,
        "main_opp_vph": 862.3,
        "cross_vph_per_dir": 164.2,
        "turn_frac": 0.20,
        "main_aff_route": [
            "1127754132#0", "1419071032", "1419071033", "552467179#0", "143652160#0",
            "1173614700", "1173614699#0", "1024402668#0", "1024402664", "1024402667#0",
            "382414704#0", "382414704#2", "382414704#3", "1344384426", "1344384425#0",
            "1294636794", "1190592716", "1190592714#0", "1190592715#0",
            "1190592715#0-AddedOffRampEdge", "258797586#1", "258797586#1-AddedOffRampEdge",
            "258797586#2", "1139521645#0", "363676807#0",
        ],
        "main_opp_route": [
            "1277932272", "143647433#0", "143647433#2", "143647433#3", "1190592717",
            "727003034#0", "1190619814", "1190619813", "143647434#0", "143647434#2",
            "143647434#3", "1024402665#0", "1024402669#0", "1115168520", "1024402666#0",
            "552467155#0", "552467147", "382414712#0", "143652158#0",
        ],
        "bypass_forbid": ["1294636794", "382414704#0", "1024402668#0"],
        "tls_ordered": [
            ("S5_400S", "GS_cluster_1218569096_1218569186_1571999294_1571999298", 0),
            ("S4_500S", "GS_cluster_1571999274_83547463", 12),
            ("S3_600S", "GS_cluster_1571999247_83630614", 26),
            ("S2_800S", "GS_cluster_1571999242_83600875", 52),
            ("S1_900S", "GS_cluster_1571999229_441043067", 66),
            ("S0_1300S", "GS_cluster_1573548374_83569610", 14),
        ],
        "meter_tls": ["GS_cluster_1571999247_83630614", "GS_cluster_1571999274_83547463"],
        "local_tls": "GS_cluster_1571999242_83600875",
        "crit_junction_tls": "GS_cluster_1571999242_83600875",
        "crit_block_edges": ["382414704#0", "382414704#2", "382414704#3", "1344384426", "1344384425#0"],
        "upstream_guard_edges": ["143652160#0", "1173614700", "1173614699#0", "1024402668#0", "1024402664", "1024402667#0"],
        "tls_mp_edges": {
            "GS_cluster_1571999274_83547463": {
                "in_aff": ["143652160#0", "1173614700", "1173614699#0"],
                "dn_aff": ["1024402668#0", "1024402664", "1024402667#0"],
                "in_opp": ["1024402666#0"],
                "in_cr": ["-10128206#3", "-1442839477#2"],
            },
            "GS_cluster_1571999247_83630614": {
                "in_aff": ["1024402668#0", "1024402664", "1024402667#0"],
                "dn_aff": ["382414704#0", "382414704#2", "382414704#3", "1344384426", "1344384425#0"],
                "in_opp": ["1024402665#0"],
                "in_cr": ["-10141812#2", "1024402663"],
            },
            "GS_cluster_1571999242_83600875": {
                "in_aff": ["382414704#0", "382414704#2", "382414704#3", "1344384426", "1344384425#0"],
                "dn_aff": ["1294636794"],
                "in_opp": ["1190619813"],
                "in_cr": ["-1190619694", "1190619691#0"],
            },
        },
        "cross_routes": {
            "C_500S_W": ["-1024519077", "-10128206#3", "1442839477#0", "1089597437"],
            "C_500S_E": ["-1089597437", "-1442839477#2", "1303183285", "1024519075"],
            "C_600S_W": ["-1024397575", "-10141812#2", "-1092124633#2", "-1024402662"],
            "C_600S_E": ["148470124#0", "1024402663", "10141812#0", "1024397575"],
            "C_800S_W": ["-1190619695#2", "-1190619694", "-1190619691#2", "-1190619690"],
            "C_800S_E": ["1190619689", "1190619691#0", "1190619693#0", "1190619695#0"],
            "C_900S_W": ["1190759525#0", "1190759526#0", "-1445777469#2", "-204059871"],
            "C_900S_E": ["418190301", "1445777469#0", "-1190759526#2", "-370505821"],
        },
        "turn_origins": ["C_600S_W", "C_600S_E", "C_800S_W", "C_800S_E"],
        "crit_cross_prefixes": ("C_800S_",),
        "upstream_cross_prefixes": ("C_500S_", "C_600S_"),
        "downstream_cross_prefixes": ("C_900S_",),
        "crit_cross_edges": ["-1190619694", "1190619691#0"],
        "main_aff_approach_edges": {"552467179#0", "1173614699#0", "1024402667#0", "1344384425#0", "1190592714#0", "1139521645#0"},
        "main_opp_approach_edges": {"1277932272", "1190592717", "1190619813", "1024402665#0", "1024402666#0", "382414712#0"},
    },
    "paris_bsg_osm": {
        "label": "Paris (Real OSM Boulevard Saint-Germain)",
        "net_file": "paris_bsg_real.net.xml",
        "main_street_sub": "saint-germain",
        "affected_dir": "eb",
        "cycle_s": 80,
        "g_main": 50,
        "g_cross": 20,
        "yellow_s": 3,
        "allred_s": 2,
        "g_min": 12,
        "sim_end_s": 2700,
        "inc_start_s": 600,
        "inc_dur_s": 360,
        "inc_end_s": 960,
        "block_edge": "204056319#0",
        "block_lanes": [0, 1],
        "block_len_m": 225.0,
        "wave_w_mps": 3.5,
        "t_cascade_s": 130.0,
        "main_aff_vph": 869.8,
        "main_opp_vph": 0.0,
        "cross_vph_map": {
            "C_Odeon_N": 159.2, "C_Odeon_S": 159.2,
            "C_Danton": 159.2,
            "C_StMichel": 554.1,
            "C_StJacques": 400.4,
            "C_Monge": 219.7,
        },
        "turn_frac": 0.20,
        "main_aff_route": [
            "204056326#0", "34856561#0", "34856561#2", "204056329#0", "204056329#4",
            "668237354", "1188653754", "204056319#0", "123332686#0", "625387390",
            "625397236#0", "204056332#0", "1306546897", "1458763288",
        ],
        "main_opp_route": [],
        "bypass_forbid": ["204056319#0", "1188653754", "204056329#4"],
        "tls_ordered": [
            ("P1_Four", "24958030", 0),
            ("P2_Seine", "1756761496", 10),
            ("P3_Odeon", "cluster_2496113388_24983568_24983651_5904976363", 24),
            ("P4_Danton", "joinedS_25183389_367505", 36),
            ("P5_StMichel", "367506", 54),
            ("P6_StJacques", "GS_470132", 68),
            ("P7_Monge", "cluster_13386290429_13386290430_470137", 10),
        ],
        "minor_feeder_tls": {"24958030", "1756761496"},
        "meter_tls": ["joinedS_25183389_367505", "cluster_2496113388_24983568_24983651_5904976363"],
        "local_tls": "367506",
        "crit_junction_tls": "367506",
        # Physical composite blocks (668237354 is 0.20 m, aggregated by length-weighted density!)
        "crit_block_edges": ["204056329#4", "668237354"],
        "upstream_guard_edges": ["34856561#2", "204056329#0"],
        "tls_mp_edges": {
            "cluster_2496113388_24983568_24983651_5904976363": {
                "in_aff": ["34856561#0", "34856561#2"], "dn_aff": ["204056329#0"], "in_opp": [], "in_cr": ["-34676749", "19780809#0"],
            },
            "joinedS_25183389_367505": {
                "in_aff": ["204056329#0"], "dn_aff": ["204056329#4", "668237354"], "in_opp": [], "in_cr": ["22706102"],
            },
            "367506": {
                "in_aff": ["204056329#4", "668237354"], "dn_aff": ["1188653754", "204056319#0"], "in_opp": [], "in_cr": ["102440303#0"],
            },
        },
        "cross_routes": {
            "C_Odeon_N": ["-34676749", "-19780809#1"],
            "C_Odeon_S": ["19780809#0", "34676749"],
            "C_Danton": ["19780769", "22706102", "40432022#0", "204056329#4", "668237354", "1188653754", "204056319#0", "123332686#0", "625387390", "625397236#0", "204056332#0", "1306546897", "1458763288"],
            "C_StMichel": ["-639667209#2", "102440303#0", "66320306#0", "1279326374"],
            "C_StJacques": ["40067720#0", "698217134", "659754525", "589489442#0"],
            "C_Monge": ["34322419#0", "66098063#0", "4039439#0", "21886208"],
        },
        "turn_origins": ["C_StMichel", "C_Odeon_N", "C_Odeon_S"],
        "crit_cross_prefixes": ("C_StMichel",),
        "upstream_cross_prefixes": ("C_Odeon_", "C_Danton"),
        "downstream_cross_prefixes": ("C_StJacques", "C_Monge"),
        "crit_cross_edges": ["102440303#0"],
        "main_aff_approach_edges": {"204056326#0", "34856561#0", "34856561#2", "204056329#0", "668237354", "204056319#0", "625387390"},
        "main_opp_approach_edges": set(),
    },
}


# ======================================================================================
# SUITE A2: CONTROLLED 6-SIGNAL CORRIDOR BUILDER (2-FACTOR STORAGE vs OFFSET DECOMPOSITION!)
# ======================================================================================
def build_controlled_corridor_v7(
    L_up_m: int,
    n_up_lanes: int,
    offset_mode: str,  # "fixed" or "matched"
    work_dir: Path,
    netconvert_bin: str,
) -> tuple[dict, Path]:
    """Controlled 6-signal + bypass corridor isolating upstream storage vs offset coordination."""
    work_dir.mkdir(parents=True, exist_ok=True)
    tag = f"ctrl_L{L_up_m}_n{n_up_lanes}_{offset_mode}"
    blens = [float(L_up_m), float(L_up_m), float(L_up_m), 300.0, 300.0]
    xs = [0.0]
    for b in blens:
        xs.append(xs[-1] + b)
    entry_len, bypass_y, south_y, north_y = 450.0, 260.0, -240.0, 500.0

    nod = ["<nodes>"]
    nod.append(f'  <node id="W_main" x="{-entry_len:.1f}" y="0.0" type="priority"/>')
    nod.append(f'  <node id="E_main" x="{xs[-1] + entry_len:.1f}" y="0.0" type="priority"/>')
    nod.append(f'  <node id="W_byp" x="{-entry_len:.1f}" y="{bypass_y:.1f}" type="priority"/>')
    nod.append(f'  <node id="E_byp" x="{xs[-1] + entry_len:.1f}" y="{bypass_y:.1f}" type="priority"/>')
    for i, x in enumerate(xs):
        nod.append(f'  <node id="J{i}" x="{x:.1f}" y="0.0" type="traffic_light" tl="J{i}"/>')
        nod.append(f'  <node id="B{i}" x="{x:.1f}" y="{bypass_y:.1f}" type="priority"/>')
        nod.append(f'  <node id="S{i}" x="{x:.1f}" y="{south_y:.1f}" type="priority"/>')
        nod.append(f'  <node id="N{i}" x="{x:.1f}" y="{north_y:.1f}" type="priority"/>')
    nod.append("</nodes>")
    nod_p = work_dir / f"{tag}.nod.xml"
    nod_p.write_text("\n".join(nod), encoding="utf-8")

    edg = ["<edges>"]
    v, vb = 15.0, 12.5
    m_nodes = ["W_main"] + [f"J{i}" for i in range(6)] + ["E_main"]
    b_nodes = ["W_byp"] + [f"B{i}" for i in range(6)] + ["E_byp"]
    for i in range(7):
        # Upstream EB receiving blocks M_e1, M_e2, M_e3 carry n_up_lanes; critical M_e4 & incident M_e5 stay 2 lanes!
        nl_eb = n_up_lanes if i in (1, 2, 3) else 2
        edg.append(f'  <edge id="M_e{i}" name="MainCorridor" from="{m_nodes[i]}" to="{m_nodes[i+1]}" numLanes="{nl_eb}" speed="{v:.2f}" priority="4"/>')
        edg.append(f'  <edge id="M_w{i}" name="MainCorridor" from="{m_nodes[i+1]}" to="{m_nodes[i]}" numLanes="2" speed="{v:.2f}" priority="4"/>')
        edg.append(f'  <edge id="P_e{i}" name="Bypass" from="{b_nodes[i]}" to="{b_nodes[i+1]}" numLanes="2" speed="{vb:.2f}" priority="2"/>')
        edg.append(f'  <edge id="P_w{i}" name="Bypass" from="{b_nodes[i+1]}" to="{b_nodes[i]}" numLanes="2" speed="{vb:.2f}" priority="2"/>')
    for i in range(6):
        edg.append(f'  <edge id="C{i}_sb_top" name="Cross{i}" from="N{i}" to="B{i}" numLanes="2" speed="{vb:.2f}" priority="2"/>')
        edg.append(f'  <edge id="C{i}_sb_in" name="Cross{i}" from="B{i}" to="J{i}" numLanes="2" speed="{vb:.2f}" priority="2"/>')
        edg.append(f'  <edge id="C{i}_sb_out" name="Cross{i}" from="J{i}" to="S{i}" numLanes="2" speed="{vb:.2f}" priority="2"/>')
        edg.append(f'  <edge id="C{i}_nb_in" name="Cross{i}" from="S{i}" to="J{i}" numLanes="2" speed="{vb:.2f}" priority="2"/>')
        edg.append(f'  <edge id="C{i}_nb_mid" name="Cross{i}" from="J{i}" to="B{i}" numLanes="2" speed="{vb:.2f}" priority="2"/>')
        edg.append(f'  <edge id="C{i}_nb_top" name="Cross{i}" from="B{i}" to="N{i}" numLanes="2" speed="{vb:.2f}" priority="2"/>')
    edg.append("</edges>")
    edg_p = work_dir / f"{tag}.edg.xml"
    edg_p.write_text("\n".join(edg), encoding="utf-8")

    con = ["<connections>"]
    for i in range(6):
        eb_in, eb_out = f"M_e{i}", f"M_e{i+1}"
        nl_in = n_up_lanes if i in (1, 2, 3) else 2
        nl_out = n_up_lanes if (i + 1) in (1, 2, 3) else 2
        wb_in, wb_out = f"M_w{i+1}", f"M_w{i}"
        sb_in, sb_out = f"C{i}_sb_in", f"C{i}_sb_out"
        nb_in, nb_out = f"C{i}_nb_in", f"C{i}_nb_mid"
        for ln in range(min(nl_in, nl_out)):
            con.append(f'  <connection from="{eb_in}" to="{eb_out}" fromLane="{ln}" toLane="{ln}" keepClear="false"/>')
        if nl_in > nl_out:
            for ln in range(nl_out, nl_in):
                con.append(f'  <connection from="{eb_in}" to="{eb_out}" fromLane="{ln}" toLane="{nl_out - 1}" keepClear="false"/>')
        elif nl_out > nl_in:
            for ln in range(nl_in, nl_out):
                con.append(f'  <connection from="{eb_in}" to="{eb_out}" fromLane="{nl_in - 1}" toLane="{ln}" keepClear="false"/>')
        con.append(f'  <connection from="{eb_in}" to="{sb_out}" fromLane="0" toLane="0" keepClear="true"/>')
        con.append(f'  <connection from="{eb_in}" to="{nb_out}" fromLane="{nl_in - 1}" toLane="1" keepClear="true"/>')
        con.append(f'  <connection from="{wb_in}" to="{wb_out}" fromLane="0" toLane="0" keepClear="false"/>')
        con.append(f'  <connection from="{wb_in}" to="{wb_out}" fromLane="1" toLane="1" keepClear="false"/>')
        con.append(f'  <connection from="{wb_in}" to="{nb_out}" fromLane="0" toLane="0" keepClear="true"/>')
        con.append(f'  <connection from="{wb_in}" to="{sb_out}" fromLane="1" toLane="1" keepClear="true"/>')
        for ln in range(2):
            con.append(f'  <connection from="{sb_in}" to="{sb_out}" fromLane="{ln}" toLane="{ln}" keepClear="true"/>')
            con.append(f'  <connection from="{nb_in}" to="{nb_out}" fromLane="{ln}" toLane="{ln}" keepClear="true"/>')
        con.append(f'  <connection from="{sb_in}" to="{eb_out}" fromLane="1" toLane="{nl_out - 1}" keepClear="true"/>')
        con.append(f'  <connection from="{nb_in}" to="{eb_out}" fromLane="0" toLane="0" keepClear="true"/>')
    con.append("</connections>")
    con_p = work_dir / f"{tag}.con.xml"
    con_p.write_text("\n".join(con), encoding="utf-8")

    net_p = work_dir / f"{tag}.net.xml"
    if not net_p.exists():
        subprocess.run(
            [netconvert_bin, "--node-files", str(nod_p), "--edge-files", str(edg_p),
             "--connection-files", str(con_p), "--no-turnarounds", "true", "--output-file", str(net_p)],
            capture_output=True, text=True, check=True,
        )

    if offset_mode == "fixed":
        offs = [0, 27, 54, 81, 4, 27]  # Identical fixed offsets corresponding to L=350 m!
    else:
        offs = [0]
        for b in blens:
            offs.append(int(round(offs[-1] + b / 13.0)) % 100)

    cross_routes = {f"C{i}_SB": [f"C{i}_sb_top", f"C{i}_sb_in", f"C{i}_sb_out"] for i in range(6)}
    cross_routes.update({f"C{i}_NB": [f"C{i}_nb_in", f"C{i}_nb_mid", f"C{i}_nb_top"] for i in range(6)})

    spec = {
        "label": f"Controlled Corridor (L_up={L_up_m} m, n_up={n_up_lanes}, offsets={offset_mode})",
        "net_file": net_p.name,
        "main_street_sub": "maincorridor",
        "affected_dir": "eb",
        "cycle_s": 100,
        "g_main": 56,
        "g_cross": 34,
        "yellow_s": 3,
        "allred_s": 2,
        "g_min": 12,
        "sim_end_s": 2400,
        "inc_start_s": 400,
        "inc_dur_s": 360,
        "inc_end_s": 760,
        "block_edge": "M_e5",
        "block_lanes": [0, 1],
        "block_len_m": 300.0,
        "wave_w_mps": 4.5,
        "t_cascade_s": 200.0,
        "main_aff_vph": 1350.0,
        "main_opp_vph": 850.0,
        "cross_vph_per_dir": 160.0,
        "turn_frac": 0.12,
        "main_aff_route": [f"M_e{i}" for i in range(7)],
        "main_opp_route": [f"M_w{i}" for i in range(6, -1, -1)],
        "bypass_route_fixed": ["M_e0", "C0_nb_mid", "P_e1", "P_e2", "P_e3", "P_e4", "P_e5", "C5_sb_in", "M_e6"],
        "bypass_forbid": ["M_e5", "M_e4"],
        "tls_ordered": [(f"J{i}", f"J{i}", offs[i]) for i in range(6)],
        "meter_tls": ["J3", "J2"],
        "local_tls": "J4",
        "crit_junction_tls": "J4",
        "crit_block_edges": ["M_e4"],
        "upstream_guard_edges": ["M_e2", "M_e3"],
        "tls_mp_edges": {
            "J2": {"in_aff": ["M_e2"], "dn_aff": ["M_e3"], "in_opp": ["M_w3"], "in_cr": ["C2_sb_in", "C2_nb_in"]},
            "J3": {"in_aff": ["M_e3"], "dn_aff": ["M_e4"], "in_opp": ["M_w4"], "in_cr": ["C3_sb_in", "C3_nb_in"]},
            "J4": {"in_aff": ["M_e4"], "dn_aff": ["M_e5"], "in_opp": ["M_w5"], "in_cr": ["C4_sb_in", "C4_nb_in"]},
        },
        "cross_routes": cross_routes,
        "turn_origins": ["C3_SB", "C3_NB", "C4_SB", "C4_NB"],
        "crit_cross_prefixes": ("C4_",),
        "upstream_cross_prefixes": ("C2_", "C3_"),
        "downstream_cross_prefixes": ("C0_", "C1_", "C5_"),
        "crit_cross_edges": ["C4_sb_in", "C4_nb_in"],
        "main_aff_approach_edges": {f"M_e{i}" for i in range(6)},
        "main_opp_approach_edges": {f"M_w{i}" for i in range(1, 7)},
    }
    return spec, net_p


# ======================================================================================
# GRAPH ROUTING, FREE-FLOW OD TIMES, NEMA-SAFE CONTROLLER V7 & DECOUPLED RNG DEMAND
# ======================================================================================
def build_net_graph_with_ff(net_path: Path) -> tuple[dict[str, float], dict[str, float], dict[str, int], dict[str, list[str]]]:
    root = ET.parse(net_path).getroot()
    lens: dict[str, float] = {}
    spds: dict[str, float] = {}
    lanes: dict[str, int] = {}
    for e in root.findall("edge"):
        if e.attrib.get("function") == "internal":
            continue
        lns = e.findall("lane")
        if lns:
            eid = e.attrib["id"]
            lens[eid] = float(lns[0].attrib["length"])
            spds[eid] = max(1.0, float(lns[0].attrib.get("speed", "13.89")))
            lanes[eid] = len(lns)
    adj: dict[str, list[str]] = {}
    for c in root.findall("connection"):
        fe, te = c.attrib.get("from", ""), c.attrib.get("to", "")
        if fe in lens and te in lens:
            adj.setdefault(fe, []).append(te)
    return lens, spds, lanes, adj


def route_free_flow_time_s(edges: list[str], lens: dict[str, float], spds: dict[str, float]) -> float:
    return sum(lens.get(e, 0.0) / max(1.0, spds.get(e, 13.89)) for e in edges)


def shortest_path(lens: dict[str, float], adj: dict[str, list[str]], start_e: str, end_e: str, forbid: list[str] | None = None) -> list[str]:
    fset = set(forbid or [])
    if start_e not in lens or end_e not in lens:
        return []
    pq = [(lens[start_e], start_e, [start_e])]
    seen = set()
    while pq:
        cost, cur, path = heapq.heappop(pq)
        if cur == end_e:
            return path
        if cur in seen:
            continue
        seen.add(cur)
        for nx in adj.get(cur, ()):
            if nx in seen or nx in fset:
                continue
            heapq.heappush(pq, (cost + lens[nx], nx, path + [nx]))
    return []


def parse_tls_masks(net_path: Path, spec: dict) -> dict[str, dict]:
    root = ET.parse(net_path).getroot()
    edge_names = {e.attrib["id"]: e.attrib.get("name", "") for e in root.findall("edge") if e.attrib.get("function") != "internal"}
    tl_conns: dict[str, list[tuple[int, str, str]]] = {}
    for c in root.findall("connection"):
        tl = c.attrib.get("tl")
        if tl:
            tl_conns.setdefault(tl, []).append((int(c.attrib["linkIndex"]), c.attrib.get("from", ""), c.attrib.get("dir", "")))
    aff_set = spec["main_aff_approach_edges"]
    opp_set = spec["main_opp_approach_edges"]
    sub = spec["main_street_sub"]
    out = {}
    for _, tid, offset in spec["tls_ordered"]:
        lks = tl_conns.get(tid, [])
        n = (max(i for i, _, _ in lks) + 1) if lks else 0
        main_all, main_aff, main_opp, cross_all = [], [], [], []
        link_dirs: dict[int, str] = {}
        for idx, fe, d in lks:
            link_dirs[idx] = d
            is_main = (sub in edge_names.get(fe, "").lower()) or (fe in aff_set) or (fe in opp_set)
            if is_main:
                main_all.append(idx)
                if fe in aff_set:
                    main_aff.append(idx)
                elif fe in opp_set:
                    main_opp.append(idx)
                else:
                    main_aff.append(idx)
            else:
                cross_all.append(idx)

        def mk(greens: set[int], yellows: set[int] | None = None, permissive_turns: bool = True) -> str:
            yellows = yellows or set()
            chars = []
            for i in range(n):
                if i in greens:
                    d = link_dirs.get(i, "s")
                    chars.append("g" if (permissive_turns and d in ("l", "L", "t")) else "G")
                elif i in yellows:
                    chars.append("y")
                else:
                    chars.append("r")
            return "".join(chars)

        m_set, a_set, o_set, c_set = set(main_all), set(main_aff), set(main_opp), set(cross_all)
        out[tid] = {
            "n": n, "offset": offset,
            "MAIN_G": mk(m_set, permissive_turns=True), "MAIN_Y": mk(set(), m_set),
            "OPP_ONLY_G": mk(o_set, permissive_turns=False), "OPP_ONLY_Y": mk(set(), o_set),
            "CROSS_G": mk(c_set, permissive_turns=True), "CROSS_Y": mk(set(), c_set),
            "ALL_R": "r" * n,
            "has_opp": bool(o_set),
            "has_cross": bool(c_set),
        }
    return out


class FairNEMAControllerV7:
    """Strictly NEMA-safe signal state machine supporting BOTH split-target control AND faithful
    textbook phase-weight `argmax` control over identical legal phases `{MAIN_G, CROSS_G}`."""

    def __init__(self, tid: str, masks: dict, cycle_s: int, g_main: int, g_cross: int, y_s: int, ar_s: int, g_min: int):
        self.tid = tid
        self.m = masks
        self.C = cycle_s
        self.g_main_nom = g_main
        self.g_cross_nom = g_cross
        self.y_s = y_s
        self.ar_s = ar_s
        self.g_min = g_min
        self.g_max = cycle_s - g_min - 2 * (y_s + ar_s)
        self.phase = "MAIN_G"
        self.timer = 0
        self.g_main_cur = g_main
        self.g_cross_cur = g_cross
        self.dir_meter_active = False
        self.g_aff_cur = g_main
        self.safety_violations = 0
        self.exec_main_g_s = 0
        self.exec_opp_only_g_s = 0
        self.exec_cross_g_s = 0
        self.exec_switches = 0
        self._init_at_offset(masks["offset"] % cycle_s)
        self.last_state = self._state_for_phase()

    def _state_for_phase(self) -> str:
        if self.phase == "MAIN_G":
            return self.m["MAIN_G"]
        if self.phase == "AFF_Y_OPP_G":
            mg, og = self.m["MAIN_G"], self.m["OPP_ONLY_G"]
            return "".join(og[i] if og[i] in ("G", "g") else ("y" if mg[i] in ("G", "g") else "r") for i in range(self.m["n"]))
        if self.phase == "OPP_ONLY_G":
            return self.m["OPP_ONLY_G"]
        if self.phase == "MAIN_Y":
            return self.m["MAIN_Y"]
        if self.phase == "OPP_Y":
            return self.m["OPP_ONLY_Y"]
        if self.phase in ("ALL_R1", "ALL_R2"):
            return self.m["ALL_R"]
        if self.phase == "CROSS_G":
            return self.m["CROSS_G"]
        return self.m["CROSS_Y"]

    def _init_at_offset(self, off: int):
        g_m, y, ar, g_c = self.g_main_nom, self.y_s, self.ar_s, self.g_cross_nom
        if off < g_m:
            self.phase, self.timer = "MAIN_G", off
        elif off < g_m + y:
            self.phase, self.timer = "MAIN_Y", off - g_m
        elif off < g_m + y + ar:
            self.phase, self.timer = "ALL_R1", off - g_m - y
        elif off < g_m + y + ar + g_c:
            self.phase, self.timer = "CROSS_G", off - g_m - y - ar
        elif off < g_m + y + ar + g_c + y:
            self.phase, self.timer = "CROSS_Y", off - g_m - y - ar - g_c
        else:
            self.phase, self.timer = "ALL_R2", off - g_m - y - ar - g_c - y

    def set_targets(self, g_main: int, g_cross: int, g_aff: int | None = None):
        self.g_main_cur = max(self.g_min, min(self.g_max, int(g_main)))
        self.g_cross_cur = max(self.g_min, min(self.g_max, int(g_cross)))
        if g_aff is not None and self.m["has_opp"]:
            self.dir_meter_active = True
            self.g_aff_cur = max(self.g_min, min(self.g_main_cur, int(g_aff)))
        else:
            self.dir_meter_active = False
            self.g_aff_cur = self.g_main_cur

    def step(self, desired_phase: str | None = None, cut_aff_now: bool = False) -> str:
        """Advance 1 second under strict NEMA safety (`g_min`, `g_max`, `yellow_s`, `allred_s`).
        When `desired_phase in ("MAIN_G", "CROSS_G")`, executes faithful phase-weight `argmax` switching."""
        if self.phase == "MAIN_G":
            if cut_aff_now and self.m["has_opp"] and self.timer >= self.g_min:
                self.phase, self.timer = "AFF_Y_OPP_G", 0
                self.exec_switches += 1
            elif desired_phase is not None:
                # Faithful phase-weight argmax with hard [g_min, g_max] bounds!
                if self.m["has_cross"] and ((self.timer >= self.g_min and desired_phase == "CROSS_G") or self.timer >= self.g_max):
                    self.phase, self.timer = "MAIN_Y", 0
                    self.exec_switches += 1
                elif not self.m["has_cross"] and self.timer >= self.g_max:
                    self.timer = 0
            else:
                if self.dir_meter_active and self.timer >= self.g_aff_cur and self.g_aff_cur < self.g_main_cur:
                    self.phase, self.timer = "AFF_Y_OPP_G", 0
                    self.exec_switches += 1
                elif self.timer >= self.g_main_cur:
                    if self.m["has_cross"]:
                        self.phase, self.timer = "MAIN_Y", 0
                        self.exec_switches += 1
                    else:
                        self.timer = 0
        elif self.phase == "AFF_Y_OPP_G":
            if self.timer >= self.y_s:
                self.phase, self.timer = "OPP_ONLY_G", 0
        elif self.phase == "OPP_ONLY_G":
            opp_lim = (self.g_max - self.g_min - self.y_s) if desired_phase is not None else max(1, self.g_main_cur - self.g_aff_cur - self.y_s)
            if (desired_phase == "CROSS_G" and self.timer >= self.g_min) or self.timer >= max(1, opp_lim):
                self.phase, self.timer = "OPP_Y", 0
                self.exec_switches += 1
        elif self.phase in ("MAIN_Y", "OPP_Y"):
            if self.timer >= self.y_s:
                self.phase, self.timer = "ALL_R1", 0
        elif self.phase == "ALL_R1":
            if self.timer >= self.ar_s:
                self.phase, self.timer = "CROSS_G", 0
        elif self.phase == "CROSS_G":
            if desired_phase is not None:
                if (self.timer >= self.g_min and desired_phase == "MAIN_G") or self.timer >= self.g_max:
                    self.phase, self.timer = "CROSS_Y", 0
                    self.exec_switches += 1
            else:
                if self.timer >= self.g_cross_cur:
                    self.phase, self.timer = "CROSS_Y", 0
                    self.exec_switches += 1
        elif self.phase == "CROSS_Y":
            if self.timer >= self.y_s:
                self.phase, self.timer = "ALL_R2", 0
        elif self.phase == "ALL_R2":
            if self.timer >= self.ar_s:
                self.phase, self.timer = "MAIN_G", 0

        self.timer += 1
        if self.phase == "MAIN_G":
            self.exec_main_g_s += 1
        elif self.phase == "OPP_ONLY_G":
            self.exec_opp_only_g_s += 1
        elif self.phase == "CROSS_G":
            self.exec_cross_g_s += 1

        st = self._state_for_phase()
        for a, b in zip(self.last_state, st):
            if a in ("G", "g") and b == "r":
                self.safety_violations += 1
        self.last_state = st
        return st


def classify_subgroup(vid: str, spec: dict) -> str:
    if vid.startswith("byp_"):
        return "bypass_diverted"
    if vid.startswith("aff_"):
        return "main_affected"
    if vid.startswith("opp_"):
        return "main_opposing"
    for p in spec["crit_cross_prefixes"]:
        if vid.startswith(p):
            return "crit_cross"
    for p in spec["upstream_cross_prefixes"]:
        if vid.startswith(p):
            return "upstream_cross"
    return "downstream_cross"


def generate_decoupled_demand(
    spec: dict,
    bypass_route: list[str],
    turn_routes: dict[str, list[str]],
    seed: int,
    inc_enabled: bool,
    bypass_frac: float,
) -> list[tuple[float, str, str, str, str]]:
    """DECOUPLED demand_rng vs route_rng: exact same vehicle departures across ALL policies AND B0/B1/B2!
    Returns list of `(depart_s, vid, assigned_route_id, base_od_route_id, subgroup)`."""
    demand_rng = random.Random(seed * 7919 + 17)
    route_rng = random.Random(seed * 104729 + 31)
    end_s = spec["sim_end_s"]
    vehs: list[tuple[float, str, str, str, str]] = []

    def gen_stream(prefix: str, base_rid: str, vph: float, div_rid: str | None = None):
        if vph <= 0:
            return
        lam = vph / 3600.0
        t = demand_rng.expovariate(lam)
        idx = 0
        while t < end_s - 60:
            # Always draw from route_rng independently of demand_rng!
            u_div = route_rng.random()
            rid = base_rid
            vid = f"{prefix}_{idx}"
            if div_rid and inc_enabled and bypass_frac > 0.0 and spec["inc_start_s"] + 30 <= t <= spec["inc_end_s"] + 180:
                if u_div < bypass_frac:
                    rid = div_rid
                    vid = f"byp_{idx}"
            vehs.append((round(t, 2), vid, rid, base_rid, classify_subgroup(vid, spec)))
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
    return vehs


def write_routes_xml_v7(
    rou_path: Path,
    spec: dict,
    bypass_route: list[str],
    turn_routes: dict[str, list[str]],
    vehs: list[tuple[float, str, str, str, str]],
) -> None:
    lines = [
        "<routes>",
        '  <vType id="car" accel="2.4" decel="4.5" sigma="0.4" length="4.8" minGap="2.2" maxSpeed="22.0" lcStrategic="1.5" lcCooperative="1.0" jmIgnoreKeepClearTime="12.0"/>',
        f'  <route id="r_main_aff" edges="{" ".join(spec["main_aff_route"])}"/>',
    ]
    if spec["main_opp_route"]:
        lines.append(f'  <route id="r_main_opp" edges="{" ".join(spec["main_opp_route"])}"/>')
    if bypass_route:
        lines.append(f'  <route id="r_bypass_aff" edges="{" ".join(bypass_route)}"/>')
    for cname, edges in spec["cross_routes"].items():
        lines.append(f'  <route id="r_{cname}" edges="{" ".join(edges)}"/>')
    for cname, edges in turn_routes.items():
        lines.append(f'  <route id="r_{cname}_T" edges="{" ".join(edges)}"/>')
    for dep, vid, rid, _, _ in vehs:
        lines.append(f'  <vehicle id="{vid}" type="car" route="{rid}" depart="{dep:.2f}" departLane="best" departSpeed="max"/>')
    lines.append("</routes>")
    rou_path.write_text("\n".join(lines), encoding="utf-8")


DEFAULT_PARAMS_V7 = {
    # Faithful Gregoire et al. (2015) normalized bounded pressure barrier beta in [0, 1)
    "gregoire_beta": 0.75,
    "gregoire_up_inc_coupling": 0.0,  # 0.0 = pure local downstream block density; >0 couples critical block under incident
    # Storage-Aware Wave-Hold (SA_WH)
    "sawh_rho_lo": 0.30,
    "sawh_rho_hi": 0.68,
    "sawh_hold_scale": 1.0,
    "sawh_min_share": 0.22,
}


def run_single_simulation_v7(job: dict) -> dict:
    sumo_bin, _ = configure_sumo_runtime(
        job.get("sumo_bin", ""), job.get("netconvert_bin", ""), job.get("sumo_tools", "")
    )
    import traci  # noqa: E402

    spec = dict(job["spec"])
    # Support Suite A1 duration override cleanly on identical real-OSM network!
    if "inc_dur_override_s" in job and job["inc_dur_override_s"] is not None:
        dur_ov = int(job["inc_dur_override_s"])
        spec["inc_dur_s"] = dur_ov
        spec["inc_end_s"] = int(spec["inc_start_s"]) + dur_ov

    net_path = Path(job["net_path"])
    bypass_route = job["bypass_route"]
    turn_routes = job["turn_routes"]
    tls_masks = job["tls_masks"]
    route_ff_map = job["route_ff_map"]
    edge_len_m = job["edge_len_m"]
    edge_lanes_net = job["edge_lanes_net"]

    policy = job["policy"]
    tau_blind = int(job["tau_blind"])
    bypass_frac = float(job["bypass_frac"])
    seed = int(job["seed"])
    inc_enabled = bool(job.get("inc_enabled", True))
    params = {**DEFAULT_PARAMS_V7, **job.get("params", {})}
    record_edge_occ = bool(job.get("record_edge_occ", False))
    record_traj = bool(job.get("record_traj", False))

    allow_directional = policy.endswith("_Dir")
    base_pol = policy[:-4] if allow_directional else policy

    tmpdir = Path(tempfile.mkdtemp(prefix=f"v7r3_{policy}_s{seed}_"))
    try:
        rou_path = tmpdir / "routes.rou.xml"
        trip_path = tmpdir / "tripinfo.xml"
        vehs = generate_decoupled_demand(spec, bypass_route, turn_routes, seed, inc_enabled, bypass_frac)
        write_routes_xml_v7(rou_path, spec, bypass_route, turn_routes, vehs)
        n_demand = len(vehs)
        veh_meta = {vid: (dep, base_rid, sg) for dep, vid, _, base_rid, sg in vehs}

        cmd = [
            sumo_bin, "-n", str(net_path), "-r", str(rou_path),
            "--tripinfo-output", str(trip_path),
            "--tripinfo-output.write-unfinished", "true",
            "--step-length", "1.0",
            "--time-to-teleport", "-1",
            "--collision.action", "warn",
            "--seed", str(seed),
            "--no-warnings", "true",
            "--no-step-log", "true",
        ]
        traci.start(cmd)

        ctrls = {
            tid: FairNEMAControllerV7(tid, tls_masks[tid], spec["cycle_s"], spec["g_main"], spec["g_cross"], spec["yellow_s"], spec["allred_s"], spec["g_min"])
            for _, tid, _ in spec["tls_ordered"]
        }

        zone_tids = set(spec["tls_mp_edges"].keys())
        all_monitored_edges = set(spec["upstream_guard_edges"]) | set(spec["crit_block_edges"])
        for med in spec["tls_mp_edges"].values():
            for k in ("in_aff", "dn_aff", "in_opp", "in_cr"):
                all_monitored_edges.update(med[k])

        valid_edges = set(traci.edge.getIDList())
        # Saturation lane weights per intersection
        mp_sat_weights: dict[str, tuple[float, float, float]] = {}
        for mtid, med in spec["tls_mp_edges"].items():
            s_aff = max(1.0, float(max((edge_lanes_net.get(e, 2) for e in med["in_aff"]), default=2)))
            s_opp = float(max((edge_lanes_net.get(e, 0) for e in med["in_opp"]), default=0)) if med["in_opp"] else 0.0
            s_cr = max(1.0, float(sum(edge_lanes_net.get(e, 1) for e in med["in_cr"])) * 0.5)
            mp_sat_weights[mtid] = (s_aff, s_opp, s_cr)

        eff_tau = max(0, tau_blind)
        buf: deque[dict] = deque(maxlen=eff_tau + 1)

        inc_s, inc_e = int(spec["inc_start_s"]), int(spec["inc_end_s"])
        hold_dur_fixed = int(round(spec["block_len_m"] / spec["wave_w_mps"]))
        hold_dur_sawh = int(round(hold_dur_fixed * float(params["sawh_hold_scale"])))

        block_edge = spec["block_edge"]
        valid_lanes = set(traci.lane.getIDList())
        block_lanes = [f"{block_edge}_{li}" for li in spec["block_lanes"] if f"{block_edge}_{li}" in valid_lanes]
        orig_lane_speeds = {lid: traci.lane.getMaxSpeed(lid) for lid in block_lanes}

        crit_lockup_s = 0
        crit_cross_g_total_s = 0
        crit_spill_occ_s = 0
        collisions = 0
        teleports = 0
        max_rho_observed = 0.0

        all_real_edges = [e for e in valid_edges if not e.startswith(":")] if record_edge_occ else []
        occ_win_lo, occ_win_hi = inc_s + 180, min(spec["sim_end_s"], inc_e + 300)
        edge_occ_sum: dict[str, float] = {e: 0.0 for e in all_real_edges}
        edge_occ_n = 0

        traj_t, traj_crit_rho, traj_up_rho, traj_halted = [], [], [], []

        g_m_nom, g_c_nom, g_min = spec["g_main"], spec["g_cross"], spec["g_min"]
        tot_g = g_m_nom + g_c_nom
        minor_set = spec.get("minor_feeder_tls", set())
        meter_list = spec["meter_tls"]
        local_tid = spec["local_tls"]

        for t in range(spec["sim_end_s"]):
            if inc_enabled and t == inc_s:
                for lid in block_lanes:
                    traci.lane.setMaxSpeed(lid, 0.001)
            elif inc_enabled and t == inc_e:
                for lid in block_lanes:
                    traci.lane.setMaxSpeed(lid, orig_lane_speeds[lid])

            # Sample raw edge vehicle counts ONCE per step, then aggregate via length-weighted physical-block density in [0, 1]!
            ev_now = {e: float(traci.edge.getLastStepVehicleNumber(e)) for e in all_monitored_edges if e in valid_edges}
            _, _, up_rho = compute_physical_block_density(ev_now, edge_len_m, edge_lanes_net, spec["upstream_guard_edges"])
            _, _, crit_rho = compute_physical_block_density(ev_now, edge_len_m, edge_lanes_net, spec["crit_block_edges"])
            max_rho_observed = max(max_rho_observed, up_rho, crit_rho)

            mp_snap = {}
            for mtid, med in spec["tls_mp_edges"].items():
                n_aff, c_aff, r_aff = compute_physical_block_density(ev_now, edge_len_m, edge_lanes_net, med["in_aff"])
                n_dn, c_dn, r_dn = compute_physical_block_density(ev_now, edge_len_m, edge_lanes_net, med["dn_aff"])
                n_opp, c_opp, r_opp = compute_physical_block_density(ev_now, edge_len_m, edge_lanes_net, med["in_opp"])
                n_cr, c_cr, r_cr = compute_physical_block_density(ev_now, edge_len_m, edge_lanes_net, med["in_cr"])
                max_rho_observed = max(max_rho_observed, r_aff, r_dn, r_opp, r_cr)
                mp_snap[mtid] = (n_aff, c_aff, r_aff, n_dn, c_dn, r_dn, n_opp, c_opp, r_opp, n_cr, c_cr, r_cr)

            buf.append({
                "t": t, "up_rho": up_rho, "crit_rho": crit_rho, "mp": mp_snap,
                "inc_active": bool(inc_enabled and inc_s <= t < inc_e),
                "since_inc": (t - inc_s) if (inc_enabled and t >= inc_s) else -1,
                "since_clr": (t - inc_e) if (inc_enabled and t >= inc_e) else -1,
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
                elif base_pol == "Local_Retiming":
                    if tid == local_tid and (obs["inc_active"] or obs["crit_rho"] > 0.35):
                        gm = max(g_min, int(round(0.42 * tot_g)))
                        gc = tot_g - gm
                elif base_pol in ("Varaiya_MP_Std", "Varaiya_MP_IncAware"):
                    # FAITHFUL Varaiya (2013) queue-difference phase-weight argmax!
                    n_aff, c_aff, r_aff, n_dn, c_dn, r_dn, n_opp, _, _, n_cr, _, _ = obs["mp"][tid]
                    s_aff, s_opp, s_cr = mp_sat_weights[tid]
                    eff_dn = max(n_dn, c_dn) if (base_pol == "Varaiya_MP_IncAware" and obs["inc_active"] and tid == local_tid) else n_dn
                    p_main = s_aff * (n_aff - eff_dn) + s_opp * n_opp
                    p_cross = s_cr * n_cr
                    desired_phase = select_argmax_phase(p_main, p_cross, ctrls[tid].phase)
                elif base_pol == "Gregoire_CA_BP_Std":
                    # FAITHFUL Gregoire et al. (2015) normalized [0,1] capacity-aware backpressure phase-weight argmax!
                    _, _, r_aff, _, _, r_dn, _, _, r_opp, _, _, r_cr = obs["mp"][tid]
                    s_aff, s_opp, s_cr = mp_sat_weights[tid]
                    beta_g = float(params["gregoire_beta"])
                    up_cpl = float(params["gregoire_up_inc_coupling"])
                    r_dn_eff = 1.0 if (obs["inc_active"] and tid == local_tid) else r_dn
                    if obs["inc_active"] and tid in meter_list and up_cpl > 0.0:
                        r_dn_eff = min(1.0, max(r_dn_eff, up_cpl * obs["crit_rho"]))
                    w_aff = gregoire_normalized_psi(r_aff, beta_g) - gregoire_normalized_psi(r_dn_eff, beta_g)
                    w_opp = gregoire_normalized_psi(r_opp, beta_g)
                    w_cr = gregoire_normalized_psi(r_cr, beta_g)
                    p_main = s_aff * w_aff + s_opp * w_opp
                    p_cross = s_cr * w_cr
                    desired_phase = select_argmax_phase(p_main, p_cross, ctrls[tid].phase)
                    if allow_directional and tid in meter_list and w_aff < 0.0:
                        # Directional phase cuts blocked affected direction while keeping opposing movement open!
                        cut_aff_now = True
                        desired_phase = select_argmax_phase(s_opp * w_opp, p_cross, ctrls[tid].phase)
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

                if not allow_directional:
                    assert g_aff is None and (not cut_aff_now), f"Equal-action-space invariant violated by {policy}!"
                ctrls[tid].set_targets(gm, gc, g_aff)
                st_str = ctrls[tid].step(desired_phase=desired_phase, cut_aff_now=cut_aff_now)
                traci.trafficlight.setRedYellowGreenState(tid, st_str)

            traci.simulationStep()

            c_ctrl = ctrls[spec["crit_junction_tls"]]
            if c_ctrl.phase == "CROSS_G":
                crit_cross_g_total_s += 1
                if any(traci.edge.getLastStepHaltingNumber(e) >= 3 and traci.edge.getLastStepMeanSpeed(e) < 1.5 for e in spec["crit_cross_edges"] if e in valid_edges):
                    crit_lockup_s += 1
            if crit_rho >= 0.45:
                crit_spill_occ_s += 1

            collisions += traci.simulation.getCollidingVehiclesNumber()
            teleports += traci.simulation.getStartingTeleportNumber()

            if record_edge_occ and occ_win_lo <= t < occ_win_hi and (t % 5 == 0):
                for eid in all_real_edges:
                    # Clamp per-edge map occupancy strictly to [0, 1] using physical length!
                    nv = float(traci.edge.getLastStepVehicleNumber(eid))
                    cap_e = max(1.0, float(edge_len_m.get(eid, 10.0)) * max(1, int(edge_lanes_net.get(eid, 1))) / 7.0)
                    edge_occ_sum[eid] += min(1.0, nv / cap_e)
                edge_occ_n += 1

            if record_traj and (t % 10 == 0):
                traj_t.append(t)
                traj_crit_rho.append(round(crit_rho, 4))
                traj_up_rho.append(round(up_rho, 4))
                halted_zone = sum(traci.edge.getLastStepHaltingNumber(e) for e in all_monitored_edges if e in valid_edges)
                traj_halted.append(int(halted_zone))

        traci.close()

        # EXACT COMMON-OD FINITE-HORIZON TRAVEL-TIME ACCOUNTING (+ LEGACY DIAGNOSTIC)
        sg_keys = ("main_affected", "main_opposing", "crit_cross", "upstream_cross", "downstream_cross", "bypass_diverted")
        sg_n = {k: 0 for k in sg_keys}
        sg_od_excess = {k: 0.0 for k in sg_keys}
        sg_sys_time = {k: 0.0 for k in sg_keys}
        sg_legacy_delay = {k: 0.0 for k in sg_keys}
        sg_unent_n = {k: 0 for k in sg_keys}

        n_arrived, n_unfinished = 0, 0
        seen_vids: set[str] = set()
        sim_end = float(spec["sim_end_s"])

        if trip_path.exists():
            troot = ET.parse(trip_path).getroot()
            for ti in troot.findall("tripinfo"):
                vid = ti.attrib["id"]
                seen_vids.add(vid)
                dep_s, base_rid, sg = veh_meta[vid]
                arr_val = float(ti.attrib.get("arrival", "-1"))
                arr_s = arr_val if arr_val >= 0.0 else None
                occ_t, exc_t = compute_common_od_excess_time(dep_s, arr_s, sim_end, route_ff_map[base_rid])
                leg_d = float(ti.attrib.get("timeLoss", "0")) + float(ti.attrib.get("departDelay", "0"))
                sg_n[sg] += 1
                sg_sys_time[sg] += occ_t
                sg_od_excess[sg] += exc_t
                sg_legacy_delay[sg] += leg_d
                if arr_s is not None:
                    n_arrived += 1
                else:
                    n_unfinished += 1

        n_unentered = 0
        unent_od_excess = 0.0
        for vid, (dep_s, base_rid, sg) in veh_meta.items():
            if vid not in seen_vids:
                n_unentered += 1
                occ_t, exc_t = compute_common_od_excess_time(dep_s, None, sim_end, route_ff_map[base_rid])
                sg_n[sg] += 1
                sg_unent_n[sg] += 1
                sg_sys_time[sg] += occ_t
                sg_od_excess[sg] += exc_t
                sg_legacy_delay[sg] += max(0.0, sim_end - dep_s)
                unent_od_excess += exc_t

        assert (n_arrived + n_unfinished + n_unentered) == n_demand, (
            f"Vehicle conservation failed: {n_arrived}+{n_unfinished}+{n_unentered} != {n_demand}"
        )
        assert max_rho_observed <= 1.0 + 1e-9, f"Density domain violated: {max_rho_observed}"

        tot_od_excess_s = sum(sg_od_excess.values())
        tot_sys_time_s = sum(sg_sys_time.values())
        tot_legacy_s = sum(sg_legacy_delay.values())
        safety_viols = sum(c.safety_violations for c in ctrls.values())

        exec_tls_stats = {
            tid: {
                "exec_main_g_s": ctrls[tid].exec_main_g_s,
                "exec_opp_only_g_s": ctrls[tid].exec_opp_only_g_s,
                "exec_cross_g_s": ctrls[tid].exec_cross_g_s,
                "exec_switches": ctrls[tid].exec_switches,
            }
            for tid in sorted(zone_tids)
        }

        subgroups_out = {}
        for k in sg_keys:
            subgroups_out[k] = {
                "n_veh": sg_n[k],
                "n_unentered": sg_unent_n[k],
                "common_od_delay_vehh": round(sg_od_excess[k] / 3600.0, 4),
                "common_od_mean_s_per_veh": round(sg_od_excess[k] / sg_n[k], 2) if sg_n[k] > 0 else 0.0,
                "legacy_delay_vehh": round(sg_legacy_delay[k] / 3600.0, 4),
            }

        out = {
            "policy": policy,
            "tau_blind": tau_blind,
            "bypass_frac": bypass_frac,
            "seed": seed,
            "inc_dur_s": int(spec["inc_dur_s"]),
            "n_demand": n_demand,
            "n_arrived": n_arrived,
            "n_unfinished": n_unfinished,
            "n_unentered": n_unentered,
            # PRIMARY METRIC: Common-OD finite-horizon excess travel time
            "common_od_delay_s": round(tot_od_excess_s, 2),
            "common_od_delay_vehh": round(tot_od_excess_s / 3600.0, 4),
            "common_od_mean_s_per_veh": round(tot_od_excess_s / max(1, n_demand), 2),
            "total_sys_time_vehh": round(tot_sys_time_s / 3600.0, 4),
            "unentered_od_excess_vehh": round(unent_od_excess / 3600.0, 4),
            # SECONDARY DIAGNOSTIC: Legacy SUMO timeLoss + departDelay + unentered
            "legacy_delay_vehh": round(tot_legacy_s / 3600.0, 4),
            "crit_lockup_s": crit_lockup_s,
            "crit_cross_g_total_s": crit_cross_g_total_s,
            "crit_lockup_pct": round(100.0 * crit_lockup_s / max(1, crit_cross_g_total_s), 3),
            "crit_spill_occ_s": crit_spill_occ_s,
            "max_rho_observed": round(max_rho_observed, 6),
            "collisions": collisions,
            "teleports": teleports,
            "safety_violations": safety_viols,
            "exec_tls_stats": exec_tls_stats,
            "subgroups": subgroups_out,
        }
        if record_edge_occ and edge_occ_n > 0:
            out["edge_occ_mean"] = {e: round(v / edge_occ_n, 4) for e, v in edge_occ_sum.items() if v > 0.0}
        if record_traj:
            out["trajectory_10s"] = {"t": traj_t, "crit_rho": traj_crit_rho, "up_rho": traj_up_rho, "halted_zone": traj_halted}
        return out
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def prepare_city_runtime_v7(spec: dict, net_path: Path) -> tuple[list[str], dict[str, list[str]], dict[str, dict], dict[str, float], dict[str, float], dict[str, int]]:
    lens, spds, lanes, adj = build_net_graph_with_ff(net_path)
    if "bypass_route_fixed" in spec:
        bypass_route = spec["bypass_route_fixed"]
    else:
        bypass_route = shortest_path(lens, adj, spec["main_aff_route"][0], spec["main_aff_route"][-1], spec.get("bypass_forbid", []))
    turn_routes: dict[str, list[str]] = {}
    end_e = spec["main_aff_route"][-1]
    for orig in spec.get("turn_origins", []):
        cr_edges = spec["cross_routes"].get(orig, [])
        if cr_edges:
            p = shortest_path(lens, adj, cr_edges[0], end_e, [])
            if p and spec["block_edge"] in p:
                turn_routes[orig] = p
    tls_masks = parse_tls_masks(net_path, spec)

    route_ff_map: dict[str, float] = {
        "r_main_aff": route_free_flow_time_s(spec["main_aff_route"], lens, spds),
    }
    if spec["main_opp_route"]:
        route_ff_map["r_main_opp"] = route_free_flow_time_s(spec["main_opp_route"], lens, spds)
    if bypass_route:
        route_ff_map["r_bypass_aff"] = route_free_flow_time_s(bypass_route, lens, spds)
    for cname, edges in spec["cross_routes"].items():
        route_ff_map[f"r_{cname}"] = route_free_flow_time_s(edges, lens, spds)
    for cname, edges in turn_routes.items():
        route_ff_map[f"r_{cname}_T"] = route_free_flow_time_s(edges, lens, spds)

    return bypass_route, turn_routes, tls_masks, route_ff_map, lens, lanes


def parse_seeds(seed_spec: str) -> list[int]:
    out = []
    for part in seed_spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out


def run_dev_grid_calibration_v7(args: argparse.Namespace) -> int:
    """Disjoint DEV fixed-grid search (`seeds 201..210`, never reused in TEST `501..530`) logging
    exact per-run safety, conservation, and max_rho checks on EVERY DEV simulation!"""
    sumo_bin, _ = configure_sumo_runtime(args.sumo_bin, args.netconvert_bin, args.sumo_tools)
    seeds = parse_seeds(args.seeds)
    scen = args.scenario
    spec = REAL_OSM_SPECS[scen]
    net_path = Path(args.net_dir) / spec["net_file"]
    byp, trs, masks, rff, elen, elan = prepare_city_runtime_v7(spec, net_path)

    # 1. Baseline_Fixed on DEV seeds
    base_jobs = [
        {"spec": spec, "net_path": str(net_path), "bypass_route": byp, "turn_routes": trs, "tls_masks": masks,
         "route_ff_map": rff, "edge_len_m": elen, "edge_lanes_net": elan, "policy": "Baseline_Fixed",
         "tau_blind": 30, "bypass_frac": 0.0, "seed": s, "sumo_bin": sumo_bin, "params": {}}
        for s in seeds
    ]
    base_res = []
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        for r in ex.map(run_single_simulation_v7, base_jobs):
            assert r["teleports"] == 0 and r["safety_violations"] == 0 and r["max_rho_observed"] <= 1.0 + 1e-9
            base_res.append(r)
    base_od = {r["seed"]: r["common_od_delay_vehh"] for r in base_res}
    base_tot = sum(base_od.values())

    # 2. Fixed grid for faithful Gregoire_CA_BP_Std (9 configs: 3 beta x 3 coupling)
    greg_grid = [
        {"gregoire_beta": b, "gregoire_up_inc_coupling": c}
        for b in (0.50, 0.75, 0.88)
        for c in (0.0, 0.50, 0.85)
    ]
    # 3. Fixed grid for SA_WH (12 configs: 3 rho_hi x 2 hold_scale x 2 min_share)
    sawh_grid = [
        {"sawh_rho_lo": 0.25, "sawh_rho_hi": rh, "sawh_hold_scale": hs, "sawh_min_share": ms}
        for rh in (0.55, 0.68, 0.80)
        for hs in (0.75, 1.0)
        for ms in (0.20, 0.30)
    ]

    all_dev_runs_checked = len(base_res)
    dev_collisions = sum(r["collisions"] for r in base_res)

    def eval_fixed_grid(pol: str, grid: list[dict]) -> dict:
        nonlocal all_dev_runs_checked, dev_collisions
        jobs = []
        for idx, cfg in enumerate(grid):
            for s in seeds:
                jobs.append((idx, {
                    "spec": spec, "net_path": str(net_path), "bypass_route": byp, "turn_routes": trs,
                    "tls_masks": masks, "route_ff_map": rff, "edge_len_m": elen, "edge_lanes_net": elan,
                    "policy": pol, "tau_blind": 30, "bypass_frac": 0.0, "seed": s,
                    "sumo_bin": sumo_bin, "params": cfg,
                }))
        by_idx: dict[int, list[dict]] = {i: [] for i in range(len(grid))}
        with ProcessPoolExecutor(max_workers=args.workers) as ex:
            futs = {ex.submit(run_single_simulation_v7, jb): i for i, jb in jobs}
            for fut in as_completed(futs):
                i = futs[fut]
                r = fut.result()
                assert r["teleports"] == 0 and r["safety_violations"] == 0 and r["max_rho_observed"] <= 1.0 + 1e-9
                all_dev_runs_checked += 1
                dev_collisions += r["collisions"]
                by_idx[i].append(r)

        grid_table = []
        best_cfg, best_obj = None, float("inf")
        for idx, cfg in enumerate(grid):
            rs = by_idx[idx]
            tot_od = sum(r["common_od_delay_vehh"] for r in rs)
            pct = 100.0 * (tot_od - base_tot) / max(1e-9, base_tot)
            grid_table.append({
                "grid_idx": idx,
                "params": cfg,
                "common_od_ens_pct": round(pct, 2),
                "mean_common_od_vehh": round(tot_od / len(rs), 3),
                "mean_unentered": round(float(np.mean([r["n_unentered"] for r in rs])), 2),
                "max_rho_observed": round(max(r["max_rho_observed"] for r in rs), 6),
            })
            if tot_od < best_obj:
                best_obj = tot_od
                best_cfg = cfg
        return {
            "search_method": "fixed_grid_search_on_disjoint_dev_seeds",
            "n_configs": len(grid),
            "n_dev_seeds": len(seeds),
            "n_runs": len(grid) * len(seeds),
            "best_params": best_cfg,
            "best_common_od_ens_pct": round(100.0 * (best_obj - base_tot) / max(1e-9, base_tot), 2),
            "grid_results": grid_table,
        }

    greg_res = eval_fixed_grid("Gregoire_CA_BP_Std", greg_grid)
    sawh_res = eval_fixed_grid("SA_WH", sawh_grid)
    out = {
        "mode": "dev_fixed_grid_calibration_v7",
        "scenario": scen,
        "dev_seeds": seeds,
        "baseline_mean_common_od_vehh": round(base_tot / len(seeds), 3),
        "total_dev_runs_verified": all_dev_runs_checked,
        "dev_teleports_total": 0,
        "dev_safety_violations_total": 0,
        "dev_collisions_total": dev_collisions,
        "Gregoire_CA_BP_Std": greg_res,
        "SA_WH": sawh_res,
    }
    out_p = Path(args.out_json)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps({"ok": True, "scenario": scen, "total_dev_runs_verified": all_dev_runs_checked}, indent=2))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", required=True, choices=["suite_a1_slc_dur", "suite_a2_ctrl", "suite_b_real_osm", "suite_c_dev_grid", "baseline_equiv_check"])
    ap.add_argument("--scenario", default="slc_700e_sb_osm")
    ap.add_argument("--submode", default="main")
    ap.add_argument("--L-up", type=int, default=350)
    ap.add_argument("--n-up-lanes", type=int, default=2)
    ap.add_argument("--offset-mode", default="fixed", choices=["fixed", "matched"])
    ap.add_argument("--inc-dur", type=int, default=360)
    ap.add_argument("--policies", default="Baseline_Fixed,Local_Retiming,Varaiya_MP_Std,Varaiya_MP_IncAware,Gregoire_CA_BP_Std,Upstream_NoHold,Upstream_FixedHold,SA_WH")
    ap.add_argument("--seeds", default="501-530")
    ap.add_argument("--tau-blind", type=int, default=30)
    ap.add_argument("--bypass-frac", type=float, default=0.0)
    ap.add_argument("--inc-enabled", type=int, default=1)
    ap.add_argument("--net-dir", required=True)
    ap.add_argument("--work-dir", default="/tmp/v7_r3_work")
    ap.add_argument("--params-json", default="")
    ap.add_argument("--record-edge-occ", action="store_true")
    ap.add_argument("--record-traj", action="store_true")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out-json", required=True)
    ap.add_argument("--sumo-bin", default="")
    ap.add_argument("--netconvert-bin", default="")
    ap.add_argument("--sumo-tools", default="")
    args = ap.parse_args()

    t0 = time.monotonic()
    if args.mode == "suite_c_dev_grid":
        return run_dev_grid_calibration_v7(args)

    sumo_bin, nc_bin = configure_sumo_runtime(args.sumo_bin, args.netconvert_bin, args.sumo_tools)
    seeds = parse_seeds(args.seeds)
    policies = [p.strip() for p in args.policies.split(",") if p.strip()]
    params_by_pol: dict[str, dict] = {}
    if args.params_json and Path(args.params_json).exists():
        d = json.loads(Path(args.params_json).read_text(encoding="utf-8"))
        for k in ("Gregoire_CA_BP_Std", "SA_WH"):
            if k in d and "best_params" in d[k]:
                params_by_pol[k] = d[k]["best_params"]
                params_by_pol[f"{k}_Dir"] = d[k]["best_params"]

    if args.mode in ("suite_a2_ctrl", "baseline_equiv_check"):
        spec, net_path = build_controlled_corridor_v7(args.L_up, args.n_up_lanes, args.offset_mode, Path(args.work_dir), nc_bin)
        scen_key = f"ctrl_L{args.L_up}_n{args.n_up_lanes}_{args.offset_mode}"
        inc_dur_ov = None
    else:
        spec = REAL_OSM_SPECS[args.scenario]
        net_path = Path(args.net_dir) / spec["net_file"]
        scen_key = f"{args.scenario}_D{args.inc_dur}" if args.mode == "suite_a1_slc_dur" else args.scenario
        inc_dur_ov = args.inc_dur if args.mode == "suite_a1_slc_dur" else None

    byp, trs, masks, rff, elen, elan = prepare_city_runtime_v7(spec, net_path)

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
                "policy": pol,
                "tau_blind": args.tau_blind,
                "bypass_frac": args.bypass_frac,
                "seed": s,
                "inc_enabled": bool(args.inc_enabled),
                "inc_dur_override_s": inc_dur_ov,
                "params": params_by_pol.get(pol, {}),
                "record_edge_occ": bool(args.record_edge_occ and s <= seeds[0] + 4),
                "record_traj": bool(args.record_traj),
                "sumo_bin": sumo_bin,
                "netconvert_bin": nc_bin,
                "sumo_tools": args.sumo_tools,
            })

    runs = []
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(run_single_simulation_v7, j) for j in jobs]
        for fut in as_completed(futs):
            r = fut.result()
            r["suite"] = args.mode
            r["scenario"] = scen_key
            r["submode"] = args.submode
            runs.append(r)

    runs.sort(key=lambda x: (x["policy"], x["seed"]))
    out = {
        "suite": args.mode,
        "scenario": scen_key,
        "submode": args.submode,
        "tau_blind": args.tau_blind,
        "bypass_frac": args.bypass_frac,
        "n_runs": len(runs),
        "elapsed_s": round(time.monotonic() - t0, 2),
        "runs": runs,
    }
    out_p = Path(args.out_json)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps({"ok": True, "suite": args.mode, "scenario": scen_key, "submode": args.submode, "n_runs": len(runs), "elapsed_s": out["elapsed_s"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

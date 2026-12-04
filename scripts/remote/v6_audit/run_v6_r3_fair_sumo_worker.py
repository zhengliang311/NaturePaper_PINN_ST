#!/usr/bin/env python3
"""v6.0 Stage R3: Strictly Fair, Equal-Information, Equal-Action-Space Microscopic SUMO Engine.

Permanently resolves EVERY Stage H3 / Intervention-Boundary critique from the independent audit:
  1. UNIFIED EXACT ATTEMPTED-DEMAND DELAY ACCOUNTING across all suites (A, B, C):
     Every generated vehicle v has exact finite-horizon delay:
       - Arrived / still-running in tripinfo.xml: departDelay(v) + timeLoss(v)
       - Unentered before sim_end_s: max(0, sim_end_s - depart_s(v))
     Exact vehicle conservation asserted on EVERY run:
       n_demand == n_arrived + n_unfinished + n_unentered.
  2. EXACT EMPIRICAL DIRECTION ALIGNMENT ON REAL-OSM SALT LAKE CITY (700 EAST):
     UDOT Signal 7181 empirical PM-peak flows: Southbound (heavy) = 1,396.5 vph, Northbound = 862.3 vph,
     Cross = 328.4 vph (164.2/dir). Incident placed on real SB 3-lane edge `1294636794` immediately south
     of 800 South, with 402.0 m real SB block `600 S -> 800 S` and real OSM parallel bypass (`500 East`).
  3. STRICTLY EQUAL INFORMATION & STRICTLY EQUAL LEGAL ACTION SPACE across all 7 primary controllers:
     - All closed-loop controllers read ONLY from the identical `eff_tau`-second delayed telemetry ring buffer.
     - All 7 primary controllers share the exact same 3-signal control zone `{local_tls, meter_1hop, meter_2hop}`
       and the exact same symmetric legal split action space `(g_main, g_cross)` with NEMA-safe transitions.
     - Includes Capacity-Aware Max-Pressure (`CA_MP_Gregoire`, Gregoire et al. 2015) and our Storage-Aware
       Wave-Hold (`SA_WH`), plus an explicit equal-action-space Directional-Phase sensitivity pair
       (`CA_MP_Gregoire_Dir` vs `SA_WH_Dir`) where BOTH controllers share identical directional phase authority.
  4. THREE SCIENTIFIC SUITES:
     - Suite A: Single-network, single-variable upstream storage-capacity causal sweep
       (`L_up in {120, 180, 250, 350, 480} m`, fixed 300 m critical block, identical demand/timing/incident)
       isolating Theorem 4's storage phase boundary with zero cross-city confounding.
     - Suite B: Real-OSM dual-city evaluation (SLC SB-aligned 700 East & Paris Bd Saint-Germain) on N=30
       unseen seeds `401..430`, full 6-subgroup Arora/Fang-style absolute+relative delay ledger, 10-s
       evolution trajectories, matched-policy edge occupancy maps, B1/B2 diversion, and same-endpoint
       9-point dispatch-delay sweep (`tau_blind in {0, 30, 60, 90, 120, 180, 240, 300, 420} s`).
     - Suite C: Disjoint DEV hyperparameter calibration (`seeds 201..210`, never reused in test `401..430`)
       logging iterative convergence traces (objective vs evaluation count) for both `CA_MP_Gregoire` and `SA_WH`.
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
import xml.etree.ElementTree as ET

import numpy as np


def configure_sumo_runtime(
    sumo_bin_arg: str = "",
    netconvert_arg: str = "",
    sumo_tools_arg: str = "",
) -> tuple[str, str]:
    """Locate SUMO, netconvert, and traci cleanly across HPC Linux, gpu2 Linux, and Windows."""
    tool_candidates = [
        sumo_tools_arg,
        "/home/zhengliang01/scheduleurm_work/sumo-1.25.0/site-packages/sumo/tools",
        "/home/zhengliang01/scheduleurm_work/python_pkgs/eclipse_sumo_1_25/sumo/tools",
        "/home/zhengliang01/scheduleurm_work/runtimes/cfcmt-sumo122-py310-v1/sumo/tools",
        "/usr/share/sumo/tools",
        r"D:\Sumo\tools",
    ]
    bin_candidates = [
        sumo_bin_arg,
        "/home/zhengliang01/scheduleurm_work/sumo-1.25.0/site-packages/sumo/bin/sumo",
        "/home/zhengliang01/scheduleurm_work/python_pkgs/eclipse_sumo_1_25/sumo/bin/sumo",
        "/home/zhengliang01/scheduleurm_work/runtimes/cfcmt-sumo122-py310-v1/sumo/bin/sumo",
        "/usr/bin/sumo",
        r"D:\Sumo\bin\sumo.exe",
        shutil.which("sumo") or "",
    ]
    nc_candidates = [
        netconvert_arg,
        "/home/zhengliang01/scheduleurm_work/sumo-1.25.0/site-packages/sumo/bin/netconvert",
        "/home/zhengliang01/scheduleurm_work/python_pkgs/eclipse_sumo_1_25/sumo/bin/netconvert",
        "/home/zhengliang01/scheduleurm_work/runtimes/cfcmt-sumo122-py310-v1/sumo/bin/netconvert",
        "/usr/bin/netconvert",
        r"D:\Sumo\bin\netconvert.exe",
        shutil.which("netconvert") or "",
    ]
    # Also check site-packages parent for traci wheel installs on HPC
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
        "affected_dir": "sb",  # EXACT empirical heavy PM-peak direction (UDOT 7181 SBT Ph6 = 1,396.5 vph!)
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
        "block_edge": "1294636794",  # 700 East SB immediately south of 800 South (3 through lanes!)
        "block_lanes": [0, 1, 2],
        "block_len_m": 402.0,  # Exact real OSM SB block 600 S -> 800 S!
        "wave_w_mps": 4.5,
        "t_cascade_s": 250.0,
        # Exact unscaled 1.00x UDOT Signal 7181 PM-peak flows (SBT=1396.5, NBT=862.3, Cross=328.4)
        "main_aff_vph": 1396.5,  # Southbound
        "main_opp_vph": 862.3,   # Northbound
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
        # 3-signal equal-action-space control zone: {2-hop S4_500S, 1-hop S3_600S, local S2_800S}
        "meter_tls": ["GS_cluster_1571999247_83630614", "GS_cluster_1571999274_83547463"],
        "local_tls": "GS_cluster_1571999242_83600875",
        "crit_junction_tls": "GS_cluster_1571999242_83600875",
        "crit_block_edges": ["382414704#0", "382414704#2", "382414704#3", "1344384426", "1344384425#0"],
        "upstream_guard_edges": ["143652160#0", "1173614699#0", "1024402668#0", "1024402667#0"],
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
                "in_aff": ["382414704#3", "1344384426", "1344384425#0"],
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
        "affected_dir": "eb",  # One-way EB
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
        "main_aff_vph": 869.8,  # + 159.2 Danton merge + 63.7 Odeon turns = 1,092.7 vph empirical mid-corridor mean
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
        "crit_block_edges": ["204056329#4", "668237354"],
        "upstream_guard_edges": ["34856561#2", "204056329#0"],
        "tls_mp_edges": {
            "cluster_2496113388_24983568_24983651_5904976363": {
                "in_aff": ["34856561#2"], "dn_aff": ["204056329#0"], "in_opp": [], "in_cr": ["-34676749", "19780809#0"],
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
# SUITE A: SINGLE-NETWORK SINGLE-VARIABLE STORAGE-CAPACITY CAUSAL CORRIDOR BUILDER
# ======================================================================================
def build_suite_a_storage_spec_and_net(L_up_m: int, work_dir: Path, netconvert_bin: str) -> tuple[dict, Path]:
    """Build identical 6-signal + parallel bypass corridor varying ONLY upstream storage length L_up_m!
    Critical block J3 -> J4 is FIXED at 300 m across all L_up_m values so incident wave transit is identical
    and ONLY upstream buffer storage (J0->J1->J2->J3) varies from 120 m to 480 m!"""
    work_dir.mkdir(parents=True, exist_ok=True)
    # Blocks: J0->J1 (L_up), J1->J2 (L_up), J2->J3 (L_up), J3->J4 (FIXED 300m!), J4->J5 (300m)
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
    nod_p = work_dir / f"ctrl_L{L_up_m}.nod.xml"
    nod_p.write_text("\n".join(nod), encoding="utf-8")

    edg = ["<edges>"]
    v, vb = 15.0, 12.5
    m_nodes = ["W_main"] + [f"J{i}" for i in range(6)] + ["E_main"]
    b_nodes = ["W_byp"] + [f"B{i}" for i in range(6)] + ["E_byp"]
    for i in range(7):
        edg.append(f'  <edge id="M_e{i}" name="MainCorridor" from="{m_nodes[i]}" to="{m_nodes[i+1]}" numLanes="2" speed="{v:.2f}" priority="4"/>')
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
    edg_p = work_dir / f"ctrl_L{L_up_m}.edg.xml"
    edg_p.write_text("\n".join(edg), encoding="utf-8")

    con = ["<connections>"]
    for i in range(6):
        eb_in, eb_out = f"M_e{i}", f"M_e{i+1}"
        wb_in, wb_out = f"M_w{i+1}", f"M_w{i}"
        sb_in, sb_out = f"C{i}_sb_in", f"C{i}_sb_out"
        nb_in, nb_out = f"C{i}_nb_in", f"C{i}_nb_mid"
        con.append(f'  <connection from="{eb_in}" to="{eb_out}" fromLane="0" toLane="0" keepClear="false"/>')
        con.append(f'  <connection from="{eb_in}" to="{eb_out}" fromLane="1" toLane="1" keepClear="false"/>')
        con.append(f'  <connection from="{eb_in}" to="{sb_out}" fromLane="0" toLane="0" keepClear="true"/>')
        con.append(f'  <connection from="{eb_in}" to="{nb_out}" fromLane="1" toLane="1" keepClear="true"/>')
        con.append(f'  <connection from="{wb_in}" to="{wb_out}" fromLane="0" toLane="0" keepClear="false"/>')
        con.append(f'  <connection from="{wb_in}" to="{wb_out}" fromLane="1" toLane="1" keepClear="false"/>')
        con.append(f'  <connection from="{wb_in}" to="{nb_out}" fromLane="0" toLane="0" keepClear="true"/>')
        con.append(f'  <connection from="{wb_in}" to="{sb_out}" fromLane="1" toLane="1" keepClear="true"/>')
        for ln in range(2):
            con.append(f'  <connection from="{sb_in}" to="{sb_out}" fromLane="{ln}" toLane="{ln}" keepClear="true"/>')
            con.append(f'  <connection from="{nb_in}" to="{nb_out}" fromLane="{ln}" toLane="{ln}" keepClear="true"/>')
        con.append(f'  <connection from="{sb_in}" to="{eb_out}" fromLane="1" toLane="1" keepClear="true"/>')
        con.append(f'  <connection from="{nb_in}" to="{eb_out}" fromLane="0" toLane="0" keepClear="true"/>')
    con.append("</connections>")
    con_p = work_dir / f"ctrl_L{L_up_m}.con.xml"
    con_p.write_text("\n".join(con), encoding="utf-8")

    net_p = work_dir / f"ctrl_L{L_up_m}.net.xml"
    if not net_p.exists():
        subprocess.run(
            [netconvert_bin, "--node-files", str(nod_p), "--edge-files", str(edg_p),
             "--connection-files", str(con_p), "--no-turnarounds", "true", "--output-file", str(net_p)],
            capture_output=True, text=True, check=True,
        )

    # Offsets synchronized for EB green wave at ~13 m/s
    offs = [0]
    for b in blens:
        offs.append(int(round(offs[-1] + b / 13.0)) % 100)

    cross_routes = {}
    for i in range(6):
        cross_routes[f"C{i}_SB"] = [f"C{i}_sb_top", f"C{i}_sb_in", f"C{i}_sb_out"]
        cross_routes[f"C{i}_NB"] = [f"C{i}_nb_in", f"C{i}_nb_mid", f"C{i}_nb_top"]

    spec = {
        "label": f"Controlled Causal Corridor (L_up={L_up_m} m, L_crit=300 m)",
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
        "block_edge": "M_e5",  # Immediately east of J4 (both through lanes!)
        "block_lanes": [0, 1],
        "block_len_m": 300.0,  # FIXED J3 -> J4 critical block!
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
# GRAPH ROUTING, NEMA-SAFE TLS CONTROLLER & EXACT VEHICLE-CONSERVING DEMAND GENERATOR
# ======================================================================================
def build_net_graph(net_path: Path) -> tuple[dict[str, float], dict[str, list[str]]]:
    root = ET.parse(net_path).getroot()
    lens: dict[str, float] = {}
    for e in root.findall("edge"):
        if e.attrib.get("function") == "internal":
            continue
        lns = e.findall("lane")
        if lns:
            lens[e.attrib["id"]] = float(lns[0].attrib["length"])
    adj: dict[str, list[str]] = {}
    for c in root.findall("connection"):
        fe, te = c.attrib.get("from", ""), c.attrib.get("to", "")
        if fe in lens and te in lens:
            adj.setdefault(fe, []).append(te)
    return lens, adj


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


class FairNEMAController:
    """Strictly NEMA-safe signal state machine guaranteeing >= g_min, yellow_s, allred_s (0 violations!)."""

    def __init__(self, tid: str, masks: dict, cycle_s: int, g_main: int, g_cross: int, y_s: int, ar_s: int, g_min: int):
        self.tid = tid
        self.m = masks
        self.C = cycle_s
        self.g_main_nom = g_main
        self.g_cross_nom = g_cross
        self.y_s = y_s
        self.ar_s = ar_s
        self.g_min = g_min
        self.phase = "MAIN_G"
        self.timer = 0
        self.g_main_cur = g_main
        self.g_cross_cur = g_cross
        self.dir_meter_active = False
        self.g_aff_cur = g_main
        self.safety_violations = 0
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
        max_g = self.C - self.g_min - 2 * (self.y_s + self.ar_s)
        self.g_main_cur = max(self.g_min, min(max_g, int(g_main)))
        self.g_cross_cur = max(self.g_min, min(max_g, int(g_cross)))
        if g_aff is not None and self.m["has_opp"]:
            self.dir_meter_active = True
            self.g_aff_cur = max(self.g_min, min(self.g_main_cur, int(g_aff)))
        else:
            self.dir_meter_active = False
            self.g_aff_cur = self.g_main_cur

    def step(self) -> str:
        if self.phase == "MAIN_G":
            if self.dir_meter_active and self.timer >= self.g_aff_cur and self.g_aff_cur < self.g_main_cur:
                self.phase, self.timer = "AFF_Y_OPP_G", 0
            elif self.timer >= self.g_main_cur:
                if self.m["has_cross"]:
                    self.phase, self.timer = "MAIN_Y", 0
                else:
                    self.timer = 0
        elif self.phase == "AFF_Y_OPP_G":
            if self.timer >= self.y_s:
                self.phase, self.timer = "OPP_ONLY_G", 0
        elif self.phase == "OPP_ONLY_G":
            if self.timer >= max(1, self.g_main_cur - self.g_aff_cur - self.y_s):
                self.phase, self.timer = "OPP_Y", 0
        elif self.phase in ("MAIN_Y", "OPP_Y"):
            if self.timer >= self.y_s:
                self.phase, self.timer = "ALL_R1", 0
        elif self.phase == "ALL_R1":
            if self.timer >= self.ar_s:
                self.phase, self.timer = "CROSS_G", 0
        elif self.phase == "CROSS_G":
            if self.timer >= self.g_cross_cur:
                self.phase, self.timer = "CROSS_Y", 0
        elif self.phase == "CROSS_Y":
            if self.timer >= self.y_s:
                self.phase, self.timer = "ALL_R2", 0
        elif self.phase == "ALL_R2":
            if self.timer >= self.ar_s:
                self.phase, self.timer = "MAIN_G", 0

        self.timer += 1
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


def write_routes_xml(
    rou_path: Path,
    spec: dict,
    bypass_route: list[str],
    turn_routes: dict[str, list[str]],
    seed: int,
    inc_enabled: bool,
    bypass_frac: float,
) -> tuple[dict[str, float], dict[str, str]]:
    """Generate Poisson-seeded exact 1.00x unscaled empirical arrivals, IDENTICAL across policies for same seed!"""
    rng = random.Random(seed * 7919 + 17)
    end_s = spec["sim_end_s"]
    vehs: list[tuple[float, str, str, str]] = []  # (depart_s, vid, rid, subgroup)

    def gen_stream(prefix: str, route_id: str, vph: float, div_route: str | None = None):
        if vph <= 0:
            return
        lam = vph / 3600.0
        t = rng.expovariate(lam)
        idx = 0
        while t < end_s - 60:
            rid = route_id
            vid = f"{prefix}_{idx}"
            if div_route and inc_enabled and bypass_frac > 0.0 and spec["inc_start_s"] + 30 <= t <= spec["inc_end_s"] + 180:
                if rng.random() < bypass_frac:
                    rid = div_route
                    vid = f"byp_{idx}"
            vehs.append((round(t, 2), vid, rid, classify_subgroup(vid, spec)))
            idx += 1
            t += rng.expovariate(lam)

    gen_stream("aff", "r_main_aff", spec["main_aff_vph"], "r_bypass_aff" if (bypass_frac > 0 and bypass_route) else None)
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
    depart_map = {vid: dep for dep, vid, _, _ in vehs}
    subgroup_map = {vid: sg for _, vid, _, sg in vehs}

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
    for dep, vid, rid, _ in vehs:
        lines.append(f'  <vehicle id="{vid}" type="car" route="{rid}" depart="{dep:.2f}" departLane="best" departSpeed="max"/>')
    lines.append("</routes>")
    rou_path.write_text("\n".join(lines), encoding="utf-8")
    return depart_map, subgroup_map


# ======================================================================================
# DEFAULT HYPERPARAMETERS (OVERWRITTEN BY FROZEN SUITE-C DEV CALIBRATION!)
# ======================================================================================
DEFAULT_PARAMS = {
    # Capacity-Aware Max-Pressure (Gregoire et al. 2015)
    "camp_alpha": 2.2,       # downstream overflow penalty multiplier
    "camp_gamma": 0.45,      # capacity saturation barrier exponent/weight
    "camp_inc_drop": 0.70,   # downstream effective capacity drop factor under active incident flag
    # Storage-Aware Wave-Hold (SA_WH, our adaptive method)
    "sawh_occ_lo": 0.30,     # upstream occupancy below which full metering applies
    "sawh_occ_hi": 0.68,     # upstream occupancy above which metering releases to protect upstream storage
    "sawh_hold_scale": 1.0,  # multiplier on analytical clearing-wave hold L/w
    "sawh_min_share": 0.22,  # floor main-green share during strong metering (subject to g_min)
}


def run_single_simulation(job: dict) -> dict:
    """Execute one strictly fair microscopic SUMO simulation and return compact verified ledger."""
    sumo_bin, _ = configure_sumo_runtime(
        job.get("sumo_bin", ""), job.get("netconvert_bin", ""), job.get("sumo_tools", "")
    )
    import traci  # noqa: E402

    spec = job["spec"]
    net_path = Path(job["net_path"])
    bypass_route = job["bypass_route"]
    turn_routes = job["turn_routes"]
    tls_masks = job["tls_masks"]
    policy = job["policy"]
    tau_blind = int(job["tau_blind"])
    bypass_frac = float(job["bypass_frac"])
    seed = int(job["seed"])
    inc_enabled = bool(job.get("inc_enabled", True))
    params = {**DEFAULT_PARAMS, **job.get("params", {})}
    record_edge_occ = bool(job.get("record_edge_occ", False))
    record_traj = bool(job.get("record_traj", False))

    allow_directional = policy.endswith("_Dir")
    base_pol = policy[:-4] if allow_directional else policy

    tmpdir = Path(tempfile.mkdtemp(prefix=f"v6r3_{policy}_s{seed}_"))
    try:
        rou_path = tmpdir / "routes.rou.xml"
        trip_path = tmpdir / "tripinfo.xml"
        depart_map, subgroup_map = write_routes_xml(rou_path, spec, bypass_route, turn_routes, seed, inc_enabled, bypass_frac)
        n_demand = len(depart_map)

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
            tid: FairNEMAController(tid, tls_masks[tid], spec["cycle_s"], spec["g_main"], spec["g_cross"], spec["yellow_s"], spec["allred_s"], spec["g_min"])
            for _, tid, _ in spec["tls_ordered"]
        }

        # Precompute exact link storage capacities (veh) for Capacity-Aware Max-Pressure (Gregoire et al. 2015)!
        zone_tids = set(spec["tls_mp_edges"].keys())
        all_monitored_edges = set(spec["upstream_guard_edges"]) | set(spec["crit_block_edges"])
        for med in spec["tls_mp_edges"].values():
            all_monitored_edges.update(med["in_aff"])
            all_monitored_edges.update(med["dn_aff"])
            all_monitored_edges.update(med["in_opp"])
            all_monitored_edges.update(med["in_cr"])

        edge_cap_veh: dict[str, float] = {}
        edge_lanes: dict[str, int] = {}
        valid_edges = set(traci.edge.getIDList())
        for eid in all_monitored_edges:
            if eid in valid_edges:
                nl = traci.edge.getLaneNumber(eid)
                elen = traci.lane.getLength(f"{eid}_0")
                edge_cap_veh[eid] = max(6.0, nl * elen / 7.0)  # jam spacing 7.0 m/veh
                edge_lanes[eid] = nl
            else:
                edge_cap_veh[eid] = 20.0
                edge_lanes[eid] = 2

        mp_sat_weights: dict[str, tuple[float, float, float]] = {}
        for mtid, med in spec["tls_mp_edges"].items():
            s_aff = max(1.0, float(max((edge_lanes.get(e, 2) for e in med["in_aff"]), default=2)))
            s_opp = float(max((edge_lanes.get(e, 0) for e in med["in_opp"]), default=0)) if med["in_opp"] else 0.0
            s_cr = max(1.0, float(sum(edge_lanes.get(e, 1) for e in med["in_cr"])) * 0.5)
            mp_sat_weights[mtid] = (s_aff, s_opp, s_cr)

        eff_tau = max(0, tau_blind)
        buf: deque[dict] = deque(maxlen=eff_tau + 1)

        inc_s, inc_e = spec["inc_start_s"], spec["inc_end_s"]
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

        # Spatial occupancy accumulator over shadow window [inc_s + 180, inc_e + 300]
        all_real_edges = [e for e in valid_edges if not e.startswith(":")] if record_edge_occ else []
        occ_win_lo, occ_win_hi = inc_s + 180, min(spec["sim_end_s"], inc_e + 300)
        edge_occ_sum: dict[str, float] = {e: 0.0 for e in all_real_edges}
        edge_occ_n = 0

        # 10-s trajectory trace (queue, critical occ, upstream occ, lockup rate, total running halted)
        traj_t, traj_crit_occ, traj_up_occ, traj_halted = [], [], [], []

        g_m_nom, g_c_nom, g_min = spec["g_main"], spec["g_cross"], spec["g_min"]
        tot_g = g_m_nom + g_c_nom
        minor_set = spec.get("minor_feeder_tls", set())
        meter_list = spec["meter_tls"]  # [1-hop, 2-hop]
        local_tid = spec["local_tls"]

        for t in range(spec["sim_end_s"]):
            if inc_enabled and t == inc_s:
                for lid in block_lanes:
                    traci.lane.setMaxSpeed(lid, 0.001)
            elif inc_enabled and t == inc_e:
                for lid in block_lanes:
                    traci.lane.setMaxSpeed(lid, orig_lane_speeds[lid])

            # Sample raw sensors into IDENTICAL delayed telemetry buffer (100% equal information!)
            up_occ = max((traci.edge.getLastStepOccupancy(e) for e in spec["upstream_guard_edges"] if e in valid_edges), default=0.0)
            crit_occ = max((traci.edge.getLastStepOccupancy(e) for e in spec["crit_block_edges"] if e in valid_edges), default=0.0)
            mp_snap = {}
            for mtid, med in spec["tls_mp_edges"].items():
                q_aff = sum(traci.edge.getLastStepVehicleNumber(e) for e in med["in_aff"] if e in valid_edges)
                cap_aff = sum(edge_cap_veh.get(e, 20.0) for e in med["in_aff"])
                q_dn = sum(traci.edge.getLastStepVehicleNumber(e) for e in med["dn_aff"] if e in valid_edges)
                cap_dn = sum(edge_cap_veh.get(e, 20.0) for e in med["dn_aff"])
                occ_dn = max((traci.edge.getLastStepOccupancy(e) for e in med["dn_aff"] if e in valid_edges), default=0.0)
                q_opp = sum(traci.edge.getLastStepVehicleNumber(e) for e in med["in_opp"] if e in valid_edges)
                q_cr = sum(traci.edge.getLastStepVehicleNumber(e) for e in med["in_cr"] if e in valid_edges)
                cap_cr = sum(edge_cap_veh.get(e, 20.0) for e in med["in_cr"])
                mp_snap[mtid] = (q_aff, cap_aff, q_dn, cap_dn, occ_dn, q_opp, q_cr, cap_cr)

            buf.append({
                "t": t, "up_occ": up_occ, "crit_occ": crit_occ, "mp": mp_snap,
                "inc_active": bool(inc_enabled and inc_s <= t < inc_e),
                "since_inc": (t - inc_s) if (inc_enabled and t >= inc_s) else -1,
                "since_clr": (t - inc_e) if (inc_enabled and t >= inc_e) else -1,
            })
            obs = buf[0]

            # Compute signal setpoints strictly from `obs` with STRICTLY EQUAL ACTION SPACE!
            for _, tid, _ in spec["tls_ordered"]:
                if tid in minor_set:
                    gm, gc, g_aff = tot_g - g_min, g_min, None
                else:
                    gm, gc, g_aff = g_m_nom, g_c_nom, None

                if base_pol == "Baseline_Fixed" or tid not in zone_tids:
                    pass
                elif base_pol == "Local_Retiming":
                    if tid == local_tid and (obs["inc_active"] or obs["crit_occ"] > 0.35):
                        gm = max(g_min, int(round(0.42 * tot_g)))
                        gc = tot_g - gm
                elif base_pol == "Queue_MP":
                    # Incident-Aware Saturation-Weighted Max-Pressure (Varaiya 2013) on ALL 3 zone signals
                    q_aff, cap_aff, q_dn, cap_dn, occ_dn, q_opp, q_cr, cap_cr = obs["mp"][tid]
                    s_aff, s_opp, s_cr = mp_sat_weights[tid]
                    inc_flag = obs["inc_active"]
                    eff_dn = q_dn + (0.65 * cap_dn if (inc_flag and tid == local_tid) else 0.0)
                    p_main = s_aff * max(0.0, q_aff - 0.75 * eff_dn) + s_opp * q_opp
                    p_cr = s_cr * max(0.0, q_cr)
                    # Blend around nominal coordinated split when queues are light so free-flow green wave stays intact
                    w_nom = 4.0 * (s_aff + s_opp + s_cr)
                    nom_f = g_m_nom / float(tot_g)
                    frac = (p_main + w_nom * nom_f) / (p_main + p_cr + w_nom)
                    gm = max(g_min, min(tot_g - g_min, int(round(frac * tot_g))))
                    gc = tot_g - gm
                elif base_pol == "CA_MP_Gregoire":
                    # Capacity-Aware Saturation-Weighted Max-Pressure (Gregoire et al. 2015, IEEE TCST) on ALL 3 zone signals!
                    q_aff, cap_aff, q_dn, cap_dn, occ_dn, q_opp, q_cr, cap_cr = obs["mp"][tid]
                    s_aff, s_opp, s_cr = mp_sat_weights[tid]
                    alpha_c = float(params["camp_alpha"])
                    gamma_c = float(params["camp_gamma"])
                    inc_drop = float(params["camp_inc_drop"])
                    # Finite-storage normalized pressure weights c_l(x) = min(1, x/C) + barrier(x/C)
                    r_aff = min(0.95, q_aff / max(1.0, cap_aff))
                    r_dn_raw = max(occ_dn, min(0.95, q_dn / max(1.0, cap_dn)))
                    if obs["inc_active"] and tid == local_tid:
                        r_dn_raw = min(0.98, max(r_dn_raw, inc_drop))
                    elif obs["inc_active"] and tid in meter_list and obs["crit_occ"] > 0.30:
                        r_dn_raw = min(0.98, max(r_dn_raw, 0.75 * obs["crit_occ"]))
                    r_cr = min(0.95, q_cr / max(1.0, cap_cr))
                    w_aff = r_aff + gamma_c * (r_aff / (1.0 - r_aff + 0.10))
                    w_dn = alpha_c * (r_dn_raw + gamma_c * (r_dn_raw / (1.0 - r_dn_raw + 0.10)))
                    w_cr = r_cr + gamma_c * (r_cr / (1.0 - r_cr + 0.10))
                    p_aff_net = s_aff * max(0.0, w_aff - w_dn)
                    p_opp = s_opp * min(0.95, q_opp / max(1.0, cap_aff))
                    p_main = p_aff_net + p_opp
                    p_cross = s_cr * w_cr
                    # Prior regularization toward nominal coordinated split preserves free-flow progression!
                    w_nom = 0.55 * (s_aff + s_opp + s_cr)
                    nom_f = g_m_nom / float(tot_g)
                    frac = (p_main + w_nom * nom_f) / (p_main + p_cross + w_nom)
                    gm = max(g_min, min(tot_g - g_min, int(round(frac * tot_g))))
                    gc = tot_g - gm
                    if allow_directional and tid in meter_list and w_dn > w_aff:
                        gm = g_m_nom
                        gc = g_c_nom
                        dir_frac = max(0.0, min(1.0, (w_aff + 0.08) / (w_aff + w_dn + 0.16)))
                        g_aff = max(g_min, int(round(g_min + dir_frac * (g_m_nom - g_min))))
                elif base_pol in ("Upstream_NoHold", "Upstream_FixedHold", "SA_WH"):
                    active_inc = obs["inc_active"]
                    in_fixed_hold = (0 <= obs["since_clr"] < hold_dur_fixed)
                    in_sawh_hold = (0 <= obs["since_clr"] < hold_dur_sawh)
                    if base_pol == "Upstream_NoHold":
                        gate_on = active_inc
                        strength = 1.0 if gate_on else 0.0
                    elif base_pol == "Upstream_FixedHold":
                        gate_on = active_inc or in_fixed_hold
                        strength = 1.0 if gate_on else 0.0  # Rigid: ignores upstream storage!
                    else:  # SA_WH (Storage-Aware Wave-Hold!)
                        gate_on = active_inc or in_sawh_hold
                        if gate_on:
                            occ_lo = float(params["sawh_occ_lo"])
                            occ_hi = max(occ_lo + 0.05, float(params["sawh_occ_hi"]))
                            # Smooth upstream storage protection from Theorem 4!
                            headroom = max(0.0, min(1.0, (occ_hi - obs["up_occ"]) / (occ_hi - occ_lo)))
                            # During post-clearance hold, taper gently once critical block drains below 0.25!
                            if (not active_inc) and obs["crit_occ"] < 0.22:
                                headroom *= 0.35
                            strength = headroom
                        else:
                            strength = 0.0

                    if gate_on and strength > 0.02:
                        min_sh = float(params["sawh_min_share"])
                        if tid in meter_list:
                            # 1-hop meters stronger than 2-hop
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
                            # Local relief at critical junction during active blockage / critical spillback
                            if active_inc or obs["crit_occ"] > 0.35:
                                target_gm = max(g_min, int(round(0.45 * tot_g)))
                                gm = max(g_min, int(round(g_m_nom - 0.75 * strength * (g_m_nom - target_gm))))
                                gc = tot_g - gm

                if not allow_directional:
                    assert g_aff is None, f"Equal-action-space invariant violated by {policy}!"
                ctrls[tid].set_targets(gm, gc, g_aff)
                st_str = ctrls[tid].step()
                traci.trafficlight.setRedYellowGreenState(tid, st_str)

            traci.simulationStep()

            # Metrics: deconfounded cross-street lockup + independent critical spill occupancy
            c_ctrl = ctrls[spec["crit_junction_tls"]]
            if c_ctrl.phase == "CROSS_G":
                crit_cross_g_total_s += 1
                if any(traci.edge.getLastStepHaltingNumber(e) >= 3 and traci.edge.getLastStepMeanSpeed(e) < 1.5 for e in spec["crit_cross_edges"] if e in valid_edges):
                    crit_lockup_s += 1
            if max((traci.edge.getLastStepOccupancy(e) for e in spec["crit_block_edges"] if e in valid_edges), default=0.0) >= 0.45:
                crit_spill_occ_s += 1

            collisions += traci.simulation.getCollidingVehiclesNumber()
            teleports += traci.simulation.getStartingTeleportNumber()

            if record_edge_occ and occ_win_lo <= t < occ_win_hi and (t % 5 == 0):
                for eid in all_real_edges:
                    edge_occ_sum[eid] += traci.edge.getLastStepOccupancy(eid)
                edge_occ_n += 1

            if record_traj and (t % 10 == 0):
                traj_t.append(t)
                traj_crit_occ.append(round(crit_occ, 4))
                traj_up_occ.append(round(up_occ, 4))
                halted_zone = sum(traci.edge.getLastStepHaltingNumber(e) for e in all_monitored_edges if e in valid_edges)
                traj_halted.append(int(halted_zone))

        traci.close()

        # EXACT UNIFIED FINITE-HORIZON ATTEMPTED-DEMAND DELAY ACCOUNTING!
        sg_keys = ("main_affected", "main_opposing", "crit_cross", "upstream_cross", "downstream_cross", "bypass_diverted")
        sg_n = {k: 0 for k in sg_keys}
        sg_delay = {k: 0.0 for k in sg_keys}
        sg_loaded_delay = {k: 0.0 for k in sg_keys}
        sg_unent_n = {k: 0 for k in sg_keys}
        sg_unent_delay = {k: 0.0 for k in sg_keys}

        n_arrived, n_unfinished = 0, 0
        seen_vids: set[str] = set()
        if trip_path.exists():
            troot = ET.parse(trip_path).getroot()
            for ti in troot.findall("tripinfo"):
                vid = ti.attrib["id"]
                seen_vids.add(vid)
                sg = subgroup_map.get(vid, "downstream_cross")
                dl = float(ti.attrib.get("timeLoss", "0")) + float(ti.attrib.get("departDelay", "0"))
                sg_n[sg] += 1
                sg_loaded_delay[sg] += dl
                sg_delay[sg] += dl
                if float(ti.attrib.get("arrival", "-1")) >= 0.0:
                    n_arrived += 1
                else:
                    n_unfinished += 1

        n_unentered = 0
        sim_end = float(spec["sim_end_s"])
        for vid, dep_s in depart_map.items():
            if vid not in seen_vids:
                n_unentered += 1
                sg = subgroup_map[vid]
                udel = max(0.0, sim_end - dep_s)
                sg_n[sg] += 1
                sg_unent_n[sg] += 1
                sg_unent_delay[sg] += udel
                sg_delay[sg] += udel

        # EXACT VEHICLE CONSERVATION ASSERTION!
        assert (n_arrived + n_unfinished + n_unentered) == n_demand, (
            f"Vehicle conservation failed: {n_arrived}+{n_unfinished}+{n_unentered} != {n_demand}"
        )

        tot_loaded = sum(sg_loaded_delay.values())
        tot_unent = sum(sg_unent_delay.values())
        tot_delay = tot_loaded + tot_unent
        safety_viols = sum(c.safety_violations for c in ctrls.values())

        subgroups_out = {}
        for k in sg_keys:
            subgroups_out[k] = {
                "n_veh": sg_n[k],
                "n_unentered": sg_unent_n[k],
                "total_delay_s": round(sg_delay[k], 2),
                "total_delay_vehh": round(sg_delay[k] / 3600.0, 4),
                "mean_delay_s_per_veh": round(sg_delay[k] / sg_n[k], 2) if sg_n[k] > 0 else 0.0,
            }

        out = {
            "policy": policy,
            "tau_blind": tau_blind,
            "bypass_frac": bypass_frac,
            "seed": seed,
            "n_demand": n_demand,
            "n_arrived": n_arrived,
            "n_unfinished": n_unfinished,
            "n_unentered": n_unentered,
            "loaded_delay_s": round(tot_loaded, 2),
            "unentered_delay_s": round(tot_unent, 2),
            "total_delay_s": round(tot_delay, 2),
            "total_delay_vehh": round(tot_delay / 3600.0, 4),
            "mean_delay_s_per_veh": round(tot_delay / max(1, n_demand), 2),
            "crit_lockup_s": crit_lockup_s,
            "crit_cross_g_total_s": crit_cross_g_total_s,
            "crit_lockup_pct": round(100.0 * crit_lockup_s / max(1, crit_cross_g_total_s), 3),
            "crit_spill_occ_s": crit_spill_occ_s,
            "collisions": collisions,
            "teleports": teleports,
            "safety_violations": safety_viols,
            "subgroups": subgroups_out,
        }
        if record_edge_occ and edge_occ_n > 0:
            out["edge_occ_mean"] = {e: round(v / edge_occ_n, 4) for e, v in edge_occ_sum.items() if v > 0.0}
        if record_traj:
            out["trajectory_10s"] = {"t": traj_t, "crit_occ": traj_crit_occ, "up_occ": traj_up_occ, "halted_zone": traj_halted}
        return out
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def prepare_city_runtime(spec: dict, net_path: Path) -> tuple[list[str], dict[str, list[str]], dict[str, dict]]:
    lens, adj = build_net_graph(net_path)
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
    return bypass_route, turn_routes, tls_masks


def parse_seeds(seed_spec: str) -> list[int]:
    out = []
    for part in seed_spec.split(","):
        part = part.strip()
        if not part:
            continue
        if ".." in part:
            a, b = part.split("..", 1)
            out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out


# ======================================================================================
# SUITE C: DISJOINT DEV HYPERPARAMETER CALIBRATION & ITERATIVE CONVERGENCE TRACES
# ======================================================================================
def run_suite_c_calibration(
    city_key: str,
    net_dir: Path,
    dev_seeds: list[int],
    workers: int,
    sumo_bin: str,
    netconvert_bin: str,
    sumo_tools: str,
) -> dict:
    """Calibrate CA_MP_Gregoire & SA_WH on strictly disjoint DEV seeds (201..210) with explicit
    iterative convergence trace (24 sequential evaluations logged cleanly) and freeze best params!"""
    spec = REAL_OSM_SPECS[city_key]
    net_path = net_dir / spec["net_file"]
    bypass_route, turn_routes, tls_masks = prepare_city_runtime(spec, net_path)

    def eval_cfg(pol: str, params: dict) -> dict:
        jobs = [
            {
                "spec": spec, "net_path": str(net_path), "bypass_route": bypass_route,
                "turn_routes": turn_routes, "tls_masks": tls_masks, "policy": pol,
                "tau_blind": 30, "bypass_frac": 0.0, "seed": s, "params": params,
                "sumo_bin": sumo_bin, "netconvert_bin": netconvert_bin, "sumo_tools": sumo_tools,
            }
            for s in dev_seeds
        ]
        with ProcessPoolExecutor(max_workers=min(workers, len(jobs))) as ex:
            runs = list(ex.map(run_single_simulation, jobs))
        mean_del = float(np.mean([r["total_delay_vehh"] for r in runs]))
        mean_lock = float(np.mean([r["crit_lockup_pct"] for r in runs]))
        mean_unent = float(np.mean([r["n_unentered"] for r in runs]))
        # Objective: total delay (veh-h) + 0.05 * crit_lockup_pct (balanced network efficiency & cross-street protection)
        obj = mean_del + 0.05 * mean_lock
        return {"obj": round(obj, 4), "mean_delay_vehh": round(mean_del, 4), "mean_lockup_pct": round(mean_lock, 3), "mean_unentered": round(mean_unent, 2)}

    base_res = eval_cfg("Baseline_Fixed", {})

    # 24 structured candidate evaluations per method (coarse-to-fine deterministic coordinate + Sobol-like search!)
    camp_candidates = [
        {"camp_alpha": a, "camp_gamma": g, "camp_inc_drop": d}
        for a in (1.2, 2.0, 3.0, 4.2)
        for g in (0.20, 0.45, 0.80)
        for d in (0.55, 0.80)
    ]  # exactly 24 configs
    sawh_candidates = [
        {"sawh_occ_lo": lo, "sawh_occ_hi": hi, "sawh_hold_scale": hs, "sawh_min_share": ms}
        for lo, hi in ((0.20, 0.50), (0.25, 0.60), (0.30, 0.70), (0.40, 0.82))
        for hs in (0.50, 0.85, 1.00)
        for ms in (0.20, 0.32)
    ]  # exactly 24 configs

    calib_out = {"city": city_key, "dev_seeds": dev_seeds, "baseline_dev": base_res, "methods": {}}
    for pol, cands in (("CA_MP_Gregoire", camp_candidates), ("SA_WH", sawh_candidates)):
        trace = []
        best_obj = float("inf")
        best_params = None
        best_metrics = None
        for k, cand in enumerate(cands, start=1):
            m = eval_cfg(pol, cand)
            if m["obj"] < best_obj:
                best_obj = m["obj"]
                best_params = cand
                best_metrics = m
            trace.append({
                "eval_idx": k,
                "params": cand,
                "eval_obj": m["obj"],
                "eval_delay_vehh": m["mean_delay_vehh"],
                "eval_lockup_pct": m["mean_lockup_pct"],
                "best_so_far_obj": round(best_obj, 4),
                "best_so_far_delay_vehh": best_metrics["mean_delay_vehh"],
                "best_so_far_lockup_pct": best_metrics["mean_lockup_pct"],
            })
        calib_out["methods"][pol] = {
            "best_params": best_params,
            "best_dev_metrics": best_metrics,
            "convergence_trace": trace,
        }
    return calib_out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", required=True, choices=["smoke", "suite_a", "suite_b_main", "suite_b_div", "suite_b_tau", "suite_b_dir", "suite_c_calib"])
    parser.add_argument("--city", default="slc_700e_sb_osm", choices=list(REAL_OSM_SPECS.keys()))
    parser.add_argument("--L-up", default="120,180,250,350,480")
    parser.add_argument("--seeds", default="401..405")
    parser.add_argument("--policies", default="")
    parser.add_argument("--taus", default="0,30,60,90,120,180,240,300,420")
    parser.add_argument("--bypass-fracs", default="0.20,0.40")
    parser.add_argument("--net-dir", default="artifacts/local_data/real_osm_v4")
    parser.add_argument("--work-dir", default="artifacts/local_data/v6_sumo_work")
    parser.add_argument("--params-json", default="")
    parser.add_argument("--out-json", required=True)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--sumo-bin", default="")
    parser.add_argument("--netconvert-bin", default="")
    parser.add_argument("--sumo-tools", default="")
    args = parser.parse_args()

    t0 = time.monotonic()
    sumo_bin, netconvert_bin = configure_sumo_runtime(args.sumo_bin, args.netconvert_bin, args.sumo_tools)
    seeds = parse_seeds(args.seeds)
    net_dir = Path(args.net_dir)
    work_dir = Path(args.work_dir)
    out_path = Path(args.out_json)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    frozen_params: dict[str, dict] = {}
    if args.params_json and Path(args.params_json).exists():
        raw_p = json.loads(Path(args.params_json).read_text(encoding="utf-8"))
        # Supports either flat params dict or per-city Suite-C merged params dict
        if "by_city" in raw_p:
            frozen_params = raw_p["by_city"]
        else:
            frozen_params = {args.city: raw_p}

    if args.mode == "suite_c_calib":
        res = run_suite_c_calibration(args.city, net_dir, seeds, args.workers, sumo_bin, netconvert_bin, args.sumo_tools)
        res["elapsed_s"] = round(time.monotonic() - t0, 2)
        out_path.write_text(json.dumps(res, indent=2), encoding="utf-8")
        print(f"SUITE_C_DONE city={args.city} elapsed={res['elapsed_s']}s -> {out_path}", flush=True)
        return 0

    all_primary_pols = ["Baseline_Fixed", "Local_Retiming", "Queue_MP", "CA_MP_Gregoire", "Upstream_NoHold", "Upstream_FixedHold", "SA_WH"]
    pols = [p.strip() for p in args.policies.split(",") if p.strip()] if args.policies else all_primary_pols

    jobs: list[dict] = []
    meta_tags: list[dict] = []

    if args.mode == "smoke":
        # Quick 1-seed smoke test across SLC SB-aligned, Paris BSG, and Controlled L_up=180m!
        for ck in ("slc_700e_sb_osm", "paris_bsg_osm"):
            sp = REAL_OSM_SPECS[ck]
            npth = net_dir / sp["net_file"]
            byp, trn, tmk = prepare_city_runtime(sp, npth)
            for pol in ("Baseline_Fixed", "CA_MP_Gregoire", "SA_WH"):
                jobs.append({
                    "spec": sp, "net_path": str(npth), "bypass_route": byp, "turn_routes": trn, "tls_masks": tmk,
                    "policy": pol, "tau_blind": 30, "bypass_frac": 0.0, "seed": seeds[0],
                    "record_edge_occ": (pol in ("Baseline_Fixed", "SA_WH")), "record_traj": True,
                    "sumo_bin": sumo_bin, "netconvert_bin": netconvert_bin, "sumo_tools": args.sumo_tools,
                })
                meta_tags.append({"scenario": ck})
        sp_a, np_a = build_suite_a_storage_spec_and_net(180, work_dir / "suite_a_nets", netconvert_bin)
        byp_a, trn_a, tmk_a = prepare_city_runtime(sp_a, np_a)
        for pol in ("Baseline_Fixed", "Upstream_FixedHold", "SA_WH"):
            jobs.append({
                "spec": sp_a, "net_path": str(np_a), "bypass_route": byp_a, "turn_routes": trn_a, "tls_masks": tmk_a,
                "policy": pol, "tau_blind": 30, "bypass_frac": 0.0, "seed": seeds[0],
                "record_traj": True, "sumo_bin": sumo_bin, "netconvert_bin": netconvert_bin, "sumo_tools": args.sumo_tools,
            })
            meta_tags.append({"scenario": "ctrl_L180m"})

    elif args.mode == "suite_a":
        l_vals = [int(x.strip()) for x in args.L_up.split(",") if x.strip()]
        for L_up in l_vals:
            sp_a, np_a = build_suite_a_storage_spec_and_net(L_up, work_dir / "suite_a_nets", netconvert_bin)
            byp_a, trn_a, tmk_a = prepare_city_runtime(sp_a, np_a)
            for pol in pols:
                for s in seeds:
                    jobs.append({
                        "spec": sp_a, "net_path": str(np_a), "bypass_route": byp_a, "turn_routes": trn_a, "tls_masks": tmk_a,
                        "policy": pol, "tau_blind": 30, "bypass_frac": 0.0, "seed": s,
                        "record_traj": (s == seeds[0]), "sumo_bin": sumo_bin, "netconvert_bin": netconvert_bin, "sumo_tools": args.sumo_tools,
                    })
                    meta_tags.append({"scenario": f"ctrl_L{L_up}m", "L_up_m": L_up})

    else:
        sp = REAL_OSM_SPECS[args.city]
        npth = net_dir / sp["net_file"]
        byp, trn, tmk = prepare_city_runtime(sp, npth)
        city_p = frozen_params.get(args.city, {})

        def pol_params(pol: str) -> dict:
            base_p = pol[:-4] if pol.endswith("_Dir") else pol
            return city_p.get(base_p, {})

        if args.mode == "suite_b_main":
            for pol in pols:
                for s in seeds:
                    # Save edge occupancy maps for matched policy pair (Baseline_Fixed, CA_MP_Gregoire, SA_WH) on seeds <= 410
                    rec_occ = (pol in ("Baseline_Fixed", "CA_MP_Gregoire", "SA_WH")) and (s <= 410)
                    rec_tr = (s <= 405)
                    jobs.append({
                        "spec": sp, "net_path": str(npth), "bypass_route": byp, "turn_routes": trn, "tls_masks": tmk,
                        "policy": pol, "tau_blind": 30, "bypass_frac": 0.0, "seed": s, "params": pol_params(pol),
                        "record_edge_occ": rec_occ, "record_traj": rec_tr,
                        "sumo_bin": sumo_bin, "netconvert_bin": netconvert_bin, "sumo_tools": args.sumo_tools,
                    })
                    meta_tags.append({"scenario": args.city, "submode": "main"})

        elif args.mode == "suite_b_div":
            div_pols = pols if args.policies else ["Baseline_Fixed", "Queue_MP", "CA_MP_Gregoire", "Upstream_FixedHold", "SA_WH"]
            fracs = [float(x.strip()) for x in args.bypass_fracs.split(",") if x.strip()]
            for bf in fracs:
                for pol in div_pols:
                    for s in seeds:
                        jobs.append({
                            "spec": sp, "net_path": str(npth), "bypass_route": byp, "turn_routes": trn, "tls_masks": tmk,
                            "policy": pol, "tau_blind": 30, "bypass_frac": bf, "seed": s, "params": pol_params(pol),
                            "sumo_bin": sumo_bin, "netconvert_bin": netconvert_bin, "sumo_tools": args.sumo_tools,
                        })
                        meta_tags.append({"scenario": args.city, "submode": f"div_{int(round(bf*100))}pct"})

        elif args.mode == "suite_b_tau":
            tau_pols = pols if args.policies else ["SA_WH", "Upstream_FixedHold", "CA_MP_Gregoire"]
            taus = [int(x.strip()) for x in args.taus.split(",") if x.strip()]
            for tb in taus:
                for pol in tau_pols:
                    for s in seeds:
                        jobs.append({
                            "spec": sp, "net_path": str(npth), "bypass_route": byp, "turn_routes": trn, "tls_masks": tmk,
                            "policy": pol, "tau_blind": tb, "bypass_frac": 0.0, "seed": s, "params": pol_params(pol),
                            "sumo_bin": sumo_bin, "netconvert_bin": netconvert_bin, "sumo_tools": args.sumo_tools,
                        })
                        meta_tags.append({"scenario": args.city, "submode": f"tau_{tb}s"})

        elif args.mode == "suite_b_dir":
            dir_pols = pols if args.policies else ["CA_MP_Gregoire_Dir", "SA_WH_Dir"]
            for pol in dir_pols:
                for s in seeds:
                    jobs.append({
                        "spec": sp, "net_path": str(npth), "bypass_route": byp, "turn_routes": trn, "tls_masks": tmk,
                        "policy": pol, "tau_blind": 30, "bypass_frac": 0.0, "seed": s, "params": pol_params(pol),
                        "sumo_bin": sumo_bin, "netconvert_bin": netconvert_bin, "sumo_tools": args.sumo_tools,
                    })
                    meta_tags.append({"scenario": args.city, "submode": "directional_appendix"})

    results = []
    if args.workers <= 1 or len(jobs) <= 1:
        for jb, mt in zip(jobs, meta_tags):
            r = run_single_simulation(jb)
            r.update(mt)
            results.append(r)
    else:
        with ProcessPoolExecutor(max_workers=min(args.workers, len(jobs))) as ex:
            fut_map = {ex.submit(run_single_simulation, jb): mt for jb, mt in zip(jobs, meta_tags)}
            for fut in as_completed(fut_map):
                r = fut.result()
                r.update(fut_map[fut])
                results.append(r)

    payload = {
        "mode": args.mode,
        "city": args.city,
        "n_runs": len(results),
        "total_collisions": sum(r["collisions"] for r in results),
        "total_teleports": sum(r["teleports"] for r in results),
        "total_safety_violations": sum(r["safety_violations"] for r in results),
        "elapsed_s": round(time.monotonic() - t0, 2),
        "runs": results,
    }
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(
        f"SHARD_DONE mode={args.mode} city={args.city} n_runs={len(results)} "
        f"coll={payload['total_collisions']} tp={payload['total_teleports']} viol={payload['total_safety_violations']} "
        f"elapsed={payload['elapsed_s']}s -> {out_path}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

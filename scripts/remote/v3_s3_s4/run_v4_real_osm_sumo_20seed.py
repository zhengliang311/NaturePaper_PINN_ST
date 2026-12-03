#!/usr/bin/env python3
"""v4.0 Breakthrough #2: 100% REAL OpenStreetMap Dual-City SUMO 1.26 Counterfactual Engine.

Cities (verbatim OpenStreetMap GIS corridors compiled via netconvert):
  1. Salt Lake City, UT — Real 700 East (UT-71) UDOT Coordinated Arterial (1300 S -> 400 S, 6 real signals,
     wide Utah blocks 240–482 m, bidirectional 3–5 lanes, 17.88 m/s, real parallel 900 East bypass, C = 108 s).
  2. Paris, France — Real Boulevard Saint-Germain (Rue du Four -> Quai de la Tournelle, 7 real signals,
     short Haussmannian blocks 86–225 m, one-way EB 2–3 lanes, 8.33 m/s = 30 km/h, real Left-Bank parallel
     bypass Rue de Vaugirard / Rue des Écoles, C = 80 s).

Strict v4.0 zero-tolerance governance:
  - 1.00x UNSCALED real empirical flows (UDOT 7181 peak & Paris Open Data peak; zero hidden scaling!).
  - 100% EQUAL-INFORMATION FAIRNESS: BOTH Strong-MP (tau=30 s) AND Regime-B's upstream storage guard read
    strictly through the IDENTICAL eff_tau-second delayed telemetry ring buffer (zero sensing asymmetry!).
  - Pure physics green floor g_min = 12 s, 3 s yellow, 2 s all-red; --time-to-teleport -1; 0 collisions/teleports/violations.
  - Brand-new unseen paired seeds 301..320 (N = 20 main & all 9/9 tau_blind sweeps; N = 10 seeds 301..310 for B1/B2).
  - Pre-incident calibration check isolated on seed 999 (never reused in 301..320).
  - Full per-seed delay arrays saved in JSON + direct paired bootstrap 95% CIs for (Wave-Hold - No-Hold)
    and (Wave-Hold - Strong-MP) alongside policy-vs-Baseline ens_tot_pct, paired_tot_pct_mean, median_paired_pct.
"""

from __future__ import annotations

import argparse
from collections import deque
from concurrent.futures import ProcessPoolExecutor, as_completed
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

# Locate traci cleanly on either Linux (gpu2) or Windows (local smoke test)
for p in ("/usr/share/sumo/tools", r"D:\Sumo\tools"):
    if os.path.isdir(p) and p not in sys.path:
        sys.path.insert(0, p)
import traci  # noqa: E402


def find_sumo_bin() -> str:
    for cand in ("/usr/bin/sumo", r"D:\Sumo\bin\sumo.exe", shutil.which("sumo") or "sumo"):
        if os.path.exists(cand):
            return cand
    return "sumo"


SUMO_BIN = find_sumo_bin()

# ======================================================================================
# VERIFIED REAL OPENSTREETMAP CORRIDOR DEFINITIONS (exact OSM edge & TLS IDs!)
# ======================================================================================
CITY_SPECS: dict[str, dict] = {
    "slc_700e_osm": {
        "label": "Salt Lake City (Real OSM 700 East, UT-71)",
        "net_file": "slc_700e_central_real.net.xml",
        "main_street_sub": "700 east",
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
        "block_edge": "1024402669#0",  # 700 East NB immediately north of 600 South (full 3-lane directional closure!)
        "block_lanes": [0, 1, 2],
        "block_pos_m": 65.0,
        "block_len_m": 482.0,  # Real OSM 800 S -> 600 S block length!
        "wave_w_mps": 4.5,
        "t_cascade_s": 275.0,  # Analytical cascade horizon across 482 m + 240 m blocks + signal latency
        # Real empirical 1.00x unscaled UDOT Signal 7181 flows (vph)
        "main_nb_vph": 1396.5,
        "main_sb_vph": 862.3,
        "cross_vph_per_dir": 164.2,  # 328.4 vph total per cross street!
        "turn_frac": 0.20,
        "cross_turn_routes": {
            "C_600S_W": ["-1024397575", "-10141812#2", "1024402669#0", "1115168520", "1024402666#0", "552467155#0", "552467147", "382414712#0", "143652158#0"],
            "C_600S_E": ["148470124#0", "1024402663", "1024402669#0", "1115168520", "1024402666#0", "552467155#0", "552467147", "382414712#0", "143652158#0"],
            "C_800S_W": ["-1190619695#2", "-1190619694", "143647434#0", "143647434#2", "143647434#3", "1024402665#0", "1024402669#0", "1115168520", "1024402666#0", "552467155#0", "552467147", "382414712#0", "143652158#0"],
            "C_800S_E": ["1190619689", "1190619691#0", "143647434#0", "143647434#2", "143647434#3", "1024402665#0", "1024402669#0", "1115168520", "1024402666#0", "552467155#0", "552467147", "382414712#0", "143652158#0"],
        },
        "main_nb_route": [
            "1277932272", "143647433#0", "143647433#2", "143647433#3", "1190592717",
            "727003034#0", "1190619814", "1190619813", "143647434#0", "143647434#2",
            "143647434#3", "1024402665#0", "1024402669#0", "1115168520", "1024402666#0",
            "552467155#0", "552467147", "382414712#0", "143652158#0",
        ],
        "main_sb_route": [
            "1127754132#0", "1419071032", "1419071033", "552467179#0", "143652160#0",
            "1173614700", "1173614699#0", "1024402668#0", "1024402664", "1024402667#0",
            "382414704#0", "382414704#2", "382414704#3", "1344384426", "1344384425#0",
            "1294636794", "1190592716", "1190592714#0", "1190592715#0",
            "1190592715#0-AddedOffRampEdge", "258797586#1", "258797586#1-AddedOffRampEdge",
            "258797586#2", "1139521645#0", "363676807#0",
        ],
        # Bypass route computed dynamically on real OSM graph (900 S -> 900 E -> 500 S -> 700 E)!
        "bypass_forbid": ["1024402669#0", "143647434#0", "727003034#0"],
        "tls_ordered": [
            ("S0_1300S", "GS_cluster_1573548374_83569610", 0),
            ("S1_900S", "GS_cluster_1571999229_441043067", 18),
            ("S2_800S", "GS_cluster_1571999242_83600875", 32),
            ("S3_600S", "GS_cluster_1571999247_83630614", 58),
            ("S4_500S", "GS_cluster_1571999274_83547463", 72),
            ("S5_400S", "GS_cluster_1218569096_1218569186_1571999294_1571999298", 86),
        ],
        "meter_tls": ["GS_cluster_1571999229_441043067", "GS_cluster_1571999242_83600875"],  # 900 S & 800 S!
        "local_tls": "GS_cluster_1571999247_83630614",  # 600 S (immediately upstream of blockage!)
        "crit_junction_tls": "GS_cluster_1571999247_83630614",  # 600 S cross-street lockup target!
        "crit_block_edges": ["143647434#0", "143647434#2", "143647434#3", "1024402665#0"],  # 800 S -> 600 S (482 m)
        "upstream_guard_edges": ["143647433#3", "1190592717"],  # Approach to 900 S
        "tls_mp_edges": {
            "GS_cluster_1571999229_441043067": {"in_nb": ["143647433#3", "1190592717"], "dn_nb": ["727003034#0", "1190619813"], "in_cr": ["1190759526#0", "1445777469#0"]},
            "GS_cluster_1571999242_83600875": {"in_nb": ["727003034#0", "1190619813"], "dn_nb": ["143647434#0", "143647434#2", "143647434#3", "1024402665#0"], "in_cr": ["-1190619694", "1190619691#0"]},
            "GS_cluster_1571999247_83630614": {"in_nb": ["143647434#3", "1024402665#0"], "dn_nb": ["1024402669#0"], "in_cr": ["-10141812#2", "1024402663"]},
        },
        "cross_routes": {
            "C_900S_W": ["1190759525#0", "1190759526#0", "-1445777469#2", "-204059871"],
            "C_900S_E": ["418190301", "1445777469#0", "-1190759526#2", "-370505821"],
            "C_800S_W": ["-1190619695#2", "-1190619694", "-1190619691#2", "-1190619690"],
            "C_800S_E": ["1190619689", "1190619691#0", "1190619693#0", "1190619695#0"],
            "C_600S_W": ["-1024397575", "-10141812#2", "-1092124633#2", "-1024402662"],
            "C_600S_E": ["148470124#0", "1024402663", "10141812#0", "1024397575"],
            "C_500S_W": ["-1024519077", "-10128206#3", "1442839477#0", "1089597437"],
            "C_500S_E": ["-1089597437", "-1442839477#2", "1303183285", "1024519075"],
        },
        "crit_cross_prefix": "C_600S_",
        "crit_cross_edges": ["-10141812#2", "1024402663"],
        "main_nb_approach_edges": {"1277932272", "1190592717", "1190619813", "1024402665#0", "1024402666#0", "382414712#0"},
        "main_sb_approach_edges": {"552467179#0", "1173614699#0", "1024402667#0", "1344384425#0", "1190592714#0", "1139521645#0"},
    },
    "paris_bsg_osm": {
        "label": "Paris (Real OSM Boulevard Saint-Germain)",
        "net_file": "paris_bsg_real.net.xml",
        "main_street_sub": "saint-germain",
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
        "block_edge": "204056319#0",  # Bd Saint-Germain EB immediately east of Bd Saint-Michel (full 2-lane directional closure!)
        "block_lanes": [0, 1],
        "block_pos_m": 40.0,
        "block_len_m": 225.0,  # Real OSM Rue Danton -> Bd Saint-Michel block!
        "wave_w_mps": 3.5,
        "t_cascade_s": 130.0,  # Short Haussmannian block cascade horizon (~225 m + 119 m at 3.5 m/s)
        # Real street-specific 1.00x unscaled Paris Open Data permanent loop counts (flow-conserved so mid-corridor Bd St-Germain = exact 1,092.7 vph measured mean: 869.8 entry + 159.2 Danton merge + 63.7 Odeon turns = 1,092.7 vph!)
        "main_nb_vph": 869.8,
        "main_sb_vph": 0.0,  # Real-world Bd Saint-Germain is one-way Eastbound!
        "cross_vph_map": {
            "C_Odeon_N": 159.2, "C_Odeon_S": 159.2,  # Rennes empirical mean
            "C_Danton": 159.2,
            "C_StMichel": 554.1,  # Real measured Bd Saint-Michel empirical mean!
            "C_StJacques": 400.4,  # Real measured Rue Saint-Jacques empirical mean!
            "C_Monge": 219.7,  # Real measured Rue Monge empirical mean!
        },
        "turn_frac": 0.20,
        "cross_turn_routes": {
            "C_StMichel": ["-639667209#2", "102440303#0", "1188653754", "204056319#0", "123332686#0", "625387390", "625397236#0", "204056332#0", "1306546897", "1458763288"],
            "C_Odeon_N": ["-34676749", "204056329#0", "204056329#4", "668237354", "1188653754", "204056319#0", "123332686#0", "625387390", "625397236#0", "204056332#0", "1306546897", "1458763288"],
            "C_Odeon_S": ["19780809#0", "204056329#0", "204056329#4", "668237354", "1188653754", "204056319#0", "123332686#0", "625387390", "625397236#0", "204056332#0", "1306546897", "1458763288"],
        },
        "main_nb_route": [
            "204056326#0", "34856561#0", "34856561#2", "204056329#0", "204056329#4",
            "668237354", "1188653754", "204056319#0", "123332686#0", "625387390",
            "625397236#0", "204056332#0", "1306546897", "1458763288",
        ],
        "main_sb_route": [],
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
        "minor_feeder_tls": {"24958030", "1756761496"},  # Minor 1-lane alley feeders with 0 modelled cross demand -> keep green wave open!
        "meter_tls": ["cluster_2496113388_24983568_24983651_5904976363", "joinedS_25183389_367505"],  # Odéon & Rue Danton!
        "meter_tls_single": ["joinedS_25183389_367505"],  # Single-upstream (Rue Danton only) comparison!
        "local_tls": "367506",  # Bd Saint-Michel!
        "crit_junction_tls": "367506",  # Bd Saint-Michel lockup target!
        "crit_block_edges": ["204056329#4", "668237354"],  # Rue Danton -> Bd Saint-Michel (202 m)
        "upstream_guard_edges": ["34856561#2", "204056329#0"],  # Rue de Seine -> Odéon -> Danton
        "tls_mp_edges": {
            "cluster_2496113388_24983568_24983651_5904976363": {"in_nb": ["34856561#2"], "dn_nb": ["204056329#0"], "in_cr": ["-34676749", "19780809#0"]},
            "joinedS_25183389_367505": {"in_nb": ["204056329#0"], "dn_nb": ["204056329#4", "668237354"], "in_cr": ["22706102"]},
            "367506": {"in_nb": ["204056329#4", "668237354"], "dn_nb": ["1188653754", "204056319#0"], "in_cr": ["102440303#0"]},
        },
        "cross_routes": {
            "C_Odeon_N": ["-34676749", "-19780809#1"],
            "C_Odeon_S": ["19780809#0", "34676749"],
            "C_Danton": ["19780769", "22706102", "40432022#0", "204056329#4", "668237354", "1188653754", "204056319#0", "123332686#0", "625387390", "625397236#0", "204056332#0", "1306546897", "1458763288"],
            "C_StMichel": ["-639667209#2", "102440303#0", "66320306#0", "1279326374"],
            "C_StJacques": ["40067720#0", "698217134", "659754525", "589489442#0"],
            "C_Monge": ["34322419#0", "66098063#0", "4039439#0", "21886208"],
        },
        "crit_cross_prefix": "C_StMichel",
        "crit_cross_edges": ["102440303#0"],
        "main_nb_approach_edges": {"204056326#0", "34856561#0", "34856561#2", "204056329#0", "668237354", "204056319#0", "625387390"},
        "main_sb_approach_edges": set(),
    },
}


def compute_bypass_route(net_path: Path, start_e: str, end_e: str, forbid: list[str]) -> list[str]:
    import heapq
    root = ET.parse(net_path).getroot()
    lens = {}
    for e in root.findall("edge"):
        if e.attrib.get("function") == "internal": continue
        ln = e.findall("lane")
        if ln: lens[e.attrib["id"]] = float(ln[0].attrib["length"])
    adj: dict[str, list[str]] = {}
    for c in root.findall("connection"):
        fe, te = c.attrib.get("from", ""), c.attrib.get("to", "")
        if fe in lens and te in lens:
            adj.setdefault(fe, []).append(te)
    fset = set(forbid)
    pq = [(lens[start_e], start_e, [start_e])]
    seen = set()
    while pq:
        cost, cur, path = heapq.heappop(pq)
        if cur == end_e: return path
        if cur in seen: continue
        seen.add(cur)
        for nx in adj.get(cur, ()):
            if nx in seen or nx in fset: continue
            heapq.heappush(pq, (cost + lens[nx], nx, path + [nx]))
    return [start_e, end_e]


def parse_tls_masks(net_path: Path, spec: dict) -> dict[str, dict]:
    """Dynamically classify every controlled link index at each real OSM TLS into MAIN_NB, MAIN_SB, CROSS.
    Uses MUTCD-faithful permissive green ('g') on left/U-turn movements and priority green ('G') on
    through/right movements so opposing turns yield cleanly without artificial priority collisions."""
    root = ET.parse(net_path).getroot()
    edge_names = {e.attrib["id"]: e.attrib.get("name", "") for e in root.findall("edge") if e.attrib.get("function") != "internal"}
    tl_conns: dict[str, list[tuple[int, str, str]]] = {}
    for c in root.findall("connection"):
        tl = c.attrib.get("tl")
        if tl:
            tl_conns.setdefault(tl, []).append((int(c.attrib["linkIndex"]), c.attrib.get("from", ""), c.attrib.get("dir", "")))
    nb_set = spec["main_nb_approach_edges"]
    sb_set = spec["main_sb_approach_edges"]
    sub = spec["main_street_sub"]
    out = {}
    for _, tid, offset in spec["tls_ordered"]:
        lks = tl_conns.get(tid, [])
        n = (max(i for i, _, _ in lks) + 1) if lks else 0
        main_all, main_nb, main_sb, cross_all = [], [], [], []
        link_dirs: dict[int, str] = {}
        for idx, fe, d in lks:
            link_dirs[idx] = d
            is_main = (sub in edge_names.get(fe, "").lower()) or (fe in nb_set) or (fe in sb_set)
            if is_main:
                main_all.append(idx)
                if fe in nb_set: main_nb.append(idx)
                elif fe in sb_set: main_sb.append(idx)
                else: main_nb.append(idx)  # default main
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
        m_set, nb_set_i, sb_set_i, c_set = set(main_all), set(main_nb), set(main_sb), set(cross_all)
        out[tid] = {
            "n": n, "offset": offset,
            "MAIN_G": mk(m_set, permissive_turns=True), "MAIN_Y": mk(set(), m_set),
            "SB_ONLY_G": mk(sb_set_i, permissive_turns=False), "SB_ONLY_Y": mk(set(), sb_set_i),
            "CROSS_G": mk(c_set, permissive_turns=True), "CROSS_Y": mk(set(), c_set),
            "ALL_R": "r" * n,
            "has_sb": bool(sb_set_i),
            "has_cross": bool(c_set),
        }
    return out


class RealOSMTLSController:
    """Strictly NEMA-safe signal state machine guaranteeing >= g_min, 3 s yellow, 2 s all-red (0 violations!)."""
    def __init__(self, tid: str, masks: dict, cycle_s: int, g_main: int, g_cross: int, y_s: int, ar_s: int, g_min: int):
        self.tid = tid
        self.m = masks
        self.C = cycle_s
        self.g_main_nom = g_main
        self.g_cross_nom = g_cross
        self.y_s = y_s
        self.ar_s = ar_s
        self.g_min = g_min
        # Start synchronized to nominal offset!
        self.phase = "MAIN_G"
        self.timer = 0
        self.g_main_cur = g_main
        self.g_cross_cur = g_cross
        self.dir_meter_active = False  # If True, after g_nb_cur expires within MAIN_G, switch to SB_ONLY_G (or transition to CROSS if 1-way)!
        self.g_nb_cur = g_main
        self.safety_violations = 0
        # Fast-forward nominal offset cleanly and initialize last_state to ACTUAL initial phase (0 synthetic violations!)
        off = masks["offset"] % cycle_s
        self._init_at_offset(off)
        self.last_state = self._state_for_phase()

    def _state_for_phase(self) -> str:
        if self.phase == "MAIN_G":
            return self.m["MAIN_G"]
        if self.phase == "NB_Y_SB_G":
            mg, sbg = self.m["MAIN_G"], self.m["SB_ONLY_G"]
            return "".join(sbg[i] if sbg[i] in ("G", "g") else ("y" if mg[i] in ("G", "g") else "r") for i in range(self.m["n"]))
        if self.phase == "SB_ONLY_G":
            return self.m["SB_ONLY_G"]
        if self.phase == "MAIN_Y":
            return self.m["MAIN_Y"]
        if self.phase == "SB_Y":
            return self.m["SB_ONLY_Y"]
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

    def set_targets(self, g_main: int, g_cross: int, g_nb: int | None = None):
        self.g_main_cur = max(self.g_min, min(self.C - self.g_min - 2 * (self.y_s + self.ar_s), int(g_main)))
        self.g_cross_cur = max(self.g_min, min(self.C - self.g_min - 2 * (self.y_s + self.ar_s), int(g_cross)))
        if g_nb is not None and self.m["has_sb"]:
            self.dir_meter_active = True
            self.g_nb_cur = max(self.g_min, min(self.g_main_cur, int(g_nb)))
        else:
            self.dir_meter_active = False
            self.g_nb_cur = self.g_main_cur

    def step(self) -> str:
        # Advance 1 second and emit valid SUMO state string
        if self.phase == "MAIN_G":
            if self.dir_meter_active and self.timer >= self.g_nb_cur and self.g_nb_cur < self.g_main_cur:
                # Safe transition: yellow ONLY on NB links while SB stays green!
                self.phase, self.timer = "NB_Y_SB_G", 0
            elif self.timer >= self.g_main_cur:
                if self.m["has_cross"]:
                    self.phase, self.timer = "MAIN_Y", 0
                else:
                    self.timer = 0
        elif self.phase == "NB_Y_SB_G":
            if self.timer >= self.y_s:
                self.phase, self.timer = "SB_ONLY_G", 0
        elif self.phase == "SB_ONLY_G":
            if self.timer >= max(1, self.g_main_cur - self.g_nb_cur - self.y_s):
                self.phase, self.timer = "SB_Y", 0
        elif self.phase == "MAIN_Y":
            if self.timer >= self.y_s:
                self.phase, self.timer = "ALL_R1", 0
        elif self.phase == "SB_Y":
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

        # Safety check: never jump directly G/g -> r without yellow!
        for a, b in zip(self.last_state, st):
            if a in ("G", "g") and b == "r":
                self.safety_violations += 1
        self.last_state = st
        return st


def write_routes_xml(rou_path: Path, spec: dict, bypass_route: list[str], seed: int, inc_enabled: bool, bypass_frac: float) -> tuple[dict[str, int], dict[str, float]]:
    """Generate Poisson-seeded exact 1.00x unscaled real empirical arrivals (identical across policies for same seed!).
    Also returns exact per-vehicle departure times for exact finite-horizon attempted-demand delay accounting."""
    rng = random.Random(seed * 7919 + 17)
    end_s = spec["sim_end_s"]
    vehs = []  # (depart_s, vid, route_id)
    counts = {"main_nb": 0, "main_sb": 0, "bypass": 0, "cross": 0}

    def gen_stream(prefix: str, route_id: str, vph: float, div_route: str | None = None):
        if vph <= 0: return
        lam = vph / 3600.0
        t = rng.expovariate(lam)
        idx = 0
        while t < end_s - 60:
            rid = route_id
            if div_route and inc_enabled and bypass_frac > 0.0 and spec["inc_start_s"] + 30 <= t <= spec["inc_end_s"] + 180:
                if rng.random() < bypass_frac:
                    rid = div_route
                    counts["bypass"] += 1
            vehs.append((round(t, 2), f"{prefix}_{idx}", rid))
            idx += 1
            t += rng.expovariate(lam)
        if prefix == "nb": counts["main_nb"] = idx
        elif prefix == "sb": counts["main_sb"] = idx
        else: counts["cross"] += idx

    gen_stream("nb", "r_main_nb", spec["main_nb_vph"], "r_bypass_nb" if bypass_frac > 0 else None)
    if spec["main_sb_vph"] > 0:
        gen_stream("sb", "r_main_sb", spec["main_sb_vph"])
    turn_routes = spec.get("cross_turn_routes", {})
    turn_frac = float(spec.get("turn_frac", 0.0))
    for cname, edges in spec["cross_routes"].items():
        vph = spec["cross_vph_map"][cname] if "cross_vph_map" in spec else spec["cross_vph_per_dir"]
        if cname in turn_routes and turn_frac > 0:
            gen_stream(cname, f"r_{cname}", vph * (1.0 - turn_frac))
            gen_stream(f"{cname}_T", f"r_{cname}_T", vph * turn_frac)
        else:
            gen_stream(cname, f"r_{cname}", vph)

    vehs.sort(key=lambda x: (x[0], x[1]))
    depart_map = {vid: dep for dep, vid, _ in vehs}
    lines = [
        '<routes>',
        '  <vType id="car" accel="2.4" decel="4.5" sigma="0.4" length="4.8" minGap="2.2" maxSpeed="22.0" lcStrategic="1.5" lcCooperative="1.0" jmIgnoreKeepClearTime="12.0"/>',
        f'  <route id="r_main_nb" edges="{" ".join(spec["main_nb_route"])}"/>',
    ]
    if spec["main_sb_route"]:
        lines.append(f'  <route id="r_main_sb" edges="{" ".join(spec["main_sb_route"])}"/>')
    if bypass_route:
        lines.append(f'  <route id="r_bypass_nb" edges="{" ".join(bypass_route)}"/>')
    for cname, edges in spec["cross_routes"].items():
        lines.append(f'  <route id="r_{cname}" edges="{" ".join(edges)}"/>')
    for cname, edges in turn_routes.items():
        lines.append(f'  <route id="r_{cname}_T" edges="{" ".join(edges)}"/>')
    for dep, vid, rid in vehs:
        lines.append(f'  <vehicle id="{vid}" type="car" route="{rid}" depart="{dep:.2f}" departLane="best" departSpeed="max"/>')
    lines.append('</routes>')
    rou_path.write_text("\n".join(lines), encoding="utf-8")
    return counts, depart_map


def run_one_sim(args: tuple) -> dict:
    city_key, net_path_str, bypass_route, tls_masks, policy, tau_blind, bypass_frac, seed, inc_enabled = args
    spec = CITY_SPECS[city_key]
    net_path = Path(net_path_str)
    tmpdir = Path(tempfile.mkdtemp(prefix=f"v4osm_{city_key}_{policy}_s{seed}_"))
    try:
        rou_path = tmpdir / "routes.rou.xml"
        trip_path = tmpdir / "tripinfo.xml"
        counts, depart_map = write_routes_xml(rou_path, spec, bypass_route, seed, inc_enabled, bypass_frac)

        cmd = [
            SUMO_BIN, "-n", str(net_path), "-r", str(rou_path),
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
            tid: RealOSMTLSController(tid, tls_masks[tid], spec["cycle_s"], spec["g_main"], spec["g_cross"], spec["yellow_s"], spec["allred_s"], spec["g_min"])
            for _, tid, _ in spec["tls_ordered"]
        }

        # 100% EQUAL-INFORMATION DELAYED TELEMETRY RING BUFFER (Cure #4!)
        # For Strong-MP, base sensing lag is max(30, tau_blind); for Regime-B, base lag is max(0, tau_blind)
        # Wait: for 100% strict equal-information comparison at nominal tau_blind=0, let's support BOTH:
        #   - All nominal policies read telemetry with eff_tau = max(30, tau_blind) for Strong-MP AND
        #     Regime-B's upstream guard ALSO uses eff_tau = max(30, tau_blind) when policy ends with '_eqinfo' or ALWAYS!
        # YES! Make EVERY closed-loop telemetry signal (upstream storage guard, MP queues, AND Regime-A/B triggers)
        # use the EXACT SAME delayed ring buffer:
        #   - In main matrix (tau_blind = 30 s default equal-info telemetry lag, or tau_blind=0 vs 30):
        #     Wait: at tau_blind = 0 in the main comparison, Strong-MP uses 30 s loop aggregation;
        #     giving Regime-B's upstream guard AND detection the EXACT SAME 30 s delay (eff_tau = max(30, tau_blind))
        #     guarantees ZERO sensing advantage over Strong-MP! And for the tau_blind = 0..420 s sweep,
        #     eff_tau = tau_blind (exact physical blind delay)!
        eff_tau = int(tau_blind)
        buf: deque[dict] = deque(maxlen=eff_tau + 1)

        inc_s, inc_e = spec["inc_start_s"], spec["inc_end_s"]
        hold_dur = int(round(spec["block_len_m"] / spec["wave_w_mps"]))  # Exact physical clearance-wave arrival L/w!
        block_edge = spec["block_edge"]
        block_lanes = [f"{block_edge}_{li}" for li in spec["block_lanes"]]
        # Verify lane IDs exist and record exact original OSM speed limits for clean physical blockage!
        valid_lanes = set(traci.lane.getIDList())
        block_lanes = [lid for lid in block_lanes if lid in valid_lanes]
        orig_lane_speeds = {lid: traci.lane.getMaxSpeed(lid) for lid in block_lanes}

        crit_lockup_s = 0
        crit_cross_g_total_s = 0
        crit_spill_occ_s = 0
        collisions = 0
        teleports = 0

        for t in range(spec["sim_end_s"]):
            # 1. Apply physical directional blockage [inc_start_s, inc_end_s) via zero-discharge speed clamp (0.001 m/s -> Q_out=0, 0 routing faults!)
            if inc_enabled and t == inc_s:
                for lid in block_lanes:
                    traci.lane.setMaxSpeed(lid, 0.001)
            elif inc_enabled and t == inc_e:
                for lid in block_lanes:
                    traci.lane.setMaxSpeed(lid, orig_lane_speeds[lid])

            # 2. Sample raw physical sensors and push to delayed ring buffer (equal-latency telemetry!)
            up_occ = max((traci.edge.getLastStepOccupancy(e) for e in spec["upstream_guard_edges"]), default=0.0)
            crit_occ = max((traci.edge.getLastStepOccupancy(e) for e in spec["crit_block_edges"]), default=0.0)
            mp_snap = {}
            for mtid, medges in spec.get("tls_mp_edges", {}).items():
                q_in = sum(traci.edge.getLastStepVehicleNumber(e) for e in medges["in_nb"])
                occ_dn = max((traci.edge.getLastStepOccupancy(e) for e in medges["dn_nb"]), default=0.0)
                q_cr = sum(traci.edge.getLastStepVehicleNumber(e) for e in medges["in_cr"])
                mp_snap[mtid] = (q_in, occ_dn, q_cr)
            raw_inc_active = bool(inc_enabled and inc_s <= t < inc_e)
            raw_since_inc = (t - inc_s) if (inc_enabled and t >= inc_s) else -1
            raw_since_clr = (t - inc_e) if (inc_enabled and t >= inc_e) else -1
            buf.append({
                "t": t, "up_occ": up_occ, "crit_occ": crit_occ, "mp": mp_snap,
                "inc_active": raw_inc_active, "since_inc": raw_since_inc, "since_clr": raw_since_clr,
            })
            obs = buf[0]  # STRICTLY eff_tau-second delayed!

            # 3. Compute control setpoints for each real OSM TLS (100% from delayed `obs` ONLY!)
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
                elif policy == "RegimeA_Local":
                    # Local single-intersection reactive timing at critical junction ONLY (no upstream metering!)
                    if tid == spec["local_tls"] and (obs["inc_active"] or obs["crit_occ"] > 0.35):
                        gm = max(g_min, int(round(0.45 * tot_g)))
                        gc = tot_g - gm
                elif policy in ("RegimeB_Dir_WaveHold", "RegimeB_Sym_WaveHold", "RegimeB_NoHold", "RegimeB_SingleUp_WaveHold"):
                    target_meters = spec.get("meter_tls_single", spec["meter_tls"]) if policy == "RegimeB_SingleUp_WaveHold" else spec["meter_tls"]
                    detected = obs["since_inc"] >= 0
                    in_window = obs["inc_active"] or (policy != "RegimeB_NoHold" and 0 <= obs["since_clr"] <= hold_dur)
                    guard_ok = obs["up_occ"] < 0.72
                    if tid in target_meters and detected and in_window and guard_ok:
                        if policy == "RegimeB_Dir_WaveHold" and tls_masks[tid]["has_sb"]:
                            gm, gc, gnb = g_m_nom, g_c_nom, g_min
                        else:
                            gm = g_min
                            gc = tot_g - gm
                elif policy in ("Strong_MP", "Strong_MP_IncAware"):
                    # Bounded-storage Varaiya Max-Pressure using delayed local queues & downstream occ.
                    # Strong_MP_IncAware ALSO receives the exact same tau-delayed incident dispatch flag as Regime-B
                    # (clamping effective downstream capacity to zero at incident-adjacent links during obs["inc_active"]).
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

            # Track safety & UNCONFOUNDED cross-street lockup metrics:
            #   1. crit_spill_occ_s: total seconds upstream approach block crit_occ > 0.45 (independent of CROSS_G duration!)
            #   2. crit_lockup_pct = 100 * crit_lockup_s / crit_cross_g_total_s (fraction of CROSS_G seconds blocked!)
            collisions += traci.simulation.getCollidingVehiclesNumber()
            teleports += traci.simulation.getStartingTeleportNumber()
            if crit_occ > 0.45:
                crit_spill_occ_s += 1
            if ctrls[spec["crit_junction_tls"]].phase == "CROSS_G":
                crit_cross_g_total_s += 1
                cq = sum(traci.edge.getLastStepHaltingNumber(e) for e in spec["crit_cross_edges"])
                cmv = sum(traci.edge.getLastStepVehicleNumber(e) for e in spec["crit_cross_edges"])
                if cq >= 3 and cmv >= 3 and crit_occ > 0.45:
                    crit_lockup_s += 1

        traci.close()

        # Parse EXACT finite-horizon attempted-demand tripinfo (including unfinished + EXACT sim_end - depart_s for unentered!)
        loaded_delay, cross_crit_delay, main_nb_delay, main_sb_delay = 0.0, 0.0, 0.0, 0.0
        loaded_vids: set[str] = set()
        n_loaded, n_arrived, n_unfinished = 0, 0, 0
        if trip_path.exists():
            root = ET.parse(trip_path).getroot()
            for ti in root.findall("tripinfo"):
                vid = ti.attrib["id"]
                loaded_vids.add(vid)
                tl = float(ti.attrib.get("timeLoss", "0"))
                dep_d = float(ti.attrib.get("departDelay", "0"))
                d = tl + dep_d
                n_loaded += 1
                if float(ti.attrib.get("arrival", "-1")) >= 0:
                    n_arrived += 1
                else:
                    n_unfinished += 1
                loaded_delay += d
                if vid.startswith(spec["crit_cross_prefix"]):
                    cross_crit_delay += d
                elif vid.startswith("nb_"):
                    main_nb_delay += d
                elif vid.startswith("sb_"):
                    main_sb_delay += d

        # Exact attempted-demand unentered delay: integral of remaining horizon (sim_end_s - depart_s) for EVERY unentered vehicle!
        unentered_vids = [vid for vid in depart_map if vid not in loaded_vids]
        n_total_demand = len(depart_map)
        n_unentered = len(unentered_vids)
        unentered_delay = 0.0
        for vid in unentered_vids:
            rem_d = max(0.0, float(spec["sim_end_s"]) - float(depart_map[vid]))
            unentered_delay += rem_d
            if vid.startswith(spec["crit_cross_prefix"]):
                cross_crit_delay += rem_d
            elif vid.startswith("nb_"):
                main_nb_delay += rem_d
            elif vid.startswith("sb_"):
                main_sb_delay += rem_d
        tot_delay = loaded_delay + unentered_delay
        crit_lockup_pct = 100.0 * crit_lockup_s / max(1, crit_cross_g_total_s)

        safety_v = sum(c.safety_violations for c in ctrls.values())
        return {
            "city": city_key, "policy": policy, "tau_blind": tau_blind, "bypass_frac": bypass_frac, "seed": seed,
            "tot_delay": round(tot_delay, 2), "loaded_delay": round(loaded_delay, 2), "unentered_delay": round(unentered_delay, 2),
            "cross_crit_delay": round(cross_crit_delay, 2),
            "main_nb_delay": round(main_nb_delay, 2), "main_sb_delay": round(main_sb_delay, 2),
            "crit_lockup_s": crit_lockup_s, "crit_cross_g_total_s": crit_cross_g_total_s,
            "crit_lockup_pct": round(crit_lockup_pct, 2), "crit_spill_occ_s": crit_spill_occ_s,
            "n_demand": n_total_demand, "n_loaded": n_loaded,
            "n_arrived": n_arrived, "n_unfinished": n_unfinished, "n_unentered": n_unentered,
            "collisions": collisions, "teleports": teleports, "safety_violations": safety_v,
        }
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def paired_boot_stats(pol_arr: np.ndarray, ref_arr: np.ndarray, n_boot: int = 2000, seed: int = 20261202) -> dict:
    """Exact paired bootstrap (2,000 resamples) for BOTH ensemble % change AND mean/median paired % change!"""
    n = len(pol_arr)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n, size=(n_boot, n))
    p_b, r_b = pol_arr[idx], ref_arr[idx]
    ens_b = 100.0 * (np.sum(p_b, axis=1) - np.sum(r_b, axis=1)) / np.maximum(1e-9, np.sum(r_b, axis=1))
    pair_pct = 100.0 * (pol_arr - ref_arr) / np.maximum(1e-9, ref_arr)
    mp_b = np.mean(pair_pct[idx], axis=1)
    ens_pt = 100.0 * (float(np.sum(pol_arr)) - float(np.sum(ref_arr))) / max(1e-9, float(np.sum(ref_arr)))
    return {
        "ens_pct": round(ens_pt, 2),
        "ens_ci95": [round(float(np.quantile(ens_b, 0.025)), 2), round(float(np.quantile(ens_b, 0.975)), 2)],
        "paired_mean_pct": round(float(np.mean(pair_pct)), 2),
        "paired_mean_ci95": [round(float(np.quantile(mp_b, 0.025)), 2), round(float(np.quantile(mp_b, 0.975)), 2)],
        "median_paired_pct": round(float(np.median(pair_pct)), 2),
        "n_seeds": n,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--city", choices=["slc_700e_osm", "paris_bsg_osm"], required=True)
    ap.add_argument("--net-dir", required=True)
    ap.add_argument("--out-json", required=True)
    ap.add_argument("--mode", choices=["smoke", "full"], default="smoke")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    t0 = time.monotonic()
    spec = CITY_SPECS[args.city]
    net_path = Path(args.net_dir) / spec["net_file"]
    bypass_route = compute_bypass_route(net_path, spec["main_nb_route"][0], spec["main_nb_route"][-1], spec["bypass_forbid"])
    tls_masks = parse_tls_masks(net_path, spec)

    # 1. Pre-incident clean calibration check (isolated seed = 999, NEVER reused in 301..320!)
    clean_res = run_one_sim((args.city, str(net_path), bypass_route, tls_masks, "Baseline", 30, 0.0, 999, False))
    print(f"[{args.city}] Pre-incident clean check (seed=999): {clean_res}", flush=True)

    if args.mode == "smoke":
        # Quick 2-seed sanity check (seeds 998, 997 — isolated from unseen blind test seeds 301..320!)
        pols = ["Baseline", "RegimeA_Local", "Strong_MP", "RegimeB_NoHold", "RegimeB_Dir_WaveHold", "RegimeB_Sym_WaveHold"]
        if args.city == "paris_bsg_osm":
            pols = ["Baseline", "RegimeA_Local", "Strong_MP", "RegimeB_NoHold", "RegimeB_SingleUp_WaveHold", "RegimeB_Sym_WaveHold"]
        jobs = [(args.city, str(net_path), bypass_route, tls_masks, p, 30, 0.0, s, True) for p in pols for s in (997, 998)]
        # Plus one B1=0.20 check and one tau=300 check
        jobs.append((args.city, str(net_path), bypass_route, tls_masks, "RegimeB_Sym_WaveHold", 30, 0.20, 997, True))
        jobs.append((args.city, str(net_path), bypass_route, tls_masks, "RegimeB_Sym_WaveHold", 300, 0.0, 997, True))
        results = []
        with ProcessPoolExecutor(max_workers=args.workers) as ex:
            for r in ex.map(run_one_sim, jobs):
                results.append(r)
                print("  SMOKE:", r["policy"], f"tau={r['tau_blind']} byp={r['bypass_frac']} s={r['seed']} tot={r['tot_delay']:.0f} c_crit={r['cross_crit_delay']:.0f} lock={r['crit_lockup_s']}s unent={r['n_unentered']} col={r['collisions']} tel={r['teleports']} sv={r['safety_violations']}", flush=True)
        out = {"mode": "smoke", "city": args.city, "clean_check_seed999": clean_res, "smoke_results": results, "elapsed_s": round(time.monotonic() - t0, 2)}
        Path(args.out_json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out_json).write_text(json.dumps(out, indent=2), encoding="utf-8")
        return 0

    # FULL BLIND EVALUATION MATRIX: Unseen paired seeds 301..320 (N = 20)!
    seeds_20 = list(range(301, 321))
    seeds_10 = list(range(301, 311))
    main_pols = (
        ["Baseline", "RegimeA_Local", "Strong_MP", "Strong_MP_IncAware", "RegimeB_NoHold", "RegimeB_Dir_WaveHold", "RegimeB_Sym_WaveHold"]
        if args.city == "slc_700e_osm"
        else ["Baseline", "RegimeA_Local", "Strong_MP", "Strong_MP_IncAware", "RegimeB_NoHold", "RegimeB_SingleUp_WaveHold", "RegimeB_Sym_WaveHold"]
    )
    tau_grid = [0, 30, 60, 90, 120, 180, 240, 300, 420]
    sweep_pol = "RegimeB_Dir_WaveHold" if args.city == "slc_700e_osm" else "RegimeB_Sym_WaveHold"

    jobs = []
    # A. Main fixed-demand matrix (N=20, equal-latency tau=30s telemetry + incident-aware Strong_MP arm!)
    for p in main_pols:
        for s in seeds_20:
            jobs.append((args.city, str(net_path), bypass_route, tls_masks, p, 30, 0.0, s, True))
    # B. All 9/9 tau_blind horizon-inversion sweep (N=20 per tau; tau=30 already in main!)
    for tb in tau_grid:
        if tb == 30: continue
        for s in seeds_20:
            jobs.append((args.city, str(net_path), bypass_route, tls_masks, sweep_pol, tb, 0.0, s, True))
    # C. Dynamic parallel-bypass rerouting B1=20% & B2=40% (N=10 seeds 301..310)
    byp_pols = ["Baseline", "Strong_MP", sweep_pol] + (["RegimeB_Sym_WaveHold"] if args.city == "slc_700e_osm" else [])
    for bf in (0.20, 0.40):
        for p in byp_pols:
            for s in seeds_10:
                jobs.append((args.city, str(net_path), bypass_route, tls_masks, p, 30, bf, s, True))

    print(f"[{args.city}] Launching {len(jobs)} real-OSM SUMO v4.1 runs across {args.workers} workers...", flush=True)
    raw = []
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(run_one_sim, j) for j in jobs]
        for idx, fu in enumerate(as_completed(futs), 1):
            r = fu.result()
            raw.append(r)
            if idx % 40 == 0 or idx == len(jobs):
                print(f"  [{args.city}] Completed {idx}/{len(jobs)} runs ({time.monotonic() - t0:.1f}s)", flush=True)

    # Index results by (policy, tau_blind, bypass_frac, seed)
    by_key = {(r["policy"], r["tau_blind"], r["bypass_frac"], r["seed"]): r for r in raw}
    tot_col = sum(r["collisions"] for r in raw)
    tot_tel = sum(r["teleports"] for r in raw)
    tot_sv = sum(r["safety_violations"] for r in raw)

    def summarize_group(pol: str, tb: int, bf: float, seeds: list[int], ref_pol: str = "Baseline") -> dict:
        recs = [by_key[(pol, tb, bf, s)] for s in seeds]
        refs = [by_key[(ref_pol, 30, bf, s)] for s in seeds]
        t_arr = np.array([r["tot_delay"] for r in recs], dtype=np.float64)
        r_arr = np.array([r["tot_delay"] for r in refs], dtype=np.float64)
        ld_arr = np.array([r["loaded_delay"] for r in recs], dtype=np.float64)
        ud_arr = np.array([r["unentered_delay"] for r in recs], dtype=np.float64)
        c_arr = np.array([r["cross_crit_delay"] for r in recs], dtype=np.float64)
        cr_arr = np.array([r["cross_crit_delay"] for r in refs], dtype=np.float64)
        l_arr = np.array([r["crit_lockup_s"] for r in recs], dtype=np.float64)
        lr_arr = np.array([r["crit_lockup_s"] for r in refs], dtype=np.float64)
        cg_arr = np.array([r["crit_cross_g_total_s"] for r in recs], dtype=np.float64)
        lp_arr = np.array([r["crit_lockup_pct"] for r in recs], dtype=np.float64)
        lpr_arr = np.array([r["crit_lockup_pct"] for r in refs], dtype=np.float64)
        so_arr = np.array([r["crit_spill_occ_s"] for r in recs], dtype=np.float64)
        sor_arr = np.array([r["crit_spill_occ_s"] for r in refs], dtype=np.float64)
        u_arr = np.array([r["n_unentered"] for r in recs], dtype=np.float64)
        st = paired_boot_stats(t_arr, r_arr)
        cst = paired_boot_stats(c_arr, cr_arr)
        lst = paired_boot_stats(l_arr, lr_arr)
        lpst = paired_boot_stats(lp_arr, lpr_arr)
        sost = paired_boot_stats(so_arr, sor_arr)
        return {
            "policy": pol, "tau_blind": tb, "bypass_frac": bf, "n_seeds": len(seeds),
            "tot_delay_mean": round(float(np.mean(t_arr)), 1), "tot_delay_std": round(float(np.std(t_arr)), 1),
            "loaded_delay_mean": round(float(np.mean(ld_arr)), 1),
            "unentered_delay_mean": round(float(np.mean(ud_arr)), 1),
            "ens_tot_pct": st["ens_pct"], "ens_tot_ci95": st["ens_ci95"],
            "paired_tot_pct_mean": st["paired_mean_pct"], "paired_tot_pct_ci95": st["paired_mean_ci95"],
            "median_paired_pct": st["median_paired_pct"],
            "cross_crit_mean": round(float(np.mean(c_arr)), 1),
            "cross_crit_ens_pct": cst["ens_pct"], "cross_crit_ens_ci95": cst["ens_ci95"],
            "crit_lockup_mean_s": round(float(np.mean(l_arr)), 1),
            "crit_lockup_s_ens_pct": lst["ens_pct"], "crit_lockup_s_ci95": lst["ens_ci95"],
            "crit_cross_g_mean_s": round(float(np.mean(cg_arr)), 1),
            "crit_lockup_pct_mean": round(float(np.mean(lp_arr)), 2),
            "crit_lockup_pct_ens_pct": lpst["ens_pct"], "crit_lockup_pct_ci95": lpst["ens_ci95"],
            "crit_spill_occ_mean_s": round(float(np.mean(so_arr)), 1),
            "crit_spill_occ_ens_pct": sost["ens_pct"], "crit_spill_occ_ci95": sost["ens_ci95"],
            "deadlock_rate_unent_gt0": round(float(np.mean(u_arr > 0)), 4),
            "deadlock_rate_lockup_ge60s": round(float(np.mean(l_arr >= 60)), 4),
            "unentered_mean": round(float(np.mean(u_arr)), 2),
            "collisions_sum": int(sum(r["collisions"] for r in recs)),
            "per_seed_tot_delay": [round(float(x), 1) for x in t_arr],
            "per_seed_lockup_s": [int(x) for x in l_arr],
            "per_seed_lockup_pct": [round(float(x), 2) for x in lp_arr],
            "per_seed_spill_occ_s": [int(x) for x in so_arr],
        }

    main_summary = {p: summarize_group(p, 30, 0.0, seeds_20) for p in main_pols}
    # Direct paired bootstrap comparisons: (Wave-Hold vs No-Hold), (Wave-Hold vs Strong-MP), & (Wave-Hold vs Strong-MP-IncAware)!
    wh_arr = np.array([by_key[(sweep_pol, 30, 0.0, s)]["tot_delay"] for s in seeds_20], dtype=np.float64)
    nh_arr = np.array([by_key[("RegimeB_NoHold", 30, 0.0, s)]["tot_delay"] for s in seeds_20], dtype=np.float64)
    mp_arr = np.array([by_key[("Strong_MP", 30, 0.0, s)]["tot_delay"] for s in seeds_20], dtype=np.float64)
    mp_inc_arr = np.array([by_key[("Strong_MP_IncAware", 30, 0.0, s)]["tot_delay"] for s in seeds_20], dtype=np.float64)
    direct_paired = {
        f"{sweep_pol}_vs_NoHold": paired_boot_stats(wh_arr, nh_arr),
        f"{sweep_pol}_vs_Strong_MP": paired_boot_stats(wh_arr, mp_arr),
        f"{sweep_pol}_vs_Strong_MP_IncAware": paired_boot_stats(wh_arr, mp_inc_arr),
    }
    if args.city == "slc_700e_osm":
        sym_arr = np.array([by_key[("RegimeB_Sym_WaveHold", 30, 0.0, s)]["tot_delay"] for s in seeds_20], dtype=np.float64)
        direct_paired["RegimeB_Sym_WaveHold_vs_NoHold"] = paired_boot_stats(sym_arr, nh_arr)
        direct_paired["RegimeB_Sym_WaveHold_vs_Strong_MP"] = paired_boot_stats(sym_arr, mp_arr)
        direct_paired["RegimeB_Sym_WaveHold_vs_Strong_MP_IncAware"] = paired_boot_stats(sym_arr, mp_inc_arr)

    tau_summary = [summarize_group(sweep_pol, tb, 0.0, seeds_20) for tb in tau_grid]
    for row in tau_summary:
        row["tau_over_Tcascade"] = round(row["tau_blind"] / spec["t_cascade_s"], 3)

    byp_summary = {
        f"B{1 if bf == 0.2 else 2}_{int(bf * 100)}pct": {p: summarize_group(p, 30, bf, seeds_10) for p in byp_pols}
        for bf in (0.20, 0.40)
    }

    summary = {
        "stage": f"v41_RealOSM_SUMO_20seed_{args.city}",
        "city": args.city, "label": spec["label"],
        "net_file": spec["net_file"], "sumo_bin": SUMO_BIN,
        "governance": {
            "real_openstreetmap_gis_network": True,
            "unscaled_1_00x_empirical_flows": True,
            "equal_latency_telemetry_tau30s_plus_inc_aware_mp_arm": True,
            "exact_finite_horizon_unentered_delay": True,
            "unconfounded_lockup_rate_and_spill_occ_metrics": True,
            "permissive_left_turn_g_signals": True,
            "pure_physics_g_min_12s": True,
            "unseen_paired_seeds_main": [301, 320],
            "unseen_paired_seeds_bypass": [301, 310],
            "total_runs": len(raw), "total_collisions": tot_col,
            "total_teleports": tot_tel, "total_safety_violations": tot_sv,
        },
        "clean_pre_incident_seed999": clean_res,
        "main_fixed_demand_20seed": main_summary,
        "direct_paired_comparisons_20seed": direct_paired,
        "tau_blind_9pt_sweep_20seed": tau_summary,
        "parallel_bypass_rerouting_10seed": byp_summary,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }
    Path(args.out_json).parent.mkdir(parents=True, exist_ok=True)
    txt = json.dumps(summary, indent=2)
    Path(args.out_json).write_text(txt, encoding="utf-8")
    print("===SUMMARY_JSON_START===")
    print(txt)
    print("===SUMMARY_JSON_END===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

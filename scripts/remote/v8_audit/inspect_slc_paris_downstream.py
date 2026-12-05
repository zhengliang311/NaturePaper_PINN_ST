#!/usr/bin/env python3
"""Extract exact downstream edges (`dn_opp`, `dn_cr`) for every controlled TLS in SLC & Paris nets."""
from __future__ import annotations

from collections import defaultdict
import json
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST")
NET_DIR = ROOT / "artifacts/local_data/real_osm_v4"

# Import REAL_OSM_SPECS from v7 worker without running SUMO
import sys
sys.path.insert(0, str(ROOT / "scripts/remote/v7_audit"))
from run_v7_r3_fair_sumo_worker import REAL_OSM_SPECS


def inspect_net(scen_key: str) -> None:
    spec = REAL_OSM_SPECS[scen_key]
    net_p = NET_DIR / spec["net_file"]
    root = ET.parse(net_p).getroot()
    adj = defaultdict(set)
    lens = {}
    for e in root.findall("edge"):
        if e.attrib.get("function") == "internal":
            continue
        lns = e.findall("lane")
        if lns:
            lens[e.attrib["id"]] = float(lns[0].attrib["length"])
    for c in root.findall("connection"):
        fe, te = c.attrib.get("from", ""), c.attrib.get("to", "")
        if fe in lens and te in lens:
            adj[fe].add((te, c.attrib.get("dir", "")))

    print(f"\n=== {scen_key} ===")
    for tid, med in spec["tls_mp_edges"].items():
        dn_opp = []
        for e in med["in_opp"]:
            # prefer straight continuation on main_opp_route
            cands = [te for te, d in adj[e] if te in spec["main_opp_route"]]
            if not cands:
                cands = [te for te, d in adj[e] if d == "s"]
            dn_opp.extend(cands)
        dn_cr = []
        all_cr_route_edges = {x for r in spec["cross_routes"].values() for x in r}
        for e in med["in_cr"]:
            cands = [te for te, d in adj[e] if te in all_cr_route_edges and te not in med["in_aff"] and te not in med["dn_aff"]]
            if not cands:
                cands = [te for te, d in adj[e] if d == "s"]
            dn_cr.extend(cands)
        print(f"  {tid}:")
        print(f"    in_opp={med['in_opp']} -> dn_opp={sorted(set(dn_opp))}")
        print(f"    in_cr ={med['in_cr']} -> dn_cr ={sorted(set(dn_cr))}")


if __name__ == "__main__":
    inspect_net("slc_700e_sb_osm")
    inspect_net("paris_bsg_osm")

#!/usr/bin/env python3
"""Generate clean arterial-only signalized Barcelona Eixample real OSM .net.xml (no mid-block ped splits) & print verified corridor spec."""
from __future__ import annotations

from collections import defaultdict
import heapq
import json
import os
from pathlib import Path
import shutil
import subprocess
import xml.etree.ElementTree as ET

ROOT = Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST")
OSM = ROOT / "artifacts/local_data/real_osm_v4/barcelona_eixample_real.osm"
NET = ROOT / "artifacts/local_data/real_osm_v4/barcelona_eixample_real.net.xml"


def shortest_path(lens, adj, s, t, forbid=()):
    fset = set(forbid)
    pq = [(lens[s], s, [s])]
    seen = set()
    while pq:
        c, u, p = heapq.heappop(pq)
        if u == t:
            return p
        if u in seen:
            continue
        seen.add(u)
        for v in adj.get(u, ()):
            if v not in seen and v not in fset:
                heapq.heappush(pq, (c + lens[v], v, p + [v]))
    return []


def main() -> int:
    nc_bin = r"D:\Sumo\bin\netconvert.exe" if os.path.isfile(r"D:\Sumo\bin\netconvert.exe") else shutil.which("netconvert")
    assert nc_bin
    # Strip pedestrian crosswalk signals via --tls.discard-simple while guessing arterial intersection TLS cleanly!
    subprocess.run([
        nc_bin,
        "--osm-files", str(OSM),
        "-o", str(NET),
        "--output.street-names", "true",
        "--geometry.remove", "true",
        "--ramps.guess", "true",
        "--junctions.join", "true",
        "--tls.discard-simple", "true",
        "--tls.guess", "true",
        "--tls.guess.threshold", "10",
        "--tls.join", "true",
        "--tls.default-type", "static",
        "--keep-edges.by-vclass", "passenger",
        "--remove-edges.isolated", "true",
        "--no-turnarounds.tls", "true",
        "--no-warnings", "true",
    ], check=True)

    root = ET.parse(NET).getroot()
    edges = {}
    lens = {}
    adj = defaultdict(list)
    tl_by_junc = {}
    for e in root.findall("edge"):
        if e.attrib.get("function") == "internal":
            continue
        lns = e.findall("lane")
        if not lns:
            continue
        eid = e.attrib["id"]
        edges[eid] = {
            "id": eid,
            "name": (e.attrib.get("name") or "").strip(),
            "from": e.attrib.get("from", ""),
            "to": e.attrib.get("to", ""),
            "n_lanes": len(lns),
            "len_m": round(float(lns[0].attrib["length"]), 1),
            "speed": round(float(lns[0].attrib.get("speed", "13.89")), 2),
        }
        lens[eid] = float(lns[0].attrib["length"])
    for c in root.findall("connection"):
        fe, te = c.attrib.get("from", ""), c.attrib.get("to", "")
        if fe in edges and te in edges:
            adj[fe].append(te)
            tl = c.attrib.get("tl", "")
            if tl:
                tl_by_junc[edges[fe]["to"]] = tl

    val_edges = {eid for eid, r in edges.items() if "valència" in r["name"].lower()}
    has_pred = {te for eid in val_edges for te in adj[eid] if te in val_edges}
    starts = [eid for eid in val_edges if eid not in has_pred]
    chain = [starts[0]]
    cur = starts[0]
    while True:
        nxts = [te for te in adj[cur] if te in val_edges and te not in chain]
        if not nxts:
            break
        cur = max(nxts, key=lambda x: edges[x]["n_lanes"])
        chain.append(cur)

    print(f"CLEAN Carrer de València chain ({len(chain)} edges, total {sum(lens[x] for x in chain):.0f} m):")
    for i, eid in enumerate(chain):
        ex = edges[eid]
        tl = tl_by_junc.get(ex["to"], "")
        cross_in = [(e2["id"], e2["name"], e2["n_lanes"], e2["len_m"]) for e2 in edges.values() if e2["to"] == ex["to"] and e2["id"] != eid and "valència" not in e2["name"].lower()]
        print(f"  [{i:2d}] {eid:16s} L={ex['len_m']:5.1f}m {ex['n_lanes']}L -> {ex['to']:32s} TL={tl:26s} | cr_in={cross_in}")

    # Test blocking edge downstream of Passeig de Gràcia or Balmes or Pau Claris
    for blk_idx in (6, 8, 9, 10, 11, 12):
        blk = chain[blk_idx]
        forb = chain[max(1, blk_idx - 2) : blk_idx + 1]
        byp = shortest_path(lens, adj, chain[0], chain[-1], forbid=forb)
        byp_names = []
        for x in byp:
            nm = edges[x]["name"]
            if nm and (not byp_names or byp_names[-1] != nm):
                byp_names.append(nm)
        print(f"\nBlock idx={blk_idx} ({blk}, L={edges[blk]['len_m']}m, {edges[blk]['n_lanes']}L):")
        print(f"  bypass len={len(byp)} edges ({sum(lens[x] for x in byp):.0f}m vs main {sum(lens[x] for x in chain):.0f}m): {byp_names[:10]}")

    # Cross routes for every junction
    print("\n=== CROSS-STREET ROUTES (2-4 edges across València) ===")
    for i, eid in enumerate(chain):
        junc = edges[eid]["to"]
        tl = tl_by_junc.get(junc, "")
        c_ins = [e2 for e2 in edges.values() if e2["to"] == junc and "valència" not in e2["name"].lower()]
        for ci in c_ins:
            nm = ci["name"]
            if not nm or "passatge" in nm.lower():
                continue
            preds = [e3["id"] for e3 in edges.values() if e3["to"] == ci["from"] and e3["name"] == nm and ci["id"] in adj[e3["id"]]]
            nxts = [te for te in adj[ci["id"]] if edges[te]["name"] == nm]
            route = ([preds[0]] if preds else []) + [ci["id"]]
            if nxts:
                route.append(nxts[0])
                nxts2 = [te for te in adj[nxts[0]] if edges[te]["name"] == nm]
                if nxts2:
                    route.append(nxts2[0])
            # Also find downstream cross edges (for faithful Varaiya/Gregoire downstream tracking!)
            dn_cr = [te for te in adj[ci["id"]] if edges[te]["name"] == nm]
            print(f"  J[{i:2d}] TL={tl:26s} street={nm:26s} in={ci['id']:16s} dn={dn_cr[:2]} route={route}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

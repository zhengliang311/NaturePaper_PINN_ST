#!/usr/bin/env python3
"""v4.0 Step 1: Compile REAL OpenStreetMap Urban Arterial Subnetworks (Salt Lake City 700 East & Paris Bd St-Germain)
into clean SUMO 1.26 .net.xml files via /usr/bin/netconvert and extract exact connected arterial edge chains,
signalized TLS IDs, real block lengths, lane counts, cross-streets, and parallel bypass routes!
"""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import time
import xml.etree.ElementTree as ET

OUT_DIR = Path("/home/erzhu419/NaturePaper_PINN_ST_runs/v4_flagship/real_osm_nets")
OUT_DIR.mkdir(parents=True, exist_ok=True)


def compile_and_inspect(tag: str, osm_path: Path, main_name_substr: str, bypass_substrs: list[str]) -> dict:
    net_path = OUT_DIR / f"{tag}.net.xml"
    cmd = [
        "/usr/bin/netconvert",
        "--osm-files", str(osm_path),
        "--output-file", str(net_path),
        "--geometry.remove", "true",
        "--ramps.guess", "true",
        "--junctions.join", "true",
        "--junctions.join-dist", "18",
        "--tls.guess-signals", "true",
        "--tls.discard-simple", "true",
        "--tls.join", "true",
        "--tls.default-type", "static",
        "--keep-edges.by-vclass", "passenger",
        "--remove-edges.isolated", "true",
        "--no-turnarounds.tls", "true",
        "--no-warnings", "true",
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)

    tree = ET.parse(net_path)
    root = tree.getroot()

    edges = {}
    out_adj = {}
    in_adj = {}
    for e in root.findall("edge"):
        if e.attrib.get("function") == "internal":
            continue
        eid = e.attrib["id"]
        lanes = e.findall("lane")
        if not lanes:
            continue
        length = float(lanes[0].attrib.get("length", "0"))
        speed = float(lanes[0].attrib.get("speed", "13.89"))
        name = e.attrib.get("name", "")
        fr, to = e.attrib.get("from", ""), e.attrib.get("to", "")
        edges[eid] = {"id": eid, "name": name, "from": fr, "to": to, "lanes": len(lanes), "len_m": round(length, 1), "speed": round(speed, 2)}
        out_adj.setdefault(fr, []).append(eid)
        in_adj.setdefault(to, []).append(eid)

    junctions = {}
    for j in root.findall("junction"):
        if j.attrib.get("type") == "internal":
            continue
        junctions[j.attrib["id"]] = {
            "id": j.attrib["id"], "type": j.attrib.get("type", ""),
            "x": round(float(j.attrib.get("x", "0")), 1),
            "y": round(float(j.attrib.get("y", "0")), 1),
        }

    tls_info = {}
    for tl in root.findall("tlLogic"):
        tid = tl.attrib["id"]
        phases = [(float(p.attrib["duration"]), p.attrib["state"]) for p in tl.findall("phase")]
        tls_info[tid] = {"n_phases": len(phases), "n_links": len(phases[0][1]) if phases else 0, "cycle_s": round(sum(d for d, _ in phases), 1)}

    # Build directed edge-to-edge connections map
    conns = {}
    for c in root.findall("connection"):
        fe, te = c.attrib.get("from", ""), c.attrib.get("to", "")
        if fe in edges and te in edges:
            conns.setdefault(fe, set()).add(te)

    # Find longest connected simple path of edges matching main_name_substr!
    main_edges = [eid for eid, ed in edges.items() if main_name_substr.lower() in ed["name"].lower()]
    main_set = set(main_edges)

    def longest_chain_from(start_e: str) -> list[str]:
        # BFS/DFS with memoized greedy longest simple path (main arterial is DAG-like per direction!)
        best = [start_e]
        stack = [(start_e, [start_e])]
        steps = 0
        while stack and steps < 5000:
            steps += 1
            cur, path = stack.pop()
            if len(path) > len(best):
                best = path
            for nxt in conns.get(cur, ()):
                if nxt in main_set and nxt not in path:
                    # Avoid immediate U-turn (reverse edge -e or back to cur's from node)
                    if edges[nxt]["to"] == edges[cur]["from"]:
                        continue
                    stack.append((nxt, path + [nxt]))
        return best

    # Find top 2 opposite-direction chains (e.g., NB & SB on 700 East, or EB on Bd St-Germain)
    chains = []
    seen_sets = []
    for me in main_edges:
        ch = longest_chain_from(me)
        ch_set = set(ch)
        if len(ch) >= 4 and all(len(ch_set & s) < 0.5 * len(ch_set) for s in seen_sets):
            chains.append(ch)
            seen_sets.append(ch_set)
    chains.sort(key=lambda c: sum(edges[e]["len_m"] for e in c), reverse=True)

    chain_summaries = []
    for ch in chains[:3]:
        tot_len = round(sum(edges[e]["len_m"] for e in ch), 1)
        tls_on_chain = []
        for e in ch:
            to_j = edges[e]["to"]
            if to_j in tls_info and to_j not in tls_on_chain:
                tls_on_chain.append(to_j)
        # Find cross streets entering each TLS along the chain!
        cross_details = []
        for tid in tls_on_chain:
            inc = [edges[ie] for ie in in_adj.get(tid, []) if ie not in ch and main_name_substr.lower() not in edges[ie]["name"].lower()]
            outc = [edges[oe] for oe in out_adj.get(tid, []) if oe not in ch and main_name_substr.lower() not in edges[oe]["name"].lower()]
            cross_details.append({
                "tls_id": tid, "xy": (junctions[tid]["x"], junctions[tid]["y"]),
                "tls_links": tls_info[tid]["n_links"],
                "in_cross": [(x["id"], x["name"], x["lanes"], x["len_m"]) for x in inc[:4]],
                "out_cross": [(x["id"], x["name"], x["lanes"], x["len_m"]) for x in outc[:4]],
            })
        chain_summaries.append({
            "n_edges": len(ch), "total_len_m": tot_len, "n_tls": len(tls_on_chain),
            "edges": [{"id": e, "from": edges[e]["from"], "to": edges[e]["to"], "lanes": edges[e]["lanes"], "len_m": edges[e]["len_m"], "speed": edges[e]["speed"], "to_is_tls": edges[e]["to"] in tls_info} for e in ch],
            "tls_crossings": cross_details,
        })

    # Find bypass street edge counts
    bypass_found = {bs: [eid for eid, ed in edges.items() if bs.lower() in ed["name"].lower()][:6] for bs in bypass_substrs}

    return {
        "tag": tag, "net_file": str(net_path), "net_bytes": net_path.stat().st_size,
        "n_edges": len(edges), "n_junctions": len(junctions), "n_tls": len(tls_info),
        "n_main_edges": len(main_edges), "top_chains": chain_summaries, "bypass_sample": bypass_found,
    }


def main() -> int:
    t0 = time.monotonic()
    slc_res = compile_and_inspect("slc_700e_real", OUT_DIR / "slc_700e_merged_real.osm", "700 East", ["900 East", "500 East", "2100 South", "1300 South", "1700 South", "2700 South", "3300 South"])
    par_res = compile_and_inspect("paris_bsg_real", OUT_DIR / "paris_bsg_arterial_real.osm", "Saint-Germain", ["Vaugirard", "Saint-Michel", "Rennes", "Raspail", "Tournelle", "Hôtel de Ville"])
    out = {"stage": "v4_real_osm_sumo_net_build", "slc_700e": slc_res, "paris_bsg": par_res, "elapsed_s": round(time.monotonic() - t0, 2)}
    txt = json.dumps(out, indent=2)
    (OUT_DIR / "real_osm_net_topology.json").write_text(txt, encoding="utf-8")
    print("===SUMMARY_JSON_START===")
    print(txt)
    print("===SUMMARY_JSON_END===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

import pathlib, xml.etree.ElementTree as ET
from collections import defaultdict

out = pathlib.Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST\artifacts\local_data\real_osm_v4")

def check_turns(net_name: str, cross_edges: list[str], main_sub: str, main_end: str):
    root = ET.parse(out / net_name).getroot()
    edges = {e.attrib["id"]: e.attrib.get("name", "") for e in root.findall("edge") if e.attrib.get("function") != "internal"}
    adj = defaultdict(list)
    for c in root.findall("connection"):
        fe, te = c.attrib.get("from", ""), c.attrib.get("to", "")
        if fe in edges and te in edges:
            adj[fe].append((te, c.attrib.get("dir", "")))
    print(f"=== TURNS ONTO {main_sub} ({net_name}) ===")
    for ce in cross_edges:
        turns = [(te, d, edges[te]) for te, d in adj.get(ce, []) if main_sub.lower() in edges[te].lower()]
        print(f"  from {ce:16s} ({edges.get(ce,''):22s}) -> {turns}")

check_turns("slc_700e_central_real.net.xml", ["-10141812#2", "1024402663", "-1190619694", "1190619691#0", "1190759526#0", "1445777469#0"], "700 East", "143652158#0")
check_turns("paris_bsg_real.net.xml", ["102440303#0", "22706102", "-34676749", "19780809#0", "698217134"], "Saint-Germain", "1458763288")

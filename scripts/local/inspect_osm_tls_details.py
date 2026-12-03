import pathlib, xml.etree.ElementTree as ET
from collections import defaultdict

out = pathlib.Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST\artifacts\local_data\real_osm_v4")

def inspect_tls_and_cross(net_name: str, main_edges_set: set[str], main_sub: str):
    root = ET.parse(out / net_name).getroot()
    edges = {}
    for e in root.findall("edge"):
        if e.attrib.get("function") == "internal": continue
        lanes = e.findall("lane")
        if not lanes: continue
        edges[e.attrib["id"]] = {
            "id": e.attrib["id"], "name": e.attrib.get("name", ""),
            "from": e.attrib["from"], "to": e.attrib["to"],
            "lanes": len(lanes), "len_m": round(float(lanes[0].attrib["length"]), 1),
        }
    adj = defaultdict(list)
    rev = defaultdict(list)
    tl_conns = defaultdict(list)
    for c in root.findall("connection"):
        fe, te = c.attrib.get("from", ""), c.attrib.get("to", "")
        if fe in edges and te in edges:
            adj[fe].append(te); rev[te].append(fe)
        tl = c.attrib.get("tl")
        if tl and fe in edges and te in edges:
            tl_conns[tl].append((int(c.attrib["linkIndex"]), fe, te, c.attrib.get("dir", ""), edges[fe]["name"], edges[te]["name"]))

    # Find which tl IDs control any edge in main_edges_set!
    print(f"\n=== TLS ON MAIN ROUTE: {net_name} ===")
    ordered_tls = []
    seen = set()
    for me in main_edges_set:
        for tl, lst in tl_conns.items():
            if tl not in seen and any(fe == me for _, fe, _, _, _, _ in lst):
                seen.add(tl); ordered_tls.append(tl)
    for tl in ordered_tls:
        lst = sorted(tl_conns[tl])
        main_idx = sorted(set(i for i, fe, te, d, fn, tn in lst if main_sub.lower() in fn.lower()))
        cross_idx = sorted(set(i for i, fe, te, d, fn, tn in lst if main_sub.lower() not in fn.lower()))
        cross_edges = sorted(set((fe, te, fn, tn, d) for _, fe, te, d, fn, tn in lst if main_sub.lower() not in fn.lower() and main_sub.lower() not in tn.lower()))
        # Also extend each cross edge 1 hop back and 1 hop forward so vehicles have >= 120 m entry & exit!
        print(f"  TL {tl:50s} total={len(lst):2d} main_idx={len(main_idx):2d} cross_idx={len(cross_idx):2d}")
        for fe, te, fn, tn, d in cross_edges[:6]:
            prevs = [p for p in rev.get(fe, ()) if p != te and main_sub.lower() not in edges[p]["name"].lower()]
            nexts = [n for n in adj.get(te, ()) if n != fe and main_sub.lower() not in edges[n]["name"].lower()]
            print(f"      CROSS ({d}): {fe} ({fn}, L={edges[fe]['len_m']}m, ln={edges[fe]['lanes']}) -> {te} ({tn}, L={edges[te]['len_m']}m) | prev={prevs[:2]} next={nexts[:2]}")

slc_nb = ['1277932272', '143647433#0', '143647433#2', '143647433#3', '1190592717', '727003034#0', '1190619814', '1190619813', '143647434#0', '143647434#2', '143647434#3', '1024402665#0', '1024402669#0', '1115168520', '1024402666#0', '552467155#0', '552467147', '382414712#0', '143652158#0']
par_eb = ['204056326#0', '34856561#0', '34856561#2', '204056329#0', '204056329#4', '668237354', '1188653754', '204056319#0', '123332686#0', '625387390', '625397236#0', '204056332#0', '1306546897', '1458763288']
inspect_tls_and_cross("slc_700e_central_real.net.xml", slc_nb, "700 East")
inspect_tls_and_cross("paris_bsg_real.net.xml", par_eb, "Saint-Germain")

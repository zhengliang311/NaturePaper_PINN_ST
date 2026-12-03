import heapq, pathlib, xml.etree.ElementTree as ET
from collections import defaultdict

out = pathlib.Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST\artifacts\local_data\real_osm_v4")

def load_net(name: str):
    root = ET.parse(out / name).getroot()
    edges = {}
    for e in root.findall("edge"):
        if e.attrib.get("function") == "internal": continue
        lanes = e.findall("lane")
        if not lanes: continue
        edges[e.attrib["id"]] = {
            "id": e.attrib["id"], "name": e.attrib.get("name", ""),
            "from": e.attrib["from"], "to": e.attrib["to"],
            "lanes": len(lanes), "len_m": float(lanes[0].attrib["length"]),
            "speed": float(lanes[0].attrib["speed"]),
        }
    adj = defaultdict(list)
    tl_links = defaultdict(list)
    for c in root.findall("connection"):
        fe, te = c.attrib.get("from", ""), c.attrib.get("to", "")
        if fe in edges and te in edges:
            adj[fe].append(te)
        tl = c.attrib.get("tl")
        if tl and fe in edges and te in edges:
            tl_links[tl].append({
                "idx": int(c.attrib["linkIndex"]), "from": fe, "to": te,
                "from_name": edges[fe]["name"], "to_name": edges[te]["name"],
                "dir": c.attrib.get("dir", ""),
            })
    return edges, adj, tl_links

def shortest_path(edges, adj, start_e: str, end_e: str, forbid: set[str] | None = None) -> list[str] | None:
    forbid = forbid or set()
    pq = [(edges[start_e]["len_m"], start_e, [start_e])]
    seen = set()
    while pq:
        cost, cur, path = heapq.heappop(pq)
        if cur == end_e: return path
        if cur in seen: continue
        seen.add(cur)
        for nx in adj.get(cur, ()):
            if nx in seen or nx in forbid: continue
            heapq.heappush(pq, (cost + edges[nx]["len_m"], nx, path + [nx]))
    return None

# 1. SLC 700 East
edges, adj, tl_links = load_net("slc_700e_central_real.net.xml")
print("=== SLC 700 EAST ROUTES ===")
nb = shortest_path(edges, adj, "1277932272", "143652158#0")
sb = shortest_path(edges, adj, "1127754132#0", "363676807#0")
print(f"SLC NB ({len(nb)} edges, {sum(edges[e]['len_m'] for e in nb):.0f}m):", nb)
print(f"SLC SB ({len(sb)} edges, {sum(edges[e]['len_m'] for e in sb):.0f}m):", sb)
# Bypass NB avoiding 600S->500S (1024402669#0) and 800S->600S (143647434#0)!
nb_byp = shortest_path(edges, adj, "1277932272", "143652158#0", forbid={"1024402669#0", "143647434#0", "727003034#0"})
print("SLC NB bypass:", None if not nb_byp else (len(nb_byp), round(sum(edges[e]["len_m"] for e in nb_byp)), list(dict.fromkeys(edges[e]["name"] for e in nb_byp if edges[e]["name"]))))
# Check cross-street routes through the 5 key TLS: 900S, 800S, 600S, 500S, 400S
slc_tls = [
    ("900S", "cluster_1571999229_441043067"),
    ("800S", "cluster_1571999242_83600875"),
    ("600S", "cluster_1571999247_83630614"),
    ("500S", "cluster_1571999274_83547463"),
    ("400S", "cluster_1218569096_1218569186_1571999294_1571999298"),
]
for lbl, tid in slc_tls:
    lks = tl_links[tid]
    cross_pairs = sorted(set((l["from"], l["to"], l["from_name"]) for l in lks if "700 east" not in l["from_name"].lower() and "700 east" not in l["to_name"].lower() and l["dir"] == "s"))
    print(f"  SLC {lbl} ({tid[:26]}): n_links={len(lks)}, cross_through={cross_pairs[:4]}")

# 2. Paris Boulevard Saint-Germain
edges_p, adj_p, tl_p = load_net("paris_bsg_real.net.xml")
print("\n=== PARIS BD SAINT-GERMAIN ROUTES ===")
eb = shortest_path(edges_p, adj_p, "204056326#0", "1458763288")
print(f"Paris EB ({len(eb)} edges, {sum(edges_p[e]['len_m'] for e in eb):.0f}m):", eb)
# Bypass EB avoiding Bd St-Michel->Rue St-Jacques (204056319#0, 1188653754) AND Odéon->St-Michel (204056329#4)
eb_byp = shortest_path(edges_p, adj_p, "204056326#0", "1458763288", forbid={"204056319#0", "1188653754", "204056329#4"})
print("Paris EB bypass:", None if not eb_byp else (len(eb_byp), round(sum(edges_p[e]["len_m"] for e in eb_byp)), list(dict.fromkeys(edges_p[e]["name"] for e in eb_byp if edges_p[e]["name"]))))
# Check cross-street routes through Paris TLS along Bd St-Germain!
par_tls = [
    ("P1_Four", "24958030"),
    ("P2_Seine", "1756761496"),
    ("P3_Odeon", "cluster_2496113388_24983568_24983651_5904976363"),
    ("P4_Danton", "367505"),
    ("P5_StMichel", "367506"),
    ("P6_StJacques", "470132"),
    ("P7_Monge", "cluster_13386290429_13386290430_470137"),
]
for lbl, tid in par_tls:
    lks = tl_p[tid]
    cross_pairs = sorted(set((l["from"], l["to"], l["from_name"], l["to_name"], l["dir"]) for l in lks if "saint-germain" not in l["from_name"].lower() and "saint-germain" not in l["to_name"].lower()))
    print(f"  Paris {lbl} ({tid[:26]}): n_links={len(lks)}, cross_moves={cross_pairs[:4]}")

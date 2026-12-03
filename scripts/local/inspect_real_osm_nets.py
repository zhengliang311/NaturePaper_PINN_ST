import json, pathlib, subprocess, xml.etree.ElementTree as ET

out = pathlib.Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST\artifacts\local_data\real_osm_v4")
res_all = {}
for tag, osm, main_sub, bypass in [
    ("slc_700e_real", "slc_700e_merged_real.osm", "700 East", ["900 East", "500 East", "2100 South", "1300 South", "1700 South", "2700 South", "3300 South"]),
    ("paris_bsg_real", "paris_bsg_arterial_real.osm", "Saint-Germain", ["Vaugirard", "Saint-Michel", "Rennes", "Raspail", "Tournelle", "Université"]),
]:
    net = out / f"{tag}.net.xml"
    subprocess.run([
        r"D:\Sumo\bin\netconvert.exe", "--osm-files", str(out / osm), "--output-file", str(net),
        "--geometry.remove", "true", "--ramps.guess", "true", "--junctions.join", "true", "--junctions.join-dist", "18",
        "--tls.guess-signals", "true", "--tls.discard-simple", "true", "--tls.join", "true", "--tls.default-type", "static",
        "--keep-edges.by-vclass", "passenger", "--remove-edges.isolated", "true", "--no-turnarounds.tls", "true", "--output.street-names", "true", "--no-warnings", "true",
    ], check=True)
    root = ET.parse(net).getroot()
    edges, in_adj, out_adj = {}, {}, {}
    for e in root.findall("edge"):
        if e.attrib.get("function") == "internal":
            continue
        lanes = e.findall("lane")
        if not lanes:
            continue
        eid = e.attrib["id"]
        edges[eid] = {
            "id": eid, "name": e.attrib.get("name", ""), "from": e.attrib["from"], "to": e.attrib["to"],
            "lanes": len(lanes), "len_m": round(float(lanes[0].attrib["length"]), 1), "speed": round(float(lanes[0].attrib["speed"]), 2),
        }
        out_adj.setdefault(e.attrib["from"], []).append(eid)
        in_adj.setdefault(e.attrib["to"], []).append(eid)
    tls = {tl.attrib["id"]: len(tl.findall("phase")[0].attrib["state"]) for tl in root.findall("tlLogic") if tl.findall("phase")}
    conns = {}
    for c in root.findall("connection"):
        fe, te = c.attrib.get("from", ""), c.attrib.get("to", "")
        if fe in edges and te in edges:
            conns.setdefault(fe, set()).add(te)
    main_e = [eid for eid, ed in edges.items() if main_sub.lower() in ed["name"].lower()]
    main_set = set(main_e)

    def longest(s):
        best = [s]
        st = [(s, [s])]
        k = 0
        while st and k < 6000:
            k += 1
            cur, p = st.pop()
            if len(p) > len(best):
                best = p
            for nx in conns.get(cur, ()):
                if nx in main_set and nx not in p and edges[nx]["to"] != edges[cur]["from"]:
                    st.append((nx, p + [nx]))
        return best

    chains, seen = [], []
    for me in main_e:
        ch = longest(me)
        cs = set(ch)
        if len(ch) >= 4 and all(len(cs & s) < 0.5 * len(cs) for s in seen):
            chains.append(ch)
            seen.append(cs)
    chains.sort(key=lambda c: sum(edges[e]["len_m"] for e in c), reverse=True)
    print(f"=== {tag} === net={net.stat().st_size} B, edges={len(edges)}, tls={len(tls)}, main_edges={len(main_e)}")
    c_out = []
    for ci, ch in enumerate(chains[:3]):
        tls_on = []
        for e in ch:
            if edges[e]["to"] in tls and edges[e]["to"] not in tls_on:
                tls_on.append(edges[e]["to"])
        tot = sum(edges[e]["len_m"] for e in ch)
        print(f"  Chain {ci}: {len(ch)} edges, total={tot:.0f} m, n_tls={len(tls_on)}")
        for e in ch:
            ed = edges[e]
            flag = " [TLS]" if ed["to"] in tls else ""
            x_in = [edges[ie]["name"] or ie for ie in in_adj.get(ed["to"], []) if ie != e and main_sub.lower() not in edges[ie]["name"].lower()]
            x_str = f" cross_in={list(dict.fromkeys(x_in))[:3]}" if flag and x_in else ""
            print(f"    {e:16s} L={ed['len_m']:6.1f}m lanes={ed['lanes']} v={ed['speed']:5.2f} -> {ed['to'][:18]:18s}{flag}{x_str}")
        c_out.append({"n_edges": len(ch), "total_len_m": round(tot, 1), "n_tls": len(tls_on), "tls_ids": tls_on, "edges": [edges[e] for e in ch]})
    res_all[tag] = {"n_edges": len(edges), "n_tls": len(tls), "chains": c_out}

(out / "local_osm_topology_report.json").write_text(json.dumps(res_all, indent=2), encoding="utf-8")

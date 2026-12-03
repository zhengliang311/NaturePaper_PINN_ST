import pathlib, xml.etree.ElementTree as ET

out = pathlib.Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST\artifacts\local_data\real_osm_v4")
for tag in ["slc_700e_real", "paris_bsg_real"]:
    root = ET.parse(out / f"{tag}.net.xml").getroot()
    jmap = {j.attrib["id"]: j.attrib for j in root.findall("junction") if j.attrib.get("type") != "internal"}
    edges = {e.attrib["id"]: e.attrib for e in root.findall("edge") if e.attrib.get("function") != "internal"}
    tls_ids = {tl.attrib["id"] for tl in root.findall("tlLogic")}
    tl_juncs = [jid for jid, ja in jmap.items() if "traffic_light" in ja.get("type", "") or jid in tls_ids]
    print(f"=== {tag} === total_junc={len(jmap)}, tl_juncs={len(tl_juncs)}, tlLogic={len(tls_ids)}")
    rows = []
    for jid in tl_juncs:
        inc = [edges[e]["name"] for e in edges if edges[e]["to"] == jid and edges[e].get("name")]
        outc = [edges[e]["name"] for e in edges if edges[e]["from"] == jid and edges[e].get("name")]
        st = sorted(set(inc + outc))
        x, y = float(jmap[jid]["x"]), float(jmap[jid]["y"])
        rows.append((y if "slc" in tag else x, jid, x, y, st))
    rows.sort()
    for _, jid, x, y, st in rows:
        if any(k in " ".join(st).lower() for k in ["700 east", "saint-germain", "vaugirard", "900 east", "500 east", "monge", "saint-michel", "rennes", "raspail"]):
            print(f"  TLS {jid:34s} xy=({x:7.1f},{y:7.1f}) streets={st}")

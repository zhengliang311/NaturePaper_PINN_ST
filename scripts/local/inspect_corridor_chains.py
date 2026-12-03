import pathlib, xml.etree.ElementTree as ET

out = pathlib.Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST\artifacts\local_data\real_osm_v4")

def inspect_corridor(net_name: str, street_key: str, y_range=None, x_range=None):
    root = ET.parse(out / net_name).getroot()
    edges = {}
    for e in root.findall("edge"):
        if e.attrib.get("function") == "internal":
            continue
        lanes = e.findall("lane")
        if not lanes:
            continue
        edges[e.attrib["id"]] = {
            "id": e.attrib["id"], "name": e.attrib.get("name", ""),
            "from": e.attrib["from"], "to": e.attrib["to"],
            "lanes": len(lanes), "len_m": round(float(lanes[0].attrib["length"]), 1),
            "speed": round(float(lanes[0].attrib["speed"]), 2),
        }
    jmap = {j.attrib["id"]: (float(j.attrib["x"]), float(j.attrib["y"]), j.attrib.get("type", ""))
            for j in root.findall("junction") if j.attrib.get("type") != "internal"}
    tls_map = {}
    for tl in root.findall("tlLogic"):
        ph = tl.findall("phase")
        tls_map[tl.attrib["id"]] = len(ph[0].attrib["state"]) if ph else 0
    conns = {}
    for c in root.findall("connection"):
        fe, te = c.attrib.get("from", ""), c.attrib.get("to", "")
        if fe in edges and te in edges:
            conns.setdefault(fe, set()).add(te)

    print(f"\n================ {net_name} ({street_key}) ================")
    cand = []
    for eid, ed in edges.items():
        if street_key.lower() not in ed["name"].lower():
            continue
        x1, y1, _ = jmap[ed["from"]]
        x2, y2, _ = jmap[ed["to"]]
        if y_range and not (y_range[0] <= 0.5 * (y1 + y2) <= y_range[1]):
            continue
        if x_range and not (x_range[0] <= 0.5 * (x1 + x2) <= x_range[1]):
            continue
        cand.append((eid, y1, y2, x1, x2, ed))
    # Sort by direction!
    for dir_lbl, filt in [("NB/EB (+)", lambda r: (r[2] > r[1]) if y_range else (r[4] > r[3])),
                          ("SB/WB (-)", lambda r: (r[2] < r[1]) if y_range else (r[4] < r[3]))]:
        sub = [r for r in cand if filt(r)]
        sub.sort(key=lambda r: (r[1] if y_range else r[3]))
        print(f"  --- Direction {dir_lbl}: {len(sub)} edges ---")
        for eid, y1, y2, x1, x2, ed in sub:
            tl = " [TLS]" if (ed["to"] in tls_map or "traffic_light" in jmap[ed["to"]][2]) else ""
            nxt_main = [nx for nx in conns.get(eid, ()) if street_key.lower() in edges[nx]["name"].lower()]
            print(f"    {eid:18s} L={ed['len_m']:6.1f}m ln={ed['lanes']} v={ed['speed']:5.2f} y=({y1:6.0f}->{y2:6.0f}) x=({x1:6.0f}->{x2:6.0f}) to={ed['to'][:22]:22s}{tl} nxt={nxt_main}")

inspect_corridor("slc_700e_central_real.net.xml", "700 East", y_range=(2800, 5300))
inspect_corridor("paris_bsg_real.net.xml", "Saint-Germain", x_range=(550, 2600))

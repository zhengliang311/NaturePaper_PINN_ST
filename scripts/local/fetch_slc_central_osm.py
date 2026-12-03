import pathlib, subprocess, urllib.parse, urllib.request, xml.etree.ElementTree as ET

out = pathlib.Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST\artifacts\local_data\real_osm_v4")
tiles = [
    ("south", "40.723,-111.880,40.743,-111.862"),
    ("north", "40.742,-111.880,40.762,-111.862"),
]
nodes, ways = {}, {}
for tag, bb in tiles:
    q = f'[out:xml][timeout:25];(way["highway"~"^(primary|secondary|tertiary|trunk|primary_link|secondary_link|tertiary_link)$"]({bb});node["highway"="traffic_signals"]({bb}););(._;>;);out body;'
    url = "https://maps.mail.ru/osm/tools/overpass/api/interpreter?data=" + urllib.parse.quote(q)
    req = urllib.request.Request(url, headers={"User-Agent": "NatureCitiesResearch/4.0"})
    data = urllib.request.urlopen(req, timeout=35).read()
    print(f"Tile {tag}: {len(data)} bytes")
    root = ET.fromstring(data)
    for n in root.findall("node"):
        nodes[n.attrib["id"]] = n
    for w in root.findall("way"):
        ways[w.attrib["id"]] = w

merged = ET.Element("osm", version="0.6", generator="NatureCitiesV4")
for n in nodes.values():
    merged.append(n)
for w in ways.values():
    merged.append(w)
osm = out / "slc_700e_central_real.osm"
ET.ElementTree(merged).write(osm, encoding="utf-8", xml_declaration=True)
print(f"Merged slc_700e_central_real.osm: {len(nodes)} nodes, {len(ways)} ways, {osm.stat().st_size} bytes")

net = out / "slc_700e_central_real.net.xml"
subprocess.run([
    r"D:\Sumo\bin\netconvert.exe", "--osm-files", str(osm), "--output-file", str(net),
    "--geometry.remove", "true", "--ramps.guess", "true", "--junctions.join", "true", "--junctions.join-dist", "22",
    "--tls.guess-signals", "true", "--tls.discard-simple", "true", "--tls.join", "true", "--tls.default-type", "static",
    "--keep-edges.by-vclass", "passenger", "--remove-edges.isolated", "true", "--no-turnarounds.tls", "true",
    "--output.street-names", "true", "--no-warnings", "true",
], check=True)

root = ET.parse(net).getroot()
jmap = {j.attrib["id"]: j.attrib for j in root.findall("junction") if j.attrib.get("type") != "internal"}
edges = {e.attrib["id"]: e.attrib for e in root.findall("edge") if e.attrib.get("function") != "internal"}
tls_ids = {tl.attrib["id"] for tl in root.findall("tlLogic")}
rows = []
for jid, ja in jmap.items():
    if "traffic_light" in ja.get("type", "") or jid in tls_ids:
        st = sorted(set(edges[e]["name"] for e in edges if (edges[e]["to"] == jid or edges[e]["from"] == jid) and edges[e].get("name")))
        if any("700 east" in s.lower() for s in st):
            rows.append((float(ja["y"]), jid, float(ja["x"]), st))
rows.sort()
print(f"SLC 700 East central: edges={len(edges)}, total_tls={len(tls_ids)}, 700E_tls={len(rows)}")
prev_y = None
for y, jid, x, st in rows:
    dy = f" (+{y - prev_y:.0f}m)" if prev_y is not None else ""
    print(f"  TLS {jid:46s} xy=({x:6.1f},{y:7.1f}){dy:10s} streets={st}")
    prev_y = y

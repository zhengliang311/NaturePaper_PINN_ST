import base64, lzma, pathlib, re

d = pathlib.Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST\artifacts\local_data\real_osm_v4")
BAD = {"container", "cable_car", "subway", "aircraft", "wheelchair", "scooter", "drone"}

for fn in ["slc_700e_central_real.net.xml", "paris_bsg_real.net.xml"]:
    txt = (d / fn).read_text(encoding="utf-8")
    def fix_dis(m):
        toks = [t for t in m.group(1).split() if t not in BAD]
        return f'disallow="{" ".join(toks)}"' if toks else ""
    txt = re.sub(r'disallow="([^"]+)"', fix_dis, txt)
    # Also strip unnecessary 1.25 version string if needed? Wait: SUMO reads version="1.20" cleanly!
    txt = txt.replace('version="1.20"', 'version="1.16"').replace('version="1.25"', 'version="1.16"')
    txt = re.sub(r">\s+<", "><", txt)
    out_p = d / fn.replace(".net.xml", "_compat.net.xml")
    out_p.write_text(txt, encoding="utf-8")
    b64 = base64.b64encode(lzma.compress(txt.encode("utf-8"), preset=9))
    print(f"{out_p.name}: raw={len(txt):,} B, lzma_b64={len(b64):,} B")

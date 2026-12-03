import json, pathlib, urllib.parse, urllib.request
import numpy as np

out = {}
for tag, ids in [
    ("Bd_St_Germain", ["157", "159", "160", "161", "164", "165"]),
    ("Bd_St_Michel", ["36", "37", "38", "39", "579", "580"]),
    ("St_Jacques", ["57", "58", "595"]),
    ("Monge", ["99", "100", "211", "212"]),
    ("Rennes", ["93", "96", "181", "182", "183", "184"]),
]:
    w = "(" + " OR ".join(f'iu_ac="{i}"' for i in ids) + ") AND q > 50"
    u = "https://opendata.paris.fr/api/explore/v2.1/catalog/datasets/comptages-routiers-permanents/records?select=iu_ac,libelle,q,k,t_1h&where=" + urllib.parse.quote(w) + "&limit=100"
    r = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "NatureCitiesV4"}), timeout=20).read().decode())
    qs = [float(x["q"]) for x in r.get("results", []) if x.get("q") is not None]
    out[tag] = {
        "iu_ac": ids, "n": len(qs),
        "mean": round(float(np.mean(qs)), 1) if qs else None,
        "p50": round(float(np.median(qs)), 1) if qs else None,
        "p75": round(float(np.quantile(qs, 0.75)), 1) if qs else None,
        "p90": round(float(np.quantile(qs, 0.90)), 1) if qs else None,
    }
p = pathlib.Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST\artifacts\remote_evidence\v4_flagship_20261202\paris_bsg_empirical_flow_receipt.json")
p.parent.mkdir(parents=True, exist_ok=True)
p.write_text(json.dumps(out, indent=2), encoding="utf-8")
print(json.dumps(out, indent=2))

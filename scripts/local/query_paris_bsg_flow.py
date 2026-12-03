import json, urllib.parse, urllib.request
import numpy as np

for kw in ["GERMAIN", "MICHEL", "Germain", "St_Germain", "St_Michel", "Ecoles", "Monge", "Danton", "Raspail"]:
    w = f'search(libelle, "{kw}") AND q > 50'
    u = "https://opendata.paris.fr/api/explore/v2.1/catalog/datasets/comptages-routiers-permanents/records?select=libelle,q,k,t_1h&where=" + urllib.parse.quote(w) + "&limit=100"
    r = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "NatureCitiesV4"}), timeout=20).read().decode())
    res = r.get("results", [])
    qs = [float(x["q"]) for x in res if x.get("q") is not None]
    libs = sorted(set(x["libelle"] for x in res))
    if qs:
        print(f"{kw:12s}: n={len(qs):3d} total={r.get('total_count'):7d} libs={libs[:5]} mean={np.mean(qs):6.1f} p75={np.quantile(qs,0.75):6.1f} p90={np.quantile(qs,0.90):6.1f} max={max(qs):6.1f}")
    else:
        print(f"{kw:12s}: 0")

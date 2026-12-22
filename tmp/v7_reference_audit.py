"""Read-only bibliographic retrieval; no scientific data or experiments."""
import concurrent.futures as cf
import json
from pathlib import Path
import urllib.request
import urllib.parse

ROOT = Path(__file__).resolve().parents[1]
rows = json.loads((ROOT / 'paper/v7_verified_bibliography.json').read_text(encoding='utf-8'))

def fetch(row):
    out = dict(row)
    doi = row.get('doi', '')
    if not doi.startswith('10.'):
        out['retrieval'] = 'non-Crossref item; primary source checked separately'
        return out
    api = 'https://api.datacite.org/dois/' if doi.startswith(('10.21949/', '10.5281/')) else 'https://api.crossref.org/works/'
    url = api + urllib.parse.quote(doi, safe='')
    out['metadata_url'] = url
    try:
        req = urllib.request.Request(url, headers={'User-Agent':'ScholarlyBibliographyAudit/1.0'})
        with urllib.request.urlopen(req, timeout=25) as r:
            data = json.load(r)
        msg = data['data']['attributes'] if 'datacite' in api else data['message']
        out['metadata'] = {k:msg.get(k) for k in ('DOI','doi','title','titles','author','creators','container-title','volume','issue','page','article-number','published','published-print','published-online','publicationYear','publisher','URL','url','abstract','descriptions')}
        out['retrieval'] = 'success'
    except Exception as exc:
        out['retrieval'] = str(exc)
    return out

with cf.ThreadPoolExecutor(max_workers=5) as pool:
    results = list(pool.map(fetch, rows))
dest = ROOT/'tmp/v7_bibliography_metadata.json'
dest.write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
for r in results:
    m=r.get('metadata',{})
    print(r['num'],r['retrieval'],m.get('title',m.get('titles')),m.get('volume'),m.get('issue'),m.get('page'),m.get('published',m.get('publicationYear')))

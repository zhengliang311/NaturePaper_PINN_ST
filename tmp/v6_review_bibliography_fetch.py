"""Read-only publisher metadata check for the 48 references under review."""
import concurrent.futures as cf
import json
from pathlib import Path
import urllib.request
import urllib.parse

ROOT = Path(__file__).resolve().parents[1]
rows = json.loads((ROOT / 'paper/v6_verified_bibliography.json').read_text(encoding='utf-8'))

def fetch(row):
    out = dict(row)
    if not row['doi']:
        out['verification'] = 'primary non-DOI source required'
        return out
    url = 'https://api.crossref.org/works/' + urllib.parse.quote(row['doi'], safe='')
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'PaperBibliographyReview/1.0'})
        with urllib.request.urlopen(req, timeout=30) as response:
            msg = json.load(response)['message']
        out['metadata_source'] = url
        out['metadata'] = {k:msg.get(k) for k in ('DOI','title','author','container-title','volume','issue','page','article-number','published','published-print','published-online','URL','link','abstract')}
        out['verification'] = 'metadata retrieved'
    except Exception as exc:
        out['verification'] = str(exc)
    return out

with cf.ThreadPoolExecutor(max_workers=5) as pool:
    result = list(pool.map(fetch, rows))
dest = ROOT / 'tmp/v6_bibliography_metadata.json'
dest.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
for r in result:
    m = r.get('metadata', {})
    authors = '; '.join(a.get('given','')+' '+a.get('family','') for a in m.get('author') or [])
    print(r['num'], r['verification'], m.get('title'), '|', authors, '|', m.get('container-title'), m.get('volume'), m.get('issue'), m.get('page'), m.get('article-number'), m.get('published'))

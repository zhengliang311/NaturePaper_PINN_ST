"""Bounded artificial topology fixture and read-only compact artifact checks."""
from pathlib import Path
import collections, csv, importlib.util, json, re, sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts/remote/v9_elevation'))
import compute_v9_40city_dual_scale as topo

# A supported northern-city latitude; two signal nodes less than 25 m apart
# are in longitude cells two apart, outside the implementation's 3x3 search.
c = 25/111000
lat = 48.85
nodes = [
    {'type':'node','id':1,'lat':lat,'lon':.99*c,'tags':{'highway':'traffic_signals'}},
    {'type':'node','id':2,'lat':lat,'lon':2.01*c,'tags':{'highway':'traffic_signals'}},
    {'type':'node','id':3,'lat':lat,'lon':.005,'tags':{'highway':'traffic_signals'}},
]
fixture = {'elements':nodes+[{'type':'way','id':11,'nodes':[1,2,3],
                            'tags':{'highway':'primary','name':'Fixture'}}]}
stats = topo.measure_topological_blocks(fixture, False)
result = {'scope':'artificial fixture, no real city or traffic recomputation',
          'cluster_fixture':{'distance_m':topo.haversine_m(lat,.99*c,lat,2.01*c),
              'expected_logical_intersections':2,'actual_logical_intersections':stats['n_logical_intersections']}}
atlas = json.loads((ROOT/'artifacts/remote_evidence/v9_elevation_20261205/v9_global_40city_osm_morphology.json').read_text())
result['atlas_compact'] = {k:atlas[k] for k in ['n_cities','total_blocks_all','total_blocks_major','dominant_counts_all','dominant_counts_major','anchor_cities']}
result['source_data'] = {}
for p in sorted((ROOT/'paper/source_data_v9').glob('*.csv')):
    with p.open(encoding='utf-8-sig', newline='') as f:
        rd = csv.DictReader(f); rows=list(rd)
    result['source_data'][p.name]={'rows':len(rows),'columns':rd.fieldnames,
                                 'panel_counts':dict(collections.Counter(x.get('panel','') for x in rows))}
ms = (ROOT/'paper/manuscript_v9_nature_cities.md').read_text(encoding='utf-8')
body=ms.split('## References')[0]
seen=[]
for grp in re.findall(r'\[(\d+(?:[–\-,\s]+\d+)*)\]', body):
    for tok in re.split(r',\s*',grp):
        if '–' in tok or '-' in tok:
            a,b=map(int,re.split('[–-]',tok)); nums=range(a,b+1)
        else: nums=[int(tok)]
        for n in nums:
            if n not in seen and 1<=n<=50: seen.append(n)
result['reference_first_occurrence_order']=seen
bib=json.loads((ROOT/'paper/v8_verified_bibliography.json').read_text(encoding='utf-8'))
result['declared_bibliography_tiers']=dict(collections.Counter(x['verification_tier'] for x in bib))
out=ROOT/'docs/audits/paper1_v9_review_assets_20261205'
out.mkdir(exist_ok=True,parents=True)
(out/'root_bounded_review_checks.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps(result,indent=2,ensure_ascii=False))

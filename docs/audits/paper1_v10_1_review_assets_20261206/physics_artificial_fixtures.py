"""Artificial-only review fixtures. No original traffic/OSM records are read."""
import importlib.util
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

def module(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / file)
    out = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(out)
    return out

n = module('v10ngsim', 'scripts/remote/v10_closure/run_v10_ngsim_ambiguity_audit.py')
m = module('v10morph', 'scripts/remote/v10_closure/run_v10_40city_boeing_topology.py')

# A finite lane-cycle with different uncertain vehicles defining pre/post maxima.
rec = {('fixture', 1): [], ('fixture', 2): []}
for frame in range(1400):
    vid = 1 if frame < 300 else 2
    front = 15.0 if frame < 300 else (0.0 if frame <= 305 else 20.0)
    speed = 0.0 if 100 <= frame < 1100 else 10.0
    rec[('fixture', vid)].append((frame, 0.0, 100.0-front, speed, 1, 0, 1, 2, 'native_lane'))
geom = {(1, 2): {'dir_label':'NB', 'travel_sign':1, 'y_downstream_stopline_m':100.0,
                 'L_official_m':100.0, 'downstream_int_id':2, 'upstream_int_id':1}}
signals = {('fixture', 2, 'NB'): [(0, 90, 100), (300, 1090, 1100)]}
env = {k: (2.0, 2.0, 8.0, 'ambiguous_time_overlap') for k in rec}
result = {}
for mode in ('min', 'tiebreak', 'max'):
    r = n.run_cycle_eval_for_vlen_mode('peachtree', mode, {}, env, rec, geom, {}, signals)
    result[mode] = {'growth': r['max_growth_above_premax_m'], 'n_ge10':r['n_growth_ge_10m']}
env[('fixture', 2)] = (8.0, 2.0, 8.0, 'ambiguous_time_overlap')
r = n.run_cycle_eval_for_vlen_mode('peachtree', 'tiebreak', {}, env, rec, geom, {}, signals)
result['admissible_mixed_assignment'] = {'growth': r['max_growth_above_premax_m'], 'n_ge10':r['n_growth_ge_10m']}

# A mapped signal-to-signal artery with one unsignalized T junction in between.
lat0, lon0 = 48.85, 2.3
xy = {1:(-100,0), 2:(0,0), 3:(100,0), 4:(0,100)}
elements = []
for nid, (x,y) in xy.items():
    elements.append({'type':'node','id':nid,'lat':lat0+y/m.EARTH_M_PER_DEG_LAT,
                     'lon':lon0+x/(m.EARTH_M_PER_DEG_LAT*math.cos(math.radians(lat0))),
                     'tags': {'highway':'traffic_signals'} if nid in (1,3) else {}})
elements += [{'type':'way','id':10,'nodes':[1,2,3],'tags':{'highway':'primary'}},
             {'type':'way','id':11,'nodes':[2,4],'tags':{'highway':'primary'}}]
summary, lengths = m.measure_city_morphology_boeing({'elements':elements},lat0,lon0,'signals')
print(json.dumps({'ngsim_artificial_length_assignments':result,
                  'signal_path_fixture':{'known_signal_path_m':200,'reported_blocks':summary['n_blocks'],
                                         'reported_lengths':lengths.tolist()}},indent=2))

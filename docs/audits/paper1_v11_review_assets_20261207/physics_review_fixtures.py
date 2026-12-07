"""Artificial graph fixtures only; no city data or traffic computation."""
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for rel in ('scripts/remote/v11_closure', 'scripts/remote/v10_closure'):
    sys.path.insert(0, str(ROOT / rel))
import run_v11_c3_ngsim_and_40city_closure as c3
import run_v10_40city_boeing_topology as m10


def graph(xy, sigs, ways):
    lat, lon = 48.85, 2.30
    nodes = [{'type': 'node', 'id': n,
              'lat': lat + y / m10.EARTH_M_PER_DEG_LAT,
              'lon': lon + x / (m10.EARTH_M_PER_DEG_LAT * math.cos(math.radians(lat))),
              'tags': {'highway': 'traffic_signals'} if n in sigs else {}}
             for n, (x, y) in xy.items()]
    return {'elements': nodes + ways}, lat, lon


def way(i, ns, **tags):
    return {'type': 'way', 'id': i, 'nodes': ns,
            'tags': {'highway': 'primary', **tags}}


# Both signal approaches terminate at a junction and can only turn to its north
# outlet. There is no legal signal-to-signal direction, but adjacency is symmetric.
g, la, lo = graph({1: (-100, 0), 2: (0, 0), 3: (100, 0), 4: (0, 100)}, {1, 3},
                 [way(10, [1, 2], oneway='yes'), way(11, [3, 2], oneway='yes'),
                  way(12, [2, 4], oneway='yes')])
res = c3.compute_directed_signal_spacing(g, la, lo)
out = {'oneway_no_legal_signal_path': {
    'reported_n': res['sig_thru_n_blocks'],
    'reported_median_m': res['sig_thru_median_L_m'],
    'legal_directed_signal_paths': 0}}

# Exactly the same street topology and geometry, with/without a redundant
# degree-2 coordinate vertex. True edge simplification makes these equivalent.
xy = {1: (0, 0), 2: (10, 0), 3: (5, 0), 4: (-80, 0),
      5: (0, -80), 6: (90, 0), 7: (10, -80)}
wc = {}
for label, center in [('direct', [4, 1, 2, 6]), ('geometry_vertex', [4, 1, 3, 2, 6])]:
    g, la, lo = graph(xy, set(), [way(1, center), way(2, [1, 5]), way(3, [2, 7])])
    res = c3.compute_directed_signal_spacing(g, la, lo)
    wc[label] = {'claimed_exact_wcc_extra': res['n_extra_components_induced_wcc'],
                 'path40_extra': res['n_extra_components_path40']}
out['same_physical_graph_redundant_vertex'] = wc

# The production pipeline's upstream-intersection inclusion gate has an UPPER
# rear-bumper cutoff. Thus its complete operator need not be length-monotone,
# even though the fixed-row rear-to-front connectivity subroutine is monotone.
sys.path.insert(0, str(ROOT / 'scripts/remote/v8_audit'))
import run_v10_ngsim_ambiguity_audit as ng
rec, env = {}, {}
for vid, df in enumerate([0, 18, 36, 54, 72, 90, 108, 126, 144, 154], 1):
    key = ('fixture', vid)
    rec[key] = []
    env[key] = (4., 4., 4., 'exact_session_disambiguated')
    if vid == 10:
        env[key] = (2., 2., 8., 'ambiguous_time_overlap')
    for frame in range(1400):
        if vid > 1 and not (300 <= frame < 1100):
            continue
        front = 15. if vid == 1 and frame < 300 else float(df)
        speed = 0. if 100 <= frame < 1100 else 10.
        upstream = df >= 108
        rec[key].append((frame, 0., 100.-front, speed, 1,
                         1 if upstream else 0, 0 if upstream else 1, 2, 'native_lane'))
geom = {(1, 2): {'dir_label': 'NB', 'travel_sign': 1,
                 'y_downstream_stopline_m': 100., 'L_official_m': 100.,
                 'downstream_int_id': 2, 'upstream_int_id': 1}}
sigs = {('fixture', 2, 'NB'): [(0, 90, 100), (300, 1090, 1100)]}
nr = {}
for mode in ('min', 'max'):
    rr = ng.run_cycle_eval_for_vlen_mode('peachtree', mode, {}, env, rec,
          geom, {(1, 2): [(1, 2)]}, sigs, compute_loop_and_sig=False, return_cycles=True)
    nr[mode] = {'post_tail_m': rr['cycles'][0]['q_post_max_m'],
                'growth_m': rr['cycles'][0]['growth_m']}
out['upper_rear_window_breaks_full_operator_monotonicity'] = nr
print(json.dumps(out, indent=2))

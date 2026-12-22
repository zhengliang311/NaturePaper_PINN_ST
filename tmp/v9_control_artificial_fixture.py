"""Bounded artificial interface checks; no SUMO or traffic data are loaded."""
import ast
import json
from pathlib import Path

p = Path('scripts/remote/v8_audit/run_v8_r3_faithful_sumo_worker.py')
t = ast.parse(p.read_text(encoding='utf-8'))
names = {'FairNEMAControllerV8', 'varaiya_2013_movement_weight',
         'gregoire_2015_eq5_pressure', 'select_argmax_phase',
         'compute_common_od_excess_time'}
defs = [x for x in t.body if isinstance(x, (ast.FunctionDef, ast.ClassDef)) and x.name in names]
ns = {}
exec(compile(ast.Module(body=defs, type_ignores=[]), str(p), 'exec'), ns)
m = {'n': 4, 'offset': 0, 'MAIN_G': 'GGrr', 'MAIN_Y': 'yyrr',
     'OPP_ONLY_G': 'rGrr', 'OPP_ONLY_Y': 'ryrr', 'CROSS_G': 'rrGG',
     'CROSS_Y': 'rryy', 'ALL_R': 'rrrr', 'has_opp': True,
     'has_cross': True, 'main_idx': [0, 1], 'cross_idx': [2, 3]}
c = ns['FairNEMAControllerV8']('J', m, 108, 62, 36, 3, 2, 12)
states = [c.step(desired_phase='MAIN_G') for _ in range(60)]
states.extend(c.step(desired_phase='MAIN_G', cut_aff_now=True) for _ in range(101))
g = gm = 0
for s in states:
    g = g + 1 if s[1] in ('G', 'g') else 0
    gm = max(gm, g)
f = ns['varaiya_2013_movement_weight']
signed = f(10, [(1, 40)], False) + f(20, [(1, 0)], False)
clipped = f(10, [(1, 40)], True) + f(20, [(1, 0)], True)
od = ns['compute_common_od_excess_time'](0, 10, 100, 20)
print(json.dumps({'reviewed_head': '3c0960c', 'new_traffic_solves': 0,
    'max_green_regression': {'actual': gm, 'g_max': c.g_max,
                             'monitor_violations': c.safety_violations},
    'positive_part_changes_argmax': {'signed_main': signed, 'clipped_main': clipped,
        'cross': 5, 'signed_selected': ns['select_argmax_phase'](signed, 5, 'MAIN_G'),
        'clipped_selected': ns['select_argmax_phase'](clipped, 5, 'MAIN_G')},
    'gregoire_full_capacity': ns['gregoire_2015_eq5_pressure'](20, 20, 100, 2),
    'common_od_positive_part': {'occupancy': od[0], 'reference': od[1],
                               'output': od[2], 'linear_difference': od[0]-od[1]}}, indent=2))

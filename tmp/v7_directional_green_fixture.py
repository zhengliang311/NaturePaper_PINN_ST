"""Artificial state-machine fixture only: no SUMO or traffic-data execution.

Reviewed worker belongs to commit 9eb025e, archived by 11698ca.
Extract the production class without importing remote/SUMO setup.
"""
import ast
import json
from pathlib import Path

path = Path("scripts/remote/v7_audit/run_v7_r3_fair_sumo_worker.py")
tree = ast.parse(path.read_text(encoding="utf-8"))
definition = next(
    item for item in tree.body
    if isinstance(item, ast.ClassDef) and item.name == "FairNEMAControllerV7"
)
scope = {}
exec(compile(ast.Module(body=[definition], type_ignores=[]), str(path), "exec"), scope)
masks = {
    "n": 4, "offset": 0,
    "MAIN_G": "GGrr", "MAIN_Y": "yyrr",
    "OPP_ONLY_G": "rGrr", "OPP_ONLY_Y": "ryrr",
    "CROSS_G": "rrGG", "CROSS_Y": "rryy", "ALL_R": "rrrr",
    "has_opp": True, "has_cross": True,
}
ctrl = scope["FairNEMAControllerV7"]("J", masks, 108, 62, 36, 3, 2, 12)
states = [ctrl.step(desired_phase="MAIN_G") for _ in range(60)]
states.append(ctrl.step(desired_phase="MAIN_G", cut_aff_now=True))
states.extend(ctrl.step(desired_phase="MAIN_G", cut_aff_now=True) for _ in range(100))
green = max_green = 0
for state in states:
    green = green + 1 if state[1] in ("G", "g") else 0
    max_green = max(max_green, green)
print(json.dumps({
    "fixture": "60s MAIN then negative affected weight cut",
    "source_commit": "9eb025e",
    "archive_commit": "11698ca",
    "new_traffic_solves": 0,
    "g_max": ctrl.g_max,
    "max_continuous_opposing_green": max_green,
    "safety_violations_counter": ctrl.safety_violations,
}, indent=2))

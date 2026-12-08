"""Artificial, finite checks only; never imports/runs SUMO or reads traffic data."""
from __future__ import annotations

import ast
import json
import math
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "scripts/remote/v12_closure/run_v12_c1_causal_bifurcation_worker.py"
tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
names = {
    "conformal_quantile_standard_augmented",
    "conformal_quantile_capped",
    "compute_connected_queue_tail_from_positions",
}
nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
ns = dict(np=np, math=math, Any=Any, ANCHOR_DIST_M=25.0, QUEUE_GAP_M=15.0, ENTRY_THRESH_M=25.0)
exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE), "exec"), ns)
aug = ns["conformal_quantile_standard_augmented"]
cap = ns["conformal_quantile_capped"]
chain = ns["compute_connected_queue_tail_from_positions"]

scores = [0.1, 0.2, 0.3, 0.4, 0.9]
assert aug(scores, 0.1) == 1.0 and cap(scores, 0.1) == 0.9
assert aug([i / 100 for i in range(59)], 0.001) == 1.0
assert cap([i / 100 for i in range(59)], 0.001) == 0.58
assert chain([(80.0, 85.0)], 100.0)[0] is False
lane_a = [(0.0, 5.0), (40.0, 45.0), (80.0, 85.0)]
lane_b = [(20.0, 25.0), (60.0, 65.0)]
assert chain(lane_a, 100.0)[0] is False
assert chain(lane_b, 100.0)[0] is False
assert chain(lane_a + lane_b, 100.0)[0] is True

# Compile the production summary assignment, not a reimplementation.
analyse = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and any(
    isinstance(x, ast.Name) and x.id == "yh_arr" for x in ast.walk(n)))
assignment = next(n for n in ast.walk(analyse) if isinstance(n, ast.Assign) and any(
    isinstance(t, ast.Name) and t.id == "yh_arr" for t in n.targets))
events = [
    dict(is_s1=True, y_twin_a0_pi0=0, y_obs_sim=1, in0=False, in1=True),
    dict(is_s1=False, y_twin_a0_pi0=None, y_obs_sim=1, in0=True, in1=False),
]
ns2 = dict(np=np, has_twin=True, evs_all=events)
exec(compile(ast.Module(body=[assignment], type_ignores=[]), str(SOURCE), "exec"), ns2)
hybrid = ns2["yh_arr"].tolist()
assert hybrid == [0, 1]
true_pi0 = [0, 0]  # Artificial later-policy interference on non-alerted event.
def neg_coverage(labels):
    ids = [i for i, y in enumerate(labels) if y == 0]
    return sum(events[i]["in0"] for i in ids) / len(ids)
assert neg_coverage(hybrid) == 0.0 and neg_coverage(true_pi0) == 0.5
print(json.dumps({
    "scope": "artificial finite inputs; AST-extracted production functions/assignment; no SUMO, no traffic-data read",
    "checks_passed": 9,
    "augmented_n5_alpha01": aug(scores, 0.1),
    "capped_n5_alpha01": cap(scores, 0.1),
    "isolated_upstream_rejected": True,
    "pooled_multilane_chain_can_differ_from_each_lane": True,
    "production_hybrid_labels": hybrid,
    "artificial_pi0_labels": true_pi0,
    "hybrid_negative_coverage": neg_coverage(hybrid),
    "homogeneous_pi0_negative_coverage": neg_coverage(true_pi0),
}, ensure_ascii=False, indent=2))


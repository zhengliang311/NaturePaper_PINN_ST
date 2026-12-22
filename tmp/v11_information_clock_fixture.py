"""Finite artificial review fixtures. No SUMO, remote access or research data.

Checks actual source functions/predicate through AST extraction, plus a two-world
algebraic illustration of why local no-action and all-baseline targets differ.
The illustration does NOT establish a numerical mismatch in archived runs.
"""
import ast
import copy
import json
import math
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
WORKER = ROOT / "scripts/remote/v11_closure/run_v11_c1_unified_and_live_worker.py"
FIT = ROOT / "scripts/remote/v10_closure/run_v10_r3_fit_and_aci.py"


def extracted_function(path, name):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    node = copy.deepcopy(next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name))
    node.returns = None
    for arg in node.args.args:
        arg.annotation = None
    scope = {"math": math, "Any": object}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"), scope)
    return scope[name]


quantile = extracted_function(FIT, "conformal_quantile")
scores = [i / 100 for i in range(1, 101)]
assert quantile(scores, .1) == .91
assert quantile(scores, .9) == .11
small_scores = [.1, .3, .5, .7, .9]
requested_rank = math.ceil((len(small_scores) + 1) * .9)
assert requested_rank == 6 > len(small_scores)
assert quantile(small_scores, .1) == .9  # capped maximum, NOT augmented rank +infinity

# Execute the production assignments for set membership/action eligibility.
tree = ast.parse(WORKER.read_text(encoding="utf-8"))
live = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "run_one_live_arm_trajectory")
names = {"in0", "in1", "is_s1", "is_emp", "is_amb"}
nodes = sorted([copy.deepcopy(n) for n in ast.walk(live)
                if isinstance(n, ast.Assign) and len(n.targets) == 1
                and isinstance(n.targets[0], ast.Name) and n.targets[0].id in names], key=lambda n: n.lineno)
assert len(nodes) == 5
predicate = compile(ast.Module(body=nodes, type_ignores=[]), str(WORKER), "exec")
cases = []
for label, p, q0, q1, expected in [
    ("singleton_0", .2, .3, .5, False),
    ("singleton_1", .8, .3, .3, True),
    ("both", .5, .6, .6, False),
    ("empty", .5, .4, .4, False),
]:
    scope = {"p_hat": p, "q0": q0, "q1": q1}
    exec(predicate, scope)
    assert scope["is_s1"] == expected
    cases.append({"case": label, "eligible_to_act": scope["is_s1"], "empty": scope["is_emp"]})

# The actual physical operator measures a stopped vehicle near the entry,
# without requiring connectivity to a downstream queue. This is its documented
# endpoint, not a claim that such a case occurred in the archived traffic.
contact = extracted_function(WORKER, "_measure_upstream_physical_contact")
vehicle = SimpleNamespace(getLanePosition=lambda _vid: 10.0, getSpeed=lambda _vid: 1.0)
edge = SimpleNamespace(getLastStepVehicleIDs=lambda _edge: ["artificial_car"])
mr, occ, count = contact(SimpleNamespace(vehicle=vehicle, edge=edge), "artificial_edge", 2, 200.)
assert (mr, count) == (5., 1)

# Fixed probability corrects missingness for a FIXED target conditional on
# history; it cannot change that target into the full-no-control world.
q = .15
local_history_loss = 1.
global_baseline_loss = 0.
ht_expectation = q * (local_history_loss / q) + (1 - q) * 0.
assert ht_expectation == local_history_loss
assert ht_expectation != global_baseline_loss

print(json.dumps({
    "scope": "artificial finite source checks; no traffic replay",
    "quantile_alpha_0_1": quantile(scores, .1),
    "quantile_alpha_0_9": quantile(scores, .9),
    "actual_reachable_small_class_rule": {"n": 5, "alpha": .1,
        "requested_rank": requested_rank, "returned_capped_q": quantile(small_scores, .1),
        "bounded_score_standard_augmented_q": 1.0},
    "production_set_predicate": cases,
    "physical_operator_documented_local_contact": {"min_rear_m": mr, "stopped_count": count, "occ_25m": occ},
    "ht_two_world_illustration": {"weighted_expectation": ht_expectation,
                                   "local_history_loss": local_history_loss,
                                   "global_baseline_loss": global_baseline_loss},
    "all_assertions_passed": True,
}, indent=2))

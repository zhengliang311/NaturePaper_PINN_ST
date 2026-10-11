"""Pure completed/partial metadata fixtures, not actual process execution."""
import ast
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PARENT = ROOT / "scripts/remote/run_t1_two_signal_closure_duration.py"
tree = ast.parse(PARENT.read_text(encoding="utf-8"))
scope = {"ARM_IDS": ("D060", "D180", "D300", "D420")}
for node in tree.body:
    if isinstance(node, ast.FunctionDef) and node.name in ("construction_complete", "independent_complete"):
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(PARENT), "exec"), scope)


def construction():
    return {"source_commit": "FIXED", "error": None, "all_requested_construction_completed": True,
        "actual_new_reference_count": 4, "actual_new_ctm_count": 4,
        "arms": {key: {"complete": True, "grid_results": [{"complete": True}]} for key in scope["ARM_IDS"]}}


def test_four_complete_arms_require_actual_zero_exit():
    assert scope["construction_complete"](construction(), 0, "FIXED")
    assert not scope["construction_complete"](construction(), 2, "FIXED")
    assert not scope["construction_complete"](construction(), 0, "OTHER")


def test_missing_arm_or_incomplete_grid_not_complete():
    record = construction(); del record["arms"]["D420"]
    assert not scope["construction_complete"](record, 0, "FIXED")
    record = construction(); record["arms"]["D420"]["grid_results"][0]["complete"] = False
    assert not scope["construction_complete"](record, 0, "FIXED")


def test_zero_traffic_or_only_construction_is_not_independent_completion():
    assert not scope["construction_complete"]({**construction(), "actual_new_ctm_count": 0}, 0, "FIXED")
    assert not scope["independent_complete"](construction(), 0, "FIXED")


def test_scientific_disagreement_does_not_mean_process_failure():
    record = {"source_commit": "FIXED", "error": None, "all_requested_checks_passed": True,
              "all_requested_cells_analyzed": True, "predictor_agreement": False}
    assert scope["independent_complete"](record, 0, "FIXED")
    partial = deepcopy(record); partial["all_requested_cells_analyzed"] = False
    assert not scope["independent_complete"](partial, 0, "FIXED")
    assert not scope["independent_complete"](record, 2, "FIXED")


def test_entry_loads_remote_helper_before_generic_path_is_prepended():
    imports = [node.module for node in tree.body if isinstance(node, ast.ImportFrom)]
    assert imports.index("run_t1_two_signal_supply_loss_reference") < imports.index("run_t1_signal_reference_attempt")

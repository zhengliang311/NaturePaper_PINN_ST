"""Fixed runtime-profile metadata fixture; no server or physics process."""

import ast
import json
import os
from pathlib import Path
import uuid


ROOT = Path(__file__).resolve().parents[2]
PARENT = ROOT / "scripts/remote/run_t1_two_signal_supply_loss_reference.py"
PROFILE = ROOT / "configs/environments/t1_two_signal_supply_loss_cpu_runtime.json"
CONFIG = ROOT / "configs/physics/t1_two_signal_internal_supply_loss_development_design.json"


def test_current_profile_can_build_the_actual_parent_metadata():
    # Evaluate only the metadata expression, not main or any process entry.
    tree = ast.parse(PARENT.read_text(encoding="utf-8"))
    main = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "main")
    common = next(node for node in main.body if isinstance(node, ast.Assign)
                  and any(isinstance(target, ast.Name) and target.id == "common" for target in node.targets))
    context = {"profile": json.loads(PROFILE.read_text(encoding="utf-8")),
               "design": json.loads(CONFIG.read_text(encoding="utf-8")),
               "config": CONFIG, "profile_path": PROFILE, "allocation": "ARTIFICIAL_CPU_ALLOCATION",
               "os": os, "uuid": uuid, "_utc_now": lambda: "ARTIFICIAL_TIME"}
    record = eval(compile(ast.Expression(common.value), str(PARENT), "eval"), context)
    assert record["not_applicable"] == {"gpu": "NOT_USED", "checkpoint": "NOT_APPLICABLE"}
    assert record["allocation_id"] == "ARTIFICIAL_CPU_ALLOCATION"
    json.dumps(record, allow_nan=False)

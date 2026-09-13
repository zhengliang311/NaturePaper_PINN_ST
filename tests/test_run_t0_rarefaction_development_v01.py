from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNNER_PATH = ROOT / "scripts" / "run_t0_rarefaction_development_v01.py"
CONFIG_PATH = ROOT / "configs" / "physics" / "t0_rarefaction_development_v0.1.json"
SPEC = importlib.util.spec_from_file_location("t0_rarefaction_runner", RUNNER_PATH)
assert SPEC is not None and SPEC.loader is not None
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def test_fixed_rarefaction_development_metrics() -> None:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    rows = [runner._solve(config, n_cells) for n_cells in (50, 100, 200)]

    assert [row["n_cells"] for row in rows] == [50, 100, 200]
    errors = [row["l1_error"] for row in rows]
    assert errors[2] < errors[1] < errors[0]
    assert errors[2] / errors[0] <= 0.8
    assert max(row["exact_mass_error"] for row in rows) <= 1e-12
    assert max(row["relative_ledger_error"] for row in rows) <= 1e-12
    assert min(row["minimum_density"] for row in rows) >= 0.0
    assert max(row["maximum_density"] for row in rows) <= 1.0 + 1e-14
    assert min(row["minimum_flux"] for row in rows) >= 0.0
    assert max(row["maximum_flux"] for row in rows) <= 1.0 / 3.0 + 1e-14
    assert all(row["steps"] > 0 for row in rows)

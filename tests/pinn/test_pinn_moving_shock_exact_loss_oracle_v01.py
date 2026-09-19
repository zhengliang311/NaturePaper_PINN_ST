from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pytest

import scripts.run_pinn_moving_shock_exact_loss_oracle_v01 as oracle


ROOT = Path(__file__).resolve().parents[2]
CONFIG = (
    ROOT
    / "configs"
    / "physics"
    / "pinn_moving_shock_exact_loss_oracle_v0.1.json"
)
SOURCE_CONFIGS = (
    ROOT / "configs" / "physics" / "pinn_moving_shock_vertical_slice_v0.1.json",
    ROOT / "configs" / "physics" / "pinn_moving_shock_vertical_slice_v0.2.json",
)


def _metrics(
    *,
    evaluator_id: str = oracle.EVALUATOR_ID,
    mass_max: float = 0.0,
    entropy_max: float = 0.0,
    positive_count: int = 1,
) -> dict[str, object]:
    return {
        "diagnostic_evaluator_id": evaluator_id,
        "face_sample_values": 2048,
        "control_volume_mass_balance": {
            "normalized_absolute_mean": 0.0,
            "normalized_absolute_max": mass_max,
        },
        "entropy_violation": {
            "control_volume_count": 128,
            "positive_count_above_tolerance": positive_count,
            "positive_fraction_above_tolerance": positive_count / 128,
            "mean_positive_part": 0.0,
            "p95_positive_part": 0.0,
            "max_positive_part": entropy_max,
            "tolerance": 1e-8,
        },
    }


def _passing_rows() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for scenario_id in oracle.EXPECTED_SCENARIO_IDS:
        rows.append(
            {
                "scenario_id": scenario_id,
                "arms": {
                    oracle.PHYSICAL_ARM: _metrics(positive_count=0),
                    oracle.ANTI_ENTROPY_ARM: _metrics(positive_count=1),
                    oracle.GODUNOV_ARM: _metrics(positive_count=0),
                },
                "godunov_cost": {
                    "cells": 400,
                    "time_step": 0.002,
                    "steps": 120,
                    "cell_updates": 48_000,
                },
            }
        )
    return rows


def test_frozen_scenarios_match_both_completed_vertical_slice_cohorts() -> None:
    spec = oracle.load_frozen_oracle(CONFIG)
    source_rows: list[dict[str, object]] = []
    for path in SOURCE_CONFIGS:
        source_rows.extend(json.loads(path.read_text(encoding="utf-8"))["scenarios"])

    assert [item.scenario_id for item in spec.scenarios] == list(
        oracle.EXPECTED_SCENARIO_IDS
    )
    assert [
        {
            "scenario_id": item.scenario_id,
            "left_density": item.left_density,
            "right_density": item.right_density,
            "discontinuity": item.discontinuity,
        }
        for item in spec.scenarios
    ] == [
        {
            key: row[key]
            for key in (
                "scenario_id",
                "left_density",
                "right_density",
                "discontinuity",
            )
        }
        for row in source_rows
    ]
    assert spec.document["budget"] == oracle.EXPECTED_BUDGET
    assert spec.godunov_steps == 120


def test_exact_physical_entropy_shock_exposes_current_false_rejection() -> None:
    """A known entropy solution must pause the route if the evaluator rejects it."""

    spec = oracle.load_frozen_oracle(CONFIG)
    faces = oracle.build_evaluation_faces(spec)
    sampler, _ = oracle._rankine_hugoniot_sampler(
        spec, spec.scenarios[0], swap_states=False
    )
    exact_physical_metrics = oracle.evaluate_field_with_current_diagnostics(
        spec, faces, sampler
    )
    rows = _passing_rows()
    rows[0]["arms"][oracle.PHYSICAL_ARM] = exact_physical_metrics  # type: ignore[index]

    decision = oracle.classify_results(spec, rows)

    assert exact_physical_metrics["entropy_violation"]["max_positive_part"] > 1e-8
    assert (
        exact_physical_metrics["control_volume_mass_balance"][
            "normalized_absolute_max"
        ]
        > 0.001
    )
    assert decision["status"] == oracle.STATUS_PHYSICAL_REJECTED
    assert decision["physical_rejections"] == ["MS01"]


def test_anti_entropy_discontinuity_miss_is_fail_closed() -> None:
    spec = oracle.load_frozen_oracle(CONFIG)
    rows = _passing_rows()
    rows[6]["arms"][oracle.ANTI_ENTROPY_ARM] = _metrics(  # type: ignore[index]
        positive_count=0,
        entropy_max=0.0,
    )

    decision = oracle.classify_results(spec, rows)

    assert decision["status"] == oracle.STATUS_ANTI_ENTROPY_MISSED
    assert decision["anti_entropy_misses"] == ["MS07"]


def test_godunov_comparator_cannot_bypass_the_shared_evaluator() -> None:
    spec = oracle.load_frozen_oracle(CONFIG)
    faces = oracle.build_evaluation_faces(spec)
    fake_result = SimpleNamespace(
        densities=np.full((121, 400), 0.2, dtype=np.float64),
        dt=0.002,
        dx=0.0025,
    )

    class FakeSolver:
        def __init__(self, **_: object) -> None:
            self.cell_edges = np.linspace(0.0, 1.0, 401)

        def run(self, initial: np.ndarray, *, steps: int) -> object:
            assert initial.shape == (400,)
            assert steps == 120
            return fake_result

    sentinel = _metrics(positive_count=0)
    with (
        patch.object(oracle, "GodunovCTM", FakeSolver),
        patch.object(
            oracle,
            "evaluate_field_with_current_diagnostics",
            return_value=sentinel,
        ) as shared_evaluator,
    ):
        metrics, cost = oracle.run_godunov_comparator(
            spec, faces, spec.scenarios[0]
        )

    assert metrics is sentinel
    assert cost["cell_updates"] == 48_000
    shared_evaluator.assert_called_once()
    assert shared_evaluator.call_args.args[:2] == (spec, faces)
    assert callable(shared_evaluator.call_args.args[2])

    rows = _passing_rows()
    rows[0]["arms"][oracle.GODUNOV_ARM] = _metrics(  # type: ignore[index]
        evaluator_id="DIFFERENT_EVALUATOR",
        positive_count=0,
    )
    decision = oracle.classify_results(spec, rows)
    assert decision["status"] == oracle.STATUS_EVALUATOR_MISMATCH
    assert decision["route_mismatches"] == ["MS01:GODUNOV_400_CELL"]


def test_budget_contract_drift_is_rejected_before_execution() -> None:
    document = json.loads(CONFIG.read_text(encoding="utf-8"))
    document["budget"]["godunov_cell_updates"] -= 1

    with patch.object(Path, "read_text", return_value=json.dumps(document)):
        with pytest.raises(oracle.OracleContractError, match="frozen execution budget"):
            oracle.load_frozen_oracle("changed.json")


def test_observed_budget_uses_actual_shared_evaluator_counts() -> None:
    rows = _passing_rows()

    assert oracle._observed_budget(rows) == oracle.EXPECTED_BUDGET

    rows[0]["arms"][oracle.GODUNOV_ARM]["face_sample_values"] = 2047  # type: ignore[index]
    assert oracle._observed_budget(rows) != oracle.EXPECTED_BUDGET

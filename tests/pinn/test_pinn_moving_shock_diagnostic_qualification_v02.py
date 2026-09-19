from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pytest

import scripts.run_pinn_moving_shock_diagnostic_qualification_v02 as qualification


ROOT = Path(__file__).resolve().parents[2]
CONFIG = (
    ROOT
    / "configs"
    / "physics"
    / "pinn_moving_shock_diagnostic_qualification_v0.2.json"
)
SOURCE_CONFIGS = (
    ROOT / "configs" / "physics" / "pinn_moving_shock_vertical_slice_v0.1.json",
    ROOT / "configs" / "physics" / "pinn_moving_shock_vertical_slice_v0.2.json",
)


@pytest.fixture(autouse=True)
def forbid_local_godunov_traffic(monkeypatch: pytest.MonkeyPatch) -> None:
    class ForbiddenGodunov:
        def __init__(self, *_: object, **__: object) -> None:
            raise AssertionError("local tests must not construct the Godunov traffic solver")

    monkeypatch.setattr(qualification, "GodunovCTM", ForbiddenGodunov)


def test_frozen_contract_matches_source_scenarios_and_exact_budget() -> None:
    spec = qualification.load_frozen_qualification(CONFIG)
    source_rows: list[dict[str, object]] = []
    for path in SOURCE_CONFIGS:
        source_rows.extend(json.loads(path.read_text(encoding="utf-8"))["scenarios"])

    assert [item.scenario_id for item in spec.scenarios] == list(
        qualification.EXPECTED_SCENARIO_IDS
    )
    assert [
        (
            item.scenario_id,
            item.left_density,
            item.right_density,
            item.discontinuity,
        )
        for item in spec.scenarios
    ] == [
        (
            row["scenario_id"],
            row["left_density"],
            row["right_density"],
            row["discontinuity"],
        )
        for row in source_rows
    ]
    assert qualification._derived_budget(spec) == qualification.EXPECTED_BUDGET


def test_analytic_segmentation_accepts_entropy_shocks_and_rejects_state_swaps() -> None:
    spec = qualification.load_frozen_qualification(CONFIG)

    route = qualification.run_analytic_route(spec)

    assert route["status"] == "QUALIFIED"
    assert route["physical_failures"] == []
    assert route["anti_entropy_failures"] == []
    physical = [
        row["arms"][qualification.PHYSICAL_ARM] for row in route["rows"]
    ]
    anti = [
        row["arms"][qualification.ANTI_ENTROPY_ARM] for row in route["rows"]
    ]
    assert all(item["mass_failure_control_volumes"] == 0 for item in physical + anti)
    assert all(
        item["resolved_positive_entropy_control_volumes"] == 0
        for item in physical
    )
    assert all(
        item["resolved_positive_entropy_control_volumes"] >= 1 for item in anti
    )
    assert sum(
        item["exact_face_segments"] for item in physical + anti
    ) == qualification.EXPECTED_BUDGET["analytic_exact_face_segments"]


def test_ms01_physical_and_swapped_arms_use_the_frozen_nonzero_speed() -> None:
    spec = qualification.load_frozen_qualification(CONFIG)
    ms01 = spec.scenarios[0]

    ms01_physical = qualification.evaluate_analytic_arm(
        spec, ms01, swap_states=False
    )
    ms01_swapped = qualification.evaluate_analytic_arm(
        spec, ms01, swap_states=True
    )

    assert ms01_physical["rankine_hugoniot_speed"] == pytest.approx(-1.0 / 6.0)
    assert ms01_swapped["rankine_hugoniot_speed"] == pytest.approx(-1.0 / 6.0)
    assert ms01_physical["resolved_positive_entropy_control_volumes"] == 0
    assert ms01_swapped["resolved_positive_entropy_control_volumes"] >= 1


def test_smooth_frozen_refinement_qualifies_exact_waves_and_positive_control() -> None:
    spec = qualification.load_frozen_qualification(CONFIG)

    route = qualification.run_smooth_route(spec)

    assert route["status"] == "QUALIFIED"
    assert route["failures"] == []
    assert route["indeterminate_fields"] == []
    exact_rows = [
        row for row in route["rows"] if row["expected_role"] == "EXACT_SMOOTH_SOLUTION"
    ]
    positive = next(
        row
        for row in route["rows"]
        if row["expected_role"] == "MASS_IMBALANCE_POSITIVE_CONTROL"
    )
    assert all(row["converged"] and row["exact_field_consistent"] for row in exact_rows)
    assert positive["converged"]
    assert positive["positive_control_detected"]
    assert sum(
        row["field_value_evaluations"] for row in route["rows"]
    ) == qualification.EXPECTED_BUDGET["smooth_field_value_evaluations"]


def test_smooth_route_is_indeterminate_without_panel_escalation() -> None:
    spec = qualification.load_frozen_qualification(CONFIG)
    field = spec.smooth_fields[0]
    volume_count = spec.nx * spec.nt
    levels = [
        qualification.CompositeResult(
            normalized_mass=np.zeros(volume_count),
            normalized_entropy_supremum=np.full(volume_count, float(index)),
            field_value_evaluations=1,
        )
        for index in range(len(spec.smooth_panel_counts))
    ]

    with patch.object(
        qualification,
        "evaluate_smooth_field_level",
        side_effect=levels,
    ) as evaluator:
        result = qualification.evaluate_smooth_field(spec, field)

    assert not result["converged"]
    assert evaluator.call_count == len(spec.smooth_panel_counts)
    assert [call.kwargs["panels"] for call in evaluator.call_args_list] == list(
        spec.smooth_panel_counts
    )


def test_smooth_route_does_not_reject_from_nonconverged_intervals() -> None:
    spec = qualification.load_frozen_qualification(CONFIG)

    def nonconverged(field: qualification.SmoothField) -> dict[str, object]:
        return {
            "field_id": field.field_id,
            "expected_role": field.expected_role,
            "converged": False,
            "exact_field_consistent": False,
            "positive_control_detected": False,
        }

    with patch.object(
        qualification,
        "evaluate_smooth_field",
        side_effect=lambda _spec, field: nonconverged(field),
    ):
        route = qualification.run_smooth_route(spec)

    assert route["status"] == "INDETERMINATE"
    assert route["failures"] == []
    assert route["indeterminate_fields"] == list(
        qualification.EXPECTED_SMOOTH_FIELD_IDS
    )


def test_native_finite_volume_diagnostic_uses_saved_flux_without_solver() -> None:
    spec = qualification.load_frozen_qualification(CONFIG)
    cells = spec.nx
    steps = spec.nt
    density = 0.2
    flow = float(qualification.triangular_flux_numpy(density, spec.fd))
    result = SimpleNamespace(
        densities=np.full((steps + 1, cells), density, dtype=np.float64),
        fluxes=np.full((steps, cells + 1), flow, dtype=np.float64),
        dx=spec.domain_length / cells,
        dt=spec.final_time / steps,
    )
    constant = qualification.Scenario("STATIC", density, density, 0.5)

    diagnostic = qualification._native_control_volume_diagnostics(
        spec, constant, result
    )

    assert diagnostic["native_flux_identity"]
    assert diagnostic["mass_failure_control_volumes"] == 0
    assert diagnostic["resolved_positive_entropy_control_volumes"] == 0


def test_finite_volume_route_classifies_and_serializes_real_rows() -> None:
    spec = qualification.load_frozen_qualification(CONFIG)

    def fake_case(
        _: qualification.FrozenQualification,
        scenario: qualification.Scenario,
        *,
        cells: int,
    ) -> dict[str, object]:
        del scenario
        steps = {400: 120, 800: 240, 1600: 480}[cells]
        return {
            "cells": cells,
            "steps": steps,
            "cell_updates": cells * steps,
            "time_step": 0.8 / cells,
            "mean_l1_error": 1.0 / cells,
            "maximum_l1_error": 2.0 / cells,
            "native_flux_identity": True,
            "mass_failure_control_volumes": 0,
            "resolved_positive_entropy_control_volumes": 0,
            "maximum_normalized_absolute_mass_residual": 0.0,
            "maximum_normalized_entropy_excess_above_roundoff": 0.0,
        }

    with patch.object(qualification, "run_finite_volume_case", side_effect=fake_case):
        route = qualification.run_finite_volume_route(spec)

    assert route["status"] == "QUALIFIED"
    assert route["native_failures"] == []
    assert route["mesh_indeterminate_scenarios"] == []
    assert type(route["rows"][0]["mesh_converged"]) is bool
    grids = [grid for row in route["rows"] for grid in row["grids"]]
    assert sum(grid["cell_updates"] for grid in grids) == qualification.EXPECTED_BUDGET[
        "godunov_cell_updates"
    ]
    output = ROOT / "artifacts" / "runs" / "_test_gp1_finite_volume_route_v02.json"
    assert not output.exists()
    try:
        qualification._write_json(output, {"finite_volume": route})
        written = json.loads(output.read_text(encoding="utf-8"))
        assert written["finite_volume"]["rows"][0]["mesh_converged"] is True
    finally:
        output.unlink(missing_ok=True)


@pytest.mark.parametrize(
    ("platform_name", "ack"),
    [
        ("Windows", qualification.SERVER_ACK),
        ("Linux", "WRONG_ACK"),
    ],
)
def test_main_rejects_before_config_output_or_traffic(
    monkeypatch: pytest.MonkeyPatch,
    platform_name: str,
    ack: str,
) -> None:
    output = ROOT / "artifacts" / "runs" / "_guard_must_not_create_gp1_diag_v02"
    assert not output.exists()
    config_calls: list[Path] = []
    monkeypatch.setattr(qualification.platform, "system", lambda: platform_name)
    monkeypatch.setattr(
        qualification,
        "load_frozen_qualification",
        lambda path: config_calls.append(Path(path)),
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "qualification",
            "--config",
            str(CONFIG),
            "--output-dir",
            str(output),
            "--source-revision",
            "test",
            "--server-execution-ack",
            ack,
        ],
    )

    with pytest.raises(RuntimeError):
        qualification.main()

    assert config_calls == []
    assert not output.exists()


def test_contract_rejects_quadrature_or_budget_drift() -> None:
    document = json.loads(CONFIG.read_text(encoding="utf-8"))
    document["representation_routes"]["smooth_field"]["ordered_panel_counts"].append(32)

    with patch.object(Path, "read_text", return_value=json.dumps(document)):
        with pytest.raises(
            qualification.QualificationContractError,
            match="smooth quadrature contract",
        ):
            qualification.load_frozen_qualification("changed.json")

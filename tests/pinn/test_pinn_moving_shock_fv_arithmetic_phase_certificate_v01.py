from __future__ import annotations

import json
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

import scripts.run_pinn_moving_shock_fv_arithmetic_phase_certificate_v01 as certificate


ROOT = Path(__file__).resolve().parents[2]
CONFIG = (
    ROOT
    / "configs"
    / "physics"
    / "pinn_moving_shock_fv_arithmetic_phase_certificate_v0.1.json"
)


def test_direct_script_entry_reaches_help_without_package_import_failure() -> None:
    completed = subprocess.run(
        [
            sys.executable,
            str(
                ROOT
                / "scripts"
                / "run_pinn_moving_shock_fv_arithmetic_phase_certificate_v01.py"
            ),
            "--help",
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    assert "--server-execution-ack" in completed.stdout


@pytest.fixture(autouse=True)
def forbid_local_traffic(monkeypatch: pytest.MonkeyPatch) -> None:
    class ForbiddenGodunov:
        def __init__(self, *_: object, **__: object) -> None:
            raise AssertionError("local tests must not construct the Godunov solver")

    monkeypatch.setattr(certificate.base, "GodunovCTM", ForbiddenGodunov)


def _constant_history(
    scenario_id: str = "MS06",
) -> tuple[certificate.base.FrozenQualification, certificate.HistoryCase]:
    frozen = certificate.load_frozen_certificate(CONFIG)
    spec = frozen.qualification
    cells = spec.nx
    steps = spec.nt
    density = 0.2
    flow = float(certificate.base.triangular_flux_numpy(density, spec.fd))
    scenario = certificate.base.Scenario(scenario_id, density, density, 0.5)
    case = certificate.HistoryCase(
        scenario=scenario,
        cells=cells,
        steps=steps,
        dx=spec.domain_length / cells,
        dt=spec.final_time / steps,
        densities=np.full((steps + 1, cells), density, dtype=np.float64),
        fluxes=np.full((steps, cells + 1), flow, dtype=np.float64),
        evaluation_rows=(),
    )
    return spec, case


def test_frozen_marked_sets_and_exact_solver_budget() -> None:
    frozen = certificate.load_frozen_certificate(CONFIG)

    assert tuple(item.scenario_id for item in frozen.entropy_scenarios) == (
        "MS06",
        "MS15",
        "MS16",
    )
    assert tuple(item.scenario_id for item in frozen.phase_scenarios) == (
        "MS07",
        "MS11",
        "MS12",
        "MS13",
        "MS14",
    )
    assert certificate.EXPECTED_BUDGET["godunov_runs"] == 18
    assert certificate.EXPECTED_BUDGET["godunov_total_time_steps"] == 5_640
    assert certificate.EXPECTED_BUDGET["godunov_cell_updates"] == 7_344_000
    assert certificate.EXPECTED_BUDGET[
        "legacy_positive_candidate_replays_max"
    ] == 170_112
    assert certificate.EXPECTED_BUDGET[
        "legacy_positive_control_volume_enclosures_max"
    ] == 384
    assert certificate.EXPECTED_POSITIVE_CV_COUNTS == {
        "MS06": 1,
        "MS15": 2,
        "MS16": 1,
    }
    assert certificate.EXPECTED_BUDGET[
        "legacy_positive_control_volumes_expected"
    ] == 4
    assert certificate.EXPECTED_BUDGET["training_runs"] == 0


def test_fraction_replay_certifies_constant_native_history() -> None:
    spec, case = _constant_history()

    replay = certificate.targeted_fraction_replay(
        spec,
        case,
        time_cv_index=0,
        space_cv_index=0,
        k_value=0.1,
    )

    assert replay["exact_fraction_entropy_defect"] == 0.0
    assert replay["aposteriori_update_enclosure"] == 0.0
    assert replay["classification"] == "ARITHMETICALLY_ENCLOSED"
    assert replay["targeted_update_cells"] == 1


def test_aposteriori_enclosure_records_one_ulp_update_perturbation() -> None:
    spec, original = _constant_history()
    densities = original.densities.copy()
    densities[1, 0] = np.nextafter(densities[1, 0], np.inf)
    case = certificate.HistoryCase(
        scenario=original.scenario,
        cells=original.cells,
        steps=original.steps,
        dx=original.dx,
        dt=original.dt,
        densities=densities,
        fluxes=original.fluxes,
        evaluation_rows=(),
    )

    replay = certificate.targeted_fraction_replay(
        spec,
        case,
        time_cv_index=0,
        space_cv_index=0,
        k_value=0.1,
    )

    assert replay["aposteriori_update_enclosure"] > 0.0
    assert replay["classification"] == "ARITHMETICALLY_ENCLOSED"


def test_entropy_argmax_saves_four_raw_term_classes_and_fsum() -> None:
    spec, case = _constant_history()

    row, candidate_count = certificate.build_entropy_certificate(spec, case)

    assert candidate_count > 0
    assert set(row["raw_terms"]) == {
        "temporal_top",
        "temporal_bottom",
        "right_entropy_flux",
        "left_entropy_flux",
    }
    assert row["raw_term_value_count"] == 4
    assert row["math_fsum_defect"] == 0.0
    assert row["legacy_positive_candidate_count"] == 0
    assert row["expected_positive_control_volume_count"] == 1
    assert row["observed_positive_control_volume_count"] == 0
    assert row["classification"] == "LEGACY_POSITIVE_CV_COUNT_MISMATCH"


def test_second_positive_control_volume_cannot_hide_behind_enclosed_argmax(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec, case = _constant_history("MS15")
    first = {
        "k": 0.1,
        "legacy_np_sum_defect": 0.2,
        "legacy_roundoff_bound": 0.1,
        "legacy_excess_above_bound": 0.1,
    }
    second = {
        "k": 0.2,
        "legacy_np_sum_defect": 0.15,
        "legacy_roundoff_bound": 0.1,
        "legacy_excess_above_bound": 0.05,
    }
    scan = {
        "argmax": {
            "time_cv_index": 0,
            "space_cv_index": 0,
            "time_interval": [0.0, case.dt],
            "space_interval": [0.0, case.dx],
            **first,
        },
        "positive_control_volumes": [
            {
                "time_cv_index": 0,
                "space_cv_index": 0,
                "time_interval": [0.0, case.dt],
                "space_interval": [0.0, case.dx],
                "candidates": [first],
            },
            {
                "time_cv_index": 0,
                "space_cv_index": 1,
                "time_interval": [0.0, case.dt],
                "space_interval": [case.dx, 2.0 * case.dx],
                "candidates": [second],
            },
        ],
    }
    monkeypatch.setattr(
        certificate,
        "scan_legacy_entropy_positives",
        lambda _spec, _case: (scan, 2),
    )
    monkeypatch.setattr(
        certificate,
        "_raw_entropy_terms",
        lambda *_args, **_kwargs: {
            "temporal_top": np.array([0.2]),
            "temporal_bottom": np.array([-0.1]),
            "right_entropy_flux": np.array([0.0]),
            "left_entropy_flux": np.array([0.0]),
        },
    )
    monkeypatch.setattr(
        certificate,
        "fraction_update_enclosure",
        lambda _spec, _case, **_kwargs: (Fraction(1, 10), 1),
    )
    monkeypatch.setattr(
        certificate,
        "fraction_entropy_defect",
        lambda _spec, _case, *, space_cv_index, **_kwargs: (
            Fraction(1, 20) if space_cv_index == 0 else Fraction(1, 5)
        ),
    )

    row, candidate_count = certificate.build_entropy_certificate(spec, case)

    assert candidate_count == 2
    assert row["argmax_fraction_candidate"]["classification"] == (
        "ARITHMETICALLY_ENCLOSED"
    )
    assert row["legacy_positive_control_volume_count"] == 2
    assert row["legacy_positive_candidate_count"] == 2
    assert row["legacy_positive_control_volumes"][1]["candidates"][0][
        "classification"
    ] == "ARITHMETIC_UNRESOLVED"
    assert row["classification"] == "LEGACY_POSITIVES_UNRESOLVED"


def test_missing_prior_positive_control_volume_forces_count_mismatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec, case = _constant_history("MS15")
    legacy = {
        "k": 0.1,
        "legacy_np_sum_defect": 0.2,
        "legacy_roundoff_bound": 0.1,
        "legacy_excess_above_bound": 0.1,
    }
    scan = {
        "argmax": {
            "time_cv_index": 0,
            "space_cv_index": 0,
            "time_interval": [0.0, case.dt],
            "space_interval": [0.0, case.dx],
            **legacy,
        },
        "positive_control_volumes": [
            {
                "time_cv_index": 0,
                "space_cv_index": 0,
                "time_interval": [0.0, case.dt],
                "space_interval": [0.0, case.dx],
                "candidates": [legacy],
            }
        ],
    }
    monkeypatch.setattr(
        certificate,
        "scan_legacy_entropy_positives",
        lambda _spec, _case: (scan, 1),
    )
    monkeypatch.setattr(
        certificate,
        "_raw_entropy_terms",
        lambda *_args, **_kwargs: {
            "temporal_top": np.array([0.2]),
            "temporal_bottom": np.array([-0.1]),
            "right_entropy_flux": np.array([0.0]),
            "left_entropy_flux": np.array([0.0]),
        },
    )
    monkeypatch.setattr(
        certificate,
        "fraction_update_enclosure",
        lambda _spec, _case, **_kwargs: (Fraction(1, 10), 1),
    )
    monkeypatch.setattr(
        certificate,
        "fraction_entropy_defect",
        lambda *_args, **_kwargs: Fraction(1, 20),
    )

    row, _ = certificate.build_entropy_certificate(spec, case)

    assert row["argmax_fraction_candidate"]["classification"] == (
        "ARITHMETICALLY_ENCLOSED"
    )
    assert row["expected_positive_control_volume_count"] == 2
    assert row["observed_positive_control_volume_count"] == 1
    assert row["classification"] == "LEGACY_POSITIVE_CV_COUNT_MISMATCH"


def test_phase_descriptor_is_descriptive_only() -> None:
    frozen = certificate.load_frozen_certificate(CONFIG)
    scenario = frozen.phase_scenarios[0]
    rows = tuple(
        {
            "time": time,
            "l1_error": float(index + 1),
            "shock_position": 0.5,
            "fractional_cell_phase": 0.25,
        }
        for index, time in enumerate(frozen.qualification.evaluation_times)
    )
    case = certificate.HistoryCase(
        scenario=scenario,
        cells=400,
        steps=120,
        dx=1.0 / 400,
        dt=0.002,
        densities=np.empty((0, 0)),
        fluxes=np.empty((0, 0)),
        evaluation_rows=rows,
    )

    descriptor = certificate.build_phase_descriptor(case)

    assert descriptor["mean_l1_error"] == 2.5
    assert descriptor["evaluation_rows"] == list(rows)
    assert "status" not in descriptor


@pytest.mark.parametrize("unresolved", [False, True])
def test_orchestration_budget_outputs_and_result_neutral_status(
    monkeypatch: pytest.MonkeyPatch,
    unresolved: bool,
) -> None:
    output = (
        ROOT
        / "artifacts"
        / "runs"
        / f"_test_gp1_fv_certificate_v01_{int(unresolved)}"
    )
    assert not output.exists()

    def fake_history(
        _spec: certificate.base.FrozenQualification,
        scenario: certificate.base.Scenario,
        *,
        cells: int,
    ) -> certificate.HistoryCase:
        steps = {400: 120, 800: 240, 1600: 480}[cells]
        rows = tuple(
            {
                "time": time,
                "l1_error": 1.0 / cells,
                "shock_position": 0.5,
                "fractional_cell_phase": 0.0,
            }
            for time in (0.06, 0.12, 0.18, 0.24)
        )
        return certificate.HistoryCase(
            scenario=scenario,
            cells=cells,
            steps=steps,
            dx=1.0 / cells,
            dt=0.8 / cells,
            densities=np.empty((0, 0)),
            fluxes=np.empty((0, 0)),
            evaluation_rows=rows,
        )

    def fake_entropy(
        _spec: certificate.base.FrozenQualification,
        case: certificate.HistoryCase,
    ) -> tuple[dict[str, object], int]:
        expected_count = certificate.EXPECTED_POSITIVE_CV_COUNTS[
            case.scenario.scenario_id
        ]
        classification = (
            "ARITHMETIC_UNRESOLVED"
            if unresolved and case.scenario.scenario_id == "MS06"
            else "ARITHMETICALLY_ENCLOSED"
        )
        return (
            {
                "scenario_id": case.scenario.scenario_id,
                "raw_term_value_count": 320,
                "legacy_positive_candidate_count": expected_count,
                "expected_positive_control_volume_count": expected_count,
                "observed_positive_control_volume_count": expected_count,
                "legacy_positive_control_volume_count": expected_count,
                "legacy_positive_update_cells": 6000 * expected_count,
                "classification": (
                    "ALL_LEGACY_POSITIVES_ENCLOSED"
                    if classification == "ARITHMETICALLY_ENCLOSED"
                    else "LEGACY_POSITIVES_UNRESOLVED"
                ),
            },
            100,
        )

    monkeypatch.setattr(certificate, "run_history_case", fake_history)
    monkeypatch.setattr(certificate, "build_entropy_certificate", fake_entropy)
    try:
        summary = certificate.run_certificate(
            CONFIG,
            output_dir=output,
            source_revision="test-revision",
        )
        expected = (
            certificate.STATUS_UNRESOLVED
            if unresolved
            else certificate.STATUS_COMPLETED
        )
        assert summary["status"] == expected
        assert summary["observed_budget"]["godunov_runs"] == 18
        assert summary["observed_budget"]["godunov_total_time_steps"] == 5_640
        assert summary["observed_budget"]["godunov_cell_updates"] == 7_344_000
        assert summary["decision"]["gp1_decision_authorized"] is False
        assert summary["decision"]["pinn_training_authorized"] is False
        assert summary["decision"]["publication_claim_authorized"] is False
        assert summary["decision"]["qualification_status_changed"] is False
        assert summary["phase_automatic_decision_change"] is False
        assert summary["environment"]["python_version"]
        assert summary["environment"]["numpy_version"] == np.__version__
        assert {item.name for item in output.iterdir()} == {
            "run.log",
            "run-summary.json",
        }
        written = json.loads(
            (output / "run-summary.json").read_text(encoding="utf-8")
        )
        assert written["status"] == expected
    finally:
        for name in ("run.log", "run-summary.json"):
            (output / name).unlink(missing_ok=True)
        if output.exists():
            output.rmdir()


@pytest.mark.parametrize(
    ("platform_name", "ack"),
    [
        ("Windows", certificate.SERVER_ACK),
        ("Linux", "WRONG_ACK"),
    ],
)
def test_main_rejects_before_config_output_or_traffic(
    monkeypatch: pytest.MonkeyPatch,
    platform_name: str,
    ack: str,
) -> None:
    output = ROOT / "artifacts" / "runs" / "_guard_gp1_fv_certificate_v01"
    assert not output.exists()
    config_calls: list[Path] = []
    monkeypatch.setattr(certificate.platform, "system", lambda: platform_name)
    monkeypatch.setattr(
        certificate,
        "load_frozen_certificate",
        lambda path: config_calls.append(Path(path)),
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "certificate",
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
        certificate.main()

    assert config_calls == []
    assert not output.exists()

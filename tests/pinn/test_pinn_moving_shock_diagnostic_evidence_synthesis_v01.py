from __future__ import annotations

import json
import math
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import pytest

import scripts.synthesize_pinn_moving_shock_diagnostic_evidence_v01 as synthesis


ROOT = Path(__file__).resolve().parents[2]
CONFIG = (
    ROOT
    / "configs"
    / "physics"
    / "pinn_moving_shock_diagnostic_evidence_synthesis_v0.1.json"
)


def _contract() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def _valid_inputs() -> tuple[dict, dict, dict]:
    contract = _contract()
    scenarios = contract["scope"]["scenario_ids"]
    cells = contract["scope"]["finite_volume_cell_counts"]
    expected = contract["expected_inputs"]

    qualification = {
        key: expected["qualification"][key]
        for key in ("schema_version", "experiment_id", "source_revision", "status")
    }
    qualification["decision"] = dict(
        expected["qualification"]["decision_flags"],
        status=expected["qualification"]["status"],
    )
    qualification["planned_budget"] = {"godunov_runs": 48}
    qualification["observed_budget"] = {"godunov_runs": 48}
    qualification["routes"] = {
        "analytic_discontinuity": {"status": "QUALIFIED"},
        "smooth_field": {"status": "QUALIFIED"},
        "finite_volume": {
            "status": "REJECTED",
            "native_failures": ["MS06:1600", "MS15:1600", "MS16:1600"],
            "mesh_indeterminate_scenarios": [
                "MS07",
                "MS11",
                "MS12",
                "MS13",
                "MS14",
            ],
            "rows": [
                {
                    "scenario_id": scenario_id,
                    "grids": [
                        {
                            "cells": cell_count,
                            "native_flux_identity": True,
                            "mass_failure_control_volumes": 0,
                            "resolved_positive_entropy_control_volumes": {
                                ("MS06", 1600): 1,
                                ("MS15", 1600): 2,
                                ("MS16", 1600): 1,
                            }.get((scenario_id, cell_count), 0),
                        }
                        for cell_count in cells
                    ],
                }
                for scenario_id in scenarios
            ],
        },
    }

    certificate = {
        key: expected["arithmetic_certificate"][key]
        for key in ("schema_version", "experiment_id", "source_revision", "status")
    }
    certificate["decision"] = dict(
        expected["arithmetic_certificate"]["decision_flags"],
        status=expected["arithmetic_certificate"]["status"],
    )
    certificate["budget_within_limits"] = True
    certificate["planned_budget"] = {"legacy_positive_candidate_replays_max": 32}
    certificate["observed_budget"] = {"legacy_positive_candidate_replays": 29}
    certificate["unresolved_entropy_scenarios"] = []
    candidate_counts = {"MS06": 7, "MS15": 19, "MS16": 3}

    def enclosed_control_volumes(count: int, candidate_count: int) -> list[dict]:
        per_volume = [candidate_count // count for _ in range(count)]
        for index in range(candidate_count % count):
            per_volume[index] += 1
        return [
            {
                "aposteriori_update_enclosure": 1e-12,
                "candidates": [
                    {
                        "classification": "ARITHMETICALLY_ENCLOSED",
                        "enclosure_minus_defect": 0.0,
                    }
                    for _ in range(volume_candidate_count)
                ],
            }
            for volume_candidate_count in per_volume
        ]

    certificate["entropy_certificates"] = [
        {
            "scenario_id": scenario_id,
            "cells": 1600,
            "expected_positive_control_volume_count": count,
            "observed_positive_control_volume_count": count,
            "legacy_positive_control_volume_count": count,
            "legacy_positive_control_volumes": enclosed_control_volumes(
                count, candidate_counts[scenario_id]
            ),
            "legacy_positive_candidate_count": candidate_counts[scenario_id],
            "classification": "ALL_LEGACY_POSITIVES_ENCLOSED",
        }
        for scenario_id, count in (("MS06", 1), ("MS15", 2), ("MS16", 1))
    ]

    comparator = {
        key: expected["continuum_comparator"][key]
        for key in ("schema_version", "experiment_id", "source_revision", "status")
    }
    comparator["decision"] = dict(
        expected["continuum_comparator"]["decision_flags"],
        status=expected["continuum_comparator"]["status"],
        rejected_scenarios=[],
    )
    comparator["planned_budget"] = {"godunov_runs": 768}
    comparator["observed_budget"] = {"godunov_runs": 768}
    phase_means = {
        400: 0.004,
        800: 0.002,
        1600: 0.004 / (4.0**0.75),
    }
    comparator["scenario_rows"] = []
    for scenario_id in scenarios:
        grids = [
            {
                "cells": cell_count,
                "phase_mean_normalized_l1_error": phase_means[cell_count],
                "phase_rows": [
                    {
                        "phase_index": phase_index,
                        "normalized_l1_error": phase_means[cell_count],
                    }
                    for phase_index in range(16)
                ],
            }
            for cell_count in cells
        ]
        comparator["scenario_rows"].append(
            {
                "scenario_id": scenario_id,
                "continuum_comparator_qualified": True,
                "order_minimum": 0.5,
                "grids": grids,
                "phase_mean_normalized_l1_errors": {
                    str(cell_count): phase_means[cell_count] for cell_count in cells
                },
                "qualification_order_400_to_1600": math.log(
                    phase_means[400] / phase_means[1600]
                )
                / math.log(4.0),
            }
        )
    return qualification, certificate, comparator


def test_direct_script_entry_exposes_only_json_summary_arguments() -> None:
    completed = subprocess.run(
        [
            sys.executable,
            str(
                ROOT
                / "scripts"
                / "synthesize_pinn_moving_shock_diagnostic_evidence_v01.py"
            ),
            "--help",
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    assert "--qualification-summary" in completed.stdout
    assert "--arithmetic-certificate-summary" in completed.stdout
    assert "--continuum-comparator-summary" in completed.stdout
    assert "server-execution-ack" not in completed.stdout


def test_success_authorizes_only_prospective_diagnostic_use() -> None:
    result = synthesis.synthesize_evidence(_contract(), *_valid_inputs())

    assert result["status"] == "REPRESENTATION_SPECIFIC_DIAGNOSTIC_SUITE_QUALIFIED"
    assert result["reason_codes"] == []
    assert result["decision"] == {
        "existing_pinn_output_reevaluation_authorized": False,
        "gp1_decision_authorized": False,
        "pinn_training_authorized": False,
        "prior_pinn_conclusion_changed": False,
        "prior_qualification_records_mutated": False,
        "prospective_diagnostic_use_authorized": True,
        "publication_claim_authorized": False,
        "status": "REPRESENTATION_SPECIFIC_DIAGNOSTIC_SUITE_QUALIFIED",
    }
    assert result["execution"]["solver_calls"] == 0
    assert result["execution"]["remote_computation"] is False


def test_missing_arithmetic_coverage_keeps_suite_unresolved() -> None:
    qualification, certificate, comparator = _valid_inputs()
    certificate["entropy_certificates"] = certificate["entropy_certificates"][:-1]

    result = synthesis.synthesize_evidence(
        _contract(), qualification, certificate, comparator
    )

    assert result["status"] == "REPRESENTATION_SPECIFIC_DIAGNOSTIC_SUITE_UNRESOLVED"
    assert "ARITHMETIC_CERTIFICATE_COVERAGE_MISMATCH" in result["reason_codes"]
    assert result["decision"]["prospective_diagnostic_use_authorized"] is False
    assert result["decision"]["gp1_decision_authorized"] is False
    assert result["decision"]["pinn_training_authorized"] is False
    assert result["decision"]["publication_claim_authorized"] is False


def test_missing_continuum_scenario_keeps_suite_unresolved() -> None:
    qualification, certificate, comparator = _valid_inputs()
    comparator["scenario_rows"] = comparator["scenario_rows"][:-1]

    result = synthesis.synthesize_evidence(
        _contract(), qualification, certificate, comparator
    )

    assert "CONTINUUM_COMPARATOR_SCENARIO_COVERAGE_MISMATCH" in result["reason_codes"]
    assert result["decision"]["prospective_diagnostic_use_authorized"] is False


def test_writer_never_accepts_an_input_as_its_output() -> None:
    input_path = ROOT / "qualification-input-placeholder.json"

    with pytest.raises(ValueError, match="must not be any input summary"):
        synthesis.write_synthesis(
            input_path,
            {"status": "UNUSED"},
            input_paths=(
                input_path,
                ROOT / "certificate-input-placeholder.json",
                ROOT / "phase-input-placeholder.json",
            ),
        )


def test_contract_cannot_enable_training_or_publication() -> None:
    contract = deepcopy(_contract())
    contract["decision"]["qualified_flags"]["pinn_training_authorized"] = True

    with pytest.raises(ValueError, match="exceeds the permitted decision boundary"):
        synthesis.synthesize_evidence(contract, *_valid_inputs())


def test_missing_phase_or_grid_and_false_row_qualification_are_unresolved() -> None:
    qualification, certificate, comparator = _valid_inputs()
    comparator["scenario_rows"][0]["grids"][0]["phase_rows"].pop()
    comparator["scenario_rows"][1]["grids"] = []
    comparator["scenario_rows"][2]["continuum_comparator_qualified"] = False

    result = synthesis.synthesize_evidence(
        _contract(), qualification, certificate, comparator
    )

    assert "CONTINUUM_COMPARATOR_PHASE_COVERAGE_MISMATCH" in result["reason_codes"]
    assert "CONTINUUM_COMPARATOR_GRID_COVERAGE_MISMATCH" in result["reason_codes"]
    assert "CONTINUUM_COMPARATOR_ROW_NOT_QUALIFIED" in result["reason_codes"]
    assert result["decision"]["prospective_diagnostic_use_authorized"] is False


def test_positive_counts_must_match_the_frozen_qualification_and_certificate() -> None:
    qualification, certificate, comparator = _valid_inputs()
    qualification["routes"]["finite_volume"]["rows"][5]["grids"][2][
        "resolved_positive_entropy_control_volumes"
    ] = 99
    certificate["entropy_certificates"][0][
        "expected_positive_control_volume_count"
    ] = 99
    certificate["entropy_certificates"][0][
        "observed_positive_control_volume_count"
    ] = 99

    result = synthesis.synthesize_evidence(
        _contract(), qualification, certificate, comparator
    )

    assert "FINITE_VOLUME_POSITIVE_COUNT_SET_MISMATCH" in result["reason_codes"]
    assert "ARITHMETIC_CERTIFICATE_POSITIVE_COUNT_MISMATCH" in result["reason_codes"]


def test_missing_positive_count_fields_do_not_compare_equal() -> None:
    qualification, certificate, comparator = _valid_inputs()
    del certificate["entropy_certificates"][0][
        "expected_positive_control_volume_count"
    ]
    del certificate["entropy_certificates"][0][
        "observed_positive_control_volume_count"
    ]

    result = synthesis.synthesize_evidence(
        _contract(), qualification, certificate, comparator
    )

    assert "ARITHMETIC_CERTIFICATE_POSITIVE_COUNT_MISMATCH" in result["reason_codes"]
    assert result["decision"]["prospective_diagnostic_use_authorized"] is False


def test_all_nested_candidates_and_control_volume_enclosures_are_required() -> None:
    qualification, certificate, comparator = _valid_inputs()
    first = certificate["entropy_certificates"][0][
        "legacy_positive_control_volumes"
    ][0]
    first["candidates"][0]["classification"] = "NOT_ENCLOSED"
    first.pop("aposteriori_update_enclosure")

    result = synthesis.synthesize_evidence(
        _contract(), qualification, certificate, comparator
    )

    assert (
        "ARITHMETIC_CERTIFICATE_NESTED_ENCLOSURE_MISMATCH"
        in result["reason_codes"]
    )
    assert result["decision"]["prospective_diagnostic_use_authorized"] is False


def test_unresolved_contract_cannot_enable_training() -> None:
    contract = deepcopy(_contract())
    contract["decision"]["unresolved_flags"]["pinn_training_authorized"] = True

    with pytest.raises(ValueError, match="unresolved synthesis exceeds"):
        synthesis.synthesize_evidence(contract, *_valid_inputs())


def test_missing_budget_fields_are_unresolved() -> None:
    qualification, certificate, comparator = _valid_inputs()
    qualification.pop("planned_budget")
    qualification.pop("observed_budget")
    comparator.pop("planned_budget")
    comparator.pop("observed_budget")

    result = synthesis.synthesize_evidence(
        _contract(), qualification, certificate, comparator
    )

    assert "QUALIFICATION_BUDGET_MISMATCH" in result["reason_codes"]
    assert "CONTINUUM_COMPARATOR_BUDGET_MISMATCH" in result["reason_codes"]
    assert result["decision"]["prospective_diagnostic_use_authorized"] is False

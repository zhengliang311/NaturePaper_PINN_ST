from __future__ import annotations

import inspect
import json

import pytest

import cascade_pinn.reference.partial_fifo_fraction as exact_module
from cascade_pinn.verification.partial_fifo_exact import (
    PARTIAL_FIFO_EXACT_FROZEN_UNIQUE_CASES,
    PARTIAL_FIFO_EXACT_MINIMUM_TRIALS,
    PARTIAL_FIFO_EXACT_TOLERANCE,
    PARTIAL_FIFO_EXACT_TRIALS,
    STRICT_EVENT_ORDERING_ULP_OFFSETS,
    partial_fifo_exact_cross_validation_check,
)


@pytest.fixture(scope="module")
def result() -> dict:
    return partial_fifo_exact_cross_validation_check()


def test_exact_cross_validation_passes_every_declared_criterion(result: dict) -> None:
    assert PARTIAL_FIFO_EXACT_TRIALS >= PARTIAL_FIFO_EXACT_MINIMUM_TRIALS
    assert all(result["criterion_results"].values())
    assert result["metrics"]["maximum_normalized_flow_difference"] <= (
        PARTIAL_FIFO_EXACT_TOLERANCE
    )
    assert result["metrics"]["hard_flow_constraint_violations"] == 0
    assert result["contract_consistency"]["passed"] is True
    assert result["contract_consistency"]["mismatches"] == []


def test_exact_cross_validation_covers_every_required_family(result: dict) -> None:
    counts = result["metrics"]["family_counts"]
    witnesses = result["metrics"]["family_witness_trials"]
    assert set(counts) == {
        "multi_input_multi_output",
        "zero_demand",
        "zero_supply",
        "full_fifo_degeneration",
        "realized_non_diagonal_partial_blocking",
        "active_interval_overlap",
        "successive_output_saturation",
        "atomic_simultaneous_event",
        "strict_event_ordering_later_nonbinding",
        "strict_event_ordering_minus_65_ulp",
        "strict_event_ordering_minus_63_ulp",
        "strict_event_ordering_minus_8_ulp",
        "strict_event_ordering_minus_1_ulp",
        "strict_event_ordering_exact",
        "strict_event_ordering_plus_1_ulp",
        "strict_event_ordering_plus_8_ulp",
        "strict_event_ordering_plus_63_ulp",
        "strict_event_ordering_plus_65_ulp",
    }
    assert all(count > 0 for count in counts.values())
    assert set(witnesses) == set(counts)
    assert all(0 <= trial < PARTIAL_FIFO_EXACT_TRIALS for trial in witnesses.values())
    assert result["metrics"]["unique_canonical_case_count"] == (
        PARTIAL_FIFO_EXACT_FROZEN_UNIQUE_CASES
    )

    assert result["configuration"]["strict_event_ordering_ulp_offsets"] == list(
        STRICT_EVENT_ORDERING_ULP_OFFSETS
    )

def test_exact_case_manifest_and_metrics_are_deterministic(result: dict) -> None:
    repeated = partial_fifo_exact_cross_validation_check()
    assert repeated["metrics"] == result["metrics"]
    assert repeated["criterion_results"] == result["criterion_results"]


def test_exact_reference_source_has_no_numpy_or_production_import(result: dict) -> None:
    source = inspect.getsource(exact_module)
    assert "numpy" not in source.lower()
    assert "cascade_pinn.physics" not in source
    assert "mutual_restriction_partial_fifo_junction" not in source
    independence = result["independence"]
    assert independence["exact_arithmetic_code_path"] is True
    assert independence["static_dependency_audit"]["passed"] is True
    assert independence["static_dependency_audit"]["unexpected_import_roots"] == []
    assert independence["static_dependency_audit"][
        "dangerous_builtin_references"
    ] == []
    assert independence["production_reverse_dependency_audit"]["passed"] is True
    assert independence["runtime_callables_match_audited_source_files"] is True
    assert independence["independent_human_replication"] is False
    assert independence["gate_review_or_signoff"] is False


def test_exact_cross_validation_result_is_strict_json(result: dict) -> None:
    encoded = json.dumps(result, allow_nan=False, sort_keys=True)
    assert json.loads(encoded)["metrics"] == result["metrics"]
    assert result["network_integration"] == "BLOCKED_SEPARATE_SCOPE"

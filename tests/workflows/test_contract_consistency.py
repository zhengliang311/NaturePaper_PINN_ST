from __future__ import annotations

import json
from pathlib import Path

import pytest

from cascade_pinn.verification.contract_consistency import (
    URBAN_JUNCTION_CONTRACT_PATH,
    audit_contract_scalars,
)


LOCKED_EXPECTED = {
    "verification_design.algorithmic_oracle.solver": "highs-ds",
    "verification_design.algorithmic_oracle.minimum_random_node_states": 1000,
    "verification_design.exact_rational_partial_fifo_reference.random_seed": 8260031,
    "verification_design.exact_rational_partial_fifo_reference.maximum_normalized_flow_difference": 5.0e-12,
    "verification_design.cyclic_mass_smoke_stress.open_mass_ledger_relative_error_max": 1.0e-3,
    "verification_design.cyclic_mass_smoke_stress.calibrated_60_to_90_minute_campaign": False,
    "verification_design.integrated_calibrated_campaign.status": "BLOCKED_NOT_IMPLEMENTED",
}


def test_locked_contract_matches_runtime_scalar_types_and_values() -> None:
    audit = audit_contract_scalars(
        URBAN_JUNCTION_CONTRACT_PATH,
        LOCKED_EXPECTED,
    )

    assert audit["passed"] is True
    assert audit["scope"] == "REQUIRED_MAPPING_SCALARS_ONLY"
    assert audit["complete_yaml_validation"] is False
    assert audit["required_path_count"] == len(LOCKED_EXPECTED)
    assert audit["matched_path_count"] == len(LOCKED_EXPECTED)
    assert audit["mismatches"] == []
    assert all(binding["matched"] is True for binding in audit["bindings"])
    json.dumps(audit, allow_nan=False, sort_keys=True)


@pytest.mark.parametrize(
    ("payload", "expected", "code"),
    [
        (
            "verification_design:\n"
            "  algorithmic_oracle:\n"
            "    minimum_random_node_states: 1000\n",
            {"verification_design.algorithmic_oracle.solver": "highs-ds"},
            "missing_path",
        ),
        (
            "verification_design:\n"
            "  algorithmic_oracle:\n"
            "    solver: highs-ds\n"
            "verification_design:\n"
            "  algorithmic_oracle:\n"
            "    solver: highs-ds\n",
            {"verification_design.algorithmic_oracle.solver": "highs-ds"},
            "duplicate_path",
        ),
        (
            "verification_design:\n"
            "  algorithmic_oracle:\n"
            "    minimum_random_node_states: \"1000\"\n",
            {
                "verification_design.algorithmic_oracle.minimum_random_node_states": 1000
            },
            "scalar_type_mismatch",
        ),
        (
            "verification_design:\n"
            "  algorithmic_oracle:\n"
            "    solver: highs-ipm\n",
            {"verification_design.algorithmic_oracle.solver": "highs-ds"},
            "scalar_value_mismatch",
        ),
    ],
)
def test_contract_mutations_fail_closed(
    tmp_path: Path,
    payload: str,
    expected: dict[str, str | int],
    code: str,
) -> None:
    contract = tmp_path / "mutated.yaml"
    contract.write_text(payload, encoding="utf-8", newline="\n")

    audit = audit_contract_scalars(contract, expected, source="mutated.yaml")

    assert audit["passed"] is False
    assert any(item["code"] == code for item in audit["mismatches"])
    assert audit["source"] == "mutated.yaml"

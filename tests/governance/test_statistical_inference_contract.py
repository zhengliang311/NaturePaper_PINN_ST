from __future__ import annotations

from pathlib import Path
from typing import Any

from ruamel.yaml import YAML

ROOT = Path(__file__).resolve().parents[2]
CONTRACT = ROOT / "configs/governance/statistical_inference_contract_v0.1.yaml"
SAP = ROOT / "configs/governance/statistical_analysis_plan.yaml"
REGISTRY = ROOT / "configs/governance/estimand_registry.yaml"


def _load_yaml(path: Path) -> Any:
    parser = YAML(typ="safe")
    return parser.load(path.read_text(encoding="utf-8"))


def _tbd_paths(value: Any, prefix: tuple[str, ...] = ()) -> set[str]:
    if isinstance(value, dict):
        result: set[str] = set()
        for key, child in value.items():
            if prefix == () and key == "confirmatory_readiness":
                continue
            result.update(_tbd_paths(child, (*prefix, str(key))))
        return result
    if isinstance(value, list):
        result = set()
        for index, child in enumerate(value):
            result.update(_tbd_paths(child, (*prefix, str(index))))
        return result
    if isinstance(value, str) and (value == "TBD" or value.startswith("TBD_")):
        return {".".join(prefix)}
    return set()


def test_statistical_contract_blocks_seed_pseudoreplication_and_complete_case_deletion() -> None:
    contract = _load_yaml(CONTRACT)

    hierarchy = contract["sampling_hierarchy"]
    failures = contract["failed_runs"]
    assert hierarchy["random_seed_is_scientific_replication"] is False
    assert hierarchy["inference_input"] == "one collapsed effect per scientific unit"
    assert hierarchy["complete_common_repeat_roster_required"] is True
    assert failures["retain_all_registered_failures"] is True
    assert failures["complete_case_analysis_role"].startswith("PROHIBITED_AS_PRIMARY")


def test_machine_robustness_requires_equivalence_and_forbids_naive_pooling() -> None:
    contract = _load_yaml(CONTRACT)
    machine = contract["compute_environment_sensitivity"]

    assert machine["primary_robustness_estimand"] == (
        "average paired method-by-compute-environment interaction"
    )
    assert machine["nonsignificant_difference_means_equivalence"] is False
    assert machine["naive_pooling_across_environments_allowed"] is False
    assert machine["margin_must_be_frozen_before_results"] is True
    assert machine["average_equivalence_alone_establishes_configuration_independence"] is False
    assert machine["heterogeneity_guard"]["report_by_city_and_event_stratum"] is True
    repeat_guard = machine["within_unit_repeat_stability_guard"]
    assert repeat_guard["seeds_increase_scientific_sample_size"] is False
    assert repeat_guard["required_for_machine_robustness"] is True
    assert len(machine["required_environment_covariates"]) >= 7


def test_exact_identity_records_are_hashed_inside_the_inference_boundary() -> None:
    contract = _load_yaml(CONTRACT)
    pairing = contract["pairing"]

    assert pairing["caller_supplied_unverified_digest_is_sufficient"] is False
    assert pairing["upstream_schema_and_semantic_validation_required_before_identity_binding"] is (
        True
    )
    assert all("record bytes" in binding for binding in pairing["exact_identity_bindings"])
    roster = pairing["scientific_design_roster_binding"]
    assert roster["schema_version"] == "PAIRED-CLUSTER-SCIENTIFIC-DESIGN-v0.1"
    assert roster["canonical_utf8_json_required"] is True
    assert roster["exact_fields"] == [
        "scientific_unit_ids",
        "parent_cluster_ids",
        "city_ids",
        "repeat_roster",
    ]
    assert roster["hierarchy_or_roster_relabelling_after_validation_allowed"] is False
    assert roster["cluster_count_or_degrees_of_freedom_from_unbound_labels_allowed"] is False


def test_every_tbd_path_is_enumerated_and_blocks_confirmatory_use() -> None:
    contract = _load_yaml(CONTRACT)
    sap = _load_yaml(SAP)
    registry = _load_yaml(REGISTRY)
    readiness = contract["confirmatory_readiness"]
    expected = (
        {
            f"configs/governance/statistical_inference_contract_v0.1.yaml::{path}"
            for path in _tbd_paths(contract)
        }
        | {f"configs/governance/statistical_analysis_plan.yaml::{path}" for path in _tbd_paths(sap)}
        | {f"configs/governance/estimand_registry.yaml::{path}" for path in _tbd_paths(registry)}
    )

    assert readiness["authorized"] is False
    assert readiness["any_tbd_value_blocks_authorization"] is True
    assert sap["status"] == "DRAFT"
    assert set(readiness["linked_authority_files"]) == {
        "configs/governance/statistical_inference_contract_v0.1.yaml",
        "configs/governance/statistical_analysis_plan.yaml",
        "configs/governance/estimand_registry.yaml",
    }
    assert {
        sap["estimands"]["registry"],
        sap["endpoints"]["registry"],
        sap["hypothesis_tests"]["registry"],
    } == {"configs/governance/estimand_registry.yaml"}
    assert expected == set(readiness["unresolved_tbd_paths"])


def test_analysis_plan_links_executable_inference_contract_without_claiming_readiness() -> None:
    sap = _load_yaml(SAP)
    contract = _load_yaml(CONTRACT)

    assert sap["status"] == "DRAFT"
    assert sap["models"]["implementation_contract"] == (
        "configs/governance/statistical_inference_contract_v0.1.yaml"
    )
    assert sap["compute_environment_sensitivity"]["p_value_nonsignificance_is_equivalence"] is (
        False
    )
    assert sap["hypothesis_tests"]["directional_superiority_one_sided_alpha"] == 0.025
    assert sap["hypothesis_tests"]["compute_environment_equivalence_tost_alpha"] == 0.05
    assert sap["models"]["claim_specific_models"]["FH3"].startswith(
        "TBD_RANDOMIZATION_AWARE_CLUSTER_ITT"
    )
    cr1_authorizes = contract["primary_inference"][
        "cr1_alone_authorizes_few_cluster_confirmatory_inference"
    ]
    assert cr1_authorizes is False
    assert contract["status"] == "DRAFT_METHOD_IMPLEMENTED_THRESHOLDS_PENDING"
    assert contract["scope"]["establishes_scientific_evidence_by_itself"] is False

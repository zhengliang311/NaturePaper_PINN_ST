from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from pathlib import Path

import pytest

from cascade_pinn.sumo import eight_slot_companion_v06 as companion_module
from cascade_pinn.sumo import eight_slot_release_pin_v01 as module
from cascade_pinn.sumo.campaign_manifest_v05 import canonical_json_bytes
from cascade_pinn.sumo.eight_slot_companion_v06 import generate_eight_slot_companion_v06
from cascade_pinn.sumo.eight_slot_release_pin_v01 import (
    EightSlotReleasePinV01Error,
    generate_eight_slot_release_pin_v01,
    verify_eight_slot_release_pin_v01,
)

ROOT = Path(__file__).resolve().parents[2]
BASE_CONTRACT_PATH = (
    ROOT / "configs" / "environments" / "sumo_external_execution_authority_contract_v0.2.json"
)
RELEASE_CONTRACT_PATH = ROOT / module.RELEASE_CONTRACT_RELATIVE_PATH
EXTERNAL_RELEASE_CONTRACT_PATH = ROOT / module.EXTERNAL_RELEASE_CONTRACT_RELATIVE_PATH
SOURCE_COMMIT = "1" * 40
RELEASE_SOURCE_COMMIT = "2" * 40


def _sha(value: str | bytes) -> str:
    raw = value.encode("utf-8") if type(value) is str else value
    return hashlib.sha256(raw).hexdigest()


def _components() -> dict[str, str]:
    return {axis: _sha(f"factor-axis-{axis}") for axis in companion_module.FACTOR_AXES}


def _factor_identity(components: dict[str, str]) -> str:
    return _sha(
        canonical_json_bytes(
            {
                "domain": companion_module.FACTOR_IDENTITY_DOMAIN,
                "factor_axis_component_sha256_by_axis": components,
            }
        )
    )


def _runtime_identity(components: dict[str, str]) -> str:
    return _sha(
        canonical_json_bytes(
            {
                "domain": companion_module.RUNTIME_EQUIVALENCE_DOMAIN,
                "factor_axis_component_sha256_by_axis": components,
            }
        )
    )


@pytest.fixture(scope="module")
def base_contract_raw() -> bytes:
    return BASE_CONTRACT_PATH.read_bytes()


@pytest.fixture(scope="module")
def release_contract_raw() -> bytes:
    return RELEASE_CONTRACT_PATH.read_bytes()


@pytest.fixture(scope="module")
def external_release_contract_raw() -> bytes:
    return EXTERNAL_RELEASE_CONTRACT_PATH.read_bytes()


@pytest.fixture(scope="module")
def t2_manifest_raw(base_contract_raw: bytes) -> bytes:
    contract = json.loads(base_contract_raw)
    relative = contract["crosswalk_policy"]["t2_v05"]["campaign_manifest_relative_path"]
    return (ROOT / relative).read_bytes()


def _plan(*, base_contract_raw: bytes, t2_manifest_raw: bytes, ready: bool = True) -> dict:
    baseline_report = _sha("baseline-selection-admission") if ready else None
    environment_report = _sha("environment-admission") if ready else None
    components = _components()
    factor_identity = _factor_identity(components)
    runtime_identity = _runtime_identity(components)
    methods = [
        {
            "budget_specification_raw_sha256": _sha("common-fixed-work-budget"),
            "expected_work_count": 9000,
            "implementation_artifact_set_raw_sha256": _sha("candidate-code"),
            "method_configuration_raw_sha256": _sha("candidate-configuration"),
            "method_id": "candidate-method",
            "method_order": 0,
            "method_role": "CANDIDATE",
            "selection_report_raw_sha256_or_null": None,
            "work_count_unit": "simulation_steps",
        },
        {
            "budget_specification_raw_sha256": _sha("common-fixed-work-budget"),
            "expected_work_count": 9000,
            "implementation_artifact_set_raw_sha256": _sha("baseline-code"),
            "method_configuration_raw_sha256": _sha("baseline-configuration"),
            "method_id": "strongest-baseline-method",
            "method_order": 1,
            "method_role": "STRONGEST_BASELINE",
            "selection_report_raw_sha256_or_null": baseline_report,
            "work_count_unit": "simulation_steps",
        },
    ]
    environments = [
        {
            "canonical_sumo_command_raw_sha256": _sha("sumo-command"),
            "environment_id": "reference-environment",
            "environment_order": 0,
            "environment_role": "REFERENCE",
            "factor_axis_component_sha256_by_axis": components,
            "factor_axis_identity_sha256": factor_identity,
            "host_role_id": "reference-host-role",
            "normalized_environment_raw_sha256": _sha("normalized-reference"),
            "physical_instance_identity_sha256": _sha("reference-instance"),
            "runtime_equivalence_identity_sha256": runtime_identity,
            "sumo_binary_raw_sha256": _sha("sumo-binary"),
            "sumo_semantic_version": "1.25.0",
            "v03_environment_contract_raw_sha256": _sha("v03-environment"),
        },
        {
            "canonical_sumo_command_raw_sha256": _sha("sumo-command"),
            "environment_id": "target-environment",
            "environment_order": 1,
            "environment_role": "TARGET",
            "factor_axis_component_sha256_by_axis": components,
            "factor_axis_identity_sha256": factor_identity,
            "host_role_id": "target-host-role",
            "normalized_environment_raw_sha256": _sha("normalized-target"),
            "physical_instance_identity_sha256": _sha("target-instance"),
            "runtime_equivalence_identity_sha256": runtime_identity,
            "sumo_binary_raw_sha256": _sha("sumo-binary"),
            "sumo_semantic_version": "1.25.0",
            "v03_environment_contract_raw_sha256": _sha("v03-environment"),
        },
    ]
    return {
        "authorizes_sumo_execution": False,
        "binding_readiness": {
            "baseline_selection_chronology_declared": ready,
            "baseline_selection_report_raw_sha256_or_null": baseline_report,
            "binding_prerequisites_declared_complete": ready,
            "environment_admission_report_raw_sha256_or_null": environment_report,
            "environment_host_role_mapping_declared_frozen": ready,
            "environment_runtime_admission_declared": ready,
            "method_implementation_and_budget_bindings_declared_frozen": ready,
        },
        "blocked_randomization_algorithm": companion_module.BLOCK_RANDOMIZATION_ALGORITHM,
        "blocked_randomization_key_sha256": _sha("public-randomization-key"),
        "contrast_family_id": "machine-common-runtime-family",
        "environment_bindings": environments,
        "environment_contrast_type": "CROSS_HOST_COMMON_RUNTIME",
        "external_authority_contract_raw_sha256": _sha(base_contract_raw),
        "method_bindings": methods,
        "plan_id": "t2-v06-release-pin-test-plan",
        "preregistered_changed_factor_axes": [],
        "schema_version": companion_module.BINDING_PLAN_SCHEMA_VERSION,
        "t2_v05_manifest_raw_sha256": _sha(t2_manifest_raw),
    }


@pytest.fixture(scope="module")
def binding_plan(base_contract_raw: bytes, t2_manifest_raw: bytes) -> dict:
    return _plan(base_contract_raw=base_contract_raw, t2_manifest_raw=t2_manifest_raw)


@pytest.fixture(scope="module")
def binding_plan_raw(binding_plan: dict) -> bytes:
    return canonical_json_bytes(binding_plan)


@pytest.fixture(scope="module")
def companion_raw(
    base_contract_raw: bytes,
    t2_manifest_raw: bytes,
    binding_plan_raw: bytes,
) -> bytes:
    return generate_eight_slot_companion_v06(
        t2_manifest_raw=t2_manifest_raw,
        binding_plan_raw=binding_plan_raw,
        generator_source_commit=SOURCE_COMMIT,
        external_authority_contract_raw=base_contract_raw,
    )


@pytest.fixture(scope="module")
def evidence_report(binding_plan: dict, base_contract_raw: bytes, t2_manifest_raw: bytes) -> dict:
    readiness = binding_plan["binding_readiness"]
    return {
        "authorizes_sumo_execution": False,
        "baseline_selection_raw_replay_passed": True,
        "baseline_selection_report_raw_sha256": readiness[
            "baseline_selection_report_raw_sha256_or_null"
        ],
        "binding_prerequisites_replayed_complete": True,
        "environment_admission_raw_replay_passed": True,
        "environment_admission_report_raw_sha256": readiness[
            "environment_admission_report_raw_sha256_or_null"
        ],
        "environment_bindings_payload_sha256": _sha(
            canonical_json_bytes(binding_plan["environment_bindings"])
        ),
        "environment_host_role_mapping_raw_replay_passed": True,
        "external_authority_contract_raw_sha256": _sha(base_contract_raw),
        "method_bindings_payload_sha256": _sha(
            canonical_json_bytes(binding_plan["method_bindings"])
        ),
        "method_bindings_raw_replay_passed": True,
        "schema_version": module.EVIDENCE_SCHEMA_VERSION,
        "status": module.EVIDENCE_STATUS,
        "t2_v05_manifest_raw_sha256": _sha(t2_manifest_raw),
        "verifier_source_commit": "3" * 40,
        "verifier_source_set_sha256": _sha("binding-evidence-verifier-source-set"),
    }


@pytest.fixture(scope="module")
def evidence_report_raw(evidence_report: dict) -> bytes:
    return canonical_json_bytes(evidence_report)


@pytest.fixture(scope="module")
def generation_inputs(
    base_contract_raw: bytes,
    release_contract_raw: bytes,
    external_release_contract_raw: bytes,
    t2_manifest_raw: bytes,
    binding_plan_raw: bytes,
    companion_raw: bytes,
    evidence_report_raw: bytes,
) -> dict:
    return {
        "release_id": "t2-v06-release-pin-test",
        "release_source_commit": RELEASE_SOURCE_COMMIT,
        "expected_companion_generator_source_commit": SOURCE_COMMIT,
        "external_authority_contract_raw": base_contract_raw,
        "t2_manifest_raw": t2_manifest_raw,
        "binding_plan_raw": binding_plan_raw,
        "companion_raw": companion_raw,
        "binding_evidence_report_raw": evidence_report_raw,
        "release_contract_raw": release_contract_raw,
        "external_release_contract_raw": external_release_contract_raw,
        "test_only_allow_synthetic_evidence": True,
    }


@pytest.fixture(scope="module")
def release_pin_raw(generation_inputs: dict) -> bytes:
    return generate_eight_slot_release_pin_v01(**generation_inputs)


def test_release_overlay_pins_base_and_schema_contract_exact_bytes(
    base_contract_raw: bytes,
    release_contract_raw: bytes,
    external_release_contract_raw: bytes,
) -> None:
    overlay = json.loads(external_release_contract_raw)
    assert overlay["base_authority_contract_raw_sha256"] == _sha(base_contract_raw)
    assert overlay["release_pin_contract_raw_sha256"] == _sha(release_contract_raw)
    assert _sha(base_contract_raw) == module.EXPECTED_BASE_CONTRACT_RAW_SHA256
    assert _sha(release_contract_raw) == module.EXPECTED_RELEASE_CONTRACT_RAW_SHA256
    assert (
        _sha(external_release_contract_raw) == module.EXPECTED_EXTERNAL_RELEASE_CONTRACT_RAW_SHA256
    )
    assert overlay["authorizes_sumo_execution"] is False
    assert overlay["release_instance_hash_forbidden_in_base_or_release_contract"] is True
    assert overlay["expected_release_pin_raw_sha256_source"].startswith("FIXED_TRUSTED_DEPLOYMENT")


def test_dependency_graph_is_strictly_acyclic_and_release_pin_is_leaf(
    release_contract_raw: bytes,
) -> None:
    contract = json.loads(release_contract_raw)
    dag = contract["dependency_dag_policy"]
    order = {name: index for index, name in enumerate(dag["ordered_nodes"])}
    assert all(order[source] < order[target] for source, target in dag["directed_edges"])
    assert not any(source == "RELEASE_PIN_ENVELOPE" for source, _ in dag["directed_edges"])
    assert dag["upstream_artifact_may_bind_release_pin_raw_sha256"] is False


def test_release_pin_binds_complete_slot_union_but_authorizes_nothing(
    release_pin_raw: bytes,
) -> None:
    pin = json.loads(release_pin_raw)
    assert pin["schema_version"] == module.SCHEMA_VERSION
    assert pin["status"] == module.TEST_PIN_STATUS
    assert pin["frozen_slot_count"] == 1056
    assert pin["release_pin_is_terminal_one_way_leaf"] is True
    assert pin["upstream_artifacts_bind_release_pin_raw_sha256"] is False
    assert all(value is False for value in pin["admission_policy"].values())
    assert pin["binding_evidence_independently_replayed"] is False
    assert pin["production_release_pin"] is False
    assert pin["test_only_synthetic_evidence"] is True
    assert pin["dependency_direction"] == [
        "BASE_EXTERNAL_AUTHORITY_CONTRACT",
        "T2_V05_MANIFEST",
        "RELEASE_PIN_CONTRACT",
        "BINDING_EVIDENCE_REPORT",
        "PROJECT_BINDING_PLAN",
        "STRUCTURAL_COMPANION",
        "RELEASE_SEMANTICS_OVERLAY",
        "RELEASE_GENERATOR_SOURCE_SET",
        "RELEASE_PIN_ENVELOPE",
    ]
    assert "expected_release_pin_raw_sha256" not in pin
    assert pin["release_generator_source_binding"]["source_records"] == [
        {
            "byte_count": (ROOT / path).stat().st_size,
            "relative_path": path,
            "sha256": _sha((ROOT / path).read_bytes()),
            "source_order": order,
        }
        for order, path in enumerate(module.SOURCE_PATHS)
    ]
    assert canonical_json_bytes(pin) == release_pin_raw


def test_release_pin_replays_exactly(release_pin_raw: bytes, generation_inputs: dict) -> None:
    observed = verify_eight_slot_release_pin_v01(
        release_pin_raw,
        expected_release_pin_raw_sha256=_sha(release_pin_raw),
        **generation_inputs,
    )
    assert (
        observed["release_pin_payload_sha256"]
        == json.loads(release_pin_raw)["release_pin_payload_sha256"]
    )


@pytest.mark.parametrize(
    "field",
    [
        "baseline_selection_raw_replay_passed",
        "binding_prerequisites_replayed_complete",
        "environment_admission_raw_replay_passed",
        "environment_host_role_mapping_raw_replay_passed",
        "method_bindings_raw_replay_passed",
    ],
)
def test_rejects_each_incomplete_evidence_replay(
    field: str,
    generation_inputs: dict,
    evidence_report: dict,
) -> None:
    changed = deepcopy(generation_inputs)
    report = deepcopy(evidence_report)
    report[field] = False
    changed["binding_evidence_report_raw"] = canonical_json_bytes(report)
    with pytest.raises(EightSlotReleasePinV01Error, match="incomplete"):
        generate_eight_slot_release_pin_v01(**changed)


def test_rejects_evidence_that_refers_to_downstream_plan(
    generation_inputs: dict,
    evidence_report: dict,
) -> None:
    changed = deepcopy(generation_inputs)
    report = deepcopy(evidence_report)
    report["binding_plan_raw_sha256"] = _sha(changed["binding_plan_raw"])
    changed["binding_evidence_report_raw"] = canonical_json_bytes(report)
    with pytest.raises(EightSlotReleasePinV01Error, match="missing or additional"):
        generate_eight_slot_release_pin_v01(**changed)


def test_rejects_method_or_environment_projection_drift(
    generation_inputs: dict,
    evidence_report: dict,
) -> None:
    for field in ("method_bindings_payload_sha256", "environment_bindings_payload_sha256"):
        changed = deepcopy(generation_inputs)
        report = deepcopy(evidence_report)
        report[field] = "0" * 64
        changed["binding_evidence_report_raw"] = canonical_json_bytes(report)
        with pytest.raises(EightSlotReleasePinV01Error, match="binding differs"):
            generate_eight_slot_release_pin_v01(**changed)


def test_rejects_incomplete_project_binding_plan(
    generation_inputs: dict,
    base_contract_raw: bytes,
    t2_manifest_raw: bytes,
) -> None:
    changed = deepcopy(generation_inputs)
    plan_raw = canonical_json_bytes(
        _plan(base_contract_raw=base_contract_raw, t2_manifest_raw=t2_manifest_raw, ready=False)
    )
    changed["binding_plan_raw"] = plan_raw
    changed["companion_raw"] = generate_eight_slot_companion_v06(
        t2_manifest_raw=t2_manifest_raw,
        binding_plan_raw=plan_raw,
        generator_source_commit=SOURCE_COMMIT,
        external_authority_contract_raw=base_contract_raw,
    )
    with pytest.raises(EightSlotReleasePinV01Error, match="prerequisites are incomplete"):
        generate_eight_slot_release_pin_v01(**changed)


def test_rejects_overlay_or_base_contract_drift(generation_inputs: dict) -> None:
    for field in ("base_authority_contract_raw_sha256", "release_pin_contract_raw_sha256"):
        changed = deepcopy(generation_inputs)
        overlay = json.loads(changed["external_release_contract_raw"])
        overlay[field] = "0" * 64
        changed["external_release_contract_raw"] = (
            json.dumps(overlay, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
        )
        with pytest.raises(EightSlotReleasePinV01Error, match="fixed exact bytes"):
            generate_eight_slot_release_pin_v01(**changed)

    changed = deepcopy(generation_inputs)
    base = json.loads(changed["external_authority_contract_raw"])
    base["contract_id"] = "substituted-base-contract"
    changed["external_authority_contract_raw"] = (
        json.dumps(base, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
    )
    with pytest.raises(EightSlotReleasePinV01Error, match="fixed exact bytes"):
        generate_eight_slot_release_pin_v01(**changed)


def test_rejects_any_release_contract_mutation_before_cycle_reinterpretation(
    generation_inputs: dict,
) -> None:
    changed = deepcopy(generation_inputs)
    contract = json.loads(changed["release_contract_raw"])
    contract["dependency_dag_policy"]["directed_edges"].append(
        ["RELEASE_PIN_ENVELOPE", "PROJECT_BINDING_PLAN"]
    )
    changed["release_contract_raw"] = (
        json.dumps(contract, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
    )
    overlay = json.loads(changed["external_release_contract_raw"])
    overlay["release_pin_contract_raw_sha256"] = _sha(changed["release_contract_raw"])
    changed["external_release_contract_raw"] = (
        json.dumps(overlay, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
    )
    with pytest.raises(EightSlotReleasePinV01Error, match="fixed exact bytes"):
        generate_eight_slot_release_pin_v01(**changed)


def test_rejects_release_pin_byte_or_payload_tampering(
    release_pin_raw: bytes,
    generation_inputs: dict,
) -> None:
    pin = json.loads(release_pin_raw)
    pin["release_id"] = "substituted-release"
    tampered = canonical_json_bytes(pin)
    with pytest.raises(EightSlotReleasePinV01Error, match="payload hash differs"):
        verify_eight_slot_release_pin_v01(
            tampered,
            expected_release_pin_raw_sha256=_sha(tampered),
            **generation_inputs,
        )

    pin["release_pin_payload_sha256"] = _sha(
        canonical_json_bytes(
            {key: value for key, value in pin.items() if key != "release_pin_payload_sha256"}
        )
    )
    recomputed = canonical_json_bytes(pin)
    with pytest.raises(EightSlotReleasePinV01Error, match="complete regeneration"):
        verify_eight_slot_release_pin_v01(
            recomputed,
            expected_release_pin_raw_sha256=_sha(recomputed),
            **generation_inputs,
        )


def test_production_generation_is_fail_closed(generation_inputs: dict) -> None:
    changed = deepcopy(generation_inputs)
    changed["test_only_allow_synthetic_evidence"] = False
    with pytest.raises(
        EightSlotReleasePinV01Error, match="production release generation is blocked"
    ):
        generate_eight_slot_release_pin_v01(**changed)


def test_verifier_requires_external_complete_raw_hash(
    release_pin_raw: bytes,
    generation_inputs: dict,
) -> None:
    with pytest.raises(EightSlotReleasePinV01Error, match="trusted deployment hash"):
        verify_eight_slot_release_pin_v01(
            release_pin_raw,
            expected_release_pin_raw_sha256="0" * 64,
            **generation_inputs,
        )


def test_invalid_release_identity_fails_before_generation(generation_inputs: dict) -> None:
    changed = deepcopy(generation_inputs)
    changed["release_source_commit"] = "not-a-commit"
    with pytest.raises(EightSlotReleasePinV01Error, match="Git commit"):
        generate_eight_slot_release_pin_v01(**changed)

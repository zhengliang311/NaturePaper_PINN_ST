from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from collections import Counter
from copy import deepcopy
from pathlib import Path

import pytest

from cascade_pinn.sumo import eight_slot_companion_v06 as module
from cascade_pinn.sumo.campaign_manifest_v05 import canonical_json_bytes
from cascade_pinn.sumo.eight_slot_companion_v06 import (
    EightSlotCompanionV06Error,
    generate_eight_slot_companion_v06,
    verify_eight_slot_companion_v06,
    verify_local_source_commit_binding_v06,
)

ROOT = Path(__file__).resolve().parents[2]
CONTRACT_PATH = (
    ROOT / "configs" / "environments" / "sumo_external_execution_authority_contract_v0.2.json"
)
CLI_PATH = ROOT / "scripts" / "sumo" / "generate_eight_slot_companion_v06.py"
SOURCE_COMMIT = "1" * 40


def _sha(value: str | bytes) -> str:
    raw = value.encode("utf-8") if type(value) is str else value
    return hashlib.sha256(raw).hexdigest()


def _factor_components() -> dict[str, str]:
    return {axis: _sha(f"factor-axis-{axis}") for axis in module.FACTOR_AXES}


def _factor_identity(components: dict[str, str]) -> str:
    return _sha(
        canonical_json_bytes(
            {
                "domain": "T2-COMPUTE-FACTOR-AXIS-IDENTITY-v0.6",
                "factor_axis_component_sha256_by_axis": components,
            }
        )
    )


@pytest.fixture(scope="module")
def contract_raw() -> bytes:
    return CONTRACT_PATH.read_bytes()


@pytest.fixture(scope="module")
def t2_manifest_raw(contract_raw: bytes) -> bytes:
    contract = json.loads(contract_raw)
    relative = contract["crosswalk_policy"]["t2_v05"]["campaign_manifest_relative_path"]
    return (ROOT / relative).read_bytes()


def _binding_plan(
    *,
    contract_raw: bytes,
    t2_manifest_raw: bytes,
    ready: bool = False,
) -> dict:
    baseline_report = _sha("baseline-selection-report") if ready else None
    environment_report = _sha("environment-admission-report") if ready else None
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
        "blocked_randomization_algorithm": module.BLOCK_RANDOMIZATION_ALGORITHM,
        "blocked_randomization_key_sha256": _sha("public-randomization-key"),
        "contrast_family_id": "machine-common-runtime-family",
        "environment_bindings": [
            {
                "canonical_sumo_command_raw_sha256": _sha("sumo-command"),
                "environment_id": "reference-environment",
                "environment_order": 0,
                "environment_role": "REFERENCE",
                "factor_axis_component_sha256_by_axis": _factor_components(),
                "factor_axis_identity_sha256": _factor_identity(_factor_components()),
                "host_role_id": "reference-host-role",
                "normalized_environment_raw_sha256": _sha("normalized-reference"),
                "physical_instance_identity_sha256": _sha("reference-instance"),
                "runtime_equivalence_identity_sha256": _sha("common-runtime"),
                "sumo_binary_raw_sha256": _sha("sumo-binary"),
                "sumo_semantic_version": "1.25.0",
                "v03_environment_contract_raw_sha256": _sha("v03-environment"),
            },
            {
                "canonical_sumo_command_raw_sha256": _sha("sumo-command"),
                "environment_id": "target-environment",
                "environment_order": 1,
                "environment_role": "TARGET",
                "factor_axis_component_sha256_by_axis": _factor_components(),
                "factor_axis_identity_sha256": _factor_identity(_factor_components()),
                "host_role_id": "target-host-role",
                "normalized_environment_raw_sha256": _sha("normalized-target"),
                "physical_instance_identity_sha256": _sha("target-instance"),
                "runtime_equivalence_identity_sha256": _sha("common-runtime"),
                "sumo_binary_raw_sha256": _sha("sumo-binary"),
                "sumo_semantic_version": "1.25.0",
                "v03_environment_contract_raw_sha256": _sha("v03-environment"),
            },
        ],
        "environment_contrast_type": "CROSS_HOST_COMMON_RUNTIME",
        "external_authority_contract_raw_sha256": _sha(contract_raw),
        "method_bindings": [
            {
                "budget_specification_raw_sha256": _sha("common-budget"),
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
                "budget_specification_raw_sha256": _sha("common-budget"),
                "expected_work_count": 9000,
                "implementation_artifact_set_raw_sha256": _sha("baseline-code"),
                "method_configuration_raw_sha256": _sha("baseline-configuration"),
                "method_id": "strongest-baseline-method",
                "method_order": 1,
                "method_role": "STRONGEST_BASELINE",
                "selection_report_raw_sha256_or_null": baseline_report,
                "work_count_unit": "simulation_steps",
            },
        ],
        "plan_id": "t2-v06-structural-test-plan",
        "preregistered_changed_factor_axes": [],
        "schema_version": module.BINDING_PLAN_SCHEMA_VERSION,
        "t2_v05_manifest_raw_sha256": _sha(t2_manifest_raw),
    }


@pytest.fixture(scope="module")
def binding_plan_raw(contract_raw: bytes, t2_manifest_raw: bytes) -> bytes:
    return canonical_json_bytes(
        _binding_plan(contract_raw=contract_raw, t2_manifest_raw=t2_manifest_raw)
    )


@pytest.fixture(scope="module")
def companion_raw(
    t2_manifest_raw: bytes,
    binding_plan_raw: bytes,
    contract_raw: bytes,
) -> bytes:
    return generate_eight_slot_companion_v06(
        t2_manifest_raw=t2_manifest_raw,
        binding_plan_raw=binding_plan_raw,
        generator_source_commit=SOURCE_COMMIT,
        external_authority_contract_raw=contract_raw,
    )


@pytest.fixture(scope="module")
def companion(companion_raw: bytes) -> dict:
    return json.loads(companion_raw)


def test_complete_eight_slot_cardinality_and_non_authority(companion: dict) -> None:
    assert companion["schema_version"] == module.SCHEMA_VERSION
    assert companion["software_status"] == module.SOFTWARE_STATUS
    assert companion["combined_scientific_cell_count"] == 132
    assert companion["combined_t2_arm_run_count"] == 264
    assert companion["combined_execution_slot_count"] == 1056
    assert [
        (row["scientific_cell_count"], row["t2_arm_run_count"], row["execution_slot_count"])
        for row in companion["campaigns"]
    ] == [(12, 24, 96), (120, 240, 960)]
    assert companion["machine_and_seed_count_as_scientific_units"] is False
    assert companion["authorizes_sumo_execution"] is False
    assert companion["binding_evidence_raw_replay_established"] is False
    assert companion["binding_prerequisites_declared_complete"] is False
    assert companion["production_binding_complete"] is False
    assert companion["admission_policy"] == {
        "authorizes_sumo_execution": False,
        "external_frozen_roster_established": False,
        "formal_admission": False,
        "scientific_inference_supported": False,
        "structural_companion_regeneration_can_pass": True,
    }


def test_each_cell_is_exact_cartesian_product_and_planned_run_repeats_four_times(
    companion: dict,
) -> None:
    all_slots = [
        slot for campaign in companion["campaigns"] for slot in campaign["canonical_slot_records"]
    ]
    multiplicity = Counter(slot["t2_v05_planned_run_id"] for slot in all_slots)
    assert len(multiplicity) == 264
    assert set(multiplicity.values()) == {4}
    assert len({slot["companion_slot_id"] for slot in all_slots}) == 1056
    assert len({slot["companion_slot_raw_identity_sha256"] for slot in all_slots}) == 1056

    cells: dict[str, list[dict]] = {}
    for slot in all_slots:
        cells.setdefault(slot["scientific_unit_raw_identity_sha256"], []).append(slot)
    assert len(cells) == 132
    expected_coordinates = {
        (arm, method, environment)
        for arm in module.ARM_ROLES
        for method in module.METHOD_ROLES
        for environment in module.ENVIRONMENT_ROLES
    }
    for rows in cells.values():
        assert len(rows) == 8
        assert {
            (row["arm_role"], row["method_role"], row["environment_role"]) for row in rows
        } == expected_coordinates
        assert len({row["scientific_unit_id"] for row in rows}) == 1
        assert len({row["roster_pair_id"] for row in rows}) == 1
        assert all(row["retained_terminal_record_required"] for row in rows)


def test_canonical_roster_order_and_blocked_execution_order_are_both_exact(
    companion: dict,
) -> None:
    for campaign in companion["campaigns"]:
        slots = campaign["canonical_slot_records"]
        assert [row["canonical_slot_order"] for row in slots] == list(range(len(slots)))
        assert [
            row["execution_order"] for row in sorted(slots, key=lambda row: row["execution_order"])
        ] == list(range(len(slots)))
        assert len(campaign["randomized_block_order"]) == campaign["scientific_cell_count"]
        assert len(set(campaign["randomized_block_order"])) == campaign["scientific_cell_count"]
        for block_id in campaign["randomized_block_order"]:
            block = sorted(
                (row for row in slots if row["blocked_randomization_block_id"] == block_id),
                key=lambda row: row["execution_order"],
            )
            assert len(block) == 8
            assert [row["execution_order_within_block"] for row in block] == list(range(8))
            assert [row["execution_order"] for row in block] == list(
                range(block[0]["execution_order"], block[0]["execution_order"] + 8)
            )


def test_complete_regeneration_and_source_set_binding(
    companion_raw: bytes,
    binding_plan_raw: bytes,
    t2_manifest_raw: bytes,
    contract_raw: bytes,
) -> None:
    verified = verify_eight_slot_companion_v06(
        companion_raw,
        t2_manifest_raw=t2_manifest_raw,
        binding_plan_raw=binding_plan_raw,
        expected_generator_source_commit=SOURCE_COMMIT,
        external_authority_contract_raw=contract_raw,
    )
    records = verified["generator_binding"]["source_records"]
    assert [row["relative_path"] for row in records] == list(module.SOURCE_PATHS)
    for row in records:
        raw = (ROOT / row["relative_path"]).read_bytes()
        assert row["byte_count"] == len(raw)
        assert row["sha256"] == _sha(raw)
    preimage = {"source_records": records}
    assert verified["generator_binding"]["source_set_sha256"] == _sha(
        canonical_json_bytes(preimage)
    )


def _rehash_companion(value: dict) -> bytes:
    changed = deepcopy(value)
    for campaign in changed["campaigns"]:
        campaign.pop("campaign_payload_sha256")
        campaign["campaign_payload_sha256"] = _sha(canonical_json_bytes(campaign))
    changed.pop("companion_payload_sha256")
    changed["companion_payload_sha256"] = _sha(canonical_json_bytes(changed))
    return canonical_json_bytes(changed)


def test_regeneration_rejects_slot_tampering_after_attacker_rehashes(
    companion: dict,
    binding_plan_raw: bytes,
    t2_manifest_raw: bytes,
    contract_raw: bytes,
) -> None:
    changed = deepcopy(companion)
    changed["campaigns"][0]["canonical_slot_records"][0]["host_role_id"] = "forged-host"
    forged = _rehash_companion(changed)
    with pytest.raises(EightSlotCompanionV06Error, match="complete regeneration"):
        verify_eight_slot_companion_v06(
            forged,
            t2_manifest_raw=t2_manifest_raw,
            binding_plan_raw=binding_plan_raw,
            expected_generator_source_commit=SOURCE_COMMIT,
            external_authority_contract_raw=contract_raw,
        )


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        ("budget", "fixed-work budgets differ"),
        ("clone_method", "method bindings collapse"),
        ("baseline_readiness", "baseline-selection readiness"),
        ("same_cross_host", "cross-host contrast maps to the same host"),
        ("runtime", "inconsistent explicit runtime fields"),
        ("explicit_runtime", "inconsistent explicit runtime fields"),
        ("component_axis", "changed factor axes differ"),
        ("axis_order", "frozen factor-axis order"),
    ],
)
def test_binding_plan_semantic_drift_fails_closed(
    mutation: str,
    message: str,
    contract_raw: bytes,
    t2_manifest_raw: bytes,
) -> None:
    plan = _binding_plan(contract_raw=contract_raw, t2_manifest_raw=t2_manifest_raw)
    if mutation == "budget":
        plan["method_bindings"][1]["expected_work_count"] += 1
    elif mutation == "clone_method":
        plan["method_bindings"][1]["method_id"] = plan["method_bindings"][0]["method_id"]
    elif mutation == "baseline_readiness":
        plan["binding_readiness"]["baseline_selection_chronology_declared"] = True
    elif mutation == "same_cross_host":
        target = plan["environment_bindings"][1]
        reference = plan["environment_bindings"][0]
        target["host_role_id"] = reference["host_role_id"]
        target["physical_instance_identity_sha256"] = reference["physical_instance_identity_sha256"]
    elif mutation == "runtime":
        plan["environment_bindings"][1]["runtime_equivalence_identity_sha256"] = _sha(
            "different-runtime"
        )
    elif mutation == "explicit_runtime":
        plan["environment_bindings"][1]["sumo_binary_raw_sha256"] = _sha("different-sumo-binary")
    elif mutation == "component_axis":
        target = plan["environment_bindings"][1]
        target["factor_axis_component_sha256_by_axis"]["physical_hardware"] = _sha(
            "different-hardware-axis"
        )
        target["factor_axis_identity_sha256"] = _factor_identity(
            target["factor_axis_component_sha256_by_axis"]
        )
    else:
        plan["preregistered_changed_factor_axes"] = [
            "sumo_traci_runtime",
            "physical_hardware",
        ]
    with pytest.raises(EightSlotCompanionV06Error, match=message):
        generate_eight_slot_companion_v06(
            t2_manifest_raw=t2_manifest_raw,
            binding_plan_raw=canonical_json_bytes(plan),
            generator_source_commit=SOURCE_COMMIT,
            external_authority_contract_raw=contract_raw,
        )


def test_even_complete_external_binding_plan_remains_non_authorizing(
    contract_raw: bytes,
    t2_manifest_raw: bytes,
) -> None:
    plan_raw = canonical_json_bytes(
        _binding_plan(contract_raw=contract_raw, t2_manifest_raw=t2_manifest_raw, ready=True)
    )
    raw = generate_eight_slot_companion_v06(
        t2_manifest_raw=t2_manifest_raw,
        binding_plan_raw=plan_raw,
        generator_source_commit=SOURCE_COMMIT,
        external_authority_contract_raw=contract_raw,
    )
    value = json.loads(raw)
    assert value["binding_prerequisites_declared_complete"] is True
    assert value["binding_evidence_raw_replay_established"] is False
    assert value["production_binding_complete"] is False
    assert value["authorizes_sumo_execution"] is False
    assert value["admission_policy"]["external_frozen_roster_established"] is False
    assert value["admission_policy"]["formal_admission"] is False
    assert value["admission_policy"]["scientific_inference_supported"] is False


def test_strict_binding_plan_rejects_duplicate_keys_floats_and_wrong_t2_bytes(
    contract_raw: bytes,
    t2_manifest_raw: bytes,
) -> None:
    plan = _binding_plan(contract_raw=contract_raw, t2_manifest_raw=t2_manifest_raw)
    duplicate = (
        b'{"schema_version":"T2-EIGHT-SLOT-BINDING-PLAN-v0.6.0","schema_version":"duplicate"}\n'
    )
    floating = canonical_json_bytes({**plan, "unexpected_float": 1.25})
    for raw, message in ((duplicate, "duplicate"), (floating, "JSON float")):
        with pytest.raises(EightSlotCompanionV06Error, match=message):
            generate_eight_slot_companion_v06(
                t2_manifest_raw=t2_manifest_raw,
                binding_plan_raw=raw,
                generator_source_commit=SOURCE_COMMIT,
                external_authority_contract_raw=contract_raw,
            )
    changed_t2 = t2_manifest_raw[:-2] + b" \n"
    with pytest.raises(EightSlotCompanionV06Error, match="contract-pinned"):
        generate_eight_slot_companion_v06(
            t2_manifest_raw=changed_t2,
            binding_plan_raw=canonical_json_bytes(plan),
            generator_source_commit=SOURCE_COMMIT,
            external_authority_contract_raw=contract_raw,
        )


@pytest.mark.parametrize("invalid", ["", "A" * 40, "0" * 39, "0" * 41, True, 1])
def test_generator_source_commit_is_exact(invalid: object) -> None:
    with pytest.raises(EightSlotCompanionV06Error, match="generator_source_commit"):
        module._source_commit(invalid)  # type: ignore[arg-type]


def _git(cwd: Path, *arguments: str) -> bytes:
    return subprocess.run(
        ["git", *arguments],
        cwd=cwd,
        check=True,
        capture_output=True,
    ).stdout


def test_local_source_binding_requires_clean_exact_head(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _git(tmp_path, "init", "--quiet")
    (tmp_path / "bound.py").write_bytes(b"VALUE = 1\n")
    (tmp_path / "contract.json").write_bytes(b"{}\n")
    _git(tmp_path, "add", "bound.py", "contract.json")
    _git(
        tmp_path,
        "-c",
        "user.name=Companion Test",
        "-c",
        "user.email=companion-test@example.invalid",
        "commit",
        "--quiet",
        "-m",
        "bind companion source",
    )
    commit = _git(tmp_path, "rev-parse", "HEAD").decode("ascii").strip()
    monkeypatch.setattr(module, "SOURCE_PATHS", ("bound.py",))
    monkeypatch.setattr(module, "EXTERNAL_AUTHORITY_CONTRACT_RELATIVE_PATH", "contract.json")
    assert verify_local_source_commit_binding_v06(commit, repository_root=tmp_path) == commit
    (tmp_path / "untracked.txt").write_bytes(b"dirty\n")
    with pytest.raises(EightSlotCompanionV06Error, match="worktree must be clean"):
        verify_local_source_commit_binding_v06(commit, repository_root=tmp_path)


def test_cli_requires_isolated_mode_before_reading_inputs(tmp_path: Path) -> None:
    output = tmp_path / "must-not-exist.json"
    completed = subprocess.run(
        [
            sys.executable,
            str(CLI_PATH),
            "--source-commit",
            SOURCE_COMMIT,
            "--t2-manifest",
            str(tmp_path / "absent-t2.json"),
            "--binding-plan",
            str(tmp_path / "absent-plan.json"),
            "--output",
            str(output),
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
    )
    assert completed.returncode != 0
    assert b"isolated mode" in completed.stderr
    assert not output.exists()


def test_source_has_no_sumo_traci_or_scientific_workload_call() -> None:
    source = (ROOT / "src/cascade_pinn/sumo/eight_slot_companion_v06.py").read_text(
        encoding="utf-8"
    )
    assert "import sumo" not in source.lower()
    assert "import traci" not in source.lower()
    assert "simulationStep(" not in source
    assert "PINN_TRAINING" not in source

from __future__ import annotations

import ast
import copy
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from scripts.remote import verify_common_linux_scientific_runtime_v01 as verifier

ROOT = Path(__file__).resolve().parents[2]
CONTRACT_PATH = ROOT / "configs/environments/common_linux_scientific_runtime_lock_v0.1.json"
SCRIPT_PATH = ROOT / "scripts/remote/verify_common_linux_scientific_runtime_v01.py"
DOC_PATH = ROOT / "docs/reproducibility/common_linux_scientific_runtime_v0.1.md"
SUPERSESSION_PATH = ROOT / verifier.SUPERSESSION_RELATIVE_PATH


def _contract() -> tuple[dict[str, Any], bytes]:
    raw = CONTRACT_PATH.read_bytes()
    value = verifier.validate_contract_bytes(raw, repo=ROOT)
    return dict(value), raw


def _set_path(value: dict[str, Any], path: str, replacement: Any) -> None:
    current: Any = value
    parts = path.split(".")
    for part in parts[:-1]:
        current = current[part]
    current[parts[-1]] = replacement


def _copy_bound_repo(tmp_path: Path) -> Path:
    for record in verifier.EXPECTED_SOURCE_LOCKS.values():
        source = ROOT / record["relative_path"]
        target = tmp_path / record["relative_path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    return tmp_path


def test_exact_contract_and_source_lock_bytes_pass_only_as_historical_draft() -> None:
    contract, raw = _contract()
    assert len(raw) == verifier.EXPECTED_CONTRACT_BYTE_COUNT
    assert verifier.sha256_bytes(raw) == verifier.EXPECTED_CONTRACT_SHA256
    assert contract["status"] == "DRAFT_NOT_PROVISIONED"
    assert contract["formal_eligible"] is False
    assert contract["research_execution_authorized"] is False
    assert contract["admission"]["decision"] == "HOLD"
    assert contract["admission"]["formal_eligible"] is False
    assert contract["admission"]["research_execution_authorized"] is False


def test_current_applicability_api_rejects_superseded_derived_runtime() -> None:
    with pytest.raises(verifier.CommonRuntimeSupersededError) as captured:
        verifier.validate_contract_file(repo=ROOT)
    assert list(captured.value.reason_codes) == verifier.SUPERSESSION_REASON_CODES


def test_supersession_evidence_binds_history_current_project_and_successor() -> None:
    record = verifier.validate_supersession_evidence(repo=ROOT, current=True)
    assert verifier.sha256_bytes(SUPERSESSION_PATH.read_bytes()) == (
        verifier.EXPECTED_SUPERSESSION_SHA256
    )
    assert record["derived_historical_locks"] == [
        {
            "byte_count": verifier.EXPECTED_CONTRACT_BYTE_COUNT,
            "raw_sha256": verifier.EXPECTED_CONTRACT_SHA256,
            "relative_path": verifier.CONTRACT_RELATIVE_PATH.as_posix(),
        }
    ]
    assert record["supersession_effect"]["current_project_applicable"] is False
    transition = record["current_project_transition"]
    assert transition["current_pyproject_size_bytes"] == (
        verifier.EXPECTED_CURRENT_PYPROJECT_BYTE_COUNT
    )
    assert transition["current_pyproject_raw_sha256"] == (
        verifier.EXPECTED_CURRENT_PYPROJECT_SHA256
    )
    assert transition["prior_current_pyproject_size_bytes"] == (
        verifier.EXPECTED_PRIOR_CURRENT_PYPROJECT_BYTE_COUNT
    )
    assert transition["prior_current_pyproject_raw_sha256"] == (
        verifier.EXPECTED_PRIOR_CURRENT_PYPROJECT_SHA256
    )
    assert record["prior_supersession_record"]["raw_sha256"] == (
        verifier.EXPECTED_PRIOR_SUPERSESSION_SHA256
    )
    successor = record["successor_candidate"]
    assert successor["byte_count"] == verifier.EXPECTED_SUCCESSOR_BYTE_COUNT
    assert successor["raw_sha256"] == verifier.EXPECTED_SUCCESSOR_SHA256
    assert successor["schema_version"] == verifier.EXPECTED_SUCCESSOR_SCHEMA_VERSION
    assert successor["distribution_count"] == verifier.EXPECTED_SUCCESSOR_DISTRIBUTION_COUNT
    assert successor["artifact_count"] == verifier.EXPECTED_SUCCESSOR_ARTIFACT_COUNT
    assert successor["formal_eligible"] is False
    assert successor["research_execution_authorized"] is False


def test_three_source_locks_are_bound_by_path_size_and_exact_raw_sha() -> None:
    contract, _ = _contract()
    assert set(contract["source_lock_bindings"]) == {"cpython", "pinn", "sumo"}
    for role, expected in verifier.EXPECTED_SOURCE_LOCKS.items():
        record = contract["source_lock_bindings"][role]
        path = ROOT / record["relative_path"]
        raw = path.read_bytes()
        assert record["relative_path"] == expected["relative_path"]
        assert record["byte_count"] == expected["byte_count"] == len(raw)
        assert record["raw_sha256"] == expected["raw_sha256"]
        assert verifier.sha256_bytes(raw) == expected["raw_sha256"]


def test_official_pypi_threadpoolctl_wheel_identity_is_exact() -> None:
    contract, _ = _contract()
    wheel = contract["wheel_artifact_additions"]["threadpoolctl"]
    assert wheel == {
        "role": "runtime_audit_dependency_included_in_installed_closure",
        "project": "threadpoolctl",
        "version": "3.6.0",
        "filename": "threadpoolctl-3.6.0-py3-none-any.whl",
        "size_bytes": 18638,
        "sha256": "43a0b8fd5a2928500110039e43a5eed8480b918967083ea48dc3ab9f13c4a7fb",
        "core_metadata_sha256": (
            "a45df8d07ea1883d772183a501d7d526076aa70dfcfddb276a2cbdc04def5341"
        ),
        "packagetype": "bdist_wheel",
        "requires_python": ">=3.9",
        "yanked": False,
        "license": "BSD-3-Clause",
        "official_metadata_url": "https://pypi.org/pypi/threadpoolctl/3.6.0/json",
        "metadata_verified_date": "2026-08-29",
    }


def test_official_pypi_linux_sumo_wheel_identity_is_exact() -> None:
    contract, _ = _contract()
    wheel = contract["wheel_artifact_additions"]["eclipse_sumo"]
    assert wheel["filename"] == (
        "eclipse_sumo-1.25.0-py2.py3-none-manylinux_2_17_x86_64.manylinux2014_x86_64.whl"
    )
    assert wheel["size_bytes"] == 105816894
    assert wheel["sha256"] == ("57bee7cd36f9859e20e2143ca67163f7aa4e8fd36f73b078af8a3b443d4845b3")
    assert wheel["core_metadata_sha256"] == (
        "3f40f104b61cf6fadb7361728cad5a294c0e56716aa15a22867524d25248f051"
    )
    assert wheel["packagetype"] == "bdist_wheel"
    assert wheel["yanked"] is False


def test_audit_wheel_is_added_without_rewriting_old_pinn_lock() -> None:
    contract, _ = _contract()
    policy = contract["scientific_environment_policy"]
    assert policy["inherited_pinn_wheel_count"] == 34
    assert policy["added_runtime_audit_wheel_count"] == 1
    assert policy["exact_venv_distribution_count"] == 35
    assert policy["sumo_counted_in_venv_distribution_count"] is False
    old = json.loads((ROOT / verifier.EXPECTED_SOURCE_LOCKS["pinn"]["relative_path"]).read_text())
    assert len(old["wheel_closure"]["wheel_records"]) == 34
    assert "threadpoolctl" not in {
        record["name"] for record in old["wheel_closure"]["wheel_records"]
    }


def test_pythonpath_order_and_clean_process_environment_are_exact() -> None:
    contract, _ = _contract()
    policy = contract["path_environment_policy"]
    assert policy["pythonpath_exact_logical_components"] == [
        "SUMO_TOOLS_ROOT",
        "DEPLOYED_REPOSITORY_SRC_ROOT",
    ]
    assert policy["pythonpath_exact_logical_rendering"] == (
        "SUMO_TOOLS_ROOT:DEPLOYED_REPOSITORY_SRC_ROOT"
    )
    assert policy["pythonpath_separator"] == ":"
    assert policy["sumo_tools_must_be_first"] is True
    static = policy["exact_static_environment"]
    assert static["PATH"] == "/usr/bin:/bin"
    assert static["LD_LIBRARY_PATH"] == ""
    assert static["LD_PRELOAD"] == ""
    assert static["PYTHONNOUSERSITE"] == "1"
    assert static["PYTHONSAFEPATH"] == "1"


def test_full_record_tree_elf_and_loaded_mapping_closure_is_mandatory() -> None:
    contract, _ = _contract()
    closure = contract["installed_closure_contract"]
    assert closure["wheel_record_replay"]["all_dist_info_record_entries_replayed"]
    trees = closure["complete_installed_trees"]
    assert trees["cpython_full_tree_required"]
    assert trees["venv_full_tree_required"]
    assert trees["sumo_full_tree_required"]
    assert trees["python_cache_files_forbidden"]
    elf = closure["static_elf_closure"]
    assert elf["recursive_resolution_required"]
    assert elf["pt_interp_dt_needed_resolved_realpath_size_and_file_sha256_required"]
    loaded = closure["dynamic_loaded_mapping_closure"]
    assert loaded["same_process_proc_self_maps_required"]
    assert loaded["pre_and_post_mapping_sets_required"]
    assert "cuda_driver" in loaded["required_categories"]
    assert "cublas" in loaded["required_categories"]


def test_gpu2_is_only_initial_role_and_gpu1_fails_glibc_floor() -> None:
    contract, _ = _contract()
    target = contract["target_platform"]
    diagnostic = contract["host_compatibility_diagnostic"]
    assert target["minimum_glibc"] == "2.28"
    assert diagnostic["gpu2"]["glibc_version"] == "2.39"
    assert diagnostic["gpu2"]["meets_selected_lock_glibc_floor"] is True
    assert diagnostic["gpu1"]["glibc_version"] == "2.25"
    assert diagnostic["gpu1"]["meets_selected_lock_glibc_floor"] is False
    assert diagnostic["selected_artifact_two_role_deployment_claim_allowed"] is False
    probe = contract["zero_traffic_zero_training_probe"]
    assert probe["role_evaluation_order"] == ["GPU2", "GPU1"]
    assert probe["initial_provisioning_roles_under_this_lock"] == ["GPU2"]
    assert probe["gpu1_provisioning_under_this_lock_allowed"] is False
    assert probe["gpu1_hold_reason"] == "HOST_GLIBC_2_25_BELOW_PROJECT_REQUIRED_2_28"


def test_portable_manylinux_successor_is_discovery_only() -> None:
    contract, _ = _contract()
    successor = contract["future_portable_successor_diagnostic"]
    assert successor["target_platform"] == "x86_64-manylinux_2_17"
    assert successor["resolver_result_distribution_count"] == 34
    assert successor["candidate_projection"]["pandas"] == "2.2.3"
    assert successor["candidate_projection"]["torch"] == "2.6.0+cu118"
    assert successor["candidate_projection"]["threadpoolctl"] == "3.6.0"
    assert successor["all_exact_wheel_filenames_sizes_and_sha256_frozen"] is False
    assert successor["selected_cross_host_runtime_claim_allowed"] is False
    assert successor["promotion_inside_v0_1_allowed"] is False


def test_probe_allows_no_traffic_step_connection_or_training() -> None:
    contract, _ = _contract()
    probe = contract["zero_traffic_zero_training_probe"]
    allowed = set(probe["allowed_operations"])
    forbidden = set(probe["forbidden_operations"])
    assert "TORCH_NO_GRAD_FIXED_SMALL_GEMM" in allowed
    assert "NETCONVERT_FROZEN_TOY_XML_LOCAL_SCHEMA_COMPILE" in allowed
    assert "SIMULATION_STEP" in forbidden
    assert "TRACI_CONNECTION_OPEN" in forbidden
    assert "SUMO_TRAFFIC_PROCESS_START" in forbidden
    assert "AUTOGRAD_OR_BACKWARD" in forbidden
    assert "OPTIMIZER_STEP" in forbidden
    assert "PINN_TRAINING" in forbidden
    assert probe["status"] == "NOT_RUN"
    assert probe["gpu2_probe_receipt_sha256"] is None
    assert probe["gpu1_probe_receipt_sha256"] is None


def test_common_userspace_never_implies_seven_axis_equivalence_or_pooling() -> None:
    contract, _ = _contract()
    boundary = contract["equivalence_and_claim_boundary"]
    assert boundary["common_userspace_implies_seven_axis_runtime_equivalence"] is False
    assert boundary["seven_axis_runtime_equivalence_requires_separate_observed_equality"]
    assert boundary["historically_observed_driver_versions_differ"]
    assert boundary["historically_observed_cpu_microcode_versions_differ"]
    assert boundary["pool_as_interchangeable_replicates_allowed"] is False
    assert boundary["cross_host_use_before_seven_axis_equality"] == (
        "PREDECLARED_MULTI_AXIS_ROBUSTNESS_ONLY"
    )


def test_canary_requires_separate_authority_and_is_not_run() -> None:
    contract, _ = _contract()
    canary = contract["future_canary_boundary"]
    assert canary["canary_execution_authorized_by_this_lock"] is False
    assert canary["separate_canary_only_authority_required"]
    assert canary["same_host_fresh_process_repeats_per_role"] == 2
    assert canary["same_host_prediction_and_checkpoint_bitwise_equality_required"]


def test_admission_contains_gpu1_and_portable_successor_blockers() -> None:
    contract, _ = _contract()
    blockers = contract["admission"]["blockers"]
    assert blockers == verifier.EXPECTED_BLOCKERS
    assert "GPU1_GLIBC_2_25_BELOW_PROJECT_REQUIRED_2_28" in blockers
    assert "GPU1_PROBE_FORBIDDEN_UNDER_SELECTED_GLIBC_2_28_LOCK" in blockers
    assert "PORTABLE_CROSS_HOST_SUCCESSOR_EXACT_WHEEL_ARTIFACT_SET_NOT_FROZEN" in blockers


@pytest.mark.parametrize(
    ("path", "replacement"),
    [
        ("status", "FINAL"),
        ("formal_eligible", True),
        ("research_execution_authorized", True),
        ("admission.decision", "PASS"),
        ("admission.formal_eligible", True),
        ("admission.research_execution_authorized", True),
        ("scope.supersedes_or_rewrites_source_locks", True),
        ("source_lock_bindings.cpython.byte_count", 17241),
        ("source_lock_bindings.pinn.raw_sha256", "0" * 64),
        ("source_lock_bindings.sumo.relative_path", "another.json"),
        ("wheel_artifact_additions.threadpoolctl.size_bytes", 18639),
        ("wheel_artifact_additions.threadpoolctl.sha256", "0" * 64),
        ("wheel_artifact_additions.eclipse_sumo.size_bytes", 105816893),
        ("wheel_artifact_additions.eclipse_sumo.sha256", "0" * 64),
        ("scientific_environment_policy.exact_venv_distribution_count", 34),
        (
            "path_environment_policy.pythonpath_exact_logical_components",
            ["DEPLOYED_REPOSITORY_SRC_ROOT", "SUMO_TOOLS_ROOT"],
        ),
        ("installed_closure_contract.complete_installed_trees.sumo_full_tree_required", False),
        (
            "installed_closure_contract.wheel_record_replay.all_dist_info_record_entries_replayed",
            False,
        ),
        (
            "installed_closure_contract.dynamic_loaded_mapping_closure.pre_and_post_mapping_sets_required",
            False,
        ),
        ("gpu_launch_and_numeric_policy.ordinal_visibility_token_allowed", True),
        ("zero_traffic_zero_training_probe.gpu1_provisioning_under_this_lock_allowed", True),
        ("zero_traffic_zero_training_probe.status", "PASS"),
        ("equivalence_and_claim_boundary.pool_as_interchangeable_replicates_allowed", True),
        (
            "equivalence_and_claim_boundary.common_userspace_implies_seven_axis_runtime_equivalence",
            True,
        ),
        ("future_canary_boundary.canary_execution_authorized_by_this_lock", True),
        (
            "future_portable_successor_diagnostic.selected_cross_host_runtime_claim_allowed",
            True,
        ),
    ],
)
def test_direct_object_mutation_fails_closed(path: str, replacement: Any) -> None:
    contract, _ = _contract()
    changed = copy.deepcopy(contract)
    _set_path(changed, path, replacement)
    with pytest.raises(verifier.CommonRuntimeLockError):
        verifier.validate_contract_object(changed)


def test_top_level_extra_key_fails_closed() -> None:
    contract, _ = _contract()
    contract["authorization_override"] = True
    with pytest.raises(verifier.CommonRuntimeLockError):
        verifier.validate_contract_object(contract)


def test_raw_contract_tampering_fails_before_semantic_reinterpretation() -> None:
    _, raw = _contract()
    changed = raw.replace(b"DRAFT_NOT_PROVISIONED", b"FINAL________________", 1)
    assert len(changed) == len(raw)
    with pytest.raises(verifier.CommonRuntimeLockError, match="raw SHA-256"):
        verifier.validate_contract_bytes(changed, repo=ROOT)


def test_wrong_raw_length_fails_closed() -> None:
    _, raw = _contract()
    with pytest.raises(verifier.CommonRuntimeLockError, match="byte count"):
        verifier.validate_contract_bytes(raw + b"\n", repo=ROOT)


def test_missing_bound_source_lock_fails_closed(tmp_path: Path) -> None:
    _, raw = _contract()
    fake_repo = _copy_bound_repo(tmp_path)
    (fake_repo / verifier.EXPECTED_SOURCE_LOCKS["pinn"]["relative_path"]).unlink()
    with pytest.raises(verifier.CommonRuntimeLockError, match="unavailable"):
        verifier.validate_contract_bytes(raw, repo=fake_repo)


def test_changed_bound_source_lock_fails_closed(tmp_path: Path) -> None:
    _, raw = _contract()
    fake_repo = _copy_bound_repo(tmp_path)
    path = fake_repo / verifier.EXPECTED_SOURCE_LOCKS["pinn"]["relative_path"]
    changed = path.read_bytes().replace(b'"record_count": 34', b'"record_count": 35', 1)
    path.write_bytes(changed)
    with pytest.raises(verifier.CommonRuntimeLockError):
        verifier.validate_contract_bytes(raw, repo=fake_repo)


def test_contract_with_float_is_not_a_valid_semantic_object() -> None:
    contract, _ = _contract()
    contract["target_platform"]["pandas_major_version_max_exclusive"] = 3.0
    with pytest.raises(verifier.CommonRuntimeLockError, match="floating-point"):
        verifier.validate_contract_object(contract)


def test_validator_uses_only_standard_library_and_has_no_execution_imports() -> None:
    tree = ast.parse(SCRIPT_PATH.read_text(encoding="utf-8"))
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".")[0])
    assert roots <= {
        "__future__",
        "argparse",
        "collections",
        "hashlib",
        "json",
        "os",
        "pathlib",
        "stat",
        "sys",
        "typing",
        "unicodedata",
    }
    source = SCRIPT_PATH.read_text(encoding="utf-8")
    for forbidden in ("import torch", "import traci", "import sumolib", "import socket"):
        assert forbidden not in source


def test_cli_rejects_superseded_common_runtime_for_current_project_by_default() -> None:
    result = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--repo", str(ROOT)],
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 3, result.stderr
    assert result.stderr == ""
    report = json.loads(result.stdout)
    assert report == {
        "contract_raw_sha256": verifier.EXPECTED_CONTRACT_SHA256,
        "current_project_applicable": False,
        "formal_eligible": False,
        "historical_bytes_remain_verifiable": True,
        "reason_codes": verifier.SUPERSESSION_REASON_CODES,
        "research_execution_authorized": False,
        "status": "SUPERSEDED_HISTORICAL_COMMON_RUNTIME",
        "successor_candidate_formally_admitted": False,
        "supersession_sha256": verifier.EXPECTED_SUPERSESSION_SHA256,
        "validation": "REJECT_CURRENT_SUPERSEDED",
    }


def test_cli_explicit_historical_bytes_only_mode_passes_without_current_claim() -> None:
    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT_PATH),
            "--repo",
            str(ROOT),
            "--historical-bytes-only",
        ],
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    assert json.loads(result.stdout) == {
        "contract_raw_sha256": verifier.EXPECTED_CONTRACT_SHA256,
        "current_project_applicable": False,
        "formal_eligible": False,
        "gpu1_compatible_with_selected_glibc_floor": False,
        "historical_bytes_only": True,
        "initial_diagnostic_role": "GPU2",
        "probe_status": "NOT_RUN",
        "research_execution_authorized": False,
        "source_lock_raw_bytes_verified": True,
        "status": "HISTORICAL_BYTES_VERIFIED_SUPERSEDED",
        "supersession_sha256": verifier.EXPECTED_SUPERSESSION_SHA256,
        "validation": "PASS_HISTORICAL_BYTES_ONLY",
    }


def test_new_artifacts_contain_no_endpoint_or_credential_assignment() -> None:
    forbidden = (
        "ssh" + " -p",
        "pass" + "word=",
        "pass" + "wd=",
        "identity" + "file=",
    )
    for path in (CONTRACT_PATH, SUPERSESSION_PATH, SCRIPT_PATH, Path(__file__)):
        text = path.read_text(encoding="utf-8").lower()
        assert all(item not in text for item in forbidden)
    if DOC_PATH.exists():
        text = DOC_PATH.read_text(encoding="utf-8").lower()
        assert all(item not in text for item in forbidden)

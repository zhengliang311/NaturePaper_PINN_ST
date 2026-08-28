from __future__ import annotations

import ast
import copy
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from scripts.remote import verify_cpython_31115_artifact_lock_v01 as verifier

ROOT = Path(__file__).resolve().parents[2]
LOCK_PATH = ROOT / "configs/environments/cpython_31115_linux_artifact_lock_v0.1.json"
SCRIPT_PATH = ROOT / "scripts/remote/verify_cpython_31115_artifact_lock_v01.py"
DOC_PATH = ROOT / "docs/reproducibility/cpython_31115_linux_artifact_provisioning_v0.1.md"


def _lock() -> tuple[dict[str, Any], bytes]:
    raw = LOCK_PATH.read_bytes()
    value = verifier.validate_lock_bytes(raw)
    return dict(value), raw


def _set_path(value: dict[str, Any], path: str, replacement: Any) -> None:
    target: dict[str, Any] = value
    parts = path.split(".")
    for part in parts[:-1]:
        target = target[part]
    target[parts[-1]] = replacement


def _urls(value: Any) -> set[str]:
    found: set[str] = set()
    if isinstance(value, dict):
        for item in value.values():
            found.update(_urls(item))
    elif isinstance(value, list):
        for item in value:
            found.update(_urls(item))
    elif isinstance(value, str) and value.startswith("https://"):
        found.add(value)
    return found


def test_exact_lock_bytes_pass_only_as_draft_hold() -> None:
    lock, raw = _lock()
    assert hashlib.sha256(raw).hexdigest() == verifier.EXPECTED_LOCK_SHA256
    assert lock["status"] == "DRAFT_NOT_PROVISIONED"
    assert lock["formal_eligible"] is False
    assert lock["research_execution_authorized"] is False
    assert lock["admission"]["decision"] == "HOLD"
    assert lock["admission"]["formal_eligible"] is False
    assert lock["scope"]["remote_access_or_installation_performed"] is False


def test_selected_candidate_is_exact_uv_0127_registry_mapping() -> None:
    lock, _ = _lock()
    candidate = lock["selected_candidate"]
    metadata = lock["locked_provisioner"]["download_metadata"]
    assert candidate["filename"] == verifier.EXPECTED_ARTIFACT_FILENAME
    assert candidate["url"] == verifier.EXPECTED_ARTIFACT_URL
    assert candidate["size_bytes"] == verifier.EXPECTED_ARTIFACT_SIZE
    assert candidate["sha256"] == verifier.EXPECTED_ARTIFACT_SHA256
    assert candidate["release_tag"] == metadata["mapping_release_tag"] == "20260807"
    assert candidate["url"] == metadata["mapping_artifact_url"]
    assert candidate["sha256"] == metadata["mapping_artifact_sha256"]
    assert metadata["registry_key"] == "cpython-3.11.15-linux-x86_64-gnu"
    assert candidate["selection_basis"].startswith("EXACT_ARTIFACT_SELECTED_BY_UV_0_12_7")


def test_artifact_hash_has_three_agreeing_evidence_channels() -> None:
    lock, _ = _lock()
    evidence = lock["candidate_hash_cross_validation"]
    assert evidence["all_available_hashes_agree"] is True
    assert evidence["all_available_sizes_agree"] is True
    assert evidence["cross_validation_is_not_a_signature_or_reproducible_build_attestation"]
    assert {item["channel"] for item in evidence["channels"]} == {
        "UV_0_12_7_FROZEN_DOWNLOAD_METADATA",
        "GITHUB_RELEASE_ASSET_API_DIGEST_AND_SIZE",
        "INDEPENDENT_FRESH_DOWNLOAD_HASH_AND_SIZE_ON_VERIFICATION_HOST",
    }
    assert {item["sha256"] for item in evidence["channels"]} == {verifier.EXPECTED_ARTIFACT_SHA256}
    available_sizes = {
        item["size_bytes"] for item in evidence["channels"] if item["size_bytes"] is not None
    }
    assert available_sizes == {verifier.EXPECTED_ARTIFACT_SIZE}


def test_upstream_source_only_and_third_party_binary_boundary_is_explicit() -> None:
    lock, _ = _lock()
    upstream = lock["python_upstream_boundary"]
    builder = lock["third_party_builder_boundary"]
    assert upstream["official_binary_installer_for_3_11_15"] is False
    assert upstream["official_distribution_for_3_11_15"] == "SOURCE_ONLY"
    assert upstream["last_3_11_release_with_official_binary_installers"] == "3.11.9"
    assert upstream["official_source_xz"]["sha256"] == (
        "272179ddd9a2e41a0fc8e42e33dfbdca0b3711aa5abf372d3f2d51543d09b625"
    )
    assert upstream["third_party_binary_required_for_selected_plan"] is True
    assert upstream["official_source_sigstore_and_gpg_links_advertised"] is True
    assert upstream["official_source_signature_or_attestation_verified_by_this_draft"] is False
    assert upstream["official_source_signature_not_used_as_selected_binary_authenticity"] is True
    assert builder["publisher"] == "Astral"
    assert builder["trust_classification"].startswith("TRUSTED_THIRD_PARTY_PREBUILT")
    assert builder["build_reproduced_from_source_by_this_draft"] is False
    assert builder["transitive_build_inputs_independently_reproduced_by_this_draft"] is False
    assert builder["publisher_signature_verified"] is False
    assert builder["release_asset_attestation_availability_status"] == "UNKNOWN_NOT_VERIFIED"
    assert builder["release_asset_attestation_verified_by_this_draft"] is False
    assert builder["artifact_sha256_is_identity_not_authenticity_proof"] is True


def test_build_tag_and_embedded_member_evidence_are_bound() -> None:
    lock, _ = _lock()
    candidate = lock["selected_candidate"]
    optimization = candidate["optimization_evidence"]
    members = candidate["embedded_member_evidence"]
    assert candidate["target_triple"] == "x86_64-unknown-linux-gnu"
    assert candidate["archive_flavor"] == "install_only_stripped"
    assert candidate["optimization_build"] == "pgo+lto"
    assert optimization["member_sha256"] == verifier.EXPECTED_SYSCONFIG_SHA256
    assert optimization["observed_enable_optimizations"] is True
    assert optimization["observed_with_lto"] is True
    assert members["python_executable"]["member_sha256"] == (verifier.EXPECTED_PYTHON_MEMBER_SHA256)
    assert members["shared_libpython"]["member_sha256"] == (
        verifier.EXPECTED_LIBPYTHON_MEMBER_SHA256
    )
    assert members["bundled_pip_version"] == "26.2.1"
    assert members["bundled_setuptools_version"] == "82.0.1"


def test_glibc_claim_is_conservative_and_host_evidence_is_unobserved() -> None:
    lock, _ = _lock()
    candidate = lock["selected_candidate"]
    boundary = lock["platform_compatibility_boundary"]
    assert candidate["published_minimum_glibc"] == "2.17"
    assert boundary["candidate_runtime_published_minimum_glibc"] == "2.17"
    assert boundary["project_required_minimum_glibc"] == "2.28"
    assert boundary["actual_gpu1_glibc_version"] is None
    assert boundary["actual_gpu2_glibc_version"] is None
    assert boundary["actual_candidate_elf_required_glibc_symbol_set_sha256"] is None
    assert boundary["actual_dynamic_loader_and_needed_library_closure_verified"] is False
    assert boundary["published_minimum_does_not_replace_host_elf_verification"] is True


def test_locked_provisioner_and_base_environment_are_isolated() -> None:
    lock, _ = _lock()
    provisioner = lock["locked_provisioner"]
    isolation = lock["scientific_environment_isolation"]
    assert provisioner["version"] == "0.12.7"
    assert provisioner["archive"]["sha256"] == verifier.EXPECTED_UV_ARCHIVE_SHA256
    assert provisioner["uv_binary"]["sha256"] == verifier.EXPECTED_UV_BINARY_SHA256
    assert provisioner["download_metadata"]["sha256"] == verifier.EXPECTED_UV_METADATA_SHA256
    assert provisioner["github_artifact_attestations_advertised_by_release"] is True
    assert provisioner["uv_artifact_attestation_verified_by_this_draft"] is False
    assert provisioner["network_resolution_or_unpinned_self_update_allowed"] is False
    assert isolation["formal_scientific_environment_must_be_a_separate_virtual_environment"]
    assert isolation["include_system_site_packages_must_be_false"] is True
    assert isolation["python_user_site_must_be_disabled"] is True
    assert isolation["base_site_packages_must_not_satisfy_scientific_dependency_lock"] is True


def test_license_inventory_is_bound_but_is_not_redistribution_approval() -> None:
    lock, _ = _lock()
    licensing = lock["license_and_redistribution_boundary"]
    source = licensing["python_build_standalone_source_tag_archive"]
    assert licensing["legal_review_completed"] is False
    assert licensing["redistribution_authorized_by_this_draft"] is False
    assert licensing["python_build_standalone_tooling_license"] == "MPL-2.0"
    assert licensing["uv_license_expression"] == "Apache-2.0 OR MIT"
    assert source["sha256"] == ("7381b66fd6674fb1f2d2fe6b8240a474f1d9b4ac1135c458943657c9cc2318ae")
    assert source["root_license_file_count"] == 20
    assert source["root_license_total_size_bytes"] == 143_993
    assert source["root_license_manifest_sha256"] == (
        "b96bd8a5fe152d9a06602aad6bd164809ae5d4d4f34b98b474514a4e34ab9533"
    )
    assert licensing["python_json_build_metadata_present_in_install_only_archive"] is False
    assert licensing["full_upstream_license_notice_bundle_must_be_retained_separately"]
    assert licensing["license_inventory_is_evidence_not_legal_advice_or_approval"]


def test_future_receipts_bind_tree_elf_provisioner_and_cross_host_same_bytes() -> None:
    lock, _ = _lock()
    receipt = lock["future_linux_receipt_contract"]
    assert receipt["collection_not_performed"] is True
    assert receipt["gpu1_receipt"] is None
    assert receipt["gpu2_receipt"] is None
    assert receipt["cross_host_pair_receipt_sha256"] is None
    required = set(receipt["required_receipt_fields"])
    assert {
        "candidate_archive_sha256",
        "uv_executable_sha256",
        "uv_artifact_attestation_receipt_sha256",
        "candidate_artifact_attestation_availability_status",
        "candidate_artifact_attestation_receipt_sha256",
        "unpacked_tree_sha256",
        "symlink_manifest_sha256",
        "executable_mode_manifest_sha256",
        "python_executable_sha256",
        "elf_dependency_closure_sha256",
        "elf_required_glibc_symbol_set_sha256",
        "host_dynamic_loader_sha256",
        "license_notice_bundle_manifest_sha256",
    }.issubset(required)
    equality = set(receipt["same_byte_equality_fields"])
    assert {
        "candidate_archive_sha256",
        "uv_executable_sha256",
        "unpacked_tree_sha256",
        "symlink_manifest_sha256",
        "executable_mode_manifest_sha256",
        "python_executable_sha256",
        "elf_needed_and_resolved_library_manifest_sha256",
        "elf_dependency_closure_sha256",
        "host_glibc_library_sha256",
        "host_dynamic_loader_sha256",
        "collector_source_sha256",
    }.issubset(equality)
    assert receipt["mismatch_action"].startswith("NOT_IDENTICAL_ENVIRONMENT")
    blockers = set(lock["admission"]["blockers"])
    assert "UV_GITHUB_ARTIFACT_ATTESTATION_NOT_VERIFIED" in blockers
    assert "PYTHON_BUILD_STANDALONE_ASSET_ATTESTATION_STATUS_UNKNOWN_NOT_VERIFIED" in blockers


@pytest.mark.parametrize(
    ("path", "replacement"),
    [
        ("status", "FINAL"),
        ("formal_eligible", True),
        ("research_execution_authorized", True),
        ("scope.remote_access_or_installation_performed", True),
        ("selected_candidate.sha256", "a" * 64),
        ("selected_candidate.release_tag", "LATEST"),
        ("selected_candidate.optimization_build", "noopt"),
        ("locked_provisioner.version", "latest"),
        ("platform_compatibility_boundary.actual_gpu1_glibc_version", "2.39"),
        ("license_and_redistribution_boundary.legal_review_completed", True),
        ("future_linux_receipt_contract.gpu1_receipt", {}),
        ("admission.decision", "PASS"),
        ("admission.in_place_promotion_or_receipt_backfill_allowed", True),
    ],
)
def test_direct_object_api_rejects_in_place_promotion_or_backfill(
    path: str, replacement: Any
) -> None:
    lock, _ = _lock()
    candidate = copy.deepcopy(lock)
    _set_path(candidate, path, replacement)
    with pytest.raises(verifier.CpythonArtifactLockError):
        verifier.validate_lock_object(candidate)


def test_raw_byte_tampering_fails_closed_before_semantic_reinterpretation() -> None:
    _, raw = _lock()
    changed = raw.replace(verifier.EXPECTED_ARTIFACT_SHA256.encode(), b"a" * 64, 1)
    with pytest.raises(verifier.CpythonArtifactLockError, match="raw-byte SHA-256"):
        verifier.validate_lock_bytes(changed)
    with pytest.raises(verifier.CpythonArtifactLockError, match="end with one LF"):
        verifier.validate_lock_bytes(raw.rstrip(b"\n"))
    with pytest.raises(verifier.CpythonArtifactLockError, match="BOM"):
        verifier.validate_lock_bytes(b"\xef\xbb\xbf" + raw)


@pytest.mark.parametrize(
    "path",
    [
        "future_linux_receipt_contract.required_receipt_fields",
        "future_linux_receipt_contract.same_byte_equality_fields",
        "admission.blockers",
    ],
)
def test_list_contracts_reject_type_confusion(path: str) -> None:
    lock, _ = _lock()
    candidate = copy.deepcopy(lock)
    _set_path(candidate, path, None)
    with pytest.raises(verifier.CpythonArtifactLockError, match="must be a list"):
        verifier.validate_lock_object(candidate)


def test_nonfinite_number_cannot_enter_canonical_object() -> None:
    lock, _ = _lock()
    candidate = copy.deepcopy(lock)
    candidate["scope"]["untrusted_extra"] = float("nan")
    with pytest.raises(verifier.CpythonArtifactLockError, match="canonical-JSON serializable"):
        verifier.validate_lock_object(candidate)


def test_only_exact_public_https_source_urls_are_accepted() -> None:
    lock, _ = _lock()
    assert _urls(lock) == set(verifier.EXPECTED_PUBLIC_URLS)
    candidate = copy.deepcopy(lock)
    candidate["python_upstream_boundary"]["release_page_url"] = "https://example.org/"
    with pytest.raises(verifier.CpythonArtifactLockError, match="URL allowlist"):
        verifier.validate_lock_object(candidate)
    candidate = copy.deepcopy(lock)
    candidate["python_upstream_boundary"]["release_page_url"] = "http://example.org/"
    with pytest.raises(verifier.CpythonArtifactLockError, match="non-HTTPS"):
        verifier.validate_lock_object(candidate)


@pytest.mark.parametrize(
    "attack",
    [
        "8" + ".8" + ".8" + ".8",
        "analyst" + "@" + "example.org",
        "ssh" + " research-host",
        "ssh" + "://research-host",
    ],
)
def test_machine_address_and_remote_command_structures_are_rejected(attack: str) -> None:
    lock, _ = _lock()
    candidate = copy.deepcopy(lock)
    candidate["scope"]["purpose"] = attack
    with pytest.raises(verifier.CpythonArtifactLockError):
        verifier.validate_lock_object(candidate)


@pytest.mark.parametrize(
    "forbidden_key",
    [
        "username",
        "host",
        "port",
        "password",
        "token",
        "api_key",
        "private_key",
        "endpoint",
    ],
)
def test_credential_and_connection_fields_are_rejected(forbidden_key: str) -> None:
    lock, _ = _lock()
    candidate = copy.deepcopy(lock)
    candidate["scope"][forbidden_key] = "redacted"
    with pytest.raises(verifier.CpythonArtifactLockError, match="field is forbidden"):
        verifier.validate_lock_object(candidate)


def test_new_audit_artifacts_contain_no_machine_specific_address_or_local_path() -> None:
    ipv4 = re.compile(r"(?<![0-9])(?:[0-9]{1,3}\.){3}[0-9]{1,3}(?![0-9])")
    user_at_host = re.compile(r"[A-Za-z0-9._-]+@[A-Za-z0-9.-]+")
    windows_user_path = re.compile(r"[A-Za-z]:\\Users\\", flags=re.IGNORECASE)
    for path in (LOCK_PATH, DOC_PATH):
        source = path.read_text(encoding="utf-8")
        assert ipv4.search(source) is None
        assert user_at_host.search(source) is None
        assert windows_user_path.search(source) is None
        assert "ssh://" not in source.lower()
        assert "known_hosts" not in source.lower()
    for path in (SCRIPT_PATH, Path(__file__)):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        string_literals = [
            node.value
            for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        ]
        assert all(ipv4.search(value) is None for value in string_literals)
        assert all(user_at_host.search(value) is None for value in string_literals)
        assert all(windows_user_path.search(value) is None for value in string_literals)


def test_validator_is_standard_library_only_read_only_and_has_no_probe_imports() -> None:
    source = SCRIPT_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert imported.isdisjoint(
        {
            "numpy",
            "os",
            "requests",
            "shutil",
            "socket",
            "subprocess",
            "tarfile",
            "torch",
            "urllib",
        }
    )
    forbidden_calls = {
        "chmod",
        "mkdir",
        "open",
        "rename",
        "replace",
        "rmdir",
        "touch",
        "unlink",
        "write_bytes",
        "write_text",
    }
    called_attributes = {
        node.func.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }
    called_names = {
        node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    assert called_attributes.isdisjoint(forbidden_calls)
    assert called_names.isdisjoint(forbidden_calls)


def test_cli_reports_only_draft_pass_and_never_formal_eligibility() -> None:
    completed = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--repo", str(ROOT)],
        cwd=ROOT,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert completed.returncode == 0
    assert completed.stderr == ""
    assert json.loads(completed.stdout) == {
        "artifact_sha256": verifier.EXPECTED_ARTIFACT_SHA256,
        "decision": "HOLD",
        "formal_eligible": False,
        "lock_sha256": verifier.EXPECTED_LOCK_SHA256,
        "status": "DRAFT_NOT_PROVISIONED",
        "validation": "PASS_DRAFT_ONLY",
    }

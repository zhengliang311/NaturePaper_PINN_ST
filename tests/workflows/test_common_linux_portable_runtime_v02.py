from __future__ import annotations

import ast
import copy
import json
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

import pytest

from scripts.remote import stage_locked_artifact_bundle_v01 as stager
from scripts.remote import verify_common_linux_portable_runtime_v02 as verifier

ROOT = Path(__file__).resolve().parents[2]
CONTRACT_PATH = ROOT / "configs/environments/common_linux_portable_runtime_lock_v0.2.json"
SCRIPT_PATH = ROOT / "scripts/remote/verify_common_linux_portable_runtime_v02.py"
DOC_PATH = ROOT / "docs/reproducibility/common_linux_portable_runtime_v0.2.md"


def _raw_contract() -> tuple[dict[str, Any], bytes]:
    raw = CONTRACT_PATH.read_bytes()
    return json.loads(raw), raw


def _validated_contract() -> tuple[dict[str, Any], dict[str, Any], bytes]:
    contract, raw = _raw_contract()
    observed, manifest = verifier.validate_contract_bytes(raw)
    assert observed == contract
    return observed, manifest, raw


def _record(contract: dict[str, Any], name: str) -> dict[str, Any]:
    return next(
        record for record in contract["distribution_closure"]["records"] if record["name"] == name
    )


def _set_path(value: dict[str, Any], path: str, replacement: Any) -> None:
    current: Any = value
    parts = path.split(".")
    for part in parts[:-1]:
        current = current[part]
    current[parts[-1]] = replacement


def test_exact_contract_bytes_pass_only_as_a_nonresearch_draft() -> None:
    contract, manifest, raw = _validated_contract()
    assert len(raw) == verifier.EXPECTED_CONTRACT_BYTE_COUNT
    assert verifier.sha256_bytes(raw) == verifier.EXPECTED_CONTRACT_SHA256
    assert contract["status"] == "DRAFT_BYTES_FROZEN_NOT_STAGED"
    assert contract["formal_eligible"] is False
    assert contract["research_execution_authorized"] is False
    assert contract["admission"]["decision"] == "HOLD"
    diagnostic = contract["host_compatibility_diagnostic"]
    assert diagnostic["gpu1"]["historically_observed_glibc_version"] == "2.27"
    assert diagnostic["gpu2"]["historically_observed_glibc_version"] == "2.39"
    assert len(manifest["artifacts"]) == 42


def test_canonical_object_and_distribution_record_set_are_frozen() -> None:
    contract, _, _ = _validated_contract()
    assert verifier.sha256_bytes(verifier.canonical_json_bytes(contract)) == (
        verifier.EXPECTED_CANONICAL_OBJECT_SHA256
    )
    records = contract["distribution_closure"]["records"]
    assert verifier.sha256_bytes(verifier.canonical_json_bytes(records)) == (
        verifier.EXPECTED_DISTRIBUTION_RECORD_SET_SHA256
    )


def test_exact_39_distribution_name_version_closure() -> None:
    contract, _, _ = _validated_contract()
    records = contract["distribution_closure"]["records"]
    assert len(records) == 39
    assert {record["name"]: record["version"] for record in records} == (
        verifier.EXPECTED_DISTRIBUTIONS
    )
    assert [record["name"] for record in records] == sorted(verifier.EXPECTED_DISTRIBUTIONS)
    assert "typing-inspection" not in verifier.EXPECTED_DISTRIBUTIONS


def test_full_project_resolution_and_ruamel_runtime_import_closure_are_bound() -> None:
    contract, _, _ = _validated_contract()
    authority = contract["project_resolution_authority"]
    assert authority == verifier.EXPECTED_PROJECT_RESOLUTION_AUTHORITY
    assert len((ROOT / "pyproject.toml").read_bytes()) == authority["pyproject_raw_byte_count"]
    assert (
        verifier.sha256_bytes((ROOT / "pyproject.toml").read_bytes())
        == authority["pyproject_raw_sha256"]
    )
    import_source_raw = (ROOT / authority["runtime_import_source_relative_path"]).read_bytes()
    assert len(import_source_raw) == authority["runtime_import_source_raw_byte_count"]
    assert verifier.sha256_bytes(import_source_raw) == authority["runtime_import_source_raw_sha256"]
    cryptography_import_source_raw = (
        ROOT / authority["cryptography_runtime_import_source_relative_path"]
    ).read_bytes()
    assert len(cryptography_import_source_raw) == (
        authority["cryptography_runtime_import_source_raw_byte_count"]
    )
    assert verifier.sha256_bytes(cryptography_import_source_raw) == (
        authority["cryptography_runtime_import_source_raw_sha256"]
    )

    resolver = contract["distribution_closure"]["resolver_evidence"]
    assert resolver["resolver"] == "uv"
    assert resolver["resolver_version_exact"] == "0.12.7"
    assert resolver["frozen_root_requirements"] == verifier.EXPECTED_FROZEN_ROOT_REQUIREMENTS
    assert resolver["dependency_edges"] == verifier.EXPECTED_DEPENDENCY_EDGES
    assert resolver["resolved_distribution_count"] == 39
    assert resolver["resolution_status"] == (
        "PASS_FULL_39_NAME_VERSION_METADATA_RESOLUTION_NO_WHEEL_PAYLOAD_INSTALL"
    )
    assert resolver["resolver_execution_identity_status"] == (
        "VERSION_AND_TARGET_ONLY_LOCAL_RESOLUTION_BINARY_NOT_HASH_ATTESTED"
    )
    resolved_projection = [
        {"name": record["name"], "version": record["version"]}
        for record in contract["distribution_closure"]["records"]
    ]
    assert (
        verifier.sha256_bytes(verifier.canonical_json_bytes(resolved_projection))
        == (resolver["canonical_resolved_name_version_projection_sha256"])
    )
    assert _record(contract, "ruamel-yaml") == {
        "artifact_id": "artifact-036-dist-ruamel-yaml",
        "compatibility_class": "PURE_PYTHON_ANY",
        "filename": "ruamel_yaml-0.18.17-py3-none-any.whl",
        "name": "ruamel-yaml",
        "official_metadata_url": "https://pypi.org/pypi/ruamel.yaml/0.18.17/json",
        "packagetype": "bdist_wheel",
        "sha256": "9c8ba9eb3e793efdf924b60d521820869d5bf0cb9c6f1b82d82de8295e290b9d",
        "size_bytes": 121_594,
        "source_kind": "PYPI_WHEEL",
        "url": (
            "https://files.pythonhosted.org/packages/af/fe/"
            "b6045c782f1fd1ae317d2a6ca1884857ce5c20f59befe6ab25a8603c43a7/"
            "ruamel_yaml-0.18.17-py3-none-any.whl"
        ),
        "version": "0.18.17",
    }
    clib = _record(contract, "ruamel-yaml-clib")
    assert clib["artifact_id"] == "artifact-037-dist-ruamel-yaml-clib"
    assert clib["version"] == "0.2.15"
    assert clib["size_bytes"] == 777_630
    assert clib["sha256"] == ("617d35dc765715fa86f8c3ccdae1e4229055832c452d4ec20856136acc75053f")
    assert clib["filename"] == (
        "ruamel_yaml_clib-0.2.15-cp311-cp311-manylinux2014_x86_64."
        "manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl"
    )
    assert verifier.validate_wheel_compatibility(clib["filename"], clib["sha256"]) == (
        "CP311_ALLOWED_PLATFORM_TAG_INTERSECTION"
    )

    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert "cryptography>=46.0,<47" in project["project"]["dependencies"]
    assert "ruamel.yaml>=0.18.16,<0.19" in project["project"]["dependencies"]
    source = (ROOT / "src/cascade_pinn/sumo/run_evidence_v05.py").read_text(encoding="utf-8")
    assert "from ruamel.yaml import YAML" in source


def test_cuda_11_8_dependency_closure_is_exact() -> None:
    contract, _, _ = _validated_contract()
    expected = {
        "nvidia-cublas-cu11": "11.11.3.6",
        "nvidia-cuda-cupti-cu11": "11.8.87",
        "nvidia-cuda-nvrtc-cu11": "11.8.89",
        "nvidia-cuda-runtime-cu11": "11.8.89",
        "nvidia-cudnn-cu11": "9.1.0.70",
        "nvidia-cufft-cu11": "10.9.0.58",
        "nvidia-curand-cu11": "10.3.0.86",
        "nvidia-cusolver-cu11": "11.4.1.48",
        "nvidia-cusparse-cu11": "11.7.5.86",
        "nvidia-nccl-cu11": "2.21.5",
        "nvidia-nvtx-cu11": "11.8.86",
    }
    observed = {
        record["name"]: record["version"]
        for record in contract["distribution_closure"]["records"]
        if record["name"].startswith("nvidia-")
    }
    assert observed == expected


def test_torch_official_cu118_identity_is_exact() -> None:
    contract, _, _ = _validated_contract()
    torch = _record(contract, "torch")
    assert torch["filename"] == "torch-2.6.0+cu118-cp311-cp311-linux_x86_64.whl"
    assert torch["size_bytes"] == 848_725_913
    assert torch["sha256"] == ("3e73419aab6dbcd888a3cc6a00d1f52f5950d918d7289ea6aeae751346613edc")
    assert torch["url"] == (
        "https://download.pytorch.org/whl/cu118/torch-2.6.0%2Bcu118-cp311-cp311-linux_x86_64.whl"
    )


def test_cpython_floor_uv_and_sumo_identities_are_exact() -> None:
    contract, _, _ = _validated_contract()
    assert contract["publisher_artifacts"]["cpython"] == verifier.EXPECTED_CPYTHON
    assert contract["publisher_artifacts"]["uv"] == verifier.EXPECTED_UV
    assert contract["publisher_artifacts"]["eclipse_sumo"] == verifier.EXPECTED_SUMO
    assert contract["target_platform"]["portable_glibc_floor"] == "2.17"
    assert verifier.EXPECTED_CPYTHON["publisher_claimed_minimum_glibc"] == "2.17"


def test_projected_manifest_has_42_unique_sorted_artifacts_and_exact_total_size() -> None:
    _, manifest, _ = _validated_contract()
    artifacts = manifest["artifacts"]
    assert len(artifacts) == 42
    assert [record["artifact_id"] for record in artifacts] == sorted(
        record["artifact_id"] for record in artifacts
    )
    assert len({record["artifact_id"] for record in artifacts}) == 42
    assert len({record["filename"] for record in artifacts}) == 42
    assert sum(record["size_bytes"] for record in artifacts) == 3_214_046_749


def test_projected_canonical_manifest_digest_and_size_are_exact() -> None:
    contract, manifest, _ = _validated_contract()
    raw = verifier.canonical_json_bytes(manifest)
    projection = contract["artifact_bundle_projection"]
    assert len(raw) == verifier.EXPECTED_STAGE_MANIFEST_BYTE_COUNT == 17_825
    assert verifier.sha256_bytes(raw) == verifier.EXPECTED_STAGE_MANIFEST_SHA256
    assert projection["canonical_manifest_byte_count"] == len(raw)
    assert projection["canonical_manifest_sha256"] == verifier.sha256_bytes(raw)


def test_projected_manifest_cross_validates_with_existing_stager() -> None:
    _, manifest, _ = _validated_contract()
    canonical = verifier.canonical_json_bytes(manifest)
    assert stager.validate_manifest(canonical) == manifest


def test_cli_emits_the_same_stager_valid_canonical_manifest() -> None:
    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT_PATH),
            "--repo",
            str(ROOT),
            "--emit-stage-manifest",
        ],
        check=False,
        capture_output=True,
    )
    assert completed.returncode == 0, completed.stderr.decode()
    contract, manifest, _ = _validated_contract()
    assert completed.stdout == verifier.canonical_json_bytes(manifest)
    assert (
        verifier.sha256_bytes(completed.stdout)
        == (contract["artifact_bundle_projection"]["canonical_manifest_sha256"])
    )
    assert stager.validate_manifest(completed.stdout) == manifest


@pytest.mark.parametrize(
    ("filename", "digest", "expected_class"),
    [
        (
            "demo-1.0-py3-none-any.whl",
            "1" * 64,
            "PURE_PYTHON_ANY",
        ),
        (
            "demo-1.0-py2.py3-none-any.whl",
            "1" * 64,
            "PURE_PYTHON_ANY",
        ),
        (
            "demo-1.0-cp311-cp311-manylinux_2_17_x86_64.whl",
            "1" * 64,
            "CP311_ALLOWED_PLATFORM_TAG_INTERSECTION",
        ),
        (
            "demo-1.0-cp311-cp311-manylinux2014_x86_64.whl",
            "1" * 64,
            "CP311_ALLOWED_PLATFORM_TAG_INTERSECTION",
        ),
        (
            "demo-1.0-cp311-cp311-manylinux2014_x86_64."
            "manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl",
            "1" * 64,
            "CP311_ALLOWED_PLATFORM_TAG_INTERSECTION",
        ),
        (
            "nvidia_demo-1.0-py3-none-manylinux2014_x86_64.whl",
            "1" * 64,
            "PY3_NVIDIA_MANYLINUX2014",
        ),
        (
            "demo-1.0-py2.py3-none-manylinux_2_17_x86_64.manylinux2014_x86_64.whl",
            "1" * 64,
            "UNIVERSAL_PYTHON_MANYLINUX_2_17_OR_2014",
        ),
        (
            "torch-2.6.0+cu118-cp311-cp311-linux_x86_64.whl",
            "3e73419aab6dbcd888a3cc6a00d1f52f5950d918d7289ea6aeae751346613edc",
            "EXACT_TORCH_LEGACY_LINUX_X86_64_EXCEPTION",
        ),
        (
            "cryptography-46.0.7-cp311-abi3-"
            "manylinux2014_x86_64.manylinux_2_17_x86_64.whl",
            "5ad9ef796328c5e3c4ceed237a183f5d41d21150f972455a9d926593a1dcb308",
            "EXACT_CRYPTOGRAPHY_CP311_ABI3_MANYLINUX217_EXCEPTION",
        ),
    ],
)
def test_compatible_wheel_tag_classes_are_accepted(
    filename: str, digest: str, expected_class: str
) -> None:
    assert verifier.validate_wheel_compatibility(filename, digest) == expected_class


def test_selected_markupsafe_multitag_wheel_is_not_misrejected_for_2_28_alternative() -> None:
    contract, _, _ = _validated_contract()
    record = _record(contract, "markupsafe")
    assert "manylinux_2_28_x86_64" in record["filename"]
    assert "manylinux_2_17_x86_64" in record["filename"]
    assert "manylinux2014_x86_64" in record["filename"]
    assert verifier.validate_wheel_compatibility(record["filename"], record["sha256"]) == (
        "CP311_ALLOWED_PLATFORM_TAG_INTERSECTION"
    )


@pytest.mark.parametrize(
    "filename",
    [
        "demo-1.0-cp311-cp311-manylinux_2_28_x86_64.whl",
        "demo-1.0-cp311-cp311-manylinux_2_31_x86_64.whl",
        "demo-1.0-cp311-cp311-manylinux_2_28_aarch64.whl",
        "demo-1.0-cp310-cp310-manylinux_2_17_x86_64.whl",
        "demo-1.0-cp311-abi3-manylinux_2_17_x86_64.whl",
        "demo-1.0-cp311-cp311-win_amd64.whl",
        "demo-1.0.tar.gz",
    ],
)
def test_incompatible_or_sdist_artifacts_are_rejected(filename: str) -> None:
    with pytest.raises(verifier.PortableRuntimeLockError):
        verifier.validate_wheel_compatibility(filename, "1" * 64)


def test_torch_legacy_linux_tag_rejects_a_different_hash() -> None:
    with pytest.raises(verifier.PortableRuntimeLockError, match="exact frozen SHA-256"):
        verifier.validate_wheel_compatibility(
            "torch-2.6.0+cu118-cp311-cp311-linux_x86_64.whl", "1" * 64
        )


def test_cryptography_abi3_tag_rejects_a_different_hash() -> None:
    with pytest.raises(verifier.PortableRuntimeLockError, match="exact frozen SHA-256"):
        verifier.validate_wheel_compatibility(
            "cryptography-46.0.7-cp311-abi3-"
            "manylinux2014_x86_64.manylinux_2_17_x86_64.whl",
            "1" * 64,
        )


def test_version_compatible_but_filename_tag_incompatible_record_is_rejected() -> None:
    contract, _ = _raw_contract()
    record = _record(contract, "numpy")
    bad_filename = "numpy-2.0.2-cp311-cp311-manylinux_2_28_x86_64.whl"
    record["filename"] = bad_filename
    record["url"] = f"https://files.pythonhosted.org/packages/00/{bad_filename}"
    with pytest.raises(verifier.PortableRuntimeLockError, match="no manylinux2014"):
        verifier.validate_contract_object(contract)


@pytest.mark.parametrize("missing_name", ["ruamel-yaml", "ruamel-yaml-clib", "tzdata"])
def test_missing_distribution_artifact_is_rejected(missing_name: str) -> None:
    contract, _ = _raw_contract()
    contract["distribution_closure"]["records"] = [
        record
        for record in contract["distribution_closure"]["records"]
        if record["name"] != missing_name
    ]
    with pytest.raises(verifier.PortableRuntimeLockError, match="39"):
        verifier.validate_contract_object(contract)


def test_missing_projected_stage_artifact_is_rejected() -> None:
    _, manifest, _ = _validated_contract()
    manifest = copy.deepcopy(manifest)
    manifest["artifacts"].pop()
    with pytest.raises(verifier.PortableRuntimeLockError, match="42"):
        verifier.validate_stage_manifest(manifest)


def test_extra_projected_stage_artifact_is_rejected() -> None:
    _, manifest, _ = _validated_contract()
    manifest = copy.deepcopy(manifest)
    manifest["artifacts"].append(copy.deepcopy(manifest["artifacts"][-1]))
    with pytest.raises(verifier.PortableRuntimeLockError, match="42"):
        verifier.validate_stage_manifest(manifest)


def test_stage_manifest_rejects_filename_beyond_bootstrap_bound() -> None:
    _, manifest, _ = _validated_contract()
    manifest = copy.deepcopy(manifest)
    filename = "a" * 247
    manifest["artifacts"][0]["filename"] = filename
    manifest["artifacts"][0]["url"] = f"https://files.pythonhosted.org/packages/00/{filename}"
    with pytest.raises(verifier.PortableRuntimeLockError, match="safe filename"):
        verifier.validate_stage_manifest(manifest)


def test_stage_manifest_rejects_total_bytes_beyond_bootstrap_bound() -> None:
    _, manifest, _ = _validated_contract()
    manifest = copy.deepcopy(manifest)
    manifest["artifacts"][0]["size_bytes"] = verifier.MAX_STAGE_TOTAL_ARTIFACT_BYTES + 1
    with pytest.raises(verifier.PortableRuntimeLockError, match="total artifact byte count"):
        verifier.validate_stage_manifest(manifest)


@pytest.mark.parametrize(
    ("path", "replacement"),
    [
        ("distribution_closure.record_count", 33),
        ("distribution_closure.ordering", "INPUT_ORDER"),
        ("artifact_bundle_projection.artifact_count", 38),
        ("artifact_bundle_projection.canonical_manifest_byte_count", 16_572),
        ("artifact_bundle_projection.canonical_manifest_sha256", "1" * 64),
        ("artifact_bundle_projection.manifest_schema_version", "LOCKED_ARTIFACT_BUNDLE-v9"),
        ("artifact_bundle_projection.bundle_id", "different"),
        ("target_platform.portable_glibc_floor", "2.28"),
        ("target_platform.python_abi", "cp310"),
        ("target_platform.torch_version_exact", "2.7.0+cu118"),
        ("target_platform.pandas_major_version_max_exclusive", 4),
        ("publisher_artifacts.cpython.publisher_claimed_minimum_glibc", "2.28"),
        ("publisher_artifacts.cpython.host_elf_load_status", "PASS"),
        ("publisher_artifacts.uv.sha256", "1" * 64),
        ("publisher_artifacts.eclipse_sumo.size_bytes", 1),
        ("host_compatibility_diagnostic.gpu1.selected_artifact_elf_load_verified", True),
        ("host_compatibility_diagnostic.gpu2.complete_runtime_receipt_status", "PASS"),
        ("admission.decision", "ADMIT"),
        ("formal_eligible", True),
        ("research_execution_authorized", True),
        ("scope.remote_connection_performed", True),
        ("scope.artifact_unpacking_or_execution_performed", True),
        ("future_runtime_receipt_contract.status", "PASS"),
        (
            "future_runtime_receipt_contract.current_draft_unpacking_or_execution_authorized",
            True,
        ),
        (
            "future_runtime_receipt_contract."
            "future_controlled_static_unpack_after_hash_verification_allowed",
            False,
        ),
        (
            "future_runtime_receipt_contract."
            "locked_cpython_execution_before_static_closure_pass_allowed",
            True,
        ),
        (
            "future_runtime_receipt_contract."
            "locked_cpython_load_import_probe_after_static_closure_pass_requires_separate_authority",
            False,
        ),
        (
            "future_runtime_receipt_contract."
            "research_execution_traffic_training_or_scientific_claim_allowed",
            True,
        ),
        ("equivalence_and_claim_boundary.common_userspace_candidate_established_now", True),
        (
            "equivalence_and_claim_boundary.common_userspace_implies_seven_axis_runtime_equivalence",
            True,
        ),
        ("equivalence_and_claim_boundary.pool_as_interchangeable_replicates_allowed", True),
    ],
)
def test_critical_contract_mutations_fail_closed(path: str, replacement: Any) -> None:
    contract, _ = _raw_contract()
    _set_path(contract, path, replacement)
    with pytest.raises(verifier.PortableRuntimeLockError):
        verifier.validate_contract_object(contract)


@pytest.mark.parametrize(
    ("name", "field", "replacement"),
    [
        ("numpy", "version", "2.0.3"),
        ("numpy", "size_bytes", 1),
        ("numpy", "sha256", "1" * 64),
        ("numpy", "source_kind", "SDIST"),
        ("numpy", "packagetype", "sdist"),
        ("numpy", "compatibility_class", "PURE_PYTHON_ANY"),
        ("numpy", "official_metadata_url", "http://pypi.org/pypi/numpy/2.0.2/json"),
        ("torch", "url", "https://example.org/torch.whl"),
        ("threadpoolctl", "filename", "threadpoolctl-3.6.0.tar.gz"),
    ],
)
def test_distribution_identity_mutations_fail_closed(
    name: str, field: str, replacement: Any
) -> None:
    contract, _ = _raw_contract()
    _record(contract, name)[field] = replacement
    with pytest.raises(verifier.PortableRuntimeLockError):
        verifier.validate_contract_object(contract)


def test_distribution_order_duplicate_and_extra_package_fail_closed() -> None:
    contract, _ = _raw_contract()
    records = contract["distribution_closure"]["records"]
    records[0], records[1] = records[1], records[0]
    with pytest.raises(verifier.PortableRuntimeLockError):
        verifier.validate_contract_object(contract)

    contract, _ = _raw_contract()
    contract["distribution_closure"]["records"][1] = copy.deepcopy(
        contract["distribution_closure"]["records"][0]
    )
    with pytest.raises(verifier.PortableRuntimeLockError):
        verifier.validate_contract_object(contract)

    contract, _ = _raw_contract()
    extra = copy.deepcopy(contract["distribution_closure"]["records"][-1])
    extra["name"] = "typing-inspection"
    extra["artifact_id"] = "artifact-044-dist-typing-inspection"
    contract["distribution_closure"]["records"].append(extra)
    contract["distribution_closure"]["record_count"] = 35
    with pytest.raises(verifier.PortableRuntimeLockError):
        verifier.validate_contract_object(contract)


@pytest.mark.parametrize(
    ("section", "key"),
    [
        ("artifact_bundle_projection", "artifact_count"),
        ("distribution_closure", "records"),
        ("publisher_artifacts", "uv"),
        ("target_platform", "portable_glibc_floor"),
        ("host_compatibility_diagnostic", "gpu1"),
        ("admission", "decision"),
    ],
)
def test_missing_required_contract_keys_fail_closed(section: str, key: str) -> None:
    contract, _ = _raw_contract()
    del contract[section][key]
    with pytest.raises((verifier.PortableRuntimeLockError, KeyError)):
        verifier.validate_contract_object(contract)


def test_staging_policy_cannot_enable_unpack_execution_traffic_or_training() -> None:
    contract, _ = _raw_contract()
    for key in contract["artifact_bundle_projection"]["execution_policy"]:
        mutated = copy.deepcopy(contract)
        mutated["artifact_bundle_projection"]["execution_policy"][key] = True
        with pytest.raises(verifier.PortableRuntimeLockError):
            verifier.validate_contract_object(mutated)


def test_static_unpack_then_static_closure_then_load_probe_order_is_not_circular() -> None:
    contract, manifest, _ = _validated_contract()
    receipts = contract["future_runtime_receipt_contract"]
    assert manifest["execution_policy"]["artifact_unpacking_allowed"] is False
    assert receipts["current_draft_unpacking_or_execution_authorized"] is False
    assert receipts["future_controlled_static_unpack_after_hash_verification_allowed"] is True
    assert receipts["locked_cpython_execution_before_static_closure_pass_allowed"] is False
    assert (
        receipts[
            "locked_cpython_load_import_probe_after_static_closure_pass_requires_separate_authority"
        ]
        is True
    )
    assert receipts["diagnostic_sequence"][:4] == [
        "STAGE_AND_VERIFY_HASHES_WITHOUT_UNPACKING",
        "CONTROLLED_STATIC_UNPACK_WITHOUT_EXECUTION",
        "STATIC_ARCHIVE_TREE_AND_ELF_CLOSURE_SCAN",
        "ONLY_AFTER_STATIC_CLOSURE_PASS_EXECUTE_LOCKED_CPYTHON_LOAD_IMPORT_PROBE",
    ]
    serialized = json.dumps(contract, sort_keys=True)
    assert "required_before_unpacking_or_execution" not in serialized


def test_staging_network_allowlist_and_url_credentials_are_fail_closed() -> None:
    contract, _ = _raw_contract()
    contract["artifact_bundle_projection"]["network_policy"]["allowed_https_hosts"].append(
        "example.org"
    )
    with pytest.raises(verifier.PortableRuntimeLockError):
        verifier.validate_contract_object(contract)

    contract, _ = _raw_contract()
    contract["artifact_bundle_projection"]["network_policy"]["url_credentials_forbidden"] = False
    with pytest.raises(verifier.PortableRuntimeLockError):
        verifier.validate_contract_object(contract)


def test_future_receipt_cannot_be_backfilled_in_this_draft() -> None:
    contract, _ = _raw_contract()
    contract["future_runtime_receipt_contract"]["cpython_elf_and_loader_receipt_gpu1_sha256"] = (
        "1" * 64
    )
    with pytest.raises(verifier.PortableRuntimeLockError):
        verifier.validate_contract_object(contract)


def test_admission_blocker_removal_is_rejected() -> None:
    contract, _ = _raw_contract()
    contract["admission"]["blockers"].pop()
    with pytest.raises(verifier.PortableRuntimeLockError):
        verifier.validate_contract_object(contract)


def test_raw_contract_byte_mutation_is_rejected_before_semantic_promotion() -> None:
    _, raw = _raw_contract()
    mutated = raw.replace(b"DRAFT_BYTES_FROZEN_NOT_STAGED", b"DRAFT_BYTES_FROZEN_NOT_STAGEE")
    assert len(mutated) == len(raw)
    with pytest.raises(verifier.PortableRuntimeLockError, match="raw SHA-256"):
        verifier.validate_contract_bytes(mutated)


@pytest.mark.parametrize(
    "raw",
    [
        b'\xef\xbb\xbf{"a":1}',
        b'{"a":1}\r\n',
        b'{"a":1.5}\n',
        b'{"a":NaN}\n',
        b'{"a":1,"a":2}\n',
    ],
)
def test_strict_json_loader_rejects_ambiguous_or_noninteger_json(raw: bytes) -> None:
    with pytest.raises(verifier.PortableRuntimeLockError):
        verifier._load_strict_json(raw)


def test_repository_validation_replays_project_and_runtime_import_source_bytes(
    tmp_path: Path,
) -> None:
    for relative_path in (
        verifier.CONTRACT_RELATIVE_PATH,
        verifier.PYPROJECT_RELATIVE_PATH,
        verifier.RUNTIME_IMPORT_SOURCE_RELATIVE_PATH,
        verifier.CRYPTOGRAPHY_RUNTIME_IMPORT_SOURCE_RELATIVE_PATH,
    ):
        target = tmp_path / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((ROOT / relative_path).read_bytes())
    verifier.validate_contract_file(repo=tmp_path)

    pyproject = tmp_path / verifier.PYPROJECT_RELATIVE_PATH
    original_pyproject = pyproject.read_bytes()
    pyproject.write_bytes(original_pyproject + b"# drift\n")
    with pytest.raises(verifier.PortableRuntimeLockError, match="pyproject.toml bytes differ"):
        verifier.validate_contract_file(repo=tmp_path)
    pyproject.write_bytes(original_pyproject)

    import_source = tmp_path / verifier.RUNTIME_IMPORT_SOURCE_RELATIVE_PATH
    import_source.write_bytes(import_source.read_bytes().replace(b"ruamel.yaml", b"ruamel.yamL", 1))
    with pytest.raises(
        verifier.PortableRuntimeLockError, match="runtime import source bytes differ"
    ):
        verifier.validate_contract_file(repo=tmp_path)

    import_source.write_bytes((ROOT / verifier.RUNTIME_IMPORT_SOURCE_RELATIVE_PATH).read_bytes())
    cryptography_source = tmp_path / verifier.CRYPTOGRAPHY_RUNTIME_IMPORT_SOURCE_RELATIVE_PATH
    cryptography_source.write_bytes(
        cryptography_source.read_bytes().replace(b"InvalidSignature", b"InvalidSignaturE", 1)
    )
    with pytest.raises(
        verifier.PortableRuntimeLockError,
        match="cryptography runtime import source bytes differ",
    ):
        verifier.validate_contract_file(repo=tmp_path)


def test_default_cli_reports_pass_draft_only_and_no_authority() -> None:
    completed = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--repo", str(ROOT)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
    report = json.loads(completed.stdout)
    assert report == {
        "artifact_count": 42,
        "canonical_stage_manifest_sha256": verifier.EXPECTED_STAGE_MANIFEST_SHA256,
        "contract_raw_sha256": verifier.EXPECTED_CONTRACT_SHA256,
        "distribution_count": 39,
        "formal_eligible": False,
        "portable_glibc_floor": "2.17",
        "research_execution_authorized": False,
        "status": "PASS_DRAFT_ONLY",
    }


def test_cli_missing_repository_fails_closed(tmp_path: Path) -> None:
    completed = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--repo", str(tmp_path / "missing")],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 2
    assert "failed" in completed.stderr


def test_verifier_has_no_network_download_or_process_execution_calls() -> None:
    tree = ast.parse(SCRIPT_PATH.read_text(encoding="utf-8"))
    calls = {
        node.func.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }
    assert not ({"urlopen", "run", "Popen", "system", "execv", "spawnv"} & calls)
    imports = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import | ast.ImportFrom)
        for alias in node.names
    }
    assert "urllib.request" not in imports
    assert "requests" not in imports
    assert "torch" not in imports
    assert "traci" not in imports


def test_documentation_exists_and_keeps_claim_boundary_explicit() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")
    for phrase in (
        "39",
        "42",
        "3,214,046,749",
        "manylinux_2_17",
        "manylinux2014",
        "manylinux_2_28-only",
        "NOT_RUN",
        "PASS_DRAFT_ONLY",
        "stager",
        "seven-axis",
        "controlled static unpack",
    ):
        assert phrase in text

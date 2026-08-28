"""Read-only validation for the draft CPython 3.11.15 Linux artifact lock.

The validator performs no network access, subprocess launch, archive extraction,
package installation, environment mutation, or host probing.  A successful result
means only that the reviewed DRAFT/HOLD bytes are intact; it cannot authorize a
research run or promote the lock.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any

LOCK_RELATIVE_PATH = Path("configs/environments/cpython_31115_linux_artifact_lock_v0.1.json")
EXPECTED_LOCK_SHA256 = "edc57dfee16fc2ecc63a7ae66ac789b54484cd73c244d9dd0351006841e1dac7"
EXPECTED_CANONICAL_OBJECT_SHA256 = (
    "8fe482f4cc6673e9c40b111534b95269ea1193220613766af066db6127f1b241"
)

EXPECTED_ARTIFACT_FILENAME = (
    "cpython-3.11.15+20260807-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz"
)
EXPECTED_ARTIFACT_URL = (
    "https://github.com/astral-sh/python-build-standalone/releases/download/"
    "20260807/cpython-3.11.15%2B20260807-x86_64-unknown-linux-gnu-"
    "install_only_stripped.tar.gz"
)
EXPECTED_ARTIFACT_SIZE = 30_939_767
EXPECTED_ARTIFACT_SHA256 = "69dfac9d0f15a0b9281a38486f212cbf76421609228c184dc0d34a0533d57ba6"
EXPECTED_UV_ARCHIVE_SHA256 = "788f18abea7c5f55d6216e4f5613fd89d4d59b631efeec117b2b07fe72f1da21"
EXPECTED_UV_BINARY_SHA256 = "8264360c1b0a6f3df3d31620942216f57bba860179a2fc0916af1e5cf87c0d52"
EXPECTED_UV_METADATA_SHA256 = "f32af0997e9fa2cafeb3efe2b74efa83c3f905da00115283ffc22109799ceb08"
EXPECTED_PYTHON_MEMBER_SHA256 = "0253b01a7f5d96a042a2b9f5e0f5ff5062707a1c75be2b089098e3111cd186d2"
EXPECTED_LIBPYTHON_MEMBER_SHA256 = (
    "3645fdb15c69a2191826fdccdba7b627152463dc4772592d3d8666c752934fa2"
)
EXPECTED_SYSCONFIG_SHA256 = "23c2b11733d3542b69ba90598c10de5d6e416f381bc22e075f4e9f144e961000"
EXPECTED_ROOT_LICENSE_MANIFEST_SHA256 = (
    "b96bd8a5fe152d9a06602aad6bd164809ae5d4d4f34b98b474514a4e34ab9533"
)

SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
IPV4_DOTTED_QUAD_RE = re.compile(r"(?<![0-9])(?:[0-9]{1,3}\.){3}[0-9]{1,3}(?![0-9])")
USER_AT_HOST_RE = re.compile(r"(?<![A-Za-z0-9._-])[A-Za-z0-9._-]+@[A-Za-z0-9.-]+")
SSH_COMMAND_RE = re.compile(r"(?:^|\s)ssh(?:\s|://)", flags=re.IGNORECASE)
FORBIDDEN_SENSITIVE_KEYS = frozenset(
    {
        "access_token",
        "api_key",
        "authorization",
        "credential",
        "credentials",
        "endpoint",
        "host",
        "hostname",
        "password",
        "passwd",
        "port",
        "private_key",
        "secret",
        "ssh_command",
        "ssh_url",
        "token",
        "username",
    }
)

EXPECTED_PUBLIC_URLS = frozenset(
    {
        "https://codeload.github.com/astral-sh/python-build-standalone/tar.gz/refs/tags/20260807",
        "https://docs.astral.sh/uv/concepts/python-versions/",
        "https://docs.astral.sh/uv/guides/install-python/",
        "https://docs.astral.sh/uv/reference/policies/platforms/",
        "https://docs.python.org/3.11/license.html",
        "https://github.com/astral-sh/python-build-standalone",
        "https://github.com/astral-sh/python-build-standalone/blob/main/docs/distributions.rst",
        "https://github.com/astral-sh/python-build-standalone/blob/main/docs/running.rst",
        "https://github.com/astral-sh/python-build-standalone/releases/tag/20260807",
        EXPECTED_ARTIFACT_URL,
        "https://github.com/astral-sh/uv/releases/download/0.12.7/"
        "uv-x86_64-unknown-linux-gnu.tar.gz",
        "https://github.com/astral-sh/uv/releases/tag/0.12.7",
        "https://raw.githubusercontent.com/astral-sh/python-build-standalone/20260807/LICENSE",
        "https://raw.githubusercontent.com/astral-sh/python-build-standalone/"
        "20260807/LICENSE.cpython.txt",
        "https://raw.githubusercontent.com/astral-sh/uv/0.12.7/LICENSE-APACHE",
        "https://raw.githubusercontent.com/astral-sh/uv/0.12.7/LICENSE-MIT",
        "https://raw.githubusercontent.com/astral-sh/uv/0.12.7/crates/uv-python/"
        "download-metadata.json",
        "https://www.python.org/downloads/release/python-31115/",
        "https://www.python.org/ftp/python/3.11.15/Python-3.11.15.tar.xz",
    }
)

EXPECTED_TOP_LEVEL_KEYS = frozenset(
    {
        "schema_version",
        "lock_id",
        "status",
        "formal_eligible",
        "research_execution_authorized",
        "scope",
        "research_target",
        "python_upstream_boundary",
        "third_party_builder_boundary",
        "selected_candidate",
        "candidate_hash_cross_validation",
        "locked_provisioner",
        "platform_compatibility_boundary",
        "license_and_redistribution_boundary",
        "scientific_environment_isolation",
        "future_linux_receipt_contract",
        "rejected_alternative",
        "admission",
    }
)

EXPECTED_RECEIPT_FIELDS = (
    "role",
    "candidate_archive_filename",
    "candidate_archive_size_bytes",
    "candidate_archive_sha256",
    "uv_archive_sha256",
    "uv_executable_sha256",
    "uv_version_readback",
    "uv_download_metadata_sha256",
    "uv_artifact_attestation_receipt_sha256",
    "candidate_artifact_attestation_availability_status",
    "candidate_artifact_attestation_receipt_sha256",
    "selected_registry_key",
    "install_root_logical_label",
    "unpacked_tree_sha256",
    "symlink_manifest_sha256",
    "executable_mode_manifest_sha256",
    "python_executable_sha256",
    "libpython_sha256",
    "sysconfig_sha256",
    "python_version_readback",
    "python_implementation_readback",
    "python_abi_readback",
    "elf_interpreter_readback",
    "elf_needed_and_resolved_library_manifest_sha256",
    "elf_dependency_closure_sha256",
    "elf_required_glibc_symbol_set_sha256",
    "host_glibc_version",
    "host_glibc_library_sha256",
    "host_dynamic_loader_sha256",
    "base_site_packages_manifest_sha256",
    "include_system_site_packages_readback",
    "license_notice_bundle_manifest_sha256",
    "collector_source_sha256",
    "collector_output_sha256",
)

EXPECTED_EQUALITY_FIELDS = (
    "candidate_archive_sha256",
    "uv_archive_sha256",
    "uv_executable_sha256",
    "uv_download_metadata_sha256",
    "unpacked_tree_sha256",
    "symlink_manifest_sha256",
    "executable_mode_manifest_sha256",
    "python_executable_sha256",
    "libpython_sha256",
    "sysconfig_sha256",
    "elf_needed_and_resolved_library_manifest_sha256",
    "elf_dependency_closure_sha256",
    "elf_required_glibc_symbol_set_sha256",
    "host_glibc_library_sha256",
    "host_dynamic_loader_sha256",
    "base_site_packages_manifest_sha256",
    "license_notice_bundle_manifest_sha256",
    "collector_source_sha256",
)

EXPECTED_BLOCKERS = (
    "GPU1_ARTIFACT_AND_UNPACKED_TREE_RECEIPT_UNOBSERVED",
    "GPU2_ARTIFACT_AND_UNPACKED_TREE_RECEIPT_UNOBSERVED",
    "GPU1_ELF_GLIBC_AND_DYNAMIC_LIBRARY_CLOSURE_UNOBSERVED",
    "GPU2_ELF_GLIBC_AND_DYNAMIC_LIBRARY_CLOSURE_UNOBSERVED",
    "PROVISIONER_BINARY_AND_METADATA_NOT_EXECUTION_ATTESTED_ON_GPU1_OR_GPU2",
    "UV_GITHUB_ARTIFACT_ATTESTATION_NOT_VERIFIED",
    "PYTHON_BUILD_STANDALONE_ASSET_ATTESTATION_STATUS_UNKNOWN_NOT_VERIFIED",
    "CROSS_HOST_SAME_BYTE_COMPARISON_NOT_PERFORMED",
    "FULL_LICENSE_NOTICE_BUNDLE_NOT_RETAINED_WITH_HOST_RECEIPTS",
    "LEGAL_REVIEW_FOR_BINARY_REDISTRIBUTION_NOT_COMPLETED",
    "THIRD_PARTY_BUILD_NOT_INDEPENDENTLY_REPRODUCED",
    "REMOTE_PROVISIONING_NOT_PERFORMED",
)


class CpythonArtifactLockError(ValueError):
    """Raised when the artifact lock is malformed, altered, or unsafe."""


def sha256_bytes(raw: bytes) -> str:
    """Return the lowercase SHA-256 digest for *raw*."""

    return hashlib.sha256(raw).hexdigest()


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise CpythonArtifactLockError(f"duplicate JSON key: {key}")
        value[key] = item
    return value


def _reject_nonfinite_number(value: str) -> Any:
    raise CpythonArtifactLockError(f"non-finite JSON number is forbidden: {value}")


def _iter_strings(value: Any) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, Mapping):
        for key, item in value.items():
            yield str(key)
            yield from _iter_strings(item)
    elif isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        for item in value:
            yield from _iter_strings(item)


def _canonical_object_sha256(value: Mapping[str, Any]) -> str:
    try:
        raw = json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise CpythonArtifactLockError("lock object is not canonical-JSON serializable") from exc
    return sha256_bytes(raw)


def _lookup(lock: Mapping[str, Any], path: str) -> Any:
    value: Any = lock
    for part in path.split("."):
        if not isinstance(value, Mapping) or part not in value:
            raise CpythonArtifactLockError(f"missing required field: {path}")
        value = value[part]
    return value


def _expect(lock: Mapping[str, Any], path: str, expected: Any) -> None:
    actual = _lookup(lock, path)
    if type(actual) is not type(expected) or actual != expected:
        raise CpythonArtifactLockError(f"unexpected value for {path}")


def _validate_urls_and_sensitive_text(lock: Mapping[str, Any]) -> None:
    observed_urls: set[str] = set()
    forbidden_tokens = (
        "ssh://",
        "known_hosts",
        "password",
        "private_key",
        "authorization:",
        "bearer ",
    )

    def reject_sensitive_keys(value: Any) -> None:
        if isinstance(value, Mapping):
            for key, item in value.items():
                if isinstance(key, str) and key.lower() in FORBIDDEN_SENSITIVE_KEYS:
                    raise CpythonArtifactLockError("credential or connection field is forbidden")
                reject_sensitive_keys(item)
        elif isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
            for item in value:
                reject_sensitive_keys(item)

    reject_sensitive_keys(lock)
    for text in _iter_strings(lock):
        lowered = text.lower()
        if any(token in lowered for token in forbidden_tokens):
            raise CpythonArtifactLockError("sensitive connection material is forbidden")
        if IPV4_DOTTED_QUAD_RE.search(text):
            raise CpythonArtifactLockError("IPv4 address is forbidden")
        if USER_AT_HOST_RE.search(text):
            raise CpythonArtifactLockError("user-at-host identifier is forbidden")
        if SSH_COMMAND_RE.search(text):
            raise CpythonArtifactLockError("SSH command or URL is forbidden")
        if text.startswith("http://"):
            raise CpythonArtifactLockError("non-HTTPS URL is forbidden")
        if text.startswith("https://"):
            observed_urls.add(text)
        elif "://" in text:
            raise CpythonArtifactLockError("unapproved URL scheme is forbidden")
    if observed_urls != EXPECTED_PUBLIC_URLS:
        raise CpythonArtifactLockError("public source URL allowlist mismatch")


def _validate_sha_fields(value: Any, path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, item in value.items():
            child = f"{path}.{key}" if path else str(key)
            if str(key).endswith("sha256") and item is not None:
                if not isinstance(item, str) or not SHA256_RE.fullmatch(item):
                    raise CpythonArtifactLockError(f"invalid SHA-256 at {child}")
                if item == "0" * 64:
                    raise CpythonArtifactLockError(f"placeholder SHA-256 at {child}")
            _validate_sha_fields(item, child)
    elif isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        for index, item in enumerate(value):
            _validate_sha_fields(item, f"{path}[{index}]")


def validate_lock_object(lock: Mapping[str, Any]) -> Mapping[str, Any]:
    """Validate the immutable semantic content of the DRAFT/HOLD lock."""

    if not isinstance(lock, Mapping):
        raise CpythonArtifactLockError("lock root must be an object")
    if set(lock) != EXPECTED_TOP_LEVEL_KEYS:
        raise CpythonArtifactLockError("top-level key set mismatch")

    _validate_urls_and_sensitive_text(lock)
    _validate_sha_fields(lock)

    exact_values = {
        "schema_version": "CPYTHON_LINUX_ARTIFACT_LOCK-v0.1",
        "lock_id": "cpython-3.11.15-linux-x86_64-gnu-astral-20260807-v0.1",
        "status": "DRAFT_NOT_PROVISIONED",
        "formal_eligible": False,
        "research_execution_authorized": False,
        "scope.host_roles": ["GPU1", "GPU2"],
        "scope.submission_material": False,
        "scope.remote_access_or_installation_performed": False,
        "scope.contains_machine_endpoint_account_or_credential": False,
        "research_target.operating_system": "Linux",
        "research_target.machine_architecture": "x86_64",
        "research_target.python_semver_exact": "3.11.15",
        "research_target.python_abi": "cp311",
        "research_target.project_minimum_glibc": "2.28",
        "research_target.same_interpreter_artifact_bytes_required_across_hosts": True,
        "research_target.same_unpacked_interpreter_tree_required_across_hosts": True,
        "python_upstream_boundary.official_binary_installer_for_3_11_15": False,
        "python_upstream_boundary.official_distribution_for_3_11_15": "SOURCE_ONLY",
        "python_upstream_boundary.official_source_signature_or_attestation_verified_by_this_draft": (  # noqa: E501
            False
        ),
        "python_upstream_boundary.official_source_signature_not_used_as_selected_binary_authenticity": (  # noqa: E501
            True
        ),
        "python_upstream_boundary.third_party_binary_required_for_selected_plan": True,
        "third_party_builder_boundary.publisher": "Astral",
        "third_party_builder_boundary.release_tag": "20260807",
        "third_party_builder_boundary.build_reproduced_from_source_by_this_draft": False,
        "third_party_builder_boundary.publisher_signature_verified": False,
        "third_party_builder_boundary.release_asset_attestation_availability_status": (
            "UNKNOWN_NOT_VERIFIED"
        ),
        "third_party_builder_boundary.release_asset_attestation_verified_by_this_draft": (  # noqa: E501
            False
        ),
        "selected_candidate.filename": EXPECTED_ARTIFACT_FILENAME,
        "selected_candidate.url": EXPECTED_ARTIFACT_URL,
        "selected_candidate.size_bytes": EXPECTED_ARTIFACT_SIZE,
        "selected_candidate.sha256": EXPECTED_ARTIFACT_SHA256,
        "selected_candidate.target_triple": "x86_64-unknown-linux-gnu",
        "selected_candidate.archive_flavor": "install_only_stripped",
        "selected_candidate.published_minimum_glibc": "2.17",
        "selected_candidate.optimization_build": "pgo+lto",
        "selected_candidate.artifact_executed_locally": False,
        "selected_candidate.artifact_executed_on_research_hosts": False,
        "selected_candidate.optimization_evidence.member_sha256": EXPECTED_SYSCONFIG_SHA256,
        "selected_candidate.embedded_member_evidence.python_executable.member_sha256": (
            EXPECTED_PYTHON_MEMBER_SHA256
        ),
        "selected_candidate.embedded_member_evidence.shared_libpython.member_sha256": (
            EXPECTED_LIBPYTHON_MEMBER_SHA256
        ),
        "selected_candidate.embedded_member_evidence.bundled_pip_version": "26.2.1",
        "locked_provisioner.version": "0.12.7",
        "locked_provisioner.archive.sha256": EXPECTED_UV_ARCHIVE_SHA256,
        "locked_provisioner.uv_binary.sha256": EXPECTED_UV_BINARY_SHA256,
        "locked_provisioner.download_metadata.sha256": EXPECTED_UV_METADATA_SHA256,
        "locked_provisioner.download_metadata.registry_key": ("cpython-3.11.15-linux-x86_64-gnu"),
        "locked_provisioner.download_metadata.mapping_artifact_sha256": (EXPECTED_ARTIFACT_SHA256),
        "locked_provisioner.github_artifact_attestations_advertised_by_release": True,
        "locked_provisioner.uv_artifact_attestation_verified_by_this_draft": False,
        "locked_provisioner.network_resolution_or_unpinned_self_update_allowed": False,
        "platform_compatibility_boundary.candidate_runtime_published_minimum_glibc": ("2.17"),
        "platform_compatibility_boundary.project_required_minimum_glibc": "2.28",
        "platform_compatibility_boundary.actual_gpu1_glibc_version": None,
        "platform_compatibility_boundary.actual_gpu2_glibc_version": None,
        "platform_compatibility_boundary.actual_dynamic_loader_and_needed_library_closure_verified": (  # noqa: E501
            False
        ),
        "license_and_redistribution_boundary.legal_review_completed": False,
        "license_and_redistribution_boundary.redistribution_authorized_by_this_draft": (False),
        "license_and_redistribution_boundary.python_build_standalone_tooling_license": ("MPL-2.0"),
        "license_and_redistribution_boundary.uv_license_expression": "Apache-2.0 OR MIT",
        "license_and_redistribution_boundary.python_build_standalone_source_tag_archive.root_license_manifest_sha256": (  # noqa: E501
            EXPECTED_ROOT_LICENSE_MANIFEST_SHA256
        ),
        "license_and_redistribution_boundary.full_upstream_license_notice_bundle_must_be_retained_separately": (  # noqa: E501
            True
        ),
        "scientific_environment_isolation.base_pip_version": "26.2.1",
        "scientific_environment_isolation.base_setuptools_version": "82.0.1",
        "scientific_environment_isolation.include_system_site_packages_must_be_false": True,
        "future_linux_receipt_contract.collection_not_performed": True,
        "future_linux_receipt_contract.expected_archive_sha256": EXPECTED_ARTIFACT_SHA256,
        "future_linux_receipt_contract.expected_uv_archive_sha256": (EXPECTED_UV_ARCHIVE_SHA256),
        "future_linux_receipt_contract.expected_uv_executable_sha256": (EXPECTED_UV_BINARY_SHA256),
        "future_linux_receipt_contract.expected_download_metadata_sha256": (
            EXPECTED_UV_METADATA_SHA256
        ),
        "future_linux_receipt_contract.expected_python_member_sha256": (
            EXPECTED_PYTHON_MEMBER_SHA256
        ),
        "future_linux_receipt_contract.expected_libpython_member_sha256": (
            EXPECTED_LIBPYTHON_MEMBER_SHA256
        ),
        "future_linux_receipt_contract.expected_sysconfig_sha256": EXPECTED_SYSCONFIG_SHA256,
        "future_linux_receipt_contract.gpu1_receipt": None,
        "future_linux_receipt_contract.gpu2_receipt": None,
        "future_linux_receipt_contract.cross_host_pair_receipt_sha256": None,
        "admission.decision": "HOLD",
        "admission.formal_eligible": False,
        "admission.fail_closed": True,
        "admission.future_promotion_requires_new_versioned_final_lock": True,
        "admission.in_place_promotion_or_receipt_backfill_allowed": False,
    }
    for path, expected in exact_values.items():
        _expect(lock, path, expected)

    cross_validation = _lookup(lock, "candidate_hash_cross_validation")
    if not isinstance(cross_validation, Mapping):
        raise CpythonArtifactLockError("candidate hash cross-validation must be an object")
    channels = cross_validation.get("channels")
    if not isinstance(channels, list) or len(channels) != 3:
        raise CpythonArtifactLockError("exactly three artifact hash channels are required")
    channel_names: set[str] = set()
    for channel in channels:
        if not isinstance(channel, Mapping):
            raise CpythonArtifactLockError("hash channel must be an object")
        name = channel.get("channel")
        if not isinstance(name, str) or name in channel_names:
            raise CpythonArtifactLockError("hash channels must have unique names")
        channel_names.add(name)
        if channel.get("sha256") != EXPECTED_ARTIFACT_SHA256:
            raise CpythonArtifactLockError("artifact hash channels disagree")
    if channel_names != {
        "UV_0_12_7_FROZEN_DOWNLOAD_METADATA",
        "GITHUB_RELEASE_ASSET_API_DIGEST_AND_SIZE",
        "INDEPENDENT_FRESH_DOWNLOAD_HASH_AND_SIZE_ON_VERIFICATION_HOST",
    }:
        raise CpythonArtifactLockError("unexpected artifact hash evidence channel")

    receipt_fields = _lookup(lock, "future_linux_receipt_contract.required_receipt_fields")
    equality_fields = _lookup(lock, "future_linux_receipt_contract.same_byte_equality_fields")
    blockers = _lookup(lock, "admission.blockers")
    if not isinstance(receipt_fields, list):
        raise CpythonArtifactLockError("future receipt fields must be a list")
    if not isinstance(equality_fields, list):
        raise CpythonArtifactLockError("cross-host equality fields must be a list")
    if not isinstance(blockers, list):
        raise CpythonArtifactLockError("HOLD blockers must be a list")
    if tuple(receipt_fields) != EXPECTED_RECEIPT_FIELDS:
        raise CpythonArtifactLockError("future receipt field contract mismatch")
    if tuple(equality_fields) != EXPECTED_EQUALITY_FIELDS:
        raise CpythonArtifactLockError("cross-host equality field contract mismatch")
    if tuple(blockers) != EXPECTED_BLOCKERS:
        raise CpythonArtifactLockError("HOLD blocker set mismatch")

    canonical_sha256 = _canonical_object_sha256(lock)
    if canonical_sha256 != EXPECTED_CANONICAL_OBJECT_SHA256:
        raise CpythonArtifactLockError("canonical lock object SHA-256 mismatch")
    return lock


def validate_lock_bytes(raw: bytes) -> Mapping[str, Any]:
    """Validate exact reviewed bytes and return the decoded immutable lock."""

    if not isinstance(raw, bytes):
        raise CpythonArtifactLockError("lock input must be bytes")
    if len(raw) > 256_000:
        raise CpythonArtifactLockError("lock file exceeds the size limit")
    if raw.startswith(b"\xef\xbb\xbf"):
        raise CpythonArtifactLockError("UTF-8 BOM is forbidden")
    if b"\r" in raw or b"\t" in raw:
        raise CpythonArtifactLockError("lock must use LF line endings and spaces")
    if not raw.endswith(b"\n"):
        raise CpythonArtifactLockError("lock must end with one LF")
    if sha256_bytes(raw) != EXPECTED_LOCK_SHA256:
        raise CpythonArtifactLockError("raw-byte SHA-256 mismatch")
    try:
        text = raw.decode("utf-8", errors="strict")
        parsed = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_nonfinite_number,
        )
    except UnicodeDecodeError as exc:
        raise CpythonArtifactLockError("lock is not strict UTF-8") from exc
    except json.JSONDecodeError as exc:
        raise CpythonArtifactLockError("lock is not valid JSON") from exc
    if not isinstance(parsed, Mapping):
        raise CpythonArtifactLockError("lock root must be an object")
    return validate_lock_object(parsed)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repo",
        type=Path,
        default=Path.cwd(),
        help="repository root containing the frozen artifact lock",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    lock_path = args.repo.resolve() / LOCK_RELATIVE_PATH
    try:
        lock = validate_lock_bytes(lock_path.read_bytes())
    except (OSError, CpythonArtifactLockError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2
    print(
        json.dumps(
            {
                "artifact_sha256": EXPECTED_ARTIFACT_SHA256,
                "decision": lock["admission"]["decision"],
                "formal_eligible": False,
                "lock_sha256": EXPECTED_LOCK_SHA256,
                "status": lock["status"],
                "validation": "PASS_DRAFT_ONLY",
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

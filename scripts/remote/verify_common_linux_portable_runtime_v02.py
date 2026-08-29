#!/usr/bin/env python3
"""Fail-closed validation for the draft cross-host portable Linux runtime.

This standard-library-only program validates frozen repository bytes and can
project the exact canonical input accepted by ``stage_locked_artifact_bundle_v01``.
It never uses the network, downloads, unpacks, installs, imports a scientific
package, initializes CUDA, starts SUMO, connects to TraCI, or trains a PINN.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import urllib.parse
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

CONTRACT_RELATIVE_PATH = Path("configs/environments/common_linux_portable_runtime_lock_v0.2.json")
PYPROJECT_RELATIVE_PATH = Path("pyproject.toml")
RUNTIME_IMPORT_SOURCE_RELATIVE_PATH = Path("src/cascade_pinn/sumo/run_evidence_v05.py")
CRYPTOGRAPHY_RUNTIME_IMPORT_SOURCE_RELATIVE_PATH = Path(
    "src/cascade_pinn/sumo/test_only_signed_journal_v01.py"
)
EXPECTED_CONTRACT_BYTE_COUNT = 46_993
EXPECTED_CONTRACT_SHA256 = "164f6ccbe231ae82a56ee37a3ae0ac1d19536b5d94ea462913aa4b6cb59f5786"
EXPECTED_CANONICAL_OBJECT_SHA256 = (
    "51f9df9e0fe48020d6873cd2487ed9473a88957066b19051a594a7f1816c5826"
)
EXPECTED_DISTRIBUTION_RECORD_SET_SHA256 = (
    "880f78a862eb914cf0713fa95ed0ea958249febc739bda192a11e29ca58d714a"
)
EXPECTED_STAGE_MANIFEST_BYTE_COUNT = 17_825
EXPECTED_STAGE_MANIFEST_SHA256 = "84710197aa93a21b43f4bb3c2016889f54dcc3e39ab4448cd89f7b4597004ac4"
MAX_CONTRACT_BYTES = 131_072

SAFE_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z")
SAFE_FILENAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,245}\Z")
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
NORMALIZE_NAME_RE = re.compile(r"[-_.]+")
MAX_STAGE_ARTIFACT_COUNT = 512
MAX_STAGE_TOTAL_ARTIFACT_BYTES = 16 * 1024 * 1024 * 1024
ALLOWED_STAGE_HTTPS_HOSTS = (
    "download-r2.pytorch.org",
    "download.pytorch.org",
    "files.pythonhosted.org",
    "github.com",
    "objects.githubusercontent.com",
    "raw.githubusercontent.com",
    "release-assets.githubusercontent.com",
)
ALLOWED_METADATA_HTTPS_HOSTS = ("download.pytorch.org", "pypi.org")
ALLOWED_PLATFORM_TAGS = {"manylinux2014_x86_64", "manylinux_2_17_x86_64"}

EXPECTED_TOP_LEVEL_KEYS = {
    "admission",
    "artifact_bundle_projection",
    "distribution_closure",
    "equivalence_and_claim_boundary",
    "formal_eligible",
    "future_runtime_receipt_contract",
    "host_compatibility_diagnostic",
    "lock_id",
    "project_resolution_authority",
    "publisher_artifacts",
    "research_execution_authorized",
    "schema_version",
    "scope",
    "status",
    "target_platform",
    "wheel_tag_policy",
}

EXPECTED_PROJECT_RESOLUTION_AUTHORITY = {
    "pyproject_relative_path": "pyproject.toml",
    "pyproject_raw_byte_count": 953,
    "pyproject_raw_sha256": "78fe161af28bcbe9c7ed1cdcd4f92942e0854ef6f39ba09166585d29da87448a",
    "base_requirement_declarations": [
        "cryptography>=46.0,<47",
        "numpy>=2.0,<3",
        "scipy>=1.13,<2",
        "pandas>=2.2,<3",
        "pyarrow>=17,<24",
        "pydantic>=2.8,<3",
        "PyYAML>=6.0.2,<7",
        "ruamel.yaml>=0.18.16,<0.19",
    ],
    "requested_optional_extras": ["pinn"],
    "optional_extra_requirement_declarations": {"pinn": ["torch>=2.6,<3"]},
    "operational_requirement_declarations": [
        {
            "requirement": "threadpoolctl==3.6.0",
            "scientific_runtime_purpose": (
                "post_import_thread_pool_identity_and_thread_count_readback"
            ),
        }
    ],
    "runtime_import_source_relative_path": "src/cascade_pinn/sumo/run_evidence_v05.py",
    "runtime_import_source_raw_byte_count": 109_023,
    "runtime_import_source_raw_sha256": (
        "6cae927e6093a8dcfd73f9392fa8b372acc2d53fd74278cc0862183001aadc8b"
    ),
    "required_runtime_import_statement": "from ruamel.yaml import YAML",
    "cryptography_runtime_import_source_relative_path": (
        "src/cascade_pinn/sumo/test_only_signed_journal_v01.py"
    ),
    "cryptography_runtime_import_source_raw_byte_count": 33_451,
    "cryptography_runtime_import_source_raw_sha256": (
        "502573610461090f020a51ec3de2e4538adbf54184292adc01dbb1722fdcbba2"
    ),
    "required_cryptography_import_statements": [
        "from cryptography.exceptions import InvalidSignature",
        "from cryptography.hazmat.primitives import serialization",
        "from cryptography.hazmat.primitives.asymmetric.ed25519 import (",
    ],
    "current_project_binding_verified_by_repository_cli": True,
}

EXPECTED_FROZEN_ROOT_REQUIREMENTS = [
    "cryptography==46.0.7",
    "numpy==2.0.2",
    "scipy==1.13.1",
    "pandas==2.2.3",
    "pyarrow==17.0.0",
    "pydantic==2.10.6",
    "PyYAML==6.0.2",
    "ruamel.yaml==0.18.17",
    "threadpoolctl==3.6.0",
    (
        "torch @ https://download.pytorch.org/whl/cu118/"
        "torch-2.6.0%2Bcu118-cp311-cp311-linux_x86_64.whl#"
        "sha256=3e73419aab6dbcd888a3cc6a00d1f52f5950d918d7289ea6aeae751346613edc"
    ),
]

EXPECTED_DEPENDENCY_EDGES = [
    {"dependency": "annotated-types", "required_by": "pydantic"},
    {"dependency": "cffi", "required_by": "cryptography"},
    {"dependency": "filelock", "required_by": "torch"},
    {"dependency": "fsspec", "required_by": "torch"},
    {"dependency": "jinja2", "required_by": "torch"},
    {"dependency": "markupsafe", "required_by": "jinja2"},
    {"dependency": "mpmath", "required_by": "sympy"},
    {"dependency": "networkx", "required_by": "torch"},
    {"dependency": "numpy", "required_by": "pandas"},
    {"dependency": "numpy", "required_by": "pyarrow"},
    {"dependency": "numpy", "required_by": "scipy"},
    {"dependency": "nvidia-cublas-cu11", "required_by": "nvidia-cudnn-cu11"},
    {"dependency": "nvidia-cublas-cu11", "required_by": "nvidia-cusolver-cu11"},
    {"dependency": "nvidia-cublas-cu11", "required_by": "torch"},
    {"dependency": "nvidia-cuda-cupti-cu11", "required_by": "torch"},
    {"dependency": "nvidia-cuda-nvrtc-cu11", "required_by": "torch"},
    {"dependency": "nvidia-cuda-runtime-cu11", "required_by": "torch"},
    {"dependency": "nvidia-cudnn-cu11", "required_by": "torch"},
    {"dependency": "nvidia-cufft-cu11", "required_by": "torch"},
    {"dependency": "nvidia-curand-cu11", "required_by": "torch"},
    {"dependency": "nvidia-cusolver-cu11", "required_by": "torch"},
    {"dependency": "nvidia-cusparse-cu11", "required_by": "torch"},
    {"dependency": "nvidia-nccl-cu11", "required_by": "torch"},
    {"dependency": "nvidia-nvtx-cu11", "required_by": "torch"},
    {"dependency": "pycparser", "required_by": "cffi"},
    {"dependency": "pydantic-core", "required_by": "pydantic"},
    {"dependency": "python-dateutil", "required_by": "pandas"},
    {"dependency": "pytz", "required_by": "pandas"},
    {"dependency": "ruamel-yaml-clib", "required_by": "ruamel-yaml"},
    {"dependency": "six", "required_by": "python-dateutil"},
    {"dependency": "sympy", "required_by": "torch"},
    {"dependency": "triton", "required_by": "torch"},
    {"dependency": "typing-extensions", "required_by": "pydantic"},
    {"dependency": "typing-extensions", "required_by": "pydantic-core"},
    {"dependency": "typing-extensions", "required_by": "torch"},
    {"dependency": "tzdata", "required_by": "pandas"},
]

EXPECTED_DISTRIBUTIONS = {
    "annotated-types": "0.8.0",
    "cffi": "2.1.1",
    "cryptography": "46.0.7",
    "filelock": "3.32.4",
    "fsspec": "2026.7.0",
    "jinja2": "3.1.6",
    "markupsafe": "3.0.3",
    "mpmath": "1.3.0",
    "networkx": "3.6.1",
    "numpy": "2.0.2",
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
    "pandas": "2.2.3",
    "pyarrow": "17.0.0",
    "pycparser": "3.0",
    "pydantic": "2.10.6",
    "pydantic-core": "2.27.2",
    "python-dateutil": "2.9.0.post0",
    "pytz": "2026.3.post1",
    "pyyaml": "6.0.2",
    "ruamel-yaml": "0.18.17",
    "ruamel-yaml-clib": "0.2.15",
    "scipy": "1.13.1",
    "six": "1.17.0",
    "sympy": "1.13.1",
    "threadpoolctl": "3.6.0",
    "torch": "2.6.0+cu118",
    "triton": "3.2.0",
    "typing-extensions": "4.16.0",
    "tzdata": "2026.3",
}

EXPECTED_CPYTHON = {
    "artifact_id": "artifact-000-cpython",
    "role": "portable_cpython_interpreter_archive",
    "version": "3.11.15+20260807",
    "filename": ("cpython-3.11.15+20260807-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz"),
    "size_bytes": 30_939_767,
    "sha256": "69dfac9d0f15a0b9281a38486f212cbf76421609228c184dc0d34a0533d57ba6",
    "url": (
        "https://github.com/astral-sh/python-build-standalone/releases/download/20260807/"
        "cpython-3.11.15%2B20260807-x86_64-unknown-linux-gnu-"
        "install_only_stripped.tar.gz"
    ),
    "source_kind": "GITHUB_RELEASE_ARCHIVE",
    "publisher": "astral-sh/python-build-standalone",
    "publisher_claimed_minimum_glibc": "2.17",
    "host_elf_load_receipt_gpu1_sha256": None,
    "host_elf_load_receipt_gpu2_sha256": None,
    "host_elf_load_status": "NOT_RUN",
}

EXPECTED_UV = {
    "artifact_id": "artifact-001-uv",
    "role": "offline_installer_bootstrap_archive_not_executed_by_staging",
    "version": "0.12.7",
    "filename": "uv-x86_64-unknown-linux-gnu.tar.gz",
    "size_bytes": 19_419_908,
    "sha256": "788f18abea7c5f55d6216e4f5613fd89d4d59b631efeec117b2b07fe72f1da21",
    "url": (
        "https://github.com/astral-sh/uv/releases/download/0.12.7/"
        "uv-x86_64-unknown-linux-gnu.tar.gz"
    ),
    "source_kind": "GITHUB_RELEASE_ARCHIVE",
    "host_elf_load_receipt_gpu1_sha256": None,
    "host_elf_load_receipt_gpu2_sha256": None,
    "host_elf_load_status": "NOT_RUN",
}

EXPECTED_SUMO = {
    "artifact_id": "artifact-090-eclipse-sumo",
    "role": "isolated_sumo_target_wheel_not_counted_in_scientific_venv_closure",
    "project": "eclipse-sumo",
    "version": "1.25.0",
    "filename": ("eclipse_sumo-1.25.0-py2.py3-none-manylinux_2_17_x86_64.manylinux2014_x86_64.whl"),
    "size_bytes": 105_816_894,
    "sha256": "57bee7cd36f9859e20e2143ca67163f7aa4e8fd36f73b078af8a3b443d4845b3",
    "url": (
        "https://files.pythonhosted.org/packages/a3/b7/"
        "e802b6090820d356402a3104690fbcdf38cc111293854edea174300240f3/"
        "eclipse_sumo-1.25.0-py2.py3-none-manylinux_2_17_x86_64."
        "manylinux2014_x86_64.whl"
    ),
    "source_kind": "PYPI_WHEEL",
    "official_metadata_url": "https://pypi.org/pypi/eclipse-sumo/1.25.0/json",
    "packagetype": "bdist_wheel",
    "compatibility_class": "UNIVERSAL_PYTHON_MANYLINUX_2_17_OR_2014",
}

EXPECTED_BLOCKERS = [
    "CANONICAL_42_ARTIFACT_BUNDLE_NOT_STAGED",
    "CPYTHON_SELECTED_ARCHIVE_HOST_ELF_LOAD_NOT_VERIFIED_ON_GPU1",
    "CPYTHON_SELECTED_ARCHIVE_HOST_ELF_LOAD_NOT_VERIFIED_ON_GPU2",
    "UV_SELECTED_ARCHIVE_HOST_ELF_LOAD_NOT_VERIFIED_ON_GPU1",
    "UV_SELECTED_ARCHIVE_HOST_ELF_LOAD_NOT_VERIFIED_ON_GPU2",
    "GPU1_COMPLETE_INSTALL_RECORD_ELF_MAPPING_IMPORT_AND_CUDA_RECEIPTS_NOT_RUN",
    "GPU2_COMPLETE_INSTALL_RECORD_ELF_MAPPING_IMPORT_AND_CUDA_RECEIPTS_NOT_RUN",
    "SUMO_ZERO_TRAFFIC_TOOL_PROBES_NOT_RUN",
    "CROSS_ROLE_COMMON_USERSPACE_BYTE_COMPARISON_NOT_RUN",
    "SOURCE_COMMIT_INPUT_SEED_AND_NUMERIC_POLICY_NOT_BOUND",
    "TRUSTED_LAUNCHER_AND_SCHEDULER_ALLOCATION_ATTESTATION_UNAVAILABLE",
    "SEVEN_AXIS_RUNTIME_EQUIVALENCE_NOT_ESTABLISHED",
    "REMOTE_PROVISIONING_NOT_PERFORMED",
    "RESEARCH_EXECUTION_NOT_AUTHORIZED",
]

RECORD_KEYS = {
    "artifact_id",
    "compatibility_class",
    "filename",
    "name",
    "official_metadata_url",
    "packagetype",
    "sha256",
    "size_bytes",
    "source_kind",
    "url",
    "version",
}


class PortableRuntimeLockError(ValueError):
    """The portable-runtime contract is malformed, changed, or unsafe."""


def sha256_bytes(raw: bytes) -> str:
    """Return the lowercase SHA-256 of exact bytes."""

    if type(raw) is not bytes:
        raise TypeError("raw must be exact bytes")
    return hashlib.sha256(raw).hexdigest()


def canonical_json_bytes(value: Any) -> bytes:
    """Serialize one value using the stage bootstrap's canonical JSON profile."""

    try:
        return (
            json.dumps(
                value,
                allow_nan=False,
                ensure_ascii=True,
                separators=(",", ":"),
                sort_keys=True,
            )
            + "\n"
        ).encode("ascii")
    except (TypeError, ValueError) as exc:
        raise PortableRuntimeLockError("value is not canonical-JSON serializable") from exc


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise PortableRuntimeLockError(f"duplicate JSON object key: {key!r}")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise PortableRuntimeLockError(f"non-finite JSON number is forbidden: {value}")


def _reject_float(value: str) -> None:
    raise PortableRuntimeLockError(f"JSON floats are forbidden: {value}")


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise PortableRuntimeLockError(message)


def _exact_keys(value: Any, expected: set[str], name: str) -> dict[str, Any]:
    _require(type(value) is dict and set(value) == expected, f"{name} keys differ")
    return value


def _safe_identifier(value: Any, name: str) -> str:
    _require(
        type(value) is str and SAFE_ID_RE.fullmatch(value) is not None,
        f"{name} is not a safe identifier",
    )
    return value


def _safe_filename(value: Any, name: str) -> str:
    _require(
        type(value) is str and SAFE_FILENAME_RE.fullmatch(value) is not None,
        f"{name} is not a safe filename",
    )
    _require(value not in {".", ".."} and os.path.basename(value) == value, f"{name} differs")
    return value


def _sha256(value: Any, name: str) -> str:
    _require(
        type(value) is str and SHA256_RE.fullmatch(value) is not None,
        f"{name} is not lowercase SHA-256",
    )
    return value


def _positive_int(value: Any, name: str) -> int:
    _require(type(value) is int and value > 0, f"{name} must be a positive integer")
    return value


def _validate_https_url(
    value: Any,
    *,
    allowed_hosts: tuple[str, ...],
    expected_filename: str | None,
    expected_sha256: str | None,
    name: str,
) -> str:
    _require(
        type(value) is str and value and value == value.strip(),
        f"{name} must be a trimmed HTTPS URL",
    )
    parsed = urllib.parse.urlsplit(value)
    _require(
        parsed.scheme == "https" and parsed.hostname in allowed_hosts,
        f"{name} uses a forbidden scheme or host",
    )
    _require(
        parsed.username is None
        and parsed.password is None
        and parsed.port is None
        and not parsed.query,
        f"{name} embeds authority material, a port, or a query",
    )
    if expected_sha256 is None:
        _require(not parsed.fragment, f"{name} contains a fragment")
    else:
        _require(
            not parsed.fragment or parsed.fragment == f"sha256={expected_sha256}",
            f"{name} contains a nonbinding fragment",
        )
    if expected_filename is not None:
        observed = urllib.parse.unquote(parsed.path.rsplit("/", 1)[-1])
        _require(observed == expected_filename, f"{name} basename differs from filename")
    return value


def normalize_distribution_name(value: str) -> str:
    """Apply the PyPA distribution-name comparison normalization."""

    return NORMALIZE_NAME_RE.sub("-", value).lower()


def validate_wheel_compatibility(filename: str, sha256: str) -> str:
    """Return the accepted compatibility class or reject the wheel tag set.

    Wheel platform components separated by dots are alternatives.  A wheel is
    portable here when at least one declared platform tag intersects the
    manylinux2014/manylinux_2_17 allow-set.  Therefore the selected MarkupSafe
    multi-tag wheel is accepted, while a manylinux_2_28-only wheel is rejected.
    """

    _safe_filename(filename, "wheel filename")
    _sha256(sha256, "wheel SHA-256")
    _require(filename.endswith(".whl"), "sdist or non-wheel artifact is forbidden")
    parts = filename[:-4].rsplit("-", 3)
    _require(len(parts) == 4 and parts[0], "wheel filename tag tuple is malformed")
    python_tag, abi_tag, platform_tag = parts[1:]

    if (python_tag, abi_tag, platform_tag) in {
        ("py3", "none", "any"),
        ("py2.py3", "none", "any"),
    }:
        return "PURE_PYTHON_ANY"

    torch_filename = "torch-2.6.0+cu118-cp311-cp311-linux_x86_64.whl"
    torch_sha256 = "3e73419aab6dbcd888a3cc6a00d1f52f5950d918d7289ea6aeae751346613edc"
    if filename == torch_filename:
        _require(sha256 == torch_sha256, "legacy Torch tag requires its exact frozen SHA-256")
        return "EXACT_TORCH_LEGACY_LINUX_X86_64_EXCEPTION"

    cryptography_filename = (
        "cryptography-46.0.7-cp311-abi3-"
        "manylinux2014_x86_64.manylinux_2_17_x86_64.whl"
    )
    cryptography_sha256 = (
        "5ad9ef796328c5e3c4ceed237a183f5d41d21150f972455a9d926593a1dcb308"
    )
    if filename == cryptography_filename:
        _require(
            sha256 == cryptography_sha256,
            "cryptography abi3 tag requires its exact frozen SHA-256",
        )
        return "EXACT_CRYPTOGRAPHY_CP311_ABI3_MANYLINUX217_EXCEPTION"

    platform_tags = set(platform_tag.split("."))
    allowed_intersection = platform_tags & ALLOWED_PLATFORM_TAGS
    _require(
        bool(allowed_intersection),
        "wheel has no manylinux2014 or manylinux_2_17 compatible platform tag",
    )

    if python_tag == "cp311" and abi_tag == "cp311":
        return "CP311_ALLOWED_PLATFORM_TAG_INTERSECTION"
    if python_tag == "py3" and abi_tag == "none":
        return "PY3_NVIDIA_MANYLINUX2014"
    if python_tag == "py2.py3" and abi_tag == "none":
        return "UNIVERSAL_PYTHON_MANYLINUX_2_17_OR_2014"
    raise PortableRuntimeLockError("wheel Python or ABI tag is incompatible with CPython 3.11")


def _validate_artifact_url_record(record: Mapping[str, Any], name: str) -> None:
    _safe_identifier(record["artifact_id"], f"{name} artifact id")
    filename = _safe_filename(record["filename"], f"{name} filename")
    digest = _sha256(record["sha256"], f"{name} SHA-256")
    _positive_int(record["size_bytes"], f"{name} size")
    _safe_identifier(record["source_kind"], f"{name} source kind")
    _validate_https_url(
        record["url"],
        allowed_hosts=ALLOWED_STAGE_HTTPS_HOSTS,
        expected_filename=filename,
        expected_sha256=digest,
        name=f"{name} URL",
    )


def _validate_distribution_records(closure: Any) -> list[dict[str, Any]]:
    closure = _exact_keys(
        closure,
        {
            "canonical_record_set_sha256",
            "ordering",
            "record_count",
            "record_schema",
            "records",
            "resolver_evidence",
        },
        "distribution closure",
    )
    _require(closure["record_count"] == 39, "distribution record count declaration differs")
    _require(
        closure["ordering"] == "NORMALIZED_DISTRIBUTION_NAME_ASCENDING",
        "distribution ordering policy differs",
    )
    _require(
        closure["record_schema"]
        == (
            "name_version_filename_size_sha256_url_source_kind_metadata_url_"
            "packagetype_compatibility_class_artifact_id"
        ),
        "distribution record schema differs",
    )
    resolver = _exact_keys(
        closure["resolver_evidence"],
        {
            "additional_index",
            "canonical_dependency_edge_projection_sha256",
            "canonical_resolved_name_version_projection_sha256",
            "canonical_root_requirement_set_sha256",
            "default_index",
            "dependency_edges",
            "frozen_root_requirements",
            "index_resolution_is_not_artifact_source_authority",
            "index_strategy",
            "only_binary",
            "python_implementation",
            "python_platform",
            "python_version_exact",
            "resolution_command_projection_sha256",
            "resolution_status",
            "resolved_distribution_count",
            "resolved_runtime_import_additions",
            "resolver",
            "resolver_execution_identity_status",
            "resolver_version_exact",
            "root_selection_policy",
            "ruamel_yaml_requires_dist_for_target",
            "sdists_allowed",
        },
        "resolver evidence",
    )
    _require(resolver["resolver"] == "uv", "resolver differs")
    _require(resolver["resolver_version_exact"] == "0.12.7", "resolver version differs")
    _require(
        resolver["resolver_execution_identity_status"]
        == "VERSION_AND_TARGET_ONLY_LOCAL_RESOLUTION_BINARY_NOT_HASH_ATTESTED",
        "resolver execution-identity boundary differs",
    )
    _require(
        resolver["python_version_exact"] == "3.11"
        and resolver["python_implementation"] == "CPython"
        and resolver["python_platform"] == "x86_64-manylinux_2_17",
        "resolver target differs",
    )
    _require(
        resolver["only_binary"] == ":all:" and resolver["sdists_allowed"] is False,
        "resolver binary-only policy differs",
    )
    _require(
        resolver["default_index"] == "https://pypi.org/simple"
        and resolver["additional_index"] is None
        and resolver["index_strategy"] == "first-index"
        and resolver["index_resolution_is_not_artifact_source_authority"] is True,
        "resolver index policy differs",
    )
    _require(
        resolver["root_selection_policy"]
        == "EXACT_PINS_WITH_HASHED_DIRECT_TORCH_URL_WITHIN_CURRENT_PROJECT_RANGES",
        "resolver root-selection boundary differs",
    )
    _require(
        resolver["frozen_root_requirements"] == EXPECTED_FROZEN_ROOT_REQUIREMENTS,
        "resolver root requirements differ",
    )
    _require(
        sha256_bytes(canonical_json_bytes(resolver["frozen_root_requirements"]))
        == resolver["canonical_root_requirement_set_sha256"]
        == "122f254062584e5ec5d646ac36cbebd86625d55429a6b84b1c7e18a3998eca15",
        "resolver root-requirement projection differs",
    )
    command_projection = {
        "additional_index": resolver["additional_index"],
        "default_index": resolver["default_index"],
        "index_strategy": resolver["index_strategy"],
        "only_binary": resolver["only_binary"],
        "python_implementation": resolver["python_implementation"],
        "python_platform": resolver["python_platform"],
        "python_version": resolver["python_version_exact"],
        "resolver": resolver["resolver"],
        "resolver_version": resolver["resolver_version_exact"],
    }
    _require(
        sha256_bytes(canonical_json_bytes(command_projection))
        == resolver["resolution_command_projection_sha256"]
        == "1c1c94859353c4d1d3cf55c6fed4980e8a6154d717e75ce2ac77812b1a6e42d4",
        "resolver command projection differs",
    )
    _require(
        resolver["dependency_edges"] == EXPECTED_DEPENDENCY_EDGES,
        "resolver dependency edges differ",
    )
    _require(
        sha256_bytes(canonical_json_bytes(resolver["dependency_edges"]))
        == resolver["canonical_dependency_edge_projection_sha256"]
        == "7711680b2cc71e6fffb29201534ae3868bc9ca1e4fa220aba3399cbc1d13b04e",
        "resolver dependency-edge projection differs",
    )
    _require(
        resolver["resolved_distribution_count"] == 39,
        "resolver distribution count differs",
    )
    _require(
        resolver["resolved_runtime_import_additions"]
        == {
            "cffi": "2.1.1",
            "cryptography": "46.0.7",
            "pycparser": "3.0",
            "ruamel-yaml": "0.18.17",
            "ruamel-yaml-clib": "0.2.15",
        },
        "resolver runtime-import additions differ",
    )
    _require(
        resolver["ruamel_yaml_requires_dist_for_target"]
        == (
            'ruamel.yaml.clib>=0.2.15; platform_python_implementation == "CPython" '
            'and python_version < "3.15"'
        ),
        "ruamel target dependency differs",
    )
    _require(
        resolver["resolution_status"]
        == "PASS_FULL_39_NAME_VERSION_METADATA_RESOLUTION_NO_WHEEL_PAYLOAD_INSTALL",
        "resolver status differs",
    )
    records = closure["records"]
    _require(type(records) is list and len(records) == 39, "exactly 39 records are required")

    names: list[str] = []
    artifact_ids: list[str] = []
    filenames: list[str] = []
    name_versions: dict[str, str] = {}
    for index, raw_record in enumerate(records):
        record = _exact_keys(raw_record, RECORD_KEYS, f"distribution record {index}")
        name = record["name"]
        _require(
            type(name) is str and name == normalize_distribution_name(name),
            f"distribution record {index} name is not normalized",
        )
        _require(type(record["version"]) is str and record["version"], "version differs")
        _require(record["packagetype"] == "bdist_wheel", f"{name} is not a wheel")
        _require(
            record["source_kind"] == ("PYTORCH_CU118_WHEEL" if name == "torch" else "PYPI_WHEEL"),
            f"{name} source kind differs",
        )
        _validate_artifact_url_record(record, name)
        observed_class = validate_wheel_compatibility(record["filename"], record["sha256"])
        _require(observed_class == record["compatibility_class"], f"{name} class differs")
        _validate_https_url(
            record["official_metadata_url"],
            allowed_hosts=ALLOWED_METADATA_HTTPS_HOSTS,
            expected_filename=None,
            expected_sha256=None,
            name=f"{name} metadata URL",
        )
        names.append(name)
        artifact_ids.append(record["artifact_id"])
        filenames.append(record["filename"])
        name_versions[name] = record["version"]

    _require(names == sorted(names) and len(names) == len(set(names)), "names differ")
    _require(artifact_ids == sorted(artifact_ids), "distribution artifact ids are not sorted")
    _require(len(artifact_ids) == len(set(artifact_ids)), "artifact id is duplicated")
    _require(len(filenames) == len(set(filenames)), "wheel filename is duplicated")
    _require(name_versions == EXPECTED_DISTRIBUTIONS, "distribution name/version closure differs")
    resolved_projection = [
        {"name": record["name"], "version": record["version"]} for record in records
    ]
    _require(
        sha256_bytes(canonical_json_bytes(resolved_projection))
        == resolver["canonical_resolved_name_version_projection_sha256"]
        == "3bc8aa33e2c7e2a40162d1c6327a87a654f56b87c71d2ed5758e10993ec1424a",
        "resolver name/version projection differs from the frozen records",
    )

    record_digest = sha256_bytes(canonical_json_bytes(records))
    _require(
        record_digest == EXPECTED_DISTRIBUTION_RECORD_SET_SHA256,
        "distribution artifact record bytes differ from the frozen set",
    )
    _require(
        closure["canonical_record_set_sha256"] == record_digest,
        "declared distribution record digest differs",
    )
    return records


def _stage_artifact(record: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "artifact_id": record["artifact_id"],
        "filename": record["filename"],
        "sha256": record["sha256"],
        "size_bytes": record["size_bytes"],
        "source_kind": record["source_kind"],
        "url": record["url"],
    }


def build_stage_manifest(contract: Mapping[str, Any]) -> dict[str, Any]:
    """Project one complete 42-artifact manifest without any I/O."""

    publisher = contract["publisher_artifacts"]
    artifacts = [_stage_artifact(publisher["cpython"]), _stage_artifact(publisher["uv"])]
    artifacts.extend(
        _stage_artifact(record) for record in contract["distribution_closure"]["records"]
    )
    artifacts.append(_stage_artifact(publisher["eclipse_sumo"]))
    artifacts.sort(key=lambda record: record["artifact_id"])
    projection = contract["artifact_bundle_projection"]
    return {
        "artifacts": artifacts,
        "bundle_id": projection["bundle_id"],
        "execution_policy": projection["execution_policy"],
        "network_policy": projection["network_policy"],
        "schema_version": projection["manifest_schema_version"],
    }


def validate_stage_manifest(manifest: Any) -> dict[str, Any]:
    """Validate the exact stage-bootstrap schema without downloading bytes."""

    manifest = _exact_keys(
        manifest,
        {"artifacts", "bundle_id", "execution_policy", "network_policy", "schema_version"},
        "stage manifest",
    )
    _require(manifest["schema_version"] == "LOCKED_ARTIFACT_BUNDLE-v0.1", "schema differs")
    _require(manifest["bundle_id"] == "common_linux_portable_runtime_v0.2.1", "bundle differs")
    _require(
        manifest["network_policy"]
        == {
            "allowed_https_hosts": list(ALLOWED_STAGE_HTTPS_HOSTS),
            "redirect_policy": "FINAL_HOST_MUST_REMAIN_ALLOWLISTED",
            "url_credentials_forbidden": True,
        },
        "stage network policy differs",
    )
    _require(
        manifest["execution_policy"]
        == {
            "artifact_execution_allowed": False,
            "artifact_unpacking_allowed": False,
            "pinn_training_allowed": False,
            "sumo_traffic_process_allowed": False,
            "traci_connection_allowed": False,
        },
        "stage execution policy differs",
    )
    artifacts = manifest["artifacts"]
    _require(type(artifacts) is list and len(artifacts) == 42, "42 artifacts are required")
    _require(
        len(artifacts) <= MAX_STAGE_ARTIFACT_COUNT,
        "stage artifact count exceeds the bootstrap bound",
    )
    ids: list[str] = []
    filenames: list[str] = []
    total_size_bytes = 0
    for index, record in enumerate(artifacts):
        record = _exact_keys(
            record,
            {"artifact_id", "filename", "sha256", "size_bytes", "source_kind", "url"},
            f"stage artifact {index}",
        )
        _validate_artifact_url_record(record, f"stage artifact {index}")
        total_size_bytes += record["size_bytes"]
        _require(
            total_size_bytes <= MAX_STAGE_TOTAL_ARTIFACT_BYTES,
            "stage total artifact byte count exceeds the bootstrap bound",
        )
        ids.append(record["artifact_id"])
        filenames.append(record["filename"])
    _require(ids == sorted(ids) and len(ids) == len(set(ids)), "stage artifact ids differ")
    _require(len(filenames) == len(set(filenames)), "stage artifact filename is duplicated")
    return manifest


def _validate_projection(contract: Mapping[str, Any]) -> dict[str, Any]:
    projection = _exact_keys(
        contract["artifact_bundle_projection"],
        {
            "artifact_count",
            "artifact_id_order",
            "artifact_sources",
            "bundle_id",
            "canonical_manifest_byte_count",
            "canonical_manifest_sha256",
            "compatible_stage_script",
            "execution_policy",
            "manifest_schema_version",
            "materialization_interface",
            "network_policy",
        },
        "artifact bundle projection",
    )
    _require(
        projection["compatible_stage_script"]
        == "scripts/remote/stage_locked_artifact_bundle_v01.py",
        "stage script path differs",
    )
    _require(projection["artifact_count"] == 42, "projected artifact count differs")
    _require(
        projection["artifact_sources"]
        == [
            "publisher_artifacts.cpython",
            "publisher_artifacts.uv",
            "distribution_closure.records",
            "publisher_artifacts.eclipse_sumo",
        ],
        "artifact source projection differs",
    )
    _require(projection["artifact_id_order"] == "LEXICOGRAPHIC_ASCENDING", "order differs")
    _require(
        projection["materialization_interface"]
        == "verify_common_linux_portable_runtime_v02.py --repo REPOSITORY --emit-stage-manifest",
        "manifest materialization interface differs",
    )
    manifest = validate_stage_manifest(build_stage_manifest(contract))
    manifest_raw = canonical_json_bytes(manifest)
    observed_digest = sha256_bytes(manifest_raw)
    _require(
        len(manifest_raw) == EXPECTED_STAGE_MANIFEST_BYTE_COUNT,
        "canonical stage manifest byte count differs",
    )
    _require(observed_digest == EXPECTED_STAGE_MANIFEST_SHA256, "stage manifest bytes differ")
    _require(
        projection["canonical_manifest_byte_count"] == len(manifest_raw),
        "declared stage manifest byte count differs",
    )
    _require(
        projection["canonical_manifest_sha256"] == observed_digest,
        "declared stage manifest SHA-256 differs",
    )
    return manifest


def _validate_nonexecution_boundaries(contract: Mapping[str, Any]) -> None:
    scope = _exact_keys(
        contract["scope"],
        {
            "artifact_download_or_staging_performed",
            "artifact_unpacking_or_execution_performed",
            "contains_endpoint_account_credential_or_raw_device_identifier",
            "domain",
            "host_roles",
            "modifies_or_promotes_v0_1_locks",
            "purpose",
            "remote_connection_performed",
            "submission_material",
            "sumo_traffic_or_pinn_training_performed",
        },
        "scope",
    )
    _require(scope["domain"] == "urban_road_traffic_network_simulation_and_pinn", "domain differs")
    _require(
        scope["purpose"]
        == "cross_role_portable_userspace_artifact_contract_and_future_receipt_boundary",
        "purpose differs",
    )
    _require(scope["host_roles"] == ["GPU1", "GPU2"], "host role scope differs")
    for key in (
        "remote_connection_performed",
        "artifact_download_or_staging_performed",
        "artifact_unpacking_or_execution_performed",
        "sumo_traffic_or_pinn_training_performed",
        "contains_endpoint_account_credential_or_raw_device_identifier",
        "modifies_or_promotes_v0_1_locks",
    ):
        _require(scope[key] is False, f"scope boundary {key} differs")
    _require(scope["submission_material"] is False, "submission boundary differs")

    receipts = _exact_keys(
        contract["future_runtime_receipt_contract"],
        {
            "artifact_staging_receipt_gpu1_sha256",
            "artifact_staging_receipt_gpu2_sha256",
            "complete_tree_receipt_gpu1_sha256",
            "complete_tree_receipt_gpu2_sha256",
            "cpython_elf_and_loader_receipt_gpu1_sha256",
            "cpython_elf_and_loader_receipt_gpu2_sha256",
            "cross_role_userspace_comparison_sha256",
            "cuda_driver_allocation_probe_gpu1_sha256",
            "cuda_driver_allocation_probe_gpu2_sha256",
            "dynamic_loaded_mapping_gpu1_sha256",
            "dynamic_loaded_mapping_gpu2_sha256",
            "import_version_and_origin_gpu1_sha256",
            "import_version_and_origin_gpu2_sha256",
            "static_elf_closure_gpu1_sha256",
            "static_elf_closure_gpu2_sha256",
            "status",
            "sumo_tools_no_traffic_probe_gpu1_sha256",
            "sumo_tools_no_traffic_probe_gpu2_sha256",
            "current_draft_unpacking_or_execution_authorized",
            "diagnostic_sequence",
            "future_controlled_static_unpack_after_hash_verification_allowed",
            "locked_cpython_execution_before_static_closure_pass_allowed",
            "locked_cpython_load_import_probe_after_static_closure_pass_requires_separate_authority",
            "research_execution_traffic_training_or_scientific_claim_allowed",
            "wheel_install_record_replay_gpu1_sha256",
            "wheel_install_record_replay_gpu2_sha256",
        },
        "future runtime receipt contract",
    )
    _require(receipts["status"] == "NOT_RUN", "future receipts are not NOT_RUN")
    _require(
        receipts["current_draft_unpacking_or_execution_authorized"] is False,
        "current draft authorizes unpacking or execution",
    )
    _require(
        receipts["future_controlled_static_unpack_after_hash_verification_allowed"] is True,
        "future static unpack diagnostic is not represented",
    )
    _require(
        receipts["locked_cpython_execution_before_static_closure_pass_allowed"] is False,
        "locked CPython can execute before static closure passes",
    )
    _require(
        receipts[
            "locked_cpython_load_import_probe_after_static_closure_pass_requires_separate_authority"
        ]
        is True,
        "post-static load/import probe authority boundary differs",
    )
    _require(
        receipts["research_execution_traffic_training_or_scientific_claim_allowed"] is False,
        "future diagnostic boundary authorizes scientific execution",
    )
    _require(
        receipts["diagnostic_sequence"]
        == [
            "STAGE_AND_VERIFY_HASHES_WITHOUT_UNPACKING",
            "CONTROLLED_STATIC_UNPACK_WITHOUT_EXECUTION",
            "STATIC_ARCHIVE_TREE_AND_ELF_CLOSURE_SCAN",
            "ONLY_AFTER_STATIC_CLOSURE_PASS_EXECUTE_LOCKED_CPYTHON_LOAD_IMPORT_PROBE",
            "CAPTURE_DYNAMIC_LOADER_MAPPING_AND_IMPORT_ORIGIN_RECEIPTS",
            "EVALUATE_RUNTIME_ADMISSION_WITHOUT_TRAFFIC_OR_TRAINING",
        ],
        "future diagnostic sequence differs",
    )
    for key, value in receipts.items():
        if key.endswith("_sha256"):
            _require(value is None, f"unobserved future receipt {key} is non-null")

    admission = _exact_keys(
        contract["admission"],
        {
            "blockers",
            "decision",
            "fail_closed",
            "formal_eligible",
            "future_promotion_requires_new_versioned_receipt_lock",
            "in_place_status_promotion_allowed",
            "research_execution_authorized",
        },
        "admission",
    )
    _require(admission["decision"] == "HOLD", "admission is not HOLD")
    _require(admission["formal_eligible"] is False, "admission claims formal eligibility")
    _require(
        admission["research_execution_authorized"] is False,
        "admission authorizes research execution",
    )
    _require(admission["fail_closed"] is True, "admission is not fail-closed")
    _require(
        admission["future_promotion_requires_new_versioned_receipt_lock"] is True,
        "future promotion boundary differs",
    )
    _require(
        admission["in_place_status_promotion_allowed"] is False,
        "in-place status promotion is allowed",
    )
    _require(admission["blockers"] == EXPECTED_BLOCKERS, "admission blockers differ")

    boundary = _exact_keys(
        contract["equivalence_and_claim_boundary"],
        {
            "common_userspace_candidate_definition",
            "common_userspace_candidate_established_now",
            "common_userspace_implies_seven_axis_runtime_equivalence",
            "cross_host_use_before_seven_axis_equality",
            "historically_observed_cpu_microcode_versions_differ",
            "historically_observed_driver_versions_differ",
            "historically_observed_glibc_versions_differ",
            "historically_observed_kernel_versions_differ",
            "pool_as_interchangeable_replicates_allowed",
            "same_host_repeatability_required_before_cross_host_scientific_comparison",
            "seven_axis_runtime_equivalence_requires_separate_observed_equality",
            "wall_clock_claim_requires_separate_exclusive_resource_clock_power_thermal_and_load_evidence",
        },
        "equivalence and claim boundary",
    )
    _require(
        boundary["common_userspace_candidate_definition"]
        == "SAME_LOCKED_CPYTHON_UV_39_WHEELS_SUMO_BYTES_AND_FUTURE_INSTALLED_TREE_RECEIPTS",
        "common userspace definition differs",
    )
    _require(
        boundary["common_userspace_candidate_established_now"] is False,
        "common userspace is prematurely claimed",
    )
    _require(
        boundary["common_userspace_implies_seven_axis_runtime_equivalence"] is False,
        "userspace is incorrectly equated with seven-axis equivalence",
    )
    _require(boundary["pool_as_interchangeable_replicates_allowed"] is False, "pooling allowed")
    _require(
        boundary["seven_axis_runtime_equivalence_requires_separate_observed_equality"] is True,
        "seven-axis equality boundary differs",
    )
    _require(
        boundary["cross_host_use_before_seven_axis_equality"]
        == "PREDECLARED_MULTI_AXIS_ROBUSTNESS_ONLY",
        "cross-host use boundary differs",
    )
    _require(
        boundary["same_host_repeatability_required_before_cross_host_scientific_comparison"]
        is True,
        "same-host repeatability boundary differs",
    )
    _require(
        boundary[
            "wall_clock_claim_requires_separate_exclusive_resource_clock_power_thermal_and_load_evidence"
        ]
        is True,
        "wall-clock evidence boundary differs",
    )
    for key in (
        "historically_observed_driver_versions_differ",
        "historically_observed_kernel_versions_differ",
        "historically_observed_glibc_versions_differ",
        "historically_observed_cpu_microcode_versions_differ",
    ):
        _require(boundary[key] is True, f"known heterogeneity flag {key} differs")


def _parse_dotted_version(value: str) -> tuple[int, ...]:
    _require(type(value) is str and value, "version is empty")
    parts = value.split(".")
    _require(all(part.isdecimal() for part in parts), "version is not dotted decimal")
    return tuple(int(part) for part in parts)


def _validate_host_diagnostic(contract: Mapping[str, Any]) -> None:
    diagnostic = _exact_keys(
        contract["host_compatibility_diagnostic"],
        {
            "evidence_class",
            "gpu1",
            "gpu2",
            "publisher_glibc_floor_version_check_only",
            "two_role_runtime_admission_claim_allowed",
            "version_compatibility_is_not_elf_or_runtime_compatibility",
        },
        "host compatibility diagnostic",
    )
    _require(
        diagnostic["evidence_class"]
        == "HISTORICAL_READ_ONLY_VERSION_DIAGNOSTIC_NOT_CURRENT_HOST_ATTESTATION",
        "host evidence class differs",
    )
    _require(diagnostic["publisher_glibc_floor_version_check_only"] is True, "scope differs")
    floor = _parse_dotted_version(contract["target_platform"]["portable_glibc_floor"])
    _require(floor == (2, 17), "portable glibc floor differs")
    expected_hosts = {
        "gpu1": {
            "historically_observed_kernel_release": "5.4",
            "historically_observed_glibc_version": "2.27",
            "historically_observed_system_python_version": "3.6",
            "historically_observed_nvidia_driver_version": "525.116.04",
        },
        "gpu2": {
            "historically_observed_kernel_release": "6.17",
            "historically_observed_glibc_version": "2.39",
            "historically_observed_system_python_version": "3.12",
            "historically_observed_nvidia_driver_version": "535.309.01",
        },
    }
    for role, expected in expected_hosts.items():
        record = _exact_keys(
            diagnostic[role],
            {
                "complete_runtime_receipt_status",
                "glibc_version_meets_publisher_floor_2_17",
                "historically_observed_glibc_version",
                "historically_observed_kernel_release",
                "historically_observed_nvidia_driver_version",
                "historically_observed_system_python_version",
                "selected_artifact_elf_load_verified",
            },
            f"{role} diagnostic",
        )
        expected_version = expected["historically_observed_glibc_version"]
        for key, expected_value in expected.items():
            _require(record[key] == expected_value, f"{role} historical {key} differs")
        _require(
            _parse_dotted_version(expected_version) >= floor
            and record["glibc_version_meets_publisher_floor_2_17"] is True,
            f"{role} does not satisfy the version-only floor check",
        )
        _require(record["selected_artifact_elf_load_verified"] is False, f"{role} ELF claimed")
        _require(record["complete_runtime_receipt_status"] == "NOT_RUN", f"{role} ran")
    _require(
        diagnostic["version_compatibility_is_not_elf_or_runtime_compatibility"] is True,
        "version check is incorrectly promoted",
    )
    _require(
        diagnostic["two_role_runtime_admission_claim_allowed"] is False,
        "two-role runtime is prematurely admitted",
    )


def validate_contract_object(contract: Mapping[str, Any]) -> dict[str, Any]:
    """Validate one already-parsed contract and return its projected manifest."""

    contract = _exact_keys(contract, EXPECTED_TOP_LEVEL_KEYS, "portable runtime contract")
    _require(
        contract["schema_version"] == "COMMON_LINUX_PORTABLE_RUNTIME_LOCK-v0.2.1",
        "contract schema differs",
    )
    _require(
        contract["lock_id"]
        == "urban-road-traffic-common-linux-cp311-manylinux217-torch260-cu118-sumo125-v0.2.1",
        "lock id differs",
    )
    _require(contract["status"] == "DRAFT_BYTES_FROZEN_NOT_STAGED", "status differs")
    _require(contract["formal_eligible"] is False, "formal eligibility must remain false")
    _require(
        contract["research_execution_authorized"] is False,
        "research execution must remain unauthorized",
    )
    project = _exact_keys(
        contract["project_resolution_authority"],
        set(EXPECTED_PROJECT_RESOLUTION_AUTHORITY),
        "project resolution authority",
    )
    _require(
        project == EXPECTED_PROJECT_RESOLUTION_AUTHORITY,
        "project resolution authority differs",
    )

    target = _exact_keys(
        contract["target_platform"],
        {
            "machine_architecture",
            "operating_system",
            "pandas_major_version_max_exclusive",
            "portable_glibc_floor",
            "python_abi",
            "python_implementation",
            "python_semver_exact",
            "sumo_version_exact",
            "torch_cuda_runtime",
            "torch_version_exact",
            "wheel_platform_compatibility_target",
        },
        "target platform",
    )
    _require(
        target
        == {
            "operating_system": "Linux",
            "machine_architecture": "x86_64",
            "portable_glibc_floor": "2.17",
            "python_implementation": "CPython",
            "python_semver_exact": "3.11.15",
            "python_abi": "cp311",
            "wheel_platform_compatibility_target": (
                "manylinux_2_17_x86_64_or_manylinux2014_x86_64"
            ),
            "torch_version_exact": "2.6.0+cu118",
            "torch_cuda_runtime": "11.8",
            "sumo_version_exact": "1.25.0",
            "pandas_major_version_max_exclusive": 3,
        },
        "target platform differs",
    )

    publisher = _exact_keys(
        contract["publisher_artifacts"], {"cpython", "eclipse_sumo", "uv"}, "publishers"
    )
    _require(publisher["cpython"] == EXPECTED_CPYTHON, "CPython artifact differs")
    _require(publisher["uv"] == EXPECTED_UV, "uv artifact differs")
    _require(publisher["eclipse_sumo"] == EXPECTED_SUMO, "SUMO artifact differs")
    _validate_artifact_url_record(publisher["cpython"], "CPython")
    _validate_artifact_url_record(publisher["uv"], "uv")
    _validate_artifact_url_record(publisher["eclipse_sumo"], "SUMO")
    _require(
        validate_wheel_compatibility(EXPECTED_SUMO["filename"], EXPECTED_SUMO["sha256"])
        == EXPECTED_SUMO["compatibility_class"],
        "SUMO wheel compatibility differs",
    )

    policy = _exact_keys(
        contract["wheel_tag_policy"],
        {
            "allowed_linux_platform_tags",
            "cryptography_cp311_abi3_exception",
            "manylinux_2_28_alternative_tag_alongside_allowed_2_17_or_2014",
            "manylinux_2_28_or_higher_only_action",
            "multi_platform_tag_semantics",
            "native_python_abi_required",
            "nvidia_python_tag_allowed",
            "pure_python_tags_allowed",
            "sdists_allowed",
            "torch_legacy_linux_tag_exception",
            "version_compatible_but_filename_tag_incompatible_action",
            "wheel_only",
        },
        "wheel tag policy",
    )
    _require(
        policy["sdists_allowed"] is False and policy["wheel_only"] is True, "wheel-only differs"
    )
    _require(
        policy["pure_python_tags_allowed"] == ["py3-none-any", "py2.py3-none-any"],
        "pure wheel tags differ",
    )
    _require(policy["native_python_abi_required"] == "cp311-cp311", "ABI policy differs")
    _require(
        policy["allowed_linux_platform_tags"] == ["manylinux_2_17_x86_64", "manylinux2014_x86_64"],
        "allowed platform tags differ",
    )
    _require(policy["nvidia_python_tag_allowed"] == "py3-none", "NVIDIA tag differs")
    _require(
        policy["torch_legacy_linux_tag_exception"]
        == {
            "allowed_only_with_exact_frozen_sha256": (
                "3e73419aab6dbcd888a3cc6a00d1f52f5950d918d7289ea6aeae751346613edc"
            ),
            "controlled_static_unpack_without_execution_allowed_after_hash_verification": True,
            "dynamic_load_receipts_required_before_runtime_admission": True,
            "filename_exact": "torch-2.6.0+cu118-cp311-cp311-linux_x86_64.whl",
            "static_elf_closure_pass_required_before_execution": True,
        },
        "Torch legacy tag exception differs",
    )
    _require(
        policy["cryptography_cp311_abi3_exception"]
        == {
            "allowed_only_with_exact_frozen_sha256": (
                "5ad9ef796328c5e3c4ceed237a183f5d41d21150f972455a9d926593a1dcb308"
            ),
            "controlled_static_unpack_without_execution_allowed_after_hash_verification": True,
            "dynamic_load_receipts_required_before_runtime_admission": True,
            "filename_exact": (
                "cryptography-46.0.7-cp311-abi3-"
                "manylinux2014_x86_64.manylinux_2_17_x86_64.whl"
            ),
            "static_elf_closure_pass_required_before_execution": True,
        },
        "cryptography abi3 tag exception differs",
    )
    _require(
        policy["multi_platform_tag_semantics"]
        == "ACCEPT_WHEN_AT_LEAST_ONE_DECLARED_PLATFORM_TAG_INTERSECTS_ALLOWED_LINUX_TAGS",
        "multi-tag semantics differ",
    )
    _require(
        policy["manylinux_2_28_or_higher_only_action"] == "HARD_FAILURE",
        "higher-only platform action differs",
    )
    _require(
        policy["manylinux_2_28_alternative_tag_alongside_allowed_2_17_or_2014"]
        == "ACCEPT_AS_COMPATIBLE_ALTERNATIVE_TAG_SET",
        "allowed alternative-tag semantics differ",
    )
    _require(
        policy["version_compatible_but_filename_tag_incompatible_action"] == "HARD_FAILURE",
        "incompatible filename action differs",
    )

    _validate_distribution_records(contract["distribution_closure"])
    manifest = _validate_projection(contract)
    _validate_nonexecution_boundaries(contract)
    _validate_host_diagnostic(contract)
    return manifest


def _load_strict_json(raw: bytes) -> dict[str, Any]:
    _require(type(raw) is bytes, "contract bytes are required")
    _require(len(raw) <= MAX_CONTRACT_BYTES, "contract exceeds the byte limit")
    _require(not raw.startswith(b"\xef\xbb\xbf") and b"\r" not in raw, "BOM or CR is forbidden")
    try:
        value = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
            parse_float=_reject_float,
        )
    except (UnicodeDecodeError, ValueError) as exc:
        if isinstance(exc, PortableRuntimeLockError):
            raise
        raise PortableRuntimeLockError("contract is not strict UTF-8 JSON") from exc
    _require(type(value) is dict, "contract must be a JSON object")
    return value


def validate_contract_bytes(raw: bytes) -> tuple[dict[str, Any], dict[str, Any]]:
    """Validate exact contract bytes and return the object and stage manifest."""

    _require(len(raw) == EXPECTED_CONTRACT_BYTE_COUNT, "contract byte count differs")
    _require(sha256_bytes(raw) == EXPECTED_CONTRACT_SHA256, "contract raw SHA-256 differs")
    contract = _load_strict_json(raw)
    _require(
        sha256_bytes(canonical_json_bytes(contract)) == EXPECTED_CANONICAL_OBJECT_SHA256,
        "contract canonical object SHA-256 differs",
    )
    manifest = validate_contract_object(contract)
    return contract, manifest


def _read_bound_repository_file(*, repo: Path, relative_path: Path, name: str) -> bytes:
    candidate = repo / relative_path
    _require(candidate.exists() and candidate.is_file(), f"{name} is missing")
    _require(not candidate.is_symlink(), f"{name} must not be a symlink")
    resolved = candidate.resolve(strict=True)
    try:
        resolved.relative_to(repo)
    except ValueError as exc:
        raise PortableRuntimeLockError(f"{name} escapes the repository") from exc
    return resolved.read_bytes()


def validate_contract_file(*, repo: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """Read and validate the fixed contract below one repository root."""

    repo = repo.resolve(strict=True)
    _require(repo.is_dir(), "repository root is not a directory")
    raw = _read_bound_repository_file(
        repo=repo,
        relative_path=CONTRACT_RELATIVE_PATH,
        name="portable runtime contract",
    )
    contract, manifest = validate_contract_bytes(raw)
    authority = contract["project_resolution_authority"]
    pyproject_raw = _read_bound_repository_file(
        repo=repo,
        relative_path=PYPROJECT_RELATIVE_PATH,
        name="bound pyproject.toml",
    )
    _require(
        len(pyproject_raw) == authority["pyproject_raw_byte_count"]
        and sha256_bytes(pyproject_raw) == authority["pyproject_raw_sha256"],
        "bound pyproject.toml bytes differ",
    )
    import_source_raw = _read_bound_repository_file(
        repo=repo,
        relative_path=RUNTIME_IMPORT_SOURCE_RELATIVE_PATH,
        name="bound runtime import source",
    )
    _require(
        len(import_source_raw) == authority["runtime_import_source_raw_byte_count"]
        and sha256_bytes(import_source_raw) == authority["runtime_import_source_raw_sha256"],
        "bound runtime import source bytes differ",
    )
    _require(
        authority["required_runtime_import_statement"].encode("ascii") in import_source_raw,
        "bound runtime import source omits the required ruamel import",
    )
    cryptography_import_source_raw = _read_bound_repository_file(
        repo=repo,
        relative_path=CRYPTOGRAPHY_RUNTIME_IMPORT_SOURCE_RELATIVE_PATH,
        name="bound cryptography runtime import source",
    )
    _require(
        len(cryptography_import_source_raw)
        == authority["cryptography_runtime_import_source_raw_byte_count"]
        and sha256_bytes(cryptography_import_source_raw)
        == authority["cryptography_runtime_import_source_raw_sha256"],
        "bound cryptography runtime import source bytes differ",
    )
    for statement in authority["required_cryptography_import_statements"]:
        _require(
            statement.encode("ascii") in cryptography_import_source_raw,
            "bound cryptography runtime import source omits a required import",
        )
    return contract, manifest


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path("."))
    parser.add_argument(
        "--emit-stage-manifest",
        action="store_true",
        help="write the validated canonical 42-artifact manifest to stdout",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parse_args(argv)
    try:
        contract, manifest = validate_contract_file(repo=arguments.repo)
    except (OSError, PortableRuntimeLockError, ValueError) as exc:
        print(f"portable runtime validation failed: {exc}", file=sys.stderr)
        return 2

    if arguments.emit_stage_manifest:
        sys.stdout.buffer.write(canonical_json_bytes(manifest))
        return 0

    report = {
        "artifact_count": len(manifest["artifacts"]),
        "canonical_stage_manifest_sha256": EXPECTED_STAGE_MANIFEST_SHA256,
        "contract_raw_sha256": EXPECTED_CONTRACT_SHA256,
        "distribution_count": contract["distribution_closure"]["record_count"],
        "formal_eligible": False,
        "portable_glibc_floor": "2.17",
        "research_execution_authorized": False,
        "status": "PASS_DRAFT_ONLY",
    }
    sys.stdout.buffer.write(canonical_json_bytes(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

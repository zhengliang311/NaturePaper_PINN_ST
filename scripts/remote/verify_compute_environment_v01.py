"""Strictly verify ENV_PRE/ENV_POST compute-environment receipts."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

if __package__:
    from scripts.remote.collect_compute_environment_v01 import (
        IMPORT_NAMES,
        _profile_assessment,
        _validate_contract,
    )
    from scripts.remote.compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        hash_records,
        load_json_bytes,
        load_json_file,
        nested_get,
        require_bool,
        require_exact_keys,
        require_identifier,
        require_sha256,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )
else:  # pragma: no cover - exercised by direct CLI smoke tests
    from collect_compute_environment_v01 import (
        IMPORT_NAMES,
        _profile_assessment,
        _validate_contract,
    )
    from compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        hash_records,
        load_json_bytes,
        load_json_file,
        nested_get,
        require_bool,
        require_exact_keys,
        require_identifier,
        require_sha256,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )


DEFAULT_CONTRACT = Path("configs/environments/compute_runtime_contract_v0.1.json")
RECEIPT_KEYS = {
    "collected_at_utc",
    "contract_sha256",
    "hardware_identity_sha256",
    "host_alias",
    "host_identifier_sha256",
    "phase",
    "profile",
    "profile_assessment",
    "receipt_sha256",
    "scheduler_job_id",
    "schema_version",
    "software_runtime_sha256",
    "stable_identity",
    "stable_identity_sha256",
    "volatile_state",
}


def _timestamp(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise ComputeAuditError(f"{name} must be an ISO-8601 string")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise ComputeAuditError(f"{name} is not valid ISO-8601") from exc
    if parsed.tzinfo != UTC or parsed.isoformat(timespec="seconds") != value:
        raise ComputeAuditError(f"{name} must be canonical UTC to whole seconds")
    return value


def _validate_cpu(value: object) -> dict[str, Any]:
    cpu = require_exact_keys(
        value,
        {
            "architecture",
            "family",
            "flags",
            "identity_sha256",
            "logical_cpu_count",
            "microcode",
            "model",
            "model_name",
            "sockets",
            "stepping",
            "threads_per_core",
            "vendor",
        },
        name="stable_identity.cpu",
    )
    digest = require_sha256(cpu["identity_sha256"], name="CPU identity hash")
    preimage = dict(cpu)
    preimage.pop("identity_sha256")
    if sha256_value(preimage) != digest:
        raise ComputeAuditError("CPU identity self-hash mismatch")
    if type(cpu["flags"]) is not list or cpu["flags"] != sorted(set(cpu["flags"])):
        raise ComputeAuditError("CPU flags must be a sorted unique list")
    return cpu


def _validate_gpu(value: object) -> dict[str, Any]:
    gpu = require_exact_keys(
        value,
        {"count", "devices", "identity_sha256", "probe_ok"},
        name="stable_identity.gpu",
    )
    if type(gpu["count"]) is not int or type(gpu["devices"]) is not list:
        raise ComputeAuditError("GPU count/devices types differ")
    if gpu["count"] != len(gpu["devices"]):
        raise ComputeAuditError("GPU count differs from device inventory")
    if type(gpu["probe_ok"]) is not bool:
        raise ComputeAuditError("GPU probe_ok must be an exact boolean")
    uuids = []
    for index, device in enumerate(gpu["devices"]):
        record = require_exact_keys(
            device,
            {
                "compute_cap",
                "driver_version",
                "ecc.mode.current",
                "memory.total",
                "mig.mode.current",
                "name",
                "pci.bus_id",
                "uuid",
            },
            name=f"GPU device {index}",
        )
        if any(type(item) is not str for item in record.values()):
            raise ComputeAuditError("GPU device fields must be strings")
        uuids.append(record["uuid"])
    if uuids != sorted(set(uuids)):
        raise ComputeAuditError("GPU devices must be sorted and have unique UUIDs")
    digest = require_sha256(gpu["identity_sha256"], name="GPU identity hash")
    preimage = dict(gpu)
    preimage.pop("identity_sha256")
    if sha256_value(preimage) != digest:
        raise ComputeAuditError("GPU identity self-hash mismatch")
    return gpu


def _validate_imports(value: object) -> None:
    if type(value) is not list or len(value) != len(IMPORT_NAMES):
        raise ComputeAuditError("Python import-origin inventory differs")
    modules = []
    for index, item in enumerate(value):
        record = require_exact_keys(
            item,
            {
                "available",
                "module",
                "origin_file_name",
                "origin_file_sha256",
                "origin_path_sha256",
                "package_version",
            },
            name=f"Python import record {index}",
        )
        require_bool(record["available"], name="Python import availability")
        modules.append(record["module"])
        for name in ("origin_file_sha256", "origin_path_sha256"):
            if record[name] is not None:
                require_sha256(record[name], name=f"Python import {name}")
    if tuple(modules) != IMPORT_NAMES:
        raise ComputeAuditError("Python import records are not in the fixed module order")


def _validate_stable(stable: object, contract: dict[str, Any]) -> dict[str, Any]:
    stable = require_exact_keys(
        stable,
        set(contract["required_stable_sections"]),
        name="stable identity",
    )
    cpu = _validate_cpu(stable["cpu"])
    _validate_gpu(stable["gpu"])
    numa = require_exact_keys(
        stable["numa"],
        {"probe_ok", "topology", "topology_sha256"},
        name="stable_identity.numa",
    )
    require_bool(numa["probe_ok"], name="NUMA probe_ok")
    topology_digest = require_sha256(numa["topology_sha256"], name="NUMA topology hash")
    if (
        sha256_value({"logical_cpu_count": cpu["logical_cpu_count"], "topology": numa["topology"]})
        != topology_digest
    ):
        raise ComputeAuditError("NUMA topology hash mismatch")
    require_exact_keys(
        stable["operating_system"],
        {"machine", "release", "system", "version_sha256"},
        name="stable_identity.operating_system",
    )
    require_sha256(
        stable["operating_system"]["version_sha256"], name="operating-system version hash"
    )
    affinity = require_exact_keys(
        stable["process_affinity"],
        {"logical_cpu_ids", "probe_ok"},
        name="stable_identity.process_affinity",
    )
    require_bool(affinity["probe_ok"], name="affinity probe_ok")
    python = require_exact_keys(
        stable["python_runtime"],
        {
            "abi_tag",
            "byte_order",
            "executable_sha256",
            "implementation",
            "imports",
            "major_minor",
            "pointer_bits",
            "version",
        },
        name="stable_identity.python_runtime",
    )
    if python["executable_sha256"] is not None:
        require_sha256(python["executable_sha256"], name="Python executable hash")
    _validate_imports(python["imports"])
    software = require_exact_keys(
        stable["software_identity"],
        {"container_image_digest", "git", "lock_files", "lock_set_sha256"},
        name="stable_identity.software_identity",
    )
    require_exact_keys(
        software["git"],
        {"clean", "commit", "repository", "status_probe_ok"},
        name="stable_identity.software_identity.git",
    )
    records = software["lock_files"]
    if type(records) is not list:
        raise ComputeAuditError("software lock inventory must be a list")
    paths = []
    for index, record in enumerate(records):
        item = require_exact_keys(
            record,
            {"relative_path", "sha256"},
            name=f"software lock record {index}",
        )
        if type(item["relative_path"]) is not str or not item["relative_path"]:
            raise ComputeAuditError("software lock path must be non-empty")
        require_sha256(item["sha256"], name="software lock hash")
        paths.append(item["relative_path"])
    if paths != sorted(set(paths)):
        raise ComputeAuditError("software lock records must be sorted and unique")
    if require_sha256(software["lock_set_sha256"], name="lock-set hash") != hash_records(records):
        raise ComputeAuditError("software lock-set hash mismatch")
    sumo = require_exact_keys(
        stable["sumo_runtime"],
        {
            "available",
            "binary_sha256",
            "sumolib_origin_file_sha256",
            "sumolib_package_version",
            "traci_origin_file_sha256",
            "traci_package_version",
            "version",
        },
        name="stable_identity.sumo_runtime",
    )
    require_bool(sumo["available"], name="SUMO availability")
    for name in ("binary_sha256", "sumolib_origin_file_sha256", "traci_origin_file_sha256"):
        if sumo[name] is not None:
            require_sha256(sumo[name], name=f"SUMO field {name}")
    blas = require_exact_keys(
        stable["blas_runtime"],
        {
            "actual_loaded_library_probe_supported",
            "loaded_libraries",
            "loaded_library_set_sha256",
            "numpy_available",
            "numpy_config_sha256",
            "probe_matrix_multiplication_completed",
        },
        name="stable_identity.blas_runtime",
    )
    libraries = blas["loaded_libraries"]
    if type(libraries) is not list:
        raise ComputeAuditError("loaded BLAS library inventory must be a list")
    for index, record in enumerate(libraries):
        item = require_exact_keys(
            record, {"file_name", "sha256"}, name=f"loaded BLAS library {index}"
        )
        if item["sha256"] is not None:
            require_sha256(item["sha256"], name="loaded BLAS library hash")
    if require_sha256(
        blas["loaded_library_set_sha256"], name="loaded BLAS set hash"
    ) != hash_records(libraries):
        raise ComputeAuditError("loaded BLAS library-set hash mismatch")
    thread = stable["thread_environment"]
    require_exact_keys(
        thread,
        set(contract["thread_environment_allowlist"]),
        name="stable_identity.thread_environment",
    )
    torch = require_exact_keys(
        stable["torch_runtime"],
        {
            "amp_active",
            "available",
            "build_cuda_version",
            "build_fingerprint_sha256",
            "cuda_available",
            "cuda_device_count",
            "cudnn_allow_tf32",
            "cudnn_benchmark",
            "cudnn_deterministic",
            "cudnn_version",
            "deterministic_algorithms",
            "deterministic_debug_mode",
            "matmul_allow_tf32",
            "nccl_version",
            "torch_git_version",
            "torch_version",
        },
        name="stable_identity.torch_runtime",
    )
    build = {
        name: torch[name]
        for name in (
            "build_cuda_version",
            "cudnn_version",
            "nccl_version",
            "torch_git_version",
            "torch_version",
        )
    }
    if require_sha256(
        torch["build_fingerprint_sha256"], name="PyTorch build fingerprint"
    ) != sha256_value(build):
        raise ComputeAuditError("PyTorch build fingerprint mismatch")
    return stable


def verify_receipt(
    raw: bytes,
    *,
    contract: dict[str, Any],
    contract_sha256: str,
    expected_phase: str,
) -> dict[str, Any]:
    receipt = load_json_bytes(raw, name=f"{expected_phase} receipt", require_canonical=True)
    require_exact_keys(receipt, RECEIPT_KEYS, name=f"{expected_phase} receipt")
    if receipt["schema_version"] != contract["receipt_schema_version"]:
        raise ComputeAuditError("environment receipt schema version differs")
    if receipt["contract_sha256"] != contract_sha256:
        raise ComputeAuditError("environment receipt binds a different contract")
    if receipt["phase"] != expected_phase:
        raise ComputeAuditError("environment receipt phase differs")
    if receipt["profile"] not in contract["profiles"]:
        raise ComputeAuditError("environment receipt profile is unknown")
    require_identifier(receipt["host_alias"], name="host alias")
    require_sha256(receipt["host_identifier_sha256"], name="host identifier hash")
    require_sha256(receipt["receipt_sha256"], name="receipt self-hash")
    _timestamp(receipt["collected_at_utc"], name="receipt collection time")
    if receipt["scheduler_job_id"] is not None:
        require_identifier(receipt["scheduler_job_id"], name="scheduler job id")
    stable = _validate_stable(receipt["stable_identity"], contract)
    require_exact_keys(
        receipt["volatile_state"],
        set(contract["required_volatile_sections"]),
        name="volatile state",
    )
    stable_digest = require_sha256(receipt["stable_identity_sha256"], name="stable-identity hash")
    if sha256_value(stable) != stable_digest:
        raise ComputeAuditError("stable-identity hash mismatch")
    rules = contract["runtime_sensitivity_rules"]
    software = {
        path: nested_get(stable, path)
        for path in rules["full_runtime_fields"] + rules["software_runtime_fields"]
    }
    hardware = {path: nested_get(stable, path) for path in rules["hardware_fields"]}
    if sha256_value(software) != receipt["software_runtime_sha256"]:
        raise ComputeAuditError("software-runtime hash mismatch")
    if sha256_value(hardware) != receipt["hardware_identity_sha256"]:
        raise ComputeAuditError("hardware-identity hash mismatch")
    assessment = require_exact_keys(
        receipt["profile_assessment"],
        {"eligible", "reason_codes"},
        name="profile assessment",
    )
    require_bool(assessment["eligible"], name="profile eligibility")
    if assessment != _profile_assessment(
        receipt["profile"], contract["profiles"][receipt["profile"]], stable
    ):
        raise ComputeAuditError("profile assessment does not match recorded runtime")
    preimage = dict(receipt)
    embedded = preimage.pop("receipt_sha256")
    if sha256_value(preimage) != embedded:
        raise ComputeAuditError("environment receipt self-hash mismatch")
    return receipt


def verify_pair(
    *, pre_raw: bytes, post_raw: bytes, contract: dict[str, Any], contract_raw: bytes
) -> dict[str, Any]:
    contract_sha = sha256_bytes(contract_raw)
    pre = verify_receipt(
        pre_raw, contract=contract, contract_sha256=contract_sha, expected_phase="ENV_PRE"
    )
    post = verify_receipt(
        post_raw, contract=contract, contract_sha256=contract_sha, expected_phase="ENV_POST"
    )
    reasons: list[str] = []
    for field, reason in (
        ("host_alias", "HOST_ALIAS_CHANGED"),
        ("host_identifier_sha256", "HOST_IDENTIFIER_CHANGED"),
        ("profile", "PROFILE_CHANGED"),
        ("scheduler_job_id", "SCHEDULER_JOB_CHANGED"),
        ("stable_identity_sha256", "STABLE_IDENTITY_CHANGED"),
    ):
        if pre[field] != post[field]:
            reasons.append(reason)
    if pre["stable_identity"] != post["stable_identity"]:
        reasons.append("STABLE_IDENTITY_FIELD_CHANGED")
    pre_time = datetime.fromisoformat(pre["collected_at_utc"])
    post_time = datetime.fromisoformat(post["collected_at_utc"])
    if post_time < pre_time:
        reasons.append("ENV_POST_PRECEDES_ENV_PRE")
    if not pre["profile_assessment"]["eligible"]:
        reasons.append("ENV_PRE_PROFILE_INELIGIBLE")
    if not post["profile_assessment"]["eligible"]:
        reasons.append("ENV_POST_PROFILE_INELIGIBLE")
    rules = contract["runtime_sensitivity_rules"]
    comparison_values = {
        path: nested_get(pre["stable_identity"], path)
        for path in (
            rules["full_runtime_fields"]
            + rules["software_runtime_fields"]
            + rules["hardware_fields"]
        )
    }
    pair: dict[str, Any] = {
        "comparison_values": comparison_values,
        "contract_sha256": contract_sha,
        "eligible": not reasons,
        "host_alias": pre["host_alias"],
        "host_identifier_sha256": pre["host_identifier_sha256"],
        "post_receipt_sha256": post["receipt_sha256"],
        "pre_receipt_sha256": pre["receipt_sha256"],
        "profile": pre["profile"],
        "reason_codes": sorted(set(reasons)),
        "schema_version": contract["pair_schema_version"],
        "software_runtime_sha256": pre["software_runtime_sha256"],
        "stable_identity_sha256": pre["stable_identity_sha256"],
    }
    pair["pair_sha256"] = sha256_value(pair)
    return pair


def verify_pair_artifact(
    raw: bytes, *, contract: dict[str, Any], contract_raw: bytes
) -> dict[str, Any]:
    value = load_json_bytes(raw, name="environment pair", require_canonical=True)
    require_exact_keys(
        value,
        {
            "comparison_values",
            "contract_sha256",
            "eligible",
            "host_alias",
            "host_identifier_sha256",
            "pair_sha256",
            "post_receipt_sha256",
            "pre_receipt_sha256",
            "profile",
            "reason_codes",
            "schema_version",
            "software_runtime_sha256",
            "stable_identity_sha256",
        },
        name="environment pair",
    )
    if value["schema_version"] != contract["pair_schema_version"]:
        raise ComputeAuditError("environment pair schema differs")
    if value["contract_sha256"] != sha256_bytes(contract_raw):
        raise ComputeAuditError("environment pair binds another runtime contract")
    require_bool(value["eligible"], name="environment pair eligibility")
    require_identifier(value["host_alias"], name="environment pair host alias")
    for name in (
        "host_identifier_sha256",
        "pair_sha256",
        "post_receipt_sha256",
        "pre_receipt_sha256",
        "software_runtime_sha256",
        "stable_identity_sha256",
    ):
        require_sha256(value[name], name=f"environment pair {name}")
    rules = contract["runtime_sensitivity_rules"]
    expected_paths = set(
        rules["full_runtime_fields"] + rules["software_runtime_fields"] + rules["hardware_fields"]
    )
    require_exact_keys(value["comparison_values"], expected_paths, name="comparison values")
    preimage = dict(value)
    embedded = preimage.pop("pair_sha256")
    if sha256_value(preimage) != embedded:
        raise ComputeAuditError("environment pair self-hash mismatch")
    return value


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--contract", type=Path, default=DEFAULT_CONTRACT)
    parser.add_argument("--pre", type=Path, required=True)
    parser.add_argument("--post", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    contract, contract_raw = load_json_file(
        args.contract, name="compute runtime contract", require_canonical=False
    )
    _validate_contract(contract)
    pair = verify_pair(
        pre_raw=args.pre.read_bytes(),
        post_raw=args.post.read_bytes(),
        contract=contract,
        contract_raw=contract_raw,
    )
    raw = canonical_json_bytes(pair)
    if args.output is None:
        sys.stdout.buffer.write(raw)
    else:
        write_exclusive(args.output, raw)
        sys.stdout.write(f"{pair['pair_sha256']}\n")
    return 0 if pair["eligible"] else 2


if __name__ == "__main__":
    raise SystemExit(main())

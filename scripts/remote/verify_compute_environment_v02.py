"""Replay and verify v0.2 compute-environment receipt consistency.

A pair is rebuilt only by replaying both canonical raw receipts.  Raw replay
can establish internal consistency, not formal admission.  Pair and receipt
self-hashes are integrity checks only; v0.2 keeps ``formal_admission`` false
until trusted-launcher evidence is implemented.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

if __package__:
    from scripts.remote import collect_compute_environment_v02 as collector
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
        require_int,
        require_sha256,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )
    from scripts.remote.verify_compute_environment_v01 import _validate_stable
else:  # pragma: no cover - direct-path CLI smoke coverage
    import collect_compute_environment_v02 as collector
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
        require_int,
        require_sha256,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )
    from verify_compute_environment_v01 import _validate_stable


DEFAULT_CONTRACT = collector.DEFAULT_CONTRACT
RECEIPT_KEYS = {
    "collected_at_utc",
    "collection_api",
    "contract_sha256",
    "evidence_mode",
    "hardware_identity_sha256",
    "host_alias",
    "host_identifier_sha256",
    "lock_observations",
    "phase",
    "process_binding",
    "profile",
    "profile_assessment",
    "receipt_self_hash_semantics",
    "receipt_sha256",
    "runtime_import_failures",
    "scheduler_job_id",
    "schema_version",
    "software_runtime_semantic_binding",
    "software_runtime_sha256",
    "source_identity",
    "stable_identity",
    "stable_identity_sha256",
    "sumo_probe_evidence",
    "trusted_container_identity",
    "volatile_state",
    "workload_result",
}


def _validate_git_snapshot(value: object, *, name: str) -> dict[str, Any]:
    snapshot = require_exact_keys(
        value,
        {
            "clean",
            "commit",
            "probe_consistent",
            "repository",
            "status_porcelain_sha256",
            "status_probe_ok",
            "tree_manifest_sha256",
        },
        name=name,
    )
    for field in ("clean", "probe_consistent", "repository", "status_probe_ok"):
        require_bool(snapshot[field], name=f"{name} {field}")
    if snapshot["commit"] is not None and (
        type(snapshot["commit"]) is not str
        or collector.GIT_COMMIT_RE.fullmatch(snapshot["commit"]) is None
    ):
        raise ComputeAuditError(f"{name} commit is not full lowercase Git hex")
    for field in ("status_porcelain_sha256", "tree_manifest_sha256"):
        if snapshot[field] is not None:
            require_sha256(snapshot[field], name=f"{name} {field}")
    if snapshot["probe_consistent"] and (
        not snapshot["repository"]
        or not snapshot["status_probe_ok"]
        or snapshot["commit"] is None
        or snapshot["status_porcelain_sha256"] is None
        or snapshot["tree_manifest_sha256"] is None
    ):
        raise ComputeAuditError(f"{name} claims consistency with incomplete readback")
    if snapshot["clean"] and (not snapshot["status_probe_ok"] or not snapshot["probe_consistent"]):
        raise ComputeAuditError(f"{name} claims clean without a consistent status readback")
    return snapshot


def _timestamp(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise ComputeAuditError(f"{name} must be an ISO-8601 UTC string")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise ComputeAuditError(f"{name} is not valid ISO-8601") from exc
    if parsed.tzinfo != UTC or parsed.isoformat(timespec="seconds") != value:
        raise ComputeAuditError(f"{name} must be canonical UTC to whole seconds")
    return value


def _validate_source(value: object) -> dict[str, Any]:
    source = require_exact_keys(
        value,
        {
            "admission_kind",
            "deployment_bundle_sha256",
            "git_clean",
            "git_post_snapshot",
            "git_pre_snapshot",
            "git_repository",
            "git_snapshot_consistent",
            "git_status_probe_ok",
            "git_tree_manifest_sha256",
            "preregistered_source_commit",
            "source_commit",
            "source_manifest_algorithm",
        },
        name="source identity",
    )
    if source["admission_kind"] != "CLEAN_GIT_EXACT_PREREGISTERED_COMMIT":
        raise ComputeAuditError("unsupported formal source-admission kind")
    if source["source_manifest_algorithm"] != "SHA256_GIT_LS_TREE_R_FULL_TREE_Z_V1":
        raise ComputeAuditError("unsupported Git source-manifest algorithm")
    if source["deployment_bundle_sha256"] is not None:
        raise ComputeAuditError("deployment-bundle admission is not implemented in v0.2")
    for field in (
        "git_clean",
        "git_repository",
        "git_snapshot_consistent",
        "git_status_probe_ok",
    ):
        require_bool(source[field], name=f"source identity {field}")
    pre = _validate_git_snapshot(source["git_pre_snapshot"], name="Git pre snapshot")
    post = _validate_git_snapshot(source["git_post_snapshot"], name="Git post snapshot")
    preregistered = source["preregistered_source_commit"]
    if type(preregistered) is not str or collector.GIT_COMMIT_RE.fullmatch(preregistered) is None:
        raise ComputeAuditError("preregistered source commit is not full lowercase Git hex")
    actual = source["source_commit"]
    if actual is not None and (
        type(actual) is not str or collector.GIT_COMMIT_RE.fullmatch(actual) is None
    ):
        raise ComputeAuditError("observed source commit is not full lowercase Git hex")
    manifest = source["git_tree_manifest_sha256"]
    if manifest is not None:
        require_sha256(manifest, name="Git source-manifest SHA-256")
    expected_consistency = pre == post and pre["probe_consistent"] and post["probe_consistent"]
    if source["git_snapshot_consistent"] != expected_consistency:
        raise ComputeAuditError("Git snapshot consistency flag differs from the two snapshots")
    if source["git_repository"] != bool(pre["repository"] and post["repository"]):
        raise ComputeAuditError("Git repository flag differs from the two snapshots")
    if source["git_status_probe_ok"] != bool(pre["status_probe_ok"] and post["status_probe_ok"]):
        raise ComputeAuditError("Git status flag differs from the two snapshots")
    if source["git_clean"] != bool(expected_consistency and pre["clean"] and post["clean"]):
        raise ComputeAuditError("Git clean flag differs from the two snapshots")
    if source["source_commit"] != pre["commit"]:
        raise ComputeAuditError("source commit differs from the Git pre snapshot")
    if source["git_tree_manifest_sha256"] != pre["tree_manifest_sha256"]:
        raise ComputeAuditError("source tree manifest differs from the Git pre snapshot")
    return source


def _validate_lock_observations(
    value: object, contract: dict[str, Any], stable: dict[str, Any]
) -> list[dict[str, Any]]:
    if type(value) is not list:
        raise ComputeAuditError("lock observations must be a list")
    observations = []
    paths = []
    for index, item in enumerate(value):
        record = require_exact_keys(
            item,
            {
                "document_status",
                "document_status_parse_ok",
                "relative_path",
                "sha256",
            },
            name=f"lock observation {index}",
        )
        if type(record["relative_path"]) is not str or not record["relative_path"]:
            raise ComputeAuditError("lock observation path must be non-empty")
        require_bool(record["document_status_parse_ok"], name="lock status parse flag")
        if record["document_status"] is not None and type(record["document_status"]) is not str:
            raise ComputeAuditError("lock document status must be a string or null")
        if record["document_status_parse_ok"] != (type(record["document_status"]) is str):
            raise ComputeAuditError("lock status parse flag disagrees with status value")
        if record["sha256"] is not None:
            require_sha256(record["sha256"], name="lock observation SHA-256")
        observations.append(record)
        paths.append(record["relative_path"])
    if paths != sorted(set(paths)) or paths != collector._declared_lock_paths(contract):
        raise ComputeAuditError("lock observations differ from authoritative declared paths")
    expected_files = [
        {"relative_path": item["relative_path"], "sha256": item["sha256"]}
        for item in observations
        if item["sha256"] is not None
    ]
    software = stable["software_identity"]
    if software["lock_files"] != expected_files:
        raise ComputeAuditError("software lock inventory differs from lock observations")
    if software["lock_set_sha256"] != hash_records(expected_files):
        raise ComputeAuditError("software lock-set hash differs from lock observations")
    return observations


def _validate_process_binding(value: object) -> dict[str, Any]:
    binding = require_exact_keys(
        value,
        {
            "collector_pid",
            "context_pid",
            "monotonic_ns",
            "process_nonce",
            "run_id",
            "workload_id",
            "workload_spec_sha256",
        },
        name="process binding",
    )
    require_int(binding["collector_pid"], name="collector PID", minimum=1)
    require_int(binding["context_pid"], name="context PID", minimum=1)
    require_int(binding["monotonic_ns"], name="monotonic nanoseconds", minimum=0)
    if (
        type(binding["process_nonce"]) is not str
        or collector.NONCE_RE.fullmatch(binding["process_nonce"]) is None
    ):
        raise ComputeAuditError("process nonce must be 256 bits of lowercase hex")
    require_identifier(binding["run_id"], name="run id")
    require_identifier(binding["workload_id"], name="workload id")
    require_sha256(binding["workload_spec_sha256"], name="workload specification SHA-256")
    return binding


def _validate_runtime_import_failures(value: object) -> list[dict[str, str]]:
    if type(value) is not list:
        raise ComputeAuditError("runtime import failures must be a list")
    failures = []
    modules = []
    for index, item in enumerate(value):
        record = require_exact_keys(
            item,
            {"error_message_sha256", "error_type", "module"},
            name=f"runtime import failure {index}",
        )
        if record["module"] not in {"numpy", "torch"}:
            raise ComputeAuditError("runtime import failure module is unsupported")
        require_identifier(record["error_type"], name="runtime import error type")
        require_sha256(record["error_message_sha256"], name="runtime import error message hash")
        failures.append(record)
        modules.append(record["module"])
    if modules != sorted(set(modules)):
        raise ComputeAuditError("runtime import failures must be sorted and module-unique")
    return failures


def _validate_sumo_probe_evidence(value: object, stable: dict[str, Any]) -> dict[str, Any]:
    evidence = require_exact_keys(
        value,
        {
            "binary_path_sha256",
            "binary_sha256",
            "exit_code",
            "failure_type",
            "first_line",
            "parse_status",
            "reason_codes",
            "semantic_version",
            "stderr_empty",
            "stderr_sha256",
            "stdout_sha256",
            "sumo_header_count",
        },
        name="SUMO version probe evidence",
    )
    for field in ("binary_path_sha256", "binary_sha256"):
        if evidence[field] is not None:
            require_sha256(evidence[field], name=f"SUMO probe {field}")
    require_sha256(evidence["stdout_sha256"], name="SUMO version stdout SHA-256")
    require_sha256(evidence["stderr_sha256"], name="SUMO version stderr SHA-256")
    if evidence["exit_code"] is not None:
        require_int(evidence["exit_code"], name="SUMO version exit code")
    if evidence["failure_type"] is not None:
        require_identifier(evidence["failure_type"], name="SUMO probe failure type")
    require_bool(evidence["stderr_empty"], name="SUMO version stderr-empty flag")
    require_int(evidence["sumo_header_count"], name="SUMO header count", minimum=0)
    if type(evidence["reason_codes"]) is not list or evidence["reason_codes"] != sorted(
        set(evidence["reason_codes"])
    ):
        raise ComputeAuditError("SUMO probe reason codes must be sorted and unique")
    if evidence["parse_status"] not in {"OBSERVED_UNAMBIGUOUS", "UNOBSERVED_OR_AMBIGUOUS"}:
        raise ComputeAuditError("SUMO probe parse status is unsupported")
    if evidence["first_line"] is not None:
        if (
            type(evidence["first_line"]) is not str
            or collector.SUMO_HEADER_RE.fullmatch(evidence["first_line"]) is None
        ):
            raise ComputeAuditError("SUMO first line is not an accepted exact header format")
    if evidence["semantic_version"] is not None and (
        type(evidence["semantic_version"]) is not str
        or re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", evidence["semantic_version"]) is None
    ):
        raise ComputeAuditError("SUMO semantic version is not three-component numeric SemVer")
    if evidence["parse_status"] == "OBSERVED_UNAMBIGUOUS":
        if evidence["reason_codes"]:
            raise ComputeAuditError("accepted SUMO probe cannot contain failure reasons")
        if (
            evidence["exit_code"] != 0
            or evidence["failure_type"] is not None
            or evidence["first_line"] is None
            or evidence["semantic_version"] is None
            or not evidence["stderr_empty"]
            or evidence["sumo_header_count"] != 1
            or evidence["binary_sha256"] is None
            or evidence["binary_path_sha256"] is None
        ):
            raise ComputeAuditError("accepted SUMO probe has incomplete readback")
    elif not evidence["reason_codes"]:
        raise ComputeAuditError("incomplete SUMO probe must state a reason")
    sumo = stable["sumo_runtime"]
    if (
        sumo["available"] != (evidence["parse_status"] == "OBSERVED_UNAMBIGUOUS")
        or sumo["binary_sha256"] != evidence["binary_sha256"]
        or sumo["version"] != evidence["semantic_version"]
    ):
        raise ComputeAuditError("stable SUMO runtime differs from authoritative version probe")
    return evidence


def _validate_threadpool_runtime(value: object) -> dict[str, Any]:
    runtime = require_exact_keys(
        value,
        {
            "error_message_sha256",
            "error_type",
            "module_origin_file_sha256",
            "module_origin_path_sha256",
            "probe_ok",
            "records",
            "records_sha256",
            "threadpoolctl_available",
        },
        name="stable_identity.threadpool_runtime",
    )
    for field in ("probe_ok", "threadpoolctl_available"):
        require_bool(runtime[field], name=f"threadpool runtime {field}")
    for field in (
        "error_message_sha256",
        "module_origin_file_sha256",
        "module_origin_path_sha256",
    ):
        if runtime[field] is not None:
            require_sha256(runtime[field], name=f"threadpool runtime {field}")
    if runtime["error_type"] is not None:
        require_identifier(runtime["error_type"], name="threadpool runtime error type")
    if (runtime["error_type"] is None) != (runtime["error_message_sha256"] is None):
        raise ComputeAuditError("threadpool error type and message hash disagree")
    if type(runtime["records"]) is not list:
        raise ComputeAuditError("threadpool records must be a list")
    records = []
    for index, item in enumerate(runtime["records"]):
        record = require_exact_keys(
            item,
            {
                "architecture",
                "file_name",
                "file_sha256",
                "internal_api",
                "num_threads",
                "prefix",
                "threading_layer",
                "user_api",
                "version",
            },
            name=f"threadpool record {index}",
        )
        for field in (
            "architecture",
            "file_name",
            "internal_api",
            "prefix",
            "threading_layer",
            "user_api",
            "version",
        ):
            if record[field] is not None and type(record[field]) is not str:
                raise ComputeAuditError(f"threadpool record {field} must be a string or null")
        if record["file_sha256"] is not None:
            require_sha256(record["file_sha256"], name="threadpool library SHA-256")
        if record["num_threads"] is not None:
            require_int(record["num_threads"], name="threadpool thread count", minimum=1)
        records.append(record)
    if records != sorted(records, key=canonical_json_bytes):
        raise ComputeAuditError("threadpool records must be in canonical sorted order")
    if require_sha256(runtime["records_sha256"], name="threadpool record-set hash") != hash_records(
        records
    ):
        raise ComputeAuditError("threadpool record-set hash mismatch")
    if runtime["probe_ok"] and (
        not runtime["threadpoolctl_available"]
        or runtime["error_type"] is not None
        or runtime["module_origin_file_sha256"] is None
        or runtime["module_origin_path_sha256"] is None
    ):
        raise ComputeAuditError("successful threadpool readback has incomplete provenance")
    return runtime


def _validate_software_semantic_binding(value: object, contract: dict[str, Any]) -> dict[str, Any]:
    binding = require_exact_keys(
        value,
        {"reason_codes", "required_bindings", "status"},
        name="software runtime semantic binding",
    )
    policy = contract["software_runtime_semantic_binding_policy"]
    expected = {
        "reason_codes": [policy["reason_code"]],
        "required_bindings": policy["required_bindings"],
        "status": "UNIMPLEMENTED_FAIL_CLOSED",
    }
    if binding != expected:
        raise ComputeAuditError("software runtime semantic binding differs from fail-closed v0.2")
    return binding


def verify_receipt(
    raw: bytes,
    *,
    contract: dict[str, Any],
    contract_raw: bytes,
    expected_phase: str,
) -> dict[str, Any]:
    """Verify one canonical receipt and recompute its formal assessment."""

    collector._validate_contract(contract, contract_raw)
    receipt = load_json_bytes(raw, name=f"{expected_phase} v0.2 receipt", require_canonical=True)
    require_exact_keys(receipt, RECEIPT_KEYS, name=f"{expected_phase} v0.2 receipt")
    if receipt["schema_version"] != contract["receipt_schema_version"]:
        raise ComputeAuditError("receipt schema differs from authoritative v0.2")
    contract_sha = sha256_bytes(contract_raw)
    if receipt["contract_sha256"] != contract_sha:
        raise ComputeAuditError("receipt binds a different compute runtime contract")
    if receipt["phase"] != expected_phase:
        raise ComputeAuditError("receipt phase differs")
    if receipt["profile"] not in contract["profiles"]:
        raise ComputeAuditError("receipt profile is unknown")
    require_identifier(receipt["host_alias"], name="host alias")
    require_sha256(receipt["host_identifier_sha256"], name="host identifier SHA-256")
    require_sha256(receipt["receipt_sha256"], name="receipt self-hash")
    _timestamp(receipt["collected_at_utc"], name="receipt collection time")
    if receipt["scheduler_job_id"] is not None:
        require_identifier(receipt["scheduler_job_id"], name="scheduler job id")
    if receipt["receipt_self_hash_semantics"] != collector.SELF_HASH_SEMANTICS:
        raise ComputeAuditError("receipt misstates self-hash trust semantics")
    if receipt["evidence_mode"] not in {collector.DIAGNOSTIC_MODE, collector.FORMAL_MODE}:
        raise ComputeAuditError("receipt evidence mode is unsupported")
    expected_api = (
        collector.FORMAL_API
        if receipt["evidence_mode"] == collector.FORMAL_MODE
        else collector.DIAGNOSTIC_API
    )
    if receipt["collection_api"] != expected_api:
        raise ComputeAuditError("collection API conflicts with evidence mode")

    source = _validate_source(receipt["source_identity"])
    stable = _validate_stable(receipt["stable_identity"], contract)
    _validate_threadpool_runtime(stable["threadpool_runtime"])
    for variable, value in stable["thread_environment"].items():
        if value is not None and type(value) is not str:
            raise ComputeAuditError(
                f"thread environment {variable} must be an exact string or null"
            )
    sumo_probe_evidence = _validate_sumo_probe_evidence(receipt["sumo_probe_evidence"], stable)
    software_git = stable["software_identity"]["git"]
    if software_git != {
        "clean": source["git_clean"],
        "commit": source["source_commit"],
        "repository": source["git_repository"],
        "status_probe_ok": source["git_status_probe_ok"],
    }:
        raise ComputeAuditError("stable software Git identity differs from source identity")
    if stable["software_identity"]["container_image_digest"] != "NOT_CALLER_DECLARABLE":
        raise ComputeAuditError("caller-declared container digest is forbidden in v0.2")
    locks = _validate_lock_observations(receipt["lock_observations"], contract, stable)
    container = require_exact_keys(
        receipt["trusted_container_identity"],
        {"digest", "readback_method", "trusted"},
        name="trusted container identity",
    )
    if container != {"digest": None, "readback_method": "UNAVAILABLE", "trusted": False}:
        raise ComputeAuditError("trusted container readback is not implemented in v0.2")
    semantic_binding = _validate_software_semantic_binding(
        receipt["software_runtime_semantic_binding"], contract
    )
    binding = _validate_process_binding(receipt["process_binding"])
    import_failures = _validate_runtime_import_failures(receipt["runtime_import_failures"])
    if receipt["evidence_mode"] == collector.FORMAL_MODE and (
        binding["context_pid"] != binding["collector_pid"]
    ):
        raise ComputeAuditError("formal receipt context and collector PIDs differ")

    require_exact_keys(
        receipt["volatile_state"],
        set(contract["required_volatile_sections"]),
        name="volatile state",
    )
    stable_digest = require_sha256(
        receipt["stable_identity_sha256"], name="stable identity SHA-256"
    )
    if sha256_value(stable) != stable_digest:
        raise ComputeAuditError("stable identity self-hash mismatch")
    rules = contract["runtime_sensitivity_rules"]
    software = {
        path: nested_get(stable, path)
        for path in rules["full_runtime_fields"] + rules["software_runtime_fields"]
    }
    hardware = {path: nested_get(stable, path) for path in rules["hardware_fields"]}
    if sha256_value(software) != receipt["software_runtime_sha256"]:
        raise ComputeAuditError("software runtime hash mismatch")
    if sha256_value(hardware) != receipt["hardware_identity_sha256"]:
        raise ComputeAuditError("hardware identity hash mismatch")

    result = require_exact_keys(
        receipt["workload_result"],
        {"exit_code", "result_manifest_sha256"},
        name="workload result",
    )
    if expected_phase == "ENV_PRE":
        if result != {"exit_code": None, "result_manifest_sha256": None}:
            raise ComputeAuditError("ENV_PRE cannot contain a workload result")
    else:
        require_int(result["exit_code"], name="workload exit code")
        require_sha256(result["result_manifest_sha256"], name="result manifest SHA-256")

    assessment = require_exact_keys(
        receipt["profile_assessment"],
        {"eligible", "formal_eligible", "reason_codes"},
        name="profile assessment",
    )
    require_bool(assessment["eligible"], name="profile eligibility")
    require_bool(assessment["formal_eligible"], name="formal profile eligibility")
    if type(assessment["reason_codes"]) is not list or assessment["reason_codes"] != sorted(
        set(assessment["reason_codes"])
    ):
        raise ComputeAuditError("profile reason codes must be sorted and unique")
    recomputed = collector._profile_assessment(
        profile=receipt["profile"],
        contract=contract,
        stable=stable,
        source_identity=source,
        lock_observations=locks,
        runtime_import_failures=import_failures,
        sumo_probe_evidence=sumo_probe_evidence,
        trusted_container=container,
        software_semantic_binding=semantic_binding,
        evidence_mode=receipt["evidence_mode"],
        collection_api=receipt["collection_api"],
        context_pid=binding["context_pid"],
        collector_pid=binding["collector_pid"],
    )
    if assessment != recomputed:
        raise ComputeAuditError("profile assessment differs from verifier replay")
    preimage = dict(receipt)
    embedded = preimage.pop("receipt_sha256")
    if sha256_value(preimage) != embedded:
        raise ComputeAuditError("receipt self-hash mismatch")
    return receipt


def _comparison_values(pre: dict[str, Any], contract: dict[str, Any]) -> dict[str, Any]:
    stable = pre["stable_identity"]
    rules = contract["runtime_sensitivity_rules"]
    values = {
        path: nested_get(stable, path)
        for path in (
            rules["full_runtime_fields"]
            + rules["software_runtime_fields"]
            + rules["hardware_fields"]
        )
    }
    # These complete structures prevent omitted stable differences from being
    # mislabeled as an identical runtime by downstream sensitivity analysis.
    values.update(
        {
            "lock_observations": pre["lock_observations"],
            "runtime_import_failures": pre["runtime_import_failures"],
            "source_identity": pre["source_identity"],
            "stable_identity.operating_system": stable["operating_system"],
            "stable_identity.process_affinity": stable["process_affinity"],
            "stable_identity.software_identity": stable["software_identity"],
            "stable_identity.thread_environment": stable["thread_environment"],
            "stable_identity.threadpool_runtime": stable["threadpool_runtime"],
            "stable_identity.torch_runtime": stable["torch_runtime"],
            "software_runtime_semantic_binding": pre["software_runtime_semantic_binding"],
            "sumo_probe_evidence": pre["sumo_probe_evidence"],
            "trusted_container_identity": pre["trusted_container_identity"],
        }
    )
    return values


def verify_pair(
    *, pre_raw: bytes, post_raw: bytes, contract: dict[str, Any], contract_raw: bytes
) -> dict[str, Any]:
    """Rebuild a pair exclusively from its two raw canonical receipts."""

    collector._validate_contract(contract, contract_raw)
    pre = verify_receipt(
        pre_raw, contract=contract, contract_raw=contract_raw, expected_phase="ENV_PRE"
    )
    post = verify_receipt(
        post_raw, contract=contract, contract_raw=contract_raw, expected_phase="ENV_POST"
    )
    consistency_reasons: list[str] = []
    equal_top_level = (
        ("host_alias", "HOST_ALIAS_CHANGED"),
        ("host_identifier_sha256", "HOST_IDENTIFIER_CHANGED"),
        ("profile", "PROFILE_CHANGED"),
        ("scheduler_job_id", "SCHEDULER_JOB_CHANGED"),
        ("source_identity", "SOURCE_IDENTITY_CHANGED"),
        ("stable_identity", "STABLE_IDENTITY_CHANGED"),
        ("stable_identity_sha256", "STABLE_IDENTITY_HASH_CHANGED"),
        ("lock_observations", "LOCK_OBSERVATIONS_CHANGED"),
        ("runtime_import_failures", "RUNTIME_IMPORT_FAILURES_CHANGED"),
        (
            "software_runtime_semantic_binding",
            "SOFTWARE_RUNTIME_SEMANTIC_BINDING_CHANGED",
        ),
        ("sumo_probe_evidence", "SUMO_PROBE_EVIDENCE_CHANGED"),
        ("trusted_container_identity", "CONTAINER_IDENTITY_CHANGED"),
    )
    for field, reason in equal_top_level:
        if pre[field] != post[field]:
            consistency_reasons.append(reason)
    for field, reason in (
        ("run_id", "RUN_ID_CHANGED"),
        ("workload_id", "WORKLOAD_ID_CHANGED"),
        ("workload_spec_sha256", "WORKLOAD_SPEC_CHANGED"),
        ("process_nonce", "PROCESS_NONCE_CHANGED"),
        ("context_pid", "CONTEXT_PID_CHANGED"),
        ("collector_pid", "COLLECTOR_PID_CHANGED"),
    ):
        if pre["process_binding"][field] != post["process_binding"][field]:
            consistency_reasons.append(reason)
    if post["process_binding"]["monotonic_ns"] <= pre["process_binding"]["monotonic_ns"]:
        consistency_reasons.append("ENV_POST_NOT_STRICTLY_AFTER_ENV_PRE_MONOTONIC")

    formal_reasons = list(consistency_reasons)
    if (
        pre["evidence_mode"] != collector.FORMAL_MODE
        or post["evidence_mode"] != collector.FORMAL_MODE
    ):
        formal_reasons.append("PAIR_CONTAINS_DIAGNOSTIC_RECEIPT")
    if not pre["profile_assessment"]["formal_eligible"]:
        formal_reasons.append("ENV_PRE_FORMAL_PROFILE_INELIGIBLE")
    if not post["profile_assessment"]["formal_eligible"]:
        formal_reasons.append("ENV_POST_FORMAL_PROFILE_INELIGIBLE")
    result = post["workload_result"]
    if result["exit_code"] != contract["pair_policy"]["post_exit_code_required"]:
        formal_reasons.append("WORKLOAD_EXIT_CODE_NOT_ZERO")
    if result["result_manifest_sha256"] is None:
        formal_reasons.append("RESULT_MANIFEST_UNOBSERVED")
    formal_reasons.append(contract["trusted_launcher_policy"]["reason_code"])

    pair: dict[str, Any] = {
        "collector_pid": pre["process_binding"]["collector_pid"],
        "comparison_values": _comparison_values(pre, contract),
        "context_pid": pre["process_binding"]["context_pid"],
        "contract_sha256": sha256_bytes(contract_raw),
        "eligible": False,
        "formal_admission": False,
        "host_alias": pre["host_alias"],
        "host_identifier_sha256": pre["host_identifier_sha256"],
        "internal_consistency": not consistency_reasons,
        "internal_consistency_reason_codes": sorted(set(consistency_reasons)),
        "pair_self_hash_semantics": collector.SELF_HASH_SEMANTICS,
        "post_receipt_sha256": post["receipt_sha256"],
        "pre_receipt_sha256": pre["receipt_sha256"],
        "process_nonce": pre["process_binding"]["process_nonce"],
        "profile": pre["profile"],
        "reason_codes": sorted(set(formal_reasons)),
        "result_manifest_sha256": result["result_manifest_sha256"],
        "run_id": pre["process_binding"]["run_id"],
        "schema_version": contract["pair_schema_version"],
        "software_runtime_sha256": pre["software_runtime_sha256"],
        "source_identity": pre["source_identity"],
        "stable_identity_sha256": pre["stable_identity_sha256"],
        "workload_id": pre["process_binding"]["workload_id"],
        "workload_spec_sha256": pre["process_binding"]["workload_spec_sha256"],
    }
    pair["pair_sha256"] = sha256_value(pair)
    return pair


def verify_pair_artifact(
    raw: bytes,
    *,
    pre_raw: bytes,
    post_raw: bytes,
    contract: dict[str, Any],
    contract_raw: bytes,
) -> dict[str, Any]:
    """Replay both receipts and require the pair artifact to match byte-for-byte."""

    # Strict parsing supplies useful duplicate-key/canonical diagnostics, but
    # never supplies authority: the returned value is always the replay result.
    load_json_bytes(raw, name="v0.2 environment pair", require_canonical=True)
    rebuilt = verify_pair(
        pre_raw=pre_raw,
        post_raw=post_raw,
        contract=contract,
        contract_raw=contract_raw,
    )
    if raw != canonical_json_bytes(rebuilt):
        raise ComputeAuditError("pair artifact differs from raw-receipt replay")
    return rebuilt


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--contract", type=Path, default=DEFAULT_CONTRACT)
    parser.add_argument("--pre", type=Path, required=True)
    parser.add_argument("--post", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    contract, contract_raw = load_json_file(
        args.contract, name="compute runtime contract v0.2", require_canonical=False
    )
    collector._validate_contract(contract, contract_raw)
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

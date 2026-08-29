"""Verify the current project's strict PINN numerical-policy snapshot.

The verifier is deliberately non-authorizing.  It checks exact numerical
values exposed by a validated compute-environment v0.3 receipt, including
active native thread pools, but v0.3 cannot bind those values over a workload
or observe PyTorch compile invocations or the live uninitialized-memory fill
policy.  A matching snapshot therefore keeps compile, workload, RNG-application,
checkpoint, and uninitialized-memory-policy authority fail-closed.

This module performs no training, simulation, network access, subprocess
launch, package installation, environment mutation, CUDA call, or Torch
configuration change.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

if __package__:
    from scripts.remote import verify_compute_environment_v03 as environment_verifier
    from scripts.remote.compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        load_json_bytes,
        require_exact_keys,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )
else:  # pragma: no cover - direct CLI path
    import verify_compute_environment_v03 as environment_verifier
    from compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        load_json_bytes,
        require_exact_keys,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_POLICY = ROOT / "configs/environments/pinn_strict_numerical_policy_v0.1.json"
EXPECTED_POLICY_SHA256 = "148b5b0c54c6a39236fb357b0f0d1f05e04209f7b817939873315c248fa41aea"
EXPECTED_POLICY_BYTE_COUNT = 4507

EXPECTED_PYTORCH_POLICY = {
    "amp_active": False,
    "cudnn_allow_tf32": False,
    "cudnn_benchmark": False,
    "cudnn_deterministic": True,
    "default_dtype": "torch.float64",
    "deterministic_algorithms_enabled": True,
    "deterministic_algorithms_warn_only": False,
    "deterministic_debug_mode": 2,
    "deterministic_debug_mode_semantics": "error",
    "float32_matmul_precision": "highest",
    "matmul_allow_tf32": False,
    "torch_num_interop_threads": 1,
    "torch_num_threads": 1,
}
EXPECTED_FIXED_THREAD_ENVIRONMENT = {
    "BLIS_NUM_THREADS": "1",
    "MKL_NUM_THREADS": "1",
    "NUMEXPR_NUM_THREADS": "1",
    "OMP_NUM_THREADS": "1",
    "OPENBLAS_NUM_THREADS": "1",
    "VECLIB_MAXIMUM_THREADS": "1",
}
EXPECTED_DYNAMIC_THREAD_ENVIRONMENT = {
    "MKL_DYNAMIC": "FALSE",
    "OMP_DYNAMIC": "FALSE",
}
EXPECTED_FIXED_NUMERICAL_ENVIRONMENT = {
    "CUBLAS_WORKSPACE_CONFIG": ":4096:8",
    "NVIDIA_TF32_OVERRIDE": "0",
    "PYTHONHASHSEED": "0",
}
EXPECTED_AUTHORIZATION_BLOCKERS = [
    "PYTORCH_COMPILE_EXECUTION_BINDING_UNIMPLEMENTED",
    "PRELAUNCH_ENVIRONMENT_INHERITANCE_ATTESTATION_UNIMPLEMENTED",
    "WORKLOAD_EXECUTION_BINDING_UNIMPLEMENTED",
    "RNG_SEED_APPLICATION_ATTESTATION_UNIMPLEMENTED",
    "CHECKPOINT_ARTIFACT_REPLAY_UNIMPLEMENTED",
    "UNINITIALIZED_MEMORY_POLICY_READBACK_UNIMPLEMENTED",
]
EXPECTED_CURRENT_PROJECT_BINDING = {
    "portable_runtime_candidate": {
        "formal_eligible": False,
        "raw_sha256": "164f6ccbe231ae82a56ee37a3ae0ac1d19536b5d94ea462913aa4b6cb59f5786",
        "relative_path": "configs/environments/common_linux_portable_runtime_lock_v0.2.json",
        "research_execution_authorized": False,
        "schema_version": "COMMON_LINUX_PORTABLE_RUNTIME_LOCK-v0.2.1",
        "status": "DRAFT_BYTES_FROZEN_NOT_STAGED",
    },
    "pyproject": {
        "byte_count": 953,
        "raw_sha256": "78fe161af28bcbe9c7ed1cdcd4f92942e0854ef6f39ba09166585d29da87448a",
        "relative_path": "pyproject.toml",
    },
    "superseded_historical_pinn_lock_must_not_authorize_current_project": True,
    "supersession_record": {
        "raw_sha256": "c46ab5c2658ebb34ef51065ba99eaf1c632a7c606a74c77021b23f6711a3960e",
        "relative_path": ("configs/environments/pinn_gpu_runtime_lock_v0.1_supersession_v0.1.json"),
        "status": "ACTIVE_SUPERSESSION_RECORD",
    },
}
EXPECTED_EVIDENCE_ADAPTER = {
    "compute_environment_contract": {
        "raw_sha256": "a209971e70ebf763a0a7767fca451f355d7c1d04f0cfbcfe40ab12f297c17a0f",
        "relative_path": "configs/environments/compute_environment_identity_contract_v0.3.json",
        "schema_version": "COMPUTE_ENVIRONMENT_IDENTITY_CONTRACT-v0.3",
    },
    "numerical_evidence_path": "factor_axes.numerical_policy.evidence",
    "required_profile": "STRICT_GPU_REF",
    "scientific_libraries_evidence_path": "factor_axes.scientific_libraries.evidence",
    "supported_receipt_schema": "COMPUTE_ENVIRONMENT_RECEIPT-v0.3",
    "threadpool_readback_path": ("factor_axes.scientific_libraries.evidence.threadpool_runtime"),
}

POLICY_ROOT_KEYS = {
    "compile_execution_policy",
    "current_project_binding",
    "decision_policy",
    "domain_scope",
    "evidence_adapter",
    "limitations",
    "policy_id",
    "pytorch_policy",
    "schema_version",
    "status",
    "thread_policy",
}


class PinnNumericalPolicyError(ValueError):
    """The strict numerical policy or its snapshot evidence is malformed."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise PinnNumericalPolicyError(message)


def _mapping(value: Any) -> Mapping[str, Any] | None:
    return value if type(value) is dict else None


def _same_typed_json(actual: Any, expected: Any) -> bool:
    """Compare JSON-like values without Python's bool/int equality alias."""

    if type(actual) is not type(expected):
        return False
    if type(expected) is dict:
        return set(actual) == set(expected) and all(
            _same_typed_json(actual[key], expected[key]) for key in expected
        )
    if type(expected) is list:
        return len(actual) == len(expected) and all(
            _same_typed_json(actual_item, expected_item)
            for actual_item, expected_item in zip(actual, expected, strict=True)
        )
    return bool(actual == expected)


def validate_policy_document(policy: Mapping[str, Any]) -> Mapping[str, Any]:
    """Validate policy semantics independently from its frozen raw-byte hash."""

    try:
        require_exact_keys(policy, POLICY_ROOT_KEYS, name="strict numerical policy")
    except ComputeAuditError as exc:
        raise PinnNumericalPolicyError(str(exc)) from exc
    _require(
        policy["schema_version"] == "PINN_STRICT_NUMERICAL_POLICY-v0.1",
        "policy schema version differs",
    )
    _require(
        policy["policy_id"] == "urban-road-traffic-pinn-strict-numerical-policy-v0.1",
        "policy id differs",
    )
    _require(
        policy["status"] == "CURRENT_PROJECT_DRAFT_NONAUTHORIZING",
        "policy status differs",
    )
    _require(
        policy["domain_scope"] == "URBAN_ROAD_TRAFFIC_PINN_NUMERICAL_EXECUTION_ONLY",
        "policy domain differs",
    )
    _require(
        _same_typed_json(policy["pytorch_policy"], EXPECTED_PYTORCH_POLICY),
        "PyTorch policy differs",
    )

    thread = _mapping(policy["thread_policy"])
    _require(thread is not None, "thread policy must be an object")
    _require(
        set(thread)
        == {
            "actual_threadpool_readback_required",
            "dynamic_thread_environment",
            "fixed_numerical_environment",
            "fixed_thread_environment",
            "threadpool_record_num_threads",
            "threadpool_records_must_be_nonempty",
        },
        "thread policy keys differ",
    )
    _require(
        _same_typed_json(thread["fixed_thread_environment"], EXPECTED_FIXED_THREAD_ENVIRONMENT),
        "fixed thread environment differs",
    )
    _require(
        _same_typed_json(thread["dynamic_thread_environment"], EXPECTED_DYNAMIC_THREAD_ENVIRONMENT),
        "dynamic thread environment differs",
    )
    _require(
        _same_typed_json(
            thread["fixed_numerical_environment"], EXPECTED_FIXED_NUMERICAL_ENVIRONMENT
        ),
        "fixed numerical environment differs",
    )
    _require(thread["actual_threadpool_readback_required"] is True, "readback is optional")
    _require(thread["threadpool_records_must_be_nonempty"] is True, "empty pools allowed")
    _require(
        type(thread["threadpool_record_num_threads"]) is int
        and thread["threadpool_record_num_threads"] == 1,
        "threadpool thread count differs",
    )

    compile_policy = _mapping(policy["compile_execution_policy"])
    _require(compile_policy is not None, "compile policy must be an object")
    _require(
        _same_typed_json(
            compile_policy,
            {
                "configuration_only_success_never_authorizes_workload_execution": True,
                "eager_only_required": True,
                "required_execution_binding_state_for_future_admission": (
                    "IMPLEMENTED_AND_EAGER_ONLY"
                ),
                "torch_compile_allowed": False,
                "v0_3_actual_workload_compile_invocations_observed_expected": False,
                "v0_3_execution_binding_implemented_expected": False,
                "v0_3_status": "UNIMPLEMENTED_FAIL_CLOSED",
            },
        ),
        "compile policy is not fail-closed",
    )

    decision = _mapping(policy["decision_policy"])
    _require(decision is not None, "decision policy must be an object")
    _require(
        _same_typed_json(
            decision,
            {
                "configuration_compliance_is_diagnostic_only": True,
                "formal_execution_authorized": False,
                "hard_blockers_retained": EXPECTED_AUTHORIZATION_BLOCKERS,
                "research_claim_authorized": False,
            },
        ),
        "decision policy differs or grants authority",
    )

    limitations = _mapping(policy["limitations"])
    _require(limitations is not None and limitations, "limitations must be nonempty")
    _require(
        set(limitations)
        == {
            "checkpoint_input_or_output_bound",
            "compile_invocation_history_bound",
            "configuration_snapshot_proves_workload_lifetime_policy",
            "prelaunch_environment_inheritance_attestation_bound",
            "rng_application_bound",
            "scientific_input_consumption_bound",
            "uninitialized_memory_policy_readback_bound",
            "workload_execution_bound",
        },
        "limitation keys differ",
    )
    _require(all(value is False for value in limitations.values()), "a limitation was overclaimed")

    _require(
        _same_typed_json(policy["evidence_adapter"], EXPECTED_EVIDENCE_ADAPTER),
        "evidence adapter differs",
    )
    _require(
        _same_typed_json(policy["current_project_binding"], EXPECTED_CURRENT_PROJECT_BINDING),
        "current-project binding differs or grants authority",
    )
    return policy


def validate_policy_bytes(raw: bytes) -> Mapping[str, Any]:
    """Validate exact frozen policy bytes and semantic non-authorization."""

    _require(type(raw) is bytes, "policy input must be exact bytes")
    _require(len(raw) == EXPECTED_POLICY_BYTE_COUNT, "policy byte count differs")
    _require(sha256_bytes(raw) == EXPECTED_POLICY_SHA256, "policy raw SHA-256 differs")
    try:
        policy = load_json_bytes(raw, name="strict PINN numerical policy", require_canonical=False)
    except ComputeAuditError as exc:
        raise PinnNumericalPolicyError(str(exc)) from exc
    _require(raw.endswith(b"\n") and not raw.endswith(b"\n\n"), "policy framing differs")
    _require(b"\t" not in raw, "tab bytes are forbidden")
    return validate_policy_document(policy)


def verify_current_project_bindings(policy: Mapping[str, Any], *, root: Path = ROOT) -> None:
    """Bind the policy to the current project and non-admitted runtime candidate."""

    binding = _mapping(policy.get("current_project_binding"))
    _require(binding is not None, "current-project binding is missing")
    records = [
        binding.get("pyproject"),
        binding.get("portable_runtime_candidate"),
        binding.get("supersession_record"),
    ]
    for record in records:
        _require(type(record) is dict, "current-project binding record is malformed")
        relative = record.get("relative_path")
        expected_sha = record.get("raw_sha256")
        _require(type(relative) is str and relative, "binding path is malformed")
        _require(type(expected_sha) is str and len(expected_sha) == 64, "binding hash is malformed")
        try:
            raw = (root / relative).read_bytes()
        except OSError as exc:
            raise PinnNumericalPolicyError("bound current-project file is unreadable") from exc
        _require(sha256_bytes(raw) == expected_sha, f"bound file hash differs: {relative}")
        if "byte_count" in record:
            _require(type(record["byte_count"]) is int, "binding byte count is malformed")
            _require(len(raw) == record["byte_count"], f"bound file size differs: {relative}")

    _require(
        binding.get("superseded_historical_pinn_lock_must_not_authorize_current_project") is True,
        "historical supersession guard is absent",
    )
    runtime = binding["portable_runtime_candidate"]
    _require(runtime.get("formal_eligible") is False, "portable runtime was overclaimed")
    _require(runtime.get("research_execution_authorized") is False, "runtime was authorized")
    _require(
        runtime.get("status") == "DRAFT_BYTES_FROZEN_NOT_STAGED",
        "portable runtime status differs",
    )


def load_authoritative_policy(path: Path = DEFAULT_POLICY) -> Mapping[str, Any]:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise PinnNumericalPolicyError("cannot read strict numerical policy") from exc
    policy = validate_policy_bytes(raw)
    verify_current_project_bindings(policy)
    return policy


def _policy_from_exact_raw(policy_raw: bytes | None) -> tuple[Mapping[str, Any], str]:
    if policy_raw is None:
        try:
            policy_raw = DEFAULT_POLICY.read_bytes()
        except OSError as exc:
            raise PinnNumericalPolicyError("cannot read strict numerical policy") from exc
    policy = validate_policy_bytes(policy_raw)
    verify_current_project_bindings(policy)
    return policy, sha256_bytes(policy_raw)


def _environment_record_matches(record: Any, expected: str) -> bool:
    if type(record) is not dict:
        return False
    integer_value = int(expected) if expected.isdecimal() else None
    return (
        record.get("present") is True
        and record.get("explicit_empty") is False
        and _same_typed_json(record.get("integer_value"), integer_value)
        and _same_typed_json(record.get("safe_exact_value"), expected)
        and _same_typed_json(record.get("value_sha256"), sha256_bytes(expected.encode("utf-8")))
    )


def _add_if_mismatch(
    reasons: list[str], mapping: Mapping[str, Any], key: str, expected: Any, code: str
) -> None:
    actual = mapping.get(key)
    if not _same_typed_json(actual, expected):
        reasons.append(code)


def evaluate_snapshot(
    *,
    profile: Any,
    numerical_evidence: Any,
    scientific_libraries_evidence: Any,
    policy_raw: bytes | None = None,
) -> dict[str, Any]:
    """Evaluate exact v0.3 snapshot values without granting workload authority."""

    policy, policy_raw_sha256 = _policy_from_exact_raw(policy_raw)
    reasons: list[str] = []
    if not _same_typed_json(profile, "STRICT_GPU_REF"):
        reasons.append("PROFILE_NOT_STRICT_GPU_REF")

    numerical = _mapping(numerical_evidence)
    if numerical is None:
        reasons.append("NUMERICAL_EVIDENCE_MALFORMED")
        numerical = {}
    environment = _mapping(numerical.get("thread_environment"))
    if environment is None:
        reasons.append("THREAD_ENVIRONMENT_MALFORMED")
        environment = {}
    for name, expected in {
        **EXPECTED_FIXED_THREAD_ENVIRONMENT,
        **EXPECTED_DYNAMIC_THREAD_ENVIRONMENT,
        **EXPECTED_FIXED_NUMERICAL_ENVIRONMENT,
    }.items():
        if not _environment_record_matches(environment.get(name), expected):
            reasons.append(f"THREAD_ENVIRONMENT_{name}_MISMATCH")

    torch = _mapping(numerical.get("torch"))
    if torch is None:
        reasons.append("PYTORCH_NUMERICAL_EVIDENCE_MALFORMED")
        torch = {}
    if torch.get("available") is not True:
        reasons.append("PYTORCH_RUNTIME_UNAVAILABLE")

    determinism = _mapping(torch.get("determinism"))
    if determinism is None:
        reasons.append("PYTORCH_DETERMINISM_EVIDENCE_MALFORMED")
        determinism = {}
    for key, expected, code in (
        ("algorithms_enabled", True, "DETERMINISTIC_ALGORITHMS_NOT_ENABLED"),
        ("algorithms_warn_only", False, "DETERMINISTIC_ALGORITHMS_WARN_ONLY_NOT_FALSE"),
        ("cudnn_benchmark", False, "CUDNN_BENCHMARK_NOT_FALSE"),
        ("cudnn_deterministic", True, "CUDNN_DETERMINISTIC_NOT_TRUE"),
        ("debug_mode", 2, "DETERMINISTIC_DEBUG_MODE_NOT_ERROR"),
    ):
        _add_if_mismatch(reasons, determinism, key, expected, code)

    dtype = _mapping(torch.get("dtype_policy"))
    if dtype is None:
        reasons.append("PYTORCH_DTYPE_EVIDENCE_MALFORMED")
        dtype = {}
    for key, expected, code in (
        ("amp_active", False, "AMP_ACTIVE_NOT_FALSE"),
        ("cudnn_allow_tf32", False, "CUDNN_TF32_NOT_FALSE"),
        ("default_dtype", "torch.float64", "DEFAULT_DTYPE_NOT_FLOAT64"),
        ("float32_matmul_precision", "highest", "FLOAT32_MATMUL_PRECISION_NOT_HIGHEST"),
        ("matmul_allow_tf32", False, "CUDA_MATMUL_TF32_NOT_FALSE"),
    ):
        _add_if_mismatch(reasons, dtype, key, expected, code)

    threads = _mapping(torch.get("thread_policy"))
    if threads is None:
        reasons.append("PYTORCH_THREAD_EVIDENCE_MALFORMED")
        threads = {}
    for key, code in (
        ("inter_op_threads", "PYTORCH_INTER_OP_THREADS_NOT_ONE"),
        ("intra_op_threads", "PYTORCH_INTRA_OP_THREADS_NOT_ONE"),
    ):
        _add_if_mismatch(reasons, threads, key, 1, code)

    compile_policy = _mapping(torch.get("compile_policy"))
    if compile_policy is None:
        reasons.append("PYTORCH_COMPILE_EVIDENCE_MALFORMED")
        compile_policy = {}
    if compile_policy.get("actual_workload_compile_invocations_observed") is not False:
        reasons.append("PYTORCH_COMPILE_OBSERVATION_SEMANTICS_UNSUPPORTED")
    if compile_policy.get("execution_binding_implemented") is not False:
        reasons.append("PYTORCH_COMPILE_BINDING_CLAIM_UNSUPPORTED")
    for key in ("backend", "dynamic", "fullgraph", "options_sha256"):
        if key not in compile_policy or compile_policy.get(key) is not None:
            reasons.append(f"PYTORCH_COMPILE_{key.upper()}_NOT_NULL")

    scientific = _mapping(scientific_libraries_evidence)
    if scientific is None:
        reasons.append("SCIENTIFIC_LIBRARIES_EVIDENCE_MALFORMED")
        scientific = {}
    threadpool = _mapping(scientific.get("threadpool_runtime"))
    if threadpool is None:
        reasons.append("THREADPOOL_READBACK_MALFORMED")
        threadpool = {}
    if threadpool.get("probe_ok") is not True:
        reasons.append("THREADPOOL_PROBE_NOT_OK")
    records = threadpool.get("records")
    if type(records) is not list:
        reasons.append("THREADPOOL_RECORDS_MALFORMED")
        records = []
    if not records:
        reasons.append("THREADPOOL_RECORDS_EMPTY")
    for index, record in enumerate(records):
        if type(record) is not dict:
            reasons.append(f"THREADPOOL_RECORD_{index}_MALFORMED")
        elif type(record.get("num_threads")) is not int or record["num_threads"] != 1:
            reasons.append(f"THREADPOOL_RECORD_{index}_NUM_THREADS_NOT_ONE")
    records_digest = threadpool.get("records_sha256")
    if type(records_digest) is not str or records_digest != sha256_value(records):
        reasons.append("THREADPOOL_RECORD_SET_HASH_MISMATCH")

    configuration_reasons = sorted(set(reasons))
    configuration_compliant = not configuration_reasons
    return {
        "authorization_blockers": list(EXPECTED_AUTHORIZATION_BLOCKERS),
        "compile_execution_binding_status": "UNIMPLEMENTED_FAIL_CLOSED",
        "configuration_compliant": configuration_compliant,
        "configuration_reason_codes": configuration_reasons,
        "configuration_status": (
            "VERIFIED_SNAPSHOT_NONAUTHORIZING"
            if configuration_compliant
            else "REJECTED_SNAPSHOT_NONAUTHORIZING"
        ),
        "policy_id": policy["policy_id"],
        "policy_raw_sha256": policy_raw_sha256,
        "research_claim_authorized": False,
        "schema_version": "PINN_STRICT_NUMERICAL_DECISION-v0.1",
        "snapshot_scope_only": True,
        "source_receipt_phase": None,
        "source_receipt_raw_sha256": None,
        "upstream_receipt_replay_verified": False,
        "workload_execution_authorized": False,
    }


def evaluate_receipt_raw(
    raw: bytes,
    *,
    expected_phase: str,
    policy_raw: bytes | None = None,
) -> dict[str, Any]:
    """Replay a full v0.3 receipt before evaluating its numerical snapshot."""

    try:
        receipt = environment_verifier.verify_receipt(raw, expected_phase=expected_phase)
    except ComputeAuditError as exc:
        raise PinnNumericalPolicyError(str(exc)) from exc
    decision = evaluate_snapshot(
        profile=receipt["profile"],
        numerical_evidence=receipt["factor_axes"]["numerical_policy"]["evidence"],
        scientific_libraries_evidence=receipt["factor_axes"]["scientific_libraries"]["evidence"],
        policy_raw=policy_raw,
    )
    decision["source_receipt_phase"] = expected_phase
    decision["source_receipt_raw_sha256"] = sha256_bytes(raw)
    decision["upstream_receipt_replay_verified"] = True
    return decision


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy", type=Path, default=DEFAULT_POLICY)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--contract-only", action="store_true")
    mode.add_argument("--receipt", type=Path)
    parser.add_argument("--phase", choices=("ENV_PRE", "ENV_POST"))
    parser.add_argument("--output", type=Path)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        raw = args.policy.read_bytes()
        policy = validate_policy_bytes(raw)
        verify_current_project_bindings(policy)
        if args.contract_only:
            if args.phase is not None or args.output is not None:
                raise PinnNumericalPolicyError("contract-only mode forbids phase and output")
            return 0
        if args.phase is None:
            raise PinnNumericalPolicyError("receipt mode requires --phase")
        decision = evaluate_receipt_raw(
            args.receipt.read_bytes(), expected_phase=args.phase, policy_raw=raw
        )
        output = canonical_json_bytes(decision)
        if args.output is None:
            sys.stdout.buffer.write(output)
        else:
            write_exclusive(args.output, output)
    except (OSError, PinnNumericalPolicyError) as exc:
        print(f"strict PINN numerical-policy verification failed: {exc}", file=sys.stderr)
        return 2
    # Configuration can be verified, but v0.1 deliberately cannot authorize a
    # workload while compile execution, workload, RNG, and checkpoint binding
    # remain unimplemented.
    return 3 if decision["configuration_compliant"] else 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

from __future__ import annotations

import ast
import copy
import hashlib
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from scripts.remote import verify_pinn_strict_numerical_policy_v01 as verifier
from scripts.remote.compute_audit_common import ComputeAuditError, sha256_value

ROOT = Path(__file__).resolve().parents[2]
POLICY_PATH = ROOT / "configs/environments/pinn_strict_numerical_policy_v0.1.json"
SCRIPT_PATH = ROOT / "scripts/remote/verify_pinn_strict_numerical_policy_v01.py"


class StringAlias(str):
    """Adversarial string subclass that must not satisfy exact snapshot types."""


def _sha_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _environment_record(value: str) -> dict[str, Any]:
    return {
        "explicit_empty": False,
        "integer_value": int(value) if value.isdecimal() else None,
        "present": True,
        "safe_exact_value": value,
        "value_sha256": _sha_text(value),
    }


def _snapshot() -> tuple[dict[str, Any], dict[str, Any]]:
    environment = {
        name: _environment_record(value)
        for name, value in {
            **verifier.EXPECTED_FIXED_THREAD_ENVIRONMENT,
            **verifier.EXPECTED_DYNAMIC_THREAD_ENVIRONMENT,
            **verifier.EXPECTED_FIXED_NUMERICAL_ENVIRONMENT,
        }.items()
    }
    numerical = {
        "thread_environment": environment,
        "torch": {
            "available": True,
            "compile_policy": {
                "actual_workload_compile_invocations_observed": False,
                "backend": None,
                "dynamic": None,
                "execution_binding_implemented": False,
                "fullgraph": None,
                "options_sha256": None,
            },
            "determinism": {
                "algorithms_enabled": True,
                "algorithms_warn_only": False,
                "cudnn_benchmark": False,
                "cudnn_deterministic": True,
                "debug_mode": 2,
            },
            "dtype_policy": {
                "amp_active": False,
                "cudnn_allow_tf32": False,
                "default_dtype": "torch.float64",
                "float32_matmul_precision": "highest",
                "matmul_allow_tf32": False,
            },
            "thread_policy": {
                "inter_op_threads": 1,
                "intra_op_threads": 1,
            },
        },
    }
    records = [
        {
            "file_name": "libopenblas.so",
            "file_sha256": "a" * 64,
            "internal_api": "openblas",
            "num_threads": 1,
            "resolved_path_sha256": "b" * 64,
            "threading_layer": "pthreads",
            "user_api": "blas",
            "version": "0.3.31",
        }
    ]
    scientific = {
        "threadpool_runtime": {
            "error_message_sha256": None,
            "error_type": None,
            "probe_ok": True,
            "records": records,
            "records_sha256": sha256_value(records),
        }
    }
    return numerical, scientific


def _evaluate(
    numerical: dict[str, Any], scientific: dict[str, Any], *, profile: Any = "STRICT_GPU_REF"
) -> dict[str, Any]:
    return verifier.evaluate_snapshot(
        profile=profile,
        numerical_evidence=numerical,
        scientific_libraries_evidence=scientific,
        policy_raw=POLICY_PATH.read_bytes(),
    )


def test_frozen_current_project_policy_and_bindings_validate() -> None:
    raw = POLICY_PATH.read_bytes()
    policy = verifier.validate_policy_bytes(raw)
    verifier.verify_current_project_bindings(policy)
    assert len(raw) == verifier.EXPECTED_POLICY_BYTE_COUNT
    assert hashlib.sha256(raw).hexdigest() == verifier.EXPECTED_POLICY_SHA256
    assert policy["pytorch_policy"] == verifier.EXPECTED_PYTORCH_POLICY
    assert policy["thread_policy"]["threadpool_record_num_threads"] == 1
    assert policy["compile_execution_policy"]["torch_compile_allowed"] is False
    assert policy["decision_policy"]["formal_execution_authorized"] is False
    assert (
        "UNINITIALIZED_MEMORY_POLICY_READBACK_UNIMPLEMENTED"
        in policy["decision_policy"]["hard_blockers_retained"]
    )
    assert (
        "PRELAUNCH_ENVIRONMENT_INHERITANCE_ATTESTATION_UNIMPLEMENTED"
        in policy["decision_policy"]["hard_blockers_retained"]
    )
    assert policy["thread_policy"]["fixed_numerical_environment"]["PYTHONHASHSEED"] == "0"
    assert policy["limitations"]["uninitialized_memory_policy_readback_bound"] is False
    assert policy["limitations"]["prelaunch_environment_inheritance_attestation_bound"] is False


def test_matching_snapshot_is_diagnostic_and_never_authorizing() -> None:
    numerical, scientific = _snapshot()
    result = _evaluate(numerical, scientific)
    assert result["configuration_compliant"] is True
    assert result["configuration_reason_codes"] == []
    assert result["configuration_status"] == "VERIFIED_SNAPSHOT_NONAUTHORIZING"
    assert result["compile_execution_binding_status"] == "UNIMPLEMENTED_FAIL_CLOSED"
    assert result["policy_raw_sha256"] == verifier.EXPECTED_POLICY_SHA256
    assert result["upstream_receipt_replay_verified"] is False
    assert result["source_receipt_raw_sha256"] is None
    assert result["workload_execution_authorized"] is False
    assert result["research_claim_authorized"] is False
    assert result["authorization_blockers"] == verifier.EXPECTED_AUTHORIZATION_BLOCKERS


def test_snapshot_evaluation_rejects_reconstructed_policy_mapping_provenance() -> None:
    numerical, scientific = _snapshot()
    reconstructed = verifier.validate_policy_bytes(POLICY_PATH.read_bytes())
    with pytest.raises(verifier.PinnNumericalPolicyError, match="exact bytes"):
        verifier.evaluate_snapshot(
            profile="STRICT_GPU_REF",
            numerical_evidence=numerical,
            scientific_libraries_evidence=scientific,
            policy_raw=reconstructed,  # type: ignore[arg-type]
        )


def test_snapshot_evaluation_rejects_profile_string_subclass() -> None:
    numerical, scientific = _snapshot()

    result = _evaluate(numerical, scientific, profile=StringAlias("STRICT_GPU_REF"))

    assert "PROFILE_NOT_STRICT_GPU_REF" in result["configuration_reason_codes"]
    assert result["configuration_compliant"] is False


@pytest.mark.parametrize(
    ("section", "field", "reason"),
    [
        ("dtype_policy", "default_dtype", "DEFAULT_DTYPE_NOT_FLOAT64"),
        (
            "dtype_policy",
            "float32_matmul_precision",
            "FLOAT32_MATMUL_PRECISION_NOT_HIGHEST",
        ),
    ],
)
def test_snapshot_evaluation_rejects_torch_string_subclasses(
    section: str, field: str, reason: str
) -> None:
    numerical, scientific = _snapshot()
    original = numerical["torch"][section][field]
    numerical["torch"][section][field] = StringAlias(original)

    result = _evaluate(numerical, scientific)

    assert reason in result["configuration_reason_codes"]
    assert result["configuration_compliant"] is False


@pytest.mark.parametrize("field", ["safe_exact_value", "value_sha256"])
def test_snapshot_evaluation_rejects_environment_string_subclasses(field: str) -> None:
    numerical, scientific = _snapshot()
    record = numerical["thread_environment"]["OMP_NUM_THREADS"]
    record[field] = StringAlias(record[field])

    result = _evaluate(numerical, scientific)

    assert "THREAD_ENVIRONMENT_OMP_NUM_THREADS_MISMATCH" in result["configuration_reason_codes"]
    assert result["configuration_compliant"] is False


def test_full_receipt_adapter_binds_upstream_replayed_raw_bytes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    numerical, scientific = _snapshot()
    receipt = {
        "factor_axes": {
            "numerical_policy": {"evidence": numerical},
            "scientific_libraries": {"evidence": scientific},
        },
        "profile": "STRICT_GPU_REF",
    }
    monkeypatch.setattr(
        verifier.environment_verifier,
        "verify_receipt",
        lambda raw, *, expected_phase: receipt,
    )
    raw = b"synthetic-upstream-validated-receipt\n"
    result = verifier.evaluate_receipt_raw(
        raw,
        expected_phase="ENV_PRE",
        policy_raw=POLICY_PATH.read_bytes(),
    )
    assert result["configuration_compliant"] is True
    assert result["upstream_receipt_replay_verified"] is True
    assert result["source_receipt_phase"] == "ENV_PRE"
    assert result["source_receipt_raw_sha256"] == hashlib.sha256(raw).hexdigest()
    assert result["workload_execution_authorized"] is False


def test_full_receipt_adapter_propagates_upstream_replay_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(raw: bytes, *, expected_phase: str) -> None:
        raise ComputeAuditError("upstream receipt rejected")

    monkeypatch.setattr(verifier.environment_verifier, "verify_receipt", fail)
    with pytest.raises(verifier.PinnNumericalPolicyError, match="upstream receipt rejected"):
        verifier.evaluate_receipt_raw(
            b"invalid",
            expected_phase="ENV_POST",
            policy_raw=POLICY_PATH.read_bytes(),
        )


@pytest.mark.parametrize(
    ("section", "field", "bad_value", "reason"),
    [
        ("determinism", "algorithms_enabled", False, "DETERMINISTIC_ALGORITHMS_NOT_ENABLED"),
        (
            "determinism",
            "algorithms_warn_only",
            True,
            "DETERMINISTIC_ALGORITHMS_WARN_ONLY_NOT_FALSE",
        ),
        ("determinism", "cudnn_benchmark", True, "CUDNN_BENCHMARK_NOT_FALSE"),
        ("determinism", "cudnn_deterministic", False, "CUDNN_DETERMINISTIC_NOT_TRUE"),
        ("determinism", "debug_mode", 1, "DETERMINISTIC_DEBUG_MODE_NOT_ERROR"),
        ("dtype_policy", "amp_active", True, "AMP_ACTIVE_NOT_FALSE"),
        ("dtype_policy", "cudnn_allow_tf32", True, "CUDNN_TF32_NOT_FALSE"),
        ("dtype_policy", "default_dtype", "torch.float32", "DEFAULT_DTYPE_NOT_FLOAT64"),
        (
            "dtype_policy",
            "float32_matmul_precision",
            "high",
            "FLOAT32_MATMUL_PRECISION_NOT_HIGHEST",
        ),
        ("dtype_policy", "matmul_allow_tf32", True, "CUDA_MATMUL_TF32_NOT_FALSE"),
        ("thread_policy", "inter_op_threads", 2, "PYTORCH_INTER_OP_THREADS_NOT_ONE"),
        ("thread_policy", "intra_op_threads", 2, "PYTORCH_INTRA_OP_THREADS_NOT_ONE"),
    ],
)
def test_each_required_torch_readback_fails_closed(
    section: str, field: str, bad_value: Any, reason: str
) -> None:
    numerical, scientific = _snapshot()
    numerical["torch"][section][field] = bad_value
    result = _evaluate(numerical, scientific)
    assert result["configuration_compliant"] is False
    assert reason in result["configuration_reason_codes"]
    assert result["workload_execution_authorized"] is False


@pytest.mark.parametrize(
    ("section", "field", "bad_value", "reason"),
    [
        ("determinism", "algorithms_enabled", 1, "DETERMINISTIC_ALGORITHMS_NOT_ENABLED"),
        (
            "determinism",
            "algorithms_warn_only",
            0,
            "DETERMINISTIC_ALGORITHMS_WARN_ONLY_NOT_FALSE",
        ),
        ("dtype_policy", "amp_active", 0, "AMP_ACTIVE_NOT_FALSE"),
        ("thread_policy", "inter_op_threads", True, "PYTORCH_INTER_OP_THREADS_NOT_ONE"),
        ("thread_policy", "intra_op_threads", True, "PYTORCH_INTRA_OP_THREADS_NOT_ONE"),
    ],
)
def test_boolean_and_integer_types_cannot_alias_policy_values(
    section: str, field: str, bad_value: Any, reason: str
) -> None:
    numerical, scientific = _snapshot()
    numerical["torch"][section][field] = bad_value
    result = _evaluate(numerical, scientific)
    assert reason in result["configuration_reason_codes"]


@pytest.mark.parametrize(
    "name",
    sorted(
        {
            **verifier.EXPECTED_FIXED_THREAD_ENVIRONMENT,
            **verifier.EXPECTED_DYNAMIC_THREAD_ENVIRONMENT,
            **verifier.EXPECTED_FIXED_NUMERICAL_ENVIRONMENT,
        }
    ),
)
def test_each_prelaunch_numerical_environment_value_is_required(name: str) -> None:
    numerical, scientific = _snapshot()
    numerical["thread_environment"][name]["present"] = False
    result = _evaluate(numerical, scientific)
    assert f"THREAD_ENVIRONMENT_{name}_MISMATCH" in result["configuration_reason_codes"]


@pytest.mark.parametrize("tampered_field", ["integer_value", "safe_exact_value", "value_sha256"])
def test_thread_environment_exact_value_and_digest_must_agree(tampered_field: str) -> None:
    numerical, scientific = _snapshot()
    record = numerical["thread_environment"]["OMP_NUM_THREADS"]
    record[tampered_field] = "tampered"
    result = _evaluate(numerical, scientific)
    assert "THREAD_ENVIRONMENT_OMP_NUM_THREADS_MISMATCH" in result["configuration_reason_codes"]


@pytest.mark.parametrize(
    ("field", "bad_value", "reason"),
    [
        (
            "actual_workload_compile_invocations_observed",
            True,
            "PYTORCH_COMPILE_OBSERVATION_SEMANTICS_UNSUPPORTED",
        ),
        (
            "execution_binding_implemented",
            True,
            "PYTORCH_COMPILE_BINDING_CLAIM_UNSUPPORTED",
        ),
        ("backend", "inductor", "PYTORCH_COMPILE_BACKEND_NOT_NULL"),
        ("dynamic", False, "PYTORCH_COMPILE_DYNAMIC_NOT_NULL"),
        ("fullgraph", True, "PYTORCH_COMPILE_FULLGRAPH_NOT_NULL"),
        ("options_sha256", "a" * 64, "PYTORCH_COMPILE_OPTIONS_SHA256_NOT_NULL"),
    ],
)
def test_compile_evidence_never_upgrades_unimplemented_binding(
    field: str, bad_value: Any, reason: str
) -> None:
    numerical, scientific = _snapshot()
    numerical["torch"]["compile_policy"][field] = bad_value
    result = _evaluate(numerical, scientific)
    assert reason in result["configuration_reason_codes"]
    assert result["compile_execution_binding_status"] == "UNIMPLEMENTED_FAIL_CLOSED"
    assert result["workload_execution_authorized"] is False


@pytest.mark.parametrize(
    ("mutation", "reason"),
    [
        ("probe_false", "THREADPOOL_PROBE_NOT_OK"),
        ("empty", "THREADPOOL_RECORDS_EMPTY"),
        ("two_threads", "THREADPOOL_RECORD_0_NUM_THREADS_NOT_ONE"),
        ("boolean_thread", "THREADPOOL_RECORD_0_NUM_THREADS_NOT_ONE"),
        ("malformed_record", "THREADPOOL_RECORD_0_MALFORMED"),
        ("hash_tamper", "THREADPOOL_RECORD_SET_HASH_MISMATCH"),
    ],
)
def test_actual_threadpool_readback_fails_closed(mutation: str, reason: str) -> None:
    numerical, scientific = _snapshot()
    threadpool = scientific["threadpool_runtime"]
    if mutation == "probe_false":
        threadpool["probe_ok"] = False
    elif mutation == "empty":
        threadpool["records"] = []
        threadpool["records_sha256"] = sha256_value([])
    elif mutation == "two_threads":
        threadpool["records"][0]["num_threads"] = 2
        threadpool["records_sha256"] = sha256_value(threadpool["records"])
    elif mutation == "boolean_thread":
        threadpool["records"][0]["num_threads"] = True
        threadpool["records_sha256"] = sha256_value(threadpool["records"])
    elif mutation == "malformed_record":
        threadpool["records"] = ["not-an-object"]
        threadpool["records_sha256"] = sha256_value(threadpool["records"])
    else:
        threadpool["records_sha256"] = "0" * 64
    result = _evaluate(numerical, scientific)
    assert reason in result["configuration_reason_codes"]


def test_wrong_profile_and_unavailable_torch_are_rejected() -> None:
    numerical, scientific = _snapshot()
    numerical["torch"]["available"] = False
    result = _evaluate(numerical, scientific, profile="STRICT_CPU_REF")
    assert "PROFILE_NOT_STRICT_GPU_REF" in result["configuration_reason_codes"]
    assert "PYTORCH_RUNTIME_UNAVAILABLE" in result["configuration_reason_codes"]


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("pytorch_policy", "default_dtype"), "torch.float32"),
        (("pytorch_policy", "deterministic_algorithms_enabled"), False),
        (("pytorch_policy", "deterministic_algorithms_warn_only"), True),
        (("pytorch_policy", "cudnn_deterministic"), False),
        (("pytorch_policy", "cudnn_benchmark"), True),
        (("pytorch_policy", "amp_active"), True),
        (("pytorch_policy", "matmul_allow_tf32"), True),
        (("pytorch_policy", "cudnn_allow_tf32"), True),
        (("pytorch_policy", "torch_num_threads"), 2),
        (("pytorch_policy", "torch_num_interop_threads"), 2),
        (("compile_execution_policy", "torch_compile_allowed"), True),
        (("compile_execution_policy", "eager_only_required"), False),
        (
            (
                "compile_execution_policy",
                "configuration_only_success_never_authorizes_workload_execution",
            ),
            False,
        ),
        (
            ("compile_execution_policy", "v0_3_execution_binding_implemented_expected"),
            True,
        ),
        (("decision_policy", "formal_execution_authorized"), True),
        (("decision_policy", "research_claim_authorized"), True),
        (("limitations", "workload_execution_bound"), True),
        (("limitations", "rng_application_bound"), True),
        (("limitations", "checkpoint_input_or_output_bound"), True),
        (("limitations", "uninitialized_memory_policy_readback_bound"), True),
        (("limitations", "prelaunch_environment_inheritance_attestation_bound"), True),
        (
            ("current_project_binding", "portable_runtime_candidate", "formal_eligible"),
            True,
        ),
        (
            (
                "current_project_binding",
                "portable_runtime_candidate",
                "research_execution_authorized",
            ),
            True,
        ),
        (("evidence_adapter", "required_profile"), "STRICT_CPU_REF"),
    ],
)
def test_policy_semantics_reject_each_authority_or_numeric_drift(
    path: tuple[str, ...], value: Any
) -> None:
    policy = copy.deepcopy(verifier.validate_policy_bytes(POLICY_PATH.read_bytes()))
    target = policy
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    with pytest.raises(verifier.PinnNumericalPolicyError):
        verifier.validate_policy_document(policy)


@pytest.mark.parametrize(
    ("path", "alias_value"),
    [
        (("pytorch_policy", "torch_num_threads"), True),
        (("pytorch_policy", "torch_num_interop_threads"), True),
        (("pytorch_policy", "amp_active"), 0),
        (("pytorch_policy", "cudnn_allow_tf32"), 0),
        (("pytorch_policy", "cudnn_benchmark"), 0),
        (("pytorch_policy", "cudnn_deterministic"), 1),
        (("pytorch_policy", "deterministic_algorithms_enabled"), 1),
        (("pytorch_policy", "deterministic_algorithms_warn_only"), 0),
        (("pytorch_policy", "matmul_allow_tf32"), 0),
        (("compile_execution_policy", "torch_compile_allowed"), 0),
        (("compile_execution_policy", "eager_only_required"), 1),
        (("decision_policy", "formal_execution_authorized"), 0),
        (("decision_policy", "research_claim_authorized"), 0),
        (
            ("current_project_binding", "portable_runtime_candidate", "formal_eligible"),
            0,
        ),
        (
            (
                "current_project_binding",
                "portable_runtime_candidate",
                "research_execution_authorized",
            ),
            0,
        ),
    ],
)
def test_policy_document_rejects_python_bool_integer_equality_aliases(
    path: tuple[str, ...], alias_value: Any
) -> None:
    policy = copy.deepcopy(verifier.validate_policy_bytes(POLICY_PATH.read_bytes()))
    target = policy
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = alias_value
    with pytest.raises(verifier.PinnNumericalPolicyError):
        verifier.validate_policy_document(policy)


def test_raw_policy_tampering_is_rejected_before_use() -> None:
    raw = POLICY_PATH.read_bytes()
    tampered = raw.replace(b"torch.float64", b"torch.float32")
    assert len(tampered) == len(raw)
    with pytest.raises(verifier.PinnNumericalPolicyError, match="SHA-256"):
        verifier.validate_policy_bytes(tampered)


def test_contract_only_cli_validates_without_running_science(tmp_path: Path) -> None:
    completed = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--contract-only"],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == ""
    assert list(tmp_path.iterdir()) == []


def test_verifier_source_has_no_scientific_execution_or_environment_mutation() -> None:
    tree = ast.parse(SCRIPT_PATH.read_text(encoding="utf-8"))
    forbidden_calls = {
        "simulationStep",
        "Popen",
        "run",
        "check_call",
        "check_output",
        "system",
        "set_default_dtype",
        "set_num_threads",
        "set_num_interop_threads",
        "use_deterministic_algorithms",
    }
    calls = {
        node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, (ast.Attribute, ast.Name))
    }
    assert forbidden_calls.isdisjoint(calls)
    assert "torch" not in {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.Import, ast.ImportFrom))
        for alias in node.names
    }

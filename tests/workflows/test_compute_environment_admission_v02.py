from __future__ import annotations

import copy
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from scripts.remote import collect_compute_environment_v02 as collector
from scripts.remote import verify_compute_environment_v02 as verifier
from scripts.remote.compute_audit_common import (
    ComputeAuditError,
    canonical_json_bytes,
    hash_records,
    load_json_file,
    sha256_bytes,
    sha256_value,
)

ROOT = Path(__file__).resolve().parents[2]
CONTRACT_PATH = ROOT / "configs/environments/compute_runtime_contract_v0.2.json"


def _sha(label: str) -> str:
    return sha256_bytes(label.encode("ascii"))


def _contract() -> tuple[dict[str, Any], bytes]:
    contract, raw = load_json_file(CONTRACT_PATH, name="v0.2 contract", require_canonical=False)
    collector._validate_contract(contract, raw)
    return contract, raw


def _imports() -> list[dict[str, Any]]:
    return [
        {
            "available": name in {"numpy", "sumolib", "traci"},
            "module": name,
            "origin_file_name": f"{name}.py",
            "origin_file_sha256": _sha(f"{name}-file"),
            "origin_path_sha256": _sha(f"{name}-path"),
            "package_version": "1.0" if name in {"numpy", "sumolib", "traci"} else None,
        }
        for name in collector.inventory.IMPORT_NAMES
    ]


def _stable(contract: dict[str, Any], source: dict[str, Any]) -> dict[str, Any]:
    cpu_body: dict[str, Any] = {
        "architecture": "x86_64",
        "family": "6",
        "flags": ["avx", "avx2", "sse2"],
        "logical_cpu_count": 8,
        "microcode": "0x1",
        "model": "1",
        "model_name": "test-cpu",
        "sockets": "1",
        "stepping": "1",
        "threads_per_core": "2",
        "vendor": "test-vendor",
    }
    cpu_body["identity_sha256"] = sha256_value(cpu_body)
    gpu_body: dict[str, Any] = {"count": 0, "devices": [], "probe_ok": False}
    gpu_body["identity_sha256"] = sha256_value(gpu_body)
    topology = [[index, 0, 0, index // 2] for index in range(8)]
    libraries = [{"file_name": "libopenblas.so", "sha256": _sha("blas")}]
    lock_files = [
        {
            "relative_path": "configs/environments/t2_sumo_server_runtime_lock_v0.1.yaml",
            "sha256": "ec191cc22a50e6af7f28f92406479a908ead0934d7100abd454c4dbcf08a41eb",
        }
    ]
    torch_build = {
        "build_cuda_version": None,
        "cudnn_version": None,
        "nccl_version": None,
        "torch_git_version": None,
        "torch_version": None,
    }
    thread = {name: None for name in contract["thread_environment_allowlist"]}
    for name in contract["numeric_environment_policy"]["fixed_thread_count_environment_variables"]:
        thread[name] = "1"
    thread["CUBLAS_WORKSPACE_CONFIG"] = ":4096:8"
    thread["CUDA_VISIBLE_DEVICES"] = ""
    thread["MKL_DYNAMIC"] = "FALSE"
    thread["OMP_DYNAMIC"] = "FALSE"
    thread["PYTHONHASHSEED"] = "12345"
    return {
        "blas_runtime": {
            "actual_loaded_library_probe_supported": True,
            "loaded_libraries": libraries,
            "loaded_library_set_sha256": hash_records(libraries),
            "numpy_available": True,
            "numpy_config_sha256": _sha("numpy-config"),
            "probe_matrix_multiplication_completed": True,
        },
        "cpu": cpu_body,
        "gpu": gpu_body,
        "numa": {
            "probe_ok": True,
            "topology": topology,
            "topology_sha256": sha256_value({"logical_cpu_count": 8, "topology": topology}),
        },
        "operating_system": {
            "machine": "x86_64",
            "release": "test-kernel",
            "system": "Linux",
            "version_sha256": _sha("os-version"),
        },
        "process_affinity": {"logical_cpu_ids": list(range(8)), "probe_ok": True},
        "python_runtime": {
            "abi_tag": "cpython-311|cpython-3.11",
            "byte_order": "little",
            "executable_sha256": _sha("python"),
            "implementation": "CPython",
            "imports": _imports(),
            "major_minor": "3.11",
            "pointer_bits": 64,
            "version": "3.11.9",
        },
        "software_identity": {
            "container_image_digest": "NOT_CALLER_DECLARABLE",
            "git": {
                "clean": source["git_clean"],
                "commit": source["source_commit"],
                "repository": source["git_repository"],
                "status_probe_ok": source["git_status_probe_ok"],
            },
            "lock_files": lock_files,
            "lock_set_sha256": hash_records(lock_files),
        },
        "sumo_runtime": {
            "available": True,
            "binary_sha256": "19a464e239897f301436ede0a8a26ce5b84b6445d1fefb416625cf2f7d3adb85",
            "sumolib_origin_file_sha256": _sha("sumolib"),
            "sumolib_package_version": "1.25.0",
            "traci_origin_file_sha256": _sha("traci"),
            "traci_package_version": "1.25.0",
            "version": "1.25.0",
        },
        "thread_environment": thread,
        "threadpool_runtime": {
            "error_message_sha256": None,
            "error_type": None,
            "module_origin_file_sha256": _sha("threadpoolctl-file"),
            "module_origin_path_sha256": _sha("threadpoolctl-path"),
            "probe_ok": True,
            "records": [
                {
                    "architecture": "x86_64",
                    "file_name": "libopenblas.so",
                    "file_sha256": _sha("blas"),
                    "internal_api": "openblas",
                    "num_threads": 1,
                    "prefix": "libopenblas",
                    "threading_layer": "pthreads",
                    "user_api": "blas",
                    "version": "0.3.0",
                }
            ],
            "records_sha256": hash_records(
                [
                    {
                        "architecture": "x86_64",
                        "file_name": "libopenblas.so",
                        "file_sha256": _sha("blas"),
                        "internal_api": "openblas",
                        "num_threads": 1,
                        "prefix": "libopenblas",
                        "threading_layer": "pthreads",
                        "user_api": "blas",
                        "version": "0.3.0",
                    }
                ]
            ),
            "threadpoolctl_available": True,
        },
        "torch_runtime": {
            "amp_active": None,
            "available": False,
            **torch_build,
            "build_fingerprint_sha256": sha256_value(torch_build),
            "cuda_available": False,
            "cuda_device_count": 0,
            "cudnn_allow_tf32": None,
            "cudnn_benchmark": None,
            "cudnn_deterministic": None,
            "deterministic_algorithms": None,
            "deterministic_debug_mode": None,
            "matmul_allow_tf32": None,
        },
    }


def _git_snapshot(
    *, commit: str | None = "a" * 40, clean: bool = True, repository: bool = True
) -> dict[str, Any]:
    consistent = bool(commit is not None and repository)
    return {
        "clean": bool(clean and consistent),
        "commit": commit,
        "probe_consistent": consistent,
        "repository": repository,
        "status_porcelain_sha256": _sha("clean-status") if consistent else None,
        "status_probe_ok": repository,
        "tree_manifest_sha256": _sha(f"git-tree-{commit}") if consistent else None,
    }


def _source(**changes: Any) -> dict[str, Any]:
    source_commit = changes.get("source_commit", "a" * 40)
    repository = changes.get("git_repository", True)
    requested_clean = changes.get("git_clean", True)
    snapshot = _git_snapshot(
        commit=source_commit,
        clean=requested_clean,
        repository=repository,
    )
    source = {
        "admission_kind": "CLEAN_GIT_EXACT_PREREGISTERED_COMMIT",
        "deployment_bundle_sha256": None,
        "git_clean": snapshot["clean"],
        "git_post_snapshot": copy.deepcopy(snapshot),
        "git_pre_snapshot": copy.deepcopy(snapshot),
        "git_repository": snapshot["repository"],
        "git_snapshot_consistent": snapshot["probe_consistent"],
        "git_status_probe_ok": snapshot["status_probe_ok"],
        "git_tree_manifest_sha256": snapshot["tree_manifest_sha256"],
        "preregistered_source_commit": "a" * 40,
        "source_commit": source_commit,
        "source_manifest_algorithm": "SHA256_GIT_LS_TREE_R_FULL_TREE_Z_V1",
    }
    for key, value in changes.items():
        if key not in {"git_clean", "git_repository", "source_commit"}:
            source[key] = value
    return source


def _lock_observations(*, status: str = "DRAFT_NOT_RUN") -> list[dict[str, Any]]:
    return [
        {
            "document_status": status,
            "document_status_parse_ok": True,
            "relative_path": "configs/environments/t2_sumo_server_runtime_lock_v0.1.yaml",
            "sha256": "ec191cc22a50e6af7f28f92406479a908ead0934d7100abd454c4dbcf08a41eb",
        }
    ]


def _sumo_probe_evidence() -> dict[str, Any]:
    return {
        "binary_path_sha256": _sha("sumo-path"),
        "binary_sha256": "19a464e239897f301436ede0a8a26ce5b84b6445d1fefb416625cf2f7d3adb85",
        "exit_code": 0,
        "failure_type": None,
        "first_line": "Eclipse SUMO sumo 1.25.0",
        "parse_status": "OBSERVED_UNAMBIGUOUS",
        "reason_codes": [],
        "semantic_version": "1.25.0",
        "stderr_empty": True,
        "stderr_sha256": sha256_bytes(b""),
        "stdout_sha256": "797402cabec10cb7358bd9d97881e6ec86756757b11a8f81d02c1407af79ba1f",
        "sumo_header_count": 1,
    }


def _semantic_binding(contract: dict[str, Any]) -> dict[str, Any]:
    policy = contract["software_runtime_semantic_binding_policy"]
    return {
        "reason_codes": [policy["reason_code"]],
        "required_bindings": policy["required_bindings"],
        "status": "UNIMPLEMENTED_FAIL_CLOSED",
    }


def _receipt(
    *,
    phase: str,
    monotonic_ns: int,
    evidence_mode: str = collector.FORMAL_MODE,
    source: dict[str, Any] | None = None,
    binding_changes: dict[str, Any] | None = None,
) -> dict[str, Any]:
    contract, contract_raw = _contract()
    source = source or _source()
    stable = _stable(contract, source)
    locks = _lock_observations()
    binding = {
        "collector_pid": 1234,
        "context_pid": 1234,
        "monotonic_ns": monotonic_ns,
        "process_nonce": "b" * 64,
        "run_id": "run_01",
        "workload_id": "workload_01",
        "workload_spec_sha256": _sha("workload-spec"),
    }
    binding.update(binding_changes or {})
    collection_api = (
        collector.FORMAL_API if evidence_mode == collector.FORMAL_MODE else collector.DIAGNOSTIC_API
    )
    container = {"digest": None, "readback_method": "UNAVAILABLE", "trusted": False}
    semantic_binding = _semantic_binding(contract)
    sumo_probe = _sumo_probe_evidence()
    rules = contract["runtime_sensitivity_rules"]
    software = {
        path: verifier.nested_get(stable, path)
        for path in rules["full_runtime_fields"] + rules["software_runtime_fields"]
    }
    hardware = {path: verifier.nested_get(stable, path) for path in rules["hardware_fields"]}
    result = (
        {"exit_code": None, "result_manifest_sha256": None}
        if phase == "ENV_PRE"
        else {"exit_code": 0, "result_manifest_sha256": _sha("result-manifest")}
    )
    payload: dict[str, Any] = {
        "collected_at_utc": (
            "2026-08-29T10:00:00+00:00" if phase == "ENV_PRE" else "2026-08-29T10:00:01+00:00"
        ),
        "collection_api": collection_api,
        "contract_sha256": sha256_bytes(contract_raw),
        "evidence_mode": evidence_mode,
        "hardware_identity_sha256": sha256_value(hardware),
        "host_alias": "cpu_ref",
        "host_identifier_sha256": _sha("host"),
        "lock_observations": locks,
        "phase": phase,
        "process_binding": binding,
        "profile": "STRICT_CPU_REF",
        "profile_assessment": collector._profile_assessment(
            profile="STRICT_CPU_REF",
            contract=contract,
            stable=stable,
            source_identity=source,
            lock_observations=locks,
            runtime_import_failures=[],
            sumo_probe_evidence=sumo_probe,
            trusted_container=container,
            software_semantic_binding=semantic_binding,
            evidence_mode=evidence_mode,
            collection_api=collection_api,
            context_pid=binding["context_pid"],
            collector_pid=binding["collector_pid"],
        ),
        "receipt_self_hash_semantics": collector.SELF_HASH_SEMANTICS,
        "runtime_import_failures": [],
        "scheduler_job_id": "job_01",
        "schema_version": contract["receipt_schema_version"],
        "software_runtime_semantic_binding": semantic_binding,
        "software_runtime_sha256": sha256_value(software),
        "source_identity": source,
        "stable_identity": stable,
        "stable_identity_sha256": sha256_value(stable),
        "sumo_probe_evidence": sumo_probe,
        "trusted_container_identity": container,
        "volatile_state": {name: {} for name in contract["required_volatile_sections"]},
        "workload_result": result,
    }
    payload["receipt_sha256"] = sha256_value(payload)
    return payload


def _raw_pair(**post_changes: Any) -> tuple[dict[str, Any], bytes, bytes, dict[str, Any], bytes]:
    contract, contract_raw = _contract()
    pre = _receipt(phase="ENV_PRE", monotonic_ns=100)
    post = _receipt(phase="ENV_POST", monotonic_ns=200, **post_changes)
    pre_raw = canonical_json_bytes(pre)
    post_raw = canonical_json_bytes(post)
    pair = verifier.verify_pair(
        pre_raw=pre_raw,
        post_raw=post_raw,
        contract=contract,
        contract_raw=contract_raw,
    )
    return contract, contract_raw, pre_raw, pair, post_raw


def _assessment(
    stable: dict[str, Any],
    *,
    source: dict[str, Any] | None = None,
    lock_status: str = "FINAL",
) -> dict[str, Any]:
    contract, _ = _contract()
    return collector._profile_assessment(
        profile="STRICT_CPU_REF",
        contract=contract,
        stable=stable,
        source_identity=source or _source(),
        lock_observations=_lock_observations(status=lock_status),
        runtime_import_failures=[],
        sumo_probe_evidence=_sumo_probe_evidence(),
        trusted_container={"digest": None, "readback_method": "UNAVAILABLE", "trusted": False},
        software_semantic_binding=_semantic_binding(contract),
        evidence_mode=collector.FORMAL_MODE,
        collection_api=collector.FORMAL_API,
        context_pid=1234,
        collector_pid=1234,
    )


def test_contract_raw_hash_and_all_security_semantics_are_pinned() -> None:
    contract, raw = _contract()
    assert sha256_bytes(raw) == collector.EXPECTED_CONTRACT_SHA256
    attacks = [
        ("evidence_policy", "out_of_process_formal_eligibility", True),
        ("source_policy", "formal_requires_clean_worktree", False),
        ("numeric_environment_policy", "gpu_selected_device_runtime_binding_required", False),
        ("numeric_environment_policy", "actual_threadpool_readback_required", False),
        ("runtime_import_failure_policy", "formal_ineligible_on_probe_exception", False),
        ("software_runtime_semantic_binding_policy", "formal_admission_implemented", True),
        ("sumo_runtime_policy", "additional_sumo_headers_forbidden", False),
        ("trusted_launcher_policy", "formal_admission_without_attestation", True),
    ]
    for section, field, weakened in attacks:
        candidate = copy.deepcopy(contract)
        candidate[section][field] = weakened
        with pytest.raises(ComputeAuditError, match="differ|weakened"):
            collector._validate_contract(candidate, raw)

    candidate = copy.deepcopy(contract)
    candidate["profiles"]["STRICT_GPU_REF"]["tf32_allowed"] = True
    with pytest.raises(ComputeAuditError, match="TF32"):
        collector._validate_contract(candidate, raw)


@pytest.mark.parametrize(
    ("source", "reason"),
    [
        (_source(git_repository=False, source_commit=None), "FORMAL_SOURCE_NOT_GIT_REPOSITORY"),
        (_source(git_clean=False), "FORMAL_SOURCE_WORKTREE_DIRTY"),
        (_source(source_commit="c" * 40), "FORMAL_SOURCE_COMMIT_MISMATCH"),
    ],
)
def test_nonrepository_dirty_and_wrong_commit_sources_are_formally_rejected(
    source: dict[str, Any], reason: str
) -> None:
    receipt = _receipt(phase="ENV_PRE", monotonic_ns=100, source=source)
    assert receipt["profile_assessment"]["formal_eligible"] is False
    assert reason in receipt["profile_assessment"]["reason_codes"]


def test_exact_path_and_sha_do_not_promote_the_existing_draft_lock() -> None:
    receipt = _receipt(phase="ENV_PRE", monotonic_ns=100)
    reasons = receipt["profile_assessment"]["reason_codes"]
    assert "COMPLETE_LOCK_DOCUMENT_STATUS_MISMATCH" in reasons
    assert "SOFTWARE_LOCK_INCOMPLETE" in reasons
    assert receipt["profile_assessment"]["formal_eligible"] is False


@pytest.mark.parametrize(
    ("stdout", "expected_status", "expected_version"),
    [
        (
            b"Eclipse SUMO sumo 1.25.0\nLicense text Version 2\n",
            "OBSERVED_UNAMBIGUOUS",
            "1.25.0",
        ),
        (
            b"Eclipse SUMO sumo Version 1.18.0\nLicense text Version 2\n",
            "OBSERVED_UNAMBIGUOUS",
            "1.18.0",
        ),
        (
            b"Eclipse SUMO sumo 1.25.0\nEclipse SUMO sumo Version 2.0.0\n",
            "UNOBSERVED_OR_AMBIGUOUS",
            "1.25.0",
        ),
        (
            b"interfering Version 2\nEclipse SUMO sumo 1.25.0\n",
            "UNOBSERVED_OR_AMBIGUOUS",
            None,
        ),
        (b"Eclipse SUMO sumo Version 2\n", "UNOBSERVED_OR_AMBIGUOUS", None),
    ],
)
def test_sumo_version_parser_uses_only_exact_authoritative_header_and_rejects_conflicts(
    stdout: bytes, expected_status: str, expected_version: str | None
) -> None:
    evidence = collector._parse_sumo_version_evidence(
        stdout=stdout,
        stderr=b"",
        exit_code=0,
        binary_sha256=_sha("sumo-binary"),
        binary_path_sha256=_sha("sumo-path"),
        failure_type=None,
    )
    assert evidence["parse_status"] == expected_status
    assert evidence["semantic_version"] == expected_version
    assert evidence["stdout_sha256"] == sha256_bytes(stdout)
    assert "License text Version 2" not in canonical_json_bytes(evidence).decode("ascii")


@pytest.mark.parametrize(
    ("module", "exception"),
    [
        ("torch", ValueError("private /cuda/runtime/path was not loadable")),
        ("numpy", OSError("private /blas/runtime/path was not loadable")),
    ],
)
def test_actual_import_failures_are_hashed_and_formally_fail_closed(
    monkeypatch: pytest.MonkeyPatch, module: str, exception: Exception
) -> None:
    contract, _ = _contract()
    stable = _stable(contract, _source())
    monkeypatch.setattr(
        collector.inventory,
        "_blas_runtime",
        lambda: stable["blas_runtime"],
    )
    monkeypatch.setattr(
        collector.inventory,
        "_torch_runtime",
        lambda: stable["torch_runtime"],
    )

    def fail_probe() -> dict[str, Any]:
        raise exception

    target = "_blas_runtime" if module == "numpy" else "_torch_runtime"
    monkeypatch.setattr(collector.inventory, target, fail_probe)
    blas, torch, failures = collector._runtime_import_probes()
    assert failures == [
        {
            "error_message_sha256": sha256_bytes(str(exception).encode("utf-8")),
            "error_type": type(exception).__name__,
            "module": module,
        }
    ]
    assert b"private /" not in canonical_json_bytes(failures)
    if module == "numpy":
        assert blas["numpy_available"] is False
    else:
        assert torch["available"] is False
    assessment = collector._profile_assessment(
        profile="STRICT_CPU_REF",
        contract=contract,
        stable={**stable, "blas_runtime": blas, "torch_runtime": torch},
        source_identity=_source(),
        lock_observations=_lock_observations(),
        runtime_import_failures=failures,
        sumo_probe_evidence=_sumo_probe_evidence(),
        trusted_container={"digest": None, "readback_method": "UNAVAILABLE", "trusted": False},
        software_semantic_binding=_semantic_binding(contract),
        evidence_mode=collector.FORMAL_MODE,
        collection_api=collector.FORMAL_API,
        context_pid=1234,
        collector_pid=1234,
    )
    assert assessment["formal_eligible"] is False
    assert f"RUNTIME_IMPORT_PROBE_FAILED_{module.upper()}" in assessment["reason_codes"]


def test_numeric_configuration_import_failure_is_retained_without_raw_message(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    message = "private /cuda/configuration/runtime was not loadable"

    def fail_configuration(profile: str) -> dict[str, Any]:
        del profile
        raise ValueError(message)

    monkeypatch.setattr(collector.inventory, "configure_numeric_runtime", fail_configuration)
    context = collector.begin_formal_evidence(
        repo=ROOT,
        profile="STRICT_GPU_REF",
        host_alias="gpu_ref",
        run_id="run_01",
        workload_id="workload_01",
        workload_spec_sha256=_sha("workload-spec"),
        preregistered_source_commit="a" * 40,
        contract_path=CONTRACT_PATH,
        configure_numeric_policy=True,
    )
    assert context.numeric_configuration_failure == ("ValueError", _sha(message))
    assert message not in repr(context)


def test_cli_has_no_formal_mode_and_diagnostic_receipt_is_never_formally_eligible() -> None:
    receipt = _receipt(phase="ENV_PRE", monotonic_ns=100, evidence_mode=collector.DIAGNOSTIC_MODE)
    assert receipt["profile_assessment"]["formal_eligible"] is False
    assert "OUT_OF_PROCESS_DIAGNOSTIC_NOT_FORMAL" in receipt["profile_assessment"]["reason_codes"]
    completed = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/remote/collect_compute_environment_v02.py"),
            "--phase",
            "ENV_PRE",
            "--profile",
            "STRICT_CPU_REF",
            "--host-alias",
            "cpu_ref",
            "--run-id",
            "run_01",
            "--workload-id",
            "workload_01",
            "--workload-spec-sha256",
            _sha("workload-spec"),
            "--source-commit",
            "a" * 40,
            "--evidence-mode",
            collector.FORMAL_MODE,
        ],
        cwd=ROOT,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert completed.returncode == 2
    assert "unrecognized arguments" in completed.stderr


def test_importable_formal_api_rejects_context_reused_from_another_pid(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    context = collector.begin_formal_evidence(
        repo=ROOT,
        profile="STRICT_CPU_REF",
        host_alias="cpu_ref",
        run_id="run_01",
        workload_id="workload_01",
        workload_spec_sha256=_sha("workload-spec"),
        preregistered_source_commit="a" * 40,
        contract_path=CONTRACT_PATH,
        configure_numeric_policy=False,
    )
    context = replace(context, context_pid=context.context_pid + 1)
    with pytest.raises(ComputeAuditError, match="PID differs"):
        collector.collect_in_process_receipt(context, phase="ENV_PRE")


@pytest.mark.parametrize(
    ("binding_changes", "reason"),
    [
        ({"workload_id": "other_workload"}, "WORKLOAD_ID_CHANGED"),
        ({"collector_pid": 5678, "context_pid": 5678}, "COLLECTOR_PID_CHANGED"),
        ({"process_nonce": "c" * 64}, "PROCESS_NONCE_CHANGED"),
        ({"workload_spec_sha256": _sha("other-spec")}, "WORKLOAD_SPEC_CHANGED"),
    ],
)
def test_pair_replay_rejects_different_workload_pid_nonce_or_spec(
    binding_changes: dict[str, Any], reason: str
) -> None:
    contract, contract_raw, pre_raw, pair, post_raw = _raw_pair(binding_changes=binding_changes)
    assert pair["eligible"] is False
    assert reason in pair["reason_codes"]
    assert (
        verifier.verify_pair(
            pre_raw=pre_raw,
            post_raw=post_raw,
            contract=contract,
            contract_raw=contract_raw,
        )
        == pair
    )


def test_pair_artifact_cannot_self_certify_and_must_match_raw_replay_bytes() -> None:
    contract, contract_raw, pre_raw, pair, post_raw = _raw_pair()
    raw = canonical_json_bytes(pair)
    assert (
        verifier.verify_pair_artifact(
            raw,
            pre_raw=pre_raw,
            post_raw=post_raw,
            contract=contract,
            contract_raw=contract_raw,
        )
        == pair
    )

    forged = copy.deepcopy(pair)
    forged["eligible"] = True
    forged["reason_codes"] = []
    forged.pop("pair_sha256")
    forged["pair_sha256"] = sha256_value(forged)
    with pytest.raises(ComputeAuditError, match="raw-receipt replay"):
        verifier.verify_pair_artifact(
            canonical_json_bytes(forged),
            pre_raw=pre_raw,
            post_raw=post_raw,
            contract=contract,
            contract_raw=contract_raw,
        )
    with pytest.raises(TypeError):
        verifier.verify_pair_artifact(  # type: ignore[call-arg]
            raw,
            contract=contract,
            contract_raw=contract_raw,
        )


def test_post_requires_success_result_manifest_and_strict_monotonic_order() -> None:
    contract, contract_raw = _contract()
    pre = _receipt(phase="ENV_PRE", monotonic_ns=100)
    post = _receipt(phase="ENV_POST", monotonic_ns=100)
    post["workload_result"]["exit_code"] = 7
    post["receipt_sha256"] = sha256_value(
        {key: value for key, value in post.items() if key != "receipt_sha256"}
    )
    pair = verifier.verify_pair(
        pre_raw=canonical_json_bytes(pre),
        post_raw=canonical_json_bytes(post),
        contract=contract,
        contract_raw=contract_raw,
    )
    assert "ENV_POST_NOT_STRICTLY_AFTER_ENV_PRE_MONOTONIC" in pair["reason_codes"]
    assert "WORKLOAD_EXIT_CODE_NOT_ZERO" in pair["reason_codes"]


def test_comparison_values_bind_complete_stable_numeric_and_source_context() -> None:
    _, _, _, pair, _ = _raw_pair()
    comparison = pair["comparison_values"]
    assert "source_identity" in comparison
    assert "lock_observations" in comparison
    assert "trusted_container_identity" in comparison
    assert "stable_identity.operating_system" in comparison
    assert "stable_identity.process_affinity" in comparison
    assert "stable_identity.thread_environment" in comparison
    assert "stable_identity.threadpool_runtime" in comparison
    assert "stable_identity.torch_runtime" in comparison
    assert "software_runtime_semantic_binding" in comparison
    assert pair["pair_self_hash_semantics"] == "INTEGRITY_CHECK_NOT_REMOTE_SIGNATURE"


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        (
            "OMP_DYNAMIC",
            None,
            "DYNAMIC_THREADING_NOT_EXPLICITLY_DISABLED_OMP_DYNAMIC",
        ),
        (
            "MKL_DYNAMIC",
            "NONE",
            "DYNAMIC_THREADING_NOT_EXPLICITLY_DISABLED_MKL_DYNAMIC",
        ),
        (
            "OPENBLAS_NUM_THREADS",
            "64",
            "THREAD_COUNT_ENVIRONMENT_UNACCEPTED_OPENBLAS_NUM_THREADS",
        ),
        (
            "MKL_NUM_THREADS",
            None,
            "THREAD_COUNT_ENVIRONMENT_UNACCEPTED_MKL_NUM_THREADS",
        ),
        ("CUBLAS_WORKSPACE_CONFIG", None, "CUBLAS_WORKSPACE_CONFIG_UNACCEPTED"),
        (
            "CUDA_VISIBLE_DEVICES",
            None,
            "CPU_PROFILE_CUDA_VISIBLE_DEVICES_NOT_EXPLICITLY_EMPTY",
        ),
        (
            "PYTHONHASHSEED",
            "4294967296",
            "PYTHONHASHSEED_PRELAUNCH_EVIDENCE_INCOMPLETE",
        ),
    ],
)
def test_every_thread_declaration_is_explicit_and_fail_closed(
    field: str, value: str | None, reason: str
) -> None:
    contract, _ = _contract()
    stable = _stable(contract, _source())
    stable["thread_environment"][field] = value
    assessment = _assessment(stable)
    assert assessment["formal_eligible"] is False
    assert reason in assessment["reason_codes"]


def test_actual_threadpool_count_and_blas_binding_fail_closed() -> None:
    contract, _ = _contract()
    stable = _stable(contract, _source())
    stable["threadpool_runtime"]["records"][0]["num_threads"] = 8
    assessment = _assessment(stable)
    assert "ACTUAL_THREADPOOL_COUNT_UNACCEPTED" in assessment["reason_codes"]

    stable = _stable(contract, _source())
    stable["threadpool_runtime"]["records"][0]["file_sha256"] = _sha("other-blas")
    assessment = _assessment(stable)
    assert "BLAS_TO_THREADPOOL_RUNTIME_BINDING_INCOMPLETE" in assessment["reason_codes"]


def test_lock_semantic_closure_and_trusted_launcher_are_explicit_hard_failures() -> None:
    contract, _ = _contract()
    stable = _stable(contract, _source())
    assessment = _assessment(stable)
    assert assessment["formal_eligible"] is False
    assert "SOFTWARE_RUNTIME_SEMANTIC_BINDING_UNIMPLEMENTED" in assessment["reason_codes"]
    assert "TRUSTED_LAUNCHER_ATTESTATION_UNAVAILABLE" in assessment["reason_codes"]
    assert "PYTHONHASHSEED_PRELAUNCH_ATTESTATION_UNAVAILABLE" in assessment["reason_codes"]


def test_raw_receipt_replay_reports_consistency_but_never_formal_admission() -> None:
    _, _, _, pair, _ = _raw_pair()
    assert pair["internal_consistency"] is True
    assert pair["internal_consistency_reason_codes"] == []
    assert pair["formal_admission"] is False
    assert pair["eligible"] is False
    assert "TRUSTED_LAUNCHER_ATTESTATION_UNAVAILABLE" in pair["reason_codes"]


def test_declared_lock_digest_and_status_come_from_one_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = (ROOT / "configs/environments/t2_sumo_server_runtime_lock_v0.1.yaml").resolve()
    original = Path.read_bytes
    reads = 0

    def counted(path: Path) -> bytes:
        nonlocal reads
        if path.resolve() == target:
            reads += 1
        return original(path)

    monkeypatch.setattr(Path, "read_bytes", counted)
    digest, status, parse_ok = collector._read_declared_lock_once(
        ROOT, "configs/environments/t2_sumo_server_runtime_lock_v0.1.yaml"
    )
    assert reads == 1
    assert digest == "ec191cc22a50e6af7f28f92406479a908ead0934d7100abd454c4dbcf08a41eb"
    assert status == "DRAFT_NOT_RUN"
    assert parse_ok is True


def test_git_pre_post_snapshot_difference_is_formally_ineligible() -> None:
    contract, _ = _contract()
    pre = _git_snapshot()
    post = _git_snapshot(commit="c" * 40)
    source = collector._source_identity_from_snapshots(
        preregistered_source_commit="a" * 40,
        pre_snapshot=pre,
        post_snapshot=post,
    )
    stable = _stable(contract, source)
    assessment = _assessment(stable, source=source)
    assert source["git_snapshot_consistent"] is False
    assert source["git_clean"] is False
    assert "FORMAL_SOURCE_SNAPSHOT_INCONSISTENT" in assessment["reason_codes"]

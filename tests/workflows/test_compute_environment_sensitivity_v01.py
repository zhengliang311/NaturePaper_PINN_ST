from __future__ import annotations

import ast
import copy
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from scripts.remote import aggregate_result_sensitivity_v01 as aggregate_module
from scripts.remote import collect_compute_environment_v01 as collector
from scripts.remote import derive_registered_seeds_v01 as seed_module
from scripts.remote import verify_compute_environment_v01 as verifier
from scripts.remote.compute_audit_common import (
    ComputeAuditError,
    canonical_json_bytes,
    hash_records,
    load_json_file,
    sha256_bytes,
    sha256_value,
)

ROOT = Path(__file__).resolve().parents[2]
RUNTIME_CONTRACT_PATH = ROOT / "configs/environments/compute_runtime_contract_v0.1.json"
SEED_REGISTRY_PATH = ROOT / "configs/environments/seed_registry_v0.1.json"
SENSITIVITY_CONTRACT_PATH = ROOT / "configs/environments/result_sensitivity_contract_v0.1.json"
REMOTE_SCRIPT_NAMES = (
    "compute_audit_common.py",
    "collect_compute_environment_v01.py",
    "verify_compute_environment_v01.py",
    "derive_registered_seeds_v01.py",
    "aggregate_result_sensitivity_v01.py",
)
CLI_SCRIPT_NAMES = tuple(name for name in REMOTE_SCRIPT_NAMES if name != "compute_audit_common.py")


def _sha(label: str) -> str:
    return sha256_bytes(label.encode("ascii"))


def _contracts() -> tuple[dict[str, Any], bytes, dict[str, Any], bytes]:
    runtime, runtime_raw = load_json_file(
        RUNTIME_CONTRACT_PATH, name="runtime", require_canonical=False
    )
    sensitivity, sensitivity_raw = load_json_file(
        SENSITIVITY_CONTRACT_PATH, name="sensitivity", require_canonical=False
    )
    collector._validate_contract(runtime)
    aggregate_module.validate_sensitivity_contract(sensitivity)
    return runtime, runtime_raw, sensitivity, sensitivity_raw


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
        for name in collector.IMPORT_NAMES
    ]


def _stable(*, cpu_label: str = "cpu-a", python_minor: str = "3.11") -> dict[str, Any]:
    cpu_body: dict[str, Any] = {
        "architecture": "x86_64",
        "family": "6",
        "flags": ["avx", "avx2", "sse2"],
        "logical_cpu_count": 8,
        "microcode": "0x1",
        "model": "1",
        "model_name": cpu_label,
        "sockets": "1",
        "stepping": "1",
        "threads_per_core": "2",
        "vendor": "test-vendor",
    }
    cpu_body["identity_sha256"] = sha256_value(cpu_body)
    gpu_body: dict[str, Any] = {"count": 0, "devices": [], "probe_ok": False}
    gpu_body["identity_sha256"] = sha256_value(gpu_body)
    libraries = [{"file_name": "libopenblas.so", "sha256": _sha("blas")}]
    torch_build = {
        "build_cuda_version": None,
        "cudnn_version": None,
        "nccl_version": None,
        "torch_git_version": None,
        "torch_version": None,
    }
    lock_files = [
        {
            "relative_path": "configs/environments/t2_sumo_server_runtime_lock_v0.1.yaml",
            "sha256": _sha("lock"),
        }
    ]
    thread_names = json.loads(RUNTIME_CONTRACT_PATH.read_text(encoding="utf-8"))[
        "thread_environment_allowlist"
    ]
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
            "topology": [[index, 0, 0, index // 2] for index in range(8)],
            "topology_sha256": sha256_value(
                {
                    "logical_cpu_count": 8,
                    "topology": [[index, 0, 0, index // 2] for index in range(8)],
                }
            ),
        },
        "operating_system": {
            "machine": "x86_64",
            "release": "test-kernel",
            "system": "Linux",
            "version_sha256": _sha("os-version"),
        },
        "process_affinity": {"logical_cpu_ids": list(range(8)), "probe_ok": True},
        "python_runtime": {
            "abi_tag": f"cpython-{python_minor.replace('.', '')}|cpython-{python_minor}",
            "byte_order": "little",
            "executable_sha256": _sha(f"python-{python_minor}"),
            "implementation": "CPython",
            "imports": _imports(),
            "major_minor": python_minor,
            "pointer_bits": 64,
            "version": f"{python_minor}.9",
        },
        "software_identity": {
            "container_image_digest": "NOT_CONTAINERIZED",
            "git": {
                "clean": True,
                "commit": "a" * 40,
                "repository": True,
                "status_probe_ok": True,
            },
            "lock_files": lock_files,
            "lock_set_sha256": hash_records(lock_files),
        },
        "sumo_runtime": {
            "available": True,
            "binary_sha256": _sha("sumo"),
            "sumolib_origin_file_sha256": _sha("sumolib-file"),
            "sumolib_package_version": "1.25.0",
            "traci_origin_file_sha256": _sha("traci-file"),
            "traci_package_version": "1.25.0",
            "version": "1.25.0",
        },
        "thread_environment": {name: None for name in thread_names},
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


def _receipt(
    stable: dict[str, Any],
    *,
    phase: str,
    runtime: dict[str, Any],
    runtime_raw: bytes,
    load: int,
) -> dict[str, Any]:
    rules = runtime["runtime_sensitivity_rules"]
    software = {
        path: verifier.nested_get(stable, path)
        for path in rules["full_runtime_fields"] + rules["software_runtime_fields"]
    }
    hardware = {path: verifier.nested_get(stable, path) for path in rules["hardware_fields"]}
    host_label = stable["cpu"]["model_name"].replace("_", "-")
    payload: dict[str, Any] = {
        "collected_at_utc": "2026-08-28T10:00:00+00:00",
        "contract_sha256": sha256_bytes(runtime_raw),
        "hardware_identity_sha256": sha256_value(hardware),
        "host_alias": host_label,
        "host_identifier_sha256": _sha(f"host-{host_label}"),
        "phase": phase,
        "profile": "STRICT_CPU_REF",
        "profile_assessment": {"eligible": True, "reason_codes": []},
        "scheduler_job_id": None,
        "schema_version": runtime["receipt_schema_version"],
        "software_runtime_sha256": sha256_value(software),
        "stable_identity": stable,
        "stable_identity_sha256": sha256_value(stable),
        "volatile_state": {
            "cpu_load": {"load_average": [load, load, load]},
            "disk": {"free_bytes": 1000 - load, "total_bytes": 1000},
            "gpu_load": {"devices": [], "probe_ok": False},
            "memory": {"probe_ok": True, "values": {"MemAvailable_bytes": 100 - load}},
        },
    }
    payload["receipt_sha256"] = sha256_value(payload)
    return payload


def _environment_pair(
    stable: dict[str, Any], runtime: dict[str, Any], runtime_raw: bytes
) -> dict[str, Any]:
    pre = _receipt(stable, phase="ENV_PRE", runtime=runtime, runtime_raw=runtime_raw, load=1)
    post = _receipt(stable, phase="ENV_POST", runtime=runtime, runtime_raw=runtime_raw, load=9)
    return verifier.verify_pair(
        pre_raw=canonical_json_bytes(pre),
        post_raw=canonical_json_bytes(post),
        contract=runtime,
        contract_raw=runtime_raw,
    )


def _metric(*, r0_comparison: str = "NUMERIC_EQUIVALENCE") -> dict[str, Any]:
    zero = (0.0).hex()
    return {
        "direction": "LOWER_IS_BETTER",
        "metric_id": "network_delay",
        "practical_equivalence_margin_hex": (0.001).hex(),
        "r0_absolute_tolerance_hex": zero if r0_comparison == "ARTIFACT_BITWISE" else (0.01).hex(),
        "r0_comparison": r0_comparison,
        "r0_relative_tolerance_hex": zero,
        "r2_advantage_absolute_tolerance_hex": (0.05).hex(),
        "r2_advantage_relative_tolerance_hex": zero,
        "r2_metric_machine_shift_absolute_tolerance_hex": (0.02).hex(),
        "tolerance_basis": "MEASUREMENT_RESOLUTION",
        "tolerance_frozen_before_observation": True,
        "tolerance_source_id": "sap_metric_01",
    }


def _observation(
    *,
    stage: str,
    environment_id: str,
    method: str,
    pair_id: str,
    repeat_index: int,
    value: float,
    budget: str = "budget",
    artifact: str | None = None,
) -> dict[str, Any]:
    return {
        "artifact_sha256": _sha(artifact or f"artifact-{environment_id}-{pair_id}-{repeat_index}"),
        "budget_sha256": _sha(budget),
        "environment_id": environment_id,
        "method": method,
        "metric_id": "network_delay",
        "pair_id": pair_id,
        "repeat_index": repeat_index,
        "scenario_id": f"scenario_{pair_id}",
        "scientific_input_sha256": _sha(f"input-{pair_id}"),
        "scientific_replicate_id": f"replicate_{pair_id}",
        "seed_assignment_sha256": _sha(f"seed-{pair_id}"),
        "stage": stage,
        "value_hex": value.hex(),
    }


def _sensitivity_input(
    *,
    runtime_raw: bytes,
    sensitivity_raw: bytes,
    metric: dict[str, Any] | None = None,
) -> dict[str, Any]:
    observations: list[dict[str, Any]] = []
    for environment_id in ("environment_a", "environment_b"):
        for repeat_index, value in enumerate((10.0, 10.001, 9.999)):
            observations.append(
                _observation(
                    stage="R0",
                    environment_id=environment_id,
                    method="CANDIDATE",
                    pair_id="canary",
                    repeat_index=repeat_index,
                    value=value,
                )
            )
        shift = 0.0 if environment_id == "environment_a" else 0.01
        for index in range(3):
            pair_id = f"case_{index}"
            observations.extend(
                (
                    _observation(
                        stage="R1",
                        environment_id=environment_id,
                        method="CANDIDATE",
                        pair_id=pair_id,
                        repeat_index=0,
                        value=9.0 - index + shift,
                    ),
                    _observation(
                        stage="R1",
                        environment_id=environment_id,
                        method="STRONGEST_BASELINE",
                        pair_id=pair_id,
                        repeat_index=0,
                        value=10.0 + shift,
                    ),
                )
            )
    return {
        "analysis_id": "machine_sensitivity_test",
        "metric_contracts": [metric or _metric()],
        "observations": observations,
        "r2_environment_pairs": [
            {
                "environment_a": "environment_a",
                "environment_b": "environment_b",
                "pair_id": "cpu_pair",
            }
        ],
        "runtime_contract_sha256": sha256_bytes(runtime_raw),
        "schema_version": "RESULT_SENSITIVITY_INPUT-v0.1",
        "sensitivity_contract_sha256": sha256_bytes(sensitivity_raw),
    }


def test_audit_scripts_have_no_third_party_import_statements() -> None:
    permitted_roots = set(__import__("sys").stdlib_module_names) | {
        "scripts",
        "__future__",
        "aggregate_result_sensitivity_v01",
        "collect_compute_environment_v01",
        "compute_audit_common",
        "derive_registered_seeds_v01",
        "verify_compute_environment_v01",
    }
    for name in REMOTE_SCRIPT_NAMES:
        tree = ast.parse((ROOT / "scripts/remote" / name).read_text(encoding="utf-8"))
        imported = {
            alias.name.split(".", 1)[0]
            for node in ast.walk(tree)
            if isinstance(node, ast.Import)
            for alias in node.names
        }
        imported.update(
            node.module.split(".", 1)[0]
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module
        )
        assert imported <= permitted_roots


@pytest.mark.parametrize("script_name", CLI_SCRIPT_NAMES)
def test_each_cli_supports_direct_path_execution(script_name: str) -> None:
    completed = subprocess.run(
        [sys.executable, str(ROOT / "scripts/remote" / script_name), "--help"],
        cwd=ROOT,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=20,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert "usage:" in completed.stdout


def test_domain_separated_seed_assignment_is_deterministic_and_not_a_replicate() -> None:
    registry, raw = load_json_file(SEED_REGISTRY_PATH, name="registry", require_canonical=False)
    first = seed_module.build_assignment(
        registry=registry,
        registry_raw=raw,
        experiment_id="experiment_a",
        scientific_replicate_id="city_case_01",
        scientific_replicate_unit="city_event",
        algorithmic_repeat_index=0,
    )
    second = seed_module.build_assignment(
        registry=registry,
        registry_raw=raw,
        experiment_id="experiment_a",
        scientific_replicate_id="city_case_01",
        scientific_replicate_unit="city_event",
        algorithmic_repeat_index=0,
    )
    changed_domain = set(first["seeds"].values())
    assert first == second
    assert len(changed_domain) == len(first["seeds"])
    assert first["seed_is_not_a_scientific_replicate"] is True
    assert first["pythonhashseed_must_be_set_before_interpreter_start"] is True
    embedded = first["assignment_sha256"]
    preimage = {key: value for key, value in first.items() if key != "assignment_sha256"}
    assert embedded == sha256_value(preimage)


def test_environment_pair_ignores_volatile_load_but_requires_all_stable_fields() -> None:
    runtime, runtime_raw, _, _ = _contracts()
    stable = _stable()
    pair = _environment_pair(stable, runtime, runtime_raw)
    assert pair["eligible"] is True

    changed = copy.deepcopy(stable)
    changed["cpu"]["model_name"] = "different-cpu"
    cpu_preimage = dict(changed["cpu"])
    cpu_preimage.pop("identity_sha256")
    changed["cpu"]["identity_sha256"] = sha256_value(cpu_preimage)
    pre = _receipt(stable, phase="ENV_PRE", runtime=runtime, runtime_raw=runtime_raw, load=1)
    post = _receipt(changed, phase="ENV_POST", runtime=runtime, runtime_raw=runtime_raw, load=1)
    failed = verifier.verify_pair(
        pre_raw=canonical_json_bytes(pre),
        post_raw=canonical_json_bytes(post),
        contract=runtime,
        contract_raw=runtime_raw,
    )
    assert failed["eligible"] is False
    assert "STABLE_IDENTITY_FIELD_CHANGED" in failed["reason_codes"]


def test_pyproject_alone_is_not_a_complete_reference_environment_lock() -> None:
    runtime, _, _, _ = _contracts()
    stable = _stable()
    pyproject_only = [{"relative_path": "pyproject.toml", "sha256": _sha("pyproject")}]
    stable["software_identity"]["lock_files"] = pyproject_only
    stable["software_identity"]["lock_set_sha256"] = hash_records(pyproject_only)
    assessment = collector._profile_assessment(
        "STRICT_CPU_REF", runtime["profiles"]["STRICT_CPU_REF"], stable
    )
    assert assessment["eligible"] is False
    assert assessment["reason_codes"] == ["SOFTWARE_LOCK_INCOMPLETE"]


@pytest.mark.parametrize("variant", ["pretty", "missing_lf", "duplicate"])
def test_environment_receipt_verification_is_canonical_and_fail_closed(variant: str) -> None:
    runtime, runtime_raw, _, _ = _contracts()
    receipt = _receipt(_stable(), phase="ENV_PRE", runtime=runtime, runtime_raw=runtime_raw, load=1)
    raw = canonical_json_bytes(receipt)
    if variant == "pretty":
        raw = json.dumps(receipt, indent=2).encode("utf-8") + b"\n"
    elif variant == "missing_lf":
        raw = raw[:-1]
    else:
        raw = raw.replace(b'"phase":', b'"phase":"ENV_PRE","phase":', 1)
    with pytest.raises(ComputeAuditError):
        verifier.verify_receipt(
            raw,
            contract=runtime,
            contract_sha256=sha256_bytes(runtime_raw),
            expected_phase="ENV_PRE",
        )


def test_collector_does_not_emit_raw_hostname_secret_or_absolute_origin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, _, _, _ = _contracts()
    stable = _stable()
    monkeypatch.setenv("UNRELATED_SECRET", "must-not-appear")
    monkeypatch.setattr(collector.socket, "gethostname", lambda: "private-hostname")
    monkeypatch.setattr(collector, "_blas_runtime", lambda: stable["blas_runtime"])
    monkeypatch.setattr(collector, "_cpu_identity", lambda repo: stable["cpu"])
    monkeypatch.setattr(collector, "_gpu_identity", lambda repo: stable["gpu"])
    monkeypatch.setattr(collector, "_numa_identity", lambda repo: stable["numa"])
    monkeypatch.setattr(collector, "_process_affinity", lambda: stable["process_affinity"])
    monkeypatch.setattr(collector, "_python_runtime", lambda: stable["python_runtime"])
    monkeypatch.setattr(
        collector,
        "_software_identity",
        lambda repo, locks, digest: stable["software_identity"],
    )
    monkeypatch.setattr(
        collector,
        "_sumo_runtime",
        lambda repo, python_runtime: stable["sumo_runtime"],
    )
    monkeypatch.setattr(
        collector,
        "_thread_environment",
        lambda allowlist: stable["thread_environment"],
    )
    monkeypatch.setattr(collector, "_torch_runtime", lambda: stable["torch_runtime"])
    monkeypatch.setattr(
        collector,
        "_volatile_state",
        lambda repo: {
            "cpu_load": {},
            "disk": {},
            "gpu_load": {},
            "memory": {},
        },
    )
    receipt = collector.collect_receipt(
        repo=ROOT,
        contract_path=RUNTIME_CONTRACT_PATH,
        phase="ENV_PRE",
        profile="STRICT_CPU_REF",
        host_alias="cpu_ref_a",
    )
    raw = canonical_json_bytes(receipt)
    assert b"private-hostname" not in raw
    assert b"must-not-appear" not in raw
    assert str(ROOT).encode("utf-8") not in raw
    assert receipt["contract_sha256"] == sha256_bytes(RUNTIME_CONTRACT_PATH.read_bytes())
    assert set(receipt["stable_identity"]) == set(runtime["required_stable_sections"])


def test_r0_r1_r2_pass_and_classify_hardware_sensitivity() -> None:
    runtime, runtime_raw, sensitivity, sensitivity_raw = _contracts()
    environments = {
        "environment_a": _environment_pair(_stable(cpu_label="cpu-a"), runtime, runtime_raw),
        "environment_b": _environment_pair(_stable(cpu_label="cpu-b"), runtime, runtime_raw),
    }
    report = aggregate_module.aggregate(
        input_payload=_sensitivity_input(runtime_raw=runtime_raw, sensitivity_raw=sensitivity_raw),
        sensitivity_contract=sensitivity,
        sensitivity_contract_raw=sensitivity_raw,
        runtime_contract=runtime,
        runtime_contract_raw=runtime_raw,
        environments=environments,
    )
    assert report["overall_sensitivity_pass"] is True
    assert report["reason_codes"] == []
    r2 = report["r2_cross_machine_relative_advantage"][0]
    assert r2["runtime_classification"] == "HARDWARE_SENSITIVITY"
    assert r2["matched_pair_count"] == 3
    assert r2["advantage_direction_invariant"] is True
    assert r2["within_metric_machine_shift_tolerance"] is True
    assert r2["paired_mean_advantage_delta_hex"] == (0.0).hex()


def test_python_abi_difference_is_full_runtime_sensitivity() -> None:
    runtime, runtime_raw, _, _ = _contracts()
    first = _environment_pair(_stable(python_minor="3.11"), runtime, runtime_raw)
    second = _environment_pair(_stable(python_minor="3.12"), runtime, runtime_raw)
    classification, fields = aggregate_module._runtime_classification(first, second, runtime)
    assert classification == "FULL_RUNTIME_SENSITIVITY"
    assert "python_runtime.major_minor" in fields
    assert "python_runtime.abi_tag" in fields


def test_r1_candidate_and_baseline_must_have_the_same_prespecified_budget() -> None:
    runtime, runtime_raw, sensitivity, sensitivity_raw = _contracts()
    environments = {
        "environment_a": _environment_pair(_stable(cpu_label="cpu-a"), runtime, runtime_raw),
        "environment_b": _environment_pair(_stable(cpu_label="cpu-b"), runtime, runtime_raw),
    }
    payload = _sensitivity_input(runtime_raw=runtime_raw, sensitivity_raw=sensitivity_raw)
    target = next(
        record
        for record in payload["observations"]
        if record["stage"] == "R1"
        and record["environment_id"] == "environment_a"
        and record["method"] == "CANDIDATE"
        and record["pair_id"] == "case_0"
    )
    target["budget_sha256"] = _sha("different-budget")
    report = aggregate_module.aggregate(
        input_payload=payload,
        sensitivity_contract=sensitivity,
        sensitivity_contract_raw=sensitivity_raw,
        runtime_contract=runtime,
        runtime_contract_raw=runtime_raw,
        environments=environments,
    )
    assert report["overall_sensitivity_pass"] is False
    assert any(reason.startswith("R1_INCOMPLETE_PAIR") for reason in report["reason_codes"])


def test_r2_reports_direction_reversal_and_worst_case() -> None:
    runtime, runtime_raw, sensitivity, sensitivity_raw = _contracts()
    environments = {
        "environment_a": _environment_pair(_stable(cpu_label="cpu-a"), runtime, runtime_raw),
        "environment_b": _environment_pair(_stable(cpu_label="cpu-b"), runtime, runtime_raw),
    }
    payload = _sensitivity_input(runtime_raw=runtime_raw, sensitivity_raw=sensitivity_raw)
    target = next(
        record
        for record in payload["observations"]
        if record["stage"] == "R1"
        and record["environment_id"] == "environment_b"
        and record["method"] == "CANDIDATE"
        and record["pair_id"] == "case_0"
    )
    target["value_hex"] = (11.0).hex()
    report = aggregate_module.aggregate(
        input_payload=payload,
        sensitivity_contract=sensitivity,
        sensitivity_contract_raw=sensitivity_raw,
        runtime_contract=runtime,
        runtime_contract_raw=runtime_raw,
        environments=environments,
    )
    row = report["r2_cross_machine_relative_advantage"][0]
    assert row["passed"] is False
    assert row["advantage_direction_invariant"] is False
    assert row["worst_case_paired_case_id"] == "case_0"
    assert any(reason.startswith("R2_DIRECTION_CHANGED") for reason in report["reason_codes"])


def test_r0_bitwise_mode_checks_artifacts_not_pinn_weights() -> None:
    runtime, runtime_raw, sensitivity, sensitivity_raw = _contracts()
    environments = {
        "environment_a": _environment_pair(_stable(cpu_label="cpu-a"), runtime, runtime_raw),
        "environment_b": _environment_pair(_stable(cpu_label="cpu-b"), runtime, runtime_raw),
    }
    payload = _sensitivity_input(
        runtime_raw=runtime_raw,
        sensitivity_raw=sensitivity_raw,
        metric=_metric(r0_comparison="ARTIFACT_BITWISE"),
    )
    report = aggregate_module.aggregate(
        input_payload=payload,
        sensitivity_contract=sensitivity,
        sensitivity_contract_raw=sensitivity_raw,
        runtime_contract=runtime,
        runtime_contract_raw=runtime_raw,
        environments=environments,
    )
    assert report["overall_sensitivity_pass"] is False
    assert any(reason.startswith("R0_ARTIFACT_MISMATCH") for reason in report["reason_codes"])


def test_windows_affinity_fails_closed_above_one_processor_group(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delattr(collector.os, "sched_getaffinity", raising=False)
    monkeypatch.setattr(collector.sys, "platform", "win32")
    monkeypatch.setattr(collector.os, "cpu_count", lambda: 128)

    assert collector._process_affinity() == {
        "logical_cpu_ids": None,
        "probe_ok": False,
    }


def test_tolerances_must_be_prespecified_and_decimal_json_floats_are_rejected() -> None:
    runtime, runtime_raw, sensitivity, sensitivity_raw = _contracts()
    environments = {
        "environment_a": _environment_pair(_stable(cpu_label="cpu-a"), runtime, runtime_raw),
        "environment_b": _environment_pair(_stable(cpu_label="cpu-b"), runtime, runtime_raw),
    }
    payload = _sensitivity_input(runtime_raw=runtime_raw, sensitivity_raw=sensitivity_raw)
    payload["metric_contracts"][0]["tolerance_frozen_before_observation"] = False
    with pytest.raises(ComputeAuditError, match="not prespecified"):
        aggregate_module.aggregate(
            input_payload=payload,
            sensitivity_contract=sensitivity,
            sensitivity_contract_raw=sensitivity_raw,
            runtime_contract=runtime,
            runtime_contract_raw=runtime_raw,
            environments=environments,
        )

    payload = _sensitivity_input(runtime_raw=runtime_raw, sensitivity_raw=sensitivity_raw)
    payload["observations"][0]["value_hex"] = 1.0
    with pytest.raises(ComputeAuditError, match="JSON float"):
        aggregate_module.aggregate(
            input_payload=payload,
            sensitivity_contract=sensitivity,
            sensitivity_contract_raw=sensitivity_raw,
            runtime_contract=runtime,
            runtime_contract_raw=runtime_raw,
            environments=environments,
        )

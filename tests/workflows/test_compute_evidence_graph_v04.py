from __future__ import annotations

import copy
import importlib.util
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from scripts.remote import verify_compute_evidence_graph_v04 as graph_verifier
from scripts.remote.compute_audit_common import (
    ComputeAuditError,
    canonical_json_bytes,
    sha256_bytes,
    sha256_value,
)

ROOT = Path(__file__).resolve().parents[2]
CONTRACT_PATH = ROOT / "configs/environments/compute_evidence_graph_contract_v0.4.json"
LEGACY_FIXTURE_PATH = ROOT / "tests/workflows/test_compute_environment_identity_admission_v03.py"
SCRIPT_PATH = ROOT / "scripts/remote/verify_compute_evidence_graph_v04.py"

ANALYSIS_ID = "urban_traffic_compute_v04"
ENTRY_ID = "entry_001"
PREREGISTRATION_COMMIT = "1" * 40
EXECUTION_COMMIT = "2" * 40
PLAN_COMMITMENT = "3" * 64
RUN_ID = "run_001"
WORKLOAD_ID = "workload_001"
PROCESS_NONCE = sha256_bytes(b"process-nonce")


def _load_legacy_fixture_module() -> Any:
    specification = importlib.util.spec_from_file_location(
        "_compute_v03_fixture_builder", LEGACY_FIXTURE_PATH
    )
    assert specification is not None and specification.loader is not None
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


LEGACY = _load_legacy_fixture_module()


def _binding() -> dict[str, str]:
    return {
        "analysis_id": ANALYSIS_ID,
        "canonical_plan_commitment_sha256": PLAN_COMMITMENT,
        "entry_id": ENTRY_ID,
        "execution_commit": EXECUTION_COMMIT,
        "preregistration_commit": PREREGISTRATION_COMMIT,
    }


@dataclass
class BuiltGraph:
    graph: dict[str, Any]
    raw_root: Path

    def raw(self) -> bytes:
        return canonical_json_bytes(self.graph)

    def read_json(self, reference: dict[str, Any]) -> dict[str, Any]:
        return json.loads((self.raw_root / reference["relative_path"]).read_bytes())

    def rewrite_json(self, reference: dict[str, Any], value: dict[str, Any]) -> None:
        raw = canonical_json_bytes(value)
        (self.raw_root / reference["relative_path"]).write_bytes(raw)
        reference["byte_length"] = len(raw)
        reference["sha256"] = sha256_bytes(raw)


class RawBuilder:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir()
        self.counter = 0

    def add(self, role: str, label: str, raw: bytes) -> dict[str, Any]:
        self.counter += 1
        relative = f"{self.counter:03d}_{label}"
        (self.root / relative).write_bytes(raw)
        return {
            "byte_length": len(raw),
            "relative_path": relative,
            "role": role,
            "sha256": sha256_bytes(raw),
        }


def _preregistration_report() -> dict[str, Any]:
    return {
        **_binding(),
        "boundary_receipts": {
            "first_environment_pre_boundary_sha256": sha256_bytes(b"env-boundary"),
            "first_result_boundary_sha256": sha256_bytes(b"result-boundary"),
        },
        "declared_chronology_consistency_passed": True,
        "formal_post_execution_preregistration_admission": False,
        "formal_preregistration_admission": False,
        "git_object_format": "sha1",
        "git_object_integrity_replay_passed": True,
        "mode": "POST_EXECUTION_OBJECT_INTEGRITY_AND_DECLARED_CHRONOLOGY_AUDIT",
        "reason_codes": [
            "COMPLETE_RESULT_SENSITIVITY_PLAN_SEMANTIC_REPLAY_NOT_IMPLEMENTED",
            "INDEPENDENT_TRUSTED_TIMESTAMP_NOT_IMPLEMENTED",
        ],
        "schema_version": "RESULT_SENSITIVITY_PREREGISTRATION_REPORT-v0.3",
    }


def _profile(workload_kind: str) -> dict[str, Any]:
    return graph_verifier.PROFILE_RULES[workload_kind]


def _input_bytes(role: str) -> bytes:
    return f"frozen urban-traffic input for {role}\n".encode()


def _result_bytes(role: str) -> bytes:
    return f"captured urban-traffic result for {role}\n".encode()


def _legacy_v03_triplet(
    *,
    workload_kind: str,
    workload_spec_sha256: str,
    scientific_input_sha256: str,
    result_manifest_sha256: str,
    command_manifest_sha256: str,
) -> tuple[bytes, bytes, bytes, str]:
    rules = _profile(workload_kind)
    profile = rules["compute_profile"]
    if profile == "STRICT_CPU_REF":
        allocation = LEGACY._allocation()
        axes = None
    else:
        uuid_token = "GPU-12345678-1234-1234-1234-123456789ABC"
        allocation = LEGACY._gpu_allocation(
            uuid_token=uuid_token,
            pci_label="gpu-pci",
        )
        axes = LEGACY._gpu_axes(allocation)
    pre = LEGACY._receipt(
        phase="ENV_PRE",
        monotonic_ns=100,
        allocation=allocation,
        axes=axes,
        profile=profile,
    )
    post = LEGACY._receipt(
        phase="ENV_POST",
        monotonic_ns=400,
        allocation=copy.deepcopy(allocation),
        axes=copy.deepcopy(axes),
        profile=profile,
    )
    for receipt in (pre, post):
        receipt["process_nonce"] = PROCESS_NONCE
        receipt["run_id"] = RUN_ID
        receipt["scientific_input_manifest_sha256"] = scientific_input_sha256
        receipt["workload_id"] = WORKLOAD_ID
        receipt["workload_spec_sha256"] = workload_spec_sha256
        LEGACY._refresh_receipt(receipt)
    pre_raw = canonical_json_bytes(pre)
    post_raw = canonical_json_bytes(post)
    workload = LEGACY._workload(pre_raw, post_raw)
    workload["result_manifest_sha256"] = result_manifest_sha256
    workload["scientific_input_manifest_sha256"] = scientific_input_sha256
    workload["workload_command_manifest_sha256"] = command_manifest_sha256
    workload["workload_spec_sha256"] = workload_spec_sha256
    workload["workload_receipt_sha256"] = sha256_value(
        {key: value for key, value in workload.items() if key != "workload_receipt_sha256"}
    )
    return pre_raw, canonical_json_bytes(workload), post_raw, pre["process_identity_sha256"]


def _build_graph(tmp_path: Path, *, workload_kind: str = "SUMO_TRAFFIC_CPU") -> BuiltGraph:
    rules = _profile(workload_kind)
    raw_root = tmp_path / "raw"
    raw = RawBuilder(raw_root)

    preregistration_ref = raw.add(
        "PREREGISTRATION_REPORT",
        "preregistration.json",
        canonical_json_bytes(_preregistration_report()),
    )

    entrypoint_path = (
        "scripts/workloads/run_sumo_traffic.py"
        if workload_kind == "SUMO_TRAFFIC_CPU"
        else "scripts/workloads/run_pinn_eager.py"
    )
    supervisor_path = "scripts/remote/compute_trusted_supervisor_v04.py"
    source_blobs: dict[str, tuple[bytes, str, dict[str, Any] | None]] = {}
    for path, body in (
        (entrypoint_path, b"# frozen workload entrypoint\n"),
        (supervisor_path, b"# frozen trusted supervisor\n"),
    ):
        oid = graph_verifier.git_blob_id(body, object_format="sha1")
        source_blobs[path] = (body, oid, raw.add("EXECUTION_BLOB", path.replace("/", "_"), body))

    input_entries: list[dict[str, Any]] = []
    for index, role in enumerate(rules["required_input_roles"]):
        logical_path = f"inputs/{index:02d}_{role.lower()}.dat"
        body = _input_bytes(role)
        oid = graph_verifier.git_blob_id(body, object_format="sha1")
        input_ref = raw.add("INPUT_ARTIFACT", logical_path.replace("/", "_"), body)
        source_blobs[logical_path] = (body, oid, None)
        input_entries.append(
            {
                "artifact_id": f"input_{index:02d}_{role.lower()}",
                "git_blob_oid": oid,
                "logical_path": logical_path,
                "mode": "100644",
                "raw_material": input_ref,
                "role": role,
            }
        )
    input_entries.sort(key=lambda item: item["artifact_id"])

    tree_records = []
    for path in sorted(source_blobs):
        _, oid, _ = source_blobs[path]
        tree_records.append(f"100644 blob {oid}\t{path}\0".encode())
    tree_ref = raw.add("EXECUTION_GIT_TREE", "execution_tree.raw", b"".join(tree_records))

    input_manifest = {
        **_binding(),
        "entries": input_entries,
        "observation_semantics": "RAW_BYTES_PRESENT_NOT_CONSUMPTION_ATTESTED",
        "run_id": RUN_ID,
        "schema_version": "SCIENTIFIC_INPUT_MANIFEST-v0.4",
        "workload_id": WORKLOAD_ID,
        "workload_kind": workload_kind,
    }
    input_manifest_ref = raw.add(
        "SCIENTIFIC_INPUT_MANIFEST",
        "scientific_inputs.json",
        canonical_json_bytes(input_manifest),
    )

    result_entries: list[dict[str, Any]] = []
    for index, role in enumerate(rules["required_result_roles"]):
        body = _result_bytes(role)
        result_entries.append(
            {
                "artifact_id": f"result_{index:02d}_{role.lower()}",
                "logical_path": f"results/{index:02d}_{role.lower()}.dat",
                "raw_material": raw.add(
                    "RESULT_ARTIFACT", f"result_{index:02d}_{role.lower()}.dat", body
                ),
                "role": role,
            }
        )
    result_entries.sort(key=lambda item: item["artifact_id"])
    result_manifest = {
        **_binding(),
        "entries": result_entries,
        "observation_semantics": "RAW_BYTES_COPIED_NOT_SCIENTIFIC_ESTIMAND_REPLAYED",
        "run_id": RUN_ID,
        "schema_version": "RESULT_ARTIFACT_MANIFEST-v0.4",
        "workload_id": WORKLOAD_ID,
        "workload_kind": workload_kind,
    }
    result_manifest_ref = raw.add(
        "RESULT_MANIFEST", "results.json", canonical_json_bytes(result_manifest)
    )

    workload_spec = {
        **_binding(),
        "accelerator_mode": rules["accelerator_mode"],
        "checkpoint_mode": rules["checkpoint_mode"],
        "compile_mode": rules["compile_mode"],
        "entrypoint_relative_path": entrypoint_path,
        "profile": rules["compute_profile"],
        "run_id": RUN_ID,
        "schema_version": "COMPUTE_TRUSTED_WORKLOAD_SPEC-v0.4",
        "scientific_input_manifest_sha256": input_manifest_ref["sha256"],
        "trusted_supervisor_relative_path": supervisor_path,
        "workload_id": WORKLOAD_ID,
        "workload_kind": workload_kind,
    }
    workload_spec_ref = raw.add(
        "WORKLOAD_SPEC", "workload_spec.json", canonical_json_bytes(workload_spec)
    )

    execution_entries = []
    for path in sorted((entrypoint_path, supervisor_path)):
        body, oid, body_ref = source_blobs[path]
        assert body_ref is not None
        execution_entries.append(
            {
                "byte_length": len(body),
                "git_blob_oid": oid,
                "mode": "100644",
                "raw_material": body_ref,
                "relative_path": path,
                "sha256": sha256_bytes(body),
            }
        )
    execution_root_manifest = {
        **_binding(),
        "entries": execution_entries,
        "entrypoint_relative_path": entrypoint_path,
        "execution_commit_tree_raw": tree_ref,
        "materialization_mode": "IMMUTABLE_GIT_OBJECT_MATERIALIZATION",
        "observation_semantics": "STRUCTURAL_DECLARATION_NOT_KERNEL_ATTESTED",
        "read_only_observed": True,
        "schema_version": "IMMUTABLE_EXECUTION_ROOT_MANIFEST-v0.4",
        "trusted_supervisor_relative_path": supervisor_path,
        "worktree_execution_used": False,
    }
    execution_root_ref = raw.add(
        "EXECUTION_ROOT_MANIFEST",
        "execution_root.json",
        canonical_json_bytes(execution_root_manifest),
    )

    environment = {
        "CUDA_VISIBLE_DEVICES": (
            ""
            if workload_kind == "SUMO_TRAFFIC_CPU"
            else "GPU-12345678-1234-1234-1234-123456789ABC"
        ),
        "PYTHONHASHSEED": "26082901",
    }
    command_manifest = {
        **_binding(),
        "argv": [entrypoint_path, "--frozen-urban-traffic-workload"],
        "cwd_relative_path": ".",
        "entrypoint_relative_path": entrypoint_path,
        "environment": environment,
        "environment_sha256": sha256_value(environment),
        "execution_mode": "IMMUTABLE_GIT_OBJECT_MATERIALIZATION",
        "execution_root_manifest_sha256": execution_root_ref["sha256"],
        "python_flags": ["-I", "-B", "-X", "utf8"],
        "run_id": RUN_ID,
        "schema_version": "WORKLOAD_COMMAND_MANIFEST-v0.4",
        "scientific_input_manifest_sha256": input_manifest_ref["sha256"],
        "shell": False,
        "workload_id": WORKLOAD_ID,
        "workload_kind": workload_kind,
        "workload_spec_sha256": workload_spec_ref["sha256"],
    }
    command_ref = raw.add(
        "WORKLOAD_COMMAND_MANIFEST", "command.json", canonical_json_bytes(command_manifest)
    )

    pre_raw, workload_raw, post_raw, process_identity_sha256 = _legacy_v03_triplet(
        workload_kind=workload_kind,
        workload_spec_sha256=workload_spec_ref["sha256"],
        scientific_input_sha256=input_manifest_ref["sha256"],
        result_manifest_sha256=result_manifest_ref["sha256"],
        command_manifest_sha256=command_ref["sha256"],
    )
    pre_ref = raw.add("COMPUTE_ENV_PRE_V03", "environment_pre_v03.json", pre_raw)
    workload_ref = raw.add("COMPUTE_WORKLOAD_V03", "workload_v03.json", workload_raw)
    post_ref = raw.add("COMPUTE_ENV_POST_V03", "environment_post_v03.json", post_raw)

    process_records = [
        {
            "argv_raw": raw.add(
                "PROCESS_CMDLINE",
                "supervisor_cmdline.raw",
                b"python\0" + supervisor_path.encode() + b"\0",
            ),
            "environ_raw": raw.add(
                "PROCESS_ENVIRON",
                "supervisor_environ.raw",
                b"".join(f"{key}={environment[key]}\0".encode() for key in sorted(environment)),
            ),
            "executable_raw": raw.add("PROCESS_EXECUTABLE", "python.bin", b"python"),
            "parent_record_id": None,
            "process_record_id": "process_00_supervisor",
            "role": "TRUSTED_SUPERVISOR",
        }
    ]
    if workload_kind == "SUMO_TRAFFIC_CPU":
        process_records.append(
            {
                "argv_raw": raw.add(
                    "PROCESS_CMDLINE", "sumo_cmdline.raw", b"sumo\0-c\0case.sumocfg\0"
                ),
                "environ_raw": raw.add(
                    "PROCESS_ENVIRON", "sumo_environ.raw", b"SUMO_HOME=/frozen/sumo\0"
                ),
                "executable_raw": raw.add("PROCESS_EXECUTABLE", "sumo.bin", b"sumo-binary"),
                "parent_record_id": "process_00_supervisor",
                "process_record_id": "process_01_sumo",
                "role": "SUMO_TRAFFIC_SIMULATOR",
            }
        )
    process_tree = {
        **_binding(),
        "kernel_event_replay_implemented": False,
        "launcher_owned_cgroup_implemented": False,
        "observation_semantics": "STRUCTURAL_DECLARATION_NOT_KERNEL_EVENT_REPLAY",
        "processes": process_records,
        "run_id": RUN_ID,
        "schema_version": "TRUSTED_PROCESS_TREE_MANIFEST-v0.4",
        "supervisor_process_identity_sha256": process_identity_sha256,
        "supervisor_process_nonce": PROCESS_NONCE,
        "terminal_cgroup_empty_attested": False,
        "workload_id": WORKLOAD_ID,
        "workload_kind": workload_kind,
    }
    process_tree_ref = raw.add(
        "PROCESS_TREE_MANIFEST", "process_tree.json", canonical_json_bytes(process_tree)
    )

    supervisor_receipt = {
        **_binding(),
        "execution_root_manifest_sha256": execution_root_ref["sha256"],
        "observation_semantics": "STRUCTURAL_BINDING_NOT_TRUSTED_ATTESTATION",
        "post_raw_sha256": post_ref["sha256"],
        "pre_raw_sha256": pre_ref["sha256"],
        "process_identity_sha256": process_identity_sha256,
        "process_nonce": PROCESS_NONCE,
        "process_tree_manifest_sha256": process_tree_ref["sha256"],
        "result_manifest_sha256": result_manifest_ref["sha256"],
        "run_id": RUN_ID,
        "schema_version": "TRUSTED_SUPERVISOR_RECEIPT-v0.4",
        "scientific_input_manifest_sha256": input_manifest_ref["sha256"],
        "workload_command_manifest_sha256": command_ref["sha256"],
        "workload_id": WORKLOAD_ID,
        "workload_kind": workload_kind,
        "workload_raw_sha256": workload_ref["sha256"],
        "workload_spec_sha256": workload_spec_ref["sha256"],
    }
    supervisor_ref = raw.add(
        "TRUSTED_SUPERVISOR_RECEIPT",
        "supervisor.json",
        canonical_json_bytes(supervisor_receipt),
    )

    graph = {
        "analysis_binding": {
            **_binding(),
            "git_object_format": "sha1",
            "preregistration_report_raw": preregistration_ref,
        },
        "compute_environment_v03": {
            "post_raw": post_ref,
            "pre_raw": pre_ref,
            "workload_raw": workload_ref,
        },
        "contract_sha256": graph_verifier.EXPECTED_CONTRACT_SHA256,
        "execution_binding": {
            "execution_root_manifest_raw": execution_root_ref,
            "process_tree_manifest_raw": process_tree_ref,
            "trusted_supervisor_receipt_raw": supervisor_ref,
            "workload_command_manifest_raw": command_ref,
        },
        "graph_id": f"graph_{workload_kind.lower()}",
        "schema_version": graph_verifier.GRAPH_SCHEMA,
        "scientific_artifacts": {
            "result_manifest_raw": result_manifest_ref,
            "scientific_input_manifest_raw": input_manifest_ref,
        },
        "workload_binding": {
            "profile": rules["compute_profile"],
            "run_id": RUN_ID,
            "workload_id": WORKLOAD_ID,
            "workload_kind": workload_kind,
            "workload_spec_raw": workload_spec_ref,
        },
    }
    return BuiltGraph(graph=graph, raw_root=raw_root)


def _verify(built: BuiltGraph) -> dict[str, Any]:
    return graph_verifier.verify_evidence_graph(
        graph_raw=built.raw(), raw_root=built.raw_root, contract_path=CONTRACT_PATH
    )


def _rewrite_process_tree_and_rebind_supervisor(
    built: BuiltGraph, process_tree: dict[str, Any]
) -> None:
    tree_ref = built.graph["execution_binding"]["process_tree_manifest_raw"]
    built.rewrite_json(tree_ref, process_tree)
    supervisor_ref = built.graph["execution_binding"]["trusted_supervisor_receipt_raw"]
    supervisor = built.read_json(supervisor_ref)
    supervisor["process_tree_manifest_sha256"] = tree_ref["sha256"]
    built.rewrite_json(supervisor_ref, supervisor)


def test_contract_freezes_ten_blockers_and_no_pass_policy() -> None:
    contract, raw = graph_verifier.load_contract(CONTRACT_PATH)
    assert sha256_bytes(raw) == graph_verifier.EXPECTED_CONTRACT_SHA256
    assert contract["hard_blockers"] == list(graph_verifier.HARD_BLOCKERS)
    assert contract["factor_axes"] == list(graph_verifier.FACTOR_AXES)
    assert contract["formal_policy"]["formal_admission"] is False
    assert contract["formal_policy"]["no_blocker_pass_can_be_emitted"] is True


@pytest.mark.parametrize("workload_kind", ["SUMO_TRAFFIC_CPU", "PINN_SINGLE_GPU_EAGER"])
def test_complete_graph_replays_real_v03_triplet_but_never_becomes_formal(
    tmp_path: Path, workload_kind: str
) -> None:
    report = _verify(_build_graph(tmp_path, workload_kind=workload_kind))
    assert report["structural_replay_complete"] is True
    assert report["formal_admission"] is False
    assert report["pass_blockers"] == []
    assert set(report["blocker_statuses"]) == set(graph_verifier.HARD_BLOCKERS)
    assert "PASS" not in report["blocker_statuses"].values()
    if workload_kind == "SUMO_TRAFFIC_CPU":
        assert report["not_applicable_blockers"] == [
            "CHECKPOINT_ARTIFACT_REPLAY_UNIMPLEMENTED",
            "GPU_IDENTIFIER_PREIMAGE_FORMAT_ATTESTATION_UNIMPLEMENTED",
            "PYTORCH_COMPILE_EXECUTION_BINDING_UNIMPLEMENTED",
        ]
        for blocker in (
            "CONTAINER_NAMESPACE_BOUNDARY_ATTESTATION_UNIMPLEMENTED",
            "DESCENDANT_PROCESS_OS_CLOSURE_UNIMPLEMENTED",
            "DYNAMIC_LOADER_WORKLOAD_BOUNDARY_ATTESTATION_UNIMPLEMENTED",
            "RNG_SEED_APPLICATION_ATTESTATION_UNIMPLEMENTED",
            "SCIENTIFIC_INPUT_CONSUMPTION_BINDING_UNIMPLEMENTED",
            "TRUSTED_SCHEDULER_ALLOCATION_ATTESTATION_UNIMPLEMENTED",
            "WORKLOAD_EXECUTION_BINDING_UNIMPLEMENTED",
        ):
            assert report["blocker_statuses"][blocker] == "BLOCK"
    else:
        assert report["not_applicable_blockers"] == []
        assert set(report["blocker_statuses"].values()) == {"BLOCK"}


def test_caller_cannot_inject_a_pass_or_formal_claim(tmp_path: Path) -> None:
    built = _build_graph(tmp_path)
    built.graph["blocker_statuses"] = {blocker: "PASS" for blocker in graph_verifier.HARD_BLOCKERS}
    built.graph["formal_admission"] = True
    with pytest.raises(ComputeAuditError, match="unexpected keys|caller-supplied"):
        _verify(built)


def test_pre_workload_post_splice_is_rejected_by_production_v03_replay(tmp_path: Path) -> None:
    built = _build_graph(tmp_path)
    compute = built.graph["compute_environment_v03"]
    spliced_raw = (built.raw_root / compute["pre_raw"]["relative_path"]).read_bytes()
    workload_ref = compute["workload_raw"]
    (built.raw_root / workload_ref["relative_path"]).write_bytes(spliced_raw)
    workload_ref["byte_length"] = len(spliced_raw)
    workload_ref["sha256"] = sha256_bytes(spliced_raw)
    with pytest.raises(ComputeAuditError):
        _verify(built)


def test_preregistration_and_execution_commit_mismatch_is_rejected(tmp_path: Path) -> None:
    built = _build_graph(tmp_path)
    built.graph["analysis_binding"]["execution_commit"] = "4" * 40
    with pytest.raises(ComputeAuditError, match="execution_commit|execution commit"):
        _verify(built)


def test_hash_only_scientific_input_without_raw_bytes_is_rejected(tmp_path: Path) -> None:
    built = _build_graph(tmp_path)
    input_ref = built.graph["scientific_artifacts"]["scientific_input_manifest_raw"]
    manifest = built.read_json(input_ref)
    artifact_ref = manifest["entries"][0]["raw_material"]
    (built.raw_root / artifact_ref["relative_path"]).unlink()
    with pytest.raises(ComputeAuditError, match="missing raw material"):
        _verify(built)


def test_mutable_worktree_execution_is_rejected_before_other_bindings(tmp_path: Path) -> None:
    built = _build_graph(tmp_path)
    root_ref = built.graph["execution_binding"]["execution_root_manifest_raw"]
    manifest = built.read_json(root_ref)
    manifest["materialization_mode"] = "MUTABLE_WORKTREE"
    manifest["worktree_execution_used"] = True
    built.rewrite_json(root_ref, manifest)
    with pytest.raises(ComputeAuditError, match="mutable worktree"):
        _verify(built)


def test_missing_raw_process_material_is_rejected(tmp_path: Path) -> None:
    built = _build_graph(tmp_path)
    tree_ref = built.graph["execution_binding"]["process_tree_manifest_raw"]
    process_tree = built.read_json(tree_ref)
    cmdline_ref = process_tree["processes"][0]["argv_raw"]
    (built.raw_root / cmdline_ref["relative_path"]).unlink()
    with pytest.raises(ComputeAuditError, match="missing raw material"):
        _verify(built)


@pytest.mark.parametrize(
    ("role", "replacement", "message"),
    [
        ("TRUSTED_SUPERVISOR", b"forged-python", "supervisor executable"),
        ("SUMO_TRAFFIC_SIMULATOR", b"forged-sumo", "SUMO executable"),
    ],
)
def test_raw_process_executable_must_match_v03_identity(
    tmp_path: Path, role: str, replacement: bytes, message: str
) -> None:
    built = _build_graph(tmp_path)
    tree_ref = built.graph["execution_binding"]["process_tree_manifest_raw"]
    process_tree = built.read_json(tree_ref)
    record = next(item for item in process_tree["processes"] if item["role"] == role)
    executable_ref = record["executable_raw"]
    (built.raw_root / executable_ref["relative_path"]).write_bytes(replacement)
    executable_ref["byte_length"] = len(replacement)
    executable_ref["sha256"] = sha256_bytes(replacement)
    _rewrite_process_tree_and_rebind_supervisor(built, process_tree)
    with pytest.raises(ComputeAuditError, match=message):
        _verify(built)


def test_raw_supervisor_environment_must_cover_command_environment(tmp_path: Path) -> None:
    built = _build_graph(tmp_path)
    tree_ref = built.graph["execution_binding"]["process_tree_manifest_raw"]
    process_tree = built.read_json(tree_ref)
    supervisor = next(
        item for item in process_tree["processes"] if item["role"] == "TRUSTED_SUPERVISOR"
    )
    environ_ref = supervisor["environ_raw"]
    replacement = b"CUDA_VISIBLE_DEVICES=\0PYTHONHASHSEED=7\0"
    (built.raw_root / environ_ref["relative_path"]).write_bytes(replacement)
    environ_ref["byte_length"] = len(replacement)
    environ_ref["sha256"] = sha256_bytes(replacement)
    _rewrite_process_tree_and_rebind_supervisor(built, process_tree)
    with pytest.raises(ComputeAuditError, match="supervisor environment"):
        _verify(built)


def test_sumo_cannot_use_gpu_profile_to_manufacture_non_applicability(tmp_path: Path) -> None:
    built = _build_graph(tmp_path)
    built.graph["workload_binding"]["profile"] = "STRICT_GPU_REF"
    with pytest.raises(ComputeAuditError, match="profile"):
        _verify(built)


def test_noncanonical_graph_bytes_are_rejected(tmp_path: Path) -> None:
    built = _build_graph(tmp_path)
    noncanonical = json.dumps(built.graph, indent=2).encode()
    with pytest.raises(ComputeAuditError, match="canonical"):
        graph_verifier.verify_evidence_graph(
            graph_raw=noncanonical, raw_root=built.raw_root, contract_path=CONTRACT_PATH
        )


def test_raw_evidence_path_cannot_be_reused_across_roles(tmp_path: Path) -> None:
    built = _build_graph(tmp_path)
    compute = built.graph["compute_environment_v03"]
    compute["post_raw"] = copy.deepcopy(compute["pre_raw"])
    compute["post_raw"]["role"] = "COMPUTE_ENV_POST_V03"
    with pytest.raises(ComputeAuditError, match="reused"):
        _verify(built)


def test_cli_process_stdout_reports_structural_replay_but_exits_nonformal(
    tmp_path: Path,
) -> None:
    built = _build_graph(tmp_path)
    graph_path = tmp_path / "graph.json"
    graph_path.write_bytes(built.raw())

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT_PATH),
            "--graph",
            str(graph_path),
            "--raw-root",
            str(built.raw_root),
            "--contract",
            str(CONTRACT_PATH),
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
    )

    report = json.loads(completed.stdout)
    assert (
        completed.returncode == graph_verifier.STRUCTURAL_ONLY_NOT_FORMALLY_ADMITTED_EXIT_CODE == 3
    )
    assert completed.stderr == b""
    assert report["structural_replay_complete"] is True
    assert report["formal_admission"] is False


def test_cli_output_is_written_exclusively_before_nonformal_exit(
    tmp_path: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    built = _build_graph(tmp_path)
    graph_path = tmp_path / "graph.json"
    output_path = tmp_path / "structural-report.json"
    graph_path.write_bytes(built.raw())
    arguments = [
        "--graph",
        str(graph_path),
        "--raw-root",
        str(built.raw_root),
        "--contract",
        str(CONTRACT_PATH),
        "--output",
        str(output_path),
    ]

    first_exit_code = graph_verifier.main(arguments)
    first_capture = capfd.readouterr()
    first_raw = output_path.read_bytes()
    first_report = json.loads(first_raw)
    assert first_exit_code == graph_verifier.STRUCTURAL_ONLY_NOT_FORMALLY_ADMITTED_EXIT_CODE
    assert first_capture.out == f"{first_report['report_sha256']}\n"
    assert first_capture.err == ""
    assert first_report["formal_admission"] is False

    second_exit_code = graph_verifier.main(arguments)
    second_capture = capfd.readouterr()
    assert second_exit_code == 2
    assert second_capture.out == ""
    assert json.loads(second_capture.err)["error_type"] == "ComputeAuditError"
    assert output_path.read_bytes() == first_raw


def test_cli_invalid_graph_uses_parse_failure_exit_code_two(tmp_path: Path) -> None:
    raw_root = tmp_path / "raw"
    raw_root.mkdir()
    graph_path = tmp_path / "invalid-graph.json"
    graph_path.write_bytes(b"{}")

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT_PATH),
            "--graph",
            str(graph_path),
            "--raw-root",
            str(raw_root),
            "--contract",
            str(CONTRACT_PATH),
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
    )

    failure = json.loads(completed.stderr)
    assert completed.returncode == 2
    assert completed.stdout == b""
    assert failure["error_type"] == "ComputeAuditError"
    assert set(failure) == {"error_message_sha256", "error_type"}

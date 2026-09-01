#!/usr/bin/env python3
"""Run the fixed F-H1 finite-cluster server replay in a fresh process."""

from __future__ import annotations

import argparse
import hashlib
import importlib
import os
import stat
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

if __package__:
    from scripts.remote import fh1_finite_cluster_replay_common_v01 as replay_common
    from scripts.remote.compute_audit_common import (
        canonical_json_bytes,
        load_json_bytes,
        require_exact_keys,
        require_sha256,
        sha256_bytes,
    )
else:  # pragma: no cover - direct-path CLI and isolated worker
    import fh1_finite_cluster_replay_common_v01 as replay_common
    from compute_audit_common import (
        canonical_json_bytes,
        load_json_bytes,
        require_exact_keys,
        require_sha256,
        sha256_bytes,
    )


class FH1FixedRunnerError(ValueError):
    """Raised when the fixed server runner fails closed."""


_INTERNAL_WORKER_ENVIRONMENT = "FH1_FIXED_RUNNER_INTERNAL_WORKER_V01"
_CHILD_TIMEOUT_SECONDS = 7 * 24 * 60 * 60
_MAX_INPUT_BYTES = 16_000_000
_MAX_BUNDLE_BYTES = 256 * 1024 * 1024
_EMPTY_BUNDLE_MEMBERS = frozenset({"source_pre/status.raw", "source_post/status.raw"})
_SCHEDULER_ENVIRONMENT = (
    "LSB_JOBID",
    "PBS_JOBID",
    "PBS_NP",
    "SLURM_CPUS_ON_NODE",
    "SLURM_CPU_BIND_LIST",
    "SLURM_JOB_ID",
    "SLURM_JOB_NODELIST",
    "SLURM_LOCALID",
    "SLURM_NODEID",
    "SLURM_NTASKS",
    "SLURM_PROCID",
)
_FIXED_PYTHON_FLAGS = {
    "bytes_warning": 0,
    "debug": 0,
    "dev_mode": False,
    "dont_write_bytecode": 1,
    "hash_randomization": 0,
    "ignore_environment": 0,
    "inspect": 0,
    "int_max_str_digits": 4300,
    "interactive": 0,
    "isolated": 0,
    "no_site": 0,
    "no_user_site": 1,
    "optimize": 0,
    "quiet": 0,
    "safe_path": False,
    "utf8_mode": 0,
    "verbose": 0,
    "warn_default_encoding": 0,
}
_OPTIONAL_FIXED_PYTHON_FLAGS = {"gil": 1}
_ERROR_SCHEMA_VERSION = "FH1-FINITE-CLUSTER-FIXED-RUNNER-ERROR-v0.1"
_SUCCESS_SCHEMA_VERSION = "FH1-FINITE-CLUSTER-FIXED-RUNNER-SUCCESS-v0.1"


def _is_within(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
    except ValueError:
        return False
    return True


def _resolved_directory(path: Path, *, name: str) -> Path:
    if not isinstance(path, Path):
        raise TypeError(f"{name} must be pathlib.Path")
    try:
        if path.is_symlink() or not path.is_dir():
            raise FH1FixedRunnerError(f"{name} is not an existing real directory")
        resolved = path.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise FH1FixedRunnerError(f"{name} is not an existing real directory") from exc
    if resolved.is_symlink():
        raise FH1FixedRunnerError(f"{name} cannot be a symbolic link")
    return resolved


def _new_output_path(path: Path, *, repo: Path) -> tuple[Path, Path]:
    if not isinstance(path, Path):
        raise TypeError("output_dir must be pathlib.Path")
    if not path.name or path.name in {".", ".."}:
        raise FH1FixedRunnerError("output directory name is invalid")
    try:
        absolute = path.absolute()
        if absolute.exists() or absolute.is_symlink():
            raise FH1FixedRunnerError("output directory must not already exist")
        parent = absolute.parent.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise FH1FixedRunnerError("output directory parent is unavailable") from exc
    candidate = parent / absolute.name
    if _is_within(candidate, repo) or _is_within(repo, candidate):
        raise FH1FixedRunnerError("output directory must be outside the repository")
    pycache = parent / f".{candidate.name}.python-cache-v01"
    if pycache.exists() or pycache.is_symlink() or _is_within(pycache.resolve(strict=False), repo):
        raise FH1FixedRunnerError("isolated Python bytecode-cache path must be new")
    return candidate, pycache


def _require_worker_runtime(system: Any | None = None) -> None:
    runtime = sys if system is None else system
    if not runtime.platform.startswith("linux"):
        raise FH1FixedRunnerError("F-H1 fixed runner requires Linux")
    if any(
        os.environ.get(name) != value for name, value in replay_common.FIXED_CPU_ENVIRONMENT.items()
    ):
        raise FH1FixedRunnerError("fixed CPU prelaunch environment differs")
    required_differ = any(
        type(getattr(runtime.flags, name, None)) is not type(value)
        or getattr(runtime.flags, name, None) != value
        for name, value in _FIXED_PYTHON_FLAGS.items()
    )
    optional_differ = any(
        hasattr(runtime.flags, name)
        and (
            type(getattr(runtime.flags, name)) is not type(value)
            or getattr(runtime.flags, name) != value
        )
        for name, value in _OPTIONAL_FIXED_PYTHON_FLAGS.items()
    )
    try:
        effective_int_limit = runtime.get_int_max_str_digits()
    except (AttributeError, TypeError, ValueError):
        effective_int_limit = None
    effective_int_limit_differ = type(effective_int_limit) is not int or effective_int_limit != 4300
    if (
        runtime.dont_write_bytecode is not True
        or required_differ
        or optional_differ
        or effective_int_limit_differ
    ):
        raise FH1FixedRunnerError("fixed Python startup flags differ")


def _child_environment() -> dict[str, str]:
    inherited = {
        "LD_LIBRARY_PATH",
        "PATH",
        "SYSTEMROOT",
        "WINDIR",
        *_SCHEDULER_ENVIRONMENT,
    }
    result = {name: os.environ[name] for name in inherited if name in os.environ}
    result.update(dict(replay_common.FIXED_CPU_ENVIRONMENT))
    result.update(
        {
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONNOUSERSITE": "1",
            _INTERNAL_WORKER_ENVIRONMENT: "1",
        }
    )
    result.pop("PYTHONHOME", None)
    return result


def _active_scheduler_job_id() -> str | None:
    values = [os.environ[name] for name in _SCHEDULER_ENVIRONMENT if name in os.environ]
    job_values = [
        value
        for name, value in zip(
            (name for name in _SCHEDULER_ENVIRONMENT if name in os.environ),
            values,
            strict=True,
        )
        if name in {"LSB_JOBID", "PBS_JOBID", "SLURM_JOB_ID"}
    ]
    if any(not value for value in values):
        raise FH1FixedRunnerError("scheduler environment contains an empty value")
    if len(job_values) > 1:
        raise FH1FixedRunnerError("multiple scheduler job identifiers are active")
    return job_values[0] if job_values else None


def _sanitized_error(exc: BaseException) -> dict[str, str]:
    return {
        "error_message_sha256": hashlib.sha256(
            str(exc).encode("utf-8", errors="replace")
        ).hexdigest(),
        "error_schema_version": _ERROR_SCHEMA_VERSION,
        "error_type": type(exc).__name__,
    }


def _print_sanitized_error(exc: BaseException) -> None:
    try:
        raw = canonical_json_bytes(_sanitized_error(exc))
    except BaseException:  # pragma: no cover - last-resort content-free path
        raw = (
            b'{"error_message_sha256":"00000000000000000000000000000000'
            b'00000000000000000000000000000000","error_schema_version":'
            b'"FH1-FINITE-CLUSTER-FIXED-RUNNER-ERROR-v0.1",'
            b'"error_type":"InternalError"}\n'
        )
    sys.stderr.buffer.write(raw)
    sys.stderr.buffer.flush()


def _child_error_identity(stderr: bytes) -> tuple[str, str]:
    try:
        value = load_json_bytes(stderr, name="worker error", require_canonical=True)
        require_exact_keys(
            value,
            {"error_message_sha256", "error_schema_version", "error_type"},
            name="worker error",
        )
        if value["error_schema_version"] != _ERROR_SCHEMA_VERSION:
            raise FH1FixedRunnerError("worker error schema differs")
        error_type = value["error_type"]
        if (
            type(error_type) is not str
            or not error_type
            or len(error_type) > 128
            or not all(character.isalnum() or character == "_" for character in error_type)
        ):
            raise FH1FixedRunnerError("worker error type is invalid")
        digest = require_sha256(value["error_message_sha256"], name="worker error-message SHA-256")
        return error_type, digest
    except BaseException:
        return "WorkerProtocolError", sha256_bytes(stderr)


def _module_origin(module: Any, *, expected_path: Path, name: str) -> None:
    module_file = getattr(module, "__file__", None)
    origin = getattr(getattr(module, "__spec__", None), "origin", None)
    if (
        type(module_file) is not str
        or type(origin) is not str
        or Path(module_file).resolve(strict=True) != expected_path
        or Path(origin).resolve(strict=True) != expected_path
    ):
        raise FH1FixedRunnerError(f"{name} resolved outside the admitted source")


def _tracked_runtime_paths(
    *,
    repo: Path,
    source_identity: Mapping[str, Any],
    source_raws: Mapping[str, bytes],
    source_module: Any,
) -> dict[str, Path]:
    tree = source_module.parse_git_tree(
        source_raws["tree.raw"], object_format=source_identity["object_format"]
    )
    paths: dict[str, Path] = {}
    for relative in replay_common.TRACKED_RUNTIME_RELATIVE_PATHS:
        record = tree.get(relative)
        if (
            type(record) is not dict
            or record.get("type") != "blob"
            or record.get("mode") not in {"100644", "100755"}
        ):
            raise FH1FixedRunnerError("required runtime source is not a tracked regular blob")
        path = (repo / Path(*relative.split("/"))).resolve(strict=True)
        try:
            path.relative_to(repo)
        except ValueError as exc:
            raise FH1FixedRunnerError("tracked runtime path escaped the repository") from exc
        raw, _ = replay_common.read_stable_regular_file_v01(
            path, name=f"tracked runtime source {relative}"
        )
        if (
            source_module.git_blob_id(raw, object_format=source_identity["object_format"])
            != record["object_id"]
        ):
            raise FH1FixedRunnerError("tracked runtime source differs from its Git blob")
        paths[relative] = path
    return paths


def _admit_source_and_import_runtime(
    *, repo: Path, plan: Mapping[str, Any]
) -> tuple[dict[str, Any], dict[str, bytes], Any, Any, Any]:
    source_module = replay_common._trusted_source_module()
    source_identity, source_raws = source_module.collect_source_material(
        repo, plan["source_commit"]
    )
    if Path(source_identity["top_level"]).resolve(strict=True) != repo:
        raise FH1FixedRunnerError("observed Git top level differs from the repository")
    paths = _tracked_runtime_paths(
        repo=repo,
        source_identity=source_identity,
        source_raws=source_raws,
        source_module=source_module,
    )
    if any(name == "cascade_pinn" or name.startswith("cascade_pinn.") for name in sys.modules):
        raise FH1FixedRunnerError("cascade_pinn was imported before source admission")
    source_root = (repo / "src").resolve(strict=True)
    sys.path.insert(0, os.fspath(source_root))
    power = importlib.import_module("cascade_pinn.evaluation.fh1_finite_cluster_power_lab")
    server = importlib.import_module("cascade_pinn.evaluation.fh1_finite_cluster_server_bundle")
    inference = importlib.import_module("cascade_pinn.evaluation.fh1_finite_cluster_inference")
    environment_verifier = replay_common._environment_verifier_module()
    collector = environment_verifier.collector
    inventory = collector.inventory
    audit_module = sys.modules.get(canonical_json_bytes.__module__)
    common_module = sys.modules.get(replay_common.__name__)
    if audit_module is None or common_module is None:
        raise FH1FixedRunnerError("core audit module identity is unavailable")
    bindings = {
        "src/cascade_pinn/evaluation/fh1_finite_cluster_power_lab.py": power,
        "src/cascade_pinn/evaluation/fh1_finite_cluster_server_bundle.py": server,
        "src/cascade_pinn/evaluation/fh1_finite_cluster_inference.py": inference,
        "scripts/remote/compute_audit_common.py": audit_module,
        "scripts/remote/compute_trusted_run_common_v03.py": source_module,
        "scripts/remote/collect_compute_environment_v01.py": inventory,
        "scripts/remote/collect_compute_environment_v03.py": collector,
        "scripts/remote/verify_compute_environment_v03.py": environment_verifier,
        "scripts/remote/fh1_finite_cluster_replay_common_v01.py": common_module,
    }
    for relative, module in bindings.items():
        _module_origin(module, expected_path=paths[relative], name=relative)
    runner_path = paths[replay_common.WORKLOAD_COMMAND_ENTRYPOINT]
    runner_module_file = getattr(sys.modules.get(__name__), "__file__", None)
    if (
        type(runner_module_file) is not str
        or Path(runner_module_file).resolve(strict=True) != runner_path
        or Path(__file__).resolve(strict=True) != runner_path
    ):
        raise FH1FixedRunnerError("fixed runner origin differs from tracked source")
    return source_identity, source_raws, power, server, environment_verifier


def _collect_source_post(
    *, repo: Path, plan: Mapping[str, Any], source_pre: Mapping[str, bytes]
) -> dict[str, bytes]:
    source_module = replay_common._trusted_source_module()
    identity, post = source_module.collect_source_material(repo, plan["source_commit"])
    pre_identity = source_module.replay_source_material(
        source_pre, expected_commit=plan["source_commit"]
    )
    if identity != pre_identity or post != dict(source_pre):
        raise FH1FixedRunnerError("source PRE and POST raw snapshots differ")
    return post


def _load_inputs(
    *, replay_plan_path: Path, reference_path: Path, expected_replay_plan_sha256: str
) -> tuple[
    bytes,
    tuple[int, ...],
    dict[str, Any],
    bytes,
    tuple[int, ...],
]:
    require_sha256(expected_replay_plan_sha256, name="expected replay-plan SHA-256")
    plan_raw, plan_signature = replay_common.read_stable_regular_file_v01(
        replay_plan_path,
        name="external replay plan",
        maximum_bytes=_MAX_INPUT_BYTES,
    )
    plan = replay_common.load_fh1_finite_cluster_replay_plan_v01(
        plan_raw, expected_plan_sha256=expected_replay_plan_sha256
    )
    reference_raw, reference_signature = replay_common.read_stable_regular_file_v01(
        reference_path,
        name="external reference projection",
        maximum_bytes=_MAX_INPUT_BYTES,
    )
    if sha256_bytes(reference_raw) != plan["reference_projection"]["sha256"]:
        raise FH1FixedRunnerError("reference projection differs from the replay plan")
    return plan_raw, plan_signature, plan, reference_raw, reference_signature


def _closed_bundle_bytes(
    directory: Path,
    *,
    required_relative_paths: tuple[str, ...] = replay_common.REQUIRED_OUTPUT_RELATIVE_PATHS,
) -> dict[str, bytes]:
    if type(required_relative_paths) is not tuple or not required_relative_paths:
        raise TypeError("required_relative_paths must be a non-empty exact tuple")
    expected_files = set(required_relative_paths)
    if len(expected_files) != len(required_relative_paths):
        raise FH1FixedRunnerError("required bundle inventory contains duplicates")
    expected_directories: set[str] = set()
    for relative in expected_files:
        components = relative.split("/")
        if any(component in {"", ".", ".."} for component in components):
            raise FH1FixedRunnerError("internal bundle inventory is invalid")
        for count in range(1, len(components)):
            expected_directories.add("/".join(components[:count]))

    def file_identity(metadata: os.stat_result) -> tuple[int, ...]:
        return (
            metadata.st_dev,
            metadata.st_ino,
            metadata.st_mode,
            metadata.st_nlink,
            metadata.st_size,
            metadata.st_mtime_ns,
            metadata.st_ctime_ns,
        )

    def empty_member_identity(path: Path, *, name: str) -> tuple[int, ...]:
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
        try:
            descriptor = os.open(path, flags)
        except OSError as exc:
            raise FH1FixedRunnerError(f"cannot open {name} as a no-follow regular file") from exc
        try:
            metadata = os.fstat(descriptor)
        finally:
            os.close(descriptor)
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1 or metadata.st_size != 0:
            raise FH1FixedRunnerError(f"{name} is not a single-link empty regular file")
        return file_identity(metadata)

    def enumerate_tree() -> tuple[dict[str, Path], dict[str, tuple[int, ...]]]:
        files: dict[str, Path] = {}
        identities: dict[str, tuple[int, ...]] = {}
        directories: set[str] = set()
        pending: list[tuple[Path, str]] = [(directory, "")]
        while pending:
            current, prefix = pending.pop()
            try:
                entries = list(os.scandir(current))
            except OSError as exc:
                raise FH1FixedRunnerError("published bundle cannot be enumerated") from exc
            seen: set[str] = set()
            for entry in entries:
                if entry.name in seen or entry.name in {"", ".", ".."}:
                    raise FH1FixedRunnerError("published bundle entry name is invalid")
                seen.add(entry.name)
                relative = f"{prefix}/{entry.name}" if prefix else entry.name
                try:
                    metadata = entry.stat(follow_symlinks=False)
                    if entry.is_symlink():
                        raise FH1FixedRunnerError("published bundle contains a symbolic link")
                except OSError as exc:
                    raise FH1FixedRunnerError("published bundle identity is unavailable") from exc
                base = (
                    metadata.st_dev,
                    metadata.st_ino,
                    metadata.st_mode,
                    metadata.st_nlink,
                )
                if stat.S_ISDIR(metadata.st_mode):
                    if relative not in expected_directories:
                        raise FH1FixedRunnerError("published bundle contains an extra directory")
                    directories.add(relative)
                    identities[relative] = base
                    pending.append((Path(entry.path), relative))
                elif stat.S_ISREG(metadata.st_mode):
                    if metadata.st_nlink > 1:
                        raise FH1FixedRunnerError("published bundle contains a hard-linked file")
                    if relative not in expected_files:
                        raise FH1FixedRunnerError("published bundle contains an extra file")
                    entry_path = Path(entry.path)
                    if relative in _EMPTY_BUNDLE_MEMBERS and metadata.st_size == 0:
                        identities[relative] = empty_member_identity(
                            entry_path,
                            name=f"published bundle member {relative}",
                        )
                    else:
                        identities[relative] = (
                            *base,
                            metadata.st_size,
                            metadata.st_mtime_ns,
                            metadata.st_ctime_ns,
                        )
                    files[relative] = entry_path
                else:
                    raise FH1FixedRunnerError("published bundle contains a special entry")
        if set(files) != expected_files or directories != expected_directories:
            raise FH1FixedRunnerError("published bundle inventory differs")
        return files, identities

    files, before = enumerate_tree()
    raws: dict[str, bytes] = {}
    for relative in required_relative_paths:
        name = f"published bundle member {relative}"
        identity = before[relative]
        if relative in _EMPTY_BUNDLE_MEMBERS and identity[4] == 0:
            flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
            try:
                descriptor = os.open(files[relative], flags)
            except OSError as exc:
                raise FH1FixedRunnerError(
                    f"cannot open {name} as a no-follow regular file"
                ) from exc
            try:
                opened = os.fstat(descriptor)
                opened_identity = file_identity(opened)
                if (
                    not stat.S_ISREG(opened.st_mode)
                    or opened.st_nlink != 1
                    or opened.st_size != 0
                    or opened_identity != identity
                ):
                    raise FH1FixedRunnerError(f"{name} changed before its empty-file read")
                if os.read(descriptor, 1) != b"":
                    raise FH1FixedRunnerError(f"{name} changed while its empty bytes were read")
                closed = os.fstat(descriptor)
                closed_identity = file_identity(closed)
            finally:
                os.close(descriptor)
            if closed_identity != opened_identity:
                raise FH1FixedRunnerError(f"{name} changed during its empty-file read")
            raws[relative] = b""
        else:
            raws[relative] = replay_common.read_stable_regular_file_v01(
                files[relative],
                name=name,
                maximum_bytes=_MAX_BUNDLE_BYTES,
            )[0]
    _, after = enumerate_tree()
    if after != before:
        raise FH1FixedRunnerError("published bundle changed during closed read")
    return raws


def _verify_published_bundle(
    *,
    output_dir: Path,
    replay_plan_raw: bytes,
    reference_raw: bytes,
    expected_replay_plan_sha256: str,
) -> tuple[dict[str, bytes], str]:
    bundle = _closed_bundle_bytes(output_dir)
    if bundle[replay_common.REPLAY_PLAN_FILE_NAME] != replay_plan_raw:
        raise FH1FixedRunnerError("published replay plan differs from external bytes")
    if bundle[replay_common.REFERENCE_PROJECTION_FILE_NAME] != reference_raw:
        raise FH1FixedRunnerError("published reference projection differs from external bytes")
    scientific_sha256 = sha256_bytes(bundle[replay_common.SCIENTIFIC_MANIFEST_FILE_NAME])
    pre_bundle = {path: bundle[path] for path in replay_common.PRE_BUNDLE_ARTIFACT_RELATIVE_PATHS}
    manifest_raw = bundle[replay_common.BUNDLE_MANIFEST_FILE_NAME]
    replay_common.replay_fh1_bundle_manifest_v01(
        manifest_raw,
        expected_bundle_manifest_sha256=sha256_bytes(manifest_raw),
        artifacts=pre_bundle,
        expected_replay_plan_sha256=expected_replay_plan_sha256,
        expected_scientific_manifest_sha256=scientific_sha256,
    )
    return bundle, sha256_bytes(manifest_raw)


def _worker_run(
    *,
    repo: Path,
    replay_plan_path: Path,
    expected_replay_plan_sha256: str,
    reference_path: Path,
    output_dir: Path,
) -> dict[str, Any]:
    _require_worker_runtime()
    repo = _resolved_directory(repo, name="repository")
    output_dir, expected_pycache = _new_output_path(output_dir, repo=repo)
    pycache_raw = os.environ.get("PYTHONPYCACHEPREFIX")
    if (
        not pycache_raw
        or sys.pycache_prefix is None
        or Path(pycache_raw).resolve(strict=False) != expected_pycache.resolve(strict=False)
        or Path(sys.pycache_prefix).resolve(strict=False) != expected_pycache.resolve(strict=False)
    ):
        raise FH1FixedRunnerError("isolated Python bytecode-cache prefix differs")
    (
        plan_raw,
        plan_signature,
        plan,
        reference_raw,
        reference_signature,
    ) = _load_inputs(
        replay_plan_path=replay_plan_path,
        reference_path=reference_path,
        expected_replay_plan_sha256=expected_replay_plan_sha256,
    )
    _, source_pre, power, server, environment_verifier = _admit_source_and_import_runtime(
        repo=repo, plan=plan
    )
    contract_path = repo / replay_common.ENVIRONMENT_CONTRACT_RELATIVE_PATH
    workload_command = replay_common.build_fh1_workload_command_v01(
        plan=plan,
        replay_plan_sha256=expected_replay_plan_sha256,
    )
    collector = environment_verifier.collector
    evidence = collector.begin_evidence(
        repo=repo,
        contract_path=contract_path,
        profile="STRICT_CPU_REF",
        run_id=plan["run_id"],
        workload_id=plan["workload_id"],
        workload_spec_sha256=expected_replay_plan_sha256,
        scientific_input_manifest_sha256=expected_replay_plan_sha256,
        seed_registry_sha256=expected_replay_plan_sha256,
        checkpoint_input_manifest_sha256=plan["reference_projection"]["sha256"],
        scheduler_job_id=_active_scheduler_job_id(),
    )
    pre_raw = canonical_json_bytes(collector.collect_receipt(evidence, phase="ENV_PRE"))
    workload_start = time.monotonic_ns()
    reference = replay_common.load_manifest_bound_reference_projection_v01(reference_raw, plan=plan)
    key = plan["expected_comparison_key"]
    scenario = server.materialize_fh1_finite_cluster_power_scenario_from_server_projection_v01(
        reference,
        compute_environment_record_raw=pre_raw,
        expected_design_plan_sha256=key["design_plan_sha256"],
        expected_scenario_source_sha256=key["scenario_source_sha256"],
        expected_simulation_code_sha256=key["simulation_code_sha256"],
        expected_monte_carlo_seed=key["monte_carlo_seed"],
        expected_scenario_configuration_sha256=key["scenario_configuration_sha256"],
    )
    result = power.run_fh1_finite_cluster_power_lab_v01(scenario)
    projection = server.build_fh1_finite_cluster_transport_projection_from_factory_result_v01(
        scenario=scenario,
        result=result,
    )
    comparison = server.compare_fh1_finite_cluster_server_semantic_projections_v01(
        reference,
        projection,
    )
    comparison_payload = comparison.comparison
    mismatches = comparison_payload.get("comparability_mismatches")
    leaf_count = comparison_payload.get("recursive_leaf_difference_count")
    if (
        comparison_payload.get("status") != "UNVERIFIED_TRANSPORT_ONLY"
        or type(mismatches) is not list
        or mismatches
        or type(leaf_count) is not int
        or leaf_count != len(comparison.differences)
    ):
        raise FH1FixedRunnerError("semantic comparison is not exactly comparable")
    scientific_artifacts = {
        replay_common.COMPUTE_ENVIRONMENT_FILE_NAME: pre_raw,
        replay_common.REFERENCE_PROJECTION_FILE_NAME: reference_raw,
        replay_common.REPLAY_PLAN_FILE_NAME: plan_raw,
        replay_common.RESULT_FILE_NAME: result.canonical_json_bytes(),
        replay_common.SCENARIO_FILE_NAME: scenario.canonical_json_bytes(),
        replay_common.SEMANTIC_COMPARISON_FILE_NAME: comparison.canonical_json_bytes(),
        replay_common.SEMANTIC_PROJECTION_FILE_NAME: projection.canonical_json_bytes(),
    }
    scientific_manifest = replay_common.build_fh1_scientific_artifact_manifest_v01(
        scientific_artifacts,
        replay_plan_sha256=expected_replay_plan_sha256,
    )
    scientific_manifest_sha256 = sha256_bytes(scientific_manifest)
    scientific_replay_evidence = replay_common.replay_fh1_finite_cluster_scientific_artifacts_v01(
        scientific_artifacts,
        replay_plan_sha256=expected_replay_plan_sha256,
    )
    source_post = _collect_source_post(
        repo=repo,
        plan=plan,
        source_pre=source_pre,
    )
    workload_end = time.monotonic_ns()
    post_raw = canonical_json_bytes(
        collector.collect_receipt(
            evidence,
            phase="ENV_POST",
            checkpoint_output_manifest_sha256=scientific_manifest_sha256,
        )
    )
    workload_raw = canonical_json_bytes(
        collector.build_workload_receipt(
            evidence,
            pre_raw=pre_raw,
            post_raw=post_raw,
            workload_start_monotonic_ns=workload_start,
            workload_end_monotonic_ns=workload_end,
            workload_command_manifest_sha256=sha256_bytes(workload_command),
            scientific_input_manifest_sha256=expected_replay_plan_sha256,
            result_manifest_sha256=scientific_manifest_sha256,
            exit_code=0,
        )
    )
    pair = environment_verifier.verify_run(
        pre_raw=pre_raw,
        workload_raw=workload_raw,
        post_raw=post_raw,
        expected_workload_spec_raw_sha256=expected_replay_plan_sha256,
        expected_scientific_input_manifest_sha256=expected_replay_plan_sha256,
        contract_path=contract_path,
    )
    if (
        pair.get("formal_admission") is not False
        or pair.get("internal_consistency") is not True
        or pair.get("raw_replay_complete") is not True
    ):
        raise FH1FixedRunnerError("v0.3 environment triplet did not replay completely")
    pair_raw = canonical_json_bytes(pair)
    bound_artifacts: dict[str, bytes] = {
        **scientific_artifacts,
        replay_common.ENVIRONMENT_PAIR_FILE_NAME: pair_raw,
        replay_common.ENVIRONMENT_POST_FILE_NAME: post_raw,
        replay_common.ENVIRONMENT_WORKLOAD_FILE_NAME: workload_raw,
        replay_common.SCIENTIFIC_MANIFEST_FILE_NAME: scientific_manifest,
        replay_common.WORKLOAD_COMMAND_FILE_NAME: workload_command,
        **replay_common.source_material_to_artifacts_v01(source_pre, phase="source_pre"),
        **replay_common.source_material_to_artifacts_v01(source_post, phase="source_post"),
    }
    if set(bound_artifacts) != set(replay_common.RUNNER_RECEIPT_BOUND_RELATIVE_PATHS):
        raise FH1FixedRunnerError("runner receipt artifact inventory differs")
    runner_receipt = replay_common.build_fh1_runner_receipt_from_scientific_replay_v01(
        bound_artifacts,
        replay_plan_sha256=expected_replay_plan_sha256,
        scientific_manifest_sha256=scientific_manifest_sha256,
        scientific_replay_evidence=scientific_replay_evidence,
    )
    pre_bundle = {
        **bound_artifacts,
        replay_common.RUNNER_RECEIPT_FILE_NAME: runner_receipt,
    }
    bundle_manifest = replay_common.build_fh1_bundle_manifest_v01(
        pre_bundle,
        replay_plan_sha256=expected_replay_plan_sha256,
        scientific_manifest_sha256=scientific_manifest_sha256,
    )
    numerical = result.numerical_adequacy.get("simulation_numerically_adequate")
    if type(numerical) is not bool:
        raise FH1FixedRunnerError("result numerical adequacy is not an exact boolean")
    bundle_manifest_sha256 = sha256_bytes(bundle_manifest)
    worker_result = {
        "bundle_manifest_sha256": bundle_manifest_sha256,
        "formal_admission": False,
        "numerical_adequacy": numerical,
    }
    replay_common.write_fh1_bundle_payload_exclusive_v01(
        output_dir,
        artifacts=pre_bundle,
        bundle_manifest_raw=bundle_manifest,
    )
    output_identity = _directory_identity(output_dir)
    staged = _closed_bundle_bytes(
        output_dir,
        required_relative_paths=replay_common.PRE_BUNDLE_ARTIFACT_RELATIVE_PATHS,
    )
    if staged != pre_bundle:
        raise FH1FixedRunnerError("staged bundle payload bytes differ from generated evidence")
    replay_common.replay_fh1_bundle_manifest_v01(
        bundle_manifest,
        expected_bundle_manifest_sha256=bundle_manifest_sha256,
        artifacts=staged,
        expected_replay_plan_sha256=expected_replay_plan_sha256,
        expected_scientific_manifest_sha256=scientific_manifest_sha256,
    )
    final_source_post = _collect_source_post(
        repo=repo,
        plan=plan,
        source_pre=source_pre,
    )
    if final_source_post != source_post:
        raise FH1FixedRunnerError("final live source differs from the bound source evidence")
    replay_common.require_stable_regular_file_v01(
        replay_plan_path,
        name="external replay plan",
        expected_raw=plan_raw,
        expected_signature=plan_signature,
    )
    replay_common.require_stable_regular_file_v01(
        reference_path,
        name="external reference projection",
        expected_raw=reference_raw,
        expected_signature=reference_signature,
    )
    if expected_pycache.exists() or expected_pycache.is_symlink():
        raise FH1FixedRunnerError("isolated Python bytecode-cache path was materialized")
    _publish_completion_marker(
        output_dir,
        expected_identity=output_identity,
        bundle_manifest_raw=bundle_manifest,
    )
    return worker_result


def _directory_identity(path: Path) -> tuple[int, int]:
    metadata = path.stat(follow_symlinks=False)
    if not stat.S_ISDIR(metadata.st_mode) or path.is_symlink():
        raise FH1FixedRunnerError("published output is not a real directory")
    return metadata.st_dev, metadata.st_ino


def _publish_completion_marker(
    output_dir: Path,
    *,
    expected_identity: tuple[int, int],
    bundle_manifest_raw: bytes,
) -> None:
    """Publish and fsync the marker through the already-verified directory identity."""

    if type(bundle_manifest_raw) is not bytes or not bundle_manifest_raw:
        raise TypeError("bundle_manifest_raw must be non-empty exact bytes")
    root_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        root_descriptor = os.open(output_dir, root_flags)
    except OSError as exc:
        raise FH1FixedRunnerError("verified output directory cannot be reopened") from exc
    marker_created = False
    try:
        root_metadata = os.fstat(root_descriptor)
        current_metadata = os.stat(output_dir, follow_symlinks=False)
        if (
            not stat.S_ISDIR(root_metadata.st_mode)
            or not stat.S_ISDIR(current_metadata.st_mode)
            or output_dir.is_symlink()
            or (root_metadata.st_dev, root_metadata.st_ino) != expected_identity
            or (current_metadata.st_dev, current_metadata.st_ino) != expected_identity
        ):
            raise FH1FixedRunnerError("verified output directory identity changed")
        marker_flags = (
            os.O_WRONLY
            | os.O_CREAT
            | os.O_EXCL
            | getattr(os, "O_BINARY", 0)
            | getattr(os, "O_NOFOLLOW", 0)
        )
        marker_descriptor = os.open(
            replay_common.BUNDLE_MANIFEST_FILE_NAME,
            marker_flags,
            0o600,
            dir_fd=root_descriptor,
        )
        marker_created = True
        try:
            view = memoryview(bundle_manifest_raw)
            while view:
                written = os.write(marker_descriptor, view)
                if written <= 0:
                    raise OSError("completion marker write made no progress")
                view = view[written:]
            os.fsync(marker_descriptor)
        finally:
            os.close(marker_descriptor)
        os.fsync(root_descriptor)
    except BaseException as exc:
        if marker_created:
            try:
                os.unlink(replay_common.BUNDLE_MANIFEST_FILE_NAME, dir_fd=root_descriptor)
                os.fsync(root_descriptor)
            except OSError:
                pass
        if isinstance(exc, FH1FixedRunnerError):
            raise
        raise FH1FixedRunnerError("completion marker publication failed") from exc
    finally:
        try:
            os.close(root_descriptor)
        except OSError:
            pass


def run_fh1_finite_cluster_power_v01(
    *,
    repo: Path,
    replay_plan_path: Path,
    expected_replay_plan_sha256: str,
    reference_path: Path,
    output_dir: Path,
) -> dict[str, str]:
    """Launch the fixed worker and return the verified bundle-manifest anchor."""

    if not all(
        isinstance(path, Path) for path in (repo, replay_plan_path, reference_path, output_dir)
    ):
        raise TypeError("repo and all input/output paths must be pathlib.Path")
    require_sha256(expected_replay_plan_sha256, name="expected replay-plan SHA-256")
    repo = _resolved_directory(repo, name="repository")
    output_dir, pycache = _new_output_path(output_dir, repo=repo)
    replay_plan_path = replay_plan_path.absolute()
    reference_path = reference_path.absolute()
    (
        plan_raw,
        plan_signature,
        _,
        reference_raw,
        reference_signature,
    ) = _load_inputs(
        replay_plan_path=replay_plan_path,
        reference_path=reference_path,
        expected_replay_plan_sha256=expected_replay_plan_sha256,
    )
    child_environment = _child_environment()
    child_environment["PYTHONPYCACHEPREFIX"] = os.fspath(pycache.resolve(strict=False))
    command = [
        os.fspath(Path(sys.executable).resolve(strict=True)),
        "-B",
        os.fspath(Path(__file__).resolve(strict=True)),
        "--repo",
        os.fspath(repo),
        "--replay-plan",
        os.fspath(replay_plan_path),
        "--expected-replay-plan-sha256",
        expected_replay_plan_sha256,
        "--reference-projection",
        os.fspath(reference_path),
        "--output-dir",
        os.fspath(output_dir),
    ]
    completed: subprocess.CompletedProcess[bytes] | None = None
    process_error: BaseException | None = None
    try:
        completed = subprocess.run(
            command,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            cwd=output_dir.parent,
            env=child_environment,
            shell=False,
            check=False,
            timeout=_CHILD_TIMEOUT_SECONDS,
        )
    except BaseException as exc:
        process_error = exc
    replay_common.require_stable_regular_file_v01(
        replay_plan_path,
        name="external replay plan",
        expected_raw=plan_raw,
        expected_signature=plan_signature,
    )
    replay_common.require_stable_regular_file_v01(
        reference_path,
        name="external reference projection",
        expected_raw=reference_raw,
        expected_signature=reference_signature,
    )
    if process_error is not None:
        error_type, digest = _child_error_identity(type(process_error).__name__.encode("ascii"))
        raise FH1FixedRunnerError(f"fixed runner worker failed: {error_type}:{digest}") from None
    if completed is None:  # pragma: no cover - defensive narrowing
        raise FH1FixedRunnerError("fixed runner worker did not return")
    if completed.returncode != 0 or completed.stdout or completed.stderr:
        error_type, digest = _child_error_identity(completed.stderr)
        raise FH1FixedRunnerError(f"fixed runner worker failed: {error_type}:{digest}")
    if pycache.exists() or pycache.is_symlink():
        raise FH1FixedRunnerError("isolated Python bytecode-cache path was materialized")
    _, bundle_manifest_sha256 = _verify_published_bundle(
        output_dir=output_dir,
        replay_plan_raw=plan_raw,
        reference_raw=reference_raw,
        expected_replay_plan_sha256=expected_replay_plan_sha256,
    )
    return {
        "bundle_manifest_sha256": bundle_manifest_sha256,
        "schema_version": _SUCCESS_SCHEMA_VERSION,
    }


class _SanitizedArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        del message
        raise FH1FixedRunnerError("command-line arguments are invalid")


def _parser() -> argparse.ArgumentParser:
    parser = _SanitizedArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--replay-plan", type=Path, required=True)
    parser.add_argument("--expected-replay-plan-sha256", required=True)
    parser.add_argument("--reference-projection", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the fixed parent launcher or its private isolated worker."""

    try:
        arguments = _parser().parse_args(argv)
        if os.environ.get(_INTERNAL_WORKER_ENVIRONMENT) == "1":
            _worker_run(
                repo=arguments.repo,
                replay_plan_path=arguments.replay_plan,
                expected_replay_plan_sha256=arguments.expected_replay_plan_sha256,
                reference_path=arguments.reference_projection,
                output_dir=arguments.output_dir,
            )
        else:
            success = run_fh1_finite_cluster_power_v01(
                repo=arguments.repo,
                replay_plan_path=arguments.replay_plan,
                expected_replay_plan_sha256=arguments.expected_replay_plan_sha256,
                reference_path=arguments.reference_projection,
                output_dir=arguments.output_dir,
            )
            sys.stdout.buffer.write(canonical_json_bytes(success))
            sys.stdout.buffer.flush()
    except SystemExit as exc:
        return int(exc.code or 0)
    except BaseException as exc:
        _print_sanitized_error(exc)
        return 2
    return 0


__all__ = [
    "FH1FixedRunnerError",
    "main",
    "run_fh1_finite_cluster_power_v01",
]


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

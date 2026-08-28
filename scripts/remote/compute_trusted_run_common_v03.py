"""Shared strict primitives for trusted local workload replay v0.3.

The v0.3 evidence chain is designed for reproducible urban-road traffic
simulation and PINN workloads.  Its hashes and process observations detect
accidental replacement and self-certification mistakes.  They are not a
signature and do not claim protection from a deliberately dishonest workload,
administrator, or root process.
"""

from __future__ import annotations

import hashlib
import os
import re
import stat
import subprocess
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO

if __package__:
    from scripts.remote.compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        load_json_bytes,
        require_exact_keys,
        require_identifier,
        require_sha256,
        sha256_bytes,
        write_exclusive,
    )
else:  # pragma: no cover - direct-path CLI imports
    from compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        load_json_bytes,
        require_exact_keys,
        require_identifier,
        require_sha256,
        sha256_bytes,
        write_exclusive,
    )


CONTRACT_ID = "urban-traffic-compute-trusted-launcher-v0.3"
CONTRACT_SCHEMA = "COMPUTE_TRUSTED_LAUNCHER_CONTRACT-v0.3"
SPEC_SCHEMA = "COMPUTE_TRUSTED_WORKLOAD_SPEC-v0.3"
CHALLENGE_SCHEMA = "EXTERNAL_OPERATOR_CHALLENGE-v0.3"
REQUEST_SCHEMA = "COMPUTE_TRUSTED_LAUNCH_REQUEST-v0.3"
EVENT_SCHEMA = "COMPUTE_TRUSTED_EVENT-v0.3"
RESULT_MANIFEST_SCHEMA = "COMPUTE_RESULT_ARTIFACT_MANIFEST-v0.3"
OUTCOME_SCHEMA = "COMPUTE_TRUSTED_LAUNCH_OUTCOME-v0.3"
REPORT_SCHEMA = "COMPUTE_TRUSTED_REPLAY_REPORT-v0.3"

DEFAULT_CONTRACT = Path("configs/environments/compute_trusted_launcher_contract_v0.3.json")
DEFAULT_ENV_CONTRACT = Path("configs/environments/compute_runtime_contract_v0.2.json")

GIT_COMMIT_RE = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")
NONCE_RE = re.compile(r"[0-9a-f]{64}\Z")
UTC_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z\Z")
ENV_KEY_RE = re.compile(r"[A-Z][A-Z0-9_]{0,63}\Z")


def _dict(value: object, *, name: str) -> dict[str, Any]:
    if type(value) is not dict:
        raise ComputeAuditError(f"{name} must be an exact object")
    return value


def _string(value: object, *, name: str, allow_empty: bool = False) -> str:
    if type(value) is not str or (not allow_empty and not value):
        raise ComputeAuditError(f"{name} must be a string")
    if "\x00" in value:
        raise ComputeAuditError(f"{name} contains a NUL byte")
    return value


def safe_relative_path(value: object, *, name: str) -> str:
    text = _string(value, name=name)
    if "\\" in text:
        raise ComputeAuditError(f"{name} must use forward slashes")
    path = PurePosixPath(text)
    if (
        path.is_absolute()
        or text in {".", ".."}
        or any(part in {"", ".", ".."} for part in path.parts)
    ):
        raise ComputeAuditError(f"{name} must be a normalized repository-relative path")
    return path.as_posix()


def _string_list(value: object, *, name: str, allow_empty: bool = True) -> list[str]:
    if type(value) is not list or (not allow_empty and not value):
        raise ComputeAuditError(f"{name} must be a list")
    result = [_string(item, name=f"{name} item", allow_empty=True) for item in value]
    if any(len(item.encode("utf-8")) > 8192 for item in result):
        raise ComputeAuditError(f"{name} contains an overlong item")
    return result


def validate_contract(contract: dict[str, Any]) -> None:
    require_exact_keys(
        contract,
        {
            "contract_id",
            "environment_evidence",
            "event_chain",
            "external_operator_challenge",
            "formal_scope",
            "implementation_closure",
            "numeric_prelaunch_environment",
            "process_binding",
            "result_artifacts",
            "schema_version",
            "scientific_input_binding",
            "source_policy",
            "workload_spec_schema_version",
        },
        name="v0.3 contract",
    )
    if contract["contract_id"] != CONTRACT_ID or contract["schema_version"] != CONTRACT_SCHEMA:
        raise ComputeAuditError("unexpected v0.3 contract identity")
    if contract["workload_spec_schema_version"] != SPEC_SCHEMA:
        raise ComputeAuditError("unexpected workload specification schema")
    formal = _dict(contract["formal_scope"], name="formal scope")
    if (
        formal.get("accepted_operating_system") != "Linux"
        or formal.get("accepted_workload_kinds") != ["PYTHON_RUNPY_MAIN"]
        or formal.get("linux_procfs_required") is not True
        or formal.get("shell_execution_forbidden") is not True
        or formal.get("deliberate_forgery_resistance_claimed") is not False
        or formal.get("root_adversary_resistance_claimed") is not False
        or formal.get("unsupported_semantics_fail_closed") is not True
    ):
        raise ComputeAuditError("v0.3 formal-scope semantics were weakened")
    event = _dict(contract["event_chain"], name="event chain")
    if event.get("hash_algorithm") != "SHA-256" or event.get("strict_monotonic_ns") is not True:
        raise ComputeAuditError("v0.3 event-chain semantics were weakened")
    expected_events = [
        "SUPERVISOR_HELLO",
        "GO_ACCEPTED",
        "ENV_PRE",
        "WORKLOAD_START",
        "RESULT_CAPTURED",
        "ENV_POST",
        "SUPERVISOR_FINISH",
    ]
    if event.get("strict_sequence") != expected_events:
        raise ComputeAuditError("unexpected v0.3 event sequence")
    source = _dict(contract["source_policy"], name="source policy")
    required_true = {
        "clean_git_worktree_required",
        "exact_preregistered_commit_required",
        "git_status_raw_bytes_required",
        "git_tree_raw_bytes_required",
        "implementation_and_entrypoint_must_be_tracked_blobs",
        "pre_post_source_snapshot_equality_required",
    }
    if any(source.get(key) is not True for key in required_true):
        raise ComputeAuditError("v0.3 source policy was weakened")
    results = _dict(contract["result_artifacts"], name="result artifact policy")
    if any(
        results.get(key) is not True
        for key in {
            "complete_recursive_manifest_required",
            "forbid_symlinks_and_special_files",
            "original_byte_copy_required",
            "post_stat_must_equal_pre_stat",
            "undeclared_outputs_forbidden_when_requested",
        }
    ):
        raise ComputeAuditError("v0.3 result replay policy was weakened")
    process = _dict(contract["process_binding"], name="process binding")
    if process.get("descendant_process_os_closure") != "UNIMPLEMENTED_FAIL_CLOSED":
        raise ComputeAuditError("descendant-process closure must remain fail-closed")
    scientific_inputs = _dict(contract["scientific_input_binding"], name="scientific input binding")
    if not scientific_inputs or any(
        value != "UNIMPLEMENTED_FAIL_CLOSED" for value in scientific_inputs.values()
    ):
        raise ComputeAuditError("scientific input-consumption binding must remain fail-closed")
    implementation = _dict(contract["implementation_closure"], name="implementation closure")
    paths = implementation.get("required_relative_paths")
    if type(paths) is not list or len(paths) < 8 or len(paths) != len(set(paths)):
        raise ComputeAuditError("implementation closure is incomplete or duplicated")
    for index, path in enumerate(paths):
        safe_relative_path(path, name=f"implementation path {index}")
    env_evidence = _dict(contract["environment_evidence"], name="environment evidence")
    require_sha256(env_evidence.get("contract_sha256"), name="v0.2 contract SHA-256")
    if env_evidence.get("raw_pre_post_replay_required") is not True:
        raise ComputeAuditError("raw v0.2 receipt replay must remain required")
    challenge = _dict(contract["external_operator_challenge"], name="challenge policy")
    if (
        challenge.get("minimum_nonce_bits") != 256
        or challenge.get("raw_bytes_required") is not True
        or challenge.get("authentication_claim") != "NONE"
    ):
        raise ComputeAuditError("external challenge semantics were weakened")


def load_contract(path: Path) -> tuple[dict[str, Any], bytes]:
    raw = path.read_bytes()
    contract = load_json_bytes(raw, name="v0.3 contract", require_canonical=False)
    validate_contract(contract)
    return contract, raw


def validate_spec(spec: dict[str, Any], contract: Mapping[str, Any]) -> None:
    require_exact_keys(
        spec,
        {
            "environment",
            "host_alias",
            "profile",
            "results",
            "run_id",
            "scheduler_job_id",
            "schema_version",
            "source_commit",
            "workload",
            "workload_id",
        },
        name="workload specification",
    )
    if spec["schema_version"] != SPEC_SCHEMA:
        raise ComputeAuditError("unexpected workload specification version")
    require_identifier(spec["run_id"], name="run id")
    require_identifier(spec["workload_id"], name="workload id")
    require_identifier(spec["host_alias"], name="host alias")
    if spec["profile"] not in {"STRICT_CPU_REF", "STRICT_GPU_REF"}:
        raise ComputeAuditError("unsupported environment profile")
    scheduler = spec["scheduler_job_id"]
    if scheduler is not None:
        require_identifier(scheduler, name="scheduler job id")
    commit = _string(spec["source_commit"], name="source commit")
    if GIT_COMMIT_RE.fullmatch(commit) is None:
        raise ComputeAuditError("source commit must be a full lowercase Git object id")
    workload = require_exact_keys(
        spec["workload"],
        {"argv", "cwd_relative_path", "entrypoint_relative_path", "kind", "timeout_seconds"},
        name="workload",
    )
    if workload["kind"] not in contract["formal_scope"]["accepted_workload_kinds"]:
        raise ComputeAuditError("unsupported workload kind")
    entrypoint = safe_relative_path(
        workload["entrypoint_relative_path"], name="entrypoint relative path"
    )
    if not entrypoint.endswith(".py"):
        raise ComputeAuditError("PYTHON_RUNPY_MAIN entrypoint must be a Python source file")
    if workload["cwd_relative_path"] != ".":
        safe_relative_path(workload["cwd_relative_path"], name="working directory")
    _string_list(workload["argv"], name="workload argv")
    timeout = workload["timeout_seconds"]
    if type(timeout) is not int or not 1 <= timeout <= 604800:
        raise ComputeAuditError("workload timeout must be an integer in [1, 604800]")
    env = _dict(spec["environment"], name="environment")
    policy = contract["numeric_prelaunch_environment"]
    allowed = set(policy["allowed_keys"])
    required = set(policy["required_keys"])
    if set(env) - allowed or not required.issubset(env):
        raise ComputeAuditError("prelaunch environment keys violate the v0.3 allowlist")
    for key, value in env.items():
        if ENV_KEY_RE.fullmatch(key) is None:
            raise ComputeAuditError("invalid environment key")
        _string(value, name=f"environment {key}", allow_empty=True)
    for key in policy["fixed_one_keys"]:
        if env.get(key) != "1":
            raise ComputeAuditError(f"environment {key} must equal 1")
    for key in ("MKL_DYNAMIC", "OMP_DYNAMIC"):
        value = env.get(key)
        if type(value) is not str or value.upper() not in policy["dynamic_disabled_values"]:
            raise ComputeAuditError(f"environment {key} must explicitly disable dynamic threading")
    seed = env.get("PYTHONHASHSEED")
    if type(seed) is not str or re.fullmatch(r"(?:0|[1-9][0-9]{0,9})", seed) is None:
        raise ComputeAuditError("PYTHONHASHSEED must be an unsigned decimal integer")
    if int(seed) > 4294967295:
        raise ComputeAuditError("PYTHONHASHSEED exceeds the CPython range")
    if env.get("CUBLAS_WORKSPACE_CONFIG") not in {":16:8", ":4096:8"}:
        raise ComputeAuditError("unaccepted CUBLAS_WORKSPACE_CONFIG")
    if env.get("LANG") != "C.UTF-8" or env.get("LC_ALL") != "C.UTF-8":
        raise ComputeAuditError("LANG and LC_ALL must both equal C.UTF-8")
    if env.get("TZ") != "UTC":
        raise ComputeAuditError("TZ must equal UTC")
    cuda_visible = env.get("CUDA_VISIBLE_DEVICES")
    if spec["profile"] == "STRICT_CPU_REF" and cuda_visible != "":
        raise ComputeAuditError("CPU profile requires an explicitly empty CUDA_VISIBLE_DEVICES")
    if spec["profile"] == "STRICT_GPU_REF" and (
        type(cuda_visible) is not str or re.fullmatch(r"[A-Za-z0-9_.:-]+", cuda_visible) is None
    ):
        raise ComputeAuditError("GPU profile requires one explicit visible-device token")
    results = require_exact_keys(
        spec["results"],
        {"forbid_undeclared_outputs", "required_relative_paths"},
        name="results",
    )
    if type(results["forbid_undeclared_outputs"]) is not bool:
        raise ComputeAuditError("forbid_undeclared_outputs must be boolean")
    required_paths = results["required_relative_paths"]
    if type(required_paths) is not list or not required_paths:
        raise ComputeAuditError("at least one result artifact must be preregistered")
    normalized = [
        safe_relative_path(path, name=f"result path {index}")
        for index, path in enumerate(required_paths)
    ]
    if len(normalized) != len(set(normalized)):
        raise ComputeAuditError("result artifact paths must be unique")


def load_spec(raw: bytes, contract: Mapping[str, Any]) -> dict[str, Any]:
    spec = load_json_bytes(raw, name="workload specification", require_canonical=True)
    validate_spec(spec, contract)
    return spec


def validate_challenge(
    challenge: dict[str, Any], *, spec: Mapping[str, Any], spec_raw: bytes
) -> None:
    require_exact_keys(
        challenge,
        {
            "challenge_id",
            "issued_at_utc",
            "nonce_hex",
            "schema_version",
            "source_commit",
            "workload_spec_sha256",
        },
        name="external operator challenge",
    )
    if challenge["schema_version"] != CHALLENGE_SCHEMA:
        raise ComputeAuditError("unexpected external challenge schema")
    require_identifier(challenge["challenge_id"], name="challenge id")
    if (
        type(challenge["nonce_hex"]) is not str
        or NONCE_RE.fullmatch(challenge["nonce_hex"]) is None
    ):
        raise ComputeAuditError("operator challenge nonce must contain 256 lowercase bits")
    if (
        type(challenge["issued_at_utc"]) is not str
        or UTC_RE.fullmatch(challenge["issued_at_utc"]) is None
    ):
        raise ComputeAuditError("challenge issuance time must use second-precision UTC")
    if challenge["source_commit"] != spec["source_commit"]:
        raise ComputeAuditError("challenge source commit differs from workload specification")
    if challenge["workload_spec_sha256"] != sha256_bytes(spec_raw):
        raise ComputeAuditError("challenge does not bind the exact workload specification bytes")


def load_challenge(raw: bytes, *, spec: Mapping[str, Any], spec_raw: bytes) -> dict[str, Any]:
    challenge = load_json_bytes(raw, name="external operator challenge", require_canonical=True)
    validate_challenge(challenge, spec=spec, spec_raw=spec_raw)
    return challenge


def path_is_within(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
    except ValueError:
        return False
    return True


def run_git(repo: Path, arguments: Sequence[str]) -> bytes:
    completed = subprocess.run(
        ["git", "-C", os.fspath(repo), *arguments],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=False,
        shell=False,
    )
    if completed.returncode != 0 or completed.stderr:
        raise ComputeAuditError("Git source observation failed")
    return completed.stdout


def collect_source_material(repo: Path, commit: str) -> tuple[dict[str, Any], dict[str, bytes]]:
    raws = {
        "commit.raw": run_git(repo, ["rev-parse", "--verify", "HEAD^{commit}"]),
        "object_format.raw": run_git(repo, ["rev-parse", "--show-object-format"]),
        "status.raw": run_git(repo, ["status", "--porcelain=v1", "-z", "--untracked-files=all"]),
        "tree.raw": run_git(repo, ["ls-tree", "-r", "--full-tree", "-z", commit]),
        "top_level.raw": run_git(repo, ["rev-parse", "--show-toplevel"]),
    }
    identity = replay_source_material(raws, expected_commit=commit)
    if Path(identity["top_level"]).resolve() != repo.resolve():
        raise ComputeAuditError("repository path is not the observed Git top level")
    return identity, raws


def replay_source_material(raws: Mapping[str, bytes], *, expected_commit: str) -> dict[str, Any]:
    if set(raws) != {"commit.raw", "object_format.raw", "status.raw", "tree.raw", "top_level.raw"}:
        raise ComputeAuditError("source material file set is incomplete")
    try:
        commit = raws["commit.raw"].decode("ascii").removesuffix("\n")
        object_format = raws["object_format.raw"].decode("ascii").removesuffix("\n")
        top_level = raws["top_level.raw"].decode("utf-8").removesuffix("\n")
    except UnicodeDecodeError as exc:
        raise ComputeAuditError("source identity material has invalid text encoding") from exc
    if commit != expected_commit or GIT_COMMIT_RE.fullmatch(commit) is None:
        raise ComputeAuditError("observed Git commit differs from the preregistered commit")
    if object_format not in {"sha1", "sha256"}:
        raise ComputeAuditError("unsupported Git object format")
    if raws["status.raw"] != b"":
        raise ComputeAuditError("formal source worktree was not clean")
    parse_git_tree(raws["tree.raw"], object_format=object_format)
    return {
        "clean": True,
        "commit": commit,
        "object_format": object_format,
        "status_sha256": sha256_bytes(raws["status.raw"]),
        "top_level": top_level,
        "top_level_sha256": sha256_bytes(raws["top_level.raw"]),
        "tree_sha256": sha256_bytes(raws["tree.raw"]),
    }


def parse_git_tree(raw: bytes, *, object_format: str) -> dict[str, dict[str, str]]:
    hex_length = 40 if object_format == "sha1" else 64
    records: dict[str, dict[str, str]] = {}
    for item in raw.split(b"\0"):
        if not item:
            continue
        try:
            header, path_raw = item.split(b"\t", 1)
            mode, kind, object_id = header.decode("ascii").split(" ")
            path = path_raw.decode("utf-8")
        except (UnicodeDecodeError, ValueError) as exc:
            raise ComputeAuditError("malformed raw Git tree record") from exc
        safe_relative_path(path, name="Git tree path")
        if kind not in {"blob", "commit"} or not re.fullmatch(
            rf"[0-9a-f]{{{hex_length}}}", object_id
        ):
            raise ComputeAuditError("malformed Git tree object identity")
        if path in records:
            raise ComputeAuditError("duplicate Git tree path")
        records[path] = {"mode": mode, "object_id": object_id, "type": kind}
    if not records:
        raise ComputeAuditError("raw Git tree is empty")
    return records


def git_blob_id(raw: bytes, *, object_format: str) -> str:
    header = f"blob {len(raw)}\0".encode("ascii")
    digest = hashlib.new(object_format)
    digest.update(header)
    digest.update(raw)
    return digest.hexdigest()


def write_source_material(directory: Path, raws: Mapping[str, bytes]) -> None:
    for name, raw in raws.items():
        write_exclusive(directory / name, raw)


def read_source_material(directory: Path) -> dict[str, bytes]:
    return {
        name: (directory / name).read_bytes()
        for name in ("commit.raw", "object_format.raw", "status.raw", "tree.raw", "top_level.raw")
    }


def capture_implementation_closure(
    *,
    repo: Path,
    run_dir: Path,
    contract: Mapping[str, Any],
    entrypoint: str,
    source_raws: Mapping[str, bytes],
) -> dict[str, Any]:
    object_format = source_raws["object_format.raw"].decode("ascii").strip()
    tree = parse_git_tree(source_raws["tree.raw"], object_format=object_format)
    paths = list(contract["implementation_closure"]["required_relative_paths"])
    if entrypoint not in paths:
        paths.append(entrypoint)
    entries: list[dict[str, Any]] = []
    for relative in paths:
        record = tree.get(relative)
        if record is None or record["type"] != "blob":
            raise ComputeAuditError(f"required source path is not a tracked Git blob: {relative}")
        source = repo.joinpath(*PurePosixPath(relative).parts)
        raw = source.read_bytes()
        object_id = git_blob_id(raw, object_format=object_format)
        if object_id != record["object_id"]:
            raise ComputeAuditError(f"worktree bytes differ from the Git blob: {relative}")
        destination = run_dir / "implementation_raw" / Path(*PurePosixPath(relative).parts)
        write_exclusive(destination, raw)
        entries.append(
            {
                "byte_length": len(raw),
                "git_object_id": object_id,
                "relative_path": relative,
                "sha256": sha256_bytes(raw),
            }
        )
    manifest = {
        "entries": entries,
        "object_format": object_format,
        "schema_version": "COMPUTE_IMPLEMENTATION_CLOSURE-v0.3",
    }
    write_exclusive(run_dir / "implementation_manifest.json", canonical_json_bytes(manifest))
    return manifest


def replay_implementation_closure(
    *,
    run_dir: Path,
    manifest_raw: bytes,
    contract: Mapping[str, Any],
    entrypoint: str,
    tree_raw: bytes,
) -> dict[str, Any]:
    manifest = load_json_bytes(manifest_raw, name="implementation manifest", require_canonical=True)
    require_exact_keys(
        manifest, {"entries", "object_format", "schema_version"}, name="implementation manifest"
    )
    if manifest["schema_version"] != "COMPUTE_IMPLEMENTATION_CLOSURE-v0.3":
        raise ComputeAuditError("unexpected implementation manifest schema")
    object_format = manifest["object_format"]
    tree = parse_git_tree(tree_raw, object_format=object_format)
    expected = list(contract["implementation_closure"]["required_relative_paths"])
    if entrypoint not in expected:
        expected.append(entrypoint)
    entries = manifest["entries"]
    if type(entries) is not list or [entry.get("relative_path") for entry in entries] != expected:
        raise ComputeAuditError("implementation manifest path order or closure differs")
    for index, entry in enumerate(entries):
        require_exact_keys(
            entry,
            {"byte_length", "git_object_id", "relative_path", "sha256"},
            name=f"implementation entry {index}",
        )
        relative = safe_relative_path(entry["relative_path"], name="implementation path")
        raw = (run_dir / "implementation_raw" / Path(*PurePosixPath(relative).parts)).read_bytes()
        if entry["byte_length"] != len(raw) or entry["sha256"] != sha256_bytes(raw):
            raise ComputeAuditError("implementation raw bytes differ from their manifest")
        object_id = git_blob_id(raw, object_format=object_format)
        if (
            entry["git_object_id"] != object_id
            or tree.get(relative, {}).get("object_id") != object_id
        ):
            raise ComputeAuditError("implementation raw bytes differ from the raw Git tree")
    return manifest


def _proc_stat_fields(raw: bytes) -> tuple[int, int, int]:
    try:
        text = raw.decode("ascii")
        close = text.rfind(")")
        pid = int(text[: text.index(" ")])
        fields = text[close + 2 :].split()
        ppid = int(fields[1])
        start_ticks = int(fields[19])
    except (UnicodeDecodeError, ValueError, IndexError) as exc:
        raise ComputeAuditError("malformed Linux proc stat record") from exc
    return pid, ppid, start_ticks


def collect_linux_process_observation(pid: int) -> tuple[dict[str, Any], dict[str, bytes]]:
    proc = Path("/proc") / str(pid)
    raws = {
        "boot_id.raw": Path("/proc/sys/kernel/random/boot_id").read_bytes(),
        "cmdline.raw": (proc / "cmdline").read_bytes(),
        "environ.raw": (proc / "environ").read_bytes(),
        "stat.raw": (proc / "stat").read_bytes(),
    }
    executable_path = (proc / "exe").resolve(strict=True)
    executable_raw = executable_path.read_bytes()
    raws["executable.raw"] = executable_raw
    raws["pid_namespace.raw"] = os.readlink(proc / "ns" / "pid").encode("ascii") + b"\n"
    return replay_linux_process_observation(raws, expected_pid=pid), raws


def replay_linux_process_observation(
    raws: Mapping[str, bytes], *, expected_pid: int
) -> dict[str, Any]:
    expected = {
        "boot_id.raw",
        "cmdline.raw",
        "environ.raw",
        "executable.raw",
        "pid_namespace.raw",
        "stat.raw",
    }
    if set(raws) != expected:
        raise ComputeAuditError("Linux process raw material set is incomplete")
    pid, ppid, start_ticks = _proc_stat_fields(raws["stat.raw"])
    if pid != expected_pid:
        raise ComputeAuditError("Linux proc PID differs from the expected child")
    return {
        "boot_id_sha256": sha256_bytes(raws["boot_id.raw"]),
        "cmdline_sha256": sha256_bytes(raws["cmdline.raw"]),
        "environ_sha256": sha256_bytes(raws["environ.raw"]),
        "executable_sha256": sha256_bytes(raws["executable.raw"]),
        "formal_linux_procfs": True,
        "pid": pid,
        "pid_namespace": raws["pid_namespace.raw"].decode("ascii").strip(),
        "ppid": ppid,
        "start_ticks": start_ticks,
    }


def write_process_material(directory: Path, raws: Mapping[str, bytes]) -> None:
    for name, raw in raws.items():
        write_exclusive(directory / name, raw)


def read_process_material(directory: Path) -> dict[str, bytes]:
    names = (
        "boot_id.raw",
        "cmdline.raw",
        "environ.raw",
        "executable.raw",
        "pid_namespace.raw",
        "stat.raw",
    )
    return {name: (directory / name).read_bytes() for name in names}


def parse_nul_environment(raw: bytes) -> dict[str, str]:
    result: dict[str, str] = {}
    for item in raw.split(b"\0"):
        if not item:
            continue
        try:
            key_raw, value_raw = item.split(b"=", 1)
            key = key_raw.decode("utf-8")
            value = value_raw.decode("utf-8")
        except (UnicodeDecodeError, ValueError) as exc:
            raise ComputeAuditError("malformed raw process environment") from exc
        if key in result:
            raise ComputeAuditError("duplicate process environment key")
        result[key] = value
    return result


def parse_nul_argv(raw: bytes) -> list[str]:
    try:
        values = [item.decode("utf-8") for item in raw.split(b"\0") if item]
    except UnicodeDecodeError as exc:
        raise ComputeAuditError("malformed raw process command line") from exc
    if not values:
        raise ComputeAuditError("raw process command line is empty")
    return values


@dataclass
class EventChainWriter:
    handle: BinaryIO
    previous_sha256: str
    sequence: int = 0
    last_monotonic_ns: int = -1

    def emit(self, event_type: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        now = time.monotonic_ns()
        while now <= self.last_monotonic_ns:
            now = time.monotonic_ns()
        record = {
            "event_type": event_type,
            "monotonic_ns": now,
            "payload": dict(payload),
            "previous_event_sha256": self.previous_sha256,
            "schema_version": EVENT_SCHEMA,
            "sequence": self.sequence,
        }
        envelope = {"record": record, "record_sha256": sha256_bytes(canonical_json_bytes(record))}
        raw = canonical_json_bytes(envelope)
        self.handle.write(raw)
        self.handle.flush()
        os.fsync(self.handle.fileno())
        self.previous_sha256 = sha256_bytes(raw)
        self.sequence += 1
        self.last_monotonic_ns = now
        return envelope


def replay_event_chain(
    raw: bytes, *, request_raw: bytes, expected_types: Sequence[str]
) -> list[dict[str, Any]]:
    if b"\r" in raw or not raw.endswith(b"\n"):
        raise ComputeAuditError("event stream must use canonical LF-delimited records")
    lines = raw.splitlines(keepends=True)
    if len(lines) != len(expected_types):
        raise ComputeAuditError("event stream length differs from the required sequence")
    previous = sha256_bytes(request_raw)
    last_monotonic = -1
    events: list[dict[str, Any]] = []
    for index, (line, expected_type) in enumerate(zip(lines, expected_types, strict=True)):
        envelope = load_json_bytes(line, name=f"event {index}", require_canonical=True)
        require_exact_keys(envelope, {"record", "record_sha256"}, name=f"event envelope {index}")
        record = require_exact_keys(
            envelope["record"],
            {
                "event_type",
                "monotonic_ns",
                "payload",
                "previous_event_sha256",
                "schema_version",
                "sequence",
            },
            name=f"event record {index}",
        )
        if record["schema_version"] != EVENT_SCHEMA or record["sequence"] != index:
            raise ComputeAuditError("event schema or sequence mismatch")
        if record["event_type"] != expected_type:
            raise ComputeAuditError("event type order differs from the contract")
        if record["previous_event_sha256"] != previous:
            raise ComputeAuditError("event hash chain is broken")
        if envelope["record_sha256"] != sha256_bytes(canonical_json_bytes(record)):
            raise ComputeAuditError("event record self-hash mismatch")
        monotonic = record["monotonic_ns"]
        if type(monotonic) is not int or monotonic <= last_monotonic:
            raise ComputeAuditError("event monotonic order is not strict")
        _dict(record["payload"], name="event payload")
        events.append(record)
        previous = sha256_bytes(line)
        last_monotonic = monotonic
    return events


def _stable_stat(path: Path) -> tuple[int, int, int, int, int]:
    value = path.stat(follow_symlinks=False)
    return (
        value.st_dev,
        value.st_ino,
        value.st_size,
        value.st_mtime_ns,
        stat.S_IMODE(value.st_mode),
    )


def capture_result_manifest(
    *, output_root: Path, raw_copy_root: Path, spec: Mapping[str, Any], spec_raw_sha256: str
) -> tuple[dict[str, Any], bytes]:
    if not output_root.is_dir() or output_root.is_symlink():
        raise ComputeAuditError("result output root must be a real directory")
    files: list[tuple[str, Path]] = []
    for path in sorted(output_root.rglob("*"), key=lambda value: value.as_posix()):
        if path.is_symlink():
            raise ComputeAuditError("result output contains a symbolic link")
        if path.is_dir():
            continue
        if not path.is_file():
            raise ComputeAuditError("result output contains a special file")
        relative = path.relative_to(output_root).as_posix()
        safe_relative_path(relative, name="observed result path")
        files.append((relative, path))
    observed = [relative for relative, _ in files]
    required = spec["results"]["required_relative_paths"]
    if not set(required).issubset(observed):
        raise ComputeAuditError("one or more preregistered result artifacts are missing")
    if spec["results"]["forbid_undeclared_outputs"] and observed != sorted(required):
        raise ComputeAuditError("result output contains an undeclared artifact")
    entries: list[dict[str, Any]] = []
    for relative, path in files:
        before = _stable_stat(path)
        raw = path.read_bytes()
        after = _stable_stat(path)
        if before != after or len(raw) != before[2]:
            raise ComputeAuditError("result artifact changed during capture")
        copy_path = raw_copy_root / Path(*PurePosixPath(relative).parts)
        write_exclusive(copy_path, raw)
        entries.append(
            {
                "byte_length": len(raw),
                "mode_bits": before[4],
                "relative_path": relative,
                "sha256": sha256_bytes(raw),
                "source_device": before[0],
                "source_inode": before[1],
                "source_mtime_ns": before[3],
            }
        )
    manifest = {
        "artifacts": entries,
        "complete_recursive_enumeration": True,
        "forbid_undeclared_outputs": spec["results"]["forbid_undeclared_outputs"],
        "required_relative_paths": required,
        "schema_version": RESULT_MANIFEST_SCHEMA,
        "workload_spec_sha256": spec_raw_sha256,
    }
    raw = canonical_json_bytes(manifest)
    return manifest, raw


def replay_result_manifest(
    *, manifest_raw: bytes, raw_copy_root: Path, spec: Mapping[str, Any], spec_raw_sha256: str
) -> dict[str, Any]:
    manifest = load_json_bytes(
        manifest_raw, name="result artifact manifest", require_canonical=True
    )
    require_exact_keys(
        manifest,
        {
            "artifacts",
            "complete_recursive_enumeration",
            "forbid_undeclared_outputs",
            "required_relative_paths",
            "schema_version",
            "workload_spec_sha256",
        },
        name="result artifact manifest",
    )
    if (
        manifest["schema_version"] != RESULT_MANIFEST_SCHEMA
        or manifest["workload_spec_sha256"] != spec_raw_sha256
        or manifest["complete_recursive_enumeration"] is not True
        or manifest["required_relative_paths"] != spec["results"]["required_relative_paths"]
        or manifest["forbid_undeclared_outputs"] != spec["results"]["forbid_undeclared_outputs"]
    ):
        raise ComputeAuditError("result manifest does not bind the workload specification")
    entries = manifest["artifacts"]
    if type(entries) is not list:
        raise ComputeAuditError("result manifest artifacts must be a list")
    paths: list[str] = []
    for index, entry in enumerate(entries):
        require_exact_keys(
            entry,
            {
                "byte_length",
                "mode_bits",
                "relative_path",
                "sha256",
                "source_device",
                "source_inode",
                "source_mtime_ns",
            },
            name=f"result entry {index}",
        )
        relative = safe_relative_path(entry["relative_path"], name="result manifest path")
        if relative in paths:
            raise ComputeAuditError("duplicate result manifest path")
        raw = (raw_copy_root / Path(*PurePosixPath(relative).parts)).read_bytes()
        if type(entry["byte_length"]) is not int or entry["byte_length"] != len(raw):
            raise ComputeAuditError("result artifact byte length mismatch")
        if entry["sha256"] != sha256_bytes(raw):
            raise ComputeAuditError("result artifact raw replay hash mismatch")
        paths.append(relative)
    if paths != sorted(paths):
        raise ComputeAuditError("result manifest paths are not canonically ordered")
    required = spec["results"]["required_relative_paths"]
    if not set(required).issubset(paths):
        raise ComputeAuditError("result manifest omits a preregistered artifact")
    if spec["results"]["forbid_undeclared_outputs"] and paths != sorted(required):
        raise ComputeAuditError("result manifest includes undeclared artifacts")
    copied = sorted(
        path.relative_to(raw_copy_root).as_posix()
        for path in raw_copy_root.rglob("*")
        if path.is_file()
    )
    if copied != paths:
        raise ComputeAuditError("raw result copy set differs from the manifest")
    return manifest

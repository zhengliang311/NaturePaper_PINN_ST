"""Collect a credential-free compute environment receipt.

The module uses only the Python standard library. Optional scientific packages
are inspected when installed; absence is recorded rather than hidden. Import
``configure_numeric_runtime`` and ``collect_receipt`` from the experiment
process when process-local PyTorch readback is required.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import importlib
import importlib.metadata
import importlib.util
import io
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import sysconfig
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

if __package__:
    from scripts.remote.compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        file_sha256,
        hash_records,
        load_json_file,
        nested_get,
        require_exact_keys,
        require_identifier,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )
else:  # pragma: no cover - exercised by direct CLI smoke tests
    from compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        file_sha256,
        hash_records,
        load_json_file,
        nested_get,
        require_exact_keys,
        require_identifier,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )


DEFAULT_CONTRACT = Path("configs/environments/compute_runtime_contract_v0.1.json")
IMPORT_NAMES = (
    "numpy",
    "pandas",
    "pyarrow",
    "pydantic",
    "scipy",
    "sumolib",
    "torch",
    "traci",
)
LOCKFILE_RELATIVE_PATHS = (
    "configs/environments/t2_sumo_server_runtime_lock_v0.1.yaml",
    "pyproject.toml",
    "uv.lock",
    "poetry.lock",
    "Pipfile.lock",
    "environment.yml",
    "environment.yaml",
    "conda-lock.yml",
    "requirements.txt",
)


def _run(command: Sequence[str], *, cwd: Path, timeout: int = 20) -> dict[str, Any]:
    try:
        completed = subprocess.run(
            list(command),
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired) as exc:
        return {
            "available": False,
            "exit_code": None,
            "output": "",
            "failure_class": type(exc).__name__,
        }
    return {
        "available": completed.returncode == 0,
        "exit_code": completed.returncode,
        "output": completed.stdout[:200_000],
        "failure_class": None,
    }


def _first_cpuinfo_value(label: str) -> str | None:
    path = Path("/proc/cpuinfo")
    try:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if ":" in line:
                key, value = line.split(":", 1)
                if key.strip().lower() == label.lower():
                    return value.strip()[:1000]
    except OSError:
        return None
    return None


def _cpu_identity(repo: Path) -> dict[str, Any]:
    lscpu = _run(("lscpu", "--json"), cwd=repo)
    fields: dict[str, str] = {}
    if lscpu["available"]:
        try:
            parsed = json.loads(lscpu["output"])
            for record in parsed.get("lscpu", []):
                if type(record) is dict and type(record.get("field")) is str:
                    fields[record["field"].rstrip(":")] = str(record.get("data", ""))
        except (json.JSONDecodeError, AttributeError, TypeError):
            fields = {}
    flags_text = fields.get("Flags") or _first_cpuinfo_value("flags") or ""
    flags = sorted(set(flags_text.split()))
    body: dict[str, Any] = {
        "architecture": fields.get("Architecture") or platform.machine() or "UNKNOWN",
        "family": fields.get("CPU family") or _first_cpuinfo_value("cpu family"),
        "flags": flags,
        "logical_cpu_count": os.cpu_count(),
        "microcode": fields.get("Microcode") or _first_cpuinfo_value("microcode"),
        "model": fields.get("Model") or _first_cpuinfo_value("model"),
        "model_name": (
            fields.get("Model name")
            or _first_cpuinfo_value("model name")
            or platform.processor()
            or "UNKNOWN"
        )[:1000],
        "sockets": fields.get("Socket(s)"),
        "stepping": fields.get("Stepping") or _first_cpuinfo_value("stepping"),
        "threads_per_core": fields.get("Thread(s) per core"),
        "vendor": fields.get("Vendor ID") or _first_cpuinfo_value("vendor_id"),
    }
    body["identity_sha256"] = sha256_value(body)
    return body


def _numa_identity(repo: Path) -> dict[str, Any]:
    probe = _run(("lscpu", "--parse=CPU,NODE,SOCKET,CORE"), cwd=repo)
    topology: list[list[int]] = []
    if probe["available"]:
        for line in probe["output"].splitlines():
            if not line or line.startswith("#"):
                continue
            fields = line.split(",")
            if len(fields) == 4:
                try:
                    topology.append([int(field) for field in fields])
                except ValueError:
                    topology = []
                    break
    topology.sort()
    fallback = {"logical_cpu_count": os.cpu_count(), "topology": topology}
    return {
        "probe_ok": bool(topology),
        "topology": topology,
        "topology_sha256": sha256_value(fallback),
    }


def _process_affinity() -> dict[str, Any]:
    affinity: list[int] | None = None
    if hasattr(os, "sched_getaffinity"):
        try:
            affinity = sorted(os.sched_getaffinity(0))
        except OSError:
            affinity = None
    # A single GetProcessAffinityMask ULONG_PTR has no processor-group
    # identifier.  On Windows hosts with more than 64 logical processors it
    # cannot represent the host-wide affinity set, so fail closed until a
    # group-aware collector records process/thread group affinity and CPU Sets.
    if affinity is None and sys.platform == "win32" and (os.cpu_count() or 0) > 64:
        return {"logical_cpu_ids": None, "probe_ok": False}
    if affinity is None and sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.GetCurrentProcess.argtypes = []
            kernel32.GetCurrentProcess.restype = wintypes.HANDLE
            kernel32.GetProcessAffinityMask.argtypes = [
                wintypes.HANDLE,
                ctypes.POINTER(ctypes.c_size_t),
                ctypes.POINTER(ctypes.c_size_t),
            ]
            kernel32.GetProcessAffinityMask.restype = wintypes.BOOL
            process = kernel32.GetCurrentProcess()
            process_mask = ctypes.c_size_t()
            system_mask = ctypes.c_size_t()
            ok = kernel32.GetProcessAffinityMask(
                process,
                ctypes.byref(process_mask),
                ctypes.byref(system_mask),
            )
            if ok:
                affinity = [
                    index
                    for index in range(8 * ctypes.sizeof(process_mask))
                    if process_mask.value & (1 << index)
                ]
        except (AttributeError, OSError, ValueError):
            affinity = None
    return {"logical_cpu_ids": affinity, "probe_ok": affinity is not None}


def _csv_rows(output: str, field_count: int) -> list[list[str]]:
    rows: list[list[str]] = []
    for line in output.splitlines():
        values = [field.strip() for field in line.split(",", field_count - 1)]
        if len(values) == field_count:
            rows.append(values)
    return rows


def _gpu_identity(repo: Path) -> dict[str, Any]:
    fields = (
        "uuid",
        "name",
        "pci.bus_id",
        "compute_cap",
        "memory.total",
        "driver_version",
        "ecc.mode.current",
        "mig.mode.current",
    )
    probe = _run(
        (
            "nvidia-smi",
            f"--query-gpu={','.join(fields)}",
            "--format=csv,noheader,nounits",
        ),
        cwd=repo,
    )
    devices = []
    if probe["available"]:
        for row in _csv_rows(probe["output"], len(fields)):
            devices.append(dict(zip(fields, row, strict=True)))
    devices.sort(key=lambda record: record["uuid"])
    body: dict[str, Any] = {
        "count": len(devices),
        "devices": devices,
        "probe_ok": probe["available"],
    }
    body["identity_sha256"] = sha256_value(body)
    return body


def _gpu_load(repo: Path) -> dict[str, Any]:
    fields = (
        "uuid",
        "utilization.gpu",
        "memory.used",
        "temperature.gpu",
        "power.draw",
    )
    probe = _run(
        (
            "nvidia-smi",
            f"--query-gpu={','.join(fields)}",
            "--format=csv,noheader,nounits",
        ),
        cwd=repo,
    )
    devices = []
    if probe["available"]:
        devices = [dict(zip(fields, row, strict=True)) for row in _csv_rows(probe["output"], 5)]
        devices.sort(key=lambda record: record["uuid"])
    return {"devices": devices, "probe_ok": probe["available"]}


def _origin_record(name: str) -> dict[str, Any]:
    try:
        spec = importlib.util.find_spec(name)
    except (ImportError, AttributeError, ValueError):
        spec = None
    origin = None if spec is None else spec.origin
    path = None if not origin or origin in {"built-in", "frozen"} else Path(origin)
    try:
        version = importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        version = None
    return {
        "available": spec is not None,
        "module": name,
        "origin_file_name": path.name if path is not None else origin,
        "origin_file_sha256": file_sha256(path) if path is not None else None,
        "origin_path_sha256": (
            hashlib.sha256(str(path.resolve()).encode("utf-8")).hexdigest()
            if path is not None
            else None
        ),
        "package_version": version,
    }


def _python_runtime() -> dict[str, Any]:
    imports = [_origin_record(name) for name in IMPORT_NAMES]
    executable = Path(sys.executable)
    soabi = sysconfig.get_config_var("SOABI")
    abi_tag = f"{sys.implementation.cache_tag}|{soabi or 'UNKNOWN'}"
    return {
        "abi_tag": abi_tag,
        "byte_order": sys.byteorder,
        "executable_sha256": file_sha256(executable),
        "implementation": platform.python_implementation(),
        "imports": imports,
        "major_minor": f"{sys.version_info.major}.{sys.version_info.minor}",
        "pointer_bits": 64 if sys.maxsize > 2**32 else 32,
        "version": platform.python_version(),
    }


def _sumo_runtime(repo: Path, python_runtime: dict[str, Any]) -> dict[str, Any]:
    executable_text = shutil.which("sumo")
    executable = Path(executable_text) if executable_text else None
    probe = _run(("sumo", "--version"), cwd=repo)
    version = None
    if probe["available"]:
        match = re.search(r"\bVersion\s+([^\s]+)", probe["output"], re.IGNORECASE)
        version = match.group(1) if match else None
    imports = {record["module"]: record for record in python_runtime["imports"]}
    traci = imports["traci"]
    sumolib = imports["sumolib"]
    return {
        "available": bool(probe["available"] and executable is not None),
        "binary_sha256": file_sha256(executable) if executable is not None else None,
        "sumolib_origin_file_sha256": sumolib["origin_file_sha256"],
        "sumolib_package_version": sumolib["package_version"],
        "traci_origin_file_sha256": traci["origin_file_sha256"],
        "traci_package_version": traci["package_version"],
        "version": version,
    }


def _loaded_library_paths() -> list[Path]:
    paths: set[Path] = set()
    proc_maps = Path("/proc/self/maps")
    if proc_maps.is_file():
        try:
            for line in proc_maps.read_text(encoding="utf-8", errors="replace").splitlines():
                candidate = line.rsplit(maxsplit=1)[-1]
                if candidate.startswith("/"):
                    paths.add(Path(candidate))
        except OSError:
            pass
    elif sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            psapi = ctypes.WinDLL("psapi", use_last_error=True)
            kernel32.GetCurrentProcess.argtypes = []
            kernel32.GetCurrentProcess.restype = wintypes.HANDLE
            psapi.EnumProcessModules.argtypes = [
                wintypes.HANDLE,
                ctypes.POINTER(wintypes.HMODULE),
                wintypes.DWORD,
                ctypes.POINTER(wintypes.DWORD),
            ]
            psapi.EnumProcessModules.restype = wintypes.BOOL
            psapi.GetModuleFileNameExW.argtypes = [
                wintypes.HANDLE,
                wintypes.HMODULE,
                wintypes.LPWSTR,
                wintypes.DWORD,
            ]
            psapi.GetModuleFileNameExW.restype = wintypes.DWORD
            process = kernel32.GetCurrentProcess()
            modules = (wintypes.HMODULE * 4096)()
            needed = wintypes.DWORD()
            if psapi.EnumProcessModules(
                process, modules, ctypes.sizeof(modules), ctypes.byref(needed)
            ):
                count = min(needed.value // ctypes.sizeof(wintypes.HMODULE), len(modules))
                for index in range(count):
                    buffer = ctypes.create_unicode_buffer(32768)
                    if psapi.GetModuleFileNameExW(process, modules[index], buffer, len(buffer)):
                        paths.add(Path(buffer.value))
        except (AttributeError, OSError, ValueError):
            pass
    return sorted(paths, key=lambda path: str(path).casefold())


def _blas_runtime() -> dict[str, Any]:
    numpy_available = False
    multiplication_completed = False
    config_sha256 = None
    try:
        numpy = importlib.import_module("numpy")
        numpy_available = True
        left = numpy.asarray([[1.0, 2.0], [3.0, 4.0]], dtype=numpy.float64)
        right = numpy.asarray([[5.0, 6.0], [7.0, 8.0]], dtype=numpy.float64)
        multiplication_completed = bool((left @ right).shape == (2, 2))
        captured = io.StringIO()
        with contextlib.redirect_stdout(captured):
            numpy.show_config()
        config_sha256 = hashlib.sha256(captured.getvalue().encode("utf-8")).hexdigest()
    except (ImportError, AttributeError, TypeError, ValueError):
        pass
    tokens = ("blas", "lapack", "mkl", "openblas", "blis")
    records = []
    for path in _loaded_library_paths():
        if any(token in path.name.casefold() for token in tokens):
            records.append({"file_name": path.name, "sha256": file_sha256(path)})
    records.sort(key=lambda record: (record["file_name"].casefold(), str(record["sha256"])))
    return {
        "actual_loaded_library_probe_supported": bool(Path("/proc/self/maps").is_file())
        or sys.platform == "win32",
        "loaded_libraries": records,
        "loaded_library_set_sha256": hash_records(records),
        "numpy_available": numpy_available,
        "numpy_config_sha256": config_sha256,
        "probe_matrix_multiplication_completed": multiplication_completed,
    }


def configure_numeric_runtime(profile: str) -> dict[str, Any]:
    """Apply strict process-local PyTorch settings and return their readback."""

    if profile not in {"STRICT_CPU_REF", "STRICT_GPU_REF"}:
        raise ComputeAuditError("unknown numeric reference profile")
    try:
        torch = importlib.import_module("torch")
    except ImportError:
        return _torch_runtime()
    torch.use_deterministic_algorithms(True)
    if hasattr(torch.backends, "cudnn"):
        torch.backends.cudnn.deterministic = True
        torch.backends.cudnn.benchmark = False
        if hasattr(torch.backends.cudnn, "allow_tf32"):
            torch.backends.cudnn.allow_tf32 = False
    if hasattr(torch.backends, "cuda") and hasattr(torch.backends.cuda, "matmul"):
        torch.backends.cuda.matmul.allow_tf32 = False
    if hasattr(torch, "set_float32_matmul_precision"):
        torch.set_float32_matmul_precision("highest")
    return _torch_runtime()


def _safe_call(callable_object: Any) -> Any:
    try:
        return callable_object()
    except (AttributeError, RuntimeError, TypeError, ValueError):
        return None


def _torch_runtime() -> dict[str, Any]:
    try:
        torch = importlib.import_module("torch")
    except ImportError:
        build = {
            "build_cuda_version": None,
            "cudnn_version": None,
            "nccl_version": None,
            "torch_git_version": None,
            "torch_version": None,
        }
        body = {
            "amp_active": None,
            "available": False,
            **build,
            "build_fingerprint_sha256": sha256_value(build),
            "cuda_available": False,
            "cuda_device_count": 0,
            "cudnn_allow_tf32": None,
            "cudnn_benchmark": None,
            "cudnn_deterministic": None,
            "cudnn_version": None,
            "deterministic_algorithms": None,
            "deterministic_debug_mode": None,
            "matmul_allow_tf32": None,
        }
        return body
    cudnn = getattr(torch.backends, "cudnn", None)
    cuda_backend = getattr(torch.backends, "cuda", None)
    matmul = getattr(cuda_backend, "matmul", None)
    nccl_version = None
    cuda_nccl = getattr(getattr(torch, "cuda", None), "nccl", None)
    if cuda_nccl is not None:
        nccl_version = _safe_call(cuda_nccl.version)
    build = {
        "build_cuda_version": getattr(getattr(torch, "version", None), "cuda", None),
        "cudnn_version": _safe_call(cudnn.version) if cudnn is not None else None,
        "nccl_version": nccl_version,
        "torch_git_version": getattr(getattr(torch, "version", None), "git_version", None),
        "torch_version": getattr(torch, "__version__", None),
    }
    body = {
        "amp_active": bool(_safe_call(torch.is_autocast_enabled)),
        "available": True,
        **build,
        "build_fingerprint_sha256": sha256_value(build),
        "cuda_available": bool(_safe_call(torch.cuda.is_available)),
        "cuda_device_count": int(_safe_call(torch.cuda.device_count) or 0),
        "cudnn_allow_tf32": getattr(cudnn, "allow_tf32", None),
        "cudnn_benchmark": getattr(cudnn, "benchmark", None),
        "cudnn_deterministic": getattr(cudnn, "deterministic", None),
        "deterministic_algorithms": bool(_safe_call(torch.are_deterministic_algorithms_enabled)),
        "deterministic_debug_mode": _safe_call(torch.get_deterministic_debug_mode),
        "matmul_allow_tf32": getattr(matmul, "allow_tf32", None),
    }
    return body


def _git_identity(repo: Path) -> dict[str, Any]:
    commit = _run(("git", "rev-parse", "HEAD"), cwd=repo)
    status = _run(("git", "status", "--porcelain", "--untracked-files=normal"), cwd=repo)
    commit_text = commit["output"].strip().splitlines()[0] if commit["available"] else None
    return {
        "clean": bool(status["available"] and not status["output"].strip()),
        "commit": commit_text,
        "repository": bool(commit["available"]),
        "status_probe_ok": bool(status["available"]),
    }


def _software_identity(
    repo: Path,
    lock_paths: Sequence[Path],
    container_digest: str,
) -> dict[str, Any]:
    selected = list(lock_paths)
    if not selected:
        selected = [repo / name for name in LOCKFILE_RELATIVE_PATHS if (repo / name).is_file()]
    records = []
    for path in selected:
        resolved = path.resolve()
        try:
            relative = resolved.relative_to(repo)
        except ValueError as exc:
            raise ComputeAuditError("software-lock path must be inside the repository") from exc
        digest = file_sha256(resolved)
        if digest is None:
            raise ComputeAuditError(f"software-lock file is missing: {relative.as_posix()}")
        records.append({"relative_path": relative.as_posix(), "sha256": digest})
    records.sort(key=lambda record: record["relative_path"])
    if container_digest not in {"NOT_CONTAINERIZED", "NOT_DECLARED"}:
        if re.fullmatch(r"sha256:[0-9a-f]{64}", container_digest) is None:
            raise ComputeAuditError("container digest must be sha256:<64 lowercase hex>")
    return {
        "container_image_digest": container_digest,
        "git": _git_identity(repo),
        "lock_files": records,
        "lock_set_sha256": hash_records(records),
    }


def _memory_load() -> dict[str, Any]:
    values: dict[str, int] = {}
    path = Path("/proc/meminfo")
    try:
        for line in path.read_text(encoding="ascii", errors="replace").splitlines():
            if ":" not in line:
                continue
            key, rest = line.split(":", 1)
            match = re.search(r"\d+", rest)
            if key in {"MemAvailable", "MemFree", "MemTotal"} and match:
                values[f"{key}_bytes"] = int(match.group()) * 1024
    except OSError:
        pass
    return {"probe_ok": bool(values), "values": values}


def _volatile_state(repo: Path) -> dict[str, Any]:
    try:
        load_average: list[float] | None = list(os.getloadavg())
    except (AttributeError, OSError):
        load_average = None
    disk = shutil.disk_usage(repo)
    return {
        "cpu_load": {"load_average": load_average},
        "disk": {"free_bytes": disk.free, "total_bytes": disk.total},
        "gpu_load": _gpu_load(repo),
        "memory": _memory_load(),
    }


def _thread_environment(allowlist: Sequence[str]) -> dict[str, str | None]:
    return {name: os.environ.get(name) for name in allowlist}


def _profile_assessment(
    profile: str,
    profile_contract: dict[str, Any],
    stable: dict[str, Any],
) -> dict[str, Any]:
    reasons: list[str] = []
    required = profile_contract["required_capabilities"]
    if "SUMO" in required and not stable["sumo_runtime"]["available"]:
        reasons.append("SUMO_RUNTIME_UNAVAILABLE")
    if "SOFTWARE_IDENTITY" in required:
        software = stable["software_identity"]
        recorded_paths = {record["relative_path"] for record in software["lock_files"]}
        accepted_paths = set(profile_contract["accepted_complete_lock_paths"])
        accepted_lock_present = bool(recorded_paths & accepted_paths)
        immutable_container = bool(
            type(software["container_image_digest"]) is str
            and re.fullmatch(r"sha256:[0-9a-f]{64}", software["container_image_digest"])
        )
        if not (accepted_lock_present or immutable_container):
            reasons.append("SOFTWARE_LOCK_INCOMPLETE")
    if "CUDA_GPU" in required and stable["gpu"]["count"] < 1:
        reasons.append("CUDA_GPU_UNAVAILABLE")
    torch = stable["torch_runtime"]
    if "TORCH" in required and not torch["available"]:
        reasons.append("TORCH_UNAVAILABLE")
    if profile == "STRICT_GPU_REF" and torch["available"] and not torch["cuda_available"]:
        reasons.append("TORCH_CUDA_UNAVAILABLE")
    if profile == "STRICT_GPU_REF" and torch["available"] and torch["cuda_device_count"] != 1:
        reasons.append("CUDA_VISIBLE_DEVICE_COUNT_NOT_ONE")
    if profile == "STRICT_CPU_REF" and torch["available"] and torch["cuda_available"]:
        reasons.append("CPU_PROFILE_CUDA_VISIBLE")
    if torch["available"]:
        if (
            profile_contract["deterministic_algorithms_required"]
            and not torch["deterministic_algorithms"]
        ):
            reasons.append("TORCH_DETERMINISM_DISABLED")
        if torch["cudnn_benchmark"] is True:
            reasons.append("CUDNN_BENCHMARK_ENABLED")
        if not profile_contract["tf32_allowed"] and (
            torch["matmul_allow_tf32"] is True or torch["cudnn_allow_tf32"] is True
        ):
            reasons.append("TF32_ENABLED")
        if not profile_contract["amp_allowed"] and torch["amp_active"] is True:
            reasons.append("AMP_ACTIVE")
    return {"eligible": not reasons, "reason_codes": sorted(reasons)}


def _validate_contract(contract: dict[str, Any]) -> None:
    require_exact_keys(
        contract,
        {
            "contract_id",
            "pair_schema_version",
            "phases",
            "profiles",
            "receipt_schema_version",
            "required_stable_sections",
            "required_volatile_sections",
            "runtime_sensitivity_rules",
            "schema_version",
            "thread_environment_allowlist",
        },
        name="compute runtime contract",
    )
    if contract["schema_version"] != "COMPUTE_RUNTIME_CONTRACT-v0.1":
        raise ComputeAuditError("unsupported compute runtime contract")
    if list(contract["phases"]) != ["ENV_PRE", "ENV_POST"]:
        raise ComputeAuditError("compute runtime phases differ from v0.1")
    if set(contract["profiles"]) != {"STRICT_CPU_REF", "STRICT_GPU_REF"}:
        raise ComputeAuditError("compute runtime profiles differ from v0.1")
    for profile_name, profile in contract["profiles"].items():
        require_exact_keys(
            profile,
            {
                "accepted_complete_lock_paths",
                "accelerator_policy",
                "amp_allowed",
                "complete_lock_policy",
                "deterministic_algorithms_required",
                "required_capabilities",
                "tf32_allowed",
            },
            name=f"{profile_name} profile",
        )
        if profile["complete_lock_policy"] != "ANY_ACCEPTED_LOCK_OR_IMMUTABLE_CONTAINER":
            raise ComputeAuditError("unsupported complete software-lock policy")
        paths = profile["accepted_complete_lock_paths"]
        if type(paths) is not list or paths != sorted(set(paths)):
            raise ComputeAuditError("accepted complete-lock paths must be sorted and unique")
        if any(type(path) is not str or not path for path in paths):
            raise ComputeAuditError("accepted complete-lock paths must be non-empty strings")


def collect_receipt(
    *,
    repo: Path,
    contract_path: Path,
    phase: str,
    profile: str,
    host_alias: str,
    lock_paths: Sequence[Path] = (),
    container_digest: str = "NOT_DECLARED",
    scheduler_job_id: str | None = None,
    apply_numeric_policy: bool = False,
) -> dict[str, Any]:
    repo = repo.resolve()
    if not repo.is_dir():
        raise ComputeAuditError("repository path is not a directory")
    contract, contract_raw = load_json_file(
        contract_path, name="compute runtime contract", require_canonical=False
    )
    _validate_contract(contract)
    if phase not in contract["phases"]:
        raise ComputeAuditError("phase is not declared by the runtime contract")
    if profile not in contract["profiles"]:
        raise ComputeAuditError("profile is not declared by the runtime contract")
    host_alias = require_identifier(host_alias, name="host alias")
    if scheduler_job_id is not None:
        scheduler_job_id = require_identifier(scheduler_job_id, name="scheduler job id")
    if apply_numeric_policy:
        configure_numeric_runtime(profile)
    python_runtime = _python_runtime()
    stable = {
        "blas_runtime": _blas_runtime(),
        "cpu": _cpu_identity(repo),
        "gpu": _gpu_identity(repo),
        "numa": _numa_identity(repo),
        "operating_system": {
            "machine": platform.machine(),
            "release": platform.release(),
            "system": platform.system(),
            "version_sha256": hashlib.sha256(platform.version().encode("utf-8")).hexdigest(),
        },
        "process_affinity": _process_affinity(),
        "python_runtime": python_runtime,
        "software_identity": _software_identity(repo, lock_paths, container_digest),
        "sumo_runtime": _sumo_runtime(repo, python_runtime),
        "thread_environment": _thread_environment(contract["thread_environment_allowlist"]),
        "torch_runtime": _torch_runtime(),
    }
    if sorted(stable) != sorted(contract["required_stable_sections"]):
        raise ComputeAuditError("collector stable sections differ from the contract")
    volatile = _volatile_state(repo)
    if sorted(volatile) != sorted(contract["required_volatile_sections"]):
        raise ComputeAuditError("collector volatile sections differ from the contract")
    rules = contract["runtime_sensitivity_rules"]
    full_software = {
        path: nested_get(stable, path)
        for path in rules["full_runtime_fields"] + rules["software_runtime_fields"]
    }
    hardware = {path: nested_get(stable, path) for path in rules["hardware_fields"]}
    payload: dict[str, Any] = {
        "collected_at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "contract_sha256": sha256_bytes(contract_raw),
        "hardware_identity_sha256": sha256_value(hardware),
        "host_alias": host_alias,
        "host_identifier_sha256": hashlib.sha256(socket.gethostname().encode()).hexdigest(),
        "phase": phase,
        "profile": profile,
        "profile_assessment": _profile_assessment(profile, contract["profiles"][profile], stable),
        "scheduler_job_id": scheduler_job_id,
        "schema_version": contract["receipt_schema_version"],
        "software_runtime_sha256": sha256_value(full_software),
        "stable_identity": stable,
        "stable_identity_sha256": sha256_value(stable),
        "volatile_state": volatile,
    }
    payload["receipt_sha256"] = sha256_value(payload)
    return payload


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--contract", type=Path, default=DEFAULT_CONTRACT)
    parser.add_argument("--phase", choices=("ENV_PRE", "ENV_POST"), required=True)
    parser.add_argument("--profile", choices=("STRICT_CPU_REF", "STRICT_GPU_REF"), required=True)
    parser.add_argument("--host-alias", required=True)
    parser.add_argument("--software-lock", type=Path, action="append", default=[])
    parser.add_argument("--container-digest", default="NOT_DECLARED")
    parser.add_argument("--scheduler-job-id")
    parser.add_argument("--apply-numeric-policy", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    receipt = collect_receipt(
        repo=args.repo,
        contract_path=args.contract,
        phase=args.phase,
        profile=args.profile,
        host_alias=args.host_alias,
        lock_paths=args.software_lock,
        container_digest=args.container_digest,
        scheduler_job_id=args.scheduler_job_id,
        apply_numeric_policy=args.apply_numeric_policy,
    )
    raw = canonical_json_bytes(receipt)
    if args.output is None:
        sys.stdout.buffer.write(raw)
    else:
        write_exclusive(args.output, raw)
        sys.stdout.write(f"{receipt['receipt_sha256']}\n")
    return 0 if receipt["profile_assessment"]["eligible"] else 2


if __name__ == "__main__":
    raise SystemExit(main())

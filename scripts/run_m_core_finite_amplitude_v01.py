"""Run the M-Core v0.1 road-traffic development campaign on a compute host.

The report is expected to be deterministic only under fixed source *and*
runtime inputs; the receipt records the observed interpreter, imported module
files, numerical runtime, and relevant environment.  Its self-hash detects
accidental corruption only.  External source/archive digests and independently
captured host evidence are still required for authenticity.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import os
import platform
import re
import site
import sys
import time
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, BinaryIO

ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = ROOT / "src"
while os.fspath(SOURCE_ROOT) in sys.path:
    sys.path.remove(os.fspath(SOURCE_ROOT))
sys.path.insert(0, os.fspath(SOURCE_ROOT))

import numpy as np  # noqa: E402
import scipy  # noqa: E402

import cascade_pinn  # noqa: E402
from cascade_pinn.mechanisms import m_core_finite_amplitude_v01 as _m_core_module  # noqa: E402
from cascade_pinn.mechanisms.m_core_finite_amplitude_v01 import (  # noqa: E402
    M_CORE_V01_CONFIG_SHA256,
    run_m_core_finite_amplitude_development_v01,
    validate_m_core_finite_amplitude_v01_report,
)

_HEX64 = re.compile(r"[0-9a-f]{64}", re.ASCII)
_HEX40_OR_64 = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", re.ASCII)
_RUN_LABEL_REPEAT = {
    "cpu1_r1": 1,
    "cpu1_r2": 2,
    "cpu2_r1": 1,
    "cpu2_r2": 2,
}
_RECEIPT_SCHEMA_VERSION = "0.2.0"
_ENVIRONMENT_NAMES = (
    "PYTHONHASHSEED",
    "PYTHONHOME",
    "PYTHONPATH",
    "PYTHONNOUSERSITE",
    "OMP_NUM_THREADS",
    "MKL_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
)

__all__ = ["ReceiptValidationError", "execute", "main", "validate_receipt_bytes"]


def _canonical_bytes(value: object) -> bytes:
    return (
        json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _exact_digest(value: str, *, name: str, revision: bool = False) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    pattern = _HEX40_OR_64 if revision else _HEX64
    if pattern.fullmatch(value) is None:
        raise ValueError(f"{name} must be lowercase hexadecimal with the expected length")
    return value


def _validated_run_identity(
    *,
    source_archive_sha256: str,
    source_commit: str,
    source_tree: str,
    run_label: str,
    repeat_index: int,
) -> dict[str, object]:
    archive_digest = _exact_digest(source_archive_sha256, name="source_archive_sha256")
    commit = _exact_digest(source_commit, name="source_commit", revision=True)
    tree = _exact_digest(source_tree, name="source_tree", revision=True)
    if type(run_label) is not str or run_label not in _RUN_LABEL_REPEAT:
        raise ValueError("run_label must be one of the four fixed CPU/repeat labels")
    if type(repeat_index) is not int:
        raise TypeError("repeat_index must be an exact integer")
    if repeat_index != _RUN_LABEL_REPEAT[run_label]:
        raise ValueError("repeat_index does not match the fixed run_label mapping")
    return {
        "run_label": run_label,
        "repeat_index": repeat_index,
        "source_archive_sha256": archive_digest,
        "source_commit": commit,
        "source_tree": tree,
        "configuration_sha256": M_CORE_V01_CONFIG_SHA256,
    }


def _regular_file_sha256(path: Path) -> str:
    resolved = path.resolve(strict=True)
    if not resolved.is_file():
        raise ValueError(f"runtime module path is not a regular file: {resolved}")
    return _sha256(resolved.read_bytes())


def _module_file_record(
    module: Any,
    *,
    source_relative_path: str | None,
) -> dict[str, object]:
    raw_path = getattr(module, "__file__", None)
    if type(raw_path) is not str or not raw_path:
        raise RuntimeError(f"imported module {module.__name__!r} has no regular source file")
    path = Path(raw_path).resolve(strict=True)
    if not path.is_file():
        raise RuntimeError(f"imported module {module.__name__!r} is not a regular file")
    within_source_root = False
    if source_relative_path is not None:
        expected = (SOURCE_ROOT / source_relative_path).resolve(strict=True)
        if path != expected or not path.is_relative_to(SOURCE_ROOT.resolve(strict=True)):
            raise RuntimeError(
                f"imported module {module.__name__!r} is outside the current source root"
            )
        within_source_root = True
    version = getattr(module, "__version__", None)
    if version is not None and type(version) is not str:
        version = str(version)
    return {
        "module_name": module.__name__,
        "version": version,
        "resolved_path": os.fspath(path),
        "regular_file_sha256": _regular_file_sha256(path),
        "source_relative_path": source_relative_path,
        "loaded_from_current_source_root": within_source_root,
    }


def _finite_json_snapshot(value: object) -> object:
    """Return detached finite JSON primitives or raise for an invalid capture."""

    return json.loads(json.dumps(value, allow_nan=False, ensure_ascii=False))


def _numpy_core_runtime_record(core: object) -> dict[str, object]:
    baseline = getattr(core, "__cpu_baseline__", None)
    dispatch = getattr(core, "__cpu_dispatch__", None)
    features = getattr(core, "__cpu_features__", None)
    cpu_capture_available = (
        isinstance(baseline, (list, tuple))
        and isinstance(dispatch, (list, tuple))
        and isinstance(features, Mapping)
    )
    if cpu_capture_available:
        cpu_baseline: list[str] | None = [str(name) for name in baseline]
        cpu_dispatch_found: list[str] | None = [
            str(name) for name in dispatch if bool(features.get(name, False))
        ]
        cpu_dispatch_not_found: list[str] | None = [
            str(name) for name in dispatch if not bool(features.get(name, False))
        ]
    else:
        cpu_baseline = None
        cpu_dispatch_found = None
        cpu_dispatch_not_found = None
    fpe_probe = getattr(core, "_blas_supports_fpe", None)
    fpe_probe_available = callable(fpe_probe)
    fpe_value: bool | None = None
    if fpe_probe_available:
        try:
            fpe_value = bool(fpe_probe(None))
        except Exception:
            fpe_probe_available = False
    return {
        "cpu_feature_capture_available": cpu_capture_available,
        "cpu_baseline": cpu_baseline,
        "cpu_dispatch_found": cpu_dispatch_found,
        "cpu_dispatch_not_found": cpu_dispatch_not_found,
        "blas_fpe_probe_available": fpe_probe_available,
        "blas_supports_floating_point_exceptions": fpe_value,
    }


def _numpy_runtime_structured() -> dict[str, object]:
    try:
        core = importlib.import_module("numpy._core._multiarray_umath")
        core_module_path = "numpy._core._multiarray_umath"
    except (ImportError, ModuleNotFoundError):
        core = importlib.import_module("numpy.core._multiarray_umath")
        core_module_path = "numpy.core._multiarray_umath"
    core_record = _numpy_core_runtime_record(core)

    try:
        from threadpoolctl import threadpool_info
    except ImportError:
        threadpools: list[dict[str, object]] = []
        threadpoolctl_available = False
    else:
        try:
            snapshot = _finite_json_snapshot(threadpool_info())
        except (TypeError, ValueError, OverflowError):
            threadpools = []
            threadpoolctl_available = False
        else:
            if type(snapshot) is not list or any(type(item) is not dict for item in snapshot):
                threadpools = []
                threadpoolctl_available = False
            else:
                threadpools = snapshot
                threadpoolctl_available = True
    return {
        "numpy_core_runtime_module": core_module_path,
        **core_record,
        "threadpoolctl_available": threadpoolctl_available,
        "threadpools": threadpools,
    }


def _numpy_configuration_structured() -> dict[str, object]:
    try:
        configuration = np.show_config(mode="dicts")
        capture_method = "numpy.show_config(mode='dicts')"
    except TypeError:
        configuration = getattr(np.__config__, "CONFIG", {})
        capture_method = "numpy.__config__.CONFIG"
    try:
        snapshot = _finite_json_snapshot(configuration)
    except (TypeError, ValueError, OverflowError):
        snapshot = None
    available = type(snapshot) is dict and bool(snapshot)
    return {
        "available": available,
        "capture_method": capture_method,
        "value": snapshot if available else None,
    }


def _runtime_record() -> dict[str, Any]:
    executable = Path(sys.executable).resolve(strict=True)
    if not executable.is_file():
        raise RuntimeError("Python executable is not a regular file")
    flag_rows = [
        {"name": name, "value": getattr(sys.flags, name)}
        for name in sorted(dir(sys.flags))
        if not name.startswith("_") and type(getattr(sys.flags, name)) is int
    ]
    return {
        "source_layout": {
            "archive_root_resolved_path": os.fspath(ROOT.resolve(strict=True)),
            "source_root_resolved_path": os.fspath(SOURCE_ROOT.resolve(strict=True)),
        },
        "python": {
            "implementation": platform.python_implementation(),
            "version": platform.python_version(),
            "executable_resolved_path": os.fspath(executable),
        },
        "platform": {
            "system": platform.system(),
            "release": platform.release(),
            "version": platform.version(),
            "machine": platform.machine(),
            "processor": platform.processor(),
            "logical_cpu_count_visible": os.cpu_count(),
        },
        "imported_modules": {
            "numpy": _module_file_record(np, source_relative_path=None),
            "scipy": _module_file_record(scipy, source_relative_path=None),
            "cascade_pinn": _module_file_record(
                cascade_pinn,
                source_relative_path="cascade_pinn/__init__.py",
            ),
            "m_core": _module_file_record(
                _m_core_module,
                source_relative_path=("cascade_pinn/mechanisms/m_core_finite_amplitude_v01.py"),
            ),
        },
        "numpy": {
            "configuration": _numpy_configuration_structured(),
            "runtime_capture": "structured_compatible_numpy_core_and_threadpoolctl",
            "runtime": _numpy_runtime_structured(),
        },
        "sys_flags": flag_rows,
        "user_site": {
            "enabled": bool(site.ENABLE_USER_SITE),
            "path": site.getusersitepackages(),
        },
        "environment": {name: os.environ.get(name) for name in _ENVIRONMENT_NAMES},
    }


def _write_and_sync(handle: BinaryIO, payload: bytes) -> None:
    handle.write(payload)
    handle.flush()
    os.fsync(handle.fileno())


def _exclusive_pair_write(
    first_path: Path, first_payload: bytes, second_path: Path, second_payload: bytes
) -> None:
    """Publish a report/receipt pair or leave neither path behind."""

    first_path.parent.mkdir(parents=True, exist_ok=True)
    second_path.parent.mkdir(parents=True, exist_ok=True)
    first_fd = os.open(first_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    try:
        second_fd = os.open(second_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except BaseException:
        os.close(first_fd)
        first_path.unlink(missing_ok=True)
        raise
    published = False
    try:
        with os.fdopen(first_fd, "wb") as first_handle:
            first_fd = -1
            _write_and_sync(first_handle, first_payload)
        with os.fdopen(second_fd, "wb") as second_handle:
            second_fd = -1
            _write_and_sync(second_handle, second_payload)
        published = True
    finally:
        if first_fd >= 0:
            os.close(first_fd)
        if second_fd >= 0:
            os.close(second_fd)
        if not published:
            first_path.unlink(missing_ok=True)
            second_path.unlink(missing_ok=True)


class ReceiptValidationError(ValueError):
    """A receipt or its externally supplied run binding is invalid."""


def _reject_constant(value: str) -> None:
    raise ReceiptValidationError(f"non-finite JSON constant is forbidden: {value}")


def _reject_duplicate_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ReceiptValidationError(f"duplicate JSON key is forbidden: {key!r}")
        result[key] = value
    return result


def _strict_document_bytes(payload: bytes, *, name: str) -> dict[str, object]:
    if type(payload) is not bytes:
        raise TypeError(f"{name} must be exact bytes")
    try:
        text = payload.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise ReceiptValidationError(f"{name} is not strict UTF-8") from exc
    try:
        value = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_pairs,
            parse_constant=_reject_constant,
        )
    except (json.JSONDecodeError, RecursionError) as exc:
        raise ReceiptValidationError(f"{name} is not strict JSON") from exc
    if type(value) is not dict:
        raise ReceiptValidationError(f"{name} root must be an exact JSON object")
    if payload != _canonical_bytes(value):
        raise ReceiptValidationError(
            f"{name} must use canonical JSON bytes with exactly one terminal LF"
        )
    return value


def _exact_object(
    value: object,
    *,
    keys: set[str],
    name: str,
) -> dict[str, object]:
    if type(value) is not dict or set(value) != keys:
        raise ReceiptValidationError(f"{name} has a non-exact schema")
    return value


def _exact_text(value: object, *, name: str) -> str:
    if type(value) is not str or not value or value != value.strip():
        raise ReceiptValidationError(f"{name} must be a non-empty exact string")
    return value


def _exact_int(value: object, *, name: str, lower: int = 0) -> int:
    if type(value) is not int or value < lower:
        raise ReceiptValidationError(f"{name} must be an exact integer >= {lower}")
    return value


def _validate_runtime(runtime_value: object) -> None:
    runtime = _exact_object(
        runtime_value,
        keys={
            "source_layout",
            "python",
            "platform",
            "imported_modules",
            "numpy",
            "sys_flags",
            "user_site",
            "environment",
        },
        name="runtime",
    )
    source_layout = _exact_object(
        runtime["source_layout"],
        keys={"archive_root_resolved_path", "source_root_resolved_path"},
        name="runtime.source_layout",
    )
    archive_root = _exact_text(
        source_layout["archive_root_resolved_path"],
        name="runtime.source_layout.archive_root_resolved_path",
    )
    source_root = _exact_text(
        source_layout["source_root_resolved_path"],
        name="runtime.source_layout.source_root_resolved_path",
    )
    normalized_archive = archive_root.replace("\\", "/").rstrip("/")
    normalized_source = source_root.replace("\\", "/").rstrip("/")
    if normalized_source != f"{normalized_archive}/src":
        raise ReceiptValidationError("runtime source root is not archive_root/src")

    python = _exact_object(
        runtime["python"],
        keys={"implementation", "version", "executable_resolved_path"},
        name="runtime.python",
    )
    for key in python:
        _exact_text(python[key], name=f"runtime.python.{key}")
    platform_record = _exact_object(
        runtime["platform"],
        keys={
            "system",
            "release",
            "version",
            "machine",
            "processor",
            "logical_cpu_count_visible",
        },
        name="runtime.platform",
    )
    for key in ("system", "release", "version", "machine"):
        _exact_text(platform_record[key], name=f"runtime.platform.{key}")
    if type(platform_record["processor"]) is not str:
        raise ReceiptValidationError("runtime.platform.processor must be an exact string")
    cpu_count = platform_record["logical_cpu_count_visible"]
    if cpu_count is not None:
        _exact_int(cpu_count, name="runtime.platform.logical_cpu_count_visible", lower=1)

    modules = _exact_object(
        runtime["imported_modules"],
        keys={"numpy", "scipy", "cascade_pinn", "m_core"},
        name="runtime.imported_modules",
    )
    module_names = {
        "numpy": "numpy",
        "scipy": "scipy",
        "cascade_pinn": "cascade_pinn",
        "m_core": "cascade_pinn.mechanisms.m_core_finite_amplitude_v01",
    }
    source_relatives = {
        "numpy": None,
        "scipy": None,
        "cascade_pinn": "cascade_pinn/__init__.py",
        "m_core": "cascade_pinn/mechanisms/m_core_finite_amplitude_v01.py",
    }
    for key, expected_module_name in module_names.items():
        module = _exact_object(
            modules[key],
            keys={
                "module_name",
                "version",
                "resolved_path",
                "regular_file_sha256",
                "source_relative_path",
                "loaded_from_current_source_root",
            },
            name=f"runtime.imported_modules.{key}",
        )
        if module["module_name"] != expected_module_name:
            raise ReceiptValidationError(f"runtime imported {key} module identity drifted")
        if module["version"] is not None and type(module["version"]) is not str:
            raise ReceiptValidationError(f"runtime imported {key} version is invalid")
        resolved_path = _exact_text(
            module["resolved_path"], name=f"runtime.imported_modules.{key}.resolved_path"
        )
        _exact_digest(
            module["regular_file_sha256"],
            name=f"runtime.imported_modules.{key}.regular_file_sha256",
        )
        relative = source_relatives[key]
        if module["source_relative_path"] != relative:
            raise ReceiptValidationError(f"runtime imported {key} source-relative path drifted")
        expected_within_source = relative is not None
        if module["loaded_from_current_source_root"] is not expected_within_source:
            raise ReceiptValidationError(f"runtime imported {key} source-root flag drifted")
        if relative is not None:
            normalized_path = resolved_path.replace("\\", "/")
            if normalized_path != f"{normalized_source}/{relative}":
                raise ReceiptValidationError(
                    f"runtime imported {key} path is outside the recorded source root"
                )
            if module["regular_file_sha256"] != _regular_file_sha256(SOURCE_ROOT / relative):
                raise ReceiptValidationError(
                    f"runtime imported {key} digest differs from current source bytes"
                )

    numpy_record = _exact_object(
        runtime["numpy"],
        keys={"configuration", "runtime_capture", "runtime"},
        name="runtime.numpy",
    )
    configuration = _exact_object(
        numpy_record["configuration"],
        keys={"available", "capture_method", "value"},
        name="runtime.numpy.configuration",
    )
    if type(configuration["available"]) is not bool or configuration["capture_method"] not in {
        "numpy.show_config(mode='dicts')",
        "numpy.__config__.CONFIG",
    }:
        raise ReceiptValidationError("structured NumPy configuration capture drifted")
    if configuration["available"]:
        if type(configuration["value"]) is not dict or not configuration["value"]:
            raise ReceiptValidationError("available NumPy configuration must be non-empty")
    elif configuration["value"] is not None:
        raise ReceiptValidationError("unavailable NumPy configuration value must be null")
    if numpy_record["runtime_capture"] != ("structured_compatible_numpy_core_and_threadpoolctl"):
        raise ReceiptValidationError("structured NumPy runtime capture drifted")
    numpy_runtime = _exact_object(
        numpy_record["runtime"],
        keys={
            "numpy_core_runtime_module",
            "cpu_feature_capture_available",
            "cpu_baseline",
            "cpu_dispatch_found",
            "cpu_dispatch_not_found",
            "blas_fpe_probe_available",
            "blas_supports_floating_point_exceptions",
            "threadpoolctl_available",
            "threadpools",
        },
        name="runtime.numpy.runtime",
    )
    if numpy_runtime["numpy_core_runtime_module"] not in {
        "numpy._core._multiarray_umath",
        "numpy.core._multiarray_umath",
    }:
        raise ReceiptValidationError("NumPy runtime core module identity drifted")
    if type(numpy_runtime["cpu_feature_capture_available"]) is not bool:
        raise ReceiptValidationError("NumPy CPU feature availability must be boolean")
    for key in ("cpu_baseline", "cpu_dispatch_found", "cpu_dispatch_not_found"):
        values = numpy_runtime[key]
        if values is not None and (
            type(values) is not list or any(type(item) is not str for item in values)
        ):
            raise ReceiptValidationError(f"runtime.numpy.runtime.{key} is invalid")
        if numpy_runtime["cpu_feature_capture_available"] is not (values is not None):
            raise ReceiptValidationError("NumPy CPU feature availability disagrees")
    for key in (
        "blas_fpe_probe_available",
        "threadpoolctl_available",
    ):
        if type(numpy_runtime[key]) is not bool:
            raise ReceiptValidationError(f"runtime.numpy.runtime.{key} must be boolean")
    fpe_value = numpy_runtime["blas_supports_floating_point_exceptions"]
    if fpe_value is not None and type(fpe_value) is not bool:
        raise ReceiptValidationError("NumPy BLAS FPE observation must be boolean or null")
    if numpy_runtime["blas_fpe_probe_available"] is not (fpe_value is not None):
        raise ReceiptValidationError("NumPy BLAS FPE availability disagrees")
    if type(numpy_runtime["threadpools"]) is not list or any(
        type(item) is not dict for item in numpy_runtime["threadpools"]
    ):
        raise ReceiptValidationError("runtime NumPy threadpool records are invalid")

    sys_flags = runtime["sys_flags"]
    if type(sys_flags) is not list or not sys_flags:
        raise ReceiptValidationError("runtime sys.flags must be a non-empty exact list")
    observed_flag_names: list[str] = []
    for index, value in enumerate(sys_flags):
        row = _exact_object(
            value,
            keys={"name", "value"},
            name=f"runtime.sys_flags[{index}]",
        )
        observed_flag_names.append(_exact_text(row["name"], name="sys.flags name"))
        _exact_int(row["value"], name="sys.flags value", lower=0)
    if observed_flag_names != sorted(set(observed_flag_names)):
        raise ReceiptValidationError("runtime sys.flags names are not unique and sorted")

    user_site = _exact_object(
        runtime["user_site"],
        keys={"enabled", "path"},
        name="runtime.user_site",
    )
    if type(user_site["enabled"]) is not bool:
        raise ReceiptValidationError("runtime user-site enabled flag must be boolean")
    _exact_text(user_site["path"], name="runtime.user_site.path")
    environment = _exact_object(
        runtime["environment"],
        keys=set(_ENVIRONMENT_NAMES),
        name="runtime.environment",
    )
    if any(value is not None and type(value) is not str for value in environment.values()):
        raise ReceiptValidationError("runtime environment values must be strings or null")


def validate_receipt_bytes(
    receipt_bytes: bytes,
    report_bytes: bytes,
    *,
    expected_run_identity: dict[str, object],
    perform_numerical_replay: bool = True,
) -> dict[str, object]:
    """Validate canonical receipt/report bytes against an external run identity.

    Validation covers strict JSON encoding, exact receipt schemas, both content
    hashes, report completion/error counts, fixed run-label mapping,
    configuration and source identity, and structured runtime fields.  By
    default it also replays the deterministic traffic solver with the current
    numerical stack.  A cross-runtime receiver may set
    ``perform_numerical_replay=False`` so finite platform differences can be
    classified after all structural, retained-trajectory projection, and byte
    bindings pass; the originating runner still performed full replay before
    publishing its paired report and receipt.

    A successful validation is not an authenticity proof: the expected run
    identity and source/archive evidence must come from an independent trusted
    channel.
    """

    if type(perform_numerical_replay) is not bool:
        raise TypeError("perform_numerical_replay must be an exact boolean")

    report = _strict_document_bytes(report_bytes, name="report_bytes")
    receipt = _strict_document_bytes(receipt_bytes, name="receipt_bytes")
    expected_identity = _exact_object(
        expected_run_identity,
        keys={
            "run_label",
            "repeat_index",
            "source_archive_sha256",
            "source_commit",
            "source_tree",
            "configuration_sha256",
        },
        name="expected_run_identity",
    )
    canonical_expected_identity = _validated_run_identity(
        source_archive_sha256=expected_identity["source_archive_sha256"],
        source_commit=expected_identity["source_commit"],
        source_tree=expected_identity["source_tree"],
        run_label=expected_identity["run_label"],
        repeat_index=expected_identity["repeat_index"],
    )
    if expected_identity != canonical_expected_identity:
        raise ReceiptValidationError("expected run identity is not canonical and source-bound")

    root = _exact_object(
        receipt,
        keys={
            "schema_version",
            "purpose",
            "scientific_scope",
            "empirical_evidence_claimed",
            "causal_effect_claimed",
            "publication_readiness_claimed",
            "integrity",
            "run_identity",
            "timing",
            "runtime",
            "result",
            "receipt_content_sha256",
        },
        name="receipt",
    )
    if (
        root["schema_version"] != _RECEIPT_SCHEMA_VERSION
        or root["purpose"] != "m_core_road_traffic_development_compute_receipt"
        or root["scientific_scope"] != "uncalibrated_software_model_falsification_only"
        or root["empirical_evidence_claimed"] is not False
        or root["causal_effect_claimed"] is not False
        or root["publication_readiness_claimed"] is not False
    ):
        raise ReceiptValidationError("receipt identity or scientific scope drifted")
    integrity = _exact_object(
        root["integrity"],
        keys={"self_hash_role", "external_authenticity_provided"},
        name="receipt.integrity",
    )
    if integrity != {
        "self_hash_role": "accidental_corruption_detection_only",
        "external_authenticity_provided": False,
    }:
        raise ReceiptValidationError("receipt self-hash authority boundary drifted")
    run_identity = _exact_object(
        root["run_identity"],
        keys=set(canonical_expected_identity),
        name="receipt.run_identity",
    )
    canonical_receipt_identity = _validated_run_identity(
        source_archive_sha256=run_identity["source_archive_sha256"],
        source_commit=run_identity["source_commit"],
        source_tree=run_identity["source_tree"],
        run_label=run_identity["run_label"],
        repeat_index=run_identity["repeat_index"],
    )
    if (
        run_identity.get("configuration_sha256") != M_CORE_V01_CONFIG_SHA256
        or run_identity != canonical_receipt_identity
        or run_identity != canonical_expected_identity
    ):
        raise ReceiptValidationError("receipt run identity differs from external expectation")

    timing = _exact_object(
        root["timing"],
        keys={
            "model_and_validation_started_at_utc",
            "model_and_validation_finished_at_utc",
            "model_and_validation_elapsed_seconds",
        },
        name="receipt.timing",
    )
    parsed_times: list[datetime] = []
    for key in (
        "model_and_validation_started_at_utc",
        "model_and_validation_finished_at_utc",
    ):
        value = _exact_text(timing[key], name=f"receipt.timing.{key}")
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ReceiptValidationError("receipt timing is not ISO-8601") from exc
        if not value.endswith("Z") or parsed.tzinfo != UTC:
            raise ReceiptValidationError("receipt timing must use explicit UTC Z")
        parsed_times.append(parsed)
    if parsed_times[1] < parsed_times[0]:
        raise ReceiptValidationError("receipt model/validation timing runs backwards")
    elapsed = timing["model_and_validation_elapsed_seconds"]
    if type(elapsed) not in (int, float) or elapsed < 0.0:
        raise ReceiptValidationError("receipt model/validation elapsed time is invalid")
    _validate_runtime(root["runtime"])

    internal_report_digest = report.get("report_content_sha256")
    _exact_digest(internal_report_digest, name="report.report_content_sha256")
    if report.get("configuration_sha256") != canonical_expected_identity["configuration_sha256"]:
        raise ReceiptValidationError("report configuration digest differs from run identity")
    report_without_seal = dict(report)
    del report_without_seal["report_content_sha256"]
    expected_internal_report_digest = _sha256(
        json.dumps(
            report_without_seal,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    )
    if internal_report_digest != expected_internal_report_digest:
        raise ReceiptValidationError("report internal content SHA-256 mismatch")
    validate_m_core_finite_amplitude_v01_report(
        report,
        perform_numerical_replay=perform_numerical_replay,
    )
    simulations = report.get("simulations")
    measurements = report.get("measurements")
    if type(simulations) is not list or type(measurements) is not list:
        raise ReceiptValidationError("report result collections must be exact lists")
    if any(type(row) is not dict for row in (*simulations, *measurements)):
        raise ReceiptValidationError("report result rows must be exact objects")
    simulation_error_count = sum(row.get("execution_status") == "ERROR" for row in simulations)
    measurement_error_count = sum(row.get("measurement_status") == "ERROR" for row in measurements)
    report_execution_complete = (
        report.get("status") == "DEVELOPMENT_COMPLETE"
        and simulation_error_count == 0
        and measurement_error_count == 0
    )
    result = _exact_object(
        root["result"],
        keys={
            "report_execution_complete",
            "report_file_sha256",
            "report_content_sha256",
            "status",
            "scheduled_simulation_count",
            "simulation_error_count",
            "scheduled_measurement_count",
            "measurement_error_count",
            "summary",
        },
        name="receipt.result",
    )
    if type(result["report_execution_complete"]) is not bool:
        raise ReceiptValidationError("receipt report completion flag must be exact boolean")
    for key in (
        "scheduled_simulation_count",
        "simulation_error_count",
        "scheduled_measurement_count",
        "measurement_error_count",
    ):
        _exact_int(result[key], name=f"receipt.result.{key}")
    _exact_digest(result["report_file_sha256"], name="result.report_file_sha256")
    _exact_digest(result["report_content_sha256"], name="result.report_content_sha256")
    expected_result = {
        "report_execution_complete": report_execution_complete,
        "report_file_sha256": _sha256(report_bytes),
        "report_content_sha256": internal_report_digest,
        "status": report.get("status"),
        "scheduled_simulation_count": len(simulations),
        "simulation_error_count": simulation_error_count,
        "scheduled_measurement_count": len(measurements),
        "measurement_error_count": measurement_error_count,
        "summary": report.get("summary"),
    }
    if result != expected_result:
        raise ReceiptValidationError("receipt result is not report-derived")

    recorded_receipt_digest = root["receipt_content_sha256"]
    _exact_digest(recorded_receipt_digest, name="receipt_content_sha256")
    body = dict(root)
    del body["receipt_content_sha256"]
    if recorded_receipt_digest != _sha256(_canonical_bytes(body)):
        raise ReceiptValidationError("receipt content SHA-256 mismatch")
    return receipt


def execute(
    *,
    output: Path,
    receipt: Path,
    source_archive_sha256: str,
    source_commit: str,
    source_tree: str,
    run_label: str,
    repeat_index: int,
) -> dict[str, Any]:
    """Execute once and retain report/receipt evidence even when incomplete."""

    run_identity = _validated_run_identity(
        source_archive_sha256=source_archive_sha256,
        source_commit=source_commit,
        source_tree=source_tree,
        run_label=run_label,
        repeat_index=repeat_index,
    )
    output = output.resolve()
    receipt = receipt.resolve()
    if output == receipt:
        raise ValueError("report and receipt paths must differ")
    if output.exists() or receipt.exists():
        raise FileExistsError("report and receipt outputs must both be new paths")

    runtime_record = _runtime_record()
    started = datetime.now(UTC)
    monotonic_start = time.perf_counter()
    report = run_m_core_finite_amplitude_development_v01()
    validate_m_core_finite_amplitude_v01_report(report)
    report_payload = _canonical_bytes(report)
    report_sha256 = _sha256(report_payload)
    finished = datetime.now(UTC)
    duration = time.perf_counter() - monotonic_start

    simulations = report["simulations"]
    measurements = report["measurements"]
    simulation_error_count = sum(row["execution_status"] == "ERROR" for row in simulations)
    measurement_error_count = sum(row["measurement_status"] == "ERROR" for row in measurements)
    report_execution_complete = (
        report["status"] == "DEVELOPMENT_COMPLETE"
        and simulation_error_count == 0
        and measurement_error_count == 0
    )
    receipt_body: dict[str, Any] = {
        "schema_version": _RECEIPT_SCHEMA_VERSION,
        "purpose": "m_core_road_traffic_development_compute_receipt",
        "scientific_scope": "uncalibrated_software_model_falsification_only",
        "empirical_evidence_claimed": False,
        "causal_effect_claimed": False,
        "publication_readiness_claimed": False,
        "integrity": {
            "self_hash_role": "accidental_corruption_detection_only",
            "external_authenticity_provided": False,
        },
        "run_identity": run_identity,
        "timing": {
            "model_and_validation_started_at_utc": started.isoformat().replace("+00:00", "Z"),
            "model_and_validation_finished_at_utc": finished.isoformat().replace("+00:00", "Z"),
            "model_and_validation_elapsed_seconds": duration,
        },
        "runtime": runtime_record,
        "result": {
            "report_execution_complete": report_execution_complete,
            "report_file_sha256": report_sha256,
            "report_content_sha256": report["report_content_sha256"],
            "status": report["status"],
            "scheduled_simulation_count": len(simulations),
            "simulation_error_count": simulation_error_count,
            "scheduled_measurement_count": len(measurements),
            "measurement_error_count": measurement_error_count,
            "summary": report["summary"],
        },
    }
    receipt_body["receipt_content_sha256"] = _sha256(_canonical_bytes(receipt_body))
    receipt_payload = _canonical_bytes(receipt_body)
    _exclusive_pair_write(output, report_payload, receipt, receipt_payload)
    return receipt_body


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--receipt", required=True, type=Path)
    parser.add_argument("--source-archive-sha256", required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--source-tree", required=True)
    parser.add_argument("--run-label", required=True, choices=tuple(_RUN_LABEL_REPEAT))
    parser.add_argument("--repeat-index", required=True, type=int)
    args = parser.parse_args(argv)
    try:
        receipt = execute(**vars(args))
    except Exception as exc:
        print(f"M-Core development execution failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    result = receipt["result"]
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    if result["report_execution_complete"] is not True:
        print(
            "M-Core development execution incomplete; retained report and receipt evidence",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

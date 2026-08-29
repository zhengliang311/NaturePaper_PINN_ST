#!/usr/bin/env python3
"""Write one immutable, non-authorizing T2 v0.6.1 eight-slot companion."""

from __future__ import annotations

import argparse
import atexit
import hashlib
import importlib.machinery
import os
import sys
import tempfile
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve(strict=True).parents[2]
SRC = ROOT / "src"
ROOT_PACKAGE_DIR = SRC / "cascade_pinn"
PACKAGE_DIR = ROOT_PACKAGE_DIR / "sumo"
_TRUSTED_MODULE_PATHS = {
    "cascade_pinn": ROOT_PACKAGE_DIR / "__init__.py",
    "cascade_pinn.sumo": PACKAGE_DIR / "__init__.py",
    "cascade_pinn.sumo.campaign_manifest_v05": PACKAGE_DIR / "campaign_manifest_v05.py",
    "cascade_pinn.sumo.eight_slot_companion_v06": (PACKAGE_DIR / "eight_slot_companion_v06.py"),
}
_TRUSTED_FULL_NAMES = tuple(_TRUSTED_MODULE_PATHS)
_PRELOADED_TRUSTED_MODULES = tuple(name for name in _TRUSTED_FULL_NAMES if name in sys.modules)


def _reject_competing_import_artifacts(
    *,
    package_dir: Path,
    module_names: tuple[str, ...],
) -> None:
    try:
        resolved = package_dir.resolve(strict=True)
    except (OSError, RuntimeError) as error:
        raise RuntimeError("trusted package directory cannot be resolved") from error
    if resolved != package_dir.absolute() or not resolved.is_dir():
        raise RuntimeError("trusted package directory is not exact")
    competing_suffixes = tuple(
        dict.fromkeys(
            (*importlib.machinery.EXTENSION_SUFFIXES, *importlib.machinery.BYTECODE_SUFFIXES)
        )
    )
    for module_name in module_names:
        expected = resolved / f"{module_name}.py"
        if expected.resolve(strict=True) != expected or not expected.is_file():
            raise RuntimeError(f"trusted source module is not exact: {module_name}")
        if (resolved / module_name).exists():
            raise RuntimeError(f"competing package directory exists: {module_name}")
        for suffix in competing_suffixes:
            if (resolved / f"{module_name}{suffix}").exists():
                raise RuntimeError(f"competing import artifact exists: {module_name}")


_reject_competing_import_artifacts(package_dir=ROOT_PACKAGE_DIR, module_names=("__init__",))
_reject_competing_import_artifacts(
    package_dir=PACKAGE_DIR,
    module_names=("__init__", "campaign_manifest_v05", "eight_slot_companion_v06"),
)
_IMPORT_CACHE_PREFIX = Path(tempfile.mkdtemp(prefix="cascade-pinn-companion-import-")).resolve(
    strict=True
)


def _cleanup_import_cache_prefix() -> None:
    try:
        _IMPORT_CACHE_PREFIX.rmdir()
    except OSError:
        return


atexit.register(_cleanup_import_cache_prefix)
sys.dont_write_bytecode = True
sys.pycache_prefix = str(_IMPORT_CACHE_PREFIX)
sys.path.insert(0, str(SRC))

from cascade_pinn.sumo import eight_slot_companion_v06 as _companion_module  # noqa: E402


def _verified_module_source_path(
    module: ModuleType,
    *,
    full_name: str,
    expected_path: Path,
) -> Path:
    try:
        imported = Path(module.__file__).resolve(strict=True)
        expected = expected_path.resolve(strict=True)
    except (OSError, RuntimeError, TypeError) as error:
        raise RuntimeError(f"trusted module path cannot be verified: {full_name}") from error
    if imported != expected:
        raise RuntimeError(f"trusted module imported outside repository src: {full_name}")
    return imported


_IMPORTED_MODULES: dict[str, ModuleType] = {}
for _full_name in _TRUSTED_FULL_NAMES:
    _module = sys.modules.get(_full_name)
    if type(_module) is not ModuleType:
        raise RuntimeError(f"trusted module is absent or has wrong type: {_full_name}")
    _IMPORTED_MODULES[_full_name] = _module
_IMPORTED_MODULE_PATHS = {
    name: _verified_module_source_path(
        module,
        full_name=name,
        expected_path=_TRUSTED_MODULE_PATHS[name],
    )
    for name, module in _IMPORTED_MODULES.items()
}
try:
    _IMPORT_CACHE_PREFIX.rmdir()
except OSError as error:  # pragma: no cover - dont_write_bytecode keeps it empty
    raise RuntimeError("isolated import-cache directory was not empty") from error
atexit.unregister(_cleanup_import_cache_prefix)

generate_eight_slot_companion_v06 = _companion_module.generate_eight_slot_companion_v06
verify_eight_slot_companion_v06 = _companion_module.verify_eight_slot_companion_v06
verify_local_source_commit_binding_v06 = _companion_module.verify_local_source_commit_binding_v06


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Expand the contract-pinned T2 v0.5 roster into 1,056 non-authorizing "
            "arm-by-method-by-environment companion slots."
        )
    )
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--t2-manifest", required=True, type=Path)
    parser.add_argument("--binding-plan", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser


def _require_isolated_mode() -> None:
    if not sys.flags.isolated:
        raise RuntimeError("companion generation requires Python isolated mode (-I)")
    if _PRELOADED_TRUSTED_MODULES:
        raise RuntimeError("trusted companion modules were loaded before source controls")
    if (
        not sys.dont_write_bytecode
        or sys.pycache_prefix != str(_IMPORT_CACHE_PREFIX)
        or _IMPORT_CACHE_PREFIX.exists()
    ):
        raise RuntimeError("trusted companion import-cache controls drifted")
    for full_name, module in _IMPORTED_MODULES.items():
        specification = module.__spec__
        if (
            specification is None
            or type(specification.origin) is not str
            or Path(specification.origin).resolve(strict=True) != _IMPORTED_MODULE_PATHS[full_name]
            or type(specification.loader) is not importlib.machinery.SourceFileLoader
        ):
            raise RuntimeError(f"trusted source loader cannot be established: {full_name}")
    _reject_competing_import_artifacts(
        package_dir=ROOT_PACKAGE_DIR,
        module_names=("__init__",),
    )
    _reject_competing_import_artifacts(
        package_dir=PACKAGE_DIR,
        module_names=("__init__", "campaign_manifest_v05", "eight_slot_companion_v06"),
    )


def main(argv: list[str] | None = None) -> int:
    _require_isolated_mode()
    args = _parser().parse_args(argv)
    source_commit = verify_local_source_commit_binding_v06(
        args.source_commit,
        repository_root=ROOT,
    )
    t2_manifest_raw = args.t2_manifest.resolve(strict=True).read_bytes()
    binding_plan_raw = args.binding_plan.resolve(strict=True).read_bytes()
    raw = generate_eight_slot_companion_v06(
        t2_manifest_raw=t2_manifest_raw,
        binding_plan_raw=binding_plan_raw,
        generator_source_commit=source_commit,
    )
    verify_local_source_commit_binding_v06(source_commit, repository_root=ROOT)
    verify_eight_slot_companion_v06(
        raw,
        t2_manifest_raw=t2_manifest_raw,
        binding_plan_raw=binding_plan_raw,
        expected_generator_source_commit=source_commit,
    )
    output = args.output.resolve(strict=False)
    descriptor = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o444)
    try:
        with os.fdopen(descriptor, "wb", closefd=True) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        raise
    print(f"bytes={len(raw)} sha256={hashlib.sha256(raw).hexdigest()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

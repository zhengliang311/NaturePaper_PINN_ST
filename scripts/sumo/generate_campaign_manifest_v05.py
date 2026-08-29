#!/usr/bin/env python3
"""Write one immutable, non-authorizing T2 v0.5 campaign roster."""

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
PACKAGE_DIR = SRC / "cascade_pinn" / "sumo"
_TRUSTED_MODULE_PATHS = {
    "cascade_pinn": ROOT_PACKAGE_DIR / "__init__.py",
    "cascade_pinn.sumo": PACKAGE_DIR / "__init__.py",
    "cascade_pinn.sumo.model": PACKAGE_DIR / "model.py",
    "cascade_pinn.sumo.mapping": PACKAGE_DIR / "mapping.py",
    "cascade_pinn.sumo.ledger": PACKAGE_DIR / "ledger.py",
    "cascade_pinn.sumo.campaign_manifest_v05": PACKAGE_DIR / "campaign_manifest_v05.py",
    "cascade_pinn.sumo.demand_v05": PACKAGE_DIR / "demand_v05.py",
    "cascade_pinn.sumo.route_xml_v05": PACKAGE_DIR / "route_xml_v05.py",
}
_TRUSTED_FULL_NAMES = tuple(_TRUSTED_MODULE_PATHS)
_PRELOADED_TRUSTED_MODULES = tuple(name for name in _TRUSTED_FULL_NAMES if name in sys.modules)


def _reject_competing_import_artifacts(
    *,
    package_dir: Path,
    module_names: tuple[str, ...],
) -> None:
    try:
        resolved_package = package_dir.resolve(strict=True)
    except (OSError, RuntimeError) as error:
        raise RuntimeError("trusted SUMO package directory cannot be resolved") from error
    if resolved_package != package_dir.absolute() or not resolved_package.is_dir():
        raise RuntimeError("trusted SUMO package directory must be an exact directory")
    competing_suffixes = tuple(
        dict.fromkeys(
            (
                *importlib.machinery.EXTENSION_SUFFIXES,
                *importlib.machinery.BYTECODE_SUFFIXES,
            )
        )
    )
    for module_name in module_names:
        expected = resolved_package / f"{module_name}.py"
        if expected.resolve(strict=True) != expected or not expected.is_file():
            raise RuntimeError(f"trusted source module is not an exact file: {module_name}")
        if (resolved_package / module_name).exists():
            raise RuntimeError(f"competing package directory exists for: {module_name}")
        for suffix in competing_suffixes:
            if (resolved_package / f"{module_name}{suffix}").exists():
                raise RuntimeError(f"competing import artifact exists for: {module_name}")


_reject_competing_import_artifacts(
    package_dir=ROOT_PACKAGE_DIR,
    module_names=("__init__",),
)
_reject_competing_import_artifacts(
    package_dir=PACKAGE_DIR,
    module_names=(
        "__init__",
        "model",
        "mapping",
        "ledger",
        "campaign_manifest_v05",
        "demand_v05",
        "route_xml_v05",
    ),
)
_IMPORT_CACHE_PREFIX = Path(tempfile.mkdtemp(prefix="cascade-pinn-campaign-import-")).resolve(
    strict=True
)


def _cleanup_import_cache_prefix() -> None:
    try:
        _IMPORT_CACHE_PREFIX.rmdir()
    except FileNotFoundError:
        return
    except OSError:
        return


atexit.register(_cleanup_import_cache_prefix)
sys.dont_write_bytecode = True
sys.pycache_prefix = str(_IMPORT_CACHE_PREFIX)
sys.path.insert(0, str(SRC))

from cascade_pinn.sumo import campaign_manifest_v05 as _campaign_module  # noqa: E402
from cascade_pinn.sumo import demand_v05 as _demand_module  # noqa: E402,F401
from cascade_pinn.sumo import route_xml_v05 as _route_xml_module  # noqa: E402,F401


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
        raise RuntimeError(f"trusted source module is absent or has the wrong type: {_full_name}")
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

generate_campaign_manifest_v05 = _campaign_module.generate_campaign_manifest_v05
verify_campaign_manifest_structure_v05 = _campaign_module.verify_campaign_manifest_structure_v05
verify_local_source_commit_binding = _campaign_module.verify_local_source_commit_binding


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Generate the complete 12-pair smoke and 120-pair frozen T2 v0.5 "
            "roster without importing or running SUMO."
        )
    )
    parser.add_argument(
        "--source-commit",
        required=True,
        help="clean lowercase 40-character Git commit to bind",
    )
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="new output path; an existing path is never overwritten",
    )
    return parser


def _require_isolated_mode() -> None:
    if not sys.flags.isolated:
        raise RuntimeError(
            "authority-bearing campaign generation requires Python isolated mode (-I)"
        )
    if _PRELOADED_TRUSTED_MODULES:
        raise RuntimeError("trusted campaign modules were loaded before CLI source controls")
    if (
        not sys.dont_write_bytecode
        or sys.pycache_prefix != str(_IMPORT_CACHE_PREFIX)
        or _IMPORT_CACHE_PREFIX.exists()
    ):
        raise RuntimeError("trusted campaign import cache controls drifted")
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
        module_names=(
            "__init__",
            "model",
            "mapping",
            "ledger",
            "campaign_manifest_v05",
            "demand_v05",
            "route_xml_v05",
        ),
    )


def main(argv: list[str] | None = None) -> int:
    _require_isolated_mode()
    args = _parser().parse_args(argv)
    source_commit = verify_local_source_commit_binding(
        args.source_commit,
        repository_root=ROOT,
    )
    raw = generate_campaign_manifest_v05(source_commit=source_commit)
    verify_local_source_commit_binding(
        source_commit,
        repository_root=ROOT,
    )
    verify_campaign_manifest_structure_v05(
        raw,
        expected_source_commit=source_commit,
    )
    output = args.output.resolve(strict=False)
    descriptor = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o444)
    try:
        with os.fdopen(descriptor, "wb", closefd=True) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        # The exclusive path is deliberately retained on write failure.  Silent
        # replacement or retry at the same path would weaken write-once semantics.
        raise
    print(f"bytes={len(raw)} sha256={hashlib.sha256(raw).hexdigest()} output={output.as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Build or validate the result-neutral M-Core v0.2 Phase-1 roster bundle.

This command never runs a road-traffic simulation.  Every emitted execution
row is held, unattempted, and unbound to a source archive, host, or runtime.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = ROOT / "src"
while os.fspath(SOURCE_ROOT) in sys.path:
    sys.path.remove(os.fspath(SOURCE_ROOT))
sys.path.insert(0, os.fspath(SOURCE_ROOT))

from cascade_pinn.mechanisms.m_core_phase1_roster_v02 import (  # noqa: E402
    M_CORE_PHASE1_ROSTER_V02_CONFIG_PATH,
    build_m_core_phase1_roster_bundle_v02,
    validate_m_core_phase1_roster_bundle_v02,
)


def execute(
    *,
    output_directory: str | Path,
    config_path: str | Path = M_CORE_PHASE1_ROSTER_V02_CONFIG_PATH,
    validate_only: bool = False,
) -> dict[str, Any]:
    """Build then validate a new bundle, or validate an existing one only."""

    if type(validate_only) is not bool:
        raise TypeError("validate_only must be an exact boolean")
    if validate_only:
        return validate_m_core_phase1_roster_bundle_v02(output_directory, config_path)
    build_m_core_phase1_roster_bundle_v02(output_directory, config_path)
    return validate_m_core_phase1_roster_bundle_v02(output_directory, config_path)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument(
        "--config",
        type=Path,
        default=M_CORE_PHASE1_ROSTER_V02_CONFIG_PATH,
    )
    parser.add_argument("--validate-only", action="store_true")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    manifest = execute(
        output_directory=arguments.output_dir,
        config_path=arguments.config,
        validate_only=arguments.validate_only,
    )
    print(
        json.dumps(
            manifest,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["execute", "main"]

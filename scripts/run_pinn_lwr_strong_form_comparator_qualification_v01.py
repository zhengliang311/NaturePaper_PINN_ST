from __future__ import annotations

import argparse
from pathlib import Path
import platform
import sys
from typing import Any


SERVER_ACK = "ACK_LINUX_SERVER_ONLY_PINN_LWR_STRONG_FORM_COMPARATOR_QUALIFICATION_V01"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run the server-only project-native LWR strong-form comparator qualification."
    )
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--source-contract", required=True, type=Path)
    parser.add_argument("--project-native-profile", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--device", required=True)
    parser.add_argument("--project-revision", required=True)
    parser.add_argument("--server-execution-ack", required=True)
    return parser


def _require_preimport_environment(
    ack: str,
    *,
    system: str | None = None,
    version_info: Any | None = None,
) -> None:
    observed_system = platform.system() if system is None else system
    observed_version = sys.version_info if version_info is None else version_info
    if observed_system != "Linux":
        raise RuntimeError("this qualification may run only on a declared Linux server")
    if ack != SERVER_ACK:
        raise RuntimeError(f"--server-execution-ack must equal {SERVER_ACK!r}")
    if not ((3, 11) <= tuple(observed_version[:2]) < (3, 14)):
        raise RuntimeError("Python must satisfy >=3.11,<3.14")


def _numeric_version_prefix(value: object, *, name: str) -> tuple[int, int]:
    text = str(value).split("+", 1)[0]
    pieces = text.split(".")
    try:
        return int(pieces[0]), int(pieces[1])
    except (IndexError, ValueError) as error:
        raise RuntimeError(f"cannot parse {name} version {value!r}") from error


def _require_numeric_runtime(numpy_module: Any, torch_module: Any) -> None:
    numpy_version = _numeric_version_prefix(numpy_module.__version__, name="NumPy")
    torch_version = _numeric_version_prefix(torch_module.__version__, name="Torch")
    if not ((2, 0) <= numpy_version < (3, 0)):
        raise RuntimeError("NumPy must satisfy >=2,<3")
    if not ((2, 6) <= torch_version < (3, 0)):
        raise RuntimeError("Torch must satisfy >=2.6,<3")
    if not bool(torch_module.cuda.is_available()):
        raise RuntimeError("CUDA must be available")


def main() -> int:
    args = _parser().parse_args()
    _require_preimport_environment(args.server_execution_ack)

    import numpy as np
    import torch

    _require_numeric_runtime(np, torch)

    from cascade_pinn.pinn_lwr_strong_form_comparator_qualification_v01 import (
        run_strong_comparator_qualification,
    )

    run_strong_comparator_qualification(
        config_path=args.config,
        source_contract_path=args.source_contract,
        project_native_profile_path=args.project_native_profile,
        output_dir=args.output_dir,
        device_text=args.device,
        project_revision=args.project_revision,
        numpy_module=np,
        torch_module=torch,
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"{type(error).__name__}: {error}", file=sys.stderr)
        raise

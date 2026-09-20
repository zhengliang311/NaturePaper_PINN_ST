"""Run the bounded triangular-LWR WE-PINN source-parity preflight."""

from __future__ import annotations

import argparse
from pathlib import Path
import platform
import sys


SERVER_ACK = "RUN_PINN_LWR_WEPINN_SOURCE_PARITY_PREFLIGHT_ON_DECLARED_LINUX_SERVER"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--upstream-root", type=Path, required=True)
    parser.add_argument("--device", default="cuda:0")
    parser.add_argument("--server-execution-ack", required=True)
    return parser


def _require_server_ack(args: argparse.Namespace) -> None:
    if platform.system() != "Linux":
        raise RuntimeError("source-parity optimization is restricted to a Linux server")
    if args.server_execution_ack != SERVER_ACK:
        raise RuntimeError(f"--server-execution-ack must equal {SERVER_ACK!r}")


def main() -> int:
    args = _parser().parse_args()
    _require_server_ack(args)

    # No project config/output access, torch import, or upstream import occurs
    # before the two server-execution conditions above have passed.
    sys.dont_write_bytecode = True
    root = Path(__file__).resolve().parents[1]
    source_root = str(root / "src")
    if source_root not in sys.path:
        sys.path.insert(0, source_root)
    from cascade_pinn.pinn_lwr_wepinn_source_parity_preflight_v01 import (
        run_source_parity_preflight,
    )

    run_source_parity_preflight(
        config_path=args.config,
        output_dir=args.output_dir,
        upstream_root=args.upstream_root,
        device_text=args.device,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

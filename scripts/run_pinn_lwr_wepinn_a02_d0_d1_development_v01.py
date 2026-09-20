from __future__ import annotations

import argparse
from pathlib import Path
import platform
import sys


SERVER_ACK = "RUN_PINN_LWR_WEPINN_A02_D0_D1_DEVELOPMENT_ON_DECLARED_LINUX_SERVER"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run the server-only A02 D0 two-arm collapse diagnostic."
    )
    parser.add_argument("--experiment-config", required=True, type=Path)
    parser.add_argument("--stage-a-config", required=True, type=Path)
    parser.add_argument("--source-contract", required=True, type=Path)
    parser.add_argument("--preflight-summary", required=True, type=Path)
    parser.add_argument("--upstream-root", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--device", required=True)
    parser.add_argument("--project-revision", required=True)
    parser.add_argument("--server-execution-ack", required=True)
    return parser


def _require_server_ack(args: argparse.Namespace) -> None:
    if platform.system() != "Linux":
        raise RuntimeError("this diagnostic may run only on a declared Linux server")
    if args.server_execution_ack != SERVER_ACK:
        raise RuntimeError(f"--server-execution-ack must equal {SERVER_ACK!r}")


def main() -> int:
    args = _parser().parse_args()
    _require_server_ack(args)

    from cascade_pinn.pinn_lwr_wepinn_a02_d0_d1_development_v01 import (
        run_a02_d0_d1_development,
    )

    run_a02_d0_d1_development(
        experiment_config_path=args.experiment_config,
        stage_a_config_path=args.stage_a_config,
        source_contract_path=args.source_contract,
        preflight_summary_path=args.preflight_summary,
        output_dir=args.output_dir,
        upstream_root=args.upstream_root,
        device_text=args.device,
        project_revision=args.project_revision,
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"{type(error).__name__}: {error}", file=sys.stderr)
        raise

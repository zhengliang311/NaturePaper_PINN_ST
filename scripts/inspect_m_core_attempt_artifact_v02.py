"""Validate a worker artifact on its compute server and return a compact summary.

The arrays and full logs stay on the server. Exit status is 0 for a validated
SUCCESS record, 1 for a validated FAILED record, and 2 for unreadable, incomplete
or inconsistent artifacts. This command inspects worker files, not receiver
completion, and performs no traffic simulation.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

SOURCE_ROOT = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SOURCE_ROOT))

from cascade_pinn.mechanisms import m_core_v02_attempt_artifact as codec  # noqa: E402

TEXT_LIMIT = 512


def _short_text(value: str) -> str:
    return value if len(value) <= TEXT_LIMIT else value[:TEXT_LIMIT] + "..."


def inspect_attempt(
    directory: Path, *, expected_attempt_identity: str | None = None
) -> dict[str, object]:
    """Reconstruct and validate locally; return metadata without numerical arrays."""
    decoded = codec.read_m_core_v02_attempt_artifact_directory(directory.absolute())
    record = decoded.record
    identity = record.attempt_identity
    if (
        expected_attempt_identity is not None
        and identity.content_sha256 != expected_attempt_identity
    ):
        raise ValueError("worker artifact belongs to a different expected attempt")
    failure = record.failure_evidence
    return {
        "artifact_validation": "PASS",
        "evidence_level": "WORKER_ARTIFACT",
        "model_status": record.status.value,
        "execution_scope": record.execution_scope,
        "execution_authorized": record.execution_authorized,
        "attempt_identity_sha256": identity.content_sha256,
        "attempt_id": _short_text(identity.attempt_id),
        "semantic_sha256": record.semantic_identity.content_sha256,
        "host_role": _short_text(identity.host_role),
        "source_snapshot_id": _short_text(identity.source_snapshot_id),
        "runtime_stack_id": _short_text(identity.runtime_stack_id),
        "completed_stage_ids": list(record.completed_stage_ids),
        "stdout_bytes": len(decoded.stdout),
        "stderr_bytes": len(decoded.stderr),
        "traceback_bytes": len(decoded.failure_traceback_utf8 or b""),
        "failure": (
            None
            if failure is None
            else {
                "failure_class": failure.failure_class.value,
                "failed_stage_id": failure.failed_stage_id,
                "exception_type": _short_text(failure.exception_type_id),
                "message": _short_text(failure.exception_message),
                "message_truncated": len(failure.exception_message) > TEXT_LIMIT,
            }
        ),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="worker artifact directory on this server")
    parser.add_argument(
        "--expected-attempt-identity", help="expected PRE_RESULT attempt digest from the job record"
    )
    arguments = parser.parse_args(argv)
    try:
        summary = inspect_attempt(
            arguments.directory, expected_attempt_identity=arguments.expected_attempt_identity
        )
    except Exception as exc:
        print(
            json.dumps(
                {
                    "artifact_validation": "FAIL",
                    "evidence_level": "WORKER_ARTIFACT",
                    "error_type": type(exc).__name__,
                    "message": _short_text(str(exc)),
                },
                separators=(",", ":"),
            )
        )
        return 2
    print(json.dumps(summary, separators=(",", ":")))
    return 0 if summary["model_status"] == "SUCCESS" else 1


if __name__ == "__main__":
    raise SystemExit(main())

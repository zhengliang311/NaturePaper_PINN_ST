from __future__ import annotations

import hashlib
import json
import stat
import zipfile
from pathlib import Path

import pytest

import scripts.run_m_core_host_roster_v01 as roster
import scripts.verify_m_core_dual_cpu_evidence_v01 as receiver

_VERIFY_SCRIPT = """\
from __future__ import annotations
import os
import sys
from pathlib import Path

state = os.environ.get("FAKE_VERIFY_STATE")
count = 1
if state:
    path = Path(state)
    count = int(path.read_text(encoding="ascii")) + 1 if path.exists() else 1
    path.write_text(str(count), encoding="ascii")
if os.environ.get("FAKE_VERIFY_EXIT"):
    raise SystemExit(int(os.environ["FAKE_VERIFY_EXIT"]))
if os.environ.get("FAKE_POSTFLIGHT_EXIT") and count == 2:
    raise SystemExit(int(os.environ["FAKE_POSTFLIGHT_EXIT"]))
print("verified fake source")
"""

_RUNNER_SCRIPT = """\
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--output", required=True, type=Path)
parser.add_argument("--receipt", required=True, type=Path)
parser.add_argument("--source-archive-sha256", required=True)
parser.add_argument("--source-commit", required=True)
parser.add_argument("--source-tree", required=True)
parser.add_argument("--run-label", required=True)
parser.add_argument("--repeat-index", required=True, type=int)
args = parser.parse_args()
args.output.parent.mkdir(parents=True, exist_ok=True)
report = {"status": "DEVELOPMENT_COMPLETE", "run_label": args.run_label}
args.output.write_text(json.dumps(report, sort_keys=True) + "\\n", encoding="utf-8")
receipt = {
    "run_label": args.run_label,
    "repeat_index": args.repeat_index,
    "source_archive_sha256": args.source_archive_sha256,
}
if os.environ.get("FAKE_OMIT_RECEIPT_LABEL") != args.run_label:
    args.receipt.write_text(json.dumps(receipt, sort_keys=True) + "\\n", encoding="utf-8")
print(args.run_label)
if os.environ.get("FAKE_WRITE_SOURCE_EXTRA") and args.repeat_index == 1:
    (Path(__file__).resolve().parents[1] / "unexpected-runtime-file.txt").write_text(
        "unexpected", encoding="utf-8"
    )
if os.environ.get("FAKE_FAIL_LABEL") == args.run_label:
    raise SystemExit(7)
"""


def _write_source(root: Path) -> None:
    scripts = root / "scripts"
    scripts.mkdir(parents=True)
    (scripts / "verify_checksums.py").write_text(_VERIFY_SCRIPT, encoding="utf-8")
    (scripts / "run_m_core_finite_amplitude_v01.py").write_text(_RUNNER_SCRIPT, encoding="utf-8")
    (root / "checksums.sha256").write_text("fixture-only\n", encoding="utf-8")


def _zip_source(source: Path, archive: Path) -> str:
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as handle:
        directory = zipfile.ZipInfo("scripts/")
        directory.create_system = 3
        directory.external_attr = (stat.S_IFDIR | 0o755) << 16
        handle.writestr(directory, b"")
        for path in sorted(item for item in source.rglob("*") if item.is_file()):
            relative = path.relative_to(source).as_posix()
            info = zipfile.ZipInfo(relative)
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            handle.writestr(info, path.read_bytes())
    return hashlib.sha256(archive.read_bytes()).hexdigest()


def _fixture(tmp_path: Path) -> tuple[Path, Path, str, Path]:
    source = tmp_path / "source"
    source.mkdir()
    _write_source(source)
    archive = tmp_path / "source.zip"
    digest = _zip_source(source, archive)
    return source, archive, digest, tmp_path / "evidence"


def _execute(
    source: Path,
    archive: Path,
    digest: str,
    evidence: Path,
    *,
    host_role: str = "cpu1",
) -> tuple[dict, bool]:
    return roster.execute_host_roster(
        host_role=host_role,
        source_root=source,
        evidence_root=evidence,
        source_archive=archive,
        source_archive_sha256=digest,
        source_commit="c" * 40,
        source_tree="d" * 40,
    )


def test_happy_path_retains_two_runs_pre_postflight_and_exact_inventory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source, archive, digest, evidence = _fixture(tmp_path)
    state = tmp_path / "verify-state.txt"
    monkeypatch.setenv("FAKE_VERIFY_STATE", str(state))

    manifest, success = _execute(source, archive, digest, evidence)

    assert success is True
    assert manifest["status"] == "COMPLETE_ZERO_EXIT"
    assert [row["run_label"] for row in manifest["runs"]] == ["cpu1_r1", "cpu1_r2"]
    assert [row["repeat_index"] for row in manifest["runs"]] == [1, 2]
    assert manifest["checksum_preflight"]["exit_code"] == 0
    assert manifest["checksum_postflight"]["exit_code"] == 0
    expected_checksum_inputs = {
        name: manifest["source_tools"][name] for name in ("checksum_manifest", "checksum_verifier")
    }
    for phase in ("checksum_preflight", "checksum_postflight"):
        assert manifest[phase]["input_state_before"] == expected_checksum_inputs
        assert manifest[phase]["input_state_after"] == expected_checksum_inputs
    assert state.read_text(encoding="ascii") == "2"
    stored = json.loads((evidence / "host_manifest.json").read_text(encoding="utf-8"))
    assert stored == manifest
    body = dict(stored)
    seal = body.pop("manifest_content_sha256")
    assert seal == hashlib.sha256(roster._canonical_bytes(body)).hexdigest()
    inventory = {row["relative_path"]: row for row in stored["artifact_inventory"]}
    actual = {
        path.relative_to(evidence).as_posix()
        for path in evidence.rglob("*")
        if path.is_file() and path.name != "host_manifest.json"
    }
    assert set(inventory) == actual
    for relative, row in inventory.items():
        payload = (evidence / relative).read_bytes()
        assert row["byte_count"] == len(payload)
        assert row["sha256"] == hashlib.sha256(payload).hexdigest()
    assert manifest["child_environment"]["fixed_values"] == {
        "MKL_NUM_THREADS": "1",
        "NUMEXPR_NUM_THREADS": "1",
        "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "PYTHONHASHSEED": "0",
        "PYTHONNOUSERSITE": "1",
    }


def test_receiver_accepts_the_host_wrapper_schema(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source, archive, digest, evidence = _fixture(tmp_path)
    manifest, success = _execute(source, archive, digest, evidence)
    assert success is True

    member_rows, regular_members = roster._archive_members(archive.read_bytes())
    origin = receiver._Origin(
        document_small={},
        record_bytes=b"fixture",
        record_sha256="a" * 64,
        archive_sha256=digest,
        archive_size=archive.stat().st_size,
        source_commit="c" * 40,
        source_tree="d" * 40,
        regular_members=regular_members,
        all_members={
            row["relative_path"]: (row["kind"], row["byte_count"], row["sha256"])
            for row in member_rows
        },
        archive_member_count=len(member_rows),
    )

    def valid_fixture_receipt(
        receipt_bytes,
        report_bytes,
        *,
        expected_run_identity,
        perform_numerical_replay,
    ):
        assert receipt_bytes and expected_run_identity["source_archive_sha256"] == digest
        assert perform_numerical_replay is False
        return {
            "receipt_content_sha256": "b" * 64,
            "runtime": {
                "environment": {
                    "MKL_NUM_THREADS": "1",
                    "NUMEXPR_NUM_THREADS": "1",
                    "OMP_NUM_THREADS": "1",
                    "OPENBLAS_NUM_THREADS": "1",
                    "PYTHONHASHSEED": "0",
                    "PYTHONHOME": None,
                    "PYTHONNOUSERSITE": "1",
                    "PYTHONPATH": None,
                },
                "imported_modules": {"numpy": {"version": "2.3.3"}},
                "python": {"version": "3.13.13"},
                "sys_flags": [
                    {"name": "dont_write_bytecode", "value": 1},
                    {"name": "hash_randomization", "value": 0},
                    {"name": "no_user_site", "value": 1},
                ],
                "user_site": {"enabled": False},
            },
            "result": {
                "report_execution_complete": True,
                "report_file_sha256": hashlib.sha256(report_bytes).hexdigest(),
                "report_content_sha256": "c" * 64,
                "status": "DEVELOPMENT_COMPLETE",
                "scheduled_simulation_count": 0,
                "simulation_error_count": 0,
                "scheduled_measurement_count": 0,
                "measurement_error_count": 0,
                "summary": {},
            },
        }

    monkeypatch.setattr(
        receiver.campaign_runner,
        "validate_receipt_bytes",
        valid_fixture_receipt,
    )

    observed = receiver._validate_host(evidence, host_role="cpu1", origin=origin)

    assert observed.role == "cpu1"
    assert [run.run_label for run in observed.runs] == ["cpu1_r1", "cpu1_r2"]
    assert all(run.complete for run in observed.runs)
    assert manifest["decision_inputs"]["preflight_passed"] is True

    manifest["runs"][0]["repeat_index"] = True
    body = dict(manifest)
    body.pop("manifest_content_sha256")
    manifest["manifest_content_sha256"] = hashlib.sha256(roster._canonical_bytes(body)).hexdigest()
    (evidence / "host_manifest.json").write_bytes(roster._canonical_bytes(manifest))
    with pytest.raises(receiver.EvidenceValidationError, match="fixed run identity"):
        receiver._validate_host(evidence, host_role="cpu1", origin=origin)


@pytest.mark.parametrize("mismatch", ["digest", "extra", "changed"])
def test_archive_or_extracted_tree_mismatch_blocks_both_runs(tmp_path: Path, mismatch: str) -> None:
    source, archive, digest, evidence = _fixture(tmp_path)
    if mismatch == "digest":
        digest = "e" * 64
    elif mismatch == "extra":
        (source / "extra.txt").write_text("extra", encoding="utf-8")
    else:
        (source / "checksums.sha256").write_text("changed\n", encoding="utf-8")

    manifest, success = _execute(source, archive, digest, evidence)

    assert success is False
    assert manifest["runs"] == []
    assert manifest["checksum_preflight"] is None
    assert manifest["checksum_postflight"] is None
    assert not (evidence / "runs").exists()


def test_archive_digest_and_members_come_from_one_byte_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source, archive, digest, evidence = _fixture(tmp_path)
    observed_payload = archive.read_bytes()
    parse_snapshot = roster._archive_members

    def replace_path_after_snapshot(payload: bytes):
        assert payload == observed_payload
        archive.write_bytes(b"concurrent replacement after the accepted read")
        return parse_snapshot(payload)

    monkeypatch.setattr(roster, "_archive_members", replace_path_after_snapshot)

    manifest, success = _execute(source, archive, digest, evidence)

    assert success is True
    observation = manifest["source_archive_observation"]
    assert observation["observed_archive_byte_count"] == len(observed_payload)
    assert observation["observed_archive_sha256"] == digest


def test_failed_preflight_prevents_runs_and_postflight(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source, archive, digest, evidence = _fixture(tmp_path)
    monkeypatch.setenv("FAKE_VERIFY_EXIT", "9")

    manifest, success = _execute(source, archive, digest, evidence)

    assert success is False
    assert manifest["checksum_preflight"]["exit_code"] == 9
    assert manifest["runs"] == []
    assert manifest["checksum_postflight"] is None
    assert (evidence / "checksums" / "preflight.stderr.bin").exists()


def test_changed_checksum_input_observation_blocks_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source, archive, digest, evidence = _fixture(tmp_path)
    observe = roster._input_observations
    calls = 0

    def changed_after(paths, *, root):
        nonlocal calls
        calls += 1
        result = observe(paths, root=root)
        if calls == 2:
            result["checksum_verifier"] = dict(result["checksum_verifier"])
            result["checksum_verifier"]["sha256"] = "f" * 64
        return result

    monkeypatch.setattr(roster, "_input_observations", changed_after)

    manifest, success = _execute(source, archive, digest, evidence)

    assert success is False
    assert manifest["decision_inputs"]["preflight_passed"] is False
    assert manifest["runs"] == []
    assert manifest["checksum_postflight"] is None


def test_repeat_one_failure_is_retained_and_repeat_two_and_postflight_still_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source, archive, digest, evidence = _fixture(tmp_path)
    monkeypatch.setenv("FAKE_FAIL_LABEL", "cpu1_r1")

    manifest, success = _execute(source, archive, digest, evidence)

    assert success is False
    assert [row["process"]["exit_code"] for row in manifest["runs"]] == [7, 0]
    assert manifest["checksum_postflight"]["exit_code"] == 0
    assert (evidence / "runs" / "r1" / "m_core_v01_cpu1_r1.report.json").exists()
    assert (evidence / "runs" / "r2" / "m_core_v01_cpu1_r2.report.json").exists()


def test_postflight_failure_is_retained_and_makes_host_incomplete(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source, archive, digest, evidence = _fixture(tmp_path)
    monkeypatch.setenv("FAKE_VERIFY_STATE", str(tmp_path / "verify-state.txt"))
    monkeypatch.setenv("FAKE_POSTFLIGHT_EXIT", "11")

    manifest, success = _execute(source, archive, digest, evidence, host_role="cpu2")

    assert success is False
    assert [row["run_label"] for row in manifest["runs"]] == ["cpu2_r1", "cpu2_r2"]
    assert all(row["process"]["exit_code"] == 0 for row in manifest["runs"])
    assert manifest["checksum_postflight"]["exit_code"] == 11


def test_post_execution_source_tree_extra_file_makes_host_incomplete(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source, archive, digest, evidence = _fixture(tmp_path)
    monkeypatch.setenv("FAKE_WRITE_SOURCE_EXTRA", "1")

    manifest, success = _execute(source, archive, digest, evidence)

    assert success is False
    assert all(row["process"]["exit_code"] == 0 for row in manifest["runs"])
    assert manifest["checksum_postflight"]["exit_code"] == 0
    assert manifest["post_execution_source_tree"] == {
        "status": "FAIL",
        "regular_file_count": 4,
        "matches_received_archive": False,
    }


def test_zero_exit_with_missing_receipt_is_not_complete(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source, archive, digest, evidence = _fixture(tmp_path)
    monkeypatch.setenv("FAKE_OMIT_RECEIPT_LABEL", "cpu1_r1")

    manifest, success = _execute(source, archive, digest, evidence)

    assert success is False
    assert all(row["process"]["exit_code"] == 0 for row in manifest["runs"])
    assert manifest["decision_inputs"]["all_report_and_receipt_files_present"] is False
    assert manifest["runs"][0]["process"]["output_state"]["receipt"] == {"state": "MISSING"}


def test_existing_evidence_root_is_never_reused(tmp_path: Path) -> None:
    source, archive, digest, evidence = _fixture(tmp_path)
    evidence.mkdir()
    marker = evidence / "keep.txt"
    marker.write_text("keep", encoding="utf-8")

    with pytest.raises(FileExistsError):
        _execute(source, archive, digest, evidence)

    assert marker.read_text(encoding="utf-8") == "keep"

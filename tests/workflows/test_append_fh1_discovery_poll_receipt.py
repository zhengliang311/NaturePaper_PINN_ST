from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from cascade_pinn.evaluation import fh1_discovery_poll_ledger as ledger
from scripts import append_fh1_discovery_poll_receipt as appender

BASE = datetime(2020, 9, 1, 0, 0, tzinfo=UTC)


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        + b"\n"
    )


def _time(value: datetime) -> str:
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _metadata(sequence: int, *, status: str = "SUCCESS_ROWS") -> dict[str, object]:
    started = BASE + timedelta(minutes=3 * sequence)
    fields: dict[str, dict[str, object]] = {
        "SUCCESS_ROWS": {
            "failure_detail_sha256": None,
            "http_status_code": 200,
            "page_count": 1,
            "pagination_complete": True,
            "row_count": 1,
            "schema_conformance": "CONFORMS",
        },
        "SUCCESS_ZERO": {
            "failure_detail_sha256": None,
            "http_status_code": 200,
            "page_count": 1,
            "pagination_complete": True,
            "row_count": 0,
            "schema_conformance": "CONFORMS",
        },
        "OUTAGE": {
            "failure_detail_sha256": "9" * 64,
            "http_status_code": None,
            "page_count": 0,
            "pagination_complete": False,
            "row_count": 0,
            "schema_conformance": "UNKNOWN",
        },
    }
    return {
        "city_id": "new_york_city",
        "clock_provenance_sha256": "5" * 64,
        "completed_at": _time(started + timedelta(minutes=1)),
        "ledger_id": "ny511.discovery",
        "parser_sha256": "4" * 64,
        "poll_interval_sha256": "2" * 64,
        "query_sha256": "1" * 64,
        "requested_window_sha256": f"{sequence + 10:064x}",
        "retrieved_at": _time(started + timedelta(minutes=2)),
        "source_id": "ny511.events",
        "source_registration_sha256": "7" * 64,
        "source_schema_sha256": "3" * 64,
        "source_updated_at": _time(started - timedelta(minutes=1)),
        "started_at": _time(started),
        "status": status,
        **fields[status],
    }


def _identity_bytes() -> bytes:
    return appender.build_expected_discovery_poll_identity_bytes(
        city_id="new_york_city",
        ledger_id="ny511.discovery",
        poll_interval_sha256="2" * 64,
        query_sha256="1" * 64,
        source_id="ny511.events",
        source_registration_sha256="7" * 64,
    )


def _inputs(
    tmp_path: Path,
    sequence: int = 0,
) -> tuple[Path, Path, Path, Path, Path, Path]:
    ledger_path = tmp_path / "polls.jsonl"
    response_path = tmp_path / "response.raw"
    metadata_path = tmp_path / "metadata.json"
    expected_manifest_path = tmp_path / "generation-0000.manifest.json"
    expected_identity_path = tmp_path / "expected-identity.json"
    new_manifest_path = tmp_path / "generation-0001.manifest.json"
    transport_manifest_path = tmp_path / "transport-manifest.json"
    response_path.write_bytes(f'{{"sequence":{sequence}}}\n'.encode())
    metadata_path.write_bytes(_canonical(_metadata(sequence)))
    expected_manifest_path.write_bytes(
        ledger.build_discovery_poll_ledger_manifest(b"").canonical_json_bytes()
    )
    expected_identity_path.write_bytes(_identity_bytes())
    transport_manifest_path.write_bytes(
        _canonical(
            {
                "pages": [
                    {
                        "body_byte_count": response_path.stat().st_size,
                        "body_sha256": hashlib.sha256(response_path.read_bytes()).hexdigest(),
                        "cursor_in": None,
                        "cursor_out": None,
                        "page_index": 0,
                        "received_at": "2020-09-01T00:02:00.000000Z",
                        "request_sha256": "9" * 64,
                        "selected_headers": {"Date": "retained-in-external-schema"},
                        "status_code": 200,
                    }
                ]
            }
        )
    )
    return (
        ledger_path,
        response_path,
        metadata_path,
        expected_manifest_path,
        expected_identity_path,
        new_manifest_path,
    )


def _append(
    *,
    ledger_path: Path,
    response_path: Path,
    metadata_path: Path,
    expected_manifest_path: Path,
    expected_identity_path: Path,
    new_manifest_path: Path,
    transport_manifest_path: Path | None = None,
) -> bytes:
    transport_manifest_path = (
        response_path.parent / "transport-manifest.json"
        if transport_manifest_path is None
        else transport_manifest_path
    )
    return appender.append_local_discovery_poll_receipt(
        ledger_path=ledger_path,
        response_path=response_path,
        metadata_path=metadata_path,
        transport_manifest_path=transport_manifest_path,
        expected_manifest_path=expected_manifest_path,
        expected_identity_path=expected_identity_path,
        new_manifest_path=new_manifest_path,
    )


def _append_first(tmp_path: Path) -> tuple[tuple[Path, ...], bytes]:
    paths = _inputs(tmp_path)
    manifest_raw = _append(
        ledger_path=paths[0],
        response_path=paths[1],
        metadata_path=paths[2],
        expected_manifest_path=paths[3],
        expected_identity_path=paths[4],
        new_manifest_path=paths[5],
    )
    return paths, manifest_raw


def _assert_pair(ledger_path: Path, manifest_path: Path, *, count: int) -> None:
    manifest = ledger.load_discovery_poll_ledger_manifest(manifest_path.read_bytes())
    receipts = ledger.validate_discovery_poll_ledger_jsonl(
        ledger_path.read_bytes() if ledger_path.exists() else b"",
        expected_manifest=manifest,
    )
    assert len(receipts) == count


def test_first_append_requires_empty_anchor_and_identity_then_publishes_recoverable_pair(
    tmp_path: Path,
) -> None:
    paths, returned = _append_first(tmp_path)
    ledger_path, response_path, _metadata_path, old_manifest, _identity, new_manifest = paths
    assert new_manifest.read_bytes() == returned
    _assert_pair(ledger_path, new_manifest, count=1)
    empty_anchor = ledger.load_discovery_poll_ledger_manifest(old_manifest.read_bytes())
    assert ledger.validate_discovery_poll_ledger_jsonl(
        b"", expected_manifest=empty_anchor
    ) == ()
    receipt = ledger.load_unanchored_discovery_poll_ledger_jsonl(ledger_path.read_bytes())[0]
    ledger.validate_discovery_poll_raw_response(receipt, response_path.read_bytes())
    assert receipt.requested_window_sha256 == _metadata(0)["requested_window_sha256"]
    assert receipt.transport_manifest_sha256 == hashlib.sha256(
        (tmp_path / "transport-manifest.json").read_bytes()
    ).hexdigest()
    assert receipt.ledger_observed_at >= receipt.retrieved_at


def test_second_append_replays_prior_pair_and_changes_per_attempt_window_binding(
    tmp_path: Path,
) -> None:
    paths, _first = _append_first(tmp_path)
    ledger_path, response_path, metadata_path, _old, identity_path, first_manifest = paths
    second_manifest = tmp_path / "generation-0002.manifest.json"
    response_path.write_bytes(b"[]\n")
    metadata_path.write_bytes(_canonical(_metadata(1, status="SUCCESS_ZERO")))
    _append(
        ledger_path=ledger_path,
        response_path=response_path,
        metadata_path=metadata_path,
        expected_manifest_path=first_manifest,
        expected_identity_path=identity_path,
        new_manifest_path=second_manifest,
    )
    _assert_pair(ledger_path, second_manifest, count=2)
    receipts = ledger.load_unanchored_discovery_poll_ledger_jsonl(ledger_path.read_bytes())
    assert receipts[1].previous_receipt_sha256 == receipts[0].receipt_sha256
    assert receipts[0].requested_window_sha256 != receipts[1].requested_window_sha256


def test_first_metadata_cannot_self_define_a_different_expected_identity(tmp_path: Path) -> None:
    paths = _inputs(tmp_path)
    value = _metadata(0)
    value["city_id"] = "other_city"
    paths[2].write_bytes(_canonical(value))
    with pytest.raises(appender.AppendDiscoveryPollReceiptError, match="expected identity"):
        _append(
            ledger_path=paths[0],
            response_path=paths[1],
            metadata_path=paths[2],
            expected_manifest_path=paths[3],
            expected_identity_path=paths[4],
            new_manifest_path=paths[5],
        )
    _assert_pair(paths[0], paths[3], count=0)
    assert not paths[5].exists()


def test_metadata_cannot_supply_or_override_transport_manifest_digest(tmp_path: Path) -> None:
    paths = _inputs(tmp_path)
    value = _metadata(0)
    value["transport_manifest_sha256"] = "f" * 64
    paths[2].write_bytes(_canonical(value))
    with pytest.raises(appender.AppendDiscoveryPollReceiptError, match="metadata"):
        _append(
            ledger_path=paths[0], response_path=paths[1], metadata_path=paths[2],
            expected_manifest_path=paths[3], expected_identity_path=paths[4],
            new_manifest_path=paths[5],
        )
    _assert_pair(paths[0], paths[3], count=0)
    assert not paths[5].exists()


def test_corrupted_current_anchor_fails_before_new_generation(tmp_path: Path) -> None:
    paths, _first = _append_first(tmp_path)
    before = paths[0].read_bytes()
    paths[5].write_bytes(paths[5].read_bytes().replace(b'"receipt_count":1', b'"receipt_count":0'))
    next_manifest = tmp_path / "generation-0002.manifest.json"
    with pytest.raises(appender.AppendDiscoveryPollReceiptError, match="manifest|anchor"):
        _append(
            ledger_path=paths[0],
            response_path=paths[1],
            metadata_path=paths[2],
            expected_manifest_path=paths[5],
            expected_identity_path=paths[4],
            new_manifest_path=next_manifest,
        )
    assert paths[0].read_bytes() == before
    assert not next_manifest.exists()


@pytest.mark.parametrize("mutation", ["noncanonical", "duplicate", "nan", "contradiction"])
def test_invalid_metadata_never_changes_old_anchored_generation(
    tmp_path: Path,
    mutation: str,
) -> None:
    paths, _first = _append_first(tmp_path)
    before = paths[0].read_bytes()
    value = _metadata(1)
    if mutation == "noncanonical":
        paths[2].write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    elif mutation == "duplicate":
        paths[2].write_bytes(b'{"status":"SUCCESS_ROWS","status":"SUCCESS_ZERO"}\n')
    elif mutation == "nan":
        paths[2].write_bytes(b'{"row_count":NaN}\n')
    else:
        value["row_count"] = 0
        paths[2].write_bytes(_canonical(value))
    next_manifest = tmp_path / "generation-0002.manifest.json"
    with pytest.raises(appender.AppendDiscoveryPollReceiptError):
        _append(
            ledger_path=paths[0],
            response_path=paths[1],
            metadata_path=paths[2],
            expected_manifest_path=paths[5],
            expected_identity_path=paths[4],
            new_manifest_path=next_manifest,
        )
    assert paths[0].read_bytes() == before
    _assert_pair(paths[0], paths[5], count=1)
    assert not next_manifest.exists()


def _prepare_second(tmp_path: Path) -> tuple[tuple[Path, ...], Path, bytes]:
    paths, _first = _append_first(tmp_path)
    paths[1].write_bytes(b"[]\n")
    paths[2].write_bytes(_canonical(_metadata(1, status="SUCCESS_ZERO")))
    next_manifest = tmp_path / "generation-0002.manifest.json"
    return paths, next_manifest, paths[0].read_bytes()


def test_new_manifest_create_failure_preserves_old_pair(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths, next_manifest, before = _prepare_second(tmp_path)
    original_open = appender.os.open

    def fail_open(path: object, flags: int, *args: object) -> int:
        if appender._path_key(Path(path)) == appender._path_key(next_manifest):
            raise OSError("injected manifest create failure")
        return original_open(path, flags, *args)

    monkeypatch.setattr(appender.os, "open", fail_open)
    with pytest.raises(appender.AppendDiscoveryPollReceiptError, match="manifest publication"):
        _append(
            ledger_path=paths[0], response_path=paths[1], metadata_path=paths[2],
            expected_manifest_path=paths[5], expected_identity_path=paths[4],
            new_manifest_path=next_manifest,
        )
    assert paths[0].read_bytes() == before
    _assert_pair(paths[0], paths[5], count=1)
    assert not next_manifest.exists()


def test_new_manifest_write_failure_preserves_old_pair(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths, next_manifest, before = _prepare_second(tmp_path)

    def fail_write(_descriptor: int, _raw: bytes) -> int:
        raise OSError("injected manifest write failure")

    monkeypatch.setattr(appender.os, "write", fail_write)
    with pytest.raises(appender.AppendDiscoveryPollReceiptError, match="manifest publication"):
        _append(
            ledger_path=paths[0], response_path=paths[1], metadata_path=paths[2],
            expected_manifest_path=paths[5], expected_identity_path=paths[4],
            new_manifest_path=next_manifest,
        )
    assert paths[0].read_bytes() == before
    _assert_pair(paths[0], paths[5], count=1)
    assert not next_manifest.exists()


def test_new_manifest_fsync_failure_preserves_old_pair(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths, next_manifest, before = _prepare_second(tmp_path)
    original_fsync = appender.os.fsync
    calls = 0

    def fail_second_fsync(descriptor: int) -> None:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("injected manifest fsync failure")
        original_fsync(descriptor)

    monkeypatch.setattr(appender.os, "fsync", fail_second_fsync)
    with pytest.raises(appender.AppendDiscoveryPollReceiptError, match="manifest publication"):
        _append(
            ledger_path=paths[0], response_path=paths[1], metadata_path=paths[2],
            expected_manifest_path=paths[5], expected_identity_path=paths[4],
            new_manifest_path=next_manifest,
        )
    assert paths[0].read_bytes() == before
    _assert_pair(paths[0], paths[5], count=1)
    assert not next_manifest.exists()


def test_ledger_replace_failure_leaves_old_pair_and_valid_orphan_new_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths, next_manifest, before = _prepare_second(tmp_path)

    def fail_replace(_source: object, _destination: object) -> None:
        raise OSError("injected ledger replace failure")

    monkeypatch.setattr(appender.os, "replace", fail_replace)
    with pytest.raises(appender.AppendDiscoveryPollReceiptError, match="old anchor"):
        _append(
            ledger_path=paths[0], response_path=paths[1], metadata_path=paths[2],
            expected_manifest_path=paths[5], expected_identity_path=paths[4],
            new_manifest_path=next_manifest,
        )
    assert paths[0].read_bytes() == before
    _assert_pair(paths[0], paths[5], count=1)
    orphan = ledger.load_discovery_poll_ledger_manifest(next_manifest.read_bytes())
    assert orphan.receipt_count == 2
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="external manifest"):
        ledger.validate_discovery_poll_ledger_jsonl(before, expected_manifest=orphan)


def test_existing_append_guard_fails_closed(tmp_path: Path) -> None:
    paths = _inputs(tmp_path)
    guard = tmp_path / ".polls.jsonl.append-in-progress"
    guard.write_bytes(b"operator-review-required\n")
    with pytest.raises(appender.AppendDiscoveryPollReceiptError, match="append"):
        _append(
            ledger_path=paths[0], response_path=paths[1], metadata_path=paths[2],
            expected_manifest_path=paths[3], expected_identity_path=paths[4],
            new_manifest_path=paths[5],
        )
    _assert_pair(paths[0], paths[3], count=0)
    assert guard.read_bytes() == b"operator-review-required\n"


def test_existing_new_manifest_path_is_never_overwritten(tmp_path: Path) -> None:
    paths = _inputs(tmp_path)
    paths[5].write_bytes(b"preexisting\n")
    with pytest.raises(appender.AppendDiscoveryPollReceiptError, match="already exists"):
        _append(
            ledger_path=paths[0], response_path=paths[1], metadata_path=paths[2],
            expected_manifest_path=paths[3], expected_identity_path=paths[4],
            new_manifest_path=paths[5],
        )
    assert paths[5].read_bytes() == b"preexisting\n"
    _assert_pair(paths[0], paths[3], count=0)


def test_hardlink_alias_and_multiply_linked_ledger_are_rejected_when_supported(
    tmp_path: Path,
) -> None:
    paths = _inputs(tmp_path)
    alias = tmp_path / "response-alias.raw"
    try:
        os.link(paths[2], alias)
    except OSError:
        pytest.skip("hard links are unavailable on this filesystem")
    with pytest.raises(appender.AppendDiscoveryPollReceiptError, match="aliases"):
        _append(
            ledger_path=paths[0], response_path=alias, metadata_path=paths[2],
            expected_manifest_path=paths[3], expected_identity_path=paths[4],
            new_manifest_path=paths[5],
        )
    with pytest.raises(appender.AppendDiscoveryPollReceiptError, match="aliases"):
        _append(
            ledger_path=paths[0], response_path=paths[1], metadata_path=paths[2],
            expected_manifest_path=paths[3], expected_identity_path=paths[4],
            new_manifest_path=paths[5], transport_manifest_path=paths[2],
        )
    second_root = tmp_path / "second"
    second_root.mkdir()
    second_paths, _first = _append_first(second_root)
    ledger_alias = tmp_path / "ledger-hardlink.jsonl"
    os.link(second_paths[0], ledger_alias)
    next_manifest = second_root / "generation-0002.manifest.json"
    with pytest.raises(appender.AppendDiscoveryPollReceiptError, match="one filesystem link"):
        _append(
            ledger_path=second_paths[0], response_path=second_paths[1],
            metadata_path=second_paths[2], expected_manifest_path=second_paths[5],
            expected_identity_path=second_paths[4], new_manifest_path=next_manifest,
        )


def test_response_is_strictly_bounded_before_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = _inputs(tmp_path)
    monkeypatch.setattr(appender, "MAX_RAW_RESPONSE_BYTES", 4)
    with pytest.raises(appender.AppendDiscoveryPollReceiptError, match="byte cap"):
        _append(
            ledger_path=paths[0], response_path=paths[1], metadata_path=paths[2],
            expected_manifest_path=paths[3], expected_identity_path=paths[4],
            new_manifest_path=paths[5],
        )
    _assert_pair(paths[0], paths[3], count=0)
    assert not paths[5].exists()


def test_transport_manifest_is_strictly_bounded_before_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = _inputs(tmp_path)
    monkeypatch.setattr(appender, "MAX_TRANSPORT_MANIFEST_BYTES", 4)
    with pytest.raises(appender.AppendDiscoveryPollReceiptError, match="byte cap"):
        _append(
            ledger_path=paths[0], response_path=paths[1], metadata_path=paths[2],
            expected_manifest_path=paths[3], expected_identity_path=paths[4],
            new_manifest_path=paths[5],
        )
    _assert_pair(paths[0], paths[3], count=0)
    assert not paths[5].exists()


def test_transport_manifest_change_during_read_fails_before_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = _inputs(tmp_path)
    transport_path = tmp_path / "transport-manifest.json"
    original_open = appender.os.open
    original_fstat = appender.os.fstat
    transport_descriptor: int | None = None
    transport_fstat_calls = 0

    def tracking_open(path: object, flags: int, *args: object) -> int:
        nonlocal transport_descriptor
        descriptor = original_open(path, flags, *args)
        if appender._path_key(Path(path)) == appender._path_key(transport_path):
            transport_descriptor = descriptor
        return descriptor

    def drifting_fstat(descriptor: int) -> object:
        nonlocal transport_fstat_calls
        value = original_fstat(descriptor)
        if descriptor != transport_descriptor:
            return value
        transport_fstat_calls += 1
        if transport_fstat_calls == 1:
            return value
        return SimpleNamespace(
            st_dev=value.st_dev,
            st_ino=value.st_ino,
            st_mode=value.st_mode,
            st_mtime_ns=value.st_mtime_ns + 1,
            st_size=value.st_size,
        )

    monkeypatch.setattr(appender.os, "open", tracking_open)
    monkeypatch.setattr(appender.os, "fstat", drifting_fstat)
    with pytest.raises(appender.AppendDiscoveryPollReceiptError, match="changed while"):
        _append(
            ledger_path=paths[0], response_path=paths[1], metadata_path=paths[2],
            expected_manifest_path=paths[3], expected_identity_path=paths[4],
            new_manifest_path=paths[5],
        )
    _assert_pair(paths[0], paths[3], count=0)
    assert not paths[5].exists()


def test_cli_writes_new_manifest_and_emits_the_same_canonical_bytes(tmp_path: Path) -> None:
    paths = _inputs(tmp_path)
    script = Path(appender.__file__).resolve()
    completed = subprocess.run(
        [
            sys.executable,
            os.fspath(script),
            "--ledger", os.fspath(paths[0]),
            "--response", os.fspath(paths[1]),
            "--metadata", os.fspath(paths[2]),
            "--transport-manifest", os.fspath(tmp_path / "transport-manifest.json"),
            "--expected-manifest", os.fspath(paths[3]),
            "--expected-identity", os.fspath(paths[4]),
            "--new-manifest", os.fspath(paths[5]),
        ],
        check=False,
        capture_output=True,
        cwd=Path(__file__).resolve().parents[2],
    )
    assert completed.returncode == 0, completed.stderr.decode(errors="replace")
    assert completed.stderr == b""
    assert completed.stdout == paths[5].read_bytes()
    _assert_pair(paths[0], paths[5], count=1)


def test_cli_help_warns_not_to_redirect_over_any_argument_path() -> None:
    completed = subprocess.run(
        [sys.executable, os.fspath(Path(appender.__file__).resolve()), "--help"],
        check=False,
        capture_output=True,
        cwd=Path(__file__).resolve().parents[2],
        text=True,
    )
    assert completed.returncode == 0
    assert "NEVER redirect stdout to any argument path" in completed.stdout
    for option in (
        "--ledger",
        "--response",
        "--metadata",
        "--transport-manifest",
        "--expected-manifest",
        "--expected-identity",
        "--new-manifest",
    ):
        assert option in completed.stdout
    assert "use a new, independent path" in completed.stdout
    assert "cannot recover that truncated file" in completed.stdout

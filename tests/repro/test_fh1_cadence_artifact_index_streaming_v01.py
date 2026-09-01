from __future__ import annotations

import hashlib
import json
import os
from dataclasses import FrozenInstanceError, dataclass
from datetime import timedelta
from pathlib import Path

import pytest

from cascade_pinn.evaluation import fh1_cadence_artifact_index_v01 as codec_v01
from cascade_pinn.evaluation import fh1_discovery_poll_corpus_cut_v01 as cut_v01
from cascade_pinn.evaluation import fh1_discovery_poll_receipt_v02 as receipt_v02
from cascade_pinn.evaluation import fh1_discovery_poll_segment_chain_v03 as segment_v03
from cascade_pinn.repro import fh1_cadence_artifact_index_streaming_v01 as streaming
from tests.evaluation import test_fh1_cadence_artifact_index_v01 as codec_fixture


@dataclass(frozen=True)
class _Paths:
    plan: object
    cut: object
    segments: tuple[tuple[bytes, object], ...]
    mappings: tuple[tuple[str, bytes, object], ...]
    segment_paths: tuple[tuple[str, Path, Path], ...]
    receipt_paths: tuple[tuple[str, Path, Path], ...]
    output_parent: Path
    scratch_parent: Path


def _materialize(
    tmp_path: Path,
    *,
    fixture: tuple[object, object, tuple[tuple[bytes, object], ...], object] | None = None,
) -> _Paths:
    if fixture is None:
        plan, cut, segments, mappings = codec_fixture._fixture()
    else:
        plan, cut, segments, mappings = fixture
    evidence = tmp_path / "evidence"
    output_parent = tmp_path / "output"
    scratch_parent = tmp_path / "scratch"
    evidence.mkdir()
    output_parent.mkdir()
    scratch_parent.mkdir()

    segment_paths: list[tuple[str, Path, Path]] = []
    for position, (segment_raw, manifest) in enumerate(segments):
        manifest_raw = manifest.canonical_json_bytes()
        segment_path = evidence / f"segment-{position}.jsonl"
        manifest_path = evidence / f"segment-{position}.manifest.json"
        segment_path.write_bytes(segment_raw)
        manifest_path.write_bytes(manifest_raw)
        segment_paths.append(
            (
                hashlib.sha256(manifest_raw).hexdigest(),
                segment_path,
                manifest_path,
            )
        )

    receipt_paths: list[tuple[str, Path, Path]] = []
    for position, (receipt_digest, actual_raw, manifest) in enumerate(mappings):
        actual_path = evidence / f"actual-{position}.json"
        transport_path = evidence / f"transport-{position}.json"
        actual_path.write_bytes(actual_raw)
        transport_path.write_bytes(manifest.canonical_json_bytes())
        receipt_paths.append((receipt_digest, actual_path, transport_path))
    return _Paths(
        plan=plan,
        cut=cut,
        segments=segments,
        mappings=mappings,
        segment_paths=tuple(segment_paths),
        receipt_paths=tuple(receipt_paths),
        output_parent=output_parent,
        scratch_parent=scratch_parent,
    )


def _expected(paths: _Paths) -> bytes:
    return codec_v01.build_fh1_cadence_artifact_index_v01(
        paths.plan,
        paths.cut,
        paths.segments,
        paths.mappings,
    ).canonical_jsonl_bytes()


def _write(
    paths: _Paths,
    *,
    filename: str = "artifact-index.jsonl",
    segment_paths: object | None = None,
    receipt_paths: object | None = None,
    **kwargs: object,
) -> tuple[streaming.FH1CadenceArtifactIndexWriteSummaryV01, Path]:
    output = paths.output_parent / filename
    summary = streaming.write_fh1_cadence_artifact_index_v01_atomic(
        paths.plan,
        paths.cut,
        paths.segment_paths if segment_paths is None else segment_paths,
        paths.receipt_paths if receipt_paths is None else receipt_paths,
        output_path=output,
        scratch_directory=paths.scratch_parent,
        **kwargs,
    )
    return summary, output


def _small_sort_budget(expected: bytes) -> int:
    return max(len(line) for line in expected.splitlines(keepends=True))


def test_streaming_bytes_match_bounded_codec_under_tiny_budget_chunk_and_fan_in(
    tmp_path: Path,
) -> None:
    paths = _materialize(tmp_path)
    expected = _expected(paths)
    summary, output = _write(
        paths,
        sort_memory_budget_bytes=_small_sort_budget(expected),
        merge_fan_in=2,
        io_chunk_bytes=1,
    )

    assert output.read_bytes() == expected
    assert summary == streaming.FH1CadenceArtifactIndexWriteSummaryV01(
        record_count=expected.count(b"\n"),
        jsonl_byte_count=len(expected),
        jsonl_sha256=hashlib.sha256(expected).hexdigest(),
    )
    with pytest.raises(FrozenInstanceError):
        summary.record_count = 0  # type: ignore[misc]
    assert list(paths.scratch_parent.iterdir()) == []
    assert [path.name for path in paths.output_parent.iterdir()] == [output.name]


def test_input_mapping_reorder_does_not_change_bytes_or_global_attempt_rank(
    tmp_path: Path,
) -> None:
    paths = _materialize(tmp_path)
    expected = _expected(paths)
    first, first_path = _write(paths, filename="forward.jsonl")
    reverse, reverse_path = _write(
        paths,
        filename="reverse.jsonl",
        segment_paths=tuple(reversed(paths.segment_paths)),
        receipt_paths=tuple(reversed(paths.receipt_paths)),
    )
    assert first == reverse
    assert first_path.read_bytes() == reverse_path.read_bytes() == expected


def test_writer_strict_readback_never_calls_the_all_memory_index_loader(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = _materialize(tmp_path)

    def forbidden(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("all-memory loader was called")

    monkeypatch.setattr(codec_v01, "load_fh1_cadence_artifact_index_v01", forbidden)
    summary, output = _write(paths, io_chunk_bytes=3)
    assert summary.jsonl_byte_count == output.stat().st_size


def test_empty_corpus_cut_is_byte_identical_to_bounded_codec(tmp_path: Path) -> None:
    plan = codec_fixture._build_plan()
    payload = json.loads(plan.manifest.canonical_json_bytes())
    cut = cut_v01.build_discovery_poll_corpus_cut_v01(
        (),
        plan_id=payload["plan_id"],
        plan_manifest_file_sha256=plan.manifest.canonical_file_sha256,
        ledger_id=payload["ledger_id"],
        source_id=payload["source_id"],
        city_id=payload["city_id"],
        source_registration_sha256=payload["source_registration_sha256"],
        query_sha256=payload["query_sha256"],
        poll_interval_sha256=payload["poll_interval_sha256"],
        corpus_cut_at=codec_fixture._text(codec_fixture.BASE + timedelta(hours=1)),
    )
    paths = _materialize(tmp_path, fixture=(plan, cut, (), ()))
    expected = _expected(paths)
    summary, output = _write(
        paths,
        sort_memory_budget_bytes=_small_sort_budget(expected),
        merge_fan_in=2,
        io_chunk_bytes=1,
    )
    assert output.read_bytes() == expected
    assert summary.record_count == 3
    assert summary.jsonl_sha256 == hashlib.sha256(expected).hexdigest()


def _two_segment_fixture() -> tuple[object, object, tuple[tuple[bytes, object], ...], object]:
    plan = codec_fixture._build_plan()
    mappings: list[tuple[str, bytes, object]] = []
    segments: list[tuple[bytes, object]] = []
    previous_manifest = None
    specifications = (
        (
            1,
            codec_fixture.BASE - timedelta(minutes=5),
            codec_fixture.BASE - timedelta(minutes=4),
        ),
        (
            0,
            codec_fixture.BASE + timedelta(minutes=5),
            codec_fixture.BASE + timedelta(minutes=6),
        ),
    )
    for position, (slot_index, start, end) in enumerate(specifications):
        window = codec_fixture._actual_window(slot_index, start=start, end=end)
        transport, raw, parser_input = codec_fixture._transport(
            marker=str(position),
            window_digest=hashlib.sha256(window).hexdigest(),
            started=codec_fixture.BASE + timedelta(seconds=10 * position),
            retry_policy_sha256=codec_fixture._artifact_digest("retry-policy"),
        )
        receipt = receipt_v02.build_discovery_poll_receipt_v02(
            transport_manifest=transport,
            raw_bundle_bytes=raw,
            parser_input_bytes=parser_input,
            poll_sequence=0,
            previous_receipt_sha256=receipt_v02.GENESIS_PREVIOUS_RECEIPT_SHA256,
            ledger_observed_at=codec_fixture.BASE + timedelta(seconds=10 * position + 4),
        )
        segment_raw = receipt.canonical_json_bytes()
        manifest = segment_v03.build_discovery_poll_segment_manifest_v03(
            segment_raw,
            segment_index=position,
            previous_manifest=previous_manifest,
        )
        segments.append((segment_raw, manifest))
        mappings.append((receipt.receipt_sha256, window, transport))
        previous_manifest = manifest
    payload = json.loads(plan.manifest.canonical_json_bytes())
    cut = cut_v01.build_discovery_poll_corpus_cut_v01(
        tuple(segments),
        plan_id=payload["plan_id"],
        plan_manifest_file_sha256=plan.manifest.canonical_file_sha256,
        ledger_id=payload["ledger_id"],
        source_id=payload["source_id"],
        city_id=payload["city_id"],
        source_registration_sha256=payload["source_registration_sha256"],
        query_sha256=payload["query_sha256"],
        poll_interval_sha256=payload["poll_interval_sha256"],
        corpus_cut_at=codec_fixture._text(codec_fixture.BASE + timedelta(hours=1)),
    )
    return plan, cut, tuple(segments), tuple(mappings)


def _shared_actual_window_fixture() -> tuple[
    object, object, tuple[tuple[bytes, object], ...], object
]:
    plan = codec_fixture._build_plan()
    window = codec_fixture._actual_window(
        1,
        start=codec_fixture.BASE - timedelta(minutes=5),
        end=codec_fixture.BASE - timedelta(minutes=4),
    )
    receipts = []
    mappings = []
    previous = receipt_v02.GENESIS_PREVIOUS_RECEIPT_SHA256
    for position in range(2):
        manifest, raw, parser_input = codec_fixture._transport(
            marker=f"shared-{position}",
            window_digest=hashlib.sha256(window).hexdigest(),
            started=codec_fixture.BASE + timedelta(seconds=10 * position),
            retry_policy_sha256=codec_fixture._artifact_digest("retry-policy"),
        )
        receipt = receipt_v02.build_discovery_poll_receipt_v02(
            transport_manifest=manifest,
            raw_bundle_bytes=raw,
            parser_input_bytes=parser_input,
            poll_sequence=position,
            previous_receipt_sha256=previous,
            ledger_observed_at=codec_fixture.BASE + timedelta(seconds=10 * position + 4),
        )
        receipts.append(receipt)
        mappings.append((receipt.receipt_sha256, window, manifest))
        previous = receipt.receipt_sha256
    segment_raw = b"".join(receipt.canonical_json_bytes() for receipt in receipts)
    manifest = segment_v03.build_discovery_poll_segment_manifest_v03(
        segment_raw, segment_index=0, previous_manifest=None
    )
    segments = ((segment_raw, manifest),)
    payload = json.loads(plan.manifest.canonical_json_bytes())
    cut = cut_v01.build_discovery_poll_corpus_cut_v01(
        segments,
        plan_id=payload["plan_id"],
        plan_manifest_file_sha256=plan.manifest.canonical_file_sha256,
        ledger_id=payload["ledger_id"],
        source_id=payload["source_id"],
        city_id=payload["city_id"],
        source_registration_sha256=payload["source_registration_sha256"],
        query_sha256=payload["query_sha256"],
        poll_interval_sha256=payload["poll_interval_sha256"],
        corpus_cut_at=codec_fixture._text(codec_fixture.BASE + timedelta(hours=1)),
    )
    return plan, cut, segments, tuple(mappings)


def test_each_segment_is_replayed_and_actual_predecessor_anchor_is_checked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = _two_segment_fixture()
    paths = _materialize(tmp_path, fixture=fixture)
    expected = _expected(paths)
    original = segment_v03._validate_predecessor_anchor
    observed: list[tuple[dict[str, object], dict[str, object], bytes]] = []

    def observe(
        current: dict[str, object],
        previous: dict[str, object],
        previous_manifest_file_bytes: bytes,
    ) -> None:
        observed.append((current, previous, previous_manifest_file_bytes))
        original(current, previous, previous_manifest_file_bytes)

    monkeypatch.setattr(segment_v03, "_validate_predecessor_anchor", observe)
    _summary, output = _write(paths)
    assert output.read_bytes() == expected
    assert len(observed) == 1
    assert observed[0][2] == fixture[2][0][1].canonical_json_bytes()


def test_aggregate_segment_corpus_byte_cap_matches_bounded_codec(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = _two_segment_fixture()
    paths = _materialize(tmp_path, fixture=fixture)
    total_bytes = sum(len(raw) for raw, _manifest in paths.segments)
    monkeypatch.setattr(segment_v03, "MAX_DISCOVERY_POLL_CORPUS_JSONL_BYTES", total_bytes - 1)
    with pytest.raises(codec_v01.FH1CadenceArtifactIndexV01Error):
        codec_v01.build_fh1_cadence_artifact_index_v01(
            paths.plan, paths.cut, paths.segments, paths.mappings
        )
    with pytest.raises(
        streaming.FH1CadenceArtifactIndexStreamingV01Error,
        match="aggregate JSONL byte cap",
    ):
        _write(paths)
    assert list(paths.output_parent.iterdir()) == []
    assert list(paths.scratch_parent.iterdir()) == []


def test_aggregate_segment_corpus_receipt_cap_matches_bounded_codec(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = _materialize(tmp_path)
    monkeypatch.setattr(segment_v03, "MAX_DISCOVERY_POLL_CORPUS_RECEIPTS", 2)
    with pytest.raises(codec_v01.FH1CadenceArtifactIndexV01Error):
        codec_v01.build_fh1_cadence_artifact_index_v01(
            paths.plan, paths.cut, paths.segments, paths.mappings
        )
    with pytest.raises(
        streaming.FH1CadenceArtifactIndexStreamingV01Error,
        match="aggregate receipt cap",
    ):
        _write(paths)
    assert list(paths.output_parent.iterdir()) == []
    assert list(paths.scratch_parent.iterdir()) == []


def test_aggregate_segment_count_cap_matches_bounded_codec(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = _materialize(tmp_path)
    monkeypatch.setattr(segment_v03, "MAX_DISCOVERY_POLL_SEGMENTS_PER_CORPUS", 0)
    with pytest.raises(codec_v01.FH1CadenceArtifactIndexV01Error):
        codec_v01.build_fh1_cadence_artifact_index_v01(
            paths.plan, paths.cut, paths.segments, paths.mappings
        )
    with pytest.raises(
        streaming.FH1CadenceArtifactIndexStreamingV01Error,
        match="aggregate segment cap",
    ):
        _write(paths)
    assert list(paths.output_parent.iterdir()) == []
    assert list(paths.scratch_parent.iterdir()) == []


def test_rebound_cut_time_before_tail_is_rejected_like_bounded_replay(
    tmp_path: Path,
) -> None:
    plan, cut, segments, mappings = codec_fixture._fixture()
    payload = json.loads(cut.manifest.canonical_json_bytes())
    body = dict(payload)
    body.pop("corpus_cut_manifest_body_sha256")
    body["corpus_cut_at"] = codec_fixture._text(codec_fixture.BASE - timedelta(hours=1))
    body_raw = cut_v01._canonical_json_bytes(
        body,
        maximum=cut_v01.MAX_CORPUS_CUT_MANIFEST_BYTES,
        name="attacked corpus-cut body",
    )
    body["corpus_cut_manifest_body_sha256"] = hashlib.sha256(body_raw).hexdigest()
    attacked_manifest = cut_v01.load_discovery_poll_corpus_cut_manifest_v01(
        cut_v01._canonical_json_bytes(
            body,
            maximum=cut_v01.MAX_CORPUS_CUT_MANIFEST_BYTES,
            name="attacked corpus-cut manifest",
        )
    )
    attacked_cut = cut_v01._issue_bundle(attacked_manifest, cut.segment_manifest_index_jsonl_bytes)
    paths = _materialize(tmp_path, fixture=(plan, attacked_cut, segments, mappings))
    with pytest.raises(codec_v01.FH1CadenceArtifactIndexV01Error):
        codec_v01.build_fh1_cadence_artifact_index_v01(plan, attacked_cut, segments, mappings)
    with pytest.raises(
        streaming.FH1CadenceArtifactIndexStreamingV01Error,
        match="precedes the replayed tail",
    ):
        _write(paths)
    assert list(paths.output_parent.iterdir()) == []
    assert list(paths.scratch_parent.iterdir()) == []


@pytest.mark.parametrize("mode", ["missing-path", "missing-key", "duplicate-key"])
def test_missing_last_artifact_or_mapping_key_fails_without_publication(
    tmp_path: Path, mode: str
) -> None:
    paths = _materialize(tmp_path)
    receipt_paths = list(paths.receipt_paths)
    if mode == "missing-path":
        receipt_paths[-1][2].unlink()
    elif mode == "missing-key":
        receipt_paths.pop()
    else:
        receipt_paths.append(receipt_paths[0])
    with pytest.raises((streaming.FH1CadenceArtifactIndexStreamingV01Error, TypeError)):
        _write(paths, receipt_paths=tuple(receipt_paths))
    assert list(paths.output_parent.iterdir()) == []
    assert list(paths.scratch_parent.iterdir()) == []


@pytest.mark.parametrize(
    "attack",
    [
        "actual-digest",
        "actual-slot",
        "swapped-transport",
        "retry-policy",
    ],
)
def test_actual_and_transport_semantic_drift_publish_nothing(tmp_path: Path, attack: str) -> None:
    if attack == "actual-slot":
        fixture = codec_fixture._fixture(wrong_slot_id_position=0)
    elif attack == "retry-policy":
        fixture = codec_fixture._fixture(wrong_retry_position=1)
    else:
        fixture = codec_fixture._fixture()
    paths = _materialize(tmp_path, fixture=fixture)
    receipt_paths = list(paths.receipt_paths)
    if attack == "actual-digest":
        receipt_paths[0][1].write_bytes(paths.plan.expected_requested_window_file_bytes[1])
    elif attack == "swapped-transport":
        receipt_paths[0] = (
            receipt_paths[0][0],
            receipt_paths[0][1],
            receipt_paths[1][2],
        )
    with pytest.raises(streaming.FH1CadenceArtifactIndexStreamingV01Error):
        _write(paths, receipt_paths=tuple(receipt_paths))
    assert list(paths.output_parent.iterdir()) == []
    assert list(paths.scratch_parent.iterdir()) == []


@pytest.mark.parametrize(
    "attack",
    ["order", "duplicate", "missing-pair", "attempt-gap", "framing", "deep-json"],
)
def test_direct_strict_readback_rejects_index_mutations(tmp_path: Path, attack: str) -> None:
    paths = _materialize(tmp_path)
    expected = _expected(paths)
    lines = expected.splitlines(keepends=True)
    if attack == "order":
        attacked = lines[1] + lines[0] + b"".join(lines[2:])
    elif attack == "duplicate":
        attacked = lines[0] + lines[0] + b"".join(lines[1:])
    elif attack == "missing-pair":
        records = [json.loads(line) for line in lines]
        removed = False
        retained = []
        for record in records:
            if not removed and record["artifact_role"] == codec_v01.TRANSPORT_MANIFEST:
                removed = True
                continue
            retained.append(record)
        attacked = b"".join(codec_fixture._canonical(record) for record in retained)
    elif attack == "attempt-gap":
        records = [json.loads(line) for line in lines]
        for record in records:
            if record["slot_index"] == 1 and record["attempt_sequence_within_slot"] == 1:
                record["attempt_sequence_within_slot"] = 2
        records.sort(key=codec_v01._record_sort_key)
        attacked = b"".join(codec_fixture._canonical(record) for record in records)
    elif attack == "framing":
        attacked = expected[:-1]
    else:
        attacked = b"[" * 1_000 + b"0" + b"]" * 1_000 + b"\n"
    artifact = tmp_path / f"attacked-{attack}.jsonl"
    artifact.write_bytes(attacked)
    with pytest.raises(streaming.FH1CadenceArtifactIndexStreamingV01Error):
        streaming._strict_readback_index(str(artifact), chunk_bytes=1)


def test_same_exact_artifact_path_can_be_replayed_without_false_alias_rejection(
    tmp_path: Path,
) -> None:
    evidence = tmp_path / "one.json"
    evidence.write_bytes(b"{}\n")
    registry = streaming._InputPathRegistry()
    first = streaming._read_bounded_regular_file(
        str(evidence),
        maximum_bytes=16,
        chunk_bytes=1,
        name="shared evidence",
        registry=registry,
    )
    second = streaming._read_bounded_regular_file(
        str(evidence),
        maximum_bytes=16,
        chunk_bytes=2,
        name="shared evidence",
        registry=registry,
    )
    assert first == second == b"{}\n"


def test_registry_rejection_after_open_still_closes_the_descriptor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    evidence = tmp_path / "evidence.json"
    evidence.write_bytes(b"{}\n")
    opened: list[int] = []
    original_open = streaming._open_bounded_regular

    def observe_open(*args: object, **kwargs: object) -> tuple[int, os.stat_result]:
        descriptor, state = original_open(*args, **kwargs)
        opened.append(descriptor)
        return descriptor, state

    class _RejectRegistry:
        def register(self, *_args: object, **_kwargs: object) -> None:
            raise streaming.FH1CadenceArtifactIndexStreamingV01Error("injected alias rejection")

    monkeypatch.setattr(streaming, "_open_bounded_regular", observe_open)
    with pytest.raises(streaming.FH1CadenceArtifactIndexStreamingV01Error):
        streaming._read_bounded_regular_file(
            str(evidence),
            maximum_bytes=16,
            chunk_bytes=1,
            name="evidence",
            registry=_RejectRegistry(),  # type: ignore[arg-type]
        )
    assert opened
    with pytest.raises(OSError):
        os.fstat(opened[0])


def test_two_receipts_may_legally_reuse_the_same_exact_actual_artifact_path(
    tmp_path: Path,
) -> None:
    paths = _materialize(tmp_path, fixture=_shared_actual_window_fixture())
    shared = list(paths.receipt_paths)
    shared[1] = (shared[1][0], shared[0][1], shared[1][2])
    summary, output = _write(paths, receipt_paths=tuple(shared))
    assert output.read_bytes() == _expected(paths)
    assert summary.record_count == 7


def test_symlink_nonregular_hardlink_alias_and_output_alias_are_rejected(
    tmp_path: Path,
) -> None:
    paths = _materialize(tmp_path)
    first_digest, actual_path, transport_path = paths.receipt_paths[0]

    directory_mapping = list(paths.receipt_paths)
    directory_mapping[0] = (first_digest, actual_path.parent, transport_path)
    with pytest.raises(streaming.FH1CadenceArtifactIndexStreamingV01Error):
        _write(paths, receipt_paths=tuple(directory_mapping))

    with pytest.raises(streaming.FH1CadenceArtifactIndexStreamingV01Error, match="aliases"):
        streaming.write_fh1_cadence_artifact_index_v01_atomic(
            paths.plan,
            paths.cut,
            paths.segment_paths,
            paths.receipt_paths,
            output_path=actual_path,
            scratch_directory=paths.scratch_parent,
        )

    linked = actual_path.parent / "hardlink.json"
    try:
        os.link(actual_path, linked)
    except OSError:
        pass
    else:
        hardlink_mapping = list(paths.receipt_paths)
        hardlink_mapping[0] = (first_digest, linked, transport_path)
        with pytest.raises(
            streaming.FH1CadenceArtifactIndexStreamingV01Error,
            match="alias",
        ):
            _write(paths, receipt_paths=tuple(hardlink_mapping))

    symlink = actual_path.parent / "symlink.json"
    try:
        symlink.symlink_to(actual_path)
    except OSError:
        pass
    else:
        symlink_mapping = list(paths.receipt_paths)
        symlink_mapping[0] = (first_digest, symlink, transport_path)
        with pytest.raises(
            streaming.FH1CadenceArtifactIndexStreamingV01Error,
            match="symbolic-link",
        ):
            _write(paths, receipt_paths=tuple(symlink_mapping))


def test_output_and_scratch_directory_alias_is_rejected(tmp_path: Path) -> None:
    paths = _materialize(tmp_path)
    with pytest.raises(
        streaming.FH1CadenceArtifactIndexStreamingV01Error,
        match="must not alias",
    ):
        streaming.write_fh1_cadence_artifact_index_v01_atomic(
            paths.plan,
            paths.cut,
            paths.segment_paths,
            paths.receipt_paths,
            output_path=paths.output_parent / "index.jsonl",
            scratch_directory=paths.output_parent,
        )


def test_symlinked_output_parent_or_scratch_directory_is_rejected(
    tmp_path: Path,
) -> None:
    paths = _materialize(tmp_path)
    output_link = tmp_path / "output-link"
    scratch_link = tmp_path / "scratch-link"
    try:
        output_link.symlink_to(paths.output_parent, target_is_directory=True)
        scratch_link.symlink_to(paths.scratch_parent, target_is_directory=True)
    except OSError:
        pytest.skip("directory symlink creation is unavailable")

    with pytest.raises(
        streaming.FH1CadenceArtifactIndexStreamingV01Error,
        match="physical directory",
    ):
        streaming.write_fh1_cadence_artifact_index_v01_atomic(
            paths.plan,
            paths.cut,
            paths.segment_paths,
            paths.receipt_paths,
            output_path=output_link / "index.jsonl",
            scratch_directory=paths.scratch_parent,
        )
    with pytest.raises(
        streaming.FH1CadenceArtifactIndexStreamingV01Error,
        match="physical directory",
    ):
        streaming.write_fh1_cadence_artifact_index_v01_atomic(
            paths.plan,
            paths.cut,
            paths.segment_paths,
            paths.receipt_paths,
            output_path=paths.output_parent / "index.jsonl",
            scratch_directory=scratch_link,
        )


def test_create_once_conflict_distinguishes_same_and_different_targets(
    tmp_path: Path,
) -> None:
    paths = _materialize(tmp_path)
    summary, output = _write(paths, filename="same.jsonl")
    with pytest.raises(streaming.FH1CadenceArtifactIndexPublicationConflict) as same:
        _write(paths, filename=output.name)
    assert same.value.existing_matches_expected is True
    assert output.read_bytes() == _expected(paths)
    assert summary.jsonl_sha256 == hashlib.sha256(output.read_bytes()).hexdigest()

    different = paths.output_parent / "different.jsonl"
    different.write_bytes(b"not-an-index\n")
    with pytest.raises(streaming.FH1CadenceArtifactIndexPublicationConflict) as other:
        _write(paths, filename=different.name)
    assert other.value.existing_matches_expected is False
    assert different.read_bytes() == b"not-an-index\n"
    assert not any(path.name.endswith(".tmp") for path in paths.output_parent.iterdir())
    assert list(paths.scratch_parent.iterdir()) == []


@pytest.mark.parametrize("fault", ["write", "fsync", "readback", "link", "merge"])
def test_write_fsync_readback_link_and_merge_faults_publish_no_prefix_and_clean_temps(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    paths = _materialize(tmp_path)
    expected = _expected(paths)

    if fault == "write":

        def fail_write(_descriptor: int, _raw: bytes) -> None:
            raise streaming.FH1CadenceArtifactIndexStreamingResourceError("injected write fault")

        monkeypatch.setattr(streaming, "_write_all", fail_write)
    elif fault == "fsync":

        def fail_fsync(_descriptor: int) -> None:
            raise streaming.FH1CadenceArtifactIndexStreamingResourceError("injected fsync fault")

        monkeypatch.setattr(streaming, "_fsync_file", fail_fsync)
    elif fault == "readback":

        def fail_readback(*_args: object, **_kwargs: object) -> object:
            raise streaming.FH1CadenceArtifactIndexStreamingResourceError("injected readback fault")

        monkeypatch.setattr(streaming, "_strict_readback_index", fail_readback)
    elif fault == "link":

        def fail_link(_source: str, _target: str) -> None:
            raise streaming.FH1CadenceArtifactIndexStreamingResourceError("injected link fault")

        monkeypatch.setattr(streaming, "_link_no_replace", fail_link)
    else:

        def fail_merge(*_args: object, **_kwargs: object) -> None:
            raise streaming.FH1CadenceArtifactIndexStreamingResourceError("injected merge fault")

        monkeypatch.setattr(streaming, "_merge_group", fail_merge)

    kwargs = (
        {"sort_memory_budget_bytes": _small_sort_budget(expected), "merge_fan_in": 2}
        if fault == "merge"
        else {}
    )
    with pytest.raises(streaming.FH1CadenceArtifactIndexStreamingResourceError):
        _write(paths, **kwargs)
    assert list(paths.output_parent.iterdir()) == []
    assert list(paths.scratch_parent.iterdir()) == []


def test_racing_target_is_never_replaced_and_is_classified(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = _materialize(tmp_path)
    racer = b"racing-writer-owned-bytes\n"

    def race(_source: str, target: str) -> None:
        Path(target).write_bytes(racer)
        raise FileExistsError(target)

    monkeypatch.setattr(streaming, "_link_no_replace", race)
    with pytest.raises(streaming.FH1CadenceArtifactIndexPublicationConflict) as caught:
        _write(paths)
    target = paths.output_parent / "artifact-index.jsonl"
    assert caught.value.existing_matches_expected is False
    assert target.read_bytes() == racer
    assert [path.name for path in paths.output_parent.iterdir()] == [target.name]
    assert list(paths.scratch_parent.iterdir()) == []


def test_failed_post_link_readback_and_failed_rollback_surface_ambiguous_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = _materialize(tmp_path)
    target = paths.output_parent / "artifact-index.jsonl"
    original_readback = streaming._strict_readback_index
    readback_count = 0

    def fail_published_readback(*args: object, **kwargs: object) -> object:
        nonlocal readback_count
        readback_count += 1
        if readback_count == 2:
            raise streaming.FH1CadenceArtifactIndexStreamingResourceError(
                "injected post-link readback fault"
            )
        return original_readback(*args, **kwargs)

    original_unlink = streaming.os.unlink

    def fail_target_unlink(path: object, *args: object, **kwargs: object) -> None:
        if os.path.normcase(os.fspath(path)) == os.path.normcase(str(target)):
            raise PermissionError("injected rollback fault")
        original_unlink(path, *args, **kwargs)

    monkeypatch.setattr(streaming, "_strict_readback_index", fail_published_readback)
    monkeypatch.setattr(streaming.os, "unlink", fail_target_unlink)
    with pytest.raises(
        streaming.FH1CadenceArtifactIndexStreamingResourceError,
        match="publication state is ambiguous",
    ):
        _write(paths)
    assert target.exists()
    assert target.read_bytes() == _expected(paths)
    assert list(paths.scratch_parent.iterdir()) == []
    assert not any(path.name.endswith(".tmp") for path in paths.output_parent.iterdir())


def test_equal_length_mutation_after_first_directory_fsync_is_detected_and_rolled_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = _materialize(tmp_path)
    target = paths.output_parent / "artifact-index.jsonl"
    original_fsync_directory = streaming._fsync_directory
    call_count = 0

    def mutate_after_first_fsync(path: str) -> bool:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raw = target.read_bytes()
            marker = b'"artifact_file_sha256":"'
            offset = raw.index(marker) + len(marker)
            replacement = b"0" if raw[offset : offset + 1] != b"0" else b"1"
            target.write_bytes(raw[:offset] + replacement + raw[offset + 1 :])
        return original_fsync_directory(path)

    monkeypatch.setattr(streaming, "_fsync_directory", mutate_after_first_fsync)
    with pytest.raises(
        streaming.FH1CadenceArtifactIndexStreamingResourceError,
        match="final bytes differ",
    ):
        _write(paths)
    assert call_count >= 3  # publish, temporary unlink, and rollback durability
    assert not target.exists()
    assert list(paths.output_parent.iterdir()) == []
    assert list(paths.scratch_parent.iterdir()) == []


def test_scratch_namespace_swap_fails_closed_and_preserves_external_canary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = _materialize(tmp_path)
    original_merge = streaming._merge_all_runs
    canary_holder: list[Path] = []

    def swap_namespace(
        run_paths: list[str],
        *,
        scratch: streaming._ScratchTracker,
        fan_in: int,
        chunk_bytes: int,
    ) -> str:
        final_run = original_merge(
            run_paths,
            scratch=scratch,
            fan_in=fan_in,
            chunk_bytes=chunk_bytes,
        )
        scratch_path = Path(scratch.path)
        renamed = scratch_path.with_name(scratch_path.name + ".renamed")
        scratch_path.rename(renamed)
        scratch_path.mkdir()
        canary = scratch_path / "external-canary.txt"
        canary.write_bytes(b"must survive\n")
        canary_holder.append(canary)
        return final_run

    monkeypatch.setattr(streaming, "_merge_all_runs", swap_namespace)
    with pytest.raises(
        streaming.FH1CadenceArtifactIndexStreamingResourceError,
        match="scratch cleanup failed; local state is ambiguous",
    ):
        _write(paths)
    assert canary_holder and canary_holder[0].read_bytes() == b"must survive\n"
    assert list(paths.output_parent.iterdir()) == []


def test_merge_reader_constructor_failure_closes_already_open_readers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = _materialize(tmp_path)
    lines = _expected(paths).splitlines(keepends=True)
    first = tmp_path / "run-one.jsonl"
    second = tmp_path / "run-two.jsonl"
    output = tmp_path / "merge.jsonl"
    first.write_bytes(lines[0])
    second.write_bytes(lines[1])
    original = streaming._RunReader
    opened: list[object] = []

    def fail_second(path: str, *, chunk_bytes: int) -> object:
        if opened:
            raise streaming.FH1CadenceArtifactIndexStreamingResourceError(
                "injected second-open fault"
            )
        reader = original(path, chunk_bytes=chunk_bytes)
        opened.append(reader)
        return reader

    monkeypatch.setattr(streaming, "_RunReader", fail_second)
    tracker = streaming._ScratchTracker(str(tmp_path), streaming._file_identity(os.lstat(tmp_path)))
    with pytest.raises(streaming.FH1CadenceArtifactIndexStreamingResourceError):
        streaming._merge_group(
            [str(first), str(second)],
            str(output),
            chunk_bytes=1,
            scratch=tracker,
        )
    assert opened and opened[0].closed is True
    first.unlink()
    second.unlink()
    assert not output.exists()


def test_directory_fsync_has_explicit_windows_best_effort_semantics(
    tmp_path: Path,
) -> None:
    if os.name == "nt":
        assert streaming._fsync_directory(str(tmp_path)) is False
    else:
        assert streaming._fsync_directory(str(tmp_path)) is True

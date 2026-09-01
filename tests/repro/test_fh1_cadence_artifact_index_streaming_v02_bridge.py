from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from cascade_pinn.evaluation import fh1_cadence_artifact_index_v02_bridge as bounded_v02
from cascade_pinn.evaluation import fh1_cadence_plan_v02 as plan_v02
from cascade_pinn.repro import fh1_cadence_artifact_index_streaming_v01 as streaming_v01
from cascade_pinn.repro import fh1_cadence_artifact_index_streaming_v02_bridge as streaming_v02
from tests.evaluation import test_fh1_cadence_artifact_index_v02_bridge as fixture_v02
from tests.repro import test_fh1_cadence_artifact_index_streaming_v01 as fixture_streaming


def _expected(paths: fixture_streaming._Paths) -> bytes:
    return bounded_v02.build_fh1_cadence_artifact_index_v02_bridge(
        paths.plan,
        paths.cut,
        paths.segments,
        paths.mappings,
    ).canonical_jsonl_bytes()


def _write(
    paths: fixture_streaming._Paths,
    *,
    filename: str = "artifact-index.jsonl",
    segment_paths: object | None = None,
    receipt_paths: object | None = None,
    **kwargs: object,
) -> tuple[streaming_v01.FH1CadenceArtifactIndexWriteSummaryV01, Path]:
    output = paths.output_parent / filename
    summary = streaming_v02.write_fh1_cadence_artifact_index_v02_bridge_atomic(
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


def test_nonempty_streaming_bridge_matches_bounded_under_multiple_tiny_runs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    paths = fixture_streaming._materialize(tmp_path, fixture=fixture_v02._fixture())
    expected = _expected(paths)
    write_run_calls = 0
    original_write_run = streaming_v01._write_sorted_run

    def counted_write_run(*args: object, **kwargs: object) -> object:
        nonlocal write_run_calls
        write_run_calls += 1
        return original_write_run(*args, **kwargs)

    monkeypatch.setattr(streaming_v01, "_write_sorted_run", counted_write_run)
    summary, output = _write(
        paths,
        sort_memory_budget_bytes=_small_sort_budget(expected),
        merge_fan_in=2,
        io_chunk_bytes=1,
    )

    assert write_run_calls > 1
    assert output.read_bytes() == expected
    assert type(summary) is streaming_v01.FH1CadenceArtifactIndexWriteSummaryV01
    assert summary.record_count == expected.count(b"\n")
    assert summary.jsonl_byte_count == len(expected)
    assert summary.jsonl_sha256 == hashlib.sha256(expected).hexdigest()
    assert list(paths.scratch_parent.iterdir()) == []


def test_empty_streaming_bridge_matches_bounded_bytes(tmp_path: Path) -> None:
    plan, cut = fixture_v02._empty_fixture()
    paths = fixture_streaming._materialize(
        tmp_path,
        fixture=(plan, cut, (), ()),
    )
    expected = _expected(paths)
    summary, output = _write(
        paths,
        sort_memory_budget_bytes=_small_sort_budget(expected),
        merge_fan_in=2,
        io_chunk_bytes=1,
    )
    assert output.read_bytes() == expected
    assert summary.record_count == plan.manifest.slot_count


def test_original_v02_binding_is_accepted_and_path_order_is_stable(
    tmp_path: Path,
) -> None:
    paths = fixture_streaming._materialize(tmp_path, fixture=fixture_v02._fixture())
    cut_payload = json.loads(paths.cut.manifest.canonical_json_bytes())
    assert cut_payload["plan_manifest_file_sha256"] == (paths.plan.manifest.canonical_file_sha256)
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


@pytest.mark.parametrize("wrong_digest_kind", ["surrogate", "body"])
def test_surrogate_or_body_bound_original_cut_is_rejected_before_publication(
    tmp_path: Path,
    wrong_digest_kind: str,
) -> None:
    plan, _cut, segments, mappings = fixture_v02._fixture()
    if wrong_digest_kind == "surrogate":
        wrong_digest = fixture_v02._build_plan_v01().manifest.canonical_file_sha256
    else:
        wrong_digest = plan.manifest.plan_manifest_body_sha256
    wrong_cut = fixture_v02._cut(plan, segments, plan_digest=wrong_digest)
    paths = fixture_streaming._materialize(
        tmp_path,
        fixture=(plan, wrong_cut, segments, mappings),
    )
    output = paths.output_parent / "rejected.jsonl"
    with pytest.raises(
        streaming_v02.FH1CadenceArtifactIndexStreamingV02BridgeError,
        match="not exact",
    ):
        _write(paths, filename=output.name)
    assert not output.exists()
    assert list(paths.scratch_parent.iterdir()) == []


def test_mixed_v01_plan_exact_type_is_rejected(tmp_path: Path) -> None:
    paths = fixture_streaming._materialize(tmp_path, fixture=fixture_v02._fixture())
    with pytest.raises(TypeError, match="FH1CadencePlanBundleV02"):
        streaming_v02.write_fh1_cadence_artifact_index_v02_bridge_atomic(
            fixture_v02._build_plan_v01(),  # type: ignore[arg-type]
            paths.cut,
            paths.segment_paths,
            paths.receipt_paths,
            output_path=paths.output_parent / "mixed.jsonl",
            scratch_directory=paths.scratch_parent,
        )


def test_cut_sealed_storage_and_private_projection_drift_fail_closed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    paths = fixture_streaming._materialize(tmp_path, fixture=fixture_v02._fixture())
    original_projector = (
        streaming_v02.corpus_cut_v01.project_discovery_poll_corpus_cut_plan_binding_v01
    )

    def return_original(*_args: object, **_kwargs: object) -> object:
        return paths.cut

    monkeypatch.setattr(
        streaming_v02.corpus_cut_v01,
        "project_discovery_poll_corpus_cut_plan_binding_v01",
        return_original,
    )
    with pytest.raises(
        streaming_v02.FH1CadenceArtifactIndexStreamingV02BridgeError,
        match="does not bind",
    ):
        _write(paths, filename="projection-drift.jsonl")
    monkeypatch.setattr(
        streaming_v02.corpus_cut_v01,
        "project_discovery_poll_corpus_cut_plan_binding_v01",
        original_projector,
    )

    object.__setattr__(paths.cut, "_segment_index_bytes", b"")
    with pytest.raises(
        streaming_v02.FH1CadenceArtifactIndexStreamingV02BridgeError,
        match="not exact",
    ):
        _write(paths, filename="sealed-tamper.jsonl")


def test_path_tamper_preserves_v01_error_and_publishes_nothing(tmp_path: Path) -> None:
    paths = fixture_streaming._materialize(tmp_path, fixture=fixture_v02._fixture())
    segment_path = paths.segment_paths[0][1]
    segment_path.write_bytes(segment_path.read_bytes()[:-2] + b"x\n")
    output = paths.output_parent / "tampered.jsonl"
    with pytest.raises(streaming_v01.FH1CadenceArtifactIndexStreamingV01Error):
        _write(paths, filename=output.name)
    assert not output.exists()
    assert list(paths.scratch_parent.iterdir()) == []


@pytest.mark.parametrize(
    "resource_override",
    [
        {"sort_memory_budget_bytes": 0},
        {"merge_fan_in": 1},
        {"io_chunk_bytes": 0},
        {"sort_memory_budget_bytes": streaming_v01.MAX_SORT_MEMORY_BUDGET_BYTES + 1},
        {"merge_fan_in": streaming_v01.MAX_MERGE_FAN_IN + 1},
        {"io_chunk_bytes": streaming_v01.MAX_IO_CHUNK_BYTES + 1},
    ],
)
def test_resource_bounds_preserve_exact_v01_resource_error(
    tmp_path: Path,
    resource_override: dict[str, int],
) -> None:
    paths = fixture_streaming._materialize(tmp_path, fixture=fixture_v02._fixture())
    output = paths.output_parent / "resource-rejected.jsonl"
    with pytest.raises(streaming_v01.FH1CadenceArtifactIndexStreamingResourceError) as exc_info:
        _write(paths, filename=output.name, **resource_override)
    assert type(exc_info.value) is (streaming_v01.FH1CadenceArtifactIndexStreamingResourceError)
    assert not output.exists()


def test_publication_conflict_is_preserved_and_target_is_unchanged(
    tmp_path: Path,
) -> None:
    paths = fixture_streaming._materialize(tmp_path, fixture=fixture_v02._fixture())
    expected = _expected(paths)
    _summary, output = _write(paths)
    before = output.read_bytes()
    with pytest.raises(streaming_v01.FH1CadenceArtifactIndexPublicationConflict) as exc_info:
        _write(paths)
    assert exc_info.value.existing_matches_expected is True
    assert output.read_bytes() == before == expected
    assert list(paths.scratch_parent.iterdir()) == []


def test_v01_streaming_regression_remains_byte_identical(tmp_path: Path) -> None:
    _plan_v02, _cut_v02, segments, mappings = fixture_v02._fixture()
    v01_plan = fixture_v02._build_plan_v01()
    v01_cut = fixture_v02._v01_cut(v01_plan, segments)
    paths = fixture_streaming._materialize(
        tmp_path,
        fixture=(v01_plan, v01_cut, segments, mappings),
    )
    expected = fixture_streaming._expected(paths)
    output = paths.output_parent / "v01-regression.jsonl"
    summary = streaming_v01.write_fh1_cadence_artifact_index_v01_atomic(
        v01_plan,
        v01_cut,
        paths.segment_paths,
        paths.receipt_paths,
        output_path=output,
        scratch_directory=paths.scratch_parent,
        sort_memory_budget_bytes=_small_sort_budget(expected),
        merge_fan_in=2,
        io_chunk_bytes=1,
    )
    assert output.read_bytes() == expected
    assert summary.jsonl_sha256 == hashlib.sha256(expected).hexdigest()
    assert type(v01_plan) is not plan_v02.FH1CadencePlanBundleV02

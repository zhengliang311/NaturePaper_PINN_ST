from __future__ import annotations

import ast
import hashlib
import inspect
import json
from collections import Counter
from dataclasses import FrozenInstanceError, is_dataclass
from pathlib import Path

import pytest

import cascade_pinn.evaluation.fh1_production_vertical_forecast_fixture_v01 as fixture
from cascade_pinn.evaluation.fh1_production_vertical_forecast_fixture_v01 import (
    FORECAST_PLAN_SOURCE_SCHEMA_VERSION,
    FH1ProductionVerticalForecastFixtureError,
    ForecastArmV01,
    ForecastFailureCategoryV01,
    IssueTimeForecastCellV01,
    IssueTimeForecastPlanV01,
    build_issue_time_forecast_plan_v01,
    build_issue_time_forecast_receipt_preimage_v01,
)
from cascade_pinn.evaluation.fh1_score_bridge import (
    ProbabilityResult,
    ProbabilityResultStatus,
)

EVENT_IDS = tuple(f"event-{index}" for index in range(1, 8))
REPEAT_IDS = ("repeat-1", "repeat-2")


class _TupleSubclass(tuple):
    pass


class _BytesSubclass(bytes):
    pass


class _StringSubclass(str):
    pass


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


def _source(
    seed: str = "forecast-seed",
    *,
    fixture_id: str = "urban-traffic-vertical-smoke",
) -> bytes:
    return _canonical(
        {
            "fixture_id": fixture_id,
            "probability_seed_sha256": hashlib.sha256(seed.encode("utf-8")).hexdigest(),
            "schema_version": FORECAST_PLAN_SOURCE_SCHEMA_VERSION,
            "source_kind": "ISSUE_TIME_SYNTHETIC_TRAFFIC_FORECAST_PARAMETERS",
        }
    )


def _plan(source_raw: bytes | None = None) -> IssueTimeForecastPlanV01:
    return build_issue_time_forecast_plan_v01(
        event_ids=EVENT_IDS,
        repeat_ids=REPEAT_IDS,
        plan_source_record_raw=_source() if source_raw is None else source_raw,
    )


def test_plan_is_deterministic_canonical_frozen_and_sorted() -> None:
    first = build_issue_time_forecast_plan_v01(
        event_ids=tuple(reversed(EVENT_IDS)),
        repeat_ids=tuple(reversed(REPEAT_IDS)),
        plan_source_record_raw=_source(),
    )
    second = _plan()

    assert is_dataclass(IssueTimeForecastPlanV01)
    assert is_dataclass(IssueTimeForecastCellV01)
    assert first.event_ids == EVENT_IDS
    assert first.repeat_ids == REPEAT_IDS
    assert tuple((cell.event_id, cell.repeat_id) for cell in first.cells) == tuple(
        (event_id, repeat_id) for event_id in EVENT_IDS for repeat_id in REPEAT_IDS
    )
    assert first.canonical_json_bytes() == second.canonical_json_bytes()
    assert (
        first.plan_sha256
        == second.plan_sha256
        == hashlib.sha256(first.canonical_json_bytes()).hexdigest()
    )
    assert first.plan_source_record_raw == _source()
    payload = json.loads(first.canonical_json_bytes())
    assert payload["authority"] == {
        "external_source_chronology_verified": False,
        "follow_up_blinding_verified": False,
        "opaque_source_semantics_verified": False,
        "scientific_evidence_established": False,
    }
    assert payload["limitations"] == [
        "EXTERNAL_SOURCE_CHRONOLOGY_NOT_VERIFIED",
        "FOLLOW_UP_BLINDING_NOT_EXTERNALLY_VERIFIED",
        "OPAQUE_SOURCE_SEMANTICS_NOT_VERIFIED",
        "SCIENTIFIC_EVIDENCE_NOT_ESTABLISHED",
    ]
    assert payload["status"] == "SOFTWARE_SMOKE_ONLY_NON_AUTHORIZING"
    assert payload["purpose"] == (
        "Deterministic paired urban-traffic forecast software fixture; not scientific evidence."
    )
    with pytest.raises(FrozenInstanceError):
        first.plan_sha256 = "0" * 64  # type: ignore[misc]
    with pytest.raises(TypeError, match="factory-issued"):
        IssueTimeForecastPlanV01()
    with pytest.raises(TypeError, match="factory-issued"):
        IssueTimeForecastCellV01()


def test_failure_categories_results_and_receipts_have_exact_cardinality() -> None:
    plan = _plan()
    category_counts = Counter(cell.failure_category for cell in plan.cells)
    assert category_counts == {
        ForecastFailureCategoryV01.NONE: 11,
        ForecastFailureCategoryV01.CANDIDATE_ONLY: 1,
        ForecastFailureCategoryV01.COMPARATOR_ONLY: 1,
        ForecastFailureCategoryV01.JOINT: 1,
    }

    results = tuple(
        result for cell in plan.cells for result in (cell.candidate_result, cell.comparator_result)
    )
    assert all(type(result) is ProbabilityResult for result in results)
    assert Counter(result.status for result in results) == {
        ProbabilityResultStatus.VALID: 24,
        ProbabilityResultStatus.FAILED: 4,
    }
    assert len({result.receipt_sha256 for result in results}) == 28
    assert all(result.probability is None or 0.0 <= result.probability <= 1.0 for result in results)


def test_each_failure_category_has_the_required_two_arm_status_pattern() -> None:
    expected = {
        ForecastFailureCategoryV01.NONE: (
            ProbabilityResultStatus.VALID,
            ProbabilityResultStatus.VALID,
        ),
        ForecastFailureCategoryV01.CANDIDATE_ONLY: (
            ProbabilityResultStatus.FAILED,
            ProbabilityResultStatus.VALID,
        ),
        ForecastFailureCategoryV01.COMPARATOR_ONLY: (
            ProbabilityResultStatus.VALID,
            ProbabilityResultStatus.FAILED,
        ),
        ForecastFailureCategoryV01.JOINT: (
            ProbabilityResultStatus.FAILED,
            ProbabilityResultStatus.FAILED,
        ),
    }
    for cell in _plan().cells:
        assert (cell.candidate_result.status, cell.comparator_result.status) == expected[
            cell.failure_category
        ]


def test_every_receipt_replays_from_the_public_canonical_preimage() -> None:
    plan = _plan()
    observed_categories: set[ForecastFailureCategoryV01] = set()
    for cell in plan.cells:
        observed_categories.add(cell.failure_category)
        for arm, result in (
            (ForecastArmV01.CANDIDATE, cell.candidate_result),
            (ForecastArmV01.COMPARATOR, cell.comparator_result),
        ):
            probability_hex = None if result.probability is None else result.probability.hex()
            preimage = build_issue_time_forecast_receipt_preimage_v01(
                plan_source_sha256=plan.plan_source_sha256,
                event_id=cell.event_id,
                repeat_id=cell.repeat_id,
                arm=arm,
                failure_category=cell.failure_category,
                probability_binary64_hex=probability_hex,
            )
            expected_preimage = _canonical(
                {
                    "arm": arm.value,
                    "event_id": cell.event_id,
                    "failure_category": cell.failure_category.value,
                    "plan_source_sha256": plan.plan_source_sha256,
                    "probability_binary64_hex": probability_hex,
                    "receipt_kind": (
                        "FAILURE"
                        if result.status is ProbabilityResultStatus.FAILED
                        else "PREDICTION_OUTPUT"
                    ),
                    "repeat_id": cell.repeat_id,
                    "schema_version": fixture.FORECAST_RECEIPT_PREIMAGE_SCHEMA_VERSION,
                }
            )
            assert preimage == expected_preimage
            assert hashlib.sha256(preimage).hexdigest() == result.receipt_sha256
    assert observed_categories == set(ForecastFailureCategoryV01)


def test_results_are_addressable_only_by_issue_time_roster_and_arm() -> None:
    plan = _plan()
    for cell in plan.cells:
        assert plan.cell_for(event_id=cell.event_id, repeat_id=cell.repeat_id) is cell
        assert (
            plan.result_for(
                event_id=cell.event_id,
                repeat_id=cell.repeat_id,
                arm=ForecastArmV01.CANDIDATE,
            )
            is cell.candidate_result
        )
        assert (
            plan.result_for(
                event_id=cell.event_id,
                repeat_id=cell.repeat_id,
                arm=ForecastArmV01.COMPARATOR,
            )
            is cell.comparator_result
        )
    with pytest.raises(FH1ProductionVerticalForecastFixtureError, match="outside"):
        plan.cell_for(event_id="event-absent", repeat_id=REPEAT_IDS[0])
    with pytest.raises(TypeError, match="exact ForecastArmV01"):
        plan.result_for(
            event_id=EVENT_IDS[0],
            repeat_id=REPEAT_IDS[0],
            arm="CANDIDATE",  # type: ignore[arg-type]
        )


@pytest.mark.parametrize(
    ("field", "bad_value", "message"),
    (
        ("event_ids", list(EVENT_IDS), "exact tuple"),
        ("event_ids", _TupleSubclass(EVENT_IDS), "exact tuple"),
        ("event_ids", EVENT_IDS[:-1], "exactly 7"),
        ("event_ids", EVENT_IDS[:-1] + (EVENT_IDS[0],), "duplicates"),
        ("event_ids", EVENT_IDS[:-1] + (1,), "exact string"),
        ("event_ids", EVENT_IDS[:-1] + (_StringSubclass("event-7"),), "exact string"),
        ("repeat_ids", list(REPEAT_IDS), "exact tuple"),
        ("repeat_ids", (REPEAT_IDS[0], REPEAT_IDS[0]), "duplicates"),
        ("repeat_ids", (REPEAT_IDS[0],), "exactly 2"),
    ),
)
def test_rosters_reject_nonexact_types_lengths_and_duplicates(
    field: str,
    bad_value: object,
    message: str,
) -> None:
    arguments: dict[str, object] = {
        "event_ids": EVENT_IDS,
        "repeat_ids": REPEAT_IDS,
        "plan_source_record_raw": _source(),
    }
    arguments[field] = bad_value
    expected_error = TypeError if "exact" in message and "exactly" not in message else ValueError
    with pytest.raises(expected_error, match=message):
        build_issue_time_forecast_plan_v01(**arguments)  # type: ignore[arg-type]


def test_source_requires_exact_immutable_canonical_bytes_and_frozen_schema() -> None:
    with pytest.raises(TypeError, match="immutable exact bytes"):
        build_issue_time_forecast_plan_v01(
            event_ids=EVENT_IDS,
            repeat_ids=REPEAT_IDS,
            plan_source_record_raw=bytearray(_source()),  # type: ignore[arg-type]
        )
    with pytest.raises(TypeError, match="immutable exact bytes"):
        build_issue_time_forecast_plan_v01(
            event_ids=EVENT_IDS,
            repeat_ids=REPEAT_IDS,
            plan_source_record_raw=_BytesSubclass(_source()),
        )
    with pytest.raises(FH1ProductionVerticalForecastFixtureError, match="canonical JSON"):
        _plan(_source().rstrip(b"\n") + b" \n")

    payload = json.loads(_source())
    payload["source_kind"] = "FOLLOW_UP_RESULT"
    with pytest.raises(FH1ProductionVerticalForecastFixtureError, match="source kind"):
        _plan(_canonical(payload))

    duplicate_source = (
        b'{"fixture_id":"a","fixture_id":"b","probability_seed_sha256":"'
        + b"0" * 64
        + b'","schema_version":"FH1-PRODUCTION-VERTICAL-FORECAST-SOURCE-v0.1",'
        + b'"source_kind":"ISSUE_TIME_SYNTHETIC_TRAFFIC_FORECAST_PARAMETERS"}\n'
    )
    with pytest.raises(FH1ProductionVerticalForecastFixtureError, match="duplicate"):
        _plan(duplicate_source)

    for nonfinite in (b"NaN", b"Infinity", b"-Infinity"):
        nonfinite_source = (
            b'{"fixture_id":"urban-traffic-vertical-smoke",'
            b'"probability_seed_sha256":'
            + nonfinite
            + b',"schema_version":"FH1-PRODUCTION-VERTICAL-FORECAST-SOURCE-v0.1",'
            b'"source_kind":"ISSUE_TIME_SYNTHETIC_TRAFFIC_FORECAST_PARAMETERS"}\n'
        )
        with pytest.raises(
            FH1ProductionVerticalForecastFixtureError,
            match="non-finite",
        ):
            _plan(nonfinite_source)


def test_source_change_changes_binding_and_forecast_plan_without_future_inputs() -> None:
    first = _plan(_source("seed-one"))
    second = _plan(_source("seed-two"))
    assert first.plan_source_sha256 != second.plan_source_sha256
    assert first.plan_sha256 != second.plan_sha256
    assert first.canonical_json_bytes() != second.canonical_json_bytes()
    assert tuple(cell.failure_category for cell in first.cells) == tuple(
        cell.failure_category for cell in second.cells
    )
    assert any(
        left.candidate_result.probability != right.candidate_result.probability
        for left, right in zip(first.cells, second.cells, strict=True)
        if left.candidate_result.status is ProbabilityResultStatus.VALID
    )


def test_fixture_identity_changes_receipts_but_not_probabilities_for_the_same_seed() -> None:
    first = _plan(_source("shared-seed", fixture_id="traffic-smoke-a"))
    second = _plan(_source("shared-seed", fixture_id="traffic-smoke-b"))

    first_valid_probability_bytes = tuple(
        result.probability.hex()
        for cell in first.cells
        for result in (cell.candidate_result, cell.comparator_result)
        if result.status is ProbabilityResultStatus.VALID and result.probability is not None
    )
    second_valid_probability_bytes = tuple(
        result.probability.hex()
        for cell in second.cells
        for result in (cell.candidate_result, cell.comparator_result)
        if result.status is ProbabilityResultStatus.VALID and result.probability is not None
    )
    assert first_valid_probability_bytes == second_valid_probability_bytes
    assert first.plan_source_sha256 != second.plan_source_sha256
    assert first.plan_sha256 != second.plan_sha256
    first_receipts = tuple(
        result.receipt_sha256
        for cell in first.cells
        for result in (cell.candidate_result, cell.comparator_result)
    )
    second_receipts = tuple(
        result.receipt_sha256
        for cell in second.cells
        for result in (cell.candidate_result, cell.comparator_result)
    )
    assert all(left != right for left, right in zip(first_receipts, second_receipts, strict=True))


@pytest.mark.parametrize(
    ("field", "bad_value", "message"),
    (
        ("plan_source_sha256", _StringSubclass("0" * 64), "exact string"),
        ("event_id", _StringSubclass("event-1"), "exact string"),
        ("repeat_id", _StringSubclass("repeat-1"), "exact string"),
        ("arm", "CANDIDATE", "exact ForecastArmV01"),
        ("failure_category", "NONE", "exact ForecastFailureCategoryV01"),
        (
            "probability_binary64_hex",
            _StringSubclass((0.5).hex()),
            "exact string",
        ),
    ),
)
def test_receipt_preimage_rejects_subclasses_and_enum_proxies(
    field: str,
    bad_value: object,
    message: str,
) -> None:
    arguments: dict[str, object] = {
        "plan_source_sha256": "0" * 64,
        "event_id": "event-1",
        "repeat_id": "repeat-1",
        "arm": ForecastArmV01.CANDIDATE,
        "failure_category": ForecastFailureCategoryV01.NONE,
        "probability_binary64_hex": (0.5).hex(),
    }
    arguments[field] = bad_value
    with pytest.raises(TypeError, match=message):
        build_issue_time_forecast_receipt_preimage_v01(**arguments)  # type: ignore[arg-type]


def test_source_attachment_and_canonical_bytes_drift_fail_closed() -> None:
    plan = _plan()
    object.__setattr__(plan, "_plan_source_record_raw", _source("drifted"))
    with pytest.raises(FH1ProductionVerticalForecastFixtureError, match="source binding"):
        plan.canonical_json_bytes()

    plan = _plan()
    object.__setattr__(plan, "_canonical_bytes", plan._canonical_bytes + b" ")
    with pytest.raises(FH1ProductionVerticalForecastFixtureError, match="canonical JSON"):
        plan.canonical_json_bytes()

    plan = _plan()
    payload = json.loads(plan.canonical_json_bytes())
    payload["unexpected"] = "field"
    object.__setattr__(plan, "_canonical_bytes", _canonical(payload))
    with pytest.raises(FH1ProductionVerticalForecastFixtureError, match="unexpected schema"):
        plan.canonical_json_bytes()

    plan = _plan()
    payload = json.loads(plan.canonical_json_bytes())
    payload["authority"]["scientific_evidence_established"] = True
    object.__setattr__(plan, "_canonical_bytes", _canonical(payload))
    with pytest.raises(FH1ProductionVerticalForecastFixtureError, match="authority"):
        plan.canonical_json_bytes()

    plan = _plan()
    payload = json.loads(plan.canonical_json_bytes())
    payload["limitations"] = payload["limitations"][:-1]
    object.__setattr__(plan, "_canonical_bytes", _canonical(payload))
    with pytest.raises(FH1ProductionVerticalForecastFixtureError, match="limitations"):
        plan.canonical_json_bytes()

    for field in ("status", "purpose"):
        plan = _plan()
        payload = json.loads(plan.canonical_json_bytes())
        payload[field] = f"DRIFTED-{field}"
        object.__setattr__(plan, "_canonical_bytes", _canonical(payload))
        with pytest.raises(FH1ProductionVerticalForecastFixtureError, match=field):
            plan.canonical_json_bytes()


def test_plan_digest_provenance_and_nested_cell_tampering_fail_closed() -> None:
    plan = _plan()
    object.__setattr__(plan, "plan_source_sha256", _StringSubclass(plan.plan_source_sha256))
    with pytest.raises(TypeError, match="exact string"):
        plan.canonical_json_bytes()

    plan = _plan()
    object.__setattr__(plan, "plan_sha256", _StringSubclass(plan.plan_sha256))
    with pytest.raises(TypeError, match="exact string"):
        plan.canonical_json_bytes()

    plan = _plan()
    object.__setattr__(plan, "_provenance", object())
    with pytest.raises(FH1ProductionVerticalForecastFixtureError, match="factory-issued"):
        plan.canonical_json_bytes()

    plan = _plan()
    object.__setattr__(plan.cells[0], "_provenance", object())
    with pytest.raises(FH1ProductionVerticalForecastFixtureError, match="non-factory cell"):
        plan.canonical_json_bytes()

    plan = _plan()
    object.__setattr__(plan.cells[0], "event_id", _StringSubclass(plan.cells[0].event_id))
    with pytest.raises(TypeError, match="exact string"):
        plan.canonical_json_bytes()

    plan = _plan()
    object.__setattr__(plan.cells[3], "candidate_result", plan.cells[3].comparator_result)
    with pytest.raises(FH1ProductionVerticalForecastFixtureError, match="result drifted"):
        plan.canonical_json_bytes()


def test_module_has_no_follow_up_or_private_production_dependency() -> None:
    source_path = Path(inspect.getsourcefile(fixture) or "")
    tree = ast.parse(source_path.read_text(encoding="utf-8"))
    forbidden_fragments = {
        "assessment",
        "endpoint",
        "evidence",
        "outcome",
        "spillback",
    }
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported_names = tuple(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported_names = ((node.module or ""), *(alias.name for alias in node.names))
        else:
            continue
        lowered = tuple(name.lower() for name in imported_names)
        assert not any(fragment in name for fragment in forbidden_fragments for name in lowered)
        if isinstance(node, ast.ImportFrom) and node.module == "fh1_score_bridge":
            assert all(not alias.name.startswith("_") for alias in node.names)

    public_signatures = (
        inspect.signature(build_issue_time_forecast_plan_v01),
        inspect.signature(build_issue_time_forecast_receipt_preimage_v01),
    )
    parameter_names = {
        parameter_name for signature in public_signatures for parameter_name in signature.parameters
    }
    assert not parameter_names & forbidden_fragments

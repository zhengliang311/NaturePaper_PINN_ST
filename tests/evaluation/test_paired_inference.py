from __future__ import annotations

import hashlib
import inspect
import json
import math
from dataclasses import replace

import numpy as np
import pytest

from cascade_pinn.evaluation import (
    EnvironmentReliability,
    InferenceIdentityRecords,
    PairedEffects,
    UnitEffects,
    cluster_robust_paired_mean,
    clustered_equivalence_test,
    clustered_superiority_test,
    collapse_algorithmic_repeats,
    direction_normalized_paired_effects,
    holm_adjust,
    paired_environment_interaction,
)
from cascade_pinn.evaluation.paired_inference import (
    FH1_BRIER_METRIC_DEFINITION_RECORD,
    FH3_HARD_SAFETY_ENDPOINTS,
    fh1_brier_difference_superiority_test,
    fh2_equal_parent_cluster_relative_crps_diagnostic,
    fh3_raw_input_structural_conjunction,
)


def _scientific_design_record(
    scientific_unit_ids: tuple[str, ...],
    parent_cluster_ids: tuple[str, ...],
    city_ids: tuple[str, ...],
    repeat_roster: tuple[str, ...],
) -> bytes:
    payload = {
        "city_ids": list(city_ids),
        "parent_cluster_ids": list(parent_cluster_ids),
        "repeat_roster": list(repeat_roster),
        "schema_version": "PAIRED-CLUSTER-SCIENTIFIC-DESIGN-v0.1",
        "scientific_unit_ids": list(scientific_unit_ids),
    }
    return (
        json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode(
            "utf-8"
        )
        + b"\n"
    )


SCIENTIFIC_DESIGN_RECORD = _scientific_design_record(
    ("unit_0", "unit_1"),
    ("cluster_0", "cluster_1"),
    ("city_0", "city_0"),
    ("seed_1", "seed_2"),
)
METHOD_PAIR_RECORD = b'{"candidate":"pinn","comparator":"baseline"}\n'
METRIC_DEFINITION_RECORD = b'{"direction":"lower","metric":"system-time"}\n'
REFERENCE_ENVIRONMENT_RECORD = b'{"environment":"reference"}\n'
TARGET_ENVIRONMENT_RECORD = b'{"environment":"target"}\n'
SCIENTIFIC_DESIGN_SHA256 = hashlib.sha256(SCIENTIFIC_DESIGN_RECORD).hexdigest()
METHOD_PAIR_SHA256 = hashlib.sha256(METHOD_PAIR_RECORD).hexdigest()
METRIC_DEFINITION_SHA256 = hashlib.sha256(METRIC_DEFINITION_RECORD).hexdigest()
REFERENCE_ENVIRONMENT_SHA256 = hashlib.sha256(REFERENCE_ENVIRONMENT_RECORD).hexdigest()
TARGET_ENVIRONMENT_SHA256 = hashlib.sha256(TARGET_ENVIRONMENT_RECORD).hexdigest()


def _unit_effects(
    values: list[float],
    *,
    compute_environment_record: bytes = REFERENCE_ENVIRONMENT_RECORD,
    repeat_roster: tuple[str, ...] = ("seed_1", "seed_2"),
    candidate_failure_counts: tuple[int, ...] | None = None,
    comparator_failure_counts: tuple[int, ...] | None = None,
    joint_failure_counts: tuple[int, ...] | None = None,
    method_repeat_effects: list[list[float]] | None = None,
) -> UnitEffects:
    count = len(values)
    attempts = (len(repeat_roster),) * count
    candidate_failures = candidate_failure_counts or (0,) * count
    comparator_failures = comparator_failure_counts or (0,) * count
    joint_failures = joint_failure_counts or (0,) * count
    if method_repeat_effects is None:
        repeat_effects = np.repeat(
            np.asarray(values, dtype=np.float64)[:, None],
            len(repeat_roster),
            axis=1,
        )
        collapsed_values = np.asarray(values, dtype=np.float64)
    else:
        repeat_effects = np.asarray(method_repeat_effects, dtype=np.float64)
        assert repeat_effects.shape == (count, len(repeat_roster))
        collapsed_values = np.asarray(
            [
                math.fsum(float(value) for value in row) / len(repeat_roster)
                for row in repeat_effects
            ],
            dtype=np.float64,
        )
    candidate_masks = np.zeros((1, count, len(repeat_roster)), dtype=np.bool_)
    comparator_masks = np.zeros_like(candidate_masks)
    for position, (candidate_count, comparator_count, joint_count) in enumerate(
        zip(candidate_failures, comparator_failures, joint_failures, strict=True)
    ):
        candidate_masks[0, position, :joint_count] = True
        comparator_masks[0, position, :joint_count] = True
        candidate_only_end = joint_count + candidate_count - joint_count
        candidate_masks[0, position, joint_count:candidate_only_end] = True
        comparator_only_end = candidate_only_end + comparator_count - joint_count
        comparator_masks[0, position, candidate_only_end:comparator_only_end] = True
    candidate_scores = np.zeros_like(repeat_effects)
    comparator_scores = np.zeros_like(repeat_effects)
    for unit_position, row in enumerate(repeat_effects):
        for repeat_position, effect in enumerate(row):
            candidate_failed = candidate_masks[0, unit_position, repeat_position]
            comparator_failed = comparator_masks[0, unit_position, repeat_position]
            if candidate_failed and comparator_failed:
                candidate_scores[unit_position, repeat_position] = 0.0
                comparator_scores[unit_position, repeat_position] = 0.0
            elif candidate_failed:
                candidate_scores[unit_position, repeat_position] = 0.0
                comparator_scores[unit_position, repeat_position] = effect
            elif comparator_failed:
                candidate_scores[unit_position, repeat_position] = -effect
                comparator_scores[unit_position, repeat_position] = 0.0
            elif effect >= 0.0:
                candidate_scores[unit_position, repeat_position] = -effect
                comparator_scores[unit_position, repeat_position] = 0.0
            else:
                candidate_scores[unit_position, repeat_position] = 0.0
                comparator_scores[unit_position, repeat_position] = effect
    unit_ids = tuple(f"unit_{index}" for index in range(count))
    parent_ids = tuple(f"cluster_{index}" for index in range(count))
    city_ids = tuple(f"city_{index // 2}" for index in range(count))
    reliability = EnvironmentReliability(
        compute_environment_record=compute_environment_record,
        paired_attempts=sum(attempts),
        candidate_failures=sum(candidate_failures),
        comparator_failures=sum(comparator_failures),
        joint_failures=sum(joint_failures),
    )
    return UnitEffects(
        values=collapsed_values,
        repeat_effects=repeat_effects,
        environment_method_repeat_effects=repeat_effects[None, :, :],
        environment_candidate_scores=candidate_scores[None, :, :],
        environment_comparator_scores=comparator_scores[None, :, :],
        candidate_failure_masks=candidate_masks,
        comparator_failure_masks=comparator_masks,
        scientific_unit_ids=unit_ids,
        parent_cluster_ids=parent_ids,
        city_ids=city_ids,
        repeat_roster=repeat_roster,
        paired_attempt_counts=attempts,
        candidate_failure_counts=candidate_failures,
        comparator_failure_counts=comparator_failures,
        joint_failure_counts=joint_failures,
        identity_records=InferenceIdentityRecords(
            scientific_design_record=_scientific_design_record(
                unit_ids,
                parent_ids,
                city_ids,
                repeat_roster,
            ),
            method_pair_record=METHOD_PAIR_RECORD,
            metric_definition_record=METRIC_DEFINITION_RECORD,
        ),
        metric_direction="LOWER_IS_BETTER",
        failed_score=0.0,
        effect_kind="METHOD_EFFECT",
        environment_reliability=(reliability,),
    )


def _interaction_effects(values: list[float]) -> UnitEffects:
    reference = _unit_effects([0.0] * len(values))
    target = _unit_effects(values, compute_environment_record=TARGET_ENVIRONMENT_RECORD)
    return paired_environment_interaction(reference, target)


def _brier_unit_effects(values: list[float]) -> UnitEffects:
    base = _unit_effects(values)
    repeat_effects = base.environment_method_repeat_effects
    candidate_scores = np.zeros_like(repeat_effects)
    comparator_scores = np.array(repeat_effects, copy=True)
    return replace(
        base,
        environment_candidate_scores=candidate_scores,
        environment_comparator_scores=comparator_scores,
        identity_records=InferenceIdentityRecords(
            scientific_design_record=base.identity_records.scientific_design_record,
            method_pair_record=base.identity_records.method_pair_record,
            metric_definition_record=FH1_BRIER_METRIC_DEFINITION_RECORD,
        ),
        failed_score=1.0,
    )


def _paired_effects(values: list[float]) -> PairedEffects:
    effects = np.asarray(values, dtype=np.float64)
    candidate_scores = np.where(effects >= 0.0, -effects, 0.0)
    comparator_scores = np.where(effects >= 0.0, 0.0, effects)
    count = len(effects)
    return PairedEffects(
        values=effects,
        candidate_scores=candidate_scores,
        comparator_scores=comparator_scores,
        candidate_failed=np.zeros(count, dtype=np.bool_),
        comparator_failed=np.zeros(count, dtype=np.bool_),
        failed_score=0.0,
        metric_direction="LOWER_IS_BETTER",
    )


def _collapse(
    paired_effects: PairedEffects,
    *,
    scientific_unit_ids: tuple[str, ...],
    repeat_ids: tuple[str, ...],
    parent_cluster_ids: tuple[str, ...],
    city_ids: tuple[str, ...],
    compute_environment_record: bytes = REFERENCE_ENVIRONMENT_RECORD,
) -> UnitEffects:
    unit_order = tuple(sorted(set(scientific_unit_ids)))
    first_positions = tuple(scientific_unit_ids.index(unit) for unit in unit_order)
    collapsed_parents = tuple(parent_cluster_ids[position] for position in first_positions)
    collapsed_cities = tuple(city_ids[position] for position in first_positions)
    first_unit = unit_order[0]
    collapsed_repeat_roster = tuple(
        sorted(
            repeat
            for unit, repeat in zip(scientific_unit_ids, repeat_ids, strict=True)
            if unit == first_unit
        )
    )
    return collapse_algorithmic_repeats(
        paired_effects,
        scientific_unit_ids=scientific_unit_ids,
        repeat_ids=repeat_ids,
        parent_cluster_ids=parent_cluster_ids,
        city_ids=city_ids,
        identity_records=InferenceIdentityRecords(
            scientific_design_record=_scientific_design_record(
                unit_order,
                collapsed_parents,
                collapsed_cities,
                collapsed_repeat_roster,
            ),
            method_pair_record=METHOD_PAIR_RECORD,
            metric_definition_record=METRIC_DEFINITION_RECORD,
        ),
        compute_environment_record=compute_environment_record,
    )


def _collapse_repeat_rows(
    rows: list[list[float]],
    *,
    compute_environment_record: bytes,
) -> UnitEffects:
    row_count = len(rows)
    repeat_count = len(rows[0])
    flat = np.asarray(rows, dtype=np.float64).reshape(-1)
    paired = direction_normalized_paired_effects(
        np.zeros_like(flat),
        flat,
        candidate_success=np.ones(flat.shape, dtype=np.bool_),
        comparator_success=np.ones(flat.shape, dtype=np.bool_),
        failed_score=10.0,
        metric_direction="LOWER_IS_BETTER",
    )
    return _collapse(
        paired,
        scientific_unit_ids=tuple(
            f"unit_{unit}" for unit in range(row_count) for _ in range(repeat_count)
        ),
        repeat_ids=tuple(
            f"seed_{repeat}" for _ in range(row_count) for repeat in range(repeat_count)
        ),
        parent_cluster_ids=tuple(
            f"cluster_{unit}" for unit in range(row_count) for _ in range(repeat_count)
        ),
        city_ids=tuple(
            f"city_{unit // 2}" for unit in range(row_count) for _ in range(repeat_count)
        ),
        compute_environment_record=compute_environment_record,
    )


def test_failed_runs_receive_symmetric_prespecified_worst_score() -> None:
    result = direction_normalized_paired_effects(
        [1.0, np.nan, np.nan],
        [2.0, 2.0, np.nan],
        candidate_success=np.array([True, False, False]),
        comparator_success=np.array([True, True, False]),
        failed_score=10.0,
        metric_direction="LOWER_IS_BETTER",
    )

    assert np.array_equal(result.values, np.array([1.0, -8.0, 0.0]))
    assert result.n_pairs == 3
    assert result.n_candidate_failed == 2
    assert result.n_comparator_failed == 1
    assert result.n_both_failed == 1
    assert np.array_equal(result.candidate_scores, np.array([1.0, 10.0, 10.0]))
    assert np.array_equal(result.comparator_scores, np.array([2.0, 2.0, 10.0]))
    with pytest.raises(ValueError, match="read-only"):
        result.values[0] = 0.0
    with pytest.raises(ValueError, match="read-only"):
        result.candidate_scores[0] = 0.0


def test_failure_score_boundary_can_produce_a_retained_zero_contrast() -> None:
    result = direction_normalized_paired_effects(
        [np.nan],
        [10.0],
        candidate_success=np.array([False]),
        comparator_success=np.array([True]),
        failed_score=10.0,
        metric_direction="LOWER_IS_BETTER",
    )

    assert result.values[0] == 0.0
    assert result.n_candidate_failed == 1
    assert result.n_comparator_failed == 0


def test_public_effect_records_reject_failure_favouring_candidate() -> None:
    with pytest.raises(ValueError, match="no better"):
        PairedEffects(
            values=np.asarray([1.0]),
            candidate_scores=np.asarray([10.0]),
            comparator_scores=np.asarray([11.0]),
            candidate_failed=np.asarray([True]),
            comparator_failed=np.asarray([False]),
            failed_score=10.0,
            metric_direction="LOWER_IS_BETTER",
        )

    with pytest.raises(ValueError, match="no better"):
        _unit_effects(
            [1000.0],
            candidate_failure_counts=(1,),
        )


def test_public_effect_records_retain_exact_failure_score_assignment() -> None:
    with pytest.raises(ValueError, match="exactly equal failed_score"):
        PairedEffects(
            values=np.asarray([-9.0]),
            candidate_scores=np.asarray([9.0]),
            comparator_scores=np.asarray([0.0]),
            candidate_failed=np.asarray([True]),
            comparator_failed=np.asarray([False]),
            failed_score=10.0,
            metric_direction="LOWER_IS_BETTER",
        )

    base = _unit_effects(
        [-0.4],
        candidate_failure_counts=(1,),
        method_repeat_effects=[[-0.4, -0.4]],
    )
    weakened_scores = np.array(base.environment_candidate_scores, copy=True)
    weakened_scores[0, 0, 0] = -0.1
    with pytest.raises(ValueError, match="exactly equal failed_score"):
        replace(base, environment_candidate_scores=weakened_scores)


def test_retained_evidence_arrays_cannot_be_made_writeable_again() -> None:
    paired = direction_normalized_paired_effects(
        [1.0, np.nan],
        [2.0, 2.0],
        candidate_success=np.array([True, False]),
        comparator_success=np.array([True, True]),
        failed_score=10.0,
        metric_direction="LOWER_IS_BETTER",
    )
    unit = _collapse(
        paired,
        scientific_unit_ids=("u1", "u1"),
        repeat_ids=("seed1", "seed2"),
        parent_cluster_ids=("p1", "p1"),
        city_ids=("c1", "c1"),
    )
    arrays = (
        paired.values,
        paired.candidate_scores,
        paired.comparator_scores,
        paired.candidate_failed,
        paired.comparator_failed,
        unit.values,
        unit.repeat_effects,
        unit.environment_method_repeat_effects,
        unit.environment_candidate_scores,
        unit.environment_comparator_scores,
        unit.candidate_failure_masks,
        unit.comparator_failure_masks,
        holm_adjust([0.01, 0.02]),
    )

    for array in arrays:
        assert array.flags.writeable is False
        with pytest.raises(ValueError, match="WRITEABLE"):
            array.setflags(write=True)


def test_inference_revalidates_postconstruction_slot_mutation() -> None:
    method_effects = _unit_effects([0.0] * 8)
    object.__setattr__(method_effects, "values", np.full(8, 1000.0))
    with pytest.raises(ValueError, match="collapsed repeat effects"):
        clustered_superiority_test(
            method_effects,
            minimum_effect=0.20,
            cluster_level="PARENT_CLUSTER",
            minimum_clusters=8,
            maximum_candidate_failure_rate=0.10,
            alpha=0.025,
        )

    interaction = _interaction_effects([-1.0, 1.0] * 4)
    object.__setattr__(interaction, "values", np.zeros(8))
    object.__setattr__(interaction, "repeat_effects", np.zeros((8, 2)))
    with pytest.raises(ValueError, match="environment-interaction evidence"):
        clustered_equivalence_test(
            interaction,
            equivalence_margin=0.10,
            cluster_level="PARENT_CLUSTER",
            minimum_clusters=8,
            maximum_candidate_failure_rate=0.10,
            maximum_comparator_failure_rate=0.10,
            absolute_interaction_quantile=0.95,
            maximum_absolute_interaction_at_quantile=0.10,
            absolute_repeat_interaction_quantile=0.95,
            maximum_absolute_repeat_interaction_at_quantile=0.10,
            alpha=0.05,
        )


def test_inference_revalidates_generated_setstate_mutation() -> None:
    method_effects = _unit_effects([0.0] * 8)
    state = method_effects.__getstate__()
    state[UnitEffects.__slots__.index("values")] = np.full(8, 1000.0)
    method_effects.__setstate__(state)

    with pytest.raises(ValueError, match="collapsed repeat effects"):
        cluster_robust_paired_mean(
            method_effects,
            cluster_level="PARENT_CLUSTER",
            minimum_clusters=8,
        )


def test_repeat_collapse_revalidates_postconstruction_paired_effects() -> None:
    paired = _paired_effects([1.0, 2.0])
    object.__setattr__(paired, "values", np.asarray([1000.0, 1000.0]))
    with pytest.raises(ValueError, match="retained penalized scores"):
        _collapse(
            paired,
            scientific_unit_ids=("u1", "u1"),
            repeat_ids=("s1", "s2"),
            parent_cluster_ids=("p1", "p1"),
            city_ids=("c1", "c1"),
        )


def test_failure_score_must_be_worst_on_declared_metric_scale() -> None:
    with pytest.raises(ValueError, match="no better"):
        direction_normalized_paired_effects(
            [5.0],
            [4.0],
            candidate_success=np.array([True]),
            comparator_success=np.array([True]),
            failed_score=3.0,
            metric_direction="LOWER_IS_BETTER",
        )

    higher = direction_normalized_paired_effects(
        [2.0, np.nan],
        [1.0, np.nan],
        candidate_success=np.array([True, False]),
        comparator_success=np.array([True, False]),
        failed_score=0.0,
        metric_direction="HIGHER_IS_BETTER",
    )
    assert np.array_equal(higher.values, np.array([1.0, 0.0]))


def test_repeats_are_collapsed_without_losing_roster_or_failures() -> None:
    paired = direction_normalized_paired_effects(
        [0.0, np.nan, 0.0, np.nan],
        [1.0, 3.0, 2.0, np.nan],
        candidate_success=np.array([True, False, True, False]),
        comparator_success=np.array([True, True, True, False]),
        failed_score=10.0,
        metric_direction="LOWER_IS_BETTER",
    )
    result = _collapse(
        paired,
        scientific_unit_ids=("u1", "u1", "u2", "u2"),
        repeat_ids=("seed1", "seed2", "seed1", "seed2"),
        parent_cluster_ids=("p1", "p1", "p2", "p2"),
        city_ids=("c1", "c1", "c1", "c1"),
    )

    assert result.n_scientific_units == 2
    assert result.scientific_unit_ids == ("u1", "u2")
    assert result.repeat_roster == ("seed1", "seed2")
    assert result.paired_attempt_counts == (2, 2)
    assert result.candidate_failure_counts == (1, 1)
    assert result.comparator_failure_counts == (0, 1)
    assert result.joint_failure_counts == (0, 1)
    assert np.array_equal(result.values, np.array([-3.0, 1.0]))
    expected_design_record = _scientific_design_record(
        ("u1", "u2"),
        ("p1", "p2"),
        ("c1", "c1"),
        ("seed1", "seed2"),
    )
    assert result.scientific_design_sha256 == hashlib.sha256(expected_design_record).hexdigest()
    assert result.method_pair_sha256 == hashlib.sha256(METHOD_PAIR_RECORD).hexdigest()
    assert result.metric_definition_sha256 == hashlib.sha256(METRIC_DEFINITION_RECORD).hexdigest()
    assert (
        result.environment_reliability[0].compute_environment_sha256
        == hashlib.sha256(REFERENCE_ENVIRONMENT_RECORD).hexdigest()
    )


def test_identity_bindings_require_exact_records_and_recompute_changed_digest() -> None:
    assert "scientific_design_sha256" not in inspect.signature(UnitEffects).parameters
    assert "method_pair_sha256" not in inspect.signature(UnitEffects).parameters
    assert "metric_definition_sha256" not in inspect.signature(UnitEffects).parameters
    assert "compute_environment_sha256" not in inspect.signature(EnvironmentReliability).parameters
    with pytest.raises(TypeError, match="exact artifact bytes"):
        InferenceIdentityRecords(
            scientific_design_record="not-bytes",  # type: ignore[arg-type]
            method_pair_record=METHOD_PAIR_RECORD,
            metric_definition_record=METRIC_DEFINITION_RECORD,
        )

    original = InferenceIdentityRecords(
        scientific_design_record=SCIENTIFIC_DESIGN_RECORD,
        method_pair_record=METHOD_PAIR_RECORD,
        metric_definition_record=METRIC_DEFINITION_RECORD,
    )
    changed = InferenceIdentityRecords(
        scientific_design_record=SCIENTIFIC_DESIGN_RECORD + b" ",
        method_pair_record=METHOD_PAIR_RECORD,
        metric_definition_record=METRIC_DEFINITION_RECORD,
    )
    assert original.scientific_design_sha256 != changed.scientific_design_sha256


def test_provenance_records_reject_digest_overriding_subclasses() -> None:
    class ForgedIdentityRecords(InferenceIdentityRecords):
        @property
        def scientific_design_sha256(self) -> str:
            return "0" * 64

    class ForgedEnvironmentReliability(EnvironmentReliability):
        @property
        def compute_environment_sha256(self) -> str:
            return "1" * 64

    base = _unit_effects([1.0, 2.0])
    forged_identity = ForgedIdentityRecords(
        scientific_design_record=SCIENTIFIC_DESIGN_RECORD,
        method_pair_record=METHOD_PAIR_RECORD,
        metric_definition_record=METRIC_DEFINITION_RECORD,
    )
    with pytest.raises(TypeError, match="exact InferenceIdentityRecords"):
        replace(base, identity_records=forged_identity)

    forged_environment = ForgedEnvironmentReliability(
        compute_environment_record=REFERENCE_ENVIRONMENT_RECORD,
        paired_attempts=4,
        candidate_failures=0,
        comparator_failures=0,
        joint_failures=0,
    )
    with pytest.raises(TypeError, match="exact EnvironmentReliability"):
        replace(base, environment_reliability=(forged_environment,))

    assert (
        base.environment_reliability[0].compute_environment_sha256
        == hashlib.sha256(REFERENCE_ENVIRONMENT_RECORD).hexdigest()
    )


def test_repeat_collapse_rejects_missing_roster_and_duplicate_cells() -> None:
    with pytest.raises(ValueError, match="same complete repeat roster"):
        _collapse(
            _paired_effects([1.0, 2.0, 3.0]),
            scientific_unit_ids=("u1", "u1", "u2"),
            repeat_ids=("s1", "s2", "s1"),
            parent_cluster_ids=("p1", "p1", "p2"),
            city_ids=("c1", "c1", "c1"),
        )
    with pytest.raises(ValueError, match="must be unique"):
        _collapse(
            _paired_effects([1.0, 2.0]),
            scientific_unit_ids=("u1", "u1"),
            repeat_ids=("s1", "s1"),
            parent_cluster_ids=("p1", "p1"),
            city_ids=("c1", "c1"),
        )


def test_parent_cluster_must_be_nested_in_exactly_one_city() -> None:
    with pytest.raises(ValueError, match="nested within exactly one city"):
        replace(
            _unit_effects([1.0, 2.0]),
            parent_cluster_ids=("reused_local_id", "reused_local_id"),
            city_ids=("city_1", "city_2"),
        )


def test_scientific_design_record_binds_unit_hierarchy_and_repeat_roster() -> None:
    interaction = _interaction_effects([-0.1, 0.1] * 4)
    parent_ids = ("parent_a",) * 4 + ("parent_b",) * 4
    city_ids = ("city_a",) * 8
    interaction = replace(
        interaction,
        parent_cluster_ids=parent_ids,
        city_ids=city_ids,
        identity_records=replace(
            interaction.identity_records,
            scientific_design_record=_scientific_design_record(
                interaction.scientific_unit_ids,
                parent_ids,
                city_ids,
                interaction.repeat_roster,
            ),
        ),
    )
    object.__setattr__(
        interaction,
        "parent_cluster_ids",
        tuple(f"forged_parent_{index}" for index in range(8)),
    )

    with pytest.raises(ValueError, match="hierarchy differs"):
        clustered_equivalence_test(
            interaction,
            equivalence_margin=0.10,
            cluster_level="PARENT_CLUSTER",
            minimum_clusters=2,
            maximum_candidate_failure_rate=0.10,
            maximum_comparator_failure_rate=0.10,
            absolute_interaction_quantile=0.95,
            maximum_absolute_interaction_at_quantile=0.10,
            absolute_repeat_interaction_quantile=0.95,
            maximum_absolute_repeat_interaction_at_quantile=0.10,
            alpha=0.05,
        )

    base = _unit_effects([1.0, 2.0])
    with pytest.raises(ValueError, match="unexpected schema"):
        replace(
            base,
            identity_records=replace(
                base.identity_records,
                scientific_design_record=b'{"design":"unbound"}\n',
            ),
        )


def test_failure_counts_must_obey_inclusion_exclusion() -> None:
    with pytest.raises(ValueError, match="inclusion-exclusion"):
        EnvironmentReliability(
            compute_environment_record=REFERENCE_ENVIRONMENT_RECORD,
            paired_attempts=1,
            candidate_failures=1,
            comparator_failures=1,
            joint_failures=0,
        )


def test_cluster_robust_mean_counts_units_and_top_level_clusters() -> None:
    result = cluster_robust_paired_mean(
        _unit_effects([1.0, 2.0, 3.0, 4.0]),
        cluster_level="PARENT_CLUSTER",
        minimum_clusters=4,
    )

    assert result.estimate == pytest.approx(2.5)
    assert result.standard_error == pytest.approx(np.sqrt(5.0 / 12.0))
    assert result.n_scientific_units == 4
    assert result.n_inference_clusters == 4
    assert result.degrees_of_freedom == 3
    assert result.candidate_failure_rate == 0.0
    assert result.confidence_interval_low < result.estimate < result.confidence_interval_high


def test_cluster_robust_mean_aggregates_unequal_parent_and_city_clusters() -> None:
    base = _unit_effects([1.0, 2.0, 4.0, 8.0, 16.0])
    parent_ids = ("parent_a", "parent_a", "parent_b", "parent_b", "parent_c")
    city_ids = ("city_x", "city_x", "city_x", "city_x", "city_y")
    grouped = replace(
        base,
        parent_cluster_ids=parent_ids,
        city_ids=city_ids,
        identity_records=replace(
            base.identity_records,
            scientific_design_record=_scientific_design_record(
                base.scientific_unit_ids,
                parent_ids,
                city_ids,
                base.repeat_roster,
            ),
        ),
    )
    parent = cluster_robust_paired_mean(
        grouped,
        cluster_level="PARENT_CLUSTER",
        minimum_clusters=3,
    )
    city = cluster_robust_paired_mean(
        grouped,
        cluster_level="CITY",
        minimum_clusters=2,
    )

    assert parent.estimate == pytest.approx(6.2)
    assert parent.standard_error == pytest.approx(np.sqrt(11.0736))
    assert parent.n_inference_clusters == 3
    assert city.standard_error == pytest.approx(np.sqrt(15.3664))
    assert city.n_inference_clusters == 2


def test_cluster_robust_mean_fails_when_prespecified_cluster_minimum_is_unmet() -> None:
    with pytest.raises(ValueError, match="pre-specified minimum"):
        cluster_robust_paired_mean(
            _unit_effects([1.0, 2.0, 3.0, 4.0]),
            cluster_level="CITY",
            minimum_clusters=3,
        )


def test_cluster_robust_mean_fails_closed_on_extreme_value_overflow() -> None:
    with pytest.raises(FloatingPointError, match="overflowed|non-finite"):
        cluster_robust_paired_mean(
            _unit_effects([1.0e308, -1.0e308]),
            cluster_level="PARENT_CLUSTER",
            minimum_clusters=2,
        )


def test_environment_interaction_requires_exact_roster_hierarchy_and_identity() -> None:
    reference = _unit_effects([0.3, 0.4, 0.5, 0.6])
    target = _unit_effects(
        [0.4, 0.3, 0.5, 0.8], compute_environment_record=TARGET_ENVIRONMENT_RECORD
    )
    interaction = paired_environment_interaction(reference, target)

    assert np.allclose(interaction.values, np.array([0.1, -0.1, 0.0, 0.2]))
    assert len(interaction.environment_reliability) == 2
    with pytest.raises(ValueError, match="hierarchy"):
        paired_environment_interaction(
            reference,
            replace(target, parent_cluster_ids=("different",) + target.parent_cluster_ids[1:]),
        )
    with pytest.raises(ValueError, match="repeat roster"):
        paired_environment_interaction(
            reference,
            replace(target, repeat_roster=("different_seed_1", "different_seed_2")),
        )
    with pytest.raises(ValueError, match="method-pair identity"):
        paired_environment_interaction(
            reference,
            replace(
                target,
                identity_records=replace(
                    target.identity_records,
                    method_pair_record=b'{"candidate":"different"}\n',
                ),
            ),
        )
    with pytest.raises(ValueError, match="metric definition"):
        paired_environment_interaction(
            reference,
            replace(
                target,
                identity_records=replace(
                    target.identity_records,
                    metric_definition_record=b'{"metric":"different"}\n',
                ),
            ),
        )
    same_environment = EnvironmentReliability(
        compute_environment_record=REFERENCE_ENVIRONMENT_RECORD,
        paired_attempts=target.environment_reliability[0].paired_attempts,
        candidate_failures=0,
        comparator_failures=0,
        joint_failures=0,
    )
    with pytest.raises(ValueError, match="must differ"):
        paired_environment_interaction(
            reference,
            replace(target, environment_reliability=(same_environment,)),
        )


def test_machine_interaction_equivalence_uses_tost_not_nonsignificance() -> None:
    stable = clustered_equivalence_test(
        _interaction_effects([-0.01, 0.01, -0.02, 0.02, 0.0, 0.01, -0.01, 0.0]),
        equivalence_margin=0.10,
        cluster_level="PARENT_CLUSTER",
        minimum_clusters=8,
        maximum_candidate_failure_rate=0.10,
        maximum_comparator_failure_rate=0.10,
        absolute_interaction_quantile=0.95,
        maximum_absolute_interaction_at_quantile=0.10,
        absolute_repeat_interaction_quantile=0.95,
        maximum_absolute_repeat_interaction_at_quantile=0.10,
        alpha=0.05,
    )
    assert stable.equivalent is True
    assert stable.reliability_eligible is True
    assert stable.interval_low > -0.10
    assert stable.interval_high < 0.10

    imprecise = _interaction_effects([-1.0, 1.0, -1.0, 1.0, -1.0, 1.0, -1.0, 1.0])
    difference_test = cluster_robust_paired_mean(
        imprecise,
        cluster_level="PARENT_CLUSTER",
        minimum_clusters=8,
    )
    equivalence_test = clustered_equivalence_test(
        imprecise,
        equivalence_margin=0.10,
        cluster_level="PARENT_CLUSTER",
        minimum_clusters=8,
        maximum_candidate_failure_rate=0.10,
        maximum_comparator_failure_rate=0.10,
        absolute_interaction_quantile=0.95,
        maximum_absolute_interaction_at_quantile=0.10,
        absolute_repeat_interaction_quantile=0.95,
        maximum_absolute_repeat_interaction_at_quantile=0.10,
        alpha=0.05,
    )
    assert difference_test.two_sided_p_value == pytest.approx(1.0)
    assert equivalence_test.equivalent is False


def test_average_machine_equivalence_cannot_hide_opposite_unit_shifts() -> None:
    cancelling = _interaction_effects([-0.5, 0.5] * 50)
    result = clustered_equivalence_test(
        cancelling,
        equivalence_margin=0.10,
        cluster_level="PARENT_CLUSTER",
        minimum_clusters=100,
        maximum_candidate_failure_rate=0.10,
        maximum_comparator_failure_rate=0.10,
        absolute_interaction_quantile=0.95,
        maximum_absolute_interaction_at_quantile=0.10,
        absolute_repeat_interaction_quantile=0.95,
        maximum_absolute_repeat_interaction_at_quantile=0.10,
        alpha=0.05,
    )

    assert result.interval_low > -0.10
    assert result.interval_high < 0.10
    assert result.observed_absolute_interaction_quantile == pytest.approx(0.5)
    assert result.heterogeneity_eligible is False
    assert result.equivalent is False


def test_repeat_level_machine_shifts_cannot_cancel_before_stability_guard() -> None:
    reference = _collapse_repeat_rows(
        [[0.0, 0.0] for _ in range(8)],
        compute_environment_record=REFERENCE_ENVIRONMENT_RECORD,
    )
    target = _collapse_repeat_rows(
        [[1.0, -1.0] for _ in range(8)],
        compute_environment_record=TARGET_ENVIRONMENT_RECORD,
    )
    interaction = paired_environment_interaction(reference, target)
    result = clustered_equivalence_test(
        interaction,
        equivalence_margin=0.10,
        cluster_level="PARENT_CLUSTER",
        minimum_clusters=8,
        maximum_candidate_failure_rate=0.10,
        maximum_comparator_failure_rate=0.10,
        absolute_interaction_quantile=0.95,
        maximum_absolute_interaction_at_quantile=0.10,
        absolute_repeat_interaction_quantile=0.95,
        maximum_absolute_repeat_interaction_at_quantile=0.10,
        alpha=0.05,
    )

    assert np.array_equal(interaction.values, np.zeros(8))
    assert result.heterogeneity_eligible is True
    assert result.observed_absolute_repeat_interaction_quantile == pytest.approx(1.0)
    assert result.repeat_stability_eligible is False
    assert result.equivalent is False


def test_equivalence_interval_must_be_strictly_inside_margin() -> None:
    boundary = clustered_equivalence_test(
        _interaction_effects([0.10] * 8),
        equivalence_margin=0.10,
        cluster_level="PARENT_CLUSTER",
        minimum_clusters=8,
        maximum_candidate_failure_rate=0.10,
        maximum_comparator_failure_rate=0.10,
        absolute_interaction_quantile=1.0,
        maximum_absolute_interaction_at_quantile=0.10,
        absolute_repeat_interaction_quantile=1.0,
        maximum_absolute_repeat_interaction_at_quantile=0.10,
        alpha=0.05,
    )

    assert boundary.interval_high == pytest.approx(0.10)
    assert boundary.upper_null_p_value == 1.0
    assert boundary.equivalent is False


def test_joint_failures_cannot_create_false_machine_equivalence() -> None:
    count = 8
    reference = _unit_effects(
        [0.0] * count,
        candidate_failure_counts=(2,) * count,
        comparator_failure_counts=(2,) * count,
        joint_failure_counts=(2,) * count,
    )
    target = _unit_effects(
        [0.0] * count,
        compute_environment_record=TARGET_ENVIRONMENT_RECORD,
        candidate_failure_counts=(2,) * count,
        comparator_failure_counts=(2,) * count,
        joint_failure_counts=(2,) * count,
    )
    result = clustered_equivalence_test(
        paired_environment_interaction(reference, target),
        equivalence_margin=0.10,
        cluster_level="PARENT_CLUSTER",
        minimum_clusters=8,
        maximum_candidate_failure_rate=0.10,
        maximum_comparator_failure_rate=0.10,
        absolute_interaction_quantile=0.95,
        maximum_absolute_interaction_at_quantile=0.10,
        absolute_repeat_interaction_quantile=0.95,
        maximum_absolute_repeat_interaction_at_quantile=0.10,
        alpha=0.05,
    )

    assert result.estimate == 0.0
    assert result.reliability_eligible is False
    assert result.equivalent is False


def test_superiority_requires_lower_bound_and_reliability_beyond_frozen_rules() -> None:
    precise = clustered_superiority_test(
        _unit_effects([0.31, 0.29, 0.30, 0.32, 0.28, 0.31, 0.30, 0.29]),
        minimum_effect=0.20,
        cluster_level="PARENT_CLUSTER",
        minimum_clusters=8,
        maximum_candidate_failure_rate=0.10,
        alpha=0.025,
    )
    assert precise.superior is True
    assert precise.lower_confidence_bound > 0.20

    imprecise = clustered_superiority_test(
        _unit_effects([-0.1, 0.7, -0.1, 0.7, -0.1, 0.7, -0.1, 0.7]),
        minimum_effect=0.20,
        cluster_level="PARENT_CLUSTER",
        minimum_clusters=8,
        maximum_candidate_failure_rate=0.10,
        alpha=0.025,
    )
    assert imprecise.estimate > 0.20
    assert imprecise.superior is False

    unreliable = clustered_superiority_test(
        _unit_effects(
            [0.31, 0.29, 0.30, 0.32, 0.28, 0.31, 0.30, 0.29],
            candidate_failure_counts=(1,) * 8,
            method_repeat_effects=[
                [-0.4, 1.02],
                [-0.4, 0.98],
                [-0.4, 1.00],
                [-0.4, 1.04],
                [-0.4, 0.96],
                [-0.4, 1.02],
                [-0.4, 1.00],
                [-0.4, 0.98],
            ],
        ),
        minimum_effect=0.20,
        cluster_level="PARENT_CLUSTER",
        minimum_clusters=8,
        maximum_candidate_failure_rate=0.10,
        alpha=0.025,
    )
    assert unreliable.estimate > 0.20
    assert unreliable.reliability_eligible is False
    assert unreliable.superior is False

    with pytest.raises(ValueError, match="non-negative for superiority"):
        clustered_superiority_test(
            _unit_effects([0.0, 0.1, 0.0, 0.1]),
            minimum_effect=-0.10,
            cluster_level="PARENT_CLUSTER",
            minimum_clusters=4,
            maximum_candidate_failure_rate=0.10,
            alpha=0.025,
        )
    with pytest.raises(ValueError, match="exactly one compute environment"):
        clustered_superiority_test(
            _interaction_effects([0.3, 0.3, 0.3, 0.3]),
            minimum_effect=0.20,
            cluster_level="PARENT_CLUSTER",
            minimum_clusters=4,
            maximum_candidate_failure_rate=0.10,
            alpha=0.025,
        )


def test_holm_adjustment_is_monotone_and_preserves_input_order() -> None:
    result = holm_adjust([0.01, 0.04, 0.03])
    assert np.allclose(result, np.array([0.03, 0.06, 0.06]))
    with pytest.raises(ValueError, match=r"\[0, 1\]"):
        holm_adjust([0.2, 1.1])
    assert np.allclose(holm_adjust([0.01, 0.01, 0.50]), np.array([0.03, 0.03, 0.50]))
    with pytest.raises(ValueError, match="finite"):
        holm_adjust([0.1, np.nan])


def test_fh1_brier_wrapper_preserves_the_explicit_manuscript_sign_and_boundary() -> None:
    result = fh1_brier_difference_superiority_test(
        _brier_unit_effects([0.30] * 8),
        minimum_brier_reduction=0.20,
        cluster_level="PARENT_CLUSTER",
        minimum_clusters=8,
        maximum_candidate_failure_rate=0.10,
        alpha=0.025,
    )

    assert result.manuscript_candidate_minus_comparator_estimate == -0.30
    assert result.internal_comparator_minus_candidate_estimate == 0.30
    assert result.manuscript_negative_minimum_important_effect == -0.20
    assert result.manuscript_upper_confidence_bound == -result.internal_lower_confidence_bound
    assert result.benefit_established is True
    assert result.internal_summary.superior is True

    boundary = fh1_brier_difference_superiority_test(
        _brier_unit_effects([0.20] * 8),
        minimum_brier_reduction=0.20,
        cluster_level="PARENT_CLUSTER",
        minimum_clusters=8,
        maximum_candidate_failure_rate=0.10,
        alpha=0.025,
    )
    assert boundary.manuscript_upper_confidence_bound == -0.20
    assert boundary.benefit_established is False

    lower_effects = _unit_effects([0.30] * 8)
    higher_effects = replace(
        lower_effects,
        environment_candidate_scores=-lower_effects.environment_candidate_scores,
        environment_comparator_scores=-lower_effects.environment_comparator_scores,
        metric_direction="HIGHER_IS_BETTER",
    )
    with pytest.raises(ValueError, match="lower-is-better"):
        fh1_brier_difference_superiority_test(
            higher_effects,
            minimum_brier_reduction=0.20,
            cluster_level="PARENT_CLUSTER",
            minimum_clusters=8,
            maximum_candidate_failure_rate=0.10,
            alpha=0.025,
        )

    with pytest.raises(ValueError, match="canonical Brier metric-definition"):
        fh1_brier_difference_superiority_test(
            _unit_effects([0.30] * 8),
            minimum_brier_reduction=0.20,
            cluster_level="PARENT_CLUSTER",
            minimum_clusters=8,
            maximum_candidate_failure_rate=0.10,
            alpha=0.025,
        )

    valid_brier = _brier_unit_effects([0.30] * 8)
    negative_scores = replace(
        valid_brier,
        environment_candidate_scores=-valid_brier.environment_method_repeat_effects,
        environment_comparator_scores=np.zeros_like(valid_brier.environment_method_repeat_effects),
    )
    with pytest.raises(ValueError, match=r"Brier scores must lie in \[0, 1\]"):
        fh1_brier_difference_superiority_test(
            negative_scores,
            minimum_brier_reduction=0.20,
            cluster_level="PARENT_CLUSTER",
            minimum_clusters=8,
            maximum_candidate_failure_rate=0.10,
            alpha=0.025,
        )

    with pytest.raises(ValueError, match="failed_score exactly equal to 1"):
        fh1_brier_difference_superiority_test(
            replace(valid_brier, failed_score=2.0),
            minimum_brier_reduction=0.20,
            cluster_level="PARENT_CLUSTER",
            minimum_clusters=8,
            maximum_candidate_failure_rate=0.10,
            alpha=0.025,
        )

    with pytest.raises(ValueError, match=r"\[0, 1\)"):
        fh1_brier_difference_superiority_test(
            valid_brier,
            minimum_brier_reduction=1.0,
            cluster_level="PARENT_CLUSTER",
            minimum_clusters=8,
            maximum_candidate_failure_rate=0.10,
            alpha=0.025,
        )


def test_fh2_uses_equal_parent_cluster_ratio_not_a_mean_score_difference() -> None:
    candidate = np.asarray([1.0, 3.0, 5.0, 7.0])
    comparator = np.asarray([2.0, 4.0, 6.0, 8.0])
    result = fh2_equal_parent_cluster_relative_crps_diagnostic(
        candidate,
        comparator,
        candidate_success=np.ones(4, dtype=np.bool_),
        comparator_success=np.ones(4, dtype=np.bool_),
        failed_score=10.0,
        parent_event_cluster_ids=("event_1", "event_2", "event_3", "event_4"),
        inference_cluster_ids=("city_1", "city_1", "city_2", "city_2"),
        minimum_relative_improvement=0.10,
        minimum_comparator_mean_crps_for_ratio=0.10,
        minimum_inference_clusters=2,
        alpha=0.025,
    )

    assert result.mean_candidate_crps == 4.0
    assert result.mean_comparator_crps == 5.0
    assert result.relative_crps_improvement == pytest.approx(0.20)
    assert result.relative_crps_improvement != float(np.mean(comparator - candidate))
    assert result.estimator == "one_minus_mean_candidate_crps_over_mean_comparator_crps"
    assert result.n_parent_event_clusters == 4
    assert result.n_inference_clusters == 2
    assert result.confirmatory_inference_authorized is False
    assert result.establishes_scientific_evidence_by_itself is False
    assert result.verifies_upstream_collapse_or_evidence_bindings is False
    assert result.input_scope == "unverified_upstream_collapsed_parent_cluster_score_arrays"


def test_fh2_failure_scoring_denominator_and_cluster_boundaries_fail_closed() -> None:
    failed = fh2_equal_parent_cluster_relative_crps_diagnostic(
        [np.nan, 1.0],
        [2.0, 2.0],
        candidate_success=np.asarray([False, True]),
        comparator_success=np.asarray([True, True]),
        failed_score=10.0,
        parent_event_cluster_ids=("event_1", "event_2"),
        inference_cluster_ids=("city_1", "city_2"),
        minimum_relative_improvement=0.0,
        minimum_comparator_mean_crps_for_ratio=0.10,
        minimum_inference_clusters=2,
        alpha=0.025,
    )
    assert failed.mean_candidate_crps == 5.5
    assert failed.candidate_failure_rate == 0.5
    assert failed.relative_crps_improvement < 0.0

    common = {
        "candidate_success": np.asarray([True, True]),
        "comparator_success": np.asarray([True, True]),
        "failed_score": 10.0,
        "minimum_relative_improvement": 0.0,
        "minimum_comparator_mean_crps_for_ratio": 0.10,
        "minimum_inference_clusters": 2,
        "alpha": 0.025,
    }
    with pytest.raises(ValueError, match="strictly positive"):
        fh2_equal_parent_cluster_relative_crps_diagnostic(
            [0.0, 0.0],
            [0.0, 0.0],
            parent_event_cluster_ids=("event_1", "event_2"),
            inference_cluster_ids=("city_1", "city_2"),
            **common,
        )
    with pytest.raises(ValueError, match="exactly one collapsed row"):
        fh2_equal_parent_cluster_relative_crps_diagnostic(
            [1.0, 1.0],
            [2.0, 2.0],
            parent_event_cluster_ids=("event_1", "event_1"),
            inference_cluster_ids=("city_1", "city_2"),
            **common,
        )
    with pytest.raises(ValueError, match="only 1 inference clusters"):
        fh2_equal_parent_cluster_relative_crps_diagnostic(
            [1.0, 1.0],
            [2.0, 2.0],
            parent_event_cluster_ids=("event_1", "event_2"),
            inference_cluster_ids=("city_1", "city_1"),
            **common,
        )
    impossible_margin = dict(common)
    impossible_margin["minimum_relative_improvement"] = 1.0
    with pytest.raises(ValueError, match=r"\[0, 1\)"):
        fh2_equal_parent_cluster_relative_crps_diagnostic(
            [1.0, 1.0],
            [2.0, 2.0],
            parent_event_cluster_ids=("event_1", "event_2"),
            inference_cluster_ids=("city_1", "city_2"),
            **impossible_margin,
        )


def _zero_fh3_hard_events() -> dict[str, int]:
    assert FH3_HARD_SAFETY_ENDPOINTS == {
        "phase_conflict_violation",
        "minimum_green_rule_violation",
        "yellow_clearance_rule_violation",
        "all_red_clearance_rule_violation",
        "emergency_access_hard_violation",
    }
    return {name: 0 for name in FH3_HARD_SAFETY_ENDPOINTS}


def test_fh3_requires_the_full_noncompensable_conjunction_and_operational_ucb() -> None:
    result = fh3_raw_input_structural_conjunction(
        itt_benefit_pass=True,
        all_soft_harm_noninferiority_pass=True,
        stress_suite_hard_event_counts=_zero_fh3_hard_events(),
        target_operational_hard_event_counts=_zero_fh3_hard_events(),
        target_operational_one_sided_risk_upper_bound=0.004,
        maximum_acceptable_operational_risk=0.005,
        operational_exposure_count=500,
        maximum_acceptable_operational_risk_frozen_by_independent_roles=True,
        operational_exposure_definition_frozen=True,
        operational_dependence_and_confidence_method_frozen=True,
    )
    assert result.stress_suite_zero_hard_violations is True
    assert result.stress_suite_establishes_operational_event_probability is False
    assert result.target_operational_zero_hard_violations is True
    assert result.operational_risk_upper_bound_pass is True
    assert result.raw_input_structural_conjunction_pass is True
    assert result.establishes_scientific_evidence_by_itself is False
    assert result.confirmatory_authorized is False
    assert result.verifies_upstream_evidence_or_freeze_bindings is False

    operational_violation = _zero_fh3_hard_events()
    operational_violation["phase_conflict_violation"] = 1
    vetoed = fh3_raw_input_structural_conjunction(
        itt_benefit_pass=True,
        all_soft_harm_noninferiority_pass=True,
        stress_suite_hard_event_counts=_zero_fh3_hard_events(),
        target_operational_hard_event_counts=operational_violation,
        target_operational_one_sided_risk_upper_bound=0.001,
        maximum_acceptable_operational_risk=0.005,
        operational_exposure_count=500,
        maximum_acceptable_operational_risk_frozen_by_independent_roles=True,
        operational_exposure_definition_frozen=True,
        operational_dependence_and_confidence_method_frozen=True,
    )
    assert vetoed.operational_risk_upper_bound_pass is True
    assert vetoed.hard_safety_conjunction_pass is False
    assert vetoed.raw_input_structural_conjunction_pass is False


@pytest.mark.parametrize(
    ("overrides", "failed_component"),
    [
        ({"itt_benefit_pass": False}, "itt"),
        ({"all_soft_harm_noninferiority_pass": False}, "soft_harm"),
        ({"target_operational_one_sided_risk_upper_bound": 0.006}, "risk_bound"),
        (
            {"maximum_acceptable_operational_risk_frozen_by_independent_roles": False},
            "p_max_freeze",
        ),
        ({"operational_exposure_definition_frozen": False}, "exposure_freeze"),
        (
            {"operational_dependence_and_confidence_method_frozen": False},
            "method_freeze",
        ),
    ],
)
def test_fh3_each_conjunct_fails_independently(
    overrides: dict[str, object], failed_component: str
) -> None:
    arguments: dict[str, object] = {
        "itt_benefit_pass": True,
        "all_soft_harm_noninferiority_pass": True,
        "stress_suite_hard_event_counts": _zero_fh3_hard_events(),
        "target_operational_hard_event_counts": _zero_fh3_hard_events(),
        "target_operational_one_sided_risk_upper_bound": 0.004,
        "maximum_acceptable_operational_risk": 0.005,
        "operational_exposure_count": 500,
        "maximum_acceptable_operational_risk_frozen_by_independent_roles": True,
        "operational_exposure_definition_frozen": True,
        "operational_dependence_and_confidence_method_frozen": True,
    }
    arguments.update(overrides)
    result = fh3_raw_input_structural_conjunction(**arguments)  # type: ignore[arg-type]
    assert result.raw_input_structural_conjunction_pass is False, failed_component


def test_fh3_rejects_an_incomplete_hard_safety_endpoint_roster() -> None:
    incomplete = _zero_fh3_hard_events()
    incomplete.pop("emergency_access_hard_violation")
    with pytest.raises(ValueError, match="exactly the five"):
        fh3_raw_input_structural_conjunction(
            itt_benefit_pass=True,
            all_soft_harm_noninferiority_pass=True,
            stress_suite_hard_event_counts=incomplete,
            target_operational_hard_event_counts=_zero_fh3_hard_events(),
            target_operational_one_sided_risk_upper_bound=0.004,
            maximum_acceptable_operational_risk=0.005,
            operational_exposure_count=500,
            maximum_acceptable_operational_risk_frozen_by_independent_roles=True,
            operational_exposure_definition_frozen=True,
            operational_dependence_and_confidence_method_frozen=True,
        )

    excessive = _zero_fh3_hard_events()
    excessive["phase_conflict_violation"] = 501
    with pytest.raises(ValueError, match="must not exceed"):
        fh3_raw_input_structural_conjunction(
            itt_benefit_pass=True,
            all_soft_harm_noninferiority_pass=True,
            stress_suite_hard_event_counts=_zero_fh3_hard_events(),
            target_operational_hard_event_counts=excessive,
            target_operational_one_sided_risk_upper_bound=0.004,
            maximum_acceptable_operational_risk=0.005,
            operational_exposure_count=500,
            maximum_acceptable_operational_risk_frozen_by_independent_roles=True,
            operational_exposure_definition_frozen=True,
            operational_dependence_and_confidence_method_frozen=True,
        )

    for field in (
        "target_operational_one_sided_risk_upper_bound",
        "maximum_acceptable_operational_risk",
    ):
        arguments: dict[str, object] = {
            "itt_benefit_pass": True,
            "all_soft_harm_noninferiority_pass": True,
            "stress_suite_hard_event_counts": _zero_fh3_hard_events(),
            "target_operational_hard_event_counts": _zero_fh3_hard_events(),
            "target_operational_one_sided_risk_upper_bound": 0.004,
            "maximum_acceptable_operational_risk": 0.005,
            "operational_exposure_count": 500,
            "maximum_acceptable_operational_risk_frozen_by_independent_roles": True,
            "operational_exposure_definition_frozen": True,
            "operational_dependence_and_confidence_method_frozen": True,
        }
        arguments[field] = False
        with pytest.raises(ValueError, match=r"risk.*must lie in"):
            fh3_raw_input_structural_conjunction(**arguments)  # type: ignore[arg-type]


def test_decision_test_alpha_must_be_passed_explicitly() -> None:
    assert inspect.signature(clustered_superiority_test).parameters["alpha"].default is (
        inspect.Parameter.empty
    )
    assert inspect.signature(clustered_equivalence_test).parameters["alpha"].default is (
        inspect.Parameter.empty
    )

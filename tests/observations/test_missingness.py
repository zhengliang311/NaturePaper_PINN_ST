from __future__ import annotations

import numpy as np
import pytest

from cascade_pinn.observations import (
    DEVELOPMENT_EVIDENCE_STATUS,
    MissingnessMechanism,
    SparseAsyncDesign,
    generate_sparse_async_mask,
)


def test_mcar_mask_has_exact_cardinality_and_is_seed_deterministic() -> None:
    design = SparseAsyncDesign(
        mechanism=MissingnessMechanism.MCAR,
        observed_fraction=0.5,
        seed=20260825,
        delay_steps=(0, 1, 3),
    )
    first = generate_sparse_async_mask((4, 3), design)
    second = generate_sparse_async_mask((4, 3), design)

    assert first == second
    assert first.shape == (4, 3)
    assert first.observed_array().sum() == 6
    assert first.realised_observed_fraction == 0.5
    assert first.evidence_status == DEVELOPMENT_EVIDENCE_STATUS
    assert first.identification_status == "SIMULATED_MCAR_NOT_EMPIRICALLY_IDENTIFIED"
    assert set(first.delay_array().ravel()).issubset({-1, 0, 1, 3})


def test_available_by_applies_measurement_plus_delay_clock() -> None:
    design = SparseAsyncDesign(
        mechanism=MissingnessMechanism.MCAR,
        observed_fraction=1.0,
        seed=7,
        delay_steps=(2,),
    )
    mask = generate_sparse_async_mask((4, 2), design)
    available = mask.available_by(2)

    assert available.tolist() == [
        [True, True],
        [False, False],
        [False, False],
        [False, False],
    ]
    defensive = mask.observed_array()
    defensive[:] = False
    assert mask.observed_array().all()


def test_coverage_related_mask_requires_declared_coverage_scores() -> None:
    design = SparseAsyncDesign(
        mechanism=MissingnessMechanism.COVERAGE_RELATED,
        observed_fraction=0.5,
        seed=99,
    )
    with pytest.raises(ValueError, match="requires coverage_scores"):
        generate_sparse_async_mask((20, 2), design)

    mask = generate_sparse_async_mask((20, 2), design, coverage_scores=[1e12, 1.0])
    observed = mask.observed_array()
    assert observed[:, 0].sum() > observed[:, 1].sum()
    assert observed.sum() == 20
    assert "NOT_EMPIRICALLY_IDENTIFIED" in mask.identification_status


def test_mnar_can_only_be_an_explicit_sensitivity_scenario() -> None:
    with pytest.raises(ValueError, match="sensitivity_only=True"):
        SparseAsyncDesign(
            mechanism=MissingnessMechanism.MNAR_SENSITIVITY,
            observed_fraction=0.5,
            seed=1,
        )

    design = SparseAsyncDesign(
        mechanism=MissingnessMechanism.MNAR_SENSITIVITY,
        observed_fraction=0.5,
        seed=1,
        sensitivity_only=True,
    )
    with pytest.raises(ValueError, match="outcome_proxy"):
        generate_sparse_async_mask((2, 3), design)

    proxy = np.asarray([-3.0, -2.0, -1.0, 1.0, 2.0, 3.0])
    mask = generate_sparse_async_mask((2, 3), design, outcome_proxy=proxy)
    assert mask.observed_array().sum() == 3
    assert mask.identification_status == "SENSITIVITY_ONLY_MNAR_NOT_IDENTIFIED"


@pytest.mark.parametrize("fraction", [-0.1, 1.1, float("nan")])
def test_invalid_observed_fraction_fails_closed(fraction: float) -> None:
    with pytest.raises(ValueError, match="observed_fraction"):
        SparseAsyncDesign(
            mechanism=MissingnessMechanism.MCAR,
            observed_fraction=fraction,
            seed=1,
        )


def test_generator_refuses_cross_mechanism_inputs() -> None:
    mcar = SparseAsyncDesign(MissingnessMechanism.MCAR, 0.5, 1)
    with pytest.raises(ValueError, match="neither"):
        generate_sparse_async_mask((2, 2), mcar, coverage_scores=[1.0, 1.0])

    coverage = SparseAsyncDesign(MissingnessMechanism.COVERAGE_RELATED, 0.5, 1)
    with pytest.raises(ValueError, match="does not accept outcome_proxy"):
        generate_sparse_async_mask(
            (2, 2), coverage, coverage_scores=[1.0, 1.0], outcome_proxy=[1.0] * 4
        )


def test_generated_result_cannot_be_relabelled_as_scientific_evidence() -> None:
    with pytest.raises(ValueError, match="cannot be labelled"):
        SparseAsyncDesign(
            MissingnessMechanism.MCAR,
            0.5,
            1,
            evidence_status="GP3_PASSED",
        )

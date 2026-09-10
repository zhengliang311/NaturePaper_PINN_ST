from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from cascade_pinn.physics.external_queue import (
    AugmentedMassLedger,
    ExternalQueueTrajectory,
    evolve_external_queues,
    reconstruct_augmented_mass_ledger,
)

SOURCE_IDS = ("source_west", "source_south")
CLASS_IDS = ("through", "turning")
SINK_IDS = ("sink_east", "sink_north")


def _queue() -> ExternalQueueTrajectory:
    return evolve_external_queues(
        source_ids=SOURCE_IDS,
        class_ids=CLASS_IDS,
        initial_queues=np.array([[1.0, 0.0], [0.5, 0.0]], dtype=np.float64),
        arrival_rates=np.array(
            [
                [[1.0, 0.2], [0.0, 0.4]],
                [[0.2, 0.1], [0.3, 0.2]],
            ],
            dtype=np.float64,
        ),
        admitted_rates=np.array(
            [
                [[2.0, 0.1], [0.5, 0.3]],
                [[1.0, 0.2], [0.6, 0.3]],
            ],
            dtype=np.float64,
        ),
        dt=0.5,
    )


def _ledger() -> AugmentedMassLedger:
    return reconstruct_augmented_mass_ledger(
        external_queues=_queue(),
        sink_ids=SINK_IDS,
        reconstructed_network_mass=np.array([5.0, 6.2, 6.75], dtype=np.float64),
        sink_discharge_rates=np.array(
            [
                [[0.1, 0.1], [0.1, 0.2]],
                [[0.2, 0.3], [0.2, 0.3]],
            ],
            dtype=np.float64,
        ),
    )


def test_multisource_multiclass_queue_keeps_raw_histories_and_releases_backlog() -> None:
    result = _queue()

    assert result.arrival_rates.shape == (2, 2, 2)
    assert result.source_ids == SOURCE_IDS
    assert result.class_ids == CLASS_IDS
    assert result.queues.shape == (3, 2, 2)
    np.testing.assert_array_equal(
        result.step_start_available_rates[0],
        result.queues[0] / result.dt + result.arrival_rates[0],
    )
    direct_recurrence = result.queues[:-1] + result.dt * (
        result.arrival_rates - result.admitted_rates
    )
    np.testing.assert_array_equal(
        result.queue_recurrence_roundoff,
        result.queues[1:] - direct_recurrence,
    )
    assert result.admitted_rates[0, 0, 0] > result.arrival_rates[0, 0, 0]
    assert result.step_count == 2
    assert result.source_count == 2
    assert result.class_count == 2
    assert result.cumulative_admitted_mass == pytest.approx(2.5)
    assert result.trapezoidal_queue_area == pytest.approx(0.85)
    np.testing.assert_allclose(
        result.terminal_queues,
        [[0.1, 0.0], [0.1, 0.0]],
        atol=1e-15,
    )


def _single_queue_inputs() -> dict[str, object]:
    return {
        "source_ids": ("source",),
        "class_ids": ("class",),
        "initial_queues": np.zeros((1, 1), dtype=np.float64),
        "arrival_rates": np.zeros((1, 1, 1), dtype=np.float64),
        "admitted_rates": np.zeros((1, 1, 1), dtype=np.float64),
        "dt": 1.0,
    }


class _TupleSubclass(tuple):
    pass


class _StringSubclass(str):
    pass


@pytest.mark.parametrize(
    "invalid_ids",
    [
        ["source"],
        {"source"},
        {"source": 1}.keys(),
        (value for value in ("source",)),
        _TupleSubclass(("source",)),
    ],
)
@pytest.mark.parametrize("field", ["source_ids", "class_ids"])
def test_source_and_class_identities_require_exact_ordered_tuples(
    invalid_ids: object,
    field: str,
) -> None:
    inputs = _single_queue_inputs()
    inputs[field] = invalid_ids
    with pytest.raises(TypeError, match=rf"{field}.*exact tuple"):
        evolve_external_queues(**inputs)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("field", "invalid_ids", "message"),
    [
        ("source_ids", (), "must not be empty"),
        ("source_ids", ("source", "source"), "unique"),
        ("source_ids", (" source",), "whitespace-trimmed"),
        ("source_ids", (_StringSubclass("source"),), "must be a string"),
        ("source_ids", ("source", "source_2"), "length.*source axis"),
        ("class_ids", (), "must not be empty"),
        ("class_ids", ("class", "class"), "unique"),
        ("class_ids", ("class ",), "whitespace-trimmed"),
        ("class_ids", (1,), "must be a string"),
        ("class_ids", ("class", "class_2"), "length.*conserved-class axis"),
    ],
)
def test_source_and_class_identities_reject_invalid_membership_and_lengths(
    field: str,
    invalid_ids: tuple[object, ...],
    message: str,
) -> None:
    inputs = _single_queue_inputs()
    inputs[field] = invalid_ids
    error_type = TypeError if "must be a string" in message else ValueError
    with pytest.raises(error_type, match=message):
        evolve_external_queues(**inputs)  # type: ignore[arg-type]


def test_queue_identity_order_and_data_axis_binding_reject_forgery() -> None:
    queue = _queue()
    with pytest.raises(ValueError, match="lowercase SHA-256"):
        replace(queue, ordered_axis_binding_sha256="G" * 64)
    with pytest.raises(ValueError, match="binding.*ordered identities"):
        replace(queue, ordered_axis_binding_sha256="0" * 64)
    with pytest.raises(ValueError, match="binding.*ordered identities"):
        replace(queue, source_ids=tuple(reversed(queue.source_ids)))
    with pytest.raises(ValueError, match="binding.*ordered identities"):
        replace(queue, class_ids=tuple(reversed(queue.class_ids)))

    with pytest.raises(ValueError, match="binding.*ordered identities"):
        replace(
            queue,
            arrival_rates=queue.arrival_rates[:, ::-1, :],
            step_start_available_rates=queue.step_start_available_rates[:, ::-1, :],
            admitted_rates=queue.admitted_rates[:, ::-1, :],
            queues=queue.queues[:, ::-1, :],
            queue_recurrence_roundoff=queue.queue_recurrence_roundoff[:, ::-1, :],
        )


def test_full_queue_release_with_nonbinary_dt_is_canonically_nonnegative() -> None:
    result = evolve_external_queues(
        source_ids=("source",),
        class_ids=("class",),
        initial_queues=np.array([[0.1]], dtype=np.float64),
        arrival_rates=np.array([[[1.2]]], dtype=np.float64),
        admitted_rates=np.array([[[2.2]]], dtype=np.float64),
        dt=0.1,
    )

    assert result.step_start_available_rates[0, 0, 0] == 2.2
    assert result.queues[1, 0, 0] == 0.0
    assert result.queue_recurrence_roundoff[0, 0, 0] != 0.0
    assert np.isfinite(result.queue_recurrence_roundoff[0, 0, 0])


def test_augmented_ledger_recomputes_step_and_cumulative_residuals() -> None:
    ledger = _ledger()
    assert ledger.source_ids == SOURCE_IDS
    assert ledger.class_ids == CLASS_IDS
    assert ledger.sink_ids == SINK_IDS
    arrivals = ledger.external_queues.arrival_rates.sum(axis=(1, 2))
    sinks = ledger.sink_discharge_rates.sum(axis=(1, 2))
    direct_steps = np.diff(ledger.augmented_mass) - ledger.dt * (arrivals - sinks)
    direct_cumulative = (
        ledger.augmented_mass[1:]
        - ledger.augmented_mass[0]
        - ledger.dt * (np.cumsum(arrivals) - np.cumsum(sinks))
    )

    np.testing.assert_allclose(ledger.step_residuals, direct_steps, atol=1e-15)
    np.testing.assert_allclose(
        ledger.cumulative_residuals,
        direct_cumulative,
        atol=1e-15,
    )
    np.testing.assert_allclose(ledger.step_residuals, 0.0, atol=2e-15)
    np.testing.assert_allclose(ledger.cumulative_residuals, 0.0, atol=2e-15)


@pytest.mark.parametrize(
    "invalid_ids",
    [
        ["sink_east", "sink_north"],
        {"sink_east", "sink_north"},
        {"sink_east": 1, "sink_north": 2}.keys(),
        (value for value in SINK_IDS),
        _TupleSubclass(SINK_IDS),
    ],
)
def test_sink_identities_require_an_exact_ordered_tuple(invalid_ids: object) -> None:
    ledger = _ledger()
    with pytest.raises(TypeError, match="sink_ids.*exact tuple"):
        reconstruct_augmented_mass_ledger(
            external_queues=ledger.external_queues,
            sink_ids=invalid_ids,
            reconstructed_network_mass=ledger.reconstructed_network_mass,
            sink_discharge_rates=ledger.sink_discharge_rates,
        )


@pytest.mark.parametrize(
    ("invalid_ids", "message", "error_type"),
    [
        ((), "must not be empty", ValueError),
        (("sink", "sink"), "unique", ValueError),
        ((" sink_east", "sink_north"), "whitespace-trimmed", ValueError),
        ((1, "sink_north"), "must be a string", TypeError),
        (("sink_only",), "length.*sink axis", ValueError),
    ],
)
def test_sink_identities_reject_invalid_membership_and_lengths(
    invalid_ids: tuple[object, ...],
    message: str,
    error_type: type[Exception],
) -> None:
    ledger = _ledger()
    with pytest.raises(error_type, match=message):
        reconstruct_augmented_mass_ledger(
            external_queues=ledger.external_queues,
            sink_ids=invalid_ids,
            reconstructed_network_mass=ledger.reconstructed_network_mass,
            sink_discharge_rates=ledger.sink_discharge_rates,
        )


def test_ledger_rejects_sink_reordering_and_aggregate_equivalent_queue_replacement() -> None:
    ledger = _ledger()
    with pytest.raises(ValueError, match="binding.*ordered identities"):
        replace(ledger, ordered_axis_binding_sha256="0" * 64)
    with pytest.raises(ValueError, match="binding.*ordered identities"):
        replace(ledger, sink_ids=tuple(reversed(ledger.sink_ids)))

    original = ledger.external_queues
    aggregate_equivalent = evolve_external_queues(
        source_ids=original.source_ids,
        class_ids=original.class_ids,
        initial_queues=original.queues[0, ::-1, :],
        arrival_rates=original.arrival_rates[:, ::-1, :],
        admitted_rates=original.admitted_rates[:, ::-1, :],
        dt=original.dt,
    )
    np.testing.assert_array_equal(
        aggregate_equivalent.queues.sum(axis=(1, 2)),
        original.queues.sum(axis=(1, 2)),
    )
    assert aggregate_equivalent.ordered_axis_binding_sha256 != original.ordered_axis_binding_sha256
    with pytest.raises(ValueError, match="binding.*ordered identities"):
        replace(ledger, external_queues=aggregate_equivalent)


def test_finite_horizon_metrics_retain_terminal_queue_censoring_boundary() -> None:
    ledger = _ledger()

    assert ledger.terminal_queue_mass == pytest.approx(0.2)
    assert ledger.cumulative_admitted_mass == pytest.approx(2.5)
    assert ledger.cumulative_discharged_mass == pytest.approx(0.75)
    assert ledger.trapezoidal_external_queue_area == pytest.approx(0.85)
    assert ledger.trapezoidal_network_time_spent == pytest.approx(6.0375)
    assert ledger.trapezoidal_total_time_spent == pytest.approx(6.8875)
    assert ledger.terminal_queue_requires_censoring is True
    assert ledger.total_delay_identified is False
    assert (
        ledger.censoring_boundary
        == "RIGHT_CENSORED_POSITIVE_TERMINAL_QUEUE_TOTAL_DELAY_NOT_IDENTIFIED"
    )


def test_zero_terminal_queue_does_not_turn_tts_into_a_total_delay_claim() -> None:
    queue = evolve_external_queues(
        source_ids=("source",),
        class_ids=("class",),
        initial_queues=np.zeros((1, 1), dtype=np.float64),
        arrival_rates=np.ones((1, 1, 1), dtype=np.float64),
        admitted_rates=np.ones((1, 1, 1), dtype=np.float64),
        dt=1.0,
    )
    ledger = reconstruct_augmented_mass_ledger(
        external_queues=queue,
        sink_ids=("sink",),
        reconstructed_network_mass=np.zeros(2, dtype=np.float64),
        sink_discharge_rates=np.ones((1, 1, 1), dtype=np.float64),
    )

    assert ledger.terminal_queue_mass == 0.0
    assert ledger.terminal_queue_requires_censoring is False
    assert ledger.total_delay_identified is False
    assert ledger.censoring_boundary == "FINITE_HORIZON_TTS_ONLY_TOTAL_DELAY_NOT_IDENTIFIED"


@pytest.mark.parametrize("invalid_dt", [True, np.bool_(False), 1, np.float32(1.0)])
def test_dt_rejects_boolean_integer_and_nonbinary64_scalars(invalid_dt: object) -> None:
    with pytest.raises(TypeError, match="dt.*binary64"):
        evolve_external_queues(
            source_ids=("source",),
            class_ids=("class",),
            initial_queues=np.zeros((1, 1), dtype=np.float64),
            arrival_rates=np.zeros((1, 1, 1), dtype=np.float64),
            admitted_rates=np.zeros((1, 1, 1), dtype=np.float64),
            dt=invalid_dt,  # type: ignore[arg-type]
        )


@pytest.mark.parametrize("invalid_dt", [0.0, -1.0, np.inf, np.nan])
def test_dt_must_be_positive_and_finite(invalid_dt: float) -> None:
    with pytest.raises(ValueError, match="dt.*finite and strictly positive"):
        evolve_external_queues(
            source_ids=("source",),
            class_ids=("class",),
            initial_queues=np.zeros((1, 1), dtype=np.float64),
            arrival_rates=np.zeros((1, 1, 1), dtype=np.float64),
            admitted_rates=np.zeros((1, 1, 1), dtype=np.float64),
            dt=invalid_dt,
        )


@pytest.mark.parametrize(
    ("field", "values"),
    [
        ("initial", np.zeros((1, 1), dtype=np.float32)),
        ("initial", np.zeros((1, 1), dtype=np.int64)),
        ("arrival", np.zeros((1, 1, 1), dtype=np.float32)),
        ("admitted", np.zeros((1, 1, 1), dtype=np.int64)),
    ],
)
def test_queue_inputs_require_float64_without_dtype_coercion(
    field: str,
    values: np.ndarray,
) -> None:
    inputs = {
        "source_ids": ("source",),
        "class_ids": ("class",),
        "initial_queues": np.zeros((1, 1), dtype=np.float64),
        "arrival_rates": np.zeros((1, 1, 1), dtype=np.float64),
        "admitted_rates": np.zeros((1, 1, 1), dtype=np.float64),
    }
    key = {
        "initial": "initial_queues",
        "arrival": "arrival_rates",
        "admitted": "admitted_rates",
    }[field]
    inputs[key] = values

    with pytest.raises(TypeError, match=f"{key}.*float64"):
        evolve_external_queues(**inputs, dt=1.0)


@pytest.mark.parametrize(
    ("field", "values"),
    [
        ("initial_queues", np.array([[True]], dtype=object)),
        ("arrival_rates", np.array([[[False]]], dtype=object)),
        ("admitted_rates", np.array([[[np.bool_(True)]]], dtype=object)),
    ],
)
def test_queue_inputs_reject_nested_booleans(field: str, values: np.ndarray) -> None:
    inputs = {
        "source_ids": ("source",),
        "class_ids": ("class",),
        "initial_queues": np.zeros((1, 1), dtype=np.float64),
        "arrival_rates": np.zeros((1, 1, 1), dtype=np.float64),
        "admitted_rates": np.zeros((1, 1, 1), dtype=np.float64),
    }
    inputs[field] = values

    with pytest.raises(TypeError, match=f"{field}.*boolean"):
        evolve_external_queues(**inputs, dt=1.0)


def test_queue_rejects_shape_broadcast_and_invalid_values() -> None:
    with pytest.raises(ValueError, match="exactly the arrival_rates shape"):
        evolve_external_queues(
            source_ids=("source_0", "source_1"),
            class_ids=("class_0", "class_1"),
            initial_queues=np.zeros((2, 2), dtype=np.float64),
            arrival_rates=np.zeros((2, 2, 2), dtype=np.float64),
            admitted_rates=np.zeros((2, 1, 1), dtype=np.float64),
            dt=1.0,
        )
    with pytest.raises(ValueError, match="source, conserved_class"):
        evolve_external_queues(
            source_ids=("source_0", "source_1"),
            class_ids=("class_0", "class_1"),
            initial_queues=np.zeros((1, 2), dtype=np.float64),
            arrival_rates=np.zeros((2, 2, 2), dtype=np.float64),
            admitted_rates=np.zeros((2, 2, 2), dtype=np.float64),
            dt=1.0,
        )
    with pytest.raises(ValueError, match="non-negative"):
        evolve_external_queues(
            source_ids=("source",),
            class_ids=("class",),
            initial_queues=np.array([[-1.0]], dtype=np.float64),
            arrival_rates=np.zeros((1, 1, 1), dtype=np.float64),
            admitted_rates=np.zeros((1, 1, 1), dtype=np.float64),
            dt=1.0,
        )
    with pytest.raises(ValueError, match="finite"):
        evolve_external_queues(
            source_ids=("source",),
            class_ids=("class",),
            initial_queues=np.zeros((1, 1), dtype=np.float64),
            arrival_rates=np.array([[[np.inf]]], dtype=np.float64),
            admitted_rates=np.zeros((1, 1, 1), dtype=np.float64),
            dt=1.0,
        )


def test_admission_cannot_exceed_step_start_availability() -> None:
    smallest_positive = float(np.nextafter(0.0, np.inf))
    with pytest.raises(ValueError, match="must not exceed"):
        evolve_external_queues(
            source_ids=("source",),
            class_ids=("class",),
            initial_queues=np.zeros((1, 1), dtype=np.float64),
            arrival_rates=np.zeros((1, 1, 1), dtype=np.float64),
            admitted_rates=np.array([[[smallest_positive]]], dtype=np.float64),
            dt=1.0,
        )


def test_published_arrays_are_irreversibly_readonly() -> None:
    ledger = _ledger()
    arrays = (
        ledger.external_queues.arrival_rates,
        ledger.external_queues.step_start_available_rates,
        ledger.external_queues.admitted_rates,
        ledger.external_queues.queues,
        ledger.external_queues.queue_recurrence_roundoff,
        ledger.terminal_queues,
        ledger.reconstructed_network_mass,
        ledger.sink_discharge_rates,
        ledger.augmented_mass,
        ledger.step_residuals,
        ledger.cumulative_residuals,
    )
    for values in arrays:
        assert not values.flags.writeable
        with pytest.raises(ValueError):
            values.setflags(write=True)


def test_queue_record_rejects_forged_derived_histories() -> None:
    queue = _queue()
    forged_available = queue.step_start_available_rates.copy()
    forged_available[0, 0, 0] = np.nextafter(forged_available[0, 0, 0], np.inf)
    with pytest.raises(ValueError, match="Q/dt"):
        replace(queue, step_start_available_rates=forged_available)

    forged_queues = queue.queues.copy()
    forged_queues[-1, 0, 0] = np.nextafter(forged_queues[-1, 0, 0], np.inf)
    with pytest.raises(ValueError, match="Q_next"):
        replace(queue, queues=forged_queues)

    forged_roundoff = queue.queue_recurrence_roundoff.copy()
    forged_roundoff[0, 0, 0] = np.nextafter(forged_roundoff[0, 0, 0], np.inf)
    with pytest.raises(ValueError, match="recurrence_roundoff.*disagrees"):
        replace(queue, queue_recurrence_roundoff=forged_roundoff)


def test_augmented_ledger_rejects_forged_or_misaligned_histories() -> None:
    ledger = _ledger()
    forged = ledger.step_residuals.copy()
    forged[0] = np.nextafter(forged[0], np.inf)
    with pytest.raises(ValueError, match="step_residuals.*recomputed"):
        replace(ledger, step_residuals=forged)

    with pytest.raises(ValueError, match=r"shape \(steps \+ 1"):
        reconstruct_augmented_mass_ledger(
            external_queues=ledger.external_queues,
            sink_ids=ledger.sink_ids,
            reconstructed_network_mass=np.ones(2, dtype=np.float64),
            sink_discharge_rates=ledger.sink_discharge_rates,
        )
    with pytest.raises(ValueError, match="step axis"):
        reconstruct_augmented_mass_ledger(
            external_queues=ledger.external_queues,
            sink_ids=ledger.sink_ids,
            reconstructed_network_mass=ledger.reconstructed_network_mass,
            sink_discharge_rates=np.ones((1, 1, 2), dtype=np.float64),
        )
    with pytest.raises(ValueError, match="conserved-class axis"):
        reconstruct_augmented_mass_ledger(
            external_queues=ledger.external_queues,
            sink_ids=ledger.sink_ids,
            reconstructed_network_mass=ledger.reconstructed_network_mass,
            sink_discharge_rates=np.ones((2, 1, 1), dtype=np.float64),
        )


def test_augmented_inputs_reject_bool_float32_and_nonfinite_values() -> None:
    queue = _queue()
    with pytest.raises(TypeError, match="reconstructed_network_mass.*float64"):
        reconstruct_augmented_mass_ledger(
            external_queues=queue,
            sink_ids=("sink",),
            reconstructed_network_mass=np.ones(3, dtype=np.float32),
            sink_discharge_rates=np.ones((2, 1, 2), dtype=np.float64),
        )
    with pytest.raises(TypeError, match="sink_discharge_rates.*boolean"):
        reconstruct_augmented_mass_ledger(
            external_queues=queue,
            sink_ids=("sink",),
            reconstructed_network_mass=np.ones(3, dtype=np.float64),
            sink_discharge_rates=np.array(
                [[[True, 0.0]], [[0.0, 0.0]]],
                dtype=object,
            ),
        )
    with pytest.raises(ValueError, match="reconstructed_network_mass.*finite"):
        reconstruct_augmented_mass_ledger(
            external_queues=queue,
            sink_ids=("sink",),
            reconstructed_network_mass=np.array([1.0, np.nan, 1.0], dtype=np.float64),
            sink_discharge_rates=np.ones((2, 1, 2), dtype=np.float64),
        )


def test_direct_result_construction_does_not_allow_implicit_broadcasting() -> None:
    queue = _queue()
    with pytest.raises(ValueError, match="identical shapes"):
        ExternalQueueTrajectory(
            source_ids=queue.source_ids,
            class_ids=queue.class_ids,
            ordered_axis_binding_sha256=queue.ordered_axis_binding_sha256,
            dt=queue.dt,
            arrival_rates=queue.arrival_rates,
            step_start_available_rates=np.ones((2, 1, 1), dtype=np.float64),
            admitted_rates=queue.admitted_rates,
            queues=queue.queues,
            queue_recurrence_roundoff=queue.queue_recurrence_roundoff,
        )

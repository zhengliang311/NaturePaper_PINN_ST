"""Exact-rational reference for the frozen mutual-restriction node semantics.

This module is a small verification oracle, not a production traffic solver.
It uses only :class:`fractions.Fraction` and Python scalar/list operations.  In
particular, it neither imports nor calls any production junction code.

The accepted contract is deliberately narrower than a numerical API:

* every scalar must be an ``int`` or ``Fraction``; booleans and floats fail;
* there are 1--8 incoming links and 1--8 outgoing links;
* numerator and denominator components are limited to 512 bits;
* demands and supplies are non-negative, and priorities are strictly positive;
* each non-negative turning-ratio row sums to exactly one; and
* ``eta[i][blocker][affected]`` is an exact interval in ``[0, 1]``, with every
  diagonal interval exactly ``[0, 1]``.

The event execution implements the single-commodity, fixed-turning contract:
an input has service horizon ``d_i / p_i``; each oriented movement initially
runs at ``p_i * beta_ij``; and saturated, still-unsatisfied movements reduce an
affected rate by the exact union measure of their declared lateral intervals.
Input and output events with the same rational duration activate atomically.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import TypeAlias


MAX_INCOMING_LINKS = 8
MAX_OUTGOING_LINKS = 8
MAX_RATIONAL_COMPONENT_BITS = 512

RationalInput: TypeAlias = int | Fraction
_Interval: TypeAlias = tuple[Fraction, Fraction]
_IntervalTensor: TypeAlias = tuple[
    tuple[tuple[_Interval, ...], ...], ...
]

_ALL_INPUTS_FINISHED = "ALL_INPUTS_FINISHED"
_NO_POSITIVE_MOVEMENT_RATE = "NO_POSITIVE_MOVEMENT_RATE"


def _sequence(values: object, *, name: str) -> tuple[object, ...]:
    if not isinstance(values, (list, tuple)):
        raise TypeError(f"{name} must be a list or tuple")
    return tuple(values)


def _fraction(value: object, *, name: str) -> Fraction:
    if isinstance(value, bool) or not isinstance(value, (int, Fraction)):
        raise TypeError(f"{name} must be an int or Fraction, not boolean or float")
    result = Fraction(value)
    if (
        abs(result.numerator).bit_length() > MAX_RATIONAL_COMPONENT_BITS
        or result.denominator.bit_length() > MAX_RATIONAL_COMPONENT_BITS
    ):
        raise ValueError(
            f"{name} exceeds the {MAX_RATIONAL_COMPONENT_BITS}-bit rational limit"
        )
    return result


def _vector(
    values: object,
    *,
    name: str,
    maximum_length: int,
) -> tuple[Fraction, ...]:
    items = _sequence(values, name=name)
    if not items:
        raise ValueError(f"{name} must be non-empty")
    if len(items) > maximum_length:
        raise ValueError(f"{name} may contain at most {maximum_length} values")
    result = tuple(
        _fraction(item, name=f"{name}[{index}]")
        for index, item in enumerate(items)
    )
    if any(item < 0 for item in result):
        raise ValueError(f"{name} must contain only non-negative values")
    return result


def _turning_matrix(
    values: object,
    *,
    incoming_count: int,
    outgoing_count: int,
) -> tuple[tuple[Fraction, ...], ...]:
    rows = _sequence(values, name="turning_ratios")
    if len(rows) != incoming_count:
        raise ValueError(
            "turning_ratios must have exactly "
            f"{incoming_count} rows; got {len(rows)}"
        )
    matrix: list[tuple[Fraction, ...]] = []
    for incoming_index, raw_row in enumerate(rows):
        row_items = _sequence(
            raw_row,
            name=f"turning_ratios[{incoming_index}]",
        )
        if len(row_items) != outgoing_count:
            raise ValueError(
                f"turning_ratios[{incoming_index}] must contain exactly "
                f"{outgoing_count} values; got {len(row_items)}"
            )
        row = tuple(
            _fraction(
                item,
                name=f"turning_ratios[{incoming_index}][{outgoing_index}]",
            )
            for outgoing_index, item in enumerate(row_items)
        )
        if any(item < 0 for item in row):
            raise ValueError("turning_ratios must be non-negative")
        if sum(row, Fraction(0)) != 1:
            raise ValueError("each turning-ratio row must sum to exactly one")
        matrix.append(row)
    return tuple(matrix)


def _restriction_intervals(
    values: object,
    *,
    incoming_count: int,
    outgoing_count: int,
) -> _IntervalTensor:
    incoming_items = _sequence(values, name="mutual_restriction_intervals")
    if len(incoming_items) != incoming_count:
        raise ValueError(
            "mutual_restriction_intervals must have exactly "
            f"{incoming_count} input slices; got {len(incoming_items)}"
        )
    tensor: list[tuple[tuple[_Interval, ...], ...]] = []
    for incoming_index, raw_blockers in enumerate(incoming_items):
        blockers = _sequence(
            raw_blockers,
            name=f"mutual_restriction_intervals[{incoming_index}]",
        )
        if len(blockers) != outgoing_count:
            raise ValueError(
                f"mutual_restriction_intervals[{incoming_index}] must contain "
                f"exactly {outgoing_count} blocker slices; got {len(blockers)}"
            )
        blocker_rows: list[tuple[_Interval, ...]] = []
        for blocker_index, raw_affected in enumerate(blockers):
            affected_items = _sequence(
                raw_affected,
                name=(
                    "mutual_restriction_intervals"
                    f"[{incoming_index}][{blocker_index}]"
                ),
            )
            if len(affected_items) != outgoing_count:
                raise ValueError(
                    "mutual_restriction_intervals"
                    f"[{incoming_index}][{blocker_index}] must contain exactly "
                    f"{outgoing_count} affected intervals; got {len(affected_items)}"
                )
            affected_row: list[_Interval] = []
            for affected_index, raw_interval in enumerate(affected_items):
                interval_items = _sequence(
                    raw_interval,
                    name=(
                        "mutual_restriction_intervals"
                        f"[{incoming_index}][{blocker_index}][{affected_index}]"
                    ),
                )
                if len(interval_items) != 2:
                    raise ValueError("every mutual-restriction interval needs two endpoints")
                left = _fraction(
                    interval_items[0],
                    name=(
                        "mutual_restriction_intervals"
                        f"[{incoming_index}][{blocker_index}]"
                        f"[{affected_index}][0]"
                    ),
                )
                right = _fraction(
                    interval_items[1],
                    name=(
                        "mutual_restriction_intervals"
                        f"[{incoming_index}][{blocker_index}]"
                        f"[{affected_index}][1]"
                    ),
                )
                if not (0 <= left <= right <= 1):
                    raise ValueError(
                        "every mutual-restriction interval must satisfy "
                        "0 <= left <= right <= 1"
                    )
                if blocker_index == affected_index and (left, right) != (0, 1):
                    raise ValueError(
                        "every diagonal mutual-restriction interval must equal [0, 1]"
                    )
                affected_row.append((left, right))
            blocker_rows.append(tuple(affected_row))
        tensor.append(tuple(blocker_rows))
    return tuple(tensor)


def _union_length(
    intervals: tuple[_Interval, ...],
    blockers: tuple[bool, ...],
) -> Fraction:
    selected = sorted(
        (
            interval
            for interval, blocked in zip(intervals, blockers, strict=True)
            if blocked and interval[1] > interval[0]
        ),
        key=lambda interval: (interval[0], interval[1]),
    )
    if not selected:
        return Fraction(0)
    start, stop = selected[0]
    length = Fraction(0)
    for left, right in selected[1:]:
        if left <= stop:
            if right > stop:
                stop = right
        else:
            length += stop - start
            start, stop = left, right
    return length + stop - start


@dataclass(frozen=True, slots=True)
class PartialFIFOFractionEvent:
    """One exact atomic event in the rational execution."""

    iteration: int
    duration: Fraction
    clock: Fraction
    input_horizon_events: tuple[int, ...]
    output_saturation_events: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class PartialFIFOFractionResult:
    """Immutable exact flows and event trace returned by the oracle."""

    movement_flows: tuple[tuple[Fraction, ...], ...]
    incoming_flows: tuple[Fraction, ...]
    outgoing_flows: tuple[Fraction, ...]
    events: tuple[PartialFIFOFractionEvent, ...]
    active_constraints: tuple[str, ...]
    unfinished_inputs: tuple[int, ...]
    saturated_outputs: tuple[int, ...]
    termination: str

    @property
    def iterations(self) -> int:
        return len(self.events)

    @property
    def conservation_residual(self) -> Fraction:
        return sum(self.incoming_flows, Fraction(0)) - sum(
            self.outgoing_flows,
            Fraction(0),
        )


def mutual_restriction_partial_fifo_fraction_oracle(
    incoming_demands: object,
    turning_ratios: object,
    priorities: object,
    outgoing_supplies: object,
    mutual_restriction_intervals: object,
) -> PartialFIFOFractionResult:
    """Execute the frozen partial-FIFO event system using exact rationals.

    This oracle is intentionally limited by ``MAX_INCOMING_LINKS``,
    ``MAX_OUTGOING_LINKS``, and ``MAX_RATIONAL_COMPONENT_BITS``.  It is meant
    for deterministic small-case cross-validation, not network simulation.
    """

    demands = _vector(
        incoming_demands,
        name="incoming_demands",
        maximum_length=MAX_INCOMING_LINKS,
    )
    supplies = _vector(
        outgoing_supplies,
        name="outgoing_supplies",
        maximum_length=MAX_OUTGOING_LINKS,
    )
    weights = _vector(
        priorities,
        name="priorities",
        maximum_length=MAX_INCOMING_LINKS,
    )
    if len(weights) != len(demands):
        raise ValueError("priorities and incoming_demands must have identical length")
    if any(weight <= 0 for weight in weights):
        raise ValueError("priorities must be strictly positive")
    ratios = _turning_matrix(
        turning_ratios,
        incoming_count=len(demands),
        outgoing_count=len(supplies),
    )
    intervals = _restriction_intervals(
        mutual_restriction_intervals,
        incoming_count=len(demands),
        outgoing_count=len(supplies),
    )

    incoming_count = len(demands)
    outgoing_count = len(supplies)
    oriented_demands = [
        [demands[i] * ratios[i][j] for j in range(outgoing_count)]
        for i in range(incoming_count)
    ]
    oriented_priorities = [
        [weights[i] * ratios[i][j] for j in range(outgoing_count)]
        for i in range(incoming_count)
    ]
    remaining_horizons = [
        demands[i] / weights[i] if demands[i] > 0 else Fraction(0)
        for i in range(incoming_count)
    ]
    movement_flows = [
        [Fraction(0) for _ in range(outgoing_count)]
        for _ in range(incoming_count)
    ]
    finished_inputs = [demand == 0 for demand in demands]
    saturated_outputs = [supply == 0 for supply in supplies]
    events: list[PartialFIFOFractionEvent] = []
    clock = Fraction(0)
    termination = _ALL_INPUTS_FINISHED
    maximum_iterations = incoming_count + outgoing_count

    while not all(finished_inputs):
        unsatisfied = [
            [
                movement_flows[i][j] < oriented_demands[i][j]
                for j in range(outgoing_count)
            ]
            for i in range(incoming_count)
        ]
        for i in range(incoming_count):
            if not any(unsatisfied[i]):
                finished_inputs[i] = True
        if all(finished_inputs):
            break

        movement_rates = [
            [Fraction(0) for _ in range(outgoing_count)]
            for _ in range(incoming_count)
        ]
        for i in range(incoming_count):
            if finished_inputs[i]:
                continue
            blockers = tuple(
                saturated_outputs[blocker] and unsatisfied[i][blocker]
                for blocker in range(outgoing_count)
            )
            for affected in range(outgoing_count):
                if not unsatisfied[i][affected]:
                    continue
                affected_intervals = tuple(
                    intervals[i][blocker][affected]
                    for blocker in range(outgoing_count)
                )
                blocked_fraction = _union_length(affected_intervals, blockers)
                movement_rates[i][affected] = (
                    oriented_priorities[i][affected] * (1 - blocked_fraction)
                )

        output_rates = [
            sum(
                (movement_rates[i][j] for i in range(incoming_count)),
                Fraction(0),
            )
            for j in range(outgoing_count)
        ]
        if not any(rate > 0 for rate in output_rates):
            termination = _NO_POSITIVE_MOVEMENT_RATE
            break

        outgoing_flows = [
            sum(
                (movement_flows[i][j] for i in range(incoming_count)),
                Fraction(0),
            )
            for j in range(outgoing_count)
        ]
        if any(outgoing_flows[j] > supplies[j] for j in range(outgoing_count)):
            raise ArithmeticError("exact filling exceeded an output supply")

        input_candidates = [
            remaining_horizons[i]
            for i in range(incoming_count)
            if not finished_inputs[i]
        ]
        output_candidates = [
            (supplies[j] - outgoing_flows[j]) / output_rates[j]
            for j in range(outgoing_count)
            if not saturated_outputs[j] and output_rates[j] > 0
        ]
        candidates = input_candidates + output_candidates
        if not candidates:
            raise ArithmeticError("exact filling reached no finite event")
        duration = min(candidates)
        if duration <= 0:
            raise ArithmeticError("exact filling produced a non-positive event duration")

        input_events = tuple(
            i
            for i in range(incoming_count)
            if not finished_inputs[i] and remaining_horizons[i] == duration
        )
        output_events = tuple(
            j
            for j in range(outgoing_count)
            if (
                not saturated_outputs[j]
                and output_rates[j] > 0
                and (supplies[j] - outgoing_flows[j]) / output_rates[j] == duration
            )
        )
        if not input_events and not output_events:
            raise ArithmeticError("exact filling event has no active constraint")

        for i in range(incoming_count):
            for j in range(outgoing_count):
                movement_flows[i][j] += movement_rates[i][j] * duration
                if movement_flows[i][j] > oriented_demands[i][j]:
                    raise ArithmeticError("exact filling exceeded an oriented demand")
        for i in range(incoming_count):
            if not finished_inputs[i]:
                remaining_horizons[i] -= duration
                if remaining_horizons[i] < 0:
                    raise ArithmeticError("exact filling passed an input service horizon")
        for i in input_events:
            finished_inputs[i] = True
        for j in output_events:
            saturated_outputs[j] = True

        clock += duration
        events.append(
            PartialFIFOFractionEvent(
                iteration=len(events) + 1,
                duration=duration,
                clock=clock,
                input_horizon_events=input_events,
                output_saturation_events=output_events,
            )
        )
        if len(events) > maximum_iterations:
            raise ArithmeticError("exact filling failed to terminate in M+N events")

    movement_tuple = tuple(tuple(row) for row in movement_flows)
    incoming_flows_tuple = tuple(
        sum(row, Fraction(0)) for row in movement_flows
    )
    outgoing_flows_tuple = tuple(
        sum(
            (movement_flows[i][j] for i in range(incoming_count)),
            Fraction(0),
        )
        for j in range(outgoing_count)
    )
    if any(
        outgoing_flows_tuple[j] > supplies[j] for j in range(outgoing_count)
    ):
        raise ArithmeticError("final exact flows exceeded an output supply")

    active_constraints = tuple(
        [
            f"incoming_demand[{i}]"
            for i in range(incoming_count)
            if incoming_flows_tuple[i] == demands[i]
        ]
        + [
            f"outgoing_supply[{j}]"
            for j in range(outgoing_count)
            if outgoing_flows_tuple[j] == supplies[j]
        ]
    )
    unfinished_inputs = tuple(
        i for i in range(incoming_count) if not finished_inputs[i]
    )
    saturated_output_indices = tuple(
        j for j in range(outgoing_count) if saturated_outputs[j]
    )
    return PartialFIFOFractionResult(
        movement_flows=movement_tuple,
        incoming_flows=incoming_flows_tuple,
        outgoing_flows=outgoing_flows_tuple,
        events=tuple(events),
        active_constraints=active_constraints,
        unfinished_inputs=unfinished_inputs,
        saturated_outputs=saturated_output_indices,
        termination=termination,
    )

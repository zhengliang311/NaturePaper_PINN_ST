"""Dependency-free simulation-time and identifier primitives for SUMO binding."""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from numbers import Integral


_MAX_SIGNED_64 = 2**63 - 1


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str or not value:
        raise ValueError(f"{name} must be a non-empty exact str")
    if any(
        character.isspace() or unicodedata.category(character).startswith("C")
        for character in value
    ):
        raise ValueError(f"{name} must not contain whitespace or control characters")
    return value


def _identifier_tuple(
    values: object,
    *,
    name: str,
    allow_empty: bool,
) -> tuple[str, ...]:
    if not isinstance(values, tuple):
        raise TypeError(f"{name} must be a tuple")
    normalized = tuple(
        _identifier(value, name=f"{name} item") for value in values
    )
    if not allow_empty and not normalized:
        raise ValueError(f"{name} must not be empty")
    if len(set(normalized)) != len(normalized):
        raise ValueError(f"{name} must not contain duplicate ids")
    return tuple(sorted(normalized))


def _strict_nonnegative_int(value: object, *, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, Integral):
        raise TypeError(f"{name} must be an integer, not a boolean or real scalar")
    result = int(value)
    if result < 0 or result > _MAX_SIGNED_64:
        raise ValueError(f"{name} must be in [0, {_MAX_SIGNED_64}]")
    return result


def _strict_positive_int(value: object, *, name: str) -> int:
    result = _strict_nonnegative_int(value, name=name)
    if result == 0:
        raise ValueError(f"{name} must be strictly positive")
    return result


def _checked_time_sum(left: int, right: int, *, name: str) -> int:
    result = left + right
    if result > _MAX_SIGNED_64:
        raise OverflowError(f"{name} exceeds the signed 64-bit millisecond range")
    return result


def _checked_time_product(left: int, right: int, *, name: str) -> int:
    result = left * right
    if result > _MAX_SIGNED_64:
        raise OverflowError(f"{name} exceeds the signed 64-bit millisecond range")
    return result


@dataclass(frozen=True, slots=True, order=True)
class StepKey:
    """Primary key for the left-closed start of one simulator step interval.

    Integer ``step_index`` and ``time_ms`` are authoritative.  Floating-point
    seconds are exposed only as a derived convenience and are never accepted
    as input to this contract.
    """

    step_index: int
    time_ms: int

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "step_index",
            _strict_nonnegative_int(self.step_index, name="step_index"),
        )
        object.__setattr__(
            self,
            "time_ms",
            _strict_nonnegative_int(self.time_ms, name="time_ms"),
        )

    @property
    def primary_key(self) -> tuple[int, int]:
        return (self.step_index, self.time_ms)

    @property
    def interval_start_ms(self) -> int:
        return self.time_ms

    @property
    def time_seconds(self) -> float:
        return self.time_ms / 1000.0


@dataclass(frozen=True, slots=True)
class SimulationClock:
    """Exact integer clock used to construct and verify :class:`StepKey`."""

    step_length_ms: int
    start_time_ms: int = 0

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "step_length_ms",
            _strict_positive_int(self.step_length_ms, name="step_length_ms"),
        )
        object.__setattr__(
            self,
            "start_time_ms",
            _strict_nonnegative_int(self.start_time_ms, name="start_time_ms"),
        )

    def key(self, step_index: int) -> StepKey:
        index = _strict_nonnegative_int(step_index, name="step_index")
        offset = _checked_time_product(
            index,
            self.step_length_ms,
            name="step clock offset",
        )
        time_ms = _checked_time_sum(
            self.start_time_ms,
            offset,
            name="step clock time",
        )
        return StepKey(step_index=index, time_ms=time_ms)

    def assert_key(self, key: StepKey) -> None:
        if type(key) is not StepKey:
            raise TypeError("key must be an exact StepKey")
        validated = StepKey(step_index=key.step_index, time_ms=key.time_ms)
        expected = self.key(validated.step_index)
        if validated != expected:
            raise ValueError(
                "StepKey time_ms is inconsistent with start_time_ms, "
                "step_length_ms, and step_index"
            )

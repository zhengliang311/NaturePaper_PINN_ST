from __future__ import annotations

import ast
import inspect
from dataclasses import FrozenInstanceError
from fractions import Fraction as F

import pytest

import cascade_pinn.reference.partial_fifo_fraction as oracle_module
from cascade_pinn.reference.partial_fifo_fraction import (
    MAX_INCOMING_LINKS,
    PartialFIFOFractionResult,
    mutual_restriction_partial_fifo_fraction_oracle,
)


def restriction_intervals(
    incoming_count: int,
    outgoing_count: int,
    *,
    off_diagonal: tuple[int | F, int | F] = (0, 0),
) -> list[list[list[tuple[int | F, int | F]]]]:
    intervals = [
        [
            [off_diagonal for _ in range(outgoing_count)]
            for _ in range(outgoing_count)
        ]
        for _ in range(incoming_count)
    ]
    for incoming in range(incoming_count):
        for outgoing in range(outgoing_count):
            intervals[incoming][outgoing][outgoing] = (0, 1)
    return intervals


def solve(
    demands: object,
    ratios: object,
    priorities: object,
    supplies: object,
    intervals: object,
) -> PartialFIFOFractionResult:
    return mutual_restriction_partial_fifo_fraction_oracle(
        demands,
        ratios,
        priorities,
        supplies,
        intervals,
    )


def test_source_uses_only_standard_library_and_has_no_production_solver_path() -> None:
    source = inspect.getsource(oracle_module)
    tree = ast.parse(source)
    imported_roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported_roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            imported_roots.add(node.module.split(".")[0])

    assert imported_roots <= {"__future__", "dataclasses", "fractions", "typing"}
    assert "cascade_pinn.physics" not in source
    assert "general_full_fifo_junction" not in source
    assert "numpy" not in source.lower()


def test_multi_input_multi_output_no_cross_fifo_allocation_is_exact() -> None:
    result = solve(
        [100, 40],
        [[F(1, 2), F(1, 2)], [F(1, 4), F(3, 4)]],
        [2, 1],
        [10, 100],
        restriction_intervals(2, 2),
    )

    assert result.movement_flows == ((F(8), F(50)), (F(2), F(30)))
    assert result.incoming_flows == (F(58), F(32))
    assert result.outgoing_flows == (F(10), F(80))
    assert result.conservation_residual == 0
    assert result.termination == "ALL_INPUTS_FINISHED"


def test_overlapping_restrictions_use_exact_union_measure() -> None:
    intervals = restriction_intervals(1, 3)
    intervals[0][0][2] = (0, F(1, 2))
    intervals[0][1][2] = (F(1, 4), F(3, 4))

    result = solve(
        [100],
        [[F(1, 4), F(1, 4), F(1, 2)]],
        [1],
        [0, 0, 100],
        intervals,
    )

    assert result.movement_flows == ((F(0), F(0), F(25, 2)),)
    assert result.events[0].duration == 100
    assert result.events[0].input_horizon_events == (0,)


def test_successive_output_saturations_change_rates_at_two_exact_events() -> None:
    intervals = restriction_intervals(1, 3)
    intervals[0][0][1] = (0, F(1, 2))
    intervals[0][0][2] = (0, F(1, 4))
    intervals[0][1][2] = (F(1, 2), F(3, 4))

    result = solve(
        [120],
        [[F(1, 4), F(1, 4), F(1, 2)]],
        [1],
        [5, 10, 100],
        intervals,
    )

    assert result.movement_flows == ((F(5), F(10), F(40)),)
    assert [event.duration for event in result.events] == [F(20), F(40), F(60)]
    assert [event.clock for event in result.events] == [F(20), F(60), F(120)]
    assert result.events[0].output_saturation_events == (0,)
    assert result.events[1].output_saturation_events == (1,)
    assert result.events[2].input_horizon_events == (0,)
    assert result.iterations == 3


def test_full_fifo_degenerate_case_matches_exact_weighted_filling_solution() -> None:
    result = solve(
        [10, 100],
        [[F(1, 2), F(1, 2)], [F(1, 2), F(1, 2)]],
        [1, 1],
        [30, 30],
        restriction_intervals(2, 2, off_diagonal=(0, 1)),
    )

    assert result.movement_flows == ((F(5), F(5)), (F(25), F(25)))
    assert result.incoming_flows == (F(10), F(50))
    assert result.outgoing_flows == (F(30), F(30))
    assert result.events[0].input_horizon_events == (0,)
    assert result.events[1].output_saturation_events == (0, 1)


def test_result_flow_and_event_trace_are_deeply_immutable() -> None:
    result = solve(
        [1],
        [[1]],
        [1],
        [1],
        restriction_intervals(1, 1),
    )

    with pytest.raises(TypeError):
        result.movement_flows[0][0] = F(0)  # type: ignore[index]
    with pytest.raises(FrozenInstanceError):
        result.events[0].duration = F(2)  # type: ignore[misc]


@pytest.mark.parametrize(
    ("demands", "ratios", "priorities", "supplies", "interval_mutator", "error", "match"),
    [
        ([1.0], [[1]], [1], [1], None, TypeError, "int or Fraction"),
        ([True], [[1]], [1], [1], None, TypeError, "not boolean or float"),
        ([1], [[F(9, 10)]], [1], [1], None, ValueError, "sum to exactly one"),
        ([1], [[1]], [0], [1], None, ValueError, "strictly positive"),
        ([1], [[1]], [1], [-1], None, ValueError, "non-negative"),
        (
            [1],
            [[1]],
            [1],
            [1],
            lambda eta: eta[0][0].__setitem__(0, (0, F(9, 10))),
            ValueError,
            "diagonal.*equal",
        ),
        (
            [1],
            [[1]],
            [1],
            [1],
            lambda eta: eta[0][0].__setitem__(0, (F(3, 4), F(1, 2))),
            ValueError,
            "0 <= left",
        ),
    ],
)
def test_invalid_inputs_fail_closed(
    demands: object,
    ratios: object,
    priorities: object,
    supplies: object,
    interval_mutator: object,
    error: type[Exception],
    match: str,
) -> None:
    intervals = restriction_intervals(1, 1)
    if interval_mutator is not None:
        interval_mutator(intervals)  # type: ignore[operator]
    with pytest.raises(error, match=match):
        solve(demands, ratios, priorities, supplies, intervals)


def test_small_scale_dimension_limit_is_enforced() -> None:
    count = MAX_INCOMING_LINKS + 1
    with pytest.raises(ValueError, match="at most"):
        solve(
            [1] * count,
            [[1] for _ in range(count)],
            [1] * count,
            [count],
            restriction_intervals(count, 1),
        )

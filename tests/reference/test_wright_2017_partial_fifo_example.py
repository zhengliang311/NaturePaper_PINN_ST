from __future__ import annotations

from fractions import Fraction as F

import numpy as np

from cascade_pinn.physics.partial_fifo import (
    mutual_restriction_partial_fifo_junction,
)
from cascade_pinn.reference.partial_fifo_fraction import (
    mutual_restriction_partial_fifo_fraction_oracle,
)


def _wright_example() -> tuple[object, ...]:
    demands = (F(500), F(2000), F(800), F(1700))
    ratios = (
        (F(0), F(1, 10), F(3, 10), F(3, 5)),
        (F(1, 20), F(0), F(3, 20), F(4, 5)),
        (F(1, 8), F(1, 8), F(0), F(3, 4)),
        (F(1, 17), F(8, 17), F(8, 17), F(0)),
    )
    priorities = (F(1000), F(2000), F(1000), F(2000))
    supplies = (F(1000), F(2000), F(1000), F(2000))
    intervals = [
        [[(F(0), F(0)) for _ in range(4)] for _ in range(4)]
        for _ in range(4)
    ]
    for incoming in (0, 2):
        for blocker in range(4):
            for affected in range(4):
                intervals[incoming][blocker][affected] = (F(0), F(1))
    input_two = {
        (0, 0): (F(0), F(1)),
        (0, 3): (F(1, 2), F(1)),
        (1, 1): (F(0), F(1)),
        (2, 2): (F(0), F(1)),
        (2, 3): (F(0), F(1, 2)),
        (3, 0): (F(0), F(1)),
        (3, 2): (F(0), F(1)),
        (3, 3): (F(0), F(1)),
    }
    input_four = {
        (0, 0): (F(0), F(1)),
        (0, 1): (F(0), F(1, 2)),
        (1, 0): (F(0), F(1)),
        (1, 1): (F(0), F(1)),
        (1, 2): (F(0), F(1)),
        (2, 1): (F(1, 2), F(1)),
        (2, 2): (F(0), F(1)),
        (3, 3): (F(0), F(1)),
    }
    for (blocker, affected), interval in input_two.items():
        intervals[1][blocker][affected] = interval
    for (blocker, affected), interval in input_four.items():
        intervals[3][blocker][affected] = interval
    frozen_intervals = tuple(
        tuple(tuple(tuple(interval) for interval in row) for row in incoming)
        for incoming in intervals
    )
    return demands, ratios, priorities, supplies, frozen_intervals


def test_exact_fraction_execution_reproduces_the_frozen_hybrid_semantics() -> None:
    result = mutual_restriction_partial_fifo_fraction_oracle(*_wright_example())
    expected = (
        (F(0), F(50), F(150), F(300)),
        (F(486200, 6541), F(0), F(43350, 211), F(7473200, 6541)),
        (F(607750, 6541), F(607750, 6541), F(0), F(3646500, 6541)),
        (F(100), F(152400, 211), F(136000, 211), F(0)),
    )
    assert result.movement_flows == expected
    assert result.conservation_residual == 0
    assert [event.duration for event in result.events] == [
        F(1, 2),
        F(39, 211),
        F(765, 13082),
        F(1854, 32705),
        F(1, 20),
    ]
    assert [event.clock for event in result.events] == [
        F(1, 2),
        F(289, 422),
        F(4862, 6541),
        F(4, 5),
        F(17, 20),
    ]
    assert result.events[0].input_horizon_events == (0,)
    assert result.events[1].output_saturation_events == (2,)
    assert result.events[2].output_saturation_events == (3,)
    assert result.events[3].input_horizon_events == (2,)
    assert result.events[4].input_horizon_events == (3,)


def test_production_float_solver_matches_the_exact_fraction_execution() -> None:
    demands, ratios, priorities, supplies, intervals = _wright_example()
    exact = mutual_restriction_partial_fifo_fraction_oracle(
        demands,
        ratios,
        priorities,
        supplies,
        intervals,
    )
    production = mutual_restriction_partial_fifo_junction(
        np.asarray(demands, dtype=np.float64),
        np.asarray(ratios, dtype=np.float64),
        np.asarray(priorities, dtype=np.float64),
        np.asarray(supplies, dtype=np.float64),
        np.asarray(intervals, dtype=np.float64),
    )
    expected = np.asarray(exact.movement_flows, dtype=np.float64)
    np.testing.assert_allclose(
        production.movement_flows,
        expected,
        rtol=0.0,
        atol=5.0e-10,
    )
    assert abs(production.conservation_residual) <= 1.0e-9


def test_printed_table_one_has_direct_internal_arithmetic_contradictions() -> None:
    printed_adjustment = (
        F(800) - F(800) * F(1, 2) * (F(1) - F(1289, 2) / F(800))
    )
    assert printed_adjustment == F(2889, 4)
    assert printed_adjustment == F("722.25")
    assert printed_adjustment != F("772.25")

    printed_input_three = (F("67.8"), F("67.8"), F(0), F("542.6"))
    oriented_input_three = (F(100), F(100), F(0), F(600))
    positive_service_ratios = {
        printed_input_three[index] / oriented_input_three[index]
        for index in (0, 1, 3)
    }
    assert len(positive_service_ratios) == 2
    assert positive_service_ratios == {F(339, 500), F(2713, 3000)}


def test_internal_finding_is_not_a_two_cell_correction_to_table_one() -> None:
    result = mutual_restriction_partial_fifo_fraction_oracle(*_wright_example())
    printed_table = (
        (F(0), F(50), F(150), F(300)),
        (F("72.3"), F(0), F("205.5"), F("1157.4")),
        (F("67.8"), F("67.8"), F(0), F("542.6")),
        (F(100), F("772.3"), F("644.5"), F(0)),
    )
    differing_cells = sum(
        exact != printed
        for exact_row, printed_row in zip(
            result.movement_flows,
            printed_table,
            strict=True,
        )
        for exact, printed in zip(exact_row, printed_row, strict=True)
    )
    assert differing_cells == 8

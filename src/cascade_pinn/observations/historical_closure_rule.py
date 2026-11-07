"""Finite past-information rule for a conditionally protected J2 service window.

The caller supplies an empty-initial-state serial LTM model with known triangular
fundamental diagrams and a nonempty compatible physical-history set. Records are
assumptions here, not authenticated measurements. No future supply or evaluation
truth is accepted. MAIN_PROTECTED is not a side-benefit or complete Q3 verdict.
"""

from dataclasses import dataclass
from fractions import Fraction as Q
from typing import Literal


@dataclass(frozen=True)
class Interval:
    lower: Q
    upper: Q

    def __post_init__(self) -> None:
        if not all(isinstance(x, (Q, int)) for x in (self.lower, self.upper)):
            raise TypeError("Use Fraction or integer endpoints, not floating-point bounds")
        if self.lower > self.upper:
            raise ValueError("Interval endpoints are reversed")


@dataclass(frozen=True)
class CountRecord:
    value: Interval
    physical_time: Interval
    available_at: Q
    baseline_id: str
    # Add this known channel offset to obtain N_X + beta in the shared reference.
    # The common beta may be unknown: it cancels from U and M. An unknown
    # independent channel reset is not a known conversion to that reference.
    origin_offset: Q | None


@dataclass(frozen=True)
class ClosureRecord:
    start: Interval
    end: Interval
    available_at: Q
    physical_closed: bool


@dataclass(frozen=True)
class ExecutedService:
    start: Interval
    end: Interval
    capacity_lower: Q
    available_at: Q


@dataclass(frozen=True)
class ActionExecution:
    """Possible execution of the original one-cycle J2 TO_SIDE instruction.

    Cycle 1518--1578, baseline 25 s main/25 s side, 3.5 s yellow,
    1.5 s all-red, 2 s startup; green limits 15--35 s. Only actual main
    cutoff is uncertain within [1535, 1536]. All other cycle boundaries and
    services are unchanged; a smaller execution interval is permitted.
    """

    main_cutoff: Interval
    command_complete_upper: Q


@dataclass(frozen=True)
class RuleInput:
    decision: Q
    anchor: Q
    service_until: Q
    upstream_free_time: Q
    target_backward_time: Q
    storage: Q
    upstream_capacity: Q
    target_capacity: Q
    a_count: CountRecord | None
    f_count: CountRecord | None
    g_count: CountRecord | None
    closure: ClosureRecord | None
    service: tuple[ExecutedService, ...]
    action: ActionExecution | None


@dataclass(frozen=True)
class RuleResult:
    status: Literal["MAIN_PROTECTED", "KEEP", "NOT_EVALUABLE", "INCOMPATIBLE"]
    reason: str
    U: Q | None = None
    M: Q | None = None
    V: Q | None = None
    z: Q | None = None


def evaluate_historical_closure(data: RuleInput) -> RuleResult:
    """Use visible past records to check one sufficient condition, without search.

    Count bounds retain known channel offsets and an optional unknown common
    additive offset, which cancels from U and M. Timestamp uncertainty is handled by
    monotonicity (A/F) and the common physical-closure interval (G). Executed
    service is integrated only over guaranteed non-overlapping inner intervals.
    A KEEP outcome says this condition does not support the supplied action;
    it does not prove harm or infeasibility of every other condition/action.
    """
    d, a, s = data.decision, data.anchor, data.service_until
    tau, b, k = data.upstream_free_time, data.target_backward_time, data.storage
    cb, ct = data.upstream_capacity, data.target_capacity
    if min(d, a, s, tau, b) < 0 or min(k, cb, ct) <= 0:
        return RuleResult("INCOMPATIBLE", "INVALID_PHYSICAL_PARAMETERS")
    if any(x is None for x in (data.a_count, data.f_count, data.g_count,
                               data.closure, data.action)) or not data.service:
        return RuleResult("NOT_EVALUABLE", "MISSING_REQUIRED_RECORD")
    ac, fc, gc = data.a_count, data.f_count, data.g_count
    closure, action = data.closure, data.action
    assert ac is not None and fc is not None and gc is not None
    assert closure is not None and action is not None
    counts = (ac, fc, gc)
    if any(r.available_at > d for r in (*counts, closure, *data.service)):
        return RuleResult("NOT_EVALUABLE", "RECORD_NOT_VISIBLE_AT_DECISION")
    if any(r.origin_offset is None or not r.baseline_id for r in counts):
        return RuleResult("NOT_EVALUABLE", "CUMULATIVE_ORIGIN_UNKNOWN")
    if len({r.baseline_id for r in counts}) != 1:
        return RuleResult("INCOMPATIBLE", "CUMULATIVE_ORIGINS_DIFFER")
    # Explicit checks above establish these known additive offsets.
    al = ac.value.lower + ac.origin_offset
    fl = fc.value.lower + fc.origin_offset
    gu = gc.value.upper + gc.origin_offset
    if not closure.physical_closed:
        return RuleResult("KEEP", "PHYSICAL_ZERO_PASSAGE_NOT_ESTABLISHED")
    r0, r1 = closure.start.upper, closure.end.lower
    z = r1 + b
    if r0 >= r1 or r1 > d:
        return RuleResult("KEEP", "NO_COMMON_PAST_CLOSURE_INTERVAL", z=z)
    if not (max(tau, b, r0 + b) <= a <= s <= d < z):
        return RuleResult("KEEP", "ANCHOR_OR_SERVICE_OUTSIDE_CAUSAL_DOMAIN", z=z)
    if ac.physical_time.upper > a - tau or fc.physical_time.upper > a:
        return RuleResult("KEEP", "COUNT_TIME_CANNOT_BOUND_ANCHOR", z=z)
    if not (r0 <= gc.physical_time.lower <= gc.physical_time.upper <= r1):
        return RuleResult("KEEP", "OUTLET_COUNT_NOT_WITHIN_COMMON_CLOSURE", z=z)
    u, m = gu + k - fl, al - gu - k
    if u < 0:
        return RuleResult("INCOMPATIBLE", "NEGATIVE_RECEIVING_MARGIN_BOUND", u, m, z=z)
    if m <= 0:
        return RuleResult("KEEP", "NO_STRICT_UPSTREAM_SENDING_BOUND", u, m, z=z)
    pieces = []
    for row in data.service:
        if row.capacity_lower < 0:
            return RuleResult("INCOMPATIBLE", "NEGATIVE_SERVICE_BOUND", u, m, z=z)
        left, right = max(a, row.start.upper), min(s, row.end.lower)
        if left < right:
            pieces.append((left, right, min(cb, ct, row.capacity_lower)))
    pieces.sort()
    if any(prev[1] > nxt[0] for prev, nxt in zip(pieces, pieces[1:])):
        return RuleResult("NOT_EVALUABLE", "OVERLAPPING_SERVICE_RECORDS", u, m, z=z)
    v = sum(((right - left) * rate for left, right, rate in pieces), Q(0))
    if v <= u:
        return RuleResult("KEEP", "SERVICE_DOES_NOT_EXCEED_MARGIN_BOUND", u, m, v, z)

    cycle_start, baseline_cutoff, side_end = Q(1518), Q(1543), Q(1573)
    cut = action.main_cutoff
    if action.command_complete_upper > cycle_start:
        return RuleResult("KEEP", "COMMAND_MISSES_CYCLE_DEADLINE", u, m, v, z)
    main_green = Interval(cut.lower - cycle_start, cut.upper - cycle_start)
    side_green = Interval(side_end - cut.upper - 5, side_end - cut.lower - 5)
    if (cut.upper >= baseline_cutoff or main_green.lower < 15
            or main_green.upper > 35 or side_green.lower < 15 or side_green.upper > 35):
        return RuleResult("KEEP", "ACTION_OUTSIDE_ORIGINAL_PHASE_CONSTRAINTS", u, m, v, z)
    if cut.lower < 1535 or cut.upper > 1536:
        return RuleResult("KEEP", "ACTION_OUTSIDE_FIXED_EXECUTION_SET", u, m, v, z)
    if cut.lower < d or baseline_cutoff > z:
        return RuleResult("KEEP", "WITHDRAWAL_NOT_CONTAINED_IN_PROTECTED_WINDOW", u, m, v, z)
    return RuleResult("MAIN_PROTECTED", "PAST_INFORMATION_SUFFICIENT", u, m, v, z)

"""Artificial finite arithmetic fixtures, not traffic samples or efficacy tests."""

from dataclasses import replace
from fractions import Fraction as Q
import unittest

from cascade_pinn.observations.historical_closure_rule import (
    ActionExecution,
    ClosureRecord,
    CountRecord,
    ExecutedService,
    Interval,
    RuleInput,
    evaluate_historical_closure,
)


def iv(lower, upper=None):
    return Interval(Q(lower), Q(lower if upper is None else upper))


def fixture():
    def count(lower, upper, time):
        return CountRecord(iv(lower, upper), time, Q(1500), "empty-origin", Q(0))

    return RuleInput(
        decision=Q(1517), anchor=Q(1460), service_until=Q(1483),
        upstream_free_time=Q(18), target_backward_time=Q(30), storage=Q(75, 4),
        upstream_capacity=Q(25, 52), target_capacity=Q(25, 52),
        a_count=count(121, 122, iv(1441, 1442)),
        f_count=count(Q(473, 4), Q(475, 4), iv(1459, 1460)),
        g_count=count(Q(199, 2), Q(201, 2), iv(1449, 1450)),
        closure=ClosureRecord(iv(1199, 1200), iv(1514, 1515), Q(1516), True),
        service=(ExecutedService(iv(1460, 1461), iv(1482, 1483), Q(25, 52), Q(1484)),),
        action=ActionExecution(iv(1535, 1536), Q(1518)),
    )


class HistoricalClosureRuleTests(unittest.TestCase):
    def test_positive_error_fixture_only_protects_main(self):
        result = evaluate_historical_closure(fixture())
        self.assertEqual(result.status, "MAIN_PROTECTED")
        self.assertEqual((result.U, result.M, result.V, result.z),
                         (Q(1), Q(7, 4), Q(525, 52), Q(1544)))
        self.assertNotIn("BENEFIT", result.reason)

    def test_equal_service_and_margin_is_not_strict_support(self):
        data = fixture()
        row = replace(data.service[0], capacity_lower=Q(1, 21))
        result = evaluate_historical_closure(replace(data, service=(row,)))
        self.assertEqual(result.V, result.U)
        self.assertEqual(result.reason, "SERVICE_DOES_NOT_EXCEED_MARGIN_BOUND")

    def test_zero_sending_lower_bound_is_not_support(self):
        data = fixture()
        result = evaluate_historical_closure(replace(
            data, a_count=replace(data.a_count, value=iv(Q(477, 4), 122))))
        self.assertEqual(result.M, 0)
        self.assertEqual(result.status, "KEEP")

    def test_negative_margin_is_incompatible_not_clipped(self):
        data = fixture()
        result = evaluate_historical_closure(replace(
            data, f_count=replace(data.f_count, value=iv(120, 121))))
        self.assertEqual(result.U, Q(-3, 4))
        self.assertEqual(result.status, "INCOMPATIBLE")

    def test_stale_closure_does_not_protect_withdrawal_end(self):
        data = fixture()
        result = evaluate_historical_closure(replace(
            data, closure=replace(data.closure, end=iv(1512, 1513))))
        self.assertEqual(result.z, 1542)
        self.assertEqual(result.reason, "WITHDRAWAL_NOT_CONTAINED_IN_PROTECTED_WINDOW")

    def test_every_required_record_must_be_visible(self):
        data = fixture()
        changes = {
            "a_count": replace(data.a_count, available_at=Q(1518)),
            "f_count": replace(data.f_count, available_at=Q(1518)),
            "g_count": replace(data.g_count, available_at=Q(1518)),
            "closure": replace(data.closure, available_at=Q(1518)),
            "service": (replace(data.service[0], available_at=Q(1518)),),
        }
        for field, value in changes.items():
            with self.subTest(field=field):
                result = evaluate_historical_closure(replace(data, **{field: value}))
                self.assertEqual(result.status, "NOT_EVALUABLE")
                self.assertEqual(result.reason, "RECORD_NOT_VISIBLE_AT_DECISION")

    def test_missing_record_is_not_evaluable(self):
        data = fixture()
        for field in ("a_count", "f_count", "g_count", "closure", "action"):
            with self.subTest(field=field):
                self.assertEqual(evaluate_historical_closure(
                    replace(data, **{field: None})).status, "NOT_EVALUABLE")

    def test_outlet_count_time_must_be_inside_common_closure(self):
        data = fixture()
        for interval in (iv(1199, 1201), iv(1513, 1515)):
            with self.subTest(interval=interval):
                result = evaluate_historical_closure(replace(
                    data, g_count=replace(data.g_count, physical_time=interval)))
                self.assertEqual(result.reason, "OUTLET_COUNT_NOT_WITHIN_COMMON_CLOSURE")

    def test_a_and_f_use_their_own_delay_and_monotone_time_bounds(self):
        data = fixture()
        for field, interval in (("a_count", iv(1442, 1443)),
                                ("f_count", iv(1460, 1461))):
            with self.subTest(field=field):
                record = replace(getattr(data, field), physical_time=interval)
                result = evaluate_historical_closure(replace(data, **{field: record}))
                self.assertEqual(result.reason, "COUNT_TIME_CANNOT_BOUND_ANCHOR")

    def test_common_origin_mismatch_is_not_a_shared_counter(self):
        data = fixture()
        result = evaluate_historical_closure(replace(
            data, f_count=replace(data.f_count, baseline_id="local-reset")))
        self.assertEqual(result.status, "INCOMPATIBLE")

    def test_known_offsets_are_retained_unknown_offsets_are_not_guessed(self):
        data = fixture()
        result = evaluate_historical_closure(replace(
            data, f_count=replace(data.f_count, value=iv(Q(73, 4), Q(75, 4)),
                                  origin_offset=Q(100))))
        self.assertEqual(result, evaluate_historical_closure(data))
        self.assertEqual(evaluate_historical_closure(replace(
            data, f_count=replace(data.f_count, origin_offset=None))).status, "NOT_EVALUABLE")

    def test_common_unknown_counter_offset_cancels(self):
        data = fixture()
        for shift in (Q(10000), Q(-10000)):
            changes = {}
            for field in ("a_count", "f_count", "g_count"):
                row = getattr(data, field)
                changes[field] = replace(row, value=iv(row.value.lower + shift,
                                                      row.value.upper + shift))
            with self.subTest(shift=shift):
                self.assertEqual(evaluate_historical_closure(replace(data, **changes)),
                                 evaluate_historical_closure(data))

    def test_plan_or_command_does_not_establish_physical_zero_passage(self):
        data = fixture()
        result = evaluate_historical_closure(replace(
            data, closure=replace(data.closure, physical_closed=False)))
        self.assertEqual(result.reason, "PHYSICAL_ZERO_PASSAGE_NOT_ESTABLISHED")

    def test_late_command_is_not_executable_in_original_cycle(self):
        data = fixture()
        result = evaluate_historical_closure(replace(
            data, action=replace(data.action, command_complete_upper=Q(1518, 1) + Q(1, 10))))
        self.assertEqual(result.reason, "COMMAND_MISSES_CYCLE_DEADLINE")

    def test_all_possible_cutoffs_obey_both_green_limits(self):
        data = fixture()
        for cutoff in (iv(1532, 1536), iv(1543, 1544)):
            with self.subTest(cutoff=cutoff):
                result = evaluate_historical_closure(replace(
                    data, action=replace(data.action, main_cutoff=cutoff)))
                self.assertEqual(result.reason, "ACTION_OUTSIDE_ORIGINAL_PHASE_CONSTRAINTS")

    def test_legal_but_different_action_is_not_supported(self):
        data = fixture()
        for cutoff in (iv(1534, 1536), iv(1535, 1537)):
            with self.subTest(cutoff=cutoff):
                result = evaluate_historical_closure(replace(
                    data, action=replace(data.action, main_cutoff=cutoff)))
                self.assertEqual(result.status, "KEEP")
                self.assertEqual(result.reason, "ACTION_OUTSIDE_FIXED_EXECUTION_SET")

    def test_smaller_declared_execution_interval_is_supported(self):
        data = fixture()
        for cutoff in (iv(1535), iv(1536), iv(Q(3071, 2), 1536)):
            with self.subTest(cutoff=cutoff):
                result = evaluate_historical_closure(replace(
                    data, action=replace(data.action, main_cutoff=cutoff)))
                self.assertEqual(result.status, "MAIN_PROTECTED")

    def test_service_intersection_and_capacity_caps(self):
        data = fixture()
        service = ExecutedService(iv(1450, 1451), iv(1489, 1490), Q(1), Q(1500))
        result = evaluate_historical_closure(replace(data, service=(service,),
                                                     target_capacity=Q(1, 4)))
        self.assertEqual(result.V, Q(23, 4))
        self.assertEqual(result.status, "MAIN_PROTECTED")

    def test_overlapping_service_records_are_not_double_counted(self):
        data = fixture()
        result = evaluate_historical_closure(replace(data, service=data.service * 2))
        self.assertEqual(result.reason, "OVERLAPPING_SERVICE_RECORDS")
        self.assertEqual(result.status, "NOT_EVALUABLE")

    def test_touching_service_records_are_integrated_once(self):
        data = fixture()
        rows = (ExecutedService(iv(1460), iv(1470), Q(1, 4), Q(1471)),
                ExecutedService(iv(1470), iv(1480), Q(1, 4), Q(1481)))
        self.assertEqual(evaluate_historical_closure(replace(data, service=rows)).V, 5)

    def test_no_guaranteed_service_does_not_support(self):
        data = fixture()
        row = replace(data.service[0], start=iv(1460, 1483), end=iv(1482, 1484))
        result = evaluate_historical_closure(replace(data, service=(row,)))
        self.assertEqual(result.V, 0)
        self.assertEqual(result.status, "KEEP")

    def test_anchor_and_closure_inner_interval_are_not_optimized(self):
        data = fixture()
        for changed in (replace(data, anchor=Q(1229)),
                        replace(data, closure=replace(data.closure, end=iv(1200, 1515))),
                        replace(data, service_until=Q(1518))):
            with self.subTest(changed=changed):
                self.assertEqual(evaluate_historical_closure(changed).status, "KEEP")

    def test_fraction_endpoints_are_exact(self):
        with self.assertRaises(TypeError):
            Interval(1.1, 2)


if __name__ == "__main__":
    unittest.main()

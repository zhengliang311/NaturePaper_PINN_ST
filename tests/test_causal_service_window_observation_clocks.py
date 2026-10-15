"""Finite clock/domain arithmetic only; no traffic data, solves or inference."""
from fractions import Fraction as Q
import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
POPULATION = json.loads((ROOT / "configs/physics/t1_independent_supply_probability_development_design.json").read_text())
COMPETING = json.loads((ROOT / "configs/physics/t1_competing_service_development_design.json").read_text())
DEADLINE = Q(1517)


def last_visible(channel):
    schedule = POPULATION["observations"]
    first = Q(schedule["first_interval_end_s"])
    interval = Q(schedule["interval_s"])
    delay = Q(channel["available_delay_s"])
    rows = [(first + i * interval, first + i * interval + delay)
            for i in range(int((DEADLINE - first) // interval) + 1)
            if i % schedule["temporal_retention_every_n"] == channel["retain_remainder"]
            and first + i * interval + delay <= DEADLINE]
    return rows[-1]


class ObservationClockTests(unittest.TestCase):
    def test_count_intervals_and_delivery(self):
        expected = [(1425, 1440, 1445), (1440, 1455, 1460), (1455, 1470, 1475)]
        for channel, target in zip(POPULATION["observations"]["counts"], expected):
            observed, available = last_visible(channel)
            self.assertEqual((observed - 15, observed, available), target)

    def test_density_times_and_delivery(self):
        expected = [(1485, 1493), (1500, 1511)]
        for channel, target in zip(POPULATION["observations"]["densities"], expected):
            self.assertEqual(last_visible(channel), target)

    def test_next_retained_records_are_not_visible(self):
        schedule = POPULATION["observations"]
        spacing = Q(schedule["interval_s"]) * schedule["temporal_retention_every_n"]
        for channel in schedule["counts"] + schedule["densities"]:
            self.assertGreater(last_visible(channel)[1] + spacing, DEADLINE)

    def test_density_domain_precedes_first_clearance(self):
        zone = POPULATION["observations"]["densities"][1]
        self.assertEqual(zone["id"], "DENSITY_C_UP")
        length = Q(COMPETING["main_lengths_m"][zone["segment_index"]])
        fd = COMPETING["fundamental_diagram"]
        v, w = Q(fd["v_mps"]), Q(fd["w_mps"])
        observed = last_visible(zone)[0]
        x = [Q(zone["left_m"]), Q(zone["right_m"])]
        entrance_times = [observed - p / v for p in x]
        exit_times = [observed - (length - p) / w for p in x]
        self.assertEqual(entrance_times, [Q(7473, 5), Q(7464, 5)])
        self.assertEqual(exit_times, [Q(1488), Q(1494)])
        first_clearance = min(map(Q, COMPETING["incident"]["clearance_times_s"]))
        self.assertLess(max(entrance_times + exit_times), first_clearance)

    def test_other_information_does_not_supply_current_status(self):
        report = POPULATION["synthetic_report"]
        self.assertEqual((report["observed_at_s"], report["available_at_s"]), ("1200", "1210"))
        self.assertEqual(report["severity"], "UNKNOWN")
        self.assertEqual(report["clearance_or_recovery"], "UNKNOWN")
        self.assertEqual(DEADLINE - 5, Q(1512))
        self.assertLess(DEADLINE, Q(COMPETING["intervention"]["start_s"]))

    def test_mapping_is_not_an_old_inventory_evaluation_panel(self):
        self.assertNotIn(str(DEADLINE), POPULATION["issue_times_s"])
        self.assertEqual(COMPETING["signals"]["baseline_main_green_s"], "25")
        self.assertEqual(COMPETING["signals"]["startup_no_entry_s"], "2")


if __name__ == "__main__":
    unittest.main()

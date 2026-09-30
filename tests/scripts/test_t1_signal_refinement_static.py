"""Static configuration and signal-controller checks; no traffic evolution."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import run_t1_signal_refinement_diagnostic as RUNNER  # noqa: E402
import analyze_t1_signal_reference_evidence as ANALYZER  # noqa: E402


class HalfSecondSignalTableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.design = json.loads(
            (ROOT / "configs/physics/t1_signal_refinement_development_design.json").read_text(
                encoding="utf-8"
            )
        )
        cls.signal = json.loads(
            (ROOT / cls.design["signal_design_path"]).read_text(encoding="utf-8")
        )
        cls.original = json.loads(
            (ROOT / cls.design["base_design_path"]).read_text(encoding="utf-8")
        )
        cls.base = RUNNER.refined_base(cls.design, cls.original)
        cls.factors, cls.segments = RUNNER.build_phase_schedule(cls.design, cls.signal, cls.base)

    def test_physical_phase_boundaries_on_half_second_grid(self) -> None:
        self.assertEqual(self.factors.shape, (10800, 2))
        for seconds, expected in (
            (0.0, (1, 0)),
            (25.5, (1, 0)),
            (26.0, (0, 0)),
            (29.5, (0, 0)),
            (30.0, (0, 1)),
            (55.5, (0, 1)),
            (56.0, (0, 0)),
            (59.5, (0, 0)),
            (60.0, (1, 0)),
        ):
            np.testing.assert_array_equal(self.factors[int(seconds / 0.5)], expected)
        self.assertEqual(int(np.count_nonzero(np.all(self.factors > 0, axis=1))), 0)

    def test_phase_durations_and_original_configuration_are_preserved(self) -> None:
        expected_counts = np.asarray([52, 6, 2, 52, 6, 2]) * 90
        np.testing.assert_array_equal(np.bincount(self.segments), expected_counts)
        self.assertEqual(self.original["simulation"]["time_step_seconds"], 1.0)
        self.assertEqual(self.base["simulation"]["time_step_seconds"], 0.5)
        self.assertEqual(self.base["fundamental_diagram"], self.original["fundamental_diagram"])
        self.assertEqual(self.base["network"], self.original["network"])
        self.assertEqual(self.base["arms"], self.original["arms"])
        self.assertEqual(
            self.original["criteria"]["restriction_flow_tolerance_vehicles_per_step"], 1e-10
        )
        self.assertEqual(
            self.base["criteria"]["restriction_flow_tolerance_vehicles_per_step"], 5e-11
        )

    def test_supply_is_averaged_over_each_actual_half_second_interval(self) -> None:
        arm = next(row for row in self.base["arms"] if row["arm_id"] == "EVENT_RECOVERY")
        self.assertAlmostEqual(
            RUNNER.REF.BASE._primary_sink_factor(arm, 2100.0, 0.5), 0.2503125, places=15
        )
        self.assertAlmostEqual(
            RUNNER.REF.BASE._primary_sink_factor(arm, 2100.5, 0.5), 0.2509375, places=15
        )

    def test_restriction_uses_half_second_timestamps_and_flow_rate_tolerance(self) -> None:
        times = np.asarray([0.0, 0.5, 1.0, 1.5])
        raw = np.asarray([0.2, 0.2, 0.2])
        actual = raw.copy()
        actual[1] -= 7.5e-11
        result = RUNNER.restriction_readout(raw, actual, times, 1e-10, 1.0)
        self.assertEqual(result["onset_seconds"], 0.5)
        self.assertEqual(result["first_restricted_interval_end_seconds"], 1.0)
        self.assertEqual(result["last_restricted_interval_start_seconds"], 0.5)
        self.assertEqual(result["last_restricted_interval_end_seconds"], 1.0)
        self.assertEqual(result["clearance_seconds"], 1.0)
        self.assertEqual(result["restricted_step_count"], 1)
        self.assertEqual(result["duration_before_pre_recovery_end_seconds"], 0.5)
        self.assertEqual(result["interval_mass_tolerance_vehicles"], 5e-11)
        self.assertAlmostEqual(result["first_shortfall_vehicles_per_second"], 1.5e-10, delta=1e-16)


class QuarterSecondSignalTableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.design = json.loads(
            (ROOT / "configs/physics/t1_signal_quarter_second_development_design.json").read_text(
                encoding="utf-8"
            )
        )
        cls.signal = json.loads(
            (ROOT / cls.design["signal_design_path"]).read_text(encoding="utf-8")
        )
        cls.original = json.loads(
            (ROOT / cls.design["base_design_path"]).read_text(encoding="utf-8")
        )
        cls.base = RUNNER.refined_base(cls.design, cls.original)
        cls.factors, cls.segments = RUNNER.build_phase_schedule(cls.design, cls.signal, cls.base)

    def test_phase_boundary_seconds_and_fixed_inputs(self) -> None:
        self.assertEqual(self.factors.shape, (21600, 2))
        for seconds, expected in (
            (25.75, (1, 0)), (26.0, (0, 0)), (29.75, (0, 0)),
            (30.0, (0, 1)), (55.75, (0, 1)), (56.0, (0, 0)),
            (59.75, (0, 0)), (60.0, (1, 0)),
        ):
            np.testing.assert_array_equal(self.factors[int(seconds / 0.25)], expected)
        np.testing.assert_array_equal(
            np.bincount(self.segments), np.asarray([104, 12, 4, 104, 12, 4]) * 90
        )
        self.assertEqual(int(np.count_nonzero(np.all(self.factors > 0, axis=1))), 0)
        for field in ("fundamental_diagram", "network", "arms"):
            self.assertEqual(self.base[field], self.original[field])
        self.assertEqual(self.original["simulation"]["time_step_seconds"], 1.0)
        self.assertEqual(self.base["simulation"]["ctm_cell_widths_m"], [12.5, 6.25])
        self.assertEqual(
            self.base["criteria"]["restriction_flow_tolerance_vehicles_per_step"], 2.5e-11
        )

    def test_registered_budget_and_cfl_match_fixed_grid(self) -> None:
        steps = int(5400.0 / 0.25)
        lengths = [row["length_m"] for row in self.base["network"]["links"]]
        updates = steps * 2 * sum(int(sum(lengths) / width) for width in (12.5, 6.25))
        self.assertEqual(steps * 6, 129600)
        self.assertEqual(updates, 25920000)
        self.assertEqual(
            updates, self.design["new_six_cells"]["maximum_ctm_cell_updates_total"]
        )
        fd = self.base["fundamental_diagram"]
        self.assertAlmostEqual(fd["free_flow_speed_mps"] * 0.25 / 6.25, 5 / 9)
        self.assertAlmostEqual(fd["congestion_wave_speed_mps"] * 0.25 / 6.25, 1 / 6)

    def test_actual_quarter_interval_supply_mean(self) -> None:
        arm = next(row for row in self.base["arms"] if row["arm_id"] == "EVENT_RECOVERY")
        self.assertAlmostEqual(
            RUNNER.REF.BASE._primary_sink_factor(arm, 2100.0, 0.25), 0.25015625, places=15
        )
        self.assertAlmostEqual(
            RUNNER.REF.BASE._primary_sink_factor(arm, 2100.25, 0.25), 0.25046875, places=15
        )

    def test_quarter_restriction_readout_on_artificial_intervals(self) -> None:
        times = np.asarray([0.0, 0.25, 0.5, 0.75])
        raw = np.full(3, 0.1)
        actual = raw.copy()
        actual[1] -= 3.75e-11
        row = RUNNER.restriction_readout(raw, actual, times, 1e-10, 0.5)
        self.assertEqual(row["onset_seconds"], 0.25)
        self.assertEqual(row["last_restricted_interval_end_seconds"], 0.5)
        self.assertEqual(row["clearance_seconds"], 0.5)
        self.assertEqual(row["interval_mass_tolerance_vehicles"], 2.5e-11)
        self.assertAlmostEqual(row["first_shortfall_vehicles_per_second"], 1.5e-10, delta=1e-16)

    def test_fixed_window_integral_and_independent_readout_artificial_arrays(self) -> None:
        times = np.asarray([0.0, 0.25, 0.5, 0.75])
        permitted = np.asarray([[0.1, 0.0], [0.1, 0.0], [0.1, 0.0]])
        actual = permitted.copy()
        actual[1, 0] = 0.08
        receiving = np.asarray([0.1, 0.08, 0.1])
        details = {"merge_permitted": permitted, "merge_actual": actual,
                   "merge_receiving": receiving}
        runner = RUNNER.green_window_readout(details, times, [[0.0, 0.75]], 1e-10, 0.4)[0]
        independent = ANALYZER._green_windows(
            permitted, actual, receiving, times, [[0.0, 0.75]], 2.5e-11, 0.4
        )[0]
        self.assertEqual(runner, independent)
        self.assertEqual(runner["first_registered_restriction_seconds"], 0.25)
        self.assertEqual(runner["first_restricted_interval_end_seconds"], 0.5)
        self.assertAlmostEqual(runner["first_shortfall_vehicles_per_second"], 0.08)
        self.assertAlmostEqual(runner["integrated_sending_opportunity_shortfall_vehicles"], 0.02)

    def test_exit_extremum_decomposition_on_artificial_arrays(self) -> None:
        reference = {"time_seconds": np.asarray([0.0, 10.0, 20.0])}
        candidate = {"time_seconds": reference["time_seconds"]}
        for link in ("PRIMARY_EXIT", "BYPASS_EXIT"):
            reference[f"{link}_link_storage_vehicles"] = np.zeros(3)
        for sink in ("PRIMARY", "BYPASS"):
            reference[f"cumulative_diverge_{sink}_vehicles"] = np.zeros(3)
            reference[f"cumulative_{sink}_sink_discharge_vehicles"] = np.zeros(3)
        for link, sink, arrival, departure in (
            ("PRIMARY_EXIT", "PRIMARY", [0.0, 5.0, 6.0], [0.0, 2.0, 5.0]),
            ("BYPASS_EXIT", "BYPASS", [0.0, 1.0, 5.0], [0.0, 0.0, 2.0]),
        ):
            candidate[f"cumulative_diverge_{sink}_vehicles"] = np.asarray(arrival)
            candidate[f"cumulative_{sink}_sink_discharge_vehicles"] = np.asarray(departure)
            candidate[f"{link}_link_storage_vehicles"] = np.asarray(arrival) - departure
        runner = RUNNER.exit_storage_extrema(candidate, reference)
        self.assertEqual(runner, ANALYZER._exit_extrema(candidate, reference))
        self.assertEqual(runner["extrema"][0]["time_seconds"], 10.0)
        self.assertEqual(runner["extrema"][1]["time_seconds"], 20.0)
        self.assertEqual(runner["extrema"][0]["cumulative_arrival_errors_vehicles"], [5.0, 1.0])
        self.assertEqual(runner["extrema"][0]["cumulative_departure_errors_vehicles"], [2.0, 0.0])
        self.assertEqual(runner["maximum_abs_primary_minus_three_bypass_error_vehicles"], 8.0)


if __name__ == "__main__":
    unittest.main()

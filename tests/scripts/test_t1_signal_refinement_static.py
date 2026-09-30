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


if __name__ == "__main__":
    unittest.main()

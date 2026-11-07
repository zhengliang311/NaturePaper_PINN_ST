"""Finite manually specified records/profiles and mocked entry flow, no traffic solves."""
from fractions import Fraction as Q
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from cascade_pinn.physics import historical_closure_evaluation as h


ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "configs/physics/t1_historical_closure_independent_evaluation_design.json"
CONFIG, PHYSICAL, POPULATION = h.load_contract(CONFIG_PATH)
SUPPLY = {"onset_s": "1200", "t1_s": "1800", "t2_s": "2400", "a0": "0", "a1": "1/4",
          "initial_zero_atom": True, "sampling_rule": "U53_UNIT_UNIFORMS_EXACT_AFFINE_FRACTIONS"}
LATENTS = {"theta": Q(1, 4), "beta": Q(1, 4), "u_A": Q(1, 2), "u_F": Q(1, 2),
           "u_G": Q(1, 2), "u_closure": Q(1, 2)}
IDENTITY = {"event_id": "ARTIFICIAL_ONLY", "event_index": -1, "role": "HAND_WRITTEN_FIXTURE",
            "observation_stream_id": "ARTIFICIAL_JOINT_STREAM"}


def finite_boundaries():
    # Only hand-specified values at queried past times, not physical trajectories.
    return [SimpleNamespace(value=lambda _time, value=value: Q(value))
            for value in (0, 122, 119, 100, 0)]


def packet(supply=SUPPLY, latents=LATENTS):
    return h.generate_visible_packet(CONFIG, IDENTITY, latents, supply, finite_boundaries())


class HistoricalClosureEvaluationTests(unittest.TestCase):
    def test_contract_and_new_identity_are_fixed_without_drawing_events(self):
        self.assertEqual(CONFIG["sampling"]["event_count"], 400)
        row = h.event_identity(CONFIG, 399)
        self.assertEqual(row["event_id"], "CLOSURE_Q3_0399")
        self.assertEqual(row["observation_stream_id"], "OBS_627201_0399")
        for index in (-1, 400):
            with self.assertRaises(ValueError):
                h.event_identity(CONFIG, index)

    def test_draw_routing_uses_two_separate_seed_sequences_without_real_draws(self):
        fake_rng = SimpleNamespace(random=lambda: 0.25)
        with patch.object(h.np.random, "default_rng", return_value=fake_rng) as factory, \
                patch.object(h, "draw_supply", return_value=SUPPLY) as draw:
            identity, supply, latent = h.draw_event(CONFIG, 7)
        self.assertEqual([call.args[0].entropy for call in factory.call_args_list],
                         [[627101, 7], [627201, 7]])
        draw.assert_called_once_with(fake_rng)
        self.assertEqual(identity["event_index"], 7)
        self.assertEqual(supply, SUPPLY)
        self.assertEqual(latent["theta"], Q(-1, 4))
        self.assertTrue(all(latent[key] == Q(1, 4) for key in latent if key != "theta"))

    def test_both_recoveries_remain_in_main_profile(self):
        design = h.main_design(PHYSICAL, SUPPLY, "KEEP")
        capacity = Q(25, 52)
        profile = design.node_caps[3]
        self.assertEqual([(p.start, p.end, p.rate) for p in profile.segments],
            [(Q(0), Q(1200), capacity), (Q(1200), Q(1800), Q(0)),
             (Q(1800), Q(2400), capacity / 4), (Q(2400), Q(5400), capacity)])
        nonzero = {**SUPPLY, "a0": "1/5", "a1": "2/5", "initial_zero_atom": False}
        profile = h.main_design(PHYSICAL, nonzero, "KEEP").node_caps[3]
        self.assertEqual(profile.rate_at(Q(1300)), capacity / 5)
        self.assertEqual(profile.rate_at(Q(2000)), capacity * Q(2, 5))

    def test_main_only_loses_service_in_the_fixed_seven_second_interval(self):
        keep = h.main_design(PHYSICAL, SUPPLY, "KEEP")
        changed = h.main_design(PHYSICAL, SUPPLY, "CUTOFF1536")
        for index in (0, 1, 3, 4):
            self.assertEqual(keep.node_caps[index], changed.node_caps[index])
        base, action = keep.node_caps[2], changed.node_caps[2]
        cuts = sorted({p.start for p in base.segments} | {p.start for p in action.segments})
        different = [(t, base.rate_at(t), action.rate_at(t)) for t in cuts
                     if base.rate_at(t) != action.rate_at(t)]
        self.assertTrue(different)
        self.assertTrue(all(Q(1536) <= t < Q(1543) and b > a == 0 for t, b, a in different))

    def test_side_effective_start_is_1543_and_end_stays_1573(self):
        for load in ("LOW", "HIGH"):
            with self.subTest(load=load):
                design = h.side_design(PHYSICAL, load)
                profile = design.node_caps[1]
                self.assertEqual(profile.rate_at(Q(1543)), Q(25, 52))
                self.assertEqual(profile.rate_at(Q(1573)), 0)
                base = h.component_design(PHYSICAL, {"group": "SIDE_J2", "load": load, "action": "KEEP"})
                self.assertEqual(design.node_caps[0], base.node_caps[0])
                self.assertEqual(design.node_caps[2], base.node_caps[2])

    def test_joint_clock_and_offset_stay_out_of_visible_packet(self):
        visible = packet()
        self.assertEqual(set(visible), {*IDENTITY, "decision_s", "counts", "closure", "service"})
        text = json.dumps(visible)
        self.assertNotIn('"theta"', text)
        self.assertNotIn('"beta"', text)
        self.assertNotIn("t1_s", text)
        self.assertNotIn("t2_s", text)
        expected_times = {"A": Q(5761, 4), "F": Q(5833, 4), "G": Q(5801, 4),
                          "CLOSURE": Q(6057, 4)}
        self.assertEqual(h.acquisition_times(CONFIG, LATENTS), expected_times)
        for row in visible["counts"]:
            lo, hi = map(Q, row["physical_time_bounds"])
            self.assertLessEqual(lo, expected_times[row["id"]])
            self.assertLessEqual(expected_times[row["id"]], hi)
            self.assertEqual(Q(row["available_at_s"]), expected_times[row["id"]] + Q(3, 2))

    def test_quantized_bounds_contain_shared_offset_readings(self):
        visible = packet()
        true_counts = {"A": Q(122), "F": Q(119), "G": Q(100)}
        for row in visible["counts"]:
            lo, hi = map(Q, row["value_bounds"])
            self.assertEqual(hi - lo, 1)
            self.assertLessEqual(lo, true_counts[row["id"]] + LATENTS["beta"])
            self.assertLessEqual(true_counts[row["id"]] + LATENTS["beta"], hi)
        result = h.select_packet(CONFIG, visible)
        self.assertEqual((result["U"], result["M"]), ("3/4", "9/4"))
        self.assertEqual(result["selected_action"], "CUTOFF1536")

    def test_recorded_service_uses_inner_not_outer_window(self):
        result = h.select_packet(CONFIG, packet())
        self.assertEqual(result["V"], str(Q(21) * Q(25, 52)))
        self.assertEqual(result["z"], "3087/2")
        negative_clock = {**LATENTS, "theta": Q(-1, 4)}
        other = h.select_packet(CONFIG, packet(latents=negative_clock))
        self.assertEqual(other["V"], result["V"])

    def test_future_supply_change_does_not_change_visible_packet_or_selection(self):
        alternative = {**SUPPLY, "t1_s": "1900", "a1": "3/4", "t2_s": "3000"}
        self.assertEqual(packet(SUPPLY), packet(alternative))
        self.assertEqual(h.select_packet(CONFIG, packet(SUPPLY)),
                         h.select_packet(CONFIG, packet(alternative)))

    def test_earlier_partial_release_is_not_reported_as_zero_passage(self):
        for supply in ({**SUPPLY, "a0": "1/100"}, {**SUPPLY, "t1_s": "1400"}):
            with self.subTest(supply=supply):
                visible = packet(supply)
                self.assertFalse(visible["closure"]["physical_closed"])
                self.assertIsNone(visible["closure"]["start_time_bounds"])
                result = h.select_packet(CONFIG, visible)
                self.assertEqual(result["selected_action"], "KEEP")
                self.assertEqual(result["reason"], "PHYSICAL_ZERO_PASSAGE_NOT_ESTABLISHED")

    def test_zero_intermediate_capacity_uses_past_prefix_not_first_recovery_label(self):
        supply = {**SUPPLY, "t1_s": "1400", "a1": "0", "t2_s": "1800"}
        self.assertTrue(h.physically_closed_through(supply, Q(1514)))
        self.assertFalse(h.physically_closed_through(supply, Q(1800)))

    def test_late_packet_remains_not_evaluable(self):
        visible = packet()
        visible["counts"][0]["available_at_s"] = "1518"
        result = h.select_packet(CONFIG, visible)
        self.assertEqual(result["rule_status"], "NOT_EVALUABLE")
        self.assertIsNone(result["selected_action"])


class ConstructorOrderingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(ROOT / "scripts"))
        spec = importlib.util.spec_from_file_location("historical_constructor_fixture", ROOT / "scripts/run_t1_historical_closure_evaluation.py")
        cls.entry = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.entry)
        independent_spec = importlib.util.spec_from_file_location("historical_independent_fixture", ROOT / "scripts/analyze_t1_historical_closure_evaluation.py")
        cls.independent = importlib.util.module_from_spec(independent_spec)
        independent_spec.loader.exec_module(cls.independent)

    def test_handwritten_record_interface_matches_independent_implementation(self):
        identity = h.event_identity(CONFIG, 0)  # Identity only; no event or RNG draw.
        constant = finite_boundaries()
        piecewise = finite_boundaries()
        piecewise[1] = SimpleNamespace(value=lambda t: Q(122) + max(Q(0), t-Q(1440)) / 10)
        piecewise[2] = SimpleNamespace(value=lambda t: Q(119) + max(Q(0), t-Q(1458)) / 10)
        cases = [(constant, SUPPLY, LATENTS),
                 (piecewise, SUPPLY, {**LATENTS, "theta": Q(-1, 4)}),
                 (constant, {**SUPPLY, "t1_s": "1400"}, LATENTS),
                 (constant, {**SUPPLY, "t1_s": str(h.acquisition_times(CONFIG, LATENTS)["CLOSURE"])}, LATENTS)]
        for curves, supply, latents in cases:
            with self.subTest(supply=supply, theta=latents["theta"]):
                generated = h.generate_visible_packet(CONFIG, identity, latents, supply, curves)
                expected, times = self.independent.expected_visible_packet(CONFIG, 0, latents, supply, curves)
                self.assertEqual(generated, expected)
                self.assertEqual(times, {key: str(value) for key, value in h.acquisition_times(CONFIG, latents).items()})
                selected = h.select_packet(CONFIG, generated)
                expected_selection = self.independent.independent_selection(expected, CONFIG)
                self.assertEqual({key: value for key, value in selected.items() if key not in identity},
                                 expected_selection)

    def test_choice_is_saved_before_counterfactual_and_no_old_sides_are_read(self):
        entry = self.entry
        calls, order = [], []
        fake = SimpleNamespace(status="SERIAL_BOUNDARIES_CLOSED", boundaries=finite_boundaries())
        record = {"status": "SERIAL_BOUNDARIES_CLOSED", "error": None, "completed_until_s": "5400",
                  "analytic_event_count": 0, "elapsed_seconds": 0, "boundaries": [], "intervals": []}
        output, written = Path("ARTIFICIAL_MEMORY_ONLY"), {}
        def write_once(path, value):
            key = path.relative_to(output).as_posix()
            self.assertNotIn(key, written)
            written[key] = json.loads(json.dumps(value))
        def solve(component_id, design):
            calls.append(component_id)
            order.append(component_id + " START")
            if component_id == "CUTOFF1536":
                self.assertIn("visible-packet.json", written)
                self.assertIn("selection.json", written)
                self.assertIn("event-truth.json", written)
                self.assertEqual(written["selection.json"]["selected_action"], "CUTOFF1536")
                self.assertEqual(order[-2], "VISIBLE_PACKET_AND_SELECTION_SAVED")
            order.append(component_id + " COMPLETE")
            return fake
        with patch.object(entry, "draw_event", return_value=(IDENTITY, SUPPLY, LATENTS)), \
                patch.object(entry, "serial_boundary_record", return_value=record), \
                patch.object(entry, "component_statistics", return_value={"ledger": {"artificial": "0"}}), \
                patch.object(entry, "write_new", side_effect=write_once):
            rows = []
            for kind, value in entry.construct_components(CONFIG, PHYSICAL, output, "event", 0, solve, lambda: None):
                rows.append((kind, value))
                if kind == "selection":
                    order.append("VISIBLE_PACKET_AND_SELECTION_SAVED")
        self.assertEqual(calls, ["KEEP", "CUTOFF1536"])
        self.assertEqual([kind for kind, _ in rows], ["metadata", "selection", "complete"])
        self.assertEqual(set(rows[-1][1]["components"]), {"KEEP", "CUTOFF1536"})
        self.assertEqual(order, ["KEEP START", "KEEP COMPLETE", "VISIBLE_PACKET_AND_SELECTION_SAVED",
                                 "CUTOFF1536 START", "CUTOFF1536 COMPLETE"])

    def test_server_guard_runs_before_output_or_any_solver(self):
        args = SimpleNamespace(server_execution_ack=self.entry.ACK, allocation_id="fixture")
        with patch.object(self.entry.platform, "system", return_value="Windows"), \
                patch.object(self.entry, "solve_serial_reference") as solve:
            with self.assertRaises(RuntimeError):
                self.entry.run(args)
            solve.assert_not_called()

    def test_incomplete_first_arm_is_retained_and_no_second_arm_is_attempted(self):
        entry = self.entry
        output, written, calls = Path("ARTIFICIAL_MEMORY_ONLY"), {}, []
        record = {"status": "UNRESOLVED", "error": "artificial finite stop", "completed_until_s": "2",
                  "analytic_event_count": 1, "elapsed_seconds": 0, "boundaries": [], "intervals": []}
        fake = SimpleNamespace(status="UNRESOLVED", error="artificial finite stop")
        def solve(component_id, _design):
            calls.append(component_id)
            return fake
        def write(path, value):
            written[path.relative_to(output).as_posix()] = value
        with patch.object(entry, "draw_event", return_value=(IDENTITY, SUPPLY, LATENTS)), \
                patch.object(entry, "serial_boundary_record", return_value=record), \
                patch.object(entry, "component_statistics") as statistics, \
                patch.object(entry, "write_new", side_effect=write):
            stream = entry.construct_components(CONFIG, PHYSICAL, output, "event", 0, solve, lambda: None)
            kind, metadata = next(stream)
            self.assertEqual(kind, "metadata")
            with self.assertRaises(entry.UnresolvedSerialReference):
                next(stream)
        self.assertEqual(calls, ["KEEP"])
        self.assertEqual(metadata["components"]["KEEP"]["status"], "UNRESOLVED")
        self.assertIn("components/KEEP_boundaries.json", written)
        self.assertNotIn("selection.json", written)
        statistics.assert_not_called()

    def test_sides_are_two_fixed_new_components_not_new_events(self):
        entry = self.entry
        record = {"status": "SERIAL_BOUNDARIES_CLOSED", "error": None, "completed_until_s": "5400",
                  "analytic_event_count": 0, "elapsed_seconds": 0, "boundaries": [], "intervals": []}
        fake = SimpleNamespace(status="SERIAL_BOUNDARIES_CLOSED")
        calls = []
        def solve(component_id, _design):
            calls.append(component_id)
            return fake
        with patch.object(entry, "draw_event") as draw, \
                patch.object(entry, "serial_boundary_record", return_value=record), \
                patch.object(entry, "component_statistics", return_value={"ledger": {"artificial": "0"}}), \
                patch.object(entry, "write_new") as write:
            rows = list(entry.construct_components(CONFIG, PHYSICAL, Path("ARTIFICIAL_MEMORY_ONLY"),
                                                     "sides", None, solve, lambda: None))
        draw.assert_not_called()
        self.assertEqual(calls, ["S2_LOW_CUTOFF1536", "S2_HIGH_CUTOFF1536"])
        self.assertEqual(write.call_count, 2)
        self.assertEqual(rows[-1][1]["identity"], {"role": CONFIG["sampling"]["role"]})


if __name__ == "__main__":
    unittest.main()

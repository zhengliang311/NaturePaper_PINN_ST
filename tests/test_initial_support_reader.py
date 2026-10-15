"""Artificial field-only examples; no traffic evolution or real data."""
import importlib.util
import io
import json
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('support_reader', Path(__file__).resolve().parents[1] / 'scripts/read_t1_initial_support.py')
reader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reader)


class SupportReaderTest(unittest.TestCase):
    def row(self, means=(0., 0.), zero=True):
        return {'panel_id': 'P009', 'branch_id': 'ZERO', 'call_index': 0,
                'means': list(means), 'error': None, 'zero_likelihood': zero,
                'log_likelihood': None if zero else -3., 'forward_id': 'P000001',
                'parameters': dict(onset_s='1', a0='0', t1_s='2', a1='1/2', t2_s='3')}

    def observations(self):
        return [{'value': 2}, {'value': 0}]

    def test_all_hard_zero_reasons(self):
        result = reader.join_call(self.row(), [{'value': 2}, {'value': 3}])
        self.assertEqual(result['zero_mean_positive_count_indices'], [0, 1])

    def test_zero_count_is_not_hard_zero(self):
        self.assertEqual(reader.join_call(self.row((1., 0.), False), self.observations())['zero_mean_positive_count_indices'], [])

    def test_small_positive_mean_is_not_zero(self):
        self.assertFalse(reader.join_call(self.row((1e-20, 0.), False), self.observations())['zero_likelihood'])

    def test_disagreement_stops(self):
        with self.assertRaises(ValueError):
            reader.join_call(self.row((1., 0.)), self.observations())

    def test_missing_mean_stops(self):
        with self.assertRaises(ValueError):
            reader.join_call(self.row((0.,)), self.observations())

    def test_prefix_stops_before_next_record(self):
        stream = io.StringIO(json.dumps(self.row()) + '\nNOT_READ')
        self.assertEqual(len(reader.read_initial_calls(stream, self.observations(), 1)), 1)

    def test_incomplete_prefix_stops(self):
        with self.assertRaises(ValueError):
            reader.read_initial_calls(io.StringIO(json.dumps(self.row())), self.observations(), 2)

    def test_future_input_stops(self):
        row = {'kind': 'COUNT_INCREMENT', 'value': 1, 'interval_start_s': '1',
               'observed_at_s': '2', 'available_at_s': '2171'}
        contents = {'panels': [{'event_id': 'TUNE_00', 'role': 'tune', 'issue_time_s': '2170',
            'design_id': 'BOUNDARY_COUNTS', 'observation_panel': {'observations': [row]}}]}
        with self.assertRaises(ValueError):
            reader.select_observations(contents)


if __name__ == '__main__':
    unittest.main()

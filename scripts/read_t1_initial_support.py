#!/usr/bin/env python3
"""Read 64 existing ZERO initial calls; no forward model or evaluation labels."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from fractions import Fraction
import json
import math
import os
from pathlib import Path
import platform
import sys
import time

BASE = Path('/home/erzhu419/NaturePaper_PINN_ST_runs')
ORIGIN = BASE / 't1_stratified_973aa87_r1/smc-results'
DATA = BASE / 't1_train_tune_6a18a97_r1/dataset-results/inference-inputs.json'
PYTHON = '/home/erzhu419/NaturePaper_PINN_ST_envs/pinn_py311_torch260_cu118/bin/python'
KEYS = ('onset_s', 'a0', 't1_s', 'a1', 't2_s')
THREADS = ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS')


def select_observations(contents):
    selected = [p for p in contents['panels'] if p['event_id'] == 'TUNE_00'
                and str(p['issue_time_s']) == '2170' and p['design_id'] == 'BOUNDARY_COUNTS']
    if len(selected) != 1 or selected[0]['role'] != 'tune':
        raise ValueError('canonical inference panel missing, duplicated or wrong role')
    observations = selected[0]['observation_panel']['observations']
    if not observations:
        raise ValueError('empty count panel')
    for row in observations:
        y = float(row['value'])
        if row['kind'] != 'COUNT_INCREMENT' or not math.isfinite(y) or y < 0 or not y.is_integer():
            raise ValueError('invalid count input, not a physical zero-mean explanation')
        end = Fraction(str(row['observed_at_s']))
        if not 0 <= Fraction(str(row['interval_start_s'])) < end <= 2170:
            raise ValueError('count interval outside visible prefix')
        if Fraction(str(row['available_at_s'])) > 2170:
            raise ValueError('count not available at issue')
        if row.get('revised_at_s') is not None and Fraction(str(row['revised_at_s'])) > 2170:
            raise ValueError('future count revision')
    return observations


def join_call(row, observations):
    if row['error'] is not None or len(row['means']) != len(observations):
        raise ValueError('callback error or observation/mean length mismatch')
    reasons = []
    for index, (observation, mean) in enumerate(zip(observations, row['means'])):
        if not math.isfinite(mean) or mean < 0:
            raise ValueError('invalid stored Poisson mean')
        if observation['value'] > 0 and mean == 0:
            reasons.append(index)
    if bool(reasons) != row['zero_likelihood']:
        raise ValueError('stored hard-zero flag not explained by visible positive counts')
    ll = row['log_likelihood']
    if (reasons and ll is not None) or (not reasons and (ll is None or not math.isfinite(ll))):
        raise ValueError('inconsistent stored likelihood status')
    parameters = {key: row['parameters'][key] for key in KEYS}
    if Fraction(parameters['a0']) != 0:
        raise ValueError('selected call is not an initial zero-capacity history')
    return {'initial_index': row['call_index'], 'parameters': parameters,
            'forward_id': row['forward_id'], 'zero_likelihood': row['zero_likelihood'],
            'zero_mean_positive_count_indices': reasons}


def read_initial_calls(handle, observations, expected_count=64):
    result = []
    for line in handle:
        row = json.loads(line)
        if row['panel_id'] != 'P009' or row['branch_id'] != 'ZERO':
            continue
        if row['call_index'] != len(result):
            raise ValueError('initial callback order or count differs')
        result.append(join_call(row, observations))
        if len(result) == expected_count:
            return result
    raise ValueError('incomplete initial call prefix')


def runtime():
    return {'hostname': platform.node(), 'system': platform.system(), 'kernel': platform.release(),
            'python_executable': sys.executable, 'python_version': platform.python_version(),
            'cpu_affinity': sorted(os.sched_getaffinity(0)),
            'threads': {name: os.environ.get(name) for name in THREADS}}


def utc():
    return datetime.now(timezone.utc).isoformat()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--source-commit', required=True)
    args = parser.parse_args()
    if platform.system() != 'Linux' or args.output_dir.parent != BASE:
        raise ValueError('server-only reader needs a new direct child of the run root')
    import resource
    import signal
    resource.setrlimit(resource.RLIMIT_AS, (512 * 1024**2, 512 * 1024**2))
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError('30 s read budget')))
    args.output_dir.mkdir(exist_ok=False)
    started = time.monotonic()
    signal.alarm(30)
    before = runtime()
    source_before = Path(__file__).read_bytes()
    files = [DATA, ORIGIN / 'smc-summary.json', ORIGIN / 'likelihood-calls.jsonl']
    stats = {}
    record = {'scope': 'BOUNDED_EXISTING_INITIAL_SUPPORT_DIAGNOSTIC', 'source_commit': args.source_commit,
              'source_file': str(Path(__file__)), 'source_deployment': 'COMMITTED_FILE_SET',
              'started_at_utc': utc(), 'pid': os.getpid(), 'runtime_before': before,
              'new_traffic_solutions': 0, 'evaluation_labels_opened': False,
              'maximum_selected_calls': 64, 'wall_budget_s': 30, 'memory_budget_mib': 512,
              'status': 'PARTIAL', 'error': None}
    code = 2
    try:
        if (before['hostname'] != 'erzhu419-Super-Server' or before['python_version'] != '3.11.15'
                or sys.executable != PYTHON or before['cpu_affinity'] != [23]
                or any(before['threads'][name] != '1' for name in THREADS)):
            raise ValueError('current stdlib reader runtime differs from declared GPU2 CPU23 environment')
        for path in files:
            st = path.stat()
            stats[str(path)] = {'size': st.st_size, 'mtime_ns': st.st_mtime_ns}
        meta = json.loads(files[1].read_text())
        panel = [p for p in meta['panels'] if p['panel_id'] == 'P009']
        if (meta['event_id'] != 'TUNE_00' or len(panel) != 1 or
                (str(panel[0]['issue_time_s']), panel[0]['design_id'], panel[0]['n_particles'], panel[0]['status'])
                != ('2170', 'BOUNDARY_COUNTS', 64, 'COMPLETE')):
            raise ValueError('existing panel identity differs')
        observations = select_observations(json.loads(DATA.read_text()))
        with files[2].open() as handle:
            rows = read_initial_calls(handle, observations)
        fields = ('channel_id', 'node_index', 'interval_start_s', 'observed_at_s',
                  'available_at_s', 'revised_at_s', 'value')
        reasons = sorted({i for row in rows for i in row['zero_mean_positive_count_indices']})
        record.update(rows=rows, count_observation_count=len(observations),
            hard_zero_count=sum(row['zero_likelihood'] for row in rows),
            finite_likelihood_count=sum(not row['zero_likelihood'] for row in rows),
            reason_observations=[{'observation_index': i, **{k: observations[i].get(k) for k in fields},
                'predicted_mean': 0, 'affected_initial_count': sum(i in r['zero_mean_positive_count_indices'] for r in rows)}
                for i in reasons])
        after = runtime()
        unchanged = all(path.stat().st_size == stats[str(path)]['size'] and
                        path.stat().st_mtime_ns == stats[str(path)]['mtime_ns'] for path in files)
        if before != after or not unchanged or Path(__file__).read_bytes() != source_before:
            raise ValueError('runtime, source bytes or input metadata changed during read')
        record['status'], code = 'COMPLETE_BOUNDED_FIELD_JOIN', 0
    except Exception as exc:
        record['error'] = {'type': type(exc).__name__, 'message': str(exc)}
    finally:
        signal.alarm(0)
        record.update(runtime_after=runtime(), input_metadata=stats, finished_at_utc=utc(),
                      elapsed_s=time.monotonic() - started, peak_rss_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
                      reader_exit_code=code)
        payload = json.dumps(record, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
        if len(payload.encode()) > 131072:
            raise ValueError('small record exceeds 128 KiB; preserve remotely without printing')
        (args.output_dir / 'support-summary.json').write_text(payload, encoding='utf-8')
        print(payload, flush=True)
    return code


if __name__ == '__main__':
    raise SystemExit(main())

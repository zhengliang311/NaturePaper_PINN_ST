"""Read-only review fixtures: synthetic ACI inputs and production-generated metadata.

No traffic data, training, SUMO, scheduler or remote calls.
"""
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/remote/v10_closure"))
import run_v10_1_holdout_probing_ipw as ipw
import run_v10_r3_same_clock_worker as worker


def probe_case(available):
    return ipw.simulate_probed_aci(
        test_rows=[{} for _ in range(4)],
        p_test=np.array([0.9] * 4), y_test=np.array([0] * 4),
        t_avail_arr=np.array(available, dtype=float),
        t_issue_arr=np.array([0, 1, 2, 3], dtype=float),
        s0_sorted=np.array([0.2] * 20), s1_sorted=np.array([0.8] * 20),
        q_probe=0.5, mode="ipw_unbiased", probe_u=np.zeros(4),
        alpha=0.1, gamma=0.1,
    )


early, early_actions = probe_case([2, 3, 4, 5])
late, late_actions = probe_case([100, 101, 102, 103])
assert early["n_probed"] == 2 and early["final_a0"] == 0
assert late["n_probed"] == 4 and late["final_a0"] == 0.1
assert not early_actions.any() and not late_actions.any()
print("PRODUCTION_PROBE_DELAY_PASS", {"early_probes": early["n_probed"], "late_probes": late["n_probed"], "early_final_a0": early["final_a0"], "late_final_a0": late["final_a0"]})

# The supported fixed shift catalogue cannot have another event's feedback
# between one event's issue and its horizon maturity.
catalogue = worker.build_continuous_shift_catalog()
gaps = [b["t_0"] - a["t_0"] for shift in catalogue for a, b in zip(shift["events"], shift["events"][1:])]
assert min(gaps) > 1200
print("PRODUCTION_SHIFT_GAP_PASS", {"n_shifts": len(catalogue), "min_onset_gap_s": min(gaps), "label_horizon_s": 1200})

# Logical distinction only, not evidence this pair occurs in actual runs.
p, q0, q1 = 0.7, 0.6, 0.2
prediction_set = [y for y, inc in [(0, p <= q0), (1, 1 - p <= q1)] if inc]
assert prediction_set == [] and (p > q0)
print("SET_IDENTITY_COUNTEREXAMPLE_ONLY", {"set": prediction_set, "one_sided_trigger": p > q0, "actual_traffic_occurrence": "NOT_TESTED"})

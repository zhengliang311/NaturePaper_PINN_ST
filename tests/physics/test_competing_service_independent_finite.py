"""Hand-written phase/curve/ledger examples; no new or prior traffic is solved."""
from copy import deepcopy
from fractions import Fraction as Q
import importlib.util
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/"scripts"))
SPEC = importlib.util.spec_from_file_location("competing_independent_finite", ROOT/"scripts/analyze_t1_competing_service.py")
READ = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(READ)


def config():
    return json.loads((ROOT/"configs/physics/t1_competing_service_development_design.json").read_text(encoding="utf-8"))


def short_record(name="M_1500_KEEP", horizon=1):
    design = config()
    design["horizon_s"] = str(horizon)
    spec = READ.component_specs(design)[name]
    n, demand, cap = len(spec["lengths"]), spec["demand"], READ.physical(design)[3]
    rates = [demand]+[Q(0)]*n
    bounds = [[{"start_s": "0", "end_s": str(horizon), "initial_count_veh": "0", "rate_veh_per_s": str(r)}] for r in rates]
    caps = READ.capacities(Q(1, 2), spec, design)
    intervals = [{"start_s": "0", "end_s": str(horizon), "node_capacity": list(map(str, caps)),
        "sending": list(map(str, rates)), "receiving": [str(cap)]*(n+1),
        "nominal_permitted_sending": list(map(str, rates)), "actual_flow": list(map(str, rates)),
        "queue_gap": ["0"]*n, "storage_margin": [str(Q(3,20)*length) for length in spec["lengths"]],
        "queue_gap_derivative": ["0"]*n, "storage_margin_derivative": [str(-demand)]+["0"]*(n-1),
        "green_receiving_limited": [False]*(n+1)}]
    return {"status": "SERIAL_BOUNDARIES_CLOSED", "error": None, "completed_until_s": str(horizon),
            "boundaries": bounds, "intervals": intervals}, spec, design


def test_declared_clearance_and_complete_cycle_checks():
    design = config()
    READ.validate_design(design)
    design["signals"]["yellow_s"] = "2"
    with pytest.raises(ValueError, match="geometry formula"):
        READ.validate_design(design)


@pytest.mark.parametrize("action,main_end,side_begin", [("KEEP",1543,1550),("TO_SIDE",1535,1542),("TO_MAIN",1551,1558)])
def test_independent_signal_windows_exclude_startup_yellow_all_red_and_conflicts(action, main_end, side_begin):
    design, cap = config(), Q(25, 52)
    rate = lambda t, side: READ.signal_capacity(Q(t), design, "J2", action, side)
    assert rate(1519, False) == 0 and rate(1520, False) == cap
    assert rate(main_end, False) == 0 and rate(main_end-Q(1,2), False) == cap
    assert rate(side_begin-Q(1,2), True) == 0 and rate(side_begin, True) == cap
    assert rate(1573, True) == 0
    for t in range(1518, 1578):
        assert not (rate(Q(t)+Q(1,2), False) and rate(Q(t)+Q(1,2), True))
    assert READ.signal_capacity(Q(1580), design, "J2", action, False) == cap  # following cycle baseline


def test_fourteen_components_and_twelve_cases_reuse_only_identical_inputs():
    design = config()
    specs, cases = READ.component_specs(design), READ.expected_cases(design)
    assert len(specs) == 14 and len(cases) == 12
    assert sum(s["group"] == "MAIN" for s in specs.values()) == 6
    assert sum(s["group"] == "SIDE_J1" for s in specs.values()) == 2
    assert sum(s["group"] == "SIDE_J2" for s in specs.values()) == 6
    assert cases[0]["component_ids"]["MAIN"] == cases[6]["component_ids"]["MAIN"]
    assert specs["M_1500_KEEP"]["free_time"] == 54 and specs["S1_LOW"]["free_time"] == 36


@pytest.mark.parametrize("name", ["M_1500_KEEP", "S2_LOW_KEEP"])
def test_positive_length_empty_initial_interval_two_and_four_links(name):
    record, spec, design = short_record(name)
    checked = READ.verify_component(record, spec, design)
    assert checked["joint_intervals_checked"] == 1
    assert list(map(Q, checked["max_inventory_veh"])) == [spec["demand"]]+[0]*(len(spec["lengths"])-1)
    assert all(not rows for rows in checked["receiving_limited_intervals"].values())


def test_wrong_capacity_and_omitted_service_cut_are_rejected():
    record, spec, design = short_record()
    record["intervals"][0]["node_capacity"][1] = "1"
    with pytest.raises(ValueError, match="node_capacity differs"):
        READ.verify_component(record, spec, design)
    record, spec, design = short_record(horizon=3)
    with pytest.raises(ValueError, match="omitted current delayed or service cut"):
        READ.verify_component(record, spec, design)


def test_shared_flux_and_continuity_errors_are_rejected():
    record, spec, design = short_record()
    record["intervals"][0]["actual_flow"][0] = "0"
    with pytest.raises(ValueError, match="actual_flow differs"):
        READ.verify_component(record, spec, design)
    record, spec, design = short_record()
    record["boundaries"][0][0]["initial_count_veh"] = "1"
    with pytest.raises(ValueError, match="continuous nonnegative"):
        READ.verify_component(record, spec, design)


def test_all_eleven_time_moment_fields_count_unentered_and_unfinished_attempts():
    def curve(delay):
        rows = ([{"start_s":"0", "end_s":str(delay), "initial_count_veh":"0", "rate_veh_per_s":"0"}] if delay else [])
        rows.append({"start_s":str(delay), "end_s":"4", "initial_count_veh":"0", "rate_veh_per_s":"1/4"})
        return READ.AffineCurve(rows, Q(4))
    ledger = READ.demand_ledger([curve(0), curve(1), curve(2)], Q(4), Q(1,2), Q(2))
    assert list(ledger.values()) == [2, 1, Q(1,2), 1, Q(3,2), 2, Q(3,2), Q(7,2), 3, Q(1,2), Q(1,4)]
    assert ledger["attempted_vehicles"] != ledger["entered_vehicles"]


def test_prefix_compares_exogenous_inputs_not_only_identical_boundaries():
    design = config()
    specs = READ.component_specs(design)
    curves = [READ.AffineCurve([{"start_s":"0", "end_s":"5400", "initial_count_veh":"0", "rate_veh_per_s":"0"}], Q(5400)) for _ in range(5)]
    a, b = specs["M_1500_KEEP"], specs["M_2100_KEEP"]
    READ.same_prefix(curves, curves, Q(1470), a, b, design)
    with pytest.raises(ValueError, match="supply or action prefix"):
        READ.same_prefix(curves, curves, Q(1501), a, b, design)


def test_total_normalization_and_future_intersection_do_not_hide_direction_harm():
    design = config()
    specs = READ.component_specs(design)
    ledgers = {k: dict.fromkeys(READ.FIELDS, Q(0)) for k in specs}
    for name, values in ledgers.items():
        values[READ.FIELDS[0]] = 100 if name.startswith("M_") else 10
        values[READ.FIELDS[9]] = 100 if name.startswith("M_") else 10
        values[READ.FIELDS[-1]] = 1
        if name.endswith("TO_SIDE") and name.startswith("M_1500"):
            values[READ.FIELDS[9]] -= 20
        if name.endswith("TO_MAIN") and name.startswith("M_"):
            values[READ.FIELDS[9]] -= 30
        if name.endswith("TO_MAIN") and name.startswith("S2_"):
            values[READ.FIELDS[3]] = 1  # a total improvement still transfers harm
    result = READ.paired_readout(READ.expected_cases(design), ledgers, design)
    assert len(result["group_rows"]) == 36 and len(result["total_rows"]) == 12
    assert len(result["comparison_rows"]) == 8
    assert result["beneficial_action_intersection"] == {"LOW": [], "HIGH": []}
    rows = result["comparison_rows"]
    assert rows[0][-1] is True and rows[1][-1] is False and rows[2][-1] is False
    to_side_total = result["total_rows"][1]
    assert Q(to_side_total[-1]) == Q(100,120)  # raw losses / raw attempts, not direction means


def test_adjacent_receiving_losses_merge_but_red_gap_does_not():
    assert READ.merge_intervals([(Q(1),Q(2)),(Q(2),Q(3)),(Q(4),Q(5))]) == [["1","3"],["4","5"]]

"""Hand-written interval/record fixtures only; no traffic solve or old data read."""
from copy import deepcopy
from fractions import Fraction as Q
import importlib.util
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
SPEC = importlib.util.spec_from_file_location("historical_closure_independent", ROOT/"scripts/analyze_t1_historical_closure_evaluation.py")
READ = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(READ)


def contract():
    return json.loads((ROOT/"configs/physics/t1_historical_closure_independent_evaluation_design.json").read_text(encoding="utf-8"))


def physical():
    return json.loads((ROOT/"configs/physics/t1_competing_service_development_design.json").read_text(encoding="utf-8"))


def supply():
    return {"onset_s": "1200", "t1_s": "1600", "t2_s": "1900", "a0": "0", "a1": "1/2",
            "initial_zero_atom": True, "sampling_rule": "U53_UNIT_UNIFORMS_EXACT_AFFINE_FRACTIONS"}


class ArithmeticBoundary:
    """A stub for record arithmetic, not an initially empty traffic solution."""
    def __init__(self, value):
        self.constant = Q(value)

    def value(self, _time):
        return self.constant


def packet_fixture(theta="0", beta="0"):
    latents = {"theta": theta, "beta": beta, **{name: "1/2" for name in ("u_A", "u_F", "u_G", "u_closure")}}
    curves = [ArithmeticBoundary(v) for v in (0, 121, Q(475, 4), 100, 0)]
    packet, times = READ.expected_visible_packet(contract(), 0, latents, supply(), curves)
    return packet, times, latents, curves


def short_record(name="KEEP", horizon=1):
    design = physical()
    design["horizon_s"] = str(horizon)
    spec = READ.component_spec(design, name, supply() if name in ("KEEP", "CUTOFF1536") else None)
    n, demand, cap = len(spec["lengths"]), spec["demand"], Q(25, 52)
    flow = [demand]+[Q(0)]*n
    bounds = [[{"start_s": "0", "end_s": str(horizon), "initial_count_veh": "0", "rate_veh_per_s": str(q)}] for q in flow]
    caps = [demand, Q(0), Q(0), cap, cap] if n == 4 else [demand, cap, cap]
    row = {"start_s": "0", "end_s": str(horizon), "node_capacity": list(map(str, caps)),
           "sending": list(map(str, flow)), "receiving": [str(cap)]*(n+1),
           "nominal_permitted_sending": list(map(str, flow)), "actual_flow": list(map(str, flow)),
           "queue_gap": ["0"]*n, "storage_margin": [str(Q(3, 20)*length) for length in spec["lengths"]],
           "queue_gap_derivative": ["0"]*n, "storage_margin_derivative": [str(-demand)]+["0"]*(n-1),
           "green_receiving_limited": [False]*(n+1)}
    record = {"status": "SERIAL_BOUNDARIES_CLOSED", "error": None, "completed_until_s": str(horizon),
              "analytic_event_count": 1, "elapsed_seconds": 0, "boundaries": bounds, "intervals": [row]}
    return record, spec, design


def test_fixed_contract_and_original_population_are_accepted():
    config = contract()
    population = json.loads((ROOT/config["supply_population_path"]).read_text(encoding="utf-8"))
    READ.validate_contract(config, physical(), population)
    config["sampling"]["event_count"] += 1
    with pytest.raises(ValueError, match="population identity"):
        READ.validate_contract(config, physical(), population)


def test_two_step_supply_is_not_replaced_by_binary_clearance():
    design = physical()
    spec = READ.component_spec(design, "KEEP", supply())
    cap = Q(25, 52)
    assert [READ.node_capacities(Q(t), spec, design)[3] for t in (1199, 1200, 1599, 1600, 1899, 1900)] == [cap, 0, 0, cap/2, cap/2, cap]
    assert {Q(1200), Q(1600), Q(1900)} <= READ.service_cuts(spec, design)


def test_latest_cutoff_has_exact_main_and_crossing_windows():
    design = physical()
    assert READ.signal_windows(design, "J2", "KEEP", Q(1518)) == ((1520, 1543), (1550, 1573))
    assert READ.signal_windows(design, "J2", "CUTOFF1536", Q(1518)) == ((1520, 1536), (1543, 1573))
    assert READ.signal_windows(design, "J2", "CUTOFF1536", Q(1578)) == ((1580, 1603), (1610, 1633))


@pytest.mark.parametrize("name", ["KEEP", "CUTOFF1536", "S2_LOW_CUTOFF1536", "S2_HIGH_CUTOFF1536"])
def test_hand_empty_initial_one_second_records(name):
    record, spec, design = short_record(name)
    checked = READ.verify_component(record, spec, design)
    assert checked["joint_intervals_checked"] == 1
    assert list(map(Q, checked["max_inventory_veh"])) == [spec["demand"]]+[0]*(len(spec["lengths"])-1)
    assert Q(checked["ledger"]["completed_vehicles"]) == 0
    assert Q(checked["ledger"]["unfinished_vehicles"]) == spec["demand"]


@pytest.mark.parametrize("field", ["node_capacity", "actual_flow", "queue_gap_derivative", "storage_margin"])
def test_independent_interval_mutations_are_not_accepted(field):
    record, spec, design = short_record()
    record["intervals"][0][field][0] = "999"
    with pytest.raises(ValueError):
        READ.verify_component(record, spec, design)


def test_omitted_service_cut_and_extended_forward_budget_are_rejected():
    record, spec, design = short_record(horizon=3)
    with pytest.raises(ValueError, match="omitted"):
        READ.verify_component(record, spec, design)
    record, spec, design = short_record()
    record["elapsed_seconds"] = 16
    with pytest.raises(ValueError, match="budget"):
        READ.verify_component(record, spec, design)


@pytest.mark.parametrize("theta", ["-1/2", "0", "1/4"])
def test_common_clock_buckets_leave_21_seconds_of_certain_service(theta):
    packet, _times, _latents, _curves = packet_fixture(theta)
    choice = READ.independent_selection(packet, contract())
    assert choice["rule_status"] == "MAIN_PROTECTED"
    assert Q(choice["V"]) == Q(525, 52)
    assert Q(choice["z"]) == Q(3087, 2)
    assert all(Q(r["available_at_s"]) <= 1517 for r in (*packet["counts"], packet["closure"], *packet["service"]))


def test_common_count_origin_cancels_without_integerizing_physics():
    packet, *_ = packet_fixture()
    before = READ.independent_selection(packet, contract())
    for row in packet["counts"]:
        row["n"] += 17
        row["value_bounds"] = [str(Q(x)+17) for x in row["value_bounds"]]
    equal = READ.independent_selection(packet, contract())
    assert (before["U"], before["M"]) == (equal["U"], equal["M"]) == ("3/4", "5/4")
    packet["counts"][1]["baseline_id"] = "independent-reset"
    assert READ.independent_selection(packet, contract())["rule_status"] == "INCOMPATIBLE"


def test_false_physical_closure_cannot_be_rescued_by_favorable_counts():
    packet, *_ = packet_fixture()
    packet["closure"]["physical_closed"] = False
    packet["closure"]["start_time_bounds"] = None
    choice = READ.independent_selection(packet, contract())
    assert choice["selected_action"] == "KEEP"
    assert choice["reason"] == "PHYSICAL_ZERO_PASSAGE_NOT_ESTABLISHED"


@pytest.mark.parametrize("last_zero_stage", [False, True])
def test_monitor_at_recovery_instant_reports_restored(last_zero_stage):
    _packet, _times, latents, curves = packet_fixture()
    changes = supply()
    if last_zero_stage:
        changes.update({"t1_s": "1500", "a1": "0", "t2_s": "3029/2"})
    else:
        changes["t1_s"] = "3029/2"
    packet, times = READ.expected_visible_packet(contract(), 0, latents, changes, curves)
    assert Q(times["CLOSURE"]) == Q(3029, 2)
    assert packet["decision_s"] == contract()["information"]["decision_s"]
    assert packet["closure"]["physical_closed"] is False
    assert packet["closure"]["start_time_bounds"] is None


def test_late_record_and_unprotected_execution_are_rejected():
    packet, *_ = packet_fixture()
    packet["counts"][0]["available_at_s"] = "1518"
    choice = READ.independent_selection(packet, contract())
    assert choice["rule_status"] == "NOT_EVALUABLE"
    assert choice["selected_action"] is None
    packet, *_ = packet_fixture()
    packet["closure"]["end_time_bounds"] = ["1512", "1513"]
    assert READ.independent_selection(packet, contract())["reason"] == "WITHDRAWAL_NOT_CONTAINED_IN_PROTECTED_WINDOW"
    config = contract()
    config["execution"]["actual_main_cutoff_s"][0] = "1534"
    packet, *_ = packet_fixture()
    assert READ.independent_selection(packet, config)["reason"] == "ACTION_OUTSIDE_FIXED_EXECUTION_SET"


def test_incompatible_records_are_not_successful_keep():
    packet, *_ = packet_fixture()
    packet["counts"][1]["baseline_id"] = "unrelated-origin"
    choice = READ.independent_selection(packet, contract())
    assert choice["rule_status"] == "INCOMPATIBLE" and choice["selected_action"] is None


def test_actual_log_order_establishes_pre_counterfactual_selection():
    lines = ["2026-11-07T00:00:01Z KEEP SERIAL_BOUNDARIES_CLOSED",
             "2026-11-07T00:00:02Z VISIBLE_PACKET_AND_SELECTION_SAVED",
             "2026-11-07T00:00:03Z CUTOFF1536 START"]
    assert READ.check_selection_order("\n".join(lines))
    with pytest.raises(ValueError, match="not saved before"):
        READ.check_selection_order("\n".join((lines[0], lines[2], lines[1])))
    with pytest.raises(ValueError, match="missing or repeated"):
        READ.check_selection_order("\n".join(lines[1:]))


def test_joint_truth_witness_checks_record_count_and_delivery_errors():
    packet, times, latents, curves = packet_fixture()
    truth = {"observation_latents": latents, "acquisition_physical_times_s": times}
    assert READ.verify_packet_witness(packet, truth, contract(), curves)["joint_count_clock_and_bias_witness"]
    packet["counts"][0]["value_bounds"] = ["0", "1"]
    with pytest.raises(ValueError, match="count truth"):
        READ.verify_packet_witness(packet, truth, contract(), curves)


def test_every_affine_segment_is_compared_not_only_terminal_counts():
    def curve(rates):
        count, rows = Q(0), []
        for a, rate in enumerate(rates):
            rows.append({"start_s": str(a), "end_s": str(a+1), "initial_count_veh": str(count), "rate_veh_per_s": str(rate)})
            count += Q(rate)
        return READ.AffineCurve(rows, Q(len(rates)))
    one, two = curve([1, 0]), curve([0, 1])
    assert one.value(Q(2)) == two.value(Q(2))
    assert not READ.interval_equal([one], [two], Q(2))


def test_no_new_constructor_sampler_rule_or_solver_import_as_verifier():
    source = (ROOT/"scripts/analyze_t1_historical_closure_evaluation.py").read_text(encoding="utf-8")
    for forbidden in ("import run_t1_historical_closure", "from run_t1_historical_closure", "import historical_closure_rule",
                      "from cascade_pinn.observations.historical_closure_rule", "solve_serial_reference("):
        assert forbidden not in source

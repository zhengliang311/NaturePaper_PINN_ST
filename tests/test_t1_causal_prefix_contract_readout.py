"""Artificial affine/record arithmetic only; no traffic trajectory is solved."""
from copy import deepcopy
from fractions import Fraction as Q
import json
import math
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import analyze_t1_causal_prefix_contract as reader
from analyze_t1_two_signal_supply_loss_reference import AffineCurve


def designs():
    population = json.loads((ROOT / "configs/physics/t1_independent_supply_probability_development_design.json").read_text())
    base = json.loads((ROOT / population["base_design_path"]).read_text())
    specs = [{"supply_id": sid, "parameters": {"onset_s": onset, "a0": a0, "t1_s": t1, "a1": a1, "t2_s": t2}}
             for sid, onset, a0, t1, a1, t2 in reader.SUPPLIES]
    config = {"event_id": "TUNE_00", "input_path": "dataset-results/inference-inputs.json",
              "issue_times_s": reader.ISSUES.copy(), "observation_designs": reader.DESIGNS.copy(),
              "supplies": specs, "budget": {"maximum_independent_wall_seconds": 120, "maximum_peak_rss_mib": 512,
              "threads": 1, "maximum_new_continuous_solutions": 16, "maximum_new_ctm_solutions": 0}}
    return config, population, base


def curve(rows, horizon):
    return AffineCurve([{"start_s": str(a), "end_s": str(b), "initial_count_veh": str(c),
                         "rate_veh_per_s": str(r)} for a, b, c, r in rows], Q(horizon))


def empty_curves(horizon):
    return [curve([(0, horizon, 0, 0)], horizon) for _ in range(5)]


def test_exact_prefix_matches_all_union_switches_not_only_endpoints():
    full = [curve([(0, 2, 0, 1), (2, 4, 2, 0)], 4)] * 5
    prefix = [curve([(0, 1, 0, 1), (1, 2, 1, 1), (2, 3, 2, 0)], 3)] * 5
    assert reader.compare_curves(full, prefix, Q(3)) == 15
    # Same initial/final cumulative count but different intermediate passage.
    wrong = [curve([(0, 1, 0, 0), (1, 2, 0, 2), (2, 3, 2, 0)], 3)] * 5
    with pytest.raises(ValueError, match="exact causal cumulative"):
        reader.compare_curves(full, wrong, Q(3))


def test_independent_count_integral_and_density_spatial_mean_are_rational():
    _config, _population, base = designs()
    curves = empty_curves(100)
    curves[1] = curve([(0, 100, 0, Q(1, 10))], 100)
    curves[2] = curve([(0, 100, 0, Q(1, 10))], 100)
    panel = {"observations": [{"kind": "COUNT_INCREMENT", "node_index": 1,
              "interval_start_s": 2., "observed_at_s": 17.},
              {"kind": "SPATIAL_MEAN_DENSITY", "segment_index": 1, "left_m": 100.,
               "right_m": 125., "observed_at_s": 50.}]}
    assert reader.exact_means(curves, panel, base) == [Q(3, 2), Q(9, 1250)]


def test_causal_empty_past_and_footprint_limits_are_explicit():
    _config, _population, base = designs()
    panel = {"observations": [{"kind": "SPATIAL_MEAN_DENSITY", "segment_index": 1,
              "left_m": 100., "right_m": 125., "observed_at_s": 1.}]}
    assert reader.exact_means(empty_curves(1), panel, base) == [Q(0)]
    panel["observations"][0]["right_m"] = 251.
    with pytest.raises(ValueError, match="inside segment"):
        reader.exact_means(empty_curves(1), panel, base)


def test_clip_stages_is_exact_and_retains_recovery_switch_at_horizon():
    config, _population, _base = designs()
    p = config["supplies"][1]["parameters"]
    assert reader.capacity_stages(p, Q(1440)) == [
        {"start_s": "0", "end_s": "1200", "capacity_fraction": "1"},
        {"start_s": "1200", "end_s": "1440", "capacity_fraction": "1/4"}]
    assert reader.capacity_stages(p, Q(1450))[-1] == {
        "start_s": "1440", "end_s": "1450", "capacity_fraction": "1/2"}
    with pytest.raises(ValueError, match="legal original supply"):
        reader.capacity_stages({**p, "a1": "1/8"}, Q(1450))


def test_original_likelihood_retains_hard_zero_and_density_normalizer():
    _config, population, base = designs()
    panel = {"observations": [{"kind": "COUNT_INCREMENT", "value": 1}]}
    assert reader.likelihood_fields(panel, [Q(0)], population, base) == (None, True)
    assert reader.likelihood_fields(panel, [Q(2)], population, base) == (math.log(2) - 2, False)
    panel = {"observations": [{"kind": "SPATIAL_MEAN_DENSITY", "value": 0.}]}
    actual, zero = reader.likelihood_fields(panel, [Q(0)], population, base)
    expected = -math.log(.005) - .5 * math.log(2 * math.pi) + math.log(2)
    assert actual == pytest.approx(expected, abs=1e-14) and not zero


@pytest.fixture
def artificial(monkeypatch):
    config, population, base = designs()
    stream = [{**row, "value": 0 if row["kind"] == "COUNT_INCREMENT" else .02}
              for row in reader.probability.schedule(population)]
    inference = {"panels": [{"event_id": "TUNE_00", "role": "tune", "issue_time_s": issue,
        "design_id": design, "observation_panel": reader.probability.panel(stream, population, issue, design, base)}
        for issue in reader.ISSUES for design in reader.DESIGNS]}
    visible = reader.select_inputs(inference, config, population, base)
    horizons = reader.prefix_horizons(visible)
    full = {"all_requested_checks_passed": True, "new_exact_solution_count": 16,
            "new_ctm_solution_count": 0, "error": None, "supplies": []}
    forwards = []
    # The stub wires records/fields only, never certifies an actual traffic solution.
    monkeypatch.setattr(reader, "verify_reference_arm", lambda record, altered, arm, check: {
        "curves": empty_curves(Q(altered["horizon_seconds"])), "summary": {"all_exact_interval_checks_passed": True}})
    for spec in config["supplies"]:
        descriptor = {**deepcopy(spec), "prefixes": []}
        for issue in [None, *reader.ISSUES]:
            horizon = Q(5400) if issue is None else horizons[issue]
            forward_id = f"F{len(forwards):05d}"
            stages = reader.capacity_stages(spec["parameters"], horizon)
            record = {"status": "SERIAL_BOUNDARIES_CLOSED", "error": None,
                      "analytic_event_count": 1, "elapsed_seconds": 0.}
            forwards.append({"forward_id": forward_id, "supply_id": spec["supply_id"], "parameters": deepcopy(spec["parameters"]),
                "kind": "FULL_HORIZON" if issue is None else "CAUSAL_PREFIX", "issue_time_s": issue,
                "horizon_s": str(horizon), "capacity_stages": stages, "record": record})
            description = {"forward_id": forward_id, "horizon_s": str(horizon),
                           **{k: record[k] for k in ("status", "error", "analytic_event_count", "elapsed_seconds")}}
            if issue is None:
                descriptor["full"] = description
            else:
                description.update(issue_time_s=issue, panels=[])
                for design in reader.DESIGNS:
                    panel = visible[(issue, design)]
                    means = [Q(0)] * len(panel["observations"])
                    value, zero = reader.likelihood_fields(panel, means, population, base)
                    description["panels"].append({"issue_time_s": issue, "design_id": design, "observation_panel": deepcopy(panel),
                        "full_means_exact": list(map(str, means)), "prefix_means_exact": list(map(str, means)),
                        "full_log_likelihood": value, "prefix_log_likelihood": value,
                        "full_zero_likelihood": zero, "prefix_zero_likelihood": zero,
                        "exact_means_equal": True, "original_likelihood_equal": True})
                descriptor["prefixes"].append(description)
        full["supplies"].append(descriptor)
    return full, config, population, base, inference, forwards


def test_16_artificial_records_and_24_panel_comparisons_are_complete(artificial):
    result = reader.analyse(*artificial)
    assert result["physical_readout_count"] == 16 and len(result["panels"]) == 24
    assert result["all_requested_checks_passed"]
    assert result["scientific_status"] == "CAUSAL_PREFIX_INDEPENDENT_COMPLETE"
    assert result["old_physical_readouts_repeated"] is False and result["scores_computed"] is False


@pytest.mark.parametrize("mutation,match", [
    (lambda f, i, rows: f["supplies"][0]["prefixes"][0]["panels"][0]["prefix_means_exact"].__setitem__(0, "1"), "retained exact means"),
    (lambda f, i, rows: f["supplies"][0]["prefixes"][0]["panels"][0].update(full_log_likelihood=999.), "working likelihood"),
    (lambda f, i, rows: f["supplies"][0]["prefixes"][0]["panels"][0].update(full_zero_likelihood=True), "hard zero"),
    (lambda f, i, rows: rows[1].update(horizon_s="1270"), "descriptor binds"),
    (lambda f, i, rows: rows[1]["capacity_stages"][0].update(capacity_fraction="0"), "clipped capacity"),
    (lambda f, i, rows: rows[1]["record"].update(status="PARTIAL", error={"type": "TIMEOUT"}), "completed bounded"),
    (lambda f, i, rows: i["panels"][0].update(evaluation_truth={}), "truth-free"),
    (lambda f, i, rows: i["panels"][0]["observation_panel"]["observations"][0].update(available_at_s=9999.), "visible detector"),
    (lambda f, i, rows: i["panels"][0]["observation_panel"]["phase_history"][0].update(movement_permitted=False), "executed phase"),
    (lambda f, i, rows: rows.append(deepcopy(rows[-1])), "undeclared forward"),
])
def test_reachable_saved_claim_input_and_record_errors_are_not_passes(artificial, mutation, match):
    full, config, population, base, inference, rows = artificial
    mutation(full, inference, rows)
    with pytest.raises(ValueError, match=match):
        reader.analyse(full, config, population, base, inference, rows)


def test_failure_retains_finished_readout_counts_without_complete(artificial):
    full, config, population, base, inference, rows = artificial
    rows[2]["record"].update(status="PARTIAL", error={"type": "TIMEOUT"})
    progress = {}
    with pytest.raises(ValueError, match="completed bounded"):
        reader.analyse(full, config, population, base, inference, rows, progress=progress)
    assert progress["physical_readout_count"] == 2 and len(progress["panels"]) == 2
    assert not progress.get("all_requested_checks_passed", False)


def test_single_hand_interval_detects_wrong_signal_permission_without_resolve():
    _config, _population, base = designs()
    base["horizon_seconds"] = "1"
    p = {"onset_s": "1200", "a0": "0", "t1_s": "1890", "a1": "1/4", "t2_s": "2410"}
    stages = reader.capacity_stages(p, Q(1))
    base["arms"][1]["capacity_stages"] = stages
    _v, _w, jam, capacity, demand, lengths = reader.physics(base)
    rates = [demand, Q(0), Q(0), Q(0), Q(0)]
    record = {"status": "SERIAL_BOUNDARIES_CLOSED", "completed_until_s": "1",
        "boundaries": [[{"start_s": "0", "end_s": "1", "initial_count_veh": "0", "rate_veh_per_s": str(rate)}]
                       for rate in rates], "intervals": [{"start_s": "0", "end_s": "1",
        "node_capacity": list(map(str, [demand, capacity, Q(0), capacity, capacity])),
        "sending": list(map(str, rates)), "receiving": [str(capacity)] * 5,
        "nominal_permitted_sending": list(map(str, rates)), "actual_flow": list(map(str, rates)),
        "queue_gap": ["0"] * 4, "storage_margin": [str(jam * length) for length in lengths],
        "queue_gap_derivative": ["0"] * 4, "storage_margin_derivative": [str(-demand), "0", "0", "0"],
        "green_receiving_limited": [False] * 5}]}
    assert reader.verify_reference_arm(record, base, "EVENT_INTERNAL_CLOSURE")["summary"]["all_exact_interval_checks_passed"]
    record["intervals"][0]["node_capacity"][2] = str(capacity)
    with pytest.raises(ValueError, match="node_capacity"):
        reader.verify_reference_arm(record, base, "EVENT_INTERNAL_CLOSURE")


def test_local_entry_cannot_open_server_evidence(monkeypatch):
    monkeypatch.setattr(reader.platform, "system", lambda: "Windows")
    with pytest.raises(RuntimeError, match="admitted server allocation"):
        reader.run(type("Args", (), {"allocation_id": "ARTIFICIAL"})())

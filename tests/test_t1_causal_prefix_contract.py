"""Artificial rational pieces and input contracts only; no traffic evolution."""
import copy
from fractions import Fraction as Q
import importlib.util
from io import StringIO
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from cascade_pinn.observations import causal_supply_prefix as C
from cascade_pinn.physics.continuous_signal_link import TriangularLink
from cascade_pinn.physics.serial_signal_reference import (
    RateProfile, RateSegment, SerialDesign, constant_profile,
)

SPEC = importlib.util.spec_from_file_location("prefix_constructor", ROOT / "scripts/read_t1_causal_prefix_contract.py")
M = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(M)


def panel(issue=10, density=True):
    rows = [{"channel_id": "C", "kind": "COUNT_INCREMENT", "node_index": 0,
        "observed_at_s": 8, "available_at_s": 9, "revised_at_s": None,
        "interval_start_s": 4, "value": 2}]
    if density:
        rows.append({"channel_id": "D", "kind": "SPATIAL_MEAN_DENSITY", "segment_index": 0,
            "observed_at_s": 9, "available_at_s": 10, "revised_at_s": None,
            "left_m": 2, "right_m": 4, "value": .05})
    return {"issue_time_s": issue, "design_id": "DENSITY" if density else "COUNTS",
        "report": {"available_at_s": 1, "observed_at_s": 0}, "observations": rows,
        "phase_history": [{"end_s": 8, "observed_at_s": 8, "available_at_s": 9}],
        "known_fixed_timing_plan": {"assumption": "ARTIFICIAL_KNOWN_PLAN"}}


def artificial_record(horizon):
    curve = [{"start_s": "0", "end_s": str(horizon), "initial_count_veh": "0", "rate_veh_per_s": "1/20"}]
    return {"completed_until_s": str(horizon), "boundaries": [curve, curve]}


def base():
    return {"computational_links": [{"length_m": "10"}], "fundamental_diagram": {
        "free_flow_speed_m_per_s": "2", "backward_wave_speed_m_per_s": "1",
        "jam_density_veh_per_m": "3/20"}}


def test_prefix_end_uses_density_time_and_original_count_end():
    assert C.panel_prefix_horizon(panel()) == 9
    assert C.panel_prefix_horizon(panel(density=False)) == 8
    panels = {("10", "COUNTS"): panel(density=False), ("10", "DENSITY"): panel()}
    assert C.issue_prefix_horizons(panels) == {"10": Q(9)}


@pytest.mark.parametrize("failure", ["available", "observed", "revised", "phase", "report", "label"])
def test_reachable_information_leaks_are_rejected(failure):
    p = panel()
    if failure in ("available", "observed", "revised"):
        p["observations"][0][failure + "_at_s"] = 11
    elif failure == "phase":
        p["phase_history"][0]["end_s"] = 11
    elif failure == "report":
        p["report"]["available_at_s"] = 11
    else:
        p["observations"][0]["evaluation_truth"] = .9
    with pytest.raises(ValueError):
        C.panel_prefix_horizon(p)


def test_exact_density_and_increment_are_original_rational_arithmetic():
    assert C.exact_observation_means(artificial_record(9), panel(), base()) == [Q(1, 5), Q(1, 40)]


def test_full_and_prefix_original_likelihood_agree_for_artificial_pieces():
    comparison = M.compare_panel(artificial_record(20), artificial_record(9), panel(), base(),
                                sigma=.005, jam_density=.15)
    assert comparison["full_means_exact"] == ["1/5", "1/40"]
    assert comparison["exact_means_equal"] and comparison["original_likelihood_equal"]
    assert comparison["observation_panel"] is not None


def test_hard_zero_likelihood_is_retained_not_epsilon_repaired():
    p = panel(density=False)
    record = artificial_record(8)
    record["boundaries"][0][0]["rate_veh_per_s"] = "0"
    means, likelihood = C.prefix_likelihood(record, p, base(), sigma=.005, jam_density=.15)
    assert means == [0] and likelihood == -float("inf")
    assert M.likelihood_record(likelihood) == (None, True)


def test_short_prefix_and_reversed_density_zone_are_rejected():
    with pytest.raises(ValueError, match="cover"):
        C.exact_observation_means(artificial_record(8), panel(), base())
    p = panel()
    p["observations"][1]["right_m"] = 1
    with pytest.raises(ValueError, match="positive length"):
        C.exact_observation_means(artificial_record(9), p, base())


def test_profile_truncation_preserves_permission_and_point_supply():
    horizon = Q(20)
    links = tuple(TriangularLink(Q(10), Q(2), Q(1), Q(3, 20)) for _ in range(4))
    permission = RateProfile((RateSegment(Q(0), Q(5), Q(0)), RateSegment(Q(5), horizon, Q(1, 10))))
    reference = SerialDesign(links, (constant_profile(horizon, Q(1, 20)), permission,
        permission, constant_profile(horizon, Q(1, 10)), constant_profile(horizon, Q(1, 10))), horizon)
    p = {"onset_s": "6", "a0": "0", "t1_s": "12", "a1": "1/4", "t2_s": "16"}
    prefix, stages = C.build_supply_design(reference, p, Q(9))
    assert prefix.links is reference.links and prefix.horizon == 9
    assert prefix.node_caps[1].segments == (RateSegment(Q(0), Q(5), Q(0)), RateSegment(Q(5), Q(9), Q(1, 10)))
    assert stages == [{"start_s": "0", "end_s": "6", "capacity_fraction": "1"},
                      {"start_s": "6", "end_s": "9", "capacity_fraction": "0"}]
    assert reference.horizon == 20 and reference.node_caps[1].end == 20


def test_input_selection_rejects_evaluation_rows_without_modifying_clocks():
    config = {"event_id": "TUNE_00", "issue_times_s": ["10"], "observation_designs": ["DENSITY"]}
    row = {"event_id": "TUNE_00", "role": "tune", "issue_time_s": "10", "design_id": "DENSITY",
           "observation_panel": panel()}
    original = copy.deepcopy(row)
    result = C.select_inputs({"panels": [row]}, config)
    assert result[("10", "DENSITY")] is row["observation_panel"] and row == original
    row["evaluation_truth"] = {}
    with pytest.raises(ValueError, match="non-input"):
        C.select_inputs({"panels": [row]}, config)


def test_server_guard_precedes_data_access():
    with pytest.raises(RuntimeError, match="server allocation"):
        M.run(SimpleNamespace(server_execution_ack="NO_SERVER_ACK", allocation_id="ARTIFICIAL"))


@pytest.mark.parametrize("fail_index", [None, 2])
def test_parent_output_stream_keeps_exact_new_order_and_partial_record(monkeypatch, fail_index):
    """Replace the solver with manual records; no physical evolution is called."""
    budget = {"maximum_new_full_horizon_solutions": 4, "maximum_new_prefix_solutions": 12,
        "maximum_new_continuous_solutions": 16, "maximum_new_ctm_solutions": 0,
        "maximum_constructor_wall_seconds": 120, "maximum_independent_wall_seconds": 120,
        "maximum_wall_seconds_per_forward": 15, "maximum_segments_and_root_events_per_forward": 20000,
        "maximum_peak_rss_mib": 512, "threads": 1}
    config = {"scope": "ARTIFICIAL_INTERFACE", "event_id": "TUNE_00", "issue_times_s": ["1270", "1470", "2170"],
        "observation_designs": ["BOUNDARY_COUNTS", "BOUNDARY_COUNTS_AND_TWO_DENSITY_ZONES"],
        "population_design_path": "ARTIFICIAL_POPULATION", "dataset_run_id": "ARTIFICIAL_INPUT",
        "input_path": "dataset-results/inference-inputs.json", "budget": budget,
        "supplies": [{"supply_id": f"S{i}", "parameters": {"onset_s": "1200", "a0": "0",
            "t1_s": "1800", "a1": "1/4", "t2_s": "2300"}} for i in range(4)]}
    inputs = {"panels": []}
    for issue in config["issue_times_s"]:
        for scheme in config["observation_designs"]:
            p = panel(int(issue), density=scheme != "BOUNDARY_COUNTS")
            p["design_id"] = scheme
            inputs["panels"].append({"event_id": "TUNE_00", "role": "tune", "issue_time_s": issue,
                "design_id": scheme, "observation_panel": p})
    population = {"base_design_path": "ARTIFICIAL_BASE", "observation_model": {"density_sigma_veh_per_m": "1/200"}}
    def read_artificial(path, *args, **kwargs):
        if str(path) == "ARTIFICIAL_CONFIG":
            return json.dumps(config)
        if str(path).endswith("ARTIFICIAL_POPULATION"):
            return json.dumps(population)
        if str(path).endswith("inference-inputs.json"):
            return json.dumps(inputs)
        raise AssertionError("undeclared artificial input read")
    monkeypatch.setattr(Path, "read_text", read_artificial)
    files, saved = {}, {}
    class ManualStream(StringIO):
        def close(self):
            pass
    def open_artificial(path, *args, **kwargs):
        files[path.name] = ManualStream()
        return files[path.name]
    monkeypatch.setattr(Path, "open", open_artificial)
    monkeypatch.setattr(Path, "mkdir", lambda *args, **kwargs: None)
    monkeypatch.setattr(M, "write_new", lambda path, value: saved.__setitem__(path.name, value))
    monkeypatch.setattr(M.platform, "system", lambda: "Linux")
    monkeypatch.setenv("T1_REFERENCE_ALLOCATION_ID", "ARTIFICIAL_ALLOCATION")
    monkeypatch.setitem(sys.modules, "resource", SimpleNamespace(RUSAGE_SELF=0,
        getrusage=lambda _: SimpleNamespace(ru_maxrss=0)))
    import signal
    for name in ("SIGALRM", "ITIMER_REAL"):
        monkeypatch.setattr(signal, name, 0, raising=False)
    monkeypatch.setattr(signal, "signal", lambda *args: None)
    monkeypatch.setattr(signal, "setitimer", lambda *args: None, raising=False)
    monkeypatch.setattr(M, "environment", lambda allocation: {"analysis_allocation_id": allocation})
    monkeypatch.setattr(M, "load_design", lambda _: (base(), None, {"NO_EVENT": SimpleNamespace(horizon=Q(5400))}))
    monkeypatch.setattr(M, "build_supply_design", lambda reference, parameters, horizon: (
        SimpleNamespace(horizon=horizon), [{"ARTIFICIAL": str(horizon)}]))
    calls = []
    def manual_record(design, _budget):
        index = len(calls)
        calls.append(index)
        return {**artificial_record(design.horizon), "status": "UNRESOLVED" if index == fail_index else "SERIAL_BOUNDARIES_CLOSED",
            "error": "ARTIFICIAL_BUDGET" if index == fail_index else None,
            "elapsed_seconds": 0., "analytic_event_count": 1}
    monkeypatch.setattr(M, "solve_serial_reference", manual_record)
    monkeypatch.setattr(M, "serial_boundary_record", lambda manual: manual)
    args = SimpleNamespace(config=Path("ARTIFICIAL_CONFIG"), dataset_dir=Path("ARTIFICIAL_DATASET"),
        output_dir=Path("ARTIFICIAL_OUTPUT"), source_commit="ARTIFICIAL_COMMIT",
        allocation_id="ARTIFICIAL_ALLOCATION", server_execution_ack=M.ACK)
    assert M.run(args) == (0 if fail_index is None else 2)
    records = [json.loads(row) for row in files["forward-records.jsonl"].getvalue().splitlines()]
    summary = saved["prefix-summary.json"]
    expected_count = 16 if fail_index is None else fail_index + 1
    assert len(records) == len(calls) == summary["new_exact_solution_count"] == expected_count
    assert [r["forward_id"] for r in records] == [f"F{i:05d}" for i in range(expected_count)]
    if fail_index is None:
        assert summary["all_requested_checks_passed"] and summary["new_prefix_solution_count"] == 12
    else:
        assert summary["scientific_status"] == "PARTIAL" and records[-1]["record"]["error"] == "ARTIFICIAL_BUDGET"

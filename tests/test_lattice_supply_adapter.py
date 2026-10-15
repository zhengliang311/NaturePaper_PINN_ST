"""Artificial panel/cache checks only; no traffic evolution or server evidence."""
from copy import deepcopy
from fractions import Fraction as Q
from io import StringIO
import json
import math
from pathlib import Path
import sys
from types import SimpleNamespace

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_t1_lattice_supply_smc as entry


def config():
    return json.loads((ROOT / "configs/physics/t1_lattice_supply_smc_development_design.json").read_text())


def stream_fixture():
    handles = {k: StringIO() for k in ("forward", "likelihood", "transition")}
    return entry.EvidenceStreams(handles), handles


def domain_fixture():
    base = json.loads((ROOT / "configs/physics/t1_two_signal_internal_supply_loss_development_design.json").read_text())
    row = {"kind": "COUNT_INCREMENT", "channel_id": "COUNT_SINK", "node_index": 4,
           "interval_start_s": "1530", "observed_at_s": "1545", "available_at_s": "1550",
           "revised_at_s": None, "value": 1}
    return {"observations": [row]}, base, {"population": {"onset_s": "1200"}}


def test_fixed_twelve_panel_order_and_budget():
    entry.check_design(config())
    assert [entry.panel_spec(i) for i in range(12)] == [(ii, di, n) for ii in range(3) for di in range(2) for n in (32, 64)]
    assert sum(114 * entry.panel_spec(i)[2] for i in range(12)) == 65664
    assert sum(116 * entry.panel_spec(i)[2] for i in range(12)) == 66816


@pytest.mark.parametrize("value", [-1, 12, True])
def test_panel_index_cannot_create_extra_experiments(value):
    with pytest.raises(ValueError):
        entry.panel_spec(value)


def test_new_budget_not_silently_expanded():
    altered = config()
    altered["budget"]["constructor_wall_seconds_by_particle_count"]["64"] += 1
    with pytest.raises(ValueError):
        entry.check_design(altered)


def test_necessary_domain_uses_only_late_visible_count():
    panel, base, population = domain_fixture()
    assert entry.necessary_domain_observation("2170", panel, base, population) == panel["observations"][0]
    assert entry.necessary_domain_observation("1470", panel, base, population) is None
    assert entry.necessary_domain_observation("1270", panel, base, population) is None


@pytest.mark.parametrize("field,value", [("value", 0), ("channel_id", "COUNT_J2"), ("node_index", 3),
    ("observed_at_s", "1546"), ("available_at_s", "2171"), ("revised_at_s", "2171")])
def test_domain_evidence_mismatch_or_future_delivery_stops_conditioning(field, value):
    panel, base, population = domain_fixture()
    panel["observations"][0][field] = value
    with pytest.raises(ValueError):
        entry.necessary_domain_observation("2170", panel, base, population)


@pytest.mark.parametrize("change", ["length", "sink", "initial", "downstream_signal", "onset"])
def test_necessary_domain_requires_its_original_physical_premises(change):
    panel, base, population = domain_fixture()
    if change == "length":
        base["computational_links"][-1]["length_m"] = "250"
    elif change == "sink":
        base["sink"]["supply_capacity_fraction"] = "1/2"
    elif change == "initial":
        base["initial_state"] = "NONEMPTY"
    elif change == "downstream_signal":
        base["nodes"].append({"upstream_link": "C_DOWN"})
    else:
        population["population"]["onset_s"] = "1300"
    with pytest.raises(ValueError):
        entry.necessary_domain_observation("2170", panel, base, population)


def make_cache(n=32):
    streams, handles = stream_fixture()
    observation = {"kind": "COUNT_INCREMENT", "channel_id": "ARTIFICIAL", "node_index": 0,
        "interval_start_s": "1200", "observed_at_s": "1215", "available_at_s": "1220", "value": 1}
    panel = {"issue_time_s": "1270", "design_id": entry.DESIGNS[0], "report": {"available_at_s": "1210"},
             "observations": [observation], "phase_history": [], "known_fixed_timing_plan": {}}
    population = {"population": {"onset_s": "1200"}, "observation_model": {"density_sigma_veh_per_m": "1/200"},
                  "issue_times_s": ["1270"]}
    cache = entry.ForwardCache(SimpleNamespace(horizon=Q(5400)), {"fundamental_diagram": {"jam_density_veh_per_m": "3/20"}},
                              population, {("1270", entry.DESIGNS[0]): panel}, streams, lambda: None, lambda: 0, n)
    return cache, streams, handles


def test_callback_retains_hard_zero_and_original_latent_without_a_forward(monkeypatch):
    cache, _, handles = make_cache()
    monkeypatch.setattr(cache, "prefix", lambda *a: {"forward_id": "ARTIFICIAL_P", "means": {entry.DESIGNS[0]: [0.]}})
    value = cache.callback("P000", "ZERO", "1270", entry.DESIGNS[0])(np.array([.1, .2, .3]))
    row = json.loads(handles["likelihood"].getvalue())
    assert value == -math.inf and row["zero_likelihood"] and row["error"] is None
    assert row["latent"] == [.1, .2, .3] and row["call_index"] == row["global_callback_index"] == 0
    assert Q(row["parameters"]["t1_s"]) == 1380 + 1020 * Q.from_float(.1)
    assert cache.callback_count == 1 and cache.prefix_count == 0


def test_panel_callback_and_forecast_budget_stop_without_work(monkeypatch):
    cache, _, _ = make_cache()
    cache.callback_count, cache.forecast_requests = 114 * 32, 2 * 32
    monkeypatch.setattr(cache, "prefix", lambda *a: pytest.fail("exhausted callback reached forward"))
    monkeypatch.setattr(cache, "forward", lambda *a: pytest.fail("exhausted forecast reached forward"))
    with pytest.raises(entry.UnresolvedSerialReference):
        cache.callback("P000", "ZERO", "1270", entry.DESIGNS[0])(np.array([.1, .2, .3]))
    with pytest.raises(entry.UnresolvedSerialReference):
        cache.forecast({}, "1270", "P000")


def test_panel_local_cache_streams_one_artificial_record(monkeypatch):
    cache, _, handles = make_cache()
    solves = []
    record = {"status": "SERIAL_BOUNDARIES_CLOSED", "error": None, "elapsed_seconds": .01,
              "boundaries": ["ARTIFICIAL_NO_TRAFFIC_EVOLUTION"]}
    monkeypatch.setattr(entry, "build_supply_design", lambda *a: (object(), []))
    monkeypatch.setattr(entry, "solve_serial_reference", lambda *a: solves.append(1) or object())
    monkeypatch.setattr(entry, "serial_boundary_record", lambda *a: deepcopy(record))
    monkeypatch.setattr(entry, "exact_observation_means", lambda *a: [Q(2)])
    parameters = entry.supply_from_branch_latents("ZERO", [.1, .2, .3])
    first = cache.prefix(parameters, "1270", "P000")
    assert cache.prefix(parameters, "1270", "P000") is first and len(solves) == 1
    assert "record" not in first and cache.prefix_count == 1
    assert json.loads(handles["forward"].getvalue())["record"]["boundaries"] == record["boundaries"]


@pytest.mark.parametrize("index", [0, 8])
def test_complete_artificial_panel_has_paired_branches_and_full_forecasts(index):
    streams, _ = stream_fixture()
    target = {"state": [.1, .2, .3], "severity": [.4], "recovery": [.5, .6, .7]}
    cache = SimpleNamespace(population={"population": {"onset_s": "1200"}}, prefix_cost=0., full_cost=0.,
                            callback=lambda *a: lambda z: -1., forecast=lambda *a: ("ARTIFICIAL_F", target))
    issue = int(entry.ISSUES[entry.panel_spec(index)[0]])
    row = entry.construct_panel(cache, streams, config(), index, entry.initial_branch_lattice(issue))
    assert row["status"] == "COMPLETE" and row["error"] is None
    assert list(row["branches"]) == ["ZERO", "POSITIVE"] and len(row["forecasts"]) == 64
    assert row["panel_id"] == f"P{index:03d}" and row["stream_ranges"]["transition"][0] == 0
    for branch in entry.BRANCHES:
        result = row["branches"][branch]
        assert result["evaluation_count"] <= 32 * (1 + 16 * entry.DIMENSIONS[branch])
    assert row["posterior"]["branch_mass"]["ZERO"] < .25 if index == 8 else pytest.approx(row["posterior"]["branch_mass"]["ZERO"]) == .25


def test_actual_traffic_entry_refuses_local_execution(monkeypatch):
    monkeypatch.setattr(entry.platform, "system", lambda: "Windows")
    with pytest.raises(RuntimeError, match="server allocation"):
        entry.run(SimpleNamespace(server_execution_ack=entry.ACK, allocation_id="artificial"))

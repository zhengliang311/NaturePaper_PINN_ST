"""Retained scalar likelihoods and hand-set evidence only; no traffic solve."""
from argparse import Namespace
from copy import deepcopy
from fractions import Fraction as Q
import io
import json
import math
from pathlib import Path
import sys

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))
import analyze_t1_stratified_supply_smc as independent
import run_t1_stratified_supply_smc as entry
from cascade_pinn.physics.stratified_supply_smc import run_branch_smc


def artificial(likelihood=lambda z: -2., branch="ZERO", limit=136, initial=None):
    dimension = independent.DIMENSIONS[branch]
    initial = np.random.default_rng(17).random((8, dimension)) if initial is None else initial
    calls, trace = [], []
    def callback(latent):
        row = {"latent": latent.tolist(), "error": None, "zero_likelihood": False, "log_likelihood": None}
        try:
            value = likelihood(latent)
            if math.isnan(value) or value == math.inf:
                raise ValueError("likelihood must be finite or negative infinity")
            row.update(log_likelihood=value if math.isfinite(value) else None, zero_likelihood=value == -math.inf)
            return value
        except Exception as exc:
            row["error"] = {"type": type(exc).__name__, "message": str(exc)}
            raise
        finally:
            calls.append(row)
    result = run_branch_smc(callback, branch_id=branch, n_particles=len(initial), evaluation_limit=limit,
        initial_latents=initial, rng=np.random.default_rng(29), trace_callback=trace.append)
    return result, trace, calls, initial


def read_fixture(fixture, branch="ZERO", limit=136):
    result, trace, calls, initial = fixture
    read = independent.replay(trace, calls, branch, len(initial), initial, np.random.default_rng(29), limit)
    assert read["finished"]
    independent.equal("actual retained scalar branch", read["sampler"], result)
    return read["sampler"]


@pytest.mark.parametrize("branch", ["ZERO", "POSITIVE"])
def test_independent_coordinates_and_constant_trace(branch):
    z = [.25, 0., .5, 1.] if branch == "POSITIVE" else [0., .5, 1.]
    assert independent.parameters(branch, z)["a0"] == ("1/4" if branch == "POSITIVE" else "0")
    result = read_fixture(artificial(branch=branch), branch)
    assert result["log_evidence"] == pytest.approx(-2)
    assert result["evaluation_count"] == 16 and result["beta"] == 1


def test_initial_zero_support_fraction_and_real_ancestry_are_preserved():
    initial = np.array([[.1, .2, .3], [.8, .2, .3], [.9, .2, .3], [.7, .2, .3]])
    result = read_fixture(artificial(lambda z: 0. if z[0] < .5 else -math.inf, initial=initial))
    assert result["log_evidence"] == pytest.approx(math.log(.25))
    assert result["support_conditioning"]["post_resample_ess"] == pytest.approx(4)
    assert result["unique_ancestors"] == 1


def test_no_sample_support_is_not_zero_physical_evidence():
    zero = read_fixture(artificial(lambda z: -math.inf))
    positive = read_fixture(artificial(branch="POSITIVE"), "POSITIVE")
    assert zero["status"] == "NO_SUPPORT" and zero["log_evidence"] is None
    mixture = independent.combine({"ZERO": zero, "POSITIVE": positive})
    assert mixture["branch_mass"] is None and mixture["weights"] is None


def test_known_branch_evidence_not_particle_fraction_sets_mixture_mass():
    zero = read_fixture(artificial(lambda z: -1))
    positive = read_fixture(artificial(lambda z: -3, branch="POSITIVE"), "POSITIVE")
    mixture = independent.combine({"ZERO": zero, "POSITIVE": positive})
    expected = .25 * math.exp(-1) / (.25 * math.exp(-1) + .75 * math.exp(-3))
    assert mixture["branch_mass"]["ZERO"] == pytest.approx(expected)
    assert math.fsum(mixture["weights"][:8]) == pytest.approx(expected)


@pytest.mark.parametrize("limit", [0, 3, 8, 10])
def test_budget_termination_preserves_unclosed_initial_or_move(limit):
    result = read_fixture(artificial(limit=limit), limit=limit)
    assert result["status"] == "BUDGET_STOPPED" and not result["evidence_estimable"]
    if limit >= 8:
        assert result["beta"] == 1


@pytest.mark.parametrize("failed_call", [2, 10])
def test_scalar_callback_failure_preserves_actual_partial(failed_call):
    count = 0
    def likelihood(z):
        nonlocal count
        count += 1
        if count == failed_call:
            raise RuntimeError("artificial callback failure")
        return -2.
    result = read_fixture(artificial(likelihood))
    assert result["status"] == "UNRESOLVED_LIKELIHOOD" and result["evaluation_count"] == failed_call


@pytest.mark.parametrize("event,key,value", [("start", "prior_branch_mass", .5),
    ("bridge", "log_evidence_increment", 0.), ("bridge", "beta_after", .7),
    ("resample", "ancestors_after", [0] * 8), ("move", "proposal_latent", [.4] * 3),
    ("move", "accepted", False), ("finish", "status", "PARTIAL")])
def test_actual_transition_corruption_is_not_reported_as_complete(event, key, value):
    fixture = artificial()
    next(r for r in fixture[1] if r["event"] == event)[key] = value
    with pytest.raises(ValueError):
        read_fixture(fixture)


def test_beta_one_without_completed_move_cannot_claim_complete():
    fixture = artificial(limit=8)
    fixture[1][-1]["status"] = "COMPLETE"
    with pytest.raises(ValueError, match="closed move"):
        read_fixture(fixture, limit=8)


def test_numerically_inadequate_comparison_is_not_a_trace_failure():
    config = {"issue_times_s": ["1270"], "observation_designs": ["BOUNDARY_COUNTS"]}
    rows = [{"issue_time_s": "1270", "design_id": "BOUNDARY_COUNTS", "n_particles": n,
             "posterior": {"status": "COMPLETE", "branch_mass": {"ZERO": .25, "POSITIVE": .75},
                "weights": [1.], "targets": [{"state": [value] * 3, "severity": [value], "recovery": [value] * 3}]}}
            for n, value in [(32, .1), (64, .3)]]
    compared = independent.compare_marginals(rows, config)
    assert compared[0]["status"] == "EVALUABLE" and len(compared[0]["targets"]) == 7
    assert compared[0]["agreement"] is False


def test_causal_prefix_key_allows_only_equal_visible_stages():
    first = independent.parameters("ZERO", [.2, .4, .6])
    second = independent.parameters("ZERO", [.8, .9, .1])
    assert independent.physical_key("PREFIX", first, "1260") == independent.physical_key("PREFIX", second, "1260")
    assert independent.physical_key("FULL", first, "5400") != independent.physical_key("FULL", second, "5400")
    assert independent.physical_key("PREFIX", first, "2160") != independent.physical_key("PREFIX", second, "2160")


def test_original_count_likelihood_uses_visible_input_and_causal_cache():
    z = [.2, .4, .6]
    p = independent.parameters("ZERO", z)
    key, panel = ("1270", "BOUNDARY_COUNTS"), {"observations": [{"kind": "COUNT_INCREMENT", "value": 2}]}
    cache = {"P000000": {"kind": "PREFIX", "error": None,
                         "key": independent.physical_key("PREFIX", p, "1260"), "means": {key: [3.]}}}
    row = {"branch_id": "ZERO", "call_index": 0, "latent": z, "parameters": p, "forward_id": "P000000",
           "means": [3.], "log_likelihood": 2 * math.log(3) - 3 - math.lgamma(3), "zero_likelihood": False, "error": None}
    independent.verify_calls([row], cache, "ZERO", key, panel, Q(1260), .01, .15, {"verified_callback_count": 0})
    row["means"] = [2.]
    with pytest.raises(ValueError, match="projected"):
        independent.verify_calls([row], cache, "ZERO", key, panel, Q(1260), .01, .15, {"verified_callback_count": 0})


def progress():
    result = {k: 0 for k in ("new_forward_record_count", "new_prefix_record_count", "new_full_record_count",
        "unresolved_physical_readout_count", "completed_physical_readout_count", "checked_physical_interval_count",
        "verified_callback_count", "verified_transition_count", "verified_panel_count")}
    return {**result, "panels": [], "verified_partial": False}


def test_physical_stream_is_consumed_one_row_at_a_time():
    consumed = []
    def rows():
        for index in range(3):
            consumed.append(index)
            yield {"panel_id": "P000", "index": index}
    stream = independent.range_stream(iter(rows()), [0, 3], 0, "P000")
    assert next(stream)["index"] == 0 and consumed == [0]
    assert [r["index"] for r in stream] == [1, 2]


def test_partial_forward_budget_is_retained_not_physical_closure():
    p = independent.parameters("ZERO", [.2, .4, .6])
    stages = independent.stages(p, "1260")
    entry = {"forward_id": "P000000", "kind": "PREFIX", "supply_parameters": p, "horizon_s": "1260",
             "capacity_stages": stages, "cache_key": ["1260", [[r[k] for k in ("start_s", "end_s", "capacity_fraction")] for r in stages]],
             "record": {"status": "PARTIAL", "error": "15 s budget", "analytic_event_count": 20001, "elapsed_seconds": 15.01}}
    output, cache = progress(), {}
    independent.verify_forwards([entry], cache, set(), {}, {"1270": Q(1260)}, {}, {"horizon_seconds": "5400"}, output)
    assert output["unresolved_physical_readout_count"] == 1 and cache["P000000"]["error"] == "15 s budget"


def test_declared_config_and_server_only_guard(monkeypatch):
    config = json.loads((ROOT / "configs/physics/t1_stratified_supply_smc_development_design.json").read_text())
    independent.validate_config(config)
    config["method"]["reflected_gaussian_sigma_per_latent"] = .11
    with pytest.raises(ValueError):
        independent.validate_config(config)
    monkeypatch.setattr(independent.platform, "system", lambda: "Windows")
    absent = ROOT / "NOT_CREATED_STRATIFIED_ARTIFICIAL_GUARD"
    with pytest.raises(RuntimeError, match="server"):
        independent.run(Namespace(allocation_id="ARTIFICIAL", output_dir=absent))
    assert not absent.exists()


class ArtificialEvidenceCache:
    """Production panel adapter with hand-set means/targets, never a solver."""
    def __init__(self, streams, failed=False):
        self.streams, self.failed = streams, failed
        self.prefix_cost = self.full_cost = 0.
        self.population = {"population": {"onset_s": "1200"}, "issue_times_s": independent.prefix.ISSUES}
        self.prefixes, self.fulls, self.callback_count = {}, {}, 0
        self.horizons = dict(zip(independent.prefix.ISSUES, map(Q, [1260, 1455, 2160])))

    def evidence(self, kind, parameters, horizon, panel_id, key):
        own = self.prefixes if kind == "PREFIX" else self.fulls
        if key not in own:
            identifier = ("P" if kind == "PREFIX" else "F") + f"{len(own):06d}"
            stages = entry.supply_stages(parameters, horizon)
            self.streams.append("forward", {"panel_id": panel_id, "forward_id": identifier, "kind": kind,
                "supply_parameters": parameters, "horizon_s": str(horizon), "cache_key": key, "capacity_stages": stages,
                "record": {"status": "SERIAL_BOUNDARIES_CLOSED", "error": None, "analytic_event_count": 1,
                           "elapsed_seconds": 0., "artificial_stages": stages}})
            own[key] = identifier
        return own[key]

    def callback(self, panel_id, branch, issue, scheme):
        index = 0
        def likelihood(latent):
            nonlocal index
            p = entry.supply_from_branch_latents(branch, latent)
            row = {"panel_id": panel_id, "branch_id": branch, "call_index": index,
                "global_callback_index": self.callback_count, "latent": latent.tolist(), "parameters": p,
                "forward_id": None, "means": [], "log_likelihood": None, "zero_likelihood": False, "error": None}
            index += 1
            self.callback_count += 1
            if self.failed:
                row["error"] = {"type": "RuntimeError", "message": "artificial callback failure"}
                self.streams.append("likelihood", row)
                raise RuntimeError("artificial callback failure")
            row.update(forward_id=self.evidence("PREFIX", p, self.horizons[issue], panel_id, entry.prefix_key(p, self.horizons[issue])),
                       means=[0.], log_likelihood=0.)
            self.streams.append("likelihood", row)
            return 0.
        return likelihood

    def forecast(self, p, issue, panel_id):
        identifier = self.evidence("FULL", p, Q(5400), panel_id, entry.physical_key(p))
        return identifier, {"state": [0.] * 3, "severity": [0.], "recovery": [0.] * 3}


def complete_artificial_panels(monkeypatch, failed=False):
    config = json.loads((ROOT / "configs/physics/t1_stratified_supply_smc_development_design.json").read_text())
    handles = {name: io.StringIO() for name in ("forward", "likelihood", "transition")}
    streams = entry.EvidenceStreams(handles)
    cache = ArtificialEvidenceCache(streams, failed)
    rows = []
    for ii in range(3):
        for di in range(2):
            for n in (32, 64):
                rows.append(entry.construct_panel(cache, streams, config, entry.initial_branch_particles(),
                            f"P{len(rows):03d}", ii, di, n))
                if failed:
                    break
            if failed:
                break
        if failed:
            break
    full = {"panels": rows, "prefix_horizons_s": {t: str(h) for t, h in cache.horizons.items()},
            "stream_line_counts": streams.counts, "likelihood_callback_count": cache.callback_count,
            "new_prefix_solution_count": len(cache.prefixes), "new_full_horizon_solution_count": len(cache.fulls),
            "new_exact_solution_count": len(cache.prefixes) + len(cache.fulls), "all_requested_checks_passed": not failed}
    read_streams = {name: iter(map(json.loads, handle.getvalue().splitlines())) for name, handle in handles.items()}
    visible = {(t, d): {"observations": [{"kind": "COUNT_INCREMENT", "value": 0, "observed_at_s": float(cache.horizons[t])}]}
               for t in config["issue_times_s"] for d in config["observation_designs"]}
    monkeypatch.setattr(independent, "verify_reference_arm", lambda *a: {"summary": {
        "all_exact_interval_checks_passed": True, "joint_interval_count": 1}, "curves": "ARTIFICIAL_FINITE_CURVES"})
    monkeypatch.setattr(independent.prefix, "exact_means", lambda *a: [Q(0)])
    monkeypatch.setattr(independent.finite, "targets", lambda *a: {"state": [0.] * 3, "severity": [0.], "recovery": [0.] * 3})
    population = {"issue_times_s": config["issue_times_s"], "observation_model": {"density_sigma_veh_per_m": ".01"}}
    base = {"horizon_seconds": "5400", "fundamental_diagram": {"jam_density_veh_per_m": ".15"},
            "arms": [{"arm_id": "EVENT_INTERNAL_CLOSURE", "capacity_stages": []}]}
    output = progress()
    verified = independent.analyse(full, config, visible, population, base, read_streams, output)
    return verified, output


def test_production_panel_schema_closes_all_42_artificial_comparisons(monkeypatch):
    rows, output = complete_artificial_panels(monkeypatch)
    assert len(rows) == output["verified_panel_count"] == 12
    assert output["verified_callback_count"] == 2304
    assert output["compared_marginal_count"] == 42 and output["numerical_agreement"] is True
    assert output["unresolved_physical_readout_count"] == 0
    assert output["new_forward_record_count"] < output["verified_callback_count"]


def test_actual_first_branch_failure_keeps_partial_evidence_no_forecasts(monkeypatch):
    rows, output = complete_artificial_panels(monkeypatch, failed=True)
    assert output["verified_panel_count"] == 1 and output["verified_callback_count"] == 1
    assert rows[0]["posterior"]["status"] != "COMPLETE" and output["numerical_agreement"] is None
    assert set(output["panels"][0]["branches"]) == {"ZERO"}


def test_summary_keeps_every_temperature_diagnostic_without_large_arrays(monkeypatch):
    _rows, output = complete_artificial_panels(monkeypatch)
    summary = independent.small_summary(output)
    for original, compact in zip(output["panels"], summary["panels"]):
        for branch in independent.BRANCHES:
            expected = original["branches"][branch]["bridges"]
            restored = [dict(zip(summary["bridge_diagnostic_columns"], row))
                        for row in compact["branches"][branch]["bridge_diagnostics"]]
            assert all(all(restored[i][key] == value for key, value in row.items())
                       for i, row in enumerate(expected))
            assert "bridges" not in compact["branches"][branch]
    assert "bridges" in output["panels"][0]["branches"]["ZERO"]
    assert len(json.dumps(summary, separators=(",", ":"))) < 131072

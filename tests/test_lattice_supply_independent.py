"""Finite artificial likelihoods and retained records; no traffic solve."""
from argparse import Namespace
from copy import deepcopy
from fractions import Fraction as Q
import json
import io
import math
from pathlib import Path
import sys

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))
import analyze_t1_lattice_supply_smc as independent
from cascade_pinn.physics.lattice_supply_smc import run_lattice_branch


def artificial(likelihood=lambda z: -2., branch="ZERO", issue="2170", limit=400, initial=None):
    initial = independent.initial_lattice(issue)[branch][:8] if initial is None else initial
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
    result = run_lattice_branch(callback, branch_id=branch, n_particles=len(initial), evaluation_limit=limit,
        initial_lattice=initial, bounds=independent.bounds_for(branch, issue),
        rng=np.random.default_rng(29), trace_callback=trace.append)
    return result, trace, calls, initial


def read(fixture, branch="ZERO", issue="2170", limit=400):
    result, trace, calls, initial = fixture
    checked = independent.replay(trace, calls, branch, len(initial), initial,
                                 np.random.default_rng(29), limit, issue)
    assert checked["finished"]
    independent.equal("independent final scalar result", checked["sampler"], result)
    return checked["sampler"]


@pytest.mark.parametrize("branch", ["ZERO", "POSITIVE"])
@pytest.mark.parametrize("issue", ["1270", "1470", "2170"])
def test_all_fixed_domains_and_transition_sweeps(branch, issue):
    result = read(artificial(branch=branch, issue=issue), branch, issue)
    mass = independent.domain_mass(independent.bounds_for(branch, issue))
    assert result["log_evidence"] == pytest.approx(mass["log_value"] - 2)
    assert result["beta"] == 1
    assert result["bridges"][0]["moves_completed"] == 8 * independent.DIMENSIONS[branch]


def test_prior_lattice_mass_and_strict_boundary_are_exact():
    mass = independent.domain_mass(independent.bounds_for("ZERO", "2170"))
    assert Q(mass["numerator"], mass["denominator"]) == Q(independent.K, independent.M)
    assert Q(independent.K - 1, independent.M) < Q(13, 85) <= Q(independent.K, independent.M)
    original = independent.initial_lattice("2170")
    assert all(np.array_equal(original[b][:32], independent.initial_lattice("2170")[b][:32])
               for b in independent.BRANCHES)


def test_residual_hard_zeros_do_not_remove_domain_mass_correction():
    m, k = independent.M, independent.K
    initial = np.array([[k // 2, m // 4, 0], [k // 2, 3 * m // 4, 0]], dtype=np.int64)
    result = read(artificial(lambda z: 0. if z[1] >= .5 else -math.inf, initial=initial))
    assert result["log_evidence"] == pytest.approx(math.log(k / m) + math.log(.5))
    assert result["support_conditioning"]["zero_count"] == 1


def test_zero_initial_support_remains_unresolved():
    result = read(artificial(lambda z: -math.inf))
    assert result["status"] == "NO_SUPPORT" and result["log_evidence"] is None
    assert not result["evidence_estimable"]


@pytest.mark.parametrize("limit", [0, 3, 8, 10])
def test_partial_initial_and_coordinate_budget_paths(limit):
    result = read(artificial(limit=limit), limit=limit)
    assert result["status"] == "BUDGET_STOPPED"
    assert not result["evidence_estimable"]
    if limit >= 8:
        assert result["beta"] == 1
        assert result["bridges"][0]["moves_completed"] < result["bridges"][0]["moves_expected"]


@pytest.mark.parametrize("failed_call", [2, 10])
def test_actual_callback_errors_are_not_hard_zero_support(failed_call):
    calls = 0
    def value(_latent):
        nonlocal calls
        calls += 1
        if calls == failed_call:
            raise RuntimeError("finite artificial failure")
        return -2.
    result = read(artificial(value))
    assert result["status"] == "UNRESOLVED_LIKELIHOOD"
    assert result["evaluation_count"] == failed_call


def test_out_of_domain_proposals_use_no_callback_or_acceptance_draw():
    bounds = independent.bounds_for("ZERO", "2170")
    initial = np.tile(bounds - 1, (8, 1))
    fixture = artificial(initial=initial)
    result = read(fixture)
    rejected = [e for e in fixture[1] if e["event"] == "move" and e["status"] == "OUT_OF_BOUNDS"]
    assert rejected and result["out_of_bounds_rejections"] == len(rejected)
    assert all(e["evaluation_count_before"] == e["evaluation_count_after"] and e["accept_uniform"] is None
               for e in rejected)


@pytest.mark.parametrize("event,key,value", [
    ("start", "lattice_denominator", 2 ** 52),
    ("start", "domain_mass", {"numerator": 1, "denominator": 1, "value": 1., "log_value": 0.}),
    ("bridge", "log_evidence_increment", 0.),
    ("bridge", "beta_after", .7),
    ("resample", "ancestors_after", [0] * 8),
    ("move", "coordinate_index", 2),
    ("move", "integer_delta", 0),
    ("move", "accept_uniform", .9999),
    ("finish", "status", "PARTIAL")])
def test_corrupted_transition_rejected(event, key, value):
    fixture = artificial()
    next(e for e in fixture[1] if e["event"] == event)[key] = value
    with pytest.raises(ValueError):
        read(fixture)


def test_one_lattice_unit_is_not_hidden_by_relative_float_tolerance():
    fixture = artificial()
    event = next(e for e in fixture[1] if e["event"] == "move")
    event["proposal_lattice"][0] += 1
    with pytest.raises(ValueError, match="integer proposal"):
        read(fixture)


def test_beta_one_without_completed_sweep_is_not_complete():
    fixture = artificial(limit=8)
    fixture[1][-1]["status"] = "COMPLETE"
    with pytest.raises(ValueError, match="closed coordinate"):
        read(fixture, limit=8)


def test_visible_restriction_requires_actual_sensor_and_geometry():
    base = json.loads((ROOT / "configs/physics/t1_two_signal_internal_supply_loss_development_design.json").read_text())
    observation = {"kind": "COUNT_INCREMENT", "channel_id": "COUNT_SINK", "node_index": 4,
                   "interval_start_s": 1530, "observed_at_s": 1545, "available_at_s": 1550, "value": 1}
    key = ("2170", "BOUNDARY_COUNTS")
    visible = {key: {"observations": [observation]}}
    independent.verify_restriction(visible, base, *key)
    observation["available_at_s"] = 2171
    with pytest.raises(ValueError, match="available"):
        independent.verify_restriction(visible, base, *key)
    observation["available_at_s"] = 1550
    base["sink"]["supply_capacity_fraction"] = "1/2"
    with pytest.raises(ValueError, match="unrestricted"):
        independent.verify_restriction(visible, base, *key)


def test_no_late_restriction_for_earlier_issues():
    independent.verify_restriction({}, {}, "1270", "BOUNDARY_COUNTS")
    independent.verify_restriction({}, {}, "1470", "BOUNDARY_COUNTS")
    assert independent.bounds_for("ZERO", "1470").tolist() == [independent.M] * 3


def test_single_panel_identity_is_not_reindexed_to_zero():
    assert independent.panel_identity(9) == (2, 0, "2170", "BOUNDARY_COUNTS", 64)
    with pytest.raises(ValueError):
        independent.panel_identity(12)


def test_independent_script_does_not_import_constructor_or_sampler():
    import ast
    tree = ast.parse((ROOT / "scripts/analyze_t1_lattice_supply_smc.py").read_text())
    modules = [node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
    modules += [name.name for node in ast.walk(tree) if isinstance(node, ast.Import) for name in node.names]
    assert not any("lattice_supply_smc" in name or name.startswith("run_t1") for name in modules)


def test_server_only_guard_before_output_creation(monkeypatch):
    monkeypatch.setattr(independent.platform, "system", lambda: "Windows")
    absent = ROOT / "NOT_CREATED_LATTICE_INDEPENDENT_GUARD"
    with pytest.raises(RuntimeError, match="server"):
        independent.run(Namespace(allocation_id="ARTIFICIAL", output_dir=absent))
    assert not absent.exists()


def test_fixed_config_rejects_budget_or_lattice_changes():
    config = json.loads((ROOT / "configs/physics/t1_lattice_supply_smc_development_design.json").read_text())
    independent.validate_config(config)
    for section, key, value in [("method", "coordinate_sweeps_per_bridge", 2),
                                ("method", "lattice_size", 2 ** 52),
                                ("budget", "maximum_independent_wall_seconds", 20000)]:
        altered = deepcopy(config)
        altered[section][key] = value
        with pytest.raises(ValueError):
            independent.validate_config(altered)


@pytest.mark.parametrize("failed", [False, True])
def test_one_panel_constructor_and_independent_stream_interface(monkeypatch, failed):
    import run_t1_lattice_supply_smc as entry
    # This old fixture records hand-set means/targets only; its physical verifier
    # is replaced below and neither a constructor nor a solver evolves traffic.
    from test_t1_stratified_supply_smc_readout import ArtificialEvidenceCache
    config = json.loads((ROOT / "configs/physics/t1_lattice_supply_smc_development_design.json").read_text())
    handles = {name: io.StringIO() for name in ("forward", "likelihood", "transition")}
    streams = entry.EvidenceStreams(handles)
    cache = ArtificialEvidenceCache(streams, failed)
    row = entry.construct_panel(cache, streams, config, 0, entry.initial_branch_lattice(1270))
    full = {"panel_index": 0, "panels": [row],
            "prefix_horizons_s": {t: str(h) for t, h in cache.horizons.items()},
            "stream_line_counts": streams.counts, "likelihood_callback_count": cache.callback_count,
            "new_prefix_solution_count": len(cache.prefixes), "new_full_horizon_solution_count": len(cache.fulls),
            "new_exact_solution_count": len(cache.prefixes) + len(cache.fulls), "all_requested_checks_passed": not failed}
    visible = {(t, d): {"observations": [{"kind": "COUNT_INCREMENT", "value": 0,
                "observed_at_s": float(cache.horizons[t])}]} for t in config["issue_times_s"] for d in config["observation_designs"]}
    monkeypatch.setattr(independent.previous, "verify_reference_arm", lambda *a: {"summary": {
        "all_exact_interval_checks_passed": True, "joint_interval_count": 1}, "curves": "ARTIFICIAL_NO_TRAFFIC"})
    monkeypatch.setattr(independent.prefix, "exact_means", lambda *a: [Q(0)])
    monkeypatch.setattr(independent.finite, "targets", lambda *a: {"state": [0.] * 3, "severity": [0.], "recovery": [0.] * 3})
    population = {"issue_times_s": config["issue_times_s"], "observation_model": {"density_sigma_veh_per_m": ".01"}}
    base = {"horizon_seconds": "5400", "fundamental_diagram": {"jam_density_veh_per_m": ".15"},
            "arms": [{"arm_id": "EVENT_INTERNAL_CLOSURE", "capacity_stages": []}]}
    progress = {k: 0 for k in ("new_forward_record_count", "new_prefix_record_count", "new_full_record_count",
        "unresolved_physical_readout_count", "completed_physical_readout_count", "checked_physical_interval_count",
        "verified_callback_count", "verified_transition_count", "verified_panel_count")}
    progress.update(panels=[], verified_partial=False)
    read_streams = {name: iter(map(json.loads, handle.getvalue().splitlines())) for name, handle in handles.items()}
    result = independent.analyse(full, config, visible, population, base, read_streams, progress, 0)
    assert result["panel_index"] == 0 and progress["verified_panel_count"] == 1
    assert (result["posterior"]["status"] == "COMPLETE") is not failed
    if not failed:
        compact = independent.small_summary(progress)
        assert compact["panels"][0]["branches"]["ZERO"]["bridge_diagnostics"]
        assert "out_of_bounds_rejections" in compact["bridge_diagnostic_columns"]
        assert len(json.dumps(compact)) < 32768
    else:
        assert progress["verified_callback_count"] == 1 and result["posterior"]["targets"] == []

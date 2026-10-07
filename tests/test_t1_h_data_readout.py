"""Hand-set arrays and finite stubs only; no dataset or traffic evolution."""
from copy import deepcopy
from fractions import Fraction as Q
import importlib.util
import json
import math
from pathlib import Path
import sys

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import analyze_t1_h_data as reader


def designs():
    config = json.loads((ROOT / "configs/physics/t1_h_data_development_design.json").read_text())
    population = json.loads((ROOT / config["population_design_path"]).read_text())
    base = json.loads((ROOT / population["base_design_path"]).read_text())
    return config, population, base


def artificial_panel(issue="1270", design="BOUNDARY_COUNTS"):
    _, population, base = designs()
    schema = reader.schema_from_design(population, base)
    panel = {"issue_time_s": float(issue), "design_id": design,
        "report": deepcopy(schema["report"]), "known_fixed_timing_plan": deepcopy(schema["known_fixed_timing_plan"]),
        "phase_history": reader.finite.phase_panel(base, Q(900), Q(issue) - 5),
        "observations": [{**{k: v for k, v in slot.items() if k != "value_scale"}, "value": 0., "revised_at_s": None}
            for slot in schema["observation_slots"] if slot["available_at_s"] <= float(issue)
            and (design != "BOUNDARY_COUNTS" or slot["kind"] == "COUNT_INCREMENT")]}
    return schema, panel


@pytest.mark.parametrize("issue", ["1270", "1470", "2170"])
def test_declared_feature_clock_and_missingness_replay(issue):
    schema, panel = artificial_panel(issue)
    values = reader.encoded(panel, schema)
    assert len(values) == len(schema["feature_names"])
    assert values[0] == float(issue) / 2170
    start = 7 + len(schema["plan_values"])
    first = schema["observation_slots"][0]
    assert values[start:start + 6].tolist() == [0., 1., first["observed_at_s"] / 2170,
        first["available_at_s"] / 2170, 0., 0.]
    # An observed zero and an absent record must not be encoded identically.
    del panel["observations"][0]
    absent = reader.encoded(panel, schema)
    assert absent[start:start + 6].tolist() == [0.] * 6
    assert not np.array_equal(values, absent)


@pytest.mark.parametrize("field", ["observed_at_s", "available_at_s", "revised_at_s"])
def test_future_observation_clocks_stop_independent_readout(field):
    schema, panel = artificial_panel()
    panel["observations"][0][field] = 1300.
    with pytest.raises(ValueError):
        reader.encoded(panel, schema)


def test_complete_role_and_target_partitions_reject_tune_training():
    config, _, _ = designs()
    schema, panel = artificial_panel()
    inputs = {"panels": [{"event_id": f"{prefix}_{i:02d}", "role": role, "issue_time_s": issue,
        "design_id": design, "observation_panel": {**panel, "issue_time_s": float(issue), "design_id": design}}
        for role, prefix, count in (("train", "TRAIN", 8), ("tune", "TUNE", 4)) for i in range(count)
        for issue in config["information"]["issue_times_s"] for design in config["information"]["observation_designs"]]}
    _, order = reader.ordered_inputs(inputs, config)
    assert len(order["train"]) == 48 and len(order["tune"]) == 24
    inputs["panels"][0]["role"] = "tune"
    with pytest.raises(ValueError, match="role"):
        reader.ordered_inputs(inputs, config)
    key = order["train"][0]
    labels = {"targets": [{"event_id": key[0], "role": "tune", "issue_time_s": key[1], "design_id": key[2],
                            "evaluation_truth": reader.components([.2] * 7)}]}
    with pytest.raises(ValueError, match="role-separated"):
        reader.target_labels(labels, [key], "train")


def test_training_parameter_selection_never_inspects_tune_fields():
    events = [{"candidate_id": f"TRAIN_{i:02d}", "role": "train", "status": "SERIAL_BOUNDARIES_CLOSED",
        "parameters": {"onset_s": "1200", "a0": "0" if i == 0 else "1/2", "a1": "3/4",
                       "t1_s": "1890", "t2_s": "2400", "initial_zero_atom": i == 0}} for i in range(8)]
    events += [{"role": "tune", "parameters": "MUST_NOT_BE_INSPECTED", "status": "MUST_NOT_BE_INSPECTED"}]
    labels = reader.supply_labels(events)["labels"]
    assert len(labels) == 8 and labels[0]["unit_supply"] == [None, .5, .75, .5]
    assert labels[1]["unit_supply"] == [.5, .5, .5, .5]


def test_ridge_dual_matches_hand_primal_with_unpenalized_intercept():
    x = np.asarray([[0., 1.], [1., 0.], [2., 2.], [3., 1.]])
    y = np.asarray([[.2, .4], [.3, .5], [.6, .3], [.8, .9]])
    xm, ym = x.mean(0), y.mean(0)
    xc = x - xm
    beta = np.linalg.solve(xc.T @ xc + np.eye(2), xc.T @ (y - ym))
    model = reader.ridge_fit(x, y)
    np.testing.assert_allclose(model["coefficients"], beta, rtol=1e-13, atol=1e-13)
    np.testing.assert_allclose(reader.ridge_predict(model, x).mean(0), ym, rtol=1e-13, atol=1e-13)


def test_leave_one_mother_event_out_is_not_leave_one_panel_out():
    x = np.asarray([[0.], [1.], [2.], [3.]])
    y = np.asarray([[.1] * 7, [.2] * 7, [.7] * 7, [.8] * 7])
    ids = ["TRAIN_00", "TRAIN_00", "TRAIN_01", "TRAIN_01"]
    aux = np.asarray([[0., .5, .5, .5, .5]] * 4)
    model = reader.data_fit(x, y, ids, aux)
    # Remaining event has x=(2,3), y=(.7,.8), centered ridge slope .05/1.5.
    slope = .05 / 1.5
    expected = np.asarray([.1 - (.75 - 2.5 * slope), .2 - (.75 - 1.5 * slope)])
    np.testing.assert_allclose(np.asarray(model["residuals"])[:2, 0], expected, rtol=1e-13, atol=1e-13)
    assert model["panels_per_event"] == 2 and model["training_event_count"] == 2
    assert model["calibration_claimed"] is model["joint_law_claimed"] is False


@pytest.mark.parametrize("atom", [False, True])
def test_mixture_mass_density_has_correct_jacobian_and_atom_dimension(atom):
    ctx = {"atom_mass": .3, "logit_mean": [0.] * 4, "sigma": 1.5}
    unit = [0. if atom else .5, .5, .5, .5]
    prior, proposal = reader.proposal_logs(ctx, atom, unit)
    coordinate_density = 4 / (1.5 * math.sqrt(2 * math.pi))
    expected = .9 * (.3 if atom else .7) * coordinate_density ** (3 if atom else 4) + .1 * (.25 if atom else .75)
    assert prior == pytest.approx(math.log(.25 if atom else .75))
    assert proposal == pytest.approx(math.log(expected), abs=1e-14)
    if atom:
        unit[0] = .99
        assert reader.proposal_logs(ctx, atom, unit) == (prior, proposal)


def test_seeded_proposal_replay_and_affine_physical_parameters():
    ctx = {"atom_mass": .3, "logit_mean": [0.] * 4, "sigma": 1.5}
    seed = [620401, 0, 0, 0]
    rows = reader.draw_proposals(ctx, seed)
    rng = np.random.default_rng(np.random.SeedSequence(seed))
    prior_component = rng.random() < .1
    atom = rng.random() < (.25 if prior_component else .3)
    unit = rng.random(4) if prior_component else 1 / (1 + np.exp(-rng.normal([0.] * 4, 1.5)))
    if atom:
        unit[0] = 0.
    assert rows[0]["unit_supply"] == unit.tolist() and rows[0]["prior_component"] == prior_component
    p = reader.parameters({"initial_zero_atom": True, "unit_supply": [.99, .5, .5, .5]})
    assert p == {"onset_s": "1200", "a0": "0", "a1": "1/2", "t1_s": "1890", "t2_s": "2400", "initial_zero_atom": True}
    assert len(rows) == 32 and len({reader.supply_key(reader.parameters(p)) for p in rows}) == 32


def test_prior_proposal_weight_and_true_zero_support_are_retained():
    proposals = [{"initial_zero_atom": atom, "unit_supply": [0. if atom else .5, .5, .5, .5],
                  "log_prior": math.log(mass), "log_proposal": 0.}
                 for atom, mass in ((True, .25), (False, .75))]
    post = reader.posterior(proposals, [0., 0.])
    assert post["weights"] == pytest.approx([.25, .75]) and post["ess"] == pytest.approx(1.6)
    assert post["atom_probability"] == pytest.approx(.25) and post["unique_supply_parameters"] == 2
    zero = reader.posterior(proposals, [-math.inf, -math.inf])
    assert zero["status"] == "ZERO_FINITE_SUPPORT" and zero["weights"] is zero["atom_probability"] is None
    assert zero["ess"] == 0.


def test_direct_marginals_keep_clipping_and_ignore_unused_auxiliary_a0():
    x = np.asarray([[0.], [1.], [2.], [3.]])
    y = np.asarray([[.1] * 7, [.2] * 7, [.7] * 7, [.8] * 7])
    aux = np.asarray([[1., np.nan, .5, .5, .5], [1., np.nan, .5, .5, .5],
                      [0., .25, .5, .5, .5], [0., .75, .5, .5, .5]])
    model = reader.data_fit(x, y, ["A", "A", "B", "B"], aux)
    assert model["auxiliary_heads"][1]["training_rows"] == 2
    result = reader.data_prediction(model, [100.])
    assert np.asarray(result["atoms"]).shape == (4, 7)
    assert np.all((np.asarray(result["atoms"]) >= 0) & (np.asarray(result["atoms"]) <= 1))
    assert sum(result["weights"]) == 1
    assert result["means"][0] > 1  # Raw mean is retained separately from bounded CDF atoms.
    with pytest.raises(ValueError, match="nonzero supply"):
        reader.h_fit(x, np.asarray([[1., np.nan, .5, .5, .5]] * 4))


def test_proper_scores_are_cdf_integrals_and_missing_h_does_not_reweight():
    info = {"issue_times_s": ["1270", "1470", "2170"], "observation_designs": ["COUNTS", "DENSITY"], "tune_event_count": 4}
    atoms = [reader.components([0.] * 7), reader.components([1.] * 7)]
    truth = reader.components([.5] * 7)
    score = reader.finite.scores(atoms, [.5, .5], truth)
    assert score["three_component_crps"] == .25
    rows = [{"event_id": f"TUNE_{i:02d}", "score": {"h": score, "data": score}} for i in range(4) for _ in range(6)]
    folded = reader.folded_scores(rows, info)
    assert folded["h"]["mean_three_component_crps"] == .25
    rows[0]["score"] = {"h": None, "data": score}
    folded = reader.folded_scores(rows, info)
    assert folded["h"]["mean_three_component_crps"] is None and folded["h"]["status"] == "NOT_EVALUABLE"
    assert folded["data"]["mean_three_component_crps"] == .25


def test_streamed_physical_failure_is_not_zero_likelihood(monkeypatch):
    _, population, base = designs()
    p = {"onset_s": "1200", "a0": "0", "a1": "1/2", "t1_s": "1890", "t2_s": "2400", "initial_zero_atom": True}
    stages = [{"start_s": a, "end_s": b, "capacity_fraction": c} for a, b, c in
        zip(["0", "1200", "1890", "2400"], ["1200", "1890", "2400", base["horizon_seconds"]], ["1", "0", "1/2", "1"])]
    record = {"parameters": p, "capacity_stages": stages, "new_exact_solution": True,
              "status": "UNRESOLVED", "error": "ARTIFICIAL_PHYSICAL_FAILURE"}
    monkeypatch.setattr(reader, "verify_reference_arm", lambda *a: pytest.fail("failed trajectory passed to completed readout"))
    emitted = []
    cache = reader.verify_forwards([{"forward_id": "F00000", "parameters": p, "record": record}], {}, {}, population, base, emit=emitted.append)
    assert cache["F00000"]["error"] == "ARTIFICIAL_PHYSICAL_FAILURE"
    assert emitted == [{"forward_id": "F00000", "physical_checks_passed": False, "error": "ARTIFICIAL_PHYSICAL_FAILURE"}]


def test_analysis_allocation_key_is_not_measurement_allocation(monkeypatch):
    monkeypatch.setattr(reader.finite.os, "sched_getaffinity", lambda pid: {23}, raising=False)
    result = reader.finite.environment("ARTIFICIAL_ALLOCATION")
    assert result["analysis_allocation_id"] == "ARTIFICIAL_ALLOCATION"
    assert "measurement_allocation_id" not in result and result["cpu_affinity"] == [23]


def test_prospective_budget_change_stops_reader():
    config, _, _ = designs()
    reader.check_design(config)
    config["budget"]["maximum_independent_wall_seconds"] += 1
    with pytest.raises(ValueError, match="allocation"):
        reader.check_design(config)


def constructor_fixture():
    """Constructor produces only artificial interface records, never an oracle."""
    spec = importlib.util.spec_from_file_location("artificial_h_data_constructor", ROOT / "scripts/run_t1_h_data.py")
    constructor = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(constructor)
    config, population, base = designs()
    schema = constructor.build_feature_schema(population, base)
    raw, labels, events = [], [], []
    for role, prefix, count in (("train", "TRAIN", 8), ("tune", "TUNE", 4)):
        for i in range(count):
            atom = i == 0
            events.append({"candidate_id": f"{prefix}_{i:02d}", "role": role, "status": "SERIAL_BOUNDARIES_CLOSED",
                "parameters": {"onset_s": "1200", "a0": "0" if atom else "1/2",
                    "a1": "3/10" if atom else "13/20", "t1_s": "1584", "t2_s": "2016", "initial_zero_atom": atom}})
            for issue in config["information"]["issue_times_s"]:
                for design in config["information"]["observation_designs"]:
                    _, panel = artificial_panel(issue, design)
                    for observation in panel["observations"]:
                        observation["value"] = (i * 2 + int(observation["observed_at_s"] / 15) % 3
                            if observation["kind"] == "COUNT_INCREMENT" else .02 + .01 * i)
                    row = {"event_id": f"{prefix}_{i:02d}", "role": role, "issue_time_s": issue, "design_id": design}
                    raw.append({**row, "observation_panel": panel})
                    if role == "train":
                        labels.append({**row, "evaluation_truth": reader.components([i / 10] * 7)})
    shared = constructor.training_supply_labels(events)
    record = constructor.fit_models(constructor.ordered_inputs({"panels": raw}, config), {"targets": labels}, shared, schema)
    return constructor, config, population, base, {"panels": raw}, {"targets": labels}, events, shared, record


def test_published_schema_varying_artificial_inputs_pass_independent_model_replay():
    _, config, population, base, raw, labels, events, shared, record = constructor_fixture()
    visible, order, schema, hm, dm = reader.verify_models(record, shared, raw, labels, events, config, population, base)
    assert len(visible) == 72 and len(order["train"]) == 48
    assert hm["gate"]["y_mean"] == [.125]
    assert dm["auxiliary_heads"][1]["training_rows"] == 42
    assert len(schema["feature_names"]) > 100
    altered = deepcopy(record)
    altered["data_model"]["residuals"][0][0] += .01
    with pytest.raises(ValueError, match="event-deletion"):
        reader.verify_models(altered, shared, raw, labels, events, config, population, base)


def test_artificial_constructor_panel_replays_density_likelihood_weights_and_scores():
    constructor, config, population, base, raw, labels, events, shared, record = constructor_fixture()
    visible, order, schema, hm, dm = reader.verify_models(record, shared, raw, labels, events, config, population, base)
    cache, panels, truths = {}, [], {}
    for design_index, key in enumerate(order["tune"][:2]):
        x = constructor.encode_visible_panel(visible[key], schema)
        ctx = constructor.proposal_context(record["h_model"], x)
        proposals = constructor.draw_supply_proposals(ctx,
            np.random.default_rng(np.random.SeedSequence([620401, 0, 0, design_index])), 32)
        rows, likelihoods = [], []
        for i, proposal in enumerate(proposals):
            p, identifier = constructor.proposal_parameters(proposal), f"F{len(cache):05d}"
            means = [1. + i / 100 if r["kind"] == "COUNT_INCREMENT" else .02 for r in visible[key]["observations"]]
            target = reader.components([.1 + i / 100] * 7)
            ll = constructor.log_observation_likelihood(visible[key]["observations"], means, sigma=.005, jam_density=.15)
            cache[identifier] = {"parameters": p, "error": None, "means": {key: means}, "targets": {key: target}}
            rows.append({**proposal, "parameters": p, "forward_id": identifier, "means": means, "targets": target,
                         "log_likelihood": ll, "zero_likelihood": False, "error": None})
            likelihoods.append(ll)
        post = constructor.importance_weights(proposals, likelihoods)
        post["unique_supply_parameters"] = 32
        post["atom_probability"] = math.fsum(w for w, p in zip(post["weights"], proposals) if p["initial_zero_atom"])
        direct = constructor.predict_direct_marginals(record["data_model"], x[None, :])
        data = {"atoms": direct["atoms"][0].tolist(), "weights": direct["weights"].tolist(), "means": direct["means"][0].tolist(),
                "auxiliary_means": {str(k): float(v[0]) for k, v in direct["auxiliary_means"].items()}}
        truth = reader.components([.2] * 7)
        truths[key] = truth
        score = {"h": constructor.score_predictions([r["targets"] for r in rows], post["weights"], truth),
                 "data": constructor.score_predictions([constructor.vector_targets(a) for a in data["atoms"]], data["weights"], truth)}
        panels.append({"panel_id": f"ARTIFICIAL_{design_index}", "event_id": key[0], "issue_time_s": key[1], "design_id": key[2],
            "context": constructor.json_values(ctx), "proposals": rows, "posterior": post, "data": data, "score": score, "error": None})
    read = reader.verify_panels({"panels": panels}, visible, order, schema, hm, dm, cache, population, base)
    scored = reader.scored_panels(read, truths)
    assert len(scored) == 2 and all(row["score"]["h"]["status"] == "EVALUABLE" for row in scored)
    panels[1]["proposals"][0]["log_likelihood"] += .01
    with pytest.raises(ValueError, match="likelihood"):
        reader.verify_panels({"panels": panels}, visible, order, schema, hm, dm, cache, population, base)


def test_scientific_source_data_keeps_all_marginals_without_execution_language():
    _, population, _ = designs()
    score = reader.finite.scores([reader.components([0.] * 7), reader.components([1.] * 7)], [.5, .5], reader.components([.5] * 7))
    panels = [{"panel_id": f"P{i}", "event_id": f"TUNE_{i // 6:02d}", "issue_time_s": population["issue_times_s"][(i % 6) // 2],
               "design_id": population["observations"]["designs"][i % 2], "score": {"h": score if i else None, "data": score}}
              for i in range(24)]
    diagnostic = [{"ess": 2., "unique_supply_parameters": 2, "atom_probability": .5}] * 24
    aggregate = reader.folded_scores(panels, {"issue_times_s": population["issue_times_s"],
        "observation_designs": population["observations"]["designs"], "tune_event_count": 4})
    result = reader.scientific_source_data(panels, diagnostic, aggregate)
    assert len(result["marginal_predictions"]) == 24 * 2 * 7
    assert all(row["marginal_crps"] is None for row in result["marginal_predictions"][:7])
    assert all(row["truth"] == .5 for row in result["marginal_predictions"][:7])
    assert result["event_weighted_scores"][0]["mean_three_component_crps"] is None
    serialized = json.dumps(result, allow_nan=False)
    assert len(serialized.encode()) <= 196608
    assert not any(word in serialized for word in ("source_commit", "allocation_id", "TUNE_", "PARTIAL", "pipeline"))

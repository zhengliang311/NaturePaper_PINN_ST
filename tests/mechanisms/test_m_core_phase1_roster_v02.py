from __future__ import annotations

import copy
from collections import Counter, defaultdict

import pytest

from cascade_pinn.mechanisms import m_core_phase1_roster_v02 as roster


def _constructed():
    return roster.construct_m_core_phase1_roster_v02()


def test_configuration_is_result_neutral_held_and_byte_bound() -> None:
    config = roster.load_m_core_phase1_roster_v02_configuration()

    assert config.sha256 == roster.M_CORE_PHASE1_ROSTER_V02_CONFIG_SHA256
    assert config.document["status"] == roster.ROSTER_STATUS
    assert config.document["execution_authorized"] is False
    assert config.document["scientific_scope"]["network_meaning"] == (
        "road_transportation_network_only"
    )
    assert config.document["common_fixed_coordinates"]["behaviour_id"] == ("B0_FIXED_ROUTE_ONLY")
    assert config.document["initial_state_matrix"]["event_contexts"][1] == {
        "event_context_id": "FIXED_CAPACITY_EVENT_EPSILON_0_500",
        "event_location_id": "PRIMARY_EXIT",
        "recovery_id": "SHORT_LINEAR",
        "context_capacity_epsilon": "0.500",
    }
    assert config.document["numeric_label_policy"]["boolean_as_integer_allowed"] is False
    assert config.document["canonicalization"]["scope"] == ("emitted_manifest_and_jsonl_rows")


def test_configuration_validator_rejects_boolean_integer_aliases_and_id_coercion() -> None:
    config = roster.load_m_core_phase1_roster_v02_configuration()
    boolean_seed = copy.deepcopy(config.document)
    boolean_seed["common_fixed_coordinates"]["seed"] = False
    with pytest.raises(roster.MCorePhase1RosterConfigurationError):
        roster._validate_configuration(boolean_seed)
    boolean_selection = copy.deepcopy(config.document)
    boolean_selection["g3_selection"]["selection_count"] = True
    with pytest.raises(roster.MCorePhase1RosterConfigurationError):
        roster._validate_configuration(boolean_selection)
    numeric_id = copy.deepcopy(config.document)
    numeric_id["base_state_ids"][0] = 1
    with pytest.raises(roster.MCorePhase1RosterConfigurationError):
        roster._validate_configuration(numeric_id)


def test_exact_row_counts_states_and_required_fields() -> None:
    config, artifacts = _constructed()
    counts = config.document["expected_counts"]

    assert {name: len(rows) for name, rows in artifacts.items()} == {
        "logical_rows.jsonl": 1272,
        "canonical_scenarios.jsonl": 954,
        "execution_rows.jsonl": 2983,
        "measurement_definitions.jsonl": 192,
        "primary_template.jsonl": 2983,
    }
    states = Counter(row["retained_state"] for row in artifacts["logical_rows.jsonl"])
    assert states == {
        "UNRESOLVED": counts["logical_unresolved_rows"],
        "NOT_APPLICABLE": counts["logical_not_applicable_rows"],
        "DEGENERATE": counts["logical_degenerate_alias_rows"],
    }
    required = set(config.document["required_roster_fields"])
    for name in (
        "logical_rows.jsonl",
        "canonical_scenarios.jsonl",
        "execution_rows.jsonl",
        "primary_template.jsonl",
    ):
        assert all(required <= set(row) for row in artifacts[name])
        assert all(row["execution_authorized"] is False for row in artifacts[name])
        assert all(row["is_scientific_sample"] is False for row in artifacts[name])


def test_zero_dose_precedes_dormant_not_applicable_and_full_closure_is_active() -> None:
    _config, artifacts = _constructed()
    event_rows = [
        row
        for row in artifacts["logical_rows.jsonl"]
        if row["perturbation_family"] == "MOVEMENT_CAPACITY_LOSS"
    ]

    def one(topology: str, location: str, epsilon: str):
        matches = [
            row
            for row in event_rows
            if row["topology_id"] == topology
            and row["base_state_id"] == "FREE"
            and row["event_location_id"] == location
            and row["recovery_id"] == "ABRUPT"
            and row["epsilon"] == epsilon
        ]
        assert len(matches) == 1
        return matches[0]

    assert one("MATCHED_RETURN_OFF", "FEEDBACK_RETURN", "0.000")["retained_state"] == "DEGENERATE"
    assert (
        one("MATCHED_RETURN_OFF", "FEEDBACK_RETURN", "0.010")["retained_state"] == "NOT_APPLICABLE"
    )
    assert one("MATCHED_RETURN_ON", "MATCHED_BYPASS", "0.010")["retained_state"] == "NOT_APPLICABLE"
    assert one("MATCHED_RETURN_ON", "FEEDBACK_RETURN", "1.000")["retained_state"] == "UNRESOLVED"


def test_aliases_bind_directly_to_exact_canonical_zero_parents() -> None:
    _config, artifacts = _constructed()
    logical = artifacts["logical_rows.jsonl"]
    canonical = {row["scenario_id"]: row for row in artifacts["canonical_scenarios.jsonl"]}
    event_groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    initial_groups: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    for row in logical:
        if row["retained_state"] != "DEGENERATE":
            continue
        if row["perturbation_family"] == "MOVEMENT_CAPACITY_LOSS":
            event_groups[(row["topology_id"], row["base_state_id"])].append(row)
        else:
            initial_groups[
                (row["topology_id"], row["base_state_id"], row["event_context_id"])
            ].append(row)
    assert len(event_groups) == 6
    assert len(initial_groups) == 12
    assert all(len(rows) == 12 for rows in event_groups.values())
    assert all(len(rows) == 4 for rows in initial_groups.values())
    for rows in [*event_groups.values(), *initial_groups.values()]:
        parents = {row["alias_of_canonical_scenario_id"] for row in rows}
        assert len(parents) == 1
        parent = next(iter(parents))
        assert parent in canonical
        assert all(row["canonical_scenario_id"] == parent for row in rows)
        assert all(row["scenario_id"] != parent for row in rows)


def test_g3_full_digest_rank_selects_exact_first_95_with_ascii_tie_break() -> None:
    config, artifacts = _constructed()
    canonical_ids = [row["scenario_id"] for row in artifacts["canonical_scenarios.jsonl"]]
    ranking = roster._rank_g3_scenario_ids(
        canonical_ids,
        domain_separator=config.document["g3_selection"]["domain_separator"],
    )
    expected = {scenario_id: (digest, rank) for scenario_id, digest, rank in ranking}
    g3_rows = [row for row in artifacts["execution_rows.jsonl"] if row["solver_grid_id"] == "G3"]
    assert len(g3_rows) == 95
    assert {row["g3_candidate_rank"] for row in g3_rows} == set(range(1, 96))
    assert all(
        expected[row["canonical_scenario_id"]]
        == (row["g3_candidate_sha256"], row["g3_candidate_rank"])
        for row in g3_rows
    )
    matched_rows = [
        row for row in artifacts["execution_rows.jsonl"] if row["canonical_scenario_id"] is not None
    ]
    assert all(
        row["g3_candidate_selected"] is (row["g3_candidate_rank"] <= 95) for row in matched_rows
    )
    assert all(
        row["g3_candidate_selected"] is False
        for row in artifacts["execution_rows.jsonl"]
        if row["canonical_scenario_id"] is None
    )
    collision = roster._rank_g3_scenario_ids(
        ["B", "A"], digest_function=lambda _message: b"\x00" * 32
    )
    assert [row[0] for row in collision] == ["A", "B"]


def test_execution_rows_are_held_unbound_and_legacy_is_g0_only() -> None:
    config, artifacts = _constructed()
    rows = artifacts["execution_rows.jsonl"]
    assert Counter(row["solver_grid_id"] for row in rows) == {
        "G0": 980,
        "G1": 954,
        "G2": 954,
        "G3": 95,
    }
    unbound = config.document["common_fixed_coordinates"]["unbound_execution_fields"]
    assert all(row["execution_state"] == "HELD_NOT_ATTEMPTED" for row in rows)
    assert all(row["retained_state"] == "UNRESOLVED" for row in rows)
    assert all(all(row[field] is None for field in unbound) for row in rows)
    legacy = [row for row in rows if row["counterexample_role"] == "DESCRIPTIVE_CONFOUNDED_CONTEXT"]
    assert len(legacy) == 26
    assert {row["topology_id"] for row in legacy} == {"DAG", "CYCLE"}
    assert {row["solver_grid_id"] for row in legacy} == {"G0"}
    assert all(row["canonical_scenario_id"] is None for row in legacy)


def test_measurement_catalog_has_one_frozen_primary_and_no_pooled_sample_claim() -> None:
    _config, artifacts = _constructed()
    definitions = artifacts["measurement_definitions.jsonl"]
    primary = [row for row in definitions if row["is_primary"] is True]
    assert len(primary) == 1
    assert {
        key: primary[0][key]
        for key in ("state_coordinate_id", "norm_id", "active_set_id", "horizon_id")
    } == {
        "state_coordinate_id": "NORMALIZED_DENSITY",
        "norm_id": "L2",
        "active_set_id": "UPSTREAM_CAUSAL_CONE_EXCLUDING_DIRECT",
        "horizon_id": "H4",
    }
    assert all(row["definitions_are_scientific_samples"] is False for row in definitions)
    templates = artifacts["primary_template.jsonl"]
    assert len(templates) == 2983
    assert {row["measurement_definition_id"] for row in templates} == {
        primary[0]["measurement_definition_id"]
    }
    assert all(row["measurement_value"] is None for row in templates)
    assert all(row["eligible_for_pooling"] is False for row in templates)


def test_in_memory_construction_is_byte_deterministic() -> None:
    _config_a, first = _constructed()
    _config_b, second = _constructed()
    assert {name: roster._jsonl_bytes(rows) for name, rows in first.items()} == {
        name: roster._jsonl_bytes(rows) for name, rows in second.items()
    }

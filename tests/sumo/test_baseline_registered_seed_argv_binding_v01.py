from __future__ import annotations

import hashlib
import json
from collections.abc import Callable

import pytest

from cascade_pinn.sumo import baseline_registered_seed_argv_binding_v01 as module
from cascade_pinn.sumo.baseline_selection_raw_replay_v05 import (
    RANDOM_SEED_SPEC_SCHEMA_VERSION,
    SUMO_COMMAND_SPEC_SCHEMA_VERSION,
)
from cascade_pinn.sumo.campaign_manifest_v05 import canonical_json_bytes

PREDECESSOR_RAW = module.DEFAULT_PREDECESSOR_REGISTRY.read_bytes()
SUCCESSOR_RAW = module.DEFAULT_SUCCESSOR_REGISTRY.read_bytes()
CONFIGURATION_SHA256 = hashlib.sha256(b"sumo-configuration:test").hexdigest()


def _seed_specification(index: int) -> dict[str, object]:
    return module.derive_expected_random_seed_specification(
        predecessor_registry_raw=PREDECESSOR_RAW,
        successor_registry_raw=SUCCESSOR_RAW,
        experiment_id="t2-baseline-calibration",
        scientific_replicate_id="unit-001",
        algorithmic_repeat_index=index,
    )


def _valid_argv(sumo_seed: int) -> list[str]:
    return [
        "sumo",
        "--configuration-file",
        "scenario.sumocfg",
        "--seed",
        str(sumo_seed),
        "--threads",
        "1",
        "--thread-rngs",
        "1",
        "--device.rerouting.threads",
        "0",
        "--weights.random-factor",
        "1",
        "--weights.random-factor.dynamic",
        "false",
    ]


def _command_raw(argv: list[str]) -> bytes:
    return canonical_json_bytes(
        {
            "caller_classified_semantic_tokens_allowed": False,
            "exact_sumo_cli_argv": argv,
            "output_namespace_transport": "OUT_OF_BAND_ISOLATED_WORKING_DIRECTORY",
            "schema_version": SUMO_COMMAND_SPEC_SCHEMA_VERSION,
            "shell_command_allowed": False,
            "sumo_configuration_raw_sha256": CONFIGURATION_SHA256,
        }
    )


def _evidence(
    index: int,
    *,
    seed_mutator: Callable[[dict[str, object]], None] | None = None,
    argv_mutator: Callable[[list[str]], None] | None = None,
) -> module.BaselineSeedArgvRepeatEvidence:
    seeds = _seed_specification(index)
    if seed_mutator is not None:
        seed_mutator(seeds)
    argv = _valid_argv(int(seeds["sumo_simulation_seed"]))
    if argv_mutator is not None:
        argv_mutator(argv)
    return module.BaselineSeedArgvRepeatEvidence(
        algorithmic_repeat_id=f"repeat-{index:03d}",
        algorithmic_repeat_index=index,
        random_seed_specification_raw=canonical_json_bytes(seeds),
        sumo_command_specification_raw=_command_raw(argv),
    )


def _build(
    repeat_evidence: tuple[module.BaselineSeedArgvRepeatEvidence, ...] | None = None,
) -> bytes:
    return module.build_diagnostic_seed_argv_binding_report(
        predecessor_registry_raw=PREDECESSOR_RAW,
        successor_registry_raw=SUCCESSOR_RAW,
        experiment_id="t2-baseline-calibration",
        scientific_replicate_id="unit-001",
        repeat_evidence=repeat_evidence or (_evidence(0), _evidence(1)),
    )


def _replace_pair(argv: list[str], flag: str, replacement: list[str]) -> None:
    index = argv.index(flag)
    argv[index : index + 2] = replacement


def test_successor_registry_is_canonical_exact_and_uses_five_distinct_domains() -> None:
    registry = module.validate_registry_pair(
        predecessor_registry_raw=PREDECESSOR_RAW,
        successor_registry_raw=SUCCESSOR_RAW,
    )

    assert canonical_json_bytes(json.loads(SUCCESSOR_RAW)) == SUCCESSOR_RAW
    assert hashlib.sha256(PREDECESSOR_RAW).hexdigest() == (module.PREDECESSOR_REGISTRY_RAW_SHA256)
    assert hashlib.sha256(SUCCESSOR_RAW).hexdigest() == module.SUCCESSOR_REGISTRY_RAW_SHA256
    assert registry["domains"] == [
        "controller_initialization",
        "incident_realization",
        "route_choice",
        "sumo_simulation",
        "traffic_demand",
    ]
    assert registry["field_domain_mapping"] == [
        binding.payload() for binding in module.FIELD_DOMAIN_BINDINGS
    ]
    assert len({row["registered_domain"] for row in registry["field_domain_mapping"]}) == 5


def test_registered_derivation_changes_only_controller_seed_across_repeats() -> None:
    first = _seed_specification(0)
    second = _seed_specification(1)

    assert first["schema_version"] == RANDOM_SEED_SPEC_SCHEMA_VERSION
    changed = {
        field
        for field in (
            "algorithmic_initialization_seed",
            "event_realization_seed",
            "route_choice_seed",
            "sumo_simulation_seed",
            "traffic_demand_seed",
        )
        if first[field] != second[field]
    }
    assert changed == {"algorithmic_initialization_seed"}
    assert len({first[field] for field in module.SEED_FIELD_NAMES}) == 5


def test_nominal_report_is_canonical_self_hashed_and_non_authorizing() -> None:
    raw = _build()
    report = module.verify_diagnostic_report_envelope(raw)

    assert canonical_json_bytes(json.loads(raw)) == raw
    assert report["diagnostic_binding_status"] == module.REPORT_STATUS
    assert report["argv_intent_verified"] is True
    assert report["configuration_random_state_verified"] is False
    assert report["original_inputs_replayed_verified"] is False
    assert report["sumo_startup_option_readback_verified"] is False
    assert report["runtime_closure_established"] is False
    assert report["t2_baseline_raw_replay_v0_5_authorization_changed"] is False
    assert report["authorization"] == {
        "argv_intent_can_authorize_execution": False,
        "diagnostic_only": True,
        "formal_scientific_use_authorized": False,
        "runtime_closure_claim_allowed": False,
    }
    assert report["remaining_runtime_blockers"] == list(module.UNRESOLVED_RUNTIME_BLOCKERS)
    assert report["records"][0]["argv_controlled_values"]["--device.rerouting.threads"] == "0"


@pytest.mark.parametrize(
    "forbidden_tokens",
    [
        ["--random"],
        ["--random", "false"],
        ["--random=true"],
        ["--load-state", "state.xml"],
        ["--load-state=state.xml"],
        ["+random"],
        ["+load-state", "state.xml"],
        ["+seed", "42"],
        ["--"],
        ["--help"],
        ["-?"],
        ["--version"],
        ["-V"],
        ["--save-configuration", "saved.sumocfg"],
        ["-C", "saved.sumocfg"],
        ["--save-template", "template.sumocfg"],
        ["--save-schema", "schema.xsd"],
    ],
)
def test_forbidden_random_and_load_state_forms_fail_closed(
    forbidden_tokens: list[str],
) -> None:
    def mutate(argv: list[str]) -> None:
        argv.extend(forbidden_tokens)

    with pytest.raises(
        module.BaselineRegisteredSeedArgvBindingV01Error,
        match="must not contain|forbidden option grammar|meta-exit",
    ):
        _build((_evidence(0), _evidence(1, argv_mutator=mutate)))


@pytest.mark.parametrize("mode", ["missing", "wrong", "duplicate", "equals"])
def test_seed_must_use_one_exact_two_token_registered_value(mode: str) -> None:
    def mutate(argv: list[str]) -> None:
        index = argv.index("--seed")
        if mode == "missing":
            del argv[index : index + 2]
        elif mode == "wrong":
            argv[index + 1] = str(int(argv[index + 1]) + 1)
        elif mode == "duplicate":
            argv.extend(("--seed", argv[index + 1]))
        else:
            argv[index : index + 2] = [f"--seed={argv[index + 1]}"]

    with pytest.raises(module.BaselineRegisteredSeedArgvBindingV01Error):
        _build((_evidence(0), _evidence(1, argv_mutator=mutate)))


@pytest.mark.parametrize("flag,expected", module.REQUIRED_STATIC_ARGV_PAIRS)
@pytest.mark.parametrize("mode", ["missing", "wrong", "duplicate", "equals"])
def test_each_thread_rng_and_routing_option_is_exactly_once(
    flag: str,
    expected: str,
    mode: str,
) -> None:
    def mutate(argv: list[str]) -> None:
        index = argv.index(flag)
        if mode == "missing":
            del argv[index : index + 2]
        elif mode == "wrong":
            argv[index + 1] = "2" if expected != "false" else "true"
        elif mode == "duplicate":
            argv.extend((flag, expected))
        else:
            argv[index : index + 2] = [f"{flag}={expected}"]

    with pytest.raises(module.BaselineRegisteredSeedArgvBindingV01Error):
        _build((_evidence(0), _evidence(1, argv_mutator=mutate)))


def test_noncanonical_seed_json_and_duplicate_keys_fail_closed() -> None:
    nominal = _evidence(0)
    pretty = json.dumps(_seed_specification(0), indent=2).encode() + b"\n"
    duplicate = b'{"algorithmic_initialization_seed":1,"algorithmic_initialization_seed":2}\n'
    for raw in (pretty, duplicate):
        changed = module.BaselineSeedArgvRepeatEvidence(
            algorithmic_repeat_id=nominal.algorithmic_repeat_id,
            algorithmic_repeat_index=nominal.algorithmic_repeat_index,
            random_seed_specification_raw=raw,
            sumo_command_specification_raw=nominal.sumo_command_specification_raw,
        )
        with pytest.raises(module.BaselineRegisteredSeedArgvBindingV01Error):
            _build((changed, _evidence(1)))


def test_mutated_registered_seed_field_fails_closed() -> None:
    def mutate(seeds: dict[str, object]) -> None:
        seeds["route_choice_seed"] = int(seeds["route_choice_seed"]) + 1

    with pytest.raises(
        module.BaselineRegisteredSeedArgvBindingV01Error,
        match="registered derivation",
    ):
        _build((_evidence(0), _evidence(1, seed_mutator=mutate)))


def test_algorithmic_repeats_cannot_change_any_command_token() -> None:
    def mutate(argv: list[str]) -> None:
        argv.extend(("--summary-output", "other-summary.xml"))

    with pytest.raises(
        module.BaselineRegisteredSeedArgvBindingV01Error,
        match="change the exact SUMO command",
    ):
        _build((_evidence(0), _evidence(1, argv_mutator=mutate)))


def test_repeat_family_must_be_ordered_unique_and_contain_multiple_repeats() -> None:
    with pytest.raises(module.BaselineRegisteredSeedArgvBindingV01Error):
        _build((_evidence(0),))
    with pytest.raises(module.BaselineRegisteredSeedArgvBindingV01Error):
        _build((_evidence(1), _evidence(0)))
    duplicate = module.BaselineSeedArgvRepeatEvidence(
        algorithmic_repeat_id="repeat-copy",
        algorithmic_repeat_index=0,
        random_seed_specification_raw=_evidence(0).random_seed_specification_raw,
        sumo_command_specification_raw=_evidence(0).sumo_command_specification_raw,
    )
    with pytest.raises(module.BaselineRegisteredSeedArgvBindingV01Error):
        _build((_evidence(0), duplicate))


def test_registry_byte_drift_fails_before_derivation() -> None:
    with pytest.raises(
        module.BaselineRegisteredSeedArgvBindingV01Error,
        match="predecessor seed-registry raw hash differs",
    ):
        module.validate_registry_pair(
            predecessor_registry_raw=PREDECESSOR_RAW + b" ",
            successor_registry_raw=SUCCESSOR_RAW,
        )
    with pytest.raises(
        module.BaselineRegisteredSeedArgvBindingV01Error,
        match="successor seed-registry raw hash differs",
    ):
        module.validate_registry_pair(
            predecessor_registry_raw=PREDECESSOR_RAW,
            successor_registry_raw=SUCCESSOR_RAW + b" ",
        )


@pytest.mark.parametrize(
    "path,value",
    [
        (("authorization", "diagnostic_only"), 1),
        (("argv_intent_verified",), 1),
        (("configuration_random_state_verified",), 0),
        (("original_inputs_replayed_verified",), 0),
        (("runtime_closure_established",), 0),
    ],
)
def test_report_envelope_rejects_bool_int_aliases(path: tuple[str, ...], value: int) -> None:
    report = json.loads(_build())
    target = report
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    del report["report_sha256"]
    report["report_sha256"] = hashlib.sha256(canonical_json_bytes(report)).hexdigest()

    with pytest.raises(
        module.BaselineRegisteredSeedArgvBindingV01Error,
        match="non-authorizing envelope differs",
    ):
        module.verify_diagnostic_report_envelope(canonical_json_bytes(report))


def test_report_envelope_rejects_re_signed_fixed_semantic_drift() -> None:
    report = json.loads(_build())
    report["successor_registry_raw_sha256"] = "0" * 64
    del report["report_sha256"]
    report["report_sha256"] = hashlib.sha256(canonical_json_bytes(report)).hexdigest()

    with pytest.raises(
        module.BaselineRegisteredSeedArgvBindingV01Error,
        match="non-authorizing envelope differs",
    ):
        module.verify_diagnostic_report_envelope(canonical_json_bytes(report))


def test_report_envelope_rejects_re_signed_three_repeat_controller_seed_reuse() -> None:
    report = json.loads(_build((_evidence(0), _evidence(1), _evidence(2))))
    second_seed = report["records"][1]["seed_field_bindings"]["algorithmic_initialization_seed"][
        "registered_seed"
    ]
    report["records"][2]["seed_field_bindings"]["algorithmic_initialization_seed"][
        "registered_seed"
    ] = second_seed
    reconstructed_seed_specification = {
        "schema_version": RANDOM_SEED_SPEC_SCHEMA_VERSION,
        **{
            field: binding["registered_seed"]
            for field, binding in report["records"][2]["seed_field_bindings"].items()
        },
    }
    report["records"][2]["random_seed_specification_raw_sha256"] = hashlib.sha256(
        canonical_json_bytes(reconstructed_seed_specification)
    ).hexdigest()
    del report["report_sha256"]
    report["report_sha256"] = hashlib.sha256(canonical_json_bytes(report)).hexdigest()

    with pytest.raises(
        module.BaselineRegisteredSeedArgvBindingV01Error,
        match="reuses a controller initialization seed",
    ):
        module.verify_diagnostic_report_envelope(canonical_json_bytes(report))


def test_report_envelope_rejects_re_signed_within_repeat_seed_collision() -> None:
    report = json.loads(_build())
    sumo_seed = report["records"][0]["seed_field_bindings"]["sumo_simulation_seed"][
        "registered_seed"
    ]
    report["records"][0]["seed_field_bindings"]["route_choice_seed"]["registered_seed"] = sumo_seed
    del report["report_sha256"]
    report["report_sha256"] = hashlib.sha256(canonical_json_bytes(report)).hexdigest()

    with pytest.raises(
        module.BaselineRegisteredSeedArgvBindingV01Error,
        match="within-repeat seed collision",
    ):
        module.verify_diagnostic_report_envelope(canonical_json_bytes(report))


def test_report_envelope_rejects_re_signed_seed_specification_hash_drift() -> None:
    report = json.loads(_build())
    report["records"][1]["random_seed_specification_raw_sha256"] = "0" * 64
    del report["report_sha256"]
    report["report_sha256"] = hashlib.sha256(canonical_json_bytes(report)).hexdigest()

    with pytest.raises(
        module.BaselineRegisteredSeedArgvBindingV01Error,
        match="random-seed raw hash differs",
    ):
        module.verify_diagnostic_report_envelope(canonical_json_bytes(report))


@pytest.mark.parametrize(
    "field",
    [
        "exact_sumo_cli_argv_sha256",
        "sumo_command_specification_raw_sha256",
        "sumo_configuration_raw_sha256",
    ],
)
def test_report_envelope_rejects_re_signed_cross_repeat_command_hash_drift(field: str) -> None:
    report = json.loads(_build())
    report["records"][1][field] = "0" * 64
    del report["report_sha256"]
    report["report_sha256"] = hashlib.sha256(canonical_json_bytes(report)).hexdigest()

    with pytest.raises(
        module.BaselineRegisteredSeedArgvBindingV01Error,
        match="repeats disagree",
    ):
        module.verify_diagnostic_report_envelope(canonical_json_bytes(report))


def test_report_self_hash_tamper_fails_closed() -> None:
    report = json.loads(_build())
    report["experiment_id"] = "different-experiment"

    with pytest.raises(
        module.BaselineRegisteredSeedArgvBindingV01Error,
        match="self-hash differs",
    ):
        module.verify_diagnostic_report_envelope(canonical_json_bytes(report))


def test_bool_seed_is_not_an_integer_seed() -> None:
    def mutate(seeds: dict[str, object]) -> None:
        seeds["traffic_demand_seed"] = True

    with pytest.raises(module.BaselineRegisteredSeedArgvBindingV01Error):
        _build((_evidence(0), _evidence(1, seed_mutator=mutate)))


def test_runtime_blockers_cannot_be_removed_by_a_valid_argv() -> None:
    report = module.verify_diagnostic_report_envelope(_build())

    assert report["argv_intent_verified"] is True
    assert "CONFIGURATION_RANDOM_STATE_UNVERIFIED" in report["remaining_runtime_blockers"]
    assert "SUMO_STARTUP_OPTION_READBACK_UNIMPLEMENTED" in report["remaining_runtime_blockers"]
    assert report["authorization"]["argv_intent_can_authorize_execution"] is False

from __future__ import annotations

import ast
import hashlib
import io
import json
import sys
from dataclasses import FrozenInstanceError
from enum import IntEnum
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from cascade_pinn.repro import machine_binding_preflight_v05 as preflight_module
from cascade_pinn.repro.machine_binding_preflight_v05 import (
    DEPLOYMENT_MAP_SCHEMA_VERSION,
    MAX_DEPLOYMENT_MAP_BYTES,
    NOT_RUN_EXIT_CODE,
    REPORT_SCHEMA_VERSION,
    MachineBindingPreflightV05Error,
    PreflightReport,
    canonical_report_bytes,
    resolve_host_alias,
)
from cascade_pinn.repro.machine_binding_wire_v05 import (
    MAX_ARTIFACT_BYTES,
    MAX_CANONICAL_JSON_AGGREGATE_NODES,
    MAX_CANONICAL_JSON_ARRAY_ITEMS,
    MAX_CANONICAL_JSON_DEPTH,
    MAX_CANONICAL_JSON_INTEGER_ABSOLUTE_VALUE,
    MAX_CANONICAL_JSON_OBJECT_MEMBERS,
    MAX_CANONICAL_JSON_STRING_UTF8_BYTES,
    MachineBindingWireV05Error,
)
from scripts.remote import machine_binding_preflight_v05 as cli

_PERSISTENT_BLOCKERS = {
    "EXTERNAL_TRUST_ROOT_UNAVAILABLE",
    "FINAL_MACHINE_BINDING_ENVELOPE_UNAVAILABLE",
    "FORMAL_SCIENTIFIC_EXECUTION_NOT_AUTHORIZED",
    "PHYSICAL_INSTANCE_BINDING_UNESTABLISHED",
    "PRODUCTION_WIRE_SCHEMA_REGISTRY_UNAVAILABLE",
    "SIGNED_ALLOCATION_LAUNCHER_LIFECYCLE_EVIDENCE_UNAVAILABLE",
    "V03_TRIPLET_REPLAY_NOT_PERFORMED",
}


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        + b"\n"
    )


def _physical_record(
    *,
    alias: str = "compute1",
    physical_id: str = "PI-COMPUTE1",
    role_kind: str = "COMPUTE_INSTANCE",
    runtime_id: str = "RV-CPU-PY311",
) -> dict[str, Any]:
    return {
        "alias": alias,
        "physical_instance_record_id": physical_id,
        "role_kind": role_kind,
        "runtime_variant_id": runtime_id,
        "target_kind": "PHYSICAL_INSTANCE",
    }


def _node_pool_record(*, alias: str = "hpc") -> dict[str, Any]:
    return {
        "alias": alias,
        "physical_instance_record_id": None,
        "role_kind": "COMPUTE_INSTANCE",
        "runtime_variant_id": None,
        "target_kind": "NODE_POOL",
    }


def _document(records: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "alias_records": [_physical_record()] if records is None else records,
        "contains_connection_material": False,
        "document_id": "DM-SYNTHETIC-TEST",
        "execution_status": "NOT_RUN",
        "research_authorized": False,
        "schema_version": DEPLOYMENT_MAP_SCHEMA_VERSION,
        "status": "NON_AUTHORITATIVE_NOT_RUN",
    }


def _raw(records: list[dict[str, Any]] | None = None) -> bytes:
    return _canonical(_document(records))


def _payload(report: object) -> dict[str, Any]:
    return json.loads(canonical_report_bytes(report))  # type: ignore[arg-type]


def _assert_fixed_non_authorizing(payload: dict[str, Any]) -> None:
    assert payload["execution_status"] == "NOT_RUN"
    assert payload["evidence_role"] == "NON_AUTHORITATIVE_LOCAL_PREFLIGHT_ONLY"
    assert payload["authorization"] == {
        "authorizes_pinn_training": False,
        "authorizes_remote_dispatch": False,
        "authorizes_scientific_inference": False,
        "authorizes_sumo_execution": False,
        "authorizes_traci_connection": False,
    }
    assert payload["claims"] == {
        "alias_preflight_is_machine_identity": False,
        "external_trust_established": False,
        "formal_machine_binding_admission": False,
        "formal_scientific_run_admission": False,
        "physical_instance_binding_established": False,
        "runtime_variant_binding_established": False,
    }
    assert all(
        type(value) is bool and value is False
        for section in (payload["authorization"], payload["claims"])
        for value in section.values()
    )
    assert _PERSISTENT_BLOCKERS.issubset(payload["reason_codes"])
    assert payload["reason_codes"] == sorted(set(payload["reason_codes"]))


def test_exact_canonical_map_resolves_only_one_local_mapping_record() -> None:
    raw = _raw()

    report = resolve_host_alias(raw, "compute1")
    payload = _payload(report)

    _assert_fixed_non_authorizing(payload)
    assert payload["status"] == ("LOCAL_STATIC_PREFLIGHT_STRUCTURALLY_VALID_NON_AUTHORIZING")
    assert payload["alias_resolution_status"] == (
        "UNIQUE_LOCAL_MAPPING_RECORD_RESOLVED_NONAUTHORIZING"
    )
    assert payload["declared_physical_instance_record_id"] == "PI-COMPUTE1"
    assert payload["declared_runtime_variant_id"] == "RV-CPU-PY311"
    assert "UNIQUE_LOCAL_MAPPING_RECORD_RESOLVED_NONAUTHORIZING" in payload["reason_codes"]
    assert payload["deployment_map_raw_sha256"] == hashlib.sha256(raw).hexdigest()


def test_resolution_uses_the_unified_wire_parser_once_without_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = _raw()
    original = preflight_module.parse_canonical_json_bytes
    observed: list[bytes] = []

    def spy(exact_raw: bytes) -> object:
        observed.append(exact_raw)
        return original(exact_raw)

    monkeypatch.setattr(preflight_module, "parse_canonical_json_bytes", spy)
    payload = _payload(preflight_module.resolve_host_alias(raw, "compute1"))
    assert observed == [raw]
    assert payload["alias_resolution_status"] == (
        "UNIQUE_LOCAL_MAPPING_RECORD_RESOLVED_NONAUTHORIZING"
    )

    def sentinel(_exact_raw: bytes) -> object:
        raise MachineBindingWireV05Error("SENTINEL_WIRE_FAILURE", "synthetic")

    monkeypatch.setattr(preflight_module, "parse_canonical_json_bytes", sentinel)
    failed = _payload(preflight_module.resolve_host_alias(raw, "compute1"))
    assert "DEPLOYMENT_MAP_INVALID" in failed["reason_codes"]
    assert failed["status"] == "NOT_RUN_FAIL_CLOSED_NON_AUTHORIZING"
    assert failed["execution_status"] == "NOT_RUN"
    assert failed["deployment_map_raw_sha256"] is None


def test_report_is_frozen_and_serializer_replays_exact_internal_type() -> None:
    report = resolve_host_alias(_raw(), "compute1")
    with pytest.raises(FrozenInstanceError):
        report.alias_reason_code = "FORMAL_SCIENTIFIC_EXECUTION_AUTHORIZED"  # type: ignore[misc]
    with pytest.raises(MachineBindingPreflightV05Error):
        canonical_report_bytes(report.payload())  # type: ignore[arg-type]

    detached = report.payload()
    detached["execution_status"] = "PASS"
    detached["authorization"]["authorizes_scientific_inference"] = True
    replayed = _payload(report)
    assert replayed["execution_status"] == "NOT_RUN"
    assert replayed["authorization"]["authorizes_scientific_inference"] is False


def test_fixed_policy_sources_and_allowlists_are_immutable() -> None:
    with pytest.raises(TypeError):
        preflight_module._FIXED_AUTHORIZATION_ITEMS[0] = (  # type: ignore[index]
            "authorizes_remote_dispatch",
            True,
        )
    with pytest.raises(TypeError):
        preflight_module._FIXED_CLAIM_ITEMS[0] = (  # type: ignore[index]
            "formal_machine_binding_admission",
            True,
        )
    for allowlist in (
        preflight_module._DEPLOYMENT_MAP_KEYS,
        preflight_module._ALIAS_RECORD_KEYS,
        preflight_module._TARGET_KINDS,
        preflight_module._ROLE_KINDS,
        preflight_module._UNRESOLVED_REASON_CODES,
    ):
        assert type(allowlist) is frozenset
        with pytest.raises(AttributeError):
            allowlist.add("FORGED")  # type: ignore[attr-defined]

    payload = _payload(resolve_host_alias(_raw(), "compute1"))
    assert all(value is False for value in payload["authorization"].values())
    assert all(value is False for value in payload["claims"].values())


class _IntegerEnum(IntEnum):
    ZERO = 0


class _DictSubclass(dict[str, object]):
    pass


class _PreflightReportSubclass(PreflightReport):
    pass


_UNINITIALIZED_REPORT_SUBCLASS = object.__new__(_PreflightReportSubclass)


@pytest.mark.parametrize(
    "forged",
    [
        0.0,
        (),
        _IntegerEnum.ZERO,
        _DictSubclass(status="LOCAL_STATIC_PREFLIGHT_STRUCTURALLY_VALID_NON_AUTHORIZING"),
        _UNINITIALIZED_REPORT_SUBCLASS,
    ],
)
def test_report_serializer_rejects_non_report_authority_shapes(forged: object) -> None:
    with pytest.raises(MachineBindingPreflightV05Error):
        canonical_report_bytes(forged)  # type: ignore[arg-type]


def test_report_serializer_revalidates_an_object_level_float_tamper() -> None:
    report = resolve_host_alias(_raw(), "compute1")
    object.__setattr__(report, "deployment_map_raw_sha256", 1.25)
    with pytest.raises(MachineBindingPreflightV05Error):
        canonical_report_bytes(report)


def test_public_report_constructor_is_disabled_for_all_caller_fields() -> None:
    with pytest.raises(TypeError):
        PreflightReport(
            deployment_map_raw_sha256=None,
            alias_resolution_status=True,  # type: ignore[arg-type]
            alias_reason_code="DEPLOYMENT_MAP_INVALID",
        )
    with pytest.raises(TypeError):
        PreflightReport(
            deployment_map_raw_sha256=None,
            alias_resolution_status="UNRESOLVED",
            alias_reason_code=_IntegerEnum.ZERO,  # type: ignore[arg-type]
        )
    with pytest.raises(TypeError):
        PreflightReport()


@pytest.mark.parametrize(
    ("records", "alias", "reason"),
    [
        ([_physical_record()], "compute2", "ALIAS_NOT_CONFIGURED"),
        ([_node_pool_record()], "hpc", "NODE_POOL_FORBIDDEN"),
        (
            [_physical_record(alias="edge1", role_kind="LOGIN_NODE")],
            "edge1",
            "NON_COMPUTE_ROLE_FORBIDDEN",
        ),
        (
            [_physical_record(alias="edge2", role_kind="JUMP_HOST")],
            "edge2",
            "NON_COMPUTE_ROLE_FORBIDDEN",
        ),
    ],
)
def test_fail_closed_alias_outcomes_remain_not_run(
    records: list[dict[str, Any]], alias: str, reason: str
) -> None:
    payload = _payload(resolve_host_alias(_raw(records), alias))
    assert payload["status"] == "NOT_RUN_FAIL_CLOSED_NON_AUTHORIZING"
    assert payload["alias_resolution_status"] == "UNRESOLVED"
    assert payload["declared_physical_instance_record_id"] is None
    assert payload["declared_runtime_variant_id"] is None
    assert reason in payload["reason_codes"]
    _assert_fixed_non_authorizing(payload)


@pytest.mark.parametrize(
    ("forbidden_record", "reason"),
    [
        (_node_pool_record(alias="hpc"), "NODE_POOL_FORBIDDEN"),
        (
            _physical_record(
                alias="edge1",
                physical_id="PI-EDGE1",
                role_kind="LOGIN_NODE",
            ),
            "NON_COMPUTE_ROLE_FORBIDDEN",
        ),
        (
            _physical_record(
                alias="edge2",
                physical_id="PI-EDGE2",
                role_kind="JUMP_HOST",
            ),
            "NON_COMPUTE_ROLE_FORBIDDEN",
        ),
    ],
)
def test_any_forbidden_record_invalidates_even_an_unrelated_compute_query(
    forbidden_record: dict[str, Any], reason: str
) -> None:
    payload = _payload(resolve_host_alias(_raw([_physical_record(), forbidden_record]), "compute1"))
    assert reason in payload["reason_codes"]
    assert payload["alias_resolution_status"] == "UNRESOLVED"
    assert payload["declared_physical_instance_record_id"] is None


def test_duplicate_alias_invalidates_the_whole_map_as_ambiguous() -> None:
    records = [
        _physical_record(),
        _physical_record(
            physical_id="PI-COMPUTE2",
            runtime_id="RV-CPU-PY312",
        ),
        _physical_record(alias="compute3", physical_id="PI-COMPUTE3"),
    ]
    for queried_alias in ("compute1", "compute3", "not-configured"):
        payload = _payload(resolve_host_alias(_raw(records), queried_alias))
        assert "ALIAS_AMBIGUOUS" in payload["reason_codes"]
        assert payload["alias_resolution_status"] == "UNRESOLVED"


def test_ascii_casefold_alias_collision_invalidates_the_whole_map() -> None:
    records = [
        _physical_record(alias="Compute1"),
        _physical_record(
            alias="compute1",
            physical_id="PI-COMPUTE2",
            runtime_id="RV-CPU-PY312",
        ),
    ]
    payload = _payload(resolve_host_alias(_raw(records), "Compute1"))
    assert "ALIAS_AMBIGUOUS" in payload["reason_codes"]
    assert payload["alias_resolution_status"] == "UNRESOLVED"


def test_declared_physical_instance_ids_are_globally_injective() -> None:
    records = [
        _physical_record(alias="compute1"),
        _physical_record(alias="compute2", runtime_id="RV-CPU-PY312"),
    ]
    payload = _payload(resolve_host_alias(_raw(records), "compute1"))
    assert "DEPLOYMENT_MAP_INVALID" in payload["reason_codes"]
    assert payload["alias_resolution_status"] == "UNRESOLVED"


def test_runtime_variant_id_may_be_reused_across_distinct_physical_instances() -> None:
    records = [
        _physical_record(alias="compute1"),
        _physical_record(alias="compute2", physical_id="PI-COMPUTE2"),
    ]
    payload = _payload(resolve_host_alias(_raw(records), "compute2"))
    assert payload["alias_resolution_status"] == (
        "UNIQUE_LOCAL_MAPPING_RECORD_RESOLVED_NONAUTHORIZING"
    )
    assert payload["declared_runtime_variant_id"] == "RV-CPU-PY311"


@pytest.mark.parametrize(
    "alias",
    [
        "*",
        "node[001-006]",
        "node001-node006",
        "cpu_pool",
        "login-node",
        "jump_host",
        "proxy-command",
        "Proxy_Jump",
        "include",
        "include-file",
        "MATCH",
        "match_all",
        "exec",
        "exec-path",
        "command-hook",
        "local-command",
        "remote_command",
        "forward-agent",
        "dynamic-forward",
        "set_env",
        "send-env",
        "control-master",
        "certificate-file",
        "account@endpoint",
        "host:22",
        "host.example",
        " spaced ",
        "",
    ],
)
def test_wildcard_pool_transport_and_ssh_directive_aliases_are_rejected(alias: str) -> None:
    payload = _payload(resolve_host_alias(_raw(), alias))
    assert "ALIAS_INVALID" in payload["reason_codes"]
    assert payload["alias_resolution_status"] == "UNRESOLVED"


@pytest.mark.parametrize(
    "field",
    [
        "Include",
        "Match",
        "ProxyCommand",
        "ControlMaster",
        "ForwardAgent",
        "SetEnv",
        "SendEnv",
        "endpoint",
        "account",
        "credential",
    ],
)
def test_unknown_connection_or_ssh_fields_fail_without_echo(field: str) -> None:
    value = _document()
    value[field] = f"synthetic-secret-{field}"
    payload_raw = canonical_report_bytes(resolve_host_alias(_canonical(value), "compute1"))

    payload = json.loads(payload_raw)
    assert "DEPLOYMENT_MAP_INVALID" in payload["reason_codes"]
    assert f"synthetic-secret-{field}".encode() not in payload_raw


@pytest.mark.parametrize(
    "invalid_raw",
    [
        b"",
        b"{}",
        b"{}\n\n",
        b"\xef\xbb\xbf{}\n",
        b"{\r\n}\r\n",
        _canonical({**_document(), "research_authorized": 0}),
        _canonical({**_document(), "contains_connection_material": 0}),
        _canonical({**_document(), "alias_records": 0.5}),
        _canonical({**_document(), "contains_connection_material": True}),
    ],
)
def test_noncanonical_or_wrong_typed_bytes_fail_closed(invalid_raw: bytes) -> None:
    payload = _payload(resolve_host_alias(invalid_raw, "compute1"))
    assert "DEPLOYMENT_MAP_INVALID" in payload["reason_codes"]
    assert payload["status"] == "NOT_RUN_FAIL_CLOSED_NON_AUTHORIZING"


def test_duplicate_json_keys_fail_closed() -> None:
    raw = _canonical(_document([]))
    duplicate = raw.replace(
        b'"alias_records":[]',
        b'"alias_records":[],"alias_records":[]',
        1,
    )
    assert (
        "DEPLOYMENT_MAP_INVALID"
        in _payload(resolve_host_alias(duplicate, "compute1"))["reason_codes"]
    )


@pytest.mark.parametrize("invalid", [bytearray(b"{}\n"), memoryview(b"{}\n"), {}, "{}\n"])
def test_public_resolution_accepts_only_exact_bytes(invalid: object) -> None:
    payload = _payload(resolve_host_alias(invalid, "compute1"))  # type: ignore[arg-type]
    assert "DEPLOYMENT_MAP_INVALID" in payload["reason_codes"]
    assert payload["deployment_map_raw_sha256"] is None


def test_bounded_iterative_tree_validation_rejects_deep_and_wide_json() -> None:
    deep: object = []
    for _ in range(18):
        deep = [deep]
    deep_payload = _payload(
        resolve_host_alias(_canonical({**_document(), "alias_records": deep}), "compute1")
    )
    assert "DEPLOYMENT_MAP_INVALID" in deep_payload["reason_codes"]

    wide = [None] * 8_300
    wide_payload = _payload(
        resolve_host_alias(_canonical({**_document(), "alias_records": wide}), "compute1")
    )
    assert "DEPLOYMENT_MAP_INVALID" in wide_payload["reason_codes"]


def test_node_pool_cannot_disguise_a_single_instance_binding() -> None:
    record = _node_pool_record()
    record["physical_instance_record_id"] = "PI-NODE001"
    record["runtime_variant_id"] = "RV-CPU-PY311"
    payload = _payload(resolve_host_alias(_raw([record]), "hpc"))
    assert "NODE_POOL_FORBIDDEN" in payload["reason_codes"]


def test_compute_record_requires_both_exact_declared_ids() -> None:
    for field in ("physical_instance_record_id", "runtime_variant_id"):
        record = _physical_record()
        record[field] = None
        payload = _payload(resolve_host_alias(_raw([record]), "compute1"))
        assert "DEPLOYMENT_MAP_INVALID" in payload["reason_codes"]


def test_invalid_alias_and_invalid_map_material_never_enter_report() -> None:
    value = _document()
    value["credential"] = "map-secret"
    report_raw = canonical_report_bytes(resolve_host_alias(_canonical(value), "account@endpoint"))
    assert b"map-secret" not in report_raw
    assert b"account@endpoint" not in report_raw


def test_canonical_report_has_one_terminal_lf() -> None:
    report_raw = canonical_report_bytes(resolve_host_alias(_raw(), "compute1"))
    assert report_raw.endswith(b"\n") and not report_raw.endswith(b"\n\n")
    assert _canonical(json.loads(report_raw)) == report_raw


def test_cli_reads_only_bounded_stdin_and_always_exits_not_run(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(_raw())))

    exit_code = cli.main(["--alias", "compute1"])
    payload = json.loads(capsys.readouterr().out)

    assert exit_code == NOT_RUN_EXIT_CODE
    assert payload["execution_status"] == "NOT_RUN"
    assert payload["status"] == ("LOCAL_STATIC_PREFLIGHT_STRUCTURALLY_VALID_NON_AUTHORIZING")
    _assert_fixed_non_authorizing(payload)


def test_cli_oversize_stdin_is_fixed_nonsecret_not_run(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    oversized = b"synthetic-secret" + b"x" * 1_048_577
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(oversized)))
    exit_code = cli.main(["--alias", "compute1"])
    raw = capsys.readouterr().out
    payload = json.loads(raw)

    assert exit_code == NOT_RUN_EXIT_CODE
    assert "DEPLOYMENT_MAP_INVALID" in payload["reason_codes"]
    assert payload["deployment_map_raw_sha256"] is None
    assert payload["status"] == "NOT_RUN_FAIL_CLOSED_NON_AUTHORIZING"
    assert "synthetic-secret" not in raw


def test_cli_empty_stdin_is_invalid_not_run(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(b"")))
    exit_code = cli.main(["--alias", "compute1"])
    payload = json.loads(capsys.readouterr().out)
    assert exit_code == NOT_RUN_EXIT_CODE
    assert "DEPLOYMENT_MAP_INVALID" in payload["reason_codes"]


class _SyntheticShortReadStream:
    def __init__(self, chunks: list[bytes]) -> None:
        self._chunks = iter(chunks)

    def read(self, _size: int = -1) -> bytes:
        return next(self._chunks, b"")


def test_cli_collects_short_reads_through_eof_before_parsing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    stream = _SyntheticShortReadStream([_raw(), b"trailing-invalid-bytes", b""])
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=stream))
    exit_code = cli.main(["--alias", "compute1"])
    payload = json.loads(capsys.readouterr().out)
    assert exit_code == NOT_RUN_EXIT_CODE
    assert "DEPLOYMENT_MAP_INVALID" in payload["reason_codes"]
    assert payload["alias_resolution_status"] == "UNRESOLVED"


def test_phase_one_has_no_process_connection_or_continuation_surface() -> None:
    forbidden_import_roots = {
        "asyncssh",
        "fabric",
        "hashlib",
        "json",
        "paramiko",
        "socket",
        "subprocess",
    }
    root = Path(__file__).parents[2]
    for module_path in (
        root / "src/cascade_pinn/repro/machine_binding_preflight_v05.py",
        root / "scripts/remote/machine_binding_preflight_v05.py",
    ):
        source = module_path.read_text(encoding="utf-8")
        assert "callback" not in source.lower()
        assert "--deployment-map" not in source
        tree = ast.parse(source)
        imported: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".", maxsplit=1)[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".", maxsplit=1)[0])
        assert imported.isdisjoint(forbidden_import_roots)

    cli_tree = ast.parse(
        (root / "scripts/remote/machine_binding_preflight_v05.py").read_text(encoding="utf-8")
    )
    option_strings = {
        argument.value
        for node in ast.walk(cli_tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "add_argument"
        for argument in node.args
        if isinstance(argument, ast.Constant) and type(argument.value) is str
    }
    assert option_strings == {"--alias"}


def test_report_and_wire_limits_match_the_phase_one_contract_exactly() -> None:
    root = Path(__file__).parents[2]
    contract = json.loads(
        (root / "configs/environments/t2_machine_binding_phase1_contract_v0.5.json").read_text(
            encoding="utf-8"
        )
    )
    policy = contract["report_policy"]
    assert REPORT_SCHEMA_VERSION == policy["diagnostic_schema_version"]
    assert set(_PERSISTENT_BLOCKERS) == set(policy["required_persistent_reason_codes"])

    valid = _payload(resolve_host_alias(_raw(), "compute1"))
    invalid = _payload(resolve_host_alias(_raw(), "missing"))
    assert valid["status"] == policy["structurally_valid_alias_status"]
    assert invalid["status"] == policy["invalid_input_or_missing_map_status"]
    assert valid["execution_status"] == invalid["execution_status"] == "NOT_RUN"

    admission = contract["admission_policy"]
    assert valid["authorization"] == {
        key: admission[key]
        for key in (
            "authorizes_pinn_training",
            "authorizes_remote_dispatch",
            "authorizes_scientific_inference",
            "authorizes_sumo_execution",
            "authorizes_traci_connection",
        )
    }
    assert valid["claims"] == {
        key: admission[key]
        for key in (
            "alias_preflight_is_machine_identity",
            "external_trust_established",
            "formal_machine_binding_admission",
            "formal_scientific_run_admission",
            "physical_instance_binding_established",
            "runtime_variant_binding_established",
        )
    }

    limits = contract["resource_limits"]
    assert MAX_DEPLOYMENT_MAP_BYTES == MAX_ARTIFACT_BYTES == limits["maximum_artifact_bytes"]
    assert (
        MAX_CANONICAL_JSON_AGGREGATE_NODES
        == (limits["maximum_canonical_json_aggregate_nodes_including_object_keys"])
    )
    assert (
        MAX_CANONICAL_JSON_ARRAY_ITEMS == (limits["maximum_canonical_json_array_items_per_array"])
    )
    assert MAX_CANONICAL_JSON_DEPTH == limits["maximum_canonical_json_depth"]
    assert (
        MAX_CANONICAL_JSON_INTEGER_ABSOLUTE_VALUE
        == (limits["maximum_canonical_json_integer_absolute_value"])
    )
    assert (
        MAX_CANONICAL_JSON_OBJECT_MEMBERS
        == (limits["maximum_canonical_json_object_members_per_object"])
    )
    assert (
        MAX_CANONICAL_JSON_STRING_UTF8_BYTES
        == (limits["maximum_canonical_json_string_or_key_utf8_bytes"])
    )

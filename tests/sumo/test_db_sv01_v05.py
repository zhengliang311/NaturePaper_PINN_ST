from __future__ import annotations

import ast
import base64
import copy
import hashlib
import json
import runpy
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import cascade_pinn.sumo.db_sv01_v05 as db


ROOT = Path(__file__).resolve().parents[2]
COLLECTOR_PATH = ROOT / "scripts" / "sumo" / "collect_server_db_sv01_v05.py"
OPERATOR_PATH = ROOT / "scripts" / "sumo" / "operator_server_db_sv01_v05.py"
COMMIT = "a" * 40
RUNTIME_RUN_ID = "rta-test-runtime"
DB_RUN_ID = "dbsv01-test-run"


def _text_record(text: str) -> dict[str, object]:
    raw = text.encode("utf-8")
    return {
        "byte_count": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "text": text,
    }


def _binary_record(raw: bytes) -> dict[str, object]:
    return {
        "base64": base64.b64encode(raw).decode("ascii"),
        "byte_count": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def _combined_stdout_record(
    *,
    owned_process_pid: int = 17,
    sumo_stdout: bytes = b"",
    retry_stdout: bytes = b"",
    retry_stderr: bytes = b"",
) -> dict[str, object]:
    diagnostics = db._canonical_json(
        {
            "connection_succeeded": True,
            "owned_process_pid": owned_process_pid,
            "proc_argument_bound": True,
            "retry_stderr": _binary_record(retry_stderr),
            "retry_stdout": _binary_record(retry_stdout),
            "schema_version": "T2-TRACI-CONNECT-DIAGNOSTICS-v0.1.0",
        }
    )
    combined = db._canonical_json(
        {
            "schema_version": "T2-SUMO-AND-TRACI-STDOUT-EVIDENCE-v0.1.0",
            "sumo_process_stdout": _binary_record(sumo_stdout),
            "traci_connect_diagnostics": _binary_record(diagnostics),
        }
    )
    return _text_record(combined.decode("utf-8"))


def _session(expected: dict[str, object], *, version: str = "1.25.0") -> dict[str, object]:
    vehicle_type = expected["vehicle_type"]
    assert type(vehicle_type) is dict
    route_records = expected["route_records"]
    assert type(route_records) is list
    float_rows = []
    for field, source in db._FLOAT_FIELDS:
        decimal = vehicle_type[source]
        assert type(decimal) is str
        float_hex = float(decimal).hex()
        float_rows.append(
            {
                "exact_binary64_match": True,
                "expected_decimal": decimal,
                "expected_float_hex": float_hex,
                "field": field,
                "returned_float_hex": float_hex,
            }
        )
    case_id = expected["case_id"]
    assert type(case_id) is str
    vehicle_ids = expected["vehicle_ids"]
    assert type(vehicle_ids) is list
    return {
        "case_id": case_id,
        "close_error_type": None,
        "collector_elapsed_monotonic_ns": 1,
        "command_options": [
            "-n",
            "/tmp/t2-db-sv01/sessions/original_two_corridor.net.xml",
            "-r",
            f"/tmp/t2-db-sv01/fixture/route_cases/{case_id}.rou.xml",
            *db._SESSION_OPTION_TAIL,
        ],
        "demand_route_bundle_sha256": expected["demand_route_bundle_sha256"],
        "native_load_and_observable_readback_pass": True,
        "observations": {
            "loaded_vehicle_ids": sorted(vehicle_ids),
            "loaded_vehicle_ids_exact_set_match": True,
            "no_departed_vehicles": True,
            "no_running_vehicles": True,
            "observed_departed_vehicle_ids": [],
            "observed_route_ids": sorted(db._ROUTE_IDS),
            "observed_running_vehicle_ids": [],
            "route_id_universe_exact_match": True,
            "route_readback": [
                {
                    "edge_ids": list(row["edge_ids"]),
                    "exact_edge_sequence_match": True,
                    "route_id": row["route_id"],
                }
                for row in route_records
            ],
            "simulation_time_after_getters_float_hex": "0x0.0p+0",
            "simulation_time_before_getters_float_hex": "0x0.0p+0",
            "simulation_time_remained_zero": True,
            "traci_api_version": 21,
            "traci_version_text": f"SUMO {version}",
            "vehicle_type": {
                "all_observable_binary64_values_match": True,
                "expected_type_id_observed_count": 1,
                "float_readback": float_rows,
                "observed_type_ids": ["DEFAULT_VEHTYPE", vehicle_type["type_id"]],
                "observed_vClass": vehicle_type["vClass"],
                "vClass_exact_match": True,
            },
        },
        "process_id": "pid-17-start-73",
        "process_return_code": 0,
        "route_xml_byte_count": expected["route_xml_byte_count"],
        "route_xml_sha256": expected["route_xml_sha256"],
        "stderr": _text_record(""),
        "stderr_exactly_empty": True,
        "stdout": _combined_stdout_record(),
        "traci_trace": _text_record("traci.getVersion()\n"),
        "traci_trace_has_no_step_or_move_call": True,
    }


def _fixture(monkeypatch: pytest.MonkeyPatch) -> db.DBSV01Fixture:
    verified = SimpleNamespace(
        role_id=db.REFERENCE_ROLE_ID,
        capture_id="cap-runtime-reference",
        capture_sequence=7,
    )
    monkeypatch.setattr(
        db,
        "_deployment_manifest",
        lambda _raw, *, source_commit: {"git_commit": source_commit, "run_id": RUNTIME_RUN_ID},
    )
    monkeypatch.setattr(db, "_runtime_receipt", lambda *_args, **_kwargs: verified)
    return db.build_db_sv01_fixture(
        b"runtime-receipt\n",
        b"runtime-deployment\n",
        source_commit=COMMIT,
        runtime_lock_raw=b"runtime-lock\n",
    )


def _runtime_value() -> dict[str, object]:
    return {
        "artifact_evidence": [
            {
                "component_id": "SUMO",
                "final_byte_count": 101,
                "final_sha256": "1" * 64,
                "realpath": "/srv/sumo-1.25/bin/sumo",
                "version_first_line": "Eclipse SUMO sumo 1.25.0",
            },
            {
                "component_id": "NETCONVERT",
                "final_byte_count": 102,
                "final_sha256": "2" * 64,
                "realpath": "/srv/sumo-1.25/bin/netconvert",
                "version_first_line": "Eclipse SUMO netconvert 1.25.0",
            },
            {
                "component_id": "PYTHON",
                "final_byte_count": 103,
                "final_sha256": "3" * 64,
                "realpath": "/srv/python/bin/python3.11",
                "version_first_line": "Python 3.11.15",
            },
        ],
        "import_evidence": [
            {
                "final_origin_byte_count": 104,
                "final_origin_realpath": "/srv/sumo-1.25/tools/traci/__init__.py",
                "final_origin_sha256": "4" * 64,
                "module": "traci",
            }
        ],
    }


def _netconvert_arguments() -> list[str]:
    result: list[str] = []
    for option, basename in db._NETCONVERT_OPTION_NAMES:
        root = "sessions" if option == "--output-file" else "fixture"
        result.extend((option, f"/tmp/t2-db-sv01/{root}/{basename}"))
    result.extend(db._NETCONVERT_OPTION_TAIL)
    return result


def _receipt(
    fixture: db.DBSV01Fixture,
    runtime_raw: bytes,
    deployment_raw: bytes,
) -> dict[str, object]:
    manifest = json.loads(fixture.files["fixture_manifest.json"])
    runtime_value = json.loads(runtime_raw)
    sumo = db._runtime_component_identity(runtime_value, "SUMO")
    netconvert = db._runtime_component_identity(runtime_value, "NETCONVERT")
    python = db._runtime_component_identity(runtime_value, "PYTHON")
    traci = db._runtime_import_identity(runtime_value, "traci")
    payload: dict[str, object] = {
        "collector": {
            "python": python,
            "source": db._controlled_collector_identity(),
            "traci_origin": traci,
        },
        "domain_scope": "road_transportation_network_only",
        "evidence_status": "SERVER_ZERO_STEP_CAPTURE",
        "fixture_binding": {
            "authority_projection_sha256": (
                db.demand_v05.FROZEN_AUTHORITY_PROJECTION_ARTIFACT_SHA256
            ),
            "contract_artifact_sha256": db.demand_v05.FROZEN_CONTRACT_ARTIFACT_SHA256,
            "fixture_manifest_sha256": fixture.manifest_sha256,
            "structural_contract_artifact_sha256": (
                db.demand_v05.FROZEN_STRUCTURAL_CONTRACT_ARTIFACT_SHA256
            ),
        },
        "gate_id": "DB-SV01",
        "gate_observation_status": "OBSERVED_PASS",
        "native_parse_scope": (
            "EXACT_ROUTE_XML_BYTES_NATIVE_FULL_LOAD_ROUTE_AND_SUPPORTED_TYPE_READBACK"
        ),
        "netconvert": {
            "arguments": _netconvert_arguments(),
            "compiled_network_byte_count": len(b"network\n"),
            "compiled_network_sha256": hashlib.sha256(b"network\n").hexdigest(),
            "compiled_network_utf8": "network\n",
            "return_code": 0,
            "stderr_sha256": hashlib.sha256(b"").hexdigest(),
            "stdout_sha256": hashlib.sha256(b"Success.\n").hexdigest(),
            "xml_validation": "local",
        },
        "non_observable_xml_fields": list(db._NON_OBSERVABLE),
        "research_execution_authorized": False,
        "role_id": db.REFERENCE_ROLE_ID,
        "run_id": DB_RUN_ID,
        "runtime_binding": {
            "capture_id": "cap-runtime-reference",
            "capture_sequence": 7,
            "deployment_manifest_sha256": hashlib.sha256(deployment_raw).hexdigest(),
            "netconvert": netconvert,
            "runtime_attestation_run_id": RUNTIME_RUN_ID,
            "runtime_receipt_sha256": hashlib.sha256(runtime_raw).hexdigest(),
            "sumo": sumo,
        },
        "schema_version": db.RECEIPT_SCHEMA_VERSION,
        "sessions": [_session(row) for row in manifest["cases"]],
        "source_commit": COMMIT,
        "traffic_safety": {
            "all_sessions_remained_at_time_zero": True,
            "execute_move_called": False,
            "session_count": 12,
            "simulation_step_called": False,
            "sumo_traffic_process_started": True,
            "traci_imported_in_collector_process": True,
        },
    }
    payload["receipt_sha256"] = hashlib.sha256(db._canonical_json(payload)).hexdigest()
    return payload


def _rehash(payload: dict[str, object]) -> bytes:
    payload.pop("receipt_sha256", None)
    payload["receipt_sha256"] = hashlib.sha256(db._canonical_json(payload)).hexdigest()
    return db._canonical_json(payload)


def test_sources_have_no_traffic_step_call_and_source_only_scope_is_exact() -> None:
    expected_source_only = (
        "vType.carFollowModel",
        "vType.numeric_XML_lexemes",
        "vehicle.type",
        "vehicle.route",
        "vehicle.depart",
        "vehicle.departLane",
        "vehicle.departPos",
        "vehicle.departSpeed",
        "vehicle.arrivalLane",
        "vehicle.arrivalPos",
        "vehicle.arrivalSpeed",
    )
    collector = runpy.run_path(str(COLLECTOR_PATH))
    assert collector["_NON_OBSERVABLE"] == expected_source_only
    assert db._NON_OBSERVABLE == expected_source_only
    assert len(db._CASE_SPECS) == 12
    assert {db.REFERENCE_ROLE_ID, db.COMPATIBILITY_ROLE_ID} == set(
        runpy.run_path(str(OPERATOR_PATH))["ROLE_SLOTS"]
    )

    tree = ast.parse(COLLECTOR_PATH.read_text(encoding="utf-8"))
    called_attributes = {
        node.func.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }
    assert "simulationStep" not in called_attributes
    assert "executeMove" not in called_attributes


def test_getter_receipt_includes_decimal_and_matches_contract_order() -> None:
    collector = runpy.run_path(str(COLLECTOR_PATH))
    row = collector["_getter_observation"](
        lambda _type_id: 1.5,
        "passenger_v1",
        "1.5",
        field="length",
    )
    assert row == {
        "exact_binary64_match": True,
        "expected_decimal": "1.5",
        "expected_float_hex": float("1.5").hex(),
        "field": "length",
        "returned_float_hex": float("1.5").hex(),
    }
    assert [field for field, _source, _getter in collector["_VTYPE_FLOAT_GETTERS"]] == [
        field for field, _source in db._FLOAT_FIELDS
    ]


@pytest.mark.parametrize(
    "raw",
    (
        b"Warning: generic warning\n",
        b"Deprecated: legacy option\n",
        b"Warning: Route 'LL_DIRECT' has a problem.\n",
        b"Error: route file rejected\n",
        b"Fatal: startup aborted\n",
        b"\n",
    ),
)
def test_collector_retains_nonempty_sumo_stderr_bytes_exactly(raw: bytes) -> None:
    collector = runpy.run_path(str(COLLECTOR_PATH))
    record = collector["_text_observation"](
        raw,
        name="SUMO stderr",
        maximum=collector["MAX_LOG_BYTES"],
    )
    assert record == {
        "byte_count": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "text": raw.decode("utf-8"),
    }


def test_exceptional_session_log_retention_is_binary_exact(tmp_path: Path) -> None:
    collector = runpy.run_path(str(COLLECTOR_PATH))
    case_id = "NOMINAL-26082701"
    stderr = b"\xffFatal: invalid UTF-8 diagnostic\n"
    stdout = b"startup context\x00\n"
    (tmp_path / f"{case_id}.sumo.stderr").write_bytes(stderr)
    (tmp_path / f"{case_id}.sumo.stdout").write_bytes(stdout)

    retained = collector["_failed_process_log_observations"](tmp_path, case_id)
    assert retained["retention_failures"] == {}
    for stream_name, raw in (("stderr", stderr), ("stdout", stdout)):
        record = retained["records"][stream_name]
        assert record["byte_count"] == len(raw)
        assert record["sha256"] == hashlib.sha256(raw).hexdigest()
        assert base64.b64decode(record["base64"], validate=True) == raw


def test_fixture_is_deterministic_and_exactly_twelve_cases(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = _fixture(monkeypatch)
    second = _fixture(monkeypatch)
    assert first.manifest_sha256 == second.manifest_sha256
    assert dict(first.files) == dict(second.files)
    assert len(first.files) == 19
    manifest = json.loads(first.files["fixture_manifest.json"])
    assert [(row["profile_id"], row["seed"]) for row in manifest["cases"]] == list(
        db._CASE_SPECS
    )
    assert len({row["route_xml_sha256"] for row in manifest["cases"]}) == 12
    with pytest.raises(TypeError):
        first.files["forbidden"] = b"mutation"  # type: ignore[index]


def test_session_verifier_is_strict_on_keys_types_cardinality_and_order() -> None:
    expected, _route_raw = db._case_record("NOMINAL", 26082701)
    valid = _session(expected)
    db._verify_session(valid, expected, expected_sumo_version="1.25.0")

    mutations = []
    extra_observation = copy.deepcopy(valid)
    extra_observation["observations"]["unexpected"] = True
    mutations.append(extra_observation)
    integer_boolean = copy.deepcopy(valid)
    integer_boolean["collector_elapsed_monotonic_ns"] = True
    mutations.append(integer_boolean)
    command_extension = copy.deepcopy(valid)
    command_extension["command_options"].extend(("--device.rerouting.probability", "1"))
    mutations.append(command_extension)
    duplicate_type = copy.deepcopy(valid)
    duplicate_type["observations"]["vehicle_type"]["observed_type_ids"].append(
        "passenger_v1"
    )
    mutations.append(duplicate_type)
    float_order = copy.deepcopy(valid)
    rows = float_order["observations"]["vehicle_type"]["float_readback"]
    rows[0], rows[1] = rows[1], rows[0]
    mutations.append(float_order)
    decimal_drift = copy.deepcopy(valid)
    decimal_drift["observations"]["vehicle_type"]["float_readback"][0][
        "expected_decimal"
    ] = "01.5"
    mutations.append(decimal_drift)
    wrong_version = copy.deepcopy(valid)
    wrong_version["observations"]["traci_version_text"] = "SUMO 1.18.0"
    mutations.append(wrong_version)

    for mutation in mutations:
        with pytest.raises(db.DBSV01Error):
            db._verify_session(
                mutation,
                expected,
                expected_sumo_version="1.25.0",
            )


def test_vehicle_type_expected_id_count_is_recomputed_and_default_is_allowed() -> None:
    expected, _route_raw = db._case_record("NOMINAL", 26082701)
    expected_type_id = expected["vehicle_type"]["type_id"]
    assert type(expected_type_id) is str

    without_default = _session(expected)
    without_default["observations"]["vehicle_type"]["observed_type_ids"] = [
        expected_type_id
    ]
    db._verify_session(
        without_default,
        expected,
        expected_sumo_version="1.25.0",
    )

    with_unique_default = copy.deepcopy(without_default)
    with_unique_default["observations"]["vehicle_type"]["observed_type_ids"] = sorted(
        ["DEFAULT_VEHTYPE", expected_type_id]
    )
    db._verify_session(
        with_unique_default,
        expected,
        expected_sumo_version="1.25.0",
    )

    mutations: list[dict[str, object]] = []
    missing = copy.deepcopy(without_default)
    missing["observations"]["vehicle_type"]["observed_type_ids"] = [
        "DEFAULT_VEHTYPE"
    ]
    missing["observations"]["vehicle_type"][
        "expected_type_id_observed_count"
    ] = 0
    mutations.append(missing)

    duplicated_expected = copy.deepcopy(with_unique_default)
    duplicated_expected["observations"]["vehicle_type"]["observed_type_ids"] = sorted(
        ["DEFAULT_VEHTYPE", expected_type_id, expected_type_id]
    )
    duplicated_expected["observations"]["vehicle_type"][
        "expected_type_id_observed_count"
    ] = 2
    mutations.append(duplicated_expected)

    duplicated_default = copy.deepcopy(with_unique_default)
    duplicated_default["observations"]["vehicle_type"]["observed_type_ids"] = sorted(
        ["DEFAULT_VEHTYPE", "DEFAULT_VEHTYPE", expected_type_id]
    )
    mutations.append(duplicated_default)

    forged_count = copy.deepcopy(with_unique_default)
    forged_count["observations"]["vehicle_type"][
        "expected_type_id_observed_count"
    ] = 2
    mutations.append(forged_count)

    boolean_count = copy.deepcopy(with_unique_default)
    boolean_count["observations"]["vehicle_type"][
        "expected_type_id_observed_count"
    ] = True
    mutations.append(boolean_count)

    for mutation in mutations:
        with pytest.raises(db.DBSV01Error):
            db._verify_session(
                mutation,
                expected,
                expected_sumo_version="1.25.0",
            )


@pytest.mark.parametrize(
    "stderr_text",
    (
        "Warning: generic warning\n",
        "Deprecated: legacy option\n",
        "Warning: Route 'LL_DIRECT' has a problem.\n",
        "Error: route file rejected\n",
        "Fatal: startup aborted\n",
        "\n",
    ),
)
def test_session_rejects_every_nonempty_sumo_stderr(stderr_text: str) -> None:
    expected, _route_raw = db._case_record("NOMINAL", 26082701)
    mutation = _session(expected)
    mutation["stderr"] = _text_record(stderr_text)
    with pytest.raises(db.DBSV01Error, match="stderr is not exactly empty"):
        db._verify_session(
            mutation,
            expected,
            expected_sumo_version="1.25.0",
        )

    false_flag = _session(expected)
    false_flag["stderr_exactly_empty"] = False
    with pytest.raises(db.DBSV01Error, match="stderr_exactly_empty"):
        db._verify_session(
            false_flag,
            expected,
            expected_sumo_version="1.25.0",
        )


def test_session_strictly_verifies_combined_stdout_and_owned_process_binding() -> None:
    expected, _route_raw = db._case_record("NOMINAL", 26082701)
    valid = _session(expected)
    valid["stdout"] = _combined_stdout_record(
        sumo_stdout=b"SUMO startup context\n",
        retry_stdout=b"Retrying in 0.1 seconds\n",
        retry_stderr=b"connect diagnostic\n",
    )
    db._verify_session(valid, expected, expected_sumo_version="1.25.0")

    def outer_of(session: dict[str, object]) -> dict[str, object]:
        stdout = session["stdout"]
        assert type(stdout) is dict and type(stdout["text"]) is str
        result = json.loads(stdout["text"])
        assert type(result) is dict
        return result

    def install_outer(
        session: dict[str, object], outer: dict[str, object]
    ) -> None:
        session["stdout"] = _text_record(db._canonical_json(outer).decode("utf-8"))

    def diagnostic_of(outer: dict[str, object]) -> dict[str, object]:
        observation = outer["traci_connect_diagnostics"]
        assert type(observation) is dict and type(observation["base64"]) is str
        result = json.loads(base64.b64decode(observation["base64"], validate=True))
        assert type(result) is dict
        return result

    def install_diagnostic(
        session: dict[str, object], diagnostic_raw: bytes
    ) -> None:
        outer = outer_of(session)
        outer["traci_connect_diagnostics"] = _binary_record(diagnostic_raw)
        install_outer(session, outer)

    mutations: list[tuple[str, dict[str, object]]] = []

    outer_extra = copy.deepcopy(valid)
    outer = outer_of(outer_extra)
    outer["unexpected"] = None
    install_outer(outer_extra, outer)
    mutations.append(("outer extra key", outer_extra))

    outer_missing = copy.deepcopy(valid)
    outer = outer_of(outer_missing)
    outer.pop("sumo_process_stdout")
    install_outer(outer_missing, outer)
    mutations.append(("outer missing key", outer_missing))

    outer_schema = copy.deepcopy(valid)
    outer = outer_of(outer_schema)
    outer["schema_version"] = "T2-SUMO-AND-TRACI-STDOUT-EVIDENCE-v0.1.1"
    install_outer(outer_schema, outer)
    mutations.append(("outer schema", outer_schema))

    sumo_extra = copy.deepcopy(valid)
    outer = outer_of(sumo_extra)
    sumo_observation = outer["sumo_process_stdout"]
    assert type(sumo_observation) is dict
    sumo_observation["unexpected"] = None
    install_outer(sumo_extra, outer)
    mutations.append(("SUMO stdout extra key", sumo_extra))

    sumo_noncanonical_base64 = copy.deepcopy(valid)
    outer = outer_of(sumo_noncanonical_base64)
    outer["sumo_process_stdout"] = _binary_record(b"f")
    sumo_observation = outer["sumo_process_stdout"]
    assert type(sumo_observation) is dict
    sumo_observation["base64"] = "Zh=="
    install_outer(sumo_noncanonical_base64, outer)
    mutations.append(("SUMO stdout noncanonical base64", sumo_noncanonical_base64))

    sumo_boolean_count = copy.deepcopy(valid)
    outer = outer_of(sumo_boolean_count)
    sumo_observation = outer["sumo_process_stdout"]
    assert type(sumo_observation) is dict
    sumo_observation["byte_count"] = True
    install_outer(sumo_boolean_count, outer)
    mutations.append(("SUMO stdout boolean count", sumo_boolean_count))

    sumo_wrong_sha = copy.deepcopy(valid)
    outer = outer_of(sumo_wrong_sha)
    sumo_observation = outer["sumo_process_stdout"]
    assert type(sumo_observation) is dict
    sumo_observation["sha256"] = "f" * 64
    install_outer(sumo_wrong_sha, outer)
    mutations.append(("SUMO stdout wrong SHA", sumo_wrong_sha))

    diagnostic_bad_base64 = copy.deepcopy(valid)
    outer = outer_of(diagnostic_bad_base64)
    diagnostic_observation = outer["traci_connect_diagnostics"]
    assert type(diagnostic_observation) is dict
    diagnostic_observation["base64"] = "***"
    install_outer(diagnostic_bad_base64, outer)
    mutations.append(("diagnostic invalid base64", diagnostic_bad_base64))

    diagnostic_noncanonical_json = copy.deepcopy(valid)
    outer = outer_of(diagnostic_noncanonical_json)
    diagnostic = diagnostic_of(outer)
    install_diagnostic(
        diagnostic_noncanonical_json,
        (json.dumps(diagnostic, sort_keys=True) + "\n").encode("utf-8"),
    )
    mutations.append(("diagnostic noncanonical JSON", diagnostic_noncanonical_json))

    inner_extra = copy.deepcopy(valid)
    outer = outer_of(inner_extra)
    diagnostic = diagnostic_of(outer)
    diagnostic["unexpected"] = None
    install_diagnostic(inner_extra, db._canonical_json(diagnostic))
    mutations.append(("diagnostic extra key", inner_extra))

    inner_missing = copy.deepcopy(valid)
    outer = outer_of(inner_missing)
    diagnostic = diagnostic_of(outer)
    diagnostic.pop("retry_stdout")
    install_diagnostic(inner_missing, db._canonical_json(diagnostic))
    mutations.append(("diagnostic missing key", inner_missing))

    inner_schema = copy.deepcopy(valid)
    outer = outer_of(inner_schema)
    diagnostic = diagnostic_of(outer)
    diagnostic["schema_version"] = "T2-TRACI-CONNECT-DIAGNOSTICS-v0.1.1"
    install_diagnostic(inner_schema, db._canonical_json(diagnostic))
    mutations.append(("diagnostic schema", inner_schema))

    for key, forged in (
        ("connection_succeeded", False),
        ("connection_succeeded", 1),
        ("proc_argument_bound", False),
        ("proc_argument_bound", 1),
        ("owned_process_pid", 18),
        ("owned_process_pid", True),
    ):
        mutation = copy.deepcopy(valid)
        outer = outer_of(mutation)
        diagnostic = diagnostic_of(outer)
        diagnostic[key] = forged
        install_diagnostic(mutation, db._canonical_json(diagnostic))
        mutations.append((f"diagnostic {key}={forged!r}", mutation))

    retry_extra = copy.deepcopy(valid)
    outer = outer_of(retry_extra)
    diagnostic = diagnostic_of(outer)
    retry_observation = diagnostic["retry_stdout"]
    assert type(retry_observation) is dict
    retry_observation["unexpected"] = None
    install_diagnostic(retry_extra, db._canonical_json(diagnostic))
    mutations.append(("retry stdout extra key", retry_extra))

    retry_invalid_base64 = copy.deepcopy(valid)
    outer = outer_of(retry_invalid_base64)
    diagnostic = diagnostic_of(outer)
    retry_observation = diagnostic["retry_stderr"]
    assert type(retry_observation) is dict
    retry_observation["base64"] = "***"
    install_diagnostic(retry_invalid_base64, db._canonical_json(diagnostic))
    mutations.append(("retry stderr invalid base64", retry_invalid_base64))

    retry_wrong_count = copy.deepcopy(valid)
    outer = outer_of(retry_wrong_count)
    diagnostic = diagnostic_of(outer)
    retry_observation = diagnostic["retry_stdout"]
    assert type(retry_observation) is dict
    retry_observation["byte_count"] = 0
    install_diagnostic(retry_wrong_count, db._canonical_json(diagnostic))
    mutations.append(("retry stdout wrong count", retry_wrong_count))

    retry_wrong_sha = copy.deepcopy(valid)
    outer = outer_of(retry_wrong_sha)
    diagnostic = diagnostic_of(outer)
    retry_observation = diagnostic["retry_stderr"]
    assert type(retry_observation) is dict
    retry_observation["sha256"] = "f" * 64
    install_diagnostic(retry_wrong_sha, db._canonical_json(diagnostic))
    mutations.append(("retry stderr wrong SHA", retry_wrong_sha))

    for forged_process_id in (
        "pid-017-start-73",
        "pid-17-start-073",
        "pid-18-start-73",
        True,
    ):
        mutation = copy.deepcopy(valid)
        mutation["process_id"] = forged_process_id
        mutations.append((f"process_id={forged_process_id!r}", mutation))

    for label, mutation in mutations:
        with pytest.raises(db.DBSV01Error) as raised:
            db._verify_session(
                mutation,
                expected,
                expected_sumo_version="1.25.0",
            )
        assert str(raised.value), label


def test_full_verifier_passes_valid_2x12_role_shape_and_rejects_mutations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = _fixture(monkeypatch)
    monkeypatch.setattr(db, "build_db_sv01_fixture", lambda *_args, **_kwargs: fixture)
    monkeypatch.setattr(db, "validate_compiled_network_xml", lambda *_args, **_kwargs: None)
    runtime = SimpleNamespace(
        role_id=db.REFERENCE_ROLE_ID,
        capture_id="cap-runtime-reference",
        capture_sequence=7,
    )
    monkeypatch.setattr(db, "_runtime_receipt", lambda *_args, **_kwargs: runtime)
    runtime_raw = db._canonical_json(_runtime_value())
    deployment_raw = b"runtime-deployment\n"
    payload = _receipt(fixture, runtime_raw, deployment_raw)
    verified = db.verify_db_sv01_observation_bytes(
        _rehash(copy.deepcopy(payload)),
        runtime_raw,
        deployment_raw,
        expected_run_id=DB_RUN_ID,
        source_commit=COMMIT,
        runtime_lock_raw=b"runtime-lock\n",
    )
    assert verified.status == "PASS"
    assert verified.research_execution_authorized is False

    replayed_run = copy.deepcopy(payload)
    replayed_run["run_id"] = "dbsv01-older-valid-run"
    with pytest.raises(db.DBSV01Error, match="identity/scope/status"):
        db.verify_db_sv01_observation_bytes(
            _rehash(replayed_run),
            runtime_raw,
            deployment_raw,
            expected_run_id=DB_RUN_ID,
            source_commit=COMMIT,
            runtime_lock_raw=b"runtime-lock\n",
        )

    mutations: list[dict[str, object]] = []
    source_scope = copy.deepcopy(payload)
    source_scope["non_observable_xml_fields"][0:2] = reversed(
        source_scope["non_observable_xml_fields"][0:2]
    )
    mutations.append(source_scope)
    eleven_sessions = copy.deepcopy(payload)
    eleven_sessions["sessions"].pop()
    eleven_sessions["traffic_safety"]["session_count"] = 11
    mutations.append(eleven_sessions)
    source_identity = copy.deepcopy(payload)
    source_identity["collector"]["source"]["sha256"] = "f" * 64
    mutations.append(source_identity)
    runtime_identity = copy.deepcopy(payload)
    runtime_identity["runtime_binding"]["sumo"]["sha256"] = "f" * 64
    mutations.append(runtime_identity)
    netconvert_option = copy.deepcopy(payload)
    netconvert_option["netconvert"]["arguments"][-1] = "never"
    mutations.append(netconvert_option)
    stepped_trace = copy.deepcopy(payload)
    stepped_trace["sessions"][0]["traci_trace"] = _text_record(
        "traci.simulationStep()\n"
    )
    mutations.append(stepped_trace)
    nonempty_stderr = copy.deepcopy(payload)
    nonempty_stderr["sessions"][0]["stderr"] = _text_record(
        "Warning: Route 'LL_DIRECT' has a problem.\n"
    )
    mutations.append(nonempty_stderr)
    for mutation in mutations:
        with pytest.raises(db.DBSV01Error):
            db.verify_db_sv01_observation_bytes(
                _rehash(mutation),
                runtime_raw,
                deployment_raw,
                expected_run_id=DB_RUN_ID,
                source_commit=COMMIT,
                runtime_lock_raw=b"runtime-lock\n",
            )


def test_pair_is_verifier_issued_exactly_two_roles_and_never_authorizes() -> None:
    with pytest.raises(TypeError, match="verifier-issued"):
        db.VerifiedDBSV01Pair(COMMIT, "1" * 64, "2" * 64)
    reference = db._issue_observation(
        artifact_sha256="1" * 64,
        fixture_manifest_sha256="3" * 64,
        role_id=db.REFERENCE_ROLE_ID,
        source_commit=COMMIT,
    )
    compatibility = db._issue_observation(
        artifact_sha256="2" * 64,
        fixture_manifest_sha256="4" * 64,
        role_id=db.COMPATIBILITY_ROLE_ID,
        source_commit=COMMIT,
    )
    paired = db.aggregate_db_sv01_pair(reference, compatibility)
    assert paired.status == "PASS"
    assert paired.research_execution_authorized is False
    assert json.loads(paired.canonical_json_bytes())["status"] == "PASS"

    cloned = db._issue_observation(
        artifact_sha256="1" * 64,
        fixture_manifest_sha256="5" * 64,
        role_id=db.COMPATIBILITY_ROLE_ID,
        source_commit=COMMIT,
    )
    with pytest.raises(db.DBSV01Error):
        db.aggregate_db_sv01_pair(reference, cloned)


def test_operator_plan_is_offline_and_execute_requires_isolation_and_state_rechecks() -> None:
    result = subprocess.run(
        [
            sys.executable,
            str(OPERATOR_PATH),
            "plan",
            "--runtime-run-dir",
            "unused-for-plan",
        ],
        check=False,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=30,
    )
    assert result.returncode == 0
    assert result.stderr == b""
    plan = json.loads(result.stdout)
    assert plan["network_connection_made"] is False
    assert plan["sumo_sessions_per_role"] == 12
    assert len(plan["required_roles"]) == 2

    source = OPERATOR_PATH.read_text(encoding="utf-8")
    execute = source[source.index("def execute(") : source.index("def _parser(")]
    assert execute.index("_require_isolated_operator()") < execute.index(
        "_load_ssh_policy("
    )
    assert execute.count("_revalidate_exact_state(") >= 4
    remote = source[
        source.index("def _remote_role(") : source.index("def _default_state_root(")
    ]
    assert remote.count("_revalidate_exact_state(") >= 6
    assert "post_execute_revalidation" in remote
    assert "pre_persistence_revalidation" in remote
    assert "def download(" in remote and "session = _scp(" in remote
    assert '"-B"' in remote and '"-S"' in remote


def test_exact_state_revalidation_rejects_high_water_or_inventory_drift() -> None:
    operator = runpy.run_path(str(OPERATOR_PATH))
    expected = {"high_water": 9, "inventory_sha256": "1" * 64}

    class RuntimeOperator:
        @staticmethod
        def _revalidate_state_authority(
            _repo: Path,
            _state_root: Path,
            _expected: dict[str, object],
        ) -> dict[str, object]:
            return {"high_water": 10, "inventory_sha256": "2" * 64}

    with pytest.raises(operator["OperatorError"], match="ledger changed"):
        operator["_revalidate_exact_state"](
            RuntimeOperator(),
            repo=ROOT,
            state_root=ROOT.parent,
            expected=expected,
        )


def test_runtime_inputs_bind_current_namespace_locator_and_exact_high_water(
    tmp_path: Path,
) -> None:
    operator = runpy.run_path(str(OPERATOR_PATH))
    state_root = tmp_path / "state"
    runtime_dir = state_root / "runs" / RUNTIME_RUN_ID
    receipts = runtime_dir / "receipts"
    receipts.mkdir(parents=True)
    deployment = {
        "bundle": {},
        "files": [],
        "git_commit": COMMIT,
        "operator_controlled_sources": [],
        "run_id": RUNTIME_RUN_ID,
        "schema_version": "T2-SUMO-RUNTIME-DEPLOYMENT-MANIFEST-v0.1.0",
    }
    deployment_raw = operator["_canonical_json"](deployment)
    (runtime_dir / "deployment_manifest.json").write_bytes(deployment_raw)
    runtime_bundle = b"canonical runtime source bundle\n"
    (runtime_dir / "source.tar").write_bytes(runtime_bundle)
    source_records = {"controlled": {"raw": b"commit bytes\n"}}
    current_policy_binding = {"binding": "current-v0.2"}
    policy_binding_raw = operator["_canonical_json"](current_policy_binding)
    policy_binding_sha = hashlib.sha256(policy_binding_raw).hexdigest()
    (runtime_dir / "policy_binding.json").write_bytes(policy_binding_raw)
    campaign = {
        "policy_binding_sha256": policy_binding_sha,
        "run_id": RUNTIME_RUN_ID,
    }
    (runtime_dir / "campaign.json").write_bytes(operator["_canonical_json"](campaign))
    roles = (
        db.REFERENCE_ROLE_ID,
        operator["SV05_CANDIDATE_ROLE_ID"],
        db.COMPATIBILITY_ROLE_ID,
    )
    captures = []
    for sequence, role in enumerate(roles, start=7):
        capture_id = f"cap-{sequence}"
        captures.append(
            {
                "capture_id": capture_id,
                "capture_sequence": sequence,
                "role_id": role,
            }
        )
        (receipts / f"{capture_id}.json").write_bytes(
            operator["_canonical_json"](
                {"capture_id": capture_id, "role_id": role}
            )
        )
    authority = {
        "genesis_high_water": 6,
        "genesis_inventory_sha256": "8" * 64,
        "high_water": 9,
        "inventory_sha256": "6" * 64,
        "fault_path_binding_sha256": "a" * 64,
        "head_path_binding_sha256": "b" * 64,
        "head_sha256": "c" * 64,
        "locator_path_binding_sha256": "d" * 64,
        "locator_sha256": "7" * 64,
        "lock_path_binding_sha256": "e" * 64,
        "marker_sha256": "9" * 64,
        "namespace_id": "t2-authoritative-runtime",
        "state_root_binding_sha256": "f" * 64,
        "tail_sha256": "0" * 64,
    }
    verification = {
        "deployment_manifest_sha256": hashlib.sha256(deployment_raw).hexdigest(),
        "domain_scope": "road_transportation_network_only",
        "git_commit": COMMIT,
        "policy_binding_sha256": policy_binding_sha,
        "research_authorized": False,
        "run_id": RUNTIME_RUN_ID,
        "schema_version": "T2-SUMO-RUNTIME-EXECUTION-RESULT-v0.2.0",
        "sequence_ledger_high_water": authority["high_water"],
        "sequence_ledger_inventory_sha256": authority["inventory_sha256"],
        "sequence_namespace_id": authority["namespace_id"],
        "state_fault_path_binding_sha256": authority["fault_path_binding_sha256"],
        "state_head_path_binding_sha256": authority["head_path_binding_sha256"],
        "state_head_sha256": authority["head_sha256"],
        "state_locator_path_binding_sha256": authority[
            "locator_path_binding_sha256"
        ],
        "state_locator_sha256": authority["locator_sha256"],
        "state_lock_path_binding_sha256": authority["lock_path_binding_sha256"],
        "state_root_binding_sha256": authority["state_root_binding_sha256"],
        "sv05": {
            "candidate_capture_id": captures[1]["capture_id"],
            "complete_runtime_byte_identity_claim": False,
            "gate_id": "T2-RUNTIME-SV05",
            "identity_scope": "SELECTED_ARTIFACT_AND_TREE_IDENTITY_ONLY",
            "is_authorization_capability": False,
            "reference_capture_id": captures[0]["capture_id"],
            "run_id": RUNTIME_RUN_ID,
            "status": "PASS",
        },
        "traffic_process_started": False,
    }
    verification_path = runtime_dir / "verification.json"
    verification_path.write_bytes(operator["_canonical_json"](verification))

    class RuntimeOperator:
        MANIFEST_SCHEMA_VERSION = "T2-SUMO-RUNTIME-DEPLOYMENT-MANIFEST-v0.1.0"
        EXECUTION_RESULT_SCHEMA_VERSION = "T2-SUMO-RUNTIME-EXECUTION-RESULT-v0.2.0"

        @staticmethod
        def _bundle_bytes(records: dict[str, object]) -> bytes:
            assert records == source_records
            return runtime_bundle

        @staticmethod
        def _deployment_manifest(
            observed_commit: str,
            observed_run_id: str,
            records: dict[str, object],
            bundle: bytes,
        ) -> dict[str, object]:
            assert observed_commit == COMMIT
            assert observed_run_id == RUNTIME_RUN_ID
            assert records == source_records
            assert bundle == runtime_bundle
            return deployment

        @staticmethod
        def _validate_recovery_policy_binding(
            stored_raw: bytes,
            stored: dict[str, object],
            observed_campaign: dict[str, object],
            current: dict[str, object],
        ) -> str:
            assert stored_raw == policy_binding_raw
            assert stored == current == current_policy_binding
            assert observed_campaign == campaign
            return policy_binding_sha

        @staticmethod
        def _validate_campaign_and_ledger(*_args: object, **_kwargs: object) -> object:
            return captures

        @staticmethod
        def _revalidate_state_authority(
            _repo: Path,
            _state_root: Path,
            _expected: dict[str, object],
        ) -> dict[str, object]:
            return dict(authority)

    class RuntimeModule:
        @staticmethod
        def verify_server_runtime_attestation_bytes(
            _lock: bytes,
            raw: bytes,
        ) -> object:
            value = json.loads(raw)
            row = next(item for item in captures if item["role_id"] == value["role_id"])
            return SimpleNamespace(
                capture_id=row["capture_id"],
                capture_sequence=row["capture_sequence"],
                is_server_capture=True,
                role_id=row["role_id"],
                run_id=RUNTIME_RUN_ID,
            )

    kwargs = {
        "commit": COMMIT,
        "repo": ROOT,
        "runtime_lock_raw": b"lock\n",
        "runtime_module": RuntimeModule(),
        "runtime_operator": RuntimeOperator(),
        "current_policy_binding": current_policy_binding,
        "state_authority": authority,
        "state_root": state_root,
        "source_records": source_records,
    }
    _deployment, selected = operator["_runtime_inputs"](runtime_dir, **kwargs)
    assert set(selected) == {db.REFERENCE_ROLE_ID, db.COMPATIBILITY_ROLE_ID}

    for field, mutation in (
        ("sequence_ledger_high_water", 10),
        ("sequence_ledger_inventory_sha256", "8" * 64),
        ("sequence_namespace_id", "t2-replacement-runtime"),
        ("state_fault_path_binding_sha256", "1" * 64),
        ("state_head_path_binding_sha256", "2" * 64),
        ("state_head_sha256", "3" * 64),
        ("state_locator_path_binding_sha256", "4" * 64),
        ("state_locator_sha256", "9" * 64),
        ("state_lock_path_binding_sha256", "5" * 64),
        ("state_root_binding_sha256", "0" * 64),
    ):
        changed = dict(verification)
        changed[field] = mutation
        verification_path.write_bytes(operator["_canonical_json"](changed))
        with pytest.raises(operator["OperatorError"], match="not bound"):
            operator["_runtime_inputs"](runtime_dir, **kwargs)
    verification_path.write_bytes(operator["_canonical_json"](verification))

    copied = tmp_path / "copied-run"
    copied.mkdir()
    with pytest.raises(operator["OperatorError"], match="outside"):
        operator["_runtime_inputs"](copied, **kwargs)

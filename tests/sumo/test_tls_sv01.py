from __future__ import annotations

import inspect
import json
from dataclasses import dataclass, replace
from pathlib import Path

import pytest

import cascade_pinn.sumo.tls_sv01 as module
from cascade_pinn.sumo.tls_sv01 import (
    CONNECTION_RECEIPT_SCHEMA_VERSION,
    FROZEN_LAUNCH_CONTRACT_BYTES,
    LAUNCH_RECEIPT_SCHEMA_VERSION,
    PHASE_DURATIONS_MS,
    PHASE_NAMES,
    PHASE_STATES,
    PROGRAM_IDS,
    SUCCESS_CALL_COUNT,
    SUCCESS_TRACE_RECORD_COUNT,
    TLS_IDS,
    TLSSV01Error,
    TLSSV01SessionInputs,
    canonical_json_bytes,
    collect_tls_sv01_session,
    verify_tls_sv01_environment_matrix,
    verify_tls_sv01_pair,
)

ROLE = "GPU1_ISOLATED_SUMO_1_25_REFERENCE"
RUNTIME_LOCK_RAW = b"runtime-lock-authority\n"
RUNTIME_ATTESTATION_RAW = b"runtime-attestation-authority\n"
EMPTY_ROUTE_RAW = b'<?xml version="1.0" encoding="UTF-8"?>\n<routes/>\n'


class _VerifiedRuntime:
    is_server_capture = True
    role_id = ROLE
    capture_id = "runtime-capture-sequence-4"
    gate_statuses = tuple((gate_id, "PASS") for gate_id in module.REQUIRED_RUNTIME_GATES)


@pytest.fixture(autouse=True)
def _runtime_authority(monkeypatch: pytest.MonkeyPatch) -> None:
    def verify(lock_raw: bytes, attestation_raw: bytes) -> _VerifiedRuntime:
        assert lock_raw == RUNTIME_LOCK_RAW
        assert attestation_raw == RUNTIME_ATTESTATION_RAW
        return _VerifiedRuntime()

    monkeypatch.setattr(module, "verify_server_runtime_attestation_bytes", verify)


def _compiled_network(*, mutate: tuple[str, str] | None = None) -> bytes:
    rows = ['<?xml version="1.0" encoding="UTF-8"?>', '<net version="1.20">']
    offsets = {
        "OFFSET_0": {tls_id: 0 for tls_id in TLS_IDS},
        "OFFSET_STAGGERED": {"U1": 0, "L1": 15, "U2": 30, "L2": 45},
    }
    for tls_id in TLS_IDS:
        for program_id in PROGRAM_IDS:
            rows.append(
                f'<tlLogic id="{tls_id}" programID="{program_id}" type="static" '
                f'offset="{offsets[program_id][tls_id]}">'
            )
            for duration, state, name in zip(
                PHASE_DURATIONS_MS, PHASE_STATES, PHASE_NAMES, strict=True
            ):
                duration_text = str(duration // 1000)
                attributes = f'duration="{duration_text}" state="{state}" name="{name}"'
                if mutate == (tls_id, program_id) and name == "CORRIDOR_GREEN":
                    attributes += ' minDur="1"'
                rows.append(f"<phase {attributes}/>")
            rows.append("</tlLogic>")
    rows.append("</net>")
    return ("\n".join(rows) + "\n").encode()


@dataclass
class _Phase:
    duration: float
    state: str
    name: str
    next: tuple[int, ...] = ()


@dataclass
class _Logic:
    programID: str
    type: int
    currentPhaseIndex: int
    phases: list[_Phase]
    subParameter: dict[str, str]


EXPECTED = {
    "OFFSET_0": {
        "U1": (0, "GGr", 28.0),
        "L1": (0, "GGr", 28.0),
        "U2": (0, "GGr", 28.0),
        "L2": (0, "GGr", 28.0),
    },
    "OFFSET_STAGGERED": {
        "U1": (0, "GGr", 28.0),
        "L1": (3, "rrG", 10.0),
        "U2": (1, "yyr", 1.0),
        "L2": (0, "GGr", 13.0),
    },
}


def _all_logics(tls_id: str) -> tuple[_Logic, ...]:
    phases = [
        _Phase(duration / 1000.0, state, name)
        for duration, state, name in zip(PHASE_DURATIONS_MS, PHASE_STATES, PHASE_NAMES, strict=True)
    ]
    return tuple(
        _Logic(program_id, 0, EXPECTED[program_id][tls_id][0], list(phases), {})
        for program_id in PROGRAM_IDS
    )


class _Port:
    def __init__(self, selected_program_id: str) -> None:
        self.selected_program_id = selected_program_id
        self.active = "OFFSET_0"
        self.calls: list[tuple[object, ...]] = []
        self.closed = False
        self.time_values: list[float] = [0.0, 0.0]
        self.overrides: dict[tuple[str, str], object] = {}
        self.raise_on: tuple[str, str] | None = None

    def get_time(self) -> float:
        self.calls.append(("simulation.getTime",))
        return self.time_values.pop(0)

    def get_tls_ids(self) -> tuple[str, ...]:
        self.calls.append(("trafficlight.getIDList",))
        value = self.overrides.get(("tls_ids", "*"), TLS_IDS)
        return value  # type: ignore[return-value]

    def get_all_program_logics(self, tls_id: str) -> object:
        self.calls.append(("trafficlight.getAllProgramLogics", tls_id))
        if self.raise_on == ("logics", tls_id):
            raise RuntimeError("synthetic live getter failure")
        return self.overrides.get(("logics", tls_id), _all_logics(tls_id))

    def set_program(self, tls_id: str, program_id: str) -> None:
        self.calls.append(("trafficlight.setProgram", tls_id, program_id))
        self.active = program_id
        return self.overrides.get(("setter", tls_id))  # type: ignore[return-value]

    def get_program(self, tls_id: str) -> str:
        self.calls.append(("trafficlight.getProgram", tls_id))
        return self.overrides.get(("program", tls_id), self.active)  # type: ignore[return-value]

    def get_phase(self, tls_id: str) -> int:
        self.calls.append(("trafficlight.getPhase", tls_id))
        return self.overrides.get(
            ("phase", tls_id), EXPECTED[self.selected_program_id][tls_id][0]
        )  # type: ignore[return-value]

    def get_state(self, tls_id: str) -> str:
        self.calls.append(("trafficlight.getRedYellowGreenState", tls_id))
        return self.overrides.get(
            ("state", tls_id), EXPECTED[self.selected_program_id][tls_id][1]
        )  # type: ignore[return-value]

    def get_next_switch(self, tls_id: str) -> float:
        self.calls.append(("trafficlight.getNextSwitch", tls_id))
        return self.overrides.get(
            ("next_switch", tls_id), EXPECTED[self.selected_program_id][tls_id][2]
        )  # type: ignore[return-value]

    def close(self) -> None:
        self.calls.append(("traci.close",))
        self.closed = True
        return self.overrides.get(("close", "*"))  # type: ignore[return-value]


def _receipts(
    *,
    program_id: str,
    arm_id: str,
    run_id: str,
    pair_id: str,
    nonce: str,
    network_raw: bytes,
    launch_raw_override: bytes | None = None,
    connection_raw_override: bytes | None = None,
) -> tuple[bytes, bytes]:
    del program_id
    launch = canonical_json_bytes(
        {
            "arm_id": arm_id,
            "compiled_network_sha256": module._sha256(network_raw),
            "domain_scope": module.DOMAIN_SCOPE,
            "empty_route_sha256": module._sha256(EMPTY_ROUTE_RAW),
            "environment_role_id": ROLE,
            "launch_contract_sha256": module.FROZEN_LAUNCH_CONTRACT_SHA256,
            "launch_id": f"launch-{nonce}",
            "process_id": f"process-{nonce}",
            "run_id": run_id,
            "runtime_attestation_sha256": module._sha256(RUNTIME_ATTESTATION_RAW),
            "scenario_pair_id": pair_id,
            "schema_version": LAUNCH_RECEIPT_SCHEMA_VERSION,
            "traffic_process_started": True,
        }
    )
    connection = canonical_json_bytes(
        {
            "arm_id": arm_id,
            "capture_id": f"capture-{nonce}",
            "connection_id": f"connection-{nonce}",
            "domain_scope": module.DOMAIN_SCOPE,
            "environment_role_id": ROLE,
            "exclusive_single_client": True,
            "launch_id": f"launch-{nonce}",
            "process_id": f"process-{nonce}",
            "run_id": run_id,
            "scenario_pair_id": pair_id,
            "schema_version": CONNECTION_RECEIPT_SCHEMA_VERSION,
            "session_id": f"session-{nonce}",
            "simulation_step_called": False,
            "traci_connected": True,
            "traci_load_called": False,
        }
    )
    return launch_raw_override or launch, connection_raw_override or connection


def _inputs(
    *,
    program_id: str = "OFFSET_STAGGERED",
    arm_id: str = "EVENT",
    run_id: str = "run-event",
    pair_id: str | None = None,
    nonce: str = "event",
    network_raw: bytes | None = None,
    launch_contract_raw: bytes = FROZEN_LAUNCH_CONTRACT_BYTES,
    launch_raw_override: bytes | None = None,
    connection_raw_override: bytes | None = None,
) -> TLSSV01SessionInputs:
    network = network_raw or _compiled_network()
    pair = pair_id or f"pair-{program_id.lower().replace('_', '-')}"
    launch, connection = _receipts(
        program_id=program_id,
        arm_id=arm_id,
        run_id=run_id,
        pair_id=pair,
        nonce=nonce,
        network_raw=network,
        launch_raw_override=launch_raw_override,
        connection_raw_override=connection_raw_override,
    )
    return TLSSV01SessionInputs(
        ROLE,
        pair,
        arm_id,
        run_id,
        program_id,
        RUNTIME_LOCK_RAW,
        RUNTIME_ATTESTATION_RAW,
        network,
        EMPTY_ROUTE_RAW,
        launch_contract_raw,
        launch,
        connection,
    )


def _collect(
    root: Path,
    *,
    program_id: str = "OFFSET_STAGGERED",
    arm_id: str = "EVENT",
    run_id: str = "run-event",
    pair_id: str | None = None,
    nonce: str = "event",
    port: _Port | None = None,
    inputs: TLSSV01SessionInputs | None = None,
):
    selected_port = port or _Port(program_id)
    selected_inputs = inputs or _inputs(
        program_id=program_id,
        arm_id=arm_id,
        run_id=run_id,
        pair_id=pair_id,
        nonce=nonce,
    )
    evidence = collect_tls_sv01_session(
        selected_port,
        inputs=selected_inputs,
        session_directory=root / run_id,
    )
    return evidence, selected_port


@pytest.mark.parametrize("program_id", PROGRAM_IDS)
def test_zero_step_server_sequence_exactly_reads_both_programs_and_selected_state(
    tmp_path: Path, program_id: str
) -> None:
    evidence, port = _collect(tmp_path, program_id=program_id)
    payload = json.loads(evidence.artifact_bytes)
    assert evidence.gate_status == "PASS"
    assert evidence.research_execution_authorized is False
    assert evidence.first_step_action == "HOLD"
    assert port.closed is True
    assert len(port.calls) == SUCCESS_CALL_COUNT == 28
    assert len(evidence.trace_bytes.splitlines()) == SUCCESS_TRACE_RECORD_COUNT == 56
    assert not any(call[0] in {"simulationStep", "traci.load"} for call in port.calls)
    assert port.calls[:2] == [
        ("simulation.getTime",),
        ("trafficlight.getIDList",),
    ]
    assert port.calls[-2:] == [("simulation.getTime",), ("traci.close",)]
    assert payload["research_execution_authorized"] is False
    assert payload["first_step_action"] == "HOLD"
    physical = json.loads(evidence.physical_preimage_bytes)
    assert len(physical["compiled_tls_definition"]["program_records"]) == 8
    assert len(physical["live_tls_definitions"]) == 8
    assert [
        (row["tls_id"], row["phase_index"], row["state"], row["next_switch_ms"])
        for row in physical["selected_program_readbacks"]
    ] == [
        (tls_id, *EXPECTED[program_id][tls_id][:2], int(EXPECTED[program_id][tls_id][2] * 1000))
        for tls_id in TLS_IDS
    ]


def test_event_no_event_raw_receipts_are_distinct_but_physical_preimage_is_equal(
    tmp_path: Path,
) -> None:
    pair_id = "pair-staggered"
    event, _ = _collect(
        tmp_path,
        program_id="OFFSET_STAGGERED",
        arm_id="EVENT",
        run_id="run-event",
        pair_id=pair_id,
        nonce="event",
    )
    no_event, _ = _collect(
        tmp_path,
        program_id="OFFSET_STAGGERED",
        arm_id="NO_EVENT",
        run_id="run-no-event",
        pair_id=pair_id,
        nonce="no-event",
    )
    assert event.launch_receipt_raw != no_event.launch_receipt_raw
    assert event.connection_receipt_raw != no_event.connection_receipt_raw
    assert event.artifact_bytes != no_event.artifact_bytes
    assert event.trace_bytes != no_event.trace_bytes
    assert event.physical_preimage_bytes == no_event.physical_preimage_bytes
    decision = verify_tls_sv01_pair(event, no_event)
    assert decision.gate_status == "PASS"
    assert decision.research_execution_authorized is False
    assert decision.first_step_action == "HOLD"


def test_environment_matrix_requires_two_programs_times_two_independent_arms(
    tmp_path: Path,
) -> None:
    evidences = []
    ordinal = 0
    for program_id in PROGRAM_IDS:
        pair_id = f"pair-{program_id.lower().replace('_', '-')}"
        for arm_id in ("EVENT", "NO_EVENT"):
            ordinal += 1
            run_id = f"run-{ordinal}"
            evidence, _ = _collect(
                tmp_path,
                program_id=program_id,
                arm_id=arm_id,
                run_id=run_id,
                pair_id=pair_id,
                nonce=f"cell-{ordinal}",
            )
            evidences.append(evidence)
    decision = verify_tls_sv01_environment_matrix(tuple(reversed(evidences)))
    assert decision.gate_status == "PASS"
    assert len(decision.pair_decisions) == 2
    assert decision.research_execution_authorized is False


@pytest.mark.parametrize("time_values", [[-0.0, 0.0], [0.0, -0.0], [0.0, 0.001]])
def test_time_must_remain_exact_positive_binary64_zero_and_failure_is_durable(
    tmp_path: Path, time_values: list[float]
) -> None:
    port = _Port("OFFSET_STAGGERED")
    port.time_values = list(time_values)
    evidence, port = _collect(tmp_path, port=port)
    assert evidence.gate_status == "FAIL"
    assert evidence.physical_preimage_bytes is None
    assert evidence.research_execution_authorized is False
    assert port.closed is True
    assert (tmp_path / "run-event" / "tls_sv01_trace.jsonl").read_bytes() == evidence.trace_bytes
    assert (
        tmp_path / "run-event" / "tls_sv01_session.json"
    ).read_bytes() == evidence.artifact_bytes


@pytest.mark.parametrize(
    "field,value",
    [
        ("tls_ids", ("U1", "L1", "U2")),
        ("tls_ids", ("U1", "L1", "U2", "L2", "X")),
        ("setter", False),
        ("program", "OFFSET_0"),
        ("phase", False),
        ("phase", 0.0),
        ("state", "GGG"),
        ("next_switch", 1),
        ("next_switch", 2.0),
    ],
)
def test_live_readback_counterexamples_fail_closed(
    tmp_path: Path, field: str, value: object
) -> None:
    port = _Port("OFFSET_STAGGERED")
    key = (field, "*" if field == "tls_ids" else "U2")
    port.overrides[key] = value
    evidence, port = _collect(tmp_path, port=port)
    assert evidence.gate_status == "FAIL"
    assert evidence.research_execution_authorized is False
    assert port.closed is True


def test_complete_live_logic_missing_extra_or_changed_definition_fails(tmp_path: Path) -> None:
    cases: list[object] = []
    missing = list(_all_logics("U1"))
    missing.pop()
    cases.append(tuple(missing))
    duplicate = list(_all_logics("U1"))
    duplicate[1] = duplicate[0]
    cases.append(tuple(duplicate))
    wrong_type = list(_all_logics("U1"))
    wrong_type[0] = replace(wrong_type[0], type=1)
    cases.append(tuple(wrong_type))
    wrong_duration = list(_all_logics("U1"))
    changed_phases = list(wrong_duration[0].phases)
    changed_phases[0] = replace(changed_phases[0], duration=27.0)
    wrong_duration[0] = replace(wrong_duration[0], phases=changed_phases)
    cases.append(tuple(wrong_duration))
    out_of_range_index = list(_all_logics("U1"))
    out_of_range_index[1] = replace(out_of_range_index[1], currentPhaseIndex=6)
    cases.append(tuple(out_of_range_index))
    for index, case in enumerate(cases):
        case_root = tmp_path / f"case-{index}"
        case_root.mkdir()
        port = _Port("OFFSET_STAGGERED")
        port.overrides[("logics", "U1")] = case
        evidence, _ = _collect(case_root, port=port)
        assert evidence.gate_status == "FAIL"
        assert evidence.research_execution_authorized is False


def test_inactive_logic_index_is_retained_but_not_used_as_an_offset_oracle(
    tmp_path: Path,
) -> None:
    port = _Port("OFFSET_STAGGERED")
    logics = list(_all_logics("U1"))
    logics[0] = replace(logics[0], currentPhaseIndex=5)
    port.overrides[("logics", "U1")] = tuple(logics)
    evidence, _ = _collect(tmp_path, port=port)
    assert evidence.gate_status == "PASS"
    physical = json.loads(evidence.physical_preimage_bytes)
    assert all(
        "reported_current_phase_index" not in row for row in physical["live_tls_definitions"]
    )
    trace = [json.loads(line) for line in evidence.trace_bytes.splitlines()]
    receipt = next(
        row
        for row in trace
        if row.get("operation_id") == "TLS_SV01_U1_ALL_PROGRAM_LOGICS"
        and row.get("record_type") == "CALL_RECEIPT"
    )
    assert receipt["return_value"][0]["reported_current_phase_index"] == 5


def test_compiled_tls_extra_behavior_attribute_fails_before_live_getter(tmp_path: Path) -> None:
    network = _compiled_network(mutate=("U1", "OFFSET_0"))
    inputs = _inputs(network_raw=network)
    port = _Port("OFFSET_STAGGERED")
    evidence, port = _collect(tmp_path, port=port, inputs=inputs)
    assert evidence.gate_status == "FAIL"
    assert port.calls == [("traci.close",)]


def test_raised_getter_is_called_once_then_failure_and_close_are_retained(tmp_path: Path) -> None:
    port = _Port("OFFSET_STAGGERED")
    port.raise_on = ("logics", "U2")
    evidence, port = _collect(tmp_path, port=port)
    assert evidence.gate_status == "FAIL"
    assert port.calls.count(("trafficlight.getAllProgramLogics", "U2")) == 1
    assert port.calls[-1] == ("traci.close",)
    rows = [json.loads(line) for line in evidence.trace_bytes.splitlines()]
    assert any(row.get("outcome") == "CALL_EXCEPTION" for row in rows)


def test_forbidden_step_capability_is_rejected_without_traffic_observation(tmp_path: Path) -> None:
    class StepCapablePort(_Port):
        def simulationStep(self) -> None:  # noqa: N802
            raise AssertionError("must never be invoked")

    port = StepCapablePort("OFFSET_STAGGERED")
    evidence, port = _collect(tmp_path, port=port)
    assert evidence.gate_status == "FAIL"
    assert port.calls == [("traci.close",)]
    assert "simulationStep" not in inspect.getsource(collect_tls_sv01_session)


def test_pair_rejects_replayed_raw_identity_receipts(tmp_path: Path) -> None:
    pair_id = "pair-staggered"
    event_inputs = _inputs(pair_id=pair_id, nonce="event")
    event, _ = _collect(tmp_path, inputs=event_inputs)
    replay_inputs = _inputs(
        arm_id="NO_EVENT",
        run_id="run-no-event",
        pair_id=pair_id,
        nonce="no-event",
        launch_raw_override=event_inputs.launch_receipt_raw,
        connection_raw_override=event_inputs.connection_receipt_raw,
    )
    no_event, _ = _collect(
        tmp_path,
        arm_id="NO_EVENT",
        run_id="run-no-event",
        pair_id=pair_id,
        nonce="no-event",
        inputs=replay_inputs,
    )
    assert no_event.gate_status == "FAIL"
    with pytest.raises(TLSSV01Error, match="raw receipts|independently PASS"):
        verify_tls_sv01_pair(event, no_event)


def test_pair_rejects_different_physical_launch_contract_or_network(tmp_path: Path) -> None:
    event, _ = _collect(tmp_path, pair_id="pair-staggered")
    changed_network = _compiled_network().replace(b'<net version="1.20">', b'<net version="1.21">')
    inputs = _inputs(
        arm_id="NO_EVENT",
        run_id="run-no-event",
        pair_id="pair-staggered",
        nonce="no-event",
        network_raw=changed_network,
    )
    no_event, _ = _collect(
        tmp_path,
        arm_id="NO_EVENT",
        run_id="run-no-event",
        pair_id="pair-staggered",
        nonce="no-event",
        inputs=inputs,
    )
    assert no_event.gate_status == "PASS"
    with pytest.raises(TLSSV01Error, match="physical preimage"):
        verify_tls_sv01_pair(event, no_event)


def test_evidence_and_pair_objects_cannot_be_self_promoted(tmp_path: Path) -> None:
    event, _ = _collect(tmp_path, pair_id="pair-staggered")
    with pytest.raises(TypeError, match="issued only"):
        replace(event, gate_status="PASS")
    with pytest.raises(TypeError, match="issued only"):
        module.TLSSV01PairDecision(b"{}\n", b"{}\n", "0" * 64, "1" * 64)

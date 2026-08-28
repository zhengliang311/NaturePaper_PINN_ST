from __future__ import annotations

import hashlib
import inspect
import json
import subprocess
import sys
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
from xml.etree import ElementTree

import pytest

import cascade_pinn.sumo.initial_state_v05 as module
from cascade_pinn.sumo.event_adapter import (
    ExecutionTraceJournal,
    ExecutionTraceRecord,
    TraceDurabilityError,
    TraceFlushAck,
    TraciCallKind,
    TraciTransactionError,
    TraciTransactionExecutor,
)
from cascade_pinn.sumo.initial_state_v05 import (
    ARM_INITIAL_STATE_EVIDENCE_ARTIFACT_NAME,
    ArtifactWriteReadback,
    DurableArtifactReceipt,
    FROZEN_TLS_IDS,
    GETTER_SPECS,
    INITIAL_STATE_GETTER_CALL_COUNT,
    INITIAL_STATE_GETTER_TRACE_RECORD_COUNT,
    PRE_FIRST_STEP_CAPTURE_TRACE_ARTIFACT_NAME,
    TLS_SETUP_READBACK_EVIDENCE_ARTIFACT_NAME,
    TLS_SETUP_TRACE_ARTIFACT_NAME,
    TLS_SETUP_TRACE_RECORD_COUNT,
    FrozenTLSPlanAuthority,
    GetterSpec,
    InitialStateArtifactDurabilityError,
    InitialStateEvidenceError,
    InitialStatePort,
    ObservedTLSSetupState,
    TLSProgramRecord,
    TLSSetupGateStatus,
    ValidatedInitialStateEvidence,
    build_tls_setup_readback_evidence,
    canonical_initial_state_record_bytes,
    canonical_tls_initial_state_preimage_bytes,
    capture_initial_state_v05,
    derive_theoretical_tls_states,
    tls_setup_trace_genesis_sha256,
    tls_setup_trace_specs,
    verify_initial_state_record_bytes,
)
from cascade_pinn.sumo.prelaunch import (
    PrelaunchArtifactReceipt,
    capture_prelaunch_authority,
)
from cascade_pinn.sumo.runtime_options import FROZEN_RUNTIME_OPTIONS


ROOT = Path(__file__).resolve().parents[2]
RUNTIME_LOCK_RAW = (
    ROOT / "configs" / "environments"
    / "t2_sumo_server_runtime_lock_v0.1.yaml"
).read_bytes()

CONTRACT = "e" * 64
PAIR_ID = "pair-001"
RUN_ID = "run-event"
ARM_ID = "EVENT"
MOVEMENTS = (
    ("U1_ST", "U1", "u_w", 1, "u_c", 1, 0, ":U1_2_0"),
    ("U1_DIV", "U1", "u_w", 0, "x1_down", 0, 1, ":U1_1_0"),
    ("U1_MERGE", "U1", "x1_up", 0, "u_c", 0, 2, ":U1_0_0"),
    ("L1_ST", "L1", "l_w", 0, "l_c", 0, 0, ":L1_1_0"),
    ("L1_DIV", "L1", "l_w", 1, "x1_up", 0, 1, ":L1_2_0"),
    ("L1_MERGE", "L1", "x1_down", 0, "l_c", 1, 2, ":L1_0_0"),
    ("U2_ST", "U2", "u_c", 1, "u_e", 0, 0, ":U2_2_0"),
    ("U2_DIV", "U2", "u_c", 0, "x2_down", 0, 1, ":U2_1_0"),
    ("U2_MERGE", "U2", "x2_up", 0, "u_e", 0, 2, ":U2_0_0"),
    ("L2_ST", "L2", "l_c", 0, "l_e", 0, 0, ":L2_1_0"),
    ("L2_DIV", "L2", "l_c", 1, "x2_up", 0, 1, ":L2_2_0"),
    ("L2_MERGE", "L2", "x2_down", 0, "l_e", 0, 2, ":L2_0_0"),
)
EDGES = {
    "u_w": 2,
    "u_c": 2,
    "u_e": 1,
    "l_w": 2,
    "l_c": 2,
    "l_e": 1,
    "x1_down": 1,
    "x1_up": 1,
    "x2_down": 1,
    "x2_up": 1,
}
PHASES = (
    ("28", "GGr", "CORRIDOR_GREEN"),
    ("3", "yyr", "CORRIDOR_YELLOW"),
    ("2", "rrr", "ALL_RED_1"),
    ("22", "rrG", "CONNECTOR_GREEN"),
    ("3", "rry", "CONNECTOR_YELLOW"),
    ("2", "rrr", "ALL_RED_2"),
)


def _network() -> bytes:
    root = ElementTree.Element("net")
    for edge_id, lane_count in EDGES.items():
        edge = ElementTree.SubElement(root, "edge", {"id": edge_id})
        for index in range(lane_count):
            ElementTree.SubElement(edge, "lane", {"id": f"{edge_id}_{index}"})
    for node_id in ("U0", "U1", "U2", "U3", "L0", "L1", "L2", "L3"):
        attributes = {"id": node_id}
        if node_id in FROZEN_TLS_IDS:
            attributes["intLanes"] = " ".join(
                f":{node_id}_{index}_0" for index in range(3)
            )
        junction = ElementTree.SubElement(root, "junction", attributes)
        if node_id in FROZEN_TLS_IDS:
            for index in range(3):
                ElementTree.SubElement(
                    junction,
                    "request",
                    {"index": str(index), "response": "000", "foes": "000"},
                )
    for _, tls_id, source, source_lane, target, target_lane, link_index, via in MOVEMENTS:
        ElementTree.SubElement(
            root,
            "connection",
            {
                "from": source,
                "to": target,
                "fromLane": str(source_lane),
                "toLane": str(target_lane),
                "tl": tls_id,
                "linkIndex": str(link_index),
                "via": via,
            },
        )
    offsets = {"U1": "0", "L1": "15", "U2": "30", "L2": "45"}
    for tls_id in FROZEN_TLS_IDS:
        for program_id in ("OFFSET_0", "OFFSET_STAGGERED"):
            logic = ElementTree.SubElement(
                root,
                "tlLogic",
                {
                    "id": tls_id,
                    "programID": program_id,
                    "offset": "0" if program_id == "OFFSET_0" else offsets[tls_id],
                    "type": "static",
                },
            )
            for duration, state, name in PHASES:
                ElementTree.SubElement(
                    logic,
                    "phase",
                    {"duration": duration, "state": state, "name": name},
                )
    return ElementTree.tostring(root, encoding="utf-8")


class MemoryTraceSink:
    def __init__(self, *, fail_at: int | None = None, forge_at: int | None = None) -> None:
        self.records: list[ExecutionTraceRecord] = []
        self.attempts = 0
        self.fail_at = fail_at
        self.forge_at = forge_at

    def append_and_flush(self, record: ExecutionTraceRecord) -> TraceFlushAck:
        attempt = self.attempts
        self.attempts += 1
        if attempt == self.fail_at:
            raise OSError("injected trace failure")
        digest = "f" * 64 if attempt == self.forge_at else record.record_sha256
        if digest == record.record_sha256:
            self.records.append(record)
        return TraceFlushAck(record.trace_sequence, digest, True)


class PrelaunchWriter:
    def write_and_close(self, *, artifact_name, relative_path, artifact, record_count):
        return PrelaunchArtifactReceipt(
            artifact_name,
            relative_path,
            len(artifact),
            record_count,
            hashlib.sha256(artifact).hexdigest(),
            True,
            True,
        )


class PrelaunchPort:
    def get_option(self, option_name):
        return next(
            row.raw_argument
            for row in FROZEN_RUNTIME_OPTIONS
            if row.option_name == option_name
        )

    def get_allowed(self, lane_id):
        return ("passenger",)

    def get_disallowed(self, lane_id):
        return ()

    def get_max_speed(self, lane_id):
        return {"u_c_0": 12.5, "u_c_1": 13.89}[lane_id]


def _prelaunch():
    return capture_prelaunch_authority(
        PrelaunchPort(),
        trace_sink=MemoryTraceSink(),
        artifact_writer=PrelaunchWriter(),
        contract_sha256=CONTRACT,
        compiled_network_xml=_network(),
        netconvert_version="1.25.0",
    )


def _canonical(payload: object) -> bytes:
    return (
        json.dumps(
            payload,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def _path(artifact_name: str, *, run_id=RUN_ID, arm_id=ARM_ID) -> str:
    return f"runs/{PAIR_ID}/{arm_id}/{run_id}/{artifact_name}"


def _receipt(
    raw: bytes,
    *,
    artifact_name: str,
    relative_path: str,
    record_count: int,
    **overrides,
) -> DurableArtifactReceipt:
    digest = hashlib.sha256(raw).hexdigest()
    values = {
        "artifact_name": artifact_name,
        "relative_path": relative_path,
        "byte_count": len(raw),
        "record_count": record_count,
        "sha256": digest,
        "readback_sha256": digest,
        "acknowledged": True,
        "closed": True,
        "fsync_acknowledged": True,
    }
    values.update(overrides)
    return DurableArtifactReceipt(**values)


class MemoryArtifactWriter:
    def __init__(
        self,
        *,
        raise_at: int | None = None,
        mismatch_at: int | None = None,
        receipt_overrides_at: dict[int, dict[str, object]] | None = None,
    ) -> None:
        self.calls: list[dict[str, object]] = []
        self.raise_at = raise_at
        self.mismatch_at = mismatch_at
        self.receipt_overrides_at = receipt_overrides_at or {}

    def write_close_fsync_reopen_readback(
        self,
        *,
        artifact_name,
        relative_path,
        artifact,
        record_count,
    ):
        index = len(self.calls)
        self.calls.append(
            {
                "artifact_name": artifact_name,
                "relative_path": relative_path,
                "artifact": artifact,
                "record_count": record_count,
            }
        )
        if index == self.raise_at:
            raise OSError("injected write failure")
        overrides = self.receipt_overrides_at.get(index, {})
        write = module.LedgerWriteCloseFsyncAck(
            artifact_name,
            relative_path,
            len(artifact),
            hashlib.sha256(artifact).hexdigest(),
            overrides.get("closed", True),
            overrides.get("fsync_acknowledged", True),
        )
        readback = artifact + b"x" if index == self.mismatch_at else artifact
        reopened = module.LedgerReopenReadback(
            artifact_name,
            relative_path,
            readback,
            hashlib.sha256(readback).hexdigest(),
        )
        return module.LedgerArtifactWriteResult(write, reopened)


def _identity(
    *,
    run_id: str = RUN_ID,
    arm_id: str = ARM_ID,
) -> module.ServerExecutionIdentity:
    ordinal = 1 if arm_id == "EVENT" else 2
    chain_raw = module.build_development_execution_receipt_chain_bytes(
        server_runtime_lock_raw_bytes=RUNTIME_LOCK_RAW,
        server_id=f"gpu2-{ordinal}",
        process_id=4100 + ordinal,
        process_start_time_ns=1_900_000_000 + ordinal,
        session_id=f"session-{arm_id.lower()}",
        connection_id=f"connection-{arm_id.lower()}",
        launch_id=f"launch-{run_id}",
        run_id=run_id,
        scenario_pair_id=PAIR_ID,
        arm_id=arm_id,
    )
    return module.ServerExecutionIdentity(RUNTIME_LOCK_RAW, chain_raw)

def _plan(program_id: str = "OFFSET_STAGGERED") -> FrozenTLSPlanAuthority:
    return FrozenTLSPlanAuthority.frozen(program_id)


def _setup_trace(
    plan: FrozenTLSPlanAuthority,
    *,
    run_id: str = RUN_ID,
    arm_id: str = ARM_ID,
    overrides: dict[tuple[str, str], object] | None = None,
):
    overrides = overrides or {}
    expected = {row.tls_id: row for row in derive_theoretical_tls_states(plan, time_ms=0)}
    sink = MemoryTraceSink()
    genesis = tls_setup_trace_genesis_sha256(
        plan,
        run_id=run_id,
        scenario_pair_id=PAIR_ID,
        arm_id=arm_id,
    )
    executor = TraciTransactionExecutor(
        ExecutionTraceJournal(sink, genesis_sha256=genesis)
    )
    for spec in tls_setup_trace_specs(plan.selected_program_id):
        arguments = spec.resolved_arguments()
        tls_id = arguments["tls_id"]
        if spec.kind is TraciCallKind.SETTER:
            value = overrides.get(("setter_return", tls_id), None)
        elif spec.method.endswith("getProgram"):
            value = overrides.get(("program", tls_id), expected[tls_id].program_id)
        elif spec.method.endswith("getPhase"):
            value = overrides.get(("phase", tls_id), expected[tls_id].phase_index)
        elif spec.method.endswith("getRedYellowGreenState"):
            value = overrides.get(
                ("state", tls_id),
                expected[tls_id].red_yellow_green_state,
            )
        else:
            value = overrides.get(
                ("next_switch", tls_id),
                expected[tls_id].next_switch_ms / 1000.0,
            )
        executor.invoke(
            kind=spec.kind,
            normalized_time_ms=0,
            template_operation_id=spec.operation_id,
            fully_resolved_method=spec.method,
            resolved_arguments=arguments,
            call=lambda value=value: value,
        )
    raw = b"".join(record.canonical_line_bytes for record in sink.records)
    receipt = _receipt(
        raw,
        artifact_name=TLS_SETUP_TRACE_ARTIFACT_NAME,
        relative_path=_path(
            TLS_SETUP_TRACE_ARTIFACT_NAME,
            run_id=run_id,
            arm_id=arm_id,
        ),
        record_count=TLS_SETUP_TRACE_RECORD_COUNT,
    )
    return raw, receipt, sink


def _setup(
    plan: FrozenTLSPlanAuthority,
    *,
    run_id: str = RUN_ID,
    arm_id: str = ARM_ID,
    gate_status: TLSSetupGateStatus = TLSSetupGateStatus.NOT_RUN,
    overrides: dict[tuple[str, str], object] | None = None,
    writer: MemoryArtifactWriter | None = None,
    prelaunch=None,
    port=None,
):
    if gate_status is not TLSSetupGateStatus.NOT_RUN:
        raise InitialStateEvidenceError(
            "offline caller cannot promote T2-TLS-SV01 beyond NOT_RUN"
        )
    selected_prelaunch = _prelaunch() if prelaunch is None else prelaunch
    selected_port = (
        FakeInitialPort(plan=plan) if port is None else port
    )
    selected_port.overrides.update(overrides or {})
    selected_writer = MemoryArtifactWriter() if writer is None else writer
    identity = _identity(run_id=run_id, arm_id=arm_id)
    ledger = module.create_initial_state_artifact_ledger(
        selected_port,
        ledger_id=f"ledger-{arm_id.lower()}-{run_id}",
        prelaunch_authority=selected_prelaunch,
        tls_plan_authority=plan,
        server_identity=identity,
        run_id=run_id,
        scenario_pair_id=PAIR_ID,
        arm_id=arm_id,
    )
    trace_sink = MemoryTraceSink()
    evidence = module.execute_tls_setup_readback_v05(
        selected_port,
        trace_sink=trace_sink,
        artifact_writer=selected_writer,
        artifact_ledger=ledger,
        prelaunch_authority=selected_prelaunch,
        tls_plan_authority=plan,
        server_identity=identity,
        run_id=run_id,
        scenario_pair_id=PAIR_ID,
        arm_id=arm_id,
    )
    return (
        evidence,
        selected_writer,
        trace_sink,
        selected_port,
        ledger,
        selected_prelaunch,
        identity,
    )


class FakeInitialPort:
    def __init__(self, setup=None, *, plan=None) -> None:
        if setup is not None:
            rows = setup.observed_setup_states
        elif plan is not None:
            rows = tuple(
                ObservedTLSSetupState.from_theoretical(row)
                for row in derive_theoretical_tls_states(plan, time_ms=0)
            )
        else:
            raise TypeError("setup or plan is required")
        self.expected = {row.tls_id: row for row in rows}
        self.calls: list[tuple[object, ...]] = []
        self.time_values: list[object] = [0.0, 0.0]
        self.departed: object = ()
        self.vehicle_ids: object = ()
        self.overrides: dict[tuple[str, str], object] = {}
        self.fail_method: str | None = None

    def _record(self, name: str, *arguments: object) -> None:
        self.calls.append((name, *arguments))
        if name == self.fail_method:
            raise RuntimeError(f"injected {name} failure")

    def set_tls_program(self, tls_id, program_id):
        self._record("trafficlight.setProgram", tls_id, program_id)
        return self.overrides.get(("setter_return", tls_id), None)
    def get_time(self):
        self._record("simulation.getTime")
        return self.time_values.pop(0)

    def get_departed_vehicle_ids(self):
        self._record("simulation.getDepartedIDList")
        return self.departed

    def get_vehicle_ids(self):
        self._record("vehicle.getIDList")
        return self.vehicle_ids

    def get_tls_program(self, tls_id):
        self._record("trafficlight.getProgram", tls_id)
        return self.overrides.get(
            ("program", tls_id),
            self.expected[tls_id].observed_program_id,
        )

    def get_tls_phase(self, tls_id):
        self._record("trafficlight.getPhase", tls_id)
        return self.overrides.get(
            ("phase", tls_id),
            self.expected[tls_id].observed_phase_index,
        )

    def get_tls_state(self, tls_id):
        self._record("trafficlight.getRedYellowGreenState", tls_id)
        return self.overrides.get(
            ("state", tls_id),
            self.expected[tls_id].observed_red_yellow_green_state,
        )

    def get_tls_next_switch(self, tls_id):
        self._record("trafficlight.getNextSwitch", tls_id)
        return self.overrides.get(
            ("next_switch", tls_id),
            self.expected[tls_id].observed_next_switch_ms / 1000.0,
        )


def _expected_capture_calls() -> list[tuple[object, ...]]:
    result: list[tuple[object, ...]] = [
        ("simulation.getTime",),
        ("simulation.getDepartedIDList",),
        ("vehicle.getIDList",),
    ]
    for tls_id in FROZEN_TLS_IDS:
        result.extend(
            [
                ("trafficlight.getProgram", tls_id),
                ("trafficlight.getPhase", tls_id),
                ("trafficlight.getRedYellowGreenState", tls_id),
                ("trafficlight.getNextSwitch", tls_id),
            ]
        )
    result.append(("simulation.getTime",))
    return result


def _capture(
    *,
    program_id: str = "OFFSET_STAGGERED",
    gate_status: TLSSetupGateStatus = TLSSetupGateStatus.NOT_RUN,
    run_id: str = RUN_ID,
    arm_id: str = ARM_ID,
    port_mutator=None,
    capture_writer: MemoryArtifactWriter | None = None,
    capture_trace_sink: MemoryTraceSink | None = None,
):
    prelaunch = _prelaunch()
    plan = _plan(program_id)
    (
        setup,
        setup_writer,
        _,
        port,
        _,
        _,
        _,
    ) = _setup(
        plan,
        run_id=run_id,
        arm_id=arm_id,
        gate_status=gate_status,
        prelaunch=prelaunch,
    )
    port.calls.clear()
    if port_mutator is not None:
        port_mutator(port)
    trace_sink = MemoryTraceSink() if capture_trace_sink is None else capture_trace_sink
    writer = MemoryArtifactWriter() if capture_writer is None else capture_writer
    evidence = capture_initial_state_v05(
        port,
        trace_sink=trace_sink,
        artifact_writer=writer,
        prelaunch_authority=prelaunch,
        tls_plan_authority=plan,
        tls_setup_evidence=setup,
        run_id=run_id,
        scenario_pair_id=PAIR_ID,
        arm_id=arm_id,
    )
    return evidence, port, trace_sink, writer, prelaunch, plan, setup, setup_writer


def _verify(evidence, *, raw=None, trace_raw=None, trace_receipt=None, receipt=None):
    return verify_initial_state_record_bytes(
        evidence.artifact_bytes if raw is None else raw,
        pre_first_step_capture_trace_bytes=(
            evidence.pre_first_step_capture_trace_bytes
            if trace_raw is None
            else trace_raw
        ),
        pre_first_step_capture_trace_receipt=(
            evidence.pre_first_step_capture_trace_receipt
            if trace_receipt is None
            else trace_receipt
        ),
        prelaunch_authority=_prelaunch(),
        tls_plan_authority=evidence.tls_plan_authority,
        tls_setup_evidence=evidence.tls_setup_evidence,
        durable_receipt=evidence.durable_receipt if receipt is None else receipt,
        expected_run_id=evidence.run_id,
        expected_scenario_pair_id=evidence.scenario_pair_id,
        expected_arm_id=evidence.arm_id,
    )


def _rehash_arm_payload(payload: dict[str, object]) -> bytes:
    payload.pop("arm_initial_state_evidence_sha256", None)
    payload["arm_initial_state_evidence_sha256"] = hashlib.sha256(
        _canonical(payload)
    ).hexdigest()
    return _canonical(payload)

def test_success_is_20_call_40_record_independent_read_only_capture() -> None:
    evidence, port, sink, writer, prelaunch, plan, setup, _ = _capture()
    payload = json.loads(evidence.artifact_bytes)

    assert type(evidence) is ValidatedInitialStateEvidence
    assert port.calls == _expected_capture_calls()
    assert len(port.calls) == INITIAL_STATE_GETTER_CALL_COUNT == 20
    assert len(sink.records) == INITIAL_STATE_GETTER_TRACE_RECORD_COUNT == 40
    assert sink.records[0].previous_record_sha256 == evidence.getter_execution_genesis_sha256
    assert sink.records[0].trace_sequence == 0
    assert evidence.getter_execution_genesis_sha256 != prelaunch.trace_head_sha256
    assert evidence.getter_execution_head_sha256 == sink.records[-1].record_sha256
    assert [call["artifact_name"] for call in writer.calls] == [
        PRE_FIRST_STEP_CAPTURE_TRACE_ARTIFACT_NAME,
        ARM_INITIAL_STATE_EVIDENCE_ARTIFACT_NAME,
    ]
    assert "records" not in payload["pre_first_step_capture_trace"]
    assert payload["pre_first_step_capture_trace"]["scope"] == (
        "RUN_AND_ARM_SCOPED_INDEPENDENT_TRACE"
    )
    assert len(plan.program_records) == 8
    assert setup.research_execution_authorized is False


def test_bare_record_is_exact_four_keys_with_public_exact_bytes_and_hash() -> None:
    evidence, *_ = _capture()
    payload = json.loads(evidence.artifact_bytes)
    expected_keys = {
        "simulation_time_ms",
        "registered_vehicle_ids",
        "lane_baseline_state_sha256",
        "tls_initial_state_sha256",
    }
    assert set(payload["initial_state_record"]) == expected_keys
    bare = bytes(payload["initial_state_record_canonical_json_bytes"])
    assert bare == canonical_initial_state_record_bytes(evidence.initial_state_record)
    assert bare == evidence.initial_state_record_canonical_json_bytes
    assert hashlib.sha256(bare).hexdigest() == payload["initial_state_record_sha256"]
    assert payload["initial_state_record"]["simulation_time_ms"] == 0
    assert payload["initial_state_record"]["registered_vehicle_ids"] == []


def test_staggered_theoretical_clock_matches_official_offset_semantics() -> None:
    states = derive_theoretical_tls_states(_plan(), time_ms=0)
    assert [
        (
            row.tls_id,
            row.phase_index,
            row.red_yellow_green_state,
            row.next_switch_ms,
        )
        for row in states
    ] == [
        ("U1", 0, "GGr", 28_000),
        ("L1", 3, "rrG", 10_000),
        ("U2", 1, "yyr", 1_000),
        ("L2", 0, "GGr", 13_000),
    ]


def test_offset_zero_theoretical_clock_is_four_phase_zero_states() -> None:
    states = derive_theoretical_tls_states(_plan("OFFSET_0"), time_ms=0)
    assert [
        (row.phase_index, row.red_yellow_green_state, row.next_switch_ms)
        for row in states
    ] == [
        (0, "GGr", 28_000),
        (0, "GGr", 28_000),
        (0, "GGr", 28_000),
        (0, "GGr", 28_000),
    ]


def test_all_four_phase_zero_staggered_counterexample_is_rejected() -> None:
    overrides: dict[tuple[str, str], object] = {}
    for tls_id in FROZEN_TLS_IDS:
        overrides[("phase", tls_id)] = 0
        overrides[("state", tls_id)] = "GGr"
        overrides[("next_switch", tls_id)] = 28.0
    plan = _plan()
    raw, receipt, _ = _setup_trace(plan, overrides=overrides)
    with pytest.raises(InitialStateEvidenceError, match="offline|theoretical clock"):
        build_tls_setup_readback_evidence(
            setup_trace_bytes=raw,
            setup_trace_receipt=receipt,
            artifact_writer=MemoryArtifactWriter(),
            tls_plan_authority=plan,
            gate_status=TLSSetupGateStatus.NOT_RUN,
            run_id=RUN_ID,
            scenario_pair_id=PAIR_ID,
            arm_id=ARM_ID,
        )


def test_complete_plan_is_frozen_and_caller_states_are_not_authority() -> None:
    plan = _plan()
    changed = list(plan.program_records)
    target = changed[3]
    changed[3] = TLSProgramRecord(
        target.tls_id,
        target.program_id,
        target.offset_ms + 1,
        target.phases,
    )
    with pytest.raises(ValueError, match="frozen complete"):
        FrozenTLSPlanAuthority.from_complete_plan(
            plan.selected_program_id,
            tuple(changed),
        )
    arbitrary = tuple(
        ObservedTLSSetupState(tls_id, "OFFSET_STAGGERED", 0, "GGr", 28_000)
        for tls_id in FROZEN_TLS_IDS
    )
    with pytest.raises(TypeError):
        FrozenTLSPlanAuthority.from_complete_plan(
            "OFFSET_STAGGERED",
            arbitrary,  # type: ignore[arg-type]
        )


def test_setup_trace_and_evidence_are_separately_durable_and_exact() -> None:
    plan = _plan()
    setup, writer, sink, *_ = _setup(plan)
    payload = json.loads(setup.artifact_bytes)
    assert len(sink.records) == TLS_SETUP_TRACE_RECORD_COUNT == 40
    assert setup.setup_trace_receipt.record_count == 40
    assert [row["artifact_name"] for row in writer.calls] == [
        TLS_SETUP_TRACE_ARTIFACT_NAME,
        TLS_SETUP_READBACK_EVIDENCE_ARTIFACT_NAME,
    ]
    assert payload["tls_setup_trace"]["receipt"] == setup.setup_trace_receipt.payload()
    assert payload["tls_setup_trace"]["head_sha256"] == setup.setup_trace_head_sha256
    assert payload["gate_status"]["server_gate_status"] == "NOT_RUN"
    assert payload["gate_status"]["research_execution_authorized"] is False


def test_not_run_is_hold_and_removed_pass_cannot_promote() -> None:
    development, *_ = _capture(gate_status=TLSSetupGateStatus.NOT_RUN)
    hold = json.loads(development.artifact_bytes)["execution_hold"]
    assert hold["t2_tls_sv01_status"] == "NOT_RUN"
    assert hold["t2_tls_sv01_scope"] == "SUMO_SERVER_ONLY"
    assert hold["first_step_action"] == "HOLD"
    assert hold["research_execution_authorized"] is False
    assert development.research_execution_authorized is False
    with pytest.raises(InitialStateEvidenceError, match="cannot promote"):
        _capture(gate_status="PASS")


def test_event_and_no_event_have_independent_rich_artifacts_but_equal_bare_record() -> None:
    event, *_ = _capture(run_id="run-event", arm_id="EVENT")
    no_event, *_ = _capture(run_id="run-no-event", arm_id="NO_EVENT")
    assert event.artifact_bytes != no_event.artifact_bytes
    assert event.pre_first_step_capture_trace_bytes != no_event.pre_first_step_capture_trace_bytes
    assert event.getter_execution_genesis_sha256 != no_event.getter_execution_genesis_sha256
    assert event.initial_state_record_canonical_json_bytes == (
        no_event.initial_state_record_canonical_json_bytes
    )
    assert event.tls_initial_state_preimage_canonical_json_bytes == (
        no_event.tls_initial_state_preimage_canonical_json_bytes
    )
    assert event.durable_receipt.relative_path != no_event.durable_receipt.relative_path


def test_tls_preimage_helper_is_order_independent_and_arm_independent() -> None:
    plan = _plan()
    setup, *_ = _setup(plan)
    forward = canonical_tls_initial_state_preimage_bytes(
        plan,
        setup.observed_setup_states,
    )
    pair_order = tuple(
        next(row for row in setup.observed_setup_states if row.tls_id == tls_id)
        for tls_id in ("L1", "L2", "U1", "U2")
    )
    assert canonical_tls_initial_state_preimage_bytes(plan, pair_order) == forward
    assert b"run-event" not in forward and b"EVENT" not in forward


def test_vehicle_get_id_list_is_only_active_time_zero_domain_not_route_registration() -> None:
    evidence, *_ = _capture()
    vehicle = json.loads(evidence.artifact_bytes)["vehicle_state_observation"]
    assert vehicle["vehicle_get_id_list_semantics"] == (
        "ACTIVE_TIME_ZERO_VEHICLE_OBJECTS_ONLY"
    )
    assert vehicle["vehicle_get_id_list_is_route_registration_evidence"] is False
    assert vehicle["pending_or_planned_vehicle_authority"] == (
        "SEPARATE_DEMAND_AND_ROUTE_ARTIFACT"
    )


def test_module_and_capture_surface_have_no_step_or_mutator_authority() -> None:
    methods = set(InitialStatePort.__dict__)
    assert "simulation_step" not in methods
    assert "set_tls_program" in methods
    source = inspect.getsource(capture_initial_state_v05)
    assert "simulation_step" not in source
    assert "setProgram" not in source
    assert "traci" not in module.__dict__


def test_getter_specs_are_deeply_immutable() -> None:
    with pytest.raises(TypeError):
        GETTER_SPECS[3].argument_items[0] = ("tls_id", "L1")  # type: ignore[index]
    with pytest.raises(FrozenInstanceError):
        GETTER_SPECS[3].method = "forged"  # type: ignore[misc]
    assert all(type(spec.argument_items) is tuple for spec in GETTER_SPECS)
    assert all(type(item) is tuple for spec in GETTER_SPECS for item in spec.argument_items)


def test_getter_spec_monkeypatch_is_detected_before_any_capture_call(monkeypatch) -> None:
    prelaunch = _prelaunch()
    plan = _plan()
    setup, *_ = _setup(plan)
    port = FakeInitialPort(setup)
    bad = list(GETTER_SPECS)
    original = bad[3]
    bad[3] = GetterSpec(
        original.operation_id,
        original.method,
        (("tls_id", "L1"),),
        original.port_method,
    )
    monkeypatch.setattr(module, "GETTER_SPECS", tuple(bad))
    with pytest.raises(InitialStateEvidenceError, match="specification drifted"):
        capture_initial_state_v05(
            port,
            trace_sink=MemoryTraceSink(),
            artifact_writer=MemoryArtifactWriter(),
            prelaunch_authority=prelaunch,
            tls_plan_authority=plan,
            tls_setup_evidence=setup,
            run_id=RUN_ID,
            scenario_pair_id=PAIR_ID,
            arm_id=ARM_ID,
        )
    assert port.calls == []

@pytest.mark.parametrize(
    "time_values",
    [
        [-0.0, 0.0],
        [0.0, -0.0],
        [0, 0.0],
        [0.0, 0],
        [0.0, 0.001],
    ],
)
def test_first_and_last_get_time_require_same_exact_positive_zero(time_values) -> None:
    with pytest.raises(InitialStateEvidenceError, match="getter return"):
        _capture(port_mutator=lambda port: setattr(port, "time_values", list(time_values)))


@pytest.mark.parametrize(
    "field,value",
    [
        ("phase", False),
        ("phase", 0.0),
        ("next_switch", 28),
        ("program", False),
        ("state", 0),
    ],
)
def test_capture_rejects_bool_float_int_substitution_in_tls_returns(field, value) -> None:
    def mutate(port):
        port.overrides[(field, "U1")] = value

    with pytest.raises(InitialStateEvidenceError, match="getter return"):
        _capture(port_mutator=mutate)


@pytest.mark.parametrize("attribute,value", [("departed", []), ("vehicle_ids", [])])
def test_live_vehicle_getters_require_exact_tuple(attribute, value) -> None:
    with pytest.raises(InitialStateEvidenceError, match="getter return"):
        _capture(port_mutator=lambda port: setattr(port, attribute, value))


def test_nonempty_active_or_departed_time_zero_domain_is_rejected() -> None:
    with pytest.raises(InitialStateEvidenceError):
        _capture(port_mutator=lambda port: setattr(port, "vehicle_ids", ("veh0",)))
    with pytest.raises(InitialStateEvidenceError):
        _capture(port_mutator=lambda port: setattr(port, "departed", ("veh0",)))


@pytest.mark.parametrize(
    "overrides,match",
    [
        ({("phase", "U2"): False}, "phase return"),
        ({("phase", "U2"): 1.0}, "phase return"),
        ({("next_switch", "U2"): 1}, "theoretical clock|raw readback"),
        ({("setter_return", "U1"): False}, "setProgram"),
    ],
)
def test_setup_trace_rejects_exact_type_substitutions(overrides, match) -> None:
    plan = _plan()
    raw, receipt, _ = _setup_trace(plan, overrides=overrides)
    with pytest.raises(InitialStateEvidenceError, match="offline"):
        build_tls_setup_readback_evidence(
            setup_trace_bytes=raw,
            setup_trace_receipt=receipt,
            artifact_writer=MemoryArtifactWriter(),
            tls_plan_authority=plan,
            gate_status=TLSSetupGateStatus.NOT_RUN,
            run_id=RUN_ID,
            scenario_pair_id=PAIR_ID,
            arm_id=ARM_ID,
        )


def test_trace_artifact_missing_record_is_rejected_even_with_rehashed_receipt() -> None:
    evidence, *_ = _capture()
    lines = evidence.pre_first_step_capture_trace_bytes.splitlines(keepends=True)
    changed = b"".join(lines[:-1])
    receipt = _receipt(
        changed,
        artifact_name=PRE_FIRST_STEP_CAPTURE_TRACE_ARTIFACT_NAME,
        relative_path=evidence.pre_first_step_capture_trace_receipt.relative_path,
        record_count=INITIAL_STATE_GETTER_TRACE_RECORD_COUNT,
    )
    with pytest.raises(InitialStateEvidenceError, match="unverified|record count"):
        _verify(evidence, trace_raw=changed, trace_receipt=receipt)


def test_trace_artifact_duplicate_or_reordered_record_is_rejected() -> None:
    evidence, *_ = _capture()
    lines = evidence.pre_first_step_capture_trace_bytes.splitlines(keepends=True)
    for changed in (
        b"".join(lines[:2] + [lines[0]] + lines[3:]),
        b"".join([lines[1], lines[0]] + lines[2:]),
    ):
        receipt = _receipt(
            changed,
            artifact_name=PRE_FIRST_STEP_CAPTURE_TRACE_ARTIFACT_NAME,
            relative_path=evidence.pre_first_step_capture_trace_receipt.relative_path,
            record_count=INITIAL_STATE_GETTER_TRACE_RECORD_COUNT,
        )
        with pytest.raises(InitialStateEvidenceError):
            _verify(evidence, trace_raw=changed, trace_receipt=receipt)


def test_wrapper_nested_tamper_fails_after_adversary_rehashes_subrecord_and_self() -> None:
    evidence, *_ = _capture()
    payload = json.loads(evidence.artifact_bytes)
    payload["vehicle_state_observation"]["pending_or_planned_vehicle_authority"] = (
        "FORGED"
    )
    payload["subrecord_sha256"]["vehicle_state_observation"] = hashlib.sha256(
        _canonical(payload["vehicle_state_observation"])
    ).hexdigest()
    changed = _rehash_arm_payload(payload)
    receipt = _receipt(
        changed,
        artifact_name=ARM_INITIAL_STATE_EVIDENCE_ARTIFACT_NAME,
        relative_path=evidence.durable_receipt.relative_path,
        record_count=1,
    )
    with pytest.raises(InitialStateEvidenceError, match="differs from actual trace"):
        _verify(evidence, raw=changed, receipt=receipt)


def test_wrapper_exact_type_tamper_fails_even_if_all_visible_hashes_are_rebuilt() -> None:
    evidence, *_ = _capture()
    payload = json.loads(evidence.artifact_bytes)
    payload["initial_state_record"]["simulation_time_ms"] = False
    payload["subrecord_sha256"]["initial_state_record"] = hashlib.sha256(
        _canonical(payload["initial_state_record"])
    ).hexdigest()
    forged_bare = _canonical(payload["initial_state_record"])
    payload["initial_state_record_canonical_json_bytes"] = list(forged_bare)
    payload["initial_state_record_sha256"] = hashlib.sha256(forged_bare).hexdigest()
    changed = _rehash_arm_payload(payload)
    receipt = _receipt(
        changed,
        artifact_name=ARM_INITIAL_STATE_EVIDENCE_ARTIFACT_NAME,
        relative_path=evidence.durable_receipt.relative_path,
        record_count=1,
    )
    with pytest.raises(InitialStateEvidenceError):
        _verify(evidence, raw=changed, receipt=receipt)


def test_duplicate_json_key_and_nfc_drift_are_rejected() -> None:
    evidence, *_ = _capture()
    duplicate = evidence.artifact_bytes.replace(
        b'{"arm_initial_state_evidence_schema_version":',
        b'{"evidence_role":"FORGED","arm_initial_state_evidence_schema_version":',
        1,
    )
    receipt = _receipt(
        duplicate,
        artifact_name=ARM_INITIAL_STATE_EVIDENCE_ARTIFACT_NAME,
        relative_path=evidence.durable_receipt.relative_path,
        record_count=1,
    )
    with pytest.raises(InitialStateEvidenceError, match="duplicate JSON"):
        _verify(evidence, raw=duplicate, receipt=receipt)

    payload = json.loads(evidence.artifact_bytes)
    payload["evidence_role"] = "PRE_FIRST_STEP_READ_ONLY_ARM_CAPTURE_e\u0301"
    changed = _rehash_arm_payload(payload)
    receipt = _receipt(
        changed,
        artifact_name=ARM_INITIAL_STATE_EVIDENCE_ARTIFACT_NAME,
        relative_path=evidence.durable_receipt.relative_path,
        record_count=1,
    )
    with pytest.raises(InitialStateEvidenceError, match="NFC"):
        _verify(evidence, raw=changed, receipt=receipt)


def test_original_receipt_cannot_bind_changed_bytes() -> None:
    evidence, *_ = _capture()
    changed = evidence.artifact_bytes[:-2] + b" \n"
    with pytest.raises(InitialStateEvidenceError):
        _verify(evidence, raw=changed)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"byte_count": True},
        {"record_count": 40.0},
        {"acknowledged": 1},
        {"closed": 1},
        {"fsync_acknowledged": 1},
        {"relative_path": "runs/pair-001/EVENT/run-event/../evidence.json"},
        {"relative_path": "C:/absolute/evidence.json"},
        {"relative_path": "runs\\pair\\artifact.json"},
    ],
)
def test_receipt_fields_are_exact_typed_and_path_safe(kwargs) -> None:
    raw = b"{}\n"
    values = {
        "artifact_name": ARM_INITIAL_STATE_EVIDENCE_ARTIFACT_NAME,
        "relative_path": _path(ARM_INITIAL_STATE_EVIDENCE_ARTIFACT_NAME),
        "byte_count": len(raw),
        "record_count": 1,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "readback_sha256": hashlib.sha256(raw).hexdigest(),
        "acknowledged": True,
        "closed": True,
        "fsync_acknowledged": True,
    }
    values.update(kwargs)
    with pytest.raises((TypeError, ValueError)):
        DurableArtifactReceipt(**values)


def test_writer_exception_is_fail_closed_with_attempt_metadata() -> None:
    writer = MemoryArtifactWriter(raise_at=0)
    with pytest.raises(InitialStateArtifactDurabilityError) as caught:
        _capture(capture_writer=writer)
    assert caught.value.write_attempted is True
    assert caught.value.failure_stage == "writer_exception"
    assert writer.calls[0]["artifact_name"] == PRE_FIRST_STEP_CAPTURE_TRACE_ARTIFACT_NAME


def test_writer_readback_mismatch_is_fail_closed_with_attempt_metadata() -> None:
    with pytest.raises(InitialStateArtifactDurabilityError) as caught:
        _capture(capture_writer=MemoryArtifactWriter(mismatch_at=0))
    assert caught.value.write_attempted is True
    assert caught.value.failure_stage == "reopen_readback"


def test_writer_receipt_without_fsync_is_fail_closed() -> None:
    writer = MemoryArtifactWriter(
        receipt_overrides_at={0: {"fsync_acknowledged": False}}
    )
    with pytest.raises(InitialStateArtifactDurabilityError) as caught:
        _capture(capture_writer=writer)
    assert caught.value.failure_stage == "write_close_fsync"


def test_second_artifact_failure_preserves_trace_write_attempt_and_fails_closed() -> None:
    writer = MemoryArtifactWriter(raise_at=1)
    with pytest.raises(InitialStateArtifactDurabilityError) as caught:
        _capture(capture_writer=writer)
    assert caught.value.failure_stage == "writer_exception"
    assert [row["artifact_name"] for row in writer.calls] == [
        PRE_FIRST_STEP_CAPTURE_TRACE_ARTIFACT_NAME,
        ARM_INITIAL_STATE_EVIDENCE_ARTIFACT_NAME,
    ]

def test_caller_fail_or_removed_pass_status_cannot_mint_setup_authority() -> None:
    for status in (TLSSetupGateStatus.FAIL, "PASS"):
        with pytest.raises(InitialStateEvidenceError, match="cannot promote"):
            _setup(_plan(), gate_status=status)


def test_tampered_setup_evidence_is_reverified_before_capture() -> None:
    prelaunch = _prelaunch()
    plan = _plan()
    setup, *_ = _setup(plan)
    changed = setup.artifact_bytes[:-1] + b" \n"
    receipt = _receipt(
        changed,
        artifact_name=TLS_SETUP_READBACK_EVIDENCE_ARTIFACT_NAME,
        relative_path=setup.durable_receipt.relative_path,
        record_count=1,
    )
    with pytest.raises(TypeError, match="full byte verification"):
        replace(setup, artifact_bytes=changed, durable_receipt=receipt)


def test_setup_writer_readback_mismatch_is_fail_closed() -> None:
    with pytest.raises(InitialStateArtifactDurabilityError) as caught:
        _setup(_plan(), writer=MemoryArtifactWriter(mismatch_at=0))
    assert caught.value.failure_stage == "reopen_readback"
    assert caught.value.write_attempted is True


def test_forged_first_trace_ack_prevents_actual_getter_invocation() -> None:
    prelaunch = _prelaunch()
    plan = _plan()
    setup, *_ = _setup(plan)
    port = FakeInitialPort(setup)
    sink = MemoryTraceSink(forge_at=0)
    with pytest.raises(TraceDurabilityError):
        capture_initial_state_v05(
            port,
            trace_sink=sink,
            artifact_writer=MemoryArtifactWriter(),
            prelaunch_authority=prelaunch,
            tls_plan_authority=plan,
            tls_setup_evidence=setup,
            run_id=RUN_ID,
            scenario_pair_id=PAIR_ID,
            arm_id=ARM_ID,
        )
    assert port.calls == []
    assert sink.attempts == 1


def test_raised_getter_has_one_intent_one_failure_receipt_and_no_retry() -> None:
    prelaunch = _prelaunch()
    plan = _plan()
    setup, *_ = _setup(plan)
    port = FakeInitialPort(setup)
    port.fail_method = "simulation.getTime"
    sink = MemoryTraceSink()
    with pytest.raises(TraciTransactionError) as caught:
        capture_initial_state_v05(
            port,
            trace_sink=sink,
            artifact_writer=MemoryArtifactWriter(),
            prelaunch_authority=prelaunch,
            tls_plan_authority=plan,
            tls_setup_evidence=setup,
            run_id=RUN_ID,
            scenario_pair_id=PAIR_ID,
            arm_id=ARM_ID,
        )
    assert caught.value.call_was_invoked is True
    assert caught.value.receipt_was_durable is True
    assert port.calls == [("simulation.getTime",)]
    assert len(sink.records) == 2
def _expected_setup_calls(plan):
    calls = []
    for tls_id in FROZEN_TLS_IDS:
        calls.append(
            (
                "trafficlight.setProgram",
                tls_id,
                plan.selected_program_id,
            )
        )
    for tls_id in FROZEN_TLS_IDS:
        calls.extend(
            (
                ("trafficlight.getProgram", tls_id),
                ("trafficlight.getPhase", tls_id),
                ("trafficlight.getRedYellowGreenState", tls_id),
                ("trafficlight.getNextSwitch", tls_id),
            )
        )
    return calls


def test_module_executes_fixed_tls_setup_sequence_before_capture() -> None:
    plan = _plan()
    setup, writer, sink, port, ledger, *_ = _setup(plan)
    assert port.calls == _expected_setup_calls(plan)
    assert len(port.calls) == 20
    assert len(sink.records) == 40
    assert setup.development_sequence_executed is True
    assert setup.gate_status is TLSSetupGateStatus.NOT_RUN
    assert ledger.entry_count == 2
    assert [row["artifact_name"] for row in writer.calls] == [
        TLS_SETUP_TRACE_ARTIFACT_NAME,
        TLS_SETUP_READBACK_EVIDENCE_ARTIFACT_NAME,
    ]


def test_tls_literals_are_deeply_immutable_and_match_independent_golden() -> None:
    assert module.frozen_tls_literal_sha256() == (
        "91cfb25c031d3abd675cdf9de82c4ed0e60b536a204fade33082fa10b8d91724"
    )
    with pytest.raises(TypeError):
        module.FROZEN_TLS_OFFSETS_MS["OFFSET_0"]["U1"] = 1
    with pytest.raises(TypeError):
        module.FROZEN_TLS_OFFSETS_MS["OFFSET_0"] = {}
    counterexample = module.frozen_tls_literal_payload()
    counterexample["offset_rows"][1]["tls_offsets_ms"][1]["offset_ms"] = 15_001
    assert hashlib.sha256(_canonical(counterexample)).hexdigest() != (
        module.FROZEN_TLS_LITERAL_SHA256
    )


def test_compiled_tls_report_is_bound_to_concrete_prelaunch_network() -> None:
    prelaunch = _prelaunch()
    plan = _plan()
    binding = module.build_compiled_tls_plan_binding(prelaunch, plan)
    report = json.loads(binding.compiled_tls_report_bytes)
    assert report["compiled_network_sha256"] == (
        prelaunch.mapping_bundle.compiled_network_sha256
    )
    assert len(report["compiled_tls_program_records"]) == 8
    changed = dict(report)
    changed["compiled_tls_program_records"] = list(
        report["compiled_tls_program_records"]
    )
    changed["compiled_tls_program_records"][0] = dict(
        changed["compiled_tls_program_records"][0]
    )
    changed["compiled_tls_program_records"][0]["offset_ms"] = 1
    raw = _canonical(changed)
    forged = module.CompiledTLSPlanBinding(
        binding.compiled_network_sha256,
        binding.mapping_bundle_sha256,
        binding.frozen_tls_literal_sha256,
        binding.static_tls_plan_sha256,
        raw,
        hashlib.sha256(raw).hexdigest(),
    )
    with pytest.raises(InitialStateEvidenceError, match="concrete network"):
        module._verify_compiled_tls_binding(
            forged,
            prelaunch=prelaunch,
            plan=plan,
        )


def test_self_constructed_receipt_is_not_development_ledger_evidence() -> None:
    setup, _, _, _, ledger, *_ = _setup(_plan())
    raw = b"forged\n"
    forged = _receipt(
        raw,
        artifact_name=ARM_INITIAL_STATE_EVIDENCE_ARTIFACT_NAME,
        relative_path=_path(ARM_INITIAL_STATE_EVIDENCE_ARTIFACT_NAME),
        record_count=1,
    )
    with pytest.raises(InitialStateEvidenceError, match="self-constructed"):
        ledger.assert_development_member(
            forged,
            raw,
            expected_parent_sha256=setup.durable_receipt.ledger_entry_sha256,
        )


def test_artifact_ledger_is_monotone_across_setup_and_capture() -> None:
    evidence, _, _, _, _, _, setup, _ = _capture()
    receipts = (
        setup.setup_trace_receipt,
        setup.durable_receipt,
        evidence.pre_first_step_capture_trace_receipt,
        evidence.durable_receipt,
    )
    assert [row.ledger_sequence for row in receipts] == [1, 2, 3, 4]
    assert receipts[0].parent_receipt_sha256 == (
        setup.artifact_ledger.genesis_sha256
    )
    for parent, child in zip(receipts[:-1], receipts[1:], strict=True):
        assert child.parent_receipt_sha256 == parent.ledger_entry_sha256


def test_writer_result_types_are_isolated_from_legacy_self_receipts() -> None:
    class LegacyWriter:
        def write_close_fsync_reopen_readback(self, **kwargs):
            artifact = kwargs["artifact"]
            receipt = _receipt(
                artifact,
                artifact_name=kwargs["artifact_name"],
                relative_path=kwargs["relative_path"],
                record_count=kwargs["record_count"],
            )
            return ArtifactWriteReadback(receipt, artifact)

    prelaunch = _prelaunch()
    plan = _plan()
    port = FakeInitialPort(plan=plan)
    identity = _identity()
    ledger = module.create_initial_state_artifact_ledger(
        port,
        ledger_id="ledger-type-isolation",
        prelaunch_authority=prelaunch,
        tls_plan_authority=plan,
        server_identity=identity,
        run_id=RUN_ID,
        scenario_pair_id=PAIR_ID,
        arm_id=ARM_ID,
    )
    with pytest.raises(
        InitialStateArtifactDurabilityError,
        match="non-exact result",
    ):
        module.execute_tls_setup_readback_v05(
            port,
            trace_sink=MemoryTraceSink(),
            artifact_writer=LegacyWriter(),
            artifact_ledger=ledger,
            prelaunch_authority=prelaunch,
            tls_plan_authority=plan,
            server_identity=identity,
            run_id=RUN_ID,
            scenario_pair_id=PAIR_ID,
            arm_id=ARM_ID,
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("server_id", "x" * 129),
        ("server_id", "gpu\u200d2"),
        ("session_id", "session\u2060x"),
        ("connection_id", "connection\x00x"),
    ],
)
def test_raw_execution_chain_rejects_overlong_and_unicode_cc_cf(
    field,
    value,
) -> None:
    values = {
        "server_runtime_lock_raw_bytes": RUNTIME_LOCK_RAW,
        "server_id": "gpu2-1",
        "process_id": 4101,
        "process_start_time_ns": 1_900_000_001,
        "session_id": "session-event",
        "connection_id": "connection-event",
        "launch_id": "launch-run-event",
        "run_id": RUN_ID,
        "scenario_pair_id": PAIR_ID,
        "arm_id": ARM_ID,
    }
    values[field] = value
    with pytest.raises((InitialStateEvidenceError, TypeError, ValueError)):
        module.build_development_execution_receipt_chain_bytes(**values)

def test_port_object_registry_is_replaced_by_raw_connection_receipts() -> None:
    prelaunch = _prelaunch()
    plan = _plan()
    port = FakeInitialPort(plan=plan)
    event = module.create_initial_state_artifact_ledger(
        port,
        ledger_id="ledger-event-once",
        prelaunch_authority=prelaunch,
        tls_plan_authority=plan,
        server_identity=_identity(run_id="run-event", arm_id="EVENT"),
        run_id="run-event",
        scenario_pair_id=PAIR_ID,
        arm_id="EVENT",
    )
    no_event = module.create_initial_state_artifact_ledger(
        port,
        ledger_id="ledger-no-event-independent",
        prelaunch_authority=prelaunch,
        tls_plan_authority=plan,
        server_identity=_identity(
            run_id="run-no-event",
            arm_id="NO_EVENT",
        ),
        run_id="run-no-event",
        scenario_pair_id=PAIR_ID,
        arm_id="NO_EVENT",
    )
    assert event.genesis_sha256 != no_event.genesis_sha256

def test_validated_replace_forgery_is_rejected_and_full_reverify_passes() -> None:
    evidence, *_ = _capture()
    with pytest.raises(TypeError, match="full byte verification"):
        replace(
            evidence,
            artifact_bytes=evidence.artifact_bytes[:-1] + b" \n",
        )
    rebuilt = module.full_reverify_initial_state_evidence(
        evidence,
        prelaunch_authority=_prelaunch(),
    )
    assert rebuilt.artifact_bytes == evidence.artifact_bytes


def test_pair_raw_bundles_reverify_then_return_not_implemented() -> None:
    event, *_ = _capture(run_id="run-event", arm_id="EVENT")
    no_event, *_ = _capture(
        run_id="run-no-event",
        arm_id="NO_EVENT",
    )
    event_raw = module.development_initial_state_raw_bundle_bytes(event)
    no_event_raw = module.development_initial_state_raw_bundle_bytes(no_event)
    pair = module.verify_independent_initial_state_pair_raw_bundles(
        event_raw,
        no_event_raw,
        event_prelaunch_authority=_prelaunch(),
        no_event_prelaunch_authority=_prelaunch(),
        event_tls_plan_authority=event.tls_plan_authority,
        no_event_tls_plan_authority=no_event.tls_plan_authority,
    )
    assert pair.bare_initial_state_record_bytes == (
        event.initial_state_record_canonical_json_bytes
    )
    assert pair.status == "NOT_IMPLEMENTED_FAIL_CLOSED"
    assert pair.evidence_role == "NON_AUTHORITATIVE_DEVELOPMENT_NOT_RUN"
    assert pair.first_step_action == "HOLD"
    assert pair.research_execution_authorized is False
    assert "FULL_COMPILED_NETWORK_ARTIFACT_AND_RECEIPT_RAW" in (
        pair.missing_raw_obligations
    )
    with pytest.raises(ValueError, match="fail-closed"):
        replace(pair, status="IMPLEMENTED")


def test_raw_bundle_tamper_is_rejected_before_pair_comparison() -> None:
    evidence, *_ = _capture()
    raw = module.development_initial_state_raw_bundle_bytes(evidence)
    changed = raw[:-2] + b" \n"
    with pytest.raises(InitialStateEvidenceError):
        module.reverify_development_initial_state_raw_bundle_bytes(
            changed,
            prelaunch_authority=_prelaunch(),
            tls_plan_authority=evidence.tls_plan_authority,
        )


def test_different_port_is_allowed_only_with_same_reverified_connection_chain() -> None:
    plan = _plan()
    setup, _, _, _, _, prelaunch, _ = _setup(plan)
    capture_port = FakeInitialPort(setup=setup)
    evidence = capture_initial_state_v05(
        capture_port,
        trace_sink=MemoryTraceSink(),
        artifact_writer=MemoryArtifactWriter(),
        prelaunch_authority=prelaunch,
        tls_plan_authority=plan,
        tls_setup_evidence=setup,
        run_id=RUN_ID,
        scenario_pair_id=PAIR_ID,
        arm_id=ARM_ID,
    )
    assert evidence.evidence_role == "NON_AUTHORITATIVE_DEVELOPMENT_NOT_RUN"


def _closed_two_entry_os_ledger(tmp_path):
    identity = _identity()
    store = module.OSInitialStateArtifactStore(tmp_path)
    with module.OSAppendOnlyArtifactLedger(
        store,
        ledger_id="os-ledger-event",
        genesis_sha256="a" * 64,
        server_identity=identity,
        relative_path="ledger/event.jsonl",
    ) as ledger:
        first = ledger.commit(
            artifact_name="first.json",
            relative_path="artifacts/first.json",
            artifact=b"{\"first\":true}\n",
            record_count=1,
        )
        second = ledger.commit(
            artifact_name="second.json",
            relative_path="artifacts/second.json",
            artifact=b"{\"second\":true}\n",
            record_count=1,
        )
        raw = ledger.raw_bytes
        assert ledger.evidence_role == module.DEVELOPMENT_EVIDENCE_ROLE
        assert ledger.provenance_status == (
            "UNSIGNED_HASH_LEDGER_DOES_NOT_PROVE_SERVER_ORIGIN_P1_HOLD"
        )
        assert ledger.server_origin_proven is False
        assert ledger.research_execution_authorized is False
        assert ledger.first_step_action == "HOLD"
    return identity, store, raw, first, second


def _write_identity_raw_files(tmp_path, identity) -> None:
    (tmp_path / "runtime-lock.raw").write_bytes(
        identity.server_runtime_lock_raw_bytes
    )
    (tmp_path / "execution-chain.raw").write_bytes(
        identity.execution_receipt_chain_raw_bytes
    )


def test_os_append_only_ledger_round_trips_and_reopens(tmp_path) -> None:
    identity, store, raw, first, second = _closed_two_entry_os_ledger(tmp_path)
    rebuilt = module.reverify_append_only_ledger_bytes(raw)
    assert rebuilt.entry_count == 2
    assert rebuilt.receipts == (first, second)
    assert second.parent_receipt_sha256 == first.ledger_entry_sha256

    with module.OSAppendOnlyArtifactLedger.open_existing(
        store,
        server_identity=identity,
        relative_path="ledger/event.jsonl",
    ) as reopened:
        assert reopened.raw_bytes == raw
        third = reopened.commit(
            artifact_name="third.json",
            relative_path="artifacts/third.json",
            artifact=b"{\"third\":true}\n",
            record_count=1,
        )
    rebuilt = module.reverify_append_only_ledger_bytes(
        store.read_ledger_bytes(relative_path="ledger/event.jsonl")
    )
    assert rebuilt.entry_count == 3
    assert rebuilt.receipts[-1] == third


def test_os_ledger_fresh_process_reopens_verifies_and_continues(tmp_path) -> None:
    identity, store, _, _, _ = _closed_two_entry_os_ledger(tmp_path)
    _write_identity_raw_files(tmp_path, identity)
    script = r"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd() / "src"))
import cascade_pinn.sumo.initial_state_v05 as module
root = Path(sys.argv[1])
identity = module.ServerExecutionIdentity(
    (root / "runtime-lock.raw").read_bytes(),
    (root / "execution-chain.raw").read_bytes(),
)
store = module.OSInitialStateArtifactStore(root)
with module.OSAppendOnlyArtifactLedger.open_existing(
    store,
    server_identity=identity,
    relative_path="ledger/event.jsonl",
) as ledger:
    ledger.commit(
        artifact_name="fresh-process.json",
        relative_path="artifacts/fresh-process.json",
        artifact=b"{\"fresh_process\":true}\n",
        record_count=1,
    )
"""
    completed = subprocess.run(
        [sys.executable, "-B", "-c", script, str(tmp_path)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    raw = store.read_ledger_bytes(relative_path="ledger/event.jsonl")
    rebuilt = module.reverify_append_only_ledger_bytes(raw)
    assert rebuilt.entry_count == 3
    assert rebuilt.receipts[-1].artifact_name == "fresh-process.json"

    with module.OSAppendOnlyArtifactLedger.open_existing(
        store,
        server_identity=identity,
        relative_path="ledger/event.jsonl",
    ) as resumed:
        resumed.commit(
            artifact_name="parent-resume.json",
            relative_path="artifacts/parent-resume.json",
            artifact=b"{\"parent_resume\":true}\n",
            record_count=1,
        )
    final = module.reverify_append_only_ledger_bytes(
        store.read_ledger_bytes(relative_path="ledger/event.jsonl")
    )
    assert final.entry_count == 4


def test_os_ledger_rejects_concurrent_process_writer(tmp_path) -> None:
    identity = _identity()
    store = module.OSInitialStateArtifactStore(tmp_path)
    ledger = module.OSAppendOnlyArtifactLedger(
        store,
        ledger_id="os-ledger-concurrent",
        genesis_sha256="b" * 64,
        server_identity=identity,
        relative_path="ledger/concurrent.jsonl",
    )
    _write_identity_raw_files(tmp_path, identity)
    script = r"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd() / "src"))
import cascade_pinn.sumo.initial_state_v05 as module
root = Path(sys.argv[1])
identity = module.ServerExecutionIdentity(
    (root / "runtime-lock.raw").read_bytes(),
    (root / "execution-chain.raw").read_bytes(),
)
store = module.OSInitialStateArtifactStore(root)
try:
    module.OSAppendOnlyArtifactLedger.open_existing(
        store,
        server_identity=identity,
        relative_path="ledger/concurrent.jsonl",
    )
except module.InitialStateArtifactDurabilityError as error:
    if error.failure_stage == "ledger_single_writer_lock":
        raise SystemExit(0)
    raise
raise SystemExit(7)
"""
    try:
        completed = subprocess.run(
            [sys.executable, "-B", "-c", script, str(tmp_path)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        assert completed.returncode == 0, completed.stderr
    finally:
        ledger.close()

    with module.OSAppendOnlyArtifactLedger.open_existing(
        store,
        server_identity=identity,
        relative_path="ledger/concurrent.jsonl",
    ):
        pass


def test_ledger_rejects_truncated_duplicate_half_line_and_reorder(tmp_path) -> None:
    _, _, raw, _, _ = _closed_two_entry_os_ledger(tmp_path)
    lines = raw.splitlines(keepends=True)
    corruptions = {
        "truncated_tail": raw[:-1],
        "duplicate_tail": raw + lines[-1],
        "crash_half_line": raw + b'{\"record_type\":\"ARTIFACT\"',
        "reordered_entries": lines[0] + lines[2] + lines[1],
    }
    for corrupted in corruptions.values():
        with pytest.raises(InitialStateEvidenceError):
            module.reverify_append_only_ledger_bytes(corrupted)


def test_event_no_event_process_and_session_raw_receipts_differ() -> None:
    event_identity = _identity(run_id="run-event", arm_id="EVENT")
    no_event_identity = _identity(
        run_id="run-no-event",
        arm_id="NO_EVENT",
    )
    event = module.reverify_development_execution_receipt_chain_bytes(
        event_identity.execution_receipt_chain_raw_bytes,
        server_runtime_lock_raw_bytes=RUNTIME_LOCK_RAW,
    )
    no_event = module.reverify_development_execution_receipt_chain_bytes(
        no_event_identity.execution_receipt_chain_raw_bytes,
        server_runtime_lock_raw_bytes=RUNTIME_LOCK_RAW,
    )
    assert event.process_receipt_raw_bytes != no_event.process_receipt_raw_bytes
    assert event.session_receipt_raw_bytes != no_event.session_receipt_raw_bytes
    assert (event.run_id, event.arm_id) == ("run-event", "EVENT")
    assert (no_event.run_id, no_event.arm_id) == (
        "run-no-event",
        "NO_EVENT",
    )


def test_raw_bundle_builder_reverifies_despite_visible_construction_marker() -> None:
    evidence, *_ = _capture()
    forged = replace(
        evidence,
        artifact_bytes=evidence.artifact_bytes[:-2] + b" \n",
        _validation_seal=module._VALIDATION_SEAL,
    )
    assert type(forged) is ValidatedInitialStateEvidence
    with pytest.raises(InitialStateEvidenceError):
        module.development_initial_state_raw_bundle_bytes(forged)


def test_public_raw_parser_enforces_all_json_resource_caps(monkeypatch) -> None:
    with monkeypatch.context() as patch:
        patch.setattr(module, "MAX_INITIAL_STATE_RAW_BYTES", 7)
        with pytest.raises(InitialStateEvidenceError, match="byte cap"):
            module.reverify_durable_artifact_receipt_raw_bytes(b'{\"x\":0}\n')

    depth = module.MAX_INITIAL_STATE_JSON_DEPTH + 1
    nested = b'{\"x\":' + (b"[" * depth) + b"0" + (b"]" * depth) + b"}\n"
    with pytest.raises(InitialStateEvidenceError) as captured:
        module.reverify_durable_artifact_receipt_raw_bytes(nested)
    assert "depth cap" in str(captured.value.__cause__)

    with monkeypatch.context() as patch:
        patch.setattr(module, "MAX_INITIAL_STATE_JSON_NODES", 2)
        with pytest.raises(InitialStateEvidenceError) as captured:
            module.reverify_durable_artifact_receipt_raw_bytes(
                b'{\"a\":0,\"b\":0}\n'
            )
        assert "node cap" in str(captured.value.__cause__)

    with monkeypatch.context() as patch:
        patch.setattr(module, "MAX_INITIAL_STATE_JSON_STRING_UTF8_BYTES", 3)
        with pytest.raises(InitialStateEvidenceError) as captured:
            module.reverify_durable_artifact_receipt_raw_bytes(
                b'{\"x\":\"four\"}\n'
            )
        assert "string byte cap" in str(captured.value.__cause__)

    with monkeypatch.context() as patch:
        patch.setattr(module, "MAX_INITIAL_STATE_JSON_CONTAINER_ITEMS", 1)
        with pytest.raises(InitialStateEvidenceError, match="cardinality cap"):
            module.reverify_durable_artifact_receipt_raw_bytes(
                b'{\"a\":0,\"b\":0}\n'
            )


def test_public_raw_parser_rejects_5000_digit_integer() -> None:
    raw = b'{\"x\":' + (b"9" * 5000) + b"}\n"
    with pytest.raises(InitialStateEvidenceError, match="integer digit cap"):
        module.reverify_durable_artifact_receipt_raw_bytes(raw)


@pytest.mark.parametrize(
    "failure_type",
    [MemoryError, OverflowError, RecursionError, UnicodeError],
)
def test_public_raw_parser_normalizes_resource_failures(
    monkeypatch,
    failure_type,
) -> None:
    def fail_loads(*args, **kwargs):
        raise failure_type("injected parser failure")

    monkeypatch.setattr(module.json, "loads", fail_loads)
    with pytest.raises(InitialStateEvidenceError) as captured:
        module.reverify_durable_artifact_receipt_raw_bytes(b"{}\n")
    assert isinstance(captured.value.__cause__, failure_type)


def test_source_and_test_have_exact_terminal_lf() -> None:
    paths = (
        ROOT / "src" / "cascade_pinn" / "sumo" / "initial_state_v05.py",
        ROOT / "tests" / "sumo" / "test_initial_state_v05.py",
    )
    for path in paths:
        raw = path.read_bytes()
        assert raw.endswith(b"\n")
        assert not raw.endswith(b"\n\n")

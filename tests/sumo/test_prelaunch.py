from __future__ import annotations

import hashlib
import struct
from dataclasses import replace
from xml.etree import ElementTree

import pytest

from cascade_pinn.sumo.event_adapter import (
    TraceDurabilityError,
    TraceFlushAck,
    TraceRecordType,
    TraciTransactionError,
)
from cascade_pinn.sumo.prelaunch import (
    BASELINE_ARTIFACT_NAME,
    PRELAUNCH_TRACE_RECORD_COUNT,
    RUNTIME_OPTION_ARTIFACT_NAME,
    TRACE_ARTIFACT_NAME,
    PrelaunchArtifactReceipt,
    PrelaunchEvidenceError,
    ValidatedPrelaunchAuthority,
    capture_prelaunch_authority,
)
from cascade_pinn.sumo.runtime_options import FROZEN_RUNTIME_OPTIONS


CONTRACT = "e" * 64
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
TLS = ("U1", "L1", "U2", "L2")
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
            ElementTree.SubElement(
                edge,
                "lane",
                {"id": f"{edge_id}_{index}"},
            )
    for node_id in ("U0", "U1", "U2", "U3", "L0", "L1", "L2", "L3"):
        attributes = {"id": node_id}
        if node_id in TLS:
            attributes["intLanes"] = " ".join(
                f":{node_id}_{index}_0" for index in range(3)
            )
        junction = ElementTree.SubElement(root, "junction", attributes)
        if node_id in TLS:
            for index in range(3):
                ElementTree.SubElement(
                    junction,
                    "request",
                    {"index": str(index), "response": "000", "foes": "000"},
                )
    for (
        _,
        tls_id,
        source,
        source_lane,
        target,
        target_lane,
        link_index,
        via,
    ) in MOVEMENTS:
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
    for tls_id in TLS:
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
    def __init__(self, fail_at: int | None = None) -> None:
        self.fail_at = fail_at
        self.records = []

    def append_and_flush(self, record):
        if len(self.records) == self.fail_at:
            raise OSError("injected trace flush failure")
        self.records.append(record)
        return TraceFlushAck(
            record.trace_sequence,
            record.record_sha256,
            True,
        )


class MemoryArtifactWriter:
    def __init__(
        self,
        forge_name: str | None = None,
        *,
        acknowledged: bool = True,
        closed: bool = True,
    ) -> None:
        self.forge_name = forge_name
        self.acknowledged = acknowledged
        self.closed = closed
        self.artifacts: dict[str, bytes] = {}

    def write_and_close(
        self,
        *,
        artifact_name,
        relative_path,
        artifact,
        record_count,
    ):
        self.artifacts[artifact_name] = artifact
        digest = hashlib.sha256(artifact).hexdigest()
        if artifact_name == self.forge_name:
            digest = "0" * 64
        return PrelaunchArtifactReceipt(
            artifact_name,
            relative_path,
            len(artifact),
            record_count,
            digest,
            self.acknowledged,
            self.closed,
        )


class FakePort:
    def __init__(self, option_overrides=None, return_overrides=None) -> None:
        self.options = {
            spec.option_name: spec.raw_argument
            for spec in FROZEN_RUNTIME_OPTIONS
        }
        self.options.update(option_overrides or {})
        self.return_overrides = return_overrides or {}
        self.calls: list[tuple[str, str]] = []

    def get_option(self, option_name):
        self.calls.append(("get_option", option_name))
        return self.return_overrides.get(
            ("get_option", option_name),
            self.options[option_name],
        )

    def get_allowed(self, lane_id):
        self.calls.append(("get_allowed", lane_id))
        return self.return_overrides.get(
            ("get_allowed", lane_id),
            ("passenger",),
        )

    def get_disallowed(self, lane_id):
        self.calls.append(("get_disallowed", lane_id))
        return self.return_overrides.get(
            ("get_disallowed", lane_id),
            (),
        )

    def get_max_speed(self, lane_id):
        self.calls.append(("get_max_speed", lane_id))
        defaults = {"u_c_0": 12.5, "u_c_1": 13.89}
        return self.return_overrides.get(
            ("get_max_speed", lane_id),
            defaults[lane_id],
        )


def _capture(port=None, trace=None, writer=None):
    selected_port = FakePort() if port is None else port
    selected_trace = MemoryTraceSink() if trace is None else trace
    selected_writer = MemoryArtifactWriter() if writer is None else writer
    authority = capture_prelaunch_authority(
        selected_port,
        trace_sink=selected_trace,
        artifact_writer=selected_writer,
        contract_sha256=CONTRACT,
        compiled_network_xml=_network(),
        netconvert_version="1.25.0",
    )
    return authority, selected_port, selected_trace, selected_writer


def _expected_calls():
    calls = [
        ("get_option", spec.option_name)
        for spec in FROZEN_RUNTIME_OPTIONS
    ]
    for lane_id in ("u_c_0", "u_c_1"):
        calls.extend(
            (
                ("get_allowed", lane_id),
                ("get_disallowed", lane_id),
                ("get_max_speed", lane_id),
            )
        )
    return calls


def test_success_is_exact_15_calls_30_records_and_direct_plan_authority() -> None:
    authority, port, trace, writer = _capture()

    assert type(authority) is ValidatedPrelaunchAuthority
    assert port.calls == _expected_calls()
    assert len(port.calls) == 15
    assert authority.trace_record_count == PRELAUNCH_TRACE_RECORD_COUNT
    assert authority.prelaunch_traci_trace_record_count == 30
    assert authority.prelaunch_traci_trace_head_sha256 == (
        authority.trace_head_sha256
    )
    assert authority.trace_head_sha256 == trace.records[-1].record_sha256
    assert trace.records[0].previous_record_sha256 == CONTRACT
    assert [row.record_type for row in trace.records] == [
        (
            TraceRecordType.CALL_INTENT
            if index % 2 == 0
            else TraceRecordType.CALL_RECEIPT
        )
        for index in range(30)
    ]
    assert authority.mapping_bundle.mapping_bundle_sha256
    assert authority.runtime_option_evidence.readback_sha256
    assert set(writer.artifacts) == {
        RUNTIME_OPTION_ARTIFACT_NAME,
        BASELINE_ARTIFACT_NAME,
        TRACE_ARTIFACT_NAME,
    }
    assert writer.artifacts[TRACE_ARTIFACT_NAME] == authority.trace_artifact


def test_speed_is_bound_bit_exactly_and_rerun_is_deterministic() -> None:
    first, _, _, _ = _capture()
    second, _, _, _ = _capture()

    records = first.mapping_bundle.event_lane_baseline_records
    assert [row.max_speed_ieee754_hex for row in records] == [
        struct.pack(">d", value).hex() for value in (12.5, 13.89)
    ]
    assert first.runtime_option_artifact == second.runtime_option_artifact
    assert first.baseline_artifact == second.baseline_artifact
    assert first.trace_artifact == second.trace_artifact
    assert first.trace_head_sha256 == second.trace_head_sha256


def test_intent_flush_failure_prevents_the_call() -> None:
    port = FakePort()
    with pytest.raises(TraceDurabilityError):
        _capture(port=port, trace=MemoryTraceSink(fail_at=0))
    assert port.calls == []


def test_receipt_flush_failure_never_retries_or_continues() -> None:
    port = FakePort()
    with pytest.raises(TraciTransactionError) as captured:
        _capture(port=port, trace=MemoryTraceSink(fail_at=1))
    assert captured.value.call_was_invoked is True
    assert captured.value.receipt_was_durable is False
    assert port.calls == [("get_option", "route-steps")]


def test_option_mismatch_stops_before_lane_baseline_calls() -> None:
    port = FakePort(option_overrides={"scale": "0.5"})
    with pytest.raises(ValueError, match="scale"):
        _capture(port=port)
    assert port.calls == _expected_calls()[:9]


def test_exact_return_types_are_required_without_retry() -> None:
    port = FakePort(
        return_overrides={("get_allowed", "u_c_0"): ["passenger"]}
    )
    with pytest.raises(TypeError, match="exact tuple"):
        _capture(port=port)
    assert port.calls == _expected_calls()[:10]


def test_forged_or_unclosed_artifact_ack_is_fail_closed() -> None:
    port = FakePort()
    with pytest.raises(PrelaunchEvidenceError, match="does not bind"):
        _capture(
            port=port,
            writer=MemoryArtifactWriter(
                forge_name=RUNTIME_OPTION_ARTIFACT_NAME
            ),
        )
    assert port.calls == _expected_calls()[:9]

    with pytest.raises(PrelaunchEvidenceError, match="does not bind"):
        _capture(writer=MemoryArtifactWriter(closed=False))


def test_authority_rejects_bom_head_and_receipt_forgery() -> None:
    authority, _, _, _ = _capture()
    with pytest.raises(ValueError, match="BOM"):
        replace(
            authority,
            trace_artifact=b"\xef\xbb\xbf" + authority.trace_artifact,
        )
    with pytest.raises(ValueError, match="head"):
        replace(authority, trace_head_sha256="0" * 64)
    forged = replace(
        authority.trace_artifact_receipt,
        acknowledged=False,
    )
    with pytest.raises(PrelaunchEvidenceError, match="does not bind"):
        replace(authority, trace_artifact_receipt=forged)

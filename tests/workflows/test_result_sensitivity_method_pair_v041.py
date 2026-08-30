from __future__ import annotations

import hashlib
import importlib.util
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from scripts.remote import verify_result_sensitivity_method_pair_v041 as module
from scripts.remote.compute_audit_common import (
    ComputeAuditError,
    canonical_json_bytes,
    load_json_bytes,
    sha256_bytes,
    sha256_value,
)

ROOT = Path(__file__).resolve().parents[2]
V04_CONTRACT_RAW = (
    ROOT / "configs/environments/result_sensitivity_method_pair_contract_v0.4.json"
).read_bytes()
V041_CONTRACT_RAW = (
    ROOT
    / "configs/environments/"
    / "result_sensitivity_method_pair_aggregation_fence_contract_v0.4.1.json"
).read_bytes()


def _load_test_module(name: str, relative_path: str) -> Any:
    path = ROOT / relative_path
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise AssertionError(f"cannot load test helper {relative_path}")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


V04_HELPERS = _load_test_module(
    "result_sensitivity_method_pair_v041_helpers",
    "tests/workflows/test_result_sensitivity_method_pair_v04.py",
)
COMPUTE_HELPERS = V04_HELPERS.COMPUTE_HELPERS


def _sha(label: str) -> str:
    return hashlib.sha256(label.encode("ascii")).hexdigest()


def _fresh_pair() -> tuple[dict[str, Any], dict[str, Any]]:
    candidate = V04_HELPERS.V03_HELPERS._fixture_with_real_compute_v03_environment()
    baseline = V04_HELPERS.V03_HELPERS._fixture_with_real_compute_v03_environment()
    return V04_HELPERS._fresh_pair((candidate, baseline))


def _change_verified_allocation_identity(fixture: dict[str, Any], *, execution_id: str) -> None:
    old = fixture["evidence"][execution_id]
    pre = load_json_bytes(old.pre_raw, name="test PRE", require_canonical=True)
    post = load_json_bytes(old.post_raw, name="test POST", require_canonical=True)
    changed_mountinfo = _sha(f"v041-allocation-drift-{execution_id}")
    for receipt in (pre, post):
        receipt["allocation_identity"]["execution_boundary"]["mountinfo_sha256"] = changed_mountinfo
        COMPUTE_HELPERS._refresh_receipt(receipt)
    pre_raw = canonical_json_bytes(pre)
    post_raw = canonical_json_bytes(post)

    workload = load_json_bytes(
        old.workload_raw, name="test workload receipt", require_canonical=True
    )
    workload["pre_receipt_sha256"] = sha256_bytes(pre_raw)
    workload["post_receipt_sha256"] = sha256_bytes(post_raw)
    workload["workload_receipt_sha256"] = sha256_value(
        {key: value for key, value in workload.items() if key != "workload_receipt_sha256"}
    )
    workload_raw = canonical_json_bytes(workload)

    work_count = load_json_bytes(
        old.work_count_receipt_raw,
        name="test work-count receipt",
        require_canonical=True,
    )
    work_count["allocation_identity_sha256"] = pre["allocation_identity_sha256"]
    work_count["workload_receipt_sha256"] = sha256_bytes(workload_raw)
    work_count_raw = canonical_json_bytes(work_count)
    fixture["evidence"][execution_id] = replace(
        old,
        pre_raw=pre_raw,
        workload_raw=workload_raw,
        post_raw=post_raw,
        work_count_receipt_raw=work_count_raw,
    )

    execution = next(
        row for row in fixture["plan"]["executions"] if row["execution_id"] == execution_id
    )
    execution["expected_pre_raw_sha256"] = sha256_bytes(pre_raw)
    execution["expected_post_raw_sha256"] = sha256_bytes(post_raw)
    execution["expected_workload_receipt_sha256"] = sha256_bytes(workload_raw)
    execution["work_count_receipt_raw_sha256"] = sha256_bytes(work_count_raw)


def _verify(
    plan_raw: bytes, evidence: module.MethodPairEvidence, *, contract_raw: bytes = V041_CONTRACT_RAW
) -> dict[str, Any]:
    return module.verify_method_pair(
        method_pair_plan_raw=plan_raw,
        evidence=evidence,
        method_pair_contract_raw=V04_CONTRACT_RAW,
        aggregation_fence_contract_raw=contract_raw,
    )


def _select(
    report: dict[str, Any],
    *,
    stratum: str,
    plan_raw: bytes,
    evidence: module.MethodPairEvidence,
) -> tuple[dict[str, Any], ...]:
    return module.select_single_stratum_effect_rows(
        report,
        aggregation_stratum_sha256=stratum,
        method_pair_plan_raw=plan_raw,
        evidence=evidence,
        method_pair_contract_raw=V04_CONTRACT_RAW,
        aggregation_fence_contract_raw=V041_CONTRACT_RAW,
    )


def test_v041_binds_replayed_allocation_and_forbids_naive_pooling() -> None:
    candidate, baseline = _fresh_pair()
    plan_raw, evidence = V04_HELPERS._assemble(candidate, baseline)
    report = _verify(plan_raw, evidence)

    assert report["schema_version"] == module.REPORT_SCHEMA_VERSION
    assert report["diagnostic_aggregation_fence_replay_pass"] is True
    assert report["aggregation_disposition"] == "STRATIFIED_DIAGNOSTIC_ONLY"
    assert report["allocation_identity_binding_source"] == (
        "FRESH_PRODUCTION_V03_SUBMITTED_SELF_RECORDED_RAW_REPLAY"
    )
    assert report["allocation_identity_binding_count"] == 12
    assert len(report["allocation_identity_bindings"]) == 12
    assert report["naive_pooling_allowed"] is False
    assert report["cross_environment_pooling_authorized"] is False
    assert report["pooled_scientific_inference_supported"] is False
    assert report["allocation_identity_external_attestation_established"] is False
    assert report["runtime_import_source_closure_external_attestation_established"] is False
    assert report["submitted_self_recorded_allocation_receipts_only"] is True
    assert report["selector_fresh_raw_evidence_replay_required"] is True
    assert report["replay_source_closure"] == list(module.REPLAY_SOURCE_CLOSURE)
    assert report["legacy_v04_report_accepted_for_aggregation"] is False
    assert report["cross_environment_effect_rows_emitted"] is False
    assert "paired_method_effects" not in report
    assert "method_by_environment_interactions" not in report
    assert "diagnostic_mode_authorized_scientific_input_byte_replay_pass" not in report
    assert report["diagnostic_scientific_input_byte_replay_pass"] is True
    assert len(report["stratified_paired_method_effects"]) == 12
    assert all(
        "allocation_identity_sha256" in row and "aggregation_stratum_sha256" in row
        for row in report["stratified_paired_method_effects"]
    )
    for field in module.NONAUTHORIZING_FALSE_FIELDS:
        assert report[field] is False

    stratum = report["stratified_paired_method_effects"][0]["aggregation_stratum_sha256"]
    selected = _select(report, stratum=stratum, plan_raw=plan_raw, evidence=evidence)
    assert selected
    assert {row["aggregation_stratum_sha256"] for row in selected} == {stratum}


def test_v041_rejects_allocation_drift_that_historical_v04_did_not_bind() -> None:
    candidate, baseline = _fresh_pair()
    changed_execution_id = sorted(baseline["evidence"])[0]
    _change_verified_allocation_identity(baseline, execution_id=changed_execution_id)
    plan_raw, evidence = V04_HELPERS._assemble(candidate, baseline)

    legacy_report = V04_HELPERS._verify(plan_raw, evidence)
    assert legacy_report["diagnostic_method_pair_replay_pass"] is True
    with pytest.raises(
        ComputeAuditError,
        match="common environment drifted: allocation_identity_sha256",
    ):
        _verify(plan_raw, evidence)


def test_v041_rejects_any_contract_byte_mutation() -> None:
    candidate, baseline = _fresh_pair()
    plan_raw, evidence = V04_HELPERS._assemble(candidate, baseline)

    with pytest.raises(ComputeAuditError, match="pinned v0.4.1 bytes"):
        _verify(plan_raw, evidence, contract_raw=V041_CONTRACT_RAW + b"\n")


def test_v041_rejects_unknown_upstream_authority_field(monkeypatch: pytest.MonkeyPatch) -> None:
    candidate, baseline = _fresh_pair()
    plan_raw, evidence = V04_HELPERS._assemble(candidate, baseline)
    original = module.v04.verify_method_pair

    def injected(*args: Any, **kwargs: Any) -> dict[str, Any]:
        report = original(*args, **kwargs)
        report["scientific_submission_authorized"] = True
        return report

    monkeypatch.setattr(module.v04, "verify_method_pair", injected)
    with pytest.raises(ComputeAuditError, match="upstream v0.4 report keys differ"):
        _verify(plan_raw, evidence)


def test_v041_rejects_mixed_stratum_effect_rows() -> None:
    candidate, baseline = _fresh_pair()
    plan_raw, evidence = V04_HELPERS._assemble(candidate, baseline)
    report = _verify(plan_raw, evidence)
    rows = report["stratified_paired_method_effects"]
    first = rows[0]
    second = next(
        row
        for row in rows[1:]
        if row["aggregation_stratum_sha256"] != first["aggregation_stratum_sha256"]
    )
    with pytest.raises(ComputeAuditError, match="cross-stratum or cross-allocation"):
        module._validate_single_stratum_effect_rows((first, second))


def test_v041_supports_multiple_metrics_per_execution_binding() -> None:
    candidate, baseline = _fresh_pair()
    plan_raw, evidence = V04_HELPERS._assemble(candidate, baseline)
    upstream = V04_HELPERS._verify(plan_raw, evidence)
    successor = _verify(plan_raw, evidence)
    copied = load_json_bytes(
        canonical_json_bytes(upstream), name="copied v0.4 report", require_canonical=True
    )
    second_metric = dict(copied["paired_method_effects"][0])
    second_metric["metric_id"] = "secondary_metric"
    copied["paired_method_effects"].append(second_metric)
    rows = module._derive_stratified_effect_rows(
        upstream_report=copied,
        bindings=successor["allocation_identity_bindings"],
    )
    assert len(rows) == len(upstream["paired_method_effects"]) + 1
    assert {row["metric_id"] for row in rows if row["cell_id"] == second_metric["cell_id"]} >= {
        second_metric["metric_id"],
        upstream["paired_method_effects"][0]["metric_id"],
    }


def test_v041_consumer_rejects_invalid_effect_hex_before_replay() -> None:
    candidate, baseline = _fresh_pair()
    plan_raw, evidence = V04_HELPERS._assemble(candidate, baseline)
    report = _verify(plan_raw, evidence)
    tampered = load_json_bytes(
        canonical_json_bytes(report), name="copied v0.4.1 report", require_canonical=True
    )
    tampered["stratified_paired_method_effects"][0]["candidate_value_hex"] = "NOT_A_HEX_FLOAT"
    tampered["stratified_paired_method_effects_sha256"] = sha256_value(
        tampered["stratified_paired_method_effects"]
    )
    stratum = tampered["stratified_paired_method_effects"][0]["aggregation_stratum_sha256"]
    with pytest.raises(ComputeAuditError, match="binary64 hex encoding"):
        _select(
            tampered,
            stratum=stratum,
            plan_raw=plan_raw,
            evidence=evidence,
        )


def test_v041_selector_replays_raw_evidence_against_collapsed_stratum_report() -> None:
    candidate, baseline = _fresh_pair()
    plan_raw, evidence = V04_HELPERS._assemble(candidate, baseline)
    report = _verify(plan_raw, evidence)
    tampered = load_json_bytes(
        canonical_json_bytes(report), name="copied v0.4.1 report", require_canonical=True
    )
    fake_stratum = _sha("collapsed-stratum")
    fake_allocation = _sha("collapsed-allocation")
    for binding in tampered["allocation_identity_bindings"]:
        binding["aggregation_stratum_sha256"] = fake_stratum
        binding["allocation_identity_sha256"] = fake_allocation
    for row in tampered["stratified_paired_method_effects"]:
        row["aggregation_stratum_sha256"] = fake_stratum
        row["allocation_identity_sha256"] = fake_allocation
    tampered["allocation_identity_binding_sha256"] = sha256_value(
        tampered["allocation_identity_bindings"]
    )
    tampered["stratified_paired_method_effects_sha256"] = sha256_value(
        tampered["stratified_paired_method_effects"]
    )
    tampered["aggregation_stratum_count"] = 1
    with pytest.raises(ComputeAuditError, match="differs from fresh raw-evidence replay"):
        _select(
            tampered,
            stratum=fake_stratum,
            plan_raw=plan_raw,
            evidence=evidence,
        )


def test_v041_consumer_rejects_duplicated_effect_weight() -> None:
    candidate, baseline = _fresh_pair()
    plan_raw, evidence = V04_HELPERS._assemble(candidate, baseline)
    report = _verify(plan_raw, evidence)
    tampered = load_json_bytes(
        canonical_json_bytes(report), name="copied v0.4.1 report", require_canonical=True
    )
    tampered["stratified_paired_method_effects"].append(
        dict(tampered["stratified_paired_method_effects"][0])
    )
    tampered["stratified_paired_method_effect_count"] += 1
    tampered["stratified_paired_method_effects_sha256"] = sha256_value(
        tampered["stratified_paired_method_effects"]
    )
    with pytest.raises(ComputeAuditError, match="repeat a binding key"):
        _select(
            tampered,
            stratum=tampered["stratified_paired_method_effects"][0]["aggregation_stratum_sha256"],
            plan_raw=plan_raw,
            evidence=evidence,
        )


def test_v041_aggregation_consumer_rejects_legacy_v04_report() -> None:
    candidate, baseline = _fresh_pair()
    plan_raw, evidence = V04_HELPERS._assemble(candidate, baseline)
    legacy_report = V04_HELPERS._verify(plan_raw, evidence)
    with pytest.raises(ComputeAuditError, match="v0.4.1 report keys differ"):
        _select(
            legacy_report,
            stratum=_sha("irrelevant-stratum"),
            plan_raw=plan_raw,
            evidence=evidence,
        )


def test_v041_synchronized_self_recorded_receipts_are_not_external_attestation() -> None:
    candidate, baseline = _fresh_pair()
    execution_id = sorted(candidate["evidence"])[0]
    _change_verified_allocation_identity(candidate, execution_id=execution_id)
    _change_verified_allocation_identity(baseline, execution_id=execution_id)
    plan_raw, evidence = V04_HELPERS._assemble(candidate, baseline)
    report = _verify(plan_raw, evidence)
    assert report["diagnostic_aggregation_fence_replay_pass"] is True
    assert report["allocation_identity_external_attestation_established"] is False
    assert "ALLOCATION_IDENTITY_EXTERNAL_ATTESTATION_NOT_ESTABLISHED" in report["reason_codes"]


def test_v041_pins_upstream_verifier_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    candidate, baseline = _fresh_pair()
    plan_raw, evidence = V04_HELPERS._assemble(candidate, baseline)
    altered = tmp_path / "verify_result_sensitivity_method_pair_v04.py"
    altered.write_bytes(Path(module.v04.__file__).read_bytes() + b"\n")
    monkeypatch.setattr(module.v04, "__file__", str(altered))
    with pytest.raises(ComputeAuditError, match="source differs from pinned bytes"):
        _verify(plan_raw, evidence)


def test_v041_pins_the_replay_source_closure(monkeypatch: pytest.MonkeyPatch) -> None:
    changed = tuple(dict(row) for row in module.REPLAY_SOURCE_CLOSURE)
    changed[0]["sha256"] = _sha("changed-source")
    monkeypatch.setattr(module, "REPLAY_SOURCE_CLOSURE", changed)
    with pytest.raises(ComputeAuditError, match="replay source closure differs"):
        module._validate_replay_source_closure()


def test_v041_cli_help_is_a_real_successor_entrypoint(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        module.main(["--help"])
    assert exc_info.value.code == 0
    assert "v0.4.1" in capsys.readouterr().out


def test_v041_contract_hash_and_non_authorizing_policy_are_pinned() -> None:
    assert sha256_bytes(V041_CONTRACT_RAW) == (module.EXPECTED_AGGREGATION_FENCE_CONTRACT_SHA256)
    contract = load_json_bytes(V041_CONTRACT_RAW, name="v0.4.1 contract", require_canonical=False)
    assert contract["aggregation_policy"]["naive_pooling_allowed"] is False
    assert contract["aggregation_policy"]["common_environment_fields"][-1] == (
        "allocation_identity_sha256"
    )
    assert (
        contract["aggregation_policy"][
            "submitted_self_recorded_receipts_establish_external_attestation"
        ]
        is False
    )
    assert contract["upstream_v04"]["verifier_source_sha256"] == (
        module.EXPECTED_UPSTREAM_V04_VERIFIER_SHA256
    )
    assert contract["upstream_v04"]["replay_source_closure"] == list(module.REPLAY_SOURCE_CLOSURE)
    assert contract["aggregation_policy"]["selector_requires_fresh_raw_evidence_replay"] is True
    assert all(
        value is False
        for key, value in contract["admission_policy"].items()
        if key != "diagnostic_aggregation_fence_replay_can_pass"
    )

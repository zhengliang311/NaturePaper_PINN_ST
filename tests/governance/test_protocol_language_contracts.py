from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Any

from ruamel.yaml import YAML

ROOT = Path(__file__).resolve().parents[2]
PLAN = ROOT / "极端扰动下城市路网级联_机制-物理智能测量双核心科学研究方案_v2.2.md"
SOP = ROOT / "极端扰动路网级联_机制-物理智能测量双轨统一执行管线SOP_v2.2.md"


def _yaml(relative_path: str) -> dict[str, Any]:
    document = YAML(typ="safe").load(
        (ROOT / relative_path).read_text(encoding="utf-8")
    )
    assert isinstance(document, dict)
    return document


def test_project_freeze_distinguishes_history_from_current_non_authorizing_draft() -> None:
    document = _yaml("configs/governance/project_freeze.yaml")
    records = document["source_documents"]
    assert isinstance(records, list)

    current = {
        record["lineage_role"]: record
        for record in records
        if str(record.get("lineage_role", "")).startswith("CURRENT_V2_2_")
    }
    assert set(current) == {
        "CURRENT_V2_2_PROTOCOL_DRAFT",
        "CURRENT_V2_2_EXECUTION_DRAFT",
    }
    for record in current.values():
        assert record["sha256"] == "TBD"
        assert record["binding_status"] == "PATH_BOUND_EXACT_HASH_TBD_UNTIL_FREEZE"
        assert "NOT_FROZEN_NONAUTHORIZING" in record["authority_status"]

    historical = [
        record
        for record in records
        if str(record.get("lineage_role", "")).startswith("HISTORICAL_V2_1_")
    ]
    assert len(historical) == 3
    assert all(re.fullmatch(r"[0-9a-f]{64}", record["sha256"]) for record in historical)

    authorization = document["authorization"]
    assert authorization
    assert all(value is False for value in authorization.values())


def test_available_at_semantic_is_explicitly_bound_to_available_time_field() -> None:
    document = _yaml("configs/observations/sparse_async_contract.yaml")
    mapping = document["clock_field_semantics"]["available_at"]
    assert mapping["record_field"] == "available_time"
    assert mapping["mapping"] == "available_at == record.available_time"
    assert mapping["cardinality"] == "one_to_one_per_immutable_record_version"
    assert mapping["retrospective_backfill_allowed"] is False

    issue_filter = document["clock_field_semantics"]["issue_time_filter"]
    assert issue_filter == {
        "semantic_clock": "available_at",
        "executable_field": "available_time",
        "predicate": "record.available_time <= issue_time",
    }
    incident_clock = document["primary_task_freeze"]["incident_aware_prognosis"]
    assert incident_clock["tau0_minutes"] == "TBD"
    assert "CANDIDATE_TO_BE_FROZEN" in incident_clock["tau0_status"]
    assert document["confirmatory_execution_authorized"] is False


def test_gp3_numeric_thresholds_are_candidate_scoped_and_block_confirmation() -> None:
    with (ROOT / "configs/governance/gp_test_matrix.csv").open(
        encoding="utf-8", newline=""
    ) as stream:
        rows = {row["gate_id"]: row for row in csv.DictReader(stream)}

    for gate_id in ("GP3", "GP3P"):
        row = rows[gate_id]
        combined = " ".join(
            (row["primary_metric"], row["acceptance_rule"], row["mde_or_margin"], row["notes"])
        ).lower()
        assert "candidate" in combined
        assert "not_frozen" in combined
        assert "10%" in combined
        assert "5 percentage" in combined or "5-percentage-point" in combined
        assert "confirmation is blocked" in combined
        assert "non-authorizing" in combined

    gp5 = " ".join((rows["GP5"]["acceptance_rule"], rows["GP5"]["notes"]))
    assert "p_max" in gp5
    assert "无条件合取判定" in gp5
    assert "纯stress-suite覆盖不得作F-H3运营效应或equal-safety主张" in gp5


def test_fh3_language_separates_stress_coverage_and_uses_conjunctive_decision() -> None:
    plan = PLAN.read_text(encoding="utf-8")
    sop = SOP.read_text(encoding="utf-8")
    for document in (plan, sop):
        assert "只证明" in document and "suite" in document
        assert "目标运营分布" in document
        assert "cluster-aware" in document
        assert "暴露分母" in document
        assert "合取判定" in document
        assert "结果前冻结" in document
        assert "equal-safety" in document
        assert "p_max" in document
        assert "凡作运营风险主张时" not in document
        assert "不得作 F-H3 运营效应或 equal-safety 主张" in document

    assert all(state in plan for state in ("PRESENT", "ABSENT", "UNKNOWN"))
    assert "不得用 issue time 后" in plan
    assert all(state in sop for state in ("PRESENT", "ABSENT", "UNKNOWN"))
    assert "不得用 issue time 后" in sop

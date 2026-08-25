"""Fail-closed cross-file validation for research governance links.

The validator checks the pipeline DAG, GP test matrix, claim-evidence ledger,
gate registry, and risk register as one referential-integrity unit.  It deliberately does not
turn draft gate records into executable approvals.  JSON is always emitted;
``--strict`` returns a non-zero status when any error is present.

JSON is valid YAML, so tests and the gate registry remain readable without
requiring a YAML dependency.  For the existing non-JSON YAML documents the
loader uses PyYAML when available and a narrow, read-only parser for their
current declarative shapes when it is not.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any, Iterable, Sequence


ROOT = Path(__file__).resolve().parents[1]
PIPELINE_RELATIVE = Path("configs/governance/pipeline_dag.yaml")
GP_MATRIX_RELATIVE = Path("configs/governance/gp_test_matrix.csv")
CLAIMS_RELATIVE = Path("evidence_ledger/claim_evidence_ledger.yaml")
GATE_REGISTRY_RELATIVE = Path("configs/governance/gate_registry.yaml")
RISK_REGISTER_RELATIVE = Path("configs/governance/risk_register.csv")

LIFECYCLE_STATUSES = frozenset(
    {"DRAFT", "READY", "RUNNING", "REVIEW", "CLOSED", "DEPRECATED"}
)
GATE_DECISIONS = frozenset({"NOT_ASSESSED", "PASSED", "CONDITIONAL", "FAILED"})
FINAL_DECISIONS = GATE_DECISIONS - {"NOT_ASSESSED"}
FINAL_STATUSES = frozenset({"CLOSED", "DEPRECATED"})
HASH_PATTERN = re.compile(r"^[0-9a-f]{64}$")
IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")


@dataclass(frozen=True, slots=True)
class ValidationIssue:
    """One deterministic, machine-readable governance defect."""

    code: str
    message: str
    source: str
    gate_id: str | None = None
    stage_id: str | None = None
    claim_id: str | None = None
    row: int | None = None


def _add_issue(
    issues: list[ValidationIssue],
    code: str,
    message: str,
    source: Path | str,
    *,
    gate_id: str | None = None,
    stage_id: str | None = None,
    claim_id: str | None = None,
    row: int | None = None,
) -> None:
    issues.append(
        ValidationIssue(
            code=code,
            message=message,
            source=str(source).replace("\\", "/"),
            gate_id=gate_id,
            stage_id=stage_id,
            claim_id=claim_id,
            row=row,
        )
    )


def _structured_load(text: str) -> Any | None:
    """Load JSON or YAML, returning ``None`` only when no YAML parser exists."""

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    try:
        import yaml  # type: ignore[import-untyped]
    except ImportError:
        return None
    return yaml.safe_load(text)


def _quoted_or_bare_field(line: str, field: str) -> str | None:
    match = re.search(
        rf"(?:^|[,{{]\s*){re.escape(field)}\s*:\s*"
        r"(?:\"([^\"]*)\"|'([^']*)'|([^,}\s]+))",
        line,
    )
    if not match:
        return None
    return next(value for value in match.groups() if value is not None).strip()


def _flow_list_field(line: str, field: str) -> list[str] | None:
    match = re.search(rf"{re.escape(field)}\s*:\s*\[([^]]*)\]", line)
    if not match:
        return None
    body = match.group(1).strip()
    if not body:
        return []
    values: list[str] = []
    for token in body.split(","):
        value = token.strip().strip("\"'")
        if value:
            values.append(value)
    return values


def _fallback_pipeline(text: str) -> dict[str, Any]:
    stages: list[dict[str, Any]] = []
    for line in text.splitlines():
        if not re.match(r"^\s*-\s*\{", line):
            continue
        stage_id = _quoted_or_bare_field(line, "id")
        if not stage_id:
            continue
        stages.append(
            {
                "id": stage_id,
                "required_gates_in": _flow_list_field(line, "required_gates_in")
                or [],
                "gates_out": _flow_list_field(line, "gates_out") or [],
            }
        )
    if not stages:
        raise ValueError("fallback parser found no inline pipeline stages")
    return {"stages": stages}


def _fallback_claims(text: str) -> dict[str, Any]:
    claims: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    in_claims = False
    for line in text.splitlines():
        if re.match(r"^claims\s*:\s*$", line):
            in_claims = True
            continue
        if not in_claims:
            continue
        claim_match = re.match(
            r"^\s*-\s+id\s*:\s*(?:\"([^\"]+)\"|'([^']+)'|([^\s#]+))",
            line,
        )
        if claim_match:
            if current is not None:
                claims.append(current)
            current = {
                "id": next(value for value in claim_match.groups() if value),
                "required_gates": [],
            }
            continue
        if current is not None and "required_gates:" in line:
            current["required_gates"] = _flow_list_field(line, "required_gates") or []
    if current is not None:
        claims.append(current)
    if not claims:
        raise ValueError("fallback parser found no claims")
    return {"claims": claims}


def _load_pipeline(path: Path) -> Any:
    text = path.read_text(encoding="utf-8")
    parsed = _structured_load(text)
    return parsed if parsed is not None else _fallback_pipeline(text)


def _load_claims(path: Path) -> Any:
    text = path.read_text(encoding="utf-8")
    parsed = _structured_load(text)
    return parsed if parsed is not None else _fallback_claims(text)


def _load_registry(path: Path) -> Any:
    text = path.read_text(encoding="utf-8")
    parsed = _structured_load(text)
    if parsed is None:
        raise RuntimeError(
            "gate_registry.yaml must be JSON-compatible YAML when no YAML parser is installed"
        )
    return parsed


def _load_gp_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames is None:
            raise ValueError("GP matrix has no header")
        required = {"gate_id", "stage_id", "claim_ids"}
        missing = required - set(reader.fieldnames)
        if missing:
            raise ValueError("GP matrix is missing columns: " + ", ".join(sorted(missing)))
        return [dict(row) for row in reader]


def _load_risk_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames is None:
            raise ValueError("risk register has no header")
        required = {"risk_id", "related_gates", "related_claims"}
        missing = required - set(reader.fieldnames)
        if missing:
            raise ValueError(
                "risk register is missing columns: " + ", ".join(sorted(missing))
            )
        return [dict(row) for row in reader]


def _as_string_list(
    value: Any,
    *,
    field: str,
    source: Path,
    issues: list[ValidationIssue],
    stage_id: str | None = None,
    claim_id: str | None = None,
) -> list[str]:
    if not isinstance(value, list):
        _add_issue(
            issues,
            "INVALID_LIST_FIELD",
            f"{field} must be a list of non-empty strings",
            source,
            stage_id=stage_id,
            claim_id=claim_id,
        )
        return []
    values: list[str] = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            _add_issue(
                issues,
                "INVALID_LIST_FIELD",
                f"{field} contains a non-string or empty value",
                source,
                stage_id=stage_id,
                claim_id=claim_id,
            )
            continue
        values.append(item.strip())
    return values


def _split_claim_ids(raw: str | None) -> list[str]:
    if raw is None:
        return []
    return [value.strip() for value in re.split(r"[|;,]", raw) if value.strip()]


def _signoff_roles(raw: Any) -> set[str]:
    if not isinstance(raw, list):
        return set()
    roles: set[str] = set()
    for item in raw:
        if isinstance(item, str) and item.strip():
            roles.add(item.strip())
        elif isinstance(item, dict):
            role = item.get("role")
            if isinstance(role, str) and role.strip():
                roles.add(role.strip())
    return roles


def _valid_hash(value: Any) -> bool:
    return isinstance(value, str) and bool(HASH_PATTERN.fullmatch(value))


def _valid_timestamp(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed.tzinfo is not None


def _repository_relative_path(value: Any) -> Path | None:
    if not isinstance(value, str) or not value or value != value.strip():
        return None
    if "\\" in value or ":" in value:
        return None
    pure = PurePosixPath(value)
    if pure.is_absolute() or not pure.parts:
        return None
    if any(part in {"", ".", ".."} for part in pure.parts):
        return None
    return Path(*pure.parts)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _path_has_symlink(root: Path, relative: Path) -> bool:
    current = root
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            return True
    return False


def _validate_final_signoffs(
    record: dict[str, Any],
    issues: list[ValidationIssue],
    *,
    source: Path,
    gate_id: str | None,
    stage_id: str | None,
    row: int,
) -> set[str]:
    signoffs = record.get("signoffs")
    if not isinstance(signoffs, list):
        return set()
    content_hash = record.get("content_hash")
    decision = record.get("decision")
    roles: set[str] = set()
    for index, item in enumerate(signoffs):
        if not isinstance(item, dict):
            _add_issue(
                issues, "INVALID_FINAL_SIGNOFF_RECORD",
                f"final signoff {index} must be a mapping", source,
                gate_id=gate_id, stage_id=stage_id, row=row,
            )
            continue
        role = item.get("role")
        if not isinstance(role, str) or not role.strip():
            _add_issue(
                issues, "INVALID_FINAL_SIGNOFF_ROLE",
                f"final signoff {index} has no role", source,
                gate_id=gate_id, stage_id=stage_id, row=row,
            )
            continue
        role = role.strip()
        if role in roles:
            _add_issue(
                issues, "DUPLICATE_FINAL_SIGNOFF_ROLE",
                f"final signoff role is duplicated: {role}", source,
                gate_id=gate_id, stage_id=stage_id, row=row,
            )
        roles.add(role)
        if not isinstance(item.get("signer_id"), str) or not item["signer_id"].strip():
            _add_issue(
                issues, "INVALID_FINAL_SIGNER_ID", f"{role} has no signer_id", source,
                gate_id=gate_id, stage_id=stage_id, row=row,
            )
        if not _valid_timestamp(item.get("signed_at_utc")):
            _add_issue(
                issues, "INVALID_FINAL_SIGNOFF_TIMESTAMP",
                f"{role} has no timezone-aware signed_at_utc", source,
                gate_id=gate_id, stage_id=stage_id, row=row,
            )
        if item.get("decision") != decision:
            _add_issue(
                issues, "FINAL_SIGNOFF_DECISION_MISMATCH",
                f"{role} did not sign the gate decision", source,
                gate_id=gate_id, stage_id=stage_id, row=row,
            )
        if item.get("content_hash_sha256") != content_hash:
            _add_issue(
                issues, "FINAL_SIGNOFF_HASH_MISMATCH",
                f"{role} did not sign the evidence content hash", source,
                gate_id=gate_id, stage_id=stage_id, row=row,
            )
    return roles


def _validate_gate_record(
    record: dict[str, Any],
    source: Path,
    issues: list[ValidationIssue],
    *,
    root: Path,
    row: int,
) -> None:
    gate_id = record.get("gate_id") if isinstance(record.get("gate_id"), str) else None
    stage_id = record.get("stage_id") if isinstance(record.get("stage_id"), str) else None
    required_fields = (
        "record_type",
        "gate_id",
        "stage_id",
        "kind",
        "owner_role",
        "reviewer_role",
        "criteria_source",
        "evidence_report",
        "status",
        "decision",
        "content_hash",
        "signoffs",
    )
    for field in required_fields:
        if field not in record:
            _add_issue(
                issues,
                "MISSING_GATE_FIELD",
                f"gate record is missing {field!r}",
                source,
                gate_id=gate_id,
                stage_id=stage_id,
                row=row,
            )

    for field in (
        "gate_id",
        "stage_id",
        "kind",
        "owner_role",
        "reviewer_role",
        "criteria_source",
        "evidence_report",
    ):
        value = record.get(field)
        if not isinstance(value, str) or not value.strip():
            _add_issue(
                issues,
                "INVALID_GATE_FIELD",
                f"{field} must be a non-empty string",
                source,
                gate_id=gate_id,
                stage_id=stage_id,
                row=row,
            )
    if gate_id and not IDENTIFIER_PATTERN.fullmatch(gate_id):
        _add_issue(
            issues,
            "INVALID_GATE_ID",
            "gate_id must be a stable identifier",
            source,
            gate_id=gate_id,
            stage_id=stage_id,
            row=row,
        )

    status = record.get("status")
    decision = record.get("decision")
    content_hash = record.get("content_hash")
    signoffs = record.get("signoffs")
    if status not in LIFECYCLE_STATUSES:
        _add_issue(
            issues,
            "INVALID_GATE_STATUS",
            f"status must be one of {sorted(LIFECYCLE_STATUSES)}",
            source,
            gate_id=gate_id,
            stage_id=stage_id,
            row=row,
        )
    if decision not in GATE_DECISIONS:
        _add_issue(
            issues,
            "INVALID_GATE_DECISION",
            f"decision must be one of {sorted(GATE_DECISIONS)}",
            source,
            gate_id=gate_id,
            stage_id=stage_id,
            row=row,
        )
    if not isinstance(signoffs, list):
        _add_issue(
            issues,
            "INVALID_SIGNOFFS",
            "signoffs must be a list",
            source,
            gate_id=gate_id,
            stage_id=stage_id,
            row=row,
        )
        signoffs = []
    if content_hash is not None and not _valid_hash(content_hash):
        _add_issue(
            issues,
            "INVALID_CONTENT_HASH",
            "content_hash must be null or a lowercase 64-character SHA-256",
            source,
            gate_id=gate_id,
            stage_id=stage_id,
            row=row,
        )

    evidence_relative = _repository_relative_path(record.get("evidence_report"))
    if evidence_relative is None:
        _add_issue(
            issues, "INVALID_EVIDENCE_REPORT_PATH",
            "evidence_report must be a portable repository-relative path", source,
            gate_id=gate_id, stage_id=stage_id, row=row,
        )
    requires_evidence = status in {"READY", "RUNNING", "REVIEW"} or (
        decision in FINAL_DECISIONS
    )
    if evidence_relative is not None and requires_evidence:
        evidence_path = root / evidence_relative
        if _path_has_symlink(root, evidence_relative):
            _add_issue(
                issues, "EVIDENCE_REPORT_SYMLINK_FORBIDDEN",
                "evidence_report must not traverse a symbolic link", source,
                gate_id=gate_id, stage_id=stage_id, row=row,
            )
        elif not evidence_path.is_file():
            _add_issue(
                issues, "EVIDENCE_REPORT_MISSING",
                "non-draft gate evidence_report does not exist", source,
                gate_id=gate_id, stage_id=stage_id, row=row,
            )
        elif _valid_hash(content_hash) and _sha256(evidence_path) != content_hash:
            _add_issue(
                issues, "EVIDENCE_REPORT_HASH_MISMATCH",
                "content_hash does not match evidence_report bytes", source,
                gate_id=gate_id, stage_id=stage_id, row=row,
            )

    if status == "DRAFT":
        if decision != "NOT_ASSESSED":
            _add_issue(
                issues,
                "DRAFT_HAS_DECISION",
                "a DRAFT gate cannot carry a scientific decision",
                source,
                gate_id=gate_id,
                stage_id=stage_id,
                row=row,
            )
        if signoffs:
            _add_issue(
                issues,
                "DRAFT_HAS_SIGNOFFS",
                "placeholder DRAFT records must not be mistaken for signed instances",
                source,
                gate_id=gate_id,
                stage_id=stage_id,
                row=row,
            )

    if status in {"READY", "RUNNING", "REVIEW"}:
        if decision != "NOT_ASSESSED":
            _add_issue(
                issues,
                "PRE_FINAL_HAS_DECISION",
                f"{status} must retain decision=NOT_ASSESSED",
                source,
                gate_id=gate_id,
                stage_id=stage_id,
                row=row,
            )
        if not _valid_hash(content_hash):
            _add_issue(
                issues,
                "PRE_FINAL_MISSING_HASH",
                f"{status} requires an immutable content hash",
                source,
                gate_id=gate_id,
                stage_id=stage_id,
                row=row,
            )
        if signoffs:
            _add_issue(
                issues,
                "PRE_FINAL_HAS_SIGNOFFS",
                f"{status} cannot carry final signoffs",
                source,
                gate_id=gate_id,
                stage_id=stage_id,
                row=row,
            )

    if decision in FINAL_DECISIONS:
        if status not in FINAL_STATUSES:
            _add_issue(
                issues,
                "FINAL_DECISION_WITH_NONFINAL_STATUS",
                "PASSED/CONDITIONAL/FAILED requires CLOSED or DEPRECATED status",
                source,
                gate_id=gate_id,
                stage_id=stage_id,
                row=row,
            )
        if not _valid_hash(content_hash):
            _add_issue(
                issues,
                "FINAL_DECISION_MISSING_HASH",
                "a final decision requires a valid evidence content hash",
                source,
                gate_id=gate_id,
                stage_id=stage_id,
                row=row,
            )
        roles = _validate_final_signoffs(
            record, issues, source=source, gate_id=gate_id, stage_id=stage_id, row=row
        )
        required_roles = {str(record.get("owner_role", "")), str(record.get("reviewer_role", ""))}
        missing_roles = {role for role in required_roles if role and role not in roles}
        if missing_roles:
            _add_issue(
                issues,
                "FINAL_DECISION_MISSING_SIGNOFF",
                "final decision lacks signoff roles: " + ", ".join(sorted(missing_roles)),
                source,
                gate_id=gate_id,
                stage_id=stage_id,
                row=row,
            )
    elif status == "CLOSED":
        _add_issue(
            issues,
            "CLOSED_WITHOUT_DECISION",
            "CLOSED requires PASSED, CONDITIONAL, or FAILED",
            source,
            gate_id=gate_id,
            stage_id=stage_id,
            row=row,
        )


def validate_governance_links(root: str | Path = ROOT) -> dict[str, Any]:
    """Validate all five governance artifacts under ``root``."""

    root_path = Path(root).resolve()
    pipeline_path = root_path / PIPELINE_RELATIVE
    gp_path = root_path / GP_MATRIX_RELATIVE
    claims_path = root_path / CLAIMS_RELATIVE
    registry_path = root_path / GATE_REGISTRY_RELATIVE
    risk_path = root_path / RISK_REGISTER_RELATIVE
    issues: list[ValidationIssue] = []

    loaded: dict[str, Any] = {}
    loaders = {
        "pipeline": (pipeline_path, _load_pipeline),
        "gp": (gp_path, _load_gp_rows),
        "claims": (claims_path, _load_claims),
        "registry": (registry_path, _load_registry),
        "risks": (risk_path, _load_risk_rows),
    }
    for key, (path, loader) in loaders.items():
        try:
            loaded[key] = loader(path)
        except Exception as exc:
            _add_issue(
                issues,
                "LOAD_ERROR",
                f"{type(exc).__name__}: {exc}",
                path.relative_to(root_path) if path.is_absolute() else path,
            )

    if set(loaded) != set(loaders):
        return _result(root_path, issues, {}, {}, {}, template_count=0)

    pipeline = loaded["pipeline"]
    claims_document = loaded["claims"]
    registry_document = loaded["registry"]
    gp_rows = loaded["gp"]
    risk_rows = loaded["risks"]

    stages_raw = pipeline.get("stages") if isinstance(pipeline, dict) else None
    if not isinstance(stages_raw, list):
        _add_issue(issues, "INVALID_PIPELINE", "stages must be a list", PIPELINE_RELATIVE)
        stages_raw = []
    stages: dict[str, dict[str, Any]] = {}
    producers: dict[str, list[str]] = defaultdict(list)
    required_by_pipeline: dict[str, list[str]] = defaultdict(list)
    for index, raw in enumerate(stages_raw, start=1):
        if not isinstance(raw, dict):
            _add_issue(
                issues,
                "INVALID_STAGE",
                "stage must be a mapping",
                PIPELINE_RELATIVE,
                row=index,
            )
            continue
        stage_id = raw.get("id")
        if not isinstance(stage_id, str) or not stage_id.strip():
            _add_issue(
                issues,
                "INVALID_STAGE",
                "stage must have a non-empty id",
                PIPELINE_RELATIVE,
                row=index,
            )
            continue
        stage_id = stage_id.strip()
        if stage_id in stages:
            _add_issue(
                issues,
                "DUPLICATE_STAGE_ID",
                "pipeline stage id is duplicated",
                PIPELINE_RELATIVE,
                stage_id=stage_id,
                row=index,
            )
        stages[stage_id] = raw
        required = _as_string_list(
            raw.get("required_gates_in", []),
            field="required_gates_in",
            source=PIPELINE_RELATIVE,
            issues=issues,
            stage_id=stage_id,
        )
        produced = _as_string_list(
            raw.get("gates_out", []),
            field="gates_out",
            source=PIPELINE_RELATIVE,
            issues=issues,
            stage_id=stage_id,
        )
        for gate_id in required:
            required_by_pipeline[gate_id].append(stage_id)
        for gate_id in produced:
            producers[gate_id].append(stage_id)

    claims_raw = claims_document.get("claims") if isinstance(claims_document, dict) else None
    if not isinstance(claims_raw, list):
        _add_issue(issues, "INVALID_CLAIM_LEDGER", "claims must be a list", CLAIMS_RELATIVE)
        claims_raw = []
    claims: dict[str, dict[str, Any]] = {}
    claim_required_gates: dict[str, list[str]] = {}
    for index, raw in enumerate(claims_raw, start=1):
        if not isinstance(raw, dict):
            _add_issue(
                issues,
                "INVALID_CLAIM",
                "claim must be a mapping",
                CLAIMS_RELATIVE,
                row=index,
            )
            continue
        claim_id = raw.get("id")
        if not isinstance(claim_id, str) or not claim_id.strip():
            _add_issue(
                issues,
                "INVALID_CLAIM",
                "claim must have a non-empty id",
                CLAIMS_RELATIVE,
                row=index,
            )
            continue
        claim_id = claim_id.strip()
        if claim_id in claims:
            _add_issue(
                issues,
                "DUPLICATE_CLAIM_ID",
                "claim id is duplicated",
                CLAIMS_RELATIVE,
                claim_id=claim_id,
                row=index,
            )
        claims[claim_id] = raw
        claim_required_gates[claim_id] = _as_string_list(
            raw.get("required_gates", []),
            field="required_gates",
            source=CLAIMS_RELATIVE,
            issues=issues,
            claim_id=claim_id,
        )

    registry_raw = registry_document.get("gates") if isinstance(registry_document, dict) else None
    if not isinstance(registry_raw, list):
        _add_issue(issues, "INVALID_GATE_REGISTRY", "gates must be a list", GATE_REGISTRY_RELATIVE)
        registry_raw = []
    registered: dict[str, dict[str, Any]] = {}
    template_gate_ids: set[str] = set()
    template_count = 0
    for index, raw in enumerate(registry_raw, start=1):
        if not isinstance(raw, dict):
            _add_issue(
                issues,
                "INVALID_GATE_RECORD",
                "gate record must be a mapping",
                GATE_REGISTRY_RELATIVE,
                row=index,
            )
            continue
        record_type = str(raw.get("record_type", "INSTANCE")).upper()
        gate_id_raw = raw.get("gate_id")
        gate_id = gate_id_raw.strip() if isinstance(gate_id_raw, str) else None
        if record_type == "TEMPLATE":
            template_count += 1
            if gate_id:
                template_gate_ids.add(gate_id)
            continue
        if record_type != "INSTANCE":
            _add_issue(
                issues,
                "INVALID_RECORD_TYPE",
                "record_type must be INSTANCE or TEMPLATE",
                GATE_REGISTRY_RELATIVE,
                gate_id=gate_id,
                row=index,
            )
        _validate_gate_record(
            raw, GATE_REGISTRY_RELATIVE, issues, root=root_path, row=index
        )
        if not gate_id:
            continue
        if gate_id in registered:
            _add_issue(
                issues,
                "DUPLICATE_GATE_REGISTRATION",
                "gate has more than one INSTANCE registry record",
                GATE_REGISTRY_RELATIVE,
                gate_id=gate_id,
                row=index,
            )
            continue
        registered[gate_id] = raw

    for gate_id, stage_ids in sorted(producers.items()):
        if len(stage_ids) != 1:
            _add_issue(
                issues,
                "GATE_PRODUCER_COUNT",
                f"gate must have one producer, found {len(stage_ids)}: {stage_ids}",
                PIPELINE_RELATIVE,
                gate_id=gate_id,
            )
        if gate_id not in registered:
            code = (
                "TEMPLATE_DOES_NOT_REGISTER_GATE"
                if gate_id in template_gate_ids
                else "UNREGISTERED_PRODUCED_GATE"
            )
            _add_issue(
                issues,
                code,
                "a produced gate requires an INSTANCE registry record",
                GATE_REGISTRY_RELATIVE,
                gate_id=gate_id,
            )

    for gate_id, consumer_stages in sorted(required_by_pipeline.items()):
        if gate_id not in registered:
            _add_issue(
                issues,
                "UNREGISTERED_REQUIRED_GATE",
                f"pipeline prerequisite is unregistered; consumers={consumer_stages}",
                GATE_REGISTRY_RELATIVE,
                gate_id=gate_id,
            )

    for gate_id, record in sorted(registered.items()):
        gate_producers = producers.get(gate_id, [])
        if len(gate_producers) != 1:
            _add_issue(
                issues,
                "GATE_PRODUCER_COUNT",
                f"registered gate must have one producer, found {len(gate_producers)}",
                PIPELINE_RELATIVE,
                gate_id=gate_id,
            )
            continue
        registry_stage = record.get("stage_id")
        if registry_stage != gate_producers[0]:
            _add_issue(
                issues,
                "REGISTRY_STAGE_MISMATCH",
                f"registry stage {registry_stage!r} does not match producer {gate_producers[0]!r}",
                GATE_REGISTRY_RELATIVE,
                gate_id=gate_id,
                stage_id=str(registry_stage) if registry_stage is not None else None,
            )

    for claim_id, gate_ids in sorted(claim_required_gates.items()):
        for gate_id in gate_ids:
            if gate_id not in registered:
                _add_issue(
                    issues,
                    "UNREGISTERED_CLAIM_REQUIRED_GATE",
                    "claim requires a gate without an INSTANCE registry record",
                    CLAIMS_RELATIVE,
                    gate_id=gate_id,
                    claim_id=claim_id,
                )

    for index, row_data in enumerate(gp_rows, start=2):
        gate_id = (row_data.get("gate_id") or "").strip()
        stage_id = (row_data.get("stage_id") or "").strip()
        if not gate_id:
            _add_issue(
                issues,
                "INVALID_GP_GATE_ID",
                "GP row has no gate_id",
                GP_MATRIX_RELATIVE,
                stage_id=stage_id or None,
                row=index,
            )
        elif gate_id not in registered:
            _add_issue(
                issues,
                "UNREGISTERED_GP_GATE",
                "GP matrix gate has no INSTANCE registry record",
                GP_MATRIX_RELATIVE,
                gate_id=gate_id,
                stage_id=stage_id or None,
                row=index,
            )
        else:
            registry_stage = registered[gate_id].get("stage_id")
            if stage_id != registry_stage:
                _add_issue(
                    issues,
                    "GP_STAGE_MISMATCH",
                    f"GP stage {stage_id!r} does not match registry stage {registry_stage!r}",
                    GP_MATRIX_RELATIVE,
                    gate_id=gate_id,
                    stage_id=stage_id or None,
                    row=index,
                )

        claim_ids = _split_claim_ids(row_data.get("claim_ids"))
        if not claim_ids:
            _add_issue(
                issues,
                "GP_CLAIM_IDS_EMPTY",
                "GP row must reference at least one registered claim",
                GP_MATRIX_RELATIVE,
                gate_id=gate_id or None,
                stage_id=stage_id or None,
                row=index,
            )
        for claim_id in claim_ids:
            if claim_id not in claims:
                _add_issue(
                    issues,
                    "UNKNOWN_GP_CLAIM",
                    "GP matrix claim_ids references an unknown claim",
                    GP_MATRIX_RELATIVE,
                    gate_id=gate_id or None,
                    stage_id=stage_id or None,
                    claim_id=claim_id,
                    row=index,
                )

    seen_risk_ids: set[str] = set()
    for index, row_data in enumerate(risk_rows, start=2):
        risk_id = (row_data.get("risk_id") or "").strip()
        if not risk_id or not IDENTIFIER_PATTERN.fullmatch(risk_id):
            _add_issue(
                issues,
                "INVALID_RISK_ID",
                "risk row must have a stable non-empty risk_id",
                RISK_REGISTER_RELATIVE,
                row=index,
            )
        elif risk_id in seen_risk_ids:
            _add_issue(
                issues,
                "DUPLICATE_RISK_ID",
                f"risk_id is duplicated: {risk_id}",
                RISK_REGISTER_RELATIVE,
                row=index,
            )
        else:
            seen_risk_ids.add(risk_id)

        related_gates = _split_claim_ids(row_data.get("related_gates"))
        if not related_gates:
            _add_issue(
                issues,
                "RISK_GATES_EMPTY",
                f"risk {risk_id or '<missing>'} must reference at least one gate",
                RISK_REGISTER_RELATIVE,
                row=index,
            )
        for gate_id in related_gates:
            if gate_id not in registered:
                _add_issue(
                    issues,
                    "UNKNOWN_RISK_GATE",
                    "risk register related_gates references an unknown gate",
                    RISK_REGISTER_RELATIVE,
                    gate_id=gate_id,
                    row=index,
                )

        related_claims = _split_claim_ids(row_data.get("related_claims"))
        if not related_claims:
            _add_issue(
                issues,
                "RISK_CLAIMS_EMPTY",
                f"risk {risk_id or '<missing>'} must reference a claim or ALL",
                RISK_REGISTER_RELATIVE,
                row=index,
            )
        for claim_id in related_claims:
            if claim_id == "ALL":
                continue
            if claim_id not in claims:
                _add_issue(
                    issues,
                    "UNKNOWN_RISK_CLAIM",
                    "risk register related_claims references an unknown claim",
                    RISK_REGISTER_RELATIVE,
                    claim_id=claim_id,
                    row=index,
                )

    return _result(
        root_path,
        issues,
        stages,
        registered,
        claims,
        template_count=template_count,
    )


def _result(
    root: Path,
    issues: Iterable[ValidationIssue],
    stages: dict[str, Any],
    gates: dict[str, Any],
    claims: dict[str, Any],
    *,
    template_count: int,
) -> dict[str, Any]:
    ordered = sorted(
        issues,
        key=lambda item: (
            item.code,
            item.source,
            item.gate_id or "",
            item.stage_id or "",
            item.claim_id or "",
            item.row or 0,
            item.message,
        ),
    )
    draft_count = sum(record.get("status") == "DRAFT" for record in gates.values())
    passed_count = sum(
        record.get("status") == "CLOSED" and record.get("decision") == "PASSED"
        for record in gates.values()
    )
    all_registered_gates_passed = bool(gates) and not ordered and passed_count == len(gates)
    return {
        "valid": not ordered,
        "validation_scope": "STRUCTURAL_LINKS_AND_RECORD_SEMANTICS",
        "root": str(root),
        "gate_readiness": {
            "draft_is_gate_ready": False,
            "draft_gate_count": draft_count,
            "passed_gate_count": passed_count,
            "all_registered_gates_passed": all_registered_gates_passed,
            "note": (
                "valid=true means the registry is structurally consistent; "
                "it does not authorize a DRAFT/NOT_ASSESSED gate."
            ),
        },
        "summary": {
            "stage_count": len(stages),
            "registered_gate_count": len(gates),
            "claim_count": len(claims),
            "template_records_ignored": template_count,
            "error_count": len(ordered),
        },
        "errors": [asdict(issue) for issue in ordered],
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=ROOT,
        help="repository root containing configs/governance and evidence_ledger",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="exit non-zero when any cross-file governance error is found",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = build_parser().parse_args(argv)
    result = validate_governance_links(arguments.root)
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 1 if arguments.strict and not result["valid"] else 0


if __name__ == "__main__":
    raise SystemExit(main())

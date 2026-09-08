"""Fail-closed, semantic P0/G0/GP0 readiness audit.

``valid=true`` from a structural validator is necessary but is not a gate
decision. This checker combines file/credential hygiene with the pipeline and
cross-file validators, then independently verifies the frozen P0 contract and
the signed G0/GP0 decisions. Placeholder values in an explicitly marked
template are ignored; live scalar values containing an underscore-delimited
``TBD`` marker remain blocking.
"""

from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
import re
import subprocess
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any

try:  # Works as a package import and as a directly executed script.
    from scripts.validate_governance_links import validate_governance_links
    from scripts.validate_p0_scientific_semantics import (
        validate_p0_scientific_semantics,
    )
    from scripts.validate_pipeline_dag import validate_pipeline_dag
except ModuleNotFoundError:  # pragma: no cover - direct CLI execution
    from validate_governance_links import validate_governance_links
    from validate_p0_scientific_semantics import validate_p0_scientific_semantics
    from validate_pipeline_dag import validate_pipeline_dag


ROOT = Path(__file__).resolve().parents[1]

REQUIRED = (
    "README.md",
    "SECURITY.md",
    "极端扰动下城市路网级联_机制-物理智能测量双核心科学研究方案_v2.2.md",
    "极端扰动路网级联_机制-物理智能测量双轨统一执行管线SOP_v2.2.md",
    "configs/governance/project_freeze.yaml",
    "configs/governance/pipeline_dag.yaml",
    "configs/governance/split_and_unlock_contract.yaml",
    "configs/governance/statistical_analysis_plan.yaml",
    "configs/governance/baseline_fairness_contract.yaml",
    "configs/governance/feature_availability_registry.csv",
    "configs/governance/gp_test_matrix.csv",
    "configs/governance/risk_register.csv",
    "configs/governance/run_manifest_template.yaml",
    "configs/governance/compute_inventory.yaml",
    "configs/governance/retry_policy.yaml",
    "configs/governance/freeze_registry.yaml",
    "configs/governance/submission_materials_checklist.yaml",
    "configs/governance/estimand_registry.yaml",
    "configs/governance/endpoint_manual.yaml",
    "configs/governance/event_sampling_frame.yaml",
    "configs/governance/causal_estimand_dag.yaml",
    "configs/governance/gate_registry.yaml",
    "configs/governance/schemas/README.md",
    "configs/mechanisms/amplification_viability_contract.yaml",
    "data/registry/external_sources.yaml",
    "data/registry/public_data_feasibility.yaml",
    "docs/audits/real_data_feasibility_v1.md",
    "docs/endpoint_adjudication_pilot_protocol_v1.md",
    "configs/observations/sparse_async_contract.yaml",
    "data/registry/contamination_ledger.csv",
    "data/registry/licenses/README.md",
    "evidence_ledger/claim_evidence_ledger.yaml",
    "evidence_ledger/README.md",
    "reports/gates/G0_GP0_readiness.yaml",
    "scripts/remote/read_only_preflight.py",
)

PROJECT_FREEZE_RELATIVE = "configs/governance/project_freeze.yaml"
PIPELINE_RELATIVE = "configs/governance/pipeline_dag.yaml"
GATE_REGISTRY_RELATIVE = "configs/governance/gate_registry.yaml"
READINESS_REPORT_RELATIVE = "reports/gates/G0_GP0_readiness.yaml"
PUBLIC_DATA_FEASIBILITY_RELATIVE = "data/registry/public_data_feasibility.yaml"
P0_GATE_IDS = ("G0", "GP0")
REQUIRED_PROJECT_READINESS_CHECKS = frozenset(
    {
        "endpoints_independently_defined",
        "city_roles_committed",
        "data_and_review_access_feasible",
        "split_hashes_registered",
        "minimum_important_effects_frozen",
        "baselines_and_budgets_frozen",
        "gp0_matrix_complete",
        "safety_veto_roles_assigned",
    }
)
REQUIRED_PROJECT_APPROVAL_ROLES = frozenset(
    {"PI", "STAT", "MATH", "PHY", "PINN", "DATA", "SAFETY"}
)
HASH_PATTERN = re.compile(r"^[0-9a-f]{64}$")
PROJECT_FREEZE_HASH_POLICY = {
    "protocol": "PROJECT-FREEZE-CANONICAL-JSON-v1",
    "canonical_form": (
        "UTF-8 JSON with recursively sorted keys, no insignificant whitespace, "
        "and ensure_ascii=false"
    ),
    "excluded_fields": ["freeze_hash_sha256", "approvals.signoffs"],
    "approval_rule": (
        "Each required role signs the computed freeze_hash_sha256 after the "
        "canonical hash is fixed"
    ),
}
SENSITIVE_ASSIGNMENT = re.compile(
    r"(?im)^[ \t]*(?:export[ \t]+)?(?:\$env:)?[\"']?"
    r"(?P<key>[A-Za-z0-9_.-]*(?:password|passwd|passphrase|private[_-]?key|"
    r"api[_-]?key|access[_-]?token|auth[_-]?token|client[_-]?secret|secret)"
    r"[A-Za-z0-9_.-]*)[\"']?[ \t]*(?::|=)[ \t]*(?P<value>[^\r\n#]+)"
)
SENSITIVE_CLI_ARGUMENT = re.compile(
    r"(?im)(?:^|\s)--(?:password|passwd|passphrase|private[-_]key|api[-_]key|"
    r"access[-_]token|auth[-_]token|client[-_]secret|secret)(?:=|\s+)"
    r"(?P<value>\"[^\"\r\n]*\"|'[^'\r\n]*'|[^\s\r\n]+)"
)
CREDENTIAL_URL = re.compile(
    r"(?i)\b[a-z][a-z0-9+.-]*://[^/\s:@]+:(?P<value>[^@\s/]+)@"
)
PRIVATE_KEY_MARKER = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")
SAFE_POSIX_MODE = re.compile(r"0[0-7]{3}\Z", re.ASCII)
SAFE_ABSOLUTE_POLICY_PATH = re.compile(
    r"/(?:[A-Za-z0-9._+@-]+/)*[A-Za-z0-9._+@-]+\Z",
    re.ASCII,
)
SAFE_POLICY_ENUMS = {
    "private_" + "key_storage_mode": frozenset(
        {"NONEXPORTABLE_HARDWARE_OR_ISOLATED_KEY_AGENT_HANDLE_ONLY"}
    )
}
SAFE_PERMISSION_METADATA_KEYS = frozenset(
    {"launcher_nonexportable_private_key_handle"}
)
TEXT_SUFFIXES = {
    ".yaml", ".yml", ".json", ".jsonl", ".toml", ".csv", ".tsv",
    ".py", ".ps1", ".sh", ".md", ".txt", ".rst", ".ini", ".cfg",
    ".conf", ".tex", ".bib", ".log", ".out", ".err",
}
TEXT_FILENAMES = frozenset(
    {".env", ".gitignore", ".gitattributes", "dockerfile", "makefile"}
)
SCAN_EXCLUDED_PARTS = frozenset(
    {
        ".git", ".agents", ".codex", ".pytest_cache", "__pycache__",
        ".mypy_cache", ".ruff_cache", ".venv", "venv", "node_modules",
        "cache", "restricted", "raw", "patches",
    }
)
MACHINE_SUFFIXES = {".yaml", ".yml", ".json", ".csv"}
FUTURE_STAGE_PLACEHOLDER_EXEMPT = frozenset(
    {
        "configs/governance/submission_materials_checklist.yaml",
        "data/registry/public_data_feasibility.yaml",
    }
)


@dataclass(frozen=True)
class AuditResult:
    ready: bool
    missing_files: tuple[str, ...]
    unresolved_placeholders: dict[str, int]
    template_files_skipped: tuple[str, ...]
    future_stage_placeholder_files_skipped: tuple[str, ...]
    machine_read_errors: tuple[str, ...]
    sensitive_assignments: tuple[str, ...]
    project_freeze_ready: bool
    project_freeze_findings: tuple[str, ...]
    public_data_registry_valid: bool
    public_data_registry_findings: tuple[str, ...]
    g0_gp0_ready: bool
    g0_gp0_findings: tuple[str, ...]
    pipeline_dag_valid: bool
    pipeline_dag_error_codes: tuple[str, ...]
    governance_links_valid: bool
    governance_link_error_codes: tuple[str, ...]
    p0_scientific_semantics_valid: bool
    p0_scientific_semantic_error_codes: tuple[str, ...]
    git_repository: bool
    git_has_commit: bool
    git_dirty: bool | None


def _secret_value_is_placeholder(raw_value: str) -> bool:
    """Return true only for explicit placeholders or non-literal code expressions."""

    value = raw_value.strip().rstrip(",;").strip()
    if len(value) >= 2 and value[0] in {"f", "F", "r", "R", "b", "B"}:
        if value[1] in {"\"", "'"}:
            value = value[1:]
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"\"", "'"}:
        value = value[1:-1].strip()
    token = value.casefold()
    if not token:
        return True
    if token in {"tbd", "redacted", "none", "null", "changeme", "change_me"}:
        return True
    if token.startswith(("tbd_", "your_", "example_", "dummy_")):
        return True
    if token in {"***", "xxxxx", "xxxxxx"}:
        return True
    if (
        (value.startswith("${") and value.endswith("}"))
        or (value.startswith("{{") and value.endswith("}}"))
        or (value.startswith("<") and value.endswith(">"))
        or value.startswith("$env:")
        or value.startswith("%") and value.endswith("%")
    ):
        return True
    # Only explicit external-value lookups are exempt.  Container literals and
    # wrappers such as SecretStr may still contain hard-coded credentials and
    # therefore must not be treated as placeholders.
    return token.startswith(
        (
            "os.environ", "os.getenv(", "environ[", "getenv(",
            "getpass.", "getpass(", "input(", "re.compile(",
        )
    )


def _unquote_assignment_scalar(raw_value: str) -> str:
    """Normalize one line-oriented scalar without unpacking compound literals."""

    value = raw_value.strip().rstrip(",;").strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"\"", "'"}:
        return value[1:-1].strip()
    # A value embedded in a quoted configuration token is captured without its
    # opening quote (for example ``"PasswordAuthentication=no",``).
    return value.strip("\"'").strip()


def _secret_assignment_is_policy_metadata(key: str, raw_value: str) -> bool:
    """Recognize non-secret security-policy metadata using narrow value shapes."""

    normalized_key = key.casefold()
    value = _unquote_assignment_scalar(raw_value)
    folded_value = value.casefold()

    # Booleans and an explicit denial sentinel describe policy, not credential
    # material.  They carry no usable authentication entropy.
    if folded_value in {"true", "false", "forbidden"}:
        return True

    # Absolute paths named as paths identify protected handles or registries;
    # the key bytes themselves remain forbidden and are still detected.
    if normalized_key.endswith(("_path", "-path", ".path")):
        if SAFE_ABSOLUTE_POLICY_PATH.fullmatch(value) is not None:
            return True

    # Only repository-declared closed enums and exact permission fields are
    # metadata.  A generic ``*_mode=UPPERCASE`` exemption would let an actual
    # credential hide behind a policy-looking key.
    if value in SAFE_POLICY_ENUMS.get(normalized_key, frozenset()):
        return True
    if (
        normalized_key in SAFE_PERMISSION_METADATA_KEYS
        and SAFE_POSIX_MODE.fullmatch(value) is not None
    ):
        return True

    # OpenSSH password authentication is explicitly disabled in both argv and
    # parsed-policy representations.  Other password-like assignments remain
    # findings, including ``PasswordAuthentication=yes``.
    if normalized_key == "passwordauthentication":
        return folded_value in {"no", '{"no"}'}

    return False


def _secret_scan(root_path: Path) -> tuple[list[str], list[str]]:
    """Scan repository text without exposing matched credential values."""

    findings: list[str] = []
    read_errors: list[str] = []
    for path in sorted(root_path.rglob("*")):
        try:
            relative = path.relative_to(root_path)
        except ValueError:
            continue
        parts = {part.casefold() for part in relative.parts[:-1]}
        if parts & SCAN_EXCLUDED_PARTS:
            continue
        if (
            path.suffix.casefold() not in TEXT_SUFFIXES
            and path.name.casefold() not in TEXT_FILENAMES
            and not path.name.casefold().startswith(".env.")
        ):
            continue
        relative_text = relative.as_posix()
        if path.is_symlink():
            read_errors.append(f"{relative_text}:SECRET_SCAN_SYMLINK")
            continue
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="strict")
        except Exception as exc:
            read_errors.append(
                f"{relative_text}:SECRET_SCAN_READ_{type(exc).__name__}"
            )
            continue
        for rule_id, pattern in (
            ("SECRET_ASSIGNMENT", SENSITIVE_ASSIGNMENT),
            ("SECRET_CLI_ARGUMENT", SENSITIVE_CLI_ARGUMENT),
            ("CREDENTIAL_URL", CREDENTIAL_URL),
        ):
            if any(
                not _secret_value_is_placeholder(match.group("value"))
                and not (
                    rule_id == "SECRET_ASSIGNMENT"
                    and _secret_assignment_is_policy_metadata(
                        match.group("key"), match.group("value")
                    )
                )
                for match in pattern.finditer(text)
            ):
                findings.append(f"{relative_text}:{rule_id}")
        if PRIVATE_KEY_MARKER.search(text):
            findings.append(f"{relative_text}:PRIVATE_KEY_MARKER")
    return findings, read_errors


def _load_yaml(path: Path) -> Any:
    try:
        import yaml  # type: ignore[import-untyped]
    except ImportError:
        try:
            from ruamel.yaml import YAML  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError("neither PyYAML nor ruamel.yaml is installed") from exc
        parser = YAML(typ="safe")
        with path.open("r", encoding="utf-8") as stream:
            return parser.load(stream)
    with path.open("r", encoding="utf-8") as stream:
        return yaml.safe_load(stream)


def _load_machine_document(path: Path) -> Any:
    if path.suffix.lower() == ".json":
        return json.loads(path.read_text(encoding="utf-8"))
    if path.suffix.lower() in {".yaml", ".yml"}:
        return _load_yaml(path)
    raise ValueError(f"unsupported structured document suffix: {path.suffix}")


def _is_unresolved_placeholder(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    token = value.strip().casefold()
    # Machine-readable identifiers use underscores as semantic separators.
    # ``TBD`` may occur at the beginning, middle, or end.  Natural-language
    # prose such as ``TBD after evidence`` intentionally remains outside this
    # generic check; field-specific validators own prose semantics.
    return re.search(r"(?:^|_)tbd(?:_|$)", token, flags=re.ASCII) is not None


def _is_template_mapping(value: Mapping[Any, Any]) -> bool:
    return any(
        isinstance(value.get(field), str)
        and str(value[field]).strip().casefold() == "template"
        for field in ("status", "record_type", "kind")
    )


def _count_structured_placeholders(value: Any) -> int:
    """Count exact placeholders while excluding explicit template subtrees."""

    if isinstance(value, Mapping):
        if _is_template_mapping(value):
            return 0
        return sum(
            _count_structured_placeholders(child)
            for key, child in value.items()
            if str(key).casefold() not in {"template", "templates"}
        )
    if isinstance(value, list):
        return sum(_count_structured_placeholders(child) for child in value)
    return int(_is_unresolved_placeholder(value))


def _csv_placeholder_count(path: Path) -> int:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        return sum(_is_unresolved_placeholder(cell) for row in csv.reader(stream) for cell in row)


def _placeholder_audit(path: Path) -> tuple[int, bool]:
    if path.suffix.lower() == ".csv":
        return _csv_placeholder_count(path), False
    document = _load_machine_document(path)
    if isinstance(document, Mapping) and _is_template_mapping(document):
        return 0, True
    return _count_structured_placeholders(document), False


def _normalise_declared_relative(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    candidate = PurePosixPath(value.replace("\\", "/"))
    if candidate.is_absolute() or ".." in candidate.parts:
        return None
    return candidate.as_posix()


def _declared_locked_registries(document: Any) -> tuple[set[str], list[str]]:
    paths: set[str] = set()
    findings: list[str] = []
    if not isinstance(document, Mapping):
        return paths, findings
    registries = document.get("locked_registries")
    if not isinstance(registries, Mapping) or not registries:
        findings.append("LOCKED_REGISTRIES_MISSING_OR_EMPTY")
        return paths, findings
    for name, value in registries.items():
        relative = _normalise_declared_relative(value)
        if relative is None:
            findings.append(f"LOCKED_REGISTRY_PATH_INVALID:{name}")
        else:
            paths.add(relative)
    return paths, findings


def _valid_hash(value: Any) -> bool:
    return isinstance(value, str) and bool(HASH_PATTERN.fullmatch(value))


def _valid_timestamp(value: Any) -> bool:
    if not isinstance(value, str) or _is_unresolved_placeholder(value):
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed.tzinfo is not None


def canonical_project_freeze_hash(document: Mapping[str, Any]) -> str:
    """Hash the immutable project-freeze content without circular signature fields."""

    canonical = copy.deepcopy(dict(document))
    canonical.pop("freeze_hash_sha256", None)
    approvals = canonical.get("approvals")
    if isinstance(approvals, dict):
        approvals["signoffs"] = []
    payload = json.dumps(
        canonical,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _project_freeze_audit(document: Any) -> list[str]:
    findings: list[str] = []
    if not isinstance(document, Mapping):
        return ["PROJECT_FREEZE_NOT_A_MAPPING"]
    if document.get("status") != "FROZEN":
        findings.append("PROJECT_FREEZE_STATUS_NOT_FROZEN")
    if not _valid_timestamp(document.get("frozen_at_utc")):
        findings.append("PROJECT_FREEZE_TIMESTAMP_INVALID")
    freeze_hash = document.get("freeze_hash_sha256")
    if not _valid_hash(freeze_hash):
        findings.append("PROJECT_FREEZE_HASH_INVALID")
    if document.get("freeze_hash_policy") != PROJECT_FREEZE_HASH_POLICY:
        findings.append("PROJECT_FREEZE_HASH_POLICY_INVALID")
    if _valid_hash(freeze_hash):
        try:
            computed_hash = canonical_project_freeze_hash(document)
        except (TypeError, ValueError):
            findings.append("PROJECT_FREEZE_CANONICALIZATION_ERROR")
        else:
            if computed_hash != freeze_hash:
                findings.append("PROJECT_FREEZE_HASH_MISMATCH")

    checks = document.get("readiness_checks")
    if not isinstance(checks, Mapping) or not checks:
        findings.append("READINESS_CHECKS_MISSING_OR_EMPTY")
    else:
        for name in sorted(REQUIRED_PROJECT_READINESS_CHECKS - set(checks)):
            findings.append(f"READINESS_CHECK_MISSING:{name}")
        for name, value in checks.items():
            if value is not True:
                findings.append(f"READINESS_CHECK_NOT_TRUE:{name}")

    approvals = document.get("approvals")
    if not isinstance(approvals, Mapping):
        findings.append("APPROVALS_MISSING_OR_INVALID")
        return sorted(set(findings))
    required_roles_raw = approvals.get("required_roles")
    if not isinstance(required_roles_raw, list) or not required_roles_raw:
        findings.append("APPROVAL_REQUIRED_ROLES_MISSING_OR_INVALID")
        required_roles: set[str] = set()
    else:
        roles = [
            role.strip()
            for role in required_roles_raw
            if isinstance(role, str) and role.strip()
        ]
        required_roles = set(roles)
        if len(roles) != len(required_roles_raw) or len(required_roles) != len(roles):
            findings.append("APPROVAL_REQUIRED_ROLES_MISSING_OR_INVALID")
    for role in sorted(REQUIRED_PROJECT_APPROVAL_ROLES - required_roles):
        findings.append(f"APPROVAL_REQUIRED_ROLE_NOT_DECLARED:{role}")

    if approvals.get("decision") != "APPROVED":
        findings.append("APPROVAL_DECISION_NOT_APPROVED")
    signoffs = approvals.get("signoffs")
    signed_roles: set[str] = set()
    if not isinstance(signoffs, list):
        findings.append("APPROVAL_SIGNOFFS_NOT_A_LIST")
        signoffs = []
    for index, signoff in enumerate(signoffs):
        if not isinstance(signoff, Mapping):
            findings.append(f"APPROVAL_SIGNOFF_INVALID:{index}")
            continue
        role = signoff.get("role")
        signer = signoff.get("signer_id")
        signed_at = signoff.get("signed_at_utc")
        decision = signoff.get("decision")
        if not isinstance(role, str) or not role.strip():
            findings.append(f"APPROVAL_SIGNOFF_ROLE_INVALID:{index}")
            continue
        role = role.strip()
        if role in signed_roles:
            findings.append(f"APPROVAL_SIGNOFF_ROLE_DUPLICATE:{role}")
        signed_roles.add(role)
        if not isinstance(signer, str) or not signer.strip():
            findings.append(f"APPROVAL_SIGNER_ID_INVALID:{role}")
        if not _valid_timestamp(signed_at):
            findings.append(f"APPROVAL_SIGNED_AT_INVALID:{role}")
        if decision != "APPROVED":
            findings.append(f"APPROVAL_SIGNOFF_DECISION_NOT_APPROVED:{role}")
        signed_hash = signoff.get("content_hash_sha256")
        if not _valid_hash(signed_hash):
            findings.append(f"APPROVAL_SIGNOFF_HASH_INVALID:{role}")
        elif signed_hash != freeze_hash:
            findings.append(f"APPROVAL_SIGNOFF_HASH_MISMATCH:{role}")
    for role in sorted(required_roles - signed_roles):
        findings.append(f"APPROVAL_SIGNOFF_MISSING:{role}")
    return sorted(set(findings))


def _public_data_registry_audit(document: Any) -> list[str]:
    if not isinstance(document, Mapping):
        return ["PUBLIC_DATA_FEASIBILITY_NOT_A_MAPPING"]
    findings: list[str] = []
    status = document.get("status")
    if not isinstance(status, str) or not status.strip():
        findings.append("PUBLIC_DATA_STATUS_MISSING_OR_INVALID")
    if not _valid_timestamp(document.get("observed_at_utc")):
        findings.append("PUBLIC_DATA_OBSERVED_AT_INVALID")
    for field in ("schema_version", "registry_id", "purpose"):
        value = document.get(field)
        if not isinstance(value, str) or not value.strip():
            findings.append(f"PUBLIC_DATA_FIELD_MISSING_OR_INVALID:{field}")
    if not isinstance(document.get("decision_rules"), Mapping):
        findings.append("PUBLIC_DATA_DECISION_RULES_MISSING")
    sources = document.get("sources")
    if not isinstance(sources, list) or not sources:
        findings.append("PUBLIC_DATA_SOURCES_MISSING_OR_EMPTY")
        sources = []
    source_ids: set[str] = set()
    for index, source in enumerate(sources):
        if not isinstance(source, Mapping):
            findings.append(f"PUBLIC_DATA_SOURCE_INVALID:{index}")
            continue
        source_id = source.get("source_id")
        if not isinstance(source_id, str) or not source_id.strip():
            findings.append(f"PUBLIC_DATA_SOURCE_ID_INVALID:{index}")
        elif source_id in source_ids:
            findings.append(f"PUBLIC_DATA_SOURCE_ID_DUPLICATE:{source_id}")
        else:
            source_ids.add(source_id)
        for field in ("provisional_role", "import_decision"):
            value = source.get(field)
            if not isinstance(value, str) or not value.strip():
                findings.append(f"PUBLIC_DATA_SOURCE_FIELD_INVALID:{index}:{field}")
        if not isinstance(source.get("flagship_chain_sufficient_alone"), bool):
            findings.append(f"PUBLIC_DATA_SOURCE_FLAG_INVALID:{index}")
    portfolio = document.get("portfolio_assessment")
    if not isinstance(portfolio, Mapping):
        findings.append("PUBLIC_DATA_PORTFOLIO_ASSESSMENT_MISSING")
    elif status == "SCREENED_NOT_IMPORTED":
        if portfolio.get("public_only_nature_flagship_ready") is not False:
            findings.append("SCREENED_PUBLIC_DATA_MUST_NOT_CLAIM_FLAGSHIP_READY")
        for index, source in enumerate(sources):
            if not isinstance(source, Mapping):
                continue
            decision = str(source.get("import_decision", "")).upper()
            if decision.startswith(("IMPORTED", "IMPORT_COMPLETE")):
                findings.append(f"SCREENED_STATUS_CONTRADICTS_IMPORT_DECISION:{index}")
    return sorted(set(findings))


def _signoff_roles(signoffs: Any) -> set[str]:
    if not isinstance(signoffs, list):
        return set()
    roles: set[str] = set()
    for signoff in signoffs:
        if isinstance(signoff, str) and signoff.strip():
            roles.add(signoff.strip())
        elif isinstance(signoff, Mapping):
            role = signoff.get("role")
            if isinstance(role, str) and role.strip():
                roles.add(role.strip())
    return roles


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _p0_gate_audit(root: Path, pipeline: Any, registry: Any, report: Any) -> list[str]:
    findings: list[str] = []
    if not isinstance(report, Mapping):
        findings.append("G0_GP0_REPORT_NOT_A_MAPPING")
    else:
        if report.get("status") != "CLOSED":
            findings.append("G0_GP0_REPORT_STATUS_NOT_CLOSED")
        if report.get("decision") != "PASSED":
            findings.append("G0_GP0_REPORT_DECISION_NOT_PASSED")
        for field in ("g0_passed", "gp0_passed", "confirmatory_runs_authorized"):
            if report.get(field) is not True:
                findings.append(f"G0_GP0_REPORT_FLAG_NOT_TRUE:{field}")
        unresolved = report.get("unresolved")
        if not isinstance(unresolved, list) or unresolved:
            findings.append("G0_GP0_REPORT_UNRESOLVED_NOT_EMPTY")

    stages = pipeline.get("stages") if isinstance(pipeline, Mapping) else None
    p0_rows = [row for row in stages or [] if isinstance(row, Mapping) and row.get("id") == "P0"]
    if len(p0_rows) != 1:
        findings.append(f"PIPELINE_P0_RECORD_COUNT:{len(p0_rows)}")
    else:
        p0 = p0_rows[0]
        if p0.get("lifecycle_status") != "CLOSED":
            findings.append("PIPELINE_P0_STATUS_NOT_CLOSED")
        if p0.get("gate_decision") != "PASSED":
            findings.append("PIPELINE_P0_DECISION_NOT_PASSED")
        outputs = p0.get("gates_out")
        if not isinstance(outputs, list) or not set(P0_GATE_IDS).issubset(outputs):
            findings.append("PIPELINE_P0_OUTPUTS_MISSING_G0_OR_GP0")

    gates = registry.get("gates") if isinstance(registry, Mapping) else None
    instances = [
        row
        for row in gates or []
        if isinstance(row, Mapping)
        and str(row.get("record_type", "INSTANCE")).upper() == "INSTANCE"
    ]
    for gate_id in P0_GATE_IDS:
        records = [row for row in instances if row.get("gate_id") == gate_id]
        if len(records) != 1:
            findings.append(f"GATE_INSTANCE_COUNT:{gate_id}:{len(records)}")
            continue
        record = records[0]
        if record.get("status") != "CLOSED":
            findings.append(f"GATE_STATUS_NOT_CLOSED:{gate_id}")
        if record.get("decision") != "PASSED":
            findings.append(f"GATE_DECISION_NOT_PASSED:{gate_id}")
        content_hash = record.get("content_hash")
        if not _valid_hash(content_hash):
            findings.append(f"GATE_CONTENT_HASH_INVALID:{gate_id}")
        required_roles = {record.get("owner_role"), record.get("reviewer_role")}
        missing_roles = {
            role
            for role in required_roles
            if isinstance(role, str) and role and role not in _signoff_roles(record.get("signoffs"))
        }
        for role in sorted(missing_roles):
            findings.append(f"GATE_SIGNOFF_MISSING:{gate_id}:{role}")
        evidence_relative = _normalise_declared_relative(record.get("evidence_report"))
        if evidence_relative is None:
            findings.append(f"GATE_EVIDENCE_PATH_INVALID:{gate_id}")
            continue
        evidence_path = root / evidence_relative
        if not evidence_path.is_file():
            findings.append(f"GATE_EVIDENCE_REPORT_MISSING:{gate_id}:{evidence_relative}")
        elif _valid_hash(content_hash) and _sha256(evidence_path) != content_hash:
            findings.append(f"GATE_EVIDENCE_HASH_MISMATCH:{gate_id}")
    return sorted(set(findings))


def _validator_error_codes(result: Mapping[str, Any]) -> tuple[str, ...]:
    errors = result.get("errors")
    if not isinstance(errors, list):
        return ("INVALID_VALIDATOR_RESULT",)
    codes = {
        str(error.get("code", "UNKNOWN_VALIDATION_ERROR"))
        for error in errors
        if isinstance(error, Mapping)
    }
    return tuple(sorted(codes))


def git_state(root: Path = ROOT) -> tuple[bool, bool, bool | None]:
    probe = subprocess.run(
        ["git", "rev-parse", "--is-inside-work-tree"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if probe.returncode != 0 or probe.stdout.strip() != "true":
        return False, False, None
    commit = subprocess.run(
        ["git", "rev-parse", "--verify", "HEAD"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    status = subprocess.run(
        ["git", "status", "--porcelain=v1", "--untracked-files=all"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    return True, commit.returncode == 0, bool(status.stdout.strip())


def _load_or_finding(path: Path, code: str, findings: list[str]) -> Any:
    try:
        return _load_machine_document(path)
    except Exception as exc:
        findings.append(f"{code}:{type(exc).__name__}")
        return None


def audit(root: str | Path = ROOT) -> AuditResult:
    root_path = Path(root).resolve()
    missing: set[str] = set()
    placeholders: dict[str, int] = {}
    skipped_templates: set[str] = set()
    skipped_future_stage: set[str] = set()
    read_errors: list[str] = []
    sensitive: list[str] = []

    project_path = root_path / PROJECT_FREEZE_RELATIVE
    project_document = None
    project_findings: list[str] = []
    if project_path.is_file():
        project_document = _load_or_finding(
            project_path, "PROJECT_FREEZE_LOAD_ERROR", project_findings
        )
    locked_paths, declared_path_findings = _declared_locked_registries(project_document)
    project_findings.extend(declared_path_findings)

    public_data_path = root_path / PUBLIC_DATA_FEASIBILITY_RELATIVE
    public_registry_findings: list[str] = []
    public_data_document = None
    if public_data_path.is_file():
        public_data_document = _load_or_finding(
            public_data_path, "PUBLIC_DATA_FEASIBILITY_LOAD_ERROR", public_registry_findings
        )
    public_registry_findings.extend(_public_data_registry_audit(public_data_document))

    required = set(REQUIRED) | locked_paths
    for relative in sorted(required):
        path = root_path / relative
        if not path.is_file():
            missing.add(relative)
            continue
        if path.suffix.lower() not in MACHINE_SUFFIXES:
            continue
        try:
            count, skipped = _placeholder_audit(path)
        except Exception as exc:
            read_errors.append(f"{relative}:{type(exc).__name__}")
            continue
        if relative in FUTURE_STAGE_PLACEHOLDER_EXEMPT:
            skipped_future_stage.add(relative)
        elif skipped:
            skipped_templates.add(relative)
        elif count:
            placeholders[relative] = count

    secret_findings, secret_read_errors = _secret_scan(root_path)
    sensitive.extend(secret_findings)
    read_errors.extend(secret_read_errors)

    project_findings.extend(_project_freeze_audit(project_document))

    pipeline_path = root_path / PIPELINE_RELATIVE
    registry_path = root_path / GATE_REGISTRY_RELATIVE
    report_path = root_path / READINESS_REPORT_RELATIVE
    gate_load_findings: list[str] = []
    pipeline_document = (
        _load_or_finding(pipeline_path, "PIPELINE_LOAD_ERROR", gate_load_findings)
        if pipeline_path.is_file()
        else None
    )
    registry_document = (
        _load_or_finding(registry_path, "GATE_REGISTRY_LOAD_ERROR", gate_load_findings)
        if registry_path.is_file()
        else None
    )
    report_document = (
        _load_or_finding(report_path, "G0_GP0_REPORT_LOAD_ERROR", gate_load_findings)
        if report_path.is_file()
        else None
    )
    gate_findings = gate_load_findings + _p0_gate_audit(
        root_path, pipeline_document, registry_document, report_document
    )

    try:
        pipeline_result = validate_pipeline_dag(pipeline_path)
    except Exception as exc:  # A readiness verifier must fail closed.
        pipeline_result = {
            "valid": False,
            "errors": [{"code": f"VALIDATOR_EXCEPTION_{type(exc).__name__}"}],
        }
    pipeline_codes = _validator_error_codes(pipeline_result)
    pipeline_valid = pipeline_result.get("valid") is True and not pipeline_codes

    try:
        governance_result = validate_governance_links(root_path)
    except Exception as exc:  # A readiness verifier must fail closed.
        governance_result = {
            "valid": False,
            "errors": [{"code": f"VALIDATOR_EXCEPTION_{type(exc).__name__}"}],
        }
    governance_codes = _validator_error_codes(governance_result)
    governance_valid = governance_result.get("valid") is True and not governance_codes

    try:
        semantic_result = validate_p0_scientific_semantics(root_path)
    except Exception as exc:  # A readiness verifier must fail closed.
        semantic_result = {
            "valid": False,
            "errors": [{"code": f"VALIDATOR_EXCEPTION_{type(exc).__name__}"}],
        }
    semantic_codes = _validator_error_codes(semantic_result)
    semantic_valid = semantic_result.get("valid") is True and not semantic_codes

    is_repo, has_commit, dirty = git_state(root_path)
    project_findings = sorted(set(project_findings))
    public_registry_findings = sorted(set(public_registry_findings))
    gate_findings = sorted(set(gate_findings))
    ready = all(
        (
            not missing,
            not placeholders,
            not read_errors,
            not sensitive,
            not project_findings,
            not public_registry_findings,
            not gate_findings,
            pipeline_valid,
            governance_valid,
            semantic_valid,
            is_repo,
            has_commit,
            dirty is False,
        )
    )
    return AuditResult(
        ready=ready,
        missing_files=tuple(sorted(missing)),
        unresolved_placeholders=dict(sorted(placeholders.items())),
        template_files_skipped=tuple(sorted(skipped_templates)),
        future_stage_placeholder_files_skipped=tuple(sorted(skipped_future_stage)),
        machine_read_errors=tuple(sorted(set(read_errors))),
        sensitive_assignments=tuple(sorted(set(sensitive))),
        project_freeze_ready=not project_findings,
        project_freeze_findings=tuple(project_findings),
        public_data_registry_valid=not public_registry_findings,
        public_data_registry_findings=tuple(public_registry_findings),
        g0_gp0_ready=not gate_findings,
        g0_gp0_findings=tuple(gate_findings),
        pipeline_dag_valid=pipeline_valid,
        pipeline_dag_error_codes=pipeline_codes,
        governance_links_valid=governance_valid,
        governance_link_error_codes=governance_codes,
        p0_scientific_semantics_valid=semantic_valid,
        p0_scientific_semantic_error_codes=semantic_codes,
        git_repository=is_repo,
        git_has_commit=has_commit,
        git_dirty=dirty,
    )


def _print_findings(prefix: str, values: Iterable[str]) -> None:
    for value in values:
        print(f"{prefix} {value}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="return a non-zero status when P0 is not Gate-ready",
    )
    args = parser.parse_args(argv)
    result = audit()

    if args.json:
        print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
    else:
        print(f"P0_READY={str(result.ready).lower()}")
        print(f"MISSING_FILES={len(result.missing_files)}")
        print(f"FILES_WITH_TBD={len(result.unresolved_placeholders)}")
        print(f"TEMPLATE_FILES_SKIPPED={len(result.template_files_skipped)}")
        print(
            "FUTURE_STAGE_PLACEHOLDER_FILES_SKIPPED="
            f"{len(result.future_stage_placeholder_files_skipped)}"
        )
        print(f"MACHINE_READ_ERRORS={len(result.machine_read_errors)}")
        print(f"SENSITIVE_ASSIGNMENTS={len(result.sensitive_assignments)}")
        print(f"PROJECT_FREEZE_READY={str(result.project_freeze_ready).lower()}")
        print(
            f"PUBLIC_DATA_REGISTRY_VALID={str(result.public_data_registry_valid).lower()}"
        )
        print(f"G0_GP0_READY={str(result.g0_gp0_ready).lower()}")
        print(f"PIPELINE_DAG_VALID={str(result.pipeline_dag_valid).lower()}")
        print(f"GOVERNANCE_LINKS_VALID={str(result.governance_links_valid).lower()}")
        print(
            "P0_SCIENTIFIC_SEMANTICS_VALID="
            f"{str(result.p0_scientific_semantics_valid).lower()}"
        )
        print(f"GIT_REPOSITORY={str(result.git_repository).lower()}")
        print(f"GIT_HAS_COMMIT={str(result.git_has_commit).lower()}")
        print(f"GIT_DIRTY={result.git_dirty}")
        _print_findings("MISSING", result.missing_files)
        for path, count in result.unresolved_placeholders.items():
            print(f"TBD {count:4d} {path}")
        _print_findings("TEMPLATE_SKIPPED", result.template_files_skipped)
        _print_findings(
            "FUTURE_STAGE_PLACEHOLDER_SKIPPED", result.future_stage_placeholder_files_skipped
        )
        _print_findings("MACHINE_READ_ERROR", result.machine_read_errors)
        _print_findings("SENSITIVE_ASSIGNMENT", result.sensitive_assignments)
        _print_findings("PROJECT_FREEZE_FINDING", result.project_freeze_findings)
        _print_findings(
            "PUBLIC_DATA_REGISTRY_FINDING", result.public_data_registry_findings
        )
        _print_findings("G0_GP0_FINDING", result.g0_gp0_findings)
        _print_findings("PIPELINE_DAG_ERROR", result.pipeline_dag_error_codes)
        _print_findings("GOVERNANCE_LINK_ERROR", result.governance_link_error_codes)
        _print_findings(
            "P0_SCIENTIFIC_SEMANTIC_ERROR",
            result.p0_scientific_semantic_error_codes,
        )

    return 1 if args.strict and not result.ready else 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Fail-closed checks for explicitly named future Nature submission roots.

There is no implicit scan root. Repository audits, governance, source, tests,
and evidence areas are refused even if explicitly supplied. Output is an
internal preparation record and is not submission material.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
import unicodedata
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "configs/governance/nature_submission_format.yaml"
POLICY_SHA256 = "6db7c7ef16dae9c265b0c17232e3fc57e837a493fd34ac30a5f204ea979be777"
MB = 1024 * 1024
WORD_RE = re.compile(r"[A-Za-z]+(?:[-'][A-Za-z]+)*|\d+(?:\.\d+)?")
MAIN_FILENAMES = frozenset(
    {
        "main.txt",
        "main_manuscript.txt",
        "manuscript.txt",
        "article.txt",
        "main.docx",
        "main_manuscript.docx",
        "manuscript.docx",
        "article.docx",
    }
)
SI_RE = re.compile(r"(?i)(?:supplementary|supp[-_ ]?info|(?:^|[\\/_-])si(?:[\\/_-]|$))")
ED_ITEM_RE = re.compile(
    r"(?i)^(?P<surname>[A-Za-z][A-Za-z'-]*)_ED(?P<kind>fig|table)"
    r"(?P<number>[1-9]\d*)(?P<extension>\.[A-Za-z0-9]+)$"
)
HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*$")
LATEX_TITLE_RE = re.compile(r"\\title\s*\{([^{}]+)\}", re.DOTALL)
LATEX_ABSTRACT_RE = re.compile(
    r"\\begin\s*\{abstract\}(.*?)\\end\s*\{abstract\}",
    re.DOTALL | re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class ValidationIssue:
    code: str
    message: str
    source: str
    line: int | None = None
    rule_id: str | None = None

class NonAuthoritativePolicyError(ValueError):
    """Caller attempted to replace the dated authoritative policy."""


class PolicyBytesMismatchError(ValueError):
    """The authoritative policy bytes differ from the reviewed snapshot."""


def add_issue(
    issues: list[ValidationIssue],
    code: str,
    message: str,
    source: Path | str,
    *,
    line: int | None = None,
    rule_id: str | None = None,
) -> None:
    issues.append(
        ValidationIssue(
            code=code,
            message=message,
            source=str(source).replace("\\", "/"),
            line=line,
            rule_id=rule_id,
        )
    )


def is_within(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
    except ValueError:
        return False
    return True

def is_reparse_point(path: Path) -> bool:
    """Recognize symlinks and Windows junction/reparse points."""
    try:
        metadata = os.lstat(path)
    except OSError:
        return False
    attributes = getattr(metadata, "st_file_attributes", 0)
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return stat.S_ISLNK(metadata.st_mode) or bool(attributes & reparse_flag)


def nested(config: Mapping[str, Any], dotted: str) -> Any:
    value: Any = config
    for part in dotted.split("."):
        if not isinstance(value, Mapping) or part not in value:
            raise KeyError(dotted)
        value = value[part]
    return value


def as_sequence(value: Any, name: str) -> Sequence[Any]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        raise ValueError(f"{name} must be a sequence")
    return value


def load_format_config(path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    """Load only the reviewed authoritative bytes; caller policy is forbidden."""
    requested = Path(path)
    authoritative = DEFAULT_CONFIG.resolve(strict=True)
    try:
        resolved = requested.resolve(strict=True)
    except OSError as exc:
        raise NonAuthoritativePolicyError(str(exc)) from exc
    if resolved != authoritative or is_reparse_point(requested):
        raise NonAuthoritativePolicyError(
            "only configs/governance/nature_submission_format.yaml is authoritative"
        )
    raw = requested.read_bytes()
    actual_hash = hashlib.sha256(raw).hexdigest()
    if actual_hash != POLICY_SHA256:
        raise PolicyBytesMismatchError(
            f"authoritative policy bytes do not match {POLICY_SHA256}"
        )
    try:
        parsed = json.loads(raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise PolicyBytesMismatchError(f"authoritative policy cannot be decoded: {exc}") from exc
    if not isinstance(parsed, dict):
        raise PolicyBytesMismatchError("Nature submission policy must be a mapping")
    return parsed


def validate_policy(config: Mapping[str, Any], source: Path, errors: list[ValidationIssue]) -> None:
    """Detect accidental weakening of the dated official-policy snapshot."""
    expected = {
        "document_class": "INTERNAL_NON_SUBMITTABLE",
        "checked_on": "2026-08-28",
        "target.mother_journal": "Nature",
        "target.mother_content_type": "Article",
        "target.child_journal_policy.target_specific_override_recheck_required": True,
        "article.title.maximum_characters_including_spaces": 75,
        "article.title.avoid": [
            "numbers",
            "acronyms",
            "abbreviations",
            "punctuation",
            "unnecessary_technical_terms",
            "active_verbs",
        ],
        "article.referenced_summary.target_words": 200,
        "article.main_references.guideline_maximum": 50,
        "article.methods.typical_maximum_words": 3000,
        "initial_submission.maximum_primary_file_megabytes": 30,
        "main_figures.widths_mm": [89, 183],
        "main_figures.maximum_height_mm": 170,
        "legends.hard_maximum_words_exclusive": 300,
        "extended_data.maximum_total_display_items": 10,
        "extended_data.maximum_width_mm": 180,
        "extended_data.maximum_height_mm": 170,
        "extended_data.maximum_dpi": 300,
        "extended_data.maximum_file_megabytes": 10,
        "supplementary_information.ordinary_figures_permitted": False,
        "language_separation.scan_only_explicit_submission_roots": True,
        "language_separation.repository_root_itself_permitted": False,
        "language_separation.scanned_plain_text_extensions": [".txt", ".csv", ".tsv"],
        "language_separation.portable_fail_closed_structured_text_extensions": [
            ".tex",
            ".html",
            ".htm",
            ".md",
            ".rst",
            ".json",
            ".yaml",
            ".yml",
            ".xml",
        ],
        "language_separation.main_file_policy.exact_names": [
            "main.txt",
            "main_manuscript.txt",
            "manuscript.txt",
            "article.txt",
            "main.docx",
            "main_manuscript.docx",
            "manuscript.docx",
            "article.docx",
        ],
        "language_separation.main_file_policy.allowed_extensions": [".txt", ".docx"],
        "language_separation.tool_role": "portable_preflight_only_not_final_package_validation",
    }
    for key, required in expected.items():
        try:
            actual = nested(config, key)
        except KeyError:
            add_issue(errors, "POLICY_REQUIRED_FIELD_MISSING", key, source)
            continue
        if actual != required:
            add_issue(
                errors,
                "POLICY_SNAPSHOT_MISMATCH",
                f"{key} must equal {required!r}, found {actual!r}",
                source,
            )
    required_urls = {
        "https://www.nature.com/nature/for-authors/formatting-guide",
        "https://www.nature.com/nature/for-authors/initial-submission",
        "https://www.nature.com/nature/for-authors/final-submission",
        "https://www.nature.com/nature/for-authors/supp-info",
        "https://research-figure-guide.nature.com/figures/building-and-exporting-figure-panels/",
        "https://research-figure-guide.nature.com/figures/extended-data-formatting-guidelines/",
        "https://www.nature.com/nature/editorial-policies/ai",
    }
    rows = config.get("official_sources")
    urls = (
        {row.get("url") for row in rows if isinstance(row, Mapping)}
        if isinstance(rows, list)
        else set()
    )
    missing_urls = sorted(required_urls - urls)
    if missing_urls:
        add_issue(
            errors,
            "POLICY_OFFICIAL_SOURCE_MISSING",
            "Missing official URL(s): " + ", ".join(missing_urls),
            source,
        )
    required_rules = {
        "VERSION_LANGUAGE", "QUALIFICATION_STAGE", "LOCK_LANGUAGE",
        "FINGERPRINT_LANGUAGE", "GATE_LANGUAGE", "PIPELINE_LANGUAGE",
        "APPROVAL_LANGUAGE", "CERTIFICATE_LANGUAGE", "AUDIT_LANGUAGE",
        "LEDGER_LANGUAGE", "MANIFEST_LANGUAGE", "INTERNAL_STATUS_TOKEN",
        "INTERNAL_PRIORITY_TOKEN", "INTERNAL_SERVER_VALIDATION_ID",
        "INTERNAL_GATE_ID", "SCHEMA_JARGON", "INTERNAL_PATH",
        "HASH_JARGON", "HEX_DIGEST", "INTERNAL_STATUS_LANGUAGE",
    }
    try:
        rules = as_sequence(
            nested(config, "language_separation.forbidden_internal_language_rules"),
            "forbidden_internal_language_rules",
        )
    except (KeyError, ValueError) as exc:
        add_issue(errors, "POLICY_LANGUAGE_RULES_INVALID", str(exc), source)
        return
    seen: set[str] = set()
    for index, rule in enumerate(rules):
        if not isinstance(rule, Mapping) or not isinstance(rule.get("id"), str):
            add_issue(errors, "POLICY_LANGUAGE_RULE_INVALID", f"rule {index}", source)
            continue
        rule_id = str(rule["id"])
        if rule_id in seen:
            add_issue(errors, "POLICY_DUPLICATE_LANGUAGE_RULE", rule_id, source, rule_id=rule_id)
        seen.add(rule_id)
        for field in ("pattern", "exception_pattern"):
            expression = rule.get(field)
            if expression is None:
                continue
            try:
                re.compile(str(expression))
            except re.error as exc:
                add_issue(errors, "POLICY_REGEX_INVALID", f"{rule_id}.{field}: {exc}", source)
    missing_rules = sorted(required_rules - seen)
    if missing_rules:
        add_issue(
            errors,
            "POLICY_LANGUAGE_RULE_MISSING",
            ", ".join(missing_rules),
            source,
        )


def path_has_reparse(path: Path) -> bool:
    """Check every existing component, including Windows junctions."""
    current = path.absolute()
    chain: list[Path] = []
    while True:
        chain.append(current)
        if current.parent == current:
            break
        current = current.parent
    return any(component.exists() and is_reparse_point(component) for component in chain)


def scope_root(
    raw: Path,
    forbidden: Sequence[Any],
    errors: list[ValidationIssue],
) -> Path | None:
    if path_has_reparse(raw):
        add_issue(
            errors,
            "SUBMISSION_REPARSE_POINT_FORBIDDEN",
            "Submission roots cannot traverse a symlink, junction, or reparse point",
            raw,
        )
        return None
    try:
        resolved = raw.resolve(strict=True)
    except (FileNotFoundError, OSError) as exc:
        add_issue(errors, "SUBMISSION_ROOT_UNAVAILABLE", str(exc), raw)
        return None
    if not resolved.is_dir():
        add_issue(errors, "SUBMISSION_ROOT_NOT_DIRECTORY", "Root must be a directory", resolved)
        return None
    if resolved == ROOT:
        add_issue(
            errors,
            "REPOSITORY_ROOT_FORBIDDEN",
            "The repository root is not submission material and will never be scanned",
            resolved,
        )
        return None
    if is_within(resolved, ROOT):
        for item in forbidden:
            prefix = (ROOT / str(item)).resolve(strict=False)
            if resolved == prefix or is_within(resolved, prefix):
                add_issue(
                    errors,
                    "INTERNAL_REPOSITORY_AREA_FORBIDDEN",
                    "Control, audit, source, test, evidence, and report areas are excluded",
                    resolved,
                )
                return None
    return resolved


def walk_files(root: Path, cap: int, errors: list[ValidationIssue]) -> list[Path]:
    """Walk without following reparse points and revalidate every resolved entry."""
    files: list[Path] = []
    pending = [root]
    while pending:
        current = pending.pop()
        if is_reparse_point(current):
            add_issue(
                errors,
                "SUBMISSION_REPARSE_POINT_FORBIDDEN",
                "A directory is a symlink, junction, or reparse point",
                current,
            )
            continue
        try:
            current_resolved = current.resolve(strict=True)
        except OSError as exc:
            add_issue(errors, "SUBMISSION_ENTRY_UNAVAILABLE", str(exc), current)
            continue
        if not is_within(current_resolved, root):
            add_issue(
                errors,
                "SUBMISSION_ENTRY_ESCAPES_ROOT",
                "Resolved directory escaped the explicit submission root",
                current,
            )
            continue
        try:
            entries = sorted(os.scandir(current), key=lambda item: item.name.casefold())
        except OSError as exc:
            add_issue(errors, "SUBMISSION_DIRECTORY_UNREADABLE", str(exc), current)
            continue
        for entry in entries:
            candidate = Path(entry.path)
            if is_reparse_point(candidate):
                add_issue(
                    errors,
                    "SUBMISSION_REPARSE_POINT_FORBIDDEN",
                    "A file or directory is a symlink, junction, or reparse point",
                    candidate,
                )
                continue
            try:
                resolved = candidate.resolve(strict=True)
            except OSError as exc:
                add_issue(errors, "SUBMISSION_ENTRY_UNAVAILABLE", str(exc), candidate)
                continue
            if not is_within(resolved, root):
                add_issue(
                    errors,
                    "SUBMISSION_ENTRY_ESCAPES_ROOT",
                    "Resolved entry escaped the explicit submission root",
                    candidate,
                )
                continue
            try:
                if entry.is_dir(follow_symlinks=False):
                    pending.append(candidate)
                elif entry.is_file(follow_symlinks=False):
                    files.append(candidate)
                else:
                    add_issue(
                        errors,
                        "UNSUPPORTED_SUBMISSION_ENTRY",
                        "Only regular files and directories are accepted",
                        candidate,
                    )
            except OSError as exc:
                add_issue(errors, "SUBMISSION_ENTRY_UNAVAILABLE", str(exc), candidate)
            if len(files) > cap:
                add_issue(
                    errors,
                    "SUBMISSION_FILE_COUNT_EXCEEDED",
                    f"More than {cap} files",
                    root,
                )
                return files
    return sorted(files, key=lambda value: value.as_posix().casefold())


_DEFAULT_IGNORABLE_RANGES = (
    (0x034F, 0x034F),
    (0x115F, 0x1160),
    (0x17B4, 0x17B5),
    (0x180B, 0x180F),
    (0x200B, 0x200F),
    (0x202A, 0x202E),
    (0x2060, 0x206F),
    (0x3164, 0x3164),
    (0xFE00, 0xFE0F),
    (0xFEFF, 0xFEFF),
    (0xFFA0, 0xFFA0),
    (0x1BCA0, 0x1BCA3),
    (0x1D173, 0x1D17A),
    (0xE0000, 0xE0FFF),
)


def is_default_ignorable(character: str) -> bool:
    codepoint = ord(character)
    return unicodedata.category(character) == "Cf" or any(
        lower <= codepoint <= upper for lower, upper in _DEFAULT_IGNORABLE_RANGES
    )


def normalize_visible_text(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text)
    return "".join(
        character
        for character in normalized
        if character != "\u00ad" and not is_default_ignorable(character)
    )


def read_utf8(path: Path, cap: int) -> str:
    if path.stat().st_size > cap:
        raise ValueError(f"text file exceeds {cap} bytes")
    return normalize_visible_text(path.read_bytes().decode("utf-8-sig", errors="strict"))


def office_member_has_user_visible_content(name: str) -> bool:
    """Separate rendered/user-visible parts from package-control XML."""
    lowered = name.casefold()
    if lowered in {
        "docprops/core.xml",
        "docprops/app.xml",
        "docprops/custom.xml",
        "ppt/commentauthors.xml",
        "xl/sharedstrings.xml",
        "xl/workbook.xml",
        "word/document.xml",
        "word/footnotes.xml",
        "word/endnotes.xml",
    }:
        return True
    visible_part_patterns = (
        r"word/(?:comments[^/]*|header\d+|footer\d+|drawing\d*)\.xml",
        r"word/(?:charts|diagrams|drawings)/[^/]+\.(?:xml|vml)",
        r"xl/(?:worksheets|comments|threadedcomments|drawings|charts)/[^/]+\.(?:xml|vml)",
        r"ppt/(?:slides|notesslides|comments|threadedcomments|drawings|charts)/[^/]+\.xml",
    )
    return any(re.fullmatch(pattern, lowered) for pattern in visible_part_patterns)


def visible_office_values(name: str, xml_root: ElementTree.Element) -> list[str]:
    """Return rendered text, alt text, and user-visible metadata only."""
    if not office_member_has_user_visible_content(name):
        return []
    values: list[str] = []
    for value in xml_root.itertext():
        normalized = normalize_visible_text(value)
        if normalized.strip():
            values.append(normalized)

    lowered = name.casefold()
    visible_attribute_names = {"alt", "author", "descr", "description", "title", "tooltip"}
    if lowered in {"docprops/custom.xml", "xl/workbook.xml"}:
        visible_attribute_names.add("name")
    for element in xml_root.iter():
        for attribute, value in element.attrib.items():
            local_name = attribute.rsplit("}", 1)[-1].casefold()
            if local_name not in visible_attribute_names:
                continue
            normalized = normalize_visible_text(value)
            if normalized.strip():
                values.append(normalized)
    return values


def extract_office_text(path: Path, cap: int) -> tuple[str, list[str]]:
    """Parse every control part but scan only user-visible Office content."""
    parts: list[str] = []
    ignored_metadata: list[str] = []
    consumed = 0
    seen_names: set[str] = set()
    xml_suffixes = (".xml", ".rels", ".vml")
    allowed_compression = {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}
    try:
        archive = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile, zipfile.LargeZipFile) as exc:
        raise ValueError(f"invalid Office Open XML file: {exc}") from exc
    with archive:
        infos = archive.infolist()
        if len(infos) > 10000:
            raise ValueError("Office package member count exceeds safety cap")
        for info in sorted(infos, key=lambda value: value.filename.casefold()):
            name = info.filename.replace("\\", "/")
            if name in seen_names:
                raise ValueError(f"duplicate Office package member: {name}")
            seen_names.add(name)
            if info.is_dir():
                continue
            if name.startswith("/") or ".." in name.split("/"):
                raise ValueError(f"unsafe Office package member path: {name}")
            if info.flag_bits & 0x1:
                raise ValueError(f"encrypted Office package member: {name}")
            if info.compress_type not in allowed_compression:
                raise ValueError(f"unsupported Office compression for member: {name}")
            if info.compress_size and info.file_size / info.compress_size > 1000:
                raise ValueError("Office member compression ratio exceeds safety cap")
            if name.casefold() == "docprops/thumbnail.jpeg":
                ignored_metadata.append(name)
                continue
            if not name.casefold().endswith(xml_suffixes):
                raise ValueError(
                    f"opaque Office member prevents complete portable scan: {name}"
                )
            consumed += info.file_size
            if consumed > cap:
                raise ValueError("Office XML content exceeds extraction cap")
            try:
                raw = archive.read(info)
            except (RuntimeError, NotImplementedError, OSError, zipfile.BadZipFile) as exc:
                raise ValueError(f"Office member cannot be read: {name}: {exc}") from exc
            try:
                xml_root = ElementTree.fromstring(raw)
            except ElementTree.ParseError as exc:
                raise ValueError(f"invalid Office XML member {name}: {exc}") from exc
            values = visible_office_values(name, xml_root)
            if values:
                parts.append("\n".join(values))
                parts.append("".join(values))
    if not parts:
        raise ValueError("no readable Office XML text or attributes found")
    return normalize_visible_text("\n".join(parts)), ignored_metadata

def compile_rules(
    config: Mapping[str, Any],
) -> list[tuple[str, re.Pattern[str], re.Pattern[str] | None]]:
    rows = as_sequence(
        nested(config, "language_separation.forbidden_internal_language_rules"),
        "forbidden_internal_language_rules",
    )
    compiled = []
    for row in rows:
        if not isinstance(row, Mapping):
            raise ValueError("language rule must be a mapping")
        exception = row.get("exception_pattern")
        compiled.append(
            (
                str(row["id"]),
                re.compile(str(row["pattern"])),
                re.compile(str(exception)) if exception is not None else None,
            )
        )
    return compiled


def scan_language(
    text: str,
    source: Path,
    rules: Sequence[tuple[str, re.Pattern[str], re.Pattern[str] | None]],
    errors: list[ValidationIssue],
) -> None:
    normalized = normalize_visible_text(text)
    for line_number, line in enumerate(normalized.splitlines(), 1):
        for rule_id, pattern, exception in rules:
            exception_spans = (
                [match.span() for match in exception.finditer(line)]
                if exception is not None
                else []
            )
            for match in pattern.finditer(line):
                if any(
                    start <= match.start() and match.end() <= end
                    for start, end in exception_spans
                ):
                    continue
                excerpt = match.group(0)
                add_issue(
                    errors,
                    "INTERNAL_PROJECT_LANGUAGE",
                    "Internal reproduction/governance language is not submit-ready: "
                    f"{excerpt[:80]!r}",
                    source,
                    line=line_number,
                    rule_id=rule_id,
                )

def is_main_file(path: Path) -> bool:
    """Recognize only exact reviewed names with preflight-scannable types."""
    return path.name.casefold() in MAIN_FILENAMES


def extract_title(text: str, extension: str) -> str | None:
    if extension != ".txt":
        return None
    for line in text.splitlines():
        candidate = line.strip()
        if not candidate:
            continue
        match = re.fullmatch(r"(?i)Title:\s*(.+)", candidate)
        return re.sub(r"\s+", " ", match.group(1)).strip() if match else None
    return None


def extract_summary(text: str, extension: str) -> str | None:
    if extension != ".txt":
        return None
    lines = text.splitlines()
    start: int | None = None
    for index, line in enumerate(lines):
        if re.fullmatch(r"(?i)(?:Referenced\s+)?Summary:\s*", line.strip()):
            start = index + 1
            break
    if start is None:
        return None
    terminator = re.compile(
        r"(?i)^(?:Main text|Introduction|Results|Discussion|Methods|References):\s*$"
    )
    selected: list[str] = []
    for line in lines[start:]:
        if terminator.fullmatch(line.strip()):
            break
        selected.append(line)
    return "\n".join(selected).strip() or None

def check_main_structure(
    path: Path,
    text: str,
    config: Mapping[str, Any],
    errors: list[ValidationIssue],
    warnings: list[ValidationIssue],
) -> None:
    title = extract_title(text, path.suffix.casefold())
    limit = int(nested(config, "article.title.maximum_characters_including_spaces"))
    if title is None:
        add_issue(warnings, "TITLE_NOT_MACHINE_DETECTED", "Confirm title length manually", path)
    elif len(title) > limit:
        add_issue(
            errors,
            "TITLE_TOO_LONG",
            f"Title has {len(title)} characters; maximum is {limit}",
            path,
        )
    summary = extract_summary(text, path.suffix.casefold())
    if summary is None:
        add_issue(
            warnings,
            "SUMMARY_NOT_MACHINE_DETECTED",
            "Confirm the fully referenced approximately 200-word summary manually",
            path,
        )
        return
    target = int(nested(config, "article.referenced_summary.target_words"))
    tolerance = int(nested(config, "article.referenced_summary.counting_tolerance_words"))
    count = len(WORD_RE.findall(summary))
    if not target - tolerance <= count <= target + tolerance:
        add_issue(
            errors,
            "SUMMARY_WORD_COUNT_OUTSIDE_TARGET",
            f"Summary has {count} words; target range is {target-tolerance}-{target+tolerance}",
            path,
        )
    citation = (
        re.search(r"\[[0-9,;–— -]+\]", summary)
        or re.search(r"\\cite(?:t|p)?\s*\{", summary)
        or re.search(r"\^[0-9]", summary)
    )
    if not citation:
        add_issue(
            warnings,
            "SUMMARY_REFERENCE_NOT_DETECTED",
            "The summary must be fully referenced; no citation marker was detected",
            path,
        )


def is_si_path(path: Path, root: Path) -> bool:
    return bool(SI_RE.search(path.relative_to(root).as_posix()))


def is_ed_path(path: Path, root: Path) -> bool:
    relative = path.relative_to(root)
    exact_directory = any(
        re.sub(r"[- ]+", "_", part).casefold() == "extended_data"
        for part in relative.parts[:-1]
    )
    return exact_directory or ED_ITEM_RE.match(path.name) is not None


def check_si_text(path: Path, text: str, errors: list[ValidationIssue]) -> None:
    figure = re.compile(r"(?i)\bSupplementary\s+(?:Fig\.?|Figure)\s*\d+")
    allowed = {
        "supplementary methods", "supplementary table", "supplementary tables",
        "supplementary discussion", "supplementary equation",
        "supplementary equations", "supplementary notes", "supplementary data",
        "supplementary video", "supplementary videos", "supplementary audio",
        "supplementary video and audio legends", "supplementary information",
    }
    for number, line in enumerate(text.splitlines(), 1):
        if figure.search(line):
            add_issue(
                errors,
                "SI_ORDINARY_FIGURE_FORBIDDEN",
                "Additional ordinary figures must be prepared as Extended Data",
                path,
                line=number,
            )
        heading_match = HEADING_RE.match(line)
        if heading_match:
            heading_text = heading_match.group(1)
        elif re.fullmatch(r"Supplementary[^:]{0,100}:\s*", line.strip(), re.IGNORECASE):
            heading_text = line.strip().rstrip(":").strip()
        else:
            continue
        heading = re.sub(r"\s+", " ", heading_text).strip().casefold()
        if heading.startswith("supplementary") and not any(
            heading.startswith(prefix) for prefix in allowed
        ):
            add_issue(
                errors,
                "SI_CATEGORY_NOT_RECOGNIZED",
                f"SI heading is not an official category: {heading_text!r}",
                path,
                line=number,
            )


def check_legend_lengths(
    path: Path,
    text: str,
    config: Mapping[str, Any],
    errors: list[ValidationIssue],
) -> None:
    limit = int(nested(config, "legends.hard_maximum_words_exclusive"))
    lines = text.splitlines()
    candidates: list[tuple[int, int | None]] = []
    for index, line in enumerate(lines):
        markdown = re.match(r"^\s{0,3}(#{1,6})\s+(.+?)\s*$", line)
        if markdown and (
            "legend" in markdown.group(2).casefold()
            or re.match(
                r"(?i)(?:extended data )?(?:fig\.?|figure)\s*\d+",
                markdown.group(2),
            )
        ):
            candidates.append((index, len(markdown.group(1))))
            continue
        if re.fullmatch(
            r"(?i)(?:Extended Data )?(?:Fig\.?|Figure)\s*\d+\s+Legend:\s*",
            line.strip(),
        ):
            candidates.append((index, None))
    for start, markdown_level in candidates:
        end = len(lines)
        for index in range(start + 1, len(lines)):
            if markdown_level is not None:
                heading = re.match(r"^\s{0,3}(#{1,6})\s+", lines[index])
                if heading and len(heading.group(1)) <= markdown_level:
                    end = index
                    break
            elif re.fullmatch(r"[A-Za-z][^:]{0,100}:\s*", lines[index].strip()):
                end = index
                break
        count = len(WORD_RE.findall("\n".join(lines[start + 1 : end])))
        if count >= limit:
            add_issue(
                errors,
                "FIGURE_LEGEND_TOO_LONG",
                f"Legend has {count} words; it must have fewer than {limit}",
                path,
                line=start + 1,
            )

def check_extended_data(
    root: Path,
    files: Sequence[Path],
    config: Mapping[str, Any],
    errors: list[ValidationIssue],
    warnings: list[ValidationIssue],
) -> None:
    accepted = {
        str(value).casefold()
        for value in as_sequence(nested(config, "extended_data.accepted_formats"), "formats")
    }
    maximum_bytes = int(nested(config, "extended_data.maximum_file_megabytes")) * MB
    maximum_items = int(nested(config, "extended_data.maximum_total_display_items"))
    image_extensions = {".jpg", ".jpeg", ".tif", ".tiff", ".eps", ".png", ".pdf", ".svg"}
    item_sources: dict[tuple[str, int], Path] = {}
    for path in files:
        if not is_ed_path(path, root) or path.suffix.casefold() not in image_extensions:
            continue
        match = ED_ITEM_RE.match(path.name)
        if match is None:
            add_issue(
                errors,
                "EXTENDED_DATA_FILENAME_INVALID",
                "Use CorrespondingAuthorSurname_EDfigN.ext or "
                "CorrespondingAuthorSurname_EDtableN.ext",
                path,
            )
            continue
        extension = match.group("extension").casefold()
        if extension not in accepted:
            add_issue(
                errors,
                "EXTENDED_DATA_FORMAT_INVALID",
                f"Unsupported format {extension}",
                path,
            )
        if path.stat().st_size > maximum_bytes:
            add_issue(errors, "EXTENDED_DATA_FILE_TOO_LARGE", "Extended Data exceeds 10 MB", path)
        item_id = (match.group("kind").casefold(), int(match.group("number")))
        previous = item_sources.get(item_id)
        if previous is not None:
            add_issue(
                errors,
                "EXTENDED_DATA_DUPLICATE_NUMBER",
                f"Duplicate Extended Data {item_id[0]} number {item_id[1]}; "
                f"first seen at {previous.name}",
                path,
            )
        else:
            item_sources[item_id] = path
        add_issue(
            warnings,
            "EXTENDED_DATA_VISUAL_CHECK_REQUIRED",
            "Confirm 180 x 170 mm maximum, RGB, no more than 300 dpi, and 5-7 pt labels",
            path,
        )
    if len(item_sources) > maximum_items:
        add_issue(
            errors,
            "EXTENDED_DATA_ITEM_COUNT_EXCEEDED",
            f"Found {len(item_sources)} items; maximum is {maximum_items}",
            root,
        )


def check_initial_file(
    path: Path,
    config: Mapping[str, Any],
    errors: list[ValidationIssue],
    warnings: list[ValidationIssue],
) -> None:
    if path.suffix.casefold() not in {".doc", ".docx", ".pdf"} or not is_main_file(path):
        return
    limit = int(nested(config, "initial_submission.maximum_primary_file_megabytes")) * MB
    if path.stat().st_size > limit:
        add_issue(errors, "INITIAL_PRIMARY_FILE_TOO_LARGE", "Initial Word/PDF exceeds 30 MB", path)
    add_issue(
        warnings,
        "LINE_NUMBERS_VISUAL_CHECK_REQUIRED",
        "Confirm review-copy line numbers; Nature can add them for Word, but PDF must show them",
        path,
    )


def result_document(
    roots: Sequence[Path],
    scanned_files: int,
    scanned_characters: int,
    errors: Sequence[ValidationIssue],
    warnings: Sequence[ValidationIssue],
    checked_on: Any,
) -> dict[str, Any]:
    order = lambda item: (item.source.casefold(), item.line or 0, item.code, item.rule_id or "")
    ordered_errors = sorted(errors, key=order)
    ordered_warnings = sorted(warnings, key=order)
    return {
        "schema_version": "1.0",
        "document_class": "INTERNAL_NON_SUBMITTABLE",
        "policy_checked_on": checked_on,
        "preflight_passed": not ordered_errors,
        "final_package_validated": False,
        "submission_roots": [str(root).replace("\\", "/") for root in roots],
        "errors": [asdict(item) for item in ordered_errors],
        "warnings": [asdict(item) for item in ordered_warnings],
        "summary": {
            "root_count": len(roots),
            "scanned_text_container_count": scanned_files,
            "scanned_character_count": scanned_characters,
            "error_count": len(ordered_errors),
            "warning_count": len(ordered_warnings),
        },
        "professional_language_note": (
            "Use domain terminology for urban road transportation networks, traffic signal "
            "control, resilience under extreme events, traffic simulation, and physics-informed "
            "neural networks. This is human editorial guidance, not a keyword allowlist."
        ),
        "preflight_scope_note": (
            "Passing this portable preflight does not validate or certify a final package. "
            "Independent extraction and visual review remain separate requirements."
        ),
        "child_journal_note": (
            "Before submission to a Nature Portfolio child journal, recheck its current official "
            "instructions and apply a target-specific override."
        ),
    }


def preflight_submission_roots(
    submission_roots: Sequence[Path | str],
    *,
    config_path: Path | str = DEFAULT_CONFIG,
) -> dict[str, Any]:
    """Run a portable preflight; never certify a final submission package."""
    errors: list[ValidationIssue] = []
    warnings: list[ValidationIssue] = []
    policy_path = Path(config_path)
    try:
        config = load_format_config(policy_path)
    except NonAuthoritativePolicyError as exc:
        add_issue(errors, "NONAUTHORITATIVE_POLICY_FORBIDDEN", str(exc), policy_path)
        return result_document([], 0, 0, errors, warnings, None)
    except PolicyBytesMismatchError as exc:
        add_issue(errors, "POLICY_BYTES_MISMATCH", str(exc), policy_path)
        return result_document([], 0, 0, errors, warnings, None)
    except (OSError, ValueError) as exc:
        add_issue(errors, "POLICY_LOAD_FAILED", str(exc), policy_path)
        return result_document([], 0, 0, errors, warnings, None)
    validate_policy(config, DEFAULT_CONFIG, errors)
    try:
        separation = nested(config, "language_separation")
        if not isinstance(separation, Mapping):
            raise ValueError("language_separation must be a mapping")
        forbidden = as_sequence(separation["forbidden_repository_prefixes"], "forbidden prefixes")
        plain_text_extensions = {
            str(value).casefold()
            for value in as_sequence(
                separation["scanned_plain_text_extensions"], "plain text extensions"
            )
        }
        structured_text_extensions = {
            str(value).casefold()
            for value in as_sequence(
                separation["portable_fail_closed_structured_text_extensions"],
                "structured text extensions",
            )
        }
        office_extensions = {
            str(value).casefold()
            for value in as_sequence(separation["scanned_office_extensions"], "office extensions")
        }
        opaque_extensions = {
            str(value).casefold()
            for value in as_sequence(
                separation["portable_fail_closed_unscannable_extensions"],
                "unscannable extensions",
            )
        }
        raster_extensions = {
            str(value).casefold()
            for value in as_sequence(
                separation["portable_raster_requires_independent_visual_review"],
                "raster extensions",
            )
        }
        text_cap = int(separation["maximum_text_file_megabytes"]) * MB
        file_cap = int(separation["maximum_files_per_root"])
        rules = compile_rules(config)
    except (KeyError, TypeError, ValueError, re.error) as exc:
        add_issue(errors, "POLICY_RUNTIME_INVALID", str(exc), DEFAULT_CONFIG)
        return result_document([], 0, 0, errors, warnings, config.get("checked_on"))
    if not submission_roots:
        add_issue(
            errors,
            "EXPLICIT_SUBMISSION_ROOT_REQUIRED",
            "No implicit repository scan is allowed",
            "<command-line>",
        )
        return result_document([], 0, 0, errors, warnings, config.get("checked_on"))
    roots = [
        resolved
        for raw in submission_roots
        if (resolved := scope_root(Path(raw), forbidden, errors)) is not None
    ]
    roots.sort(key=lambda value: value.as_posix().casefold())
    for index, first in enumerate(roots):
        for second in roots[index + 1 :]:
            if is_within(second, first):
                add_issue(
                    errors,
                    "OVERLAPPING_SUBMISSION_ROOTS",
                    "Nested roots would scan content twice",
                    second,
                )
    scanned_files = 0
    scanned_characters = 0
    recognized_main_seen = False
    for root in roots:
        files = walk_files(root, file_cap, errors)
        check_extended_data(root, files, config, errors, warnings)
        for path in files:
            check_initial_file(path, config, errors, warnings)
            extension = path.suffix.casefold()
            if is_main_file(path):
                recognized_main_seen = True
            relative = path.relative_to(root)
            for component in relative.parts:
                scan_language(
                    re.sub(r"[_-]+", " ", component),
                    path,
                    rules,
                    errors,
                )
            text: str | None = None
            if extension in plain_text_extensions:
                try:
                    text = read_utf8(path, text_cap)
                except (OSError, UnicodeError, ValueError) as exc:
                    add_issue(errors, "SUBMISSION_TEXT_UNREADABLE", str(exc), path)
            elif extension in office_extensions:
                try:
                    text, ignored_metadata = extract_office_text(path, text_cap)
                except Exception as exc:  # fail-closed container boundary
                    add_issue(
                        errors,
                        "SUBMISSION_OFFICE_INCOMPLETELY_SCANNED",
                        f"{type(exc).__name__}: {exc}",
                        path,
                    )
                else:
                    for member in ignored_metadata:
                        add_issue(
                            warnings,
                            "OFFICE_STANDARD_METADATA_VISUAL_REVIEW_REQUIRED",
                            f"Ignored exact standard metadata member {member}; "
                            "independent visual review remains required",
                            path,
                        )
            elif extension in structured_text_extensions:
                add_issue(
                    errors,
                    "FAIL_CLOSED_UNSUPPORTED_STRUCTURED_TEXT",
                    "Raw bytes cannot honestly represent rendered structured content; "
                    "a semantic extractor is not implemented",
                    path,
                )
            elif extension in opaque_extensions:
                add_issue(
                    errors,
                    "FAIL_CLOSED_UNSCANNABLE_FORMAT",
                    "Portable preflight cannot bind or completely inspect this format; "
                    "independent extraction and visual review are required",
                    path,
                )
            elif extension in raster_extensions:
                add_issue(
                    errors,
                    "FAIL_CLOSED_UNSCANNABLE_VISUAL",
                    "Portable preflight cannot inspect rasterized visible text; "
                    "independent visual review is required",
                    path,
                )
            else:
                add_issue(
                    errors,
                    "UNKNOWN_SUBMISSION_EXTENSION",
                    f"No complete scanner is defined for extension {extension or '<none>'}",
                    path,
                )
            if text is None:
                continue
            scanned_files += 1
            scanned_characters += len(text)
            scan_language(text, path, rules, errors)
            if is_main_file(path):
                check_main_structure(path, text, config, errors, warnings)
            if is_si_path(path, root):
                check_si_text(path, text, errors)
            if "legend" in path.stem.casefold() or is_main_file(path):
                check_legend_lengths(path, text, config, errors)
    if roots and not recognized_main_seen:
        add_issue(
            errors,
            "MAIN_MANUSCRIPT_NOT_FOUND",
            "Use one exact reviewed main-text name: main, main_manuscript, manuscript, "
            "or article with .txt or .docx",
            roots[0],
        )
    return result_document(
        roots,
        scanned_files,
        scanned_characters,
        errors,
        warnings,
        config.get("checked_on"),
    )

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run a conservative preflight on named future Nature submission directories."
    )
    parser.add_argument(
        "--submission-root",
        action="append",
        required=True,
        type=Path,
        help="Prospective submission directory; repeat to add another root",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="New internal JSON report outside every submission root; never overwritten",
    )
    parser.add_argument("--fail-on-warning", action="store_true")
    return parser


def append_result_error(result: dict[str, Any], issue: ValidationIssue) -> None:
    errors = result["errors"]
    if not isinstance(errors, list):  # pragma: no cover - internal invariant
        raise TypeError("result errors must be a list")
    errors.append(asdict(issue))
    errors.sort(
        key=lambda item: (
            str(item["source"]).casefold(),
            int(item["line"] or 0),
            str(item["code"]),
            str(item["rule_id"] or ""),
        )
    )
    result["preflight_passed"] = False
    summary = result["summary"]
    if isinstance(summary, dict):
        summary["error_count"] = len(errors)


def resolve_output_path(
    output: Path,
    submission_roots: Sequence[Path],
) -> tuple[Path | None, ValidationIssue | None]:
    """Require an outside-root, non-reparse, not-yet-existing report path."""
    if output.exists() or output.is_symlink():
        return None, ValidationIssue(
            "OUTPUT_ALREADY_EXISTS",
            "Output is exclusive and will not overwrite an existing entry",
            str(output).replace("\\", "/"),
        )
    parent = output.parent if output.parent != Path("") else Path(".")
    if path_has_reparse(parent):
        return None, ValidationIssue(
            "OUTPUT_REPARSE_POINT_FORBIDDEN",
            "Output cannot traverse a symlink, junction, or reparse point",
            str(output).replace("\\", "/"),
        )
    try:
        parent_resolved = parent.resolve(strict=True)
    except OSError as exc:
        return None, ValidationIssue(
            "OUTPUT_PARENT_UNAVAILABLE",
            str(exc),
            str(output).replace("\\", "/"),
        )
    if not parent_resolved.is_dir():
        return None, ValidationIssue(
            "OUTPUT_PARENT_NOT_DIRECTORY",
            "Output parent must be an existing directory",
            str(output).replace("\\", "/"),
        )
    candidate = parent_resolved / output.name
    for root in submission_roots:
        if candidate == root or is_within(candidate, root):
            return None, ValidationIssue(
                "OUTPUT_INSIDE_SUBMISSION_ROOT",
                "Internal preflight output must remain outside every submission root",
                str(candidate).replace("\\", "/"),
            )
    return candidate, None


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    result = preflight_submission_roots(args.submission_root)
    output_path: Path | None = None
    if args.output is not None:
        resolved_roots: list[Path] = []
        for root in args.submission_root:
            try:
                resolved_roots.append(root.resolve(strict=True))
            except OSError:
                continue
        output_path, output_issue = resolve_output_path(args.output, resolved_roots)
        if output_issue is not None:
            append_result_error(result, output_issue)
    rendered = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output is None or output_path is None:
        sys.stdout.write(rendered)
    else:
        try:
            with output_path.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(rendered)
        except (FileExistsError, OSError) as exc:
            issue = ValidationIssue(
                "OUTPUT_EXCLUSIVE_WRITE_FAILED",
                str(exc),
                str(output_path).replace("\\", "/"),
            )
            append_result_error(result, issue)
            sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    if not result["preflight_passed"]:
        return 1
    if args.fail_on_warning and result["warnings"]:
        return 2
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

from __future__ import annotations

import csv
import hashlib
import json
import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from scripts.validate_nature_submission import (
    DEFAULT_CONFIG,
    ValidationIssue,
    compile_rules,
    load_format_config,
    scan_language,
)

ROOT = Path(__file__).resolve().parents[2]
ARTICLE = ROOT / "docs" / "submission_templates" / "nature_article_result_neutral_scaffold.md"
DISPLAY = ROOT / "docs" / "submission_templates" / "nature_display_item_architecture.md"
ARCHITECTURE = (
    ROOT / "configs" / "governance" / "submission_templates" / "nature_article_architecture.yaml"
)
SOURCE_DATA = (
    ROOT / "configs" / "governance" / "submission_templates" / "nature_source_data_empty.csv"
)
AUTHOR_METADATA = (
    ROOT / "configs" / "governance" / "submission_templates" / "nature_author_metadata_empty.csv"
)
TEMPLATE_FILES = (ARTICLE, DISPLAY, ARCHITECTURE, SOURCE_DATA, AUTHOR_METADATA)
RESULT_NEUTRAL_TEMPLATE_SHA256 = {
    ARTICLE: "fccd79967e80825a59729936cb310cdcc84725ac1dfecfd6b1060ea49979825a",
    DISPLAY: "3da5b51ef6033622142543f3a67c0f2515774a6793d80f32cba298d99fee32d8",
    ARCHITECTURE: "57477ff60730c9324db077c8dad3d1557363c7b124c87175d3a79bf3b5f2d2ba",
    SOURCE_DATA: "ba8d601b3cc84211d52d8ccfcfc3e1ff9f20b87fa75bbe49e5b5dbb0b67619f8",
    AUTHOR_METADATA: "19ce70467052207058227cfc44d909eea55d136bc3db4eeb42e7fedb53dea02a",
}

FIGURE_TABLE_FIELDS = {
    "Scientific question",
    "Required input",
    "Scientific unit",
    "Uncertainty or error reporting",
    "Minimum Source Data fields",
}
ARTICLE_HEADINGS = {
    "## Title",
    "## Referenced summary paragraph",
    "## Main text",
    "## Methods",
    "## Data Availability",
    "## Code Availability",
    "## Author contributions",
    "## AI use disclosure",
}
ARTICLE_PLACEHOLDERS = {
    "[TITLE",
    "[AUTHOR NAMES",
    "[EVIDENCE",
    "[DATA AVAILABILITY",
    "[CODE AVAILABILITY",
    "[AUTHOR CONTRIBUTIONS",
    "[AI USE DISCLOSURE",
}
METHOD_HEADINGS = {
    "### Study design and scientific scope",
    "### Information-availability clock and prediction origin",
    "### Independent spillback and operational outcomes",
    "### Physics-informed and hybrid measurement methods",
    "### Comparator methods and resource parity",
    "### Prospective cascade prognosis analysis",
    "### Multicomponent marginal measurement analysis",
    "### Traffic signal intervention and interference analysis",
    "### Statistical analysis and sample size",
    "### Computing-condition sensitivity",
    "### Reproducibility and Source Data",
    "### Ethics, privacy, and field operations",
}
SOURCE_DATA_BASE_HEADERS = (
    "source_row_id",
    "figure_number",
    "panel_label",
    "city_id",
    "site_id",
    "event_cluster_id",
    "event_id",
    "assignment_cluster_id",
    "scientific_unit_type",
    "scientific_unit_id",
    "road_element_id",
    "time_utc",
    "prediction_horizon_seconds",
    "method_family",
    "method_name",
    "comparator_name",
    "endpoint_name",
    "component_name",
    "observed_value",
    "predicted_value",
    "effect_measure",
    "measurement_unit",
    "uncertainty_lower",
    "uncertainty_upper",
    "missingness_reason",
    "failure_reason",
    "source_reference",
)
SOURCE_DATA_CLOCK_HEADERS = (
    "source_event_time_utc",
    "receipt_time_utc",
    "available_time_utc",
    "issue_time_utc",
)
EXPECTED_MAIN_FIGURE_PANEL_COUNT = 25
EXPECTED_MINIMUM_SOURCE_DATA_FIELD_COUNT = 129
EXPECTED_PANEL_FIELD_MAP_SHA256 = "b90ab908ffa5c185df4ea547b939b965beaa9387a28edc7cf014df1c3ec93d51"
AUTHOR_REQUIRED_HEADERS = {
    "author_order",
    "full_name",
    "orcid",
    "affiliation_names",
    "present_address",
    "corresponding_author",
    "email",
    "contribution_terms",
    "competing_interests_declaration",
    "funding_acknowledgement",
}
UNSUPPORTED_CLAIM_PATTERNS = {
    "significance": re.compile(r"(?i)\b(?:significant|significantly|significance)\b"),
    "probability_value": re.compile(r"(?i)\b[qp]\s*(?:<=|>=|=|<|>)\s*\d"),
    "percentage_effect": re.compile(
        r"(?i)\b(?:improved?|reduced?|increased?|outperformed?)\b[^\n]{0,50}\b\d+(?:\.\d+)?\s*%"
    ),
    "quantified_outcome": re.compile(
        r"(?i)\b(?:reduced?|increased?|improved?|decreased?|lowered?|raised?|cut)\b"
        r"[^\n.]{0,60}\b(?:by\s+)?\d+(?:\.\d+)?\s*"
        r"(?:seconds?|minutes?|hours?|vehicles?|trips?|percentage\s+points?|%)\b"
    ),
    "comparative_outcome": re.compile(
        r"(?i)\b(?:candidate|proposed)\s+(?:model|method|controller|strategy)\b"
        r"[^\n.]{0,80}\b(?:(?:yielded|achieved|produced|showed|had)\s+"
        r"(?:statistically\s+)?(?:better|worse|lower|higher|superior|inferior)\b|"
        r"outperformed\b|was\s+(?:statistically\s+)?(?:superior|inferior)\b)"
    ),
    "passive_quantified_comparison": re.compile(
        r"(?i)\b(?:mean\s+)?(?:delay|travel\s+time|queue\s+length|throughput|risk|error)\b"
        r"[^\n.]{0,40}\bwas\s+\d+(?:\.\d+)?\s*"
        r"(?:seconds?|minutes?|hours?|vehicles?|trips?|percentage\s+points?|%)\s+"
        r"(?:lower|higher|shorter|longer)\b[^\n.]{0,60}\bunder\s+the\s+"
        r"(?:candidate|proposed)\s+(?:model|method|controller|strategy)\b"
    ),
    "reported_result": re.compile(
        r"(?i)\b(?:we|this study)\s+(?:find|finds|found|show|shows|showed|demonstrate|"
        r"demonstrates|demonstrated|report|reports|reported)\b"
    ),
    "editorial_level": re.compile(
        r"(?i)\b(?:Nature[- ]level|achieved Nature|reached Nature|meets? Nature)\b"
    ),
    "submission_readiness": re.compile(
        r"(?i)\b(?:submission[- ]ready|ready for submission|ready to submit)\b"
    ),
}
CJK_CHARACTER = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")


def _strict_text(path: Path) -> str:
    raw = path.read_bytes()
    text = raw.decode("utf-8", errors="strict")
    assert not text.startswith("\ufeff"), f"UTF-8 BOM is forbidden: {path}"
    assert "\r" not in text, f"non-LF line ending: {path}"
    assert text.endswith("\n"), f"terminal LF missing: {path}"
    assert "\t" not in text, f"tab character found: {path}"
    assert not any(line.endswith((" ", "\t")) for line in text.splitlines()), (
        f"trailing whitespace found: {path}"
    )
    return text


def _architecture() -> dict[str, Any]:
    document = yaml.safe_load(_strict_text(ARCHITECTURE))
    assert isinstance(document, dict)
    return document


def _header_only_csv(path: Path) -> list[str]:
    text = _strict_text(path)
    rows = list(csv.reader(text.splitlines()))
    assert len(rows) == 1, f"{path.name} must contain exactly one header row"
    header = rows[0]
    assert header and all(header), f"blank header field in {path.name}"
    assert len(header) == len(set(header)), f"duplicate header field in {path.name}"
    return header


def _main_figure_minimum_source_data_fields(
    text: str,
) -> dict[tuple[int, str], tuple[str, ...]]:
    panels: dict[tuple[int, str], tuple[str, ...]] = {}
    for figure_number in range(1, 6):
        figure_heading = rf"^## Main Figure {figure_number}\b"
        figure_body = r"(?P<body>.*?)(?=^## Main Figure |^## Extended Data routing)"
        match = re.search(
            figure_heading + figure_body,
            text,
            flags=re.MULTILINE | re.DOTALL,
        )
        assert match is not None, f"Main Figure {figure_number} block missing"
        for line in match.group("body").splitlines():
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            if len(cells) != 6 or cells[0] not in {"a", "b", "c", "d", "e"}:
                continue
            fields = tuple(re.findall(r"`([a-z][a-z0-9_]*)`", cells[-1]))
            assert fields, (
                f"Main Figure {figure_number}{cells[0]} has no Minimum Source Data fields"
            )
            assert len(fields) == len(set(fields)), (
                f"Main Figure {figure_number}{cells[0]} repeats a Minimum Source Data field"
            )
            assert cells[-1] == ", ".join(f"`{field}`" for field in fields), (
                f"Main Figure {figure_number}{cells[0]} has unparsed Source Data text"
            )
            panel_id = (figure_number, cells[0])
            assert panel_id not in panels
            panels[panel_id] = fields
    return panels


@pytest.mark.parametrize("path", TEMPLATE_FILES, ids=lambda path: path.name)
def test_template_files_are_strict_utf8_lf_and_english(path: Path) -> None:
    text = _strict_text(path)
    assert CJK_CHARACTER.search(text) is None


def test_result_neutral_template_bytes_are_frozen_for_explicit_review() -> None:
    assert set(RESULT_NEUTRAL_TEMPLATE_SHA256) == set(TEMPLATE_FILES)
    for path in TEMPLATE_FILES:
        assert (
            hashlib.sha256(path.read_bytes()).hexdigest() == (RESULT_NEUTRAL_TEMPLATE_SHA256[path])
        )


def test_architecture_has_result_neutral_article_and_five_figures() -> None:
    document = _architecture()
    rules = document["content_rules"]
    assert rules == {
        "findings_present": False,
        "observed_values_present": False,
        "comparative_outcomes_present": False,
        "causal_outcomes_present": False,
        "safety_outcomes_present": False,
        "illustrative_data_rows_permitted": False,
        "bracketed_fields_must_be_removed_before_submission": True,
        "named_authors_must_check_all_completed_content": True,
    }

    figures = document["main_figures"]
    assert isinstance(figures, list)
    assert [figure["number"] for figure in figures] == [1, 2, 3, 4, 5]
    for figure in figures:
        assert isinstance(figure["title"], str) and figure["title"].strip()
        assert isinstance(figure["panels"], list)
        assert len(figure["panels"]) == 5
        assert all(isinstance(panel, str) and panel.strip() for panel in figure["panels"])


def test_each_main_figure_defines_questions_inputs_units_errors_and_source_data() -> None:
    text = _strict_text(DISPLAY)
    for number in range(1, 6):
        figure_start = rf"^## Main Figure {number}\b"
        figure_body = r"(?P<body>.*?)(?=^## Main Figure |^## Extended Data routing)"
        match = re.search(
            figure_start + figure_body,
            text,
            flags=re.MULTILINE | re.DOTALL,
        )
        assert match is not None, f"Main Figure {number} block missing"
        body = match.group("body")
        header_line = next(line for line in body.splitlines() if line.startswith("| Panel |"))
        headings = {cell.strip() for cell in header_line.strip("|").split("|")}
        assert FIGURE_TABLE_FIELDS <= headings
        panel_labels = [
            panel.group(1)
            for line in body.splitlines()
            if (panel := re.fullmatch(r"\| ([a-e]) \|.*", line)) is not None
        ]
        assert panel_labels == ["a", "b", "c", "d", "e"]

    panel_fields = _main_figure_minimum_source_data_fields(text)
    assert list(panel_fields) == [
        (figure_number, panel_label)
        for figure_number in range(1, 6)
        for panel_label in ("a", "b", "c", "d", "e")
    ]
    assert len(panel_fields) == EXPECTED_MAIN_FIGURE_PANEL_COUNT
    assert all(panel_fields.values())

    unique_fields = tuple(
        dict.fromkeys(field for fields in panel_fields.values() for field in fields)
    )
    assert len(unique_fields) == EXPECTED_MINIMUM_SOURCE_DATA_FIELD_COUNT
    canonical_panel_field_map = json.dumps(
        [
            {
                "figure_number": figure_number,
                "panel_label": panel_label,
                "fields": list(fields),
            }
            for (figure_number, panel_label), fields in panel_fields.items()
        ],
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    assert hashlib.sha256(canonical_panel_field_map).hexdigest() == (
        EXPECTED_PANEL_FIELD_MAP_SHA256
    )


def test_extended_data_and_supplementary_routing_match_policy_limits() -> None:
    document = _architecture()
    policy = load_format_config(DEFAULT_CONFIG)
    routing = document["extended_data_routing"]
    official_limit = policy["extended_data"]["maximum_total_display_items"]
    assert 0 < routing["maximum_items"] <= official_limit
    assert len(routing["planned_roles"]) <= routing["maximum_items"]

    display_text = _strict_text(DISPLAY)
    extended_rows = re.findall(r"^\| Extended Data Figure \d+ \|", display_text, re.MULTILINE)
    assert len(extended_rows) <= routing["maximum_items"]
    assert len(extended_rows) == len(routing["planned_roles"])

    supplementary = document["supplementary_information_routing"]
    assert set(supplementary["included_categories"]) == set(
        policy["supplementary_information"]["flat_pdf_categories"]
    )
    assert supplementary["ordinary_additional_figures_destination"] == "Extended Data"


def test_source_data_and_author_csv_files_are_header_only() -> None:
    source_header = _header_only_csv(SOURCE_DATA)
    author_header = set(_header_only_csv(AUTHOR_METADATA))
    panel_fields = _main_figure_minimum_source_data_fields(_strict_text(DISPLAY))
    ordered_panel_fields = tuple(
        dict.fromkeys(field for fields in panel_fields.values() for field in fields)
    )
    expected_source_header = list(dict.fromkeys((*SOURCE_DATA_BASE_HEADERS, *ordered_panel_fields)))

    assert source_header == expected_source_header
    assert set(ordered_panel_fields) <= set(source_header)
    assert len(ordered_panel_fields) == EXPECTED_MINIMUM_SOURCE_DATA_FIELD_COUNT
    assert set(SOURCE_DATA_CLOCK_HEADERS) <= set(panel_fields[(1, "b")])
    assert len({source_header.index(field) for field in SOURCE_DATA_CLOCK_HEADERS}) == 4
    assert "time_utc" in source_header
    assert "time_utc" not in SOURCE_DATA_CLOCK_HEADERS
    assert AUTHOR_REQUIRED_HEADERS == author_header


def test_configured_internal_language_is_absent_from_all_templates() -> None:
    policy = load_format_config(DEFAULT_CONFIG)
    configured_rules = compile_rules(policy)
    errors: list[ValidationIssue] = []
    for path in TEMPLATE_FILES:
        scan_language(_strict_text(path), path, configured_rules, errors)
    assert errors == []


def test_unsupported_result_significance_and_readiness_claims_are_absent() -> None:
    findings: list[tuple[str, str, str]] = []
    for path in TEMPLATE_FILES:
        text = _strict_text(path)
        for claim_type, pattern in UNSUPPORTED_CLAIM_PATTERNS.items():
            findings.extend(
                (path.name, claim_type, match.group(0)) for match in pattern.finditer(text)
            )
    assert findings == []


@pytest.mark.parametrize(
    ("claim_type", "unsupported_sentence"),
    (
        ("quantified_outcome", "The proposed method reduced mean delay by 12 seconds."),
        (
            "comparative_outcome",
            "The candidate model yielded better outcomes across the study cities.",
        ),
        ("quantified_outcome", "The proposed method cut mean delay by 12 seconds."),
        ("comparative_outcome", "The proposed model outperformed every comparator."),
        ("comparative_outcome", "The proposed strategy was superior to baseline."),
        (
            "passive_quantified_comparison",
            "Mean delay was 12 seconds lower under the proposed strategy.",
        ),
    ),
)
def test_unsupported_claim_patterns_reject_unbracketed_result_sentences(
    claim_type: str,
    unsupported_sentence: str,
) -> None:
    assert UNSUPPORTED_CLAIM_PATTERNS[claim_type].search(unsupported_sentence) is not None


def test_panel_source_data_parser_rejects_duplicate_fields_within_one_panel() -> None:
    text = _strict_text(DISPLAY)
    duplicated = text.replace(
        "`road_element_id`, `movement_id`, `event_category`",
        "`road_element_id`, `movement_id`, `movement_id`, `event_category`",
        1,
    )
    assert duplicated != text
    with pytest.raises(AssertionError, match="repeats a Minimum Source Data field"):
        _main_figure_minimum_source_data_fields(duplicated)


def test_article_contains_methods_availability_ai_and_author_placeholders() -> None:
    article = _strict_text(ARTICLE)
    headings = set(re.findall(r"^#{2,3} .+$", article, re.MULTILINE))
    assert ARTICLE_HEADINGS <= headings
    assert METHOD_HEADINGS <= headings
    assert all(marker in article for marker in ARTICLE_PLACEHOLDERS)

    document = _architecture()
    assert str(document["article"]["title"]).startswith("[TITLE")
    assert str(document["article"]["authors"]).startswith("[")
    statements = document["statements"]
    for key in (
        "data_availability",
        "code_availability",
        "ai_use",
        "author_contributions",
        "competing_interests",
        "acknowledgements_and_funding",
    ):
        assert isinstance(statements[key], str)
        assert statements[key].startswith("[") and statements[key].endswith("]")

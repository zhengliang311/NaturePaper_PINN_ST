from __future__ import annotations

import json
import shutil
import subprocess
import sys
import uuid
import zipfile
from pathlib import Path

import pytest

import scripts.validate_nature_submission as validator
from scripts.validate_nature_submission import (
    DEFAULT_CONFIG,
    load_format_config,
    preflight_submission_roots,
)

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "validate_nature_submission.py"


@pytest.fixture(name="submission_root")
def workspace_submission_root() -> Path:
    base = ROOT / "test-tmp-nature-submission"
    base.mkdir(exist_ok=True)
    path = base / uuid.uuid4().hex
    path.mkdir()
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)


def codes(result: dict[str, object]) -> set[str]:
    return {str(item["code"]) for item in result["errors"]}  # type: ignore[index]


def matching_rules(result: dict[str, object]) -> set[str]:
    return {
        str(item["rule_id"])
        for item in result["errors"]  # type: ignore[index]
        if item["code"] == "INTERNAL_PROJECT_LANGUAGE"  # type: ignore[index]
    }


def good_main_text(reference: str = "[1]") -> str:
    summary = " ".join(["traffic"] * 199) + f" {reference}"
    return (
        "Title: Resilient traffic signal control under extreme events\n\n"
        "Summary:\n"
        f"{summary}\n\n"
        "Main text:\n"
        "Urban road transportation networks are studied using a "
        "physics-informed neural network.\n"
    )


def test_official_policy_snapshot_is_complete() -> None:
    policy = load_format_config(DEFAULT_CONFIG)
    assert policy["document_class"] == "INTERNAL_NON_SUBMITTABLE"
    assert policy["checked_on"] == "2026-08-28"
    assert policy["target"]["mother_journal"] == "Nature"
    assert policy["target"]["mother_content_type"] == "Article"
    assert policy["target"]["child_journal_policy"][
        "target_specific_override_recheck_required"
    ] is True
    assert policy["article"]["title"]["maximum_characters_including_spaces"] == 75
    assert "active_verbs" in policy["article"]["title"]["avoid"]
    assert policy["article"]["typical_layouts"] == [
        {"print_pages": 6, "main_words": 2500, "display_items": 4},
        {
            "print_pages": 8,
            "main_words": 4300,
            "display_items_min": 5,
            "display_items_max": 6,
        },
    ]
    assert policy["main_figures"]["widths_mm"] == [89, 183]
    assert policy["extended_data"]["maximum_total_display_items"] == 10
    assert policy["supplementary_information"]["ordinary_figures_permitted"] is False
    assert len(policy["official_sources"]) == 7
    assert policy["article"]["referenced_summary"]["target_words"] == 200
    assert policy["article"]["main_references"]["guideline_maximum"] == 50
    assert policy["article"]["methods"]["typical_maximum_words"] == 3000
    assert policy["article"]["final_text_sequence"][-4:] == [
        "author_contributions",
        "competing_interests",
        "additional_information",
        "extended_data_figure_and_table_legends",
    ]
    assert policy["availability_and_ai"]["data_availability"]["required"] is True
    assert policy["availability_and_ai"]["ai_use"]["llm_authorship_permitted"] is False
    assert policy["initial_submission"]["maximum_primary_file_megabytes"] == 30
    assert policy["initial_submission"]["line_numbers"]["pdf_must_include"] is True
    assert policy["main_figures"]["text"]["preferred_typefaces"] == [
        "Arial",
        "Helvetica",
    ]
    assert policy["main_figures"]["text"]["minimum_points"] == 5
    assert policy["main_figures"]["text"]["maximum_points"] == 7
    assert policy["legends"]["hard_maximum_words_exclusive"] == 300
    assert policy["extended_data"]["maximum_width_mm"] == 180
    assert policy["extended_data"]["maximum_height_mm"] == 170
    assert policy["extended_data"]["maximum_dpi"] == 300
    assert policy["extended_data"]["maximum_file_megabytes"] == 10
    assert policy["supplementary_information"]["flat_pdf_categories"] == [
        "Supplementary Methods",
        "Supplementary Tables",
        "Supplementary Discussion",
        "Supplementary Equations",
        "Supplementary Notes",
    ]
    separation = policy["language_separation"]
    assert separation["scanned_plain_text_extensions"] == [".txt", ".csv", ".tsv"]
    assert separation["portable_fail_closed_structured_text_extensions"] == [
        ".tex",
        ".html",
        ".htm",
        ".md",
        ".rst",
        ".json",
        ".yaml",
        ".yml",
        ".xml",
    ]
    expected_main_names = {
        "main.txt",
        "main_manuscript.txt",
        "manuscript.txt",
        "article.txt",
        "main.docx",
        "main_manuscript.docx",
        "manuscript.docx",
        "article.docx",
    }
    assert set(separation["main_file_policy"]["exact_names"]) == expected_main_names
    assert separation["main_file_policy"]["allowed_extensions"] == [".txt", ".docx"]
    assert validator.MAIN_FILENAMES == frozenset(expected_main_names)
    assert separation["tool_role"] == "portable_preflight_only_not_final_package_validation"


def test_no_implicit_root_is_ever_scanned() -> None:
    result = preflight_submission_roots([])
    assert result["preflight_passed"] is False
    assert codes(result) == {"EXPLICIT_SUBMISSION_ROOT_REQUIRED"}
    assert result["summary"]["scanned_text_container_count"] == 0


def test_result_reports_preflight_only_and_never_final_validation(
    submission_root: Path,
) -> None:
    write_good_paper(submission_root)
    result = preflight_submission_roots([submission_root])
    assert result["preflight_passed"] is True
    assert result["final_package_validated"] is False
    assert "valid" not in result
    assert "does not validate or certify a final package" in result["preflight_scope_note"]


def test_repository_and_audit_roots_are_refused_without_scanning() -> None:
    for root in (ROOT, ROOT / "docs" / "audits"):
        result = preflight_submission_roots([root])
        assert result["preflight_passed"] is False
        assert result["summary"]["scanned_text_container_count"] == 0
        assert not matching_rules(result)
    assert "REPOSITORY_ROOT_FORBIDDEN" in codes(preflight_submission_roots([ROOT]))
    assert "INTERNAL_REPOSITORY_AREA_FORBIDDEN" in codes(
        preflight_submission_roots([ROOT / "docs" / "audits"])
    )


def test_professional_traffic_language_and_explicit_exceptions_pass(
    submission_root: Path,
) -> None:
    (submission_root / "methods.txt").write_text(
        "Urban road traffic network dynamics, traffic signal control, urban traffic-system "
        "simulation, resilience under extreme events, and a physics-informed neural network "
        "were studied. Ethics approval was obtained. A scientifically necessary critical "
        "threshold separates recovery from traffic gridlock.\n",
        encoding="utf-8",
    )
    (submission_root / "main.txt").write_text(good_main_text(), encoding="utf-8")
    result = preflight_submission_roots([submission_root])
    assert result["preflight_passed"] is True
    assert result["errors"] == []
    assert "keyword allowlist" in result["professional_language_note"]


@pytest.mark.parametrize(
    ("text", "rule_id"),
    [
        ("version 2 was used", "VERSION_LANGUAGE"),
        ("the qualification stage ended", "QUALIFICATION_STAGE"),
        ("the artifact lock engaged", "LOCK_LANGUAGE"),
        ("an artifact fingerprint was stored", "FINGERPRINT_LANGUAGE"),
        ("the release gate opened", "GATE_LANGUAGE"),
        ("the execution pipeline ran", "PIPELINE_LANGUAGE"),
        ("an approval record was added", "APPROVAL_LANGUAGE"),
        ("a certificate was issued", "CERTIFICATE_LANGUAGE"),
        ("the audit was complete", "AUDIT_LANGUAGE"),
        ("the ledger was updated", "LEDGER_LANGUAGE"),
        ("the manifest was written", "MANIFEST_LANGUAGE"),
        ("status was NOT_RUN", "INTERNAL_STATUS_TOKEN"),
        ("priority P0 remained", "INTERNAL_PRIORITY_TOKEN"),
        ("DB-SV12 completed", "INTERNAL_SERVER_VALIDATION_ID"),
        ("Gate G7 completed", "INTERNAL_GATE_ID"),
        ("the internal schema was parsed", "SCHEMA_JARGON"),
        ("see configs/model.yaml", "INTERNAL_PATH"),
        ("the SHA-256 digest was recorded", "HASH_JARGON"),
        ("a" * 64, "HEX_DIGEST"),
        ("execution status was recorded", "INTERNAL_STATUS_LANGUAGE"),
    ],
)
def test_internal_project_language_is_rejected(
    submission_root: Path, text: str, rule_id: str
) -> None:
    (submission_root / "methods.txt").write_text(text + "\n", encoding="utf-8")
    result = preflight_submission_roots([submission_root])
    assert result["preflight_passed"] is False
    assert rule_id in matching_rules(result)


def test_title_summary_and_legend_limits_are_checked(submission_root: Path) -> None:
    main = submission_root / "main_manuscript.txt"
    main.write_text(good_main_text(), encoding="utf-8")
    assert preflight_submission_roots([submission_root])["preflight_passed"] is True

    long_title = "Title: " + ("A" * 76) + good_main_text().split("\n", 1)[1]
    main.write_text(long_title, encoding="utf-8")
    assert "TITLE_TOO_LONG" in codes(preflight_submission_roots([submission_root]))

    main.write_text(
        "Title: Traffic resilience\n\nSummary:\nToo short [1]\n",
        encoding="utf-8",
    )
    assert "SUMMARY_WORD_COUNT_OUTSIDE_TARGET" in codes(
        preflight_submission_roots([submission_root])
    )

    main.write_text(good_main_text(), encoding="utf-8")
    (submission_root / "legends.txt").write_text(
        "Figure 1 Legend:\n" + " ".join(["traffic"] * 300) + "\n",
        encoding="utf-8",
    )
    assert "FIGURE_LEGEND_TOO_LONG" in codes(preflight_submission_roots([submission_root]))


@pytest.mark.parametrize("reference", ["[1–3]", "[1—3]"])
def test_summary_en_and_em_dash_citation_ranges_are_detected(
    submission_root: Path, reference: str
) -> None:
    (submission_root / "main.txt").write_text(
        good_main_text(reference), encoding="utf-8"
    )
    result = preflight_submission_roots([submission_root])
    assert result["preflight_passed"] is True
    assert all(
        item["code"] != "SUMMARY_REFERENCE_NOT_DETECTED"
        for item in result["warnings"]
    )


def test_si_categories_pass_but_ordinary_si_figures_fail(submission_root: Path) -> None:
    si = submission_root / "supplementary_information.txt"
    si.write_text(
        "Supplementary Information:\n\nSupplementary Methods:\n\n"
        "Traffic simulations are described.\n\nSupplementary Tables:\n",
        encoding="utf-8",
    )
    (submission_root / "main.txt").write_text(good_main_text(), encoding="utf-8")
    assert preflight_submission_roots([submission_root])["preflight_passed"] is True
    si.write_text(
        si.read_text(encoding="utf-8") + "\nSupplementary Figure 1 shows traffic.\n",
        encoding="utf-8",
    )
    assert "SI_ORDINARY_FIGURE_FORBIDDEN" in codes(
        preflight_submission_roots([submission_root])
    )


def test_extended_data_count_format_and_naming_are_checked(submission_root: Path) -> None:
    folder = submission_root / "extended_data"
    folder.mkdir()
    for number in range(1, 12):
        (folder / f"Li_EDfig{number}.jpg").write_bytes(b"image")
    result = preflight_submission_roots([submission_root])
    assert "EXTENDED_DATA_ITEM_COUNT_EXCEEDED" in codes(result)
    (folder / "bad_name.png").write_bytes(b"image")
    result = preflight_submission_roots([submission_root])
    assert "EXTENDED_DATA_FILENAME_INVALID" in codes(result)


def test_pdf_sidecar_never_substitutes_for_bound_extraction(submission_root: Path) -> None:
    pdf = submission_root / "main_article.pdf"
    pdf.write_bytes(b"%PDF-1.4\n")
    (submission_root / "main_article.pdf.txt").write_text(
        good_main_text(), encoding="utf-8"
    )
    result = preflight_submission_roots([submission_root])
    assert result["preflight_passed"] is False
    assert "FAIL_CLOSED_UNSCANNABLE_FORMAT" in codes(result)
    assert not any(item["code"] == "PDF_SCANNED_VIA_TEXT_SIDECAR" for item in result["warnings"])


@pytest.mark.parametrize(
    "extension",
    [".tex", ".html", ".htm", ".md", ".rst", ".json", ".yaml", ".yml", ".xml"],
)
def test_structured_text_fails_closed_without_raw_body_language_claims(
    submission_root: Path, extension: str
) -> None:
    write_good_paper(submission_root)
    (submission_root / f"notes{extension}").write_text(
        "the execution pipeline ran\n", encoding="utf-8"
    )
    result = preflight_submission_roots([submission_root])
    assert "FAIL_CLOSED_UNSUPPORTED_STRUCTURED_TEXT" in codes(result)
    assert "PIPELINE_LANGUAGE" not in matching_rules(result)


def test_html_base64_content_is_not_treated_as_semantically_scanned(
    submission_root: Path,
) -> None:
    write_good_paper(submission_root)
    (submission_root / "embedded.html").write_text(
        '<img src="data:text/plain;base64,dGhlIGV4ZWN1dGlvbiBwaXBlbGluZSByYW4=">\n',
        encoding="utf-8",
    )
    result = preflight_submission_roots([submission_root])
    assert "FAIL_CLOSED_UNSUPPORTED_STRUCTURED_TEXT" in codes(result)
    assert "PIPELINE_LANGUAGE" not in matching_rules(result)


def test_docx_text_is_scanned_by_portable_preflight(submission_root: Path) -> None:
    docx = submission_root / "methods.docx"
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="urn:test"><w:body><w:p><w:r><w:t>'
        "the execution pipeline ran"
        "</w:t></w:r></w:p></w:body></w:document>"
    )
    with zipfile.ZipFile(docx, "w") as archive:
        archive.writestr("word/document.xml", xml)
    result = preflight_submission_roots([submission_root])
    assert "PIPELINE_LANGUAGE" in matching_rules(result)


def test_policy_weakening_is_rejected(submission_root: Path) -> None:
    policy = load_format_config(DEFAULT_CONFIG)
    policy["article"]["title"]["maximum_characters_including_spaces"] = 76
    custom = submission_root / "policy.json"
    custom.write_text(json.dumps(policy), encoding="utf-8")
    content = submission_root / "methods.txt"
    content.write_text("Urban traffic simulation.\n", encoding="utf-8")
    result = preflight_submission_roots([submission_root], config_path=custom)
    assert "NONAUTHORITATIVE_POLICY_FORBIDDEN" in codes(result)


def test_cli_returns_nonzero_for_rejected_language(submission_root: Path) -> None:
    (submission_root / "methods.txt").write_text(
        "the approval pipeline passed\n", encoding="utf-8"
    )
    completed = subprocess.run(
        [sys.executable, str(SCRIPT), "--submission-root", str(submission_root)],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["preflight_passed"] is False


def write_good_paper(root: Path) -> None:
    (root / "main.txt").write_text(good_main_text(), encoding="utf-8")


def write_office_package(
    path: Path,
    members: dict[str, str | bytes],
    compression: int = zipfile.ZIP_DEFLATED,
) -> None:
    with zipfile.ZipFile(path, "w", compression=compression) as archive:
        for name, value in members.items():
            archive.writestr(name, value)


def test_standard_python_docx_control_uris_are_not_scanned_as_visible_paths(
    submission_root: Path,
) -> None:
    from docx import Document

    write_good_paper(submission_root)
    document = Document()
    document.add_paragraph("Urban traffic simulation was evaluated.")
    document.core_properties.title = "Traffic resilience"
    document.save(submission_root / "methods.docx")

    result = preflight_submission_roots([submission_root])
    assert result["preflight_passed"] is True
    assert "INTERNAL_PATH" not in matching_rules(result)


def test_exact_policy_bytes_and_path_cannot_be_replaced(
    submission_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    copied = submission_root / "copied-policy.yaml"
    copied.write_bytes(DEFAULT_CONFIG.read_bytes())
    result = preflight_submission_roots([submission_root], config_path=copied)
    assert codes(result) == {"NONAUTHORITATIVE_POLICY_FORBIDDEN"}

    monkeypatch.setattr(validator, "POLICY_SHA256", "0" * 64)
    result = preflight_submission_roots([submission_root])
    assert codes(result) == {"POLICY_BYTES_MISMATCH"}


def test_cli_has_no_custom_policy_switch() -> None:
    completed = subprocess.run(
        [sys.executable, str(SCRIPT), "--help"],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0
    assert "--config" not in completed.stdout


def test_unicode_nfkc_default_ignorable_and_soft_hyphen_cannot_bypass(
    submission_root: Path,
) -> None:
    write_good_paper(submission_root)
    (submission_root / "methods.txt").write_text(
        "pipe\u200bline\npipe\u00adline\nＰＡＳＳ\nｖ２．１\n",
        encoding="utf-8",
    )
    result = preflight_submission_roots([submission_root])
    rules = matching_rules(result)
    assert "PIPELINE_LANGUAGE" in rules
    assert "INTERNAL_STATUS_TOKEN" in rules
    assert "VERSION_LANGUAGE" in rules


def test_ethics_exception_is_span_exact_not_line_wide(submission_root: Path) -> None:
    write_good_paper(submission_root)
    (submission_root / "methods.txt").write_text(
        "Ethics approval was obtained; an approval record was then added.\n",
        encoding="utf-8",
    )
    result = preflight_submission_roots([submission_root])
    approval_findings = [
        item
        for item in result["errors"]
        if item["rule_id"] == "APPROVAL_LANGUAGE"
    ]
    assert len(approval_findings) == 1
    assert "approval" in approval_findings[0]["message"]


def test_scientific_and_natural_contexts_remain_allowed(
    submission_root: Path,
) -> None:
    write_good_paper(submission_root)
    (submission_root / "methods.txt").write_text(
        "Perimeter gating was compared with phase-locked oscillation in signal group G1. "
        "Traffic phase P1 was evaluated in scenario SV1. The Source Data schema describes "
        "the traffic measurements. Municipal authority approval and ethics approvals were "
        "obtained for the field observations.\n",
        encoding="utf-8",
    )
    result = preflight_submission_roots([submission_root])
    assert result["preflight_passed"] is True
    assert result["errors"] == []


@pytest.mark.parametrize(
    ("text", "rule_id"),
    [
        ("priority P1", "INTERNAL_PRIORITY_TOKEN"),
        ("server-validation SV1", "INTERNAL_SERVER_VALIDATION_ID"),
        ("DB-SV1", "INTERNAL_SERVER_VALIDATION_ID"),
        ("internal schema", "SCHEMA_JARGON"),
        ("approval workflow", "APPROVAL_LANGUAGE"),
    ],
)
def test_contextual_internal_tokens_remain_rejected(
    submission_root: Path, text: str, rule_id: str
) -> None:
    write_good_paper(submission_root)
    (submission_root / "methods.txt").write_text(text + "\n", encoding="utf-8")
    assert rule_id in matching_rules(preflight_submission_roots([submission_root]))


def test_resilience_fingerprint_remains_rejected(submission_root: Path) -> None:
    write_good_paper(submission_root)
    (submission_root / "methods.txt").write_text(
        "The resilience fingerprint was compared across extreme events.\n",
        encoding="utf-8",
    )
    assert "FINGERPRINT_LANGUAGE" in matching_rules(
        preflight_submission_roots([submission_root])
    )


@pytest.mark.parametrize(
    ("text", "rule_id"),
    [
        ("使用版本号2.1", "VERSION_LANGUAGE"),
        ("采用独立锁", "LOCK_LANGUAGE"),
        ("see /home/research/project/configs/model.yaml", "INTERNAL_PATH"),
    ],
)
def test_chinese_and_posix_internal_forms_are_rejected(
    submission_root: Path, text: str, rule_id: str
) -> None:
    write_good_paper(submission_root)
    (submission_root / "methods.txt").write_text(text + "\n", encoding="utf-8")
    assert rule_id in matching_rules(preflight_submission_roots([submission_root]))


@pytest.mark.parametrize(
    "path_text",
    [
        "see /home/u/file",
        "see /etc/passwd",
        r"see \\server\share\x",
        "see //server/share/x",
        "see $HOME/x",
        "see ${HOME}/x",
        r"see %USERPROFILE%\x",
        "see ~/x",
    ],
)
def test_absolute_unc_and_environment_paths_are_rejected(
    submission_root: Path, path_text: str
) -> None:
    write_good_paper(submission_root)
    (submission_root / "methods.txt").write_text(path_text + "\n", encoding="utf-8")
    assert "INTERNAL_PATH" in matching_rules(
        preflight_submission_roots([submission_root])
    )


def test_http_https_and_doi_tokens_are_not_path_false_positives(
    submission_root: Path,
) -> None:
    write_good_paper(submission_root)
    (submission_root / "methods.txt").write_text(
        "Documentation is at https://example.com/docs/a. The resolver is "
        "https://doi.org/10.1000/foo; citations may use doi:10.1000/foo or "
        "the identifier 10.1000/foo.\n",
        encoding="utf-8",
    )
    result = preflight_submission_roots([submission_root])
    assert result["preflight_passed"] is True
    assert "INTERNAL_PATH" not in matching_rules(result)


def test_si_slash_directory_is_classified(submission_root: Path) -> None:
    write_good_paper(submission_root)
    si = submission_root / "SI"
    si.mkdir()
    (si / "notes.txt").write_text(
        "Supplementary Notes:\n\nSupplementary Figure 1 shows traffic.\n",
        encoding="utf-8",
    )
    result = preflight_submission_roots([submission_root])
    assert "SI_ORDINARY_FIGURE_FORBIDDEN" in codes(result)


def test_main_requires_exact_standard_name_and_allowed_type(submission_root: Path) -> None:
    draft = submission_root / "draft.txt"
    draft.write_text(good_main_text(), encoding="utf-8")
    result = preflight_submission_roots([submission_root])
    assert "MAIN_MANUSCRIPT_NOT_FOUND" in codes(result)
    paper = submission_root / "paper.txt"
    draft.rename(paper)
    assert "MAIN_MANUSCRIPT_NOT_FOUND" in codes(
        preflight_submission_roots([submission_root])
    )
    paper.rename(submission_root / "main.txt")
    assert preflight_submission_roots([submission_root])["preflight_passed"] is True


def test_source_data_json_cannot_spoof_the_main_manuscript(
    submission_root: Path,
) -> None:
    (submission_root / "source_data.json").write_text(
        json.dumps({"main": good_main_text()}), encoding="utf-8"
    )
    result = preflight_submission_roots([submission_root])
    assert "MAIN_MANUSCRIPT_NOT_FOUND" in codes(result)
    assert "FAIL_CLOSED_UNSUPPORTED_STRUCTURED_TEXT" in codes(result)


def test_filenames_are_scanned_for_internal_project_language(
    submission_root: Path,
) -> None:
    write_good_paper(submission_root)
    (submission_root / "version_2.txt").write_text(
        "Urban traffic simulation.\n", encoding="utf-8"
    )
    result = preflight_submission_roots([submission_root])
    assert "VERSION_LANGUAGE" in matching_rules(result)


def test_each_relative_directory_component_is_normalized_and_scanned(
    submission_root: Path,
) -> None:
    write_good_paper(submission_root)
    internal_directory = submission_root / "version_2"
    internal_directory.mkdir()
    (internal_directory / "methods.txt").write_text(
        "Urban traffic simulation.\n", encoding="utf-8"
    )
    result = preflight_submission_roots([submission_root])
    assert "VERSION_LANGUAGE" in matching_rules(result)


def test_extended_data_duplicate_number_and_exact_directory_matching(
    submission_root: Path,
) -> None:
    write_good_paper(submission_root)
    extended = submission_root / "extended_data"
    extended.mkdir()
    (extended / "Li_EDfig1.jpg").write_bytes(b"one")
    (extended / "Wang_EDfig1.tif").write_bytes(b"two")
    backup = submission_root / "not_extended_data_backup"
    backup.mkdir()
    (backup / "bad_name.jpg").write_bytes(b"image")
    result = preflight_submission_roots([submission_root])
    assert "EXTENDED_DATA_DUPLICATE_NUMBER" in codes(result)
    backup_errors = [
        item
        for item in result["errors"]
        if item["source"].endswith("not_extended_data_backup/bad_name.jpg")
    ]
    assert all(item["code"] != "EXTENDED_DATA_FILENAME_INVALID" for item in backup_errors)


@pytest.mark.parametrize(
    "name",
    ["figure.svg", "figure.eps", "figure.ps", "notes.rtf", "main.pdf", "art.ai"],
)
def test_unimplemented_formats_fail_closed(submission_root: Path, name: str) -> None:
    write_good_paper(submission_root)
    (submission_root / name).write_bytes(b"opaque")
    result = preflight_submission_roots([submission_root])
    assert "FAIL_CLOSED_UNSCANNABLE_FORMAT" in codes(result)


def test_doc_and_siguide_doc_share_the_same_fail_closed_rule(submission_root: Path) -> None:
    write_good_paper(submission_root)
    (submission_root / "legacy.doc").write_bytes(b"legacy")
    (submission_root / "SIGuide.doc").write_bytes(b"legacy")
    result = preflight_submission_roots([submission_root])
    failures = [
        item for item in result["errors"] if item["code"] == "FAIL_CLOSED_UNSCANNABLE_FORMAT"
    ]
    assert {Path(item["source"]).name for item in failures} >= {"legacy.doc", "SIGuide.doc"}


def test_unknown_and_raster_extensions_are_not_silently_ignored(submission_root: Path) -> None:
    write_good_paper(submission_root)
    (submission_root / "unknown.xyz").write_bytes(b"unknown")
    (submission_root / "figure.jpg").write_bytes(b"raster")
    result = preflight_submission_roots([submission_root])
    assert "UNKNOWN_SUBMISSION_EXTENSION" in codes(result)
    assert "FAIL_CLOSED_UNSCANNABLE_VISUAL" in codes(result)


def test_office_all_xml_runs_attributes_and_unicode_are_aggregated(
    submission_root: Path,
) -> None:
    write_good_paper(submission_root)
    docx = submission_root / "methods.docx"
    members = {
        "word/document.xml": (
            '<?xml version="1.0"?><w:document xmlns:w="urn:test"><w:p>'
            "<w:r><w:t>pipe</w:t></w:r><w:r><w:t>\u200bline</w:t></w:r>"
            "</w:p></w:document>"
        ),
        "word/comments.xml": (
            '<?xml version="1.0"?><w:comments xmlns:w="urn:test">'
            "<w:comment><w:t>artifact</w:t><w:t> lock</w:t></w:comment>"
            "</w:comments>"
        ),
        "word/drawing.xml": (
            '<?xml version="1.0"?><drawing description="approval record"/>'
        ),
    }
    write_office_package(docx, members)
    rules = matching_rules(preflight_submission_roots([submission_root]))
    assert "PIPELINE_LANGUAGE" in rules
    assert "LOCK_LANGUAGE" in rules
    assert "APPROVAL_LANGUAGE" in rules


@pytest.mark.parametrize(
    ("member", "visible_xml"),
    [
        (
            "word/comments.xml",
            '<w:comments xmlns:w="urn:test"><w:comment>'
            "<w:t>see /home/research/private.txt</w:t>"
            "</w:comment></w:comments>",
        ),
        (
            "word/drawing.xml",
            '<drawing descr="see /home/research/private.txt"/>',
        ),
    ],
)
def test_visible_office_comment_and_alt_text_paths_are_rejected(
    submission_root: Path, member: str, visible_xml: str
) -> None:
    write_good_paper(submission_root)
    write_office_package(
        submission_root / "methods.docx",
        {
            "word/document.xml": "<document><text>urban traffic simulation</text></document>",
            member: visible_xml,
        },
    )
    result = preflight_submission_roots([submission_root])
    assert "INTERNAL_PATH" in matching_rules(result)


def test_exact_standard_office_thumbnail_is_ignored_only_with_warning(
    submission_root: Path,
) -> None:
    write_good_paper(submission_root)
    write_office_package(
        submission_root / "methods.docx",
        {
            "word/document.xml": "<document><text>urban traffic simulation</text></document>",
            "docProps/thumbnail.jpeg": b"opaque preview bytes",
        },
    )
    result = preflight_submission_roots([submission_root])
    assert result["preflight_passed"] is True
    warnings = [
        item
        for item in result["warnings"]
        if item["code"] == "OFFICE_STANDARD_METADATA_VISUAL_REVIEW_REQUIRED"
    ]
    assert len(warnings) == 1
    assert "docProps/thumbnail.jpeg" in warnings[0]["message"]


@pytest.mark.parametrize(
    ("members", "expected_fragment"),
    [
        (
            {
                "word/document.xml": "<document><text>traffic</text></document>",
                "word/media/image.png": b"opaque",
            },
            "opaque Office member",
        ),
        ({"word/document.xml": "<document>"}, "invalid Office XML"),
    ],
)
def test_office_incomplete_or_malformed_package_is_invalid_without_exception(
    submission_root: Path,
    members: dict[str, str | bytes],
    expected_fragment: str,
) -> None:
    write_good_paper(submission_root)
    docx = submission_root / "methods.docx"
    write_office_package(docx, members)
    result = preflight_submission_roots([submission_root])
    assert "SUBMISSION_OFFICE_INCOMPLETELY_SCANNED" in codes(result)
    assert any(expected_fragment in item["message"] for item in result["errors"])


def test_office_encryption_and_unsupported_compression_fail_without_exception(
    submission_root: Path,
) -> None:
    write_good_paper(submission_root)
    compressed = submission_root / "compressed.docx"
    write_office_package(
        compressed,
        {"word/document.xml": "<document><text>traffic</text></document>"},
        compression=zipfile.ZIP_BZIP2,
    )
    assert "SUBMISSION_OFFICE_INCOMPLETELY_SCANNED" in codes(
        preflight_submission_roots([submission_root])
    )

    encrypted = submission_root / "encrypted.docx"
    write_office_package(
        encrypted,
        {"word/document.xml": "<document><text>traffic</text></document>"},
    )
    raw = bytearray(encrypted.read_bytes())
    local = raw.find(b"PK\x03\x04")
    central = raw.find(b"PK\x01\x02")
    assert local >= 0 and central >= 0
    raw[local + 6 : local + 8] = (1).to_bytes(2, "little")
    raw[central + 8 : central + 10] = (1).to_bytes(2, "little")
    encrypted.write_bytes(raw)
    result = preflight_submission_roots([submission_root])
    assert "SUBMISSION_OFFICE_INCOMPLETELY_SCANNED" in codes(result)
    assert any("encrypted Office" in item["message"] for item in result["errors"])


def test_reparse_point_is_rejected_before_descent(
    submission_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_good_paper(submission_root)
    linked = submission_root / "linked"
    linked.mkdir()
    (linked / "methods.txt").write_text("traffic\n", encoding="utf-8")
    original = validator.is_reparse_point
    monkeypatch.setattr(
        validator,
        "is_reparse_point",
        lambda path: Path(path) == linked or original(Path(path)),
    )
    result = preflight_submission_roots([submission_root])
    assert "SUBMISSION_REPARSE_POINT_FORBIDDEN" in codes(result)


def test_cli_output_must_be_outside_roots_and_is_exclusive(submission_root: Path) -> None:
    write_good_paper(submission_root)
    inside = submission_root / "validator-report.json"
    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--submission-root",
            str(submission_root),
            "--output",
            str(inside),
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 1
    assert not inside.exists()
    assert "OUTPUT_INSIDE_SUBMISSION_ROOT" in codes(json.loads(completed.stdout))

    outside = submission_root.parent / f"{uuid.uuid4().hex}-validator-report.json"
    try:
        completed = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--submission-root",
                str(submission_root),
                "--output",
                str(outside),
            ],
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
        )
        assert completed.returncode == 0
        original = outside.read_bytes()
        completed = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--submission-root",
                str(submission_root),
                "--output",
                str(outside),
            ],
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
        )
        assert completed.returncode == 1
        assert outside.read_bytes() == original
        assert "OUTPUT_ALREADY_EXISTS" in codes(json.loads(completed.stdout))
    finally:
        outside.unlink(missing_ok=True)

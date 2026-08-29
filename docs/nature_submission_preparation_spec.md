# Nature submission preparation specification

Status: internal, non-submittable preparation guidance
Mother template: **Nature Article**
Official instructions checked: **2026-08-29**

This document separates scientific writing from project-control and reproduction
records. It does not assert that the study is complete, that any result has been
obtained, or that the work is ready for submission. It must not be included in a
manuscript, Methods, Extended Data, Supplementary Information or Source Data.

## Journal routing

Nature Article is the mother template. If a Nature Portfolio focus journal is
selected, its current official author instructions must be checked again and a
target-specific override prepared before submission. A child-journal rule
prevails wherever it differs from the mother template.

## Result-neutral working architecture

The current working package is an empty scientific-content architecture, not a
manuscript and not evidence of submission readiness:

- `docs/submission_templates/nature_article_result_neutral_scaffold.md` defines
  title, referenced-summary, main-text, Methods and declaration slots.
- `docs/submission_templates/nature_display_item_architecture.md` defines the
  scientific question, required input, sampling unit, uncertainty reporting and
  minimum Source Data fields for every panel of five prospective main figures,
  together with Extended Data and Supplementary Information routing.
- `configs/governance/submission_templates/nature_article_architecture.yaml`
  provides the same high-level structure in a machine-readable internal record.
- The two CSV companions in that internal directory contain headers only. They
  must never be populated with illustrative or invented results.

Every bracketed field and all instructional prose must be replaced or removed
before a future submission file is created. No numerical result, comparison,
causal conclusion, safety conclusion or generality claim may be added until its
corresponding analysis and independent evidence exist.

## Scientific narrative boundary

Submission prose should use the professional vocabulary of urban road traffic
networks, traffic signal control, resilience of urban traffic signal-control
systems, urban traffic-system simulation, traffic-control resilience under
extreme events and physics-informed neural networks (PINNs). Here, “network”
means a road transportation network only.

Version labels, qualification stages, software locks, fingerprints, release
checks, execution pipelines, approval records, certificates, audits, ledgers,
manifests, internal statuses, configuration paths and cryptographic digests
belong only to non-submittable reproduction records. Ethics approval and
scientifically necessary critical thresholds remain valid scientific language.
Context is decisive: traffic phase P1, scenario SV1, Source Data schema,
municipal-authority approval and natural singular or plural ethics-approval
phrasing are scientific; `priority P1`, `DB-SV1`, `server-validation SV1`,
`internal schema`, `approval record/status/workflow` and every use of
`fingerprint` remain internal. The portable preflight implements this separation
without enforcing a crude scientific keyword allowlist.

## Nature Article preparation rules

- Title: no more than 75 characters including spaces and no more than two print
  lines; avoid active verbs and unnecessary numbers, abbreviations, acronyms,
  punctuation and technical terms.
- Opening summary: fully referenced, broad-reader language and approximately
  200 words. The official guide describes its field context, rationale, main
  conclusion and broader implication functions.
- Typical layouts: about 2,500 words with four modest display items for a
  six-page Article, or about 4,300 words with five to six modest display items
  for an eight-page Article. These are editorial layout guides, not a licence to
  overstate incomplete evidence.
- Main references: normally no more than 50; Methods and SI references are
  outside that guideline.
- Methods: concise but sufficient for interpretation and replication, typically
  no more than 3,000 words, with no figures or tables. Include separate Data
  Availability and Code Availability statements as applicable.
- LLMs and AI systems are not authors. Material AI use must be disclosed in
  Methods or a suitable alternative section, while scholarly accountability,
  verification and conclusions remain human responsibilities.
- Final text order: title; authors; affiliations and present addresses;
  referenced summary; main text; main references; tables; main figure legends;
  Methods; Data Availability; Code Availability; Methods references;
  acknowledgements; funding; author contributions; competing interests;
  additional information; and Extended Data legends.

## Initial review file

Use a single Word or PDF review file where practical, no larger than 30 MB, with
figures and their legends together. A submitted PDF must show line numbers; the
submission system can add line numbers to Word. Before acceptance, a LaTeX
manuscript should be supplied as a PDF review file.

## Figures, legends and tables

Main figures should be prepared at 89 mm or 183 mm width and no more than
170 mm high. Use RGB, accessible colours, editable text and layers, Arial or
Helvetica at 5–7 pt, and avoid red–green-only contrast and rainbow scales.
Editable vector artwork is preferred (`.ai`, `.eps`, `.pdf`); the internal YAML
records the remaining accepted preparation formats and stage distinctions.
Photographic raster content is acceptable where scientifically appropriate,
while text, labels and line art must remain editable in production artwork.
Raster review images should be at least 300 dpi.

Each figure legend must contain fewer than 300 words, begin with a brief title,
describe every panel and symbol, avoid Methods details, and define error bars,
statistics and exact sample sizes where applicable. Nature's initial-submission
page currently recommends the stricter target of fewer than 250 words.

Main tables are separate, portrait, upright pages with a short one-line bold
title. Define symbols and abbreviations immediately below the table and keep
supporting description brief.

## Extended Data and Supplementary Information

Nature normally permits at most ten Extended Data display items. Each item must
fit within 180 mm by 170 mm, use RGB, be no more than 300 dpi and 10 MB, and use
JPEG, TIFF or EPS. File names follow
`CorrespondingAuthorSurname_EDfigN.ext` or
`CorrespondingAuthorSurname_EDtableN.ext`. Each item is cited in the main text;
legends appear at the end of the text file.

Supplementary Information contains no ordinary additional figures; such
figures are routed to Extended Data. Its five flat PDF categories are
Supplementary Methods, Tables, Discussion, Equations and Notes. Separate-file
categories are Supplementary Data, Videos, Audio, and Video/Audio Legends.
Supplementary tables are used only when unsuitable as Extended Data tables and
have separate numbering. Nature's final instructions request `SIGuide.doc`;
because legacy DOC is opaque to this portable checker, that final file remains
blocked until independent extraction and visual comparison are completed.

## Portable submission preflight

Run only against an explicitly designated future submission directory:

```powershell
python scripts/validate_nature_submission.py `
  --submission-root path\to\future_nature_submission
```

There is no default scan root. The fixed configuration is accepted only at its
authoritative repository path and only when its complete original bytes match
the reviewed snapshot; callers cannot supply weaker extensions or expressions.
The repository root and internal audit, governance, evidence, report, source
and test directories are refused. Main text is recognized only under one of
these exact names: `main.txt`, `main_manuscript.txt`, `manuscript.txt`,
`article.txt`, `main.docx`, `main_manuscript.docx`, `manuscript.docx` or
`article.docx`. Names such as `paper.txt`, `source_data.json` and arbitrary
draft names cannot identify the main manuscript. Every filename is itself
scanned for internal project language.

Only `.txt`, `.csv` and `.tsv` are treated as honestly interpretable plain
UTF-8. They are normalized with Unicode NFKC after removal of soft hyphens and
default-ignorable characters. Structured formats `.tex`, `.html`, `.htm`,
`.md`, `.rst`, `.json`, `.yaml`, `.yml` and `.xml` fail closed because this
portable tool does not implement a true rendered-semantic extractor; embedded
HTML or base64 content is therefore never represented as having been scanned.

DOCX, XLSX and PPTX packages are controlled containers and are accepted only
when every member is unencrypted, uses supported ZIP compression and is XML,
RELS or VML that can be parsed completely. Text and attributes from every XML
member are not indiscriminately treated as manuscript prose: relationship
targets, content-type part names and other package-control URIs are parsed for
container safety but excluded from language scanning. Only rendered body,
comment, shape and chart text, alt text, and user-visible metadata are scanned,
both separately and after run aggregation. This covers split runs, comments,
drawings, worksheets, slides and notes without misclassifying ordinary OOXML
targets such as `/word/document.xml`, `/docProps/core.xml` or `../`. The exact
standard metadata member `docProps/thumbnail.jpeg` may be ignored only with an
explicit warning and independent visual review. That exception never applies
to `word/media` or to any other opaque member.

The portable preflight fails closed for PDF, legacy DOC, SVG, EPS, PS, RTF,
unknown formats, opaque Office members and raster images. A text sidecar does
not prove identity with a PDF. Such material requires an independently bound
extraction plus visual review before the format check can be cleared. This is a
preflight limitation, not a statement that Nature prohibits an otherwise
listed publication format. Physical dimensions, line numbers, editability,
fonts, colour space and resolution also remain visual checks.

Absolute Unix paths, UNC paths, environment-variable paths and home-relative
paths are rejected, as are internal repository-relative paths. Ordinary
`http://` and `https://` links, DOI resolver links, `doi:` citations and bare
DOIs are excluded from that path rule to avoid scientific-reference false
positives. Every normalized component of a relative submission path is scanned,
including directory names; therefore `version_2/methods.txt` is rejected even
when the file contents are otherwise clean.

Symlinks, junctions and reparse points are rejected, and every resolved entry
must remain inside its explicit root. Optional JSON output must be outside all
submission roots, its parent must already exist, and the file is created
exclusively without overwrite.

A pass means only that this conservative portable preflight found no configured
error in the material it can inspect. It neither validates nor certifies a final
submission package. Independently bound extraction, visual review, target-
specific journal checks and human scientific/editorial review remain required.

## Official sources

- Nature formatting guide:
  https://www.nature.com/nature/for-authors/formatting-guide
- Nature initial submission:
  https://www.nature.com/nature/for-authors/initial-submission
- Nature final submission:
  https://www.nature.com/nature/for-authors/final-submission
- Nature Supplementary Information:
  https://www.nature.com/nature/for-authors/supp-info
- Nature research figure guide:
  https://research-figure-guide.nature.com/figures/building-and-exporting-figure-panels/
- Nature Extended Data figure guide:
  https://research-figure-guide.nature.com/figures/extended-data-formatting-guidelines/
- Nature AI editorial policy:
  https://www.nature.com/nature/editorial-policies/ai

The machine-readable source of truth is
`configs/governance/nature_submission_format.yaml`. Any future change in target
journal or official instructions requires a dated recheck before submission.

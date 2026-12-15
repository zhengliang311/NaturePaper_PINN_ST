#!/usr/bin/env python3
"""Build v20.0 focused 50-entry bibliography (`paper/v20_verified_bibliography.json`)
per Astra v19 §15:
  - Adds officially verified nearest-neighbor work on holdout sets and cost trade-offs for
    updating predictive models under intervention:
      Haidar-Wehbe, S., Emerson, S. R., Aslett, L. J. M. & Liley, J.
      Holdout sets for safe predictive model updating.
      *Ann. Appl. Stat.* **19**(2), 1190-1213 (2025). DOI 10.1214/24-AOAS1982.
  - Replaces broad macro-MFD reference `geroliminis2008` (retaining `daganzo2007`,
    `geroliminis2011_spillover`, `geroliminis2013`, `loder2019`, `boeing2025`) to hold the
    focused 50/50 *Nature Cities* reference budget.
  - Preserves explicit preprint labels on `elhalabi2026_preprint` and `wang2026_preprint`,
    and clarifies that `gou2025_traffident` establishes source data provenance rather than
    validating our derived post-end shadow proxies.

Also writes `docs/audits/v20_bibliography_verification_archive.md` strictly separating
`verification_tier` (reading depth) from `claim_support_status`.
"""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import re
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
V19_BIB = ROOT / "paper/v19_verified_bibliography.json"
V20_BIB = ROOT / "paper/v20_verified_bibliography.json"
ARCHIVE_MD = ROOT / "docs/audits/v20_bibliography_verification_archive.md"

RETIRE_KEYS_V20 = {"geroliminis2008"}

NEW_V20_ENTRIES: list[dict[str, Any]] = [
    {
        "key": "haidarwehbe2025_holdout",
        "citation": (
            "Haidar-Wehbe, S., Emerson, S. R., Aslett, L. J. M. & Liley, J. "
            "Holdout sets for safe predictive model updating. "
            "*Ann. Appl. Stat.* **19**(2), 1190–1213 (2025)."
        ),
        "doi": "10.1214/24-AOAS1982",
        "verification_tier": "official_metadata_and_abstract",
        "is_preprint": False,
        "bib_metadata_checked": True,
        "claim_support_status": "verified_for_specific_claim_in_v20",
        "scope_note": (
            "Ann. Appl. Stat. 19(2):1190-1213 (2025), DOI 10.1214/24-AOAS1982 (Project Euclid). "
            "Analyzes randomized holdout sets and cost trade-offs for safe predictive model updating "
            "after intervention; cited as a methodological analogue (not a road-traffic field study) "
            "contrasted with coupled arterial queues where holdout alters later departures and competing approaches."
        ),
    },
]

DOI_APPEND_KEYS = {
    "gou2025_traffident",
    "ngsim2017",
    "samandar2023",
    "boeing2025",
    "horvitz1952",
    "lakkaraju2017_selective",
    "bojinov2023_switchback",
    "murphy2003_dtr",
    "shapley1953_value",
    "lei2021_conformal_ite",
    "geroliminis2011_spillover",
    "wu2010_oversaturated",
    "huang2016_dualcontrol",
    "heydecker2004_feedback",
    "arora2026_nc",
    "noaeen2021_spillback",
    "han2024_field_spillover",
    "haidarwehbe2025_holdout",
}

URL_APPEND_KEYS = {
    "bao2025_cap",
    "perdomo2020_performative",
    "brown2022_stateful",
    "wei2021_selective_labels",
}


def format_num_ranges(nums: list[int]) -> str:
    s = sorted(set(nums))
    if not s:
        return ""
    parts: list[str] = []
    a = b = s[0]
    for x in s[1:]:
        if x == b + 1:
            b = x
        else:
            parts.append(f"{a}–{b}" if b >= a + 2 else (f"{a}, {b}" if b == a + 1 else f"{a}"))
            a = b = x
    parts.append(f"{a}–{b}" if b >= a + 2 else (f"{a}, {b}" if b == a + 1 else f"{a}"))
    return "[" + ", ".join(parts) + "]"


def build_v20_bib() -> list[dict[str, Any]]:
    raw = json.loads(V19_BIB.read_text(encoding="utf-8"))
    out: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    for e in raw:
        if e["key"] in RETIRE_KEYS_V20:
            continue
        rec = dict(e)
        rec.pop("v19_num", None)
        if rec["key"] == "gou2025_traffident":
            rec["scope_note"] = (
                "NeurIPS 38 (2025), DOI 10.52202/085713-2796; project repository "
                "https://github.com/XAITraffic/XTraffic and author dataset portal "
                "https://www.kaggle.com/datasets/gpxlcj/xtraffic/ (evaluated months: May & Oct 2023; "
                "May, Oct & Nov 2024). Supports source-dataset provenance only—does not validate our "
                "derived shadow proxies or establish real-time arrival timestamps for catalog incident type."
            )
        out.append(rec)
        seen_keys.add(rec["key"])
    for ne in NEW_V20_ENTRIES:
        if ne["key"] not in seen_keys:
            out.append(dict(ne))
            seen_keys.add(ne["key"])
    assert len(out) == 50, f"Expected exactly 50 v20 entries, got {len(out)}"
    V20_BIB.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


def renumber_markdown_citations(
    md_template: str, bib_entries: list[dict[str, Any]]
) -> tuple[str, list[dict[str, Any]]]:
    by_key = {e["key"]: e for e in bib_entries}
    assigned: dict[str, int] = {}
    ordered: list[dict[str, Any]] = []

    def _repl(m: re.Match) -> str:
        raw_items = [x.strip() for x in re.split(r"[;,]", m.group(1)) if x.strip()]
        nums = []
        for it in raw_items:
            if not it.startswith("@"):
                raise ValueError(f"Malformed citation token: {m.group(0)}")
            k = it[1:].strip()
            if k not in by_key:
                raise KeyError(f"Unknown citation key: {k}")
            if k not in assigned:
                assigned[k] = len(ordered) + 1
                ent = dict(by_key[k])
                ent["v20_num"] = assigned[k]
                ordered.append(ent)
            nums.append(assigned[k])
        return format_num_ranges(nums)

    body = re.sub(r"\[(@[A-Za-z0-9_]+(?:\s*[;,]\s*@[A-Za-z0-9_]+)*)\]", _repl, md_template)
    ref_lines = ["## References", ""]
    for ent in ordered:
        cit = ent["citation"]
        doi = str(ent.get("doi", ""))
        if doi.startswith("10.") and doi not in cit:
            if ent["key"] in DOI_APPEND_KEYS:
                cit = f"{cit} https://doi.org/{doi}"
        elif doi.startswith("http") and doi not in cit and ent["key"] in URL_APPEND_KEYS:
            cit = f"{cit} {doi}"
        ref_lines.append(f"{ent['v20_num']}. {cit}")
    ref_block = "\n".join(ref_lines) + "\n"
    assert "<!-- REFERENCES_AUTO -->" in body, "Missing <!-- REFERENCES_AUTO --> marker!"
    final_md = body.replace("<!-- REFERENCES_AUTO -->", ref_block)
    assert "[@" not in final_md, "Unresolved [@key] token remains!"
    return final_md, ordered


def write_internal_archive(
    entries: list[dict[str, Any]], ordered_v20: list[dict[str, Any]] | None = None
) -> None:
    tiers = Counter(e["verification_tier"] for e in entries)
    cs_counts = Counter(e["claim_support_status"] for e in entries)
    v20_map = {e["key"]: e["v20_num"] for e in (ordered_v20 or [])}
    lines = [
        "# Internal Bibliography Provenance & Reading-Scope Archive (v20.0)",
        "",
        "> **Editorial Status**: Non-submission internal provenance record (strictly outside submission SI). "
        "Explicitly separates two independent axes: (A) `verification_tier` (reading depth) and "
        "(B) `claim_support_status` (whether specific in-text claims were freshly audited versus carried forward). "
        "Sequential numbering (`50/50`) does NOT claim sentence-by-sentence full-text reading of every entry or "
        "exhaustive coverage of every adjacent paper. "
        "In v20.0, broad macro-MFD entry `geroliminis2008` was replaced with officially verified nearest-neighbor "
        "work `haidarwehbe2025_holdout` (Haidar-Wehbe et al., *Ann. Appl. Stat.* 19(2):1190-1213, 2025, "
        "DOI `10.1214/24-AOAS1982`) on randomized holdout sets and cost trade-offs for safe predictive model updating. "
        "Both arXiv preprints (`elhalabi2026_preprint`, `wang2026_preprint`) remain explicitly marked as preprints.",
        "",
        "## Exact Counts (Two Separate Axes — Never Conflated)",
        "",
        f"- Total entries in `paper/v20_verified_bibliography.json`: **{len(entries)}** "
        f"({len(ordered_v20) if ordered_v20 else len(entries)} cited sequentially in `manuscript_v20_nature_cities.md`)",
        "",
        "### Axis A: Reading-Scope Tier (`verification_tier`)",
    ]
    for tier, cnt in sorted(tiers.items(), key=lambda kv: (-kv[1], kv[0])):
        lines.append(f"- `{tier}`: **{cnt}**")
    lines.extend(["", "### Axis B: Specific Claim-Support Audit Status (`claim_support_status`)"])
    for cs, cnt in sorted(cs_counts.items(), key=lambda kv: (-kv[1], kv[0])):
        lines.append(f"- `{cs}`: **{cnt}**")
    lines.extend([
        "",
        "## Per-Entry Ledger",
        "",
        "| # | Key | Metadata | Reading tier | Claim-support status | Preprint | DOI / URL | Scope / usage note |",
        "|---:|---|---|---|---|---|---|---|",
    ])
    for e in (ordered_v20 if ordered_v20 else entries):
        n = v20_map.get(e["key"], "—")
        lines.append(
            f"| {n} | `{e['key']}` | {'yes' if e.get('bib_metadata_checked') else 'no'} | "
            f"`{e['verification_tier']}` | `{e['claim_support_status']}` | "
            f"{'yes' if e.get('is_preprint') else 'no'} | `{e.get('doi','')}` | {e.get('scope_note','')} |"
        )
    ARCHIVE_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    bib = build_v20_bib()
    write_internal_archive(bib)
    print(f"Wrote {V20_BIB} ({len(bib)} entries) & {ARCHIVE_MD}")

#!/usr/bin/env python3
"""Build v18.0 focused 53-entry bibliography (`paper/v18_verified_bibliography.json`)
per Astra v17 §5-§6:
  + Adds officially verified Heydecker, B. G. (2004, J. Intell. Transp. Syst. 8:63-76,
    DOI 10.1080/15472450490437762) separating detector stimulus, state estimation,
    feedback and control objectives in signalized road traffic.
  + Updates NGSIM dataset citation (`ngsim2017`) to FHWA's recommended 2016 citation
    while noting the 2017 ITS DataHub portal record creation date.
  + Preserves `huang2016_dualcontrol` with exact verified title (noting archival erratum
    correction for v17 traceability report line 153) and `arora2026_nc` with its 2026
    Author Correction note (Atlanta highway number only).

Also writes `docs/audits/v18_bibliography_verification_archive.md` strictly separating
`verification_tier` (reading depth) from `claim_support_status`.
"""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import re
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
V17_BIB = ROOT / "paper/v17_verified_bibliography.json"
V18_BIB = ROOT / "paper/v18_verified_bibliography.json"
ARCHIVE_MD = ROOT / "docs/audits/v18_bibliography_verification_archive.md"

NEW_V18_ENTRIES: list[dict[str, Any]] = [
    {
        "key": "heydecker2004_feedback",
        "citation": (
            "Heydecker, B. G. Objectives, stimulus and feedback in signal control of road traffic. "
            "*J. Intell. Transp. Syst.* **8**, 63–76 (2004)."
        ),
        "doi": "10.1080/15472450490437762",
        "verification_tier": "official_metadata_and_abstract",
        "is_preprint": False,
        "bib_metadata_checked": True,
        "claim_support_status": "verified_for_specific_claim_in_v18",
        "scope_note": (
            "J. Intell. Transp. Syst. 8(2):63-76 (2004), DOI 10.1080/15472450490437762. "
            "Explicitly separates detector stimulus, state estimation, feedback and control "
            "objectives in traffic signal control—anchoring our separation between withholding "
            "metering and actually observing an unmetered queue tail."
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
}

URL_APPEND_KEYS = {
    "bao2025_cap",
    "perdomo2020_performative",
    "brown2022_stateful",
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


def build_v18_bib() -> list[dict[str, Any]]:
    raw = json.loads(V17_BIB.read_text(encoding="utf-8"))
    out: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    for e in raw:
        rec = dict(e)
        rec.pop("v17_num", None)
        if rec["key"] == "ngsim2017":
            rec["citation"] = (
                "U.S. Department of Transportation Federal Highway Administration. "
                "*Next Generation Simulation (NGSIM) Vehicle Trajectories and Supporting Data* "
                "[Dataset]. Provided by ITS DataHub through Data.transportation.gov "
                "(2016; portal record created 2017)."
            )
            rec["doi"] = "10.21949/1504477"
            rec["scope_note"] = (
                "FHWA ITS DataHub recommended dataset year 2016 (portal record created 2017), "
                "DOI 10.21949/1504477. Peachtree uses official FHWA signal logs; our Lankershim "
                "analysis did not use cycle-by-cycle executed phase logs and inferred release from "
                "stop-to-move transitions."
            )
        elif rec["key"] == "arora2026_nc":
            rec["scope_note"] = (
                "Nat. Cities 3:591-598 (2026), DOI 10.1038/s44284-026-00443-x; Author Correction "
                "DOI 10.1038/s44284-026-00480-6 (corrects Atlanta highway number only; does not "
                "affect trial findings). Ten-city routing-app switchback trial (not signal control) "
                "showing why evaluations must pair targeted-segment changes with surrounding-area impacts."
            )
        elif rec["key"] == "gou2025_traffident":
            rec["scope_note"] = (
                "NeurIPS 38 (2025), DOI 10.52202/085713-2796; author-provided dataset portal "
                "https://www.kaggle.com/datasets/gpxlcj/xtraffic/ (evaluated months: May & Oct 2023; "
                "May, Oct & Nov 2024)."
            )
        out.append(rec)
        seen_keys.add(rec["key"])
    for ne in NEW_V18_ENTRIES:
        if ne["key"] not in seen_keys:
            out.append(dict(ne))
            seen_keys.add(ne["key"])
    V18_BIB.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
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
                ent["v18_num"] = assigned[k]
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
        ref_lines.append(f"{ent['v18_num']}. {cit}")
    ref_block = "\n".join(ref_lines) + "\n"
    assert "<!-- REFERENCES_AUTO -->" in body, "Missing <!-- REFERENCES_AUTO --> marker!"
    final_md = body.replace("<!-- REFERENCES_AUTO -->", ref_block)
    assert "[@" not in final_md, "Unresolved [@key] token remains!"
    return final_md, ordered


def write_internal_archive(
    entries: list[dict[str, Any]], ordered_v18: list[dict[str, Any]] | None = None
) -> None:
    tiers = Counter(e["verification_tier"] for e in entries)
    cs_counts = Counter(e["claim_support_status"] for e in entries)
    v18_map = {e["key"]: e["v18_num"] for e in (ordered_v18 or [])}
    lines = [
        "# Internal Bibliography Provenance & Reading-Scope Archive (v18.0)",
        "",
        "> **Editorial Status**: Non-submission internal provenance record (strictly outside submission SI). "
        "Explicitly separates two independent axes: (A) `verification_tier` (reading depth) and "
        "(B) `claim_support_status` (whether specific in-text claims were freshly audited versus carried forward). "
        "Sentence-by-sentence full-text verification of all 53 references is explicitly not claimed, nor is "
        "exhaustive coverage of every adjacent paper claimed. "
        "In v18.0, `heydecker2004_feedback` (DOI `10.1080/15472450490437762`) was added to anchor detector stimulus "
        "versus feedback/control separation, `ngsim2017` was updated to FHWA's recommended 2016 dataset year "
        "(portal record 2017), and the historical v17 traceability report line-153 title typo for "
        "`huang2016_dualcontrol` is logged as corrected (exact verified title: *A dual control approach for "
        "repeated anticipatory traffic control with estimation of network flow sensitivity*).",
        "",
        "## Exact Counts (Two Separate Axes — Never Conflated)",
        "",
        f"- Total entries in `paper/v18_verified_bibliography.json`: **{len(entries)}** "
        f"({len(ordered_v18) if ordered_v18 else len(entries)} cited sequentially in `manuscript_v18_nature_cities.md`)",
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
    for e in (ordered_v18 if ordered_v18 else entries):
        n = v18_map.get(e["key"], "—")
        lines.append(
            f"| {n} | `{e['key']}` | {'yes' if e.get('bib_metadata_checked') else 'no'} | "
            f"`{e['verification_tier']}` | `{e['claim_support_status']}` | "
            f"{'yes' if e.get('is_preprint') else 'no'} | `{e.get('doi','')}` | {e.get('scope_note','')} |"
        )
    ARCHIVE_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    bib = build_v18_bib()
    write_internal_archive(bib)
    print(f"Wrote {V18_BIB} ({len(bib)} entries) & {ARCHIVE_MD}")

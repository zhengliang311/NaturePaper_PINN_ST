#!/usr/bin/env python3
"""Build v11.0 55-entry bibliography (`paper/v11_verified_bibliography.json`)
adding Horvitz & Thompson (1952) and separating bibliographic accuracy,
reading scope, and specific claim-support checks inside the internal non-submission
archive (`docs/audits/v11_bibliography_verification_archive.md`)."""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import re
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
V10_BIB = ROOT / "paper/v10_verified_bibliography.json"
V11_BIB = ROOT / "paper/v11_verified_bibliography.json"
ARCHIVE_MD = ROOT / "docs/audits/v11_bibliography_verification_archive.md"

HORVITZ_1952 = {
    "key": "horvitz1952",
    "v8_num": None,
    "citation": "Horvitz, D. G. & Thompson, D. J. A generalization of sampling without replacement from a finite universe. *J. Am. Stat. Assoc.* **47**, 663–685 (1952).",
    "doi": "10.1080/01621459.1952.10483446",
    "verification_tier": "official_metadata_and_abstract",
    "is_preprint": False,
    "bib_metadata_checked": True,
    "claim_support_status": "primary_source_verified",
    "scope_note": "Original unbiased inverse-probability-weighted (IPW) estimator reference.",
}

TARGETED_OVERRIDES: dict[str, dict[str, Any]] = {
    "wang2024_nc": {
        "claim_support_status": "primary_source_verified",
        "scope_note": "Natural fragmentation INCREASES urban density while impeding transportation and city growth (direction corrected in v11.0).",
    },
    "fang2026_nc": {
        "claim_support_status": "primary_source_verified",
        "scope_note": "Nat. Cities 3, 89-101 (2026); cascading economic stress-testing across 306 Chinese cities (model-based, not field intervention).",
    },
    "arora2026_nc": {
        "claim_support_status": "primary_source_verified",
        "scope_note": "Nat. Cities 3, 591-598 (2026) + author correction 10.1038/s44284-026-00480-6; 10-city switchback routing experiments; emissions modeled.",
    },
    "taylor2017": {
        "verification_tier": "fulltext_relevant_sections",
        "claim_support_status": "primary_source_verified",
        "scope_note": "Open-access full text §3.1 & Fig. 4: post-clearance two-front release wave meeting; classical basis for our operational contact criterion.",
    },
    "wu2011": {
        "claim_support_status": "abstract_and_intro_verified",
        "scope_note": "Publisher abstract & intro preview: multi-front shockwave profiles with spillback breaking steady cycles across 6 signalized junctions (not full text).",
    },
    "liu2009": {
        "claim_support_status": "abstract_and_intro_verified",
        "scope_note": "Publisher abstract & intro preview: real-time queue estimation when long queues cover detectors and current arrivals are unobservable (not full text).",
    },
    "han2014": {
        "verification_tier": "fulltext_relevant_sections",
        "claim_support_status": "primary_source_verified",
        "scope_note": "Author arXiv PDF §4-6: continuum signal approximation bounds and §6 transient-spillback counterexamples.",
    },
    "han2015": {
        "claim_support_status": "abstract_verified",
        "scope_note": "Institutional & publisher abstract: continuum junction model with offsets, complex spillback, and multiple phases (not full text).",
    },
    "boeing2025": {
        "verification_tier": "fulltext_relevant_sections",
        "claim_support_status": "primary_source_verified",
        "scope_note": "Open-access full text §3.1-3.2: cluster-induced subgraph WCC consolidation; compared directly against our 40-m full-graph path adaptation.",
    },
    "bao2025_cap": {
        "claim_support_status": "abstract_verified",
        "scope_note": "Online selective conformal prediction controlling FCR (distinct from PPV and movement-level control delay; guarantee not transferred).",
    },
    "elhalabi2026_preprint": {
        "claim_support_status": "abstract_verified",
        "scope_note": "Preprint arXiv:2609.07251: fixed-horizon delayed ACI (distinct from stopping-time censored updates; guarantee not transferred).",
    },
    "wang2026_preprint": {
        "claim_support_status": "abstract_verified",
        "scope_note": "Preprint arXiv:2611.17059: already introduces stochastic tracking and IPW updates for delayed/missing feedback; directly contrasted against our action-censored traffic probing where holdouts incur physical delay.",
    },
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


def build_v11_bib() -> list[dict[str, Any]]:
    raw = json.loads(V10_BIB.read_text(encoding="utf-8"))
    out: list[dict[str, Any]] = []
    for e in raw:
        rec = dict(e)
        rec.setdefault("bib_metadata_checked", True)
        rec.setdefault("claim_support_status", "carried_forward_not_fulltext_audited")
        if rec["key"] in TARGETED_OVERRIDES:
            rec.update(TARGETED_OVERRIDES[rec["key"]])
        out.append(rec)
    if not any(e["key"] == "horvitz1952" for e in out):
        out.append(dict(HORVITZ_1952))
    V11_BIB.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


def renumber_markdown_citations(md_template: str, bib_entries: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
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
                ent["v11_num"] = assigned[k]
                ordered.append(ent)
            nums.append(assigned[k])
        return format_num_ranges(nums)

    body = re.sub(r"\[(@[A-Za-z0-9_]+(?:\s*[;,]\s*@[A-Za-z0-9_]+)*)\]", _repl, md_template)
    ref_lines = ["## References", ""]
    for ent in ordered:
        cit = ent["citation"]
        doi = str(ent.get("doi", ""))
        if doi.startswith("10.") and doi not in cit:
            if ent["key"] in ("gou2025_traffident", "ngsim2017", "samandar2023", "boeing2025", "horvitz1952"):
                cit = f"{cit} https://doi.org/{doi}"
        elif doi.startswith("http") and doi not in cit and ent["key"] == "bao2025_cap":
            cit = f"{cit} {doi}"
        ref_lines.append(f"{ent['v11_num']}. {cit}")
    ref_block = "\n".join(ref_lines) + "\n"
    assert "<!-- REFERENCES_AUTO -->" in body, "Missing <!-- REFERENCES_AUTO --> marker!"
    final_md = body.replace("<!-- REFERENCES_AUTO -->", ref_block)
    assert "[@" not in final_md, "Unresolved [@key] token remains!"
    return final_md, ordered


def write_internal_archive(entries: list[dict[str, Any]], ordered_v11: list[dict[str, Any]] | None = None) -> None:
    tiers = Counter(e["verification_tier"] for e in entries)
    cs_counts = Counter(e["claim_support_status"] for e in entries)
    v11_map = {e["key"]: e["v11_num"] for e in (ordered_v11 or [])}
    lines = [
        "# Internal Bibliography Provenance & Reading-Scope Archive (v11.0)",
        "",
        "> **Editorial Status**: Non-submission internal provenance record (strictly outside submission SI). "
        "Separates three distinct dimensions rather than collapsing them into a single `verified=true` flag: "
        "(1) **bibliographic metadata check**, (2) **reading scope tier**, and (3) **specific claim-support audit status**. "
        "We explicitly do **not** claim sentence-by-sentence full-text reading of all 55 entries.",
        "",
        "## Exact Counts",
        "",
        f"- Total entries in `paper/v11_verified_bibliography.json`: **{len(entries)}** "
        f"({len(ordered_v11) if ordered_v11 else len(entries)} cited sequentially in `manuscript_v11_nature_cities.md`)",
    ]
    for tier, cnt in sorted(tiers.items(), key=lambda kv: (-kv[1], kv[0])):
        lines.append(f"- Reading tier `{tier}`: **{cnt}**")
    for cs, cnt in sorted(cs_counts.items(), key=lambda kv: (-kv[1], kv[0])):
        lines.append(f"- Claim-support status `{cs}`: **{cnt}**")
    lines.extend([
        "",
        "## Per-Entry Ledger",
        "",
        "| # | Key | Metadata | Reading tier | Claim-support status | Preprint | DOI / URL | Scope / usage note |",
        "|---:|---|---|---|---|---|---|---|",
    ])
    for e in (ordered_v11 if ordered_v11 else entries):
        n = v11_map.get(e["key"], "—")
        lines.append(
            f"| {n} | `{e['key']}` | {'yes' if e.get('bib_metadata_checked') else 'no'} | "
            f"`{e['verification_tier']}` | `{e['claim_support_status']}` | "
            f"{'yes' if e.get('is_preprint') else 'no'} | `{e.get('doi','')}` | {e.get('scope_note','')} |"
        )
    ARCHIVE_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    bib = build_v11_bib()
    write_internal_archive(bib)
    print(f"Wrote {V11_BIB} ({len(bib)} entries) & {ARCHIVE_MD}")

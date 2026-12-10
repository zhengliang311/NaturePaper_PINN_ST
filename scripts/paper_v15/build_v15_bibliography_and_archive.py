#!/usr/bin/env python3
"""Build v15.0 62-entry bibliography (`paper/v15_verified_bibliography.json`)
preserving all 61 verified entries from v14 and adding Lei & Candès (2021, JRSS-B)
conformal inference of counterfactuals and individual treatment effects (Astra v14 §5 G08).
Also writes the non-submission internal provenance archive
(`docs/audits/v15_bibliography_verification_archive.md`)."""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import re
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
V14_BIB = ROOT / "paper/v14_verified_bibliography.json"
V15_BIB = ROOT / "paper/v15_verified_bibliography.json"
ARCHIVE_MD = ROOT / "docs/audits/v15_bibliography_verification_archive.md"

NEW_V15_ENTRIES: list[dict[str, Any]] = [
    {
        "key": "lei2021_conformal_ite",
        "citation": (
            "Lei, L. & Candès, E. J. Conformal inference of counterfactuals and "
            "individual treatment effects. *J. R. Stat. Soc. B* **83**, 911–938 (2021)."
        ),
        "doi": "10.1111/rssb.12445",
        "verification_tier": "official_metadata_and_abstract",
        "is_preprint": False,
        "bib_metadata_checked": True,
        "claim_support_status": "verified_for_specific_claim_in_v15",
        "scope_note": (
            "JRSS-B 83(5):911-938, DOI 10.1111/rssb.12445. "
            "Constructs weighted conformal prediction intervals for counterfactual potential outcomes under "
            "i.i.d./exchangeable designs without sequential queue carryover or dynamic policy interference."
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


def build_v15_bib() -> list[dict[str, Any]]:
    raw = json.loads(V14_BIB.read_text(encoding="utf-8"))
    out: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    for e in raw:
        rec = dict(e)
        rec.pop("v14_num", None)
        if rec["key"] == "bojinov2023_switchback":
            rec["scope_note"] = (
                "Management Science 69(7):3759-3777, DOI 10.1287/mnsc.2022.4583. "
                "Analyzes optimal randomization designs and estimation under specified finite carryover order "
                "in switchback experiments (finite carryover order, not general mixing)."
            )
        out.append(rec)
        seen_keys.add(rec["key"])
    for ne in NEW_V15_ENTRIES:
        if ne["key"] not in seen_keys:
            out.append(dict(ne))
            seen_keys.add(ne["key"])
    V15_BIB.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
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
                ent["v15_num"] = assigned[k]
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
        ref_lines.append(f"{ent['v15_num']}. {cit}")
    ref_block = "\n".join(ref_lines) + "\n"
    assert "<!-- REFERENCES_AUTO -->" in body, "Missing <!-- REFERENCES_AUTO --> marker!"
    final_md = body.replace("<!-- REFERENCES_AUTO -->", ref_block)
    assert "[@" not in final_md, "Unresolved [@key] token remains!"
    return final_md, ordered


def write_internal_archive(
    entries: list[dict[str, Any]], ordered_v15: list[dict[str, Any]] | None = None
) -> None:
    tiers = Counter(e["verification_tier"] for e in entries)
    cs_counts = Counter(e["claim_support_status"] for e in entries)
    v15_map = {e["key"]: e["v15_num"] for e in (ordered_v15 or [])}
    lines = [
        "# Internal Bibliography Provenance & Reading-Scope Archive (v15.0)",
        "",
        "> **Editorial Status**: Non-submission internal provenance record (strictly outside submission SI). "
        "Separates bibliographic metadata checks, reading-scope tier, and specific claim-support audit status. "
        "Sentence-by-sentence full-text verification of all 62 references is explicitly not claimed.",
        "",
        "## Exact Counts",
        "",
        f"- Total entries in `paper/v15_verified_bibliography.json`: **{len(entries)}** "
        f"({len(ordered_v15) if ordered_v15 else len(entries)} cited sequentially in `manuscript_v15_nature_cities.md`)",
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
    for e in (ordered_v15 if ordered_v15 else entries):
        n = v15_map.get(e["key"], "—")
        lines.append(
            f"| {n} | `{e['key']}` | {'yes' if e.get('bib_metadata_checked') else 'no'} | "
            f"`{e['verification_tier']}` | `{e['claim_support_status']}` | "
            f"{'yes' if e.get('is_preprint') else 'no'} | `{e.get('doi','')}` | {e.get('scope_note','')} |"
        )
    ARCHIVE_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    bib = build_v15_bib()
    write_internal_archive(bib)
    print(f"Wrote {V15_BIB} ({len(bib)} entries) & {ARCHIVE_MD}")

#!/usr/bin/env python3
"""Build v12.0 55-entry bibliography (`paper/v12_verified_bibliography.json`)
preserving all verified entries from v11 and writing the non-submission internal
provenance archive (`docs/audits/v12_bibliography_verification_archive.md`)."""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import re
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
V11_BIB = ROOT / "paper/v11_verified_bibliography.json"
V12_BIB = ROOT / "paper/v12_verified_bibliography.json"
ARCHIVE_MD = ROOT / "docs/audits/v12_bibliography_verification_archive.md"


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


def build_v12_bib() -> list[dict[str, Any]]:
    raw = json.loads(V11_BIB.read_text(encoding="utf-8"))
    out: list[dict[str, Any]] = []
    for e in raw:
        rec = dict(e)
        rec.pop("v11_num", None)
        if rec["key"] == "boeing2025":
            rec["scope_note"] = (
                "Open-access full text §3.1-3.2: degree-2-simplified cluster-induced subgraph WCC consolidation; "
                "reproduced in v12.0 (902 components vs 911 adapted 40-m full-graph path; raw unsimplified vertex-induced WCC = 5,941)."
            )
        out.append(rec)
    V12_BIB.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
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
                ent["v12_num"] = assigned[k]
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
        ref_lines.append(f"{ent['v12_num']}. {cit}")
    ref_block = "\n".join(ref_lines) + "\n"
    assert "<!-- REFERENCES_AUTO -->" in body, "Missing <!-- REFERENCES_AUTO --> marker!"
    final_md = body.replace("<!-- REFERENCES_AUTO -->", ref_block)
    assert "[@" not in final_md, "Unresolved [@key] token remains!"
    return final_md, ordered


def write_internal_archive(entries: list[dict[str, Any]], ordered_v12: list[dict[str, Any]] | None = None) -> None:
    tiers = Counter(e["verification_tier"] for e in entries)
    cs_counts = Counter(e["claim_support_status"] for e in entries)
    v12_map = {e["key"]: e["v12_num"] for e in (ordered_v12 or [])}
    lines = [
        "# Internal Bibliography Provenance & Reading-Scope Archive (v12.0)",
        "",
        "> **Editorial Status**: Non-submission internal provenance record (strictly outside submission SI). "
        "Separates bibliographic metadata checks, reading-scope tier, and specific claim-support audit status. "
        "Sentence-by-sentence full-text verification of all 55 references is explicitly not claimed.",
        "",
        "## Exact Counts",
        "",
        f"- Total entries in `paper/v12_verified_bibliography.json`: **{len(entries)}** "
        f"({len(ordered_v12) if ordered_v12 else len(entries)} cited sequentially in `manuscript_v12_nature_cities.md`)",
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
    for e in (ordered_v12 if ordered_v12 else entries):
        n = v12_map.get(e["key"], "—")
        lines.append(
            f"| {n} | `{e['key']}` | {'yes' if e.get('bib_metadata_checked') else 'no'} | "
            f"`{e['verification_tier']}` | `{e['claim_support_status']}` | "
            f"{'yes' if e.get('is_preprint') else 'no'} | `{e.get('doi','')}` | {e.get('scope_note','')} |"
        )
    ARCHIVE_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    bib = build_v12_bib()
    write_internal_archive(bib)
    print(f"Wrote {V12_BIB} ({len(bib)} entries) & {ARCHIVE_MD}")

#!/usr/bin/env python3
"""Build v22.0 focused 50-entry bibliography (`paper/v22_verified_bibliography.json`)
per Astra v21 §15:
  - Adds two web-verified nearest-neighbor references:
      1. Wen, Q., Shi, C., Yang, Y., Tang, N. & Zhu, H.
         Unraveling the interplay between carryover effects and reward autocorrelations
         in switchback experiments.
         In *Proc. 42nd Int. Conf. Machine Learning*, PMLR **267** (2025).
         https://proceedings.mlr.press/v267/wen25d.html
      2. Yang, J., Kim, K. & Park, S.
         Online conformal prediction with adversarial semi-bandit feedback via regret
         minimization.
         In *Proc. 14th Int. Conf. Learning Representations (ICLR)* (2026).
         https://proceedings.iclr.cc/paper_files/paper/2026/hash/4eb5daabc45b45a9a312aa2c8fca8a74-Abstract-Conference.html
  - Replaces two broad background references (`knoop2008`, `papageorgiou2003`; retaining
    `skabardonis2003`, `gou2025_traffident`, `geroliminis2011_spillover`, `geroliminis2013`,
    `kouvelas2017`, `keyvanekbatani2021_perimeter`, `noaeen2021_spillback`,
    `han2024_field_spillover`, `varaiya2013`, `gregoire2015`) to maintain the focused
    50/50 *Nature Cities* reference budget.
  - Explicitly counts DOI links (`doi.org`) separately from canonical non-DOI URLs
    (PMLR / ICLR / JMLR / NeurIPS / arXiv / thesis) so we never mislabel all 50 as DOIs.
"""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import re
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
V21_BIB = ROOT / "paper/v21_verified_bibliography.json"
V22_BIB = ROOT / "paper/v22_verified_bibliography.json"
ARCHIVE_MD = ROOT / "docs/audits/v22_bibliography_verification_archive.md"

RETIRE_KEYS_V22 = {"knoop2008", "papageorgiou2003"}

NEW_V22_ENTRIES: list[dict[str, Any]] = [
    {
        "key": "wen2025_switchback_carryover",
        "citation": (
            "Wen, Q., Shi, C., Yang, Y., Tang, N. & Zhu, H. "
            "Unraveling the interplay between carryover effects and reward autocorrelations in switchback experiments. "
            "In *Proc. 42nd Int. Conf. Machine Learning*, PMLR **267** (2025)."
        ),
        "doi": "https://proceedings.mlr.press/v267/wen25d.html",
        "verification_tier": "official_metadata_and_abstract",
        "is_preprint": False,
        "bib_metadata_checked": True,
        "claim_support_status": "verified_for_specific_claim_in_v22",
        "scope_note": (
            "ICML 2025 (PMLR 267, https://proceedings.mlr.press/v267/wen25d.html). "
            "Analyzes how carryover order and reward autocorrelation jointly shape switchback experiment design; "
            "contrasted with our common-seed counterfactual delay attribution across time windows and competing approaches."
        ),
    },
    {
        "key": "yang2026_semibandit_conformal",
        "citation": (
            "Yang, J., Kim, K. & Park, S. "
            "Online conformal prediction with adversarial semi-bandit feedback via regret minimization. "
            "In *Proc. 14th Int. Conf. Learning Representations (ICLR)* (2026)."
        ),
        "doi": "https://proceedings.iclr.cc/paper_files/paper/2026/hash/4eb5daabc45b45a9a312aa2c8fca8a74-Abstract-Conference.html",
        "verification_tier": "official_metadata_and_abstract",
        "is_preprint": False,
        "bib_metadata_checked": True,
        "claim_support_status": "verified_for_specific_claim_in_v22",
        "scope_note": (
            "ICLR 2026 (https://proceedings.iclr.cc/paper_files/paper/2026/hash/4eb5daabc45b45a9a312aa2c8fca8a74-Abstract-Conference.html). "
            "Studies online conformal prediction under semi-bandit feedback where labels are revealed only when inside the prediction set; "
            "contrasted with our physical withholding rule where actions alter traffic state and subsequent queue labels, so semi-bandit bounds do not transfer directly."
        ),
    },
]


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


def build_v22_bib() -> list[dict[str, Any]]:
    raw = json.loads(V21_BIB.read_text(encoding="utf-8"))
    out: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    for e in raw:
        if e["key"] in RETIRE_KEYS_V22:
            continue
        rec = dict(e)
        rec.pop("v21_num", None)
        # Ensure strict Axis A vs Axis B consistency: never claim fulltext_relevant_sections
        # on an entry carried forward without full-text claim auditing.
        if (
            rec.get("claim_support_status") == "carried_forward_not_fulltext_audited"
            and rec.get("verification_tier") == "fulltext_relevant_sections"
        ):
            rec["verification_tier"] = "official_metadata_and_abstract"
        out.append(rec)
        seen_keys.add(rec["key"])
    for ne in NEW_V22_ENTRIES:
        if ne["key"] not in seen_keys:
            out.append(dict(ne))
            seen_keys.add(ne["key"])
    assert len(out) == 50, f"Expected exactly 50 v22 entries, got {len(out)}"
    V22_BIB.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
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
                ent["v22_num"] = assigned[k]
                ordered.append(ent)
            nums.append(assigned[k])
        return format_num_ranges(nums)

    body = re.sub(r"\[(@[A-Za-z0-9_]+(?:\s*[;,]\s*@[A-Za-z0-9_]+)*)\]", _repl, md_template)
    ref_lines = ["## References", ""]
    for ent in ordered:
        cit = ent["citation"]
        doi = str(ent.get("doi", ""))
        if doi.startswith("10.") and doi not in cit:
            cit = f"{cit} https://doi.org/{doi}"
        elif doi.startswith("http") and doi not in cit:
            cit = f"{cit} {doi}"
        ref_lines.append(f"{ent['v22_num']}. {cit}")
    ref_block = "\n".join(ref_lines) + "\n"
    assert "<!-- REFERENCES_AUTO -->" in body, "Missing <!-- REFERENCES_AUTO --> marker!"
    final_md = body.replace("<!-- REFERENCES_AUTO -->", ref_block)
    assert "[@" not in final_md, "Unresolved [@key] token remains!"
    return final_md, ordered


def write_internal_archive(
    entries: list[dict[str, Any]], ordered_v22: list[dict[str, Any]] | None = None
) -> None:
    tiers = Counter(e["verification_tier"] for e in entries)
    cs_counts = Counter(e["claim_support_status"] for e in entries)
    v22_map = {e["key"]: e["v22_num"] for e in (ordered_v22 or [])}
    n_doi = sum(1 for e in entries if str(e.get("doi", "")).startswith("10."))
    n_url = sum(1 for e in entries if str(e.get("doi", "")).startswith("http"))
    n_pre = sum(1 for e in entries if e.get("is_preprint"))
    lines = [
        "# Internal Bibliography Provenance & Reading-Scope Archive (v22.0)",
        "",
        "> **Editorial Status**: Non-submission internal provenance record (strictly outside submission SI). "
        "Separates (A) `verification_tier` (reading depth) from (B) `claim_support_status` and (C) identifier type "
        f"(**{n_doi}** `doi.org` DOIs + **{n_url}** canonical non-DOI URLs across PMLR/ICLR/JMLR/NeurIPS/arXiv/thesis; "
        f"**{n_pre}** explicitly labeled arXiv preprints). Sequential numbering (`50/50`) does NOT claim sentence-by-sentence "
        "full-text reading of every entry or exhaustive neighbor coverage. In v22.0, `knoop2008` and `papageorgiou2003` "
        "were replaced with two verified nearest-neighbor works: `wen2025_switchback_carryover` (ICML 2025, PMLR 267) "
        "and `yang2026_semibandit_conformal` (ICLR 2026).",
        "",
        "## Exact Counts (Three Separate Axes)",
        "",
        f"- Total entries in `paper/v22_verified_bibliography.json`: **{len(entries)}** "
        f"({len(ordered_v22) if ordered_v22 else len(entries)} cited sequentially in `manuscript_v22_nature_cities.md`)",
        f"- Identifier breakdown: **{n_doi}** `doi.org` DOIs + **{n_url}** canonical non-DOI URLs (preprints: **{n_pre}**)",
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
        "| # | Key | Metadata | Reading tier | Claim-support status | Preprint | Identifier type | DOI / URL | Scope / usage note |",
        "|---:|---|---|---|---|---|---|---|---|",
    ])
    for e in (ordered_v22 if ordered_v22 else entries):
        n = v22_map.get(e["key"], "—")
        d = str(e.get("doi", ""))
        id_type = "DOI" if d.startswith("10.") else "URL"
        lines.append(
            f"| {n} | `{e['key']}` | {'yes' if e.get('bib_metadata_checked') else 'no'} | "
            f"`{e['verification_tier']}` | `{e['claim_support_status']}` | "
            f"{'yes' if e.get('is_preprint') else 'no'} | {id_type} | `{d}` | {e.get('scope_note','')} |"
        )
    ARCHIVE_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    bib = build_v22_bib()
    write_internal_archive(bib)
    n_doi = sum(1 for e in bib if str(e.get("doi", "")).startswith("10."))
    n_url = sum(1 for e in bib if str(e.get("doi", "")).startswith("http"))
    print(f"Wrote {V22_BIB} ({len(bib)} entries: {n_doi} DOIs + {n_url} canonical URLs) & {ARCHIVE_MD}")

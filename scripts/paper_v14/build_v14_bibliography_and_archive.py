#!/usr/bin/env python3
"""Build v14.0 61-entry bibliography (`paper/v14_verified_bibliography.json`)
preserving all 58 verified entries from v13 and adding the 3 directly adjacent
methodological nearest-neighbor references identified in independent review v13:
  - Bojinov, Simchi-Levi & Zhao (2023, Manage. Sci.): switchback experiments with carryover
  - Murphy (2003, JRSS-B): optimal dynamic treatment regimes (history-dependent policies)
  - Shapley (1953, Princeton Univ. Press): original symmetric Shapley value definition
Also writes the non-submission internal provenance archive
(`docs/audits/v14_bibliography_verification_archive.md`), preserving exact
reading-scope tiers without claiming sentence-by-sentence full-text reading of all 61 works."""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import re
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
V13_BIB = ROOT / "paper/v13_verified_bibliography.json"
V14_BIB = ROOT / "paper/v14_verified_bibliography.json"
ARCHIVE_MD = ROOT / "docs/audits/v14_bibliography_verification_archive.md"

NEW_V14_ENTRIES: list[dict[str, Any]] = [
    {
        "key": "bojinov2023_switchback",
        "citation": (
            "Bojinov, I., Simchi-Levi, D. & Zhao, J. "
            "Design and analysis of switchback experiments. "
            "*Manage. Sci.* **69**, 3759–3777 (2023)."
        ),
        "doi": "10.1287/mnsc.2022.4583",
        "verification_tier": "official_metadata_and_abstract",
        "is_preprint": False,
        "bib_metadata_checked": True,
        "claim_support_status": "verified_for_specific_claim_in_v14",
        "scope_note": (
            "Management Science 69(7):3759-3777, DOI 10.1287/mnsc.2022.4583. "
            "Analyzes optimal randomization designs and estimation under bounded temporal carryover in "
            "switchback experiments; cited alongside our continuous-corridor multi-event carryover."
        ),
    },
    {
        "key": "murphy2003_dtr",
        "citation": (
            "Murphy, S. A. Optimal dynamic treatment regimes. "
            "*J. R. Stat. Soc. B* **65**, 331–355 (2003)."
        ),
        "doi": "10.1111/1467-9868.00389",
        "verification_tier": "official_metadata_and_abstract",
        "is_preprint": False,
        "bib_metadata_checked": True,
        "claim_support_status": "verified_for_specific_claim_in_v14",
        "scope_note": (
            "JRSS-B 65(2):331-355, DOI 10.1111/1467-9868.00389. "
            "Distinguishes history-dependent dynamic treatment regimes from fixed action vectors, "
            "directly paralleling our distinction between adaptive policy evaluation and realized action-vector contrasts."
        ),
    },
    {
        "key": "shapley1953_value",
        "citation": (
            "Shapley, L. S. A value for *n*-person games. "
            "In *Contributions to the Theory of Games*, Vol. II (eds Kuhn, H. W. & Tucker, A. W.) "
            "307–317 (Princeton Univ. Press, 1953)."
        ),
        "doi": "10.1515/9781400881970-018",
        "verification_tier": "official_metadata_and_abstract",
        "is_preprint": False,
        "bib_metadata_checked": True,
        "claim_support_status": "verified_for_specific_claim_in_v14",
        "scope_note": (
            "Princeton Univ. Press 1953, DOI 10.1515/9781400881970-018. "
            "Original symmetric allocation across player subsets; cited so the two-order averaging formula "
            "is credited properly while our contribution is restricted to the traffic action-vector construction."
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


def build_v14_bib() -> list[dict[str, Any]]:
    raw = json.loads(V13_BIB.read_text(encoding="utf-8"))
    out: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    for e in raw:
        rec = dict(e)
        rec.pop("v13_num", None)
        rec.pop("v12_num", None)
        rec.pop("v11_num", None)
        if rec["key"] == "horvitz1952":
            rec["scope_note"] = (
                "JASA 47:663-685, DOI 10.1080/01621459.1952.10483446. "
                "Finite-population inverse-probability sampling estimator; does not make claims about "
                "physical traffic-probing costs."
            )
        out.append(rec)
        seen_keys.add(rec["key"])
    for ne in NEW_V14_ENTRIES:
        if ne["key"] not in seen_keys:
            out.append(dict(ne))
            seen_keys.add(ne["key"])
    V14_BIB.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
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
                ent["v14_num"] = assigned[k]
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
        ref_lines.append(f"{ent['v14_num']}. {cit}")
    ref_block = "\n".join(ref_lines) + "\n"
    assert "<!-- REFERENCES_AUTO -->" in body, "Missing <!-- REFERENCES_AUTO --> marker!"
    final_md = body.replace("<!-- REFERENCES_AUTO -->", ref_block)
    assert "[@" not in final_md, "Unresolved [@key] token remains!"
    return final_md, ordered


def write_internal_archive(
    entries: list[dict[str, Any]], ordered_v14: list[dict[str, Any]] | None = None
) -> None:
    tiers = Counter(e["verification_tier"] for e in entries)
    cs_counts = Counter(e["claim_support_status"] for e in entries)
    v14_map = {e["key"]: e["v14_num"] for e in (ordered_v14 or [])}
    lines = [
        "# Internal Bibliography Provenance & Reading-Scope Archive (v14.0)",
        "",
        "> **Editorial Status**: Non-submission internal provenance record (strictly outside submission SI). "
        "Separates bibliographic metadata checks, reading-scope tier, and specific claim-support audit status. "
        "Sentence-by-sentence full-text verification of all 61 references is explicitly not claimed.",
        "",
        "## Exact Counts",
        "",
        f"- Total entries in `paper/v14_verified_bibliography.json`: **{len(entries)}** "
        f"({len(ordered_v14) if ordered_v14 else len(entries)} cited sequentially in `manuscript_v14_nature_cities.md`)",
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
    for e in (ordered_v14 if ordered_v14 else entries):
        n = v14_map.get(e["key"], "—")
        lines.append(
            f"| {n} | `{e['key']}` | {'yes' if e.get('bib_metadata_checked') else 'no'} | "
            f"`{e['verification_tier']}` | `{e['claim_support_status']}` | "
            f"{'yes' if e.get('is_preprint') else 'no'} | `{e.get('doi','')}` | {e.get('scope_note','')} |"
        )
    ARCHIVE_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    bib = build_v14_bib()
    write_internal_archive(bib)
    print(f"Wrote {V14_BIB} ({len(bib)} entries) & {ARCHIVE_MD}")

#!/usr/bin/env python3
"""Build v13.0 58-entry bibliography (`paper/v13_verified_bibliography.json`)
preserving all 55 verified entries from v12 and adding the 3 directly adjacent
nearest-neighbor works requested in independent review finding D08:
  - Lakkaraju et al. (2017, KDD): selective labels problem
  - Perdomo et al. (2020, ICML): performative prediction
  - Brown, Hod & Kalemaj (2022, AISTATS): performative prediction in a stateful world
Also writes the non-submission internal provenance archive
(`docs/audits/v13_bibliography_verification_archive.md`)."""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import re
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
V12_BIB = ROOT / "paper/v12_verified_bibliography.json"
V13_BIB = ROOT / "paper/v13_verified_bibliography.json"
ARCHIVE_MD = ROOT / "docs/audits/v13_bibliography_verification_archive.md"

NEW_V13_ENTRIES: list[dict[str, Any]] = [
    {
        "key": "lakkaraju2017_selective",
        "citation": (
            "Lakkaraju, H., Kleinberg, J., Leskovec, J., Ludwig, J. & Mullainathan, S. "
            "The selective labels problem: evaluating algorithmic predictions in the presence of unobservables. "
            "In *Proc. 23rd ACM SIGKDD Int. Conf. Knowledge Discovery and Data Mining* 275–284 (ACM, 2017)."
        ),
        "doi": "10.1145/3097983.3098066",
        "verification_tier": "official_metadata_and_abstract",
        "is_preprint": False,
        "bib_metadata_checked": True,
        "claim_support_status": "verified_for_specific_claim_in_v13",
        "scope_note": (
            "KDD 2017 DOI 10.1145/3097983.3098066; open-access author copy PMC5958915. "
            "Establishes selective label censoring and the cost of randomizing decisions to acquire labels; "
            "cited to anchor our distinct conservation-coupled traffic-state dynamics and queue carryover."
        ),
    },
    {
        "key": "perdomo2020_performative",
        "citation": (
            "Perdomo, J. C., Zrnic, T., Mendler-Dünner, C. & Hardt, M. "
            "Performative prediction. In *Proc. 37th Int. Conf. Machine Learning*, "
            "PMLR **119**, 7599–7609 (2020)."
        ),
        "doi": "https://proceedings.mlr.press/v119/perdomo20a.html",
        "verification_tier": "official_metadata_and_abstract",
        "is_preprint": False,
        "bib_metadata_checked": True,
        "claim_support_status": "verified_for_specific_claim_in_v13",
        "scope_note": (
            "ICML 2020 PMLR 119:7599-7609. Defines stateless performative prediction and performative stability "
            "when deployed predictions shift the target distribution; contrasted with stateful queue memory."
        ),
    },
    {
        "key": "brown2022_stateful",
        "citation": (
            "Brown, G., Hod, S. & Kalemaj, I. "
            "Performative prediction in a stateful world. In *Proc. 25th Int. Conf. Artificial Intelligence and Statistics*, "
            "PMLR **151**, 6045–6061 (2022)."
        ),
        "doi": "https://proceedings.mlr.press/v151/brown22a.html",
        "verification_tier": "official_metadata_and_abstract",
        "is_preprint": False,
        "bib_metadata_checked": True,
        "claim_support_status": "verified_for_specific_claim_in_v13",
        "scope_note": (
            "AISTATS 2022 PMLR 151:6045-6061 (arXiv:2011.03885). Extends performative prediction to state-dependent "
            "distribution dynamics and repeated risk minimization; contrasted with finite-horizon traffic conservation "
            "and costly holdout probing."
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


def build_v13_bib() -> list[dict[str, Any]]:
    raw = json.loads(V12_BIB.read_text(encoding="utf-8"))
    out: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    for e in raw:
        rec = dict(e)
        rec.pop("v12_num", None)
        rec.pop("v11_num", None)
        if rec["key"] == "boeing2025":
            rec["scope_note"] = (
                "Open-access full text §3.1-3.2: degree-2-simplified cluster-induced subgraph WCC consolidation "
                "(902 simplified components vs 911 under 40-m full-graph path; raw unsimplified vertex-induced WCC = 5,941)."
            )
        out.append(rec)
        seen_keys.add(rec["key"])
    for ne in NEW_V13_ENTRIES:
        if ne["key"] not in seen_keys:
            out.append(dict(ne))
            seen_keys.add(ne["key"])
    V13_BIB.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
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
                ent["v13_num"] = assigned[k]
                ordered.append(ent)
            nums.append(assigned[k])
        return format_num_ranges(nums)

    body = re.sub(r"\[(@[A-Za-z0-9_]+(?:\s*[;,]\s*@[A-Za-z0-9_]+)*)\]", _repl, md_template)
    ref_lines = ["## References", ""]
    for ent in ordered:
        cit = ent["citation"]
        doi = str(ent.get("doi", ""))
        if doi.startswith("10.") and doi not in cit:
            if ent["key"] in ("gou2025_traffident", "ngsim2017", "samandar2023", "boeing2025", "horvitz1952", "lakkaraju2017_selective"):
                cit = f"{cit} https://doi.org/{doi}"
        elif doi.startswith("http") and doi not in cit and ent["key"] in ("bao2025_cap", "perdomo2020_performative", "brown2022_stateful"):
            cit = f"{cit} {doi}"
        ref_lines.append(f"{ent['v13_num']}. {cit}")
    ref_block = "\n".join(ref_lines) + "\n"
    assert "<!-- REFERENCES_AUTO -->" in body, "Missing <!-- REFERENCES_AUTO --> marker!"
    final_md = body.replace("<!-- REFERENCES_AUTO -->", ref_block)
    assert "[@" not in final_md, "Unresolved [@key] token remains!"
    return final_md, ordered


def write_internal_archive(entries: list[dict[str, Any]], ordered_v13: list[dict[str, Any]] | None = None) -> None:
    tiers = Counter(e["verification_tier"] for e in entries)
    cs_counts = Counter(e["claim_support_status"] for e in entries)
    v13_map = {e["key"]: e["v13_num"] for e in (ordered_v13 or [])}
    lines = [
        "# Internal Bibliography Provenance & Reading-Scope Archive (v13.0)",
        "",
        "> **Editorial Status**: Non-submission internal provenance record (strictly outside submission SI). "
        "Separates bibliographic metadata checks, reading-scope tier, and specific claim-support audit status. "
        "Sentence-by-sentence full-text verification of all 58 references is explicitly not claimed.",
        "",
        "## Exact Counts",
        "",
        f"- Total entries in `paper/v13_verified_bibliography.json`: **{len(entries)}** "
        f"({len(ordered_v13) if ordered_v13 else len(entries)} cited sequentially in `manuscript_v13_nature_cities.md`)",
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
    for e in (ordered_v13 if ordered_v13 else entries):
        n = v13_map.get(e["key"], "—")
        lines.append(
            f"| {n} | `{e['key']}` | {'yes' if e.get('bib_metadata_checked') else 'no'} | "
            f"`{e['verification_tier']}` | `{e['claim_support_status']}` | "
            f"{'yes' if e.get('is_preprint') else 'no'} | `{e.get('doi','')}` | {e.get('scope_note','')} |"
        )
    ARCHIVE_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    bib = build_v13_bib()
    write_internal_archive(bib)
    print(f"Wrote {V13_BIB} ({len(bib)} entries) & {ARCHIVE_MD}")

"""Unit tests for Stage S1A Paris real-city post-clearance shadow analysis logic."""

from __future__ import annotations

import csv
import gzip
import json
from pathlib import Path
import subprocess
import sys


def test_paris_s1a_end_to_end_synthetic_fixture(tmp_path: Path) -> None:
    s0_root = tmp_path / "s0"
    p_dir = s0_root / "paris_external"
    dev_dir = p_dir / "dev_2026_09"
    dev_dir.mkdir(parents=True)
    out_dir = tmp_path / "s1_out"

    # Minimal 3-arc directed chain: U2 -> U1 -> S0
    topo = {
        "arcs": {
            "S0": {"iu_ac": "S0", "libelle": "Rue Downstream", "amont": "N2", "aval": "N3"},
            "U1": {"iu_ac": "U1", "libelle": "Rue Upstream 1", "amont": "N1", "aval": "N2"},
            "U2": {"iu_ac": "U2", "libelle": "Rue Upstream 2", "amont": "N0", "aval": "N1"},
        },
        "upstream_1hop": {"S0": ["U1"], "U1": ["U2"], "U2": []},
    }
    (p_dir / "paris_directed_topology.json").write_text(json.dumps(topo), encoding="utf-8")

    # Build 12 days of hourly data (2026-09-10..2026-09-21)
    # Normal baseline: k=8.0%, q=400.0 on all arcs.
    # Closure on S0 on 2026-09-15 from 08:00..10:00 UTC (2h duration, reopens at 10:00 UTC).
    # Post-clearance shadow on U1: remains normal during 08:00-09:00, then spikes to k=38% at 10:00 & 11:00!
    fieldnames = ["iu_ac", "libelle", "t_1h", "q", "k", "etat_trafic", "iu_nd_amont", "iu_nd_aval", "etat_barre"]
    for day in range(10, 22):
        gz_path = dev_dir / f"paris_2026-09-{day:02d}.csv.gz"
        with gzip.open(gz_path, "wt", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames, delimiter=";")
            w.writeheader()
            for hr in range(24):
                ts = f"2026-09-{day:02d}T{hr:02d}:00:00+00:00"
                for iu, info in topo["arcs"].items():
                    eb = "Ouvert"
                    kv = 8.0 + (day % 3) * 0.5
                    qv = 400.0
                    if day == 15 and iu == "S0" and hr in (8, 9):
                        eb = "Barré"
                        kv = 0.0
                        qv = 0.0
                    if day == 15 and iu == "U1" and hr in (10, 11):
                        kv = 38.0
                        qv = 280.0
                    w.writerow({
                        "iu_ac": iu,
                        "libelle": info["libelle"],
                        "t_1h": ts,
                        "q": str(qv),
                        "k": str(kv),
                        "etat_trafic": "Fluide",
                        "iu_nd_amont": info["amont"],
                        "iu_nd_aval": info["aval"],
                        "etat_barre": eb,
                    })

    script = Path(__file__).resolve().parents[1] / "scripts" / "remote" / "v3_s1_s2" / "run_s1_paris_dev_shadow.py"
    res = subprocess.run(
        [sys.executable, str(script), "--s0-root", str(s0_root), "--out-dir", str(out_dir)],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "===SUMMARY_JSON_START===" in res.stdout
    summary = json.loads((out_dir / "paris_dev_shadow_summary.json").read_text(encoding="utf-8"))
    assert summary["governance"]["locked_test_touched"] is False
    ledger = summary["fixed_denominator_ledger"]
    assert ledger["evaluable_mother_events_total"] == 1
    assert ledger["clean_causal_mother_events_n"] == 1
    main = summary["main_results_clean_causal_cohort"]
    assert main["regimes"]["POST_CLEARANCE_SHADOW_ONSET"] == 1
    assert main["post_clearance_shadow_narrow_all"]["rate"] == 1.0
    placebo = summary["placebo_negative_control_clean"]
    assert placebo["n"] == 1
    assert placebo["upstream_spillback_rate"]["rate"] == 0.0

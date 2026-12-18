"""Export the complete 69-record scheduleurm provenance manifest for the Paris Rue Danton runs (v23.0).

Fixes Astra v22 §14 findings:
  - Classifies all 41 unstarted cancelled tasks against the exact [started_at, finished_at]
    intervals of ALL 28 started tasks (16 done@gpu1 + 12 failed@gpu2):
      * 16 cancelled before first task started (20:14:05 < 20:23:32 CST)
      * 20 cancelled during idle gaps between batches (20:48:47 [10], 21:01:39 [10] CST)
      *  5 cancelled overlapping active execution (21:44:22 CST)
  - Stops mislabeling the 12 failed gpu2 tasks (21:10:39-21:33:24 CST) as "initial dispatch attempts".
  - Keeps operational queue timestamps strictly in this archive manifest (removed from submission SI).
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
STATE_DIR = Path(r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\state")
V20_SUMMARY = REPO_ROOT / "artifacts/remote_evidence/v20_closure_20261214/v20_paris_danton_fix_summary.json"
OUT_PATH = REPO_ROOT / "artifacts/remote_evidence/v23_closure_20261217/manifests/v20_paris_fix_complete_69_task_manifest.json"
CST = timezone(timedelta(hours=8))


def _fmt_cst(ts: float | None) -> str | None:
    if ts is None:
        return None
    return datetime.fromtimestamp(float(ts), tz=CST).strftime("%Y-%m-%d %H:%M:%S +0800")


def _load_all_v20_paris_tasks() -> dict[str, dict]:
    records: dict[str, dict] = {}
    q_path = STATE_DIR / "queue.json"
    if q_path.exists():
        q = json.loads(q_path.read_text(encoding="utf-8"))
        if isinstance(q, dict) and "tasks" in q:
            items = q["tasks"].values() if isinstance(q["tasks"], dict) else q["tasks"]
        elif isinstance(q, list):
            items = q
        else:
            items = q.values()
        for t in items:
            if isinstance(t, dict) and ("v20_paris" in json.dumps(t) or "paris_danton" in json.dumps(t)):
                tid = t.get("id") or t.get("task_id")
                if tid:
                    records[tid] = t

    arch_path = STATE_DIR / "queue_archive.jsonl"
    if arch_path.exists():
        with arch_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                if "v20_paris" in line or "paris_danton" in line:
                    t = json.loads(line)
                    tid = t.get("id") or t.get("task_id")
                    if tid:
                        records[tid] = t
    return records


def main() -> None:
    raw = _load_all_v20_paris_tasks()
    ordered_ids = sorted(raw.keys(), key=lambda s: int(s[1:]) if s.startswith("t") and s[1:].isdigit() else s)

    v20_summary = json.loads(V20_SUMMARY.read_text(encoding="utf-8"))
    rows = []
    for tid in ordered_ids:
        t = raw[tid]
        rows.append(
            {
                "task_id": tid,
                "status": t.get("status"),
                "node": t.get("node"),
                "preferred_node": t.get("preferred_node"),
                "allowed_nodes": t.get("allowed_nodes"),
                "description": t.get("description"),
                "submitted_at": t.get("submitted_at"),
                "started_at": t.get("started_at"),
                "started_at_cst": _fmt_cst(t.get("started_at")),
                "finished_at": t.get("finished_at"),
                "finished_at_cst": _fmt_cst(t.get("finished_at")),
                "cancelled_at": t.get("cancelled_at"),
                "cancel_reason": t.get("cancel_reason"),
                "last_block_reason": t.get("last_block_reason"),
                "cmd": t.get("cmd", ""),
            }
        )

    status_counts = dict(Counter(r["status"] for r in rows))
    node_status_counts = {
        f"{st}@{nd or 'unassigned'}": cnt
        for (st, nd), cnt in sorted(Counter((r["status"], r["node"]) for r in rows).items())
    }
    done_rows = [r for r in rows if r["status"] == "done"]
    failed_rows = [r for r in rows if r["status"] == "failed"]
    cancelled_rows = [r for r in rows if r["status"] == "cancelled"]

    done_p10b = sum(1 for r in done_rows if "/p10b/" in r["cmd"] or "P10b" in (r["description"] or "") or "p10b" in r["cmd"])
    done_p10 = sum(1 for r in done_rows if ("/p10/" in r["cmd"] or " P10 " in (r["description"] or "")) and not ("/p10b/" in r["cmd"] or "P10b" in (r["description"] or "")))
    assert done_p10 + done_p10b == len(done_rows)

    started_intervals = [
        (float(r["started_at"]), float(r["finished_at"]), r["status"], r["task_id"])
        for r in rows
        if r["started_at"] is not None and r["finished_at"] is not None
    ]
    first_start = min(s for s, _, _, _ in started_intervals)
    last_finish = max(f for _, f, _, _ in started_intervals)

    cancel_timing_cats: Counter[str] = Counter()
    cancel_waves: dict[str, dict] = {}
    for r in cancelled_rows:
        ct = float(r["cancelled_at"] if r["cancelled_at"] is not None else r["finished_at"])
        ts_str = _fmt_cst(ct) or "unknown"
        if ct < first_start:
            cat = "before_first_start"
        elif any(s <= ct <= f for s, f, _, _ in started_intervals):
            cat = "overlapping_active_execution"
        elif ct <= last_finish:
            cat = "idle_gap_between_batches"
        else:
            cat = "after_all_finished"
        cancel_timing_cats[cat] += 1
        w = cancel_waves.setdefault(ts_str, {"timestamp_cst": ts_str, "category": cat, "count": 0})
        w["count"] += 1

    assert sum(cancel_timing_cats.values()) == len(cancelled_rows)

    done_start = sorted(r["started_at"] for r in done_rows if r["started_at"] is not None)
    done_fin = sorted(r["finished_at"] for r in done_rows if r["finished_at"] is not None)
    fail_start = sorted(r["started_at"] for r in failed_rows if r["started_at"] is not None)
    fail_fin = sorted(r["finished_at"] for r in failed_rows if r["finished_at"] is not None)
    canc_fin = sorted(r["finished_at"] for r in cancelled_rows if r["finished_at"] is not None)
    unstarted_canc = sum(1 for r in cancelled_rows if r["started_at"] is None)

    p10_runs = int(v20_summary["p10_runs"])
    p10b_runs = int(v20_summary["p10b_runs"])
    tot_runs = int(v20_summary["total_runs_reverified"])
    assert p10_runs + p10b_runs == tot_runs
    p10_base_runs = 40
    p10b_base_runs = 200
    base_runs = p10_base_runs + p10b_base_runs
    pressure_runs = tot_runs - base_runs

    manifest = {
        "schema_version": "v23.0",
        "purpose": "Complete provenance accounting of all 69 scheduleurm task records submitted for the Paris Boulevard Saint-Germain / Rue Danton pressure-controller movement-definition sensitivity runs.",
        "source_state_dir": str(STATE_DIR),
        "source_summary_json": str(V20_SUMMARY.relative_to(REPO_ROOT).as_posix()),
        "task_id_range": [ordered_ids[0], ordered_ids[-1]],
        "counts": {
            "total_records": len(rows),
            "done": len(done_rows),
            "done_p10_batches": done_p10,
            "done_p10b_batches": done_p10b,
            "failed": len(failed_rows),
            "cancelled": len(cancelled_rows),
            "cancelled_unstarted": unstarted_canc,
            "cancelled_timing_breakdown": dict(sorted(cancel_timing_cats.items())),
            "cancelled_waves": [cancel_waves[k] for k in sorted(cancel_waves)],
            "status_counts": status_counts,
            "status_by_node": node_status_counts,
        },
        "timing_windows_cst": {
            "first_any_task_started_cst": _fmt_cst(first_start),
            "last_any_task_finished_cst": _fmt_cst(last_finish),
            "done_started_min_cst": _fmt_cst(done_start[0]) if done_start else None,
            "done_finished_min_cst": _fmt_cst(done_fin[0]) if done_fin else None,
            "done_finished_max_cst": _fmt_cst(done_fin[-1]) if done_fin else None,
            "failed_started_min_cst": _fmt_cst(fail_start[0]) if fail_start else None,
            "failed_finished_max_cst": _fmt_cst(fail_fin[-1]) if fail_fin else None,
            "cancelled_finished_min_cst": _fmt_cst(canc_fin[0]) if canc_fin else None,
            "cancelled_finished_max_cst": _fmt_cst(canc_fin[-1]) if canc_fin else None,
        },
        "summary_json_derived_totals": {
            "p10_360s_runs": p10_runs,
            "p10_360s_breakdown": f"{p10_base_runs} fixed-timing baselines (20 seeds x 2 bypass) + {p10_runs - p10_base_runs} pressure runs (4 arms x 20 seeds x 2 bypass)",
            "p10b_static_runs": p10b_runs,
            "p10b_static_breakdown": f"{p10b_base_runs} fixed-timing baselines (100 events x 2 bypass) + {p10b_runs - p10b_base_runs} pressure runs (2 arms x 100 events x 2 bypass)",
            "total_completed_sumo_runs": tot_runs,
            "total_fixed_timing_baseline_runs": base_runs,
            "total_pressure_runs": pressure_runs,
            "summary_teleports_total": int(v20_summary["teleports_total"]),
            "summary_collision_steps_total": int(v20_summary["collisions_total_p10"]) + int(v20_summary["collisions_total_p10b"]),
            "summary_safety_violations_total": int(v20_summary["safety_violations_total"]),
        },
        "provenance_notes": {
            "done_batches": (
                f"{len(done_rows)} completed batches on gpu1 ({done_p10} p10 + {done_p10b} p10b; started "
                f"{_fmt_cst(done_start[0])}, finished {_fmt_cst(done_fin[0])} to {_fmt_cst(done_fin[-1])}) were ingested "
                f"exclusively by the summary merger (`v20_paris_danton_fix_summary.json`), covering all {base_runs} "
                f"fixed-timing baselines and {pressure_runs} pressure runs."
            ),
            "cancelled_batches": (
                f"{len(cancelled_rows)} unstarted duplicate/requeued tasks ({unstarted_canc}/{len(cancelled_rows)} never started) "
                f"were cancelled prior to final completion across four waves: {cancel_timing_cats['before_first_start']} before "
                f"the first task started ({_fmt_cst(first_start)}), {cancel_timing_cats['idle_gap_between_batches']} during idle "
                f"gaps between batches, and {cancel_timing_cats['overlapping_active_execution']} overlapping active execution."
            ),
            "failed_batches": (
                f"{len(failed_rows)} p10b dispatch attempts on gpu2 ({_fmt_cst(fail_start[0])} to {_fmt_cst(fail_fin[-1])}, "
                "after the earlier gpu1 p10 batches had already finished) recorded status=failed in the scheduler queue; "
                "the merger read exclusively from the gpu1 completed-batch output directory (`v20_gpu1_r1`), and unarchived "
                "host failure internals on gpu2 are not asserted by this queue manifest."
            ),
        },
        "tasks": rows,
    }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUT_PATH} ({len(rows)} tasks: {status_counts}, cancel_cats={dict(cancel_timing_cats)})")


if __name__ == "__main__":
    main()

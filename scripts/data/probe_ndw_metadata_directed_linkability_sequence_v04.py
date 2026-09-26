#!/usr/bin/env python3
"""Prospective NDW metadata-only slot with a shared static VILD archive.

The v0.3 event selection and directed topology rules are unchanged. Dynamic
source times must also refer to the planned UTC slot, not merely each other.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.data import (  # noqa: E402
    probe_ndw_metadata_directed_linkability_sequence_v03 as previous,
)

v02 = previous.v02
DEFAULT_CONFIG = (
    ROOT / "configs" / "observations" / "ndw_metadata_directed_linkability_sequence_v0.4.json"
)


def load_config(path: Path) -> dict[str, Any]:
    """Apply only the prospective changes to the unchanged v0.3 science contract."""
    revision = json.loads(path.read_text(encoding="utf-8"))
    base = json.loads((path.parent / revision["base_config"]).read_text(encoding="utf-8"))
    base["schema_version"] = revision["schema_version"]
    base["probe_id"] = revision["probe_id"]
    base["execution_policy"]["required_server_acknowledgement"] = revision[
        "required_server_acknowledgement"
    ]
    base["snapshot_sequence"]["sequence_id"] = revision["sequence_id"]
    base["snapshot_sequence"]["slots"] = revision["slots"]
    base["slot_asof"] = {
        "maximum_absolute_dynamic_product_offset_from_slot_seconds": revision[
            "maximum_absolute_dynamic_product_offset_from_slot_seconds"
        ]
    }
    previous._validate_sequence_config(base)
    previous._frozen_vild_contract(base["feeds"]["vild_topology"])
    maximum = float(
        base["slot_asof"]["maximum_absolute_dynamic_product_offset_from_slot_seconds"]
    )
    if maximum != 300.0:
        raise ValueError("the prospective dynamic-product offset must be 300 seconds")
    return base


def _slot_asof_alignment(
    config: dict[str, Any], slot_id: str, timestamps: dict[str, str]
) -> dict[str, Any]:
    slot = next(
        item for item in config["snapshot_sequence"]["slots"] if item["slot_id"] == slot_id
    )
    scheduled = v02._parse_utc(slot["scheduled_at_utc"])
    maximum = float(
        config["slot_asof"]["maximum_absolute_dynamic_product_offset_from_slot_seconds"]
    )
    parsed = {name: v02._parse_utc(value) for name, value in timestamps.items()}
    offsets = {
        name: (value - scheduled).total_seconds() for name, value in parsed.items()
    }
    return {
        "aligned": all(abs(offset) <= maximum for offset in offsets.values()),
        "scheduled_at_utc": scheduled.isoformat(),
        "maximum_absolute_offset_seconds": maximum,
        "source_timestamps_utc": {
            name: value.isoformat() for name, value in parsed.items()
        },
        "product_offsets_seconds": offsets,
    }


def _run_resolved_schema_slot(
    config: dict[str, Any],
    temporary_dir: Path,
    log_handle: Any,
    prior_episode_keys: Sequence[dict[str, str]],
    slot_id: str,
    prefetched_vild_archive: Path,
) -> dict[str, Any]:
    receipts: list[dict[str, Any]] = []
    timeout = int(config["download"]["curl_timeout_seconds"])
    timestamps: dict[str, str] = {}

    current_feed = previous._feed(config, "current_measurement_sites")
    current_path = temporary_dir / current_feed["temporary_filename"]
    receipts.append(v02._curl_fetch(current_feed, current_path, timeout))
    current = v02._parse_current_candidates(
        current_path,
        config["current_candidate_semantics"],
        current_feed["schema_contract"],
    )
    current_candidates = current.pop("_candidates")
    timestamps["current_site_publication"] = current["publication_time_utc"]
    asof = _slot_asof_alignment(config, slot_id, timestamps)
    if not asof["aligned"]:
        return {
            "status": "TEMPORAL_ALIGNMENT_FAILURE",
            "feed_receipts": receipts,
            "current_site_product": current,
            "slot_asof_alignment": asof,
            "selected_event_episode_key": None,
        }
    v02._log(
        log_handle,
        "CURRENT_CANDIDATE_UNIVERSE_FIXED",
        candidate_count=len(current_candidates),
    )

    legacy_feed = previous._feed(config, "legacy_measurement_site_table")
    legacy_path = temporary_dir / legacy_feed["temporary_filename"]
    receipts.append(v02._curl_fetch(legacy_feed, legacy_path, timeout))
    legacy = previous._parse_legacy_site_table(legacy_path, set(current_candidates))

    vild_feed = previous._feed(config, "vild_topology")
    graph = previous._parse_vild_archive(prefetched_vild_archive, vild_feed)
    receipts.append({"role": "vild_topology", "source": "sequence_prefetch"})
    full_mapping = previous._build_full_candidate_mapping(
        current_candidates,
        current["publication_time_utc"],
        legacy,
        config["legacy_alertc_mapping"],
        tuple(graph["table_identity"]),
    )
    usable = full_mapping.pop("_usable_candidates")
    v02._log(
        log_handle,
        "FULL_ALERTC_CANDIDATE_MAPPING_FIXED",
        current_candidate_count=len(current_candidates),
        usable_candidate_count=len(usable),
    )
    common = {
        "feed_receipts": receipts,
        "current_site_product": current,
        "legacy_full_alertc_candidate_mapping": full_mapping,
        "vild_topology": {key: value for key, value in graph.items() if key != "_nodes"},
        "slot_asof_alignment": asof,
        "measurement_clock": None,
        "temporal_alignment": None,
        "event_product": None,
        "eligible_event_count": 0,
        "selected_event": None,
        "selected_event_episode_key": None,
        "directed_linkage": None,
    }
    if len(usable) < int(config["directed_linkage"]["required_site_count"]):
        return {
            **common,
            "status": "FULL_ALERTC_CANDIDATE_MAPPING_HAS_FEWER_THAN_TWO_USABLE_SITES",
        }
    if v02._parse_utc(full_mapping["source_product"]["publication_time_utc"]) > v02._parse_utc(
        current["publication_time_utc"]
    ):
        return {
            **common,
            "status": "TEMPORAL_ALIGNMENT_FAILURE",
            "temporal_alignment": {
                "aligned": False,
                "legacy_product_not_after_current_site_product": False,
            },
        }

    measurement_feed = previous._feed(config, "current_measurement_clock_only")
    measurement_path = temporary_dir / measurement_feed["temporary_filename"]
    receipts.append(v02._curl_fetch(measurement_feed, measurement_path, timeout))
    clock = v02._parse_measurement_clock(
        measurement_path, measurement_feed["schema_contract"]
    )
    common["measurement_clock"] = clock
    timestamps.update(
        {
            "minimum_measurement_time": clock["minimum_measurement_time_utc"],
            "maximum_measurement_time": clock["maximum_measurement_time_utc"],
            "measurement_publication": clock["publication_time_utc"],
        }
    )
    common["slot_asof_alignment"] = _slot_asof_alignment(config, slot_id, timestamps)
    if not common["slot_asof_alignment"]["aligned"]:
        return {**common, "status": "TEMPORAL_ALIGNMENT_FAILURE"}
    if clock["measurement_time_spread_seconds"] > float(
        config["temporal_alignment"]["maximum_measurement_product_clock_spread_seconds"]
    ):
        return {**common, "status": "TEMPORAL_ALIGNMENT_FAILURE"}
    temporal = v02._dynamic_clock_alignment(
        current["publication_time_utc"],
        full_mapping["source_product"]["publication_time_utc"],
        clock,
        config["temporal_alignment"],
    )
    common["temporal_alignment"] = temporal
    if not temporal["aligned"]:
        return {**common, "status": "TEMPORAL_ALIGNMENT_FAILURE"}

    event_feed = previous._feed(config, "current_events")
    event_path = temporary_dir / event_feed["temporary_filename"]
    receipts.append(v02._curl_fetch(event_feed, event_path, timeout))
    events = previous._parse_events(event_path, event_feed["schema_contract"])
    event_records = events.pop("_records")
    common["event_product"] = events
    timestamps["event_publication"] = events["publication_time_utc"]
    common["slot_asof_alignment"] = _slot_asof_alignment(config, slot_id, timestamps)
    if not common["slot_asof_alignment"]["aligned"]:
        return {**common, "status": "TEMPORAL_ALIGNMENT_FAILURE"}
    event_alignment = v02._event_publication_alignment(
        events["publication_time_utc"],
        clock["maximum_measurement_time_utc"],
        config["temporal_alignment"],
    )
    common["event_publication_alignment"] = event_alignment
    if not event_alignment["aligned"]:
        return {**common, "status": "TEMPORAL_ALIGNMENT_FAILURE"}
    selection = previous._select_event_then_deduplicate(
        event_records,
        v02._parse_utc(clock["minimum_measurement_time_utc"]),
        v02._parse_utc(clock["maximum_measurement_time_utc"]),
        config["event_selection"],
        config["snapshot_sequence"],
        prior_episode_keys,
    )
    common.update(
        {
            "eligible_event_count": selection["eligible_event_count"],
            "selected_event": selection["selected_event"],
            "selected_event_episode_key": selection["selected_event_episode_key"],
            "selected_event_is_prior_episode": selection["selected_event_is_prior_episode"],
        }
    )
    if selection["status"] != "EVENT_SELECTED":
        return {**common, "status": selection["status"]}
    linkage = previous._select_directed_site_pair(
        selection["selected_event"],
        usable.values(),
        graph,
        config["event_alertc_reference"],
        config["directed_linkage"],
    )
    return {**common, "status": linkage["status"], "directed_linkage": linkage}


def run_probe(
    config: dict[str, Any],
    output_dir: Path,
    source_commit: str,
    server_execution_ack: str,
    slot_id: str,
    prefetched_vild_archive: Path,
    prior_summaries: Sequence[dict[str, Any]] = (),
    *,
    observed_at: datetime | None = None,
) -> dict[str, Any]:
    v02._require_server_execution(config, server_execution_ack)
    observed_at = observed_at or datetime.now(timezone.utc)
    if observed_at.tzinfo is None:
        raise ValueError("observed_at must be timezone-aware")
    observed_at = observed_at.astimezone(timezone.utc)
    prior_episode_keys = previous._validate_prior_summaries(config, slot_id, prior_summaries)
    output_dir.mkdir(parents=True, exist_ok=False)
    summary_path = output_dir / "run-summary.json"
    log_path = output_dir / "run.log"
    result = previous._base_result(config, source_commit, slot_id, observed_at)
    with log_path.open("x", encoding="utf-8", newline="\n") as log_handle:
        v02._log(log_handle, "RUN_STARTED", probe_id=config["probe_id"], slot_id=slot_id)
        try:
            previous._frozen_vild_contract(config["feeds"]["vild_topology"])
            slot_window = previous._slot_window_status(config, slot_id, observed_at)
            result["slot_window"] = slot_window
            if slot_window["status"] == "SLOT_NOT_OPEN":
                result["status"] = "SLOT_NOT_OPEN"
            elif slot_window["status"] == "PLANNED_SLOT_MISSED":
                result["status"] = "PLANNED_SLOT_MISSED"
            elif not prefetched_vild_archive.is_file():
                raise FileNotFoundError("sequence-prefetched VILD archive is absent")
            else:
                with tempfile.TemporaryDirectory(prefix="ndw_metadata_v04_") as temporary:
                    result.update(
                        _run_resolved_schema_slot(
                            config,
                            Path(temporary),
                            log_handle,
                            prior_episode_keys,
                            slot_id,
                            prefetched_vild_archive,
                        )
                    )
        except previous.VildSchemaPreflightRequired as exc:
            result.update(
                {
                    "status": "VILD_SCHEMA_PREFLIGHT_REQUIRED",
                    "feed_receipts": [],
                    "required_preflight_observations": exc.required_observations,
                    "error": str(exc),
                }
            )
        except Exception as exc:
            result.update(
                {
                    "status": "TECHNICAL_FAILURE",
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                }
            )
        result["traffic_values_read"] = False
        result["claim_boundary"] = config["claim_boundary"]
        v02._write_json(summary_path, result)
        v02._log(log_handle, "FINAL", status=result["status"])
    return result


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run one prospective NDW metadata-only slot.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--server-execution-ack", required=True)
    parser.add_argument("--slot-id", required=True)
    parser.add_argument("--prefetched-vild-archive", type=Path, required=True)
    parser.add_argument("--prior-summary", type=Path, action="append", default=[])
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(sys.argv[1:] if argv is None else argv)
    try:
        raw_config = json.loads(args.config.read_text(encoding="utf-8"))
        config = load_config(args.config) if "base_config" in raw_config else raw_config
        prior = [json.loads(path.read_text(encoding="utf-8")) for path in args.prior_summary]
        result = run_probe(
            config,
            args.output_dir,
            args.source_commit,
            args.server_execution_ack,
            args.slot_id,
            args.prefetched_vild_archive,
            prior,
        )
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as exc:
        print(v02._compact_json({"status": "TECHNICAL_FAILURE", "error": str(exc)}))
        return 2
    print(v02._compact_json({"status": result["status"], "output_dir": str(args.output_dir)}))
    return 2 if result["status"] in set(config["decision_rule"]["technical_statuses"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())

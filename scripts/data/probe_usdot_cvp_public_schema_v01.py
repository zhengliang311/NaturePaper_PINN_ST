from __future__ import annotations

import argparse
import ast
import json
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DEFAULT_CONFIG = Path("configs/observations/usdot_cvp_public_schema_probe_v0.1.json")
BASE = "https://data.transportation.gov"
USER_AGENT = "cascade-pinn-usdot-schema-probe/0.1"


def _get_json(url: str, timeout_seconds: float) -> Any:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
        content_type = response.headers.get_content_type()
        if content_type != "application/json":
            raise ValueError(f"expected application/json from {url}, got {content_type}")
        return json.load(response)


def _soda_url(dataset_id: str, **parameters: str) -> str:
    return f"{BASE}/resource/{dataset_id}.json?{urllib.parse.urlencode(parameters)}"


def _column_snapshot(metadata: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "position": column.get("position"),
            "field_name": column.get("fieldName"),
            "name": column.get("name"),
            "data_type": column.get("dataTypeName"),
            "description": column.get("description", ""),
        }
        for column in sorted(metadata.get("columns", []), key=lambda item: item["position"])
    ]


def _license_snapshot(metadata: dict[str, Any]) -> dict[str, Any]:
    common_core = metadata.get("metadata", {}).get("custom_fields", {}).get("Common Core", {})
    license_record = metadata.get("license") or {}
    return {
        "license_id": metadata.get("licenseId"),
        "license_name": license_record.get("name"),
        "terms_link": license_record.get("termsLink"),
        "common_core_license": common_core.get("License"),
        "public_access_level": common_core.get("Public Access Level"),
        "rights": metadata.get("rights", []),
        "requires_manual_terms_review": (
            metadata.get("licenseId") == "SEE_TERMS_OF_USE"
            or not license_record.get("termsLink")
        ),
    }


def _attachments(metadata: dict[str, Any]) -> list[dict[str, str]]:
    return [
        {
            "name": item.get("name") or item.get("filename"),
            "asset_id": item.get("assetId"),
            "url": f"{BASE}/api/views/{metadata['id']}/files/{item.get('assetId')}?download=true",
        }
        for item in metadata.get("metadata", {}).get("attachments", [])
    ]


def _aggregate_snapshot(dataset: dict[str, Any], timeout_seconds: float) -> dict[str, Any]:
    dataset_id = dataset["id"]
    time_field = dataset.get("time_field")
    selections = ["count(*) as row_count"]
    if time_field:
        selections.extend([f"min({time_field}) as time_min", f"max({time_field}) as time_max"])
    if dataset["family"] == "EVENT":
        selections.extend(
            [
                "count(bsmlist) as bsm_non_null",
                "count(maplist) as map_non_null",
                "count(spatlist) as spat_non_null",
                "count(timlist) as tim_non_null",
            ]
        )
    rows = _get_json(
        _soda_url(dataset_id, **{"$select": ",".join(selections)}), timeout_seconds
    )
    if len(rows) != 1:
        raise ValueError(f"aggregate query for {dataset_id} returned {len(rows)} rows")
    result = dict(rows[0])

    rsu_field = dataset.get("rsu_field")
    if rsu_field:
        result["rsu_counts"] = _get_json(
            _soda_url(
                dataset_id,
                **{
                    "$select": f"{rsu_field},count(*) as row_count",
                    "$group": rsu_field,
                    "$order": rsu_field,
                },
            ),
            timeout_seconds,
        )
    intersection_field = dataset.get("intersection_field")
    if intersection_field:
        result["intersection_counts"] = _get_json(
            _soda_url(
                dataset_id,
                **{
                    "$select": f"{intersection_field},count(*) as row_count",
                    "$group": intersection_field,
                    "$order": intersection_field,
                },
            ),
            timeout_seconds,
        )
    return result


def _shape(value: Any) -> dict[str, Any]:
    record: dict[str, Any] = {"root_type": type(value).__name__}
    if isinstance(value, list):
        record["item_count"] = len(value)
        record["first_item_type"] = type(value[0]).__name__ if value else None
        if value and isinstance(value[0], dict):
            record["first_item_keys"] = sorted(value[0])
    elif isinstance(value, dict):
        record["keys"] = sorted(value)
    return record


def _parse_nested_field(
    dataset_id: str, field_name: str, timeout_seconds: float
) -> dict[str, Any]:
    rows = _get_json(
        _soda_url(
            dataset_id,
            **{
                "$select": field_name,
                "$where": f"{field_name} is not null",
                "$order": ":id",
                "$limit": "1",
            },
        ),
        timeout_seconds,
    )
    if not rows:
        return {"field_name": field_name, "status": "NO_NON_NULL_SAMPLE"}
    raw = rows[0][field_name]
    if not isinstance(raw, str):
        return {
            "field_name": field_name,
            "status": "NON_STRING_VALUE",
            "observed_type": type(raw).__name__,
        }
    parsers: dict[str, dict[str, Any]] = {}
    parsed_values: dict[str, Any] = {}
    for parser_name, parser in (("strict_json", json.loads), ("python_literal", ast.literal_eval)):
        try:
            parsed_values[parser_name] = parser(raw)
            parsers[parser_name] = {"parsed": True}
        except (SyntaxError, ValueError, TypeError, json.JSONDecodeError) as exc:
            parsers[parser_name] = {"parsed": False, "error_type": type(exc).__name__}
    successful = [name for name, result in parsers.items() if result["parsed"]]
    result = {
        "field_name": field_name,
        "status": "PARSED" if successful else "UNPARSEABLE_SAMPLE",
        "parsers": parsers,
    }
    if successful:
        result["shape"] = _shape(parsed_values[successful[0]])
    return result


def _parse_utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _tampa_linkage(
    dataset_results: dict[str, dict[str, Any]], map_candidates: list[dict[str, Any]]
) -> dict[str, Any]:
    families = ("BSM", "TIM", "SPAT")
    starts = {
        family: _parse_utc(dataset_results[family]["aggregate"]["time_min"])
        for family in families
    }
    ends = {
        family: _parse_utc(dataset_results[family]["aggregate"]["time_max"])
        for family in families
    }
    overlap_start = max(starts.values())
    overlap_end = min(ends.values())
    positive_duration_envelope = overlap_start < overlap_end

    rsu_sets = {
        family: {
            row["metadata_rsuid"]
            for row in dataset_results[family]["aggregate"].get("rsu_counts", [])
        }
        for family in families
    }
    common_rsus = sorted(set.intersection(*(rsu_sets[family] for family in families)))
    public_map_sample = bool(map_candidates)
    necessary_conditions_present = (
        positive_duration_envelope and bool(common_rsus) and public_map_sample
    )
    return {
        "positive_duration_common_utc_envelope_exists": positive_duration_envelope,
        "candidate_overlap_start_utc": overlap_start.isoformat(),
        "candidate_overlap_end_utc": overlap_end.isoformat(),
        "globally_common_rsu_ids": common_rsus,
        "public_tampa_map_sample_found": public_map_sample,
        "necessary_conditions_present": necessary_conditions_present,
        "same_rsu_same_time_cooccurrence_established": False,
        "interpretation": (
            "Time-envelope and global-RSU overlap are necessary screens only; even when both "
            "are present, a separate joint RSU-by-time query is required."
        ),
        "failed_necessary_conditions": [
            reason
            for condition, reason in (
                (
                    positive_duration_envelope,
                    "no positive-duration common BSM-TIM-SPaT UTC envelope",
                ),
                (bool(common_rsus), "no RSU identifier shared by BSM, TIM and SPaT"),
                (
                    public_map_sample,
                    "no public Tampa MAP-message dataset found in the catalog query",
                ),
            )
            if not condition
        ],
    }


def _event_evidence(
    metadata: dict[str, Any], required_groups: dict[str, list[str]]
) -> dict[str, Any]:
    fields = {column.get("fieldName") for column in metadata.get("columns", [])}
    groups = {
        group: {
            "present": sorted(fields.intersection(candidates)),
            "satisfied": bool(fields.intersection(candidates)),
        }
        for group, candidates in required_groups.items()
    }
    return {
        "requirements": groups,
        "all_exact_evidence_groups_present": all(item["satisfied"] for item in groups.values()),
    }


def _tampa_map_candidates(catalog: dict[str, Any]) -> list[dict[str, Any]]:
    candidates = []
    for item in catalog.get("results", []):
        resource = item.get("resource", {})
        name = resource.get("name", "")
        if (
            resource.get("type") == "dataset"
            and "tampa" in name.lower()
            and re.search(r"\bMAP\b", name) is not None
        ):
            candidates.append(
                {
                    "id": resource.get("id"),
                    "name": name,
                    "type": resource.get("type"),
                    "permalink": item.get("permalink"),
                }
            )
    return candidates


def run_probe(config: dict[str, Any], timeout_seconds: float) -> dict[str, Any]:
    dataset_results: dict[str, dict[str, Any]] = {}
    metadata_by_family: dict[str, dict[str, Any]] = {}
    for dataset in config["datasets"]:
        metadata_url = f"{BASE}/api/views/{dataset['id']}"
        metadata = _get_json(metadata_url, timeout_seconds)
        if metadata.get("name") != dataset["expected_name"]:
            raise ValueError(
                f"{dataset['id']} name changed: {metadata.get('name')!r} != "
                f"{dataset['expected_name']!r}"
            )
        family = dataset["family"]
        metadata_by_family[family] = metadata
        dataset_results[family] = {
            "id": dataset["id"],
            "site": dataset["site"],
            "name": metadata.get("name"),
            "metadata_url": metadata_url,
            "publication_stage": metadata.get("publicationStage"),
            "asset_type": metadata.get("assetType"),
            "license": _license_snapshot(metadata),
            "attachments": _attachments(metadata),
            "columns": _column_snapshot(metadata),
            "aggregate": _aggregate_snapshot(dataset, timeout_seconds),
            "nested_field_samples": [
                _parse_nested_field(dataset["id"], field, timeout_seconds)
                for field in dataset.get("nested_fields", [])
            ],
        }

    catalog = _get_json(config["catalog_query"], timeout_seconds)
    map_candidates = _tampa_map_candidates(catalog)
    linkage = _tampa_linkage(dataset_results, map_candidates)
    event_evidence = _event_evidence(
        metadata_by_family["EVENT"], config["nyc_event_exact_evidence_requirements"]
    )
    any_screen_requires_review = (
        linkage["necessary_conditions_present"]
        or event_evidence["all_exact_evidence_groups_present"]
    )
    return {
        "schema_version": config["schema_version"],
        "probe_id": config["probe_id"],
        "observed_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": (
            "SCHEMA_ACCESSIBLE_SEPARATE_SCREEN_REQUIRES_MANUAL_REVIEW"
            if any_screen_requires_review
            else "SCHEMA_ACCESSIBLE_BUT_NO_LINKABLE_EVENT_NETWORK_CHAIN"
        ),
        "official_story": config["official_story"],
        "datasets": dataset_results,
        "catalog_query": {
            "url": config["catalog_query"],
            "result_count": catalog.get("resultSetSize"),
            "tampa_map_candidates": map_candidates,
        },
        "tampa_public_sample_linkage": linkage,
        "nyc_event_exact_evidence": event_evidence,
        "cross_city_event_network_chain_established": False,
        "interpretation_boundary": (
            "Tampa message coverage and New York City EVENT fields are separate feasibility "
            "screens and cannot be combined into one event-network chain. Column presence does "
            "not establish field semantics, non-missingness or independence. This probe does not "
            "assign a city role, establish an incident or cascade endpoint, pass G1/G2, or inspect "
            "model performance."
        ),
    }


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Probe the public USDOT CV Pilot schemas without retaining row-level payloads."
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--timeout-seconds", type=float, default=30.0)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(sys.argv[1:] if argv is None else argv)
    config = json.loads(args.config.read_text(encoding="utf-8"))
    try:
        result = run_probe(config, args.timeout_seconds)
        exit_code = 0
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        result = {
            "schema_version": config.get("schema_version"),
            "probe_id": config.get("probe_id"),
            "observed_at_utc": datetime.now(timezone.utc).isoformat(),
            "status": "TECHNICAL_INVALIDITY",
            "error_type": type(exc).__name__,
            "error": str(exc),
        }
        exit_code = 2
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps({"status": result["status"], "output": str(args.output)}))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())

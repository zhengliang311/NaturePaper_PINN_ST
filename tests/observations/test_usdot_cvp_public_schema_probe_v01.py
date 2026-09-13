from __future__ import annotations

import importlib.util
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "data" / "probe_usdot_cvp_public_schema_v01.py"
CONFIG = ROOT / "configs" / "observations" / "usdot_cvp_public_schema_probe_v0.1.json"
SPEC = importlib.util.spec_from_file_location("usdot_cvp_schema_probe", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
probe = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(probe)


def _dataset_result(start: str, end: str, rsus: list[str]) -> dict:
    return {
        "aggregate": {
            "time_min": start,
            "time_max": end,
            "rsu_counts": [
                {"metadata_rsuid": rsu, "row_count": "1"} for rsu in rsus
            ],
        }
    }


def test_config_fixes_four_official_assets_and_zero_outcome_decision() -> None:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    assert [item["id"] for item in config["datasets"]] == [
        "nm7w-nvbm",
        "in46-gmir",
        "xn7c-yu2n",
        "vxmm-9bi5",
    ]
    assert config["decision_rule"]["scientific_negative_is_a_valid_probe_result"] is True
    assert "hash" not in json.dumps(config).lower()


def test_tampa_linkage_rejects_disjoint_time_even_with_shared_rsu_and_map() -> None:
    results = {
        "BSM": _dataset_result("2021-03-19T00:00:00", "2021-03-19T01:00:00", ["r1"]),
        "TIM": _dataset_result("2021-03-16T05:00:00", "2021-03-16T06:00:00", ["r1"]),
        "SPAT": _dataset_result("2021-03-16T00:00:00", "2021-03-16T01:00:00", ["r1"]),
    }
    observed = probe._tampa_linkage(results, [{"id": "map"}])
    assert observed["positive_duration_common_utc_envelope_exists"] is False
    assert observed["necessary_conditions_present"] is False
    assert "no positive-duration common BSM-TIM-SPaT UTC envelope" in observed[
        "failed_necessary_conditions"
    ]


def test_tampa_linkage_requires_shared_rsu_and_map() -> None:
    results = {
        family: _dataset_result("2021-03-16T00:00:00", "2021-03-16T01:00:00", [rsu])
        for family, rsu in (("BSM", "r1"), ("TIM", "r2"), ("SPAT", "r3"))
    }
    observed = probe._tampa_linkage(results, [])
    assert observed["positive_duration_common_utc_envelope_exists"] is True
    assert observed["globally_common_rsu_ids"] == []
    assert observed["public_tampa_map_sample_found"] is False
    assert observed["necessary_conditions_present"] is False
    assert observed["same_rsu_same_time_cooccurrence_established"] is False


def test_zero_duration_boundary_is_not_a_common_observation_interval() -> None:
    results = {
        "BSM": _dataset_result("2021-03-16T00:00:00", "2021-03-16T01:00:00", ["r1"]),
        "TIM": _dataset_result("2021-03-16T01:00:00", "2021-03-16T02:00:00", ["r1"]),
        "SPAT": _dataset_result("2021-03-16T00:30:00", "2021-03-16T01:00:00", ["r1"]),
    }
    observed = probe._tampa_linkage(results, [{"id": "map"}])
    assert observed["positive_duration_common_utc_envelope_exists"] is False


def test_global_time_and_rsu_screens_never_claim_joint_cooccurrence() -> None:
    results = {
        family: _dataset_result("2021-03-16T00:00:00", "2021-03-16T01:00:00", ["r1"])
        for family in ("BSM", "TIM", "SPAT")
    }
    observed = probe._tampa_linkage(results, [{"id": "map"}])
    assert observed["necessary_conditions_present"] is True
    assert observed["same_rsu_same_time_cooccurrence_established"] is False


def test_event_evidence_requires_every_exact_semantic_group() -> None:
    metadata = {"columns": [{"fieldName": "event_time"}, {"fieldName": "event_latitude"}]}
    required = {
        "time": ["event_time"],
        "location": ["event_latitude"],
        "capacity": ["capacity_loss"],
    }
    observed = probe._event_evidence(metadata, required)
    assert observed["requirements"]["time"]["satisfied"] is True
    assert observed["requirements"]["capacity"]["satisfied"] is False
    assert observed["all_exact_evidence_groups_present"] is False


def test_shape_records_structure_without_values() -> None:
    observed = probe._shape([{"b": 2, "a": 1}])
    assert observed == {
        "root_type": "list",
        "item_count": 1,
        "first_item_type": "dict",
        "first_item_keys": ["a", "b"],
    }


def test_map_catalog_filter_does_not_mistake_a_speed_map_for_map_messages() -> None:
    catalog = {
        "results": [
            {
                "resource": {
                    "id": "visual",
                    "name": "Speed Map for Tampa CV Pilot Basic Safety Message (BSM)",
                    "type": "map",
                }
            },
            {
                "resource": {
                    "id": "messages",
                    "name": "Tampa CV Pilot MAP Message Sample",
                    "type": "dataset",
                },
                "permalink": "https://example.test/messages",
            },
        ]
    }
    observed = probe._tampa_map_candidates(catalog)
    assert [item["id"] for item in observed] == ["messages"]


def test_run_probe_never_combines_tampa_and_nyc_into_a_flagship_chain(monkeypatch) -> None:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    metadata_by_id = {}
    for dataset in config["datasets"]:
        columns = [
            {"position": index, "fieldName": field, "name": field, "dataTypeName": "text"}
            for index, field in enumerate(
                (
                    field
                    for candidates in config["nyc_event_exact_evidence_requirements"].values()
                    for field in candidates[:1]
                ),
                start=1,
            )
        ]
        metadata_by_id[dataset["id"]] = {
            "id": dataset["id"],
            "name": dataset["expected_name"],
            "columns": columns,
            "metadata": {},
        }

    def fake_get_json(url: str, timeout_seconds: float):
        del timeout_seconds
        for dataset_id, metadata in metadata_by_id.items():
            if url == f"{probe.BASE}/api/views/{dataset_id}":
                return metadata
        if url == config["catalog_query"]:
            return {"results": []}
        raise AssertionError(url)

    monkeypatch.setattr(probe, "_get_json", fake_get_json)
    monkeypatch.setattr(
        probe,
        "_aggregate_snapshot",
        lambda dataset, timeout: (
            {"row_count": "1"}
            if dataset["family"] == "EVENT"
            else {
                "row_count": "1",
                "time_min": "2021-03-16T00:00:00",
                "time_max": "2021-03-16T01:00:00",
                "rsu_counts": [{"metadata_rsuid": "r1", "row_count": "1"}],
            }
        ),
    )
    monkeypatch.setattr(probe, "_parse_nested_field", lambda *args: {"status": "PARSED"})
    observed = probe.run_probe(config, 1.0)
    assert observed["cross_city_event_network_chain_established"] is False

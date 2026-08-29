"""Deterministic, non-authorizing T2 v0.5 paired-campaign roster.

The roster is built only from the frozen demand/behaviour authority, its
ordered JSON projection, and pure-Python input renderers.  It imports neither
SUMO nor TraCI and cannot authorize a traffic step.  Runtime ``scenario_pair``
identity remains a separate pre-first-step server binding because it includes
observed initial-state evidence that is unavailable to this local generator.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import os
import re
import subprocess
import unicodedata
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .demand_v05 import (
    DEFAULT_AUTHORITY_PROJECTION_PATH,
    DEFAULT_CONTRACT_PATH,
    DEFAULT_STRUCTURAL_CONTRACT_PATH,
    FROZEN_AUTHORITY_PROJECTION_ARTIFACT_SHA256,
    FROZEN_AUTHORITY_PROJECTION_PAYLOAD_SHA256,
    FROZEN_CONTRACT_ARTIFACT_SHA256,
    FROZEN_STRUCTURAL_CONTRACT_ARTIFACT_SHA256,
    generate_demand_route_bundle,
    load_demand_v05_authority,
)
from .route_xml_v05 import render_route_xml_v05

SCHEMA_VERSION = "T2-PAIRED-CAMPAIGN-ROSTER-v0.5.0"
SOFTWARE_STATUS = "IMPLEMENTED_LOCAL_PURE_GENERATOR_NOT_CONTRACT_REFROZEN"
METHOD_ID = "T2_SUMO_PAIRED_STRUCTURAL_FALSIFICATION_V05"
EXECUTION_AUTHORIZED = False
MAX_MANIFEST_BYTES = 4_000_000

_ROOT = Path(__file__).resolve(strict=True).parents[3]
_CAMPAIGN_KEYS = ("smoke_75_minute", "frozen_structural_campaign")
_CAMPAIGN_SLUGS = {
    "smoke_75_minute": "smoke",
    "frozen_structural_campaign": "frozen",
}
_FACTOR_KEYS = {
    "smoke_75_minute": (
        "severity_profiles",
        "behaviours",
        "seeds",
        "demand_profile",
        "tls_plan",
    ),
    "frozen_structural_campaign": (
        "severity_profiles",
        "behaviours",
        "demand_profiles",
        "tls_plans",
        "seeds",
    ),
}
_COORDINATE_FIELD = {
    "severity_profiles": "severity_id",
    "behaviours": "behavior_id",
    "seeds": "seed",
    "demand_profile": "demand_profile_id",
    "demand_profiles": "demand_profile_id",
    "tls_plan": "tls_plan_id",
    "tls_plans": "tls_plan_id",
}
_SOURCE_PATHS = (
    ("package_initializer", "src/cascade_pinn/__init__.py"),
    ("sumo_package_initializer", "src/cascade_pinn/sumo/__init__.py"),
    ("sumo_model_primitives", "src/cascade_pinn/sumo/model.py"),
    ("sumo_mapping_primitives", "src/cascade_pinn/sumo/mapping.py"),
    ("sumo_ledger_primitives", "src/cascade_pinn/sumo/ledger.py"),
    (
        "campaign_roster_generator",
        "src/cascade_pinn/sumo/campaign_manifest_v05.py",
    ),
    ("campaign_roster_cli", "scripts/sumo/generate_campaign_manifest_v05.py"),
    ("demand_generator", "src/cascade_pinn/sumo/demand_v05.py"),
    ("route_xml_renderer", "src/cascade_pinn/sumo/route_xml_v05.py"),
    (
        "behaviour_controller",
        "src/cascade_pinn/sumo/behaviour_controller_v05.py",
    ),
    ("event_schedule", "src/cascade_pinn/sumo/event_schedule.py"),
    ("paired_run_evidence", "src/cascade_pinn/sumo/run_evidence_v05.py"),
)
_GIT_BOUND_RELATIVE_PATHS = tuple(relative for _, relative in _SOURCE_PATHS) + (
    "configs/physics/t2_demand_behaviour_contract_v0.5.yaml",
    "configs/physics/t2_sumo_structural_contract.yaml",
    "configs/physics/t2_demand_authority_projection_v0.5.json",
)
_COMMIT_RE = re.compile(r"[0-9a-f]{40}", flags=re.ASCII)
_MAX_RETAINED_RUN_IDS = 264
_MAX_RUN_ID_CHARACTERS = 256


class CampaignManifestV05Error(ValueError):
    """Raised when authority, roster cardinality, or retained-run identity drifts."""


def canonical_json_bytes(value: object) -> bytes:
    """Return the contract-compatible canonical UTF-8/LF JSON representation."""

    try:
        text = json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
    except (RecursionError, TypeError, UnicodeError, ValueError) as error:
        raise CampaignManifestV05Error("manifest value is not finite JSON data") from error
    if unicodedata.normalize("NFC", text) != text:
        raise CampaignManifestV05Error("manifest JSON must already be Unicode NFC")
    return (text + "\n").encode("utf-8")


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _payload_sha256(value: object) -> str:
    return _sha256(canonical_json_bytes(value))


def _source_commit(value: object) -> str:
    if type(value) is not str or _COMMIT_RE.fullmatch(value) is None:
        raise CampaignManifestV05Error(
            "source_commit must be one lowercase 40-character Git commit ID"
        )
    return value


def _git_stdout(repository_root: Path, arguments: list[str]) -> bytes:
    git_environment = {
        key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")
    }
    git_environment["GIT_NO_REPLACE_OBJECTS"] = "1"
    try:
        completed = subprocess.run(
            [
                "git",
                "--no-replace-objects",
                "-c",
                "core.fsmonitor=false",
                "-c",
                "core.untrackedCache=false",
                "-C",
                str(repository_root),
                *arguments,
            ],
            check=False,
            capture_output=True,
            env=git_environment,
        )
    except OSError as error:
        raise CampaignManifestV05Error("Git is unavailable for source binding") from error
    if completed.returncode != 0:
        raise CampaignManifestV05Error(
            f"Git source-binding command failed: {' '.join(arguments[:2])}"
        )
    return completed.stdout


def verify_local_source_commit_binding(
    source_commit: str,
    *,
    repository_root: Path = _ROOT,
) -> str:
    """Prove that the bound bytes are tracked at an exact clean local HEAD.

    The pure roster generator intentionally accepts an external syntactic commit
    identifier for deterministic unit tests.  Authority-bearing CLI generation
    must call this preflight so the identifier cannot be detached from the exact
    source and authority bytes read from the working tree.
    """

    commit = _source_commit(source_commit)
    try:
        root = Path(repository_root).resolve(strict=True)
    except (OSError, RuntimeError) as error:
        raise CampaignManifestV05Error("repository_root must resolve exactly") from error
    if not root.is_dir():
        raise CampaignManifestV05Error("repository_root must be a directory")

    top_level_raw = _git_stdout(root, ["rev-parse", "--show-toplevel"])
    try:
        top_level = Path(top_level_raw.decode("utf-8", errors="strict").strip()).resolve(
            strict=True
        )
    except (OSError, RuntimeError, UnicodeError) as error:
        raise CampaignManifestV05Error("Git top-level path is invalid") from error
    if top_level != root:
        raise CampaignManifestV05Error("repository_root is not the exact Git top level")

    resolved_commit = _git_stdout(root, ["rev-parse", "--verify", f"{commit}^{{commit}}"])
    if resolved_commit.decode("ascii", errors="strict").strip() != commit:
        raise CampaignManifestV05Error("source_commit does not resolve to that exact commit")
    head = _git_stdout(root, ["rev-parse", "--verify", "HEAD^{commit}"])
    if head.decode("ascii", errors="strict").strip() != commit:
        raise CampaignManifestV05Error("source_commit is not the exact current HEAD")
    if _git_stdout(root, ["status", "--porcelain=v1", "--untracked-files=all"]):
        raise CampaignManifestV05Error("source-binding worktree must be clean")

    for relative in _GIT_BOUND_RELATIVE_PATHS:
        current_path = (root / relative).resolve(strict=True)
        try:
            current_path.relative_to(root)
        except ValueError as error:  # pragma: no cover - fixed module constants
            raise CampaignManifestV05Error("bound path escapes repository root") from error
        committed = _git_stdout(root, ["show", f"{commit}:{relative}"])
        if current_path.read_bytes() != committed:
            raise CampaignManifestV05Error(
                f"working bytes differ from source_commit for bound path: {relative}"
            )
    return commit


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise CampaignManifestV05Error(f"duplicate JSON object key: {key!r}")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise CampaignManifestV05Error(f"non-finite JSON constant is forbidden: {value}")


def _strict_json(raw: object, *, name: str, maximum: int) -> dict[str, Any]:
    if type(raw) is not bytes or not raw or len(raw) > maximum:
        raise CampaignManifestV05Error(f"{name} must be nonempty bounded exact bytes")
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw or not raw.endswith(b"\n"):
        raise CampaignManifestV05Error(f"{name} must be UTF-8, BOM-free, LF terminated")
    try:
        text = raw.decode("utf-8", errors="strict")
        value = json.loads(
            text,
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )
    except CampaignManifestV05Error:
        raise
    except (RecursionError, UnicodeDecodeError, ValueError) as error:
        raise CampaignManifestV05Error(f"{name} is not strict JSON") from error
    if type(value) is not dict or raw != canonical_json_bytes(value):
        raise CampaignManifestV05Error(f"{name} is not canonical JSON")
    return value


def _exact_keys(value: object, keys: Iterable[str], *, name: str) -> dict[str, Any]:
    expected = frozenset(keys)
    if type(value) is not dict or frozenset(value) != expected:
        actual = frozenset(value) if type(value) is dict else frozenset()
        raise CampaignManifestV05Error(
            f"{name} keys differ; missing={sorted(expected - actual)!r}, "
            f"extra={sorted(actual - expected)!r}"
        )
    return value


def _decode_ordered_projection(
    value: object,
    *,
    name: str,
    depth: int = 0,
) -> object:
    if depth > 64:
        raise CampaignManifestV05Error(f"{name} exceeds the projection depth limit")
    if type(value) is dict:
        wrapper = _exact_keys(value, ("ordered_pairs",), name=f"{name} wrapper")
        pairs = wrapper["ordered_pairs"]
        if type(pairs) is not list:
            raise CampaignManifestV05Error(f"{name} ordered_pairs must be an array")
        result: dict[str, object] = {}
        for index, pair in enumerate(pairs):
            if type(pair) is not list or len(pair) != 2 or type(pair[0]) is not str:
                raise CampaignManifestV05Error(f"{name} pair {index} is malformed")
            key = pair[0]
            if key in result:
                raise CampaignManifestV05Error(f"{name} repeats key {key!r}")
            result[key] = _decode_ordered_projection(
                pair[1],
                name=f"{name}.{key}",
                depth=depth + 1,
            )
        return result
    if type(value) is list:
        return [
            _decode_ordered_projection(
                child,
                name=f"{name}[{index}]",
                depth=depth + 1,
            )
            for index, child in enumerate(value)
        ]
    if value is None or type(value) in {bool, int, float, str}:
        return value
    raise CampaignManifestV05Error(f"{name} contains a forbidden value type")


def _ordered_authority() -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    """Load the frozen projection and preserve every YAML source-array/mapping order."""

    authority = load_demand_v05_authority(
        expected_contract_artifact_sha256=FROZEN_CONTRACT_ARTIFACT_SHA256
    )
    paths = (
        ("demand_behaviour_contract", DEFAULT_CONTRACT_PATH),
        ("structural_contract", DEFAULT_STRUCTURAL_CONTRACT_PATH),
        ("ordered_authority_projection", DEFAULT_AUTHORITY_PROJECTION_PATH),
    )
    authority_records: list[dict[str, Any]] = []
    raws: dict[str, bytes] = {}
    for order, (role, path) in enumerate(paths):
        resolved = Path(path).resolve(strict=True)
        raw = resolved.read_bytes()
        raws[role] = raw
        authority_records.append(
            {
                "artifact_order": order,
                "byte_count": len(raw),
                "relative_path": resolved.relative_to(_ROOT).as_posix(),
                "role": role,
                "sha256": _sha256(raw),
            }
        )
    expected_hashes = (
        FROZEN_CONTRACT_ARTIFACT_SHA256,
        FROZEN_STRUCTURAL_CONTRACT_ARTIFACT_SHA256,
        FROZEN_AUTHORITY_PROJECTION_ARTIFACT_SHA256,
    )
    if tuple(row["sha256"] for row in authority_records) != expected_hashes:
        raise CampaignManifestV05Error("one or more frozen authority artifact hashes drifted")

    projection = _strict_json(
        raws["ordered_authority_projection"],
        name="ordered authority projection",
        maximum=1_500_000,
    )
    _exact_keys(
        projection,
        (
            "demand_contract_artifact",
            "demand_contract_projection",
            "projection_algorithm_id",
            "projection_payload_sha256",
            "schema_version",
            "structural_contract_artifact",
            "structural_contract_projection",
        ),
        name="ordered authority projection",
    )
    supplied_projection_hash = projection["projection_payload_sha256"]
    projection_preimage = dict(projection)
    projection_preimage.pop("projection_payload_sha256")
    if (
        supplied_projection_hash != FROZEN_AUTHORITY_PROJECTION_PAYLOAD_SHA256
        or _payload_sha256(projection_preimage) != supplied_projection_hash
    ):
        raise CampaignManifestV05Error("ordered authority projection payload hash drifted")
    for key, expected_raw, expected_sha in (
        (
            "demand_contract_artifact",
            raws["demand_behaviour_contract"],
            FROZEN_CONTRACT_ARTIFACT_SHA256,
        ),
        (
            "structural_contract_artifact",
            raws["structural_contract"],
            FROZEN_STRUCTURAL_CONTRACT_ARTIFACT_SHA256,
        ),
    ):
        binding = _exact_keys(
            projection[key],
            ("byte_count", "sha256"),
            name=f"{key} binding",
        )
        if binding != {"byte_count": len(expected_raw), "sha256": expected_sha}:
            raise CampaignManifestV05Error(f"{key} does not bind its authority bytes")

    contract = _decode_ordered_projection(
        projection["demand_contract_projection"],
        name="demand contract projection",
    )
    structural = _decode_ordered_projection(
        projection["structural_contract_projection"],
        name="structural contract projection",
    )
    if type(contract) is not dict or type(structural) is not dict:
        raise CampaignManifestV05Error("decoded authority projections must be objects")
    if canonical_json_bytes(contract) != canonical_json_bytes(
        authority.contract
    ) or canonical_json_bytes(structural) != canonical_json_bytes(authority.structural_contract):
        raise CampaignManifestV05Error("ordered projection differs from validated authority")
    return contract, structural, authority_records


def _source_binding() -> dict[str, Any]:
    records: list[dict[str, Any]] = []
    for order, (role, relative_path) in enumerate(_SOURCE_PATHS):
        expected = (_ROOT / relative_path).resolve(strict=True)
        if expected.relative_to(_ROOT).as_posix() != relative_path:
            raise CampaignManifestV05Error("method source path escaped or changed spelling")
        raw = expected.read_bytes()
        records.append(
            {
                "byte_count": len(raw),
                "relative_path": relative_path,
                "role": role,
                "sha256": _sha256(raw),
                "source_order": order,
            }
        )
    preimage = {"method_id": METHOD_ID, "source_records": records}
    return {**preimage, "source_set_sha256": _payload_sha256(preimage)}


def _records_by_id(records: object, key: str, *, name: str) -> dict[str, dict[str, Any]]:
    if type(records) is not list:
        raise CampaignManifestV05Error(f"{name} must be an array")
    result: dict[str, dict[str, Any]] = {}
    for index, record in enumerate(records):
        if type(record) is not dict or type(record.get(key)) is not str:
            raise CampaignManifestV05Error(f"{name}[{index}] lacks exact {key}")
        record_id = record[key]
        if record_id in result:
            raise CampaignManifestV05Error(f"{name} repeats {record_id!r}")
        result[record_id] = record
    return result


def _catalogs(
    contract: dict[str, Any],
    structural: dict[str, Any],
) -> dict[str, Any]:
    behaviours = contract["behaviours"]
    selected = behaviours["common"]["selected_behaviour_ids"]
    behavior_records: list[dict[str, Any]] = []
    for behavior_id in selected:
        preimage = {
            "behavior_id": behavior_id,
            "common_authority": behaviours["common"],
            "selected_authority": behaviours[behavior_id],
        }
        behavior_records.append(
            {
                "behavior_id": behavior_id,
                "behavior_name": behaviours[behavior_id]["name"],
                "authority_sha256": _payload_sha256(preimage),
            }
        )

    severity_rows = _records_by_id(
        structural["event_contract"]["severity_profiles"],
        "severity_id",
        name="severity profiles",
    )
    event_records: list[dict[str, Any]] = []
    boundaries = [
        row["boundary_seconds"]
        for row in structural["event_contract"]["transition_execution"][
            "event_arm_boundary_templates"
        ]
    ]
    for severity_id, severity in severity_rows.items():
        preimage = {
            "adapter_id": structural["event_contract"]["closure_semantics"]["adapter_id"],
            "event_edge_id": structural["event_contract"]["event_edge"],
            "event_boundary_seconds": boundaries,
            "no_event_control": structural["event_contract"]["paired_no_event_control"],
            "severity_profile": severity,
            "simulation_clock": contract["simulation_clock"],
        }
        event_records.append(
            {
                "authority_sha256": _payload_sha256(preimage),
                "event_adapter_id": preimage["adapter_id"],
                "event_boundary_seconds": boundaries,
                "event_edge_id": preimage["event_edge_id"],
                "impaired_lane_ids": severity["impaired_lanes"],
                "severity_id": severity_id,
            }
        )

    tls = structural["tls_contract"]
    tls_records: list[dict[str, Any]] = []
    for plan in tls["plans"]:
        preimage = {
            "controlled_nodes": tls["controlled_nodes"],
            "cycle_seconds": tls["cycle_seconds"],
            "phase_sequence": tls["phase_sequence"],
            "selected_plan": plan,
        }
        tls_records.append(
            {
                "authority_sha256": _payload_sha256(preimage),
                "offsets_seconds": plan["offsets_seconds"],
                "tls_plan_id": plan["plan_id"],
            }
        )

    demanded: list[tuple[str, int]] = []
    for campaign_key in _CAMPAIGN_KEYS:
        factor = structural["campaign_design"][campaign_key]["factorial"]
        profiles = factor.get("demand_profiles", [factor.get("demand_profile")])
        for profile_id in profiles:
            for seed in factor["seeds"]:
                coordinate = (profile_id, seed)
                if coordinate not in demanded:
                    demanded.append(coordinate)
    demand_records: list[dict[str, Any]] = []
    for profile_id, seed in demanded:
        bundle = generate_demand_route_bundle(
            profile_id,
            seed,
            expected_contract_artifact_sha256=FROZEN_CONTRACT_ARTIFACT_SHA256,
        )
        bundle_raw = bundle.canonical_json_bytes()
        route = render_route_xml_v05(bundle_raw)
        preimage = {
            "demand_profile_id": profile_id,
            "demand_route_bundle_artifact_sha256": _sha256(bundle_raw),
            "demand_route_bundle_payload_sha256": (bundle.demand_route_bundle_sha256),
            "route_xml_sha256": route.route_xml_sha256,
            "seed": seed,
        }
        demand_records.append({**preimage, "input_sha256": _payload_sha256(preimage)})

    arm_records: list[dict[str, Any]] = []
    for arm_order, arm_id in enumerate(contract["paired_arm_identity"]["pair_members"]):
        arm_preimage = {
            "arm_id": arm_id,
            "arm_order": arm_order,
            "only_exogenous_pair_difference": contract["paired_arm_identity"][
                "only_exogenous_pair_difference"
            ],
            "paired_no_event_control": (
                structural["event_contract"]["paired_no_event_control"]
                if arm_id == "NO_EVENT"
                else None
            ),
        }
        arm_records.append({**arm_preimage, "authority_sha256": _payload_sha256(arm_preimage)})

    preimage = {
        "arms": arm_records,
        "behaviors": behavior_records,
        "demands": demand_records,
        "events": event_records,
        "tls_plans": tls_records,
    }
    return {**preimage, "input_catalog_sha256": _payload_sha256(preimage)}


def _factor_levels(factorial: dict[str, Any], factor_keys: tuple[str, ...]) -> list[list[Any]]:
    levels: list[list[Any]] = []
    for key in factor_keys:
        value = factorial[key]
        normalized = value if type(value) is list else [value]
        if not normalized:
            raise CampaignManifestV05Error(f"campaign factor {key} is empty")
        if len({json.dumps(item, sort_keys=True) for item in normalized}) != len(normalized):
            raise CampaignManifestV05Error(f"campaign factor {key} contains duplicates")
        levels.append(normalized)
    return levels


def _catalog_index(catalogs: dict[str, Any], key: str, id_fields: tuple[str, ...]) -> dict:
    result: dict[object, dict[str, Any]] = {}
    for record in catalogs[key]:
        identity: object = tuple(record[field] for field in id_fields)
        if len(id_fields) == 1:
            identity = identity[0]
        if identity in result:
            raise CampaignManifestV05Error(f"input catalog {key} repeats {identity!r}")
        result[identity] = record
    return result


def _campaign_record(
    *,
    campaign_key: str,
    campaign_order: int,
    specification: dict[str, Any],
    authority_set_sha256: str,
    source_commit: str,
    source_set_sha256: str,
    catalogs: dict[str, Any],
) -> dict[str, Any]:
    factorial = specification["factorial"]
    factor_keys = _FACTOR_KEYS[campaign_key]
    if tuple(factorial) != factor_keys:
        raise CampaignManifestV05Error(
            f"{campaign_key} factor order differs from the ordered authority projection"
        )
    levels = _factor_levels(factorial, factor_keys)
    campaign_id = f"T2_V05_{campaign_key.upper()}"
    behavior_index = _catalog_index(catalogs, "behaviors", ("behavior_id",))
    event_index = _catalog_index(catalogs, "events", ("severity_id",))
    demand_index = _catalog_index(
        catalogs,
        "demands",
        ("demand_profile_id", "seed"),
    )
    tls_index = _catalog_index(catalogs, "tls_plans", ("tls_plan_id",))
    arm_records = catalogs["arms"]
    pair_records: list[dict[str, Any]] = []
    seen_pair_inputs: set[str] = set()
    seen_pair_ids: set[str] = set()
    seen_run_ids: set[str] = set()
    run_order = 0

    for pair_order, values in enumerate(itertools.product(*levels)):
        coordinates = {
            _COORDINATE_FIELD[factor_key]: value
            for factor_key, value in zip(factor_keys, values, strict=True)
        }
        behavior = behavior_index[coordinates["behavior_id"]]
        event = event_index[coordinates["severity_id"]]
        demand = demand_index[(coordinates["demand_profile_id"], coordinates["seed"])]
        tls = tls_index[coordinates["tls_plan_id"]]
        pair_preimage = {
            "authority_set_sha256": authority_set_sha256,
            "behavior_authority_sha256": behavior["authority_sha256"],
            "campaign_id": campaign_id,
            "demand_input_sha256": demand["input_sha256"],
            "event_authority_sha256": event["authority_sha256"],
            "factor_coordinates_in_order": [
                [_COORDINATE_FIELD[key], value]
                for key, value in zip(factor_keys, values, strict=True)
            ],
            "method_id": METHOD_ID,
            "pair_order": pair_order,
            "source_commit": source_commit,
            "source_set_sha256": source_set_sha256,
            "tls_plan_authority_sha256": tls["authority_sha256"],
        }
        pair_input_sha256 = _payload_sha256(pair_preimage)
        roster_pair_id = (
            f"t2v05-{_CAMPAIGN_SLUGS[campaign_key]}-p{pair_order + 1:03d}-{pair_input_sha256[:20]}"
        )
        if pair_input_sha256 in seen_pair_inputs or roster_pair_id in seen_pair_ids:
            raise CampaignManifestV05Error("campaign produced a duplicate pair identity")
        seen_pair_inputs.add(pair_input_sha256)
        seen_pair_ids.add(roster_pair_id)

        runs: list[dict[str, Any]] = []
        for arm in arm_records:
            run_preimage = {
                "arm_authority_sha256": arm["authority_sha256"],
                "arm_id": arm["arm_id"],
                "arm_order": arm["arm_order"],
                "campaign_id": campaign_id,
                "campaign_run_order": run_order,
                "pair_input_sha256": pair_input_sha256,
                "roster_pair_id": roster_pair_id,
            }
            run_identity_sha256 = _payload_sha256(run_preimage)
            run_id = (
                f"t2v05-{_CAMPAIGN_SLUGS[campaign_key]}-"
                f"r{run_order + 1:03d}-{arm['arm_id'].lower()}-"
                f"{run_identity_sha256[:16]}"
            )
            if run_id in seen_run_ids:
                raise CampaignManifestV05Error("campaign produced a duplicate run_id")
            seen_run_ids.add(run_id)
            runs.append(
                {
                    **run_preimage,
                    "retained_record_required_even_on_failure_or_not_attempted": True,
                    "run_id": run_id,
                    "run_identity_sha256": run_identity_sha256,
                    "runtime_scenario_pair_id_binding_required_before_first_step": True,
                }
            )
            run_order += 1

        pair_records.append(
            {
                **coordinates,
                "behavior_authority_sha256": behavior["authority_sha256"],
                "demand_route_bundle_artifact_sha256": demand[
                    "demand_route_bundle_artifact_sha256"
                ],
                "demand_route_bundle_payload_sha256": demand["demand_route_bundle_payload_sha256"],
                "event_authority_sha256": event["authority_sha256"],
                "factor_coordinates_in_order": pair_preimage["factor_coordinates_in_order"],
                "method_id": METHOD_ID,
                "pair_input_sha256": pair_input_sha256,
                "pair_order": pair_order,
                "roster_pair_id": roster_pair_id,
                "route_xml_sha256": demand["route_xml_sha256"],
                "runs": runs,
                "tls_plan_authority_sha256": tls["authority_sha256"],
            }
        )

    pair_count = len(pair_records)
    run_count = sum(len(record["runs"]) for record in pair_records)
    if (
        pair_count != specification["scenario_pair_count"]
        or run_count != specification["sumo_run_count"]
        or run_order != run_count
    ):
        raise CampaignManifestV05Error(
            f"{campaign_key} Cartesian roster does not match declared cardinality"
        )
    preimage = {
        "campaign_id": campaign_id,
        "campaign_key": campaign_key,
        "campaign_order": campaign_order,
        "declared_status": specification["status"],
        "factor_levels_in_authority_order": [
            {"factor_key": key, "levels": level}
            for key, level in zip(factor_keys, levels, strict=True)
        ],
        "pair_records": pair_records,
        "role": specification.get("role", "frozen_structural_development_campaign"),
        "scenario_pair_count": pair_count,
        "sumo_run_count": run_count,
    }
    return {**preimage, "campaign_payload_sha256": _payload_sha256(preimage)}


def _manifest_payload(source_commit: str) -> dict[str, Any]:
    commit = _source_commit(source_commit)
    contract, structural, authority_records = _ordered_authority()
    if tuple(structural["campaign_design"]) != _CAMPAIGN_KEYS:
        raise CampaignManifestV05Error("campaign order differs from the frozen authority")
    authority_preimage = {"artifact_records": authority_records}
    authority_binding = {
        **authority_preimage,
        "authority_set_sha256": _payload_sha256(authority_preimage),
    }
    source_binding = _source_binding()
    catalogs = _catalogs(contract, structural)
    campaigns = [
        _campaign_record(
            campaign_key=campaign_key,
            campaign_order=campaign_order,
            specification=structural["campaign_design"][campaign_key],
            authority_set_sha256=authority_binding["authority_set_sha256"],
            source_commit=commit,
            source_set_sha256=source_binding["source_set_sha256"],
            catalogs=catalogs,
        )
        for campaign_order, campaign_key in enumerate(_CAMPAIGN_KEYS)
    ]

    all_pair_ids = [
        pair["roster_pair_id"] for campaign in campaigns for pair in campaign["pair_records"]
    ]
    all_run_ids = [
        run["run_id"]
        for campaign in campaigns
        for pair in campaign["pair_records"]
        for run in pair["runs"]
    ]
    smoke_seeds = set(structural["campaign_design"]["smoke_75_minute"]["factorial"]["seeds"])
    frozen_seeds = set(
        structural["campaign_design"]["frozen_structural_campaign"]["factorial"]["seeds"]
    )
    if (
        len(all_pair_ids) != len(set(all_pair_ids))
        or len(all_run_ids) != len(set(all_run_ids))
        or smoke_seeds.intersection(frozen_seeds)
    ):
        raise CampaignManifestV05Error("cross-campaign pair/run/seed separation failed")

    acceptance = structural["hard_gates"]["campaign_acceptance"]
    if (
        campaigns[0]["scenario_pair_count"] != acceptance["smoke_required_passed_pairs"]
        or campaigns[0]["sumo_run_count"] != acceptance["smoke_required_passed_runs"]
        or campaigns[1]["scenario_pair_count"] != acceptance["frozen_required_retained_pairs"]
        or campaigns[1]["sumo_run_count"] != acceptance["frozen_required_retained_runs"]
        or acceptance["selective_pair_deletion_allowed"] is not False
        or contract["failure_governance"]["selective_run_deletion"] != "FORBIDDEN"
    ):
        raise CampaignManifestV05Error("campaign acceptance/retention authority drifted")

    return {
        "authority_binding": authority_binding,
        "authority_gate_snapshot": {
            "campaign_generator_status": contract["reference_implementation"][
                "campaign_generator_status"
            ],
            "contract_execution_status": contract["authority"]["execution_status"],
            "contract_gate_decision": contract["gate_decision"],
            "current_campaign_status": contract["failure_governance"]["current_campaign_status"],
            "current_smoke_status": contract["failure_governance"]["current_smoke_status"],
        },
        "authorizes_sumo_execution": EXECUTION_AUTHORIZED,
        "campaign_order": [campaign["campaign_id"] for campaign in campaigns],
        "campaigns": campaigns,
        "combined_scenario_pair_count": len(all_pair_ids),
        "combined_sumo_run_count": len(all_run_ids),
        "input_catalog": catalogs,
        "method_binding": {
            **source_binding,
            "scientific_role": structural["scientific_role"],
            "technical_execution_unit": structural["statistical_contract"][
                "technical_execution_unit"
            ],
        },
        "retention_policy": {
            "exact_manifest_run_order_required_for_retained_records": True,
            "failed_null_reverse_and_error_runs_retained": structural["freeze_governance"][
                "retain_null_reverse_failed_and_error_runs"
            ],
            "missing_duplicate_extra_or_reordered_retained_record_action": (
                "CAMPAIGN_ROSTER_HARD_FAILURE"
            ),
            "selective_pair_deletion_allowed": acceptance["selective_pair_deletion_allowed"],
            "selective_run_deletion": contract["failure_governance"]["selective_run_deletion"],
        },
        "runtime_binding_boundary": {
            "planned_run_id_must_be_reused_by_launch_manifest": True,
            "roster_pair_id_is_not_runtime_scenario_pair_id": True,
            "runtime_scenario_pair_id_requires_server_prelaunch_initial_state": True,
            "runtime_scenario_pair_id_must_be_cross_bound_before_first_step": True,
        },
        "schema_version": SCHEMA_VERSION,
        "software_status": SOFTWARE_STATUS,
        "source_commit": commit,
    }


def generate_campaign_manifest_v05(*, source_commit: str) -> bytes:
    """Generate the complete 12-pair plus 120-pair immutable roster bytes."""

    payload = _manifest_payload(source_commit)
    payload["manifest_payload_sha256"] = _payload_sha256(payload)
    return canonical_json_bytes(payload)


def verify_campaign_manifest_structure_v05(
    raw: bytes,
    *,
    expected_source_commit: str,
) -> dict[str, Any]:
    """Regenerate and reject drift without claiming Git provenance.

    Callers that need source provenance must separately pass
    :func:`verify_local_source_commit_binding` on the same clean checkout before
    and after generation.  No returned Python object is treated as a trust seal.
    """

    commit = _source_commit(expected_source_commit)
    payload = _strict_json(raw, name="T2 campaign manifest", maximum=MAX_MANIFEST_BYTES)
    supplied = payload.get("manifest_payload_sha256")
    if type(supplied) is not str:
        raise CampaignManifestV05Error("campaign manifest lacks its payload hash")
    preimage = dict(payload)
    preimage.pop("manifest_payload_sha256")
    if supplied != _payload_sha256(preimage):
        raise CampaignManifestV05Error("campaign manifest payload hash differs")
    expected = generate_campaign_manifest_v05(source_commit=commit)
    if raw != expected:
        raise CampaignManifestV05Error(
            "campaign manifest differs from authority/source regeneration"
        )
    return payload


def verify_complete_retained_run_id_roster(
    raw: bytes,
    *,
    campaign_id: str,
    retained_run_ids: tuple[str, ...],
    expected_source_commit: str,
) -> tuple[str, ...]:
    """Require one retained run identifier per planned run in exact frozen order.

    This is an identity-roster precondition only.  A separate versioned result-
    record verifier must validate status, evidence and outcome fields before a
    retained record can represent pass, failure, or not-attempted-after-stop.
    """

    if type(campaign_id) is not str or not campaign_id:
        raise CampaignManifestV05Error("campaign_id must be a nonempty exact str")
    if type(retained_run_ids) is not tuple or any(
        type(run_id) is not str for run_id in retained_run_ids
    ):
        raise CampaignManifestV05Error("retained_run_ids must be an exact tuple of strings")
    if len(retained_run_ids) > _MAX_RETAINED_RUN_IDS or any(
        not run_id or len(run_id) > _MAX_RUN_ID_CHARACTERS for run_id in retained_run_ids
    ):
        raise CampaignManifestV05Error("retained_run_ids exceeds the bounded roster schema")
    verified = verify_campaign_manifest_structure_v05(
        raw,
        expected_source_commit=expected_source_commit,
    )
    campaigns = [
        campaign for campaign in verified["campaigns"] if campaign["campaign_id"] == campaign_id
    ]
    if len(campaigns) != 1:
        raise CampaignManifestV05Error("campaign_id is absent or duplicated")
    expected = tuple(run["run_id"] for pair in campaigns[0]["pair_records"] for run in pair["runs"])
    if retained_run_ids != expected:
        counts = Counter(retained_run_ids)
        duplicates = sorted(run_id for run_id, count in counts.items() if count > 1)
        missing = sorted(set(expected) - set(retained_run_ids))
        extra = sorted(set(retained_run_ids) - set(expected))
        reason = "order differs" if not duplicates and not missing and not extra else "set differs"
        raise CampaignManifestV05Error(
            "retained run roster is incomplete, duplicated, extra, or reordered; "
            f"reason={reason}, missing={missing!r}, extra={extra!r}, "
            f"duplicates={duplicates!r}"
        )
    return expected


__all__ = [
    "CampaignManifestV05Error",
    "EXECUTION_AUTHORIZED",
    "METHOD_ID",
    "SCHEMA_VERSION",
    "SOFTWARE_STATUS",
    "canonical_json_bytes",
    "generate_campaign_manifest_v05",
    "verify_campaign_manifest_structure_v05",
    "verify_complete_retained_run_id_roster",
    "verify_local_source_commit_binding",
]

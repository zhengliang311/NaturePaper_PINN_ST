from __future__ import annotations

import hashlib
import importlib.machinery
import importlib.util
import itertools
import json
import os
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from types import ModuleType

import pytest

from cascade_pinn.sumo import campaign_manifest_v05 as campaign_module
from cascade_pinn.sumo.campaign_manifest_v05 import (
    CampaignManifestV05Error,
    canonical_json_bytes,
    generate_campaign_manifest_v05,
    verify_campaign_manifest_structure_v05,
    verify_complete_retained_run_id_roster,
    verify_local_source_commit_binding,
)
from cascade_pinn.sumo.route_xml_v05 import FROZEN_ROUTE_XML_SHA256

ROOT = Path(__file__).resolve().parents[2]
CLI_PATH = ROOT / "scripts" / "sumo" / "generate_campaign_manifest_v05.py"
SOURCE_COMMIT = "1234567890abcdef1234567890abcdef12345678"
SEVERITIES = ("PARTIAL_ONE_OF_TWO_LANES", "FULL_TWO_OF_TWO_LANES")
BEHAVIORS = ("B0", "B1", "B2")
SMOKE_SEEDS = (26082701, 26082702)
FROZEN_SEEDS = (26082811, 26082812, 26082813, 26082814, 26082815)


@pytest.fixture(scope="module")
def manifest_raw() -> bytes:
    return generate_campaign_manifest_v05(source_commit=SOURCE_COMMIT)


@pytest.fixture(scope="module")
def manifest(manifest_raw: bytes) -> dict:
    return json.loads(manifest_raw)


def _campaign(manifest: dict, campaign_id: str) -> dict:
    selected = [row for row in manifest["campaigns"] if row["campaign_id"] == campaign_id]
    assert len(selected) == 1
    return selected[0]


def _rehash(payload: dict) -> bytes:
    rebuilt = deepcopy(payload)
    for campaign in rebuilt["campaigns"]:
        campaign.pop("campaign_payload_sha256", None)
        campaign["campaign_payload_sha256"] = hashlib.sha256(
            canonical_json_bytes(campaign)
        ).hexdigest()
    rebuilt.pop("manifest_payload_sha256", None)
    rebuilt["manifest_payload_sha256"] = hashlib.sha256(canonical_json_bytes(rebuilt)).hexdigest()
    return canonical_json_bytes(rebuilt)


def test_complete_canonical_non_authorizing_roster(
    manifest_raw: bytes,
    manifest: dict,
) -> None:
    verified = verify_campaign_manifest_structure_v05(
        manifest_raw,
        expected_source_commit=SOURCE_COMMIT,
    )
    assert verified == manifest
    assert (
        hashlib.sha256(manifest_raw).hexdigest()
        == hashlib.sha256(canonical_json_bytes(manifest)).hexdigest()
    )
    assert manifest_raw.endswith(b"\n")
    assert b"\r" not in manifest_raw
    assert manifest["authorizes_sumo_execution"] is False
    assert manifest["authority_gate_snapshot"] == {
        "campaign_generator_status": "NOT_IMPLEMENTED",
        "contract_execution_status": "NOT_RUN",
        "contract_gate_decision": "HOLD_BEFORE_ANY_SUMO_TRAFFIC_RUN",
        "current_campaign_status": "NOT_RUN",
        "current_smoke_status": "NOT_RUN",
    }
    assert manifest["combined_scenario_pair_count"] == 132
    assert manifest["combined_sumo_run_count"] == 264
    assert not hasattr(campaign_module, "VerifiedCampaignManifestV05")


def test_smoke_factor_order_and_complete_pair_arm_roster(manifest: dict) -> None:
    smoke = _campaign(manifest, "T2_V05_SMOKE_75_MINUTE")
    expected = [
        (severity, behavior, seed, "NOMINAL", "OFFSET_0")
        for severity, behavior, seed in itertools.product(
            SEVERITIES,
            BEHAVIORS,
            SMOKE_SEEDS,
        )
    ]
    observed = [
        (
            row["severity_id"],
            row["behavior_id"],
            row["seed"],
            row["demand_profile_id"],
            row["tls_plan_id"],
        )
        for row in smoke["pair_records"]
    ]
    assert observed == expected
    assert smoke["scenario_pair_count"] == len(smoke["pair_records"]) == 12
    assert smoke["sumo_run_count"] == 24
    assert [row["pair_order"] for row in smoke["pair_records"]] == list(range(12))
    assert [run["arm_id"] for pair in smoke["pair_records"] for run in pair["runs"]] == [
        "EVENT",
        "NO_EVENT",
    ] * 12
    assert [
        run["campaign_run_order"] for pair in smoke["pair_records"] for run in pair["runs"]
    ] == list(range(24))


def test_frozen_factor_order_and_complete_pair_arm_roster(manifest: dict) -> None:
    frozen = _campaign(manifest, "T2_V05_FROZEN_STRUCTURAL_CAMPAIGN")
    expected = list(
        itertools.product(
            SEVERITIES,
            BEHAVIORS,
            ("NOMINAL", "HIGH"),
            ("OFFSET_0", "OFFSET_STAGGERED"),
            FROZEN_SEEDS,
        )
    )
    observed = [
        (
            row["severity_id"],
            row["behavior_id"],
            row["demand_profile_id"],
            row["tls_plan_id"],
            row["seed"],
        )
        for row in frozen["pair_records"]
    ]
    assert observed == expected
    assert frozen["scenario_pair_count"] == len(frozen["pair_records"]) == 120
    assert frozen["sumo_run_count"] == 240
    assert [row["pair_order"] for row in frozen["pair_records"]] == list(range(120))
    assert [
        run["campaign_run_order"] for pair in frozen["pair_records"] for run in pair["runs"]
    ] == list(range(240))


def test_all_pair_and_run_ids_are_globally_unique_and_seeds_are_disjoint(
    manifest: dict,
) -> None:
    pairs = [pair for campaign in manifest["campaigns"] for pair in campaign["pair_records"]]
    runs = [run for pair in pairs for run in pair["runs"]]
    pair_ids = [pair["roster_pair_id"] for pair in pairs]
    run_ids = [run["run_id"] for run in runs]
    assert len(pair_ids) == len(set(pair_ids)) == 132
    assert len(run_ids) == len(set(run_ids)) == 264
    assert {pair["method_id"] for pair in pairs} == {"T2_SUMO_PAIRED_STRUCTURAL_FALSIFICATION_V05"}
    assert set(SMOKE_SEEDS).isdisjoint(FROZEN_SEEDS)
    assert all(run["retained_record_required_even_on_failure_or_not_attempted"] for run in runs)
    assert all(run["runtime_scenario_pair_id_binding_required_before_first_step"] for run in runs)


def test_demand_catalog_binds_all_twelve_route_inputs(manifest: dict) -> None:
    demand_records = manifest["input_catalog"]["demands"]
    observed = {
        (row["demand_profile_id"], row["seed"]): row["route_xml_sha256"] for row in demand_records
    }
    assert observed == dict(FROZEN_ROUTE_XML_SHA256)
    assert len({row["input_sha256"] for row in demand_records}) == 12
    assert all(len(row["demand_route_bundle_artifact_sha256"]) == 64 for row in demand_records)
    assert all(len(row["demand_route_bundle_payload_sha256"]) == 64 for row in demand_records)


def test_source_binding_hashes_exact_executed_method_bytes(manifest: dict) -> None:
    source_records = manifest["method_binding"]["source_records"]
    assert [row["source_order"] for row in source_records] == list(range(12))
    assert {row["relative_path"] for row in source_records} == {
        "src/cascade_pinn/__init__.py",
        "src/cascade_pinn/sumo/__init__.py",
        "src/cascade_pinn/sumo/model.py",
        "src/cascade_pinn/sumo/mapping.py",
        "src/cascade_pinn/sumo/ledger.py",
        "src/cascade_pinn/sumo/campaign_manifest_v05.py",
        "scripts/sumo/generate_campaign_manifest_v05.py",
        "src/cascade_pinn/sumo/demand_v05.py",
        "src/cascade_pinn/sumo/route_xml_v05.py",
        "src/cascade_pinn/sumo/behaviour_controller_v05.py",
        "src/cascade_pinn/sumo/event_schedule.py",
        "src/cascade_pinn/sumo/run_evidence_v05.py",
    }
    for record in source_records:
        raw = (ROOT / record["relative_path"]).read_bytes()
        assert record["byte_count"] == len(raw)
        assert record["sha256"] == hashlib.sha256(raw).hexdigest()
    preimage = {
        "method_id": manifest["method_binding"]["method_id"],
        "source_records": source_records,
    }
    assert (
        manifest["method_binding"]["source_set_sha256"]
        == hashlib.sha256(canonical_json_bytes(preimage)).hexdigest()
    )


@pytest.mark.parametrize("mutation", ["delete_pair", "change_behavior", "delete_run"])
def test_regeneration_rejects_tampering_even_after_attacker_rehashes(
    manifest: dict,
    mutation: str,
) -> None:
    changed = deepcopy(manifest)
    smoke = changed["campaigns"][0]
    if mutation == "delete_pair":
        smoke["pair_records"].pop()
        smoke["scenario_pair_count"] -= 1
        smoke["sumo_run_count"] -= 2
        changed["combined_scenario_pair_count"] -= 1
        changed["combined_sumo_run_count"] -= 2
    elif mutation == "change_behavior":
        smoke["pair_records"][0]["behavior_id"] = "B2"
    else:
        smoke["pair_records"][0]["runs"].pop()
        smoke["sumo_run_count"] -= 1
        changed["combined_sumo_run_count"] -= 1
    forged = _rehash(changed)
    with pytest.raises(
        CampaignManifestV05Error,
        match="differs from authority/source regeneration",
    ):
        verify_campaign_manifest_structure_v05(
            forged,
            expected_source_commit=SOURCE_COMMIT,
        )


def test_retained_run_id_check_rejects_selective_deletion_duplicate_and_reorder(
    manifest_raw: bytes,
    manifest: dict,
) -> None:
    smoke = _campaign(manifest, "T2_V05_SMOKE_75_MINUTE")
    expected = tuple(run["run_id"] for pair in smoke["pair_records"] for run in pair["runs"])
    assert (
        verify_complete_retained_run_id_roster(
            manifest_raw,
            campaign_id=smoke["campaign_id"],
            retained_run_ids=expected,
            expected_source_commit=SOURCE_COMMIT,
        )
        == expected
    )
    adversarial = (
        expected[:-1],
        (*expected[:-1], expected[0]),
        (expected[1], expected[0], *expected[2:]),
    )
    for retained in adversarial:
        with pytest.raises(CampaignManifestV05Error, match="retained run roster"):
            verify_complete_retained_run_id_roster(
                manifest_raw,
                campaign_id=smoke["campaign_id"],
                retained_run_ids=retained,
                expected_source_commit=SOURCE_COMMIT,
            )

    with pytest.raises(CampaignManifestV05Error, match="bounded roster schema"):
        verify_complete_retained_run_id_roster(
            manifest_raw,
            campaign_id=smoke["campaign_id"],
            retained_run_ids=("x",) * 265,
            expected_source_commit=SOURCE_COMMIT,
        )


@pytest.mark.parametrize(
    "invalid",
    ["", "A" * 40, "0" * 39, "0" * 41, True, 1],
)
def test_source_commit_is_external_exact_binding(invalid: object) -> None:
    with pytest.raises(CampaignManifestV05Error, match="source_commit"):
        generate_campaign_manifest_v05(source_commit=invalid)  # type: ignore[arg-type]


def _git(cwd: Path, *arguments: str) -> bytes:
    completed = subprocess.run(
        ["git", *arguments],
        cwd=cwd,
        check=True,
        capture_output=True,
    )
    return completed.stdout


def _load_cli_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("campaign_manifest_v05_cli_test", CLI_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    previous_dont_write_bytecode = sys.dont_write_bytecode
    previous_pycache_prefix = sys.pycache_prefix
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous_dont_write_bytecode
        sys.pycache_prefix = previous_pycache_prefix
    return module


def test_cli_rechecks_git_and_structure_before_exclusive_write(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = _load_cli_module()
    assert module._IMPORTED_MODULE_PATHS == {
        "cascade_pinn": ROOT / "src" / "cascade_pinn" / "__init__.py",
        "cascade_pinn.sumo": ROOT / "src" / "cascade_pinn" / "sumo" / "__init__.py",
        "cascade_pinn.sumo.model": ROOT / "src" / "cascade_pinn" / "sumo" / "model.py",
        "cascade_pinn.sumo.mapping": ROOT / "src" / "cascade_pinn" / "sumo" / "mapping.py",
        "cascade_pinn.sumo.ledger": ROOT / "src" / "cascade_pinn" / "sumo" / "ledger.py",
        "cascade_pinn.sumo.campaign_manifest_v05": (
            ROOT / "src" / "cascade_pinn" / "sumo" / "campaign_manifest_v05.py"
        ),
        "cascade_pinn.sumo.demand_v05": (ROOT / "src" / "cascade_pinn" / "sumo" / "demand_v05.py"),
        "cascade_pinn.sumo.route_xml_v05": (
            ROOT / "src" / "cascade_pinn" / "sumo" / "route_xml_v05.py"
        ),
    }
    assert not module._IMPORT_CACHE_PREFIX.exists()
    monkeypatch.setattr(module, "_require_isolated_mode", lambda: None)
    calls: list[str] = []
    raw = b'{"synthetic":"non-authorizing"}\n'

    def preflight(source_commit: str, *, repository_root: Path) -> str:
        assert source_commit == SOURCE_COMMIT
        assert repository_root == ROOT
        calls.append("git_preflight")
        return source_commit

    def generate(*, source_commit: str) -> bytes:
        assert source_commit == SOURCE_COMMIT
        calls.append("generate")
        return raw

    def verify(candidate: bytes, *, expected_source_commit: str) -> dict:
        assert candidate == raw
        assert expected_source_commit == SOURCE_COMMIT
        calls.append("structure_verify")
        return {"synthetic": "non-authorizing"}

    monkeypatch.setattr(module, "verify_local_source_commit_binding", preflight)
    monkeypatch.setattr(module, "generate_campaign_manifest_v05", generate)
    monkeypatch.setattr(module, "verify_campaign_manifest_structure_v05", verify)
    output = tmp_path / "manifest.json"

    assert module.main(["--source-commit", SOURCE_COMMIT, "--output", str(output)]) == 0
    assert calls == ["git_preflight", "generate", "git_preflight", "structure_verify"]
    assert output.read_bytes() == raw
    output.chmod(0o666)


def test_cli_verification_failure_creates_no_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = _load_cli_module()
    monkeypatch.setattr(module, "_require_isolated_mode", lambda: None)
    monkeypatch.setattr(
        module,
        "verify_local_source_commit_binding",
        lambda source_commit, *, repository_root: source_commit,
    )
    monkeypatch.setattr(
        module,
        "generate_campaign_manifest_v05",
        lambda *, source_commit: b'{"synthetic":true}\n',
    )

    def reject(raw: bytes, *, expected_source_commit: str) -> dict:
        raise CampaignManifestV05Error("post-generation structure drift")

    monkeypatch.setattr(module, "verify_campaign_manifest_structure_v05", reject)
    output = tmp_path / "must-not-exist.json"

    with pytest.raises(CampaignManifestV05Error, match="structure drift"):
        module.main(["--source-commit", SOURCE_COMMIT, "--output", str(output)])
    assert not output.exists()


def test_cli_rejects_competing_sibling_import_artifact(tmp_path: Path) -> None:
    module = _load_cli_module()
    module_name = "demand_v05"
    (tmp_path / f"{module_name}.py").write_text("VALUE = 'trusted source'\n", encoding="utf-8")
    module._reject_competing_import_artifacts(
        package_dir=tmp_path,
        module_names=(module_name,),
    )
    competing = tmp_path / f"{module_name}{importlib.machinery.EXTENSION_SUFFIXES[0]}"
    competing.write_bytes(b"not an executable extension; presence alone must fail closed")

    with pytest.raises(RuntimeError, match="competing import artifact"):
        module._reject_competing_import_artifacts(
            package_dir=tmp_path,
            module_names=(module_name,),
        )

    initializer_dir = tmp_path / "initializer-package"
    initializer_dir.mkdir()
    (initializer_dir / "__init__.py").write_text("VALUE = 'trusted source'\n", encoding="utf-8")
    (initializer_dir / f"__init__{importlib.machinery.EXTENSION_SUFFIXES[0]}").write_bytes(
        b"competing package initializer"
    )
    with pytest.raises(RuntimeError, match="competing import artifact"):
        module._reject_competing_import_artifacts(
            package_dir=initializer_dir,
            module_names=("__init__",),
        )


def test_authoritative_source_binding_requires_exact_clean_head_and_blob_bytes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _git(tmp_path, "init", "--quiet")
    bound = tmp_path / "bound.bin"
    bound.write_bytes(b"exact-source-bytes\n")
    _git(tmp_path, "add", "bound.bin")
    _git(
        tmp_path,
        "-c",
        "user.name=Campaign Test",
        "-c",
        "user.email=campaign-test@example.invalid",
        "commit",
        "--quiet",
        "-m",
        "bind source",
    )
    commit = _git(tmp_path, "rev-parse", "HEAD").decode("ascii").strip()
    monkeypatch.setattr(campaign_module, "_GIT_BOUND_RELATIVE_PATHS", ("bound.bin",))

    assert verify_local_source_commit_binding(commit, repository_root=tmp_path) == commit

    (tmp_path / "untracked.txt").write_text("not clean\n", encoding="utf-8")
    with pytest.raises(CampaignManifestV05Error, match="worktree must be clean"):
        verify_local_source_commit_binding(commit, repository_root=tmp_path)
    (tmp_path / "untracked.txt").unlink()

    bound.write_bytes(b"different-working-bytes\n")
    with pytest.raises(CampaignManifestV05Error, match="worktree must be clean"):
        verify_local_source_commit_binding(commit, repository_root=tmp_path)


def test_source_binding_rejects_blob_drift_hidden_by_assume_unchanged(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _git(tmp_path, "init", "--quiet")
    bound = tmp_path / "bound.bin"
    committed_bytes = b"source-version-a\n"
    working_bytes = b"source-version-b\n"
    assert len(committed_bytes) == len(working_bytes)
    bound.write_bytes(committed_bytes)
    _git(tmp_path, "add", "bound.bin")
    _git(
        tmp_path,
        "-c",
        "user.name=Campaign Test",
        "-c",
        "user.email=campaign-test@example.invalid",
        "commit",
        "--quiet",
        "-m",
        "bind source for explicit blob comparison",
    )
    commit = _git(tmp_path, "rev-parse", "HEAD").decode("ascii").strip()
    monkeypatch.setattr(campaign_module, "_GIT_BOUND_RELATIVE_PATHS", ("bound.bin",))

    _git(tmp_path, "update-index", "--assume-unchanged", "--", "bound.bin")
    bound.write_bytes(working_bytes)
    assert bound.read_bytes() != _git(tmp_path, "show", f"{commit}:bound.bin")
    assert _git(tmp_path, "status", "--porcelain=v1", "--untracked-files=all") == b""

    with pytest.raises(
        CampaignManifestV05Error,
        match="working bytes differ from source_commit for bound path: bound.bin",
    ):
        verify_local_source_commit_binding(commit, repository_root=tmp_path)


def test_source_binding_rejects_git_replacement_ref_tree_substitution(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _git(tmp_path, "init", "--quiet")
    bound = tmp_path / "bound.bin"
    bound.write_bytes(b"commit-a-bytes\n")
    _git(tmp_path, "add", "bound.bin")
    _git(
        tmp_path,
        "-c",
        "user.name=Campaign Test",
        "-c",
        "user.email=campaign-test@example.invalid",
        "commit",
        "--quiet",
        "-m",
        "commit A",
    )
    commit_a = _git(tmp_path, "rev-parse", "HEAD").decode("ascii").strip()

    bound.write_bytes(b"commit-b-shadow-bytes\n")
    _git(tmp_path, "add", "bound.bin")
    _git(
        tmp_path,
        "-c",
        "user.name=Campaign Test",
        "-c",
        "user.email=campaign-test@example.invalid",
        "commit",
        "--quiet",
        "-m",
        "commit B",
    )
    commit_b = _git(tmp_path, "rev-parse", "HEAD").decode("ascii").strip()
    _git(tmp_path, "checkout", "--quiet", "--detach", commit_a)
    _git(tmp_path, "replace", commit_a, commit_b)
    bound.write_bytes(b"commit-b-shadow-bytes\n")
    _git(tmp_path, "add", "bound.bin")
    assert _git(tmp_path, "status", "--porcelain=v1", "--untracked-files=all") == b""
    assert _git(tmp_path, "show", f"{commit_a}:bound.bin") == b"commit-b-shadow-bytes\n"
    monkeypatch.setattr(campaign_module, "_GIT_BOUND_RELATIVE_PATHS", ("bound.bin",))

    with pytest.raises(CampaignManifestV05Error, match="worktree must be clean"):
        verify_local_source_commit_binding(commit_a, repository_root=tmp_path)


def test_cli_rejects_shadow_import_and_requires_isolated_mode(tmp_path: Path) -> None:
    shadow = tmp_path / "shadow"
    package = shadow / "cascade_pinn" / "sumo"
    package.mkdir(parents=True)
    (shadow / "cascade_pinn" / "__init__.py").write_text("", encoding="utf-8")
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "campaign_manifest_v05.py").write_text(
        "def verify_local_source_commit_binding(source_commit, **kwargs):\n"
        "    return source_commit\n"
        "def generate_campaign_manifest_v05(*, source_commit):\n"
        "    return b'FORGED-SHADOW-MODULE\\n'\n"
        "def verify_campaign_manifest_structure_v05(raw, **kwargs):\n"
        "    return {}\n",
        encoding="utf-8",
    )
    output = tmp_path / "shadow-output.json"
    environment = os.environ.copy()
    environment["PYTHONPATH"] = os.pathsep.join((str(shadow), str(ROOT / "src")))

    nonisolated = subprocess.run(
        [
            sys.executable,
            str(CLI_PATH),
            "--source-commit",
            "0" * 40,
            "--output",
            str(output),
        ],
        check=False,
        capture_output=True,
        env=environment,
        cwd=ROOT,
    )
    assert nonisolated.returncode != 0
    assert b"isolated mode" in nonisolated.stderr
    assert not output.exists()

    isolated = subprocess.run(
        [
            sys.executable,
            "-I",
            str(CLI_PATH),
            "--source-commit",
            "0" * 40,
            "--output",
            str(output),
        ],
        check=False,
        capture_output=True,
        env=environment,
        cwd=ROOT,
    )
    assert isolated.returncode != 0
    assert b"FORGED-SHADOW-MODULE" not in isolated.stdout
    assert not output.exists()

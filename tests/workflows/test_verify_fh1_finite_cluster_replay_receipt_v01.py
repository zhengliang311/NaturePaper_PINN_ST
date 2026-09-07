from __future__ import annotations

import importlib
import inspect
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.remote import fh1_finite_cluster_replay_common_v01 as replay_common
from scripts.remote import verify_fh1_finite_cluster_replay_receipt_v01 as verifier


def _payloads() -> dict[str, bytes]:
    return {
        name: (json.dumps({"name": name}, sort_keys=True, separators=(",", ":")) + "\n").encode(
            "ascii"
        )
        for name in verifier.OUTPUT_PAYLOAD_RELATIVE_PATHS
    }


def _environment_pair_with_physical_anchors(
    *, physical_host_verifiable: bool
) -> tuple[dict[str, object], bytes]:
    anchor_groups = ["OS_INSTALLATION"]
    anchors = [
        {
            "anchor_group": "OS_INSTALLATION",
            "kind": "LINUX_MACHINE_ID",
            "probe_ok": True,
            "value_sha256": "a" * 64,
        }
    ]
    evidence_codes = ["PHYSICAL_INSTANCE_ANCHOR_EVIDENCE_INCOMPLETE"]
    if physical_host_verifiable:
        anchor_groups.append("SMBIOS")
        anchors.append(
            {
                "anchor_group": "SMBIOS",
                "kind": "DMI_PRODUCT_UUID",
                "probe_ok": True,
                "value_sha256": "b" * 64,
            }
        )
        evidence_codes = []
    pair: dict[str, object] = {
        "allocation_identity_sha256": "1" * 64,
        "comparison_values": {
            "physical_instance_identity": {
                "anchors": anchors,
                "independent_anchor_group_count": len(anchor_groups),
                "independent_anchor_groups": anchor_groups,
                "physical_host_verifiable": physical_host_verifiable,
            }
        },
        "evidence_completeness_reason_codes": evidence_codes,
        "formal_admission": False,
        "internal_consistency": True,
        "pair_sha256": "2" * 64,
        "physical_instance_identity_sha256": "3" * 64,
        "process_identity_sha256": "4" * 64,
        "process_nonce": "5" * 64,
        "raw_replay_complete": True,
        "reason_codes": [],
        "runtime_equivalence_identity_sha256": "6" * 64,
    }
    raw = (json.dumps(pair, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")
    return pair, raw


def test_environment_pair_summary_rejects_single_physical_anchor_group() -> None:
    pair, raw = _environment_pair_with_physical_anchors(physical_host_verifiable=False)

    with pytest.raises(verifier.FH1MachineReplayError, match="independently verifiable"):
        verifier._environment_pair_summary(pair, raw)


def test_environment_pair_summary_preserves_verified_two_anchor_groups() -> None:
    pair, raw = _environment_pair_with_physical_anchors(physical_host_verifiable=True)

    summary = verifier._environment_pair_summary(pair, raw)

    assert summary["physical_host_verifiable"] is True
    assert summary["pair_raw_sha256"] == verifier.sha256_bytes(raw)


def test_child_environment_is_fixed_and_drops_path_bearing_injection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PYTHONPATH", "SECRET_PYTHON_PATH")
    monkeypatch.setenv("PYTHONINTMAXSTRDIGITS", "0")
    monkeypatch.setenv("LD_LIBRARY_PATH", "SECRET_LOADER_PATH")
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", "7")
    monkeypatch.setenv("LANG", "SECRET_LOCALE")
    monkeypatch.setenv("SLURM_JOB_ID", "12345")

    child = verifier._child_environment()

    assert child["PYTHONPATH"] == ""
    assert child["LD_LIBRARY_PATH"] == "SECRET_LOADER_PATH"
    assert child["SLURM_JOB_ID"] == "12345"
    assert child["PYTHONDONTWRITEBYTECODE"] == "1"
    assert child["PYTHONINTMAXSTRDIGITS"] == "4300"
    assert child["PYTHONNOUSERSITE"] == "1"
    for name, value in replay_common.FIXED_CPU_ENVIRONMENT.items():
        assert child[name] == value


def test_output_manifest_replays_exact_payload_bytes() -> None:
    payloads = _payloads()
    raw = verifier._build_output_manifest(payloads)
    replay = verifier._replay_output_manifest(
        raw,
        payload_raw_by_path=payloads,
        expected_manifest_sha256=verifier.sha256_bytes(raw),
    )
    assert replay["complete"] is True
    assert all(replay[field] is False for field in verifier._AUTHORITY_FIELDS)

    tampered = dict(payloads)
    tampered[verifier.REPLAY_RECEIPT_RELATIVE_PATH] += b" "
    with pytest.raises(verifier.FH1MachineReplayError):
        verifier._replay_output_manifest(
            raw,
            payload_raw_by_path=tampered,
            expected_manifest_sha256=verifier.sha256_bytes(raw),
        )


def test_closed_directory_rejects_extra_and_symlink(tmp_path: Path) -> None:
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "one.json").write_bytes(b"{}\n")
    assert verifier._closed_directory_bytes(
        bundle,
        required_relative_paths=("one.json",),
        maximum_bytes=100,
        name="test bundle",
    ) == {"one.json": b"{}\n"}

    (bundle / "extra.json").write_bytes(b"{}\n")
    with pytest.raises(verifier.FH1MachineReplayError):
        verifier._closed_directory_bytes(
            bundle,
            required_relative_paths=("one.json",),
            maximum_bytes=100,
            name="test bundle",
        )
    (bundle / "extra.json").unlink()

    link = bundle / "link.json"
    try:
        link.symlink_to(bundle / "one.json")
    except (NotImplementedError, OSError):
        pytest.skip("symbolic links are unavailable on this test host")
    with pytest.raises(verifier.FH1MachineReplayError):
        verifier._closed_directory_bytes(
            bundle,
            required_relative_paths=("one.json", "link.json"),
            maximum_bytes=100,
            name="test bundle",
        )


def test_closed_directory_accepts_exact_nested_inventory_and_rejects_nested_extra(
    tmp_path: Path,
) -> None:
    bundle = tmp_path / "nested-bundle"
    (bundle / "source_pre").mkdir(parents=True)
    (bundle / "source_post").mkdir()
    (bundle / "root.json").write_bytes(b"{}\n")
    (bundle / "source_pre" / "status.raw").write_bytes(b"")
    (bundle / "source_post" / "status.raw").write_bytes(b"")
    required = (
        "root.json",
        "source_pre/status.raw",
        "source_post/status.raw",
    )
    replay = verifier._closed_directory_bytes(
        bundle,
        required_relative_paths=required,
        maximum_bytes=100,
        name="nested bundle",
    )
    assert replay["source_pre/status.raw"] == b""

    (bundle / "source_pre" / "extra.raw").write_bytes(b"extra")
    with pytest.raises(verifier.FH1MachineReplayError):
        verifier._closed_directory_bytes(
            bundle,
            required_relative_paths=required,
            maximum_bytes=100,
            name="nested bundle",
        )


def test_sanitized_error_contains_no_original_message() -> None:
    secret = "dummy_sensitive_error_message_do_not_retain"
    payload = verifier._sanitized_error(RuntimeError(secret))
    encoded = json.dumps(payload, sort_keys=True)
    assert secret not in encoded
    assert set(payload) == {"error_message_sha256", "error_schema_version", "error_type"}
    assert len(payload["error_message_sha256"]) == 64


def test_prepare_output_requires_absent_directory_outside_repo(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    bundle = tmp_path / "bundle"
    repo.mkdir()
    bundle.mkdir()
    output = tmp_path / "receipt"
    prepared = verifier._prepare_output_directory(output, repo=repo, bundle_dir=bundle)
    assert prepared == output.resolve()
    assert output.is_dir()

    with pytest.raises(verifier.FH1MachineReplayError):
        verifier._prepare_output_directory(output, repo=repo, bundle_dir=bundle)

    inside = repo / "receipt"
    with pytest.raises(verifier.FH1MachineReplayError):
        verifier._prepare_output_directory(inside, repo=repo, bundle_dir=bundle)


def test_public_cli_has_no_arbitrary_command_surface() -> None:
    actions = {
        option
        for action in verifier._parser()._actions
        for option in action.option_strings
        if option.startswith("--") and option != "--help"
    }
    assert actions == {
        "--repo",
        "--bundle-dir",
        "--expected-bundle-manifest-sha256",
        "--replay-plan",
        "--expected-replay-plan-sha256",
        "--receipt-output-dir",
    }


def test_hard_link_is_rejected(tmp_path: Path) -> None:
    source = tmp_path / "source.json"
    alias = tmp_path / "alias.json"
    source.write_bytes(b"{}\n")
    try:
        os.link(source, alias)
    except (NotImplementedError, OSError):
        pytest.skip("hard links are unavailable on this test host")

    with pytest.raises(verifier.FH1MachineReplayError, match="single-link"):
        verifier._read_regular_file(source, maximum_bytes=100, name="hard-linked file")


def test_closed_directory_rejects_missing_nested_member(tmp_path: Path) -> None:
    bundle = tmp_path / "bundle"
    nested = bundle / "source_pre"
    nested.mkdir(parents=True)
    (nested / "commit.raw").write_bytes(b"a" * 40 + b"\n")

    with pytest.raises(verifier.FH1MachineReplayError, match="inventory"):
        verifier._closed_directory_bytes(
            bundle,
            required_relative_paths=("source_pre/commit.raw", "source_pre/status.raw"),
            maximum_bytes=100,
            name="nested bundle",
        )


def test_closed_directory_second_enumeration_detects_toctou(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    member = bundle / "one.json"
    member.write_bytes(b"{}\n")
    original_read = verifier._read_regular_file
    mutated = False

    def mutate_after_read(path: Path, *, maximum_bytes: int, name: str) -> bytes:
        nonlocal mutated
        raw = original_read(path, maximum_bytes=maximum_bytes, name=name)
        if not mutated:
            (bundle / "late.json").write_bytes(b"late\n")
            mutated = True
        return raw

    monkeypatch.setattr(verifier, "_read_regular_file", mutate_after_read)
    with pytest.raises(verifier.FH1MachineReplayError):
        verifier._closed_directory_bytes(
            bundle,
            required_relative_paths=("one.json",),
            maximum_bytes=100,
            name="TOCTOU bundle",
        )


def test_worker_rejects_post_start_hash_seed_environment_spoof(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name, value in replay_common.FIXED_CPU_ENVIRONMENT.items():
        monkeypatch.setenv(name, value)
    flags = dict(verifier._FIXED_PYTHON_FLAGS)
    flags["hash_randomization"] = 1
    fake_system = SimpleNamespace(
        dont_write_bytecode=True,
        flags=SimpleNamespace(**flags),
        get_int_max_str_digits=lambda: 4300,
        platform="linux",
    )
    monkeypatch.setattr(verifier, "sys", fake_system)

    with pytest.raises(verifier.FH1MachineReplayError, match="startup flags"):
        verifier._verify_worker(
            repo=tmp_path / "repo-does-not-need-to-exist",
            bundle_dir=tmp_path / "bundle-does-not-need-to-exist",
            expected_bundle_manifest_sha256="0" * 64,
            replay_plan_raw=b"not-read-before-runtime-admission",
            expected_replay_plan_sha256="1" * 64,
            receipt_output_dir=tmp_path / "output-does-not-need-to-exist",
        )


def test_worker_rejects_effective_integer_digit_limit_drift(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name, value in replay_common.FIXED_CPU_ENVIRONMENT.items():
        monkeypatch.setenv(name, value)
    fake_system = SimpleNamespace(
        dont_write_bytecode=True,
        flags=SimpleNamespace(**verifier._FIXED_PYTHON_FLAGS),
        get_int_max_str_digits=lambda: 0,
        platform="linux",
    )
    monkeypatch.setattr(verifier, "sys", fake_system)

    with pytest.raises(verifier.FH1MachineReplayError, match="startup flags"):
        verifier._verify_worker(
            repo=tmp_path / "repo-does-not-need-to-exist",
            bundle_dir=tmp_path / "bundle-does-not-need-to-exist",
            expected_bundle_manifest_sha256="0" * 64,
            replay_plan_raw=b"not-read-before-runtime-admission",
            expected_replay_plan_sha256="1" * 64,
            receipt_output_dir=tmp_path / "output-does-not-need-to-exist",
        )


def test_environment_contract_tamper_is_rejected_as_critical_blob(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    tree: dict[str, dict[str, str]] = {}
    for relative in verifier._CRITICAL_SOURCE_RELATIVE_PATHS:
        path = repo / Path(*relative.split("/"))
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = f"tracked:{relative}\n".encode()
        path.write_bytes(raw)
        tree[relative] = {
            "object_id": verifier._git_blob_id(raw, object_format="sha1"),
            "type": "blob",
        }
    contract = repo / replay_common.ENVIRONMENT_CONTRACT_RELATIVE_PATH
    contract.write_bytes(b"tampered-after-tree-snapshot\n")

    with pytest.raises(verifier.FH1MachineReplayError, match="Git blob"):
        verifier._verify_critical_source_blobs(
            repo=repo,
            source_identity={"object_format": "sha1"},
            tree=tree,
        )


def test_main_preserves_preexisting_completion_marker_on_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    plan = tmp_path / "plan.json"
    plan.write_bytes(b"{}\n")
    output = tmp_path / "historical-receipt"
    output.mkdir()
    marker = output / verifier.OUTPUT_MANIFEST_RELATIVE_PATH
    marker.write_bytes(b"historical-completion-marker\n")
    sentinel = output / "sentinel.raw"
    sentinel.write_bytes(b"historical-evidence\n")
    before = {path.name: path.read_bytes() for path in output.iterdir()}

    def reject_existing_output(**_: object) -> dict[str, object]:
        raise verifier.FH1MachineReplayError("receipt output directory must not already exist")

    monkeypatch.setattr(verifier, "verify_fh1_machine_replay_v01", reject_existing_output)
    result = verifier.main(
        [
            "--repo",
            os.fspath(tmp_path / "repo"),
            "--bundle-dir",
            os.fspath(tmp_path / "bundle"),
            "--expected-bundle-manifest-sha256",
            "0" * 64,
            "--replay-plan",
            os.fspath(plan),
            "--expected-replay-plan-sha256",
            "1" * 64,
            "--receipt-output-dir",
            os.fspath(output),
        ]
    )

    captured = capsys.readouterr()
    assert result == 2
    assert captured.out == ""
    assert set(json.loads(captured.err)) == {
        "error_message_sha256",
        "error_schema_version",
        "error_type",
    }
    assert {path.name: path.read_bytes() for path in output.iterdir()} == before


def test_main_help_is_success_without_error_record(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert verifier.main(["--help"]) == 0
    captured = capsys.readouterr()
    assert "--receipt-output-dir" in captured.out
    assert captured.err == ""


def test_main_success_anchor_is_canonical_and_manifest_verified(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    plan = tmp_path / "plan.json"
    plan.write_bytes(b"{}\n")
    output = tmp_path / "receipt"
    receipt = {"fully_verified_test_receipt": True}

    def publish_verified_output(**kwargs: object) -> dict[str, object]:
        output_dir = kwargs["receipt_output_dir"]
        assert isinstance(output_dir, Path)
        output_dir.mkdir()
        payloads = _payloads()
        payloads[verifier.REPLAY_RECEIPT_RELATIVE_PATH] = verifier.canonical_json_bytes(receipt)
        manifest_raw = verifier._build_output_manifest(payloads)
        verifier._write_output_payloads(
            output_dir,
            payload_raw_by_path=payloads,
            output_manifest_raw=manifest_raw,
        )
        return receipt

    monkeypatch.setattr(
        verifier,
        "verify_fh1_machine_replay_v01",
        publish_verified_output,
    )
    result = verifier.main(
        [
            "--repo",
            os.fspath(tmp_path / "repo"),
            "--bundle-dir",
            os.fspath(tmp_path / "bundle"),
            "--expected-bundle-manifest-sha256",
            "0" * 64,
            "--replay-plan",
            os.fspath(plan),
            "--expected-replay-plan-sha256",
            "1" * 64,
            "--receipt-output-dir",
            os.fspath(output),
        ]
    )

    captured = capsys.readouterr()
    manifest_raw = (output / verifier.OUTPUT_MANIFEST_RELATIVE_PATH).read_bytes()
    assert result == 0
    assert captured.err == ""
    assert captured.out.encode("utf-8") == verifier.canonical_json_bytes(
        {
            "output_manifest_sha256": verifier.sha256_bytes(manifest_raw),
            "schema_version": "FH1-MACHINE-REPLAY-CLI-SUCCESS-v0.1",
        }
    )


def test_worker_encloses_original_and_fresh_replays_in_one_environment_window() -> None:
    source = inspect.getsource(verifier._verify_worker)
    environment_pre = source.index('collector.collect_receipt(verifier_context, phase="ENV_PRE")')
    workload_start = source.index("workload_start = time.monotonic_ns()")
    original_replay = source.index("load_fh1_runner_receipt_v01(")
    fresh_run = source.index("run_fh1_finite_cluster_power_lab_v01(")
    transport_projection = source.index(
        "build_fh1_finite_cluster_transport_projection_from_factory_result_v01("
    )
    workload_end = source.index("workload_end = time.monotonic_ns()")
    environment_post = source.index('phase="ENV_POST"')

    assert source.count("load_fh1_runner_receipt_v01(") == 1
    assert source.count("run_fh1_finite_cluster_power_lab_v01(") == 1
    assert "load_fh1_finite_cluster_power_result_v01(" not in source
    assert (
        environment_pre
        < workload_start
        < original_replay
        < fresh_run
        < transport_projection
        < workload_end
        < environment_post
    )


def test_worker_closed_validates_payload_and_receipt_before_completion() -> None:
    source = inspect.getsource(verifier._verify_worker)
    output_manifest = source.index("output_manifest_raw = _build_output_manifest(")
    stage = source.index("_stage_output_payloads(")
    closed_read = source.index("staged = _closed_directory_bytes(", stage)
    receipt_replay = source.index("verified_receipt = load_fh1_machine_replay_receipt_v01(")
    final_source = source.index("final_source_identity, final_source_raws, final_tree")
    completion = source.index("_publish_output_completion_marker(")
    returned = source.index("return verified_receipt")

    assert (
        output_manifest
        < stage
        < closed_read
        < receipt_replay
        < final_source
        < completion
        < returned
    )
    assert "_write_output_payloads(" not in source
    assert "_invalidate_completion_marker" not in inspect.getsource(
        verifier.verify_fh1_machine_replay_v01
    )


def test_scientific_module_bind_rejects_preimported_cascade_package(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    pycache = tmp_path / "new-python-cache"
    monkeypatch.setenv("PYTHONPYCACHEPREFIX", os.fspath(pycache))
    monkeypatch.setattr(verifier.sys, "pycache_prefix", os.fspath(pycache))
    monkeypatch.setitem(verifier.sys.modules, "cascade_pinn.preimported", object())

    with pytest.raises(verifier.FH1MachineReplayError, match="before source admission"):
        verifier._bind_tracked_scientific_modules(
            repo=repo,
            source_identity={"object_format": "sha1"},
            tree={},
            environment_verifier_module=object(),
        )


def test_direct_path_main_with_none_spec_has_exact_tracked_file_origin(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = tmp_path / "repo"
    tree: dict[str, dict[str, str]] = {}
    tracked_paths: dict[str, Path] = {}
    for relative in verifier._CRITICAL_SOURCE_RELATIVE_PATHS:
        path = repo / Path(*relative.split("/"))
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = f"tracked:{relative}\n".encode()
        path.write_bytes(raw)
        tracked_paths[relative] = path.resolve(strict=True)
        tree[relative] = {
            "object_id": verifier._git_blob_id(raw, object_format="sha1"),
            "type": "blob",
        }

    def imported_module(relative: str) -> SimpleNamespace:
        path = tracked_paths[relative]
        return SimpleNamespace(
            __file__=os.fspath(path),
            __name__=relative,
            __spec__=SimpleNamespace(origin=os.fspath(path)),
        )

    compute_audit = imported_module("scripts/remote/compute_audit_common.py")
    inventory = imported_module("scripts/remote/collect_compute_environment_v01.py")
    collector = imported_module("scripts/remote/collect_compute_environment_v03.py")
    collector.inventory = inventory
    trusted = imported_module("scripts/remote/compute_trusted_run_common_v03.py")
    common = imported_module("scripts/remote/fh1_finite_cluster_replay_common_v01.py")
    environment_verifier = imported_module("scripts/remote/verify_compute_environment_v03.py")
    environment_verifier.collector = collector
    inference = imported_module("src/cascade_pinn/evaluation/fh1_finite_cluster_inference.py")
    power = imported_module("src/cascade_pinn/evaluation/fh1_finite_cluster_power_lab.py")
    server = imported_module("src/cascade_pinn/evaluation/fh1_finite_cluster_server_bundle.py")
    entrypoint_path = tracked_paths[
        "scripts/remote/verify_fh1_finite_cluster_replay_receipt_v01.py"
    ]
    direct_main = SimpleNamespace(
        __file__=os.fspath(entrypoint_path),
        __name__="__main__",
        __spec__=None,
    )
    imported = {
        "cascade_pinn.evaluation.fh1_finite_cluster_inference": inference,
        "cascade_pinn.evaluation.fh1_finite_cluster_power_lab": power,
        "cascade_pinn.evaluation.fh1_finite_cluster_server_bundle": server,
        "compute_trusted_run_common_v03": trusted,
    }

    monkeypatch.setattr(verifier, "__name__", "__main__")
    monkeypatch.setattr(verifier, "__package__", None)
    monkeypatch.setattr(verifier, "replay_common", common)
    for module_name in tuple(verifier.sys.modules):
        if module_name == "cascade_pinn" or module_name.startswith("cascade_pinn."):
            monkeypatch.delitem(verifier.sys.modules, module_name)
    monkeypatch.setitem(verifier.sys.modules, "__main__", direct_main)
    monkeypatch.setitem(verifier.sys.modules, "compute_audit_common", compute_audit)
    monkeypatch.setattr(importlib, "import_module", imported.__getitem__)
    pycache = tmp_path / "new-python-cache"
    monkeypatch.setenv("PYTHONPYCACHEPREFIX", os.fspath(pycache))
    monkeypatch.setattr(verifier.sys, "pycache_prefix", os.fspath(pycache))
    original_sys_path = list(verifier.sys.path)
    try:
        _, _, _, origins = verifier._bind_tracked_scientific_modules(
            repo=repo,
            source_identity={"object_format": "sha1"},
            tree=tree,
            environment_verifier_module=environment_verifier,
        )
    finally:
        verifier.sys.path[:] = original_sys_path

    assert [origin["relative_path"] for origin in origins] == list(
        verifier._CRITICAL_SOURCE_RELATIVE_PATHS
    )


def test_none_spec_exception_is_restricted_to_direct_main_entrypoint(
    tmp_path: Path,
) -> None:
    tracked = tmp_path / "tracked.py"
    tracked.write_bytes(b"pass\n")
    module = SimpleNamespace(__file__=os.fspath(tracked), __spec__=None)

    assert verifier._critical_module_has_tracked_origin(
        module,
        expected_path=tracked.resolve(strict=True),
        allow_direct_main_spec_none=True,
    )
    assert not verifier._critical_module_has_tracked_origin(
        module,
        expected_path=tracked.resolve(strict=True),
        allow_direct_main_spec_none=False,
    )

from __future__ import annotations

import json
import os
import shutil
import sys
from importlib.machinery import ModuleSpec
from pathlib import Path
from types import ModuleType

import pytest

from cascade_pinn.evaluation import fh1_external_anchor_rfc3161_plan_v01 as plan_v01
from cascade_pinn.evaluation import fh1_external_anchor_rfc3161_runtime_identity_v01 as runtime_v01

_RELEASE_DUMMY_MEMBERS = (
    "src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_plan_v01.py",
    "src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_request_v01.py",
    "src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_evidence_v01.py",
    "src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_response_v01.py",
    "src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_runtime_identity_v01.py",
)


def _write(root: Path, relative: str, raw: bytes) -> Path:
    path = root.joinpath(*relative.split("/"))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return path


@pytest.fixture()
def fixed_layout(tmp_path: Path) -> tuple[Path, Path]:
    release_root = tmp_path / "release"
    runtime_root = tmp_path / "runtime"
    release_root.mkdir()
    runtime_root.mkdir()

    repository_root = Path(__file__).resolve().parents[2]
    lock_source = (
        repository_root
        / "configs"
        / "environments"
        / "common_linux_portable_runtime_lock_v0.2.json"
    )
    _write(
        release_root,
        "configs/environments/common_linux_portable_runtime_lock_v0.2.json",
        lock_source.read_bytes(),
    )
    for position, relative in enumerate(_RELEASE_DUMMY_MEMBERS, start=1):
        _write(release_root, relative, f"release-member-{position}\n".encode())

    python_path = _write(runtime_root, "python/bin/python3.11", b"placeholder")
    shutil.copyfile(sys.executable, python_path)
    site_root = "python/lib/python3.11/site-packages"
    _write(runtime_root, f"{site_root}/cryptography/__init__.py", b"__version__='46.0.7'\n")
    _write(
        runtime_root,
        f"{site_root}/cryptography/hazmat/bindings/_rust.abi3.pyd",
        b"synthetic-rust-extension-for-static-identity-only",
    )
    _write(
        runtime_root,
        f"{site_root}/cryptography-46.0.7.dist-info/METADATA",
        b"Metadata-Version: 2.4\nName: cryptography\nVersion: 46.0.7\n",
    )
    _write(
        runtime_root,
        f"{site_root}/cryptography-46.0.7.dist-info/RECORD",
        b"cryptography/__init__.py,,\n",
    )
    _write(runtime_root, "openssl/bin/openssl", b"synthetic-openssl-executable")
    _write(
        runtime_root,
        "openssl/config/openssl.cnf",
        b"openssl_conf = openssl_init\n",
    )
    _write(runtime_root, "openssl/config/providers.cnf", b"activate = 1\n")
    _write(runtime_root, "openssl/lib/libcrypto.so.3", b"synthetic-libcrypto")
    _write(runtime_root, "openssl/lib/libssl.so.3", b"synthetic-libssl")
    _write(
        runtime_root,
        "openssl/lib/ossl-modules/default.so",
        b"synthetic-default-provider",
    )
    return release_root, runtime_root


def _locator(
    fixed_layout: tuple[Path, Path],
) -> runtime_v01.FH1RFC3161RuntimeLocatorV01:
    release_root, runtime_root = fixed_layout
    return runtime_v01.build_fh1_rfc3161_runtime_locator_v01(
        release_root=str(release_root),
        runtime_root=str(runtime_root),
    )


def _profile(
    fixed_layout: tuple[Path, Path],
) -> plan_v01.FH1RFC3161ValidatorProfileV01:
    release_root, runtime_root = fixed_layout
    release_manifest = runtime_v01._release_manifest(str(release_root))
    portable_lock = runtime_v01._portable_lock_summary(str(release_root))
    runtime_manifest = runtime_v01._runtime_manifest(str(runtime_root), lock=portable_lock)
    release_raw = runtime_v01._canonical_json_bytes(release_manifest)
    runtime_raw = runtime_v01._canonical_json_bytes(runtime_manifest)
    _write(
        release_root,
        "manifests/fh1_rfc3161_validator_release_manifest_v0.1.json",
        release_raw,
    )
    _write(
        runtime_root,
        "manifests/fh1_rfc3161_openssl_runtime_manifest_v0.1.json",
        runtime_raw,
    )
    release_by_role = {item["role"]: item for item in release_manifest["records"]}
    openssl = runtime_manifest["components"]["openssl"]
    cryptography = runtime_manifest["components"]["cryptography"]
    python = runtime_manifest["components"]["python"]
    return plan_v01.build_fh1_rfc3161_validator_profile_v01(
        validator_source_file_sha256=release_by_role["rfc3161_response_semantic_contract"][
            "sha256"
        ],
        validator_release_manifest_file_sha256=runtime_v01._sha256(release_raw),
        portable_runtime_lock_file_sha256=portable_lock["lock_sha256"],
        openssl_runtime_manifest_file_sha256=runtime_v01._sha256(runtime_raw),
        openssl_executable_file_sha256=openssl["executable"]["sha256"],
        openssl_config_file_sha256=openssl["config_entry"]["sha256"],
        openssl_version="UNOBSERVED_OPENSSL_VERSION",
        cryptography_version=cryptography["metadata_version"],
        python_version=python["running_process"]["version"],
    )


def test_fixed_layout_recomputes_a_sealed_non_authorizing_receipt(
    fixed_layout: tuple[Path, Path],
) -> None:
    locator = _locator(fixed_layout)
    profile = _profile(fixed_layout)
    receipt = runtime_v01.recompute_fh1_rfc3161_non_authorizing_runtime_identity_receipt_v01(
        locator=locator,
        profile=profile,
    )

    payload = json.loads(receipt.canonical_json_bytes())
    bindings = dict(receipt.bindings)
    assert payload["schema_version"] == runtime_v01.SCHEMA_VERSION
    assert payload["layout_id"] == runtime_v01.LAYOUT_ID
    assert payload["pre_capture_sha256"] == payload["post_capture_sha256"]
    assert payload["pre_post_identity_equal"] is True
    assert payload["release_manifest"]["fixed_member_count"] == 6
    assert (
        payload["runtime_manifest"]["components"]["openssl"]["provider_closure"]["file_count"] == 1
    )
    assert payload["runtime_manifest"]["components"]["openssl"]["config_closure"]["file_count"] == 2
    assert (
        payload["runtime_manifest"]["components"]["cryptography"]["rust_extension"]["relative_path"]
        == "hazmat/bindings/_rust.abi3.pyd"
    )
    assert payload["release_manifest_file"]["canonical_complete_file"] is True
    assert payload["runtime_manifest_file"]["canonical_complete_file"] is True
    assert payload["profile_comparison"]["validator_source_is_complete_validator"] is False
    profile_matches = payload["profile_comparison"]["comparisons"]
    assert profile_matches["validator_source_file_sha256"]["matches"] is True
    assert profile_matches["validator_release_manifest_file_sha256"]["matches"] is True
    assert profile_matches["portable_runtime_lock_file_sha256"]["matches"] is True
    assert profile_matches["openssl_runtime_manifest_file_sha256"]["matches"] is True
    assert profile_matches["openssl_executable_file_sha256"]["matches"] is True
    assert profile_matches["openssl_config_file_sha256"]["matches"] is True
    assert profile_matches["openssl_version"]["matches"] is False
    assert profile_matches["cryptography_version"]["matches"] is True
    assert profile_matches["python_version"]["matches"] is True
    assert bindings["production_qualified"] is False
    assert bindings["authorization_issued"] is False
    assert bindings["cryptographic_validation_performed"] is False
    assert bindings["all_declared_profile_fields_match"] is False
    assert bindings["pre_post_identity_equal"] is True
    assert bindings["portable_lock_status"] == "DRAFT_BYTES_FROZEN_NOT_STAGED"
    assert bindings["portable_lock_admission"] == "HOLD"
    assert bindings["release_manifest_sha256"] == payload["release_manifest_file"]["sha256"]
    assert bindings["runtime_manifest_sha256"] == payload["runtime_manifest_file"]["sha256"]
    assert payload["locator_identity"]["raw_paths_embedded"] is False
    assert str(fixed_layout[0]) not in receipt.canonical_json_bytes().decode("utf-8")
    assert "NON_AUTHORIZING_RECEIPT_BY_DESIGN" in bindings["failure_codes"]
    assert "OPENSSL_READ_ONLY_PROBE_NOT_PERFORMED" in bindings["failure_codes"]
    assert "REGISTERED_COMPLETE_VALIDATOR_SOURCE_NOT_PRESENT" in bindings["failure_codes"]
    assert "PYTHON_ELF_LOADER_CLOSURE_NOT_VERIFIED" in bindings["failure_codes"]
    assert "CRYPTOGRAPHY_RECORD_NOT_REPLAYED" in bindings["failure_codes"]
    assert "OPENSSL_DYNAMIC_LIBRARY_CLOSURE_NOT_VERIFIED" in bindings["failure_codes"]
    assert "OPENSSL_CONFIG_INCLUDE_SEMANTICS_NOT_REPLAYED" in bindings["failure_codes"]
    assert "OPENSSL_PROVIDER_ACTIVATION_NOT_VERIFIED" in bindings["failure_codes"]
    assert "REGISTERED_PYTHON_MODULE_MEMORY_NOT_ATTESTED" in bindings["failure_codes"]
    assert "EXECUTING_RELEASE_CODE_MEMORY_NOT_ATTESTED" in bindings["failure_codes"]
    assert "COLLECTOR_IMPORT_GRAPH_PRECEDES_IDENTITY_CAPTURE" in bindings["failure_codes"]
    assert "RUNTIME_TREE_MOUNT_BOUNDARY_NOT_VERIFIED" in bindings["failure_codes"]
    assert "RUNTIME_TREE_HARDLINK_ALIASING_NOT_EXCLUDED" in bindings["failure_codes"]
    assert "VALIDATION_OPERATION_NOT_BRACKETED" in bindings["failure_codes"]
    assert "SAME_PRIVILEGE_MODIFY_RESTORE_NOT_EXCLUDED" in bindings["failure_codes"]
    if not hasattr(os, "O_NOFOLLOW"):
        assert "DESCRIPTOR_LEVEL_NOFOLLOW_OPEN_NOT_AVAILABLE" in bindings["failure_codes"]
    assert payload["qualification"]["machine_equivalence_established"] is False
    assert payload["qualification"]["cross_machine_pooling_allowed"] is False
    assert len(receipt.sha256) == 64
    assert receipt.canonical_json_bytes().endswith(b"\n")
    assert not receipt.canonical_json_bytes().endswith(b"\n\n")


def test_fixed_layout_member_roles_are_module_owned(
    fixed_layout: tuple[Path, Path],
) -> None:
    receipt = runtime_v01.recompute_fh1_rfc3161_non_authorizing_runtime_identity_receipt_v01(
        locator=_locator(fixed_layout),
        profile=_profile(fixed_layout),
    )
    payload = json.loads(receipt.canonical_json_bytes())
    release_records = payload["release_manifest"]["records"]
    assert [item["role"] for item in release_records] == [
        "portable_runtime_lock",
        "rfc3161_plan_contract",
        "rfc3161_request_contract",
        "rfc3161_evidence_contract",
        "rfc3161_response_semantic_contract",
        "rfc3161_runtime_identity_contract",
    ]
    assert all(
        set(item) == {"role", "relative_path", "byte_count", "sha256"} for item in release_records
    )


def test_factories_reject_expected_values_argv_and_environment(
    fixed_layout: tuple[Path, Path],
) -> None:
    release_root, runtime_root = fixed_layout
    with pytest.raises(TypeError):
        runtime_v01.build_fh1_rfc3161_runtime_locator_v01(
            release_root=str(release_root),
            runtime_root=str(runtime_root),
            expected_sha256="0" * 64,
        )
    locator = _locator(fixed_layout)
    profile = _profile(fixed_layout)
    with pytest.raises(TypeError):
        runtime_v01.recompute_fh1_rfc3161_non_authorizing_runtime_identity_receipt_v01(
            locator=locator,
            profile=profile,
            argv=("version",),
        )
    with pytest.raises(TypeError):
        runtime_v01.recompute_fh1_rfc3161_non_authorizing_runtime_identity_receipt_v01(
            locator=locator,
            profile=profile,
            environment={"PATH": "candidate"},
        )


@pytest.mark.parametrize(
    ("field", "replacement"),
    (
        ("validator_source_file_sha256", "0" * 64),
        ("validator_release_manifest_file_sha256", "0" * 64),
        ("portable_runtime_lock_file_sha256", "0" * 64),
        ("openssl_runtime_manifest_file_sha256", "0" * 64),
        ("openssl_executable_file_sha256", "0" * 64),
        ("openssl_config_file_sha256", "0" * 64),
        ("cryptography_version", "0.0.0"),
        ("python_version", "0.0.0"),
    ),
)
def test_factory_profile_claims_are_compared_not_trusted(
    fixed_layout: tuple[Path, Path], field: str, replacement: str
) -> None:
    correct = _profile(fixed_layout)
    values = dict(correct.bindings)
    values[field] = replacement
    mismatched = plan_v01.build_fh1_rfc3161_validator_profile_v01(
        validator_source_file_sha256=values["validator_source_file_sha256"],
        validator_release_manifest_file_sha256=values["validator_release_manifest_file_sha256"],
        portable_runtime_lock_file_sha256=values["portable_runtime_lock_file_sha256"],
        openssl_runtime_manifest_file_sha256=values["openssl_runtime_manifest_file_sha256"],
        openssl_executable_file_sha256=values["openssl_executable_file_sha256"],
        openssl_config_file_sha256=values["openssl_config_file_sha256"],
        openssl_version=values["openssl_version"],
        cryptography_version=values["cryptography_version"],
        python_version=values["python_version"],
    )
    receipt = runtime_v01.recompute_fh1_rfc3161_non_authorizing_runtime_identity_receipt_v01(
        locator=_locator(fixed_layout),
        profile=mismatched,
    )
    payload = json.loads(receipt.canonical_json_bytes())
    assert payload["profile_comparison"]["comparisons"][field]["matches"] is False
    assert f"PROFILE_{field.upper()}_MISMATCH" in receipt.bindings["failure_codes"]
    assert receipt.bindings["production_qualified"] is False


def test_complete_manifest_file_must_equal_recomputation(
    fixed_layout: tuple[Path, Path],
) -> None:
    profile = _profile(fixed_layout)
    release_root, _ = fixed_layout
    manifest = release_root / "manifests" / "fh1_rfc3161_validator_release_manifest_v0.1.json"
    manifest.write_bytes(b"{}\n")
    with pytest.raises(
        runtime_v01.FH1ExternalAnchorRFC3161RuntimeIdentityV01Error,
        match="MANIFEST_RECOMPUTATION_MISMATCH",
    ) as captured:
        runtime_v01.recompute_fh1_rfc3161_non_authorizing_runtime_identity_receipt_v01(
            locator=_locator(fixed_layout),
            profile=profile,
        )
    assert captured.value.code == "MANIFEST_RECOMPUTATION_MISMATCH"


def test_locator_and_receipt_are_factory_only_and_sealed(
    fixed_layout: tuple[Path, Path],
) -> None:
    with pytest.raises(TypeError):
        runtime_v01.FH1RFC3161RuntimeLocatorV01()
    with pytest.raises(TypeError):
        runtime_v01.FH1RFC3161NonAuthorizingRuntimeIdentityReceiptV01()

    locator = _locator(fixed_layout)
    profile = _profile(fixed_layout)
    receipt = runtime_v01.recompute_fh1_rfc3161_non_authorizing_runtime_identity_receipt_v01(
        locator=locator,
        profile=profile,
    )
    with pytest.raises(AttributeError):
        receipt._canonical_bytes = b"{}"
    object.__setattr__(receipt, "_canonical_bytes", b"{}")
    with pytest.raises(
        runtime_v01.FH1ExternalAnchorRFC3161RuntimeIdentityV01Error,
        match="RECEIPT_SEAL",
    ):
        receipt.canonical_json_bytes()


def test_receipt_replays_the_factory_profile_seal(
    fixed_layout: tuple[Path, Path],
) -> None:
    locator = _locator(fixed_layout)
    profile = _profile(fixed_layout)
    receipt = runtime_v01.recompute_fh1_rfc3161_non_authorizing_runtime_identity_receipt_v01(
        locator=locator,
        profile=profile,
    )
    object.__setattr__(profile, "_canonical_bytes", b"{}\n")
    with pytest.raises(
        runtime_v01.FH1ExternalAnchorRFC3161RuntimeIdentityV01Error,
        match="PROFILE_SEAL",
    ) as captured:
        receipt.canonical_json_bytes()
    assert captured.value.code == "PROFILE_SEAL"


def test_relative_and_overlapping_roots_are_rejected(
    fixed_layout: tuple[Path, Path],
) -> None:
    release_root, runtime_root = fixed_layout
    with pytest.raises(
        runtime_v01.FH1ExternalAnchorRFC3161RuntimeIdentityV01Error,
        match="ROOT_PATH_NOT_ABSOLUTE",
    ):
        runtime_v01.build_fh1_rfc3161_runtime_locator_v01(
            release_root="release",
            runtime_root=str(runtime_root),
        )
    nested = release_root / "runtime"
    nested.mkdir()
    with pytest.raises(
        runtime_v01.FH1ExternalAnchorRFC3161RuntimeIdentityV01Error,
        match="LOCATOR_ROOT_OVERLAP",
    ):
        runtime_v01.build_fh1_rfc3161_runtime_locator_v01(
            release_root=str(release_root),
            runtime_root=str(nested),
        )


def test_locator_root_pair_seal_rejects_slot_replacement(
    fixed_layout: tuple[Path, Path], tmp_path: Path
) -> None:
    locator = _locator(fixed_layout)
    replacement = tmp_path / "replacement-release"
    replacement.mkdir()
    object.__setattr__(locator, "_release_root", str(replacement))
    with pytest.raises(
        runtime_v01.FH1ExternalAnchorRFC3161RuntimeIdentityV01Error,
        match="LOCATOR_SEAL",
    ) as captured:
        _ = locator.release_root
    assert captured.value.code == "LOCATOR_SEAL"


def test_tree_symlink_is_rejected(
    fixed_layout: tuple[Path, Path],
) -> None:
    _, runtime_root = fixed_layout
    profile = _profile(fixed_layout)
    link = runtime_root / "openssl" / "lib" / "ossl-modules" / "linked-provider.so"
    target = runtime_root / "openssl" / "lib" / "ossl-modules" / "default.so"
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are unavailable for this local software test")
    with pytest.raises(
        runtime_v01.FH1ExternalAnchorRFC3161RuntimeIdentityV01Error,
        match="TREE_LINK_FORBIDDEN|PATH_LINK_FORBIDDEN",
    ):
        runtime_v01.recompute_fh1_rfc3161_non_authorizing_runtime_identity_receipt_v01(
            locator=_locator(fixed_layout),
            profile=profile,
        )


def test_current_lock_cannot_be_promoted_in_place(
    fixed_layout: tuple[Path, Path],
) -> None:
    release_root, _ = fixed_layout
    profile = _profile(fixed_layout)
    path = (
        release_root / "configs" / "environments" / "common_linux_portable_runtime_lock_v0.2.json"
    )
    lock = json.loads(path.read_bytes())
    lock["status"] = "PRODUCTION"
    lock["formal_eligible"] = True
    lock["research_execution_authorized"] = True
    lock["admission"]["decision"] = "ADMIT"
    path.write_text(json.dumps(lock), encoding="utf-8")
    with pytest.raises(
        runtime_v01.FH1ExternalAnchorRFC3161RuntimeIdentityV01Error,
        match="LOCK_FROZEN_FILE_IDENTITY",
    ) as captured:
        runtime_v01.recompute_fh1_rfc3161_non_authorizing_runtime_identity_receipt_v01(
            locator=_locator(fixed_layout),
            profile=profile,
        )
    assert captured.value.code == "LOCK_FROZEN_FILE_IDENTITY"


def test_pre_post_capture_drift_fails_closed(
    fixed_layout: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    profile = _profile(fixed_layout)
    original = runtime_v01._capture
    calls = 0

    def drifting_capture(
        locator: runtime_v01.FH1RFC3161RuntimeLocatorV01,
    ) -> dict[str, object]:
        nonlocal calls
        calls += 1
        captured = original(locator)
        if calls == 2:
            captured["capture_sha256"] = "0" * 64
        return captured

    monkeypatch.setattr(runtime_v01, "_capture", drifting_capture)
    with pytest.raises(
        runtime_v01.FH1ExternalAnchorRFC3161RuntimeIdentityV01Error,
        match="PRE_POST_IDENTITY_DRIFT",
    ):
        runtime_v01.recompute_fh1_rfc3161_non_authorizing_runtime_identity_receipt_v01(
            locator=_locator(fixed_layout),
            profile=profile,
        )


def test_same_handle_second_read_difference_fails_closed(
    fixed_layout: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    profile = _profile(fixed_layout)
    original = runtime_v01._pread_exact
    calls = 0

    def differing_read(descriptor: int, byte_count: int, offset: int) -> bytes:
        nonlocal calls
        calls += 1
        raw = original(descriptor, byte_count, offset)
        if calls == 2:
            return bytes([raw[0] ^ 1]) + raw[1:]
        return raw

    monkeypatch.setattr(runtime_v01, "_pread_exact", differing_read)
    with pytest.raises(
        runtime_v01.FH1ExternalAnchorRFC3161RuntimeIdentityV01Error,
        match="FILE_DRIFT",
    ):
        runtime_v01.recompute_fh1_rfc3161_non_authorizing_runtime_identity_receipt_v01(
            locator=_locator(fixed_layout),
            profile=profile,
        )


def test_tree_aggregate_limit_is_checked_before_oversized_work(
    fixed_layout: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, runtime_root = fixed_layout
    reads = 0
    original = runtime_v01._read_stable_regular_file

    def counted_read(
        path: str,
        *,
        label: str,
        maximum_bytes: int = runtime_v01.MAX_FILE_BYTES,
        expected_stat: os.stat_result | None = None,
    ) -> bytes:
        nonlocal reads
        reads += 1
        return original(
            path,
            label=label,
            maximum_bytes=maximum_bytes,
            expected_stat=expected_stat,
        )

    monkeypatch.setattr(runtime_v01, "MAX_TREE_TOTAL_BYTES", 1)
    monkeypatch.setattr(runtime_v01, "_read_stable_regular_file", counted_read)
    with pytest.raises(
        runtime_v01.FH1ExternalAnchorRFC3161RuntimeIdentityV01Error,
        match="TREE_TOTAL_BYTES",
    ) as captured:
        runtime_v01._tree_manifest(
            str(runtime_root),
            role="test_provider_tree",
            relative_path="openssl/lib/ossl-modules",
        )
    assert captured.value.code == "TREE_TOTAL_BYTES"
    assert reads == 0


def test_tree_entry_cap_stops_after_first_excess_entry(
    fixed_layout: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, runtime_root = fixed_layout
    tree_root = runtime_root / "openssl" / "config"
    original_scandir = runtime_v01.os.scandir
    snapshot = list(original_scandir(tree_root))
    consumed = 0

    class BoundedScanner:
        def __enter__(self) -> BoundedScanner:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def __iter__(self) -> BoundedScanner:
            return self

        def __next__(self) -> os.DirEntry[str]:
            nonlocal consumed
            if not snapshot:
                raise StopIteration
            consumed += 1
            return snapshot.pop(0)

    monkeypatch.setattr(runtime_v01, "MAX_TREE_ENTRIES", 0)
    monkeypatch.setattr(runtime_v01.os, "scandir", lambda _path: BoundedScanner())
    with pytest.raises(
        runtime_v01.FH1ExternalAnchorRFC3161RuntimeIdentityV01Error,
        match="TREE_ENTRY_COUNT",
    ) as captured:
        runtime_v01._tree_manifest(
            str(runtime_root),
            role="test_config_tree",
            relative_path="openssl/config",
        )
    assert captured.value.code == "TREE_ENTRY_COUNT"
    assert consumed == 1


def test_tree_file_cap_is_checked_before_file_read(
    fixed_layout: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, runtime_root = fixed_layout
    reads = 0
    original = runtime_v01._read_stable_regular_file

    def counted_read(
        path: str,
        *,
        label: str,
        maximum_bytes: int = runtime_v01.MAX_FILE_BYTES,
        expected_stat: os.stat_result | None = None,
    ) -> bytes:
        nonlocal reads
        reads += 1
        return original(
            path,
            label=label,
            maximum_bytes=maximum_bytes,
            expected_stat=expected_stat,
        )

    monkeypatch.setattr(runtime_v01, "MAX_TREE_FILES", 0)
    monkeypatch.setattr(runtime_v01, "_read_stable_regular_file", counted_read)
    with pytest.raises(
        runtime_v01.FH1ExternalAnchorRFC3161RuntimeIdentityV01Error,
        match="TREE_FILE_COUNT",
    ) as captured:
        runtime_v01._tree_manifest(
            str(runtime_root),
            role="test_provider_tree",
            relative_path="openssl/lib/ossl-modules",
        )
    assert captured.value.code == "TREE_FILE_COUNT"
    assert reads == 0


def test_tree_descriptor_identity_rejects_stale_entry_stat(
    fixed_layout: tuple[Path, Path],
) -> None:
    _, runtime_root = fixed_layout
    path = runtime_root / "openssl" / "lib" / "ossl-modules" / "default.so"
    expected = path.stat(follow_symlinks=False)
    path.write_bytes(path.read_bytes() + b"-changed-after-stat")
    with pytest.raises(
        runtime_v01.FH1ExternalAnchorRFC3161RuntimeIdentityV01Error,
        match="FILE_PATH_DRIFT",
    ) as captured:
        runtime_v01._read_stable_regular_file(
            str(path),
            label="stale-entry",
            expected_stat=expected,
        )
    assert captured.value.code == "FILE_PATH_DRIFT"


def test_queued_directory_is_revalidated_before_scan(
    fixed_layout: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, runtime_root = fixed_layout
    tree_root = runtime_root / "openssl" / "lib" / "ossl-modules"
    child = tree_root / "nested"
    child.mkdir()
    (child / "original.so").write_bytes(b"original")
    moved = tree_root / "nested-before-replacement"
    original_stat = runtime_v01.os.stat
    replaced = False

    def replacing_stat(
        path: str | bytes | os.PathLike[str] | os.PathLike[bytes],
        *,
        dir_fd: int | None = None,
        follow_symlinks: bool = True,
    ) -> os.stat_result:
        nonlocal replaced
        measured = original_stat(path, dir_fd=dir_fd, follow_symlinks=follow_symlinks)
        if not replaced and os.path.normcase(os.fspath(path)) == os.path.normcase(str(child)):
            replaced = True
            child.rename(moved)
            child.mkdir()
            (child / "outside.bin").write_bytes(b"replacement")
        return measured

    monkeypatch.setattr(runtime_v01.os, "stat", replacing_stat)
    with pytest.raises(
        runtime_v01.FH1ExternalAnchorRFC3161RuntimeIdentityV01Error,
        match="TREE_DIRECTORY_DRIFT",
    ) as captured:
        runtime_v01._tree_manifest(
            str(runtime_root),
            role="test_provider_tree",
            relative_path="openssl/lib/ossl-modules",
        )
    assert replaced is True
    assert captured.value.code == "TREE_DIRECTORY_DRIFT"


def test_fstat_failure_stays_in_domain(
    fixed_layout: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, runtime_root = fixed_layout
    path = runtime_root / "openssl" / "lib" / "libcrypto.so.3"

    def failed_fstat(_descriptor: int) -> os.stat_result:
        raise OSError("synthetic fstat failure")

    monkeypatch.setattr(runtime_v01.os, "fstat", failed_fstat)
    with pytest.raises(
        runtime_v01.FH1ExternalAnchorRFC3161RuntimeIdentityV01Error,
        match="FILE_STAT",
    ) as captured:
        runtime_v01._read_stable_regular_file(str(path), label="fstat-domain")
    assert captured.value.code == "FILE_STAT"


def test_path_stat_failure_stays_in_domain(
    fixed_layout: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, runtime_root = fixed_layout
    path = runtime_root / "openssl" / "lib" / "libcrypto.so.3"

    def failed_stat(
        _path: str | bytes | os.PathLike[str] | os.PathLike[bytes],
        *,
        dir_fd: int | None = None,
        follow_symlinks: bool = True,
    ) -> os.stat_result:
        raise OSError("synthetic path stat failure")

    monkeypatch.setattr(runtime_v01.os, "stat", failed_stat)
    with pytest.raises(
        runtime_v01.FH1ExternalAnchorRFC3161RuntimeIdentityV01Error,
        match="FILE_PATH_STAT",
    ) as captured:
        runtime_v01._read_stable_regular_file(str(path), label="path-stat-domain")
    assert captured.value.code == "FILE_PATH_STAT"


def test_file_path_is_revalidated_after_descriptor_reads(
    fixed_layout: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, runtime_root = fixed_layout
    path = runtime_root / "openssl" / "lib" / "libcrypto.so.3"
    original_stat = runtime_v01.os.stat
    path_calls = 0

    def mutate_before_final_path_stat(
        candidate: str | bytes | os.PathLike[str] | os.PathLike[bytes],
        *,
        dir_fd: int | None = None,
        follow_symlinks: bool = True,
    ) -> os.stat_result:
        nonlocal path_calls
        if os.path.normcase(os.fspath(candidate)) == os.path.normcase(str(path)):
            path_calls += 1
            if path_calls == 2:
                path.write_bytes(path.read_bytes() + b"-changed-after-descriptor-reads")
        return original_stat(candidate, dir_fd=dir_fd, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(runtime_v01.os, "stat", mutate_before_final_path_stat)
    with pytest.raises(
        runtime_v01.FH1ExternalAnchorRFC3161RuntimeIdentityV01Error,
        match="FILE_PATH_DRIFT",
    ) as captured:
        runtime_v01._read_stable_regular_file(str(path), label="final-path-drift")
    assert path_calls == 2
    assert captured.value.code == "FILE_PATH_DRIFT"


def test_running_python_uses_os_process_image_not_mutable_sys_claim(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    baseline = runtime_v01._running_python_record()
    monkeypatch.setattr(runtime_v01.sys, "executable", str(Path(__file__).resolve()))
    replay = runtime_v01._running_python_record()
    assert replay["executable_identity_source"] in {
        "WINDOWS_GET_MODULE_FILE_NAME_W",
        "LINUX_PROC_SELF_EXE",
    }
    assert replay["executable_sha256"] == baseline["executable_sha256"]
    assert replay["executable_byte_count"] == baseline["executable_byte_count"]
    assert replay["executable_realpath_sha256"] == baseline["executable_realpath_sha256"]
    assert replay["reported_sys_executable_path_matches_process_image"] is False


def test_process_image_realpath_failure_stays_in_domain(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        runtime_v01.os.path,
        "realpath",
        lambda _path: (_ for _ in ()).throw(OSError("synthetic realpath failure")),
    )
    with pytest.raises(
        runtime_v01.FH1ExternalAnchorRFC3161RuntimeIdentityV01Error,
        match="PYTHON_EXECUTABLE_IDENTITY_UNAVAILABLE",
    ) as captured:
        runtime_v01._actual_process_executable()
    assert captured.value.code == "PYTHON_EXECUTABLE_IDENTITY_UNAVAILABLE"


def test_running_python_metadata_query_failure_stays_in_domain(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        runtime_v01.platform,
        "python_version",
        lambda: (_ for _ in ()).throw(OSError("synthetic Python query failure")),
    )
    with pytest.raises(
        runtime_v01.FH1ExternalAnchorRFC3161RuntimeIdentityV01Error,
        match="PYTHON_RUNTIME_QUERY",
    ) as captured:
        runtime_v01._running_python_record()
    assert captured.value.code == "PYTHON_RUNTIME_QUERY"


def test_observed_origin_must_match_the_exact_component_role(
    fixed_layout: tuple[Path, Path],
) -> None:
    _, runtime_root = fixed_layout
    tree_root = runtime_root / "python/lib/python3.11/site-packages/cryptography"
    package_path = tree_root / "__init__.py"
    raw = package_path.read_bytes()
    records = {
        "__init__.py": {
            "relative_path": "__init__.py",
            "byte_count": len(raw),
            "sha256": runtime_v01._sha256(raw),
        }
    }
    record = runtime_v01._observed_origin_record(
        str(package_path),
        tree_root=str(tree_root),
        records_by_path=records,
        expected_relative_path="hazmat/bindings/_rust.abi3.pyd",
        label="synthetic Rust role",
    )
    assert record["relative_path"] == "__init__.py"
    assert record["within_layout_tree"] is True
    assert record["matches_manifest_record"] is False


def test_cryptography_observation_never_imports_unloaded_modules(
    fixed_layout: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, runtime_root = fixed_layout
    tree = runtime_v01._tree_manifest(
        str(runtime_root),
        role="cryptography_package_tree",
        relative_path="python/lib/python3.11/site-packages/cryptography",
    )
    monkeypatch.delitem(runtime_v01.sys.modules, "cryptography", raising=False)
    monkeypatch.delitem(
        runtime_v01.sys.modules,
        "cryptography.hazmat.bindings._rust",
        raising=False,
    )
    observed = runtime_v01._cryptography_sys_modules_observation(
        str(runtime_root),
        tree_manifest=tree,
        rust_relative_path="hazmat/bindings/_rust.abi3.pyd",
        layout_metadata_version="46.0.7",
    )
    assert observed["observation_mode"] == "PASSIVE_SYS_MODULES_ONLY_NO_IMPORT"
    assert observed["all_required_module_objects_registered"] is False
    assert observed["registered_module_execution_established"] is False
    assert observed["loaded_memory_attested"] is False
    assert observed["package_origin"]["resolved"] is False
    assert observed["rust_origin"]["resolved"] is False
    assert "cryptography" not in runtime_v01.sys.modules
    assert "cryptography.hazmat.bindings._rust" not in runtime_v01.sys.modules


def test_nonmodule_sys_module_objects_are_rejected(
    fixed_layout: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, runtime_root = fixed_layout
    tree = runtime_v01._tree_manifest(
        str(runtime_root),
        role="cryptography_package_tree",
        relative_path="python/lib/python3.11/site-packages/cryptography",
    )
    monkeypatch.setitem(runtime_v01.sys.modules, "cryptography", object())
    monkeypatch.setitem(
        runtime_v01.sys.modules,
        "cryptography.hazmat.bindings._rust",
        object(),
    )
    with pytest.raises(
        runtime_v01.FH1ExternalAnchorRFC3161RuntimeIdentityV01Error,
        match="OBSERVED_CRYPTOGRAPHY_MODULE_IDENTITY",
    ) as captured:
        runtime_v01._cryptography_sys_modules_observation(
            str(runtime_root),
            tree_manifest=tree,
            rust_relative_path="hazmat/bindings/_rust.abi3.pyd",
            layout_metadata_version="46.0.7",
        )
    assert captured.value.code == "OBSERVED_CRYPTOGRAPHY_MODULE_IDENTITY"


def test_exact_module_metadata_is_not_mislabeled_as_execution_or_memory_attestation(
    fixed_layout: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, runtime_root = fixed_layout
    tree = runtime_v01._tree_manifest(
        str(runtime_root),
        role="cryptography_package_tree",
        relative_path="python/lib/python3.11/site-packages/cryptography",
    )
    tree_root = runtime_root / "python/lib/python3.11/site-packages/cryptography"
    package_path = tree_root / "__init__.py"
    rust_path = tree_root / "hazmat/bindings/_rust.abi3.pyd"
    package = ModuleType("cryptography")
    package.__file__ = str(package_path)
    package.__spec__ = ModuleSpec("cryptography", loader=None, origin=str(package_path))
    package.__version__ = "46.0.7"
    rust = ModuleType("cryptography.hazmat.bindings._rust")
    rust.__file__ = str(rust_path)
    rust.__spec__ = ModuleSpec(
        "cryptography.hazmat.bindings._rust",
        loader=None,
        origin=str(rust_path),
    )
    monkeypatch.setitem(runtime_v01.sys.modules, "cryptography", package)
    monkeypatch.setitem(
        runtime_v01.sys.modules,
        "cryptography.hazmat.bindings._rust",
        rust,
    )
    observed = runtime_v01._cryptography_sys_modules_observation(
        str(runtime_root),
        tree_manifest=tree,
        rust_relative_path="hazmat/bindings/_rust.abi3.pyd",
        layout_metadata_version="46.0.7",
    )
    assert observed["all_required_module_objects_registered"] is True
    assert observed["observed_module_version_matches_layout_metadata"] is True
    assert observed["package_origin"]["matches_manifest_record"] is True
    assert observed["rust_origin"]["matches_manifest_record"] is True
    assert observed["registered_module_execution_established"] is False
    assert observed["loaded_memory_attested"] is False


def test_passive_module_observation_does_not_invoke_module_getattr(
    fixed_layout: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, runtime_root = fixed_layout
    tree = runtime_v01._tree_manifest(
        str(runtime_root),
        role="cryptography_package_tree",
        relative_path="python/lib/python3.11/site-packages/cryptography",
    )
    tree_root = runtime_root / "python/lib/python3.11/site-packages/cryptography"
    package_path = tree_root / "__init__.py"
    rust_path = tree_root / "hazmat/bindings/_rust.abi3.pyd"
    calls = 0

    def forbidden_getattr(_name: str) -> object:
        nonlocal calls
        calls += 1
        raise AssertionError("module __getattr__ must not run")

    package = ModuleType("cryptography")
    package.__dict__.update(
        {
            "__file__": str(package_path),
            "__spec__": ModuleSpec("cryptography", loader=None, origin=str(package_path)),
            "__version__": "46.0.7",
            "__getattr__": forbidden_getattr,
        }
    )
    rust = ModuleType("cryptography.hazmat.bindings._rust")
    rust.__dict__.update(
        {
            "__file__": str(rust_path),
            "__spec__": ModuleSpec(
                "cryptography.hazmat.bindings._rust",
                loader=None,
                origin=str(rust_path),
            ),
            "__getattr__": forbidden_getattr,
        }
    )
    monkeypatch.setitem(runtime_v01.sys.modules, "cryptography", package)
    monkeypatch.setitem(
        runtime_v01.sys.modules,
        "cryptography.hazmat.bindings._rust",
        rust,
    )
    observed = runtime_v01._cryptography_sys_modules_observation(
        str(runtime_root),
        tree_manifest=tree,
        rust_relative_path="hazmat/bindings/_rust.abi3.pyd",
        layout_metadata_version="46.0.7",
    )
    assert calls == 0
    assert observed["all_required_module_objects_registered"] is True
    assert observed["registered_module_execution_established"] is False
    assert observed["loaded_memory_attested"] is False


def test_observed_origin_invalid_path_stays_in_domain(
    fixed_layout: tuple[Path, Path],
) -> None:
    _, runtime_root = fixed_layout
    tree_root = runtime_root / "python/lib/python3.11/site-packages/cryptography"
    with pytest.raises(
        runtime_v01.FH1ExternalAnchorRFC3161RuntimeIdentityV01Error,
        match="OBSERVED_ORIGIN_PATH_ENCODING",
    ) as captured:
        runtime_v01._observed_origin_record(
            f"{tree_root / '__init__.py'}\x00tail",
            tree_root=str(tree_root),
            records_by_path={},
            expected_relative_path="__init__.py",
            label="invalid observed origin",
        )
    assert captured.value.code == "OBSERVED_ORIGIN_PATH_ENCODING"


def test_root_realpath_failure_stays_in_domain(
    fixed_layout: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    release_root, _ = fixed_layout
    monkeypatch.setattr(
        runtime_v01.os.path,
        "realpath",
        lambda _path: (_ for _ in ()).throw(OSError("synthetic root realpath failure")),
    )
    with pytest.raises(
        runtime_v01.FH1ExternalAnchorRFC3161RuntimeIdentityV01Error,
        match="ROOT_RESOLUTION",
    ) as captured:
        runtime_v01._normalized_absolute_root(str(release_root), label="release_root")
    assert captured.value.code == "ROOT_RESOLUTION"


def test_tree_entry_name_encoding_failure_stays_in_domain() -> None:
    with pytest.raises(
        runtime_v01.FH1ExternalAnchorRFC3161RuntimeIdentityV01Error,
        match="TREE_ENTRY_NAME",
    ) as captured:
        runtime_v01._safe_entry_name("\udcff")
    assert captured.value.code == "TREE_ENTRY_NAME"


@pytest.mark.skipif(os.name == "nt", reason="POSIX treats backslash as a filename character")
def test_posix_path_components_preserve_literal_backslash(tmp_path: Path) -> None:
    literal = tmp_path / "literal\\backslash"
    child = literal / "child"
    child.mkdir(parents=True)
    components = runtime_v01._path_components(str(child))
    assert str(literal) in components
    assert str(child) in components
    assert str(tmp_path / "literal" / "backslash") not in components


@pytest.mark.parametrize(
    "name", ("tab\tname", "escape\x1bname", "rtl\u202ename", "zero\u200bwidth")
)
def test_tree_entry_name_rejects_control_and_format_characters(name: str) -> None:
    with pytest.raises(
        runtime_v01.FH1ExternalAnchorRFC3161RuntimeIdentityV01Error,
        match="TREE_ENTRY_NAME",
    ) as captured:
        runtime_v01._safe_entry_name(name)
    assert captured.value.code == "TREE_ENTRY_NAME"


def test_machine_profile_encoding_failure_stays_in_domain(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(runtime_v01.platform, "node", lambda: "bad\udcffhost")
    with pytest.raises(
        runtime_v01.FH1ExternalAnchorRFC3161RuntimeIdentityV01Error,
        match="MACHINE_PROFILE_ENCODING",
    ) as captured:
        runtime_v01._machine_profile()
    assert captured.value.code == "MACHINE_PROFILE_ENCODING"


def test_machine_profile_query_failure_stays_in_domain(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        runtime_v01.platform,
        "node",
        lambda: (_ for _ in ()).throw(OSError("synthetic platform query failure")),
    )
    with pytest.raises(
        runtime_v01.FH1ExternalAnchorRFC3161RuntimeIdentityV01Error,
        match="MACHINE_PROFILE_QUERY",
    ) as captured:
        runtime_v01._machine_profile()
    assert captured.value.code == "MACHINE_PROFILE_QUERY"


def test_public_surface_has_no_validation_or_report_issuer() -> None:
    assert "VALID" not in runtime_v01.__all__
    assert not any("report" in name.lower() for name in runtime_v01.__all__)
    assert not any("validate" in name.lower() for name in runtime_v01.__all__)
    assert "ssl" not in runtime_v01.__dict__
    assert runtime_v01.FH1RFC3161NonAuthorizingRuntimeIdentityReceiptV01.__doc__ is not None


def test_paths_must_have_exact_string_type(fixed_layout: tuple[Path, Path]) -> None:
    release_root, runtime_root = fixed_layout
    with pytest.raises(TypeError, match="exact type str"):
        runtime_v01.build_fh1_rfc3161_runtime_locator_v01(
            release_root=release_root,
            runtime_root=str(runtime_root),
        )


def test_receipt_bytes_do_not_embed_raw_hostname(fixed_layout: tuple[Path, Path]) -> None:
    receipt = runtime_v01.recompute_fh1_rfc3161_non_authorizing_runtime_identity_receipt_v01(
        locator=_locator(fixed_layout),
        profile=_profile(fixed_layout),
    )
    hostname = os.uname().nodename if hasattr(os, "uname") else os.environ.get("COMPUTERNAME", "")
    if hostname:
        assert hostname.encode() not in receipt.canonical_json_bytes()

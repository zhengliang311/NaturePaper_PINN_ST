from __future__ import annotations

import ast
import base64
import copy
import csv
import hashlib
import io
import os
import stat
import struct
import tarfile
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from scripts.remote import inspect_portable_artifact_archives_v01 as inspector
from scripts.remote import verify_common_linux_portable_runtime_v02 as portable_verifier
from scripts.remote import verify_portable_artifact_static_inspection_v01 as inspection_verifier

ROOT = Path(__file__).resolve().parents[2]
CONTRACT_PATH = ROOT / "configs/environments/portable_artifact_static_inspection_contract_v0.1.json"
PORTABLE_PATH = ROOT / "configs/environments/common_linux_portable_runtime_lock_v0.2.json"
INSPECTOR_PATH = ROOT / "scripts/remote/inspect_portable_artifact_archives_v01.py"
VERIFIER_PATH = ROOT / "scripts/remote/verify_portable_artifact_static_inspection_v01.py"
DOC_PATH = ROOT / "docs/reproducibility/portable_artifact_static_inspection_v0.1.md"


def _contract() -> dict[str, Any]:
    return inspector._validate_contract(CONTRACT_PATH.read_bytes())


def _limits(**updates: int) -> dict[str, int]:
    value = copy.deepcopy(_contract()["archive_limits"])
    value.update(updates)
    return value


def _record_hash(raw: bytes) -> str:
    encoded = base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).rstrip(b"=").decode()
    return "sha256=" + encoded


def _wheel_bytes(
    *,
    metadata: bytes | None = None,
    wheel_metadata: bytes | None = None,
    additions: dict[str, bytes] | None = None,
    modes: dict[str, int] | None = None,
    record_mutator: Callable[[list[list[str]]], None] | None = None,
    compression: int = zipfile.ZIP_DEFLATED,
    first_extra: bytes = b"",
) -> bytes:
    files: dict[str, bytes] = {
        "demo/__init__.py": b"value = 1\n",
        "demo-1.0.dist-info/METADATA": metadata
        or b"Metadata-Version: 2.1\nName: demo\nVersion: 1.0\n",
        "demo-1.0.dist-info/WHEEL": wheel_metadata
        or b"Wheel-Version: 1.0\nGenerator: tests\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
    }
    if additions:
        files.update(additions)
    rows = [[path, _record_hash(raw), str(len(raw))] for path, raw in files.items()]
    rows.append(["demo-1.0.dist-info/RECORD", "", ""])
    if record_mutator:
        record_mutator(rows)
    record_text = io.StringIO(newline="")
    csv.writer(record_text, lineterminator="\n").writerows(rows)
    files["demo-1.0.dist-info/RECORD"] = record_text.getvalue().encode()
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        for index, (path, raw) in enumerate(files.items()):
            info = zipfile.ZipInfo(path)
            info.create_system = 3
            info.compress_type = compression
            info.external_attr = ((modes or {}).get(path, stat.S_IFREG | 0o644)) << 16
            if index == 0:
                info.extra = first_extra
            archive.writestr(info, raw)
    return output.getvalue()


def _inspect_wheel(
    raw: bytes, filename: str = "demo-1.0-py3-none-any.whl", limits: dict[str, int] | None = None
) -> dict[str, Any]:
    return inspector.inspect_wheel_file(
        io.BytesIO(raw),
        len(raw),
        filename,
        limits or _limits(),
        _contract()["zip_policy"],
    )


def _wheel_with_raw_deflate_trailer(trailer: bytes) -> bytes:
    raw = bytearray(_wheel_bytes(compression=zipfile.ZIP_DEFLATED))
    with zipfile.ZipFile(io.BytesIO(raw), "r") as archive:
        infos = archive.infolist()
        old_central_offset = archive.start_dir
    final_info = infos[-1]
    assert final_info.compress_type == zipfile.ZIP_DEFLATED
    raw[old_central_offset:old_central_offset] = trailer
    struct.pack_into(
        "<I",
        raw,
        final_info.header_offset + 18,
        final_info.compress_size + len(trailer),
    )
    new_central_offset = old_central_offset + len(trailer)
    position = new_central_offset
    while raw[position : position + 4] == inspector.CENTRAL_ZIP_SIGNATURE:
        fields = inspector.CENTRAL_ZIP_HEADER.unpack_from(raw, position)
        name_length, extra_length, comment_length = fields[10:13]
        if fields[16] == final_info.header_offset:
            struct.pack_into(
                "<I",
                raw,
                position + 20,
                final_info.compress_size + len(trailer),
            )
        position += inspector.CENTRAL_ZIP_HEADER.size + name_length + extra_length + comment_length
    assert raw[position : position + 4] == inspector.ZIP_EOCD_SIGNATURE
    struct.pack_into("<I", raw, position + 16, new_central_offset)
    return bytes(raw)


def _tar_bytes(entries: list[dict[str, Any]], mode: str = "w:gz") -> bytes:
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode=mode, format=tarfile.PAX_FORMAT) as archive:
        for entry in entries:
            info = tarfile.TarInfo(entry["name"])
            info.mode = entry.get("mode", 0o644)
            info.type = entry.get("type", tarfile.REGTYPE)
            info.linkname = entry.get("linkname", "")
            info.pax_headers = entry.get("pax_headers", {})
            raw = entry.get("data", b"")
            if info.type in {tarfile.REGTYPE, tarfile.AREGTYPE}:
                info.size = len(raw)
                archive.addfile(info, io.BytesIO(raw))
            else:
                info.size = entry.get("size", 0)
                archive.addfile(info)
    return output.getvalue()


def _inspect_tar(raw: bytes, limits: dict[str, int] | None = None) -> dict[str, Any]:
    return inspector.inspect_tar_file(
        io.BytesIO(raw), len(raw), limits or _limits(), _contract()["tar_policy"]
    )


def _must_fail(function: Callable[[], Any]) -> None:
    with pytest.raises(inspector.StaticInspectionError):
        function()


def test_contract_and_42_artifact_authority_are_exactly_bound() -> None:
    contract_raw = CONTRACT_PATH.read_bytes()
    assert hashlib.sha256(contract_raw).hexdigest() == inspector.CONTRACT_SHA256
    contract = inspector._validate_contract(contract_raw)
    assert contract["archive_limits"]["maximum_zip_central_directory_bytes"] == 67_108_864
    assert "SCHILY.filetype" in contract["tar_policy"]["dangerous_pax_prefixes"]
    assert contract["filesystem_input_policy"] == {
        "nofollow_open_required": True,
        "nonblocking_open_before_fstat_required": True,
        "parent_directory_descriptor_relative_open_required": True,
        "stable_fstat_before_after_required": True,
        "unique_regular_file_required": True,
    }
    assert contract["verification_replay_policy"] == {
        "expected_inspector_source_sha256_must_be_pinned_before_exec": True,
        "independent_parser_implementation_claimed": False,
        "replay_kind": "SAME_PINNED_INSPECTOR_IMPLEMENTATION",
    }
    assert (
        hashlib.sha256(PORTABLE_PATH.read_bytes()).hexdigest() == inspector.PORTABLE_CONTRACT_SHA256
    )
    portable, manifest = portable_verifier.validate_contract_bytes(PORTABLE_PATH.read_bytes())
    manifest_raw = inspector.canonical_json_bytes(manifest)
    observed, total_bytes = inspector._validate_stage_manifest(manifest_raw, _limits())
    assert portable["formal_eligible"] is False
    assert len(observed["artifacts"]) == 42
    assert total_bytes == sum(item["size_bytes"] for item in manifest["artifacts"])
    assert hashlib.sha256(manifest_raw).hexdigest() == inspector.STAGE_MANIFEST_SHA256


def test_actual_largest_848725913_byte_artifact_is_inside_contract_limit() -> None:
    _, manifest = portable_verifier.validate_contract_bytes(PORTABLE_PATH.read_bytes())
    maximum = max(item["size_bytes"] for item in manifest["artifacts"])
    assert maximum == 848_725_913
    assert maximum <= _limits()["maximum_artifact_size_bytes"]


def test_inspector_and_verifier_parse_as_python36_and_use_only_stdlib_boundary() -> None:
    assert hashlib.sha256(INSPECTOR_PATH.read_bytes()).hexdigest() == (
        inspection_verifier.EXPECTED_INSPECTOR_SOURCE_SHA256
    )
    assert inspection_verifier.INSPECTOR_SOURCE_SHA256 == (
        inspection_verifier.EXPECTED_INSPECTOR_SOURCE_SHA256
    )
    forbidden_import_roots = {
        "numpy",
        "pandas",
        "requests",
        "scipy",
        "socket",
        "subprocess",
        "torch",
        "traci",
        "urllib",
    }
    forbidden_calls = {"extract", "extractall", "extractfile", "getmembers"}
    for path in (INSPECTOR_PATH, VERIFIER_PATH):
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path), feature_version=(3, 6))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                assert node.func.attr not in forbidden_calls
        assert not (imported & forbidden_import_roots)


def test_same_implementation_verifier_requires_external_hashes_and_exact_replay(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inspection_raw = inspector.canonical_json_bytes(
        {
            "artifact_count": 42,
            "artifacts": [{} for _ in range(42)],
            "blockers": ["FORMAL_RUNTIME_ADMISSION_NOT_IMPLEMENTED"],
            "claims": {"archive_extraction_performed": False},
            "formal_eligible": False,
            "research_execution_authorized": False,
            "schema_version": inspector.INSPECTION_SCHEMA,
            "status": "PASS_STATIC_INSPECTION_ONLY",
        }
    )
    operation_raw = inspector.canonical_json_bytes(
        {
            "claims": {"subprocess_started": False},
            "formal_eligible": False,
            "inspection_receipt_sha256": hashlib.sha256(inspection_raw).hexdigest(),
            "nofollow_open_required_and_used": True,
            "nonblocking_open_before_fstat_required_and_used": True,
            "parent_directory_descriptor_relative_open_required_and_used": True,
            "research_execution_authorized": False,
            "schema_version": inspector.OPERATION_SCHEMA,
            "stable_fstat_replay_performed": True,
        }
    )
    monkeypatch.setattr(
        inspection_verifier.inspector,
        "inspect_bundle",
        lambda *args: (inspection_raw, operation_raw),
    )
    report = inspection_verifier.verify_inspection(
        b"contract",
        b"portable",
        b"manifest",
        b"bundle receipt",
        "0" * 64,
        b"bundle report",
        "1" * 64,
        "/synthetic/bundle",
        inspection_raw,
        hashlib.sha256(inspection_raw).hexdigest(),
        operation_raw,
        hashlib.sha256(operation_raw).hexdigest(),
    )
    assert report["artifact_count"] == 42
    assert report["static_inspection_replay_passed"] is True
    assert report["configuration_independence_proven"] is False
    assert report["formal_eligible"] is False
    assert report["independent_parser_implementation_replay_passed"] is False
    assert report["replay_implementation_relationship"] == ("SAME_PINNED_INSPECTOR_IMPLEMENTATION")
    assert report["same_implementation_replay_passed"] is True
    with pytest.raises(inspection_verifier.inspector.StaticInspectionError):
        inspection_verifier.verify_inspection(
            b"contract",
            b"portable",
            b"manifest",
            b"bundle receipt",
            "0" * 64,
            b"bundle report",
            "1" * 64,
            "/synthetic/bundle",
            inspection_raw + b"tamper",
            hashlib.sha256(inspection_raw).hexdigest(),
            operation_raw,
            hashlib.sha256(operation_raw).hexdigest(),
        )


def test_valid_wheel_passes_full_identity_record_crc_and_sha_replay() -> None:
    result = _inspect_wheel(_wheel_bytes())
    assert result["archive_type"] == "WHEEL_ZIP"
    assert result["member_count"] == 4
    assert result["wheel_identity"]["metadata_name"] == "demo"
    assert result["wheel_identity"]["wheel_tags"] == ["py3-none-any"]
    assert result["elf_candidates"] == []


def test_wheel_elf_candidate_is_recorded_without_loading() -> None:
    result = _inspect_wheel(_wheel_bytes(additions={"demo/native.so": b"\x7fELFpayload"}))
    assert [item["path"] for item in result["elf_candidates"]] == ["demo/native.so"]


def test_structured_extra_parser_does_not_false_match_zip64_bytes_inside_other_field() -> None:
    extra = struct.pack("<HH", 0xCAFE, 2) + b"\x01\x00"
    assert _inspect_wheel(_wheel_bytes(first_extra=extra))["member_count"] == 4


@pytest.mark.parametrize(
    "unsafe_path",
    ["../escape", "/absolute", "pkg\\backslash", "pkg/./alias", "pkg/new\nline"],
)
def test_wheel_rejects_unsafe_member_paths(unsafe_path: str) -> None:
    raw = _wheel_bytes(additions={unsafe_path: b"x"})
    _must_fail(lambda: _inspect_wheel(raw))


def test_path_validator_rejects_nul_without_zipfile_truncation_ambiguity() -> None:
    _must_fail(lambda: inspector._normalized_archive_path("pkg/a\x00b", "path", 4096))


def test_wheel_rejects_duplicate_normalized_paths() -> None:
    raw = _wheel_bytes(additions={"demo/x": b"a", "demo/x/": b"b"})
    _must_fail(lambda: _inspect_wheel(raw))


def test_wheel_rejects_encrypted_flag_even_when_local_and_central_flags_agree() -> None:
    raw = bytearray(_wheel_bytes())
    central = raw.index(b"PK\x01\x02")
    struct.pack_into("<H", raw, 6, struct.unpack_from("<H", raw, 6)[0] | 1)
    struct.pack_into("<H", raw, central + 8, struct.unpack_from("<H", raw, central + 8)[0] | 1)
    _must_fail(lambda: _inspect_wheel(bytes(raw)))


@pytest.mark.parametrize("local_offset", [8, 22])
def test_wheel_rejects_local_method_or_size_drift(local_offset: int) -> None:
    raw = bytearray(_wheel_bytes())
    current = struct.unpack_from("<H" if local_offset == 8 else "<I", raw, local_offset)[0]
    struct.pack_into("<H" if local_offset == 8 else "<I", raw, local_offset, current + 1)
    _must_fail(lambda: _inspect_wheel(bytes(raw)))


def test_wheel_rejects_local_filename_drift() -> None:
    raw = bytearray(_wheel_bytes())
    raw[30] ^= 1
    _must_fail(lambda: _inspect_wheel(bytes(raw)))


@pytest.mark.parametrize("suffix", [b"junk", b"PK\x01\x02fake-central"])
def test_wheel_rejects_any_bytes_after_physical_eocd(suffix: bytes) -> None:
    _must_fail(lambda: _inspect_wheel(_wheel_bytes() + suffix))


def test_wheel_rejects_structurally_parsed_zip64_extra_field() -> None:
    extra = struct.pack("<HHQ", 1, 8, 1)
    _must_fail(lambda: _inspect_wheel(_wheel_bytes(first_extra=extra)))


def test_wheel_rejects_unicode_path_redirect_and_aes_extra_fields() -> None:
    for field_id in (0x7075, 0x9901):
        extra = struct.pack("<HH", field_id, 1) + b"x"
        _must_fail(lambda extra=extra: _inspect_wheel(_wheel_bytes(first_extra=extra)))


def test_wheel_rejects_corrupted_compressed_payload_crc_or_deflate() -> None:
    raw = bytearray(_wheel_bytes(compression=zipfile.ZIP_STORED))
    name_length, extra_length = struct.unpack_from("<HH", raw, 26)
    payload_offset = 30 + name_length + extra_length
    raw[payload_offset] ^= 1
    _must_fail(lambda: _inspect_wheel(bytes(raw)))


def test_wheel_rejects_bytes_after_raw_deflate_end_inside_declared_range() -> None:
    raw = _wheel_with_raw_deflate_trailer(b"HIDE")
    _must_fail(lambda: _inspect_wheel(raw))


def test_zip_central_directory_limit_is_enforced_before_zipfile_allocation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = _wheel_bytes()

    def forbidden_zipfile(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("ZipFile must not run before central-directory preflight passes")

    monkeypatch.setattr(inspector.zipfile, "ZipFile", forbidden_zipfile)
    _must_fail(
        lambda: _inspect_wheel(
            raw,
            limits=_limits(maximum_zip_central_directory_bytes=1),
        )
    )


def test_wheel_rejects_unsupported_compression() -> None:
    _must_fail(lambda: _inspect_wheel(_wheel_bytes(compression=zipfile.ZIP_BZIP2)))


def test_wheel_rejects_member_expansion_bomb_at_configured_boundary() -> None:
    raw = _wheel_bytes(additions={"demo/zeros": b"\x00" * 100_000})
    _must_fail(lambda: _inspect_wheel(raw, limits=_limits(maximum_zip_member_expansion_ratio=2)))


@pytest.mark.parametrize(
    "limit_override",
    [
        {"maximum_archive_payload_bytes": 10},
        {"maximum_member_size_bytes": 64},
        {"maximum_metadata_member_bytes": 1},
        {"maximum_zip_member_expansion_ratio": 1},
        {"maximum_zip_payload_expansion_ratio": 1},
    ],
)
def test_wheel_metadata_limit_failure_has_zero_local_raw_and_payload_replay_calls(
    monkeypatch: pytest.MonkeyPatch,
    limit_override: dict[str, int],
) -> None:
    raw = _wheel_bytes(additions={"demo/zeros": b"\x00" * 100_000})
    calls = {"local": 0, "payload": 0, "raw": 0}

    def forbidden(kind: str) -> Callable[..., None]:
        def fail(*args: Any, **kwargs: Any) -> None:
            calls[kind] += 1
            raise AssertionError(kind + " replay ran before ZIP metadata-limit rejection")

        return fail

    monkeypatch.setattr(inspector, "_parse_zip_local_header", forbidden("local"))
    monkeypatch.setattr(inspector, "_validate_raw_deflate_stream", forbidden("raw"))
    monkeypatch.setattr(inspector, "_stream_exact", forbidden("payload"))
    _must_fail(lambda: _inspect_wheel(raw, limits=_limits(**limit_override)))
    assert calls == {"local": 0, "payload": 0, "raw": 0}


def test_wheel_rejects_aggregate_payload_and_member_count_limits() -> None:
    raw = _wheel_bytes()
    _must_fail(lambda: _inspect_wheel(raw, limits=_limits(maximum_archive_payload_bytes=10)))
    _must_fail(lambda: _inspect_wheel(raw, limits=_limits(maximum_archive_member_count=3)))


def test_wheel_rejects_escaping_and_missing_symlink_targets() -> None:
    symlink_mode = stat.S_IFLNK | 0o777
    escape = _wheel_bytes(
        additions={"demo/link": b"../../outside"}, modes={"demo/link": symlink_mode}
    )
    missing = _wheel_bytes(additions={"demo/link": b"missing"}, modes={"demo/link": symlink_mode})
    _must_fail(lambda: _inspect_wheel(escape))
    _must_fail(lambda: _inspect_wheel(missing))


def test_wheel_accepts_internal_symlink_but_never_materializes_it() -> None:
    raw = _wheel_bytes(
        additions={"demo/target": b"x", "demo/link": b"target"},
        modes={"demo/link": stat.S_IFLNK | 0o777},
    )
    assert _inspect_wheel(raw)["member_count"] == 6


@pytest.mark.parametrize(
    "unsafe_mode", [stat.S_IFIFO | 0o644, stat.S_IFCHR | 0o644, stat.S_IFREG | 0o4644]
)
def test_wheel_rejects_special_or_setid_modes(unsafe_mode: int) -> None:
    raw = _wheel_bytes(additions={"demo/unsafe": b"x"}, modes={"demo/unsafe": unsafe_mode})
    _must_fail(lambda: _inspect_wheel(raw))


@pytest.mark.parametrize(
    "metadata",
    [
        b"Metadata-Version: 2.1\nName: other\nVersion: 1.0\n",
        b"Metadata-Version: 2.1\nName: demo\nVersion: 2.0\n",
        b"Metadata-Version: 2.1\nName: demo\nName: demo\nVersion: 1.0\n",
    ],
)
def test_wheel_rejects_metadata_identity_drift_or_duplicate_headers(metadata: bytes) -> None:
    _must_fail(lambda: _inspect_wheel(_wheel_bytes(metadata=metadata)))


@pytest.mark.parametrize(
    "wheel_metadata",
    [
        b"Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: cp311-cp311-linux_x86_64\n",
        b"Wheel-Version: 1.0\nRoot-Is-Purelib: maybe\nTag: py3-none-any\n",
        b"Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\nTag: py3-none-any\n",
        b"Wheel-Version: 2.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
    ],
)
def test_wheel_rejects_wheel_tag_purelib_or_duplicate_tag_drift(wheel_metadata: bytes) -> None:
    _must_fail(lambda: _inspect_wheel(_wheel_bytes(wheel_metadata=wheel_metadata)))


def test_wheel_rejects_multiple_dist_info_roots_and_filename_root_drift() -> None:
    multiple = _wheel_bytes(
        additions={"other-1.0.dist-info/METADATA": b"Name: other\nVersion: 1.0\n"}
    )
    _must_fail(lambda: _inspect_wheel(multiple))
    _must_fail(lambda: _inspect_wheel(_wheel_bytes(), filename="other-1.0-py3-none-any.whl"))


def _drop_first_record(rows: list[list[str]]) -> None:
    rows.pop(0)


def _add_extra_record(rows: list[list[str]]) -> None:
    rows.append(["not/in/archive", _record_hash(b"x"), "1"])


def _wrong_record_hash(rows: list[list[str]]) -> None:
    rows[0][1] = _record_hash(b"wrong")


def _wrong_record_size(rows: list[list[str]]) -> None:
    rows[0][2] = str(int(rows[0][2]) + 1)


def _non_sha_record(rows: list[list[str]]) -> None:
    rows[0][1] = "md5=AAAA"


def _noncanonical_record_b64(rows: list[list[str]]) -> None:
    rows[0][1] = "sha256=!!!!"


def _nonblank_self_record(rows: list[list[str]]) -> None:
    rows[-1][1:] = [_record_hash(b"x"), "1"]


def _duplicate_record_row(rows: list[list[str]]) -> None:
    rows.append(rows[0][:])


def _dot_alias_record(rows: list[list[str]]) -> None:
    rows[0][0] = "demo/./__init__.py"


@pytest.mark.parametrize(
    "mutator",
    [
        _drop_first_record,
        _add_extra_record,
        _wrong_record_hash,
        _wrong_record_size,
        _non_sha_record,
        _noncanonical_record_b64,
        _nonblank_self_record,
        _duplicate_record_row,
        _dot_alias_record,
    ],
)
def test_wheel_rejects_record_coverage_hash_size_algorithm_or_alias_drift(
    mutator: Callable[[list[list[str]]], None],
) -> None:
    _must_fail(lambda: _inspect_wheel(_wheel_bytes(record_mutator=mutator)))


def test_wheel_rejects_metadata_capture_over_limit_before_parsing() -> None:
    raw = _wheel_bytes()
    _must_fail(lambda: _inspect_wheel(raw, limits=_limits(maximum_metadata_member_bytes=8)))


def test_valid_tar_with_regular_internal_links_safe_pax_and_elf_passes() -> None:
    raw = _tar_bytes(
        [
            {"name": "root/a", "data": b"value", "pax_headers": {"comment": "safe"}},
            {"name": "root/native", "data": b"\x7fELFpayload"},
            {"name": "root/link", "type": tarfile.SYMTYPE, "linkname": "a"},
            {"name": "root/hard", "type": tarfile.LNKTYPE, "linkname": "root/a"},
        ]
    )
    result = _inspect_tar(raw)
    assert result["archive_type"] == "TAR_STREAM"
    assert result["compression_kind"] == "gzip"
    assert result["member_count"] == 4
    assert [item["path"] for item in result["elf_candidates"]] == ["root/native"]


@pytest.mark.parametrize("mode", ["w", "w:bz2", "w:xz"])
def test_valid_tar_compression_variants_have_one_physical_stream(mode: str) -> None:
    raw = _tar_bytes([{"name": "root/a", "data": b"x"}], mode=mode)
    assert _inspect_tar(raw)["member_count"] == 1


@pytest.mark.parametrize(
    "unsafe_path", ["../escape", "/absolute", "root\\backslash", "root/./alias"]
)
def test_tar_rejects_unsafe_member_paths(unsafe_path: str) -> None:
    _must_fail(lambda: _inspect_tar(_tar_bytes([{"name": unsafe_path, "data": b"x"}])))


def test_tar_rejects_duplicate_normalized_member_paths() -> None:
    raw = _tar_bytes([{"name": "root/a", "data": b"x"}, {"name": "root/a", "data": b"y"}])
    _must_fail(lambda: _inspect_tar(raw))


@pytest.mark.parametrize(
    "entry",
    [
        {"name": "root/link", "type": tarfile.SYMTYPE, "linkname": "../../escape"},
        {"name": "root/link", "type": tarfile.SYMTYPE, "linkname": "/absolute"},
        {"name": "root/link", "type": tarfile.SYMTYPE, "linkname": "missing"},
        {"name": "root/hard", "type": tarfile.LNKTYPE, "linkname": "../escape"},
        {"name": "root/hard", "type": tarfile.LNKTYPE, "linkname": "missing"},
    ],
)
def test_tar_rejects_escaping_absolute_or_missing_link_targets(entry: dict[str, Any]) -> None:
    _must_fail(lambda: _inspect_tar(_tar_bytes([entry])))


def test_tar_rejects_hardlink_to_nonregular_member() -> None:
    raw = _tar_bytes(
        [
            {"name": "root/dir", "type": tarfile.DIRTYPE, "mode": 0o755},
            {"name": "root/hard", "type": tarfile.LNKTYPE, "linkname": "root/dir"},
        ]
    )
    _must_fail(lambda: _inspect_tar(raw))


@pytest.mark.parametrize("unsafe_type", [tarfile.FIFOTYPE, tarfile.CHRTYPE, tarfile.BLKTYPE])
def test_tar_rejects_fifo_and_device_members(unsafe_type: bytes) -> None:
    _must_fail(lambda: _inspect_tar(_tar_bytes([{"name": "root/unsafe", "type": unsafe_type}])))


@pytest.mark.parametrize("unsafe_mode", [0o4644, 0o2644])
def test_tar_rejects_setuid_or_setgid_members(unsafe_mode: int) -> None:
    _must_fail(
        lambda: _inspect_tar(_tar_bytes([{"name": "root/a", "data": b"x", "mode": unsafe_mode}]))
    )


@pytest.mark.parametrize(
    "pax_key", ["GNU.sparse.map", "SCHILY.xattr.user.bad", "LIBARCHIVE.xattr.bad"]
)
def test_tar_rejects_sparse_or_dangerous_pax_metadata(pax_key: str) -> None:
    raw = _tar_bytes([{"name": "root/a", "data": b"x", "pax_headers": {pax_key: "1"}}])
    _must_fail(lambda: _inspect_tar(raw))


@pytest.mark.parametrize("filetype", ["sparse", "socket"])
def test_tar_rejects_schily_filetype_sparse_or_socket(filetype: str) -> None:
    raw = _tar_bytes(
        [
            {
                "name": "root/a",
                "data": b"x",
                "pax_headers": {"SCHILY.filetype": filetype},
            }
        ]
    )
    _must_fail(lambda: _inspect_tar(raw))


def test_tar_rejects_extension_metadata_before_large_tarfile_allocation() -> None:
    raw = _tar_bytes([{"name": "root/a", "data": b"x", "pax_headers": {"comment": "x" * 64}}])
    _must_fail(lambda: _inspect_tar(raw, limits=_limits(maximum_metadata_member_bytes=16)))


def test_tar_rejects_member_count_member_size_and_payload_total_limits() -> None:
    raw = _tar_bytes([{"name": "root/a", "data": b"abc"}, {"name": "root/b", "data": b"def"}])
    _must_fail(lambda: _inspect_tar(raw, limits=_limits(maximum_archive_member_count=1)))
    _must_fail(lambda: _inspect_tar(raw, limits=_limits(maximum_member_size_bytes=2)))
    _must_fail(lambda: _inspect_tar(raw, limits=_limits(maximum_archive_payload_bytes=5)))


def test_tar_rejects_highly_compressible_bomb_at_default_ratio() -> None:
    raw = _tar_bytes([{"name": "root/zeros", "data": b"\x00" * 1_048_576}])
    _must_fail(lambda: _inspect_tar(raw))


@pytest.mark.parametrize("suffix", [b"junk", b"\x1f\x8bsecond-stream"])
def test_tar_rejects_raw_bytes_after_one_gzip_stream(suffix: bytes) -> None:
    raw = _tar_bytes([{"name": "root/a", "data": b"x"}]) + suffix
    _must_fail(lambda: _inspect_tar(raw))


def test_tar_rejects_concatenated_valid_gzip_streams() -> None:
    raw = _tar_bytes([{"name": "root/a", "data": b"x"}])
    _must_fail(lambda: _inspect_tar(raw + raw))


def test_tar_rejects_nonzero_decompressed_bytes_after_end_marker() -> None:
    raw = _tar_bytes([{"name": "root/a", "data": b"x"}], mode="w") + b"evil"
    _must_fail(lambda: _inspect_tar(raw))


def test_tar_rejects_truncated_compression_stream() -> None:
    raw = _tar_bytes([{"name": "root/a", "data": b"x"}])
    _must_fail(lambda: _inspect_tar(raw[:-8]))


@pytest.mark.skipif(os.name == "nt", reason="Linux-only directory-relative O_NOFOLLOW input")
def test_stable_input_reader_uses_secure_parent_relative_open(tmp_path: Path) -> None:
    parent = tmp_path / "secure"
    parent.mkdir(mode=0o700)
    os.chmod(parent, 0o700)
    source = parent / "source"
    source.write_bytes(b"locked")
    os.chmod(source, 0o400)
    raw, state = inspector._read_stable_regular(
        str(source),
        64,
        "synthetic locked input",
        expected_mode=0o400,
    )
    assert raw == b"locked"
    assert state["link_count"] == 1


@pytest.mark.skipif(os.name == "nt", reason="Linux-only directory-relative O_NOFOLLOW input")
def test_stable_input_reader_rejects_symlink_hardlink_and_fifo_without_blocking(
    tmp_path: Path,
) -> None:
    parent = tmp_path / "secure"
    parent.mkdir(mode=0o700)
    os.chmod(parent, 0o700)
    source = parent / "source"
    source.write_bytes(b"locked")
    os.chmod(source, 0o400)

    symlink = parent / "symlink"
    symlink.symlink_to(source)
    with pytest.raises((inspector.StaticInspectionError, OSError)):
        inspector._read_stable_regular(str(symlink), 64, "symlink input")

    hardlink = parent / "hardlink"
    os.link(source, hardlink)
    with pytest.raises(inspector.StaticInspectionError, match="hard-link alias"):
        inspector._read_stable_regular(str(source), 64, "hard-linked input")

    fifo = parent / "fifo"
    os.mkfifo(fifo, 0o600)
    with pytest.raises(inspector.StaticInspectionError, match="not a regular file"):
        inspector._read_stable_regular(str(fifo), 64, "FIFO input")


@pytest.mark.skipif(os.name == "nt", reason="Linux-only physical-parent input validation")
def test_stable_input_reader_rejects_symlinked_parent_component(tmp_path: Path) -> None:
    physical = tmp_path / "physical"
    physical.mkdir(mode=0o700)
    os.chmod(physical, 0o700)
    source = physical / "source"
    source.write_bytes(b"locked")
    os.chmod(source, 0o400)
    alias = tmp_path / "alias"
    alias.symlink_to(physical, target_is_directory=True)
    with pytest.raises(inspector.StaticInspectionError, match="physical directory"):
        inspector._read_stable_regular(str(alias / "source"), 64, "aliased-parent input")


@pytest.mark.skipif(os.name == "nt", reason="Linux-only O_NOFOLLOW receipt publication")
def test_receipt_writer_is_exclusive_private_and_refuses_a_second_publication(
    tmp_path: Path,
) -> None:
    output = tmp_path / "output"
    bundle = tmp_path / "bundle"
    output.mkdir(mode=0o700)
    bundle.mkdir(mode=0o700)
    inspection_path = output / "inspection.json"
    operation_path = output / "operation.json"
    inspector._write_receipt_pair(
        str(inspection_path), b"{}\n", str(operation_path), b"{}\n", str(bundle.resolve())
    )
    assert stat.S_IMODE(inspection_path.stat().st_mode) == 0o600
    assert stat.S_IMODE(operation_path.stat().st_mode) == 0o600
    _must_fail(
        lambda: inspector._write_receipt_pair(
            str(inspection_path), b"x", str(operation_path), b"y", str(bundle.resolve())
        )
    )


@pytest.mark.skipif(os.name == "nt", reason="Linux-only O_NOFOLLOW receipt publication")
@pytest.mark.parametrize("collision_kind", ["regular", "symlink", "hardlink"])
def test_receipt_writer_rejects_preexisting_regular_symlink_or_hardlink(
    tmp_path: Path, collision_kind: str
) -> None:
    output = tmp_path / "output"
    bundle = tmp_path / "bundle"
    output.mkdir(mode=0o700)
    bundle.mkdir(mode=0o700)
    target = output / "inspection.json"
    source = output / "source"
    source.write_bytes(b"source")
    if collision_kind == "regular":
        target.write_bytes(b"existing")
    elif collision_kind == "symlink":
        target.symlink_to(source)
    else:
        os.link(source, target)
    _must_fail(
        lambda: inspector._write_receipt_pair(
            str(target), b"{}\n", str(output / "operation.json"), b"{}\n", str(bundle.resolve())
        )
    )


@pytest.mark.skipif(os.name == "nt", reason="Linux-only O_NOFOLLOW receipt publication")
def test_receipt_writer_rejects_outputs_inside_inspected_bundle(tmp_path: Path) -> None:
    output = tmp_path / "output"
    bundle = tmp_path / "bundle"
    output.mkdir(mode=0o700)
    bundle.mkdir(mode=0o700)
    _must_fail(
        lambda: inspector._write_receipt_pair(
            str(bundle / "inspection.json"),
            b"{}\n",
            str(output / "operation.json"),
            b"{}\n",
            str(bundle.resolve()),
        )
    )


def test_document_declares_static_only_machine_and_submission_boundaries() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")
    for phrase in (
        "848,725,913",
        "42",
        "O_NOFOLLOW",
        "不解包",
        "不执行",
        "不同机器",
        "不进入论文",
        inspector.PORTABLE_CONTRACT_SHA256,
        inspector.STAGE_MANIFEST_SHA256,
        inspection_verifier.EXPECTED_INSPECTOR_SOURCE_SHA256,
        "SAME_PINNED_INSPECTOR_IMPLEMENTATION",
    ):
        assert phrase in text

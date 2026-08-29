#!/usr/bin/env python3
"""Statically inspect the pinned portable archives without unpacking or executing them.

This Linux bootstrap is CPython-3.6-compatible and standard-library-only. It
never calls an archive extraction API, writes a payload member, starts a
subprocess, opens a network connection, imports a scientific package, invokes a
dynamic loader, or runs SUMO/PINN work. Its only optional writes are the two
exclusive canonical receipt files requested by the caller.
"""

import argparse
import base64
import binascii
import bz2
import csv
import gzip
import hashlib
import io
import json
import lzma
import os
import re
import stat
import struct
import sys
import tarfile
import unicodedata
import zipfile
import zlib
from email.parser import Parser

CONTRACT_SCHEMA = "PORTABLE-ARTIFACT-STATIC-INSPECTION-CONTRACT-v0.1"
CONTRACT_SHA256 = "640c57f51308563773f28a5b4d9d20a6ae2826aef7f9b2f04fe7bf0ec1186a2d"
PORTABLE_CONTRACT_SHA256 = "164f6ccbe231ae82a56ee37a3ae0ac1d19536b5d94ea462913aa4b6cb59f5786"
STAGE_MANIFEST_SHA256 = "84710197aa93a21b43f4bb3c2016889f54dcc3e39ab4448cd89f7b4597004ac4"
INSPECTION_SCHEMA = "PORTABLE-ARTIFACT-STATIC-INSPECTION-RECEIPT-v0.1"
OPERATION_SCHEMA = "PORTABLE-ARTIFACT-STATIC-INSPECTION-OPERATION-v0.1"
STAGE_SCHEMA = "LOCKED_ARTIFACT_BUNDLE-v0.1"
BUNDLE_RECEIPT_SCHEMA = "LOCKED_ARTIFACT_BUNDLE_RECEIPT-v0.1"
BUNDLE_REPORT_SCHEMA = "LOCKED_ARTIFACT_BUNDLE_VERIFICATION-v0.1"
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
SAFE_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z")
NORMALIZE_NAME_RE = re.compile(r"[-_.]+")
LOCAL_ZIP_HEADER = struct.Struct("<IHHHHHIIIHH")
LOCAL_ZIP_SIGNATURE = 0x04034B50
CENTRAL_ZIP_HEADER = struct.Struct("<4s6H3I5H2I")
CENTRAL_ZIP_SIGNATURE = b"PK\x01\x02"
ZIP_EOCD = struct.Struct("<4s4H2IH")
ZIP_EOCD_SIGNATURE = b"PK\x05\x06"
CHUNK_BYTES = 1024 * 1024


class StaticInspectionError(ValueError):
    """Raised when an input or archive fails the fail-closed static policy."""


def canonical_json_bytes(value):
    try:
        return (
            json.dumps(
                value,
                allow_nan=False,
                ensure_ascii=True,
                separators=(",", ":"),
                sort_keys=True,
            )
            + "\n"
        ).encode("ascii")
    except (TypeError, ValueError) as exc:
        raise StaticInspectionError("value is not canonical JSON data") from exc


def sha256_bytes(raw):
    if type(raw) is not bytes:
        raise TypeError("hash input must be exact bytes")
    return hashlib.sha256(raw).hexdigest()


def _require(condition, message):
    if not condition:
        raise StaticInspectionError(message)


def _unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise StaticInspectionError(f"duplicate JSON key: {key!r}")
        value[key] = item
    return value


def _reject_constant(value):
    raise StaticInspectionError(f"non-finite JSON number is forbidden: {value}")


def _reject_float(value):
    raise StaticInspectionError(f"JSON float is forbidden in authority input: {value}")


def strict_json_bytes(raw, name, canonical=False):
    _require(type(raw) is bytes and raw, name + " must be non-empty exact bytes")
    _require(not raw.startswith(b"\xef\xbb\xbf") and b"\r" not in raw, name + " has BOM/CR")
    try:
        value = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
            parse_float=_reject_float,
        )
    except (UnicodeDecodeError, ValueError) as exc:
        raise StaticInspectionError(name + " is not strict JSON") from exc
    _require(type(value) is dict, name + " must be a JSON object")
    if canonical:
        _require(raw == canonical_json_bytes(value), name + " is not canonical JSON")
    return value


def _exact_keys(value, expected, name):
    _require(type(value) is dict, name + " must be an object")
    actual = set(value)
    expected = set(expected)
    missing = sorted(expected - actual)
    extra = sorted(actual - expected)
    _require(
        actual == expected,
        f"{name} keys differ; missing={missing}, extra={extra}",
    )
    return value


def _sha256_value(value, name):
    _require(type(value) is str and SHA256_RE.fullmatch(value), name + " is not SHA-256")
    return value


def _positive_int(value, name, maximum=None):
    _require(type(value) is int and value > 0, name + " must be a positive integer")
    if maximum is not None:
        _require(value <= maximum, name + " exceeds its limit")
    return value


def _identifier(value, name):
    _require(type(value) is str and SAFE_ID_RE.fullmatch(value), name + " is invalid")
    return value


def _normalized_archive_path(value, name, maximum_utf8_bytes, directory=False):
    _require(type(value) is str and value, name + " must be non-empty text")
    _require("\x00" not in value and "\\" not in value, name + " has NUL/backslash")
    _require(
        all(not unicodedata.category(character).startswith("C") for character in value),
        name + " contains a Unicode control/format character",
    )
    _require(unicodedata.normalize("NFC", value) == value, name + " is not NFC")
    _require(not value.startswith("/"), name + " is absolute")
    if directory and value.endswith("/"):
        value = value[:-1]
        _require(not value.endswith("/"), name + " has repeated trailing separators")
    components = []
    for component in value.split("/"):
        _require(component not in {"", ".", ".."}, name + " has empty/dot/parent component")
        components.append(component)
    _require(components, name + " normalizes to an empty path")
    normalized = "/".join(components)
    _require(len(normalized.encode("utf-8")) <= maximum_utf8_bytes, name + " is too long")
    return normalized


def _resolved_link_target(member_path, target, maximum_utf8_bytes, root_relative):
    _require(type(target) is str and target, "archive link target is empty")
    _require("\x00" not in target and "\\" not in target, "archive link target has NUL/backslash")
    _require(
        all(not unicodedata.category(character).startswith("C") for character in target),
        "archive link target contains a Unicode control/format character",
    )
    _require(unicodedata.normalize("NFC", target) == target, "archive link target is not NFC")
    _require(not target.startswith("/"), "archive link target is absolute")
    base = [] if root_relative else member_path.split("/")[:-1]
    for component in target.split("/"):
        if component in {"", "."}:
            continue
        if component == "..":
            _require(base, "archive link target escapes the archive root")
            base.pop()
        else:
            base.append(component)
    _require(base, "archive link target resolves to the archive root")
    resolved = "/".join(base)
    _require(
        len(resolved.encode("utf-8")) <= maximum_utf8_bytes,
        "archive link target is too long",
    )
    return resolved


def _stream_exact(reader, byte_count, name, capture_limit=0):
    digest = hashlib.sha256()
    crc = 0
    remaining = byte_count
    first_four = b""
    captured = bytearray()
    while remaining:
        chunk = reader.read(min(CHUNK_BYTES, remaining))
        _require(type(chunk) is bytes and chunk, name + " ended before its declared size")
        if len(first_four) < 4:
            first_four += chunk[: 4 - len(first_four)]
        digest.update(chunk)
        crc = zlib.crc32(chunk, crc)
        if capture_limit:
            _require(len(captured) + len(chunk) <= capture_limit, name + " exceeds capture limit")
            captured.extend(chunk)
        remaining -= len(chunk)
    _require(reader.read(1) == b"", name + " exceeds its declared size")
    return digest.hexdigest(), crc & 0xFFFFFFFF, first_four, bytes(captured)


def _tar_member_type(member):
    if member.isreg():
        return "REGULAR"
    if member.isdir():
        return "DIRECTORY"
    if member.issym():
        return "SYMLINK"
    if member.islnk():
        return "HARDLINK"
    raise StaticInspectionError("tar contains a device/FIFO/socket/unsupported member")


def _validate_compressed_tar_stream(file_object, artifact_size, limits):
    """Bound and consume one physical compression stream, rejecting concatenation/junk."""

    try:
        file_object.seek(0)
        magic = file_object.read(6)
        file_object.seek(0)
    except OSError as exc:
        raise StaticInspectionError("tar compression stream is not seekable") from exc
    kind = None
    decompressor = None
    if magic.startswith(b"\x1f\x8b"):
        kind = "gzip"
        decompressor = zlib.decompressobj(16 + zlib.MAX_WBITS)
    elif magic.startswith(b"BZh"):
        kind = "bzip2"
        decompressor = bz2.BZ2Decompressor()
    elif magic.startswith(b"\xfd7zXZ\x00"):
        kind = "xz"
        decompressor = lzma.LZMADecompressor()
    else:
        return "uncompressed", artifact_size
    maximum_decompressed = (
        limits["maximum_archive_payload_bytes"]
        + limits["maximum_archive_member_count"] * 2048
        + 2 * limits["maximum_metadata_member_bytes"]
    )
    total_decompressed = 0
    physical_bytes = 0
    while True:
        chunk = file_object.read(64 * 1024)
        if not chunk:
            break
        physical_bytes += len(chunk)
        _require(physical_bytes <= artifact_size, "tar compressed stream exceeds artifact size")
        _require(
            not getattr(decompressor, "eof", False),
            "tar compressed stream has concatenated or trailing bytes",
        )
        pending = chunk
        while True:
            try:
                output = decompressor.decompress(pending, CHUNK_BYTES)
            except (EOFError, OSError, lzma.LZMAError, zlib.error) as exc:
                raise StaticInspectionError("tar compression stream is invalid") from exc
            pending = b""
            total_decompressed += len(output)
            _require(
                total_decompressed <= maximum_decompressed,
                "tar decompressed stream exceeds its structural bound",
            )
            _require(
                total_decompressed <= artifact_size * limits["maximum_tar_payload_expansion_ratio"],
                "tar compressed stream expansion ratio exceeds its limit",
            )
            unused = getattr(decompressor, "unused_data", b"")
            _require(not unused, "tar compressed stream has concatenated or trailing bytes")
            if kind == "gzip":
                pending = decompressor.unconsumed_tail
                if pending or len(output) == CHUNK_BYTES:
                    continue
            else:
                if decompressor.eof:
                    break
                if not decompressor.needs_input:
                    continue
            break
    _require(physical_bytes == artifact_size, "tar compressed stream size differs")
    if kind == "gzip":
        try:
            while True:
                output = decompressor.flush(CHUNK_BYTES)
                total_decompressed += len(output)
                _require(
                    total_decompressed <= maximum_decompressed,
                    "tar decompressed stream exceeds its structural bound",
                )
                if len(output) < CHUNK_BYTES:
                    break
        except zlib.error as exc:
            raise StaticInspectionError("tar gzip stream cannot be finalized") from exc
    _require(getattr(decompressor, "eof", False), "tar compressed stream ended before EOF")
    _require(
        not getattr(decompressor, "unused_data", b""), "tar compressed stream has trailing bytes"
    )
    file_object.seek(0)
    return kind, total_decompressed


def _tar_octal_number(raw, name):
    _require(raw and (raw[0] & 0x80) == 0, name + " uses unsupported base-256 encoding")
    stripped = raw.rstrip(b"\x00 ").lstrip(b" ")
    _require(stripped and all(48 <= value <= 55 for value in stripped), name + " is not octal")
    return int(stripped, 8)


def _preflight_tar_headers(file_object, compression_kind, limits):
    """Bound extension allocation before handing the stream to tarfile."""

    file_object.seek(0)
    close_reader = True
    if compression_kind == "gzip":
        reader = gzip.GzipFile(fileobj=file_object, mode="rb")
    elif compression_kind == "bzip2":
        reader = bz2.BZ2File(file_object, mode="rb")
    elif compression_kind == "xz":
        reader = lzma.LZMAFile(file_object, mode="rb")
    else:
        reader = file_object
        close_reader = False
    structural_headers = 0
    zero_blocks = 0
    try:
        while zero_blocks < 2:
            header = reader.read(512)
            _require(len(header) == 512, "tar ended before two zero terminator blocks")
            if header == b"\x00" * 512:
                zero_blocks += 1
                continue
            _require(zero_blocks == 0, "tar has a nonzero header after a zero terminator block")
            structural_headers += 1
            _require(
                structural_headers <= 2 * limits["maximum_archive_member_count"],
                "tar structural header count exceeds its bound",
            )
            recorded_checksum = _tar_octal_number(header[148:156], "tar header checksum")
            checksum_header = header[:148] + b" " * 8 + header[156:]
            unsigned_checksum = sum(checksum_header)
            signed_checksum = sum(
                value if value < 128 else value - 256 for value in checksum_header
            )
            _require(
                recorded_checksum in {unsigned_checksum, signed_checksum},
                "tar header checksum differs",
            )
            size = _tar_octal_number(header[124:136], "tar header size")
            _require(
                size <= limits["maximum_member_size_bytes"],
                "tar structural member exceeds size limit",
            )
            member_type = header[156:157] or b"0"
            _require(member_type != b"S", "GNU sparse tar headers are forbidden")
            if member_type in {b"x", b"g", b"L", b"K"}:
                _require(
                    size <= limits["maximum_metadata_member_bytes"],
                    "tar extension metadata exceeds its limit",
                )
            padded_size = ((size + 511) // 512) * 512
            remaining = padded_size
            while remaining:
                chunk = reader.read(min(CHUNK_BYTES, remaining))
                _require(chunk, "tar payload ended before its padded size")
                remaining -= len(chunk)
        while True:
            chunk = reader.read(CHUNK_BYTES)
            if not chunk:
                break
            _require(not chunk.strip(b"\x00"), "tar has trailing nonzero decompressed bytes")
    except (EOFError, OSError, lzma.LZMAError, zlib.error) as exc:
        raise StaticInspectionError("tar preflight stream cannot be parsed") from exc
    finally:
        if close_reader:
            reader.close()
        file_object.seek(0)
    return structural_headers


def inspect_tar_file(file_object, artifact_size, limits, tar_policy):
    """Inspect a seekable tar/tar.gz stream without extract/extractfile calls."""

    _positive_int(artifact_size, "tar artifact size", limits["maximum_artifact_size_bytes"])
    compression_kind, decompressed_byte_count = _validate_compressed_tar_stream(
        file_object, artifact_size, limits
    )
    structural_header_count = _preflight_tar_headers(file_object, compression_kind, limits)
    try:
        archive = tarfile.open(fileobj=file_object, mode="r:*")
    except (tarfile.TarError, EOFError, OSError) as exc:
        raise StaticInspectionError("tar archive cannot be parsed") from exc
    dangerous_prefixes = tuple(tar_policy["dangerous_pax_prefixes"])
    member_records = []
    by_path = {}
    pending_links = []
    elf_candidates = []
    total_payload = 0
    index = 0
    while True:
        try:
            member = archive.next()
        except (tarfile.TarError, EOFError, OSError) as exc:
            archive.close()
            raise StaticInspectionError("tar member sequence cannot be parsed") from exc
        if member is None:
            break
        _require(
            index < limits["maximum_archive_member_count"],
            "tar member count exceeds its limit",
        )
        member_type = _tar_member_type(member)
        path = _normalized_archive_path(
            member.name,
            f"tar member {index} path",
            limits["maximum_path_utf8_bytes"],
            directory=member_type == "DIRECTORY",
        )
        _require(path not in by_path, "tar has a duplicate normalized path")
        _require((member.mode & 0o6000) == 0, "tar member has setuid/setgid mode")
        _require(not getattr(member, "sparse", None), "tar sparse member is forbidden")
        for pax_key, pax_value in member.pax_headers.items():
            _require(type(pax_key) is str and type(pax_value) is str, "tar PAX entry is invalid")
            _require("\x00" not in pax_key + pax_value, "tar PAX entry contains NUL")
            _require(
                not any(pax_key.startswith(prefix) for prefix in dangerous_prefixes),
                "tar contains dangerous PAX metadata",
            )
        _require(
            sum(
                len(key.encode("utf-8")) + len(value.encode("utf-8"))
                for key, value in member.pax_headers.items()
            )
            <= limits["maximum_metadata_member_bytes"],
            "tar PAX metadata exceeds its limit",
        )
        size = member.size
        _require(type(size) is int and size >= 0, "tar member size is invalid")
        _require(size <= limits["maximum_member_size_bytes"], "tar member exceeds size limit")
        link_target = None
        resolved_target = None
        member_sha256 = None
        elf_candidate = False
        if member_type == "REGULAR":
            total_payload += size
            _require(
                total_payload <= limits["maximum_archive_payload_bytes"],
                "tar payload total exceeds its limit",
            )
            try:
                archive.fileobj.seek(member.offset_data)
                digest = hashlib.sha256()
                remaining = size
                first_four = b""
                while remaining:
                    chunk = archive.fileobj.read(min(CHUNK_BYTES, remaining))
                    _require(chunk, "tar member ended before its declared size")
                    if len(first_four) < 4:
                        first_four += chunk[: 4 - len(first_four)]
                    digest.update(chunk)
                    remaining -= len(chunk)
                member_sha256 = digest.hexdigest()
                elf_candidate = first_four == b"\x7fELF"
            except (OSError, EOFError) as exc:
                raise StaticInspectionError("tar member payload cannot be streamed") from exc
            if elf_candidate:
                elf_candidates.append({"path": path, "sha256": member_sha256, "size_bytes": size})
        elif member_type in {"SYMLINK", "HARDLINK"}:
            _require(size == 0, "tar link member has payload bytes")
            link_target = member.linkname
            resolved_target = _resolved_link_target(
                path,
                link_target,
                limits["maximum_path_utf8_bytes"],
                root_relative=member_type == "HARDLINK",
            )
            pending_links.append((member_type, path, resolved_target))
        else:
            _require(size == 0, "tar directory has payload bytes")
        record = {
            "elf_candidate": elf_candidate,
            "link_target": link_target,
            "member_type": member_type,
            "mode_octal": format(member.mode & 0o7777, "04o"),
            "path": path,
            "payload_sha256": member_sha256,
            "size_bytes": size,
        }
        member_records.append(record)
        by_path[path] = record
        index += 1
    _require(member_records, "tar archive has no members")
    for member_type, _path, target in pending_links:
        _require(target in by_path, "tar link target is absent from the archive")
        if member_type == "HARDLINK":
            _require(
                by_path[target]["member_type"] == "REGULAR",
                "tar hardlink target is not a regular member",
            )
    _require(
        total_payload <= artifact_size * limits["maximum_tar_payload_expansion_ratio"],
        "tar payload expansion ratio exceeds its limit",
    )
    try:
        logical_end = archive.offset
        archive.fileobj.seek(logical_end)
        while True:
            chunk = archive.fileobj.read(CHUNK_BYTES)
            if not chunk:
                break
            _require(not chunk.strip(b"\x00"), "tar has trailing nonzero decompressed bytes")
    except (OSError, EOFError) as exc:
        raise StaticInspectionError("tar trailing stream cannot be validated") from exc
    finally:
        archive.close()
    return {
        "archive_type": "TAR_STREAM",
        "compression_kind": compression_kind,
        "decompressed_stream_byte_count": decompressed_byte_count,
        "elf_candidates": elf_candidates,
        "member_count": len(member_records),
        "member_manifest_sha256": sha256_bytes(canonical_json_bytes(member_records)),
        "payload_byte_count": total_payload,
        "structural_header_count": structural_header_count,
        "wheel_identity": None,
    }


def _zip_member_type(info):
    mode = (info.external_attr >> 16) & 0xFFFF
    file_type = stat.S_IFMT(mode)
    if info.is_dir():
        _require(file_type in {0, stat.S_IFDIR}, "ZIP directory has a conflicting file type")
        return "DIRECTORY", mode
    if file_type in {0, stat.S_IFREG}:
        return "REGULAR", mode
    if file_type == stat.S_IFLNK:
        return "SYMLINK", mode
    raise StaticInspectionError("ZIP contains a device/FIFO/socket/unsupported member")


def _zip_central_filename_bytes(info):
    encoding = "utf-8" if info.flag_bits & 0x800 else "cp437"
    try:
        return info.filename.encode(encoding)
    except UnicodeEncodeError as exc:
        raise StaticInspectionError("ZIP central filename cannot be encoded canonically") from exc


def _parse_zip_extra_fields(raw, name):
    fields = {}
    offset = 0
    while offset < len(raw):
        _require(len(raw) - offset >= 4, name + " extra-field header is truncated")
        field_id, field_size = struct.unpack("<HH", raw[offset : offset + 4])
        offset += 4
        _require(len(raw) - offset >= field_size, name + " extra-field payload is truncated")
        _require(field_id not in fields, name + " repeats an extra-field identifier")
        fields[field_id] = raw[offset : offset + field_size]
        offset += field_size
    _require(0x0001 not in fields, name + " contains unsupported ZIP64 metadata")
    _require(
        not ({0x6375, 0x7075, 0x9901} & set(fields)),
        name + " contains a Unicode redirect/comment or AES extra field",
    )
    return fields


def _parse_zip_local_header(file_object, info):
    try:
        file_object.seek(info.header_offset)
        fixed = file_object.read(LOCAL_ZIP_HEADER.size)
        _require(len(fixed) == LOCAL_ZIP_HEADER.size, "ZIP local header is truncated")
        (
            signature,
            _extract_version,
            flags,
            method,
            _mtime,
            _mdate,
            crc32_value,
            compressed_size,
            uncompressed_size,
            name_length,
            extra_length,
        ) = LOCAL_ZIP_HEADER.unpack(fixed)
        _require(signature == LOCAL_ZIP_SIGNATURE, "ZIP local header signature differs")
        raw_name = file_object.read(name_length)
        raw_extra = file_object.read(extra_length)
        _require(
            len(raw_name) == name_length and len(raw_extra) == extra_length,
            "ZIP local name or extra field is truncated",
        )
    except (OSError, struct.error) as exc:
        raise StaticInspectionError("ZIP local header cannot be replayed") from exc
    _require(flags == info.flag_bits, "ZIP central/local flag bits differ")
    _require(method == info.compress_type, "ZIP central/local compression method differs")
    _require(raw_name == _zip_central_filename_bytes(info), "ZIP central/local filename differs")
    _parse_zip_extra_fields(raw_extra, "ZIP local header")
    if flags & 0x08:
        _require(crc32_value in {0, info.CRC}, "ZIP local CRC differs from central directory")
        _require(
            compressed_size in {0, info.compress_size},
            "ZIP local compressed size differs from central directory",
        )
        _require(
            uncompressed_size in {0, info.file_size},
            "ZIP local uncompressed size differs from central directory",
        )
    else:
        _require(crc32_value == info.CRC, "ZIP central/local CRC differs")
        _require(compressed_size == info.compress_size, "ZIP central/local compressed size differs")
        _require(uncompressed_size == info.file_size, "ZIP central/local size differs")
    return info.header_offset + LOCAL_ZIP_HEADER.size + name_length + extra_length


def _validate_raw_deflate_stream(file_object, data_offset, info):
    """Require one raw-DEFLATE stream to consume exactly its declared byte range."""

    _require(info.compress_type == zipfile.ZIP_DEFLATED, "raw DEFLATE method differs")
    decompressor = zlib.decompressobj(-zlib.MAX_WBITS)
    remaining = info.compress_size
    observed_size = 0
    observed_crc = 0
    try:
        file_object.seek(data_offset)
        while remaining:
            chunk = file_object.read(min(CHUNK_BYTES, remaining))
            _require(type(chunk) is bytes and chunk, "raw DEFLATE stream ended early")
            remaining -= len(chunk)
            pending = chunk
            while pending:
                output = decompressor.decompress(pending, CHUNK_BYTES)
                pending = decompressor.unconsumed_tail
                _require(
                    not decompressor.unused_data,
                    "raw DEFLATE stream has bytes after its end marker",
                )
                observed_size += len(output)
                _require(
                    observed_size <= info.file_size,
                    "raw DEFLATE output exceeds declared member size",
                )
                observed_crc = zlib.crc32(output, observed_crc)
            if decompressor.eof:
                _require(
                    remaining == 0,
                    "raw DEFLATE stream ends before declared compressed size",
                )
        _require(decompressor.eof, "raw DEFLATE stream lacks an end marker")
        _require(
            not decompressor.unused_data and not decompressor.unconsumed_tail,
            "raw DEFLATE stream was not consumed exactly",
        )
    except (OSError, zlib.error) as exc:
        raise StaticInspectionError("raw DEFLATE stream cannot be replayed") from exc
    _require(observed_size == info.file_size, "raw DEFLATE output size differs")
    _require((observed_crc & 0xFFFFFFFF) == info.CRC, "raw DEFLATE CRC differs")


def _validate_zip_central_directory(file_object, archive, infos, artifact_size):
    _require(artifact_size >= ZIP_EOCD.size, "ZIP is smaller than one EOCD record")
    file_object.seek(artifact_size - ZIP_EOCD.size)
    raw_eocd = file_object.read(ZIP_EOCD.size)
    _require(len(raw_eocd) == ZIP_EOCD.size, "ZIP EOCD is truncated")
    try:
        (
            signature,
            disk_number,
            central_disk,
            disk_entries,
            total_entries,
            central_size,
            central_offset,
            comment_length,
        ) = ZIP_EOCD.unpack(raw_eocd)
    except struct.error as exc:
        raise StaticInspectionError("ZIP EOCD cannot be parsed") from exc
    _require(signature == ZIP_EOCD_SIGNATURE, "ZIP EOCD does not end at physical EOF")
    _require(comment_length == 0, "ZIP EOCD comment or trailing bytes are forbidden")
    _require(disk_number == 0 and central_disk == 0, "multi-disk ZIP is forbidden")
    _require(disk_entries == total_entries == len(infos), "ZIP EOCD member count differs")
    _require(total_entries != 0xFFFF, "ZIP64 EOCD member count is unsupported")
    _require(
        central_size != 0xFFFFFFFF and central_offset != 0xFFFFFFFF,
        "ZIP64 EOCD offsets are unsupported",
    )
    _require(
        central_offset + central_size == artifact_size - ZIP_EOCD.size,
        "ZIP central directory does not cover through EOCD",
    )
    _require(archive.start_dir == central_offset, "ZIP parser central offset differs from EOCD")
    file_object.seek(central_offset)
    for index, info in enumerate(infos):
        fixed = file_object.read(CENTRAL_ZIP_HEADER.size)
        _require(len(fixed) == CENTRAL_ZIP_HEADER.size, "ZIP central header is truncated")
        try:
            values = CENTRAL_ZIP_HEADER.unpack(fixed)
        except struct.error as exc:
            raise StaticInspectionError("ZIP central header cannot be parsed") from exc
        _require(values[0] == CENTRAL_ZIP_SIGNATURE, "ZIP central header signature differs")
        (
            _signature,
            _create_version,
            _extract_version,
            flags,
            method,
            _mtime,
            _mdate,
            crc32_value,
            compressed_size,
            uncompressed_size,
            name_length,
            extra_length,
            member_comment_length,
            disk_start,
            internal_attr,
            external_attr,
            local_offset,
        ) = values
        raw_name = file_object.read(name_length)
        raw_extra = file_object.read(extra_length)
        raw_comment = file_object.read(member_comment_length)
        _require(
            len(raw_name) == name_length
            and len(raw_extra) == extra_length
            and len(raw_comment) == member_comment_length,
            "ZIP central variable fields are truncated",
        )
        _require(member_comment_length == 0, "ZIP member comments are forbidden")
        _require(disk_start == 0, "multi-disk ZIP member is forbidden")
        _require(
            raw_name == _zip_central_filename_bytes(info), "ZIP replayed central filename differs"
        )
        _require(flags == info.flag_bits, "ZIP replayed central flags differ")
        _require(method == info.compress_type, "ZIP replayed central method differs")
        _require(crc32_value == info.CRC, "ZIP replayed central CRC differs")
        _require(
            compressed_size == info.compress_size,
            "ZIP replayed central compressed size differs",
        )
        _require(uncompressed_size == info.file_size, "ZIP replayed central size differs")
        _require(
            internal_attr == info.internal_attr,
            "ZIP replayed central internal attributes differ",
        )
        _require(
            external_attr == info.external_attr,
            "ZIP replayed central external attributes differ",
        )
        _require(local_offset == info.header_offset, "ZIP replayed central local offset differs")
        _parse_zip_extra_fields(raw_extra, f"ZIP central member {index}")
    _require(
        file_object.tell() == central_offset + central_size,
        "ZIP central directory contains hidden or unsupported structures",
    )


def _preflight_zip_eocd(file_object, artifact_size, limits):
    """Reject ZIP64, comments, trailing bytes, and excess entries before ZipFile allocation."""

    _require(artifact_size >= ZIP_EOCD.size, "ZIP is smaller than one EOCD record")
    file_object.seek(artifact_size - ZIP_EOCD.size)
    raw = file_object.read(ZIP_EOCD.size)
    _require(len(raw) == ZIP_EOCD.size, "ZIP EOCD is truncated")
    try:
        values = ZIP_EOCD.unpack(raw)
    except struct.error as exc:
        raise StaticInspectionError("ZIP EOCD cannot be parsed") from exc
    _require(values[0] == ZIP_EOCD_SIGNATURE, "ZIP EOCD does not end at physical EOF")
    _require(values[1] == 0 and values[2] == 0, "multi-disk ZIP is forbidden")
    _require(values[3] == values[4], "ZIP EOCD member counts differ")
    _require(values[4] != 0xFFFF, "ZIP64 member count is unsupported")
    _require(
        values[4] <= limits["maximum_archive_member_count"],
        "ZIP member count exceeds its limit",
    )
    _require(
        values[5] != 0xFFFFFFFF and values[6] != 0xFFFFFFFF, "ZIP64 EOCD offsets are unsupported"
    )
    _require(
        values[5] <= limits["maximum_zip_central_directory_bytes"],
        "ZIP central directory exceeds its preallocation limit",
    )
    _require(values[7] == 0, "ZIP comments or trailing bytes are forbidden")
    _require(
        values[6] + values[5] == artifact_size - ZIP_EOCD.size,
        "ZIP central directory does not cover through EOCD",
    )
    file_object.seek(0)


def _preflight_zip_infos(infos, artifact_size, limits):
    """Validate every central-directory metadata limit before local or payload replay."""

    members = []
    normalized_paths = set()
    total_payload = 0
    metadata_names = {"METADATA", "WHEEL", "RECORD"}
    for index, info in enumerate(infos):
        _require(info.orig_filename == info.filename, "ZIP filename contains a NUL suffix")
        _require((info.flag_bits & 0x1) == 0, "encrypted ZIP members are forbidden")
        _require(
            info.compress_type in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED},
            "ZIP compression method is unsupported",
        )
        _require(info.file_size >= 0 and info.compress_size >= 0, "ZIP member size is invalid")
        _require(
            info.file_size <= limits["maximum_member_size_bytes"],
            "ZIP member exceeds size limit",
        )
        if info.file_size:
            _require(info.compress_size > 0, "ZIP nonempty member has zero compressed size")
            _require(
                info.file_size <= info.compress_size * limits["maximum_zip_member_expansion_ratio"],
                "ZIP member expansion ratio exceeds its limit",
            )
        member_type, mode = _zip_member_type(info)
        path = _normalized_archive_path(
            info.filename,
            f"ZIP member {index} path",
            limits["maximum_path_utf8_bytes"],
            directory=member_type == "DIRECTORY",
        )
        _require(path not in normalized_paths, "ZIP has a duplicate normalized path")
        normalized_paths.add(path)
        _require((mode & 0o6000) == 0, "ZIP member has setuid/setgid mode")
        capture_limit = 0
        if "/" in path and path.split("/")[-1] in metadata_names and ".dist-info/" in path:
            capture_limit = limits["maximum_metadata_member_bytes"]
        if member_type == "SYMLINK":
            capture_limit = limits["maximum_path_utf8_bytes"]
        if capture_limit:
            _require(info.file_size <= capture_limit, "ZIP captured member exceeds its size limit")
        total_payload += info.file_size
        _require(
            total_payload <= limits["maximum_archive_payload_bytes"],
            "ZIP payload total exceeds its limit",
        )
        members.append(
            {
                "capture_limit": capture_limit,
                "info": info,
                "member_type": member_type,
                "mode": mode,
                "path": path,
            }
        )
    _require(
        total_payload <= artifact_size * limits["maximum_zip_payload_expansion_ratio"],
        "ZIP payload expansion ratio exceeds its limit",
    )
    return members, total_payload


def _validate_zip_layout(file_object, archive, infos):
    _require(
        infos[0].header_offset == 0,
        "ZIP has a self-extracting prefix or hidden leading bytes",
    )
    ordered = sorted(infos, key=lambda item: item.header_offset)
    _require(
        len({item.header_offset for item in ordered}) == len(ordered),
        "ZIP local headers overlap",
    )
    for index, info in enumerate(ordered):
        data_offset = _parse_zip_local_header(file_object, info)
        data_end = data_offset + info.compress_size
        if info.compress_type == zipfile.ZIP_DEFLATED:
            _validate_raw_deflate_stream(file_object, data_offset, info)
        next_offset = (
            ordered[index + 1].header_offset if index + 1 < len(ordered) else archive.start_dir
        )
        _require(data_end <= next_offset, "ZIP compressed member overlaps another structure")
        gap = next_offset - data_end
        if info.flag_bits & 0x08:
            _require(gap in {12, 16}, "ZIP data descriptor has unsupported size or hidden bytes")
            file_object.seek(data_end)
            descriptor = file_object.read(gap)
            _require(len(descriptor) == gap, "ZIP data descriptor is truncated")
            if gap == 16:
                _require(descriptor[:4] == b"PK\x07\x08", "ZIP data descriptor signature differs")
                descriptor = descriptor[4:]
            try:
                crc32_value, compressed_size, uncompressed_size = struct.unpack("<III", descriptor)
            except struct.error as exc:
                raise StaticInspectionError("ZIP data descriptor cannot be parsed") from exc
            _require(crc32_value == info.CRC, "ZIP descriptor CRC differs")
            _require(
                compressed_size == info.compress_size,
                "ZIP descriptor compressed size differs",
            )
            _require(uncompressed_size == info.file_size, "ZIP descriptor size differs")
        else:
            _require(gap == 0, "ZIP has hidden bytes between declared structures")


def _parse_wheel_filename(filename):
    _require(filename.endswith(".whl"), "wheel artifact filename lacks .whl")
    components = filename[:-4].split("-")
    _require(len(components) in {5, 6}, "wheel filename field count is unsupported")
    distribution = components[0]
    version = components[1]
    build = components[2] if len(components) == 6 else None
    tag_fields = components[-3:]
    _require(distribution and version, "wheel filename has an empty identity field")
    if build is not None:
        _require(re.fullmatch(r"[0-9][A-Za-z0-9_.]*", build), "wheel build tag is invalid")
    alternatives = []
    for field in tag_fields:
        values = field.split(".")
        _require(
            values and all(re.fullmatch(r"[A-Za-z0-9_]+", item) for item in values),
            "wheel filename tag is invalid",
        )
        alternatives.append(values)
    tags = sorted(
        f"{python_tag}-{abi_tag}-{platform_tag}"
        for python_tag in alternatives[0]
        for abi_tag in alternatives[1]
        for platform_tag in alternatives[2]
    )
    return {
        "build_tag": build,
        "distribution_filename_token": distribution,
        "filename_tags": tags,
        "version_filename_token": version,
    }


def _metadata_headers(raw, name):
    try:
        text = raw.decode("utf-8")
        message = Parser().parsestr(text)
    except (UnicodeDecodeError, ValueError) as exc:
        raise StaticInspectionError(name + " is not valid UTF-8 metadata") from exc
    return message


def _one_header(message, header, name):
    values = message.get_all(header, [])
    _require(len(values) == 1, name + " must contain exactly one " + header + " header")
    value = values[0]
    _require(type(value) is str and value and value == value.strip(), name + " header is invalid")
    _require(
        "\x00" not in value and "\r" not in value and "\n" not in value,
        name + " header is unsafe",
    )
    return value


def _normalized_distribution_name(value):
    return NORMALIZE_NAME_RE.sub("-", value).lower()


def _urlsafe_sha256(value, name):
    _require(type(value) is str and value, name + " hash is empty")
    padding = "=" * ((4 - len(value) % 4) % 4)
    try:
        digest = base64.b64decode((value + padding).encode("ascii"), altchars=b"-_", validate=True)
    except (UnicodeEncodeError, binascii.Error) as exc:
        raise StaticInspectionError(name + " hash is not canonical base64url") from exc
    _require(len(digest) == 32, name + " hash is not a SHA-256 digest")
    canonical = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    _require(canonical == value, name + " hash has noncanonical base64url encoding")
    return digest.hex()


def _validate_wheel_metadata(filename, by_path, captured_metadata, member_hashes, limits):
    identity = _parse_wheel_filename(filename)
    dist_info_roots = set()
    for path in by_path:
        first = path.split("/", 1)[0]
        if first.endswith(".dist-info"):
            dist_info_roots.add(first)
    _require(len(dist_info_roots) == 1, "wheel must contain one unique .dist-info root")
    dist_info_root = next(iter(dist_info_roots))
    distribution_token = identity["distribution_filename_token"]
    version_token = identity["version_filename_token"]
    expected_root = f"{distribution_token}-{version_token}.dist-info"
    _require(dist_info_root == expected_root, "wheel .dist-info root differs from filename")
    metadata_path = dist_info_root + "/METADATA"
    wheel_path = dist_info_root + "/WHEEL"
    record_path = dist_info_root + "/RECORD"
    _require(
        set(captured_metadata) == {metadata_path, wheel_path, record_path},
        "wheel lacks one exact bounded METADATA/WHEEL/RECORD member",
    )
    metadata = _metadata_headers(captured_metadata[metadata_path], "wheel METADATA")
    metadata_name = _one_header(metadata, "Name", "wheel METADATA")
    metadata_version = _one_header(metadata, "Version", "wheel METADATA")
    _require(
        _normalized_distribution_name(metadata_name)
        == _normalized_distribution_name(identity["distribution_filename_token"]),
        "wheel METADATA Name differs from filename",
    )
    _require(
        metadata_version == identity["version_filename_token"],
        "wheel METADATA Version differs from filename",
    )
    wheel_metadata = _metadata_headers(captured_metadata[wheel_path], "wheel WHEEL")
    wheel_version = _one_header(wheel_metadata, "Wheel-Version", "wheel WHEEL")
    _require(wheel_version == "1.0", "wheel Wheel-Version is unsupported")
    purelib = _one_header(wheel_metadata, "Root-Is-Purelib", "wheel WHEEL")
    _require(purelib.lower() in {"true", "false"}, "wheel Root-Is-Purelib is invalid")
    wheel_tags = wheel_metadata.get_all("Tag", [])
    _require(
        wheel_tags and len(wheel_tags) == len(set(wheel_tags)),
        "wheel WHEEL tags are absent/duplicate",
    )
    for tag in wheel_tags:
        _require(
            type(tag) is str and re.fullmatch(r"[A-Za-z0-9_.]+-[A-Za-z0-9_.]+-[A-Za-z0-9_.]+", tag),
            "wheel WHEEL tag is invalid",
        )
    _require(
        sorted(wheel_tags) == identity["filename_tags"],
        "wheel WHEEL tags differ from filename",
    )

    try:
        record_text = captured_metadata[record_path].decode("utf-8")
    except UnicodeDecodeError as exc:
        raise StaticInspectionError("wheel RECORD is not UTF-8") from exc
    _require("\x00" not in record_text and "\r" not in record_text, "wheel RECORD has NUL/CR")
    try:
        rows = list(csv.reader(io.StringIO(record_text, newline=""), strict=True))
    except (csv.Error, TypeError) as exc:
        raise StaticInspectionError("wheel RECORD is malformed CSV") from exc
    _require(rows, "wheel RECORD has no rows")
    record_rows = {}
    for index, row in enumerate(rows):
        _require(len(row) == 3, "wheel RECORD row does not have three fields")
        path = _normalized_archive_path(
            row[0], f"wheel RECORD row {index} path", limits["maximum_path_utf8_bytes"]
        )
        _require(path not in record_rows, "wheel RECORD repeats a normalized path")
        record_rows[path] = (row[1], row[2])
    expected_paths = {
        path for path, record in by_path.items() if record["member_type"] != "DIRECTORY"
    }
    _require(
        set(record_rows) == expected_paths,
        "wheel RECORD coverage differs from archive members",
    )
    for path in sorted(expected_paths):
        hash_field, size_field = record_rows[path]
        if path == record_path:
            _require(
                hash_field == "" and size_field == "",
                "wheel RECORD self row must have blank hash/size",
            )
            continue
        _require(hash_field.startswith("sha256="), "wheel RECORD uses a non-sha256 hash")
        recorded_hex = _urlsafe_sha256(hash_field[len("sha256=") :], "wheel RECORD " + path)
        _require(recorded_hex == member_hashes[path][0], "wheel RECORD member hash differs")
        _require(
            size_field.isdigit() and str(int(size_field)) == size_field,
            "wheel RECORD size is invalid",
        )
        _require(int(size_field) == member_hashes[path][1], "wheel RECORD member size differs")
    identity.update(
        {
            "dist_info_root": dist_info_root,
            "metadata_name": metadata_name,
            "metadata_version": metadata_version,
            "record_member_count": len(record_rows),
            "root_is_purelib": purelib.lower() == "true",
            "wheel_tags": sorted(wheel_tags),
        }
    )
    return identity


def inspect_wheel_file(file_object, artifact_size, artifact_filename, limits, zip_policy):
    """Inspect a wheel ZIP by central/local replay and streaming every payload."""

    _positive_int(artifact_size, "wheel artifact size", limits["maximum_artifact_size_bytes"])
    _preflight_zip_eocd(file_object, artifact_size, limits)
    try:
        archive = zipfile.ZipFile(file_object, mode="r")
        infos = archive.infolist()
    except (zipfile.BadZipFile, OSError) as exc:
        raise StaticInspectionError("wheel ZIP cannot be parsed") from exc
    try:
        _require(infos, "wheel ZIP has no members")
        _require(
            len(infos) <= limits["maximum_archive_member_count"],
            "ZIP member count exceeds its limit",
        )
        _require(archive.comment == b"", "ZIP archive comments are forbidden")
        _validate_zip_central_directory(file_object, archive, infos, artifact_size)
        preflight_members, total_payload = _preflight_zip_infos(infos, artifact_size, limits)
        _validate_zip_layout(file_object, archive, infos)
        member_records = []
        by_path = {}
        captured_metadata = {}
        member_hashes = {}
        elf_candidates = []
        pending_symlinks = []
        for preflight in preflight_members:
            capture_limit = preflight["capture_limit"]
            info = preflight["info"]
            member_type = preflight["member_type"]
            mode = preflight["mode"]
            path = preflight["path"]
            try:
                reader = archive.open(info, mode="r")
                try:
                    digest, observed_crc, first_four, captured = _stream_exact(
                        reader, info.file_size, "ZIP member " + path, capture_limit=capture_limit
                    )
                finally:
                    reader.close()
            except (zipfile.BadZipFile, RuntimeError, OSError, zlib.error) as exc:
                raise StaticInspectionError("ZIP member payload replay failed") from exc
            _require(observed_crc == info.CRC, "ZIP member CRC differs from central directory")
            link_target = None
            resolved_target = None
            elf_candidate = member_type == "REGULAR" and first_four == b"\x7fELF"
            if member_type == "SYMLINK":
                try:
                    link_target = captured.decode("utf-8")
                except UnicodeDecodeError as exc:
                    raise StaticInspectionError("ZIP symlink target is not UTF-8") from exc
                resolved_target = _resolved_link_target(
                    path, link_target, limits["maximum_path_utf8_bytes"], root_relative=False
                )
                pending_symlinks.append(resolved_target)
            if capture_limit and member_type != "SYMLINK":
                _require(path not in captured_metadata, "wheel metadata path is duplicated")
                captured_metadata[path] = captured
            if elf_candidate:
                elf_candidates.append(
                    {"path": path, "sha256": digest, "size_bytes": info.file_size}
                )
            record = {
                "compressed_size_bytes": info.compress_size,
                "compression_method": info.compress_type,
                "crc32_hex": format(info.CRC, "08x"),
                "elf_candidate": elf_candidate,
                "link_target": link_target,
                "member_type": member_type,
                "mode_octal": format(mode & 0o7777, "04o"),
                "path": path,
                "payload_sha256": digest,
                "size_bytes": info.file_size,
            }
            member_records.append(record)
            by_path[path] = record
            if member_type != "DIRECTORY":
                member_hashes[path] = (digest, info.file_size)
        for target in pending_symlinks:
            _require(target in by_path, "ZIP symlink target is absent from the archive")
        wheel_identity = _validate_wheel_metadata(
            artifact_filename, by_path, captured_metadata, member_hashes, limits
        )
        return {
            "archive_type": "WHEEL_ZIP",
            "elf_candidates": elf_candidates,
            "member_count": len(member_records),
            "member_manifest_sha256": sha256_bytes(canonical_json_bytes(member_records)),
            "payload_byte_count": total_payload,
            "raw_deflate_exact_end_replay_passed": True,
            "wheel_identity": wheel_identity,
        }
    finally:
        archive.close()


def _stable_fields(state):
    names = (
        "st_dev",
        "st_ino",
        "st_mode",
        "st_nlink",
        "st_size",
        "st_mtime_ns",
        "st_ctime_ns",
        "st_uid",
        "st_gid",
    )
    return tuple(getattr(state, name) for name in names)


def _state_record(state):
    return {
        "device": state.st_dev,
        "gid": state.st_gid,
        "inode": state.st_ino,
        "link_count": state.st_nlink,
        "mode_octal": format(stat.S_IMODE(state.st_mode), "04o"),
        "size_bytes": state.st_size,
        "uid": state.st_uid,
    }


def _physical_existing_directory(path, name, expected_mode=None):
    path = os.path.abspath(path)
    _require(
        os.path.isdir(path) and not os.path.islink(path),
        name + " is not a physical directory",
    )
    _require(os.path.realpath(path) == path, name + " traverses a symbolic-link component")
    state = os.stat(path, follow_symlinks=False)
    _require(stat.S_ISDIR(state.st_mode), name + " is not a directory")
    if os.name != "nt":
        _require(state.st_uid == os.geteuid(), name + " owner differs from the inspection user")
        _require((stat.S_IMODE(state.st_mode) & 0o022) == 0, name + " is group/other writable")
        if expected_mode is not None:
            _require(stat.S_IMODE(state.st_mode) == expected_mode, name + " mode differs")
    return path


def _open_readonly_nofollow(path, name):
    _require(os.name != "nt", "Phase A0 bundle inspection is Linux-only")
    _require(hasattr(os, "O_NOFOLLOW"), "platform lacks required O_NOFOLLOW support")
    _require(hasattr(os, "O_NONBLOCK"), "platform lacks required O_NONBLOCK support")
    _require(hasattr(os, "O_DIRECTORY"), "platform lacks required O_DIRECTORY support")
    _require(
        os.open in os.supports_dir_fd and os.stat in os.supports_dir_fd,
        "platform lacks required directory-relative open support",
    )
    absolute = os.path.abspath(path)
    parent = _physical_existing_directory(os.path.dirname(absolute), name + " parent")
    basename = os.path.basename(absolute)
    _require(
        basename not in {"", ".", ".."} and os.path.join(parent, basename) == absolute,
        name + " path is not one parent-relative component",
    )
    parent_before = os.stat(parent, follow_symlinks=False)
    parent_descriptor = os.open(
        parent,
        os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY | os.O_NONBLOCK,
    )
    descriptor = None
    try:
        opened_parent = os.fstat(parent_descriptor)
        _require(stat.S_ISDIR(opened_parent.st_mode), name + " parent is not a directory")
        _require(
            (opened_parent.st_dev, opened_parent.st_ino)
            == (parent_before.st_dev, parent_before.st_ino),
            name + " parent changed before directory-relative open",
        )
        descriptor = os.open(
            basename,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
            dir_fd=parent_descriptor,
        )
        opened_file = os.fstat(descriptor)
        path_state = os.stat(basename, dir_fd=parent_descriptor, follow_symlinks=False)
        _require(
            (opened_file.st_dev, opened_file.st_ino) == (path_state.st_dev, path_state.st_ino),
            name + " path changed during directory-relative open",
        )
        parent_after = os.fstat(parent_descriptor)
        _require(
            _stable_fields(opened_parent) == _stable_fields(parent_after),
            name + " parent changed during directory-relative open",
        )
        return descriptor
    except BaseException:
        if descriptor is not None:
            os.close(descriptor)
        raise
    finally:
        os.close(parent_descriptor)


def _read_stable_regular(path, maximum_bytes, name, expected_mode=None):
    descriptor = _open_readonly_nofollow(path, name)
    chunks = []
    byte_count = 0
    try:
        before = os.fstat(descriptor)
        _require(stat.S_ISREG(before.st_mode), name + " is not a regular file")
        _require(before.st_nlink == 1, name + " has a hard-link alias")
        _require(0 < before.st_size <= maximum_bytes, name + " is empty or too large")
        if expected_mode is not None:
            _require(stat.S_IMODE(before.st_mode) == expected_mode, name + " mode differs")
            _require(before.st_uid == os.geteuid(), name + " owner differs")
        while True:
            chunk = os.read(descriptor, min(CHUNK_BYTES, maximum_bytes + 1 - byte_count))
            if not chunk:
                break
            chunks.append(chunk)
            byte_count += len(chunk)
            _require(byte_count <= maximum_bytes, name + " exceeds its byte limit")
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    _require(_stable_fields(before) == _stable_fields(after), name + " changed while read")
    _require(byte_count == before.st_size, name + " size changed while read")
    return b"".join(chunks), _state_record(before)


def _validate_contract(raw):
    _require(sha256_bytes(raw) == CONTRACT_SHA256, "inspection contract raw hash differs")
    contract = strict_json_bytes(raw, "inspection contract", canonical=False)
    _require(
        contract.get("schema_version") == CONTRACT_SCHEMA,
        "inspection contract schema differs",
    )
    _require(
        contract.get("admission")
        == {
            "formal_eligible": False,
            "research_execution_authorized": False,
            "status": "DRAFT_SYNTHETIC_TESTS_ONLY",
        },
        "inspection contract admission differs",
    )
    boundary = contract.get("operation_boundary")
    _require(type(boundary) is dict and boundary, "inspection operation boundary is absent")
    _require(
        all(value is False for value in boundary.values()),
        "inspection operation boundary enables work",
    )
    limits = contract.get("archive_limits")
    _require(type(limits) is dict, "inspection archive limits are absent")
    for key, value in limits.items():
        _positive_int(value, "inspection limit " + key)
    _require(limits["maximum_artifact_count"] == 42, "inspection artifact count limit differs")
    _require(
        limits["maximum_zip_central_directory_bytes"] <= limits["maximum_artifact_size_bytes"],
        "ZIP central-directory limit exceeds the artifact-size limit",
    )
    _require(
        contract.get("filesystem_input_policy")
        == {
            "nofollow_open_required": True,
            "nonblocking_open_before_fstat_required": True,
            "parent_directory_descriptor_relative_open_required": True,
            "stable_fstat_before_after_required": True,
            "unique_regular_file_required": True,
        },
        "inspection filesystem-input policy differs",
    )
    authority = contract.get("input_authority")
    _require(authority.get("artifact_count") == 42, "inspection authority artifact count differs")
    _require(
        authority.get("expected_portable_contract_raw_sha256") == PORTABLE_CONTRACT_SHA256,
        "inspection authority portable contract hash differs",
    )
    _require(
        authority.get("expected_stage_manifest_raw_sha256") == STAGE_MANIFEST_SHA256,
        "inspection authority stage manifest hash differs",
    )
    blockers = contract.get("blockers")
    _require(
        type(blockers) is list and blockers == sorted(set(blockers)),
        "inspection blockers differ",
    )
    _require(
        contract.get("output_policy", {}).get("receipt_origin_or_execution_absence_attested")
        is False,
        "inspection contract overclaims receipt provenance",
    )
    _require(
        "SCHILY.filetype" in contract.get("tar_policy", {}).get("dangerous_pax_prefixes", []),
        "inspection tar policy omits SCHILY.filetype",
    )
    _require(
        contract.get("zip_policy", {}).get(
            "raw_deflate_stream_must_end_exactly_at_declared_compressed_size"
        )
        is True,
        "inspection ZIP raw-DEFLATE policy differs",
    )
    _require(
        contract.get("verification_replay_policy")
        == {
            "expected_inspector_source_sha256_must_be_pinned_before_exec": True,
            "independent_parser_implementation_claimed": False,
            "replay_kind": "SAME_PINNED_INSPECTOR_IMPLEMENTATION",
        },
        "inspection verification-replay policy differs",
    )
    return contract


def _validate_portable_contract(raw):
    _require(sha256_bytes(raw) == PORTABLE_CONTRACT_SHA256, "portable contract raw hash differs")
    value = strict_json_bytes(raw, "portable contract", canonical=False)
    _require(
        value.get("schema_version") == "COMMON_LINUX_PORTABLE_RUNTIME_LOCK-v0.2.1",
        "portable contract schema differs",
    )
    _require(value.get("formal_eligible") is False, "portable contract formal flag differs")
    _require(
        value.get("research_execution_authorized") is False,
        "portable contract research flag differs",
    )
    admission = value.get("admission")
    _require(type(admission) is dict, "portable contract admission is absent")
    _require(admission.get("formal_eligible") is False, "portable admission formal flag differs")
    _require(
        admission.get("research_execution_authorized") is False,
        "portable admission research flag differs",
    )
    projection = value.get("artifact_bundle_projection")
    _require(type(projection) is dict, "portable artifact projection is absent")
    _require(projection.get("artifact_count") == 42, "portable projection count differs")
    _require(
        projection.get("canonical_manifest_sha256") == STAGE_MANIFEST_SHA256,
        "portable projection manifest hash differs",
    )
    return value


def _validate_stage_manifest(raw, limits):
    _require(sha256_bytes(raw) == STAGE_MANIFEST_SHA256, "stage manifest raw hash differs")
    manifest = strict_json_bytes(raw, "stage manifest", canonical=True)
    _exact_keys(
        manifest,
        {"artifacts", "bundle_id", "execution_policy", "network_policy", "schema_version"},
        "stage manifest",
    )
    _require(manifest["schema_version"] == STAGE_SCHEMA, "stage manifest schema differs")
    _identifier(manifest["bundle_id"], "stage bundle id")
    _require(
        manifest["execution_policy"]
        == {
            "artifact_execution_allowed": False,
            "artifact_unpacking_allowed": False,
            "pinn_training_allowed": False,
            "sumo_traffic_process_allowed": False,
            "traci_connection_allowed": False,
        },
        "stage execution policy differs",
    )
    artifacts = manifest["artifacts"]
    _require(type(artifacts) is list and len(artifacts) == 42, "stage artifact count differs")
    _require(
        len(artifacts) <= limits["maximum_artifact_count"],
        "stage count exceeds inspection limit",
    )
    ids = []
    filenames = []
    total_bytes = 0
    for index, record in enumerate(artifacts):
        _exact_keys(
            record,
            {"artifact_id", "filename", "sha256", "size_bytes", "source_kind", "url"},
            f"stage artifact {index}",
        )
        ids.append(_identifier(record["artifact_id"], "stage artifact id"))
        filename = record["filename"]
        _require(
            type(filename) is str
            and filename
            and filename == os.path.basename(filename)
            and "\x00" not in filename
            and "\\" not in filename
            and "/" not in filename,
            "stage artifact filename is unsafe",
        )
        filenames.append(filename)
        _sha256_value(record["sha256"], "stage artifact hash")
        _positive_int(
            record["size_bytes"],
            "stage artifact size",
            limits["maximum_artifact_size_bytes"],
        )
        _identifier(record["source_kind"], "stage artifact source kind")
        _require(
            type(record["url"]) is str and record["url"].startswith("https://"),
            "stage artifact URL is not HTTPS",
        )
        total_bytes += record["size_bytes"]
    _require(ids == sorted(ids) and len(ids) == len(set(ids)), "stage artifact ids differ")
    _require(len(filenames) == len(set(filenames)), "stage artifact filenames repeat")
    return manifest, total_bytes


def _expected_bundle_receipt(manifest):
    artifacts = []
    for record in manifest["artifacts"]:
        artifacts.append(
            {
                "artifact_id": record["artifact_id"],
                "filename": record["filename"],
                "sha256": record["sha256"],
                "size_bytes": record["size_bytes"],
                "source_url_sha256": sha256_bytes(record["url"].encode("utf-8")),
            }
        )
    return {
        "artifact_set_sha256": sha256_bytes(canonical_json_bytes(artifacts)),
        "artifacts": artifacts,
        "bundle_id": manifest["bundle_id"],
        "execution_claims": {
            "artifact_execution_performed": False,
            "artifact_unpacking_performed": False,
            "pinn_training_performed": False,
            "sumo_traffic_process_started": False,
            "traci_connection_opened": False,
        },
        "manifest_sha256": STAGE_MANIFEST_SHA256,
        "schema_version": BUNDLE_RECEIPT_SCHEMA,
    }


def _validate_bundle_receipt(raw, expected_sha256, manifest):
    _sha256_value(expected_sha256, "external bundle receipt hash")
    _require(sha256_bytes(raw) == expected_sha256, "bundle receipt external hash differs")
    value = strict_json_bytes(raw, "bundle receipt", canonical=True)
    expected = _expected_bundle_receipt(manifest)
    _require(value == expected, "bundle receipt differs from manifest-derived receipt")
    return value


def _validate_bundle_report(raw, expected_sha256, manifest, total_artifact_bytes):
    _sha256_value(expected_sha256, "external bundle report hash")
    _require(sha256_bytes(raw) == expected_sha256, "bundle report external hash differs")
    value = strict_json_bytes(raw, "bundle verification report", canonical=True)
    _exact_keys(
        value,
        {
            "artifact_byte_count",
            "artifact_bytes_verified",
            "artifact_count",
            "artifact_execution_absence_proven",
            "artifact_set_sha256",
            "bundle_id",
            "bundle_tree_complete",
            "deterministic_receipt_bytes_matched",
            "formal_runtime_admission",
            "manifest_sha256",
            "publisher_authentication_proven",
            "receipt_origin_authenticated",
            "schema_version",
            "stager_code_identity_proven",
            "staging_helper_sha256_observed",
        },
        "bundle verification report",
    )
    expected_receipt = _expected_bundle_receipt(manifest)
    _require(value["schema_version"] == BUNDLE_REPORT_SCHEMA, "bundle report schema differs")
    _require(
        value["artifact_byte_count"] == total_artifact_bytes,
        "bundle report byte count differs",
    )
    _require(value["artifact_count"] == 42, "bundle report artifact count differs")
    _require(value["bundle_id"] == manifest["bundle_id"], "bundle report id differs")
    _require(value["manifest_sha256"] == STAGE_MANIFEST_SHA256, "bundle report manifest differs")
    _require(
        value["artifact_set_sha256"] == expected_receipt["artifact_set_sha256"],
        "bundle report artifact set differs",
    )
    for key in (
        "artifact_bytes_verified",
        "bundle_tree_complete",
        "deterministic_receipt_bytes_matched",
    ):
        _require(value[key] is True, "bundle report required verification flag is false")
    for key in (
        "artifact_execution_absence_proven",
        "formal_runtime_admission",
        "publisher_authentication_proven",
        "receipt_origin_authenticated",
        "stager_code_identity_proven",
    ):
        _require(value[key] is False, "bundle report overclaims " + key)
    _sha256_value(value["staging_helper_sha256_observed"], "bundle report helper hash")
    return value


def _inspect_artifact_path(path, record, limits, tar_policy, zip_policy):
    descriptor = _open_readonly_nofollow(path, "bundle artifact")
    digest = hashlib.sha256()
    byte_count = 0
    try:
        before = os.fstat(descriptor)
        _require(stat.S_ISREG(before.st_mode), "bundle artifact is not a regular file")
        _require(before.st_nlink == 1, "bundle artifact has a hard-link alias")
        _require(before.st_size == record["size_bytes"], "bundle artifact size differs")
        _require(stat.S_IMODE(before.st_mode) == 0o400, "bundle artifact mode is not 0400")
        _require(before.st_uid == os.geteuid(), "bundle artifact owner differs")
        while True:
            chunk = os.read(descriptor, CHUNK_BYTES)
            if not chunk:
                break
            byte_count += len(chunk)
            _require(byte_count <= record["size_bytes"], "bundle artifact exceeded locked size")
            digest.update(chunk)
        _require(byte_count == record["size_bytes"], "bundle artifact byte count differs")
        observed_sha256 = digest.hexdigest()
        _require(observed_sha256 == record["sha256"], "bundle artifact SHA-256 differs")
        os.lseek(descriptor, 0, os.SEEK_SET)
        duplicate = os.dup(descriptor)
        stream = os.fdopen(duplicate, "rb")
        try:
            filename = record["filename"]
            if filename.endswith(".whl"):
                archive_summary = inspect_wheel_file(
                    stream, byte_count, filename, limits, zip_policy
                )
            elif filename.endswith((".tar.gz", ".tgz", ".tar.xz", ".tar.bz2", ".tar")):
                archive_summary = inspect_tar_file(stream, byte_count, limits, tar_policy)
            else:
                raise StaticInspectionError("artifact archive type is unsupported")
        finally:
            stream.close()
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    _require(
        _stable_fields(before) == _stable_fields(after),
        "bundle artifact changed during inspection",
    )
    result = {
        "artifact_id": record["artifact_id"],
        "filename": record["filename"],
        "sha256": observed_sha256,
        "size_bytes": byte_count,
    }
    result.update(archive_summary)
    return result, _state_record(before)


def _uname_record():
    if not hasattr(os, "uname"):
        return None
    value = os.uname()
    return {
        "machine": value.machine,
        "release": value.release,
        "sysname": value.sysname,
        "version": value.version,
    }


def inspect_bundle(
    contract_raw,
    portable_contract_raw,
    stage_manifest_raw,
    bundle_receipt_raw,
    expected_bundle_receipt_sha256,
    bundle_report_raw,
    expected_bundle_report_sha256,
    bundle_dir,
):
    """Return deterministic inspection and private operation receipt bytes."""

    contract = _validate_contract(contract_raw)
    _validate_portable_contract(portable_contract_raw)
    limits = contract["archive_limits"]
    manifest, total_artifact_bytes = _validate_stage_manifest(stage_manifest_raw, limits)
    receipt = _validate_bundle_receipt(bundle_receipt_raw, expected_bundle_receipt_sha256, manifest)
    _validate_bundle_report(
        bundle_report_raw, expected_bundle_report_sha256, manifest, total_artifact_bytes
    )

    bundle_dir = _physical_existing_directory(bundle_dir, "bundle directory", expected_mode=0o700)
    directory_before = os.stat(bundle_dir, follow_symlinks=False)
    expected_names = {"bundle_manifest.canonical.json", "bundle_receipt.canonical.json"}
    expected_names.update(record["filename"] for record in manifest["artifacts"])
    _require(set(os.listdir(bundle_dir)) == expected_names, "bundle directory entries differ")
    captured_manifest_raw, manifest_state = _read_stable_regular(
        os.path.join(bundle_dir, "bundle_manifest.canonical.json"),
        4 * 1024 * 1024,
        "captured bundle manifest",
        expected_mode=0o600,
    )
    _require(captured_manifest_raw == stage_manifest_raw, "captured bundle manifest bytes differ")
    captured_receipt_raw, receipt_state = _read_stable_regular(
        os.path.join(bundle_dir, "bundle_receipt.canonical.json"),
        16 * 1024 * 1024,
        "captured bundle receipt",
        expected_mode=0o600,
    )
    _require(captured_receipt_raw == bundle_receipt_raw, "captured bundle receipt bytes differ")

    artifact_inspections = []
    artifact_states = []
    for record in manifest["artifacts"]:
        inspection, state_record = _inspect_artifact_path(
            os.path.join(bundle_dir, record["filename"]),
            record,
            limits,
            contract["tar_policy"],
            contract["zip_policy"],
        )
        artifact_inspections.append(inspection)
        state_record["artifact_id"] = record["artifact_id"]
        state_record["filename"] = record["filename"]
        state_record["stable_fstat_before_after"] = True
        artifact_states.append(state_record)

    _require(set(os.listdir(bundle_dir)) == expected_names, "bundle tree changed during inspection")
    directory_after = os.stat(bundle_dir, follow_symlinks=False)
    _require(
        _stable_fields(directory_before) == _stable_fields(directory_after),
        "bundle directory changed during inspection",
    )
    blockers = [
        value for value in contract["blockers"] if value != "REAL_42_ARTIFACT_BUNDLE_NOT_INSPECTED"
    ]
    inspection_receipt = {
        "archive_member_set_sha256": sha256_bytes(
            canonical_json_bytes(
                [
                    {
                        "artifact_id": item["artifact_id"],
                        "member_count": item["member_count"],
                        "member_manifest_sha256": item["member_manifest_sha256"],
                        "payload_byte_count": item["payload_byte_count"],
                    }
                    for item in artifact_inspections
                ]
            )
        ),
        "artifact_count": len(artifact_inspections),
        "artifact_set_sha256": receipt["artifact_set_sha256"],
        "artifacts": artifact_inspections,
        "blockers": blockers,
        "bundle_id": manifest["bundle_id"],
        "bundle_receipt_sha256": expected_bundle_receipt_sha256,
        "bundle_verification_report_sha256": expected_bundle_report_sha256,
        "claims": {
            "archive_extraction_performed": False,
            "artifact_execution_performed": False,
            "dynamic_loading_or_ldd_performed": False,
            "execution_absence_independently_attested": False,
            "payload_file_materialization_performed": False,
            "publisher_authentication_proven": False,
            "safe_extraction_authorized_or_proven": False,
        },
        "formal_eligible": False,
        "inspection_contract_sha256": CONTRACT_SHA256,
        "maximum_observed_artifact_size_bytes": max(
            item["size_bytes"] for item in artifact_inspections
        ),
        "portable_contract_sha256": PORTABLE_CONTRACT_SHA256,
        "research_execution_authorized": False,
        "schema_version": INSPECTION_SCHEMA,
        "stage_manifest_sha256": STAGE_MANIFEST_SHA256,
        "status": "PASS_STATIC_INSPECTION_ONLY",
        "total_artifact_bytes": total_artifact_bytes,
        "total_archive_member_count": sum(item["member_count"] for item in artifact_inspections),
        "total_declared_payload_bytes": sum(
            item["payload_byte_count"] for item in artifact_inspections
        ),
    }
    inspection_raw = canonical_json_bytes(inspection_receipt)
    operation_receipt = {
        "artifact_file_states": artifact_states,
        "bundle_control_file_states": {
            "bundle_manifest": manifest_state,
            "bundle_receipt": receipt_state,
        },
        "bundle_path_sha256": sha256_bytes(os.fsencode(bundle_dir)),
        "claims": {
            "archive_extraction_performed": False,
            "artifact_execution_performed": False,
            "dynamic_loading_or_ldd_performed": False,
            "network_access_performed": False,
            "payload_file_materialization_performed": False,
            "scientific_package_import_performed": False,
            "subprocess_started": False,
            "sumo_traffic_or_traci_performed": False,
            "training_or_scientific_inference_performed": False,
        },
        "formal_eligible": False,
        "inspection_receipt_sha256": sha256_bytes(inspection_raw),
        "nofollow_open_required_and_used": True,
        "nonblocking_open_before_fstat_required_and_used": True,
        "parent_directory_descriptor_relative_open_required_and_used": True,
        "platform": {"os_name": os.name, "python_version": sys.version, "uname": _uname_record()},
        "research_execution_authorized": False,
        "schema_version": OPERATION_SCHEMA,
        "stable_fstat_replay_performed": True,
    }
    return inspection_raw, canonical_json_bytes(operation_receipt)


def _prepare_output_path(path, bundle_dir, name):
    absolute = os.path.abspath(path)
    parent = _physical_existing_directory(os.path.dirname(absolute), name + " parent")
    _require(os.path.dirname(absolute) == parent, name + " parent path differs")
    _require(
        not (absolute == bundle_dir or absolute.startswith(bundle_dir + os.sep)),
        name + " must be outside the inspected bundle",
    )
    _require(not os.path.lexists(absolute), name + " already exists")
    return absolute, parent


def _write_receipt_pair(inspection_path, inspection_raw, operation_path, operation_raw, bundle_dir):
    _require(inspection_path != operation_path, "receipt output paths must differ")
    inspection_path, inspection_parent = _prepare_output_path(
        inspection_path, bundle_dir, "inspection receipt"
    )
    operation_path, operation_parent = _prepare_output_path(
        operation_path, bundle_dir, "operation receipt"
    )
    descriptors = []
    created_identities = {}
    paths = [inspection_path, operation_path]
    raws = [inspection_raw, operation_raw]
    try:
        for path in paths:
            descriptor = os.open(
                path,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                0o600,
            )
            descriptors.append(descriptor)
            opened_state = os.fstat(descriptor)
            created_identities[path] = (opened_state.st_dev, opened_state.st_ino)
        for index, descriptor in enumerate(descriptors):
            raw = raws[index]
            before = os.fstat(descriptor)
            _require(stat.S_ISREG(before.st_mode), "receipt output is not regular")
            _require(before.st_nlink == 1, "receipt output has a hard-link alias")
            _require(before.st_uid == os.geteuid(), "receipt output owner differs")
            os.fchmod(descriptor, 0o600)
            offset = 0
            while offset < len(raw):
                written = os.write(descriptor, raw[offset:])
                _require(written > 0, "receipt output write made no progress")
                offset += written
            os.fsync(descriptor)
            after = os.fstat(descriptor)
            _require(
                after.st_nlink == 1 and after.st_size == len(raw),
                "receipt output identity or size changed",
            )
            _require(stat.S_IMODE(after.st_mode) == 0o600, "receipt output mode differs")
        for index, path in enumerate(paths):
            descriptor = descriptors[index]
            path_state = os.stat(path, follow_symlinks=False)
            descriptor_state = os.fstat(descriptor)
            _require(stat.S_ISREG(path_state.st_mode), "receipt output path changed type")
            _require(
                (path_state.st_dev, path_state.st_ino)
                == (descriptor_state.st_dev, descriptor_state.st_ino),
                "receipt output path changed identity",
            )
        for descriptor in descriptors:
            os.close(descriptor)
        descriptors = []
        for parent in sorted(set([inspection_parent, operation_parent])):
            flags = os.O_RDONLY | os.O_NOFOLLOW
            if hasattr(os, "O_DIRECTORY"):
                flags |= os.O_DIRECTORY
            directory_descriptor = os.open(parent, flags)
            try:
                os.fsync(directory_descriptor)
            finally:
                os.close(directory_descriptor)
    except BaseException:
        for descriptor in descriptors:
            try:
                os.close(descriptor)
            except OSError:
                pass
        for path in paths:
            try:
                if os.path.isfile(path) and not os.path.islink(path):
                    state = os.stat(path, follow_symlinks=False)
                    identity = created_identities.get(path)
                    if (
                        identity is not None
                        and stat.S_ISREG(state.st_mode)
                        and state.st_nlink == 1
                        and (state.st_dev, state.st_ino) == identity
                    ):
                        os.unlink(path)
            except OSError:
                pass
        raise


def _parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inspection-contract", required=True)
    parser.add_argument("--portable-contract", required=True)
    parser.add_argument("--stage-manifest", required=True)
    parser.add_argument("--bundle-receipt", required=True)
    parser.add_argument("--expected-bundle-receipt-sha256", required=True)
    parser.add_argument("--bundle-verification-report", required=True)
    parser.add_argument("--expected-bundle-verification-report-sha256", required=True)
    parser.add_argument("--bundle-dir", required=True)
    parser.add_argument("--inspection-receipt-output", required=True)
    parser.add_argument("--operation-receipt-output", required=True)
    return parser.parse_args(argv)


def main(argv=None):
    arguments = _parse_args(argv)
    try:
        contract_raw, _ = _read_stable_regular(
            arguments.inspection_contract, 1024 * 1024, "inspection contract"
        )
        portable_raw, _ = _read_stable_regular(
            arguments.portable_contract, 16 * 1024 * 1024, "portable contract"
        )
        manifest_raw, _ = _read_stable_regular(
            arguments.stage_manifest, 4 * 1024 * 1024, "stage manifest"
        )
        bundle_receipt_raw, _ = _read_stable_regular(
            arguments.bundle_receipt, 16 * 1024 * 1024, "external bundle receipt"
        )
        bundle_report_raw, _ = _read_stable_regular(
            arguments.bundle_verification_report,
            4 * 1024 * 1024,
            "external bundle verification report",
        )
        inspection_raw, operation_raw = inspect_bundle(
            contract_raw,
            portable_raw,
            manifest_raw,
            bundle_receipt_raw,
            arguments.expected_bundle_receipt_sha256,
            bundle_report_raw,
            arguments.expected_bundle_verification_report_sha256,
            arguments.bundle_dir,
        )
        _write_receipt_pair(
            arguments.inspection_receipt_output,
            inspection_raw,
            arguments.operation_receipt_output,
            operation_raw,
            os.path.abspath(arguments.bundle_dir),
        )
    except (
        StaticInspectionError,
        OSError,
        ValueError,
        zipfile.BadZipFile,
        tarfile.TarError,
    ) as exc:
        print(f"portable artifact static inspection failed: {exc}", file=sys.stderr)
        return 2
    sys.stdout.buffer.write(
        canonical_json_bytes(
            {
                "inspection_receipt_sha256": sha256_bytes(inspection_raw),
                "operation_receipt_sha256": sha256_bytes(operation_raw),
                "schema_version": "PORTABLE-ARTIFACT-STATIC-INSPECTION-PUBLICATION-v0.1",
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

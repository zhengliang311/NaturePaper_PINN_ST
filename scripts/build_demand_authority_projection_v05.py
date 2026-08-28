#!/usr/bin/env python3
"""Build or verify the frozen demand-authority semantic projection.

The projection is generated only when PyYAML and ruamel.yaml produce the same
canonical JSON bytes for both frozen YAML authorities.  Formal DB-SV01 code
consumes the resulting commit-tracked JSON with the Python standard library;
it does not import either YAML package.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
import unicodedata
from pathlib import Path
from typing import Any, Sequence


SCHEMA_VERSION = "T2-DEMAND-AUTHORITY-PROJECTION-v0.1.0"
ALGORITHM_ID = (
    "T2-DUAL-YAML-TO-CANONICAL-ORDERED-JSON-PROJECTION-v0.1.0"
)
ROOT = Path(__file__).resolve().parents[1]
DEMAND_PATH = ROOT / "configs" / "physics" / "t2_demand_behaviour_contract_v0.5.yaml"
STRUCTURAL_PATH = ROOT / "configs" / "physics" / "t2_sumo_structural_contract.yaml"
OUTPUT_PATH = ROOT / "configs" / "physics" / "t2_demand_authority_projection_v0.5.json"
MAX_SOURCE_BYTES = 512_000


class ProjectionError(RuntimeError):
    """A source artifact or parser agreement check failed."""


def _canonical_json(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _source_bytes(path: Path) -> bytes:
    raw = path.read_bytes()
    if (
        not raw
        or len(raw) > MAX_SOURCE_BYTES
        or raw.startswith(b"\xef\xbb\xbf")
        or b"\r" in raw
        or not raw.endswith(b"\n")
    ):
        raise ProjectionError(f"{path.name} is not strict bounded UTF-8/LF")
    text = raw.decode("utf-8", errors="strict")
    if unicodedata.normalize("NFC", text) != text:
        raise ProjectionError(f"{path.name} is not Unicode NFC")
    return raw


def _pyyaml_projection(text: str) -> dict[str, Any]:
    try:
        import yaml
    except ImportError as error:
        raise ProjectionError("PyYAML is required to build the projection") from error

    class UniqueLoader(yaml.SafeLoader):
        pass

    def unique_mapping(loader: Any, node: Any, deep: bool = False) -> dict[Any, Any]:
        result: dict[Any, Any] = {}
        for key_node, value_node in node.value:
            key = loader.construct_object(key_node, deep=deep)
            if key in result:
                raise ProjectionError(f"duplicate YAML key: {key!r}")
            result[key] = loader.construct_object(value_node, deep=deep)
        return result

    UniqueLoader.add_constructor(
        yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
        unique_mapping,
    )
    value = yaml.load(text, Loader=UniqueLoader)
    if type(value) is not dict:
        raise ProjectionError("PyYAML projection root is not an exact object")
    return value


def _ruamel_projection(text: str) -> dict[str, Any]:
    try:
        from ruamel.yaml import YAML
    except ImportError as error:
        raise ProjectionError("ruamel.yaml is required to build the projection") from error
    loader = YAML(typ="safe")
    loader.allow_duplicate_keys = False
    value = loader.load(text)
    if type(value) is not dict:
        raise ProjectionError("ruamel.yaml projection root is not an exact object")
    return value


def _ordered_projection(value: object) -> object:
    if type(value) is dict:
        pairs: list[list[object]] = []
        for key, child in value.items():
            if type(key) is not str:
                raise ProjectionError("YAML mapping keys must be exact strings")
            pairs.append([key, _ordered_projection(child)])
        return {"ordered_pairs": pairs}
    if type(value) is list:
        return [_ordered_projection(child) for child in value]
    if value is None or type(value) in {bool, int, float, str}:
        return value
    raise ProjectionError(f"YAML projection contains forbidden type {type(value).__name__}")


def _agreed_projection(raw: bytes, *, name: str) -> object:
    text = raw.decode("utf-8", errors="strict")
    first = _ordered_projection(_pyyaml_projection(text))
    second = _ordered_projection(_ruamel_projection(text))
    if _canonical_json(first) != _canonical_json(second):
        raise ProjectionError(f"independent YAML projections differ for {name}")
    return first


def build_projection_bytes() -> bytes:
    demand_raw = _source_bytes(DEMAND_PATH)
    structural_raw = _source_bytes(STRUCTURAL_PATH)
    payload: dict[str, object] = {
        "demand_contract_artifact": {
            "byte_count": len(demand_raw),
            "sha256": _sha256(demand_raw),
        },
        "demand_contract_projection": _agreed_projection(
            demand_raw,
            name="demand contract",
        ),
        "projection_algorithm_id": ALGORITHM_ID,
        "schema_version": SCHEMA_VERSION,
        "structural_contract_artifact": {
            "byte_count": len(structural_raw),
            "sha256": _sha256(structural_raw),
        },
        "structural_contract_projection": _agreed_projection(
            structural_raw,
            name="structural contract",
        ),
    }
    payload["projection_payload_sha256"] = _sha256(_canonical_json(payload))
    return _canonical_json(payload)


def _write_atomic(path: Path, raw: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--check", action="store_true")
    action.add_argument("--write", action="store_true")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    expected = build_projection_bytes()
    if arguments.check:
        try:
            observed = OUTPUT_PATH.read_bytes()
        except OSError as error:
            raise ProjectionError("authority projection is absent") from error
        if observed != expected:
            raise ProjectionError("authority projection differs from dual-parser output")
    else:
        _write_atomic(OUTPUT_PATH, expected)
    print(
        json.dumps(
            {
                "byte_count": len(expected),
                "path": OUTPUT_PATH.relative_to(ROOT).as_posix(),
                "sha256": _sha256(expected),
                "status": "PASS",
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ProjectionError as error:
        raise SystemExit(f"authority projection failed: {error}") from error

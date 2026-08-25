from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scripts.remote import read_only_preflight as preflight


def test_canonical_hash_is_order_independent() -> None:
    assert preflight._canonical_hash({"a": 1, "b": 2}) == preflight._canonical_hash(
        {"b": 2, "a": 1}
    )


def test_build_report_is_fail_closed_for_dirty_or_wrong_commit(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        preflight,
        "_git_state",
        lambda repo: {
            "repository": True,
            "commit": "a" * 40,
            "clean": False,
            "status_probe_ok": True,
        },
    )
    monkeypatch.setattr(
        preflight,
        "_package_versions",
        lambda: {name: ("1.0" if name == "numpy" else None) for name in preflight.PACKAGE_NAMES},
    )
    monkeypatch.setattr(
        preflight,
        "_gpu_inventory",
        lambda repo: {"probe_ok": False, "count": 0, "devices": []},
    )
    monkeypatch.setattr(
        preflight,
        "_run",
        lambda command, cwd: {"available": False, "exit_code": None, "value": "missing"},
    )
    report = preflight.build_report(
        repo=tmp_path,
        host_alias="test_cpu",
        role="cpu",
        expected_commit="b" * 40,
        minimum_free_gib=0.0,
    )
    assert report["checks"]["git_clean"] is False
    assert report["checks"]["expected_commit_matches"] is False
    assert report["ready_for_exploratory_compute"] is False
    assert report["confirmatory_compute_authorized"] is False
    digest = report.pop("preflight_payload_sha256")
    assert digest == hashlib.sha256(
        json.dumps(report, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def test_gpu_role_requires_a_visible_gpu(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        preflight,
        "_git_state",
        lambda repo: {
            "repository": True,
            "commit": "a" * 40,
            "clean": True,
            "status_probe_ok": True,
        },
    )
    monkeypatch.setattr(
        preflight,
        "_package_versions",
        lambda: {name: ("1.0" if name == "numpy" else None) for name in preflight.PACKAGE_NAMES},
    )
    monkeypatch.setattr(
        preflight,
        "_gpu_inventory",
        lambda repo: {"probe_ok": False, "count": 0, "devices": []},
    )
    monkeypatch.setattr(
        preflight,
        "_run",
        lambda command, cwd: {"available": True, "exit_code": 0, "value": "ok"},
    )
    report = preflight.build_report(
        repo=tmp_path,
        host_alias="test_gpu",
        role="gpu",
        expected_commit="a" * 40,
        minimum_free_gib=0.0,
    )
    assert report["checks"]["gpu_available_for_gpu_role"] is False
    assert report["ready_for_exploratory_compute"] is False


@pytest.mark.parametrize("role", ["", "other"])
def test_invalid_role_rejected(role: str, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="role"):
        preflight.build_report(
            repo=tmp_path,
            host_alias="host",
            role=role,
            expected_commit=None,
            minimum_free_gib=0.0,
        )

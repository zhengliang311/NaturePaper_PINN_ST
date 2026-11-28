"""Exercise the bounded Songdo entry with fake HTTP responses and artificial ZIPs."""

from contextlib import nullcontext
import io
import json
from pathlib import Path
import platform
import sys
from types import SimpleNamespace
from urllib.error import HTTPError
from uuid import uuid4
import zipfile

import pytest

from scripts.remote import inspect_songdo_abe_members as reader
from scripts.remote import run_songdo_abe_pilot as pilot


ROOT = Path(__file__).resolve().parents[2]
SCOPE = json.loads((
    ROOT / "artifacts/local_metadata/songdo_abe_pilot_20261112/read_scope.json"
).read_text(encoding="utf-8"))
ARCHIVES = SCOPE["archives"]
NAMES = [item["name"] for item in ARCHIVES]
URLS = [item["url"] for item in ARCHIVES]
LIMITS = SCOPE["planned_first_read_limits"]


@pytest.fixture
def test_dir():
    # Ordinary workspace directory: pytest's Windows temp ACLs failed here before.
    path = ROOT / "artifacts/local_fixtures/songdo_abe_pilot_entry" / uuid4().hex
    path.mkdir(parents=True)
    return path


class Response(io.BytesIO):
    status = 200

    def __init__(self, body, *, length=None):
        super().__init__(body)
        self.headers = {} if length is None else {"Content-Length": str(length)}
        self.read_sizes = []

    def read(self, size=-1):
        self.read_sizes.append(size)
        return super().read(size)


def fake_opener(responses):
    calls = []

    def open_url(url, *, timeout):
        calls.append(url)
        assert 0 < timeout <= LIMITS["traffic_download_total_max_seconds"]
        return responses[url]

    return open_url, calls


def test_runner_matches_frozen_read_scope():
    assert list(pilot.DOWNLOADS.items()) == list(zip(NAMES, URLS))
    assert reader.EXPECTED_MEMBERS == {item["name"]: tuple(item["members"]) for item in ARCHIVES}
    assert len(ARCHIVES) == LIMITS["traffic_archives_max"] == 3
    assert sum(len(item["members"]) for item in ARCHIVES) == LIMITS["traffic_members_max"] == 6
    assert pilot.MAX_ARCHIVE_BYTES == LIMITS["traffic_download_total_max_bytes"]
    assert pilot.MAX_DOWNLOAD_SECONDS == LIMITS["traffic_download_total_max_seconds"]
    assert pilot.MAX_INSPECTION_SECONDS == LIMITS["member_inspection_total_max_seconds"]
    assert pilot.MAX_MEMORY_BYTES == LIMITS["memory_max_MiB"] * 1024 * 1024
    assert pilot.MAX_SUMMARY_BYTES == LIMITS["local_return_max_bytes"]
    assert LIMITS["threads"] == 1 and LIMITS["automatic_retries"] == 0


def test_downloads_exact_archives_once_and_preserves_bytes(test_dir):
    bodies = [b"artificial A", b"artificial B", b"artificial E"]
    open_url, calls = fake_opener({
        url: Response(body, length=len(body)) for url, body in zip(URLS, bodies)
    })
    assert pilot.download_archives(test_dir, open_url=open_url, max_bytes=sum(map(len, bodies))) == {
        name: len(body) for name, body in zip(NAMES, bodies)
    }
    assert calls == URLS
    assert {p.name: p.read_bytes() for p in test_dir.iterdir()} == dict(zip(NAMES, bodies))


def test_streamed_byte_ceiling_is_shared_across_archives(test_dir):
    # Each response fits separately, but without Content-Length the second
    # response must stop at the shared budget and E must never be requested.
    over_budget = Response(b"5678")
    open_url, calls = fake_opener({URLS[0]: Response(b"1234"), URLS[1]: over_budget})
    with pytest.raises((OSError, ValueError)):
        pilot.download_archives(test_dir, open_url=open_url, max_bytes=6)
    assert calls == URLS[:2]
    assert (test_dir / NAMES[0]).read_bytes() == b"1234"
    assert not (test_dir / NAMES[1]).exists()
    assert (test_dir / f"{NAMES[1]}.part").read_bytes() == b"56"
    assert all(size > 0 for size in over_budget.read_sizes)
    assert sum(over_budget.read_sizes) == 2


def test_short_response_is_not_promoted_and_stops_later_downloads(test_dir):
    open_url, calls = fake_opener({
        URLS[0]: Response(b"complete", length=8),
        URLS[1]: Response(b"short", length=6),
    })
    with pytest.raises((OSError, ValueError)):
        pilot.download_archives(test_dir, open_url=open_url)
    assert calls == URLS[:2]
    assert {p.name: p.read_bytes() for p in test_dir.iterdir()} == {
        NAMES[0]: b"complete", f"{NAMES[1]}.part": b"short",
    }


def artificial_archive(names):
    csv_text = (
        "Vehicle_ID,Local_Time,Drone_ID,Ortho_X,Ortho_Y,Local_X,Local_Y,Latitude,"
        "Longitude,Vehicle_Length,Vehicle_Width,Vehicle_Class,Vehicle_Speed,"
        "Vehicle_Acceleration,Road_Section,Lane_Number,Visibility\n"
        "7,08:00:00.123,1,100,200,10,20,37,126,4,2,0,0,0,1_1,1,1\n"
    )
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as zipped:
        for name in names:
            zipped.writestr(name, csv_text)
    return data.getvalue()


@pytest.fixture
def mock_runtime(monkeypatch):
    # Simulated admission: the six-member reader itself is not mocked.
    stage_budgets = []
    snapshot = {
        "cpu_affinity": [3], "threads": 1,
        "address_space_limit_soft_bytes": LIMITS["memory_max_MiB"] * 1024 * 1024,
        "address_space_limit_hard_bytes": LIMITS["memory_max_MiB"] * 1024 * 1024,
    }

    def stage_deadline(stage, seconds):
        stage_budgets.append((stage, seconds))
        return nullcontext()

    monkeypatch.setattr(pilot, "_admit_runtime", lambda: {"before": snapshot})
    monkeypatch.setattr(pilot, "_runtime_after", lambda _runtime: snapshot)
    monkeypatch.setattr(pilot, "_stage_deadline", stage_deadline)
    return stage_budgets


def test_entry_passes_only_six_slots_to_reader_and_leaves_science_unknown(test_dir, mock_runtime):
    open_url, calls = fake_opener({
        item["url"]: Response(artificial_archive(item["members"])) for item in ARCHIVES
    })
    run = test_dir / "one_attempt"
    assert pilot.run_pilot(run, open_url=open_url) == 0
    assert calls == URLS
    assert mock_runtime == [
        ("download", LIMITS["traffic_download_total_max_seconds"]),
        ("inspection", LIMITS["member_inspection_total_max_seconds"]),
    ]
    report_path = run / "songdo_abe_pilot.json"
    data = report_path.read_bytes()
    assert len(data) <= LIMITS["local_return_max_bytes"]
    report = json.loads(data)
    assert report["status"] == "STRUCTURE_READ_COMPLETE"
    inspection = report["inspection"]
    assert inspection["development_case_count"] == 1
    assert inspection["validated_effective_coverage"] is None
    assert inspection["spillback_endpoint"] is None
    assert inspection["scientific_assessment"] == "NOT_PERFORMED"
    assert [(item["archive"], item["member"], item["rows"]) for item in inspection["members"]] == [
        (archive["name"], name, 1) for archive in ARCHIVES for name in archive["members"]
    ]


def test_entry_records_download_failure_without_starting_inspection(test_dir, mock_runtime):
    open_url, calls = fake_opener({URLS[0]: Response(b"short", length=6)})
    run = test_dir / "partial_attempt"
    assert pilot.run_pilot(run, open_url=open_url) == 2
    assert calls == URLS[:1]
    assert mock_runtime == [("download", LIMITS["traffic_download_total_max_seconds"])]
    report = json.loads((run / "songdo_abe_pilot.json").read_bytes())
    assert report["status"] == "PARTIAL"
    assert report["stages"]["download"]["status"] == "PARTIAL"
    assert report["stages"]["inspection"]["status"] == "NOT_RUN"
    inspection = report["inspection"]
    assert inspection["validated_effective_coverage"] is None
    assert inspection["spillback_endpoint"] is None
    assert [(item["archive"], item["member"], item["status"], item["rows"])
            for item in inspection["members"]] == [
        (archive["name"], name, "NOT_RUN", None) for archive in ARCHIVES for name in archive["members"]
    ]


def test_redirect_ends_download_and_keeps_temporary_url_out_of_receipt(test_dir, mock_runtime):
    calls = []

    def redirected(url, *, timeout):
        calls.append(url)
        raise HTTPError(url, 302, "Found", {
            "Location": "https://example.invalid/archive?token=fixture-only-token",
        }, None)

    run = test_dir / "redirect"
    assert pilot.run_pilot(run, open_url=redirected) == 2
    assert calls == URLS[:1]
    content = (run / pilot.RUN_SUMMARY_NAME).read_text(encoding="utf-8")
    report = json.loads(content)
    assert report["stages"]["download"]["status"] == "PARTIAL"
    assert "302" in report["stages"]["download"]["error"]
    assert report["stages"]["inspection"]["status"] == "NOT_RUN"
    assert "fixture-only-token" not in content


def test_existing_attempt_is_not_reused(test_dir):
    existing = test_dir / "songdo_abe_pilot.json"
    existing.write_bytes(b"original attempt")
    open_url, calls = fake_opener({})
    with pytest.raises(FileExistsError):
        pilot.run_pilot(test_dir, open_url=open_url)
    assert calls == []
    assert {p.name: p.read_bytes() for p in test_dir.iterdir()} == {existing.name: b"original attempt"}


def test_unpinned_runtime_stops_before_downloading(test_dir, monkeypatch):
    monkeypatch.setattr(pilot.sys, "platform", "linux")
    monkeypatch.setitem(sys.modules, "resource", SimpleNamespace())
    monkeypatch.setattr(pilot.os, "sched_getaffinity", lambda _pid: {3, 4}, raising=False)
    monkeypatch.setattr(
        pilot.os, "sched_setaffinity", lambda *_: pytest.fail("runner chose a CPU"), raising=False,
    )
    open_url, calls = fake_opener({})
    run = test_dir / "unallocated_attempt"
    assert pilot.run_pilot(run, open_url=open_url) == 2
    assert calls == []
    report = json.loads((run / "songdo_abe_pilot.json").read_bytes())
    assert report["status"] == "PARTIAL"
    assert report["stages"]["runtime"]["status"] == "PARTIAL"
    assert report["stages"]["download"]["status"] == "NOT_RUN"
    assert report["stages"]["inspection"]["status"] == "NOT_RUN"


@pytest.mark.parametrize("inherited_limit", [-1, 512 * 1024 * 1024])
def test_linux_admission_applies_hard_memory_ceiling_without_raising_inherited_limit(
    monkeypatch, inherited_limit,
):
    address_space = 9
    limits = (inherited_limit, inherited_limit)

    def getrlimit(kind):
        assert kind == address_space
        return limits

    def setrlimit(kind, new):
        nonlocal limits
        assert kind == address_space
        limits = new

    resource = SimpleNamespace(
        RLIMIT_AS=address_space, RLIM_INFINITY=-1, getrlimit=getrlimit, setrlimit=setrlimit,
    )
    monkeypatch.setattr(pilot.sys, "platform", "linux")
    monkeypatch.setattr(platform, "release", lambda: "synthetic-kernel")
    monkeypatch.setitem(sys.modules, "resource", resource)
    monkeypatch.setattr(pilot.os, "sched_getaffinity", lambda _pid: {3}, raising=False)
    listdir = pilot.os.listdir
    monkeypatch.setattr(
        pilot.os, "listdir", lambda path: ["1"] if path == "/proc/self/task" else listdir(path),
    )

    runtime = pilot._admit_runtime()
    ceiling = LIMITS["memory_max_MiB"] * 1024 * 1024
    effective = ceiling if inherited_limit == -1 else inherited_limit
    assert limits == (effective, effective)
    assert runtime["before"]["address_space_limit_hard_bytes"] == effective
    assert runtime["before"]["threads"] == LIMITS["threads"]

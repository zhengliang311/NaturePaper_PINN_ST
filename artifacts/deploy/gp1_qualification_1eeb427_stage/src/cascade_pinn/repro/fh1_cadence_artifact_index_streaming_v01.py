"""Path-based streaming writer for the F-H1 cadence artifact index v0.1.

The bounded evaluation codec is the byte-level authority for index records.  This
module provides the production resource mode: evidence files are opened one at a
time, records are externally sorted under a fixed serialized-byte budget, and a
strictly replayed JSONL file is published with create-once semantics.

Only metadata correspondence is established.  In particular, this writer does not
receive raw-response or parser-input preimages and therefore does not establish
source authenticity, transformation correctness, schema truth, or prospective
timing.  Actual requested-window endpoint regressions are deliberately retained for
the later temporal-reconciliation artifact instead of being rejected here.

The external-sort budget bounds retained canonical index-record bytes only.  Exact
lower-layer segment validation currently requires one segment JSONL at a time as a
``bytes`` preimage for the frozen public segment codec; that single file is bounded
by its corpus-cut declaration and the segment protocol cap, but is outside the sort
budget and is not a platform-independent process-RSS guarantee.  No two segments or
collection of actual-window/transport-manifest preimages are retained together.

Directory and file identities are pinned and rechecked around every publication and
cleanup transition.  Portable Python cannot provide ``openat``/``unlinkat`` directory
handles on Windows, so namespace replacement by a simultaneously hostile local
process remains a cooperative-boundary condition: detected replacement fails closed
without deleting entries from the replacement namespace, but may leave writer-owned
files in the renamed original directory for operator recovery.
"""

from __future__ import annotations

import hashlib
import heapq
import json
import os
import secrets
import stat
from dataclasses import dataclass
from typing import Any, Final

from cascade_pinn.evaluation import fh1_cadence_artifact_index_v01 as index_v01
from cascade_pinn.evaluation import fh1_cadence_plan_v01 as cadence_plan
from cascade_pinn.evaluation import fh1_discovery_poll_corpus_cut_v01 as corpus_cut_v01
from cascade_pinn.evaluation import fh1_discovery_poll_receipt_v02 as receipt_v02
from cascade_pinn.evaluation import fh1_discovery_poll_segment_chain_v03 as segment_v03
from cascade_pinn.evaluation import fh1_transport_page_manifest as transport_v01

DEFAULT_SORT_MEMORY_BUDGET_BYTES: Final = 8 * 1024 * 1024
DEFAULT_MERGE_FAN_IN: Final = 16
DEFAULT_IO_CHUNK_BYTES: Final = 1024 * 1024
MAX_SORT_MEMORY_BUDGET_BYTES: Final = 256 * 1024 * 1024
MAX_MERGE_FAN_IN: Final = 128
MAX_IO_CHUNK_BYTES: Final = 4 * 1024 * 1024

_STABLE_STAT_FIELDS: Final = (
    "st_dev",
    "st_ino",
    "st_mode",
    "st_nlink",
    "st_size",
    "st_mtime_ns",
    "st_ctime_ns",
)
_PLAN_RECEIPT_IDENTITY_FIELDS: Final = (
    "ledger_id",
    "source_id",
    "city_id",
    "source_registration_sha256",
    "query_sha256",
    "poll_interval_sha256",
)
_CUT_SEGMENT_IDENTITY_FIELDS: Final = (
    "ledger_id",
    "source_id",
    "city_id",
    "source_registration_sha256",
    "query_sha256",
    "poll_interval_sha256",
)


class FH1CadenceArtifactIndexStreamingV01Error(ValueError):
    """Raised when path evidence or the mechanically generated index is invalid."""


class FH1CadenceArtifactIndexStreamingResourceError(RuntimeError):
    """Raised for retryable local I/O or explicitly bounded resource failures."""


class FH1CadenceArtifactIndexPublicationConflict(RuntimeError):
    """Raised when create-once publication encounters an existing target."""

    def __init__(self, *, existing_matches_expected: bool | None) -> None:
        self.existing_matches_expected = existing_matches_expected
        if existing_matches_expected is True:
            detail = "the existing target is the same complete artifact"
        elif existing_matches_expected is False:
            detail = "the existing target is different or structurally invalid"
        else:
            detail = "the existing target could not be safely classified"
        super().__init__(f"cadence artifact-index target already exists: {detail}")


@dataclass(frozen=True, slots=True)
class FH1CadenceArtifactIndexWriteSummaryV01:
    """Immutable content-only summary of one successfully published index."""

    record_count: int
    jsonl_byte_count: int
    jsonl_sha256: str

    def __post_init__(self) -> None:
        if type(self.record_count) is not int or not (
            1 <= self.record_count <= index_v01.MAX_CADENCE_ARTIFACT_INDEX_RECORDS
        ):
            raise FH1CadenceArtifactIndexStreamingV01Error(
                "summary record count is outside the artifact-index contract"
            )
        if type(self.jsonl_byte_count) is not int or not (
            1 <= self.jsonl_byte_count <= index_v01.MAX_CADENCE_ARTIFACT_INDEX_JSONL_BYTES
        ):
            raise FH1CadenceArtifactIndexStreamingV01Error(
                "summary JSONL byte count is outside the artifact-index contract"
            )
        try:
            index_v01._digest(self.jsonl_sha256, name="summary JSONL digest")
        except index_v01.FH1CadenceArtifactIndexV01Error as exc:
            raise FH1CadenceArtifactIndexStreamingV01Error(
                "summary JSONL digest is invalid"
            ) from exc


def _exact_bounded_int(value: object, *, name: str, minimum: int, maximum: int) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must have exact type int")
    if value < minimum or value > maximum:
        raise FH1CadenceArtifactIndexStreamingResourceError(
            f"{name} is outside its supported resource bounds"
        )
    return value


def _normalized_absolute_path(value: object, *, name: str) -> str:
    if not isinstance(value, (str, os.PathLike)):
        raise TypeError(f"{name} must be str or os.PathLike")
    raw = os.fspath(value)
    if type(raw) is not str:
        raise TypeError(f"{name} must resolve to a text path")
    if not raw or "\x00" in raw:
        raise FH1CadenceArtifactIndexStreamingV01Error(f"{name} is empty or invalid")
    return os.path.abspath(raw)


def _same_path(left: str, right: str) -> bool:
    return os.path.normcase(os.path.normpath(left)) == os.path.normcase(os.path.normpath(right))


def _physical_existing_directory(value: object, *, name: str) -> str:
    path = _normalized_absolute_path(value, name=name)
    try:
        observed = os.lstat(path)
    except FileNotFoundError as exc:
        raise FH1CadenceArtifactIndexStreamingV01Error(f"{name} does not exist") from exc
    except OSError as exc:
        raise FH1CadenceArtifactIndexStreamingResourceError(
            f"{name} could not be inspected"
        ) from exc
    if stat.S_ISLNK(observed.st_mode) or not stat.S_ISDIR(observed.st_mode):
        raise FH1CadenceArtifactIndexStreamingV01Error(f"{name} must be a physical directory")
    if not _same_path(os.path.realpath(path), path):
        raise FH1CadenceArtifactIndexStreamingV01Error(
            f"{name} traverses a symbolic-link path component"
        )
    if os.name != "nt":
        if int(observed.st_uid) != os.geteuid():
            raise FH1CadenceArtifactIndexStreamingV01Error(
                f"{name} owner differs from the current process"
            )
        if stat.S_IMODE(observed.st_mode) & 0o022:
            raise FH1CadenceArtifactIndexStreamingV01Error(f"{name} is group- or other-writable")
    return path


def _file_identity(state: os.stat_result) -> tuple[int, int]:
    return int(state.st_dev), int(state.st_ino)


def _assert_pinned_directory(path: str, *, expected_identity: tuple[int, int], name: str) -> None:
    """Fail closed if a previously checked directory namespace was replaced."""

    try:
        observed = os.lstat(path)
    except OSError as exc:
        raise FH1CadenceArtifactIndexStreamingResourceError(
            f"{name} namespace is unavailable or changed"
        ) from exc
    if (
        stat.S_ISLNK(observed.st_mode)
        or not stat.S_ISDIR(observed.st_mode)
        or not _same_path(os.path.realpath(path), path)
        or _file_identity(observed) != expected_identity
    ):
        raise FH1CadenceArtifactIndexStreamingResourceError(f"{name} namespace identity changed")


def _stable_state(before: os.stat_result, after: os.stat_result) -> bool:
    return all(
        getattr(before, field, None) == getattr(after, field, None) for field in _STABLE_STAT_FIELDS
    )


class _InputPathRegistry:
    """Reject hidden aliases while permitting exact-path artifact reuse."""

    def __init__(self) -> None:
        self._identity_to_path: dict[tuple[int, int], str] = {}
        self._path_to_identity: dict[str, tuple[int, int]] = {}

    @property
    def paths(self) -> tuple[str, ...]:
        return tuple(self._path_to_identity)

    def register(self, path: str, state: os.stat_result, *, name: str) -> None:
        normalized = os.path.normcase(os.path.normpath(path))
        identity = _file_identity(state)
        prior_identity = self._path_to_identity.get(normalized)
        if prior_identity is not None:
            if prior_identity != identity:
                raise FH1CadenceArtifactIndexStreamingResourceError(
                    f"{name} changed identity between reads"
                )
            return
        prior_path = self._identity_to_path.get(identity)
        if prior_path is not None and prior_path != normalized:
            raise FH1CadenceArtifactIndexStreamingV01Error(
                f"{name} is a path alias of another evidence file"
            )
        self._path_to_identity[normalized] = identity
        self._identity_to_path[identity] = normalized


def _open_bounded_regular(
    path: str,
    *,
    maximum_bytes: int,
    name: str,
    allowed_link_counts: frozenset[int],
    expected_identity: tuple[int, int] | None = None,
) -> tuple[int, os.stat_result]:
    if not _same_path(os.path.realpath(path), path):
        raise FH1CadenceArtifactIndexStreamingV01Error(
            f"{name} traverses a symbolic-link path component"
        )
    try:
        lexical = os.lstat(path)
    except FileNotFoundError as exc:
        raise FH1CadenceArtifactIndexStreamingV01Error(f"{name} is missing") from exc
    except OSError as exc:
        raise FH1CadenceArtifactIndexStreamingResourceError(
            f"{name} could not be inspected"
        ) from exc
    if stat.S_ISLNK(lexical.st_mode) or not stat.S_ISREG(lexical.st_mode):
        raise FH1CadenceArtifactIndexStreamingV01Error(f"{name} is not a regular non-symlink file")
    flags = os.O_RDONLY
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    if hasattr(os, "O_NONBLOCK"):
        flags |= os.O_NONBLOCK
    try:
        descriptor = os.open(path, flags)
    except FileNotFoundError as exc:
        raise FH1CadenceArtifactIndexStreamingV01Error(
            f"{name} disappeared before it was opened"
        ) from exc
    except OSError as exc:
        raise FH1CadenceArtifactIndexStreamingResourceError(f"{name} could not be opened") from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise FH1CadenceArtifactIndexStreamingV01Error(f"{name} is not a regular file")
        if int(before.st_nlink) not in allowed_link_counts:
            raise FH1CadenceArtifactIndexStreamingV01Error(
                f"{name} has a forbidden path-alias link count"
            )
        if int(before.st_size) > maximum_bytes:
            raise FH1CadenceArtifactIndexStreamingV01Error(f"{name} exceeds its fixed byte bound")
        if expected_identity is not None and _file_identity(before) != expected_identity:
            raise FH1CadenceArtifactIndexStreamingResourceError(
                f"{name} identity differs from the publication source"
            )
    except BaseException:
        os.close(descriptor)
        raise
    return descriptor, before


def _read_bounded_regular_file(
    path: str,
    *,
    maximum_bytes: int,
    chunk_bytes: int,
    name: str,
    registry: _InputPathRegistry,
) -> bytes:
    descriptor, before = _open_bounded_regular(
        path,
        maximum_bytes=maximum_bytes,
        name=name,
        allowed_link_counts=frozenset({1}),
    )
    chunks: list[bytes] = []
    observed_bytes = 0
    try:
        registry.register(path, before, name=name)
        while True:
            try:
                chunk = os.read(
                    descriptor,
                    min(chunk_bytes, maximum_bytes + 1 - observed_bytes),
                )
            except OSError as exc:
                raise FH1CadenceArtifactIndexStreamingResourceError(
                    f"{name} failed during bounded read"
                ) from exc
            if not chunk:
                break
            chunks.append(chunk)
            observed_bytes += len(chunk)
            if observed_bytes > maximum_bytes:
                raise FH1CadenceArtifactIndexStreamingV01Error(
                    f"{name} exceeds its fixed byte bound"
                )
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    if not _stable_state(before, after):
        raise FH1CadenceArtifactIndexStreamingResourceError(f"{name} changed during bounded read")
    if observed_bytes != int(before.st_size):
        raise FH1CadenceArtifactIndexStreamingResourceError(
            f"{name} byte extent changed during bounded read"
        )
    return b"".join(chunks)


def _write_all(descriptor: int, raw: bytes) -> None:
    view = memoryview(raw)
    while view:
        try:
            written = os.write(descriptor, view)
        except OSError as exc:
            raise FH1CadenceArtifactIndexStreamingResourceError(
                "artifact-index write failed"
            ) from exc
        if written <= 0:
            raise FH1CadenceArtifactIndexStreamingResourceError(
                "artifact-index write made no forward progress"
            )
        view = view[written:]


def _fsync_file(descriptor: int) -> None:
    try:
        os.fsync(descriptor)
    except OSError as exc:
        raise FH1CadenceArtifactIndexStreamingResourceError(
            "artifact-index file fsync failed"
        ) from exc


def _fsync_directory(path: str) -> bool:
    """Fsync one directory on POSIX; Windows has no portable directory fsync."""

    if os.name == "nt":
        return False
    flags = os.O_RDONLY
    if hasattr(os, "O_DIRECTORY"):
        flags |= os.O_DIRECTORY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(path, flags)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise FH1CadenceArtifactIndexStreamingResourceError(
            "artifact-index directory fsync failed"
        ) from exc
    return True


def _create_exclusive_file(path: str) -> int:
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        return os.open(path, flags, 0o600)
    except FileExistsError:
        raise
    except OSError as exc:
        raise FH1CadenceArtifactIndexStreamingResourceError(
            "exclusive artifact-index file creation failed"
        ) from exc


def _unique_exclusive_file(directory: str, *, suffix: str) -> tuple[str, int]:
    for _ in range(64):
        candidate = os.path.join(directory, f".fh1-cadence-index-{secrets.token_hex(16)}{suffix}")
        try:
            return candidate, _create_exclusive_file(candidate)
        except FileExistsError:
            continue
    raise FH1CadenceArtifactIndexStreamingResourceError(
        "could not allocate a unique artifact-index temporary file"
    )


class _ScratchTracker:
    """Pin one scratch namespace and remove only exact writer-created files.

    Path-component replacement cannot be made race-free with portable stdlib calls
    on Windows.  Every operation therefore rechecks the directory identity and each
    live file identity, and cleanup fails closed before deleting anything if the
    namespace or membership differs.  POSIX deployments should additionally keep
    the parent namespace cooperative for this local writer invocation.
    """

    def __init__(self, path: str, identity: tuple[int, int]) -> None:
        self.path = path
        self.identity = identity
        self.live_files: dict[str, tuple[int, int]] = {}

    def assert_namespace(self) -> None:
        _assert_pinned_directory(
            self.path,
            expected_identity=self.identity,
            name="artifact-index scratch directory",
        )

    def register_open_file(self, path: str, descriptor: int) -> None:
        self.assert_namespace()
        if not _same_path(os.path.dirname(path), self.path):
            raise FH1CadenceArtifactIndexStreamingResourceError(
                "scratch file escaped its pinned directory"
            )
        if path in self.live_files:
            raise FH1CadenceArtifactIndexStreamingResourceError(
                "scratch file path was registered twice"
            )
        descriptor_state = os.fstat(descriptor)
        lexical_state = os.lstat(path)
        identity = _file_identity(descriptor_state)
        if (
            not stat.S_ISREG(descriptor_state.st_mode)
            or int(descriptor_state.st_nlink) != 1
            or stat.S_ISLNK(lexical_state.st_mode)
            or not stat.S_ISREG(lexical_state.st_mode)
            or _file_identity(lexical_state) != identity
            or not _same_path(os.path.realpath(path), path)
        ):
            raise FH1CadenceArtifactIndexStreamingResourceError(
                "new scratch file identity is invalid"
            )
        self.live_files[path] = identity

    def _checked_live_states(self) -> dict[str, os.stat_result]:
        self.assert_namespace()
        try:
            observed_names = set(os.listdir(self.path))
        except OSError as exc:
            raise FH1CadenceArtifactIndexStreamingResourceError(
                "scratch directory membership could not be inspected"
            ) from exc
        expected_names = {os.path.basename(path) for path in self.live_files}
        if observed_names != expected_names:
            raise FH1CadenceArtifactIndexStreamingResourceError(
                "scratch directory membership differs from tracked writer files"
            )
        checked: dict[str, os.stat_result] = {}
        for path, identity in self.live_files.items():
            try:
                state = os.lstat(path)
            except OSError as exc:
                raise FH1CadenceArtifactIndexStreamingResourceError(
                    "tracked scratch file is unavailable"
                ) from exc
            if (
                stat.S_ISLNK(state.st_mode)
                or not stat.S_ISREG(state.st_mode)
                or int(state.st_nlink) != 1
                or _file_identity(state) != identity
                or not _same_path(os.path.realpath(path), path)
            ):
                raise FH1CadenceArtifactIndexStreamingResourceError(
                    "tracked scratch file identity changed"
                )
            checked[path] = state
        self.assert_namespace()
        return checked

    def unlink(self, path: str) -> None:
        if path not in self.live_files:
            raise FH1CadenceArtifactIndexStreamingResourceError(
                "refusing to unlink an untracked scratch path"
            )
        self._checked_live_states()
        try:
            os.unlink(path)
        except OSError as exc:
            raise FH1CadenceArtifactIndexStreamingResourceError(
                "tracked scratch file cleanup failed"
            ) from exc
        if os.path.lexists(path):
            raise FH1CadenceArtifactIndexStreamingResourceError(
                "tracked scratch file remained after unlink"
            )
        del self.live_files[path]

    def cleanup(self) -> None:
        self._checked_live_states()
        # All identities and membership are checked before the first deletion.
        for path in tuple(self.live_files):
            try:
                os.unlink(path)
            except OSError as exc:
                raise FH1CadenceArtifactIndexStreamingResourceError(
                    "tracked scratch file cleanup failed"
                ) from exc
            del self.live_files[path]
        self.assert_namespace()
        try:
            if os.listdir(self.path):
                raise FH1CadenceArtifactIndexStreamingResourceError(
                    "scratch directory gained untracked entries during cleanup"
                )
            os.rmdir(self.path)
        except FH1CadenceArtifactIndexStreamingResourceError:
            raise
        except OSError as exc:
            raise FH1CadenceArtifactIndexStreamingResourceError(
                "artifact-index scratch directory cleanup failed"
            ) from exc


def _create_owned_scratch_directory(
    parent: str, *, parent_identity: tuple[int, int]
) -> _ScratchTracker:
    for _ in range(64):
        _assert_pinned_directory(
            parent,
            expected_identity=parent_identity,
            name="artifact-index scratch parent",
        )
        candidate = os.path.join(parent, f".fh1-cadence-index-{secrets.token_hex(16)}.scratch")
        try:
            os.mkdir(candidate, 0o700)
        except FileExistsError:
            continue
        except OSError as exc:
            raise FH1CadenceArtifactIndexStreamingResourceError(
                "could not create the artifact-index scratch directory"
            ) from exc
        try:
            state = os.lstat(candidate)
        except OSError as exc:
            raise FH1CadenceArtifactIndexStreamingResourceError(
                "new scratch directory identity could not be captured"
            ) from exc
        _assert_pinned_directory(
            parent,
            expected_identity=parent_identity,
            name="artifact-index scratch parent",
        )
        if not stat.S_ISDIR(state.st_mode) or stat.S_ISLNK(state.st_mode):
            raise FH1CadenceArtifactIndexStreamingResourceError(
                "new artifact-index scratch path is not a physical directory"
            )
        return _ScratchTracker(candidate, _file_identity(state))
    raise FH1CadenceArtifactIndexStreamingResourceError(
        "could not allocate a unique artifact-index scratch directory"
    )


def _unlink_exact_regular(
    path: str,
    *,
    expected_identity: tuple[int, int],
    allowed_link_counts: frozenset[int],
    name: str,
) -> None:
    try:
        state = os.lstat(path)
    except OSError as exc:
        raise FH1CadenceArtifactIndexStreamingResourceError(
            f"{name} could not be inspected before cleanup"
        ) from exc
    if (
        stat.S_ISLNK(state.st_mode)
        or not stat.S_ISREG(state.st_mode)
        or _file_identity(state) != expected_identity
        or int(state.st_nlink) not in allowed_link_counts
    ):
        raise FH1CadenceArtifactIndexStreamingResourceError(
            f"{name} identity changed before cleanup"
        )
    try:
        os.unlink(path)
    except OSError as exc:
        raise FH1CadenceArtifactIndexStreamingResourceError(f"{name} cleanup failed") from exc
    if os.path.lexists(path):
        raise FH1CadenceArtifactIndexStreamingResourceError(f"{name} remained after cleanup")


def _decode_record_line(raw: bytes) -> tuple[dict[str, Any], tuple[int, int, int, str]]:
    if (
        not raw
        or not raw.endswith(b"\n")
        or len(raw) > index_v01.MAX_CADENCE_ARTIFACT_INDEX_RECORD_BYTES
    ):
        raise FH1CadenceArtifactIndexStreamingV01Error(
            "artifact-index stream has a blank, unterminated, or oversized record"
        )
    try:
        payload = json.loads(
            raw,
            object_pairs_hook=index_v01._unique_object,
            parse_constant=index_v01._reject_constant,
        )
        checked = index_v01._validated_record(payload)
        if index_v01._canonical_json_bytes(checked, name="artifact-index record") != raw:
            raise FH1CadenceArtifactIndexStreamingV01Error(
                "artifact-index stream record is not canonical JSON-plus-LF"
            )
    except (
        RecursionError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        index_v01.FH1CadenceArtifactIndexV01Error,
    ) as exc:
        raise FH1CadenceArtifactIndexStreamingV01Error(
            "artifact-index stream record is structurally invalid"
        ) from exc
    return checked, index_v01._record_sort_key(checked)


class _RunReader:
    def __init__(self, path: str, *, chunk_bytes: int) -> None:
        self.path = path
        self.chunk_bytes = chunk_bytes
        self.descriptor, self.before = _open_bounded_regular(
            path,
            maximum_bytes=index_v01.MAX_CADENCE_ARTIFACT_INDEX_JSONL_BYTES,
            name="artifact-index sorted run",
            allowed_link_counts=frozenset({1}),
        )
        self.buffer = bytearray()
        self.eof = False
        self.previous_key: tuple[int, int, int, str] | None = None
        self.closed = False

    def next(self) -> tuple[tuple[int, int, int, str], bytes] | None:
        while True:
            newline = self.buffer.find(b"\n")
            if newline >= 0:
                raw = bytes(self.buffer[: newline + 1])
                del self.buffer[: newline + 1]
                _record, key = _decode_record_line(raw)
                if self.previous_key is not None and key <= self.previous_key:
                    raise FH1CadenceArtifactIndexStreamingV01Error(
                        "artifact-index sorted run is duplicated or unordered"
                    )
                self.previous_key = key
                return key, raw
            if self.eof:
                if self.buffer:
                    raise FH1CadenceArtifactIndexStreamingV01Error(
                        "artifact-index sorted run lacks a terminal LF"
                    )
                return None
            if len(self.buffer) >= index_v01.MAX_CADENCE_ARTIFACT_INDEX_RECORD_BYTES:
                raise FH1CadenceArtifactIndexStreamingV01Error(
                    "artifact-index sorted run contains an oversized record"
                )
            try:
                chunk = os.read(self.descriptor, self.chunk_bytes)
            except OSError as exc:
                raise FH1CadenceArtifactIndexStreamingResourceError(
                    "artifact-index sorted-run read failed"
                ) from exc
            if chunk:
                self.buffer.extend(chunk)
            else:
                self.eof = True

    def close(self) -> None:
        if self.closed:
            return
        try:
            after = os.fstat(self.descriptor)
        finally:
            os.close(self.descriptor)
            self.closed = True
        if not _stable_state(self.before, after):
            raise FH1CadenceArtifactIndexStreamingResourceError(
                "artifact-index sorted run changed while it was read"
            )


def _write_sorted_run(
    path: str,
    records: list[tuple[tuple[int, int, int, str], bytes]],
    *,
    scratch: _ScratchTracker,
) -> None:
    records.sort(key=lambda item: item[0])
    descriptor = _create_exclusive_file(path)
    registered = False
    try:
        scratch.register_open_file(path, descriptor)
        registered = True
        previous: tuple[int, int, int, str] | None = None
        for key, raw in records:
            if previous is not None and key <= previous:
                raise FH1CadenceArtifactIndexStreamingV01Error(
                    "generated artifact-index records are duplicated"
                )
            _write_all(descriptor, raw)
            previous = key
        _fsync_file(descriptor)
    except BaseException as exc:
        os.close(descriptor)
        if registered:
            try:
                scratch.unlink(path)
            except FH1CadenceArtifactIndexStreamingResourceError as cleanup_exc:
                raise cleanup_exc from exc
        raise
    else:
        os.close(descriptor)


class _RunBuilder:
    def __init__(self, scratch: _ScratchTracker, *, budget_bytes: int) -> None:
        self.scratch = scratch
        self.budget_bytes = budget_bytes
        self.buffer: list[tuple[tuple[int, int, int, str], bytes]] = []
        self.buffer_bytes = 0
        self.paths: list[str] = []
        self.sequence = 0
        self.record_count = 0

    def add(self, record: dict[str, object]) -> None:
        try:
            raw = index_v01._canonical_json_bytes(record, name="artifact-index record")
            checked = index_v01._validated_record(record)
            key = index_v01._record_sort_key(checked)
        except index_v01.FH1CadenceArtifactIndexV01Error as exc:
            raise FH1CadenceArtifactIndexStreamingV01Error(
                "generated artifact-index record is invalid"
            ) from exc
        if len(raw) > self.budget_bytes:
            raise FH1CadenceArtifactIndexStreamingResourceError(
                "sort-memory budget cannot hold one canonical index record"
            )
        if self.buffer and self.buffer_bytes + len(raw) > self.budget_bytes:
            self.flush()
        self.buffer.append((key, raw))
        self.buffer_bytes += len(raw)
        self.record_count += 1
        if self.record_count > index_v01.MAX_CADENCE_ARTIFACT_INDEX_RECORDS:
            raise FH1CadenceArtifactIndexStreamingV01Error(
                "generated artifact-index record count exceeds its contract cap"
            )

    def flush(self) -> None:
        if not self.buffer:
            return
        path = os.path.join(self.scratch.path, f"run-{self.sequence:09d}.jsonl")
        self.sequence += 1
        _write_sorted_run(path, self.buffer, scratch=self.scratch)
        self.paths.append(path)
        self.buffer = []
        self.buffer_bytes = 0

    def finish(self) -> list[str]:
        self.flush()
        if not self.paths:
            raise FH1CadenceArtifactIndexStreamingV01Error(
                "artifact-index generation produced no records"
            )
        return list(self.paths)


def _merge_group(
    inputs: list[str],
    output: str,
    *,
    chunk_bytes: int,
    scratch: _ScratchTracker,
) -> None:
    readers: list[_RunReader] = []
    try:
        for path in inputs:
            readers.append(_RunReader(path, chunk_bytes=chunk_bytes))
    except BaseException:
        for reader in readers:
            try:
                reader.close()
            except BaseException:
                pass
        raise
    descriptor: int | None = None
    registered = False
    try:
        descriptor = _create_exclusive_file(output)
        scratch.register_open_file(output, descriptor)
        registered = True
        heap: list[tuple[tuple[int, int, int, str], int, bytes]] = []
        for ordinal, reader in enumerate(readers):
            item = reader.next()
            if item is not None:
                key, raw = item
                heapq.heappush(heap, (key, ordinal, raw))
        previous: tuple[int, int, int, str] | None = None
        while heap:
            key, ordinal, raw = heapq.heappop(heap)
            if previous is not None and key <= previous:
                raise FH1CadenceArtifactIndexStreamingV01Error(
                    "artifact-index merge encountered duplicate or unordered records"
                )
            _write_all(descriptor, raw)
            previous = key
            item = readers[ordinal].next()
            if item is not None:
                next_key, next_raw = item
                heapq.heappush(heap, (next_key, ordinal, next_raw))
        _fsync_file(descriptor)
    except BaseException as exc:
        if descriptor is not None:
            os.close(descriptor)
            descriptor = None
        if registered:
            try:
                scratch.unlink(output)
            except FH1CadenceArtifactIndexStreamingResourceError as cleanup_exc:
                raise cleanup_exc from exc
        raise
    finally:
        close_error: BaseException | None = None
        for reader in readers:
            try:
                reader.close()
            except BaseException as exc:  # preserve the first stable-read failure
                if close_error is None:
                    close_error = exc
        if descriptor is not None:
            os.close(descriptor)
        if close_error is not None:
            raise close_error


def _merge_all_runs(
    paths: list[str],
    *,
    scratch: _ScratchTracker,
    fan_in: int,
    chunk_bytes: int,
) -> str:
    generation = 0
    current = list(paths)
    while len(current) > 1:
        next_generation: list[str] = []
        for group_index, offset in enumerate(range(0, len(current), fan_in)):
            group = current[offset : offset + fan_in]
            output = os.path.join(
                scratch.path,
                f"merge-{generation:06d}-{group_index:09d}.jsonl",
            )
            _merge_group(group, output, chunk_bytes=chunk_bytes, scratch=scratch)
            next_generation.append(output)
            for path in group:
                scratch.unlink(path)
        current = next_generation
        generation += 1
    return current[0]


class _StreamingIndexAggregate:
    """Exact aggregate validator using only one slot's receipt pairs at a time."""

    def __init__(self) -> None:
        self.plan_id: str | None = None
        self.current_slot = -1
        self.current_slot_id: str | None = None
        self.slot_ids: dict[str, int] = {}
        self.actual_pairs: list[tuple[int, str]] = []
        self.transport_count = 0
        self.receipt_digests: set[str] = set()
        self.record_count = 0
        self.receipt_count = 0

    def _finish_slot(self) -> None:
        if self.current_slot < 0:
            return
        if self.transport_count != len(self.actual_pairs):
            raise FH1CadenceArtifactIndexStreamingV01Error(
                "artifact-index receipt mapping lacks an exact transport pair"
            )
        self.receipt_count += len(self.actual_pairs)

    def add(self, record: dict[str, Any]) -> None:
        self.record_count += 1
        plan_id = str(record["plan_id"])
        if self.plan_id is None:
            self.plan_id = plan_id
        elif plan_id != self.plan_id:
            raise FH1CadenceArtifactIndexStreamingV01Error(
                "artifact-index records do not belong to one plan"
            )
        slot_index = int(record["slot_index"])
        slot_id = str(record["slot_id"])
        role = str(record["artifact_role"])
        if slot_index != self.current_slot:
            self._finish_slot()
            if slot_index != self.current_slot + 1:
                raise FH1CadenceArtifactIndexStreamingV01Error(
                    "artifact-index slot indexes are not contiguous from zero"
                )
            if role != index_v01.EXPECTED_REQUESTED_WINDOW:
                raise FH1CadenceArtifactIndexStreamingV01Error(
                    "artifact-index slot lacks its expected-window record"
                )
            prior = self.slot_ids.setdefault(slot_id, slot_index)
            if prior != slot_index:
                raise FH1CadenceArtifactIndexStreamingV01Error(
                    "one artifact-index slot ID maps to multiple indexes"
                )
            self.current_slot = slot_index
            self.current_slot_id = slot_id
            self.actual_pairs = []
            self.transport_count = 0
            return
        if slot_id != self.current_slot_id:
            raise FH1CadenceArtifactIndexStreamingV01Error(
                "one artifact-index slot index carries multiple slot IDs"
            )
        if role == index_v01.EXPECTED_REQUESTED_WINDOW:
            raise FH1CadenceArtifactIndexStreamingV01Error(
                "artifact-index slot has multiple expected-window records"
            )
        attempt = int(record["attempt_sequence_within_slot"])
        receipt_digest = str(record["receipt_body_sha256"])
        if role == index_v01.ACTUAL_REQUESTED_WINDOW:
            if self.transport_count:
                raise FH1CadenceArtifactIndexStreamingV01Error(
                    "actual-window record follows a transport record"
                )
            if attempt != len(self.actual_pairs):
                raise FH1CadenceArtifactIndexStreamingV01Error(
                    "within-slot actual-window attempt ranks are not contiguous"
                )
            if receipt_digest in self.receipt_digests:
                raise FH1CadenceArtifactIndexStreamingV01Error(
                    "receipt body digest maps to multiple index locations"
                )
            self.receipt_digests.add(receipt_digest)
            self.actual_pairs.append((attempt, receipt_digest))
            return
        if role != index_v01.TRANSPORT_MANIFEST:
            raise FH1CadenceArtifactIndexStreamingV01Error(
                "artifact-index record role is unsupported"
            )
        if self.transport_count >= len(self.actual_pairs):
            raise FH1CadenceArtifactIndexStreamingV01Error(
                "transport record lacks its actual-window pair"
            )
        if self.actual_pairs[self.transport_count] != (attempt, receipt_digest):
            raise FH1CadenceArtifactIndexStreamingV01Error(
                "transport record differs from its actual-window pair"
            )
        self.transport_count += 1

    def finish(self) -> tuple[int, int]:
        if self.record_count == 0:
            raise FH1CadenceArtifactIndexStreamingV01Error("artifact-index JSONL is empty")
        self._finish_slot()
        slot_count = self.current_slot + 1
        if self.record_count != slot_count + 2 * self.receipt_count:
            raise FH1CadenceArtifactIndexStreamingV01Error(
                "artifact-index aggregate record count is incoherent"
            )
        return slot_count, self.receipt_count


def _strict_readback_index(
    path: str,
    *,
    chunk_bytes: int,
    allowed_link_counts: frozenset[int] = frozenset({1}),
    expected_identity: tuple[int, int] | None = None,
) -> FH1CadenceArtifactIndexWriteSummaryV01:
    descriptor, before = _open_bounded_regular(
        path,
        maximum_bytes=index_v01.MAX_CADENCE_ARTIFACT_INDEX_JSONL_BYTES,
        name="published artifact-index JSONL",
        allowed_link_counts=allowed_link_counts,
        expected_identity=expected_identity,
    )
    buffer = bytearray()
    digest = hashlib.sha256()
    byte_count = 0
    record_count = 0
    previous_key: tuple[int, int, int, str] | None = None
    aggregate = _StreamingIndexAggregate()
    try:
        eof = False
        while not eof:
            try:
                chunk = os.read(descriptor, chunk_bytes)
            except OSError as exc:
                raise FH1CadenceArtifactIndexStreamingResourceError(
                    "artifact-index strict readback failed"
                ) from exc
            if chunk:
                byte_count += len(chunk)
                if byte_count > index_v01.MAX_CADENCE_ARTIFACT_INDEX_JSONL_BYTES:
                    raise FH1CadenceArtifactIndexStreamingV01Error(
                        "artifact-index JSONL exceeds its contract byte cap"
                    )
                digest.update(chunk)
                buffer.extend(chunk)
            else:
                eof = True
            while True:
                newline = buffer.find(b"\n")
                if newline < 0:
                    break
                raw = bytes(buffer[: newline + 1])
                del buffer[: newline + 1]
                record, key = _decode_record_line(raw)
                if previous_key is not None and key <= previous_key:
                    raise FH1CadenceArtifactIndexStreamingV01Error(
                        "artifact-index records are duplicated or unordered"
                    )
                previous_key = key
                aggregate.add(record)
                record_count += 1
                if record_count > index_v01.MAX_CADENCE_ARTIFACT_INDEX_RECORDS:
                    raise FH1CadenceArtifactIndexStreamingV01Error(
                        "artifact-index JSONL exceeds its contract record cap"
                    )
            if len(buffer) >= index_v01.MAX_CADENCE_ARTIFACT_INDEX_RECORD_BYTES:
                raise FH1CadenceArtifactIndexStreamingV01Error(
                    "artifact-index JSONL contains an oversized record"
                )
        if buffer:
            raise FH1CadenceArtifactIndexStreamingV01Error(
                "artifact-index JSONL lacks a terminal LF"
            )
        aggregate.finish()
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    if not _stable_state(before, after):
        raise FH1CadenceArtifactIndexStreamingResourceError(
            "artifact-index JSONL changed during strict readback"
        )
    if byte_count != int(before.st_size):
        raise FH1CadenceArtifactIndexStreamingResourceError(
            "artifact-index JSONL extent changed during strict readback"
        )
    return FH1CadenceArtifactIndexWriteSummaryV01(
        record_count=record_count,
        jsonl_byte_count=byte_count,
        jsonl_sha256=digest.hexdigest(),
    )


def _snapshot_path_evidence(
    value: object,
    *,
    name: str,
) -> dict[str, tuple[str, str]]:
    if type(value) is not tuple:
        raise TypeError(f"{name} must be an exact tuple of exact triples")
    result: dict[str, tuple[str, str]] = {}
    for item in value:
        if type(item) is not tuple or len(item) != 3:
            raise TypeError(f"each {name} entry must be an exact (digest, path, path) triple")
        digest, first_path, second_path = item
        try:
            checked_digest = index_v01._digest(digest, name=f"{name} key")
        except index_v01.FH1CadenceArtifactIndexV01Error as exc:
            raise FH1CadenceArtifactIndexStreamingV01Error(
                f"{name} carries an invalid digest key"
            ) from exc
        if checked_digest in result:
            raise FH1CadenceArtifactIndexStreamingV01Error(f"{name} carries a duplicate digest key")
        result[checked_digest] = (
            _normalized_absolute_path(first_path, name=f"{name} first path"),
            _normalized_absolute_path(second_path, name=f"{name} second path"),
        )
    return result


def _expected_window_record(
    *,
    plan_payload: dict[str, Any],
    slot: dict[str, object],
    raw: bytes,
) -> dict[str, object]:
    try:
        window = cadence_plan.load_fh1_requested_window_v01(raw)
    except cadence_plan.FH1CadencePlanV01Error as exc:
        raise FH1CadenceArtifactIndexStreamingV01Error(
            "expected requested-window file is not intact"
        ) from exc
    payload = json.loads(window.canonical_json_bytes())
    expected = {
        "schema_version": plan_payload["requested_window_artifact_schema_version"],
        "plan_id": plan_payload["plan_id"],
        "slot_id": slot["slot_id"],
        "slot_index": slot["slot_index"],
        "source_id": plan_payload["source_id"],
        "city_id": plan_payload["city_id"],
        "query_sha256": plan_payload["query_sha256"],
        "interval_start_at": slot["expected_window_start_at"],
        "interval_end_at": slot["expected_window_end_at"],
        "boundary_semantics": "HALF_OPEN",
    }
    if payload != expected:
        raise FH1CadenceArtifactIndexStreamingV01Error(
            "expected requested window differs from its plan slot"
        )
    if hashlib.sha256(raw).hexdigest() != slot["expected_requested_window_file_sha256"]:
        raise FH1CadenceArtifactIndexStreamingV01Error(
            "expected requested-window file digest differs from its plan slot"
        )
    return index_v01._record(
        role=index_v01.EXPECTED_REQUESTED_WINDOW,
        plan_id=str(plan_payload["plan_id"]),
        slot_id=str(slot["slot_id"]),
        slot_index=int(slot["slot_index"]),
        attempt_sequence=None,
        receipt_digest=None,
        artifact_bytes=raw,
    )


def _validate_segment_against_cut_record(
    *,
    position: int,
    index_record: dict[str, object],
    segment_raw: bytes,
    manifest: segment_v03.DiscoveryPollSegmentManifestV03,
    manifest_raw: bytes,
    cut_payload: dict[str, Any],
    previous_payload: dict[str, Any] | None,
    previous_manifest_raw: bytes | None,
) -> tuple[tuple[receipt_v02.DiscoveryPollReceiptV02, ...], dict[str, Any]]:
    try:
        payload = json.loads(manifest.canonical_json_bytes())
        receipts = segment_v03.validate_discovery_poll_segment_v03_jsonl(
            segment_raw, expected_manifest=manifest
        )
        if previous_payload is not None:
            assert previous_manifest_raw is not None
            segment_v03._validate_predecessor_anchor(
                payload, previous_payload, previous_manifest_raw
            )
    except (
        segment_v03.DiscoveryPollSegmentChainV03Error,
        TypeError,
    ) as exc:
        raise FH1CadenceArtifactIndexStreamingV01Error(
            "segment evidence does not replay as an exact v0.3 chain member"
        ) from exc
    observed_identity = tuple(str(payload[field]) for field in _CUT_SEGMENT_IDENTITY_FIELDS)
    expected_identity = tuple(str(cut_payload[field]) for field in _CUT_SEGMENT_IDENTITY_FIELDS)
    expected_record = {
        "segment_index": position,
        "segment_manifest_file_sha256": hashlib.sha256(manifest_raw).hexdigest(),
        "segment_jsonl_byte_count": len(segment_raw),
        "segment_jsonl_sha256": hashlib.sha256(segment_raw).hexdigest(),
        "first_global_receipt_position": payload["first_global_position"],
        "last_global_receipt_position": payload["last_global_position"],
        "receipt_count": len(receipts),
    }
    if int(payload["segment_index"]) != position:
        raise FH1CadenceArtifactIndexStreamingV01Error(
            "segment evidence has an index gap or reorder"
        )
    if observed_identity != expected_identity:
        raise FH1CadenceArtifactIndexStreamingV01Error(
            "segment identity differs from the corpus cut"
        )
    if payload["schema_version"] != cut_payload["segment_manifest_schema_version"]:
        raise FH1CadenceArtifactIndexStreamingV01Error(
            "segment schema version differs from the corpus cut"
        )
    if payload["receipt_schema_version"] != cut_payload["receipt_schema_version"]:
        raise FH1CadenceArtifactIndexStreamingV01Error(
            "receipt schema version differs from the corpus cut"
        )
    if any(index_record[field] != value for field, value in expected_record.items()):
        raise FH1CadenceArtifactIndexStreamingV01Error(
            "segment evidence differs from its exact corpus-cut index record"
        )
    return receipts, payload


def _add_receipt_records(
    *,
    receipt: receipt_v02.DiscoveryPollReceiptV02,
    global_position: int,
    plan_payload: dict[str, Any],
    slot_by_index: dict[int, dict[str, object]],
    receipt_paths: dict[str, tuple[str, str]],
    attempts_by_slot: dict[int, int],
    input_registry: _InputPathRegistry,
    chunk_bytes: int,
    run_builder: _RunBuilder,
) -> str:
    receipt_digest = receipt.receipt_sha256
    receipt_payload = json.loads(receipt.canonical_json_bytes())
    if receipt_payload["schema_version"] != plan_payload["receipt_schema_version"]:
        raise FH1CadenceArtifactIndexStreamingV01Error(
            "receipt schema version differs from the cadence plan"
        )
    for field in _PLAN_RECEIPT_IDENTITY_FIELDS:
        if receipt_payload[field] != plan_payload[field]:
            raise FH1CadenceArtifactIndexStreamingV01Error(
                f"receipt field {field!r} differs from the cadence plan"
            )
    try:
        actual_path, transport_path = receipt_paths[receipt_digest]
    except KeyError as exc:
        raise FH1CadenceArtifactIndexStreamingV01Error(
            "receipt artifact path mapping is missing a corpus receipt"
        ) from exc
    actual_bytes = _read_bounded_regular_file(
        actual_path,
        maximum_bytes=cadence_plan.MAX_REQUESTED_WINDOW_BYTES,
        chunk_bytes=chunk_bytes,
        name="actual requested-window evidence",
        registry=input_registry,
    )
    transport_bytes = _read_bounded_regular_file(
        transport_path,
        maximum_bytes=transport_v01.MAX_TRANSPORT_MANIFEST_CANONICAL_BYTES,
        chunk_bytes=chunk_bytes,
        name="transport-manifest evidence",
        registry=input_registry,
    )
    try:
        actual_window = cadence_plan.load_fh1_requested_window_v01(actual_bytes)
        transport_manifest = transport_v01.load_discovery_poll_transport_manifest(transport_bytes)
        receipt_v02.validate_discovery_poll_receipt_v02_metadata_against_transport_manifest(
            receipt, transport_manifest=transport_manifest
        )
    except (
        cadence_plan.FH1CadencePlanV01Error,
        receipt_v02.DiscoveryPollReceiptV02Error,
        transport_v01.TransportPageManifestError,
        TypeError,
    ) as exc:
        raise FH1CadenceArtifactIndexStreamingV01Error(
            "receipt actual-window/transport metadata bridge is invalid"
        ) from exc
    transport_payload = json.loads(transport_manifest.canonical_json_bytes())
    if transport_payload["schema_version"] != plan_payload["transport_manifest_schema_version"]:
        raise FH1CadenceArtifactIndexStreamingV01Error(
            "transport schema version differs from the cadence plan"
        )
    if transport_payload["retry_policy_sha256"] != plan_payload["retry_policy_sha256"]:
        raise FH1CadenceArtifactIndexStreamingV01Error(
            "transport retry policy differs from the cadence plan"
        )
    actual_payload = json.loads(actual_window.canonical_json_bytes())
    slot_index = int(actual_payload["slot_index"])
    if slot_index not in slot_by_index:
        raise FH1CadenceArtifactIndexStreamingV01Error(
            "actual requested window maps outside the cadence plan"
        )
    slot = slot_by_index[slot_index]
    expected_identity = {
        "schema_version": plan_payload["requested_window_artifact_schema_version"],
        "plan_id": plan_payload["plan_id"],
        "slot_id": slot["slot_id"],
        "slot_index": slot_index,
        "source_id": plan_payload["source_id"],
        "city_id": plan_payload["city_id"],
        "query_sha256": plan_payload["query_sha256"],
        "boundary_semantics": "HALF_OPEN",
    }
    if any(actual_payload[field] != value for field, value in expected_identity.items()):
        raise FH1CadenceArtifactIndexStreamingV01Error(
            "actual requested window belongs to another plan or slot"
        )
    if receipt_payload["requested_window_sha256"] != hashlib.sha256(actual_bytes).hexdigest():
        raise FH1CadenceArtifactIndexStreamingV01Error(
            "actual requested-window full-file digest differs from the receipt"
        )
    attempt_sequence = attempts_by_slot[slot_index]
    if attempt_sequence >= index_v01.MAX_RETAINED_RECEIPTS_PER_SLOT:
        raise FH1CadenceArtifactIndexStreamingV01Error(
            f"slot {slot_index} exceeds its retained-receipt cap"
        )
    attempts_by_slot[slot_index] = attempt_sequence + 1
    run_builder.add(
        index_v01._record(
            role=index_v01.ACTUAL_REQUESTED_WINDOW,
            plan_id=str(plan_payload["plan_id"]),
            slot_id=str(slot["slot_id"]),
            slot_index=slot_index,
            attempt_sequence=attempt_sequence,
            receipt_digest=receipt_digest,
            artifact_bytes=actual_bytes,
        )
    )
    run_builder.add(
        index_v01._record(
            role=index_v01.TRANSPORT_MANIFEST,
            plan_id=str(plan_payload["plan_id"]),
            slot_id=str(slot["slot_id"]),
            slot_index=slot_index,
            attempt_sequence=attempt_sequence,
            receipt_digest=receipt_digest,
            artifact_bytes=transport_bytes,
        )
    )
    # The position is consumed here to make the rank provenance explicit.  Attempt
    # ranks above are assigned only in this validated global traversal order.
    if global_position < 0:
        raise AssertionError("global receipt position must be nonnegative")
    return receipt_digest


def _copy_run_to_temporary(
    run_path: str,
    temporary_path: str,
    temporary_descriptor: int,
    *,
    chunk_bytes: int,
) -> FH1CadenceArtifactIndexWriteSummaryV01:
    reader = _RunReader(run_path, chunk_bytes=chunk_bytes)
    digest = hashlib.sha256()
    byte_count = 0
    record_count = 0
    try:
        while True:
            item = reader.next()
            if item is None:
                break
            _key, raw = item
            byte_count += len(raw)
            record_count += 1
            if byte_count > index_v01.MAX_CADENCE_ARTIFACT_INDEX_JSONL_BYTES:
                raise FH1CadenceArtifactIndexStreamingV01Error(
                    "generated artifact-index JSONL exceeds its contract byte cap"
                )
            if record_count > index_v01.MAX_CADENCE_ARTIFACT_INDEX_RECORDS:
                raise FH1CadenceArtifactIndexStreamingV01Error(
                    "generated artifact-index JSONL exceeds its contract record cap"
                )
            _write_all(temporary_descriptor, raw)
            digest.update(raw)
        _fsync_file(temporary_descriptor)
    finally:
        reader.close()
    return FH1CadenceArtifactIndexWriteSummaryV01(
        record_count=record_count,
        jsonl_byte_count=byte_count,
        jsonl_sha256=digest.hexdigest(),
    )


def _existing_target_matches(
    path: str,
    *,
    expected: FH1CadenceArtifactIndexWriteSummaryV01,
    chunk_bytes: int,
) -> bool | None:
    try:
        state = os.lstat(path)
    except FileNotFoundError:
        return None
    except OSError:
        return None
    if stat.S_ISLNK(state.st_mode) or not stat.S_ISREG(state.st_mode):
        return False
    try:
        observed = _strict_readback_index(path, chunk_bytes=chunk_bytes)
    except FH1CadenceArtifactIndexStreamingV01Error:
        return False
    except FH1CadenceArtifactIndexStreamingResourceError:
        return None
    return observed == expected


def _link_no_replace(source: str, target: str) -> None:
    try:
        os.link(source, target)
    except FileExistsError:
        raise
    except OSError as exc:
        raise FH1CadenceArtifactIndexStreamingResourceError(
            "atomic non-overwriting artifact-index link failed"
        ) from exc


def _rollback_target_if_owned(
    target: str,
    *,
    expected_identity: tuple[int, int],
    output_parent: str,
    output_parent_identity: tuple[int, int],
) -> None:
    _assert_pinned_directory(
        output_parent,
        expected_identity=output_parent_identity,
        name="artifact-index output parent",
    )
    try:
        state = os.lstat(target)
    except FileNotFoundError:
        return
    except OSError as exc:
        raise FH1CadenceArtifactIndexStreamingResourceError(
            "publication state is ambiguous because rollback inspection failed"
        ) from exc
    if not stat.S_ISREG(state.st_mode) or _file_identity(state) != expected_identity:
        raise FH1CadenceArtifactIndexStreamingResourceError(
            "publication state is ambiguous because target ownership changed"
        )
    try:
        os.unlink(target)
    except OSError as exc:
        raise FH1CadenceArtifactIndexStreamingResourceError(
            "publication state is ambiguous because target rollback failed"
        ) from exc
    if os.path.lexists(target):
        raise FH1CadenceArtifactIndexStreamingResourceError(
            "publication state is ambiguous after target rollback"
        )
    try:
        _assert_pinned_directory(
            output_parent,
            expected_identity=output_parent_identity,
            name="artifact-index output parent",
        )
        _fsync_directory(output_parent)
    except FH1CadenceArtifactIndexStreamingResourceError as exc:
        raise FH1CadenceArtifactIndexStreamingResourceError(
            "publication state is ambiguous because rollback directory fsync failed"
        ) from exc


def write_fh1_cadence_artifact_index_v01_atomic(
    plan: cadence_plan.FH1CadencePlanBundleV01,
    corpus_cut: corpus_cut_v01.DiscoveryPollCorpusCutBundleV01,
    segment_evidence_paths: object,
    receipt_artifact_paths: object,
    *,
    output_path: object,
    scratch_directory: object,
    sort_memory_budget_bytes: int = DEFAULT_SORT_MEMORY_BUDGET_BYTES,
    merge_fan_in: int = DEFAULT_MERGE_FAN_IN,
    io_chunk_bytes: int = DEFAULT_IO_CHUNK_BYTES,
) -> FH1CadenceArtifactIndexWriteSummaryV01:
    """Replay path evidence, externally sort records, and publish exact JSONL once.

    ``segment_evidence_paths`` is an exact tuple of
    ``(segment_manifest_file_sha256, segment_jsonl_path, manifest_path)`` triples.
    ``receipt_artifact_paths`` is an exact tuple of
    ``(receipt_body_sha256, actual_window_path, transport_manifest_path)`` triples.
    Enumeration order has no effect on the normative output bytes.

    The output parent and scratch directory must be distinct existing physical
    directories.  The final temporary file is always created in the output parent,
    so ``os.link`` performs an atomic non-overwriting same-filesystem publication.
    """

    if type(plan) is not cadence_plan.FH1CadencePlanBundleV01:
        raise TypeError("plan must have exact type FH1CadencePlanBundleV01")
    if type(corpus_cut) is not corpus_cut_v01.DiscoveryPollCorpusCutBundleV01:
        raise TypeError("corpus_cut must have exact type DiscoveryPollCorpusCutBundleV01")
    sort_budget = _exact_bounded_int(
        sort_memory_budget_bytes,
        name="sort_memory_budget_bytes",
        minimum=1,
        maximum=MAX_SORT_MEMORY_BUDGET_BYTES,
    )
    fan_in = _exact_bounded_int(
        merge_fan_in,
        name="merge_fan_in",
        minimum=2,
        maximum=MAX_MERGE_FAN_IN,
    )
    chunk_bytes = _exact_bounded_int(
        io_chunk_bytes,
        name="io_chunk_bytes",
        minimum=1,
        maximum=MAX_IO_CHUNK_BYTES,
    )
    target = _normalized_absolute_path(output_path, name="output path")
    output_parent = _physical_existing_directory(os.path.dirname(target), name="output parent")
    if not os.path.basename(target):
        raise FH1CadenceArtifactIndexStreamingV01Error("output path must name one file")
    scratch_parent = _physical_existing_directory(scratch_directory, name="scratch directory")
    try:
        output_parent_identity = _file_identity(os.lstat(output_parent))
        scratch_parent_identity = _file_identity(os.lstat(scratch_parent))
    except OSError as exc:
        raise FH1CadenceArtifactIndexStreamingResourceError(
            "output or scratch directory changed during identity capture"
        ) from exc
    try:
        if os.path.samefile(output_parent, scratch_parent):
            raise FH1CadenceArtifactIndexStreamingV01Error(
                "output parent and scratch directory must not alias"
            )
    except OSError as exc:
        raise FH1CadenceArtifactIndexStreamingResourceError(
            "output or scratch directory disappeared"
        ) from exc

    segment_paths = _snapshot_path_evidence(segment_evidence_paths, name="segment evidence mapping")
    receipt_paths = _snapshot_path_evidence(receipt_artifact_paths, name="receipt artifact mapping")
    for first, second in (*segment_paths.values(), *receipt_paths.values()):
        if _same_path(target, first) or _same_path(target, second):
            raise FH1CadenceArtifactIndexStreamingV01Error(
                "output path aliases an input evidence path"
            )

    input_registry = _InputPathRegistry()
    _assert_pinned_directory(
        scratch_parent,
        expected_identity=scratch_parent_identity,
        name="artifact-index scratch parent",
    )
    owned_scratch = _create_owned_scratch_directory(
        scratch_parent, parent_identity=scratch_parent_identity
    )
    temporary_path: str | None = None
    temporary_descriptor: int | None = None
    target_linked = False
    publication_identity: tuple[int, int] | None = None
    try:
        try:
            cadence_plan.validate_fh1_cadence_plan_corpus_cut_bridge_v01(plan, corpus_cut)
            plan_payload = json.loads(plan.manifest.canonical_json_bytes())
            cut_payload = json.loads(corpus_cut.manifest.canonical_json_bytes())
            slots = tuple(dict(slot) for slot in plan.planned_slots)
            expected_windows = plan.expected_requested_window_file_bytes
            cut_index_records = tuple(
                dict(record)
                for record in corpus_cut_v01.load_discovery_poll_corpus_cut_segment_index_v01(
                    corpus_cut.segment_manifest_index_jsonl_bytes
                )
            )
        except (
            cadence_plan.FH1CadencePlanV01Error,
            corpus_cut_v01.DiscoveryPollCorpusCutV01Error,
        ) as exc:
            raise FH1CadenceArtifactIndexStreamingV01Error(
                "plan-to-corpus-cut bridge is not intact"
            ) from exc
        if (
            plan_payload["artifact_index_schema_version"]
            != index_v01.CADENCE_ARTIFACT_INDEX_V01_SCHEMA_VERSION
        ):
            raise FH1CadenceArtifactIndexStreamingV01Error(
                "cadence plan freezes another artifact-index schema version"
            )
        slot_count = int(plan_payload["slot_count"])
        receipt_count = int(cut_payload["receipt_count"])
        expected_record_count = slot_count + 2 * receipt_count
        if expected_record_count > index_v01.MAX_CADENCE_ARTIFACT_INDEX_RECORDS:
            raise FH1CadenceArtifactIndexStreamingV01Error(
                "artifact-index record count exceeds its contract cap"
            )
        if len(slots) != slot_count or len(expected_windows) != slot_count:
            raise FH1CadenceArtifactIndexStreamingV01Error(
                "plan slot/window extent differs from its manifest"
            )
        if len(cut_index_records) != int(cut_payload["segment_count"]):
            raise FH1CadenceArtifactIndexStreamingV01Error(
                "corpus-cut segment-index extent differs from its manifest"
            )
        if len(cut_index_records) > segment_v03.MAX_DISCOVERY_POLL_SEGMENTS_PER_CORPUS:
            raise FH1CadenceArtifactIndexStreamingV01Error(
                "segment corpus exceeds its aggregate segment cap"
            )
        if set(segment_paths) != {
            str(record["segment_manifest_file_sha256"]) for record in cut_index_records
        }:
            raise FH1CadenceArtifactIndexStreamingV01Error(
                "segment evidence mappings are missing or orphaned"
            )
        if len(receipt_paths) != receipt_count:
            raise FH1CadenceArtifactIndexStreamingV01Error(
                "receipt artifact mapping count differs from the corpus cut"
            )

        run_builder = _RunBuilder(owned_scratch, budget_bytes=sort_budget)
        slot_by_index: dict[int, dict[str, object]] = {}
        for position, (slot, raw) in enumerate(zip(slots, expected_windows, strict=True)):
            if int(slot["slot_index"]) != position:
                raise FH1CadenceArtifactIndexStreamingV01Error(
                    "planned slot indexes are not contiguous from zero"
                )
            slot_by_index[position] = slot
            run_builder.add(
                _expected_window_record(
                    plan_payload=plan_payload,
                    slot=slot,
                    raw=raw,
                )
            )

        attempts_by_slot = {slot_index: 0 for slot_index in range(slot_count)}
        seen_receipt_digests: set[str] = set()
        seen_manifest_digests: set[str] = set()
        previous_segment_payload: dict[str, Any] | None = None
        previous_manifest_raw: bytes | None = None
        next_global_position = 0
        corpus_jsonl_byte_count = 0
        for position, index_record in enumerate(cut_index_records):
            manifest_digest = str(index_record["segment_manifest_file_sha256"])
            if manifest_digest in seen_manifest_digests:
                raise FH1CadenceArtifactIndexStreamingV01Error("segment manifest replay is present")
            segment_path, manifest_path = segment_paths[manifest_digest]
            segment_raw = _read_bounded_regular_file(
                segment_path,
                maximum_bytes=int(index_record["segment_jsonl_byte_count"]),
                chunk_bytes=chunk_bytes,
                name="segment JSONL evidence",
                registry=input_registry,
            )
            corpus_jsonl_byte_count += len(segment_raw)
            if corpus_jsonl_byte_count > segment_v03.MAX_DISCOVERY_POLL_CORPUS_JSONL_BYTES:
                raise FH1CadenceArtifactIndexStreamingV01Error(
                    "segment corpus exceeds its aggregate JSONL byte cap"
                )
            manifest_raw = _read_bounded_regular_file(
                manifest_path,
                maximum_bytes=segment_v03.MAX_SEGMENT_MANIFEST_V03_CANONICAL_BYTES,
                chunk_bytes=chunk_bytes,
                name="segment-manifest evidence",
                registry=input_registry,
            )
            if hashlib.sha256(manifest_raw).hexdigest() != manifest_digest:
                raise FH1CadenceArtifactIndexStreamingV01Error(
                    "segment-manifest mapping key differs from its file"
                )
            try:
                manifest = segment_v03.load_discovery_poll_segment_manifest_v03(manifest_raw)
            except segment_v03.DiscoveryPollSegmentChainV03Error as exc:
                raise FH1CadenceArtifactIndexStreamingV01Error(
                    "segment manifest file is not intact"
                ) from exc
            receipts, segment_payload = _validate_segment_against_cut_record(
                position=position,
                index_record=index_record,
                segment_raw=segment_raw,
                manifest=manifest,
                manifest_raw=manifest_raw,
                cut_payload=cut_payload,
                previous_payload=previous_segment_payload,
                previous_manifest_raw=previous_manifest_raw,
            )
            if (
                next_global_position + len(receipts)
                > segment_v03.MAX_DISCOVERY_POLL_CORPUS_RECEIPTS
            ):
                raise FH1CadenceArtifactIndexStreamingV01Error(
                    "segment corpus exceeds its aggregate receipt cap"
                )
            if int(index_record["first_global_receipt_position"]) != next_global_position:
                raise FH1CadenceArtifactIndexStreamingV01Error(
                    "corpus global receipt positions are not contiguous from zero"
                )
            for offset, receipt in enumerate(receipts):
                global_position = next_global_position + offset
                receipt_digest = receipt.receipt_sha256
                if receipt_digest in seen_receipt_digests:
                    raise FH1CadenceArtifactIndexStreamingV01Error(
                        "receipt replay is present across segments"
                    )
                observed = _add_receipt_records(
                    receipt=receipt,
                    global_position=global_position,
                    plan_payload=plan_payload,
                    slot_by_index=slot_by_index,
                    receipt_paths=receipt_paths,
                    attempts_by_slot=attempts_by_slot,
                    input_registry=input_registry,
                    chunk_bytes=chunk_bytes,
                    run_builder=run_builder,
                )
                if observed != receipt_digest:
                    raise AssertionError("receipt digest replay changed")
                seen_receipt_digests.add(receipt_digest)
            next_global_position += len(receipts)
            if int(index_record["last_global_receipt_position"]) != (next_global_position - 1):
                raise FH1CadenceArtifactIndexStreamingV01Error(
                    "corpus-cut segment global extent differs after replay"
                )
            seen_manifest_digests.add(manifest_digest)
            previous_segment_payload = segment_payload
            previous_manifest_raw = manifest_raw
            del receipts, segment_raw, manifest, manifest_raw
        if next_global_position != receipt_count:
            raise FH1CadenceArtifactIndexStreamingV01Error(
                "replayed receipt count differs from the corpus cut"
            )
        if previous_segment_payload is not None:
            try:
                cut_at = corpus_cut_v01._timestamp(
                    cut_payload["corpus_cut_at"], name="corpus cut time"
                )
                tail_observed_at = segment_v03._timestamp(
                    previous_segment_payload["last_ledger_observed_at"],
                    name="tail ledger-observation time",
                )
            except (
                corpus_cut_v01.DiscoveryPollCorpusCutV01Error,
                segment_v03.DiscoveryPollSegmentChainV03Error,
            ) as exc:
                raise FH1CadenceArtifactIndexStreamingV01Error(
                    "corpus-cut or tail ledger-observation time is invalid"
                ) from exc
            if cut_at < tail_observed_at:
                raise FH1CadenceArtifactIndexStreamingV01Error(
                    "corpus cut precedes the replayed tail ledger-observation time"
                )
        if set(receipt_paths) != seen_receipt_digests:
            raise FH1CadenceArtifactIndexStreamingV01Error(
                "receipt artifact mappings are missing or orphaned"
            )
        if run_builder.record_count != expected_record_count:
            raise FH1CadenceArtifactIndexStreamingV01Error(
                "mechanical artifact-index record count differs"
            )
        runs = run_builder.finish()
        final_run = _merge_all_runs(
            runs,
            scratch=owned_scratch,
            fan_in=fan_in,
            chunk_bytes=chunk_bytes,
        )

        _assert_pinned_directory(
            output_parent,
            expected_identity=output_parent_identity,
            name="artifact-index output parent",
        )
        temporary_path, temporary_descriptor = _unique_exclusive_file(output_parent, suffix=".tmp")
        publication_identity = _file_identity(os.fstat(temporary_descriptor))
        generated = _copy_run_to_temporary(
            final_run,
            temporary_path,
            temporary_descriptor,
            chunk_bytes=chunk_bytes,
        )
        os.close(temporary_descriptor)
        temporary_descriptor = None
        if generated.record_count != expected_record_count:
            raise FH1CadenceArtifactIndexStreamingV01Error(
                "generated artifact-index record extent differs"
            )
        _assert_pinned_directory(
            output_parent,
            expected_identity=output_parent_identity,
            name="artifact-index output parent",
        )
        readback = _strict_readback_index(
            temporary_path,
            chunk_bytes=chunk_bytes,
            expected_identity=publication_identity,
        )
        if readback != generated:
            raise FH1CadenceArtifactIndexStreamingResourceError(
                "artifact-index temporary readback differs from streamed generation"
            )
        temporary_state = os.lstat(temporary_path)
        _assert_pinned_directory(
            output_parent,
            expected_identity=output_parent_identity,
            name="artifact-index output parent",
        )
        if (
            _file_identity(temporary_state) != publication_identity
            or int(temporary_state.st_nlink) != 1
        ):
            raise FH1CadenceArtifactIndexStreamingV01Error(
                "artifact-index temporary file has an unexpected alias"
            )

        _assert_pinned_directory(
            output_parent,
            expected_identity=output_parent_identity,
            name="artifact-index output parent",
        )
        if os.path.lexists(target):
            matches = _existing_target_matches(target, expected=generated, chunk_bytes=chunk_bytes)
            raise FH1CadenceArtifactIndexPublicationConflict(existing_matches_expected=matches)
        try:
            _link_no_replace(temporary_path, target)
        except FileExistsError as exc:
            matches = _existing_target_matches(target, expected=generated, chunk_bytes=chunk_bytes)
            raise FH1CadenceArtifactIndexPublicationConflict(
                existing_matches_expected=matches
            ) from exc
        target_linked = True
        target_state = os.lstat(target)
        source_state = os.lstat(temporary_path)
        if (
            not stat.S_ISREG(target_state.st_mode)
            or _file_identity(target_state) != publication_identity
            or _file_identity(source_state) != publication_identity
            or int(target_state.st_nlink) != 2
            or int(source_state.st_nlink) != 2
        ):
            raise FH1CadenceArtifactIndexStreamingResourceError(
                "published artifact-index identity differs from its temporary source"
            )
        published_readback = _strict_readback_index(
            target,
            chunk_bytes=chunk_bytes,
            allowed_link_counts=frozenset({2}),
            expected_identity=publication_identity,
        )
        if published_readback != generated:
            raise FH1CadenceArtifactIndexStreamingResourceError(
                "published artifact-index bytes differ from the validated temporary"
            )
        _assert_pinned_directory(
            output_parent,
            expected_identity=output_parent_identity,
            name="artifact-index output parent",
        )
        _fsync_directory(output_parent)
        _unlink_exact_regular(
            temporary_path,
            expected_identity=publication_identity,
            allowed_link_counts=frozenset({2}),
            name="artifact-index publication temporary",
        )
        temporary_path = None
        _assert_pinned_directory(
            output_parent,
            expected_identity=output_parent_identity,
            name="artifact-index output parent",
        )
        _fsync_directory(output_parent)
        try:
            final_readback = _strict_readback_index(
                target,
                chunk_bytes=chunk_bytes,
                allowed_link_counts=frozenset({1}),
                expected_identity=publication_identity,
            )
        except (
            FH1CadenceArtifactIndexStreamingV01Error,
            FH1CadenceArtifactIndexStreamingResourceError,
        ) as exc:
            raise FH1CadenceArtifactIndexStreamingResourceError(
                "published artifact-index failed its final nlink-one strict readback"
            ) from exc
        if final_readback != generated:
            raise FH1CadenceArtifactIndexStreamingResourceError(
                "published artifact-index final bytes differ from generation"
            )
        _assert_pinned_directory(
            output_parent,
            expected_identity=output_parent_identity,
            name="artifact-index output parent",
        )
        return generated
    except BaseException as exc:
        normalized_error: BaseException
        if isinstance(exc, OSError):
            normalized_error = FH1CadenceArtifactIndexStreamingResourceError(
                "artifact-index local filesystem operation failed"
            )
        else:
            normalized_error = exc
        if target_linked and publication_identity is not None:
            try:
                _rollback_target_if_owned(
                    target,
                    expected_identity=publication_identity,
                    output_parent=output_parent,
                    output_parent_identity=output_parent_identity,
                )
            except FH1CadenceArtifactIndexStreamingResourceError as rollback_exc:
                raise rollback_exc from normalized_error
        if normalized_error is not exc:
            raise normalized_error from exc
        raise
    finally:
        cleanup_error: FH1CadenceArtifactIndexStreamingResourceError | None = None
        if temporary_descriptor is not None:
            try:
                os.close(temporary_descriptor)
            except OSError as exc:
                cleanup_error = FH1CadenceArtifactIndexStreamingResourceError(
                    "artifact-index temporary descriptor cleanup failed; local state is ambiguous"
                )
                cleanup_error.__cause__ = exc
        if temporary_path is not None:
            try:
                if publication_identity is None:
                    raise FH1CadenceArtifactIndexStreamingResourceError(
                        "temporary identity was not captured before cleanup"
                    )
                _assert_pinned_directory(
                    output_parent,
                    expected_identity=output_parent_identity,
                    name="artifact-index output parent",
                )
                _unlink_exact_regular(
                    temporary_path,
                    expected_identity=publication_identity,
                    allowed_link_counts=frozenset({1, 2}),
                    name="artifact-index publication temporary",
                )
            except FH1CadenceArtifactIndexStreamingResourceError as cleanup_exc:
                cleanup_error = FH1CadenceArtifactIndexStreamingResourceError(
                    "artifact-index temporary-file cleanup failed; local state is ambiguous"
                )
                cleanup_error.__cause__ = cleanup_exc
        try:
            owned_scratch.cleanup()
        except FH1CadenceArtifactIndexStreamingResourceError as cleanup_exc:
            scratch_cleanup_error = FH1CadenceArtifactIndexStreamingResourceError(
                "artifact-index scratch cleanup failed; local state is ambiguous"
            )
            scratch_cleanup_error.__cause__ = cleanup_exc
            if cleanup_error is None:
                cleanup_error = scratch_cleanup_error
        if cleanup_error is not None:
            raise cleanup_error


__all__ = [
    "DEFAULT_IO_CHUNK_BYTES",
    "DEFAULT_MERGE_FAN_IN",
    "DEFAULT_SORT_MEMORY_BUDGET_BYTES",
    "FH1CadenceArtifactIndexPublicationConflict",
    "FH1CadenceArtifactIndexStreamingResourceError",
    "FH1CadenceArtifactIndexStreamingV01Error",
    "FH1CadenceArtifactIndexWriteSummaryV01",
    "MAX_IO_CHUNK_BYTES",
    "MAX_MERGE_FAN_IN",
    "MAX_SORT_MEMORY_BUDGET_BYTES",
    "write_fh1_cadence_artifact_index_v01_atomic",
]

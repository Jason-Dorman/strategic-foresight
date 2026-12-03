"""The local-disk snapshot store: content-addressed, idempotent, verified, private."""

import stat
from pathlib import Path

import pytest

from foresight_engine.evidence.adapters.snapshot_store import LocalSnapshotStore
from foresight_engine.evidence.content_hash import sha256_of
from foresight_engine.evidence.snapshots import (
    SnapshotCorruptedError,
    SnapshotNotFoundError,
    SnapshotStore,
    snapshot_uri,
)


def test_a_snapshot_is_stored_under_its_digest_and_read_back(tmp_path: Path) -> None:
    store: SnapshotStore = LocalSnapshotStore(tmp_path)

    reference = store.put(b"<release/>")

    digest = sha256_of(b"<release/>")
    assert reference.uri == snapshot_uri(digest)
    assert reference.digest == digest
    assert (tmp_path / "sha256" / digest[:2] / digest[2:4] / digest).read_bytes() == b"<release/>"
    assert store.get(reference.uri) == b"<release/>"


def test_storing_the_same_bytes_twice_is_harmless(tmp_path: Path) -> None:
    store = LocalSnapshotStore(tmp_path)

    first = store.put(b"same")
    second = store.put(b"same")

    assert first == second
    assert len([p for p in tmp_path.rglob("*") if p.is_file()]) == 1


def test_no_temporary_file_is_left_behind(tmp_path: Path) -> None:
    LocalSnapshotStore(tmp_path).put(b"bytes")

    assert not [p for p in tmp_path.rglob(".incoming-*")]


def test_snapshot_files_are_readable_by_the_owner_only(tmp_path: Path) -> None:
    reference = LocalSnapshotStore(tmp_path).put(b"licensed")
    digest = reference.digest

    mode = (tmp_path / "sha256" / digest[:2] / digest[2:4] / digest).stat().st_mode
    assert stat.S_IMODE(mode) & 0o077 == 0


def test_every_directory_the_store_creates_is_owner_only(tmp_path: Path) -> None:
    root = tmp_path / "snapshots"
    digest = LocalSnapshotStore(root).put(b"licensed").digest

    for directory in (
        root,
        root / "sha256",
        root / "sha256" / digest[:2],
        root / "sha256" / digest[:2] / digest[2:4],
    ):
        assert stat.S_IMODE(directory.stat().st_mode) & 0o077 == 0, directory


def test_a_corrupted_snapshot_is_detected_on_read_and_repaired_on_put(tmp_path: Path) -> None:
    store = LocalSnapshotStore(tmp_path)
    reference = store.put(b"original")
    digest = reference.digest
    (tmp_path / "sha256" / digest[:2] / digest[2:4] / digest).write_bytes(b"tampered")

    with pytest.raises(SnapshotCorruptedError):
        store.get(reference.uri)

    store.put(b"original")
    assert store.get(reference.uri) == b"original"


def test_a_missing_snapshot_is_reported_as_not_found(tmp_path: Path) -> None:
    with pytest.raises(SnapshotNotFoundError):
        LocalSnapshotStore(tmp_path).get(snapshot_uri(sha256_of(b"never stored")))


def test_a_uri_that_could_escape_the_store_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="not a snapshot URI"):
        LocalSnapshotStore(tmp_path).get("snapshot://sha256/../../../etc/passwd")

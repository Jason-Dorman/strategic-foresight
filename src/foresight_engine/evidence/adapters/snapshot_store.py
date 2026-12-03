"""Local-disk snapshot store: the ``SnapshotStore`` port (``evidence.snapshots``).

For development and single-host use (spec 4.2: "Local disk for dev; S3 in hosted
environments"). A snapshot of bytes with digest ``abcd…`` is the file
``<root>/sha256/ab/cd/abcd…``.

* **Immutable and idempotent:** a snapshot is written to a temporary file in the same
  directory, flushed to disk, then renamed into place, so a reader never sees a partial file.
  Storing the same bytes again finds the file and leaves it alone (after checking it).
* **Verified:** reading re-hashes the bytes, so silent corruption is detected, not served.
* **Private:** files are created readable by the owner only (``mkstemp``). The root, if the
  store creates it, and every directory below it are owner-only (the umask can only remove
  bits). Missing directories *above* the root are created with the process's default
  permissions, and an existing root keeps its own: create the root's parent beforehand where
  that matters.

Limitation: nothing deletes snapshots yet. Expiry under a source's retention policy comes with
the operational runbooks (S11/S22); a snapshot that expires is reported as not found.
"""

import os
import tempfile
from pathlib import Path

from foresight_engine.core.digests import Sha256Digest
from foresight_engine.evidence.content_hash import sha256_of
from foresight_engine.evidence.snapshots import (
    SnapshotCorruptedError,
    SnapshotNotFoundError,
    SnapshotRef,
    snapshot_digest,
    snapshot_uri,
)

_PRIVATE_DIRECTORY = 0o700


class LocalSnapshotStore:
    """Snapshots in a directory tree under ``root``."""

    def __init__(self, root: Path) -> None:
        self._root = root

    def put(self, content: bytes) -> SnapshotRef:
        digest = sha256_of(content)
        path = self._path(digest)
        if not _holds(path, digest):
            self._make_private_directories(digest)
            _write_atomically(path, content)
        return SnapshotRef(snapshot_uri(digest), digest)

    def get(self, uri: str) -> bytes:
        digest = snapshot_digest(uri)
        try:
            content = self._path(digest).read_bytes()
        except FileNotFoundError as error:
            raise SnapshotNotFoundError("no snapshot is stored under this URI") from error
        if sha256_of(content) != digest:
            raise SnapshotCorruptedError("the stored snapshot no longer matches its digest")
        return content

    def _make_private_directories(self, digest: Sha256Digest) -> None:
        """Create each level below the root owner-only (``mkdir(parents=True)`` would apply
        the mode to the last level only)."""
        directory = self._root
        directory.mkdir(mode=_PRIVATE_DIRECTORY, parents=True, exist_ok=True)
        for part in ("sha256", digest[:2], digest[2:4]):
            directory = directory / part
            directory.mkdir(mode=_PRIVATE_DIRECTORY, exist_ok=True)

    def _path(self, digest: Sha256Digest) -> Path:
        return self._root / "sha256" / digest[:2] / digest[2:4] / digest


def _holds(path: Path, digest: Sha256Digest) -> bool:
    try:
        return sha256_of(path.read_bytes()) == digest
    except FileNotFoundError:
        return False


def _write_atomically(path: Path, content: bytes) -> None:
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=".incoming-")
    try:
        with os.fdopen(descriptor, "wb") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        Path(temporary).replace(path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise

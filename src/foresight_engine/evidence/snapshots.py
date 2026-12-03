"""Snapshots: immutable, content-addressed copies of fetched content (spec 4.2, 5.1, 5.4).

A snapshot is stored under the SHA-256 of its bytes and named by a backend-neutral URI,
``snapshot://sha256/<64 hex>``. The same bytes always give the same URI, so storing them twice
is harmless, and the stored URIs stay valid if the store moves to another backend (S3 when
hosted, spec 4.2). The local-disk store is ``evidence.adapters.snapshot_store``.

Whether a snapshot may be kept at all is the source's retention policy
(:func:`retention_permits_snapshot`, CLAUDE.md invariant 9). Ingestion asks it before every
write and audits each refusal.
"""

import re
from dataclasses import dataclass
from typing import Protocol

from foresight_engine.core.digests import Sha256Digest, as_sha256
from foresight_engine.evidence.records import RetentionPolicy, SourcePolicy

SNAPSHOT_URI_PREFIX = "snapshot://sha256/"
_SNAPSHOT_URI = re.compile(r"snapshot://sha256/(?P<digest>[0-9a-f]{64})", re.ASCII)


@dataclass(frozen=True)
class SnapshotRef:
    """Where a snapshot is, and the digest of its bytes."""

    uri: str
    digest: Sha256Digest


class SnapshotStore(Protocol):
    """Immutable, content-addressed storage for raw fetched content."""

    def put(self, content: bytes) -> SnapshotRef:
        """Store ``content`` unless already stored, and return its reference."""
        ...

    def get(self, uri: str) -> bytes:
        """The bytes stored under ``uri``.

        Raises:
            ValueError: ``uri`` is not a snapshot URI.
            SnapshotNotFoundError: nothing is stored under ``uri``.
            SnapshotCorruptedError: the stored bytes no longer match the digest in ``uri``.
        """
        ...


class SnapshotNotFoundError(LookupError):
    """No snapshot is stored under the URI, e.g. after its permitted retention expired."""


class SnapshotCorruptedError(Exception):
    """The stored bytes no longer hash to the digest their URI names."""


def snapshot_uri(digest: Sha256Digest) -> str:
    """The URI of the snapshot whose bytes hash to ``digest``."""
    return SNAPSHOT_URI_PREFIX + digest


def snapshot_digest(uri: str) -> Sha256Digest:
    """The digest a snapshot URI names.

    Raises:
        ValueError: ``uri`` is not exactly ``snapshot://sha256/`` and 64 lowercase hex digits.
            Checked before any path is built from it, so a URI can't reach outside the store.
    """
    match = _SNAPSHOT_URI.fullmatch(uri)
    if match is None:
        raise ValueError("not a snapshot URI (snapshot://sha256/<64 lowercase hex digits>)")
    return as_sha256(match["digest"])


def retention_permits_snapshot(policy: SourcePolicy) -> bool:
    """Whether a source's policy allows keeping a full copy of what was fetched.

    Only ``full_content`` does. ``metadata_only`` keeps identifiers, timestamps, links and
    hashes. ``excerpts`` would allow permitted excerpts, but no excerpt store exists yet (it
    comes with claim extraction), so nothing beyond metadata is kept for it either: keeping
    less than a policy allows is always compliant.
    """
    return policy.retention is RetentionPolicy.FULL_CONTENT

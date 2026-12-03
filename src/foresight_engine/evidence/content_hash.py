"""The canonical content hash of an evidence item (spec 5.2, 5.4; GLOSSARY "Content hash").

Two fetches of the same text must hash the same even if the bytes differ in ways that carry no
meaning. Canonical form, version ``canonical-text-v1``:

1. Unicode normalization form NFC (composed characters).
2. Line endings ``\\r\\n`` and ``\\r`` become ``\\n``.
3. Trailing whitespace is removed from every line, and blank lines from both ends.

The result is encoded as UTF-8 and hashed with SHA-256.

Limitation: changing the canonical form changes every hash, so every re-fetched item would look
new and gain a version. A change needs a new form name and a plan for existing records.
"""

import hashlib
import unicodedata

from foresight_engine.core.digests import Sha256Digest, as_sha256

CANONICAL_FORM = "canonical-text-v1"


def canonical_text(text: str) -> str:
    """``text`` in canonical form (see the module docstring)."""
    composed = unicodedata.normalize("NFC", text)
    lines = composed.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return "\n".join(line.rstrip() for line in lines).strip("\n")


def canonical_content_hash(text: str) -> Sha256Digest:
    """SHA-256 of ``text`` in canonical form."""
    return sha256_of(canonical_text(text).encode("utf-8"))


def sha256_of(content: bytes) -> Sha256Digest:
    """SHA-256 of raw bytes, e.g. a fetched snapshot."""
    return as_sha256(hashlib.sha256(content).hexdigest())

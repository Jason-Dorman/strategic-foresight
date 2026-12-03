"""Snapshot URIs are backend-neutral and safe to turn into paths; retention gates snapshots."""

import pytest

from foresight_engine.evidence.records import RetentionPolicy, SourcePolicy
from foresight_engine.evidence.snapshots import (
    retention_permits_snapshot,
    snapshot_digest,
    snapshot_uri,
)
from tests.synthetic import digest_of


def test_a_snapshot_uri_round_trips_its_digest() -> None:
    digest = digest_of("snapshot")

    assert snapshot_uri(digest) == f"snapshot://sha256/{digest}"
    assert snapshot_digest(snapshot_uri(digest)) == digest


@pytest.mark.parametrize(
    "uri",
    [
        "snapshot://sha256/../../etc/passwd",
        "snapshot://sha256/" + "A" * 64,
        "snapshot://sha256/" + "a" * 63,
        "snapshot://sha256/" + "a" * 64 + "/x",
        "file:///etc/passwd",
        "snapshot://md5/" + "a" * 32,
    ],
)
def test_anything_but_a_snapshot_uri_is_refused_before_it_can_become_a_path(uri: str) -> None:
    with pytest.raises(ValueError, match="not a snapshot URI"):
        snapshot_digest(uri)


@pytest.mark.parametrize(
    ("retention", "permitted"),
    [
        (RetentionPolicy.FULL_CONTENT, True),
        (RetentionPolicy.EXCERPTS, False),
        (RetentionPolicy.METADATA_ONLY, False),
    ],
)
def test_only_a_full_content_policy_permits_a_snapshot(
    retention: RetentionPolicy, permitted: bool
) -> None:
    policy = SourcePolicy("syn-license", retention, False, False)

    assert retention_permits_snapshot(policy) is permitted

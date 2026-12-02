"""Evidence versions: corrections and tombstones are new versions; identities are unique."""

from dataclasses import replace
from uuid import UUID

import pytest
from sqlalchemy.orm import Session

from foresight_engine.core.ids import SequentialIdGenerator
from foresight_engine.core.repositories import DuplicateRecordError
from foresight_engine.evidence.records import EvidenceStatus
from foresight_engine.persistence.repositories.evidence import SqlEvidenceRepository
from foresight_engine.persistence.repositories.sources import SqlSourceRepository
from tests.synthetic import a_source, an_evidence

_ITEM = "syn-press-release-1"


@pytest.fixture
def ids() -> SequentialIdGenerator:
    return SequentialIdGenerator(start=2000)


@pytest.fixture
def source_id(session: Session, ids: SequentialIdGenerator) -> UUID:
    source = a_source(ids.new_id())
    SqlSourceRepository(session).add(source)
    return source.id


@pytest.fixture
def repository(session: Session) -> SqlEvidenceRepository:
    return SqlEvidenceRepository(session)


def test_a_stored_evidence_version_reads_back_unchanged(
    repository: SqlEvidenceRepository, ids: SequentialIdGenerator, source_id: UUID
) -> None:
    evidence = an_evidence(ids.new_id(), source_id)

    repository.append(evidence)

    assert repository.versions(source_id, _ITEM) == [evidence]


def test_a_correction_is_a_new_version_and_the_original_is_kept(
    repository: SqlEvidenceRepository, ids: SequentialIdGenerator, source_id: UUID
) -> None:
    original = an_evidence(ids.new_id(), source_id, content="v1")
    correction = an_evidence(ids.new_id(), source_id, version=2, content="v2")

    repository.append(original)
    repository.append(correction)

    assert repository.versions(source_id, _ITEM) == [original, correction]


def test_republishing_withdrawn_content_is_a_new_version(
    repository: SqlEvidenceRepository, ids: SequentialIdGenerator, source_id: UUID
) -> None:
    # Published, withdrawn, then published again unchanged: the third version repeats the
    # first one's content hash. Uniqueness on content would wrongly refuse it.
    published = an_evidence(ids.new_id(), source_id, content="body")
    withdrawn = replace(
        an_evidence(ids.new_id(), source_id, version=2, content="tombstone"),
        status=EvidenceStatus.WITHDRAWN,
    )
    republished = an_evidence(ids.new_id(), source_id, version=3, content="body")

    for version in (published, withdrawn, republished):
        repository.append(version)

    assert [v.status for v in repository.versions(source_id, _ITEM)] == [
        EvidenceStatus.VALID,
        EvidenceStatus.WITHDRAWN,
        EvidenceStatus.VALID,
    ]


def test_the_same_source_item_and_version_is_rejected(
    repository: SqlEvidenceRepository, ids: SequentialIdGenerator, source_id: UUID
) -> None:
    repository.append(an_evidence(ids.new_id(), source_id, content="v1"))

    with pytest.raises(DuplicateRecordError, match="evidence"):
        repository.append(an_evidence(ids.new_id(), source_id, content="different"))

    assert len(repository.versions(source_id, _ITEM)) == 1


def test_the_same_upstream_id_from_another_source_is_a_different_item(
    session: Session,
    repository: SqlEvidenceRepository,
    ids: SequentialIdGenerator,
    source_id: UUID,
) -> None:
    other_source = a_source(ids.new_id(), key="syn-other-source")
    SqlSourceRepository(session).add(other_source)

    repository.append(an_evidence(ids.new_id(), source_id))
    repository.append(an_evidence(ids.new_id(), other_source.id))

    assert len(repository.versions(other_source.id, _ITEM)) == 1

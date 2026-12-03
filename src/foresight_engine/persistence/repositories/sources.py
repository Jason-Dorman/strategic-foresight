"""``sources`` table: the SQL implementation of the ``SourceRepository`` port."""

from typing import Any, cast
from zoneinfo import ZoneInfo

from sqlalchemy import CursorResult, select, update
from sqlalchemy.orm import Session

from foresight_engine.evidence.records import (
    Cadence,
    ContentKind,
    RetentionPolicy,
    RetrievalMethod,
    Source,
    SourcePolicy,
    TrustTier,
)
from foresight_engine.persistence.repositories._provenance import zone_key
from foresight_engine.persistence.repositories._writes import insert_row
from foresight_engine.persistence.schema import SourceRow


class SqlSourceRepository:
    """The source registry, stored in ``sources``."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, source: Source) -> None:
        insert_row(self._session, SourceRow, _values(source))

    def find_by_key(self, key: str) -> Source | None:
        row = self._session.scalars(select(SourceRow).where(SourceRow.key == key)).one_or_none()
        return None if row is None else _source_from(row)

    def lock_by_key(self, key: str) -> Source | None:
        query = select(SourceRow).where(SourceRow.key == key).with_for_update(read=True)
        row = self._session.scalars(query).one_or_none()
        return None if row is None else _source_from(row)

    def replace(self, source: Source) -> None:
        values = _values(source)
        statement = (
            update(SourceRow)
            .where(SourceRow.id == source.id, SourceRow.key == source.key)
            .values({name: value for name, value in values.items() if name not in {"id", "key"}})
            .execution_options(synchronize_session=False)
        )
        result = cast(CursorResult[object], self._session.execute(statement))
        if result.rowcount != 1:
            raise LookupError("no source with this id and key is registered")


def _values(source: Source) -> dict[str, Any]:
    policy = source.policy
    return {
        "id": source.id,
        "key": source.key,
        "name": source.name,
        "publisher": source.publisher,
        "domain": source.domain,
        "content_kind": source.content_kind,
        "retrieval_method": source.retrieval_method,
        "canonical_url": source.canonical_url,
        "trust_tier": source.trust_tier,
        "cadence": source.cadence,
        "rate_limit_per_minute": source.rate_limit_per_minute,
        "timezone": zone_key(source.timezone),
        "license": policy.license,
        "retention_policy": policy.retention,
        "export_allowed": policy.export_allowed,
        "provider_transmission_allowed": policy.provider_transmission_allowed,
        "enabled": source.enabled,
    }


def _source_from(row: SourceRow) -> Source:
    return Source(
        id=row.id,
        key=row.key,
        name=row.name,
        publisher=row.publisher,
        domain=row.domain,
        content_kind=ContentKind(row.content_kind),
        retrieval_method=RetrievalMethod(row.retrieval_method),
        canonical_url=row.canonical_url,
        trust_tier=TrustTier(row.trust_tier),
        cadence=Cadence(row.cadence),
        rate_limit_per_minute=row.rate_limit_per_minute,
        timezone=ZoneInfo(row.timezone),
        policy=SourcePolicy(
            license=row.license,
            retention=RetentionPolicy(row.retention_policy),
            export_allowed=row.export_allowed,
            provider_transmission_allowed=row.provider_transmission_allowed,
        ),
        enabled=row.enabled,
    )

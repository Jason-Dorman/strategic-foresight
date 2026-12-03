"""Turning the times an envelope states into a record's ``TimeProvenance`` (spec 5.2, 5.3).

* ``available_at`` comes only from the stated availability. Without one it stays null and the
  item is not eligible for live forecasting; it is never filled in from ``published``.
* A date-only time becomes the conservative end of that local day, whichever field it is in.
* The record keeps one original timestamp, with its precision and zone: the availability's,
  else the publication's, else the vintage's. (The schema has one set of these columns.)
* A local time is read in the zone the envelope names, or else in the source's zone.

A timestamp that can't be parsed becomes a :class:`ItemRejectedError`, so the item is quarantined
instead of stored with a guessed time.
"""

from dataclasses import dataclass
from zoneinfo import ZoneInfo

from foresight_engine.core.timestamps import (
    AmbiguousLocalTimeError,
    InstantOutOfRangeError,
    NonexistentLocalTimeError,
    UtcDateTime,
)
from foresight_engine.evidence.envelopes import ReportedTimes, StatedTime
from foresight_engine.evidence.ingestion.outcomes import ItemRejectedError
from foresight_engine.evidence.quarantine import QuarantineReason
from foresight_engine.evidence.records import TimeProvenance
from foresight_engine.evidence.source_time import (
    ParsedTimestamp,
    UnsupportedTimestampError,
    parse_source_timestamp,
)


@dataclass(frozen=True)
class ProvenanceReader:
    """Parses stated times for one source, at one ingestion instant."""

    source_zone: ZoneInfo
    ingested_at: UtcDateTime

    def read(self, times: ReportedTimes) -> TimeProvenance:
        """The provenance of an item with these stated times.

        Raises:
            ItemRejectedError: a stated time is ambiguous, nonexistent or in no accepted form.
        """
        stated_availability = times.availability
        availability = None
        if stated_availability is not None:
            availability = self._parse("availability", stated_availability.at)
        published = self._parse("published", times.published)
        vintage = self._parse("vintage", times.vintage)
        recorded = availability or published or vintage
        return TimeProvenance(
            ingested_at=self.ingested_at,
            available_at=None if availability is None else availability.instant,
            availability_confidence=(
                None if stated_availability is None else stated_availability.confidence
            ),
            published_at=None if published is None else published.instant,
            vintage_at=None if vintage is None else vintage.instant,
            original_timestamp_text=None if recorded is None else recorded.text,
            time_precision=None if recorded is None else recorded.precision,
            source_timezone=None if recorded is None else recorded.zone,
        )

    def instant(self, field: str, stated: StatedTime | None) -> UtcDateTime | None:
        """The instant of one stated time, e.g. an event time. ``None`` when not stated."""
        parsed = self._parse(field, stated)
        return None if parsed is None else parsed.instant

    def _parse(self, field: str, stated: StatedTime | None) -> ParsedTimestamp | None:
        if stated is None:
            return None
        zone = self.source_zone if stated.timezone is None else ZoneInfo(stated.timezone)
        try:
            return parse_source_timestamp(stated.text, zone)
        except AmbiguousLocalTimeError as error:
            raise ItemRejectedError(
                QuarantineReason.AMBIGUOUS_TIMESTAMP,
                f"the {field} time is a local time that occurs twice in {zone.key} when clocks "
                "fall back; the source must state its UTC offset",
            ) from error
        except NonexistentLocalTimeError as error:
            raise ItemRejectedError(
                QuarantineReason.INVALID_TIMESTAMP,
                f"the {field} time does not exist in {zone.key}: a daylight-saving transition "
                "skipped it",
            ) from error
        except InstantOutOfRangeError as error:
            raise ItemRejectedError(
                QuarantineReason.INVALID_TIMESTAMP,
                f"the {field} time is outside the range of representable instants",
            ) from error
        except UnsupportedTimestampError as error:
            # The parser's messages never repeat the text, which is source content.
            raise ItemRejectedError(
                QuarantineReason.INVALID_TIMESTAMP, f"the {field} time is not usable: {error}"
            ) from error

"""Central ingestion: one idempotent path from adapter output to stored, versioned records.

The pipeline of spec 5.4, as built in S05 (ADR-0007):

1. Read the source and the stream's cursor; refuse an unknown or disabled source.
2. Network phase, outside any transaction: ``discover``, then ``fetch`` and ``normalize`` each
   item. A refused fetch or an unreadable item becomes a quarantine record; a permitted
   snapshot of each fetched document is stored, content-addressed.
3. Write phase, one transaction: validate each envelope again, parse its timestamps, compare it
   with the item's stored versions, and store a new version, acknowledge a duplicate, or
   quarantine it with a reason. The cursor moves last, by compare-and-set, then the
   transaction commits. A failed commit leaves records and cursor as they were.

Modules: ``service`` (the pipeline), ``writer`` (one envelope into one record), ``versioning``
(deduplication and version numbers), ``provenance`` (timestamps into ``TimeProvenance``) and
``outcomes`` (what happened to each item).
"""

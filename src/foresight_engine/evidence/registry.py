"""The source registry, loaded from domain-pack configuration (spec 4.3, 5.1, 5.2).

Each domain pack lists its sources in ``domain_packs/<pack>/sources.toml``; the format is in
``docs/runbooks/adding-a-source.md``. A source's domain is its pack's name. Every policy field
is required and has no default (CLAUDE.md invariant 9): a source without an explicit license,
retention level, export and provider-transmission permission can't be loaded.

Beyond what the ``sources`` table stores, a definition names the adapter that implements the
source and the hosts its HTTP client may contact (spec 4.3 "source allowlist"). Those two stay
in configuration: they describe how to reach the source, not the source.

:func:`register_sources` brings the ``sources`` table in line with the configuration in one
transaction, auditing every registration and change. A source removed from the configuration
is left in the table as it was: its records still refer to it. Disable it with
``enabled = false`` instead.
"""

import re
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, ValidationError

from foresight_engine.core.audit import AuditEvent
from foresight_engine.core.clock import Clock
from foresight_engine.core.ids import IdGenerator
from foresight_engine.core.timestamps import iana_zone
from foresight_engine.evidence.records import (
    DOMAIN_PATTERN,
    SOURCE_KEY_PATTERN,
    WEB_URL_PATTERN,
    Cadence,
    ContentKind,
    RetentionPolicy,
    RetrievalMethod,
    Source,
    SourcePolicy,
    TrustTier,
)
from foresight_engine.evidence.transactions import RegistryTransaction, RegistryTransactions

SOURCES_FILE = "sources.toml"
_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
HOSTNAME_PATTERN = rf"^{_LABEL}(?:\.{_LABEL})+$"
"""A lowercase DNS name with at least two labels. Also enforced: at most 253 characters, and a
top-level label that isn't all digits, so no IPv4 literal. A trailing dot is not accepted."""
MAX_HOSTNAME_LENGTH = 253

_DOMAIN = re.compile(DOMAIN_PATTERN)
_HOSTNAME = re.compile(HOSTNAME_PATTERN, re.ASCII)


class InvalidSourceConfigError(ValueError):
    """A pack's ``sources.toml`` is not valid. The message names the pack and the fields."""


class UnknownSourceError(LookupError):
    """No source is configured, or registered, under this key."""


def _hostname(value: str) -> str:
    if len(value) > MAX_HOSTNAME_LENGTH or _HOSTNAME.fullmatch(value) is None:
        raise ValueError("must be a lowercase DNS host name such as api.example.org")
    if value.rsplit(".", 1)[-1].isdigit():  # a numeric top-level label: an IPv4 literal
        raise ValueError("must be a host name, not an IP address")
    return value


def _zone_name(value: str) -> str:
    iana_zone(value)
    return value


class PolicyConfig(BaseModel):
    """A source's license and permitted uses. Every field is required."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    license: Annotated[str, Field(min_length=1, pattern=r"\S")]
    retention: RetentionPolicy
    export_allowed: bool
    provider_transmission_allowed: bool


class SourceConfig(BaseModel):
    """One ``[[sources]]`` entry of a pack's ``sources.toml``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    key: Annotated[str, Field(pattern=SOURCE_KEY_PATTERN)]
    name: Annotated[str, Field(min_length=1, pattern=r"\S")]
    publisher: Annotated[str, Field(min_length=1, pattern=r"\S")]
    content_kind: ContentKind
    retrieval_method: RetrievalMethod
    canonical_url: Annotated[str, Field(pattern=WEB_URL_PATTERN)] | None = None
    trust_tier: TrustTier
    cadence: Cadence
    rate_limit_per_minute: Annotated[int, Field(ge=1)]
    timezone: Annotated[str, AfterValidator(_zone_name)]
    enabled: bool
    adapter: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*$")]
    """The adapter implementation's name; entrypoints map it to a factory."""
    allowed_hosts: tuple[Annotated[str, AfterValidator(_hostname)], ...] = ()
    """Hosts the source's HTTP client may contact. Empty for sources that fetch nothing."""
    policy: PolicyConfig


class _PackFile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    sources: tuple[SourceConfig, ...] = ()


@dataclass(frozen=True)
class SourceDefinition:
    """A configured source: its pack (the domain) and its configuration."""

    domain: str
    config: SourceConfig

    @property
    def key(self) -> str:
        return self.config.key

    def as_source(self, source_id: UUID) -> Source:
        """The registry record this definition describes, with the given id."""
        config = self.config
        policy = config.policy
        return Source(
            id=source_id,
            key=config.key,
            name=config.name,
            publisher=config.publisher,
            domain=self.domain,
            content_kind=config.content_kind,
            retrieval_method=config.retrieval_method,
            canonical_url=config.canonical_url,
            trust_tier=config.trust_tier,
            cadence=config.cadence,
            rate_limit_per_minute=config.rate_limit_per_minute,
            timezone=ZoneInfo(config.timezone),
            policy=SourcePolicy(
                license=policy.license,
                retention=policy.retention,
                export_allowed=policy.export_allowed,
                provider_transmission_allowed=policy.provider_transmission_allowed,
            ),
            enabled=config.enabled,
        )


@dataclass(frozen=True)
class PackSources:
    """The text of one pack's ``sources.toml``, as read from disk."""

    pack: str
    text: str


def parse_pack_sources(pack: PackSources) -> tuple[SourceDefinition, ...]:
    """The sources one pack defines.

    Raises:
        InvalidSourceConfigError: the pack name is not a domain name, the file is not TOML, or
            an entry is invalid (unknown or missing field, bad value).
    """
    if _DOMAIN.fullmatch(pack.pack) is None:
        raise InvalidSourceConfigError(f"pack name must match {DOMAIN_PATTERN}")
    try:
        parsed = _PackFile.model_validate(tomllib.loads(pack.text))
    except tomllib.TOMLDecodeError as error:
        raise InvalidSourceConfigError(f"{pack.pack}/{SOURCES_FILE}: not valid TOML") from error
    except ValidationError as error:
        problems = "; ".join(
            f"{'.'.join(str(part) for part in problem['loc'])}: {problem['msg']}"
            for problem in error.errors(include_input=False, include_url=False)
        )
        raise InvalidSourceConfigError(f"{pack.pack}/{SOURCES_FILE}: {problems}") from error
    return tuple(SourceDefinition(pack.pack, config) for config in parsed.sources)


@dataclass(frozen=True)
class SourceRegistry:
    """Every configured source, by key. Keys are unique across packs."""

    definitions: tuple[SourceDefinition, ...]

    def __post_init__(self) -> None:
        keys = [definition.key for definition in self.definitions]
        duplicates = sorted({key for key in keys if keys.count(key) > 1})
        if duplicates:
            raise InvalidSourceConfigError(
                f"source keys defined more than once: {', '.join(duplicates)}"
            )

    @classmethod
    def from_packs(cls, packs: Iterable[PackSources]) -> "SourceRegistry":
        return cls(tuple(definition for pack in packs for definition in parse_pack_sources(pack)))

    def get(self, key: str) -> SourceDefinition:
        """The definition of ``key``.

        Raises:
            UnknownSourceError: no pack defines ``key``.
        """
        for definition in self.definitions:
            if definition.key == key:
                return definition
        raise UnknownSourceError(f"no source is configured under key {key!r}")


class Registration(StrEnum):
    """What registering one source did."""

    REGISTERED = "registered"
    UPDATED = "updated"
    UNCHANGED = "unchanged"


@dataclass(frozen=True)
class RegistrationReport:
    """What :func:`register_sources` did to each configured source, by key, in order."""

    outcomes: tuple[tuple[str, Registration], ...]

    def keys(self, registration: Registration) -> tuple[str, ...]:
        return tuple(key for key, outcome in self.outcomes if outcome is registration)


@dataclass(frozen=True)
class _Registrar:
    transaction: RegistryTransaction
    ids: IdGenerator
    clock: Clock
    actor: str

    def register(self, definition: SourceDefinition) -> Registration:
        stored = self.transaction.sources.find_by_key(definition.key)
        if stored is None:
            source = definition.as_source(self.ids.new_id())
            self.transaction.sources.add(source)
            self._audit("source.registered", source.id)
            return Registration.REGISTERED
        configured = definition.as_source(stored.id)
        if configured == stored:
            return Registration.UNCHANGED
        self.transaction.sources.replace(configured)
        self._audit("source.updated", stored.id)
        return Registration.UPDATED

    def _audit(self, action: str, source_id: UUID) -> None:
        self.transaction.audit.append(
            AuditEvent(
                id=self.ids.new_id(),
                occurred_at=self.clock.now(),
                actor=self.actor,
                action=action,
                object_type="source",
                object_id=source_id,
            )
        )


def register_sources(
    registry: SourceRegistry,
    transactions: RegistryTransactions,
    ids: IdGenerator,
    clock: Clock,
    actor: str,
) -> RegistrationReport:
    """Bring the ``sources`` table in line with ``registry``, in one audited transaction."""
    with transactions.begin() as transaction:
        registrar = _Registrar(transaction, ids, clock, actor)
        outcomes = tuple(
            (definition.key, registrar.register(definition)) for definition in registry.definitions
        )
        transaction.commit()
    return RegistrationReport(outcomes)

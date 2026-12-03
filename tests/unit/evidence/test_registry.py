"""The source registry: domain-pack TOML, required policy, and audited registration."""

from dataclasses import replace
from zoneinfo import ZoneInfo

import pytest

from foresight_engine.core.clock import FixedClock
from foresight_engine.core.ids import SequentialIdGenerator
from foresight_engine.evidence.records import RetentionPolicy
from foresight_engine.evidence.registry import (
    InvalidSourceConfigError,
    PackSources,
    Registration,
    SourceRegistry,
    UnknownSourceError,
    parse_pack_sources,
    register_sources,
)
from tests.in_memory import CommitFailedError, InMemoryTransactions
from tests.synthetic import INGESTED_AT, SOURCES_TOML


def _pack(text: str = SOURCES_TOML, pack: str = "macro_us") -> PackSources:
    return PackSources(pack, text)


def test_a_pack_file_defines_sources_whose_domain_is_the_pack() -> None:
    (definition,) = parse_pack_sources(_pack())

    source = definition.as_source(SequentialIdGenerator().new_id())
    assert definition.key == "syn-stats"
    assert source.domain == "macro_us"
    assert source.timezone == ZoneInfo("America/New_York")
    assert source.policy.retention is RetentionPolicy.METADATA_ONLY
    assert definition.config.allowed_hosts == ("api.example.invalid",)
    assert definition.config.adapter == "syn_adapter"


@pytest.mark.parametrize(
    "field", ["license", "retention", "export_allowed", "provider_transmission_allowed"]
)
def test_every_policy_field_is_required(field: str) -> None:
    text = "\n".join(line for line in SOURCES_TOML.splitlines() if not line.startswith(field))

    with pytest.raises(InvalidSourceConfigError, match=rf"policy\.{field}"):
        parse_pack_sources(_pack(text))


def test_a_source_without_a_policy_is_refused() -> None:
    text = SOURCES_TOML.split("[sources.policy]")[0]

    with pytest.raises(InvalidSourceConfigError, match="policy"):
        parse_pack_sources(_pack(text))


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ('retention = "metadata_only"', 'retention = "everything"'),
        ('key = "syn-stats"', 'key = "Syn Stats"'),
        ('timezone = "America/New_York"', 'timezone = "Eastern"'),
        ('timezone = "America/New_York"', 'timezone = "localtime"'),
        ("rate_limit_per_minute = 60", "rate_limit_per_minute = 0"),
        ('allowed_hosts = ["api.example.invalid"]', 'allowed_hosts = ["10.0.0.1"]'),
        ('allowed_hosts = ["api.example.invalid"]', 'allowed_hosts = ["API.example.invalid"]'),
        ('allowed_hosts = ["api.example.invalid"]', 'allowed_hosts = ["localhost"]'),
        ('adapter = "syn_adapter"', 'adapter = "Syn Adapter"'),
        ("enabled = true", 'enabled = true\ndomain = "other"'),  # the pack decides the domain
    ],
)
def test_invalid_entries_are_refused(old: str, new: str) -> None:
    assert old in SOURCES_TOML

    with pytest.raises(InvalidSourceConfigError, match=r"macro_us/sources\.toml"):
        parse_pack_sources(_pack(SOURCES_TOML.replace(old, new)))


def test_a_file_that_is_not_toml_is_refused() -> None:
    with pytest.raises(InvalidSourceConfigError, match="not valid TOML"):
        parse_pack_sources(_pack("[[sources]\nkey ="))


def test_a_pack_name_must_be_a_domain_name() -> None:
    with pytest.raises(InvalidSourceConfigError, match="pack name"):
        parse_pack_sources(_pack(pack="Macro-US"))


def test_an_empty_pack_defines_no_sources() -> None:
    assert parse_pack_sources(_pack("")) == ()


def test_a_key_defined_by_two_packs_is_refused() -> None:
    with pytest.raises(InvalidSourceConfigError, match="more than once: syn-stats"):
        SourceRegistry.from_packs([_pack(), _pack(pack="financial_infrastructure")])


def test_the_registry_finds_definitions_by_key() -> None:
    registry = SourceRegistry.from_packs([_pack()])

    assert registry.get("syn-stats").domain == "macro_us"
    with pytest.raises(UnknownSourceError):
        registry.get("syn-missing")


# --- registration into the source table ---


def _register(transactions: InMemoryTransactions, text: str = SOURCES_TOML) -> list[Registration]:
    report = register_sources(
        SourceRegistry.from_packs([_pack(text)]),
        transactions,
        SequentialIdGenerator(start=100 + transactions.opened * 10),
        FixedClock(INGESTED_AT),
        actor="syn-operator",
    )
    return [registration for _, registration in report.outcomes]


def test_a_new_source_is_registered_and_audited() -> None:
    transactions = InMemoryTransactions()

    assert _register(transactions) == [Registration.REGISTERED]

    (source,) = transactions.state.sources.values()
    (event,) = transactions.state.audit
    assert source.key == "syn-stats"
    assert (event.action, event.object_type, event.object_id) == (
        "source.registered",
        "source",
        source.id,
    )
    assert (event.actor, event.occurred_at) == ("syn-operator", INGESTED_AT)


def test_registering_the_same_configuration_again_changes_nothing() -> None:
    transactions = InMemoryTransactions()
    _register(transactions)
    before = transactions.state.copy()

    assert _register(transactions) == [Registration.UNCHANGED]
    assert transactions.state == before


def test_a_changed_policy_updates_the_source_in_place_and_is_audited() -> None:
    transactions = InMemoryTransactions()
    _register(transactions)
    (original,) = transactions.state.sources.values()

    tightened = SOURCES_TOML.replace("export_allowed = false", "export_allowed = true")
    assert _register(transactions, tightened) == [Registration.UPDATED]

    (updated,) = transactions.state.sources.values()
    assert updated == replace(original, policy=replace(original.policy, export_allowed=True))
    assert [event.action for event in transactions.state.audit] == [
        "source.registered",
        "source.updated",
    ]


def test_registration_is_all_or_nothing() -> None:
    transactions = InMemoryTransactions()
    transactions.fail_commits = 1

    with pytest.raises(CommitFailedError):
        _register(transactions)

    assert transactions.state.sources == {}
    assert transactions.state.audit == []

"""ID-generator and random-source ports."""

from uuid import UUID

import pytest
from hypothesis import given
from hypothesis import strategies as st

from foresight_engine.core.ids import IdGenerator, SequentialIdGenerator
from foresight_engine.core.randomness import RandomSource
from foresight_engine.core.system import RandomUuidGenerator, SeededRandomSource

_UUID_VERSION_4 = 4


def _take(generator: IdGenerator, count: int) -> list[UUID]:
    return [generator.new_id() for _ in range(count)]


def test_sequential_ids_are_deterministic_and_distinct() -> None:
    first = _take(SequentialIdGenerator(), 3)
    second = _take(SequentialIdGenerator(), 3)

    assert first == second
    assert len(set(first)) == 3


def test_sequential_ids_start_where_asked() -> None:
    generator = SequentialIdGenerator(start=100)

    assert generator.new_id() == UUID(int=100)


def test_random_uuid_generator_produces_distinct_version_4_ids() -> None:
    ids = _take(RandomUuidGenerator(), 50)

    assert len(set(ids)) == 50
    assert all(i.version == _UUID_VERSION_4 for i in ids)


def test_same_seed_gives_same_sequence() -> None:
    first: RandomSource = SeededRandomSource(seed=42)
    second: RandomSource = SeededRandomSource(seed=42)

    assert [first.random() for _ in range(5)] == [second.random() for _ in range(5)]


def test_different_seeds_give_different_sequences() -> None:
    first = SeededRandomSource(seed=1)
    second = SeededRandomSource(seed=2)

    assert [first.random() for _ in range(5)] != [second.random() for _ in range(5)]


@given(st.integers(min_value=0, max_value=2**32))
def test_random_is_in_unit_interval(seed: int) -> None:
    value = SeededRandomSource(seed=seed).random()

    assert 0.0 <= value < 1.0


@given(
    st.integers(min_value=0, max_value=2**32),
    st.floats(min_value=-1e6, max_value=1e6),
    st.floats(min_value=0, max_value=1e6),
)
def test_uniform_is_within_bounds(seed: int, low: float, width: float) -> None:
    high = low + width

    value = SeededRandomSource(seed=seed).uniform(low, high)

    assert low <= value <= high


def test_uniform_rejects_inverted_bounds() -> None:
    with pytest.raises(ValueError, match="low"):
        SeededRandomSource(seed=0).uniform(2.0, 1.0)

"""Reading each pack's sources.toml from the domain-packs directory."""

from pathlib import Path

import pytest

from foresight_engine.evidence.adapters.domain_packs import read_pack_sources
from foresight_engine.evidence.registry import PackSources


def test_every_pack_with_a_sources_file_is_read_in_name_order(tmp_path: Path) -> None:
    for pack, text in [("macro_us", "# macro"), ("emerging_technology", "# tech")]:
        (tmp_path / pack).mkdir()
        (tmp_path / pack / "sources.toml").write_text(text, encoding="utf-8")
    (tmp_path / "financial_infrastructure").mkdir()  # no sources.toml yet
    (tmp_path / "README.md").write_text("not a pack", encoding="utf-8")

    assert read_pack_sources(tmp_path) == (
        PackSources("emerging_technology", "# tech"),
        PackSources("macro_us", "# macro"),
    )


def test_a_missing_directory_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        read_pack_sources(tmp_path / "missing")

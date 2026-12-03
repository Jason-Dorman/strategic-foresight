"""Reading domain-pack configuration from disk (spec 4.3).

Every subdirectory of the domain-packs root that holds a ``sources.toml`` is a pack; the
directory name is the pack's name and its sources' domain. Parsing and validation are domain
logic (:func:`~foresight_engine.evidence.registry.parse_pack_sources`); this module only reads.
"""

from pathlib import Path

from foresight_engine.evidence.registry import SOURCES_FILE, PackSources


def read_pack_sources(root: Path) -> tuple[PackSources, ...]:
    """The ``sources.toml`` of every pack under ``root``, in pack-name order.

    Raises:
        FileNotFoundError: ``root`` does not exist.
        UnicodeDecodeError: a ``sources.toml`` is not UTF-8.
    """
    return tuple(
        PackSources(directory.name, (directory / SOURCES_FILE).read_text(encoding="utf-8"))
        for directory in sorted(root.iterdir())
        if directory.is_dir() and (directory / SOURCES_FILE).is_file()
    )

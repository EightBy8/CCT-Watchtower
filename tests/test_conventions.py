"""Guards for the two conventions the UI layer depends on."""

import pathlib

SRC = pathlib.Path(__file__).resolve().parent.parent / "src" / "watchtower"


def python_files(exclude: set[str] = frozenset()) -> list[pathlib.Path]:
    return [p for p in sorted(SRC.rglob("*.py")) if p.name not in exclude]


def test_embeds_are_only_constructed_by_the_builders():
    offenders = [
        str(path.relative_to(SRC))
        for path in python_files(exclude={"embeds.py"})
        if "discord.Embed(" in path.read_text(encoding="utf-8")
    ]
    assert not offenders, f"construct embeds via ui.embeds instead: {offenders}"


def test_colours_are_only_defined_in_the_palette():
    """A raw 0x...... literal outside colors.py means the palette was bypassed."""
    import re

    pattern = re.compile(r"colou?r\s*=\s*0x", re.IGNORECASE)
    offenders = [
        str(path.relative_to(SRC))
        for path in python_files(exclude={"colors.py"})
        if pattern.search(path.read_text(encoding="utf-8"))
    ]
    assert not offenders, f"use ui.colors.Colors instead: {offenders}"

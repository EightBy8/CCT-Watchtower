import datetime as dt

import discord

from watchtower.services.models import CTFEvent
from watchtower.ui import embeds
from watchtower.ui.colors import Colors

UTC = dt.UTC


def make_event(title="Example CTF", start_hour=12, url="https://example.com/ctf") -> CTFEvent:
    return CTFEvent(
        id=1,
        title=title,
        url=url,
        start=dt.datetime(2026, 3, 4, start_hour, 0, tzinfo=UTC),
        finish=dt.datetime(2026, 3, 6, start_hour, 0, tzinfo=UTC),
    )


def total_length(embed: discord.Embed) -> int:
    return len(embed)


# --------------------------------------------------------------------------- #
# Semantic builders
# --------------------------------------------------------------------------- #


def test_each_builder_uses_its_palette_colour():
    assert embeds.success("x", title="t").color.value == Colors.SUCCESS
    assert embeds.warning("x", title="t").color.value == Colors.WARNING
    assert embeds.error("x", title="t").color.value == Colors.ERROR
    assert embeds.info("x", title="t").color.value == Colors.INFO


def test_the_pastel_palette_values_are_stable():
    # These are the agreed brand colours; changing one should be deliberate.
    assert (Colors.SUCCESS, Colors.WARNING, Colors.ERROR) == (0x77DD77, 0xFFB347, 0xFF6961)


def test_over_long_titles_and_descriptions_are_truncated_not_rejected():
    embed = embeds.info("d" * 5000, title="t" * 500)
    assert len(embed.title) == embeds.MAX_TITLE
    assert len(embed.description) == embeds.MAX_DESCRIPTION


def test_truncate_marks_that_it_cut():
    assert embeds.truncate("abcdef", 4) == "abc…"
    assert embeds.truncate("abc", 10) == "abc"


# --------------------------------------------------------------------------- #
# The roundup
# --------------------------------------------------------------------------- #


def test_an_empty_roundup_still_produces_one_embed():
    pages = embeds.roundup([], days=7)
    assert len(pages) == 1
    assert "no competitions" in pages[0].description.lower()
    assert not pages[0].fields


def test_the_lookahead_window_is_pluralised():
    assert "7 days" in embeds.roundup([], days=7)[0].description
    assert "1 day" in embeds.roundup([], days=1)[0].description


def event_fields(embed: discord.Embed) -> list[discord.embeds.EmbedField]:
    """The real event fields, with the blank spacers filtered out."""
    return [f for f in embed.fields if f.name != embeds.FIELD_SPACER]


def test_each_event_becomes_a_field():
    pages = embeds.roundup([make_event()], days=7)
    field = pages[0].fields[0]
    assert field.name == "Example CTF"
    assert "[Event page](https://example.com/ctf)" in field.value


def test_the_first_line_is_a_relative_discord_timestamp():
    """Discord re-renders <t:...:R> client-side, so it never goes stale."""
    pages = embeds.roundup([make_event()], days=7)
    first_line = pages[0].fields[0].value.split("\n")[0]
    unix = int(make_event().start.timestamp())
    assert first_line == f"Starts <t:{unix}:R>"


def test_timing_is_only_the_relative_timestamp():
    """Static Eastern dates were dropped; the client renders the time itself."""
    lines = embeds.roundup([make_event(start_hour=17)], days=7)[0].fields[0].value.split("\n")
    assert lines == [
        f"Starts <t:{int(make_event(start_hour=17).start.timestamp())}:R>",
        "[Event page](https://example.com/ctf)",
    ]
    assert "EST" not in "\n".join(lines)


def test_events_are_separated_by_a_blank_spacer_field():
    pages = embeds.roundup([make_event(title=f"CTF {i}") for i in range(3)], days=7)
    names = [f.name for f in pages[0].fields]
    assert names == ["CTF 0", embeds.FIELD_SPACER, "CTF 1", embeds.FIELD_SPACER, "CTF 2"]


def test_a_single_event_gets_no_trailing_spacer():
    pages = embeds.roundup([make_event()], days=7)
    assert len(pages[0].fields) == 1


def test_an_event_without_a_url_omits_the_link():
    pages = embeds.roundup([make_event(url="")], days=7)
    assert "Event page" not in pages[0].fields[0].value


def test_a_single_page_has_no_footer_at_all():
    pages = embeds.roundup([make_event()], days=7)
    assert pages[0].footer.text is None


def test_spacers_are_counted_against_the_field_limit():
    """Each event costs two slots, so a page holds 13 events, not 25."""
    pages = embeds.roundup([make_event(title=f"CTF {i}") for i in range(60)], days=7)
    assert [len(event_fields(page)) for page in pages] == [13, 13, 13, 13, 8]
    assert all(len(page.fields) <= embeds.MAX_FIELDS for page in pages)


def test_paginated_footers_number_every_page():
    pages = embeds.roundup([make_event(title=f"CTF {i}") for i in range(20)], days=7)
    assert len(pages) == 2
    assert pages[0].footer.text == "Page 1 of 2"
    assert pages[1].footer.text == "Page 2 of 2"


def test_only_the_first_page_repeats_the_description():
    pages = embeds.roundup([make_event(title=f"CTF {i}") for i in range(20)], days=7)
    assert pages[0].description
    assert not pages[1].description


def test_no_event_is_dropped_by_pagination():
    events = [make_event(title=f"CTF {i}") for i in range(60)]
    rendered = {f.name for page in embeds.roundup(events, days=7) for f in event_fields(page)}
    assert rendered == {f"CTF {i}" for i in range(60)}


def test_long_titles_cannot_push_an_embed_over_the_character_cap():
    # 25 maximal fields would blow the 6000-character total, so pagination has
    # to split on size, not just count.
    events = [make_event(title="T" * 200) for _ in range(40)]
    pages = embeds.roundup(events, days=7)
    assert all(total_length(page) <= embeds.MAX_EMBED_TOTAL for page in pages)


def test_a_title_longer_than_the_field_limit_is_truncated():
    pages = embeds.roundup([make_event(title="T" * 400)], days=7)
    assert len(pages[0].fields[0].name) == embeds.MAX_FIELD_NAME

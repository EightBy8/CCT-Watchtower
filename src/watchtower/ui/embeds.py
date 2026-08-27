"""Builders for every embed the bot sends.

Commands never construct a :class:`discord.Embed` directly -- they call one of
the semantic helpers here, so colour and tone stay consistent. The Discord
limits below are hard API limits; exceeding any of them makes the send fail, so
the roundup builder paginates against them rather than trusting event counts to
stay small.
"""

from __future__ import annotations

import discord

from ..services.models import CTFEvent
from . import messages
from .colors import Colors

MAX_TITLE = 256
MAX_DESCRIPTION = 4096
MAX_FIELDS = 25
MAX_FIELD_NAME = 256
MAX_FIELD_VALUE = 1024
MAX_EMBED_TOTAL = 6000
MAX_EMBEDS_PER_MESSAGE = 10

#: A zero-width space: Discord renders a field with this name and value as
#: vertical whitespace, which is the only way to space fields apart.
FIELD_SPACER = "\u200b"

#: Events are separated by a spacer field, so each event costs two of the 25
#: field slots (bar the last one on a page).
MAX_EVENTS_PER_PAGE = (MAX_FIELDS + 1) // 2

_SPACER_COST = 2 * len(FIELD_SPACER)

#: Headroom for the title and footer, which are added after pagination.
_OVERHEAD = 256


def truncate(text: str, limit: int) -> str:
    """Shorten ``text`` to ``limit`` characters, marking that it was cut."""
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def _build(description: str, *, title: str, color: Colors) -> discord.Embed:
    return discord.Embed(
        title=truncate(title, MAX_TITLE),
        description=truncate(description, MAX_DESCRIPTION),
        color=int(color),
    )


def success(description: str, *, title: str) -> discord.Embed:
    """An action completed."""
    return _build(description, title=title, color=Colors.SUCCESS)


def warning(description: str, *, title: str) -> discord.Embed:
    """The action did not happen, and the user can fix it."""
    return _build(description, title=title, color=Colors.WARNING)


def error(description: str, *, title: str) -> discord.Embed:
    """Something failed that the user cannot fix."""
    return _build(description, title=title, color=Colors.ERROR)


def info(description: str = "", *, title: str) -> discord.Embed:
    """Neutral information."""
    return _build(description, title=title, color=Colors.INFO)


def _event_field(event: CTFEvent) -> tuple[str, str]:
    """Render one event as an embed field name and value.

    The timing is a single Discord relative timestamp, which the client
    re-renders as the event approaches ("in 3 days" becomes "in 2 hours")
    without the bot editing anything.
    """
    lines = [
        messages.ROUNDUP_EVENT_STARTS.format(
            relative=discord.utils.format_dt(event.start, style="R")
        ),
    ]
    if event.url:
        lines.append(messages.ROUNDUP_EVENT_LINK.format(url=event.url))

    return truncate(event.title, MAX_FIELD_NAME), truncate("\n".join(lines), MAX_FIELD_VALUE)


def _paginate(fields: list[tuple[str, str]], budget: int) -> list[list[tuple[str, str]]]:
    """Split event fields into pages within both the field-count and size caps.

    Each event is charged for the spacer that separates it from its neighbour,
    so the spacers cannot push a page past either limit.
    """
    pages: list[list[tuple[str, str]]] = []
    current: list[tuple[str, str]] = []
    used = 0

    for name, value in fields:
        cost = len(name) + len(value) + _SPACER_COST
        if current and (len(current) >= MAX_EVENTS_PER_PAGE or used + cost > budget):
            pages.append(current)
            current, used = [], 0
        current.append((name, value))
        used += cost

    if current:
        pages.append(current)
    return pages


def roundup(events: list[CTFEvent], *, days: int) -> list[discord.Embed]:
    """Render the CTF roundup, split across as many embeds as it needs.

    Returns at least one embed; an empty event list produces a single embed
    saying so, which is deliberate -- the weekly post going out either way is
    how members know the bot is still alive.
    """
    window = messages.days(days)

    if not events:
        return [
            info(messages.ROUNDUP_EMPTY.format(days=window), title=messages.TITLE_UPCOMING_CTFS)
        ]

    description = messages.ROUNDUP_DESCRIPTION.format(days=window)
    budget = MAX_EMBED_TOTAL - len(description) - _OVERHEAD
    pages = _paginate([_event_field(event) for event in events], budget)

    embeds: list[discord.Embed] = []
    for index, page in enumerate(pages, start=1):
        # Only the first embed carries the description; repeating it on every
        # page would just be noise.
        embed = info(
            description if index == 1 else "",
            title=messages.TITLE_UPCOMING_CTFS,
        )
        for position, (name, value) in enumerate(page):
            if position:
                embed.add_field(name=FIELD_SPACER, value=FIELD_SPACER, inline=False)
            embed.add_field(name=name, value=value, inline=False)

        # A page counter is only meaningful when there is more than one page.
        if len(pages) > 1:
            embed.set_footer(
                text=messages.ROUNDUP_FOOTER_PAGED.format(page=index, total=len(pages))
            )
        embeds.append(embed)

    return embeds

"""Turn CTF events into Discord-ready message text."""

from __future__ import annotations

from ..config import EASTERN
from .models import CTFEvent

MAX_MESSAGE_LENGTH = 2000

_TIME_FORMAT = "%b %d %Y, %I:%M %p %Z"


def format_event(event: CTFEvent) -> str:
    start = event.start.astimezone(EASTERN).strftime(_TIME_FORMAT)
    finish = event.finish.astimezone(EASTERN).strftime(_TIME_FORMAT)
    # Angle brackets suppress Discord's link preview embed.
    return f"**{event.title}**\n📅 {start} → {finish}\n🔗 <{event.url}>\n"


def format_events(events: list[CTFEvent], *, days: int = 7) -> str:
    """Render the full announcement body for a set of events."""
    if not events:
        return f"No CTFs found for the upcoming {days} days."

    header = f"# Upcoming CTFs (next {days} days):"
    return header + "\n" + "\n".join(format_event(e) for e in events)


def chunk_message(message: str, limit: int = MAX_MESSAGE_LENGTH) -> list[str]:
    """Split a message on line boundaries so each chunk fits Discord's limit.

    A single line longer than ``limit`` is hard-split rather than dropped.
    """
    if len(message) <= limit:
        return [message]

    chunks: list[str] = []
    current = ""
    for line in message.split("\n"):
        while len(line) > limit:
            if current:
                chunks.append(current)
                current = ""
            chunks.append(line[:limit])
            line = line[limit:]

        candidate = f"{current}\n{line}" if current else line
        if len(candidate) > limit:
            chunks.append(current)
            current = line
        else:
            current = candidate

    if current:
        chunks.append(current)
    return chunks

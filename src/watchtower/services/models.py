"""Domain objects parsed out of the CTFtime API."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass


def parse_timestamp(raw: str) -> dt.datetime:
    """Parse a CTFtime ISO-8601 timestamp into an aware UTC-anchored datetime."""
    parsed = dt.datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.UTC)
    return parsed


@dataclass(frozen=True, slots=True)
class CTFEvent:
    """A single upcoming CTF."""

    id: int
    title: str
    url: str
    start: dt.datetime
    finish: dt.datetime

    @classmethod
    def from_api(cls, payload: dict) -> CTFEvent:
        """Build an event from a raw API dict.

        Raises:
            KeyError / ValueError: when the payload is missing or has malformed
            timing fields. Callers are expected to skip those entries.
        """
        return cls(
            id=int(payload.get("id", 0)),
            title=payload.get("title") or "Unknown Event",
            url=payload.get("url") or payload.get("ctftime_url") or "",
            start=parse_timestamp(payload["start"]),
            finish=parse_timestamp(payload["finish"]),
        )

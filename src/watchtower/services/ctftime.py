"""Async client for the public CTFtime events API."""

from __future__ import annotations

import datetime as dt
import logging

import aiohttp

from .models import CTFEvent

log = logging.getLogger(__name__)

API_URL = "https://ctftime.org/api/v1/events/"

# CTFtime rejects requests that do not identify themselves.
USER_AGENT = "CCT-Watchtower/1.0 (+https://github.com/cyber-club)"


class CTFTimeError(RuntimeError):
    """Raised when CTFtime returns an unusable response."""


class CTFTimeClient:
    """Fetches upcoming events. Owns a single reusable HTTP session."""

    def __init__(
        self,
        *,
        session: aiohttp.ClientSession | None = None,
        timeout_seconds: float = 15.0,
        limit: int = 100,
    ) -> None:
        self._session = session
        self._owns_session = session is None
        self._timeout = aiohttp.ClientTimeout(total=timeout_seconds)
        self._limit = limit

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                timeout=self._timeout,
                headers={"User-Agent": USER_AGENT},
            )
            self._owns_session = True
        return self._session

    async def close(self) -> None:
        if self._owns_session and self._session is not None and not self._session.closed:
            await self._session.close()

    async def upcoming(self, *, days: int = 7, now: dt.datetime | None = None) -> list[CTFEvent]:
        """Return events *starting* within the next ``days`` days, soonest first."""
        now = now or dt.datetime.now(dt.UTC)
        window_end = now + dt.timedelta(days=days)

        params = {
            "limit": self._limit,
            "start": int(now.timestamp()),
            "finish": int(window_end.timestamp()),
        }

        session = await self._get_session()
        async with session.get(API_URL, params=params) as resp:
            if resp.status != 200:
                raise CTFTimeError(f"CTFtime returned HTTP {resp.status}")
            payload = await resp.json(content_type=None)

        if not isinstance(payload, list):
            raise CTFTimeError("CTFtime returned an unexpected payload shape")

        events: list[CTFEvent] = []
        for raw in payload:
            try:
                event = CTFEvent.from_api(raw)
            except (KeyError, TypeError, ValueError) as exc:
                log.warning("Skipping unparseable event %r: %s", raw.get("title"), exc)
                continue
            # The API window is inclusive of in-progress events; we only want
            # ones that have not started yet.
            if now <= event.start <= window_end:
                events.append(event)

        events.sort(key=lambda e: e.start)
        return events

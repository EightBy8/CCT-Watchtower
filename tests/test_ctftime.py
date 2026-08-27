import datetime as dt

import pytest

from watchtower.services.ctftime import CTFTimeClient, CTFTimeError

UTC = dt.UTC
NOW = dt.datetime(2026, 3, 1, tzinfo=UTC)


class FakeResponse:
    def __init__(self, status, payload):
        self.status = status
        self._payload = payload

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def json(self, content_type=None):
        return self._payload


class FakeSession:
    def __init__(self, status=200, payload=None):
        self._response = FakeResponse(status, payload)
        self.closed = False
        self.last_params = None

    def get(self, url, params=None):
        self.last_params = params
        return self._response


def iso(days_from_now: float) -> str:
    return (NOW + dt.timedelta(days=days_from_now)).strftime("%Y-%m-%dT%H:%M:%S+00:00")


def event(title, start_days, finish_days):
    return {
        "id": 1,
        "title": title,
        "url": "https://x",
        "start": iso(start_days),
        "finish": iso(finish_days),
    }


async def test_events_outside_the_window_are_dropped():
    session = FakeSession(payload=[event("soon", 2, 3), event("later", 30, 31)])
    client = CTFTimeClient(session=session)

    events = await client.upcoming(days=7, now=NOW)

    assert [e.title for e in events] == ["soon"]


async def test_already_started_events_are_dropped():
    session = FakeSession(payload=[event("in progress", -1, 2)])
    client = CTFTimeClient(session=session)
    assert await client.upcoming(days=7, now=NOW) == []


async def test_events_are_sorted_by_start_time():
    session = FakeSession(payload=[event("second", 5, 6), event("first", 1, 2)])
    client = CTFTimeClient(session=session)

    events = await client.upcoming(days=7, now=NOW)

    assert [e.title for e in events] == ["first", "second"]


async def test_malformed_events_are_skipped_not_fatal():
    session = FakeSession(payload=[{"title": "broken"}, event("good", 1, 2)])
    client = CTFTimeClient(session=session)

    events = await client.upcoming(days=7, now=NOW)

    assert [e.title for e in events] == ["good"]


async def test_non_200_raises():
    client = CTFTimeClient(session=FakeSession(status=503, payload=[]))
    with pytest.raises(CTFTimeError, match="503"):
        await client.upcoming(now=NOW)


async def test_unexpected_payload_shape_raises():
    client = CTFTimeClient(session=FakeSession(payload={"error": "nope"}))
    with pytest.raises(CTFTimeError):
        await client.upcoming(now=NOW)


async def test_the_window_is_pushed_into_the_query():
    session = FakeSession(payload=[])
    client = CTFTimeClient(session=session)

    await client.upcoming(days=7, now=NOW)

    assert session.last_params["start"] == int(NOW.timestamp())
    assert session.last_params["finish"] == int((NOW + dt.timedelta(days=7)).timestamp())

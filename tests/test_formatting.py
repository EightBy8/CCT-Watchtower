import datetime as dt

from watchtower.services.formatting import chunk_message, format_events
from watchtower.services.models import CTFEvent, parse_timestamp

UTC = dt.UTC


def make_event(title="Example CTF", start_hour=12) -> CTFEvent:
    return CTFEvent(
        id=1,
        title=title,
        url="https://example.com/ctf",
        start=dt.datetime(2026, 3, 4, start_hour, 0, tzinfo=UTC),
        finish=dt.datetime(2026, 3, 6, start_hour, 0, tzinfo=UTC),
    )


def test_empty_list_reports_no_events():
    assert format_events([], days=7) == "No CTFs found for the upcoming 7 days."


def test_lookahead_days_is_reflected_in_the_header():
    assert "next 14 days" in format_events([make_event()], days=14)


def test_event_is_rendered_in_eastern_time():
    body = format_events([make_event(start_hour=17)])
    # 17:00 UTC on 2026-03-04 is 12:00 PM EST.
    assert "Mar 04 2026, 12:00 PM EST" in body


def test_url_is_wrapped_to_suppress_the_link_preview():
    assert "<https://example.com/ctf>" in format_events([make_event()])


def test_short_message_is_not_chunked():
    assert chunk_message("hello", limit=10) == ["hello"]


def test_chunks_split_on_line_boundaries_and_respect_the_limit():
    message = "\n".join(f"line {i}" for i in range(50))
    chunks = chunk_message(message, limit=40)
    assert all(len(chunk) <= 40 for chunk in chunks)
    assert "".join(chunks).replace("\n", "") == message.replace("\n", "")


def test_a_single_overlong_line_is_hard_split_not_dropped():
    chunks = chunk_message("x" * 25, limit=10)
    assert chunks == ["x" * 10, "x" * 10, "x" * 5]


def test_parse_timestamp_handles_the_z_suffix():
    assert parse_timestamp("2026-03-04T12:00:00Z") == dt.datetime(2026, 3, 4, 12, 0, tzinfo=UTC)

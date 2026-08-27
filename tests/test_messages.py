import inspect

from watchtower.ui import messages


def string_constants() -> dict[str, str]:
    return {
        name: value
        for name, value in vars(messages).items()
        if name.isupper() and isinstance(value, str)
    }


def test_no_message_contains_an_emoji():
    """Guards the decision to drop emoji from command output."""
    offenders = {name: value for name, value in string_constants().items() if not value.isascii()}
    assert not offenders, f"non-ASCII characters found in: {sorted(offenders)}"


def test_every_string_constant_is_non_empty():
    assert all(value.strip() for value in string_constants().values())


def test_messages_module_holds_no_discord_imports():
    """Strings stay presentation-free so they remain trivially testable."""
    source = inspect.getsource(messages)
    assert "import discord" not in source


def test_plural_switches_on_one():
    assert messages.plural(1, "event") == "1 event"
    assert messages.plural(2, "event") == "2 events"
    assert messages.plural(0, "event") == "0 events"


def test_plural_accepts_an_irregular_form():
    assert messages.plural(2, "entry", "entries") == "2 entries"


def test_events_reads_naturally_at_zero():
    assert messages.events(0) == "no events"
    assert messages.events(1) == "1 event"
    assert messages.events(5) == "5 events"


def test_days_is_pluralised():
    assert messages.days(1) == "1 day"
    assert messages.days(7) == "7 days"


def test_weekday_names_match_datetime_weekday_indices():
    # datetime.weekday() is Monday=0 .. Sunday=6.
    assert messages.weekday_name(0) == "Monday"
    assert messages.weekday_name(2) == "Wednesday"
    assert messages.weekday_name(6) == "Sunday"


def test_weekday_name_wraps_rather_than_raising():
    assert messages.weekday_name(7) == "Monday"

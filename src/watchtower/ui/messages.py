"""Every user-facing string the bot sends.

Nothing outside this module should contain prose destined for Discord. Keeping
it all here makes wording reviewable in one diff, keeps tone consistent, and
leaves a single seam to translate through if the bot ever needs more than one
language.

Strings use ``str.format`` placeholders; the small helpers below cover the
grammar that cannot be expressed as a constant.
"""

from __future__ import annotations

# --------------------------------------------------------------------------- #
# Embed titles
# --------------------------------------------------------------------------- #

TITLE_CHANNEL_UPDATED = "Channel updated"
TITLE_PING_UPDATED = "Ping role updated"
TITLE_ANNOUNCEMENT_POSTED = "Announcement posted"
TITLE_SERVER_CONFIG = "Server configuration"
TITLE_UPCOMING_CTFS = "Upcoming CTFs"

TITLE_MISSING_PERMISSIONS = "Missing permissions"
TITLE_CANNOT_POST = "Cannot post there"
TITLE_NOT_CONFIGURED = "Not configured"
TITLE_CTFTIME_UNAVAILABLE = "CTFtime unavailable"
TITLE_UNEXPECTED_ERROR = "Unexpected error"

# --------------------------------------------------------------------------- #
# Command results
# --------------------------------------------------------------------------- #

CHANNEL_SET = "Weekly CTF announcements will be posted in {channel}."
PING_ROLE_SET = "CTF announcements will mention {role}."
PING_ROLE_CLEARED = "CTF announcements will no longer mention anyone."
ANNOUNCEMENT_POSTED = "Posted {events} to {channel}."

# --------------------------------------------------------------------------- #
# Failures the user can act on
# --------------------------------------------------------------------------- #

NEEDS_ADMINISTRATOR = "You need the Administrator permission to use this command."
CANNOT_POST_IN_CHANNEL = (
    "I need both View Channel and Send Messages in {channel} before I can post there."
)
NO_CHANNEL_CONFIGURED = "No posting channel is set for this server. Run /set_channel first."
CHANNEL_NO_LONGER_EXISTS = (
    "The configured channel (ID {channel_id}) no longer exists in this server. "
    "Run /set_channel to pick a new one."
)
CHANNEL_NOT_MESSAGEABLE = "{channel} cannot receive messages. Run /set_channel to pick another."

# --------------------------------------------------------------------------- #
# Failures the user cannot act on
# --------------------------------------------------------------------------- #

CTFTIME_UNREACHABLE = "Could not reach CTFtime. Try again in a few minutes."
UNEXPECTED_ERROR = "Something went wrong. Check the bot logs for details."

# --------------------------------------------------------------------------- #
# Configuration display
# --------------------------------------------------------------------------- #

FIELD_CHANNEL = "Channel"
FIELD_PING_ROLE = "Ping role"
FIELD_SCHEDULE = "Schedule"
FIELD_LOOKAHEAD = "Lookahead"

VALUE_NOT_SET = "Not set"
VALUE_NO_PING = "No one is pinged"
VALUE_SCHEDULE = "Every {weekday} at {hour:02d}:{minute:02d} Eastern"
VALUE_LOOKAHEAD = "{days}"

# --------------------------------------------------------------------------- #
# The CTF roundup
# --------------------------------------------------------------------------- #

ROUNDUP_DESCRIPTION = "Competitions starting in the next {days}."
ROUNDUP_EMPTY = "No competitions are starting in the next {days}."

#: ``{relative}`` is a Discord timestamp, so this line re-renders itself as the
#: event approaches instead of going stale.
ROUNDUP_EVENT_STARTS = "Starts {relative}"
ROUNDUP_EVENT_LINK = "[Event page]({url})"
ROUNDUP_FOOTER_PAGED = "Page {page} of {total}"

WEEKDAY_NAMES = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def plural(count: int, singular: str, plural_form: str | None = None) -> str:
    """Return ``count`` with a correctly pluralised noun, e.g. ``"1 event"``."""
    if plural_form is None:
        plural_form = f"{singular}s"
    return f"{count} {singular if count == 1 else plural_form}"


def events(count: int) -> str:
    """``"no events"`` / ``"1 event"`` / ``"5 events"``."""
    return "no events" if count == 0 else plural(count, "event")


def days(count: int) -> str:
    """``"1 day"`` / ``"7 days"``."""
    return plural(count, "day")


def weekday_name(weekday: int) -> str:
    """Map a ``datetime.weekday()`` index to its English name."""
    return WEEKDAY_NAMES[weekday % 7]

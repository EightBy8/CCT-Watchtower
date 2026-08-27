import datetime as dt

import discord
import pytest

from watchtower.config import Settings
from watchtower.services.announcer import Announcer, AnnouncerError, can_post_in
from watchtower.services.ctftime import CTFTimeError
from watchtower.storage import GuildConfigStore
from watchtower.ui import messages

UTC = dt.UTC


class FakeChannel(discord.abc.Messageable):
    """Minimal messageable stand-in that records what was sent."""

    def __init__(self, channel_id=100, *, can_post=True):
        self.id = channel_id
        self.mention = f"<#{channel_id}>"
        self._can_post = can_post
        self.sent: list[dict] = []

    async def _get_channel(self):
        return self

    def permissions_for(self, _member):
        return discord.Permissions(view_channel=self._can_post, send_messages=self._can_post)

    async def send(self, content=None, embeds=None, allowed_mentions=None, **_kwargs):
        self.sent.append(
            {"content": content, "embeds": embeds or [], "allowed_mentions": allowed_mentions}
        )

    def __str__(self):
        return "fake-channel"


class FakeRole:
    def __init__(self, role_id=200):
        self.id = role_id
        self.mention = f"<@&{role_id}>"
        self.name = "ctf-players"


class FakeGuild:
    def __init__(self, channels=(), roles=()):
        self.id = 1
        self.name = "Test Guild"
        self.me = object()
        self._channels = {c.id: c for c in channels}
        self._roles = {r.id: r for r in roles}

    def get_channel(self, channel_id):
        return self._channels.get(channel_id)

    def get_role(self, role_id):
        return self._roles.get(role_id)


class FakeClient:
    """Returns ``events``, or raises ``raises`` if one is given."""

    def __init__(self, events=(), raises=None):
        self._events = list(events)
        self._raises = raises

    async def upcoming(self, days=7, now=None):
        if self._raises:
            raise self._raises
        return self._events


def make_settings(**overrides) -> Settings:
    base = dict(
        token="t",
        guild_id=None,
        default_channel_id=None,
        default_ping_role_id=None,
        data_dir="data",
        lookahead_days=7,
        post_weekday=2,
        post_hour=12,
        post_minute=0,
        log_level="INFO",
    )
    return Settings(**{**base, **overrides})


def make_announcer(tmp_path, settings=None, client=None):
    store = GuildConfigStore(tmp_path / "watchtower.db")
    store.load()
    announcer = Announcer(
        settings=settings or make_settings(),
        store=store,
        client=client or FakeClient(),
    )
    return announcer, store


# --------------------------------------------------------------------------- #
# Destination resolution
# --------------------------------------------------------------------------- #


def test_can_post_in_requires_both_permissions():
    assert can_post_in(FakeChannel(), object())
    assert not can_post_in(FakeChannel(can_post=False), object())


async def test_unconfigured_guild_raises_a_helpful_error(tmp_path):
    announcer, _ = make_announcer(tmp_path)
    with pytest.raises(AnnouncerError, match="/set_channel"):
        announcer.resolve_channel(FakeGuild())


async def test_deleted_channel_raises(tmp_path):
    announcer, store = make_announcer(tmp_path)
    await store.update(1, channel_id=100)
    with pytest.raises(AnnouncerError, match="no longer exists"):
        announcer.resolve_channel(FakeGuild())


async def test_missing_send_permission_raises(tmp_path):
    announcer, store = make_announcer(tmp_path)
    await store.update(1, channel_id=100)
    with pytest.raises(AnnouncerError, match="Send Messages"):
        announcer.resolve_channel(FakeGuild(channels=[FakeChannel(can_post=False)]))


async def test_announcer_errors_carry_a_title_for_the_embed(tmp_path):
    announcer, _ = make_announcer(tmp_path)
    with pytest.raises(AnnouncerError) as caught:
        announcer.resolve_channel(FakeGuild())
    assert caught.value.title == messages.TITLE_NOT_CONFIGURED


async def test_stored_channel_wins_over_the_env_default(tmp_path):
    stored, default = FakeChannel(100), FakeChannel(999)
    announcer, store = make_announcer(tmp_path, make_settings(default_channel_id=999))
    await store.update(1, channel_id=100)
    assert announcer.resolve_channel(FakeGuild(channels=[stored, default])) is stored


# --------------------------------------------------------------------------- #
# Posting
# --------------------------------------------------------------------------- #


async def test_the_roundup_is_sent_as_an_embed_not_text(tmp_path):
    channel = FakeChannel()
    announcer, store = make_announcer(tmp_path)
    await store.update(1, channel_id=100)

    await announcer.post_to_guild(FakeGuild(channels=[channel]))

    sent = channel.sent[0]
    assert sent["embeds"], "expected at least one embed"
    assert sent["content"] is None


async def test_the_role_is_pinged_from_content_since_embeds_cannot(tmp_path):
    channel, role = FakeChannel(), FakeRole()
    announcer, store = make_announcer(tmp_path)
    await store.update(1, channel_id=100, ping_role_id=200, ping_role_configured=True)

    await announcer.post_to_guild(FakeGuild(channels=[channel], roles=[role]))

    sent = channel.sent[0]
    assert sent["content"] == "<@&200>"
    assert sent["allowed_mentions"].everyone is False
    assert sent["allowed_mentions"].roles == [role]


async def test_no_role_configured_means_no_mentions_allowed(tmp_path):
    channel = FakeChannel()
    announcer, store = make_announcer(tmp_path)
    await store.update(1, channel_id=100, ping_role_id=None, ping_role_configured=True)

    await announcer.post_to_guild(FakeGuild(channels=[channel]))

    assert channel.sent[0]["content"] is None
    assert channel.sent[0]["allowed_mentions"].roles is False


async def test_a_deleted_ping_role_is_skipped_not_fatal(tmp_path):
    channel = FakeChannel()
    announcer, store = make_announcer(tmp_path)
    await store.update(1, channel_id=100, ping_role_id=404, ping_role_configured=True)

    await announcer.post_to_guild(FakeGuild(channels=[channel]))

    assert len(channel.sent) == 1


async def test_post_returns_the_count_and_the_channel_mention(tmp_path):
    channel = FakeChannel()
    announcer, store = make_announcer(tmp_path)
    await store.update(1, channel_id=100)

    count, mention = await announcer.post_to_guild(FakeGuild(channels=[channel]))

    assert (count, mention) == (0, "<#100>")


# --------------------------------------------------------------------------- #
# announce(): the shared entry point for /fetch and the scheduler
# --------------------------------------------------------------------------- #


async def test_announce_reports_success(tmp_path):
    channel = FakeChannel()
    announcer, store = make_announcer(tmp_path)
    await store.update(1, channel_id=100)

    result = await announcer.announce(FakeGuild(channels=[channel]))

    assert result.ok
    assert result.channel_mention == "<#100>"
    assert result.failure is None


async def test_announce_turns_a_config_problem_into_a_fixable_failure(tmp_path):
    announcer, _ = make_announcer(tmp_path)

    result = await announcer.announce(FakeGuild())

    assert not result.ok
    assert result.failure.user_fixable is True
    assert result.failure.title == messages.TITLE_NOT_CONFIGURED


async def test_announce_turns_a_ctftime_outage_into_an_unfixable_failure(tmp_path):
    channel = FakeChannel()
    announcer, store = make_announcer(tmp_path, client=FakeClient(raises=CTFTimeError("HTTP 503")))
    await store.update(1, channel_id=100)

    result = await announcer.announce(FakeGuild(channels=[channel]))

    assert not result.ok
    assert result.failure.user_fixable is False
    assert result.failure.message == messages.CTFTIME_UNREACHABLE
    # The upstream error text must not leak to users.
    assert "503" not in result.failure.message


async def test_announce_does_not_leak_unexpected_exceptions(tmp_path):
    """A bug in our own code should still surface, not be swallowed."""
    channel = FakeChannel()
    announcer, store = make_announcer(tmp_path, client=FakeClient(raises=ValueError("boom")))
    await store.update(1, channel_id=100)

    with pytest.raises(ValueError, match="boom"):
        await announcer.announce(FakeGuild(channels=[channel]))

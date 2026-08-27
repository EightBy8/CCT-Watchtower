import datetime as dt

import discord
import pytest

from watchtower.config import Settings
from watchtower.services.announcer import Announcer, AnnouncerError
from watchtower.storage import GuildConfigStore

UTC = dt.UTC


class FakeChannel(discord.abc.Messageable):
    """Minimal messageable stand-in that records what was sent."""

    def __init__(self, channel_id=100, *, can_post=True):
        self.id = channel_id
        self.mention = f"<#{channel_id}>"
        self._can_post = can_post
        self.sent: list[tuple[str, discord.AllowedMentions]] = []

    async def _get_channel(self):
        return self

    def permissions_for(self, _member):
        return discord.Permissions(view_channel=self._can_post, send_messages=self._can_post)

    async def send(self, content, allowed_mentions=None, **_kwargs):
        self.sent.append((content, allowed_mentions))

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
    def __init__(self, events=()):
        self._events = list(events)

    async def upcoming(self, days=7, now=None):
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


def make_announcer(tmp_path, settings=None) -> tuple[Announcer, GuildConfigStore]:
    store = GuildConfigStore(tmp_path / "watchtower.db")
    store.load()
    announcer = Announcer(
        settings=settings or make_settings(),
        store=store,
        client=FakeClient(),
    )
    return announcer, store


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
    channel = FakeChannel(can_post=False)
    announcer, store = make_announcer(tmp_path)
    await store.update(1, channel_id=100)
    with pytest.raises(AnnouncerError, match="lack permission"):
        announcer.resolve_channel(FakeGuild(channels=[channel]))


async def test_stored_channel_wins_over_the_env_default(tmp_path):
    stored, default = FakeChannel(100), FakeChannel(999)
    announcer, store = make_announcer(tmp_path, make_settings(default_channel_id=999))
    await store.update(1, channel_id=100)
    assert announcer.resolve_channel(FakeGuild(channels=[stored, default])) is stored


async def test_posting_prepends_the_role_and_restricts_mentions(tmp_path):
    channel, role = FakeChannel(), FakeRole()
    announcer, store = make_announcer(tmp_path)
    await store.update(1, channel_id=100, ping_role_id=200, ping_role_configured=True)

    count = await announcer.post_to_guild(FakeGuild(channels=[channel], roles=[role]))

    body, allowed = channel.sent[0]
    assert count == 0
    assert body.startswith("<@&200>\n")
    assert allowed.everyone is False and allowed.roles == [role]


async def test_no_role_configured_means_no_mentions_allowed(tmp_path):
    channel = FakeChannel()
    announcer, store = make_announcer(tmp_path)
    await store.update(1, channel_id=100, ping_role_id=None, ping_role_configured=True)

    await announcer.post_to_guild(FakeGuild(channels=[channel]))

    body, allowed = channel.sent[0]
    assert not body.startswith("<@&")
    assert allowed.roles is False


async def test_a_deleted_ping_role_is_skipped_not_fatal(tmp_path):
    channel = FakeChannel()
    announcer, store = make_announcer(tmp_path)
    await store.update(1, channel_id=100, ping_role_id=404, ping_role_configured=True)

    await announcer.post_to_guild(FakeGuild(channels=[channel]))

    assert len(channel.sent) == 1

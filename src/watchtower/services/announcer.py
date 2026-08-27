"""Resolves a guild's destination and posts the CTF roundup there.

:meth:`Announcer.announce` is the single entry point used by both the weekly
scheduler and the ``/fetch`` command. It turns every expected failure into an
:class:`AnnouncementFailure` so neither caller has to repeat the same
try/except and neither can drift from the other's wording.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import discord

from ..config import Settings
from ..storage import GuildConfigStore
from ..ui import embeds, messages
from .ctftime import CTFTimeClient, CTFTimeError

log = logging.getLogger(__name__)


class AnnouncerError(RuntimeError):
    """A guild cannot be announced to, for a reason its admins can fix.

    The message is safe to show to users verbatim.
    """

    def __init__(self, message: str, *, title: str) -> None:
        super().__init__(message)
        self.title = title


@dataclass(frozen=True, slots=True)
class AnnouncementFailure:
    """Why an announcement did not happen, ready to render."""

    title: str
    message: str
    #: Whether an admin can resolve this themselves, which decides whether it
    #: is shown as a warning or an error.
    user_fixable: bool


@dataclass(frozen=True, slots=True)
class AnnouncementResult:
    """The outcome of one guild's announcement attempt."""

    guild_id: int
    event_count: int = 0
    channel_mention: str | None = None
    failure: AnnouncementFailure | None = None

    @property
    def ok(self) -> bool:
        return self.failure is None


def can_post_in(channel: discord.abc.GuildChannel, me: discord.Member) -> bool:
    """Whether the bot may both see and speak in ``channel``.

    Shared so ``/set_channel`` rejects exactly what the announcer would later
    refuse, instead of the two checks drifting apart.
    """
    permissions = channel.permissions_for(me)
    return permissions.view_channel and permissions.send_messages


class Announcer:
    """Glue between the CTFtime client, stored settings, and Discord."""

    def __init__(
        self,
        *,
        settings: Settings,
        store: GuildConfigStore,
        client: CTFTimeClient,
    ) -> None:
        self._settings = settings
        self._store = store
        self._client = client

    def resolve_channel(self, guild: discord.Guild) -> discord.abc.Messageable:
        config = self._store.get(guild.id)
        channel_id = config.effective_channel_id(self._settings.default_channel_id)
        if channel_id is None:
            raise AnnouncerError(
                messages.NO_CHANNEL_CONFIGURED,
                title=messages.TITLE_NOT_CONFIGURED,
            )

        channel = guild.get_channel(channel_id)
        if channel is None:
            raise AnnouncerError(
                messages.CHANNEL_NO_LONGER_EXISTS.format(channel_id=channel_id),
                title=messages.TITLE_NOT_CONFIGURED,
            )
        if not isinstance(channel, discord.abc.Messageable):
            raise AnnouncerError(
                messages.CHANNEL_NOT_MESSAGEABLE.format(channel=channel.mention),
                title=messages.TITLE_CANNOT_POST,
            )
        if not can_post_in(channel, guild.me):
            raise AnnouncerError(
                messages.CANNOT_POST_IN_CHANNEL.format(channel=channel.mention),
                title=messages.TITLE_CANNOT_POST,
            )

        return channel

    def resolve_role(self, guild: discord.Guild) -> discord.Role | None:
        config = self._store.get(guild.id)
        role_id = config.effective_ping_role_id(self._settings.default_ping_role_id)
        if role_id is None:
            return None

        role = guild.get_role(role_id)
        if role is None:
            log.warning("Ping role %s not found in guild %s", role_id, guild.id)
        return role

    async def post_to_guild(self, guild: discord.Guild) -> tuple[int, str]:
        """Post the roundup for one guild.

        Returns the event count and the destination channel's mention. Raises
        :class:`AnnouncerError` for anything an admin can fix; prefer
        :meth:`announce` unless you want the exceptions.
        """
        channel = self.resolve_channel(guild)

        events = await self._client.upcoming(days=self._settings.lookahead_days)
        pages = embeds.roundup(events, days=self._settings.lookahead_days)

        role = self.resolve_role(guild)
        allowed = discord.AllowedMentions(
            everyone=False,
            users=False,
            roles=[role] if role else False,
        )

        # A role can only be pinged from message content, not from an embed.
        content = role.mention if role else None
        for batch_start in range(0, len(pages), embeds.MAX_EMBEDS_PER_MESSAGE):
            batch = pages[batch_start : batch_start + embeds.MAX_EMBEDS_PER_MESSAGE]
            await channel.send(
                content=content if batch_start == 0 else None,
                embeds=batch,
                allowed_mentions=allowed,
            )

        log.info("Posted %d event(s) to #%s in guild %s", len(events), channel, guild.id)
        return len(events), getattr(channel, "mention", str(channel))

    async def announce(self, guild: discord.Guild) -> AnnouncementResult:
        """Post the roundup, converting expected failures into a result.

        Never raises for a reason a caller would want to handle -- both the
        scheduler and ``/fetch`` go through here.
        """
        try:
            count, channel_mention = await self.post_to_guild(guild)
        except AnnouncerError as exc:
            log.warning("Skipping guild %s (%s): %s", guild.name, guild.id, exc)
            return AnnouncementResult(
                guild_id=guild.id,
                failure=AnnouncementFailure(
                    title=exc.title,
                    message=str(exc),
                    user_fixable=True,
                ),
            )
        except CTFTimeError as exc:
            log.error("CTFtime unavailable for guild %s: %s", guild.id, exc)
            return AnnouncementResult(
                guild_id=guild.id,
                failure=AnnouncementFailure(
                    title=messages.TITLE_CTFTIME_UNAVAILABLE,
                    message=messages.CTFTIME_UNREACHABLE,
                    user_fixable=False,
                ),
            )
        except discord.HTTPException as exc:
            log.error("Discord rejected the post for guild %s: %s", guild.id, exc)
            return AnnouncementResult(
                guild_id=guild.id,
                failure=AnnouncementFailure(
                    title=messages.TITLE_UNEXPECTED_ERROR,
                    message=messages.UNEXPECTED_ERROR,
                    user_fixable=False,
                ),
            )

        return AnnouncementResult(
            guild_id=guild.id,
            event_count=count,
            channel_mention=channel_mention,
        )

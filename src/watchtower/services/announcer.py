"""Resolves a guild's destination and posts the CTF roundup there."""

from __future__ import annotations

import logging

import discord

from ..config import Settings
from ..storage import GuildConfigStore
from .ctftime import CTFTimeClient
from .formatting import chunk_message, format_events

log = logging.getLogger(__name__)


class AnnouncerError(RuntimeError):
    """Raised when a guild cannot be announced to, with a user-safe message."""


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
            raise AnnouncerError("No posting channel is configured. Run `/set_channel` first.")

        channel = guild.get_channel(channel_id)
        if channel is None:
            raise AnnouncerError(
                f"Configured channel `{channel_id}` no longer exists in this server."
            )
        if not isinstance(channel, discord.abc.Messageable):
            raise AnnouncerError(f"Channel {channel.mention} cannot receive messages.")

        permissions = channel.permissions_for(guild.me)
        if not (permissions.view_channel and permissions.send_messages):
            raise AnnouncerError(f"I lack permission to post in {channel.mention}.")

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

    async def post_to_guild(self, guild: discord.Guild) -> int:
        """Post the roundup for one guild. Returns the number of events posted."""
        channel = self.resolve_channel(guild)

        events = await self._client.upcoming(days=self._settings.lookahead_days)
        body = format_events(events, days=self._settings.lookahead_days)

        role = self.resolve_role(guild)
        if role is not None:
            body = f"{role.mention}\n{body}"

        allowed = discord.AllowedMentions(
            everyone=False,
            users=False,
            roles=[role] if role else False,
        )
        for chunk in chunk_message(body):
            await channel.send(chunk, allowed_mentions=allowed)

        log.info("Posted %d event(s) to #%s in guild %s", len(events), channel, guild.id)
        return len(events)

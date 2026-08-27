"""Slash commands for configuring and triggering CTF announcements."""

from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

from ..bot import Watchtower
from ..services.announcer import AnnouncementResult, can_post_in
from ..ui import embeds, messages

log = logging.getLogger(__name__)


def _result_embed(result: AnnouncementResult) -> discord.Embed:
    """Render an announcement outcome, warning if the user can fix it."""
    if result.ok:
        return embeds.success(
            messages.ANNOUNCEMENT_POSTED.format(
                events=messages.events(result.event_count),
                channel=result.channel_mention,
            ),
            title=messages.TITLE_ANNOUNCEMENT_POSTED,
        )

    failure = result.failure
    build = embeds.warning if failure.user_fixable else embeds.error
    return build(failure.message, title=failure.title)


class CTFCog(commands.Cog):
    """Administrator-only configuration and an on-demand fetch."""

    def __init__(self, bot: Watchtower) -> None:
        self.bot = bot

    async def cog_app_command_error(
        self,
        interaction: discord.Interaction,
        error: app_commands.AppCommandError,
    ) -> None:
        if isinstance(error, app_commands.MissingPermissions):
            embed = embeds.warning(
                messages.NEEDS_ADMINISTRATOR,
                title=messages.TITLE_MISSING_PERMISSIONS,
            )
        else:
            log.exception("Unhandled error in /%s", interaction.command, exc_info=error)
            embed = embeds.error(
                messages.UNEXPECTED_ERROR,
                title=messages.TITLE_UNEXPECTED_ERROR,
            )

        await _respond(interaction, embed)

    @app_commands.command(
        name="set_channel",
        description="Set the channel where weekly CTFs will be posted",
    )
    @app_commands.describe(channel="Text channel to post the weekly roundup in")
    @app_commands.guild_only()
    @app_commands.checks.has_permissions(administrator=True)
    async def set_channel(
        self,
        interaction: discord.Interaction,
        channel: discord.TextChannel,
    ) -> None:
        assert interaction.guild is not None  # guaranteed by guild_only

        if not can_post_in(channel, interaction.guild.me):
            await _respond(
                interaction,
                embeds.warning(
                    messages.CANNOT_POST_IN_CHANNEL.format(channel=channel.mention),
                    title=messages.TITLE_CANNOT_POST,
                ),
            )
            return

        await self.bot.store.update(interaction.guild.id, channel_id=channel.id)
        log.info(
            "Guild %s: channel set to #%s (%s)", interaction.guild.id, channel.name, channel.id
        )
        await _respond(
            interaction,
            embeds.success(
                messages.CHANNEL_SET.format(channel=channel.mention),
                title=messages.TITLE_CHANNEL_UPDATED,
            ),
        )

    @app_commands.command(
        name="set_ping",
        description="Set the role to ping when CTFs are posted",
    )
    @app_commands.describe(role="Role to mention; leave empty to ping no one")
    @app_commands.guild_only()
    @app_commands.checks.has_permissions(administrator=True)
    async def set_ping(
        self,
        interaction: discord.Interaction,
        role: discord.Role | None = None,
    ) -> None:
        assert interaction.guild is not None

        await self.bot.store.update(
            interaction.guild.id,
            ping_role_id=role.id if role else None,
            ping_role_configured=True,
        )

        if role:
            log.info("Guild %s: ping role set to %s (%s)", interaction.guild.id, role.name, role.id)
            description = messages.PING_ROLE_SET.format(role=role.mention)
        else:
            log.info("Guild %s: ping role cleared", interaction.guild.id)
            description = messages.PING_ROLE_CLEARED

        await _respond(
            interaction,
            embeds.success(description, title=messages.TITLE_PING_UPDATED),
        )

    @app_commands.command(
        name="fetch",
        description="Post the upcoming CTF roundup right now",
    )
    @app_commands.guild_only()
    @app_commands.checks.has_permissions(administrator=True)
    async def fetch(self, interaction: discord.Interaction) -> None:
        assert interaction.guild is not None

        # Fetching hits the network, which can exceed the 3s interaction deadline.
        await interaction.response.defer(ephemeral=True, thinking=True)
        result = await self.bot.announcer.announce(interaction.guild)
        await _respond(interaction, _result_embed(result))

    @app_commands.command(
        name="config",
        description="Show this server's current Watchtower settings",
    )
    @app_commands.guild_only()
    @app_commands.checks.has_permissions(administrator=True)
    async def config(self, interaction: discord.Interaction) -> None:
        assert interaction.guild is not None

        settings = self.bot.settings
        stored = self.bot.store.get(interaction.guild.id)

        channel_id = stored.effective_channel_id(settings.default_channel_id)
        role_id = stored.effective_ping_role_id(settings.default_ping_role_id)

        channel = interaction.guild.get_channel(channel_id) if channel_id else None
        role = interaction.guild.get_role(role_id) if role_id else None

        embed = embeds.info(title=messages.TITLE_SERVER_CONFIG)
        embed.add_field(
            name=messages.FIELD_CHANNEL,
            value=channel.mention if channel else messages.VALUE_NOT_SET,
            inline=False,
        )
        embed.add_field(
            name=messages.FIELD_PING_ROLE,
            value=role.mention if role else messages.VALUE_NO_PING,
            inline=False,
        )
        embed.add_field(
            name=messages.FIELD_SCHEDULE,
            value=messages.VALUE_SCHEDULE.format(
                weekday=messages.weekday_name(settings.post_weekday),
                hour=settings.post_hour,
                minute=settings.post_minute,
            ),
            inline=False,
        )
        embed.add_field(
            name=messages.FIELD_LOOKAHEAD,
            value=messages.VALUE_LOOKAHEAD.format(days=messages.days(settings.lookahead_days)),
            inline=False,
        )

        await _respond(interaction, embed)


async def _respond(interaction: discord.Interaction, embed: discord.Embed) -> None:
    """Reply privately, whether or not the interaction was already deferred."""
    if interaction.response.is_done():
        await interaction.followup.send(
            embed=embed,
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )
    else:
        await interaction.response.send_message(
            embed=embed,
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )


async def setup(bot: Watchtower) -> None:
    await bot.add_cog(CTFCog(bot))

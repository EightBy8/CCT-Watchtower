"""Slash commands for configuring and triggering CTF announcements."""

from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

from ..bot import Watchtower
from ..services.announcer import AnnouncerError
from ..services.ctftime import CTFTimeError

log = logging.getLogger(__name__)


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
            message = "You need the **Administrator** permission to use this."
        else:
            log.exception("Unhandled error in /%s", interaction.command, exc_info=error)
            message = "Something went wrong. Check the bot logs for details."

        await _respond(interaction, message)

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

        permissions = channel.permissions_for(interaction.guild.me)
        if not (permissions.view_channel and permissions.send_messages):
            await interaction.response.send_message(
                f"⚠️ I cannot post in {channel.mention}. Grant me "
                "**View Channel** and **Send Messages** there first.",
                ephemeral=True,
            )
            return

        await self.bot.store.update(interaction.guild.id, channel_id=channel.id)
        await interaction.response.send_message(f"✅ Channel set to {channel.mention}")
        log.info(
            "Guild %s: channel set to #%s (%s)", interaction.guild.id, channel.name, channel.id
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
            await interaction.response.send_message(
                f"✅ Ping role set to {role.mention}",
                allowed_mentions=discord.AllowedMentions.none(),
            )
            log.info("Guild %s: ping role set to %s (%s)", interaction.guild.id, role.name, role.id)
        else:
            await interaction.response.send_message("✅ Ping role cleared. No one will be pinged.")
            log.info("Guild %s: ping role cleared", interaction.guild.id)

    @app_commands.command(
        name="fetch",
        description="Post the CTFs happening in the next 7 days right now",
    )
    @app_commands.guild_only()
    @app_commands.checks.has_permissions(administrator=True)
    async def fetch(self, interaction: discord.Interaction) -> None:
        assert interaction.guild is not None

        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            count = await self.bot.announcer.post_to_guild(interaction.guild)
        except AnnouncerError as exc:
            await interaction.followup.send(f"⚠️ {exc}", ephemeral=True)
            return
        except (CTFTimeError, discord.HTTPException) as exc:
            log.error("Fetch failed for guild %s: %s", interaction.guild.id, exc)
            await interaction.followup.send(
                "⚠️ Could not reach CTFtime right now. Try again shortly.",
                ephemeral=True,
            )
            return

        await interaction.followup.send(f"✅ Posted {count} event(s).", ephemeral=True)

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

        lines = [
            f"**Channel:** {channel.mention if channel else '_not set_'}",
            f"**Ping role:** {role.mention if role else '_none_'}",
            f"**Schedule:** weekly, {_weekday_name(settings.post_weekday)} "
            f"at {settings.post_hour:02d}:{settings.post_minute:02d} ET",
            f"**Lookahead:** {settings.lookahead_days} days",
        ]
        await interaction.response.send_message(
            "\n".join(lines),
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )


def _weekday_name(weekday: int) -> str:
    names = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
    return names[weekday % 7]


async def _respond(interaction: discord.Interaction, message: str) -> None:
    """Reply whether or not the interaction has already been acknowledged."""
    if interaction.response.is_done():
        await interaction.followup.send(message, ephemeral=True)
    else:
        await interaction.response.send_message(message, ephemeral=True)


async def setup(bot: Watchtower) -> None:
    await bot.add_cog(CTFCog(bot))

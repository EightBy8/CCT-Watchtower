"""Weekly announcement loop."""

from __future__ import annotations

import asyncio
import datetime as dt
import logging

import discord
from discord.ext import commands, tasks

from ..bot import Watchtower
from ..config import EASTERN
from ..health import heartbeat_path, write_heartbeat
from ..services.announcer import AnnouncerError
from ..services.ctftime import CTFTimeError

log = logging.getLogger(__name__)


class SchedulerCog(commands.Cog):
    """Fires once a day at the configured local time, acts on the target day.

    Anchoring to a wall-clock time rather than sleeping for a fixed 7 days
    keeps the post at the same local hour across daylight-saving changes and
    stops the schedule drifting after restarts.
    """

    def __init__(self, bot: Watchtower) -> None:
        self.bot = bot
        settings = bot.settings
        self.daily_check.change_interval(
            time=dt.time(
                hour=settings.post_hour,
                minute=settings.post_minute,
                tzinfo=EASTERN,
            )
        )
        self.daily_check.start()
        self.heartbeat.start()

    async def cog_unload(self) -> None:
        self.daily_check.cancel()
        self.heartbeat.cancel()

    @tasks.loop(seconds=60)
    async def heartbeat(self) -> None:
        """Touch the liveness file the container healthcheck reads."""
        path = heartbeat_path(self.bot.settings.data_dir)
        try:
            await asyncio.to_thread(write_heartbeat, path)
        except OSError as exc:
            log.warning("Could not write heartbeat to %s: %s", path, exc)

    @heartbeat.before_loop
    async def before_heartbeat(self) -> None:
        await self.bot.wait_until_ready()

    @tasks.loop(time=dt.time(hour=12, minute=0, tzinfo=EASTERN))
    async def daily_check(self) -> None:
        today = dt.datetime.now(EASTERN)
        if today.weekday() != self.bot.settings.post_weekday:
            log.debug("Not the scheduled weekday; skipping")
            return
        await self.announce_all()

    @daily_check.before_loop
    async def before_daily_check(self) -> None:
        await self.bot.wait_until_ready()
        log.info("Scheduler armed; next check at %s", self.daily_check.next_iteration)

    async def announce_all(self) -> None:
        """Post the roundup to every guild that has it enabled."""
        posted = 0
        for guild in self.bot.guilds:
            if not self.bot.store.get(guild.id).enabled:
                continue
            try:
                await self.bot.announcer.post_to_guild(guild)
                posted += 1
            except AnnouncerError as exc:
                log.warning("Skipping guild %s (%s): %s", guild.name, guild.id, exc)
            except (CTFTimeError, discord.HTTPException) as exc:
                log.error("Failed to post to guild %s (%s): %s", guild.name, guild.id, exc)

        log.info("Weekly announcement complete: %d/%d guild(s)", posted, len(self.bot.guilds))


async def setup(bot: Watchtower) -> None:
    await bot.add_cog(SchedulerCog(bot))

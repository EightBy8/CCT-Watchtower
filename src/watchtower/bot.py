"""The Discord client: wires services together and loads cogs."""

from __future__ import annotations

import logging
from pathlib import Path

import discord
from discord.ext import commands

from .config import Settings
from .services.announcer import Announcer
from .services.ctftime import CTFTimeClient
from .storage import GuildConfigStore

log = logging.getLogger(__name__)

EXTENSIONS = (
    "watchtower.cogs.ctf",
    "watchtower.cogs.scheduler",
)


class Watchtower(commands.Bot):
    """Bot subclass that owns the store, the API client, and the announcer."""

    def __init__(self, settings: Settings) -> None:
        # Message content is not needed: everything is slash commands. The
        # prefix only exists because commands.Bot requires one.
        super().__init__(command_prefix="?", intents=discord.Intents.default())

        self.settings = settings
        self.store = GuildConfigStore(Path(settings.data_dir) / "watchtower.db")
        self.ctftime = CTFTimeClient()
        self.announcer = Announcer(
            settings=settings,
            store=self.store,
            client=self.ctftime,
        )

    async def setup_hook(self) -> None:
        self.store.load()

        for extension in EXTENSIONS:
            await self.load_extension(extension)
            log.debug("Loaded extension %s", extension)

        if self.settings.guild_id:
            guild = discord.Object(id=self.settings.guild_id)
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
            log.info("Synced commands to guild %s", self.settings.guild_id)
        else:
            await self.tree.sync()
            log.info("Synced commands globally (propagation can take up to an hour)")

    async def on_ready(self) -> None:
        log.info("Logged in as %s in %d guild(s)", self.user, len(self.guilds))

    async def close(self) -> None:
        await self.ctftime.close()
        await super().close()
        self.store.close()

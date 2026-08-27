"""Entry point: ``python -m watchtower``."""

from __future__ import annotations

import logging
import sys

import discord

from .bot import Watchtower
from .config import ConfigError, Settings
from .logging_setup import setup_logging

log = logging.getLogger(__name__)


def main() -> int:
    try:
        settings = Settings.from_env()
    except ConfigError as exc:
        setup_logging()
        log.critical("%s", exc)
        return 2

    setup_logging(settings.log_level)

    bot = Watchtower(settings)
    try:
        # discord.py installs its own handler unless told otherwise.
        bot.run(settings.token, log_handler=None)
    except discord.LoginFailure:
        log.critical("Discord rejected DISCORD_TOKEN. Check the value and try again.")
        return 1
    except KeyboardInterrupt:
        log.info("Shutting down.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

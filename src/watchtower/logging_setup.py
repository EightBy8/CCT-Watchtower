"""Colourised stdlib logging, shared by the bot and discord.py itself."""

from __future__ import annotations

import logging
import sys

from colorama import Fore, Style
from colorama import init as colorama_init

_LEVEL_COLOURS = {
    logging.DEBUG: Fore.MAGENTA,
    logging.INFO: Fore.CYAN,
    logging.WARNING: Fore.YELLOW,
    logging.ERROR: Fore.RED,
    logging.CRITICAL: Fore.RED + Style.BRIGHT,
}


#: discord.py startup warnings that do not apply to a slash-command-only,
#: text-only bot. The message-content one fires because commands.Bot always
#: registers a prefix handler; the voice ones because we ship no audio deps.
_IRRELEVANT_WARNINGS = (
    "Privileged message content intent is missing",
    "voice will NOT be supported",
)


class _DropIrrelevantWarnings(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        return not any(noise in message for noise in _IRRELEVANT_WARNINGS)


class ColourFormatter(logging.Formatter):
    """Formatter that tints the level name, leaving the message readable."""

    def format(self, record: logging.LogRecord) -> str:
        colour = _LEVEL_COLOURS.get(record.levelno, "")
        record.levelname = f"{colour}{record.levelname}{Style.RESET_ALL}"
        return super().format(record)


def setup_logging(level: str = "INFO") -> None:
    colorama_init(autoreset=True)

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        ColourFormatter(
            fmt="[{asctime}] [{levelname}] {name}: {message}",
            datefmt="%Y-%m-%d %H:%M:%S",
            style="{",
        )
    )

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(getattr(logging, level, logging.INFO))

    # discord.py is chatty at INFO on the gateway; keep it at WARNING.
    logging.getLogger("discord").setLevel(logging.WARNING)
    noise_filter = _DropIrrelevantWarnings()
    logging.getLogger("discord.client").addFilter(noise_filter)
    logging.getLogger("discord.ext.commands.bot").addFilter(noise_filter)

"""The bot's colour palette.

One pastel family, used for every embed the bot sends so that a message's
meaning is readable at a glance before anyone reads the text. Nothing outside
this module should hardcode a colour.
"""

from __future__ import annotations

from enum import IntEnum


class Colors(IntEnum):
    """Semantic embed colours."""

    #: An action completed. Pastel green.
    SUCCESS = 0x77DD77

    #: The action did not happen, and the user can fix it. Pastel orange.
    WARNING = 0xFFB347

    #: Something failed in a way the user cannot fix. Pastel red.
    ERROR = 0xFF6961

    #: Neutral information, including the CTF roundup itself. Pastel blue.
    INFO = 0xAEC6CF

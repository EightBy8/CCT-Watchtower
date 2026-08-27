"""Environment-backed application settings."""

from __future__ import annotations

import os
from dataclasses import dataclass
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

#: All schedule math and user-facing timestamps are rendered in this zone.
EASTERN = ZoneInfo("America/New_York")


class ConfigError(RuntimeError):
    """Raised when the environment is missing or has malformed settings."""


def _optional_int(name: str) -> int | None:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return None
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer, got {raw!r}") from exc


@dataclass(frozen=True, slots=True)
class Settings:
    """Runtime configuration resolved from the environment."""

    token: str
    guild_id: int | None
    default_channel_id: int | None
    default_ping_role_id: int | None
    data_dir: str
    lookahead_days: int
    post_weekday: int
    post_hour: int
    post_minute: int
    log_level: str

    @classmethod
    def from_env(cls) -> Settings:
        load_dotenv()

        token = os.getenv("DISCORD_TOKEN", "").strip()
        if not token:
            raise ConfigError("DISCORD_TOKEN is not set in the environment.")

        weekday = int(os.getenv("POST_WEEKDAY", "2"))
        if not 0 <= weekday <= 6:
            raise ConfigError("POST_WEEKDAY must be 0 (Monday) through 6 (Sunday).")

        return cls(
            token=token,
            guild_id=_optional_int("GUILD_ID"),
            default_channel_id=_optional_int("DEFAULT_CHANNEL_ID"),
            default_ping_role_id=_optional_int("DEFAULT_PING_ROLE_ID"),
            data_dir=os.getenv("DATA_DIR", "data"),
            lookahead_days=int(os.getenv("LOOKAHEAD_DAYS", "7")),
            post_weekday=weekday,
            post_hour=int(os.getenv("POST_HOUR", "12")),
            post_minute=int(os.getenv("POST_MINUTE", "0")),
            log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
        )

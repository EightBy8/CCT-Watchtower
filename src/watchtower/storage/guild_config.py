"""SQLite-backed store for per-guild settings.

Reads are served from an in-memory cache loaded once at startup, so the hot
path (:meth:`GuildConfigStore.get`, called for every guild on every
announcement) stays synchronous and free. Writes are rare, go through
``asyncio.to_thread`` so the event loop never blocks on disk, and update the
cache and the database together.
"""

from __future__ import annotations

import asyncio
import logging
import os
import sqlite3
from dataclasses import dataclass, fields
from pathlib import Path

from .database import connect

log = logging.getLogger(__name__)

_COLUMNS = ("channel_id", "ping_role_id", "ping_role_configured", "enabled")


@dataclass(slots=True)
class GuildConfig:
    """Overrides for one guild; unset fields fall back to the env defaults.

    ``ping_role_id`` is ambiguous on its own -- ``None`` means both "never set"
    and "explicitly cleared" -- so ``ping_role_configured`` records whether the
    guild has made a choice. Once it has, the default is no longer applied.
    """

    channel_id: int | None = None
    ping_role_id: int | None = None
    ping_role_configured: bool = False
    enabled: bool = True

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> GuildConfig:
        return cls(
            channel_id=row["channel_id"],
            ping_role_id=row["ping_role_id"],
            ping_role_configured=bool(row["ping_role_configured"]),
            enabled=bool(row["enabled"]),
        )

    def effective_channel_id(self, default: int | None) -> int | None:
        return self.channel_id if self.channel_id is not None else default

    def effective_ping_role_id(self, default: int | None) -> int | None:
        return self.ping_role_id if self.ping_role_configured else default


class GuildConfigStore:
    """Async-safe, write-through map of guild id -> :class:`GuildConfig`."""

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self._path = Path(path)
        self._configs: dict[int, GuildConfig] = {}
        self._connection: sqlite3.Connection | None = None
        self._lock = asyncio.Lock()

    @property
    def path(self) -> Path:
        return self._path

    def load(self) -> None:
        """Open the database, run migrations, and cache every row."""
        self._connection = connect(self._path)
        rows = self._connection.execute(
            f"SELECT guild_id, {', '.join(_COLUMNS)} FROM guild_config"
        ).fetchall()
        self._configs = {row["guild_id"]: GuildConfig.from_row(row) for row in rows}
        log.info("Loaded config for %d guild(s) from %s", len(self._configs), self._path)

    def close(self) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None

    def _require_connection(self) -> sqlite3.Connection:
        if self._connection is None:
            raise RuntimeError("GuildConfigStore.load() must be called before use")
        return self._connection

    def _upsert(self, guild_id: int, config: GuildConfig) -> None:
        """Write the whole row. Column names come from ``_COLUMNS``, never input."""
        assignments = ", ".join(f"{column} = excluded.{column}" for column in _COLUMNS)
        self._require_connection().execute(
            f"""
            INSERT INTO guild_config (guild_id, {", ".join(_COLUMNS)}, updated_at)
            VALUES (?, {", ".join("?" for _ in _COLUMNS)}, datetime('now'))
            ON CONFLICT(guild_id) DO UPDATE SET {assignments}, updated_at = datetime('now')
            """,
            (
                guild_id,
                config.channel_id,
                config.ping_role_id,
                int(config.ping_role_configured),
                int(config.enabled),
            ),
        )

    def get(self, guild_id: int) -> GuildConfig:
        """Return the stored config, or an all-defaults one if it is unset."""
        return self._configs.get(guild_id, GuildConfig())

    def all(self) -> dict[int, GuildConfig]:
        return dict(self._configs)

    async def update(self, guild_id: int, **changes) -> GuildConfig:
        """Apply field changes for a guild and persist them."""
        valid = {field.name for field in fields(GuildConfig)}
        unknown = set(changes) - valid
        if unknown:
            raise AttributeError(f"GuildConfig has no field(s) {sorted(unknown)}")

        async with self._lock:
            # Mutate a copy so a failed write cannot leave the cache ahead of
            # the database.
            current = self._configs.get(guild_id, GuildConfig())
            updated = GuildConfig(
                **{field.name: getattr(current, field.name) for field in fields(GuildConfig)}
            )
            for field, value in changes.items():
                setattr(updated, field, value)

            await asyncio.to_thread(self._upsert, guild_id, updated)
            self._configs[guild_id] = updated
            return updated

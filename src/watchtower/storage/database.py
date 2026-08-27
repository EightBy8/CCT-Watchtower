"""SQLite connection management and schema migrations.

One connection is opened for the process lifetime and shared. Writes happen on
a worker thread (see :class:`~watchtower.storage.guild_config.GuildConfigStore`),
so the connection is created with ``check_same_thread=False``; concurrent use is
serialised by the store's asyncio lock rather than by SQLite.
"""

from __future__ import annotations

import logging
import os
import sqlite3
from pathlib import Path

log = logging.getLogger(__name__)

#: Bump this and add a migration below whenever the schema changes.
SCHEMA_VERSION = 1

MIGRATIONS: tuple[str, ...] = (
    # v1 -- initial schema.
    """
    CREATE TABLE IF NOT EXISTS guild_config (
        guild_id             INTEGER PRIMARY KEY,
        channel_id           INTEGER,
        ping_role_id         INTEGER,
        ping_role_configured INTEGER NOT NULL DEFAULT 0,
        enabled              INTEGER NOT NULL DEFAULT 1,
        updated_at           TEXT    NOT NULL DEFAULT (datetime('now'))
    );
    """,
)


def connect(path: str | os.PathLike[str]) -> sqlite3.Connection:
    """Open (creating if needed) the database and bring its schema up to date."""
    db_path = Path(path)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(db_path, check_same_thread=False, isolation_level=None)
    connection.row_factory = sqlite3.Row

    # WAL survives an ungraceful container stop far better than the default
    # rollback journal; NORMAL is the matching durability level for WAL.
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA synchronous = NORMAL")
    connection.execute("PRAGMA foreign_keys = ON")

    migrate(connection)
    return connection


def migrate(connection: sqlite3.Connection) -> None:
    """Apply any migrations the database has not seen yet.

    ``PRAGMA user_version`` is SQLite's built-in schema-version slot, so this
    needs no bookkeeping table of its own.
    """
    current = connection.execute("PRAGMA user_version").fetchone()[0]

    if current > SCHEMA_VERSION:
        raise RuntimeError(
            f"Database schema is version {current}, but this build only knows "
            f"{SCHEMA_VERSION}. Refusing to downgrade."
        )
    if current == SCHEMA_VERSION:
        return

    for version in range(current, SCHEMA_VERSION):
        log.info("Applying database migration %d -> %d", version, version + 1)
        with connection:
            connection.executescript(MIGRATIONS[version])
            connection.execute(f"PRAGMA user_version = {version + 1}")

import sqlite3

import pytest

from watchtower.storage import SCHEMA_VERSION, connect, migrate


def test_fresh_database_is_migrated_to_the_current_version(tmp_path):
    connection = connect(tmp_path / "watchtower.db")
    assert connection.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
    connection.close()


def test_migrating_twice_is_a_no_op(tmp_path):
    connection = connect(tmp_path / "watchtower.db")
    migrate(connection)
    migrate(connection)
    assert connection.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
    connection.close()


def test_expected_columns_exist(tmp_path):
    connection = connect(tmp_path / "watchtower.db")
    columns = {row["name"] for row in connection.execute("PRAGMA table_info(guild_config)")}
    assert columns == {
        "guild_id",
        "channel_id",
        "ping_role_id",
        "ping_role_configured",
        "enabled",
        "updated_at",
    }
    connection.close()


def test_wal_mode_is_enabled(tmp_path):
    connection = connect(tmp_path / "watchtower.db")
    assert connection.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
    connection.close()


def test_a_newer_schema_is_refused_rather_than_downgraded(tmp_path):
    path = tmp_path / "watchtower.db"
    connect(path).close()

    connection = sqlite3.connect(path)
    connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 1}")
    connection.close()

    with pytest.raises(RuntimeError, match="Refusing to downgrade"):
        connect(path)

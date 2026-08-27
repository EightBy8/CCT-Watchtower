import sqlite3

import pytest

from watchtower.storage import GuildConfig, GuildConfigStore


@pytest.fixture
def store(tmp_path):
    store = GuildConfigStore(tmp_path / "watchtower.db")
    store.load()
    yield store
    store.close()


def test_unknown_guild_gets_an_all_defaults_config(store):
    assert store.get(123) == GuildConfig()


def test_using_the_store_before_load_is_an_error(tmp_path):
    with pytest.raises(RuntimeError, match="load"):
        GuildConfigStore(tmp_path / "watchtower.db")._upsert(1, GuildConfig())


async def test_update_persists_and_reloads(tmp_path):
    path = tmp_path / "watchtower.db"
    first = GuildConfigStore(path)
    first.load()
    await first.update(123, channel_id=999)
    first.close()

    second = GuildConfigStore(path)
    second.load()
    assert second.get(123).channel_id == 999
    second.close()


async def test_update_is_an_upsert_not_a_duplicate_row(store):
    await store.update(123, channel_id=1)
    await store.update(123, channel_id=2)

    assert store.get(123).channel_id == 2
    rows = store._require_connection().execute("SELECT COUNT(*) FROM guild_config").fetchone()
    assert rows[0] == 1


async def test_update_leaves_untouched_fields_alone(store):
    await store.update(123, channel_id=1, ping_role_id=2, ping_role_configured=True)
    await store.update(123, channel_id=9)

    config = store.get(123)
    assert (config.channel_id, config.ping_role_id, config.ping_role_configured) == (9, 2, True)


async def test_unknown_field_is_rejected(store):
    with pytest.raises(AttributeError, match="nope"):
        await store.update(123, nope=1)


async def test_a_rejected_field_does_not_touch_the_cache(store):
    await store.update(123, channel_id=1)
    with pytest.raises(AttributeError):
        await store.update(123, channel_id=2, nope=1)
    assert store.get(123).channel_id == 1


async def test_booleans_survive_the_integer_round_trip(tmp_path):
    path = tmp_path / "watchtower.db"
    first = GuildConfigStore(path)
    first.load()
    await first.update(1, ping_role_configured=True, enabled=False)
    first.close()

    second = GuildConfigStore(path)
    second.load()
    config = second.get(1)
    assert config.ping_role_configured is True
    assert config.enabled is False
    second.close()


async def test_default_ping_role_applies_until_the_guild_sets_one(store):
    assert store.get(1).effective_ping_role_id(555) == 555

    # Explicitly clearing the role must not fall back to the default.
    await store.update(1, ping_role_id=None, ping_role_configured=True)
    assert store.get(1).effective_ping_role_id(555) is None


async def test_all_returns_a_copy_not_the_live_cache(store):
    await store.update(1, channel_id=1)
    snapshot = store.all()
    snapshot.clear()
    assert store.get(1).channel_id == 1


async def test_large_snowflake_ids_are_not_truncated(store):
    # Discord IDs exceed 2^53; SQLite INTEGER is 64-bit, Python ints are exact.
    snowflake = 1408529701609144363
    await store.update(snowflake, channel_id=snowflake)
    assert store.get(snowflake).channel_id == snowflake


def test_the_database_file_is_created_with_its_parent_directory(tmp_path):
    path = tmp_path / "nested" / "dir" / "watchtower.db"
    store = GuildConfigStore(path)
    store.load()
    store.close()
    assert path.exists()
    assert sqlite3.connect(path).execute("PRAGMA user_version").fetchone()[0] == 1

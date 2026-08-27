import pytest

from watchtower.config import ConfigError, Settings


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in (
        "DISCORD_TOKEN",
        "GUILD_ID",
        "DEFAULT_CHANNEL_ID",
        "DEFAULT_PING_ROLE_ID",
        "DATA_DIR",
        "LOOKAHEAD_DAYS",
        "POST_WEEKDAY",
        "POST_HOUR",
        "POST_MINUTE",
        "LOG_LEVEL",
    ):
        monkeypatch.delenv(name, raising=False)
    # Stop a developer's real .env from leaking into these assertions.
    monkeypatch.setattr("watchtower.config.load_dotenv", lambda *a, **kw: False)


def test_missing_token_is_a_config_error():
    with pytest.raises(ConfigError, match="DISCORD_TOKEN"):
        Settings.from_env()


def test_defaults_are_applied(monkeypatch):
    monkeypatch.setenv("DISCORD_TOKEN", "t")
    settings = Settings.from_env()
    assert (settings.post_weekday, settings.post_hour, settings.lookahead_days) == (2, 12, 7)
    assert settings.guild_id is None


def test_blank_optional_ids_become_none(monkeypatch):
    monkeypatch.setenv("DISCORD_TOKEN", "t")
    monkeypatch.setenv("DEFAULT_CHANNEL_ID", "  ")
    assert Settings.from_env().default_channel_id is None


def test_non_numeric_id_is_a_config_error(monkeypatch):
    monkeypatch.setenv("DISCORD_TOKEN", "t")
    monkeypatch.setenv("GUILD_ID", "abc")
    with pytest.raises(ConfigError, match="GUILD_ID"):
        Settings.from_env()


def test_out_of_range_weekday_is_a_config_error(monkeypatch):
    monkeypatch.setenv("DISCORD_TOKEN", "t")
    monkeypatch.setenv("POST_WEEKDAY", "9")
    with pytest.raises(ConfigError, match="POST_WEEKDAY"):
        Settings.from_env()

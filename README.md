<p align="center">
  <img src="assets/logo-cropped.png" alt="CCT Watchtower" width="420">
</p>

# CCT Watchtower

[![CI](https://github.com/NoahH99/CCT-Watchtower/actions/workflows/ci.yml/badge.svg)](https://github.com/NoahH99/CCT-Watchtower/actions/workflows/ci.yml)

A Discord bot that posts a weekly roundup of upcoming CTF competitions, pulled
from the [CTFtime](https://ctftime.org) API. Every Wednesday at noon Eastern it
announces every CTF starting in the next seven days, optionally pinging a role.

## Commands

All commands require the **Administrator** permission and are server-only.

| Command | What it does |
| --- | --- |
| `/set_channel <channel>` | Choose where the weekly roundup is posted. |
| `/set_ping [role]` | Choose a role to mention. Omit the role to ping no one. |
| `/fetch` | Post the roundup immediately, without waiting for Wednesday. |
| `/config` | Show this server's current settings. |

Settings are stored per server in a SQLite database at `$DATA_DIR/watchtower.db`
and survive restarts.

## Quick start (Docker)

```bash
cp .env.example .env      # then fill in DISCORD_TOKEN
docker compose up -d
docker compose logs -f
```

The compose file mounts a named volume at `/data`, so server settings persist
across rebuilds. To upgrade: `docker compose up -d --build`.

## Quick start (local)

```bash
python3.14 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pip install -e .
cp .env.example .env      # then fill in DISCORD_TOKEN
python -m watchtower
```

## Configuration

Everything is set through environment variables (or a `.env` file).

| Variable | Default | Purpose |
| --- | --- | --- |
| `DISCORD_TOKEN` | *required* | Bot token from the Discord developer portal. |
| `GUILD_ID` | *unset* | Sync slash commands to one server for instant testing. Leave blank in production to register globally. |
| `DEFAULT_CHANNEL_ID` | *unset* | Fallback channel for servers that have not run `/set_channel`. |
| `DEFAULT_PING_ROLE_ID` | *unset* | Fallback ping role, applied until a server runs `/set_ping`. |
| `DATA_DIR` | `data` | Where `watchtower.db` and the heartbeat file are written. `/data` in Docker. |
| `POST_WEEKDAY` | `2` | Day to post on: 0 = Monday … 6 = Sunday. |
| `POST_HOUR` / `POST_MINUTE` | `12` / `0` | Local (Eastern) time to post at. |
| `LOOKAHEAD_DAYS` | `7` | How far ahead to look for events. |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, or `ERROR`. |

### Required bot setup

Invite the bot with the `bot` and `applications.commands` scopes, and give it
**View Channel** and **Send Messages** in the target channel. No privileged
intents are needed — the bot never reads message content.


## Development

```bash
pytest          # unit tests, no network or Discord connection needed
ruff check .    # lint
ruff format .   # format
```

CI (`.github/workflows/ci.yml`) runs on every push to `main` and every pull
request: lint and format checks, the test suite, and a Docker build whose image
is smoke-tested for a clean startup failure on a missing token, a failing
healthcheck on a cold volume, and a database that initialises on a mounted
volume as the unprivileged user.

The project targets a single Python version, **3.14**, set once as
`PYTHON_VERSION` in the workflow and pinned to the same version in the
Dockerfile.

### Storage

Settings live in SQLite. Reads are served from an in-memory cache populated at
startup, so the hot path stays synchronous; writes are rare and run on a worker
thread so the event loop never blocks on disk. The schema is versioned through
`PRAGMA user_version` -- to change it, append a statement to `MIGRATIONS` in
`storage/database.py` and bump `SCHEMA_VERSION`. Migrations run automatically on
startup, and a database newer than the running build is refused rather than
downgraded.

### Announcing

`Announcer.announce()` is the only entry point for posting a roundup, used by
both `/fetch` and the weekly scheduler. It returns an `AnnouncementResult`
rather than raising, so neither caller repeats the same error handling and the
two cannot drift apart in what they report. Failures are tagged `user_fixable`,
which is what decides whether the reply is a warning or an error.

### Scheduling

The scheduler runs a daily check at the configured time and only acts on the
target weekday. Anchoring to a wall-clock time instead of sleeping a fixed
seven days keeps the post at the same local hour across daylight-saving
changes and prevents drift after a restart.

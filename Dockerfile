# syntax=docker/dockerfile:1

FROM python:3.14-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Dependencies first so code edits do not invalidate the install layer.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir --no-deps -e .

# Run unprivileged; /data is the only path the bot needs to write.
RUN useradd --create-home --uid 10001 watchtower \
 && mkdir -p /data \
 && chown -R watchtower:watchtower /data /app
USER watchtower

ENV DATA_DIR=/data
VOLUME ["/data"]

# The bot touches /data/heartbeat every 60s; a stale file means it is wedged.
HEALTHCHECK --interval=60s --timeout=10s --start-period=60s --retries=3 \
    CMD ["python", "-m", "watchtower.health"]

CMD ["python", "-m", "watchtower"]

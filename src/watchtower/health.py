"""Heartbeat file used by the container healthcheck.

The bot touches ``$DATA_DIR/heartbeat`` on a timer. ``python -m
watchtower.health`` exits non-zero if that file is missing or stale, which is a
real liveness signal: a wedged event loop stops touching it.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

HEARTBEAT_FILENAME = "heartbeat"

#: Generous relative to the 60s write interval, to tolerate a slow tick.
MAX_AGE_SECONDS = 180.0


def heartbeat_path(data_dir: str | os.PathLike[str]) -> Path:
    return Path(data_dir) / HEARTBEAT_FILENAME


def write_heartbeat(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(str(int(time.time())), encoding="utf-8")


def is_healthy(path: Path, max_age: float = MAX_AGE_SECONDS) -> bool:
    try:
        age = time.time() - path.stat().st_mtime
    except OSError:
        return False
    return age <= max_age


def main() -> int:
    path = heartbeat_path(os.getenv("DATA_DIR", "data"))
    if is_healthy(path):
        return 0
    print(f"heartbeat missing or stale: {path}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())

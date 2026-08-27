import os
import time

from watchtower.health import heartbeat_path, is_healthy, write_heartbeat


def test_missing_heartbeat_is_unhealthy(tmp_path):
    assert not is_healthy(heartbeat_path(tmp_path))


def test_fresh_heartbeat_is_healthy(tmp_path):
    path = heartbeat_path(tmp_path)
    write_heartbeat(path)
    assert is_healthy(path)


def test_stale_heartbeat_is_unhealthy(tmp_path):
    path = heartbeat_path(tmp_path)
    write_heartbeat(path)
    old = time.time() - 3600
    os.utime(path, (old, old))
    assert not is_healthy(path)


def test_write_creates_missing_parent_directories(tmp_path):
    path = heartbeat_path(tmp_path / "nested" / "dir")
    write_heartbeat(path)
    assert path.exists()

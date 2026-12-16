"""scripts/backup.sh when stopping a service fails (no service is left down), and its warning about a damaged index.

Each test runs backup.sh against a stand-in stack (tests/fake_stack.py; its docker is tests/fake_docker.py) of three
services:
`app` (the one whose stop may fail), `web` (running) and `idle` (stopped before the backup, so it stays stopped).
A failed stop is what Docker does when a process can't exit in time, stuck writing to an NFS share: the stop fails
and the container exits some seconds later. Before the fix, backup.sh started the services again at once (Compose
skipped the dying container) and `app` stayed down.
"""

from __future__ import annotations

import subprocess
from typing import TYPE_CHECKING

import pytest
from fake_stack import BACKUP, BASH, Stack

if TYPE_CHECKING:
    from pathlib import Path


def test_a_normal_backup_starts_again_what_was_running(tmp_path: Path) -> None:
    stack = Stack(tmp_path)
    out = stack.backup(stop_wait=5)
    assert out.returncode == 0, out.stderr
    assert stack.states() == {"app": "running", "web": "running", "idle": "exited"}
    assert "stop app (running)" in stack.log()
    assert "start app (exited)" in stack.log()
    # A service that wasn't running isn't stopped for its backup, nor started after it.
    assert not [line for line in stack.log() if "idle" in line]
    assert (tmp_path / "backup" / "app--config.tar.gz").is_file()
    assert (tmp_path / "backup" / "idle--config.tar.gz").is_file()


def test_a_container_that_exits_after_its_stop_failed_is_backed_up_and_started_again(tmp_path: Path) -> None:
    stack = Stack(tmp_path, fail_stop={"app": 2})
    out = stack.backup(stop_wait=30)
    assert out.returncode == 0, out.stderr
    assert "warning: stopping app failed; waiting up to 30s for its container to exit" in out.stderr
    assert "warning: app exited after its stop failed" in out.stderr
    assert stack.states() == {"app": "running", "web": "running", "idle": "exited"}
    # Started once it had exited, not while it was still on its way down.
    assert "start app (exited)" in stack.log()
    assert "start app (dying)" not in stack.log()
    # The rest of the backup ran.
    for service in ("app", "web", "idle"):
        assert (tmp_path / "backup" / f"{service}--config.tar.gz").is_file()
    assert (tmp_path / "backup" / "SHA256SUMS").is_file()


def test_a_container_that_exits_later_still_fails_the_backup_but_is_started_again(tmp_path: Path) -> None:
    # Still running when the first wait ends (after 5 to 6 s: the shell counts whole seconds), gone during the second.
    stack = Stack(tmp_path, fail_stop={"app": 8})
    out = stack.backup(stop_wait=6)
    assert out.returncode == 1
    assert "error: app still runs 6s after its stop failed; the backup stops here" in out.stderr
    assert "Waiting up to 6s more for app to exit before starting the services again" in out.stdout
    assert stack.states() == {"app": "running", "web": "running", "idle": "exited"}
    assert "start app (exited)" in stack.log()
    assert not (tmp_path / "backup" / "SHA256SUMS").exists()


def test_a_container_that_never_exits_fails_the_backup_loudly(tmp_path: Path) -> None:
    stack = Stack(tmp_path, fail_stop={"app": 3600})
    out = stack.backup(stop_wait=1)
    assert out.returncode == 1
    assert "error: app never exited after its stop failed; it may still go down" in out.stderr
    assert "docker compose start app" in out.stderr
    assert stack.states() == {"app": "dying", "web": "running", "idle": "exited"}


def test_a_service_that_doesnt_start_again_fails_the_backup_and_is_named(tmp_path: Path) -> None:
    stack = Stack(tmp_path, fail_start=("app",))
    out = stack.backup(stop_wait=5)
    assert out.returncode == 1
    assert "error: not running again after the backup: app (start them: docker compose start app)" in out.stderr
    assert stack.states()["web"] == "running"


def test_a_moved_aside_search_index_is_warned_about_and_the_backup_goes_on(tmp_path: Path) -> None:
    stack = Stack(tmp_path)
    data = tmp_path / "app-data"
    # Only a folder at the top of the mount counts: not the live index, nor one further down.
    for name in ("data.ms.broken-1700000000", "data.ms", "logs/data.ms.broken-2"):
        (data / name).mkdir(parents=True)
    stack.set(mounts={"idle": {"/config": str(data)}})
    out = stack.backup(stop_wait=5)
    assert out.returncode == 0, out.stderr
    warnings = [line for line in out.stderr.splitlines() if line.startswith("warning:")]
    assert len(warnings) == 1, out.stderr
    assert "warning: idle has /config/data.ms.broken-1700000000, a search index moved aside" in warnings[0]
    assert (tmp_path / "backup" / "SHA256SUMS").is_file()


@pytest.mark.parametrize("value", ["soon", "-1", "1.5"])
def test_a_bad_stop_wait_fails_before_anything_stops(tmp_path: Path, value: str) -> None:
    stack = Stack(tmp_path)
    out = subprocess.run(  # noqa: S603 # fixed argv, no shell
        [BASH, str(BACKUP), str(tmp_path / "backup")],
        env={**stack.env, "BACKUP_STOP_WAIT": value},
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert out.returncode == 1
    assert f"BACKUP_STOP_WAIT must be a number of seconds, not '{value}'" in out.stderr
    assert stack.log() == []

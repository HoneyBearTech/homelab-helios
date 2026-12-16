"""A stand-in stack for the tests of scripts/backup.sh and scripts/scheduled-backup.sh: no Docker, no network.

`docker`, `df` and busybox's `stat` are tests/fake_docker.py, tests/fake_df.py and tests/fake_stat.py, first on PATH;
they share one state file.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

TESTS = Path(__file__).parent
BACKUP = TESTS.parent / "scripts" / "backup.sh"
BASH = shutil.which("bash") or "/bin/bash"
GB = 1024 * 1024  # in KiB, as df and du count


class Stack:
    """The fake stack's state file, and backup.sh run against it."""

    def __init__(self, tmp_path: Path, fail_stop: dict[str, float] | None = None, fail_start: tuple = ()) -> None:
        self.tmp = tmp_path
        self.file = tmp_path / "state.json"
        self.file.write_text(
            json.dumps(
                {
                    "services": {"app": {"state": "running"}, "web": {"state": "running"}, "idle": {"state": "exited"}},
                    "fail_stop": fail_stop or {},
                    "fail_start": list(fail_start),
                    "fail_run": None,
                    "mounts": {},
                    "exclude": {},
                    "disks": {"/": {"source": "/dev/fake", "free": 100 * GB}},
                    "df_output": None,
                    "log": [],
                }
            ),
            encoding="utf-8",
        )
        self.bin = tmp_path / "bin"
        self.bin.mkdir()
        for name in ("docker", "df", "stat"):
            # -I -S: they need only the standard library, and start faster without the rest.
            self.stand_in(name, f'exec "{sys.executable}" -I -S "{TESTS / f"fake_{name}.py"}" "$@"')
        (tmp_path / "empty.env").touch()
        self.env = {
            "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}",
            "HOME": "/nonexistent",
            "FAKE_DOCKER_STATE": str(self.file),
            # Never a real pull agent's lock, never the checkout's real settings.
            "HOMELAB_PULL_STATE_DIR": str(tmp_path / "homelab-pull"),
            "COMPOSE_ENV_FILES": str(tmp_path / "empty.env"),
        }

    def stand_in(self, name: str, script: str) -> None:
        """Put a shell script first on PATH as `name`."""
        path = self.bin / name
        path.write_text(f"#!/bin/sh\n{script}\n", encoding="utf-8")
        path.chmod(0o755)

    def backup(self, stop_wait: int = 5, dest: str = "backup", **env: str) -> subprocess.CompletedProcess[str]:
        # S603: fixed argv, no shell.
        return subprocess.run(  # noqa: S603
            [BASH, str(BACKUP), str(self.tmp / dest)],
            env={**self.env, "BACKUP_STOP_WAIT": str(stop_wait), **env},
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )

    def states(self) -> dict[str, str]:
        """Each service's state now: a dying container whose time has come has exited (as in fake_docker.py)."""
        now = time.time()
        return {
            service: "exited" if container["state"] == "dying" and now >= container["exits_at"] else container["state"]
            for service, container in self.load()["services"].items()
        }

    def load(self) -> dict:
        return json.loads(self.file.read_text(encoding="utf-8"))

    def set(self, **changes: object) -> None:
        self.file.write_text(json.dumps({**self.load(), **changes}), encoding="utf-8")

    def log(self) -> list[str]:
        return self.load()["log"]

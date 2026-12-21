"""scripts/backup.sh and scripts/scheduled-backup.sh refuse a backup that won't fit before anything stops.

Against the stand-in stack of tests/fake_stack.py. The free space is what the tests say (tests/fake_df.py); sizes are
in KiB, as in df and du. Off the host, `rsync`, `age` and `curl` are stand-ins that record how they were called.
"""

from __future__ import annotations

import shlex
import subprocess
from pathlib import Path

import pytest
from fake_stack import BASH, GB, Stack

SCHEDULED = Path(__file__).parent.parent / "scripts" / "scheduled-backup.sh"
RECIPIENT = "age1" + "q" * 58
OLDER, NEWER = "20260101-010000", "20260102-010000"
MIB = 1024  # in KiB
# Uncompressed sizes (bytes) as in a SIZES file; the largest is 5 MiB.
SIZES = "# service\tbytes before compression\napp\t1048576\nweb\t5242880\nidle\t9\n"
LARGEST = 5 * MIB


def disk_use(folder: Path) -> int:
    # S603, S607: fixed command on the test's own folder, no shell.
    out = subprocess.run(["du", "-sk", str(folder)], capture_output=True, text=True, check=True)  # noqa: S603, S607
    return int(out.stdout.split()[0])


def earlier(stack: Stack, name: str = OLDER, kib: int = 3 * MIB, sizes: str | None = SIZES) -> int:
    """Put an earlier finished backup in backups/; return its size on the disk."""
    folder = stack.tmp / "backups" / name
    folder.mkdir(parents=True)
    (folder / "app--config.tar.gz").write_bytes(b"x" * kib * 1024)
    if sizes is not None:
        (folder / "SIZES").write_text(sizes, encoding="utf-8")
    (folder / "SHA256SUMS").touch()
    return disk_use(folder)


def free(stack: Stack, kib: int, **more: int) -> None:
    stack.set(disks={"/": {"source": "/dev/fake", "free": kib, **more}})


def data(stack: Stack, files: dict[str, int], service: str = "app") -> Path:
    """Give a service's /config these files (path: size in KiB)."""
    folder = stack.tmp / f"{service}-data"
    for name, kib in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x" * kib * 1024)
    stack.set(mounts={**stack.load()["mounts"], service: {"/config": str(folder)}})
    return folder


def run(stack: Stack, min_free: int = 1, **env: str) -> subprocess.CompletedProcess[str]:
    return stack.backup(dest=f"backups/{NEWER}", BACKUP_MIN_FREE_GB=str(min_free), **env)


def assert_refused(stack: Stack, out: subprocess.CompletedProcess[str], what: str = "the backup") -> None:
    assert out.returncode == 1, out.stderr
    assert f"error: not enough room for {what} on the disk that holds {stack.tmp}" in out.stderr
    assert "BACKUP_MIN_FREE_GB" in out.stderr
    assert "nothing was stopped" in out.stderr
    assert stack.log() == []
    assert not (stack.tmp / "backups" / NEWER).exists()


def assert_limit(stack: Stack, need: int, *, measured: bool) -> None:
    """Assert that 1 KiB too little is refused, exactly enough is not, and whether the data had to be measured."""
    free(stack, need - 1)
    assert_refused(stack, run(stack))
    free(stack, need)
    out = run(stack)
    assert ("Measuring the data to back up" in out.stdout) is measured
    assert out.returncode == 0, out.stderr
    assert (stack.tmp / "backups" / NEWER / "SHA256SUMS").is_file()


# What the estimate is made of.


def test_needs_the_last_backups_size_and_its_largest_service_and_the_margin(tmp_path: Path) -> None:
    stack = Stack(tmp_path)
    finished = earlier(stack)
    assert_limit(stack, finished + LARGEST + GB, measured=False)


def test_the_message_gives_the_room_needed_and_the_room_free(tmp_path: Path) -> None:
    stack = Stack(tmp_path)
    earlier(stack)
    free(stack, 3 * GB // 2)
    out = run(stack, min_free=2)
    assert_refused(stack, out)
    assert f"holds {tmp_path}/backups: it needs 2.1 GB free (2 GB of that must stay free:" in out.stderr
    assert "and has 1.5 GB; nothing was stopped" in out.stderr


def test_only_the_newest_finished_backup_counts(tmp_path: Path) -> None:
    stack = Stack(tmp_path)
    earlier(stack, "20250101-010000", kib=9 * MIB)
    finished = earlier(stack)
    # Newer, but cut off before its SHA256SUMS, and a folder that isn't a backup's.
    for name, size in (("20260101-020000", 20), ("unrelated", 30)):
        folder = tmp_path / "backups" / name
        folder.mkdir()
        (folder / "app--config.tar").write_bytes(b"x" * size * 1024 * 1024)
    (tmp_path / "backups" / "unrelated" / "SHA256SUMS").touch()
    assert_limit(stack, finished + LARGEST + GB, measured=False)


def test_without_an_earlier_backup_the_data_is_measured(tmp_path: Path) -> None:
    stack = Stack(tmp_path)
    data(stack, {"a/library.db": 4 * MIB, "b.log": MIB}, "app")
    data(stack, {"web.db": 2 * MIB}, "web")
    # 1 KiB per entry: the mount, a/, a/library.db and b.log; the mount and web.db; idle's empty mount.
    app, web, idle = 5 * MIB + 4, 2 * MIB + 2, 1
    free(stack, (app + web + idle) + app + GB - 1)
    out = run(stack)
    assert_refused(stack, out)
    assert "Measuring the data to back up" in out.stdout
    # Not even the folder for backups is made.
    assert not (tmp_path / "backups").exists()
    free(stack, (app + web + idle) + app + GB)
    out = run(stack)
    assert out.returncode == 0, out.stderr


@pytest.mark.parametrize(
    "sizes",
    [
        None,
        "",
        "# only a header\n",
        "app\t08\n",
        "app\t-5\n",
        "app 5\n",
        "app\t5\nweb\t$(touch x)\n",
        "app\t99999999999999999999\n",
    ],
)
def test_without_usable_sizes_only_the_largest_service_is_measured(tmp_path: Path, sizes: str | None) -> None:
    stack = Stack(tmp_path)
    finished = earlier(stack, sizes=sizes)
    data(stack, {"library.db": 7 * MIB}, "app")
    data(stack, {"web.db": 2 * MIB}, "web")
    assert_limit(stack, finished + (7 * MIB + 2) + GB, measured=True)


def test_measuring_leaves_out_what_the_backup_leaves_out(tmp_path: Path) -> None:
    stack = Stack(tmp_path)
    # A nested mount, whose own name has pattern characters, and an excluded path; neither counts for /config.
    folder = data(stack, {"db": MIB, "artwork/big": 40 * MIB, "ca[ch]e*/tmp": 3 * MIB, "cache/kept": MIB})
    stack.set(
        mounts={"app": {"/config": str(folder), "/config/ca[ch]e*": str(folder / "ca[ch]e*")}},
        exclude={"app": "/config/artwork"},
    )
    # /config: itself, db, cache/ and cache/kept. The nested mount, backed up on its own: itself and tmp.
    app = (2 * MIB + 4) + (3 * MIB + 2)
    assert_limit(stack, (app + 2) + app + GB, measured=True)  # web's and idle's empty mounts


def test_measuring_leaves_out_every_path_of_a_list(tmp_path: Path) -> None:
    stack = Stack(tmp_path)
    folder = data(stack, {"db": MIB, "artwork/big": 40 * MIB, "logs/old": 9 * MIB, "logs-kept": MIB})
    # As Compose joins a label written over several lines.
    stack.set(mounts={"app": {"/config": str(folder)}}, exclude={"app": "/config/artwork, /config/logs"})
    app = 2 * MIB + 3  # /config itself, db and logs-kept
    assert_limit(stack, (app + 2) + app + GB, measured=True)


def test_a_file_that_vanishes_while_measuring_doesnt_matter(tmp_path: Path) -> None:
    stack = Stack(tmp_path)
    data(stack, {"a": MIB, "vanished": MIB, "z": MIB})
    app = 2 * MIB + 3
    assert_limit(stack, (app + 2) + app + GB, measured=True)


@pytest.mark.parametrize("program", ["sh", "test"])
def test_docker_failing_while_measuring_fails_the_backup(tmp_path: Path, program: str) -> None:
    stack = Stack(tmp_path)
    stack.set(fail_run=program)
    out = run(stack)
    assert out.returncode == 1
    assert "error: couldn't measure app /config; nothing was stopped" in out.stderr
    assert stack.log() == []
    assert not (tmp_path / "backups").exists()


def test_a_backup_records_each_services_size_before_compression(tmp_path: Path) -> None:
    stack = Stack(tmp_path)
    stack.set(mounts={"app": {"/config": None, "/data": None}})
    out = run(stack)
    assert out.returncode == 0, out.stderr
    backup = tmp_path / "backups" / NEWER
    # Each of the stand-in's archives is 11 bytes; app has two.
    assert (backup / "SIZES").read_text(encoding="utf-8").splitlines()[1:] == ["app\t22", "web\t11", "idle\t11"]
    assert " SIZES\n" in (backup / "SHA256SUMS").read_text(encoding="utf-8")
    # And the next one reads it.
    out = stack.backup(dest="backups/20260103-010000")
    assert out.returncode == 0, out.stderr
    assert "Measuring" not in out.stdout


# What df says.


@pytest.mark.parametrize(
    "output",
    [
        "",
        "Filesystem 1024-blocks Used Available Capacity Mounted on",
        "header\n/dev/fake 10 5 - 50% /",
        "header\n/dev/fake 10 5 lots 50% /",
        "header\n/dev/fake 10 5 99999999999999999999 50% /",
    ],
)
def test_unreadable_free_space_fails_the_backup(tmp_path: Path, output: str) -> None:
    stack = Stack(tmp_path)
    stack.set(df_output=output)
    out = run(stack)
    assert out.returncode == 1
    assert "error: couldn't read from df how much is free on the disk that holds" in out.stderr
    assert stack.log() == []
    assert not (tmp_path / "backups").exists()


@pytest.mark.parametrize(("available", "fits"), [(2 * GB, True), (GB, False), (-5, False)])
def test_names_with_spaces_in_dfs_output_are_read(tmp_path: Path, available: int, *, fits: bool) -> None:
    stack = Stack(tmp_path)
    stack.set(df_output=f"header\n//nas/my share 2 9999999 5 {available} 50% /mnt/my disk 1")
    out = run(stack)
    assert (out.returncode == 0) is fits, out.stderr


# The setting.


def test_20_gb_stay_free_by_default(tmp_path: Path) -> None:
    stack = Stack(tmp_path)
    need = earlier(stack) + LARGEST + 20 * GB
    free(stack, need - 1)
    assert_refused(stack, stack.backup(dest=f"backups/{NEWER}"))
    free(stack, need)
    assert stack.backup(dest=f"backups/{NEWER}").returncode == 0


def test_the_margin_can_be_0(tmp_path: Path) -> None:
    stack = Stack(tmp_path)
    free(stack, earlier(stack) + LARGEST)
    assert run(stack, min_free=0).returncode == 0


BAD = ["lots", "-1", "1.5", "08", "1000000", "99999999999999999999"]


@pytest.mark.parametrize("value", BAD)
def test_a_bad_margin_fails_before_anything_stops(tmp_path: Path, value: str) -> None:
    stack = Stack(tmp_path)
    out = stack.backup(BACKUP_MIN_FREE_GB=value)
    assert out.returncode == 1
    assert f"BACKUP_MIN_FREE_GB must be a whole number from 0 to 999999, not '{value}'" in out.stderr
    assert stack.log() == []
    assert not (tmp_path / "backup").exists()


# The scheduled backup, with its copy off the host.


class Scheduled(Stack):
    """The stand-in stack, with scheduled-backup.sh's settings and what it calls."""

    def __init__(self, tmp_path: Path) -> None:
        super().__init__(tmp_path)
        self.seal = tmp_path / "seal"
        self.seal.mkdir()
        self.calls_file = tmp_path / "calls"
        self.calls_file.touch()
        record = f'echo "$(basename "$0") $*" >>{shlex.quote(str(self.calls_file))}'
        self.stand_in("curl", record)
        self.stand_in("rsync", record)
        self.stand_in("age", f'{record}\nwhile [ "$1" != -o ]; do shift; done\ncat >"$2"')
        self.settings = {
            "BACKUP_DIR": str(tmp_path / "backups"),
            # So any run that gets as far as deleting old backups deletes the earlier one.
            "BACKUP_KEEP": "1",
            "BACKUP_REMOTE": "nowhere:/backups",
            "BACKUP_AGE_RECIPIENT": RECIPIENT,
            "BACKUP_PING_URL": "https://monitor.invalid/push",
            "BACKUP_MIN_FREE_GB": "1",
        }

    def run(self, **settings: str | None) -> subprocess.CompletedProcess[str]:
        """Run scheduled-backup.sh with these changes to backup.env (None leaves a setting out)."""
        chosen = {**self.settings, **settings}
        env_file = self.tmp / "backup.env"
        lines = [f"{key}={value}\n" for key, value in chosen.items() if value is not None]
        env_file.write_text("".join(lines), encoding="utf-8")
        # S603: fixed argv, no shell.
        return subprocess.run(  # noqa: S603
            [BASH, str(SCHEDULED)],
            env={**self.env, "BACKUP_ENV_FILE": str(env_file), "TMPDIR": str(self.seal)},
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )

    def calls(self, program: str) -> list[str]:
        lines = self.calls_file.read_text(encoding="utf-8").splitlines()
        return [line for line in lines if line.startswith(f"{program} ")]

    def backups(self) -> list[str]:
        return sorted(path.name for path in (self.tmp / "backups").glob("*"))

    def assert_pinged(self, status: str) -> None:
        pings = self.calls("curl")
        assert len(pings) == 1, pings
        assert f"status={status}" in pings[0]

    def assert_refused(self, out: subprocess.CompletedProcess[str], what: str = "the backup") -> None:
        assert_refused(self, out, what)
        self.assert_pinged("down")
        assert self.backups() == [OLDER]
        assert not self.calls("rsync")
        assert not list(self.seal.iterdir())

    def assert_done(self, out: subprocess.CompletedProcess[str]) -> None:
        assert out.returncode == 0, out.stderr
        self.assert_pinged("up")
        assert len(self.backups()) == 1
        assert OLDER not in self.backups()
        assert not list(self.seal.iterdir())


def test_the_encrypted_copy_on_the_same_disk_is_added(tmp_path: Path) -> None:
    stack = Scheduled(tmp_path)
    finished = earlier(stack)
    # Room for the backup, and room for the copy, but not for both.
    free(stack, 2 * finished + LARGEST + GB - 1)
    stack.assert_refused(stack.run())


def test_the_encrypted_copy_on_the_same_disk_fits(tmp_path: Path) -> None:
    stack = Scheduled(tmp_path)
    finished = earlier(stack)
    free(stack, 2 * finished + LARGEST + GB)
    stack.assert_done(stack.run())
    assert len(stack.calls("age")) == 1


@pytest.mark.parametrize("short", ["backups", "seal", None])
def test_the_encrypted_copy_on_another_disk_is_checked_there(tmp_path: Path, short: str | None) -> None:
    stack = Scheduled(tmp_path)
    finished = earlier(stack)
    need = {"backups": finished + LARGEST + GB, "seal": finished + GB}
    stack.set(
        disks={
            "/": {"source": "/dev/fake", "free": need["backups"] - (short == "backups")},
            str(stack.seal): {"source": "tmpfs", "free": need["seal"] - (short == "seal")},
        }
    )
    out = stack.run()
    if short is None:
        stack.assert_done(out)
    else:
        stack.assert_refused(out, "the backup" if short == "backups" else "the encrypted copy of the backup")
        assert f"on the disk that holds {tmp_path / short}" in out.stderr


@pytest.mark.parametrize("setting", ["BACKUP_REMOTE", "BACKUP_AGE_RECIPIENT"])
def test_without_an_encrypted_copy_no_room_is_kept_for_one(tmp_path: Path, setting: str) -> None:
    stack = Scheduled(tmp_path)
    free(stack, earlier(stack) + LARGEST + GB)
    stack.assert_done(stack.run(**{setting: None}))
    assert not stack.calls("age")


def test_a_disk_that_fills_during_the_backup_stops_the_encrypted_copy(tmp_path: Path) -> None:
    stack = Scheduled(tmp_path)
    earlier(stack)
    free(stack, 100 * GB, free_later=GB)
    out = stack.run()
    assert out.returncode == 1
    assert "error: not enough room for the encrypted copy of the backup on the disk" in out.stderr
    assert "the new backup is kept in" in out.stderr
    stack.assert_pinged("down")
    assert not stack.calls("age")
    assert not stack.calls("rsync")
    assert not list(stack.seal.iterdir())
    # The new one is whole, the old one is still there, and the services run.
    assert len(stack.backups()) == 2
    assert OLDER in stack.backups()
    assert (tmp_path / "backups" / stack.backups()[1] / "SHA256SUMS").is_file()
    assert stack.states() == {"app": "running", "web": "running", "idle": "exited"}


@pytest.mark.parametrize("program", ["age", "rsync"])
def test_a_failed_copy_off_the_host_is_reported_and_leaves_no_encrypted_copy(tmp_path: Path, program: str) -> None:
    stack = Scheduled(tmp_path)
    earlier(stack)
    stack.stand_in(program, "echo 'no space left on device' >&2\nexit 7")
    out = stack.run()
    assert out.returncode == 7, out.stderr
    stack.assert_pinged("down")
    assert not list(stack.seal.iterdir())
    # Nothing is deleted: the new backup is kept beside the old one.
    assert len(stack.backups()) == 2
    assert OLDER in stack.backups()


def test_a_first_scheduled_backup_that_is_refused_leaves_no_folder(tmp_path: Path) -> None:
    stack = Scheduled(tmp_path)
    free(stack, GB)
    assert_refused(stack, stack.run())
    stack.assert_pinged("down")
    assert not (tmp_path / "backups").exists()


def test_the_scheduled_backup_leaves_20_gb_free_by_default(tmp_path: Path) -> None:
    stack = Scheduled(tmp_path)
    need = earlier(stack) + LARGEST + 20 * GB
    free(stack, need - 1)
    stack.assert_refused(stack.run(BACKUP_MIN_FREE_GB=None, BACKUP_REMOTE=None))


@pytest.mark.parametrize("value", ["", *BAD])
def test_a_bad_margin_in_backup_env_is_refused(tmp_path: Path, value: str) -> None:
    stack = Scheduled(tmp_path)
    out = stack.run(BACKUP_MIN_FREE_GB=value)
    assert out.returncode == 1
    assert f"BACKUP_MIN_FREE_GB must be a whole number from 0 to 999999, not '{value}'" in out.stderr
    assert stack.log() == []

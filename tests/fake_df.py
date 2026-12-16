"""A stand-in for `df -Pk DIR`, so no test depends on how full the machine is.

The disks are in $FAKE_DOCKER_STATE (tests/fake_stack.py) under `disks`: the folder each is mounted at, its `source`
(the name in df's first column), `free` (KiB) and, if it fills up during the backup, `free_later`, which holds once a
service has been stopped. A folder is on the disk mounted nearest above it. `df_output` replaces the whole answer.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def main(args: list[str]) -> int:
    stack = json.loads(Path(os.environ["FAKE_DOCKER_STATE"]).read_text(encoding="utf-8"))
    folder = Path(args[-1])
    if args[:-1] != ["-Pk"] or not folder.is_dir():
        print(f"df: {args}: No such file or directory", file=sys.stderr)
        return 1
    if stack["df_output"] is not None:
        print(stack["df_output"])
        return 0
    mount = max((m for m in stack["disks"] if folder.is_relative_to(m)), key=len)
    disk = stack["disks"][mount]
    stopped = any(line.startswith("stop ") for line in stack["log"])
    free = disk.get("free_later", disk["free"]) if stopped else disk["free"]
    print("Filesystem 1024-blocks Used Available Capacity Mounted on")
    print(f"{disk['source']} 999999999 1234 {free} 1% {mount}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

"""A stand-in for busybox's `stat -c '%s %F' FILE...`, which macOS's stat can't do.

A file named `vanished` is one that was deleted after find listed it.
"""

from __future__ import annotations

import stat
import sys
from pathlib import Path


def main(args: list[str]) -> int:
    option, template, *files = args
    if (option, template) != ("-c", "%s %F"):
        print(f"fake stat: unexpected arguments {args}", file=sys.stderr)
        return 2
    failed = False
    for name in files:
        path = Path(name)
        if path.name == "vanished":
            print(f"stat: can't stat '{name}': No such file or directory", file=sys.stderr)
            failed = True
            continue
        info = path.lstat()
        kind = "directory" if stat.S_ISDIR(info.st_mode) else "symbolic link"
        if stat.S_ISREG(info.st_mode):
            kind = "regular file" if info.st_size else "regular empty file"
        print(info.st_size, kind)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

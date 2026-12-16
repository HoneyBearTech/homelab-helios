# Helpers shared by backup.sh, scheduled-backup.sh, restore.sh and smoke-test.sh, which source this file; it isn't run
# on its own.
# Written for bash 3.2 and later (macOS ships 3.2).
# shellcheck shell=bash

# Reads and writes the services' data in throwaway containers; pinned like every other image (bumped by hand, see
# docs/dependencies.md).
# shellcheck disable=SC2034 # used by the scripts that source this file
busybox=busybox:1.38.0@sha256:fd7dc98638c8e305f4dc34e979f1c0fdfdcaeb0fbf8fcff77ae834b6da3d7e6e

# The Compose profiles of tools that aren't started by `docker compose up -d` (Quickstart). They're part of the stack
# all the same: backups and restores cover their data, and the smoke test starts them.
tool_profiles=tools
export COMPOSE_PROFILES=$tool_profiles

sha256() { if command -v sha256sum >/dev/null; then sha256sum "$@"; else shasum -a 256 "$@"; fi; }

# The stack's id for homelab-pull, the pull agent that deploys `main` on the server (homelab-ops). The only line that
# differs between the homelab stacks' copies of deploy_lock below.
pull_stack=helios
# How long (seconds) deploy_lock waits for a deploy in progress to finish.
deploy_lock_timeout=1800

# Keeps the pull agent from deploying while the stack's data is backed up or restored: a deploy runs
# `docker compose up -d`, which would start a service stopped for its backup (or its restore) in the middle of the
# copy. Takes the lock the agent holds for each run (`flock` on <state dir>/<stack>/lock; the agent skips its run
# while the lock is busy and tries again at its next tick), waiting up to deploy_lock_timeout for a deploy in progress,
# and keeps it on file descriptor 9 until the script exits. Does nothing where the agent has never run (no state
# directory: CI, a development machine, a host without the agent).
deploy_lock() {
  local dir=${HOMELAB_PULL_STATE_DIR:-${XDG_STATE_HOME:-$HOME/.local/state}/homelab-pull}/$pull_stack
  if [ ! -d "$dir" ]; then return 0; fi
  if ! command -v flock >/dev/null; then
    echo "error: $dir exists (the pull agent deploys here) but flock isn't installed to lock it" >&2
    return 1
  fi
  exec 9>>"$dir/lock"
  if ! flock --nonblock 9; then
    echo "Waiting for a deploy by the pull agent to finish (up to $deploy_lock_timeout s)"
    if ! flock --timeout "$deploy_lock_timeout" 9; then
      echo "error: the pull agent's deploy of $pull_stack still holds $dir/lock after $deploy_lock_timeout s;" \
        "nothing was stopped (check: journalctl --user -u homelab-pull@$pull_stack)" >&2
      return 1
    fi
  fi
}

# A service label listing container paths (comma-separated, exact) that a backup never archives and a restore never
# writes: data far too large to back up here, such as the media library, or disposable, such as a cache or logs.
# shellcheck disable=SC2034 # used by the scripts that source this file
skip_label=org.honeybeartech.helios.backup.skip

# A service label listing paths inside its data mounts (comma-separated, exact container paths) that a backup leaves
# out of the mount's archive and a restore leaves in place: data the services re-create, too large to copy every
# night, such as Plex's artwork and preview thumbnails or Kometa's downloaded assets.
# shellcheck disable=SC2034 # used by the scripts that source this file
exclude_label=org.honeybeartech.helios.backup.exclude

# The paths label $2 of container $1 lists, one per line.
label_paths() {
  docker inspect --format "{{index .Config.Labels \"$2\"}}" "$1" |
    tr ',' '\n' | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//' | grep -v '^$' || true
}

# The container paths container $1 excludes from backups (its skip_label), one per line.
skipped_mounts() { label_paths "$1" "$skip_label"; }

# The data mounts of container $1, one "<container path><TAB><volume:NAME or host path>" per line: every read-write
# volume or bind mount, except anonymous volumes (an image's own, holding nothing the stack set up), the Docker
# socket and the paths the service's skip_label excludes. These are what a backup archives and a restore replaces.
data_mounts() {
  local dest source skipped
  skipped=$(skipped_mounts "$1")
  docker inspect --format '{{range .Mounts}}{{if and .RW (or (eq .Type "volume") (eq .Type "bind"))}}'\
'{{.Destination}}{{"\t"}}{{if .Name}}volume:{{.Name}}{{else}}{{.Source}}{{end}}{{"\n"}}{{end}}{{end}}' "$1" |
    while IFS=$'\t' read -r dest source; do
      if [ -z "$dest" ] || [[ "$source" =~ ^volume:[0-9a-f]{64}$ ]]; then continue; fi
      if [[ "$dest" == *docker.sock || "$source" == *docker.sock ]]; then continue; fi
      # Paths may contain spaces (Plex's do), so the skip list is compared line by line.
      if [ -n "$skipped" ] && grep -qxF -- "$dest" <<<"$skipped"; then continue; fi
      printf '%s\t%s\n' "$dest" "$source"
    done
}

# Fails unless every path container $1's exclude_label lists is an absolute path strictly inside one of its data
# mounts, with no pattern characters or `..` (tar and find read them as patterns), so a typo can't quietly change
# what is backed up.
check_excludes() {
  local path mount mounts inside
  mounts=$(data_mounts "$1" | cut -f1)
  while IFS= read -r path; do
    inside=false
    while IFS= read -r mount; do
      if [ -n "$mount" ] && [[ "$path" == "$mount"/?* ]]; then inside=true; fi
    done <<<"$mounts"
    if ! $inside || [[ "$path" == *..* || "$path" == *[\*\?\[\\]* ]]; then
      echo "error: $exclude_label: $path isn't a plain path inside one of the service's data mounts" >&2
      return 1
    fi
  done < <(label_paths "$1" "$exclude_label")
}

# The mounts of container $1 that lie inside its mount at $2 (any other mount at a path below it), one container
# path per line. Each is backed up on its own, or skipped; a backup of $2 leaves them out, and a restore of $2
# leaves them and the directories leading to them in place.
nested_mounts() {
  local dest
  docker inspect --format '{{range .Mounts}}{{.Destination}}{{"\n"}}{{end}}' "$1" |
    while IFS= read -r dest; do
      if [ -n "$dest" ] && [[ "$dest" == "$2"/* ]]; then printf '%s\n' "$dest"; fi
    done
}

# The paths inside container $1's mount at $2 that the mount's archive leaves out and a restore of it spares, one per
# line: the mounts below it (nested_mounts) and the paths its exclude_label lists there.
left_out() {
  local path
  { nested_mounts "$1" "$2" && label_paths "$1" "$exclude_label"; } |
    while IFS= read -r path; do
      if [[ "$path" == "$2"/* ]]; then printf '%s\n' "$path"; fi
    done | sort -u
}

# Whether $2 is a directory in container $1 (a bind-mounted file isn't archived).
is_dir() { docker run --rm --network none --volumes-from "$1:ro" "$busybox" test -d "$2" </dev/null; }

# The folders at the top of container $1's mount at $2 that were moved aside as damaged search indexes
# (data.ms.broken-*), one container path per line. Nothing deletes them, and a backup would copy them.
moved_aside() {
  docker run --rm --network none --volumes-from "$1:ro" "$busybox" \
    find "$2" -mindepth 1 -maxdepth 1 -name 'data.ms.broken-*' </dev/null
}

# The bytes a tar of container $1's mount at $2 takes, without the paths left_out names: the size of every regular file,
# plus 1 KiB per entry for its header and padding. The service may be running: a file that vanishes meanwhile is only
# reported (by find or stat). Anything else that goes wrong fails rather than count as 0: find always lists the mount
# itself, so no entry at all is a failure too.
measure_mount() {
  local paths path size prune=()
  # find reads -path as a pattern, and nothing keeps pattern characters out of a nested mount's path.
  paths=$(left_out "$1" "$2" | sed 's/[][*?\\]/\\&/g') || return 1
  while IFS= read -r path; do
    if [ -n "$path" ]; then prune+=(-path "$path" -prune -o); fi
  done <<<"$paths"
  size=$(docker run --rm --network none --volumes-from "$1:ro" "$busybox" sh -c '
    find "$@" -exec stat -c "%s %F" {} + |
      awk "{ n++ } \$2 == \"regular\" { size += \$1 } END { if (!n) exit 1; printf \"%.0f\", size + n * 1024 }"' \
    measure "$2" "${prune[@]+"${prune[@]}"}" </dev/null) || return 1
  [[ $size =~ ^[1-9][0-9]{0,15}$ ]] || return 1
  printf '%s' "$size"
}

# Fails unless $1, a BACKUP_MIN_FREE_GB, is a whole number the shell can calculate with (no leading zero: it would be
# read as octal). 1 GB is 1024 MB here, as in `df -h`.
check_min_free() {
  if ! [[ $1 =~ ^(0|[1-9][0-9]{0,5})$ ]]; then
    echo "error: BACKUP_MIN_FREE_GB must be a whole number from 0 to 999999, not '$1'" >&2
    return 1
  fi
}

# The room directory $1 takes on its disk, in KiB.
disk_use() { du -sk "$1" | cut -f1; }

# Sets disk_source (the filesystem's name) and disk_free (KiB) for the disk that holds directory $1. The name and the
# mount point may contain spaces, so it looks for the numbers between them.
read_disk() {
  local out line='^(.*[^ ]) +[0-9]+ +-?[0-9]+ +(-?[0-9]{1,17}) +([0-9]+%|-) +/'
  out=$(LC_ALL=C df -Pk "$1") || out=""
  if ! [[ ${out#*$'\n'} =~ $line ]]; then
    echo "error: couldn't read from df how much is free on the disk that holds $1" >&2
    return 1
  fi
  disk_source=${BASH_REMATCH[1]}
  disk_free=${BASH_REMATCH[2]}
  # Negative when only the space reserved for root is left.
  if [ "$disk_free" -lt 0 ]; then disk_free=0; fi
}

# Fails unless the disk that holds directory $1 has room for $2 KiB and, on top, $3 GB (BACKUP_MIN_FREE_GB). $4 says
# what the room is for, $5 how things stand if there's too little.
require_space() {
  local gb=1048576 need free
  need=$(($2 + $3 * gb))
  read_disk "$1" || return 1
  if [ "$disk_free" -ge "$need" ]; then return 0; fi
  # In tenths of a GB, rounded up and down, so the two never look the same.
  need=$(((need * 10 + gb - 1) / gb))
  free=$((disk_free * 10 / gb))
  echo "error: not enough room for $4 on the disk that holds $1: it needs $((need / 10)).$((need % 10)) GB free" \
    "($3 GB of that must stay free: BACKUP_MIN_FREE_GB) and has $((free / 10)).$((free % 10)) GB; $5" >&2
  return 1
}

# The archive name for service $1's mount at $2: <service>--<container path, / as _>.tar.gz
archive_name() {
  local path=${2#/}
  printf '%s--%s.tar.gz' "$1" "${path//\//_}"
}

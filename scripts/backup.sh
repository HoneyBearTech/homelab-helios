#!/usr/bin/env bash
# Back up the stack's state: every service's data mounts (each read-write volume or directory it mounts, such as
# Plex's or Tautulli's database; never the Docker socket, and never a path the service's
# org.honeybeartech.helios.backup.skip label excludes, such as the media library) and the settings files. Paths a
# service's org.honeybeartech.helios.backup.exclude label lists inside a mount (Plex's artwork, Kometa's assets) are
# left out of that mount's archive. Each service is stopped only while its own data is copied, so its database is
# consistent, and started again before the copy is compressed; services with nothing to archive keep running.
#
#   scripts/backup.sh [DIR]      DIR defaults to backups/<date>-<time> in the checkout (gitignored)
#
# DIR gets one <service>--<path>.tar.gz per mount, the settings (.env and any <service>.env) under env/, a MANIFEST
# naming each archive's service, container path, source and image, NETWORKS with the address range of each network
# the stack uses but doesn't create (so a rebuilt host can recreate it the same), VERSION (the checkout's
# `git describe`), SIZES (each service's size before compression, which the next backup's check for room reads), and
# SHA256SUMS, all readable only by the user who ran it: the archives hold logins, tokens and private keys. Copy it
# off the host (scripts/scheduled-backup.sh does). Restore with scripts/restore.sh. It runs
# `docker compose` from the checkout, so the standard Compose variables (COMPOSE_PROJECT_NAME, COMPOSE_FILE,
# COMPOSE_ENV_FILES) select another project, as the smoke test does.
#
# A backup that won't fit on the disk is refused before anything is stopped or written. BACKUP_MIN_FREE_GB (default 20)
# is how many GB must still be free when the backup is at its largest. BACKUP_ENCRYPT_DIR, set by
# scripts/scheduled-backup.sh, is where it will make an encrypted copy of the backup: room for that is checked too.
set -euo pipefail

root=$(cd "$(dirname "$0")/.." && pwd)
# shellcheck source=scripts/lib.sh
. "$root/scripts/lib.sh"
cd "$root"
# No deploy by the pull agent while services are stopped for their backup (held until this script exits).
deploy_lock
dest=${1:-backups/$(date +%Y%m%d-%H%M%S)}
# pigz compresses on every core; gzip on one is several times slower on large archives.
compress=$(command -v pigz || command -v gzip)

if [ -e "$dest" ] && [ -n "$(ls -A "$dest")" ]; then
  echo "error: $dest already exists and isn't empty" >&2
  exit 1
fi
umask 077
if [[ $dest != /* ]]; then dest=$root/$dest; fi

min_free=${BACKUP_MIN_FREE_GB:-20}
check_min_free "$min_free"
# How long a container may take to exit after its stop failed (see stop_service).
stop_wait=${BACKUP_STOP_WAIT:-120}
if ! [[ $stop_wait =~ ^[0-9]+$ ]]; then
  echo "error: BACKUP_STOP_WAIT must be a number of seconds, not '$stop_wait'" >&2
  exit 1
fi

# Every service needs a container (running or stopped) to read its mounts from. A tool that has never been started
# (a service in tool_profiles, such as Quickstart) has no data yet and is skipped.
services=()
always_on=" $(COMPOSE_PROFILES='' docker compose config --services | tr '\n' ' ') "
for service in $(docker compose config --services); do
  if [ -z "$(docker compose ps --all --quiet "$service")" ]; then
    if [[ "$always_on" != *" $service "* ]]; then
      echo "Skipping $service (a tool that has never been started: no data yet)"
      continue
    fi
    echo "error: $service has no container; run 'docker compose create' or 'docker compose up -d' first" >&2
    exit 1
  fi
  # Checked before anything stops, so a wrong label fails the backup with every service still running.
  check_excludes "$(docker compose ps --all --quiet "$service")"
  services+=("$service")
done

# The largest size in $1, a backup's SIZES file, in bytes. Prints nothing if the file is missing or holds anything this
# script doesn't write.
largest_recorded() {
  local line largest="" row=$'^[^\t]+\t(0|[1-9][0-9]{0,15})$'
  if [ ! -f "$1" ]; then return 0; fi
  while IFS= read -r line || [ -n "$line" ]; do
    if [[ $line == '#'* ]]; then continue; fi
    if ! [[ $line =~ $row ]]; then return 0; fi
    if [ -z "$largest" ] || [ "${BASH_REMATCH[1]}" -gt "$largest" ]; then largest=${BASH_REMATCH[1]}; fi
  done <"$1"
  printf '%s' "$largest"
}

# The room this backup needs: its finished size (KiB), and the largest service's data uncompressed (bytes), which is on
# the disk as well until it's compressed. Both come from the newest finished backup in the same folder (SHA256SUMS is
# written last, so a backup without it isn't finished).
finished=""
largest=""
previous=""
for dir in "$(dirname "$dest")"/*; do
  if [[ ${dir##*/} =~ ^[0-9]{8}-[0-9]{6}$ ]] && [ -f "$dir/SHA256SUMS" ]; then previous=$dir; fi
done
if [ -n "$previous" ]; then
  finished=$(disk_use "$previous")
  largest=$(largest_recorded "$previous/SIZES")
fi
# What no earlier backup says is measured from the data itself, while the services run. It isn't compressed, so as a
# finished size it's on the high side.
if [ -z "$finished" ] || [ -z "$largest" ]; then
  echo "Measuring the data to back up, as no earlier backup says how big it is (this can take a while)"
  total=0
  largest=0
  for service in "${services[@]}"; do
    id=$(docker compose ps --all --quiet "$service")
    # Not read straight from the function: docker failing there would go unnoticed and count as no data.
    mounts=$(data_mounts "$id")
    size=0
    while IFS=$'\t' read -r mount _; do
      if [ -z "$mount" ]; then continue; fi
      status=0
      is_dir "$id" "$mount" || status=$?
      # 1: not a directory, so not backed up. Anything else but 0 is docker failing.
      if [ "$status" -eq 1 ]; then continue; fi
      if [ "$status" -ne 0 ] || ! bytes=$(measure_mount "$id" "$mount"); then
        echo "error: couldn't measure $service $mount; nothing was stopped" >&2
        exit 1
      fi
      size=$((size + bytes))
    done <<<"$mounts"
    total=$((total + size))
    if [ "$size" -gt "$largest" ]; then largest=$size; fi
  done
  finished=${finished:-$(((total + 1023) / 1024))}
fi

# df needs a directory that exists, and nothing is created before the check.
existing=$dest
while [ ! -d "$existing" ]; do existing=$(dirname "$existing"); done
need=$((finished + (largest + 1023) / 1024))
encrypt_dir=${BACKUP_ENCRYPT_DIR:-}
if [ -n "$encrypt_dir" ]; then
  # The encrypted copy is about as big as the finished backup. On the same disk, there must be room for both together.
  read_disk "$existing"
  backups_disk=$disk_source
  read_disk "$encrypt_dir"
  if [ "$disk_source" = "$backups_disk" ]; then need=$((need + finished)); fi
fi
require_space "$existing" "$need" "$min_free" "the backup" "nothing was stopped"
if [ -n "$encrypt_dir" ]; then
  require_space "$encrypt_dir" "$finished" "$min_free" "the encrypted copy of the backup" "nothing was stopped"
fi

mkdir -p "$dest/env"
dest=$(cd "$dest" && pwd)

# What was running when the backup began. start_again starts whichever of it is stopped now: the service stopped for
# its backup, and any service Compose stopped along with it (one that depends on it). On exit every one of them must
# be running again, or the backup fails and names them (the scheduled backup then reports it down).
running=$(docker compose ps --services --status running)

# A stop can fail while the container is still on its way down: when its process is stuck writing to a network share
# (NFS), Docker gives up waiting for it to exit ("tried to kill container, but did not receive an exit event").
# Starting it again then does nothing, as it still runs, and once it exits nothing restarts it: `restart:
# unless-stopped` doesn't after a stop, and autoheal only restarts running containers. So after a failed stop the
# backup waits up to BACKUP_STOP_WAIT seconds (stop_wait, default 120) for the container to exit.
# The service (and its container) whose stop failed and that was still running stop_wait seconds later.
stuck=""
stuck_id=""

# Waits up to $2 seconds for container $1 to exit; fails if it's still running then.
wait_exited() {
  local deadline=$((SECONDS + $2))
  while [ "$(docker inspect --format '{{.State.Running}}' "$1")" = true ]; do
    if [ "$SECONDS" -ge "$deadline" ]; then return 1; fi
    sleep 1
  done
}

# Stops service $1 (container $2) for its backup. If the stop fails but the container exits within stop_wait, the
# backup goes on: its data is as after a crash, which is what the app would start from anyway. If it still runs then,
# the backup fails, and start_again waits for it once more before starting anything.
stop_service() {
  if docker compose stop "$1"; then return 0; fi
  echo "warning: stopping $1 failed; waiting up to ${stop_wait}s for its container to exit" >&2
  if wait_exited "$2" "$stop_wait"; then
    echo "warning: $1 exited after its stop failed; backing it up as it was left" >&2
    return 0
  fi
  stuck=$1
  stuck_id=$2
  echo "error: $1 still runs ${stop_wait}s after its stop failed; the backup stops here" >&2
  return 1
}

# Starts again what was running and is stopped now, once no container is still on its way down (Compose would skip
# it, and it would stay down once it exited).
start_again() {
  if [ -n "$stuck" ]; then
    echo "Waiting up to ${stop_wait}s more for $stuck to exit before starting the services again"
    if wait_exited "$stuck_id" "$stop_wait"; then stuck=""; fi
  fi
  if [ -n "$running" ]; then
    # shellcheck disable=SC2086 # one service name per word
    docker compose start $running
  fi
}

# Fails, naming them, unless every service that was running when the backup began is running again.
check_running() {
  local now service down=""
  now=$(docker compose ps --services --status running)
  for service in $running; do
    if [[ $'\n'"$now"$'\n' != *$'\n'"$service"$'\n'* ]]; then down="$down $service"; fi
  done
  if [ -n "$down" ]; then
    echo "error: not running again after the backup:$down (start them: docker compose start$down)" >&2
    return 1
  fi
  if [ -n "$stuck" ]; then
    echo "error: $stuck never exited after its stop failed; it may still go down: check it, and start it again" \
      "(docker compose start $stuck) if it has stopped" >&2
    return 1
  fi
}
finish() {
  status=$?
  start_again || status=1
  check_running || status=1
  exit "$status"
}
trap finish EXIT

printf '# archive\tservice\tmount\tsource\timage\n' >"$dest/MANIFEST"
printf '# service\tbytes before compression\n' >"$dest/SIZES"
for service in "${services[@]}"; do
  id=$(docker compose ps --all --quiet "$service")
  image=$(docker inspect --format '{{.Config.Image}}' "$id")
  while IFS= read -r mount; do
    echo "Skipping $service $mount (excluded from backups by its $skip_label label)"
  done < <(skipped_mounts "$id")
  mounts=()
  while IFS=$'\t' read -r mount source; do
    if is_dir "$id" "$mount"; then
      mounts+=("$mount"$'\t'"$source")
      # A warning only: the backup copies them like the rest of the mount.
      while IFS= read -r path; do
        echo "warning: $service has $path, a search index moved aside as damaged: delete it, as it can be rebuilt" \
          "and every backup copies it at its full apparent size" >&2
      done < <(moved_aside "$id" "$mount")
    else
      echo "Skipping $service $mount (not a directory)"
    fi
  done < <(data_mounts "$id")
  if [ ${#mounts[@]} -eq 0 ]; then continue; fi

  if [[ $'\n'"$running"$'\n' == *$'\n'"$service"$'\n'* ]]; then
    echo "Stopping $service"
    stop_service "$service" "$id"
  fi
  archives=()
  for entry in "${mounts[@]}"; do
    IFS=$'\t' read -r mount source <<<"$entry"
    archive=$(archive_name "$service" "$mount")
    echo "Archiving $service $mount ($source)"
    # A mount inside this one (Plex's cache inside its /config) is archived or skipped on its own, and the paths the
    # service's exclude label lists are left out.
    excludes=()
    while IFS= read -r path; do
      echo "  leaving out $path"
      excludes+=("--exclude=./${path#"$mount"/}")
    done < <(left_out "$id" "$mount")
    # tar runs as root in the container so it can read every file; the archive itself is written by this shell,
    # so it belongs to the user running the backup. Uncompressed here: compressing takes far longer than copying,
    # and the service stays stopped only for the copy. No log driver: Docker's default one would also write the whole
    # archive, which arrives on stdout, into the container's log, and the copy would take several times as long.
    docker run --rm --log-driver none --network none --volumes-from "$id:ro" "$busybox" \
      tar -cf - "${excludes[@]+"${excludes[@]}"}" -C "$mount" . </dev/null >"$dest/${archive%.gz}"
    printf '%s\t%s\t%s\t%s\t%s\n' "$archive" "$service" "$mount" "$source" "$image" >>"$dest/MANIFEST"
    archives+=("$archive")
  done
  start_again
  # All of the service's archives are on the disk uncompressed at this moment: the next backup needs that much room.
  size=0
  for archive in "${archives[@]}"; do
    bytes=$(wc -c <"$dest/${archive%.gz}")
    size=$((size + bytes))
  done
  printf '%s\t%s\n' "$service" "$size" >>"$dest/SIZES"
  for archive in "${archives[@]}"; do
    "$compress" -c "$dest/${archive%.gz}" >"$dest/$archive"
    rm "$dest/${archive%.gz}"
  done
done

# The networks the stack joins but doesn't create (external ones, such as the proxy's, even if another Compose
# project once created it): their address range, which access lists may depend on, is lost with the host unless
# it's written down.
project_label='{{index .Labels "com.docker.compose.project"}}'
ranges='{{range .IPAM.Config}}{{$.Name}}{{"\t"}}{{.Subnet}}{{"\t"}}{{.Gateway}}{{"\n"}}{{end}}'
project=$(docker inspect --format "{{index .Config.Labels \"com.docker.compose.project\"}}" \
  "$(docker compose ps --all --quiet "${services[0]}")")
networks=$(for service in "${services[@]}"; do
  docker inspect --format '{{range $name, $_ := .NetworkSettings.Networks}}{{$name}}{{"\n"}}{{end}}' \
    "$(docker compose ps --all --quiet "$service")"
done | sort -u)
printf '# network\tsubnet\tgateway\n' >"$dest/NETWORKS"
for network in $networks; do
  if [ "$(docker network inspect --format "$project_label" "$network")" = "$project" ]; then continue; fi
  docker network inspect --format "$ranges" "$network" | grep . >>"$dest/NETWORKS" || true
done
git -C "$root" describe --tags --always --dirty >"$dest/VERSION" 2>/dev/null || echo unknown >"$dest/VERSION"

# The settings: .env and any service's env file, or only the files in COMPOSE_ENV_FILES when that's set (the smoke
# test, which must never copy the real ones).
if [ -n "${COMPOSE_ENV_FILES:-}" ]; then
  IFS=, read -r -a env_files <<<"$COMPOSE_ENV_FILES"
else
  env_files=(.env *.env)
fi
for file in "${env_files[@]}"; do
  if [ -f "$file" ]; then cp "$file" "$dest/env/$(basename "$file")"; fi
done

files=$(cd "$dest" && find . -type f | sed 's|^\./||' | sort)
(cd "$dest" && while read -r f; do sha256 "$f"; done <<<"$files" >SHA256SUMS)
echo "Backup written to $dest ($(du -sh "$dest" | cut -f1)). It holds secrets: copy it off the host, privately."

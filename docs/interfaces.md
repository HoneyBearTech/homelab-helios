# Interfaces

Everything homelab-helios reads, exposes or runs. homelab-helios has no HTTP API of its own; the services' web
UIs and APIs are documented by their projects.

## Settings

### `.env`

Read by `docker compose` from `.env` next to `compose.yaml` (template: [`.env.example`](../.env.example)). A
setting marked required stops `docker compose` with an error naming it when it's missing.

| Setting | Required | Example | Meaning |
| --- | --- | --- | --- |
| `COMPOSE_FILE` | no | `compose.yaml:compose.gpu.yaml` | Read by Docker Compose itself: set it on a host with a GPU so Plex uses it: `compose.gpu.yaml` (NVIDIA, for Tunarr too), `compose.intel.yaml` (Intel), or `compose.host-gpu.yaml` where `scripts/select-gpu.sh` picks one at boot ([GPU](#gpu)). |
| `TZ` | yes | `Etc/UTC` | Time zone (tz database name) for logs and schedules. |
| `PUID`, `PGID` | yes | `1000` | User and group Plex, Tautulli, AURA, Kometa, ImageMaid, Quickstart and Tunarr run as; must be able to read and write the media library and their data directories (Tunarr only reads the library, and writes only its data directory). |
| `MEDIA_PATH` | yes | `/srv/media` | Host path of the media library, mounted read-write into Plex and AURA and read-only into Tunarr. Never backed up by this stack. |
| `CONFIG_ROOT` | yes | `/srv/config` | Host directory every app keeps its data in: `CONFIG_ROOT/<app>/config` (`<app>` is the service's name) at the app's data path, and the app's other folders beside it as `CONFIG_ROOT/<app>/<purpose>` (Plex's `cache` and `transcode`, never backed up). Never inside `/var/lib/docker/volumes`: a volume prune deletes data kept there ([installing.md](installing.md#where-data-lives)). |
| `KOMETA_TIMES` | no | `07:30` | When Kometa runs each day (`HH:MM`, comma-separated). Keep it clear of the nightly backup. |
| `IMAGEMAID_SCHEDULE` | yes | `22:00\|weekly(sunday)` | When ImageMaid runs, in its own schedule syntax. |
| `UMASK` | no | `002` | File-creation mask for Plex and Tautulli. |

### `autoheal.env`

Read by the `autoheal` service (template: [`autoheal.env.example`](../autoheal.env.example));
optional, mode `600`, gitignored.

| Setting | Meaning |
| --- | --- |
| `WEBHOOK_URL` | Where autoheal posts a notice each time it restarts a container (a secret). A Discord channel webhook works as is; empty or missing = log only |

### `backup.env`

Read by `scripts/scheduled-backup.sh` (template: [`backup.env.example`](../backup.env.example)); optional, mode
`600`, gitignored. Read as data, never run: only these keys, one `KEY=value` per line; anything else is an error.

| Setting | Default | Meaning |
| --- | --- | --- |
| `BACKUP_DIR` | `backups` | Where backups are written (relative to the checkout, or absolute). |
| `BACKUP_KEEP` | `3` | How many backups are kept in `BACKUP_DIR`; older ones are deleted. |
| `BACKUP_MIN_FREE_GB` | `20` | How many GB (1 GB = 1024 MB, as in `df -h`) must still be free on each disk the backup is written to when it is at its largest: the one that holds `BACKUP_DIR` and, with an encrypted copy, the one that holds the temporary folder. A backup that would leave less is refused before any service stops. A whole number from 0 to 999999. |
| `BACKUP_REMOTE` | empty | rsync destination each backup is copied to, such as `backup-host:/volume1/helios-backups` (an SSH alias); empty = no copy. |
| `BACKUP_REMOTE_KEEP` | `14` | How many backups are kept at `BACKUP_REMOTE`; older ones are deleted. |
| `BACKUP_PING_URL` | empty | An Uptime Kuma push URL (a secret), told `up` after each good run and `down` after a failed one. |
| `BACKUP_AGE_RECIPIENT` | empty | An age public key (`age1...`). When set, the copy at `BACKUP_REMOTE` is only `backup.tar.age` (the backup directory as one tar archive, encrypted to that key) and its `SHA256SUMS`; `age -d -i <private key> backup.tar.age \| tar -x` gives back the backup directory that `scripts/restore.sh` reads. Needs `age` on the host. Empty = the backup is copied as it is. |

Only directories named like a backup (`<date>-<time>`) are ever deleted, here or at the remote.

### `plex.env`

Plex's one-time claim token (`PLEX_CLAIM`, from [plex.tv/claim](https://www.plex.tv/claim/), valid for a few
minutes) links a new server to a Plex account on its first start. It's a secret, so it goes in the gitignored
`plex.env` (mode `600`, optional, template [`plex.env.example`](../plex.env.example)), and is emptied once the
server is claimed. An adopted server is already claimed and doesn't need it.

### `tunarr.env`

Tunarr's optional login (HTTP basic authentication for its web UI and API), read by the `tunarr` service (template:
[`tunarr.env.example`](../tunarr.env.example)); optional, mode `600`, gitignored. Some routes stay open with it on
([security.md](security.md#tunarrs-login)). The health check logs in with it.

| Setting | Meaning |
| --- | --- |
| `TUNARR_BASIC_AUTH_USER` | The user name. The login is on only when this and the password are both set |
| `TUNARR_BASIC_AUTH_PASSWORD` | The password (a secret) |

### Kometa secrets

Kometa reads `CONFIG_ROOT/kometa/config/.env` itself, separately from the root `.env` read by Compose. Create it
from [`kometa.env.example`](../kometa.env.example), owned by `PUID:PGID` with mode `600`, and fill every value
locally after Plex and Tautulli are configured. It supplies the Plex server token, API keys, integration URLs and
library/root folder paths for the placeholders in `kometa/`. Values are not injected into the container's
environment. See [Kometa's configuration](kometa.md) and the staged [quick start](quick-start.md).

Environment secrets such as Plex's claim token, Tunarr's login and autoheal's webhook use their separate gitignored service
files; backup settings can also include secrets, as listed above.

## Services and ports

| Service | Image | Host port → container | What |
| --- | --- | --- | --- |
| Plex | `lscr.io/linuxserver/plex` | 32400 → 32400 | Plex's API and web app; what Plex apps connect to, and what remote access exposes if it's on |
| Tautulli | `lscr.io/linuxserver/tautulli` | 8181 → 8181 | Web UI and API (restrict to LAN) |
| Tunarr | `chrisbenincasa/tunarr` (release tags) | 8000 → 8000 | Web UI, API, HDHomeRun tuner, M3U, XMLTV and the channels' streams; no login unless `tunarr.env` turns one on (LAN only) |
| AURA | `ghcr.io/mediux-team/aura` | 3000 → 3000 | Web UI and API (restrict to LAN) |
| Kometa | `kometateam/kometa` (release tags) | none | Runs on its schedule |
| ImageMaid | `kometateam/imagemaid` (release tags) | none | Runs on its schedule |
| Kometa Quickstart | `kometateam/quickstart` (release tags) | 7171 → 7171 | Web UI, no login; only while started on demand (profile `tools`; LAN only, [quickstart.md](kometa-quickstart.md)) |
| autoheal | `willfarrell/autoheal` | none | Restarts services whose health check fails |
| socket-proxy | `lscr.io/linuxserver/socket-proxy` | none (internal network `docker-proxy`) | Filtered Docker API for autoheal |
| Dozzle agent | `amir20/dozzle` (`command: agent`) | 7007 → 7007 | Agent for the homelab's Dozzle on another host, no web UI of its own (LAN only) |

Published ports bind on all host interfaces unless the operator restricts access. “LAN only” is an operator
requirement, not a binding enforced by Compose; apply the [access restrictions](installing.md#running-it-securely).

Plex runs on the stack's own network, not the host's, so only 32400 is published. Its local discovery ports (GDM on UDP
32410–32414, DLNA on UDP 1900 and TCP 32469) aren't: players find the server through plex.tv instead. Plex keeps the
client's address (Docker forwards published ports without rewriting it), so its LAN networks and "allowed without
authentication" settings still work. LinuxServer.io's `VERSION` setting is fixed to `docker`, so Plex runs the version
in the pinned image and never downloads another at start. Tunarr's network discovery (SSDP, UDP 1900) isn't published
either: add its tuner to Plex by address ([installing.md](installing.md#tunarr)). Exact versions and digests are in
[`compose.yaml`](../compose.yaml).

## GPU

Plex gets the host's NVIDIA GPU as a Compose device reservation (`driver: nvidia`, `capabilities: [gpu]`, with
`NVIDIA_DRIVER_CAPABILITIES` including `video` for NVENC/NVDEC), which needs the NVIDIA Container Toolkit (1.18 or
later) and Docker Engine 29.2 or later on the host: from 29.2 Docker serves it through CDI, so Plex keeps the GPU
through `systemctl daemon-reload` ([installing.md](installing.md#the-gpu-and-docker-292)). Hardware transcoding in
Plex also needs a Plex Pass. The reservation lives in [`compose.gpu.yaml`](../compose.gpu.yaml), so the stack also
starts on a machine without a GPU (such as CI); the host adds it with `COMPOSE_FILE=compose.yaml:compose.gpu.yaml`
in `.env`.

[`compose.gpu.yaml`](../compose.gpu.yaml) gives Tunarr the same reservation and `NVIDIA_*` settings. Tunarr encodes on
the GPU only with a transcoding config whose hardware acceleration is **Nvidia (CUDA)**; its default config uses the
CPU. A CUDA config doesn't fall back to the CPU: without the GPU its channels don't play
([installing.md](installing.md#tunarr)). Tunarr gets no Intel GPU: with `compose.intel.yaml` it has no `/dev/dri`,
since its image has no init that grants the device's group to its user.

An Intel GPU (Arc, or an integrated one, on the i915 or xe driver) has no Compose device reservation, so
[`compose.intel.yaml`](../compose.intel.yaml) maps the host's `/dev/dri` into Plex instead, under the
`org.honeybeartech.helios.allow.devices` label ([Labels](#labels)); the image's init adds Plex's user to the groups
that own the device nodes. Plex uses it for Quick Sync / VA-API. [`compose.cpu.yaml`](../compose.cpu.yaml) changes
nothing: Plex transcodes on the CPU, and Tunarr does only with a **Software (no GPU)** config (with an
**Nvidia (CUDA)** one, its channels don't play).

On a host whose GPU can change between boots (a VM that fails over to another hypervisor with another card passed
through), `COMPOSE_FILE=compose.yaml:compose.host-gpu.yaml` in `.env` and in the pull agent's settings, and the
`homelab-helios-gpu` user unit, which runs [`scripts/select-gpu.sh`](../scripts/select-gpu.sh) at every boot. It points
`compose.host-gpu.yaml`, a gitignored symlink in the checkout, at the override for the GPU it finds (an NVIDIA GPU on
the `nvidia` driver first, then an Intel GPU on `i915`/`xe` with a render node, else `compose.cpu.yaml`) and, when that
changed, recreates Plex and Tunarr (`docker compose up --detach --no-deps --wait plex tunarr`) under the pull agent's
lock. It also keeps the GPU's profile in the `COMPOSE_PROFILES` of an [Argus](https://github.com/HoneyBearTech/Argus)
agent's `.env`, `gpu` (its NVIDIA GPU exporter) with the NVIDIA GPU or `intel-gpu` (its Intel GPU exporter) with an
Intel one, neither without a GPU, removing or starting the agent's exporters to match. Those two profile names are an
interface with the agent's `agent/compose.yml`: keep them as they are. Every run, whether or not anything changed,
records the GPU it chose for the Argus agent's textfile collector as exactly one series,
`homelab_gpu_selected{vendor="nvidia"}`, `{vendor="intel"}` or `{vendor="none"}` (value 1), in
`homelab-helios-gpu.prom` in the pull agent's metrics directory, which the agent's node exporter reads. Argus' alerts
use it to expect the NVIDIA GPU exporter only while `vendor="nvidia"`, so the metric's name and label are an interface:
keep them as they are. Plex's Transcoder setting "Hardware transcoding device" must be **Auto** for it to use whichever
GPU it gets: a specific device stops working when the GPU changes ([installing.md](installing.md#the-gpu-at-boot)).

| `select-gpu.sh` setting (environment) | Default | Meaning |
| --- | --- | --- |
| `GPU_ARGUS_AGENT_DIR` | `~/argus-agent` | The Argus agent's folder (its compose file and `.env`). Nothing is done there when it has no `.env`; empty leaves the agent alone |
| `GPU_DOCKER_WAIT` | `300` | Seconds to wait for Docker to answer before giving up (exit 1) |
| `GPU_METRICS_DIR` | the pull agent's `metrics` directory (`~/.local/state/homelab-pull/metrics`, or under `HOMELAB_PULL_STATE_DIR` / `XDG_STATE_HOME`) | Where `homelab-helios-gpu.prom` goes. Nothing is written when the directory doesn't exist; empty writes no metric |
| `GPU_SYSFS` | `/sys` | Where sysfs is mounted (for tests) |

## Volumes and mounts

Every mount is a host directory: the stack declares no named Docker volumes, and no service keeps data in one.

| Container path | Host source | Service |
| --- | --- | --- |
| `/media` | `MEDIA_PATH` | Plex: the media library (read-write; never backed up) |
| `/config` | `CONFIG_ROOT/plex/config` | Plex: database, metadata, settings |
| Plex's `Cache` directory under `/config` | `CONFIG_ROOT/plex/cache` | Plex: cache (not backed up) |
| `/transcode` | `CONFIG_ROOT/plex/transcode` | Plex: transcodes in progress (not backed up) |
| `/config` | `CONFIG_ROOT/tautulli/config` | Tautulli: database, settings, Plex token |
| `/config` | `CONFIG_ROOT/aura/config` | AURA: settings, Plex and MediUX tokens |
| `/kometa` | `CONFIG_ROOT/kometa/config/aura` | AURA: artwork sets for Kometa (not backed up: AURA downloads them again) |
| `/config` | `CONFIG_ROOT/kometa/config` | Kometa: its `.env` (secrets), overlays, assets, cache, logs |
| `/config/config.yml` and `/config/<name>.yml` for each collection file | `kometa/` in the checkout, read-only | Kometa: its configuration, placeholders only (not backed up: it's in git) |
| `/auraassets` | `CONFIG_ROOT/aura/config/auraassets` | Kometa: AURA's artwork (backed up with AURA's data) |
| `/config` | `CONFIG_ROOT/imagemaid/config` | ImageMaid: settings |
| `/config` | `CONFIG_ROOT/quickstart/config` | Quickstart: its SQLite database (configs, with the Plex token and API keys entered in it), logs, caches |
| `/plex` | `CONFIG_ROOT/plex/config/Library/Application Support/Plex Media Server` | ImageMaid: Plex's data, to clean (backed up with Plex's data) |
| `/plex/Cache` | `CONFIG_ROOT/plex/cache` | ImageMaid: Plex's cache, for its PhotoTranscoder cleanup (not backed up) |
| `/media` | `MEDIA_PATH` | AURA: saves artwork next to the media (read-write; never backed up) |
| `/media` (read-only) | `MEDIA_PATH` | Tunarr: reads the media files it streams (never backed up: backups copy read-write mounts only) |
| `/config/tunarr` | `CONFIG_ROOT/tunarr/config` | Tunarr: database (with the Plex token), `settings.json`, channel line-ups, images, search index, logs, and the caches and stream segments left out of backups |
| `/var/run/docker.sock` (read-only) | the Docker socket | socket-proxy and the Dozzle agent only (allowed exceptions, see below; not backed up) |
| `/run/secrets/dozzle_cert`, `/run/secrets/dozzle_key` (read-only; Docker secrets) | `CONFIG_ROOT/dozzle/certs/dozzle_cert.pem` and `dozzle_key.pem`, owned by root ([installing.md](installing.md#dozzles-certificate)) | the Dozzle agent (`DOZZLE_CERT`, `DOZZLE_KEY` point at them; not backed up) |

`socket-proxy` and `autoheal` share the internal network `docker-proxy`, which has no route out and nothing
published; autoheal also joins the default network, to reach its webhook.

## Labels

| Label | Meaning |
| --- | --- |
| `org.honeybeartech.helios.allow.<rule>` | Lets one service break one policy rule; the value is the reason, and must not be empty. Rules: `image`, `digest`, `latest`, `build`, `privileged`, `no-new-privileges`, `cap-drop`, `cap-add`, `host-network`, `host-pid`, `docker-socket`, `devices`, `healthcheck` ([security.md](security.md#policy)). In use: `socket-proxy` and `dozzle-agent` (`docker-socket`), and `autoheal` (`latest`, since its image publishes no current version tags), as on the sibling stacks; `plex` (`devices`) in `compose.intel.yaml` only, for an Intel GPU's `/dev/dri`. |
| `org.honeybeartech.helios.backup.skip` | Container paths (comma-separated, exact) that `scripts/backup.sh` never archives and `scripts/restore.sh` refuses to write, even if a backup lists them. In use: `/media`, the cache and `/transcode` for Plex; `/media` and `/kometa` for AURA; `/auraassets` for Kometa; `/plex` and `/plex/Cache` for ImageMaid (each of those is either never backed up or already backed up with the service that owns it). |
| `org.honeybeartech.helios.backup.exclude` | Paths inside a service's data mounts (comma-separated, exact container paths) that `scripts/backup.sh` leaves out of the mount's archive and `scripts/restore.sh` leaves in place: data the services re-create (Kometa's original posters only in part), too large to copy every night. A path that isn't inside one of the service's data mounts, or contains `..` or a pattern character (`*?[\`), makes both fail before anything stops. In use: Plex's `Metadata` (artwork) and `Media` (preview thumbnails) under `/config/Library/Application Support/Plex Media Server`; `assets` (downloaded artwork), `aura` (the artwork AURA saves for Kometa), `logs` and `overlays` (the original posters) under `/config` for Kometa; `backups` (Tunarr's own backup archives), `cache`, `data.ms` (the live search index, a folder of sparse database files that can claim about 2 TB; its snapshots in `ms-snapshots` are kept) and `streams` (segments of streams being played) under `/config/tunarr` for Tunarr. |
| `autoheal` | `"true"` on every service autoheal may restart when its health check fails (every service except autoheal itself, socket-proxy included). autoheal restarts only containers with this label, so other containers on the host are left alone. |
| `com.centurylinklabs.watchtower.enable` | `"false"` on every service, so an auto-updater such as Watchtower running on the same host never replaces a pinned version. |

## Commands

| Command | Does |
| --- | --- |
| `docker compose up -d` / `down` / `ps` / `logs <service>` | Runs and inspects the stack (without the tools) |
| `docker compose --profile tools up -d quickstart` / `stop quickstart` | Starts and stops Kometa Quickstart, the one tool ([quickstart.md](kometa-quickstart.md)) |
| `make check` | `docker compose --profile tools config --format json \| python scripts/check_compose.py`: the policy check, tools included |
| `python scripts/check_compose.py [FILE] [--sbom OUT]` | Checks a resolved Compose config (from `FILE` or stdin); `--sbom` also writes a CycloneDX 1.6 SBOM of the images. Exit 0 = no violations, 1 = violations (one line each), 2 = unreadable input |
| `make test`, `make lint` | The checker's tests and the linters |
| `scripts/backup.sh [DIR]` | Archives every service's data mounts (every read-write volume or bind mount except the Docker socket, anonymous volumes and the paths in the service's `backup.skip` label: the media library, Plex's cache and transcode directory; a mount inside another mount, such as Plex's cache inside its `/config`, and the paths in the service's `backup.exclude` label are left out of the outer archive), `.env` and any `<service>.env` into `DIR` (default `backups/<date>-<time>`, gitignored) with a `MANIFEST`, `NETWORKS` (the address range of each network the stack uses but doesn't create; none today, so only its header), `VERSION` (the checkout's `git describe`), `SIZES` (each service's size before compression, in bytes) and `SHA256SUMS`, all mode `600`. First checks that the backup will fit, and exits 1 without stopping or writing anything if it won't: the disk that holds `DIR` needs room for a backup as big as the newest finished one beside `DIR` (a `<date>-<time>` folder with a `SHA256SUMS`), plus the largest service's size in its `SIZES`, plus `BACKUP_MIN_FREE_GB` (an environment variable here, default 20; `backup.env` isn't read). What no earlier backup says is measured from the services' data while they run, which can take hours on a slow disk. `BACKUP_ENCRYPT_DIR`, an environment variable `scripts/scheduled-backup.sh` sets, names the folder where an encrypted copy will be made, so that room for it is checked too. Each service is stopped only while its own data is copied and started again (with any service Compose stopped along with it) before the copy is compressed (with `pigz` when it's installed, else `gzip`). A tool that has never been started (Quickstart) has no data yet and is skipped. Holds the pull agent's deploy lock from the start (see below). If stopping a service fails while its container is still on its way down (a process stuck writing to a network share can outlast Docker's stop), it waits up to `BACKUP_STOP_WAIT` seconds (default 120) for the container to exit and carries on; if it still runs then, the backup fails, and the services are started again only after a second wait. Fails, naming them, if any service that was running when it began isn't running again at the end. Exit 0 = backup complete |
| `scripts/post-deploy-check.sh` | Run by the server's pull agent after each deploy (`HOMELAB_PULL_DEPLOYED`, `HOMELAB_PULL_CHECKED`): when `kometa/` or the `kometa` service in `compose.yaml` changed since the commit it last passed on, `docker compose run --rm --no-deps -T kometa --validate --validate-level full` with the real values, stopped after `KOMETA_CHECK_TIMEOUT` seconds (default 480). Exit 0 = passed or nothing to check, 1 = failed (Kometa's report printed), 2 = bad `KOMETA_CHECK_TIMEOUT` ([kometa.md](kometa.md#the-check-with-the-real-values-after-a-deploy)) |
| `scripts/scheduled-backup.sh` | Runs `scripts/backup.sh` into `BACKUP_DIR/<date>-<time>` (which refuses a backup that won't fit, its encrypted copy included), copies it to `BACKUP_REMOTE` with rsync (`SHA256SUMS` last; with `BACKUP_AGE_RECIPIENT`, only the encrypted `backup.tar.age` and its `SHA256SUMS`, made in `TMPDIR`, default `/tmp`, after checking again that it fits there), deletes all but the newest `BACKUP_REMOTE_KEEP` there and `BACKUP_KEEP` here, and reports to `BACKUP_PING_URL` ([`backup.env`](#backupenv)). Run nightly by the systemd user units in `deploy/systemd/` |
| `scripts/restore.sh [--yes] DIR [SERVICE...]` | Verifies `DIR/SHA256SUMS`, checks the `MANIFEST`, asks for confirmation (unless `--yes`), stops the services, replaces the contents of each listed mount with its archive, and starts what was running. Each archive goes to what `compose.yaml` mounts at its container path now, whatever host path the `MANIFEST` names: a container created from an older `compose.yaml` or `.env` is recreated first, and a missing directory is created (so a backup taken before `CONFIG_ROOT` restores into the new directories). Writes only mounts the service still has read-write; never the Docker socket, a path in the service's `backup.skip` label, another mount inside the one it restores, or a path in its `backup.exclude` label. A service that bind-mounts a folder inside a mount it restores (ImageMaid Plex's, AURA and Kometa each other's) is stopped and started again with it, so it doesn't keep the replaced folder. Fails before anything stops if a `backup.exclude` label is invalid. Holds the pull agent's deploy lock from the start. An encrypted copy is decrypted first ([rebuilding.md](rebuilding.md#an-encrypted-backup)) |
| `make smoke` | `scripts/smoke-test.sh`: starts every service under a separate Compose project with throwaway directories (owned by `PUID:PGID`, mode 0755, as on a host), no GPU and no published ports, waits until all are healthy, round-trips a backup and restore over every data mount (one app's config directory removed and its container recreated from other settings first, to check the restore recreates the directory where `compose.yaml` says; a test container that mounts a folder inside another service's data is started again with it), restores each service whose folder another service mounts on its own (Plex, AURA, Kometa) and checks that the other one is started again with it, checks the backup's `NETWORKS`, `VERSION` and `SIZES`, checks that excluded mounts and left-out paths were neither archived nor overwritten, runs the scheduled backup against a stand-in backup server and checks the copy and the pruning (and, when `age` is installed, the encrypted copy: only the archive and its checksums leave, the right key opens it, another key doesn't), makes a test container unhealthy and checks that autoheal restarts it, then removes what it created. A stack's own steps, when it has any, are in `scripts/smoke-stack.sh` (`smoke_prepare`, `smoke_check`); a `*_SUBNET` setting gets a free address range. Exit 0 = all healthy and restored (or no `compose.yaml` yet) |

`scripts/backup.sh` and `scripts/restore.sh` take the lock the server's pull agent holds while it deploys (`flock` on `homelab-pull/helios/lock` under `HOMELAB_PULL_STATE_DIR`, else `XDG_STATE_HOME`, else `~/.local/state`), wait up to 30 minutes for a deploy in progress (then exit 1 without stopping anything) and keep it until they exit, so no deploy overlaps them. Where that directory doesn't exist (no agent), they don't lock.

## Outbound connections

From the host: the image registries (Docker Hub, GitHub Container Registry, LinuxServer.io's) on `docker compose pull`;
the media library's storage. From the services: Plex talks to plex.tv for sign-in, remote access and metadata (posters,
descriptions) and to its metadata providers; Tautulli talks to Plex and, for notifications, to whatever services you
configure; AURA talks to MediUX for artwork and to Plex; Kometa talks to Plex, TMDb and whatever other sources its
`config.yml` names; ImageMaid talks to Plex; Tunarr talks to Plex; Kometa Quickstart, while it runs, talks to GitHub
(Kometa's schemas and defaults), Plex and the services whose credentials it checks. The scheduled backup talks to
`BACKUP_REMOTE` (rsync, usually over SSH) and `BACKUP_PING_URL`, if they are set.

## Release files

Each GitHub Release has `homelab-helios-<version>.tar.gz` (source, with `LICENSE`),
`homelab-helios-<version>.cdx.json` (CycloneDX SBOM of the pinned images), `SHA256SUMS` and its Sigstore
bundle, and SLSA provenance ([verifying-releases.md](verifying-releases.md)).

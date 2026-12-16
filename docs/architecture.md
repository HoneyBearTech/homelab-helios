# Architecture

homelab-helios is the Docker Compose definition of **Helios**, a homelab media server: Plex, which streams the media
library to the household's players, with Tautulli watching what Plex does, Tunarr building live-TV channels from its
library, and AURA, Kometa and ImageMaid managing its artwork, collections and metadata. The reference platform is
Ubuntu 24.04 on amd64, with NVIDIA, Intel or CPU transcoding selected through the Compose configuration. The repository
holds configuration, not application code: the services run from their upstream images, pinned by digest.

## Services

| Service | Image source | Role |
| --- | --- | --- |
| Plex Media Server | LinuxServer.io | Indexes the media library and streams it to Plex apps, transcoding on NVIDIA (NVENC/NVDEC), Intel (Quick Sync / VA-API) or the CPU |
| Tautulli | LinuxServer.io | Watches Plex: who played what, when, and how; history, statistics and notifications |
| Tunarr | the project's own image | Builds live-TV channels from the Plex library and serves them as an HDHomeRun tuner and as M3U and XMLTV links, transcoding on NVIDIA, or on the CPU only with a **Software (no GPU)** config (with an **Nvidia (CUDA)** one and no NVIDIA GPU, channels don't play) |
| AURA | MediUX's own image | Browses MediUX artwork sets and applies them to Plex: saves artwork next to the media, or writes sets for Kometa to apply |
| Kometa | the project's own image | Once a day, builds collections and overlays in Plex and applies artwork and metadata, including the sets AURA writes for it |
| ImageMaid | Kometa's project | Removes images Plex no longer uses from Plex's data directory, to keep it from growing |
| Kometa Quickstart | Kometa's project | A tool, started on demand: a web UI for building and validating Kometa configurations ([quickstart.md](kometa-quickstart.md)) |
| autoheal | the project's own image | Restarts any service whose health check fails, and can post a notice to a webhook (Docker on its own only restarts a container that exits) |
| socket-proxy | LinuxServer.io | Gives autoheal a filtered view of the Docker API (list, inspect, restart and stop containers only) on an internal network |
| Dozzle agent | the project's own image | Agent that serves the containers' logs (read through the Docker socket) to the homelab's Dozzle on another host, which shows every host's logs in one web UI |

Every service has a health check. autoheal watches services labelled `autoheal: "true"`, which includes
socket-proxy but excludes autoheal itself; it does not watch or restart itself.

Other services on the same host (an inventory app, a title-card generator, monitoring agents and log storage, Docker management)
come from their own projects; this stack doesn't include or manage them.

## Actors and actions

| Actor | Does |
| --- | --- |
| Maintainer | Merges pull requests (a merge deploys), tags releases, configures each service in its web UI |
| Renovate | Opens a pull request when an image (tag and digest), a check tool or an Action has a new version; updates are auto-merged once the checks pass, after a three-day wait (Plex, Tunarr and new major versions of the services excepted) |
| CI | Lints, scans for secrets, tests the checker, resolves the Compose file, enforces the policy and smoke-tests the stack on amd64 (without a GPU) on every pull request |
| Pull agent | On the maintainer's server, about every 90 seconds: fetches `main` and, when it moved, fast-forwards the checkout and runs `docker compose pull` and `docker compose up -d` (it lives in the maintainer's private orchestration repository) |
| Release workflow | On a version tag: checks the policy, writes the SBOM, signs the checksums, publishes the GitHub Release |
| Household viewers | Play media through Plex apps on the LAN, and from outside it if Plex's remote access is on; watch Tunarr's channels through Plex's Live TV or another player on the LAN |
| plex.tv | Signs viewers in, and relays or brokers connections from outside the LAN |
| Other tools | Read Tautulli's or Plex's API (optional) |
| The homelab's Dozzle (another host) | Shows this host's container logs, read through the Dozzle agent |

## Data flow

```
Plex apps (LAN, or remote if it's on) ──▶ Plex :32400
Plex ◀──account, sign-in, remote access──▶ plex.tv

Plex ──read/write──▶ media library (network share or local disk)
Plex ──NVIDIA device reservation / Intel /dev/dri mapping──▶ GPU (or CPU fallback)
Plex ──scratch files──▶ transcode directory

Tunarr ──API: library──▶ Plex
Tunarr ◀──video files, read-only── media library
Plex Live TV · IPTV players (LAN) ──tuner, M3U, XMLTV, streams──▶ Tunarr :8000
Tunarr ──NVIDIA device reservation──▶ GPU (without it, the CPU only with a "Software (no GPU)" config;
                                          with an "Nvidia (CUDA)" one, channels don't play)

Tautulli ──API──▶ Plex
autoheal ──internal network──▶ socket-proxy ──read-only socket──▶ Docker (restarts unhealthy services)
Dozzle hub (another host) ──:7007──▶ Dozzle agent ──read-only socket──▶ Docker (container logs)
AURA ──API──▶ Plex · MediUX;  AURA ──artwork──▶ media library, Kometa's config
Kometa ──API──▶ Plex · TMDb and other metadata sources;  Kometa ◀──artwork sets── AURA
ImageMaid ──read/write──▶ Plex's data directory (removes unused images)
LAN browsers ──HTTP(S) via reverse proxy──▶ Tautulli UI · AURA UI
LAN browsers ──HTTP──▶ Tunarr UI :8000
```

App services keep their settings and databases in `CONFIG_ROOT/<service>/config` on the host
(see [interfaces.md](interfaces.md#volumes-and-mounts)). `scripts/backup.sh` archives eligible read-write app data
mounts and local settings files, subject to backup labels; no data is kept in a named Docker volume. autoheal and
socket-proxy have no app data to archive, and the Dozzle agent is stateless: its read-only certificate/key files
are not backed up. Read-only configuration in `kometa/` is kept in git rather than archived. The media library, Plex's cache and the transcode directory (`CONFIG_ROOT/plex/cache` and
`CONFIG_ROOT/plex/transcode`) are never archived.

## How changes reach the host

1. Renovate (or the maintainer) opens a pull request that changes an image's tag and digest.
2. CI resolves the Compose file, runs the policy check and the smoke test.
3. The pull request is squash-merged (automatically for Renovate's version updates and image rebuilds, once every
   check passes; Plex, Tunarr and new major versions of the services are merged by the maintainer).
4. Within about 90 seconds the pull agent on the host sees `main` move, fast-forwards its checkout and runs
   `docker compose pull && docker compose up -d --remove-orphans --wait`
   ([upgrading.md](upgrading.md#following-main)). A rollback is a revert pull request, deployed the same way.
5. A version tag makes a signed release: a named, verifiable snapshot of `main`.

Nothing updates from a registry by itself: a version that runs is always a version that's in `main`. The host
only pulls; nothing connects in to it to deploy. Plex's own in-app
updater doesn't apply to its container; a new Plex version arrives as a new image.

## Repository layout

| Path | What |
| --- | --- |
| `compose.yaml` | The stack |
| `compose.gpu.yaml` | The NVIDIA GPU for Plex and Tunarr, added on the host with `COMPOSE_FILE` |
| `compose.intel.yaml`, `compose.cpu.yaml` | An Intel GPU for Plex (`/dev/dri`; Tunarr then has no GPU, and uses the CPU only with a "Software (no GPU)" config: with "Nvidia (CUDA)", channels don't play), and no GPU (no change): the alternatives to `compose.gpu.yaml` |
| `scripts/select-gpu.sh`, `deploy/systemd/homelab-helios-gpu.service` | At boot, points the gitignored `compose.host-gpu.yaml` at the override for the GPU the host has and recreates Plex and Tunarr when it changed, and keeps an Argus agent's GPU profile (`gpu`, its NVIDIA GPU exporter, or `intel-gpu`, its Intel one) on the GPU chosen; records the GPU chosen as the metric `homelab_gpu_selected{vendor=...}` for the agent's textfile collector ([installing.md](installing.md#the-gpu-at-boot)) |
| `.env.example`, `plex.env.example`, `tunarr.env.example`, `autoheal.env.example`, `kometa.env.example`, `backup.env.example` | Templates for Compose settings, service secrets and scheduled backups |
| `kometa/` | Configuration and collection files mounted read-only, with placeholders for local values |
| `Makefile`, `requirements-dev.in`, `requirements-dev.txt` | Check/test targets and hashed development dependencies |
| `scripts/check_compose.py` | The policy check and SBOM generator (standard-library Python) |
| `scripts/backup.sh`, `scripts/restore.sh` | Backup and restore of every service's data, never the media library; they hold the pull agent's lock while they run, so no deploy overlaps them. A backup that won't fit on the disk is refused before anything stops |
| `scripts/scheduled-backup.sh`, `deploy/systemd/` | Nightly backup, copied off the host with rsync and pruned, reported to an Uptime Kuma push monitor |
| `deploy/apt/` | Host setting: keeps the NVIDIA driver out of unattended upgrades ([rebuilding.md](rebuilding.md#2-the-gpu-driver)) |
| `scripts/smoke-test.sh` | Starts the stack in isolation, waits for health, and round-trips a backup |
| `tests/` | Policy checker, backup space check, backup/deploy locking, GPU selection, upstream watches, Kometa and settings tests, with fixtures |
| `docs/` | This documentation |
| `.github/` | CI, release and security workflows, templates |
| `.gitlab-ci.yml` | The pipeline of the copy on the maintainer's GitLab: mirrors GitHub, re-runs the daemon-free checks |

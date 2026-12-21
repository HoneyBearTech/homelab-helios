# Installing

The [quick start](quick-start.md) is the short version of this page.

## Requirements

- Linux with Docker Engine and the Compose v2 plugin (Docker Engine 25 or later and Compose 2.24 or later, for
  the health checks' `start_interval`; **Docker Engine 29.2 or later on a host with a GPU**, see
  [below](#the-gpu-and-docker-292)). The reference host is **Ubuntu 24.04 on amd64**; every image is chosen to
  publish `linux/amd64`.
- For hardware transcoding: an **NVIDIA GPU** (passed through to the VM if the host is virtual), the NVIDIA
  driver, the [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)
  1.18 or later configured for Docker (`sudo nvidia-ctk runtime configure --runtime=docker`, then restart Docker),
  and a **Plex Pass** on the server's Plex account. Without them, Plex still runs and transcodes on the CPU. An
  **Intel GPU** (Arc, or integrated) on the kernel's i915 or xe driver works too, with `compose.intel.yaml`: it
  needs no toolkit, only the GPU's firmware (Ubuntu's `linux-firmware`) and the Plex Pass. Tunarr uses only the
  NVIDIA GPU, without needing a Plex Pass for it. Without that GPU it transcodes on the CPU only with a
  **Software (no GPU)** transcoding config; with an **Nvidia (CUDA)** one, its channels don't play ([Tunarr](#tunarr)).
- A user in the `docker` group to run `docker compose`. Membership is equivalent to root on the host, so keep
  that group small.
- The media library mounted on the host (local disk or a network share) and readable and writable by
  `PUID`/`PGID` (AURA saves artwork next to the media; Plex deletes files only if you allow it).
- Disk for Plex's data: its metadata and thumbnails grow with the library and can reach tens of gigabytes. Keep
  `CONFIG_ROOT` on local disk, not on the network share, and give Plex's transcode directory
  (`CONFIG_ROOT/plex/transcode`) fast disk with room for several streams at once (mount another disk there if
  `CONFIG_ROOT` isn't on one).
- `age` if the backups are copied off the host encrypted ([Scheduled backups](#scheduled-backups)).

### The GPU and Docker 29.2

From Docker Engine 29.2, Docker serves the GPU reservation in [`compose.gpu.yaml`](../compose.gpu.yaml)
(`driver: nvidia`) through CDI, the Container Device Interface, whenever the NVIDIA Container Toolkit's
`nvidia-cdi-hook` and a CDI spec for the GPU are installed. Toolkit 1.18 and later ship both, and its
`nvidia-cdi-refresh` keeps the spec current at boot and after every driver install or upgrade
(`nvidia-ctk cdi list` shows `nvidia.com/gpu=all`).

An older Engine passes the GPU through the NVIDIA runtime hook instead, and with Docker's systemd cgroup driver (the
default on cgroup v2) the container then **loses the GPU at every `systemctl daemon-reload`**, which apt and
unattended-upgrades run. Plex falls back to transcoding on the CPU without an error anyone sees, and `nvidia-smi` in
the container fails with "Failed to initialize NVML: Unknown Error"
([NVIDIA container-toolkit issue #48](https://github.com/NVIDIA/nvidia-container-toolkit/issues/48)); only
restarting the container brings the GPU back, until the next reload. The compose files are the same either way:
upgrading Docker is the fix (it restarts every container on the host).

To check an NVIDIA GPU host, reload systemd and ask Plex for the GPU:

```sh
docker version --format '{{.Server.Version}}'   # 29.2 or later
sudo systemctl daemon-reload
docker exec plex nvidia-smi -L                  # still lists the GPU
docker exec tunarr nvidia-smi -L                # and Tunarr's container
```

### The GPU at boot

A host whose GPU can change between boots, such as a virtual machine that fails over to another hypervisor with another
card passed through (an NVIDIA card on one, an Intel one on the other), can let Plex and Tunarr follow it.
`scripts/select-gpu.sh` points `compose.host-gpu.yaml`, a gitignored symlink in the checkout, at the override for the
GPU the host has: `compose.gpu.yaml` for an NVIDIA GPU on the `nvidia` driver, `compose.intel.yaml` for an Intel GPU on
`i915` or `xe` with a render node, `compose.cpu.yaml` (no change: CPU transcoding) for neither. When the link changes,
it recreates Plex and Tunarr with the new override (`docker compose up --detach --no-deps --wait plex tunarr`), taking
the pull agent's lock first. Tunarr uses only the NVIDIA GPU, and a transcoding config set to **Nvidia (CUDA)** doesn't
fall back: on a boot without that GPU, set it to **Software (no GPU)** or Tunarr's channels don't play. A systemd user
unit runs it at every boot. A GPU passed through to another VM on the host, or one whose driver didn't load, doesn't
count; the script says so in its output.

An [Argus](https://github.com/HoneyBearTech/Argus) agent beside the stack (its `agent/compose.yml` and `.env` in
`~/argus-agent`, or wherever `GPU_ARGUS_AGENT_DIR` says) follows the GPU too: its `gpu` Compose profile runs an NVIDIA
GPU exporter, which can't start without an NVIDIA GPU, and its `intel-gpu` profile an Intel GPU exporter
(`intel_gpu_top`). The script keeps the profile of the GPU it chose in the `COMPOSE_PROFILES` line of the
agent's `.env` and takes the other out: `gpu` with an NVIDIA GPU on the `nvidia` driver, `intel-gpu` with an Intel
GPU, neither without a GPU Plex can use. When that changes it removes the exporter of the profile that went (`docker
compose rm --stop --force`: `up --remove-orphans` leaves a service whose profile was dropped running), starts the one
of the profile that came (`docker compose up --detach --wait`) and rewrites the line. An agent whose compose file has
no `intel-gpu` profile yet starts nothing for it (Compose ignores a profile no service has); once it has one, the
Intel exporter starts the next time the agent is brought up (`docker compose up -d` in its folder) or the script
switches GPUs. The agent's other containers aren't touched, and the line changes only once the containers have, so a
run that failed is tried again by the next. While the NVIDIA exporter is gone the Argus server can't scrape it; the
metric below tells Argus not to expect it then. Without an agent's `.env` there nothing happens;
`GPU_ARGUS_AGENT_DIR=` (empty) leaves an agent alone.

Every run also tells Argus which GPU it chose, whether or not anything changed: one series,
`homelab_gpu_selected{vendor="nvidia"}`, `{vendor="intel"}` or `{vendor="none"}` with the value 1, in
`homelab-helios-gpu.prom` in the pull agent's metrics directory (`~/.local/state/homelab-pull/metrics`, or
`GPU_METRICS_DIR`), which the Argus agent's node exporter reads with its textfile collector. A new file is renamed over
the old one, so the collector never reads half of one. Argus uses it to expect the NVIDIA GPU exporter only while
there is an NVIDIA GPU. Where that directory doesn't exist (no pull agent), nothing is written. To check:
`cat ~/.local/state/homelab-pull/metrics/homelab-helios-gpu.prom`, and `homelab_gpu_selected` in Argus' Prometheus.

1. **Plex's Transcoder setting "Hardware transcoding device" on Auto** (Settings → Transcoder, with advanced
   settings shown). A specific device stops working when the GPU changes.
2. **Make the link, then let the stack follow it**, in `.env` and, where the pull agent deploys, in its settings
   (its `COMPOSE_FILE` takes precedence over `.env`). Make the link first: a `COMPOSE_FILE` naming a file that
   doesn't exist stops every `docker compose` command. On the GPU the host has now, switching changes nothing that
   runs: Compose resolves the link to the same file, so nothing is recreated.

   ```sh
   scripts/select-gpu.sh                                  # "compose.host-gpu.yaml now points at compose.gpu.yaml"
   sed -i 's/^COMPOSE_FILE=.*/COMPOSE_FILE=compose.yaml:compose.host-gpu.yaml/' .env
   docker compose config --quiet && docker compose up -d --wait   # Plex, Tunarr: "Running", not "Recreated"
   ```

3. **Run it at every boot**, with the user unit from [`deploy/systemd/`](../deploy/systemd/) (it expects the checkout
   at `~/homelab-helios`, like the backup's; lingering on, as for the backups):

   ```sh
   cp deploy/systemd/homelab-helios-gpu.service ~/.config/systemd/user/
   systemctl --user daemon-reload
   systemctl --user enable homelab-helios-gpu.service
   journalctl --user -u homelab-helios-gpu      # after a boot: what it found and what it changed
   readlink compose.host-gpu.yaml               # the override in use
   ```

A user unit can't wait for the system's `docker.service`, so the script waits for Docker itself (up to
`GPU_DOCKER_WAIT`, 300 s). Until it has run, Docker starts Plex as it was: on a host that now has another GPU,
Plex's old container fails to start (an NVIDIA reservation without the GPU) or starts without the GPU, and the
script then recreates it. To check by hand: `ls -l /dev/dri` (an Intel GPU's `renderD*`) or `nvidia-smi`, then
`docker exec plex ls /dev/dri`. A transcode marked "(hw)" in Plex's dashboard shows the GPU in use.

## Where data lives

Every app keeps its data in host directories under one setting, `CONFIG_ROOT`: its settings and database in
`CONFIG_ROOT/<app>/config` (`<app>` is the service's name in `compose.yaml`), and any other folder of the app's
beside it, `CONFIG_ROOT/<app>/<purpose>`. The media library stays where `MEDIA_PATH` says.

| What | Where on the host | In the container |
| --- | --- | --- |
| The media library | `MEDIA_PATH` | `/media` (Plex and AURA; Tunarr read-only) |
| Plex's database, metadata and settings | `CONFIG_ROOT/plex/config` | `/config` |
| Plex's cache | `CONFIG_ROOT/plex/cache` | Plex's `Cache` directory under `/config` |
| Plex's transcodes in progress | `CONFIG_ROOT/plex/transcode` | `/transcode` |
| Tautulli's database and settings | `CONFIG_ROOT/tautulli/config` | `/config` |
| AURA's settings and tokens | `CONFIG_ROOT/aura/config` | `/config` |
| Artwork sets AURA hands to Kometa | `CONFIG_ROOT/kometa/config/aura` | AURA: `/kometa` |
| Kometa's secrets (`.env`), overlays, assets, cache, logs | `CONFIG_ROOT/kometa/config` | `/config` |
| Kometa's configuration and collection files (placeholders only) | `kometa/` in the checkout, read-only | `/config/config.yml`, `/config/<name>.yml` |
| AURA's artwork, read by Kometa | `CONFIG_ROOT/aura/config/auraassets` | Kometa: `/auraassets` |
| ImageMaid's settings | `CONFIG_ROOT/imagemaid/config` | `/config` |
| Kometa Quickstart's database, with the configs and tokens entered in it | `CONFIG_ROOT/quickstart/config` | `/config` |
| Tunarr's database (with its Plex token), settings, channel line-ups, images, caches, stream segments, search index and its snapshots, and Tunarr's own backups | `CONFIG_ROOT/tunarr/config` | `/config/tunarr` |
| Plex's data, cleaned by ImageMaid | `CONFIG_ROOT/plex/config/Library/Application Support/Plex Media Server` | ImageMaid: `/plex` |
| Plex's cache, cleaned by ImageMaid | `CONFIG_ROOT/plex/cache` | ImageMaid: `/plex/Cache` |
| The Dozzle agent's certificate and key (owned by root, not backed up; [below](#dozzles-certificate)) | `CONFIG_ROOT/dozzle/certs` | `/run/secrets/dozzle_cert`, `/run/secrets/dozzle_key`, read-only |

Every mount is listed in [interfaces.md](interfaces.md#volumes-and-mounts).

> [!WARNING]
> **Never point `CONFIG_ROOT` (or any path setting) into `/var/lib/docker/volumes`, and don't keep app data in
> named Docker volumes.** `docker volume prune`, `docker system prune --volumes` and Portainer's "remove unused
> volumes" delete every volume no container mounts *as a volume*, and that includes a volume whose `_data` folder a
> service bind-mounts by its path: Docker counts it as unused. A volume prune deleted a server's Plex database
> that way. Keep all app data in directories under `CONFIG_ROOT`, outside Docker's own directories, where no Docker
> cleanup command reaches it.

## Installing

1. Clone the repository (or download a release's source archive and verify it,
   [verifying-releases.md](verifying-releases.md)).
2. Create `.env` from `.env.example` (mode `600`) and set paths, user/group IDs and schedules. Choose CPU-only
   operation with no override, NVIDIA with `COMPOSE_FILE=compose.yaml:compose.gpu.yaml`, or Intel with
   `COMPOSE_FILE=compose.yaml:compose.intel.yaml`. Complete the matching host preparation above; NVIDIA's
   toolkit and container test apply only to NVIDIA. The [boot selector](#the-gpu-at-boot) is optional.
3. Create the app directories under `CONFIG_ROOT`, owned by `PUID:PGID` even if your shell user differs (the
   [quick start](quick-start.md) has the command). Create Kometa's secrets file from `kometa.env.example`:
   `sudo install -m 600 -o <PUID> -g <PGID> kometa.env.example <CONFIG_ROOT>/kometa/config/.env`, substituting
   local settings. New Plex/Tautulli credentials are obtained after step 5. Put Dozzle's certificate and key in
   `CONFIG_ROOT/dozzle/certs`, owned by root ([below](#dozzles-certificate)), before the full stack starts.
4. Immediately before a new Plex server's first start, put a fresh `PLEX_CLAIM` token in gitignored `plex.env`
   (mode `600`, template `plex.env.example`). Already claimed adopted servers do not need one. Run
   `docker compose config --quiet`, then `docker compose up -d --wait plex tautulli`; neither service depends
   on Kometa or ImageMaid, so both scheduled services remain unstarted.
5. Finish Plex's local setup: claim the new server and add the libraries expected by `kometa/`; enable hardware
   transcoding only with a prepared GPU. Configure Tautulli, connect it to Plex and enable its login. Obtain
   the Plex server token and Tautulli API key locally only now. `PLEX_CLAIM` is distinct from
   `KOMETA_PLEX_SERVER_TOKEN`; empty `plex.env` after claiming. Never print or record credentials in shared output.
6. Fill every value in Kometa's protected `.env`, including `KOMETA_PLEX_SERVER_TOKEN` and
   `KOMETA_TAUTULLI_APIKEY`, and verify its configured external integrations and library/path names are ready
   ([kometa.md](kometa.md), [`kometa.env.example`](../kometa.env.example)). Those integrations are not provisioned
   by this stack. Kometa reads its own `.env`, separately from Compose's; `kometa/` supplies its read-only
   configuration and collection files with placeholders. Prepare ImageMaid's own settings in its data directory.
7. With Plex/Tautulli running and the required integrations available, run
   `docker compose run --rm kometa --validate --validate-level full` and require `Result: PASSED` before starting
   scheduled Kometa. Once all prerequisites, including Dozzle's files and ImageMaid's settings, are ready, run
   `docker compose up -d --wait` and `docker compose ps`. Complete AURA's local web UI setup. The
   [quick start](quick-start.md) gives the full staged procedure.

**Adopting existing containers.** If the services already run on the host (from Portainer stacks or another Compose
project), point the stack at their existing data instead of starting empty: stop the old containers, move each service's
data into its directory under `CONFIG_ROOT` (owned by `PUID:PGID`), and keep the same published ports and the **same
container path for the media library**: Plex stores every file's path in its database, so a different mount point makes
it see a new library and rescan everything, losing watch state for files it can't match. Keep the same image family too
(Plex's own or LinuxServer.io's), since they lay out `/config` differently. Take a backup of the old data first.
Existing configured Plex/Tautulli data can satisfy step 5: preserve their identity and setup, verify availability
and the existing credentials, then complete Kometa’s values and validate before starting scheduled services. Do
not re-claim or reset an adopted server.

The maintainer's server runs `main` rather than a release, and deploys every merge by itself
([upgrading.md](upgrading.md#following-main)). For your own setup, a release is the safer choice.

## Dozzle's certificate

The Dozzle agent and the homelab's Dozzle (the hub, on another host) authenticate each other with a certificate and
key: each end presents the pair and accepts only a peer that presents the same one. Every Dozzle image also ships a
built-in pair, the same in every copy, so an agent that uses it accepts anyone on the network who has a Dozzle image,
and through it they can read every container's log and control Docker. This stack never uses the built-in pair: the
agent reads its own from two files under `CONFIG_ROOT/dozzle/certs` (Docker secrets, mounted read-only in
`/run/secrets`), and it doesn't start while either file is missing.

| File | Owner, mode | What |
| --- | --- | --- |
| `CONFIG_ROOT/dozzle/certs/dozzle_cert.pem` | `root:root`, `644` | The certificate (self-signed, valid for five years) |
| `CONFIG_ROOT/dozzle/certs/dozzle_key.pem` | `root:root`, `600` | Its private key: **a secret**; whoever holds it can connect to the agent |

Both belong to root: the agent runs as root without capabilities, so it can read only a file that root owns (or one
that every user can read, which the key must never be).

**One pair for the hub and all its agents.** Make it once, on a machine you trust, with the Dozzle image this stack
pins (the `image:` of `dozzle-agent` in `compose.yaml`):

```sh
mkdir -m 700 dozzle-pair
docker run --rm --network none -v "$PWD/dozzle-pair:/out" amir20/dozzle:<tag>@sha256:<digest> \
  --no-analytics generate-certs --cert-out /out/dozzle_cert.pem --key-out /out/dozzle_key.pem
```

Save both files in a password manager: they are never in the stack's backups (`scripts/backup.sh` copies read-write
mounts only), so that is where a rebuilt host gets them back from. Then copy them to every host that runs the hub or
an agent (for example with `scp` into your home directory) and, in each checkout, put them in place:

```sh
. ./.env
sudo install -d -o root -g root -m 755 "$CONFIG_ROOT/dozzle/certs"
sudo install -o root -g root -m 644 ~/dozzle_cert.pem "$CONFIG_ROOT/dozzle/certs/dozzle_cert.pem"
sudo install -o root -g root -m 600 ~/dozzle_key.pem "$CONFIG_ROOT/dozzle/certs/dozzle_key.pem"
rm ~/dozzle_cert.pem ~/dozzle_key.pem
```

`docker compose logs dozzle-agent` then says `Loaded custom dozzle certificate and key` at each start. The hub and every
agent must hold the same pair: an agent refuses a hub with any other one, and the hub then shows that host as
unavailable. So to change it (before it expires, or at once if the key may have leaked), put the new pair on every
host first, then recreate the hub and each agent with it, one right after the other
(`docker compose up -d --force-recreate dozzle-agent` here): until the last one has it, the hub can't show the hosts whose
pair differs from its own. The logs themselves aren't lost: Docker keeps them, and the hub shows them again once
it reaches the agent.

## Tunarr

Tunarr builds live-TV channels from the Plex library. It runs as `PUID:PGID` on a read-only image, so
`CONFIG_ROOT/tunarr/config` must exist, owned by that user, before it first starts: Docker would otherwise create it
owned by root, and Tunarr would restart over and over with "permission denied". On a stack that already runs:

```sh
sudo install -d -o <PUID> -g <PGID> <CONFIG_ROOT>/tunarr/config
```

Stream segments are written there too (`streams/`; at each start Tunarr removes the session folders an earlier run
left there), so leave room on that disk.

**Login (optional, recommended).** Without one, anyone who reaches port 8000 can change any setting (and so run
commands in Tunarr's container), read the Plex token you give it, read the media library's files (read-only) and
reach the stack's network from it ([security.md](security.md#tunarrs-login)). To turn it on, copy the template, set
**both** values and recreate Tunarr:

```sh
cp tunarr.env.example tunarr.env && chmod 600 tunarr.env    # then edit it
docker compose up -d tunarr
```

The tuner, the channels' streams, the M3U list, the TV guide and artwork stay open, as Plex and players don't send the
login ([which routes](security.md#tunarrs-login)).

Once it's up, open its web UI on port 8000 (keep the port on the [LAN only](#running-it-securely)):

1. **Add Plex** as a media source (Settings → Sources). Tunarr reads Plex's libraries through its API, with the token
   you give it there; on the stack's network Plex is at `http://plex:32400`. Then enable the libraries to use.

   There's nothing to set for playback: Tunarr reads each file itself from the media library, mounted read-only at
   `/media`, at the path Plex reports, so Plex's libraries must be under `/media`. Plex answers Tunarr's file downloads
   with an error (HTTP 500), so a file Tunarr can't find at that path doesn't play. If Plex and Tunarr ever see the
   files at different paths, add **Path Replacements** to the Plex source (its edit dialog, under Settings → Sources),
   mapping Plex's path to Tunarr's.
2. **On an NVIDIA host, turn the GPU on**: in Transcoding Configs, set the config's hardware acceleration to
   **Nvidia (CUDA)**; the default, **Software (no GPU)**, uses the CPU even with the GPU in the container. A CUDA
   config doesn't fall back: without the GPU (an Intel or CPU boot) its channels don't play until it's set back.
3. **Make channels.**
4. **Add the tuner to Plex** (optional; Plex's Live TV & DVR needs a Plex Pass): in Plex's settings, under Live TV &
   DVR, set up a device by its address, `http://<server>:8000`, and for the guide use
   `http://<server>:8000/api/xmltv.xml`. Other players load `http://<server>:8000/api/channels.m3u` and the same
   guide. Network discovery doesn't find the tuner: it isn't published.

Tunarr can also back itself up, into `backups/` in its data (its documentation says daily at 04:00 and three
uncompressed archives kept, by default). The stack leaves that setting alone, and its own backup doesn't copy those
archives: it archives Tunarr's data itself ([upgrading.md](upgrading.md#backing-up)).

**Delete a moved-aside search index.** If Tunarr finds its search index (`data.ms`) damaged, for example after a power
loss, it renames it to `data.ms.broken-<timestamp>` beside it and never deletes it. Delete any such folder: Tunarr
rebuilds the index and doesn't need the old one, and the stack's backup would copy it, at its full apparent size (its
sparse database files can claim about 2 TB). `scripts/backup.sh` warns when it finds one.

```sh
sudo rm -rf <CONFIG_ROOT>/tunarr/config/data.ms.broken-*
```

Tunarr is updated by hand, with a backup first ([dependencies.md](dependencies.md#tracking-dependencies)).

## Running it securely

- **Decide deliberately about Plex's remote access.** Turning it on makes Plex reachable from the internet
  (directly through a forwarded port, or through plex.tv's relay). Plex requires a Plex account sign-in for
  remote viewers, so use a strong password and two-factor authentication on the server owner's account, and
  share libraries only with accounts you know.
- **Review Plex's "allowed without authentication" networks.** Any address listed there can use the server
  without signing in; keep it to the LAN, or empty.
- **Other web UIs on the LAN only.** Tautulli and AURA shouldn't be published beyond the LAN; Docker-published
  ports bypass host firewalls such as `ufw`, so restrict them at the router or with Docker's own `DOCKER-USER`
  rules, and use a reverse proxy's access lists for names you give them. Turn on Tautulli's login.
- **Tunarr's port 8000** is published on all the host's interfaces, like the others: it must not be forwarded or
  exposed beyond the LAN. Without the optional login (`tunarr.env`), anyone who reaches it can change any setting,
  including the `ffmpeg` and `ffprobe` paths, which lets them run commands inside the container as `PUID`; read the
  Plex token Tunarr holds (full control of that Plex server); read the media library's files (read-only); and reach
  the other services on the stack's network from inside the container. The hardening still limits what they get of the
  host: no capabilities, a read-only image, no Docker socket, and no host folder but Tunarr's data and the media
  library, the library read-only ([security.md](security.md#tunarrs-login)).
- **The Dozzle agent can read every container's logs and, through the Docker socket, control Docker**, for any
  Dozzle that connects to it with its certificate and key ([Dozzle's certificate](#dozzles-certificate)). Keep the
  key secret, and the agent's port (7007) on the LAN only.
- **Kometa Quickstart only while you use it.** It has no login and holds the tokens entered in it: start it on
  demand, stop it after, never forward port 7171 ([quickstart.md](kometa-quickstart.md)).
- **Protect the media library.** Plex and AURA mount it read-write: AURA writes artwork into it, and Plex
  deletes files when its "allow media deletion" option is on and someone deletes from a Plex app. Leave that
  option off unless you need it, and keep snapshots on the storage that holds the library. Tunarr mounts it
  read-only.
- **Use the matching GPU override.** Plex uses an NVIDIA device reservation or Intel’s `/dev/dri` device
  mapping, and Tunarr the NVIDIA reservation; never run either privileged to reach the GPU.
- Keep `.env` at mode `600`; it holds no secrets by design, but it describes your host. `plex.env` holds the
  claim token: mode `600`, emptied once the server is claimed. `tunarr.env` holds Tunarr's login: mode `600`.
- Back up the services' data directories ([upgrading.md](upgrading.md#backing-up)), and schedule a nightly copy
  off the host ([Scheduled backups](#scheduled-backups)). They hold Plex and MediUX tokens (Tunarr's included) and
  Kometa's API keys.
- Don't add services that mount the Docker socket, run privileged or use the host network without a documented
  reason; the policy check refuses them ([security.md](security.md)).
- Don't run an auto-updater (such as Watchtower) on these containers: it would replace the pinned, reviewed
  versions with whatever a tag points to today.

## Scheduled backups

`scripts/scheduled-backup.sh` takes a backup (`scripts/backup.sh`), copies it to another machine with rsync
(encrypted with age, when `BACKUP_AGE_RECIPIENT` is set), keeps only the newest few in both places and reports to an
Uptime Kuma push monitor. A systemd timer runs it nightly. Every setting is in the optional `backup.env`
([interfaces.md](interfaces.md#backupenv)). The backups hold every login and token: copy them only to a machine you
trust as much as this one, or encrypt the copy (step 3).

A nightly backup leaves out Plex's artwork and preview thumbnails, Kometa's artwork (its original posters and the
sets AURA saves for it included) and logs, and Tunarr's caches,
stream segments, own backup archives and live search index (their `backup.exclude`
labels, [interfaces.md](interfaces.md#labels)), so it is the databases and settings rather
than the whole of the apps' data: Plex is stopped for a few minutes, not for hours. A restore leaves those paths
alone, and on a new host Plex, Kometa and AURA re-create them, with a few steps by hand
([rebuilding.md](rebuilding.md#what-the-backup-doesnt-bring-back)).

1. **On the backup server**, create a folder for the backups and a user that can write only there and use rsync
   over SSH (on a Synology: a shared folder, a non-admin user with read/write on that folder only, rsync allowed
   under Application Privileges, SSH on, the rsync service on under File Services, and the user home service on so
   the user can have an `authorized_keys`). Whoever controls this host can delete or overwrite what it copied
   there, so keep older versions where the backup user can't reach them: snapshots of the folder, or a versioned
   copy of it made on the server after the nightly backup (on a Synology without Btrfs, a Hyper Backup task with
   rotation, into a folder the backup user has no access to). A recycle bin isn't enough: Synology's doesn't keep
   files deleted over rsync.
2. **On this host**, as the user who runs the stack, install rsync and curl (and pigz, which compresses the
   archives on every core instead of one; age, to encrypt the copy), and create a key used only for the backups,
   with an alias for it in `~/.ssh/config`:

   ```sh
   sudo apt install -y rsync curl pigz age
   ssh-keygen -t ed25519 -N '' -f ~/.ssh/homelab-helios-backup
   ```

   ```text
   Host backup-host
     HostName <the backup server's address>
     User <the backup user>
     IdentityFile ~/.ssh/homelab-helios-backup
     IdentitiesOnly yes
   ```

   Add the public key to the backup user's `~/.ssh/authorized_keys` on the server, prefixed with
   `restrict,from="<this host's address>"` (no shell or forwarding, and only from this host), then check that
   `rsync --list-only backup-host:/volume1/<folder>/` works without a password prompt.
3. **The encryption key** (optional, recommended), on another machine you trust (not this host):
   `age-keygen -o helios-backup.key`. It prints the public key (`age1...`). Keep the key file where you keep your
   other recovery secrets, such as a password manager, and never copy it to this host: without it no encrypted
   backup off the host can be read, and with it any of them can.
4. **Settings**: `cp backup.env.example backup.env && chmod 600 backup.env`, then set
   `BACKUP_REMOTE=backup-host:/volume1/<folder>`, `BACKUP_AGE_RECIPIENT=age1...` (the public key from step 3; leave
   it empty to copy the backups as they are) and, optionally, the retention, the space to keep free
   (`BACKUP_MIN_FREE_GB`, [below](#when-a-backup-doesnt-fit)) and `BACKUP_PING_URL`. For the ping, add
   a monitor of type **Push** in Uptime Kuma with a heartbeat interval of 25 hours, and copy its URL.
5. **Try it**: `scripts/scheduled-backup.sh`. Each service stops only while its own data is copied, and the
   archives are compressed after it has started again. With `BACKUP_AGE_RECIPIENT`, the copy off the host is one
   folder per backup holding only `backup.tar.age` and its `SHA256SUMS`; the backup itself stays readable here, in
   `BACKUP_DIR`.
6. **Schedule it**, with the systemd user units in [`deploy/systemd/`](../deploy/systemd/) (they expect the
   checkout at `~/homelab-helios`; edit both paths in the `.service` file if it's elsewhere). Lingering lets the
   timer run while you're logged out:

   ```sh
   mkdir -p ~/.config/systemd/user
   cp deploy/systemd/homelab-helios-backup.* ~/.config/systemd/user/
   sudo loginctl enable-linger "$USER"
   systemctl --user daemon-reload
   systemctl --user enable --now homelab-helios-backup.timer
   systemctl --user list-timers homelab-helios-backup.timer   # next run: 01:00, plus up to 5 minutes
   journalctl --user -u homelab-helios-backup                 # what the last runs did
   ```

   Kometa runs at 07:30 (`KOMETA_TIMES`), well after the backup's 01:00 start: the backup stops Plex and Kometa while
   it copies their data, and a backup usually takes under an hour but has taken five when something else loads the
   disk at the same time (a backup of the whole virtual machine, say). If you move either, keep them apart. A Kometa
   run while Plex is stopped finds none of its libraries and does nothing.

On a server that deploys with a pull agent ([upgrading.md](upgrading.md#following-main)), `scripts/backup.sh` and
`scripts/restore.sh` take the agent's lock before they stop anything and keep it until they finish, so a merge
can't be deployed in the middle of a backup or restore (a deploy's `docker compose up -d` would start the service
being copied). If a deploy is running, they wait for it (up to 30 minutes, then fail without stopping anything);
the agent skips its runs while they hold the lock and deploys the merge afterwards. Where the agent has never run,
there is no lock and they don't wait.

### When a backup doesn't fit

Before it stops any service, the backup checks that it will fit on the disk. It needs room for:

- the finished backup: as big as the last finished one in `BACKUP_DIR`;
- the largest service's data uncompressed, as each service is copied first and compressed afterwards;
- the encrypted copy, if there is one: about as big as the finished backup, and made in the system's temporary folder
  (`/tmp`). If that folder is on another disk, that disk is checked on its own;
- `BACKUP_MIN_FREE_GB` (default 20), which must stay free on each of these disks.

The first backup, and the first one after an upgrade from a version without this check, can't read those sizes from an
earlier backup. They add up the sizes of the files to back up instead, which can take hours on a slow disk; the
services keep running meanwhile.

If there's too little room, the backup fails with an error that gives the room needed and the room free, and the
monitor is told "down". Nothing was stopped, written or deleted. Old backups don't count as free space, because they
are deleted only after a new one has succeeded. To get backups going again, do one of these:

- free space on the disk the error names, or delete a backup folder you no longer need from `BACKUP_DIR` (one without
  a `SHA256SUMS` was cut off and is of no use);
- set a lower `BACKUP_MIN_FREE_GB` in `backup.env`. For a backup run by hand, which doesn't read `backup.env`, put it
  on the command line: `BACKUP_MIN_FREE_GB=5 scripts/backup.sh`;
- if the error is about the encrypted copy, make that copy on another disk. Some systems keep `/tmp` in memory, where
  20 GB may never be free. Create a folder that only your user can read, and set `TMPDIR` for the service
  (`backup.env` doesn't accept it):

  ```sh
  install -d -m 700 /path/on/a/bigger/disk
  systemctl --user edit homelab-helios-backup.service
  ```

  In the editor, add these lines and save. The next run uses them:

  ```ini
  [Service]
  Environment=TMPDIR=/path/on/a/bigger/disk
  ```

The encrypted copy's room is checked again just before it is made, as the disk may have filled during the backup. If
it no longer fits, the run fails, but the new backup stays in `BACKUP_DIR` and no old one is deleted. The check can't
promise that the disk never fills: something else may use the space while the backup runs.

### Restoring a copy

Restore a copy from the backup server as [rebuilding.md](rebuilding.md) describes; `scripts/restore.sh` verifies
its `SHA256SUMS` first, and a copy that was cut off has none yet, so it is refused. An encrypted copy is decrypted
first with the private key (`age -d -i helios-backup.key backup.tar.age | tar -x`), which gives the backup directory
`scripts/restore.sh` reads; check the copy's `SHA256SUMS` before that (it is sent last, so a copy that was cut off
has none), as [rebuilding.md](rebuilding.md#an-encrypted-backup) shows.

## Uninstalling

```sh
docker compose down          # stops and removes the containers and the stack's network
```

The data directories under `CONFIG_ROOT` (Plex's cache and transcode directory included) and the media library are
left untouched. Remove them by hand if you no longer want the services' data. To remove the server from your Plex
account as well, do it in Plex's account settings on plex.tv.

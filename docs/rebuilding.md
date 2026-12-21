# Rebuilding the host

How to bring the stack back on a new or wiped machine from a backup made by `scripts/backup.sh`
([upgrading.md](upgrading.md#backing-up)), with every service's settings and history as they were.

You need: the backup directory (copied off the old host), **the age private key** it was encrypted to if the copies
off the host are encrypted (`BACKUP_AGE_RECIPIENT`), this repository, and access to the media library.

## An encrypted backup

A copy encrypted with age (the folder holds only `backup.tar.age` and `SHA256SUMS`) is opened on the machine that
holds the age private key, never on the backup server or the new host. Copy it there from the backup server (with an
SSH alias for the backup user, as in [installing.md](installing.md#scheduled-backups) step 2) and check it: a copy
that was cut off has no `SHA256SUMS` (it's sent last), so take the one before. Then decrypt it, which gives the
backup directory as it was written on the old host, and copy that to the new host: it is the `/path/to/backup` of
steps 4 and 5.

```sh
rsync --list-only backup-host:/volume1/<folder>/      # the backups, named <date>-<time>
rsync -rlpt backup-host:/volume1/<folder>/<date>-<time>/ ~/sealed/
cd ~/sealed && sha256sum -c --quiet SHA256SUMS && cd -
(umask 077 && age -d -i helios-backup.key ~/sealed/backup.tar.age | tar -x -C ~)   # ~/<date>-<time>/
rsync -rlpt ~/<date>-<time>/ <you>@<the new host>:restore/
rm -rf ~/sealed ~/<date>-<time>
```

Keep `~/restore` on the new host private: it holds every login and token.

## 1. The operating system

Install a 64-bit Linux server; the reference is **Ubuntu 24.04 on amd64**. If it's a virtual machine, pass the
GPU through to it first. Then:

```sh
sudo apt update && sudo apt full-upgrade -y
sudo apt install -y unattended-upgrades git
```

Give the machine the same address the old one had (or update everything that reaches it by address: reverse
proxy hosts, port forwards for Plex's remote access, monitoring, anything that reads Tautulli's or Plex's API).

Mount the media library at the same host path as before (`MEDIA_PATH` in the backup's `.env`).

## 2. The GPU driver

An Intel GPU needs nothing here: the kernel's i915 (or xe) driver runs it with the firmware in Ubuntu's
`linux-firmware`, and step 3 needs only Docker. Use `compose.intel.yaml` in step 4
([installing.md](installing.md#the-gpu-at-boot) when the GPU can change between boots). The rest of this step is
for an NVIDIA GPU.

Install the NVIDIA driver as a DKMS build, for example the headless server branch
(`sudo apt install nvidia-headless-<branch>-server nvidia-utils-<branch>-server`; `ubuntu-drivers list --gpgpu`
shows the branches), then reboot and check it with `nvidia-smi`.

Then keep the driver out of unattended upgrades. An update replaces the driver's libraries at once but its kernel
module only at the next reboot, and until then every new GPU container, Plex's included, fails with
"driver/library version mismatch". From the repository (step 4), or with the file fetched from GitHub:

```sh
sudo install -m 644 deploy/apt/51unattended-upgrades-nvidia /etc/apt/apt.conf.d/
apt-config dump Unattended-Upgrade::Package-Blacklist     # lists "^nvidia-" and "^libnvidia-"
```

Kernel updates still install unattended: DKMS builds the installed driver's module for each new kernel. Update
the driver yourself in a quiet window and reboot straight after (`sudo apt update && sudo apt upgrade && sudo
reboot`); the NVIDIA Container Toolkit's `nvidia-cdi-refresh` (step 3) regenerates the GPU's CDI spec for the new
driver by itself. The rule doesn't cover a driver installed as prebuilt kernel modules (`linux-modules-nvidia-*`),
whose versions follow the kernel's.

## 3. Docker and the NVIDIA Container Toolkit

Install Docker Engine and the Compose plugin from Docker's own repository, following
[docs.docker.com/engine/install/ubuntu](https://docs.docker.com/engine/install/ubuntu/) (Docker Engine 29.2 or
later, Compose 2.24 or later). Then the
[NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html),
1.18 or later. Docker 29.2+ gives containers the GPU through CDI with the toolkit's `nvidia-cdi-hook` and the CDI
spec its `nvidia-cdi-refresh` keeps current; an older Engine uses the NVIDIA runtime hook, and Plex then loses the
GPU at every `systemctl daemon-reload` ([installing.md](installing.md#the-gpu-and-docker-292)).

```sh
sudo nvidia-ctk runtime configure --runtime=docker && sudo systemctl restart docker
nvidia-ctk cdi list                               # nvidia.com/gpu=all: the CDI spec Docker uses for the GPU
docker run --rm --gpus all ubuntu nvidia-smi      # the GPU is visible to containers
sudo usermod -aG docker "$USER"                   # equivalent to root on the host; log in again
```

Don't install an auto-updater such as Watchtower ([installing.md](installing.md#running-it-securely)).

## 4. The repository and settings

```sh
git clone https://github.com/HoneyBearTech/homelab-helios.git && cd homelab-helios
git checkout vX.Y.Z      # the release the backup was taken with, or newer; verify it (verifying-releases.md)
cp /path/to/backup/env/.env .env && chmod 600 .env
```

A server that follows `main` ([upgrading.md](upgrading.md#following-main)) stays on `main` here instead
(skip the `git checkout`), and gets its pull agent back once the stack is healthy.

Copy any `<service>.env` (`tunarr.env` among them) from the backup's `env/` the same way (mode `600`); Plex's claim token isn't needed,
since the restored server is already claimed. Edit `.env` if the new host's paths differ (but keep the media
library's container path; `CONFIG_ROOT` never inside `/var/lib/docker/volumes`,
[installing.md](installing.md#where-data-lives)). A backup's `.env` from before `CONFIG_ROOT` has per-app path
settings instead: add `CONFIG_ROOT` and drop those; `scripts/restore.sh` puts each archive where `compose.yaml` mounts
it now. Create the data directories under `CONFIG_ROOT` as your user ([quick start](quick-start.md), step 3), and put
the Dozzle agent's certificate and key back from your password manager, owned by root
([installing.md](installing.md#dozzles-certificate)): they aren't in the backup, and without them the restore can't
create the agent's container. Then:

```sh
docker compose config --quiet && docker compose pull
```

## 5. Restore and start

```sh
scripts/restore.sh /path/to/backup    # verifies SHA256SUMS, creates the containers, asks first
docker compose up -d --wait           # waits until every service reports healthy
docker compose ps
```

Then sign in to each service: Plex should list its libraries and watch history under the same server name,
transcode on the GPU, and show up in Plex apps without being added again; Tautulli should show its history and
reach Plex. Plex rebuilds its cache by itself. Tunarr (port 8000) should list its channels and its Plex
source, and a channel should play; a server with a new address needs the tuner in Plex's Live TV updated.

For an NVIDIA rebuild, check that Plex keeps the GPU through a systemd reload (as apt and unattended-upgrades
run one):

```sh
sudo systemctl daemon-reload
docker exec plex nvidia-smi -L        # still lists the GPU; "Failed to initialize NVML" means Docker is older than 29.2
docker exec tunarr nvidia-smi -L      # Tunarr's too
```

For Intel or CPU rebuilds, use the corresponding [quick-start setup checks](quick-start.md): verify Intel’s
render node and override, or CPU operation without a GPU override. NVIDIA’s `nvidia-smi` check does not apply.

### Kometa's artwork

The backup has Kometa's settings and cache, but not its artwork: the sets AURA saved for it (`aura/`), the original
posters it saved before putting overlays on them (`overlays/`) and its downloads (`assets/`). Plex's own artwork isn't
in the backup either. On a new server, put it back in this order, before Kometa's next run (`KOMETA_TIMES`):

1. Stop Kometa: `docker compose stop kometa`.
2. In AURA, open the saved items, choose **Select All**, then **Force Redownload**, and wait until the Download Queue
   is empty. Do the same for the saved collections. AURA downloads the latest version of each set: one that was changed
   or removed on MediUX since doesn't come back as it was.
3. Move Kometa's cache aside: `config.cache`, `config.cache-wal` and `config.cache-shm` in
   `CONFIG_ROOT/kometa/config`. It records which images Kometa already sent to Plex, and Kometa skips those, although
   the new Plex no longer has them. Kometa makes a new cache, so its first run takes longer.
4. Start Kometa: `docker compose up -d kometa`. Each library gets its overlays at its next scheduled run (some run
   weekly: `schedule_overlays` in `kometa/config.yml`).

For a poster with an overlay and neither a set from AURA nor a saved original, Kometa 2.5.5 takes a clean poster from
Plex, or else from TMDb, and saves that as the new original. A poster picked by hand in Plex can come back as the
default one: pick it again. If that finds no poster, Kometa can't remove or redo that item's overlay.

A restore on the same server leaves these folders as they are, so none of this is needed there. If only they were
lost, and Plex still has its artwork, do steps 1, 2 and 4.

## What the backup doesn't bring back

- **The Dozzle agent's certificate and key** (`CONFIG_ROOT/dozzle/certs`): never backed up; they come from your
  password manager (step 4).
- **Plex's artwork and preview thumbnails**: left out of backups. Plex shows blank posters until it fetches them
  again (refresh the libraries' metadata); sets applied in AURA have to be applied again there; Plex regenerates
  preview thumbnails in its scheduled tasks.
- **Kometa's artwork**: its downloaded assets, the sets AURA saved for it and its original posters are left out of
  backups ([above](#kometas-artwork)). A poster picked by hand can be lost.
- **Kometa's logs**: left out of backups.
- **Tunarr's caches and stream segments**: left out of backups; Tunarr makes them again.
- **Tunarr's live search index** (`data.ms`): left out of backups, while its snapshot (`ms-snapshots/`, which Tunarr's
  search engine writes every four hours) is kept. On a new host, where `data.ms` is missing, Tunarr restores the index
  from the snapshot as it starts; with no snapshot yet, it starts an empty one (rescan the libraries in Media
  Sources, also if search comes back empty). A restore over an existing data folder leaves the `data.ms` there, which
  is newer than the restored database: if search then shows the wrong things, stop Tunarr, delete `data.ms` and start
  it, and it's restored from the snapshot.
- **A moved-aside search index** (`data.ms.broken-<timestamp>`): Tunarr renames a damaged `data.ms` to this (after a
  power loss, say) and never deletes it. Delete any such folder in `CONFIG_ROOT/tunarr/config`: Tunarr rebuilds the
  index, and the backup, which doesn't leave these folders out, would copy it at its full apparent size.
- **Tunarr's own backup archives** (`backups/` in its data): not copied by the stack's backup.
- **The media library**: it lives on its own storage, protected there.
- **Host settings**: the static address, the GPU passthrough, the network share's mount, SSH keys, monitoring
  agents.
- **Other machines' view of this one**: reverse proxy hosts, DNS records, router port forwards, anything that
  reaches Helios by address.
- **Services from other projects** on the same host: restore them from their own backups.

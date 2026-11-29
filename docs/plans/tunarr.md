# Plan: add Tunarr to the stack

## What Sean asked for

"Add Tunarr to the homelab-helios stack": run Tunarr next to Plex, using the NVIDIA GPU for transcoding the way
Plex does.

## What we found

- Tunarr builds live-TV channels out of the Plex library and offers them as an HDHomeRun-style tuner (a network TV
  tuner that Plex's Live TV can add by address) plus M3U and XMLTV links (a channel list and a TV guide that other
  players can load), all on one port (8000). It reads from Plex through Plex's API with a token entered in
  Tunarr's own web page, so no secret goes into this repository. It never changes Plex or the media.
- The current release is 2026.11.3, under the Zlib licence (OSI-approved). One image covers NVIDIA, Intel and CPU
  transcoding. It runs as root by default and has no health check of its own. Nobody upstream has tried it with
  this stack's hardening (no extra Linux permissions, a read-only image, running as the stack's own user rather
  than root), so the smoke test (CI starting the whole stack from scratch) has to prove it.
- Every service here must start and turn healthy in CI, which has no GPU, so the GPU settings go in the GPU
  override file (`compose.gpu.yaml`), as Plex's do. `scripts/select-gpu.sh` (which picks the GPU override at boot)
  recreates only Plex when it switches GPU, so Tunarr would keep the old GPU settings after a switch.
- Tunarr's database can't be rolled back across some upgrades, and today a merged image update deploys
  automatically within minutes.
- When a data folder doesn't exist yet, Docker creates it owned by root. An app that doesn't run as root can't
  write to it. CI's smoke test creates its folders in advance, so it wouldn't catch this on Helios.

## What we'll change

1. **`compose.yaml`: a new `tunarr` service.** Pinned to release 2026.11.3 by its tag and full digest
   (`chrisbenincasa/tunarr:2026.11.3@sha256:2652fda0d1058975e586916c32943562dd846cc13416fec727ac7aee181825d9`).
   - Hardened like the others: no extra Linux permissions and no way to gain them.
   - Aiming for a read-only image running as the stack's user (`PUID:PGID` in `.env`), like AURA and Kometa. If the
     smoke test proves the image can't run that way, we take the smallest step back (for example root, but still
     with no extra permissions), with a comment saying why.
   - Its data in `CONFIG_ROOT/tunarr/config` (mounted at `/config/tunarr`) and port 8000.
   - A health check on its version page, and the usual autoheal labels (restart it if it hangs).
   - A `backup.exclude` label for the folders inside its data that it rebuilds by itself (its cache and its
     search-index snapshots), after checking what each holds. Its database, settings and channel line-ups are
     backed up.
   - No media mount: Tunarr streams through Plex.
   - *Checked by:* `make check` (the stack's policy check), `make test`, the smoke test.
2. **`compose.gpu.yaml`: the NVIDIA GPU for Tunarr.** The same two parts Plex has there: the GPU reservation and
   the two `NVIDIA_*` settings that turn on video encoding and decoding. On the backup Intel GPU
   (`compose.intel.yaml`), Tunarr uses the CPU. Giving it the Intel GPU would need a new host-specific setting,
   because its image has no start-up step that grants access to the device. `compose.cpu.yaml` stays empty.
   *Checked by:* the policy check CI runs with each override file.
3. **`scripts/select-gpu.sh`: recreate Tunarr too** when the GPU changes, so it doesn't keep a GPU the host no
   longer has. Its messages, its boot unit's description (`deploy/systemd/homelab-helios-gpu.service`) and its tests
   (`tests/test_select_gpu.py`) are updated to match. The GPU metric it writes for Argus keeps its name and labels;
   only its description text changes. *Checked by:* `make test`.
4. **Tunarr is updated by hand.** A rule in `renovate.json`, like Plex's: Tunarr updates come as their own pull
   request and are never merged automatically, so each upgrade can be preceded by a backup. *Checked by:* running
   Renovate's config validator locally (CI doesn't run it), and checking the rule's name matches the image.
5. **Tests.** Tunarr's data folder added to the data-mount test (`tests/test_settings.py`) and a placeholder folder
   for the smoke test (`tests/smoke/config-root/tunarr/config/`). *Checked by:* `make test`, the smoke test.
6. **Docs, so they match the stack.** Each place that lists the services, ports, data folders, GPU users, LAN-only
   web pages, secrets or hand-updated images gets Tunarr:
   - README;
   - `docs/architecture.md`: Tunarr reads from Plex; Plex's Live TV and other players read Tunarr's tuner;
   - `docs/interfaces.md`, `docs/security.md` and `docs/assurance-case.md`. Port 8000 has no login by default and
     must stay on the LAN. Tunarr's data holds its Plex token;
   - `docs/installing.md` and `docs/quick-start.md`: the folder to create; connecting Tunarr to Plex; adding its
     tuner in Plex's Live TV, which needs Plex Pass;
   - `docs/upgrading.md`, `docs/dependencies.md` and `GOVERNANCE.md`: Tunarr, like Plex, is updated by hand, with a
     backup first;
   - `docs/rebuilding.md`: checking Tunarr after a restore, and what its backup leaves out;
   - `.env.example` comments;
   - `CHANGELOG.md`: an "Upgrading" note that the Tunarr folder must exist, owned by the stack's user, before this
     is deployed.
   - The team records the job in `docs/roadmap.md`, `docs/pass-map.md` and `docs/decisions-log.md`.
   - *Checked by:* `make lint` and review.

## What Sean does

- **Before merging:** create Tunarr's data folder on Helios, owned by the stack's user (one command, given in the
  final report). Without it Docker creates it owned by root, and Tunarr can't write its data.
- **After merging (about two minutes later it's running):** open Tunarr's page on port 8000, add Plex as a source,
  and, if wanted, add the tuner in Plex's Live TV. The team then checks on Helios, read-only, that Tunarr sees the
  GPU (`docker exec tunarr nvidia-smi -L`). Sean confirms one channel plays.

## Who's on it

Researcher (done), Engineer, QA, Security Officer, Auditor, a second security review (the change opens a new
network port and adds a new image), and a plain-English check of the final report.

## Risks

- **It starts on Helios as soon as this merges** (the server follows `main`). It starts empty, with no channels.
- Port 8000 has no login by default. Like the other apps' ports, it must stay on the LAN. Tunarr's own settings can
  add a login.
- **GPU transcoding isn't tested before it reaches Helios:** CI has no GPU, and the smoke test starts Tunarr with no
  channels. It's proven only by the check after deploy. If it fails there, Tunarr still works on the CPU, more
  slowly.
- The GPU and its 4 GB of memory are shared with Plex. A busy Plex and a watched Tunarr channel at the same time
  compete for it.
- The hardening may need a step back if the image insists on root or on writing to its own files. The smoke test
  will tell.
- The image is large (it includes FFmpeg and a search engine), so the first pull takes a while.

## Out of scope

- Setting up channels, Plex as a source, or Plex's Live TV. Those are done in the apps and live in their data.
- A read-only media mount for Tunarr's "stream from disk" mode. It can be added later if streaming through Plex
  isn't good enough.
- The Intel GPU for Tunarr (see step 2).
- Making Tunarr optional (a Compose profile). That's the roadmap's "optional services" item and would need CI
  workflow changes.
- Auto-discovery of the tuner on the network, which needs host networking. Plex adds it by address instead.

## What changed during the build

Two of the risks above turned out wrong, and reviews added work the plan didn't list. The shipped docs describe
the real behaviour:

- **The login:** Tunarr's web page has no login setting. Tunarr turns on a login only from two environment values,
  which the stack now takes from an optional `tunarr.env` (template `tunarr.env.example`). With it on, the web page
  and its API need the login; the tuner, streams, channel list, guide and artwork stay open, so Plex's Live TV keeps
  working.
- **The CPU:** Tunarr uses the GPU only once its transcoding config is set to "Nvidia (CUDA)". With that config and
  no NVIDIA GPU (the backup Intel GPU, or none), its channels don't play until the config is switched to
  "Software (no GPU)". `scripts/select-gpu.sh` warns when this happens.
- **Backups:** besides the cache, they leave out Tunarr's stream segments, its own nightly backup archives and its
  live search index, which can look as large as 2 TB; the index's snapshots are kept, and Tunarr rebuilds the index
  from them. `scripts/backup.sh` warns about a damaged index Tunarr moved aside.
- **Security docs** state what anyone who reaches port 8000 can do without the login (change any setting, which lets
  them run commands inside Tunarr's container, and read the Plex token it holds).

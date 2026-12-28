# Decisions log

Why things in homelab-helios are the way they are: each entry gives the
decision, the reason, what was considered and not done, and review findings
that were declined, with why. Newest first. What shipped when is in the
[pass map](pass-map.md).

## 2026-12-28: take Renovate's weekly group in our own PR, after a backup

Job `helios-weekly-updates` (#134).

**Decision.** Carry #129's updates (as its head had them, `c6a7ada`) in one PR with the script fix its checks
needed, and leave the merge to the maintainer, after a backup, because AURA v1.4.2 migrates its database one way.
AURA stays on Renovate's automatic merge for later updates (the plan asked; no change was requested).

**Why.** #129 failed only because ShellCheck 0.12 flags `cmd | grep -q` under `pipefail` (SC2337); the script fix
must land with the tool update. Merging #129 as it was would have deployed AURA's migration with no backup step.
#129 moved from AURA v1.4.1 to v1.4.2 during the work (v1.4.2 adds no migration); the newer head was used.

**How the scripts changed.** Each command's output is saved, with `|| fail "<message>"`, before `grep` reads it.
In `shared()` a `grep` that finds nothing (status 1) is normal and any other status stops the test. The
candidate check keeps its order: the cheap checks, then `/run/secrets/`, and only then the data mounts.

**Release notes.** No setting, port or health check in `compose.yaml` had to change. AURA saves a copy of its
database before each of its six migration steps and, from its code, carries on starting if one fails, so its
log is worth reading after the deploy. The Dozzle hub (in homelab-hyperion) is pinned to a test build; the
protocol only gained optional fields, so it needs nothing for this change.

**Review findings.** Fixed: a `grep` error in `shared()` was swallowed by `|| true` and could pick a shared
service for removal; the first rewrite ran `data_mounts` before the `/run/secrets/` check. Not done here: the
`grep -q` calls used directly as `if` conditions still treat a `grep` error as "no match", as before (roadmap).
None declined.

## 2026-12-28: pin Plex build ls339

Job `helios-plex-ls339` (#133).

**Decision.** Pin `lscr.io/linuxserver/plex:1.43.6.11212-fa660d0cd-ls339` by its index digest.

**Why.** #64 proposed the newest build; `ls337` to `ls339` are rebuilds of the same Plex version as
`ls336`, and `ls339` is the newest and `latest`. Its release lists no linuxserver.io changes of its own.

**Review findings.** Fixed: the plan's shortened digest had two characters swapped. Not done here: a
comment above Plex's image line in `compose.yaml` still says Dependabot can't read Plex's tags; the
repo uses Renovate now (wording only, left for a later change). None declined.

## 2026-12-17: Kometa's artwork stays out of the backup

Job `kometa-backup-size`.

**Decision.** Kometa's `backup.exclude` label also lists `aura/` (the artwork AURA saves for Kometa),
`overlays/` (the original posters Kometa saves before it puts an overlay on them) and `logs/`, beside
`assets/`. The maintainer chose this knowing what a restore loses.

**Why.** Measured on the server, `aura/` was 18.3 GB, `overlays/` 15.4 GB and `logs/` 1.1 GB; everything
else that was backed up was about 0.1 GB. Together they made a 33.1 GB archive, more than half of the
whole backup, and kept Kometa stopped for over four hours. AURA can download its sets again (Force
Redownload). Without an original poster Kometa 2.5.5 takes a clean one from Plex, or else from TMDb.

**The cost.** A poster picked by hand in Plex can come back as the default one, a set changed or removed
on MediUX doesn't come back as it was, and a rebuild has steps by hand
([rebuilding.md](rebuilding.md#kometas-artwork)). Kometa's documentation says it can't remove overlays
without the saved originals; its code tries Plex and TMDb first.

**Turned down.** Keeping the originals, which would have left an archive of about 15 GB. Leaving out
`config.cache` too: it is small, and useful when Kometa is restored on the same server.

## 2026-12-16: Renovate gets all of Monday, and app majors wait

Job `renovate-all-monday`.

**Decision.** Renovate's `schedule` covers the whole of Monday instead of before 06:00
America/Chicago. New major versions of the services are no longer merged by Renovate (`automerge` is
false for them); their pull requests wait for the maintainer. This replaces the earlier decision to
merge majors automatically.

**Why.** A schedule only says when Renovate may open pull requests; the hosted app decides when it
runs, every few hours for an active repository and about once a day for one where no Renovate pull
request has merged yet. A window of a few hours was missed, in some weeks or every week, and the
updates stayed on the Dependency Dashboard as "Awaiting Schedule". With the window fixed, the
waiting majors would otherwise have merged unattended, and a major can migrate data one way.

**Turned down.** No schedule at all: updates would arrive, and deploy, on any day instead of once a
week.

## 2026-12-16: a backup that won't fit doesn't start

Job `backup-space-check` (#121).

**Decision.** `scripts/backup.sh` refuses to start unless the disk has room for
the finished backup, the largest service's data uncompressed, the scheduled
backup's encrypted copy if it is made on the same disk, and `BACKUP_MIN_FREE_GB`
(default 20) on top. Sizes come from the newest finished backup in the same
folder; what it doesn't say is measured from the data.

**Why.** A full disk damages the services: they lose what they are writing. The
check is in `backup.sh`, not only in `scheduled-backup.sh`, because a backup by
hand fills the disk just the same. The last backup is used because measuring the
data is slow on a busy disk. The uncompressed size is recorded (`SIZES`) because
it can't be derived: databases can shrink to a small part of their size. The
needs are added up although the uncompressed and the encrypted copy don't exist
at the same moment: simpler, and wrong only on the safe side.

**Not done.** Deleting old or unfinished backups to make room. Guessing the
uncompressed size as "as much again as the backup" when `SIZES` is missing (in
the plan's first draft): too little for databases, so it is measured instead.

**Declined findings.**
- Measuring tolerates every error on a single file, not only a vanished one, so
  an unreadable folder would be counted too small: the archive step reads the
  same files as the same user, so a lasting error fails the backup itself.
- Two disks that report the same name (two `tmpfs`) count as one: this only
  refuses too often, never too late. Two ZFS datasets that share their free space
  count as two: not this stack's setup, and the second check, right before the
  encrypted copy, sees the space that is really left.
- A wrong `BACKUP_MIN_FREE_GB` stops the scheduled backup without a "down"
  report, like every other wrong line in `backup.env`: the monitor still alerts
  when the next "up" is overdue. The same goes for a run stopped from outside
  (`systemctl stop`), which also was so before. Both are on the roadmap.
- The plan names the incident that led to this job: it gives no address, size or
  secret, and explains why the check exists.

## 2026-11-29: no Stream path step for Tunarr

Job `tunarr-stream-path-docs` (#109). Corrects the entry below: "streams in
Direct mode (Settings → Plex → Stream path)".

**Decision.** The docs tell operators there is nothing to set for Tunarr to read
files from `/media`, and point to the Plex source's Path Replacements (Settings →
Sources) for setups where Plex and Tunarr see files at different paths.

**Why.** Tunarr 2026.11.3 has no Plex settings tab or Stream path setting; it
reads a file from disk whenever the path Plex reports exists in its container,
and otherwise downloads it from Plex. On Helios, after #108, a test transcode
read the `/media/...` file directly and finished cleanly.

**Not done.** Editing the #108 plan, pass-map entry and decision above: they
record that job as it was; this entry corrects them.

## 2026-11-29: Tunarr reads the media library, read-only

Job `tunarr-direct-media` (#108). Replaces "No media mount (it streams through
Plex)" in the entry below.

**Decision.** Tunarr mounts the media library at `/media`, read-only, and
streams in Direct mode (Settings → Plex → Stream path), reading the files itself
instead of downloading them from Plex. No backup-skip label for that mount.

**Why.** Plex 1.43.5 answers Tunarr's downloads (`/library/parts/...`) with HTTP
500: it treats each one as a playback session from an unknown player, finds no
way to play the file for it, and fails, so every channel stopped at Tunarr's
error screen. Direct mode opens the path Plex reports, which only works with the
library at Plex's own path. Read-only because Tunarr only reads. The backup and
restore scripts handle read-write mounts only (`data_mounts` in
`scripts/lib.sh`), so a read-only mount is already left alone; a skip label
would also break the smoke test, which writes a marker into every skipped
folder. The new exposure (with Tunarr's login off, whoever can change its
settings can also read the library files) is small next to what that person
already has (commands in the container, Plex's token) and is documented; the
login closes it. The mount is in Compose's long syntax: in the short one, the
CI smoke test's `config --no-interpolate` (on the runner's older Compose) read
the colons inside `${MEDIA_PATH:?...}` as separators and failed on `:ro`.

**Not done.** Waiting for a Plex fix (no published report found; Direct mode
keeps working either way). A path mapping for libraries outside `/media` (none
on Helios). Tunarr's habit of writing the Plex token into its error logs: on the
roadmap.

**Declined findings.**
- A backup-skip label for Tunarr's `/media` (in the first draft of the plan):
  not needed, and it breaks the smoke test (above). Dropped before approval.
- The new media-mount test recognises only `${MEDIA_PATH...}` sources, so a
  mount written another way would slip past it: such a source already fails
  `test_each_apps_data_mounts_come_from_config_root`, which allows only
  `CONFIG_ROOT`, the media path, the Docker socket and `kometa/` files.
- The mount is read-only but not recursively: no mount is nested under the
  library, so there is nothing for it to miss.

## 2026-11-29: add Tunarr

Job `tunarr` (#106).

**Decision.** Tunarr runs in this stack, always on, next to Plex. It only reads
Plex through Plex's API, so it is a media service of this server, not one of
"the other services" the roadmap keeps out. No media mount (it streams through
Plex). The NVIDIA GPU in `compose.gpu.yaml`, as Plex's; on the Intel GPU it uses
the CPU. Hardened like AURA and Kometa: a read-only image as `PUID:PGID` with no
capabilities, which needed `HOME=/tmp`, an executable `/tmp` (capped at 1 GB) for
the SQLite library it unpacks, and a `/tunarr/dumps` tmpfs for its search engine.
An optional login through `tunarr.env`, the way `plex.env` and `autoheal.env`
work. Updated by hand, like Plex.

**Why.** The owner asked for Tunarr on Helios with GPU transcoding. Its database
can't always be rolled back across upgrades, so updates aren't merged
automatically. Without the login, its management API lets anyone who reaches it
change the ffmpeg path, and so run commands in the container and read the Plex
token. The login closes that, and the docs say so plainly.

**Not done.** A Compose profile (the roadmap's "optional services" item; it
needs CI workflow changes). A media mount for "stream from disk". The Intel GPU
for Tunarr (needs a host-specific group setting). Tuner auto-discovery (needs
host networking).

**Review findings.** Fixed: the live search index (sparse, apparent size up to
about 2 TB) and Tunarr's own backup archives were in the stack's backup; the docs
understated what port 8000 allows; a GPU failover silently stopped a
CUDA-configured Tunarr; a failed recreate gave no recovery hint; `/tmp` had no
size cap; service lists and CPU wording. Declined:
- Bind port 8000 to the host's loopback: Plex and players reach the tuner by LAN
  address, and every service here publishes its port the same way.
- "Upstream Tunarr has no basic auth": wrong; it does, through two environment
  values (now `tunarr.env`).
- Feed the login to the health check through stdin instead of `curl -u`: the
  password shows briefly in the container's process list, but on a single-admin
  host it is already in the container's environment, like the other env files.
  Kept on the roadmap.
- Remove the `NVIDIA_*` lines from `compose.gpu.yaml` (the image sets them too):
  kept to match Plex.
- Make `/tmp` non-executable: the app can't load its SQLite library without it.

## 2026-11-20: Renovate merges its own pull requests

Job `renovate-automerge` (#101).

**Decision.** Renovate merges its pull requests itself once every check passes,
majors included; new versions wait 3 days, security fixes and image rebuilds
don't, on the model homelab-atlas already uses. Kept manual: Plex stays manual
(its own pull request). `platformAutomerge` is true.

**Why.** The owner asked for every repo with Renovate to merge its updates
automatically (2026-11-20) and chose this model, majors included, over keeping
majors manual.

**Not done.** Repository settings and branch rules (owner only) and workflows
are unchanged. A group merges automatically only when every update in it may, so
each manual exception gets its own pull request.

**Review findings.** Fixed: stale docs that still promised a manual review or
named Dependabot, and (where it applied) exceptions that sat inside the update
group. None declined. Docs that still named Dependabot for the update flow now
say Renovate.

## 2026-11-20: pin Kometa v2.5.5 by hand

Job `kometa-2-5-5`.

**Decision.** Pin `kometateam/kometa:v2.5.5` by its index digest, as #77 did
for v2.5.4.

**Why.** It is the newest release; the weekly watch validated `kometa/`
against it. Renovate had queued it in its scheduled group, not yet opened.

**Not done.** Waiting for Renovate's group (it bundles unrelated updates).
`docs/kometa.md` still says Dependabot proposes Kometa updates; left for a
docs pass (roadmap).

**Review findings.** The code audit showed the `genre.yml` change is to the
poster map, not to which items join a collection; the plan and changelog were
corrected. None declined.

## 2026-11-20: pin Plex build ls333, not the ls332 the issue named

Job `plex-ls333`.

**Decision.** Pin `lscr.io/linuxserver/plex:1.43.5.11079-b3b13e506-ls333` by
its index digest.

**Why.** #64 named `ls332`, but linuxserver.io published `ls333` after the
weekly watch ran; it is the newest build and `latest`. Both are rebuilds of the
same Plex version with updated base packages.

**Not done.** Pinning `ls332` as written (already superseded).

**Review findings.** None declined.

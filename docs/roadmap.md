# Roadmap

Where homelab-helios is going over roughly the next twelve months (from October 2026). Plans change; this
file changes with them, in the same pull request.

## Now: the stack in git

- Done: the checks, backup and restore scripts, smoke test, release signing and project policies, ported from
  the sibling homelab stacks: backups skip the media library, and the smoke test runs without a GPU.
- Done: `compose.yaml` with Plex, Tautulli, AURA, Kometa and ImageMaid, every image pinned by tag and digest for `linux/amd64`, a
  health check for each service and autoheal (behind a filtering socket proxy) to restart one that turns
  unhealthy, the GPU for Plex as an optional override,
  Dependabot proposing updates.
- Done: the smoke test against the real stack in CI, and the weekly image scan with its first triage
  ([dependencies.md](dependencies.md#current-findings)).
- Done: Kometa Quickstart as an on-demand config editor (not started with the stack, no login, LAN only while it
  runs).
- Done: Kometa's configuration in `kometa/`, with every secret as a placeholder (a test enforces it), mounted
  read-only into Kometa, and validated in CI with the pinned Kometa and its JSON schemas (a required check, so
  a Kometa update that rejects it doesn't merge), and a weekly watch for new Kometa releases that keeps one issue
  with what changed upstream ([kometa.md](kometa.md)).
- Done: first release (0.1.0) before Helios switches over, so the server is first deployed from a signed, verified
  version.
- Done: Helios runs the stack from a checkout of this repository, on the existing data, ports and library paths,
  so nothing that reaches the server noticed: Plex kept its libraries, watch history and identity, and players
  didn't need to find it again. It first ran a release tag; since October 2026 it follows `main`, which a pull
  agent deploys within minutes of each merge ([upgrading.md](upgrading.md#following-main)).
- Done: Tunarr, live-TV channels from the Plex library on the NVIDIA GPU, hardened like the other apps, with an
  optional login and updated by hand ([installing.md](installing.md#tunarr)). It reads the media library itself,
  read-only, as Plex refuses its downloads.

## Next: safe upgrades and rebuilds

- Done: scheduled backups copied off the host (`scripts/scheduled-backup.sh`, a systemd timer), reported to Uptime
  Kuma.
- Done: deploys by a pull agent that follows `main`, which never overlap a backup or restore (both hold the agent's
  lock while they run).
- Done: a backup that won't fit on the disk is refused before it stops anything
  ([installing.md](installing.md#when-a-backup-doesnt-fit)).
- Parked: rehearse the documented rebuild ([rebuilding.md](rebuilding.md)) on a scratch machine, including the GPU
  driver and the NVIDIA Container Toolkit (not planned for now).

## Later

- `docs/kometa.md`: say Renovate, not Dependabot, proposes Kometa updates. `compose.yaml`'s header comment says
  Dependabot too.
- Tunarr on the Intel GPU: its image has no start-up step that grants a device's group, so it needs a host-specific
  group setting (today it uses the CPU there, with a "Software (no GPU)" config).
- Tunarr's health check passes the optional login to `curl` on its command line; reading it from a file or stdin
  would keep it out of the container's process list.
- Tunarr writes the Plex token in plain text into the ffmpeg error logs it keeps in `logs/` when a video fails to
  play (the command line is masked, ffmpeg's own message isn't), and backups copy them: report it upstream, and
  consider leaving those logs out of backups.
- `scripts/scheduled-backup.sh`: report "down" for a mistake in `backup.env`, and when the run is stopped from outside
  (`systemctl stop`), too. Today the monitor alerts only once the next "up" is overdue.
- `CHANGELOG.md`: an older entry links `docs/quickstart.md`, since renamed `docs/kometa-quickstart.md`.
- Tighter container settings where the images allow it (non-root users; read-only roots for Plex and Tautulli).
  Dropped capabilities and `no-new-privileges` are in place on every service, and read-only roots on the others
  ([security.md](security.md#hardening)).
- Optional services as Compose profiles, so a smaller installation can leave them out.
- `scripts/smoke-test.sh`: the `grep -q` calls used directly as `if` conditions (in `shared()` and the
  `/run/secrets/` check) treat a `grep` error as "no match". They read saved text, so this needs a failure of `grep`
  itself.
- `renovate.json`: `minimumReleaseAgeBehaviour: timestamp-optional` lets an image whose registry gives no release
  date skip the three-day wait (AURA v1.4.2 was proposed the day it came out). Decide whether to require the date.
- The Dozzle hub (homelab-hyperion) is pinned to a test build from 2026-11-11; moving it to v11.6.6 would match the
  agents here. A job in that repo.

## Security and project health

- Keep CI, CodeQL, Scorecard, dependency review and the DCO check green on every change.
- Branch protection on `main` with required checks; private vulnerability reporting; secret scanning with
  push protection.
- Done: the OpenSSF Best Practices **Passing** and **Silver** badges, and **OSPS Baseline** Levels 1 and 2
  (October 2026); keep them current as the project changes.
- Signed releases with checksums, SBOM and SLSA provenance from the first release on.

## What homelab-helios will not do

- **Build or patch images.** It runs upstream images unchanged; bugs in the services go to their projects.
- **Configure the services' internals** (Plex's libraries, users and sharing, Tautulli's notifications, Kometa's collections and overlays). Those
  are configured in each service and live in its data, which the backups cover.
- **Manage the media library.** This stack doesn't add, rename or transcode media; the services write only
  artwork (AURA) and, if you allow it, deletions you ask Plex for.
- **Back up the media library.** It is too large; it belongs to the storage that holds it.
- **Store secrets.** No logins, tokens or keys in the repository, encrypted or not.
- **Auto-update from registries.** Every version change is a commit in `main` that passed CI; the server applies
  only those.
- **Run the other services on the same host** (an inventory app, monitoring agents and log storage). They have
  their own setup, even where they share the host.
- **Be a general-purpose homelab distribution.** It describes one server; others are welcome to fork or borrow
  from it, but options that only another setup needs are out of scope.

# Pass map

A short record of each piece of work on homelab-helios: what shipped, or what a
review found, and where to look. Newest first. The reasons behind the choices
are in the [decisions log](decisions-log.md); what is planned next is in the
[roadmap](roadmap.md).

## 2026-12-28: `helios-weekly-updates`

Renovate's weekly group (#129) in our own PR, with the fix its checks needed: AURA v1.1.4 to v1.4.2, the Dozzle
agent v11.6.2 to v11.6.6, socket-proxy 3.4.9 to 3.4.11, the `docker` image used by the GitLab copy's checks, and
the check tools (ShellCheck 0.12, ruff, PyYAML, Pygments). ShellCheck 0.12 flagged six places in
`scripts/restore.sh` and `scripts/smoke-test.sh` where `grep -q` read another command's output through a pipe (a
race under `pipefail`); the scripts now save the output first, and the smoke test stops with a clear message when
a command it relies on fails. AURA migrates its database one way (schema v32 to v38): take a backup before
merging. Plan and work in #134; #129 closes once this is merged.

## 2026-12-28: `helios-plex-ls339`

Plex is pinned to linuxserver.io's build `ls339` (index digest
`sha256:67a0607a…d6b0df`, the same on `lscr.io` and `ghcr.io`), a rebuild of
the same Plex version 1.43.6.11212 as `ls336`; nothing migrates. Closes #64.
Plan and work in #133.

## 2026-12-17: `actionlint-ubuntu-26`

`.github/actionlint.yaml` lists `ubuntu-26.04` as an accepted runner name, so
Renovate's #120 (the move to the Ubuntu 26.04 runner) no longer fails the workflow
lint: actionlint 1.7.12, the newest release, doesn't know the name yet. Only that
name is accepted and no rule is turned off. Remove it once actionlint knows it.

## 2026-12-17: `kometa-backup-size`

The nightly backup leaves out Kometa's artwork (`aura/`, `overlays/`) and `logs/` as well as `assets/`: its
archive should go from 33.1 GB to under 0.1 GB. [rebuilding.md](rebuilding.md#kometas-artwork) has the steps
that bring the artwork back on a new server, and a test keeps the list of left-out folders as it is. The steps
come from AURA's documentation and Kometa's code; they haven't been tried on a real rebuild.

## 2026-12-16: `renovate-all-monday`

Renovate's schedule is all of Monday instead of before 06:00 America/Chicago,
because its hosted runs come only every few hours and missed the window. It
had opened no update pull request here since it was set up. New major versions
of the services wait for the maintainer to merge them.

## 2026-12-16: `backup-space-check`

A backup that won't fit on the disk no longer starts. `scripts/backup.sh`
compares the room it needs with the room free before it stops a service or
writes anything, and fails with both numbers; the scheduled backup then reports
"down". The estimate comes from the last finished backup, whose new `SIZES` file
records each service's size before compression; without one the data is measured
once. The scheduled backup's encrypted copy is counted on whichever disk it is
made, and checked again right before it is made. New setting:
`BACKUP_MIN_FREE_GB` (default 20). Also fixed: a failed encrypted copy or a
failed transfer didn't reach the push monitor. QA and both security reviews found
nothing that had to be fixed; the audit found that missing report. (#121)

## 2026-11-29: `tunarr-stream-path-docs`

Corrected Tunarr's setup steps from #108: Tunarr 2026.11.3 has no "Settings →
Plex → Stream path" setting. It reads a file from disk by itself when the path
Plex reports exists in its container (checked on Helios: a test transcode opened
the `/media/...` file directly). `docs/installing.md`, `docs/quick-start.md` and
the changelog now say there's nothing to set, and where Path Replacements are for
differing paths. Docs only; security review and audit clear. (#109)

## 2026-11-29: `tunarr-direct-media`

Tunarr's channels didn't play: Plex 1.43.5 answers Tunarr's file downloads with
an error (HTTP 500). Tunarr now mounts the media library read-only at `/media`,
Plex's path, and reads the files itself once its Plex setting **Stream path** is
**Direct** (a setup step in the docs). Read-only keeps the library out of
backups without a skip label. New tests: Tunarr's media mount is read-only, and
every media mount is read-only or skipped by backups. Docs that said Tunarr uses
no media are corrected. QA, both security reviews and the audit found nothing
to fix; 215 tests pass. Playback is checked on Helios after deploy. (#108)

## 2026-11-29: `tunarr`

Tunarr 2026.11.3 added next to Plex: live-TV channels from the Plex library, as a
tuner Plex's Live TV adds by address and as M3U and XMLTV links, on port 8000.
Hardened like the other apps (read-only image, `PUID:PGID`, no capabilities), the
NVIDIA GPU in `compose.gpu.yaml`, an optional login (`tunarr.env`), updated by
hand. Backups leave out its caches, stream segments, own archives and live search
index; `scripts/backup.sh` warns about a damaged index moved aside.
`scripts/select-gpu.sh` recreates it with Plex and warns when it loses the NVIDIA
GPU. Two fix rounds after review (backups, security docs, the login, GPU
failover); 213 tests pass. GPU transcoding is checked on Helios after deploy.
(#106)

## 2026-11-20: `renovate-automerge`

Renovate merges its pull requests itself once every check passes, majors
included; new versions wait 3 days, security fixes and image rebuilds don't.
Plex stays manual (its own pull request). `platformAutomerge` is true. Docs that
still named Dependabot for the update flow now say Renovate. (#101)

## 2026-11-20: `kometa-2-5-5`

Kometa pinned to v2.5.5 by digest, as the weekly Kometa watch asked in #20.
`kometa/` validates unchanged. One default it uses changed: a "Suspense" genre
collection no longer uses the Thriller poster (artwork only). Security review
clear; code audit found one wording error (fixed). Lint and 205 tests pass.

## 2026-11-20: `plex-ls333`

Plex pinned to linuxserver.io's build `ls333` of 1.43.5.11079 (a rebuild with
updated base packages; Plex itself unchanged), as the Plex update watch asked
in #64. Digest checked on both registries. Security review clear; code audit
approved.

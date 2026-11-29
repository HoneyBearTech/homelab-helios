# Pass map

A short record of each piece of work on homelab-helios: what shipped, or what a
review found, and where to look. Newest first. The reasons behind the choices
are in the [decisions log](decisions-log.md); what is planned next is in the
[roadmap](roadmap.md).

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

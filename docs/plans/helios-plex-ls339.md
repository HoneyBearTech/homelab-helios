# Plan: helios-plex-ls339

## What Sean asked for

"Work the open issues that are not dependency dashboards": here, issue #64,
"Plex update available".

## What we found

- `compose.yaml` pins Plex `1.43.6.11212-fa660d0cd-ls336` (#110).
  linuxserver.io has since published `ls337`, `ls338` and `ls339`, all rebuilds
  of the same Plex version, 1.43.6.11212. Their notes list no changes of their
  own; only the image's package list changed.
- The newest, `ls339`, has index digest `sha256:67a0607a…d6b0df`, includes
  `linux/amd64`, and is also `latest`.
- Plex is updated by hand, in its own pull request, and never merges by itself
  (`docs/dependencies.md`). Renovate can't read Plex's tags.

## What we'll change

1. `compose.yaml`: pin the newest build at its index digest (today `ls339`;
   if a newer one is out when the work starts, that one). Check: the digest
   matches on `lscr.io` and `ghcr.io` and includes `linux/amd64`;
   `scripts/plex_watch.py --dry-run` on the branch reports no newer build.
2. `CHANGELOG.md`, Unreleased: one entry in the style of the earlier Plex
   pins: a rebuild of the same Plex version, nothing to migrate.
3. Run the repo's lint, tests and policy check; CI's stack smoke test must
   pass.
4. Record the job in `docs/` (pass map, decisions log).

The PR says "Closes #64"; the weekly watch reopens it when a newer build
appears.

## Who's on it

Engineer, Security Officer, Auditor, second security review (an image update).
No plan check: a one-line pin, as for `plex-ls333`.

## Risks

- Merging deploys at once: Plex restarts on the server, cutting any stream for
  about a minute. Merge at a quiet time.
- Playback and hardware transcoding can only be checked at the server.

## Out of scope

- The other updates (#129, #130): their own job, `helios-weekly-updates`, and
  yours to merge. Both PRs add a changelog line; whichever merges second is
  brought up to date first.

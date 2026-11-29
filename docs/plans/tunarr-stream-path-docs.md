# Plan: correct Tunarr's "Stream path" setup step

## What Sean asked for

"I don't have a plex tab in tunarr's settings page" - fix the setup steps that send people there.

## What we found

- The docs from #108 say to set **Settings → Plex → Stream path** to **Direct**. Tunarr 2026.11.3, the version this
  stack runs, has no Plex tab and no such setting.
- It doesn't need one: Tunarr reads a file from disk by itself whenever the path Plex reports exists inside its
  container. On Helios, after #108, a test transcode opened the movie at its `/media/...` path, never asked Plex for
  the file, and finished cleanly. Before #108 (no `/media` in Tunarr) it downloaded the file from Plex instead, which
  fails.
- When Plex and Tunarr see the files at different paths, the Plex source's **Path Replacements** (its edit dialog,
  under **Settings → Sources**) map one to the other. With the library at `/media` in both, none are needed.

## What we'll change

1. `docs/installing.md` (Tunarr setup): replace the "Set the stream path to Direct" step with what really happens -
   Tunarr reads each file from `/media` itself, as long as Plex's libraries are under `/media`; Path Replacements only
   if paths differ; renumber the steps. Checked by: reading it against Tunarr's web UI (Settings → Sources).
2. `docs/quick-start.md`: drop the Stream path instruction from Tunarr's setup sentence. Checked by: reading it.
3. `CHANGELOG.md`: correct the #108 entry, which tells people to change that setting after the deploy. Checked by:
   reading it.
4. Notes (kept by the team): pass map and decisions log record the correction. The #108 plan stays as written (it is
   the record of that job).

No code, Compose or test changes. CI's checks still run.

## Who's on it

Engineer (the edits), Security Officer and Auditor (review). A small docs fix: no research step and no separate plan
check.

## Risks

- None for the running server: docs only.

## Out of scope

- Tunarr's GPU and login steps (unchanged and still right).

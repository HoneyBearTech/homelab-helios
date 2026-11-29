# Plan: Tunarr reads the media files itself

## What Sean asked for

"The streams aren't working, I ran the troubleshooter and the test transcode failed" - fix it by letting Tunarr read
the media library directly.

## What we found

- Tunarr gets each video by downloading the file from Plex. Plex (1.43.5) answers every such download with an error
  (HTTP 500): it treats the download as a playback session from an unknown player, finds no way to play the file for
  it, and fails. Every channel stops at Tunarr's error screen; the troubleshooter's test transcode fails the same way.
- The files themselves are fine, and the GPU and Tunarr's container settings aren't involved (the failing test used
  the CPU).
- Tunarr can skip Plex's download and read the file from disk ("Stream path: Direct" in its Plex settings). It then
  opens the path Plex reports, which starts with `/media`, so Tunarr needs the library at that same path.
- Today Tunarr mounts no media. The stack's backup copies only folders a service can **write** to
  (`scripts/lib.sh`, `data_mounts`), so a read-only media mount is never backed up or overwritten by a restore. Plex and
  AURA mount the library writable and so carry a label telling the backup to skip it; a read-only mount
  needs no such label (and the CI smoke test, which writes a marker file into every skipped folder, would fail on one).

## What we'll change

1. **`compose.yaml`**: give Tunarr the media library at `/media`, **read-only** (it only needs to read the files),
   and correct the comment above the service, which says it mounts no media. No backup label: read-only keeps it out
   of backups. Checked by: the tests below and the stack smoke test in CI (a real backup and restore of the stack).
2. **Tests** (`tests/test_settings.py`, an automatic check of `compose.yaml` that runs before anything reaches the
   server): extend the helper that reads mounts so it also sees whether a mount is read-only, then check that
   - Tunarr's media mount is read-only, and
   - every service that mounts the media library either mounts it read-only or tells the backup to skip `/media`
     (so a future writable media mount can't drag the whole library into a backup).
   Checked by: the test suite, which must fail without step 1.
3. **Docs** - every place that says Tunarr uses no media, or lists who mounts the library:
   - `docs/installing.md`: the Tunarr section (Tunarr reads the library itself; after adding Plex, set
     **Settings → Plex → Stream path** to **Direct**, and why), the "Where data lives" table, and the note on which
     services have host folders.
   - `docs/quick-start.md`: the Tunarr setup steps get the Stream path step.
   - `docs/security.md`: Tunarr's row in the hardening table (reads the library, read-only), and the note on running
     without Tunarr's login.
   - `docs/interfaces.md` (who mounts the library, the volumes table), `docs/assurance-case.md` (which services mount
     the library and why it isn't backed up), `README.md` and `.env.example` (the `MEDIA_PATH` and data-folder notes).
   - `CHANGELOG.md`.
   Checked by: reading each against the change (CI has no docs check).
4. **Notes** (kept by the team): `docs/roadmap.md` gets an item for Tunarr writing the Plex token into its error logs
   (see out of scope); `docs/pass-map.md` and `docs/decisions-log.md` record this job.
5. **After merge (Sean, on Tunarr's web page)**: the server picks the change up within minutes of the merge (Tunarr
   restarts). Then open **Settings → Plex**, set **Stream path** to **Direct**, save, and run the troubleshooter
   again: the test transcode should pass and the channels should play. Done before the restart, Direct mode can't
   find the files yet; just wait and try again.

## Who's on it

Engineer (the change), QA (tests and the plan), Security Officer and a second security review (it gives a service
read access to the library), Auditor (independent review). The plan was checked before this PR.

## Risks

- **Read access for anyone who can change Tunarr's settings.** When Tunarr's login is off, someone on the local
  network who can change its settings can already run commands in its container and read the Plex token it holds
  (which lets them stream the library through Plex); with this change they could also read the library files
  directly. Read-only, so nothing can be changed or deleted. Tunarr's login ([installing.md](../installing.md#tunarr))
  closes this.
- **Paths must match.** Direct mode works only if the paths Plex reports are under `/media`, as Plex's own mount is.
  A library stored elsewhere would still fail; the troubleshooter in step 5 shows it.
- If Plex fixes the download problem later, Direct mode keeps working; nothing needs undoing.

## Out of scope

- Tunarr writes the Plex token in plain text into the error logs it keeps when a video fails to play (in its data
  folder, which is backed up). That is Tunarr's bug: step 4 puts it on the roadmap, to report it upstream and to
  consider leaving those logs out of backups.
- Changing Tunarr's settings from the repository: Stream path is set once, in its web page (step 5).

# Plan: a backup that won't fit doesn't start

## What Sean asked for

"Add a free-space check to the backup scripts": a backup that won't fit must refuse to start, before it stops any
container or writes any archive, instead of filling the server's disk.

## What we found

- Nothing checks the disk today. On 2026-12-07 the server's disk filled up and Tautulli lost its settings file; the
  nightly backup is the likely cause (not proven).
- A backup needs more room than its final size. Each app's data is first copied uncompressed, then compressed, and both
  copies exist for a while (`scripts/backup.sh`). With encryption on, `scripts/scheduled-backup.sh` then builds a second
  full copy in the system's temporary folder, which may or may not be on the same disk.
- Old backups are deleted only after the new one has succeeded, so their space doesn't count as free.
- `backup.sh` is also run by hand, for example before an upgrade, and can fill the disk just the same. So the check
  belongs there, where both ways of running it pass through.

## What we'll change

1. **The check, in `scripts/backup.sh`** (helpers in `scripts/lib.sh`). It runs after the script has the deploy lock and
   before it stops an app. The step that creates the backup's folder moves after the check, so a refused run leaves
   nothing behind. If there's too little room, the script exits with an error giving the room needed and the room free.
   Nothing is stopped, written or deleted. Checked by: tests that read the stand-in Docker's log (no "stop") and find no
   new folder, also when the folder for backups doesn't exist yet.
2. **How it estimates the room needed** on the disk that holds the backups:

   > finished backup + largest app's temporary uncompressed copy + encrypted copy (if it goes on this disk, step 3) +
   > what must stay free (step 5)

   - *Finished backup*: the size of the newest finished backup in the same folder. Finished means it has its
     `SHA256SUMS` file, which is written last; a folder without one is ignored.
   - *Largest uncompressed copy*: from now on each backup records how big each app's uncompressed copy was, in a small
     file named `SIZES`, and the next check reads it there.
   - *When one of those isn't known* (the first run after this change has no `SIZES` yet; a new server has no backup at
     all), the script adds up the sizes of the files it is about to back up, leaving out what the backup leaves out, and
     uses that. This can take many minutes on a slow disk, but happens only then, and the apps keep running meanwhile.
   Checked by: a test for each case, including an unfinished backup that is newer than the last finished one.
3. **The encrypted copy**, which is made only when both `BACKUP_REMOTE` and `BACKUP_AGE_RECIPIENT` are set. It is about
   as big as the finished backup and is built in the system's temporary folder (`/tmp`, unless `TMPDIR` names another).
   `scheduled-backup.sh` tells `backup.sh` where that is. On the same disk as the backups, its size is added to the sum
   above; on another disk, that disk is checked on its own for the encrypted copy plus what must stay free.
   Checked by: a test for each, with enough and with too little space, and one with no copy off the host.
4. **A second check right before the encrypted copy is made**, as a run can take hours and the disk may have filled
   meanwhile. It uses the real size of the backup just made. If there's too little room, the run fails; the new backup
   stays on the server, and no old backup is deleted. Checked by: a test where the free space drops during the run.
5. **One new setting in `backup.env`: `BACKUP_MIN_FREE_GB`, default 20.** This much must still be free on each disk when
   the backup is at its largest, so there's room for growth and for the apps. It must be a whole number, 0 or more.
   Existing `backup.env` files work unchanged. `scheduled-backup.sh` passes it on to `backup.sh`; for a backup run by
   hand, which doesn't read `backup.env`, it can be set on the command line. Checked by: tests for the default, another
   value and bad values.
6. **Alerts need no change**: when the check refuses, the script that runs nightly already reports "down" to the
   monitor. Checked by: a test that the "down" report is sent.
7. **The existing tests.** The stand-ins for Docker and for the disk-space command (`tests/`) learn what the check asks
   for, so no test depends on how full the machine running it is. The full-stack test in CI (`scripts/smoke-test.sh`)
   runs three backups; all three get the setting at 1, as CI machines have small disks. The first two have no finished
   earlier backup and the third has one, so it tries both ways of estimating on real containers.
   Checked by: both passing on the PR.
8. **Docs**: `backup.env.example`, `docs/installing.md` (scheduled backups: what the check does, what to do when it
   refuses, and how to move the temporary folder by setting `TMPDIR` for the systemd service, as `backup.env` doesn't
   accept it), `docs/interfaces.md`, `docs/upgrading.md` (the new `SIZES` file) and `CHANGELOG.md`. The team records
   the job in `docs/roadmap.md`, `docs/pass-map.md` and `docs/decisions-log.md`.

## Who's on it

Engineer (the change), QA (tests and this plan), Security Officer and a second security review (the scripts run on the
server and handle backups that hold logins), Auditor (independent review). No separate research step: both scripts and
their tests were read in full for this plan.

## Risks

- **It can refuse a backup that would just have fitted**: the estimate is on the high side on purpose. It counts the
  temporary copy and the encrypted copy together although they don't exist at the same moment, and for a first backup it
  counts files at their uncompressed size. A refused backup means no backup that night, but the monitor says so.
- **A small separate `/tmp`** (some systems keep it in memory) may never have 20 GB free, so encrypted backups would be
  refused there until the setting is lowered or the temporary folder moved. The docs say how.
- **It can't promise the disk never fills**: something else may use the space during the run, or the data may have
  grown by more than the margin since the last backup.
- **After the merge** the server picks the change up on its own. The first nightly run there starts later than usual,
  as it measures the files once (step 2). Plex and Kometa are still backed up one at a time, as now.

## Out of scope

- Deleting backups to make room, or cleaning up unfinished backup folders.
- Any change on the server itself, or a real backup there.
- Making backups smaller or faster.

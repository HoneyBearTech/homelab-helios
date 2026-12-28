# Plan: helios-weekly-updates

## What Sean asked for

"Fix the PRs, stacking where possible" - here, Renovate's #129 ("update
non-major dependencies"), whose "Checks + tests" check fails, and #130
(Tunarr), which passes.

## What we found

- #129 fails because one of its updates, the shell-script checker
  (ShellCheck 0.11 to 0.12), adds a warning that flags 6 lines in
  `scripts/restore.sh` and `scripts/smoke-test.sh`: with `pipefail` on,
  `list | grep -q name` can count a found name as a failure. `main` itself
  passes. homelab-selene had the same warning, fixed there in
  `selene-grep-race`.
- **#129 merges and deploys by itself the moment it passes** (auto-merge is
  on, and the server follows `main` within about 2 minutes). It moves **AURA
  from v1.1.4 to v1.4.1, which migrates AURA's database** (one-way), plus
  the Dozzle agent (v11.6.2 to v11.6.6), socket-proxy (3.4.9 to 3.4.11), the CI `docker` image (29.10.1 to
  29.10.2) and three test tools (ShellCheck, PyYAML, Pygments, all used only for checks). The repo's
  rule is to take a backup before an update that can migrate data. Fixing
  `main` alone would let #129 deploy that migration unattended.
- #130 (Tunarr) already passes, never merges by itself (Tunarr gets its own
  pull request, by an earlier decision) and doesn't overlap #129. Nothing to fix:
  it is yours to merge, after a backup.

## What we'll change

So that the AURA migration deploys only when you merge it, this PR carries
#129's updates and the fix together, and replaces #129.

1. Bring in #129's updates as they are when the work starts (`compose.yaml`,
   `.gitlab-ci.yml`, `requirements-dev.txt`; Renovate may refresh #129 today),
   in our own signed-off commit. No workflow files are involved. Check: the
   diff of those files matches #129's head exactly.
2. Fix the 6 flagged lines the way homelab-selene did: `grep` no longer reads a
   command's output through a pipe. Instead the output is saved first, the
   script stops with a clear message if that command failed, and `grep` reads
   the saved text. In detail:
   - the smoke test's `shared` check (lines 311-317) has two `grep`s in a row,
     and both get the saved text, not a pipe; its commands stop the test with a
     message when they fail, since `set -e` doesn't apply inside an `if`;
   - in the candidate check (lines 325-328) the saved outputs are only collected
     for a candidate that passed the cheap checks before them, so nothing new
     runs for the others;
   - `restore.sh` line 92 already ignores a failed listing by design
     (`scripts/lib.sh` line 62), so it only changes form.
   Nothing else in the scripts changes. Check: `make lint` passes (it runs
   ShellCheck 0.12 after step 1; 0.11 is also run separately); `make test`,
   `make check` (with `.env.example` copied to `.env`, never committed) and
   actionlint (as CI runs it) pass. No unit test runs these script lines; CI's
   "Stack smoke test" does.
3. Read the release notes of every updated service (AURA v1.1.4 to v1.4.1,
   the Dozzle agent, socket-proxy): what migrates, and whether any setting,
   port or health check in `compose.yaml` must change (the plan stops if one
   must). The Dozzle agent must stay compatible with the Dozzle hub it reports
   to; the notes are checked for that. Link them all in the PR, as
   `CONTRIBUTING.md` asks.
   `CHANGELOG.md`, Unreleased: under Upgrading, AURA's one-way database
   migration and the backup to take first; under Changed, the other updates;
   under Fixed, the script fix.
4. Record the job in `docs/` (pass map, decisions log).

## What happens after you approve the plan, and later the work

- At the end you approve the finished PR, take a backup, and merge it at a quiet
  time. AURA migrates its database on the server within about 2 minutes; the
  nightly backup (or the one you took) is the way back. Renovate then closes
  #129 as done.
- #130 stays yours to merge, after a backup.

## Who's on it

Engineer, QA, Security Officer, Auditor, second security review (dependency
updates and shell scripts used for restores).

## Risks

- AURA's migration can't be tested here on real data; CI's stack smoke test
  starts the new version on an empty database only.
- The stack smoke test can't run on this machine (its Docker is rootless), so
  CI's required "Stack smoke test" is the evidence.
- Renovate runs all of Monday and may refresh #129 after we copy it. Right
  before you merge we check #129 again; if it moved, we refresh our copy, and
  you approve the new version. After the merge we confirm Renovate closed #129
  (if it didn't, its leftovers would merge by themselves once `main` is fixed).
- **AURA stays in the group that merges by itself.** This is its second update
  that migrates its database (the first was v0.9 to v1.0). If you want AURA kept
  manual like Plex and Tunarr, say so on this PR and we'll do it as a separate
  small job.

## Out of scope

- #130 (passes; yours) and the Plex update in issue #64 (its own job,
  `helios-plex-ls339`).
- Adding a guidelines file for agents to this repo (it has none); offered
  separately.

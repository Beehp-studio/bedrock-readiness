# Evidence: what counts as a pass

## Contents
- Proof types
- Red first: the break patch
- Proof records and refs
- Writing a test that guards the check
- Manual checks and expiry
- Statuses
- What never counts
- How a pass is kept from going stale or being faked

## Proof types

| Proof | Use for | Needs |
|---|---|---|
| `test` | behaviour code can prove: limits, auth, streaming, exits | a command in Evidence (in backticks), a Break patch, a proven record |
| `ci` | the same, run by CI on every change | the local command CI runs, a Break patch, a proven record |
| `script` | a checker over the repo or build: secret scan, contrast scan, lockfile check, header check | a command, a Break patch, a proven record |
| `manual` | what only a person can judge: a screen-reader pass, a restore drill, terms matching reality, a store review | `by <who>` and how, in Evidence; a Checked date (not in the future). Expires (default 180 days) |
| `policy` | how people and agents work: dev-server cleanup | the rule or hook that enforces it, and where it lives (the path must exist), with the rule's heading or a phrase from it in "double quotes": lint looks for those words in the file, so a removed rule turns the pass red |

Each check in checklist.md lists the proof types it accepts. A `manual` pass is never accepted where a test is possible.

## Red first: the break patch

Every `test`, `ci` or `script` pass records a **Break**: a small patch (`.bedrock/breaks/<ID>.patch`) that removes or
weakens the protection **in the app code**, the way a real regression would. For example, raise the limit to 100000,
skip the auth check, or read the whole file.

Best: describe it as a text recipe in `.bedrock/breaks.json` and run `make_breaks.py` (it remakes every patch in
seconds when code moves, and a change elsewhere in the file leaves a patch alone, so its proof record stands). A recipe names the file, text that appears exactly once in it, and its replacement; a check
whose break spans files uses `edits`:

```json
{"SEC-5": {"file": "app/limits.py", "find": "LIMIT = 3", "replace": "LIMIT = 1000000"},
 "INP-1": {"edits": [{"file": "a.js", "find": "if (size > MAX) return reject();", "replace": ""},
                     {"file": "b.js", "find": "MAX = 1e6", "replace": "MAX = Infinity"}]}}
``` By hand: break the code, `git diff > .bedrock/breaks/<ID>.patch`, then undo it with
`git apply -R .bedrock/breaks/<ID>.patch`, which also proves the patch applies cleanly (avoid `git checkout --`, which
throws away any other edits in the file and is blocked by many safety hooks). Each check
has its own patch, committed, at a plain path under `.bedrock/breaks/`. A patch may not add an assertion, raise,
throw, exit or failure message of its own: the test's assertion has to be what fails.

`mutate_check.py` applies the patch in a throwaway copy and decides:

| Result | Meaning |
|---|---|
| proven | the test passed, failed with the patch for a real reason, and passed again once the patch was undone |
| blind | the test still passes with the protection broken: the test doesn't guard the check |
| broken-build | the test failed only because the code no longer loads (import, syntax or missing-file errors that weren't in the clean run) |
| crashed | a `test` or `ci` proof failed without any assertion or test failure in its output: the patch crashed the program instead of weakening the protection |
| bad-break | the patch edits a test, a file named in the command, `.bedrock/` or BASELINE.md, deletes files, or adds a top-level exit, raise or throw |
| stale-break | the patch no longer applies at this ref: remake it |
| baseline-red | the test fails even without the patch |
| unstable | the test fails again after the patch is undone (flaky, or it leaves state behind) |
| suspect-test | a `test` or `ci` proof's files call git, read file timestamps or look for the decoy: they detect edits, not behaviour (reading source files is fine: static checks like "no eval" are legitimate) |
| tripwire | the test also fails for a harmless change (a comment line added next to where the break actually lands, never inside a string, template or block comment): it detects edits (git diff, hashes, timestamps), not the protection. If the break's recorded line numbers have drifted, the result carries a warning to remake the break against current code |
| no-tests | the command ran zero tests (renamed or deselected): never counts as green |
| escaped | a process was started outside the job (WMI, Task Scheduler) and had to be ended |
| tampered | the real repo's git hooks, config, info or refs changed during the proof; the run stops and they're restored |

A test you have never seen fail proves nothing. This is test-first discipline applied to controls.

## How a break check runs
In a throwaway copy: a snapshot of the commit **without `.bedrock/` and without the repo's history** (a fresh
one-commit git repo, so tests that need git still work). bedrock's files are read straight from git objects into
memory (symlinked patches refused), and patches are applied from memory, so no proof can find the patch meant to
break it.
1. reset the copy to the commit, run the proof: it must pass;
2. reset, apply the patch, run: it must fail with an assertion;
3. reset (which undoes the patch), run: it must pass again;
4. reset, insert a harmless comment line in the middle of each touched file, next to the patched code, run: it must
   still pass (otherwise it's a tripwire that detects edits).
"Reset" puts every tracked file back and removes untracked ones (dependency folders kept), so no state carries over
between runs. Folders without git are copied, not reset, so keep their proofs free of leftover state.

A proof that needs a large untracked folder no package manager makes (an image model, test media) names it in a
committed `.bedrock/deps.json`: `{"folders": ["models"]}`. bedrock copies each one in like a dependency folder (kept
between runs, never written back). Each must be a plain folder inside the repo: no `..`, not `.git` or `.bedrock`, not a
link or junction, since a link could point at the owner's real data (a link is left out, with a warning). Put a separate copy there, never the folder the
app itself uses. One that isn't on this machine is left out, and the proof runs without it.

## Proof records and refs
- The scripts read **committed** files at a git ref (default HEAD; the sweep uses the default branch), so commit
  BASELINE.md, `.bedrock/` and the tests first.
- `mutate_check.py --record` writes `.bedrock/proofs.json`: for each check, the result, the command, the patch's hash
  and the commit. Commit that file too.
- `lint_baseline.py` refuses a tested pass unless its record says proven, matches the current command and patch, **and**
  points at a commit in the branch's history.
  Change either one and the check must be proven again.
- Records also hold the hashes of the files the proof depends on (the files its command names and the files its patch
  touches). Edit the test or the protected code and the check must be proven again.
- **Lint is a quick, local check; the sweep is the authority.** A hand-written record can fool lint, never a sweep:
  the sweep re-proves every tested pass by default, including apps whose stage gate was deferred.
- One check, one test: two checks may not share the same command or a byte-identical patch.
- **A test runner is judged as a test, whatever the row says.** When the command starts a test runner (`node --test`,
  `pytest`, `python -m unittest`, `npm test`, `vitest`, `go test`, `make test` and so on) or runs a file named as a
  test (`a.test.mjs`, `test_x.py`), the break has to make an assertion in a test file fail and the test's files may
  not use git or file times, also when the row's Proof says `script`. Labelling a test as a script used to skip both
  rules. A scanner is a script: keep it under a name that isn't a test's (`tests/secret-scan.mjs`), and let its exit
  code be the result.
- A `test` or `ci` proof only counts as proven when the break makes an **assertion in a test file** fail. For Python
  and JavaScript this is judged from the traceback or stack (the AssertionError must be raised in a test file), so
  printed text can't fake it; other runners are judged by their failure summaries. An exception, crash or exit is
  `crashed`. A `script` checker can print `BEDROCK-FAIL` to say "the check failed".
- Records hash the whole test tree (helpers included), so gutting a helper forces a re-prove.

## What bedrock still can't stop
A test written on purpose to deceive (for example one that strips comments, hashes the app's source and compares it
with a stored value) can still look proven. bedrock is built to catch weak tests and an agent cutting corners, which
are the common failures; a deliberately deceptive test is a code-review matter. The sweep and a fresh reviewer's
read of the tests are the backstop.

## Splitting the baseline
In a team, one big BASELINE.md collides in merges. Keep the header in BASELINE.md and put rows in small files under
`.bedrock/baseline.d/*.md` (one per area: security, data, ui...), each with the same table columns. All scripts read
them together.

## Writing a test that guards the check
- Assert what a user or attacker would see: "the 6th wrong code is refused and the 7th waits", "a 10 GB upload is
  refused before it's read", "after closing, no child process remains". Not "the limiter module exists".
- Cover the edge that matters: per-target as well as per-address, the paying user as well as the anonymous one.
- Tests run in a copy with no git remote, git transports switched off, copied dependencies, no secrets in the
  environment and an empty home folder. They must not
  need the live site, real secrets, a browser launched outside the project's helper, or the network beyond localhost.

## One check, one test, run alone
Each proof runs on its own, so its test must not depend on other tests in the suite having run first (shared
fixtures, database state, a server another test started). Suites with shared state usually need small focused
tests per check (for example `tests/baseline.test.mjs` with one test per check ID, selected by name). Scanners that
look at the whole repo (secret scans, licence checks) never see `.bedrock/`: it's moved out of the working copy.

## Manual checks and expiry
- **Who may sign a manual check:** an agent may record a manual pass for a **review** it actually did (read the
  privacy page against the code, walked every route, compared the design system), with "by <agent>, review" and its
  notes. Checks that need a person's judgement or authority are the owner's: legal pages (LEGAL-*), the independent
  audit (SEC-6), restore drills (DATA-1), incident and breach plans (OPS-1/2), accepted risks, and anything done in
  an account only the owner can reach. An agent records those as open until the owner confirms. The checklist's
  `Owner checks:` line names them, and lint refuses a manual pass on one, or any accepted risk, that is signed by an
  agent ("by Claude", "by the agent"). Only the first "by <who>" counts as the signer. This stops an agent signing out
  of habit; it can't stop one that writes the owner's name, so the owner reads these rows in the pull request. Write who confirmed and how: "by the owner, in the pull request, after
  reading the agent's notes in docs/restore.md".
- Evidence says who checked and how, and where the notes are: "screen-reader pass with NVDA on sign-up, by Sam,
  notes in docs/a11y-2026-11.md". Paths named must exist.
- `Checked:` is the date. After `Manual expiry days` (default 180) the linter calls the check stale: redo it, or it's open.
  A baseline may shorten that, or stretch it to 365 days at most; a larger number is an error, because it would
  switch expiry off.
- A check that was tightened (the checklist's Revised table) has to be checked again: a pass with a Checked date
  before the tightening is an error once the baseline is on that checklist, whatever its proof type. For a tested
  pass a new date isn't enough: its proof record has to be made under the tightened checklist (make the test cover
  the new wording, then `mutate_check.py --record`).

## Statuses
- `pass`: with proof.
- `open`: not built, or not proven yet.
- `regressed`: a sweep found its proof failing or blind. The maintainer sets this status, then fixes the check.
- `stale`: its manual proof expired.
- `n/a`: with a real reason.
- `accepted-risk`: "accepted by <who> until YYYY-MM-DD", for at most a year.

There is no "weak pass".

## What never counts
- A pass because the code "looks right", or because the session that wrote it says so.
- A test that can't fail, or that fails only because the code broke.
- A client-side limit standing in for a server one.
- "Tested on the live site" for anything that writes, floods or tries passwords. Read-only checks against live are
  fine: headers, TLS, robots.txt, that a policy page loads.

**Who signed it.** Manual and accepted-risk rows need `by <who>`. A role works as well as a name ("by the maintainer",
"accepted by the owner until 2027-02-20"), and keeps personal names out of a file that may be shared or published.

## How a pass is kept from going stale or being faked
What bedrock does about each way a green row can stop meaning anything:

| How it goes wrong | What catches it |
|---|---|
| The test never guarded the check | the break patch: `blind`, `crashed`, `broken-build`, `tripwire`, `suspect-test` |
| The test or the protected code changed after the proof | the record's file hashes (lint), and the sweep re-proves |
| A proof record written by hand | the sweep re-proves every tested pass; lint is only the quick local check |
| A test labelled `script` to dodge the assertion rule | a test runner is judged as a test whatever the row says |
| A pass that exists only on a feature branch | the sweep proves the default branch and reports the row as "not on <branch>" |
| A manual check nobody redid | it expires (180 days by default, 365 at most) |
| An agent signing the owner's check, or accepting a risk | lint refuses it (`Owner checks:`); a false name is for the owner to catch |
| A policy rule deleted from the rule file | lint looks for the quoted words in the file |
| The check itself was tightened after the pass | the Revised table: checked before that date means check again |
| A check loosened or dropped in the checklist | bedrock's own tests compare the checklist with its recorded floor |
| A stage or level lowered, a part or feature dropped, a pass turned into n/a, an accepted risk or a hand-signed row | the sweep remembers the strongest state it has seen and reports each one at every sweep, until it is undone or the owner accepts it (`sweep.py --accept`) |
| A leaked key left in a chat export | `scan_leaks.py`, weekly from the sweep; a rotated key goes on the rotated list, a folder that can't be read is an error |
| A real key hidden as a "test value" | the known test values list needs a reason and a date on every line, stops holding after 180 days, and every report says how many values it hid; the owner fills it in, never an agent |
| A made-up key in a break patch taken for a real one, or tripping the repo's own secret scan | recipes and patches ask for it by name (`{{bedrock-fake:<kind>}}`); it is written out only in the throwaway copy, and `scan_leaks.py` knows every one |
| A break patch that applies only when whitespace is ignored | `make_breaks.py` keeps each line's own ending (LF, CRLF or a mix) and git is told never to convert the patches; the proof run warns about any that still needs it |
| A standard moved on | `standards.md` carries the date it was last read; `doctor.py` says when that is over a year ago |

Still a person's job: reading a new test to see that it asserts what a user or attacker would see (a fresh reviewer
with only the diff), and deciding that an n/a is true.

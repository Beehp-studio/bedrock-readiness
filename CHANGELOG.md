# Changelog

## 2026.12.01 (v2.11.0, checklist still 2026.11.30.1: line endings, made-up keys, known test values, a launch helper)
No check was added, removed, loosened or reworded, and no existing test was changed. This release hardens the tool
around the checks. 86 of bedrock's own tests pass (77 before).

**Break patches keep a file's own line endings.** `make_breaks.py` used to save every patch with LF only. For a file
committed with CRLF, or with both kinds, the patch then no longer matched the file, and the proof run could apply it
only by ignoring whitespace (the "applies only when whitespace is ignored" warning). Now:
- the patch is saved byte for byte as git wrote it, so a CRLF line stays a CRLF line;
- a recipe is still written with `\n`: it matches either ending in the file, and the lines a `replace` adds end the
  way the lines around them do;
- `.bedrock/breaks/.gitattributes` (`*.patch -text`) is written beside the patches, so git never converts them on any
  machine;
- an older patch that lost its line endings is named out of date by `--check`; remaking it doesn't undo its proof
  record, because the record never depended on line endings.
The proof run keeps its second, whitespace-ignoring try for patches written by hand, and still warns when it needs it.
Tried on throwaway clones of two real apps: one patch in the first and eight of 59 in the second target files
committed with CRLF or mixed endings, and none of the nine applied without ignoring whitespace. Remade, every patch in
both applies as it is, and the proof records that matched before still match.

**A planted key is never written out.** A break for SEC-1 or SEC-16 has to put a realistic-looking key into the app
code. Written out in a recipe or a patch, it tripped the repo's own secret scan, stayed in history for good, and
looked like a real leak in every later scan. Now a recipe asks for one by name, `{{bedrock-fake:stripe}}` (16 kinds;
`make_breaks.py --fakes` lists them). The recipe and the patch keep those words. `mutate_check.py` writes the key in
their place only in memory, on the way into the throwaway copy, where the app's scanner has to catch it. Each kind is
one fixed value no provider issued, checked against gitleaks' default rules, and `scan_leaks.py` knows them all: one
that a scanner prints into a transcript is reported as bedrock's own and never counted. `make_breaks.py` refuses a
recipe with a key written out; lint warns about a patch or a recipe file that still holds one. The advice to
allow-list `SEC-1.patch` in the secret scanner is gone, except for a patch already in a repo's history.

**Known test values.** `scan_leaks.py --known-fakes FILE` (the sweep reads each app's `.bedrock/known-fakes.txt`, and
one file for every app named by `"leak_known_fakes"` in the config) marks a fingerprint as a value that only looks like
a key. It is separate from the rotated list and stricter: every line needs a date and a reason, a date in the future
doesn't count, and a line stops holding 180 days after its date, when the value counts as live again until someone
looks. A line that doesn't hold is named in the report and hides nothing. Every run, and every weekly sweep report,
says how many values and places the list hid, also when nothing is live. The owner fills the list in, never an agent.

**One browser launch helper, ready to copy:** `templates/browser-launch.mjs`, for DEV-4 and every check that opens a
browser (MEM-6 on a page, WEBMEM-1, WEBMEM-2, the Web Vitals half of PERF-1, UX-3, A11Y-9, A11Y-10).
- One kept profile per project, outside the repo, that it never deletes; a profile in the temp folder is refused, and
  so are more than three new profiles in ten minutes.
- One browser at a time on the whole machine: a lock that every project and every account shares (a CI runner
  installed as a service is another account), that a long run keeps alive and a crashed run doesn't leave behind.
- The browser never has to ask Windows whether the account's password is blank (the ask that counts as a failed
  sign-in): the helper writes the answer into the profile before every start, the first one included.
- No passkey prompt reaches the system: each page gets a software authenticator, and on Windows the system's own
  passkey window is switched off.
- `withBrowser()` closes the browser and gives the turn back even when the test throws.
Its ten tests use a stand-in for the browser, so bedrock's own tests never start one.

**From two apps' upgrades to 2.10:** one remade ten to twenty patches twice in two days, and recorded their proofs
again, partly because other code in the same files had changed. git's `index` line in a patch names the whole file's
contents, so it changes whenever anything in the file does. That line is now left out of the comparison, and a patch
that is still right isn't rewritten: a patch is out of date only when its own edit moved or changed (51 of that app's
59 patches read as up to date under both the old and the new rule; the other eight are the CRLF ones above). The
other app's test harness is where the launch helper's two Windows safeguards were first proven.

**From a second reading of v2.10.0's last five commits** (they had been tested, but read by nobody else):
- The signer rule missed a model's name written the usual way: "by claude-opus-5", "by Claude-Code", "by ChatGPT-5"
  and "checked by hand by the model" all passed as a person, though the rule it replaced caught them. The signer is
  now the words after the first "by", up to punctuation or a joining word, and a name counts however it is written
  ("by GitHub Copilot", "by the review subagent"). "By the owner, with the agent" is still the owner. No row in any
  app that was checked changes its verdict.
- A test runner followed by punctuation wasn't seen as one: `pytest; echo`, `(pytest)`, `sh -c "npm test"`,
  `cargo test&&x`. A row labelled `script` could run a test that way and skip the two rules for tests. `npm t`,
  `coverage run -m unittest` and `tsx --test` are known now too.
- The leak scan read only files with a known text ending, so a key in a `.patch`, a script or a `.env.local` was
  never looked at and the folder read as clean. It now reads every text file, and says how many files weren't text.
- The speed-up in v2.10.0's last scanner commit said "same results", and they weren't quite: a key's shape found in
  the middle of a word was passed over whole, so a real key that began inside it was passed over too
  (`task-list-notes-<key>` has another key's shape from its `sk-` on). The scan now steps one character past such a
  shape. Same speed.
- The weekly report said nothing about files the leak scan couldn't read (an archive, a transcript over the size
  limit), so they read as clean. It names them now.
- `sweep.py --accept` stopped with a traceback on a damaged state file; it starts the state again, as the sweep does.

**Left as they are, for the owner to overrule:**
- `npm run test:<name>` is not judged as a test runner. An existing test asks for exactly that (a scanner kept as a
  package script stays a script), so a test hidden behind such a script name is still judged as a script.
- The leak scan's Resend and Hugging Face shapes also match some long identifiers in code (`re_render_...`). Narrowing
  them would loosen the scan, so they stay; such a value can go on the known test values list.

## 2026.11.30 (v2.10.0, checklist 2026.11.30.1: the standards audit, incidents as checks, harder to fake)
The checklist was read against OWASP ASVS 5.0, the Top 10:2025, the API Security Top 10 (2023), MASVS, WCAG 2.2 AA,
NIST SSDF, SLSA and Cloudflare's Workers practices. `references/standards.md` is the result: every part of each
standard mapped to check IDs, what is left out on purpose, and the date they were read. 40 checks are new, 9 were
tightened, 3 joined the core; none was removed or loosened (144 checks before, 184 now; 36 core before, 60 now).

**From real incidents** (all core, so the standard level covers them):
- DEV-4: test browsers start only through one launch helper, one at a time, checked by a scanner. This brings back
  the subject of DEV-2, retired in 2026.11.19 as one machine's problem: it is a property of Chromium on Windows (a
  bare fresh profile makes a failed sign-in, and a suite of them locks the account), so any repo with browser tests
  can hit it. DEV-2 stays retired; the new ID is worded for any repo.
- SEC-14 (every secret the code reads is in the inventory, checked by a script) and SEC-15 (leaked means rotated;
  `scan_leaks.py` reads chat exports and agent transcripts for live-looking keys and never prints one). Why: a key pasted into a chat stays in the export for good, and a repo scan never sees it.
- REL-12 (a self-hosted runner only runs code the owner trusts: no fork- or comment-triggered job, pull-request jobs
  skip forks), REL-16 (who can push is read from the code host and dated) and REL-13 (every CI job has a timeout).
  REL-11 joins the core; where REL-12 says a repo must stay on hosted runners, REL-12 wins. Why: hosted minutes run out fastest when each change is tested more than once, and a runner on the owner's machine must never run someone else's pull request.
- DEV-5 (a usage budget for agents and automation) and AI-9 (model calls and loops are bounded, with a daily
  ceiling). Why: agent use can run far past what the work needs, and nothing stops it unless a budget does.
- PRIV-5 (pages load nothing from other companies' servers: self-hosted fonts and scripts), SEC-16 (no secret or
  billable key in the client), COST-2 (the worst bill is written down and capped), LEGAL-8 (the terms say who the app
  is for; no biometric identifiers without consent) and ABU-14 (everything the app sends is capped per recipient,
  sender and day).
- EXIT-7 (tests and dev scripts stop everything they start); DEV-1 joins the core.

**Speed and memory, as numbers.** perf-memory.md has a table of default budgets. MEM-1, MEM-2, MEM-6, PERF-1,
PERF-2, WEBMEM-1, API-1 and UX-3 now carry numbers (the checklist's new Revised table; a pass checked before a
tightening has to be checked again, and a tested one proven again). New: MEM-7 (memory given back within a minute;
graceful on a small machine), PERF-3 (a speed-budget regression test, core), WEBMEM-2 (long lists and pictures on a
phone). MEM-6 joins the core.

**From the standards:**
- ASVS, Top 10, API Top 10: WEB-11 (nothing given away by default), AUTHZ-4 (field by field: no mass assignment),
  AUTH-7 (signed tokens and outside sign-in checked in full), AUTH-8 (account changes confirmed and announced),
  AUTH-9 (password rules: length, no forced mix, nothing cut short), PRIV-6 (private answers never cached or leaked,
  no session token in page-readable storage), API-2 (no request state at module scope), NET-2 (other services'
  answers are untrusted), NET-3 (outbound TLS always verified), SEC-17 (constant-time comparison, tokens hashed at
  rest), OPS-10 (everything exposed is on a list).
- SSDF and SLSA: SEC-18 (new dependencies vetted, install scripts off by default), SEC-19 (fixes on a clock), REL-14
  (the release branch is protected), REL-15 (a second look before a merge), OPS-11 (every incident ends in a review
  and a check).
- MASVS: MOB-1 to MOB-4 (the phone app's network, what arrives from outside, what leaks from the phone, retiring
  old versions).
- WCAG 2.2: A11Y-8, A11Y-9 and A11Y-10 cover the level A and AA criteria that no check covered before, and A11Y-7 was
  tightened to name text alternatives, audio description and the language of parts.
- A new feature tag, `sms`, detected from the usual text-message providers.

**Harder to fake, harder to go stale** (v2.10.0; each has a test that fails without the change):
- A command that starts a test runner, or runs a file named as a test, is judged as a test whatever the row's Proof
  says. A row labelled `script` used to skip the rule that an assertion must fail, and the scan for tests that detect
  edits. This one has no grace period on purpose: a row that only "proved" by crashing never proved anything, so the
  next sweep will say `crashed` or `suspect-test` for it.
- The sweep reports a tested pass that is in the working tree but not committed on the swept branch ("not on
  <branch>"). It used to count it without proving it.
- The sweep remembers the strongest state it has seen for each app and reports anything weaker at every sweep, until
  it is undone or accepted (`sweep.py --accept`): a lower stage or level, a dropped part or feature, a pass that
  became n/a, an accepted risk or a hand-signed row, a row that disappeared.
- Lint refuses a manual pass on an owner's check (the checklist's new `Owner checks:` line), and any accepted risk,
  signed by an agent. It stops an agent signing out of habit; a false name is still for the owner to catch.
- A policy pass quotes its rule ("Dev servers"); lint looks for the words in the file, so a deleted rule turns red.
- `Manual expiry days` over 365 is an error (it switched expiry off).
- A tested pass on a tightened check needs a proof record made under the tightened checklist; a new date isn't one.
- These lint rules are warnings for a baseline still on an older checklist and errors once it has been moved up. A
  newly detected feature (`sms`) is a warning on an older baseline too.
- `scan_leaks.py`: keys right after an escaped line break (how a chat export stores a key pasted on its own line),
  UTF-16 files, a rotated list (`.bedrock/rotated-keys.txt`) so a rotated key stops counting, and no silent zero: a
  folder that isn't there is an error, and archives are named as skipped.
- bedrock's own tests compare the checklist with a recorded floor (`tests/fixtures/checklist-floor.json`): an ID that
  disappears without being retired, a raised stage, a dropped part or feature, manual or policy joining the accepted
  proof, a check leaving the core, or a row reworded with no Revised line fails the suite. Other tests hold the
  checklist to its own rules (unique IDs, valid values, a plain title for every core check, a how-to line for every
  new check).
- Proof records carry the checklist version they were made under. `doctor.py` says when the standards were last read.
- web-frontend.md named the retired LEGAL-6; it now names A11Y-3.

**A fresh reviewer read the whole change** (another model, no history, only the diff and the checklist). Fixed from
its report: the leak scan missing escaped keys and having no rotated list; REL-12 allowing pull requests from forks
and keeping "who can push" in unchecked notes (now the fork guard and REL-16); DEV-4's how-to saying the helper
deletes its profile; downgrades reported only once; the test-runner rule being easy to dodge by file name; EXIT-7,
PERF-3, OPS-10 and LEGAL-8 describing breaks or probes that couldn't work; SEC-19 and REL-15 with no proof type a
scanner can meet; WCAG criteria mapped to a row that didn't say them; a password-rules gap (AUTH-9); and several
wrong details in standards.md.

**Proved on a live stage-3 web app, in a throwaway copy** (the app itself untouched): its 22 existing proofs all come
back proven under this engine. 16 of the new or tightened checks were proven, each with its own break patch: DEV-4,
SEC-16, SEC-17, NET-3, PRIV-5, PRIV-6, LEGAL-8, ABU-14, AUTH-7, AUTH-9, AUTHZ-4, WEB-11, API-1, API-2, OPS-10 and
PERF-3. Seven found real gaps in the app, which is what they are for: SEC-14, SEC-18, COST-2, NET-2, REL-12, REL-13
and A11Y-8. The leak scan found no live-looking key in the app's agent transcripts. Proving them made three how-to
lines exact (a secret's name in help text isn't a leak; pictures people choose are disclosed, not listed; "other
hosts" means the platform's default address and retired ones) and gave the leak scan its private-key rule (a header
counts only with key material after it). Not run there: the phone, desktop and AI checks (the app has none of those
parts), the ones that need a browser (MEM-6 for pages, WEBMEM-1, WEBMEM-2, the Core Web Vitals half of PERF-1, UX-3,
A11Y-9, A11Y-10) and the ones a person signs.

**For existing baselines:** lint lists the new core checks as missing until `init_baseline.py <repo> --upgrade --level
<level>` adds their rows, so every swept app shows as needing attention until it has been moved up: it hasn't been
looked at against those checks yet. A standard run grows from 26 core checks to 48 for a typical web app with
accounts and email.

## 2026.11.30 (v2.9.6, the suspect-test scan reads code, not descriptions)
- In JavaScript tests, comments and regex literals are skipped before the scan for git calls and file times: neither can
  run git. A test that checks a workflow's own text (/git diff --name-only/) is no longer a suspect test. Strings stay
  scanned, since a shell command lives in one. The scan also sees git's arguments passed as a list
  (`spawnSync("git", ["diff"])`), which it missed before. Found by a web app's REL-1 proof, flagged in a weekly sweep.

## 2026.11.25 (checklist 2026.11.25.1, tested once)
- REL-11: each change is tested once, on a self-hosted runner, with the required check kept. Superseded runs cancel, docs-only
  changes skip tests, deploys reuse the pass and batch merged work, and nothing runs on a schedule on hosted CI. Why: a change tested two or three times uses hosted CI minutes two or three times as fast, and they run out mid-release.

## 2026.11.23 (extra folders for proofs)
- A repo can name large untracked folders its proofs need (an image model, test media) in `.bedrock/deps.json`;
  the throwaway copy copies them in like dependency folders. Plain folders inside the repo only: links, junctions,
  `..`, `.git` and `.bedrock` are refused (tested). Found by a desktop app's memory test that skipped in every proof
  because its image model never reached the copy.

## 2026.11.23 (checklist 2026.11.23.1, every screen size)
- RANGE-4: every screen size, laptop to 4K. The layout uses the width, nothing sticky is taller than the window, body
  text 16 px+, lines 45-90 characters, one type scale. Script proof at four widths, through the launch helper.
- Readiness page, "Quiet column" (picked from three mocks): the column
  shows one layer per state sized by its count, so it always fits the window (tap a layer to show only those checks);
  one reading column of 760 px; from 1700 px wide every check moves into a third column. "Your part" is a numbered list
  (first 6, then "Show all") instead of one long paragraph. Found on a 4K screen with 127 checks.

## 2026.11.20 (v2.9.5, a web app's standard run)
- The suspect-test scan reads a proof's test files and the test helpers they import, no longer the app modules they
  import. One app's sync agent reads file times to spot changed files, so every agent test was flagged though none
  detected edits (tested: a test importing an app module that reads st_mtime is judged proven).

## 2026.11.20 (checklist 2026.11.20.5, leave nothing behind)
- EXIT-4: quiet when idle (under 0.5% CPU, no graphics use in the background; no busy polling). A slow check.
- EXIT-5: disk stays bounded (logs, caches, backups, temp files each capped and pruned, with a test). Core. Found by a
  desktop app keeping a 1 GB backup before every update with no limit: 14.5 GB in 5 days.
- EXIT-6: crash-safe exit (helpers exit when the app is killed or crashes). Core.

## 2026.11.20 (v2.9.4)
- bedrock drops GIT_DIR, GIT_INDEX_FILE and the other repository-locating variables for itself and everything it
  starts, so running it from a git hook can't make its throwaway copy act on the real repository (tested: the copy's
  `git init` and `git config` reach the real repo without it). REL-1 guidance: tests that run git on another path must
  clear `GIT_*` too.

## 2026.11.20 (v2.9.3, a desktop app's standard run)
- Python commands use the app's own interpreter: the copy's `.venv`, else the repo's or (for a git worktree) the main
  checkout's `.venv`, else `BEDROCK_PYTHON`; sweep apps can name `"python"`.
- mutate_check says why asked-for IDs were skipped (not in BASELINE.md, not `pass` yet, not a runnable proof), notes
  a proof type the check won't accept before proving it, warns when a break applies only with whitespace ignored, and
  gives fix hints for `crashed`, `suspect-test` and `stale-break`.
- make_breaks says when a file isn't committed yet. Lint explains why any test-folder change makes a proof stale.
- evidence.md: a role ("the maintainer") is fine in `by <who>`, keeping personal names out of shared files.

## 2026.11.20 (v2.9.2, a stage-3 web app's light run)
- Detection: url-fetch ignores a Worker's own `fetch(req, env, ctx)` handler and code that runs in the browser
  (public/, static/, www/...); a tray app also counts as desktop; `app.run()` with no arguments (a GUI event loop)
  isn't a server; `.github/` isn't app code. BASELINE.md's `Detected:` line keeps every reason.
- An install or build step (`npm ci`, `pip install ...`) in Evidence isn't test coverage, in the report or in lint.
  Lint warns for any covered note with no test command, and for rows the baseline's stage, parts or features no
  longer call for.
- plan.py without a baseline says "not assessed yet" instead of counting every check as "to build".
- The report lists every test command a row names.

## 2026.11.20 (v2.9.1: a stranger's install test, the sweep page, forecasts that learn)
- README: a "first proven check" walkthrough (plan, draft, one test per check, a recipe, the row, prove, lint, report),
  every script in one table, `--level` flags next to the slash commands, `doctor.py` at install. evidence.md shows the
  recipe format.
- `sweep.py --pages DIR` (or `"pages"` in the config) rebuilds each app's readiness page and writes one page with every
  app at a glance. Apps can name the branch they ship from (`"branch"`).
- Forecasts learn: `plan.py <repo> --done <level> --minutes N` records a real run; with 2 runs at a level (or 3 overall)
  estimates scale by the median of actual / forecast, clamped to 0.5-2.5x.
- A baseline with no `Level:` line made from core checks reads as standard (not full), with a warning to add the line.
- Report: "more checks" counts from the rows already listed, n/a rows are named in the headline, and the level sentence
  says what the level means rather than claiming it's done. Lint warns when Notes say covered but Evidence names no test.

## 2026.11.20 (checklist 2026.11.20.4: getting ready for the stores)
- REL-10: tested on every platform it ships to (each desktop OS, each browser engine, each phone OS), on every change.
- STORE-2 (store pipeline proven with a real test build before the first submission) and STORE-3 (more than a
  website; store-only differences behind one tested flag), both at stage 2, so a phone app is ready before review.
- mobile-capacitor.md: where builds run (hosted Mac builds by hand, tests in ordinary CI) and how to meet both.
- mobile-capacitor.md: lessons from a first real TestFlight run (shell, signing, upload checks, review, feel).

## 2026.11.20 (checklist 2026.11.20.3)
- REL-9: one version source and plain-language release notes (ops-release.md, "Versions and release notes").
- `init_baseline.py --upgrade` also moves the `Checklist version:` header to the current checklist.

## 2026.11.20 (v2.9: the readiness page)
- `report.py --html` writes an interactive page from `templates/report.html`, self-contained and offline. It shows:
  - the checks as layers of ground (gaps, items for the owner, covered by a test, proven bedrock; checks not yet
    assessed at a higher level shown below);
  - a one-sentence verdict, and the owner's part and the agent's part in time;
  - the next steps in order;
  - a side-by-side comparison of light, standard and full: what each does, code changes, agent time, owner time,
    when to run it and what it's for;
  - filters, and every check in plain words, with its test and notes on demand.
- `references/plain.json` holds plain titles and reasons for the core checks, and an action for each check only a
  person can do.
- Full is suggested as an overnight run when it would take more than about 3 hours.
- Notes starting with "gap" count as gaps even when a test is named. Lint problems are worded for first-time readers.

## 2026.11.20 (v2.8.1, desktop app light run)
- App name comes from the origin remote or the main checkout, not a worktree's folder.
- New baselines include `Parts override:` and `Features override:` lines.
- Feature checks join the core where the feature exists: WEB-4 (SSRF, now also for desktop and local apps that fetch
  URLs), WEB-5 (import bombs and traversal), WEB-10 (webhooks), AI-1 and AI-5. Checklist 2026.11.20.2.
- Detection flags a server bound to every network address (`Risk spotted:` in the draft, `!` in plan), only where the
  address is passed to a server, so fallback strings don't count.
- plan.py: counts add up (proven + named + to build + a person + slow + n/a = total), says when existing tests can't be
  read yet, lists features it didn't detect for the owner to confirm.
- COST-1 names CI minutes. report.py says where it wrote, and lists gaps apart from rows covered by a test.

## 2026.11.20 (v2.8: levels, a plan up front, desktop case study)
- **Levels:** `light` (assess the core checks, change and prove nothing, can't pass a gate), `standard` (prove the
  core; recommended and the default for new baselines) and `full` (every check, slow ones included). The level is a
  `Level:` line in BASELINE.md; lint, gate, report and sweep read it. Baselines from before levels count as `full`.
- `init_baseline.py --upgrade --level <level>` moves a baseline up, keeping every row, status and proof and only
  adding what's missing, so nothing is redone.
- `plan.py`: before any work, what each level would take (checks, already proven, test named, to build, slow,
  what a person signs off) and a rough time range. Read-only.
- `make_breaks.py`: break patches from text recipes in `.bedrock/breaks.json`, remade in seconds when code moves;
  `--check` lists stale ones. It undoes its edits with `git apply -R` and skips files with uncommitted changes.
- A red run on unbroken code is re-run twice: if it passes, the result is `unstable` (flaky), not `baseline-red`.
- Every non-proven result keeps the end of its output (`output_tail` in mutate-latest.json), and the summary names the file.
- Seconds per check and in total, plus bedrock and checklist versions, on every result, proof record and report.
- Lint warns when a proof's files name the repo's own absolute path (the proof would test the real tree, not the copy).
- Checklist 2026.11.20.1: `Slow checks:` line; EXIT-3 (no leftovers: startup entries, tasks and handlers removed
  when an app moves or retires a part); DIST-1 (ships as its own named, versioned executable, never "python" in Task
  Manager or Startup apps); TIME-1 allows deliberately local times with the reason written down.
- Docs: undo a break with `git apply -R`; a gitleaks allow-list for the SEC-1 break; REL-1 says where a local hook is
  switched on; uninstall tests only run with a scratch APPDATA.
- A frozen fixture (fixed history and a proof record made by this version) fails if an engine change would reject
  existing proofs. Tests: 44, each new one checked to go red without its fix.

## 2026.11.20 (v2.7.1, web app case study finding 9)
- The decoy goes where git apply actually puts the break (read from `git diff -U0` after applying), not at the
  patch's recorded line, which goes stale when code is added above it.
- The decoy is never inserted inside a multi-line string, template literal, block comment or after a backslash
  continuation (a light scanner for Python and C-family files). Before this, a decoy landing inside a multi-line SQL
  template broke the query and a good test was reported as a tripwire.
- A break whose recorded lines drifted by more than 3 lines still runs, with a warning to remake it.
- Tests: 34 (the new placement test goes red with the fix removed).
- LEGAL-1: policy points in plain words, a sentence or two each, every fact checked against the code.

## 2026.11.20 (v2.7, after the verification red-team)
- The copy is a snapshot of the commit without `.bedrock/` and without history (git archive into a fresh one-commit
  repo): no git objects hold the patches, nothing points back at the real repo.
- bedrock's files are read from git objects (exact bytes; symlinked patches refused, also in lint); patches are
  applied from stdin, never written where a proof could find them.
- Assertions judged structurally for Python and JavaScript (the AssertionError must come from a test file); printed
  failure text and crashes no longer count. Patches are scanned hunk by hunk (so "+++" content lines aren't skipped);
  binary patches refused; added assertions, raises, throws, exits and markers refused. Output and eval may be added
  (breaks of "no secrets in logs" and "no eval" need them).
- Reset also removes dependency folders a test created and anything left beside the copy.
- suspect-test: test files that call git, read file timestamps or look for the decoy aren't proven (scanner proofs
  exempt).
- Proof records hash the whole test tree, so gutting a helper forces a re-prove.
- Documented what still can't be stopped (deliberately deceptive tests). Tests: 32.

## 2026.11.20 (v2.6, after the final red-team)
- Break checks reset the copy before every run (tracked files restored, untracked removed, dependency folders kept),
  so no state carries between runs.
- `.bedrock/` is read into memory and removed from the copy; patches are applied from a temp file outside it, so no
  proof can read the patch meant to break it. Tracked meta files are skip-worktree, so the copy's `git status` is clean.
- Patches may not add assertions, raises, throws, exits or failure messages at any indent; BEDROCK-FAIL counts only for
  script proofs.
- Decoys insert a comment line in the middle of each touched file next to the patched code (not just a trailing
  newline), so content-hash tripwires are caught too.
- Break paths must be committed files under .bedrock/breaks/ (no absolute paths or ..), checked by lint and mutate.
- Tamper checks also cover odd files in .git/objects; changes to the real working tree during a proof are reported.
- Lint: a deleted covered file forces a re-prove; a missing Stage line, a table with no rows and invalid UTF-8 are
  clear errors; BOMs are ignored. The sweep re-proves even deferred apps, and one bad baseline never stops it.
- Tests: 27, including every attack from the final red-team; no temp folders left behind.

## 2026.11.20 (v2.5, after the first web app case study)
- Throwaway copies get every node_modules/.venv next to a tracked package.json or pyproject (monorepos, tests/), and
  keep `.bedrock/` outside the working tree, so whole-repo scanners never flag the break patches.
- Failure output leads with the first error line (a missing module no longer hides behind "test failed").
- Lint resolves `cd dir && ...` commands, keeps dot-folders (.github/...), and ignores bare filenames that are
  arguments. `--core` now ignores missing and open rows outside the core.
- init_baseline leaves the gate answer blank until the owner answers (`--answer`).
- Docs: one check one test run alone; who may sign a manual check (agent reviews vs owner-only checks).

## 2026.11.20 (v2.3, after the red-team and real-use reviews)
- Honest trust model: proofs are the repo's own code with your trust; bedrock stops accidents and corner-cutting, not
  malicious repos. Containers or CI for untrusted code; a GitHub Actions template.
- Tamper detection: the real repo's hooks, config, info and refs are fingerprinted around every proof; a change stops
  the run as "tampered" and puts hooks, config and info back. Clones drop their reflog (it held the real path).
- Escapes: processes started via WMI or the Task Scheduler are detected, ended and reported; those commands are refused.
- No username in the proof's environment; version-manager variables kept so pyenv/nvm/volta still work; POSIX uses
  .venv/bin/python; BEDROCK_TMP sets where copies go; cleanup failures are reported.
- Anti-gaming: patches are parsed by git itself (non-standard headers rejected); a decoy check catches tests that only
  detect edits ("tripwire"); a crash or exception is "crashed", only an assertion failure is proven; zero tests run is
  "no-tests"; records hash the files they cover, so editing the test or code forces a re-prove; no shared commands or
  identical patches; the sweep re-proves every tested pass by default.
- Patches tolerate CRLF/LF drift. lint --gate (and --gate --core) answers "ready for this stage?"; sweep --strict exits
  1 for CI; separate Parts override and Features override; policy evidence outside the repo is flagged.
- Detection: plain node:http route tables, typed 0.0.0.0 defaults, hand-parsed uploads, "POST /signup" routes.
- Core checks (about 30) for a fast path: init_baseline --core.
- Checks: OPS-8 data survives restarts, AUTHZ-3 deny by default, WEB-8 OS/template/deserialisation injection, WEB-9 TLS
  and HSTS, A11Y-6 forms, A11Y-7 reflow/language/captions, OPS-9 ownership and dependency inventory, AI-6/7/8 (LLM03,
  04, 08, 09), REL-8 progressive rollout. WEB-5 now applies to any file processing. Stage 2 trimmed: block-list
  editing, human checks, service caps alerts, trial limits, attack runbook, 2FA, design system, i18n, older-phone
  testing, page-memory budgets, Web Vitals, sync conflicts, job idempotency, email authentication and the threat
  model move to stage 3.
- bedrock's own test suite: tests/test_bedrock.py (13 tests).

## 2026.11.19 (v2.2, after the second review)
- Pushes blocked at the source: proofs run with every git transport off (including local paths), an empty global git
  config and no credential helper.
- Credential files out of reach: HOME, USERPROFILE, APPDATA, LOCALAPPDATA and TEMP point at an empty folder per command.
- The refusal list looks inside sh -c, bash -c, cmd /c, powershell -c, node -e and python -c, follows python -m, uvx,
  pipx run, npm exec and pnpm dlx, and refuses make deploy and deploy scripts. It no longer refuses rm of a single file,
  read-only gh api or npm scripts like deploy:check.
- Break checks: "crashed" when a test or ci proof fails without an assertion failing; patches adding a top-level
  exit, raise or throw are bad-break; broken-build is judged only on output that is new compared with the clean run.
- Proof records must point at a commit in the branch's history; --no-proofs removed.
- A detected feature missing from BASELINE.md is an error (its checks would be skipped); sign-up and sign-in imply
  accounts; "ai" means language-model features, not any ML library.
- Clean errors for an unknown ref; retired IDs say to drop the row.

## 2026.11.19 (v2.1, after a staff-engineer review)
- Safety: throwaway clones have no git remote; dependency folders are copied, not linked; commands get a scrubbed
  environment with no credentials; the refusal list parses each command (cloud CLIs, infra tools, pushes, publishes,
  recursive deletes) and is documented as a speed bump, not a sandbox. Repo-level overlays can't change approvals.
- Refs: every script reads committed files at a git ref (default HEAD), so branch work can be proven before merge.
- Anti-gaming: break patches may not touch tests, the proof's files or .bedrock/, or delete files; a failure that only
  means "the code didn't load" is broken-build, not proven; the test must pass again after the patch is undone;
  `--record` writes .bedrock/proofs.json and lint requires a matching proven record for every tested pass; manual
  proof needs "by <who>", existing paths and no future dates; accepted-risk needs who and a date within a year;
  each check needs its own patch; duplicate rows are keyed by ID and part.
- Table parsing handles pipes inside backticks and escaped pipes.
- Detection: frameworks (Express, Fastify, Hono, Nest, Next, Django, Flask, FastAPI, Rails, Go, Spring), containers
  and hosts; binding to 0.0.0.0; terms and privacy pages by file; folders of prototypes; features.
- Features dimension: feature-specific checks (payments, ai, email, uploads, url-fetch, sync, user-content,
  sensitive-data, accounts) apply only when present.
- Sweep: runs only apps listed in the config; gate questions due when a "build" app grows or a "later" date passes;
  warnings and open counts in the report; config mistakes reported.
- Checks added: AUTH-4/5/6, AUTHZ-2, WEB-7, LOG-1, SEC-12, A11Y-3/4/5, AI-2 to AI-5, OPS-6, OPS-7, DATA-4, REL-7,
  LEGAL-7. Split: WEB-2 (injection) and WEB-7 (XSS), A11Y into five, AI into five. REL-6 now covers every part with
  SLSA provenance. SEC-6 applies to apps taking money or holding sensitive data. Retired: DEV-2 and DEV-3 (house rules,
  now overlay examples), LEGAL-6 (moved to A11Y-3).
- Platform guides added: Node servers, Python web, containers, Vercel/Netlify.

## 2026.11.19 (v2)
- Proof types (test, ci, script, manual, policy) instead of "every pass needs a test"; manual proof expires.
- Break patches and `mutate_check.py`: a tested pass must turn red when its protection is broken, or it's "blind".
- Scripts: `detect_stage.py`, `lint_baseline.py`, `run_baseline.py`, `mutate_check.py`, `sweep.py`. Runs happen in
  throwaway clones, one command at a time, with timeouts, whole-tree cleanup and refusal of deploys and live changes.
- One status set: pass, open, regressed, stale, n/a, accepted-risk. No "weak pass".
- One row per check with stable IDs, parts and a checklist version, so baselines learn about new checks.
- Stages per part, tie-breakers, overrides, and "later" answers remembered with a next-ask date.
- Standards moved inside the skill and made general; personal settings moved to a local overlay.
- Added: supply chain, secrets and operator-account security, config separation, crypto, outbound-call resilience,
  data versioning, time zones, docs, start-up time, CSRF/cookies/CORS, SSRF, upload bombs, open redirects, idempotent
  jobs and race safety, email authentication, Core Web Vitals, AI feature safety (OWASP LLM Top 10), threat model,
  signed reproducible releases with SBOM, domain security, SLOs, an exit plan, handover. Mapped to OWASP ASVS 5.0
  levels, the OWASP Top 10:2025 and WCAG 2.2 AA.

## 2026.11.19 (v1)
- First version: four stages, a prose checklist, a BASELINE.md table, a weekly sweep.


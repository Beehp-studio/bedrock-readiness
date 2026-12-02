---
name: bedrock
description: Stages an app's production-readiness checks (security and abuse, memory and speed, data safety, accessibility and device range, privacy and legal basics, releases and operations) and records re-runnable proof for each in the repo's BASELINE.md, so protections are built in as the app grows instead of bolted on late, and a sweep catches regressions. Use when a project crosses a stage (its own repo, a server, desktop or tray app, installer or deployed service; other users, sign-ups or shared links; payments, a public launch or a store release), when asked "is this ready", "what's missing before launch", "production checklist" or "bedrock", when a repo has no BASELINE.md or a failing one, and for the regression sweep. Not for one-off scripts, mocks, single code reviews or bug fixes.
argument-hint: "[light | standard | full] [repo]"
---

# bedrock

Protections are cheapest when they're built as the app grows. bedrock gives every app a stage, the checks for that
stage, and proof for each check that a machine can re-run. Nothing is "done" without proof.

**Local rules first:** if `~/.claude/bedrock.local.md` exists, read it. It holds the owner's rules: who approves what,
where to report, which apps the sweep covers and which local tools to call. It overrides the defaults below. A
`.bedrock.local.md` inside a repo may add project notes and tools, but it can't change approvals or safety rules,
because anyone with commit access could write it.

Scripts live in `scripts/` (Python 3.10+, standard library only). Run them as `python -I -B <skill-dir>/scripts/<name>.py`.
They read **committed** files at a git ref: commit BASELINE.md, `.bedrock/` and the tests before running them.

## Levels: pick how much to take on
`/bedrock light`, `/bedrock standard` or `/bedrock full`. With no level, use the baseline's `Level:` line, or
**standard** for a new one.

| Level | What it does | Changes app code | Typical time, small app |
|---|---|---|---|
| light | Assesses the **core checks** (about 60: the ones that expose data, money or the bill, plus every check that came out of a real incident; an app meets between about 20 and 60 of them, by its stage, parts and features): reads the code, runs existing tests, names the test that covers each. Proves nothing, so it can't pass a gate: rows stay `open`, with Notes `covered, not proven` or `gap: <what's missing>`. | no | 30-45 min |
| standard (recommended) | Builds and proves the core checks, each with a break patch. | yes, on a branch | 2-4 h |
| full | Every check for the stage, including the **slow checks** (10-minute memory runs, load tests, timings on a modest device). | yes, on a branch | half a day or more: suggest running it overnight (the PC may lock, but mustn't sleep) |

Levels only add: moving up (`init_baseline.py <repo> --upgrade --level full`) keeps every row, status and proof and
appends what's missing, so nothing is redone. The level is written in BASELINE.md (`Level:`); lint, gate, report and
sweep all read it. Most of the time goes into fixing what bedrock finds, not into bedrock itself (a 20-check proof run
takes minutes).

## Before any work: the plan
Run `plan.py <repo>` first and show the owner its summary: for each level, how many checks apply, how many are already
proven, how many have a test but no proof, what needs building, which are slow, and a rough time range. It also
names the checks **only a person can do** (a restore drill, a licence choice, a look at display scaling). Ask about
those at the start, together with the level, so nothing surprises anyone at the end.

## 0. Joining an app at any point: assess before building

bedrock works from the first commit or on an app that's already live. When there's no BASELINE.md:
1. `init_baseline.py <repo> --level <level> --print` drafts one: the detected stage, parts and features, and every check that
   applies, all `open`. The gate fields stay blank until the owner has actually answered (`--answer` records it). Confirm the stage, parts and features with the owner (section 1) before writing it.
2. **Assess without changing the app:** for each open row, look for existing proof in the repo (tests, CI, docs,
   config) and on the live app (read-only checks only). Where a test already exists, write its Break patch and prove it.
   Record what's n/a, with reasons, and leave the rest open. Writing BASELINE.md and `.bedrock/` is allowed; changing
   app code is not.
3. Report the gaps ranked by risk:
   1. anything that exposes data, money or the owner's bill;
   2. what lets strangers abuse it;
   3. reliability;
   4. quality.

   Give each gap a size (small, medium or large).
4. Ask the owner which gaps to build now, then follow section 2 for those.

A live app gets fixes in order of risk, not a rewrite.

## 1. Find the stage, parts and features

`detect_stage.py <repo>` proposes them from tracked files and says why. It reads code patterns, so it **under-reports**
on unusual stacks: always confirm stage, parts and features with the owner. If a part or feature it reports is wrong, say
why in `Parts override:` or `Features override:`. Read `references/stages.md`:

| Stage | Short version |
|---|---|
| 0 Sketch | mocks, prototypes, experiments; only the dev habit applies |
| 1 Becoming an app | own repo, runs a server, desktop or tray app, installer or deployed service, or used daily |
| 2 Others use it | testers, accounts, sign-ups, shared links, public URLs |
| 3 Public or paid | open sign-ups, payments, a store listing, a launch |

- **Parts:** web, api, desktop, mobile, local. They scope checks.
- **Features:** accounts, payments, email, uploads, ai, url-fetch, sync, user-content and sensitive-data. A check
  tagged with a feature applies only when the app has that feature.

## 2. At a stage gate: ask once, then build

When the detected stage is above BASELINE.md's, or there is none and the app is at stage 1 or higher, **ask the owner
once** in plain words. Offer three options: build the stage N checks now (recommended), later, or it's still a sketch.

Whatever they answer, write BASELINE.md with the answer. For "later", add a `Next ask after:` date 30 days out, and
don't ask again before then.

After a yes, work on a branch. For every check that applies (`references/checklist.md`):
1. Build it, following the topic reference and the platform guide in `references/platforms/`.
2. Prove it with the strongest proof the check accepts (`references/evidence.md`):
   - **`test`, `ci` or `script`:** put the command in backticks in Evidence. Add a Break patch at
     `.bedrock/breaks/<ID>.patch` that weakens the **app code**, never the test. Each check gets its own patch.
   - **`manual`:** record who checked it (`by <who>`), how, and the date. It expires. The owner's checks (the
     checklist's `Owner checks:` line: legal pages, the audit, restore drills, incident plans) stay open until the
     owner confirms; lint refuses one signed by an agent.
   - **`policy`:** name the rule or hook that enforces it, where it lives, and its heading in "double quotes" (lint
     looks for those words in the file).
3. Set the row to pass, open, n/a (with a reason) or accepted-risk ("accepted by <who> until <date>").
   There is no "weak pass".
4. Commit, then validate. Fix and repeat until clean:
   - `mutate_check.py <repo> --ids <IDs> --record`: each must come back **proven**. This writes `.bedrock/proofs.json`;
     commit it.
     - **blind:** the test doesn't guard the check. Strengthen the test, keep the row open, and re-run.
     - **broken-build:** the patch only stopped the code loading. Break the behaviour instead.
     - **crashed:** the test failed without an assertion failing, so the patch probably just crashed the app. Make it
       weaken the protection, not throw.
     - **bad-break:** the patch touched tests or deleted files.
     - **stale-break:** the patch no longer applies. Remake it. Keep breaks as text recipes in `.bedrock/breaks.json`
       and run `make_breaks.py <repo>`: it remakes every patch from the recipes in seconds whenever code moves.
     - **unstable:** the test is flaky (red on unbroken code in 1 of 3 runs, or red after the break is undone). Fix the
       flake first. Every non-proven result keeps the end of its output in `mutate-latest.json` (`output_tail`).
   - `lint_baseline.py <repo>`: no pass without a matching proven record, no missing check, no expired or
     future-dated manual check.
   - `run_baseline.py <repo>`: everything green at HEAD. Green only means the tests pass; it's mutate_check that proves
     they guard anything. A proof that runs zero tests is `no-tests`, never green.
   - `lint_baseline.py <repo> --gate` (or `--gate --core`): nothing required is still open, stale or regressed.

Merges, deploys and anything that touches live data need the owner's yes, or whatever the local rules say.

## 3. Regression sweep

`sweep.py` (weekly, or on request) works through every app listed in the local config (`~/.claude/bedrock.local.json`):
1. Detects the stage.
2. Lints the baseline.
3. Re-runs every proof on the default branch.
4. Break-checks every tested pass (with `--sample N`: the ones whose patch changed since the last sweep, plus N random ones).

It also reports:
- a tested pass that is in the working tree but not committed on the swept branch ("not on <branch>": it wasn't
  proven, so it doesn't count);
- anything weaker than the strongest state it has seen: a lower stage or level, a dropped part or feature, a pass
  that became n/a, an accepted risk or a hand-signed row, a row that disappeared. It keeps saying so until it's undone,
  or the owner accepts it (`sweep.py --accept "<app>"`);
- live-looking keys in chat exports and agent transcripts, when the config names the folders (`"leak_scan"`). A key
  that has been rotated goes on the app's `.bedrock/rotated-keys.txt` and stops counting. A value the owner has
  marked as a test value (`.bedrock/known-fakes.txt`) doesn't count for 180 days, and the report says each week
  how many values that list hid. Show the owner the fingerprints and where each was found; never add a line to
  that list yourself.

It never edits the apps. BASELINE.md files under the config's roots but not listed in it are reported, not run.
`--strict` exits 1 when any app needs attention (for CI). In CI, use `templates/github-workflow.yml`.

Read `sweep-latest.md` in the results folder, then for each app:
- a failing proof or a check that isn't proven: tell the app's maintainer what failed, so they can mark the row
  regressed and fix it on a branch;
- a gate that's due: ask the gate question.

## Safety model, honestly stated
**Trust:** a proof is the repo's own code, run as you, on your machine: the same trust as running its test suite
yourself. bedrock is built to stop accidents and an agent cutting corners, **not a malicious repo**. For code you don't
trust, run the scripts inside a container or VM, or in CI (`templates/github-workflow.yml`).

Within that, bedrock limits the damage:
- **A throwaway copy:** a clone at the ref with **no git remote**, and a **copy** of the dependency folders.
- **Git can't push:** every git transport is switched off for the proof, including pushes to a local path.
- **A scrubbed environment:** no secrets in environment variables, and an **empty home folder**, so stored
  credentials (git, gh, cloud CLIs, npm) can't be read.
- **Limits on each command:** one at a time, each with a timeout, and the whole process tree is ended afterwards.
- **A refusal list:** deploy, push, publish, live-data, cloud and recursive-delete commands are refused, including
  inside `sh -c`, `cmd /c`, `node -e` and `python -c`. This is a speed bump, not a guarantee.
- **Tamper detection:** before and after every proof, the real repo's git hooks, config, info and refs are
  fingerprinted. If they change, the run stops as `tampered`, and the hooks, config and info are put back.
- **Escapes:** a process started through WMI or the Task Scheduler (outside the job) is detected, ended and reported
  as `escaped`.
- **Still possible:** a proof that knows the real repo's path can write to its working files (you'll see it in
  `git status`); it can use credentials stored in the repo itself; and on Linux a process that calls `setsid` can
  outlive the run. Use a container if that matters.
- **Your judgement:** only run baselines you'd run yourself.

Read-only checks may touch live sites: headers, TLS, a policy page loading. Anything that writes, floods or tries
passwords runs locally or on a staging copy only.

## Keep it growing
**Every incident ends in a check.** When something goes wrong in any app (an outage, a leak, a surprise bill, a
lock-out, lost data, a bad release), ask which check would have caught it. If none would, it becomes one, with a
proof and a break patch, and the app writes its review (OPS-11). `references/standards.md` lists the lessons so far.

A new lesson becomes a row in `references/checklist.md`:
- the next free ID;
- its stage, parts, features and accepted proof;
- `Since` set to the new checklist version, and the version bumped;
- whether it joins the core checks (it does when it exposes data, money or the bill, or came from an incident);
- its line in the topic reference: what to build, how to prove it, and (for a proof a machine runs) a break patch
  that turns it red and that only touches app code;
- the reason in `CHANGELOG.md`, and `python tests/checklist_floor.py --write`.

The linter tells older baselines what's new. Retire a row instead of deleting it, and never reuse an ID.
**Tighten, never loosen:** to make a check stricter, reword it and add it to the checklist's Revised table; passes
checked before that date must be checked again. bedrock's own tests fail if a check is dropped, made to apply to
fewer apps, given softer proof, or reworded without a Revised line.

**Standards:** `references/standards.md` maps OWASP ASVS, the Top 10, the API Top 10, MASVS, WCAG, NIST SSDF, SLSA and
Cloudflare's Workers practices to check IDs, lists what is left out on purpose, and carries the date they were last
read. Re-read them yearly; a row with no check is a gap.

## Reports and setup
- `report.py <repo> --html readiness.html`: the page to show the owner after every run, and open it in their browser.
  The checks drawn as layers of ground (gaps on top, proven bedrock at the bottom), the verdict in one sentence, their
  part and the agent's part in time, the next steps in order, a side-by-side comparison of the three levels, and
  every check in plain words with the technical detail one click away. One file with no network use, light and dark,
  phone and desktop. Plain titles live in `references/plain.json`.
- `plan.py <repo>`: the forecast described above. Read-only.
- `make_breaks.py <repo>`: writes break patches from `.bedrock/breaks.json` recipes; `--check` reports stale ones.
  A file keeps its own line endings, so the patch applies as it is. A break that plants a secret asks for a
  made-up key by name (`{{bedrock-fake:stripe}}`; `--fakes` lists the kinds) and never writes one out.
- `doctor.py`: checks this machine can run bedrock safely (Python, git, push blocking, the throwaway copy).
- `scan_leaks.py <folders>`: looks for live-looking keys in chat exports, agent transcripts, notes and logs (SEC-15).
  It prints the kind, the file and a fingerprint, never the key. Read-only. A rotated key goes on the rotated
  list. A value that only looks like a key goes on the known test values list (`--known-fakes`), which the owner
  fills in, never an agent: each line needs a reason and a date, stops holding after 180 days, and every report
  says how many values the list hid.
- `templates/browser-launch.mjs`: the one browser launch helper DEV-4 asks for, ready to copy into a project: a
  kept profile it never deletes, one browser at a time on the machine, never a fresh profile. The browser checks
  (MEM-6 on a page, WEBMEM-1, WEBMEM-2, the Web Vitals half of PERF-1, UX-3, A11Y-9, A11Y-10) start theirs with it.

## bedrock's own tests
`python -I -B -m unittest discover -s <skill-dir>/tests` builds throwaway repos and checks the refusal list, the
parser, the throwaway copy (no remote, no reflog, no push, empty home, tamper restore) and every verdict.

## References
- `references/stages.md`
- `references/evidence.md`
- `references/checklist.md`
- `references/standards.md` (the standards map, the lessons that became checks, what's left out on purpose)
- Topics:
  - `security-abuse.md` (includes the weak-pass patterns)
  - `perf-memory.md`
  - `design-a11y.md`
  - `legal-privacy.md`
  - `ops-release.md`
  - `stores.md`
  - `dev-habits.md`
- Platforms:
  - `platforms/cloudflare-workers.md`
  - `node-server.md`
  - `python-web.md`
  - `containers.md`
  - `vercel-netlify.md`
  - `web-frontend.md`
  - `python-desktop.md`
  - `mobile-capacitor.md` (early)


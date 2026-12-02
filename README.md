# bedrock

*Not connected to Amazon Bedrock or AWS.*

**Production readiness you can re-run.** bedrock is a [Claude Code](https://code.claude.com) skill. It gives an app a
stage (sketch, becoming an app, others use it, public or paid) and the checks that stage needs, and records proof for
each check that a machine can re-run. A weekly sweep catches anything that quietly comes undone.

What makes it different from a checklist: **every tested check needs a break patch.** That's a small change that
weakens the protection in the app code. bedrock applies it in a throwaway copy, and the test must fail because an
assertion failed (not a crash), then pass again once the patch is undone. A test that can't fail doesn't count.

## What it covers
About 185 checks, scoped by stage, by part (web, api, desktop, mobile, local) and by feature (accounts, payments,
email, uploads, ai, ...). They cover:
- security and abuse (mapped to OWASP ASVS 5.0, the Top 10:2025 and the API Security Top 10);
- accounts and authorisation;
- AI features (OWASP LLM Top 10);
- memory and speed on modest devices;
- data safety and backups;
- accessibility (WCAG 2.2 AA);
- privacy and legal basics;
- phone apps (OWASP MASVS);
- supply chain and CI (NIST SSDF, SLSA);
- releases, operations, incidents and app-store readiness.

`references/standards.md` maps each standard to the checks, and says what is left out on purpose.

About 60 **core checks** come first: the ones that expose data, money or your bill if missing, plus every check that
came out of a real incident. An app meets between about 20 and 60 of them, by its stage, parts and features.

## Three levels
In Claude Code, type `/bedrock light`, `/bedrock standard` (recommended) or `/bedrock full`. By hand, pass the same
word to the scripts with `--level`.
- **light:** assesses the core checks and names the test that covers each. It changes nothing and proves nothing, so
  it can't pass a gate.
- **standard:** builds and proves the core checks, on a branch.
- **full:** every check for the stage, including slow ones (10-minute memory runs, load tests, device timings). Long
  enough to run overnight on a bigger app.

Levels only add: `init_baseline.py <repo> --upgrade --level full` keeps every row and proof and appends what's missing.
Run `plan.py <repo>` first: it shows what each level would take for that repo (checks, what's already proven, what a
person has to sign off) with a time range that learns from your own recorded runs.

Platform guides: Cloudflare Workers, Node servers, Python web, containers, Vercel/Netlify, web front ends, Python
desktop and tray apps, and mobile (Capacitor; tested on one App Store submission).

## Install
```bash
git clone https://github.com/Beehp-studio/bedrock-readiness ~/.claude/skills/bedrock
python -I -B ~/.claude/skills/bedrock/scripts/doctor.py
```
`doctor.py` checks this machine can run proofs safely (Python, git, push blocking, the throwaway copy). Requires
Python 3.10+ and git; the scripts use only the standard library. Run them from anywhere: they take the repo path as
their first argument. Below, `B=~/.claude/skills/bedrock/scripts` and the app is the current folder.

Claude loads the skill when a project crosses a stage, or when you ask "is this ready?", "what's missing before
launch?" or "bedrock".

## Your first proven check, by hand
1. **See the plan and draft the baseline.**
   `python -I -B $B/plan.py .` then `python -I -B $B/init_baseline.py . --level standard`.
   BASELINE.md now lists the checks for your stage, all `open`. `templates/BASELINE.md` shows filled-in rows.
2. **Pick one check and make sure one test guards it.** One check, one test, run on its own: two checks can't share a
   command. Select the test (`python -m unittest tests.test_limits.RateLimit`, `pytest tests/x.py::test_y`,
   `node --test --test-name-pattern=...`), never the whole suite.
3. **Describe the break as a recipe** in `.bedrock/breaks.json`: a change that weakens the protection in the app code
   (never the test).
   ```json
   {"SEC-5": {"file": "app/limits.py", "find": "LIMIT = 3", "replace": "LIMIT = 1000000"}}
   ```
   `find` must appear exactly once in the file. Then `python -I -B $B/make_breaks.py .` writes
   `.bedrock/breaks/SEC-5.patch` and puts your file back exactly as it was.
4. **Fill in the row:**
   ```text
   | SEC-5 | any | pass | test | `python -m unittest tests.test_limits.RateLimit` | .bedrock/breaks/SEC-5.patch | 2026-11-20 | |
   ```
   The columns are ID, part, status, proof type, Evidence (the command in backticks), Break (the patch) and the date
   checked. `references/evidence.md` explains every proof type, including manual and policy rows.
5. **Commit, then prove it:** `python -I -B $B/mutate_check.py . --ids SEC-5 --record`. It must say **proven**. If not,
   it says why (`blind`: the test didn't notice the break; `crashed`: the break crashed the app instead of weakening
   it). Commit `.bedrock/proofs.json`.
6. **Check everything:** `python -I -B $B/lint_baseline.py .` (no errors), then `--gate` once nothing required is open.
7. **See the result:** `python -I -B $B/report.py . --html ../readiness.html` writes one self-contained page: the
   checks drawn as layers, the next steps and the level comparison. Write it outside the repo, or add it to `.gitignore`.

At the light level, rows stay `open`: name the covering test in Evidence (in backticks) with Notes
`covered, not proven`, or write Notes `gap: <what's missing>`.

## Every script
| Script | What it does |
|---|---|
| `plan.py` | The forecast for each level, before any work. `--done <level> --minutes N` records a real run. |
| `detect_stage.py` | Stage, parts and features from the code (advice; confirm it). `local` means a server on 127.0.0.1. |
| `init_baseline.py` | Drafts BASELINE.md (`--level`), or moves it up a level (`--upgrade --level`). |
| `make_breaks.py` | Writes break patches from `.bedrock/breaks.json`, keeping each file's own line endings; `--check` lists out-of-date ones; `--fakes` lists the made-up keys a recipe can plant without writing one out. |
| `mutate_check.py` | Proves each tested check with its break (`--record` saves the proof). |
| `lint_baseline.py` | Anything missing, unproven or out of date? `--gate` also fails on open rows. |
| `run_baseline.py` | Re-runs every proof's test. |
| `report.py` | The readiness page (`--html`) or Markdown (`--md`). |
| `sweep.py` | Every app in `~/.claude/bedrock.local.json`: lint, re-run, re-prove. `--pages DIR` writes each app's page and one page for all apps. |
| `doctor.py` | Checks this machine. |
| `scan_leaks.py` | Looks for live-looking keys in chat exports, agent transcripts and notes. Prints the kind and the file, never the key. A rotated key goes on one list, a known test value on another that needs a reason and a date and stops holding after 180 days. |

- **Sweep config:** `~/.claude/bedrock.local.json` holds
  `{"apps": [{"name": "my-app", "path": "/abs/path", "branch": "main"}], "pages": "/abs/dir"}`.
- **Your own rules** (approvals, where to report, house habits): `~/.claude/bedrock.local.md`. See
  `templates/bedrock.local.example.md`.
- **CI:** `templates/github-workflow.yml`.

## Trust model
A proof is your repo's own code, run as you: the same trust as running its test suite. bedrock is built to stop
accidents and an agent cutting corners, **not a malicious repo**.

Within that:
- proofs run in a throwaway snapshot with no git history or remote, and every git transport switched off;
- dependency folders are copied, not shared;
- there are no secrets in the environment, and the home folder is empty;
- each command has a timeout, and its whole process tree is ended afterwards;
- escapes through WMI or the Task Scheduler are detected and ended;
- the real repo's git hooks, config and refs are fingerprinted, so tampering stops the run, and hooks and config are
  restored.

For code you don't trust, run it in a container or in CI.

## bedrock's own tests
From the clone's folder (`cd ~/.claude/skills/bedrock`):
```bash
python -I -B -m unittest discover -s tests
```
The tools under test print their own lines too; the summary (`Ran N tests ... OK`) is the result.

## Status
v2.11.0, field-tested on four apps (two web apps, a desktop app, and a desktop app with on-device AI models), one of them
taken through a light and then a standard run. Its own tests pass on Linux, macOS and Windows (Python 3.10 and 3.12)
in CI. See `CHANGELOG.md`.

## Contributing and security
`CONTRIBUTING.md` says how to send a change, and how the checklist is kept from getting weaker. `SECURITY.md` says
what to report privately, and where.

## Licence
MIT. See `LICENSE`. The files in `templates/` are meant to be copied into your own app, with or without the notice.

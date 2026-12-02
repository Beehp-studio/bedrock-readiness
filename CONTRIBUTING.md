# Contributing to bedrock

Thanks for helping. Changes arrive by pull request, never straight to `main`.

## Try it first
Install it as a skill (`~/.claude/skills/bedrock`), run `python -I -B scripts/doctor.py`, then run `/bedrock light` on
one of your own apps. README.md has the "first proven check" walkthrough.

## What is most useful to hear
- Where a stranger gets stuck or confused (README, SKILL.md, the readiness report).
- Checks that don't fit your kind of app, are missing, or ask for proof that can't be made.
- A way to get a green row without the protection being there. That is a bug, and the most valuable kind of report.
- Forecasts that were badly off (`plan.py --done <level> --minutes N` records real times).
- Anything that left files, processes or settings behind on your machine.

Open an issue for any of these. For a security problem, see SECURITY.md instead.

## Before a pull request
1. Run bedrock's own tests from the repo's folder. They use only the standard library and build throwaway git repos in
   a temp folder:
   ```bash
   python -I -B -m unittest discover -s tests
   ```
   The browser launch helper's tests need Node 18 or newer and are skipped without it. They start no browser.
2. A change to the engine comes with a test that fails without it.
3. Keep every file's line endings as they are (`.gitattributes` holds them to LF).
4. Keep personal details out: no names, machine paths, app names or keys, also in tests and examples. Your own rules
   go in `~/.claude/bedrock.local.md`, which never ships.
5. Never write out a value shaped like a live key, not even a made-up one. Tests build them from parts
   (`"sk_" + "live_" + ...`); break recipes ask for one by name (`{{bedrock-fake:stripe}}`).

## Changing the checklist
`references/checklist.md` is the source of truth, and bedrock's own tests hold it to a recorded floor
(`tests/fixtures/checklist-floor.json`).
- **A new check** gets a new ID (never a reused one), a line in its topic reference saying what to build, how to
  prove it and a break that turns the proof red, and a plain title in `references/plain.json` if it joins the core.
- **A tighter check** gets a line in the checklist's Revised table, so passes checked against the old wording are
  checked again.
- **A check is never loosened quietly.** Dropping one, raising its stage, narrowing its parts or features, accepting
  softer proof or rewording it without a Revised line fails the tests. To retire a check, list it under Retired with
  the reason and say so in CHANGELOG.md. The floor file is edited by hand, in its own commit, where a reviewer sees it.
- After a checklist change: `python tests/checklist_floor.py --write`, and bump the checklist version (the date, then
  a counter).

## Changing an existing test
Don't weaken, skip or rewrite a test to make a change pass. If a test looks wrong, say why in the pull request and
change it in its own commit.

## Versions
`BEDROCK_VERSION` in `scripts/bedrock_lib.py` and the top entry of CHANGELOG.md move together. The changelog says what
changed for the person using bedrock, in plain words.

## Licence
By contributing you agree that your contribution is released under this repository's licence (see LICENSE).

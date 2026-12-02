# Dev habits (DEV-1, DEV-4, DEV-5, EXIT-7)

How people and agents work on the app. DEV-1 and DEV-5 are proven by `policy`: a written rule in the repo (AGENTS.md,
CLAUDE.md, CONTRIBUTING.md) or a hook that enforces it. Evidence names the file and quotes the rule's heading
("Dev servers"), so lint can tell when the rule is removed. DEV-4 and EXIT-7 are proven by a script or a test.

- **DEV-1 Servers.** Before starting a dev server, check whether one is already running and reuse it. Stop every
  server, watcher, emulator or test browser you start before you finish. Never leave processes running in old
  worktrees. Why: leftover servers and model runtimes can hold many GB and slow everything else on the machine.
- **DEV-4 One way to start a browser.** Every test or automation browser starts through one helper in the project
  (for example `launch()` in the test harness). The helper is the one place that picks the profile, queues runs so only
  one browser session runs at a time, and closes the browser at the end. It starts the browser on a profile that
  doesn't set off the check described next: one profile that is kept and reused, or a temporary one prepared so the
  browser already holds its answer. Never a bare fresh profile per launch. Why: on Windows a
  Chromium browser on a fresh profile asks the system whether the account's password is blank, which counts as a
  failed sign-in; a suite that starts a fresh profile per test can lock the account within minutes. It also keeps
  stray browsers from piling up. Script proof: scan every tracked file (tests, scripts, CI workflows, package scripts)
  for a direct launch (`chromium.launch`, `firefox.launch`, `webkit.launch`, `launchPersistentContext`,
  `puppeteer.launch`, `webdriver.Chrome(`, `playwright test`, a browser executable with `--user-data-dir`) outside the
  helper's own file, and fail on any. A repo with no browser automation passes with nothing to find. A project
  whose test runner starts the browsers itself (Playwright Test) names its one config file as the helper, with a
  fixed profile and one worker, and the scan lets the runner's own command through only with that config. Break: add
  a direct launch to a script outside the tests (the break may not edit a test).
  **The helper is ready to copy:** `templates/browser-launch.mjs` (Node, Playwright). It starts the browser on one
  kept profile outside the repo and never deletes it; a lock shared by every project on the machine lets one
  browser run at a time and clears itself after a crash; a profile in the temp folder, and more than three new
  profiles in ten minutes, are refused; `withBrowser()` closes the browser and frees the lock even when the test
  throws. Before every start it writes the answer to the system's question into the profile (Chromium keeps it in
  the profile's `Local State`, under `password_manager`, and only asks the system when it isn't there or is older
  than the password), so the browser never asks, not even on the first run. And no passkey prompt reaches the
  system: every page gets a software authenticator, and on Windows the system's own passkey window is switched
  off, because a prompt nobody answers fails, and those failures count against the account too. Copy the file to
  the project (for example `tests/helpers/browser-launch.mjs`), set its `APP` name, name that file in the scanner
  as the only one allowed to launch, and start every browser check with it: MEM-6 on a page, WEBMEM-1, WEBMEM-2,
  the Web Vitals half of PERF-1, UX-3, A11Y-9 and A11Y-10. In CI, set `BROWSER_PROFILE_ROOT` to a folder the
  runner keeps between jobs. Python projects: do the same things in one helper of their own
  (`launch_persistent_context` on a kept folder that holds the answer, a lock file, no temp profile, close in
  `finally`).
- **DEV-5 A budget for agents and automation.** Coding agents can spend a month's allowance in an afternoon: helper
  agents that each re-read the whole project, loops that poll, a model far larger than the job needs. The rule file
  says when a helper agent or a long loop may start, which model it uses by default, and that polling and background
  jobs are stopped when the work is done. Anything a schedule or CI starts without a person watching has a cap on
  turns, tokens or minutes in its own config. `policy` for the rule; `script` where there is unattended automation
  (the scan fails on an agent or model call in a workflow or scheduled script with no cap). Break for the script:
  remove the cap from the workflow.
- **EXIT-7 Development leaves nothing behind.** A test that starts a server, a browser or a child process stops it
  in its teardown, also when the test fails or times out, and removes its temp folder. A check after the suite (or a
  test of the harness itself) lists what is still running and fails on anything the run started. Dev scripts follow
  the same rule: Ctrl+C ends every child. Keep the stopping in the app's own start helper or dev script (the function
  that starts the server returns its stop; the script ends its process tree on exit), outside the test folder, so a
  break can reach it. Break: make that stop do nothing, or start the child detached.

## House rules belong in the local overlay
Habits that come from one team's or one machine's history (which tools to use, how to behave while someone is signing
in) go in `~/.claude/bedrock.local.md` as house rules. An example worth copying:
- Never take the user's browser focus while they sign in: passkey prompts are cancelled when their tab loses focus.

A house rule that keeps biting, or that any team could trip over, should become a check with a scanner, as the
browser launch helper did (DEV-4).

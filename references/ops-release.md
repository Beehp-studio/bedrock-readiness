# Operations and releases (REL, DATA, OBS, COST, OPS, SEC-3/4)

## Contents
- Supply chain (stage 1)
- Data (stage 1)
- Tests and CI (stages 1-2)
- Updates (stage 1)
- Watching (stage 2)
- Releases and incidents (stage 3)

## Supply chain (stage 1)
- **SEC-3** Lockfile committed (package-lock, uv.lock, requirements with hashes, Podfile.lock); installs use it
  (`npm ci`, `pip install --require-hashes`). Pin GitHub Actions to a version or commit.
- **SEC-4** Automatic vulnerability alerts and update proposals (Dependabot, Renovate or a scheduled `npm audit` /
  `pip-audit`), reviewed, never auto-merged blind. New dependencies get a look at who publishes them.
- **SEC-1** A secret scanner (Gitleaks or similar) over the whole history once, then on every change.

- **SEC-14, SEC-15, SEC-18, SEC-19** The checked inventory, leaked-means-rotated, vetted dependencies and fix
  deadlines are described in security-abuse.md.

## Data (stage 1)
- **DATA-1** Backups of user data and the app's database, with a restore actually performed into a scratch copy and
  checked. Point-in-time restore for hosted databases where offered; know its window.
- **INP-2** Writes are atomic; migrations are reversible or have a tested rollback.
- **DATA-2** Errors and crashes reach the developer: at least a local log with rotation; remote reporting opt-in for
  installed apps and scrubbed of personal data.

## Tests and CI (stages 1-2)
- **REL-1** Tests run on every change: CI, or a pre-merge script every contributor runs. A `ci` proof shows the suite
  catches a break; it doesn't show the suite runs. With a local hook, say where it's switched on (`core.hooksPath` is
  per clone and isn't committed): a setup script or AGENTS.md line that every contributor follows.
- **Tests that run git, under a hook:** inside a git hook, git sets `GIT_DIR`, `GIT_INDEX_FILE` and others, and they
  override `git -C <other path>`. A test or scanner that runs `git init`, `git config` or `git commit` in a throwaway
  repo then acts on the real repository (one set `core.bare = true` in the real config and broke every worktree).
  Start such commands with every `GIT_*` variable removed from the environment
  (`env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")}`). bedrock does this for its own git calls
  and for every proof it runs, and its tamper check restores `.git/config` if a proof changes it anyway.
- **REL-3** (stage 2) Tests are required to pass before a merge (branch protection or an equivalent rule).
- **REL-12** A self-hosted runner runs whatever a workflow tells it to, as the account it runs under, on a machine
  with the owner's files. So it only ever gets trusted code: a private repo where the owner is the only one who can
  push or open a pull request, "require approval for outside collaborators" on, no `pull_request_target`,
  `workflow_run` or `issue_comment` job on it, a low-privilege service account, one job at a time. A repo that is
  public or has any other contributor stays on hosted runners, and where that makes REL-11's runner part impossible,
  REL-12 wins: record REL-11 with that reason. Script proof: read every workflow; any job that names a self-hosted
  runner may only start from `pull_request`, `push` to the default branch, `workflow_dispatch` or `schedule`; a
  `pull_request` job on it carries a guard that skips forks
  (`if: github.event.pull_request.head.repo.full_name == github.repository`, joined with the other events it runs
  for), so it stays safe on the day the repo is opened up; nothing checks out a pull request's head by hand; and the
  runner's set-up script refuses a repo that is public or shared. Break: add `pull_request_target` to a workflow that
  uses the runner, or remove the fork guard.
- **REL-16** The half a workflow file can't show: who can make the runner run code. Read it from the code host (the
  repo is private, the list of people and apps that can push, "require approval for outside collaborators") and
  record it as a dated `manual` row, signed by whoever read it and how (`gh api` read-only, or the settings pages).
  It expires like any manual check, and is read again whenever someone is given access. No self-hosted runner: n/a.
- **REL-13** A hung job runs until the platform's default limit, six hours on some hosts. Every job sets a timeout
  (30 minutes or less, or the reason beside it), retries are capped, and the monthly minutes budget and its alert are
  written down (COST-1 covers the alert itself). Script proof: every job in every workflow has a timeout no larger
  than the limit. A job that only calls a reusable workflow can't set one: check the workflow it calls instead. Break:
  remove one job's timeout.
- **REL-14** (stage 2) The branch releases are cut from can't be force-pushed or deleted, changes arrive by pull
  request with the required check, and the list of people, tokens and apps that can push or bypass is written down
  and looked at when it changes. `manual`, dated: read the code host's rules and record them (a file kept in the repo
  can't show what the code host does today, so no script proof is accepted).
- **REL-15** (stage 2) A static security scan runs on every change (the code host's scanner, Semgrep, or the
  language's own security lints), and changes to sign-in, payments, permissions, secrets and CI get a second reader:
  another person, or a fresh agent that has only the diff and no chat history. Record who and what in the pull request.
  A scanner's own exit code is a `script` proof (a `ci` proof needs a test assertion to fail); break: add one line the
  scanner must flag.

## Updates (stage 1)
- **REL-2** The app's auto-updates are signed and their size checked; downloads stop past the signed size; an update never
  restarts the app in the middle of the user's work; a failed update leaves the old version working.

## Versions and release notes (stage 2)
- **REL-9** One version line in the repo (for example `version.json` or the package's own field) feeds everything that
  shows a version: the app's About or Settings, the store build, and the desktop executable's version resource. A script
  proof fails when any of them disagree (two version constants in the same code is the common failure).
- Numbers: `0.x` before launch, `1.0` at launch, then a new first number for a change everyone notices, the middle for
  something new, the last for a fix. Stores need a separate, always-increasing build number; show it only to testers.
- Customer notes, one entry per release, newest first: a sentence or two a first-time reader understands, saying what
  changed for the person, not how it was built (no file, test or migration names; never just "bug fixes and
  improvements"). Let the size show by layout: a big release gets a title, a sentence and at most three points;
  something new, one or two sentences; a fix, one line. Put any action the person must take on its own line. The first
  sentence must stand alone: store boxes and update cards cut off after about three lines.
- Technical detail goes in a separate developer log. The deploy copies the latest customer entry to the store's
  "What's new", the in-app update card (once, never for fixes) and the public history page, so they can't drift.

## Watching (stage 2)
- **OBS-1** Errors alert the developer; an uptime check on public endpoints from outside the platform.
- **COST-1** Usage and billing alerts on every metered service, and hard caps where the provider allows.
- **COST-2** The worst bill, written down. One file (for example `docs/COSTS.md`) lists every metered service the
  app uses: requests, database reads and writes, storage, email, texts, model calls, maps, CI minutes. For each: the
  free allowance, the alert, the hard cap or the limit in the app's code that stops spending, and what one day of a
  flood would cost. Script proof: every metered binding or provider the config and code name (a database, a bucket, a
  queue, an email or model provider) has a row. Break: add a new binding to the deploy config. A service with no cap
  and no code limit is the finding: add the limit, or record an accepted risk with the owner's name.
- **OPS-10** Everything exposed is on a list: each public host, route group, API version, preview and staging
  address. Platform defaults that publish a second copy (a `workers.dev` or `pages.dev` address, preview deployments,
  an old API version, a debug route) are switched off or behind sign-in. Script or test proof, from the repo alone: the deploy config has them off, and a test calls the app's own request
  handler with the platform's default host name, and with any retired one, and gets a 404. (Asking the live site is a
  separate read-only look; a break in a throwaway copy can't change it.) Break: switch the default address back on.
- **OPS-11** After anything goes wrong (an outage, a leak, a bill, a lock-out, lost data, a bad release): a short
  review in the repo (`docs/incidents/`) saying what happened, the root cause, the fix, and the test or check that now
  stops that kind of problem. If no existing check would have caught it, it becomes a new one (SKILL.md, "Keep it
  growing"). `manual`: an agent may write the review; the owner reads it.

- **OPS-6** (stage 2) Health and readiness endpoints; graceful shutdown that finishes in-flight work.
- **DATA-4** (stage 2) Backups are monitored: a failed, missing or suspiciously small backup alerts someone.
- **REL-7** (stage 2) CI hardened: least-privilege tokens, third-party actions and images pinned by digest, no secrets
  in builds of pull requests from forks, protected release branches.

## Releases and incidents (stage 3)
- **REL-6** Releases built by CI from a tagged commit with provenance (SLSA level 2 or better: a signed build
  attestation), code-signed where installable, with checksums and an SBOM.
- **OPS-7** Capacity tested to a written target; overload sheds or queues work instead of falling over.
- **REL-4** A release and rollback runbook, rehearsed once: how to ship, how to restore the previous version in minutes
  (web: previous deployment; desktop: previous installer stays downloadable; mobile: phased rollout and a halt).
- **REL-5** A kill switch or feature flag for anything risky (payments, sign-ups, a new sync engine).
- **OPS-1** An incident plan (who decides, first steps, how users are told) and a status page or channel.
- **OPS-2** A breach plan: who must be told and how fast for the markets you serve.
- **OPS-3** Launch alerts: sign-ups, errors and spikes reach the owner in real time.
- **SEC-6** An independent security audit before opening to the public or taking money. **SEC-7** One careful load and
  abuse test against a staging copy, with the owner's OK.


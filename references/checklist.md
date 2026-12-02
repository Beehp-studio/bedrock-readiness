# bedrock checklist

Checklist version: 2026.11.30.1

Core checks: SEC-1, SEC-3, SEC-5, LOC-1, INP-1, MEM-3, EXIT-1, EXIT-5, EXIT-6, DATA-1, REL-1, ABU-1, ABU-3, ABU-11, AUTH-1, AUTH-5, AUTHZ-1, AUTHZ-3, WEB-2, WEB-3, WEB-7, WEB-8, WEB-9, PRIV-2, OBS-1, COST-1, LEGAL-1, MONEY-1, REL-4, SEC-6, OPS-1, WEB-4, WEB-5, WEB-10, AI-1, AI-5, DEV-1, DEV-4, DEV-5, SEC-14, SEC-15, SEC-16, REL-11, REL-12, REL-13, EXIT-7, MEM-6, PERF-3, ABU-14, AUTH-7, AUTHZ-4, WEB-11, PRIV-5, PRIV-6, API-2, COST-2, AI-9, MOB-1, LEGAL-8, REL-16

Slow checks: MEM-2, PERF-2, WEBMEM-1, OPS-7, EXIT-4, MEM-7

Owner checks: LEGAL-1, LEGAL-4, LEGAL-5, LEGAL-7, LEGAL-8, SEC-6, DATA-1, OPS-1, OPS-2, SEC-8

One row per check. A check applies when its Stage is at or below the app's stage and its Parts overlap the app's
parts (`any` always applies). **Proof** lists the kinds of evidence accepted for a pass (see evidence.md):
`test` and `ci` are automatic and need a Break patch; `script` is a runnable checker (also needs a Break);
`manual` is a dated human check that expires; `policy` is a rule or hook that enforces a habit.
**Features** limits a check to apps that have that feature (list them in BASELINE.md `Features:`; `-` means always).
**Core checks** (listed above) are the highest-risk ones, plus every check that came out of a real incident: the `light` and `standard` levels cover only these. Feature-tagged core checks (SSRF for url-fetch, webhooks, AI) count only when the app has that feature.
**Slow checks** take real time to prove (sustained runs, load tests, timings on a modest device): the `full` level adds them.
**Owner checks** (listed above) need the owner's judgement or authority: an agent prepares them and leaves the row open, and lint refuses a manual pass on one that is signed by an agent.
**Since** is the checklist version that added the check, so older baselines get told what's new. A check that was tightened later is in the **Revised** table at the end: a pass checked before that date has to be checked again.
Detail and how-to live in the linked reference; platform specifics in platforms/.

Security levels: stage 2 aims at OWASP ASVS 5.0 Level 1, stage 3 at Level 2. Web checks map to the OWASP Top 10:2025,
APIs to the OWASP API Security Top 10 (2023), phone apps to OWASP MASVS, supply chain and CI to NIST SSDF (SP 800-218)
and SLSA. Accessibility: WCAG 2.2 AA. `standards.md` maps every part of each standard to check IDs and lists what is
left out on purpose, with the date the standards were last read.

## Every stage (including sketches): dev habits (dev-habits.md)

| ID | Stage | Parts | Features | Proof | Since | Check |
|---|---|---|---|---|---|---|
| DEV-1 | 0 | any | - | policy | 2026.11.19 | Reuse a running dev server; stop every server you start before ending the turn; nothing left running in worktrees |

## Stage 1: becoming an app

| ID | Stage | Parts | Features | Proof | Since | Check |
|---|---|---|---|---|---|---|
| SEC-1 | 1 | any | - | script, ci | 2026.11.19 | No secrets in the repo or its history (a secret scanner over all commits) |
| SEC-2 | 1 | any | - | manual | 2026.11.19 | Secrets inventory: what each unlocks, its scope, where it's stored, how to rotate it in minutes |
| SEC-3 | 1 | any | - | script, ci | 2026.11.19 | Dependencies pinned with a committed lockfile; installs use the lockfile |
| SEC-4 | 1 | any | - | ci, script | 2026.11.19 | Known-vulnerable dependencies are flagged automatically, and update proposals arrive on their own (OWASP A03 supply chain) |
| SEC-5 | 1 | any | - | test | 2026.11.19 | Fails closed: an error never grants access, skips a check or leaves data half-written (OWASP A10) |
| LOC-1 | 1 | local | - | test | 2026.11.19 | Local servers listen on loopback only; anything reachable from other devices needs pairing with a growing lock-out |
| LOC-2 | 1 | local | - | manual, script | 2026.11.19 | If exposed beyond the machine, the firewall allows private networks only |
| INP-1 | 1 | any | - | test | 2026.11.19 | Bad input handled: odd or huge names, broken files, full or missing drive, no network: a clear message, no crash |
| INP-2 | 1 | any | - | test | 2026.11.19 | User data is written atomically (temp file, then rename), so a crash never corrupts it |
| MEM-1 | 1 | any | - | manual | 2026.11.19 | Memory budget written for a modest device (8-16 GB, integrated graphics): idle and working, as numbers no looser than the defaults in perf-memory.md (a desktop or local process: 1 GB committed idle, 2 GB working; a page: 150 MB of JS heap; a Worker or serverless function: half the platform's limit) unless the reason is written beside it |
| MEM-2 | 1 | desktop, local, api | - | script, manual | 2026.11.19 | Measured against the budget: commit and working set sampled every 30 s for 10 min idle and 10 min in use; both stay under the budget, and commit is flat after warm-up (the last 5 minutes within 5% or 20 MB of the 5 before) |
| MEM-3 | 1 | any | - | test | 2026.11.19 | No unbounded caches: every cache, map or queue has a size or age limit |
| MEM-4 | 1 | any | - | test | 2026.11.19 | Big files and bodies are streamed, never loaded whole; byte budgets on anything that streams or stores |
| MEM-5 | 1 | desktop, local | - | test, script | 2026.11.19 | Heavy models and runtimes load only when needed and are released; thread pools and arenas capped |
| MEM-6 | 1 | desktop, local, web | - | test, ci | 2026.11.19 | A memory-ceiling regression test in the suite: a named workload (how many items, for how long) must end under a number taken from the MEM-1 budget, and the test fails when it's over |
| EXIT-1 | 1 | desktop, local | - | test, script | 2026.11.19 | Closing ends every process it started; idle helpers and servers stop themselves |
| EXIT-2 | 1 | desktop, local | - | test, manual | 2026.11.19 | Nothing starts at login unless the user turned it on; uninstall removes everything it added |
| EXIT-3 | 1 | desktop, local | - | script, manual | 2026.11.20.1 | No leftovers: when the app moves, is renamed or a part is retired, its own cleanup removes every startup entry, scheduled task, service and handler it registered; nothing at login points into a dev folder or a .venv |
| EXIT-4 | 1 | desktop, local, mobile | - | script, manual | 2026.11.20.5 | Quiet when idle: in the background or tray it averages under 0.5% CPU and no graphics use over 10 min, waking on events or timers of a minute or more, never busy-polling |
| EXIT-5 | 1 | desktop, local | - | test | 2026.11.20.5 | Disk stays bounded: logs, caches, backups, downloads and temp files each have a count or size limit, old ones are removed, and a test proves the limit |
| EXIT-6 | 1 | desktop, local | - | test | 2026.11.20.5 | Crash-safe exit: if the app is killed or crashes, every helper or server it started notices and exits (job object, parent check or pipe), so nothing is left running |
| DATA-1 | 1 | any | - | manual | 2026.11.19 | User data is backed up, and a restore has actually been done |
| OPS-8 | 1 | api, local | - | test | 2026.11.20 | Data survives a restart: nothing users rely on lives only in memory; processes are stateless or persist state durably |
| DATA-2 | 1 | any | - | test, manual | 2026.11.19 | Crashes and errors reach the developer (a local log at least; any remote reporting opt-in) |
| REL-1 | 1 | any | - | ci | 2026.11.19 | Tests run on every change (CI, or a pre-merge script every session runs) |
| REL-11 | 1 | any | - | ci, script | 2026.11.25.1 | Tested once, cheaply: the required check runs on a self-hosted runner (one job at a time, private repos only, browser jobs only through the launch helper) with a hosted fallback; superseded runs cancel; path filters skip docs-only changes; the deploy reuses the pass for the same commit; no scheduled jobs on hosted CI; desktop and phone builds only for releases; deploys batch merged work. Matches the owner's shared CI standard |
| REL-2 | 1 | desktop, mobile | - | test | 2026.11.19 | The app's auto-updates are signed and size-checked, and never restart in the middle of the user's work |
| PLAT-1 | 1 | desktop, local | - | test | 2026.11.19 | Paths work on every supported OS: long paths, spaces, non-ASCII, case differences |
| PLAT-2 | 1 | desktop, web, mobile | - | manual | 2026.11.19 | High-DPI: 125-200% scaling and 4K render sharp, nothing clipped |
| LIC-1 | 1 | any | - | script, manual | 2026.11.19 | Own licence chosen; third-party licences compatible and credited |
| SEC-8 | 1 | any | - | manual | 2026.11.19 | Operator accounts (code host, cloud, registrar, email, stores) use 2FA or passkeys; tokens are least-privilege and expire |
| SEC-9 | 1 | any | - | test, script | 2026.11.19 | Config lives outside code; development, staging and production are separate; production secrets never on a dev machine's disk in plain text |
| SEC-10 | 1 | any | - | script, test | 2026.11.19 | No homemade crypto; random values for tokens and codes come from a cryptographic source |
| NET-1 | 1 | any | - | test | 2026.11.19 | Every outbound call has a timeout, retries with backoff and jitter, and stops after repeated failures |
| DATA-3 | 1 | desktop, local, mobile, api | - | test | 2026.11.19 | Stored data and schemas are versioned with forward migrations; data from older versions still opens |
| TIME-1 | 1 | any | - | test | 2026.11.19 | Times stored in UTC, or deliberately local with the reason written down (a camera's local day); time zones, daylight-saving changes and clock skew tested where dates matter |
| DOC-1 | 1 | any | - | manual | 2026.11.19 | A README says how to run, test and release it; big decisions recorded (short decision notes) |
| PERF-2 | 1 | desktop, local, mobile | - | script, manual | 2026.11.19 | Cold start and main actions timed on a modest device, with a written budget no looser than the defaults in perf-memory.md (usable within 3 s of a cold start on a desktop and 2 s on a phone; every action answers within 100 ms and finishes or shows progress within 1 s) |
| DEV-4 | 1 | any | - | script, ci | 2026.11.30.1 | Test and automation browsers start only through the project's one launch helper, one run at a time: no direct browser launch (Playwright, Puppeteer, Selenium, a browser executable with a fresh profile) anywhere else in the repo, its scripts or its CI |
| DEV-5 | 1 | any | - | policy, script | 2026.11.30.1 | Agents and automation working on the repo have a usage budget: a written rule says when helper agents and long loops may start and on which model, and that polling and background jobs are stopped; anything a schedule or CI starts unattended has a turn, token or time cap |
| SEC-14 | 1 | any | - | script, ci | 2026.11.30.1 | Every secret the code, config or CI reads is in the secrets inventory (SEC-2) with what it unlocks and how to rotate it: a new secret can't ship without its row |
| SEC-15 | 1 | any | - | script, manual | 2026.11.30.1 | Leaked means rotated: no live secret in chat logs, agent transcripts, tickets, screenshots or shared notes that hasn't been rotated (scan_leaks.py over the exports kept on the machine finds none outside the rotated list); a secret that has been anywhere outside its store is rotated the same day, and its fingerprint and the date go on that list |
| SEC-16 | 1 | web, desktop, mobile | - | script, test | 2026.11.30.1 | No secret or billable key reaches the client: nothing in pages, bundles, app packages, source maps or public config; calls that need a key go through the server; a key that has to be public is locked to the app's own origins and a quota, and listed in the inventory |
| SEC-18 | 1 | any | - | script, ci | 2026.11.30.1 | New dependencies are vetted and can't run code on install by default: lifecycle scripts off or on an allow-list, brand-new versions wait a few days before they're taken, a new package's publisher and history are looked at, and the lockfile carries integrity hashes (SSDF PW.4; Top 10 A03) |
| NET-3 | 1 | any | - | script, test | 2026.11.30.1 | Outbound TLS is always verified (ASVS V12): certificate checks are never switched off (verify=False, rejectUnauthorized: false, NODE_TLS_REJECT_UNAUTHORIZED=0, curl -k) in code, scripts, CI or config, and nothing calls plain http except loopback |
| REL-12 | 1 | any | - | script, ci | 2026.11.30.1 | A self-hosted CI runner only ever runs code the owner trusts: no pull_request_target, workflow_run or comment-triggered job on it, a pull-request job on it skips forks (so it stays safe if the repo is ever opened up), a low-privilege service account, one job at a time; a repo that is public or has other contributors stays on hosted runners (REL-16 records who can push) |
| REL-13 | 1 | any | - | script, ci | 2026.11.30.1 | CI can't burn minutes unattended: every job has a timeout (30 minutes or less unless the reason is written), nothing retries itself without a cap, and a monthly minutes budget with an alert is written down |
| REL-16 | 1 | any | - | manual | 2026.11.30.1 | Who can run code on a self-hosted runner is read from the code host and dated: the repo is private, the owner is the only one who can push, and outside collaborators need approval; read again whenever access changes (n/a where there is no self-hosted runner) |
| EXIT-7 | 1 | any | - | test, script | 2026.11.30.1 | Development leaves nothing behind: every server, browser, watcher and child process a test run or dev script starts is stopped when it ends, also when a test fails, and its temp folders are removed; a check after the suite finds none |
| MEM-7 | 1 | desktop, local, mobile | - | test, script | 2026.11.30.1 | Gives memory back and copes on a small machine: within 60 s of finishing a job, commit is back within 15% or 100 MB of idle; before a big job it checks free memory and batches, shrinks or falls back instead of failing or swapping |
| PERF-3 | 1 | any | - | test, ci | 2026.11.30.1 | A speed-budget regression test in the suite: the heaviest request or main action is timed against a written number and the test fails when it's over (defaults: a server answer within 200 ms of its own time, an interactive action within 100 ms, a page's first-load script under 200 KB compressed) |

## Stage 2: others use it

| ID | Stage | Parts | Features | Proof | Since | Check |
|---|---|---|---|---|---|---|
| DIST-1 | 2 | desktop, local | - | test, script, manual | 2026.11.20.1 | Ships as its own app: a named executable with the app's icon, version and publisher (code-signed by stage 3), so Task Manager, Startup apps and the firewall show the app's name, never python, node or a script host |
| ABU-1 | 2 | api | - | test | 2026.11.19 | Every endpoint is limited per address AND per target (account, code, link, email, token) |
| ABU-2 | 2 | api | - | test | 2026.11.19 | Bursts use a fast limiter; daily caps use durable storage |
| ABU-3 | 2 | api | - | test | 2026.11.19 | Every refusal (429) carries Retry-After, and the app's own clients back off |
| ABU-4 | 3 | api | - | test | 2026.11.19 | A block list the owner can edit without a deploy |
| ABU-5 | 3 | web, api | - | test | 2026.11.19 | A human check on sign-up, reset and public forms, verified on the server |
| ABU-6 | 3 | api | - | test | 2026.11.19 | Service-wide caps alert the owner instead of refusing every real user |
| ABU-7 | 2 | api | uploads | test | 2026.11.19 | Byte budgets per account per day on uploads, exports and anything that streams |
| ABU-8 | 2 | api | accounts | test | 2026.11.19 | Codes: wrong tries capped per account, short expiry, growing lock-out |
| ABU-9 | 3 | api | accounts | test | 2026.11.19 | One trial per person, tied to a normalised identity (email normalisation, device or licence) |
| ABU-10 | 2 | web | - | script, manual | 2026.11.19 | Public pages are cached at the edge, so a flood of page loads costs nothing |
| ABU-11 | 2 | api | - | test | 2026.11.19 | Request bodies are size-capped before they're read |
| ABU-12 | 3 | api | - | manual | 2026.11.19 | An "under attack" runbook: how to block, raise limits and rotate secrets in minutes |
| ABU-13 | 2 | any | - | test | 2026.11.19 | No client-side limit is counted as protection; the server enforces each one |
| AUTH-1 | 2 | api | accounts | test | 2026.11.19 | Passwords hashed with a slow KDF; passkeys offered |
| AUTH-2 | 2 | api | accounts | test | 2026.11.19 | A recent re-check before sensitive actions; sessions revocable; sign out everywhere |
| AUTH-3 | 2 | any | accounts | test | 2026.11.19 | Account deletion inside the app removes all personal data |
| AUTHZ-1 | 2 | api | accounts | test | 2026.11.19 | Every route tested: user A can't read or change user B's data (OWASP A01) |
| WEB-1 | 2 | web, api | - | test, script | 2026.11.19 | Security headers and a Content Security Policy, tested |
| WEB-2 | 2 | api | - | test | 2026.11.19 | SQL and NoSQL injection: every query parameterised; no string-built queries |
| PRIV-1 | 2 | any | - | script, test | 2026.11.19 | No third-party trackers or pixels; any analytics opt-in, numbers only, and disclosed |
| PRIV-2 | 2 | any | - | test | 2026.11.19 | Logs carry no personal data or secrets |
| PRIV-3 | 2 | any | - | test, manual | 2026.11.19 | A data retention schedule, and a user can export their data |
| PRIV-4 | 2 | any | - | manual, test | 2026.11.19 | Sensitive personal data encrypted at rest |
| OBS-1 | 2 | api, web | - | manual, script | 2026.11.19 | Errors alert the developer; an uptime check on public endpoints |
| COST-1 | 2 | any | - | manual | 2026.11.19 | Usage and billing alerts, and hard caps where the provider allows: cloud, AI APIs, email, and CI minutes (macOS runners cost several times more) |
| REL-3 | 2 | any | - | ci, manual | 2026.11.19 | Tests must pass before a merge |
| UX-1 | 3 | web, desktop, mobile | - | manual | 2026.11.19 | A written design system (colour, type, spacing, components, states) that new UI is checked against |
| UX-2 | 2 | web, desktop, mobile | - | test, script | 2026.11.19 | Contrast 4.5:1 body, 3:1 large text and control edges |
| UX-3 | 2 | web, desktop, mobile | - | manual, test | 2026.11.19 | Slow actions answer at once (within 100 ms), show the wait (anything over 400 ms shows progress or a skeleton the shape of the content) and confirm in place; a failed request says what happened and offers a retry, never an endless spinner; empty, error and offline states written |
| A11Y-1 | 2 | web, desktop, mobile | - | manual, test | 2026.11.19 | WCAG 2.2 AA keyboard: everything works by keyboard, focus is visible and never hidden behind sticky bars |
| A11Y-2 | 2 | web, desktop, mobile | - | test | 2026.11.19 | Reduced motion respected; nothing flashes more than three times a second |
| RANGE-1 | 2 | web, mobile | - | test, manual | 2026.11.19 | Phones 360-430 px, tablets and desktop: no sideways scroll, inputs don't zoom, 44 px tap targets |
| RANGE-2 | 3 | web, mobile | - | manual | 2026.11.19 | Tried on a mid-range Android and an older iPhone (or throttled to match) |
| RANGE-3 | 2 | web, desktop, mobile | - | manual, test | 2026.11.19 | Light and dark, slow network and offline all work |
| RANGE-4 | 2 | web, desktop | - | script, manual | 2026.11.23.1 | Every screen size, laptop to 4K: at 1280, 1920, 2560 and 3840 px wide (100-200% scaling) the layout uses the width (wider or more columns, never a thin strip in an empty page), nothing sticky or fixed is taller than the window, body text 16 px or more and nothing under 12 px, lines 45-90 characters, sizes from the one type scale in DESIGN.md |
| WEBMEM-1 | 3 | web | - | test, script | 2026.11.19 | Page memory budget (150 MB of JS heap after 10 min of real use, and no steady climb: a second snapshot 5 min later within 10% or 10 MB); listeners, timers and observers cleaned up when a view closes; quiet when hidden (no polling, no animation, no timer under a minute) |
| API-1 | 2 | api | - | test, script | 2026.11.19 | Hot queries indexed (no full scan of a table that grows), no N+1 loops (a fixed number of queries per request, 10 or fewer unless the reason is written), every list paginated with a maximum page size, and CPU per request measured on the heaviest routes and kept under half the platform's limit (on Workers: half the plan's CPU limit, and p99 under 50 ms on a paid plan unless the reason is written) |
| I18N-1 | 3 | web, desktop, mobile | - | manual, test | 2026.11.19 | Dates, numbers and plurals locale-aware; no text baked into images; long and right-to-left text don't break layout |
| WEB-3 | 2 | web, api | - | test | 2026.11.19 | Session cookies HttpOnly, Secure and SameSite; CSRF protection on state changes; CORS is an allow-list |
| WEB-4 | 2 | api, desktop, local | url-fetch | test | 2026.11.19 | Any feature that fetches a user-supplied URL blocks private and internal addresses (SSRF) and caps size and time |
| WEB-5 | 2 | api, desktop, local | - | test | 2026.11.19 | Uploads and imports resist bombs and traversal: decompression and pixel limits, no paths escaping their folder |
| WEB-6 | 2 | web, api | - | test | 2026.11.19 | No open redirects: return URLs are checked against an allow-list |
| WEB-10 | 2 | api | webhooks | test | 2026.11.20 | Incoming webhooks are verified by signature with a short replay window, and processed once (dedupe by event ID) |
| SEC-13 | 1 | desktop, local, mobile | - | test, manual | 2026.11.20 | Secrets the app keeps on the user's device live in the OS keychain or a file only the user can read; never in logs or plain config |
| JOB-1 | 3 | api | - | test | 2026.11.19 | Webhooks and background jobs are idempotent and safe to retry; counters, balances and quotas are race-safe |
| MAIL-1 | 3 | api | email | script, manual | 2026.11.19 | Sending domains have SPF, DKIM and DMARC; bounces and complaints stop further mail to that address |
| PERF-1 | 3 | web | - | test, script | 2026.11.19 | Core Web Vitals on a throttled mid-range phone (LCP under 2.5 s, INP under 200 ms, CLS under 0.1) and a bundle-size budget (script on the first load under 200 KB compressed and the whole first view under 1 MB, unless another number and its reason are written) |
| AI-1 | 2 | any | ai | test | 2026.11.19 | Prompt injection: instructions hidden in user content, files or web pages can't change what the AI does (OWASP LLM01) |
| SYNC-1 | 3 | web, desktop, mobile | sync | test | 2026.11.19 | Offline edits and sync conflicts are handled: no silent overwrite, last-writer rules stated, conflicts shown |
| AUTH-4 | 3 | api | accounts | test | 2026.11.19 | Users can turn on a second factor (passkey or authenticator app); admins must |
| AUTH-5 | 2 | api | accounts | test | 2026.11.19 | Sign-up, sign-in and reset don't reveal which emails exist; reset links are single-use and expire; known-breached passwords are refused |
| AUTH-6 | 2 | api | accounts | test | 2026.11.19 | Sessions have an idle timeout and an absolute lifetime; a password change ends other sessions |
| AUTHZ-2 | 2 | api | accounts | test | 2026.11.19 | Roles and tenants enforced on the server for every action: a member can't do an admin's action, one team can't reach another's data |
| WEB-7 | 2 | web | - | test | 2026.11.19 | Cross-site scripting: user content is encoded for where it's shown; no raw HTML from users; rich text sanitised |
| LOG-1 | 2 | api | - | test | 2026.11.19 | Security events are logged and kept (sign-ins, failures, permission and admin changes, exports) without secrets (OWASP A09) |
| A11Y-3 | 2 | web, desktop, mobile | - | test, script | 2026.11.19 | Every control has a name and label; meaningful images have alt text; status messages are announced |
| A11Y-4 | 2 | web, desktop, mobile | - | manual | 2026.11.19 | A screen-reader pass on the main flows (NVDA, VoiceOver or TalkBack) |
| A11Y-5 | 2 | web, mobile | - | test, script | 2026.11.19 | Targets at least 24 by 24 px (44 for primary touch); dragging has a non-drag alternative; sign-in allows paste and passkeys |
| AI-2 | 2 | any | ai | test | 2026.11.19 | Model output is treated as untrusted: escaped before display, validated before it's used in code, queries or commands (LLM05) |
| AI-3 | 2 | any | ai | test | 2026.11.19 | The model can't leak secrets, other users' data or its system prompt (LLM02, LLM07) |
| AI-4 | 2 | any | ai | test | 2026.11.19 | Tools the model can call are least-privilege; risky actions need the user's confirmation (LLM06) |
| AI-5 | 2 | any | ai | test | 2026.11.19 | Tokens, requests and cost are capped per user and per day (LLM10) |
| OPS-6 | 2 | api | - | test | 2026.11.19 | Health and readiness endpoints; graceful shutdown finishes or hands back in-flight work |
| DATA-4 | 2 | any | - | script, manual | 2026.11.19 | Backups are monitored: a failed or missing backup alerts someone |
| REL-10 | 2 | any | - | ci | 2026.11.20.4 | Tested on every platform it ships to, on every change: each operating system a desktop app is sold for, each browser engine (Chromium, WebKit, Firefox) for a web app, an iOS and Android build for a phone app |
| STORE-2 | 2 | mobile | - | ci, manual | 2026.11.20.4 | The store pipeline works before the first submission: a hosted build started by hand, signing through the store's API key kept in the build service (never in the repo), build numbers from the build service, and a test build installed on a real phone |
| STORE-3 | 2 | mobile | - | test, manual | 2026.11.20.4 | More than a website: at least one thing only the app does (share sheet, widget, notifications, offline), and the store-only differences (no outside payment or donation links) switched by one tested flag |
| REL-9 | 2 | any | - | script, ci | 2026.11.20.3 | One version and one customer notes file: the version shown in the app, the store and the executable all come from one place, and each release has a plain-language entry (see ops-release.md) |
| REL-7 | 2 | any | - | script, ci | 2026.11.19 | CI is hardened: least-privilege tokens, actions and images pinned by digest, no secrets in pull-request builds from forks |
| AUTHZ-3 | 2 | api | accounts | test | 2026.11.20 | Deny by default: every route requires sign-in unless it's on an explicit public list, tested by walking all routes |
| WEB-8 | 2 | api, local, desktop | - | test | 2026.11.20 | OS command, template, path and deserialisation injection: no shell strings from input, no unsafe loaders (pickle, yaml.load, eval) |
| WEB-9 | 2 | web, api | - | test, script | 2026.11.20 | TLS everywhere with HSTS; no plain-HTTP endpoints or mixed content; certificates valid |
| A11Y-6 | 2 | web, desktop, mobile | - | test, manual | 2026.11.20 | Forms: labels and instructions, errors identified in text next to the field, and how to fix them (WCAG 3.3.1-3.3.3) |
| A11Y-7 | 2 | web, mobile | - | test, manual | 2026.11.20 | Reflows at 320 px and 200% text without loss; page language set, and the language of any passage in another one; captions for audio and video, a text alternative for audio-only or video-only clips, and audio description where the pictures carry meaning (WCAG 1.2.1-1.2.5, 1.4.4, 1.4.10, 3.1.1, 3.1.2) |
| OPS-9 | 2 | any | - | manual | 2026.11.20 | Someone owns it: who gets alerts and answers them, and an inventory of the services and dependencies it relies on |
| AI-6 | 2 | any | ai | script, manual | 2026.11.20 | Models, prompts and datasets come from pinned, trusted sources; fine-tuning and retrieval data can't be poisoned by users (LLM03, LLM04) |
| AI-7 | 2 | any | ai | test | 2026.11.20 | Retrieval and vector stores enforce the same access rules as the source data; one user's documents never reach another (LLM08) |
| AI-8 | 2 | any | ai | manual, test | 2026.11.20 | Answers that matter cite sources or are marked as AI; high-stakes outputs get a human check (LLM09) |
| SEC-11 | 3 | any | - | manual | 2026.11.19 | A short threat model: what's valuable, who'd attack it, the top risks and which checks cover them |
| ABU-14 | 2 | api | email, sms | test | 2026.11.30.1 | Everything the app sends to people (email, SMS, and push where it has it) is capped per recipient, per sending account, per address or network, and service-wide per day with an alert; SMS also per country, with premium and unexpected destinations blocked; one recipient can't be messaged in a loop |
| AUTH-7 | 2 | api | accounts | test | 2026.11.30.1 | Signed tokens and outside sign-in are checked in full (ASVS V9, V10): the algorithm is fixed on the server (never read from the token, never "none"), and signature, issuer, audience and expiry are verified; OAuth and OpenID sign-in use state, PKCE, exact redirect addresses and a nonce |
| AUTH-8 | 2 | api | accounts | test | 2026.11.30.1 | Account changes are confirmed and announced (ASVS V6, V7): a new email is proven before it replaces the old one, and the old one is told; a new password, passkey, second factor or device sends a notice; the session token is replaced at sign-in |
| AUTH-9 | 2 | api | accounts | test | 2026.11.30.1 | Password rules follow the standard (ASVS V6): at least 8 characters, 64 or more allowed, any characters and no forced mix, never cut short or changed before hashing, and a change needs the current password |
| AUTHZ-4 | 2 | api | accounts | test | 2026.11.30.1 | Field by field (API Top 10 API3): answers carry only the fields the caller may see, and writes accept only an allow-list of fields, so nobody can set their own role, owner, plan, price or verified flag by adding one (mass assignment) |
| WEB-11 | 2 | web, api | - | test | 2026.11.30.1 | Nothing is given away by default (Top 10 A02; API Top 10 API8): no debug mode, stack traces, version banners, directory listings, source maps, dot-files (.git, .env), config or backup files served; errors answer with a plain message; unused methods and leftover routes are refused |
| PRIV-5 | 2 | web, desktop, mobile | - | script, test | 2026.11.30.1 | Pages load nothing from other companies' servers by default: fonts, scripts, styles and interface images are self-hosted; any outside host is on a short written allow-list that the Content Security Policy enforces and the privacy policy names (a web font fetched from its vendor hands every visitor's address to that vendor) |
| PRIV-6 | 2 | web, api | - | test | 2026.11.30.1 | Private answers are never cached or leaked: anything personal or signed-in is sent no-store (or private) and can't be kept by the edge, a CDN or a service worker for the next person; tokens and personal data never travel in addresses; the referrer policy keeps them from other sites; no session token sits in storage the page's scripts can read, and sign-out clears what the browser kept |
| API-2 | 2 | api | - | test | 2026.11.30.1 | No request state at module scope: one request's user, token or data can never reach the next (isolates and processes are reused); background work is awaited or handed to the platform (waitUntil), never left floating |
| NET-2 | 2 | any | - | test | 2026.11.30.1 | Answers from other services are untrusted input (API Top 10 API10): checked against the shape expected, size- and time-capped, escaped before display, redirects not followed to other hosts; an outside service that is down or wrong breaks one feature, not the app |
| SEC-17 | 2 | any | - | test, script | 2026.11.30.1 | Secrets are compared in constant time and stored hashed where they only need checking (reset and invite tokens, API keys, codes): nothing compares a secret with == or keeps a usable copy in the database (ASVS V11) |
| SEC-19 | 2 | any | - | ci, script, manual | 2026.11.30.1 | Known vulnerabilities are fixed on a clock (SSDF RV.2; ASVS V15): critical within 7 days, high within 30, the rest by the next release, written down; nothing sits past its date without an accepted risk |
| COST-2 | 2 | any | - | script, manual | 2026.11.30.1 | The worst bill is known and capped: every metered service the app uses is listed with its free allowance, its alert, its hard cap or the code limit that stops spending, and what a flood would cost in a day; nothing metered is unlisted |
| OPS-10 | 2 | web, api | - | script, test, manual | 2026.11.30.1 | Everything exposed is on a list (API Top 10 API9): every public host, route group, API version, preview and staging address; default platform addresses, old versions and debug endpoints are off or behind sign-in |
| OPS-11 | 2 | any | - | manual | 2026.11.30.1 | Every incident ends in a written review and a standing check (SSDF RV.3): what happened, the root cause, the fix, and the test or check added so that kind of problem can't return; the reviews are kept in the repo |
| REL-14 | 2 | any | - | manual | 2026.11.30.1 | The release branch is protected (SSDF PS.1; SLSA source track): no force-push or deletion, changes arrive by pull request with the required check, and who can push or bypass (people, tokens, apps) is written down and reviewed |
| REL-15 | 2 | any | - | ci, script, manual | 2026.11.30.1 | Changes get a second look before a merge (SSDF PW.7): a static security scan on every change, and for sign-in, payments, permissions, secrets and CI a review by a second person or a fresh agent with no context |
| AI-9 | 2 | any | ai | test | 2026.11.30.1 | Model use can't run away: every call sets a maximum output, every agent or tool loop has a step limit and a time limit, retries are capped, the model is pinned by name, and a service-wide daily spending ceiling stops calls and alerts the owner |
| WEBMEM-2 | 2 | web, mobile | - | test, script | 2026.11.30.1 | Lists and pictures stay cheap on a phone: a list over 200 rows is virtualised or paged, images are lazy-loaded with set dimensions and never served at more than twice their shown size, object URLs are released, and the page isn't reloaded by memory pressure on a mid-range phone |
| A11Y-8 | 2 | web, desktop, mobile | - | test, script | 2026.11.30.1 | Real structure (WCAG 1.3.1, 1.3.2, 1.3.5, 1.4.5, 2.4.1, 2.4.2, 2.4.4, 2.4.5, 2.4.6): one main heading and headings in order, landmarks, a way to skip repeated blocks, a title that names the page, more than one way to reach a page, lists and tables marked up as such, text that is real text and not a picture of it, link and button text that says what it does, and autocomplete purpose on personal fields |
| A11Y-9 | 2 | web, desktop, mobile | - | test, manual | 2026.11.30.1 | Not by colour, hover, motion or the clock alone (WCAG 1.3.3, 1.3.4, 1.4.1, 1.4.2, 1.4.12, 1.4.13, 2.2.1, 2.2.2, 2.5.4): colour, shape or position is never the only signal; content shown on hover or focus can be dismissed, hovered and stays; anything that moves or updates by itself for more than 5 s, or plays sound for more than 3 s, can be paused or stopped; time limits warn and can be extended; text spacing can be raised without loss; both orientations work; nothing needs shaking or tilting |
| A11Y-10 | 2 | web, desktop, mobile | - | test, manual | 2026.11.30.1 | Predictable and forgiving (WCAG 2.1.4, 2.5.1, 2.5.2, 2.5.3, 3.2.1-3.2.4, 3.2.6, 3.3.4, 3.3.7): actions fire on release and can be cancelled, gestures have a one-finger alternative, the visible label is in the accessible name, single-key shortcuts can be turned off, focus or typing never changes the page by surprise, navigation and help stay in the same place, known data isn't asked for twice, and legal, money or delete actions can be reviewed, confirmed or undone |
| MOB-1 | 2 | mobile | - | script, test | 2026.11.30.1 | The phone app talks only to its own hosts over TLS (MASVS-NETWORK, MASVS-PLATFORM-2): cleartext traffic is off, the web view may navigate only to an allow-list of the app's hosts, outside links open in the system browser, and the JavaScript bridge is reachable only from the app's own pages |
| MOB-2 | 2 | mobile | - | test, manual | 2026.11.30.1 | Whatever arrives from outside the app is untrusted (MASVS-PLATFORM-1, MASVS-CODE-4): deep links, universal links, custom URL schemes, share-sheet items, push payloads and pasted content are validated like web input, and a link alone can't sign in, pay, delete or open an outside page inside the app |
| MOB-3 | 2 | mobile | - | script, manual | 2026.11.30.1 | Nothing sensitive leaks from the phone (MASVS-STORAGE, MASVS-PLATFORM-3, MASVS-PRIVACY, MASVS-AUTH-2): no secrets or personal data in the app package, device backups, logs, the app-switcher snapshot or the keyboard cache; release builds have debugging and web-view inspection off; only the permissions it uses, asked for at the moment of use; a face or fingerprint unlock is tied to a key in the device's keystore, not to a flag the app keeps |

## Stage 3: public or paid

| ID | Stage | Parts | Features | Proof | Since | Check |
|---|---|---|---|---|---|---|
| LEGAL-1 | 3 | any | - | manual | 2026.11.19 | Terms and privacy policy published, and they match what the app actually does |
| LEGAL-2 | 3 | any | accounts | test | 2026.11.19 | An age gate suited to the audience |
| LEGAL-3 | 3 | api | email | test | 2026.11.19 | One-click unsubscribe on every non-account email; no marketing texts without opt-in |
| LEGAL-4 | 3 | any | - | manual | 2026.11.19 | Every marketing claim has proof on file |
| LEGAL-5 | 3 | any | user-content | manual | 2026.11.19 | A registered copyright (DMCA) agent if it hosts other people's content |
| MONEY-1 | 3 | api | payments | test | 2026.11.19 | Double-buy guard, refunds and paid access ending correctly, all tested |
| MONEY-2 | 3 | any | payments | manual | 2026.11.19 | Receipts and sales tax handled by the payment provider |
| SEC-6 | 3 | any | payments, sensitive-data | manual | 2026.11.19 | An independent security audit run, and its fixes merged (when it takes money or holds sensitive data) |
| SEC-7 | 3 | api | - | manual | 2026.11.19 | One careful load and abuse test against a staging copy, with the owner's OK |
| REL-4 | 3 | any | - | manual | 2026.11.19 | Release and rollback runbook rehearsed; the previous version can be restored in minutes |
| REL-5 | 3 | any | - | test | 2026.11.19 | A kill switch or feature flag for risky features |
| OPS-1 | 3 | any | - | manual | 2026.11.19 | An incident plan, and a status page or channel users can see |
| OPS-2 | 3 | any | - | manual | 2026.11.19 | A breach notification plan: who is told, how fast |
| OPS-3 | 3 | any | - | manual | 2026.11.19 | Launch alerts (sign-ups, errors, spikes) reach the owner |
| STORE-1 | 3 | mobile | - | manual | 2026.11.19 | Store review list passed (stores.md): no placeholders, demo login, in-app purchase for digital goods, permission reasons, account deletion |
| REL-6 | 3 | any | - | script, ci | 2026.11.19 | Releases are built by CI from a tagged commit with provenance (SLSA level 2 or better), code-signed where installable, with checksums and an SBOM |
| DNS-1 | 3 | web, api | - | manual, script | 2026.11.19 | Domains: registrar lock, auto-renew, 2FA, DNSSEC, CAA records, and certificate-expiry monitoring |
| SLO-1 | 3 | api, web | - | manual | 2026.11.19 | An availability and latency target written down, with what happens when it's missed |
| OPS-4 | 3 | any | - | manual | 2026.11.19 | An exit plan: the whole system's data can be exported, and backups live outside the main provider |
| SEC-12 | 3 | web, api | - | script, manual | 2026.11.19 | A security.txt and a vulnerability disclosure policy saying how to report and what happens next |
| OPS-7 | 3 | api | - | test, manual | 2026.11.19 | Capacity: load tested to a written target, with load shedding or queueing instead of falling over |
| LEGAL-7 | 3 | any | - | manual | 2026.11.19 | EU and UK users: a lawful basis and consent for non-essential cookies and tracking, processing agreements with processors, data requests answered within the deadline |
| REL-8 | 3 | api, web, mobile | - | manual, ci | 2026.11.20 | Progressive rollout: changes reach a small share of users first, with automatic or one-step halt |
| SEO-1 | 3 | web | - | script, manual | 2026.11.19 | Public pages have titles, descriptions, a sitemap and share images; private pages are no-index; nothing private is crawlable |
| OPS-5 | 3 | any | - | manual | 2026.11.19 | Someone else could run it from the runbook: deploy, restore, rotate secrets, answer an incident |
| LEGAL-8 | 3 | any | - | script, manual | 2026.11.30.1 | Who it's for is written and true: the terms say the minimum age (not for under-13s, unless the children's-privacy steps are done), sign-up asks where there are accounts, nothing is knowingly kept from a child, and no face templates, fingerprints or other biometric identifiers are stored without explicit consent |
| MOB-4 | 3 | mobile | - | test, manual | 2026.11.30.1 | Old versions can be retired (MASVS-CODE-1, MASVS-CODE-2): the oldest supported OS still gets security updates, and the server can require a minimum app version (a must-update screen), so a broken or unsafe build can be switched off |

## Adding, tightening or retiring a check
Add a row with the next free ID in its group, the new checklist version in Since, and bump `Checklist version:`.
Write the reason in CHANGELOG.md. Retire a check by moving its row to the Retired table below (lint then flags it
as unknown in baselines, so apps drop it). Never reuse an ID.

Tighten a check by rewording its row, adding a line to the Revised table with the new version, and bumping the version:
lint then asks for every pass checked before that date to be checked again. Never loosen one. bedrock's own tests
compare this file with a recorded floor (`tests/fixtures/checklist-floor.json`) and fail when an ID disappears without
being retired, a stage rises, a part or feature is dropped, manual or policy joins the accepted proof, a check leaves
the core or the owner's list, or a row's wording changes with no line in the Revised table (a reviewer then reads that
the new wording asks for more). After adding checks, run `python tests/checklist_floor.py --write`; it refuses while
anything is weaker. A new check that maps to a standard also gets its line in `standards.md`.

## Revised

| Revised in | ID | What got stricter |
|---|---|---|
| 2026.11.30.1 | MEM-1 | the budget is numbers, no looser than the defaults |
| 2026.11.30.1 | MEM-2 | sampling every 30 s, and what "flat" means in numbers |
| 2026.11.30.1 | MEM-6 | the ceiling is a number from the budget, for a named workload |
| 2026.11.30.1 | PERF-1 | the bundle budget has numbers |
| 2026.11.30.1 | PERF-2 | start-up and action times have default numbers |
| 2026.11.30.1 | WEBMEM-1 | "no steady climb" and "quiet when hidden" have numbers |
| 2026.11.30.1 | API-1 | queries per request, page sizes and CPU have numbers |
| 2026.11.30.1 | UX-3 | 100 ms to answer, progress after 400 ms, a retry on failure |
| 2026.11.30.1 | A11Y-7 | text alternatives, audio description and the language of parts are named |

## Retired

| ID | Retired in | Why |
|---|---|---|
| DEV-2 | 2026.11.19 | a single machine's incident (fresh browser profiles locking Windows sign-in); kept as an example for local overlays |
| DEV-3 | 2026.11.19 | a personal workflow rule (browser focus during sign-in); kept as an example for local overlays |
| LEGAL-6 | 2026.11.19 | alt text is WCAG Level A, moved to A11Y-3 at stage 2 |

DEV-2's subject came back in 2026.11.30.1 as DEV-4, worded for any repo: one launch helper for every test browser,
checked by a scanner. DEV-2 itself stays retired.



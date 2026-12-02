# Stages, parts and tie-breakers

## Contents
- The four stages
- Parts
- Tie-breakers
- Overrides, demotion and "later"

## The four stages

| Stage | It's here when | It is NOT here just because |
|---|---|---|
| 0 Sketch | mocks, prototypes, one-off scripts, experiments; nobody relies on it | it has an index.html or a package.json |
| 1 Becoming an app | it has its own folder or repo and any of: runs a server, tray icon, background process, installer, or a Worker; or the owner uses it day to day | it's in git |
| 2 Others use it | anyone besides the owner touches it: testers, accounts, sign-ups, shared links, public URLs other people use | it's deployed somewhere only the owner visits (behind Access or a secret URL) |
| 3 Public or paid | open sign-ups for anyone, taking money, an app-store listing, a marketing push, or public terms and privacy pages | it mentions pricing in a doc |

`scripts/detect_stage.py <repo>` proposes a stage and parts from tracked files and says why. It's advice: read its
reasons, then decide. It ignores tests, scripts, docs, mocks and prototypes folders, because they mention things the
app itself doesn't do.

## Parts

An app is the sum of its parts, and checks are scoped to parts:

| Part | Means |
|---|---|
| web | pages people load in a browser |
| api | a server or Worker other code calls |
| desktop | an installed app with a window |
| mobile | an iOS or Android app |
| local | a process on the user's machine: tray icon, local server, helper |
| any | the check applies whatever the parts |

A desktop app with a website and a cloud API (for example) lists `Parts: desktop, local, web, api`.
BASELINE.md rows carry a Part, so one check can pass for the web part and still be open for the desktop part (list
the ID twice, once per part, if they differ).

## Features

Some checks only matter when the app has the feature. List them in BASELINE.md as `Features:`. detect_stage.py
suggests them; the owner confirms. `sensitive-data` (health, finance, children's data, precise location, government
IDs) can't be detected; declare it.

| Feature | Turns on, for example |
|---|---|
| accounts | sign-in, password reset, sessions, MFA, authorisation, account deletion, age gate |
| payments | double-charge guard, refunds, receipts and tax, independent audit |
| email | unsubscribe, SPF/DKIM/DMARC, per-recipient caps |
| sms | per-recipient, per-country and daily caps on texts; no premium destinations |
| uploads | byte budgets, upload bombs, type checks |
| ai | prompt injection, untrusted output, data leaks, tool limits, cost caps |
| url-fetch | SSRF protection |
| sync | offline edits and conflicts |
| user-content | a copyright (DMCA) agent and takedown flow |
| webhooks | signature checks, replay windows, processing each event once |
| sensitive-data | independent audit, stricter encryption and retention |

## Tie-breakers
- **Stage = the highest stage of any part.** A paid desktop app with a sketchy helper script is stage 3; the helper's
  checks follow its part.
- Public URL used only by the owner, behind an access gate: stage 1.
- A shared link that anyone with the URL can open: stage 2, even with no accounts.
- Free, open sign-ups: stage 3 (it's public), even without payments.
- In doubt between two stages, pick the higher and say why at the gate; the owner can answer "still stage N".

## Overrides, demotion and "later"
- `Stage override: <stage> because <reason>` in BASELINE.md quiets the linter's "looks like a higher stage" warning.
- An app can go down a stage (shut sign-ups, pulled from a store): lower `Stage:`, keep the rows; checks above the new
  stage stop being required but stay recorded.
- If the owner answers **later** or **still a sketch** at a gate, BASELINE.md is still written with that answer and a
  `Next ask after:` date (default 30 days). Nobody asks again before that date unless the detected stage rises further.

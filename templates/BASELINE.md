# Baseline: <app name>

App: <app name>
Stage: <0 | 1 | 2 | 3>
Parts: <web, api, desktop, mobile, local>
Features: <accounts, payments, email, sms, uploads, ai, url-fetch, sync, user-content, webhooks, sensitive-data, or none>
Checklist version: <from references/checklist.md>
Gate answer: <build | later | sketch>
Gate asked: <YYYY-MM-DD>
Next ask after: <YYYY-MM-DD, only when the answer was later or sketch>
Manual expiry days: 180
Stage override:

Commit, then: `python -I -B <skill-dir>/scripts/mutate_check.py . --record` (proves each tested pass), `lint_baseline.py .`, `run_baseline.py .`

| ID | Part | Status | Proof | Evidence | Break | Checked | Notes |
|---|---|---|---|---|---|---|---|
| DEV-1 | any | pass | policy | AGENTS.md "Dev servers" rule | | YYYY-MM-DD | |
| DEV-4 | any | pass | script | `node tests/browser-launch-check.mjs` | .bedrock/breaks/DEV-4.patch | YYYY-MM-DD | |
| SEC-1 | any | pass | ci | `gitleaks detect --no-banner` | .bedrock/breaks/SEC-1.patch | YYYY-MM-DD | |
| MEM-3 | local | pass | test | `python -m pytest tests/test_caches.py` | .bedrock/breaks/MEM-3.patch | YYYY-MM-DD | |
| DATA-1 | any | pass | manual | restore drill into a scratch copy by <who>, notes in docs/restore.md | | YYYY-MM-DD | |
| PRIV-4 | any | n/a | | | | | stores no sensitive personal data |
| SEC-6 | any | accepted-risk | | | | | accepted by <who> until YYYY-MM-DD: audit booked for launch |

Status: pass (with proof), open, regressed, stale, n/a (with a reason), accepted-risk (who, and until when).
Proof: test, ci, script (each needs the command in backticks and a Break patch), manual (who, how, date; the owner's
checks are signed by the owner), policy (the rule file, with the rule's heading in "double quotes").

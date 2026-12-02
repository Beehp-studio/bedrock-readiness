# Baseline: frozen

App: frozen
Stage: 0
Parts: api
Features: none
Checklist version: 2026.11.20
Level: full
Gate answer: build
Gate asked: 2026-11-20
Next ask after:
Manual expiry days: 180
Stage override:

| ID | Part | Status | Proof | Evidence | Break | Checked | Notes |
|---|---|---|---|---|---|---|---|
| DEV-1 | any | pass | policy | AGENTS.md "Dev servers" rule | | 2026-11-20 | |
| SEC-5 | any | pass | test | `python -m unittest tests.test_limit` | .bedrock/breaks/SEC-5.patch | 2026-11-20 | |

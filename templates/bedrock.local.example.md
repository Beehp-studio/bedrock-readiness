# bedrock local overlay (example)

Copy to `~/.claude/bedrock.local.md` (all your projects) or `.bedrock.local.md` in one repo, and edit.
bedrock reads it first; it overrides the skill's defaults where they differ. Keep personal details here, never in the skill.

## Approvals
- Ask stage-gate questions in: <the chat question box | a PR comment | ...>
- Needs my yes: merges, deploys, live data changes, dashboard settings, secrets (I set secrets myself).

## Reporting
- After a gate or sweep, update: <a status page path, an issue, a dashboard>
- Plain words, no check IDs in what I read.

## Sweep
- Apps and roots: in `~/.claude/bedrock.local.json` ({"roots": [...], "apps": [{"name", "path", "skip"}]}).
- Leak scan: add `"leak_scan": ["<folder of chat exports or agent transcripts>"]` there (for every app, or inside one
  app's entry) and each sweep reports live-looking keys found in them, never the keys themselves. A key you have
  rotated goes in that app's `.bedrock/rotated-keys.txt` (`<fingerprint> <date> <what it was>`). A value that only
  looks like a key (a scanner's test input, a provider's documentation example) goes in `.bedrock/known-fakes.txt`,
  or in one file for every app named by `"leak_known_fakes": "<file>"`: `<fingerprint> <date marked> <why it isn't
  a key>`. I write those lines myself, never an agent. A line holds for 180 days, then I look again.
- Schedule: <weekly, Monday 09:00>

## Local tools to use
- Security audit: <command or skill>
- Store release check: <command or skill>
- Design: <skills for direction, build, review>

## House rules that are also checks
- <Any personal rule that should count as `policy` evidence for DEV-1 or DEV-5, with where it's written and the
  rule's heading in "double quotes">

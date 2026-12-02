# Security

## What bedrock is, and what it protects against
bedrock runs an app's own tests and scripts ("proofs") on your machine. A proof is your repo's own code, run as you:
the same trust as running that repo's test suite. bedrock is built to stop accidents and an agent cutting corners,
**not a malicious repo**. For code you don't trust, run it in a container or in CI. README.md ("Trust model") lists
what a proof run is given and what it is kept away from.

## What counts as a security problem here
- A proof run that can reach something it shouldn't: a push or any other git transport, the real repo's history or
  hooks, credential files, secrets from the environment, a process left running afterwards.
- `scan_leaks.py`, a report or a saved result printing a key, or any part of one.
- A break patch, recipe or saved result that puts a live-looking key where a repository scan would find it.
- The refusal list letting through a deploy, a publish, a live-data change or a recursive delete.
- The browser launch helper starting a browser on a fresh profile, deleting a profile, or letting two run at once.
- A way to make a check read as proven when its protection is missing. This is a correctness bug more than a
  vulnerability, and an ordinary issue is fine for it.

## Reporting one
Please don't open a public issue for the first five. Use the repository's private vulnerability reporting
("Report a vulnerability" under the Security tab) so it can be fixed before it is public. Say what you ran, on which
system, and what happened. You will get an answer within a week.

## If you find a key
If `scan_leaks.py` or anything else shows you a live key of your own: rotate it today. Deleting the chat or the commit
doesn't un-leak it. If you find someone else's key in this repository, report it privately as above.

## Supported versions
The latest release. Fixes are not back-ported.

# Security and abuse (SEC, LOC, ABU, AUTH, AUTHZ, WEB)

## Contents
- Principles
- At the edge
- In the app's code
- Signed-in and paying users
- Watching and responding
- Weak passes: where a pass still fails against a determined attacker
- Testing

## Principles
- Nobody can disrupt, flood, run up costs on, or break into anything public: every page, form and button.
- Signed-in and paying users get limits too: looser, but real. "Unlimited" is never a setting.
- Every limit counts per address AND per target. Addresses rotate cheaply; targets don't.
- Fail closed (SEC-5): if a check errors, the request is refused, never waved through.

## At the edge (before the app runs)
1. A platform rate-limit rule on write and sign-in paths, as a backstop above the app's own limits.
2. Bot protection only after testing it doesn't block the app's own clients, webhooks or uptime checks.
3. A quick way to block an address, range or country when an attack starts.
4. A human check (Turnstile, hCaptcha or similar) on forms that send email or create something: waitlist, sign-up,
   password reset, data requests, contact. Verified on the server (ABU-5).
5. Usage and billing alerts on every metered service, so a flood shows up as an email, not a bill (COST-1).
6. Webhooks bypass challenges but are verified by signature.
7. Public pages cached at the edge, so a page flood doesn't run app code (ABU-10).

## In the app's code (public routes)
- **ABU-1** Every public route has a limit, per address and per target (email, account, link, code, token), with a
  short burst limit and a daily cap. Costly routes are strictest: anything that sends email, stores a file, processes
  an image, calls another service, or creates an account.
- **ABU-2** A fast limiter for bursts (platform rate-limit binding, in-memory with a cap) and durable storage only for
  daily caps; never a database write per request just to count.
- **ABU-3** Refusals are plain 429s with Retry-After and a human message; no stack traces or internal names. The app's
  own clients honour Retry-After and back off with growing waits, never a tight retry loop.
- **ABU-4** A block list checked first: address, range, email or email domain, each with expiry and reason, editable
  by the owner without a deploy. Blocked requests get a plain 404 or 429, never a hint.
- **ABU-11** Size and shape limits before any work: body size, file size and type, field lengths, page sizes, query time.
- **ABU-8** Codes and passwords: limits per account and per address, growing lock-outs, the same reply whether the
  account exists or not, and a stranger can't lock the owner out.
- Forms that email someone else (invites, shares): daily caps per sender AND per recipient.
- **ABU-9** One trial per person, tied to a normalised identity (lowercase, NFKC, Gmail dots and +tags) plus a device
  or licence where there is one. Accept some abuse; make each extra trial cost more than it's worth.
- **WEB-1** Security headers: Content-Security-Policy, Strict-Transport-Security, X-Content-Type-Options, Referrer-Policy,
  frame-ancestors. **WEB-2** Parameterised queries, escaped output, uploads checked by content not just extension.
- **WEB-10** Incoming webhooks: verify the signature over the raw body, reject events older than a few minutes,
  and process each event ID once. Webhooks bypass bot checks, so this is their only gate.
- **SEC-13** Secrets an installed app keeps (tokens, licence keys): the OS keychain (Windows Credential Manager,
  macOS Keychain, libsecret) or a file readable only by the user; never in logs, crash reports or plain config.
- **AUTHZ-1** Every route that takes an ID is tested with another user's ID and must refuse (OWASP A01).

## Accounts and authorisation (feature: accounts)
- **AUTH-4** A second factor users can turn on (passkey or authenticator app); required for admins.
- **AUTH-5** No account enumeration: sign-up, sign-in and reset give the same answer whether the email exists.
  Reset links are single-use, short-lived, and invalidated by a password change. Known-breached passwords are refused
  (a k-anonymity check against a breach corpus).
- **AUTH-6** Sessions have an idle timeout and an absolute lifetime; a password or MFA change ends other sessions.
- **AUTHZ-2** Roles and tenants enforced on the server for every action, tested with a member trying admin actions and
  one tenant reaching for another's IDs.
- **WEB-7** Cross-site scripting: encode user content for its context (HTML, attribute, URL, JS); sanitise rich text
  with an allow-list; a CSP as the second line.
- **LOG-1** Security events logged and kept: sign-ins and failures, MFA changes, permission and role changes, admin
  actions, exports and deletions. No secrets or full personal data in them (OWASP A09).
- **SEC-12** A `/.well-known/security.txt` and a disclosure policy: how to report, the response time, safe harbour.

## Signed-in and paying users
- Quotas per account, well above normal use: uploads and storage, items, shares, invites, emails, exports, API calls.
  Paying users get higher quotas, never unlimited.
- Soft first: warn near the limit, slow before refusing, say what resets when. A paying customer is never silently cut off.
- The owner can suspend an account or licence with a reason, and undo it.
- Installed clients (desktop, mobile) are limited per licence and per device on the server, and back off on errors.
- **ABU-7** Byte budgets per account per day on anything that streams or stores: a count limit on exports is not
  enough when each export streams gigabytes.
- **MONEY-1** A double click can't charge twice; refunds count once; a trial can't restart with the same identity.
- **AUTH-1/2/3** Slow password hashing, passkeys offered, a recent re-check before sensitive actions, sessions that can
  be revoked everywhere, account deletion inside the app.

## Watching and responding
- Refusal counts, blocks added, sign-up spikes and top limited addresses reach the owner daily; a sudden spike alerts
  in real time (OPS-3).
- **ABU-6** Service-wide caps alert the owner and keep serving real users (a few attacker accounts could otherwise fill them).
- **ABU-12** A one-page "under attack" runbook: turn on the platform's attack mode, add a block, raise a limit, pause
  sign-ups, rotate a secret: minutes, not hours.
- **SEC-2** A secrets table: each secret, what it unlocks, its scope, where it's stored, how to rotate it in minutes.

## Weak passes: where a pass still fails against a determined attacker
Re-check every pass against these; each one found becomes a fix or a dated accepted-risk.
1. **Per-address limits only.** Attackers rotate thousands of addresses. Count per target too.
2. **Service-wide caps as limits.** A cap for everyone can be filled by a few attackers. Alert instead.
3. **Passes that rest on a secret.** List every secret, its blast radius, and a tested rotation path. Scan history once.
4. **One trial per browser mark and address.** Clearing the browser and switching networks beats both.
5. **"Costs nothing" pages.** A request that runs no database still runs billed code. Cache at the edge.
6. **Client-side limits counted as passes.** A modified client drops them. Shared third-party app registrations
   (one OAuth app for every install) can get the whole product limited by one abusive install: know where those calls
   go and how to stop one install.
7. **Limits by count, not size.** Add byte budgets.
8. **Code attempts per hour add up.** 30 an hour is 720 a day per address. Random 8+ character codes are fine; 6-digit
   codes need a per-account cap (for example 5 wrong tries, then a new code), short expiry and growing lock-out.
9. **Tested only in-process.** Right for safety, but misses real latency, contention and the platform's behaviour. After
   fixes: one careful test against a staging copy, with the owner's OK (SEC-7), and an independent audit (SEC-6).

## Testing
Tests prove each limit triggers and resets, the block list works, a normal user's whole flow never hits a limit, and
webhooks and installed clients still get through. Flood tests run only against a local server or a staging copy.
A fresh agent with no context tries to break each pass: rotating addresses, many accounts, a leaked secret, a modified
client.


**SEC-1's break plants a made-up secret, asked for by name.** The break needs a realistic-looking token in the app
code. Written out in a recipe or a patch, that token is found by every scan of the real repo, for good, and nobody
can tell it from a real one. So the recipe never holds it:

```json
{"SEC-1": {"file": "src/config.js", "find": "const KEY = env.KEY;",
           "replace": "const KEY = \"{{bedrock-fake:stripe}}\";"}}
```

`make_breaks.py` keeps those words in the patch and refuses a recipe with a key written out. `mutate_check.py`
writes the made-up key in their place only inside the throwaway copy, where the app's scanner has to catch it.
`make_breaks.py --fakes` lists the kinds: one per provider's shape, plus `hex` and `token` for a scanner with its
own "long random value" rule. Each is one fixed value that no provider issued, and `scan_leaks.py` knows them all,
so one that a scanner prints into a transcript is never counted as a leak. SEC-16's break does the same. The
secret scan then needs no allow-list for break files. Only where an older patch with a key written out is still in
the repo's history: allow-list exactly that file, nothing wider
(`paths = ['''^\.bedrock/breaks/SEC-1\.patch$''']` in `.gitleaks.toml`), and ask the owner to mark its
fingerprint as a known test value (SEC-15).

## Added in 2026.11.30.1: what the standards and real incidents were missing
Each line says what to build, how to prove it, and a break patch that should turn the proof red.

### Secrets (SEC-14 to SEC-17)
- **SEC-14 The inventory is checked by a machine.** Keep the SEC-2 table in one file (for example `docs/SECRETS.md`): one
  row per secret with its name, what it unlocks, where it's stored and the rotation steps. A script lists every secret
  name the repo reads (`env.NAME`, `process.env.NAME`, `os.environ[...]`, `secrets.NAME` in workflows, the secret
  names in deploy config) and fails on a name with no row, and on a row no code reads. Break: read a new
  `env.NEW_PROVIDER_KEY` in the app code.
- **SEC-15 Leaked means rotated.** A key pasted into a chat, a ticket, a screenshot or a log is public: rotate it the
  same day and write the date in the inventory. `scripts/scan_leaks.py <folders>` reads chat exports and agent
  transcripts for values shaped like live keys and reports the kind, the file and a fingerprint, never the value
  (a private-key header counts only with key material after it; the words alone are a mention).
  A rotated key stays in the export for good, so the scan takes a rotated list: one line per key in
  `.bedrock/rotated-keys.txt`, `<fingerprint> <date rotated> <what it was>` (the scan prints the fingerprint; it can't
  be turned back into the key). Keys on the list are reported as rotated and stop counting; a key that isn't there
  means rotate it today. A value that only looks like a key (a scanner's test input, a provider's documentation
  example, a made-up key from an older break patch) goes on a second list, `.bedrock/known-fakes.txt`:
  `<fingerprint> <date marked> <why it isn't a key>`. The owner writes those lines, never an agent, because a real
  key put there would stop being reported: show the owner each fingerprint, its kind and where it was found, and
  let them decide. A line with no reason or no date hides nothing; a line stops holding 180 days after its date
  (look again, then write a new date); and every report says how many values and places the list hid. Proofs run with an empty home folder, so this is a `manual` row signed by whoever ran the
  scan (how many files, what it found, the date), or a `script` row when the exports live inside the repo. The sweep
  runs it weekly when the config names the folders (`"leak_scan": [...]`), and a folder that has moved is an error,
  never a clean result. Keys with no fixed shape (many cloud tokens) can't be found this way: rotate those on sight. Break, for the
  in-repo script: add a note holding a key-shaped value to the exports folder.
- **SEC-16 No key in the client.** Anything shipped to a browser or inside an app package is public. A script reads
  the client files (pages, bundles, the app package's config, source maps) and fails on: a value shaped like a secret,
  a call to another company's API that carries a key, token or Authorization header, and a secret from the
  inventory being read or given a value there (its name in help text is fine). Keys that are public by design (a human-check site key, a maps key) go on a short allow-list with the
  origin lock and the quota written beside each. Break: call the outside API straight from page script with the key
  in the address.
- **SEC-17 Constant-time, and hashed at rest.** Compare tokens, codes, signatures and API keys with a constant-time
  function (`crypto.timingSafeEqual`, `hmac.compare_digest`, Web Crypto's verify), never `==`. Store reset and invite
  tokens, API keys and codes as hashes, so a database leak doesn't hand out working ones. Test: the stored value isn't
  the value sent to the user; a scan finds no `==` on a secret. Break: store the token as it is.

### Accounts and authorisation (AUTH-7, AUTH-8, AUTHZ-4)
- **AUTH-7 Tokens and outside sign-in.** For anything signed (session tokens, JWTs, ID tokens from Google or Apple,
  signed cookies): the server fixes the algorithm, and checks signature, issuer, audience and expiry. For OAuth and
  OpenID: a `state` tied to the browser, PKCE, redirect addresses matched exactly, a nonce checked on the ID token,
  and an account matched by the provider's stable ID, never by email alone. Test each with a token that is expired,
  has the wrong audience, the wrong issuer, a changed payload, `alg: none`, and a callback with the wrong state.
  Break: skip the audience check.
- **AUTH-8 Changes are confirmed and announced.** A new email has to be proven (a link sent to it) before it replaces
  the old one, and the old address gets a notice with a way to undo. A new password, passkey, second factor or
  device sends a notice. The session token is replaced at sign-in, so a token planted before sign-in is useless.
  Break: change the email without the proof step.
- **AUTH-9 Password rules.** At least 8 characters; 64 or more allowed; any characters, spaces included; no "one
  capital and one digit" rule; nothing cut off or changed before hashing (a limit that silently shortens a long
  password makes two passwords equal); known-breached ones refused (AUTH-5); and changing a password needs the
  current one. Test each edge: 7 characters refused, 8 accepted, 64 and 200 accepted and told apart from their first
  63 characters. Break: lower the minimum.
- **AUTHZ-4 Field by field.** Build every answer from a list of fields (never the database row), and read every
  write through a list of fields the caller may set. Test: a normal user sends `role`, `owner`, `plan`, `verified`,
  `price` and an ID that isn't theirs; nothing changes. No answer carries a password hash, a token, an internal ID
  or another user's email. Break: spread the request body into the update.

### What the app gives away (WEB-11, PRIV-6, API-2)
- **WEB-11 Nothing by default.** A test asks for `/.git/config`, `/.env`, the deploy config, `package.json`, a source
  map, a backup or dump file, a folder with no index, an unknown route and an unused method; each gets a plain 404
  or 405 with no stack trace, framework banner or version. It makes one request fail on purpose and checks that the
  answer names no file, line or query. Debug flags and sample routes are off in the production config. Break: answer
  errors with the exception's message and stack.
- **PRIV-6 Private answers aren't cached or leaked.** Everything personal or signed-in is sent with
  `Cache-Control: no-store` (or `private`), never with a public cache lifetime, and the edge, CDN and service worker
  only keep what is the same for everyone. A path trick (`/account/x.css`) must not turn a private page into a
  cached public one. A session token never sits where page script can read it (an HttpOnly cookie, not
  localStorage), and signing out clears what the browser kept for that person. Tokens, emails and codes never ride in
  an address; where one has to (a reset link) the page sends
  `Referrer-Policy: no-referrer` or `same-origin` and removes it from the address at once. Break: send the account
  answer with `public, max-age=600`.
- **API-2 No request state at module scope.** A server process or isolate serves many people in turn. A variable
  outside the handler that holds the current user, a token, a request body or a database handle tied to one request
  leaks to the next request. Pass request state as arguments. Test: two people's requests interleaved never see each
  other's data, and a scan finds no assignment to a module-level variable from inside a handler (bounded caches and
  constants are listed). Background work is awaited or handed to the platform (`ctx.waitUntil`), so it isn't dropped
  and its errors aren't lost. Break: keep "the current account" in a module-level variable.

### Other services (NET-2, NET-3, ABU-14, AI-9)
- **NET-2 Answers from other services are untrusted.** Treat a third party's answer like user input: a size cap while
  reading, a time limit, a check of the shape before use, escaping before display, and no following of redirects to
  another host. A service that is down or sends rubbish breaks one feature with a plain message. Test with a stub
  that sends a huge body, the wrong shape, markup in a title and a redirect to an internal address. Break: use the
  answer without the shape check.
- **NET-3 TLS checks stay on.** A scan over code, scripts, CI and config for `verify=False`,
  `rejectUnauthorized: false`, `NODE_TLS_REJECT_UNAUTHORIZED`, `curl -k` / `--insecure`, `InsecureSkipVerify`,
  `--no-check-certificate`, and `http://` addresses that are called and aren't loopback (a namespace, schema or
  licence address inside a file is an identifier, not a call: leave those out). Break: add one.
- **ABU-14 Everything the app sends is capped.** Each email, text or push costs money and lands on someone who may not
  have asked. Cap per recipient (a handful a day), per sending account, per address or network, and service-wide per
  day with an alert well below the provider's bill. For texts also: an allow-list of countries, no premium or
  satellite ranges, and a cap per number prefix (pumping fraud targets one prefix). A recipient who was just sent
  something isn't sent it again inside the cool-down. Break: remove the per-recipient cap.
- **AI-9 Model use can't run away.** Every model call sets a maximum output. Every agent or tool loop has a step
  limit and a wall-clock limit, and stops with a plain message when it hits either. Retries are capped and back off.
  The model is named exactly, so a default can't change the price. A daily service-wide ceiling in durable storage
  stops calls and alerts the owner (AI-5 is the per-user cap; this is the app-wide one). Test: a stubbed model that
  always asks for another tool call is stopped at the step limit. Break: remove the step limit.

### Supply chain (SEC-18, SEC-19)
- **SEC-18 New dependencies.** Install scripts are off by default (`ignore-scripts=true` in `.npmrc`, or the package
  manager's allow-list of packages that may build), CI installs with the lockfile and the same setting, and brand-new
  versions wait (a minimum release age of a few days in the package manager or the update bot), because most
  poisoned releases are pulled within days. The lockfile carries an integrity hash for every package. A new package
  gets a look: who publishes it, how long it has existed, what it runs on install. Script proof: the settings are
  present and every lockfile entry has a hash. Break: turn install scripts back on.
- **SEC-19 Fixes on a clock.** Write the deadlines (critical 7 days, high 30, the rest by the next release). A
  `script` proof runs the audit tool against a saved advisory list and fails on anything past its deadline (the tool's
  exit code is the result; a `ci` proof needs a test assertion to fail); a `manual` row records the last look. Break:
  pin a package to a version the saved list marks critical and overdue. Past the
  date, the row is an accepted risk with the owner's name, or it's open.

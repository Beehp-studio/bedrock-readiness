# Cloudflare Workers: how to meet the checks

- **ABU-1/2** Rate Limiting binding (`ratelimits` in wrangler config) for per-address and per-target bursts; D1 or a
  Durable Object only for daily caps. Key by `CF-Connecting-IP` (never X-Forwarded-For) plus the target. In tests,
  stub the binding with an in-memory limiter that has a size cap.
- **ABU-4** Block list in KV or D1, read through a short in-memory cache with a cap; checked before routing.
- **ABU-5** Turnstile: render only on the forms that need it; verify the token server-side at
  `challenges.cloudflare.com/turnstile/v0/siteverify` with the secret from `wrangler secret`; bind the action name.
- **ABU-10** Static assets and public pages served from the edge cache or Workers static assets, so floods don't run
  the Worker. Cache Rules for heavy public GETs.
- **ABU-11** Check `Content-Length` and stream with a byte counter; refuse before `await request.json()` on big bodies.
- **MEM-4 / WEBMEM** Stream R2 objects (`object.body`) straight to the response; never `arrayBuffer()` a large object.
- **Module state** Nothing at module scope grows across requests: isolates are reused until they hit their memory limit.
- **API-1** D1: index every hot `WHERE` column (check with `EXPLAIN QUERY PLAN`); batch queries; paginate.
- **COST-1** Usage notifications for Workers requests, D1 reads and writes, R2 and email; a budget alert.
- **WEB-1** Set security headers in the Worker (or a `_headers` file for static assets) and test them.
- **SEC-2** `wrangler secret` for every secret; the secrets table says how to rotate each (`wrangler secret put` then
  deploy, plus the provider-side rotation).
- **REL-4** Rollback: `wrangler rollback` or redeploying the previous version; keep migrations backwards compatible for one release.
- **API-2** Nothing at module scope holds request state: no "current user", token, request or per-request client.
  Pass it down as arguments. Async work is awaited, returned, or given to `ctx.waitUntil()` (called on `ctx`, never
  destructured); `ctx.passThroughOnException()` isn't error handling (SEC-5).
- **SEC-17** Compare secrets with Web Crypto (hash both sides, then `crypto.subtle.timingSafeEqual`), never `==`.
- **PRIV-6** Signed-in and personal answers send `Cache-Control: no-store`; Cache Rules and the Cache API only keep
  what is the same for everyone; a private path can't be cached by adding a file extension to it.
- **OPS-10** `workers_dev = false` and `preview_urls = false` unless they're meant to be public; the Worker answers
  404 for any host that isn't its own.
- **COST-2** A CPU limit in the config (`[limits] cpu_ms`) caps a runaway request; usage notifications cover
  requests, D1 rows read and written, R2 operations and email; daily ceilings in code for anything a stranger can
  trigger. Write the worst day's cost beside each.
- **SEC-14** `wrangler secret list` names (never values) match the inventory; `[vars]` holds nothing secret.
- **Guidance, not checks:** keep `compatibility_date` current and re-run the tests when it moves; decide logs and
  traces on purpose (on, with sampling and no personal data, or off with the reason written); use bindings instead of
  the REST API; generate binding types with `wrangler types`.
- **Never in a sweep:** `wrangler deploy`, `d1 execute --remote`, `d1 migrations apply --remote`, `secret put/delete`.

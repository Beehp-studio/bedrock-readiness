# Node servers (Express, Fastify, Hono, Nest): how to meet the checks

- **ABU-1/2/3** A rate limiter keyed by client address and by target (`express-rate-limit` / `@fastify/rate-limit`
  with a Redis or memory store that has a size cap); send `Retry-After`. Behind a proxy, set `trust proxy` to the
  exact hop count so the address can't be spoofed.
- **ABU-11** Body limits on every parser (`express.json({ limit: '100kb' })`, `bodyLimit` in Fastify); stream uploads
  with `busboy` and a byte counter.
- **WEB-1/3** `helmet` for headers and CSP; cookies `httpOnly`, `secure`, `sameSite`; CORS with an explicit origin list.
- **WEB-2/7** Parameterised queries (driver placeholders or an ORM); no template literals into SQL; escape output.
- **WEB-4** Fetching user URLs: resolve the host, refuse private, loopback and link-local ranges, cap redirects, size and time.
- **AUTH** `argon2` or `bcrypt` (never fast hashes); sessions in a server store with idle and absolute expiry.
- **OPS-6** `/healthz` and `/readyz`; on `SIGTERM` stop accepting, finish in-flight requests, then exit.
- **MEM** No module-level maps that grow per request; `--max-old-space-size` set deliberately; heap snapshots via
  `--inspect` for WEBMEM-style checks.
- **SEC-3/4** `package-lock.json` committed, `npm ci` in CI, `npm audit` or Dependabot.

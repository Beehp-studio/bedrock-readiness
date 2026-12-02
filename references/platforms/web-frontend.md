# Web front ends (any host): how to meet the checks

- **WEB-1** CSP without `unsafe-inline` where possible (nonces or hashes), HSTS, `X-Content-Type-Options: nosniff`,
  `Referrer-Policy: strict-origin-when-cross-origin`, `frame-ancestors 'none'` unless embedding is intended.
- **WEB-3** Cookies `HttpOnly; Secure; SameSite=Lax` (or Strict); CSRF tokens or same-site checks on state-changing
  requests; CORS allow-list, never `*` with credentials.
- **PERF-1** Core Web Vitals on a throttled mid-range phone: LCP under 2.5 s, INP under 200 ms, CLS under 0.1; a JS
  bundle budget checked in CI.
- **WEBMEM-1** Heap snapshots before and after use; remove listeners with an AbortController per view.
- **A11Y-1** axe-core (or similar) in tests for the automatic part; a keyboard and screen-reader pass for the rest.
- **UX-2** A contrast check over the design tokens in CI.
- **PRIV-1** A test that loads each page and fails on requests to known tracker domains.
- **A11Y-3** A test that fails on `<img>` without `alt` (empty `alt=""` allowed for decorative images).
- **A11Y-8** A script over the pages: one `h1`, no skipped heading level, a `<title>`, `lang`, landmarks, no empty
  link or button, `autocomplete` on personal fields.
- **PRIV-5** A script that lists every outside host in the pages, stylesheets, scripts and the CSP and fails on one
  that isn't on the allow-list; fonts served from the app's own origin.
- **SEC-16** A script over everything the browser downloads (and the source maps) that fails on a secret's shape, a
  secret's name, or a call to another company's API carrying a key.
- **PRIV-6** A test that every signed-in answer is `no-store` and that the service worker caches only public files.
- **WEBMEM-2, PERF-3** Images with `loading`, `width` and `height`; a test that adds up the compressed first-load size.

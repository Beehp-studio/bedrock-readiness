# Vercel, Netlify and similar front-end hosts: how to meet the checks

- **ABU-1** Platform firewall or rate-limit rules on API routes and forms, plus limits in the functions themselves
  (per address and per target) using a durable store (KV, Redis, the database).
- **ABU-10** Static and ISR pages cached at the edge; functions only for what must be dynamic.
- **WEB-1** Headers in `vercel.json` / `netlify.toml` (`headers`) or middleware; test them against a preview deployment.
- **SEC-9** Separate environment variables for preview and production; preview deployments never get production
  secrets or the production database.
- **COST-1** Spend limits and usage alerts (functions, bandwidth, image optimisation).
- **REL-4** Instant rollback to a previous deployment; keep it rehearsed.
- **PERF-1** Speed Insights or Lighthouse CI on preview deployments, with a budget that fails the check.
- **Never in a sweep:** `vercel --prod`, `vercel deploy`, `netlify deploy`.

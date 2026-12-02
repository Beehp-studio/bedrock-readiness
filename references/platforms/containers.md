# Containers (Docker, Kubernetes, Fly, Render, Railway): how to meet the checks

- **SEC-3/REL-6** Base images pinned by digest; multi-stage builds; an SBOM and image signing (cosign) in CI.
- **SEC-4** Image scanning (Trivy, Grype or the registry's scanner) on every build.
- **SEC-9** Config and secrets from the platform's secret store, never baked into the image or a committed `.env`.
- Run as a non-root user with a read-only root filesystem where possible; drop capabilities.
- **OPS-6** Liveness and readiness probes hit real health endpoints; `SIGTERM` handled for graceful shutdown;
  `terminationGracePeriodSeconds` longer than the longest request.
- **MEM** Memory and CPU limits set; the app's own budget sits under the limit so it degrades before it's killed.
- **OPS-7** Horizontal scaling or a queue for load; a request timeout at the edge.
- **REL-4** Rollback is redeploying the previous image tag; keep database migrations backward compatible for one release.
- **Never in a sweep:** `docker push`, `kubectl apply/delete`, `helm upgrade`, platform deploy commands.

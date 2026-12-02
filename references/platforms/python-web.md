# Python web apps (Django, Flask, FastAPI): how to meet the checks

- **ABU-1/2/3** Django: `django-ratelimit` or a middleware with a cache backend; Flask: `Flask-Limiter`; FastAPI:
  `slowapi` or a gateway limit. Key by client address (from the trusted proxy header only) and by target.
- **ABU-11** `DATA_UPLOAD_MAX_MEMORY_SIZE` / `MAX_CONTENT_LENGTH`; stream files with `UploadFile` or chunked reads.
- **WEB-1/3** Django `SECURE_*` settings, `CSRF_COOKIE_SECURE`, `SESSION_COOKIE_SECURE`, `SameSite`; Flask and
  FastAPI: set headers in middleware, CSRF protection for cookie sessions.
- **WEB-2/7** ORM queries or bound parameters; never f-strings into SQL; templates auto-escape (don't mark user data safe).
- **AUTH** Django's default PBKDF2 or argon2 hasher; `SESSION_COOKIE_AGE` plus an idle timeout; password validators
  including a breached-password check.
- **OPS-6** Health and readiness views; gunicorn or uvicorn graceful timeout.
- **SEC-9** Settings from environment variables; `DEBUG=False` in production enforced by a test.
- **SEC-3/4** `uv.lock`, `poetry.lock` or `requirements.txt` with hashes; `pip-audit` in CI.
- Rails is similar: `rack-attack` for limits, `config.force_ssl`, strong parameters, Brakeman in CI.

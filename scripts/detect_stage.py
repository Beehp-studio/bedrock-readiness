"""Guess an app's bedrock stage, parts and features from its tracked files. Read-only; advice, not a verdict.

Usage: python detect_stage.py <repo> [--json]
Stages: 0 sketch, 1 becoming an app, 2 others use it, 3 public or paid.
Parts: web, api, desktop, mobile, local.  Features: accounts, payments, email, sms, uploads, ai (language-model features), url-fetch, sync, user-content, webhooks.
Ignores tests, scripts, docs, mocks, prototypes and fixtures folders: they mention things the app itself doesn't do.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

SKIP = {".git", "node_modules", ".venv", "venv", "dist", "build", "out", ".wrangler", "__pycache__", ".next",
        "coverage", "worktrees", ".claude", "Pods", "DerivedData", ".gradle", "target", "vendor"}
CODE_EXT = {".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".py", ".rb", ".go", ".java", ".kt", ".swift", ".cs", ".php",
            ".rs", ".toml", ".json", ".jsonc", ".yml", ".yaml", ".sql", ".plist", ".gradle", ".cfg", ".xml", ".html", ".vue", ".svelte"}
NOT_APP_DIRS = {"tests", "test", "__tests__", "spec", "e2e", "scripts", "tools", "docs", "doc", "mock", "mocks",
                "prototypes", "prototype", "examples", "example", "fixtures", "notes", "samples", "demo", "sandbox", ".github"}
# code that runs in the visitor's browser: its fetch() calls go back to the app, not to a user-supplied address
BROWSER_DIRS = {"public", "static", "www", "assets", "frontend", "client"}
MAX_FILES, MAX_BYTES = 25000, 400_000

# (stage, part, file-name test, meaning)
FILE_SIGNALS = [
    (1, "api", lambda n: n in ("wrangler.toml", "wrangler.jsonc", "wrangler.json"), "a Cloudflare Worker"),
    (1, "api", lambda n: n in ("Dockerfile", "docker-compose.yml", "docker-compose.yaml", "compose.yaml", "Procfile",
                              "fly.toml", "render.yaml", "app.yaml", "serverless.yml", "serverless.yaml"), "a deployable server"),
    (1, "web", lambda n: n in ("vercel.json", "netlify.toml", "next.config.js", "next.config.mjs", "next.config.ts",
                              "nuxt.config.ts", "astro.config.mjs", "svelte.config.js", "vite.config.ts", "vite.config.js"), "a web app"),
    (1, "desktop", lambda n: n.endswith((".spec", ".iss", ".wxs", ".nsi")) or n in ("electron-builder.yml", "electron-builder.json",
                              "tauri.conf.json", "forge.config.js"), "builds a desktop installer"),
    (1, "mobile", lambda n: n in ("capacitor.config.ts", "capacitor.config.json", "AndroidManifest.xml", "app.json", "eas.json", "pubspec.yaml"), "a mobile app"),
    (0, "web", lambda n: n == "index.html", "has web pages"),
    (1, "any", lambda n: n in ("pyproject.toml", "package.json", "requirements.txt", "Gemfile", "go.mod", "pom.xml",
                              "build.gradle", "Cargo.toml", "composer.json"), "a project with dependencies"),
    (3, "web", lambda n: re.fullmatch(r"(privacy|terms|tos|legal)([-_ ]?(policy|of[-_]service))?\.(html|md|mdx|tsx|jsx|vue|astro|svelte)", n, re.I) is not None,
        "public terms or privacy pages"),
]
# (part, regex, meaning): what kind of program this is
PART_SIGNALS = [
    ("local", r"\b(pystray|NotifyIcon|SystemTray|new\s+Tray\()", "a tray app"),
    ("desktop", r"\b(pystray|NotifyIcon|SystemTray|new\s+Tray\()", "a tray app"),
    ("desktop", r"\b(pywebview|webview\.create_window|new\s+BrowserWindow|tkinter|PySide6|PyQt[56]|wx\.App)\b", "a desktop window"),
    ("api", r"(from\s+['\"](express|fastify|koa|hono|@hapi/hapi|@nestjs/core)['\"]|require\(['\"](express|fastify|koa)['\"]\)|"
            r"FastAPI\(|Flask\(__name__\)|INSTALLED_APPS\s*=|Rails\.application|http\.ListenAndServe|@SpringBootApplication|"
            r"export\s+default\s+\{\s*(async\s+)?fetch|addEventListener\(['\"]fetch)", "a web server or API"),
    ("api", r"(host[^=\n]{0,30}=\s*['\"]0\.0\.0\.0['\"]|host:\s*['\"]0\.0\.0\.0|--host\s+0\.0\.0\.0|listen\([^)]*['\"](0\.0\.0\.0|::)['\"])", "listens on every network interface"),
    ("api", r"createServer\([\s\S]{0,4000}?(req\.method|req\.url|['\"](GET|POST|PUT|DELETE|PATCH)\s+/)|['\"](GET|POST|PUT|DELETE|PATCH)\s+/[\w/:{}-]*['\"]\s*[:,]", "serves HTTP routes"),
    ("local", r"(HTTPServer\(|uvicorn\.run\(|app\.run\([^)\s]|createServer\(|\.listen\(\s*\d{2,5})", "runs a server"),
]
# (stage, regex, meaning): who uses it
STAGE_SIGNALS = [
    (2, r"CREATE TABLE\s+(IF NOT EXISTS\s+)?[\"`]?(users|accounts|sessions|members)\b", "has user accounts"),
    (2, r"['\"`]((GET|POST)\s+)?/(api/)?(sign-?up|register|sign-?in|login|auth)\b|navigator\.credentials\.(get|create)|passport\.authenticate|next-auth|@auth/", "has sign-up or sign-in"),
    (2, r"challenges\.cloudflare\.com/turnstile|hcaptcha\.com|recaptcha", "public forms with a human check"),
    (2, r"share[_-]?(link|token)|['\"`]/s/[:{$]|public[_-]?share", "shared links"),
    (3, r"api\.stripe\.com|\bnew\s+Stripe\(|\bstripe\.(checkout|subscriptions|paymentIntents)|api\.paddle\.com|\bPaddle\.(Checkout|Initialize)|Paddle-Signature|lemonsqueezy\.com/v1|revenuecat|import\s+StoreKit|BillingClient", "takes payments"),
    (3, r"<key>CFBundleShortVersionString</key>[\s\S]*<key>UIRequiredDeviceCapabilities</key>|applicationId\s+['\"]", "store-bound mobile app"),
]
FEATURE_SIGNALS = [
    ("accounts", r"CREATE TABLE\s+(IF NOT EXISTS\s+)?[\"`]?(users|accounts|members)\b|navigator\.credentials|bcrypt|argon2|scrypt|pbkdf2|"
                 r"['\"`]((GET|POST)\s+)?/(api/)?(sign-?up|register|sign-?in|login|auth)\b|passport\.authenticate|next-auth|@auth/|django\.contrib\.auth|flask_login|devise"),
    ("payments", r"api\.stripe\.com|\bnew\s+Stripe\(|\bstripe\.(checkout|subscriptions|paymentIntents)|api\.paddle\.com|\bPaddle\.(Checkout|Initialize)|Paddle-Signature|lemonsqueezy\.com/v1|revenuecat|import\s+StoreKit|BillingClient"),
    ("email", r"resend\.com|api\.sendgrid|nodemailer|smtplib|postmarkapp|mailgun|@aws-sdk/client-ses|send_email|sendEmail\("),
    # texts only: a general notification service (topics, push) isn't one unless the code names an SMS call
    ("sms", r"api\.twilio\.com|from\s+twilio|require\(['\"]twilio['\"]\)|from\s+['\"]twilio['\"]|messagebird|api\.nexmo\.com|"
            r"@vonage/server-sdk|api\.plivo\.com|api\.telnyx\.com|sinch\.com/|\bsend_sms\b|sendSms\(|sendSMS\("),
    ("uploads", r"multipart/form-data|for\s+await\s*\(\s*const\s+\w+\s+of\s+req\)|req\.on\(['\"]data|['\"](POST|PUT)\s+/[\w/-]*upload|formData\(\)|UploadFile|request\.files|multer|busboy|\.put\(\s*key|R2Bucket|PutObject"),
    ("ai", r"api\.openai\.com|from\s+openai\s+import|import\s+openai\b|['\"]openai['\"]\)|@anthropic-ai/|import\s+anthropic\b|api\.anthropic\.com|"
           r"generativelanguage\.googleapis|@google/generative-ai|ollama|llama_cpp|langchain|llamaindex|pipeline\(['\"]text-generation"),
    ("url-fetch", r"(?<![\w.])(?<!async )fetch\(\s*(req|request|body|params|url|input)\b(?!\s*,\s*env\b)|requests\.get\(\s*(url|request)|urlopen\(\s*url"),
    ("sync", r"\b(syncQueue|lastSynced|last_synced|syncState|crdt|yjs|automerge|replicache|pouchdb)\b"),
    ("user-content", r"share[_-]?(link|token)|public[_-]?share|UploadFile|multer|R2Bucket"),
    ("webhooks", r"['\"`]/(api/)?webhooks?\b|Stripe-Signature|Paddle-Signature|X-Hub-Signature|svix-signature|webhook_secret|constructEvent\("),
]


def tracked_files(repo: Path):
    if (repo / ".git").exists():
        r = subprocess.run(["git", "-C", str(repo), "ls-files", "--cached", "--others", "--exclude-standard"],
                           capture_output=True, text=True, encoding="utf-8", errors="ignore")
        if r.returncode == 0:
            return [repo / f for f in r.stdout.splitlines()[:MAX_FILES]
                    if f and not (SKIP & set(Path(f).parts)) and (repo / f).is_file()]
    out = []
    for root, dirs, files in os.walk(repo):
        dirs[:] = [d for d in dirs if d not in SKIP and not d.startswith(".")]
        for f in files:
            out.append(Path(root) / f)
            if len(out) >= MAX_FILES:
                return out
    return out


# A server bound to every interface: 0.0.0.0 / "::" / host="" as a bind address (comments and docs aside, roughly).
ALL_INTERFACES = re.compile(
    r"""\b(?:host|bind|listen|address|addr)\w*['"]?[ \t]*[=:][ \t]*(['"])(?:0\.0\.0\.0|::)\1"""  # host = "0.0.0.0"
    r"""|\b(?:bind|\w*Server|make_server|create_server|serve|listen)\w*[ \t]*\(\(?[ \t]*(['"])(?:0\.0\.0\.0|::)?\2[ \t]*,"""  # bind(("", 80))
    r"""|(['"])0\.0\.0\.0\3""", re.I)
# ...counted only in a file that starts a server (a fallback IP string in a Worker isn't a listener)
STARTS_SERVER = re.compile(r"""\.listen\(|\bmake_server\(|\bcreate_server\(|\bcreateServer\(|\bHTTPServer\(|\bTCPServer\(|"""
                           r"""\.bind\(\(|\bapp\.run\(|\buvicorn\.run\(|\bserve\(|\bwaitress\.|\bweb\.run_app\(""")


def detect(repo: Path):
    repo = Path(repo)
    if repo.name.lower() in NOT_APP_DIRS:
        return {"repo": str(repo), "stage": 0, "parts": ["any"], "features": [], "has_tests": False,
                "why": [f"'{repo.name}' is a folder of {repo.name.lower()}, not an app: a sketch"]}
    stage, parts, feats, why, risks = 0, set(), set(), [], []

    def note(meaning, rel):
        if not any(w.startswith(meaning) for w in why):
            why.append(f"{meaning} ({rel})")

    files = tracked_files(repo)
    app_files = [p for p in files if not (NOT_APP_DIRS & {x.lower() for x in p.relative_to(repo).parts[:-1]})]
    tests = any(re.search(r"(^test_|_test\.|\.test\.|\.spec\.)", p.name) or {"tests", "test", "__tests__", "spec"} &
                set(p.relative_to(repo).parts) for p in files)
    for p in app_files:
        for st, part, test, meaning in FILE_SIGNALS:
            if test(p.name):
                parts.add(part)
                stage = max(stage, st)
                note(meaning, p.relative_to(repo))
    for p in app_files:
        if p.suffix.lower() not in CODE_EXT:
            continue
        try:
            if p.stat().st_size > MAX_BYTES:
                continue
            text = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        rel = p.relative_to(repo)
        for part, rx, meaning in PART_SIGNALS:
            if re.search(rx, text):
                parts.add(part)
                note(meaning, rel)
        for st, rx, meaning in STAGE_SIGNALS:
            if re.search(rx, text, re.I):
                stage = max(stage, st)
                note(meaning, rel)
        if p.suffix.lower() in (".py", ".js", ".mjs", ".cjs", ".ts", ".go", ".rs", ".cs", ".java") and len(risks) < 6:
            lines_ = text.split("\n")
            m = None
            for cand in ALL_INTERFACES.finditer(text):
                ln = text.count("\n", 0, cand.start())
                if STARTS_SERVER.search("\n".join(lines_[max(0, ln - 4):ln + 5])):  # the address is passed to a server
                    m = cand
                    break
            if m:
                line = text.count("\n", 0, m.start()) + 1
                risks.append(f"listens on every network address ({rel}:{line}): other devices can reach it; check LOC-1")
        for f, rx in FEATURE_SIGNALS:
            if p.suffix.lower() in (".html", ".xml", ".json") and f not in ("payments",):
                continue  # page text and data files mention things the code doesn't do
            if f == "url-fetch" and BROWSER_DIRS & {x.lower() for x in rel.parts[:-1]}:
                continue  # browser code fetching its own app
            if f not in feats and re.search(rx, text, re.I):
                feats.add(f)
    if (repo / "wrangler.toml").exists() or (repo / "wrangler.jsonc").exists() or (repo / "wrangler.json").exists():
        for n in ("wrangler.toml", "wrangler.jsonc", "wrangler.json"):
            t = (repo / n).read_text(encoding="utf-8", errors="ignore") if (repo / n).exists() else ""
            if re.search(r"\broutes?\b\s*[=:]|custom_domain|\"pattern\"", t):
                stage = max(stage, 2)
                note("served on a public route or custom domain", n)
    if parts & {"local", "desktop", "mobile", "api"}:
        stage = max(stage, 1)
    code_files = sum(1 for p in app_files if p.suffix.lower() in CODE_EXT)
    own_repo = (repo / ".git").exists()
    if own_repo and stage == 0 and code_files >= 5:
        stage = 1
        why.append("its own repo with code")
    if not own_repo:
        why.insert(0, "no git repo of its own yet" + (" (add one: it's past a sketch)" if stage >= 1 else ": a sketch"))
    parts.discard("any")
    return {"repo": str(repo), "stage": stage, "parts": sorted(parts) or ["any"], "features": sorted(feats),
            "has_tests": bool(tests), "why": why[:12], "risks": risks}


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("repo")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    d = detect(Path(a.repo).resolve())
    if a.json:
        print(json.dumps(d, indent=2))
    else:
        print(f"{d['repo']}: stage {d['stage']}, parts {', '.join(d['parts'])}, features {', '.join(d['features']) or 'none'}, "
              f"tests {'yes' if d['has_tests'] else 'no'}")
        for w in d["why"]:
            print("  - " + w)
        for r in d["risks"]:
            print("  ! " + r)


if __name__ == "__main__":
    main()


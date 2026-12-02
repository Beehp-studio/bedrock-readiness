"""Shared helpers for bedrock scripts. Standard library only (Python 3.9+)."""
from __future__ import annotations

import ctypes
import datetime as _dt
import hashlib
import json
import os
import random
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

# Run from a git hook, git sets GIT_DIR, GIT_INDEX_FILE and friends, and they beat `git -C <path>`: bedrock's own
# `git init` / `git config` on a throwaway copy would then act on the repository being committed to. bedrock always
# names its repo explicitly, so drop them for this process and everything it starts.
for _k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES",
           "GIT_COMMON_DIR", "GIT_PREFIX", "GIT_NAMESPACE", "GIT_CEILING_DIRECTORIES", "GIT_DISCOVERY_ACROSS_FILESYSTEM"):
    os.environ.pop(_k, None)

SKILL_DIR = Path(__file__).resolve().parent.parent
CHECKLIST = SKILL_DIR / "references" / "checklist.md"

BEDROCK_VERSION = "2.11.0"

# Levels: how much of the stage's checklist an app takes on. The names live here only.
#   light    an assessment of the core checks: reads code and runs existing tests, changes nothing, proves nothing.
#            It can't pass a gate: a covered row stays open ("covered, not proven").
#   standard the core checks built and proven with breaks (recommended; the usual level).
#   full     every check for the stage, including the slow ones (sustained memory runs, load tests, device timings).
LEVELS = ("light", "standard", "full")
FEATURES = ("accounts", "payments", "email", "sms", "uploads", "ai", "url-fetch", "sync", "user-content", "webhooks", "sensitive-data")
DEFAULT_LEVEL = "standard"   # for new baselines
LEGACY_LEVEL = "full"        # baselines written before levels existed were full


def level_scope(level: str):
    """(core_only, can_pass_gate) for a level."""
    return {"light": (True, False), "standard": (True, True)}.get(level, (False, True))


STATUSES = {"pass", "open", "regressed", "stale", "n/a", "accepted-risk"}
PROOFS = {"test", "script", "ci", "manual", "policy"}
RUNNABLE = {"test", "script", "ci"}
PARTS = {"any", "web", "api", "desktop", "mobile", "local"}
DEFAULT_MANUAL_EXPIRY_DAYS = 180
MAX_MANUAL_EXPIRY_DAYS = 365   # a baseline may shorten the default or stretch it to a year, never switch expiry off
PROOFS_FILE = ".bedrock/proofs.json"

# Lint rules added with checklist 2026.11.30.1 are errors for a baseline on that checklist or newer and warnings for an
# older one, so no existing baseline turns red before it has been moved up (init_baseline.py --upgrade).
STRICT_SINCE = "2026.11.30.1"

# Who signed it: a name that is plainly a coding agent or a model. An agent may record a review it did, never a check
# that needs the owner's judgement or authority (the "Owner checks:" line in checklist.md), and never an accepted risk.
# This stops an honest agent signing out of habit. It can't stop one that writes someone else's name: the owner reading
# the pull request is the backstop for that.
_AGENT_NAME = re.compile(r"(claude|codex|copilot|cursor|gemini|chatgpt|gpt|devin|aider|opus|sonnet|haiku|fable|grok|"
                         r"llama|mistral|deepseek|qwen|agent|subagent|assistant|ai|llm|model|bot|session)", re.I)
# The signer is the words after "by", up to the first punctuation or joining word: "by Sam with Claude" is signed by
# Sam, "by claude-opus-5 (read the settings)" by a model.
_SIGNER = re.compile(r"\bby\s+(?=([^,;:()\[\]\n]*))", re.I)
_SIGNER_ENDS = re.compile(r"\s+(?:by|with|on|from|using|via|after|and|in|at|per|who|then|for|to)\b.*|\.(?:\s.*|$)", re.I | re.S)
_NOT_A_SIGNER = {"hand", "eye", "default", "design", "name", "mistake", "itself", "then"}   # "checked by hand by the agent"


def signed_by_agent(text: str) -> bool:
    """True when the first 'by <who>' in the text names an agent or a model. Only the first counts: it is the signer;
    'by the owner, on notes by the agent' is signed by the owner. A name counts however it is written: 'Claude',
    'claude-opus-5', 'GitHub Copilot', 'the review subagent'."""
    for m in _SIGNER.finditer(text or ""):
        who = _SIGNER_ENDS.sub("", m[1]).split()[:5]
        if not who or who[0].lower() in _NOT_A_SIGNER:
            continue   # 'by hand' says how, not who: the signer is the next one
        return any(_AGENT_NAME.fullmatch(piece) for word in who for piece in re.split(r"[^A-Za-z]+", word) if piece)
    return False


# A feature tag added to detection later than a baseline was written: lint warns about it on that baseline instead of
# failing it, until the baseline is moved up to the checklist that introduced the tag.
FEATURE_SINCE = {"sms": "2026.11.30.1"}


def ver_key(v: str):
    """A checklist version (2026.11.30.1) as a tuple of numbers, so 2026.11.9 sorts before 2026.11.10."""
    return tuple(int(x) for x in re.findall(r"\d+", v or "")) or (0,)


def ver_date(v: str):
    """The day a checklist version was cut: its first three numbers."""
    k = ver_key(v)
    try:
        return _dt.date(k[0], k[1], k[2]) if len(k) >= 3 else None
    except ValueError:
        return None


_TEST_RUNNER = re.compile(
    # A runner's name ends where the word ends, so `pytest; echo`, `(pytest)` and `sh -c "npm test"` are runs, while
    # jest.config.js, vitest-setup.ts and a package script called test:secrets are other names.
    r"(?:^|[\s;&|(\"'`])(?:"
    r"(?:node|tsx)\s+(?:\S+\s+)*--test\b"
    r"|(?:python[\d.]*|py)\s+(?:-\S+\s+)*-m\s+(?:unittest|pytest)\b"
    r"|coverage\s+run\s+(?:\S+\s+)*-m\s+(?:unittest|pytest)\b"
    r"|(?:npx\s+|pnpm\s+(?:exec\s+|dlx\s+)?|yarn\s+|bunx\s+)?(?:vitest|jest|mocha|ava|pytest|tox|nox|rspec|phpunit|ctest)(?![\w.:/\\-])"
    r"|(?:npx\s+)?playwright\s+test(?![\w.:/\\-])"
    r"|(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?test(?![\w:.-])"
    r"|npm\s+t(?:st)?(?![\w:.-])"
    r"|(?:deno|bun|go|cargo|dotnet|swift|flutter|dart|mix|mvn|make|rake)\s+test(?![\w.:/\\-])"
    r"|(?:\./)?gradlew?(?:\.bat)?\s+(?:\S+\s+)*test(?![\w.:/\\-])"
    r"|php\s+artisan\s+test(?![\w.:/\\-])|xcodebuild\s+(?:\S+\s+)*test(?![\w.:/\\-]))", re.I)
# A file that is itself a test (node:test and unittest run when the file is run): a.test.mjs, test_x.py, x_test.go.
# A scanner kept in a tests folder under another name (tests/secret-scan.mjs) is not one.
_TEST_FILE = re.compile(r"(?:^|[\s/\\\"'])(?:test_[\w.-]+\.py|[\w.-]+_test\.(?:py|go|rb|dart)|[\w.-]+\.(?:test|spec)\.[cm]?[jt]sx?)"
                        r"(?=[\s\"':]|$)", re.I)


def is_test_runner(cmd: str) -> bool:
    """True when a command starts a test runner or runs a test file. Such a proof is judged as a test whatever its row
    says: the break has to make an assertion fail, and its files may not detect edits. Labelling the row 'script'
    can't skip that."""
    return bool(_TEST_RUNNER.search(cmd or "") or _TEST_FILE.search(cmd or ""))

# ---------- dates ----------

def today() -> _dt.date:
    return _dt.date.today()


def parse_date(s: str):
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", s or "")
    if not m:
        return None
    try:
        return _dt.date(int(m[1]), int(m[2]), int(m[3]))
    except ValueError:
        return None


# ---------- markdown tables ----------

def split_row(line: str):
    """Split a markdown table row on pipes that are not escaped (\\|) and not inside `code spans`."""
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    cells, cur, in_code, i = [], [], False, 0
    while i < len(s):
        ch = s[i]
        if ch == "\\" and i + 1 < len(s) and s[i + 1] == "|":
            cur.append("|")
            i += 2
            continue
        if ch == "`":
            in_code = not in_code
        if ch == "|" and not in_code:
            cells.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
        i += 1
    cells.append("".join(cur).strip())
    return cells


def _table_rows(text: str, first_header: str):
    """Yield dict rows of every markdown table whose first header cell equals first_header (case-insensitive)."""
    headers = None
    for line in text.splitlines():
        s = line.strip()
        if not s.startswith("|"):
            if headers is not None and s:
                headers = None
            continue
        cells = split_row(s)
        if headers is None:
            if cells and cells[0].lower() == first_header.lower():
                headers = [c.lower() for c in cells]
            continue
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
            continue
        yield {h: (cells[i] if i < len(cells) else "") for i, h in enumerate(headers)}


def split_set(cell: str) -> set:
    return {p.strip().lower() for p in re.split(r"[,/ ]+", (cell or "").replace("|", ",")) if p.strip()}


def load_checklist(path: Path = CHECKLIST):
    text = path.read_text(encoding="utf-8")
    m = re.search(r"Checklist version:\s*([0-9.]+)", text)
    version = m[1] if m else "0"
    mc = re.search(r"^Core checks:\s*(.+)$", text, re.M)
    core = {x.strip() for x in mc[1].split(",")} if mc else set()
    ms = re.search(r"^Slow checks:\s*(.+)$", text, re.M)
    slow = {x.strip() for x in ms[1].split(",")} if ms else set()
    mo = re.search(r"^Owner checks:\s*(.+)$", text, re.M)
    owner = {x.strip() for x in mo[1].split(",")} if mo else set()
    revised = {}   # ID -> (version, what got stricter): the latest tightening of a check that already existed
    for r in _table_rows(text, "revised in"):
        cid, v = r.get("id", "").strip("` "), r.get("revised in", "").strip()
        if cid and v and (cid not in revised or ver_key(v) > ver_key(revised[cid][0])):
            revised[cid] = (v, r.get("what got stricter", "").strip())
    checks = {}
    for r in _table_rows(text, "id"):
        cid = r.get("id", "").strip("` ")
        if not cid or cid.lower() == "id" or "stage" not in r:  # the Retired table has no Stage column
            continue
        checks[cid] = {
            "id": cid,
            "stage": int(re.sub(r"\D", "", r.get("stage", "0")) or 0),
            "parts": split_set(r.get("parts", "any")) or {"any"},
            "features": split_set(r.get("features", "")) - {"-", "any"},
            "proof": split_set(r.get("proof", "")),
            "since": r.get("since", "").strip(),
            "core": cid in core,
            "slow": cid in slow,
            "owner": cid in owner,
            "revised": revised.get(cid, ("", ""))[0],
            "revised_why": revised.get(cid, ("", ""))[1],
            "check": r.get("check", ""),
        }
    return version, checks


def parse_baseline_text(text: str, default_name: str):
    text = (text or "").lstrip("\ufeff")
    def field(name):
        m = re.search(rf"^{name}:[ \t]*(.*)$", text, re.M | re.I)
        return m[1].strip() if m else ""

    rows = []
    for r in _table_rows(text, "id"):
        cid = r.get("id", "").strip("` ")
        if not cid:
            continue
        rows.append({
            "id": cid,
            "part": (r.get("part", "any").strip().lower() or "any"),
            "status": r.get("status", "").strip().lower(),
            "proof": r.get("proof", "").strip().lower(),
            "evidence": r.get("evidence", "").strip(),
            "break": r.get("break", "").strip().strip("`"),
            "checked": r.get("checked", "").strip(),
            "notes": r.get("notes", "").strip(),
        })
    stage_txt = field("Stage")
    expiry = field("Manual expiry days")
    return {
        "app": field("App") or default_name,
        "stage": int(re.sub(r"\D", "", stage_txt)[:1] or 0) if stage_txt else 0,
        "parts": split_set(field("Parts")) or {"any"},
        "features": split_set(field("Features")) - {"none", "-"},
        "checklist_version": field("Checklist version"),
        "level": (field("Level").lower().split() or [""])[0],
        "gate_answer": field("Gate answer").lower(),
        "next_ask_after": parse_date(field("Next ask after")),
        "stage_override": field("Stage override"),
        "parts_override": field("Parts override"),
        "features_override": field("Features override"),
        "manual_expiry_days": int(expiry) if expiry.isdigit() else DEFAULT_MANUAL_EXPIRY_DAYS,
        "rows": rows,
    }


def _extra_rows(root: Path, name: str):
    """Rows from .bedrock/baseline.d/*.md: teams can keep one small file per area to avoid merge conflicts."""
    d = Path(root) / ".bedrock" / "baseline.d"
    rows = []
    if d.is_dir():
        for f in sorted(d.glob("*.md")):
            part = parse_baseline_text(f.read_text(encoding="utf-8"), name)
            for r in part["rows"]:
                r["source"] = f".bedrock/baseline.d/{f.name}"
            rows += part["rows"]
    return rows


def load_baseline(repo: Path):
    p = Path(repo) / "BASELINE.md"
    if not p.exists():
        return None
    b = parse_baseline_text(p.read_text(encoding="utf-8"), Path(repo).name)
    b["rows"] += _extra_rows(repo, b["app"])
    b["path"] = p
    return settle_level(b)


_NOT_A_TEST = re.compile(r"^\s*((npm\s+(ci|install|i)|yarn\s+install|pnpm\s+(i|install)|bun\s+install|(python\s+-m\s+)?pip\s+install|"
                         r"uv\s+(sync|pip\s+install)|poetry\s+install|bundle\s+install|npm\s+run\s+build|go\s+build|cargo\s+build)"
                         r"(\s.*)?|yarn)\s*$", re.I)


def test_commands(evidence: str) -> list:
    """Every `backticked` command in Evidence that can show a protection holds (install and build steps can't)."""
    return [c.strip() for c in re.findall(r"`([^`]+)`", evidence or "") if c.strip() and not _NOT_A_TEST.match(c)]


def command_of(evidence: str) -> str:
    """The runnable command is the first `backticked` span in the Evidence cell."""
    m = re.search(r"`([^`]+)`", evidence or "")
    return m[1].strip() if m else ""


def required_ids(checks: dict, stage: int, parts: set, features: set | None = None, core_only=False):
    features = features or set()
    out = []
    for c in checks.values():
        if core_only and not c.get("core"):
            continue
        if c["stage"] > stage:
            continue
        if c["features"] and not (c["features"] & features):
            continue  # feature-specific (payments, ai, email...) and the app doesn't have it
        if "any" in c["parts"] or "any" in parts or (c["parts"] & parts):
            out.append(c["id"])
    return out


def sha256_file(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def sha256_text(p: Path) -> str:
    """Hash with line endings normalised, so git's CRLF/LF conversion on Windows doesn't look like an edit."""
    return hashlib.sha256(Path(p).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


# ---------- what a sweep refuses to run ----------
# A speed bump, not a sandbox: proofs are arbitrary code. The stronger protections are in run_command: a throwaway
# clone with no remote, git transports switched off, an empty home folder (no credential files) and no secrets in env.

_DANGER = [
    (r"^wrangler$", r"^(deploy|publish|rollback|delete)\b|^versions\s+(upload|deploy)|^secret\s+(put|delete|bulk)|^(d1|kv|r2)\b.*(--remote\b|\b(delete|execute|migrations\s+apply)\b(?!.*--local))"),
    (r"^git$", r"(^|\s)(push|reset|clean|checkout|switch|restore|stash|rebase|remote|filter-branch|update-ref|gc|send-email)\b"),
    (r"^(npm|pnpm|yarn|bun)$", r"^(publish|unpublish|deprecate|owner|dist-tag|login|adduser|token)\b|^(run|run-script)\s+(deploy|release|publish|ship)(\s|$)|^exec\s+\S*(wrangler|vercel|netlify|firebase|twine)"),
    (r"^(rm|rmdir|rd|remove-item|ri)$", r"(^|\s)(-[a-z]*r[a-z]*|--recursive|/s|-recurse)\b"),
    (r"^(del|erase)$", r"(^|\s)/s\b"),
    (r"^(shred|format|mkfs\S*|diskpart|dd)$", r".*"),
    (r"^(terraform|tofu|pulumi|cdk|serverless|sls|sam)$", r"^(apply|destroy|deploy|up|import)\b"),
    (r"^(kubectl|helm|oc)$", r"^(apply|delete|create|replace|patch|scale|rollout|install|upgrade|uninstall)\b"),
    (r"^(docker|podman)$", r"^(push|login|system\s+prune|volume\s+rm|rm|rmi)\b"),
    (r"^gh$", r"^(release|repo\s+(delete|create|edit|rename|archive)|pr\s+(merge|close)|secret|variable|auth)\b|^api\b.*(-X\s*|--method\s+)(POST|PUT|PATCH|DELETE)"),
    (r"^(twine|flit|poetry|hatch|maturin)$", r"^(upload|publish)\b"),
    (r"^(vercel|netlify|firebase|fly|flyctl|heroku|railway|amplify|surge)$", r".*"),
    (r"^(aws|gcloud|az|doctl|gsutil|s3cmd|rclone)$", r".*"),
    (r"^curl$", r"(-X\s*(POST|PUT|PATCH|DELETE)\b|--request\s+(POST|PUT|PATCH|DELETE)\b|(^|\s)(-d|--data\S*|-F|--form)\s)"),
    (r"^(ssh|scp|sftp|rsync)$", r".*"),
    (r"^make$", r"(^|\s)(deploy|release|publish|ship|upload)\b"),
    (r"^(shutdown|reboot|reg|setx|schtasks|sc|bcdedit|netsh)$", r".*"),
]
# Phrases refused wherever they appear (inside sh -c, node -e, python -c, scripts named on the line)
_PHRASES = re.compile(
    r"\bgit\b[^\n]*\bpush\b|\bwrangler\b[^\n]*\b(deploy|publish|versions\s+upload|secret\s+(put|delete))\b|"
    r"\btwine\b[^\n]*\bupload\b|\bnpm\s+publish\b|\bvercel\b[^\n]*(--prod|\bdeploy\b)|\bnetlify\s+deploy\b|"
    r"\b(terraform|tofu)\s+(apply|destroy)\b|\bkubectl\s+(apply|delete)\b|\bdocker\s+push\b|"
    r"(^|[\s/\\])(deploy|release|publish)\.(sh|ps1|bat|cmd|py|js|mjs)\b|"
    r"(^|[\s/\\])(deploy|release|publish|upload)[\w-]*\.(sh|ps1|bat|cmd|py|js|mjs|cjs|ts)\b|"
    r"Win32_Process|Invoke-(Cim|Wmi)Method|\bwmic\b|Register-ScheduledTask|Start-ScheduledTask|\bschtasks\b|"
    r"-Method\s+(POST|PUT|PATCH|DELETE)\b|urlopen\([^)]*data=|requests\.(post|put|patch|delete)\(|"
    r"shutil\.rmtree|os\.remove(dirs)?\(|fs\.(rm|rmdir)Sync?\([^)]*recursive|Remove-Item\b[^\n]*-Recurse", re.I)
_SEGMENT_SPLIT = re.compile(r"&&|\|\||;|\||\n|&")
_WRAPPERS = re.compile(r"^(sudo|env|time|nice|nohup|call|exec)\s+", re.I)


def _program_and_rest(segment: str):
    seg = segment.strip()
    seg = re.sub(r"^(\w+=\S*\s+)+", "", seg)  # FOO=bar cmd
    while _WRAPPERS.match(seg):
        seg = _WRAPPERS.sub("", seg, count=1)
    try:
        parts = shlex.split(seg, posix=(os.name != "nt"))
    except ValueError:
        parts = seg.split()
    if not parts:
        return "", "", []
    prog = re.sub(r"\.(exe|cmd|bat|ps1)$", "", Path(parts[0].strip("\"'")).name.lower())
    rest = parts[1:]
    if prog == "git":  # skip global options such as -C <dir>, -c k=v
        while rest and rest[0].startswith("-"):
            rest = rest[2:] if rest[0] in ("-C", "-c", "--git-dir", "--work-tree", "--namespace") else rest[1:]
    if prog in ("npx", "pnpx", "bunx", "uvx") and rest:
        rest = [r for r in rest if not r.startswith("-")] or rest
        prog, rest = re.sub(r"@.*$", "", Path(rest[0]).name.lower()), rest[1:]
    elif prog in ("pipx",) and rest[:1] == ["run"] and len(rest) > 1:
        prog, rest = rest[1].lower(), rest[2:]
    elif prog in ("python", "python3", "py") and len(rest) >= 2 and rest[0] == "-m":
        prog, rest = rest[1].lower(), rest[2:]
    elif prog in ("pnpm", "yarn") and rest[:1] == ["dlx"] and len(rest) > 1:
        prog, rest = Path(rest[1]).name.lower(), rest[2:]
    return prog, " ".join(rest), parts


def refused(cmd: str, _depth=0):
    """Return a reason if the command looks like a deploy, push, publish, live change or destructive delete."""
    if not cmd:
        return None
    m = _PHRASES.search(cmd)
    if m:
        return f"contains '{m[0][:40]}', which looks like a deploy, push, publish or delete"
    for seg in _SEGMENT_SPLIT.split(cmd):
        prog, rest, parts = _program_and_rest(seg)
        if not prog:
            continue
        # look inside shell wrappers: sh -c "...", bash -c, cmd /c, powershell -c, node -e, python -c
        if _depth < 3 and prog in ("sh", "bash", "zsh", "dash", "cmd", "powershell", "pwsh", "node", "python", "python3", "py", "deno", "bun", "ruby", "perl"):
            for i, a in enumerate(parts[1:], 1):
                if a.lower() in ("-c", "/c", "/k", "-command", "-e", "--eval", "-p") and i + 1 < len(parts):
                    inner = refused(" ".join(x.strip("\"'") for x in parts[i + 1:]), _depth + 1)
                    if inner:
                        return inner
        for prog_rx, rest_rx in _DANGER:
            if re.match(prog_rx, prog, re.I) and re.search(rest_rx, rest, re.I):
                return f"'{prog} {rest[:40]}' looks like a deploy, push, publish, live change or delete"
    return None


# ---------- a scrubbed environment ----------
_ENV_KEEP = {"PATH", "PATHEXT", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PROGRAMDATA", "PROGRAMFILES",
             "PROGRAMFILES(X86)", "COMMONPROGRAMFILES", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE",
             "PROCESSOR_IDENTIFIER", "OS", "LANG", "LC_ALL", "LC_CTYPE", "TZ", "TERM", "SHELL",
             "PYTHONIOENCODING", "PYTHONUTF8", "NODE_ENV",
             # version managers resolve tools through these (they point at tool folders, not credentials)
             "PYENV_ROOT", "PYENV_VERSION", "ASDF_DIR", "ASDF_DATA_DIR", "VOLTA_HOME", "NVM_DIR", "NVM_BIN", "FNM_DIR",
             "FNM_MULTISHELL_PATH", "RBENV_ROOT", "GOROOT", "GOPATH", "GOMODCACHE", "CARGO_HOME", "RUSTUP_HOME",
             "JAVA_HOME", "ANDROID_HOME", "ANDROID_SDK_ROOT", "DOTNET_ROOT", "PNPM_HOME", "BUN_INSTALL", "DENO_DIR"}


def scrubbed_env(home: Path, extra_keep=()):
    """No secrets in variables, and an empty home folder so credential files (git, gh, cloud CLIs, npm) can't be read.
    Git network and local-path transports are switched off, so nothing can be pushed anywhere."""
    keep = _ENV_KEEP | {k.upper() for k in extra_keep}
    env = {k: v for k, v in os.environ.items() if k.upper() in keep}
    home = Path(home)
    for sub in ("AppData/Roaming", "AppData/Local", ".config", "tmp"):
        (home / sub).mkdir(parents=True, exist_ok=True)
    gitcfg = home / ".gitconfig"
    gitcfg.write_text("", encoding="utf-8")
    env.update({
        "HOME": str(home), "USERPROFILE": str(home), "APPDATA": str(home / "AppData/Roaming"),
        "LOCALAPPDATA": str(home / "AppData/Local"), "XDG_CONFIG_HOME": str(home / ".config"),
        "TEMP": str(home / "tmp"), "TMP": str(home / "tmp"), "TMPDIR": str(home / "tmp"),
        "CI": "1", "BEDROCK": "1", "NO_COLOR": "1", "PYTHONDONTWRITEBYTECODE": "1",
        "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": str(gitcfg),
        "GIT_CONFIG_COUNT": "3", "GIT_CONFIG_KEY_0": "protocol.allow", "GIT_CONFIG_VALUE_0": "never",
        "GIT_CONFIG_KEY_1": "protocol.file.allow", "GIT_CONFIG_VALUE_1": "never",
        "GIT_CONFIG_KEY_2": "credential.helper", "GIT_CONFIG_VALUE_2": "",
        "GIT_ASKPASS": "", "SSH_ASKPASS": "", "GCM_INTERACTIVE": "never",
    })
    return env


# ---------- running commands safely ----------

def _win_handle_types(k):
    """Give Win32 calls that return HANDLEs a pointer-sized return type (the default int truncates them on 64-bit)."""
    for name in ("CreateJobObjectW", "OpenProcess", "CreateToolhelp32Snapshot", "OpenThread"):
        getattr(k, name).restype = ctypes.c_void_p
    k.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    k.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    k.ResumeThread.argtypes = [ctypes.c_void_p]
    k.Thread32First.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    k.Thread32Next.argtypes = [ctypes.c_void_p, ctypes.c_void_p]


class _WinJob:
    """A Windows Job Object that kills every process in it when closed, so no server or browser outlives a command."""

    def __init__(self):
        k = ctypes.windll.kernel32
        _win_handle_types(k)
        self.k = k
        self.h = k.CreateJobObjectW(None, None)

        class IO(ctypes.Structure):
            _fields_ = [(n, ctypes.c_ulonglong) for n in ("a", "b", "c", "d", "e", "f")]

        class BASIC(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_longlong), ("PerJobUserTimeLimit", ctypes.c_longlong),
                        ("LimitFlags", ctypes.c_uint32), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", ctypes.c_uint32),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", ctypes.c_uint32), ("SchedulingClass", ctypes.c_uint32)]

        class EXT(ctypes.Structure):
            _fields_ = [("Basic", BASIC), ("Io", IO), ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                        ("PeakJobMemoryUsed", ctypes.c_size_t)]

        info = EXT()
        info.Basic.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        k.SetInformationJobObject(self.h, 9, ctypes.byref(info), ctypes.sizeof(info))

    def add(self, pid: int):
        h = self.k.OpenProcess(0x1F0FFF, False, pid)
        if h:
            self.k.AssignProcessToJobObject(self.h, h)
            self.k.CloseHandle(h)

    def close(self):
        if self.h:
            self.k.CloseHandle(self.h)
            self.h = None


def _win_resume(pid: int):
    k = ctypes.windll.kernel32
    _win_handle_types(k)

    class TE(ctypes.Structure):
        _fields_ = [("dwSize", ctypes.c_uint32), ("cntUsage", ctypes.c_uint32), ("th32ThreadID", ctypes.c_uint32),
                    ("th32OwnerProcessID", ctypes.c_uint32), ("tpBasePri", ctypes.c_long), ("tpDeltaPri", ctypes.c_long),
                    ("dwFlags", ctypes.c_uint32)]

    snap = k.CreateToolhelp32Snapshot(0x4, 0)
    te = TE()
    te.dwSize = ctypes.sizeof(TE)
    ok = k.Thread32First(snap, ctypes.byref(te))
    while ok:
        if te.th32OwnerProcessID == pid:
            h = k.OpenThread(0x0002, False, te.th32ThreadID)
            if h:
                k.ResumeThread(h)
                k.CloseHandle(h)
        ok = k.Thread32Next(snap, ctypes.byref(te))
    k.CloseHandle(snap)


def _win_processes():
    """{pid: (parent_pid, exe_name)} for every process (Windows only)."""
    k = ctypes.windll.kernel32
    _win_handle_types(k)
    k.Process32FirstW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    k.Process32NextW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]

    class PE(ctypes.Structure):
        _fields_ = [("dwSize", ctypes.c_uint32), ("cntUsage", ctypes.c_uint32), ("th32ProcessID", ctypes.c_uint32),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", ctypes.c_uint32), ("cntThreads", ctypes.c_uint32),
                    ("th32ParentProcessID", ctypes.c_uint32), ("pcPriClassBase", ctypes.c_long), ("dwFlags", ctypes.c_uint32),
                    ("szExeFile", ctypes.c_wchar * 260)]

    snap = k.CreateToolhelp32Snapshot(0x2, 0)
    pe = PE()
    pe.dwSize = ctypes.sizeof(PE)
    out = {}
    ok = k.Process32FirstW(snap, ctypes.byref(pe))
    while ok:
        out[pe.th32ProcessID] = (pe.th32ParentProcessID, pe.szExeFile.lower())
        ok = k.Process32NextW(snap, ctypes.byref(pe))
    k.CloseHandle(snap)
    return out


_LAUNCHERS = {"wmiprvse.exe", "taskeng.exe", "taskhostw.exe"}


def _escaped(before: dict, after: dict):
    """New processes started on the proof's behalf by a system launcher (WMI, Task Scheduler), so outside the job."""
    names = {pid: v[1] for pid, v in after.items()}
    return [pid for pid, (ppid, exe) in after.items() if pid not in before and names.get(ppid) in _LAUNCHERS
            and exe not in ("conhost.exe", "wmiprvse.exe")]


def run_command(cmd: str, cwd: Path, timeout: int = 600, env=None):
    """Run one shell command with a timeout and a scrubbed environment; afterwards end its whole process tree."""
    why = refused(cmd)
    if why:
        return {"cmd": cmd, "result": "refused", "exit": None, "seconds": 0, "detail": why}
    # Windows' bare "python"/"py" shortcuts can launch the interpreter outside the job; use a real one.
    m = re.match(r"\s*(python3?|py)(\.exe)?\s", cmd)
    if m:
        venv = Path(cwd) / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        named = os.environ.get("BEDROCK_PYTHON")
        real = (venv if venv.exists() else Path(named) if named and Path(named).is_file()
                else (Path(sys.executable) if os.name == "nt" else None))
        if real:
            cmd = f'"{real}" ' + cmd[m.end():]
    start = time.time()
    tmp_base = os.environ.get("BEDROCK_TMP")
    if tmp_base:
        Path(tmp_base).mkdir(parents=True, exist_ok=True)
    home = Path(tempfile.mkdtemp(prefix="bedrock-home-", dir=tmp_base or None))
    log = tempfile.TemporaryFile()  # a file, not a pipe: a leftover child holding a pipe would block the wait
    kw = {"cwd": str(cwd), "shell": True, "stdout": log, "stderr": subprocess.STDOUT, "stdin": subprocess.DEVNULL,
          "env": env if env is not None else scrubbed_env(home)}
    job = None
    if os.name == "nt":
        kw["creationflags"] = 0x00000200 | 0x00000004  # CREATE_NEW_PROCESS_GROUP | CREATE_SUSPENDED
    else:
        kw["start_new_session"] = True
    before = _win_processes() if os.name == "nt" else {}
    p = subprocess.Popen(cmd, **kw)
    if os.name == "nt":
        try:
            job = _WinJob()
            job.add(p.pid)
        finally:
            _win_resume(p.pid)
    try:
        p.wait(timeout=timeout)
        result, code = ("pass" if p.returncode == 0 else "fail"), p.returncode
    except subprocess.TimeoutExpired:
        result, code = "timeout", None
    finally:
        if job:
            job.close()
        else:
            try:
                os.killpg(p.pid, 9)
            except Exception:
                pass
        try:
            p.kill()
        except Exception:
            pass
    escaped = []
    if os.name == "nt":
        time.sleep(0.5)
        escaped = _escaped(before, _win_processes())
        for pid in escaped:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True)
    log.seek(0)
    out = log.read()
    log.close()
    shutil.rmtree(home, ignore_errors=True)
    if escaped:
        result = "escaped"
    text = (out or b"").decode("utf-8", "replace").strip()
    if result == "pass" and ran_no_tests(text):
        result = "no-tests"  # exited 0 but ran nothing: a renamed or deselected test
    first_err = next((l.strip() for l in text.splitlines()
                      if re.search(r"\b(Error|ERR_|Exception|Cannot find|not found|No module named)\b", l)), "")
    detail = "\n".join(text.splitlines()[-15:])
    if first_err and first_err not in detail:
        detail = f"first error: {first_err}\n...\n{detail}"
    return {"cmd": cmd, "result": result, "exit": code, "seconds": round(time.time() - start, 1),
            "detail": detail, "output": text[-20000:]}


# A failure that only means "the code didn't load" doesn't prove a check.
_BROKEN_BUILD = re.compile(
    r"ModuleNotFoundError|ImportError|SyntaxError|IndentationError|can't open file|No such file or directory|"
    r"Cannot find module|ERR_MODULE_NOT_FOUND|SyntaxError: |is not recognized as an internal or external command|"
    r"command not found|collected 0 items|no tests ran|No test files found|Error: Cannot find", re.I)


# A failure counts as a test failing only when the runner reports an assertion, not an error or crash.
_ASSERTION = re.compile(
    r"AssertionError|ERR_ASSERTION|assertion failed|FAILED \(failures=\d|^E\s+assert\b|^E\s+Assertion|"
    r"expect\(.*\)\.(to|not)|Expected:|Received:|^\s*--- FAIL:.*(?<!panic)|\bassert_eq!|assertEquals|"
    r"Failure/Error:|AssertionFailedError", re.I | re.M)
_CRASH = re.compile(r"Traceback \(most recent call last\)(?![\s\S]*AssertionError)|FAILED \(errors=\d|panic:|"
                    r"\b(TypeError|ReferenceError|RangeError|NullPointerException|ZeroDivisionError|KeyError|RuntimeError)\b")
# Runners that ran nothing: a silent green.
_ZERO_TESTS = re.compile(r"\bRan 0 tests\b|collected 0 items|no tests ran|^# tests 0\b|^\u2139 tests 0\b|\btests 0\b|"
                         r"No tests found|0 passing\b|Tests:\s+0 total|testing: warning: no tests to run|\b0 examples\b", re.I | re.M)


def ran_no_tests(output: str) -> bool:
    return bool(_ZERO_TESTS.search(output or ""))


def new_lines(clean: str, broken: str):
    seen = set((clean or "").splitlines())
    return [l for l in (broken or "").splitlines() if l not in seen]


def broken_build(output: str, clean: str = "") -> bool:
    """The failure only shows the code stopped loading (judged on output that is new compared with the clean run)."""
    return bool(_BROKEN_BUILD.search("\n".join(new_lines(clean, output))))


def _testy(path: str) -> bool:
    return bool(_TESTY.search(path.replace("\\", "/")))


def asserted_failure(output: str, clean: str = "", proof: str = "test") -> bool:
    """The failure is an assertion raised in a test file, not an error, crash or printed text.
    Python and JavaScript failures are judged by where the AssertionError was raised (the last frame must be in a test
    file); other runners by their failure summaries. A script proof can print BEDROCK-FAIL instead."""
    new_l = new_lines(clean, output)
    new = "\n".join(new_l)
    if proof == "script" and "BEDROCK-FAIL" in new:
        return True
    if "Traceback (most recent call last)" in new or re.search(r"^E\s+", new, re.M):  # Python
        last_file = None
        for line in new_l:
            m = re.match(r'\s*File "(.+?)", line \d+', line)
            if m:
                last_file = m[1]
            mp = re.match(r"^(\S+?):\d+: (AssertionError|Failed)", line)  # pytest's short location line
            if mp and _testy(mp[1]):
                return True
            if re.match(r"\s*AssertionError\b", line) and last_file and _testy(last_file):
                return True
        return False
    if re.search(r"AssertionError|ERR_ASSERTION", new):  # Node, Deno, Bun, Jest
        lines = new_l
        for i, line in enumerate(lines):
            if re.search(r"AssertionError|ERR_ASSERTION", line):
                for nxt in lines[i + 1:i + 25]:
                    m = re.search(r"at .*?\(?((?:[A-Za-z]:)?[^():]+):\d+:\d+\)?", nxt)
                    if m and "node:" not in nxt and "node_modules" not in nxt:
                        if _testy(m[1]):
                            return True
                        break
        return False
    return bool(_ASSERTION.search(new.replace("BEDROCK-FAIL", "")))


# ---------- throwaway copies of a repo ----------

def app_python(repo):
    """The interpreter a repo's tests need: its own .venv, or (for a git worktree) the main checkout's .venv. None if
    neither exists. Set BEDROCK_PYTHON yourself to override (bedrock.local.json apps can name "python")."""
    rel = "Scripts/python.exe" if os.name == "nt" else "bin/python"
    for base in (Path(repo), Path(git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir") or ".").parent):
        for d in (".venv", "venv"):
            if (base / d / rel).is_file():
                return str(base / d / rel)
    return None


def use_app_python(repo):
    if not os.environ.get("BEDROCK_PYTHON"):
        py = app_python(repo)
        if py:
            os.environ["BEDROCK_PYTHON"] = py
    return os.environ.get("BEDROCK_PYTHON")


def git(repo, *args):
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.stdout.strip() if r.returncode == 0 else ""


def app_name(repo) -> str:
    """The app's name: the origin remote's repo name, else the main checkout's folder (a worktree's own folder name is
    usually a branch or task name), else this folder."""
    repo = Path(repo)
    url = git(repo, "remote", "get-url", "origin")
    if url:
        name = re.split(r"[/:\\]", url.rstrip("/"))[-1]
        name = name[:-4] if name.endswith(".git") else name
        if name:
            return name
    common = git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if common and Path(common).name == ".git":
        return Path(common).parent.name
    return repo.resolve().name


def is_ancestor(repo, sha: str, ref: str = "HEAD") -> bool:
    if not sha or not re.fullmatch(r"[0-9a-f]{7,40}", sha):
        return False
    r = subprocess.run(["git", "-C", str(repo), "merge-base", "--is-ancestor", sha, ref], capture_output=True)
    return r.returncode == 0


def default_branch(repo: Path) -> str:
    head = git(repo, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    if head:
        return head.split("/", 1)[-1]
    for b in ("main", "master"):
        if git(repo, "rev-parse", "--verify", "--quiet", b):
            return b
    return git(repo, "rev-parse", "--abbrev-ref", "HEAD") or "main"


class Scratch:
    """A throwaway copy of the repo at a git ref (default: HEAD, the branch being worked on).
    - git repos: a local clone, checked out detached at the ref, with its remote removed (nothing can be pushed back);
    - folders without git: a copy of the folder as it is.
    Dependency folders are COPIED in (writes can't reach the originals). Removed on exit."""

    DEPS = ("node_modules", ".venv", "venv")
    HEAVY = {"node_modules", ".venv", "venv", ".git", "__pycache__", "dist", "build", ".wrangler", ".next", "coverage"}

    def __init__(self, repo: Path, ref: str = "HEAD", copy_deps: bool = True):
        self.repo = Path(repo)
        self.ref = ref
        self.copy_deps = copy_deps
        base = os.environ.get("BEDROCK_TMP")
        if base:
            Path(base).mkdir(parents=True, exist_ok=True)
        self.dir = Path(tempfile.mkdtemp(prefix="bedrock-", dir=base or None))
        self.path = self.dir / "w"
        self.links = []

    def __enter__(self):
        self.meta_files, self.tracked_meta, self.meta_links = {}, set(), set()
        if (self.repo / ".git").exists():
            sha = git(self.repo, "rev-parse", "--verify", f"{self.ref}^{{commit}}")
            if not sha:
                raise RuntimeError(f"ref '{self.ref}' not found")
            self.sha = sha
            # bedrock's own files come straight from git objects (exact bytes; symlinks refused), never from a checkout
            listing = subprocess.run(["git", "-C", str(self.repo), "ls-tree", "-r", "-z", sha, "--", ".bedrock"],
                                     capture_output=True).stdout.decode("utf-8", "replace")
            for entry in filter(None, listing.split("\0")):
                meta, _, rel = entry.partition("\t")
                mode, kind, obj = meta.split()
                if kind != "blob":
                    continue
                if mode == "120000":
                    self.meta_links.add(rel)
                    continue
                self.tracked_meta.add(rel)
                self.meta_files[rel] = subprocess.run(["git", "-C", str(self.repo), "cat-file", "blob", obj],
                                                      capture_output=True).stdout
            # the copy is a snapshot of the commit WITHOUT .bedrock and WITHOUT the repo's history: no git objects
            # hold the break patches, nothing points back at the real repo, and a fresh one-commit repo lets
            # tests that need git still work
            self.path.mkdir(parents=True)
            self._extract_archive(sha)
            run = lambda *a: subprocess.run(["git", "-C", str(self.path), "-c", "user.name=bedrock", "-c",  # noqa: E731
                                             "user.email=bedrock@localhost", "-c", "core.autocrlf=false", *a], capture_output=True)
            run("init", "-q")
            run("config", "core.autocrlf", "false")
            run("add", "-A", "-f")
            run("commit", "-q", "--no-verify", "--allow-empty", "-m", "bedrock snapshot")
            shutil.rmtree(self.path / ".git" / "logs", ignore_errors=True)
        else:
            self.sha = "no-git"
            shutil.copytree(self.repo, self.path, ignore=lambda d, names: [n for n in names if n in self.HEAVY or n == "data"])
            bdir = self.path / ".bedrock"
            if bdir.is_dir():
                for f in sorted(bdir.rglob("*")):
                    if f.is_symlink():
                        self.meta_links.add(f.relative_to(self.path).as_posix())
                    elif f.is_file() and f.stat().st_size < 5_000_000:
                        self.meta_files[f.relative_to(self.path).as_posix()] = f.read_bytes()
                self.tracked_meta = set(self.meta_files)
                shutil.rmtree(bdir, ignore_errors=True)
        self._fp = self.fingerprint()
        self.dep_rels = []
        # dependency folders next to every package manifest (monorepos, tests/package.json), not just the root
        dep_dirs = set()
        for d in self.DEPS:
            if (self.repo / d).is_dir():
                dep_dirs.add(Path(d))
        for manifest in git(self.repo, "ls-files", "*package.json", "*pyproject.toml", "*requirements*.txt").splitlines():
            parent = Path(manifest).parent
            for d in self.DEPS:
                if str(parent) != "." and (self.repo / parent / d).is_dir():
                    dep_dirs.add(parent / d)
        dep_dirs |= set(self.extra_folders())
        for rel in sorted(dep_dirs):
            src, dst = self.repo / rel, self.path / rel
            if not src.is_dir() or dst.exists():
                continue
            self.dep_rels.append(rel.as_posix())
            if self.copy_deps:
                shutil.copytree(src, dst, symlinks=True, ignore_dangling_symlinks=True)
            else:  # opt-in: faster, but a test could write through the link into the real folder
                if os.name == "nt":
                    subprocess.run(["cmd", "/c", "mklink", "/J", str(dst), str(src)], capture_output=True)
                else:
                    os.symlink(src, dst)
                if dst.exists():
                    self.links.append(dst)
        return self

    def extra_folders(self):
        """Untracked folders a proof needs that no package manager makes (an image model, test media), named by the
        repo in a committed .bedrock/deps.json: {"folders": ["models"]}. Copied in like dependency folders, so a
        proof can't write through to them. Each is refused unless it is a plain folder inside the repo: relative, no
        '..', not .git or .bedrock, and neither it nor a folder above it a link or junction (it could point at the
        owner's real data). One that isn't on this machine is left out."""
        raw = self.meta_files.get(".bedrock/deps.json")
        if not raw:
            return []
        try:
            names = json.loads(raw.decode("utf-8")).get("folders") or []
        except (ValueError, AttributeError, UnicodeDecodeError):
            raise RuntimeError('.bedrock/deps.json must be JSON of the form {"folders": ["path"]}')
        out = []
        for name in names:
            p = Path(str(name))
            parts = p.as_posix().split("/")
            if p.is_absolute() or p.drive or ".." in parts or parts[0] in (".git", ".bedrock", "", "."):
                raise RuntimeError(f".bedrock/deps.json: '{name}' must be a folder inside the repo")
            src = self.repo / p
            if not os.path.lexists(src):
                continue
            junction = getattr(os.path, "isjunction", lambda _: False)
            if src.is_symlink() or junction(src) or not src.is_dir() or src.resolve() != self.repo.resolve() / p:
                # never followed (it could lead to the owner's real data), and the other proofs still run
                print(f"warning: .bedrock/deps.json: '{name}' is a link, not a plain folder in the repo: left out of "
                      "the copy (put a plain copy there for the proofs that need it)", file=sys.stderr)
                continue
            out.append(p)
        return out

    def _extract_archive(self, sha):
        import tarfile
        tar_path = self.dir / "snapshot.tar"  # beside the copy only while extracting; deleted before any proof runs
        r = subprocess.run(["git", "-C", str(self.repo), "-c", "core.autocrlf=false", "archive", "--format=tar",
                            "-o", str(tar_path), sha], capture_output=True)
        if r.returncode != 0:
            raise RuntimeError(f"git archive failed: {r.stderr.decode('utf-8', 'replace').strip()}")
        with tarfile.open(tar_path, mode="r:") as tf:
            for m in tf.getmembers():
                name = m.name.replace("\\", "/")
                if name == ".bedrock" or name.startswith(".bedrock/"):
                    continue
                if m.issym() or m.islnk():
                    target = (Path(self.path) / Path(name).parent / m.linkname).resolve()
                    if Path(m.linkname).is_absolute() or self.path.resolve() not in target.parents:
                        continue  # links that point outside the copy are dropped
                if hasattr(tarfile, "data_filter"):
                    tf.extract(m, self.path, filter="data")
                else:
                    tf.extract(m, self.path)
        tar_path.unlink()

    def reset(self):
        """Put the copy back exactly at its snapshot before each run, so no state carries from one run to the next:
        tracked files restored, everything untracked removed except the dependency folders bedrock copied in, and
        anything a proof left beside the copy deleted."""
        if (self.path / ".git").exists():
            subprocess.run(["git", "-C", str(self.path), "checkout", "--quiet", "--force", "HEAD", "--", "."], capture_output=True)
            ex = []
            for d in self.dep_rels:
                ex += ["-e", "/" + d.strip("/") + "/"]
            subprocess.run(["git", "-C", str(self.path), "clean", "-q", "-f", "-d", "-x", *ex], capture_output=True)
        for extra in self.dir.iterdir():
            if extra.name != self.path.name:
                shutil.rmtree(extra, ignore_errors=True) if extra.is_dir() else extra.unlink(missing_ok=True)

    def worktree_state(self):
        """The real repo's working tree as git sees it (changes other sessions make show up here too)."""
        if not (self.repo / ".git").is_dir():
            return ""
        return git(self.repo, "status", "--porcelain=v1", "--untracked-files=all")

    def fingerprint(self):
        """What a proof must never change in the real repo: its hooks, config, info, refs and object store."""
        g = self.repo / ".git"
        if not g.is_dir():
            return {}
        fp = {}
        odd = sorted(p.name for p in (g / "objects").iterdir()
                     if not re.fullmatch(r"[0-9a-f]{2}|info|pack", p.name)) if (g / "objects").is_dir() else []
        fp["objects-root"] = ",".join(odd)
        self._saved = getattr(self, "_saved", None)
        save = self._saved is None
        if save:
            self._saved = {}
        for sub in ("hooks", "info"):
            d = g / sub
            if d.is_dir():
                for f in sorted(d.rglob("*")):
                    if f.is_file():
                        key = f"{sub}/{f.relative_to(d).as_posix()}"
                        fp[key] = sha256_file(f)
                        if save and f.stat().st_size < 1_000_000:
                            self._saved[key] = f.read_bytes()
        for f in ("config", "HEAD", "packed-refs"):
            if (g / f).is_file():
                fp[f] = sha256_file(g / f)
                if save and f == "config":
                    self._saved[f] = (g / f).read_bytes()
        fp["refs"] = hashlib.sha256(git(self.repo, "for-each-ref", "--format=%(refname) %(objectname)").encode()).hexdigest()
        return fp

    def tamper_check(self):
        """None, or a description of what changed in the real repo's git internals since the copy was made."""
        now = self.fingerprint()
        changed = sorted(k for k in set(now) | set(self._fp) if now.get(k) != self._fp.get(k))
        if not changed:
            return None
        hard = [k for k in changed if k not in ("refs", "HEAD")]
        restored = []
        g = self.repo / ".git"
        for k in hard:  # put back hooks, info and config exactly as they were; remove ones that are new
            target = g / k
            try:
                if k in self._saved:
                    target.write_bytes(self._saved[k]); restored.append(k)
                elif target.exists() and (k.startswith("hooks/") or k.startswith("info/")):
                    target.unlink(); restored.append(k)
            except OSError:
                pass
        now = self.fingerprint()
        self._fp = now
        if restored:
            hard = hard + [f"(restored {', '.join(restored)})"]
        return ("TAMPERED: " if hard else "refs changed (another session may have committed, or a proof pushed): ") + ", ".join(changed)

    def meta_bytes(self, rel: str):
        """A committed file under .bedrock/ at this ref, or None. Paths outside .bedrock/breaks/ are refused."""
        rel = (rel or "").replace("\\", "/").strip()
        if not safe_break_path(rel):
            return None
        if rel in self.meta_links or rel not in self.tracked_meta:
            return None
        return self.meta_files.get(rel)

    def read(self, rel: str) -> str | None:
        p = self.path / rel
        return p.read_text(encoding="utf-8") if p.exists() else None

    def __exit__(self, *exc):
        for link in self.links:
            try:
                os.rmdir(link) if os.name == "nt" else os.unlink(link)
            except OSError:
                pass
        if any(l.exists() for l in self.links):
            return False  # a link survived: leave the folder rather than risk deleting through it

        def writable(func, path, *_):  # git marks object files read-only on Windows
            try:
                os.chmod(path, 0o700)
                func(path)
            except OSError:
                pass
        if sys.version_info >= (3, 12):
            shutil.rmtree(self.dir, onexc=writable)
        else:
            shutil.rmtree(self.dir, onerror=writable)
        if self.dir.exists():
            print(f"warning: couldn't fully remove the throwaway copy at {self.dir}", file=sys.stderr)
        return False


def settle_level(b):
    """A baseline without a Level line predates levels. One built with the core fast path (nearly all its rows are core
    checks) counts as standard; anything else as full, which is how it was linted before."""
    if b is None or b.get("level"):
        return b
    _, checks = load_checklist()
    ids = [r["id"] for r in b["rows"] if r["id"] in checks]
    core = sum(1 for i in ids if checks[i].get("core"))
    b["level"] = "standard" if ids and core / len(ids) >= 0.8 else LEGACY_LEVEL
    b["level_inferred"] = True
    return b


def baseline_at(scratch: "Scratch", default_name: str):
    """BASELINE.md as it is at the scratch copy's ref (not the working tree)."""
    text = scratch.read("BASELINE.md")
    if text is None:
        return None
    b = parse_baseline_text(text, default_name)
    for rel in sorted(k for k in scratch.meta_files if k.startswith(".bedrock/baseline.d/") and k.endswith(".md")):
        b["rows"] += parse_baseline_text(scratch.meta_files[rel].decode("utf-8", "replace"), default_name)["rows"]
    return settle_level(b)


def safe_break_path(rel: str) -> bool:
    """A Break must be a plain relative path under .bedrock/breaks/: no absolute paths, no '..'."""
    rel = (rel or "").replace("\\", "/").strip()
    if not rel or rel.startswith("/") or re.match(r"^[A-Za-z]:", rel) or ".." in rel.split("/"):
        return False
    return rel.startswith(".bedrock/breaks/") and rel.endswith(".patch")


# ---------- break patches ----------
_TESTY = re.compile(r"(^|/)(tests?|__tests__|spec|e2e)/|(^|/)test_[^/]*$|_test\.[^/]+$|\.(test|spec)\.[^/]+$|(^|/)conftest\.py$", re.I)


def patch_files(patch_text: str):
    """Files a patch touches, and which of them it deletes."""
    touched, deleted = set(), set()
    cur = None
    for line in patch_text.splitlines():
        m = re.match(r"^diff --git a/(.+?) b/(.+)$", line)
        if m:
            cur = m[2]
            touched.update({m[1], m[2]})
        elif line.startswith("deleted file mode") and cur:
            deleted.add(cur)
        elif line.startswith("+++ b/"):
            touched.add(line[6:].strip())
        elif line.startswith("--- a/"):
            touched.add(line[6:].strip())
    return {t.replace("\\", "/") for t in touched if t != "/dev/null"}, deleted


def added_lines(patch_text: str):
    """The lines a patch would add, read hunk by hunk (so an added line that starts with '++' isn't mistaken for a
    file header)."""
    out, old_left, new_left = [], 0, 0
    for line in patch_text.splitlines():
        if old_left <= 0 and new_left <= 0:
            m = re.match(r"^@@ -\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@", line)
            if m:
                old_left = int(m[1]) if m[1] is not None else 1
                new_left = int(m[2]) if m[2] is not None else 1
            continue
        if line.startswith("+"):
            out.append(line[1:]); new_left -= 1
        elif line.startswith("-"):
            old_left -= 1
        elif line.startswith("\\"):
            continue
        else:
            old_left -= 1; new_left -= 1
    return out


def patch_files_git(patch, cwd: Path):
    """Files `git apply` itself would touch (the parser of record), or None if git can't read the patch.
    `patch` is the patch's bytes or a path; it's passed on stdin, never written next to the copy."""
    data = patch if isinstance(patch, (bytes, bytearray)) else Path(patch).read_bytes()
    r = subprocess.run(["git", "apply", "--numstat", "--summary", "-"], cwd=str(cwd), input=data, capture_output=True)
    r.stdout = r.stdout.decode("utf-8", "replace")
    if r.returncode != 0:
        return None
    touched, deleted = set(), set()
    for line in r.stdout.splitlines():
        m = re.match(r"^\s*[\d-]+\s+[\d-]+\s+(.+)$", line)
        if m:
            name = m[1]
            mm = re.match(r"^(.*)\{(.*) => (.*)\}(.*)$", name)
            if mm:
                touched.update({mm[1] + mm[2] + mm[4], mm[1] + mm[3] + mm[4]})
            elif " => " in name:
                touched.update(name.split(" => "))
            else:
                touched.add(name)
        m = re.match(r"^\s*delete mode \d+ (.+)$", line)
        if m:
            deleted.add(m[1])
    return {x.replace("\\", "/").strip() for x in touched}, {x.replace("\\", "/").strip() for x in deleted}


def patch_problems(patch_text: str, command: str, patch_path: Path | None = None, cwd: Path | None = None):
    """Reasons a break patch can't prove anything: it edits tests or the proof itself, or deletes files."""
    touched, deleted = patch_files(patch_text)
    probs = []
    if re.search(r"^(GIT binary patch|Binary files .* differ)", patch_text, re.M):
        probs.append("binary patches can't be checked; break the protection with a text patch")
    if patch_path is not None and cwd is not None:
        g = patch_files_git(patch_path, cwd)
        if g is None:
            probs.append("git can't read this patch")
        else:
            if g[0] - touched or g[1] - deleted:
                probs.append("the patch's headers don't match the files git would change: write it with git diff")
            touched |= g[0]
            deleted |= g[1]
    if not touched:
        probs.append("the patch changes no files")
    named = {t.replace("\\", "/") for t in re.findall(r"[\w./\\-]+\.\w+", command or "")}
    for f in sorted(touched):
        if _TESTY.search(f) or f in named or f.startswith(".bedrock/") or f == "BASELINE.md":
            probs.append(f"the patch edits {f}, a test or the proof itself; it must break the app code instead")
    for f in sorted(deleted):
        probs.append(f"the patch deletes {f}; break the protection, don't remove files")
    for code in added_lines(patch_text):
        if True:
            # Output and eval are allowed: a break of "no secrets in logs" or "no eval" legitimately adds them. Fake
            # failure text is harmless anyway, because Python and JS failures are judged by where the assertion was
            # raised, not by what was printed.
            if re.search(r"\b(assert\w*|raise|throw|panic!?|abort)\b|\b(sys\.exit|os\._exit|exit|quit|process\.exit|Deno\.exit)\s*\(|"
                         r"AssertionError|ERR_ASSERTION|BEDROCK-FAIL", code):
                probs.append("the patch adds an assertion, raise, throw, exit or failure marker; a break must weaken the "
                             "protection's behaviour so the test's own assertion fails")
                break
    return probs


def load_proofs(repo: Path):
    p = Path(repo) / PROOFS_FILE
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except Exception:
        return {}


def proof_key(row) -> str:
    return f"{row['id']}@{row['part']}"


# ---------- results ----------

def results_dir(app: str) -> Path:
    base = Path(os.environ.get("BEDROCK_RESULTS", Path.home() / ".claude" / "bedrock-results"))
    d = base / re.sub(r"[^A-Za-z0-9._-]+", "-", app)
    d.mkdir(parents=True, exist_ok=True)
    return d


def write_json(path: Path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")


def pick_sample(ids, n: int, seed=None):
    ids = list(ids)
    random.Random(seed).shuffle(ids)
    return ids[:n]


def utf8_stdout():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass










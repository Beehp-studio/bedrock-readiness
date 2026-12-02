"""Look for live secrets where they leak outside a repo: chat exports, agent transcripts, tickets, notes, logs.

Usage: python scan_leaks.py <folder-or-file> [...] [--rotated FILE] [--known-fakes FILE] [--json] [--max-mb 200]
                            [--since-days N]

A secret scanner over the repo (SEC-1) never sees the place most keys leak: a key pasted into a chat or printed by a
tool. This reads every text file under the given folders (whatever its name; files that aren't text are counted, not
read) and reports every value shaped like a live key: which file, which line, what kind, how long, and a short
fingerprint so the same key in ten places counts once. It never prints the value. Read-only, standard library only,
no network.

A hit means: rotate that key today (the inventory from SEC-2 says how). Deleting the chat doesn't un-leak it, and the
old key stays in the export for good, so once it is rotated add its fingerprint to the rotated list:
    <fingerprint> <YYYY-MM-DD> <what it was>
one per line, in the file given with --rotated (the sweep reads <repo>/.bedrock/rotated-keys.txt). A fingerprint is the
first ten characters of a hash; it can't be turned back into the key. Keys on the list are reported as rotated and
no longer count.

A value that only looks like a key (a scanner's test input, a provider's documentation example) can be marked as a
known test value, on a separate list given with --known-fakes (the sweep reads <repo>/.bedrock/known-fakes.txt):
    <fingerprint> <YYYY-MM-DD it was marked> <why it isn't a key>
The owner marks these, never an agent: a real key put here would stop being reported. So every line needs a reason,
its date can't be in the future, and it stops holding FAKE_DAYS days after its date, when the value counts as live
again until someone looks at it and writes a new date. Every run says how many values and places the list hid. The
keys bedrock itself makes up for break patches ({{bedrock-fake:<kind>}} in a recipe, see make_breaks.py) are known to
the scan without any list.

Exit 0 = nothing live found, 1 = live-looking keys that aren't on the rotated list, 2 = nothing could be read.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

B = ""   # each shape starts with its own letters, so the search stays fast; where a key may start is checked in code


def _starts_a_word(line: str, i: int) -> bool:
    """Where a key may start: not in the middle of a word. In a chat export a line break before the key is written as
    \\n, so "n" is the character before it: right after an escaped line break, tab or return counts as a start too."""
    if i == 0 or not (line[i - 1].isascii() and line[i - 1].isalnum()):
        return True
    return i >= 2 and line[i - 2] == "\\" and line[i - 1] in "nrt"


# Shapes with a fixed prefix or frame, so a match is very likely a real credential. Test-mode keys (sk_test_, pk_test_)
# and publishable keys are left out on purpose: they aren't secrets. Tokens with no fixed shape (many cloud API tokens,
# plain 32-character hex secrets) can't be told from other text and aren't looked for: rotate those on sight.
KINDS = [
    ("payment key (Stripe live)", B + r"[sr]k_live_[0-9A-Za-z]{20,}"),
    ("payment webhook secret (Stripe)", B + r"whsec_[0-9A-Za-z]{24,}"),
    ("payment key (Paddle live)", B + r"pdl_live_apikey_[0-9A-Za-z_]{20,}"),
    ("cloud key (AWS)", B + r"(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    ("code host token (GitHub)", B + r"(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{60,})"),
    ("package registry token (npm)", B + r"npm_[A-Za-z0-9]{36}\b"),
    ("model API key (Anthropic)", B + r"sk-ant-[A-Za-z0-9_-]{40,}"),
    ("model API key (OpenAI)", B + r"sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{40,}"),
    ("model API key (Groq)", B + r"gsk_[A-Za-z0-9]{40,}"),
    ("model hub token (Hugging Face)", B + r"hf_[A-Za-z0-9]{30,}"),
    ("API key (Google)", B + r"AIza[0-9A-Za-z_-]{35}\b"),
    ("sign-in client secret (Google)", B + r"GOCSPX-[A-Za-z0-9_-]{20,}"),
    ("chat token (Slack)", B + r"xox[abprs]-[0-9A-Za-z-]{20,}"),
    ("bot token (Discord)", B + r"[MNO][A-Za-z0-9_-]{23,25}\.[A-Za-z0-9_-]{6}\.[A-Za-z0-9_-]{27,}"),
    ("email key (Resend)", B + r"re_[A-Za-z0-9]{6,}_[A-Za-z0-9]{16,}"),
    ("email key (SendGrid)", B + r"SG\.[A-Za-z0-9_-]{22}\.[A-Za-z0-9_-]{43}\b"),
    ("private key block", r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP |ENCRYPTED )?PRIVATE KEY-----"),
]
_ANY = re.compile("|".join(f"(?P<k{i}>{rx})" for i, (_, rx) in enumerate(KINDS)))
_PLACEHOLDER = re.compile(r"x{6,}|X{6,}|0{8,}|1234567|abcdef|example|sample|dummy|fake|fak3|redacted|your[_-]?key|placeholder|\.\.\.", re.I)
# Known to be text, so not sniffed. Any other file is read when its first bytes look like text: a key leaks into a
# .patch, a script or a .env.local as easily as into a chat export, and a file left unread must never read as clean.
TEXT = {".jsonl", ".json", ".md", ".txt", ".log", ".html", ".htm", ".csv", ".yml", ".yaml", ".toml", ".env", ".ini", ".xml",
        ".eml", ".mbox", ".ndjson", ".tsv", ".rtf", ""}
ARCHIVES = {".zip", ".gz", ".tgz", ".tar", ".7z", ".rar", ".bz2", ".xz"}
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build"}

PRIVATE_KEY = "private key block"
# What follows a private-key header when it is a key and not a mention of one: base64, broken by line ends that are
# real (a pasted file) or escaped, once or several times over (a chat export writes them as \n, a tool result inside
# it as \\n).
_KEY_BODY = re.compile(r"(?:\\+[rnt]|\s|[A-Za-z0-9+/=])*")


def _key_body(text: str) -> str:
    return re.sub(r"\\+[rnt]|\s", "", _KEY_BODY.match(text)[0])


def _shaped(line: str):
    """Every value in a line that has a key's shape and starts where a key may start: (kind, match). A shape found in
    the middle of a word is passed over one character at a time, not as a whole, so a key that begins inside it
    ("task-notes-" followed by a key) is still found."""
    pos = 0
    while True:
        m = _ANY.search(line, pos)
        if not m:
            return
        kind = KINDS[int(m.lastgroup[1:])][0]
        if kind != PRIVATE_KEY and not _starts_a_word(line, m.start()):
            pos = m.start() + 1
            continue
        yield kind, m
        pos = max(m.end(), m.start() + 1)


def _looks_real(value: str, kind: str) -> bool:
    body = max(re.split(r"[_.-]", value), key=len)   # the random part: the longest run between separators
    return not _PLACEHOLDER.search(value) and len(set(body)) >= 10


def mask(value: str, kind: str) -> str:
    """What may be shown: the length only. The kind already says what it is; no part of the value is ever printed."""
    return f"{len(value)} characters"


def load_rotated(path) -> dict:
    """The rotated list: {fingerprint: 'YYYY-MM-DD what it was'}. A missing file is an empty list."""
    out = {}
    try:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            m = re.match(r"\s*([0-9a-f]{10})\b\s*(.*)$", line)
            if m and re.search(r"\d{4}-\d{2}-\d{2}", m[2]):   # a fingerprint with no rotation date isn't a rotation
                out[m[1]] = m[2].strip()
    except OSError:
        pass
    return out


def _encoding(f: Path, known_text: bool = True):
    """How to read a file, or None when it isn't text. Windows shells write UTF-16; read as UTF-8 it would never match
    anything. A file whose type isn't known is text when its first bytes hold no zero byte."""
    try:
        with open(f, "rb") as fh:
            head = fh.read(4096)
    except OSError:
        return "utf-8"
    if head[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return "utf-16"
    return "utf-8" if known_text or b"\x00" not in head else None


# ---------- values that look like keys and aren't ----------

FAKE_DAYS = 180   # how long a line on the known test values list holds before someone has to look again
_B62 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
_B32 = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"
# The keys bedrock makes up for break patches: kind -> the parts of one value, each a literal or (alphabet, length).
# Built when asked for, so no key-shaped text sits in bedrock's own files, in a recipe or in a patch.
_MADE_UP = {
    "stripe": ["sk_", "live_", (_B62, 24)],
    "stripe-webhook": ["wh", "sec_", (_B62, 32)],
    "paddle": ["pdl_", "live_", "apikey_", (_B62, 40)],
    "aws": ["AK", "IA", (_B32, 16)],
    "github": ["gh", "p_", (_B62, 36)],
    "npm": ["np", "m_", (_B62, 36)],
    "anthropic": ["sk-", "ant-", "api03-", (_B62, 93), "AA"],
    "openai": ["sk-", "proj-", (_B62, 58), "T3Blbk", "FJ", (_B62, 58)],
    "groq": ["gs", "k_", (_B62, 52)],
    "huggingface": ["h", "f_", (_B62[10:], 34)],
    "google": ["AI", "za", (_B62, 35)],
    "slack": ["xo", "xb-", ("0123456789", 12), "-", ("0123456789", 12), "-", (_B62, 24)],
    "resend": ["r", "e_", (_B62, 8), "_", (_B62, 24)],
    "sendgrid": ["S", "G.", (_B62, 22), ".", (_B62, 43)],
    # no fixed shape (this scan doesn't look for them); for a scanner with its own "long random value" rule
    "hex": [("0123456789abcdef", 40)],
    "token": [(_B62, 43)],
}
FAKE_TOKEN = re.compile(r"\{\{bedrock-fake:([A-Za-z0-9-]+)\}\}")


def made_up(kind: str) -> str:
    """bedrock's made-up key of a kind: always the same value, shaped like a live key so the app's own scanner catches
    it, and one no provider ever issued. Raises KeyError for a kind that isn't in the list."""
    for n in range(50):
        out = ""
        for i, part in enumerate(_MADE_UP[kind]):
            if isinstance(part, str):
                out += part
                continue
            alphabet, length = part
            seed, chars = f"bedrock made-up key, not a secret: {kind} {i} {n}".encode(), ""
            while len(chars) < length:
                seed = hashlib.sha256(seed).digest()
                chars += "".join(alphabet[b % len(alphabet)] for b in seed if b < 256 - 256 % len(alphabet))
            out += chars[:length]
        if _looks_real(out, kind):   # what a real key has to pass to be counted
            return out
    raise RuntimeError(f"no made-up key for {kind}")


def made_up_kinds() -> list:
    return sorted(_MADE_UP)


def fingerprint(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()[:10]


_OWN = {}


def own_fingerprints() -> dict:
    """{fingerprint: kind} of every key bedrock makes up."""
    if not _OWN:
        _OWN.update({fingerprint(made_up(k)): k for k in _MADE_UP})
    return _OWN


def expand_made_up(data: bytes) -> bytes:
    """A patch with each {{bedrock-fake:<kind>}} written out as its made-up key. Only ever done in memory, on the way
    into the throwaway copy. Raises KeyError for a kind that isn't in the list."""
    if b"{{bedrock-fake:" not in data:
        return data
    text = data.decode("utf-8", "surrogateescape")
    return FAKE_TOKEN.sub(lambda m: made_up(m[1]), text).encode("utf-8", "surrogateescape")


def key_shapes(text: str) -> list:
    """The kinds of live-looking keys written out in a text (for break recipes and patches, which must hold none).
    bedrock's own made-up keys count too: written out, they would trip the repo's secret scan like any other."""
    out = set()
    for line in text.splitlines():
        for kind, m in _shaped(line):
            if kind == PRIVATE_KEY or _looks_real(m.group(0), kind):
                out.add(kind)
    return sorted(out)


def load_known_fakes(path, today=None):
    """The known test values list: ({fingerprint: 'YYYY-MM-DD why'}, problems). A line counts only with a date that
    isn't in the future, a reason, and fewer than FAKE_DAYS days on it; any other line is a problem that is reported,
    and its value counts as live. A missing file is an empty list."""
    today = today or dt.date.today()
    good, problems = {}, []
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return good, problems
    for line in lines:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = re.match(r"\s*([0-9a-f]{10})\b\s*(?:(\d{4}-\d{2}-\d{2})\b)?\s*(.*)$", line)
        if not m:
            problems.append(f"{Path(path).name}: a line doesn't start with a fingerprint and was ignored")
            continue
        fp, day, why = m[1], m[2], m[3].strip()
        try:
            marked = dt.date.fromisoformat(day) if day else None
        except ValueError:
            marked = None
        if marked is None:
            problems.append(f"{fp}: no date it was marked (YYYY-MM-DD after the fingerprint), so it still counts")
        elif marked > today:
            problems.append(f"{fp}: marked on {day}, a date that hasn't come yet, so it still counts")
        elif len(re.findall(r"[A-Za-z]{2,}", why)) < 3:
            problems.append(f"{fp}: no reason (say in a few words why it isn't a key), so it still counts")
        elif (today - marked).days >= FAKE_DAYS:
            problems.append(f"{fp}: marked on {day}, {FAKE_DAYS} days ago or more, so it counts again: look at it, then "
                            "write today's date, or rotate it")
        else:
            good[fp] = f"{day} {why}"
    return good, problems


def scan(paths, max_mb: int = 200, since_days: int | None = None, rotated: dict | None = None, fakes: dict | None = None):
    """rotated and fakes are {fingerprint: note}, from load_rotated and load_known_fakes. A hit carries "rotated" (the
    key was replaced) or "fake" (a known test value, or one of bedrock's own made-up keys); with neither it is live."""
    rotated, fakes, own = rotated or {}, fakes or {}, own_fingerprints()
    hits, skipped, n, not_text = [], [], 0, 0
    cutoff = time.time() - since_days * 86400 if since_days else None
    files = []
    for p in paths:
        p = Path(p)
        if p.is_file():
            files.append(p)
        elif p.is_dir():
            for root, dirs, names in os.walk(p):
                dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
                files += [Path(root) / x for x in names]
        else:
            skipped.append(f"{p}: not found")
    for f in files:
        try:
            st = f.stat()
        except OSError as e:
            skipped.append(f"{f}: {e}")
            continue
        if f.suffix.lower() in ARCHIVES:
            skipped.append(f"{f}: an archive; unpack it to scan what's inside")
            continue
        if cutoff and st.st_mtime < cutoff:
            continue
        enc = _encoding(f, f.suffix.lower() in TEXT)
        if enc is None:
            not_text += 1
            continue
        if st.st_size > max_mb * 1_000_000:
            skipped.append(f"{f}: larger than {max_mb} MB")
            continue
        n += 1
        try:
            with open(f, "r", encoding=enc, errors="replace") as fh:
                def hit(kind, value, at):
                    fp = fingerprint(value)
                    gone = rotated.get(fp, "")
                    fake = "" if gone else ("bedrock's own made-up key" if fp in own else fakes.get(fp, ""))
                    hits.append({"file": str(f), "line": at, "kind": kind, "shape": mask(value, kind), "fingerprint": fp,
                                 "rotated": gone, "fake": fake, "own": bool(fake) and fp in own})

                bare = None   # a private-key header alone on the previous line: (line number, header)
                for no, line in enumerate(fh, 1):
                    if bare:   # a header counts only with key material after it; the words alone are a mention
                        if re.fullmatch(r"\s*[A-Za-z0-9+/=]{40,}\s*", line):
                            hit(PRIVATE_KEY, bare[1] + line.strip(), bare[0])
                        bare = None
                    for kind, m in _shaped(line):
                        value = m.group(0)
                        if kind == PRIVATE_KEY:
                            body = _key_body(line[m.end():])
                            # key material, not a sentence that happens to follow the words: long, with digits and capitals
                            if len(body) >= 100 and sum(c.isdigit() for c in body) >= 3 and sum(c.isupper() for c in body) >= 10:
                                hit(kind, value + body, no)
                            elif not line[m.end():].strip():
                                bare = (no, value)
                        elif _looks_real(value, kind):
                            hit(kind, value, no)
        except (OSError, UnicodeError) as e:
            skipped.append(f"{f}: {e}")
    return {"files_scanned": n, "hits": hits, "skipped": skipped, "not_text": not_text}


def _state(h: dict) -> str:
    return "rotated" if h.get("rotated") else ("fake" if h.get("fake") else "live")


def summary(found: dict, rotated: bool = False, state: str | None = None) -> list:
    """One line per distinct key in a state: "live" (it still counts; the default), "rotated" (on the rotated list;
    also rotated=True) or "fake" (a known test value, or one of bedrock's own made-up keys). Its kind, its
    fingerprint, how many places, and the files."""
    state = state or ("rotated" if rotated else "live")
    groups = {}
    for h in found["hits"]:
        if _state(h) != state:
            continue
        g = groups.setdefault(h["fingerprint"], {"kind": h["kind"], "shape": h["shape"], "fingerprint": h["fingerprint"],
                                                 "rotated": h.get("rotated", ""), "fake": h.get("fake", ""),
                                                 "own": bool(h.get("own")), "places": 0, "files": []})
        g["places"] += 1
        if h["file"] not in g["files"]:
            g["files"].append(h["file"])
    return sorted(groups.values(), key=lambda g: (-g["places"], g["kind"]))


def hidden(found: dict) -> dict:
    """What didn't count because it is a test value, in numbers: distinct values and places, for the owner's list and
    for bedrock's own made-up keys. Every report prints this, so a value put on the list is never out of sight."""
    fake = summary(found, state="fake")
    listed, own = [g for g in fake if not g["own"]], [g for g in fake if g["own"]]
    return {"listed": len(listed), "listed_places": sum(g["places"] for g in listed),
            "own": len(own), "own_places": sum(g["places"] for g in own)}


def hidden_line(h: dict) -> str:
    parts = []
    if h.get("listed"):
        parts.append(f"{h['listed']} value(s) in {h['listed_places']} place(s) hidden by the known test values list")
    if h.get("own"):
        parts.append(f"{h['own']} of bedrock's own made-up key(s) in {h['own_places']} place(s)")
    return "; ".join(parts)


def unreadable(found: dict) -> str:
    """Why a scan can't be trusted as a clean result: a folder that isn't there, or nothing read at all."""
    gone = [s for s in found["skipped"] if s.endswith(": not found")]
    if gone:
        return "; ".join(gone[:3])
    return "" if found["files_scanned"] else "no text files were read"


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--rotated", default=None, help="a file of fingerprints already rotated: '<fingerprint> <YYYY-MM-DD> <what>' per line")
    ap.add_argument("--known-fakes", default=None, help="a file of values the owner has marked as test values, not keys: "
                    "'<fingerprint> <YYYY-MM-DD> <why>' per line; a line holds for %d days" % FAKE_DAYS)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--max-mb", type=int, default=200, help="skip files larger than this (reported as skipped)")
    ap.add_argument("--since-days", type=int, default=None, help="only files changed in the last N days")
    a = ap.parse_args()
    fakes, problems = load_known_fakes(a.known_fakes) if a.known_fakes else ({}, [])
    found = scan(a.paths, a.max_mb, a.since_days, load_rotated(a.rotated) if a.rotated else None, fakes)
    keys, done, fake, hid = summary(found), summary(found, rotated=True), summary(found, state="fake"), hidden(found)
    if a.json:
        print(json.dumps({"files_scanned": found["files_scanned"], "not_text": found["not_text"], "distinct_keys": len(keys),
                          "keys": keys, "rotated_keys": done, "known_fakes": fake, "hidden": hid,
                          "known_fakes_problems": problems, "hits": found["hits"], "skipped": found["skipped"]}, indent=2))
    else:
        print(f"{found['files_scanned']} files read, {len(keys)} live-looking key(s) to rotate"
              + (f", {len(done)} already rotated" if done else "")
              + (f" ({found['not_text']} file(s) that aren't text weren't read)" if found["not_text"] else ""))
        for g in keys:
            more = f" and {len(g['files']) - 1} more file(s)" if len(g["files"]) > 1 else ""
            print(f"  {g['kind']}: {g['shape']}, fingerprint {g['fingerprint']}, {g['places']} place(s), first in {g['files'][0]}{more}")
        for g in done:
            print(f"  rotated ({g['rotated']}): {g['kind']}, fingerprint {g['fingerprint']}, {g['places']} place(s)")
        if hidden_line(hid):
            print(f"  not counted: {hidden_line(hid)}")
        for g in fake:
            print(f"  test value ({g['fake']}): {g['kind']}, fingerprint {g['fingerprint']}, {g['places']} place(s)")
        for p in problems:
            print(f"  known test values list: {p}")
        for s in found["skipped"][:20]:
            print(f"  skipped {s}")
        if keys:
            print("Rotate each one today, then add its fingerprint and the date to the rotated list. Deleting the chat doesn't un-leak a key.")
    sys.exit(2 if unreadable(found) else (1 if keys else 0))


if __name__ == "__main__":
    main()

"""Check that this machine can run bedrock's scripts safely. Read-only apart from a temp folder it removes.

Usage: python doctor.py
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bedrock_lib as L  # noqa: E402


def main():
    L.utf8_stdout()
    ok = True

    def line(good, what, detail=""):
        nonlocal ok
        ok = ok and good
        print(f"{'ok  ' if good else 'FAIL'}  {what}{(': ' + detail) if detail else ''}")

    line(sys.version_info >= (3, 10), "Python 3.10 or newer", sys.version.split()[0])
    g = subprocess.run(["git", "--version"], capture_output=True, text=True)
    m = re.search(r"(\d+)\.(\d+)", g.stdout or "")
    line(g.returncode == 0 and m and (int(m[1]), int(m[2])) >= (2, 28), "git 2.28 or newer", (g.stdout or g.stderr).strip())
    try:
        version, checks = L.load_checklist()
        line(len(checks) > 50, "checklist loads", f"version {version}, {len(checks)} checks")
    except Exception as e:
        line(False, "checklist loads", str(e))
    base = os.environ.get("BEDROCK_TMP")
    if base:
        Path(base).mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="bedrock-doctor-", dir=base or None))
    try:
        repo = tmp / "r"
        repo.mkdir()
        run = lambda *a: subprocess.run(["git", "-C", str(repo), "-c", "user.name=d", "-c", "user.email=d@d", *a], capture_output=True, text=True)  # noqa: E731
        run("init", "-q")
        (repo / "a.txt").write_text("x\n")
        run("add", "-A")
        run("commit", "-qm", "x")
        with L.Scratch(repo) as s:
            r = L.run_command(f'git push "{repo.as_posix()}" HEAD:refs/heads/doctor', s.path, 30)
            line(r["result"] != "pass", "pushes from a proof are blocked")
            r = L.run_command('python -c "print(1)"', s.path, 30)
            line(r["result"] == "pass", "commands run in the throwaway copy", r["detail"][-120:] if r["result"] != "pass" else "")
        line(not L.git(repo, "rev-parse", "--verify", "--quiet", "doctor"), "the real repo was not changed")
        line(L.refused("npx wrangler deploy") is not None, "the refusal list is active")
    finally:
        import shutil
        def writable(func, p, *_):
            try:
                os.chmod(p, 0o700)
                func(p)
            except OSError:
                pass
        shutil.rmtree(tmp, onexc=writable) if sys.version_info >= (3, 12) else shutil.rmtree(tmp, onerror=writable)
    std = L.SKILL_DIR / "references" / "standards.md"
    m = re.search(r"^Standards last read:\s*(\d{4}-\d{2}-\d{2})", std.read_text(encoding="utf-8"), re.M) if std.exists() else None
    read_on = L.parse_date(m[1]) if m else None
    if read_on is None:
        print("warn  references/standards.md has no 'Standards last read:' date")
    elif (L.today() - read_on).days > 365:
        print(f"warn  the outside standards were last read on {read_on}, over a year ago: re-read them (references/standards.md)")
    else:
        print(f"info  outside standards last read {read_on}")
    cfg = Path.home() / ".claude" / "bedrock.local.json"
    print(f"info  sweep config {'found' if cfg.exists() else 'not set up'}: {cfg}")
    print(f"info  results go to {os.environ.get('BEDROCK_RESULTS', Path.home() / '.claude' / 'bedrock-results')}")
    print("all good" if ok else "some checks failed")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()



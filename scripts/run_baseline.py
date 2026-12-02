"""Re-run every runnable proof in BASELINE.md at a git ref, in a throwaway copy, and save the results.

Usage: python run_baseline.py <repo> [--ref HEAD] [--timeout 600] [--ids SEC-1,ABU-1]
- Reads BASELINE.md and runs the tests as they are at the ref (default HEAD; the sweep uses the default branch).
  Uncommitted changes are not seen: commit first.
- The copy has no git remote and its own copy of the dependency folders; commands get a scrubbed environment with
  no credentials, one at a time, each with a timeout, and the whole process tree is ended afterwards.
- Deploy, push, publish, live-data and recursive-delete commands are refused (a speed bump, not a sandbox).
- Writes <results>/<app>/latest-<ref>.json and compares with the previous run at the same ref: a proof that passed
  last time and fails now is a regression.
Exit 0 = all passed, 1 = something failed, 2 = no BASELINE.md at the ref.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bedrock_lib as L  # noqa: E402


def run(repo: Path, ref="HEAD", timeout=600, ids=None):
    repo = Path(repo)
    with L.Scratch(repo, ref) as s:
        b = L.baseline_at(s, repo.name)
        if b is None:
            return None
        rows = [r for r in b["rows"] if r["proof"] in L.RUNNABLE and r["status"] in ("pass", "regressed")
                and (not ids or r["id"] in ids)]
        out = {"app": b["app"], "repo": str(repo), "ref": ref, "sha": s.sha,
               "ran": dt.datetime.now().isoformat(timespec="seconds"), "checks": []}
        for r in rows:
            cmd = L.command_of(r["evidence"])
            s.reset()
            res = L.run_command(cmd, s.path, timeout) if cmd else {"cmd": "", "result": "fail", "exit": None, "seconds": 0,
                                                                   "detail": "no command in Evidence"}
            res.pop("output", None)
            res["id"], res["part"] = r["id"], r["part"]
            tamper = s.tamper_check()
            if tamper:
                res["tamper"] = tamper
                if tamper.startswith("TAMPERED"):
                    res["result"] = "tampered"
                    out["checks"].append(res)
                    print(f"  {r['id']:<10} TAMPERED: stopping. {tamper}")
                    break
            out["checks"].append(res)
            print(f"  {r['id']:<10} {res['result']:<8} {res['seconds']:>6}s  {cmd}")
    d = L.results_dir(b["app"])
    tag = re.sub(r"[^A-Za-z0-9._-]+", "-", ref)
    prev_p = d / f"latest-{tag}.json"
    prev = json.loads(prev_p.read_text(encoding="utf-8")) if prev_p.exists() else None
    key = lambda c: f"{c['id']}@{c.get('part', 'any')}"  # noqa: E731
    before = {key(c): c["result"] for c in (prev or {}).get("checks", [])}
    out["regressions"] = [key(c) for c in out["checks"] if c["result"] != "pass" and before.get(key(c)) == "pass"]
    out["fixed"] = [key(c) for c in out["checks"] if c["result"] == "pass" and before.get(key(c)) not in (None, "pass")]
    out["failing"] = [key(c) for c in out["checks"] if c["result"] != "pass"]
    L.write_json(prev_p, out)
    L.write_json(d / f"{dt.date.today().isoformat()}-{tag}.json", out)
    return out


def main():
    L.utf8_stdout()
    ap = argparse.ArgumentParser()
    ap.add_argument("repo")
    ap.add_argument("--ref", default="HEAD")
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--ids", default="")
    a = ap.parse_args()
    ids = {i.strip() for i in a.ids.split(",") if i.strip()}
    L.use_app_python(Path(a.repo).resolve())
    try:
        out = run(Path(a.repo).resolve(), a.ref, a.timeout, ids)
    except RuntimeError as e:
        print(f"error: {e}")
        sys.exit(2)
    if out is None:
        print(f"no BASELINE.md at {a.ref}")
        sys.exit(2)
    print(f"{out['app']}: {len(out['checks'])} run, {len(out['failing'])} failing, regressions: {', '.join(out['regressions']) or 'none'}"
          " (green means the tests pass; only mutate_check proves they guard anything)")
    sys.exit(1 if out["failing"] else 0)


if __name__ == "__main__":
    main()

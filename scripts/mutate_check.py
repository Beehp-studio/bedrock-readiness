"""Prove a test actually guards its check: apply the recorded break and confirm the test turns red for the right reason.

Usage: python mutate_check.py <repo> [--ref HEAD] [--ids SEC-1,ABU-1 | --sample 3] [--record] [--timeout 600]

Everything is read from the ref (default HEAD: the branch you're on, committed): BASELINE.md, the break patches and
the tests. Uncommitted changes are not seen, so commit first. In a throwaway copy, for each chosen pass:
  0. the patch must edit app code only: not tests, not the proof's own files, no deletions   (else: bad-break)
  1. run the proof: it must pass                                                          (else: baseline-red)
  2. apply the break patch                                                                (else: stale-break)
  3. run again: it must FAIL, and not just because the code no longer loads (else: blind / broken-build)
  4. undo the patch and run again: it must pass                                           (else: unstable)
Result per check: proven, blind, tripwire, suspect-test, broken-build, crashed, bad-break, stale-break, baseline-red,
unstable, refused, escaped, tampered.
--record writes the results to .bedrock/proofs.json in the working tree (commit it); lint_baseline requires a
'proven' record matching each tested pass's current command and patch.
Exit 0 = every chosen check proven, 1 = otherwise, 2 = no BASELINE.md at the ref.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import posixpath
import re
import subprocess
import tempfile
import time
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bedrock_lib as L  # noqa: E402
import scan_leaks  # noqa: E402


def git_apply(where: Path, patch, reverse=False):
    """Apply a patch from memory (stdin), so it's never a file a proof could find. A made-up key the patch asks for
    ({{bedrock-fake:<kind>}}) is written out here and nowhere else: the copy is the only place it ever exists."""
    data = patch if isinstance(patch, (bytes, bytearray)) else Path(patch).read_bytes()
    try:
        data = scan_leaks.expand_made_up(bytes(data))
    except KeyError:
        return False
    # A patch made by make_breaks.py carries each line's own ending and applies as it is. The second try is for a
    # patch written by hand or by an older make_breaks.py, whose line endings drifted; it is reported as a warning.
    for extra in ([], ["--ignore-whitespace"]):
        args = ["git", "apply", "--whitespace=nowarn", *extra] + (["-R"] if reverse else []) + ["-"]
        if subprocess.run(args, cwd=str(where), input=data, capture_output=True).returncode == 0:
            git_apply.loose = bool(extra)
            return True
    return False


git_apply.loose = False


_SUSPECT = re.compile(
    r"""['"]git['"]\s*,\s*\[?\s*['"](show|diff|status|log|cat-file|ls-files|rev-parse|hash-object|stash)['"]|"""
    r"""\bgit\s+(show|diff|status|log|cat-file|ls-files|rev-parse|hash-object)\b|"""
    r"""bedrock[ _-]?decoy|getmtime|st_mtime|mtimeMs""", re.I)


_JS_REGEX_BEFORE = set("(,=:[!&|?{};+-*%<>~^")
_JS_REGEX_WORDS = {"return", "typeof", "case", "in", "of", "delete", "void", "throw", "new", "yield", "await", "else", "do"}


def _js_inert(text: str) -> str:
    """JavaScript with its comments and regex literals blanked out (same length, newlines kept). Neither can run git or
    read a file's time: a test that checks a workflow runs `git diff` with /git diff --name-only/ is reading text, not
    detecting edits. Strings and template literals stay, since a shell command lives in one."""
    out, i, n, prev = list(text), 0, len(text), ""

    def blank(a, b):
        for k in range(a, b):
            if out[k] != "\n":
                out[k] = " "

    while i < n:
        c = text[i]
        if c in "'\"`":
            j = i + 1
            while j < n and text[j] != c:
                if text[j] == "\\":
                    j += 1
                elif text[j] == "\n" and c != "`":
                    break
                j += 1
            i, prev = j + 1, c
            continue
        if c == "/" and text[i + 1:i + 2] == "/":
            j = text.find("\n", i)
            j = n if j < 0 else j
            blank(i, j)
            i = j
            continue
        if c == "/" and text[i + 1:i + 2] == "*":
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
            blank(i, j)
            i = j
            continue
        if c == "/":
            word = re.search(r"([A-Za-z_$][\w$]*)\s*$", text[max(0, i - 12):i])
            if prev == "" or prev in _JS_REGEX_BEFORE or (word and word[1] in _JS_REGEX_WORDS and prev.isalpha()):
                j, cls = i + 1, False
                while j < n and text[j] != "\n":
                    if text[j] == "\\":
                        j += 2
                        continue
                    if text[j] == "[":
                        cls = True
                    elif text[j] == "]":
                        cls = False
                    elif text[j] == "/" and not cls:
                        break
                    j += 1
                if j < n and text[j] == "/":
                    j += 1
                    while j < n and text[j].isalpha():
                        j += 1
                    blank(i, j)
                    i, prev = j, ")"
                    continue
        if not c.isspace():
            prev = c
        i += 1
    return "".join(out)


def suspect_reason(cmd: str, root: Path):
    """Test files that call git, read file timestamps or bedrock's own files detect edits, not behaviour. (Reading source\n    files is allowed: static checks such as "no eval in app.js" are legitimate.) In JavaScript, comments and regex
    literals are skipped: they can only describe text, never run git or read a file's time."""
    for f in covered_files(cmd, "", root, tests_only=True):
        try:
            text = (root / f).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if f.endswith((".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx")):
            text = _js_inert(text)
        m = _SUSPECT.search(text)
        if m:
            return f"{f} uses git, file timestamps or bedrock's own files ('{m[0][:40]}'); a test must exercise behaviour, not detect edits"
    return None


def covered_files(cmd: str, patch_text: str, root: Path, tests_only=False):
    """Hashes of the files a proof depends on: files named in its command, every tracked test file (helpers included),
    and the files its break patch touches."""
    names = set(re.findall(r"[\w./\\-]+\.(?:py|js|mjs|cjs|ts|tsx|jsx|rb|go|rs|java|kt|swift|sh|ps1)\b", cmd or ""))
    for mod in re.findall(r"(?<![\w./\\-])([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+)(?![\w./\\-])", cmd or ""):  # tests.test_x, pkg.mod
        for cand in (mod.replace(".", "/") + ".py", mod.rsplit(".", 1)[0].replace(".", "/") + ".py"):
            if (root / cand).is_file():
                names.add(cand)
                break
    if tests_only:  # the proof's own files and the test helpers they import: what the suspect-test scan reads. App modules a
        # test imports are left out: app code may read timestamps or call git as its job (a sync agent spotting changed files)
        imports = set()
        for n in list(names):
            p = root / n
            if not p.is_file():
                continue
            body = p.read_text(encoding="utf-8", errors="replace")
            for a, b in re.findall(r"^\s*(?:from\s+([\w.]+)\s+import|import\s+([\w.]+))", body, re.M):
                name = (a or b).replace(".", "/")
                for cand in (f"{name}.py", f"{Path(n).parent.as_posix()}/{name}.py"):
                    if (root / cand).is_file() and L._testy(cand):
                        imports.add(cand)
            for spec in re.findall(r"""(?:require\(|from\s+)['"](\.{1,2}/[^'"]+)['"]""", body):
                for ext in ("", ".js", ".mjs", ".ts"):
                    cand = posixpath.normpath((Path(n).parent / (spec + ext)).as_posix())   # tests/../app.js is app.js
                    if (root / cand).is_file():
                        if L._testy(cand):
                            imports.add(cand)
                        break
        names |= imports
    else:
        for t in L.git(root, "ls-files").splitlines():  # the whole test tree: gutting a helper must force a re-prove
            if L._testy(t) or re.search(r"(^|/)(tests?|__tests__|spec)/", t):
                names.add(t)
        names |= L.patch_files(patch_text)[0]
    out = {}
    for n in sorted(names):
        p = root / n.split("::")[0]
        if p.is_file():
            out[p.relative_to(root).as_posix()] = L.sha256_text(p)
    return out


_C_LIKE = (".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java", ".kt", ".swift", ".c", ".cc", ".cpp",
           ".h", ".cs", ".php", ".css")


def line_starts_inside(lines, ext):
    """For each line: True when it starts inside a multi-line string, template or block comment, or follows a line
    ending in a backslash continuation. A comment line inserted there would change the program, so the decoy avoids
    it. A light scanner, not a parser: it tracks quotes, backtick templates (with ${...} nesting), triple-quoted
    Python strings and /* */ comments."""
    py = ext in (".py", ".pyi")
    c_like = ext in _C_LIKE
    out = []
    state = None   # None, "`", "'''", '"""', "/*"
    depth = []     # ${ nesting inside templates: stack of brace counts
    prev_bs = False
    for raw in lines:
        s = raw.decode("utf-8", "replace")
        out.append(state is not None or prev_bs)
        i, n = 0, len(s)
        while i < n:
            ch = s[i]
            if state == "/*":
                if s.startswith("*/", i):
                    state, i = None, i + 2
                    continue
                i += 1
                continue
            if state in ("'''", '"""'):
                if ch == "\\":
                    i += 2
                    continue
                if s.startswith(state, i):
                    state, i = None, i + 3
                    continue
                i += 1
                continue
            if state == "`":
                if ch == "\\":
                    i += 2
                    continue
                if ch == "`":
                    state, i = None, i + 1
                    continue
                if s.startswith("${", i):
                    depth.append(0)
                    state, i = None, i + 2
                    continue
                i += 1
                continue
            # code
            if depth:
                if ch == "{":
                    depth[-1] += 1
                elif ch == "}":
                    if depth[-1] == 0:
                        depth.pop()
                        state, i = "`", i + 1
                        continue
                    depth[-1] -= 1
            if py and ch == "#":
                break
            if c_like and s.startswith("//", i):
                break
            if c_like and s.startswith("/*", i):
                state, i = "/*", i + 2
                continue
            if py and (s.startswith("'''", i) or s.startswith('"""', i)):
                state, i = s[i:i + 3], i + 3
                continue
            if c_like and ch == "`":
                state, i = "`", i + 1
                continue
            if ch in ("'", '"'):
                j = i + 1
                while j < n and s[j] != ch:
                    j += 2 if s[j] == "\\" else 1
                i = j + 1
                continue
            i += 1
        prev_bs = state is None and s.rstrip().endswith("\\")
    return out


def safe_line(lines, i, ext):
    """The nearest line at or above i (then below) where a comment line can go without changing the program."""
    inside = line_starts_inside(lines, ext)
    for j in list(range(i, -1, -1)) + list(range(i + 1, len(lines))):
        if not inside[j]:
            return j
    return i


def applied_hunk_lines(where: Path, patch, files):
    """Where git apply actually puts each file's first hunk (it can land lines away from the recorded offset when code
    moved): apply, read `git diff -U0`, the caller resets. Returns {file: 1-based line in the unpatched file}."""
    if not git_apply(where, patch):
        return {}
    d = subprocess.run(["git", "diff", "-U0", "--no-color", "--", *files], cwd=where, capture_output=True)
    out, cur = {}, None
    for line in d.stdout.decode("utf-8", "replace").splitlines():
        mm = re.match(r"^\+\+\+ b/(.+)$", line)
        if mm:
            cur = mm[1].strip()
        mh = re.match(r"^@@ -(\d+)(?:,(\d+))?", line)
        if mh and cur and cur not in out:
            start = int(mh[1])
            out[cur] = start + 1 if mh[2] == "0" else start  # pure addition: "-N,0" means after line N
    return out


def decoy_edit(path: Path, near_line: int):
    """A harmless change: a comment line inserted in the middle of the file, next to the code the patch touches."""
    orig = path.read_bytes()
    nl = b"\r\n" if b"\r\n" in orig else b"\n"
    ext = path.suffix.lower()
    marker = {".py": b"# bedrock decoy", ".sh": b"# bedrock decoy", ".rb": b"# bedrock decoy", ".yml": b"# bedrock decoy",
              ".yaml": b"# bedrock decoy", ".toml": b"# bedrock decoy", ".ps1": b"# bedrock decoy", ".sql": b"-- bedrock decoy",
              ".html": b"<!-- bedrock decoy -->", ".md": b"<!-- bedrock decoy -->", ".css": b"/* bedrock decoy */"}.get(
        ext, b"// bedrock decoy" if ext in (".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java", ".kt",
                                            ".swift", ".c", ".cc", ".cpp", ".h", ".cs", ".php") else None)
    lines = orig.split(nl)
    if marker is None or not lines:
        path.write_bytes(orig + nl)
        return orig
    i = safe_line(lines, max(0, min(len(lines) - 1, near_line - 1)), ext)
    indent = re.match(rb"[ \t]*", lines[i]).group(0)
    lines.insert(i, indent + marker)
    path.write_bytes(nl.join(lines))
    return orig


def prove(s, r, cmd, text, patch, res, timeout, ref):
    s.reset()
    first = L.run_command(cmd, s.path, timeout)
    res["files"] = covered_files(cmd, text, s.path)
    if first["result"] == "no-tests":
        return res.update(result="no-tests", detail="the command ran no tests (renamed or deselected?)")
    if first["result"] != "pass":
        # one red run can be a flaky test: run it twice more before blaming the code
        reruns = []
        for _ in range(2):
            s.reset()
            reruns.append(L.run_command(cmd, s.path, timeout))
        res["output_tail"] = tail(first)
        if any(x["result"] == "pass" for x in reruns):
            red = 1 + sum(x["result"] != "pass" for x in reruns)
            return res.update(result="unstable", detail=f"flaky: the unbroken code failed {red} of 3 runs; fix the flake "
                              "first (see output_tail): " + first["detail"][-300:])
        return res.update(result="baseline-red", detail=first["detail"])
    s.reset()
    if not git_apply(s.path, patch):
        return res.update(result="stale-break", detail=f"{r['break']} doesn't apply at {ref}; remake it "
                          "(make_breaks.py, if it has a recipe in .bedrock/breaks.json)")
    if git_apply.loose:
        res["warning"] = ("the break applies only when whitespace is ignored (its line endings or indentation don't match "
                          "the file's); remake it with make_breaks.py, which keeps each line's own ending")
    broken = L.run_command(cmd, s.path, timeout)
    s.reset()  # also undoes the patch
    clean, bout = first.get("output", ""), broken.get("output", "")
    if broken["result"] == "pass":
        return res.update(result="blind", detail="the test still passes with the protection broken")
    if broken["result"] != "pass":
        res["output_tail"] = tail(broken)
    if broken["result"] == "fail" and L.broken_build(bout, clean):
        return res.update(result="broken-build", detail="the test failed only because the code no longer loads: " + broken["detail"][-300:])
    as_test = r["proof"] in ("test", "ci") or L.is_test_runner(cmd)  # a test runner is judged as a test whatever the row says
    if as_test and broken["result"] == "fail" and not L.asserted_failure(bout, clean, "test" if r["proof"] == "script" else r["proof"]):
        return res.update(result="crashed", detail="the run failed without an assertion failing (an error, exit or crash). "
                          "Either the break crashes the app (weaken the protection instead), or the test trips over "
                          "the broken result before asserting (use .get() or check the key, so the test's own "
                          "assertion is what fails): " + broken["detail"][-300:])
    again = L.run_command(cmd, s.path, timeout)
    if again["result"] != "pass":
        res["output_tail"] = tail(again)
        return res.update(result="unstable", detail="fails again after the patch is undone: " + again["detail"][-300:])
    # decoys: a harmless comment line in the middle of each touched file, next to the patched code, must NOT fail the
    # test (catches tests that detect edits: git diff, file hashes, mtimes, line counts)
    s.reset()
    hunks = {}
    cur = None
    for line in text.splitlines():
        mm = re.match(r"^\+\+\+ b/(.+)$", line)
        if mm:
            cur = mm[1].strip()
        mh = re.match(r"^@@ -(\d+)", line)
        if mh and cur and cur not in hunks:
            hunks[cur] = int(mh[1]) + 1
    touched = [f for f in sorted(L.patch_files(text)[0]) if (s.path / f).is_file()]
    applied = applied_hunk_lines(s.path, patch, touched) if touched else {}
    s.reset()
    drift = [f"{f} ({abs(applied[f] - hunks[f])} lines)" for f in touched
             if f in applied and f in hunks and abs(applied[f] - hunks[f]) > 3]
    if drift:
        res["warning"] = ("the break's recorded line numbers are stale (the code moved): " + ", ".join(drift)
                          + "; it still applies, but remake it against current code")
    hunks.update(applied)
    for f in touched:
        decoy_edit(s.path / f, hunks.get(f, 1))
    decoy = L.run_command(cmd, s.path, timeout) if touched else {"result": "pass"}
    s.reset()
    if decoy["result"] != "pass":
        res["output_tail"] = tail(decoy)
        return res.update(result="tripwire", detail="the test also fails for a harmless change (a comment line), so it detects "
                          "edits, not the protection")
    res.pop("output_tail", None)
    return res.update(result="proven", detail="")


def tail(run, n=2500):
    """The end of a run's output, kept in mutate-latest.json so a failure can be read without re-running it."""
    return (run.get("output") or run.get("detail") or "")[-n:]


def check(repo: Path, ref="HEAD", ids=None, sample=0, timeout=600, seed=None, record=False):
    repo = Path(repo)
    results = []
    with L.Scratch(repo, ref) as s:
        b = L.baseline_at(s, repo.name)
        if b is None:
            return None
        rows = [r for r in b["rows"] if r["status"] in ("pass", "regressed") and r["proof"] in L.RUNNABLE]
        wt_before = s.worktree_state()
        if ids:
            by_id = {x["id"]: x for x in b["rows"]}
            for cid in sorted(ids):
                x = by_id.get(cid)
                if x is None:
                    print(f"  {cid:<10} skipped: not in BASELINE.md at {ref}")
                elif x["status"] not in ("pass", "regressed"):
                    print(f"  {cid:<10} skipped: its Status is '{x['status']}'; set it to pass (with the command and "
                          f"Break), commit, then prove it")
                elif x["proof"] not in L.RUNNABLE:
                    print(f"  {cid:<10} skipped: proof '{x['proof'] or '-'}' isn't run by mutate_check (only test, ci, script)")
            rows = [r for r in rows if r["id"] in ids]
        elif sample:
            keep = set(L.pick_sample([L.proof_key(r) for r in rows], sample, seed))
            rows = [r for r in rows if L.proof_key(r) in keep]
        try:
            _, checks_ = L.load_checklist()
        except Exception:
            checks_ = {}
        for r in rows:
            acc = checks_.get(r["id"], {}).get("proof", set())
            if acc and r["proof"] not in acc:
                print(f"  {r['id']:<10} note: proof '{r['proof']}' isn't accepted for this check (accepted: "
                      f"{'/'.join(sorted(acc))}); it's proven anyway, but lint will ask you to change Proof")
        for r in rows:
            started = time.monotonic()
            cmd = L.command_of(r["evidence"])
            res = {"id": r["id"], "part": r["part"], "command": cmd, "break": r["break"], "sha": s.sha}
            raw = s.meta_bytes(r["break"])
            if not L.safe_break_path(r["break"]):
                res.update(result="bad-break", detail=f"Break must be a committed file under .bedrock/breaks/, not '{r['break']}'")
            elif raw is None:
                res.update(result="stale-break", detail=f"break patch '{r['break']}' isn't committed at {ref}")
            else:
                text = raw.decode("utf-8", "replace")
                res["patch_sha256"] = hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()
                probs = L.patch_problems(text, cmd, raw, s.path)
                probs += [f"the patch asks for a made-up key of kind '{k}', which doesn't exist (make_breaks.py --fakes "
                          "lists the kinds)" for k in sorted(set(scan_leaks.FAKE_TOKEN.findall(text)) - set(scan_leaks.made_up_kinds()))]
                # scanners may use git; a row labelled script whose command is a test runner is still a test
                sus = suspect_reason(cmd, s.path) if r["proof"] in ("test", "ci") or L.is_test_runner(cmd) else None
                if probs:
                    res.update(result="bad-break", detail="; ".join(probs))
                elif L.refused(cmd):
                    res.update(result="refused", detail=L.refused(cmd))
                elif sus:
                    res.update(result="suspect-test", detail=sus + ". A test that needs changed files can get them "
                               "as arguments from the hook or CI step that runs it, instead of asking git")
                else:
                    prove(s, r, cmd, text, raw, res, timeout, ref)
            wt_now = s.worktree_state()
            if wt_now != wt_before:
                res["worktree_changed"] = True
                print(f"  {r['id']:<10} warning: the real repo's working tree changed during this proof (another session, or the proof?)")
                wt_before = wt_now
            t = s.tamper_check()
            if t:
                res["tamper"] = t
                if t.startswith("TAMPERED"):
                    res.update(result="tampered", detail=t)
                    results.append(res)
                    print(f"  {r['id']:<10} TAMPERED: stopping. {t}")
                    break
            res["seconds"] = round(time.monotonic() - started, 1)
            results.append(res)
            print(f"  {r['id']:<10} {res['result']:<13} {res['seconds']:>6.1f}s")
            if res.get("warning"):
                print(f"  {'':<10} warning: {res['warning']}")
    out = {"app": b["app"], "repo": str(repo), "ref": ref, "ran": dt.datetime.now().isoformat(timespec="seconds"),
           "bedrock": L.BEDROCK_VERSION, "checklist": L.load_checklist()[0], "level": b.get("level"),
           "seconds": round(sum(x.get("seconds", 0) for x in results), 1), "results": results}
    L.write_json(L.results_dir(b["app"]) / "mutate-latest.json", out)
    if record:
        proofs = L.load_proofs(repo)
        for res in results:
            proofs[f"{res['id']}@{res['part']}"] = {k: res.get(k) for k in
                                                     ("result", "command", "break", "patch_sha256", "sha", "files", "seconds")} | {
                                                         "date": dt.date.today().isoformat(), "bedrock": L.BEDROCK_VERSION,
                                                         "checklist": out["checklist"]}
        L.write_json(repo / L.PROOFS_FILE, proofs)
    return out


def main():
    L.utf8_stdout()
    ap = argparse.ArgumentParser()
    ap.add_argument("repo")
    ap.add_argument("--ref", default="HEAD")
    ap.add_argument("--ids", default="")
    ap.add_argument("--sample", type=int, default=0)
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--record", action="store_true", help="write results to .bedrock/proofs.json in the working tree")
    a = ap.parse_args()
    ids = {i.strip() for i in a.ids.split(",") if i.strip()}
    py = L.use_app_python(Path(a.repo).resolve())
    if py:
        print(f"using {py} for python commands")
    try:
        out = check(Path(a.repo).resolve(), a.ref, ids, a.sample, a.timeout, a.seed, a.record)
    except RuntimeError as e:
        print(f"error: {e}")
        sys.exit(2)
    if out is None:
        print(f"no BASELINE.md at {a.ref}")
        sys.exit(2)
    bad = [r for r in out["results"] if r["result"] != "proven"]
    print(f"{out['app']}: {len(out['results'])} checked, {len(bad)} not proven, {out['seconds']:.0f}s "
          f"(bedrock {out['bedrock']}, checklist {out['checklist']})")
    for r in bad:
        print(f"  {r['id']}: {r['result']} {r['detail'][:300]}")
    if any(r.get("output_tail") for r in bad):
        print(f"  full failure output: {L.results_dir(out['app']) / 'mutate-latest.json'} (output_tail)")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()









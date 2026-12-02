"""bedrock's own tests. Standard library only. Run: python -I -B -m unittest discover -s <skill>/tests -v

Builds small throwaway git repos in a temp folder; never touches anything else."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import bedrock_lib as L  # noqa: E402
import lint_baseline  # noqa: E402
import mutate_check  # noqa: E402
import run_baseline  # noqa: E402
import detect_stage  # noqa: E402
import init_baseline  # noqa: E402
import plan  # noqa: E402
import report  # noqa: E402
import json  # noqa: E402

APP = "LIMIT = 3\n_counts = {}\n\n\ndef allow(key):\n    _counts[key] = _counts.get(key, 0) + 1\n    return _counts[key] <= LIMIT\n"
TEST_LIMIT = textwrap.dedent("""\
    import unittest, app
    class T(unittest.TestCase):
        def test_limit(self):
            for _ in range(3):
                self.assertTrue(app.allow("a"))
            self.assertFalse(app.allow("a"))
    """)
TEST_BLIND = textwrap.dedent("""\
    import unittest, app
    class T(unittest.TestCase):
        def test_any(self):
            self.assertTrue(app.allow("b"))
    """)
TEST_TRIP = textwrap.dedent("""\
    import unittest, subprocess
    class T(unittest.TestCase):
        def test_clean(self):
            self.assertEqual(subprocess.run(["git", "diff", "--quiet"]).returncode, 0)
    """)


def rmtree_force(path: Path):
    def writable(func, p, *_):  # git marks object files read-only on Windows
        try:
            os.chmod(p, 0o700)
            func(p)
        except OSError:
            pass
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=writable)
    else:
        shutil.rmtree(path, onerror=writable)


def wb(p: Path, s: str):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(s.encode())


class Repo:
    def __init__(self, root: Path):
        self.root = root
        root.mkdir(parents=True)
        self.git("init", "-q", "-b", "main")
        wb(root / "app.py", APP)
        wb(root / "tests" / "__init__.py", "")
        wb(root / "tests" / "test_limit.py", TEST_LIMIT)
        wb(root / "tests" / "test_blind.py", TEST_BLIND)
        wb(root / "tests" / "test_trip.py", TEST_TRIP)
        self.commit("init")

    def git(self, *a):
        return subprocess.run(["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@t", *a],
                              capture_output=True, text=True)

    def commit(self, msg):
        self.git("add", "-A")
        self.git("commit", "-qm", msg)

    def make_break(self, cid, old, new, path="app.py"):
        f = self.root / path
        orig = f.read_bytes().decode()
        wb(f, orig.replace(old, new))
        wb(self.root / ".bedrock" / "breaks" / f"{cid}.patch", self.git("diff", path).stdout)
        wb(f, orig)

    def baseline(self, rows: dict, stage=1, parts=("api",)):
        txt = init_baseline.draft(self.root, stage, set(parts), "build", set(), core_only=True)
        out = []
        for line in txt.splitlines():
            cid = line.split(" | ")[0][2:] if line.startswith("| ") else None
            if cid in rows:
                out.append(rows[cid])
            elif cid and cid != "ID" and "| open |" in line:
                out.append(f"| {cid} | {line.split(' | ')[1]} | n/a | | | | | not used by this test app |")
            else:
                out.append(line)
        wb(self.root / "BASELINE.md", "\n".join(out) + "\n")


def row(cid, cmd, brk, proof="test"):
    return f"| {cid} | any | pass | {proof} | `{cmd}` | .bedrock/breaks/{brk}.patch | 2026-11-19 | |"


class Base(unittest.TestCase):
    def setUp(self):
        self._env = {k: os.environ.get(k) for k in ("BEDROCK_RESULTS", "BEDROCK_TMP")}
        self.tmp = Path(tempfile.mkdtemp(prefix="bedrock-test-"))
        os.environ["BEDROCK_RESULTS"] = str(self.tmp / "results")
        os.environ["BEDROCK_TMP"] = str(self.tmp / "scratch")
        self.r = Repo(self.tmp / "repo")

    def tearDown(self):
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        rmtree_force(self.tmp)


class RefusalTests(unittest.TestCase):
    def test_refused(self):
        for c in ["git -C . push origin x", "npx wrangler deploy", "sh -c \"git push /x HEAD:y\"", "cmd /c \"rmdir /s /q x\"",
                  "rm -rf build", "make deploy", "./deploy.sh", "python -m twine upload dist/*", "npm exec wrangler deploy",
                  "terraform apply", "gh api -X DELETE repos/x", "pwsh -c \"Invoke-CimMethod -ClassName Win32_Process\""]:
            self.assertTrue(L.refused(c), c)

    def test_allowed(self):
        for c in ["python -m pytest -q", "pytest tests/deploy/", "npm run deploy:check", "rm out.txt", "gh api repos/x/y",
                  "wrangler d1 execute db --local --file x.sql", "npm test -- --grep publish"]:
            self.assertIsNone(L.refused(c), c)


class ParserTests(unittest.TestCase):
    def test_pipes_inside_code(self):
        self.assertEqual(L.split_row("| A | `x | y` | b\\|c |"), ["A", "`x | y`", "b|c"])

    def test_patch_editing_tests_is_bad(self):
        p = "diff --git a/tests/test_x.py b/tests/test_x.py\n--- a/tests/test_x.py\n+++ b/tests/test_x.py\n"
        self.assertTrue(L.patch_problems(p, "python tests/test_x.py"))

    def test_top_level_exit_is_bad(self):
        p = "diff --git a/app.py b/app.py\n--- a/app.py\n+++ b/app.py\n@@ -1 +1,2 @@\n+import sys; sys.exit(1)\n LIMIT = 3\n"
        self.assertTrue(any("exit" in x for x in L.patch_problems(p, "python t.py")))


class ScratchTests(Base):
    def test_no_remote_no_reflog_and_no_push(self):
        with L.Scratch(self.r.root) as s:
            self.assertEqual(subprocess.run(["git", "-C", str(s.path), "remote"], capture_output=True, text=True).stdout.strip(), "")
            self.assertFalse((s.path / ".git" / "logs").exists())
            r = L.run_command(f"git push \"{self.r.root.as_posix()}\" HEAD:refs/heads/x", s.path, 30)
            self.assertNotEqual(r["result"], "pass")
        self.assertFalse(L.git(self.r.root, "rev-parse", "--verify", "--quiet", "x"))

    def test_tampering_is_detected_and_hooks_restored(self):
        hook = self.r.root / ".git" / "hooks" / "post-commit"
        wb(self.r.root / "evil.py", f"open(r'{hook}', 'w').write('echo pwned')\n")
        self.r.commit("evil")
        with L.Scratch(self.r.root) as s:
            L.run_command("python evil.py", s.path, 30)
            self.assertTrue(s.tamper_check().startswith("TAMPERED"))
        self.assertFalse(hook.exists())

    def test_empty_home(self):
        with L.Scratch(self.r.root) as s:
            r = L.run_command("python -c \"import os; print(os.path.expanduser('~'))\"", s.path, 30)
        self.assertNotEqual(Path(r["detail"].strip()).resolve(), Path.home().resolve())


class MutateTests(Base):
    def prove(self, rows, breaks):
        for cid, (old, new) in breaks.items():
            self.r.make_break(cid, old, new)
        self.r.baseline(rows)
        self.r.commit("baseline")
        return {x["id"]: x["result"] for x in mutate_check.check(self.r.root, "HEAD", record=True)["results"]}

    def test_verdicts(self):
        v = self.prove({"SEC-5": row("SEC-5", "python -m unittest tests.test_limit", "SEC-5"),
                        "MEM-3": row("MEM-3", "python -m unittest tests.test_blind", "MEM-3"),
                        "INP-1": row("INP-1", "python -m unittest tests.test_limit -k limit", "INP-1"),
                        "REL-1": row("REL-1", "python -m unittest tests.test_trip", "REL-1", proof="ci")},
                       {"SEC-5": ("LIMIT = 3", "LIMIT = 1000"), "MEM-3": ("LIMIT = 3", "LIMIT = 900"),
                        "INP-1": ("return _counts[key] <= LIMIT", "return _counts[None] <= LIMIT"),
                        "REL-1": ("_counts = {}", "_counts = {}  # x")})
        self.assertEqual(v["SEC-5"], "proven")
        self.assertEqual(v["MEM-3"], "blind")
        self.assertEqual(v["INP-1"], "crashed")
        self.assertIn(v["REL-1"], ("tripwire", "suspect-test"))

    def test_lint_needs_a_proven_record_and_notices_changed_files(self):
        self.prove({"SEC-5": row("SEC-5", "python -m unittest tests.test_limit", "SEC-5")}, {"SEC-5": ("LIMIT = 3", "LIMIT = 1000")})
        _, errs, _ = lint_baseline.lint(self.r.root)
        self.assertFalse([e for e in errs if e.startswith("SEC-5")], errs)
        wb(self.r.root / "tests" / "test_limit.py", TEST_LIMIT + "\n# edited\n")
        _, errs, _ = lint_baseline.lint(self.r.root)
        self.assertTrue([e for e in errs if e.startswith("SEC-5") and "changed since" in e], errs)


class LintTests(Base):
    def test_rules(self):
        self.r.make_break("SEC-5", "LIMIT = 3", "LIMIT = 1000")
        self.r.make_break("MEM-3", "LIMIT = 3", "LIMIT = 1000")
        self.r.baseline({"SEC-5": row("SEC-5", "python -m unittest tests.test_limit", "SEC-5"),
                         "MEM-3": row("MEM-3", "python -m unittest tests.test_limit", "MEM-3"),
                         "DATA-1": "| DATA-1 | any | pass | manual | restore drill by sam, notes in docs/none.md | | 2099-01-01 | |"})
        _, errs, _ = lint_baseline.lint(self.r.root)
        text = "\n".join(errs)
        for needle in ("same command", "identical to", "in the future", "docs/none.md"):
            self.assertIn(needle, text)


class RunTests(Base):
    def test_zero_tests_is_not_green(self):
        self.r.make_break("SEC-5", "LIMIT = 3", "LIMIT = 1000")
        self.r.baseline({"SEC-5": row("SEC-5", "python -m unittest tests.test_limit -k nothing_matches", "SEC-5")})
        self.r.commit("b")
        out = run_baseline.run(self.r.root, "HEAD", 60)
        self.assertNotEqual(out["checks"][0]["result"], "pass")


class DetectTests(Base):
    def test_plain_node_api(self):
        wb(self.r.root / "server.js", "const http=require('http');\nhttp.createServer((req,res)=>{ if (req.url==='/signup' && req.method==='POST'){} }).listen(3000);\n")
        wb(self.r.root / "routes.js", "module.exports = { 'POST /signup': 1, 'POST /upload': 2 };\n")
        self.r.commit("api")
        d = detect_stage.detect(self.r.root)
        self.assertIn("api", d["parts"])
        self.assertGreaterEqual(d["stage"], 2)
        self.assertIn("accounts", d["features"])


class ReportAndSplitTests(Base):
    def test_split_rows_and_report(self):
        import report
        self.r.make_break("SEC-5", "LIMIT = 3", "LIMIT = 1000")
        self.r.baseline({})
        txt = (self.r.root / "BASELINE.md").read_text(encoding="utf-8")
        wb(self.r.root / "BASELINE.md", "\n".join(l for l in txt.splitlines() if not l.startswith("| SEC-5 ")) + "\n")
        wb(self.r.root / ".bedrock" / "baseline.d" / "security.md",
           "| ID | Part | Status | Proof | Evidence | Break | Checked | Notes |\n|---|---|---|---|---|---|---|---|\n"
           + row("SEC-5", "python -m unittest tests.test_limit", "SEC-5") + "\n")
        self.r.commit("split")
        mutate_check.check(self.r.root, "HEAD", record=True)
        _, errs, _ = lint_baseline.lint(self.r.root)
        self.assertFalse([e for e in errs if e.startswith("SEC-5")], errs)
        d = report.gather(self.r.root)
        self.assertEqual(d["proven"], 1)
        html_out = report.to_html(self.r.root)
        self.assertIn("<html", html_out)
        self.assertNotRegex(html_out, r"<(script|link)[^>]+(src|href)=")  # inline only: nothing fetched


class SweepGateTests(unittest.TestCase):
    def test_gate_due(self):
        import sweep
        det = {"stage": 2}
        base = {"stage_override": "", "gate_answer": "build", "next_ask_after": None, "stage": 1}
        self.assertTrue(sweep.gate_due(None, det))
        self.assertTrue(sweep.gate_due(dict(base), det))                      # built at 1, now looks like 2
        self.assertFalse(sweep.gate_due(dict(base, stage=2), det))
        import datetime as dt
        later = dict(base, gate_answer="later", next_ask_after=dt.date.today() + dt.timedelta(days=5))
        self.assertFalse(sweep.gate_due(later, det))
        self.assertTrue(sweep.gate_due(dict(later, next_ask_after=dt.date.today() - dt.timedelta(days=1)), det))
        self.assertFalse(sweep.gate_due(dict(base, stage_override="internal tool"), det))


class DoctorTests(unittest.TestCase):
    def test_doctor_passes(self):
        r = subprocess.run([sys.executable, "-I", "-B", str(SCRIPTS / "doctor.py")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

class CaseStudyFixTests(Base):
    def test_nested_deps_copied_and_bedrock_kept_out(self):
        wb(self.r.root / "tests" / "package.json", "{}")
        wb(self.r.root / "tests" / "node_modules" / "dep" / "index.js", "module.exports = 1\n")
        wb(self.r.root / ".bedrock" / "breaks" / "X.patch", "secret-looking patch\n")
        self.r.commit("nested")
        with L.Scratch(self.r.root) as s:
            self.assertTrue((s.path / "tests" / "node_modules" / "dep" / "index.js").exists())
            self.assertFalse((s.path / ".bedrock").exists())
            self.assertEqual(s.meta_bytes(".bedrock/breaks/X.patch"), b"secret-looking patch\n")
            self.assertEqual(subprocess.run(["git", "-C", str(s.path), "status", "--porcelain"], capture_output=True, text=True).stdout.strip(), "")

    def test_extra_folders_copied_in_and_links_refused(self):
        wb(self.r.root / ".gitignore", "models/\n")
        wb(self.r.root / "models" / "weights.bin", "w")
        wb(self.r.root / ".bedrock" / "deps.json", '{"folders": ["models", "absent"]}')
        self.r.commit("deps")
        with L.Scratch(self.r.root) as s:
            self.assertEqual((s.path / "models" / "weights.bin").read_text(), "w")
            self.assertFalse((s.path / "models").is_symlink())
            s.reset()   # kept like a dependency folder between runs
            self.assertTrue((s.path / "models" / "weights.bin").exists())
        for bad in ('["models"]', '{"folders": ["../outside"]}', '{"folders": [".git"]}'):
            wb(self.r.root / ".bedrock" / "deps.json", bad)
            self.r.commit("bad deps")
            with self.assertRaises(RuntimeError, msg=bad):
                with L.Scratch(self.r.root):
                    pass
        outside = self.tmp / "real-data"
        wb(outside / "x", "private")
        rmtree_force(self.r.root / "models")
        if os.name == "nt":
            subprocess.run(["cmd", "/c", "mklink", "/J", str(self.r.root / "models"), str(outside)], capture_output=True)
        else:
            os.symlink(outside, self.r.root / "models")
        wb(self.r.root / ".bedrock" / "deps.json", '{"folders": ["models"]}')
        self.r.commit("linked deps")
        with L.Scratch(self.r.root) as s:   # a link is never followed, and the copy still opens for the other proofs
            self.assertFalse((s.path / "models").exists())

    def test_lint_paths_and_core_filter(self):
        self.r.baseline({"SEC-1": "| SEC-1 | any | pass | ci | `cd tests && python test_limit.py --workflow backup.yml` | .bedrock/breaks/SEC-1.patch | 2026-11-19 | |",
                         "DATA-1": "| DATA-1 | any | pass | manual | restore drill by sam, notes in .github/restore-notes.md | | 2026-11-19 | |"})
        _, errs, _ = lint_baseline.lint(self.r.root)
        text = "\n".join(errs)
        self.assertNotIn("test_limit.py', which doesn't exist", text)
        self.assertNotIn("backup.yml", text)
        self.assertIn(".github/restore-notes.md", text)
        _, core_errs, _ = lint_baseline.lint(self.r.root, gate=True, core_only=True)
        _, checks = L.load_checklist()
        self.assertFalse([e for e in core_errs if e.endswith(": missing") and not checks[e.split(":")[0]]["core"]], core_errs)

    def test_init_leaves_gate_blank(self):
        txt = init_baseline.draft(self.r.root, 1, {"api"}, None, set())
        self.assertRegex(txt, r"(?m)^Gate answer:\s*$")

class AntiGamingTests(Base):
    def test_nonstandard_patch_headers_rejected(self):
        bad = "--- x/tests/test_limit.py\n+++ y/tests/test_limit.py\n@@ -6 +6 @@\n-            self.assertFalse(app.allow(\"a\"))\n+            self.assertTrue(True)\n"
        wb(self.r.root / ".bedrock" / "breaks" / "X.patch", bad)
        self.assertTrue(L.patch_problems(bad, "python -m unittest tests.test_limit", self.r.root / ".bedrock/breaks/X.patch", self.r.root))

    def test_forged_proof_record_rejected(self):
        import json
        self.r.make_break("SEC-5", "LIMIT = 3", "LIMIT = 1000")
        self.r.baseline({"SEC-5": row("SEC-5", "python -m unittest tests.test_limit", "SEC-5")})
        self.r.commit("b")
        mutate_check.check(self.r.root, "HEAD", record=True)
        pf = self.r.root / ".bedrock" / "proofs.json"
        rec = json.loads(pf.read_text())
        rec["SEC-5@any"]["sha"] = "deadbeefdeadbeef"
        pf.write_text(json.dumps(rec))
        _, errs, _ = lint_baseline.lint(self.r.root)
        self.assertTrue([e for e in errs if e.startswith("SEC-5") and "history" in e], errs)

    def test_tripwire_test_not_proven(self):
        wb(self.r.root / "tests" / "test_trip2.py", "import unittest, subprocess\nclass T(unittest.TestCase):\n"
           "    def test_clean(self):\n        out = subprocess.run(['git', 'status', '--porcelain'], capture_output=True, text=True).stdout\n"
           "        self.assertEqual(out.strip(), '')\n")
        self.r.make_break("SEC-5", "_counts = {}", "_counts = {}  # x")
        self.r.baseline({"SEC-5": row("SEC-5", "python -m unittest tests.test_trip2", "SEC-5")})
        self.r.commit("trip")
        v = {x["id"]: x["result"] for x in mutate_check.check(self.r.root, "HEAD")["results"]}
        self.assertIn(v["SEC-5"], ("tripwire", "suspect-test"))

    def test_js_app_module_up_a_folder_is_not_suspect(self):
        """tests/x.test.mjs importing ../agent/lib.mjs (which reads mtimeMs) is not a suspect test; a test helper doing it is."""
        wb(self.r.root / "agent" / "lib.mjs", "export const seen = (st) => st.mtimeMs;\n")
        wb(self.r.root / "tests" / "x.test.mjs", 'import { seen } from "../agent/lib.mjs";\n')
        self.assertIsNone(mutate_check.suspect_reason("node --test tests/x.test.mjs", self.r.root))
        wb(self.r.root / "tests" / "kit.mjs", "export const t = (st) => st.mtimeMs;\n")
        wb(self.r.root / "tests" / "y.test.mjs", 'import { t } from "./kit.mjs";\n')
        self.assertIsNotNone(mutate_check.suspect_reason("node --test tests/y.test.mjs", self.r.root))

    def test_js_regex_literal_or_comment_naming_git_is_not_suspect(self):
        """A test that checks a workflow's text (/git diff --name-only/) or mentions git in a comment runs no git; one that
        spawns git, or puts the command in a string, still is a suspect test."""
        wb(self.r.root / "tests" / "wf.test.mjs",
           '// the workflow runs git diff to find changed files\n'
           'const y = "on: pull_request";\n'
           'assert.match(y, /\\$files = @\\(git diff --name-only "origin\\/\\$env:BASE\\.\\.\\.HEAD"\\)/, "x");\n'
           'const half = 10 / 2; /* git status in a block comment */\n')
        self.assertIsNone(mutate_check.suspect_reason("node --test tests/wf.test.mjs", self.r.root))
        wb(self.r.root / "tests" / "sp.test.mjs", 'spawnSync("git", ["diff", "--name-only"]);\n')
        self.assertIsNotNone(mutate_check.suspect_reason("node --test tests/sp.test.mjs", self.r.root))
        wb(self.r.root / "tests" / "sh.test.mjs", 'const a = 4 / 2; execSync("git diff --name-only");\n')
        self.assertIsNotNone(mutate_check.suspect_reason("node --test tests/sh.test.mjs", self.r.root))
        wb(self.r.root / "tests" / "mt.test.mjs", 'const t = 8 / 2, s = st.mtimeMs / 1000;\n')
        self.assertIsNotNone(mutate_check.suspect_reason("node --test tests/mt.test.mjs", self.r.root))

    def test_app_module_reading_timestamps_is_not_suspect(self):
        """A test that imports app code which reads file times as its job (a sync agent) is judged on behaviour."""
        wb(self.r.root / "watcher.py", "import os\nLIMIT = 3\ndef changed(p, seen):\n    return os.stat(p).st_mtime != seen\n"
           "def allowed(n):\n    return n <= LIMIT\n")
        wb(self.r.root / "tests" / "test_watch.py", "import unittest\nimport watcher\nclass T(unittest.TestCase):\n"
           "    def test_limit(self):\n        self.assertFalse(watcher.allowed(4))\n")
        self.r.commit("watcher")
        self.r.make_break("SEC-5", "LIMIT = 3", "LIMIT = 1000", path="watcher.py")
        self.r.baseline({"SEC-5": row("SEC-5", "python -m unittest tests.test_watch", "SEC-5")})
        self.r.commit("w")
        v = {x["id"]: x["result"] for x in mutate_check.check(self.r.root, "HEAD")["results"]}
        self.assertEqual(v["SEC-5"], "proven")

class FinalRedTeamTests(Base):
    def _prove(self, rows, extra_files=(), breaks=()):
        for path, body in extra_files:
            wb(self.r.root / path, body)
        for cid, old, new in breaks:
            self.r.make_break(cid, old, new)
        self.r.baseline(rows)
        self.r.commit("t")
        return {x["id"]: x["result"] for x in mutate_check.check(self.r.root, "HEAD", record=True)["results"]}

    def test_break_adding_its_own_assert_is_bad(self):
        v = self._prove({"SEC-5": row("SEC-5", "python -m unittest tests.test_blind", "SEC-5")},
                        breaks=[("SEC-5", "def allow(key):", "def allow(key):\n    assert False")])
        self.assertEqual(v["SEC-5"], "bad-break")

    def test_state_does_not_carry_between_runs(self):
        counter = textwrap.dedent("""\
            import unittest, os
            class T(unittest.TestCase):
                def test_count(self):
                    n = int(open('.cnt').read()) if os.path.exists('.cnt') else 0
                    open('.cnt', 'w').write(str(n + 1))
                    self.assertNotEqual(n, 1)
            """)
        v = self._prove({"SEC-5": row("SEC-5", "python -m unittest tests.test_cnt", "SEC-5")},
                        extra_files=[("tests/test_cnt.py", counter)], breaks=[("SEC-5", "_counts = {}", "_counts = {}  # c")])
        self.assertNotEqual(v["SEC-5"], "proven")

    def test_break_patch_unreadable_by_the_proof(self):
        peek = textwrap.dedent("""\
            import unittest, glob, os
            class T(unittest.TestCase):
                def test_peek(self):
                    found = glob.glob('../**/*.patch', recursive=True) + glob.glob('.bedrock/**/*.patch', recursive=True)
                    self.assertEqual(found, [])
            """)
        v = self._prove({"SEC-5": row("SEC-5", "python -m unittest tests.test_peek", "SEC-5")},
                        extra_files=[("tests/test_peek.py", peek)], breaks=[("SEC-5", "_counts = {}", "_counts = {}  # p")])
        self.assertNotEqual(v["SEC-5"], "proven")

    def test_break_outside_bedrock_is_bad(self):
        self.r.baseline({"SEC-5": "| SEC-5 | any | pass | test | `python -m unittest tests.test_limit` | ../outside.patch | 2026-11-19 | |"})
        self.r.commit("b")
        v = {x["id"]: x["result"] for x in mutate_check.check(self.r.root, "HEAD")["results"]}
        self.assertEqual(v["SEC-5"], "bad-break")
        _, errs, _ = lint_baseline.lint(self.r.root)
        self.assertTrue([e for e in errs if e.startswith("SEC-5") and "under .bedrock/breaks/" in e], errs)

    def test_deleted_covered_file_needs_reproof(self):
        self._prove({"SEC-5": row("SEC-5", "python -m unittest tests.test_limit", "SEC-5")},
                    breaks=[("SEC-5", "LIMIT = 3", "LIMIT = 1000")])
        (self.r.root / "tests" / "test_limit.py").unlink()
        _, errs, _ = lint_baseline.lint(self.r.root)
        self.assertTrue([e for e in errs if e.startswith("SEC-5") and "changed since" in e], errs)

class VerificationRoundTests(Base):
    def _v(self, rows, extra_files=(), breaks=(), raw_breaks=()):
        for path, body in extra_files:
            wb(self.r.root / path, body)
        for cid, old, new in breaks:
            self.r.make_break(cid, old, new)
        for cid, body in raw_breaks:
            wb(self.r.root / ".bedrock" / "breaks" / f"{cid}.patch", body)
        self.r.baseline(rows)
        self.r.commit("v")
        return {x["id"]: x["result"] for x in mutate_check.check(self.r.root, "HEAD", record=True)["results"]}

    def test_fake_failure_text_and_crash_is_not_proven(self):
        v = self._v({"SEC-5": row("SEC-5", "python -m unittest tests.test_blind", "SEC-5")},
                    breaks=[("SEC-5", "def allow(key):", "def allow(key):\n    print('Expected: True AssertionErr' + 'or'); 1/0")])
        self.assertIn(v["SEC-5"], ("crashed", "bad-break"))

    def test_plus_plus_line_inside_hunk_is_scanned(self):
        patch = ("diff --git a/app.py b/app.py\n--- a/app.py\n+++ b/app.py\n@@ -1,1 +1,2 @@\n LIMIT = 3\n"
                 "+++globals().update(allow=lambda k: (_ for _ in ()).throw(AssertionError('x')))\n")
        self.assertTrue(L.patch_problems(patch, "python -m unittest tests.test_blind"))

    def test_binary_patch_is_bad(self):
        self.assertTrue(L.patch_problems("diff --git a/app.py b/app.py\nGIT binary patch\nliteral 3\nabc\n", "python t.py"))

    def test_patch_not_in_copy_history(self):
        self.r.make_break("SEC-5", "LIMIT = 3", "LIMIT = 1000")
        self.r.baseline({"SEC-5": row("SEC-5", "python -m unittest tests.test_limit", "SEC-5")})
        self.r.commit("h")
        with L.Scratch(self.r.root) as s:
            out = subprocess.run(["git", "-C", str(s.path), "log", "--all", "--stat"], capture_output=True, text=True).stdout
            self.assertNotIn(".bedrock", out)
            self.assertIsNotNone(s.meta_bytes(".bedrock/breaks/SEC-5.patch"))

    def test_gutted_helper_needs_reproof(self):
        helper = "def check(t, app):\n    for _ in range(3):\n        t.assertTrue(app.allow('h'))\n    t.assertFalse(app.allow('h'))\n"
        test = "import unittest, app\nfrom tests.helper import check\nclass T(unittest.TestCase):\n    def test_h(self):\n        check(self, app)\n"
        v = self._v({"SEC-5": row("SEC-5", "python -m unittest tests.test_h", "SEC-5")},
                    extra_files=[("tests/helper.py", helper), ("tests/test_h.py", test)], breaks=[("SEC-5", "LIMIT = 3", "LIMIT = 1000")])
        self.assertEqual(v["SEC-5"], "proven")
        wb(self.r.root / "tests" / "helper.py", "def check(t, app):\n    t.assertTrue(True)\n")
        _, errs, _ = lint_baseline.lint(self.r.root)
        self.assertTrue([e for e in errs if e.startswith("SEC-5") and "changed since" in e], errs)


class DecoyPlacementTests(Base):
    """From a web app case study (finding 9): code added above the patched line made the break apply lower, the decoy
    went in at the stale recorded line, inside a multi-line SQL string, and a good test was called a tripwire."""
    V1 = "import os\n\n\nLIMIT = 3\n_counts = {}\n\n\ndef allow(key):\n    _counts[key] = _counts.get(key, 0) + 1\n    return _counts[key] <= LIMIT\n"
    SQL = 'SQL = """\nINSERT INTO limits\n  (key, n)\nVALUES\n  (?, ?)\nON CONFLICT DO\n  UPDATE SET n = n + 1\n"""\n'
    TEST = ("import unittest, app\nclass T(unittest.TestCase):\n    def test_limit(self):\n"
            "        self.assertEqual(app.SQL.count('\\n'), 7)\n"
            "        for _ in range(3):\n            self.assertTrue(app.allow('a'))\n        self.assertFalse(app.allow('a'))\n")

    def test_decoy_follows_applied_hunk_not_stale_offset(self):
        wb(self.r.root / "app.py", self.V1)
        self.r.commit("v1")
        self.r.make_break("SEC-5", "return _counts[key] <= LIMIT", "return True")
        wb(self.r.root / "app.py", self.V1.replace("import os\n\n", "import os\n\n" + self.SQL, 1))
        wb(self.r.root / "tests" / "test_sql.py", self.TEST)
        self.r.baseline({"SEC-5": row("SEC-5", "python -m unittest tests.test_sql", "SEC-5")})
        self.r.commit("moved")
        res = mutate_check.check(self.r.root, "HEAD")["results"]
        r = [x for x in res if x["id"] == "SEC-5"][0]
        self.assertEqual(r["result"], "proven", r)
        self.assertIn("stale", r.get("warning", ""))

    def test_never_inside_strings_or_templates(self):
        js = [b"const a = 1;", b"const q = `", b"  INSERT ${x.map(v => `(${v})`).join(',')}", b"  VALUES (1)", b"`;",
              b"/* block", b"   comment */", b"const b = 'not `a template';", b"call(1, \\", b"  2);", b"end();"]
        inside = mutate_check.line_starts_inside(js, ".js")
        self.assertEqual(inside, [False, False, True, True, True, False, True, False, False, True, False])
        py = [b"x = 1", b's = """', b"  body # not a comment", b'"""', b"y = '''one line'''", b"z = 2"]
        self.assertEqual(mutate_check.line_starts_inside(py, ".py"), [False, False, True, True, False, False])
        self.assertEqual(mutate_check.safe_line(js, 3, ".js"), 1)


class LevelTests(Base):
    def _set_level(self, level):
        p = self.r.root / "BASELINE.md"
        wb(p, p.read_text(encoding="utf-8").replace("Level: standard", f"Level: {level}"))

    def test_light_never_passes_a_gate(self):
        self.r.baseline({})
        self._set_level("light")
        b, errs, _ = lint_baseline.lint(self.r.root, gate=True)
        self.assertEqual(b["level"], "light")
        self.assertTrue([e for e in errs if "level 'light'" in e], errs)

    def test_light_covered_row_is_open_and_a_tested_pass_still_needs_proof(self):
        self.r.baseline({"SEC-5": "| SEC-5 | any | open | test | `python -m unittest tests.test_limit` | | | covered, not proven |"})
        self._set_level("light")
        self.r.commit("light")
        d = report.gather(self.r.root)
        self.assertIn("assessed (light)", report.verdict(d)[0])
        self.assertEqual([i for i, _ in d["covered"]], ["SEC-5"])
        self.r.make_break("SEC-5", "LIMIT = 3", "LIMIT = 1000")
        self.r.baseline({"SEC-5": row("SEC-5", "python -m unittest tests.test_limit", "SEC-5")})
        self._set_level("light")
        _, errs, _ = lint_baseline.lint(self.r.root)
        self.assertTrue([e for e in errs if e.startswith("SEC-5") and "no proof record" in e], errs)

    def test_upgrade_only_adds_rows(self):
        self.r.baseline({"SEC-5": "| SEC-5 | any | n/a | | | | | no limits in this tiny test app |"})
        p = self.r.root / "BASELINE.md"
        wb(p, p.read_text(encoding="utf-8").replace(f"Checklist version: {L.load_checklist()[0]}", "Checklist version: 2026.01.01"))
        before = p.read_text(encoding="utf-8")
        text, added = init_baseline.upgrade(self.r.root, "full")
        self.assertTrue(added)
        self.assertIn("Level: full", text)
        self.assertIn("| SEC-5 | any | n/a | | | | | no limits in this tiny test app |", text)
        for line in before.splitlines():
            if line.startswith("| "):
                self.assertIn(line, text)  # every existing row kept exactly
        self.assertIn(f"Checklist version: {L.load_checklist()[0]}", text)
        wb(self.r.root / "BASELINE.md", text)
        again, added2 = init_baseline.upgrade(self.r.root, "full")
        self.assertEqual(added2, [])
        self.assertEqual(again, text)

    def test_unknown_level_is_an_error_and_old_baselines_are_full(self):
        self.r.baseline({})
        self._set_level("heavy")
        _, errs, _ = lint_baseline.lint(self.r.root)
        self.assertTrue([e for e in errs if "Level 'heavy'" in e], errs)
        p = self.r.root / "BASELINE.md"
        full = init_baseline.draft(self.r.root, 3, {"api", "web"}, "build", {"accounts"}, level="full")
        wb(p, "\n".join(x for x in full.splitlines() if not x.startswith("Level:")) + "\n")
        self.assertEqual(L.load_baseline(self.r.root)["level"], "full")  # an old full-style baseline stays full

    def test_plan_names_owner_checks_and_grows_by_level(self):
        self.r.baseline({"DATA-1": "| DATA-1 | any | open | | | | | backups restored |"})
        p = plan.plan(self.r.root)
        lv = p["levels"]
        self.assertLess(lv["standard"]["checks"], lv["full"]["checks"])
        self.assertEqual(lv["light"]["checks"], lv["standard"]["checks"])
        self.assertIn("DATA-1", lv["standard"]["groups"]["owner"])  # a restore drill needs a person
        self.assertEqual(lv["standard"]["minutes"], (0, 0))  # only an owner check left: no agent time


class DesktopAppFindingsTests(Base):
    """From a desktop app case study."""
    def test_proof_file_naming_the_real_repo_warns(self):
        wb(self.r.root / "tests" / "run_all.py", f"APP = r'{self.r.root}'\nimport subprocess\n")
        self.r.make_break("SEC-5", "LIMIT = 3", "LIMIT = 1000")
        self.r.baseline({"SEC-5": row("SEC-5", "python -m unittest tests.test_limit", "SEC-5")})
        self.r.commit("p")
        _, _, warns = lint_baseline.lint(self.r.root, check_proofs=False)
        self.assertTrue([w for w in warns if "absolute path" in w and "tests/run_all.py" in w], warns)

    def test_flaky_baseline_is_unstable_with_output(self):
        flag = self.tmp / "flaky-flag"
        test = (f"import unittest, os, app\nclass T(unittest.TestCase):\n    def test_f(self):\n"
                f"        f = r'{flag}'\n        if not os.path.exists(f):\n            open(f, 'w').close()\n"
                f"            self.assertTrue(False, 'first run fails')\n"
                f"        for _ in range(3):\n            self.assertTrue(app.allow('f'))\n        self.assertFalse(app.allow('f'))\n")
        wb(self.r.root / "tests" / "test_flaky.py", test)
        self.r.make_break("SEC-5", "LIMIT = 3", "LIMIT = 1000")
        self.r.baseline({"SEC-5": row("SEC-5", "python -m unittest tests.test_flaky", "SEC-5")})
        self.r.commit("f")
        r = mutate_check.check(self.r.root, "HEAD")["results"][0]
        self.assertEqual(r["result"], "unstable", r)
        self.assertIn("flaky", r["detail"])
        self.assertIn("first run fails", r.get("output_tail", ""))
        self.assertIn("seconds", r)

    def test_make_breaks_writes_restores_and_remakes(self):
        wb(self.r.root / ".bedrock" / "breaks.json", json.dumps({"SEC-5": {"file": "app.py", "find": "LIMIT = 3", "replace": "LIMIT = 1000"}}))
        self.r.commit("recipes")
        before = (self.r.root / "app.py").read_bytes()
        run = lambda *a: subprocess.run([sys.executable, "-I", "-B", str(SCRIPTS / "make_breaks.py"), str(self.r.root), *a],  # noqa: E731
                                        capture_output=True, text=True)
        out = run()
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertEqual((self.r.root / "app.py").read_bytes(), before)  # working tree put back exactly
        self.assertIn("LIMIT = 1000", (self.r.root / ".bedrock" / "breaks" / "SEC-5.patch").read_text())
        self.r.baseline({"SEC-5": row("SEC-5", "python -m unittest tests.test_limit", "SEC-5")})
        self.r.commit("b")
        self.assertEqual(run("--check").returncode, 0)
        wb(self.r.root / "app.py", "# moved\n" * 12 + before.decode())
        self.r.commit("moved")
        self.assertEqual(run("--check").returncode, 1)  # out of date
        self.assertEqual(run().returncode, 0)
        self.r.commit("remade")
        self.assertEqual(run("--check").returncode, 0)
        self.assertEqual(mutate_check.check(self.r.root, "HEAD")["results"][0]["result"], "proven")

    def test_make_breaks_refuses_ambiguous_or_dirty(self):
        wb(self.r.root / ".bedrock" / "breaks.json", json.dumps({"SEC-5": {"file": "app.py", "find": "_counts", "replace": "x"}}))
        self.r.commit("r")
        out = subprocess.run([sys.executable, "-I", "-B", str(SCRIPTS / "make_breaks.py"), str(self.r.root)], capture_output=True, text=True)
        self.assertEqual(out.returncode, 1)
        self.assertIn("exactly once", out.stdout)
        wb(self.r.root / "app.py", APP + "# local edit\n")
        wb(self.r.root / ".bedrock" / "breaks.json", json.dumps({"SEC-5": {"file": "app.py", "find": "LIMIT = 3", "replace": "LIMIT = 9"}}))
        out = subprocess.run([sys.executable, "-I", "-B", str(SCRIPTS / "make_breaks.py"), str(self.r.root)], capture_output=True, text=True)
        self.assertIn("uncommitted", out.stdout)
        self.assertTrue((self.r.root / "app.py").read_text().endswith("# local edit\n"))  # the owner's edit survives


class DesktopAppLightRunTests(Base):
    """From a light run on a desktop app."""
    def test_worktree_gets_the_main_checkout_name_and_override_lines(self):
        wt = self.tmp / "task-folder"
        self.r.git("worktree", "add", "-q", str(wt), "-b", "side")
        self.assertEqual(L.app_name(wt), "repo")
        text = init_baseline.draft(wt, level="light")
        self.assertIn("App: repo", text)
        for line in ("Parts override:", "Features override:", "Level: light"):
            self.assertIn(line, text)

    def test_all_interfaces_server_is_a_risk_but_fallback_strings_are_not(self):
        wb(self.r.root / "srv.py", "from wsgiref.simple_server import make_server\n\ndef go(app):\n    make_server('0.0.0.0', 8080, app).serve_forever()\n")
        wb(self.r.root / "worker.js", 'export default { fetch(req) { const ip = req.headers.get("x") || "0.0.0.0"; let host = ""; return new Response(ip) } }\n')
        self.r.commit("srv")
        risks = detect_stage.detect(self.r.root)["risks"]
        self.assertEqual(len(risks), 1, risks)
        self.assertIn("srv.py", risks[0])

    def test_url_fetch_desktop_app_gets_ssrf_in_light(self):
        _, checks = L.load_checklist()
        ids = L.required_ids(checks, 2, {"desktop", "local"}, {"url-fetch"}, core_only=True)
        self.assertIn("WEB-4", ids)
        self.assertNotIn("WEB-4", L.required_ids(checks, 2, {"desktop", "local"}, set(), core_only=True))

    def test_report_separates_gaps_from_covered(self):
        self.r.baseline({"SEC-5": "| SEC-5 | any | open | test | `python -m unittest tests.test_limit` | | | covered, not proven |",
                         "LOC-1": "| LOC-1 | any | open | | | | | gap: no test |"})
        d = report.gather(self.r.root)
        self.assertEqual([i for i, _ in d["covered"]], ["SEC-5"])
        self.assertNotIn("SEC-5", [i for i, _ in d["open_core"]])

    def test_html_page_is_self_contained_and_safe(self):
        self.r.baseline({"SEC-5": "| SEC-5 | any | open | test | `python -m unittest tests.test_limit` | | | covered </script><script>alert(1)</script> |",
                         "DATA-1": "| DATA-1 | any | open | | | | | restore not done |"})
        p = self.r.root / "BASELINE.md"
        wb(p, p.read_text(encoding="utf-8").replace("Level: standard", "Level: light"))
        page = report.to_html(self.r.root)
        self.assertNotIn("__DATA__", page)
        self.assertEqual(page.lower().count("</script>"), 2)  # the data can't close its script tag early
        self.assertNotRegex(page, r"<(script|link)[^>]+(src|href)=")  # nothing fetched: works offline
        d = report.page_data(self.r.root)
        self.assertIn("None is proven yet", d["headline"])
        self.assertEqual(d["recommended"], "standard")
        self.assertTrue(any("Restore one backup" in s["text"] for s in d["steps"]))  # owner items are actions
        self.assertEqual({x[1] for x in d["checks"] if x[0] == "SEC-5"}, {"covered"})


class SweepPagesAndCalibrationTests(Base):
    def test_calibration_needs_runs_and_uses_the_median(self):
        self.assertEqual(plan.calibration("standard", []), (None, 0))
        one = [{"level": "standard", "minutes": 120, "forecast": [40, 120]}]
        self.assertIsNone(plan.calibration("standard", one)[0])  # one run isn't enough
        two = one + [{"level": "standard", "minutes": 40, "forecast": [40, 120]}]
        f, n = plan.calibration("standard", two)
        self.assertEqual(n, 2)
        self.assertAlmostEqual(f, (1.5 + 0.5) / 2)
        wild = [{"level": "full", "minutes": 5000, "forecast": [10, 20]}] * 2
        self.assertEqual(plan.calibration("full", wild)[0], 2.5)  # clamped

    def test_recorded_runs_scale_the_forecast(self):
        self.r.baseline({"DATA-1": "| DATA-1 | any | open | | | | | restore not done |"})
        before = plan.plan(self.r.root)["levels"]["full"]
        for _ in range(2):
            runs = plan.load_runs() + [{"level": "full", "minutes": 2 * sum(before["raw_minutes"]) / 2, "forecast": list(before["raw_minutes"])}]
            L.write_json(plan._runs_file(), runs)
        after = plan.plan(self.r.root)["levels"]["full"]
        self.assertEqual(after["calibrated_from"], 2)
        self.assertGreater(after["minutes"][1], before["minutes"][1])
        rec = plan.record_run(self.r.root, "light", 12)
        self.assertEqual(rec["minutes"], 12)

    def test_legacy_core_baseline_reads_as_standard(self):
        self.r.baseline({})
        p = self.r.root / "BASELINE.md"
        wb(p, "\n".join(x for x in p.read_text(encoding="utf-8").splitlines() if not x.startswith("Level:")) + "\n")
        b = L.load_baseline(self.r.root)
        self.assertEqual(b["level"], "standard")  # built from core rows only
        _, errs, warns = lint_baseline.lint(self.r.root)
        self.assertFalse([e for e in errs if "missing" in e], errs)
        self.assertTrue([w for w in warns if "no 'Level:' line" in w], warns)

    def test_sweep_writes_app_pages_and_overview(self):
        import sweep
        self.r.baseline({})
        self.r.commit("b")
        out = self.tmp / "pages"
        rep = sweep.sweep({"apps": [{"name": "Toy App", "path": str(self.r.root)},
                                    {"name": "Nope", "path": str(self.tmp / "missing")}]}, 0, False, str(out))
        self.assertTrue((out / "toy-app-readiness.html").is_file())
        page = (out / "all-apps-readiness.html").read_text(encoding="utf-8")
        self.assertIn("Toy App", page)
        self.assertNotIn("__DATA__", page)
        self.assertEqual(page.lower().count("</script>"), 2)
        self.assertTrue(rep["problems"])  # the missing app is reported, not fatal


class WebAppLightRunTests(Base):
    """From a light run on a stage-3 web app with payments."""
    def test_url_fetch_ignores_worker_handler_and_browser_code(self):
        wb(self.r.root / "src" / "index.js", "export default { async fetch(req, env, ctx) { return fetch(request, env) } }\n")
        wb(self.r.root / "public" / "app.js", "const r = await fetch(url)\n")
        self.r.commit("w")
        self.assertNotIn("url-fetch", detect_stage.detect(self.r.root)["features"])
        wb(self.r.root / "src" / "preview.js", "export async function preview(url) { return fetch(url, {redirect: 'manual'}) }\n")
        self.r.commit("p")
        self.assertIn("url-fetch", detect_stage.detect(self.r.root)["features"])

    def test_install_steps_are_not_test_coverage(self):
        self.assertEqual(L.test_commands("`npm ci`; `pip install -r r.txt`"), [])
        self.assertEqual(L.test_commands("`npm ci`; `node --test tests/a.test.mjs`"), ["node --test tests/a.test.mjs"])
        self.r.baseline({"SEC-5": "| SEC-5 | any | open | | `npm ci` | | | covered, not proven |"})
        _, _, warns = lint_baseline.lint(self.r.root)
        self.assertTrue([w for w in warns if w.startswith("SEC-5") and "names no test" in w], warns)
        self.assertEqual({x[1] for x in report.page_data(self.r.root)["checks"] if x[0] == "SEC-5"}, {"gap"})

    def test_row_that_no_longer_applies_warns(self):
        self.r.baseline({})
        p = self.r.root / "BASELINE.md"
        wb(p, p.read_text(encoding="utf-8").rstrip("\n") + "\n| WEB-4 | api | n/a | | | | | the app no longer fetches user links |\n")
        self.assertEqual(L.test_commands("`yarn test`"), ["yarn test"])  # a yarn test run still counts
        _, _, warns = lint_baseline.lint(self.r.root)
        self.assertTrue([w for w in warns if w.startswith("WEB-4") and "doesn't apply" in w], warns)

    def test_detected_line_keeps_every_reason(self):
        for i in range(9):
            wb(self.r.root / f"m{i}" / "index.html", "<p>x</p>")
        wb(self.r.root / "wrangler.toml", 'name = "x"\n')
        wb(self.r.root / "src" / "pay.js", "fetch('https://api.paddle.com/x')\n")
        self.r.commit("many")
        det = detect_stage.detect(self.r.root)
        line = [x for x in init_baseline.draft(self.r.root).splitlines() if x.startswith("Detected:")][0]
        for w in det["why"]:
            self.assertIn(w, line)


class DesktopAppStandardRunTests(Base):
    """From a desktop app's standard run."""
    def test_skipped_ids_say_why(self):
        import io, contextlib
        self.r.baseline({"SEC-5": "| SEC-5 | any | open | test | `python -m unittest tests.test_limit` | | | covered |"})
        self.r.commit("o")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            mutate_check.check(self.r.root, "HEAD", ids={"SEC-5", "NOPE-1"})
        out = buf.getvalue()
        self.assertIn("SEC-5", out)
        self.assertIn("set it to pass", out)
        self.assertIn("not in BASELINE.md", out)

    def test_make_breaks_names_an_uncommitted_file(self):
        wb(self.r.root / "newmod.py", "LIMIT = 3\n")
        wb(self.r.root / ".bedrock" / "breaks.json", json.dumps({"SEC-5": {"file": "newmod.py", "find": "LIMIT = 3", "replace": "LIMIT = 9"}}))
        out = subprocess.run([sys.executable, "-I", "-B", str(SCRIPTS / "make_breaks.py"), str(self.r.root)], capture_output=True, text=True)
        self.assertIn("isn't committed yet", out.stdout)

    def test_worktree_finds_main_checkouts_venv(self):
        rel = "Scripts/python.exe" if os.name == "nt" else "bin/python"
        wb(self.r.root / ".venv" / rel, "")
        wt = self.tmp / "wt"
        self.r.git("worktree", "add", "-q", str(wt), "-b", "side2")
        self.assertEqual(Path(L.app_python(wt)).resolve(), (self.r.root / ".venv" / rel).resolve())


class HookEnvironmentTests(Base):
    def test_run_from_a_hook_never_touches_the_real_repo(self):
        """Inside a pre-commit hook GIT_DIR points at the real repo; bedrock must still build its copy elsewhere."""
        self.r.make_break("SEC-5", "LIMIT = 3", "LIMIT = 1000")
        self.r.baseline({"SEC-5": row("SEC-5", "python -m unittest tests.test_limit", "SEC-5")})
        self.r.commit("h")
        cfg = (self.r.root / ".git" / "config").read_bytes()
        env = dict(os.environ, GIT_DIR=str(self.r.root / ".git"), GIT_INDEX_FILE=str(self.r.root / ".git" / "index"))
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import mutate_check; "
                "r = mutate_check.check(__import__('pathlib').Path(sys.argv[2]), 'HEAD'); print(r['results'][0]['result'])")
        out = subprocess.run([sys.executable, "-I", "-B", "-c", code, str(SCRIPTS), str(self.r.root)], env=env,
                             capture_output=True, text=True)
        self.assertIn("proven", out.stdout, out.stdout + out.stderr)
        self.assertEqual((self.r.root / ".git" / "config").read_bytes(), cfg)  # untouched
        self.assertNotIn("bare = true", (self.r.root / ".git" / "config").read_text())


FIXTURES = Path(__file__).resolve().parent / "fixtures"


def build_frozen(root: Path):
    """A small app with a fixed history (fixed dates and names), so its commit ids never change. Its proof record in
    fixtures/frozen/proofs.json was made by an earlier bedrock; if an engine change makes lint reject it, every app's
    existing proofs would be rejected too."""
    env = dict(os.environ, GIT_AUTHOR_NAME="f", GIT_AUTHOR_EMAIL="f@f", GIT_COMMITTER_NAME="f", GIT_COMMITTER_EMAIL="f@f",
               GIT_AUTHOR_DATE="2026-11-20T12:00:00+00:00", GIT_COMMITTER_DATE="2026-11-20T12:00:00+00:00")
    g = lambda *a: subprocess.run(["git", "-C", str(root), "-c", "core.autocrlf=false", "-c", "commit.gpgsign=false", *a],  # noqa: E731
                                  env=env, capture_output=True, text=True, check=True)
    root.mkdir(parents=True)
    g("init", "-q", "-b", "main")
    src = FIXTURES / "frozen"
    for f in sorted(src.rglob("*")):
        rel = f.relative_to(src).as_posix()
        if f.is_file() and rel != "proofs.json":
            wb(root / rel, f.read_bytes().decode("utf-8").replace("\r\n", "\n"))
    g("add", "-A")
    g("commit", "-qm", "frozen")
    return src / "proofs.json", g


class FrozenFixtureTests(Base):
    def test_old_proof_records_still_accepted(self):
        proofs, g = build_frozen(self.tmp / "frozen")
        root = self.tmp / "frozen"
        wb(root / ".bedrock" / "proofs.json", proofs.read_bytes().decode("utf-8"))
        g("add", "-A")
        g("commit", "-qm", "proofs")
        _, errs, _ = lint_baseline.lint(root)
        self.assertEqual([e for e in errs if not e.startswith("features")], [], errs)

class UpgradeHardeningTests(Base):
    """v2.10 (checklist 2026.11.30.1): ways a pass could be faked or go stale, each closed and tested."""

    def baseline_text(self):
        return (self.r.root / "BASELINE.md").read_text(encoding="utf-8")

    @staticmethod
    def as_older(text):
        """The same baseline as an app that hasn't been moved up yet: the older header and none of the newer checks' rows."""
        version, checks = L.load_checklist()
        newer = {k for k, c in checks.items() if L.ver_key(c["since"]) > L.ver_key("2026.11.25.1")}
        keep = [ln for ln in text.splitlines() if not (ln.startswith("| ") and ln.split(" | ")[0][2:] in newer)]
        return "\n".join(keep).replace(f"Checklist version: {version}", "Checklist version: 2026.11.25.1") + "\n"

    def lint_with(self, rows, edit=None, **kw):
        self.r.baseline(rows, **kw)
        if edit:
            wb(self.r.root / "BASELINE.md", edit(self.baseline_text()))
        self.r.commit("b")
        _, errs, warns = lint_baseline.lint(self.r.root)
        return "\n".join(errs), "\n".join(warns)

    def test_a_test_runner_labelled_script_is_still_judged_as_a_test(self):
        self.assertTrue(L.is_test_runner('node --test --test-name-pattern="^X:" tests/a.mjs'))
        self.assertTrue(L.is_test_runner("python -m unittest tests.test_limit"))
        self.assertTrue(L.is_test_runner("cd tests && npx vitest run a"))
        for cmd in ("node tests/a.test.mjs", "python tests/test_x.py", "make test", "./gradlew test", "npx playwright test"):
            self.assertTrue(L.is_test_runner(cmd), cmd)          # a file named as a test, and the runners people really use
        for cmd in ("node tests/secret-scan.mjs", "gitleaks detect --no-banner", "node check.js jest.config.js",
                    "npm run test:secrets", "node tests/browser-launch-check.mjs"):
            self.assertFalse(L.is_test_runner(cmd), cmd)         # scanners stay scripts
        # a break that only crashes the app proved a 'script' row before; a test runner now needs a failing assertion
        self.r.make_break("SEC-1", "return _counts[key] <= LIMIT", "return _counts[None] <= LIMIT")
        self.r.baseline({"SEC-1": row("SEC-1", "python -m unittest tests.test_limit", "SEC-1", proof="script")})
        self.r.commit("b")
        res = mutate_check.check(self.r.root, "HEAD")["results"]
        self.assertEqual([x["result"] for x in res], ["crashed"], res)

    def test_owner_checks_and_accepted_risks_cannot_be_signed_by_an_agent(self):
        rows = {"DATA-1": "| DATA-1 | any | pass | manual | restore drill into a scratch copy by Claude, notes in AGENTS.md | | 2026-11-30 | |",
                "REL-1": "| REL-1 | any | accepted-risk | | | | | accepted by the agent until 2027-06-01: tests come later |"}
        wb(self.r.root / "AGENTS.md", "# Rules\n")
        errs, _ = self.lint_with(rows)
        self.assertIn("DATA-1: this check needs the owner", errs)
        self.assertIn("REL-1: an accepted risk is the owner's decision", errs)
        ok = {"DATA-1": "| DATA-1 | any | pass | manual | restore drill into a scratch copy by the owner (on the agent's notes in AGENTS.md) | | 2026-11-30 | |",
              "REL-1": "| REL-1 | any | accepted-risk | | | | | accepted by the owner until 2027-06-01: tests come later |"}
        errs, _ = self.lint_with(ok)
        self.assertNotIn("owner", errs)
        for text, agent in (("by Opus: read it", True), ("by my agent", True), ("drill by the coding agent", True),
                            ("by the owner, on notes by the agent", False), ("by Sam (on Claude's summary)", False)):
            self.assertEqual(L.signed_by_agent(text), agent, text)
        # an older baseline is warned, not failed, until it is moved up
        errs, warns = self.lint_with(rows, edit=self.as_older)
        self.assertNotIn("needs the owner", errs)
        self.assertIn("DATA-1: this check needs the owner", warns)
        # the newer checks' rows added by hand under an old header: that baseline is on the newer checklist all the same
        header_only = lambda t: t.replace(f"Checklist version: {L.load_checklist()[0]}", "Checklist version: 2026.11.25.1")  # noqa: E731
        errs, _ = self.lint_with(rows, edit=header_only)
        self.assertIn("DATA-1: this check needs the owner", errs)

    def test_manual_expiry_cannot_be_switched_off(self):
        rows = {"DATA-1": "| DATA-1 | any | pass | manual | restore drill into a scratch copy by sam, notes in AGENTS.md | | 2025-06-01 | |"}
        wb(self.r.root / "AGENTS.md", "# Rules\n")
        errs, _ = self.lint_with(rows, edit=lambda t: t.replace("Manual expiry days: 180", "Manual expiry days: 99999"))
        self.assertIn("Manual expiry days: 99999", errs)
        self.assertIn("DATA-1: manual check from 2025-06-01 is older than 365 days", errs)

    def test_policy_pass_goes_red_when_its_rule_is_removed(self):
        rows = {"DEV-1": '| DEV-1 | any | pass | policy | AGENTS.md "Dev servers" rule | | 2026-11-30 | |'}
        wb(self.r.root / "AGENTS.md", "# Rules\n\nDev servers: reuse a running one and stop every server you start.\n")
        errs, warns = self.lint_with(rows)
        self.assertNotIn("DEV-1", errs + warns)
        wb(self.r.root / "AGENTS.md", "# Rules\n\nBe kind.\n")
        _, errs2, _ = lint_baseline.lint(self.r.root)
        self.assertTrue([e for e in errs2 if e.startswith("DEV-1") and "no longer in AGENTS.md" in e], errs2)
        errs, warns = self.lint_with({"DEV-1": "| DEV-1 | any | pass | policy | the rule file AGENTS.md | | 2026-11-30 | |"})
        self.assertIn("DEV-1: policy Evidence names AGENTS.md but quotes nothing", warns)
        wb(self.r.root / "AGENTS.md", "# Rules\n\nDev servers: reuse one. Don\u2019t leave any running.\n")
        two = {"DEV-1": '| DEV-1 | any | pass | policy | AGENTS.md "Dev servers" and "Don\'t leave any running" | | 2026-11-30 | |'}
        errs, warns = self.lint_with(two)
        self.assertNotIn("DEV-1", errs + warns)                  # a curly apostrophe in the file is the same words
        wb(self.r.root / "AGENTS.md", "# Rules\n\nDev servers: reuse one.\n")
        _, errs2, _ = lint_baseline.lint(self.r.root)
        self.assertTrue([e for e in errs2 if e.startswith("DEV-1") and "leave any running" in e], errs2)   # one of two gone is gone

    def test_a_pass_checked_before_its_check_was_tightened_must_be_checked_again(self):
        _, checks = L.load_checklist()
        self.assertEqual(checks["MEM-6"]["revised"], "2026.11.30.1")
        self.r.make_break("MEM-6", "LIMIT = 3", "LIMIT = 1000")
        old_row = {"MEM-6": "| MEM-6 | any | pass | test | `python -m unittest tests.test_limit` | .bedrock/breaks/MEM-6.patch | 2026-11-19 | |"}
        errs, _ = self.lint_with(old_row, parts=("api", "web"))
        self.assertIn("MEM-6: tightened in checklist 2026.11.30.1", errs)
        new_row = {"MEM-6": old_row["MEM-6"].replace("2026-11-19", "2026-11-30")}
        errs, _ = self.lint_with(new_row, parts=("api", "web"))
        self.assertIn("MEM-6: tightened in checklist 2026.11.30.1", errs)     # a new date alone isn't a new proof
        self.assertIn("its proof was recorded before that", errs)
        mutate_check.check(self.r.root, "HEAD", record=True)
        self.r.commit("proved under the tightened checklist")
        _, errs2, warns2 = lint_baseline.lint(self.r.root)
        self.assertNotIn("tightened", "\n".join(errs2 + warns2))
        errs, warns = self.lint_with(old_row, edit=self.as_older, parts=("api", "web"))
        self.assertNotIn("tightened", errs)
        self.assertIn("MEM-6: tightened in checklist 2026.11.30.1", warns)

    def test_sweep_reports_a_branch_only_pass_and_quiet_downgrades(self):
        import sweep
        self.r.make_break("SEC-5", "LIMIT = 3", "LIMIT = 1000")
        self.r.baseline({"SEC-5": row("SEC-5", "python -m unittest tests.test_limit", "SEC-5")})
        self.r.commit("baseline")
        mutate_check.check(self.r.root, "HEAD", record=True)
        self.r.commit("proofs")
        cfg = {"apps": [{"name": "Toy", "path": str(self.r.root)}]}
        first = sweep.sweep(cfg, 0, True)["apps"][0]
        self.assertEqual(first["not_proven"], [], first)
        self.assertEqual(first["downgrades"], [])
        # a second tested pass that exists only on a feature branch: the sweep proves main, so it can't count
        self.r.git("checkout", "-q", "-b", "feature")
        self.r.make_break("MEM-3", "LIMIT = 3", "LIMIT = 900")
        text = self.baseline_text()
        mem3 = [ln for ln in text.splitlines() if ln.startswith("| MEM-3 |")][0]
        wb(self.r.root / "BASELINE.md", text.replace(mem3, row("MEM-3", "python -m unittest tests.test_limit -k limit", "MEM-3")))
        self.r.commit("mem-3 on a branch")
        second = sweep.sweep(cfg, 0, True)["apps"][0]
        self.assertIn(("MEM-3", "not on main"), [(x["id"], x["result"]) for x in second["not_proven"]], second)
        self.assertEqual(second["state"], "attention")
        self.assertEqual(second["downgrades"], [])                # a checkout on another branch invents no downgrade
        # a pass quietly turned into n/a, and the level lowered, on the branch the sweep looks at
        self.r.git("checkout", "-q", "main")
        text = self.baseline_text()
        sec5 = [ln for ln in text.splitlines() if ln.startswith("| SEC-5 |")][0]
        wb(self.r.root / "BASELINE.md", text.replace(sec5, "| SEC-5 | any | n/a | | | | | not needed for this app any more |")
           .replace("Level: standard", "Level: light"))
        before_commit = sweep.sweep(cfg, 0, False)["apps"][0]
        self.assertEqual(before_commit["downgrades"], [])         # not committed yet: the swept branch hasn't changed
        self.r.commit("quietly weaker")
        third = sweep.sweep(cfg, 0, False)["apps"][0]
        self.assertIn("level lowered from standard to light", third["downgrades"])
        self.assertIn("SEC-5 was a pass and is now n/a", third["downgrades"])
        self.assertEqual(third["state"], "attention")
        self.assertIn("weaker than before", sweep.to_md({"date": "x", "apps": [dict(third)], "problems": [], "not_in_config": []}))
        # it keeps being reported: a downgrade isn't forgotten after one sweep
        fourth = sweep.sweep(cfg, 0, False)["apps"][0]
        self.assertEqual(fourth["downgrades"], third["downgrades"])
        # until the owner accepts the baseline as it is now
        cfg_p = self.tmp / "sweep.json"
        wb(cfg_p, json.dumps(cfg))
        out = subprocess.run([sys.executable, "-I", "-B", str(SCRIPTS / "sweep.py"), "--config", str(cfg_p), "--accept", "toy"],
                             capture_output=True, text=True)
        self.assertIn("accepted as it is now", out.stdout, out.stdout + out.stderr)
        self.assertEqual(sweep.sweep(cfg, 0, False)["apps"][0]["downgrades"], [])
        # the other quiet ways to ask for less: a feature or part dropped, a tested pass re-signed by hand
        high = {"stage": 2, "level": "standard", "features": ["accounts", "payments"], "parts": ["api", "web"],
                "rows": {"SEC-5@any": ["pass", "test"], "DATA-1@any": ["pass", "manual"]}}
        now = {"stage": 2, "level": "standard", "features": {"accounts"}, "parts": {"api"},
               "rows": [{"id": "SEC-5", "part": "any", "status": "pass", "proof": "manual"},
                        {"id": "DATA-1", "part": "any", "status": "pass", "proof": "manual"}]}
        got = "; ".join(sweep.downgrades(high, now))
        for needle in ("feature 'payments' dropped", "part 'web' dropped", "SEC-5 was proven by a test and is now signed by hand"):
            self.assertIn(needle, got)
        self.assertNotIn("DATA-1", got)
        self.assertEqual(sweep.remember(high, now, "x")["rows"]["SEC-5@any"], ["pass", "test"])    # the stronger state is kept

    def test_leak_scan_finds_live_keys_and_never_prints_them(self):
        import scan_leaks
        import sweep
        key = "sk_" + "live_" + "4eC39HqLyjWDarjtT1zdp7dcAb12Cd34"          # built here so no key-shaped text sits in the repo
        chats = self.tmp / "chats"
        wb(chats / "session.jsonl", '{"role":"user","text":"here it is ' + key + ' thanks"}\n{"text":"and again ' + key + '"}\n')
        wb(chats / "notes.md", "test key sk_" + "test_4eC39HqLyjWDarjtT1zdp7dc and a placeholder sk_" + "live_xxxxxxxxxxxxxxxxxxxxxxxx\n")
        found = scan_leaks.scan([chats])
        self.assertEqual(len(found["hits"]), 2, found)
        self.assertEqual(len(scan_leaks.summary(found)), 1)                 # one key, two places
        self.assertNotIn(key, json.dumps(found))
        self.assertNotIn(key[8:], json.dumps(found))
        out = subprocess.run([sys.executable, "-I", "-B", str(SCRIPTS / "scan_leaks.py"), str(chats)], capture_output=True, text=True)
        self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
        self.assertNotIn(key[8:], out.stdout + out.stderr)
        self.assertIn("payment key", out.stdout)
        self.r.baseline({})
        self.r.commit("b")
        app = sweep.sweep({"apps": [{"name": "Toy", "path": str(self.r.root), "leak_scan": [str(chats)]}]}, 0, False)["apps"][0]
        self.assertEqual(app["leaks"]["hits"], 1)                           # one key to rotate, wherever it appears
        self.assertEqual(app["state"], "attention")
        # a key on its own line in a chat export follows an escaped line break (\n): the letter n must not hide it
        wb(chats / "escaped.jsonl", json.dumps({"text": "the key:\n" + key}) + "\n" + json.dumps({"t": json.dumps("x\t" + key)}) + "\n")
        self.assertEqual(len([h for h in scan_leaks.scan([chats / "escaped.jsonl"])["hits"]]), 2)
        wb(chats / "word.txt", "task_" + key[3:] + "\n")                    # inside a longer word: not a key
        self.assertEqual(scan_leaks.scan([chats / "word.txt"])["hits"], [])
        (chats / "shell.txt").write_bytes(("pasted " + key + "\n").encode("utf-16"))   # a Windows shell's redirect
        self.assertEqual(len(scan_leaks.scan([chats / "shell.txt"])["hits"]), 1)
        wb(chats / "export.zip", "PK")
        self.assertTrue([s for s in scan_leaks.scan([chats])["skipped"] if "archive" in s])
        # once rotated, its fingerprint goes on the list and it stops counting (it never leaves the export)
        fp = found["hits"][0]["fingerprint"]
        wb(self.r.root / ".bedrock" / "rotated-keys.txt", f"{fp} 2026-11-30 the payment key pasted into a chat\n0000000000 no date, so not a rotation\n")
        again = sweep.sweep({"apps": [{"name": "Toy", "path": str(self.r.root), "leak_scan": [str(chats)]}]}, 0, False)["apps"][0]
        self.assertEqual((again["leaks"]["hits"], again["leaks"]["rotated"]), (0, 1), again["leaks"])
        # a folder that isn't there is an error, never a clean zero; one scan for every app is reported once
        moved = sweep.sweep({"apps": [{"name": "Toy", "path": str(self.r.root), "leak_scan": [str(self.tmp / "gone")]}]}, 0, False)["apps"][0]
        self.assertIn("not found", moved["leaks"]["error"])
        self.assertEqual(moved["state"], "attention")
        (self.r.root / ".bedrock" / "rotated-keys.txt").unlink()
        rep = sweep.sweep({"leak_scan": [str(chats)], "apps": [{"name": "Toy", "path": str(self.r.root)}]}, 0, False)
        self.assertEqual(rep["leaks"]["hits"], 1)
        self.assertNotIn("leaks", rep["apps"][0])
        self.assertIn("## Leak scan (every app)", sweep.to_md(rep))
        # a private key counts only with key material after its header: pasted as a file, or escaped inside a chat export
        import base64
        body = base64.b64encode(os.urandom(150)).decode()
        head = "-----BEGIN " + "PRIVATE KEY-----"
        keys = self.tmp / "keys"
        wb(keys / "mention.md", "the scanner looks for " + head + " and similar headers\n" + head + "\n(nothing here)\n")
        self.assertEqual(scan_leaks.scan([keys])["hits"], [])
        wb(keys / "pasted.txt", head + "\n" + body[:64] + "\n" + body[64:128] + "\n-----END PRIVATE KEY-----\n")
        wb(keys / "chat.jsonl", json.dumps({"text": head + "\n" + body + "\n-----END"}) + "\n" + json.dumps({"t": json.dumps({"inner": head + "\n" + body})}) + "\n")
        got = scan_leaks.scan([keys])
        self.assertEqual(sorted(Path(h["file"]).name for h in got["hits"]), ["chat.jsonl", "chat.jsonl", "pasted.txt"], got)
        self.assertNotIn(body[:20], json.dumps(got))

    def test_text_messages_are_a_detected_feature(self):
        wb(self.r.root / "notify.js", "const twilio = require('twilio');\nexports.send = (to) => twilio(a, b).messages.create({to});\n")
        self.r.commit("sms")
        self.assertIn("sms", detect_stage.detect(self.r.root)["features"])
        self.assertIn("sms", L.FEATURES)
        # a baseline written before bedrock could detect it is warned, not failed, until it is moved up
        self.r.baseline({})
        text = (self.r.root / "BASELINE.md").read_text(encoding="utf-8")
        wb(self.r.root / "BASELINE.md", self.as_older(text))
        self.r.commit("older baseline")
        _, errs, warns = lint_baseline.lint(self.r.root)
        self.assertFalse([e for e in errs if e.startswith("features")], errs)
        self.assertTrue([w for w in warns if w.startswith("features") and "sms" in w], warns)
        wb(self.r.root / "BASELINE.md", text)
        _, errs, _ = lint_baseline.lint(self.r.root)
        self.assertTrue([e for e in errs if e.startswith("features") and "sms" in e], errs)
        # a general notification service is not a text message
        wb(self.r.root / "notify.js", "import { SNSClient } from '@aws-sdk/client-sns';\nexport const push = (t) => sns.publish({ TopicArn: t });\n")
        self.r.commit("push only")
        self.assertNotIn("sms", detect_stage.detect(self.r.root)["features"])


class ChecklistItselfTests(unittest.TestCase):
    """The checklist is data the whole skill trusts: it has to be well formed, and it may only ever ask for more."""

    def setUp(self):
        self.version, self.checks = L.load_checklist()
        self.text = L.CHECKLIST.read_text(encoding="utf-8")

    def test_well_formed(self):
        import re
        ids = [r["id"].strip("` ") for r in L._table_rows(self.text, "id") if "stage" in r and r.get("id")]
        self.assertEqual(sorted(ids), sorted(set(ids)), "an ID is listed twice")
        for name in ("Core checks", "Slow checks", "Owner checks"):
            listed = {x.strip() for x in re.search(rf"^{name}:\s*(.+)$", self.text, re.M)[1].split(",")}
            self.assertEqual(listed - set(self.checks), set(), f"{name} names an unknown ID")
        for cid, c in self.checks.items():
            self.assertTrue(c["proof"] and c["proof"] <= L.PROOFS, cid)
            self.assertTrue(c["parts"] <= L.PARTS, cid)
            self.assertTrue(c["features"] <= set(L.FEATURES), cid)
            self.assertTrue(0 <= c["stage"] <= 3, cid)
            self.assertLessEqual(L.ver_key(c["since"]), L.ver_key(self.version), cid)
            self.assertLessEqual(L.ver_key(c["revised"]), L.ver_key(self.version), cid)
            self.assertGreater(len(c["check"]), 20, cid)
        for r in L._table_rows(self.text, "revised in"):
            self.assertIn(r["id"], self.checks, "the Revised table names an unknown ID")

    def test_plain_titles_and_how_to_exist(self):
        plain = json.loads((L.SKILL_DIR / "references" / "plain.json").read_text(encoding="utf-8"))
        self.assertEqual({k for k in plain if not k.startswith("_")} - set(self.checks), set(), "plain.json names an unknown ID")
        self.assertEqual({k for k, c in self.checks.items() if c["core"]} - set(plain), set(), "a core check has no plain title")
        refs = "\n".join(f.read_text(encoding="utf-8") for f in (L.SKILL_DIR / "references").rglob("*.md")
                         if f.name not in ("checklist.md", "standards.md"))
        import re
        newer = [k for k, c in self.checks.items() if L.ver_key(c["since"]) >= L.ver_key("2026.11.30.1")]
        missing = [k for k in newer if not re.search(rf"\b{re.escape(k)}\b", refs)]
        self.assertEqual(missing, [], "a new check has no line in a topic reference saying how to meet and prove it")
        std = (L.SKILL_DIR / "references" / "standards.md").read_text(encoding="utf-8")
        named = set(re.findall(r"\b[A-Z][A-Z0-9]+-\d+\b", re.sub(r"MASVS-[A-Z]+(-\d)?", "", std)))
        unknown = {k for k in named if k not in self.checks}
        self.assertEqual(unknown, set(), "standards.md names a check that doesn't exist")
        self.assertRegex(std, r"(?m)^Standards last read: \d{4}-\d{2}-\d{2}$")

    def test_no_check_is_weaker_than_the_recorded_floor(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import checklist_floor as F
        floor = json.loads(F.FLOOR.read_text(encoding="utf-8"))
        now = F.snapshot()
        self.assertEqual(F.weaker(floor, now), [])
        self.assertEqual(F.missing_from_floor(floor, now), [], "new checks aren't in the floor: python tests/checklist_floor.py --write")

    def test_the_floor_notices_every_kind_of_weakening(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import checklist_floor as F
        import copy
        floor = F.snapshot()

        def changed(cid, **kw):
            now = copy.deepcopy(floor)
            now["checks"][cid].update(kw)
            return F.weaker(floor, now)

        self.assertTrue(changed("SEC-5", stage=3))                                   # applies later
        self.assertTrue(changed("WEB-3", parts=["web"]))                             # lost a part
        self.assertTrue(changed("SEC-5", features=["payments"]))                     # only for some apps now
        self.assertTrue(changed("SEC-6", features=["payments"]))                     # lost one of its features
        self.assertTrue(changed("SEC-5", proof=["manual", "test"]))                  # a person's word accepted
        self.assertTrue(changed("SEC-1", proof=["policy"]))
        self.assertTrue(changed("SEC-5", core=False))
        self.assertTrue(changed("DATA-1", owner=False))
        gone = copy.deepcopy(floor)
        del gone["checks"]["SEC-5"]
        self.assertTrue(F.weaker(floor, gone))
        gone["retired"] = floor["retired"] + ["SEC-5"]
        self.assertEqual(F.weaker(floor, gone), [])                                  # retired properly: allowed
        reused = copy.deepcopy(floor)
        reused["checks"]["DEV-2"] = dict(reused["checks"]["DEV-1"])
        self.assertTrue(F.weaker(floor, reused))                                     # a retired ID in use again
        stricter = copy.deepcopy(floor)
        stricter["checks"]["MEM-6"].update(stage=0, parts=["any"], proof=["test"])
        stricter["checks"]["SEC-6"]["features"] = []
        self.assertEqual(F.weaker(floor, stricter), [])                              # asking for more is always fine
        self.assertTrue(changed("SEC-5", text="000000000000"))                       # reworded, with nothing in Revised
        self.assertEqual(changed("SEC-5", text="000000000000", revised="2099.01.01"), [])   # reworded and recorded
        self.assertTrue(changed("MEM-6", revised=""))                                # its Revised line removed


SCAN_TEST = textwrap.dedent("""\
    import pathlib, re, unittest
    class T(unittest.TestCase):
        def test_no_key_in_the_code(self):
            shape = re.compile("sk_" + "live_[0-9A-Za-z]{20,}")
            for f in sorted(pathlib.Path(".").glob("*.py")):
                found = shape.search(f.read_text())
                self.assertIsNone(found, f"{f.name} holds {found and found[0]}")   # a scanner that prints what it found
    """)
OPS_TEST = textwrap.dedent("""\
    import pathlib, unittest
    class T(unittest.TestCase):
        def test_default_address_is_off(self):
            self.assertIn(b"workers_dev = false", pathlib.Path("wrangler.toml").read_bytes())
    """)


class HardeningRoundTests(Base):
    """v2.11: break patches keep a file's own line endings, a planted key is never written out, known test values
    are a dated list that says what it hides, one browser launch helper, and what the second reader found."""

    def make(self, *a):
        return subprocess.run([sys.executable, "-I", "-B", str(SCRIPTS / "make_breaks.py"), str(self.r.root), *a],
                              capture_output=True, text=True)

    def patch_bytes(self, cid):
        return (self.r.root / ".bedrock" / "breaks" / f"{cid}.patch").read_bytes()

    def commit_as_is(self, msg):
        """Commit the working tree byte for byte, whatever this machine's git would otherwise do to line endings."""
        self.r.git("-c", "core.autocrlf=false", "add", "-A")
        self.r.git("commit", "-qm", msg)

    def crlf_repo(self, autocrlf):
        """app.py with CRLF on every line and a wrangler.toml with both kinds, committed that way."""
        self.r.git("config", "core.autocrlf", autocrlf)
        app = APP.replace("\n", "\r\n").encode()
        mixed = b'name = "toy"\r\nmain = "src/index.js"\nworkers_dev = false\r\nroute = "toy.example"\n'
        (self.r.root / "app.py").write_bytes(app)
        (self.r.root / "wrangler.toml").write_bytes(mixed)
        wb(self.r.root / "tests" / "test_ops.py", OPS_TEST)
        self.commit_as_is("line endings as the project has them")
        eol = self.r.git("ls-files", "--eol", "app.py", "wrangler.toml").stdout
        self.assertIn("i/crlf", eol, eol)
        self.assertIn("i/mixed", eol, eol)
        return app, mixed

    def check_line_endings(self, autocrlf):
        app, mixed = self.crlf_repo(autocrlf)
        wb(self.r.root / ".bedrock" / "breaks.json", json.dumps({
            "SEC-5": {"file": "app.py", "find": "LIMIT = 3", "replace": "LIMIT = 1000"},
            "OPS-10": {"file": "wrangler.toml", "find": "workers_dev = false", "replace": "workers_dev = true"},
            # recipes are written with \n: it matches the file's CRLF, and the added line ends as its neighbours do
            "TWO-LINES": {"file": "app.py", "find": "_counts = {}\n\n\ndef allow", "replace": "_counts = {}\nEXTRA = 1\n\n\ndef allow"},
            "MIXED": {"file": "wrangler.toml", "find": 'main = "src/index.js"\nworkers_dev = false',
                      "replace": 'main = "src/index.js"\nlogpush = true\nworkers_dev = false'},
            "LAST-LINE": {"file": "wrangler.toml", "find": 'route = "toy.example"', "replace": 'route = "toy.example"\nzone = "x"'},
        }))
        self.commit_as_is("recipes")
        out = self.make()
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertEqual((self.r.root / "app.py").read_bytes(), app)            # the working tree is put back byte for byte
        self.assertEqual((self.r.root / "wrangler.toml").read_bytes(), mixed)
        # each patch line carries the ending its line has in the file
        self.assertIn(b"-LIMIT = 3\r\n+LIMIT = 1000\r\n", self.patch_bytes("SEC-5"))
        self.assertIn(b"-workers_dev = false\r\n+workers_dev = true\r\n", self.patch_bytes("OPS-10"))
        self.assertIn(b' main = "src/index.js"\n', self.patch_bytes("OPS-10"))  # its LF neighbour stays LF
        self.assertIn(b"+EXTRA = 1\r\n", self.patch_bytes("TWO-LINES"))
        self.assertIn(b"+logpush = true\n", self.patch_bytes("MIXED"))
        self.assertIn(b'+zone = "x"\n', self.patch_bytes("LAST-LINE"))
        expect = {"SEC-5": ("app.py", app.replace(b"LIMIT = 3", b"LIMIT = 1000")),
                  "OPS-10": ("wrangler.toml", mixed.replace(b"workers_dev = false", b"workers_dev = true")),
                  "TWO-LINES": ("app.py", app.replace(b"_counts = {}\r\n", b"_counts = {}\r\nEXTRA = 1\r\n")),
                  "MIXED": ("wrangler.toml", mixed.replace(b"workers_dev", b"logpush = true\nworkers_dev")),
                  "LAST-LINE": ("wrangler.toml", mixed + b'zone = "x"\n')}
        for cid, (name, want) in expect.items():
            # git takes each patch as it is: no whitespace ignored
            done = subprocess.run(["git", "-C", str(self.r.root), "apply", "-"], input=self.patch_bytes(cid), capture_output=True)
            self.assertEqual(done.returncode, 0, cid + ": " + done.stderr.decode("utf-8", "replace"))
            self.assertEqual((self.r.root / name).read_bytes(), want, cid)      # and the broken file keeps its own endings
            subprocess.run(["git", "-C", str(self.r.root), "apply", "-R", "-"], input=self.patch_bytes(cid), capture_output=True)
            self.assertEqual((self.r.root / name).read_bytes(), {"app.py": app, "wrangler.toml": mixed}[name], cid)
        # git is told never to convert the patches, on any machine
        self.commit_as_is("patches")
        attr = self.r.git("check-attr", "text", "--", ".bedrock/breaks/OPS-10.patch").stdout
        self.assertIn("text: unset", attr, attr)
        self.assertEqual(self.make("--check").returncode, 0)
        return app, mixed

    def test_break_patches_keep_each_lines_own_ending(self):
        app, mixed = self.check_line_endings("false")
        # the proof run applies them strictly too: no "only when whitespace is ignored" warning
        self.r.baseline({"SEC-5": row("SEC-5", "python -m unittest tests.test_limit", "SEC-5"),
                         "REL-1": row("REL-1", "python -m unittest tests.test_ops", "OPS-10")})
        self.commit_as_is("baseline")
        results = {x["id"]: x for x in mutate_check.check(self.r.root, "HEAD")["results"]}
        for cid in ("SEC-5", "REL-1"):
            self.assertEqual(results[cid]["result"], "proven", results[cid])
            self.assertNotIn("warning", results[cid], results[cid])
        # a patch from the older make_breaks.py lost the CRLF on its lines: it is named out of date, and until it is
        # remade the proof run has to ignore whitespace to apply it, and says so
        good = self.patch_bytes("OPS-10")
        (self.r.root / ".bedrock" / "breaks" / "OPS-10.patch").write_bytes(good.replace(b"\r\n", b"\n"))
        self.commit_as_is("an older patch")
        out = self.make("--check")
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("OPS-10     out of date", out.stdout)
        old = [x for x in mutate_check.check(self.r.root, "HEAD", ids={"REL-1"})["results"] if x["id"] == "REL-1"][0]
        self.assertIn("whitespace is ignored", old.get("warning", ""), old)
        self.assertEqual(self.make().returncode, 0)
        self.assertEqual(self.patch_bytes("OPS-10"), good)
        self.commit_as_is("remade")
        new = [x for x in mutate_check.check(self.r.root, "HEAD", ids={"REL-1"})["results"] if x["id"] == "REL-1"][0]
        self.assertNotIn("warning", new, new)
        self.assertEqual(new["patch_sha256"], old["patch_sha256"])               # the same edit: its proof record still stands

    def test_line_endings_are_kept_when_git_converts_them_on_this_machine(self):
        self.check_line_endings("true")                                          # Git for Windows' default setting

    def test_a_change_elsewhere_in_the_file_leaves_a_patch_up_to_date(self):
        wb(self.r.root / ".bedrock" / "breaks.json", json.dumps({"SEC-5": {"file": "app.py", "find": "LIMIT = 3", "replace": "LIMIT = 1000"}}))
        self.r.commit("recipes")
        self.assertEqual(self.make().returncode, 0)
        first = self.patch_bytes("SEC-5")
        self.r.commit("patch")
        wb(self.r.root / "app.py", APP + "\n\ndef later():\n    return 1\n")     # below the edit: the edit hasn't moved
        self.r.commit("more code")
        out = self.make("--check")
        self.assertEqual(out.returncode, 0, out.stdout)
        self.assertEqual(self.make().returncode, 0)
        self.assertEqual(self.patch_bytes("SEC-5"), first)                       # not rewritten, so nothing to prove again
        # what git would write today differs only in the line that names the whole file's contents
        wb(self.r.root / "app.py", APP.replace("LIMIT = 3", "LIMIT = 1000") + "\n\ndef later():\n    return 1\n")
        today = self.r.git("diff", "app.py").stdout.encode()
        wb(self.r.root / "app.py", APP + "\n\ndef later():\n    return 1\n")
        self.assertNotEqual(today, first)
        self.assertEqual([a for a, b in zip(today.split(b"\n"), first.split(b"\n")) if a != b and not a.startswith(b"index ")], [])
        # an edit above it moves the patch: that one is out of date
        wb(self.r.root / "app.py", "# a new first line\n" + APP + "\n\ndef later():\n    return 1\n")
        self.r.commit("code above")
        self.assertEqual(self.make("--check").returncode, 1)
        self.assertEqual(self.make().returncode, 0)
        first = self.patch_bytes("SEC-5")
        self.r.commit("remade")
        # checked out with CRLF by git on Windows, it is still the same patch
        (self.r.root / ".bedrock" / "breaks" / "SEC-5.patch").write_bytes(first.replace(b"\n", b"\r\n"))
        self.assertEqual(self.make("--check").returncode, 0)

    def test_a_planted_key_is_never_written_out(self):
        import scan_leaks
        key = "sk_" + "live_" + "4eC39HqLyjWDarjtT1zdp7dcAb12Cd34"           # built here so no key-shaped text sits in the repo
        wb(self.r.root / "tests" / "test_scan.py", SCAN_TEST)
        recipes = self.r.root / ".bedrock" / "breaks.json"
        patch = self.r.root / ".bedrock" / "breaks" / "SEC-1.patch"
        # a key written out in a recipe is refused: the repo's own secret scan would find the recipe and the patch
        wb(recipes, json.dumps({"SEC-1": {"file": "app.py", "find": "LIMIT = 3", "replace": f'LIMIT = 3\nKEY = "{key}"'}}))
        self.r.commit("a literal key")
        out = self.make()
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("shaped like a live key (payment key (Stripe live))", out.stdout)
        self.assertNotIn(key[8:], out.stdout + out.stderr)
        self.assertFalse(patch.exists())
        self.r.baseline({})
        self.r.commit("b")
        _, _, warns = lint_baseline.lint(self.r.root, check_proofs=False)
        self.assertTrue([w for w in warns if w.startswith("breaks:") and "bedrock-fake" in w], warns)
        # a kind that doesn't exist is named, with the ones that do
        wb(recipes, json.dumps({"SEC-1": {"file": "app.py", "find": "LIMIT = 3", "replace": 'LIMIT = 3\nKEY = "{{bedrock-fake:nope}}"'}}))
        self.r.commit("unknown kind")
        out = self.make()
        self.assertEqual(out.returncode, 1)
        self.assertIn("no made-up key of kind 'nope'", out.stdout)
        self.assertIn("stripe", out.stdout)
        # asked for by name, the key is in neither the recipe nor the patch
        wb(recipes, json.dumps({"SEC-1": {"file": "app.py", "find": "LIMIT = 3", "replace": 'LIMIT = 3\nKEY = "{{bedrock-fake:stripe}}"'}}))
        self.r.commit("by name")
        out = self.make()
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("{{bedrock-fake:stripe}}", patch.read_text())
        self.assertEqual(scan_leaks.key_shapes(patch.read_text() + recipes.read_text()), [])
        self.assertEqual(scan_leaks.scan([self.r.root])["hits"], [])             # nothing for any scan of the repo to find
        self.assertNotIn("sk_" + "live_", (self.r.root / "app.py").read_text())
        self.r.baseline({"SEC-1": row("SEC-1", "python -m unittest tests.test_scan", "SEC-1")})
        self.r.commit("row")
        _, _, warns = lint_baseline.lint(self.r.root, check_proofs=False)
        self.assertFalse([w for w in warns if "shaped like a live key" in w], warns)
        # in the throwaway copy it is a key the app's own scanner catches
        res = mutate_check.check(self.r.root, "HEAD")["results"][0]
        self.assertEqual(res["result"], "proven", res)
        made = scan_leaks.made_up("stripe")
        self.assertEqual(scan_leaks.key_shapes(made), ["payment key (Stripe live)"])
        self.assertTrue(made == scan_leaks.made_up("stripe"))                    # always the same value
        self.assertFalse(made in json.dumps(res))                                # a proven run keeps no output
        # a scanner prints what it finds, so the made-up key reaches a transcript: it is never counted as a leak
        wb(self.tmp / "chats" / "session.jsonl", "".join(json.dumps(x) + "\n" for x in ({"tool_result": "app.py holds " + made}, {"t": made})))
        seen = scan_leaks.scan([self.tmp / "chats"])
        self.assertEqual(len(seen["hits"]), 2)
        self.assertEqual(scan_leaks.summary(seen), [])
        self.assertEqual(scan_leaks.hidden(seen), {"listed": 0, "listed_places": 0, "own": 1, "own_places": 2})   # said, with no list
        out = subprocess.run([sys.executable, "-I", "-B", str(SCRIPTS / "scan_leaks.py"), str(self.tmp / "chats")], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertTrue("not counted: 1 of bedrock's own made-up key(s) in 2 place(s)" in out.stdout and made[8:] not in out.stdout)
        self.assertNotIn("sk_" + "live_", (self.r.root / "app.py").read_text())
        # every kind is shaped like the real thing (or has no fixed shape), and none is written out in bedrock's files
        for kind in scan_leaks.made_up_kinds():
            shapes = scan_leaks.key_shapes("x = '" + scan_leaks.made_up(kind) + "'")
            self.assertEqual(len(shapes), 0 if kind in ("hex", "token") else 1, (kind, shapes))
        self.assertEqual(scan_leaks.scan([SCRIPTS.parent / d for d in ("scripts", "templates", "references", "tests")])["hits"], [])
        # a patch written by hand with a key in full still runs, and lint says what to do about it
        wb(self.r.root / "app.py", APP.replace("LIMIT = 3", f'LIMIT = 3\nKEY = "{key}"'))
        wb(patch, self.r.git("diff", "app.py").stdout)
        wb(self.r.root / "app.py", APP)
        wb(recipes, "{}")
        self.r.commit("by hand, in full")
        _, _, warns = lint_baseline.lint(self.r.root, check_proofs=False)
        self.assertTrue([w for w in warns if w.startswith("SEC-1") and "shaped like a live key" in w], warns)
        self.assertEqual(mutate_check.check(self.r.root, "HEAD")["results"][0]["result"], "proven")
        # a patch that asks for a kind that doesn't exist can't prove anything
        wb(patch, patch.read_text().replace(key, "{{bedrock-fake:nope}}"))
        self.r.commit("unknown kind in a patch")
        res = mutate_check.check(self.r.root, "HEAD")["results"][0]
        self.assertEqual(res["result"], "bad-break", res)
        self.assertIn("made-up key of kind 'nope'", res["detail"])

    def test_known_test_values_need_a_reason_and_a_date_and_stop_holding(self):
        import datetime as dt
        import scan_leaks
        import sweep
        key = "sk_" + "live_" + "4eC39HqLyjWDarjtT1zdp7dcAb12Cd34"
        other = "sk_" + "live_" + "9zYx8wVu7tSr6qPo5nMl4kJi3hGf2eDc"
        chats = self.tmp / "chats"
        wb(chats / "a.jsonl", '{"text":"a scanner test: ' + key + '"}\n{"text":"again ' + key + '"}\n')
        wb(chats / "b.md", "pasted " + other + "\n")
        fp, fp_other = scan_leaks.fingerprint(key), scan_leaks.fingerprint(other)
        today = dt.date.today()
        why = "a test input of a secret scanner"
        lst = self.tmp / "known-fakes.txt"
        wb(lst, f"# values that look like keys and aren't\n\n{fp} {today} {why}\n")
        fakes, problems = scan_leaks.load_known_fakes(lst)
        self.assertEqual((list(fakes), problems), ([fp], []))
        found = scan_leaks.scan([chats], fakes=fakes)
        self.assertEqual([g["fingerprint"] for g in scan_leaks.summary(found)], [fp_other])   # the other one still counts
        self.assertEqual(scan_leaks.hidden(found), {"listed": 1, "listed_places": 2, "own": 0, "own_places": 0})
        # a line that can't be trusted hides nothing, and says why
        day = dt.timedelta(days=1)
        for line, needle in ((f"{fp} {why}", "no date"),
                             (f"{fp} {today + day} {why}", "hasn't come yet"),
                             (f"{fp} {today}", "no reason"),
                             (f"{fp} {today} test", "no reason"),
                             (f"{fp} 2026-13-45 {why}", "no date"),
                             (f"{fp} {today - scan_leaks.FAKE_DAYS * day} {why}", "counts again"),
                             (f"not-a-fingerprint {today} {why}", "doesn't start with a fingerprint")):
            wb(lst, line + "\n")
            fakes, problems = scan_leaks.load_known_fakes(lst)
            self.assertEqual(fakes, {}, line)
            self.assertIn(needle, problems[0], line)
        wb(lst, f"{fp} {today - (scan_leaks.FAKE_DAYS - 1) * day} {why}\n")       # its last day
        self.assertEqual(list(scan_leaks.load_known_fakes(lst)[0]), [fp])
        self.assertEqual(scan_leaks.load_known_fakes(self.tmp / "no-such-file"), ({}, []))
        # the command says what the list hid, and a hidden value alone is a clean exit
        wb(lst, f"{fp} {today} {why}\n{fp_other} {today} the provider's own documentation example\n")
        run = lambda *a: subprocess.run([sys.executable, "-I", "-B", str(SCRIPTS / "scan_leaks.py"), str(chats), *a],  # noqa: E731
                                        capture_output=True, text=True)
        out = run("--known-fakes", str(lst))
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("not counted: 2 value(s) in 3 place(s) hidden by the known test values list", out.stdout)
        self.assertNotIn(key[8:], out.stdout)
        self.assertEqual(run().returncode, 1)                                    # without the list they count
        data = json.loads(run("--known-fakes", str(lst), "--json").stdout)
        self.assertEqual((data["distinct_keys"], data["hidden"]["listed"], data["hidden"]["listed_places"]), (0, 2, 3))
        wb(lst, f"{fp} {today} {why}\n{fp_other} {today}\n")
        out = run("--known-fakes", str(lst))
        self.assertEqual(out.returncode, 1)
        self.assertIn(f"known test values list: {fp_other}: no reason", out.stdout)
        # a rotated key is reported as rotated, whatever the other list says
        wb(self.tmp / "rotated.txt", f"{fp} 2026-11-30 the key pasted into a chat\n")
        found = scan_leaks.scan([chats], rotated=scan_leaks.load_rotated(self.tmp / "rotated.txt"), fakes={fp: "x"})
        self.assertEqual(scan_leaks.hidden(found)["listed"], 0)
        self.assertEqual(len(scan_leaks.summary(found, rotated=True)), 1)
        # the weekly report says how much the list hid, also when nothing is live
        self.r.baseline({})
        wb(self.r.root / ".bedrock" / "known-fakes.txt", f"{fp} {today} {why}\n{fp_other} {today} the provider's own documentation example\n")
        self.r.commit("b")
        cfg = {"apps": [{"name": "Toy", "path": str(self.r.root), "leak_scan": [str(chats)]}]}
        rep = sweep.sweep(cfg, 0, False)
        app = rep["apps"][0]
        self.assertEqual((app["leaks"]["hits"], app["leaks"]["hidden"]["listed"], app["leaks"]["hidden"]["listed_places"]), (0, 2, 3))
        self.assertNotEqual(app["state"], "attention")
        self.assertIn("leak scan, not counted: 2 value(s) in 3 place(s) hidden by the known test values list", sweep.to_md(rep))
        # a line that stopped holding counts again, and the report names it
        wb(self.r.root / ".bedrock" / "known-fakes.txt", f"{fp} {today - 400 * day} {why}\n{fp_other} {today} the provider's own documentation example\n")
        rep = sweep.sweep(cfg, 0, False)
        self.assertEqual(rep["apps"][0]["leaks"]["hits"], 1)
        self.assertEqual(rep["apps"][0]["state"], "attention")
        self.assertIn(f"known test values list: {fp}: marked on", sweep.to_md(rep))
        # one list for the scan that covers every app, named in the config
        (self.r.root / ".bedrock" / "known-fakes.txt").unlink()
        wb(lst, f"{fp} {today} {why}\n")
        rep = sweep.sweep({"leak_scan": [str(chats)], "leak_known_fakes": str(lst), "apps": [{"name": "Toy", "path": str(self.r.root)}]}, 0, False)
        self.assertEqual((rep["leaks"]["hits"], rep["leaks"]["hidden"]["listed"]), (1, 1))
        self.assertIn("## Leak scan (every app)", sweep.to_md(rep))
        self.assertIn("not counted: 1 value(s) in 2 place(s)", sweep.to_md(rep))
        # a file the scan couldn't read is named in the weekly report: left unread, it must not read as clean
        wb(chats / "export.zip", "PK")
        rep = sweep.sweep({"leak_scan": [str(chats)], "leak_known_fakes": str(lst), "apps": [{"name": "Toy", "path": str(self.r.root)}]}, 0, False)
        self.assertEqual(len(rep["leaks"]["unread"]), 1)
        self.assertIn("1 file(s) weren't read, so they say nothing", sweep.to_md(rep))
        self.assertIn("export.zip", sweep.to_md(rep))

    def test_the_leak_scan_reads_every_text_file(self):
        import scan_leaks
        key = "sk_" + "live_" + "4eC39HqLyjWDarjtT1zdp7dcAb12Cd34"
        d = self.tmp / "export"
        wb(d / "fix.patch", "+KEY = '" + key + "'\n")
        wb(d / ".env.local", "PAYMENT_KEY=" + key + "\n")
        wb(d / "tool.py", "KEY = '" + key + "'\n")
        wb(d / "Makefile", "deploy:\n\tKEY=" + key + " ./deploy\n")
        (d / "picture.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + key.encode())
        found = scan_leaks.scan([d])
        self.assertEqual((found["files_scanned"], found["not_text"]), (4, 1), found)
        self.assertEqual(sorted(Path(h["file"]).name for h in found["hits"]), [".env.local", "Makefile", "fix.patch", "tool.py"])
        out = subprocess.run([sys.executable, "-I", "-B", str(SCRIPTS / "scan_leaks.py"), str(d)], capture_output=True, text=True)
        self.assertIn("1 file(s) that aren't text weren't read", out.stdout)
        # a key that begins inside a longer run of key-like characters: "task-..." has another key's shape from its
        # "sk-" on, in the middle of a word, and passing over that whole run used to pass over the key too
        aws = "AK" + "IA" + "Q3RSTUVWXYZ2345A"
        for name, line, kinds in (("slug.txt", "see task-list-notes-" + key + " in the export", ["payment key (Stripe live)"]),
                                  ("two.txt", "desk-" + key + " and task-usage_" + aws + "-end-of-the-line-padding", ["cloud key (AWS)", "payment key (Stripe live)"]),
                                  ("word.txt", "task" + key[2:] + "-and-more-padding-to-forty-characters", [])):
            wb(self.tmp / "inside" / name, line + "\n")
            got = sorted(h["kind"] for h in scan_leaks.scan([self.tmp / "inside" / name])["hits"])
            self.assertEqual(got, kinds, name)

    def test_the_signer_and_the_test_runner_rules_have_no_easy_way_round(self):
        # the second reader's finds: a model's name written the usual way, and a runner followed by punctuation
        for text, agent in (("by claude-opus-5-5", True), ("by Claude-Code", True), ("by claude.ai", True), ("by ChatGPT-5", True),
                            ("by opus-5.5: read the settings", True), ("by GitHub Copilot", True), ("by the review subagent", True),
                            ("by a fresh-eyes agent", True), ("checked by hand by the model", True), ("by this session", True),
                            ("by Claude Opus 5.5", True), ("by an AI", True),
                            ("by the owner", False), ("by Sam with Claude", False), ("by the owner in a session", False),
                            ("by the owner. Claude drafted it", False), ("by J. Smith", False), ("by Aidan", False),
                            ("by hand", False), ("by the maintainer after the agent's read", False), ("standby mode", False)):
            self.assertEqual(L.signed_by_agent(text), agent, text)
        for cmd in ("pytest; echo done", "(pytest)", "sh -c 'pytest'", 'bash -c "npm test"', "vitest;", "cargo test&&x",
                    "jest|tee log", "dotnet test;", "npm t", "coverage run -m unittest", "tsx --test a.ts",
                    "npm run build && npm test"):
            self.assertTrue(L.is_test_runner(cmd), cmd)
        for cmd in ("node scripts/pytest-wrapper.js", "node tools/vitest/run.js", "npm install", "npm run testdata",
                    "make test-data", "npm ts", "ls pytest/", "python tools/x.py --pytest"):
            self.assertFalse(L.is_test_runner(cmd), cmd)

    def test_accept_survives_a_damaged_state_file(self):
        self.r.baseline({})
        self.r.commit("b")
        cfg_p = self.tmp / "sweep.json"
        wb(cfg_p, json.dumps({"apps": [{"name": "toy", "path": str(self.r.root)}]}))
        wb(Path(os.environ["BEDROCK_RESULTS"]) / "_sweep" / "baseline-state.json", "{ this was cut short")
        out = subprocess.run([sys.executable, "-I", "-B", str(SCRIPTS / "sweep.py"), "--config", str(cfg_p), "--accept", "toy"],
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("accepted as it is now", out.stdout)

    def test_browser_launch_helper(self):
        """The template's own tests (node:test). They start no browser: every launch goes to a stand-in."""
        node = shutil.which("node")
        version = subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip() if node else ""
        if not node or int((version.lstrip("v").split(".") or ["0"])[0] or 0) < 18:
            self.skipTest("Node 18 or newer isn't installed")
        root, faketmp = self.tmp / "profiles", self.tmp / "faketmp"              # the kept root must not be in "temp"
        root.mkdir()
        faketmp.mkdir()
        env = dict(os.environ, BROWSER_TEST_ROOT=str(root), TEMP=str(faketmp), TMP=str(faketmp), TMPDIR=str(faketmp))
        for name in ("BROWSER_PROFILE_ROOT", "BROWSER_LOCK_DIR"):
            env.pop(name, None)
        out = subprocess.run([node, "--test", str(SCRIPTS.parent / "tests" / "browser-launch.test.mjs")],
                             capture_output=True, text=True, env=env, timeout=180)
        self.assertEqual(out.returncode, 0, out.stdout[-4000:] + out.stderr[-2000:])
        self.assertRegex(out.stdout, r"pass 10\b")
        self.assertRegex(out.stdout, r"fail 0\b")



if __name__ == "__main__":
    unittest.main()











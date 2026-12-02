"""Check a repo's BASELINE.md (working tree) against the bedrock checklist and its proof records. Read-only.

Usage: python lint_baseline.py <repo> [--json] [--no-proofs]
Errors (exit 1): a pass without valid proof, a tested pass with no 'proven' record in .bedrock/proofs.json matching
its current command and patch, a break patch that edits tests or deletes files, one patch shared by several checks,
an expired or future-dated manual check, a missing required check, unknown IDs, malformed rows.
Since checklist 2026.11.30.1 also (warnings on an older baseline, errors once it has been moved up): an owner's check
or an accepted risk signed by an agent, a policy pass whose quoted rule is no longer in the file it names, a manual
expiry stretched past a year, and a pass checked before its check was tightened.
Exit 0 = clean, 1 = errors, 2 = no BASELINE.md.
"""
from __future__ import annotations

import argparse
import hashlib
import subprocess
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bedrock_lib as L  # noqa: E402
import scan_leaks  # noqa: E402



def lint(repo: Path, check_proofs=True, gate=False, core_only=False):
    errors, warnings = [], []
    try:
        b = L.load_baseline(repo)
    except UnicodeDecodeError as e:
        return {"app": repo.name, "stage": 0, "rows": [], "counts": {}}, [f"baseline: BASELINE.md isn't valid UTF-8 ({e})"], []
    if b is None:
        return None, ["no BASELINE.md"], []
    if not re.search(r"^Stage:\s*\d", (repo / "BASELINE.md").read_text(encoding="utf-8"), re.M):
        errors.append("baseline: no 'Stage: <0-3>' line; every check would be judged as stage 0")
    if not b["rows"]:
        errors.append("baseline: no check rows found (is the table header '| ID | Part | Status | ... |'?)")
    version, checks = L.load_checklist()
    level = b["level"]
    if b.get("level_inferred"):
        warnings.append(f"baseline: no 'Level:' line; read as {level} from its rows. Add 'Level: {level}' to the header")
    if level not in L.LEVELS:
        errors.append(f"baseline: Level '{level}' isn't one of {', '.join(L.LEVELS)}")
        level = L.LEGACY_LEVEL
    lvl_core, lvl_gate = L.level_scope(level)
    core_only = core_only or lvl_core
    b["level"] = level
    retired = set(re.findall(r"^\| ([A-Z0-9]+-\d+) \| [0-9.]+ \|", L.CHECKLIST.read_text(encoding="utf-8"), re.M))
    today = L.today()
    is_git = (repo / ".git").exists()
    proofs = L.load_proofs(repo) if check_proofs else {}
    err = lambda cid, m: errors.append(f"{cid}: {m}")  # noqa: E731
    warn = lambda cid, m: warnings.append(f"{cid}: {m}")  # noqa: E731
    # The checklist this baseline is on. A baseline that already holds a newer check's row is on that checklist whatever
    # its header says, so adding the rows by hand and leaving the header old can't keep the newer rules as warnings.
    on = max([L.ver_key(b["checklist_version"])] + [L.ver_key(checks[r["id"]]["since"]) for r in b["rows"] if r["id"] in checks])

    def flag(cid, m, since=L.STRICT_SINCE):
        """A rule newer than the baseline's checklist warns; once the baseline is on that checklist it's an error."""
        if on >= L.ver_key(since):
            err(cid, m)
        else:
            warn(cid, m + f" (an error once this baseline is on checklist {since})")

    if b["manual_expiry_days"] > L.MAX_MANUAL_EXPIRY_DAYS:
        flag("baseline", f"'Manual expiry days: {b['manual_expiry_days']}' is more than {L.MAX_MANUAL_EXPIRY_DAYS}: a manual check "
                         "may last a year at most, or it never goes stale")
        if on >= L.ver_key(L.STRICT_SINCE):
            b["manual_expiry_days"] = L.MAX_MANUAL_EXPIRY_DAYS

    def policy_rule_still_there(evidence, cid):
        """A policy pass names a rule file and quotes the rule ("Dev servers"). If the quoted words are gone from every
        file it names, the rule was removed or renamed and the pass is stale."""
        norm = lambda s: re.sub(r"\s+", " ", s.replace("\u2019", "'").replace("\u2018", "'")).lower()  # noqa: E731
        quotes = [q.strip() for q in re.findall(r"[\"\u201c]([^\"\u201c\u201d]{4,160})[\"\u201d]", evidence or "")]
        files = []
        for tok in re.findall(r"~?[\w./\\:-]+\.\w+|[\w.-]+(?:[/\\][\w.-]+)+", evidence or ""):
            base = tok.rstrip(".,;:")
            p = Path(base).expanduser()
            target = p if p.is_absolute() else repo / p
            try:
                if target.is_file() and target.stat().st_size < 2_000_000 and not any(n == base for n, _ in files):
                    files.append((base, norm(target.read_text("utf-8", "replace"))))
            except OSError:
                pass
        if not files:
            return
        if not quotes:
            warn(cid, f"policy Evidence names {files[0][0]} but quotes nothing from it; put the rule's heading or a phrase "
                      "in \"double quotes\" so lint can tell when the rule is removed")
            return
        gone = [q for q in quotes if not any(norm(q) in text for _, text in files)]   # every quoted phrase has to be there
        if gone:
            flag(cid, f"policy Evidence quotes \"{gone[0]}\", which is no longer in {', '.join(n for n, _ in files[:3])}: "
                      "the rule was removed or reworded; restore it or re-point the row")

    CODE = (".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".sh", ".ps1", ".rb", ".go", ".java", ".kt", ".swift")

    def paths_exist(text, cid, what, code_only=False):
        base_dir = repo
        m = re.match(r"\s*cd\s+(\"[^\"]+\"|'[^']+'|\S+)\s*(&&|;)", text or "")  # cd tests && node x.mjs
        if m:
            base_dir = repo / m[1].strip("\"'")
            text = text[m.end():]
        for tok in re.findall(r"~?[\w./\\:-]+\.\w+", text or ""):
            base = tok.split("::")[0].rstrip(".,;:")
            if base.startswith(("./", ".\\")):
                base = base[2:]
            has_dir = "/" in base or "\\" in base
            if not has_dir and not base.lower().endswith(CODE):
                continue  # a bare name like backup.yml is usually an argument, not a path to check
            if code_only and not base.lower().endswith(CODE):
                continue
            if not code_only and not base.lower().endswith(CODE + (".md", ".json", ".yml", ".yaml", ".toml", ".txt")):
                continue
            if re.match(r"^https?:", base) or "://" in text and base in text.split("://", 1)[1]:
                continue
            p = Path(base).expanduser()
            target = p if p.is_absolute() else base_dir / p
            if not target.exists() and base_dir != repo and (repo / p).exists():
                target = repo / p
            if not target.exists():
                err(cid, f"{what} names '{base}', which doesn't exist")

    repo_paths = {str(repo).lower(), str(repo).replace("\\", "/").lower(), str(repo).replace("/", "\\").lower()}
    scanned = {}

    def names_real_repo(cmd, cid):
        """A proof file that hard-codes this repo's absolute path tests the real tree, not bedrock's throwaway copy."""
        files = set()
        for tok in re.findall(r"[\w./\\-]+\.\w+", cmd):
            f = repo / re.sub(r"^\.[/\\]", "", tok.split("::")[0])
            if f.is_file():
                files.add(f)
        if is_git:
            for rel in L.git(repo, "ls-files").splitlines():
                parts = rel.lower().split("/")
                if any(x in ("test", "tests", "__tests__", "spec", "hooks", "scripts") for x in parts[:-1]):
                    files.add(repo / rel)
        hits = []
        for f in sorted(files):
            if f not in scanned:
                try:
                    scanned[f] = f.stat().st_size < 1_000_000 and any(rp in f.read_text("utf-8", "replace").lower() for rp in repo_paths)
                except OSError:
                    scanned[f] = False
            if scanned[f]:
                hits.append(f.relative_to(repo).as_posix())
        if hits:
            warn(cid, f"{', '.join(hits[:3])} name this repo's absolute path, so the proof may test the real tree instead of "
                      "bedrock's throwaway copy; use a path relative to the script (e.g. $PSScriptRoot, __file__)")

    seen, patch_owner, cmd_owner, patch_hash_owner = {}, {}, {}, {}
    counts = {}
    for r in b["rows"]:
        cid, key = r["id"], L.proof_key(r)
        counts[r["status"]] = counts.get(r["status"], 0) + 1
        if key in seen:
            err(cid, f"listed twice for part '{r['part']}'")
        seen[key] = r
        c = checks.get(cid)
        if not c:
            err(cid, "retired in the checklist: drop the row (see the Retired table)" if cid in retired
                else "not in the checklist (unknown ID)")
            continue
        st, proof = r["status"], r["proof"]
        if st not in L.STATUSES:
            err(cid, f"status '{st}' is not one of {sorted(L.STATUSES)}")
            continue
        d = L.parse_date(r["checked"])
        if d and d > today:
            err(cid, f"Checked date {d} is in the future")
        if st == "n/a" and len(r["notes"]) < 12:
            err(cid, "n/a needs a real one-line reason in Notes")
        if st == "accepted-risk":
            until = L.parse_date(r["notes"])
            if not until or "until" not in r["notes"].lower() or not re.search(r"\bby\s+\S+", r["notes"], re.I):
                err(cid, "accepted-risk needs 'accepted by <who> until YYYY-MM-DD' in Notes")
            elif until < today:
                err(cid, f"accepted risk expired {until}; re-decide it")
            elif (until - today).days > 366:
                err(cid, "accepted risk longer than a year; re-decide it at least yearly")
            if L.signed_by_agent(r["notes"]):
                flag(cid, "an accepted risk is the owner's decision, but it's signed by an agent; ask the owner, then write "
                          "'accepted by the owner until YYYY-MM-DD' (or their name)")
        notes_l = r["notes"].lower().lstrip()
        if st == "open" and "covered" in notes_l and not notes_l.startswith("gap") and not L.test_commands(r["evidence"]):
            warn(cid, "Notes say covered, but Evidence names no test command (an install or build step doesn't count): put "
                      "the test command in `backticks` in Evidence, or the report counts it as a gap")
        if st != "pass":
            continue
        if proof not in L.PROOFS:
            err(cid, f"pass needs a proof type ({'/'.join(sorted(L.PROOFS))})")
            continue
        if proof not in c["proof"]:
            err(cid, f"proof '{proof}' isn't accepted for this check (accepted: {'/'.join(sorted(c['proof']))})")
        rev_day = L.ver_date(c.get("revised", ""))
        if rev_day and (not d or d < rev_day):
            flag(cid, f"tightened in checklist {c['revised']} ({c.get('revised_why') or 'see CHANGELOG.md'}); this pass was "
                      f"checked {d or 'on an unknown date'}, against the old wording: re-check it and update Checked", since=c["revised"])
        elif rev_day and check_proofs and proof in L.RUNNABLE and \
                L.ver_key((proofs.get(key) or {}).get("checklist", "")) < L.ver_key(c["revised"]):
            # a new date isn't a new proof: a tested pass has to be proven again under the tightened wording
            flag(cid, f"tightened in checklist {c['revised']} ({c.get('revised_why') or 'see CHANGELOG.md'}); its proof was "
                      "recorded before that: make the test cover the new wording, then re-run mutate_check.py --record",
                 since=c["revised"])
        if proof in L.RUNNABLE:
            cmd = L.command_of(r["evidence"])
            if not cmd:
                err(cid, "pass needs the command that proves it, in `backticks`, in Evidence")
                continue
            paths_exist(cmd, cid, "its command", code_only=True)
            if cmd in cmd_owner and cmd_owner[cmd] != cid:
                err(cid, f"uses the same command as {cmd_owner[cmd]}; each check needs its own test (select it, e.g. -k or --grep)")
            cmd_owner.setdefault(cmd, cid)
            names_real_repo(cmd, cid)
            why = L.refused(cmd)
            if why:
                err(cid, f"its command will be refused by sweeps ({why})")
            brk = r["break"]
            if not brk:
                err(cid, "a tested pass needs a Break patch (the change that should make the test fail)")
                continue
            if not L.safe_break_path(brk):
                err(cid, f"Break must be a file under .bedrock/breaks/ (a plain relative path ending in .patch), not '{brk}'")
                continue
            bp = repo / brk
            if bp.is_symlink() or (is_git and L.git(repo, "ls-files", "-s", "--", brk).startswith("120000")):
                err(cid, f"break patch '{brk}' is a symlink; commit the patch itself")
                continue
            if not bp.exists():
                err(cid, f"break patch '{brk}' doesn't exist")
                continue
            if is_git and subprocess.run(["git", "-C", str(repo), "ls-files", "--error-unmatch", brk], capture_output=True).returncode != 0:
                err(cid, f"break patch '{brk}' isn't committed; the proof scripts only see committed files")
            if brk in patch_owner and patch_owner[brk] != key:
                err(cid, f"break patch '{brk}' is also used by {patch_owner[brk]}; each check needs its own")
            patch_owner[brk] = key
            text = bp.read_text(encoding="utf-8", errors="replace")
            psha = hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()
            if psha in patch_hash_owner and patch_hash_owner[psha] != key:
                err(cid, f"its break patch is identical to {patch_hash_owner[psha]}'s; each check needs its own break")
            patch_hash_owner.setdefault(psha, key)
            for p in L.patch_problems(text, cmd):
                err(cid, p)
            shaped = scan_leaks.key_shapes(text)
            if shaped:
                warn(cid, f"its break patch holds a value shaped like a live key ({', '.join(shaped)}) written out in full: "
                          "a secret scan of this repo finds it, and nobody can tell it from a real one. Put "
                          "{{bedrock-fake:<kind>}} in the recipe (make_breaks.py --fakes) and remake the patch")
            if check_proofs:
                rec = proofs.get(key)
                sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
                sha_lf = hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()
                if not rec:
                    err(cid, "no proof record: commit, then run mutate_check.py --ids " + cid + " --record")
                elif rec.get("result") != "proven":
                    err(cid, f"last break check was '{rec.get('result')}', not proven")
                elif rec.get("patch_sha256") not in (sha, sha_lf) or rec.get("command") != cmd:
                    err(cid, "the command or patch changed since it was proven; re-run mutate_check.py --record")
                elif any(not (repo / f).is_file() or L.sha256_text(repo / f) != h for f, h in (rec.get("files") or {}).items()):
                    changed_f = [f for f, h in (rec.get("files") or {}).items() if not (repo / f).is_file() or L.sha256_text(repo / f) != h]
                    err(cid, f"{', '.join(changed_f[:3])} changed since it was proven; re-run mutate_check.py --record "
                             "(a proof covers the whole test folder, so a changed helper can't hide a weaker test)")
                elif not rec.get("files"):
                    err(cid, "its proof record doesn't list the files it covers (made by an older bedrock); re-prove it")
                elif is_git and not L.is_ancestor(repo, rec.get("sha") or "", "HEAD"):
                    err(cid, f"its proof record points at commit {str(rec.get('sha'))[:10]}, which isn't in this branch's history; re-prove it")
        elif proof == "manual":
            if not d:
                err(cid, "manual pass needs a Checked date (YYYY-MM-DD)")
            elif (today - d).days > b["manual_expiry_days"]:
                err(cid, f"manual check from {d} is older than {b['manual_expiry_days']} days: mark it stale and redo it")
            if not re.search(r"\bby\s+\S+", r["evidence"], re.I) or len(r["evidence"]) < 20:
                err(cid, "manual Evidence needs who checked ('by <who>') and how")
            elif c.get("owner") and L.signed_by_agent(r["evidence"]):
                flag(cid, "this check needs the owner's judgement or authority, but Evidence is signed by an agent; keep it "
                          "open until the owner confirms, then write 'by the owner' (or their name) and how they confirmed")
            paths_exist(r["evidence"], cid, "Evidence")
        elif proof == "policy":
            if len(r["evidence"]) < 8:
                err(cid, "policy pass needs Evidence naming the rule or hook that enforces it, and where")
            paths_exist(r["evidence"], cid, "Evidence")
            policy_rule_still_there(r["evidence"], cid)
            if re.search(r"(^|\s)(~[/\\]|[A-Za-z]:[/\\]|/home/|/Users/)", r["evidence"]):
                warn(cid, "policy evidence points outside the repo (one machine only); prefer a rule file in the repo (AGENTS.md, CONTRIBUTING.md)")

    if gate and not lvl_gate:
        errors.append("gate: this baseline is at level 'light', an assessment that proves nothing; move it to 'standard' "
                      "(Level: standard) and prove the core checks before it can pass a gate")
    if gate:  # "is it ready for its stage?": nothing required may be open, stale or regressed
        req = set(L.required_ids(checks, b["stage"], b["parts"], b["features"], core_only=core_only))
        for r in b["rows"]:
            if r["id"] in req and r["status"] in ("open", "stale", "regressed"):
                err(r["id"], f"gate: still {r['status']}")
    present = {r["id"] for r in b["rows"]}
    required_now = set(L.required_ids(checks, b["stage"], b["parts"], b["features"], core_only=core_only))
    for r in b["rows"]:  # a row the baseline's own stage, parts and features don't call for (core levels: core rows only)
        c = checks.get(r["id"])
        if c and r["id"] not in required_now and (not core_only or c.get("core")):
            why = (f"needs feature {', '.join(sorted(c['features']))}" if c["features"] and not (c["features"] & b["features"])
                   else f"stage {c['stage']}" if c["stage"] > b["stage"] else "not for these parts")
            warn(r["id"], f"listed, but doesn't apply to this baseline ({why}); drop the row or fix Stage, Parts or Features")
    for cid in L.required_ids(checks, b["stage"], b["parts"], b["features"], core_only=core_only):
        if cid not in present:
            since = checks[cid]["since"]
            newer = b["checklist_version"] and since and L.ver_key(since) > on
            err(cid, "missing" + (f" (new in checklist {since}; this baseline is on {b['checklist_version']})" if newer else ""))
    recipes = repo / ".bedrock" / "breaks.json"
    if recipes.is_file():
        shaped = scan_leaks.key_shapes(recipes.read_text("utf-8", "replace"))
        if shaped:
            warn("breaks", f".bedrock/breaks.json holds a value shaped like a live key ({', '.join(shaped)}) written out in "
                           "full; write {{bedrock-fake:<kind>}} in its place (make_breaks.py --fakes lists the kinds)")
    if b["checklist_version"] != version:
        warn("baseline", f"on checklist {b['checklist_version'] or '?'}, current is {version}: add new checks, then update the header")
    try:
        import detect_stage
        det = detect_stage.detect(repo)
        if det["stage"] > b["stage"] and not b["stage_override"]:
            warn("stage", f"repo looks like stage {det['stage']} ({'; '.join(det['why'][:3])}) but BASELINE says {b['stage']}; "
                          "raise it, or add 'Stage override: <reason>'")
        extra = set(det["parts"]) - b["parts"] - {"any"}
        if extra and "any" not in b["parts"] and not b.get("parts_override"):
            warn("parts", f"repo also has parts {sorted(extra)} not listed in Parts (or explain in 'Parts override:')")
        extra_f = set(det.get("features", [])) - b["features"]
        late = {f for f in extra_f if L.ver_key(L.FEATURE_SINCE.get(f, "0")) > on}   # detection learned it after this baseline
        if late and not b.get("features_override"):
            warn("features", f"repo seems to use {sorted(late)}, a feature bedrock detects since checklist "
                             f"{max(L.FEATURE_SINCE[f] for f in late)}; add it to Features when this baseline is moved up, or "
                             "explain in 'Features override: <reason>'")
        extra_f -= late
        if extra_f:
            if b.get("features_override"):
                warn("features", f"repo seems to use {sorted(extra_f)}; overridden: {b['features_override']}")
            else:
                err("features", f"repo seems to use {sorted(extra_f)} but Features doesn't list them (their checks are skipped); "
                                "add them, or explain in 'Features override: <reason>'")
    except Exception as e:
        warn("stage", f"stage detection skipped: {e}")
    b["counts"] = counts
    return b, errors, warnings


def main():
    L.utf8_stdout()
    ap = argparse.ArgumentParser()
    ap.add_argument("repo")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--gate", action="store_true", help="fail if any required check is open, stale or regressed")
    ap.add_argument("--core", action="store_true", help="only the core checks: missing and open rows outside the core are ignored")
    a = ap.parse_args()
    repo = Path(a.repo).resolve()
    b, errors, warnings = lint(repo, gate=a.gate, core_only=a.core)
    if a.json:
        print(json.dumps({"repo": str(repo), "baseline": bool(b), "counts": (b or {}).get("counts"), "errors": errors,
                          "warnings": warnings}, indent=2))
    elif b is None:
        print(f"{repo}: no BASELINE.md")
    else:
        c = b["counts"]
        covered = sum(1 for r in b["rows"] if r["status"] == "open" and L.command_of(r["evidence"]))
        print(f"{b['app']}: stage {b['stage']}, level {b['level']}, {len(b['rows'])} rows ({c.get('pass', 0)} pass, {c.get('open', 0)} open, "
              f"{c.get('regressed', 0)} regressed, {c.get('stale', 0)} stale"
              f"{f', {covered} of the open ones covered by a test, not proven' if covered else ''}), {len(errors)} errors, {len(warnings)} warnings")
        for e in errors:
            print("  ERROR  " + e)
        for w in warnings:
            print("  warn   " + w)
    sys.exit(2 if b is None else (1 if errors else 0))


if __name__ == "__main__":
    main()




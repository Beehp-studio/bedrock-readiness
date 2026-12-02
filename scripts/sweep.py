"""Regression sweep across apps. Never edits the apps; proofs run in throwaway clones of each app's default branch.

Usage: python sweep.py [--config ~/.claude/bedrock.local.json] [--sample 3] [--no-run] [--pages DIR]
Config: {"apps": [{"name", "path", "branch"?, "skip"?, "env_keep"?}], "roots": ["..."], "pages"?: "DIR"}
  "branch" names the line the app really ships from when it isn't the default branch (proofs run there).
- Only apps listed in "apps" are run. Folders with a BASELINE.md found under "roots" are reported, not run,
  so a stray repo's commands never execute unattended.
- For each listed app: detect its stage, lint BASELINE.md, re-run its proofs on the default branch, and break-check
  every tested pass (or, with --sample N, the changed ones plus N random ones).
- Writes <results>/_sweep/sweep-latest.json and sweep-latest.md. Always exits 0; read the summary.
- A tested pass that is in the working tree's BASELINE.md but not committed on the swept branch is reported as
  "not on <branch>": the sweep couldn't prove it, so it doesn't count as holding.
- Remembers the strongest state it has seen for each app and reports anything weaker at every sweep until it is
  undone or accepted (sweep.py --accept "<app name>", on the owner's yes): a lower stage or level, a dropped part or
  feature, a pass that is now n/a, an accepted risk or gone, a tested pass that is now signed by hand. It compares
  the BASELINE.md committed on the swept branch, not the working tree. The state lives in the results folder, so in
  CI keep that folder between runs.
- "leak_scan": ["folder", ...] in the config (once for everything) or inside one app's entry runs scan_leaks.py over
  chat exports and agent transcripts and reports how many live-looking keys it found, never the keys. Keys listed in
  an app's .bedrock/rotated-keys.txt are rotated and don't count. A folder that isn't there is an error, not a zero.
  Values the owner has marked as test values (an app's .bedrock/known-fakes.txt, or the file named by
  "leak_known_fakes" in the config) don't count either, for 180 days from the date on their line; the report says
  how many values and places that list hid, every week.
- With --pages DIR (or "pages" in the config): also rebuilds each app's readiness page as DIR/<app>-readiness.html and
  writes DIR/all-apps-readiness.html, one page with every app at a glance.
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
import detect_stage  # noqa: E402
import scan_leaks  # noqa: E402
import lint_baseline  # noqa: E402
import mutate_check  # noqa: E402
import run_baseline  # noqa: E402
import report  # noqa: E402


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "app"


def write_pages(rep_: dict, apps: list, out_dir: Path):
    """Each app's readiness page plus one overview. Pages are read-only views of BASELINE.md and the proof records."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    by_name = {a["name"]: a for a in apps}
    for row in rep_["apps"]:
        item = {"name": row["name"], "state": row["state"], "stage": row.get("stage"), "level": None,
                "headline": "", "counts": None, "page": None}
        a = by_name.get(row["name"])
        if a and row["state"] not in ("skipped", "no-baseline"):
            try:
                d = report.page_data(a["path"])
                page = f"{slug(row['name'])}-readiness.html"
                (out_dir / page).write_text(report.to_html(a["path"]), encoding="utf-8")
                cnt = {}
                for x in d["checks"]:
                    k = "gap" if x[1] == "regressed" else x[1]
                    cnt[k] = cnt.get(k, 0) + 1
                item.update(level=d["level"], headline=d["headline"], counts=cnt, page=page)
            except Exception as e:  # a broken page must not stop the sweep
                item["headline"] = f"page not built: {e}"
        elif row["state"] == "no-baseline":
            item["headline"] = f"No BASELINE.md yet (looks like stage {row.get('detected_stage', '?')})."
        rows.append(item)
    data = {"date": rep_["date"], "bedrock": L.BEDROCK_VERSION, "apps": rows}
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    tpl = (L.SKILL_DIR / "templates" / "overview.html").read_text(encoding="utf-8")
    (out_dir / "all-apps-readiness.html").write_text(tpl.replace("__DATA__", payload), encoding="utf-8")
    return out_dir / "all-apps-readiness.html"

DEFAULT_CONFIG = Path.home() / ".claude" / "bedrock.local.json"
DEFERRED = {"later", "sketch", "still a sketch"}


def listed_apps(cfg: dict):
    out, problems = [], []
    for a in cfg.get("apps", []):
        raw = (a.get("path") or "").strip()
        if not raw:
            problems.append(f"app '{a.get('name', '?')}' has no path; skipped")
            continue
        p = Path(raw).expanduser()
        if not p.is_absolute() or not p.exists():
            problems.append(f"app '{a.get('name', raw)}': path {raw} not found; skipped")
            continue
        out.append({"name": a.get("name", p.name), "path": p.resolve(), "skip": bool(a.get("skip")),
                    "branch": (a.get("branch") or "").strip(), "python": (a.get("python") or "").strip(),
                    "leak_scan": a.get("leak_scan") or []})
    return out, problems


def discovered(cfg: dict, known: set):
    found = []
    for root in cfg.get("roots", []):
        r = Path(root).expanduser()
        if r.is_dir():
            for b in r.glob("*/BASELINE.md"):
                p = b.parent.resolve()
                if p not in known and "worktrees" not in p.parts:
                    found.append(str(p))
    return found


def _row_state(v):
    """A remembered row: [status, proof]. Older state files kept the status alone."""
    return (v, "") if isinstance(v, str) else (v[0], v[1] if len(v) > 1 else "")


def downgrades(high: dict, b: dict):
    """What is weaker than the strongest state the sweep has seen for this app. Levels only add, a stage, part or
    feature drops only when the app really shrank, and a pass turns into n/a, an accepted risk or a hand-signed row
    only on the owner's say. Each is reported at every sweep until it is undone or accepted."""
    out = []
    if not high:
        return out
    if high.get("stage") is not None and b["stage"] < high["stage"]:
        out.append(f"stage lowered from {high['stage']} to {b['stage']}")
    lv = list(L.LEVELS)
    if high.get("level") in lv and b.get("level") in lv and lv.index(b["level"]) < lv.index(high["level"]):
        out.append(f"level lowered from {high['level']} to {b['level']}")
    for f in sorted(set(high.get("features") or []) - set(b["features"])):
        out.append(f"feature '{f}' dropped from Features (its checks stop applying)")
    if "any" not in b["parts"]:
        for p in sorted(set(high.get("parts") or []) - set(b["parts"]) - {"any"}):
            out.append(f"part '{p}' dropped from Parts (its checks stop applying)")
    now = {L.proof_key(r): (r["status"], r["proof"]) for r in b["rows"]}
    for key, was in sorted((high.get("rows") or {}).items()):
        was_status, was_proof = _row_state(was)
        if was_status != "pass":
            continue
        cid, st = key.split("@")[0], now.get(key)
        if st is None:
            out.append(f"{cid} was a pass and its row is gone")
        elif st[0] in ("n/a", "accepted-risk"):
            out.append(f"{cid} was a pass and is now {st[0]}")
        elif st[0] == "pass" and was_proof in L.RUNNABLE and st[1] not in L.RUNNABLE:
            out.append(f"{cid} was proven by a {was_proof} and is now signed by hand ({st[1] or 'no proof type'})")
    return out


def current_state(b: dict, date: str):
    return {"stage": b["stage"], "level": b.get("level"), "date": date, "features": sorted(b["features"]),
            "parts": sorted(b["parts"]), "rows": {L.proof_key(x): [x["status"], x["proof"]] for x in b["rows"]}}


def remember(high: dict, b: dict, date: str):
    """The strongest state seen so far. A weaker baseline never replaces it, so a downgrade keeps being reported;
    anything new or stronger is added."""
    now = current_state(b, date)
    if not high:
        return now
    lv = list(L.LEVELS)
    out = dict(high, date=date)
    out["stage"] = max(high.get("stage") or 0, now["stage"])
    if now["level"] in lv and (high.get("level") not in lv or lv.index(now["level"]) > lv.index(high["level"])):
        out["level"] = now["level"]
    out["features"] = sorted(set(high.get("features") or []) | set(now["features"]))
    out["parts"] = sorted(set(high.get("parts") or []) | set(now["parts"]))
    rows = {k: list(_row_state(v)) for k, v in (high.get("rows") or {}).items()}
    for k, (status, proof) in now["rows"].items():
        was_status, was_proof = rows.get(k, ("", ""))
        if status == "pass" and not (was_status == "pass" and was_proof in L.RUNNABLE and proof not in L.RUNNABLE):
            rows[k] = [status, proof]
        elif was_status != "pass":
            rows[k] = [status, proof]
    out["rows"] = rows
    return out


def baseline_on(repo: Path, ref: str, name: str):
    """BASELINE.md as committed at a ref (split files under .bedrock/baseline.d too). None when it can't be read."""
    if not (Path(repo) / ".git").exists():
        return None
    text = L.git(repo, "show", f"{ref}:BASELINE.md")
    if not text:
        return None
    b = L.parse_baseline_text(text, name)
    for f in (L.git(repo, "ls-tree", "-r", "--name-only", ref, ".bedrock/baseline.d") or "").splitlines():
        if f.endswith(".md"):
            b["rows"] += L.parse_baseline_text(L.git(repo, "show", f"{ref}:{f}") or "", name)["rows"]
    return L.settle_level(b)


def swept_ref(repo: Path, branch: str) -> str:
    return branch or (L.default_branch(repo) if (Path(repo) / ".git").exists() else "HEAD")


def tested_passes_at(repo: Path, ref: str, name: str):
    """IDs that are tested passes in the BASELINE.md committed at a ref. None when it can't be read."""
    b = baseline_on(repo, ref, name)
    return None if b is None else {x["id"] for x in b["rows"] if x["status"] == "pass" and x["proof"] in L.RUNNABLE}


def leak_report(folders, rotated_files, fake_files=()):
    """A leak scan in numbers: distinct live-looking keys that aren't on a rotated list or a known test value. Never
    the keys. "hidden" says how much the known test values kept out of the count, so that list is never out of sight."""
    rotated, fakes, problems = {}, {}, []
    for rf in rotated_files:
        rotated.update(scan_leaks.load_rotated(rf))
    for ff in fake_files:
        good, bad = scan_leaks.load_known_fakes(Path(ff).expanduser())
        fakes.update(good)
        problems += bad
    try:
        found = scan_leaks.scan([Path(f).expanduser() for f in folders], rotated=rotated, fakes=fakes)
    except Exception as e:  # a scan that can't run is reported, never a silent zero
        return {"error": str(e)}
    why = scan_leaks.unreadable(found)
    if why:
        return {"error": why}
    keys = scan_leaks.summary(found)
    return {"files": found["files_scanned"], "hits": len(keys), "kinds": sorted({k["kind"] for k in keys}),
            "fingerprints": [k["fingerprint"] for k in keys], "rotated": len(scan_leaks.summary(found, rotated=True)),
            "hidden": scan_leaks.hidden(found), "known_fakes_problems": problems,
            "unread": [s for s in found["skipped"] if not s.endswith(": not found")]}


def gate_due(b, det):
    if b is None:
        return det["stage"] >= 1
    if b["stage_override"]:
        return False
    deferred = b["gate_answer"] in DEFERRED
    if deferred:
        return b["next_ask_after"] is None or b["next_ask_after"] <= L.today()
    return det["stage"] > b["stage"]  # answered "build" earlier, and it has grown since


def sweep(cfg: dict, sample: int, run: bool, pages=None):
    base = L.results_dir("_sweep")
    apps, problems = listed_apps(cfg)
    report = {"date": dt.date.today().isoformat(), "apps": [], "problems": problems,
              "not_in_config": discovered(cfg, {a["path"] for a in apps})}
    for a in apps:
        repo = a["path"]
        row = {"name": a["name"], "path": str(repo)}
        if a["skip"]:
            row["state"] = "skipped"
            report["apps"].append(row)
            continue
        det = detect_stage.detect(repo)
        row.update(detected_stage=det["stage"], detected_parts=det["parts"], detected_features=det["features"])
        b = L.load_baseline(repo)
        row["ask_gate"] = gate_due(b, det)
        if b is None:
            row["state"] = "no-baseline"
            report["apps"].append(row)
            continue
        row["stage"] = b["stage"]
        try:
            linted, errors, warnings = lint_baseline.lint(repo)
            _, gate_errs, _ = lint_baseline.lint(repo, gate=True)
        except Exception as e:
            linted, errors, warnings, gate_errs = {}, [f"lint crashed: {e}"], [], []
        row["open_required"] = [e.split(":")[0] for e in gate_errs if "gate: still" in e]
        row.update(lint_errors=errors, lint_warnings=warnings, counts=(linted or {}).get("counts", {}))
        state_p = base / "baseline-state.json"
        try:
            seen = json.loads(state_p.read_text(encoding="utf-8")) if state_p.exists() else {}
        except ValueError:
            seen = {}
        # what is remembered is the baseline committed on the swept branch, so a checkout sitting on another branch
        # (or with edits not committed yet) neither hides a downgrade nor invents one
        kept = baseline_on(repo, swept_ref(repo, a["branch"]), a["name"]) or b
        row["downgrades"] = downgrades(seen.get(str(repo)), kept)
        seen[str(repo)] = remember(seen.get(str(repo)), kept, report["date"])
        L.write_json(state_p, seen)
        if a.get("leak_scan"):
            row["leaks"] = leak_report(a["leak_scan"], [repo / ".bedrock" / "rotated-keys.txt"],
                                       [repo / ".bedrock" / "known-fakes.txt"])
        import os as _os
        _os.environ.pop("BEDROCK_PYTHON", None)
        if a["python"]:
            _os.environ["BEDROCK_PYTHON"] = a["python"]
        else:
            L.use_app_python(repo)
        if run:  # re-prove even when the gate was deferred: a forged or stale record shouldn't stay green
            ref = swept_ref(repo, a["branch"])
            row["ref"] = ref
            try:
                r = run_baseline.run(repo, ref, 600)
                if r is None:
                    row["run_error"] = f"no BASELINE.md committed on {ref}"
                else:
                    row.update(failing=r["failing"], regressions=r["regressions"], fixed=r["fixed"], sha=r.get("sha"))
                    proofs = L.load_proofs(repo)
                    prev = {}
                    prev_p = base / "proof-hashes.json"
                    if prev_p.exists():
                        prev = json.loads(prev_p.read_text(encoding="utf-8")).get(str(repo), {})
                    changed = [k.split("@")[0] for k, v in proofs.items() if prev.get(k) != v.get("patch_sha256")]
                    pool = [x["id"] for x in b["rows"] if x["status"] == "pass" and x["proof"] in L.RUNNABLE and x["id"] not in changed]
                    ids = set(changed) | (set(pool) if not sample else set(L.pick_sample(pool, sample)))
                    m = mutate_check.check(repo, ref, ids=ids) if ids else {"results": []}
                    row["not_proven"] = [{"id": x["id"], "result": x["result"], "detail": x["detail"][:300]}
                                         for x in (m or {"results": []})["results"] if x["result"] != "proven"]
                    # a tested pass in the working tree that the swept branch doesn't have was never proven here
                    # (worked out from the branch's own BASELINE.md, so sampling doesn't hide one)
                    wt_pass = {x["id"] for x in b["rows"] if x["status"] == "pass" and x["proof"] in L.RUNNABLE}
                    on_ref = tested_passes_at(repo, ref, a["name"])
                    row["not_proven"] += [{"id": i, "result": f"not on {ref}", "detail":
                                           f"a pass in the working tree's BASELINE.md, but not a committed pass on {ref}, so the "
                                           "sweep couldn't prove it; merge it, or it doesn't count"}
                                          for i in sorted(wt_pass - on_ref)] if on_ref is not None else []
                    allp = json.loads(prev_p.read_text(encoding="utf-8")) if prev_p.exists() else {}
                    allp[str(repo)] = {k: v.get("patch_sha256") for k, v in proofs.items()}
                    L.write_json(prev_p, allp)
            except Exception as e:
                row["run_error"] = str(e)
        open_n = row["counts"].get("open", 0) + row["counts"].get("stale", 0) + row["counts"].get("regressed", 0)
        bad = (row.get("failing") or row.get("not_proven") or errors or row.get("run_error") or row.get("downgrades")
               or (row.get("leaks") or {}).get("hits") or (row.get("leaks") or {}).get("error"))
        row["state"] = "attention" if bad else ("open-items" if open_n else "holds")
        report["apps"].append(row)
    import os as _os
    _os.environ.pop("BEDROCK_PYTHON", None)  # each app chose its own; don't leak the last one
    if cfg.get("leak_scan"):  # one scan for everything: reported once, not against every app
        report["leaks"] = leak_report(cfg["leak_scan"], [a["path"] / ".bedrock" / "rotated-keys.txt" for a in apps],
                                      [a["path"] / ".bedrock" / "known-fakes.txt" for a in apps]
                                      + ([cfg["leak_known_fakes"]] if cfg.get("leak_known_fakes") else []))
    out_dir = pages or cfg.get("pages")
    if out_dir:
        report["overview"] = str(write_pages(report, apps, Path(out_dir).expanduser()))
    L.write_json(base / "sweep-latest.json", report)
    L.write_json(base / f"sweep-{report['date']}.json", report)
    (base / "sweep-latest.md").write_text(to_md(report), encoding="utf-8")
    return report


def leak_lines(lk):
    lk = lk or {}
    if lk.get("error"):
        return [f"- leak scan didn't run, so it says nothing: {lk['error']}"]
    out = []
    if lk.get("hits"):
        out.append(f"- leak scan: {lk['hits']} live-looking key(s) ({', '.join(lk['kinds'])}; fingerprints {', '.join(lk['fingerprints'])}) "
                   "in chat exports or transcripts. Rotate each one today, then add its fingerprint and the date to "
                   ".bedrock/rotated-keys.txt (scan_leaks.py names the files)")
    hid = scan_leaks.hidden_line(lk.get("hidden") or {})
    if hid:   # said every week, also when nothing is live: what a list hides must stay in sight
        out.append(f"- leak scan, not counted: {hid}")
    out += [f"- leak scan, known test values list: {p}" for p in lk.get("known_fakes_problems") or []]
    unread = lk.get("unread") or []
    if unread:   # a file left unread must not read as clean
        out.append(f"- leak scan: {len(unread)} file(s) weren't read, so they say nothing: " + "; ".join(unread[:3])
                   + (f"; and {len(unread) - 3} more" if len(unread) > 3 else "")
                   + ". Unpack an archive; for a file over the size limit run scan_leaks.py on it with a larger --max-mb")
    return out


def to_md(rep):
    lines = [f"# bedrock sweep {rep['date']}", "",
             "| App | Stage | State | Pass / open | Failing | Not proven | Lint errors | Gate due |",
             "|---|---|---|---|---|---|---|---|"]
    for a in rep["apps"]:
        stage = a.get("stage", f"none (looks like {a.get('detected_stage', '?')})")
        c = a.get("counts", {})
        lines.append(f"| {a['name']} | {stage} | {a['state']} | {c.get('pass', 0)} / {c.get('open', 0)} | "
                     f"{', '.join(a.get('failing', [])) or '-'} | "
                     f"{', '.join(x['id'] + ' ' + x['result'] for x in a.get('not_proven', [])) or '-'} | "
                     f"{len(a.get('lint_errors', []))} | {'yes' if a.get('ask_gate') else '-'} |")
    lines.append("")
    for a in rep["apps"]:
        items = [f"- ERROR {e}" for e in a.get("lint_errors", [])[:40]] + [f"- warn {w}" for w in a.get("lint_warnings", [])]
        items += [f"- not proven: {x['id']} {x['result']} {x['detail']}" for x in a.get("not_proven", [])]
        if a.get("open_required"):
            items.append(f"- still open for stage {a.get('stage')}: {', '.join(a['open_required'])}")
        if a.get("run_error"):
            items.append(f"- run error: {a['run_error']}")
        items += [f"- weaker than before: {d} (undo it, or with the owner's yes run sweep.py --accept \"{a['name']}\")"
                  for d in a.get("downgrades", [])]
        items += leak_lines(a.get("leaks"))
        if items:
            lines += [f"## {a['name']}"] + items + [""]
    if leak_lines(rep.get("leaks")):
        lines += ["## Leak scan (every app)"] + leak_lines(rep.get("leaks")) + [""]
    if rep["problems"]:
        lines += ["## Config problems"] + [f"- {p}" for p in rep["problems"]] + [""]
    if rep["not_in_config"]:
        lines += ["## Found but not in the config (not run)"] + [f"- {p}" for p in rep["not_in_config"]] + [""]
    return "\n".join(lines)


def main():
    L.utf8_stdout()
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(DEFAULT_CONFIG))
    ap.add_argument("--sample", type=int, default=0, help="break-check only N random passes (default 0 = all)")
    ap.add_argument("--no-run", action="store_true", help="detect and lint only")
    ap.add_argument("--strict", action="store_true", help="exit 1 if any app needs attention (for CI)")
    ap.add_argument("--pages", default=None, help="folder for each app's readiness page and the all-apps page")
    ap.add_argument("--accept", default=None, metavar="APP",
                    help="on the owner's yes: take this app's baseline as it is now as the state to compare with, so "
                         "the downgrades reported for it stop")
    a = ap.parse_args()
    cfg_p = Path(a.config).expanduser()
    if not cfg_p.exists():
        print(f"No config at {cfg_p}. Create it: {{\"apps\": [{{\"name\": \"my-app\", \"path\": \"/abs/path\"}}]}}")
        return
    if a.accept:
        apps, _ = listed_apps(json.loads(cfg_p.read_text(encoding="utf-8")))
        hit = [x for x in apps if x["name"].lower() == a.accept.lower()]
        b = (baseline_on(hit[0]["path"], swept_ref(hit[0]["path"], hit[0]["branch"]), hit[0]["name"])
             or L.load_baseline(hit[0]["path"])) if hit else None
        if b is None:
            print(f"no app named '{a.accept}' with a BASELINE.md in {cfg_p}")
            sys.exit(1)
        state_p = L.results_dir("_sweep") / "baseline-state.json"
        try:
            seen = json.loads(state_p.read_text(encoding="utf-8")) if state_p.exists() else {}
        except ValueError:   # a damaged state file is started again, as the sweep itself does
            seen = {}
        was = downgrades(seen.get(str(hit[0]["path"])), b)
        seen[str(hit[0]["path"])] = current_state(b, dt.date.today().isoformat())
        L.write_json(state_p, seen)
        print(f"{hit[0]['name']}: accepted as it is now ({len(was)} downgrade(s) cleared: {'; '.join(was) or 'none'})")
        return
    rep = sweep(json.loads(cfg_p.read_text(encoding="utf-8")), a.sample, not a.no_run, a.pages)
    print(to_md(rep))
    if rep.get("overview"):
        print(f"wrote {rep['overview']}")
    lk = rep.get("leaks") or {}
    if a.strict and (any(x.get("state") == "attention" for x in rep["apps"]) or lk.get("hits") or lk.get("error")):
        sys.exit(1)


if __name__ == "__main__":
    main()

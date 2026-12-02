"""A one-page readiness report for an app: stage, what's proven, what's open (core first), last runs. Read-only.

Usage: python report.py <repo> [--html out.html] [--md out.md]
Without --html/--md it prints Markdown. The HTML is one self-contained file (its data and script inline, nothing
fetched): it works offline, in light and dark, on phone and desktop. It draws the checks as layers of ground and shows
what to do next in order, the owner's part and the agent's part, and what each level would add.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bedrock_lib as L  # noqa: E402
import lint_baseline  # noqa: E402

STAGES = {0: "Sketch", 1: "Becoming an app", 2: "Others use it", 3: "Public or paid"}


def gather(repo: Path):
    b, errors, warnings = lint_baseline.lint(repo)
    if b is None:
        return None
    _, checks = L.load_checklist()
    core_only, _ = L.level_scope(b["level"])
    req = set(L.required_ids(checks, b["stage"], b["parts"], b["features"], core_only=core_only))
    core = {c for c in req if checks[c].get("core")}
    rows = [r for r in b["rows"] if r["id"] in checks]
    by_status = {}
    for r in rows:
        by_status.setdefault(r["status"], []).append(r)
    proven = {k for k, v in L.load_proofs(repo).items() if v.get("result") == "proven"}
    res_dir = L.results_dir(b["app"])
    runs = sorted(res_dir.glob("latest-*.json"))
    last_run = json.loads(runs[-1].read_text(encoding="utf-8")) if runs else None
    mut = res_dir / "mutate-latest.json"
    last_mut = json.loads(mut.read_text(encoding="utf-8")) if mut.exists() else None
    done = lambda ids: sum(1 for r in rows if r["id"] in ids and r["status"] in ("pass", "n/a", "accepted-risk"))  # noqa: E731
    return {
        "app": b["app"], "stage": b["stage"], "level": b["level"], "bedrock": L.BEDROCK_VERSION,
        "checklist": L.load_checklist()[0], "baseline_checklist": b["checklist_version"],
        "covered": [(r["id"], "; ".join(L.test_commands(r["evidence"]))) for r in rows if r["status"] == "open" and L.test_commands(r["evidence"])], "parts": sorted(b["parts"]), "features": sorted(b["features"]),
        "required": len(req), "required_done": done(req), "core": len(core), "core_done": done(core),
        "pass": len(by_status.get("pass", [])), "open": len(by_status.get("open", [])),
        "regressed": len(by_status.get("regressed", [])), "stale": len(by_status.get("stale", [])),
        "na": len(by_status.get("n/a", [])), "risk": len(by_status.get("accepted-risk", [])),
        "tested": sum(1 for r in rows if r["status"] == "pass" and r["proof"] in L.RUNNABLE),
        "proven": len(proven),
        "open_core": [(r["id"], checks[r["id"]]["check"]) for r in rows if r["id"] in core and r["status"] in ("open", "stale", "regressed")
                      and not (r["status"] == "open" and L.command_of(r["evidence"]))],
        "open_other": [(r["id"], checks[r["id"]]["check"]) for r in rows if r["id"] in req - core and r["status"] in ("open", "stale", "regressed")
                       and not (r["status"] == "open" and L.command_of(r["evidence"]))],
        "risks": [(r["id"], r["notes"]) for r in by_status.get("accepted-risk", [])],
        "errors": errors, "warnings": warnings,
        "last_run": last_run and {"ran": last_run.get("ran"), "ref": last_run.get("ref"), "failing": last_run.get("failing", [])},
        "last_mutate": last_mut and {"ran": last_mut.get("ran"),
                                     "not_proven": [(x["id"], x["result"]) for x in last_mut.get("results", []) if x["result"] != "proven"]},
        "generated": dt.datetime.now().isoformat(timespec="minutes"),
    }


def verdict(d):
    if d["level"] == "light":
        return (f"assessed (light): {len(d['covered'])} checks covered by a test, none proven", "warn")
    if d["errors"] or d["regressed"] or (d["last_run"] and d["last_run"]["failing"]):
        return "needs attention", "bad"
    if d["core_done"] < d["core"]:
        return "core checks still open", "warn"
    if d["required_done"] < d["required"]:
        return "core done, more to do", "ok"
    return f"ready for stage {d['stage']} at level {d['level']}", "good"


def to_md(d):
    v, _ = verdict(d)
    out = [f"# {d['app']}: {v}", "",
           f"Stage {d['stage']} ({STAGES.get(d['stage'], '?')}), parts {', '.join(d['parts'])}, features {', '.join(d['features']) or 'none'}.", "",
           f"- Core checks: {d['core_done']} of {d['core']} done",
           f"- All required checks: {d['required_done']} of {d['required']} done",
           f"- Tested passes: {d['tested']} ({d['proven']} with a proven break check)",
           f"- Open {d['open']}, regressed {d['regressed']}, stale {d['stale']}, n/a {d['na']}, accepted risks {d['risk']}"]
    if d["last_run"]:
        out.append(f"- Last run: {d['last_run']['ran']} at {d['last_run']['ref']}: {len(d['last_run']['failing'])} failing")
    if d["covered"]:
        out += ["", "## Covered by a test, not proven yet"] + [f"- {i}: `{c}`" for i, c in d["covered"]]
    if d["open_core"]:
        out += ["", "## Core gaps (no test yet)"] + [f"- {i}: {c}" for i, c in d["open_core"]]
    if d["open_other"]:
        out += ["", "## Other gaps (no test yet)"] + [f"- {i}: {c}" for i, c in d["open_other"]]
    if d["risks"]:
        out += ["", "## Accepted risks"] + [f"- {i}: {n}" for i, n in d["risks"]]
    if d["errors"]:
        out += ["", "## Problems"] + [f"- {e}" for e in d["errors"][:40]]
    out += ["", f"_Generated {d['generated']} by bedrock {d['bedrock']} (checklist {d['checklist']}; this baseline is on "
                f"{d['baseline_checklist'] or '?'}), level {d['level']}._"]
    return "\n".join(out) + "\n"


TEMPLATE = L.SKILL_DIR / "templates" / "report.html"
PLAIN = L.SKILL_DIR / "references" / "plain.json"
# Which gaps to close first: what exposes data or lets strangers in, then abuse, then reliability.
RISK_ORDER = ["SEC", "AUTHZ", "AUTH", "WEB", "LOC", "AI", "MONEY", "ABU", "PRIV", "DATA", "REL", "INP", "EXIT", "MEM", "OBS", "COST"]
LEVEL_TEXT = {
    "light": "Reads the code and existing tests and names the test behind each key protection. Changes nothing, so it "
             "can't call the app ready.",
    "standard": "Proves the key protections (the ones that expose data, money or your bill): each is broken on purpose "
                "in a throwaway copy and its test must catch it. Builds tests where there are none, on a branch.",
    "full": "Every check for the app's stage: also memory over 10 minutes, start-up time on a modest laptop, "
            "accessibility and operations. Best before a public launch.",
}


def fmt_minutes(lo, hi):
    lo, hi = int(round(lo)), int(round(hi))
    if hi <= 0:
        return "nothing left"
    if hi < 60:
        return f"under {hi} min" if lo <= 1 else f"{lo} to {hi} min"
    if lo < 60:
        return f"{max(lo, 5)} min to {max(1, round(hi / 60))} h"
    a, b = max(1, round(lo / 60)), max(1, round(hi / 60))
    return f"about {a} h" if a == b else f"{a} to {b} h"


def cap(s: str) -> str:
    """Upper-case the first letter only (str.capitalize lower-cases the rest: 'PC' would become 'pc')."""
    return s[:1].upper() + s[1:]


def you_minutes(n):
    if n == 0:
        return "nothing"
    if n < 8:
        return f"about {max(10, 5 * round(n * 7 / 5))} min"
    return f"about {max(1, round(n * 7 / 60))} h"


def friendly(err: str) -> str:
    """Lint errors, worded for someone reading the page for the first time."""
    m = re.match(r"^([A-Z0-9]+-\d+): missing", err)
    if m:
        return (f"{m[1]} isn't in BASELINE.md yet (the checklist gained it). Add it with "
                f"init_baseline.py <repo> --upgrade --level <your level>; existing rows stay as they are.")
    return err


def _plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def page_data(repo: Path):
    import plan as P
    d = gather(repo)
    if d is None:
        return None
    b, errors, _ = lint_baseline.lint(repo)
    _, checks = L.load_checklist()
    plain = {k: v for k, v in json.loads(PLAIN.read_text(encoding="utf-8")).items() if not k.startswith("_")}
    proofs = L.load_proofs(repo)
    core_only, _ = L.level_scope(b["level"])
    req = L.required_ids(checks, b["stage"], b["parts"], b["features"], core_only=core_only)
    rows = {r["id"]: r for r in b["rows"] if r["id"] in checks}
    out, actions = [], {}
    for cid in list(dict.fromkeys(req + list(rows))):
        c, r = checks[cid], rows.get(cid)
        st = (r or {}).get("status", "open")
        cmds = L.test_commands((r or {}).get("evidence", ""))
        rec = proofs.get(L.proof_key(r)) if r else None
        if st == "regressed":
            cat = "regressed"
        elif st in ("n/a", "accepted-risk"):
            cat = "na"
        elif st == "pass" and (r["proof"] not in L.RUNNABLE or (rec and rec.get("result") == "proven")):
            cat = "proven"
        elif c["proof"] <= {"manual"}:
            cat = "person"
        elif cmds and not (r or {}).get("notes", "").lower().lstrip().startswith("gap"):
            cat = "covered"
        else:
            cat = "gap"
        title, why, todo = (plain.get(cid, []) + [c["check"], "", ""][len(plain.get(cid, [])):])[:3]
        out.append([cid, cat, title, why, cmds, (r or {}).get("notes", "")])
        actions[cid] = todo or title
    n = sum(1 for x in out if x[1] != "na")
    cnt = {k: sum(1 for x in out if x[1] == k) for k in ("proven", "covered", "person", "gap", "regressed")}
    pl = P.plan(repo)["levels"]
    level = b["level"]
    if level == "light":
        nxt = "standard"
    elif level == "standard":
        nxt = "standard" if cnt["gap"] + cnt["covered"] + cnt["regressed"] else "full"
    else:
        nxt = "full"
    word = "key protections" if core_only else "checks"
    na_n = sum(1 for x in out if x[1] == "na")
    na_note = f" {na_n} more don't apply to this app." if na_n else ""
    if cnt["regressed"]:
        k = cnt["regressed"]
        headline = f"{_plural(k, 'protection')} came undone. Fix {'it' if k == 1 else 'them'} first."
    elif level == "light":
        headline = (f"{cnt['covered']} of {n} {word} already have a test. None is proven yet." if not cnt["proven"]
                    else f"{cnt['proven']} of {n} {word} proven, and {cnt['covered']} more have a test.")
    elif cnt["proven"] == n:
        headline = f"Ready for stage {b['stage']}: all {n} {word} proven."
    else:
        left = [_plural(cnt["gap"], "gap") if cnt["gap"] else "",
                f"{cnt['covered']} to prove" if cnt["covered"] else "",
                f"{cnt['person']} for you" if cnt["person"] else ""]
        headline = f"{cnt['proven']} of {n} {word} proven. Left: {', '.join(x for x in left if x)}."
    lede = {"light": "This was a light check: bedrock read the code and existing tests and changed nothing.",
            "standard": "Standard means every key protection gets proven: broken on purpose in a throwaway copy, "
                        "and its test must catch it.",
            "full": "Full means every check for this stage gets proven or signed off."}.get(level, "")
    lede_more = ("Proving means breaking each protection on purpose in a throwaway copy and watching its test catch "
                 "it. That happens at the standard level.") if level == "light" else ""
    person = [x for x in out if x[1] == "person"]
    gaps = sorted([x for x in out if x[1] in ("gap", "regressed")],
                  key=lambda x: (x[1] != "regressed",
                                 RISK_ORDER.index(x[0].split("-")[0]) if x[0].split("-")[0] in RISK_ORDER else 99))
    agent_lv = pl[nxt]
    agent_time = fmt_minutes(*agent_lv["minutes"])
    you = {"title": "Your part", "big": cap(you_minutes(len(person))),
           "text": f"{_plural(len(person), 'thing')} only you can do." if person else "Nothing needs you right now.",
           "items": [actions[x[0]] for x in person]}
    agent = {"title": f"The agent's part, at {nxt}", "big": cap(agent_time),
             "text": "Runs on its own. Start it and check back later." if agent_lv["minutes"][1] else "Nothing left at this level."}
    steps = []
    if cnt["regressed"]:
        steps.append({"title": "Fix what came undone", "who": "agent", "when": "first",
                      "text": "These passed before and fail now: " + "; ".join(x[2] for x in gaps if x[1] == "regressed") + "."})
    if person:
        steps.append({"title": "Do your item" if len(person) == 1 else f"Do your {len(person)} items", "who": "you",
                      "when": you_minutes(len(person)),
                      "text": "Work down the list under Your part, top first." if len(person) > 1 else f"{actions[person[0][0]]}."})
    top = [x for x in gaps if x[1] == "gap"][:3]
    if top:
        steps.append({"title": "Close the riskiest gaps", "who": "agent", "when": f"part of {nxt}",
                      "text": "Start with: " + "; ".join(x[2].lower() for x in top) + "."})
    if level == "light":
        steps.append({"title": "Move to standard", "who": "agent", "when": f"{agent_time}, unattended",
                      "text": f"The agent proves the {cnt['covered']} checks that have a test and builds tests for the "
                              f"{cnt['gap']} gaps, on a branch. Nothing is merged without your yes."})
    elif nxt == "full" and level != "full":
        steps.append({"title": "Go to full before a public launch", "who": "agent",
                      "when": f"{fmt_minutes(*pl['full']['minutes'])}, in sessions",
                      "text": "The key protections are proven. Full adds memory, speed, accessibility and operations checks."})
    elif not steps:
        steps.append({"title": "Keep it proven", "who": "agent", "when": "every week",
                      "text": "The weekly sweep re-runs every proof and tells you only if something comes undone."})
    levels = {}
    for k in L.LEVELS:
        v = pl[k]
        g = v["groups"]
        t_ = fmt_minutes(*v["minutes"])
        if k == "light":
            adds = [["Changes", "nothing"], ["Agent", t_]]
        else:
            extra = v["checks"] - len(out)
            adds = ([["Adds", f"{extra} more checks"]] if extra > 0 else []) + [
                ["To prove", str(len(g["covered"]))], ["To build", str(len(g["build"]) + len(g["slow"]))],
                ["Yours", str(len(g["owner"]))], ["Agent", t_ + (", unattended" if k == "standard" else ", in sessions")],
                ["You", you_minutes(len(g["owner"]))]]
        extra = max(0, v["checks"] - len(out))
        # this page's own counts for what's already listed, so the table and the steps agree
        prove_n = cnt["covered"]
        build = cnt["gap"] + cnt["regressed"]
        hi = v["minutes"][1]
        run = ("while you wait" if hi <= 45 else "while you work on something else" if hi <= 180
               else "overnight: lock the PC, but keep it from sleeping")
        compare = {
            "checks": f"{v['checks']} checks" + (f" ({extra} more)" if extra else ""),
            "does": {"light": "Looks: finds the test behind each one",
                     "standard": f"Proves the {prove_n} that have a test, builds tests for {build}" if build or prove_n else "Re-proves them",
                     "full": f"Everything at standard, plus {extra} more" if extra else "Proves every check"}[k],
            "code": "No changes" if k == "light" else "Changes on a branch; merged only with your yes",
            "agent": cap(t_), "you": cap(you_minutes(len(g["owner"]))),
            "when": {"light": "A first look", "standard": "Before other people use it",
                     "full": "Before a public launch or a store release"}[k],
            "run": cap(run),
        }
        levels[k] = {"checks": v["checks"], "text": LEVEL_TEXT[k], "adds": adds, "compare": compare,
                     "state": "done" if k == level == "light" else ("current" if k == level else "")}
    headline += na_note
    return {"app": d["app"], "stage": b["stage"], "stage_name": STAGES.get(b["stage"], "?").lower(), "level": level,
            "date": f"{dt.date.today().day} {dt.date.today():%b}", "generated": d["generated"].replace("T", " "),
            "bedrock": L.BEDROCK_VERSION, "checklist": d["checklist"], "baseline_checklist": d["baseline_checklist"],
            "headline": headline, "lede": lede, "lede_more": lede_more, "problems": [friendly(e) for e in errors[:40]],
            "you": you, "agent": agent, "steps": steps, "levels": levels, "recommended": nxt, "checks": out}


def to_html(repo: Path):
    data = page_data(repo)
    if data is None:
        return None
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")  # can't close the script tag early
    return TEMPLATE.read_text(encoding="utf-8").replace("__DATA__", payload)


def main():
    L.utf8_stdout()
    ap = argparse.ArgumentParser()
    ap.add_argument("repo")
    ap.add_argument("--html")
    ap.add_argument("--md")
    a = ap.parse_args()
    d = gather(Path(a.repo).resolve())
    if d is None:
        print("no BASELINE.md")
        sys.exit(2)
    if a.html:
        Path(a.html).write_text(to_html(Path(a.repo).resolve()), encoding="utf-8")
        print(f"wrote {Path(a.html).resolve()}")
    if a.md:
        Path(a.md).write_text(to_md(d), encoding="utf-8")
        print(f"wrote {Path(a.md).resolve()}")
    if not a.html and not a.md:
        print(to_md(d))


if __name__ == "__main__":
    main()

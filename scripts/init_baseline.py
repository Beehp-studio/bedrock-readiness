"""Start a BASELINE.md for an app at any point in its life: detect its stage and parts, list every check that applies
as 'open', and leave the evidence to be filled in by the assessment. Never overwrites an existing BASELINE.md.

Usage: python init_baseline.py <repo> [--level light|standard|full] [--stage N] [--parts web,api]
                                [--answer build|later|sketch] [--print]
       python init_baseline.py <repo> --upgrade --level full
         moves an existing baseline to another level: sets its Level line and appends only the rows it's missing.
         Existing rows, statuses and proofs are never touched, so moving up a level never redoes work.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bedrock_lib as L  # noqa: E402
import detect_stage  # noqa: E402


def _row(c, parts):
    part = "any" if "any" in c["parts"] else ", ".join(sorted(c["parts"] & parts)) or "any"
    return f"| {c['id']} | {part} | open | | | | | {c['check']} |"


def draft(repo: Path, stage=None, parts=None, answer=None, features=None, core_only=False, level=None):
    det = detect_stage.detect(repo)
    stage = det["stage"] if stage is None else stage
    parts = set(parts or det["parts"]) or {"any"}
    feats = sorted(features if features is not None else det["features"])
    version, checks = L.load_checklist()
    level = level or ("standard" if core_only else L.DEFAULT_LEVEL)
    core_only = core_only or L.level_scope(level)[0]
    today = dt.date.today()
    name = L.app_name(repo)
    lines = [
        f"# Baseline: {name}", "",
        f"App: {name}", f"Stage: {stage}", f"Parts: {', '.join(sorted(parts))}", f"Features: {', '.join(feats) or 'none'}",
        f"Checklist version: {version}", f"Level: {level}",
        f"Gate answer: {answer or ''}", f"Gate asked: {today if answer else ''}",
        f"Next ask after: {today + dt.timedelta(days=30) if answer in ('later', 'sketch') else ''}",
        "Manual expiry days: 180", "Stage override:", "Parts override:", "Features override:", "",
        "Detected: " + "; ".join(det["why"]), ""] + [f"Risk spotted: {r}" for r in det.get("risks", [])] + ["",
        "| ID | Part | Status | Proof | Evidence | Break | Checked | Notes |", "|---|---|---|---|---|---|---|---|",
    ]
    for cid in L.required_ids(checks, stage, parts, set(feats), core_only=core_only):
        lines.append(_row(checks[cid], parts))
    return "\n".join(lines) + "\n"


def upgrade(repo: Path, level: str):
    """Set an existing baseline's Level and append the rows the new level needs. Returns (text, added ids)."""
    path = repo / "BASELINE.md"
    text = path.read_text(encoding="utf-8")
    b = L.load_baseline(repo)
    version, checks = L.load_checklist()
    # the upgrade is the step that adds the new checks, so it also moves the header to the current checklist
    text = re.sub(r"^Checklist version:.*$", f"Checklist version: {version}", text, count=1, flags=re.M)
    have = {r["id"] for r in b["rows"]}
    need = [c for c in L.required_ids(checks, b["stage"], b["parts"], b["features"], core_only=L.level_scope(level)[0])
            if c not in have]
    if re.search(r"^Level:.*$", text, re.M):
        text = re.sub(r"^Level:.*$", f"Level: {level}", text, count=1, flags=re.M)
    elif re.search(r"^Checklist version:.*$", text, re.M):
        text = re.sub(r"^(Checklist version:.*)$", lambda m: m[1] + f"\nLevel: {level}", text, count=1, flags=re.M)
    else:
        text = f"Level: {level}\n" + text
    lines = text.rstrip("\n").split("\n")
    rows_at = [i for i, ln in enumerate(lines) if ln.startswith("| ")]
    new = [_row(checks[cid], b["parts"]) for cid in need]
    if rows_at:
        last = rows_at[-1]
        lines[last + 1:last + 1] = new
    else:
        lines += ["", "| ID | Part | Status | Proof | Evidence | Break | Checked | Notes |", "|---|---|---|---|---|---|---|---|"] + new
    return "\n".join(lines) + "\n", need


def main():
    L.utf8_stdout()
    ap = argparse.ArgumentParser()
    ap.add_argument("repo")
    ap.add_argument("--stage", type=int)
    ap.add_argument("--parts", default="")
    ap.add_argument("--features", default=None, help="comma list; default: detected")
    ap.add_argument("--answer", default=None, choices=["build", "later", "sketch"],
                    help="the owner's answer to the stage-gate question, once asked (left blank otherwise)")
    ap.add_argument("--print", action="store_true", help="print instead of writing")
    ap.add_argument("--core", action="store_true", help="same as --level standard (kept for older instructions)")
    ap.add_argument("--level", choices=L.LEVELS, default=None,
                    help="light (assess the core checks, prove nothing), standard (prove the core; the default), "
                         "full (every check for the stage, slow ones included)")
    ap.add_argument("--upgrade", action="store_true", help="move an existing baseline to --level, adding only missing rows")
    a = ap.parse_args()
    repo = Path(a.repo).resolve()
    target = repo / "BASELINE.md"
    if a.upgrade:
        if not target.exists() or not a.level:
            print("--upgrade needs an existing BASELINE.md and --level")
            sys.exit(1)
        text, added = upgrade(repo, a.level)
        if a.print:
            print(text)
        else:
            target.write_text(text, encoding="utf-8")
            print(f"{target}: level {a.level}, {len(added)} rows added ({', '.join(added) or 'none'}); existing rows untouched")
        return
    parts = {p.strip() for p in a.parts.split(",") if p.strip()} or None
    feats = None if a.features is None else {f.strip() for f in a.features.split(",") if f.strip()}
    text = draft(repo, a.stage, parts, a.answer, feats, a.core, a.level)
    if a.print:
        print(text)
    elif target.exists():
        print(f"{target} already exists; not overwriting. Use --print to see a fresh draft, or --upgrade --level to move it.")
        sys.exit(1)
    else:
        target.write_text(text, encoding="utf-8")
        print(f"wrote {target} with {text.count('| open |')} open checks (level {text.split('Level: ')[1].split()[0]})")


if __name__ == "__main__":
    main()

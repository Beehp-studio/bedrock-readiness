"""Before any work: what each level would take for this repo. Read-only; changes nothing.

Prints, for light, standard and full: how many checks apply, how many are already proven, how many have a test
named but not yet proven, how many need building, which only a person can do (manual-only checks: a restore drill,
a licence choice, a look at display scaling...), which are slow (sustained runs, load tests, device timings), and a
rough time range for the agent's part. Owner items are listed by name so they can be asked about at the start, not
discovered at the end.

Usage: python plan.py <repo> [--level light|standard|full] [--json]
       python plan.py <repo> --done <level> --minutes N     after a run: record how long it really took
Recorded runs tune later forecasts: once a level has 2 real runs (or all levels together have 3), estimates are scaled
by the median of actual / forecast, so the ranges learn from this machine and these apps.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bedrock_lib as L  # noqa: E402
import detect_stage  # noqa: E402

# Rough minutes of agent work per check, from case studies (a small web app and a small desktop app). Ranges, not
# promises: an app with no tests at all sits at the top, one with good tests near the bottom.
MINUTES = {
    "proven": (0, 0),          # proof record current: nothing to do
    "covered": (1, 3),         # a test is named; write the break and prove it
    "build": (4, 12),          # needs a test (and maybe the protection itself)
    "slow": (12, 25),          # sustained run, load test or device timing, plus reading the result
    "assess": (0.5, 1.5),      # light: read the code and existing tests, note what's there
}
PROOF_RUN_SECONDS = 15         # one check's 4-5 proof runs, typical; replaced by the app's own timings when known


def _last_seconds(app):
    try:
        out = json.loads((L.results_dir(app) / "mutate-latest.json").read_text(encoding="utf-8"))
        xs = [r["seconds"] for r in out.get("results", []) if r.get("seconds")]
        return sum(xs) / len(xs) if xs else None
    except (OSError, ValueError, KeyError):
        return None


def _runs_file():
    return L.results_dir("_calibration") / "runs.json"


def load_runs():
    try:
        return json.loads(_runs_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def calibration(level, runs=None):
    """(factor, n) from recorded runs, or (None, n) when there aren't enough yet."""
    runs = load_runs() if runs is None else runs
    def ratio(r):
        lo, hi = r["forecast"]
        mid = (lo + hi) / 2
        return r["minutes"] / mid if mid > 0 else None
    same = [x for x in (ratio(r) for r in runs if r.get("level") == level) if x]
    pool = same if len(same) >= 2 else [x for x in (ratio(r) for r in runs) if x]
    if len(same) < 2 and len(pool) < 3:
        return None, len(same)
    pool.sort()
    m = len(pool) // 2
    med = pool[m] if len(pool) % 2 else (pool[m - 1] + pool[m]) / 2
    return max(0.5, min(2.5, med)), len(pool)


def record_run(repo: Path, level: str, minutes: float):
    p = plan(repo)
    raw = p["levels"][level]["raw_minutes"]
    runs = load_runs()
    runs.append({"app": p["app"], "level": level, "minutes": minutes, "forecast": list(raw),
                 "date": L.today().isoformat(), "bedrock": L.BEDROCK_VERSION})
    L.write_json(_runs_file(), runs)
    return runs[-1]


def plan(repo: Path):
    det = detect_stage.detect(repo)
    b = L.load_baseline(repo)
    stage = b["stage"] if b else det["stage"]
    parts = b["parts"] if b else (set(det["parts"]) or {"any"})
    feats = b["features"] if b else set(det["features"])
    _, checks = L.load_checklist()
    rows = {r["id"]: r for r in (b["rows"] if b else [])}
    proofs = L.load_proofs(repo) if b else {}
    per_check = _last_seconds(b["app"]) if b else None
    run_s = per_check or PROOF_RUN_SECONDS
    out = {"app": b["app"] if b else repo.name, "stage": stage, "parts": sorted(parts), "features": sorted(feats),
           "current_level": b["level"] if b else None, "detected_why": det["why"][:4], "risks": det.get("risks", []), "has_baseline": bool(b),
           "undetected_features": sorted(set(L.FEATURES) - set(feats)), "levels": {}}
    for level in L.LEVELS:
        core_only, _ = L.level_scope(level)
        ids = L.required_ids(checks, stage, parts, feats, core_only=core_only)
        groups = {"proven": [], "covered": [], "build": [], "owner": [], "slow": [], "n/a": []}
        for cid in ids:
            c, r = checks[cid], rows.get(cid)
            if r and r["status"] in ("n/a", "accepted-risk"):
                groups["n/a"].append(cid)
                continue
            rec = proofs.get(L.proof_key(r)) if r else None
            if r and r["status"] == "pass" and (r["proof"] not in L.RUNNABLE or (rec and rec.get("result") == "proven")):
                groups["proven"].append(cid)
            elif c["proof"] <= {"manual"}:
                groups["owner"].append(cid)
            elif c.get("slow"):
                groups["slow"].append(cid)
            elif r and L.command_of(r["evidence"]):
                groups["covered"].append(cid)
            else:
                groups["build"].append(cid)
        if level == "light":
            todo = len(ids) - len(groups["proven"]) - len(groups["n/a"])
            lo, hi = todo * MINUTES["assess"][0], todo * MINUTES["assess"][1]
        else:
            lo = hi = 0
            for g in ("covered", "build", "slow"):
                lo += len(groups[g]) * MINUTES[g][0]
                hi += len(groups[g]) * MINUTES[g][1]
            proving = len(groups["covered"]) + len(groups["build"]) + len(groups["slow"])
            lo += proving * run_s / 60
            hi += proving * run_s / 60 * 2
        raw = (round(lo), round(hi))
        factor, n_runs = calibration(level)
        if factor:
            lo, hi = lo * factor, hi * factor
        out["levels"][level] = {"checks": len(ids), "groups": groups, "minutes": (round(lo), round(hi)), "raw_minutes": raw,
                                "calibrated_from": n_runs if factor else 0, "factor": round(factor, 2) if factor else None,
                                "proof_run_seconds_each": round(run_s, 1), "timed_from_this_app": bool(per_check)}
    return out


def show(p, only=None):
    print(f"{p['app']}: stage {p['stage']}, parts {', '.join(p['parts'])}, features {', '.join(p['features']) or 'none'}"
          + (f", currently level {p['current_level']}" if p["current_level"] else ", no BASELINE.md yet"))
    print(f"  detected: {'; '.join(p['detected_why'])}")
    for r in p["risks"]:
        print(f"  ! {r}")
    if p["undetected_features"]:
        print(f"  not detected (confirm with the owner; e.g. handled in another repo or service): {', '.join(p['undetected_features'])}")
    for level, v in p["levels"].items():
        if only and level != only:
            continue
        g = v["groups"]
        rec = " (recommended)" if level == L.DEFAULT_LEVEL else ""
        print(f"\n  {level}{rec}: {v['checks']} checks, about {v['minutes'][0]}-{v['minutes'][1]} min of agent work")
        if level == "light":
            print("    reads the code and existing tests, changes nothing, proves nothing; can't pass a gate")
        if p["has_baseline"]:
            print(f"    already proven {len(g['proven'])}, test named {len(g['covered'])}, to build {len(g['build'])}, "
                  f"a person {len(g['owner'])}, slow {len(g['slow'])}, n/a {len(g['n/a'])}  (= {v['checks']})")
        else:
            print(f"    not assessed yet {len(g['build']) + len(g['covered'])} (the light check finds which already have "
                  f"tests), a person {len(g['owner'])}, slow {len(g['slow'])}  (= {v['checks']})")
        if g["owner"]:
            print(f"    a person checks or signs off ({len(g['owner'])}; the agent can prepare most): {', '.join(g['owner'])}"
                  "  <- raise these at the start")
        if g["slow"] and level != "light":
            print(f"    slow: {', '.join(g['slow'])}")
    t = next(iter(p["levels"].values()))
    print(f"\n  proof runs: about {t['proof_run_seconds_each']}s per check "
          f"({'from this app' if t['timed_from_this_app'] else 'a typical figure; real timings replace it after the first run'})")
    cal = [f"{k} from {v['calibrated_from']} runs" for k, v in p["levels"].items() if v["calibrated_from"]]
    if cal:
        print(f"  times tuned by real runs on this machine ({', '.join(cal)}); real bugs found along the way add time")
    else:
        print("  times are rough ranges from case studies until 2 real runs are recorded (plan.py <repo> --done <level> "
              "--minutes N); real bugs found along the way add time (and are the point)")


def main():
    L.utf8_stdout()
    ap = argparse.ArgumentParser()
    ap.add_argument("repo")
    ap.add_argument("--level", choices=L.LEVELS)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--done", choices=L.LEVELS, help="record a finished run at this level (with --minutes)")
    ap.add_argument("--minutes", type=float, help="how long the run really took, start to final record")
    a = ap.parse_args()
    if a.done:
        if not a.minutes or a.minutes <= 0:
            ap.error("--done needs --minutes N")
        r = record_run(Path(a.repo).resolve(), a.done, a.minutes)
        print(f"recorded: {r['app']} {r['level']} took {r['minutes']:g} min (forecast {r['forecast'][0]}-{r['forecast'][1]})")
        return
    p = plan(Path(a.repo).resolve())
    if a.json:
        print(json.dumps(p, indent=2, default=list))
    else:
        show(p, a.level)


if __name__ == "__main__":
    main()

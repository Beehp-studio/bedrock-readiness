"""The checklist's floor: what every check demanded at the last release, so a later edit can't quietly ask for less.

Usage: python tests/checklist_floor.py           compare references/checklist.md with tests/fixtures/checklist-floor.json
       python tests/checklist_floor.py --write   add new checks to the floor (refused while anything is weaker)

A check is weaker than its floor when:
- its ID is gone and isn't in the Retired table (retire it with a reason, never delete it);
- its stage went up (it starts applying later);
- it lost a part (it applies to fewer kinds of app);
- it gained its first feature tag, or lost one of several (it applies to fewer apps);
- manual or policy joined the proof it accepts, or it lost every runnable proof it had (a person's word where a
  machine's used to be needed);
- it left the core checks or the owner's checks;
- its wording changed with no newer line in the Revised table (a reworded row may ask for less; the Revised line is
  where a reviewer reads that it asks for more), or its Revised line went away.
bedrock's own tests run the comparison, so a pull request that weakens a check fails until the floor file is edited by
hand, where a reviewer sees it. Tightening is always allowed; record it in the Revised table. What the floor can't
judge is whether new wording really is stricter: that is the reviewer's read of the Revised line.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
import bedrock_lib as L  # noqa: E402

FLOOR = HERE / "fixtures" / "checklist-floor.json"


def retired_ids(text: str) -> set:
    """IDs in the Retired table (the one whose second column is 'Retired in')."""
    return {r["id"].strip("` ") for r in L._table_rows(text, "id") if "retired in" in r and r.get("id")}


def snapshot(path: Path = L.CHECKLIST) -> dict:
    version, checks = L.load_checklist(path)
    return {"version": version, "retired": sorted(retired_ids(path.read_text(encoding="utf-8"))),
            "checks": {cid: {"stage": c["stage"], "parts": sorted(c["parts"]), "features": sorted(c["features"]),
                             "proof": sorted(c["proof"]), "core": c["core"], "owner": c.get("owner", False),
                             "revised": c.get("revised", ""),
                             "text": hashlib.sha256(re.sub(r"\s+", " ", c["check"]).strip().encode("utf-8")).hexdigest()[:12]}
                       for cid, c in sorted(checks.items())}}


def weaker(floor: dict, now: dict) -> list:
    """Every way the checklist asks for less than the floor did."""
    out = []
    for cid, f in floor["checks"].items():
        n = now["checks"].get(cid)
        if n is None:
            if cid not in now["retired"]:
                out.append(f"{cid}: gone from the checklist without a row in the Retired table")
            continue
        if n["stage"] > f["stage"]:
            out.append(f"{cid}: stage raised from {f['stage']} to {n['stage']}")
        lost = set(f["parts"]) - set(n["parts"])
        if lost and "any" not in n["parts"]:
            out.append(f"{cid}: no longer applies to {', '.join(sorted(lost))}")
        ff, nf = set(f["features"]), set(n["features"])
        if nf and not ff:
            out.append(f"{cid}: now limited to apps with {', '.join(sorted(nf))}")
        elif nf and ff - nf:
            out.append(f"{cid}: no longer applies to apps with {', '.join(sorted(ff - nf))}")
        for soft in ("manual", "policy"):
            if soft in n["proof"] and soft not in f["proof"]:
                out.append(f"{cid}: now accepts {soft} proof")
        if set(f["proof"]) & L.RUNNABLE and not set(n["proof"]) & L.RUNNABLE:
            out.append(f"{cid}: no runnable proof accepted any more")
        if f["core"] and not n["core"]:
            out.append(f"{cid}: dropped from the core checks")
        if f.get("owner") and not n.get("owner"):
            out.append(f"{cid}: dropped from the owner's checks")
        newer = max(L.ver_key(f.get("revised", "")), L.ver_key(floor["version"]))
        if f.get("text") and n.get("text") != f["text"] and not L.ver_key(n.get("revised", "")) > newer:
            out.append(f"{cid}: reworded with no newer line in the Revised table")
        if L.ver_key(n.get("revised", "")) < L.ver_key(f.get("revised", "")):
            out.append(f"{cid}: its line left the Revised table")
    for cid in floor.get("retired", []):
        if cid in now["checks"]:
            out.append(f"{cid}: a retired ID is in use again (never reuse an ID)")
        elif cid not in now["retired"]:
            out.append(f"{cid}: its row left the Retired table")
    return out


def missing_from_floor(floor: dict, now: dict) -> list:
    return sorted(set(now["checks"]) - set(floor["checks"]))


def dumps(snap: dict) -> str:
    """One check per line, so a diff of the floor reads check by check."""
    return json.dumps(snap, separators=(",", ":"), sort_keys=True).replace('},"', '},\n"') + "\n"


def main():
    now = snapshot()
    floor = json.loads(FLOOR.read_text(encoding="utf-8")) if FLOOR.exists() else {"version": "0", "retired": [], "checks": {}}
    bad = weaker(floor, now)
    for b in bad:
        print("WEAKER  " + b)
    new = missing_from_floor(floor, now)
    if "--write" in sys.argv:
        if bad:
            print("not written: fix the above, or retire the check with a reason in CHANGELOG.md")
            sys.exit(1)
        FLOOR.parent.mkdir(parents=True, exist_ok=True)
        FLOOR.write_text(dumps(now), encoding="utf-8", newline="\n")
        print(f"floor written: checklist {now['version']}, {len(now['checks'])} checks ({len(new)} new)")
        return
    if new:
        print(f"not in the floor yet ({len(new)}): {', '.join(new)}. Run: python tests/checklist_floor.py --write")
    print(f"checklist {now['version']}: {len(now['checks'])} checks, floor {floor['version']}: {len(floor['checks'])}, {len(bad)} weaker")
    sys.exit(1 if bad or new else 0)


if __name__ == "__main__":
    main()

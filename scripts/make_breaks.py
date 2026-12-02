"""Write (or remake) Break patches from text recipes, so they never go stale when code moves.

Recipes live in .bedrock/breaks.json, one entry per check:

    {"SEC-5": {"file": "src/limits.py", "find": "LIMIT = 3", "replace": "LIMIT = 1000000"},
     "INP-1": {"edits": [{"file": "a.js", "find": "...", "replace": "..."}, {"file": "b.js", "find": "...", "replace": "..."}]}}

Each `find` must appear exactly once in its file (add surrounding text until it does). For each check, this script
makes the edit in the working tree, saves `git diff` as .bedrock/breaks/<ID>.patch, and undoes the edit with
`git apply -R` (so it never discards anything else). Files with uncommitted changes are skipped. Then commit the
patches and run mutate_check.py --record.

Line endings: a file keeps its own, line by line (LF, CRLF or a mix). Write `\\n` in a recipe; it matches either
ending in the file, and the lines a `replace` adds end the way the lines around them do. The patch is saved byte for
byte as git wrote it, and .bedrock/breaks/.gitattributes tells git never to convert it, so `git apply` takes it as it
is, with no whitespace ignored.

A break that plants a secret (SEC-1, SEC-16) never writes one out. Put {{bedrock-fake:<kind>}} in `replace`:

    {"SEC-1": {"file": "src/config.js", "find": "const KEY = env.KEY;", "replace": "const KEY = \\"{{bedrock-fake:stripe}}\\";"}}

The recipe and the patch keep those words, so the repo's own secret scan has nothing to find in them. mutate_check
writes the made-up key in its place only inside the throwaway copy, where the app's scanner has to catch it. Each kind
is one fixed value shaped like a live key that no provider ever issued, and scan_leaks.py knows them all, so one that
ends up in a transcript is never counted as a leak. `--fakes` lists the kinds.

A patch is out of date when its edit moved or changed. A change somewhere else in the file doesn't make it so: git's
`index <hash>..<hash>` line, which names the whole file's contents, is left out of the comparison, and a patch that
is still right is not rewritten, so its proof record stands.

Usage: python make_breaks.py <repo> [--ids SEC-5,INP-1] [--check] | --fakes
  --check  only report which patches are missing or out of date; writes nothing (exit 1 if any)
  --fakes  list the kinds of made-up key a recipe can ask for
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bedrock_lib as L  # noqa: E402
import scan_leaks  # noqa: E402

RECIPES = ".bedrock/breaks.json"
KEEP_BYTES = ".bedrock/breaks/.gitattributes"
_NL = re.compile(r"\r?\n")
_INDEX_LINE = re.compile(rb"index [0-9a-f]+\.\.[0-9a-f]+(?: [0-7]+)?\r?\n")


def git(repo, *a, data=None):
    return subprocess.run(["git", "-C", str(repo), *a], input=data, capture_output=True)


def edits_of(recipe):
    return recipe.get("edits") or [{k: recipe[k] for k in ("file", "find", "replace")}]


def edit_text(text: str, find: str, replace: str):
    """One find-and-replace that keeps the file's own line endings. Returns (new text, how many times `find` was
    there); the text is None unless it was there exactly once. A line break in `find` matches LF or CRLF, and each
    line break in `replace` is written as the ending used where the edit lands."""
    rx = re.compile(r"\r?\n".join(re.escape(part) for part in _NL.split(find)))
    hits = list(rx.finditer(text))
    if len(hits) != 1:
        return None, len(hits)
    m = hits[0]
    here = _NL.search(m[0]) or _NL.search(text, m.end())   # inside the edit, else the end of its own line
    if here:
        nl = here[0]
    else:                                                  # the file's last line, with no ending: the one before it
        before = _NL.findall(text[:m.start()])
        nl = before[-1] if before else "\n"
    return text[:m.start()] + nl.join(_NL.split(replace)) + text[m.end():], 1


def without_index_lines(patch: bytes) -> bytes:
    """The patch without git's `index <hash>..<hash>` header lines. They name the whole file's contents, so they change
    whenever anything in the file does, though the edit is the same edit."""
    out, header = [], False
    for line in re.split(rb"(?<=\n)", patch):
        if line.startswith(b"diff --git "):
            header = True
        elif line.startswith(b"@@"):
            header = False
        if header and _INDEX_LINE.fullmatch(line):
            continue
        out.append(line)
    return b"".join(out)


def same_patch(old: bytes, new: bytes) -> bool:
    """True when the saved patch makes the same edit at the same place. A patch with no CRLF line in it may have been
    checked out with CRLF by git on Windows: that is the same patch."""
    old, new = without_index_lines(old), without_index_lines(new)
    return old == new or (b"\r" not in new and old.replace(b"\r\n", b"\n") == new)


def recipe_problem(edits) -> str:
    """Why a recipe can't be used as written, or ''."""
    for e in edits:
        kinds = scan_leaks.key_shapes(e["replace"])
        if kinds:
            return (f"its replace holds a value shaped like a live key ({', '.join(kinds)}) written out in full, which "
                    "the repo's own secret scan would find in the recipe and the patch; write {{bedrock-fake:<kind>}} "
                    "there instead (make_breaks.py --fakes lists the kinds)")
        unknown = sorted({k for k in scan_leaks.FAKE_TOKEN.findall(e["replace"]) if k not in scan_leaks.made_up_kinds()})
        if unknown:
            return f"no made-up key of kind '{unknown[0]}'; the kinds are: {', '.join(scan_leaks.made_up_kinds())}"
    return ""


def make_one(repo: Path, cid: str, recipe: dict):
    """Returns (patch_bytes, None) or (None, why_not)."""
    edits = edits_of(recipe)
    why = recipe_problem(edits)
    if why:
        return None, why
    files = sorted({e["file"] for e in edits})
    for f in files:
        if not (repo / f).is_file():
            return None, f"{f} doesn't exist"
        if git(repo, "ls-files", "--error-unmatch", "--", f).returncode != 0:
            return None, f"{f} isn't committed yet; commit it first (a break is a diff against committed code)"
        if git(repo, "diff", "--quiet", "HEAD", "--", f).returncode != 0:
            return None, f"{f} has uncommitted changes; commit or stash them first"
    originals = {f: (repo / f).read_bytes() for f in files}
    try:
        texts = {f: b.decode("utf-8") for f, b in originals.items()}
    except UnicodeDecodeError as e:
        return None, f"a file in this recipe isn't UTF-8 text ({e.reason} at byte {e.start}); a break is a text edit"
    for e in edits:
        new, n = edit_text(texts[e["file"]], e["find"], e["replace"])
        if new is None:
            return None, f"'{e['find'][:60]}' appears {n} times in {e['file']}; it must appear exactly once"
        texts[e["file"]] = new
    patch = b""
    try:
        for f, s in texts.items():
            (repo / f).write_bytes(s.encode("utf-8"))  # bytes in, bytes out: every line keeps the ending it had
        patch = git(repo, "diff", "--no-color", "--", *files).stdout
    finally:
        undone = bool(patch) and git(repo, "apply", "-R", "-", data=patch).returncode == 0
        if not undone or any((repo / f).read_bytes() != b for f, b in originals.items()):
            for f, b in originals.items():  # never leave the break in the working tree
                (repo / f).write_bytes(b)
    if not patch:
        return None, "the edit changed nothing"
    if not undone:
        return None, "git couldn't take its own diff back out of the file; nothing was written (the file is as it was)"
    return patch, None  # byte for byte as git wrote it: a CRLF line stays a CRLF line


def main():
    L.utf8_stdout()
    ap = argparse.ArgumentParser()
    ap.add_argument("repo", nargs="?")
    ap.add_argument("--ids", default="")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--fakes", action="store_true")
    a = ap.parse_args()
    if a.fakes:
        print("Made-up keys a recipe's `replace` can ask for, written {{bedrock-fake:<kind>}}:")
        for k in scan_leaks.made_up_kinds():
            print(f"  {k:<15} {len(scan_leaks.made_up(k))} characters")
        print("Each is one fixed value, shaped like a live key, that no provider issued. It is written out only inside "
              "the throwaway copy.")
        return
    if not a.repo:
        ap.error("repo is required")
    repo = Path(a.repo).resolve()
    src = repo / RECIPES
    if not src.is_file():
        print(f"no {RECIPES}; see the docstring of this script for the format")
        sys.exit(2)
    recipes = json.loads(src.read_text(encoding="utf-8"))
    ids = {i.strip() for i in a.ids.split(",") if i.strip()} or set(recipes)
    bad = wrote = 0
    for cid in sorted(ids):
        if cid not in recipes:
            print(f"  {cid:<10} no recipe")
            bad += 1
            continue
        patch, why = make_one(repo, cid, recipes[cid])
        target = repo / ".bedrock" / "breaks" / f"{cid}.patch"
        if why:
            print(f"  {cid:<10} skipped: {why}")
            bad += 1
            continue
        old = target.read_bytes() if target.is_file() else None
        if old is not None and same_patch(old, patch):
            print(f"  {cid:<10} up to date")
            continue
        if a.check:
            print(f"  {cid:<10} {'missing' if old is None else 'out of date (the code moved, or its line endings did)'}")
            bad += 1
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(patch)
        wrote += 1
        print(f"  {cid:<10} {'written' if old is None else 'remade'}: {target.relative_to(repo).as_posix()}")
    keep = repo / KEEP_BYTES
    if wrote and not keep.is_file():
        keep.write_bytes(b"# A break patch is applied byte for byte: git must never convert its line endings.\n*.patch -text\n")
        print(f"  wrote {KEEP_BYTES} (git keeps the patches byte for byte); commit it with them")
    if not a.check:
        print("next: commit the patches, then mutate_check.py --record")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()

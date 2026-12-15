#!/usr/bin/env python3
"""Export the public source copy (github.com/yakubmurcek/rwby-lab-source): the code, without the show itself.

The author's working repository stays private because its files and history hold the full script (data/), its
timestamps and the untrimmed page data. The public copy is a fresh history built from an allowlist, so a new
private file stays out unless it is added to INCLUDE on purpose:

- code, config, tests, docs (with the README screenshots) and LICENSE from the last commit (`git archive HEAD`,
  so uncommitted edits never ship);
- web/data/*.json as the public site ships them (dist/data, trimmed by publish.py), never web/data/lines.json;
- no data/ folder, no CLAUDE.md (notes for the author's own setup), no CI or git hooks (they need data/).

Refuses to push if the export quotes more lines than the public site, or holds a personal or machine trace.
Run: `uv run python scripts/mirror.py` (dry run into .mirror/), `--push` to publish. npm run deploy runs it.
Roll back: push the previous commit of the public repo, or make that repo private.
"""

from __future__ import annotations

import argparse
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST, OUT = ROOT / "dist", ROOT / ".mirror"
REMOTE = "https://github.com/yakubmurcek/rwby-lab-source.git"
AUTHOR = "Jakub Murcek <22400595+yakubmurcek@users.noreply.github.com>"
INCLUDE = (
    ".editorconfig",
    ".env.example",
    ".gitignore",
    ".nvmrc",
    ".python-version",
    "LICENSE",
    "README.md",
    "docs/",
    "biome.jsonc",
    "package.json",
    "package-lock.json",
    "pyproject.toml",
    "uv.lock",
    "wrangler.jsonc",
    "server.py",
    "pipeline/",
    "public/",
    "scripts/",
    "tests/",
    "web/",
)
PUBLIC_DATA = ("bonds.json", "voices.json", "quiz.json", "story.json")  # taken from dist/, as the site serves them
# Machine paths, tailnet addresses and the committer's own email (read live, so this file names nobody).
GENERIC_TRACES = r"/(?:root|opt|srv|mnt|media)/|/home/\w|\.ts\.net|\b100\.\d+\.\d+\.\d+|ssh \w+ /"
MIN_SCAN_CHARS = 20  # as in publish.py: shorter lines turn up inside other text by chance


def run(*args: str, cwd: Path = ROOT) -> str:
    result = subprocess.run(args, cwd=cwd, check=False, capture_output=True, text=True)
    if result.returncode:
        sys.exit(f"mirror: {' '.join(args)} failed\n{result.stdout}{result.stderr}")
    return result.stdout


def included(name: str) -> bool:
    if name.startswith("web/data/"):
        return False  # added from dist/ below
    return any(name == path or (path.endswith("/") and name.startswith(path)) for path in INCLUDE)


def export(tree: Path) -> None:
    """Fill `tree` with the allowlisted files of HEAD plus the public page data; keep its .git."""
    for child in tree.iterdir():
        if child.name != ".git":
            shutil.rmtree(child) if child.is_dir() else child.unlink()
    archive = subprocess.run(["git", "archive", "HEAD"], cwd=ROOT, check=True, capture_output=True).stdout
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        members = [m for m in tar.getmembers() if m.isfile() and included(m.name)]
        tar.extractall(tree, members=members, filter="data")
    (tree / "web/data").mkdir(parents=True, exist_ok=True)
    for name in PUBLIC_DATA:
        shutil.copy2(DIST / "data" / name, tree / "web/data" / name)


def committer_email() -> str:
    """The git email of whoever runs the export; empty where none is set (CI)."""
    result = subprocess.run(["git", "config", "user.email"], cwd=ROOT, check=False, capture_output=True, text=True)
    return result.stdout.strip()


def traces() -> re.Pattern[str]:
    email = committer_email()
    personal = [re.escape(email), re.escape(email.split("@")[0])] if email else []
    return re.compile("|".join([GENERIC_TRACES, *personal]), re.IGNORECASE)


def leaks(tree: Path) -> list[str]:
    pattern = traces()
    files = [p for p in tree.rglob("*") if p.is_file() and ".git" not in p.relative_to(tree).parts]
    texts = {p: p.read_text(errors="ignore") for p in files}
    found = [f"{p.relative_to(tree)}: {m.group()}" for p, t in texts.items() for m in [pattern.search(t)] if m]
    found += [str(p.relative_to(tree)) for p in files if p.name in ("lines.json", "times.json", "wiki.json")]
    lines = [ln["text"] for ln in json.loads((ROOT / "data/lines.json").read_text())]
    blob = "\n".join(texts.values())
    quoted = {s for s in lines if len(s) >= MIN_SCAN_CHARS and s in blob}
    site = "\n".join(p.read_text(errors="ignore") for p in DIST.rglob("*") if p.is_file())
    extra = sorted(s for s in quoted if s not in site)
    found += [f"quotes a line the public site does not: {s[:60]}" for s in extra[:5]]
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--push", action="store_true", help="commit and push to the public repo")
    push = parser.parse_args().push
    if not committer_email():
        sys.exit("mirror: refused, set git user.email: the leak guard looks for it in the export")
    run("uv", "run", "python", "scripts/publish.py")  # dist/ is the yardstick for what may be quoted
    if OUT.exists():
        shutil.rmtree(OUT)
    run("git", "clone", "--quiet", REMOTE, str(OUT))
    export(OUT)
    found = leaks(OUT)
    if found:
        sys.exit("mirror: refused, the export holds private material:\n  " + "\n  ".join(found))
    run("git", "add", "--all", cwd=OUT)
    if not run("git", "status", "--porcelain", cwd=OUT).strip():
        print("mirror: public source copy already up to date")
        return
    subject = run("git", "log", "-1", "--format=%s").strip()
    if traces().search(subject):  # the subject goes public too, and leaks() only scans files
        sys.exit(f"mirror: refused, the commit subject holds private material: {subject}")
    name, email = AUTHOR[:-1].split(" <")
    ident = ("-c", f"user.name={name}", "-c", f"user.email={email}")
    run("git", *ident, "commit", "--quiet", f"--author={AUTHOR}", "-m", subject, cwd=OUT)
    if push:
        run("git", "push", "--quiet", "origin", "HEAD:main", cwd=OUT)
        print(f"mirror: pushed to {REMOTE.removesuffix('.git')}")
    else:
        print(f"mirror: dry run, export committed in {OUT} only (add --push to publish)")


if __name__ == "__main__":
    main()

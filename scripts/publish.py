#!/usr/bin/env python3
"""Build the public edition in dist/: the same page, without anything that carries the show itself.

- Leaves out data/lines.json (the full script) and js/private.js (clip player, full-line search). dist/ is static,
  so there is no /clip endpoint, and edition.json switches both features off.
- Drops timestamps (they only serve clips) and keeps 2 example exchanges for the 40 busiest pairs.
- Adds the public-only files in public/ (headers, robots.txt, sitemap, 404 page).
- Pre-renders the Story view into index.html (scripts/prerender.mjs), so crawlers, link previews and the first
  paint get real content.
- Refuses to finish if anything private slipped through or too many full lines are quoted.

Run: npm run publish
"""

from __future__ import annotations

import html
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
WEB, PUBLIC, DIST = ROOT / "web", ROOT / "public", ROOT / "dist"
PRIVATE_FILES = ("lines.json", "private.js")  # the full script, and the clip player + full-line search
PRIVATE_TRACES = ("tailnet", "clip?", "lines.json", "timeline/", 'ai/"')
KEEP_PAIRS, KEEP_EXAMPLES = 40, 2
MAX_QUOTED_SHARE = 0.06  # the public edition may quote at most this share of all lines in full
MIN_SCAN_CHARS = 20  # shorter lines ("Yes?") turn up inside other text by chance, so the full scan skips them


def read(path: Path) -> Any:
    return json.loads(path.read_text())


def write(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False))


def tracked(folder: Path) -> list[Path]:
    """Files git tracks under `folder`: untracked files (a stray local copy, a scratch export) never ship."""
    result = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files", "-z", "--", str(folder.relative_to(ROOT))],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        sys.exit(f"publish: git ls-files failed\n{result.stderr}")
    return [ROOT / name for name in result.stdout.split("\0") if name]


def copy_site() -> None:
    if DIST.exists():
        shutil.rmtree(DIST)
    for folder in (WEB, PUBLIC):
        for source in tracked(folder):
            if source.name in PRIVATE_FILES:
                continue
            target = DIST / source.relative_to(folder)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
    write(DIST / "edition.json", {"clips": False, "search": False})


def trim_data() -> None:
    bonds = read(WEB / "data/bonds.json")
    for k, pair in enumerate(bonds["pairs"]):
        keep = pair["ex"][:KEEP_EXAMPLES] if k < KEEP_PAIRS else []
        pair["ex"] = [{**x, "t": None, "i": None} for x in keep]
    write(DIST / "data/bonds.json", bonds)

    voices = read(WEB / "data/voices.json")
    for voice in voices["voices"]:
        for quote in voice["quotes"]:
            quote["t"] = None
    write(DIST / "data/voices.json", voices)

    quiz = read(WEB / "data/quiz.json")
    quiz["rows"] = [[*row[:5], None] for row in quiz["rows"]]
    write(DIST / "data/quiz.json", quiz)


def prerender() -> None:
    result = subprocess.run(
        ["node", str(ROOT / "scripts/prerender.mjs"), str(DIST)], check=False, capture_output=True, text=True
    )
    if result.returncode:
        sys.exit(f"publish: prerender failed\n{result.stdout}{result.stderr}")


def strings_in(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        return [s for item in value for s in strings_in(item)]
    return []


def public_text() -> str:
    """Every string a visitor can get from dist/: JSON values and the text of the HTML and JS files."""
    parts: list[str] = []
    for path in sorted(DIST.rglob("*")):
        if path.suffix == ".json":
            parts += strings_in(read(path))
        elif path.suffix in {".html", ".js", ".txt", ".xml"}:
            parts.append(html.unescape(path.read_text()))
    return "\n".join(parts)


def quoted_lines() -> set[str]:
    """Every full line dist/ quotes: the fields known to hold lines, plus a scan of all of dist/ for the rest."""
    quoted: set[str] = set()
    for voice in read(DIST / "data/voices.json")["voices"]:
        quoted.update(q["text"] for q in voice["quotes"])
        quoted.add(voice["first"]["text"])
    for pair in read(DIST / "data/bonds.json")["pairs"]:
        for x in pair["ex"]:
            quoted.update((x["a"][1], x["b"][1]))
    quoted.update(row[4] for row in read(DIST / "data/quiz.json")["rows"])
    text = public_text()
    quoted.update(
        ln["text"] for ln in read(ROOT / "data/lines.json") if len(ln["text"]) >= MIN_SCAN_CHARS and ln["text"] in text
    )
    return quoted


def private_traces() -> list[str]:
    found = [str(p.relative_to(DIST)) for p in DIST.rglob("*") if p.name in PRIVATE_FILES]
    for path in DIST.rglob("*"):
        if path.suffix in {".js", ".html", ".json"} and path.parent.name != "data":
            text = path.read_text()
            found += [f"{path.relative_to(DIST)}: {w}" for w in PRIVATE_TRACES if w in text]
    if read(DIST / "edition.json") != {"clips": False, "search": False}:
        found.append("edition.json enables private features")
    return found


def main() -> None:
    copy_site()
    trim_data()
    prerender()
    total = read(DIST / "data/story.json")["totals"]["lines"]
    quoted = quoted_lines()
    traces = private_traces()
    if traces:
        sys.exit(f"publish: refused, private traces in dist/: {traces}")
    if len(quoted) > MAX_QUOTED_SHARE * total:
        sys.exit(f"publish: refused, {len(quoted)} quoted lines is over {MAX_QUOTED_SHARE:.0%} of {total}")
    size = sum(p.stat().st_size for p in DIST.rglob("*") if p.is_file())
    print(f"dist/ ready: {len(quoted)} quoted lines ({len(quoted) / total:.1%} of {total}), {size / 1024:.0f} KB")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Fetch every episode's RWBY Wiki transcript (wikitext) in batches of 50; cache to data/raw/wiki.json.

Usage: fetch_wiki.py EPISODES_TSV
EPISODES_TSV has one row per episode: volume, episode, episode title, wiki page name (tab-separated), for example
"1<TAB>1<TAB>Ruby Rose<TAB>Ruby Rose (Episode)". The transcript is read from "<wiki page name>/Transcript".
Stops with an error if a page is missing or cannot be matched back to its episode, so the cache is never partial.
"""

import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API = "https://rwby.fandom.com/api.php?"
BATCH = 50  # the MediaWiki API's limit of titles per query


def read_episodes(path: Path) -> dict[str, tuple[int, int, str]]:
    """Transcript page title -> (volume, episode, episode title)."""
    rows = [row.rstrip("\n").split("\t") for row in path.read_text().splitlines() if row.strip()]
    return {f"{page}/Transcript": (int(v), int(e), title) for v, e, title, page in rows}


def query(titles: list[str]) -> dict:
    params = {
        "action": "query",
        "prop": "revisions",
        "rvprop": "content",
        "rvslots": "main",
        "titles": "|".join(titles),
        "format": "json",
        "formatversion": "2",
        "redirects": "1",
    }
    req = urllib.request.Request(API + urllib.parse.urlencode(params), headers={"User-Agent": "rwby-voice-lab"})
    with urllib.request.urlopen(req, timeout=60) as response:
        return json.load(response)["query"]


def requested_title(result: dict, title: str) -> str:
    """Walk the API's redirect and normalisation maps back from a returned page title to the title we asked for."""
    back = {r["to"]: r["from"] for r in result.get("redirects", [])}
    back |= {n["to"]: n["from"] for n in result.get("normalized", [])}
    while title in back:
        title = back[title]
    return title


def main() -> None:
    if len(sys.argv) != 2:  # noqa: PLR2004 (one argument)
        sys.exit(__doc__)
    episodes = read_episodes(Path(sys.argv[1]))
    names = list(episodes)
    out = {}
    for i in range(0, len(names), BATCH):
        result = query(names[i : i + BATCH])
        for page in result["pages"]:
            asked = requested_title(result, page["title"])
            if page.get("missing") or asked not in episodes:
                sys.exit(f"fetch_wiki: no transcript for {asked!r} (returned as {page['title']!r})")
            v, e, title = episodes[asked]
            out[f"{v}-{e}"] = {
                "vol": v,
                "ep": e,
                "title": title,
                "page": page["title"],
                "text": page["revisions"][0]["slots"]["main"]["content"],
            }
        time.sleep(2)  # be gentle with the wiki
    (ROOT / "data/raw").mkdir(parents=True, exist_ok=True)
    (ROOT / "data/raw/wiki.json").write_text(json.dumps(out))
    print(len(out), "transcripts")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Fetch every episode's RWBY Wiki transcript (wikitext) in batches of 50; cache to data/raw/wiki.json."""

import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
with open(sys.argv[1]) as f:
    eps = [row.rstrip("\n").split("\t") for row in f if row.strip()]
titles = {f"{e[3]}/Transcript": (int(e[0]), int(e[1]), e[2]) for e in eps}
out = {}
names = list(titles)
for i in range(0, len(names), 50):
    q = urllib.parse.urlencode(
        {
            "action": "query",
            "prop": "revisions",
            "rvprop": "content",
            "rvslots": "main",
            "titles": "|".join(names[i : i + 50]),
            "format": "json",
            "formatversion": "2",
            "redirects": "1",
        }
    )
    req = urllib.request.Request("https://rwby.fandom.com/api.php?" + q, headers={"User-Agent": "rwby-lab fan project"})
    d = json.load(urllib.request.urlopen(req, timeout=60))
    redir = {r["to"]: r["from"] for r in d["query"].get("redirects", [])}
    norm = {n["to"]: n["from"] for n in d["query"].get("normalized", [])}
    for p in d["query"]["pages"]:
        t = p["title"]
        orig = norm.get(redir.get(t, t), redir.get(t, t))
        if orig not in titles:
            orig = norm.get(t, t)
        v, e, name = titles.get(orig, (None, None, None))
        if p.get("missing"):
            print("MISSING", t)
            continue
        out[f"{v}-{e}"] = {
            "vol": v,
            "ep": e,
            "title": name,
            "page": t,
            "text": p["revisions"][0]["slots"]["main"]["content"],
        }
    time.sleep(2)
(ROOT / "data/raw/wiki.json").write_text(json.dumps(out))
print(len(out), "transcripts")

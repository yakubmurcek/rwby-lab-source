#!/usr/bin/env python3
"""Give every wiki line a start time by aligning its words to the ASR word stream.
Usage: align.py ASR_DIR  -> data/times.json {"v-e": [start_seconds per line index]}, prints match % per episode."""

import collections
import difflib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
asr_dir = Path(sys.argv[1])
lines = json.loads((ROOT / "data/lines.json").read_text())
MIN_BLOCK = 2  # matched runs shorter than this are noise ("the", "oh")
MAX_GUESS_GAP_S = 30  # an unmatched line between matches further apart than this gets no time
LOW_MATCH_PCT = 80  # episodes under this match rate are listed for a look


def norm(word: str) -> str:
    return re.sub(r"[^a-z0-9]", "", word.lower())


by_ep = collections.defaultdict(list)
for ln in lines:
    by_ep[f"{ln['v']}-{ln['e']}"].append(ln)
times, report = {}, []
for ep, ls in sorted(by_ep.items(), key=lambda kv: tuple(map(int, kv[0].split("-")))):
    f = asr_dir / f"{ep}.json"
    if not f.exists():
        continue
    asr = json.loads(f.read_text())["tokens"]
    aw = [norm(t[0]) for t in asr]
    keep = [i for i, w in enumerate(aw) if w]
    aw = [aw[i] for i in keep]
    at = [asr[i][1] / 1000 for i in keep]
    ww, owner = [], []
    for li, ln in enumerate(ls):
        for w in ln["text"].split():
            n = norm(w)
            if n:
                ww.append(n)
                owner.append(li)
    sm = difflib.SequenceMatcher(None, ww, aw, autojunk=False)
    hit = collections.defaultdict(list)
    for a, b, size in sm.get_matching_blocks():
        if size < MIN_BLOCK:
            continue
        for k in range(size):
            hit[owner[a + k]].append((a + k, at[b + k]))
    first_word = {}
    for i, o in enumerate(owner):
        first_word.setdefault(o, i)
    t: list[float | None] = [None] * len(ls)
    for li, hs in hit.items():
        wi, ts = hs[0]
        # back off from the first matched word to the line's first word (~0.3 s per word)
        t[li] = max(0.0, ts - 0.3 * (wi - first_word.get(li, wi)))
    matched = sum(1 for x in t if x is not None)
    # enforce monotonic order, then interpolate the gaps
    last = 0.0
    for i, x in enumerate(t):
        if x is None:
            continue
        if x < last - 5:
            t[i] = None
        else:
            last = x
    known = [(i, x) for i, x in enumerate(t) if x is not None]
    guessed = set(i for i, x in enumerate(t) if x is None)
    for i in range(len(t)):
        if t[i] is None:
            prev = max([k for k in known if k[0] < i], default=(None, 0.0), key=lambda k: k[0])
            nxt = min([k for k in known if k[0] > i], default=(None, None), key=lambda k: k[0])
            if prev[0] is not None and nxt[0] is not None:
                t[i] = prev[1] + (nxt[1] - prev[1]) * (i - prev[0]) / (nxt[0] - prev[0])
            else:
                t[i] = prev[1] if prev[0] is not None else (nxt[1] or 0.0)
    # an unmatched line between matches more than 30 s apart has no trustworthy time: no clip
    for i in guessed:
        p = max((k for k in known if k[0] < i), default=None, key=lambda k: k[0])
        n = min((k for k in known if k[0] > i), default=None, key=lambda k: k[0])
        if p is None or n is None or n[1] - p[1] > MAX_GUESS_GAP_S:
            t[i] = None
    times[ep] = [None if x is None else round(x, 1) for x in t]
    report.append((ep, round(100 * matched / max(1, len(ls)))))
(ROOT / "data/times.json").write_text(json.dumps(times))
print(" ".join(f"{e}:{p}%" for e, p in report))
low = [e for e, p in report if p < LOW_MATCH_PCT]
print("episodes:", len(report), f"below {LOW_MATCH_PCT}%:", low)

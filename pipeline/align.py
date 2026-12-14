#!/usr/bin/env python3
"""Give every wiki line a start time by aligning its words to the ASR word stream.
Usage: align.py ASR_DIR  -> data/times.json {"v-e": [start_seconds per line index]}, prints match % per episode."""

from __future__ import annotations

import collections
import difflib
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
MIN_BLOCK = 2  # matched runs shorter than this are noise ("the", "oh")
MAX_GUESS_GAP_S = 30  # an unmatched line between matches further apart than this gets no time
MAX_BACKSTEP_S = 5  # a match this far before the previous line's time is out of order: dropped
SECONDS_PER_WORD = 0.3  # backing off from a line's first matched word to its first word
LOW_MATCH_PCT = 80  # episodes under this match rate are listed for a look


def norm(word: str) -> str:
    return re.sub(r"[^a-z0-9]", "", word.lower())


def match_lines(lines: list[dict[str, Any]], asr: list[list[Any]]) -> list[float | None]:
    """Each line's start from the first of its words found in a run of at least MIN_BLOCK recognised words."""
    spoken = [norm(t[0]) for t in asr]
    keep = [i for i, w in enumerate(spoken) if w]
    heard = [spoken[i] for i in keep]
    heard_at = [asr[i][1] / 1000 for i in keep]
    written, owner = [], []  # every word of the transcript, and the line it belongs to
    for li, ln in enumerate(lines):
        for w in ln["text"].split():
            if n := norm(w):
                written.append(n)
                owner.append(li)
    first_word: dict[int, int] = {}
    for i, o in enumerate(owner):
        first_word.setdefault(o, i)
    hits: collections.defaultdict[int, list[tuple[int, float]]] = collections.defaultdict(list)
    matcher = difflib.SequenceMatcher(None, written, heard, autojunk=False)
    for a, b, size in matcher.get_matching_blocks():
        if size >= MIN_BLOCK:
            for k in range(size):
                hits[owner[a + k]].append((a + k, heard_at[b + k]))
    times: list[float | None] = [None] * len(lines)
    for li, found in hits.items():
        word, at = found[0]
        times[li] = max(0.0, at - SECONDS_PER_WORD * (word - first_word.get(li, word)))
    return times


def fill_gaps(times: list[float | None]) -> list[float | None]:
    """Drop out-of-order matches, then time each unmatched line between its neighbours, but only when they are
    close enough (MAX_GUESS_GAP_S) for the guess to be worth a clip."""
    t = list(times)
    last = 0.0
    for i, x in enumerate(t):
        if x is None:
            continue
        if x < last - MAX_BACKSTEP_S:
            t[i] = None
        else:
            last = x
    known = [(i, x) for i, x in enumerate(t) if x is not None]
    guessed = {i for i, x in enumerate(t) if x is None}
    for i in sorted(guessed):
        prev = max((k for k in known if k[0] < i), default=None, key=lambda k: k[0])
        nxt = min((k for k in known if k[0] > i), default=None, key=lambda k: k[0])
        if prev is None or nxt is None or nxt[1] - prev[1] > MAX_GUESS_GAP_S:
            t[i] = None
        else:
            t[i] = prev[1] + (nxt[1] - prev[1]) * (i - prev[0]) / (nxt[0] - prev[0])
    return t


def main(asr_dir: Path) -> None:
    lines = json.loads((ROOT / "data/lines.json").read_text())
    by_ep: collections.defaultdict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for ln in lines:
        by_ep[f"{ln['v']}-{ln['e']}"].append(ln)
    times, report = {}, []
    for ep, ep_lines in sorted(by_ep.items(), key=lambda kv: tuple(map(int, kv[0].split("-")))):
        f = asr_dir / f"{ep}.json"
        if not f.exists():
            continue
        matched = match_lines(ep_lines, json.loads(f.read_text())["tokens"])
        times[ep] = [None if x is None else round(x, 1) for x in fill_gaps(matched)]
        report.append((ep, round(100 * sum(x is not None for x in matched) / max(1, len(ep_lines)))))
    (ROOT / "data/times.json").write_text(json.dumps(times))
    print(" ".join(f"{e}:{p}%" for e, p in report))
    low = [e for e, p in report if p < LOW_MATCH_PCT]
    print("episodes:", len(report), f"below {LOW_MATCH_PCT}%:", low)


if __name__ == "__main__":
    main(Path(sys.argv[1]))

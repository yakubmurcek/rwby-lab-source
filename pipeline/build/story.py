"""story.json: the whole show at a glance (share by side, leads per volume, presence, headline facts)."""

from __future__ import annotations

from collections import Counter
from typing import Any

from pipeline.build.corpus import MAIN_MIN, Corpus
from pipeline.cast import (
    GROUP_OF,
    GROUPS,
    LEAD,
    OTHER_GROUP,
)
from pipeline.measures import (
    tokens,
)

HEAT_ROWS = 24  # the presence heatmap shows the biggest speakers


def volume_row(volume: int, corpus: Corpus) -> dict[str, Any]:
    lines = [ln for ln in corpus.lines if ln["v"] == volume]
    count = Counter(w for ln in lines for w in ln["who"])
    share = {g: 0 for g, _, _ in GROUPS} | {OTHER_GROUP[0]: 0}
    for who, n in count.items():
        share[GROUP_OF.get(who, OTHER_GROUP[0])] += n
    credits = sum(count.values())
    return {
        "v": volume,
        "lines": len(lines),
        "eps": len({ln["e"] for ln in lines}),
        "speakers": len({w.casefold() for w in count}),
        "share": {g: round(n / credits, 4) for g, n in share.items()},
        "top": [[w, n] for w, n in count.most_common(3)],
    }


def story_facts(rows: list[dict[str, Any]], pairs: list[dict[str, Any]]) -> dict[str, Any]:
    """The facts the Story headlines are written from."""
    lowest = min(rows, key=lambda r: r["share"]["rwby"])
    biggest_cast = max(rows, key=lambda r: r["speakers"])
    top_aff = max((p for p in pairs if p["aff"]), key=lambda p: p["lift"])

    def lead_count(row: dict[str, Any]) -> int | None:
        return next((n for w, n in row["top"] if w == LEAD), None)

    def tied_with(row: dict[str, Any]) -> str:
        """Who shares the top count with the lead (most_common orders a tie by first appearance, not by name)."""
        return next(w for w, n in row["top"] if w != LEAD and n == row["top"][0][1])

    # Counts, not list positions, decide: a tie is a tie whichever name most_common happened to put first.
    not_lead = [r for r in rows if (lead_count(r) or 0) < r["top"][0][1]]
    ties = [r for r in rows if r not in not_lead and r["top"][1][1] == r["top"][0][1]]

    return {
        "rwby_first": rows[0]["share"]["rwby"],
        "rwby_low": lowest["share"]["rwby"],
        "rwby_low_v": lowest["v"],
        "rwby_last": rows[-1]["share"]["rwby"],
        "speakers_first": rows[0]["speakers"],
        "speakers_max": biggest_cast["speakers"],
        "speakers_max_v": biggest_cast["v"],
        "ruby_leads": len(rows) - len(not_lead) - len(ties),
        "ruby_ties": [[r["v"], tied_with(r)] for r in ties],
        "not_ruby": [[r["v"], r["top"][0][0], r["top"][0][1], lead_count(r)] for r in not_lead],
        "top_pair": [pairs[0]["a"], pairs[0]["b"], pairs[0]["n"]],
        "top_aff": [top_aff["a"], top_aff["b"], top_aff["lift"], top_aff["n"]],
    }


def build_story(corpus: Corpus, bonds: dict[str, Any], vocab_size: int) -> dict[str, Any]:
    rows = [volume_row(v, corpus) for v in corpus.volumes]
    heat_who = corpus.main[:HEAT_ROWS]
    per_episode = Counter((ln["v"], ln["e"], w) for ln in corpus.lines for w in ln["who"])
    timed = sum(1 for ln in corpus.lines if corpus.time_of(ln) is not None)
    eps = [f"{v}-{e}" for v, e in corpus.episodes]
    return {
        "totals": {
            "lines": len(corpus.lines),
            "episodes": len(corpus.episodes),
            "volumes": len(corpus.volumes),
            # a speaker is any distinct name a line is credited to ("Guard 1" counts); case variants merged
            "speakers": len({c.casefold() for c in corpus.count}),
            "main_min": MAIN_MIN,
            "vocab": vocab_size,
            "words": sum(len(tokens(ln["text"])) for ln in corpus.lines),
            "timed": timed,
            "timed_pct": round(timed / len(corpus.lines), 3),
            "exchanges": bonds["exchanges"],
            "main": len(corpus.main),
        },
        "groups": [[g, label] for g, label, _ in GROUPS] + [list(OTHER_GROUP)],
        "group_members": {g: members for g, _, members in GROUPS},
        "vols": rows,
        "heat": {
            "who": heat_who,
            "eps": eps,
            "rows": [[per_episode[(v, e, c)] for v, e in corpus.episodes] for c in heat_who],
        },
        "titles": {k: corpus.titles.get(k, "") for k in eps},
        "pages": {k: corpus.pages.get(k, "") for k in eps},
        "facts": story_facts(rows, bonds["pairs"]),
    }

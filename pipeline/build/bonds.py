"""bonds.json: who speaks right after whom, per pair and volume, against what line counts predict."""

from __future__ import annotations

import random
from collections import defaultdict
from itertools import pairwise
from typing import Any

from pipeline.build.corpus import Corpus, Line, episode_key
from pipeline.measures import (
    expected_exchanges,
)

MAX_GAP_S = 40  # two timed lines further apart than this are not an exchange
PAIR_MIN = 6  # pairs with fewer exchanges are left out of bonds.json
LIFT_N, LIFT_EXP = 30, 2.0  # affinity is shown only for pairs with this many exchanges and expected count
EXAMPLES_N = 4  # example exchanges kept per pair
EXAMPLE_WORDS = (4, 28), (3, 28)  # word-count range of an example's first and second line
PAIR_SEED = 7  # fixed seed, so a rebuild picks the same example exchanges


def count_exchanges(corpus: Corpus) -> tuple[int, dict[tuple[str, str], list[int]], dict[tuple[str, str], list]]:
    """Exchanges per pair and volume, plus short line pairs that can serve as examples."""
    main = set(corpus.main)
    per_pair: defaultdict[tuple[str, str], list[int]] = defaultdict(lambda: [0] * (max(corpus.volumes) + 1))
    samples: defaultdict[tuple[str, str], list[tuple[Line, Line]]] = defaultdict(list)
    by_episode: defaultdict[str, list[Line]] = defaultdict(list)
    for ln in corpus.lines:
        by_episode[episode_key(ln)].append(ln)
    total = 0
    for lines in by_episode.values():
        for a, b in pairwise(lines):
            if a["sc"] != b["sc"]:
                continue
            ta, tb = corpus.time_of(a), corpus.time_of(b)
            if ta is not None and tb is not None and tb - ta > MAX_GAP_S:
                continue
            for x in a["who"]:
                for y in b["who"]:
                    if x == y or x not in main or y not in main:
                        continue
                    k = (x, y) if x < y else (y, x)
                    per_pair[k][a["v"]] += 1
                    total += 1
                    if all(
                        lo <= len(x["text"].split()) <= hi for x, (lo, hi) in zip((a, b), EXAMPLE_WORDS, strict=True)
                    ):
                        samples[k].append((a, b))
    return total, per_pair, samples


def build_bonds(corpus: Corpus, voices: list[dict[str, Any]]) -> dict[str, Any]:
    total, per_pair, samples = count_exchanges(corpus)
    lines_main = {c: corpus.count[c] for c in corpus.main}
    all_main = sum(lines_main.values())
    sum_sq = sum((n / all_main) ** 2 for n in lines_main.values())
    rnd = random.Random(PAIR_SEED)
    pairs = []
    for (a, b), by_vol in per_pair.items():
        n = sum(by_vol)
        if n < PAIR_MIN:
            continue
        expected = expected_exchanges(total, lines_main[a] / all_main, lines_main[b] / all_main, sum_sq)
        examples = samples[(a, b)]
        rnd.shuffle(examples)
        pairs.append(
            {
                "a": a,
                "b": b,
                "n": n,
                "exp": round(expected, 1),
                "lift": round(n / expected, 2),
                "aff": n >= LIFT_N and expected >= LIFT_EXP,
                "vols": by_vol[1:],
                "ex": [
                    {
                        "v": x["v"],
                        "e": x["e"],
                        "i": x["i"],
                        "t": corpus.time_of(x),
                        "a": [x["who"][0], x["text"]],
                        "b": [y["who"][0], y["text"]],
                    }
                    for x, y in examples[:EXAMPLES_N]
                ],
            }
        )
    pairs.sort(key=lambda p: -p["n"])
    return {
        "exchanges": total,
        "max_gap_s": MAX_GAP_S,
        "lift_n": LIFT_N,
        "lift_exp": LIFT_EXP,
        "pairs": pairs,
        "lines_by_vol": {v["id"]: [x["lines"] for x in v["vols"]] for v in voices},
    }

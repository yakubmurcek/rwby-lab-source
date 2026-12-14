"""lines.json (every line, private edition only) and quiz.json (a capped pool of short lines, both editions)."""

from __future__ import annotations

import random
from typing import Any

from pipeline.build.corpus import Corpus, Line
from pipeline.cast import (
    TEAM_RWBY,
)
from pipeline.measures import (
    HESITATION,
)

QUIZ_N, QUIZ_CAST = 240, 30  # half from Team RWBY, half from the rest of the top QUIZ_CAST
QUIZ_WORDS = (7, 24)  # long enough to give the speaker away, short enough to read at a glance
QUIZ_SEED = 11  # fixed seed, so a rebuild picks the same quiz lines


def build_lines(corpus: Corpus, titles: dict[str, str]) -> dict[str, Any]:
    rows = [[ln["v"], ln["e"], ln["i"], "|".join(ln["who"]), ln["text"], corpus.time_of(ln)] for ln in corpus.lines]
    return {"titles": titles, "main": corpus.main, "rows": rows}


def build_quiz(corpus: Corpus) -> dict[str, Any]:
    """A capped set of short single-speaker lines: the only full lines the public edition carries in bulk."""
    cast = corpus.main[:QUIZ_CAST]

    def quizzable(ln: Line) -> bool:
        n = len(ln["text"].split())
        return (
            len(ln["who"]) == 1
            and ln["who"][0] in cast
            and QUIZ_WORDS[0] <= n <= QUIZ_WORDS[1]
            and not HESITATION.search(ln["text"])
        )

    candidates = [ln for ln in corpus.lines if quizzable(ln)]
    team = [ln for ln in candidates if ln["who"][0] in TEAM_RWBY]
    others = [ln for ln in candidates if ln["who"][0] not in TEAM_RWBY]
    rnd = random.Random(QUIZ_SEED)
    picked = rnd.sample(team, QUIZ_N // 2) + rnd.sample(others, QUIZ_N // 2)
    rows = [[ln["v"], ln["e"], ln["i"], ln["who"][0], ln["text"], corpus.time_of(ln)] for ln in picked]
    return {"main": cast, "words": list(QUIZ_WORDS), "rows": rows}

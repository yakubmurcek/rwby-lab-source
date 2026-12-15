#!/usr/bin/env python3
"""Build the page's data from data/lines.json (and data/times.json when present).

Writes web/data/{voices,bonds,story,lines,quiz}.json. Every number the pages show is computed here; the pages
hold no hand-typed statistics. The methods are explained on the Method tab:

- distinctive words: weighted log-odds with an informative Dirichlet prior (Monroe, Colaresi & Quinn 2008),
  each character against everyone else; only z above voices.SIG_Z, names and filler sounds left out.
- style: share of lines with a question / exclamation / hesitation, words per line, MATTR and VADER word
  positivity, each compared with the median of the characters with enough words.
- exchanges: two lines in a row in the same scene by two different main characters, under bonds.MAX_GAP_S apart when
  both are timed. Affinity = observed exchanges / exchanges expected from the two characters' shares of lines.

Run: uv run python -m pipeline.build (one module per data file: corpus, voices, bonds, story, quiz).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pipeline.build.bonds import build_bonds
from pipeline.build.corpus import ROOT, load_corpus
from pipeline.build.quiz import build_lines, build_quiz
from pipeline.build.story import build_story
from pipeline.build.voices import build_voices, count_words

OUT = ROOT / "web/data"


def write_json(out: Path, name: str, payload: dict[str, Any]) -> None:
    (out / f"{name}.json").write_text(json.dumps(payload, ensure_ascii=False))


def main(out: Path = OUT) -> None:
    corpus = load_corpus()
    words = count_words(corpus)
    voices, vocab = build_voices(corpus, words)
    bonds = build_bonds(corpus, voices["voices"])
    story = build_story(corpus, bonds, len(vocab))
    out.mkdir(parents=True, exist_ok=True)
    write_json(out, "voices", voices)
    write_json(out, "bonds", bonds)
    write_json(out, "story", story)
    write_json(out, "lines", build_lines(corpus, story["titles"]))
    write_json(out, "quiz", build_quiz(corpus))
    print(
        f"{len(voices['voices'])} voices ({voices['pool']} in the fingerprint pool), {len(bonds['pairs'])} pairs, "
        f"{len(corpus.lines)} lines, {len(corpus.times)} timed episodes"
    )
    print("facts:", json.dumps(story["facts"]))


if __name__ == "__main__":
    main()

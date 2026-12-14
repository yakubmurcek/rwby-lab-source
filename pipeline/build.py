#!/usr/bin/env python3
"""Build the page's data from data/lines.json (and data/times.json when present).

Writes web/data/{voices,bonds,story,lines,quiz}.json. Every number the pages show is computed here; the pages
hold no hand-typed statistics. The methods are explained on the Method tab:

- distinctive words: weighted log-odds with an informative Dirichlet prior (Monroe, Colaresi & Quinn 2008),
  each character against everyone else; z > 1.96 only, names and filler sounds left out.
- style: share of lines with a question / exclamation / hesitation, words per line, MATTR and VADER word
  positivity, each compared with the median of the characters with enough words.
- exchanges: two lines in a row in the same scene by two different main characters, under 40 s apart when both
  are timed. Affinity = observed exchanges / exchanges expected from the two characters' shares of lines.

Run: uv run python -m pipeline.build
"""

from __future__ import annotations

import json
import random
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path
from typing import Any, TypedDict

from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

from pipeline.cast import (
    COLOR,
    FILLERS,
    FIRST_PERSON,
    FIRST_PLURAL,
    GROUP_OF,
    GROUPS,
    LEAD,
    NAME_WORDS,
    NEUTRAL,
    NICKNAME_RE,
    OTHER_GROUP,
    SECOND_PERSON,
    TEAM_RWBY,
)
from pipeline.measures import (
    HESITATION,
    clause_ngrams,
    cosine,
    counter_without,
    expected_exchanges,
    log_odds_z,
    mattr,
    tokens,
)

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "web/data"

MAIN_MIN = 40  # "main characters": everyone with at least this many lines
POOL_WORDS = 1000  # a style fingerprint needs this many words to be compared fairly
MOOD_MIN = 20  # a volume's word positivity is shown only from this many lines
VOCAB_TOP = 1500  # fingerprints use the most common words (names then removed)
SIG_Z, SIG_N = 1.96, 10  # distinctive words: z above this, at most this many
PHRASE_Z, PHRASE_N, BIGRAM_WEIGHT = 2.5, 6, 0.9  # phrases: trigrams first, bigrams slightly discounted
QUOTES_N, QUOTE_MAX_CHARS = 3, 160
QUOTE_MIN_WORDS, QUOTE_Z_CAP = 6, 6  # a distinctive line needs this many content words; z per word capped
FIRST_LINE_MAX_CHARS = 140
MAX_GAP_S = 40  # two timed lines further apart than this are not an exchange
PAIR_MIN = 6  # pairs with fewer exchanges are left out of bonds.json
LIFT_N, LIFT_EXP = 30, 2.0  # affinity is shown only for pairs with this many exchanges and expected count
EXAMPLES_N = 4  # example exchanges kept per pair
EXAMPLE_WORDS = (4, 28), (3, 28)  # word-count range of an example's first and second line
HEAT_ROWS = 24  # the presence heatmap shows the biggest speakers
QUIZ_N, QUIZ_CAST = 240, 30  # half from Team RWBY, half from the rest of the top QUIZ_CAST
QUIZ_WORDS = (7, 24)  # long enough to give the speaker away, short enough to read at a glance
PAIR_SEED, QUIZ_SEED = 7, 11  # fixed seeds, so a rebuild picks the same examples and quiz lines


class Line(TypedDict):
    v: int  # volume
    e: int  # episode
    i: int  # line index within the episode
    sc: int  # scene index within the episode
    who: list[str]  # canonical speaker ids (more than one for lines spoken together)
    shown: str  # the label the transcript shows
    text: str


@dataclass
class Corpus:
    """The lines plus everything derived from them that more than one builder needs."""

    lines: list[Line]
    times: dict[str, list[float | None]]
    titles: dict[str, str]
    pages: dict[str, str]
    count: Counter[str] = field(init=False)
    main: list[str] = field(init=False)
    volumes: list[int] = field(init=False)
    episodes: list[tuple[int, int]] = field(init=False)

    def __post_init__(self) -> None:
        self.count = Counter(w for ln in self.lines for w in ln["who"])
        self.main = [c for c, n in self.count.most_common() if n >= MAIN_MIN]
        self.volumes = sorted({ln["v"] for ln in self.lines})
        self.episodes = sorted({(ln["v"], ln["e"]) for ln in self.lines})

    def time_of(self, line: Line) -> float | None:
        ts = self.times.get(episode_key(line))
        return ts[line["i"]] if ts and line["i"] < len(ts) else None

    def short_names(self) -> dict[str, str]:
        """The label the transcripts most often use for each main character ("Ruby" for "Ruby Rose")."""
        shown: defaultdict[str, Counter[str]] = defaultdict(Counter)
        for ln in self.lines:
            if len(ln["who"]) == 1:
                shown[ln["who"][0]][ln["shown"]] += 1
        return {c: (shown[c].most_common(1)[0][0] if shown[c] else c) for c in self.main}


def episode_key(line: Line) -> str:
    return f"{line['v']}-{line['e']}"


def load_corpus(root: Path = ROOT) -> Corpus:
    lines = json.loads((root / "data/lines.json").read_text())
    times_file = root / "data/times.json"
    times = json.loads(times_file.read_text()) if times_file.exists() else {}
    wiki = json.loads((root / "data/raw/wiki.json").read_text())
    return Corpus(
        lines=lines,
        times=times,
        titles={k: v["title"] for k, v in wiki.items()},
        pages={k: v.get("page", "") for k, v in wiki.items()},
    )


# ---------- voices: how each main character talks ----------


@dataclass
class WordCounts:
    by_speaker: defaultdict[str, Counter[str]]
    sequence: defaultdict[str, list[str]]  # every word in order, for MATTR
    total: Counter[str]
    bigrams: Counter[str]
    trigrams: Counter[str]


def count_words(corpus: Corpus) -> WordCounts:
    by_speaker: defaultdict[str, Counter[str]] = defaultdict(Counter)
    sequence: defaultdict[str, list[str]] = defaultdict(list)
    for ln in corpus.lines:
        words = tokens(ln["text"])
        for c in ln["who"]:
            by_speaker[c].update(words)
            sequence[c].extend(words)
    total: Counter[str] = Counter()
    for c in by_speaker:
        total.update(by_speaker[c])
    bigrams: Counter[str] = Counter()
    trigrams: Counter[str] = Counter()
    for ln in corpus.lines:
        bigrams.update(clause_ngrams(ln["text"], 2))
        trigrams.update(clause_ngrams(ln["text"], 3))
    return WordCounts(by_speaker, sequence, total, bigrams, trigrams)


def distinctive_words(mine: Counter[str], rest: Counter[str], z: dict[str, float]) -> list[dict[str, Any]]:
    n_mine, n_rest = sum(mine.values()), sum(rest.values())
    out: list[dict[str, Any]] = []
    for w, s in sorted(z.items(), key=lambda kv: -kv[1]):
        if s <= SIG_Z or w in FILLERS:
            continue
        ratio = (mine[w] / n_mine) / (rest[w] / n_rest) if rest[w] else None
        out.append({"w": w, "z": round(s, 1), "n": mine[w], "x": round(ratio, 1) if ratio else None})
        if len(out) == SIG_N:
            break
    return out


def is_phrase(p: str, kept: list[str]) -> bool:
    """A phrase worth showing: new (not inside a kept one), not all names or fillers, and not a stutter ("i i")."""
    ws = p.split()
    return not (
        any(p in q or q in p for q in kept)
        or all(w in NAME_WORDS | FILLERS for w in ws)
        or sum(w in FILLERS for w in ws) >= len(ws) - 1
        or len(set(ws)) == 1
    )


def distinctive_phrases(speaker: str, corpus: Corpus, wc: WordCounts) -> list[str]:
    g2: Counter[str] = Counter()
    g3: Counter[str] = Counter()
    for ln in corpus.lines:
        if speaker in ln["who"]:
            g2.update(clause_ngrams(ln["text"], 2))
            g3.update(clause_ngrams(ln["text"], 3))
    z2 = log_odds_z(g2, wc.bigrams - g2, wc.bigrams, 4)
    z = {**log_odds_z(g3, wc.trigrams - g3, wc.trigrams, 3), **{k: v * BIGRAM_WEIGHT for k, v in z2.items()}}
    kept: list[str] = []
    for p, s in sorted(z.items(), key=lambda kv: -kv[1]):
        if s < PHRASE_Z or not is_phrase(p, kept):
            continue
        kept.append(p)
        if len(kept) == PHRASE_N:
            break
    return kept


def names_said(speaker: str, texts: list[str], main: set[str]) -> Counter[str]:
    """How many of the speaker's lines name each other main character."""
    mentions: Counter[str] = Counter()
    for t in texts:
        for other, rx in NICKNAME_RE.items():
            if other != speaker and other in main and rx.search(t):
                mentions[other] += 1
    return mentions


def distinctive_lines(my: list[Line], z: dict[str, float], corpus: Corpus) -> list[dict[str, Any]]:
    """The lines richest in the speaker's distinctive words: mean capped z per word, with a small-line penalty."""

    def score(ln: Line) -> float:
        ws = [w for w in tokens(ln["text"]) if w not in NAME_WORDS and w not in FILLERS]
        if len(ws) < QUOTE_MIN_WORDS:
            return -9
        return sum(min(max(z.get(w, 0), 0), QUOTE_Z_CAP) for w in ws) / (len(ws) + 3)

    picks: list[dict[str, Any]] = []
    seen: set[str] = set()
    for ln in sorted(my, key=score, reverse=True):
        key = ln["text"][:30]
        if key in seen or len(ln["text"]) > QUOTE_MAX_CHARS or len(HESITATION.findall(ln["text"])) > 1:
            continue
        seen.add(key)
        picks.append({"v": ln["v"], "e": ln["e"], "i": ln["i"], "text": ln["text"], "t": corpus.time_of(ln)})
        if len(picks) == QUOTES_N:
            break
    return picks


def per_volume(my: list[Line], sentiment: list[float], corpus: Corpus, vol_lines: Counter[int]) -> list[dict]:
    by_vol: defaultdict[int, list[float]] = defaultdict(list)
    for ln, s in zip(my, sentiment, strict=True):
        by_vol[ln["v"]].append(s)
    return [
        {
            "v": v,
            "lines": len(by_vol.get(v, [])),
            "share": round(len(by_vol.get(v, [])) / vol_lines[v], 4),
            "mood": round(statistics.mean(by_vol[v]), 3) if len(by_vol.get(v, [])) >= MOOD_MIN else None,
        }
        for v in corpus.volumes
    ]


def truncate(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


@dataclass
class VoiceContext:
    """What every voice is built from."""

    corpus: Corpus
    wc: WordCounts
    short: dict[str, str]
    vader: SentimentIntensityAnalyzer
    vol_lines: Counter[int]


def build_voice(speaker: str, ctx: VoiceContext) -> dict[str, Any]:
    corpus, wc, vader = ctx.corpus, ctx.wc, ctx.vader
    my = [ln for ln in corpus.lines if speaker in ln["who"]]
    texts = [ln["text"] for ln in my]
    mine = wc.by_speaker[speaker]
    rest = wc.total - mine
    n_words = sum(mine.values())
    z = log_odds_z(counter_without(mine, NAME_WORDS), counter_without(rest, NAME_WORDS), wc.total)
    sentiment = [vader.polarity_scores(t)["compound"] for t in texts]
    richness = mattr(wc.sequence[speaker])
    mentions = names_said(speaker, texts, set(corpus.main))
    return {
        "id": speaker,
        "name": ctx.short[speaker],
        "color": COLOR.get(speaker, NEUTRAL),
        "group": GROUP_OF.get(speaker, OTHER_GROUP[0]),
        "lines": len(my),
        "words": n_words,
        "eps": len({(ln["v"], ln["e"]) for ln in my}),
        "wpl": round(n_words / len(my), 1),
        "q": round(sum("?" in t for t in texts) / len(texts), 3),
        "ex": round(sum("!" in t for t in texts) / len(texts), 3),
        "hes": round(sum(bool(HESITATION.search(t)) for t in texts) / len(texts), 3),
        "rich": round(richness, 4) if richness else None,
        "i": sum(mine[w] for w in FIRST_PERSON),
        "we": sum(mine[w] for w in FIRST_PLURAL),
        "you": sum(mine[w] for w in SECOND_PERSON),
        "mood": round(statistics.mean(sentiment), 3),
        "vols": per_volume(my, sentiment, corpus, ctx.vol_lines),
        "sig": distinctive_words(mine, rest, z),
        "phrases": distinctive_phrases(speaker, corpus, wc),
        "talks": [[o, n] for o, n in mentions.most_common(5)],
        "quotes": distinctive_lines(my, z, corpus),
        "first": {"v": my[0]["v"], "e": my[0]["e"], "text": truncate(my[0]["text"], FIRST_LINE_MAX_CHARS)},
        "last": {"v": my[-1]["v"], "e": my[-1]["e"]},
    }


def fingerprint(counts: Counter[str], vocab: list[str], total: Counter[str], total_in_vocab: int) -> list[float]:
    """Word-use rates over the vocabulary minus the cast-wide rates, so shared function words don't make everyone
    look alike."""
    n = sum(counts[w] for w in vocab) or 1
    return [counts[w] / n - total[w] / total_in_vocab for w in vocab]


def build_voices(corpus: Corpus, wc: WordCounts) -> tuple[dict[str, Any], list[str]]:
    vader = SentimentIntensityAnalyzer()
    short = corpus.short_names()
    vol_lines = Counter(ln["v"] for ln in corpus.lines)
    vocab = [w for w, _ in wc.total.most_common(VOCAB_TOP) if w not in NAME_WORDS]
    total_in_vocab = sum(wc.total[w] for w in vocab)
    ctx = VoiceContext(corpus, wc, short, vader, vol_lines)
    voices = [build_voice(c, ctx) for c in corpus.main]
    prints = {c: fingerprint(wc.by_speaker[c], vocab, wc.total, total_in_vocab) for c in corpus.main}

    pool = [v for v in voices if v["words"] >= POOL_WORDS]
    dials = ("wpl", "q", "ex", "hes", "rich", "mood")
    median = {k: round(statistics.median(v[k] for v in pool), 4) for k in dials}
    for v in voices:
        v["fp"] = v["words"] >= POOL_WORDS
        if not v["fp"]:
            v["like"] = []
            continue
        sims = sorted(
            ((cosine(prints[v["id"]], prints[o["id"]]), o["id"]) for o in pool if o["id"] != v["id"]), reverse=True
        )
        v["like"] = [[o, round(s, 3)] for s, o in sims[:3]]
    payload = {"pool": len(pool), "pool_words": POOL_WORDS, "mood_min": MOOD_MIN, "median": median, "voices": voices}
    return payload, vocab


# ---------- bonds: who speaks right after whom ----------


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
        "lift_n": LIFT_N,
        "lift_exp": LIFT_EXP,
        "pairs": pairs,
        "lines_by_vol": {v["id"]: [x["lines"] for x in v["vols"]] for v in voices},
    }


# ---------- story: the whole show at a glance ----------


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


# ---------- every line (private edition) and the quiz pool (both) ----------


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
    return {"main": cast, "rows": rows}


def write_json(name: str, payload: dict[str, Any]) -> None:
    (OUT / f"{name}.json").write_text(json.dumps(payload, ensure_ascii=False))


def main() -> None:
    corpus = load_corpus()
    words = count_words(corpus)
    voices, vocab = build_voices(corpus, words)
    bonds = build_bonds(corpus, voices["voices"])
    story = build_story(corpus, bonds, len(vocab))
    OUT.mkdir(parents=True, exist_ok=True)
    write_json("voices", voices)
    write_json("bonds", bonds)
    write_json("story", story)
    write_json("lines", build_lines(corpus, story["titles"]))
    write_json("quiz", build_quiz(corpus))
    print(
        f"{len(voices['voices'])} voices ({voices['pool']} in the fingerprint pool), {len(bonds['pairs'])} pairs, "
        f"{len(corpus.lines)} lines, {len(corpus.times)} timed episodes"
    )
    print("facts:", json.dumps(story["facts"]))


if __name__ == "__main__":
    main()

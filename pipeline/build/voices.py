"""voices.json: how each main character talks (style dials, distinctive words and lines, who they sound like)."""

from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Any

from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

from pipeline.build.corpus import Corpus, Line
from pipeline.cast import (
    COLOR,
    FILLERS,
    FIRST_PERSON,
    FIRST_PLURAL,
    GROUP_OF,
    NAME_WORDS,
    NEUTRAL,
    NICKNAME_RE,
    OTHER_GROUP,
    SECOND_PERSON,
)
from pipeline.measures import (
    HESITATION,
    MATTR_STEP,
    MATTR_WINDOW,
    clause_ngrams,
    cosine,
    counter_without,
    log_odds_z,
    mattr,
    tokens,
)

POOL_WORDS = 1000  # a style fingerprint needs this many words to be compared fairly
MOOD_MIN = 20  # a volume's word positivity is shown only from this many lines
VOCAB_TOP = 1500  # fingerprints use the most common words (names then removed)
SIG_Z, SIG_N = 1.96, 10  # distinctive words: z above this, at most this many
PHRASE_Z, PHRASE_N, BIGRAM_WEIGHT = 2.5, 6, 0.9  # phrases: trigrams first, bigrams slightly discounted
QUOTES_N, QUOTE_MAX_CHARS = 3, 160
QUOTE_MIN_WORDS, QUOTE_Z_CAP = 6, 6  # a distinctive line needs this many content words; z per word capped
FIRST_LINE_MAX_CHARS = 140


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
    payload = {
        "pool": len(pool),
        "pool_words": POOL_WORDS,
        "mood_min": MOOD_MIN,
        "sig_z": SIG_Z,
        "mattr": [MATTR_WINDOW, MATTR_STEP],
        "median": median,
        "voices": voices,
    }
    return payload, vocab

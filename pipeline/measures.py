"""The measures behind every number on the page, as pure functions so each can be tested on its own.

Sources for the methods are on the page's Method tab and in the README.
"""

import math
import re
from collections import Counter
from collections.abc import Mapping, Sequence

TOKEN = re.compile(r"[a-z]+(?:'[a-z]+)?")
# Punctuation and dashes that end a clause; phrases never cross them.
CLAUSE = re.compile(r"[.,!?;:…—–\"()]+|\s-+\s|--")
# A hesitation as the wiki writes it: an ellipsis, a stutter ("I-I") or uh / um / er.
HESITATION = re.compile(r"\.\.\.|…|\b(\w)-\1|\buh+\b|\bum+\b|\ber+\b", re.IGNORECASE)


def tokens(text: str) -> list[str]:
    """Lower-case words, keeping inner apostrophes ("i'm", "don't"); curly apostrophes count as straight ones."""
    return TOKEN.findall(text.lower().replace("’", "'"))


def clause_ngrams(text: str, n: int) -> list[str]:
    """Word n-grams that never cross punctuation, so "Weiss, I…" does not become the phrase "weiss i"."""
    out: list[str] = []
    for part in CLAUSE.split(text):
        words = tokens(part)
        out.extend(" ".join(words[i : i + n]) for i in range(len(words) - n + 1))
    return out


def log_odds_z(
    mine: Mapping[str, int], rest: Mapping[str, int], prior: Mapping[str, int], min_count: int = 4, scale: float = 0.05
) -> dict[str, float]:
    """Z-scored log-odds ratio with an informative Dirichlet prior (Monroe, Colaresi & Quinn 2008, eq. 22).

    `mine` and `rest` are word counts for one speaker and for everyone else; `prior` is the whole corpus, scaled
    down by `scale` so it smooths rare words without drowning the data. Words used fewer than `min_count` times
    by the speaker are skipped. Positive z means the speaker uses the word more than everyone else.
    """
    n_i, n_j = sum(mine.values()), sum(rest.values())
    a0 = sum(prior.values()) * scale
    out: dict[str, float] = {}
    for w, y_i in mine.items():
        if y_i < min_count:
            continue
        a = prior[w] * scale
        y_j = rest.get(w, 0)
        delta = math.log((y_i + a) / (n_i + a0 - y_i - a)) - math.log((y_j + a) / (n_j + a0 - y_j - a))
        out[w] = delta / math.sqrt(1 / (y_i + a) + 1 / (y_j + a))
    return out


MATTR_WINDOW, MATTR_STEP = 250, 25  # words per stretch, and how far apart stretches start


def mattr(words: Sequence[str], window: int = MATTR_WINDOW, step: int = MATTR_STEP) -> float | None:
    """Moving-average type-token ratio (Covington & McFall 2010): the share of distinct words in each `window`-word
    stretch, averaged over stretches starting every `step` words. None when there are fewer words than a window."""
    if len(words) < window:
        return None
    ratios = [len(set(words[i : i + window])) / window for i in range(0, len(words) - window + 1, step)]
    return sum(ratios) / len(ratios)


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    """Cosine similarity; 0 when either vector is all zeros."""
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0


def expected_exchanges(total: int, share_a: float, share_b: float, sum_sq_shares: float) -> float:
    """Exchanges expected between A and B if each of `total` exchanges paired two *different* characters drawn by
    their share of lines: P(A,B) = 2·pA·pB / (1 − Σp²), the chance of drawing A and B among all unequal draws."""
    return total * 2 * share_a * share_b / (1 - sum_sq_shares)


def counter_without(counts: Counter[str], drop: set[str]) -> Counter[str]:
    """A copy of `counts` without the words in `drop`."""
    return Counter({w: n for w, n in counts.items() if w not in drop})

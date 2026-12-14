"""Each measure against a case small enough to compute by hand."""

import math
from collections import Counter

import pytest

from pipeline.cast import NICKNAME_RE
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


def test_tokens_keep_inner_apostrophes_and_fold_curly_ones():
    assert tokens("I'm FINE, Weiss’s fine!") == ["i'm", "fine", "weiss's", "fine"]


def test_ngrams_never_cross_punctuation():
    assert clause_ngrams("Weiss, I know you", 2) == ["i know", "know you"]
    assert clause_ngrams("Wait -- what now", 2) == ["what now"]
    assert clause_ngrams("one", 2) == []


def test_log_odds_matches_the_formula_by_hand():
    # n_i = 4, n_j = 8, a0 = 12, a_x = 8: delta = ln(12/4) - ln(12/8) = ln 2; sd = sqrt(1/12 + 1/12)
    z = log_odds_z({"x": 4}, {"x": 4, "y": 4}, {"x": 8, "y": 4}, min_count=1, scale=1)
    assert z["x"] == pytest.approx(math.log(2) / math.sqrt(1 / 6))


def test_log_odds_is_zero_for_identical_use_and_signed_by_direction():
    same = log_odds_z({"a": 10, "b": 10}, {"a": 10, "b": 10}, {"a": 20, "b": 20}, min_count=1)
    assert same["a"] == pytest.approx(0)
    tilted = log_odds_z({"a": 30, "b": 10}, {"a": 10, "b": 30}, {"a": 40, "b": 40}, min_count=1)
    assert tilted["a"] > 0 > tilted["b"]


def test_log_odds_skips_rare_words():
    assert "rare" not in log_odds_z({"rare": 3, "common": 9}, {"common": 9}, {"rare": 3, "common": 18})


def test_mattr_averages_windows_every_step():
    words = ["a", "b", "a", "b", "c"]
    assert mattr(words, window=4, step=1) == pytest.approx((2 / 4 + 3 / 4) / 2)
    assert mattr(words, window=4, step=2) == pytest.approx(2 / 4)
    assert mattr(words, window=6) is None


def test_cosine():
    assert cosine([1, 0], [0, 1]) == 0
    assert cosine([1, 2], [2, 4]) == pytest.approx(1)
    assert cosine([0, 0], [1, 1]) == 0
    with pytest.raises(ValueError):
        cosine([1], [1, 2])


def test_expected_exchanges_split_the_total_by_line_shares():
    equal = 1 / 3
    assert expected_exchanges(30, equal, equal, 3 * equal**2) == pytest.approx(10)
    shares = [0.5, 0.3, 0.2]
    sq = sum(p * p for p in shares)
    pairs = [(0, 1), (0, 2), (1, 2)]
    assert sum(expected_exchanges(100, shares[a], shares[b], sq) for a, b in pairs) == pytest.approx(100)


def test_counter_without():
    assert counter_without(Counter(a=2, ruby=3), {"ruby"}) == Counter(a=2)


@pytest.mark.parametrize(
    ("text", "hit"),
    [
        ("I-I don't know", True),
        ("Well... maybe", True),
        ("uh, sure", True),
        ("Errr, no", True),
        ("That's an error", False),
        ("Ah, I see", False),
    ],
)
def test_hesitation(text, hit):
    assert bool(HESITATION.search(text)) is hit


@pytest.mark.parametrize(
    ("who", "text", "hit"),
    [
        ("Ruby Rose", "Ruby! Over here!", True),
        ("Ruby Rose", "Rubyx is not a name", False),
        ("Winter Schnee", "Winter, wait.", True),
        ("Winter Schnee", "She is the Winter Maiden.", False),
        ("Winter Schnee", "It's cold in winter.", False),
        ("Sun Wukong", "Under the sun.", False),
        ("Ozpin", "Oz knew.", True),
    ],
)
def test_nicknames_match_whole_case_sensitive_names(who, text, hit):
    assert bool(NICKNAME_RE[who].search(text)) is hit

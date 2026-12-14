"""Invariants of the built data in web/data/, and the Story facts recounted straight from the lines.

The recounts deliberately avoid pipeline/build.py's code path, so a bug there cannot confirm itself.
"""

import json
import re
from collections import Counter
from functools import cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "web/data"


@cache
def load(name: str):
    path = ROOT / "data/lines.json" if name == "source" else DATA / f"{name}.json"
    return json.loads(path.read_text())


@pytest.fixture(scope="module")
def lines():
    return load("source")


@pytest.fixture(scope="module")
def story():
    return load("story")


@pytest.fixture(scope="module")
def voices():
    return load("voices")


@pytest.fixture(scope="module")
def bonds():
    return load("bonds")


def test_totals_agree_everywhere(lines, story):
    totals = story["totals"]
    assert totals["lines"] == len(lines) == len(load("lines")["rows"])
    assert totals["episodes"] == len({(ln["v"], ln["e"]) for ln in lines}) == len(story["heat"]["eps"])
    assert sum(r["lines"] for r in story["vols"]) == len(lines)


def test_volume_shares_cover_each_volume(story):
    for row in story["vols"]:
        assert sum(row["share"].values()) == pytest.approx(1, abs=0.01), row["v"]


def test_voice_figures_are_consistent(voices):
    for v in voices["voices"]:
        assert sum(x["lines"] for x in v["vols"]) == v["lines"], v["id"]
        assert all(s["z"] > 1.96 for s in v["sig"]), v["id"]  # the published threshold
        assert all(x["mood"] is None or x["lines"] >= voices["mood_min"] for x in v["vols"]), v["id"]
        assert v["fp"] == (v["words"] >= voices["pool_words"]), v["id"]
    assert sum(v["fp"] for v in voices["voices"]) == voices["pool"]


def test_pairs_add_up(bonds):
    assert sum(p["n"] for p in bonds["pairs"]) <= bonds["exchanges"]
    assert all(sum(p["vols"]) == p["n"] for p in bonds["pairs"])
    assert all(not p["aff"] or (p["n"] >= bonds["lift_n"] and p["exp"] >= bonds["lift_exp"]) for p in bonds["pairs"])


def test_quiz_lines_are_real_lines(lines):
    texts = {ln["text"] for ln in lines}
    assert all(row[4] in texts for row in load("quiz")["rows"])


def test_story_facts_recounted_from_the_lines(lines, story):
    facts = story["facts"]
    assert facts["rwby_first"] == story["vols"][0]["share"]["rwby"]
    assert facts["ruby_leads"] + len(facts["ruby_ties"]) + len(facts["not_ruby"]) == len(story["vols"])
    team = set(story["group_members"]["rwby"])
    for row in story["vols"]:
        credits = Counter(w for ln in lines if ln["v"] == row["v"] for w in ln["who"])
        assert row["top"][0][1] == credits.most_common(1)[0][1], row["v"]
        rwby = sum(n for w, n in credits.items() if w in team) / sum(credits.values())
        assert rwby == pytest.approx(row["share"]["rwby"], abs=1e-3), row["v"]


def test_story_copy_holds_for_the_volumes_ruby_loses(story):
    # The headline says "to her N": Ruby must be in the top three of every volume she doesn't lead.
    assert all(ruby_n is not None for *_, ruby_n in story["facts"]["not_ruby"])


def test_top_affinity_pair_is_eligible(story, bonds):
    a, b = story["facts"]["top_aff"][:2]
    assert any(p["a"] == a and p["b"] == b and p["aff"] for p in bonds["pairs"])


def test_page_copy_types_no_statistics():
    """Every number on the page comes from data/*.json; the HTML may only name the volume range and the licence."""
    body = (ROOT / "web/index.html").read_text().split("<body>")[1]
    numbers = re.findall(r"\d[\d,.]*", re.sub(r"<[^>]+>", " ", body))
    assert set(numbers) <= {"1", "9", "3.0"}, numbers

"""Invariants of the built data in web/data/, and the Story facts recounted straight from the lines.

The recounts deliberately avoid pipeline/build/'s code path, so a bug there cannot confirm itself.
"""

import json
import re
from collections import Counter
from functools import cache
from itertools import pairwise
from pathlib import Path

import pytest

from pipeline import measures
from pipeline.build import bonds as bonds_step
from pipeline.build import corpus as corpus_step
from pipeline.build import voices as voices_step

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "web/data"


@cache
def load(name: str):
    path = ROOT / "data/lines.json" if name == "source" else DATA / f"{name}.json"
    return json.loads(path.read_text())


def load_times():
    return json.loads((ROOT / "data/times.json").read_text())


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


def test_page_scripts_type_no_pipeline_constants():
    """Thresholds the Method tab names (z, MATTR window, gap, minimums) come from the data, never typed in JS."""
    values = {voices_step.SIG_Z, bonds_step.MAX_GAP_S, bonds_step.LIFT_N, voices_step.POOL_WORDS, voices_step.MOOD_MIN}
    values |= {corpus_step.MAIN_MIN, measures.MATTR_WINDOW, measures.MATTR_STEP}
    typed = re.compile(
        r"(?<![\d.,–])(" + "|".join(re.escape(f"{v:g}") for v in values) + r")(?![\d.,–])"
    )  # a range such as 11–20 is a legend bin
    literal = re.compile(r"`(?:[^`\\]|\\.)*`|\"(?:[^\"\\]|\\.)*\"")
    for script in sorted((ROOT / "web/js").glob("*.js")):
        for text in literal.findall(script.read_text()):
            prose = re.sub(r"<[^>]*>", " ", re.sub(r"\$\{[^}]*\}", " ", text))  # the words a visitor reads
            assert not typed.search(prose), f"{script.name} types a pipeline number: {prose[:90]}"


def test_voice_lines_and_words_recounted_from_the_lines(lines, voices):
    """Each character's lines and words, counted again from data/lines.json (a line two people say counts for both)."""
    word = re.compile(r"[a-z]+(?:'[a-z]+)?")
    said, words = Counter(), Counter()
    for ln in lines:
        n = len(word.findall(ln["text"].lower().replace("’", "'")))
        for who in ln["who"]:
            said[who] += 1
            words[who] += n
    for v in voices["voices"]:
        assert (v["lines"], v["words"]) == (said[v["id"]], words[v["id"]]), v["id"]


def test_exchanges_recounted_from_the_lines(lines, story, bonds):
    """Every exchange counted again: consecutive lines, same episode and scene, two different main characters,
    and no more than the published gap apart when both lines are timed."""
    times = load_times()
    said = Counter(who for ln in lines for who in ln["who"])
    main = {who for who, n in said.items() if n >= story["totals"]["main_min"]}

    def time(ln):
        ts = times.get(f"{ln['v']}-{ln['e']}")
        return ts[ln["i"]] if ts and ln["i"] < len(ts) else None

    total, pairs = 0, Counter()
    for a, b in pairwise(lines):
        if (a["v"], a["e"], a["sc"]) != (b["v"], b["e"], b["sc"]):
            continue
        ta, tb = time(a), time(b)
        if ta is not None and tb is not None and tb - ta > bonds["max_gap_s"]:
            continue
        for x in a["who"]:
            for y in b["who"]:
                if x != y and x in main and y in main:
                    total += 1
                    pairs[tuple(sorted((x, y)))] += 1
    assert total == bonds["exchanges"]
    assert all(pairs[(p["a"], p["b"])] == p["n"] for p in bonds["pairs"])


def test_readme_numbers_match_the_data(story):
    """The README quotes the headline facts by hand, so each one is checked against the built data here."""
    readme = (ROOT / "README.md").read_text().replace("**", "")
    readme = re.sub(r"\s+", " ", readme)
    t, f = story["totals"], story["facts"]

    def pc(x: float) -> str:
        return f"{round(100 * x)}%"

    (tie_v, tie_who), *_ = f["ruby_ties"]
    expected = [
        f"all {t['episodes']} episodes",
        f"into {t['lines']:,} lines",
        f"{t['lines']:,} lines,<br>one id per speaker",
        f"speak {pc(f['rwby_first'])} of Volume 1, but only {pc(f['rwby_low'])} of Volume {f['rwby_low_v']}",
        f"back to {pc(f['rwby_last'])}",
        f"most lines in {f['ruby_leads']} of {t['volumes']} volumes",
        f"ties {tie_who.split()[0]} in Volume {tie_v}",
        f"({f['top_pair'][2]} exchanges,",
        f"{f['top_aff'][2]:.1f}\u00d7 more often",
        f"{pc(t['timed_pct'])} of lines get a start time",
        f"all {t['main']} characters with {t['main_min']}+ lines",
    ]
    (first_v, *_), (second_v, *_) = f["not_ruby"]
    expected += [f"out-talks her in Volume {first_v}", f"in Volume {second_v}, and she ties"]
    missing = [phrase for phrase in expected if phrase not in readme]
    assert not missing, f"README.md no longer matches the data: {missing}"

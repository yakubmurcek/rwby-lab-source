"""Who said what: the wiki parser's text cleaning and speaker ids, and how the aligner fills untimed lines."""

import pytest

from pipeline.align import MAX_GUESS_GAP_S, fill_gaps
from pipeline.parse_wiki import canon, clean, merge_case_variants, parse_episode, speakers


@pytest.mark.parametrize(
    ("raw", "spoken"),
    [
        ("Hello there.", "Hello there."),
        ("''(sighs)'' Fine.", "Fine."),
        ("I [[Dust|dust]] you (laughing) twice.", "I dust you twice."),
        ("Wait<ref>Volume 2 commentary</ref>!", "Wait!"),
        ("'''Loud''' and ''soft''.", "Loud and soft."),
        ("{{Note|x}}  spaced   out ", "spaced out"),
    ],
)
def test_clean_keeps_only_the_spoken_words(raw, spoken):
    assert clean(raw) == spoken


@pytest.mark.parametrize(
    ("label", "shown", "people"),
    [
        ("Ruby", "Ruby", ["Ruby"]),
        ("Ruby & Weiss", "Ruby & Weiss", ["Ruby", "Weiss"]),
        ("Ruby, Weiss and Blake:", "Ruby, Weiss and Blake", ["Ruby", "Weiss", "Blake"]),
        ("Everyone", "Everyone", []),  # a group names nobody
        ("[[Atlesian Knight|Knight]] (radio)", "Knight", ["Knight"]),
    ],
)
def test_speakers_splits_a_label_into_people(label, shown, people):
    assert speakers(label, {}) == (shown, people)


def test_speakers_remembers_where_a_name_links():
    links: dict[str, str] = {}
    speakers("[[Minor Characters#Guard|Guard]]", links)
    assert links == {"Guard": "Minor Characters#Guard"}


@pytest.mark.parametrize(
    ("label", "links", "who"),
    [
        ("Ruby", {}, "Ruby Rose"),  # the cast's first name
        ("Ruby Rose", {}, "Ruby Rose"),  # already the full name
        ("Goodwitch", {}, "Glynda Goodwitch"),
        ("Ozma", {}, "Ozpin"),  # one id across incarnations
        ("Narrator", {}, None),  # dropped
        ("Weiss Schnee", {}, "Weiss Schnee"),
        ("Blake Belladonna Jr", {}, "Blake Belladonna Jr"),  # three words: not the cast member
        ("Old Man", {"Old Man": "Ozpin"}, "Ozpin"),  # a label that links to a cast page
        ("Guard 1", {"Guard 1": "Minor Characters#Guards"}, "Guard 1"),  # walk-ons keep their label
        ("Shopkeeper", {}, "Shopkeeper"),
    ],
)
def test_canon_gives_one_id_per_character(label, links, who):
    assert canon(label, links) == who


def test_case_variants_merge_into_the_common_spelling():
    lines = [{"who": ["Mistral Pilot"]}, {"who": ["Mistral Pilot"]}, {"who": ["Mistral PIlot", "Ruby Rose"]}]
    merge_case_variants(lines)
    assert [ln["who"] for ln in lines] == [["Mistral Pilot"], ["Mistral Pilot"], ["Mistral Pilot", "Ruby Rose"]]


def test_parse_episode_numbers_lines_and_scenes():
    text = "'''Ruby:''' Hi!\n'''Narrator:''' Meanwhile.\n----\n'''Weiss''': Hello.\n''Just a direction.''"
    lines = parse_episode({"vol": 1, "ep": 2, "text": text})
    assert [(ln["i"], ln["sc"], ln["who"], ln["text"]) for ln in lines] == [
        (0, 0, ["Ruby Rose"], "Hi!"),
        (1, 1, ["Weiss Schnee"], "Hello."),
    ]


def test_fill_gaps_interpolates_only_between_close_matches():
    far = MAX_GUESS_GAP_S + 10
    assert fill_gaps([10.0, None, 20.0]) == [10.0, 15.0, 20.0]
    assert fill_gaps([10.0, None, 10.0 + far]) == [10.0, None, 10.0 + far]  # too far apart to guess
    assert fill_gaps([None, 10.0, None]) == [None, 10.0, None]  # no neighbour on one side
    assert fill_gaps([50.0, 30.0, 60.0]) == [50.0, 55.0, 60.0]  # 30 s is out of order: dropped, then guessed

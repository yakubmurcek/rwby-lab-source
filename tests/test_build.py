"""The build's helpers, on hand-made lines."""

from pathlib import Path

from pipeline.build import main
from pipeline.build.corpus import Corpus, Line
from pipeline.build.quiz import build_quiz
from pipeline.build.story import story_facts, volume_row
from pipeline.build.voices import is_phrase, truncate


def line(v: int, e: int, i: int, who: list[str], text: str) -> Line:
    return {"v": v, "e": e, "i": i, "sc": 0, "who": who, "shown": who[0].split()[0], "text": text}


def test_truncate_ends_with_an_ellipsis_at_the_limit():
    assert truncate("short", 10) == "short"
    cut = truncate("a" * 20, 10)
    assert cut == "a" * 9 + "…"
    assert len(cut) == 10


def test_phrase_filter_drops_stutters_names_fillers_and_overlaps():
    assert is_phrase("i promise you", [])
    assert not is_phrase("i i", [])
    assert not is_phrase("uh uh", [])
    assert not is_phrase("ruby weiss", [])
    assert not is_phrase("promise you", ["i promise you"])


def test_corpus_main_cast_and_time_lookup():
    lines = [line(1, 1, k, ["Ruby Rose"], "Hi there.") for k in range(40)] + [line(1, 1, 40, ["Guard 1"], "Halt.")]
    corpus = Corpus(lines=lines, times={"1-1": [float(k) for k in range(40)]}, titles={}, pages={})
    assert corpus.main == ["Ruby Rose"]
    assert corpus.time_of(lines[3]) == 3.0
    assert corpus.time_of(lines[40]) is None  # past the end of the episode's times


def test_volume_row_shares_cover_every_credit():
    lines = [
        line(2, 1, 0, ["Ruby Rose"], "a"),
        line(2, 1, 1, ["Ruby Rose", "Jaune Arc"], "b"),
        line(2, 1, 2, ["Guard 1"], "c"),
        line(2, 1, 3, ["guard 1"], "d"),
    ]
    row = volume_row(2, Corpus(lines=lines, times={}, titles={}, pages={}))
    assert row["share"]["rwby"] == 0.4  # 2 of 5 credits
    assert row["share"]["jnpr"] == 0.2
    assert row["share"]["other"] == 0.4
    assert row["speakers"] == 3  # case variants of a label are one speaker
    assert row["top"][0] == ["Ruby Rose", 2]


def test_story_facts_name_volumes_the_lead_does_not_win():
    def row(v, top):
        return {"v": v, "speakers": 10 + v, "share": {"rwby": 0.5 - v / 100}, "top": top}

    rows = [
        row(1, [["Ruby Rose", 9], ["Jaune Arc", 5]]),
        row(2, [["Jaune Arc", 7], ["Ruby Rose", 6]]),
        row(3, [["Ruby Rose", 4], ["Yang Xiao Long", 4]]),
        row(4, [["Salem", 8], ["Cinder Fall", 2]]),
        row(5, [["Weiss Schnee", 5], ["Ruby Rose", 5]]),  # a tie listed with the other character first
    ]
    pair = {"a": "Ruby Rose", "b": "Weiss Schnee", "n": 50, "lift": 1.2, "aff": True}
    facts = story_facts(rows, [pair])
    assert facts["ruby_leads"] == 1
    assert facts["ruby_ties"] == [[3, "Yang Xiao Long"], [5, "Weiss Schnee"]]
    assert facts["not_ruby"] == [[2, "Jaune Arc", 7, 6], [4, "Salem", 8, None]]
    assert facts["rwby_low_v"] == 5
    assert facts["speakers_max_v"] == 5


def test_quiz_is_half_team_rwby_and_only_short_single_speaker_lines():
    words = "one two three four five six seven eight"
    team = [line(1, 1, k, ["Ruby Rose"], words) for k in range(300)]
    rest = [line(1, 2, k, ["Jaune Arc"], words) for k in range(300)]
    duet = [line(1, 3, 0, ["Ruby Rose", "Jaune Arc"], words)]
    stutter = [line(1, 3, 1, ["Ruby Rose"], "I-I " + words)]
    quiz = build_quiz(Corpus(lines=team + rest + duet + stutter, times={}, titles={}, pages={}))
    speakers = [r[3] for r in quiz["rows"]]
    assert len(speakers) == 240
    assert speakers.count("Ruby Rose") == speakers.count("Jaune Arc") == 120
    assert all(not r[4].startswith("I-I") for r in quiz["rows"])


def test_committed_data_is_what_the_pipeline_builds(tmp_path):
    """The page data is exactly what the committed code makes from the committed lines: no hand edit, no stale build."""
    main(tmp_path)
    shipped = Path(__file__).resolve().parent.parent / "web/data"
    for built in sorted(tmp_path.glob("*.json")):
        assert built.read_bytes() == (shipped / built.name).read_bytes(), (
            f"web/data/{built.name} is stale: npm run build-data"
        )

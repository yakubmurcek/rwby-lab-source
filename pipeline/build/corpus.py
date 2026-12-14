"""The lines and what more than one builder needs from them: the main cast, volumes, episodes, times."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import TypedDict

ROOT = Path(__file__).resolve().parent.parent.parent
MAIN_MIN = 40  # "main characters": everyone with at least this many lines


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

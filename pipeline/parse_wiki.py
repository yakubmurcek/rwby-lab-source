#!/usr/bin/env python3
"""Turn cached wiki transcripts into data/lines.json: one row per spoken line with a canonical speaker id."""

from __future__ import annotations

import collections
import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent

LABEL = re.compile(r"^'''(.+?)'''\s*(.*)$")
LINK = re.compile(r"\[\[([^\]|]+)\|?([^\]]*)\]\]")
QUAL = re.compile(r"\s*\((?:[^)]*)\)\s*")
GROUP = {
    "everyone",
    "all",
    "both",
    "crowd",
    "students",
    "together",
    "audience",
    "team rwby",
    "team jnpr",
    "rwby",
    "jnpr",
    "group",
    "others",
    "soldiers",
    "the group",
    "everyone else",
    "all four",
}
# Display name -> canonical full name (first name as used in transcripts); only for the cast that matters.
CANON = {
    "Ruby": "Ruby Rose",
    "Weiss": "Weiss Schnee",
    "Blake": "Blake Belladonna",
    "Yang": "Yang Xiao Long",
    "Jaune": "Jaune Arc",
    "Nora": "Nora Valkyrie",
    "Ren": "Lie Ren",
    "Pyrrha": "Pyrrha Nikos",
    "Penny": "Penny Polendina",
    "Qrow": "Qrow Branwen",
    "Ozpin": "Ozpin",
    "Oscar": "Oscar Pine",
    "Sun": "Sun Wukong",
    "Neptune": "Neptune Vasilias",
    "Cinder": "Cinder Fall",
    "Emerald": "Emerald Sustrai",
    "Mercury": "Mercury Black",
    "Roman": "Roman Torchwick",
    "Neo": "Neopolitan",
    "Salem": "Salem",
    "Ironwood": "James Ironwood",
    "Winter": "Winter Schnee",
    "Jacques": "Jacques Schnee",
    "Whitley": "Whitley Schnee",
    "Willow": "Willow Schnee",
    "Clover": "Clover Ebi",
    "Robyn": "Robyn Hill",
    "Oobleck": "Bartholomew Oobleck",
    "Port": "Peter Port",
    "Glynda": "Glynda Goodwitch",
    "Goodwitch": "Glynda Goodwitch",
    "Watts": "Arthur Watts",
    "Tyrian": "Tyrian Callows",
    "Hazel": "Hazel Rainart",
    "Raven": "Raven Branwen",
    "Taiyang": "Taiyang Xiao Long",
    "Adam": "Adam Taurus",
    "Ghira": "Ghira Belladonna",
    "Kali": "Kali Belladonna",
    "Pietro": "Pietro Polendina",
    "Marrow": "Marrow Amin",
    "Harriet": "Harriet Bree",
    "Elm": "Elm Ederne",
    "Vine": "Vine Zeki",
    "Maria": "Maria Calavera",
    "Lionheart": "Leonardo Lionheart",
    "Cardin": "Cardin Winchester",
    "Klein": "Klein Sieben",
    "Neon": "Neon Katt",
    "May": "May Marigold",
    "Fiona": "Fiona Thyme",
    "Coco": "Coco Adel",
    "Velvet": "Velvet Scarlatina",
    "Ilia": "Ilia Amitola",
    "Corsac": "Corsac Albain",
    "Fennec": "Fennec Albain",
    "Sienna": "Sienna Khan",
    "Vernal": "Vernal",
    "Torchwick": "Roman Torchwick",
    "Jinn": "Jinn",
    "Little": "Little",
    "Jabberwalker": "Jabberwalker",
    "Cat": "The Cat",
    "Curious Cat": "The Cat",
    "Mad Hatter": "The Hatter",
    "Hatter": "The Hatter",
    "Red Queen": "The Red Queen",
    "Summer": "Summer Rose",
    "Lady in the Shoe": "Lady in the Shoe",
    "Ace-Ops": None,
    "Narrator": None,
    "Zwei": "Zwei",
    "Flynt": "Flynt Coal",
    "Tukson": "Tukson",
    "Junior": "Hei Xiong",
    "Kali Belladonna": "Kali Belladonna",
    "Saphron": "Saphron Cotta-Arc",
    "Terra": "Terra Cotta-Arc",
    "Cordovin": "Caroline Cordovin",
    "Joanna": "Joanna Greenleaf",
    "Leonardo": "Leonardo Lionheart",
    "Shay": "Shay D. Mann",
    "Henry": "Henry Marigold",
    "Li": "Li Ren",
    "Brother of Light": "God of Light",
    "God of Light": "God of Light",
    "God of Darkness": "God of Darkness",
    "Ozma": "Ozpin",
}
ALIAS_FULL = {v: v for v in CANON.values() if v}


def clean(s: str) -> str:
    """The spoken text of a transcript line: wiki markup, references and stage directions removed."""
    s = re.sub(r"<ref[^>]*?/>|<ref.*?</ref>", "", s, flags=re.S)
    s = re.sub(r"\{\{.*?\}\}", "", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = LINK.sub(lambda m: m.group(2) or m.group(1), s)
    s = re.sub(r"\(\s*''.*?''\s*\)", " ", s)  # (''stage direction'')
    s = re.sub(r"\([^)]*\)", " ", s)  # bare parentheticals (laughing)
    s = re.sub(r"^\s*''[^']+''\s*", " ", s)  # a leading italic direction
    s = s.replace("'''", "").replace("''", "")
    return re.sub(r"\s+", " ", s).strip()


def speakers(raw: str, linkmap: dict[str, str]) -> tuple[str, list[str]]:
    """The label as shown and the people it names ("Ruby & Weiss" is two); group labels name nobody.

    Records each linked display name's wiki page in `linkmap`, so a later bare "Guard" can follow the same link."""
    raw = raw.strip().rstrip(":").strip()
    for m in LINK.finditer(raw):
        disp = (m.group(2) or m.group(1)).strip()
        linkmap.setdefault(QUAL.sub("", disp).strip(), m.group(1).strip())
    name = QUAL.sub(" ", LINK.sub(lambda m: m.group(2) or m.group(1), raw)).strip().rstrip(":").strip()
    parts = re.split(r"\s*(?:,|&|\band\b|/)\s*", name)
    out = []
    for part in parts:
        p = part.strip()
        if not p or p.lower() in GROUP:
            continue
        out.append(p)
    return name, out


def canon(p: str, linkmap: dict[str, str]) -> str | None:
    """One id per character: the cast's full names, a linked page's name, or the label itself for walk-on roles.

    None drops the line's speaker (the narrator, the Ace-Ops as a group)."""
    if p in CANON:
        return CANON[p]
    if p in ALIAS_FULL:
        return p
    t = linkmap.get(p)
    if t and t != p and t in ALIAS_FULL:
        return t
    full = CANON.get(p.split(maxsplit=1)[0])
    if full and full.startswith(p.split(maxsplit=1)[0]):  # "Ruby Rose" style: a cast first name plus a surname
        return full if len(p.split()) == 2 else p  # noqa: PLR2004 ("First Last")
    if t and t.startswith("Minor Characters"):
        return p
    return t if (t and t != "Narrator") else p


def parse_episode(ep: dict[str, Any]) -> list[dict[str, Any]]:
    """Every spoken line of one cached episode page, in order, with its scene number."""
    linkmap: dict[str, str] = {}
    out: list[dict[str, Any]] = []
    scene = 0
    for raw in ep["text"].splitlines():
        if raw.startswith("----"):
            scene += 1
        m = LABEL.match(raw.strip())
        if not m:
            continue
        label, rest = m.group(1), m.group(2)
        if label.endswith(":"):
            label = label[:-1]
        elif rest.startswith(":"):
            rest = rest[1:]
        else:
            continue
        shown, people = speakers(label, linkmap)
        text = clean(rest)
        if not text or not people:
            continue
        ids = [c for c in (canon(p, linkmap) for p in people) if c]
        if ids:
            out.append(
                {"v": ep["vol"], "e": ep["ep"], "i": len(out), "sc": scene, "who": ids, "shown": shown, "text": text}
            )
    return out


def merge_case_variants(lines: list[dict[str, Any]]) -> None:
    """Walk-on names that differ only in letter case ("Mistral PIlot") become the spelling used most often."""
    said = collections.Counter(who for ln in lines for who in ln["who"])
    spelling: dict[str, str] = {}
    for who, _ in said.most_common():
        spelling.setdefault(who.casefold(), who)
    for ln in lines:
        ln["who"] = [spelling[who.casefold()] for who in ln["who"]]


def main() -> None:
    wiki = json.loads((ROOT / "data/raw/wiki.json").read_text())
    lines = [
        ln for _, ep in sorted(wiki.items(), key=lambda kv: (kv[1]["vol"], kv[1]["ep"])) for ln in parse_episode(ep)
    ]
    merge_case_variants(lines)
    (ROOT / "data/lines.json").write_text(json.dumps(lines, ensure_ascii=False))
    stats = collections.Counter(who for ln in lines for who in ln["who"])
    print(len(lines), "lines,", len(stats), "speakers")
    print(stats.most_common(45))


if __name__ == "__main__":
    main()

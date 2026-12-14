#!/usr/bin/env python3
"""Turn cached wiki transcripts into data/lines.json: one row per spoken line with a canonical speaker id."""

import collections
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
wiki = json.loads((ROOT / "data/raw/wiki.json").read_text())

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


def clean(s):
    s = re.sub(r"<ref[^>]*?/>|<ref.*?</ref>", "", s, flags=re.S)
    s = re.sub(r"\{\{.*?\}\}", "", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = LINK.sub(lambda m: m.group(2) or m.group(1), s)
    s = re.sub(r"\(\s*''.*?''\s*\)", " ", s)  # (''stage direction'')
    s = re.sub(r"\([^)]*\)", " ", s)  # bare parentheticals (laughing)
    s = re.sub(r"^\s*''[^']+''\s*", " ", s)  # a leading italic direction
    s = s.replace("'''", "").replace("''", "")
    return re.sub(r"\s+", " ", s).strip()


def speakers(raw, linkmap):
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


def canon(p, linkmap):
    if p in CANON:
        return CANON[p]
    if p in ALIAS_FULL:
        return p
    t = linkmap.get(p)
    if t and t != p and t in ALIAS_FULL:
        return t
    first = p.split()[0]
    if first in CANON and CANON[first] and CANON[first].startswith(first) and p.startswith(CANON[first].split()[0]):
        return CANON[first] if p in (CANON[first], first) or len(p.split()) == 2 else p  # noqa: PLR2004 ("First Last")
    if t and t.startswith("Minor Characters"):
        return p
    return t if (t and t not in ("Narrator",)) else p


lines = []
stats = collections.Counter()
for _, ep in sorted(wiki.items(), key=lambda kv: (kv[1]["vol"], kv[1]["ep"])):
    linkmap = {}
    idx = 0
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
        ids = []
        for p in people:
            c = canon(p, linkmap)
            if c:
                ids.append(c)
        if not ids:
            continue
        lines.append({"v": ep["vol"], "e": ep["ep"], "i": idx, "sc": scene, "who": ids, "shown": shown, "text": text})
        idx += 1
        for c in ids:
            stats[c] += 1

(ROOT / "data/lines.json").write_text(json.dumps(lines, ensure_ascii=False))
print(len(lines), "lines,", len(stats), "speakers")
print(stats.most_common(45))

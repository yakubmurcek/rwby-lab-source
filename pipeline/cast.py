"""Reference data about the cast: colours, the names a line can use for someone, and the show's sides.

Everything here is hand-curated knowledge of the show, kept apart from the measures so a reader can check it.
"""

import re

# Character colours (from their canon palettes); everyone else gets NEUTRAL.
COLOR: dict[str, str] = {
    "Ruby Rose": "#d7263d",
    "Weiss Schnee": "#bfe3f5",
    "Blake Belladonna": "#8a6fd1",
    "Yang Xiao Long": "#f2c230",
    "Jaune Arc": "#e8d27a",
    "Nora Valkyrie": "#f06aa6",
    "Lie Ren": "#3fa46a",
    "Pyrrha Nikos": "#d4642c",
    "Penny Polendina": "#7fd36b",
    "Qrow Branwen": "#a5434d",
    "Ozpin": "#4f9a5b",
    "Oscar Pine": "#7aa95c",
    "Sun Wukong": "#f0a030",
    "Neptune Vasilias": "#4aa3df",
    "Cinder Fall": "#e0742a",
    "Emerald Sustrai": "#2fbf8f",
    "Mercury Black": "#9aa0a6",
    "Roman Torchwick": "#e88b3a",
    "Salem": "#b3132b",
    "James Ironwood": "#c8cdd3",
    "Winter Schnee": "#e6eef5",
    "Jacques Schnee": "#8fa7bf",
    "Whitley Schnee": "#a9bfd6",
    "Raven Branwen": "#c0303a",
    "Maria Calavera": "#c9a26b",
    "Taiyang Xiao Long": "#e0a95a",
    "Adam Taurus": "#b0222c",
    "Arthur Watts": "#8c6b4a",
    "Tyrian Callows": "#9d4bd1",
    "Hazel Rainart": "#7a6a55",
    "Clover Ebi": "#4caf50",
    "Robyn Hill": "#5fae7a",
    "Glynda Goodwitch": "#9b5fc0",
    "Bartholomew Oobleck": "#6db36b",
    "Peter Port": "#b0563a",
    "The Cat": "#c6a4f0",
    "Jinn": "#5ec2d6",
    "Little": "#d3b38a",
    "Neopolitan": "#f3a6c8",
    "Ilia Amitola": "#d98fb8",
    "Ghira Belladonna": "#6a5aa8",
    "Marrow Amin": "#a3b8c9",
    "Harriet Bree": "#e06c2c",
    "Pietro Polendina": "#9cc36b",
    "Leonardo Lionheart": "#b98d3e",
    "Summer Rose": "#f4f4f4",
}
NEUTRAL = "#9a9284"

# Names a line can use for a character. Matched case-sensitively on the original text, so "under the sun",
# "a trading port" or "winter" the season never count.
NICKNAMES: dict[str, list[str]] = {
    "Ruby Rose": ["Ruby", "Rubes"],
    "Weiss Schnee": ["Weiss", "Ice Queen", "Snow Angel"],
    "Blake Belladonna": ["Blake"],
    "Yang Xiao Long": ["Yang"],
    "Jaune Arc": ["Jaune", "Vomit Boy"],
    "Nora Valkyrie": ["Nora"],
    "Lie Ren": ["Ren"],
    "Pyrrha Nikos": ["Pyrrha"],
    "Penny Polendina": ["Penny"],
    "Qrow Branwen": ["Qrow", "Uncle Qrow"],
    "Ozpin": ["Ozpin", "Oz"],
    "Oscar Pine": ["Oscar"],
    "Sun Wukong": ["Sun"],
    "Neptune Vasilias": ["Neptune"],
    "Cinder Fall": ["Cinder"],
    "Emerald Sustrai": ["Emerald"],
    "Mercury Black": ["Mercury"],
    "Roman Torchwick": ["Roman", "Torchwick"],
    "Salem": ["Salem"],
    "James Ironwood": ["Ironwood", "James"],
    "Winter Schnee": ["Winter"],
    "Raven Branwen": ["Raven"],
    "Jacques Schnee": ["Jacques"],
    "Whitley Schnee": ["Whitley"],
    "Adam Taurus": ["Adam"],
    "Taiyang Xiao Long": ["Taiyang", "Tai"],
    "Maria Calavera": ["Maria"],
    "Clover Ebi": ["Clover"],
    "Robyn Hill": ["Robyn"],
    "Arthur Watts": ["Watts"],
    "Tyrian Callows": ["Tyrian"],
    "Hazel Rainart": ["Hazel"],
    "Glynda Goodwitch": ["Glynda", "Goodwitch"],
    "Summer Rose": ["Summer"],
    "Neopolitan": ["Neo"],
    "Bartholomew Oobleck": ["Oobleck"],
    "Peter Port": ["Port"],
}


def nickname_pattern(names: list[str]) -> re.Pattern[str]:
    """A whole-word, case-sensitive match for any of the names; "<Season> Maiden" is a title, not the person."""
    return re.compile(r"(?<![A-Za-z'-])(?:" + "|".join(map(re.escape, names)) + r")(?![A-Za-z-])(?! Maiden)")


NICKNAME_RE: dict[str, re.Pattern[str]] = {c: nickname_pattern(ns) for c, ns in NICKNAMES.items()}

# Words that are names: left out of the word lists and fingerprints, which would otherwise just list who a
# character talks to.
NAME_WORDS: set[str] = {w.lower() for names in NICKNAMES.values() for n in names for w in n.split()} | {
    "schnee",
    "belladonna",
    "xiao",
    "long",
    "arc",
    "valkyrie",
    "nikos",
    "polendina",
    "branwen",
    "pine",
    "wukong",
    "fall",
    "torchwick",
    "rose",
    "ironwood",
    "ebi",
    "hill",
    "calavera",
    "rainart",
    "callows",
    "goodwitch",
}

# Sounds whose spelling depends on the wiki editor more than on the character; the hesitation dial covers them.
FILLERS: set[str] = {
    *("uh", "um", "uhh", "umm", "oh", "ah", "ahh", "hm", "hmm", "huh", "er", "eh", "heh", "ha", "haha", "hah"),
    *("ow", "oof", "ugh", "whoa", "wha", "mm", "mmm", "aw", "aww", "ooh", "oooh", "pfft", "gah", "hey", "yeah", "wow"),
}

FIRST_PERSON = ("i", "me", "my", "mine", "i'm", "i've", "i'll", "i'd", "myself")
FIRST_PLURAL = ("we", "us", "our", "ours", "we're", "we've", "we'll", "we'd", "ourselves")
SECOND_PERSON = ("you", "your", "you're", "you've", "you'll", "yours")

# The share-of-dialogue chart's sides: (id, label, members). Membership follows the show's own teams and sides.
GROUPS: list[tuple[str, str, list[str]]] = [
    ("rwby", "Team RWBY", ["Ruby Rose", "Weiss Schnee", "Blake Belladonna", "Yang Xiao Long"]),
    ("jnpr", "Team JNPR", ["Jaune Arc", "Nora Valkyrie", "Lie Ren", "Pyrrha Nikos"]),
    (
        "oz",
        "Ozpin's circle",
        [
            *("Ozpin", "Oscar Pine", "Qrow Branwen", "Glynda Goodwitch", "Bartholomew Oobleck", "Peter Port"),
            *("Maria Calavera", "Taiyang Xiao Long", "Summer Rose"),
        ],
    ),
    (
        "atlas",
        "Atlas",
        [
            *("James Ironwood", "Winter Schnee", "Penny Polendina", "Clover Ebi", "Harriet Bree", "Marrow Amin"),
            *("Elm Ederne", "Vine Zeki", "Jacques Schnee", "Whitley Schnee", "Willow Schnee", "Pietro Polendina"),
            "Caroline Cordovin",
        ],
    ),
    (
        "salem",
        "Salem's side",
        [
            *("Salem", "Cinder Fall", "Emerald Sustrai", "Mercury Black", "Hazel Rainart", "Arthur Watts"),
            *("Tyrian Callows", "Roman Torchwick", "Neopolitan", "Adam Taurus", "Leonardo Lionheart"),
        ],
    ),
]
GROUP_OF: dict[str, str] = {c: g for g, _, members in GROUPS for c in members}
OTHER_GROUP = ("other", "Everyone else")
TEAM_RWBY: list[str] = GROUPS[0][2]
LEAD = "Ruby Rose"

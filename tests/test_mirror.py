"""The public source copy's allowlist and leak guard (scripts/mirror.py)."""

import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("mirror", Path(__file__).resolve().parent.parent / "scripts/mirror.py")
assert spec and spec.loader
mirror = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mirror)


def test_allowlist_keeps_code_and_drops_the_script() -> None:
    for name in ("pipeline/build.py", "web/js/main.js", "tests/test_build.py", "README.md", "LICENSE"):
        assert mirror.included(name), name
    for name in (
        "data/lines.json",
        "data/raw/wiki.json",
        "data/times.json",
        "web/data/lines.json",
        "web/data/bonds.json",
        "CLAUDE.md",
        ".github/workflows/check.yml",
        ".husky/pre-push",
    ):
        assert not mirror.included(name), name


def test_traces_catch_machine_paths_and_the_committer_email() -> None:
    pattern = mirror.traces()
    email = mirror.run("git", "config", "user.email").strip()
    # Joined at run time, so this file does not trip the guard when it ships in the copy.
    samples = [
        "/" + "root/work",
        "box.tail1234.ts" + ".net",
        "100" + ".64.1.2",
        "ssh" + " box /" + "opt/x",
        "/" + "srv/x",
    ]
    for text in samples + ([email] if email else []):
        assert pattern.search(text), text
    assert not pattern.search("Atlas and Beacon, 1.0.0, https://rwby.jakubmurcek.com/")
    for shipped in ("scripts/mirror.py", "tests/test_mirror.py"):  # both ship in the copy
        assert not pattern.search((mirror.ROOT / shipped).read_text()), shipped

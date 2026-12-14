"""The private server's parts that need no network or video: byte ranges, start times, clip locks, encoding."""

import subprocess
from pathlib import Path

import pytest

from server import MIN_CLIP_BYTES, clip_lock, encode_clip, find_episodes, parse_range, parse_start


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        (None, None),
        ("bytes=0-", (0, 99)),
        ("bytes=10-19", (10, 19)),
        ("bytes=90-500", (90, 99)),  # an end past the file is clamped
        ("bytes=-10", (90, 99)),  # the last ten bytes
        ("bytes=-500", (0, 99)),
        ("bytes=100-", False),  # starts past the end: 416
        ("bytes=20-10", False),
        ("bytes=-", None),
        ("items=0-10", None),
    ],
)
def test_parse_range(header, expected):
    assert parse_range(header, 100) == expected


def test_find_episodes(tmp_path):
    for name in ("Season 1/RWBY S01E01.mkv", "Season 10/RWBY S10E12.mkv", "Season 1/notes.txt", "Extras/S01E02.mkv"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).touch()
    found = find_episodes(tmp_path)
    assert sorted(found) == ["1-1", "10-12"]
    assert found["10-12"].endswith("RWBY S10E12.mkv")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("0", 0),
        ("1", 0),  # the lead-in never goes below zero
        ("125.7", 123),
        ("-5", None),
        ("abc", None),
        ("inf", None),
        ("nan", None),
        ("1e400", None),  # overflows to inf
        ("99999", None),  # far past any episode
    ],
)
def test_parse_start(raw, expected):
    assert parse_start(raw) == expected


def test_one_lock_per_clip():
    assert clip_lock("1-1_10.mp4") is clip_lock("1-1_10.mp4")
    assert clip_lock("1-1_10.mp4") is not clip_lock("1-1_11.mp4")


def test_empty_encode_is_a_failure_and_leaves_nothing(tmp_path, monkeypatch):
    def fake_ffmpeg(command, check):
        Path(command[-1]).write_bytes(b"x" * 261)  # what ffmpeg writes for a start past the end
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(subprocess, "run", fake_ffmpeg)
    assert not encode_clip("episode.mkv", 5000, tmp_path / "1-1_5000.mp4")
    assert list(tmp_path.iterdir()) == []


def test_good_encode_lands_atomically(tmp_path, monkeypatch):
    def fake_ffmpeg(command, check):
        Path(command[-1]).write_bytes(b"x" * MIN_CLIP_BYTES)
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(subprocess, "run", fake_ffmpeg)
    out = tmp_path / "1-1_10.mp4"
    assert encode_clip("episode.mkv", 10, out)
    assert [p.name for p in tmp_path.iterdir()] == [out.name]

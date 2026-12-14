"""The private server: byte ranges, start times, clip locks, encoding, and its routes over real HTTP (no video)."""

import json
import subprocess
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from server import (
    MIN_CLIP_BYTES,
    Handler,
    clip_lock,
    encode_clip,
    find_episodes,
    line_times,
    parse_range,
    parse_start,
)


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
    def fake_ffmpeg(command, check, timeout):
        Path(command[-1]).write_bytes(b"x" * 261)  # what ffmpeg writes for a start past the end
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(subprocess, "run", fake_ffmpeg)
    assert not encode_clip("episode.mkv", 5000, tmp_path / "1-1_5000.mp4")
    assert list(tmp_path.iterdir()) == []


def test_good_encode_lands_atomically(tmp_path, monkeypatch):
    def fake_ffmpeg(command, check, timeout):
        Path(command[-1]).write_bytes(b"x" * MIN_CLIP_BYTES)
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(subprocess, "run", fake_ffmpeg)
    out = tmp_path / "1-1_10.mp4"
    assert encode_clip("episode.mkv", 10, out)
    assert [p.name for p in tmp_path.iterdir()] == [out.name]


def test_line_times_round_like_the_page(tmp_path):
    rows = [
        [1, 1, 0, "Ruby Rose", "Hi.", 10.5],
        [1, 1, 1, "Weiss Schnee", "No.", 11.49],
        [1, 2, 0, "Yang", "Eh.", None],
    ]
    (tmp_path / "lines.json").write_text(json.dumps({"rows": rows}))
    assert line_times(tmp_path / "lines.json") == {"1-1": {11}}  # Math.round(10.5) is 11, Math.round(11.49) 11
    assert line_times(tmp_path / "missing.json") == {}


@pytest.fixture
def server():
    """The real handler on a free port, with one known episode (no file behind it) and one line time."""
    Handler.episodes, Handler.times = {"1-1": "/nonexistent.mkv"}, {"1-1": {30}}
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    Handler.episodes, Handler.times = {}, {}


def status(url: str) -> int:
    try:
        with urllib.request.urlopen(url) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code


def test_edition_says_clips_and_search(server):
    with urllib.request.urlopen(f"{server}/edition.json") as response:
        assert json.load(response) == {"clips": True, "search": True}


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("ep=9-99&t=30", 404),  # unknown episode
        ("ep=1-1&t=31", 404),  # no line starts there: never encoded, so the cache can't be filled
        ("ep=1-1&t=abc", 400),
        ("ep=1-1&t=-4", 400),
    ],
)
def test_clip_refuses_what_no_line_asks_for(server, query, expected):
    assert status(f"{server}/clip?{query}") == expected


def test_clip_encode_failure_is_an_error_not_a_hang(server, monkeypatch):
    monkeypatch.setattr("server.encode_clip", lambda *_: False)
    assert status(f"{server}/clip?ep=1-1&t=30") == 500


def test_path_traversal_stays_in_web(server):
    assert status(f"{server}/../server.py") == 404
    assert status(f"{server}/%2e%2e/server.py") == 404


def test_hung_encode_times_out_and_leaves_nothing(tmp_path, monkeypatch):
    def hung_ffmpeg(command, check, timeout):
        raise subprocess.TimeoutExpired(command, timeout)

    monkeypatch.setattr(subprocess, "run", hung_ffmpeg)
    out = tmp_path / "1-1_0.mp4"
    assert encode_clip("in.mkv", 0, out) is False
    assert list(tmp_path.iterdir()) == []

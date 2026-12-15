#!/usr/bin/env python3
"""RWBY Voice Lab server for the private (tailnet) edition.

Serves the page in web/, answers /edition.json so the page turns on clips and full-line search, and /clip, which
cuts a short H.264 clip out of an episode so any phone browser can play it (the archive is HEVC in MKV, which Safari
and most Chromes can't play). Clips are cached on disk, so each moment is encoded once.

Environment: PORT (4870), HOST (127.0.0.1), RWBY_VIDEOS (the episode folder; no clips without it),
RWBY_CLIPS (the clip cache).
"""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
import tempfile
import threading
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import ClassVar, Literal
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent
VIDEOS = os.environ.get("RWBY_VIDEOS", "")  # the episode folder; unset means no clips
CACHE = Path(os.environ.get("RWBY_CLIPS", "/var/cache/rwby-lab"))
CLIP_SECONDS = 16
LEAD_IN_SECONDS = 2  # start a little before the line
EDITION = b'{"clips": true, "search": true}'
ENCODE_SLOTS = threading.Semaphore(2)  # at most two ffmpeg encodes at once
MAX_START_SECONDS = 2 * 3600  # longer than any episode; refuses absurd start times
ENCODE_TIMEOUT_SECONDS = 120  # a 16 s clip takes a few seconds; a hung ffmpeg must not hold a slot for good
MIN_CLIP_BYTES = 10_000  # ffmpeg exits 0 with a ~300-byte empty MP4 when the start is past the end
_clip_locks: dict[str, threading.Lock] = {}
_clip_locks_guard = threading.Lock()


def find_episodes(folder: Path) -> dict[str, str]:
    """Map "volume-episode" to its video file, from names such as "Season 3/RWBY S03E07.mkv"."""
    episodes = {}
    for f in folder.glob("Season */*.mkv"):
        if m := re.search(r"S(\d+)E(\d+)", f.name):
            episodes[f"{int(m.group(1))}-{int(m.group(2))}"] = str(f)
    return episodes


def line_times(path: Path) -> dict[str, set[int]]:
    """The whole seconds at which a timed line starts, per "volume-episode", from the full script web/data/lines.json.

    The page asks for a clip at a line's time rounded to whole seconds (JavaScript's Math.round); only those
    moments may be encoded, so nobody can fill the cache by asking for every second of every episode.
    """
    rows = json.loads(path.read_text())["rows"] if path.exists() else []
    times: dict[str, set[int]] = {}
    for v, e, *_rest, t in rows:
        if t is not None:
            times.setdefault(f"{v}-{e}", set()).add(math.floor(t + 0.5))
    return times


def parse_range(header: str | None, size: int) -> tuple[int, int] | Literal[False] | None:
    """The byte range a Range header asks for, as (start, end) inclusive.

    None means no usable range (send the whole file); False means it cannot be satisfied (416).
    """
    m = re.match(r"bytes=(\d*)-(\d*)$", (header or "").strip())
    if not m or not (m.group(1) or m.group(2)):
        return None
    if m.group(1):
        start = int(m.group(1))
        end = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
    else:  # bytes=-N: the last N bytes
        start, end = max(0, size - int(m.group(2))), size - 1
    return (start, end) if start <= end else False


def parse_start(raw: str) -> int | None:
    """The clip start in whole seconds for a `t` query value, a little before the line; None if `t` is unusable."""
    try:
        seconds = float(raw)
    except ValueError:
        return None
    if not math.isfinite(seconds) or not 0 <= seconds <= MAX_START_SECONDS:
        return None
    return max(0, int(seconds) - LEAD_IN_SECONDS)


def clip_lock(name: str) -> threading.Lock:
    """One lock per clip file, so two requests for the same moment never encode it twice at once."""
    with _clip_locks_guard:
        return _clip_locks.setdefault(name, threading.Lock())


def encode_clip(source: str, start: int, out: Path) -> bool:
    """Cut CLIP_SECONDS from `source` at `start` into a phone-friendly MP4 at `out`.

    Writes to a unique temporary file and renames it into place, so a reader never sees a half-written clip and a
    failed or empty encode leaves nothing behind.
    """
    fd, name = tempfile.mkstemp(dir=out.parent, prefix=f".{out.stem}-", suffix=".mp4")
    os.close(fd)
    tmp = Path(name)
    # fmt: off
    command = [
        "ffmpeg", "-v", "error", "-y", "-ss", str(start), "-t", str(CLIP_SECONDS), "-i", source,
        "-vf", "scale=-2:540", "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
        "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(tmp),
    ]
    # fmt: on
    try:
        try:
            result = subprocess.run(command, check=False, timeout=ENCODE_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:  # run() has already killed ffmpeg
            return False
        if result.returncode or tmp.stat().st_size < MIN_CLIP_BYTES:
            return False
        tmp.chmod(0o644)  # mkstemp makes it owner-only
        tmp.replace(out)
        return True
    finally:
        tmp.unlink(missing_ok=True)


class Handler(SimpleHTTPRequestHandler):
    episodes: ClassVar[dict[str, str]] = {}  # filled once by main()
    times: ClassVar[dict[str, set[int]]] = {}  # the moments a clip may start at, filled once by main()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT / "web"), **kwargs)

    def end_headers(self):
        if self.path.startswith("/data/"):
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/edition.json":
            self.send_bytes(EDITION, "application/json", cache="no-cache")
        elif url.path == "/clip":
            self.send_clip(parse_qs(url.query))
        else:
            super().do_GET()

    def send_bytes(self, body: bytes, content_type: str, cache: str) -> None:
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.end_headers()
        self.wfile.write(body)

    def send_clip(self, query: dict[str, list[str]]) -> None:
        episode = query.get("ep", [""])[0]
        raw = query.get("t", ["0"])[0]
        start = parse_start(raw)
        if start is None:
            return self.send_error(HTTPStatus.BAD_REQUEST, "t must be a number of seconds within an episode")
        if episode not in self.episodes:
            return self.send_error(HTTPStatus.NOT_FOUND, "unknown episode")
        if math.floor(float(raw) + 0.5) not in self.times.get(episode, ()):
            return self.send_error(HTTPStatus.NOT_FOUND, "no line starts at that time")
        out = CACHE / f"{episode}_{start}.mp4"
        if not out.exists():  # checked again under the lock, so a cached clip never waits behind an encode
            with clip_lock(out.name), ENCODE_SLOTS:
                if not out.exists() and not encode_clip(self.episodes[episode], start, out):
                    return self.send_error(HTTPStatus.INTERNAL_SERVER_ERROR, "encode failed")
        return self.send_file_range(out)

    def send_file_range(self, path: Path) -> None:
        """Send a file, honouring a single byte range so video players can seek."""
        size = path.stat().st_size
        span = parse_range(self.headers.get("Range"), size)
        if span is False:
            self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
            self.send_header("Content-Range", f"bytes */{size}")
            self.end_headers()
            return
        start, end = span or (0, size - 1)
        if span:
            self.send_response(HTTPStatus.PARTIAL_CONTENT)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Cache-Control", "max-age=86400")
        self.end_headers()
        with path.open("rb") as f:
            f.seek(start)
            self.wfile.write(f.read(end - start + 1))

    def log_request(self, code="-", size="-"):
        pass  # quiet: systemd's journal only needs startup and errors (send_error still logs through log_message)


def main() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    Handler.episodes = find_episodes(Path(VIDEOS)) if VIDEOS else {}
    Handler.times = line_times(ROOT / "web/data/lines.json")
    port = int(os.environ.get("PORT", "4870"))
    host = os.environ.get("HOST", "127.0.0.1")
    print(f"RWBY Voice Lab on http://{host}:{port} ({len(Handler.episodes)} episodes)", flush=True)
    ThreadingHTTPServer((host, port), Handler).serve_forever()


if __name__ == "__main__":
    main()

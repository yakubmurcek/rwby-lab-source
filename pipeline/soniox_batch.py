#!/usr/bin/env python3
"""Word timestamps for every episode via Soniox async (English, no diarization; ~$0.10/audio hour).
Usage: SONIOX_API_KEY=... soniox_batch.py AUDIO_DIR OUT_DIR   (skips finished episodes; safe to rerun)"""

import contextlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

API = "https://api.soniox.com/v1"
key = os.environ.get("SONIOX_API_KEY") or sys.exit("SONIOX_API_KEY is not set")
SERVER_ERROR = 500
TERMS = [
    "Ruby",
    "Weiss",
    "Blake",
    "Yang",
    "Jaune",
    "Nora",
    "Ren",
    "Pyrrha",
    "Penny",
    "Qrow",
    "Ozpin",
    "Oscar",
    "Salem",
    "Cinder",
    "Emerald",
    "Mercury",
    "Torchwick",
    "Ironwood",
    "Winter",
    "Oobleck",
    "Glynda",
    "Grimm",
    "Huntsman",
    "Huntress",
    "Beacon",
    "Vale",
    "Atlas",
    "Mantle",
    "Mistral",
    "Haven",
    "Vacuo",
    "Menagerie",
    "Remnant",
    "Aura",
    "Semblance",
    "Dust",
    "White Fang",
    "Schnee",
    "Belladonna",
    "Xiao Long",
    "Branwen",
    "Crescent Rose",
    "Myrtenaster",
]


def req(method: str, path: str, body: Any = None, ctype: str = "application/json", retries: int = 4) -> dict[str, Any]:
    h = {"Authorization": f"Bearer {key}"}
    if body is not None:
        h["Content-Type"] = ctype
        if ctype == "application/json":
            body = json.dumps(body).encode()
    for a in range(retries + 1):
        try:
            with urllib.request.urlopen(
                urllib.request.Request(API + path, data=body, method=method, headers=h), timeout=900
            ) as r:
                d = r.read()
                return json.loads(d) if d else {}
        except urllib.error.HTTPError as e:
            if e.code < SERVER_ERROR or a == retries:
                raise RuntimeError(f"{method} {path}: {e.code} {e.read()[:300]}") from e
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if a == retries:
                raise
        time.sleep(5 * 2**a)
    raise RuntimeError(f"{method} {path}: no attempts made")  # only when retries < 0


def one(audio, out):
    dst = out / (audio.stem + ".json")
    if dst.exists():
        return audio.stem, "skip"
    b = "----S" + uuid.uuid4().hex
    body = (
        (
            f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="{audio.name}"\r\n'
            f"Content-Type: audio/mp4\r\n\r\n"
        ).encode()
        + audio.read_bytes()
        + f"\r\n--{b}--\r\n".encode()
    )
    fid = req("POST", "/files", body, f"multipart/form-data; boundary={b}", retries=2)["id"]
    tid = req(
        "POST",
        "/transcriptions",
        {
            "model": "stt-async-v5",
            "file_id": fid,
            "language_hints": ["en"],
            "context": {"general": [{"key": "domain", "value": "RWBY animated series dialogue"}], "terms": TERMS},
            "client_reference_id": "rwby-" + audio.stem,
        },
        retries=0,
    )["id"]
    while (st := req("GET", f"/transcriptions/{tid}"))["status"] not in ("completed", "error"):
        time.sleep(8)
    if st["status"] == "error":
        return audio.stem, f"ERROR {st.get('error_message')}"
    toks = req("GET", f"/transcriptions/{tid}/transcript")["tokens"]
    dst.write_text(
        json.dumps(
            {"ms": st.get("audio_duration_ms"), "tokens": [[t["text"], t["start_ms"], t["end_ms"]] for t in toks]}
        )
    )
    for p in (f"/transcriptions/{tid}", f"/files/{fid}"):
        with contextlib.suppress(Exception):  # cleanup is best effort; Soniox expires both anyway
            req("DELETE", p, retries=1)
    return audio.stem, f"ok {len(toks)} tokens"


audio_dir, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
with ThreadPoolExecutor(4) as ex:
    for stem, msg in ex.map(lambda a: one(a, out), sorted(audio_dir.glob("*.m4a"))):
        print(stem, msg, flush=True)
print("DONE")

#!/usr/bin/env python3
"""Word timestamps for every episode with faster-whisper on CPU (how the shipped timestamps were made).
Usage: whisper_batch.py AUDIO_DIR OUT_DIR [model]   (skips finished episodes; safe to rerun)"""

import json
import sys
import time
from pathlib import Path

from faster_whisper import WhisperModel  # pyright: ignore[reportMissingImports] (optional, heavy: pip install faster-whisper)

audio_dir, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
model_name = sys.argv[3] if len(sys.argv) > 3 else "base.en"  # noqa: PLR2004 (optional third argument)
model = WhisperModel(model_name, device="cpu", compute_type="int8", cpu_threads=3)
# Names the recogniser would otherwise mishear.
PROMPT = (
    "Ruby, Weiss, Blake, Yang, Jaune, Nora, Ren, Pyrrha, Penny, Qrow, Ozpin, Oscar, Salem, Cinder, Ironwood, "
    "Grimm, Huntsmen, Beacon, Atlas, Semblance, Dust."
)


def key(p):
    v, e = p.stem.split("-")
    return int(v), int(e)


for a in sorted(audio_dir.glob("*.m4a"), key=key):
    dst = out / (a.stem + ".json")
    if dst.exists():
        continue
    t0 = time.time()
    segs, info = model.transcribe(
        str(a), language="en", word_timestamps=True, vad_filter=True, initial_prompt=PROMPT, beam_size=1
    )
    toks = [[" " + w.word.strip(), int(w.start * 1000), int(w.end * 1000)] for s in segs for w in (s.words or [])]
    dst.write_text(json.dumps({"ms": int(info.duration * 1000), "tokens": toks}))
    print(a.stem, len(toks), "words", round(info.duration / (time.time() - t0), 1), "x realtime", flush=True)
print("DONE")

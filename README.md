# RWBY Lab

Every spoken line of RWBY Volumes 1–9 (11,250 lines, 116 episodes), measured.
Live at **https://rwby.jakubmurcek.com**. A fan's data study: who talks most, how each character sounds, and who
talks to whom, built from the RWBY Wiki's fan transcripts (so it is as complete as they are).

[![RWBY Lab: share of lines per volume](web/og.png)](https://rwby.jakubmurcek.com)

- **Story**: who carries the show volume by volume, who leads each volume, who is in which episode, and the
  tightest pairs once line counts are taken out.
- **Voices**: how each character talks against the rest of the cast (words per line, questions, exclamations,
  hesitation, vocabulary, word positivity), the words and phrases that set them apart (Monroe et al. 2008
  log-odds), I/we/you, share of each volume, who they sound like.
- **Bonds**: who speaks right after whom, as a network, by raw exchanges or by affinity (observed ÷ expected).
- **Quiz**: "Who said it?".
- **Method**: the pipeline, every measure, its limits and sources.

Fan-made and unofficial. The transcripts come from the RWBY Wiki (CC BY-SA 3.0). Code: MIT (LICENSE).

## What this repository holds

This public copy ([github.com/yakubmurcek/rwby-lab-source](https://github.com/yakubmurcek/rwby-lab-source))
has all the code and the page data exactly as the live site serves it, but not the dialogue itself: the script
belongs to the show's rights holder, so the site and this repository quote only about 5% of lines, as examples.
There is no `data/` folder (the parsed script, the wiki cache, the timestamps) and no full-script
`web/data/lines.json`, so this copy is for reading the code: the checks, `npm run publish` and the pipeline below
need that data and run in the author's private repository (with its git hooks and CI), which `scripts/mirror.py`
exports this copy from on every deploy, refusing if it would quote more lines than the live site.

The "private edition" below is the author's own copy on his home network, which can also play a few seconds of
the episode for any line; it needs the episode files, which are not distributed.

## Two editions from one page

```
                          ┌──────────────────────────────┐
  wiki transcripts ──►    │ pipeline/  (Python)          │ ──► web/data/*.json  (every number on the page)
  episode audio (ASR) ──► │ parse → align → build        │
                          └──────────────────────────────┘
                                         │
              ┌──────────────────────────┴──────────────────────────┐
              ▼                                                     ▼
  Private: server.py serves web/                     Public: scripts/publish.py → dist/
  + /edition.json {clips, search: true}               static, ~5% of lines quoted, no timestamps,
  + /clip (16 s H.264 cut from the archive)           no full script, story view pre-rendered,
  + search of every line (web/js/private.js)          security headers; Cloudflare Workers assets
```

The page asks `/edition.json` what it may show. Without it (the public copy) it loads neither the full
script nor the clip player, and `publish.py` refuses to build if any private file or reference would ship.

The site is one URL with hash routes (`#voices`, `#bonds/…`): every view shares one data load and works
from a static file host; the Story view is pre-rendered so the first paint and search engines get real text.

## Run

Needs Node 22+, [uv](https://docs.astral.sh/uv/) and Google Chrome (smoke test, pre-render, images).

```sh
npm ci && uv sync        # also installs the git hooks
npm run publish          # public edition into dist/
npm run dev              # private edition on :4870 (clips need ffmpeg and RWBY_VIDEOS, see .env.example)
```

## Check

```sh
npm run check
```

One command, the same locally (pre-push hook) and in CI, fails on any step:

| Step | What it runs |
|---|---|
| lint | Biome (JS, CSS, HTML, JSON: format + lint, cognitive complexity ≤ 15), Ruff format + lint (complexity ≤ 15), Pyright |
| dupes | jscpd copy-paste, ≤ 3% |
| deadcode | jscpd dead-code: unused files, exports, symbols, imports (`scripts/prerender.mjs` is excluded: `publish.py` runs it as a process, so no import reaches it) |
| test | pytest: every measure against hand-computed values, the build helpers, data invariants, the Story facts recounted straight from the lines, no statistic typed into the HTML |
| | `publish.py`: builds `dist/`, refuses on private files or more than 6% of lines quoted |
| | `tests/smoke.mjs`: both editions × 5 views × phone and desktop in real Chrome: axe-core, self-hosted fonts only, name contrast, no sideways scroll, no "undefined"/"NaN", phone taps |

The pre-commit hook formats and lints the staged files.

## How the data is made

1. `pipeline/fetch_wiki.py EPLINKS.tsv` (one episode per row: volume, episode, title, wiki page name, tab-separated):
   the RWBY Wiki's `<episode>/Transcript` pages, which say who speaks
   each line (the episode files carry no subtitles).
2. `pipeline/parse_wiki.py` → `data/lines.json`: one row per line, canonical speaker ids.
3. Timestamps: word times from the episode audio with `pipeline/whisper_batch.py` (faster-whisper `base.en`, CPU;
   `uv sync --group asr` installs it). The audio is not distributed, so this step only reruns where the episodes are.
4. `npm run build-data`: `align.py` matches wiki lines to the recognised words, `python -m pipeline.build`
   writes `web/data/*.json`, `scripts/images.mjs` renders the link preview and touch icon from that data.

The output is deterministic: same inputs, byte-identical JSON (seeded samples, pinned Python 3.13 and
`vaderSentiment`).

## Deploy

```sh
npm run deploy           # check, upload dist/, then wait for the edge and verify headers in production
npx wrangler rollback    # back to the previous upload
```

## Quality

Lighthouse 12.8 on the live site, 2026-12-01 (mobile / desktop):

| | Performance | Accessibility | Best practices | SEO |
|---|---|---|---|---|
| Before this pass | 81 / 94 | 96 / 96 | 100 / 100 | 100 / 100 |
| After (2 runs each) | 93–96 / 99 | 100 / 100 | 100 / 100 | 100 / 100 |

Layout shift went from 0.27 (mobile) to 0; largest paint stays around 2 s on Lighthouse's throttled phone.

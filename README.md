<div align="center">

<img src="web/icon.svg" width="72" alt="">

# RWBY Voice Lab

**Every spoken line of RWBY, measured.**

Who talks the most, how each character sounds, and who talks to whom, across all nine volumes.

[**Open the site →**](https://rwby.jakubmurcek.com) &nbsp;·&nbsp; [How it's made](https://rwby.jakubmurcek.com/#method) &nbsp;·&nbsp; [Play the quiz](https://rwby.jakubmurcek.com/#quiz)

[![Live](https://img.shields.io/badge/live-rwby.jakubmurcek.com-e0a83a?style=flat-square)](https://rwby.jakubmurcek.com)
![Python 3.13](https://img.shields.io/badge/python-3.13-3776ab?style=flat-square&logo=python&logoColor=white)
![No framework](https://img.shields.io/badge/frontend-plain%20JS%2C%20no%20framework-f7df1e?style=flat-square&logo=javascript&logoColor=black)
![Cloudflare Workers](https://img.shields.io/badge/hosted%20on-Cloudflare%20Workers-f38020?style=flat-square&logo=cloudflare&logoColor=white)
[![Code: MIT](https://img.shields.io/badge/code-MIT-6b7280?style=flat-square)](LICENSE)
[![Data: CC BY-SA 3.0](https://img.shields.io/badge/data-CC%20BY--SA%203.0-6b7280?style=flat-square)](https://rwby.fandom.com/wiki/Category:Transcripts)

<br>

<img src="docs/screenshots/share-by-volume.png" width="820" alt="Team RWBY's share of each volume's lines, from 56% in Volume 1 down to 21% in Volume 8">

</div>

## Why

RWBY is my favourite show, and I wanted to know what the numbers say about it. Does Ruby really carry the story?
When does Team RWBY stop being the whole show? Who actually talks to whom?

The RWBY Wiki has every episode transcribed by fans, with who says each line. So I took all **116 episodes**, turned
them into **11,250 lines**, timed them against the episodes with speech recognition, and counted.

## What the numbers found

- **Team RWBY speak 56% of Volume 1, but only 21% of Volume 8.** Atlas and Salem's side take over the talking.
  In Volume 9, cut off in the Ever After, the four of them are back to 49%.
- **Ruby has the most lines in 6 of 9 volumes.** Jaune out-talks her in Volume 4, Ironwood in Volume 7, and she ties
  Raven in Volume 5.
- **Ruby and Weiss talk to each other the most** (332 exchanges, where one answers the other). But the closest pair is **Emerald and Mercury**:
  they answer each other 31.5× more often than chance would predict from how much each of them talks.
- **Pyrrha's row in the episode grid ends in Volume 4, Episode 2,** with the training recording Jaune keeps playing.

## What's on the site

| | |
|---|---|
| **Story** | The whole show at a glance: how much of each volume every side gets to say, who leads each volume, who is in which episode, and which pairs talk to each other way more than chance would predict. |
| **Voices** | Pick a character and see how they talk next to the rest of the cast: words per line, questions, exclamations, hesitation, vocabulary, positive words, the words only they use, who they sound like. |
| **Bonds** | A network of who speaks right after whom, for the whole show or one volume. Tap a pair to see how their bond changed over the volumes. |
| **Quiz** | "Who said it?" Three difficulty levels, from Team RWBY to the top 30. |
| **Method** | How every number is made, what it can't tell you, and the papers behind the measures. |

<table>
<tr>
<td width="50%"><img src="docs/screenshots/who-leads.png" alt="The three characters with the most lines in each volume"></td>
<td width="50%"><img src="docs/screenshots/voices.png" alt="Ruby's style dials against every character with 1,000+ words"></td>
</tr>
<tr>
<td><b>Who leads each volume.</b> Bar length is the share of that volume's lines, on one scale for every row.</td>
<td><b>How they talk.</b> Each dot is a character; the big one is who you picked, the line is the cast median.</td>
</tr>
</table>

<div align="center">
<img src="docs/screenshots/phones.png" width="820" alt="Story, Voices, Bonds and Quiz on a phone">
<br><sub>Built phone first: every view works at 390 px.</sub>
</div>

## How it works

```mermaid
flowchart LR
  A["RWBY Wiki<br>fan transcripts"] -->|fetch_wiki.py| B["parse_wiki.py<br>11,250 lines,<br>one id per speaker"]
  C["Episode audio"] -->|"faster-whisper<br>(word timestamps)"| D["align.py<br>a start time<br>for each line"]
  B --> D
  D --> E["pipeline/build/<br>every number<br>on the page"]
  E --> F["web/data/*.json"]
  F --> G["Public site<br>static, Cloudflare"]
  F --> H["Private edition<br>clips + full search"]
```

1. **Transcripts.** `pipeline/fetch_wiki.py` downloads each episode's transcript page from the RWBY Wiki.
2. **Lines.** `pipeline/parse_wiki.py` turns the wiki markup into one row per spoken line, and gives every
   character one id ("Ruby", "Ruby Rose" and a linked label are the same person).
3. **Timing.** `pipeline/whisper_batch.py` runs speech recognition over the episode audio, and
   `pipeline/align.py` matches each transcript line to the recognised words. 90% of lines get a start time: most
   are matched directly, a line between two close matches gets a time in between, and the rest stay untimed.
4. **Numbers.** `pipeline/build/` computes every figure the page shows, one module per data file
   (`voices`, `bonds`, `story`, `quiz`). Nothing on the page is typed in by hand, and a test fails if it is.
5. **Pages.** Plain JavaScript modules draw the charts as HTML, CSS and SVG. No framework, no build step.

The measures come from published work: distinctive words use the weighted log-odds of
[Monroe, Colaresi & Quinn (2008)](https://doi.org/10.1093/pan/mpn018), vocabulary uses
[MATTR](https://doi.org/10.1080/09296171003643098), positive words use [VADER](https://doi.org/10.1609/icwsm.v8i1.14550).
The [Method tab](https://rwby.jakubmurcek.com/#method) explains each one in plain words, with its limits.

## Stack

| Part | What it runs on |
|---|---|
| Data pipeline | Python 3.13 with [uv](https://docs.astral.sh/uv/), `vaderSentiment`, `faster-whisper` for timing |
| Pages | Plain ES modules, HTML, CSS and SVG, self-hosted fonts (Barlow), no framework, no bundler |
| Public site | Static files on [Cloudflare Workers](https://developers.cloudflare.com/workers/static-assets/), strict CSP, pre-rendered Story view |
| Private edition | Not public: a Python standard-library server where `ffmpeg` cuts a 16-second clip for any line |
| Checks | Biome, Ruff, Pyright, jscpd, pytest, Playwright + axe-core in real Chrome, GitHub Actions |

## Quality

One command, `npm run check`, runs everything, the same on my machine (git hook) and in CI:

- Biome for JS and CSS, Ruff and Pyright for Python, plus copy-paste and dead-code detection.
- pytest checks every measure against hand-computed values. Separate code recounts the headline facts and every
  character's lines, words and exchanges from the raw lines, and a rebuild has to give byte-identical data.
- A browser test measures every bar and dot on the page, for all 46 characters with 40+ lines, and fails if one is
  not drawn to scale.
- Both editions, all five views, on phone and desktop in real Chrome: axe-core accessibility, contrast, fonts, no
  sideways scroll, no "undefined" on screen, phone taps.

Lighthouse on the live site, 2026-12-01 (mobile / desktop): performance 93–96 / 99; accessibility, best practices
and SEO 100.

## Run it

> [!NOTE]
> This public copy has no dialogue in it (see [About this repository](#about-this-repository)), so you can read and
> lint the code, but the build, the tests and the pipeline need the full script, which only my private copy has.
> To see it working, [open the site](https://rwby.jakubmurcek.com).

With the data in place you need Node 22+, [uv](https://docs.astral.sh/uv/) and Google Chrome.

```sh
npm ci && uv sync     # install, also sets up the git hooks
npm run publish       # build the public site into dist/
npm run check         # everything above
npm run dev           # private edition on :4870 (clips need ffmpeg and the episodes, see .env.example)
npm run deploy        # check, upload to Cloudflare, verify the live headers
```

To rebuild the data from scratch:

1. `uv run python pipeline/fetch_wiki.py episodes.tsv`, where `episodes.tsv` lists each episode as volume, episode,
   title and wiki page name, tab-separated (the format is in the script's docstring), then `uv run python pipeline/parse_wiki.py`.
2. Where the episode audio is, as one `<volume>-<episode>.m4a` per episode: `uv sync --group asr`, then
   `uv run python pipeline/whisper_batch.py AUDIO_DIR ASR_DIR`.
3. `RWBY_ASR_DIR=ASR_DIR npm run build-data`.

## About this repository

This is the public copy of the code
([github.com/yakubmurcek/rwby-voice-lab](https://github.com/yakubmurcek/rwby-voice-lab)). It has all the code and
the page data exactly as the live site serves it, but **not the dialogue itself**: the script belongs to the show's
rights holder, so the site and this repository quote only about 5% of lines, as examples.

There is no `data/` folder (the parsed script, the wiki cache, the timestamps) and no full-script
`web/data/lines.json`. `scripts/mirror.py` exports this copy from my private repository on every deploy, and refuses
if the copy would quote more lines than the live site.

The private edition is the same site with two extras that need the full script and the episode files: it plays a
few seconds of the episode for any line, and it searches every line. It isn't public.

## Credits and license

Fan-made and unofficial. Not affiliated with or endorsed by the show's creators or rights holders, and no artwork,
video or audio from the show is used.

- Dialogue and speaker labels: [RWBY Wiki transcripts](https://rwby.fandom.com/wiki/Category:Transcripts),
  CC BY-SA 3.0. The derived data is shared under the same licence.
- Code: [MIT](LICENSE).

Made by [Jakub Murcek](https://jakubmurcek.com).

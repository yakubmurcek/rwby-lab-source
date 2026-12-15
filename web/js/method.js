import { $, app, esc, nf, pc } from "./lib.js";

/** The Method tab: how the data is made, each measure, its limits and sources. Numbers come from the data. */
export function renderMethod() {
  const { totals: T } = app.story;
  const { voices, bonds } = app;
  const steps = [
    [
      "Transcripts",
      `${T.episodes} episode transcripts from the RWBY Wiki, fetched through its API. Fans write who says each line; scene breaks are marked.`,
    ],
    [
      "Lines",
      `A parser turns them into ${nf(T.lines)} lines with one canonical name per speaker (“Ruby”, “Ruby Rose” and linked labels become one id): ${nf(T.speakers)} speakers, counting every walk-on role.`,
    ],
    [
      "Speech recognition",
      "The audio of every episode run through faster-whisper (base.en) on a home server, with a timestamp for every recognised word.",
    ],
    [
      "Alignment",
      `Each transcript line matched to the recognised words in order. ${pc(T.timed_pct, 1)} of lines get a time: most are matched directly, a line between two close matches gets a time in between, and the rest stay untimed.`,
    ],
    ["Statistics", "Python computes every number on this page from those lines. Nothing is typed in by hand."],
  ];
  const measures = [
    [
      "Share of dialogue",
      "Lines spoken by a side ÷ all lines in the volume. A line spoken by two characters counts for both. Sides follow the show's teams and allegiances (Raven counts as “Everyone else”).",
    ],
    [
      "Distinctive words",
      `Weighted log-odds ratio with an informative Dirichlet prior, each character against everyone else (Monroe, Colaresi & Quinn, 2008, “Fightin' Words”). Shown only above z = ${voices.sig_z}. The “×” is the plain rate ratio.`,
    ],
    [
      "Style dials",
      `Computed for the ${voices.pool} characters with ${nf(voices.pool_words)}+ words, plotted on the real scale with the median marked, because the spread between characters is often small.`,
    ],
    [
      "Varied vocabulary",
      `MATTR (moving-average type-token ratio, ${voices.mattr[0]}-word window; Covington & McFall, 2010), which unlike a plain type-token ratio does not punish characters for talking more.`,
    ],
    [
      "Positive words",
      `VADER compound score (Hutto & Gilbert, 2014) averaged over lines; per volume only from ${voices.mood_min}+ lines. It reads word choice, not the scene: “I'll kill you” and a sarcastic “great” fool it.`,
    ],
    [
      "Talks most like",
      `Cosine similarity over the ${nf(T.vocab)} most common words (names removed), after subtracting the cast-wide average, so shared function words don't make everyone look alike.`,
    ],
    [
      "Exchanges and closer than chance",
      `An exchange is two consecutive lines by two different characters (of the ${T.main} with ${T.main_min}+ lines) in the same scene, under ${bonds.max_gap_s} s apart when both are timed: ${nf(bonds.exchanges)} in total. “Closer than chance” divides a pair's exchanges by the count you'd expect if every exchange paired two characters picked at random, weighted by how many lines each has. Say one character has a tenth of the lines and another a twentieth: by chance roughly 1 exchange in 100 would be those two, in either order, and 3× means three times that. Shown for pairs with ${bonds.lift_n}+ exchanges and ${bonds.lift_exp}+ expected.`,
    ],
  ];
  const limits = [
    "Transcripts are written by fans. Spelling of filler sounds, stutters and “…” varies by editor, so the Hesitates dial partly measures the transcriber.",
    "Who is speaking is only as good as the wiki's labels. The narrator and group lines (“Everyone”, “Crowd”) are left out; walk-on roles such as “Guard 1” count as speakers, and a few minor characters may be split across two names.",
    "An exchange is adjacency, not proof of a conversation: a line can follow another without answering it.",
    `Speech recognition times ${pc(T.timed_pct, 1)} of lines. Action-heavy episodes match worst, but timing affects only the ${bonds.max_gap_s}-second exchange limit here.`,
  ];
  $("#methodBody").innerHTML = `
    <div class="sec-head"><h2 class="h2">How it's made</h2><p class="sub">How fan transcripts became every number on this page, and what the numbers can't tell you.</p></div>
    <ol class="pipe">${steps.map(([h, p], i) => `<li><span class="n">${i + 1}</span><div><b>${h}</b><p>${esc(p)}</p></div></li>`).join("")}</ol>
    <h3 class="h3">The measures</h3>
    <dl class="defs">${measures.map(([h, p]) => `<dt>${h}</dt><dd>${esc(p)}</dd>`).join("")}</dl>
    <h3 class="h3">Limits</h3>
    <ul class="caveats">${limits.map((c) => `<li>${esc(c)}</li>`).join("")}</ul>
    <h3 class="h3">Sources</h3>
    <ul class="caveats">
      <li>Dialogue and speaker labels: <a href="https://rwby.fandom.com/wiki/Category:Transcripts">RWBY Wiki transcripts</a>, CC BY-SA 3.0. Episode titles from the same pages.</li>
      <li>Monroe, B. L., Colaresi, M. P. & Quinn, K. M. (2008). <a href="https://doi.org/10.1093/pan/mpn018">Fightin' Words: Lexical Feature Selection and Evaluation for Identifying the Content of Political Conflict</a>. Political Analysis 16(4).</li>
      <li>Covington, M. A. & McFall, J. D. (2010). <a href="https://doi.org/10.1080/09296171003643098">Cutting the Gordian Knot: The Moving-Average Type–Token Ratio (MATTR)</a>. Journal of Quantitative Linguistics 17(2).</li>
      <li>Hutto, C. J. & Gilbert, E. (2014). <a href="https://doi.org/10.1609/icwsm.v8i1.14550">VADER: A Parsimonious Rule-based Model for Sentiment Analysis of Social Media Text</a>. ICWSM.</li>
      <li>Speech recognition: <a href="https://github.com/SYSTRAN/faster-whisper">faster-whisper</a>.</li>
    </ul>`;
}

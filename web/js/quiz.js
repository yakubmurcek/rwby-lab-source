import {
  $,
  $$,
  ARROW,
  app,
  color,
  episodeLabel,
  esc,
  nameTag,
  nf,
  playButton,
  shortName,
  shuffle,
  store,
} from "./lib.js";

/** "Who said it?": a line, four names. The score and level are remembered on this device. */

const TEAM_RWBY = ["Ruby Rose", "Weiss Schnee", "Blake Belladonna", "Yang Xiao Long"];
const LEVELS = {
  core: { label: "Team RWBY", cast: 4 },
  wide: { label: "Main cast", cast: 12 },
  deep: { label: "Top", cast: 0 }, // the public quiz pool's whole cast; size and label set in initQuiz
};
const OPTIONS = 4;

const score = { right: 0, total: 0, streak: 0, best: 0, level: "core", ...store.get("quiz", {}) };
/** Lines to ask about: the public quiz pool, or every line in the private edition (see useFullScript). */
let source = null;

export function initQuiz() {
  source = { cast: app.quiz.main, rows: app.quiz.rows, full: false };
  LEVELS.deep.cast = app.quiz.main.length;
  LEVELS.deep.label = `Top ${LEVELS.deep.cast}`;
  const box = $("#quiz");
  box.addEventListener("click", (e) => {
    const level = e.target.closest(".diff button");
    if (level) {
      score.level = level.dataset.l;
      store.set("quiz", score);
      ask();
    } else if (e.target.closest(".next")) {
      ask();
    }
  });
}

/** Private edition: ask about any line of the main cast, not just the public pool. */
export function useFullScript(lines) {
  // The same length rule as the public pool (pipeline/build/quiz.py QUIZ_WORDS), applied to every line.
  const [fewest, most] = app.quiz.words;
  const rows = lines.rows.filter((r) => {
    const n = r[4].split(/\s+/).length;
    return n >= fewest && n <= most;
  });
  source = { cast: lines.main, rows, full: true };
}

/** Show a question unless one is already on screen. */
export function ensureQuestion() {
  if (!$("#quiz").innerHTML) ask();
}

function ask() {
  if (!LEVELS[score.level]) score.level = "core";
  const level = LEVELS[score.level];
  const pool = score.level === "core" ? TEAM_RWBY : source.cast.slice(0, level.cast);
  const candidates = source.rows.filter((r) => pool.includes(r[3]));
  const row = candidates[Math.floor(Math.random() * candidates.length)];
  const [v, e, i, who, text, t] = row;
  const decoys = score.level === "core" ? pool : source.cast.slice(0, Math.max(8, level.cast));
  const options = shuffle([who, ...shuffle(decoys.filter((x) => x !== who)).slice(0, OPTIONS - 1)]);
  const box = $("#quiz");
  box.innerHTML = `<div class="qz">
    <div class="score"><span>Streak <b>${score.streak}</b> · best ${score.best}</span><span>${score.right}/${score.total} right</span></div>
    <p class="qh">Who said it?</p>
    <blockquote>${esc(text)}</blockquote>
    <div class="opts">${options.map((o) => `<button data-id="${esc(o)}" style="--c:${color(o)}"><span class="dot"></span>${esc(shortName(o))}</button>`).join("")}</div>
    <div class="after" id="after" aria-live="polite"></div>
    <div class="diff" role="group" aria-label="Difficulty">${Object.entries(LEVELS)
      .map(
        ([k, { label }]) =>
          `<button data-l="${k}" class="${k === score.level ? "on" : ""}" aria-pressed="${k === score.level}">${label}</button>`,
      )
      .join("")}</div>
    ${source.full ? "" : `<p class="hint c">${nf(source.rows.length)} short lines from across the show.</p>`}</div>`;

  for (const button of $$(".opts button", box)) {
    button.addEventListener("click", () => {
      if ($("#after").innerHTML) return;
      const right = button.dataset.id === who;
      score.total++;
      if (right) {
        score.right++;
        score.streak++;
        score.best = Math.max(score.best, score.streak);
      } else {
        score.streak = 0;
        button.classList.add("wrong");
      }
      store.set("quiz", score);
      for (const b of $$(".opts button", box)) b.classList.toggle("right", b.dataset.id === who);
      const play = playButton({ ep: `${v}-${e}`, i, t, tint: color(who), label: "Hear it" });
      $("#after").innerHTML =
        `${play}<p>${right ? "Right" : "No"}: ${nameTag(who)}, ${esc(episodeLabel(v, e))}</p><button class="next">Next ${ARROW}</button>`;
      $("#after .next").focus();
    });
  }
}

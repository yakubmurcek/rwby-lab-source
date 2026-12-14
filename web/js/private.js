import { $, $$, app, clock, color, episodeLabel, esc, getJSON, nf, playButton, shortName } from "./lib.js";
import { useFullScript } from "./quiz.js";

/**
 * Private edition only: server.py serves /edition.json, clips cut from the episodes, and data/lines.json (every
 * line). main.js imports this module only when /edition.json says so, and scripts/publish.py leaves the file out of
 * the public build, together with lines.json.
 */

const PAGE = 100;
const SAMPLE = 25;
let lines = null;
let lineIndex = new Map(); // "v-e" -> row indexes in that episode, for the player's context lines
let shown = 60;

export async function initPrivate() {
  lines = await getJSON("data/lines.json");
  lineIndex = new Map();
  lines.rows.forEach((r, k) => {
    const ep = `${r[0]}-${r[1]}`;
    if (!lineIndex.has(ep)) lineIndex.set(ep, []);
    lineIndex.get(ep).push(k);
  });
  useFullScript(lines);
  addExtras();
  mountPlayer();
  mountSearch();
  document.addEventListener("click", (e) => {
    const button = e.target.closest("button.play[data-ep]");
    if (button) play(button.dataset.ep, Number(button.dataset.t), Number(button.dataset.i));
  });
}

/** The Lab's sibling apps (served on the same host) and the private footer. */
function addExtras() {
  $("#tabs").insertAdjacentHTML("beforeend", `<a href="timeline/">Timeline</a><a href="ai/">Cast</a>`);
  $("#foot p").innerHTML =
    'Fan-made and unofficial. Private edition: clips are cut from the episodes on demand and never leave the tailnet. Speaker lines from the <a href="https://rwby.fandom.com/wiki/Category:Transcripts">RWBY Wiki transcripts</a> (CC BY-SA 3.0).';
}

// ---------- player ----------

function mountPlayer() {
  document.body.insertAdjacentHTML(
    "beforeend",
    `<div class="player" id="player" hidden>
      <div class="pbox" role="dialog" aria-modal="true" aria-label="Clip">
        <button class="x" id="pClose" aria-label="Close"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 3l10 10M13 3L3 13" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg></button>
        <video id="pVid" playsinline controls preload="auto"></video>
        <p class="pload" id="pLoad"></p>
        <div class="pctx" id="pCtx"></div>
      </div>
    </div>`,
  );
  $("#pClose").addEventListener("click", closePlayer);
  $("#player").addEventListener("click", (e) => {
    if (e.target.id === "player") closePlayer();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !$("#player").hidden) closePlayer();
  });
}

function play(ep, t, i) {
  if (!Number.isFinite(t)) return;
  const video = $("#pVid");
  $("#player").hidden = false;
  $("#pLoad").textContent = "Cutting the clip from the episode…";
  video.src = `clip?ep=${encodeURIComponent(ep)}&t=${Math.round(t)}`;
  video.oncanplay = () => {
    $("#pLoad").textContent = "";
    video.play().catch(() => {
      // Autoplay refused (no user gesture reached the video): the controls are there to start it.
    });
  };
  video.onerror = () => {
    $("#pLoad").textContent = "Couldn't load this clip.";
  };
  const [v, e] = ep.split("-");
  const rows = lineIndex.get(ep) ?? [];
  const here = rows.findIndex((k) => lines.rows[k][2] === i);
  const context = here < 0 ? [] : rows.slice(Math.max(0, here - 2), here + 3);
  $("#pCtx").innerHTML =
    `<h5>${esc(episodeLabel(v, e))} · ${clock(t)}</h5>` +
    context
      .map((k) => {
        const r = lines.rows[k];
        const who = r[3].split("|");
        return `<p class="${k === rows[here] ? "me" : ""}" style="--c:${color(who[0])}"><b class="who">${esc(who.map(shortName).join(" & "))}</b>${esc(r[4])}</p>`;
      })
      .join("");
}

function closePlayer() {
  const video = $("#pVid");
  video.pause();
  video.removeAttribute("src");
  video.load();
  $("#player").hidden = true;
}

// ---------- search every line ----------

function mountSearch() {
  $("#tab-quiz").textContent = "Scenes";
  $("#quiz").hidden = true;
  $("#quiz").insertAdjacentHTML(
    "beforebegin",
    `<div class="mode" id="sceneMode" role="group" aria-label="Mode">
      <button data-mode="search" class="on">Find a line</button>
      <button data-mode="quiz">Who said it?</button>
    </div>
    <div id="search">
      <input id="q" type="search" placeholder="Type any line… “I'm queen of the castle”" autocomplete="off" aria-label="Search every line">
      <div class="filters">
        <select id="fWho" aria-label="Speaker"><option value="">Anyone</option>${app.voices.voices.map((v) => `<option value="${esc(v.id)}">${esc(v.name)}</option>`).join("")}</select>
        <select id="fVol" aria-label="Volume"><option value="">All volumes</option>${app.story.vols.map(({ v }) => `<option value="${v}">Volume ${v}</option>`).join("")}</select>
      </div>
      <p class="count" id="count"></p>
      <ol class="results" id="results"></ol>
    </div>`,
  );
  for (const button of $$("#sceneMode button")) {
    button.addEventListener("click", () => {
      for (const b of $$("#sceneMode button")) b.classList.toggle("on", b === button);
      $("#search").hidden = button.dataset.mode !== "search";
      $("#quiz").hidden = button.dataset.mode !== "quiz";
    });
  }
  let timer;
  $("#q").addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(() => search(true), 120);
  });
  $("#fWho").addEventListener("change", () => search(true));
  $("#fVol").addEventListener("change", () => search(true));
  $("#results").addEventListener("click", (e) => {
    if (!e.target.closest("#more")) return;
    shown += PAGE;
    search(false);
  });
  search(true);
}

const escapeRegExp = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

function search(reset) {
  if (reset) shown = 60;
  const query = $("#q").value.trim().toLowerCase();
  const who = $("#fWho").value;
  const volume = Number($("#fVol").value);
  const words = query.split(/\s+/).filter(Boolean);
  const hits = lines.rows.filter(
    (r) =>
      (!volume || r[0] === volume) &&
      (!who || r[3].split("|").includes(who)) &&
      words.every((w) => r[4].toLowerCase().includes(w)),
  );
  const idle = !query && !who && !volume;
  const leads = lines.main.slice(0, 14);
  const list = idle
    ? hits
        .filter((r) => r[4].length > 50 && r[4].length < 140 && leads.includes(r[3]))
        .sort(() => Math.random() - 0.5)
        .slice(0, SAMPLE)
    : hits;
  $("#count").textContent = idle
    ? `${SAMPLE} random lines. Type anything to search all ${nf(lines.rows.length)}.`
    : `${nf(hits.length)} lines`;
  const match = words.length ? new RegExp(`(${words.map(escapeRegExp).join("|")})`, "gi") : null;
  const highlight = (text) =>
    match
      ? text
          .split(match)
          .map((part, k) => (k % 2 ? `<mark>${esc(part)}</mark>` : esc(part)))
          .join("")
      : esc(text);
  const more =
    list.length > shown
      ? `<li><button class="more" id="more">Show more (${nf(list.length - shown)} left)</button></li>`
      : "";
  $("#results").innerHTML =
    list
      .slice(0, shown)
      .map(([v, e, i, whoIds, text, t]) => {
        const ids = whoIds.split("|");
        return `<li style="--c:${color(ids[0])}"><div class="body"><span class="who">${esc(ids.map(shortName).join(" & "))}</span>
      <p>${highlight(text)}</p><span class="meta">${esc(episodeLabel(v, e))}${t == null ? "" : ` · ${clock(t)}`}</span></div>
      ${playButton({ ep: `${v}-${e}`, i, t, tint: color(ids[0]), label: "Play" })}</li>`;
      })
      .join("") + more;
}

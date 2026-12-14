import {
  $,
  $$,
  app,
  color,
  episodeLabel,
  esc,
  inkOn,
  maxOf,
  nf,
  pc,
  playButton,
  shortName,
  signed,
  store,
} from "./lib.js";

/** The Voices tab: one character's profile, optionally compared with a second one on the style dials. */

const DIALS = [
  { key: "wpl", label: "Words per line", fmt: (v) => `${v.toFixed(1)} words`, help: "Average words per line." },
  {
    key: "q",
    label: "Asks questions",
    fmt: (v) => `${pc(v)} of lines`,
    help: "Share of lines containing a question mark.",
  },
  {
    key: "ex",
    label: "Exclaims",
    fmt: (v) => `${pc(v)} of lines`,
    help: "Share of lines containing an exclamation mark.",
  },
  {
    key: "hes",
    label: "Hesitates",
    fmt: (v) => `${pc(v)} of lines`,
    help: "Share of lines with “…”, a stutter (I-I) or uh/um/er, as the wiki transcribed them.",
  },
  {
    key: "rich",
    label: "Varied vocabulary",
    fmt: (v) => `${pc(v)} distinct`,
    help: () =>
      `MATTR: the share of distinct words in a ${app.voices.mattr[0]}-word window, averaged over windows taken every ${app.voices.mattr[1]} words.`,
  },
  {
    key: "mood",
    label: "Positive words",
    fmt: (v) => signed(v),
    help: "Average VADER compound score of their lines, from −1 (negative words) to +1 (positive words).",
  },
];

const state = { selected: store.get("voice", "Ruby Rose"), versus: null, picking: false };

export function initVoices() {
  const { voices } = app.voices;
  if (!app.byId.has(state.selected)) state.selected = voices[0].id;
  const picker = $("#vPick");
  picker.innerHTML = voices
    .map(
      (v) =>
        `<button class="chip" role="option" data-id="${esc(v.id)}" style="--c:${v.color}"><span class="dot"></span>${esc(v.name)}</button>`,
    )
    .join("");
  picker.addEventListener("click", (e) => {
    const chip = e.target.closest(".chip");
    if (!chip) return;
    const id = chip.dataset.id;
    if (state.picking) {
      state.picking = false;
      state.versus = id === state.selected || !app.byId.get(id).fp ? null : id;
    } else {
      select(id);
    }
    render();
  });
  $("#vCard").addEventListener("click", (e) => {
    const go = e.target.closest("[data-go]");
    if (go) {
      select(go.dataset.go);
      render();
      scrollTo({ top: 0, behavior: "smooth" });
    } else if (e.target.closest("#vsBtn")) {
      toggleCompare();
    }
  });
  render();
}

function select(id) {
  state.selected = id;
  state.versus = null;
  store.set("voice", id);
}

function toggleCompare() {
  if (state.versus) {
    state.versus = null;
    state.picking = false;
  } else {
    state.picking = !state.picking;
  }
  render();
  if (state.picking) $("#vPick").scrollIntoView({ behavior: "smooth", block: "center" });
}

function render() {
  const v = app.byId.get(state.selected);
  const other = state.versus ? app.byId.get(state.versus) : null;
  for (const chip of $$("#vPick .chip")) {
    const id = chip.dataset.id;
    chip.classList.toggle("on", id === state.selected);
    chip.classList.toggle("vs", id === state.versus);
    chip.setAttribute("aria-selected", String(id === state.selected));
  }
  $("#vCard").innerHTML = `${header(v)}
  <div class="grid">
    ${styleCard(v, other)}
    ${wordsCard(v)}
    ${peopleCard(v)}
    ${volumesCard(v)}
    ${quotesCard(v)}
  </div>`;
  $(`#vPick .chip[data-id="${CSS.escape(state.selected)}"]`)?.scrollIntoView({ inline: "nearest", block: "nearest" });
}

function header(v) {
  const rank = app.voices.voices.filter((x) => x.lines > v.lines).length + 1;
  return `<div class="vhead" style="--c:${v.color}"><div class="big" aria-hidden="true">${esc(v.name[0])}</div><div>
    <h2>${esc(v.id)}</h2><p><b>${nf(v.lines)}</b> lines · <b>${nf(v.words)}</b> words · in <b>${v.eps}</b> of ${app.story.totals.episodes} episodes · #${rank} by lines</p></div></div>`;
}

/** A dot strip on the real scale: every character in the pool, the median, and the selected one(s). */
function dial({ key, label, fmt, help }, v, other) {
  const { voices: all, median: medians, pool } = app.voices;
  const inPool = all.filter((x) => x.fp);
  const values = inPool.map((x) => x[key]);
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  const left = (x) => 4 + (92 * (x - lo)) / (hi - lo || 1);
  const median = medians[key];
  const dot = (x) =>
    `<i class="d" style="left:${left(x[key])}%" data-value="${x[key]}" data-tip="<b>${esc(x.name)}</b><br>${fmt(x[key])}"></i>`;
  const marker = (x, cls) =>
    `<i class="me ${cls}" style="left:${left(x[key])}%;--c:${x.color}" data-value="${x[key]}" data-tip="<b>${esc(x.name)}</b><br>${fmt(x[key])}"></i>`;
  const versus = other ? ` <em style="--c:${other.color}" class="who">vs ${fmt(other[key])}</em>` : "";
  return `<div class="dial"><div class="dl"><b data-tip="${esc(typeof help === "function" ? help() : help)}">${label} <i class="q">?</i></b><span>${fmt(v[key])}${versus}</span></div>
    <div class="track">${inPool.map(dot).join("")}<i class="med" style="left:${left(median)}%" data-value="${median}" data-tip="Median of the ${pool}: ${fmt(median)}"></i>${other ? marker(other, "o") : ""}${marker(v, "")}</div>
    <div class="dr"><span>${fmt(lo)}</span><span>median ${fmt(median)}</span><span>${fmt(hi)}</span></div></div>`;
}

function styleCard(v, other) {
  const { pool, pool_words } = app.voices;
  if (!v.fp) {
    return `<div class="card wide"><h3 class="h4">How they talk</h3><p class="hint">Under ${nf(pool_words)} words: too few for a fair comparison of style. The word lists below still hold.</p></div>`;
  }
  const button = state.picking
    ? "Tap a name above to compare"
    : other
      ? `Stop comparing with ${esc(other.name)}`
      : "Compare with someone";
  return `<div class="card wide"><h3 class="h4">How they talk <em>each dot is one of the ${pool} characters with ${nf(pool_words)}+ words</em></h3>
    ${DIALS.map((d) => dial(d, v, other)).join("")}
    <button class="vsbtn" id="vsBtn">${button}</button></div>`;
}

function wordsCard(v) {
  const top = maxOf(v.sig.map((s) => s.z));
  const word = (s) => {
    const rate = s.x ? `, ${s.x}× the rate of everyone else` : ", nobody else says it";
    return `<div data-value="${s.z}" data-tip="<b>${esc(s.w)}</b>: ${s.n} times${rate}<br>z = ${s.z}"><b>${esc(s.w)}</b><i style="width:${(100 * s.z) / top}%;background:${v.color}"></i><small>${s.x ? `${s.x}×` : "only"}</small></div>`;
  };
  const words = v.sig.length
    ? `<div class="sig">${v.sig.map(word).join("")}</div><p class="hint">The longer the bar, the more clearly it's their word. The number is how many times more often they say it than everyone else. Names and filler sounds left out.</p>`
    : `<p class="hint">No word stands out (z above ${app.voices.sig_z}).</p>`;
  const phrases = v.phrases.length
    ? `<h3 class="h4 mt">Phrases</h3><div class="phr">${v.phrases.map((p) => `<span>${esc(p)}</span>`).join("")}</div>`
    : "";
  return `<div class="card"><h3 class="h4">Words they use more than the rest of the cast</h3>${words}${phrases}</div>`;
}

function peopleCard(v) {
  const total = v.i + v.we + v.you || 1;
  const share = (n) => Math.round((100 * n) / total);
  const like = v.like.length
    ? `<h3 class="h4 mt">Talks most like</h3><div class="phr">${v.like
        .map(
          ([id, s]) =>
            `<button class="chip" data-go="${esc(id)}" style="--c:${color(id)}" data-tip="Cosine similarity of word use, after removing the cast average: ${s.toFixed(2)}"><span class="dot"></span>${esc(shortName(id))} <small>${s.toFixed(2)}</small></button>`,
        )
        .join("")}</div>`
    : "";
  const most = maxOf(v.talks.map((t) => t[1]));
  const names =
    v.talks
      .map(
        ([id, n]) =>
          `<div class="prow" style="--c:${color(id)}" data-value="${n}"><b class="who">${esc(shortName(id))}</b><div class="bar" style="width:${(100 * n) / most}%"></div><small>${n}</small></div>`,
      )
      .join("") || `<p class="hint">Rarely names anyone.</p>`;
  return `<div class="card"><h3 class="h4">Me, us or you?</h3>
    <div class="ivy">
      <div style="flex:${v.i};background:${v.color};color:${inkOn(v.color)}" data-value="${v.i}" data-tip="I, me, my… ${nf(v.i)} times">I ${share(v.i)}%</div>
      <div style="flex:${v.we};background:#d9cfa8" data-value="${v.we}" data-tip="we, us, our… ${nf(v.we)} times">we ${share(v.we)}%</div>
      <div style="flex:${v.you};background:#8f889c" data-value="${v.you}" data-tip="you, your… ${nf(v.you)} times">you ${share(v.you)}%</div></div>
    <div class="ivy-l"><span>about themself</span><span>about the group</span><span>to others</span></div>
    ${like}
    <h3 class="h4 mt">Names they say most</h3><div class="people">${names}</div></div>`;
}

function volumesCard(v) {
  const top = maxOf(
    v.vols.map((x) => x.share),
    0.0001,
  );
  const bar = (x) =>
    `<div class="${x.lines ? "" : "zero"}" style="height:${Math.max(2, (100 * x.share) / top)}%" data-value="${x.share}" data-tip="<b>Volume ${x.v}</b><br>${x.lines} lines, ${pc(x.share, 1)} of the volume">${x.lines ? `<em>${pc(x.share, x.share < 0.1 ? 1 : 0)}</em>` : ""}</div>`;
  const moods = v.vols.filter((x) => x.mood != null);
  return `<div class="card wide"><h3 class="h4">Share of each volume's lines</h3>
    <div class="volbars" style="--c:${v.color}" role="img" aria-label="Bars: ${esc(v.name)}'s share of each volume's lines">${v.vols.map(bar).join("")}</div>
    <div class="volx">${v.vols.map((x) => `<span>V${x.v}</span>`).join("")}</div>
    ${moods.length >= 2 ? moodChart(v) : ""}</div>`;
}

/**
 * Word positivity per volume, drawn on the same nine columns as the volume bars above it, so each dot sits
 * under its own volume. Dots and rules are HTML placed by percent; the connecting line is an SVG stretched
 * over the same box (non-scaling stroke), so nothing can drift apart when the card changes width.
 */
function moodChart(v) {
  const n = v.vols.length;
  const moods = v.vols.map((x) => x.mood).filter((m) => m != null);
  const median = app.voices.median.mood;
  const lo = Math.min(0, median, ...moods) - 0.02;
  const hi = Math.max(median, ...moods) + 0.02;
  const X = (i) => (100 * (i + 0.5)) / n;
  const Y = (m) => (100 * (hi - m)) / (hi - lo);
  let path = "";
  let penDown = false;
  v.vols.forEach((x, i) => {
    if (x.mood == null) {
      penDown = false;
      return;
    }
    path += `${penDown ? "L" : "M"}${X(i)},${Y(x.mood)}`;
    penDown = true;
  });
  const rule = (m, cls) => `<div class="mrule ${cls}" style="top:${Y(m)}%"></div>`;
  const dots = v.vols
    .map((x, i) =>
      x.mood == null
        ? ""
        : `<i class="mdot" style="left:${X(i)}%;top:${Y(x.mood)}%" data-v="${x.v}" data-value="${x.mood}" data-tip="<b>Volume ${x.v}</b><br>${signed(x.mood)} over ${x.lines} lines"></i>`,
    )
    .join("");
  return `<h3 class="h4 mt">Positive words per volume <em>only volumes where they have ${app.voices.mood_min}+ lines</em></h3>
  <div class="mood" style="--c:${v.color}" role="img" aria-label="Line chart: ${esc(v.name)}'s word positivity per volume">
    ${rule(0, "zero")}${rule(median, "avg")}
    <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><path d="${path}" fill="none" stroke="${v.color}" stroke-width="2" vector-effect="non-scaling-stroke"/></svg>${dots}
  </div>
  <div class="volx">${v.vols.map((x) => `<span>V${x.v}</span>`).join("")}</div>
  <div class="mkey"><span><i class="avg"></i>cast median ${signed(median)}</span><span><i class="zero"></i>neutral 0</span></div>`;
}

function quotesCard(v) {
  const quote = (q) =>
    `<div class="quote"><div><p>${esc(q.text)}</p><small>${esc(episodeLabel(q.v, q.e))}</small></div>${playButton({ ep: `${q.v}-${q.e}`, i: q.i, t: q.t, tint: v.color })}</div>`;
  return `<div class="card wide"><h3 class="h4">Lines that sound most like them <em>the ones packed with their words from above</em></h3>
    ${v.quotes.map(quote).join("")}
    <div class="quote first"><div><p>${esc(v.first.text)}</p><small>First line · ${esc(episodeLabel(v.first.v, v.first.e))}</small></div></div></div>`;
}

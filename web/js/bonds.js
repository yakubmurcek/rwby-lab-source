import { $, $$, app, color, episodeLabel, esc, maxOf, nameTag, nf, playButton, shortName } from "./lib.js";

/**
 * The Bonds tab: a network of who speaks right after whom, by raw exchanges (optionally in one volume) or by
 * affinity (exchanges ÷ what the two characters' line counts predict).
 */

// Seat order around the circle: teams sit together, so the web reads as sides rather than noise.
const SEATS = [
  ...["Ruby Rose", "Weiss Schnee", "Blake Belladonna", "Yang Xiao Long"],
  ...["Jaune Arc", "Nora Valkyrie", "Lie Ren", "Pyrrha Nikos"],
  ...["Oscar Pine", "Penny Polendina", "Sun Wukong", "Neptune Vasilias", "Ilia Amitola"],
  ...["Qrow Branwen", "Raven Branwen", "Taiyang Xiao Long", "Ozpin", "Glynda Goodwitch", "Bartholomew Oobleck"],
  ...["Peter Port", "Maria Calavera", "James Ironwood", "Winter Schnee", "Clover Ebi", "Marrow Amin", "Harriet Bree"],
  ...["Robyn Hill", "Pietro Polendina", "Jacques Schnee", "Whitley Schnee", "Ghira Belladonna", "Leonardo Lionheart"],
  ...["Little", "The Cat", "Jinn", "Adam Taurus", "Roman Torchwick", "Neopolitan", "Mercury Black"],
  ...["Emerald Sustrai", "Cinder Fall", "Hazel Rainart", "Tyrian Callows", "Arthur Watts", "Salem"],
];
const WEB_SIZE = 600;
const WEB_RADIUS = 200;
const WEB_SEATS = 20;

const state = { volume: 0, focus: null, pair: null, lens: "n" };

/** The value a pair is ranked and drawn by under the current lens and volume. */
const pairValue = (p) => {
  if (state.lens === "lift") return p.aff ? p.lift : 0;
  return state.volume ? p.vols[state.volume - 1] : p.n;
};
const pairValueText = (p) => (state.lens === "lift" ? `${p.lift.toFixed(1)}×` : nf(pairValue(p)));
const findPair = (a, b) => app.bonds.pairs.find((p) => p.a === a && p.b === b);

export function initBonds() {
  const { bonds } = app;
  $("#bondsSub").textContent =
    `${nf(bonds.exchanges)} exchanges, where one character talks and another answers right after, in the same scene. Tap a name to see who they talk to, or a line or pair to see how that bond changed over the volumes.`;
  $("#bVols").insertAdjacentHTML(
    "beforeend",
    `<button data-v="0" class="on" aria-pressed="true">All</button>` +
      app.story.vols.map(({ v }) => `<button data-v="${v}" aria-pressed="false">V${v}</button>`).join(""),
  );

  $("#bVols").addEventListener("click", (e) => {
    const button = e.target.closest("button");
    if (!button) return;
    state.volume = Number(button.dataset.v);
    state.focus = null;
    markOn("#bVols", button);
    refresh();
  });
  $("#bLens").addEventListener("click", (e) => {
    const button = e.target.closest("button");
    if (!button) return;
    state.lens = button.dataset.l;
    markOn("#bLens", button);
    if (state.lens === "lift") {
      state.volume = 0;
      markOn("#bVols", $('#bVols button[data-v="0"]'));
    }
    $("#bVols").classList.toggle("off", state.lens === "lift");
    refresh();
  });
  // Rows that open a pair: by click, or by Enter / Space when focused.
  const pairOpener = (selector) => (e) => {
    const row = e.target.closest(selector);
    if (!row || (e.type === "keydown" && e.key !== "Enter" && e.key !== " ")) return;
    e.preventDefault();
    state.pair = findPair(row.dataset.a, row.dataset.b);
    renderPair(true);
  };
  const openBoardRow = pairOpener("li");
  const openPartnerRow = pairOpener(".prow[data-a]");
  $("#board").addEventListener("click", openBoardRow);
  $("#board").addEventListener("keydown", openBoardRow);
  $("#bDetail").addEventListener("click", openPartnerRow);
  $("#bDetail").addEventListener("keydown", openPartnerRow);
  $("#web").addEventListener("click", (e) => {
    const node = e.target.closest(".node");
    const edge = e.target.closest(".edge");
    if (node) {
      state.focus = state.focus === node.dataset.id ? null : node.dataset.id;
      drawWeb();
      renderDetail();
    } else if (edge) {
      state.pair = findPair(edge.dataset.a, edge.dataset.b);
      renderPair(true);
    } else if (state.focus) {
      state.focus = null;
      drawWeb();
      renderDetail();
    }
  });
  refresh();
}

function markOn(group, button) {
  for (const b of $$(`${group} button`)) {
    b.classList.toggle("on", b === button);
    b.setAttribute("aria-pressed", String(b === button));
  }
}

function refresh() {
  drawWeb();
  renderBoard();
  renderDetail();
}

function renderBoard() {
  const list = app.bonds.pairs
    .filter((p) => pairValue(p) > 0)
    .sort((a, b) => pairValue(b) - pairValue(a))
    .slice(0, 20);
  $("#boardH").innerHTML =
    state.lens === "lift"
      ? `Closer than chance <em>how many times more often than chance, pairs with ${app.bonds.lift_n}+ exchanges</em>`
      : `Most exchanges${state.volume ? ` <em>in Volume ${state.volume}</em>` : ""}`;
  $("#board").innerHTML = list
    .map((p) => {
      const most = maxOf(p.vols);
      return `<li data-a="${esc(p.a)}" data-b="${esc(p.b)}" tabindex="0"><div><div class="nm">${nameTag(p.a)} × ${nameTag(p.b)}</div>
      <div class="mini" data-tip="Exchanges per volume, V1–V9">${p.vols.map((n) => `<i style="height:${(100 * n) / most}%" data-value="${n}"></i>`).join("")}</div></div><small>${pairValueText(p)}</small></li>`;
    })
    .join("");
}

/** Stable small hash, for gradient ids that survive redraws. */
const hash = (s) => [...s].reduce((h, c) => (h * 31 + c.charCodeAt(0)) | 0, 0);

/** Lines a character speaks in the selected volume, or overall. */
const linesOf = (id) =>
  state.volume ? (app.bonds.lines_by_vol[id]?.[state.volume - 1] ?? 0) : (app.byId.get(id)?.lines ?? 0);

/** The biggest speakers (in the selected volume), seated around a circle in SEATS order. */
function seatCast() {
  const minLines = state.volume ? 8 : 60;
  const cast = SEATS.filter((id) => app.byId.has(id) && linesOf(id) >= minLines)
    .sort((a, b) => linesOf(b) - linesOf(a))
    .slice(0, WEB_SEATS)
    .sort((a, b) => SEATS.indexOf(a) - SEATS.indexOf(b));
  const c = WEB_SIZE / 2;
  return new Map(
    cast.map((id, i) => {
      const angle = (2 * Math.PI * i) / cast.length - Math.PI / 2;
      return [id, { x: c + WEB_RADIUS * Math.cos(angle), y: c + WEB_RADIUS * Math.sin(angle), angle }];
    }),
  );
}

/** One pair as a curved line bowed toward the centre, coloured from one character to the other. */
function edgeMarkup(p, a, b, weight) {
  const { volume, focus } = state;
  const c = WEB_SIZE / 2;
  const bend = 0.18;
  const id = `g${Math.abs(hash(p.a + p.b))}`;
  const dimmed = focus && p.a !== focus && p.b !== focus ? "dimmed" : "";
  const tip = volume
    ? `${p.vols[volume - 1]} exchanges in V${volume}`
    : `${nf(p.n)} exchanges · ${p.lift.toFixed(1)}× what line counts predict`;
  const curve = `M${a.x},${a.y} Q${c + (a.x + b.x - 2 * c) * bend},${c + (a.y + b.y - 2 * c) * bend} ${b.x},${b.y}`;
  return `<defs><linearGradient id="${id}" gradientUnits="userSpaceOnUse" x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}"><stop offset="0" stop-color="${color(p.a)}"/><stop offset="1" stop-color="${color(p.b)}"/></linearGradient></defs>
    <path class="edge ${dimmed}" data-a="${esc(p.a)}" data-b="${esc(p.b)}" data-tip="<b>${esc(shortName(p.a))} × ${esc(shortName(p.b))}</b><br>${tip}" d="${curve}" fill="none" stroke="url(#${id})" stroke-width="${1 + 13 * weight}" stroke-opacity="${0.25 + 0.6 * weight}" stroke-linecap="round"/>`;
}

/** One character as a circle sized by lines, with the name set outside the circle. */
function nodeMarkup(id, { x, y, angle }, biggest, on) {
  const { volume, focus } = state;
  const r = 8 + 18 * Math.sqrt(linesOf(id) / biggest);
  const lx = x + Math.cos(angle) * (r + 8);
  const ly = y + Math.sin(angle) * (r + 8);
  const anchor = Math.cos(angle) > 0.3 ? "start" : Math.cos(angle) < -0.3 ? "end" : "middle";
  return `<g class="node ${on ? "" : "dimmed"}" data-id="${esc(id)}" data-tip="<b>${esc(id)}</b><br>${nf(linesOf(id))} lines${volume ? ` in V${volume}` : ""}"><circle cx="${x}" cy="${y}" r="${r}" fill="${color(id)}" stroke="${id === focus ? "#fff" : "#0c0b0e"}" stroke-width="3"/>
      <text x="${lx}" y="${ly}" text-anchor="${anchor}" dominant-baseline="middle">${esc(shortName(id))}</text></g>`;
}

function drawWeb() {
  const { lens, focus, volume } = state;
  const { bonds } = app;
  const seats = seatCast();
  const edges = bonds.pairs
    .filter((p) => seats.has(p.a) && seats.has(p.b) && pairValue(p) > 0)
    .sort((a, b) => pairValue(a) - pairValue(b));
  const strongest = maxOf(edges.map(pairValue));
  const biggest = maxOf([...seats.keys()].map(linesOf));
  const minWeight = lens === "lift" ? 0.1 : 0.04; // hide hairlines so the strong bonds read
  const linked = (id) => edges.some((p) => (p.a === focus && p.b === id) || (p.b === focus && p.a === id));

  const lines = edges
    .filter((p) => pairValue(p) / strongest >= minWeight)
    .map((p) => edgeMarkup(p, seats.get(p.a), seats.get(p.b), pairValue(p) / strongest));
  const nodes = [...seats].map(([id, seat]) => nodeMarkup(id, seat, biggest, !focus || id === focus || linked(id)));
  $("#web").innerHTML = lines.join("") + nodes.join("");
  $("#webHint").textContent =
    lens === "lift"
      ? `Thicker line = the two answer each other more often than chance would predict from how much each of them talks (pairs with ${bonds.lift_n}+ exchanges and ${bonds.lift_exp}+ expected). Circle size = lines spoken.`
      : `Line thickness = exchanges${volume ? ` in Volume ${volume}` : ""}. Circle size = lines spoken.`;
}

function renderDetail() {
  const { focus, volume, lens } = state;
  if (!focus) {
    $("#bDetail").innerHTML = "";
    if (state.pair) renderPair(false);
    return;
  }
  const partners = app.bonds.pairs
    .filter((p) => (p.a === focus || p.b === focus) && pairValue(p) > 0)
    .sort((a, b) => pairValue(b) - pairValue(a))
    .slice(0, 8);
  const most = maxOf(partners.map(pairValue));
  const rows = partners
    .map((p) => {
      const other = p.a === focus ? p.b : p.a;
      return `<div class="prow click" style="--c:${color(other)}" data-a="${esc(p.a)}" data-b="${esc(p.b)}" tabindex="0"><b class="who">${esc(shortName(other))}</b><div class="bar" style="width:${(100 * pairValue(p)) / most}%"></div><small>${pairValueText(p)}</small></div>`;
    })
    .join("");
  $("#bDetail").innerHTML =
    `<div class="pair"><h3 class="who" style="--c:${color(focus)}">${esc(shortName(focus))}: ${lens === "lift" ? "closer than chance with" : "talks most with"}${volume ? ` <small>in Volume ${volume}</small>` : ""}</h3>
    <div class="people">${rows}</div>
    <p class="hint">Tap a partner to see how their bond moved.</p></div><div id="pairBox"></div>`;
  if (state.pair && (state.pair.a === focus || state.pair.b === focus)) renderPair(false);
}

function renderPair(scroll) {
  const p = state.pair;
  if (!p) return;
  let box = $("#pairBox");
  if (!box) {
    $("#bDetail").innerHTML = `<div id="pairBox"></div>`;
    box = $("#pairBox");
  }
  const most = maxOf(p.vols);
  const peak = p.vols.indexOf(Math.max(...p.vols)) + 1;
  const ratio =
    p.lift >= 1
      ? `<b>${p.lift.toFixed(1)}×</b> as many as chance predicts (${p.exp})`
      : `fewer than chance predicts (${p.exp})`;
  const example = (x) => `<div class="exch"><div class="bub">
        <p style="--c:${color(x.a[0])}">${nameTag(x.a[0])}${esc(x.a[1])}</p><p style="--c:${color(x.b[0])}">${nameTag(x.b[0])}${esc(x.b[1])}</p>
        <small>${esc(episodeLabel(x.v, x.e))}</small></div>${playButton({ ep: `${x.v}-${x.e}`, i: x.i, t: x.t, tint: color(x.a[0]) })}</div>`;
  box.innerHTML = `<div class="pair"><h3>${nameTag(p.a)}<span class="x">×</span>${nameTag(p.b)}</h3>
    <p class="hint"><b>${nf(p.n)}</b> exchanges, ${ratio}. Peak: <b>Volume ${peak}</b>.</p>
    <div class="arc" style="--ca:${color(p.a)};--cb:${color(p.b)}" role="img" aria-label="Bars: their exchanges per volume">${p.vols.map((n, i) => `<div style="height:${Math.max(2, (100 * n) / most)}%" data-value="${n}" data-tip="Volume ${i + 1}: ${n} exchanges">${n ? `<i>${n}</i>` : ""}</div>`).join("")}</div>
    <div class="volx">${p.vols.map((_, i) => `<span>V${i + 1}</span>`).join("")}</div>
    ${p.ex.length ? `<div class="ex">${p.ex.map(example).join("")}</div>` : ""}</div>`;
  if (scroll) box.scrollIntoView({ behavior: "smooth", block: "start" });
}

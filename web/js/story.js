import {
  $,
  ARROW,
  app,
  color,
  episodeLabel,
  episodeTitle,
  esc,
  GROUP_COLOR,
  GROUP_ORDER,
  nameTag,
  nf,
  pc,
  shortName,
} from "./lib.js";

/** The Story tab: four findings, each a headline written from story.json's facts and the chart that shows it. */
export function renderStory() {
  const { totals: T } = app.story;
  $("#lede").textContent =
    `${nf(T.lines)} lines across ${T.episodes} episodes, taken from the fan wiki's speaker-labelled transcripts and timed against the episodes with speech recognition. Nine volumes in, the numbers tell a story the episodes only hint at.`;
  $("#heroStats").innerHTML = [
    [T.lines, "spoken lines"],
    [T.words, "words"],
    [T.main, `characters with ${T.main_min}+ lines`],
    [T.episodes, "episodes"],
  ]
    .map(([n, label]) => `<div><b>${nf(n)}</b><span>${label}</span></div>`)
    .join("");
  $("#fShare").innerHTML = shareFinding();
  $("#fLead").innerHTML = leadFinding();
  $("#fHeat").innerHTML = heatFinding();
  $("#fPairs").innerHTML = pairsFinding();
}

// 01 · share of dialogue by side
function shareFinding() {
  const { vols, facts: F, groups, group_members } = app.story;
  const groupName = Object.fromEntries(groups);
  const segment = (row, g) => {
    const x = row.share[g];
    if (!x) return "";
    const label = g === "rwby" && x > 0.12 ? `<em>${pc(x)}</em>` : "";
    const tip = `<b>Volume ${row.v} · ${esc(groupName[g])}</b><br>${pc(x, 1)} of ${nf(row.lines)} lines`;
    return `<i style="flex:${x};background:${GROUP_COLOR[g]}" data-tip="${tip}">${label}</i>`;
  };
  const columns = vols
    .map(
      (row) =>
        `<div class="col"><div class="stack">${GROUP_ORDER.map((g) => segment(row, g)).join("")}</div><span class="x">V${row.v}</span><span class="x2" data-tip="${row.speakers} characters speak in Volume ${row.v}">${row.speakers}</span></div>`,
    )
    .join("");
  const table = `<table><thead><tr><th>Vol</th>${GROUP_ORDER.map((g) => `<th>${esc(groupName[g])}</th>`).join("")}<th>Lines</th><th>Speakers</th></tr></thead>
    <tbody>${vols.map((r) => `<tr><td>V${r.v}</td>${GROUP_ORDER.map((g) => `<td>${pc(r.share[g])}</td>`).join("")}<td>${nf(r.lines)}</td><td>${r.speakers}</td></tr>`).join("")}</tbody></table>`;
  const members = Object.entries(group_members)
    .map(([g, cast]) => `<b>${esc(groupName[g])}</b>: ${cast.map((c) => esc(c.split(" ")[0])).join(", ")}`)
    .join(". ");
  return `<span class="num">01</span>
    <h2>Team RWBY speak ${pc(F.rwby_first)} of Volume 1. By Volume ${F.rwby_low_v}, ${pc(F.rwby_low)}.</h2>
    <p class="sub">Share of all spoken lines in each volume, by side. As the world grows, the four leads hand the floor to Atlas, Salem's side and a cast that grows from ${F.speakers_first} speakers to ${F.speakers_max}. Volume 9 strands the team in the Ever After, and their share jumps back to ${pc(F.rwby_last)}.</p>
    <div class="legend">${GROUP_ORDER.map((g) => `<span><i style="background:${GROUP_COLOR[g]}"></i>${esc(groupName[g])}</span>`).join("")}</div>
    <div class="share" role="img" aria-label="Stacked bars: share of lines per volume by side">${columns}</div>
    <div class="axisnote"><span>Volume</span><span>Speaking characters</span></div>
    <details class="tbl"><summary>Show as a table</summary><div class="tw">${table}</div>
      <p class="hint">Who belongs to which side: ${members}. Everyone else is "Everyone else".</p></details>`;
}

// 02 · who leads each volume
function leadFinding() {
  const { vols, facts: F } = app.story;
  const rows = vols
    .map((row) => {
      const most = row.top[0][1];
      const bars = row.top
        .map(
          ([who, n], k) =>
            `<div class="lb${k ? " sm" : ""}" style="--c:${color(who)};width:${(100 * n) / most}%" data-tip="<b>${esc(who)}</b><br>${n} lines in Volume ${row.v} (${pc(n / row.lines, 1)})"><b>${esc(shortName(who))}</b><small>${n}</small></div>`,
        )
        .join("");
      return `<div class="lrow"><span class="lv">V${row.v}</span><div class="lbars">${bars}</div></div>`;
    })
    .join("");
  const beaten = F.not_ruby
    .map(
      ([v, who, n, rubyN]) =>
        `${esc(shortName(who))} in Volume ${v} (${n} lines${rubyN == null ? "" : ` to her ${rubyN}`})`,
    )
    .join(" and ");
  const times = ["", "once", "twice"][F.not_ruby.length] ?? `${F.not_ruby.length} times`;
  const outTalked = F.not_ruby.length ? ` She is out-talked ${times}: by ${beaten}.` : "";
  const tied = F.ruby_ties.map(([v, who]) => `${esc(shortName(who))} in Volume ${v}`).join(" and ");
  const ties = tied ? ` She ties ${tied}.` : "";
  return `<span class="num">02</span>
    <h2>Ruby has the most lines in ${F.ruby_leads} of ${vols.length} volumes.</h2>
    <p class="sub">The three biggest speakers of each volume.${outTalked}${ties}</p>
    <div class="lead" role="img" aria-label="Bars: the three biggest speakers of each volume">${rows}</div>`;
}

// 03 · who is in which episode
const HEAT_RAMP = ["#4a3a1c", "#7a5a22", "#b07f28", "#e0a83a", "#ffd677"];
const HEAT_BINS = ["1–2", "3–5", "6–10", "11–20", "21+"];
const heatBin = (n) => (n === 0 ? -1 : n <= 2 ? 0 : n <= 5 ? 1 : n <= 10 ? 2 : n <= 20 ? 3 : 4);
const volumeOf = (ep) => ep.split("-")[0];

function heatFinding() {
  const { eps, rows, who } = app.story.heat;
  const cell = 6;
  const rowH = 16;
  const labelW = 78;
  const volGap = 4;
  const top = 22;
  const volumeStarts = eps.flatMap((ep, i) => (i === 0 || volumeOf(ep) !== volumeOf(eps[i - 1]) ? [i] : []));
  const xOf = (i) => labelW + i * cell + volGap * volumeStarts.filter((s) => s <= i).length;
  const width = xOf(eps.length - 1) + cell + 4;
  const height = top + rows.length * rowH;

  let svg = volumeStarts.map((i, k) => `<text class="vl" x="${xOf(i)}" y="12">V${k + 1}</text>`).join("");
  rows.forEach((counts, y) => {
    const id = who[y];
    svg += `<text class="rl" x="${labelW - 8}" y="${top + y * rowH + rowH / 2 + 1}" style="--c:${color(id)}">${esc(shortName(id))}</text>`;
    counts.forEach((n, i) => {
      const bin = heatBin(n);
      if (bin < 0) return;
      const [v, e] = eps[i].split("-");
      const tip = `<b>${esc(shortName(id))}</b> · V${v} E${e}<br>${esc(episodeTitle(v, e))}<br>${n} line${n > 1 ? "s" : ""}`;
      svg += `<rect x="${xOf(i)}" y="${top + y * rowH + 1}" width="${cell - 1}" height="${rowH - 2}" rx="1" fill="${HEAT_RAMP[bin]}" data-tip="${tip}"/>`;
    });
  });

  return `<span class="num">03</span>
    <h2>Who is in which episode.</h2>
    <p class="sub">One row per character (the ${who.length} biggest speakers), one cell per episode. The brighter the cell, the more lines that episode.</p>
    <p class="callout">Read the gaps: ${heatNotes(eps, rows, who).join("; ")}.</p>
    <div class="heatwrap" tabindex="0" role="region" aria-label="Heatmap, scrolls sideways on small screens"><svg class="heat" viewBox="0 0 ${width} ${height}" width="${width}" height="${height}" role="img" aria-label="Heatmap: lines per character per episode">${svg}</svg></div>
    <div class="ramp"><span>Lines in the episode</span>${HEAT_BINS.map((label, k) => `<span><i style="background:${HEAT_RAMP[k]}"></i>${label}</span>`).join("")}</div>`;
}

/** Notes computed from the grid: where a row ends, and how few of these speak in the last volume. */
function heatNotes(eps, rows, who) {
  const lastEpisode = (id) => {
    const row = rows[who.indexOf(id)];
    if (!row) return null;
    let k = row.length - 1;
    while (k >= 0 && !row[k]) k--;
    return k >= 0 ? eps[k] : null;
  };
  const notes = [];
  // Pyrrha's last lines (V4 E2) are the training recording Jaune plays back, checked against the transcript.
  const pyrrha = lastEpisode("Pyrrha Nikos");
  if (pyrrha) {
    const [v, e] = pyrrha.split("-");
    notes.push(`Pyrrha's row ends in Volume ${v}, Episode ${e}, with the recording Jaune trains to`);
  }
  const lastVolume = volumeOf(eps.at(-1));
  const speaking = rows.filter((row) => row.some((n, i) => n && volumeOf(eps[i]) === lastVolume)).length;
  notes.push(`in Volume ${lastVolume} only ${speaking} of these ${who.length} speak at all`);
  return notes;
}

// 04 · busiest pairs vs tightest pairs
function pairsFinding() {
  const { pairs, lift_n } = app.bonds;
  const [topA, topB, topLift] = app.story.facts.top_aff;
  const busiest = pairs.slice(0, 6);
  const tightest = pairs
    .filter((p) => p.aff)
    .sort((a, b) => b.lift - a.lift)
    .slice(0, 6);
  const row = (p, width, value, tip) =>
    `<div class="prow2" data-tip="${tip}"><span class="pn">${nameTag(p.a)} × ${nameTag(p.b)}</span><div class="bar"><i style="width:${width}%"></i></div><small>${value}</small></div>`;
  const example = pairs.find((p) => p.a === topA && p.b === topB)?.ex[0];
  const exchange = example
    ? `<div class="exch solo"><div class="bub"><p style="--c:${color(example.a[0])}">${nameTag(example.a[0])}${esc(example.a[1])}</p><p style="--c:${color(example.b[0])}">${nameTag(example.b[0])}${esc(example.b[1])}</p><small>${esc(shortName(topA))} and ${esc(shortName(topB))}, ${esc(episodeLabel(example.v, example.e))}</small></div></div>`
    : "";
  return `<span class="num">04</span>
    <h2>The busiest pairs are mostly the leads. The tightest are ${esc(shortName(topA))} and ${esc(shortName(topB))}.</h2>
    <p class="sub">An exchange is one character speaking right after another in the same scene. Raw counts mostly track who has the most lines, so the right column divides by what line counts alone would predict: ${esc(shortName(topA))} and ${esc(shortName(topB))} trade lines ${topLift.toFixed(1)}× as often as their line counts suggest.</p>
    <div class="two">
      <div><h3 class="h4">Most exchanges</h3>${busiest.map((p) => row(p, (100 * p.n) / busiest[0].n, nf(p.n), `${p.n} exchanges; ${p.exp} expected from line counts`)).join("")}</div>
      <div><h3 class="h4">Highest affinity <em>${lift_n}+ exchanges</em></h3>${tightest.map((p) => row(p, (100 * p.lift) / tightest[0].lift, `${p.lift.toFixed(1)}×`, `${p.n} exchanges where line counts predict ${p.exp}`)).join("")}</div>
    </div>
    ${exchange}
    <a class="go" href="#bonds" data-go-tab="bonds">Explore every pair ${ARROW}</a>`;
}

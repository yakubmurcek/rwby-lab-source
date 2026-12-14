// Browser smoke test of both editions in real Chrome, at phone and desktop width:
// - every view renders, with no page error, console error (including CSP violations) or sideways scroll;
// - no "null", "undefined" or "NaN" drawn as text, and no text in a system font (all fonts are self-hosted);
// - character names reach WCAG AA contrast, and axe finds no serious or critical accessibility violation;
// - the public edition has no play button, no search and no reachable full script; the private one has clips;
// - every chart is drawn to scale: each mark's size or position matches the value it carries (data-value), for
//   every character's Voices card and an opened pair (the network and the heatmap are not measured);
// - phone interactions: the volume filter and lens change the board, the quiz answers, a tap shows a tooltip.
// Public: dist/ (run publish first), served with its real _headers. Private: server.py on a free port.
import { spawn } from "node:child_process";
import { readFile } from "node:fs/promises";
import { createServer } from "node:net";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { launch, serveFolder } from "../scripts/browser.mjs";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const PUBLIC = "https://rwby.test";
const VIEWS = ["story", "voices", "bonds", "quiz", "method"];
const WIDTHS = [390, 1280];
const SELF_HOSTED = new Set(["Barlow", "Barlow Condensed"]);
// Characters the self-hosted Latin fonts cover: Latin-1, General Punctuation and the minus sign (tab and newlines
// are layout). Kept as a string: the in-page checks rebuild it, since a function passed to the page can't close over it.
const COVERED = "[^\\t\\n\\r\\u0020-\\u00ff\\u2000-\\u206f\\u2212]";
const axeSource = await readFile(join(root, "node_modules/axe-core/axe.min.js"), "utf8");
const failures = [];
const fail = (where, what) => failures.push(`${where}: ${what}`);

const freePort = () =>
  new Promise((resolve) => {
    const srv = createServer().listen(0, "127.0.0.1", () => {
      const { port } = srv.address();
      srv.close(() => resolve(port));
    });
  });

async function waitFor(url, tries = 50) {
  for (let i = 0; i < tries; i++) {
    try {
      if ((await fetch(url)).ok) return;
    } catch {
      // not listening yet
    }
    await new Promise((r) => setTimeout(r, 100));
  }
  throw new Error(`${url} did not come up`);
}

// ---------- measured inside the page (each function is sent to the browser on its own) ----------

/** Text facts of the visible view: emptiness, a missing value drawn as text, fonts used, uncovered characters. */
function textFacts(covered) {
  const panel = document.querySelector("[role=tabpanel].on");
  const text = panel.textContent;
  const outside = new RegExp(covered, "u");
  const fonts = new Set();
  let strayChar = null;
  const walker = document.createTreeWalker(panel, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const el = node.parentElement;
    if (!node.textContent.trim() || !el.checkVisibility()) continue;
    fonts.add(getComputedStyle(el).fontFamily.split(",")[0].replace(/["']/g, "").trim());
    strayChar ??= node.textContent.match(outside)?.[0] ?? null;
  }
  return {
    empty: text.trim().length < 20,
    missing: text.match(/\b(null|undefined|NaN)\b/)?.[0] ?? null,
    fonts: [...fonts],
    strayChar,
  };
}

/** The lowest WCAG contrast of a coloured name against the lightest panel it can sit on (--panel-2). */
function worstNameContrast() {
  const lum = (rgb) => {
    const [r, g, b] = rgb.map((c) => {
      const s = c / 255;
      return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const probe = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  const rgbOf = (css) => {
    probe.fillStyle = css;
    probe.fillRect(0, 0, 1, 1);
    return [...probe.getImageData(0, 0, 1, 1).data.slice(0, 3)];
  };
  const panel2 = lum([0x1c, 0x19, 0x23]);
  let worst = null;
  for (const el of document.querySelectorAll("[role=tabpanel].on :is(.who, .heat .rl)")) {
    const style = getComputedStyle(el);
    const ratio = (lum(rgbOf(el.matches(".rl") ? style.fill : style.color)) + 0.05) / (panel2 + 0.05);
    if (!worst || ratio < worst.ratio) worst = { ratio, name: el.textContent };
  }
  return worst;
}

function layoutFacts() {
  return {
    sideways: document.documentElement.scrollWidth > innerWidth,
    plays: document.querySelectorAll(".play").length,
    search: Boolean(document.querySelector("#search:not([hidden])")),
  };
}

/**
 * Charts drawn to scale: within one chart, every bar's length divided by its value is the same, and each dot sits
 * in its own volume's column at a height that orders like its value. Returns what is off, in words.
 */
function chartFacts() {
  const panel = document.querySelector("[role=tabpanel].on");
  const off = [];
  const value = (el) => Number.parseFloat(el.dataset.value.replace(/,/g, ""));
  const box = (el) => el.getBoundingClientRect();
  /** Bars of one chart: size ÷ value must agree to within `slack` px of the longest bar. */
  const toScale = (name, marks, size, slack = 2) => {
    const drawn = [...marks].filter((el) => el.checkVisibility() && value(el) > 0);
    if (drawn.length < 2) return;
    const longest = drawn.reduce((a, b) => (value(b) > value(a) ? b : a));
    const perUnit = size(longest) / value(longest);
    for (const el of drawn) {
      const expected = perUnit * value(el);
      if (Math.abs(size(el) - expected) > slack) {
        off.push(
          `${name}: a mark for ${value(el).toPrecision(3)} is ${size(el).toFixed(1)}px, ${expected.toFixed(1)}px to scale`,
        );
        return;
      }
    }
  };
  // Story 01: each column's segments share its height by their value.
  for (const stack of panel.querySelectorAll(".share .stack"))
    toScale("share of dialogue", stack.children, (el) => box(el).height, 2.5);
  // Story 02: one scale for every row.
  toScale("lead bars", panel.querySelectorAll(".lb"), (el) => box(el).width);
  // Story 04: each column of pair bars on its own scale.
  for (const col of panel.querySelectorAll(".two > div"))
    toScale("pair bars", col.querySelectorAll(".prow2"), (el) => box(el.querySelector(".bar i")).width);
  // Voices: share of each volume (2 px minimum height for empty volumes is skipped: value 0).
  toScale("volume bars", panel.querySelectorAll(".volbars > div"), (el) => box(el).height);
  // Voices: style dials. Every dot, marker and median sits at a position linear in its value.
  for (const track of panel.querySelectorAll(".dial .track")) {
    const marks = [...track.children].filter((el) => el.dataset.value);
    const lo = marks.reduce((a, b) => (value(b) < value(a) ? b : a));
    const hi = marks.reduce((a, b) => (value(b) > value(a) ? b : a));
    const centre = (el) => box(el).left + box(el).width / 2;
    const perUnit = (centre(hi) - centre(lo)) / (value(hi) - value(lo) || 1);
    const bad = marks.find((el) => Math.abs(centre(el) - centre(lo) - perUnit * (value(el) - value(lo))) > 1.5);
    if (bad) off.push(`style dial: the mark for ${value(bad).toPrecision(3)} is off its scale`);
  }
  toScale("distinctive words", panel.querySelectorAll(".sig > div"), (el) => box(el.querySelector("i")).width);
  toScale("names they say", panel.querySelectorAll(".people .prow"), (el) => box(el.querySelector(".bar")).width);
  toScale("me, us or you", panel.querySelectorAll(".ivy > div"), (el) => box(el).width, 3);
  // Bonds: each pair's per-volume sparkline and the open pair's per-volume bars.
  for (const mini of panel.querySelectorAll(".mini"))
    toScale("board sparkline", mini.children, (el) => box(el).height, 1);
  toScale("pair per volume", panel.querySelectorAll(".arc > div"), (el) => box(el).height, 2.5);
  // Voices: positivity dots sit over their own volume label and order by value.
  const labels = [...panel.querySelectorAll(".mood + .volx span")];
  const dots = [...panel.querySelectorAll(".mdot")];
  for (const dot of dots) {
    const label = labels.find((l) => l.textContent === `V${dot.dataset.v}`);
    const centre = (r) => r.left + r.width / 2;
    if (!label || Math.abs(centre(box(dot)) - centre(box(label))) > 3)
      off.push(`positivity: the Volume ${dot.dataset.v} dot is not over its label`);
  }
  const sorted = [...dots].sort((a, b) => value(b) - value(a));
  for (let i = 1; i < sorted.length; i++)
    if (value(sorted[i]) < value(sorted[i - 1]) && box(sorted[i]).top < box(sorted[i - 1]).top - 0.5)
      off.push(`positivity: Volume ${sorted[i].dataset.v} is drawn above a higher value`);
  return off;
}

async function axeViolations(page) {
  await page.evaluate(axeSource); // through the debugger, so the page's CSP (rightly) does not apply
  return page.evaluate(async () => {
    const result = await window.axe.run(document.querySelector("[role=tabpanel].on"), { resultTypes: ["violations"] });
    return result.violations
      .filter((v) => v.impact === "serious" || v.impact === "critical")
      .map((v) => `${v.id} (${v.nodes.length}): ${v.nodes[0].target.join(" ")}`);
  });
}

// ---------- checks ----------

async function checkView(page, edition, at, view) {
  const text = await page.evaluate(textFacts, COVERED);
  const layout = await page.evaluate(layoutFacts);
  const worst = await page.evaluate(worstNameContrast);
  if (text.empty) fail(at, "view is empty");
  if (layout.sideways) fail(at, "page scrolls sideways");
  if (text.missing) fail(at, `"${text.missing}" drawn as text`);
  const system = text.fonts.filter((f) => !SELF_HOSTED.has(f));
  if (system.length) fail(at, `text in a system font: ${system.join(", ")}`);
  if (text.strayChar) fail(at, `character the fonts don't cover: ${text.strayChar}`);
  if (worst && worst.ratio < 4.5) fail(at, `name "${worst.name}" contrast ${worst.ratio.toFixed(2)} < 4.5`);
  if (edition === "public" && (layout.plays || layout.search)) fail(at, "clip button or search visible");
  if (edition === "private" && view === "voices" && !layout.plays) fail(at, "no clip buttons");
  for (const v of await axeViolations(page)) fail(at, `axe: ${v}`);
  for (const what of await page.evaluate(chartFacts)) fail(at, what);
}

/** Every character's Voices card and an opened pair are drawn to scale too, not only the default view. */
async function checkEveryChart(page, at) {
  await page.goto(`${PUBLIC}/#voices`);
  await page.waitForSelector("html[data-ready]");
  const ids = await page.$$eval("#vPick .chip", (chips) => chips.map((c) => c.dataset.id));
  for (const id of ids) {
    await page.click(`#vPick .chip[data-id="${id}"]`);
    for (const what of await page.evaluate(chartFacts)) fail(`${at} #voices ${id}`, what);
  }
  await page.goto(`${PUBLIC}/#bonds`);
  await page.waitForSelector("html[data-ready]");
  await page.click("#board li");
  for (const what of await page.evaluate(chartFacts)) fail(`${at} #bonds pair`, what);
}

async function checkEdition(browser, edition, base, serve) {
  for (const width of WIDTHS) {
    const page = await browser.newPage({ viewport: { width, height: 900 } });
    const where = `${edition} ${width}px`;
    page.on("pageerror", (e) => fail(where, `page error: ${e.message}`));
    page.on("console", (m) => m.type() === "error" && fail(where, `console error: ${m.text()}`));
    if (serve) await serve(page);
    for (const view of VIEWS) {
      await page.goto(`${base}/#${view}`);
      await page.waitForSelector("html[data-ready]");
      await page.waitForTimeout(150);
      await checkView(page, edition, `${where} #${view}`, view);
    }
    if (edition === "public" && width > 1000) await checkEveryChart(page, where);
    await page.close();
  }
}

async function checkPhoneInteractions(browser) {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });
  const page = await ctx.newPage();
  page.on("pageerror", (e) => fail("interactions", e.message));
  await serveFolder(page, join(root, "dist"), PUBLIC);
  const open = async (view) => {
    await page.goto(`${PUBLIC}/#${view}`);
    await page.reload();
    await page.waitForSelector("html[data-ready]");
  };
  await open("bonds");
  const before = await page.textContent("#board li small");
  await page.tap('#bVols button[data-v="9"]');
  if (!(await page.textContent("#boardH")).includes("Volume 9")) fail("bonds", "board heading ignores the volume");
  if ((await page.textContent("#board li small")) === before) fail("bonds", "board did not change with the volume");
  await page.tap('#bLens button[data-l="lift"]');
  if (!(await page.textContent("#boardH")).includes("Closer than chance"))
    fail("bonds", "affinity lens did not switch the board");
  await open("quiz");
  await page.tap(".opts button");
  if (!(await page.textContent("#after")).trim()) fail("quiz", "answering shows nothing");
  await page.tap(".next");
  if ((await page.textContent("#after")).trim()) fail("quiz", "Next did not ask a new question");
  await open("story");
  await page.tap(".share .stack i");
  if (await page.isHidden("#tip")) fail("story", "a tap does not show the tooltip");
  const res = await page.evaluate(async () => (await fetch("/data/lines.json")).status);
  if (res !== 404) fail("public", "the full script is reachable");
  await ctx.close();
}

async function checkStaticHTML() {
  const html = await readFile(join(root, "dist/index.html"), "utf8");
  if (!html.includes("<h2>Team RWBY speak")) fail("dist/index.html", "Story is not pre-rendered");
  if (/data-tip=/.test(html)) fail("dist/index.html", "pre-render kept tooltips");
}

const port = await freePort();
const server = spawn("python3", [join(root, "server.py")], {
  stdio: "ignore",
  env: {
    ...process.env,
    PORT: String(port),
    RWBY_CLIPS: join(root, ".clips-test"),
    RWBY_VIDEOS: join(root, ".clips-test"),
  },
});
const browser = await launch();
try {
  await checkStaticHTML();
  await checkEdition(browser, "public", PUBLIC, (page) => serveFolder(page, join(root, "dist"), PUBLIC));
  await waitFor(`http://127.0.0.1:${port}/edition.json`);
  await checkEdition(browser, "private", `http://127.0.0.1:${port}`);
  await checkPhoneInteractions(browser);
} finally {
  await browser.close();
  server.kill();
}
if (failures.length) {
  console.error(`smoke FAILED:\n- ${failures.join("\n- ")}`);
  process.exit(1);
}
console.log(
  `smoke ok: ${VIEWS.length} views x ${WIDTHS.length} widths x 2 editions, axe, fonts, contrast, phone interactions`,
);

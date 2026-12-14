// Browser smoke test of both editions in real Chrome, at phone and desktop width:
// - every view renders, with no page error, console error (including CSP violations) or sideways scroll;
// - no "null", "undefined" or "NaN" drawn as text, and no text in a system font (all fonts are self-hosted);
// - character names reach WCAG AA contrast, and axe finds no serious or critical accessibility violation;
// - the public edition has no play button, no search and no reachable full script; the private one has clips;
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
  if (!(await page.textContent("#boardH")).includes("Tightest"))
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

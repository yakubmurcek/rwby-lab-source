// Pre-render the Story view into dist/index.html: the page draws it with JavaScript from data/*.json, which
// crawlers, link previews and the first paint would otherwise miss. The script re-renders the same markup on load,
// so nothing shifts. Usage: node scripts/prerender.mjs dist
import { readFile, writeFile } from "node:fs/promises";
import { join, resolve } from "node:path";
import { launch, serveFolder } from "./browser.mjs";

const dist = resolve(process.argv[2] ?? "dist");
const origin = "https://rwby.test"; // intercepted, never reaches the network
const browser = await launch();
try {
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await serveFolder(page, dist, origin);
  await page.goto(`${origin}/#story`);
  await page.waitForSelector("html[data-ready]", { timeout: 15000 });
  if (errors.length) throw new Error(`page errors: ${errors.join("; ")}`);
  // Tooltips are left out: the script redraws the view (with them) as soon as it runs.
  const story = await page.$eval("#story", (el) => {
    const copy = el.cloneNode(true);
    for (const node of copy.querySelectorAll("[data-tip]")) node.removeAttribute("data-tip");
    return copy.innerHTML;
  });

  const file = join(dist, "index.html");
  const html = await readFile(file, "utf8");
  const open = /<section id="story"[^>]*>/.exec(html);
  const close = open && html.indexOf("</section>", open.index);
  if (!open || close < 0) throw new Error("no <section id=story> in index.html");
  const start = open.index + open[0].length;
  await writeFile(file, `${html.slice(0, start)}${story}${html.slice(close)}`);
  console.log(`prerendered #story: ${(story.length / 1024).toFixed(0)} KB of markup`);
} finally {
  await browser.close();
}

// Renders the README screenshots (docs/screenshots/) from the built public site in dist/, so they always show the
// current name, copy and data. Run after a visible change: npm run publish && npm run screenshots
import { mkdir } from "node:fs/promises";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { launch, serveFolder } from "./browser.mjs";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const out = join(root, "docs/screenshots");
const ORIGIN = "https://rwby.test"; // https, as the CSP upgrades every request
const PHONE = { width: 390, height: 860 };
const PHONE_VIEWS = ["story", "voices", "bonds", "quiz"];
// README image -> view and the element to crop, at a 700 px wide desktop column.
const CROPS = [
  ["share-by-volume.png", "story", "#fShare"],
  ["who-leads.png", "story", "#fLead"],
  ["voices.png", "voices", "#vCard .card.wide"],
];

async function open(browser, viewport, view) {
  const page = await browser.newPage({ viewport, deviceScaleFactor: 2, reducedMotion: "reduce" });
  await serveFolder(page, join(root, "dist"), ORIGIN);
  await page.goto(`${ORIGIN}/#${view}`);
  await page.waitForSelector("html[data-ready]");
  await page.evaluate(() => document.fonts.ready);
  return page;
}

await mkdir(out, { recursive: true });
const browser = await launch();
try {
  for (const [file, view, selector] of CROPS) {
    const page = await open(browser, { width: 760, height: 1200 }, view);
    await page
      .locator(selector)
      .first()
      .screenshot({ path: join(out, file) });
    await page.close();
  }

  // The phone strip: the top of four views side by side, each as a 390 px phone shows it.
  const shots = [];
  for (const view of PHONE_VIEWS) {
    const page = await open(browser, PHONE, view);
    shots.push((await page.screenshot()).toString("base64"));
    await page.close();
  }
  const strip = await browser.newPage({ viewport: { width: 4 * PHONE.width, height: PHONE.height } });
  await strip.setContent(
    `<body style="margin:0;display:flex;background:#0c0b0e">${shots
      .map((b64) => `<img src="data:image/png;base64,${b64}" style="width:${PHONE.width}px">`)
      .join("")}</body>`,
  );
  await strip.screenshot({ path: join(out, "phones.png") });
  console.log(`${CROPS.length + 1} screenshots written to docs/screenshots/`);
} finally {
  await browser.close();
}

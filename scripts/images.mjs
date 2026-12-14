// Renders the link preview (web/og.png, 1200x630) from the real share-of-dialogue data, so the preview never shows
// a number the page doesn't, and the home-screen icon (web/apple-touch-icon.png, 180x180) from web/icon.svg.
// Run after the data changes: npm run images
import { readFile } from "node:fs/promises";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { launch } from "./browser.mjs";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const web = join(root, "web");
const story = JSON.parse(await readFile(join(web, "data/story.json"), "utf8"));
const font = async (file) => `data:font/woff2;base64,${(await readFile(join(web, "assets", file))).toString("base64")}`;

// Same colours and order as GROUP_COLOR / GROUP_ORDER in web/js/lib.js.
const GROUPS = [
  ["rwby", "#eb6263"],
  ["atlas", "#338ced"],
  ["jnpr", "#d28e05"],
  ["salem", "#9887ef"],
  ["oz", "#0aac23"],
  ["other", "#4a4553"],
];
const pc = (x) => `${Math.round(100 * x)}%`;

async function previewHTML() {
  const { facts: F, totals: T, vols } = story;
  const columns = vols
    .map(
      (r) =>
        `<div class="c"><div class="s">${GROUPS.map(([g, c]) => `<i style="flex:${r.share[g]};background:${c}">${g === "rwby" ? pc(r.share.rwby) : ""}</i>`).join("")}</div><b>V${r.v}</b></div>`,
    )
    .join("");
  return `<!doctype html><html><head><meta charset="utf-8"><style>
@font-face{font-family:B;src:url(${await font("barlow-condensed-700.woff2")});font-weight:700}
@font-face{font-family:B;src:url(${await font("barlow-condensed-600.woff2")});font-weight:600}
body{margin:0;width:1200px;height:630px;background:#0c0b0e;color:#f2eff6;font-family:B;display:grid;grid-template-columns:520px 1fr;gap:40px;padding:56px 60px;box-sizing:border-box}
.k{color:#e3b04b;font-weight:600;letter-spacing:2px;text-transform:uppercase;font-size:24px}
h1{font-size:76px;line-height:.95;margin:14px 0 22px}
h1 span:nth-child(1){color:#d7263d}h1 span:nth-child(2){color:#bfe3f5}h1 span:nth-child(3){color:#8a6fd1}h1 span:nth-child(4){color:#f2c230}
p{font-size:30px;line-height:1.15;color:#c9c3d3;margin:0;font-weight:600}
.f{position:absolute;bottom:52px;left:60px;font-size:22px;color:#938ca0;font-weight:600;letter-spacing:.5px}
.ch{display:grid;grid-template-columns:repeat(${vols.length},1fr);gap:8px;height:470px;align-self:center}
.c{display:flex;flex-direction:column}.s{flex:1;display:flex;flex-direction:column-reverse;gap:3px}
.s i{display:flex;align-items:center;justify-content:center;border-radius:3px;font-style:normal;font-size:20px;color:#1a0b0d;font-weight:700}
.c b{text-align:center;margin-top:8px;font-size:22px}
</style></head><body><div><div class="k">RWBY Lab</div>
<h1>Every spoken line of <span>R</span><span>W</span><span>B</span><span>Y</span>, measured.</h1>
<p>Team RWBY speak ${pc(F.rwby_first)} of Volume 1.<br>By Volume ${F.rwby_low_v}, ${pc(F.rwby_low)}.</p>
<div class="f">${T.lines.toLocaleString("en-US")} lines · ${T.episodes} episodes · share of lines by side, per volume</div></div>
<div class="ch">${columns}</div></body></html>`;
}

const browser = await launch();
try {
  const preview = await browser.newPage({ viewport: { width: 1200, height: 630 } });
  await preview.setContent(await previewHTML());
  await preview.evaluate(() => document.fonts.ready);
  await preview.screenshot({ path: join(web, "og.png") });

  const icon = await browser.newPage({ viewport: { width: 180, height: 180 } });
  const svg = await readFile(join(web, "icon.svg"), "utf8");
  await icon.setContent(
    `<body style="margin:0;background:#0c0b0e">${svg.replace("<svg ", '<svg width="180" height="180" ')}</body>`,
  );
  await icon.screenshot({ path: join(web, "apple-touch-icon.png") });
  console.log("web/og.png and web/apple-touch-icon.png written");
} finally {
  await browser.close();
}

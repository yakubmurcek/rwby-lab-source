// Shared headless-Chrome helpers for the build scripts and the smoke test.
// Chrome: $CHROME if set, else the installed Google Chrome (GitHub's Ubuntu runners have it).
import { readFile } from "node:fs/promises";
import { extname, join, normalize } from "node:path";
import { chromium } from "playwright-core";

export const launch = () =>
  chromium.launch(
    process.env.CHROME
      ? { executablePath: process.env.CHROME, args: ["--font-render-hinting=none"] }
      : { channel: "chrome", args: ["--font-render-hinting=none"] },
  );

const TYPES = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".woff2": "font/woff2",
  ".txt": "text/plain",
  ".xml": "application/xml",
};

/** Parse a Cloudflare `_headers` file into [{ prefix, headers }] (only the "/path/*" and "/*" forms are used). */
export function parseHeaders(text) {
  const rules = [];
  for (const line of text.split("\n")) {
    if (!line.trim() || line.trimStart().startsWith("#")) continue;
    if (!/^\s/.test(line)) rules.push({ prefix: line.trim().replace(/\*$/, ""), headers: {} });
    else {
      const at = line.indexOf(":");
      rules.at(-1).headers[line.slice(0, at).trim().toLowerCase()] = line.slice(at + 1).trim();
    }
  }
  return rules;
}

const headersFor = (rules, path) =>
  Object.assign({}, ...rules.filter((r) => path.startsWith(r.prefix)).map((r) => r.headers));

/**
 * Serve a static folder to a page at `origin` without a server: requests are answered from disk with the folder's
 * `_headers` applied (so the real Content-Security-Policy is enforced), and a missing file is a 404, as on the host.
 */
export async function serveFolder(page, folder, origin) {
  const rules = await readFile(join(folder, "_headers"), "utf8").then(parseHeaders, () => []);
  await page.route(`${origin}/**`, async (route) => {
    const path = decodeURIComponent(new URL(route.request().url()).pathname);
    const file = normalize(join(folder, path.endsWith("/") ? `${path}index.html` : path));
    if (!file.startsWith(normalize(folder))) return route.fulfill({ status: 403 });
    try {
      const body = await readFile(file);
      const headers = {
        ...headersFor(rules, path),
        "content-type": TYPES[extname(file)] ?? "application/octet-stream",
      };
      return route.fulfill({ status: 200, body, headers });
    } catch {
      return route.fulfill({ status: 404, body: "not found" });
    }
  });
}

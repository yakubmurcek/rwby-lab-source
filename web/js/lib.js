/**
 * Shared helpers and the loaded data. No framework and no build step: views write HTML strings, and every value
 * that comes from the data goes through esc() first.
 */

export const $ = (selector, root = document) => root.querySelector(selector);
export const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

const ESCAPES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
export const esc = (value) => String(value).replace(/[&<>"']/g, (c) => ESCAPES[c]);

export const nf = (n) => Number(n).toLocaleString("en-US");
export const pc = (x, digits = 0) => `${(100 * x).toFixed(digits)}%`;
export const signed = (x, digits = 2) => `${x >= 0 ? "+" : ""}${x.toFixed(digits)}`;
export const clock = (seconds) => `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;
export const plural = (n, word) => `${nf(n)} ${word}${n === 1 ? "" : "s"}`;

/** localStorage that never throws (private browsing, storage off): reads fall back, writes are skipped. */
export const store = {
  get(key, fallback) {
    try {
      return JSON.parse(localStorage.getItem(`rwbylab:${key}`)) ?? fallback;
    } catch {
      return fallback;
    }
  },
  set(key, value) {
    try {
      localStorage.setItem(`rwbylab:${key}`, JSON.stringify(value));
    } catch {
      // Storage unavailable: the choice just isn't remembered.
    }
  },
};

export async function getJSON(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${url}: HTTP ${res.status}`);
  return res.json();
}

/**
 * Side colours for the share chart: the show's own colours (Ruby's red, Atlas ice blue, JNPR gold, Salem plum,
 * Ozpin green), toned down. Every pair stays apart under protanopia, deuteranopia and tritanopia (CIELAB distance
 * >= 17 after a Machado 2009 simulation). Everyone else is a soft stripe, not a colour, so it reads as "the rest".
 */
export const GROUP_COLOR = {
  rwby: "#bf4555",
  atlas: "#9fc1d9",
  jnpr: "#cf9f58",
  salem: "#a05882",
  oz: "#5fa481",
  other: "repeating-linear-gradient(135deg, #ffffff1f 0 3px, #ffffff0a 3px 9px)",
};
export const GROUP_ORDER = ["rwby", "atlas", "jnpr", "salem", "oz", "other"];
const NEUTRAL = "#9a9284";

/** An arrow drawn as SVG, so it never depends on a system font having the glyph. */
export const ARROW =
  '<svg class="ico" viewBox="0 0 16 16" aria-hidden="true"><path d="M2 8h11M9 4l4 4-4 4" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>';

/** The loaded data. main.js fills it once, before any view renders. */
export const app = {
  edition: { clips: false, search: false },
  story: null,
  voices: null,
  bonds: null,
  quiz: null,
  byId: new Map(),
};

export const color = (id) => app.byId.get(id)?.color ?? NEUTRAL;
export const shortName = (id) => app.byId.get(id)?.name ?? id.split(" ")[0];
export const episodeTitle = (v, e) => app.story.titles[`${v}-${e}`] ?? "";
export const episodeLabel = (v, e) => `V${v} E${e} · ${episodeTitle(v, e)}`;

/** A character's name in their colour, lightened enough to read on the dark panel (see .who in style.css). */
export const nameTag = (id) => `<b class="who" style="--c:${color(id)}">${esc(shortName(id))}</b>`;

/** A play button for a timed line; empty unless this edition has clips (private.js handles the click). */
export function playButton({ ep, i, t, tint, label = "Play the clip" }) {
  if (!app.edition.clips || t == null) return "";
  return `<button class="play" style="--c:${tint}" data-ep="${ep}" data-i="${i}" data-t="${t}" aria-label="${label}"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 2.5v11l9.5-5.5z" fill="currentColor"/></svg></button>`;
}

/** Dark or white text, whichever reads better on a hex background colour (WCAG relative luminance). */
export function inkOn(hex) {
  const [r, g, b] = [1, 3, 5].map((k) => {
    const c = Number.parseInt(hex.slice(k, k + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  const lum = 0.2126 * r + 0.7152 * g + 0.0722 * b;
  const DARK = 0.0037; // luminance of #0c0b0e
  return (lum + 0.05) / (DARK + 0.05) >= 1.05 / (lum + 0.05) ? "#0c0b0e" : "#fff";
}

/** Max that is never zero, for scaling bars. */
export const maxOf = (values, floor = 1) => Math.max(floor, ...values);

/** A uniformly shuffled copy (Fisher–Yates); sorting by a random comparator is biased. */
export function shuffle(items) {
  const a = [...items];
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

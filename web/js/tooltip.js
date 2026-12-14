import { $, esc } from "./lib.js";

/**
 * One tooltip for every element with a data-tip attribute. The browser decodes the attribute once, so its text is
 * plain again: escape all of it and re-allow only <b>, </b> and <br>, so a wiki title can never become markup.
 * A mouse shows it on hover; touch shows it on tap.
 */
export const tipHTML = (text) => esc(text).replace(/&lt;(\/?b|br)&gt;/g, "<$1>");

export function initTooltip() {
  const tip = $("#tip");
  const place = (e) => {
    const box = tip.getBoundingClientRect();
    const pad = 12;
    let x = e.clientX + pad;
    let y = e.clientY + pad;
    if (x + box.width > innerWidth - 8) x = e.clientX - box.width - pad;
    if (y + box.height > innerHeight - 8) y = e.clientY - box.height - pad;
    tip.style.left = `${Math.max(8, x)}px`;
    tip.style.top = `${Math.max(8, y)}px`;
  };
  const show = (e) => {
    const target = e.target.closest?.("[data-tip]");
    if (!target) {
      tip.hidden = true;
      return;
    }
    tip.innerHTML = tipHTML(target.dataset.tip);
    tip.hidden = false;
    place(e);
  };
  document.addEventListener("pointermove", show);
  document.addEventListener("pointerdown", (e) => {
    if (e.pointerType !== "mouse") show(e);
  });
  document.addEventListener("pointerleave", (e) => {
    if (e.pointerType === "mouse") tip.hidden = true;
  });
  addEventListener(
    "scroll",
    () => {
      tip.hidden = true;
    },
    { passive: true },
  );
}

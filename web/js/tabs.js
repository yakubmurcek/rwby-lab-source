import { $$ } from "./lib.js";

const VIEWS = ["story", "voices", "bonds", "quiz", "method"];
const ALIASES = { scenes: "quiz" }; // links shared before the Quiz tab had its own name

const viewFromHash = () => {
  const name = location.hash.slice(1).split("/")[0];
  return ALIASES[name] ?? name;
};

/**
 * Hash routing, so every view has its own link: #story, #voices, #bonds, #quiz, #method.
 * The tabs follow the ARIA tabs pattern (arrow keys move between them). onShow runs after a view becomes visible.
 */
export function initTabs({ onShow }) {
  const tabs = $$(".tabs [role=tab]");
  const show = (view, { push = false, focus = false } = {}) => {
    const name = VIEWS.includes(view) ? view : "story";
    for (const tab of tabs) {
      const on = tab.dataset.tab === name;
      tab.setAttribute("aria-selected", String(on));
      tab.tabIndex = on ? 0 : -1;
      document.getElementById(tab.getAttribute("aria-controls")).classList.toggle("on", on);
      if (on && focus) tab.focus();
    }
    if (push) history.replaceState(null, "", `#${name}`);
    onShow(name);
  };

  for (const tab of tabs) {
    tab.addEventListener("click", () => {
      show(tab.dataset.tab, { push: true });
      scrollTo({ top: 0 });
    });
    tab.addEventListener("keydown", (e) => {
      const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
      if (!step) return;
      e.preventDefault();
      const next = tabs[(tabs.indexOf(tab) + step + tabs.length) % tabs.length];
      show(next.dataset.tab, { push: true, focus: true });
    });
  }
  addEventListener("hashchange", () => show(viewFromHash()));
  document.addEventListener("click", (e) => {
    const link = e.target.closest("[data-go-tab]"); // in-page links such as "Explore every pair"
    if (!link) return;
    e.preventDefault();
    show(link.dataset.goTab, { push: true });
    scrollTo({ top: 0, behavior: "smooth" });
  });
  show(viewFromHash() || "story");
}

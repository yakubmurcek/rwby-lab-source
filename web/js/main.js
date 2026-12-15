/**
 * RWBY Voice Lab: Story, Voices, Bonds, Quiz and Method. Every number comes from data/*.json, written by
 * pipeline/build/. This module loads the data, then hands it to one module per view.
 */
import { initBonds } from "./bonds.js";
import { $, app, esc, getJSON } from "./lib.js";
import { renderMethod } from "./method.js";
import { ensureQuestion, initQuiz } from "./quiz.js";
import { renderStory } from "./story.js";
import { initTabs } from "./tabs.js";
import { initTooltip } from "./tooltip.js";
import { initVoices } from "./voices.js";

/** Which edition this is. The public copy has a static edition.json with both flags off; no file means the same. */
async function loadEdition() {
  try {
    const edition = await getJSON("edition.json");
    return { clips: edition.clips === true, search: edition.search === true };
  } catch {
    return { clips: false, search: false };
  }
}

async function boot() {
  app.edition = await loadEdition();
  const [story, voices, bonds, quiz] = await Promise.all(
    ["story", "voices", "bonds", "quiz"].map((name) => getJSON(`data/${name}.json`)),
  );
  Object.assign(app, { story, voices, bonds, quiz });
  for (const v of voices.voices) app.byId.set(v.id, v);

  initTooltip();
  renderStory();
  initVoices();
  initBonds();
  initQuiz();
  renderMethod();
  if (app.edition.search) {
    const { initPrivate } = await import("./private.js");
    await initPrivate();
  }
  initTabs({ onShow: (view) => view === "quiz" && ensureQuestion() });
  document.documentElement.dataset.ready = "true"; // for the smoke test and the prerender
}

boot().catch((err) => {
  console.error(err);
  $("main").innerHTML = `<p class="err">Couldn't load the data (${esc(err.message)}). Reload to try again.</p>`;
});

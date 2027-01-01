// Only for Streamlit: it builds its pages piece by piece and changes parts of them after a click.
// So this file watches the page and gives every new part its movement. The movements are in motion.js.
import { touch } from "./touch.js";
import { waiting, wake, numbers, change } from "./motion.js";
export function follow(main, wind) {
  const [add, stop] = waiting(), cards = new WeakSet(), tables = new WeakMap(), untouch = touch(document.body); let top, calm = () => {}, frame = 0;
  const look = () => {
    frame = 0; const banner = main.querySelector(".aw .banner");
    if (banner && banner !== top) { calm(); top = banner; calm = wake(banner, wind); }
    for (const card of main.querySelectorAll('[class*="st-key-tile"]')) {
      if (!cards.has(card)) { cards.add(card); add(card); }
      const cell = card.querySelector("td.num"), before = tables.get(card);
      if (cell && cell !== before?.cell) { const now = numbers(card); if (before) change(card, before.now); tables.set(card, { cell, now }); }   // another measure was picked
    }
  };
  const eye = new MutationObserver(() => { frame ||= requestAnimationFrame(look); });
  eye.observe(main, { childList: true, subtree: true }); look();
  return () => { eye.disconnect(); cancelAnimationFrame(frame); stop(); calm(); untouch(); main.querySelectorAll(".wait").forEach(c => c.classList.remove("wait")); };
}

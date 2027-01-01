// The movements of the first page, for all the other pages: wind over the map, text that types itself,
// cards that come in when you scroll to them, and numbers that run to their value.
import { blow } from "./wind.js";
const still = matchMedia("(prefers-reduced-motion: reduce)").matches;

// The text appears letter by letter. All of it is on the page from the start, so nothing jumps and screen readers get it at once.
function type(node, speed, wait) {
  const walk = document.createTreeWalker(node, NodeFilter.SHOW_TEXT), texts = []; while (walk.nextNode()) texts.push(walk.currentNode);
  const parts = texts.map(t => { const words = t.data, rest = document.createElement("span"); rest.className = "unseen"; rest.textContent = words; t.data = ""; t.after(rest); return { t, rest, words }; });
  let frame, start = performance.now() + wait;
  const step = now => {
    let n = Math.max(0, Math.floor((now - start) / speed)), done = true;
    for (const { t, rest, words } of parts) { t.data = words.slice(0, n); rest.textContent = words.slice(n); if (n < words.length) done = false; n = Math.max(0, n - words.length); }
    if (done) parts.forEach(p => p.rest.remove()); else frame = requestAnimationFrame(step);
  };
  frame = requestAnimationFrame(step); return () => cancelAnimationFrame(frame);
}

function run(node, from, time) {   // "97%" or "1.3 s": only the number moves
  const all = node.textContent, [, number, after] = all.match(/^(-?[\d.]+)(.*)$/) || []; if (still || number === undefined || from === +number) return;
  const digits = number.split(".")[1]?.length || 0, start = performance.now();
  const step = now => { const k = Math.min(1, Math.max(0, (now - start) / time)); node.textContent = k === 1 ? all : (from + (number - from) * (1 - (1 - k) ** 3)).toFixed(digits) + after; if (k < 1 && node.isConnected) requestAnimationFrame(step); };
  requestAnimationFrame(step);
}

// Cards wait until they are on the screen, so nobody misses a chart that draws itself.
// The answer: a function that adds a card, and one that stops.
export function waiting() {
  if (still) return [() => {}, () => {}];
  const eye = new IntersectionObserver(seen => { for (const { isIntersecting, target } of seen) if (isIntersecting) { eye.unobserve(target); target.classList.remove("wait"); target.querySelectorAll(".figures b").forEach(b => run(b, 0, 1300)); } }, { rootMargin: "0px 0px -40px" });
  return [card => { card.classList.add("wait"); eye.observe(card); }, () => eye.disconnect()];
}
export function arrive(page) { const [add, stop] = waiting(); page.querySelectorAll(".tile").forEach(add); return stop; }

// The top of a page: the wind of the next hour blows over the map
export function wake(banner, wind) {
  if (still || !banner) return () => {};
  const canvas = document.createElement("canvas"), watch = new ResizeObserver(() => { canvas.width = banner.clientWidth; canvas.height = banner.clientHeight; });
  canvas.setAttribute("aria-hidden", "true"); banner.prepend(canvas); watch.observe(banner);
  const title = banner.querySelector("h1"), words = banner.querySelector("p"), stops = [blow(canvas, () => wind, 45), type(title, 24, 350), type(words, 9, 450 + title.textContent.length * 24)];
  return () => { watch.disconnect(); stops.forEach(f => f()); };
}

// After a choice, the numbers in the tables run from the old value to the new one
export const numbers = page => [...page.querySelectorAll("td.num")].map(c => parseFloat(c.textContent));
export const change = (page, old) => page.querySelectorAll("td.num").forEach((c, i) => { if (Number.isFinite(old[i])) run(c, old[i], 420); });

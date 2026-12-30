// The mouse: a soft ring follows it, grows over things that can be clicked, and every click gives a flash of light.
const CLICKABLE = "button, a, input, summary, [role=option], [data-m], [data-hour]";
export function touch(root) {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return () => {};
  const layer = document.createElement("div"), ring = document.createElement("i"), fine = matchMedia("(hover: hover) and (pointer: fine)").matches;
  layer.className = "touch"; layer.setAttribute("aria-hidden", "true"); ring.className = "ring"; layer.append(ring); root.append(layer);
  let x = 0, y = 0, rx = 0, ry = 0, frame = 0;
  const place = e => { const r = layer.getBoundingClientRect(); x = e.clientX - r.left; y = e.clientY - r.top; };
  const follow = () => {   // the ring is a little late, so it feels soft
    rx += (x - rx) * .28; ry += (y - ry) * .28; ring.style.translate = `${rx}px ${ry}px`;
    frame = Math.abs(x - rx) + Math.abs(y - ry) > .3 ? requestAnimationFrame(follow) : 0;
  };
  const move = e => { if (!fine || e.pointerType !== "mouse") return; place(e); if (!ring.classList.contains("on")) { rx = x; ry = y; } ring.classList.add("on"); ring.classList.toggle("over", !!e.target.closest?.(CLICKABLE)); frame ||= requestAnimationFrame(follow); };
  const down = e => {
    ring.classList.add("down"); const hit = e.target.closest?.(CLICKABLE); if (!hit) return;
    place(e); const flash = document.createElement("i"); flash.className = "flash" + (hit.closest("[data-warm]") ? " warm" : ""); flash.style.left = x + "px"; flash.style.top = y + "px"; layer.append(flash); flash.onanimationend = () => flash.remove();
  };
  const up = () => ring.classList.remove("down"), out = () => ring.classList.remove("on"), all = [["pointermove", move], ["pointerdown", down], ["pointerup", up], ["pointercancel", up], ["pointerleave", out]];
  for (const [name, f] of all) root.addEventListener(name, f);
  return () => { for (const [name, f] of all) root.removeEventListener(name, f); cancelAnimationFrame(frame); layer.remove(); };
}

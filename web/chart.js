// One line chart, drawn as SVG: measured hours in grey, forecast hours in blue.
// When another measure is chosen, the line moves smoothly from the old shape to the new one.
const HOUR = 3600e3, ms = t => +new Date(t + ":00Z");   // times are Karachi time, read as UTC
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
export const clock = x => DAYS[new Date(x).getUTCDay()] + " " + new Date(x).toISOString().slice(11, 16);

function svg(tag, props = {}, ...children) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(props)) node.setAttribute(k, v);
  node.append(...children);
  return node;
}

// A smooth line through all points. It never goes above or below the real values.
function curve(p) {
  if (p.length < 2) return "";
  const slope = p.slice(1).map((b, i) => (b[1] - p[i][1]) / (b[0] - p[i][0]));
  const m = p.map((_, i) => {
    const a = slope[i - 1], b = slope[i];
    return a === undefined ? b : b === undefined ? a : a * b <= 0 ? 0 : 2 * a * b / (a + b);
  });
  return `M${p[0]}` + p.slice(1).map((b, i) => {
    const a = p[i], w = (b[0] - a[0]) / 3;
    return `C${a[0] + w},${a[1] + m[i] * w} ${b[0] - w},${b[1] - m[i + 1] * w} ${b}`;
  }).join("");
}

// A tiny line for the list of measures
export function sparkline(past, ahead, dots) {
  const all = [...past.y, ...ahead.y], low = Math.min(...all), range = Math.max(...all) - low || 1;
  const p = all.map((v, i) => [i * 110 / (all.length - 1), range === 1 && low === Math.max(...all) ? 25 : 27 - (v - low) / range * 24]), n = past.y.length;
  const path = (points, cls) => dots ? points.filter((_, i) => i % 3 === 0).map(([cx, cy]) => svg("circle", { cx, cy, r: 1.4, class: cls + " dot" })) : [svg("path", { d: curve(points), class: cls })];
  return svg("svg", { viewBox: "-2 0 114 30", class: "spark", "aria-hidden": "true" }, ...path(p.slice(0, n), "was"), ...path(p.slice(n - 1), "next"));
}

function niceTicks(low, high) {
  const rough = (high - low) / 4, power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].map(s => s * power).find(s => s >= rough), ticks = [];
  for (let v = Math.ceil(low / step) * step; v <= high + 1e-9; v += step) ticks.push(+v.toFixed(6));
  return ticks;
}

// box: where to draw. options: height, extremes (write the highest and lowest forecast on the line), onMove (called with the hour under the pointer)
export function lineChart(box, { height, extremes = false, onMove = () => {} }) {
  const root = svg("svg", { class: "plot", height }), id = "g" + Math.random().toString(36).slice(2, 8);
  box.append(root);
  setTimeout(() => root.classList.add("drawn"), 1800);   // the line draws itself only once
  box.tabIndex = 0; box.setAttribute("role", "slider");
  let s, shown, frame, spot = null, width = 0, place;   // shown: the values on the screen now, maybe in the middle of a movement

  function draw() {
    width = box.clientWidth;
    if (!s || !width) return;
    const { points, n, low, high, error } = shown, phone = width < 560;
    const left = extremes ? 0 : 48, top = extremes ? 40 : 30, bottom = height - 44;
    const t0 = points[0][0], t1 = points.at(-1)[0];
    const X = t => left + (t - t0) / (t1 - t0) * (width - left - 1), Y = v => bottom - (v - low) / (high - low || 1) * (bottom - top);
    place = { X, Y, left, top, bottom };
    const at = points.map(([t, v]) => [X(t), Y(v)]), past = at.slice(0, n), ahead = at.slice(n - 1), now = past.at(-1), parts = [];
    root.setAttribute("viewBox", `0 0 ${width} ${height}`);

    if (!extremes) for (const v of s.ticks || niceTicks(s.low, s.high)) {
      const y = Y(v);
      if (y < top - 4 || y > bottom + 1) continue;
      parts.push(svg("line", { x1: left, x2: width, y1: y, y2: y, class: "grid" }), label(left - 10, y + 4, s.tick(v), "end"));
    }
    for (let t = Math.ceil(t0 / (6 * HOUR)) * 6 * HOUR; t <= t1; t += 6 * HOUR) {
      const hour = new Date(t).getUTCHours(), x = X(t);
      if ((phone && hour % 12) || x < left + 16 || x > width - 18) continue;
      parts.push(svg("line", { x1: x, x2: x, y1: bottom, y2: bottom + 5, class: "tickmark" }), label(x, bottom + 21, new Date(t).toISOString().slice(11, 16)));
      if (!hour) parts.push(label(x, bottom + 38, DAYS[new Date(t).getUTCDay()], "middle", "strong"));
    }
    parts.push(svg("line", { x1: left, x2: width, y1: bottom, y2: bottom, class: "axis" }));

    const area = (p, cls, fill) => svg("path", { d: `${curve(p)}L${p.at(-1)[0]},${bottom}L${p[0][0]},${bottom}Z`, class: cls, fill });
    const body = svg("g", { class: "body" });
    if (s.dots) at.forEach(([cx, cy], i) => body.append(svg("circle", { cx, cy, r: 4, class: i < n ? "was dot" : "next dot" })));
    else {
      body.append(area(past, "", `url(#${id}a)`), area(ahead, "", `url(#${id}b)`));
      if (error) {
        const edge = d => points.slice(n - 1).map(([t, v], i) => [X(t), Math.min(bottom, Math.max(top - 24, Y(Math.min(s.ceiling, Math.max(s.floor, v + (i ? d : 0))))))]);
        body.append(svg("path", { d: curve(edge(error)) + curve(edge(-error).reverse()).replace("M", "L") + "Z", class: "band" }));
      }
      body.append(svg("path", { d: curve(past), class: "was" }), svg("path", { d: curve(ahead), class: "next" }));
    }
    parts.push(svg("defs", {}, ...[["a", "fade-was"], ["b", "fade-next"]].map(([k, cls]) => svg("linearGradient", { id: id + k, x1: 0, x2: 0, y1: 0, y2: 1, class: cls }, svg("stop", { offset: 0 }), svg("stop", { offset: 1, "stop-opacity": 0 })))), body);

    // where the measured hours end and the forecast begins
    parts.push(svg("line", { x1: now[0], x2: now[0], y1: 8, y2: bottom, class: "now" }), label(now[0] - 10, 16, "Measured", "end"), label(now[0] + 10, 16, "Forecast", "start", "ahead"),
      svg("circle", { cx: now[0], cy: now[1], r: 5, class: "pulse" }), svg("circle", { cx: now[0], cy: now[1], r: 5, class: "here" }));
    if (extremes) {
      const y = points.slice(n).map(p => p[1]);
      for (const [v, dy] of [[Math.max(...y), -14], [Math.min(...y), 24]]) {
        const [cx, cy] = at[n + y.indexOf(v)];
        parts.push(svg("circle", { cx, cy, r: 4, class: "peak" }), label(Math.min(width - 22, cx), cy + dy, s.tick(Math.round(v)), "middle", "peaktext"));
      }
    }
    const cursor = svg("g", { class: "cursor" });
    parts.push(cursor);
    root.replaceChildren(...parts);
    if (spot !== null) point(spot);
  }
  const label = (x, y, t, anchor = "middle", cls = "") => { const n = svg("text", { x, y, "text-anchor": anchor, class: cls }); n.textContent = t; return n; };

  function point(i) {   // show the value of one hour
    spot = i;
    const cursor = root.querySelector(".cursor");
    if (!cursor) return;
    root.classList.toggle("reading", i !== null);
    cursor.replaceChildren();
    if (i === null) return onMove(null);
    const [t, v] = s.points[i], x = place.X(t), y = place.Y(v), words = `${clock(t)}, ${s.format(v)}`, w = words.length * 7.3 + 22;
    const bx = Math.max(place.left, Math.min(width - w, x - w / 2));
    cursor.append(svg("line", { x1: x, x2: x, y1: 28, y2: place.bottom }), svg("circle", { cx: x, cy: y, r: 6 }),
      svg("rect", { x: bx, y: 0, width: w, height: 28, rx: 8 }), label(bx + w / 2, 19, words));
    box.setAttribute("aria-valuenow", i); box.setAttribute("aria-valuetext", `${words}, ${i < s.n ? "measured" : "forecast"}`);
    onMove({ time: t, value: v, ahead: i >= s.n });
  }
  const nearest = e => { const t = e.clientX - box.getBoundingClientRect().left; let best = 0; s.points.forEach(([x], i) => { if (Math.abs(place.X(x) - t) < Math.abs(place.X(s.points[best][0]) - t)) best = i; }); return best; };
  box.addEventListener("pointermove", e => s && point(nearest(e)));
  box.addEventListener("pointerdown", e => s && point(nearest(e)));
  box.addEventListener("pointerleave", () => point(null));
  box.addEventListener("blur", () => point(null));
  box.addEventListener("keydown", e => {
    const move = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (move) { e.preventDefault(); point(Math.max(0, Math.min(s.points.length - 1, (spot ?? s.n - 1) + move))); }
    if (e.key === "Escape") point(null);
  });
  new ResizeObserver(() => { if (box.clientWidth !== width) draw(); }).observe(box);

  // next: { past, ahead, error, low, high, floor, ceiling, format, tick, ticks, dots, title }
  function show(next) {
    const points = [...next.past.x.map((x, i) => [ms(x), next.past.y[i]]), ...next.ahead.x.map((x, i) => [ms(x), next.ahead.y[i]])];
    const old = shown, before = s;
    s = { ...next, points, n: next.past.x.length };
    spot = null; root.classList.remove("reading");
    box.setAttribute("aria-label", next.title); box.setAttribute("aria-valuemin", 0); box.setAttribute("aria-valuemax", points.length - 1);
    box.setAttribute("aria-valuenow", s.n - 1); box.setAttribute("aria-valuetext", "Use the arrow keys to read each hour");
    cancelAnimationFrame(frame);
    if (before) root.classList.add("drawn");
    if (!old || calm.matches || s.dots || before.dots || old.points.length !== points.length) { shown = s; return draw(); }
    // movement: compare the shapes by their height on the screen, then move every point there
    const start = performance.now(), share = o => o.points.map(([, v]) => (v - o.low) / (o.high - o.low || 1)), a = share(old), size = o => (o.error || 0) / (o.high - o.low || 1), ea = size(old), eb = size(s);
    const step = time => {
      const k = Math.min(1, Math.max(0, (time - start) / 650)), e = 1 - (1 - k) ** 4, span = s.high - s.low || 1;
      shown = k === 1 ? s : { ...s, error: (ea + (eb - ea) * e) * span, points: points.map(([t, v], i) => [t, v + (s.low + a[i] * span - v) * (1 - e)]) };
      draw();
      if (k < 1) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
  }
  return { show };
}

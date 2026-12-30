// "Plan my day": the visitor chooses limits, and this file looks for the hours of the forecast that fit them.
// It only searches in the forecast that the models already made. It never makes a new prediction.
const IDEAS = {   // name: temperature from, to, wind, UV, air quality, only daytime. A starting point that everyone can change.
  "Walk or run": [12, 28, 8, 5, 100, true], "Play cricket": [15, 32, 8, 7, 100, true], "Go cycling": [12, 30, 6, 6, 100, true],
  "Picnic by the sea": [18, 32, 6, 6, 100, true], "Take children to the park": [16, 30, 6, 3, 100, true],
  "Dry clothes outside": [18, 45, 10, 11, 150, true], "Ride a motorbike": [12, 35, 9, 8, 150, false],
};
const LEVELS = [[50, "Good"], [100, "Moderate"], [150, "Higher"]];

export function planForm(has) {   // the inside of the panel
  const slider = (key, title, unit, max, warm) => `<div class="field" ${warm ? "data-warm" : ""}><div class="row"><label for="aw-${key}">${title}</label><b class="v-${key}"></b></div><div class="slide ${warm ? "warm" : ""}"><input type="range" id="aw-${key}" data-key="${key}" min="1" max="${max}" step="1" data-unit="${unit}"><i class="pulse"></i></div></div>`;
  const step = (key, title) => `<div class="step2"><span>${title}</span><button type="button" data-step="${key}" data-by="-1" aria-label="${title}: one degree less">−</button><b class="v-${key}" aria-live="polite"></b><button type="button" data-step="${key}" data-by="1" aria-label="${title}: one degree more">+</button></div>`;
  return `<div class="head"><h2>Plan my day</h2><button type="button" class="close" aria-label="Close Plan my day">✕</button></div>
    <p class="hint">Choose your limits. We look in the forecast for the hours that fit.</p>
    <div class="field"><label for="aw-idea">What do you want to do?</label><div class="combo"><input id="aw-idea" type="text" role="combobox" aria-expanded="false" aria-controls="aw-ideas" autocomplete="off" placeholder="Choose or type"><ul id="aw-ideas" role="listbox"></ul></div></div>
    <div class="field"><span class="label">Temperature</span><div class="steps">${step("from", "From")}${step("to", "To")}</div></div>
    ${has("wind_speed") ? slider("wind", "Wind, at most", " m/s", 15) : ""}
    ${has("us_aqi") ? `<div class="field"><span class="label">Air quality index, at most</span><div class="cards" role="group" aria-label="Air quality index, at most">${LEVELS.map(([v, t], i) => `<button type="button" data-air="${v}"><b>${t}</b><span>up to ${v}</span><i class="bars">${[0, 1, 2].map(k => `<u class="${k <= i ? "fill" : ""}"></u>`).join("")}</i></button>`).join("")}</div></div>` : ""}
    ${has("uv_index") ? slider("uv", "UV index, at most", "", 11, true) : ""}
    <button type="button" class="toggle" role="switch"><i></i>Only daytime, 6 AM to 6 PM</button>
    <div class="peek"><svg viewBox="520 60 900 440" preserveAspectRatio="xMidYMid slice" aria-hidden="true"><defs><clipPath id="aw-peek"><circle cx="750" cy="490" r="0"/></clipPath></defs><path class="land"/><path class="lit" clip-path="url(#aw-peek)"/><g class="sun"><circle cx="1290" cy="170"/><circle cx="1290" cy="170"/><circle cx="1290" cy="170" r="16"/></g></svg><span aria-live="polite"></span></div>
    <button type="button" class="main find">Show the best hours</button>`;
}

// tools: $, $$ (find elements), hours, next (the forecast), has, clock, weekday, region (an SVG path), onFind(result)
export function planner({ $, $$, hours, next, has, clock, weekday, region, still, onFind }) {
  const want = { idea: "Walk or run", from: 12, to: 28, wind: 8, uv: 5, air: 100, day: true }, shown = {}, combo = $("#aw-idea"), list = $("#aw-ideas"), timers = {};
  $$(".peek path").forEach(p => p.setAttribute("d", region));
  const checks = {   // every rule: does hour i fit?
    temperature: i => { const t = next("temperature")[i]; return t >= want.from && t <= want.to; },
    ...(has("wind_speed") && { wind: i => next("wind_speed")[i] <= want.wind }), ...(has("us_aqi") && { "air quality": i => next("us_aqi")[i] <= want.air }), ...(has("uv_index") && { "UV index": i => next("uv_index")[i] <= want.uv }),
    ...(has("precipitation") && { rain: i => next("precipitation")[i] < .1 }), daytime: i => !want.day || (+hours[i].slice(11, 13) >= 6 && +hours[i].slice(11, 13) < 18),
  };
  const search = () => {
    const fit = hours.map((_, i) => Object.values(checks).every(ok => ok(i))), runs = []; fit.forEach((ok, i) => { if (!ok) return; if (fit[i - 1]) runs.at(-1).push(i); else runs.push([i]); });
    const longest = Math.max(0, ...runs.map(r => r.length)), best = runs.find(r => r.length === longest);
    const strict = Object.entries(checks).map(([name, ok]) => [name, hours.filter((_, i) => !ok(i)).length]).sort((a, b) => b[1] - a[1])[0];
    return { fit: new Set(fit.flatMap((ok, i) => ok ? [i] : [])), runs, best, strict, want: { ...want } };
  };
  function count(key, to, after = "") {   // a number runs to its new value
    const boxes = $$(".v-" + key), from = shown[key] ?? to; shown[key] = to; clearInterval(timers[key]); let n = 0; if (!boxes.length) return;
    const put = v => boxes.forEach(b => { b.textContent = Math.round(v) + after; });
    if (still || Math.abs(to - from) < 2) return put(to);
    timers[key] = setInterval(() => { n++; put(from + (to - from) * (1 - (1 - n / 14) ** 3)); if (n === 14) clearInterval(timers[key]); }, 28);
  }
  function show() {
    count("from", want.from, "°"); count("to", want.to, "°"); count("wind", want.wind, " m/s"); count("uv", want.uv);
    $$(".slide input").forEach(e => { e.value = want[e.dataset.key]; const p = (e.value - e.min) / (e.max - e.min) * 100; e.parentNode.style.setProperty("--p", p); e.setAttribute("aria-valuetext", e.value + e.dataset.unit); });
    $$("[data-air]").forEach(b => b.setAttribute("aria-pressed", +b.dataset.air === want.air)); $(".toggle").setAttribute("aria-checked", want.day);
    const n = search().fit.size; $(".peek span").textContent = n ? `${n} of ${hours.length} hours fit` : "No hour fits yet";
    $("#aw-peek circle").style.r = (n ? 140 + 720 * n / hours.length : 0) + "px"; $$(".sun circle").forEach((c, i) => { if (i < 2) c.style.r = 20 + want.uv * (i ? 6 : 11) + "px"; });
  }
  // the list that opens under the text box
  let at = -1; const open = on => { list.classList.toggle("open", on); combo.setAttribute("aria-expanded", on); if (!on) { combo.value = want.idea; at = -1; combo.removeAttribute("aria-activedescendant"); } };
  const options = () => [...list.children].filter(o => o.dataset.idea), mark = i => { at = i; options().forEach((o, k) => o.setAttribute("aria-selected", k === i)); if (options()[i]) { combo.setAttribute("aria-activedescendant", options()[i].id); options()[i].scrollIntoView({ block: "nearest" }); } };
  const pick = idea => { const [from, to, wind, uv, air, day] = IDEAS[idea]; Object.assign(want, { idea, from, to, wind, uv, air, day }); open(false); show(); $$(".slide").forEach(pulse); };
  const fill = word => {
    list.replaceChildren(...Object.keys(IDEAS).filter(k => k.toLowerCase().includes(word.toLowerCase())).map((k, i) => { const li = document.createElement("li"); li.id = "aw-o" + i; li.role = "option"; li.dataset.idea = k; li.textContent = k; li.onpointerenter = () => mark(i); li.onclick = () => pick(k); return li; }));
    if (!list.children.length) list.append(Object.assign(document.createElement("li"), { textContent: "Nothing found. Choose limits below." }));
  };
  combo.onfocus = combo.onclick = () => { if (list.classList.contains("open")) return; combo.select(); fill(""); open(true); mark(Object.keys(IDEAS).indexOf(want.idea)); };
  combo.oninput = () => { fill(combo.value); open(true); mark(0); }; combo.onblur = () => open(false); list.onpointerdown = e => e.preventDefault();
  combo.onkeydown = e => { const n = options().length; if (["ArrowDown", "ArrowUp"].includes(e.key)) { e.preventDefault(); if (!list.classList.contains("open")) combo.onclick(); else if (n) mark((at + (e.key === "ArrowDown" ? 1 : n - 1)) % n); } else if (e.key === "Enter" && options()[at]) pick(options()[at].dataset.idea); else if (e.key === "Escape") { open(false); e.stopPropagation(); } };
  // light runs along a slider when it moves
  const pulse = s => { if (still || s.classList.contains("run")) return; s.classList.add("run"); setTimeout(() => s.classList.remove("run"), 620); };
  $$(".slide input").forEach(e => { e.oninput = () => { want[e.dataset.key] = +e.value; pulse(e.parentNode); show(); }; });
  $$("[data-step]").forEach(b => { b.onclick = () => { const k = b.dataset.step, v = want[k] + +b.dataset.by; if (v < 0 || v > 50 || (k === "from" ? v > want.to : v < want.from)) return; want[k] = v; show(); }; });
  $$("[data-air]").forEach(b => { b.onclick = () => { want.air = +b.dataset.air; b.classList.remove("hit"); void b.offsetWidth; b.classList.add("hit"); show(); }; });
  $(".toggle").onclick = () => { want.day = !want.day; show(); }; $(".find").onclick = () => onFind(search());
  combo.value = want.idea; show();
  return () => Object.values(timers).forEach(clearInterval);
}

// The answer in words. value: the forecast of one measure.
export function planWords({ best, runs, strict, want }, { hours, next, has, clock, weekday }) {
  if (!best) return [`No good hour for: ${want.idea}`, `No hour fits all your limits. The strictest one is ${strict[0]}: ${strict[1]} of ${hours.length} hours do not fit it. Change it and try again.`, []];
  const span = r => r.length > 1 ? `${clock(hours[r[0]])} to ${clock(hours[r.at(-1)])}` : clock(hours[r[0]]), of = m => best.map(i => next(m)[i]), low = Math.min(...of("temperature")).toFixed(0), high = Math.max(...of("temperature")).toFixed(0);
  const more = [low === high ? `${low}°` : `${low}° to ${high}°`, has("us_aqi") && `air quality up to ${Math.max(...of("us_aqi")).toFixed(0)}`, has("wind_speed") && `wind up to ${Math.max(...of("wind_speed")).toFixed(1)} m/s`, has("uv_index") && `UV up to ${Math.max(...of("uv_index")).toFixed(1)}`].filter(Boolean).join(", ");
  return [`${weekday(hours[best[0]])}, ${span(best)}`, `${best.length > 1 ? `These ${best.length} hours in a row fit` : "This hour fits"} your limits: ${more}. No rain is expected.`, runs.filter(r => r !== best).map(r => `${weekday(hours[r[0]])}, ${span(r)}`)];
}

// A clock of 24 hours. The hours that fit are lit.
export function planDial(fit, hours) {
  const p = (h, r) => { const a = h / 24 * 2 * Math.PI - Math.PI / 2; return `${(80 + r * Math.cos(a)).toFixed(1)} ${(80 + r * Math.sin(a)).toFixed(1)}`; };
  return `<svg viewBox="0 0 160 160" role="img" aria-label="${fit.size} of ${hours.length} hours fit">${hours.map((t, i) => { const h = +t.slice(11, 13); return `<path class="${fit.has(i) ? "fit" : ""}" style="animation-delay:${h * 35}ms" d="M${p(h + .1, 58)}A58 58 0 0 1 ${p(h + .9, 58)}"/>`; }).join("")}
    ${[["12am", 0], ["6am", 6], ["12pm", 12], ["6pm", 18]].map(([t, h]) => { const [x, y] = p(h, 39).split(" "); return `<text x="${x}" y="${+y + 4}">${t}</text>`; }).join("")}<text class="n" x="80" y="88">${fit.size}</text></svg><span>of ${hours.length} hours fit</span>`;
}

// The first page: a dark control room with the real map of Karachi in the middle.
// The website and the Streamlit dashboard both use this file. room(box, data, options) draws everything into box.
// The project has data for one place, so every mark on the map is a value for all of Karachi, never for one area.
import { planForm, planner, planWords, planDial } from "./plan.js";
import { touch } from "./touch.js";
const PLACE = { x: 750, y: 490, width: 1440, height: 900 };   // where Karachi is on map.webp
// the built-up area of Karachi on map.webp, from the same road data
const CITY = "M520 269L515 254L527 240L543 234L579 229L610 204L644 189L661 178L680 174L713 177L743 170L784 176L798 175L830 149L883 140L901 123L906 109L920 101L960 93L987 92L1006 83L1021 81L1042 84L1068 98L1086 101L1107 97L1185 133L1249 173L1306 222L1353 277L1377 317L1356 321L1322 314L1306 317L1291 330L1291 356L1300 363L1338 363L1367 348L1390 346L1405 397L1410 448L1404 510L1388 563L1344 641L1324 651L1294 655L1265 681L1246 688L1227 687L1206 678L1181 646L1166 637L1105 637L1055 609L1041 618L1027 619L1016 637L1014 654L1025 675L1059 699L1080 727L1088 767L1072 800L1057 814L1031 819L999 812L924 732L923 723L900 698L843 661L824 628L807 624L706 625L678 610L673 587L690 567L704 576L760 581L771 578L775 571L763 548L718 533L697 516L669 509L651 477L679 438L692 407L685 403L644 400L601 372L567 369L549 362L541 349L548 326L536 306L539 285L520 269Z";
const TEAL = "#2fe3a9", BLUE = "#5f9dfb", PURPLE = "#a97bf5", AMBER = "#f4b740", MUTED = "#93a2ba";
const MEASURES = {   // name, unit, decimals, colour, lowest and highest end of its scale (null: from the data)
  temperature: ["Temperature", "°C", 1, AMBER, null, null], us_aqi: ["Air quality", "AQI", 0, "#efcc42", 0, 150],
  humidity: ["Humidity", "%", 0, BLUE, 0, 60], precipitation_probability: ["Rain chance", "%", 0, BLUE, 0, 100],
  precipitation: ["Rain", "mm", 1, BLUE, 0, 5], wind_speed: ["Wind speed", "m/s", 1, PURPLE, 0, 8],
  wind_direction: ["Wind from", "", 0, PURPLE, 0, 360], uv_index: ["UV index", "", 1, AMBER, 0, 11],
};
const MODELS = { naive: "Yesterday's value", ridge: "Ridge", random_forest: "Random Forest", sarimax: "SARIMAX", lstm: "LSTM" };
const AIR = [[50, "#43c46b", "Good"], [100, "#efcc42", "Moderate"], [150, "#f3933f", "Unhealthy for sensitive groups"], [200, "#e4504b", "Unhealthy"],
  [300, "#b06bd6", "Very unhealthy"], [Infinity, "#c0405a", "Hazardous"]];   // the official US EPA levels
const POINTS = ["North", "North-east", "East", "South-east", "South", "South-west", "West", "North-west"], SHORT = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];
const PARTS = [["Night", BLUE], ["Morning", TEAL], ["Afternoon", AMBER], ["Evening", PURPLE]];   // 6 hours each, from midnight
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

const air = v => AIR.find(([limit]) => Math.round(v) <= limit);
const sector = v => Math.round(((v % 360) + 360) % 360 / 45) % 8;
const hourOf = t => +t.slice(11, 13), clock = t => `${hourOf(t) % 12 || 12} ${hourOf(t) < 12 ? "AM" : "PM"}`;
const day = t => `${+t.slice(8, 10)} ${MONTHS[+t.slice(5, 7) - 1]}`;
const weekday = t => ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"][new Date(t + ":00Z").getUTCDay()];
const show = (m, v) => m === "wind_direction" ? SHORT[sector(v)] : v.toFixed(MEASURES[m][2]);
const between = (v, a, b) => Math.min(b, Math.max(a, v));

// A smooth line through all points. It never goes above or below the real values.
function curve(p) {
  if (p.length < 2) return "";
  const slope = p.slice(1).map((b, i) => (b[1] - p[i][1]) / (b[0] - p[i][0]));
  const m = p.map((_, i) => { const a = slope[i - 1], b = slope[i]; return a === undefined ? b : b === undefined ? a : a * b <= 0 ? 0 : 2 * a * b / (a + b); });
  return `M${p[0]}` + p.slice(1).map((b, i) => { const a = p[i], w = (b[0] - a[0]) / 3; return `C${a[0] + w},${a[1] + m[i] * w} ${b[0] - w},${b[1] - m[i + 1] * w} ${b}`; }).join("");
}

export function room(box, D, { map = "map.webp", onReport = () => {}, ring: cursor = true } = {}) {
  const ready = Object.keys(MEASURES).filter(m => D.forecast[m]?.y.length && D.past[m]?.y.length), has = m => ready.includes(m);
  const next = m => D.forecast[m].y, past = m => D.past[m].y, now = m => past(m).at(-1), hours = D.forecast.temperature.x;
  const low = m => Math.min(...next(m)), high = m => Math.max(...next(m)), still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const scale = m => { const [, , , , a, b] = MEASURES[m]; return a === null ? [low(m) - 1.2, high(m) + .01] : [a, Math.max(b, high(m), now(m))]; };
  const peak = next("temperature").indexOf(high("temperature"));
  let measure = "temperature", hour = 0, spikes = [], timer, frame, picked = null, wind = { angle: 0, speed: 0, rain: 0 };

  // ---------- the frame. Only numbers and fixed words go in here; texts from the data go in with textContent ----------
  const ring = (title, share, color, value) => {
    const length = 2 * Math.PI * 27 * .75;
    return `<div>${title}<svg width="76" height="62" viewBox="0 0 76 64" aria-hidden="true"><g transform="rotate(135 38 34)" fill="none" stroke-width="4" stroke-linecap="round"><circle cx="38" cy="34" r="27" stroke="#223046" stroke-dasharray="${length} 999"/>
      ${share > 0 ? `<circle class="grow" cx="38" cy="34" r="27" stroke="${color}" stroke-dasharray="${between(share, .02, 1) * length} 999" style="filter:drop-shadow(0 0 4px ${color})"/>` : ""}</g><text x="38" y="40" text-anchor="middle" fill="${color}">${value}</text></svg></div>`;
  };
  const half = (from, to, color) => { const p = t => [134 - 96 * Math.cos(Math.PI * t), 104 - 96 * Math.sin(Math.PI * t)]; return `<path d="M${p(from)}A96 96 0 0 1 ${p(to)}" fill="none" stroke="${color}" stroke-width="6" stroke-linecap="round" style="filter:drop-shadow(0 0 6px ${color})"/>`; };
  const thumb = m => {   // a tiny chart of the next 24 hours, on the same scale as the spikes
    const y = next(m), c = MEASURES[m][3], [a, b] = scale(m), X = i => 3 + i * 56 / (y.length - 1), Y = v => 34 - (v - a) / (b - a) * 29, p = y.map((v, i) => [X(i), Y(v)]);
    const body = m === "wind_direction" ? [14, 9, 4].map(r => `<circle cx="31" cy="19" r="${r}" fill="none" stroke="${c}" opacity=".5"/>`).join("") + `<path d="M31 19V6" stroke="#dcc9ff" stroke-width="2.4" stroke-linecap="round" transform="rotate(${y[0]} 31 19)"/>`
      : m === "us_aqi" ? p.filter((_, i) => i % 2 === 0).map(([x, v], i) => `<circle cx="${x}" cy="${v}" r="2.5" fill="${air(y[i * 2])[1]}"/>`).join("")
      : ["humidity", "precipitation_probability", "precipitation"].includes(m) ? p.filter((_, i) => i % 2 === 0).map(([x, v]) => `<rect x="${x - 1.7}" y="${Math.min(v, 32)}" width="3.4" height="${Math.max(2, 34 - v)}" rx="1.5" fill="${c}"/>`).join("")
      : `<path d="${curve(p)}L59,35L3,35Z" fill="${c}" opacity=".22"/><path d="${curve(p)}" fill="none" stroke="${c}" stroke-width="2"/>`;
    return `<svg width="62" height="38" viewBox="0 0 62 38" aria-hidden="true">${body}</svg>`;
  };
  const level = has("us_aqi") ? air(now("us_aqi")) : null;
  box.innerHTML = `<div class="room before"><div class="floor">
    <section class="panel left" aria-label="Now"><div class="head"><h2>Karachi now</h2><span>${day(D.latest)}, ${D.latest.slice(11)}</span></div>
      <div class="card"><h3>Temperature</h3><div class="glow"><span data-count="${now("temperature")}" data-digits="1">${now("temperature").toFixed(1)}</span><small>°C</small></div><div class="pair"><span>Next low<b>${low("temperature").toFixed(1)}°</b></span><span>Next high<b>${high("temperature").toFixed(1)}°</b></span></div></div>
      ${level ? `<div class="card"><h3>Air quality index</h3><b class="aqi" data-count="${now("us_aqi")}" data-digits="0">${now("us_aqi").toFixed(0)}</b><b style="color:${level[1]}">${level[2]}</b><div class="scale"><i style="left:${between(now("us_aqi") / 2, 3, 97)}%;border-color:${level[1]};box-shadow:0 0 18px ${level[1]}"></i></div></div>` : ""}
      <div class="card"><h3>Sky and air</h3><div class="rings">${has("humidity") ? ring("Humidity", now("humidity") / 100, BLUE, now("humidity").toFixed(0) + "%") : ""}${has("precipitation_probability") ? ring("Rain chance", high("precipitation_probability") / 100, TEAL, high("precipitation_probability").toFixed(0) + "%") : ""}${has("uv_index") ? ring("UV index", high("uv_index") / 11, AMBER, high("uv_index").toFixed(1)) : ""}</div>
        ${has("wind_speed") && has("wind_direction") ? `<div class="pair"><span>Wind<b>${now("wind_speed").toFixed(1)} m/s</b></span><span>From<b>${POINTS[sector(now("wind_direction"))]}</b></span></div>` : ""}<p>Rain and UV show the highest value of the next 24 hours.</p></div>
      <div class="card"><h3>Warmest hour</h3><svg class="arc" viewBox="0 0 268 112" role="img" aria-label="Warmest hour of the last and the next 24 hours">${half(.02, .47, BLUE)}${half(.53, .98, TEAL)}
        <text class="big" x="88" y="78" fill="${BLUE}">${Math.max(...past("temperature")).toFixed(1)}°</text><text class="big" x="182" y="78" fill="${TEAL}">${high("temperature").toFixed(1)}°</text><text x="86" y="101">Last 24 hours</text><text x="184" y="101">Next 24 hours</text></svg></div>
      <div class="card model"><h3></h3><b></b><p></p></div></section>
    <section class="stage" aria-label="Forecast on the map of Karachi"><div class="map"></div><svg class="city" viewBox="0 0 1440 900" aria-hidden="true"><defs><linearGradient id="aw-city" x2="1" y2="1"><stop stop-color="#2fe3a9" stop-opacity=".5"/><stop offset="1" stop-color="#3f8cff" stop-opacity=".38"/></linearGradient></defs><path class="area" d="${CITY}"/><path class="edge1" d="${CITY}"/><path class="edge2" d="${CITY}"/></svg><canvas aria-hidden="true"></canvas><svg class="marks"></svg>
      <div class="news"><b></b><p></p><div class="chips"><span class="alerts"></span><button type="button" class="report"></button></div></div>
      <div class="answer" aria-live="polite"><div class="head"><span></span><button type="button" class="back" aria-label="Close the answer">✕</button></div><b></b><p></p><div class="chips"></div><p class="hint">This is a search in the forecast, not a new prediction.</p><button type="button" class="change">Change my limits</button></div><div class="dial"></div>
      <div class="compass"><span></span><svg width="92" height="92" viewBox="0 0 96 96" aria-hidden="true"><circle cx="48" cy="48" r="38" fill="#0b121d" stroke="${TEAL}" stroke-opacity=".6"/>${["N", "E", "S", "W"].map((t, i) => `<text x="${48 + 29 * [0, 1, 0, -1][i]}" y="${52 + 29 * [-1, 0, 1, 0][i]}">${t}</text>`).join("")}<g class="needle"><path d="M48 65V32M42 57l6 9 6-9" fill="none" stroke="${PURPLE}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></g></svg><b></b></div>
      <p class="caption"></p><div class="time"><button type="button" class="play" aria-label="Play the 24 hours"><svg width="14" height="14" viewBox="0 0 14 14"><path d="M3 1.5v11l9-5.500z" fill="currentColor"/></svg></button></div>
      <a class="credit" href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">Map: OpenStreetMap contributors, Overture Maps</a></section>
    <section class="panel right" aria-label="Next 24 hours"><div class="face front"><div class="head"><h2>Next 24 hours</h2><span>Choose a measure</span></div>
      <div class="tiles">${ready.map(m => `<button type="button" data-m="${m}">${thumb(m)}<span>${MEASURES[m][0]}</span></button>`).join("")}</div>
      <table><thead><tr><th>Measure</th><th>Measured now</th><th class="at"></th></tr></thead><tbody>${ready.map(m => `<tr data-m="${m}"><td><i style="background:${MEASURES[m][3]};box-shadow:0 0 8px ${MEASURES[m][3]}"></i>${MEASURES[m][0]} <small>${MEASURES[m][1]}</small></td><td>${show(m, now(m))}</td><td></td></tr>`).join("")}</tbody></table>
      <div class="range"><b></b><div class="bar"><i></i></div><div class="ends"><span></span><span></span></div></div>
      <div class="card both"><div class="legend"><b></b><span><i style="color:${BLUE}">Measured</i> and <i style="color:${TEAL}">forecast</i></span></div><div class="plot"></div></div>
      <button type="button" class="main open">Plan my day</button></div><div class="face plan" inert>${planForm(has)}</div></section></div></div>`;
  const $ = s => box.querySelector(s), $$ = s => [...box.querySelectorAll(s)], root = $(".room"), stage = $(".stage"), marks = $(".marks"), canvas = $("canvas");
  $(".map").style.backgroundImage = `url("${map}")`;

  // ---------- the news card ----------
  const from = new Date(Date.now() + 4 * 3600e3).toISOString().slice(0, 16), active = D.alerts.filter(a => a.ends_at > from).length, report = D.report[0];   // Karachi time, and the last hour still counts
  const wet = has("precipitation") ? next("precipitation").reduce((a, b) => a + b, 0) : 0, t0 = now("temperature"), t1 = high("temperature"), t2 = low("temperature");
  $(".news b").textContent = report ? report.headline : "The next 24 hours in Karachi";
  $(".news p").textContent = (t1 - t0 >= 2 ? `Rising to ${t1.toFixed(0)}°C by ${clock(hours[peak])}` : t0 - t2 >= 2 ? `Falling to ${t2.toFixed(0)}°C by ${clock(hours[next("temperature").indexOf(t2)])}` : "The temperature stays about the same")
    + (wet >= .1 ? `, with ${wet.toFixed(1)} mm of rain expected.` : ", with no rain expected.");
  $(".alerts").textContent = active ? `${active} active alert${active > 1 ? "s" : ""}` : "No active alerts"; $(".alerts").classList.toggle("on", active > 0);
  if (report) { $(".report").textContent = `Read the report of ${day(report.created_at)}, ${report.created_at.slice(11, 16)}`; $(".report").onclick = onReport; } else $(".report").remove();

  // ---------- the marks on the map. They are drawn again when the size changes ----------
  function layout() {
    const W = stage.clientWidth, H = stage.clientHeight; if (!W || !H) return;
    const small = W < 600, f = H / PLACE.height, k = between(Math.min(f, W / 520), .62, 1.12), cx = W / 2, cy = PLACE.y * f;
    const s = Math.max(cx / PLACE.x, (W - cx) / (PLACE.width - PLACE.x), cy / PLACE.y, (H - cy) / (PLACE.height - PLACE.y)) * 1.01;
    for (const e of [$(".map"), $(".city")]) Object.assign(e.style, { width: PLACE.width * s + "px", height: PLACE.height * s + "px", left: cx - PLACE.x * s + "px", top: cy - PLACE.y * s + "px" });
    canvas.width = W; canvas.height = H; marks.setAttribute("viewBox", `0 0 ${W} ${H}`); stage.classList.toggle("small", small);
    const dome = (x, y, r, color, value, label, at) => { const w = label.length * 7 + 20; return `<g class="dome" ${at === undefined ? "" : `data-hour="${at}"`}><ellipse cx="${x}" cy="${y}" rx="${r * 1.25}" ry="${r * .42}" fill="${color}" opacity=".12"/><path d="M${x - r} ${y}A${r} ${r} 0 0 1 ${x + r} ${y}Z" fill="url(#aw-dome)"/><path d="M${x - r} ${y}A${r} ${r} 0 0 1 ${x + r} ${y}" fill="none" stroke="${color}" stroke-width="4" style="filter:drop-shadow(0 0 7px ${color})"/>
      <text x="${x}" y="${y - r * .18}" font-weight="700" font-size="${r * .46}">${value}</text><rect x="${x - w / 2}" y="${y + 9}" width="${w}" height="22" rx="4" fill="#0a1120e6"/><text x="${x}" y="${y + 24.500}" font-size="12.5" font-weight="600">${label}</text></g>`; };
    const parts = new Map(), first = {}; hours.forEach((t, i) => { const key = t.slice(0, 11) + Math.floor(hourOf(t) / 6); parts.set(key, [...parts.get(key) || [], next("temperature")[i]]); first[key] ??= i; });
    const spread = small ? between(W / 390, .9, 1.25) * .52 : between(W / 744, .8, 1.35), spots = [[-258, 394], [-116, 326], [116, 326], [258, 394]];
    const domes = picked ? "" : [...parts].filter(([, v]) => v.length >= 3).slice(0, 4).map(([key, v], i) => {
      const [name, color] = PARTS[+key.at(-1)], x = cx + spots[i][0] * spread, y = spots[i][1] * f, a = Math.min(...v).toFixed(0), b = Math.max(...v).toFixed(0);
      const y0 = y + 34, dx = cx - x, dy = cy - y0, L = Math.hypot(dx, dy), u = 1 - 92 * k / L;   // a dotted line to the big circle: this value is for all of Karachi
      return (u > .12 ? `<path class="link" d="M${x + dx * .06} ${y0 + dy * .06}L${x + dx * u} ${y0 + dy * u}" stroke="${color}"/>` : "") + dome(x, y, (small ? 34 : 40) * k, color, b + "°", small ? name : `${name}, ${a}° to ${b}°`, first[key] + v.indexOf(Math.max(...v)));
    }).join("");
    const pad = small ? 20 : 38, gap = (W - 2 * pad) / (hours.length - 1), rx = Math.min(11, gap * .4), top = 118 * f, base = i => (small ? 745 : 742) * f - 26 * f * ((i - 11.5) / 11.5) ** 2;
    marks.innerHTML = `<defs><linearGradient id="aw-spike" x2="0" y2="1"><stop stop-color="#5ff5c6"/><stop offset="1" stop-color="#1b9c8c" stop-opacity=".12"/></linearGradient><linearGradient id="aw-here" x2="0" y2="1"><stop stop-color="#ffd98a"/><stop offset="1" stop-color="#f4a340" stop-opacity=".15"/></linearGradient><linearGradient id="aw-dome" x2="0" y2="1"><stop stop-color="${BLUE}" stop-opacity=".38"/><stop offset="1" stop-color="#0a1120" stop-opacity=".55"/></linearGradient></defs>`
      + (still ? "" : [0, 1, 2].map(i => `<ellipse class="wave" cx="${cx}" cy="${cy}" rx="${190 * k}" ry="${74 * k}" style="animation-delay:${i * 1.5}s"/>`).join("")) + dome(cx, cy, 86 * k, BLUE, now("temperature").toFixed(1) + "°", "Karachi now") + domes
      + hours.map((_, i) => { const x = pad + i * gap, y = base(i); return `<g class="spike"><ellipse cx="${x}" cy="${y}" rx="${rx}" ry="${rx * .4}"/><path d="M${x} ${y - top}L${x + rx * .82} ${y}A${rx * .82} ${rx * .33} 0 0 1 ${x - rx * .82} ${y}Z" style="transform-origin:${x}px ${y}px;transition-delay:${i * 16}ms"/><g style="transition-delay:${i * 16}ms"><rect x="${x - 19}" y="${y - 9}" width="38" height="19" rx="4"/><text x="${x}" y="${y + 5}" font-size="12.5" font-weight="700"></text></g></g>`; }).join("");
    spikes = [...marks.querySelectorAll(".spike")].map(g => ({ g, foot: g.children[0], cone: g.children[1], tag: g.children[2], x: 0 })); spikes.top = top; spikes.pad = pad; spikes.gap = gap; spikes.every = small ? 5 : gap < 24 ? 4 : 3;
    if (!root.classList.contains("before")) requestAnimationFrame(draw);
  }

  // ---------- numbers that run to their new value ----------
  const running = new Map();
  function tween(node, from, to, put, time) {
    cancelAnimationFrame(running.get(node)); if (still || from === to) return put(to); const start = performance.now();
    const step = t => { const k = between((t - start) / time, 0, 1); put(k === 1 ? to : from + (to - from) * (1 - (1 - k) ** 3)); if (k < 1) running.set(node, requestAnimationFrame(step)); }; running.set(node, requestAnimationFrame(step));
  }
  const run2 = (cell, m, v) => { const from = cell.now ?? v; if (m === "wind_direction") cell.textContent = show(m, v); else tween(cell, from, v, q => { cell.now = q; cell.textContent = show(m, q); }, 260); };

  // ---------- everything that changes with the chosen hour or measure ----------
  function draw() {
    const [name, unit, digits] = MEASURES[measure], y = next(measure), [a, b] = scale(measure), v = y[hour], angle = measure === "wind_direction", degree = measure === "temperature" ? "°" : "";
    spikes.forEach(({ g, foot, cone, tag }, i) => {
      const size = .05 + .95 * (y[i] - a) / (b - a), here = i === hour;
      cone.style.transform = `scaleY(${size})`; tag.style.transform = `translateY(${-spikes.top * size - 16}px)`; g.classList.toggle("here", here); g.classList.toggle("off", !!picked && !picked.has(i)); g.classList.toggle("fit", !!picked?.has(i));
      tag.style.opacity = here || ((!picked || picked.has(i)) && i % spikes.every === hour % spikes.every && Math.abs(i - hour) * spikes.gap > 38) ? 1 : 0; tag.lastChild.textContent = show(measure, y[i]) + degree;
      foot.style.stroke = here ? "" : measure === "us_aqi" ? air(y[i])[1] : "";
    });
    $$(".time button[data-i]").forEach((e, i) => { e.setAttribute("aria-pressed", i === hour); e.classList.toggle("fit", !!picked?.has(i)); }); $$(".tiles button").forEach(e => e.setAttribute("aria-pressed", e.dataset.m === measure));
    $(".at").textContent = "At " + clock(hours[hour]);
    $$("tbody tr").forEach(r => { r.classList.toggle("on", r.dataset.m === measure); run2(r.lastElementChild, r.dataset.m, next(r.dataset.m)[hour]); });
    $(".caption").innerHTML = `<b>${name}${unit ? ", " + unit : ""}.</b> One spike is one hour, for all of Karachi.<span> Tap an hour or a measure.</span>`;
    // the range of this measure, and where the chosen hour is in it
    $(".range").hidden = angle;
    if (!angle) { const l = low(measure), h = high(measure), after = unit === "AQI" || !unit ? "" : unit === "%" || unit === "°C" ? unit : " " + unit; $(".range b").textContent = `${name}, lowest to highest`; $(".range i").style.left = (h > l ? (v - l) / (h - l) * 100 : 0) + "%"; $(".ends").firstChild.textContent = l.toFixed(digits) + after; $(".ends").lastChild.textContent = h.toFixed(digits) + after; }
    // the last and the next 24 hours in one small chart
    const all = [...past(measure), ...y], n = past(measure).length, l = Math.min(a, ...all), h = Math.max(b, ...all), X = i => 5 + i * 258 / (all.length - 1), Y = q => 78 - (q - l) / (h - l) * 66, p = all.map((q, i) => [X(i), Y(q)]), j = n + hour;
    $(".legend b").textContent = name;
    $(".plot").innerHTML = `<svg viewBox="0 0 268 98" role="img" aria-label="${name}, measured and forecast"><defs><linearGradient id="aw-area" x2="0" y2="1"><stop stop-color="${TEAL}" stop-opacity=".35"/><stop offset="1" stop-color="${TEAL}" stop-opacity="0"/></linearGradient></defs>`
      + (angle ? p.map(([x, q], i) => `<circle cx="${x}" cy="${q}" r="1.9" fill="${i < n ? BLUE : TEAL}"/>`).join("") : `<path d="${curve(p.slice(n - 1))}L263,82L${X(n - 1)},82Z" fill="url(#aw-area)"/><path d="${curve(p.slice(0, n))}" fill="none" stroke="${BLUE}" stroke-width="2.4"/><path d="${curve(p.slice(n - 1))}" fill="none" stroke="${TEAL}" stroke-width="2.4"/>`)
      + `<path d="M${X(n - 1)} 6V82" stroke="${MUTED}" stroke-dasharray="2 4"/><circle cx="${X(j)}" cy="${Y(all[j])}" r="5" fill="#0a1120" stroke="${AMBER}" stroke-width="3"/><text x="4" y="96">24 h ago</text><text x="${X(n - 1)}" y="96" text-anchor="middle">Now</text><text x="264" y="96" text-anchor="end">In 24 h</text></svg>`;
    const use = D.in_use?.[measure], err = use?.error;
    $(".model").hidden = !use;
    if (use) { $(".model h3").textContent = `Model for ${name.toLowerCase().replace("uv", "UV").replace("wind from", "wind direction")}`; $(".model b").textContent = MODELS[use.model] || "Backup: yesterday's value"; $(".model p").textContent = err ? `In tests its typical error was about ${err < .1 ? err.toFixed(2) : err.toFixed(1)}${angle ? "°" : unit === "AQI" ? " points" : unit === "%" || unit === "°C" ? unit : unit ? " " + unit : ""}.` : ""; }
    if (has("wind_speed") && has("wind_direction")) { wind = { angle: next("wind_direction")[hour], speed: next("wind_speed")[hour], rain: has("precipitation") ? next("precipitation")[hour] : 0 }; $(".compass span").textContent = "Wind at " + clock(hours[hour]); $(".compass b").textContent = wind.speed.toFixed(1) + " m/s"; $(".needle").style.transform = `rotate(${wind.angle}deg)`; } else $(".compass").hidden = true;
  }

  // ---------- hours: buttons, play, and moving a finger over the spikes ----------
  const stop = () => { clearInterval(timer); timer = 0; $(".play").classList.remove("on"); }, go = i => { hour = between(i, 0, hours.length - 1); draw(); };
  const run = (start, end, step) => { stop(); go(start); $(".play").classList.add("on"); timer = setInterval(() => { if (hour >= end) stop(); else go(hour + 1); }, step); };
  $(".time").append(...hours.map((t, i) => { const b = document.createElement("button"), h = hourOf(t); b.type = "button"; b.dataset.i = i; b.textContent = (h % 12 || 12) + (h % 12 ? "" : h ? "pm" : "am"); b.ariaLabel = clock(t); b.className = h % 6 ? "minor" : h % 12 ? "" : "long"; b.onclick = () => { stop(); go(i); }; return b; }));
  $(".play").onclick = () => timer ? stop() : run(0, hours.length - 1, 420);
  $$(".tiles button").forEach(b => { b.onclick = () => { measure = b.dataset.m; b.classList.remove("hit"); void b.offsetWidth; b.classList.add("hit"); draw(); }; }); $$("tbody tr").forEach(r => { r.onclick = () => { measure = r.dataset.m; draw(); }; });
  marks.onclick = e => { const d = e.target.closest("[data-hour]"); if (d) { stop(); go(+d.dataset.hour); } };
  marks.onpointermove = marks.onpointerdown = e => { const r = marks.getBoundingClientRect(), y = (e.clientY - r.top) / r.height; if (y < .62 || y > .88 || (e.type === "pointermove" && e.pointerType === "mouse" && timer)) return; stop(); const i = Math.round((e.clientX - r.left - spikes.pad) / spikes.gap); if (i !== hour) go(i); };

  // ---------- thin lines that blow the way the forecast wind blows, and rain when the model expects rain ----------
  const lines = Array.from({ length: 90 }, () => ({ x: Math.random(), y: Math.random(), life: Math.random() * 160 })), ink = canvas.getContext("2d");
  function blow() {
    const W = canvas.width, H = canvas.height, wet = wind.rain >= .1, a = wind.angle * Math.PI / 180, dx = -Math.sin(a), dy = Math.cos(a) * .7, speed = .35 * wind.speed, long = wet ? 16 : 34;
    ink.clearRect(0, 0, W, H); ink.lineWidth = 1.3;
    for (const p of lines) {
      const vx = wet ? dx * 1.5 : dx * speed, vy = wet ? 9 : dy * speed, L = Math.hypot(vx, vy) || 1; p.x += vx / W; p.y += vy / H;
      if (--p.life < 0 || p.y > 1.05) Object.assign(p, { x: Math.random(), y: wet ? Math.random() * .6 : Math.random(), life: 160 });
      const x = p.x * W, y = p.y * H, x2 = x - vx / L * long, y2 = y - vy / L * long, g = ink.createLinearGradient(x, y, x2, y2);
      g.addColorStop(0, `rgba(190,220,255,${Math.min(p.life, 160 - p.life) / 80 * .42})`); g.addColorStop(1, "rgba(190,220,255,0)"); ink.strokeStyle = g; ink.beginPath(); ink.moveTo(x, y); ink.lineTo(x2, y2); ink.stroke();
    }
    frame = requestAnimationFrame(blow);
  }

  // ---------- Plan my day: the panel turns over, and the answer lights up the city ----------
  const later = [], wait = (f, t) => later.push(setTimeout(f, still ? 0 : t)), turn = on => { root.classList.toggle("planning", on); $(".plan").inert = !on; $(".front").inert = on; };
  const type = (node, words, speed = 13) => { if (still) { node.textContent = words; return; } let n = 0; node.textContent = ""; const t = setInterval(() => { n += 1; node.textContent = words.slice(0, n); if (n >= words.length) clearInterval(t); }, speed); later.push(t); };
  const focus = where => setTimeout(() => { if (root.getRootNode().activeElement?.tagName !== "INPUT") $(where)?.focus({ preventScroll: true }); }, 460);   // for the keyboard, when the button is visible
  function answer(result) {
    const [title, words, others] = planWords(result, { hours, next, has, clock, weekday }), box = $(".answer"); stop();
    root.classList.add("leaving");   // the panels leave, the map gets the whole screen, the city lights up
    wait(() => {
      picked = result.fit; stage.classList.add("dive"); root.classList.add("wide"); root.classList.remove("leaving"); see(".floor"); layout(); if (result.best) go(result.best[0]); else draw();
      wait(() => stage.classList.remove("dive"), 60); wait(() => root.classList.toggle("glowing", !!result.best), 420);
      $(".answer .head span").textContent = result.want.idea; box.children[1].textContent = ""; box.children[2].textContent = ""; $(".answer .chips").replaceChildren(); $(".dial").innerHTML = "";
      wait(() => { root.classList.add("told"); type(box.children[1], title, 24); $(".dial").innerHTML = planDial(result.fit, hours); focus(".back"); }, 1250); wait(() => type(box.children[2], words), 1900);
      wait(() => $(".answer .chips").replaceChildren(...(others.length ? ["Also good:", ...others] : []).map(t => Object.assign(document.createElement("span"), { textContent: t }))), 1900 + words.length * 14);
    }, 520);
  }
  function home(again) {   // back to the normal page
    later.splice(0).forEach(t => { clearTimeout(t); clearInterval(t); }); root.classList.remove("told", "glowing");
    wait(() => { picked = null; root.classList.add("leaving"); root.classList.remove("wide"); turn(again); layout(); go(peak); see(again ? ".right" : ".floor"); wait(() => root.classList.remove("leaving"), 60); focus(again ? ".find" : ".open"); }, 380);
  }
  const see = place => $(place).scrollIntoView({ block: "start", behavior: still ? "auto" : "smooth" });
  $(".open").onclick = () => { turn(true); see(".right"); focus(".close"); }; $(".close").onclick = () => { turn(false); focus(".open"); }; $(".back").onclick = () => home(false); $(".change").onclick = () => home(true);
  root.onkeydown = e => { if (e.key !== "Escape") return; if (root.classList.contains("told")) home(false); else if (root.classList.contains("planning")) $(".close").click(); };
  const unplan = planner({ $, $$, hours, next, has, clock, weekday, region: CITY, still, onFind: answer }), untouch = cursor ? touch(root) : () => {};

  // ---------- start: the panels slide in, the spikes grow, and the marker walks to the warmest hour ----------
  const watch = new ResizeObserver(layout); watch.observe(stage); layout();
  const begin = [setTimeout(() => { root.classList.remove("before"); $$("[data-count]").forEach(e => tween(e, 0, +e.dataset.count, v => { e.textContent = v.toFixed(e.dataset.digits); }, 1300)); if (still) go(peak); else { draw(); begin.push(setTimeout(() => run(0, peak, 90), 1300)); } }, still ? 0 : 250)];
  if (!still) blow();
  return () => { stop(); unplan(); untouch(); later.forEach(t => { clearTimeout(t); clearInterval(t); }); running.forEach(f => cancelAnimationFrame(f)); begin.forEach(clearTimeout); cancelAnimationFrame(frame); watch.disconnect(); box.replaceChildren(); };
}

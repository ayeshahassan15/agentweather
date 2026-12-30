// The web dashboard. It downloads one JSON file that GitHub Actions makes every hour.
// All text from the data goes in with textContent, so nothing in it can run as code.
import { lineChart, sparkline, clock } from "./chart.js";
const DATA_URL = "https://raw.githubusercontent.com/ayeshahassan15/agentweather/dashboard-data/data.json";

const METRICS = {
  temperature: ["Temperature", "°C", 1], us_aqi: ["Air quality (US AQI)", "", 0],
  precipitation: ["Rain", "mm", 1], precipitation_probability: ["Chance of rain", "%", 0],
  humidity: ["Humidity", "%", 0], uv_index: ["UV index", "", 1],
  wind_speed: ["Wind speed", "m/s", 1], wind_direction: ["Wind direction", "°", 0],
};
const LEVELS = ["advisory", "warning", "severe"];
const MODELS = { naive: "Yesterday's value", ridge: "Ridge", random_forest: "Random forest", sarimax: "SARIMAX", lstm: "LSTM" };
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const COMPASS = ["north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"];
// blue = forecast (or the best), grey = measured, pale grey = everything else, red = drift
const BLUE = "#1c74a8", GREY = "#68707f", PALE = "#c3ced7", RED = "#c8372d";
const INK = "#191e23", MUTED = "#5c676f", GRID = "#e1e7eb", AXIS = "#8a93a3", CLEAR = "rgba(0,0,0,0)";
const PARTS = ["Night", "Morning", "Afternoon", "Evening"];   // 6 hours each, from midnight
const PAGES = { forecast: ["Forecast", forecastPage, "The next 24 hours"], agents: ["Alerts and agents", agentsPage, "Warnings, advice, decisions"],
  monitoring: ["Drift and failures", monitoringPage, "Is anything going wrong?"], models: ["Models", modelsPage, "Which one predicts best"],
  data: ["Explore the data", dataPage, "A year of Karachi weather"], how: ["How it works", howPage, "Every part, step by step"] };
const MEANING = {   // one line under the big chart
  temperature: "The air temperature, 2 metres above the ground.", us_aqi: "A score for dirty air. Up to 50 is good. Above 100 is unhealthy for sensitive people.",
  precipitation: "How much rain falls in each hour.", precipitation_probability: "How likely it is to rain in each hour.",
  humidity: "How much water is in the air. Below 30% feels dry.", uv_index: "How strong the sun is on your skin. From 3, use sun protection.",
  wind_speed: "How fast the wind blows. 10 m/s is 36 km/h.", wind_direction: "Where the wind comes from. Each dot is one hour.",
};
let D, chosen = "temperature", detail = "us_aqi", agent = "all";

// ---------- small helpers ----------
const page = document.getElementById("page");
function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter(c => c !== null && c !== undefined));
  return node;
}
const text = (tag, t, className = "") => el(tag, { textContent: t, className });
const name = m => (METRICS[m] || [m])[0];
const unit = m => METRICS[m][1];
const capital = t => t.charAt(0).toUpperCase() + t.slice(1);
// Times have no zone in the file: they are already Karachi time, so we read and show them as UTC
const at = t => new Date(t + ":00Z");
const when = t => at(t).toLocaleString("en-GB", { timeZone: "UTC", weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const karachiNow = () => new Date(Date.now() + 5 * 3600e3);
const tile = (...parts) => el("section", { className: "tile" }, ...parts);
const note = t => text("p", t, "fine");
const small = t => text("p", t, "small");
const pill = level => text("span", capital(level), "pill " + level);
// wind_speed in a text becomes "wind speed"
const readable = t => t.replace(new RegExp(Object.keys(METRICS).sort((a, b) => b.length - a.length).join("|"), "g"), m => name(m).toLowerCase());

function table(rows, columns) {   // columns: [[key, title, kind]], kind: num, time, long
  const show = (v, kind) => v === null || v === undefined ? "–" : kind === "time" ? when(v)
    : typeof v === "number" && !Number.isInteger(v) ? v.toFixed(2) : String(v);
  return el("div", { className: "rows", tabIndex: 0 }, el("table", {},
    el("thead", {}, el("tr", {}, ...columns.map(([, t, k]) => text("th", t, k)))),
    el("tbody", {}, ...rows.map(r => el("tr", {}, ...columns.map(([key, , k]) => text("td", show(r[key], k), k)))))));
}
function compass(angles) {
  const sum = f => angles.reduce((a, b) => a + f(b * Math.PI / 180), 0);
  return COMPASS[Math.round((Math.atan2(sum(Math.sin), sum(Math.cos)) * 180 / Math.PI + 360) % 360 / 45) % 8];
}
// The official US EPA word for an air quality number
const airWord = v => [[50, "good"], [100, "moderate"], [150, "unhealthy for sensitive groups"], [200, "unhealthy"], [300, "very unhealthy"], [9999, "hazardous"]]
  .find(([limit]) => Math.round(v) <= limit)[1];
// The weather of the next hours in a few words, for the banner
function outlook(current, future, rain) {
  const sky = rain >= .1 ? `${rain.toFixed(1)} mm of rain expected` : "Dry";
  const next = [[Math.min(...future.y), "falling"], [Math.max(...future.y), "rising"]].filter(([v]) => Math.abs(v - current) >= 2)
    .map(([v, word]) => [future.x[future.y.indexOf(v)], word, v]).sort((a, b) => a[0] < b[0] ? -1 : 1)[0];
  return next ? `${sky}, ${next[1]} to ${next[2].toFixed(0)}°C by ${next[0].slice(11)}` : sky + ", temperature stays about the same";
}
// The dark box at the top of every page. numbers: [[value, words]], the first one is the biggest.
function banner(title, t, who, date, numbers) {
  return el("section", { className: "banner" }, date ? text("div", date, "date") : null, text("h1", title), el("p", {}, t, who ? " " : "", who ? text("b", who) : null),
    numbers ? el("div", { className: "numbers" }, ...numbers.map(([v, words]) => el("div", {}, text("b", v), text("span", words)))) : null);
}
function card(title, value, u, about) {
  return el("section", { className: "tile card" }, text("div", title, "label"),
    el("div", { className: "big" + (/^[A-Z]/.test(value) ? " words" : "") }, value, text("small", u)), text("div", about, "small"));
}
const section = (title, t) => el("div", { className: "section" }, text("h2", title), text("p", t));
const made = (t, who) => el("p", { className: "made" }, t + " ", text("b", who));

// ---------- charts ----------
function chart(title, traces, layout = {}, height = 260) {
  const box = el("div", { className: "chart", role: "img", ariaLabel: title });
  const { xaxis, yaxis, ...rest } = layout;
  requestAnimationFrame(() => Plotly.newPlot(box, traces, {
    height, margin: { l: 0, r: 8, t: 12, b: 0 }, paper_bgcolor: CLEAR, plot_bgcolor: CLEAR, hoverlabel: { bgcolor: "#1b2025", font: { color: "#fff" } },
    font: { family: "Hanken Grotesk, sans-serif", size: 13, color: MUTED }, hovermode: "x unified", bargap: 0.2, showlegend: false,
    xaxis: { showgrid: false, linecolor: AXIS, zeroline: false, automargin: true, fixedrange: true, ...xaxis },
    yaxis: { gridcolor: GRID, zeroline: false, automargin: true, fixedrange: true, nticks: 5, ...yaxis }, ...rest,
  }, { displayModeBar: false, responsive: true }));
  return box;
}
const suffix = m => ({ ticksuffix: unit(m) ? " " + unit(m) : "" });
function line(label, s, color) {
  return { x: s.x, y: s.y, name: label, mode: "lines", line: { width: 2.5, color }, hovertemplate: "%{y:.1f}" };
}
function bars(title, x, y, m) {
  return tile(text("h2", title), chart(title, [{ type: "bar", x, y, marker: { color: BLUE, cornerradius: 3 }, hovertemplate: "%{y:.3~g}<extra></extra>" }],
    { hovermode: "closest", yaxis: m ? suffix(m) : {} }));
}
function sideBars(title, names, x, layout = {}, extra = {}, height = 300) {
  return chart(title, [{ type: "bar", orientation: "h", y: names, x, marker: { color: BLUE, cornerradius: 3 }, hovertemplate: "%{x:.3~g}<extra></extra>", ...extra }],
    { hovermode: "closest", ...layout, xaxis: { showgrid: true, gridcolor: GRID, linecolor: CLEAR, ...layout.xaxis },
      yaxis: { autorange: "reversed", showgrid: false, nticks: names.length, ticksuffix: "  ", tickfont: { color: INK, size: 14 } } }, height);
}
function key(...items) {   // [[label, class of the line]]
  return el("div", { className: "key" }, ...items.map(([t, kind]) => el("span", {}, el("i", { className: kind || "" }), t)));
}

// ---------- pages ----------
function forecastPage() {
  const ready = Object.keys(METRICS).filter(m => D.forecast[m] && D.forecast[m].y.length);
  if (!ready.includes("temperature")) return page.append(banner("Karachi", "There are no forecasts yet.", "They appear after the agents have run."));

  const t = D.forecast.temperature, sum = m => D.forecast[m].y.reduce((a, b) => a + b, 0), now = m => D.past[m].y.at(-1);
  const most = m => Math.max(...D.forecast[m].y), least = m => Math.min(...D.forecast[m].y), has = m => ready.includes(m);
  const date = at(D.latest).toLocaleDateString("en-GB", { timeZone: "UTC", weekday: "long" }) + ", " + at(D.latest).toLocaleDateString("en-GB", { timeZone: "UTC", day: "numeric", month: "long", year: "numeric" });
  page.append(stage(date, t, [
    ...(has("us_aqi") ? [[now("us_aqi").toFixed(0), "Air quality now", airWord(now("us_aqi"))]] : []),
    ...(has("precipitation_probability") ? [[most("precipitation_probability").toFixed(0) + "%", "Highest chance of rain", "in the next 24 hours"]] : []),
    ...(has("humidity") ? [[now("humidity").toFixed(0) + "%", "Humidity now", `${least("humidity").toFixed(0)} to ${most("humidity").toFixed(0)}% ahead`]] : []),
  ], outlook(now("temperature"), t, has("precipitation") ? sum("precipitation") : 0)));

  const worst = {};   // the worst alert of each measure
  for (const a of alertsNow()) if (!worst[a.metric] || LEVELS.indexOf(a.level) > LEVELS.indexOf(worst[a.metric].level)) worst[a.metric] = a;
  page.append(...Object.values(worst).map(alertCard));

  const ahead24 = m => {   // the next 24 hours of one measure in a few words
    const digits = m === "temperature" ? 0 : METRICS[m][2], after = m === "us_aqi" ? "" : ["%", "°C"].includes(unit(m)) ? unit(m) : " " + unit(m);
    return (m === "wind_direction" ? compass(D.forecast[m].y) + " next" : m === "precipitation" ? sum(m).toFixed(1) + " mm in total"
      : (["precipitation_probability", "uv_index"].includes(m) ? "up to " : least(m).toFixed(digits) + " to ") + most(m).toFixed(digits) + after).trim();
  };
  if (!ready.includes(detail)) detail = "temperature";
  const head = el("div", { className: "charthead" }), plot = el("div", { className: "plotbox" }), big = lineChart(plot, { height: 380 });
  const show = m => {   // the title and the chart of one measure
    detail = m;
    for (const b of list.children) b.setAttribute("aria-pressed", b.dataset.metric === m);
    const use = D.in_use?.[m], error = m === "wind_direction" ? 0 : use?.error || 0;
    head.replaceChildren(text("h3", name(m)), small(MEANING[m]));
    const about = error < .1 ? error.toFixed(2) : error.toFixed(1), after = m === "us_aqi" ? " points" : unit(m) === "%" ? "%" : unit(m) ? " " + unit(m) : "";
    foot.textContent = (error ? `The blue area shows the usual error of the forecast, about ${about}${after}. ` : "") + (MODELS[use?.model] ? `Model in use: ${MODELS[use.model]}.` : "");
    big.show(series(m));
  };
  const list = el("div", { className: "measures" }, ...ready.map(m => {
    const wind = m === "wind_direction", b = el("button", { type: "button", onclick: () => show(m) },
      el("span", { className: "what" }, text("b", m === "us_aqi" ? "Air quality" : name(m)), text("span", ahead24(m))), sparkline(D.past[m], D.forecast[m], wind),
      el("span", { className: "value" }, wind ? capital(compass([now(m)])) : now(m).toFixed(METRICS[m][2]), wind ? null : text("small", unit(m))));
    b.dataset.metric = m;
    return b;
  })), foot = text("p", "", "small");
  page.append(section("Every measure, hour by hour", "Choose a measure to see its chart. Under each name is the next 24 hours. Grey is what was measured, blue is the forecast."),
    el("section", { className: "tile explorer" }, list, el("div", { className: "view" }, head, plot, foot)));
  show(detail);

  const calm = !Object.keys(worst).length, report = D.report[0], old = D.alerts[0];
  page.append(el("div", { className: "wide" },
    report ? el("article", { className: "tile story" }, text("h2", report.headline), ...report.body.split("\n").filter(p => p.trim()).map(p => text("p", p)),
      small(`Written by the ${report.source === "llm" ? "Weather Report Agent" : "backup text"}, ${when(report.created_at)}`)) : null,
    el("div", { className: "stack" }, dayParts(t, has),
      calm ? tile(text("h3", "No active alerts"), text("p", "The Alert Agent checks every forecast, every hour." + (old ? ` The last alert was for ${name(old.metric).toLowerCase()}, ${when(old.starts_at)}.` : ""))) : null)),
  tile(el("details", {}, text("summary", "Show the forecasts as a table"),
    table(t.x.map(x => ({ x, ...Object.fromEntries(ready.map(m => [m, D.forecast[m].y[D.forecast[m].x.indexOf(x)]?.toFixed(1)])) })),
      [["x", "Time", "time"], ...ready.map(m => [m, name(m), "num"])]))));
}

// The dark top of the forecast page: the temperature now, and its line. Moving over the line changes the big number.
function stage(date, t, facts, words) {
  const now = D.past.temperature.y.at(-1), value = text("span", ""), hour = text("div", "", "hour"), said = text("p", "", "said"), plot = el("div", { className: "plotbox" });
  const read = p => {
    value.textContent = (p ? p.value : now).toFixed(1);
    hour.textContent = p ? `${clock(p.time)}, ${p.ahead ? "forecast" : "measured"}` : `${date}, ${D.latest.slice(11)}`;
    said.textContent = p ? p.ahead ? "What the model expects at this hour" : "What was measured at this hour" : words;
  };
  read(null);
  const line = lineChart(plot, { height: 270, extremes: true, onMove: read });
  line.show(series("temperature", 2.2));
  return el("section", { className: "banner stage" }, el("div", { className: "top" },
    el("div", {}, text("h1", "Karachi Weather Forecast"), hour, el("div", { className: "degrees" }, value, text("sup", "°C")), said),
    el("dl", { className: "facts" }, ...facts.map(([v, title, more]) => el("div", {}, text("dt", title), text("dd", v), text("span", more))))), plot);
}

// Everything the line chart needs to draw one measure. room: how much free space above and below the line.
function series(m, room = 1) {
  const past = D.past[m], ahead = D.forecast[m], u = unit(m) ? (unit(m) === "%" ? "" : " ") + unit(m) : "", angle = m === "wind_direction";
  const error = angle ? 0 : D.in_use?.[m]?.error || 0, all = [...past.y, ...ahead.y], floor = m === "temperature" ? -Infinity : 0, ceiling = unit(m) === "%" ? 100 : Infinity;
  const pad = Math.max(error, (Math.max(...all) - Math.min(...all)) * .12, m === "precipitation" ? .9 : .2) * room;
  return { past, ahead, error, floor, ceiling, dots: angle, title: `${name(m)}, measured and forecast`,
    low: angle ? 0 : m === "temperature" ? Math.min(...all) - pad : 0, high: angle ? 360 : Math.min(ceiling, Math.max(...all) + pad),
    ticks: angle ? [0, 90, 180, 270, 360] : null, tick: v => angle ? ["N", "E", "S", "W", "N"][v / 90] : v + (m === "temperature" ? "°" : unit(m) === "%" ? "%" : ""),
    format: v => angle ? COMPASS[Math.round(v / 45) % 8] : v.toFixed(METRICS[m][2]) + u };
}

// The next four parts of the day. Each bar goes from the lowest to the highest temperature of that part.
function dayParts(t, has) {
  const parts = new Map(), low = Math.min(...t.y), range = Math.max(...t.y) - low || 1;
  for (const x of t.x) { const k = x.slice(0, 11) + Math.floor(x.slice(11, 13) / 6); parts.set(k, [...parts.get(k) || [], x]); }
  return tile(text("h3", "The day in four parts"), el("div", { className: "parts" }, ...[...parts].filter(([, hours]) => hours.length >= 3).slice(0, 4).map(([k, hours]) => {
    const y = m => hours.map(x => D.forecast[m].y[D.forecast[m].x.indexOf(x)]).filter(v => v !== undefined), min = Math.min(...y("temperature")), max = Math.max(...y("temperature"));
    const bar = el("i"); bar.style.left = (min - low) / range * 100 + "%"; bar.style.width = Math.max(5, (max - min) / range * 100) + "%";
    const more = [has("us_aqi") && `Air quality ${(y("us_aqi").reduce((a, b) => a + b, 0) / y("us_aqi").length).toFixed(0)}`, has("precipitation_probability") && `rain ${Math.max(...y("precipitation_probability")).toFixed(0)}%`];
    return el("div", {}, el("div", {}, text("b", PARTS[k.at(-1)]), text("span", at(hours[0]).toLocaleDateString("en-GB", { timeZone: "UTC", weekday: "long" }))),
      el("div", { className: "span" }, text("span", min.toFixed(0) + "°"), el("div", { className: "track" }, bar), text("span", max.toFixed(0) + "°")), text("small", more.filter(Boolean).join(", ")));
  })));
}

// An alert counts until the end of its last hour
const alertsNow = () => { const from = new Date(karachiNow() - 3600e3).toISOString().slice(0, 16); return D.alerts.filter(a => a.ends_at > from); };
const alertCard = a => tile(el("div", { className: "alert" }, pill(a.level), text("h3", name(a.metric)), small(`${when(a.starts_at)} to ${when(a.ends_at)}`),
  el("div", { className: "three" }, ...[["General public", a.general_public], ["Sensitive groups", a.sensitive_groups],
    ["Outdoor workers", a.outdoor_workers]].map(([t, body]) => el("div", {}, text("h4", t), text("p", body))))));

function agentsPage() {
  page.append(banner("Alerts and agents", "Fixed rules check every forecast for danger, and the LLM writes the advice for three groups of people.", "Made by the Alert Agent, every hour."));
  const active = alertsNow(), past = D.alerts.filter(a => !active.includes(a));
  page.append(...(active.length ? active.map(alertCard) : [tile(text("p", "No active alerts right now."))]));
  if (past.length) page.append(tile(el("details", {}, text("summary", `Past alerts (${past.length})`),
    table(past.map(a => ({ ...a, metric: name(a.metric) })), [["starts_at", "From", "time"], ["ends_at", "To", "time"], ["metric", "Metric"],
      ["level", "Level"], ["general_public", "Message", "long"]]))));
  page.append(tile(text("h2", "What the agents decided"), ...(D.decisions.length ? [
    made("The four agents work one after the other: Forecast, Alert, Weather Report, Drift. Each choice they make is saved here.", "Saved in the agent decision log in Hopsworks."),
    pills(["all", ...[...new Set(D.decisions.map(d => d.agent))].sort()], agent, capital, a => { agent = a; }),
    table(D.decisions.filter(d => agent === "all" || d.agent === agent).map(d => ({ ...d, agent: capital(d.agent), decision: readable(d.decision).replaceAll("_", " ") })),
      [["time", "Time", "time"], ["agent", "Agent"], ["decision", "Decision"], ["detail", "Detail"]])] : [note("The agents have not run yet.")])));
}

function monitoringPage() {
  const drift = (kind, title, help) => {
    const rows = D.drift.filter(d => d.drift_type === kind), box = tile(text("h2", title), text("p", help));
    if (!rows.length) { box.append(note("This check starts after about 2 days of finished forecasts.")); return box; }
    const ratio = rows.map(r => r.score / r.threshold);
    box.append(sideBars(title, rows.map(r => name(r.metric)), ratio, {
      margin: { l: 0, r: 8, t: 28, b: 0 }, xaxis: { range: [0, Math.max(1.3, Math.max(...ratio) * 1.25)], showticklabels: false },
      shapes: [{ type: "line", x0: 1, x1: 1, yref: "paper", y0: 0, y1: 1, line: { color: INK, width: 2 } }],
      annotations: [{ x: 1, y: 1, yref: "paper", yanchor: "bottom", text: "Limit", showarrow: false, font: { color: INK, size: 13 } }],
    }, { marker: { color: ratio.map(r => r > 1 ? RED : PALE), cornerradius: 3 }, text: ratio.map(r => r > 1 ? "Drift" : ""),
      textposition: "outside", textfont: { color: RED, size: 14 }, cliponaxis: false, customdata: rows.map(r => [r.score, r.threshold]),
      hovertemplate: "score %{customdata[0]:.2f}, limit %{customdata[1]:.2f}<extra></extra>" }, 340),
    small(`Checked ${when(rows.map(r => r.time).sort().at(-1))}. A bar past the line means drift.`));
    return box;
  };
  page.append(banner("Drift and failures", "Drift means the world has changed and the models may get worse. When a bar passes the limit, the agent warns the team on GitHub and starts a new training.", "Made by the Drift Agent, once a day."), el("div", { className: "two" },
    drift("data", "Data drift", "Is the weather of the last 7 days unusual for the season? The training data is the comparison."),
    drift("model", "Model drift", "Are recent forecasts worse than usual? The validation error is the comparison.")));
  page.append(tile(text("h2", "Drift events"), D.drift_events.length
    ? table(D.drift_events.map(d => ({ ...d, metric: name(d.metric) })), [["time", "Time", "time"], ["metric", "Metric"],
      ["drift_type", "Type"], ["score", "Score", "num"], ["threshold", "Limit", "num"], ["action", "What the agent did"]])
    : note("No drift has been detected.")));

  page.append(tile(text("h2", "LLM calls"),
    made("The Alert Agent and the Weather Report Agent ask a language model (Groq) to write. If it fails, a fixed text is used.", "Every call is saved."),
    ...(D.calls.count ? [el("div", { className: "figures" }, ...[["calls", D.calls.count], ["successful", Math.round(D.calls.success * 100) + "%"],
      ["typical time", D.calls.seconds.toFixed(1) + " s"], ["failed calls", D.failures.length]].map(([t, v]) => el("div", {}, text("b", v), t))),
    el("details", {}, text("summary", "Newest calls with prompt and response"), table(D.calls.newest, [["time", "Time", "time"],
      ["agent", "Agent"], ["status", "Status"], ["prompt", "Prompt", "long"], ["response", "Response", "long"]]))] : [note("No LLM calls yet.")])),
  tile(text("h2", "Failed calls"), D.failures.length
    ? table(D.failures, [["time", "Time", "time"], ["agent", "Agent"], ["kind", "Kind"], ["error", "Error", "long"]])
    : note("No failures so far.")));
}

function pills(options, current, label, choose, redraw = render) {
  return el("div", { className: "pills" }, ...options.map(o => {
    const b = el("button", { type: "button", id: "pick-" + o, textContent: label(o), onclick: () => { choose(o); redraw(); document.getElementById("pick-" + o).focus(); } });
    b.setAttribute("aria-pressed", o === current);
    return b;
  }));
}
function metricPills(metrics) {
  if (!metrics.includes(chosen)) chosen = metrics[0];
  return tile(pills(metrics, chosen, name, m => { chosen = m; }));
}

function modelsPage() {
  if (!D.scores.length) return page.append(banner("Models", "No training run has been saved yet."));
  page.append(banner("Models", `Every day five models compete on the newest 30 days, which they did not learn from. A new model replaces the current one only when it is better. This run: ${when(D.scores[0].time)}.`, "Made by the training pipeline, every day and after drift."),
    metricPills(Object.keys(METRICS).filter(m => D.scores.some(s => s.metric === m))));
  const m = chosen, scores = D.scores.filter(s => s.metric === m).sort((a, b) => a.rmse - b.rmse).map(s => ({ ...s, model: MODELS[s.model] || s.model }));
  const shap = D.shap.filter(s => s.metric === m).sort((a, b) => b.importance - a.importance);
  const two = el("div", { className: "two" }, tile(text("h2", `${scores[0].model} had the smallest error`),
    sideBars("RMSE per model", scores.map(s => s.model), scores.map(s => s.rmse), { xaxis: suffix(m) },
      { marker: { color: scores.map((s, i) => i ? PALE : BLUE), cornerradius: 3 } }, 60 + 40 * scores.length),
    table(scores, [["model", "Model"], ["rmse", "RMSE", "num"], ["mae", "MAE", "num"], ["r2", "R²", "num"]]),
    small("The bars show RMSE, the typical error: shorter is better. Yesterday's value means: the same value as 24 hours before." + (m === "wind_direction" ? " R² has no meaning for an angle." : ""))));
  if (shap.length) two.append(tile(text("h2", "What drives the forecast"),
    sideBars("SHAP values", shap.map(s => capital(readable(s.feature).replace("pm2_5", "PM2.5").replaceAll("_", " "))), shap.map(s => s.importance), {}, {}, 400),
    small(`SHAP values of the ${MODELS[shap[0].model]} model. A longer bar moves the forecast more. If SARIMAX or yesterday's value wins, we explain the best model that uses features.`)));
  page.append(two);
  const h = D.history[m];
  if (h && m !== "wind_direction") page.append(tile(text("h2", "Forecast against reality"),
    made("Each forecast here used only data from 24 hours before that hour. It fills up to 7 days as the system runs.", "Made from the Forecast Ledger."), key(["What happened"], ["Forecast", "ahead"]),
    chart("Forecast against reality", [line("What happened", h.actual, GREY), line("Forecast", h.forecast, BLUE)], { yaxis: suffix(m) }, 320)));
}

function dataPage() {
  const first = at(D.first + "T00:00").toLocaleDateString("en-GB", { timeZone: "UTC", day: "numeric", month: "short", year: "numeric" });
  page.append(banner("Explore the data", `What a year of Karachi weather looks like: ${D.hours.toLocaleString("en")} hours since ${first}. We looked at this before we chose the models.`, "Made by the feature pipeline."), metricPills(Object.keys(D.eda)));
  const e = D.eda[chosen], names = D.correlation.names.map(n => n === "pm2_5" ? "PM2.5" : name(n));
  page.append(tile(text("h2", `${name(chosen)}, average of each day`), chart(name(chosen), [line(name(chosen), e.daily, BLUE)], { yaxis: suffix(chosen) }, 320)),
    el("div", { className: "thirds" }, bars("By hour of the day", e.hour.x, e.hour.y, chosen),
      bars("By month", e.month.x.map(i => MONTHS[i - 1]), e.month.y, chosen), bars("Hours at each value", e.values.x, e.values.y)),
    tile(text("h2", "Which values move together"), chart("Correlation", [{ type: "heatmap", x: names, y: names, z: D.correlation.z,
      zmin: -1, zmax: 1, xgap: 3, ygap: 3, colorscale: [[0, "#5b9bd5"], [0.5, "#f3f6fa"], [1, "#eb9a5b"]], text: D.correlation.z, texttemplate: "%{text}", textfont: { color: INK },
      hovertemplate: "%{y} and %{x}: %{z:.2f}<extra></extra>", showscale: false }],
    { hovermode: "closest", xaxis: { linecolor: CLEAR }, yaxis: { autorange: "reversed", showgrid: false, nticks: names.length, ticksuffix: "  " } }, 460),
    small("Correlation: 1 means they rise together, -1 means one rises when the other falls, 0 means no straight-line link.")));
}

function howPage() {
  const newest = (rows, column) => rows.map(r => r[column]).sort().at(-1), agent = a => newest(D.decisions.filter(d => d.agent === a), "time");
  const steps = [["Data collection", D.latest, 3, "Gets the newest weather and air quality from Open-Meteo and OpenWeather, fills gaps and calculates features.", "Every hour. Code: feature_pipeline. See it on: Explore the data"],
    ["Forecast Agent", agent("forecast"), 3, "Takes the best model of each measure and forecasts the next 24 hours.", "Every hour. Code: agents/forecast_agent.py. See it on: Forecast"],
    ["Alert Agent", agent("alert"), 3, "Checks the forecasts for danger with fixed rules and writes advice.", "Every hour. Code: agents/alert_agent.py. See it on: Alerts and agents"],
    ["Weather Report Agent", newest(D.report, "created_at"), 27, "Writes the news report. A check blocks any number that is not in the forecast.", "Every day and after a new alert. Code: agents/report_agent.py. See it on: Forecast"],
    ["Drift Agent", newest(D.drift, "time"), 27, "Checks if the weather or the errors have changed, warns the team and asks for training.", "Every day. Code: agents/drift_agent.py. See it on: Drift and failures"],
    ["Model training", newest(D.scores, "time"), 27, "Trains Ridge, Random forest, SARIMAX and LSTM, compares them with yesterday's value and keeps the best.", "Every day and after drift. Code: training_pipeline. See it on: Models"]];
  page.append(banner("How it works", "AgentWeather runs by itself. Each part below hands its result to the next one.", "All of it runs on GitHub Actions and Hopsworks."),
    tile( ...steps.map(([title, time, hours, does, where]) => {
      const state = !time ? "wait" : karachiNow() - at(time) > hours * 3600e3 ? "late" : "";
      return el("div", { className: "step" }, text("h3", title), el("div", {}, text("p", does), small(where)),
        el("div", {}, text("div", { "": "Working", late: "Late", wait: "Not started yet" }[state], "state " + state), text("div", time ? "Last: " + when(time) : "", "small")));
    })));
  const use = Object.entries(D.in_use || {}).map(([m, u]) => ({ ...u, metric: name(m), model: MODELS[u.model] || "Backup: yesterday's value" }));
  page.append(tile(text("h2", "Which model makes which forecast"), use.length ? table(use, [["metric", "Measure"], ["model", "Model in use"], ["version", "Version", "num"], ["error", "Usual error", "num"]])
    : note("This list appears after the next hourly run.")));
}

// ---------- start ----------
function render() {
  const key = PAGES[location.hash.slice(1)] ? location.hash.slice(1) : "forecast";
  document.getElementById("nav").replaceChildren(...Object.entries(PAGES).map(([k, [title, , about]]) => {
    const a = el("a", { href: "#" + k }, title, text("small", about));
    if (k === key) a.setAttribute("aria-current", "page");
    return a;
  }));
  const nav = document.getElementById("nav"), here = nav.querySelector("[aria-current]");
  nav.scrollLeft = here.offsetLeft - nav.offsetLeft - 60;   // on a phone the menu is one long row
  page.replaceChildren();
  PAGES[key][1]();
}
// The old page fades into the new one, in browsers that can do it
addEventListener("hashchange", () => { const go = () => { render(); scrollTo(0, 0); }; document.startViewTransition ? document.startViewTransition(go) : go(); });
fetch(["localhost", "127.0.0.1"].includes(location.hostname) ? "data.json" : DATA_URL)
  .then(r => { if (!r.ok) throw new Error(r.status); return r.json(); })
  .then(data => {
    D = data; render();
    document.getElementById("fresh").replaceChildren(text("span", `Data from ${when(D.latest)}`, "state" + (karachiNow() - at(D.latest) > 3 * 3600e3 ? " late" : "")));
  })
  .catch(() => page.replaceChildren(tile(text("p", "The forecasts could not be loaded right now. Please try again in a few minutes."))));

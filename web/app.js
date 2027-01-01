// The web dashboard. It downloads one JSON file that GitHub Actions makes every hour.
// All text from the data goes in with textContent, so nothing in it can run as code.
import { room } from "./room.js";
import { touch } from "./touch.js";
import { arrive, wake, numbers, change } from "./motion.js";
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
// teal = forecast (or the best), blue = measured, slate = everything else, red = drift
const TEAL = "#2fe3a9", BLUE = "#5f9dfb", PALE = "#3a4b64", RED = "#ff6b63";
const INK = "#f1f5fb", MUTED = "#a3b1c7", GRID = "#1f2b3b", AXIS = "#33435a", CLEAR = "rgba(0,0,0,0)";
const PAGES = {   // name, function, icon
  forecast: ["Forecast", forecastPage, "M3 17l5-6 4 4 8-10"],
  agents: ["Agent activity", agentsPage, "M12 3v4M5 8h14v11H5zM9 13v1M15 13v1"],
  monitoring: ["Drift and failures", monitoringPage, "M12 4l9 16H3zM12 10v5M12 17v.5"],
  models: ["Models", modelsPage, "M4 19V9M10 19V4M16 19v-7M21 19H2"],
  data: ["Explore the data", dataPage, "M11 4a7 7 0 100 14 7 7 0 000-14M16 16l5 5"],
  how: ["How it works", howPage, "M12 3a9 9 0 100 18 9 9 0 000-18M12 11v6M12 7v.5"],
};
let D, chosen = "temperature", agent = "all", leave = null, unwatch = null;   // leave, unwatch: stop the moving parts of a page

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
// The top of a page
const banner = (title, t, who) => el("section", { className: "banner" }, text("h1", title), el("p", {}, t, who ? " " : "", who ? text("b", who) : null));
const made = (t, who) => el("p", { className: "made" }, t + " ", text("b", who));

// ---------- charts ----------
function chart(title, traces, layout = {}, height = 260) {
  const box = el("div", { className: "chart", role: "img", ariaLabel: title });
  const { xaxis, yaxis, ...rest } = layout;
  if (traces[0].type === "bar") box.classList.add(traces[0].orientation === "h" ? "across" : "up");   // the way the bars grow
  box.style.minHeight = height + "px";
  requestAnimationFrame(() => Plotly.newPlot(box, traces, {
    height, margin: { l: 0, r: 8, t: 12, b: 0 }, paper_bgcolor: CLEAR, plot_bgcolor: CLEAR, hoverlabel: { bgcolor: "#1f2d42", bordercolor: "#33435a", font: { color: "#fff" } },
    font: { family: "Red Hat Display, sans-serif", size: 13, color: MUTED }, hovermode: "x unified", bargap: 0.2, showlegend: false,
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
  return tile(text("h2", title), chart(title, [{ type: "bar", x, y, marker: { color: TEAL, cornerradius: 3 }, hovertemplate: "%{y:.3~g}<extra></extra>" }],
    { hovermode: "closest", yaxis: m ? suffix(m) : {} }));
}
function sideBars(title, names, x, layout = {}, extra = {}, height = 300) {
  return chart(title, [{ type: "bar", orientation: "h", y: names, x, marker: { color: TEAL, cornerradius: 3 }, hovertemplate: "%{x:.3~g}<extra></extra>", ...extra }],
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
  const box = el("div", { className: "edge" }), report = D.report[0], t = D.forecast.temperature, calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  page.append(text("h1", "Karachi weather forecast for the next 24 hours", "hide"), box);
  leave = room(box, D, { ring: false, onReport: () => document.getElementById("report")?.scrollIntoView({ behavior: calm ? "auto" : "smooth" }) });

  const worst = {};   // the worst alert of each measure
  for (const a of alertsNow()) if (!worst[a.metric] || LEVELS.indexOf(a.level) > LEVELS.indexOf(worst[a.metric].level)) worst[a.metric] = a;
  page.append(...Object.values(worst).map(alertCard));
  if (report) page.append(el("article", { className: "tile story", id: "report" }, text("h2", report.headline), el("div", { className: "text" }, ...report.body.split("\n").filter(p => p.trim()).map(p => text("p", p))),
    small(`Written by the ${report.source === "llm" ? "Weather Report Agent" : "backup text"}, ${when(report.created_at)}`)));
  page.append(tile(el("details", {}, text("summary", "Show the forecasts as a table"),
    table(t.x.map(x => ({ x, ...Object.fromEntries(ready.map(m => [m, D.forecast[m].y[D.forecast[m].x.indexOf(x)]?.toFixed(1)])) })),
      [["x", "Time", "time"], ...ready.map(m => [m, name(m), "num"])]))));
}

// An alert counts until the end of its last hour
const alertsNow = () => { const from = new Date(karachiNow() - 3600e3).toISOString().slice(0, 16); return D.alerts.filter(a => a.ends_at > from); };
const alertCard = a => tile(el("div", { className: "alert" }, pill(a.level), text("h3", name(a.metric)), small(`${when(a.starts_at)} to ${when(a.ends_at)}`),
  el("div", { className: "three" }, ...[["General public", a.general_public], ["Sensitive groups", a.sensitive_groups],
    ["Outdoor workers", a.outdoor_workers]].map(([t, body]) => el("div", {}, text("h4", t), text("p", body))))));

function agentsPage() {
  page.append(banner("Agent activity", "Fixed rules check every forecast for danger, and the LLM writes the advice for three groups of people.", "Made by the Alert Agent, every hour."));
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
    const b = el("button", { type: "button", id: "pick-" + o, textContent: label(o), onclick: () => { choose(o); redraw(true); const picked = document.getElementById("pick-" + o); picked.focus({ preventScroll: true }); picked.classList.add("hit"); } });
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
      { marker: { color: scores.map((s, i) => i ? PALE : TEAL), cornerradius: 3 } }, 60 + 40 * scores.length),
    table(scores, [["model", "Model"], ["rmse", "RMSE", "num"], ["mae", "MAE", "num"], ["r2", "R²", "num"]]),
    small("The bars show RMSE, the typical error: shorter is better. Yesterday's value means: the same value as 24 hours before." + (m === "wind_direction" ? " R² is calculated on the sine and cosine of the angle." : ""))));
  if (shap.length) two.append(tile(text("h2", "What drives the forecast"),
    sideBars("SHAP values", shap.map(s => capital(readable(s.feature).replace("pm2_5", "PM2.5").replaceAll("_", " "))), shap.map(s => s.importance), {}, {}, 400),
    small(`SHAP values of the ${MODELS[shap[0].model]} model. A longer bar moves the forecast more. If SARIMAX or yesterday's value wins, we explain the best model that uses features.`)));
  page.append(two);
  const h = D.history[m];
  if (h && m !== "wind_direction") page.append(tile(text("h2", "Forecast against reality"),
    made("Each forecast here used only data from 24 hours before that hour. It fills up to 7 days as the system runs.", "Made from the Forecast Ledger."), key(["What happened"], ["Forecast", "ahead"]),
    chart("Forecast against reality", [line("What happened", h.actual, BLUE), line("Forecast", h.forecast, TEAL)], { yaxis: suffix(m) }, 320)));
}

function dataPage() {
  const first = at(D.first + "T00:00").toLocaleDateString("en-GB", { timeZone: "UTC", day: "numeric", month: "short", year: "numeric" });
  page.append(banner("Explore the data", `What a year of Karachi weather looks like: ${D.hours.toLocaleString("en")} hours since ${first}. We looked at this before we chose the models.`, "Made by the feature pipeline."), metricPills(Object.keys(D.eda)));
  const e = D.eda[chosen];
  page.append(...(e.share ? windCharts(e) : valueCharts(e)), correlationTile());
}
const heat = (x, y, z, layout, more) => [[{ type: "heatmap", x, y, z, xgap: 3, ygap: 3, text: z, textfont: { color: INK }, showscale: false, ...more }],
  { hovermode: "closest", xaxis: { linecolor: CLEAR }, yaxis: { autorange: "reversed", showgrid: false, nticks: y.length, ticksuffix: "  " }, ...layout }];
function windCharts(e) {   // a direction is a circle, so it has no average: we count the hours instead
  return [tile(text("h2", "Wind direction in each month"), chart("Wind direction in each month", ...heat(e.month.x.map(i => MONTHS[i - 1]), e.month.y, e.month.z, {},
      { zmin: 0, colorscale: [[0, "#16202f"], [1, "#1f9c7c"]], texttemplate: "%{text}%", hovertemplate: "%{x}, from %{y}: %{z}% of the hours<extra></extra>" }), 340),
    small("How often the wind came from each direction, in percent of the hours of that month.")),
  el("div", { className: "two" }, bars("How often the wind comes from there", e.share.x, e.share.y, "humidity"), bars("Average speed of this wind", e.speed.x, e.speed.y, "wind_speed"))];
}
function valueCharts(e) {
  return [tile(text("h2", `${name(chosen)}, average of each day`), chart(name(chosen), [line(name(chosen), e.daily, TEAL)], { yaxis: suffix(chosen) }, 320)),
    el("div", { className: "thirds" }, bars("By hour of the day", e.hour.x, e.hour.y, chosen),
      bars("By month", e.month.x.map(i => MONTHS[i - 1]), e.month.y, chosen), bars("Hours at each value", e.values.x, e.values.y))];
}
function correlationTile() {
  const names = D.correlation.names.map(n => n === "pm2_5" ? "PM2.5" : name(n));
  return tile(text("h2", "Which values move together"), chart("Correlation", ...heat(names, names, D.correlation.z, {},
    { zmin: -1, zmax: 1, colorscale: [[0, "#2f6fd6"], [0.5, "#1a2536"], [1, "#b8691c"]], texttemplate: "%{text}", hovertemplate: "%{y} and %{x}: %{z:.2f}<extra></extra>" }), 460),
  small("Correlation: 1 means they rise together, -1 means one rises when the other falls, 0 means no straight-line link."));
}

function howPage() {
  const newest = (rows, column) => rows.map(r => r[column]).sort().at(-1), agent = a => newest(D.decisions.filter(d => d.agent === a), "time");
  const steps = [["Data collection", D.latest, 3, "Gets the newest weather and air quality from Open-Meteo and OpenWeather, fills gaps and calculates features.", "Every hour. Code: feature_pipeline. See it on: Explore the data"],
    ["Forecast Agent", agent("forecast"), 3, "Takes the best model of each measure and forecasts the next 24 hours.", "Every hour. Code: agents/forecast_agent.py. See it on: Forecast"],
    ["Alert Agent", agent("alert"), 3, "Checks the forecasts for danger with fixed rules and writes advice.", "Every hour. Code: agents/alert_agent.py. See it on: Agent activity"],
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
function render(again = false) {   // again: the same page after a choice. Its top stays, only the cards are new
  const key = PAGES[location.hash.slice(1)] ? location.hash.slice(1) : "forecast";
  document.getElementById("nav").replaceChildren(...Object.entries(PAGES).map(([k, [title, , icon]]) => {
    const a = el("a", { href: "#" + k });
    a.innerHTML = `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${icon}"/></svg>`;
    a.append(title);
    if (k === key) a.setAttribute("aria-current", "page");
    return a;
  }));
  const nav = document.getElementById("nav"), here = nav.querySelector("[aria-current]");
  nav.scrollLeft = here.offsetLeft - nav.offsetLeft - 60;   // on a phone the menu is one long row
  const top = again && page.querySelector(".banner"), old = again ? numbers(page) : [];
  unwatch?.(); if (!again) { leave?.(); leave = null; }
  page.classList.toggle("again", again);
  [...page.childNodes].forEach(n => { if (n !== top) n.remove(); });   // the top is never taken out, or its movement would start again
  PAGES[key][1]();
  if (top) { page.querySelectorAll(".banner")[1].remove(); change(page, old); }
  else if (!leave) { const first = m => D.forecast[m]?.y[0] ?? 0; leave = wake(page.querySelector(".banner"), { angle: first("wind_direction"), speed: first("wind_speed"), rain: first("precipitation") }); }
  unwatch = arrive(page);
}
// The old page fades into the new one, in browsers that can do it
addEventListener("hashchange", () => { const go = () => { render(); scrollTo(0, 0); }; document.startViewTransition && !matchMedia("(prefers-reduced-motion: reduce)").matches ? document.startViewTransition(go) : go(); });
touch(document.body);
fetch(["localhost", "127.0.0.1"].includes(location.hostname) ? "data.json" : DATA_URL)
  .then(r => { if (!r.ok) throw new Error(r.status); return r.json(); })
  .then(data => {
    D = data; render();
    document.getElementById("fresh").replaceChildren(text("span", `Data from ${when(D.latest)}`, "state" + (karachiNow() - at(D.latest) > 3 * 3600e3 ? " late" : "")));
  })
  .catch(() => page.replaceChildren(tile(text("p", "The forecasts could not be loaded right now. Please try again in a few minutes."))));

// The web dashboard. It downloads one JSON file that GitHub Actions makes every hour.
// All text from the data goes in with textContent, so nothing in it can run as code.
const DATA_URL = "https://raw.githubusercontent.com/ayeshahassan15/agentweather/dashboard-data/data.json";

const METRICS = {
  temperature: ["Temperature", "°C", 1], us_aqi: ["Air quality (US AQI)", "", 0],
  precipitation: ["Rain", "mm", 1], precipitation_probability: ["Chance of rain", "%", 0],
  humidity: ["Humidity", "%", 0], uv_index: ["UV index", "", 1],
  wind_speed: ["Wind speed", "m/s", 1], wind_direction: ["Wind direction", "°", 0],
};
const LEVELS = { advisory: "🟡 Advisory", warning: "🟠 Warning", severe: "🔴 Severe" };
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const COMPASS = ["north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"];
const BLUE = "#257de0", GREY = "#666666", INK = "#191919", GRID = "#e7e7e7";
const PAGES = { forecast: ["Forecast", forecastPage], agents: ["Alerts and agents", agentsPage],
  monitoring: ["Drift and failures", monitoringPage], models: ["Models", modelsPage], data: ["Explore the data", dataPage] };
let D, chosen = "temperature";

// ---------- small helpers ----------
const page = document.getElementById("page");
function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter(c => c !== null && c !== undefined));
  return node;
}
const name = m => (METRICS[m] || [m])[0];
const unit = m => METRICS[m][1];
const value = (m, v) => `${v.toFixed(METRICS[m][2])}${unit(m) ? " " + unit(m) : ""}`;
// Times have no zone in the file: they are already Karachi time, so we read and show them as UTC
const at = t => new Date(t + ":00Z");
const when = t => at(t).toLocaleString("en-GB", { timeZone: "UTC", weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const karachiNow = () => new Date(Date.now() + 5 * 3600e3);
const note = (text, kind = "") => el("p", { className: "note " + kind, textContent: text });
const muted = text => el("p", { className: "muted", textContent: text });

function table(rows, columns) {   // columns: [[key, title, kind]], kind: num, time, long
  const show = (v, kind) => v === null || v === undefined ? "–" : kind === "time" ? when(v)
    : typeof v === "number" && !Number.isInteger(v) ? v.toFixed(2) : String(v);
  return el("div", { className: "scroll", tabIndex: 0 }, el("table", {},
    el("thead", {}, el("tr", {}, ...columns.map(([, t, k]) => el("th", { textContent: t, className: k || "" })))),
    el("tbody", {}, ...rows.map(r => el("tr", {}, ...columns.map(([key, , k]) =>
      el("td", { textContent: show(r[key], k), className: k || "" })))))));
}

// ---------- charts ----------
function chart(title, traces, layout = {}, height = 260) {
  const box = el("div", { className: "chart", role: "img", ariaLabel: title });
  const { xaxis, yaxis, ...rest } = layout;
  requestAnimationFrame(() => Plotly.newPlot(box, traces, {
    height, margin: { l: 8, r: 12, t: traces.length > 1 ? 34 : 12, b: 8 }, paper_bgcolor: "#fff", plot_bgcolor: "#fff",
    font: { family: "system-ui, Segoe UI, sans-serif", size: 12, color: GREY }, hovermode: "x unified", bargap: 0.25,
    showlegend: traces.length > 1, legend: { orientation: "h", x: 0, y: 1.02, yanchor: "bottom" },
    xaxis: { showgrid: false, linecolor: "#c2c2c2", automargin: true, fixedrange: true, ...xaxis },
    yaxis: { gridcolor: GRID, zeroline: false, automargin: true, fixedrange: true, ...yaxis }, ...rest,
  }, { displayModeBar: false, responsive: true }));
  return el("section", { className: "card" }, el("h3", { textContent: title }), box);
}
// A dry day is a flat line at 0: show 0 to 1 mm, not -1 to 1
const rainAxis = y => ({ range: [0, Math.max(1, Math.max(...y) * 1.1)] });
const suffix = m => ({ ticksuffix: unit(m) ? " " + unit(m) : "" });
function line(label, s, color, dots) {
  return { x: s.x, y: s.y, name: label, mode: dots ? "markers" : "lines", line: { width: 2, color },
    marker: { size: 6, color }, hovertemplate: "%{y:.1f}" };
}
function bars(title, x, y, m, format = ".3~g") {
  return chart(title, [{ type: "bar", x, y, marker: { color: BLUE, cornerradius: 4 }, hovertemplate: `%{y:${format}}<extra></extra>` }],
    { hovermode: "closest", yaxis: m ? suffix(m) : {} });
}
function sideBars(title, names, x, layout = {}, extra = {}, height = 300) {
  return chart(title, [{ type: "bar", orientation: "h", y: names, x, marker: { color: BLUE, cornerradius: 4 },
    hovertemplate: "%{x:.3~g}<extra></extra>", ...extra }],
  { hovermode: "closest", ...layout, xaxis: { showgrid: true, gridcolor: GRID, ...layout.xaxis }, yaxis: { autorange: "reversed", showgrid: false } }, height);
}

// ---------- pages ----------
function forecastPage() {
  const age = (karachiNow() - at(D.latest)) / 3600e3;
  page.append(el("h1", { textContent: "Karachi: the next 24 hours" }), muted("Newest data: " + when(D.latest)));
  if (age > 4) page.append(note(`The newest data is ${Math.round(age)} hours old. The hourly job may be delayed.`, "warn"));

  const report = D.report[0];
  if (report) page.append(el("section", { className: "card report" },
    el("h2", { textContent: report.headline }), el("p", { className: "body", textContent: report.body }),
    muted(`Written by ${report.source === "llm" ? "the Weather Report Agent (LLM)" : "the fixed backup text"}, ${when(report.created_at)}`)));

  const ready = Object.keys(METRICS).filter(m => D.forecast[m] && D.forecast[m].y.length);
  if (!ready.length) return page.append(note("There are no forecasts yet. They appear after the agents have run.", "info"));

  page.append(el("div", { className: "tiles" }, ...ready.filter(m => !["precipitation", "wind_direction"].includes(m)).map(m => {
    const y = D.forecast[m].y;
    return el("div", { className: "card" }, el("div", { className: "muted", textContent: name(m) + " now" }),
      el("div", { className: "tile-value", textContent: value(m, D.past[m].y.at(-1)) }),
      el("div", { className: "muted", textContent: `Next 24 h: ${Math.min(...y).toFixed(METRICS[m][2])} to ${value(m, Math.max(...y))}` }));
  })));
  const facts = [];
  if (D.forecast.precipitation) facts.push(`Total rain expected: ${D.forecast.precipitation.y.reduce((a, b) => a + b, 0).toFixed(1)} mm.`);
  if (D.forecast.wind_direction) {
    const sum = f => D.forecast.wind_direction.y.reduce((a, b) => a + f(b * Math.PI / 180), 0);
    const mean = (Math.atan2(sum(Math.sin), sum(Math.cos)) * 180 / Math.PI + 360) % 360;
    facts.push(`Wind mostly from the ${COMPASS[Math.round(mean / 45) % 8]}.`);
  }
  page.append(el("p", { textContent: facts.join(" ") }));

  const order = Object.keys(LEVELS), worst = {};
  for (const a of D.alerts) {
    if (a.ends_at >= D.latest && (!worst[a.metric] || order.indexOf(a.level) > order.indexOf(worst[a.metric]))) worst[a.metric] = a.level;
  }
  const active = Object.entries(worst);
  page.append(active.length
    ? el("p", { className: "note warn" }, active.map(([m, l]) => `${LEVELS[l]}: ${name(m)}`).join(", ") + ". ", el("a", { href: "#agents", textContent: "Read the alerts" }))
    : note("No hazard alerts for the next 24 hours."));

  page.append(el("div", { className: "grid" }, ...ready.map(m => {
    const wind = m === "wind_direction";
    return chart(name(m), [line("Last 24 hours", D.past[m], GREY, wind), line("Forecast", D.forecast[m], BLUE, wind)],
      { yaxis: wind ? { range: [0, 360], tickvals: [0, 90, 180, 270, 360], ticktext: ["N", "E", "S", "W", "N"] } : { ...suffix(m), ...(m === "precipitation" ? rainAxis([...D.past[m].y, ...D.forecast[m].y]) : {}) } });
  })));
  const times = D.forecast[ready[0]].x;
  page.append(el("details", {}, el("summary", { textContent: "Show the forecasts as a table" }),
    table(times.map((t, i) => ({ t, ...Object.fromEntries(ready.map(m => [m, D.forecast[m].y[D.forecast[m].x.indexOf(t)]])) })),
      [["t", "Time", "time"], ...ready.map(m => [m, name(m), "num"])])));
}

function agentsPage() {
  page.append(el("h1", { textContent: "Alerts and agent activity" }));
  const now = karachiNow().toISOString().slice(0, 16);
  const active = D.alerts.filter(a => a.ends_at >= now), past = D.alerts.filter(a => a.ends_at < now);
  if (!active.length) page.append(note("No active alerts right now."));
  for (const a of active) page.append(el("section", { className: "card" },
    el("h3", { textContent: `${LEVELS[a.level]}: ${name(a.metric)}` }), muted(`${when(a.starts_at)} to ${when(a.ends_at)}`),
    el("div", { className: "grid three" }, ...[["General public", a.general_public], ["Sensitive groups", a.sensitive_groups],
      ["Outdoor workers", a.outdoor_workers]].map(([t, text]) => el("div", {}, el("h3", { textContent: t }), el("p", { textContent: text }))))));
  if (past.length) page.append(el("details", {}, el("summary", { textContent: `Past alerts (${past.length})` }),
    table(past.map(a => ({ ...a, metric: name(a.metric) })), [["created_at", "Written", "time"], ["metric", "Metric"], ["level", "Level"],
      ["starts_at", "From", "time"], ["ends_at", "To", "time"], ["general_public", "Message", "long"]])));
  page.append(el("h2", { textContent: "What the agents decided" }), D.decisions.length
    ? el("div", { className: "card" }, table(D.decisions, [["time", "Time", "time"], ["agent", "Agent"], ["decision", "Decision"], ["detail", "Detail", "long"]]))
    : note("The agents have not run yet.", "info"));
}

function monitoringPage() {
  page.append(el("h1", { textContent: "Drift and failures" }));
  const drift = (kind, title, help, missing) => {
    const rows = D.drift.filter(d => d.drift_type === kind);
    if (!rows.length) return el("section", { className: "card" }, el("h3", { textContent: title }), muted(missing));
    const ratio = rows.map(r => r.score / r.threshold);
    const card = sideBars(title, rows.map(r => name(r.metric)), ratio, {
      xaxis: { range: [0, Math.max(1.3, Math.max(...ratio) * 1.25)], title: { text: "score ÷ threshold (dashed line)" } },
      shapes: [{ type: "line", x0: 1, x1: 1, yref: "paper", y0: 0, y1: 1, line: { color: INK, width: 1, dash: "dash" } }],
    }, { marker: { color: ratio.map(r => r > 1 ? "#dc3c3d" : "#9dc8f7"), cornerradius: 4 }, text: ratio.map(r => r > 1 ? "⚠ Drift" : ""),
      textposition: "outside", customdata: rows.map(r => [r.score, r.threshold]),
      hovertemplate: "score %{customdata[0]:.2f}, threshold %{customdata[1]:.2f}<extra></extra>" }, 340);
    card.append(muted(help));
    return card;
  };
  page.append(el("div", { className: "grid" },
    drift("data", "Data drift", "Last 7 days against the same season in the training data.", "No checks have been saved yet."),
    drift("model", "Model drift", "Recent forecast error against the usual error.", "Needs about 2 days of finished forecasts first.")));
  page.append(el("h2", { textContent: "Drift events" }), D.drift_events.length
    ? el("div", { className: "card" }, table(D.drift_events.map(d => ({ ...d, metric: name(d.metric) })), [["time", "Time", "time"], ["metric", "Metric"],
      ["drift_type", "Type"], ["score", "Score", "num"], ["threshold", "Threshold", "num"], ["action", "Action"]]))
    : note("No drift events."));

  page.append(el("h2", { textContent: "LLM calls" }));
  if (!D.calls.count) page.append(note("No LLM calls yet.", "info"));
  else page.append(el("div", { className: "tiles" }, ...[["Calls", D.calls.count], ["Successful", Math.round(D.calls.success * 100) + "%"],
    ["Typical time", D.calls.seconds + " s"]].map(([t, v]) => el("div", { className: "card" }, el("div", { className: "muted", textContent: t }),
    el("div", { className: "tile-value", textContent: v })))),
  el("details", {}, el("summary", { textContent: "Newest calls with prompt and response" }), table(D.calls.newest, [["time", "Time", "time"],
    ["agent", "Agent"], ["model", "Model"], ["status", "Status"], ["latency_ms", "ms", "num"], ["prompt", "Prompt", "long"], ["response", "Response", "long"]])));
  page.append(el("h2", { textContent: "Failed calls" }), D.failures.length
    ? el("div", { className: "card" }, table(D.failures, [["time", "Time", "time"], ["agent", "Agent"], ["kind", "Kind"], ["error", "Error", "long"]]))
    : note("No failures."));
}

function picker(metrics) {
  if (!metrics.includes(chosen)) chosen = metrics[0];
  const select = el("select", { id: "metric", onchange: e => { chosen = e.target.value; render(); document.getElementById("metric").focus(); } },
    ...metrics.map(m => el("option", { value: m, textContent: name(m), selected: m === chosen })));
  return el("div", {}, el("label", { htmlFor: "metric", textContent: "Metric" }), select);
}

function modelsPage() {
  page.append(el("h1", { textContent: "Models" }));
  if (!D.scores.length) return page.append(note("No training run has been saved yet.", "info"));
  page.append(muted(`Training run of ${when(D.scores[0].time)}. Scores are for the newest 30 days.`), picker(Object.keys(METRICS)));
  const m = chosen, scores = D.scores.filter(s => s.metric === m).sort((a, b) => a.rmse - b.rmse);
  const shap = D.shap.filter(s => s.metric === m).sort((a, b) => b.importance - a.importance);
  const left = sideBars("RMSE per model (lower is better)", scores.map(s => s.model), scores.map(s => s.rmse), { xaxis: suffix(m) }, {}, 230);
  left.append(table(scores, [["model", "Model"], ["rmse", "RMSE", "num"], ["mae", "MAE", "num"], ["r2", "R²", "num"]]),
    muted("Naive means: the same value as 24 hours before." + (m === "wind_direction" ? " R² has no meaning for an angle." : "")));
  const grid = el("div", { className: "grid" }, left);
  if (shap.length) {
    const right = sideBars(`What drives the forecast (SHAP, ${shap[0].model})`, shap.map(s => s.feature), shap.map(s => s.importance), {}, {}, 380);
    right.append(muted("Longer bar: this feature moves the forecast more. If SARIMAX or naive wins, we explain the best model that uses features."));
    grid.append(right);
  }
  page.append(grid);
  const h = D.history[m];
  if (h && m !== "wind_direction") page.append(el("div", { style: "margin-top:14px" }, chart("Forecast against reality, last 7 days",
    [line("What happened", h.actual, GREY), line("What we forecast 24 h before", h.forecast, BLUE)], { yaxis: suffix(m) }, 320)));
}

function dataPage() {
  page.append(el("h1", { textContent: "Explore the data" }), muted(`${D.hours.toLocaleString("en")} hours of data since ${when(D.first + "T00:00").split(",")[1] || D.first} ${D.first.slice(0, 4)}`), picker(Object.keys(D.eda)));
  const e = D.eda[chosen];
  page.append(chart(`${name(chosen)}: average per day`, [line(name(chosen), e.daily, BLUE)], { yaxis: suffix(chosen) }, 300),
    el("div", { className: "grid three" }, bars("By hour of the day", e.hour.x, e.hour.y, chosen),
      bars("By month", e.month.x.map(i => MONTHS[i - 1]), e.month.y, chosen), bars("How often each value happens (hours)", e.values.x, e.values.y)));
  const names = D.correlation.names.map(n => n === "pm2_5" ? "PM2.5" : name(n));
  page.append(el("div", { style: "margin-top:14px" }, chart("Which values move together (correlation)", [{ type: "heatmap", x: names, y: names, z: D.correlation.z,
    zmin: -1, zmax: 1, xgap: 2, ygap: 2, colorscale: [[0, BLUE], [0.5, "#efefef"], [1, "#ec4647"]], text: D.correlation.z, texttemplate: "%{text}",
    hovertemplate: "%{y} and %{x}: %{z:.2f}<extra></extra>", showscale: false }], { hovermode: "closest", yaxis: { autorange: "reversed", showgrid: false } }, 460),
  muted("1 means they rise together, -1 means one rises when the other falls, 0 means no straight-line link.")));
}

// ---------- start ----------
function render() {
  const key = PAGES[location.hash.slice(1)] ? location.hash.slice(1) : "forecast";
  document.getElementById("nav").replaceChildren(...Object.entries(PAGES).map(([k, [title]]) => {
    const a = el("a", { href: "#" + k, textContent: title });
    if (k === key) a.setAttribute("aria-current", "page");
    return a;
  }));
  page.replaceChildren();
  PAGES[key][1]();
}
addEventListener("hashchange", () => { render(); scrollTo(0, 0); });
fetch(["localhost", "127.0.0.1"].includes(location.hostname) ? "data.json" : DATA_URL)
  .then(r => { if (!r.ok) throw new Error(r.status); return r.json(); })
  .then(data => { D = data; render(); })
  .catch(() => page.replaceChildren(note("The forecasts could not be loaded right now. Please try again in a few minutes.", "warn")));

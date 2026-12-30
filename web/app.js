import drawSky from "./sky.js";

// The web dashboard. It downloads one JSON file that GitHub Actions makes every hour.
// All text from the data goes in with textContent, so nothing in it can run as code.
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
// orange = forecast, blue = measured (or the best), pale blue = everything else, red = drift
const BLUE = "#1f6fb2", ORANGE = "#d9701a", PALE = "#b7cbe1", RED = "#c8372d";
const INK = "#14233b", MUTED = "#52647e", GRID = "#e4ebf3", AXIS = "#93a5bd", CLEAR = "rgba(0,0,0,0)";
const ICONS = { forecast: "M7 18a4.500 4.500 0 0 1 0-9 6 6 0 0 1 11.500 1.500A3.800 3.800 0 0 1 18 18z", agents: "M12 4a5 5 0 0 1 5 5v4l2 3H5l2-3V9a5 5 0 0 1 5-5M10 19h4",
  monitoring: "M3 12h4l3-7 4 14 3-7h4", models: "M5 20v-9M12 20V4M19 20v-6", data: "M11 4a7 7 0 1 1 0 14 7 7 0 0 1 0-14M16 16l5 5", how: "M4 5h6v6H4zM14 13h6v6h-6zM10 8h7v5" };
const PAGES = { forecast: ["Forecast", forecastPage], agents: ["Alerts and agents", agentsPage],
  monitoring: ["Drift and failures", monitoringPage], models: ["Models", modelsPage], data: ["Explore the data", dataPage], how: ["How it works", howPage] };
let D, chosen = "temperature", detail = "temperature", agent = "all";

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
// A colour and a word for a number. Air quality (US EPA) and UV (WHO) use the official words.
function levelWord(m, v) {
  const steps = { us_aqi: [[50, "ok", "Good"], [100, "mid", "Moderate"], [150, "high", "Unhealthy for sensitive groups"], [200, "high", "Unhealthy"], [300, "high", "Very unhealthy"], [9999, "high", "Hazardous"]],
    uv_index: [[2, "ok", "Low"], [5, "mid", "Moderate"], [7, "high", "High"], [10, "high", "Very high"], [99, "high", "Extreme"]],
    precipitation_probability: [[19, "ok", "Unlikely"], [49, "mid", "Possible"], [100, "high", "Likely"]],
    humidity: [[29, "mid", "Dry"], [70, "ok", "Comfortable"], [100, "mid", "Humid"]],
    wind_speed: [[5, "ok", "Light"], [10, "mid", "Fresh"], [999, "high", "Strong"]] }[m];
  return steps?.find(([limit]) => Math.round(v) <= limit).slice(1);
}

// Small pictures in the cards. Only numbers go into this HTML.
function spark(inside, stretch) {
  const box = el("div");
  box.innerHTML = `<svg class="spark" viewBox="0 0 280 46" ${stretch ? 'preserveAspectRatio="none"' : ""} aria-hidden="true">${inside}</svg>`;
  return box.firstChild;
}
// The hours ahead as a small line. zero: the line starts at 0. top: the highest possible value.
function sparkLine(values, zero, top) {
  const low = zero ? 0 : Math.min(...values), room = Math.max((top || Math.max(...values)) - low, .5);
  const d = values.map((v, i) => `${(280 * i / Math.max(values.length - 1, 1)).toFixed(1)} ${(42 - 36 * (v - low) / room).toFixed(1)}`).join("L");
  return spark(`<path d="M${d}L280 46L0 46Z" fill="${BLUE}" fill-opacity=".1"/><path d="M${d}" fill="none" stroke="${BLUE}" stroke-width="2"/>`, true);
}
// Every third hour an arrow that points where the wind goes. The angle says where it comes from.
const sparkArrows = angles => spark(angles.filter((a, i) => i % 3 === 0).slice(0, 8).map((a, i) => `<g transform="translate(${14 + i * 36} 26) rotate(${Math.round(a + 180)})">
  <path d="M0 10V-9M-5 -4L0 -10L5 -4" fill="none" stroke="${BLUE}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></g>`).join(""));
function card(title, value, u, word, about, picture) {
  return el("section", { className: "tile card" }, el("div", { className: "label" }, title, word ? text("span", word[1], "tag " + word[0]) : null),
    el("div", { className: "big" }, value, text("small", u)), text("div", about, "small"), picture);
}
const section = (title, t) => el("div", { className: "section" }, text("h2", title), text("p", t));
const made = (t, who) => el("p", { className: "made" }, t + " ", text("b", who));

// ---------- charts ----------
function chart(title, traces, layout = {}, height = 260) {
  const box = el("div", { className: "chart", role: "img", ariaLabel: title });
  const { xaxis, yaxis, ...rest } = layout;
  requestAnimationFrame(() => Plotly.newPlot(box, traces, {
    height, margin: { l: 0, r: 8, t: 12, b: 0 }, paper_bgcolor: CLEAR, plot_bgcolor: CLEAR, hoverlabel: { bgcolor: "#0f2038", font: { color: "#fff" } },
    font: { family: "Plus Jakarta Sans, sans-serif", size: 13, color: MUTED }, hovermode: "x unified", bargap: 0.2, showlegend: false,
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
  if (!ready.includes("temperature")) return page.append(text("h1", "Karachi"), tile(text("p", "There are no forecasts yet. They appear after the agents have run.")));

  const top = el("div"), t = D.forecast.temperature;
  page.append(top);
  drawSky({ data: D, parentElement: top });

  const worst = {};   // the worst alert of each measure
  for (const a of alertsNow()) if (!worst[a.metric] || LEVELS.indexOf(a.level) > LEVELS.indexOf(worst[a.metric].level)) worst[a.metric] = a;
  page.append(...Object.values(worst).map(alertCard));

  // one card per measure: the number of this hour, and the hours ahead as a small line
  const hour = karachiNow().toISOString().slice(0, 13) + ":00";
  let start = [...D.past.temperature.x, ...t.x].filter(x => x < hour).length;
  const all = [...new Set([...D.past.temperature.x, ...t.x])];
  if (all.length - start < 2) start = Math.max(all.length - 24, 0);   // the newest data is more than a day old
  const coming = m => all.slice(start).map(x => [x, D.past[m]?.y[D.past[m].x.indexOf(x)] ?? D.forecast[m].y[D.forecast[m].x.indexOf(x)]]).filter(([, v]) => v !== undefined && v !== null);
  const left = all.length - start - 1, cards = el("div", { className: "cards" });
  for (const m of ["us_aqi", "precipitation_probability", "humidity", "uv_index", "wind_speed", "wind_direction"].filter(m => ready.includes(m))) {
    const list = coming(m), v = list.map(([, y]) => y), digits = METRICS[m][2], u = unit(m), most = Math.max(...v);
    if (!v.length) continue;
    if (m === "wind_direction") { cards.append(card(name(m), capital(compass([v[0]])), "", null, "Where the wind comes from", sparkArrows(v))); continue; }
    const about = m === "precipitation_probability" && ready.includes("precipitation") ? `Total rain expected: ${coming("precipitation").reduce((sum, [, y]) => sum + y, 0).toFixed(1)} mm`
      : m === "uv_index" ? `Strongest at ${list.find(([, y]) => y === most)[0].slice(11)}: ${most.toFixed(1)}`
      : `From ${Math.min(...v).toFixed(digits)} to ${most.toFixed(digits)}${u === "%" || !u ? u : " " + u} in the next ${left} hours`;
    cards.append(card(m === "us_aqi" ? "Air quality" : name(m), v[0].toFixed(digits), m === "us_aqi" ? "US AQI" : u, levelWord(m, v[0]), about, sparkLine(v, m !== "us_aqi", u === "%" && 100)));
  }
  page.append(section("Right now, and where it is going", `The number is this hour. The line is the next ${left} hours.`), cards);

  if (!ready.includes(detail)) detail = "temperature";
  const calm = !Object.keys(worst).length, report = D.report[0], old = D.alerts[0];
  const box = tile(), drawDetail = () => box.replaceChildren(pills(ready, detail, name, m => { detail = m; }, drawDetail), ...detailChart(detail));   // the banner stays as it is
  drawDetail();
  page.append(section("The forecast in detail", "Made every hour by the Forecast Agent. Choose a measure."), el("div", { className: "wide" },
    el("div", { className: "side" }, box,
      tile(el("details", {}, text("summary", "Show the forecasts as a table"),
        table(t.x.map(x => ({ x, ...Object.fromEntries(ready.map(m => [m, D.forecast[m].y[D.forecast[m].x.indexOf(x)]?.toFixed(1)])) })),
          [["x", "Time", "time"], ...ready.map(m => [m, name(m), "num"])])))),
    el("div", { className: "side" },
      calm ? tile(text("div", "Alerts", "label"), text("h3", "No active alerts"), old ? small(`The last one: ${name(old.metric).toLowerCase()}, ${when(old.starts_at)}.`) : null) : null,
      report ? tile(text("div", "Weather report", "label"), text("h3", report.headline), ...report.body.split("\n").filter(p => p.trim()).map(p => text("p", p)),
        small(`Written by ${report.source === "llm" ? "the Weather Report Agent" : "the fixed backup text"}, ${when(report.created_at)}`)) : null)));
}

function detailChart(m) {   // the title, the key and the chart of one measure
  const past = D.past[m], ahead = D.forecast[m], digits = METRICS[m][2], u = unit(m) ? " " + unit(m) : "", angle = m === "wind_direction";
  const error = angle ? 0 : D.in_use?.[m]?.error || 0, highest = Math.max(...past.y, ...ahead.y) + error;
  const title = angle ? `${name(m)}: mostly from the ${compass(ahead.y)}` : m === "precipitation" ? `${name(m)}: ${ahead.y.reduce((a, b) => a + b, 0).toFixed(1)} mm in total`
    : `${name(m)}: ${Math.min(...ahead.y).toFixed(digits)} to ${Math.max(...ahead.y).toFixed(digits)}${u}`;
  const yaxis = angle ? { range: [-8, 368], tickvals: [0, 90, 180, 270, 360], ticktext: ["North", "East", "South", "West", "North"], ticksuffix: "  " }   // 359° and 1° are neighbours, so dots and not a line
    : m === "precipitation" ? { ...suffix(m), range: [0, Math.max(1, highest * 1.1)] }   // a dry day: show 0 to 1 mm, not -1 to 1
    : { ...suffix(m), rangemode: Math.max(...past.y) < 15 && Math.min(...past.y, ...ahead.y) >= 0 ? "tozero" : "normal" };
  const usual = { x: [...ahead.x, ...[...ahead.x].reverse()], y: [...ahead.y.map(v => Math.min(v + error, unit(m) === "%" ? 100 : Infinity)),
    ...ahead.y.map(v => Math.max(v - error, Math.min(0, ...past.y))).reverse()], fill: "toself", mode: "none", fillcolor: "rgba(217,112,26,.15)", hoverinfo: "skip" };
  const joined = angle ? ahead : { x: [past.x.at(-1), ...ahead.x], y: [past.y.at(-1), ...ahead.y] };   // no gap between the two lines
  const dots = c => angle ? { mode: "markers", marker: { size: 8, color: c } } : {};
  return [text("h2", title), key(["Last 24 hours"], ["Next 24 hours", "ahead"], ...(error ? [[`Usual error, about ${error.toFixed(Math.max(digits, 1))}${u}`, "error"]] : [])),
    chart(title, [...(error ? [usual] : []), { ...line("Forecast", joined, ORANGE), ...dots(ORANGE) }, { ...line("Last 24 hours", past, BLUE), ...dots(BLUE) }],
      { yaxis, xaxis: { dtick: 12 * 3600e3, tickformat: "%H:%M\n%a %d", tickangle: 0 },
        shapes: [{ type: "line", x0: past.x.at(-1), x1: past.x.at(-1), yref: "paper", y0: 0, y1: 1, line: { color: AXIS, width: 1, dash: "dot" } }] }, 350)];
}

// An alert counts until the end of its last hour
const alertsNow = () => { const from = new Date(karachiNow() - 3600e3).toISOString().slice(0, 16); return D.alerts.filter(a => a.ends_at > from); };
const alertCard = a => tile(el("div", { className: "alert" }, pill(a.level), text("h3", name(a.metric)), small(`${when(a.starts_at)} to ${when(a.ends_at)}`),
  el("div", { className: "three" }, ...[["General public", a.general_public], ["Sensitive groups", a.sensitive_groups],
    ["Outdoor workers", a.outdoor_workers]].map(([t, body]) => el("div", {}, text("h4", t), text("p", body))))));

function agentsPage() {
  page.append(text("h1", "Alerts and agents"), made("Fixed rules check every forecast for danger, and the LLM writes the advice for three groups of people.", "Made by the Alert Agent, every hour."));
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
  page.append(text("h1", "Drift and failures"), made("Drift means the world has changed and the models may get worse. When a bar passes the limit, the agent warns the team on GitHub and starts a new training.", "Made by the Drift Agent, once a day."), el("div", { className: "two" },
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
  page.append(text("h1", "Models"));
  if (!D.scores.length) return page.append(tile(text("p", "No training run has been saved yet.")));
  page.append(made(`Every day five models compete on the newest 30 days, which they did not learn from. A new model replaces the current one only when it is better. This run: ${when(D.scores[0].time)}.`, "Made by the training pipeline, every day and after drift."),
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
    chart("Forecast against reality", [line("What happened", h.actual, BLUE), line("Forecast", h.forecast, ORANGE)], { yaxis: suffix(m) }, 320)));
}

function dataPage() {
  const first = at(D.first + "T00:00").toLocaleDateString("en-GB", { timeZone: "UTC", day: "numeric", month: "short", year: "numeric" });
  page.append(text("h1", "Explore the data"), made(`What a year of Karachi weather looks like: ${D.hours.toLocaleString("en")} hours since ${first}. We looked at this before we chose the models.`, "Made by the feature pipeline."), metricPills(Object.keys(D.eda)));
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
  page.append(text("h1", "How it works"), made("AgentWeather runs by itself. Each part below hands its result to the next one.", "All of it runs on GitHub Actions and Hopsworks."),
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
  document.getElementById("nav").replaceChildren(...Object.entries(PAGES).map(([k, [title]]) => {
    const a = el("a", { href: "#" + k });
    a.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${ICONS[k]}"/></svg>`;
    a.append(title);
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
  .catch(() => page.replaceChildren(tile(text("p", "The forecasts could not be loaded right now. Please try again in a few minutes."))));

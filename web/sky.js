// The living sky at the top of the Forecast page. The website and the Streamlit app both use this file.
// It draws Karachi's sky for any hour of the forecast: the sun is where it really is at that hour.
// All text from the data goes in with textContent, so nothing in it can run as code.
const NAMES = { temperature: "Temperature", us_aqi: "Air quality", precipitation: "Rain", precipitation_probability: "Chance of rain",
  humidity: "Humidity", uv_index: "UV index", wind_speed: "Wind speed" };
const READINGS = [["us_aqi", "Air quality (AQI)", v => v.toFixed(0)], ["precipitation_probability", "Chance of rain", v => v.toFixed(0) + " %"],
  ["humidity", "Humidity", v => v.toFixed(0) + " %"], ["uv_index", "UV index", v => v.toFixed(1)], ["wind_speed", "Wind", v => v.toFixed(1) + " m/s"]];
const LEVELS = ["advisory", "warning", "severe"];
const HOUR = 3600e3, RAD = Math.PI / 180;
// Times in the data have no zone: they are already Karachi time, so we read and show them as UTC
const at = t => Date.parse(t + ":00Z");
const clock = ms => { const h = new Date(ms).getUTCHours(); return `${(h + 11) % 12 + 1} ${h < 12 ? "AM" : "PM"}`; };
const dayName = ms => new Date(ms).toLocaleDateString("en-GB", { timeZone: "UTC", weekday: "long" });
const mix = (a, b, k) => a + (b - a) * k;

function el(tag, className = "", text = "") {
  const node = document.createElement(tag);
  node.className = className;
  if (text) node.textContent = text;
  return node;
}

// Where the sun is over Karachi: height in degrees, and hours from noon
function sun(ms) {
  const d = new Date(ms), day = (ms - Date.UTC(d.getUTCFullYear(), 0, 0)) / 864e5;
  const tilt = -23.44 * RAD * Math.cos(2 * Math.PI * (day + 10) / 365), lat = 24.86 * RAD;
  const fromNoon = d.getUTCHours() + d.getUTCMinutes() / 60 - 12.53;
  return [Math.asin(Math.sin(lat) * Math.sin(tilt) + Math.cos(lat) * Math.cos(tilt) * Math.cos(fromNoon * 15 * RAD)) / RAD, fromNoon];
}
// Colours of the top of the sky and of the horizon, by height of the sun
const LIGHT = [[-16, [5, 9, 26], [16, 25, 52]], [-8, [14, 23, 62], [70, 56, 92]], [-2, [38, 58, 112], [214, 110, 84]], [3, [62, 100, 158], [250, 166, 98]],
  [12, [52, 112, 180], [226, 200, 172]], [26, [30, 96, 178], [164, 204, 232]]];
function colors(height) {
  const h = Math.min(Math.max(height, -16), 26), i = Math.max(1, LIGHT.findIndex(row => h <= row[0])), [a, b] = [LIGHT[i - 1], LIGHT[i]];
  const k = (h - a[0]) / (b[0] - a[0]);
  return [1, 2].map(c => a[c].map((v, j) => mix(v, b[c][j], k) / 255));
}

// The city, drawn once: red = far buildings, green = near buildings, blue = lit windows
function city() {
  const c = document.createElement("canvas"), g = c.getContext("2d");
  c.width = 2048; c.height = 256;
  let seed = 7;
  const rnd = () => (seed = seed * 16807 % 2147483647) / 2147483647;
  g.fillStyle = "#000"; g.fillRect(0, 0, 2048, 256);
  const windows = (x, y, w, h, base) => {
    for (let a = x + 4; a < x + w - 5; a += 7) for (let b = y + 6; b < 250; b += 9)
      if (rnd() < .34) { g.fillStyle = `${base}${rnd() > .5 ? "ff" : "99"}`; g.fillRect(a, b, 3, 4); }
  };
  for (let x = -10; x < 2048;) {
    const w = 18 + rnd() * 34, h = 34 + rnd() * rnd() * 120;
    g.fillStyle = "#f00"; g.fillRect(x, 256 - h, w, h);
    if (rnd() < .3) g.fillRect(x + w / 2 - 1, 256 - h - 16, 2, 16);
    windows(x, 256 - h, w, h, "#ff00"); x += w + rnd() * 5;
  }
  const block = (x, w, h) => { g.fillStyle = "#ff0"; g.fillRect(x, 256 - h, w, h); windows(x, 256 - h, w, h, "#ffff"); };
  for (let x = 0; x < 2048;) { const w = 26 + rnd() * 50; block(x, w, 16 + rnd() * 46); x += w + rnd() * 16; }
  const tower = (x, w, h) => { block(x, w, h); g.fillStyle = "#ff0"; g.fillRect(x + w * .3, 246 - h, w * .4, 12); g.fillRect(x + w / 2 - 1, 222 - h, 2, 30); };
  tower(1240, 44, 200); tower(1290, 34, 172); tower(560, 40, 150); tower(1560, 30, 128); tower(330, 34, 118);
  // The tomb of Quaid-e-Azam: sloping white walls, an arch and a dome
  g.fillStyle = "#000"; g.fillRect(880, 120, 210, 136);
  g.fillStyle = "#ff0"; g.beginPath(); g.moveTo(910, 256); g.lineTo(926, 176); g.lineTo(1044, 176); g.lineTo(1060, 256); g.fill();
  g.beginPath(); g.moveTo(934, 178); g.bezierCurveTo(930, 118, 966, 102, 985, 92); g.bezierCurveTo(1004, 102, 1040, 118, 1036, 178); g.fill();
  g.fillRect(984, 78, 2, 18);
  g.fillStyle = "#ffff00"; g.fillRect(880, 240, 210, 16);
  g.fillStyle = "#ffffff"; g.beginPath(); g.moveTo(972, 240); g.lineTo(972, 212); g.quadraticCurveTo(985, 192, 998, 212); g.lineTo(998, 240); g.fill();
  // A mosque with two minarets
  g.fillStyle = "#ff0"; g.beginPath(); g.arc(1760, 206, 34, Math.PI, 0); g.fill(); g.fillRect(1716, 204, 88, 52);
  for (const x of [1700, 1812]) { g.fillRect(x, 116, 9, 140); g.fillRect(x - 3, 150, 15, 5); g.beginPath(); g.moveTo(x - 1, 117); g.lineTo(x + 4.5, 92); g.lineTo(x + 10, 117); g.fill(); }
  return c;
}

const VERTEX = "attribute vec2 p; void main() { gl_Position = vec4(p, 0., 1.); }";
const FRAGMENT = `precision highp float;
uniform vec2 size, sunAt, moonAt; uniform float time, seaLine, cityTall, night, high, cloudy, phase; uniform vec3 top, low; uniform sampler2D city;
float hash(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float noise(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f);
  return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y); }
float fbm(vec2 p) { float v = 0., a = .5; for (int i = 0; i < 5; i++) { v += a * noise(p); p = mat2(1.6, 1.2, -1.2, 1.6) * p; a *= .5; } return v; }
vec3 skyAt(vec2 p) {   // p in units of the height, y = 0 at the sea line
  float up = clamp(p.y / (1. - seaLine), 0., 1.);
  vec3 c = mix(low, top, pow(up, .55));
  float d = distance(p, sunAt), day = 1. - night;
  vec3 warm = mix(vec3(1., .55, .25), vec3(1., .95, .85), high);
  c += warm * day * (.38 * exp(-d * 5.) + .22 * exp(-d * 1.7) * (1. - high));
  // stars, then the moon with its real phase
  vec2 g = p * 95.; float s = hash(floor(g)); vec2 o = fract(g) - vec2(hash(floor(g) + 3.), hash(floor(g) + 7.)) * .6 - .2;
  c += night * step(.965, s) * smoothstep(.16, .0, length(o)) * (.55 + .45 * sin(time * 1.5 + s * 900.)) * smoothstep(.02, .3, up);
  vec2 m = (p - moonAt) / .034; float r = length(m);
  float lit = smoothstep(-.12, .12, m.x * sign(phase) + sqrt(max(0., 1. - m.y * m.y)) * cos(phase * 3.14159) * -1.);
  float face = .82 + .18 * noise(m * 2.4 + 5.);
  c = mix(c, vec3(.96, .95, .88) * face * max(lit, .05) + c * .3, night * smoothstep(1., .94, r));
  c += night * vec3(.5, .6, .85) * .22 * exp(-distance(p, moonAt) * 7.);
  c = mix(c, vec3(1.25, 1.15, .95) * mix(vec3(1., .72, .42), vec3(1), high), day * smoothstep(.036, .031, d));
  // clouds on a flat layer, so they get smaller towards the horizon
  vec2 q = vec2(p.x, 1.) / (p.y + .16) * vec2(1.1, .55); q.x += time * .012;
  float n = fbm(q * 1.5 + fbm(q * 1.1 + time * .008) * .7), n2 = fbm(q * 1.5 + vec2(.12, -.16));
  float cover = smoothstep(.56 - cloudy * .3, .9 - cloudy * .22, n) * smoothstep(.0, .14, p.y);
  vec3 light = mix(low * 1.05 + warm * .18, vec3(1.02), high * .8) + warm * .35 * exp(-d * 2.6) * day;
  vec3 dark = mix(top, low, .55) * mix(.7, .92, high);
  return mix(c, mix(dark, light, clamp(.55 + (n - n2) * 3.2, 0., 1.)) * mix(1., .5, night), cover * mix(.82, .6, night));
}
vec3 scene(vec2 p) {
  vec3 c = skyAt(p);
  vec4 b = texture2D(city, vec2(p.x / (cityTall * 8.) + .48, 1. - p.y / cityTall));
  float in_ = step(p.y, cityTall);
  vec3 shade = mix(top * .32, low * .5, .35);
  float haze = exp(-p.y * 9.);
  float lamps = b.b * night * (.75 + .25 * sin(time * .7 + p.x * 90.));
  c = mix(c, mix(shade, low, .52 + .18 * haze) + lamps * vec3(.75, .5, .25) * .55, smoothstep(.3, .7, b.r) * in_);
  c = mix(c, mix(shade * .75, low, .10 + .22 * haze) + lamps * vec3(1., .72, .38), smoothstep(.3, .7, b.g) * in_);
  return c;
}
void main() {
  vec2 p = vec2((gl_FragCoord.x - .5 * size.x) / size.y, gl_FragCoord.y / size.y - seaLine);
  vec3 c;
  if (p.y > 0.) c = scene(p);
  else {
    float far = 1. / (.03 - p.y);
    float w = noise(vec2(p.x * far * 1.6 + time * .25, far * 5. - time * .8)) + .5 * noise(vec2(p.x * far * 4. - time * .4, far * 11. + time));
    vec2 m = vec2(p.x + (w - .75) * .035 * min(1., -p.y * 14.), -p.y * 1.25 + (w - .75) * .05 * min(1., -p.y * 10.) + .002);
    c = scene(m) * .74;
    c = mix(c, top * .5, clamp(-p.y * 2.3, 0., .82));
    float glow = exp(-abs(p.x - sunAt.x) * (7. - 4. * high)) * (1. - night), moon = exp(-abs(p.x - moonAt.x) * 16.) * night * .5;
    c += (mix(vec3(1., .6, .3), vec3(1., .96, .9), high) * glow + vec3(.7, .78, .95) * moon) * smoothstep(.95, 1.35, w) * .55 * exp(p.y * 3.);
  }
  c *= mix(.76, 1., smoothstep(-.5 * size.x / size.y, .1, p.x));   // calmer behind the words
  gl_FragColor = vec4(c + (hash(gl_FragCoord.xy) - .5) / 128., 1.);
}`;

function painter(canvas) {   // returns a function that draws one frame, or null without WebGL
  const gl = canvas.getContext("webgl", { antialias: false, powerPreference: "low-power" });
  if (!gl) return null;
  const program = gl.createProgram();
  for (const [type, code] of [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, FRAGMENT]]) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, code); gl.compileShader(shader); gl.attachShader(program, shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) { console.warn(gl.getShaderInfoLog(shader)); return null; }
  }
  gl.linkProgram(program); gl.useProgram(program);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0); gl.bindAttribLocation(program, 0, "p"); gl.vertexAttribPointer(gl.getAttribLocation(program, "p"), 2, gl.FLOAT, false, 0, 0);
  gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, city());
  gl.generateMipmap(gl.TEXTURE_2D);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.MIRRORED_REPEAT);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  const places = {};
  return values => {
    gl.viewport(0, 0, canvas.width, canvas.height);
    for (const [k, v] of Object.entries(values)) {
      const place = places[k] ??= gl.getUniformLocation(program, k), list = [v].flat();
      gl[`uniform${list.length}f`](place, ...list);
    }
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  };
}

// data: latest, past, forecast and alerts from the data file
export default function ({ data, parentElement }) {
  const now = Math.floor((Date.now() + 5 * HOUR) / HOUR) * HOUR;   // this hour in Karachi
  // Hour by hour from now on. If the newest measurement is late, this hour comes from the forecast.
  const hours = new Map();
  for (const [source, measured] of [[data.past, true], [data.forecast, false]]) {
    for (const [metric, s] of Object.entries(source)) s.x.forEach((x, i) => {
      const t = at(x);
      if (s.y[i] !== null) hours.set(t, { ...hours.get(t), t, measured, [metric]: s.y[i] });
    });
  }
  const all = [...hours.values()].filter(h => h.temperature !== undefined).sort((a, b) => a.t - b.t);
  let list = all.filter(h => h.t >= now);
  if (list.length < 2) list = all.filter(h => h.t >= at(data.latest));
  if (list[0].t > now && list[0].t <= now + 2 * HOUR) { const last = all.filter(h => h.t < list[0].t).at(-1); if (last) list.unshift(last); }
  const n = list.length, temps = list.map(h => h.temperature), min = Math.min(...temps), span = Math.max(Math.max(...temps) - min, 1);

  // ---------- the page parts ----------
  const box = el("section", "sky"), canvas = el("canvas");
  canvas.setAttribute("aria-hidden", "true");
  const when = el("p", "sky-when"), big = el("div", "now"), words = el("p", "sky-words"), updated = el("p", "updated");
  const left = el("div"), topRow = el("div", "sky-text"), bottom = el("div", "sky-bottom");
  const h1 = el("h1", "", "Karachi");
  left.append(h1, when, big, words, updated);
  topRow.append(left);

  const active = data.alerts.filter(a => at(a.ends_at) + HOUR > now).sort((a, b) => LEVELS.indexOf(b.level) - LEVELS.indexOf(a.level));
  if (active.length) {
    const card = el("div", "sky-alert"), a = active[0], more = new Set(active.map(x => x.metric)).size - 1;
    card.append(el("span", "pill " + a.level, a.level[0].toUpperCase() + a.level.slice(1)), " ", el("b", "", NAMES[a.metric]), el("p", "", a.general_public));
    if (more) card.append(el("p", "small", `${more} more on the Alerts page`));
    topRow.append(card);
  }
  const rain = list.reduce((sum, h) => sum + (h.precipitation || 0), 0), late = Math.round((now - at(data.latest)) / HOUR);
  words.textContent = `${min.toFixed(0)} to ${(min + span).toFixed(0)} °C in the next ${n - 1} hours. ${rain >= .1 ? rain.toFixed(1) + " mm of rain expected." : "No rain expected."}`;
  updated.textContent = `Last measurement: ${dayName(at(data.latest))}, ${clock(at(data.latest))}` + (late > 3 ? `. The hourly update is ${late} hours late.` : "");

  const readings = el("div", "readings"), cells = READINGS.filter(([m]) => list.some(h => h[m] !== undefined)).map(([m, title, format]) => {
    const cell = el("div", "", title), b = el("b");
    cell.append(b); readings.append(cell);
    return [m, b, format];
  });
  const bar = el("div", "timeline"), svg = document.createElementNS("http://www.w3.org/2000/svg", "svg"), path = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
  const across = i => 100 * i / (n - 1), down = v => 34 + 34 * (1 - (v - min) / span);
  svg.setAttribute("viewBox", "0 0 100 100"); svg.setAttribute("preserveAspectRatio", "none"); svg.setAttribute("aria-hidden", "true");
  path.setAttribute("points", temps.map((v, i) => `${across(i)},${down(v)}`).join(" "));
  svg.append(path);
  const track = el("div", "track"), knob = el("i", "knob"), slider = el("input"), play = el("button", "play", "Play the day");
  track.append(svg, knob);
  list.forEach((h, i) => {
    if (i % 3 || i > n - 2 && i !== n - 1) return;
    const temp = el("span", "temp", `${h.temperature.toFixed(0)}°`), hour = el("span", "hour", i ? clock(h.t) : "Now");
    temp.style.left = hour.style.left = across(i) + "%"; temp.style.top = down(h.temperature) + "%";
    track.append(temp, hour);
  });
  Object.assign(slider, { type: "range", min: 0, max: n - 1, step: 1, value: 0, id: "sky-hour" });
  slider.setAttribute("aria-label", "Hour of the forecast");
  play.type = "button";
  bar.append(track, slider);
  const hint = el("div", "hint");
  hint.append(play, el("span", "", "or drag along the line to see any hour"));
  bottom.append(readings, bar, hint);
  box.append(canvas, topRow, bottom);
  parentElement.querySelector(".sky")?.remove();
  parentElement.classList.add("aw");   // look.css styles only what is inside .aw
  parentElement.append(box);

  // ---------- drawing ----------
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches, draw = painter(canvas);
  let target = 0, shown = 0, playing = false, label = -1, last = 0, visible = true, stopped = false, seaLine = .4, slow = 0, detail = 1;
  const phase = (() => { const age = ((Date.now() / 864e5 - 10962.76) / 29.530588) % 1; return age < .5 ? 2 * age : 2 * age - 2; })();   // 0 new, ±1 full

  function write(i) {
    const h = list[i];
    h1.textContent = "Karachi";
    when.textContent = (i ? "" : "Now, ") + `${dayName(h.t)} ${clock(h.t)}` + (h.measured ? "" : i ? ", forecast" : ", from the forecast");
    big.textContent = h.temperature.toFixed(0) + "°";
    for (const [m, b, format] of cells) b.textContent = h[m] === undefined ? "–" : format(h[m]);
    slider.setAttribute("aria-valuetext", `${when.textContent}: ${big.textContent}`);
  }
  function frame(ms) {
    if (stopped || !box.isConnected) return;
    requestAnimationFrame(frame);
    if (!visible || ms - last < 33) return;
    const step = Math.min((ms - last) / 1000, .1);
    slow = step > .07 ? slow + 1 : 0;   // a slow computer: draw fewer pixels
    if (slow > 12 && detail > .4) { detail *= .7; slow = 0; resize(); }
    last = ms;
    if (playing) { target = Math.min(target + step * 1.7, n - 1); if (target >= n - 1) stop(); slider.value = Math.round(target); }
    const before = shown;
    shown = calm ? target : mix(shown, target, 1 - Math.exp(-step * 5));
    if (Math.abs(shown - target) < .002) shown = target;
    const i = Math.round(shown);
    if (i !== label) write(label = i);
    if (calm && before === shown && frame.done) return;
    frame.done = true;
    const lo = Math.floor(shown), hi = Math.min(lo + 1, n - 1), k = shown - lo;
    knob.style.left = across(shown) + "%"; knob.style.top = down(mix(temps[lo], temps[hi], k)) + "%";

    const t = mix(list[lo].t, list[hi].t, k) + (shown === 0 ? Date.now() % HOUR : 0), [height, fromNoon] = sun(t), [top, low] = colors(height);
    const rgb = c => `rgb(${c.map(v => Math.round(v * 255))})`;
    box.style.background = `linear-gradient(${rgb(top)}, ${rgb(low)} ${100 - 100 * seaLine}%, ${rgb(top.map(v => v * .5))})`;
    if (!draw) return;
    const wide = canvas.width / canvas.height, nightHour = ((fromNoon + 24) % 24 - 12) / 7;   // -1 to 1 through the night
    draw({ size: [canvas.width, canvas.height], time: calm ? 0 : ms / 1000 % 5000, seaLine, cityTall: Math.min(.3, .16 * wide + .06), top, low,
      sunAt: [fromNoon / 7 * wide * .42, Math.sin(height * RAD) * .8 * (1 - seaLine) + .015],
      moonAt: [nightHour * wide * .36, (1 - nightHour * nightHour) * .5 * (1 - seaLine) + .1 * (1 - seaLine)],
      night: Math.min(Math.max((-height - 1) / 11, 0), 1), high: Math.min(Math.max(height / 24, 0), 1), phase,
      cloudy: Math.min(.35 + (list[i].precipitation_probability || 0) / 100, 1) });
  }
  const stop = () => { playing = false; play.textContent = "Play the day"; };
  play.onclick = () => {
    if (playing) return stop();
    if (target >= n - 1) target = shown = 0;
    playing = true; play.textContent = "Pause";
  };
  slider.oninput = () => { stop(); target = Number(slider.value); };
  const resize = () => {
    const w = box.clientWidth, h = box.clientHeight, scale = Math.min(1, 1100 / w) * detail;
    if (!w || !h) return;
    canvas.width = Math.round(w * scale); canvas.height = Math.round(h * scale);
    seaLine = (bottom.offsetHeight + 6) / h; frame.done = false;
  };
  const size = new ResizeObserver(resize);
  const seen = new IntersectionObserver(([e]) => { visible = e.isIntersecting; });
  size.observe(box); seen.observe(box);
  requestAnimationFrame(frame);
  return () => { stopped = true; size.disconnect(); seen.disconnect(); };
}

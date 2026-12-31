// Thin lines that blow the way the forecast wind blows, and rain when the model expects rain. Every page uses it.
// wind() gives { angle, speed, rain } for the hour that is shown. The answer is a function that stops the lines.
export function blow(canvas, wind, count = 90) {
  const lines = Array.from({ length: count }, () => ({ x: Math.random(), y: Math.random(), life: Math.random() * 160 })), ink = canvas.getContext("2d"); let frame;
  const draw = () => {
    frame = requestAnimationFrame(draw); const box = canvas.getBoundingClientRect(); if (box.bottom < 0 || box.top > innerHeight) return;   // not on the screen
    const W = canvas.width, H = canvas.height, now = wind(), wet = now.rain >= .1, a = now.angle * Math.PI / 180, dx = -Math.sin(a), dy = Math.cos(a) * .7, speed = .35 * now.speed, long = wet ? 16 : 34;
    ink.clearRect(0, 0, W, H); ink.lineWidth = 1.3;
    for (const p of lines) {
      const vx = wet ? dx * 1.5 : dx * speed, vy = wet ? 9 : dy * speed, L = Math.hypot(vx, vy) || 1; p.x += vx / W; p.y += vy / H;
      if (--p.life < 0 || p.y > 1.05) Object.assign(p, { x: Math.random(), y: wet ? Math.random() * .6 : Math.random(), life: 160 });
      const x = p.x * W, y = p.y * H, x2 = x - vx / L * long, y2 = y - vy / L * long, g = ink.createLinearGradient(x, y, x2, y2);
      g.addColorStop(0, `rgba(190,220,255,${Math.min(p.life, 160 - p.life) / 80 * .42})`); g.addColorStop(1, "rgba(190,220,255,0)"); ink.strokeStyle = g; ink.beginPath(); ink.moveTo(x, y); ink.lineTo(x2, y2); ink.stroke();
    }
  };
  draw(); return () => cancelAnimationFrame(frame);
}

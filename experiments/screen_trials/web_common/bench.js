// ブラウザ候補の共通部分: 盤面の状態(Python 版 World と同じ動き)と計測。
// renderer は { ensure(n), draw(xs, ys, teams, n, hud) } を持つ。draw は 1 フレーム分を描き終える(GPU への送信まで)。
export const W = 800, H = 600, CELL = 20, UNIT = 6;
export const COLORS = [0xdc3c3c, 0x3c6ee6], BG = 0x14141c, GRID = 0x323240;
export const css = (c) => "#" + c.toString(16).padStart(6, "0");

function rng(seed) {
  return () => { seed |= 0; seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}

export class World {
  constructor(n) {
    const r = rng(1);
    this.n = n; this.tick = 0;
    this.x = new Float32Array(n); this.y = new Float32Array(n);
    this.vx = new Float32Array(n); this.vy = new Float32Array(n); this.team = new Uint8Array(n);
    for (let i = 0; i < n; i++) {
      this.x[i] = r() * (W - UNIT); this.y[i] = r() * (H - UNIT);
      this.vx[i] = r() * 4 - 2; this.vy[i] = r() * 4 - 2; this.team[i] = i % 2;
    }
  }
  step() {
    const mx = W - UNIT, my = H - UNIT, { x, y, vx, vy } = this;
    for (let i = 0; i < this.n; i++) {
      let nx = x[i] + vx[i]; if (nx < 0 || nx > mx) { vx[i] = -vx[i]; nx = x[i] + vx[i]; }
      let ny = y[i] + vy[i]; if (ny < 0 || ny > my) { vy[i] = -vy[i]; ny = y[i] + vy[i]; }
      x[i] = nx; y[i] = ny;
    }
    this.tick++;
  }
  hud() {
    let r = 0; for (let i = 0; i < this.n; i++) if (this.team[i] === 0) r++;
    return `tick ${this.tick}  red ${r}  blue ${this.n - r}  N ${this.n}`;
  }
}

const params = new URLSearchParams(location.search);
const WARMUP = +(params.get("warmup") || 30), FRAMES = +(params.get("frames") || 300);
const NS = (params.get("ns") || "100,1000,10000").split(",").map(Number);
const raf = () => new Promise((r) => requestAnimationFrame(r));
const mean = (a) => a.reduce((s, v) => s + v, 0) / a.length;
const p95 = (a) => [...a].sort((p, q) => p - q)[Math.floor(a.length * 0.95) - 1];
const r3 = (v) => Math.round(v * 1000) / 1000;

async function post(obj) {
  await fetch("/result", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(obj) });
}

export async function run(name, renderer, extra = {}) {
  const mode = params.get("mode") || "bench";
  try {
    if (mode === "bench") await bench(name, renderer, extra);
    else await handoff(name, renderer, extra);
  } catch (e) {
    await post({ rows: [], error: String(e && e.stack || e) });
  }
}

async function bench(name, renderer, extra) {
  const rows = [];
  let snapshot = null;
  for (const n of NS) {
    await renderer.ensure(n);
    const w = new World(n);
    const upd = [], drw = [], gap = [];
    let prev = null;
    for (let i = 0; i < WARMUP + FRAMES; i++) {
      const ts = await raf();
      const t0 = performance.now(); w.step(); const t1 = performance.now();
      renderer.draw(w.x, w.y, w.team, n, w.hud()); const t2 = performance.now();
      if (i >= WARMUP) { upd.push(t1 - t0); drw.push(t2 - t1); if (prev !== null) gap.push(ts - prev); }
      prev = ts;
    }
    const interval = mean(gap);
    rows.push({ name, n, frames: FRAMES, warmup: WARMUP, update_ms: r3(mean(upd)), draw_ms: r3(mean(drw)),
      draw_p95_ms: r3(p95(drw)), frame_ms: r3(interval), fps: Math.round(10000 / interval) / 10,
      note: "frame_ms = requestAnimationFrame の間隔(合成・GPU を含む)。update/draw は JS 側の時間" });
    if (n === 1000 && renderer.snapshot) snapshot = await renderer.snapshot();
  }
  await post({ rows, snapshot, userAgent: navigator.userAgent, ...extra, ...(renderer.info ? renderer.info() : {}) });
}

const log = (m) => fetch("/log", { method: "POST", body: JSON.stringify({ m }) });

async function handoff(name, renderer, extra) {
  log("handoff start");
  const n = 1000;
  await renderer.ensure(n);
  const xs = new Float32Array(n), ys = new Float32Array(n), ts = new Uint8Array(n);
  let frames = 0, dec = 0, drw = 0, last = -1;
  const t0 = performance.now();
  await new Promise((resolve) => {
    const es = new EventSource(`/stream?n=${n}&ticks=300&hz=60`);
    es.onmessage = (e) => {
      const a = performance.now();
      const s = JSON.parse(e.data);
      const u = s.units;
      for (let i = 0; i < u.length; i++) { xs[i] = u[i][0]; ys[i] = u[i][1]; ts[i] = u[i][2]; }
      const b = performance.now();
      renderer.draw(xs, ys, ts, u.length, `tick ${s.tick}  red ${s.counts[0]}  blue ${s.counts[1]}`);
      drw += performance.now() - b; dec += b - a; frames++; last = s.tick;
    };
    es.addEventListener("end", () => { es.close(); resolve(); });
    es.onopen = () => log("open");
    es.onerror = () => { log("error readyState=" + es.readyState + " frames=" + frames); es.close(); resolve(); };
  });
  const sec = (performance.now() - t0) / 1000;
  await post({ rows: [{ n, received: frames, rendered_frames: frames, last_tick: last, seconds: r3(sec),
    decode_ms_avg: r3(dec / Math.max(1, frames)), draw_ms_avg: r3(drw / Math.max(1, frames)) }], ...extra });
}

# NiceGUI の試作。 python bench.py [window|headless]
# 状態は Python(サーバー)が持ち、毎 tick ui.run_javascript で JSON をブラウザへ送り、ブラウザの canvas で描く。
# 各 N で 5 秒間、60Hz を目標に送る。最後に handoff(別プロセスのエンジンの状態を中継)を 5 秒。
# ブラウザ側の到着間隔・描画時間をブラウザから /result に送ってもらい保存する。
import asyncio
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
mode = sys.argv[1] if len(sys.argv) > 1 else "window"
from fastapi import Request
from nicegui import app, ui
from common import *

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PROFILE = os.path.join(os.path.dirname(RESULTS), "_edge_profile")
PORT = 8931
server_rows = []

JS = """
<script>
const S = {stats: {}, cur: null};
window.drawState = (s) => {
  const t0 = performance.now();
  const c = document.getElementById('board'); if (!c) return;
  const ctx = c.getContext('2d');
  ctx.fillStyle = '#14141c'; ctx.fillRect(0, 0, 800, 600);
  ctx.strokeStyle = '#323240'; ctx.beginPath();
  for (let x = 0; x <= 800; x += 20) { ctx.moveTo(x + .5, 0); ctx.lineTo(x + .5, 600); }
  for (let y = 0; y <= 600; y += 20) { ctx.moveTo(0, y + .5); ctx.lineTo(800, y + .5); }
  ctx.stroke();
  const col = ['#dc3c3c', '#3c6ee6'];
  for (let t = 0; t < 2; t++) { ctx.fillStyle = col[t]; for (const u of s.units) if (u[2] === t) ctx.fillRect(u[0], u[1], 6, 6); }
  ctx.fillStyle = '#fff'; ctx.font = '18px sans-serif';
  ctx.fillText(`tick ${s.tick}  red ${s.counts[0]}  blue ${s.counts[1]}  N ${s.units.length}`, 8, 24);
  const key = s.phase;
  const st = S.stats[key] || (S.stats[key] = {n: 0, draw: 0, gaps: [], last: null});
  const now = performance.now();
  if (st.last !== null) st.gaps.push(now - st.last);
  st.last = now; st.n++; st.draw += now - t0;
};
window.finish = async () => {
  const out = {};
  for (const [k, st] of Object.entries(S.stats)) {
    const g = [...st.gaps].sort((a, b) => a - b), m = g.length ? g[Math.floor(g.length / 2)] : NaN;  // 中央値(段の切り替えの間を除くため)
    out[k] = {received: st.n, draw_ms_avg: +(st.draw / st.n).toFixed(3), arrival_interval_median_ms: +m.toFixed(3),
              arrivals_per_s: +(1000 / m).toFixed(1)};
  }
  const snap = document.getElementById('board').toDataURL('image/png');
  await fetch('/result', {method: 'POST', headers: {'Content-Type': 'application/json'},
                          body: JSON.stringify({browser: out, snapshot: snap, userAgent: navigator.userAgent})});
};
</script>
"""


@app.post("/result")
async def result(req: Request):
    data = await req.json()
    snap = data.pop("snapshot", None)
    if snap:
        import base64

        with open(os.path.join(RESULTS, f"shot_nicegui_{mode}.png"), "wb") as f:
            f.write(base64.b64decode(snap.split(",", 1)[1]))
    save(f"nicegui_{mode}", server_rows, {**data, "note": "rows = サーバー側(Python)の 1 回の送信にかかった時間。browser = ブラウザ側の到着と描画"})
    app.shutdown()
    return {}


@ui.page("/")
async def page():
    ui.add_body_html(JS)
    ui.element("canvas").props('id=board width=800 height=600')
    await ui.context.client.connected()

    async def push(state, phase):
        t0 = time.perf_counter()
        state["phase"] = phase
        ui.run_javascript(f"drawState({json.dumps(state, separators=(',', ':'))})")
        return time.perf_counter() - t0

    for n in NS:
        w = World(n)
        cost, cnt, nxt = 0.0, 0, time.perf_counter()
        end = nxt + 5
        while time.perf_counter() < end:
            t0 = time.perf_counter()
            w.step()
            cost += (time.perf_counter() - t0) + await push(w.to_state(), f"n{n}")
            cnt += 1
            nxt += 1 / 60
            await asyncio.sleep(max(0, nxt - time.perf_counter()))
        server_rows.append({"name": "nicegui", "n": n, "seconds": 5, "target_hz": 60, "sent": cnt,
                            "sent_per_s": round(cnt / 5, 1), "server_ms_per_send": round(cost / cnt * 1000, 3)})
    # handoff: 別プロセスのエンジンから受けた状態を、そのままブラウザへ中継する
    eng = EngineClient(1000, ticks=300, hz=60)
    last, cnt = -1, 0
    while not eng.finished():
        s = eng.latest()
        if s and s["tick"] != last:
            last = s["tick"]
            await push(s, "handoff")
            cnt += 1
        await asyncio.sleep(0.002)
    eng.close()
    server_rows.append({"name": "nicegui_handoff", "n": 1000, "engine_ticks": eng.received, "relayed": cnt,
                        "decode_ms_avg": round(eng.decode_s / max(1, eng.received) * 1000, 3)})
    await asyncio.sleep(0.5)
    ui.run_javascript("finish()")


def open_browser():
    args = [EDGE, f"--user-data-dir={PROFILE}", "--no-first-run", "--no-default-browser-check", "--disable-extensions",
            "--window-size=840,720", "--new-window", f"http://127.0.0.1:{PORT}/"]
    if mode == "headless":
        args.insert(1, "--headless=new")
    subprocess.Popen(args)


def close_browser():
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    "Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | Where-Object { $_.CommandLine -like '*_edge_profile*' } | "
                    "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"], check=False)


app.on_startup(open_browser)
app.on_shutdown(close_browser)
ui.run(host="127.0.0.1", port=PORT, show=False, reload=False, title="nicegui")

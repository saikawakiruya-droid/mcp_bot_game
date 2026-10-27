# NiceGUI: キー(→)とクリックを受ける試作。入力はブラウザ → サーバー(Python)へ届き、Python が状態を変えて
# ブラウザへ送り返し、ブラウザが描く(往復を含む)。キーは ui.keyboard、クリックは canvas の mousedown を Python へ。
# 時刻: 送った時刻(inject.py の time.time)/ Python が受けた時刻 / ブラウザがその変化を描いて次のフレームが来た時刻(壁時計)。
import asyncio
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
from fastapi import Request
from nicegui import app, ui
from common import *
from stop import stop_tree

EDGE_PROC = []  # 自分が起動した Edge の Popen

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PROFILE = os.path.join(os.path.dirname(RESULTS), "_edge_profile")
PORT = 8933
ev, cursor, selected, seq = [], [0, 15], [None], [0]

JS = """
<script>
window.__presented = {};
window.drawState = (s) => {
  const c = document.getElementById('board'); if (!c) return;
  const ctx = c.getContext('2d');
  ctx.fillStyle = '#14141c'; ctx.fillRect(0, 0, 800, 600);
  const col = ['#dc3c3c', '#3c6ee6'];
  for (let t = 0; t < 2; t++) { ctx.fillStyle = col[t]; for (const u of s.units) if (u[2] === t) ctx.fillRect(u[0], u[1], 6, 6); }
  ctx.lineWidth = 3; ctx.strokeStyle = '#ffdc00'; ctx.strokeRect(s.cursor[0] * 20, s.cursor[1] * 20, 20, 20);
  if (s.selected) { ctx.strokeStyle = '#fff'; ctx.strokeRect(s.selected[0] * 20, s.selected[1] * 20, 20, 20); }
  ctx.fillStyle = '#fff'; ctx.font = '18px sans-serif'; ctx.fillText(`events ${s.seq}`, 8, 24);
  const seqNow = s.seq;
  if (!(seqNow in window.__presented))
    requestAnimationFrame(() => { window.__presented[seqNow] = (performance.timeOrigin + performance.now()) / 1000; });
};
window.finish = async () => {
  await fetch('/result', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({presented: window.__presented, userAgent: navigator.userAgent})});
};
</script>
"""


@app.post("/result")
async def result(req: Request):
    data = await req.json()
    pres = {int(k): v for k, v in data["presented"].items()}
    for r in ev:  # その入力の通し番号を含む状態が、最初に画面に出た時刻
        r["t_present_wall"] = min((t for k, t in pres.items() if k >= r["seq"]), default=None)
    json.dump({"name": "nicegui", "events": ev, "userAgent": data.get("userAgent")},
              open(os.path.join(RESULTS, "input_app_nicegui.json"), "w", encoding="utf-8"), indent=1)
    app.shutdown()
    return {}


@ui.page("/")
async def page():
    ui.add_body_html(JS)
    ui.page_title("input-nicegui")
    cv = ui.element("canvas").props("id=board width=800 height=600")

    def got(kind, detail=None):
        seq[0] += 1
        ev.append({"kind": kind, "seq": seq[0], "t_recv_wall": time.time(), "detail": detail})
        if kind == "key":
            cursor[0] = (cursor[0] + 1) % GRID_W
        else:
            selected[0] = [int(detail[0]) // CELL, int(detail[1]) // CELL]

    ui.keyboard(on_key=lambda e: got("key") if e.key.arrow_right and e.action.keydown else None)
    cv.on("mousedown", lambda e: got("click", [e.args["offsetX"], e.args["offsetY"]]) if e.args.get("button") == 0 else None,
          args=["offsetX", "offsetY", "button"])
    await ui.context.client.connected()
    w = World(1000)
    t_end = time.time() + 45
    while len(ev) < 40 and time.time() < t_end:
        w.step()
        s = w.to_state()
        s.update(cursor=cursor, selected=selected[0], seq=seq[0])
        ui.run_javascript(f"drawState({json.dumps(s, separators=(',', ':'))})")
        await asyncio.sleep(1 / 60)
    await asyncio.sleep(0.5)
    ui.run_javascript("finish()")


def open_browser():
    EDGE_PROC.append(subprocess.Popen([EDGE, f"--user-data-dir={PROFILE}", "--no-first-run", 
            "--hide-crash-restore-bubble", "--noerrdialogs",  # 強制終了のあとの「ページの復元」の窓が手前に出て入力を奪ったため
        "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding", "--disable-background-timer-throttling", "--no-default-browser-check", "--disable-extensions",
                      "--window-size=840,720", "--new-window", f"http://127.0.0.1:{PORT}/"]))


def close_browser():
    stop_tree(EDGE_PROC[0].pid) if EDGE_PROC else None  # 自分が起動した Edge(とその子)だけを PID で止める


app.on_startup(open_browser)
app.on_shutdown(close_browser)
ui.run(host="127.0.0.1", port=PORT, show=False, reload=False, title="input-nicegui")

# Streamlit の試作。サーバー(Python)で盤面を Pillow の画像に描き、st.empty() の中の st.image を差し替える。
# URL の ?label=名前 で結果ファイル名を決める。各 N で 5 秒、60Hz を目標に差し替え、最後に handoff を 5 秒。
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
import streamlit as st
import streamlit.components.v1 as components
from PIL import Image, ImageDraw
from common import *

st.set_page_config(page_title="streamlit", layout="wide")
label = st.query_params.get("label", "")
board = Image.new("RGB", (W, H), BG)
d = ImageDraw.Draw(board)
for gx in range(0, W, CELL):
    d.line([(gx, 0), (gx, H)], fill=GRID)
for gy in range(0, H, CELL):
    d.line([(0, gy), (W, gy)], fill=GRID)


def render(units, hud):
    img = board.copy()
    dr = ImageDraw.Draw(img)
    for x, y, t in units:
        dr.rectangle([x, y, x + UNIT - 1, y + UNIT - 1], fill=COLORS[t])
    dr.text((8, 8), hud, fill=(255, 255, 255), font_size=18)
    return img


# ブラウザ側で、画像が何回差し替わったかを数えてコンソールに出す(Edge のログから読む)
components.html("""<script>
let last = null, n = 0, t0 = performance.now();
function poll() {
  const im = window.parent.document.querySelector('[data-testid="stImage"] img, [data-testid="stFullScreenFrame"] img');
  if (im && im.src !== last) { last = im.src; n++; }
  requestAnimationFrame(poll);
}
poll();
setInterval(() => console.log('STIMG ' + JSON.stringify({n, t: performance.now() - t0})), 500);
</script>""", height=0)
ph = st.empty()
if label:
    rows = []
    for n in NS:
        w = World(n)
        cost_draw = cost_send = 0.0
        cnt, nxt = 0, time.perf_counter()
        t_start = time.strftime("%H:%M:%S")
        end = nxt + 5
        while time.perf_counter() < end:
            t0 = time.perf_counter()
            w.step()
            img = render(zip(w.x, w.y, w.team), w.hud())
            t1 = time.perf_counter()
            ph.image(img)
            t2 = time.perf_counter()
            cost_draw += t1 - t0
            cost_send += t2 - t1
            cnt += 1
            nxt += 1 / 60
            time.sleep(max(0, nxt - time.perf_counter()))
        rows.append({"name": "streamlit", "n": n, "phase_start": t_start, "seconds": 5, "target_hz": 60, "sent": cnt,
                     "sent_per_s": round(cnt / 5, 1), "server_draw_ms": round(cost_draw / cnt * 1000, 3),
                     "server_send_ms": round(cost_send / cnt * 1000, 3)})
    eng = EngineClient(1000, ticks=300, hz=60)
    last, cnt = -1, 0
    t_start = time.strftime("%H:%M:%S")
    while not eng.finished():
        s = eng.latest()
        if s and s["tick"] != last:
            last = s["tick"]
            ph.image(render(s["units"], f"tick {s['tick']}  red {s['counts'][0]}  blue {s['counts'][1]}"))
            cnt += 1
        else:
            time.sleep(0.002)
    eng.close()
    rows.append({"name": "streamlit_handoff", "n": 1000, "phase_start": t_start, "engine_ticks": eng.received, "relayed": cnt,
                 "decode_ms_avg": round(eng.decode_s / max(1, eng.received) * 1000, 3)})
    w = World(1000)
    for _ in range(330):
        w.step()
    render(zip(w.x, w.y, w.team), w.hud()).save(os.path.join(RESULTS, f"shot_{label}.png"))
    save(label, rows, {"note": "サーバー側の時間。ブラウザ側の差し替え回数は Edge のログ(STIMG)から別に記録"})
    st.write("DONE")

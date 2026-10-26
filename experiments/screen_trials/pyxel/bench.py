# Pyxel の試作。 python bench.py [window|headless|handoff]
# Pyxel は 16 色の固定パレットと小さい組み込み文字(4x6)。pyxel.run() ではなく flip() で 1 フレームずつ進める。
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
mode = sys.argv[1] if len(sys.argv) > 1 else "window"
import pyxel
from common import *

pyxel.init(W, H, title="pyxel", fps=1000, display_scale=1, headless=(mode == "headless"))
PCOL = [8, 12]  # 赤, 水色


def draw(units, hud):
    pyxel.cls(0)
    for gx in range(0, W, CELL):
        pyxel.line(gx, 0, gx, H, 1)
    for gy in range(0, H, CELL):
        pyxel.line(0, gy, W, gy, 1)
    rect = pyxel.rect
    for x, y, t in units:
        rect(x, y, UNIT, UNIT, PCOL[t])
    pyxel.text(8, 8, hud, 7)
    pyxel.flip()


rows = []
if mode != "handoff":
    for n in NS:
        w = World(n)
        b = Bench("pyxel", n, mode)
        while not b.frame(w.step, lambda: draw(zip(w.x, w.y, w.team), w.hud())):
            pass
        rows.append(b.summary())
        if n == 1000:
            pyxel.screen.save(os.path.join(RESULTS, f"shot_pyxel_{mode}"), 1)
    save(f"pyxel_{mode}", rows, {"version": pyxel.VERSION})
else:
    n = 1000
    eng = EngineClient(n, ticks=300, hz=60)
    frames, last = 0, -1
    t0 = time.perf_counter()
    while not eng.finished():
        s = eng.latest()
        if s and s["tick"] != last:
            last = s["tick"]
            draw(s["units"], f"tick {s['tick']}  red {s['counts'][0]}  blue {s['counts'][1]}")
            frames += 1
        else:
            time.sleep(0.001)
    el = time.perf_counter() - t0
    eng.close()
    save("pyxel_handoff", [{"n": n, "received": eng.received, "rendered_frames": frames, "seconds": round(el, 2),
                            "decode_ms_avg": round(eng.decode_s / max(1, eng.received) * 1000, 3)}])
pyxel.quit()

# pyglet の試作。 python bench.py [window|hidden|headless|handoff]
# pyglet は y 軸が下から上。上下を合わせるため y を反転して置く。
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
mode = sys.argv[1] if len(sys.argv) > 1 else "window"
import pyglet

if mode == "headless":
    pyglet.options["headless"] = True  # EGL が要る(Linux 向け)。Windows で動くかを試す
from pyglet import shapes
from common import *

win = pyglet.window.Window(W, H, caption="pyglet", vsync=False, visible=(mode != "hidden"))
bg = pyglet.graphics.Batch()
grid = [shapes.Line(gx, 0, gx, H, color=GRID, batch=bg) for gx in range(0, W, CELL)]
grid += [shapes.Line(0, gy, W, gy, color=GRID, batch=bg) for gy in range(0, H, CELL)]
label = pyglet.text.Label("", x=8, y=H - 8, anchor_y="top", font_size=14, color=(255, 255, 255, 255))
rects, batch = [], None


def ensure(n):
    global rects, batch
    if len(rects) != n:
        for r in rects:
            r.delete()
        batch = pyglet.graphics.Batch()
        rects = [shapes.Rectangle(0, 0, UNIT, UNIT, color=COLORS[0], batch=batch) for _ in range(n)]


def draw(units, hud):
    win.dispatch_events()
    for r, (x, y, t) in zip(rects, units):
        r.position = (x, H - UNIT - y)
        r.color = COLORS[t]
    label.text = hud
    win.clear()
    bg.draw()
    batch.draw()
    label.draw()
    win.flip()


pyglet.gl.glClearColor(BG[0] / 255, BG[1] / 255, BG[2] / 255, 1)
rows = []
if mode != "handoff":
    for n in NS:
        ensure(n)
        w = World(n)
        b = Bench("pyglet", n, mode)
        while not b.frame(w.step, lambda: draw(zip(w.x, w.y, w.team), w.hud())):
            pass
        rows.append(b.summary())
        if n == 1000:
            pyglet.image.get_buffer_manager().get_color_buffer().save(os.path.join(RESULTS, f"shot_pyglet_{mode}.png"))
    save(f"pyglet_{mode}", rows, {"version": pyglet.version, "gl": pyglet.gl.gl_info.get_renderer()})
else:
    n = 1000
    ensure(n)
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
    save("pyglet_handoff", [{"n": n, "received": eng.received, "rendered_frames": frames, "seconds": round(el, 2),
                             "decode_ms_avg": round(eng.decode_s / max(1, eng.received) * 1000, 3)}])
win.close()

# Arcade 3 の試作(Python 3.13 の venv)。 python bench.py [window|hidden|headless|handoff]
# ユニットは SpriteSolidColor を SpriteList にまとめる(Arcade のふつうの書き方)。y 軸は下から上。
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
mode = sys.argv[1] if len(sys.argv) > 1 else "window"
if mode == "headless":
    os.environ["ARCADE_HEADLESS"] = "1"  # pyglet の headless(EGL)を使う
import arcade
from arcade.shape_list import ShapeElementList, create_line
from common import *

win = arcade.Window(W, H, "arcade", vsync=False, visible=(mode not in ("hidden",)))
win.background_color = (*BG, 255)
grid = ShapeElementList()
for gx in range(0, W, CELL):
    grid.append(create_line(gx, 0, gx, H, (*GRID, 255)))
for gy in range(0, H, CELL):
    grid.append(create_line(0, gy, W, gy, (*GRID, 255)))
hud_text = arcade.Text("", 8, H - 8, (255, 255, 255, 255), 14, anchor_y="top")
sprites = arcade.SpriteList()
ACOL = [(*c, 255) for c in COLORS]


def ensure(n):
    global sprites
    if len(sprites) != n:
        sprites = arcade.SpriteList(capacity=n)
        for _ in range(n):
            sprites.append(arcade.SpriteSolidColor(UNIT, UNIT, color=(255, 255, 255, 255)))


def draw(units, hud):
    win.dispatch_events()
    for s, (x, y, t) in zip(sprites, units):
        s.position = (x + UNIT / 2, H - y - UNIT / 2)
        s.color = ACOL[t]
    hud_text.text = hud
    win.clear()
    grid.draw()
    sprites.draw()
    hud_text.draw()
    win.flip()


rows = []
if mode != "handoff":
    for n in NS:
        ensure(n)
        w = World(n)
        b = Bench("arcade", n, mode)
        while not b.frame(w.step, lambda: draw(zip(w.x, w.y, w.team), w.hud())):
            pass
        rows.append(b.summary())
        if n == 1000:
            arcade.get_image(0, 0, W, H).save(os.path.join(RESULTS, f"shot_arcade_{mode}.png"))
    save(f"arcade_{mode}", rows, {"version": arcade.version.VERSION, "gl": win.ctx.info.RENDERER})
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
    save("arcade_handoff", [{"n": n, "received": eng.received, "rendered_frames": frames, "seconds": round(el, 2),
                             "decode_ms_avg": round(eng.decode_s / max(1, eng.received) * 1000, 3)}])
win.close()

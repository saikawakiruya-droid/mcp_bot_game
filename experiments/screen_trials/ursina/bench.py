# Ursina(Panda3D の上)の試作。 python bench.py [window|offscreen|handoff]
# ユニット 1 個 = Entity 1 個(Ursina のふつうの書き方)。座標は camera.ui(縦 1.0 = 画面の高さ)。
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
mode = sys.argv[1] if len(sys.argv) > 1 else "window"
from panda3d.core import loadPrcFileData, Filename

loadPrcFileData("", "sync-video false")
if mode == "offscreen":
    loadPrcFileData("", "window-type offscreen")
from ursina import *
from common import *

app = Ursina(size=(W, H), vsync=False, development_mode=False, borderless=False)
window.color = color.rgb32(*BG)
S = 1 / H
pts = []
for gx in range(0, W + 1, CELL):
    pts += [Vec3((gx - W / 2) * S, 0.5, 0), Vec3((gx - W / 2) * S, -0.5, 0)]
for gy in range(0, H + 1, CELL):
    pts += [Vec3(-W / 2 * S, (H / 2 - gy) * S, 0), Vec3(W / 2 * S, (H / 2 - gy) * S, 0)]
Entity(parent=camera.ui, model=Mesh(vertices=pts, mode="line"), color=color.rgb32(*GRID), z=1)
hud_text = Text("", position=window.top_left + Vec2(0.01, -0.01), scale=1.2)
UCOL = [color.rgb32(*c) for c in COLORS]
ents = []


def ensure(n):
    global ents
    if len(ents) != n:
        for e in ents:
            destroy(e)
        ents = [Entity(parent=camera.ui, model="quad", scale=UNIT * S, color=UCOL[0]) for _ in range(n)]
        app.step()


def draw(units, hud):
    for e, (x, y, t) in zip(ents, units):
        e.position = ((x + UNIT / 2 - W / 2) * S, (H / 2 - y - UNIT / 2) * S)
        e.color = UCOL[t]
    hud_text.text = hud
    app.step()


rows = []
if mode != "handoff":
    for n in NS:
        ensure(n)
        w = World(n)
        b = Bench("ursina", n, mode)
        while not b.frame(w.step, lambda: draw(zip(w.x, w.y, w.team), w.hud())):
            pass
        rows.append(b.summary())
        if n == 1000:
            base.win.saveScreenshot(Filename.fromOsSpecific(os.path.join(RESULTS, f"shot_ursina_{mode}.png")))
    import panda3d

    save(f"ursina_{mode}", rows, {"panda3d": panda3d.__version__ if hasattr(panda3d, "__version__") else "?",
                                  "pipe": base.pipe.getInterfaceName() if base.pipe else "?"})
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
    save("ursina_handoff", [{"n": n, "received": eng.received, "rendered_frames": frames, "seconds": round(el, 2),
                             "decode_ms_avg": round(eng.decode_s / max(1, eng.received) * 1000, 3)}])

os._exit(0)

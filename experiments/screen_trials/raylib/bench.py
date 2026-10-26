# raylib(Python 版 pyray)の試作。 python bench.py [window|hidden|handoff]
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
mode = sys.argv[1] if len(sys.argv) > 1 else "window"
import pyray as rl
from common import *

if mode == "hidden":
    rl.set_config_flags(rl.ConfigFlags.FLAG_WINDOW_HIDDEN)
rl.set_trace_log_level(rl.TraceLogLevel.LOG_WARNING)
rl.init_window(W, H, "raylib")
cols = [rl.Color(*c, 255) for c in COLORS]
bgc, gridc, white = rl.Color(*BG, 255), rl.Color(*GRID, 255), rl.Color(255, 255, 255, 255)


def draw(units, hud):
    rl.begin_drawing()
    rl.clear_background(bgc)
    for gx in range(0, W, CELL):
        rl.draw_line(gx, 0, gx, H, gridc)
    for gy in range(0, H, CELL):
        rl.draw_line(0, gy, W, gy, gridc)
    dr = rl.draw_rectangle
    for x, y, t in units:
        dr(int(x), int(y), UNIT, UNIT, cols[t])
    rl.draw_text(hud, 8, 8, 20, white)
    rl.end_drawing()


rows = []
if mode != "handoff":
    for n in NS:
        w = World(n)
        b = Bench("raylib", n, mode)
        while not b.frame(w.step, lambda: draw(zip(w.x, w.y, w.team), w.hud())):
            pass
        rows.append(b.summary())
        if n == 1000:
            rl.take_screenshot(f"shot_raylib_{mode}.png")  # 作業ディレクトリに保存される
            os.replace(f"shot_raylib_{mode}.png", os.path.join(RESULTS, f"shot_raylib_{mode}.png"))
    save(f"raylib_{mode}", rows, {"version": rl.RAYLIB_VERSION if hasattr(rl, "RAYLIB_VERSION") else "?"})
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
    save("raylib_handoff", [{"n": n, "received": eng.received, "rendered_frames": frames, "seconds": round(el, 2),
                             "decode_ms_avg": round(eng.decode_s / max(1, eng.received) * 1000, 3)}])
rl.close_window()

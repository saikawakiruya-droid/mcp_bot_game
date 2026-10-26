# Rich の試作。 python bench_rich.py [offscreen|terminal|handoff]
# offscreen: 文字列(色付きの端末出力)を作るまで。terminal: 実際の端末に書き出す(新しい窓で動かす)。
import io
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
mode = sys.argv[1] if len(sys.argv) > 1 else "offscreen"
from rich.console import Console
from common import *
from board_text import board_text

if mode == "terminal":
    con = Console(force_terminal=True, color_system="truecolor", width=82)
else:
    buf = io.StringIO()
    con = Console(file=buf, force_terminal=True, color_system="truecolor", width=82)


def draw(units, hud):
    if mode == "terminal":
        con.file.write("\x1b[H")  # カーソルを左上へ戻して上書きする
    else:
        buf.seek(0)
        buf.truncate()
    con.print(board_text(units, hud), end="")
    con.file.flush()


rows = []
if mode != "handoff":
    if mode == "terminal":
        con.file.write("\x1b[2J")
    for n in NS:
        w = World(n)
        b = Bench("rich", n, mode)
        while not b.frame(w.step, lambda: draw(zip(w.x, w.y, w.team), w.hud())):
            pass
        rows.append(b.summary())
    save(f"rich_{mode}", rows, {"bytes_per_frame": len(buf.getvalue()) if mode != "terminal" else None})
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
    save("rich_handoff", [{"n": n, "received": eng.received, "rendered_frames": frames, "seconds": round(el, 2),
                           "decode_ms_avg": round(eng.decode_s / max(1, eng.received) * 1000, 3)}])

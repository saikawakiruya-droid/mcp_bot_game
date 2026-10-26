# Textual の試作(Line API 版)。 python bench_textual_line.py [headless|terminal|handoff]
# Static に Rich の Text を渡す代わりに、自前のウィジェットで 1 行ずつ Segment の列を返す。
import asyncio
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
mode = sys.argv[1] if len(sys.argv) > 1 else "headless"
from rich.segment import Segment
from rich.style import Style
from textual.app import App, ComposeResult
from textual.strip import Strip
from textual.widget import Widget
from common import *

ST = [Style.parse("bold red on grey11"), Style.parse("bold dodger_blue1 on grey11"),
      Style.parse("bold magenta on grey11")]
EMPTY, HUD = Style.parse("grey30 on grey11"), Style.parse("bold white")


class BoardView(Widget):
    DEFAULT_CSS = "BoardView { width: 82; height: 31; }"
    occ = [[-1] * GRID_W for _ in range(GRID_H)]
    hud = ""

    def set_state(self, units, hud):
        occ = [[-1] * GRID_W for _ in range(GRID_H)]
        for x, y, t in units:
            cx, cy = int(x + UNIT / 2) // CELL, int(y + UNIT / 2) // CELL
            occ[cy][cx] = t if occ[cy][cx] in (-1, t) else 2
        self.occ, self.hud = occ, hud
        self.refresh()

    paints = 0

    def render_line(self, y):
        if y == 0:
            BoardView.paints += 1
            return Strip([Segment(self.hud, HUD)])
        if y > GRID_H:
            return Strip.blank(self.size.width)
        segs, run, prev = [], [], None
        for v in self.occ[y - 1]:
            if v != prev and run:
                segs.append(Segment("".join(run), ST[prev] if prev >= 0 else EMPTY)); run = []
            run.append("■ " if v >= 0 else "· "); prev = v
        segs.append(Segment("".join(run), ST[prev] if prev >= 0 else EMPTY))
        return Strip(segs)


class Board(App):
    CSS = "Screen { background: #14141c; }"

    def compose(self) -> ComposeResult:
        yield BoardView(id="b")

    def show(self, units, hud):
        self.query_one("#b", BoardView).set_state(units, hud)

    def on_mount(self):
        if mode == "terminal":
            self.run_worker(self.terminal_loop())

    async def terminal_loop(self):
        # 実際の端末: 各 N で 5 秒間、状態を更新し続け、画面に描かれた回数(paints)を数える
        rows = []
        for n in NS:
            w = World(n)
            BoardView.paints, calls, cost = 0, 0, 0.0
            t_end = time.perf_counter() + 5
            while time.perf_counter() < t_end:
                t0 = time.perf_counter()
                w.step()
                self.show(zip(w.x, w.y, w.team), w.hud())
                cost += time.perf_counter() - t0
                calls += 1
                await asyncio.sleep(0)
            rows.append({"name": "textual_line", "n": n, "note": "terminal", "seconds": 5, "updates_per_s": round(calls / 5, 1),
                         "paints_per_s": round(BoardView.paints / 5, 1), "update_and_set_ms": round(cost / calls * 1000, 3)})
        save("textual_line_terminal", rows)
        self.exit()


async def headless():
    app = Board()
    rows = []
    async with app.run_test(size=(84, 34)) as pilot:
        for n in NS:
            w = World(n)
            b = Bench("textual_line", n, mode)
            while not b.done():
                t0 = time.perf_counter(); w.step(); t1 = time.perf_counter()
                app.show(zip(w.x, w.y, w.team), w.hud())
                await pilot.pause(0)
                t2 = time.perf_counter()
                if b.i >= WARMUP:
                    b.upd.append(t1 - t0); b.drw.append(t2 - t1); b.tot.append(t2 - t0)
                b.i += 1
            rows.append(b.summary())
            if n == 1000:
                app.save_screenshot(filename="shot_textual_line_headless.svg", path=RESULTS)
    save("textual_line_headless", rows)


async def handoff():
    app = Board()
    n = 1000
    async with app.run_test(size=(84, 34)) as pilot:
        eng = EngineClient(n, ticks=300, hz=60)
        frames, last = 0, -1
        t0 = time.perf_counter()
        while not eng.finished():
            s = eng.latest()
            if s and s["tick"] != last:
                last = s["tick"]
                app.show(s["units"], f"tick {s['tick']}  red {s['counts'][0]}  blue {s['counts'][1]}")
                await pilot.pause(0)
                frames += 1
            else:
                await asyncio.sleep(0.001)
        el = time.perf_counter() - t0
        eng.close()
    save("textual_line_handoff", [{"n": n, "received": eng.received, "rendered_frames": frames, "seconds": round(el, 2),
                                   "decode_ms_avg": round(eng.decode_s / max(1, eng.received) * 1000, 3)}])


if mode == "terminal":
    Board().run()
else:
    asyncio.run(headless() if mode == "headless" else handoff())

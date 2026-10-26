# Textual の試作。 python bench_textual.py [headless|terminal|handoff]
# headless: App.run_test()(画面なし)で 1 フレームごとに pilot.pause() して描き終わるのを待つ。
# terminal: 実際の端末で動かす(新しいコンソール窓で起動する)。handoff: 別プロセスのエンジンから受けて描く(画面なし)。
import asyncio
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
mode = sys.argv[1] if len(sys.argv) > 1 else "headless"
from textual.app import App, ComposeResult
from textual.widgets import Static
from common import *
from board_text import board_text


class Board(App):
    CSS = "Screen { background: #14141c; } #b { width: 82; }"

    def compose(self) -> ComposeResult:
        yield Static(id="b")

    def show(self, units, hud):
        self.query_one("#b", Static).update(board_text(units, hud))

    async def on_mount(self):
        if mode == "terminal":
            self.run_worker(self.bench_loop())

    async def bench_loop(self):
        rows = []
        for n in NS:
            w = World(n)
            b = Bench("textual", n, mode)
            while not b.frame(w.step, lambda: self.show(zip(w.x, w.y, w.team), w.hud())):
                await asyncio.sleep(0)  # 描画の処理に順番を回す
            rows.append(b.summary())
        save("textual_terminal", rows, {"note": "画面への反映は Textual が非同期にまとめて行うため、draw_ms は update() の呼び出しまで"})
        self.exit()


async def headless():
    app = Board()
    rows = []
    async with app.run_test(size=(84, 34)) as pilot:
        for n in NS:
            w = World(n)
            b = Bench("textual", n, mode)

            async def once():
                t0 = time.perf_counter()
                w.step()
                t1 = time.perf_counter()
                app.show(zip(w.x, w.y, w.team), w.hud())
                await pilot.pause(0)  # 画面(仮想)の更新を済ませる。pause() だと CPU が暇になるまで待つので遅く見える
                t2 = time.perf_counter()
                return t0, t1, t2

            while not b.done():
                t0, t1, t2 = await once()
                if b.i >= WARMUP:
                    b.upd.append(t1 - t0); b.drw.append(t2 - t1); b.tot.append(t2 - t0)
                b.i += 1
            rows.append(b.summary())
            if n == 1000:
                app.save_screenshot(filename="shot_textual_headless.svg", path=RESULTS)
    save("textual_headless", rows)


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
    save("textual_handoff", [{"n": n, "received": eng.received, "rendered_frames": frames, "seconds": round(el, 2),
                              "decode_ms_avg": round(eng.decode_s / max(1, eng.received) * 1000, 3)}])


if mode == "headless":
    asyncio.run(headless())
elif mode == "handoff":
    asyncio.run(handoff())
else:
    Board().run()

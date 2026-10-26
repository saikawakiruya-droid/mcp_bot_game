# Textual(実際の端末): キー(→)とクリックを受ける試作。盤面は Line API 版と同じ描き方(N=1000)。
# 端末では「画面を出した時刻」が取れないので、変化を反映した行を描いた時刻(render_line)を代わりに記録する。
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "input"))
from rich.segment import Segment
from rich.style import Style
from textual import events
from textual.app import App, ComposeResult
from textual.strip import Strip
from textual.widget import Widget
from common import *
from inputlog import InputLog

ST = [Style.parse("bold red on grey11"), Style.parse("bold dodger_blue1 on grey11"), Style.parse("bold magenta on grey11")]
EMPTY, CUR, SEL = Style.parse("grey30 on grey11"), Style.parse("black on yellow"), Style.parse("black on white")
log = InputLog("textual")
w = World(1000)


class BoardView(Widget):
    DEFAULT_CSS = "BoardView { width: 82; height: 31; }"
    occ = [[-1] * GRID_W for _ in range(GRID_H)]

    def step(self):
        w.step()
        occ = [[-1] * GRID_W for _ in range(GRID_H)]
        for x, y, t in zip(w.x, w.y, w.team):
            cx, cy = int(x + UNIT / 2) // CELL, int(y + UNIT / 2) // CELL
            occ[cy][cx] = t if occ[cy][cx] in (-1, t) else 2
        self.occ = occ
        self.refresh()

    def render_line(self, y):
        if y == 0:
            log.presented()  # 変化を反映した画面の描き直しが始まった時刻
            return Strip([Segment(f"keys {sum(e['kind'] == 'key' for e in log.ev)}  clicks "
                                  f"{sum(e['kind'] == 'click' for e in log.ev)}", Style.parse("bold white"))])
        if y > GRID_H:
            return Strip.blank(self.size.width)
        segs = []
        for gx, v in enumerate(self.occ[y - 1]):
            if [gx, y - 1] == log.cursor:
                st = CUR
            elif log.selected == [gx, y - 1]:
                st = SEL
            else:
                st = ST[v] if v >= 0 else EMPTY
            segs.append(Segment("■ " if v >= 0 else "· ", st))
        return Strip(segs)

    def on_click(self, e: events.Click):
        # 1 マス = 横 2 文字・縦 1 行。1 行目は文字の行。マスの中央の画素に直して記録する
        log.got("click", [(e.x // 2) * CELL + CELL // 2, (e.y - 1) * CELL + CELL // 2])
        self.refresh()


class Board(App):
    TITLE = "input-textual"
    CSS = "Screen { background: #14141c; }"

    def compose(self) -> ComposeResult:
        yield BoardView(id="b")

    def on_key(self, e: events.Key):
        if e.key == "right":
            log.got("key")
            self.query_one(BoardView).refresh()

    async def on_mount(self):
        self.run_worker(self.loop())

    async def loop(self):
        bv = self.query_one(BoardView)
        while not log.done():
            bv.step()
            await asyncio.sleep(1 / 60)
        log.save({"note": "t_present は、変化のあとに盤面の描き直し(render_line の 1 行目)が始まった時刻"})
        self.exit()


Board().run()
